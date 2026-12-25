"""Independent output measurements, limited to visible transitions and audible energy."""
import re
import math
import numpy as np


def watch(frames, samples, fps, timeline):
    n = len(frames)
    gray = frames.astype(np.float32)
    detail = np.abs(np.diff(gray,axis=2)).mean((1,2))
    washed = ((gray>242)|(gray<8)).mean((1,2))
    change = np.r_[0,np.abs(np.diff(gray,axis=0)).mean((1,2))]
    stereo = samples.reshape(-1,2)
    power = np.add.reduceat((stereo**2).mean(1),np.arange(0,len(stereo),480)) / 480
    attack = np.maximum(0,np.diff(np.sqrt(power),prepend=0))
    scale = np.percentile(attack,98)+1e-7
    joins=[]
    for i,shot in enumerate(timeline[1:],1):
        k=round(shot['t0']*fps)
        r=max(1,round(.09*fps))
        if k<2*r or k+2*r>=n:
            continue
        neighborhood=slice(k-r,k+r)
        shoulders=np.r_[detail[k-2*r:k-r],detail[k+r:k+2*r]]
        loss=max(0,1-detail[neighborhood].min()/(np.median(shoulders)+.01))
        bloom=max(0,washed[neighborhood].max()-np.median(washed[k-2*r:k+2*r]))
        j=round(k/fps*100)
        accent=min(1.,float(attack[max(0,j-4):j+6].max(initial=0)/scale))
        jump=float(change[neighborhood].max()/128)
        cost=float(loss+.7*bloom+.35*jump*(1-accent))
        joins.append(dict(index=i,time_s=round(k/fps,4),kind=shot.get('tin'),cost=round(cost,4),
                          accent=round(accent,3),detail_loss=round(float(loss),3)))
    decorated=[x for x in joins if x['kind'] in ('flash','zoom','whip','blur','dip','spin') and x['cost']>.22]
    return dict(joins=joins,weak=max(decorated,key=lambda j:j['cost'],default=None),
                mean_cost=round(float(np.mean([x['cost'] for x in joins])),4) if joins else 0,
                shot_evidence=motion_evidence(change,detail,attack,scale,fps,timeline))


def verified_source_audio(metrics):
    proof=metrics.get("source_audio_proof")
    digest=metrics.get("audio_hash")
    return bool(metrics.get("soundtrack_required") is False and not metrics.get("silent")
                and not metrics.get("soundtrack_quality_issue")
                and not (metrics.get("soundtrack") or {}).get("verified")
                and isinstance(proof,dict) and proof.get("verified") is True
                and proof.get("has_signal") is True
                and type(proof.get("windows")) is int and proof["windows"]>0
                and isinstance(proof.get("sha256"),str) and re.fullmatch(r"[a-f0-9]{64}",proof["sha256"])
                and isinstance(digest,str) and re.fullmatch(r"[a-f0-9]{64}",digest))


def audio_preserved(metrics):
    """Require the intended audio: decoded silence, soundtrack or source proof."""
    if metrics.get("intentional_silence"):
        return bool(metrics.get("silent"))
    return bool((metrics.get("soundtrack",{}).get("verified") and not metrics.get("silent"))
                or verified_source_audio(metrics))


def accept(old,new,index):
    before={j['index']:j for j in old['watch']['joins']}
    after={j['index']:j for j in new['watch']['joins']}
    if set(before)!=set(after) or index not in before:
        return False
    if (not audio_preserved(old) or not audio_preserved(new)
            or bool(new.get("intentional_silence"))!=bool(old.get("intentional_silence"))
            or new['frames']!=old['frames']):
        return False
    if verified_source_audio(old) or verified_source_audio(new):
        if (not verified_source_audio(old) or not verified_source_audio(new)
                or old["source_audio_proof"]!=new["source_audio_proof"]):
            return False
    if any(new[k]>old[k] for k in ('av_length_gap_s','over_full_scale','video_error_s')):
        return False
    if any(set(new['faults_s'][k])-set(v) for k,v in old['faults_s'].items()):
        return False
    if any(count>old.get("black_flicker_counts",{}).get(k,0)
           for k,count in new.get("black_flicker_counts",{}).items()):
        return False
    if new['near_static_s']!=old['near_static_s'] or new['audio_hash']!=old['audio_hash']:
        return False
    return (after[index]['cost']+.08<before[index]['cost'] and new['watch']['mean_cost']<old['watch']['mean_cost']
            and all(after[i]['cost']<=before[i]['cost']+.05 for i in before))


