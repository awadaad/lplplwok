"""Offline-only checks for the staged acceptance bootstrap."""
import hashlib
import json
import unittest
from unittest.mock import patch
from pathlib import Path

from evaluation import hosted_instruct_bootstrap as p

class InstructBootstrapTests(unittest.TestCase):
    def test_exact_manifest(self):
        rows=p.validate_manifest(p.MANIFEST)
        self.assertEqual(len(rows),5)
        self.assertEqual(sum(r["size"] for r in rows),6190971795)
        self.assertEqual(hashlib.sha256(p.MANIFEST).hexdigest(),p.PIN)
        with self.assertRaises(ValueError):p.validate_manifest(p.MANIFEST+b"\n")
    def test_preflight_actual_guards(self):
        self.assertGreaterEqual(p.first_disk_need(),p.MODEL_BYTES+3*p.boot.RUNTIME_BYTES+p.boot.DISK_MARGIN)
        with patch.object(p.boot,"mem_available",return_value=10*2**30):
            with self.assertRaises(RuntimeError):p.preflight(Path("."))
    def test_environment_isolation(self):
        env=p.env_for(Path("/tmp/example-review-only"))
        self.assertEqual(env["EDITOR_MODEL_SHA256"],p.PIN)
        self.assertEqual(env["EDITOR_AI_MODEL"],p.TAG)
        self.assertEqual(env["OLLAMA_CONTEXT_LENGTH"],"8192")
        self.assertEqual(env["OLLAMA_NUM_PARALLEL"],"1")
        self.assertEqual(env["OLLAMA_NO_CLOUD"],"1")
        self.assertEqual(env["CUDA_VISIBLE_DEVICES"],"-1")

if __name__=="__main__":unittest.main()
