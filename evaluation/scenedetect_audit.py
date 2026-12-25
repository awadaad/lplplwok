"""Actual offline PySceneDetect + editor dense-cut audit, authored silent media.

Native frame PTS are independently decoded using FFprobe. No model or real
media source retrieval. Fixed hard-cut/flash/dissolve/motion controls.
"""
from pathlib import Path
from fractions import Fraction
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import time
from unittest import mock

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
LABELS=Path(__file__).with_name('scenedetect_audit_holdout.json')
LABELS_SHA='1df556c03e627da68dcfe494a34652ea3439a303e11334caf118077bdd712d82'  # pragma: allowlist secret
W,H=320,180


def load_labels():
    raw=LABELS.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=LABELS_SHA:raise ValueError('Predeclared scene controls changed')
    return json.loads(raw)


rng=np.random.default_rng(12807)
coarse=rng.integers(25,175,(18,32),dtype=np.uint8)
texture=cv2.resize(coarse,(W,H),interpolation=cv2.INTER_CUBIC).astype(np.int16)
fine=rng.integers(-7,8,(H,W)).astype(np.int16)
texture=np.clip(texture+fine,30,160)


def scene(kind,i):
    g=np.roll(texture,int(i)*3%W,axis=1)
    if kind=='dark':
        g=np.clip(g//3,0,90);im=np.stack([g+10,g+2,g],axis=-1).astype(np.uint8)
        x=(int(i)*4)%250;cv2.rectangle(im,(x,30),(x+50,70),(55,80,100),-1)
        return im
    if kind=='bright':
        g=np.clip(g+85,0,245);im=np.stack([g,g,g],axis=-1).astype(np.uint8)
        y=int(i*2)%100;cv2.rectangle(im,(20,y),(90,y+55),(220,245,230),-1)
        return im
    if kind in ('chroma_a','chroma_b'):
        # Opposite B and R changes approximately cancel BT.601 luma.
        g=np.clip(g+30,70,190)
        sign=1 if kind=='chroma_a' else -1
        im=np.stack([g+40*sign,g,g-15*sign],axis=-1)
        return np.clip(im,0,255).astype(np.uint8)
    if kind=='foreign':
        g=np.tile((np.arange(W)%32<16)*235+8,(H,1)).astype(np.uint8)
        return np.stack([g,np.full_like(g,30),255-g],axis=-1).astype(np.uint8)
    if kind=='pan':
        g=np.roll(texture,int(i)*11%W,axis=1)
        im=np.stack([g+20,g+7,g],axis=-1).astype(np.uint8)
        x=(int(i)*13)%250;cv2.circle(im,(x+30,110),26,(200,145,35),-1)
        return im
    raise ValueError(kind)


def dissolve(a,b,phase,i):
    phase=min(1.,max(0.,phase))
    return np.round((1.-phase)*scene(a,i).astype(float)+phase*scene(b,i).astype(float)).astype(np.uint8)


def visual(spec,i):
    fid=spec['id'];kind=None
    for a,b in spec.get('flash_frame_ranges',[]):
        if a<=i<b:return np.full((H,W,3),255,np.uint8)
    for a,b in spec.get('foreign_insert_frame_ranges',[]):
        if a<=i<b:return scene('foreign',i)
    if fid=='long_cfr30':
        if i<90:kind='dark'
        elif i<210:kind='bright'
        elif i<270:kind='chroma_a'
        elif i<480:kind='chroma_b'
        elif i<510:return dissolve('chroma_b','pan',(i-480)/30.,i)
        else:kind='pan'
    elif fid=='short_cfr60':
        if i<60:kind='dark'
        elif i<150:kind='bright'
        elif i<210:kind='chroma_a'
        elif i<420:kind='chroma_b'
        else:kind='bright'
    elif fid=='short_cfr30':
        if i<30:kind='dark'
        elif i<60:kind='bright'
        elif i<90:kind='chroma_a'
        elif i<180:kind='chroma_b'
        elif i<195:return dissolve('chroma_b','pan',(i-180)/15.,i)
        else:kind='pan'
    elif fid=='long_vfr':
        if i<45:kind='dark'
        elif i<90:kind='bright'
        elif i<145:kind='chroma_a'
        elif i<200:kind='chroma_b'
        else:kind='bright'
    elif fid=='long_motion_dissolve':
        if i<240:kind='pan'
        elif i<270:return dissolve('pan','chroma_a',(i-240)/30.,i)
        else:kind='chroma_a'
    elif fid=='cache_first':kind='dark' if i<90 else 'bright'
    elif fid=='cache_second':kind='pan'
    else:raise ValueError(fid)
    return scene(kind,i)


def write_fixture(root,spec):
    path=root/(spec['id']+'.mp4')
    if spec['fps']:
        out=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),spec['fps'],(W,H))
        if not out.isOpened():raise RuntimeError('Silent visual writer unavailable')
        try:
            for i in range(spec['frames']):out.write(visual(spec,i))
        finally:out.release()
    else:
        directory=root/'vfr';directory.mkdir()
        times=[d for count,d in spec['frame_duration_groups'] for _ in range(count)]
        assert len(times)==spec['frames']
        lines=[]
        for i,d in enumerate(times):
            p=directory/f'f-{i:04d}.png'
            assert cv2.imwrite(str(p),visual(spec,i))
            lines+=["file '"+str(p)+"'","duration "+str(d)]
        lines+=["file '"+str(directory/f'f-{len(times)-1:04d}.png')+"'"]
        manifest=directory/'concat.txt'
        manifest.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-protocol_whitelist','file,pipe',
                        '-i',str(manifest),'-fps_mode','vfr','-an','-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p',str(path)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=60)
    return path