def quarter_motion_difference(gray, window):
    """Preserve the quarter-lag hold test, except for measured return motion.

    A moving subject can return to the same pose after exactly one window
    (e.g. a revolving wheel during a velocity ramp). A low endpoint delta
    does not establish a freeze if three disjoint frame pairs inside that
    very window each show strong spatial change. Using disjoint pairs keeps
    a single transient frame from vetoing a real hold; subtracting the mean
    delta prevents a uniform exposure pulse from masquerading as movement.
    Ambiguous, weak and too-short evidence retains the existing QC result.
    """
    length=len(gray)-window
    change=np.abs(gray[window:]-gray[:length]).mean((1,2))
    indices=np.flatnonzero(change<.5)
    if window<5 or not len(indices):
        return change
    a,b=window//3,2*window//3
    weakest=np.full(len(indices),np.inf,dtype=np.float32)
    for first,last in ((0,a),(a+1,b),(b+1,window)):
        if first>=last:
            return change
        diff=gray[indices+last]-gray[indices+first]
        diff-=diff.mean((1,2),keepdims=True)
        np.minimum(weakest,np.abs(diff).mean((1,2)),out=weakest)
    proven=weakest>=2.0  # four times the existing 0.5-gray-level hold threshold
    change[indices[proven]]=weakest[proven]
    return change


def black_timing(style, end_card=False):
    """The actual renderer's global fade/break timing, not a whole-shot exemption."""
    opening=0. if style.get("loop") else float(style.get("fade_in",.35))
    closing=max(0. if style.get("loop") else .45,1.4 if end_card else 0.)
    return opening,closing,0.


def unexpected_black_spans(dark, timeline, fps, total, breaks, end_card=False, policy=None):
    """Existing long-run gate, with no additional brief constraint."""
    return black_evidence(dark,timeline,fps,total,breaks,end_card,policy)[0]


def black_evidence(dark, timeline, fps, total, breaks, end_card=False, policy=None,
                   *, frames=None, no_flash=False):
    """Long residual black runs and independently confirmed brief violations.

    Shot ownership uses the same cumulative writer clock. Only an explicit
    no-flash brief admits the additional recurrent short-black test. Reuse
    the existing flashcut jump/return and picture-similarity thresholds;
    neither a single short darkness nor a different scene proves flicker.
    Planned dark intervals still apply exactly, never a whole-shot midpoint.
    """
    from .timing import frame_counts
    dark=np.asarray(dark,dtype=bool)
    if not len(dark) or not timeline:
        return [],[]
    opening,closing,pad=policy if policy is not None else (.5,1.5 if end_card else .6,.05)
    owner=np.full(len(dark),-1,dtype=np.int32)
    permitted=np.ones(len(dark),dtype=bool)
    residual=dark.copy()
    bounds={}
    offset=0
    for k,(shot,count) in enumerate(zip(timeline,frame_counts([p["dur"] for p in timeline],fps))):
        end=min(len(dark),offset+count)
        if end<=offset:
            break
        local=np.arange(end-offset,dtype=float)/fps
        # Global overlays use the exact writer frame clock (done/FPS).
        gt=(offset+np.arange(end-offset,dtype=float))/fps
        allowed=np.zeros(len(local),dtype=bool)
        if opening>0:
            allowed|=gt<opening
        if closing>0:
            allowed|=gt>total-closing
        for a,b in breaks:
            allowed|=(gt>=a-pad)&((gt<=b+pad) if pad else (gt<b))
        if shot.get("card") or shot.get("ref_dark"):
            allowed[:]=True
        else:
            for h in shot.get("hits",()):
                if isinstance(h,(list,tuple)) and len(h)>=3 and h[1]=="black":
                    # Precisely the effect renderer's active frame interval.
                    allowed|=(local>=h[0])&(local<h[0]+h[2]/fps)
        owner[offset:end]=k
        permitted[offset:end]=allowed
        bounds[k]=(offset,end)
        residual[offset:end]&=~allowed
        offset+=count
    residual[owner<0]=False  # independent frame-count QC handles unmatched frames
    edges=np.flatnonzero(np.diff(np.r_[False,residual,False]))
    spans=[]
    recurrent={}
    gray=np.asarray(frames,dtype=np.float32) if no_flash and frames is not None else None
    if gray is not None and (gray.ndim!=3 or len(gray)!=len(dark)):
        gray=None
    for a,b in edges.reshape(-1,2):
        k=int(owner[a])
        if (b-a)/fps+1e-9<.2:
            if gray is None:
                continue
            start,end=bounds[k]
            if a<=start or b>=end or dark[a-1] or dark[b] or permitted[a-1] or permitted[b]:
                continue  # no comparison through another shot, planned break or unresolved dark shoulder
            shot=timeline[k]
            if (shot.get("zoom") in ("shake","crash")
                    or any(shot.get(key) not in (None,"","hard") for key in ("tin","tout"))
                    or any(shot.get(key) for key in
                           ("tmpl","flash","rgb","ramp","fx3d","echo","flicker","glitch"))):
                continue  # only a plain observed return inside a shot, not a styled effect
            planned=False
            for hit in shot.get("hits",()) or ():
                if not isinstance(hit,(list,tuple)) or len(hit)<3:
                    planned=True;break  # insufficient effect evidence
                if hit[1] not in ("black","strobe","exposure","look","glitch","freeze","hold"):
                    continue
                try:
                    t,n=float(hit[0]),float(hit[2])
                    if not np.isfinite(t) or not np.isfinite(n) or n<0:
                        planned=True;break
                except (TypeError,ValueError,OverflowError):
                    planned=True;break
                if (a-1-start)/fps<t+n/fps and (b-start)/fps>=t:
                    planned=True;break
            if planned:
                continue
            lo,hi=max(start,a-1-20),min(end-1,b+20)
            neighborhood=gray[lo:hi+1]
            if not np.isfinite(neighborhood).all():
                continue
            change=np.abs(np.diff(neighborhood,axis=0)).mean((1,2))
            ordinary=(~dark[lo:hi]&~dark[lo+1:hi+1]&~permitted[lo:hi]&~permitted[lo+1:hi+1])
            local=change[ordinary]
            jump=min(float(change[a-1-lo]),float(change[b-1-lo]))
            if len(local)<3 or jump<max(22.,5.*float(np.median(local))):
                continue
            before,after=gray[a-1],gray[b]
            if float(np.abs(after-before).mean())>=.5*jump:
                continue
            # The existing .96 repeated-picture threshold corroborates the
            # return structurally; uniform flashes or unrelated scenes abstain.
            left,right=before-before.mean(),after-after.mean()
            if min(float(left.std()),float(right.std()))<=3.:
                continue
            likeness=float(np.sum(left*right)/(np.linalg.norm(left)*np.linalg.norm(right)))
            if likeness<=.96:
                continue
            recurrent.setdefault(k,[]).append((round(float(a/fps),4),round(float((b-a)/fps),4),k))
            continue
        # Attribute all actual shot intersections of this continuous visible
        # defect. Do not lose a cut-spanning run whose two sides are <.2s.
        cuts=np.r_[a,a+1+np.flatnonzero(np.diff(owner[a:b])),b]
        for start,end in zip(cuts,cuts[1:]):
            spans.append((round(float(start/fps),4),round(float((end-start)/fps),4),int(owner[start])))
    flicker=sorted(span for rows in recurrent.values() if len(rows)>=2 for span in rows)
    return spans,flicker


