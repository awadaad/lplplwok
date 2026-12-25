"""Visual-only paired fixture: diagnostic labels must never hide video pixels."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

import cv2
import numpy as np
from studio import competition,critic


def make_master(path,w,h):
    fps=12
    frames=[]
    for i in range(24):
        frame=np.full((h,w,3),(46,62,88),np.uint8)
        # A title-like row of white picture marks near the actual top edge.
        # These are part of the rendered video, not sheet annotations.
        for x in np.linspace(.59,.91,6):
            cv2.rectangle(frame,(round((x-.015)*w),round(.005*h)),
                          (round((x+.015)*w),round(.035*h)),(255,255,255),-1)
        # Asymmetric moving colored marker makes frame choice and orientation
        # independently measurable, instead of using identical stills.
        cx=round(w*(.15+.65*i/23))
        cy=round(h*(.55+.18*i/23))
        cv2.circle(frame,(cx,cy),max(4,round(.055*min(w,h))),(15,235,29),-1)
        frames.append(frame)
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                    "-s",f"{w}x{h}","-r",str(fps),"-i","pipe:0","-an","-threads","1",
                    "-c:v","libx264","-pix_fmt","yuv420p",str(path)],
                   input=np.stack(frames).tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)
    return fps


def old_tile(image,row):
    """The exact prior color-sheet in-picture metadata operation."""
    image=image.copy()
    cv2.rectangle(image,(0,0),(384,34),(0,0,0),-1)
    status=row["status"]
    cv2.putText(image,f"{row['t0']:.1f}s  {status}",(4,13),0,.42,
                (80,255,80) if status.startswith("CONFIRMED") else (40,40,255),1,cv2.LINE_AA)
    cv2.putText(image,row["source"][:46],(4,28),0,.36,(230,230,230),1,cv2.LINE_AA)
    return image


def measure(path,fps,root):
    rows=[dict(t0=i/3,dur=1/3,status="CONFIRMED 100%",source=f"fixture {i+1}") for i in range(6)]
    path_new=root/"new.jpg"
    assert critic.color_midpoint_sheet(path,rows,path_new,fps)==str(path_new)
    new=cv2.imread(str(path_new))
    cap=cv2.VideoCapture(str(path))
    expected=[]
    try:
        for row in rows:
            index=int((row["t0"]+row["dur"]/2)*fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES,index)
            ok,frame=cap.read()
            assert ok
            h,w=frame.shape[:2]
            expected.append(cv2.resize(frame,(384,int(384*h/w))))
    finally:
        cap.release()
    h,w=expected[0].shape[:2]
    legacy=[old_tile(frame,row) for frame,row in zip(expected,rows)]
    legacy.extend(np.zeros_like(legacy[0]) for _ in range(4))
    old_path=root/"old.jpg"
    cv2.imwrite(str(old_path),np.vstack([np.hstack(legacy[:5]),np.hstack(legacy[5:])]),
                [cv2.IMWRITE_JPEG_QUALITY,85])
    old=cv2.imread(str(old_path))
    result=dict(image_shape=[h,w],legacy_sheet_shape=list(old.shape[:2]),
                corrected_sheet_shape=list(new.shape[:2]),glyph_pixels=0,
                old_glyph_recalled=0,new_glyph_recalled=0,old_top_mae=[],new_top_mae=[],
                max_marker_error_px=0.,max_y_marker_error_px=0.)
    def center(image):
        good=(image[...,1]>155)&(image[...,1]>image[...,0].astype(np.int16)+50)&(image[...,1]>image[...,2].astype(np.int16)+50)
        y,x=np.where(good)
        return float(x.mean()),float(y.mean())
    for i,frame in enumerate(expected):
        r,c=divmod(i,5)
        reference=frame
        before=old[r*h:(r+1)*h,c*w:(c+1)*w]
        y0=r*(h+34)+34
        after=new[y0:y0+h,c*w:(c+1)*w]
        assert after.shape==reference.shape
        # All white picture pixels inside the region the old metadata bar
        # covered; reject label text by restricting to the title's true area.
        area=np.s_[0:35,210:370]
        glyph=np.all(reference[area]>228,axis=2)
        result["glyph_pixels"]+=int(glyph.sum())
        result["old_glyph_recalled"]+=int(np.sum(glyph & np.all(before[area]>228,axis=2)))
        result["new_glyph_recalled"]+=int(np.sum(glyph & np.all(after[area]>228,axis=2)))
        result["old_top_mae"].append(float(np.abs(before[:35].astype(np.int16)-reference[:35]).mean()))
        result["new_top_mae"].append(float(np.abs(after[:35].astype(np.int16)-reference[:35]).mean()))
        a,b=center(after),center(reference)
        result["max_marker_error_px"]=max(result["max_marker_error_px"],abs(a[0]-b[0]))
        result["max_y_marker_error_px"]=max(result["max_y_marker_error_px"],abs(a[1]-b[1]))
    for key in ("old_top_mae","new_top_mae"):
        result[key]=round(float(np.mean(result[key])),5)
    result["old_glyph_recall"]=round(result["old_glyph_recalled"]/result["glyph_pixels"],5)
    result["new_glyph_recall"]=round(result["new_glyph_recalled"]/result["glyph_pixels"],5)
    header=new[:34,:384]
    result["header_green_pixels"]=int(np.sum((header[...,1]>150)&(header[...,1]>header[...,2].astype(np.int16)+40)))
    result["source_label_pixels"]=int(np.sum(np.min(header[19:33],axis=2)>145))
    single=root/"single.jpg"
    assert critic.color_midpoint_sheet(path,rows[:1],single,fps)==str(single)
    result["single_sheet_shape"]=list(cv2.imread(str(single)).shape[:2])
    empty=new[h+34:2*(h+34),384:768]
    result["unused_picture_gray_mae"]=round(float(np.abs(empty[34:].astype(np.int16)-128).mean()),5)
    result["unused_header_marks"]=int(np.sum(np.min(empty[:34],axis=2)<90))
    # Confirm the actual comparison's image bytes and diagnostic-layout
    # warning, without pretending a mocked model proves a preference.
    ask=Mock(return_value={"winner":1,"reason":"fixture"})
    import hashlib
    decoded=np.frombuffer(competition.decode_video(str(path)),np.uint8).reshape(-1,54,96)
    aspect=competition.review_display_aspect(path)
    master=hashlib.sha256(path.read_bytes()).hexdigest()
    def comparison(timeline,label):
        overview,coverage=critic.sequence_review(decoded,fps,timeline,root/(label+"-sequence.jpg"),display_aspect=aspect)
        rgb=competition.decode_review_colors(path,critic.color_sample_plan(coverage['sample_frames']),aspect)
        color,color_record=critic.compact_color_review(rgb,coverage,root/(label+"-color.jpg"))
        coverage['master_sha256']=color_record['master_sha256']=master
        return dict(_sequence_sheet=overview,_sequence_review=coverage,_color_review_sheet=color,_color_review=color_record)
    first=comparison(rows,'six-shots');second=comparison([dict(t0=0.,dur=2.)],'one-shot')
    # Different actual time-sampled contacts of the same encoded fixture test
    # exact compact image transport/layout wording, not genuine preference.
    competition.compare_sheets(first,second,{},ask)
    prompt=ask.call_args.args[0]
    result["review_receives_exact_sheet"]=base64.b64decode(ask.call_args.kwargs["images"][0])==Path(first['_color_review_sheet']).read_bytes()
    result["review_layout_warning"]="diagnostic layout, not on-screen content" in prompt
    repair=Mock(return_value={"index":1,"action":"clean_transition","reason":"fixture"})
    competition.propose_repair({"sheet":path_new,"_motion_sheet":path_new,"pace":1.,
                                "timeline":[{"dur":1.},{"dur":1.}],"fps":fps},
                               {"watch":{"joins":[dict(index=1,kind="zoom",cost=.3,
                                                       accent=0.,detail_loss=.1)]}},
                               {},repair)
    result["repair_layout_warning"]="diagnostic layout, not on-screen content" in repair.call_args.args[0]
    return result


def run():
    results={}
    with tempfile.TemporaryDirectory(prefix="editor-color-sheet-") as directory:
        for name,w,h in (("portrait",180,320),("square",180,180),("landscape",320,180)):
            root=Path(directory)/name
            root.mkdir()
            path=root/"master.mp4"
            fps=make_master(path,w,h)
            results[name]=measure(path,fps,root)
    return results


class ColorReviewSheetTests(unittest.TestCase):
    def test_paired_encoded_silent_controls(self):
        for name,row in run().items():
            with self.subTest(format=name):
                h,w=row["image_shape"]
                self.assertEqual(row["corrected_sheet_shape"],[2*(h+34),5*w])
                self.assertEqual(w,384)
                self.assertGreater(row["glyph_pixels"],100)
                self.assertLess(row["old_glyph_recall"],.1)
                self.assertGreater(row["new_glyph_recall"],.93)
                self.assertLess(row["new_top_mae"],2.5)
                self.assertGreater(row["old_top_mae"],row["new_top_mae"]+20.)
                self.assertLess(row["max_marker_error_px"],.6)
                self.assertLess(row["max_y_marker_error_px"],.6)
                self.assertGreater(row["header_green_pixels"],10)
                self.assertGreater(row["source_label_pixels"],10)
                self.assertEqual(row["single_sheet_shape"],[h+34,w])
                self.assertLess(row["unused_picture_gray_mae"],.1)
                self.assertGreater(row["unused_header_marks"],10)
                self.assertTrue(row["review_receives_exact_sheet"])
                self.assertTrue(row["review_layout_warning"])
                self.assertTrue(row["repair_layout_warning"])

    def test_out_of_bounds_dimensions_omitted_and_capture_released(self):
        cap=Mock()
        cap.get.return_value=12
        cap.read.return_value=(True,np.zeros((100,5,3),np.uint8))
        with tempfile.TemporaryDirectory() as td,patch("cv2.VideoCapture",return_value=cap):
            dest=Path(td)/"sheet.jpg"
            self.assertIsNone(critic.color_midpoint_sheet("fixture.mp4",[dict(t0=0.,dur=1.)],dest))
            self.assertFalse(dest.exists())
        cap.release.assert_called_once()


class SequenceReviewEvidenceTests(unittest.TestCase):
    @staticmethod
    def ending_master(path,x):
        """Two matched visual controls differ only in their actual final frame."""
        n=60;fps=30
        frames=np.full((n,54,96),55,np.uint8)
        for i in range(n): frames[i,16:30,4+i%58:18+i%58]=195
        frames[-1]=65;frames[-1,10:38,x:x+18]=230
        subprocess.run(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','gray','-s','96x54','-r','30',
                    '-i','pipe:0','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-map','0:v:0','-map','1:a:0',
                    '-t','2','-g','1','-qp','0','-c:v','libx264','-pix_fmt','yuv420p','-threads','1','-c:a','aac',str(path)],
                    input=frames.tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)
        sheet=critic.color_midpoint_sheet(path,[dict(t0=0.,dur=2.,status='',source='fixture')],path.with_suffix('.color.jpg'),fps)
        return dict(path=path,sheet=sheet,ai=True,fps=fps,duration=2.,timeline=[dict(t0=0.,dur=2.,tin=None)],
                    pace=2.,qc={},intentional_silence=True)

    def test_actual_unseen_ending_now_reaches_model_or_abstains(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            results=[self.ending_master(root/(name+'.mp4'),x) for name,x in [('A',8),('B',70)]]
            metrics=[competition.inspect_render(r) for r in results]
            decoded=[np.frombuffer(competition.decode_video(str(r['path'])),np.uint8).reshape(60,54,96) for r in results]
            self.assertTrue(np.array_equal(decoded[0][:-1],decoded[1][:-1]))
            self.assertFalse(np.array_equal(decoded[0][-1],decoded[1][-1]))
            self.assertTrue(all(m['silent'] and m['frames']==60 for m in metrics))
            # Both legacy evidence pictures (and numeric evidence) really
            # were identical despite distinct decoded resolution pictures.
            for field in ('sheet','_motion_sheet'):
                self.assertEqual(Path(results[0][field]).read_bytes(),Path(results[1][field]).read_bytes())
            evidence=[competition.evidence(r,m) for r,m in zip(results,metrics)]
            self.assertEqual(evidence[0],evidence[1])
            cover=[r['_sequence_review'] for r in results]
            self.assertEqual(cover[0]['sample_frames'],cover[1]['sample_frames'])
            self.assertEqual((cover[0]['sample_frames'][0],cover[0]['sample_frames'][-1]),(0,59))
            self.assertEqual(cover[0]['duration_s'],2.)
            self.assertEqual(len(cover[0]['sample_frames']),9)  # 2s time coverage, no unnecessary 48-tile sheet
            self.assertTrue(all(c['complete_shot_coverage'] for c in cover))
            seq=[Path(r['_sequence_sheet']).read_bytes() for r in results]
            self.assertNotEqual(seq[0],seq[1])
            # Independently locate the bright endpoint sample in the actual
            # last tiles. This proves visible pixels, not just changed labels.
            from PIL import Image
            centers=[]
            for r in results:
                with Image.open(r['_sequence_sheet']) as im: picture=np.asarray(im.convert('L'))
                w,h=r['_sequence_review']['tile_size'];cell=max(96,w)
                row,col=divmod(len(r['_sequence_review']['sample_frames'])-1,4);top=5+row*(h+22)+17;left=5+col*(cell+5)+(cell-w)//2
                _,x=np.where(picture[top:top+h,left:left+w]>190)
                centers.append(float(x.mean()))
            self.assertGreater(centers[1]-centers[0],50.)
            seen=[]
            def ask(prompt,images):
                payload=json.loads(prompt.split('Brief data: ')[1])
                seen.append(([base64.b64decode(im) for im in images],payload['sequence_coverage']))
                self.assertIn('sparse, compact stills, not continuous video',prompt)
                return dict(winner=2 if len(seen)==1 else 1,reason='mocked sampled ending control')
            reply,status=competition.review_pair(*results,(0,.10),(0,.11),dict(measurements=evidence),ask,True)
            self.assertEqual(status,'visual comparison')
            self.assertEqual(reply['winner'],2)
            self.assertEqual(seen[0][0][1::2],seq)
            self.assertEqual(seen[1][0][1::2],seq[::-1])
            colors=[Path(r['_color_review_sheet']).read_bytes() for r in results]
            self.assertNotEqual(colors[0],colors[1])
            self.assertEqual(seen[0][0][::2],colors)
            self.assertEqual(seen[1][0][::2],colors[::-1])
            self.assertEqual(seen[0][1][0]['duration_s'],2.)
            self.assertEqual(seen[1][1],seen[0][1][::-1])
            # No temporal overview (or a stale hash) cannot promote a model
            # preference using arbitrary midpoint pictures.
            ask=Mock(return_value=dict(winner=2,reason='unobserved ending'))
            stale=dict(results[1],_sequence_review=dict(cover[1],image_sha256='0'*64))
            for bad in (dict(results[1],_sequence_sheet=None),dict(results[1],_color_review_sheet=None),stale):
                self.assertEqual(competition.review_pair(results[0],bad,(0,.1),(0,.11),{},ask,True),
                                 (None,'incomplete sequence evidence'))
            self.assertEqual(competition.review_pair(results[0],results[0],(0,.1),(0,.11),{},ask,True),
                             (None,'indistinguishable sampled evidence'))
            ask.assert_not_called()

    @staticmethod
    def portrait_nine_second_master(path,counts,reverse):
        """Same raster/time/shot counts as the observed native critic pressure."""
        w,h,fps,n=480,854,30,270
        cmd=['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(fps),
             '-i','pipe:0','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-map','0:v:0','-map','1:a:0',
             '-t','9','-c:v','libx264','-preset','ultrafast','-crf','18','-pix_fmt','yuv420p','-threads','1','-c:a','aac',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE,stdout=subprocess.DEVNULL) as proc:
            for i in range(n):
                frame=np.full((h,w,3),(46,62,88),np.uint8)
                for x in np.linspace(.59,.91,6):
                    cv2.rectangle(frame,(round((x-.015)*w),round(.005*h)),(round((x+.015)*w),round(.035*h)),(255,255,255),-1)
                f=(n-1-i if reverse else i)/(n-1)
                cx=round(w*(.15+.65*f));cy=round(h*(.55+.18*i/(n-1)))
                cv2.circle(frame,(cx,cy),round(.055*w),(15,235,29),-1)
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
            self_error=proc.stderr.read()
            if proc.wait(timeout=90)!=0:raise subprocess.CalledProcessError(proc.returncode,cmd,stderr=self_error)
        starts=np.r_[0,np.cumsum(counts)[:-1]]
        timeline=[dict(t0=float(a/fps),dur=float(k/fps),tin=None,status='CONFIRMED',source='fixture') for a,k in zip(starts,counts)]
        sheet=critic.color_midpoint_sheet(path,timeline,path.with_suffix('.color.jpg'),fps)
        return dict(path=path,sheet=sheet,ai=True,fps=fps,duration=9.,timeline=timeline,pace=9/len(counts),qc={},intentional_silence=True)

    def test_native_like_pair_reduces_pixels_and_keeps_real_glyphs_and_markers(self):
        import hashlib
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            results=[self.portrait_nine_second_master(root/'A.mp4',[54]*5,False),
                     self.portrait_nine_second_master(root/'B.mp4',[90]*3,True)]
            metrics=[competition.inspect_render(r) for r in results]
            self.assertTrue(all(m['frames']==270 and m['silent'] for m in metrics))
            def area(path):
                with Image.open(path) as im:return im.width*im.height
            old_pixels=sum(area(r[k]) for r in results for k in ('sheet','_motion_sheet'))
            new_pixels=sum(area(r[k]) for r in results for k in ('_color_review_sheet','_sequence_sheet'))
            # Exact dimensions from the hosted native failing-prompt pair,
            # same 9s timeline and portrait aspect, not inferred Qwen tokens.
            self.assertEqual(old_pixels,1920*717+409*835+1152*717+409*503)
            self.assertLessEqual(new_pixels,critic.REVIEW_MAX_PAIR_PIXELS)
            self.assertLess(new_pixels,.55*old_pixels)
            self.assertEqual([r['_sequence_review']['represented_shots'] for r in results],[5,3])
            min_glyph=10**9;max_marker_error=0.;max_gray_error=0.
            for r,reverse in zip(results,(False,True)):
                c,seq=r['_color_review'],r['_sequence_review']
                self.assertEqual((c['sample_frames'][0],c['sample_frames'][-1]),(0,269))
                self.assertEqual((seq['sample_frames'][0],seq['sample_frames'][-1]),(0,269))
                self.assertEqual(len(c['sample_frames']),8)
                self.assertEqual(len(seq['sample_frames']),37)
                raw=competition.decode_review_colors(r['path'],c['sample_frames'],c['display_aspect'])
                self.assertEqual(hashlib.sha256(raw.tobytes()).hexdigest(),c['sample_decode_sha256'])
                gray=np.frombuffer(competition.decode_video(str(r['path'])),np.uint8).reshape(270,54,96)
                self.assertEqual(hashlib.sha256(np.ascontiguousarray(gray[seq['sample_frames']]).tobytes()).hexdigest(),seq['sample_decode_sha256'])
                self.assertEqual(hashlib.sha256(Path(r['path']).read_bytes()).hexdigest(),seq['master_sha256'])
                self.assertEqual(seq['master_sha256'],c['master_sha256'])
                with Image.open(r['_color_review_sheet']) as im: picture=np.asarray(im.convert('RGB'))
                w,h=c['tile_size'];cell=max(w,96)
                for i,k in enumerate(c['sample_frames']):
                    row,col=divmod(i,4);top=5+row*(h+22)+17;left=5+col*(cell+5)+(cell-w)//2
                    tile=picture[top:top+h,left:left+w]
                    white=np.all(tile[:round(.05*h),round(.55*w):round(.96*w)]>215,axis=2)
                    min_glyph=min(min_glyph,int(white.sum()))
                    marker=(tile[...,1]>155)&(tile[...,1]>tile[...,0].astype(int)+50)&(tile[...,1]>tile[...,2].astype(int)+50)
                    y,x=np.where(marker)
                    self.assertGreater(len(x),15)
                    f=(269-k if reverse else k)/269
                    expected=(.15+.65*f,.55+.18*k/269)
                    max_marker_error=max(max_marker_error,abs((x.mean()+.5)/w-expected[0]),abs((y.mean()+.5)/h-expected[1]))
                with Image.open(r['_sequence_sheet']) as im: picture=np.asarray(im.convert('L'))
                w,h=seq['tile_size'];cell=max(w,96)
                for i,k in enumerate(seq['sample_frames']):
                    row,col=divmod(i,4);top=5+row*(h+22)+17;left=5+col*(cell+5)+(cell-w)//2
                    tile=picture[top:top+h,left:left+w]
                    marker=tile>110;marker[:round(.45*h)]=False
                    y,x=np.where(marker)
                    self.assertGreater(len(x),5)
                    f=(269-k if reverse else k)/269
                    expected=(.15+.65*f,.55+.18*k/269)
                    max_gray_error=max(max_gray_error,abs((x.mean()+.5)/w-expected[0]),abs((y.mean()+.5)/h-expected[1]))
            self.assertGreaterEqual(min_glyph,30)
            self.assertLess(max_marker_error,.025)
            self.assertLess(max_gray_error,.035)
            measured=[competition.evidence(r,m) for r,m in zip(results,metrics)]
            seen=[]
            def ask(prompt,images):
                seen.append((prompt,images))
                self.assertIn('microtext',prompt)
                self.assertIn('Abstain if samples or resolution',prompt)
                data=json.loads(prompt.split('Brief data: ')[1])
                # Compact tables preserve all measured values, including
                # null and missing fields, rather than silently dropping rows.
                for original,repacked in zip(measured,data['measurements']):
                    table=repacked['decoded_motion_windows']
                    reconstructed=[{key:value for j,(key,value) in enumerate(zip(table['fields'],row))
                                      if j not in (table.get('absent_field_indices') or [[]]*len(table['rows']))[i]}
                                   for i,row in enumerate(table['rows'])]
                    self.assertEqual(reconstructed,original['decoded_motion_windows'])
                self.assertLessEqual(len(prompt.encode('utf-8')),competition.MAX_COMPARISON_PROMPT_BYTES)
                sent=sum(Image.open(__import__('io').BytesIO(base64.b64decode(im))).width*
                         Image.open(__import__('io').BytesIO(base64.b64decode(im))).height for im in images)
                self.assertEqual(sent,new_pixels)
                return dict(winner=None,reason='mock evidence transport only')
            self.assertEqual(competition.review_pair(*results,(0,.1),(0,.11),dict(measurements=measured),ask,True),(None,'model abstained'))
            self.assertEqual(len(seen),1)
            oversized=Mock(return_value=dict(winner=2,reason='must not run'))
            self.assertEqual(competition.review_pair(*results,(0,.1),(0,.11),dict(instructions='x'*12000,measurements=measured),oversized,True),
                             (None,'visual review budget exceeded'))
            oversized.assert_not_called()
            print('Native-like pair area',old_pixels,'->',new_pixels,'glyph minimum',min_glyph,
                  'color marker max error',round(max_marker_error,5),'gray marker max error',round(max_gray_error,5),
                  'compact input prompt bytes',len(seen[0][0].encode('utf-8')))

    def test_writer_allocated_single_frame_shots_and_bounded_coverage(self):
        # Fifty-plus actual frames, including one-frame inserts. Compare
        # precisely the writer's allocation, not nominal rounded t0 values.
        from PIL import Image
        frames=np.stack([np.full((54,96),i%255,np.uint8) for i in range(60)])
        timeline=[dict(t0=i/30,dur=1/30) for i in range(47)]+[dict(t0=47/30,dur=13/30)]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            sheet,c=critic.sequence_review(frames,30,timeline,root/'portrait.jpg',display_aspect=9/16)
            self.assertEqual(len(c['sample_frames']),48)
            self.assertEqual(c['sample_frames'][:47],list(range(47)))
            self.assertEqual(c['sample_frames'][-1],59)
            self.assertEqual(c['sample_shots'],list(range(48)))
            self.assertTrue(c['complete_shot_coverage'])
            with Image.open(sheet) as im:
                self.assertEqual(im.size,(409,1421))  # 12 rows, portrait tiles, bounded legacy grid area
            # A >48-shot montage can't be falsely described as completely
            # observed in a 48-tile budget. Technical QC remains independent.
            dense=[dict(t0=i/30,dur=1/30) for i in range(60)]
            path,partial=critic.sequence_review(frames,30,dense,root/'dense.jpg',display_aspect=9/16)
            self.assertEqual(partial['represented_shots'],48)
            self.assertFalse(partial['complete_shot_coverage'])
            incomplete=dict(ai=True,sheet=sheet,_sequence_sheet=path,_sequence_review=partial)
            ask=Mock(return_value=dict(winner=2,reason='imagined dense motion'))
            self.assertEqual(competition.review_pair(incomplete,incomplete,(0,.1),(0,.11),{},ask,True),
                             (None,'incomplete sequence evidence'))
            ask.assert_not_called()
            with self.assertRaisesRegex(ValueError,'match decoded sequence'):
                critic.sequence_review(frames,30,[dict(t0=0.,dur=1.)],root/'wrong.jpg')


if __name__=="__main__":
    if "--probe" in sys.argv:
        print(json.dumps(run(),indent=2))
    else:
        unittest.main()
