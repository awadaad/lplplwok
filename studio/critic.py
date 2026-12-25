"""Independent output measurements, limited to visible transitions and audible energy."""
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


def audio_preserved(metrics):
    """Silence is valid only when explicitly intended and actually decoded."""
    if metrics.get("intentional_silence"):
        return bool(metrics.get("silent"))
    return bool(metrics.get("soundtrack",{}).get("verified") and not metrics.get("silent"))


def accept(old,new,index):
    before={j['index']:j for j in old['watch']['joins']}
    after={j['index']:j for j in new['watch']['joins']}
    if set(before)!=set(after) or index not in before:
        return False
    if (not audio_preserved(old) or not audio_preserved(new)
            or bool(new.get("intentional_silence"))!=bool(old.get("intentional_silence"))
            or new['frames']!=old['frames']):
        return False
    if any(new[k]>old[k] for k in ('av_length_gap_s','over_full_scale','video_error_s')):
        return False
    if any(set(new['faults_s'][k])-set(v) for k,v in old['faults_s'].items()):
        return False
    if new['near_static_s']!=old['near_static_s'] or new['audio_hash']!=old['audio_hash']:
        return False
    return (after[index]['cost']+.08<before[index]['cost'] and new['watch']['mean_cost']<old['watch']['mean_cost']
            and all(after[i]['cost']<=before[i]['cost']+.05 for i in before))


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
