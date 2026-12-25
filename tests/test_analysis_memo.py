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


class SourceMetadataReuseTests(unittest.TestCase):
    """Actual silent visual sources, exact byte hashes and probe counters."""
    def setUp(self):
        import cv2
        import editor_ai as e
        self.e=e
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.srcs=[]
        for i in range(4):
            path=self.root/f"metadata-{i}.mp4"
            v=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),30,(160,96))
            self.assertTrue(v.isOpened())
            for j in range(120):
                f=np.full((96,160,3),45+i*12,np.uint8);x=10+(j*2)%100
                cv2.rectangle(f,(x,25),(x+34,55),(220,220,220),-1)
                v.write(f)
            v.release();self.srcs.append(str(path))

    def test_exact_metadata_copies_and_source_rehash_before_reuse(self):
        import copy,os
        e=self.e;memo=AnalysisMemo();path=Path(self.srcs[0])
        with mock.patch.object(e,"media_info",wraps=e.media_info) as probe, \
             mock.patch.object(memo,"source",wraps=memo.source) as hashes:
            first,source,hit=e.source_metadata(str(path),memo)
            self.assertFalse(hit)
            expected=copy.deepcopy(first)
            self.assertTrue(expected["_probe_success"])
            self.assertFalse(expected["has_audio"])
            first["w"]=1;first["cut_times"]=[.4]
            second,again,hit=e.source_metadata(str(path),memo)
            self.assertTrue(hit)
            self.assertEqual(second,expected)
            self.assertEqual(source[2],again[2])
            self.assertEqual(hashes.call_count,2)
            self.assertEqual(probe.call_count,1)
            second["audio_kind"]={"kind":"candidate-specific"}
            self.assertEqual(e.source_metadata(str(path),memo)[0],expected)
            # Same bytes but a fresh stat signature can still safely share.
            st=path.stat();os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns+1000000))
            unchanged,renewed,hit=e.source_metadata(str(path),memo)
            self.assertTrue(hit);self.assertEqual(unchanged,expected)
            self.assertNotEqual(renewed[1],source[1])
            # Changed bytes cannot be admitted with the earlier source or
            # metadata receipt, even if the old modification time is restored.
            st=path.stat()
            with path.open("ab") as f:f.write(b"changed source bytes")
            os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns))
            with self.assertRaises(SourceChanged):
                e.source_metadata(str(path),memo)
            self.assertEqual(probe.call_count,1)

    def test_failed_or_nonadmitted_probes_are_never_memoized_or_unnecessarily_hashed(self):
        import os,subprocess
        e=self.e;path=self.srcs[0];memo=AnalysisMemo()
        # Actual valid FFprobe metadata bytes; a failed invocation can
        # still return a parseable partial result. Do not retain it.
        args=[e.FFPROBE,"-v","error","-show_streams","-show_format","-of","json",path]
        good=subprocess.run(args,capture_output=True,check=True)
        bad=subprocess.CompletedProcess(args,1,stdout=good.stdout,stderr=b"partial")
        with mock.patch.object(e,"sh",side_effect=[bad,good]) as probe:
            first,sig,hit=e.source_metadata(path,memo)
            self.assertFalse(hit);self.assertFalse(first["_probe_success"])
            self.assertTrue(first["has_video"])
            self.assertFalse(memo.entries)
            second,again,hit=e.source_metadata(path,memo)
            self.assertFalse(hit);self.assertTrue(second["_probe_success"])
            self.assertEqual(sig[2],again[2])
            third,_,hit=e.source_metadata(path,memo)
            self.assertTrue(hit);self.assertEqual(third,second)
            self.assertEqual(probe.call_count,2)
        fresh=AnalysisMemo()
        with mock.patch.object(e,"media_info",side_effect=[
                dict(has_video=False,duration=4.),
                dict(has_video=True,duration=e.MAX_SOURCE_MIN*60+1.),
                dict(has_video=True,duration=.2)]),mock.patch.object(fresh,"source",wraps=fresh.source) as hashes:
            for p in self.srcs[:3]:
                _,sig,hit=e.source_metadata(p,fresh)
                self.assertIsNone(sig);self.assertFalse(hit)
            hashes.assert_not_called()
            self.assertFalse(fresh.entries)
        fresh=AnalysisMemo()
        original=e.media_info
        def mutate(raw):
            info=original(raw)
            with open(raw,"ab") as f:f.write(b"changed between probe and fingerprint")
            return info
        with mock.patch.object(e,"media_info",side_effect=mutate):
            with self.assertRaises(SourceChanged):
                e.source_metadata(self.srcs[1],fresh)
            self.assertFalse(fresh.entries)

    def test_exact_executable_content_refresh_invalidates_probe_cache(self):
        import os
        e=self.e;memo=AnalysisMemo();path=self.srcs[0]
        real=e.media_info(path)
        # Inert tool identity fixtures only; the metadata function is
        # mocked, no arbitrary executable is launched.
        tool=self.root/"probe.identity";tool.write_bytes(b"tool-a")
        other=self.root/"other.identity";other.write_bytes(b"tool-a")
        with mock.patch.object(e,"FFPROBE",str(tool)),mock.patch.object(e,"media_info",
                         side_effect=lambda _:dict(real)) as probe:
            self.assertFalse(e.source_metadata(path,memo)[2])
            self.assertTrue(e.source_metadata(path,memo)[2])
            st=tool.stat();tool.write_bytes(b"tool-b")
            os.utime(tool,ns=(st.st_atime_ns,st.st_mtime_ns))
            self.assertFalse(e.source_metadata(path,memo)[2]) # refreshed actual tool SHA
            self.assertTrue(e.source_metadata(path,memo)[2])
            with mock.patch.object(e,"FFPROBE",str(other)):
                self.assertFalse(e.source_metadata(path,memo)[2])
                self.assertTrue(e.source_metadata(path,memo)[2])
            self.assertEqual(probe.call_count,3)
        memo.clear()
        self.assertFalse(memo.entries)
        self.assertFalse(memo.tools)

    def test_actual_silent_candidates_preserve_review_timeline_and_decoded_quality(self):
        import hashlib,os
        from studio import competition
        e=self.e;memo=AnalysisMemo()
        opts=dict(ai=False,inspire=False,mode="montage",length=3.,pace="normal",automusic=False,
                  original=True,sfx=False,captions=False,preview=False,_analysis_memo=memo)
        def planner(ans,style,length,music,rng,dialogue):
            self.assertIsNone(music)
            return ([e.shot(0,.35,1.5,t0=0.,look="none",no_track=True),
                     e.shot(1,.35,1.5,t0=1.5,look="none",no_track=True)],[])
        original_style=e.make_style
        def style(*args,**kw):
            result=original_style(*args,**kw)
            result.update(looks=False,grade=False,sharpen=0.,contrast=1.,sat=1.,
                          grain=0.,vignette=False,glow=0.,end_card=False,loop=True)
            return result
        paths={Path(p).resolve() for p in self.srcs}
        with mock.patch.multiple(e,W=128,H=72,FPS=30,_ENC="libx264",AI_MODE="off",set_format=mock.Mock(),
                CACHE=self.root,DATA=self.root,OUT_DIR=self.root,face_detector=mock.Mock(return_value=None),
                person_segmenter=mock.Mock(return_value=None),person_size=mock.Mock(return_value=None),
                vision_describe=mock.Mock(return_value=None),aesthetic_scores=mock.Mock(return_value=None),
                transcribe=mock.Mock(return_value=([],[],None)),
                automatic_music=mock.Mock(side_effect=AssertionError("unexpected soundtrack")),
                choose_edit_style=mock.Mock(return_value="fixture"),make_style=mock.Mock(side_effect=style),
                plan_montage=mock.Mock(side_effect=planner),review_edit=mock.Mock(return_value={}),
                enforce_identity=mock.Mock(),WATERMARK=""),mock.patch.dict(e.AI,{"ok":False}), \
             mock.patch.dict(e.AUDIO_EXTRAS),mock.patch.dict(os.environ,EDITOR_SCENES="off",EDITOR_RIFE="off",EDITOR_REPAIR="0"), \
             mock.patch.object(e.director,"repair_targets",return_value=[]), \
             mock.patch.object(e,"media_info",wraps=e.media_info) as probe, \
             mock.patch.object(memo,"source",wraps=memo.source) as hashes, \
             mock.patch.object(e,"analyze",wraps=e.analyze) as raw:
            outputs=[]
            for i in range(2):
                result=e.render_candidate(self.srcs,opts,None,self.root/f"trial{i}",seed=0,
                                          out_path=self.root/f"out{i}.mp4")
                metrics=competition.inspect_render(result)
                pixels=hashlib.sha256(competition.decode_video(result["path"])).hexdigest()
                outputs.append((result,metrics,pixels))
                source_probes=sum(Path(c.args[0]).resolve() in paths for c in probe.call_args_list)
                self.assertEqual(source_probes,4)
                self.assertEqual(hashes.call_count,4*(i+1))
                self.assertEqual(raw.call_count,4)
        first,second=outputs
        clean=lambda rows:[{k:v for k,v in x.items() if k not in ("metadata_reused","analysis_reused")} for x in rows]
        self.assertEqual(clean(first[0]["source_review"]),clean(second[0]["source_review"]))
        self.assertTrue(all(not r["metadata_reused"] and not r["analysis_reused"] for r in first[0]["source_review"]))
        self.assertTrue(all(r["metadata_reused"] and r["analysis_reused"] for r in second[0]["source_review"]))
        self.assertEqual(first[0]["timeline"],second[0]["timeline"])
        self.assertEqual(first[2],second[2])
        self.assertEqual(first[1]["audio_hash"],second[1]["audio_hash"])
        self.assertEqual(first[1]["frames"],90)
        self.assertEqual(second[1]["frames"],90)
        self.assertTrue(first[1]["silent"] and second[1]["silent"])

    def test_confirmed_library_registration_reuses_only_verified_admitted_geometry(self):
        import copy
        e=self.e;memo=AnalysisMemo()
        meta={p:dict(vid=f"fixture{i}",title=f"Fixture{i}",channel="local") for i,p in enumerate(self.srcs)}
        meta[self.srcs[2]]["library"]=True;meta[self.srcs[3]]["broll"]=True
        opts=dict(name="Fixture Subject",own_footage=False,src_meta=meta,ai=False,inspire=False,
                  mode="montage",length=6.,pace="normal",automusic=False,original=True,sfx=False,_analysis_memo=memo)
        def raw(p,inf,progress):
            n=round(inf["duration"]/e.STEP)
            return dict(dur=inf["duration"],n=n,qclip=.8,qbin=np.ones(n),words=[],sents=[],lang=None,motion=np.zeros(n),embs=[])
        def confirmed(ans,ident):
            for an in ans:an["main"]=np.ones(an["n"])
        with mock.patch.multiple(e,AI_MODE="off",CACHE=self.root,set_format=mock.Mock(),
                analyze=mock.Mock(side_effect=raw),wikidata_is_human=mock.Mock(return_value=True),
                reference_identity=mock.Mock(return_value={"fixture":True,"entity_bound":True}),
                find_main_person=mock.Mock(side_effect=confirmed),
                local_brief=mock.Mock(side_effect=e.UserError("controlled stop after identity registration")),
                library_add=mock.Mock(return_value=0)),mock.patch.dict(e.AI,{"ok":False}), \
             mock.patch.dict(e.AUDIO_EXTRAS),mock.patch.object(e,"media_info",wraps=e.media_info) as probe, \
             mock.patch.object(memo,"source",wraps=memo.source) as hashes:
            entries=[]
            for i in range(2):
                with self.assertRaisesRegex(e.UserError,"controlled stop after identity registration"):
                    e.render_candidate(self.srcs,opts,None,self.root/f"library-trial{i}",seed=i)
                self.assertEqual(probe.call_count,4)
                self.assertEqual(hashes.call_count,4*(i+1))
                self.assertEqual(e.analyze.call_count,4)
                rows=copy.deepcopy(e.library_add.call_args.args[1])
                self.assertEqual([x["src"] for x in rows],self.srcs[:2])
                self.assertTrue(all((x["w"],x["h"],x["dur"],x["quality"],x["confirmed_s"])==
                                    (160,96,4.,.8,4.) for x in rows))
                entries.append(rows)
            self.assertEqual(entries[0],entries[1])
            self.assertEqual(e.library_add.call_count,2)
            # If a confirmed source changed after raw identity analysis,
            # never register it against old geometry or continue the stale candidate.
            def changed(ans,ident):
                confirmed(ans,ident)
                with open(self.srcs[0],"ab") as f:f.write(b"changed after confirmation")
            e.find_main_person.side_effect=changed
            with self.assertRaisesRegex(SourceChanged,"before library registration"):
                e.render_candidate(self.srcs,opts,None,self.root/"changed-after-confirmation",seed=2)
            self.assertEqual(e.library_add.call_count,2)

    def test_unverified_library_geometry_still_gets_fresh_probe(self):
        e=self.e;memo=AnalysisMemo();path=self.srcs[0]
        inf,sig,_=e.source_metadata(path,memo)
        with mock.patch.object(e,"media_info",wraps=e.media_info) as probe:
            info,hit=e.library_source_metadata(path,inf,sig)
            self.assertTrue(hit);self.assertEqual(info,inf)
            probe.assert_not_called()
            for incomplete in (dict(inf,_probe_success=False),dict(inf,w=0)):
                info,hit=e.library_source_metadata(path,incomplete,sig)
                self.assertFalse(hit);self.assertEqual(info,inf)
            self.assertEqual(probe.call_count,2)
            info,hit=e.library_source_metadata(path,inf,None)
            self.assertFalse(hit);self.assertEqual(info,inf)
            self.assertEqual(probe.call_count,3)


