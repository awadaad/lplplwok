"""Dense actual silent visual duplicate coverage; no external media or models."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import copy
import hashlib
import subprocess
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

from studio import acquisition
from studio.acquisition_visual import DuplicateWindowIndex, MAX_BYTES, MAX_PACKETS, MAX_EDGES, _packet, _match, direct_edges
from studio.analysis_memo import AnalysisMemo


def visual_fixture(directory,e):
    """Independent held-out authorship: different background, object and crop."""
    p=Path(directory);w,h=960,720
    X,Y=np.meshgrid(np.arange(w),np.arange(h))
    rng=np.random.default_rng(9187)
    tex=rng.integers(-39,40,(h,w,3))
    waves=(29*np.cos((X+2*Y)/63)+27*np.sin(Y/17)+17*np.cos((2*X-Y)/109))[:,:,None]
    base=np.clip(tex+waves+np.array([105,125,94]),0,255).astype(np.uint8)
    for _ in range(24):
        x,y=int(rng.integers(w-40)),int(rng.integers(h-30))
        cv2.circle(base,(x,y),int(rng.integers(8,28)),tuple(int(k) for k in rng.integers(25,240,3)),3)
    def writer(name,variant="base"):
        path=p/name
        cmd=[e.FFMPEG,"-v","error","-nostdin","-y","-f","rawvideo","-pix_fmt","bgr24",
             "-s",f"{w}x{h}","-r","30","-i","-","-an","-c:v","libx264","-threads","2",
             "-preset","ultrafast","-crf","18",str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
            for i in range(180):
                im=base.copy();t=i/30.;cx=int(515+71*np.sin(2*np.pi*t/1.53));cy=int(347+142*np.cos(2*np.pi*t/1.22))
                if variant=="one-frame" and i==91:cx-=65;cy+=45
                if variant=="different-action":
                    cx=int(515+71*np.sin(2*np.pi*t/1.53+1.3));cy=int(347+142*np.cos(2*np.pi*t/1.22+2.2))
                angle=.47*t
                poly=np.float32([[-50,35],[0,-72],[50,35],[0,62]])
                rot=np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])
                points=np.rint(poly@rot.T+[cx,cy]).astype(np.int32)
                cv2.fillConvexPoly(im,points,(230,125,30))
                cv2.circle(im,(cx,cy),25,(25,235,240),-1)
                cv2.putText(im,"X",(cx-12,cy+13),cv2.FONT_HERSHEY_SIMPLEX,1.,(15,15,15),3)
                if variant=="outside":
                    xx=80+int(48*np.sin(2*np.pi*t/1.1));yy=int(340+155*np.sin(2*np.pi*t/1.16))
                    cv2.rectangle(im,(xx-40,yy-40),(xx+40,yy+40),(255,110,15),-1)
                proc.stdin.write(im.tobytes())
            proc.stdin.close();err=proc.stderr.read()
            if proc.wait()!=0:raise AssertionError(err.decode("utf-8","replace"))
        return path
    a=writer("held-original.mp4")
    brief=writer("held-one-frame-different.mp4","one-frame")
    outside=writer("held-extra-outside.mp4","outside")
    writer("held-different-action.mp4","different-action")
    b=p/"held-reencoded.mp4";crop=p/"held-cropped.mp4"
    for to,vf in [(b,"scale=640:480"),(crop,"crop=406:720:314:0,scale=540:960")]:
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-y","-i",str(a),"-an","-vf",vf,
                        "-c:v","libx264","-threads","2","-preset","ultrafast","-crf","22",str(to)],check=True)
    return [a,b,crop,brief,outside]


class ActualDuplicateCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import editor_ai as e
        cls.e=e;cls.tmp=tempfile.TemporaryDirectory()
        cls.paths=visual_fixture(cls.tmp.name,e)
        cls.meta=[dict(vid=f"visual{i:05d}",sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                       title="Authored object action",duration=6.) for i,p in enumerate(cls.paths)]
        cls.memo=AnalysisMemo()

    @classmethod
    def tearDownClass(cls):
        cls.memo.clear();cls.tmp.cleanup()

    def actual_analysis(self,stack):
        e=self.e
        analyze=e.analyze
        # The source material was authored above. The visible object-action
        # interval is independent fixture ground truth, not a model score,
        # thumbnail or provider title. The real decode/quality/identity
        # gates and acquisition receipt still execute.
        def annotated(*args,**kw):
            an=analyze(*args,**kw)
            an["acquisition_relevance_windows"]=[dict(start=0.,end=float(an["dur"]),verified=True)]
            return an
        stack.enter_context(mock.patch.object(e,"face_detector",return_value=None))
        stack.enter_context(mock.patch.object(e,"person_segmenter",return_value=None))
        stack.enter_context(mock.patch.object(e.cv2,"HOGDescriptor",side_effect=RuntimeError()))
        stack.enter_context(mock.patch.object(e,"scene_cuts",return_value=[]))
        stack.enter_context(mock.patch.object(e,"analyze",side_effect=annotated))

    def test_actual_direct_edges_reduce_coverage_only_for_same_temporal_views(self):
        e=self.e;idx=DuplicateWindowIndex()
        rows=[(str(p),dict(m)) for p,m in zip(self.paths,self.meta)]
        with ExitStack() as stack:
            self.actual_analysis(stack)
            r=e.review_acquired_footage(rows,"Authored object",None,False,False,
                                        memo=self.memo,duplicate_index=idx)
        self.assertEqual(len(r),5)
        self.assertEqual(len({x["sha256"] for x in r}),5)
        self.assertTrue(all(x["quality"]==x["relevance"]=="verified" and
                            x["windows"]==[dict(start=0.,end=6.)] for x in r),r)
        self.assertEqual(len(idx.edges),2) # one retained visual anchor, two direct matches
        self.assertEqual({p.sha for p in idx.packets},{r[i]["sha256"] for i in (0,3,4)})
        positive={r[i]["sha256"] for i in (0,1,2)}
        self.assertTrue(all({x.first_sha,x.second_sha}<=positive and x.samples==180 and x.moving_pairs>=24
                            for x in idx.edges))
        self.assertTrue(any(x.geometry=="fixed-horizontal-crop" for x in idx.edges))
        for selection in ([r[0],r[1]],[r[0],r[2]],[r[0],r[3]],[r[0],r[4]]):
            self.assertTrue(acquisition.verified_coverage(selection,6,8)["met"])
        original=copy.deepcopy(r)
        for selection in ([r[0],r[1]],[r[0],r[2]]):
            new=acquisition.verified_coverage(selection,6,8,duplicate_edges=idx.edges)
            self.assertEqual((new["seconds"],new["sources"],new["met"]),(6.,1,False))
            self.assertEqual(new["visual_duplicate_windows"],1)
        for selection in ([r[0],r[3]],[r[0],r[4]],[r[2],r[4]]):
            new=acquisition.verified_coverage(selection,6,8,duplicate_edges=idx.edges)
            self.assertEqual((new["seconds"],new["sources"],new["met"]),(12.,2,True))
        total=acquisition.verified_coverage(r,6,8,duplicate_edges=idx.edges)
        self.assertEqual((total["seconds"],total["sources"],total["verified_packets"]),(18.,3,5))
        self.assertEqual(total["visual_duplicate_windows"],2)
        self.assertEqual(r,original) # no receipt/clip removal or mutation
        self.assertTrue(all(Path(path).exists() for path,_ in rows))
        self.assertLessEqual(idx.bytes,MAX_BYTES);self.assertLessEqual(len(idx.packets),MAX_PACKETS)
        self.assertLessEqual(len(idx.edges),MAX_EDGES)
        # Direct proof must not be extended transitively or from arbitrary
        # metadata. Independently compare actual B and C to create the
        # chain A-B/B-C while withholding A-C. B suppressed by A may not
        # then suppress C. The operational cache uses direct anchors instead.
        a,b,c=(r[i]["sha256"] for i in (0,1,2))
        pb=_packet(self.paths[1],e.media_info(self.paths[1]),r[1],e.ffmpeg_frames)
        pc=_packet(self.paths[2],e.media_info(self.paths[2]),r[2],e.ffmpeg_frames)
        bc=direct_edges(pb,pc)
        self.assertEqual(len(bc),1)
        direct=[ed for ed in idx.edges if {ed.first_sha,ed.second_sha}=={a,b}]+[bc[0][0]]
        self.assertEqual(len(direct),2)
        chain=acquisition.verified_coverage(r[:3],6,8,duplicate_edges=direct)
        self.assertEqual((chain["seconds"],chain["sources"]),(12.,2))
        # A reupload's lexical video ID is not a new anchor if its actual
        # footage was directly matched to the existing one.
        shuffled=[dict(r[0],vid="zzzzzzzzzzz"),dict(r[1],vid="aaaaaaaaaaa"),dict(r[2],vid="bbbbbbbbbbb")]
        self.assertEqual(acquisition.verified_coverage(shuffled,6,8,duplicate_edges=idx.edges)["seconds"],6.)
        # Capacity one still proves both directly against A: fully matched
        # packets consume no redundant cache slot and cannot evict A.
        limited=DuplicateWindowIndex()
        with mock.patch("studio.acquisition_visual.MAX_PACKETS",1):
            for i in (0,1,2):
                limited.observe(self.paths[i],e.media_info(self.paths[i]),r[i],e.ffmpeg_frames)
        self.assertEqual(len(limited.packets),1)
        self.assertEqual(limited.packets[0].sha,a)
        self.assertEqual(len(limited.edges),2)
        capped=acquisition.verified_coverage(r[:3],6,8,duplicate_edges=limited.edges)
        self.assertEqual((capped["seconds"],capped["sources"],capped["met"]),(6.,1,False))
        stale=dict(r[1],windows=[dict(start=0.,end=5.)])
        self.assertEqual(acquisition.verified_coverage([r[0],stale],6,8,duplicate_edges=idx.edges)["seconds"],11.)
        forged=dict(r[1],visual_duplicate_group="same",duplicate_verified=True)
        self.assertTrue(acquisition.verified_coverage([r[0],forged],6,8,duplicate_edges=[{"verified":True}])["met"])
        self.assertEqual(acquisition.verified_coverage(list(reversed(r)),6,8,duplicate_edges=idx.edges),total)
        print("Actual heldout same action reencode and crop: 12s/2 falsely sufficient -> 6s/1 insufficient, "
              "single-frame changed action/outside-crop action retained; 5 qualified packets, 3 independent sources.")
        print("Dense direct evidence:",idx.measurements)

    def test_actual_gather_does_not_stop_on_reencoded_first_batch(self):
        e=self.e
        # Actual locally authored returned files; only discovery/downloader
        # orchestration is simulated. Different action at one frame is kept.
        selected=[0,1,3]
        items=[dict(id=self.meta[i]["vid"],duration=60.,title="Authored object action",
                    channel=f"source{i}",views=1000-i,site="yt") for i in selected]
        by_id={m["vid"]:j for j,m in enumerate(self.meta)}
        calls=[];messages=[];actual_sh=e.sh
        def screen(candidates,name,ref,progress,limit):
            rows=list(candidates)[:limit]
            for row in rows:
                i=by_id[row["id"]]
                row.update(R=1.-i*.1,Q=1.,cls="highly relevant",why=["authored control candidate"],
                           qwhy=["verified later"],dhash=None,meta={"max_h":1080})
            return rows
        def download(picks,dest,name,per_video,clip_len,progress,done_ids,*,deadline=None):
            calls.append([row["id"] for row in picks])
            result=[]
            for row in picks:
                i=by_id[row["id"]];done_ids.add(row["id"])
                result.append((str(self.paths[i]),dict(self.meta[i])))
            return result
        def sh(args,*a,**kw):
            if args and args[0]=="__OFFLINE_PROVIDER__":
                return mock.Mock(stdout=b"{}")
            return actual_sh(args,*a,**kw)
        with ExitStack() as stack:
            self.actual_analysis(stack)
            for name,out in [("acquisition_subject_context",{"facts":[],"aliases":[]}),
                             ("wikidata_is_human",False),("person_locale",{"langs":[],"names":[]}),
                             ("_search",items),("_ytdlp",["__OFFLINE_PROVIDER__"])]:
                stack.enter_context(mock.patch.object(e,name,return_value=out))
            stack.enter_context(mock.patch.object(e,"sh",side_effect=sh))
            stack.enter_context(mock.patch.object(e,"prescreen",side_effect=screen))
            stack.enter_context(mock.patch.object(e,"_download_moments",side_effect=download))
            result=e.gather_footage("Authored object",str(Path(self.tmp.name)/"gather"),
                                    lambda text=None,**kw:messages.append(text),n_videos=2,clip_len=8.,
                                    brief="Authored object action edit",target_length=6.,analysis_memo=self.memo)
        self.assertEqual(calls[0],[self.meta[0]["vid"],self.meta[1]["vid"]])
        self.assertTrue(any(self.meta[3]["vid"] in batch for batch in calls[1:]),calls)
        self.assertEqual(len(result),3)
        self.assertTrue(any("directly matching visual windows" in str(m) for m in messages))
        self.assertTrue(any("verified usable 6.0/12.0s from 1/2" in str(m) for m in messages))
        self.assertTrue(any("verified coverage target reached" in str(m) and "12.0/12.0s" in str(m) for m in messages))
        self.assertEqual({m["vid"] for _,m in result},{self.meta[i]["vid"] for i in selected})
        print("Actual local adaptive acquisition: first duplicate batch retained but did not stop; distinct action acquired next.")

    def test_actual_shifted_shorter_window_matches_only_unique_local_offset(self):
        e=self.e
        root=Path(self.tmp.name)
        def trim(src,name,start,dur,vf="scale=720:540"):
            dst=root/(name+".mp4")
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-y","-ss",str(start),"-i",str(src),
                            "-t",str(dur),"-an","-vf",vf,"-c:v","libx264","-threads","2",
                            "-preset","ultrafast","-crf","22",str(dst)],check=True)
            return dst
        a=self.paths[0]
        b=trim(a,"shift-24",.8,4)
        c=trim(a,"shift-48",1.6,4)
        different=trim(root/"held-different-action.mp4","shift-different-action",.8,4)
        brief=trim(self.paths[3],"shift-one-frame",.8,4)
        occluded=trim(a,"shift-occlusion",.8,4,
                      "scale=720:540,drawbox=x=280:y=140:w=140:h=180:color=teal:t=fill:enable='between(t,1.5,1.63)'")
        paths=[a,b,c,different,brief,occluded]
        def rows_for(paths):
            return [(str(p),dict(vid=f"offset{i:05d}",sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                                 title="Authored object action")) for i,p in enumerate(paths)]
        rows=rows_for(paths);idx=DuplicateWindowIndex()
        with ExitStack() as stack:
            self.actual_analysis(stack)
            r=e.review_acquired_footage(rows,"Authored object",None,False,False,
                                        memo=self.memo,duplicate_index=idx)
        self.assertEqual(len(r),6)
        self.assertTrue(all(x["quality"]==x["relevance"]=="verified" and
                            x["windows"]==[dict(start=0.,end=x["duration"])] for x in r),r)
        self.assertEqual(len(idx.edges),2) # the genuine different actions are not duplicates
        for edge,start,offset in zip(idx.edges,(.8,1.6),(24,48)):
            self.assertEqual(edge.geometry,"shifted-contained")
            self.assertEqual(edge.first_sha,r[0]["sha256"])
            self.assertEqual(edge.first_window,(0.,6.))
            self.assertEqual(edge.second_window,(0.,4.))
            self.assertEqual(edge.first_matched_window,(start,start+4.))
            self.assertEqual(edge.offset_frames,offset)
            self.assertEqual(edge.samples,120)
        old=acquisition.verified_coverage(r[:3],6,8)
        self.assertEqual((old["seconds"],old["sources"],old["met"]),(14.,3,True))
        new=acquisition.verified_coverage(r[:3],6,8,duplicate_edges=idx.edges)
        self.assertEqual((new["seconds"],new["sources"],new["met"]),(6.,1,False))
        self.assertEqual(new["visual_duplicate_local_seconds"],8.)
        self.assertEqual(new["by_source"],{r[0]["vid"]:6.})
        self.assertEqual(acquisition.verified_coverage(list(reversed(r[:3])),6,8,duplicate_edges=idx.edges),new)
        for negative in r[3:]:
            independent=acquisition.verified_coverage([r[0],negative],6,8,duplicate_edges=idx.edges)
            self.assertEqual((independent["seconds"],independent["sources"]),(10.,2))
        # Proof of B inside A is not proof of two shifted B/C intervals
        # without their actual full longer anchor; it cannot remove A.
        no_anchor=acquisition.verified_coverage(r[1:3],6,8,duplicate_edges=idx.edges)
        self.assertEqual((no_anchor["seconds"],no_anchor["sources"]),(8.,2))
        bad=replace(idx.edges[0],offset_frames=25)
        self.assertEqual(acquisition.verified_coverage(r[:2],6,8,duplicate_edges=[bad])["seconds"],10.)
        bad=replace(idx.edges[0],first_matched_window=(2.8,6.8))
        self.assertEqual(acquisition.verified_coverage(r[:2],6,8,duplicate_edges=[bad])["seconds"],10.)
        self.assertTrue(all(Path(path).exists() for path,_ in rows))
        # Same actual two-second sequence repeated twice in the anchor.
        # Both dense local offsets are valid; neither is uniquely proved.
        short=trim(a,"shift-periodic-short",.8,2)
        repeat=root/"shift-periodic-anchor.mp4"
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-y","-stream_loop","1","-i",str(short),
                        "-t","4","-an","-c:v","libx264","-threads","2","-preset","ultrafast",
                        "-crf","22",str(repeat)],check=True)
        repeated=DuplicateWindowIndex()
        with ExitStack() as stack:
            self.actual_analysis(stack)
            rr=e.review_acquired_footage(rows_for([repeat,short]),"Authored object",None,False,False,
                                         memo=self.memo,duplicate_index=repeated)
        self.assertEqual([x["windows"] for x in rr],[[dict(start=0.,end=4.)],[dict(start=0.,end=2.)]])
        self.assertFalse(repeated.edges)
        pa=_packet(repeat,e.media_info(repeat),rr[0],e.ffmpeg_frames)
        pb=_packet(short,e.media_info(short),rr[1],e.ffmpeg_frames)
        self.assertIsNotNone(_match(pa.frames[:60],pb.frames[:60]))
        self.assertIsNotNone(_match(pa.frames[60:120],pb.frames[:60]))
        print("Actual unique local offset proof 24/48 frames, false 14s/3→6s/1, longer anchor retained, "
              "one-frame/different action/occlusion and two-match ambiguity all abstain.")

    def test_stale_file_and_unavailable_probe_abstain_without_fabricated_edges(self):
        e=self.e;idx=DuplicateWindowIndex();path=self.paths[0];info=e.media_info(path)
        r=dict(self.meta[0],identity="not_required",quality="verified",relevance="verified",
               windows=[dict(start=0.,end=6.)])
        self.assertEqual(info["_duplicate_clock_rate"],30.)
        self.assertEqual(idx.observe(path,dict(info,_probe_success=False),r,e.ffmpeg_frames),[])
        self.assertEqual(idx.observe(path,dict(info,fps=60.),r,e.ffmpeg_frames),[])
        missing=dict(info);missing.pop("_duplicate_clock_rate")
        self.assertEqual(idx.observe(path,missing,r,e.ffmpeg_frames),[])
        self.assertEqual(idx.observe(path,info,dict(r,sha256=[]),e.ffmpeg_frames),[])
        self.assertEqual(len(idx.packets),0)
        altered=Path(self.tmp.name)/"stale-copy.mp4"
        altered.write_bytes(path.read_bytes()+b"changed")
        with self.assertRaises(acquisition.VisualDuplicateSourceChanged):
            idx.observe(altered,info,r,e.ffmpeg_frames)
        self.assertEqual(idx.edges,[])
        # Clock-incomplete or quiet visual evidence must abstain even if a
        # fixture receipt itself is qualified. No actual new source access.
        frames=list(e.ffmpeg_frames(path,128,96,fps=30))
        self.assertEqual(idx.observe(path,info,r,lambda *a,**k:iter(frames[:30])),[])
        self.assertEqual(len(idx.packets),0)


if __name__=="__main__":
    unittest.main()
