import tempfile
from pathlib import Path
import unittest
from unittest import mock

import numpy as np
from studio.analysis_memo import AnalysisMemo,SourceChanged


class AnalysisMemoTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source=Path(self.temp.name)/"source.mp4"
        self.source.write_bytes(b"fixture source")

    def test_candidate_mutations_never_contaminate_source_observations(self):
        memo=AnalysisMemo()
        initial=dict(motion=np.array([1.,2.,3.]),words=[{"w":"a"}],score=np.ones(3))
        compute=mock.Mock(return_value=initial)
        x,reused=memo.get(memo.source(self.source),"raw",(30,),compute)
        self.assertFalse(reused)
        x["motion"][0]=99
        x["score"][:]=0
        x["bad_windows"]=[(0,1)]
        x["words"][0]["w"]="changed"
        y,reused=memo.get(memo.source(self.source),"raw",(30,),compute)
        self.assertTrue(reused)
        np.testing.assert_array_equal(y["motion"],[1,2,3])
        self.assertNotIn("bad_windows",y)
        self.assertEqual(y["words"][0]["w"],"a")
        y["motion"][1]=20
        z,_=memo.get(memo.source(self.source),"raw",(30,),compute)
        self.assertEqual(z["motion"][1],2)
        compute.assert_called_once()
        memo.clear()
        self.assertEqual(memo.bytes,0)
        self.assertFalse(memo.entries)

    def test_replaced_source_and_mutation_during_compute_rejected(self):
        memo=AnalysisMemo()
        sig=memo.source(self.source)
        self.source.write_bytes(b"changed")
        with self.assertRaises(SourceChanged):
            memo.get(sig,"raw",(),lambda: {})
        with self.assertRaises(SourceChanged):
            memo.source(self.source)
        memo=AnalysisMemo()
        sig=memo.source(self.source)
        def change():
            self.source.write_bytes(b"changed mid-analysis")
            return {}
        with self.assertRaises(SourceChanged):
            memo.get(sig,"raw",(),change)

    def test_config_and_probe_failure_not_shared(self):
        memo=AnalysisMemo()
        sig=memo.source(self.source)
        good=mock.Mock(return_value=[1])
        memo.get(sig,"raw",("old model",),good)
        memo.get(sig,"raw",("new model",),good)
        self.assertEqual(good.call_count,2)
        failed=mock.Mock(return_value=([],[],None))
        for _ in range(2):
            self.assertFalse(memo.get(sig,"speech",(),failed,cacheable=lambda x:bool(x[2]))[1])
        self.assertEqual(failed.call_count,2)

    def test_budget_evicts_and_oversized_value_does_not_cache(self):
        memo=AnalysisMemo(4096)
        sig=memo.source(self.source)
        compute=mock.Mock(return_value=np.zeros(200))
        for kind in ("a","b","c","a"):
            memo.get(sig,kind,(),compute)
            self.assertLessEqual(memo.bytes,memo.max_bytes)
        self.assertEqual(compute.call_count,4)
        value=np.zeros(10000)
        _,hit=memo.get(sig,"large",(),lambda:value)
        self.assertFalse(hit)
        self.assertFalse(any(k[2]=="large" for k in memo.entries))


