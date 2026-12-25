"""Offline-only checks that the diagnostic repeats exact production inputs."""
import base64
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

from evaluation import hosted_factual_latency as d

REPO=Path(os.environ["PILOT_REPO"]).resolve()
editor,sf=d.verified_source_modules(REPO)
from studio import factual_constraints as fc

def offline(event,args):
    if event=="socket.connect":raise RuntimeError("Offline test network denied")
sys.addaudithook(offline)

class ExactReplay(unittest.TestCase):
    def test_exact_construction_against_production(self):
        requirements,schema,prompts=d.production_specs(sf)
        self.assertEqual(tuple(requirements.values()),("early pregnancy","the growing belly","the two parents holding their newborn baby"))
        candidates=[]
        # These are deliberate unit-test sentinels, never actual picture or
        # model receipts, not an accepted source/semantic gate.
        for i in range(3):
            raw=b"\xff\xd8"+bytes([i])+b"\xff\xd9"
            sample=fc.Sample(i+1,hashlib.sha256(bytes([i])).hexdigest(),i,i*1000000,hashlib.sha256(raw).hexdigest())
            candidates.append((fc.Card(sample,(1,2,3)),base64.b64encode(raw).decode()))
        captured=[]
        def ask(prompt,images,fmt,validate,timeout):
            if images:
                captured.append((prompt,fmt,images[0]))
                answer={k:{"verdict":"visible","cue":"offline sentinel"} for k in requirements}
            else:answer={"verdict":"complete"}
            self.assertTrue(validate(answer))
            receipt=hashlib.sha256((str(len(captured))+prompt+str(images)).encode()).hexdigest()
            return answer,receipt
        audit={}
        sf.assemble_story(d.BRIEF,tuple(candidates),("loopback",d.TAG,d.PIN),ask,audit)
        self.assertEqual(len(captured),6)
        for i,(prompt,fmt,jpeg) in enumerate(captured):
            self.assertEqual(prompt,prompts[i%2]);self.assertEqual(fmt,schema)
            self.assertEqual(d.payload(editor,prompt,fmt,jpeg),editor._ai_payload(prompt,[jpeg],fmt=fmt,think=False,budget=3000,suffix=""))
    def test_final_only_and_uncertain(self):
        req,_,_=d.production_specs(sf)
        out={k:{"verdict":"uncertain","cue":"not visible"} for k in req}
        reply={"done":True,"done_reason":"stop","message":{"content":json.dumps(out)}}
        self.assertEqual(d.verdict(reply,sf,req),(out,"valid"))
        self.assertEqual(d.verdict(dict(reply,done_reason="length"),sf,req),(None,"incomplete"))
        self.assertEqual(d.verdict({"done":False,"message":reply["message"]},sf,req),(None,"incomplete"))
        bad={k:{"verdict":"contradicted","cue":"not shown"} for k in req}
        self.assertEqual(d.verdict(dict(reply,message={"content":json.dumps(bad)}),sf,req),(None,"invalid_complete"))
    def test_exact_caps_and_unique_samples(self):
        self.assertEqual((d.MAX_REQUEST_SECONDS,d.MAX_TOTAL_SECONDS,d.MAX_REQUESTS),(300,1500,6))
        self.assertEqual(len({(s[0],s[1]) for s in d.SAMPLES}),3)
        self.assertEqual(len({s[-1] for s in d.SAMPLES}),3)
        self.assertEqual(d.SAMPLES[1][3],507)

if __name__=="__main__":unittest.main()
