"""Fresh short-duration optional AdaptiveDetector enable audit; no runtime change."""
from pathlib import Path
import hashlib
import json
import math
import os
import subprocess
import tempfile
from unittest import mock

import cv2
import numpy as np
from evaluation import scenedetect_audit as original
from studio import cut_evidence

ROOT=Path(__file__).resolve().parents[1]
LABELS=Path(__file__).with_name('scenedetect_short_holdout.json')
LABELS_SHA='d6401eb023d972ec6c0de267a306b9d8c3a4c281a4854f26f4ccff2479c8201b'  # pragma: allowlist secret


def load_labels():
    raw=LABELS.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=LABELS_SHA:raise ValueError('Frozen short holdout changed')
    return json.loads(raw)


_BASES={}
def base(w,h):
    if (w,h) not in _BASES:
        rng=np.random.default_rng(91825+w+h)
        tex=rng.integers(30,165,(13,19),dtype=np.uint8)
        g=cv2.resize(tex,(w,h),interpolation=cv2.INTER_CUBIC).astype(np.int16)
        cv2.ellipse(g,(int(w*.30),int(h*.50)),(int(w*.16),int(h*.25)),15,0,360,95,-1)
        cv2.rectangle(g,(int(w*.56),int(h*.15)),(int(w*.88),int(h*.35)),140,-1)
        _BASES[w,h]=np.clip(g,45,165)
    return _BASES[w,h]