class MemoryRetentionTests(unittest.TestCase):
    """All-zero arrays; no real soundtrack, speech or generated non-silent audio."""

    def test_selected_reference_owns_only_exact_samples_and_releases_full_backing_array(self):
        import gc,hashlib,weakref
        from studio import score
        source=np.zeros((20*48000,2),np.float32)
        start=2.123;total=1.+.75/48000
        a,count=round(start*48000),round(total*48000)
        expected=source[a:a+count].copy()
        full=weakref.ref(source)
        audio,receipt=score.excerpt(dict(audio=source,start=start),total,dict(title="silent fixture"))
        self.assertEqual((receipt["start_sample"],receipt["samples"]),(a,count))
        self.assertEqual(receipt["sha256"],hashlib.sha256(expected.tobytes()).hexdigest())
        np.testing.assert_array_equal(audio,expected)
        self.assertTrue(audio.flags.owndata and audio.flags.c_contiguous)
        self.assertFalse(np.shares_memory(audio,source))
        del source
        gc.collect()
        self.assertIsNone(full())
        # Exact short/empty ranges and noncontiguous source geometry keep
        # their previous sample/digest semantics; never pad or substitute.
        base=np.zeros((100,4),np.float32)[:,::2]
        for offset,requested in ((90,20),(100,20),(0,10)):
            with self.subTest(offset=offset,requested=requested):
                expected=base[offset:offset+requested]
                out,p=score.excerpt(dict(audio=base,start=offset/48000),requested/48000,{})
                self.assertEqual((p["start_sample"],p["samples"]),(offset,len(expected)))
                self.assertEqual(p["sha256"],hashlib.sha256(expected.tobytes()).hexdigest())
                self.assertTrue(out.flags.owndata and out.flags.c_contiguous)
                np.testing.assert_array_equal(out,expected)

    def test_lru_entry_is_released_before_new_copy_with_same_budget_and_isolation(self):
        import copy,weakref
        from studio.analysis_memo import size_of
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"source";source.write_bytes(b"fixture")
            memo=AnalysisMemo();sig=memo.source(source)
            old=np.zeros(200,np.float32);recent=np.zeros_like(old);new=np.zeros_like(old)
            key=lambda kind:(sig[0],sig[2],kind,())
            n=lambda kind,value:size_of(key(kind))+size_of(value)
            memo.max_bytes=max(n("oldest",old)+n("recent",recent),n("recent",recent)+n("new",new))
            memo.get(sig,"oldest",(),lambda:old)
            memo.get(sig,"recent",(),lambda:recent)
            evicted=weakref.ref(memo.entries[key("oldest")][0])
            self.assertIsNotNone(evicted())
            real=copy.deepcopy
            def measured_copy(value):
                self.assertIsNone(evicted(),"old LRU object retained during new allocation")
                self.assertNotIn(key("oldest"),memo.entries)
                self.assertLessEqual(memo.bytes+n("new",new),memo.max_bytes)
                return real(value)
            with mock.patch("studio.analysis_memo.copy.deepcopy",side_effect=measured_copy):
                result,hit=memo.get(sig,"new",(),lambda:new)
            self.assertIs(result,new)
            self.assertFalse(hit)
            self.assertEqual(list(memo.entries),[key("recent"),key("new")])
            self.assertEqual(memo.bytes,sum(x[1] for x in memo.entries.values()))
            self.assertLessEqual(memo.bytes,memo.max_bytes)
            fresh,hit=memo.get(sig,"new",(),lambda:None)
            self.assertTrue(hit);self.assertIsNot(fresh,new)
            self.assertFalse(np.shares_memory(fresh,new))
            np.testing.assert_array_equal(fresh,new)

    def test_copy_allocation_failure_keeps_budget_and_returns_only_real_analysis(self):
        from studio.analysis_memo import size_of
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"source";source.write_bytes(b"fixture")
            memo=AnalysisMemo();sig=memo.source(source)
            raw=np.zeros(200,np.float32)
            key=lambda kind:(sig[0],sig[2],kind,())
            n=lambda kind:size_of(key(kind))+size_of(raw)
            memo.max_bytes=max(n("oldest")+n("recent"),n("recent")+n("new"))
            memo.get(sig,"oldest",(),lambda:raw)
            memo.get(sig,"recent",(),lambda:raw)
            compute=mock.Mock(return_value=raw)
            with mock.patch("studio.analysis_memo.copy.deepcopy",side_effect=MemoryError):
                value,hit=memo.get(sig,"new",(),compute)
            self.assertIs(value,raw)
            self.assertFalse(hit)
            self.assertNotIn(key("new"),memo.entries)
            self.assertLessEqual(memo.bytes,memo.max_bytes)
            self.assertEqual(memo.bytes,sum(x[1] for x in memo.entries.values()))
            value,hit=memo.get(sig,"new",(),compute)
            self.assertIs(value,raw)
            self.assertFalse(hit)
            self.assertEqual(compute.call_count,2)
            self.assertEqual(list(memo.entries),[key("recent"),key("new")])


