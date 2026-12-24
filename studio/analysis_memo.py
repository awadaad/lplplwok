"""Private, bounded, per-competition source-analysis reuse.

Only the original source analysis and successful transcription are shared.
Candidate-specific identity, labels, bad windows, shot decisions and repair
mutations operate on fresh copies. Never persist embeddings or source data.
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

    def get(self,source,kind,config,compute,cacheable=lambda _:True):
        path,signature,sha=source
        if stat_signature(path)!=signature:
            raise SourceChanged("Source changed after fingerprinting")
        key=(path,sha,kind,config)
        if key in self.entries:
            value,n=self.entries.pop(key)
            self.entries[key]=(value,n)
            return copy.deepcopy(value),True
        value=compute()
        if stat_signature(path)!=signature:
            raise SourceChanged("Source changed during analysis")
        if not cacheable(value):
            return value,False
        try:
            n=size_of(value)+size_of(key)
            if n>self.max_bytes:
                return value,False
            stored=copy.deepcopy(value)
        except (TypeError,ValueError,MemoryError,RecursionError):
            return value,False
        while self.entries and self.bytes+n>self.max_bytes:
            _,(_,removed)=self.entries.popitem(last=False)
            self.bytes-=removed
        self.entries[key]=(stored,n)
        self.bytes+=n
        return value,False

    def clear(self):
        self.entries.clear()
        self.sources.clear()
        self.bytes=0
