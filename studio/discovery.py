"""Public metadata discovery only. No raw media, technique profiles or model calls.

The optional YouTube client returns one current result page in provider order
without storing it. The bounded offline index is for independently permissioned
catalogs, not for backfilling scraped pages or caching output from that client.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import http.client
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import parse_qs, urlencode, urlsplit

GENRES = {
    "rap": "rapper artist fan edit", "cars": "cinematic car edit",
    "football": "football fan edit", "basketball": "basketball edit",
    "sports": "sport athlete edit", "gym": "fitness transformation edit",
    "anime": "anime character edit", "cinema": "film TV character edit",
    "fashion": "runway fashion edit", "travel": "cinematic travel edit",
    "story": "emotional story montage", "gaming": "gaming montage",
    "dance": "dance edit", "vfx": "typography visual effects edit",
    "documentary": "short documentary edit", "other": "short film edit",
}
COHORTS = {"week": 7, "month": 30, "year": 365, "all": None}
DAY = 86400
TTL = 30 * DAY
APP_ID = 1162101827
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}\Z")


def _text(x, maxlen, *, empty=False):
    if (not isinstance(x, str) or len(x) > maxlen or (not x.strip() and not empty)
            or any(not c.isprintable() for c in x)):
        raise ValueError("Invalid metadata text")
    return " ".join(x.split())


def _count(x):
    if x is None:
        return None
    if isinstance(x, str) and re.fullmatch(r"[0-9]{1,19}", x):
        x = int(x)
    if type(x) is not int or not 0 <= x < (1 << 63):
        raise ValueError("Invalid raw counter")
    return x


def _scope(genre, subject, cohort):
    if genre not in GENRES or cohort not in COHORTS:
        raise ValueError("Unknown discovery bucket or cohort")
    return genre, _text(subject, 100, empty=True).casefold(), cohort


def _id(x, pat):
    if not isinstance(x, str) or not pat.fullmatch(x):
        raise ValueError("Invalid provider identifier")
    return x


def _url(vid):
    return "https://www.youtube.com/watch?v=" + vid


def _grant(x):
    # Descriptive provenance only; this URI is never requested or opened.
    p = urlsplit(_text(x, 512))
    if (p.scheme != "https" or not p.hostname or "." not in p.hostname or
            p.netloc != p.hostname or p.query or p.fragment):
        raise ValueError("Expected a plain public HTTPS metadata provenance URL")
    return x


def _instant(x):
    if not isinstance(x, str) or len(x)>35:
        raise ValueError("Expected a timezone-aware ISO timestamp")
    parsed = datetime.fromisoformat(x.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp must include timezone")
    return int(parsed.timestamp())


def _iso(x):
    return datetime.fromtimestamp(x, timezone.utc).isoformat()


def _validate(row, now):
    allowed = {"kind","id","url","title","channel_id","creator","views","likes",
               "provenance","observed_at","genre","subject","cohort"}
    if not isinstance(row, dict) or set(row)-allowed or row.get("kind") not in ("creator_supplied","licensed_catalog"):
        raise ValueError("Only permissioned offline records accepted")
    vid = _id(row.get("id"), VIDEO_ID)
    if row.get("url") != _url(vid):
        raise ValueError("Canonical URL does not match ID")
    at = _instant(row.get("observed_at"))
    if at > now or at <= now - TTL:
        raise ValueError("Stale or future observation")
    fields = (vid, _text(row.get("title"), 200), _id(row.get("channel_id"), CHANNEL_ID),
              _text(row.get("creator"), 120), _count(row.get("views")),
              _count(row.get("likes")), row["kind"], _grant(row.get("provenance")), at)
    return fields, _scope(row.get("genre"),row.get("subject",""),row.get("cohort","all"))


class Catalog:
    """Private local permissioned metadata cache, disjoint from the editor DB."""
    def __init__(self, data_dir, clock=time.time):
        self.clock=clock
        root=Path(data_dir)
        root.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(root/"discovery_index.sqlite3")
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA secure_delete=ON")
            app=self.db.execute("PRAGMA application_id").fetchone()[0]
            tables=self.db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
            version=self.db.execute("PRAGMA user_version").fetchone()[0]
            if (app,version)!=(APP_ID,1) and not (app==version==tables==0):
                raise ValueError("Not a supported discovery database")
            self.db.executescript(f"""
                PRAGMA application_id={APP_ID};
                PRAGMA user_version=1;
                CREATE TABLE IF NOT EXISTS video (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, channel_id TEXT NOT NULL,
                    creator TEXT NOT NULL, views INTEGER, likes INTEGER, kind TEXT NOT NULL,
                    provenance TEXT NOT NULL, observed INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS hit (
                    id TEXT NOT NULL REFERENCES video(id) ON DELETE CASCADE,
                    genre TEXT NOT NULL, subject TEXT NOT NULL, cohort TEXT NOT NULL,
                    observed INTEGER NOT NULL, origin TEXT NOT NULL, PRIMARY KEY(id,genre,subject,cohort));
                CREATE INDEX IF NOT EXISTS scope_idx ON hit(genre,cohort,subject,observed DESC);
                CREATE INDEX IF NOT EXISTS expiry_idx ON video(observed);
                CREATE INDEX IF NOT EXISTS hit_expiry ON hit(observed);
            """)
            self.prune()
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()

    def prune(self):
        cutoff=int(self.clock())-TTL
        with self.db:
            self.db.execute("DELETE FROM hit WHERE observed<=?",(cutoff,))
            self.db.execute("DELETE FROM video WHERE observed<=? OR NOT EXISTS "
                            "(SELECT 1 FROM hit WHERE hit.id=video.id)",(cutoff,))

    def import_records(self, records):
        """One bounded batch, one transaction. Invalid rows are counted, not retained."""
        self.prune()
        now=int(self.clock())
        good=bad=0
        with self.db:
            for i,row in enumerate(records):
                if i>=5000:
                    raise ValueError("Batch limit is 5000 rows")
                try:
                    fields,scope=_validate(row,now)
                except (ValueError,TypeError,OverflowError,OSError):
                    bad+=1
                    continue
                self.db.execute("""INSERT INTO video VALUES(?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET title=excluded.title,channel_id=excluded.channel_id,
                    creator=excluded.creator,views=excluded.views,likes=excluded.likes,kind=excluded.kind,
                    provenance=excluded.provenance,observed=excluded.observed
                    WHERE excluded.observed>video.observed""",fields)
                self.db.execute("""INSERT INTO hit VALUES(?,?,?,?,?,?) ON CONFLICT(id,genre,subject,cohort)
                    DO UPDATE SET observed=excluded.observed,origin=excluded.origin
                    WHERE excluded.observed>hit.observed""", (fields[0],*scope,fields[-1],fields[-2]))
                good+=1
            self.db.execute("DELETE FROM hit WHERE rowid IN (SELECT rowid FROM hit "
                            "ORDER BY observed DESC,rowid DESC LIMIT -1 OFFSET 100000)")
            self.db.execute("DELETE FROM video WHERE id IN (SELECT id FROM video "
                            "ORDER BY observed DESC,id LIMIT -1 OFFSET 50000) OR NOT EXISTS "
                            "(SELECT 1 FROM hit WHERE hit.id=video.id)")
        return {"accepted_rows":good,"rejected_rows":bad}

    def report(self, genre, subject="", cohort="all", limit=20):
        genre,subject,cohort=_scope(genre,subject,cohort)
        if type(limit) is not int or not 1<=limit<=50:
            raise ValueError("Limit must be 1..50")
        self.prune()
        rows=self.db.execute("""SELECT v.id,title,channel_id,creator,views,likes,kind,provenance,
                  v.observed,h.subject,h.observed,h.origin FROM hit h JOIN video v ON v.id=h.id
                  WHERE genre=? AND cohort=?
                  ORDER BY (h.subject=?) DESC,h.observed DESC,v.id,h.subject""",(genre,cohort,subject))
        result=[]
        seen=set()
        creators={}
        for vid,title,cid,creator,views,likes,kind,origin,obs,matched,hit_at,hit_origin in rows:
            if vid in seen or creators.get(cid,0)>=2:
                continue
            seen.add(vid)
            creators[cid]=creators.get(cid,0)+1
            result.append(dict(id=vid,url=_url(vid),title=title,creator=creator,channel_id=cid,
                 views=views,likes=likes,source=kind,provenance=origin,observed_at=_iso(obs),
                 bucket_provenance=hit_origin,bucket_observed_at=_iso(hit_at),
                 expires_at=_iso(min(obs,hit_at)+TTL),match="subject" if subject and subject==matched else "bucket"))
            if len(result)>=limit:
                break
        return _report(genre,subject,cohort,result)


def _report(genre,subject,cohort,rows):
    return {"evidence":"discovery_only","query_bucket":genre,"subject":subject,"cohort":cohort,
            "note":"Not verified genre, rights, technique, editing quality or human preference.",
            "candidates":rows}


def _get(endpoint, params, key):
    # Fixed host and API paths, no redirects/proxies and no key in URLs/logs.
    if endpoint not in ("search","videos"):
        raise ValueError("Unknown API resource")
    with closing(http.client.HTTPSConnection("www.googleapis.com",timeout=12)) as conn:
        conn.request("GET","/youtube/v3/"+endpoint+"?"+urlencode(params),
                     headers={"Accept":"application/json","X-Goog-Api-Key":key})
        response=conn.getresponse()
        if response.status!=200:
            raise RuntimeError(f"YouTube metadata request failed (HTTP {response.status}); no fallback")
        payload=response.read(1024*1024+1)
        if len(payload)>1024*1024:
            raise ValueError("Provider response exceeded size limit")
        doc=json.loads(payload)
        if not isinstance(doc,dict) or not isinstance(doc.get("items"),list) or len(doc["items"])>50:
            raise ValueError("Invalid metadata page")
        return doc["items"]


def youtube_page(genre, subject="", cohort="all", *, key, limit=20, clock=time.time):
    """One explicit, ephemeral page of public metadata. Never writes the cache."""
    genre,subject,cohort=_scope(genre,subject,cohort)
    if type(limit) is not int or not 1<=limit<=50:
        raise ValueError("Limit must be 1..50")
    if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}",key):
        raise ValueError("Set an explicit YouTube Data API credential for this command")
    now=int(clock())
    params=dict(part="snippet",type="video",order="viewCount",videoDuration="short",
                maxResults=limit,q=" ".join(x for x in (subject,GENRES[genre]) if x),
                fields="items(id/videoId)")
    if COHORTS[cohort]:
        params["publishedAfter"]=_iso(now-COHORTS[cohort]*DAY)
    ids=[]
    for item in _get("search",params,key):
        if not isinstance(item,dict) or not isinstance(item.get("id"),dict):
            continue
        vid=item["id"].get("videoId")
        if isinstance(vid,str) and VIDEO_ID.fullmatch(vid) and vid not in ids:
            ids.append(vid)
            if len(ids)>=limit:
                break
    if not ids:
        return _report(genre,subject,cohort,[])
    result={}
    details=_get("videos",dict(part="snippet,contentDetails,statistics,status",id=",".join(ids),
        fields="items(id,snippet(title,channelId,channelTitle,publishedAt),contentDetails/duration,"
               "statistics(viewCount,likeCount),status/privacyStatus)"),key)
    for it in details:
        try:
            vid=it["id"]
            if vid not in ids or it["status"]["privacyStatus"]!="public":
                continue
            sn=it["snippet"]
            duration=it["contentDetails"]["duration"]
            match=re.fullmatch(r"PT(?:(\d{1,2})M)?(?:(\d{1,2})S)?",duration)
            if not match or not 0<60*int(match[1] or 0)+int(match[2] or 0)<240:
                continue
            stats=it.get("statistics",{})
            published=_instant(sn["publishedAt"])
            if published>now or (COHORTS[cohort] and published<now-COHORTS[cohort]*DAY):
                continue
            result[vid]=dict(id=vid,url=_url(vid),creator=_text(sn["channelTitle"],120),
                channel_id=_id(sn["channelId"],CHANNEL_ID),title=_text(sn["title"],200),
                published_at=_iso(published),duration=duration,source="youtube_data_api",
                views=_count(stats.get("viewCount")),likes=_count(stats.get("likeCount")),
                observed_at=_iso(now),match="provider query")
        except (KeyError,AttributeError,TypeError,ValueError,OverflowError,OSError):
            continue
    return _report(genre,subject,cohort,[result[x] for x in ids if x in result])


def _jsonl(path):
    with open(path,"rb") as f:
        while True:
            line=f.readline(8193)
            if not line:
                return
            if len(line)>8192:
                raise ValueError("Oversized input row")
            try:
                yield json.loads(line)
            except (ValueError,UnicodeDecodeError,RecursionError):
                yield None



# Separate read-only creator catalog and optional public web-index leads.
# Do not migrate the existing YouTube-only index or persist API results.
SOCIAL_ROOT_NAME="_social_catalog"
SOCIAL_PLATFORMS=("youtube","tiktok","instagram")
SOCIAL_DOMAINS=("tiktok.com","instagram.com")
SOCIAL_SCOPES=("visual-analysis","visual-edit")
SOCIAL_MAX_ROWS=5000
SOCIAL_WEB_LIMIT=12


def social_identity(url):
    """Recognize known public post forms offline; never resolve/fetch a URL."""
    try:
        p=urlsplit(_text(url,2048))
        if p.scheme!="https" or p.netloc!=p.hostname or not p.hostname:
            return None
        host=p.hostname
        vid=None
        if host in ("youtube.com","www.youtube.com","m.youtube.com","youtu.be"):
            platform="youtube"
            if host=="youtu.be":
                m=re.fullmatch(r"/([A-Za-z0-9_-]{11})/?",p.path)
                vid=m[1] if m else None
            elif p.path=="/watch":
                q=parse_qs(p.query,max_num_fields=30)
                v=q.get("v",[])
                vid=v[0] if len(v)==1 and VIDEO_ID.fullmatch(v[0]) else None
            else:
                m=re.fullmatch(r"/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})/?",p.path)
                vid=m[1] if m else None
            canonical=_url(vid) if vid else None
        elif host in ("tiktok.com","www.tiktok.com","m.tiktok.com"):
            platform="tiktok"
            m=re.fullmatch(r"/@([A-Za-z0-9._]{1,64})/video/([0-9]{10,24})/?",p.path)
            if not m:return None
            vid=m[2];canonical=f"https://www.tiktok.com/@{m[1]}/video/{vid}"
        elif host in ("instagram.com","www.instagram.com","m.instagram.com"):
            platform="instagram"
            m=re.fullmatch(r"/(p|reel|tv)/([A-Za-z0-9_-]{3,32})/?",p.path)
            if not m:return None
            vid=m[2];canonical=f"https://www.instagram.com/{m[1]}/{vid}/"
        else:return None
        if not vid:return None
        return dict(platform=platform,id=vid,key=f"{platform}:{vid}",url=canonical,
                    # Keep YouTube's historical transport ID for source dedup.
                    source_id=vid if platform=="youtube" else f"{platform}:{vid}")
    except (ValueError,TypeError,AttributeError):
        return None


def social_genre(category):
    return {"car":"cars","drill":"rap","performance":"other"}.get(category,
            category if category in GENRES else "other")


def _social_grant(raw,now):
    if not isinstance(raw,dict) or set(raw)!={"filename","sha256","duration","scope","rights_provenance",
            "reviewed_at","expires_at","video_only","reviewed_by_owner"}:
        return None
    try:
        name=_text(raw["filename"],160)
        # Portable basename only; no ADS, paths, symlink traversal or URL.
        if (not re.fullmatch(r"[A-Za-z0-9_. -]+\.(?:mp4|mov|mkv|webm|m4v)",name,re.I)
                or name in (".","..") or Path(name).name!=name or Path(name).is_reserved() or name.startswith(".")):
            return None
        sha=_id(raw["sha256"],re.compile(r"[0-9a-f]{64}\Z"))
        duration=raw["duration"]
        if type(duration) not in (int,float) or not math.isfinite(duration) or not .4<duration<=5400:
            return None
        at=_instant(raw["reviewed_at"]);expires=_instant(raw["expires_at"])
        if (raw["scope"] not in SOCIAL_SCOPES or not raw["video_only"] is True or
                not raw["reviewed_by_owner"] is True or not now-TTL<at<=now<expires):
            return None
        return dict(filename=name,sha256=sha,duration=float(duration),scope=raw["scope"],
                    rights_provenance=_grant(raw["rights_provenance"]),reviewed_at=at,expires_at=expires)
    except (ValueError,TypeError,OverflowError,OSError):
        return None


def _song_label(raw):
    if not isinstance(raw,dict) or set(raw)!={"label","artist","title","version"}:
        return None
    try:
        return {k:_text(raw[k],120,empty=k in ("artist","version")) for k in ("label","artist","title","version")}
    except ValueError:return None


def _song_association(raw,grant,now):
    # This is an independently supplied, owner-reviewed declaration about an
    # authorized silent edition and exact recording, not an inferred match.
    keys={"kind","visual_sha256","recording_sha256","excerpt_sha256","sample_rate","start_sample","samples",
          "visual_start_ms","visual_end_ms","timing_record_sha256","timing_provenance","reviewed_at","expires_at"}
    if not grant or not isinstance(raw,dict) or set(raw)!=keys or raw.get("kind")!="publisher_exact_edit_timing_record":
        return None
    try:
        digests={k:_id(raw[k],re.compile(r"[0-9a-f]{64}\Z")) for k in
                 ("visual_sha256","recording_sha256","excerpt_sha256","timing_record_sha256")}
        at=_instant(raw["reviewed_at"]);expires=_instant(raw["expires_at"])
        ints={k:raw[k] for k in ("sample_rate","start_sample","samples","visual_start_ms","visual_end_ms")}
        if (digests["visual_sha256"]!=grant["sha256"] or any(type(v) is not int for v in ints.values())
                or ints["sample_rate"]!=48000 or not 0<=ints["start_sample"]<48_000*5400
                or not 0<ints["samples"]<=48_000*5400
                or not 0<=ints["visual_start_ms"]<ints["visual_end_ms"]<=grant["duration"]*1000
                or abs(ints["samples"]-(ints["visual_end_ms"]-ints["visual_start_ms"])*48)>48
                or not now-TTL<at<=now<expires):
            return None
        return dict(digests,**ints,kind=raw["kind"],timing_provenance=_grant(raw["timing_provenance"]),
                    reviewed_at=at,expires_at=expires)
    except (ValueError,TypeError,OverflowError,OSError):return None


def exact_song_association(row,recording,visual,*,recording_authorized=False,clock=time.time):
    """Match already verified local receipt identities, never create usage claims.

    The caller must supply independently verified recording/excerpt and actual
    picture/timing receipts; this only compares their exact contracts. A
    catalog declaration or matching title alone cannot create a receipt. No
    pacing/style/offset selector consumes this output automatically.
    """
    now=int(clock())
    if recording_authorized is not True or not all(isinstance(x,dict) for x in (row,recording,visual)):return None
    grant=row.get("visual_grant");a=row.get("song_association")
    if not grant or not a or not isinstance(a,dict):return None
    try:
        if not (now-TTL<row["observed"]<=now and now-TTL<grant["reviewed_at"]<=now and
                now<grant["expires_at"] and now<a["expires_at"] and now-TTL<a["reviewed_at"]<=now
                and a["kind"]=="publisher_exact_edit_timing_record" and a["visual_sha256"]==grant["sha256"]
                and a["sample_rate"]==48000):
            return None
        if not all(re.fullmatch(r"[0-9a-f]{64}",str(a[k])) for k in
                   ("visual_sha256","recording_sha256","excerpt_sha256","timing_record_sha256")):
            return None
        if not all(type(a[k]) is int for k in ("start_sample","samples","visual_start_ms","visual_end_ms")):
            return None
        if (min(a["start_sample"],a["visual_start_ms"])<0 or a["samples"]<=0 or
                not a["visual_start_ms"]<a["visual_end_ms"]<=grant["duration"]*1000
                or abs(a["samples"]-(a["visual_end_ms"]-a["visual_start_ms"])*48)>48):
            return None
        # The excerpt receipt schema comes from score.excerpt: selection.id
        # is exact local recording bytes, sha256 exact decoded excerpt.
        selection=recording.get("selection")
        if not isinstance(selection,dict) or selection.get("id")!=a["recording_sha256"]:
            return None
        if (type(recording.get("start_sample")) is not int or type(recording.get("samples")) is not int or
                any(recording.get(k)!=a[v] for k,v in (("sha256","excerpt_sha256"),
                ("start_sample","start_sample"),("samples","samples")))):
            return None
        if (visual.get("sha256")!=a["visual_sha256"] or visual.get("video_only_verified") is not True
                or visual.get("source_time_exact") is not True or
                visual.get("timing_record_sha256")!=a["timing_record_sha256"] or
                visual.get("timing_record_independently_verified") is not True or
                visual.get("start_ms")!=a["visual_start_ms"] or visual.get("end_ms")!=a["visual_end_ms"]):
            return None
        return dict(status="exact-receipt-association",recording_sha256=a["recording_sha256"],
                    excerpt_sha256=a["excerpt_sha256"],visual_sha256=a["visual_sha256"],
                    start_sample=a["start_sample"],samples=a["samples"],sample_rate=48000,
                    visual_start_ms=a["visual_start_ms"],visual_end_ms=a["visual_end_ms"],
                    automatic_style_or_offset_prior=False)
    except (KeyError,TypeError,ValueError):return None


def _social_row(raw,now):
    allowed={"kind","url","title","creator","genre","subject","provenance","observed_at","visual_grant","song","song_association"}
    if (not isinstance(raw,dict) or set(raw)-allowed or
            raw.get("kind") not in ("creator_supplied","licensed_catalog")):
        raise ValueError("Not independently permissioned creator metadata")
    identity=social_identity(raw.get("url"))
    if identity is None or raw.get("genre") not in GENRES:
        raise ValueError("Invalid public post or genre")
    at=_instant(raw.get("observed_at"))
    if not now-TTL<at<=now:
        raise ValueError("Expired or future creator metadata")
    grant=_social_grant(raw.get("visual_grant"),now)
    song=_song_label(raw.get("song"))
    return dict(identity,title=_text(raw.get("title"),200),creator=_text(raw.get("creator"),120),
                genre=raw["genre"],subject=_text(raw.get("subject",""),100,empty=True).casefold(),
                provenance=_grant(raw.get("provenance")),observed=at,kind=raw["kind"],
                visual_grant=grant,song=song,
                song_association=_song_association(raw.get("song_association"),grant,now) if song else None)


def _social_safe_dir(root):
    root=Path(root)
    return not root.is_symlink() and not root.is_junction() and root.is_dir()


def social_catalog(root,subject,genre,*,clock=time.time,limit=SOCIAL_MAX_ROWS):
    """Read an independently supplied catalog, never scraped or API output.

    Only explicitly labeled same-subject local grants may be proposed for
    footage review. Genre-only and title-only matches remain metadata leads.
    Local paths are not returned by the public-report adapter.
    """
    from .acquisition import name_in_text
    genre,subject,_=_scope(genre,subject,"all")
    if type(limit) is not int or not 1<=limit<=SOCIAL_MAX_ROWS:
        raise ValueError("Invalid catalog search limit")
    root=Path(root);path=root/"catalog.jsonl";now=int(clock())
    report=dict(status="not-configured",rows=[],invalid=0,conflicts=0)
    if not path.exists():return report
    if not _social_safe_dir(root) or path.is_symlink() or path.is_junction() or not path.is_file():
        return dict(report,status="unavailable")
    rows={};grants={};conflicts=set();song_records={};song_conflicts=set()
    try:
        if path.stat().st_size>16*1024*1024:
            raise ValueError("Catalog exceeds bounded read")
        for i,raw in enumerate(_jsonl(path)):
            if i>=SOCIAL_MAX_ROWS:
                raise ValueError("Catalog exceeds bounded row count")
            try:row=_social_row(raw,now)
            except (ValueError,TypeError,OverflowError,OSError,RecursionError):
                report["invalid"]+=1;continue
            key=row["key"];old=rows.get(key)
            # Check all valid rows, even those outside the requested bucket.
            # Conflicting declarations cannot silently choose an asset grant.
            if key in grants and grants[key]!=row["visual_grant"] and (grants[key] or row["visual_grant"]):
                conflicts.add(key)
            grants.setdefault(key,row["visual_grant"])
            song_record=(row["song"],row["song_association"])
            if key in song_records and song_records[key]!=song_record:song_conflicts.add(key)
            song_records.setdefault(key,song_record)
            exact=bool(subject and row["subject"]==subject)
            title=bool(subject and name_in_text(subject,row["title"]))
            same_genre=row["genre"]==genre or genre=="other"
            if not (exact or title or same_genre):continue
            row["match"]=("subject" if exact and same_genre else "cross-genre" if exact else
                          "title" if title else "genre")
            rank={"subject":0,"title":1,"cross-genre":2,"genre":3}
            if old is None or (rank[row["match"]],-row["observed"])<(rank[old["match"]],-old["observed"]):
                rows[key]=row
        for key in conflicts:
            if key in rows:
                rows[key]["visual_grant"]=None;rows[key]["song_association"]=None
        for key in song_conflicts:
            if key in rows:rows[key]["song_association"]=None
        # Round robin platforms within each match tier. No popularity score,
        # no assertion that reposts are independently created works.
        chosen=[]
        for match in ("subject","title","cross-genre","genre"):
            groups={p:sorted((r for r in rows.values() if r["match"]==match and r["platform"]==p),
                             key=lambda r:(-r["observed"],r["key"])) for p in SOCIAL_PLATFORMS}
            for i in range(max((len(g) for g in groups.values()),default=0)):
                for p in SOCIAL_PLATFORMS:
                    if i<len(groups[p]) and len(chosen)<limit:chosen.append(groups[p][i])
        return dict(report,status="ready",rows=chosen,conflicts=len(conflicts))
    except (ValueError,OSError,TypeError,RecursionError):
        return dict(report,status="unavailable",rows=[])


def social_asset_path(root,grant):
    """Only a basename within the owner's catalog assets directory."""
    if not isinstance(grant,dict):return None
    root=Path(root)
    name=grant.get("filename")
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_. -]+\.(?:mp4|mov|mkv|webm|m4v)",name,re.I) or name.startswith("."):
        return None
    assets=root/"assets";path=assets/name
    try:
        if (not _social_safe_dir(root) or not _social_safe_dir(assets) or
                path.is_symlink() or path.is_junction() or not path.is_file() or
                path.resolve(strict=True).parent!=assets.resolve(strict=True)):
            return None
        return path.resolve(strict=True)
    except (OSError,ValueError,TypeError):
        return None


def social_asset_grants(root,catalog,path):
    """Match current exact owner-reviewed visual-edit declarations to a file."""
    try:resolved=Path(path).resolve(strict=True)
    except (OSError,ValueError,TypeError):return []
    matches=[]
    for row in catalog.get("rows",()):
        g=row.get("visual_grant")
        if (g and g["scope"]=="visual-edit" and
                g["filename"]==resolved.name and social_asset_path(root,g)==resolved):
            matches.append((row,g))
    # Multiple claims for the same local filename may not refer to different
    # bytes. Never pick an arbitrary winning grant among conflicting editions.
    return matches if len({g["sha256"] for _,g in matches})<=1 else []


def _tavily_post(payload,key,timeout=12):
    # Fixed endpoint, no redirects; keys only in the authorization header.
    with closing(http.client.HTTPSConnection("api.tavily.com",timeout=timeout)) as conn:
        conn.request("POST","/search",body=json.dumps(payload,ensure_ascii=True).encode(),
                     headers={"Accept":"application/json","Content-Type":"application/json",
                              "Authorization":"Bearer "+key})
        response=conn.getresponse()
        if response.status!=200:
            raise RuntimeError("Web metadata search unavailable")
        raw=response.read(1024*1024+1)
        if len(raw)>1024*1024:
            raise ValueError("Oversized web response")
        return json.loads(raw)


def _social_web_query(query,key,limit,timeout):
    params=dict(query=query,search_depth="basic",max_results=limit,topic="general",auto_parameters=False,
                include_answer=False,include_raw_content=False,include_images=False,include_image_descriptions=False,
                include_favicon=False,include_domains=list(SOCIAL_DOMAINS),include_domains_mode="restrict",safe_search=True)
    doc=_tavily_post(params,key,timeout)
    if not isinstance(doc,dict) or not isinstance(doc.get("results"),list) or len(doc["results"])>limit:
        raise ValueError("Invalid bounded web metadata response")
    found={}
    for raw in doc["results"]:
        if not isinstance(raw,dict):continue
        row=social_identity(raw.get("url"))
        if row is None or row["platform"] not in ("instagram","tiktok"):continue
        try:title=_text(raw.get("title"),200)
        except ValueError:continue
        found.setdefault(row["key"],dict(row,title=title,source="public-web-index",match="provider-query"))
    return list(found.values())


def _social_web_limits(key,limit):
    return (type(limit) is int and 1<=limit<=SOCIAL_WEB_LIMIT and isinstance(key,str)
            and re.fullmatch(r"[A-Za-z0-9_.-]{8,256}",key))


def social_web_page(public_subject,genre,*,key,limit=SOCIAL_WEB_LIMIT,timeout=12,purpose="footage"):
    """Transient public-index post leads, never direct platform scraping."""
    genre,subject,_=_scope(genre,public_subject,"all")
    if not subject or not _social_web_limits(key,limit) or purpose not in ("footage","reference"):
        raise ValueError("Explicit public subject and web credential required")
    suffix="original video footage" if purpose=="footage" else "edited visual reference"
    return _social_web_query(" ".join((subject,GENRES[genre],suffix)),key,limit,timeout)


def configured_social_song_web(track_label,genre,*,environ=None,deadline=None):
    """Same-song title/artist/version leads only; no listening/recording proof."""
    env=os.environ if environ is None else environ
    if env.get("EDITOR_SOCIAL_WEB_ENABLE")!="1":
        return dict(status="not-configured",rows=[])
    try:
        genre,_,_=_scope(genre,"","all")
        raw=env.get("EDITOR_SOCIAL_PUBLIC_SONGS","")
        if not raw:return dict(status="public-song-not-authorized",rows=[])
        if not isinstance(raw,str) or len(raw)>16384:raise ValueError()
        labels=json.loads(raw)
        if not isinstance(labels,list) or len(labels)>100:raise ValueError()
        requested=_text(track_label,120).casefold()
        for item in labels:
            track=_song_label(item)
            if track and track["label"].casefold()==requested:break
        else:return dict(status="public-song-not-authorized",rows=[])
        key=env.get("EDITOR_SOCIAL_WEB_KEY")
        if not key:return dict(status="missing-credential",rows=[])
        if not _social_web_limits(key,SOCIAL_WEB_LIMIT):raise ValueError()
        timeout=12 if deadline is None else min(12,deadline-time.monotonic())
        if timeout<1:return dict(status="deadline",rows=[])
        query=" ".join(x for x in (track["artist"],track["title"],track["version"],GENRES[genre],"edited video") if x)
        rows=[dict(x,match="same-song-metadata-only",track_label=track["label"],
                   track_artist=track["artist"],track_title=track["title"],track_version=track["version"])
              for x in _social_web_query(query,key,SOCIAL_WEB_LIMIT,timeout)]
        return dict(status="ready",rows=rows)
    except (ValueError,OSError,RuntimeError,TypeError,http.client.HTTPException,RecursionError):
        return dict(status="unavailable",rows=[])


def social_song_catalog(root,track_label,genre,*,clock=time.time):
    """Exact title-label catalog matches, not exact recording evidence."""
    genre,_,_=_scope(genre,"","all");label=_text(track_label,120).casefold()
    report=social_catalog(root,"","other",clock=clock)
    rows=[dict(x,match="same-song-metadata-only",**{"track_"+k:v for k,v in x["song"].items()})
          for x in report["rows"] if x.get("song") and x["song"]["label"].casefold()==label]
    rows.sort(key=lambda x:(x["genre"]!=genre,-x["observed"],x["key"]))
    return dict(report,rows=rows)


def configured_social_web(subject,genre,*,environ=None,deadline=None,purpose="footage"):
    """Explicit local opt-in + exact public-term allowlist; never raw brief."""
    env=os.environ if environ is None else environ
    if env.get("EDITOR_SOCIAL_WEB_ENABLE")!="1":
        return dict(status="not-configured",rows=[])
    try:
        supplied=env.get("EDITOR_SOCIAL_PUBLIC_SUBJECTS","")
        if not isinstance(supplied,str) or len(supplied)>8192:raise ValueError()
        labels=json.loads(supplied)
        if not isinstance(labels,list) or len(labels)>100:raise ValueError()
        labels=[_text(x,100) for x in labels]
        # Send only the exact owner-allowlisted public label, not a private
        # user prompt, filename, login, search result body or job metadata.
        label=next((x for x in labels if x.casefold()==_text(subject,100).casefold()),None)
        if not label:return dict(status="public-subject-not-authorized",rows=[])
        key=env.get("EDITOR_SOCIAL_WEB_KEY")
        if not key:return dict(status="missing-credential",rows=[])
        timeout=12 if deadline is None else min(12,deadline-time.monotonic())
        if timeout<1:return dict(status="deadline",rows=[])
        rows=social_web_page(label,genre,key=key,timeout=timeout,purpose=purpose)
        return dict(status="ready",rows=rows)
    except (ValueError,OSError,RuntimeError,TypeError,http.client.HTTPException,RecursionError):
        return dict(status="unavailable",rows=[])


def social_public_report(catalog,web):
    """Read-only display; no grant paths, counters, snippets, token or style."""
    merged={}
    for source in (catalog,web):
        for row in source["rows"]:
            merged.setdefault(row["key"],dict({k:row[k] for k in ("key","platform","id","url","title","match")},
                                             source=row.get("source","permissioned-creator-catalog")))
            if row["match"]=="same-song-metadata-only":
                for k in ("track_label","track_artist","track_title","track_version"):
                    if k in row:merged[row["key"]].setdefault(k,row[k])
    return dict(mode="discovery-only",measured_references_added=0,metadata_only=len(merged),
                analyzed_picture_count=0,verified_song_associations=0,
                catalog_status=catalog["status"],web_status=web["status"],candidates=list(merged.values()))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="action",required=True)
    for action in ("import","list","youtube","social","social-song"):
        p=commands.add_parser(action)
        if action!="youtube":
            p.add_argument("--data-dir",required=True)
        if action=="import":
            p.add_argument("--file",required=True)
        else:
            p.add_argument("--genre",choices=GENRES,required=True)
            p.add_argument("--public-subject",default="")
            p.add_argument("--cohort",choices=COHORTS,default="all")
            p.add_argument("--limit",type=int,default=20)
        if action=="social":
            p.add_argument("--purpose",choices=("footage","reference"),default="reference")
        if action=="social-song":
            p.add_argument("--public-track-label",required=True)
    a=parser.parse_args()
    try:
        if a.action=="youtube":
            out=youtube_page(a.genre,a.public_subject,a.cohort,
                             key=os.getenv("EDITOR_YOUTUBE_DISCOVERY_KEY"),limit=a.limit)
        elif a.action in ("social","social-song"):
            if a.action=="social-song":
                cat=social_song_catalog(a.data_dir,a.public_track_label,a.genre)
                web=configured_social_song_web(a.public_track_label,a.genre)
            else:
                cat=social_catalog(a.data_dir,a.public_subject,a.genre,limit=a.limit)
                web=configured_social_web(a.public_subject,a.genre,purpose=a.purpose)
            out=social_public_report(cat,web)
            if not 1<=a.limit<=SOCIAL_MAX_ROWS:raise ValueError("Invalid display limit")
            out["candidates"]=out["candidates"][:a.limit]
        else:
            with Catalog(a.data_dir) as catalog:
                if a.action=="import":
                    out=catalog.import_records(_jsonl(a.file))
                else:
                    out=catalog.report(a.genre,a.public_subject,a.cohort,a.limit)
        print(json.dumps(out,ensure_ascii=True))
    except RuntimeError as exc:
        parser.exit(1,str(exc)+"\n")
    except (ValueError,OSError,sqlite3.Error,http.client.HTTPException):
        parser.exit(1,"Invalid catalog input, missing credential, or metadata service unavailable; no fallback.\n")


if __name__=="__main__":
    main()
