"""Decoded visual-only crop-coordinate controls using real tracker/reader/camera."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np


WIDTH,HEIGHT,FPS=640,360,30
OUT_W,OUT_H=180,320


def create_master(path,left,right,top,bottom,direction,scene=False):
    frames=[]
    for i in range(66 if scene else 63):
        frame=np.zeros((HEIGHT,WIDTH,3),np.uint8)
        if scene:
            # One known continuous scene, then a real hard cut at 2.0s.
            # The smaller traveling shape leaves enough background visible
            # for the existing temporal-median scene tracker.
            frame[:,left:WIDTH-right]=130 if i<60 else 190
            if i<60:
                x=int(left+35+390*i/59)
                cv2.rectangle(frame,(x-27,155),(x+27,205),(235,240,235),-1)
        else:
            frame[top:HEIGHT-bottom,left:WIDTH-right]=42
            # This unique bright shape is ground truth, not a center heuristic.
            x=(left+70+100*i/62 if direction=="right" else WIDTH-right-70-100*i/62)
            y=(top+HEIGHT-bottom)/2
            cv2.rectangle(frame,(round(x-57),round(y-41)),(round(x+57),round(y+41)),(205,245,210),-1)
        frames.append(frame)
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                    "-s",f"{WIDTH}x{HEIGHT}","-r",str(FPS),"-i","pipe:0","-an","-threads","1",
                    "-c:v","libx264","-crf","13","-pix_fmt","yuv420p",str(path)],
                   input=np.stack(frames).tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)


def bright(frame):
    return (frame[...,1]>175)&(frame[...,0]>150)&(frame[...,2]>150)


def decoded(frames,path):
    n,h,w,_=frames.shape
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                    "-s",f"{w}x{h}","-r",str(FPS),"-i","pipe:0","-an","-threads","1",
                    "-c:v","libx264","-crf","13","-pix_fmt","yuv420p",str(path)],
                   input=frames.tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)
    data=subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(path),"-an",
                                 "-f","rawvideo","-pix_fmt","bgr24","pipe:1"],timeout=60)
    return np.frombuffer(data,np.uint8).reshape(n,h,w,3)


def measure(editor,root,bars,direction,speed=1.):
    path=root/"source.mp4"
    create_master(path,*bars,direction)
    info=editor.media_info(str(path))
    # Exercise actual bar detection from decoded source, with any model
    # acquisition/detection disabled. No identity data enters this control.
    with patch.object(editor,"face_detector",return_value=None),patch.object(editor,"person_segmenter",return_value=None), \
         patch.object(editor,"person_size",return_value=None):
        analysis=editor.analyze_video(str(path),info)
    box=analysis["box"]
    s,dur=.20,1.45
    prior=editor.crop_center(analysis,s,s+dur*speed)
    plan=editor.shot(0,s,dur,speed=speed,zoom="static",base=1.,cx=prior[0],cy=prior[1],face=False)
    n=round(dur*FPS)
    tau,vel=editor.time_map(plan,n)
    tau,vel=editor.align_render_curve(plan,tau,vel)
    reader=editor.ShotReader(str(path),WIDTH,HEIGHT,s,float(tau[-1])+.2,FPS)
    x0=max(0,int(box[0]*WIDTH));x1=max(x0+2,int(box[2]*WIDTH))
    y0=max(0,int(box[1]*HEIGHT));y1=max(y0+2,int(box[3]*HEIGHT))
    fw,fh=x1-x0,y1-y0
    cw,ch=editor.crop_box(fw,fh)
    old_path=editor.subject_path(str(path),s,plan["span"],prior[0],cw/fw,prior_w=0.)
    new_path=editor.subject_path(str(path),s,plan["span"],prior[0],cw/WIDTH,prior_w=0.)
    assert old_path and new_path
    old_track=editor.timing.tracked_centers(old_path,tau)
    new_raw=editor.timing.tracked_centers(new_path,tau)
    corrected=editor.timing.tracked_centers(new_path,tau,source_width=WIDTH,crop_left=x0,crop_width=fw)
    a,b,traces=[],[],[]
    try:
        for i in range(n):
            step=vel[i] # native FPS and output FPS match
            raw=reader.get(float(tau[i]),smooth=step<.95,blur=step if step>=1.5 else 0)
            sample=reader.sample_time
            assert sample is not None
            mask=bright(raw)
            yy,xx=np.where(mask)
            assert len(xx)>100
            image=raw[y0:y1,x0:x1]
            # Use the production transforms for both paths, with no change
            # to zoom/roll/source time or the actual retrieved frame.
            motion=editor.camera(plan,i/FPS,dur,0)
            previous=editor.camera_transform(motion,fw,fh,cw,ch,float(old_track[i])*fw,fh*.5,False)
            revised=editor.camera_transform(motion,fw,fh,cw,ch,float(corrected[i])*fw,fh*.5,False)
            a.append(cv2.warpAffine(image,previous,(OUT_W,OUT_H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE))
            b.append(cv2.warpAffine(image,revised,(OUT_W,OUT_H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE))
            def camera_x(matrix):
                return float((cv2.invertAffineTransform(matrix)@np.array([OUT_W/2,OUT_H/2,1.]))[0]+x0)
            traces.append(dict(t=round(i/FPS,5),requested=round(float(tau[i])+s,5),actual=round(sample+s,5),
                               object_x=float(xx.mean()),object_area=int(mask.sum()),
                               raw_center=float(new_raw[i]*WIDTH),old_x=camera_x(previous),new_x=camera_x(revised),
                               scale=float(previous[0,0])))
    finally:
        reader.close()
    old=np.stack(a);new=np.stack(b)
    da,db=decoded(old,root/"old.mp4"),decoded(new,root/"new.mp4")
    expected=np.array([t["object_area"]*t["scale"]**2 for t in traces])
    def metrics(im,key):
        visible=bright(im)
        retention=visible.sum((1,2))/expected
        centers=np.array([r[key] for r in traces])
        screen=np.array([np.where(mask)[1].mean() for mask in visible])
        return dict(min_retention=round(float(retention.min()),4),mean_retention=round(float(retention.mean()),4),
                    clipped_frames=int(np.sum(retention<.96)),
                    max_step_px=round(float(np.max(np.abs(np.diff(centers)))),4),
                    max_step_change_px=round(float(np.max(np.abs(np.diff(centers,n=2)))),4),
                    screen_step_change_px=round(float(np.max(np.abs(np.diff(screen,n=2)))),4))
    return dict(box=list(box),active_width=fw,frames=n,
                actual_source_time_first=traces[0]["actual"],actual_source_time_last=traces[-1]["actual"],
                max_time_error_s=round(max(abs(t["actual"]-t["requested"]) for t in traces),5),
                raw_tracker_mean_error_px=round(float(np.mean([abs(t["raw_center"]-t["object_x"]) for t in traces])),4),
                old=metrics(da,"old_x"),new=metrics(db,"new_x"),control_byte_identical=bool(np.array_equal(old,new)),
                decoded_control_byte_identical=bool(np.array_equal(da,db)))


def direct_renderer_control(editor,root,scene=False):
    """Run the actual frame writer, substituting only a video-only mux.

    No audio file is created or opened. The legacy branch reverses only the
    two coordinate fixes at their producer/consumer interfaces.
    """
    path=root/"source.mp4"
    create_master(path,160,0,0,0,"right",scene=scene)
    info=editor.media_info(str(path))
    if scene:
        info["cut_times"]=[2.]  # known hard cut in this constructed source
    with patch.object(editor,"face_detector",return_value=None),patch.object(editor,"person_segmenter",return_value=None), \
         patch.object(editor,"person_size",return_value=None):
        analysis=editor.analyze_video(str(path),info)
    info["box"]=analysis["box"]
    x0=int(info["box"][0]*WIDTH);fw=int(info["box"][2]*WIDTH)-x0
    s,dur=.20,1.45
    speed=.75 if scene else 1.
    prior=editor.crop_center(analysis,s,s+dur*speed)
    pathfn=editor.subject_path
    scenefn=editor.tracking.foreground_path
    samplefn=editor.timing.tracked_centers
    popen=editor.subprocess.Popen
    reader_class=editor.ShotReader
    report={}
    for legacy in (True,False):
        times=[];areas=[];mux=[];scene_tracks=[];shot_tracks=[]
        class Reader(reader_class):
            def get(self,*args,**kwargs):
                frame=super().get(*args,**kwargs)
                times.append(self.sample_time)
                areas.append(int(bright(frame).sum()))
                return frame
        def track(path,start,span,prior_cx,ratio,**kwargs):
            shot_tracks.append(True)
            return pathfn(path,start,span,prior_cx,ratio*WIDTH/fw if legacy else ratio,**kwargs)
        def scene_track(frames,fps,ratio):
            result=scenefn(frames,fps,ratio*WIDTH/fw if legacy else ratio)
            scene_tracks.append(bool(result))
            return result
        def sample(path,tau,**geometry):
            return samplefn(path,tau,**({} if legacy else geometry))
        def visual_mux(cmd,*args,**kwargs):
            cmd=list(cmd)
            if "-map" in cmd and "1:a" in cmd:
                # The renderer's only audio-related boundary is substituted:
                # strip the second input and audio map/codec before launch.
                pos=cmd.index("-i",cmd.index("-i")+1)
                del cmd[pos:pos+2]
                for flag,value in (("-map","1:a"),("-c:a","copy")):
                    pos=next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,value])
                    del cmd[pos:pos+2]
                cmd.insert(-1,"-an")
                assert "unused-no-audio" not in cmd and "1:a" not in cmd
                mux.append(True)
            return popen(cmd,*args,**kwargs)
        style=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,grain=0.,loop=True,glow=0.)
        plan=[editor.shot(0,s,dur,t0=0.,speed=speed,zoom="static",base=1.,cx=prior[0],cy=prior[1],face=False)]
        out=root/("render-old.mp4" if legacy else "render-new.mp4")
        with patch.object(editor,"master_audio",return_value="unused-no-audio"), \
             patch.object(editor,"pick_encoder",return_value="libx264"),patch.object(editor,"ShotReader",Reader), \
             patch.object(editor,"subject_path",side_effect=track), \
             patch.object(editor.tracking,"foreground_path",side_effect=scene_track), \
             patch.object(editor.timing,"tracked_centers",side_effect=sample), \
             patch.object(editor.subprocess,"Popen",side_effect=visual_mux):
            editor.render(plan,[str(path)],[info],root,None,None,out,style,"crop",None,None)
        assert len(mux)==1 and len(times)==len(areas) and all(t is not None for t in times)
        data=subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(out),"-an",
                                     "-f","rawvideo","-pix_fmt","bgr24","pipe:1"],timeout=60)
        frames=np.frombuffer(data,np.uint8).reshape(-1,OUT_H,OUT_W,3)
        assert len(frames)==len(times)
        expected=np.array(areas)*(OUT_H/HEIGHT)**2
        retention=bright(frames).sum((1,2))/expected
        report["old" if legacy else "new"]=dict(frames=len(frames),source_times=[round(t+s,5) for t in times],
            clipped_frames=int(np.sum(retention<.96)),min_retention=round(float(retention.min()),4),
            scene_tracks=scene_tracks,shot_tracks=len(shot_tracks))
    return report


def run():
    import editor_ai as editor
    results={}
    with tempfile.TemporaryDirectory(prefix="editor-subject-crop-") as directory, \
         patch.multiple(editor,W=OUT_W,H=OUT_H,FPS=FPS):
        root=Path(directory)
        for name,bars,direction,speed in (
                ("left_bar",(160,0,0,0),"right",1.),
                ("right_bar",(0,160,0,0),"left",1.),
                ("symmetric",(128,128,0,0),"right",1.),
                ("no_bar",(0,0,0,0),"right",1.),
                ("letterbox",(0,0,48,48),"right",1.),
                ("retimed_left_bar",(160,0,0,0),"right",.75)):
            dst=root/name;dst.mkdir()
            results[name]=measure(editor,dst,bars,direction,speed)
        dst=root/"direct_renderer";dst.mkdir()
        results["direct_renderer"]=direct_renderer_control(editor,dst)
        dst=root/"direct_scene_renderer";dst.mkdir()
        results["direct_scene_renderer"]=direct_renderer_control(editor,dst,scene=True)
    return results


class CropCoordinateTests(unittest.TestCase):
    def test_decoded_subject_retention_and_source_time_identity(self):
        results=run()
        names=("left_bar","right_bar","symmetric","no_bar","letterbox","retimed_left_bar")
        for name in names:
            row=results[name]
            with self.subTest(control=name):
                self.assertEqual(row["frames"],44)
                self.assertLessEqual(row["max_time_error_s"],.001)
                self.assertEqual(row["new"]["clipped_frames"],0)
                self.assertGreater(row["new"]["min_retention"],.96)
                self.assertLess(row["new"]["max_step_change_px"],1.85)
                # Compare decoded screen-centroid step variation to the normal
                # no-bar and letterbox controls, not the clipped marker's area-
                # dependent centroid, which can falsely appear stable.
                self.assertLessEqual(row["new"]["screen_step_change_px"],2.5)
                if name in ("left_bar","right_bar","retimed_left_bar"):
                    self.assertLess(row["old"]["min_retention"],.75)
                    self.assertGreater(row["old"]["clipped_frames"],35)
                    self.assertLess(row["raw_tracker_mean_error_px"],5)
                if name in ("no_bar","letterbox"):
                    self.assertTrue(row["control_byte_identical"])
                    self.assertTrue(row["decoded_control_byte_identical"])
        for name,scene in (("direct_renderer",False),("direct_scene_renderer",True)):
            row=results[name]
            before,after=row["old"],row["new"]
            self.assertEqual(before["frames"],44)
            self.assertEqual(before["source_times"],after["source_times"])
            self.assertGreater(before["clipped_frames"],10)
            self.assertEqual(after["clipped_frames"],0)
            self.assertGreater(after["min_retention"],.96)
            for record in (before,after):
                if scene:
                    self.assertEqual(record["scene_tracks"],[True])
                    self.assertEqual(record["shot_tracks"],0)
                else:
                    self.assertEqual(record["shot_tracks"],1)
        self.assertAlmostEqual(results["direct_scene_renderer"]["new"]["source_times"][-1],1.275)

    def test_coordinate_mapping_once_after_hold_and_reverse_sampling(self):
        from studio.timing import tracked_centers
        path=[(0.,.20),(1.,.51),(2.,.84)]
        tau=np.array([.1,1.3,1.3,.5,1.8])
        raw=tracked_centers(path,tau)
        actual=tracked_centers(path,tau,source_width=641,crop_left=117,crop_width=381)
        np.testing.assert_allclose(actual,np.clip((raw*641-117)/381,0,1))
        self.assertEqual(actual[1],actual[2])
        np.testing.assert_array_equal(raw,tracked_centers(path,tau,source_width=641,crop_left=0,crop_width=641))
        for geometry in (dict(source_width=641,crop_left=-1,crop_width=381),
                         dict(source_width=641,crop_left=320,crop_width=381),
                         dict(source_width=641.5,crop_left=117,crop_width=381)):
            with self.assertRaises(ValueError):
                tracked_centers(path,tau,**geometry)


class AnamorphicFramingTests(unittest.TestCase):
    """Display-space marker geometry, native coded quality and actual portrait writer."""

    @staticmethod
    def source(path,frames,width,height,sar):
        images=np.stack([cv2.resize(f,(width,height),interpolation=cv2.INTER_AREA) for f in frames])
        subprocess.run(["ffmpeg","-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
            "-s",f"{width}x{height}","-r",str(FPS),"-i","pipe:0","-an","-threads","1",
            "-vf",f"setsar={sar}","-c:v","libx264","-crf","12","-pix_fmt","yuv420p",str(path)],
            input=images.tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)

    @staticmethod
    def marker(frames):
        rows=[]
        for frame in frames:
            y,x=np.where(bright(frame))
            assert len(x)>100
            rows.append(((x.max()-x.min()+1)/(y.max()-y.min()+1),x.mean(),len(x),x.min(),x.max()))
        return np.asarray(rows)

    def test_decoded_shape_and_tracking_do_not_jump_at_sample_resolution_cut(self):
        import copy
        import hashlib
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td,patch.multiple(e,W=OUT_W,H=OUT_H,FPS=FPS):
            root=Path(td)
            # Same authored circle in display space, once at a rectangular
            # sample lattice and once at square pixels. Two dark internal
            # landmarks make the shape more than a uniform rectangle.
            frames=[]
            for i in range(90):
                frame=np.full((240,640,3),45,np.uint8);x=245+round(45*i/89)
                cv2.circle(frame,(x,120),33,(215,240,210),-1)
                for dx in (-10,10):cv2.circle(frame,(x+dx,115),3,(30,35,30),-1)
                frames.append(frame)
            a,b=root/"anamorphic.mp4",root/"square.mp4"
            self.source(a,frames,320,240,"2/1");self.source(b,frames,640,240,"1/1")
            srcs=[str(a),str(b)];fingerprints=[hashlib.sha256(p.read_bytes()).hexdigest() for p in (a,b)]
            with patch.object(e,"_square_pixel_size",side_effect=lambda w,h,sar:(w,h)):
                before=[e.media_info(p) for p in srcs]
            after=[e.media_info(p) for p in srcs]
            self.assertEqual((before[0]["w"],before[0]["h"]),(320,240))
            self.assertEqual((after[0]["w"],after[0]["h"]),(640,240))
            self.assertEqual((after[0]["native_w"],after[0]["native_h"]),(320,240))
            self.assertEqual(before[1],after[1])
            plan=[e.shot(i,.1,1.8,t0=1.8*i,cx=.42,cy=.5,zoom="static",base=1.,zi=0.) for i in (0,1)]
            style=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,grain=0.,loop=True,glow=0.)
            popen=e.subprocess.Popen;reader=e.ShotReader
            def render(label,infos):
                out=root/(label+".mp4");times=[];tracks=[];muxed=[]
                class Reader(reader):
                    def get(self,*a,**kw):
                        fr=super().get(*a,**kw);times.append(self.sample_time);return fr
                def mux(cmd,*args,**kwargs):
                    cmd=list(cmd)
                    if "-map" in cmd and "1:a" in cmd:
                        pos=cmd.index("-i",cmd.index("-i")+1)
                        del cmd[pos:pos+2]
                        for flag,val in (("-map","1:a"),("-c:a","copy")):
                            i=next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,val]);del cmd[i:i+2]
                        cmd.insert(-1,"-an");muxed.append(True)
                    return popen(cmd,*args,**kwargs)
                track=e.subject_path
                def real_track(*a,**kw):
                    result=track(*a,**kw);tracks.append(bool(result));return result
                with patch.object(e,"master_audio",return_value="unused-no-audio"), \
                     patch.object(e,"pick_encoder",return_value="libx264"),patch.object(e,"ShotReader",Reader), \
                     patch.object(e,"subject_path",side_effect=real_track), \
                     patch.object(e.subprocess,"Popen",side_effect=mux),patch.dict(e.os.environ,EDITOR_RIFE="off"):
                    e.render(copy.deepcopy(plan),srcs,infos,root,None,None,out,dict(style),"crop",None,None)
                self.assertEqual(tracks,[True,True])
                self.assertEqual(muxed,[True])
                self.assertFalse(subprocess.check_output([e.FFPROBE,"-v","error","-select_streams","a",
                    "-show_entries","stream=index","-of","csv=p=0",str(out)]).strip())
                data=subprocess.check_output([e.FFMPEG,"-v","error","-i",str(out),"-an","-f","rawvideo",
                    "-pix_fmt","bgr24","pipe:1"],timeout=60)
                fs=np.frombuffer(data,np.uint8).reshape(-1,OUT_H,OUT_W,3)
                self.assertEqual(len(fs),108)
                return fs,times
            old,ot=render("old",before);new,nt=render("new",after)
            self.assertEqual(ot,nt)
            self.assertEqual(fingerprints,[hashlib.sha256(p.read_bytes()).hexdigest() for p in (a,b)])
            ma,mb,reference=self.marker(old[:54]),self.marker(new[:54]),self.marker(new[54:])
            self.assertLess(float(np.median(ma[:,0])),.6)
            self.assertLess(float(np.median(ma[:,2])/np.median(reference[:,2])),.6)
            self.assertGreater(float(np.min(mb[:,0])),.95)
            self.assertLess(float(np.max(mb[:,0])),1.05)
            self.assertGreater(float(np.median(mb[:,2])/np.median(reference[:,2])),.96)
            self.assertLess(float(np.max(np.abs(mb[:,1]-reference[:,1]))),2.)
            self.assertGreater(float(np.min(np.r_[mb[:,3],OUT_W-1-mb[:,4]])),30.)
            np.testing.assert_allclose(self.marker(old[54:]),reference,atol=2.,rtol=.005)
            # The AI's directly grabbed frame sees the same true aspect, too.
            grabbed=e.grab_frame(a,.5,320)
            reference_grab=e.grab_frame(b,.5,320)
            self.assertEqual(grabbed.shape,(120,320,3))
            self.assertEqual(grabbed.shape,reference_grab.shape)
            legacy_square=subprocess.check_output([e.FFMPEG,"-v","error","-ss","0.500","-i",str(b),
              "-frames:v","1","-vf","scale=320:-2","-f","rawvideo","-pix_fmt","bgr24","-"])
            np.testing.assert_array_equal(reference_grab,np.frombuffer(legacy_square,np.uint8).reshape(reference_grab.shape))
            print("SAR decoded portrait aspect",float(np.median(ma[:,0])),float(np.median(mb[:,0])),
                  "square",float(np.median(reference[:,0])),"areas",np.median(ma[:,2]),np.median(mb[:,2]),np.median(reference[:,2]))

    def test_coded_quality_and_native_rotation_remain_distinct(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            frame=np.full((240,320,3),45,np.uint8)
            cv2.circle(frame,(160,120),35,(215,240,210),-1)
            src=root/"tall-samples.mp4"
            self.source(src,[frame]*20,320,120,"1/2")
            info=e.media_info(str(src))
            self.assertEqual((info["w"],info["h"]),(320,240))
            self.assertEqual((info["native_w"],info["native_h"]),(320,120))
            self.assertEqual(e.clip_extra_quality(str(src),info)["h_native"],120)
            self.assertEqual(e.grab_frame(src,.1,160).shape,(120,160,3))
            rot=root/"rot.mp4"
            # Modern FFmpeg option is exact, older builds may use rotate
            # metadata on remux; always verify resulting orientation.
            result=subprocess.run([e.FFMPEG,"-v","error","-nostdin","-display_rotation:v:0","90","-i",
                str(src),"-c","copy",str(rot)],capture_output=True,timeout=60)
            if result.returncode:
                subprocess.run([e.FFMPEG,"-y","-v","error","-nostdin","-i",str(src),"-c","copy",
                    "-metadata:s:v:0","rotate=90",str(rot)],check=True,timeout=60)
            rotated=e.media_info(str(rot))
            self.assertEqual((rotated["w"],rotated["h"]),(240,320))
            self.assertEqual((rotated["native_w"],rotated["native_h"]),(120,320))
            self.assertEqual(e.grab_frame(rot,.1,120).shape,(160,120,3))
            self.assertEqual(e.clip_extra_quality(str(rot),rotated)["h_native"],120)

    def test_bounded_valid_rational_and_invalid_square_fallback(self):
        import editor_ai as e
        self.assertEqual(e._square_pixel_size(720,576,"16:15"),(768,576))
        self.assertEqual(e._square_pixel_size(720,480,"8:9"),(720,540))
        for sar in (None,"N/A","0:1","1:0","-1:2","2:-1","x:2",[],"500:1","1:600","1:"+"2"*40):
            self.assertEqual(e._square_pixel_size(320,240,sar),(320,240))
        w,h=e._square_pixel_size(7680,4320,"3:2")
        self.assertLessEqual(max(w,h),8192)
        self.assertAlmostEqual(w/h,7680*1.5/4320,delta=.001)


class ContiguousJoinFramingTests(unittest.TestCase):
    """True source-contiguous motion, actual shot reader/track/portrait writer."""

    @staticmethod
    def source(path, speed, occlusion=False, hard_cut=False):
        frames=[]
        for i in range(90):
            bg=55 if hard_cut and i>=39 else 130
            frame=np.full((HEIGHT,WIDTH,3),bg,np.uint8);x=70+i*speed
            cv2.rectangle(frame,(30,25),(80,65),(170,170,170),-1)
            if not (occlusion and 33<=i<=41):
                cv2.rectangle(frame,(x-30,145),(x+30,215),(235,240,235),-1)
            frames.append(frame)
        subprocess.run(["ffmpeg","-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
            "-s",f"{WIDTH}x{HEIGHT}","-r",str(FPS),"-i","pipe:0","-an","-threads","1",
            "-c:v","libx264","-crf","12","-pix_fmt","yuv420p",str(path)],
            input=np.stack(frames).tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)

    @staticmethod
    def markers(frames):
        centers=[];areas=[]
        for frame in frames:
            _,x=np.where((frame[...,0]>205)&(frame[...,1]>205)&(frame[...,2]>205))
            centers.append(float(x.mean()) if len(x) else np.nan);areas.append(len(x))
        return np.asarray(centers),np.asarray(areas)

    def paired(self, editor, root, movement, occlusion=False, hard_cut=False, known_cut=False, effect=False):
        import copy
        src=root/"source.mp4";self.source(src,movement,occlusion,hard_cut)
        info=editor.media_info(str(src));info["cut_times"]=[1.3] if known_cut else []
        plan=[editor.shot(0,.1,1.2,t0=0.,cx=(70+20*movement)/WIDTH,cy=.5,zoom="static",base=1.,zi=0.),
              editor.shot(0,1.3,1.2,t0=1.2,cx=(70+60*movement)/WIDTH,cy=.5,zoom="static",base=1.,zi=0.)]
        if effect:plan[0]["tout"]=plan[1]["tin"]="zoom"
        popen=editor.subprocess.Popen;reader=editor.ShotReader
        style=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,grain=0.,loop=True,glow=0.)
        out=[]
        for legacy in (True,False):
            path=root/("old.mp4" if legacy else "new.mp4");times=[];tracks=[];muxed=[]
            class Reader(reader):
                def get(self,*a,**kw):
                    fr=super().get(*a,**kw);times.append(self.sample_time);return fr
            def mux(cmd,*args,**kwargs):
                cmd=list(cmd)
                if "-map" in cmd and "1:a" in cmd:
                    pos=cmd.index("-i",cmd.index("-i")+1);del cmd[pos:pos+2]
                    for flag,val in (("-map","1:a"),("-c:a","copy")):
                        i=next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,val]);del cmd[i:i+2]
                    cmd.insert(-1,"-an");muxed.append(True)
                return popen(cmd,*args,**kwargs)
            track=editor.subject_path
            def real_track(*a,**kw):
                result=track(*a,**kw);tracks.append(bool(result));return result
            real_window=editor.tracking.contiguous_window
            with patch.object(editor,"master_audio",return_value="unused-no-audio"), \
                 patch.object(editor,"pick_encoder",return_value="libx264"),patch.object(editor,"ShotReader",Reader), \
                 patch.object(editor,"subject_path",side_effect=real_track), \
                 patch.object(editor.tracking,"contiguous_window",side_effect=(lambda *a:None) if legacy else real_window), \
                 patch.object(editor.subprocess,"Popen",side_effect=mux),patch.dict(editor.os.environ,EDITOR_RIFE="off"):
                editor.render(copy.deepcopy(plan),[str(src)],[info],root,None,None,path,dict(style),"crop",None,None)
            self.assertEqual(muxed,[True])
            self.assertFalse(subprocess.check_output([editor.FFPROBE,"-v","error","-select_streams","a",
                "-show_entries","stream=index","-of","csv=p=0",str(path)]).strip())
            data=subprocess.check_output([editor.FFMPEG,"-v","error","-i",str(path),"-an","-f","rawvideo",
                "-pix_fmt","bgr24","pipe:1"],timeout=60)
            fs=np.frombuffer(data,np.uint8).reshape(-1,OUT_H,OUT_W,3)
            self.assertEqual(len(fs),72);out.append((fs,times,tracks))
        self.assertEqual(out[0][1],out[1][1])  # exact source frame clocks and cut unchanged
        return out

    def test_real_join_reuses_confirmed_motion_and_preserves_occlusion(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as td,patch.multiple(editor,W=OUT_W,H=OUT_H,FPS=FPS):
            root=Path(td)
            for occlusion in (False,True):
                dest=root/str(occlusion);dest.mkdir()
                old,new=self.paired(editor,dest,5,occlusion=occlusion)
                a,areas0=self.markers(old[0]);b,areas1=self.markers(new[0])
                self.assertEqual(old[2],[True,True])
                self.assertEqual(new[2],[])  # one confirmed shared track, no reset
                if not occlusion:
                    self.assertGreater(abs(a[36]-a[35]),8.)
                    self.assertLess(abs(b[36]-b[35]),1.)
                    self.assertLess(float(np.max(np.abs(b[28:42]-90))),2.)
                    self.assertGreater(int(np.min(areas1[28:42])),3000)
                else:
                    self.assertLess(areas0[29],500)
                    self.assertGreater(areas1[29],3000)
                    self.assertGreater(areas1[39],3000)
                    np.testing.assert_array_equal(np.flatnonzero(areas1==0),np.arange(30,39))
                    self.assertLess(abs(b[39]-b[29]),2.)
                points=lambda x:[float(v) if np.isfinite(v) else None for v in x]
                print(json.dumps(dict(occlusion=occlusion,old_center=points(a[29:40]),
                                      new_center=points(b[29:40]),old_area=areas0[29:40].tolist(),
                                      new_area=areas1[29:40].tolist()),allow_nan=False))

    def test_real_ambiguous_path_and_deliberate_or_undetected_cut_are_unchanged(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as td,patch.multiple(editor,W=OUT_W,H=OUT_H,FPS=FPS):
            root=Path(td)
            # Slow ambiguous region (shared tracker abstains), intentional
            # transition, known source scene cut, and a real abrupt decoded
            # scene change even though the supplied cut inventory is empty.
            for label,movement,kwargs in (("ambiguous",3,{}),("deliberate",5,dict(effect=True)),
                        ("known",5,dict(hard_cut=True,known_cut=True)),("undetected",5,dict(hard_cut=True))):
                with self.subTest(case=label):
                    dest=root/label;dest.mkdir()
                    old,new=self.paired(editor,dest,movement,**kwargs)
                    self.assertEqual(old[2],new[2])
                    np.testing.assert_array_equal(old[0],new[0])


if __name__=="__main__":
    if "--probe" in sys.argv:
        print(json.dumps(run(),indent=2))
    else:
        unittest.main()


class ActivePictureGradeTests(unittest.TestCase):
    """Actual silent masters: discarded padding is not exposure evidence."""

    @staticmethod
    def source(editor,path,frames):
        _,h,w,_=frames.shape
        subprocess.run([editor.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                        "-s",f"{w}x{h}","-r",str(FPS),"-i","pipe:0","-an","-threads","1",
                        "-c:v","ffv1","-pix_fmt","bgr0",str(path)],input=frames.tobytes(),
                       check=True,stderr=subprocess.PIPE,timeout=60)

    @staticmethod
    def actual_render(editor,root,srcs,infos,plan,label,prior=False):
        import copy
        popen,reader,matching=editor.subprocess.Popen,editor.ShotReader,editor.shot_color_luts
        times,muxes=[],[]
        class Reader(reader):
            def get(self,*a,**kw):
                frame=super().get(*a,**kw)
                times.append(self.sample_time)
                return frame
        def mux(cmd,*args,**kwargs):
            cmd=list(cmd)
            if "-map" in cmd and "1:a" in cmd:
                pos=cmd.index("-i",cmd.index("-i")+1)
                del cmd[pos:pos+2]
                for flag,val in (("-map","1:a"),("-c:a","copy")):
                    i=next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,val])
                    del cmd[i:i+2]
                cmd.insert(-1,"-an")
                assert "unused-no-audio" not in cmd
                muxes.append(True)
            return popen(cmd,*args,**kwargs)
        def grade(plan,srcs,infos=None):
            # The previous code measured exactly the same decoded
            # thumbnails but ignored the render's admitted crop.
            return matching(plan,srcs,None if prior else infos)
        style=dict(contrast=1.,sat=1.,looks=True,grade=False,sharpen=0.,
                   vignette=False,grain=0.,loop=True,glow=0.)
        out=root/(label+".mp4")
        with patch.object(editor,"master_audio",return_value="unused-no-audio"), \
             patch.object(editor,"pick_encoder",return_value="libx264"),patch.object(editor,"ShotReader",Reader), \
             patch.object(editor,"shot_color_luts",side_effect=grade), \
             patch.object(editor.subprocess,"Popen",side_effect=mux),patch.dict(editor.os.environ,EDITOR_RIFE="off"):
            editor.render(copy.deepcopy(plan),srcs,infos,root,None,None,out,style,"crop",None,None)
        assert muxes==[True]
        assert not subprocess.check_output([editor.FFPROBE,"-v","error","-select_streams","a",
            "-show_entries","stream=index","-of","csv=p=0",str(out)]).strip()
        data=subprocess.check_output([editor.FFMPEG,"-v","error","-i",str(out),"-an","-f","rawvideo",
                                      "-pix_fmt","bgr24","pipe:1"],timeout=60)
        frames=np.frombuffer(data,np.uint8).reshape(-1,OUT_H,OUT_W,3)
        assert len(frames)==len(times)==90 and all(t is not None for t in times)
        return frames,times

    def test_decoded_matching_excludes_admitted_discarded_near_black_pillarbox(self):
        import hashlib
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as td,patch.multiple(editor,W=OUT_W,H=OUT_H,FPS=FPS):
            root=Path(td)
            frames=[]
            # Nonextreme grayscale/chromatic plateaus distinguish exposure
            # and color without confusing actual matching with compression.
            colors=[(65,75,90),(95,110,135),(132,148,160),(175,183,194),(213,215,220),(53,56,60)]
            for i in range(45):
                frame=np.zeros((OUT_H,OUT_W,3),np.uint8)
                for j,color in enumerate(colors):
                    frame[j*53:(j+1)*53 if j<5 else OUT_H]=color
                cv2.rectangle(frame,(50+i%25,110),(75+i%25,140),(140,145,150),-1)
                frames.append(frame)
            active=np.stack(frames)
            padded=np.pad(active,((0,0),(0,0),(90,90),(0,0)),constant_values=16)
            a,b=root/"full.mkv",root/"encoded-padding.mkv"
            self.source(editor,a,active)
            self.source(editor,b,padded)
            paths=[a,b];srcs=[str(p) for p in paths]
            hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
            infos=[editor.media_info(p) for p in srcs]
            for p,info in zip(srcs,infos):
                self.assertFalse(info["has_audio"])
                with patch.object(editor,"face_detector",return_value=None), \
                     patch.object(editor,"person_segmenter",return_value=None), \
                     patch.object(editor,"person_size",return_value=None):
                    analysis=editor.analyze_video(p,info)
                info["box"]=analysis["box"]
            self.assertEqual(infos[0]["box"],(0.,0.,1.,1.))
            # The existing analyzer admits a conservative crop, not hand
            # annotated ground truth. The camera's centered viewport then
            # presents the same authored 180px active picture in both.
            self.assertTrue(.20<infos[1]["box"][0]<.26)
            self.assertTrue(.74<infos[1]["box"][2]<.80)
            plan=[editor.shot(si,0.,1.,t0=float(j),zoom="static",base=1.,zi=0.,no_track=True)
                  for j,si in enumerate([0,1,0])]
            before,bt=self.actual_render(editor,root,srcs,infos,plan,"before",prior=True)
            after,at=self.actual_render(editor,root,srcs,infos,plan,"after")
            self.assertEqual(bt,at)
            self.assertEqual(hashes,[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])
            def mismatch(fr):
                return float(np.mean(np.abs(fr[:30].astype(np.int16)-fr[30:60].astype(np.int16))))
            old,new=mismatch(before),mismatch(after)
            self.assertGreater(old,25.)
            self.assertLess(new,8.)
            self.assertLess(new,old*.25)
            # Other unboxed shots need no corrective new grade. Encoding
            # context may differ by a rounding level, compare decoded flat
            # patches instead of compressed container bytes.
            def swatch(fr,shot,j):
                return np.median(fr[shot*30+15,j*53+10:j*53+40,40:100],axis=(0,1))
            for j in (0,1,3,4,5):
                np.testing.assert_allclose(swatch(before,0,j),swatch(after,0,j),atol=2.)
                np.testing.assert_allclose(swatch(before,2,j),swatch(after,2,j),atol=2.)
            old_shadow=swatch(before,1,0);new_shadow=swatch(after,1,0)
            old_highlight=swatch(before,1,4);new_highlight=swatch(after,1,4)
            self.assertGreater(float(np.abs(old_shadow-swatch(before,0,0)).mean()),35.)
            self.assertLess(float(np.abs(new_shadow-swatch(after,0,0)).mean()),12.)
            self.assertGreater(float(np.abs(old_highlight-swatch(before,0,4)).mean()),20.)
            self.assertLess(float(np.abs(new_highlight-swatch(after,0,4)).mean()),4.)
            # Without actual admitted cropping, the original estimator is
            # unchanged. Intentional dark/film looks remain distinctly
            # contrasted and must not be homogenized by this correction.
            plain=[editor.shot(0,0.,1.,t0=float(j),zoom="static",base=1.,zi=0.,no_track=True,look=look)
                   for j,look in enumerate((None,"dark","film"))]
            c0,ct0=self.actual_render(editor,root,srcs,infos,plain,"contrast-old",prior=True)
            c1,ct1=self.actual_render(editor,root,srcs,infos,plain,"contrast-new")
            self.assertEqual(ct0,ct1)
            np.testing.assert_array_equal(c0,c1)
            self.assertGreater(float(swatch(c1,0,0).mean()-swatch(c1,1,0).mean()),15.)
            # A malformed or too-small crop cannot justify excluding any
            # pixels. The two-input form remains the exact original path.
            base=editor.shot_color_luts(plan,srcs)
            for box in (None,(float("nan"),0,1,1),(-.1,0,1,1),(1,0,.5,1),(.4,.4,.401,.401)):
                unknown=[infos[0],dict(infos[1],box=box)]
                for expected,actual in zip(base,editor.shot_color_luts(plan,srcs,unknown)):
                    np.testing.assert_array_equal(expected,actual)
            print(json.dumps(dict(old_active_mae=old,new_active_mae=new,crop=infos[1]["box"],frames=len(at),
                shadow_before=old_shadow.tolist(),shadow_after=new_shadow.tolist(),
                highlight_before=old_highlight.tolist(),highlight_after=new_highlight.tolist(),
                contrast_control_identical=True)))