def black_lengths(qc):
    lengths={}
    for _,duration,k in qc.get("black_spans",()):
        if k in qc.get("black",()) and np.isfinite(duration) and duration>0:
            lengths[k]=lengths.get(k,0.)+float(duration)
    return lengths


def black_flicker_counts(qc):
    counts={}
    for _,duration,k in qc.get("black_flicker_spans",()):
        if k in qc.get("black",()) and np.isfinite(duration) and duration>0:
            counts[k]=counts.get(k,0)+1
    return counts


def accept_shot_repair(before, after):
    """Keep a repaired render only when measured defects improve without new defects."""
    keys = ('frozen', 'black', 'flashcut', 'repeat', 'soft')
    if any(str(n).startswith("video check failed") for n in after.get("notes",())):
        return False
    old = {k: set(before.get(k, ())) for k in keys}
    new = {k: set(after.get(k, ())) for k in keys}
    if any(new[k] - old[k] for k in keys):
        return False
    # Shot counts alone cannot distinguish a half-second held frame from
    # two seconds. Compare the total independently measured hold length per
    # remaining defective shot, never trading a worse hold for improvement.
    before_holds,after_holds=freeze_lengths(before),freeze_lengths(after)
    comparable=old["frozen"]<=before_holds.keys() and new["frozen"]<=after_holds.keys()
    if comparable and any(after_holds[k]>before_holds[k]+.04 for k in new["frozen"]):
        return False
    # Removing a different black shot must not hide a worsened retained one.
    # Historical callers without span evidence retain the established gate.
    old_black,new_black=black_lengths(before),black_lengths(after)
    black_comparable=old["black"]<=old_black.keys() and new["black"]<=new_black.keys()
    if black_comparable and any(new_black[k]>old_black[k]+.04 for k in new["black"]):
        return False
    # A sub-.04s increase can still be an additional single-frame blink.
    # Preserve the separately proved recurrence count on retained shots.
    old_flicker,new_flicker=black_flicker_counts(before),black_flicker_counts(after)
    if any(count>old_flicker.get(k,0) for k,count in new_flicker.items()):
        return False
    if any(old[k] - new[k] for k in keys):
        return True
    return comparable and any(before_holds[k]-after_holds[k]>=.15 for k in new["frozen"])


def freeze_lengths(qc):
    lengths={}
    for t,d,k,cause in qc.get("freeze_causes",()):
        if k in qc.get("frozen",()) and cause!="intentional" and np.isfinite(d) and d>0:
            lengths[k]=lengths.get(k,0.)+float(d)
    return lengths


def mark_callback(origin, callback, slot):
    """Record only an actual planner-created reuse of the same source start."""
    try:
        start=float(origin["s"]);span=float(origin["span"]);reprise=float(callback["span"])
        if (type(slot) is not int or origin["src"]!=callback["src"] or start!=float(callback["s"])
                or not all(np.isfinite(v) for v in (start,span,reprise)) or min(span,reprise)<=0):
            return False
        origin["_callback_anchor"]=slot
        callback["_callback_origin"]=(slot,int(origin["src"]),start,span,reprise)
        return True
    except (TypeError,ValueError,KeyError,OverflowError):
        return False


