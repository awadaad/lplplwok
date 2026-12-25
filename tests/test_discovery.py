"""Discovery is NOT evidence of editing technique. All counts/IDs are fictitious."""
from contextlib import ExitStack, closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from studio import discovery as d

NOW=1798156800
ROOT=Path(__file__).resolve().parents[1]


def sample(i=0, **changes):
    vid=f"v{i:010d}"
    return dict(dict(kind="creator_supplied",id=vid,url=d._url(vid),
        title=f"Example {i}",channel_id="UC"+f"{i:022d}",creator=f"Example creator {i}",
        genre="cars",subject="showreel",cohort="all",views=100,likes=None,
        provenance="https://example.org/catalog/grant",observed_at=d._iso(NOW)),**changes)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now=NOW
        self.catalog=d.Catalog(self.temp.name,lambda:self.now)
        self.addCleanup(self.catalog.close)

    def test_scale_dedupe_and_genre_separation(self):
        genres=list(d.GENRES)
        result=self.catalog.import_records(sample(i,genre=genres[i%len(genres)]) for i in range(5000))
        self.assertEqual(result,dict(accepted_rows=5000,rejected_rows=0))
        self.assertEqual(self.catalog.db.execute("SELECT COUNT(*) FROM video").fetchone()[0],5000)
        self.catalog.import_records([sample(0,genre="cars",subject="other")])
        self.assertEqual(self.catalog.db.execute("SELECT COUNT(*) FROM video").fetchone()[0],5000)
        rows=self.catalog.report("cars",subject="showreel")["candidates"]
        self.assertEqual(len(rows),20)
        self.assertTrue(all(x["match"]=="subject" for x in rows))
        self.assertTrue(all(int(x["id"][1:])%len(genres)==genres.index("cars") for x in rows))
        rows=self.catalog.report("rap",subject="new public request")["candidates"]
        self.assertTrue(rows)
        self.assertTrue(all(x["match"]=="bucket" for x in rows))
        self.assertFalse(any("profile" in x or "score" in x for x in rows))

    def test_permission_and_counter_validation(self):
        rows=[sample(0,views=None,likes="0"),sample(1,kind="youtube_data_api"),
              sample(2,views=True),sample(3,likes="-1"),sample(4,views="32k"),
              sample(5,url="https://example.org/video"),sample(6,id="../evil"),
              sample(7,provenance="http://example.org"),sample(8,provenance="https://example.org/?key=x"),
              sample(9,genre="guessed genre"),sample(10,observed_at=d._iso(NOW+1)),
              sample(11,source_media="not accepted"),sample(12,observed_at="2026-01-01"),
              sample(13,views=2**63),sample(14,kind="scraped"),sample(15,creator="x\ny")]
        self.assertEqual(self.catalog.import_records(rows),dict(accepted_rows=1,rejected_rows=len(rows)-1))
        row=self.catalog.report("cars")["candidates"][0]
        self.assertIsNone(row["views"])
        self.assertEqual(row["likes"],0)
        self.assertEqual(row["expires_at"],d._iso(NOW+d.TTL))

    def test_observations_expiry_and_stale_upserts(self):
        self.catalog.import_records([sample(views=111)])
        self.catalog.import_records([sample(views=500,observed_at=d._iso(NOW-1))])
        self.assertEqual(self.catalog.report("cars")["candidates"][0]["views"],111)
        self.now+=d.TTL-1
        self.catalog.import_records([sample(views=123,genre="rap",observed_at=d._iso(self.now))])
        self.now+=1
        self.assertEqual(self.catalog.report("cars")["candidates"],[])
        self.assertEqual(self.catalog.report("rap")["candidates"][0]["views"],123)
        self.assertEqual(self.catalog.db.execute("SELECT COUNT(*) FROM hit").fetchone()[0],1)
        self.now+=d.TTL
        self.assertEqual(self.catalog.report("rap")["candidates"],[])
        self.assertEqual(self.catalog.db.execute("SELECT COUNT(*) FROM video").fetchone()[0],0)

    def test_same_id_once_per_page_cohorts_and_creator_diversity(self):
        rows=[sample(i,channel_id=sample()["channel_id"]) for i in range(4)]
        self.catalog.import_records(rows+[sample(0,subject="different"),sample(10,cohort="week")])
        self.assertEqual(len(self.catalog.report("cars")["candidates"]),2)
        self.assertEqual(self.catalog.report("cars",cohort="week")["candidates"][0]["id"],sample(10)["id"])

    def test_canonical_identity_does_not_replace_scope_provenance(self):
        old=sample(provenance="https://example.org/catalog/first")
        self.catalog.import_records([old])
        self.now+=10
        new=sample(provenance="https://example.org/catalog/newer",genre="rap",
                   observed_at=d._iso(self.now))
        self.catalog.import_records([new])
        row=self.catalog.report("cars")["candidates"][0]
        self.assertEqual(row["provenance"],new["provenance"])
        self.assertEqual(row["bucket_provenance"],old["provenance"])
        self.assertEqual(row["bucket_observed_at"],old["observed_at"])

    def test_reject_large_batch_atomically(self):
        with self.assertRaises(ValueError):
            self.catalog.import_records(sample(i) for i in range(5001))
        self.assertFalse(self.catalog.report("cars")["candidates"])

    def test_unrelated_db_untouched(self):
        with tempfile.TemporaryDirectory() as root:
            with closing(sqlite3.connect(Path(root)/"discovery_index.sqlite3")) as db:
                db.execute("CREATE TABLE unrelated(x)")
                db.commit()
            with self.assertRaises(ValueError):
                d.Catalog(root)
            with closing(sqlite3.connect(Path(root)/"discovery_index.sqlite3")) as db:
                self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(),[("unrelated",)])

    def test_freshness_checked_on_reopen(self):
        with tempfile.TemporaryDirectory() as root:
            with d.Catalog(root,lambda:NOW) as c:
                c.import_records([sample()])
            with d.Catalog(root,lambda:NOW+d.TTL) as c:
                self.assertEqual(c.db.execute("SELECT COUNT(*) FROM hit").fetchone()[0],0)

    def test_cli_import_and_list_offline(self):
        row=sample(observed_at=datetime.now(timezone.utc).isoformat())
        p=Path(self.temp.name)/"permissioned.jsonl"
        p.write_text(json.dumps(row)+"\n",encoding="utf-8")
        cmd=[sys.executable,"-m","studio.discovery"]
        def run(*args):
            return json.loads(subprocess.check_output(cmd+list(args),cwd=ROOT,text=True))
        self.assertEqual(run("import","--data-dir",self.temp.name,"--file",str(p))["accepted_rows"],1)
        out=run("list","--data-dir",self.temp.name,"--genre","cars")
        self.assertEqual(out["evidence"],"discovery_only")
        self.assertEqual(out["candidates"][0]["id"],row["id"])

    def test_metadata_cannot_change_existing_reference_db_or_style(self):
        import editor_ai as e
        from studio import references
        with tempfile.TemporaryDirectory() as cache, ExitStack() as stack:
            stack.enter_context(mock.patch.object(e,"CACHE",Path(cache)))
            stack.enter_context(mock.patch.object(e,"_search",return_value=[]))
            for fn in ("_stream_reference_visual","measure_clip","ai_json"):
                stack.enter_context(mock.patch.object(e,fn,side_effect=AssertionError(fn)))
            stack.enter_context(mock.patch.object(socket,"create_connection",side_effect=AssertionError("network")))
            stack.enter_context(mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(Path(cache)/"absent")}))
            self.assertEqual(e.bootstrap_reference_knowledge(),68)
            seed=ROOT/"studio/reference_seed.json"
            before=hashlib.sha256(seed.read_bytes()).digest()
            def get():
                result=e.find_inspiration("football penalty",Path(cache),None,topic="football",deep=0)
                return result["watched"],e.reference_style(dict(shot=2.,palette="mono",hits=.4),result)
            a=get()
            self.assertEqual(a[0],0)
            with d.Catalog(cache,lambda:NOW) as catalog:
                catalog.import_records([sample(genre="football",subject="football penalty",views=8000000)])
                self.assertEqual(len(catalog.report("football")["candidates"]),1)
            self.assertEqual(a,get())
            with references.Index(Path(cache)/"reference_index.sqlite3") as idx:
                self.assertEqual(idx.stats(),dict(indexed=68,measured=68))
            self.assertEqual(before,hashlib.sha256(seed.read_bytes()).digest())


