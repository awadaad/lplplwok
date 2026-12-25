"""Offline verified scoped modern animation evidence, not a full-work prior."""
import json,re,unittest
from pathlib import Path
from studio.curated_references import pace_evidence
ROOT=Path(__file__).resolve().parents[1]

class SpriteScopedEvidence(unittest.TestCase):
    def test_scoped_exact_distinct_picture_sources(self):
        r=json.loads((ROOT/'evaluation/sprite_fright_scoped_evidence.json').read_text('utf-8'))
        seed=json.loads((ROOT/'studio/reference_seed.json').read_text('utf-8'))['records']
        earlier=json.loads((ROOT/'evaluation/dash_picture_extract_evidence.json').read_text('utf-8'))['sources']
        self.assertEqual(len(seed),68);self.assertEqual(len(earlier),3)
        titles={x['payload']['title'].casefold() for x in seed}|{x['title'].casefold() for x in earlier}
        self.assertNotIn(r['source']['title'].casefold(),titles)
        self.assertEqual(r['source']['cohort'],'blender-open-film-projects')
        self.assertEqual(r['source']['scope'],[[120,132],[312,324],[498,510]])
        self.assertEqual(r['source']['segment_pairs'],[[21,22],[53,54],[84,85]])
        self.assertEqual(r['source']['representation'],'f2-v1-x3')
        self.assertEqual(r['mpd']['sha256'],r['source']['manifest_sha256'])
        self.assertEqual(r['init']['handler'],'vide')
        self.assertEqual(r['init']['track'],1)
        self.assertTrue(r['advisory_only'])
        self.assertIsNone(r['full_source_sha256']);self.assertIsNone(r['model'])
        self.assertEqual(r['audio_requests'],0)
        self.assertFalse(r['raw_media_remaining']);self.assertFalse(r['contact_sheet_remaining'])
        self.assertEqual(r['network']['picture_segments'],6)
        self.assertEqual(r['network']['bytes'],3315594);self.assertLess(r['network']['bytes'],24*1024*1024)
        digests={r['mpd']['sha256'],r['init']['sha256']}
        actual=set()
        for p,scope,nums in zip(r['parts'],r['source']['scope'],r['source']['segment_pairs']):
            self.assertEqual(p['scope'],scope);self.assertEqual(p['numeric']['dur'],12)
            self.assertEqual([s['codec_type'] for s in p['ffprobe']['streams']],['video'])
            self.assertEqual(p['ffprobe']['streams'][0]['codec_name'],'h264')
            self.assertEqual(len(p['segments']),2)
            for s,n in zip(p['segments'],nums):
                self.assertIn(f'dash-segment-{n}-f2-v1-x3.m4s',s['url'])
                self.assertTrue(s['verified_picture_only_before_mdat'])
                self.assertEqual(s['moof']['track'],r['init']['track'])
                self.assertEqual(s['moof']['samples'],144)
                self.assertAlmostEqual(s['moof']['decode_start']/r['init']['timescale'],(n-1)*6)
                self.assertNotIn(s['sha256'],digests);digests.add(s['sha256'])
                self.assertRegex(s['sha256'],r'^[a-f0-9]{64}$')
            actual.update(p['contact_times'])
        self.assertEqual(len(digests),8)
        ev=pace_evidence([p['numeric'] for p in r['parts']])
        self.assertEqual(ev['cuts'],1);self.assertEqual(ev['pace_shots'],0)
        self.assertEqual(ev['pace_coverage'],0)
        self.assertNotIn('shot',ev);self.assertNotIn('shot',r['scoped_summary'])
        for pair in r['manual_review']['relations']:
            self.assertTrue(set(pair['times'])<=actual)
        self.assertEqual(len(r['manual_review']['relations']),6)
