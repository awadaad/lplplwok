"""Private, metadata-first reference index. No video or audio bytes stored."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import math
import re
import sqlite3
import time
from urllib.parse import urlparse

STOP = frozenset("edit edits editing video videos short shorts viral trending the and for with of a an in to".split())
GENRES = ("cinematic storytelling", "sports action", "artist performance", "automotive detail",
          "emotional portrait", "typography motion", "minimalist fashion", "documentary montage",
          "dance choreography", "animation compositing", "travel cinematic", "experimental transition")
VISUAL_LICENSES = frozenset(("creative commons attribution license (reuse allowed)", "cc0",
                             "public domain", "https://creativecommons.org/publicdomain/zero/1.0/"))
PROFILE_NUMBERS = ("dur","shot","shot_main","shot_intro","hits","cuts","bw","lum","sat","hue","aspect",
                   "bpm","drop","loud","on_beat")
TECHNIQUE_TEXT = ("structure","why_good","text","text_style","color","content")
TECHNIQUE_NUMBERS = ("zoom","flash","shake","rgb","transitions_amount","speedramps","glow")

def tokens(value):
    return {t for t in re.findall(r"[^\W_]+",str(value).casefold()) if len(t)>1 and t not in STOP}

def finite(value, default=0.):
    return float(value) if type(value) in (float,int) and math.isfinite(value) else default

def canonical(row):
    """Metadata can be untrusted; only known provider URLs and IDs are accepted."""
    site,ident=row.get("site"),str(row.get("id",""))
    if site=="yt" and re.fullmatch(r"[A-Za-z0-9_-]{11}",ident):
        return "yt:"+ident, "https://www.youtube.com/shorts/"+ident
    if site=="tiktok" and re.fullmatch(r"[0-9]{10,30}",ident):
        u=urlparse(str(row.get("url","")))
        if u.scheme=="https" and u.netloc in ("www.tiktok.com","tiktok.com") and u.path.endswith("/video/"+ident):
            return "tiktok:"+ident, "https://www.tiktok.com"+u.path
    return None

def visual_allowed(row):
    """A provider's explicit reuse metadata is required even for silent sampling."""
    return str(row.get("license","")).strip().casefold() in VISUAL_LICENSES and canonical(row) is not None

def compact_profile(style, audio_allowed=False):
    if not isinstance(style,dict):
        return {}
    result={k:round(float(style[k]),5) for k in PROFILE_NUMBERS if k in style and
            type(style[k]) in (int,float) and math.isfinite(style[k]) and
            (audio_allowed or k not in ("bpm","drop","loud","on_beat","shot_main","shot_intro"))}
    for k,n in (("shot_quantiles",5),("motion_arc",4),("cut_arc",4)):
        v=style.get(k)
        if isinstance(v,list) and len(v)==n and all(type(x) in (float,int) and math.isfinite(x) and x>=0 for x in v):
            result[k]=[round(float(x),4) for x in v]
    for k in ("palette","format"):
        if isinstance(style.get(k),str):
            result[k]=style[k][:40]
    if type(style.get("fade_out")) is bool:
        result["fade_out"]=style["fade_out"]
    # Model descriptions summarize techniques only, never raw frames or audio.
    ai=style.get("ai")
    if isinstance(ai,dict):
        result["ai"]={k:ai[k][:160] for k in TECHNIQUE_TEXT if isinstance(ai.get(k),str)}
        result["ai"].update({k:round(float(ai[k]),3) for k in TECHNIQUE_NUMBERS if
                             type(ai.get(k)) in (int,float) and 0<=ai[k]<=1})
        for k in ("effects","transitions"):
            if isinstance(ai.get(k),list):
                result["ai"][k]=[v[:60] for v in ai[k][:12] if isinstance(v,str)]
    return result if result.get("shot",0)>0 else {}