class OfficialMetadataTests(unittest.TestCase):
    def test_official_pages_only_filtered_verified_public_and_unpersisted(self):
        ids=[sample(i)["id"] for i in range(5)]
        def detail(i,privacy="public",dur="PT47S",counts=None):
            return {"id":ids[i],"snippet":dict(title="Example",channelId=sample(i)["channel_id"],
                    channelTitle="Creator",publishedAt=d._iso(NOW-86400)),
                    "statistics":counts or {},"status":{"privacyStatus":privacy},
                    "contentDetails":{"duration":dur}}
        call=mock.Mock(side_effect=[
            [{"id":{"videoId":x}} for x in [*ids,ids[0],"bad"]],
            [detail(4,counts={"likeCount":"N/A"}),detail(3,dur="PT4M"),detail(2,"private"),
             detail(1,counts={"viewCount":"0"}),detail(0)]])
        with mock.patch.object(d,"_get",call),mock.patch.object(sqlite3,"connect",side_effect=AssertionError):
            result=d.youtube_page("cars","BMW","month",key="test",clock=lambda:NOW)
        self.assertEqual([x["id"] for x in result["candidates"]],ids[:2])
        self.assertIsNone(result["candidates"][0]["views"])
        self.assertEqual(result["candidates"][1]["views"],0)
        self.assertEqual([c.args[0] for c in call.call_args_list],["search","videos"])
        self.assertEqual(call.call_args_list[0].args[1]["order"],"viewCount")
        self.assertIn("publishedAfter",call.call_args_list[0].args[1])
        self.assertNotIn("key",call.call_args_list[0].args[1])
        self.assertEqual(call.call_args_list[1].args[1]["id"],",".join(ids))

    def test_no_default_api_key_no_fallback_or_private_fields(self):
        with mock.patch.object(d,"_get",side_effect=RuntimeError("quota unavailable")) as fetch:
            with self.assertRaises(ValueError):
                d.youtube_page("cars",key=None)
            fetch.assert_not_called()
            with self.assertRaises(RuntimeError):
                d.youtube_page("cars",key="test")
            self.assertEqual(fetch.call_count,1)
        conn=mock.MagicMock()
        conn.getresponse.return_value.status=302
        with mock.patch.object(d.http.client,"HTTPSConnection",return_value=conn) as connection:
            with self.assertRaises(RuntimeError):
                d._get("search",{"part":"snippet"},"fictional")
            connection.assert_called_once_with("www.googleapis.com",timeout=12)
            self.assertEqual(conn.request.call_args.args[1],"/youtube/v3/search?part=snippet")
            self.assertNotIn("fictional",conn.request.call_args.args[1])
            self.assertEqual(conn.request.call_count,1)
            conn.close.assert_called_once()


