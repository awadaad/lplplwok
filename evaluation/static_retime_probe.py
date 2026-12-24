"""Controlled visual-only replay on the real NASA pilot source windows.

This is not the previous selected full render: use a fixed crop and the
previous model's exact hook source time to isolate the static-retime change.
No source media or rendered media is included in results.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest import mock
import copy


def run(root):
    root=root.resolve()
    os.environ.update(EDITOR_DATA=str(root/"retime-data"),EDITOR_AI="off",EDITOR_VISION="off",
                      EDITOR_POSE="off",EDITOR_MATTE="off",EDITOR_RIFE="off")
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import editor_ai as editor
    from studio import director,competition,critic
    work=root/"retime-replay"
    work.mkdir(exist_ok=True)
    srcs=[str(root/"sources"/name) for name in ("01-wide-setup.mp4","02-telescope-lift.mp4")]
    infos=[editor.media_info(p) for p in srcs]
    assert all(not i["has_audio"] for i in infos)
    ans=[editor.analyze(p,info,None) for p,info in zip(srcs,infos)]
    s=4.327512597289479;d=4.094974805421043;second=1.8668533995231202
    total=d+second
    subprocess.run([editor.FFMPEG,"-v","error","-y","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                    "-t","6","-c:a","aac",str(work/"audio_master.m4a")],check=True)
    cx2,cy2,f2=editor.crop_center(ans[1],0,second)
    a=editor.shot(0,s,d,cx=.55,cy=.5,t0=0.,no_track=True,zi=0.,story_phase="hook",
                  story_target=dict(source=0,at=6.375))
    b=editor.shot(1,0.,second,cx=cx2,cy=cy2,face=f2,t0=d,no_track=True,zi=0.,
                  story_phase="payoff",story_target=dict(source=1,at=.625))
    plan=[a,b]
    story=dict(status="directed",anchors=dict(hook=dict(source=0,at=6.375),payoff=dict(source=1,at=.625)))
    style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
               vignette=False,sharpen=0.)
    def render_check(plan,name):
        out=work/name
        with mock.patch.object(editor,"master_audio",return_value="audio_master.m4a"):
            editor.render(plan,srcs,infos,work,"silent.wav",None,out,dict(style),"crop",None,None)
        q=editor.qc_render(out,plan,[],total,srcs=srcs,out_ar=480/854,ans=ans)
        m=competition.inspect_render(dict(path=str(out),fps=30,duration=total,timeline=plan,
                 qc=q,intentional_silence=True,story_alignment=director.story_alignment(plan,story)))
        return q,m
    with mock.patch.multiple(editor,W=480,H=854,FPS=30,_ENC="libx264"):
        q,m=render_check(copy.deepcopy(plan),"before.mp4")
        assert 0 in q["frozen"],q
        proposal=editor.propose_static_retime(a,plan,ans[0],srcs[0],infos[0],480/854)
        assert proposal,"no crop-supported retime"
        revised=[proposal[0],copy.deepcopy(b)]
        r,n=render_check(revised,"after.mp4")
    result=dict(scope="fixed controlled crop on real NASA source, not original full model render",
                forecast=proposal[1],before=q,after=r,frames=[m["frames"],n["frames"]],
                audio_identical=m["audio_hash"]==n["audio_hash"],anchors=director.story_alignment(revised,story),
                accepted=critic.accept_shot_repair(q,r))
    print("RETIME SOURCE REPLAY "+json.dumps(result,ensure_ascii=True),flush=True)
    assert 0 not in r["frozen"] and result["accepted"]
    assert m["frames"]==n["frames"] and result["audio_identical"] and m["silent"] and n["silent"]
    assert director.preserves_story(director.story_alignment(plan,story),result["anchors"])
    assert abs((6.375-revised[0]["s"])/revised[0]["speed"]-(6.375-a["s"]))<1e-6
    return result


if __name__=="__main__":
    run(Path(sys.argv[1]))
