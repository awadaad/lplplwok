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


class SocialDiscoveryControls(unittest.TestCase):
    """Fictitious creator records, inert local bytes and mocked provider/proof."""
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root=self.home/d.SOCIAL_ROOT_NAME;self.root.mkdir()
        (self.root/"assets").mkdir()
        self.now=NOW
        self.tik="https://www.tiktok.com/@fixture/video/1234567890123456789"
        self.ig="https://www.instagram.com/reel/FixtureCode/"
        self.yt="https://www.youtube.com/watch?v=fixtureID12"

    def row(self,url=None,**extra):
        return dict(dict(kind="creator_supplied",url=url or self.ig,title="Ava Star on stage",
                    creator="Fictional creator",genre="rap",subject="Ava Star",
                    provenance="https://example.org/metadata-grant",observed_at=d._iso(self.now)),**extra)

    def grant(self,filename="picture.mp4",raw=b"inert file, not media",**extra):
        return dict(dict(filename=filename,sha256=hashlib.sha256(raw).hexdigest(),
                    duration=8.,scope="visual-edit",rights_provenance="https://example.org/visual-grant",
                    reviewed_at=d._iso(self.now),expires_at=d._iso(self.now+60),
                    video_only=True,reviewed_by_owner=True),**extra)

    def save(self,rows):
        (self.root/"catalog.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows),encoding="utf-8")

    def get(self,subject="Ava Star",genre="rap"):
        return d.social_catalog(self.root,subject,genre,clock=lambda:self.now)

    def test_platform_namespaced_identity_and_no_resolution(self):
        self.assertEqual(d.social_identity(self.ig)["key"],"instagram:FixtureCode")
        self.assertEqual(d.social_identity(self.ig.replace("/reel/","/p/")+"?utm_source=x")["key"],
                         "instagram:FixtureCode")
        self.assertEqual(d.social_identity(self.tik)["key"],"tiktok:1234567890123456789")
        self.assertEqual(d.social_identity(self.yt)["source_id"],"fixtureID12")
        self.assertEqual(d.social_identity("https://youtu.be/fixtureID12?x=y")["key"],"youtube:fixtureID12")
        self.assertNotEqual(d.social_identity(self.ig)["key"],d.social_identity(self.ig.replace("FixtureCode","fixtureID12"))["key"])
        for x in ("http://instagram.com/reel/FixtureCode/","https://instagram.com.evil.test/reel/FixtureCode/",
                  "https://u@instagram.com/reel/FixtureCode/","https://instagram.com:443/reel/FixtureCode/",
                  "https://www.instagram.com/explore/tags/rap/","https://vm.tiktok.com/short/",
                  "https://www.tiktok.com/@fixture","https://tiktok.com/@fixture/video/invalid",
                  "https://www.youtube.com/watch?v=fixtureID12&v=aaaaaaaaaaa"):
            self.assertIsNone(d.social_identity(x),x)

    def test_subject_first_diversity_dedupe_and_scope_no_measured_count(self):
        self.save([self.row(self.ig),self.row(self.ig.replace("/reel/","/p/")),self.row(self.tik),
                   self.row(self.yt),self.row("https://www.instagram.com/reel/OtherCode/",
                    title="Other singer",subject="Other singer",genre="rap"),
                   self.row("https://www.instagram.com/reel/NotRelevant/",title="Other car",subject="Other car",genre="cars")])
        r=self.get()
        self.assertEqual(r["status"],"ready")
        self.assertEqual([x["platform"] for x in r["rows"][:3]],list(d.SOCIAL_PLATFORMS))
        self.assertEqual(len(r["rows"]),4)
        self.assertEqual(r["rows"][-1]["match"],"genre")
        public=d.social_public_report(r,dict(status="not-configured",rows=[]))
        self.assertEqual(public["measured_references_added"],0)
        self.assertEqual(public["metadata_only"],4)
        self.assertFalse(any("visual_grant" in x or "score" in x for x in public["candidates"]))

    def test_grant_scope_freshness_conflict_and_no_catalog_overwrite(self):
        good=self.grant()
        self.save([self.row(self.ig,visual_grant=good),
                   self.row(self.ig.replace("/reel/","/p/"),subject="Different subject",genre="cars",visual_grant=self.grant(filename="other.mp4")),
                   self.row(self.tik,visual_grant=self.grant(scope="visual-analysis")),
                   self.row(self.yt,visual_grant=self.grant(expires_at=d._iso(self.now))),
                   self.row("https://www.instagram.com/reel/OldCode/",observed_at=d._iso(self.now-d.TTL)),
                   self.row("https://www.instagram.com/reel/Unapproved/",visual_grant=self.grant(reviewed_by_owner=False))])
        raw=(self.root/"catalog.jsonl").read_bytes()
        r=self.get()
        rows={x["key"]:x for x in r["rows"]}
        self.assertEqual(r["conflicts"],1)
        self.assertIsNone(rows["instagram:FixtureCode"]["visual_grant"])
        self.assertIsNone(rows["youtube:fixtureID12"]["visual_grant"])
        self.assertEqual(rows["tiktok:1234567890123456789"]["visual_grant"]["scope"],"visual-analysis")
        self.assertIsNone(rows["instagram:Unapproved"]["visual_grant"])
        self.assertEqual(r["invalid"],1)
        self.assertEqual((self.root/"catalog.jsonl").read_bytes(),raw)

    def test_asset_path_exact_grant_and_traversal_rejected(self):
        g=self.grant()
        local=self.root/"assets"/"picture.mp4";local.write_bytes(b"inert file, not media")
        self.assertEqual(d.social_asset_path(self.root,g),local.resolve())
        for name in ("../picture.mp4","/tmp/picture.mp4","scheme:picture.mp4","https://example.test/x.mp4","missing.mp4"):
            self.assertIsNone(d.social_asset_path(self.root,dict(g,filename=name)))
        self.save([self.row(visual_grant=g),self.row(self.tik,visual_grant=self.grant(sha256="0"*64))])
        self.assertEqual(d.social_asset_grants(self.root,self.get(),local),[])

    def test_configured_web_only_exact_allowlisted_public_subject(self):
        env={"EDITOR_SOCIAL_WEB_ENABLE":"1","EDITOR_SOCIAL_WEB_KEY":"fictional-key",
             "EDITOR_SOCIAL_PUBLIC_SUBJECTS":json.dumps(["Ava Star"])}
        results={"results":[{"url":self.ig,"title":"Public edit","content":"not retained","score":.9,
                              "raw_content":"forbidden","images":["forbidden"]},
                             {"url":self.ig.replace("/reel/","/p/"),"title":"same"},
                             {"url":self.tik,"title":"Public stage clip"},
                             {"url":self.yt,"title":"filtered by adapter"},
                             {"url":"https://instagram.com.evil.test/reel/FixtureCode/","title":"bad"}]}
        with mock.patch.object(d,"_tavily_post",return_value=results) as post:
            self.assertEqual(d.configured_social_web("Ava Star","rap",environ={})["status"],"not-configured")
            self.assertEqual(d.configured_social_web("Private prompt","rap",environ=env)["status"],"public-subject-not-authorized")
            post.assert_not_called()
            r=d.configured_social_web("ava star","rap",environ=env)
        payload,key,timeout=post.call_args.args
        self.assertEqual(key,"fictional-key")
        self.assertIn("ava star",payload["query"])
        self.assertNotIn(key,payload["query"])
        self.assertEqual(payload["include_domains"],["tiktok.com","instagram.com"])
        self.assertEqual(payload["include_domains_mode"],"restrict")
        for k in ("include_answer","include_raw_content","include_images","include_image_descriptions","auto_parameters"):
            self.assertFalse(payload[k])
        self.assertEqual(r["status"],"ready")
        self.assertEqual(len(r["rows"]),2)
        self.assertTrue(all(x["source"]=="public-web-index" for x in r["rows"]))
        self.assertFalse(any("content" in x or "score" in x or "visual_grant" in x for x in r["rows"]))

    def test_http_endpoint_fail_closed_no_redirect_or_fallback(self):
        conn=mock.MagicMock();conn.getresponse.return_value.status=403
        with mock.patch.object(d.http.client,"HTTPSConnection",return_value=conn) as connection:
            env={"EDITOR_SOCIAL_WEB_ENABLE":"1","EDITOR_SOCIAL_WEB_KEY":"fictional-key",
                 "EDITOR_SOCIAL_PUBLIC_SUBJECTS":'["Ava Star"]'}
            r=d.configured_social_web("Ava Star","rap",environ=env)
        self.assertEqual(r,dict(status="unavailable",rows=[]))
        connection.assert_called_once_with("api.tavily.com",timeout=12)
        self.assertEqual(conn.request.call_args.args,("POST","/search"))
        self.assertEqual(conn.request.call_args.kwargs["headers"]["Authorization"],"Bearer fictional-key")
        self.assertNotIn(b"fictional-key",conn.request.call_args.kwargs["body"])
        conn.close.assert_called_once()

    def test_actual_local_route_requires_scope_and_exact_bytes_no_media_or_provider_fetch(self):
        import editor_ai as e
        good=b"inert file, not media";p=self.root/"assets"/"picture.mp4";p.write_bytes(good)
        bad=self.root/"assets"/"changed.mp4";bad.write_bytes(b"changed")
        self.save([self.row(visual_grant=self.grant()),self.row(self.tik),
                   self.row(self.yt,visual_grant=self.grant(filename="changed.mp4")),
                   self.row("https://www.instagram.com/reel/AnalysisOnly/",visual_grant=self.grant(scope="visual-analysis"))])
        original=d.social_catalog
        def exact(*a,**k):return original(*a,clock=lambda:self.now,**k)
        def proof(path,span):
            return (span,*e._remote_clip_fingerprint(path))
        notes=[]
        with mock.patch.object(e,"LIBRARY_DIR",self.home),mock.patch.object(d,"social_catalog",side_effect=exact),\
             mock.patch.object(d,"configured_social_web",return_value=dict(status="not-configured",rows=[])),\
             mock.patch.object(e,"_remote_clip_proof",side_effect=proof) as verify,\
             mock.patch.object(e,"_download_moments",side_effect=AssertionError),\
             mock.patch.object(e,"sh",side_effect=AssertionError):
            out,status=e._social_acquisition_sources("Ava Star","rap",notes.append,None,8)
        self.assertEqual(len(out),1)
        self.assertEqual(Path(out[0][0]),p.resolve())
        self.assertEqual(out[0][1]["vid"],"instagram:FixtureCode")
        self.assertEqual(out[0][1]["sha256"],hashlib.sha256(good).hexdigest())
        self.assertNotIn("acquisition_review",out[0][1])
        self.assertFalse(out[0][1]["official"])
        self.assertEqual(status["metadata_leads"],4)
        self.assertEqual(status["local_picture_candidates"],1)
        verify.assert_called_once_with(p.resolve(),8.)
        self.assertIn("No social media downloaded",notes[0])

    def test_gather_keeps_permissioned_local_candidate_when_youtube_unavailable(self):
        import editor_ai as e
        path=self.root/"assets"/"picture.mp4";path.write_bytes(b"inert file, not media")
        self.save([self.row(visual_grant=self.grant())])
        original=d.social_catalog
        notes=[]
        with mock.patch.object(e,"LIBRARY_DIR",self.home),\
             mock.patch.object(d,"social_catalog",side_effect=lambda *a,**k:original(*a,clock=lambda:self.now,**k)),\
             mock.patch.object(d,"configured_social_web",return_value=dict(status="not-configured",rows=[])),\
             mock.patch.object(e,"_remote_clip_proof",side_effect=lambda p,span:(span,*e._remote_clip_fingerprint(p))),\
             mock.patch.object(e,"acquisition_subject_context",return_value=dict(facts=[("WORK","rapper")],aliases=[])),\
             mock.patch.object(e,"_search",return_value=[]),mock.patch.object(e,"_ytdlp",return_value=["mock"]),\
             mock.patch.object(e,"sh",return_value=mock.Mock(stdout=b"{}")),mock.patch.object(e,"person_locale",return_value={}),\
             mock.patch.object(e,"wikidata_is_human",return_value=True),mock.patch.object(e,"reference_identity",return_value=None),\
             mock.patch.object(e,"review_acquired_footage",return_value=[]) as review,\
             mock.patch.object(e,"_download_moments",side_effect=AssertionError):
            outcome={}
            rows=e.gather_footage("Ava Star",self.home/"work",lambda t,*a,**k:notes.append(t),outcome=outcome)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][1]["vid"],"instagram:FixtureCode")
        review.assert_called_once()
        self.assertIn("verified coverage incomplete/unavailable",outcome["coverage_summary"])
        self.assertEqual(outcome["social_discovery"]["local_picture_candidates"],1)

    def test_changed_catalog_asset_rejected_at_render_before_metadata_even_remake(self):
        import editor_ai as e
        path=self.root/"assets"/"picture.mp4";path.write_bytes(b"changed")
        self.save([self.row(visual_grant=self.grant())])
        original=d.social_catalog
        with mock.patch.object(e,"LIBRARY_DIR",self.home),\
             mock.patch.object(d,"social_catalog",side_effect=lambda *a,**k:original(*a,clock=lambda:self.now,**k)),\
             mock.patch.object(e,"source_metadata",side_effect=AssertionError) as probe:
            with self.assertRaises(e.UserError):
                e.render_candidate([str(path)],{},None,self.home/"render")
        probe.assert_not_called()

    def test_central_cee_failure_shape_metadata_only_without_actual_watched_or_identity(self):
        # The reported user job had 127 metadata records, zero watched. This
        # synthetic shape does not reconstruct or judge their original footage.
        import editor_ai as e
        rows=[self.row(f"https://www.instagram.com/reel/Fixture{i:06d}/",
                       subject="Central Cee",title=f"Central Cee stage lead {i}") for i in range(127)]
        self.save(rows)
        seed=ROOT/"studio/reference_seed.json";before=hashlib.sha256(seed.read_bytes()).digest()
        original=d.social_catalog
        with mock.patch.object(e,"LIBRARY_DIR",self.home),\
             mock.patch.object(d,"social_catalog",side_effect=lambda *a,**k:original(*a,clock=lambda:self.now,**k)),\
             mock.patch.object(d,"configured_social_web",return_value=dict(status="not-configured",rows=[])),\
             mock.patch.object(e,"_remote_clip_proof",side_effect=AssertionError),\
             mock.patch.object(e,"_download_moments",side_effect=AssertionError),\
             mock.patch.object(e,"sh",side_effect=AssertionError):
            pictures,status=e._social_acquisition_sources("Central Cee","rap",None,None,24)
        self.assertEqual(pictures,[])
        self.assertEqual(status["metadata_leads"],127)
        self.assertEqual(status["local_picture_candidates"],0)
        report=d.social_public_report(self.get("Central Cee"),dict(status="not-configured",rows=[]))
        self.assertEqual(report["analyzed_picture_count"],0)
        self.assertEqual(report["measured_references_added"],0)
        self.assertEqual(hashlib.sha256(seed.read_bytes()).digest(),before)

    def test_same_song_provider_requires_exact_allowlisted_label_and_remains_metadata_only(self):
        track=dict(label="Fixture artist - Fixture song",artist="Fixture artist",title="Fixture song",version="Original")
        env={"EDITOR_SOCIAL_WEB_ENABLE":"1","EDITOR_SOCIAL_WEB_KEY":"fictional-key",
             "EDITOR_SOCIAL_PUBLIC_SONGS":json.dumps([track])}
        with mock.patch.object(d,"_tavily_post",return_value={"results":[{"url":self.ig,"title":"Edit with claimed song"}]}) as post:
            self.assertEqual(d.configured_social_song_web("Fixture song","rap",environ=env)["status"],"public-song-not-authorized")
            post.assert_not_called()
            web=d.configured_social_song_web(track["label"],"rap",environ=env)
        payload=post.call_args.args[0]
        self.assertIn("Fixture artist Fixture song Original",payload["query"])
        self.assertFalse(payload["include_raw_content"]);self.assertFalse(payload["include_answer"])
        self.assertEqual(web["rows"][0]["match"],"same-song-metadata-only")
        self.save([self.row(song=track)])
        cat=d.social_song_catalog(self.root,track["label"],"rap",clock=lambda:self.now)
        out=d.social_public_report(cat,web)
        self.assertEqual(out["metadata_only"],1)
        self.assertEqual(out["verified_song_associations"],0)
        self.assertEqual(out["measured_references_added"],0)
        self.assertEqual(out["candidates"][0]["track_version"],"Original")
        self.assertFalse(any(k in out["candidates"][0] for k in ("song_offsets","sha256","visual_grant","song_association")))

    def test_exact_recording_association_requires_independent_receipts_not_title(self):
        track=dict(label="Fictional track",artist="Fixture artist",title="Fictional track",version="")
        g=self.grant(scope="visual-analysis")
        def digest(s):return hashlib.sha256(s.encode()).hexdigest()
        a=dict(kind="publisher_exact_edit_timing_record",visual_sha256=g["sha256"],
               recording_sha256=digest("authorized local recording inert fixture"),
               excerpt_sha256=digest("already verified local excerpt inert fixture"),
               timing_record_sha256=digest("independently reviewed timing record inert fixture"),
               sample_rate=48000,start_sample=96000,samples=192000,visual_start_ms=1000,visual_end_ms=5000,
               timing_provenance="https://example.org/publisher-timing-record",
               reviewed_at=d._iso(self.now),expires_at=d._iso(self.now+60))
        self.save([self.row(song=track,visual_grant=g,song_association=a)])
        row=self.get()["rows"][0]
        recording=dict(selection=dict(id=a["recording_sha256"]),sha256=a["excerpt_sha256"],
                       start_sample=a["start_sample"],samples=a["samples"])
        visual=dict(sha256=a["visual_sha256"],video_only_verified=True,source_time_exact=True,
                    timing_record_sha256=a["timing_record_sha256"],timing_record_independently_verified=True,
                    start_ms=a["visual_start_ms"],end_ms=a["visual_end_ms"])
        f=lambda r=recording,v=visual,approved=True:d.exact_song_association(row,r,v,
                                            recording_authorized=approved,clock=lambda:self.now)
        self.assertIsNone(f(approved=False))
        self.assertIsNone(f(r=dict(title=track["title"])))
        self.assertIsNone(f(r=dict(recording,selection=dict(id=digest("other take")))))
        self.assertIsNone(f(r=dict(recording,start_sample=96001)))
        self.assertIsNone(f(r=dict(recording,sha256=digest("other excerpt"))))
        self.assertIsNone(f(v=dict(visual,source_time_exact=False)))
        self.assertIsNone(f(v=dict(visual,timing_record_independently_verified=False)))
        self.assertIsNone(f(v=dict(visual,timing_record_sha256=digest("other timing record"))))
        self.assertIsNone(f(v=dict(visual,sha256=digest("other visual edition"))))
        result=f()
        self.assertEqual(result["status"],"exact-receipt-association")
        self.assertFalse(result["automatic_style_or_offset_prior"])
        self.assertEqual((result["start_sample"],result["samples"]),(96000,192000))
        self.now+=60
        self.assertIsNone(f())