def _planned_callback(a,b,ka,kb,anchors,callbacks):
    marker=b.get("_callback_origin")
    if not isinstance(marker,(list,tuple)) or len(marker)!=5 or type(marker[0]) is not int:
        return False
    token,source,start,span,reprise=marker
    if (anchors.get(token)!=[ka] or callbacks.get(token)!=[kb] or a.get("src")!=source
            or b.get("src")!=source):
        return False  # never exempt an ambiguous or reassigned origin
    try:
        return all(abs(float(x)-float(y))<=1e-6 for x,y in
                   ((a["s"],start),(b["s"],start),(a["span"],span),(b["span"],reprise)))
    except (TypeError,ValueError,KeyError,OverflowError):
        return False


def repeated_shot_evidence(frames,timeline,fps):
    """Confirm midpoint resemblance with bounded decoded temporal evidence.

    Shared backgrounds and matching static poses do not prove reused motion.
    Ambiguous or too-short shots abstain rather than trigger a source repair.
    A validated planner callback exempts only its exact intended reuse pair.
    """
    from .timing import frame_counts
    report=dict(midpoint_candidates=0,unconfirmed=0,intentional_callbacks=[])
    if not len(frames) or not timeline:
        return [],report
    signatures=[];offset=0;anchors={};callbacks={}
    for k,(shot,count) in enumerate(zip(timeline,frame_counts([p["dur"] for p in timeline],fps))):
        token=shot.get("_callback_anchor")
        if type(token) is int:
            anchors.setdefault(token,[]).append(k)
        marker=shot.get("_callback_origin")
        if isinstance(marker,(list,tuple)) and len(marker)==5 and type(marker[0]) is int:
            callbacks.setdefault(marker[0],[]).append(k)
        end=min(len(frames),offset+count)
        n=end-offset
        if n>0 and not shot.get("card") and not shot.get("dialogue"):
            indices=[offset+round((n-1)*f) for f in (.1,.3,.5,.7,.9)]
            images=np.asarray(frames[indices],dtype=np.float32).reshape(5,-1)
            centered=images-images.mean(1,keepdims=True)
            norms=np.linalg.norm(centered,axis=1)
            if norms[2]>1e-3:
                # Preserve a midpoint prefilter even for a sparse signature;
                # a single frame never authorizes a duplicate repair.
                midpoint=centered[2]/norms[2]
                temporal=None
                if n>=5 and len(set(indices))==5 and np.all(norms>1e-3):
                    picture=centered/norms[:,None]
                    motion=np.diff(images,axis=0)
                    motion-=motion.mean(1,keepdims=True)  # global exposure is not movement
                    magnitudes=np.abs(motion).mean(1)
                    mnorm=np.linalg.norm(motion,axis=1)
                    motion/=np.maximum(mnorm[:,None],1e-6)
                    temporal=(picture,motion,magnitudes)
                signatures.append((k,midpoint,temporal))
        offset+=count
    pairs=[]
    for x,(ka,mid_a,a) in enumerate(signatures):
        for y in range(x+1,len(signatures)):
            kb,mid_b,b=signatures[y]
            if kb-ka<2 or float(mid_a@mid_b)<=.96:
                continue
            report["midpoint_candidates"]+=1
            # The original midpoint threshold still applies to every sampled
            # picture; motion changes must independently agree in direction.
            if a is None or b is None or np.any(np.sum(a[0]*b[0],axis=1)<=.96):
                report["unconfirmed"]+=1;continue
            active=np.maximum(a[2],b[2])>=.5  # existing QC stillness scale
            if (int(active.sum())<2 or np.any(np.minimum(a[2],b[2])[active]<.5)
                    or np.any(np.sum(a[1]*b[1],axis=1)[active]<.8)):
                report["unconfirmed"]+=1;continue
            if _planned_callback(timeline[ka],timeline[kb],ka,kb,anchors,callbacks):
                report["intentional_callbacks"].append((ka,kb));continue
            pairs.append((ka,kb))
    return pairs,report


def shot_bounds(timeline, fps, n):
    """Actual decoded-frame windows; never label a transition as internal action."""
    for i,shot in enumerate(timeline):
        t0=float(shot.get("t0",0.))
        if i+1<len(timeline):
            t1=float(timeline[i+1].get("t0",t0+shot.get("dur",0.)))
        else:
            t1=min(n/fps,t0+float(shot.get("dur",n/fps-t0)))
        a=max(0,min(n,round(t0*fps)))
        b=max(a,min(n,round(t1*fps)))
        if b>a:
            yield i,shot,a,b