class Index:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=10)
        self.db.row_factory=sqlite3.Row
        with self.db:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS refs(key TEXT PRIMARY KEY, payload TEXT NOT NULL,
                    creator TEXT NOT NULL, updated REAL NOT NULL, profile TEXT, mode TEXT);
                CREATE TABLE IF NOT EXISTS terms(token TEXT NOT NULL, key TEXT NOT NULL,
                    PRIMARY KEY(token,key));
                CREATE INDEX IF NOT EXISTS terms_key ON terms(key);
                CREATE TABLE IF NOT EXISTS state(name TEXT PRIMARY KEY,value INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS local_files(path TEXT PRIMARY KEY, size INTEGER,
                    mtime INTEGER, key TEXT NOT NULL);
            """)
    def __enter__(self): return self
    def __exit__(self,*_): self.db.close()

    def add(self,rows,now=None):
        now=time.time() if now is None else now
        with self.db:
            for row in rows:
                if not isinstance(row,dict): continue
                identity=canonical(row)
                if not identity: continue
                key,url=identity
                old=self.db.execute("SELECT payload FROM refs WHERE key=?",(key,)).fetchone()
                data=json.loads(old[0]) if old else {}
                data.update(id=str(row["id"]),site=row["site"],url=url)
                for k,cap in (("title",160),("channel",100),("channel_id",100),("song",100),
                              ("uploaded",16),("license",100)):
                    if isinstance(row.get(k),str) and row[k].strip(): data[k]=row[k][:cap]
                for k in ("views","likes","duration","details_checked","visual_checked"):
                    if finite(row.get(k))>0: data[k]=finite(row[k])
                if isinstance(row.get("tags"),list):
                    data["tags"]=[x[:60] for x in row["tags"][:25] if isinstance(x,str)]
                creator=data.get("channel_id") or data.get("channel") or key
                self._put(key,data,creator,now,old is None)

    def _put(self,key,data,creator,now,new=False):
        self.db.execute("""INSERT INTO refs(key,payload,creator,updated) VALUES(?,?,?,?)
            ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,creator=excluded.creator,updated=excluded.updated""",
            (key,json.dumps(data,ensure_ascii=True),creator,now))
        words=tokens(" ".join([data.get("title",""),data.get("channel","")," ".join(data.get("tags",[]))]))
        self.db.execute("DELETE FROM terms WHERE key=?",(key,))
        self.db.executemany("INSERT INTO terms(token,key) VALUES(?,?)",[(t,key) for t in words])

    def profile(self,key,style,mode):
        if mode not in ("local-authorized","licensed-visual-only"): raise ValueError("unapproved profile provenance")
        row=self.db.execute("SELECT payload FROM refs WHERE key=?",(key,)).fetchone()
        if not row: return False
        if mode=="licensed-visual-only" and not visual_allowed(json.loads(row[0])): return False
        if mode=="local-authorized" and not key.startswith("local:"): return False
        data=compact_profile(style,audio_allowed=mode=="local-authorized")
        if not data: return False
        with self.db:
            self.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",(json.dumps(data),mode,key))
        return True

    def register_local(self,path,style):
        """One explicitly supplied reference; no file copy or raw data persistence."""
        path=Path(path)
        with path.open("rb") as f: key="local:"+hashlib.file_digest(f,"sha256").hexdigest()
        with self.db:
            self._put(key,dict(title=path.stem,site="local",tags=[]),key,time.time())
        return self.profile(key,style,"local-authorized")

    def ingest_local(self,root,measure,limit=4,progress=None):
        """Read only explicitly configured local library files; hash once, never copy."""
        root=Path(root)
        if not root.is_dir(): return 0
        count=0
        for path in sorted(root.iterdir()):
            if count>=limit: break
            if path.is_symlink() or not path.is_file() or path.suffix.casefold() not in (".mp4",".mov",".webm",".mkv"): continue
            try:
                stat=path.stat()
                row=self.db.execute("SELECT size,mtime,key FROM local_files WHERE path=?",(path.name,)).fetchone()
                if row and tuple(row[:2])==(stat.st_size,stat.st_mtime_ns): continue
                with path.open("rb") as f: key="local:"+hashlib.file_digest(f,"sha256").hexdigest()
                record=self.db.execute("SELECT profile FROM refs WHERE key=?",(key,)).fetchone()
                if record and record[0]:
                    with self.db: self.db.execute("INSERT OR REPLACE INTO local_files VALUES(?,?,?,?)",(path.name,stat.st_size,stat.st_mtime_ns,key))
                    continue
                if progress: progress("Learning techniques from authorized local reference "+path.stem[:50])
                count+=1
                style=measure(path)
                if not compact_profile(style,True): continue
                with self.db:
                    self._put(key,dict(title=path.stem,site="local",tags=[]),key,time.time())
                if self.profile(key,style,"local-authorized"):
                    with self.db: self.db.execute("INSERT OR REPLACE INTO local_files VALUES(?,?,?,?)",(path.name,stat.st_size,stat.st_mtime_ns,key))
            except (OSError,ValueError,TypeError):
                continue
        return count

    def retrieve(self,query,limit=16,measured=False):
        words=sorted(tokens(query))[:24]
        if not words: return []
        marks=",".join("?" for _ in words)
        clause=" AND r.profile IS NOT NULL" if measured else ""
        rows=self.db.execute(f"""SELECT r.*,count(*) matches FROM terms t JOIN refs r USING(key)
            WHERE t.token IN ({marks}) {clause} GROUP BY r.key
            ORDER BY matches DESC,r.updated DESC LIMIT 2000""",words)
        scored=[]
        for r in rows:
            data=json.loads(r["payload"]); matches=r["matches"]
            # Raw views are only a weak proxy. Relevance dominates popularity.
            views=finite(data.get("views")); likes=finite(data.get("likes"))
            try:
                age=max(1.,(time.time()-time.mktime(time.strptime(str(data.get("uploaded")),"%Y%m%d")))/86400)
            except (ValueError,TypeError,OverflowError):
                age=365.
            merit=4*matches/len(words)+.12*math.log10(1+max(0,views)/math.sqrt(age))+min(.25,likes/max(1,views))
            if r["mode"]=="local-authorized": merit+=.2
            if data.get("preferred"): merit+=.35
            scored.append((merit,r["creator"],dict(data,key=r["key"],mode=r["mode"],
                profile=json.loads(r["profile"]) if r["profile"] else None,relevance=matches)))
        result=[]; creators={}
        for _,creator,data in sorted(scored,key=lambda x:(-x[0],x[2]["key"])):
            if creators.get(creator,0)>=2: continue
            result.append(data);creators[creator]=creators.get(creator,0)+1
            if len(result)>=limit: break
        return result

    def mark_preferred(self,url):
        # Preference is not fabricated popularity. Only mark an indexed row.
        with self.db:
            r=self.db.execute("SELECT key,payload FROM refs WHERE json_extract(payload,'$.url')=?",(url,)).fetchone()
            if r:
                data=json.loads(r["payload"]);data["preferred"]=True
                self.db.execute("UPDATE refs SET payload=? WHERE key=?",(json.dumps(data),r["key"]))

    def general_profiles(self,exclude=(),limit=4):
        rows=self.db.execute("SELECT * FROM refs WHERE profile IS NOT NULL ORDER BY updated DESC LIMIT 200")
        result=[]; creators=set()
        for r in rows:
            if r["key"] in exclude or r["creator"] in creators: continue
            data=json.loads(r["payload"])
            result.append(dict(data,key=r["key"],mode=r["mode"],profile=json.loads(r["profile"]),relevance=0))
            creators.add(r["creator"])
            if len(result)>=limit: break
        return result

    def stats(self):
        r=self.db.execute("SELECT count(*),sum(profile IS NOT NULL) FROM refs").fetchone()
        return dict(indexed=int(r[0]),measured=int(r[1] or 0))

    def next_genre(self):
        with self.db:
            row=self.db.execute("SELECT value FROM state WHERE name='genre'").fetchone()
            i=row[0] if row else 0
            self.db.execute("INSERT OR REPLACE INTO state VALUES('genre',?)",(i+1,))
        return GENRES[i % len(GENRES)]
