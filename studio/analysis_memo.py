"""Private, bounded, per-competition source-analysis reuse.

Only immutable raw analysis, successful transcription and exact descriptive
source observations are shared. Candidate-specific identity decisions, tile
hype/labels, bad windows, shot decisions and repair mutations use fresh
copies. Never persist embeddings, source data or model responses.
"""
from collections import OrderedDict
import copy
import hashlib
from pathlib import Path
import sys


class SourceChanged(ValueError):
    pass


def stat_signature(path):
    s=path.stat()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def size_of(obj, seen=None):
    seen=set() if seen is None else seen
    if id(obj) in seen:
        return 0
    seen.add(id(obj))
    size=max(sys.getsizeof(obj),getattr(obj,"nbytes",0))
    if isinstance(obj,dict):
        size+=sum(size_of(k,seen)+size_of(v,seen) for k,v in obj.items())
    elif isinstance(obj,(list,tuple,set,frozenset)):
        size+=sum(size_of(v,seen) for v in obj)
    return size


class AnalysisMemo:
    def __init__(self,max_bytes=96*1024*1024):
        self.max_bytes=max(0,int(max_bytes))
        self.bytes=0
        self.entries=OrderedDict()
        self.sources={}
        self.tools={}

    def tool_identity(self,raw,refresh=False):
        """Actual tool bytes, refreshed per candidate or when stat identity changes."""
        path=Path(raw).resolve(strict=True)
        signature=stat_signature(path)
        prior=self.tools.get(path)
        if not refresh and prior is not None and prior[0]==signature:
            return str(path),signature,prior[1]
        with path.open("rb") as f:
            sha=hashlib.file_digest(f,"sha256").hexdigest()
        if stat_signature(path)!=signature:
            raise SourceChanged("Tool changed during fingerprinting")
        self.tools[path]=(signature,sha)
        return str(path),signature,sha

    def source(self,raw):
        """Hash each source once per candidate, detecting replacement in place."""
        path=Path(raw).resolve(strict=True)
        before=stat_signature(path)
        with path.open("rb") as f:
            sha=hashlib.file_digest(f,"sha256").hexdigest()
        if stat_signature(path)!=before:
            raise SourceChanged("Source changed during fingerprinting")
        previous=self.sources.get(path)
        if previous is not None and previous!=sha:
            raise SourceChanged("Source bytes changed during the comparison")
        self.sources[path]=sha
        return path,before,sha

    def probe_admitted(self,raw,kind,config,compute,admitted,cacheable):
        """Probe new sources before hashing, then share only admitted observations.

        Previously admitted paths are fingerprinted again for every candidate.
        A new oversized or ineligible input never incurs an entire-file hash.
        Tie the first result to the same resolved file before/after the probe;
        do not turn an unavailable fingerprint into a reusable observation.
        """
        try:
            path=Path(raw).resolve(strict=True)
            before=stat_signature(path)
        except OSError:
            return compute(raw),None,False

        def same_path():
            try:return Path(raw).resolve(strict=True)==path
            except OSError:return False

        def can_cache(value):
            return config is not None and admitted(value) and cacheable(value)

        if path in self.sources:
            try:source=self.source(path)
            except OSError:return compute(raw),None,False
            value,reused=self.get(source,kind,config,lambda:compute(str(path)),cacheable=can_cache)
            if not same_path():
                raise SourceChanged("Source path changed during metadata probe")
            return value,source,reused

        value=compute(str(path))
        if not admitted(value):
            return value,None,False
        try:source=self.source(path)
        except OSError:return value,None,False
        if before!=source[1] or not same_path():
            raise SourceChanged("Source changed between metadata probe and fingerprinting")
        if can_cache(value):
            self.get(source,kind,config,lambda:value,cacheable=can_cache)
        return value,source,False

    def get(self,source,kind,config,compute,cacheable=lambda _:True):
        path,signature,sha=source
        return self._get_verified((source,),(path,sha,kind,config),compute,cacheable)

    def get_many(self,sources,kind,config,compute,cacheable=lambda _:True):
        """One observation of an ordered packet of already fingerprinted sources."""
        sources=tuple(sources)
        if not sources or any(s is None for s in sources):
            return compute(),False
        key=("group",tuple((path,sha) for path,_,sha in sources),kind,config)
        return self._get_verified(sources,key,compute,cacheable)

    def _get_verified(self,sources,key,compute,cacheable):
        def unchanged():
            return all(stat_signature(path)==signature for path,signature,_ in sources)
        if not unchanged():
            raise SourceChanged("Source changed after fingerprinting")
        if key in self.entries:
            value,n=self.entries.pop(key)
            self.entries[key]=(value,n)
            return copy.deepcopy(value),True
        value=compute()
        if not unchanged():
            raise SourceChanged("Source changed during analysis")
        if not cacheable(value):
            return value,False
        try:
            n=size_of(value)+size_of(key)
            if n>self.max_bytes:
                return value,False
            # Reserve the same LRU space before allocating the isolated
            # copy. Do not retain the evicted object in a local variable;
            # otherwise even an eviction here would not reduce peak RAM.
            while self.entries and self.bytes+n>self.max_bytes:
                self.bytes-=self.entries.popitem(last=False)[1][1]
            stored=copy.deepcopy(value)
        except (TypeError,ValueError,MemoryError,RecursionError):
            # A failed copy yields the actual new analysis uncached. Any
            # reserved LRU space remains free; no partial entry survives.
            return value,False
        self.entries[key]=(stored,n)
        self.bytes+=n
        return value,False

    def clear(self):
        self.entries.clear()
        self.sources.clear()
        self.tools.clear()
        self.bytes=0