class FootageThumbnailDiversityTests(unittest.TestCase):
    """A shared promotional cover is not evidence that the underlying shots match."""

    @staticmethod
    def candidate(vid, thumb, rating, channel, **extra):
        return dict(id=vid, title=f"Distinct public-source candidate {vid}",
                    dhash=thumb, R=rating, Q=.9, cls="highly relevant",
                    channel=channel, official=False, why=["subject in title"],
                    qwhy=["1080p"], **extra)

    def test_exact_shared_cover_is_not_a_hard_duplicate(self):
        import numpy as np
        import editor_ai as e
        cover = np.tile(np.arange(72, dtype=np.uint8)[None, :, None], (72, 1, 3))
        shared = e._dhash(cover)
        # Two different video IDs/channels using the same authored cover.
        a = self.candidate("id-a", shared, .95, "creator a")
        b = self.candidate("id-b", shared, .9, "creator b")
        picks = e.choose_candidates([a, b], 2, True)
        self.assertEqual([x["id"] for x in picks], ["id-a", "id-b"])
        self.assertNotIn("re-upload", b.get("skip_why", ""))

    def test_prefer_distinct_covers_before_using_deferred_candidates(self):
        import editor_ai as e
        a = self.candidate("id-a", 0, .99, "a")
        b = self.candidate("id-b", 1, .98, "b")
        c = self.candidate("id-c", (1 << 64)-1, .90, "c")
        self.assertEqual([x["id"] for x in e.choose_candidates([a,b,c], 2, True)],
                         ["id-a", "id-c"])
        self.assertEqual([x["id"] for x in e.choose_candidates([a,b,c], 3, True)],
                         ["id-a", "id-c", "id-b"])
        self.assertNotIn("re-upload", b.get("skip_why", ""))

    def test_exact_video_identity_and_channel_quality_guards_preserved(self):
        import editor_ai as e
        a = self.candidate("same-id", 0, .99, "first")
        duplicate = self.candidate("same-id", (1 << 64)-1, .97, "another")
        b = self.candidate("id-b", 0, .96, "first")
        c = self.candidate("id-c", 0, .95, "first")
        bad = self.candidate("id-bad", (1 << 64)-1, .98, "bad")
        bad["Q"] = .1
        picks = e.choose_candidates([a,duplicate,b,c,bad], 8, True)
        self.assertEqual([x["id"] for x in picks], ["same-id","id-b"])

    def test_uncertain_fill_policy_and_relevance_tiers_stay_intact(self):
        import editor_ai as e
        high = [self.candidate(f"high-{i}", 1 << (i*8), .9, str(i)) for i in range(4)]
        unknown = self.candidate("uncertain", (1 << 64)-1, .3, "other")
        unknown["cls"] = "uncertain"
        with mock.patch.object(e,"UNCERTAIN_MODE","fill"):
            self.assertEqual({x["id"] for x in e.choose_candidates(high+[unknown], 8, True)},
                             {x["id"] for x in high})
        with mock.patch.object(e,"UNCERTAIN_MODE","skip"):
            self.assertEqual(e.choose_candidates([unknown], 8, False), [])
