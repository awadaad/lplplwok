"""Actual color-only information lost by time-spanning compact reviews."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np
from PIL import Image

from studio import competition, critic


def red_mask(rgb):
    a=rgb.astype(np.int16)
    return (a[...,0]>a[...,1]+40)&(a[...,0]>a[...,2]+40)


class ActualShortColorShotTests(unittest.TestCase):
    w,h,fps=320,180,30
    counts=[35,15,50,80,60]  # 0.5-second writer shot at frames 35–49

    @classmethod
    def authored_master(cls,e,path,with_color):
        w,h,fps=cls.w,cls.h,cls.fps
        ends=np.cumsum(cls.counts)
        yy,xx=np.indices((h,w))
        # Tag the input AND output color matrix so an unintended rematrix
        # cannot change luminance when only the chroma planes differ.
        meta=['-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv']
        cmd=[e.FFMPEG,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','yuv420p','-s',f'{w}x{h}',
             '-r',str(fps),*meta,'-i','pipe:0','-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
             '-map','0:v:0','-map','1:a:0','-t','8','-c:v','libx264','-preset','ultrafast','-g','1',
             '-qp','0','-pix_fmt','yuv420p',*meta,'-threads','1','-c:a','aac',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE) as proc:
            for i in range(sum(cls.counts)):
                shot=int(np.searchsorted(ends,i,side='right'))
                y=(45+7*shot+(((xx+3*i)//18+(yy//22)+shot)%2)*28+(yy//12)).astype(np.uint8)
                cx=35+((i*3+shot*17)%230);cy=70+int(18*np.sin(i/15.))
                cv2.circle(y,(cx,cy),25,205,-1)
                cv2.circle(y,(cx,cy),20,145,-1)
                cv2.rectangle(y,(cx-6,cy-14),(cx+6,cy+14),72,-1)
                u=np.full((h//2,w//2),128,np.uint8);v=u.copy()
                if with_color and shot==1:
                    cv2.circle(u,(cx//2,cy//2),10,80,-1)
                    cv2.circle(v,(cx//2,cy//2),10,195,-1)
                proc.stdin.write(y.tobytes()+u.tobytes()+v.tobytes())
            proc.stdin.close();err=proc.stderr.read()
            if proc.wait(timeout=90)!=0:
                raise subprocess.CalledProcessError(proc.returncode,cmd,stderr=err)

    @classmethod
    def candidate(cls,e,path):
        starts=np.r_[0,np.cumsum(cls.counts)[:-1]]
        plan=[e.shot(0,float(a/cls.fps),float(k/cls.fps),t0=float(a/cls.fps),no_track=True,zi=0)
              for a,k in zip(starts,cls.counts)]
        qc=e.qc_render(path,plan,[],8.,srcs=[str(path)],black_policy=(0.,0.,0.))
        timeline=[{k:p.get(k) for k in ('t0','dur','src','s','span','tin','tout','tr_in','speed','zoom')} for p in plan]
        return dict(path=str(path),ai=True,fps=cls.fps,duration=8.,timeline=timeline,
                    pace=8/len(cls.counts),qc=qc,intentional_silence=True)

    @staticmethod
    def material_hash(material):
        return hashlib.sha256(material[0]+material[1]+json.dumps(
            material[2],sort_keys=True,separators=(',',':')).encode()).hexdigest()

    def test_equal_actual_luminance_missing_entire_color_shot_now_visible(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(e,W=self.w,H=self.h,FPS=self.fps):
            root=Path(d)
            results=[];metrics=[];legacy=[];original_red=[]
            for color,name in ((False,'neutral-tag'),(True,'color-tag')):
                path=root/f'{name}.mp4'
                self.authored_master(e,path,color)
                r=self.candidate(e,path);results.append(r)
                metrics.append(competition.inspect_render(r))
                seq=r['_sequence_review']
                old=critic.color_sample_plan(seq['sample_frames'])
                self.assertEqual(old,[0,31,58,90,122,151,182,239])
                self.assertIn(42,seq['sample_frames'])
                self.assertNotIn(1,[seq['sample_shots'][seq['sample_frames'].index(k)] for k in old])
                # Reproduce the old *actual* eight-frame decoded color sheet,
                # not an edited JPEG or synthetic model response.
                rgb=competition.decode_review_colors(path,old,seq['display_aspect'])
                with mock.patch.object(critic,'color_review_sample_plan',return_value=old):
                    oldpath,oldrecord=critic.compact_color_review(rgb,seq,root/(name+'-old.jpg'))
                oldrecord['master_sha256']=seq['master_sha256']
                legacy.append(dict(r,_color_review_sheet=oldpath,_color_review=oldrecord))
                actual=competition.decode_review_colors(path,[42],seq['display_aspect'])[0]
                original_red.append(red_mask(actual))
            self.assertEqual(competition.decode_video(results[0]['path']),competition.decode_video(results[1]['path']))
            self.assertEqual(competition.rank(metrics[0]),competition.rank(metrics[1]))
            self.assertEqual(metrics[0]['watch']['mean_cost'],metrics[1]['watch']['mean_cost'])
            self.assertEqual(metrics[0]['audio_hash'],metrics[1]['audio_hash'])
            self.assertTrue(all(m['frames']==240 and m['silent'] and not any(m['faults_s'].values()) for m in metrics))
            self.assertEqual(int(original_red[0].sum()),0)
            self.assertGreater(int(original_red[1].sum()),450)
            self.assertEqual(Path(legacy[0]['_color_review_sheet']).read_bytes(),Path(legacy[1]['_color_review_sheet']).read_bytes())
            gray=[Path(r['_sequence_sheet']).read_bytes() for r in results]
            self.assertEqual(gray[0],gray[1])
            # The exact old sample plan produced identical complete model
            # input material and could not distinguish the original pictures.
            with mock.patch.object(critic,'color_review_sample_plan',return_value=old):
                old_material=[competition.comparison_material(r) for r in legacy]
                self.assertIsNotNone(old_material[0]);self.assertEqual(*old_material)
                # Reproduce the original complete material schema from actual
                # legacy pixels, without the newly derived coverage fields.
                new_fields={'color_grid_columns','color_added_shot_samples','color_unrepresented_shots'}
                old_payloads=[(x[0],x[1],{k:v for k,v in x[2].items() if k not in new_fields})
                              for x in old_material]
                old_hashes=[self.material_hash(x) for x in old_payloads]
                self.assertEqual(old_hashes[0],old_hashes[1])
                unused=mock.Mock()
                self.assertEqual(competition.review_pair(*legacy,(0,.1),(0,.1),{},unused,True),
                                 (None,'indistinguishable sampled evidence'))
                unused.assert_not_called()
            # New independent validator recomputes the plan, rejecting a
            # valid-looking but incomplete old sheet for this actual shot clock.
            self.assertTrue(all(competition.comparison_material(r) is None for r in legacy))
            material=[competition.comparison_material(r) for r in results]
            self.assertTrue(all(x is not None for x in material))
            self.assertNotEqual(material[0][0],material[1][0])
            self.assertEqual(material[0][1:],material[1][1:])
            self.assertNotEqual(self.material_hash(material[0]),self.material_hash(material[1]))
            new_red=[]
            for r,mat,mask in zip(results,material,original_red):
                record=r['_color_review'];frames=record['sample_frames']
                self.assertEqual(frames,sorted(old+[42]))
                self.assertEqual(set(record['sample_shots']),set(range(5)))
                self.assertEqual(mat[2]['color_added_shot_samples'],[42])
                self.assertEqual(mat[2]['color_unrepresented_shots'],[])
                self.assertEqual(mat[2]['color_grid_columns'],3)
                # Independent exact color frame readback proves every baseline
                # sample remains from the original decoded frame and new tile
                # exhibits the same spatial color mark, not a diagnostic label.
                raw=competition.decode_review_colors(r['path'],frames,record['display_aspect'])
                self.assertEqual(hashlib.sha256(raw.tobytes()).hexdigest(),record['sample_decode_sha256'])
                oldraw=competition.decode_review_colors(r['path'],old,record['display_aspect'])
                self.assertTrue(np.array_equal(raw[[frames.index(k) for k in old]],oldraw))
                with Image.open(r['_color_review_sheet']) as image:pic=np.asarray(image.convert('RGB'))
                i=frames.index(42);w,h=record['tile_size'];row,col=divmod(i,3)
                top=5+row*(h+22)+17;left=5+col*(max(w,96)+5)+(max(w,96)-w)//2
                seen=red_mask(pic[top:top+h,left:left+w]);new_red.append(int(seen.sum()))
                if mask.any():
                    self.assertLess(abs(int(mask.sum())-int(seen.sum())),.1*int(mask.sum()))
                    self.assertLess(float(np.max(np.abs(np.argwhere(mask).mean(0)-np.argwhere(seen).mean(0)))),1.5)
            self.assertEqual(new_red[0],0);self.assertGreater(new_red[1],450)
            old_pixels=sum(x[2]['image_pixels'] for x in old_material)
            new_pixels=sum(x[2]['image_pixels'] for x in material)
            self.assertEqual(old_pixels,983892)
            self.assertEqual(new_pixels,1034442)
            self.assertLess(new_pixels,critic.REVIEW_MAX_PAIR_PIXELS)
            self.assertLess(new_pixels/old_pixels,1.06)
            # Exact transport for both comparison orders, no real model or
            # aesthetic judgment. The protocol-only mock verifies binding.
            seen=[]
            def ask(prompt,images):
                payload=json.loads(prompt.split('Brief data: ')[1])
                decoded=[base64.b64decode(v) for v in images]
                self.assertIn('color_unrepresented_shots are grayscale-only',prompt)
                seen.append((decoded,payload['sequence_coverage']))
                return dict(winner=1 if len(seen)==1 else 2,reason='protocol-only color evidence fixture')
            reply,status=competition.review_pair(*results,(0,.1),(0,.1),{},ask,True)
            self.assertEqual(status,'visual comparison')
            self.assertEqual(reply['winner'],1)
            self.assertEqual(seen[0][0],[material[0][0],material[0][1],material[1][0],material[1][1]])
            self.assertEqual(seen[1][0],[material[1][0],material[1][1],material[0][0],material[0][1]])
            self.assertEqual(seen[0][1],seen[1][1][::-1])
            nil=mock.Mock(return_value=dict(winner=None,reason='no justified preference'))
            self.assertEqual(competition.review_pair(*results,(0,.1),(0,.1),{},nil,True),(None,'model abstained'))
            print('COLOR SHOT real pair',old_pixels,'->',new_pixels,'actual frame42', [int(x.sum()) for x in original_red],
                  'JPEG frame42',new_red,'old payload hashes',old_hashes,'new payload hashes',[self.material_hash(x) for x in material])


class ColorCoverageBudgetTests(unittest.TestCase):
    @staticmethod
    def coverage(counts,aspect):
        frames,owners=critic.sequence_sample_plan(counts,30)
        return dict(sample_frames=frames,sample_shots=owners,shot_frame_counts=counts,display_aspect=aspect)

    def test_no_reduced_baseline_or_arbitrary_views_even_at_maximum_inventory(self):
        for aspect in (.5,9/16,1,16/9,2.):
            for counts in ([54]*5,[90]*3,[35,15,50,80,60],[1]*47+[13],[35,4,50,5,50,20,60]):
                with self.subTest(aspect=aspect,counts=counts):
                    c=self.coverage(counts,aspect)
                    baseline=critic.color_sample_plan(c['sample_frames'])
                    actual=critic.color_review_sample_plan(c)
                    self.assertTrue(set(baseline)<=set(actual))
                    extras=sorted(set(actual)-set(baseline))
                    self.assertLessEqual(len(extras),critic.REVIEW_EXTRA_COLOR_SHOTS)
                    lookup=dict(zip(c['sample_frames'],c['sample_shots']))
                    missing=set(range(len(counts)))-{lookup[f] for f in baseline}
                    extra_owners=[lookup[f] for f in extras]
                    self.assertTrue(set(extra_owners)<=missing)
                    self.assertEqual(len(set(extra_owners)),len(extra_owners))
                    if not missing:self.assertEqual(actual,baseline)
                    # Verify actual bounded raster area, not tile-count estimate.
                    seq=critic.compact_review_image_size(critic.compact_review_tile(aspect),len(c['sample_frames']))
                    colors=critic.compact_review_image_size(critic.compact_review_tile(aspect,color=True),len(actual),color=True)
                    self.assertLessEqual(seq[0]*seq[1]+colors[0]*colors[1],critic.REVIEW_MAX_CANDIDATE_PIXELS)
                    # Omissions prioritize genuine short writer windows if the
                    # additional area/cap cannot cover every omitted shot.
                    priority=sorted(missing,key=lambda k:(counts[k],k))
                    self.assertEqual(set(extra_owners),set(priority[:len(extras)]))
        # The previous actual native-like 5/3 shot 9-second comparison
        # already represented every color shot: unchanged 8 samples/geometry.
        for counts in ([54]*5,[90]*3):
            c=self.coverage(counts,9/16)
            self.assertEqual(critic.color_review_sample_plan(c),critic.color_sample_plan(c['sample_frames']))
        c=self.coverage([35,15,50,80,60],16/9)
        bad=dict(c,sample_shots=[0]*len(c['sample_shots']))
        with self.assertRaises(ValueError):critic.color_review_sample_plan(bad)