def native_pts(path):
    p=subprocess.run(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-show_streams','-show_format',
                       '-show_frames','-show_entries','stream=codec_type,time_base,avg_frame_rate,r_frame_rate:format=duration:frame=media_type,best_effort_timestamp','-of','json',str(path)],
                       check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
    r=json.loads(p.stdout);streams=r['streams']
    assert len(streams)==1 and streams[0]['codec_type']=='video'
    tb=Fraction(streams[0]['time_base']);pts=[int(x['best_effort_timestamp'])*tb for x in r['frames'] if x['media_type']=='video']
    assert pts and all(a<b for a,b in zip(pts,pts[1:]))
    local=[float(p-pts[0]) for p in pts]
    return local,dict(duration=float(r['format']['duration']),time_base=str(tb),avg_frame_rate=streams[0]['avg_frame_rate'],r_frame_rate=streams[0]['r_frame_rate'],decoded_frames=len(pts))


def score(expected,events,tol=.05,exact=.0015):
    pairs=[]
    for i,a in enumerate(expected):
        for j,b in enumerate(events):
            if abs(a-b)<=tol:pairs.append((abs(a-b),i,j))
    used_i=set();used_j=set();matched=[]
    for distance,i,j in sorted(pairs):
        if i in used_i or j in used_j:continue
        used_i.add(i);used_j.add(j);matched.append(dict(expected=expected[i],actual=events[j],error=distance))
    return dict(expected=len(expected),detected=len(events),matched=len(matched),native_exact=sum(p['error']<=exact for p in matched),
                missed=[a for i,a in enumerate(expected) if i not in used_i],
                unmatched=[b for j,b in enumerate(events) if j not in used_j],pairs=matched)


def union(a,b):
    # Exact current analyze union: round, sort, suppress every next candidate
    # within 0.06s of its immediately previous input candidate.
    cuts=sorted(set(round(t,3) for t in (a or [])+b))
    return [c for i,c in enumerate(cuts) if i==0 or c-cuts[i-1]>.06]


def ranges(spec,key,pts,duration):
    return [(pts[a],pts[b] if b<len(pts) else duration) for a,b in spec.get(key,[])]


