"""Conservative dense local visual duplicate evidence for acquisition coverage.

No model, preview, network, audio, inferred remote timestamp, user metadata
similarity group, or candidate deletion. A bounded same-clock reupload or
fixed horizontal crop can establish a direct duplicate *window* edge only
when every decoded sample agrees in appearance and sufficient independently
changing pixels agree in location, direction and time. A fully contained
shorter same-aspect window may use one uniquely verified local playback
offset in an already qualified longer anchor. Ambiguous movement/offsets,
unknown alignment, insufficient samples, scene differences and unsupported
crops abstain; the original receipts and candidates remain intact.
"""
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import subprocess
import time

import cv2
import numpy as np

from studio.acquisition import HEX_RE, VisualDuplicateEdge, VisualDuplicateSourceChanged, _merged, _number


CLOCK=30
HEIGHT=96
MAX_SECONDS=12
MAX_WIDTH=192
MAX_PACKETS=8
MAX_BYTES=48*1024*1024
MAX_EDGES=256
MIN_WINDOW=2.0
MAX_OFFSET_CANDIDATES=8


@dataclass(frozen=True)
class _Packet:
    sha:str
    duration:float
    windows:tuple
    frames:np.ndarray


def _stat(path):
    s=path.stat()
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns


def _sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def _packet(path,info,receipt,decode):
    """Actual source-local playback samples, bound to existing receipt bytes."""
    if not isinstance(info,dict) or not isinstance(receipt,dict):
        return None
    sha=receipt.get("sha256")
    dur=receipt.get("duration")
    fps=info.get("fps")
    rate_hint=info.get("_duplicate_clock_rate")
    w,h=info.get("w"),info.get("h")
    if (not isinstance(sha,str) or not HEX_RE.fullmatch(sha) or not _number(dur)
            or not MIN_WINDOW<=dur<=MAX_SECONDS or not _number(info.get("duration"))
            or abs(info["duration"]-dur)>.04 or not info.get("has_video")
            or info.get("_probe_success") is not True or not isinstance(receipt.get("vid"),str)
            or not receipt["vid"] or info.get("has_audio") is not False or not _number(fps) or not 1<fps<=30.5
            or not _number(rate_hint) or not 1<rate_hint<=30.5 or abs(rate_hint-fps)>.1
            or not _number(w) or not _number(h) or h<=0 or not .5<=w/h<=2.
            or receipt.get("identity") not in ("verified","not_required")
            or receipt.get("quality")!="verified" or receipt.get("relevance")!="verified"):
        return None
    raw=receipt.get("windows")
    if not isinstance(raw,list) or not raw:
        return None
    intervals=[]
    for item in raw:
        if not isinstance(item,dict):return None
        a,b=item.get("start"),item.get("end")
        if not (_number(a) and _number(b) and 0<=a<b<=dur+1e-6):return None
        intervals.append((float(a),float(b)))
    windows=tuple(_merged(intervals))
    if not any(b-a>=MIN_WINDOW for a,b in windows):
        return None
    width=max(2,2*round(HEIGHT*w/h/2))
    if width>MAX_WIDTH:return None
    source=Path(path).resolve(strict=True)
    before=_stat(source)
    if _sha(source)!=sha or _stat(source)!=before:
        raise VisualDuplicateSourceChanged("Acquired source changed before visual duplicate observation")
    expected=round(dur*CLOCK)
    frames=np.empty((expected+1,HEIGHT,width,3),dtype=np.uint8)
    n=0;valid=True
    # The provided editor decoder explicitly samples the video-only local
    # playback clock. Never derive frame time from a remote section request.
    stream=iter(decode(str(source),width,HEIGHT,fps=CLOCK))
    try:
        for img in stream:
            if n>=len(frames) or not isinstance(img,np.ndarray) or img.dtype!=np.uint8 or img.shape!=frames.shape[1:]:
                valid=False;break
            frames[n]=img;n+=1
    finally:
        if hasattr(stream,"close"):stream.close()
    if _sha(source)!=sha or _stat(source)!=before or Path(path).resolve(strict=True)!=source:
        raise VisualDuplicateSourceChanged("Acquired source changed during visual duplicate observation")
    if not valid or abs(n-expected)>1:
        return None
    frames=frames[:n]
    frames.flags.writeable=False
    return _Packet(sha,float(dur),windows,frames)


