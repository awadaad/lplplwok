"""Private content-bound scene detector cache and verified native frame clock.

Only actual source bytes + detector/tool config can reuse cut observations.
No source images, media, model data or external requests stored. Native
clock mapping is conservative; absent/ambiguous clock returns no evidence.
"""
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile

from .analysis_memo import AnalysisMemo,stat_signature

CACHE_SCHEMA=2
MAX_NATIVE_FRAMES=360000
MAX_CLOCK_BYTES=32*1024*1024
_TOOL_IDENTITIES=AnalysisMemo(max_bytes=0)


def tool_digest(raw):
    resolved=shutil.which(str(raw)) or str(raw)
    return _TOOL_IDENTITIES.tool_identity(resolved)[2]


def source_binding(raw):
    path=Path(raw).resolve(strict=True)
    before=stat_signature(path)
    with path.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    if stat_signature(path)!=before or Path(raw).resolve(strict=True)!=path:
        raise ValueError('Source changed during cut binding')
    return path,before,digest


def same_binding(raw,binding):
    try:return source_binding(raw)==binding
    except (OSError,ValueError,TypeError):return False


def _json_hash(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def valid_times(value,duration):
    if not isinstance(value,list) or len(value)>MAX_NATIVE_FRAMES:return False
    if not all(type(t) in (float,int) and math.isfinite(t) and 0<t<=duration+.001 for t in value):return False
    return all(a<b for a,b in zip(value,value[1:]))


def report_cached(raw,dur,cache_dir,config_fn,compute):
    """compute(path,dur) -> (events, complete). Partial valid observations
    remain available to existing caller; never persist failed/incomplete work.
    """
    if type(dur) not in (int,float) or not math.isfinite(dur) or dur<=0:return []
    try:
        binding=source_binding(raw);config=config_fn()
        key={'schema':CACHE_SCHEMA,'sha256':binding[2],'duration':float(dur),'config':config}
        destination=Path(cache_dir)/(_json_hash(key)+'.json')
    except (OSError,ValueError,TypeError,KeyError):
        return []
    try:
        if destination.is_symlink() or destination.stat().st_size>MAX_CLOCK_BYTES:
            raise ValueError('Unusable cached cut record')
        row=json.loads(destination.read_bytes())
        if row.get('key')==key and valid_times(row.get('events'),dur) and same_binding(raw,binding) and config_fn()==config:
            return row['events']
    except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
    events,complete=compute(binding[0],float(dur))
    if not valid_times(events,dur) or not same_binding(raw,binding):
        return []
    try:
        if config_fn()!=config:return []
    except (OSError,ValueError,TypeError,KeyError):return []
    if complete:
        temp=None
        try:
            destination.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=destination.parent,
                                             prefix='.cut-evidence-',suffix='.tmp',delete=False) as f:
                temp=Path(f.name)
                json.dump({'key':key,'events':events},f,separators=(',',':'),allow_nan=False)
            os.replace(temp,destination)
        except (OSError,ValueError,TypeError):
            if temp is not None:
                try:temp.unlink(missing_ok=True)
                except OSError:pass
    return events


def native_frame_clock(path,duration,ffprobe,run,*,stream_index=None):
    """Exact source-local presentation ticks; independent decoder count
    validation is performed by map_scene_boundaries. Only one selected video
    stream, monotonic decoded PTS, and verified file-local origin.
    """
    if not 0<duration<=24*60*60:return None
    if stream_index is not None and (type(stream_index) is not int or stream_index<0):return None
    proc=run([ffprobe,'-v','error','-select_streams',str(stream_index) if stream_index is not None else 'v:0','-show_frames','-show_streams','-show_format',
              '-show_entries','stream=index,time_base,start_pts:format=start_time:frame=best_effort_timestamp',
              '-of','json',str(path)],timeout=180)
    if proc.returncode or len(proc.stdout)>MAX_CLOCK_BYTES:return None
    try:
        d=json.loads(proc.stdout);streams=d.get('streams',[])
        ticks=[f.get('best_effort_timestamp') for f in d.get('frames',[])]
        if len(streams)!=1 or not 1<=len(ticks)<=MAX_NATIVE_FRAMES or any(type(t) is not int for t in ticks):return None
        if stream_index is not None and streams[0].get('index')!=stream_index:return None
        if streams[0].get('start_pts')!=0 or ticks[0]!=0 or any(b<=a for a,b in zip(ticks,ticks[1:])):return None
        tb=Fraction(streams[0]['time_base'])
        if tb<=0 or tb>1:return None
        # Exact zero-origin clock only. The wider nonzero-origin story
        # route is not cross-runtime qualified; do not infer relative seek
        # origin from an offset or nominal FPS.
        fmt_start=Fraction(str((d.get('format') or {}).get('start_time')))
        if fmt_start!=0:return None
        origin=ticks[0]
        # A muxed container can underreport the final repeated/VFR
        # presentation time. Preserve independently decoded earlier ticks;
        # mapping below admits only boundaries inside the declared usable
        # source duration, never extends the source to the final PTS.
        if float(tb*(ticks[-1]-origin))>24*60*60:return None
        return tb,ticks
    except (ValueError,TypeError,KeyError,OverflowError,ZeroDivisionError,AttributeError):return None


def map_scene_boundaries(scenes,clock,duration):
    """PySceneDetect decoded ordinal -> actual source-local PTS.
    Only exact contiguous scene ordinals from frame zero through full
    independent decoder frame count are admitted. No FPS estimate fallback.
    """
    if not scenes or clock is None:return None
    tb,ticks=clock
    if not ticks:return None
    previous=0;events=[]
    try:
        for i,(start,end) in enumerate(scenes):
            a=start.get_frames();b=end.get_frames()
            if type(a) is not int or type(b) is not int or a!=previous or not 0<=a<b<=len(ticks):
                return None
            if i:events.append(float(tb*(ticks[a]-ticks[0])))
            previous=b
        if previous!=len(ticks) or any(not math.isfinite(t) or t<=0 for t in events) or any(a>=b for a,b in zip(events,events[1:])):
            return None
        # Bound actual detected events to usable source-local duration; a
        # container tail discrepancy is not permission to extend source time.
        usable=[t for t in events if t<duration]
        return usable if valid_times(usable,duration) else None
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError):return None
