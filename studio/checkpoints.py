"""Private per-job checkpoints. Reuse only verified bytes for the same request."""
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import uuid

STAGES=frozenset(("sources","rendered","delivered",*(f"candidate_{i}" for i in range(4))))
RESULT_FIELDS=frozenset(("ai","ai_notes","competition","degraded","creative_evidence","duration","effects","excerpt","extra",
    "footage","h","hashtags","identity","language","mode","moments","music","pace","palette","path",
    "preview","preview_geometry","qc","research","review","sheet","shots","sound","soundtrack_search","style_name","title","transitions",
    "videos_used","viewers","w","story","story_alignment","chronology","source_review","effect_plan"))


def valid_id(value):
    return isinstance(value,str) and re.fullmatch(r"[a-f0-9]{32}",value) is not None


def request_key(job):
    payload={k:job.get(k) for k in ("_queue_id","chat","text","items","paths","seed")}
    # Preserve the old key for jobs queued by pre-snapshot releases. New
    # renders must never reuse checkpoints made for different saved settings.
    for key in ("settings_snapshot","remake_context"):
        if key in job:
            payload[key]=job[key]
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
            elif stage.startswith("candidate_"):
                res=payload["result"]
                expected=[str(Path(res[k]).resolve()) for k in ("path","sheet","_music_path") if res.get(k)]
                if expected!=files or not res.get("path"):return None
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


CANDIDATE_FIELDS=RESULT_FIELDS | frozenset(("fps","timeline","subject_context","creative_direction",
    "_direction_attempted","_text_attempted","_text_suggestion","_music_path","rhythm_contrast",
    "story_before_repair","shot_repairs","intentional_silence","hook"))


class CandidateStore:
    """Save completed masters, not executable planner closures or model arrays.

    The current authorized input list, engine, request, settings and exact
    source bytes all bind the record. Original recordings are re-read locally
    on restore and the precise excerpt must match before decoded QC.
    """
    def __init__(self, checkpoint, request, wd, srcs, opts, seed, title, explicit_music,
                 allowed_music, settings):
        self.cp=checkpoint
        # The request already binds these exact options. A resumed explicit
        # chronological montage must not get a better rank from missing evidence.
        from .director import explicit_chronology
        self.requires_chronology=explicit_chronology((opts or {}).get("_music_brief"))
        self.wd=Path(wd).resolve()
        self.inputs=[str(Path(p).resolve()) for p in srcs]
        self.explicit=str(Path(explicit_music).resolve()) if explicit_music else None
        self.allowed=tuple(dict.fromkeys([*self.inputs,*[str(Path(p).resolve()) for p in allowed_music],
                             *([self.explicit] if self.explicit else [])]))
        self.source_records=self.source_hashes()
        self.key=hashlib.sha256(json.dumps(dict(request=request,sources=self.source_records,
            opts=opts,seed=seed,title=title,settings=settings),sort_keys=True,allow_nan=False,
            default=json_value,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()

    def source_hashes(self):
        paths=self.inputs+([self.explicit] if self.explicit else [])
        return [file_record(p,(),exact=paths) for p in paths]

    def work(self,index):
        work=self.wd/f"trial_{index}"
        if work.is_symlink() or work.resolve().parent!=self.wd:
            raise ValueError("Invalid trial workspace")
        return work

    def chronology_record_ok(self,result):
        if not self.requires_chronology or result.get("mode")!="montage":
            return True
        report=result.get("chronology")
        if not isinstance(report,dict) or report.get("status") not in ("consistent","violation","unverified"):
            return False
        return report["status"]=="unverified" or (report.get("evidence")=="source reader"
                and isinstance(report.get("sequence"),list) and len(report["sequence"])==len(result.get("timeline") or []))

    def snapshot(self,result):
        data={k:v for k,v in result.items() if k in CANDIDATE_FIELDS}
        if result.get("insp"):
            data["insp"]={"reference_profiles":(result["insp"].get("reference_profiles") or [])[:3]}
        return data

    def save(self,index,result,proposal):
        work=self.work(index)
        if self.source_hashes()!=self.source_records:
            raise ValueError("Sources changed during rendering")
        summary=self.snapshot(result)
        if not self.chronology_record_ok(summary):
            raise ValueError("Missing or invalid chronological render evidence")
        if Path(summary["path"]).resolve()!=(work/"candidate.mp4").resolve():
            raise ValueError("Not the completed candidate master")
        if summary.get("sheet") and Path(summary["sheet"]).resolve()!=(work/"shots.jpg").resolve():
            raise ValueError("Unexpected candidate sheet")
        if bool(summary.get("music"))!=bool(summary.get("_music_path")):
            raise ValueError("Missing soundtrack provenance")
        if summary.get("_music_path") and str(Path(summary["_music_path"]).resolve()) not in self.allowed:
            raise ValueError("Soundtrack not in current authorized input library")
        if summary.get("music"):
            reference=result.get("_reference")
            excerpt=summary.get("excerpt") or {}
            if reference is None or hashlib.sha256(reference.tobytes()).hexdigest()!=excerpt.get("sha256"):
                raise ValueError("Soundtrack excerpt not verified")
        paths=[summary[k] for k in ("path","sheet","_music_path") if summary.get(k)]
        self.cp.save(f"candidate_{index}",self.key,dict(result=summary,proposal=proposal),
                     paths,roots=(work,),exact=self.allowed)

    def load(self,index,reference_loader,preview_factory):
        try:
            work=self.work(index)
            if self.source_hashes()!=self.source_records:
                return None
            data=self.cp.load(f"candidate_{index}",self.key,roots=(work,),exact=self.allowed)
            if data is None:return None
            res=data["result"]
            if Path(res["path"]).resolve()!=(work/"candidate.mp4").resolve():return None
            if res.get("sheet") and Path(res["sheet"]).resolve()!=(work/"shots.jpg").resolve():return None
            if not isinstance(res["timeline"],list) or not isinstance(res["qc"],dict):return None
            if not self.chronology_record_ok(res):return None
            if type(res["fps"]) not in (int,float) or not 1<=res["fps"]<=120:return None
            if type(res["duration"]) not in (int,float) or not 0<res["duration"]<=180:return None
            if not isinstance(data["proposal"],dict):return None
            if bool(res.get("music"))!=bool(res.get("_music_path")):return None
            reference=None
            if res.get("music"):
                path=str(Path(res["_music_path"]).resolve())
                if path not in self.allowed:return None
                excerpt=res["excerpt"]
                a,n=excerpt["start_sample"],excerpt["samples"]
                if type(a) is not int or type(n) is not int or a<0 or n<=0 or n>180*48000 or a+n>3600*48000:
                    return None
                reference=reference_loader(path,a,n)
                if reference is None or reference.shape!=(n,2) or hashlib.sha256(reference.tobytes()).hexdigest()!=excerpt["sha256"]:
                    return None
            # Rebuild only a narrowly scoped preview callback; a fresh decoder
            # reranks this master and no saved arbitrary callable is executed.
            res["_reference"]=reference
            res["_revise"]=None
            res["_preview"]=lambda path:preview_factory(path,work,res)
            return res,data["proposal"]
        except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError):
            return None
