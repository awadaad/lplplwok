"""Actual cut cache/clock controls and pinned optional detector replay."""
from fractions import Fraction
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from studio import cut_evidence
from evaluation import scenedetect_audit as audit


class CacheAndNativeClockControls(unittest.TestCase):
    def test_exact_cache_config_incomplete_and_mutated_source_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'local.bin';source.write_bytes(b'aaaaaaaa')
            cache=root/'cuts'
            key=lambda:{'algorithm':'one','decoder':'first'}
            calls=[]
            def actual(path,dur):
                calls.append((path,dur));return [1.],True
            first=cut_evidence.report_cached(source,10.,cache,key,actual)
            self.assertEqual(first,[1.])
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,key,actual),[1.])
            self.assertEqual(len(calls),1)
            changed=lambda:{'algorithm':'two','decoder':'first'}
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,changed,lambda *a:([2.],True)),[2.])
            for i in range(2):
                self.assertEqual(cut_evidence.report_cached(source,10.,cache,lambda:{'algorithm':'partial'},
                                    lambda *a:(calls.append('partial') or [3.],False)),[3.])
            self.assertEqual(calls.count('partial'),2)
            # Same path/size/mtime replacement. Digest, not stat/time alone.
            before=source.stat()
            source.write_bytes(b'bbbbbbbb');os.utime(source,ns=(before.st_atime_ns,before.st_mtime_ns))
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,key,lambda *a:([4.],True)),[4.])
            def mutate(path,dur):
                path.write_bytes(b'cccccccc');os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns));return [5.],True
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,lambda:{'algorithm':'mutating'},mutate),[])
            cfg=mock.Mock(side_effect=[{'v':1},{'v':2}])
            self.assertEqual(cut_evidence.report_cached(source,10.,cache,cfg,lambda *a:([5.],True)),[])

    def test_native_clock_contiguous_count_zero_origin_and_tail_in_range_only(self):
        class F:
            def __init__(self,n):self.n=n
            def get_frames(self):return self.n
        def proc(start=0,ticks=(0,2,4,8),fmt='0.000000'):
            return SimpleNamespace(returncode=0,stdout=json.dumps({'streams':[{'time_base':'1/10','start_pts':start}],
                'format':{'start_time':fmt},'frames':[{'best_effort_timestamp':t} for t in ticks]}).encode())
        clock=cut_evidence.native_frame_clock('fixture',.6,'ffprobe',lambda *a,**k:proc())
        self.assertEqual(clock,(Fraction(1,10),[0,2,4,8]))
        # Last decoded tick .8 exceeds declared duration .6; earlier exact
        # cut .2 remains, later .8 cannot extend the usable timeline.
        self.assertEqual(cut_evidence.map_scene_boundaries([(F(0),F(1)),(F(1),F(3)),(F(3),F(4))],clock,.6),[.2])
        for bad in ([(F(0),F(1)),(F(1),F(3))],[(F(0),F(1)),(F(2),F(4))],[(F(1),F(4))],[(F(0),F(5))]):
            self.assertIsNone(cut_evidence.map_scene_boundaries(bad,clock,.6))
        self.assertIsNone(cut_evidence.map_scene_boundaries([(F(0),F(4))],None,.6))
        for bad in (proc(start=5,ticks=(5,7,9),fmt='.5'),proc(ticks=(0,2,2,4)),proc(ticks=(0,2,None,4)),proc(fmt='N/A')):
            self.assertIsNone(cut_evidence.native_frame_clock('fixture',.6,'ffprobe',lambda *a,**k:bad))

    def test_actual_same_size_same_ns_cache_replacement_fresh(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td, mock.patch.object(e,'CACHE',Path(td)/'cache'):
            r=audit.cache_control(Path(td),e,audit.load_labels()['cache_control'])
        self.assertFalse(r['stale_reproduced'])
        self.assertEqual(r['first_cached'],[3.])
        self.assertEqual(r['replacement_cached'],[])
        self.assertEqual(r['replacement_fresh'],[])
        self.assertNotEqual(r['first_sha256'],r['second_sha256'])

    def test_short_gate_and_explicit_disable_remain_unchanged(self):
        import editor_ai as e
        with mock.patch.object(e,'ensure_pkg',side_effect=AssertionError('short gate must avoid optional detector')):
            self.assertEqual(e.scene_cuts('fixture',8.),[])
        with mock.patch.dict(os.environ,EDITOR_SCENES='off'),mock.patch.object(e,'ensure_pkg',side_effect=AssertionError('disabled')):
            self.assertEqual(e.scene_cuts('fixture',30.),[])


@unittest.skipUnless(importlib.util.find_spec('scenedetect'),'Optional pinned PySceneDetect audit runtime not installed')
class ActualPinnedDetectorControls(unittest.TestCase):
    def test_actual_fixed_cfr_vfr_replay_and_baseline_preserved(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);actual=audit.run(e,root)
        baseline=json.loads((audit.ROOT/'evaluation'/'scenedetect_audit_baseline.json').read_bytes())['results']
        corrected=json.loads((audit.ROOT/'evaluation'/'scenedetect_audit_corrected.json').read_bytes())['results']
        self.assertEqual(actual['aggregate'],corrected['aggregate'])
        self.assertEqual(actual['aggregate']['production_union']['matched'],16)
        self.assertEqual(baseline['aggregate']['production_union']['matched'],15)
        self.assertEqual(actual['aggregate']['production_union']['unmatched'],9)
        self.assertEqual(baseline['aggregate']['production_union']['unmatched'],15)
        self.assertTrue(all(x['events']['dense']==y['events']['dense'] for x,y in zip(actual['fixtures'],baseline['fixtures'])))
        self.assertTrue(all(x['events']==y['events'] for x,y in zip(actual['fixtures'],corrected['fixtures'])))
        vfr=next(f for f in actual['fixtures'] if f['id']=='long_vfr')
        self.assertEqual(vfr['events']['adaptive_production'],[1.8,6.,8.4,11.6,13.6,17.6])
        self.assertEqual(vfr['metrics']['production_union']['matched'],6)
        self.assertEqual(vfr['scope_probe']['unsafe_false_admits'],0)
        self.assertFalse(actual['stale_cache_control']['stale_reproduced'])
        self.assertTrue(baseline['stale_cache_control']['stale_reproduced'])


class SourceStreamBindingPureControls(unittest.TestCase):
    """No subprocess, media, model, music or network. Exact mapped call contracts."""

    @staticmethod
    def track(index,w=96,h=160,rate='24/1',dur='2.000000',start='0.000000',attached=0,default=0,**more):
        return dict(codec_type='video',index=index,width=w,height=h,avg_frame_rate=rate,r_frame_rate=rate,
                    duration=dur,start_time=start,disposition={'attached_pic':attached,'default':default},**more)

    @staticmethod
    def packet(*streams,duration='5.000000',start='0.000000'):
        return SimpleNamespace(returncode=0,stdout=json.dumps(dict(streams=streams,
            format=dict(duration=duration,start_time=start))).encode(),stderr=b'')

    def test_primary_global_index_not_first_video_or_default_alternate(self):
        import editor_ai as e
        a=self.track(5,sample_aspect_ratio='4:3',side_data_list=[dict(rotation=90)])
        b=self.track(9,w=320,h=180,rate='30/1',dur='5.000000',default=1)
        art=self.track(2,w=200,h=200,attached=1)
        streams=[dict(index=0,codec_type='audio'),art,a,b]
        v,n,temporal=e._canonical_video_stream(streams)
        self.assertIs(v,a);self.assertEqual((n,temporal),(3,2))
        with tempfile.TemporaryDirectory() as td,mock.patch.dict(e._VIDEO_STREAM_BINDINGS,clear=True):
            path=Path(td)/'inert';path.write_bytes(b'not a video; probe mocked')
            with mock.patch.object(e,'sh',return_value=self.packet(*streams)) as probe:
                info=e.media_info(path)
                self.assertEqual((info['video_stream_index'],info['video_stream_count'],info['temporal_video_stream_count']),(5,3,2))
                self.assertEqual((info['native_w'],info['native_h'],info['w'],info['h'],info['fps'],info['duration']),(160,96,160,128,24.,2.))
                self.assertEqual(e._video_map(path,info),['-map','0:5'])
                self.assertEqual(probe.call_count,1)
                wrong=dict(info,video_stream_index=9)
                with self.assertRaises(e.SourceChanged):e._video_map(path,wrong)
                info['w']=777  # caller cannot mutate the verified observation
                self.assertEqual(e._source_video_info(path)['w'],160)
                self.assertEqual(probe.call_count,1)
            # Same local name, changed content -> new binding, no stale map.
            path.write_bytes(b'replacement unique bytes')
            with mock.patch.object(e,'sh',return_value=self.packet(self.track(9))):
                self.assertEqual(e._video_map(path),['-map','0:9'])
                with self.assertRaises(e.SourceChanged):e._video_map(path,info)

    def test_ambiguous_clock_and_invalid_index_never_get_a_map(self):
        import editor_ai as e
        other=self.track(1,dur='5.000000')
        bad=[(dict(self.track(0),duration='N/A'),other),
             (self.track(0,start='.500000'),other),
             (self.track(0,dur='9.0'),other),
             (self.track(0,rate='0/0'),other),
             (self.track(0),self.track(0)),
             (self.track(0,attached=1),),
             (self.track(True),other),
             (dict(self.track(0),disposition={'attached_pic':'unknown'}),other)]
        with tempfile.TemporaryDirectory() as td,mock.patch.dict(e._VIDEO_STREAM_BINDINGS,clear=True):
            path=Path(td)/'inert';path.write_bytes(b'metadata only')
            for streams in bad:
                with self.subTest(streams=streams),mock.patch.object(e,'sh',return_value=self.packet(*streams)):
                    info=e.media_info(path)
                    self.assertFalse(info['has_video']);self.assertIsNone(info['video_stream_index'])
                    with self.assertRaises(ValueError):e._video_map(path)
            with mock.patch.object(e,'sh',return_value=self.packet(self.track(3,dur='2.0'),duration='5.0')):
                single=e.media_info(path)
                self.assertEqual((single['duration'],single['video_stream_index']),(5.,3))  # exact legacy single duration
                self.assertEqual(e._video_map(path),['-map','0:3'])

    def test_actual_ffmpeg_command_and_reader_transport_mock_all_select_same_index(self):
        import editor_ai as e
        import io
        with tempfile.TemporaryDirectory() as td,mock.patch.dict(e._VIDEO_STREAM_BINDINGS,clear=True):
            path=Path(td)/'inert';path.write_bytes(b'mock source')
            with mock.patch.object(e,'sh',return_value=self.packet(self.track(4),self.track(8,default=1))):
                info=e.media_info(path)
            payload=bytes(range(24))
            commands=[]
            def popen(cmd,**kwargs):
                commands.append(cmd);return SimpleNamespace(stdout=io.BytesIO(payload),kill=lambda:None,wait=lambda **k:0)
            with mock.patch.object(e.subprocess,'Popen',side_effect=popen):
                gen=e.ffmpeg_frames(path,4,2,fps=24,expected=info)
                try:self.assertEqual(next(gen).tobytes(),payload)
                finally:gen.close()
                r=e.ShotReader(path,4,2,0.,.1,24.,expected=info)
                try:
                    self.assertEqual(r.get(0.,False).tobytes(),payload);self.assertEqual(r.sample_time,0.)
                finally:r.close()
            self.assertEqual(len(commands),2)
            for cmd in commands:
                self.assertEqual(cmd[cmd.index('-map')+1],'0:4')
                self.assertEqual(cmd.count('-map'),1)
            self.assertIn('setpts=PTS-STARTPTS',commands[1][commands[1].index('-vf')+1])

    def test_exact_receipt_index_pts_and_legacy_multi_rejected_without_decode(self):
        import editor_ai as e
        from fractions import Fraction
        import base64
        with tempfile.TemporaryDirectory() as td,mock.patch.dict(e._VIDEO_STREAM_BINDINGS,clear=True):
            path=Path(td)/'inert';path.write_bytes(b'canonical fake file')
            with mock.patch.object(e,'sh',return_value=self.packet(self.track(4),self.track(8,default=1))):
                e.media_info(path)
            pts=SimpleNamespace(returncode=0,stdout=json.dumps(dict(streams=[dict(index=4,time_base='1/24',start_pts=0)],
                frames=[dict(best_effort_timestamp=x) for x in (0,1,2)],format=dict(start_time='0.000000'))).encode())
            raw_jpeg=b'\xff\xd8fake\xff\xd9'
            stderr=b'config in time_base: 1/24\n n: 0 pts: 0 pts_time:0\n'
            jpeg=SimpleNamespace(returncode=0,stdout=raw_jpeg,stderr=stderr)
            raw=SimpleNamespace(returncode=0,stdout=bytes(range(24)),stderr=stderr)
            with mock.patch.object(e,'sh',side_effect=[pts,jpeg,jpeg,raw]) as call:
                tb,ticks=e._story_frame_index(path,2.,stream_index=4)
                self.assertEqual((tb,ticks),(Fraction(1,24),[0,1,2]))
                r=e._story_exact_jpeg(path,0,0,tb,stream_index=4)
                self.assertEqual(r,(base64.b64encode(raw_jpeg).decode(),hashlib.sha256(raw_jpeg).hexdigest()))
                receipt=dict(source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),source_frame=0,source_pts=0,
                    source_origin_pts=0,source_time_base='1/24',source_time_us=0,source_origin_us=0,at=0.,
                    source_clock_verified='zero_origin_indexed',image_sha256=r[1],source_video_stream=4)
                self.assertEqual(e._factual_anchor_reader_pixels(path,receipt,4,2).tobytes(),raw.stdout)
                self.assertEqual(call.call_count,4)
                cmds=[c.args[0] for c in call.call_args_list]
                self.assertEqual(cmds[0][cmds[0].index('-select_streams')+1],'4')
                for cmd in cmds[1:]:self.assertEqual(cmd[cmd.index('-map')+1],'0:4')
            with mock.patch.object(e,'sh',side_effect=AssertionError('wrong/unbound stream must never decode')):
                self.assertIsNone(e._story_exact_jpeg(path,0,0,tb,stream_index=8))
                self.assertIsNone(e._story_frame_index(path,2.,stream_index=8))
                self.assertIsNone(e._factual_anchor_reader_pixels(path,dict(receipt,source_video_stream=8),4,2))
                del receipt['source_video_stream']
                self.assertIsNone(e._factual_anchor_reader_pixels(path,receipt,4,2))
            # The actual probe result must also identify the requested global stream.
            wrong=SimpleNamespace(returncode=0,stdout=pts.stdout.replace(b'"index": 4',b'"index": 8'))
            with mock.patch.object(e,'sh',return_value=wrong):self.assertIsNone(e._story_frame_index(path,2.))

    def test_unbound_native_detector_abstains_and_stream_changes_invalidate_cache(self):
        import editor_ai as e
        import sys
        from studio import factual_constraints as fc
        with tempfile.TemporaryDirectory() as td,mock.patch.dict(e._VIDEO_STREAM_BINDINGS,clear=True):
            path=Path(td)/'inert';path.write_bytes(b'mock source')
            with mock.patch.object(e,'sh',return_value=self.packet(self.track(4),self.track(8))):
                info=e.media_info(path)
            detector=mock.Mock(side_effect=AssertionError('unbound multi-video native detector must not run'))
            fake=SimpleNamespace(detect=detector,AdaptiveDetector=mock.Mock())
            with mock.patch.dict(sys.modules,{'scenedetect':fake}):
                self.assertEqual(e._adaptive_native_observation(path,5.),([],False));detector.assert_not_called()
            with mock.patch.object(e,'sh',return_value=SimpleNamespace(returncode=0,stdout=bytes(48*27*3),stderr=b'')) as call:
                e._dense_cut_observation(path,.1)
                cmd=call.call_args.args[0];self.assertEqual(cmd[cmd.index('-map')+1],'0:4')
            self.assertNotEqual(e.source_analysis_config(info),e.source_analysis_config(dict(info,video_stream_index=8)))
        x=fc.Sample(1,'a'*64,0,0,'b'*64,4)
        y=fc.Sample(2,'a'*64,1,1000,'c'*64,8)
        self.assertIsNone(fc._pool((fc.Card(x,(1,)),fc.Card(y,(2,))),3))
        self.assertNotEqual(fc.record_digest(x),fc.record_digest(fc.Sample(1,'a'*64,0,0,'b'*64,8)))

    def test_reference_visual_only_mapped_both_rasters_and_compact_receipt(self):
        import editor_ai as e
        from studio import references
        data=b'procedural reference transport mock; no media'
        primary=self.track(4,w=160,h=90,dur='3.000000')
        other=self.track(8,w=320,h=180,dur='5.000000',default=1)
        # Fake transport buffers only; no actual encoding or decoding.
        pixels=bytes([14,71,150])*(160*90*30)
        thumbs=bytes([14,71,150])*(384*216*12)
        answers=[self.packet(primary,other),SimpleNamespace(stdout=pixels),SimpleNamespace(stdout=thumbs)]
        with mock.patch.object(e.subprocess,'run',side_effect=answers) as call:
            result=e.measure_clip(data,max_sec=3.,thumbs=True,visual_only=True)
        self.assertEqual(call.call_count,3)
        self.assertEqual(result['source_video_binding'],dict(sha256=hashlib.sha256(data).hexdigest(),index=4,
            video_count=2,policy='first-nonattached-global-v1'))
        for c in call.call_args_list[1:]:
            cmd=c.args[0];self.assertEqual(cmd[cmd.index('-map')+1],'0:4');self.assertIn('-an',cmd)
        self.assertEqual(result['_thumbs'].shape,(12,216,384,3));self.assertNotIn('bpm',result)
        compact=references.compact_profile(result)
        self.assertEqual(compact['source_video_binding'],result['source_video_binding'])
        self.assertNotIn('source_video_binding',references.still_advice_profile(compact))
        self.assertFalse(references.compact_profile(dict(result,source_video_binding={'index':4})))
        legacy=dict(result);del legacy['source_video_binding']
        self.assertNotIn('source_video_binding',references.compact_profile(legacy))
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'test.bin';source.write_bytes(data);other=root/'other.bin';other.write_bytes(b'other')
            with references.Index(root/'refs.sqlite3') as index:
                self.assertTrue(index.register_local(source,result))
                self.assertFalse(index.register_local(other,result))
