import copy
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np
from studio import identity_evidence as identity


class SelectedIdentityEvidenceTests(unittest.TestCase):
    def test_permissive_cluster_and_stale_or_own_reference_not_confirmed(self):
        import editor_ai as e
        vector=np.array([1.,0.],np.float32)
        an=dict(dur=2.,n=8,person_mode=True,needs_id=False,own_footage=False,embs=[(i,vector) for i in range(6)])
        # Synthetic clustering evidence, not actual recognition of a person.
        self.assertTrue(e.find_main_person([an]))
        self.assertIsNotNone(an['main'])
        self.assertNotIn('id_ref',an)
        self.assertEqual(e.shot_is_them(an,0.,1.),(True,1.))
        # Demonstrates legacy sheet's precise false label for fallback.
        self.assertEqual(f"CONFIRMED {e.shot_is_them(an,0.,1.)[1]:.0%}",'CONFIRMED 100%')
        shots=[dict(src=0,s=0.,span=1.,dur=1.)];before=copy.deepcopy(shots)
        for analysis,ref in ((an,None),(dict(an,id_ref=True),{'entity_bound':False}),
                      (dict(an,own_footage=True,id_ref=True,main=np.zeros(8)),{'entity_bound':True})):
            report,rows=identity.selected_checks(shots,[analysis],'Example Subject',ref,e.shot_is_them)
            self.assertEqual(report['status'],'unverified');self.assertEqual(report['reference_match_shots'],0)
            self.assertEqual(identity.sheet_label(rows[0]),'SUBJECT UNVERIFIED')
        self.assertEqual(shots,before)
        report,rows=identity.selected_checks(shots,[an],None,None,e.shot_is_them)
        self.assertIsNone(report);self.assertEqual(identity.sheet_label(rows[0]),'')

    def test_partial_selected_source_windows_and_context_with_mock_bound_gallery(self):
        import editor_ai as e
        target=np.array([1.,0.],np.float32);other=np.array([0.,1.],np.float32)
        def source(v):return dict(dur=2.,n=8,person_mode=True,needs_id=True,own_footage=False,
                                 embs=[(i,v.copy()) for i in (0,1,2,3)])
        a,b=source(target),source(other);ctx=source(other);ctx['broll']=True
        # Explicit test-only numerically bound reference; no face picture or
        # claim about a real person. Use real existing comparison/window gate.
        ref={'entity_bound':True,'emb':target}
        self.assertTrue(e.find_main_person([a,b],ref))
        shots=[dict(src=0,s=0.,span=1.,dur=1.,t0=0.),dict(src=1,s=0.,span=1.,dur=1.,t0=1.),dict(src=2,s=0.,span=.5,dur=.5,t0=2.)]
        report,rows=identity.selected_checks(shots,[a,b,ctx],'Example Subject',ref,e.shot_is_them)
        self.assertEqual(report['status'],'partial');self.assertEqual((report['subject_shots'],report['reference_match_shots'],report['unverified_shots'],report['context_shots']),(2,1,1,1))
        self.assertEqual(report['reference_matched_window_output_seconds'],1.)
        self.assertEqual([identity.sheet_label(x) for x in rows],['REF MATCH BINS 100%','SUBJECT UNVERIFIED','CONTEXT / NOT MATCHED'])
        self.assertIn('1/2',identity.delivery_notice({'selected':report})[0]);self.assertIn('Draft title and hashtags',identity.delivery_notice({'selected':report})[0])
        self.assertIn('not reliable proof',identity.sheet_caption({'confirmed':99}))
        self.assertIn('not recorded',identity.delivery_notice({'confirmed':99})[0])

    def test_actual_silent_render_contact_sheet_and_output_unchanged(self):
        import editor_ai as e
        from studio import competition
        from unittest.mock import patch,Mock
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'opaque.mp4'
            proc=e.sh([e.FFMPEG,'-v','error','-f','lavfi','-i','testsrc2=s=640x360:r=30:d=6',
                       '-an','-c:v','libx264','-threads','1','-y',str(source)],timeout=30)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertFalse(e.media_info(source)['has_audio'])
            target=np.array([1.,0.],np.float32);ref={'entity_bound':True,'emb':target}
            real_analyze=e.analyze;real_style=e.make_style
            def analyze(path,info,progress):
                an=real_analyze(path,info,progress)
                an['embs']=[(i,target.copy()) for i in range(an['n'])];an['fobs']=[]
                # Simulate the legacy anonymous cluster as well as a truly
                # bound mock gallery using exactly the same synthetic track.
                e.find_main_person([an]);return an
            def style(*args,**kw):
                st=real_style(*args,**kw);st.update(looks=False,grade=False,sharpen=0.,contrast=1.,sat=1.,grain=0.,vignette=False,glow=0.,end_card=False,loop=True);return st
            def planner(ans,style,length,music,rng,dialogue):
                self.assertIsNone(music)
                return ([e.shot(0,.35,1.5,t0=0.,look='none',no_track=True),e.shot(0,3.2,1.5,t0=1.5,look='none',no_track=True)],[])
            results=[]
            with patch.multiple(e,W=160,H=96,FPS=30,_ENC='libx264',AI_MODE='off',set_format=Mock(),CACHE=root,DATA=root,OUT_DIR=root,
                    face_detector=Mock(return_value=None),person_segmenter=Mock(return_value=None),person_size=Mock(return_value=None),
                    vision_describe=Mock(return_value=None),aesthetic_scores=Mock(return_value=None),transcribe=Mock(return_value=([],[],None)),
                    analyze=Mock(side_effect=analyze),wikidata_is_human=Mock(return_value=True),fetch_facts=Mock(return_value=[]),library_add=Mock(return_value=0),
                    automatic_music=Mock(side_effect=AssertionError('unexpected soundtrack')),choose_edit_style=Mock(return_value='fixture'),make_style=Mock(side_effect=style),
                    plan_montage=Mock(side_effect=planner),review_edit=Mock(return_value={}),enforce_identity=Mock(),WATERMARK=''), \
                    patch.dict(e.AI,{'ok':False}),patch.dict(e.AUDIO_EXTRAS),patch.dict(os.environ,EDITOR_SCENES='off',EDITOR_RIFE='off',EDITOR_REPAIR='0'), \
                    patch.object(e.director,'repair_targets',return_value=[]):
                for i,reference in enumerate((None,ref)):
                    with patch.object(e,'reference_identity',return_value=reference),patch.object(cv2,'putText',wraps=cv2.putText) as texts:
                        result=e.render_candidate([str(source)],dict(name='Example Subject',topic='Example Subject',ai=False,original=True,automusic=False,
                            inspire=False,mode='montage',length=3.,pace='normal',sfx=False,captions=False,preview=False),None,root/f'work{i}',seed=17,out_path=root/f'out{i}.mp4')
                    labels=[c.args[1] for c in texts.call_args_list if len(c.args)>1 and isinstance(c.args[1],str)]
                    self.assertTrue(Path(result['sheet']).is_file());self.assertNotIn('CONFIRMED', ' '.join(labels))
                    expected='REF MATCH BINS 100%' if reference else 'SUBJECT UNVERIFIED'
                    self.assertEqual(sum(expected in x for x in labels),2,labels)
                    report=result['identity']['selected'];self.assertEqual(report['reference_match_shots'],2 if reference else 0)
                    self.assertEqual([x['selected_identity_check']['status'] for x in result['timeline']],['reference_match' if reference else 'unverified']*2)
                    metrics=competition.inspect_render(result);self.assertTrue(metrics['silent']);self.assertEqual(metrics['frames'],90)
                    raw=e.sh([e.FFMPEG,'-v','error','-i',result['path'],'-an','-f','rawvideo','-pix_fmt','bgr24','-'],timeout=30)
                    self.assertEqual(raw.returncode,0);results.append((result,metrics,hashlib.sha256(raw.stdout).hexdigest()))
            self.assertEqual(results[0][2],results[1][2], 'reporting changed actual decoded pictures')
            self.assertEqual(results[0][1]['audio_hash'],results[1][1]['audio_hash'])
            self.assertEqual(results[0][0]['title'],results[1][0]['title'])
            self.assertEqual(results[0][0]['hashtags'],results[1][0]['hashtags'])
            self.assertTrue(results[0][0]['title']);self.assertIn('Draft title and hashtags',identity.delivery_notice(results[0][0]['identity'])[0])
            from studio import checkpoints
            self.assertEqual(checkpoints.result_summary(results[0][0])['identity']['selected'],results[0][0]['identity']['selected'])
            print('SELECTED IDENTITY ACTUAL SILENT CONTROL',dict(decoded_picture_sha256=results[0][2],audio_sha256=results[0][1]['audio_hash'],frames=90,fallback_matches=0,bound_mock_matches=2,title_and_hashtags_unchanged=True),flush=True)


if __name__=='__main__':unittest.main()