class SourceDescriptionReuseTests(unittest.TestCase):
    """Use actual decoded silent picture packets, mock only the local model."""
    def setUp(self):
        import cv2
        import editor_ai as e
        self.e=e
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.srcs=[];self.infos=[];self.ans=[];self.meta={}
        for i in range(4):
            path=Path(self.temp.name)/f"marker-{i}.mp4"
            v=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),15,(160,96))
            self.assertTrue(v.isOpened())
            for k in range(45):
                frame=np.full((96,160,3),45+i*12,np.uint8);x=10+(k*2)%100
                cv2.rectangle(frame,(x,15+i*8),(x+34,30+i*8),(220,220,220),-1)
                v.write(frame)
            v.release();self.srcs.append(str(path))
            info=e.media_info(path);self.assertFalse(info["has_audio"])
            self.infos.append(info);self.ans.append(dict(dur=info["duration"]))
            self.meta[str(path)]=dict(vid=("a","a","b","c")[i],title=f"Procedural source {i}",channel="Fixture")
        self.model="qwen3-vl:8b";self.digest="a"*64
        self.enterContext(mock.patch.dict(e.AI,dict(ok=True,model=self.model,verified_model=self.model,
                                                  verified_digest=self.digest,way=0,pause_until=0)))
        self.enterContext(mock.patch.dict(__import__('os').environ,{"EDITOR_MODEL_SHA256":""}))
        self.tags=mock.Mock()
        self.tags.json.return_value={"models":[dict(name=self.model,digest=self.digest)]}
        self.get=self.enterContext(mock.patch("requests.get",return_value=self.tags))
        self.desc=dict(main_subject="A moving rectangle on a gray surface",category="other",people="none")
        self.calls=[];self.decisions=0
        self.ask=self.enterContext(mock.patch.object(e,"ai_json",side_effect=self.model_reply))

    def model_reply(self,prompt,images=None,timeout=None,_request_evidence=None,**kwargs):
        import hashlib,json
        key=hashlib.sha256(json.dumps([prompt,images,timeout],sort_keys=True).encode()).hexdigest()
        self.calls.append((bool(images),key))
        if images:
            if _request_evidence is not None and self.desc is not None:
                _request_evidence["accepted_request"]=self.e._payload_digest(self.e._ai_payload(prompt,images))
            return dict(self.desc) if self.desc is not None else None
        keep=["a" if self.decisions%2==0 else "b"]
        self.decisions+=1
        return dict(keep=keep,reason="independent advisory")

    def screen(self,memo=None,subject="Subject",ref=None,metadata=None,ans=None):
        packet=[memo.source(s) for s in self.srcs] if memo is not None else None
        return self.e.check_same_subject(self.srcs,self.infos,ans or self.ans,subject,metadata or self.meta,None,
                                         memo=memo,signatures=packet,ref_img=ref)

    def count_description(self):
        return sum(description for description,_ in self.calls)

    def test_identical_real_source_packets_reused_but_group_identity_stays_fresh(self):
        baseline=[self.screen(),self.screen()]
        self.assertEqual(baseline,[[0,1],[2]])
        self.assertEqual(len(self.calls),8)
        self.assertEqual(self.count_description(),6)
        self.assertEqual(self.calls[:3],self.calls[4:7])  # exact real decoded packet match
        self.get.assert_not_called()  # ordinary path unchanged
        cold=self.calls[:3];self.calls.clear();self.decisions=0
        memo=AnalysisMemo()
        first=self.screen(memo);second=self.screen(memo)
        self.assertEqual([first,second],baseline)
        self.assertEqual(self.calls[:3],cold)
        self.assertEqual(self.count_description(),3)
        self.assertEqual(len(self.calls),5)  # two independent group keep judgments
        self.assertEqual(self.decisions,2)
        self.assertEqual(sum(not c[0] for c in self.calls),2)
        self.assertLessEqual(memo.bytes,memo.max_bytes)
        memo.clear()
        self.assertFalse(memo.entries)
        self.screen(memo)
        self.assertEqual(self.count_description(),6)  # no persistent/cross-job cache

    def test_pixel_sample_subject_reference_prompt_and_settings_changes_miss(self):
        import copy
        memo=AnalysisMemo()
        reference=np.zeros((20,20,3),np.uint8)
        self.screen(memo,ref=reference)
        def delta(expected,**kwargs):
            before=self.count_description();self.screen(memo,**kwargs)
            self.assertEqual(self.count_description()-before,expected)
        delta(0,ref=reference.copy())
        alternate_ref=reference.copy();alternate_ref[0,0,2]=1
        delta(3,ref=alternate_ref)  # exact reference pixels, not thumbnail similarity
        delta(3,subject="New subject",ref=reference)
        metadata=copy.deepcopy(self.meta);metadata[self.srcs[2]]["title"]="Different source prompt"
        delta(1,ref=reference,metadata=metadata)
        samples=copy.deepcopy(self.ans);samples[2]["dur"]+=.1
        delta(1,ref=reference,ans=samples)  # changed requested sample grid
        self.e.AI["way"]=1  # obsolete global style cannot poison the new protocol
        delta(0,ref=reference)
        self.e.AI["way"]=0
        # Decoding can change one pixel while a lossy JPEG stays identical.
        # Force the JPEG packet to the same bytes across two requests but keep
        # the actual sampled source pixels distinct.
        fresh=AnalysisMemo();before=self.count_description()
        with mock.patch.object(self.e,"grid_jpeg",return_value="same-packet"):
            self.screen(fresh,ref=reference)
            self.assertEqual(self.count_description()-before,3)
            decoder=self.e.ffmpeg_frames
            def changed(source,*args,**kwargs):
                for frame in decoder(source,*args,**kwargs):
                    if str(source)==self.srcs[2]:
                        frame=frame.copy();frame[0,0,0]^=1
                    yield frame
            before=self.count_description()
            with mock.patch.object(self.e,"ffmpeg_frames",side_effect=changed):
                self.screen(fresh,ref=reference)
            self.assertEqual(self.count_description()-before,1)
        # Existing model options included in the exact serialized body.
        with mock.patch.object(self.e,"_AI_INITIAL_TOKENS",self.e._AI_INITIAL_TOKENS+1):
            delta(3,ref=reference)

    def test_changed_or_unverified_model_and_incomplete_replies_never_reused(self):
        memo=AnalysisMemo();self.screen(memo)
        self.assertEqual(self.count_description(),3)
        self.tags.json.return_value={"models":[dict(name=self.model,digest="b"*64)]}
        self.screen(memo);self.screen(memo)
        self.assertEqual(self.count_description(),9)  # tag no longer matches verified pin
        self.e.AI["verified_digest"]="b"*64  # simulate newly verified admission
        self.screen(memo);self.screen(memo)
        self.assertEqual(self.count_description(),12)  # different verified digest, new entry
        self.e.AI["verified_model"]=None
        self.screen(memo);self.screen(memo)
        self.assertEqual(self.count_description(),18)
        self.e.AI["verified_model"]=self.model
        for reply in (None,dict(main_subject="Moving rectangle",category="other"),
                      dict(main_subject="Maybe someone on stage",category="music",people="one person"),
                      dict(main_subject="A scene",category="other",people="none"),
                      dict(main_subject="Subject on a stage",category="music",people="one person"),
                      dict(main_subject="Mara Vale on a stage",category="music",people="one person"),
                      dict(main_subject="A moving rectangle",category="other",people="none",hype=9)):
            self.desc=reply;fresh=AnalysisMemo();before=self.count_description()
            self.screen(fresh);self.screen(fresh)
            self.assertEqual(self.count_description()-before,6)
            self.assertFalse(fresh.entries)
        # An unavailable model service lookup does not read or write memoized
        # source descriptions. Ordinary model handling remains independent.
        import requests
        self.desc=dict(main_subject="A moving rectangle",category="other",people="none")
        before=self.count_description()
        with mock.patch("requests.get",side_effect=requests.ConnectionError("no local service")):
            self.screen(memo);self.screen(memo)
        self.assertEqual(self.count_description()-before,6)

    def test_source_packet_checks_every_file_and_does_not_share_mutable_result(self):
        memo=AnalysisMemo();packet=[memo.source(s) for s in self.srcs[:2]]
        get=mock.Mock(return_value=dict(main_subject="A moving rectangle",category="other",people="none"))
        original,reused=memo.get_many(packet,"source-description",("exact",),get)
        self.assertFalse(reused);original["main_subject"]="mutated"
        returned,reused=memo.get_many(packet,"source-description",("exact",),get)
        self.assertTrue(reused);self.assertEqual(returned["main_subject"],"A moving rectangle")
        self.assertFalse(memo.get_many(packet[::-1],"source-description",("exact",),get)[1])
        self.assertEqual(get.call_count,2)
        # Secondary source replacement cannot silently recover cached evidence.
        with open(self.srcs[1],"ab") as f:f.write(b"changed")
        with self.assertRaises(SourceChanged):
            memo.get_many(packet,"source-description",("exact",),get)

    def test_request_fallback_and_hype_observations_are_not_cached_as_descriptions(self):
        import copy
        memo=AnalysisMemo();sig=[memo.source(self.srcs[0])]
        images=[self.e.grid_jpeg(list(self.e.ffmpeg_frames(self.srcs[0],320,192,fps="1/1.00"))[:3])]
        samples=[("1/1.00",320,192,3.)]
        def fallback(prompt,images,**k):
            body=self.e._ai_payload(prompt,images,budget=self.e._AI_RETRY_TOKENS)
            k["_request_evidence"]["accepted_request"]=self.e._payload_digest(body)
            return dict(self.desc)
        with mock.patch.object(self.e,"ai_json",side_effect=fallback):
            _,hit=self.e._describe_source_packet("Describe visible scene",images,"Subject",None,samples,sig,memo)
            self.assertFalse(hit);self.assertFalse(memo.entries)
        def accepted(prompt,images,**k):
            k["_request_evidence"]["accepted_request"]=self.e._payload_digest(self.e._ai_payload(prompt,images))
            return dict(self.desc)
        with mock.patch.object(self.e,"ai_json",side_effect=accepted) as describe:
            _,hit=self.e._describe_source_packet("Describe visible scene",images,"Subject",None,samples,sig,memo)
            self.assertFalse(hit)
            _,hit=self.e._describe_source_packet("Describe visible scene",images,"Subject",None,samples,sig,memo)
            self.assertTrue(hit);describe.assert_called_once()
        fixture=dict(dur=3.,n=12,score=np.zeros(12),inten=np.zeros(12),facesize=np.zeros(12),bodysize=None)
        results=[]
        # The candidate-specific tile/hype pipeline still asks separately.
        responses=[dict(tiles=[dict(n=i,hype=hype,subject=True,type="action",size="medium",bad=False)
                               for i in (1,2)]) for hype in (9,1)]
        with mock.patch.object(self.e,"ai_json",side_effect=responses) as label:
            for _ in range(2):
                an=copy.deepcopy(fixture)
                self.assertTrue(self.e.ai_label_footage(self.srcs[:1],self.infos[:1],[an],"Topic",None,
                                                       lambda *a,**k:None))
                results.append(float(an["score"].mean()))
            self.assertEqual(label.call_count,2)
        self.assertGreater(results[0],results[1])