class RawQualityMemoryTests(unittest.TestCase):
    """Numeric visual frames, no source acquisition or model inference."""

    def setUp(self):
        import cv2
        previous=cv2.getNumThreads()
        cv2.setNumThreads(1)
        self.addCleanup(cv2.setNumThreads,previous)

    @staticmethod
    def pictures(count,w,h,letterbox=False):
        import cv2
        x=np.arange(w,dtype=np.int32)[None,:]
        y=np.arange(h,dtype=np.int32)[:,None]
        for k in range(count):
            gray=((3*x+2*y+11*k)%200+20).astype(np.uint8)
            if letterbox:
                gray[:h//8]=0;gray[h-h//8:]=0
            yield cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)

    @staticmethod
    def raw_digest(v):
        import hashlib,json
        def stable(value):
            if isinstance(value,np.ndarray):
                return dict(dtype=str(value.dtype),shape=value.shape,
                            sha=hashlib.sha256(value.tobytes()).hexdigest())
            if isinstance(value,dict):return {k:stable(w) for k,w in value.items()}
            if isinstance(value,(list,tuple)):return [stable(w) for w in value]
            if isinstance(value,np.generic):return value.item()
            return value
        return hashlib.sha256(json.dumps(stable(v),sort_keys=True,separators=(",",":")).encode()).hexdigest()

    def run_raw(self,count,duration,letterbox=False):
        import cv2
        import editor_ai as e
        def frames(path,w,h,**kw):
            self.assertEqual((w,h,kw.get("fps")),(360,640,4))
            yield from self.pictures(count,w,h,letterbox)
        with mock.patch.multiple(e,ffmpeg_frames=mock.Mock(side_effect=frames),
                face_detector=mock.Mock(return_value=None),person_segmenter=mock.Mock(return_value=None),
                person_size=mock.Mock(return_value=None)):
            result=e.analyze_video("inert visual fixture",dict(w=1080,h=1920,duration=duration))
        for k in ("motion","mx","faces","scene","lum","detail","q_ratio","q_lap","q_mf","q_lum","q_p95","q_dark_texture"):
            self.assertEqual(len(result[k]),count,k)
        return result

    def old_quality_formula(self,count,box,letterbox=False):
        """Independent former list/stack calculation for exact sample equivalence."""
        import cv2
        import editor_ai as e
        samples=[]
        for i,fr in enumerate(self.pictures(count,360,640,letterbox)):
            if i%2==0 and len(samples)<240:
                gray=cv2.cvtColor(fr,cv2.COLOR_BGR2GRAY).astype(np.float32)
                samples.append(cv2.resize(gray,(192,e.even(192*640/360)),interpolation=cv2.INTER_AREA))
        result=dict(q_content=1.,q_wm=0.,q_border_ui=0.)
        if len(samples)<6:return result
        S=np.stack(samples)
        hh,ww=S.shape[1:]
        bx=(int(box[0]*ww),int(box[1]*hh),max(int(box[0]*ww)+2,int(box[2]*ww)),
            max(int(box[1]*hh)+2,int(box[3]*hh)))
        if (bx[2]-bx[0])*(bx[3]-bx[1])<.9*ww*hh:
            Mn=S.mean(0)
            Eo=np.hypot(cv2.Sobel(Mn,cv2.CV_32F,1,0),cv2.Sobel(Mn,cv2.CV_32F,0,1))
            outside=np.ones((hh,ww),bool);outside[bx[1]:bx[3],bx[0]:bx[2]]=False
            result["q_border_ui"]=float((Eo[outside]>40).mean())*float(outside.mean())
        S=S[:,bx[1]:bx[3],bx[0]:bx[2]]
        std=S.std(0)
        if np.percentile(std,90)>6:
            result["q_content"]=float((std>4.).mean())
            E=np.stack([np.hypot(cv2.Sobel(x,cv2.CV_32F,1,0),cv2.Sobel(x,cv2.CV_32F,0,1)) for x in S])
            persist=np.percentile(E,15,axis=0)
            result["q_wm"]=float(((persist>40)&(std>8)).mean())
        return result

    def test_quality_stack_growth_and_overallocation_preserve_exact_observations(self):
        for count,bars in ((9,False),(24,False),(24,True)):
            with self.subTest(count=count,letterbox=bars):
                # Declared duration is only a capacity hint. Decoder output,
                # not overestimated allocation or an underestimate, supplies samples.
                small=self.run_raw(count,.25,bars)
                large=self.run_raw(count,120.,bars)
                self.assertEqual(self.raw_digest(small),self.raw_digest(large))
                expected=self.old_quality_formula(count,small["box"],bars)
                self.assertEqual({k:small[k] for k in expected},expected)
                if count>=12:
                    self.assertGreater(small["q_content"],.5)
                else:
                    self.assertEqual((small["q_content"],small["q_wm"]),(1.,0.))

    def test_quality_sampling_cap_does_not_change_raw_observation_count(self):
        import cv2
        import editor_ai as e
        # The decoder yields more than 480 4fps samples. Keep collecting
        # all raw per-frame observations but retain precisely the former
        # first 240 every-other-frame quality pictures, even with growth.
        original=cv2.resize
        with mock.patch.object(cv2,"resize",wraps=original) as resize:
            result=self.run_raw(482,.25,False)
        samples=sum(c.args[1]==(192,e.even(192*640/360)) for c in resize.call_args_list
                    if len(c.args)>=2)
        self.assertEqual(samples,240)
        self.assertEqual(len(result["q_p95"]),482)
        self.assertGreater(result["q_content"],.5)


