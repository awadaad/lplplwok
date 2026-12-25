"""Controlled replay of the actual silent NASA opener's fit layout.
The public diagnostic run 51673916863 identified the exact original
source time, style and camera treatment. Reproduce the known 2.0–3.3s
near-static interval and repair all measured holds without narrowing the
view or reusing source intervals. Total additional low-motion detections
can differ across FFmpeg builds; they must never be waived after repair.
Three-shot isolation of the failed six-shot model render, not full proof.
Input root/sources must contain the reviewed video-only source windows.
"""
import os,copy,json,subprocess,sys
from pathlib import Path
from unittest import mock
root=Path(sys.argv[1]).resolve()
work=root/'fit-motion-replay'
work.mkdir(exist_ok=True)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.update(EDITOR_DATA=str(root/'fit-motion-data'),EDITOR_AI='off',EDITOR_VISION='off',EDITOR_POSE='off',EDITOR_MATTE='off',EDITOR_RIFE='off',EDITOR_FPS='30')
import editor_ai as e
from studio import director,competition,critic
srcs=[str(root/'sources'/'01-wide-setup.mp4'),str(root/'sources'/'02-telescope-lift.mp4')]
infos=[e.media_info(p) for p in srcs]
assert all(not x['has_audio'] for x in infos)
ans=[e.analyze(p,i,None) for p,i in zip(srcs,infos)]
a=json.loads("{\"src\":0,\"s\":4.483077770482177,\"dur\":3.283844459035646,\"speed\":1,\"zoom\":\"slam\",\"base\":1,\"cx\":0.4377762098980877,\"cy\":0.5,\"face\":false,\"flash\":false,\"rgb\":false,\"sfx\":null,\"beats\":[],\"ramp\":false,\"tin\":null,\"tout\":null,\"span\":3.283844459035646,\"t0\":0,\"zi\":0.85,\"look\":\"bw\",\"ramp_peak\":0.45,\"hit_sync\":null,\"hits\":[],\"is_drop\":false,\"energy\":-0.19296356285649002,\"story_phase\":\"hook\",\"story_target\":{\"n\":1,\"source\":0,\"at\":6.125,\"fits\":[\"hook\",\"payoff\",\"resolution\"],\"motion\":1.207,\"face\":0,\"observed\":\"unknown\",\"temporal\":null},\"anchor_applied\":false}")
style=json.loads("{\"shot\":1.8,\"intro_shot\":2.6,\"lead\":null,\"zoom\":0.85,\"flash\":0.35,\"shake\":0.1,\"rgb\":0.05,\"slowmo\":true,\"sat\":1.12,\"contrast\":1.04,\"teaser\":true,\"trans\":0.3,\"ramps\":0.8,\"glow\":0.26,\"grain\":0.55,\"hits\":0.2,\"glitch\":0.05,\"breaks\":0.6,\"looks\":true,\"dialogue\":true,\"fade_in\":0.35,\"rhythm\":\"even\",\"cards\":0,\"end_card\":true,\"repeat\":0,\"doodle\":0,\"palette\":\"film\",\"breaks_on\":false,\"eyes_on\":false,\"flicker\":false,\"fx3d\":0,\"strip\":2,\"drop_fx\":\"soft\",\"name\":\"cinematic\",\"no_flash\":null,\"no_glow\":null,\"aura_on\":false,\"slow_pace\":true,\"fast_flow\":false,\"intent\":\"\",\"anticipate\":false}")
d=a['dur'];d2=1.5399665282847987;d3=2.3644726940585272;total=d+d2+d3
b=e.shot(1,0.10501673585760063,d2,cx=.547892,cy=.5,t0=d,look='film',zoom='pull',zi=.85,story_phase='payoff',story_target=dict(source=1,at=.875))
c=e.shot(0,7.7,d3,cx=.441366,cy=.5,t0=d+d2,look='film',zoom='push',base=1.08,zi=.85)
story=dict(status='directed',anchors=dict(hook=dict(source=0,at=6.125),payoff=dict(source=1,at=.875)))
plan=[a,b,c]
subprocess.run([e.FFMPEG,'-v','error','-y','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t',str(total),'-c:a','aac',str(work/'audio_master.m4a')],check=True)
def render_check(plan,name):
 out=work/name
 with mock.patch.object(e,'master_audio',return_value='audio_master.m4a'):
  e.render(plan,srcs,infos,work,'silent.wav',None,out,copy.deepcopy(style),'fit',None,None)
 q=e.qc_render(out,plan,[],total,srcs=srcs,out_ar=480/854,ans=ans)
 m=competition.inspect_render(dict(path=str(out),fps=30,duration=total,timeline=plan,qc=q,intentional_silence=True,story_alignment=director.story_alignment(plan,story,rendered=True)))
 return q,m
with mock.patch.multiple(e,W=480,H=854,FPS=30,_ENC='libx264'):
 before_plan=copy.deepcopy(plan)
 q,m=render_check(before_plan,'fit-collision-before.mp4')
 print('BEFORE',q,flush=True)
 # Require the historically observed specific interval, not exact TOTAL
 # hold duration. Adjacent/additional low-motion spans remain QC defects.
 assert 0 in q['frozen'] and any(k==0 and cause=='static' and abs(t-2.0)<.1+1e-8
     and abs(d-1.3)<.1+1e-8 for t,d,k,cause in q['freeze_causes']),q
 before_anchors=director.story_alignment(before_plan,story,rendered=True)
 assert before_anchors and all(x['retained'] and x['source_time_retained'] for x in before_anchors),before_anchors
 prop=e.propose_fit_motion_repair(plan,0,q,ans,infos)
 assert prop, 'no proposal'
 new,audit=prop
 print('PROPOSAL',audit,flush=True)
 r,n=render_check(new,'fit-collision-after.mp4')
 print('AFTER',r,flush=True)
 result=dict(before=q,after=r,audit=audit,accepted=critic.accept_shot_repair(q,r),frames=[m['frames'],n['frames']],audio_identical=m['audio_hash']==n['audio_hash'],silent=m['silent'] and n['silent'],anchors=director.story_alignment(new,story,rendered=True),before_anchors=before_anchors,source_windows=[(x['src'],x['s'],x['s']+x['span']) for x in new])
 print('COLLISION REPLAY '+json.dumps(result),flush=True)
 assert not r['frozen'] and not critic.freeze_lengths(r),r
 assert not any(r.get(k,()) for k in ('black','flashcut','repeat','soft')),r
 assert result['accepted'] and result['audio_identical'] and result['silent'] and m['frames']==n['frames']==round(total*30)
 assert director.preserves_story(director.story_alignment(plan,story),result['anchors'])
 assert director.preserves_story(before_anchors,result['anchors'])
 assert all(x['retained'] and x['source_time_retained'] for x in result['anchors']),result['anchors']
 assert abs((6.125-new[0]['s'])/new[0]['speed']-(6.125-plan[0]['s']))<1e-6
 assert audit['relocated']['shot']==2 and new[2]['s']>=new[0]['s']+new[0]['span']+.049
 assert [p['t0'] for p in plan]==[p['t0'] for p in new] and [p['dur'] for p in plan]==[p['dur'] for p in new]