def _geometry(a,b):
    """One fixed horizontal crop registration; no per-frame warp or time shift."""
    if a.shape[2]==b.shape[2]:
        return a,b,None,0,"same-aspect",1.,1.
    wide,small=(a,b) if a.shape[2]>b.shape[2] else (b,a)
    ww,sw=wide.shape[2],small.shape[2]
    # Unsupported same-aspect zoom / dynamic or extreme crops abstain.
    if sw<48 or sw/ww<.28:return None
    # The same registration must apply to the entire interval, not choose a
    # new attractive subject location in each frame. Ambiguous repeated
    # patterns cannot determine the crop coordinate.
    ids=np.linspace(0,len(wide)-1,min(12,len(wide)),dtype=int)
    def gray(frames):
        return cv2.cvtColor(np.median(frames[ids],axis=0).astype(np.uint8),cv2.COLOR_BGR2GRAY)
    scores=cv2.matchTemplate(gray(wide),gray(small),cv2.TM_CCOEFF_NORMED)[0]
    if not np.all(np.isfinite(scores)):return None
    left=int(np.argmax(scores));score=float(scores[left])
    alternatives=np.abs(np.arange(len(scores))-left)>3
    gap=score-float(np.max(scores[alternatives],initial=-1.))
    if score<.985 or gap<.025:return None
    crop=wide[:,:,left:left+sw,:]
    if a is wide:return crop,small,wide,left,"fixed-horizontal-crop",score,gap
    return small,crop,wide,left,"fixed-horizontal-crop",score,gap