class FlowGridMemoryTests(unittest.TestCase):
    def setUp(self):
        import editor_ai as editor
        self.editor=editor
        self.cv2=editor.cv2
        self.threads=self.cv2.getNumThreads()
        self.cv2.setNumThreads(1)
        editor._flow_axes.cache_clear()

    def tearDown(self):
        self.editor._flow_axes.cache_clear()
        self.cv2.setNumThreads(self.threads)

    def test_exact_broadcast_coordinates_and_bounded_cache(self):
        import weakref
        import numpy as np
        axes=self.editor._flow_axes
        x,y=axes(3840,2160)
        self.assertEqual((x.shape,y.shape),((1,3840),(2160,1)))
        self.assertEqual(x.nbytes+y.nbytes,24000)
        self.assertEqual((x.dtype,y.dtype),(np.float32,np.float32))
        self.assertFalse(x.flags.writeable or y.flags.writeable)
        self.assertIs(axes(3840,2160)[0],x)
        # Dense remap operations retain every original float coordinate.
        fullx,fully=np.meshgrid(np.arange(53,dtype=np.float32),np.arange(71,dtype=np.float32))
        rx,ry=axes(53,71)
        flow=np.random.default_rng(42).standard_normal((71,53,2),dtype=np.float32)
        for a,b in ((rx-flow[...,0],fullx-flow[...,0]),(ry+flow[...,1],fully+flow[...,1])):
            self.assertEqual(a.dtype,b.dtype)
            np.testing.assert_array_equal(a,b)
        old=weakref.ref(x);del x,y
        for i in range(20):axes(100+i,200+i)
        self.assertEqual(axes.cache_info().currsize,16)
        self.assertIsNone(old())

    def test_actual_optical_flow_remap_same_pixels_both_methods(self):
        import numpy as np
        from unittest.mock import patch
        e=self.editor
        def dense(w,h):
            return np.meshgrid(np.arange(w,dtype=np.float32),np.arange(h,dtype=np.float32))
        # Actual visual geometry and motion, with no soundtrack or external input.
        for w,h in ((128,72),(80,142),(210,112)):
            a=np.random.default_rng(w+h).integers(18,225,(h,w,3),dtype=np.uint8)
            a=self.cv2.GaussianBlur(a,(5,5),0)
            self.cv2.rectangle(a,(w//4,h//4),(w//2,h//2),(4,245,80),-1)
            b=self.cv2.warpAffine(a,np.float32([[1,0,3.2],[0,1,-1.7]]),(w,h),
                                  borderMode=self.cv2.BORDER_REPLICATE)
            for fn,model_key,holder_key in ((e.flow_interp,'_DIS','flow'),(e.flow_interp2,'_DIS2','flow2')):
                with self.subTest(w=w,h=h,method=fn.__name__):
                    # Start each algorithm with a fresh actual OpenCV flow object.
                    with patch.object(e,model_key,None),patch.object(e,'_flow_axes',dense):
                        old_hold={};old=[fn(a,b,t,old_hold) for t in (.23,.61,.89)]
                    with patch.object(e,model_key,None):
                        new_hold={};new=[fn(a,b,t,new_hold) for t in (.23,.61,.89)]
                    self.assertIn(holder_key,new_hold)  # real flow, not the scene-cut fallback
                    self.assertIn(holder_key,old_hold)
                    for prev,now in zip(old_hold[holder_key],new_hold[holder_key]):
                        np.testing.assert_array_equal(prev,now)
                    for prev,now in zip(old,new):
                        self.assertEqual(now.shape,a.shape)
                        self.assertEqual(now.dtype,a.dtype)
                        np.testing.assert_array_equal(prev,now)


class ClosedShotReaderMemoryTests(unittest.TestCase):
    def test_terminal_reader_releases_pixel_buffers_and_keeps_source_receipt(self):
        import weakref
        import numpy as np
        import editor_ai as e
        from unittest.mock import patch
        closed=[]
        def pictures(*args,**kw):
            try:
                for i in range(40):
                    # Locally constructed visual frame; never audio or media downloads.
                    yield np.full((72,128,3),45+i,np.uint8)
            finally:
                closed.append(True)
        with patch.object(e,'ffmpeg_frames',pictures):
            reader=e.ShotReader('fixture',128,72,0.,1.4,30)
            for k in range(32):
                f=reader.get(k/30,False)
                self.assertEqual(int(f[0,0,0]),45+k)
            del f
            self.assertEqual(len(reader.buf),24)
            # Both optional per-shot pixel stores must release their references.
            reader.hold['flow']=(np.zeros((72,128,2),np.float32),np.zeros((72,128,2),np.float32))
            reader.dense=([np.zeros((72,128,3),np.uint8) for _ in range(3)],60.)
            refs=[weakref.ref(f) for f in reader.buf.values()]
            refs.extend(weakref.ref(f) for f in reader.hold['flow'])
            refs.extend(weakref.ref(f) for f in reader.dense[0])
            refs.append(weakref.ref(reader.blank))
            receipt=(reader.sample_time,reader.last_frame_index,reader.idx)
            reader.close();reader.close()
            self.assertTrue(reader.closed and reader.ended)
            self.assertEqual(closed,[True])
            self.assertEqual((reader.sample_time,reader.last_frame_index,reader.idx),receipt)
            self.assertTrue(not reader.buf and not reader.hold and reader.dense is None and reader.blank is None)
            self.assertTrue(all(ref() is None for ref in refs))
            with self.assertRaises(RuntimeError):reader.get(0.,False)
            with self.assertRaises(RuntimeError):reader.frame(0)

    def test_decoder_close_failure_still_retires_pixel_storage(self):
        import numpy as np
        import editor_ai as e
        from unittest.mock import patch,Mock
        gen=Mock();gen.close.side_effect=OSError('decoder close failure')
        with patch.object(e,'ffmpeg_frames',return_value=gen):
            reader=e.ShotReader('fixture',128,72,0.,1.,30)
            reader.buf[0]=np.zeros((72,128,3),np.uint8)
            with self.assertRaises(OSError):reader.close()
            self.assertTrue(reader.closed and reader.ended and not reader.buf and reader.blank is None)
            reader.close();gen.close.assert_called_once()

    def test_actual_landscape_render_card_after_retired_reader_same_pixels_and_clocks(self):
        import subprocess
        import editor_ai as e
        from unittest.mock import patch
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d,patch.multiple(e,W=192,H=108,FPS=30):
            root=Path(d);src=root/'visual.mp4'
            subprocess.run([e.FFMPEG,'-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=192x108:r=30:d=3',
                            '-an','-threads','1','-c:v','libx264',str(src)],check=True)
            info=e.media_info(str(src));self.assertFalse(info['has_audio'])
            reader_type=e.ShotReader;popen=e.subprocess.Popen
            def experiment(old):
                clocks=[];receipts=[];readers=[]
                class Reader(reader_type):
                    def __init__(self,*a,**kw):
                        super().__init__(*a,**kw);readers.append(self)
                    def get(self,tau,smooth,blur=0.):
                        result=super().get(tau,smooth,blur)
                        clocks.append((float(tau),self.sample_time,float(blur)))
                        return result
                    def close(self):
                        if old:self.gen.close() # exact earlier behavior
                        else:super().close()
                        receipts.append((len(self.buf),self.blank is None,self.sample_time))
                def visual_mux(cmd,*a,**kw):
                    cmd=list(cmd)
                    if '-map' in cmd and '1:a' in cmd:
                        i=cmd.index('-i',cmd.index('-i')+1);del cmd[i:i+2]
                        for flag,value in (('-map','1:a'),('-c:a','copy')):
                            i=next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,value]);del cmd[i:i+2]
                        cmd.insert(-1,'-an')
                    return popen(cmd,*a,**kw)
                plan=[e.shot(0,0.,1.2,t0=0.,speed=.91,zoom='static',look='none',no_track=True),
                      e.shot(0,1.3,.4,t0=1.2,card=True,look='none',no_track=True)]
                style=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,grain=0.,loop=True,glow=0.)
                out=root/('legacy.mp4' if old else 'revised.mp4')
                with patch.object(e,'master_audio',return_value='no-audio'),patch.object(e,'pick_encoder',return_value='libx264'),\
                     patch.object(e,'ShotReader',Reader),patch.object(e.subprocess,'Popen',side_effect=visual_mux),\
                     patch.object(e,'rife_dense',return_value=None):
                    e.render(plan,[str(src)],[info],root,None,None,out,style,'crop',None,None)
                pixels=subprocess.check_output([e.FFMPEG,'-v','error','-nostdin','-i',str(out),'-an',
                                               '-pix_fmt','bgr24','-f','rawvideo','-'],timeout=60)
                self.assertEqual(len(readers),1)
                self.assertEqual(len(pixels),48*192*108*3)
                self.assertFalse(e.media_info(str(out))['has_audio'])
                return pixels,clocks,receipts
            old=experiment(True);new=experiment(False)
            self.assertEqual(old[:2],new[:2]);self.assertEqual(len(old[1]),36)
            self.assertEqual(old[2][0][0],24);self.assertFalse(old[2][0][1])
            self.assertEqual(new[2][0][0],0);self.assertTrue(new[2][0][1])
            self.assertEqual(old[2][0][2],new[2][0][2])