def picture(spec,kind,i):
    w,h=spec['width'],spec['height']
    g=np.roll(base(w,h),int(i*2)%w,axis=1)
    if kind=='layout_a':
        return np.stack((g+5,g,g+5),axis=-1).astype(np.uint8)
    if kind=='layout_b':
        g=np.flip(g,axis=1)
        return np.stack((g+5,g,g+5),axis=-1).astype(np.uint8)
    if kind in ('hue_a','hue_b'):
        g=np.clip(g+25,70,185);s=1 if kind=='hue_a' else -1
        return np.clip(np.stack((g+42*s,g,g-16*s),axis=-1),0,255).astype(np.uint8)
    if kind=='bright':
        g=np.clip(g+75,0,240)
        im=np.stack((g,g,g),axis=-1).astype(np.uint8)
        cv2.circle(im,(w//2,h//2),max(10,min(w,h)//5),(230,190,245),-1)
        return im
    if kind=='foreign':
        y,x=np.indices((h,w));g=((x+y)%48<24)*205+20
        return np.stack((g,np.full_like(g,45),255-g),axis=-1).astype(np.uint8)
    if kind=='whip':
        # Continuous source movement: rapidly accelerating horizontal pan,
        # no new source picture, plus continuous lighting modulation.
        shift=int((i**1.7)%w)
        g=np.roll(base(w,h),shift,axis=1)
        g=np.clip(g+18*np.sin(i*.35),25,220)
        return np.stack((g+10,g,g),axis=-1).astype(np.uint8)
    if kind=='grade':
        # Same geometry/source, abrupt intentional color-grade effect.
        g=np.clip(g+25,70,185);s=1 if i<96 else -1
        im=np.clip(np.stack((g+50*s,g,g-19*s),axis=-1),0,255).astype(np.uint8)
        if 110<=i<145:
            x=int((i-110)/35*w);cv2.rectangle(im,(0,0),(x,max(2,h//5)),(200,40,180),-1)
        return im
    raise ValueError(kind)


def blend(spec,a,b,x,i):
    x=max(0.,min(1.,x))
    return np.round(picture(spec,a,i)*(1.-x)+picture(spec,b,i)*x).astype(np.uint8)


def visual(spec,i):
    for a,b in spec['flash_ranges']:
        if a<=i<b:return np.full((spec['height'],spec['width'],3),250,np.uint8)
    for a,b in spec['foreign_insert_ranges']:
        if a<=i<b:return picture(spec,'foreign',i)
    fid=spec['id'];kind=None
    if fid=='landscape24_layout':
        if i<48:kind='layout_a'
        elif i<96:kind='layout_b'
        elif i<132:kind='hue_a'
        elif i<216:kind='hue_b'
        elif i<228:return blend(spec,'hue_b','whip',(i-216)/12.,i)
        elif i<240:kind='whip'
        else:kind='bright'
    elif fid=='portrait30_chroma':
        if i<60:kind='hue_a'
        elif i<105:kind='hue_b'
        elif i<225:kind='layout_b'
        else:kind='bright'
    elif fid=='landscape60_micro':
        if i<60:kind='layout_a'
        elif i<120:kind='layout_b'
        else:kind='hue_a'
        if i>=244:kind='hue_a'
    elif fid=='short_vfr_layout':
        if i<18:kind='layout_a'
        elif i<40:kind='layout_b'
        elif i<80:kind='hue_a'
        elif i<90:return blend(spec,'hue_a','whip',(i-80)/10.,i)
        elif i<95:kind='whip'
        else:kind='bright'
    elif fid=='negative_whip_pan':
        if i<180:kind='whip'
        elif i<210:return blend(spec,'whip','layout_b',(i-180)/30.,i)
        else:kind='layout_b'
    elif fid=='negative_grade_wipe':
        if i<150:kind='grade'
        elif i<174:return blend(spec,'grade','layout_a',(i-150)/24.,i)
        else:kind='layout_a'
    else:raise ValueError(fid)
    return picture(spec,kind,i)


def write(root,spec):
    path=root/(spec['id']+'.mp4')
    if spec['fps']:
        out=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),spec['fps'],(spec['width'],spec['height']))
        if not out.isOpened():raise RuntimeError('Silent visual writer unavailable')
        try:
            for i in range(spec['frames']):out.write(visual(spec,i))
        finally:out.release()
    else:
        directory=root/spec['id'];directory.mkdir()
        times=[d for count,d in spec['frame_duration_groups'] for _ in range(count)];assert len(times)==spec['frames']
        lines=[]
        for i,d in enumerate(times):
            p=directory/f'f-{i:04d}.png';assert cv2.imwrite(str(p),visual(spec,i))
            lines+=["file '"+str(p)+"'","duration "+str(d)]
        lines+=["file '"+str(directory/f'f-{len(times)-1:04d}.png')+"'"]
        manifest=directory/'concat.txt';manifest.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-protocol_whitelist','file,pipe','-i',str(manifest),
                        '-fps_mode','vfr','-an','-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p',str(path)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=60)
    return path


def grid_scope(editor,expected,events,dur,step,windows):
    an={'cut_times':events,'scene':np.zeros(max(1,int(math.ceil(dur/editor.STEP))))}
    rows=[]
    for length in windows:
        for center in np.arange(step,dur,step):
            a,b=float(center-length/2),float(center+length/2)
            if a<0 or b>dur:continue
            bad=any(a+.04<t<b-.04 for t in expected)
            prediction=not editor.shot_is_clean(an,a,b)
            rows.append((bad,prediction))
    return dict(windows=len(rows),unsafe_false_admits=sum(a and not b for a,b in rows),safe_false_excludes=sum(not a and b for a,b in rows))


def run(editor,root):
    from importlib.metadata import version
    if version('scenedetect')!='0.6.7.1':raise ValueError('Exact pinned package required')
    d=load_labels();criteria=d['activation_gate'];comparison=d['comparison'];rows=[]
    with mock.patch.object(editor,'CACHE',root/'isolated-cache'),mock.patch.dict(os.environ,EDITOR_SCENES=''):
        for f in d['fixtures']:
            p=write(root,f);pts,meta=original.native_pts(p);duration=meta['duration']
            assert duration<20 and meta['decoded_frames']==f['frames']+(1 if f['fps'] is None else 0)
            expected=[pts[i] for i in f['hard_cut_indices']]
            base_dense,base_time=original.timed(lambda:editor.dense_cuts(p,duration))
            skipped=editor.scene_cuts(p,duration)
            assert skipped==[]
            baseline=original.union(skipped,base_dense)
            # Enable exactly the corrected existing detector for this review
            # only; production duration gate and cache configuration unchanged.
            candidate_adaptive,cold=original.timed(lambda:cut_evidence.report_cached(p,duration,editor.CACHE/'cuts-v2',
                                       editor._adaptive_cut_config,editor._adaptive_native_observation))
            warm_value,warm=original.timed(lambda:cut_evidence.report_cached(p,duration,editor.CACHE/'cuts-v2',
                                       editor._adaptive_cut_config,editor._adaptive_native_observation))
            assert candidate_adaptive==warm_value
            candidate=original.union(candidate_adaptive,base_dense)
            a=original.score(expected,baseline,comparison['native_match_tolerance_s'],comparison['native_exact_tolerance_s'])
            b=original.score(expected,candidate,comparison['native_match_tolerance_s'],comparison['native_exact_tolerance_s'])
            a_scope=grid_scope(editor,expected,baseline,duration,comparison['scope_grid_center_step_s'],comparison['scope_grid_window_lengths_s'])
            b_scope=grid_scope(editor,expected,candidate,duration,comparison['scope_grid_center_step_s'],comparison['scope_grid_window_lengths_s'])
            lost=sorted({x['expected'] for x in a['pairs']}-{x['expected'] for x in b['pairs']})
            rows.append(dict(id=f['id'],sha256=hashlib.sha256(p.read_bytes()).hexdigest(),native=meta,expected=expected,
                baseline_events=baseline,adaptive_native_review_events=candidate_adaptive,candidate_union_events=candidate,
                baseline=a,candidate=b,lost_previously_matched=lost,baseline_scope=a_scope,candidate_scope=b_scope,
                local_wall_seconds={'dense_cold':base_time,'added_adaptive_cold':cold,'added_adaptive_warm':warm}))
    total={}
    for mode in ('baseline','candidate'):
        total[mode]=dict(expected=sum(x[mode]['expected'] for x in rows),matched=sum(x[mode]['matched'] for x in rows),
                         native_exact=sum(x[mode]['native_exact'] for x in rows),unmatched=sum(len(x[mode]['unmatched']) for x in rows),
                         unsafe_window_admits=sum(x[mode+'_scope']['unsafe_false_admits'] for x in rows),
                         safe_window_excludes=sum(x[mode+'_scope']['safe_false_excludes'] for x in rows))
    a,b=total['baseline'],total['candidate']
    gate={
      'meaningful_added_hard_hits':b['matched']-a['matched']>=criteria['minimum_additional_matched_hard_cuts'],
      'no_lost_previously_matched':sum(len(x['lost_previously_matched']) for x in rows)<=criteria['maximum_lost_previously_matched_hard_cuts'],
      'no_added_unsafe_admits':b['unsafe_window_admits']-a['unsafe_window_admits']<=criteria['maximum_additional_unsafe_window_admits'],
      'no_added_safe_excludes':b['safe_window_excludes']-a['safe_window_excludes']<=criteria['maximum_additional_safe_window_excludes'],
      'no_added_unmatched_events':b['unmatched']-a['unmatched']<=criteria['maximum_additional_unmatched_events'],
      'bounded_local_cold_overhead':max(x['local_wall_seconds']['added_adaptive_cold'] for x in rows)<=criteria['maximum_added_cold_seconds_per_local_fixture'],
      'bounded_local_warm_overhead':max(x['local_wall_seconds']['added_adaptive_warm'] for x in rows)<=criteria['maximum_added_warm_seconds_per_local_fixture']
    }
    return dict(labels_sha256=LABELS_SHA,scope=d['scope'],scenedetect_version=version('scenedetect'),results=rows,aggregate=total,
                gate=gate,gate_passed=all(gate.values()),production_activated=False)


def main():
    import sys
    def offline(event,args):
        if event.startswith('socket.'):raise RuntimeError('No network during silent short gate')
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix='actual-short-scene-gate-') as td:
        root=Path(td);os.environ['EDITOR_DATA']=str(root/'editor-data')
        import editor_ai as editor
        print(json.dumps(run(editor,root),indent=2,ensure_ascii=False))


if __name__=='__main__':main()