def motion_evidence(change, detail, attack, scale, fps, timeline):
    """Time-coded motion/energy observations, not semantic action recognition."""
    audio=np.asarray(attack)
    peaks=np.flatnonzero((audio>=max(.003,.65*scale)) &
                         (audio>=np.r_[0,audio[:-1]]) & (audio>=np.r_[audio[1:],0]))
    rows=[]
    for i,shot,a,b in shot_bounds(timeline,fps,len(change)):
        # Skip cut discontinuities and a short guard on both sides.
        guard=max(1,round(.06*fps))
        lo,hi=a+guard,b-guard
        segment=change[lo:hi]
        if len(segment)==0:
            rows.append(dict(index=i,start_s=round(a/fps,4),end_s=round(b/fps,4),
                             measured=False,reason="too short for internal motion"))
            continue
        p=lo+int(np.argmax(segment))
        q=float(np.percentile(segment,90))
        med=float(np.median(segment))
        row=dict(index=i,start_s=round(a/fps,4),end_s=round(b/fps,4),measured=True,
                 motion_p90=round(q,3),motion_median=round(med,3),
                 still_fraction=round(float(np.mean(segment<.35)),3),
                 mid_detail=round(float(detail[(a+b-1)//2]),3),
                 motion_peak_s=None,energy_onset_s=None,offset_ms=None)
        # A peak must be distinctive, not merely the largest among near-still frames.
        if float(change[p])>=max(1.5,1.30*med):
            t=p/fps
            row["motion_peak_s"]=round(t,4)
            nearby=peaks[(peaks/100>=a/fps)&(peaks/100<=b/fps)&(abs(peaks/100-t)<=.25)]
            if len(nearby):
                j=int(nearby[np.argmin(abs(nearby/100-t))])
                row.update(energy_onset_s=round(j/100,4),offset_ms=round((t-j/100)*1000,1))
        rows.append(row)
    return rows


def color_midpoint_sheet(video,entries,path,fallback_fps=30):
    """Show sampled rendered frames without drawing review labels on the picture.

    Entries are already selected in timeline order. The 34-pixel header is
    outside each complete image; gray NO FRAME slots are not video frames.
    The existing midpoint sampling, 384-pixel image width, five columns
    and JPEG quality are retained (fewer columns for fewer than five frames).
    Native decoded image aspect is preserved within the editor's supported
    formats. At most 40 pictures, each at most 384 x 768 plus its header.
    """
    import cv2
    cap=cv2.VideoCapture(str(video))
    tiles=[]
    try:
        fps=cap.get(cv2.CAP_PROP_FPS)
        if not np.isfinite(fps) or fps<=0:
            fps=fallback_fps
        if not np.isfinite(fps) or fps<=0:
            return None
        for row in entries[:40]:
            time=float(row["t0"])+float(row["dur"])/2
            if not np.isfinite(time) or time<0:
                continue
            cap.set(cv2.CAP_PROP_POS_FRAMES,int(time*fps))
            ok,frame=cap.read()
            if not ok or frame is None:
                continue
            h,w=frame.shape[:2]
            if not h or not w:
                continue
            if not .5<=w/h<=2:
                return None  # The editor's supported master formats are bounded.
            image=cv2.resize(frame,(384,int(384*h/w)))
            header=np.zeros((34,384,3),np.uint8)
            status=str(row.get("status") or "")
            cv2.putText(header,f"{row['t0']:.1f}s  {status}",(4,13),0,.42,
                        (80,255,80) if status.startswith(("REF MATCH","CONFIRMED")) else (40,40,255),1,cv2.LINE_AA)
            cv2.putText(header,str(row.get("source") or "")[:46],(4,28),0,.36,(230,230,230),1,cv2.LINE_AA)
            tile=np.vstack((header,image))
            if tiles and tile.shape!=tiles[0].shape:
                return None  # Do not silently stretch inconsistent frame geometry.
            tiles.append(tile)
    finally:
        cap.release()
    if not tiles:
        return None
    cols=min(5,len(tiles))
    while len(tiles)%cols:
        empty=np.full_like(tiles[0],128)
        cv2.putText(empty,"NO FRAME",(4,22),0,.55,(30,30,30),1,cv2.LINE_AA)
        tiles.append(empty)
    sheet=np.vstack([np.hstack(tiles[k:k+cols]) for k in range(0,len(tiles),cols)])
    return str(path) if cv2.imwrite(str(path),sheet,[cv2.IMWRITE_JPEG_QUALITY,85]) else None


def picture_detail(frame):
    """The existing QC raster and Laplacian, with contrast for matched comparison."""
    import cv2
    small=cv2.resize(frame,(160,90),interpolation=cv2.INTER_AREA)
    gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY) if small.ndim==3 else small
    return dict(laplacian=float(cv2.Laplacian(gray,cv2.CV_32F).var()),contrast=float(gray.var()))


def detail_reference(frame, output_frame, fps, shot):
    """Numeric sample of the actual intended raster, after creative effects."""
    h,w=frame.shape[:2]
    return dict(picture_detail(frame),frame=int(output_frame),fps=float(fps),size=[int(w),int(h)],
                source=int(shot["src"]),start=float(shot["s"]),span=float(shot["span"]))


def valid_detail_reference(ref, shot, frame, fps):
    if not isinstance(ref,dict) or type(ref.get("frame")) is not int or ref["frame"]!=frame:
        return False
    try:
        return (ref["fps"]==fps and ref["source"]==shot["src"] and
                abs(ref["start"]-float(shot["s"]))<=1e-6 and abs(ref["span"]-float(shot["span"]))<=1e-6
                and isinstance(ref["size"],list) and len(ref["size"])==2 and all(type(x) is int and x>0 for x in ref["size"])
                and all(type(ref[k]) in (int,float) and np.isfinite(ref[k]) and ref[k]>=0 for k in ("laplacian","contrast")))
    except (TypeError,ValueError,KeyError,OverflowError):
        return False


def matched_detail(ref, decoded):
    """Compare only a verified same-frame pair; contrast is not sharpness.

    Keep uncertain or textureless measurements separate from demonstrated
    preservation or severe loss. Thresholds are engineering checks, not a
    score of the artwork, and do not claim the source itself was in focus.
    """
    review=dict(before={k:round(ref[k],4) for k in ("laplacian","contrast")},
                after={k:round(decoded[k],4) for k in ("laplacian","contrast")})
    if min(ref["contrast"],decoded["contrast"])<16 or ref["laplacian"]<=1:
        return dict(review,status="insufficient matched texture",retention=None)
    retention=(decoded["laplacian"]/decoded["contrast"])/(ref["laplacian"]/ref["contrast"])
    review["retention"]=round(retention,4)
    if retention>=.75:
        review["status"]="matched detail preserved"
    elif ref["laplacian"]>=25 and retention<.2 and decoded["laplacian"]<.3*ref["laplacian"]:
        review["status"]="severe matched detail loss"
    else:
        review["status"]="uncertain matched detail"
    return review


def temporal_sheet(frames,fps,timeline,path,max_rows=12,*,display_aspect=None):
    """Four time samples per shot, with the encoded master's display geometry.

    The QC signal deliberately uses a fixed low-resolution raster. Do not
    present that analysis shape to a vision critic as the actual framing.
    This restores aspect only; high-frequency detail lost in QC is not recovered.
    """
    from PIL import Image,ImageDraw
    bounds=list(shot_bounds(timeline,fps,len(frames)))
    if not bounds:
        return None
    if len(bounds)>max_rows:
        bounds=[bounds[k] for k in np.unique(np.linspace(0,len(bounds)-1,max_rows,dtype=int))]
    ratio=frames.shape[2]/frames.shape[1] if display_aspect is None else display_aspect
    if not np.isfinite(ratio) or not .125<=ratio<=8:
        raise ValueError('Unsupported display aspect for review')
    # Same per-tile area budget as legacy 144x81; never stretch to fill a cell.
    w=max(1,min(144,round((144*81*ratio)**.5),round(144*ratio)))
    h=max(1,min(144,round(w/ratio)))
    gap,label=5,17
    cell=max(96,w)  # space for the timestamp even on very narrow masters
    canvas=Image.new("RGB",(4*cell+5*gap,len(bounds)*(h+label+gap)+gap),(18,18,18))
    draw=ImageDraw.Draw(canvas)
    for row,(i,shot,a,b) in enumerate(bounds):
        top=gap+row*(h+label+gap)
        for col,fraction in enumerate((.1,.35,.65,.9)):
            k=a+min(b-a-1,round((b-a-1)*fraction))
            left=gap+col*(cell+gap)
            tile=Image.fromarray(frames[k]).convert("RGB").resize((w,h),Image.Resampling.BILINEAR)
            canvas.paste(tile,(left+(cell-w)//2,top+label))
            draw.text((left+1,top),f"{i} @ {k/fps:.2f}s",fill=(255,255,255))
    canvas.save(path,format="JPEG",quality=82)
    return str(path)


# Model-facing reviews have a separate, fixed raster budget. The user's
# full-size color diagnostic remains unchanged.
REVIEW_SEQUENCE_AREA=96*54
REVIEW_COLOR_AREA=192*108
REVIEW_MAX_COLOR_SAMPLES=8     # unchanged time-spanning baseline
REVIEW_EXTRA_COLOR_SHOTS=4    # only wholly absent writer-shot color representatives
REVIEW_MAX_CANDIDATE_PIXELS=850_000
REVIEW_MAX_PAIR_PIXELS=1_700_000


def compact_review_tile(display_aspect,*,color=False):
    if not np.isfinite(display_aspect) or not .5<=display_aspect<=2:
        raise ValueError('Unsupported compact review display aspect')
    area=REVIEW_COLOR_AREA if color else REVIEW_SEQUENCE_AREA
    # Fixed tile area across portrait and landscape, preserve the displayed
    # aspect. The sequence raster cannot gain detail by mere upscaling.
    w=max(1,round((area*display_aspect)**.5))
    h=max(1,round(w/display_aspect))
    return w,h


def compact_color_columns(count):
    # Nine actual tiles fit 3x3 rather than paying for three empty cells.
    # Preserve the existing layout/bytes for every baseline-size color sheet.
    return 3 if count==9 else min(4,count)


def compact_review_image_size(tile,count,*,color=False):
    w,h=tile
    cols=compact_color_columns(count) if color else 4
    rows=(count+cols-1)//cols
    return cols*max(96,w)+(cols+1)*5, rows*(h+17+5)+5


def color_sample_plan(samples,max_samples=REVIEW_MAX_COLOR_SAMPLES):
    """Time-span actual sequence samples, including both endpoints."""
    if (not isinstance(samples,list) or len(samples)<2 or samples!=sorted(set(samples))
            or type(max_samples) is not int or not 2<=max_samples<=REVIEW_MAX_COLOR_SAMPLES):
        raise ValueError('Invalid compact color sample plan')
    if len(samples)<=max_samples:
        return list(samples)
    selected={samples[0],samples[-1]}
    while len(selected)<max_samples:
        selected.add(max((f for f in samples if f not in selected),key=lambda f:min(abs(f-x) for x in selected)))
    return sorted(selected)


def color_review_sample_plan(coverage):
    """Retain every baseline color sample; add only missing writer-shot views.

    Every addition is an actual existing sequence sample from that otherwise
    grayscale-only shot. Prefer the shortest omitted shot, then writer order,
    and its nearest actual midpoint. The candidate/pair pixel limits remain
    unchanged, as do the grayscale inventory and native color tile geometry.
    """
    samples=coverage["sample_frames"]
    owners=coverage["sample_shots"]
    counts=coverage["shot_frame_counts"]
    if (not isinstance(counts,list) or not counts or len(counts)>48
            or any(type(c) is not int or c<1 for c in counts)
            or not isinstance(samples,list) or not 2<=len(samples)<=48
            or not all(type(f) is int and 0<=f<sum(counts) for f in samples)
            or samples[0]!=0 or samples[-1]!=sum(counts)-1
            or not isinstance(owners,list) or len(owners)!=len(samples)):
        raise ValueError("Invalid actual color shot inventory")
    baseline=color_sample_plan(samples)
    ends=np.cumsum(counts);starts=np.r_[0,ends[:-1]]
    expected=[int(np.searchsorted(ends,f,side="right")) for f in samples]
    if owners!=expected or set(owners)!=set(range(len(counts))):
        raise ValueError("Incomplete actual writer-shot inventory")
    aspect=coverage["display_aspect"]
    seq_tile=compact_review_tile(aspect);color_tile=compact_review_tile(aspect,color=True)
    seq_pixels=math.prod(compact_review_image_size(seq_tile,len(samples)))
    chosen=set(baseline)
    lookup=dict(zip(samples,owners))
    missing=set(range(len(counts)))-{lookup[f] for f in baseline}
    for shot in sorted(missing,key=lambda k:(counts[k],k)):
        if len(chosen)>=len(baseline)+REVIEW_EXTRA_COLOR_SHOTS:
            break
        if seq_pixels+math.prod(compact_review_image_size(color_tile,len(chosen)+1,color=True))>REVIEW_MAX_CANDIDATE_PIXELS:
            break
        mid=(starts[shot]+ends[shot]-1)/2.
        representative=min((f for f,k in zip(samples,owners) if k==shot),key=lambda f:(abs(f-mid),f))
        chosen.add(representative)
    return sorted(chosen)


def sequence_sample_plan(counts,fps,max_samples=48):
    """Deterministic bounded allocation; every short shot survives if feasible."""
    if (not isinstance(counts,list) or not counts or any(type(c) is not int or c<1 for c in counts)
            or sum(counts)<2 or not np.isfinite(fps) or fps<=0 or type(max_samples) is not int or not 2<=max_samples<=48):
        raise ValueError('Invalid sequence sample plan')
    n=sum(counts)
    budget=min(max_samples,max(4*len(counts),int(np.ceil(n/fps*4))+1))
    ends=np.cumsum(counts)
    starts=np.r_[0,ends[:-1]]
    if n<=budget:
        samples=list(range(n))
    elif len(counts)<=budget:
        chosen={0,n-1}
        # Every interior shot gets a frame, including a one-frame insert.
        # For edge shots the genuine first/last frame is their representative.
        chosen.update(int(a+(b-a-1)//2) for a,b in zip(starts[1:-1],ends[1:-1]))
        while len(chosen)<budget:
            order=sorted(chosen)
            a,b=max(zip(order,order[1:]),key=lambda pair:pair[1]-pair[0])
            if b-a<=1:break
            chosen.add((a+b)//2)
        samples=sorted(chosen)
    else:
        # A long rapid montage cannot fit all shot windows in this review
        # budget. Keep an honest time-spanning sheet but do not use it to pick
        # a global visual winner (technical comparison remains available).
        samples=[int(k) for k in np.unique(np.rint(np.linspace(0,n-1,budget)).astype(int))]
    shot_ids=[int(np.searchsorted(ends,k,side='right')) for k in samples]
    return samples,shot_ids


def sequence_review(frames,fps,timeline,path,*,display_aspect=None,max_samples=48):
    """Bounded chronological views of the actual encoded master, not highlights.

    Include the actual opening and final frames and at least one frame from
    every actual writer-allocated shot when the budget permits. Spend spare
    tiles on the largest unsampled time gaps. An incomplete shot inventory is
    explicitly marked, never permission to judge a full edit from highlights.
    """
    import hashlib
    from pathlib import Path
    from PIL import Image,ImageDraw
    from .timing import frame_counts
    n=len(frames)
    if n<2 or not np.isfinite(fps) or fps<=0 or type(max_samples) is not int or not 2<=max_samples<=48:
        raise ValueError('Invalid decoded sequence review clock or budget')
    durations=[float(p['dur']) for p in timeline]
    if not durations or any(not np.isfinite(d) or d<=0 for d in durations):
        raise ValueError('Invalid decoded sequence shot windows')
    counts=frame_counts(durations,fps)
    if sum(counts)!=n:
        raise ValueError('Writer shot windows do not match decoded sequence')
    samples,shot_ids=sequence_sample_plan(counts,fps,max_samples)
    ratio=frames.shape[2]/frames.shape[1] if display_aspect is None else display_aspect
    # Native QC-area tiles (not 2.25x cosmetic upsampling) within the same
    # maximum 12x4 grid. The actual sample schedule does not change.
    w,h=compact_review_tile(ratio)
    gap,label=5,17
    cell=max(96,w)
    rows=(len(samples)+3)//4
    canvas=Image.new('RGB',compact_review_image_size((w,h),len(samples)),(18,18,18))
    draw=ImageDraw.Draw(canvas)
    for i,(frame,shot) in enumerate(zip(samples,shot_ids)):
        row,col=divmod(i,4);top=gap+row*(h+label+gap);left=gap+col*(cell+gap)
        tile=Image.fromarray(frames[frame]).convert('RGB').resize((w,h),Image.Resampling.BILINEAR)
        canvas.paste(tile,(left+(cell-w)//2,top+label))
        draw.text((left+1,top),f'{frame/fps:.2f}s S{shot}',fill=(255,255,255))
    canvas.save(path,format='JPEG',quality=82)
    coverage=dict(schema=1,frames=n,fps=float(fps),duration_s=round(n/fps,6),shot_count=len(counts),shot_frame_counts=counts,
                  sample_frames=samples,sample_shots=shot_ids,sample_times_s=[round(k/fps,6) for k in samples],
                  represented_shots=len(set(shot_ids)),complete_shot_coverage=len(set(shot_ids))==len(counts),
                  max_gap_frames=max(b-a for a,b in zip(samples,samples[1:])),display_aspect=float(ratio),
                  tile_size=[w,h],image_size=list(canvas.size),image_pixels=canvas.width*canvas.height,
                  sample_decode_sha256=hashlib.sha256(np.ascontiguousarray(frames[samples]).tobytes()).hexdigest(),
                  image_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())
    return str(path),coverage


def compact_color_review(rgb,coverage,path):
    """Actual decoded color subset; no user diagnostic headers or extra crops."""
    import hashlib
    from pathlib import Path
    from PIL import Image,ImageDraw
    indices=color_review_sample_plan(coverage)
    w,h=compact_review_tile(coverage['display_aspect'],color=True)
    if rgb.shape!=(len(indices),h,w,3) or rgb.dtype!=np.uint8:
        raise ValueError('Incomplete exact decoded color samples')
    fps=coverage['fps']
    owners=dict(zip(coverage['sample_frames'],coverage['sample_shots']))
    gap,label=5,17
    cell=max(96,w);cols=compact_color_columns(len(indices));rows=(len(indices)+cols-1)//cols
    canvas=Image.new('RGB',compact_review_image_size((w,h),len(indices),color=True),(18,18,18))
    draw=ImageDraw.Draw(canvas)
    for i,frame in enumerate(indices):
        row,col=divmod(i,cols);top=gap+row*(h+label+gap);left=gap+col*(cell+gap)
        canvas.paste(Image.fromarray(rgb[i]),(left+(cell-w)//2,top+label))
        draw.text((left+1,top),f'{frame/fps:.2f}s S{owners[frame]}',fill=(255,255,255))
    canvas.save(path,format='JPEG',quality=86)
    color=dict(schema=1,frames=coverage['frames'],fps=fps,display_aspect=coverage['display_aspect'],
              sample_frames=indices,sample_times_s=[round(k/fps,6) for k in indices],
              sample_shots=[owners[k] for k in indices],tile_size=[w,h],image_size=list(canvas.size),
              image_pixels=canvas.width*canvas.height,
              sample_decode_sha256=hashlib.sha256(np.ascontiguousarray(rgb).tobytes()).hexdigest(),
              image_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())
    return str(path),color


def validate_repair(reply,joins):
    """Only permit a bounded clean-cut test at an actual decorated join."""
    if not isinstance(reply,dict) or set(reply)!={"index","action","reason"}:
        return None
    if type(reply["index"]) is not int or reply["action"]!="clean_transition":
        return None
    if not isinstance(reply["reason"],str) or not 1<=len(reply["reason"].strip())<=300:
        return None
    allowed={j["index"]:j for j in joins if j["kind"] in ("flash","zoom","whip","blur","dip","spin") and j["cost"]>=.12}
    found=allowed.get(reply["index"])
    return dict(found,model_reason=reply["reason"].strip()) if found else None
