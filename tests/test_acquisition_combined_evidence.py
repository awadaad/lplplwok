"""Archived actual silent combined smoke integrity, not a fresh media run."""
import hashlib
import json
from pathlib import Path
import unittest


class CombinedAcquisitionEvidence(unittest.TestCase):
    def test_exact_recorded_scope_and_source_bindings(self):
        root=Path(__file__).resolve().parents[1]
        evidence=json.loads((root/'evaluation'/'acquisition_combined_evidence.json').read_bytes())['evidence']
        self.assertIn('synthetic', evidence['scope'])
        self.assertEqual(hashlib.sha256((root/'evaluation'/'acquisition_combined_probe.py').read_bytes()).hexdigest(),evidence['probe_sha256'])
        self.assertEqual(evidence['commits']['adaptive'],'d23e75c58e8cd49d3677e1675e5f7f77378b000d')
        r=evidence['result'];c=r['verified_coverage']
        self.assertEqual((c['seconds'],c['target_seconds'],c['sources'],c['target_sources']),(15.75,12.,3,2))
        self.assertTrue(c['met'])
        self.assertEqual(r['actual_silent_local_files'],5)
        self.assertEqual(len(r['native_transport_calls']),5)
        self.assertEqual(len({x['vid'] for x in r['source_bindings']}),5)
        self.assertTrue(all(not x['has_audio'] and x['decoded_duration']==8. and len(x['sha256'])==64 for x in r['source_bindings']))
        self.assertEqual(len({x['sha256'] for x in r['source_bindings']}),5)
        self.assertEqual([x['windows'] for x in r['receipt_windows'][:2]],[[],[]])
        self.assertEqual([x['windows'] for x in r['receipt_windows'][2:]],[[{'start':1.75,'end':7.}]]*3)
        self.assertIn('Not real-world identity recognition',r['scope'])