def _match(a,b):
    """Strict dense appearance + motion agreement; no generic perceptual hash."""
    if a.shape[0]!=b.shape[0] or len(a)<60:
        return None
    aligned=_geometry(a,b)
    if aligned is None:return None
    A,B,wide,left,mode,corr,gap=aligned
    # Cheap early rejection, followed by every sample in the actual interval.
    # A static background can hide different foreground motion in a global
    # average; require both localized appearance and directed differences.
    def picture(a,b):
        err=np.abs(a.astype(np.int16)-b.astype(np.int16))
        mean=float(err.mean());p99=float(np.percentile(err.max(axis=2),99))
        return err,mean,p99
    for i in np.linspace(0,len(A)-1,min(5,len(A)),dtype=int):
        _,mean,p99=picture(A[i],B[i])
        if mean>3. or p99>28.:return None
    min_motion=1.;max_delta=max_dynamic=max_mean=max_p99=0.
    motion_counts=[0,0,0];moving=0;outside_total=whole_total=0
    kernel=np.ones((3,3),np.uint8)
    for i,(fa,fb) in enumerate(zip(A,B)):
        err,mean,p99=picture(fa,fb)
        if mean>3. or p99>28.:return None
        max_mean=max(max_mean,mean);max_p99=max(max_p99,p99)
        if i==0:continue
        da=fa.astype(np.int16)-A[i-1]
        db=fb.astype(np.int16)-B[i-1]
        ma=np.max(np.abs(da),axis=2)>12
        mb=np.max(np.abs(db),axis=2)>12
        union=ma|mb
        if wide is not None:
            dw=np.max(np.abs(wide[i].astype(np.int16)-wide[i-1]),axis=2)>12
            whole=int(dw.sum())
            outside=int(dw[:,:left].sum()+dw[:,left+A.shape[2]:].sum())
            # A matching cropped region is not the whole action if an
            # independent moving subject/event is visible outside it.
            if outside>max(4,.10*whole):return None
            whole_total+=whole;outside_total+=outside
        if union.sum()<max(12,.005*union.size):continue
        moving+=1;motion_counts[min(2,3*(i-1)//(len(A)-1))]+=1
        ma_d=cv2.dilate(ma.astype(np.uint8),kernel)>0
        mb_d=cv2.dilate(mb.astype(np.uint8),kernel)>0
        support=min(float((ma&mb_d).sum())/max(1,ma.sum()),
                    float((mb&ma_d).sum())/max(1,mb.sum()))
        denom=max(1.,.5*(float(np.abs(da[union]).mean())+float(np.abs(db[union]).mean())))
        delta=float(np.abs(da[union]-db[union]).mean())/denom
        dynamic=float(err[union].mean())
        if support<.90 or delta>.35 or dynamic>10.:return None
        min_motion=min(min_motion,support);max_delta=max(max_delta,delta);max_dynamic=max(max_dynamic,dynamic)
    if moving<max(24,math.ceil(.35*(len(A)-1))) or min(motion_counts)<6:
        return None  # quiet/repetitive static content is not confident temporal identity
    if wide is not None and (whole_total==0 or outside_total/whole_total>.05):
        return None
    return dict(geometry=mode,samples=len(A),moving_pairs=moving,
                max_mean=round(max_mean,6),max_p99=round(max_p99,6),
                min_motion_support=round(float(min_motion),6),max_motion_delta=round(max_delta,6),
                max_dynamic_error=round(max_dynamic,6),crop_correlation=round(corr,6),
                crop_margin=round(gap,6),outside_motion=round(outside_total/max(1,whole_total),6))


def _frame_index(t):
    i=round(t*CLOCK)
    return i if abs(t*CLOCK-i)<=1e-6 else None


def _contained(first,second,short):
    """Find one fully measured integer local offset; no offset guessed from metadata.

    Only an existing longer qualified anchor and an entire shorter
    qualified window, same-aspect and frame-lattice aligned. Five actual
    endpoint/interior samples cheaply reject impossible offsets using the
    *same* strict appearance gates; every remaining offset receives the
    full dense test. Too many candidates or >1 full match abstains.
    """
    if first.frames.shape[1:]!=second.frames.shape[1:]:
        return None
    ib,jb=map(_frame_index,short)
    if ib is None or jb is None or not 0<=ib<jb<=len(second.frames) or jb-ib<60:
        return None
    length=jb-ib
    fb=second.frames[ib:jb]
    sample_ids=np.linspace(0,length-1,5,dtype=int)
    samples=[(j,fb[j].astype(np.int16)) for j in sample_ids]
    candidates=[]
    for anchor in first.windows:
        ia,ja=map(_frame_index,anchor)
        if ia is None or ja is None or not 0<=ia<ja<=len(first.frames) or ja-ia<=length:
            continue
        for k in range(ia,ja-length+1):
            good=True
            for j,small in samples:
                err=np.abs(first.frames[k+j].astype(np.int16)-small)
                if float(err.mean())>3. or float(np.percentile(err.max(axis=2),99))>28.:
                    good=False;break
            if good:
                candidates.append((anchor,k))
                if len(candidates)>MAX_OFFSET_CANDIDATES:return None
    accepted=None
    for anchor,k in candidates:
        fa=first.frames[k:k+length]
        m=_match(fa,fb)
        if m is None:continue
        if accepted is not None:return None
        accepted=(anchor,k,m)
    if accepted is None:return None
    anchor,k,m=accepted
    matched=(k/CLOCK,(k+length)/CLOCK);offset=k-ib
    m=dict(m,geometry="shifted-contained",anchor_matched_window=list(matched),
           offset_frames=offset,preliminary_offsets=len(candidates),accepted_offsets=1)
    fa=first.frames[k:k+length]
    digest=hashlib.sha256()
    digest.update(repr((first.sha,second.sha,first.duration,second.duration,anchor,short,
                        matched,offset,CLOCK,fa.shape,fb.shape,m)).encode("utf-8"))
    digest.update(memoryview(fa).cast("B"));digest.update(memoryview(fb).cast("B"))
    edge=VisualDuplicateEdge(first.sha,second.sha,first.duration,second.duration,anchor,short,
                             digest.hexdigest(),m["samples"],m["moving_pairs"],m["geometry"],
                             matched,offset)
    return edge,m


def direct_edges(first,second):
    """Exact local windows or unambiguous full shorter-window containment."""
    if not isinstance(first,_Packet) or not isinstance(second,_Packet) or first.sha==second.sha:
        return []
    same_clock=abs(first.duration-second.duration)<=1/CLOCK and len(first.frames)==len(second.frames)
    out=[]
    for window in first.windows if same_clock else ():
        if window not in second.windows or window[1]-window[0]<MIN_WINDOW:
            continue
        a,b=window
        i,j=int(math.ceil(a*CLOCK-1e-8)),int(math.floor(b*CLOCK+1e-8))
        if not 0<=i<j<=len(first.frames) or j-i<60:continue
        fa,fb=first.frames[i:j],second.frames[i:j]
        measurement=_match(fa,fb)
        if measurement is None:continue
        # Bind the direct evidence to the exact sampled pictures, local
        # clock and both immutable acquired file identities. Store only its
        # digest/statistics, never pixels in a receipt or durable library.
        digest=hashlib.sha256()
        digest.update(repr((first.sha,second.sha,first.duration,second.duration,window,
                            CLOCK,fa.shape,fb.shape,measurement)).encode("utf-8"))
        digest.update(memoryview(fa).cast("B"));digest.update(memoryview(fb).cast("B"))
        edge=VisualDuplicateEdge(first.sha,second.sha,first.duration,second.duration,window,window,
                                 digest.hexdigest(),measurement["samples"],measurement["moving_pairs"],
                                 measurement["geometry"])
        out.append((edge,measurement))
    # Never infer a partial shorter interval or discard a longer anchor.
    # This optional extension is directionally limited to a new shorter
    # window fully contained in an actual previously retained anchor.
    matched={edge.second_window for edge,_ in out}
    for short in second.windows:
        if short in matched or short[1]-short[0]<MIN_WINDOW:continue
        proof=_contained(first,second,short)
        if proof is not None:out.append(proof)
    return out


class DuplicateWindowIndex:
    """Bounded ephemeral per-acquisition cache; never a source catalog."""
    def __init__(self):
        self.packets=[];self.edges=[];self.measurements=[];self.bytes=0;self.reviewed=set()

    def observe(self,path,info,receipt,decode,deadline=None):
        """Review one already qualified immutable returned file; no I/O beyond it."""
        if deadline is not None and time.monotonic()>=deadline:return []
        if not isinstance(receipt,dict):return []
        sha=receipt.get("sha256")
        if not isinstance(sha,str) or sha in self.reviewed or len(self.reviewed)>=MAX_EDGES:return []
        try:
            packet=_packet(path,info,receipt,decode)
        except VisualDuplicateSourceChanged:
            raise
        except (OSError,ValueError,TypeError,MemoryError,cv2.error,subprocess.SubprocessError):
            return []
        if packet is None or packet.frames.nbytes>MAX_BYTES:return []
        self.reviewed.add(packet.sha)
        added=[]
        for old in self.packets:
            if len(self.edges)>=MAX_EDGES or (deadline is not None and time.monotonic()>=deadline):
                break
            try:
                matches=direct_edges(old,packet)
            except (ValueError,TypeError,MemoryError,cv2.error):
                continue
            for edge,measurement in matches:
                if len(self.edges)>=MAX_EDGES:break
                self.edges.append(edge);self.measurements.append(measurement);added.append(edge)
        # A fully matched reupload stays a candidate, but needs no redundant
        # cached pixels. Keep the *actual direct anchor* for later reuploads
        # instead of evicting it into a chain of ambiguous indirect matches.
        # If only some windows match, retain evidence for its unmatched
        # windows, not the already-proved duplicates.
        matched={edge.second_window for edge in added}
        unmatched=tuple(w for w in packet.windows if w not in matched)
        if not unmatched:return added
        packet=_Packet(packet.sha,packet.duration,unmatched,packet.frames)
        while self.packets and (len(self.packets)>=MAX_PACKETS or self.bytes+packet.frames.nbytes>MAX_BYTES):
            self.bytes-=self.packets.pop(0).frames.nbytes
        self.packets.append(packet);self.bytes+=packet.frames.nbytes
        return added
