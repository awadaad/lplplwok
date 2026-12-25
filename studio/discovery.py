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
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import urlencode, urlsplit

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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="action",required=True)
    for action in ("import","list","youtube"):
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
    a=parser.parse_args()
    try:
        if a.action=="youtube":
            out=youtube_page(a.genre,a.public_subject,a.cohort,
                             key=os.getenv("EDITOR_YOUTUBE_DISCOVERY_KEY"),limit=a.limit)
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
