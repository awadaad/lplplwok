"""Private per-job checkpoints. Reuse only verified bytes for the same request."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import uuid

STAGES=frozenset(("sources","rendered","delivered"))
RESULT_FIELDS=frozenset(("ai","ai_notes","competition","degraded","duration","effects","excerpt","extra",
    "footage","h","hashtags","identity","language","mode","moments","music","pace","palette","path",
    "preview","qc","research","review","sheet","shots","sound","style_name","title","transitions",
    "videos_used","viewers","w","story","story_alignment","source_review","effect_plan"))


def valid_id(value):
    return isinstance(value,str) and re.fullmatch(r"[a-f0-9]{32}",value) is not None


def request_key(job):
    payload={k:job.get(k) for k in ("_queue_id","chat","text","items","paths","seed")}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


def json_value(obj):
    if isinstance(obj,Path):
        return str(obj)
    # numpy scalars are common in the render summary; do not persist arrays,
    # callable objects, arbitrary repr strings or model/workspace state.
    if type(obj).__module__.startswith("numpy") and getattr(obj,"ndim",1)==0:
        return obj.item()
    raise TypeError("Unsupported checkpoint value")


def result_summary(result):
    return {k:v for k,v in result.items() if k in RESULT_FIELDS}


def file_record(path,roots,exact=()):
    raw=Path(path)
    if raw.is_symlink() or not raw.is_file():
        raise ValueError("Invalid checkpoint file")
    p=raw.resolve(strict=True)
    permitted=any(p.is_relative_to(Path(r).resolve()) for r in roots) or p in {Path(x).resolve() for x in exact}
    if not permitted:raise ValueError("Checkpoint file outside authorized roots")
    stat=p.stat()
    with p.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
    after=p.stat()
    if (stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
        raise ValueError("File changed during verification")
    return dict(path=str(p),size=stat.st_size,sha256=digest)


class Checkpoint:
    def __init__(self,root,job_id,engine):
        if not valid_id(job_id):raise ValueError("Invalid job identity")
        self.root=Path(root)
        self.job_id=job_id
        self.engine=engine
        self.root.mkdir(parents=True,exist_ok=True)
        if self.root.is_symlink():raise ValueError("Checkpoint directory is a link")

    def path(self,stage):
        if stage not in STAGES:raise ValueError("Invalid checkpoint stage")
        return self.root/(stage+".json")

    def save(self,stage,key,payload,paths,roots=(),exact=()):
        records=[file_record(p,roots,exact) for p in paths]
        data=dict(schema=1,job=self.job_id,engine=self.engine,stage=stage,request=key,
                  payload=payload,files=records)
        buf=json.dumps(data,ensure_ascii=True,allow_nan=False,default=json_value).encode()
        if len(buf)>4*1024*1024:raise ValueError("Checkpoint metadata too large")
        dst=self.path(stage)
        tmp=self.root/(stage+"."+uuid.uuid4().hex+".tmp")
        try:
            fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"wb") as f:
                f.write(buf);f.flush();os.fsync(f.fileno())
            os.replace(tmp,dst)
        finally:
            tmp.unlink(missing_ok=True)

    def load(self,stage,key,roots=(),exact=()):
        try:
            p=self.path(stage)
            if p.is_symlink() or p.stat().st_size>4*1024*1024:return None
            data=json.loads(p.read_bytes())
            if (data.get("schema"),data.get("job"),data.get("engine"),data.get("stage"),data.get("request"))!=(1,self.job_id,self.engine,stage,key):
                return None
            recs=data["files"]
            if not isinstance(recs,list) or len(recs)>512:return None
            for record in recs:
                if file_record(record["path"],roots,exact)!=record:return None
            payload=data["payload"]
            if not isinstance(payload,dict):return None
            # A tampered payload cannot refer to an unverified media file.
            files=[r["path"] for r in recs]
            if stage=="sources":
                if [str(Path(x).resolve()) for x in payload["paths"]]!=files:return None
            elif stage=="rendered":
                res=payload["result"]
                expected=[str(Path(res[k]).resolve()) for k in ("path","preview","sheet") if res.get(k)]
                if expected!=files or not res.get("path") or not res.get("preview"):return None
            elif stage=="delivered" and files:return None
            return payload
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            return None


def preserve_sources(paths,job_source_root,destination):
    """Only copy our acquired temporary files; never move/delete original local inputs."""
    root=Path(job_source_root).resolve()
    kept=[]
    for i,raw in enumerate(paths):
        source=Path(raw).resolve(strict=True)
        if source.is_relative_to(root):
            Path(destination).mkdir(parents=True,exist_ok=True)
            dst=Path(destination)/f"{i:03d}_{source.name}"
            shutil.copy2(source,dst)
            kept.append(str(dst))
        else:
            kept.append(str(source))
    return kept