def annotate_false_scores(result,spec,pts,duration):
    bins={k:ranges(spec,k,pts,duration) for k in ('flash_frame_ranges','dissolve_frame_ranges','motion_frame_ranges')}
    return [dict(time=t,near=[k for k,rr in bins.items() if any(a-.07<=t<=b+.07 for a,b in rr)]) for t in result['unmatched']]


def scope_probes(editor,expected,events,spec,pts,duration):
    rows=[];an=dict(cut_times=events,scene=np.zeros(max(1,int(math.ceil(duration/editor.STEP)))))
    # Every actual expected cut inside the tested interval is an unsafe
    # continuous-source shot; intentional flash windows without hard cuts
    # should not become source cuts. Dissolves are separate advisory events.
    targets=[('hard_cut',t) for t in expected]+[('flash',mid) for a,b in ranges(spec,'flash_frame_ranges',pts,duration) for mid in [(a+b)/2]]
    for kind,t in targets:
        a,b=max(0.,t-.2),min(duration,t+.2)
        actual_unsafe=any(a+.04<x<b-.04 for x in expected)
        predicted_unsafe=not editor.shot_is_clean(an,a,b)
        rows.append(dict(kind=kind,at=t,actual_unsafe=actual_unsafe,predicted_unsafe=predicted_unsafe))
    return dict(unsafe_false_admits=sum(x['actual_unsafe'] and not x['predicted_unsafe'] for x in rows),
                safe_false_excludes=sum(not x['actual_unsafe'] and x['predicted_unsafe'] for x in rows),rows=rows)


def timed(fn):
    start=time.perf_counter();result=fn();return result,time.perf_counter()-start


def evaluate_fixture(root,spec,editor):
    from scenedetect import detect,AdaptiveDetector
    path=write_fixture(root,spec);pts,meta=native_pts(path);d=meta['duration']
    assert meta['decoded_frames']==spec['frames']+(1 if spec['fps'] is None else 0),(spec['id'],meta)
    expected=[pts[i] for i in spec['hard_cut_frame_indices']]
    # Do not replace detect with a mock: the corrected cache deliberately
    # fingerprints the real detector implementation. Measure production once,
    # then independently replay the same pinned detector to inspect ordinals.
    with mock.patch.dict(os.environ,{'EDITOR_SCENES':''}):
        adaptive,adaptive_wall=timed(lambda:editor.scene_cuts(path,d))
    forced=d<20
    actual_scene_list,review_wall=timed(lambda:detect(str(path),AdaptiveDetector(adaptive_threshold=3.0,min_scene_len=15),start_in_scene=True))
    forced_wall=review_wall if forced else None
    # FrameTimecodes are detector frame indices. Native timestamps are
    # measured separately, not inferred from nominal average FPS.
    frame_indices=[a.get_frames() for a,_ in actual_scene_list[1:]]
    nominal=[float(a.get_seconds()) for a,_ in actual_scene_list[1:]]
    aligned=bool(actual_scene_list and actual_scene_list[-1][1].get_frames()==len(pts)
                 and all(0<=i<len(pts) for i in frame_indices))
    remapped=[pts[i] for i in frame_indices] if aligned else []
    dense,dense_wall=timed(lambda:editor.dense_cuts(path,d))
    dense_again,dense_warm=timed(lambda:editor.dense_cuts(path,d))
    adaptive_again,adaptive_warm=timed(lambda:editor.scene_cuts(path,d))
    assert dense_again==dense and adaptive_again==adaptive
    combined=union(adaptive,dense)
    candidates=dict(dense=dense,adaptive_production=adaptive,
                    adaptive_forced_or_production=nominal,native_remapped_review=remapped,production_union=combined)
    score_rows={}
    for k,v in candidates.items():
        s=score(expected,v)
        s['unmatched_context']=annotate_false_scores(s,spec,pts,d)
        score_rows[k]=s
    return dict(id=spec['id'],source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),native=meta,
                hard_cut_native_pts=expected,adaptive_forced_short=forced,frame_indices=frame_indices,
                native_index_count_agrees=aligned,events=candidates,metrics=score_rows,
                scope_probe=scope_probes(editor,expected,combined,spec,pts,d),
                local_wall_seconds={'dense_cold':dense_wall,'dense_warm':dense_warm,'adaptive_production':adaptive_wall,'adaptive_warm':adaptive_warm,'forced_short':forced_wall},
                adaptive_nominal_minus_native=[a-b for a,b in zip(nominal,remapped)])


