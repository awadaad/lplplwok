import base64
import copy
import hashlib
import random
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from studio import director,competition


def authored_source(e,path,variable,positive_origin=False):
    """One actual distinct red picture, made short-lived in VFR version."""
    raw=[]
    for i in range(90):
        pic=np.full((96,160,3),30,np.uint8)
        pic[25:72,48:112]=(0,0,255) if i==16 else (255,0,0)
        cv2.rectangle(pic,(int(i%30),1),(int(i%30)+8,12),(230,230,230),-1)
        raw.append(pic.tobytes())
    expr='if(eq(N,15),59,if(eq(N,16),60,if(eq(N,17),61,N*4)))' if variable else 'N*4'
    if positive_origin:expr='('+expr+')+48'
    p=subprocess.run([e.FFMPEG,'-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','160x96','-r','120','-i','-',
        '-vf','setpts='+expr.replace(',','\\,'),'-fps_mode','vfr','-enc_time_base','1:120','-an','-c:v','libx264',
        '-preset','ultrafast','-crf','0','-threads','1','-y',str(path)],input=b''.join(raw),capture_output=True,timeout=30)
    if p.returncode:raise AssertionError(p.stderr)


def marker(img):
    h,w=img.shape[:2];reg=img[int(h*.3):int(h*.7),int(w*.34):int(w*.66)].astype(float)
    return 'red' if float(np.mean(reg[:,:,2]-reg[:,:,0]))>100 else 'blue' if float(np.mean(reg[:,:,0]-reg[:,:,2]))>100 else 'mixed'


def target_for(e,path,ordinal=16):
    info=e.media_info(path);tb,ticks=e._story_frame_index(path,info['duration']);origin=ticks[0];tick=ticks[ordinal]
    us=round(tb*(tick-origin)*1000000);jpeg=e._story_exact_jpeg(path,ordinal,tick,tb,origin)
    target=dict(source=0,at=us/1000000,source_frame=ordinal,source_pts=tick,source_origin_pts=origin,
        source_time_base=str(tb),source_origin_us=round(tb*origin*1000000),source_time_us=us,
        source_clock_verified='indexed_and_relative_seek' if origin else 'zero_origin_indexed',
        source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),image_sha256=jpeg[1])
    pic=cv2.imdecode(np.frombuffer(base64.b64decode(jpeg[0]),np.uint8),1)
    assert marker(pic)=='red'
    return info,target


def render_for(e,root,path,info,target,silent,name):
    p=e.shot(0,0.,1.2,speed=1.,t0=0.,look='none',no_track=True,story_phase='hook',story_target=target)
    st=e.make_style('montage','normal',None,None,random.Random(1))
    st.update(looks=False,grade=False,sharpen=0.,contrast=1.,sat=1.,grain=0.,vignette=False,glow=0.,end_card=False,loop=True,fade_in=0.,name='fixture',breaks_on=False)
    story=dict(status='directed',anchors=dict(hook=target));out=root/(name+'.mp4')
    with mock.patch.multiple(e,W=160,H=96,FPS=30,_ENC='libx264',master_audio=mock.Mock(return_value=str(silent))):
        e.render([p],[str(path)],[info],root,'silent.wav',None,out,st,'fit',None,None)
    cap=cv2.VideoCapture(str(out));markers=[]
    try:
        while True:
            ok,img=cap.read()
            if not ok:break
            markers.append(marker(img))
    finally:cap.release()
    alignment=director.story_alignment([p],story,rendered=True)[0]
    metrics=competition.inspect_render(dict(path=str(out),fps=30,duration=1.2,timeline=[p],qc={},intentional_silence=True,story_alignment=[alignment]))
    raw=e.sh([e.FFMPEG,'-v','error','-i',str(out),'-an','-f','rawvideo','-pix_fmt','bgr24','-'],timeout=30)
    assert raw.returncode==0
    metrics['decoded_picture_sha256']=hashlib.sha256(raw.stdout).hexdigest()
    return alignment,markers,metrics


