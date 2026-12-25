"""Offline preflight and provenance guards; no download or inference."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluation import hosted_story_alternative as p

class HostedGemmaGuards(unittest.TestCase):
    def test_exact_manifest_and_layer_inventory(self):
        rows=p.validate_manifest(p.MANIFEST)
        self.assertEqual(len(rows),5)
        self.assertEqual(sum(r["size"] for r in rows),7151003754)
        self.assertEqual(hashlib.sha256(p.MANIFEST).hexdigest(),p.PIN)
        changed=json.loads(p.MANIFEST);changed["layers"][0]["size"]-=1
        with self.assertRaises(ValueError):p.validate_manifest(json.dumps(changed).encode())
        with self.assertRaises(ValueError):p.validate_manifest(p.MANIFEST+b"\n")

    def test_resource_failure_before_download(self):
        with patch.object(p,"mem_available",return_value=10*2**30):
            with self.assertRaises(RuntimeError):p.resources(Path("."),0)

    def test_hosted_cpu_context_and_residency(self):
        def row(n,vram=0,sha=p.PIN):
            return {"resident_model_after":[{"digest":sha,"context_length":n,"size_vram":vram}]}
        self.assertTrue(p.score_context(row(4096),4096))
        self.assertFalse(p.score_context(row(4096),8192))
        self.assertFalse(p.score_context(row(8192,1),8192))
        self.assertFalse(p.score_context(row(8192,0,"wrong"),8192))
        self.assertFalse(p.score_context({},8192))
        self.assertEqual(p.cpu_options(4096)["num_predict"],192)
        self.assertEqual(p.cpu_options(8192)["num_gpu"],0)

    def test_wall_budget_skips_not_fake_model_reply(self):
        api,ask,records=p.bounded_calls(0)
        try:
            r=p.h.ask(11434,p.TAG,"unused",{"sha256":"frozen"},{})
            self.assertTrue(r["not_attempted"])
            self.assertFalse(r["schema_valid"])
            self.assertIsNone(r["actual_reply"])
            self.assertEqual(len(records),1)
        finally:p.h.api=api;p.h.ask=ask

if __name__=="__main__":unittest.main()