def cache_control(root,editor,declared):
    common=dict(fps=declared['fps'],frames=declared['frames'])
    p=write_fixture(root,dict(common,id='cache_first'));q=write_fixture(root,dict(common,id='cache_second'))
    target=root/'same-name.mp4'
    size=max(p.stat().st_size,q.stat().st_size)+32
    # Valid trailing ISO BMFF free atom makes the two files exactly equal size.
    def pad(path):
        data=path.read_bytes();n=size-len(data);assert n>=8
        return data+struct.pack('>I4s',n,b'free')+b'\0'*(n-8)
    first,second=pad(p),pad(q)
    assert len(first)==len(second)==size and hashlib.sha256(first).digest()!=hashlib.sha256(second).digest()
    stamp=1700000000123456789
    target.write_bytes(first);os.utime(target,ns=(stamp,stamp))
    st1=os.stat(target);first_result=editor.dense_cuts(target,declared['duration_s'])
    target.write_bytes(second);os.utime(target,ns=(stamp,stamp))
    st2=os.stat(target);second_cached=editor.dense_cuts(target,declared['duration_s'])
    second_fresh=editor._dense_cuts(target,declared['duration_s'])
    assert st1.st_mtime_ns==st2.st_mtime_ns and st1.st_size==st2.st_size
    return dict(equal_size=st1.st_size,equal_mtime_ns=st1.st_mtime_ns,first_sha256=hashlib.sha256(first).hexdigest(),
                second_sha256=hashlib.sha256(second).hexdigest(),first_cached=first_result,
                replacement_cached=second_cached,replacement_fresh=second_fresh,
                stale_reproduced=second_cached!=second_fresh)


def _run(editor,root):
    import scenedetect
    from importlib.metadata import version
    if version('scenedetect')!='0.6.7.1':raise ValueError('Exact pinned PySceneDetect 0.6.7.1 required')
    d=load_labels()
    with mock.patch.object(editor,'CACHE',root/'isolated-cuts-cache'):
        results=[evaluate_fixture(root,f,editor) for f in d['fixtures']]
        cache=cache_control(root,editor,d['cache_control'])
    aggregates={}
    for k in results[0]['metrics']:
        sums={x:sum(r['metrics'][k][x] for r in results) for x in ('expected','detected','matched','native_exact')}
        aggregates[k]=sums|{'missed':sums['expected']-sums['matched'],'unmatched':sums['detected']-sums['matched']}
    return dict(labels_sha256=LABELS_SHA,scenedetect_version=version('scenedetect'),fixtures=results,aggregate=aggregates,
                stale_cache_control=cache,scope=d['scope'])


def run(editor,root,policy='installed'):
    if policy=='installed':return _run(editor,root)
    if policy!='frozen':raise ValueError('Unknown audit policy')
    from evaluation import frozen_scene_detectors_c37 as frozen
    with mock.patch.object(frozen,'CACHE',root/'isolated-cuts-cache'), \
         mock.patch.object(editor,'dense_cuts',frozen.dense_cuts), \
         mock.patch.object(editor,'_dense_cuts',frozen._dense_cuts), \
         mock.patch.object(editor,'scene_cuts',frozen.scene_cuts):
        return _run(editor,root)


def main():
    import sys
    def offline(event,args):
        if event.startswith('socket.'):raise RuntimeError('No network during silent scene audit')
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix='actual-scene-audit-') as td:
        root=Path(td);os.environ['EDITOR_DATA']=str(root/'editor-data')
        import editor_ai as editor
        r=run(editor,root,policy='frozen' if '--frozen' in sys.argv else 'installed')
        print(json.dumps(r,indent=2,ensure_ascii=False))


if __name__=='__main__':main()