class FactualRenderedPictureTests(unittest.TestCase):
    def test_actual_vfr_dropped_picture_not_retained_and_cfr_control_retained(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);silent=root/'silent.m4a'
            subprocess.run([e.FFMPEG,'-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','1.2','-c:a','aac','-y',str(silent)],check=True)
            outputs=[]
            for variable,offset in ((False,False),(True,False),(False,True),(True,True)):
                stem=('vfr' if variable else 'cfr')+('-origin' if offset else '')
                path=root/(stem+'.mp4');authored_source(e,path,variable,offset)
                info,target=target_for(e,path);self.assertFalse(info['has_audio'])
                self.assertEqual(target['source_origin_pts']>0,offset)
                self.assertEqual(round(info['fps']),30);self.assertIsNotNone(e._factual_anchor_reader_pixels(path,target,160,96))
                alignment,markers,metrics=render_for(e,root,path,info,target,silent,stem+'-out')
                self.assertEqual(len(markers),36);self.assertEqual(metrics['frames'],36);self.assertTrue(metrics['silent'])
                self.assertTrue(alignment['logical_source_time_retained'])
                self.assertEqual(alignment['source_error_s'],0.)
                self.assertEqual([i for i,x in enumerate(markers) if x=='red'],[] if variable else [16])
                self.assertEqual(alignment['retained'],not variable)
                self.assertEqual(alignment['source_time_retained'],not variable)
                self.assertEqual(alignment['factual_picture_retained'],not variable)
                self.assertEqual(alignment['rendered_evidence'],'exact-picture-unverified' if variable else 'source-time')
                if variable:self.assertEqual(alignment['factual_picture_evidence'],'target-picture-not-observed')
                if variable and not offset:
                    old,old_markers,old_metrics=render_for(e,root,path,info,dict(source=0,at=target['at']),silent,'logical-only')
                    # Control reproduces old reported retention, despite the
                    # exact same decoded output where red never appeared.
                    self.assertTrue(old['retained']);self.assertNotIn('factual_picture_retained',old)
                    self.assertEqual(old_markers,markers)
                    self.assertEqual(old_metrics['decoded_picture_sha256'],metrics['decoded_picture_sha256'])
                    self.assertEqual(old_metrics['audio_hash'],metrics['audio_hash'])
                    print('ACTUAL VFR TRUTHFUL RECEIPT CONTROL',dict(frame=target['source_frame'],absolute_pts=target['source_pts'],frame_clock_us=target['source_time_us'],before_logical_retained=old['retained'],after_factual_retained=alignment['retained'],decoded_picture_sha256=metrics['decoded_picture_sha256'],audio_sha256=metrics['audio_hash'],frames=metrics['frames']),flush=True)
                outputs.append(metrics['audio_hash'])
            self.assertEqual(len(set(outputs)),1)

    def test_actual_exact_target_digest_and_raw_timestamp_mismatch_abstain(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'control.mp4';authored_source(e,p,False);_,target=target_for(e,p)
            self.assertEqual(marker(e._factual_anchor_reader_pixels(p,target,160,96)),'red')
            for field,value in (('source_sha256','f'*64),('image_sha256','e'*64),('source_pts',target['source_pts']+1),('source_frame',17),('source_time_us',target['source_time_us']+1)):
                self.assertIsNone(e._factual_anchor_reader_pixels(p,dict(target,**{field:value}),160,96),field)

    def test_generic_reader_semantics_unchanged_exact_picture_erasure_not_retained(self):
        target=dict(source=0,at=.5,source_frame=17,image_sha256='a'*64)
        for factual in (False,True):
            anchor=target if factual else dict(source=0,at=.5)
            shot=dict(src=0,s=0.,span=1.,t0=0.,dur=1.,story_phase='hook',story_target=anchor)
            story=dict(status='directed',anchors=dict(hook=anchor))
            director.observe_rendered_anchor(shot,.5,15,30,30,erased_by='white-flash',factual_picture='matched' if factual else None)
            row=director.story_alignment([shot],story,rendered=True)[0]
            self.assertFalse(row['retained']);self.assertEqual(row['rendered_evidence'],'renderer-erased')
            director.observe_rendered_anchor(shot,.5,16,30,30,factual_picture='different' if factual else None)
            row=director.story_alignment([shot],story,rendered=True)[0]
            self.assertEqual(row['retained'],not factual)
            if factual:self.assertFalse(row['factual_picture_retained'])
            else:self.assertNotIn('logical_source_time_retained',row)


if __name__=='__main__':unittest.main()
