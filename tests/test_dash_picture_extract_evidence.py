"""Offline validation of scoped official picture-only sample observations."""
import json,re,struct,unittest
from pathlib import Path
from statistics import median
from evaluation import dash_picture_extract_probe as probe
from studio.curated_references import pace_evidence

ROOT=Path(__file__).resolve().parents[1]
def box(tag,payload):return struct.pack('>I',len(payload)+8)+tag+payload
def u32(v):return struct.pack('>I',v)
def fullbox(payload):return bytes(4)+payload

class ScopedPictureEvidence(unittest.TestCase):
    def setUp(self):
        self.raw=json.loads((ROOT/'evaluation/dash_picture_extract_evidence.json').read_text('utf-8'))
    def test_exact_scopes_dedup_and_no_whole_file_claim(self):
        seed=json.loads((ROOT/'studio/reference_seed.json').read_text('utf-8'))['records']
        self.assertEqual(len(seed),68)
        titles={s['payload']['title'].casefold() for s in seed}
        self.assertEqual(len(self.raw['sources']),3)
        self.assertEqual(self.raw['audio_requests'],0)
        self.assertIsNone(self.raw['model'])
        self.assertFalse(self.raw['raw_media_remaining'])
        self.assertFalse(self.raw['contact_sheets_remaining'])
        all_digests=set()
        for row,declared in zip(self.raw['sources'],probe.SOURCES):
            self.assertNotIn(row['title'].casefold(),titles)
            self.assertTrue(row['advisory_only']);self.assertIsNone(row['full_source_sha256'])
            self.assertEqual(row['scope'],self.raw['preregister']['scope_by_key'][row['key']])
            self.assertEqual(row['duration'],declared['duration'])
            self.assertEqual(row['scope'],[[(n-1)*10,n*10] for n in declared['segments']])
            self.assertEqual(row['mpd']['sha256'],declared['manifest_sha256'])
            self.assertEqual(row['init']['handler'],'vide')
            self.assertEqual(row['init']['track'],1)
            self.assertEqual(row['network']['picture_segments'],3)
            self.assertLess(row['network']['bytes'],probe.PER_SOURCE_CAP)
            self.assertEqual(row['scope_limit'], '3 disjoint 10s extracts, no full-work claim, no pace prior; histogram changes are candidate events not verified human cut list.')
            self.assertEqual(len(row['observations']),3)
            for record in [row['mpd'],row['init']]+[o['segment'] for o in row['observations']]:
                self.assertRegex(record['sha256'],r'^[0-9a-f]{64}$')
                self.assertNotIn(record['sha256'],all_digests);all_digests.add(record['sha256'])
                self.assertTrue(record['etag']);self.assertGreater(record['bytes'],0)
                self.assertTrue(record['url'].startswith('https://ftp.itec.aau.at/datasets/DASHDataset2014/'))
            for o,scope in zip(row['observations'],row['scope']):
                self.assertEqual(o['sample_scope'],scope)
                self.assertTrue(o['segment']['verified_picture_only_before_mdat'])
                m=o['segment']['moof']
                self.assertEqual(m['track'],row['init']['track'])
                self.assertEqual(m['samples'],240)
                self.assertAlmostEqual(m['decode_start']/row['init']['timescale'],scope[0],places=2)
                self.assertEqual([x['codec_type'] for x in o['ffprobe']['streams']],['video'])
                self.assertEqual(o['ffprobe']['streams'][0]['codec_name'],'h264')
                self.assertEqual(o['numeric']['dur'],10)
                self.assertTrue(all(scope[0]<=t<scope[1] for t in o['contact_times']))
            parts=[o['numeric'] for o in row['observations']]
            ev=pace_evidence(parts);self.assertNotIn('shot',ev)
            self.assertNotIn('shot',row['scoped_summary'])
            self.assertEqual(row['scoped_summary']['dur'],30)
            self.assertEqual(row['scoped_summary']['cuts'],sum(len(p['_cuts']) for p in parts))
            for k,v in ev.items():self.assertAlmostEqual(v,row['scoped_summary'][k])
            self.assertNotIn('bpm',row['scoped_summary'])
            actual_times={t for o in row['observations'] for t in o['contact_times']}
            for r in row['manual_review']['observed_visual_relations']:
                self.assertEqual(len(r['times']),2)
                self.assertTrue(set(r['times'])<=actual_times)
        self.assertEqual(sum(r['network']['bytes'] for r in self.raw['sources']),6637338)

    def test_track_header_fail_closed_and_no_payload_read(self):
        # Synthetic container metadata only; no media or network.
        tkhd=box(b'tkhd',bytes(12)+u32(1)+bytes(12))
        mdhd=box(b'mdhd',bytes(12)+u32(96)+bytes(12))
        stsd=box(b'stsd',fullbox(u32(1)+u32(8)+b'avc1'))
        minf=box(b'minf',box(b'stbl',stsd))
        def init(handler=b'vide',duplicate=False,extra=b''):
            hdlr=box(b'hdlr',bytes(8)+handler+bytes(8))
            trak=box(b'trak',tkhd+box(b'mdia',mdhd+hdlr+minf))
            return box(b'ftyp',b'isom')+box(b'moov',trak+(trak if duplicate else b''))+extra
        self.assertEqual(probe.init_info(init())['handler'],'vide')
        for bad in [init(b'soun'),init(duplicate=True),init(extra=box(b'mdat',bytes(4)))]:
            with self.assertRaises(ValueError):probe.init_info(bad)
        def frag(track=1,duplicate=False):
            traf=box(b'traf',box(b'tfhd',fullbox(u32(track)))+box(b'tfdt',fullbox(u32(960)))+box(b'trun',fullbox(u32(240))))
            return box(b'moof',traf+(traf if duplicate else b''))
        self.assertEqual(probe.inspect_moof(frag(),1)['samples'],240)
        for bad in [frag(2),frag(duplicate=True)]:
            with self.assertRaises(ValueError):probe.inspect_moof(bad,1)
