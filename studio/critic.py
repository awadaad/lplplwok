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
                mean_cost=round(float(np.mean([x['cost'] for x in joins])),4) if joins else 0)


def accept(old,new,index):
    def local(m):
        return next(j['cost'] for j in m['watch']['joins'] if j['index']==index)
    if not new['soundtrack']['verified'] or new['silent'] or new['frames']!=old['frames']:
        return False
    if any(new[k]>old[k] for k in ('av_length_gap_s','over_full_scale','video_error_s')):
        return False
    if any(set(new['faults_s'][k])-set(v) for k,v in old['faults_s'].items()):
        return False
    if new['near_static_s']!=old['near_static_s'] or new['audio_hash']!=old['audio_hash']:
        return False
    return (local(new)+.08<local(old) and new['watch']['mean_cost']<old['watch']['mean_cost']
            and all(b['cost']<=a['cost']+.05 for a,b in zip(old['watch']['joins'],new['watch']['joins'])))


def accept_shot_repair(before, after):
    """Keep a repaired render only when measured defects improve without new defects."""
    keys = ('frozen', 'black', 'flashcut', 'repeat', 'soft')
    old = {k: set(before.get(k, ())) for k in keys}
    new = {k: set(after.get(k, ())) for k in keys}
    return all(not (new[k] - old[k]) for k in keys) and any(old[k] - new[k] for k in keys)
