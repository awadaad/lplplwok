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

from studio import reference_admission

STOP = frozenset("edit edits editing video videos short shorts viral trending the and for with of a an in to".split())
GENRES = ("cinematic storytelling", "sports action", "artist performance", "automotive detail",
          "emotional portrait", "typography motion", "minimalist fashion", "documentary montage",
          "dance choreography", "animation compositing", "travel cinematic", "experimental transition")
VISUAL_LICENSES = frozenset(("creative commons attribution license (reuse allowed)", "cc0",
                             "public domain", "https://creativecommons.org/publicdomain/zero/1.0/"))
PROFILE_NUMBERS = ("dur","shot","shot_main","shot_intro","hits","cuts","bw","lum","sat","hue","aspect",
                   "bpm","drop","loud","on_beat","pace_shots","pace_coverage","observed_hold_max","cut_density")
TECHNIQUE_TEXT = ("structure","why_good","text","text_style","color","content")
TECHNIQUE_NUMBERS = ("zoom","flash","shake","rgb","transitions_amount","speedramps","glow")

MEASURED_MODES = frozenset(("local-authorized","licensed-visual-only","curated-visual-only"))
BUNDLED_REFERENCE_SHA256 = "7d218a6ba75bfc31df14d17a9684b3c5d73fd7df658a081ab1922716542063e6"  # pragma: allowlist secret


def valid_source_group(value):
    """Stable operator-reviewed cohort identifier; never derive one from title or creator."""
    return isinstance(value,str) and re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,79}",value) is not None


def measured_group(data,mode,profile):
    group=data.get("source_group")
    return group if mode in MEASURED_MODES and profile is not None and valid_source_group(group) else None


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
        seq=ai.get("sample_progression")
        if isinstance(seq,list) and len(seq)==3 and all(isinstance(x,str) and x.strip() for x in seq):
            result["ai"]["sample_progression"]=[x[:120] for x in seq]
        for k in ("effects","transitions"):
            if isinstance(ai.get(k),list):
                result["ai"][k]=[v[:60] for v in ai[k][:12] if isinstance(v,str)]
    if "pace_shots" in result:
        if not (result.get("dur",0)>0 and result["pace_shots"]>=0 and
                0<=result.get("pace_coverage",-1)<=1 and
                0<=result.get("observed_hold_max",-1)<=result["dur"] and
                result.get("cut_density",-1)>=0):
            return {}
        if result["pace_shots"]<3 or result["pace_coverage"]<.5:
            result.pop("shot",None)
        return result
    return result if result.get("shot",0)>0 else {}


def exposed_profile(profile, mode):
    """Project legacy curated rows safely without rewriting user records.

    Both freshly imported and already-installed seed rows lack the new
    interval evidence. Keep their genuine palette/subject observations,
    but neither their edge-censored pace nor obsolete segment count.
    """
    if not profile or mode!="curated-visual-only":
        return profile
    profile=dict(profile)
    if "pace_shots" not in profile:
        for key in ("shot","shot_quantiles","cuts"):
            profile.pop(key,None)
    elif profile["pace_shots"]<3 or profile.get("pace_coverage",0)<.5:
        profile.pop("shot",None)
    return profile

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
            # Existing measured local profiles may already contain visual descriptions.
            # Upgrade their search terms once without reading or copying the videos.
            if not self.db.execute("SELECT 1 FROM state WHERE name='local-content-terms-v1'").fetchone():
                for row in self.db.execute("SELECT key,payload,profile FROM refs WHERE mode='local-authorized'").fetchall():
                    self._index_terms(row["key"],json.loads(row["payload"]),json.loads(row["profile"] or "{}"))
                self.db.execute("INSERT INTO state VALUES('local-content-terms-v1',1)")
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
        row=self.db.execute("SELECT profile,mode FROM refs WHERE key=?",(key,)).fetchone()
        profile=json.loads(row["profile"]) if row["mode"]=="local-authorized" and row["profile"] else {}
        self._index_terms(key,data,profile)

    def _index_terms(self,key,data,profile):
        # Subject descriptions are model observations, not verified names or popularity.
        # Only actual measured local profiles get these additional search terms.
        ai=profile.get("ai",{})
        words=tokens(" ".join([data.get("title",""),data.get("channel","")," ".join(data.get("tags",[])),
                              " ".join(data.get("aliases",[])),ai.get("content",""),ai.get("color",""),
                              " ".join(ai.get("effects",[])), " ".join(ai.get("transitions",[]))]))
        self.db.execute("DELETE FROM terms WHERE key=?",(key,))
        self.db.executemany("INSERT INTO terms(token,key) VALUES(?,?)",[(t,key) for t in words])

    def profile(self,key,style,mode,*,source_group=None):
        if mode not in ("local-authorized","licensed-visual-only"): raise ValueError("unapproved profile provenance")
        row=self.db.execute("SELECT payload,mode,profile FROM refs WHERE key=?",(key,)).fetchone()
        if not row: return False
        payload=json.loads(row["payload"])
        if mode=="licensed-visual-only" and not visual_allowed(payload): return False
        if mode=="local-authorized" and not key.startswith("local:"): return False
        if source_group is not None:
            prior=measured_group(payload,row["mode"],row["profile"])
            if not valid_source_group(source_group) or (prior and source_group!=prior): return False
            payload["source_group"]=source_group
        data=compact_profile(style,audio_allowed=mode=="local-authorized")
        if not data: return False
        with self.db:
            # Discovery never sets this field. Only a successful explicit
            # measured registration may add a cohort; ordinary refresh keeps it.
            if source_group is not None:
                self.db.execute("UPDATE refs SET payload=? WHERE key=?",(json.dumps(payload,ensure_ascii=True),key))
            self.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",(json.dumps(data),mode,key))
            if mode=="local-authorized":
                self._index_terms(key,payload,data)
        return True

    def register_curated_visual(self, path, source, style):
        """Import one explicitly reviewed, local visual-only source without a copy.

        Network discovery cannot call this from scraped metadata. The caller
        supplies an approved provenance record plus actual measured windows.
        The source bytes are hashed, never persisted or deleted here.
        """
        if not isinstance(source, dict) or source.get("approved_visual_only") is not True:
            return False
        if "source_group" in source and not valid_source_group(source["source_group"]):
            return False
        for field in ("url","rights_url","credit","title","license"):
            if not isinstance(source.get(field),str) or not source[field].strip() or len(source[field])>512:
                return False
        for field in ("url","rights_url"):
            try:
                u=urlparse(source[field])
                if u.scheme!="https" or not u.hostname or u.username or u.password or u.fragment or u.query:
                    return False
            except ValueError:
                return False
        duration=finite(source.get("source_duration"))
        windows=source.get("sample_windows")
        if not 3<=duration<=86400 or not isinstance(windows,list) or not 1<=len(windows)<=4:
            return False
        ends=[]
        for w in windows:
            if not isinstance(w,list) or len(w)!=2 or not all(type(x) in (float,int) and math.isfinite(x) for x in w):
                return False
            a,b=w
            if not 0<=a<b<=duration+.05 or b-a<2.9 or (ends and a<ends[-1]):
                return False
            ends.append(b)
        compact=compact_profile(style,False)
        if not compact or abs(compact.get("dur",0)-sum(b-a for a,b in windows))>.25:
            return False
        path=Path(path)
        if not path.is_file() or path.is_symlink(): return False
        with path.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
        key="curated:"+digest
        data={k:source[k].strip() for k in ("url","rights_url","title","credit","license")}
        data.update(site="curated",source_duration=round(duration,3),sample_windows=windows,
                    tags=[x[:60] for x in source.get("tags",[])[:25] if isinstance(x,str)] if isinstance(source.get("tags"),list) else [],
                    sha256=digest)
        if "source_group" in source:
            data["source_group"]=source["source_group"]
        with self.db:
            # One content hash means one measured work, not one per sample.
            # Do not let a later alias replace the reviewed attribution.
            old=self.db.execute("SELECT payload FROM refs WHERE key=?",(key,)).fetchone()
            if old:
                prior=json.loads(old[0])
                if any(prior.get(k)!=data[k] for k in ("url","rights_url","credit","license")):
                    return False
                group=prior.get("source_group")
                if valid_source_group(group):
                    if data.get("source_group",group)!=group: return False
                    data["source_group"]=group
            self._put(key,data,data["credit"],time.time(),not old)
            self.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",
                            (json.dumps(compact),"curated-visual-only",key))
            self._index_terms(key,data,compact)
        return True

    def bootstrap_seed(self):
        """Install the reviewed bundled visual evidence once, without fetching media.

        Existing user records are authoritative. Seed metadata is data only and
        contains no audio measurements, media bytes, or quality certification.
        Validate the complete file before beginning the database transaction.
        """
        seed=Path(__file__).with_name("reference_seed.json")
        raw=seed.read_bytes()
        digest=hashlib.sha256(raw).hexdigest()
        if digest!=BUNDLED_REFERENCE_SHA256:
            raise ValueError("Bundled reference evidence checksum mismatch")
        manifest=json.loads(raw)
        if manifest.get("schema")!=2 or not 1<=len(manifest.get("records",[]))<=10000:
            raise ValueError("Invalid bundled reference evidence schema")
        validated=[]
        seen=set(); sources=set()
        from studio.curated_references import windows
        for record in manifest["records"]:
            data,style=record["payload"],record["profile"]
            declared=record["origin"]
            origin={k:declared[k] for k in ("measured_on","model","validation_run","source_commit","scope")}
            if any(k in declared for k in ("observation_run","observation_commit")):
                origin.update(observation_run=declared["observation_run"],observation_commit=declared["observation_commit"])
            if not (type(origin["validation_run"]) is int and origin["validation_run"]>0
                    and re.fullmatch(r"[a-f0-9]{40}",origin["source_commit"])
                    and isinstance(origin["scope"],str) and origin["scope"]):
                raise ValueError("Invalid bundled measurement provenance")
            key=data.get("sha256","")
            if not re.fullmatch(r"[a-f0-9]{64}",key) or key in seen or data.get("site")!="curated" or data.get("url") in sources:
                raise ValueError("Invalid bundled source identity")
            seen.add(key); sources.add(data.get("url"))
            if "source_group" in data and not valid_source_group(data["source_group"]):
                raise ValueError("Invalid bundled source group")
            for field in ("url","rights_url","title","credit","license"):
                if not isinstance(data.get(field),str) or not data[field].strip() or len(data[field])>512:
                    raise ValueError("Invalid bundled source attribution")
            for field in ("url","rights_url"):
                url=urlparse(data[field])
                if url.scheme!="https" or not url.hostname or url.username or url.password or url.query or url.fragment:
                    raise ValueError("Invalid bundled source URL")
            expected=[[round(a,3),round(b,3)] for a,b in windows(data["source_duration"])]
            measured=data["sample_windows"]
            # The decoder can end a few frames before the nominal container
            # duration. Keep the actual measured scope, never extend it.
            valid_scope=(isinstance(measured,list) and len(measured)==len(expected) and
                all(isinstance(w,list) and len(w)==2 and all(type(x) in (float,int) and math.isfinite(x) for x in w)
                    and abs(w[0]-a)<=.001 and a<w[1]<=b+.001 and b-w[1]<=.1
                    for w,(a,b) in zip(measured,expected)))
            compact=compact_profile(style,False)
            ai=compact.get("ai",{})
            has_model=bool(origin["model"])
            valid_observation=(not has_model and not ai and origin.get("observation_run") is None
                               and origin.get("observation_commit") is None) or (
                has_model and isinstance(ai.get("content"),str) and ai["content"].strip().casefold() not in ("","unknown")
                and ("observation_run" not in origin or
                     (type(origin["observation_run"]) is int and origin["observation_run"]>0 and
                      re.fullmatch(r"[a-f0-9]{40}",origin.get("observation_commit") or ""))))
            if (not valid_scope or not compact or compact!=style or
                    abs(compact["dur"]-sum(b-a for a,b in measured))>.25 or not valid_observation):
                raise ValueError("Invalid bundled source measurement")
            # A contact sheet is diagnostic, not layout in the reference video.
            # Keep the raw model evidence in the bundle, but omit any purported
            # grid structure from the advice sent to the creative director.
            if re.search(r"\b(grid|contact sheet|tiles?)\b",ai.get("structure",""),re.I):
                compact["ai"].pop("structure",None)
            data={k:v for k,v in data.items() if k != '_hash_note'}
            data=dict(data,seed_provenance=origin)
            validated.append((key,data,compact))
        marker="reference-seed:"+digest
        inserted=0
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute("SELECT 1 FROM state WHERE name=?",(marker,)).fetchone():
                return 0
            for key,data,compact in validated:
                if self.db.execute("SELECT 1 FROM refs WHERE key IN (?,?)",("local:"+key,"curated:"+key)).fetchone():
                    continue
                key="curated:"+key
                self._put(key,data,data["credit"],time.time(),True)
                self.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",
                                (json.dumps(compact),"curated-visual-only",key))
                self._index_terms(key,data,compact)
                inserted+=1
            self.db.execute("INSERT INTO state VALUES(?,1)",(marker,))
        return inserted

    def _remember_local(self,key,title):
        old=self.db.execute("SELECT payload FROM refs WHERE key=?",(key,)).fetchone()
        data=json.loads(old[0]) if old else dict(title=title,site="local",tags=[])
        if old:
            aliases=data.get("aliases",[])
            if title!=data["title"] and title not in aliases:
                data["aliases"]=(aliases+[title[:160]])[-12:]
            else:
                return
        self._put(key,data,key,time.time(),old is None)

    def register_local(self,path,style,*,source_group=None):
        """One explicitly supplied reference; an optional cohort needs explicit review."""
        if source_group is not None and not valid_source_group(source_group): return False
        path=Path(path)
        with path.open("rb") as f: key="local:"+hashlib.file_digest(f,"sha256").hexdigest()
        with self.db:
            if source_group is not None:
                prior=self.db.execute("SELECT payload,mode,profile FROM refs WHERE key=?",(key,)).fetchone()
                if prior:
                    group=measured_group(json.loads(prior["payload"]),prior["mode"],prior["profile"])
                    if group and group!=source_group: return False
            self._remember_local(key,path.stem)
        return self.profile(key,style,"local-authorized",source_group=source_group)

    def ingest_local(self,root,measure,limit=4,progress=None,refresh_semantics=False):
        """Read only explicitly configured local library files; hash once, never copy.

        Rotate bounded attempts so unreadable files cannot starve the rest.
        When the local vision model is ready, revisit previously measured files
        that were analyzed without a subject description.
        """
        root=Path(root)
        if not root.is_dir() or limit<=0: return 0
        paths=[p for p in sorted(root.iterdir()) if not p.is_symlink() and p.is_file()
               and p.suffix.casefold() in (".mp4",".mov",".webm",".mkv")]
        if not paths: return 0
        cursor="local-scan:"+hashlib.sha256(str(root.resolve()).encode()).hexdigest()
        state=self.db.execute("SELECT value FROM state WHERE name=?",(cursor,)).fetchone()
        offset=(state[0] if state else 0)%len(paths)
        count=0
        for i in range(len(paths)):
            if count>=limit: break
            pos=(offset+i)%len(paths)
            path=paths[pos]
            try:
                stat=path.stat()
                cache_key=cursor+":"+path.name
                row=self.db.execute("SELECT size,mtime,key FROM local_files WHERE path=?",(cache_key,)).fetchone()
                if row and tuple(row[:2])==(stat.st_size,stat.st_mtime_ns):
                    key=row["key"]
                else:
                    with path.open("rb") as f: key="local:"+hashlib.file_digest(f,"sha256").hexdigest()
                record=self.db.execute("SELECT profile FROM refs WHERE key=?",(key,)).fetchone()
                if record and record[0]:
                    existing=json.loads(record[0])
                    with self.db:
                        self._remember_local(key,path.stem)
                        self.db.execute("INSERT OR REPLACE INTO local_files VALUES(?,?,?,?)",(cache_key,stat.st_size,stat.st_mtime_ns,key))
                    if not refresh_semantics or existing.get("ai",{}).get("content"): continue
                else:
                    existing={}
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)",(cursor,(pos+1)%len(paths)))
                if progress: progress("Learning techniques from authorized local reference "+path.stem[:50])
                count+=1
                style=measure(path)
                candidate=compact_profile(style,True)
                if not candidate or (existing and not candidate.get("ai",{}).get("content")): continue
                with self.db:
                    self._remember_local(key,path.stem)
                if self.profile(key,style,"local-authorized"):
                    with self.db: self.db.execute("INSERT OR REPLACE INTO local_files VALUES(?,?,?,?)",(cache_key,stat.st_size,stat.st_mtime_ns,key))
            except (OSError,ValueError,TypeError):
                continue
        return count

    def _has_grouped_evidence(self):
        return self.db.execute("""SELECT 1 FROM refs WHERE profile IS NOT NULL
            AND mode IN ('local-authorized','licensed-visual-only','curated-visual-only')
            AND json_type(payload,'$.source_group')='text' LIMIT 1""").fetchone() is not None

    def retrieve(self,query,limit=16,measured=False,*,diverse=True,_admission=None,_query_words=None):
        """Rank individually searchable references; measured priors get one vote per reviewed cohort.

        Metadata discovery retains its old creator cap only. A review caller
        can opt out of cohort balancing for individual measured works; normal
        style callers never do. No title/tag similarity invents provenance.
        """
        if limit<=0: return []
        words=sorted(tokens(query))[:24] if _query_words is None else list(_query_words)[:96]
        if not words: return []
        marks=",".join("?" for _ in words)
        clause=" AND r.profile IS NOT NULL" if measured else ""
        balanced=measured and diverse and self._has_grouped_evidence()
        # A long cohort must not consume the pre-ranking candidate cap; retain
        # the historical bound when there are no explicit measured cohorts.
        cap="" if balanced or _admission is not None else " LIMIT 2000"
        rows=self.db.execute(f"""SELECT r.*,count(*) matches FROM terms t JOIN refs r USING(key)
            WHERE t.token IN ({marks}) {clause} GROUP BY r.key
            ORDER BY matches DESC,r.updated DESC{cap}""",words).fetchall()
        scored=[]
        # When a measured example matches several brief terms, a lone
        # shared adjective (e.g. "bright") is not comparable evidence.
        # Such examples can still inspire through general_profiles, but
        # must not silently change the measured style or pacing prior.
        # Gate before lexical thresholding and cohort/creator caps: a highly
        # ranked but unrelated profile must not crowd out relevant evidence.
        if _admission is not None:
            rows=[r for r in rows if r["profile"] and _admission(dict(json.loads(r["payload"]),
                  profile=exposed_profile(json.loads(r["profile"]),r["mode"]),mode=r["mode"]))]
        strongest=rows[0]["matches"] if rows else 0
        min_matches=max(2, math.ceil(strongest/2)) if measured and strongest>=2 else 1
        for r in rows:
            data=json.loads(r["payload"]); matches=r["matches"]
            if matches<min_matches:
                continue
            # Raw views are only a weak proxy. Relevance dominates popularity.
            views=finite(data.get("views")); likes=finite(data.get("likes"))
            try:
                age=max(1.,(time.time()-time.mktime(time.strptime(str(data.get("uploaded")),"%Y%m%d")))/86400)
            except (ValueError,TypeError,OverflowError):
                age=365.
            merit=4*matches/len(words)+.12*math.log10(1+max(0,views)/math.sqrt(age))+min(.25,likes/max(1,views))
            if r["mode"]=="local-authorized": merit+=.2
            if data.get("preferred"): merit+=.35
            # Explicit individual review must distinguish numbered titles
            # even when one-character date/episode tokens are ignored.
            if measured and not diverse and " ".join(str(query).casefold().split())==" ".join(str(data.get("title","")).casefold().split()):
                merit+=5.
            scored.append((merit,r["creator"],dict(data,key=r["key"],mode=r["mode"],
                profile=exposed_profile(json.loads(r["profile"]),r["mode"]) if r["profile"] else None,relevance=matches)))
        result=[]; creators={}; groups=set()
        for _,creator,data in sorted(scored,key=lambda x:(-x[0],x[2]["key"])):
            group=measured_group(data,data.get("mode"),data.get("profile")) if balanced else None
            if creators.get(creator,0)>=2 or (group and group in groups): continue
            result.append(data);creators[creator]=creators.get(creator,0)+1
            if group: groups.add(group)
            if len(result)>=limit: break
        return result

    def retrieve_style(self,query,*,topic="",brief="",subject="",limit=12):
        """Automatic edit priors require measured subject/technique evidence.

        Raw retrieval remains available for explicitly requested individual
        reference lookup and metadata exploration; it is not content proof.
        """
        required=reference_admission.anchors(topic,brief,subject)
        if not required:
            return []
        return self.retrieve(query,limit=limit,measured=True,
                             _admission=lambda row: reference_admission.permits(row,required),
                             _query_words=reference_admission.lookup_terms(required))

    def route_style(self,query,*,topic="",brief="",subject="",limit=12,advisory_limit=3):
        """Separate quantitative votes from unverified topical suggestions.

        Keep the measured source facts for audit; a rejected lexical example
        never becomes a subject or identity match through popularity/title.
        """
        intent=reference_admission.route_intent(topic,brief,subject)
        if intent["kind"] in ("explicit style-only","subject/scene evidence"):
            matched=self.retrieve(query,limit=limit,measured=True,
                _admission=lambda row: reference_admission.route_permits(row,intent),
                _query_words=reference_admission.lookup_terms(intent["required"]|intent["context"]))
        else:
            matched=[]
        excluded={e["key"] for e in matched}
        grouped={measured_group(e,e.get("mode"),e.get("profile")) for e in matched}-{None}
        advisory=[]
        if advisory_limit>0 and (topic or subject):
            for e in self.retrieve(str(topic or subject),limit=12,measured=True):
                group=measured_group(e,e.get("mode"),e.get("profile"))
                if e["key"] in excluded or (group and group in grouped): continue
                if reference_admission.route_permits(e,intent): continue  # extra valid but not selected is not rejected evidence
                advisory.append(e);excluded.add(e["key"])
                if group: grouped.add(group)
                if len(advisory)>=advisory_limit: break
        general=self.general_profiles(exclude=list(excluded),limit=max(0,advisory_limit-len(advisory)))
        return dict(matched=matched,advisory=advisory,general=general,kind=intent["kind"],reason=intent["reason"],
                    required=sorted(intent["required"]),context=sorted(intent["context"]))

    def mark_preferred(self,url):
        # Preference is not fabricated popularity. Only mark an indexed row.
        with self.db:
            r=self.db.execute("SELECT key,payload FROM refs WHERE json_extract(payload,'$.url')=?",(url,)).fetchone()
            if r:
                data=json.loads(r["payload"]);data["preferred"]=True
                self.db.execute("UPDATE refs SET payload=? WHERE key=?",(json.dumps(data),r["key"]))

    def general_profiles(self,exclude=(),limit=4):
        if limit<=0: return []
        exclude=set(exclude)
        groups=set()
        balanced=self._has_grouped_evidence()
        if balanced:
            for key in exclude:
                r=self.db.execute("SELECT payload,mode,profile FROM refs WHERE key=?",(key,)).fetchone()
                if r:
                    group=measured_group(json.loads(r["payload"]),r["mode"],r["profile"])
                    if group: groups.add(group)
        cap="" if balanced else " LIMIT 200"
        rows=self.db.execute("SELECT * FROM refs WHERE profile IS NOT NULL ORDER BY updated DESC"+cap)
        result=[]; creators=set()
        for r in rows:
            if r["key"] in exclude or r["creator"] in creators: continue
            data=json.loads(r["payload"])
            group=measured_group(data,r["mode"],r["profile"])
            if group and group in groups: continue
            result.append(dict(data,key=r["key"],mode=r["mode"],profile=exposed_profile(json.loads(r["profile"]),r["mode"]),relevance=0))
            creators.add(r["creator"])
            if group: groups.add(group)
            if len(result)>=limit: break
        return result

    def cohort_stats(self):
        """Work count stays distinct; only explicit groups collapse potential style votes."""
        groups=set(); grouped=ungrouped=0
        for r in self.db.execute("SELECT mode,json_extract(payload,'$.source_group') AS source_group FROM refs WHERE profile IS NOT NULL"):
            group=measured_group({"source_group":r["source_group"]},r["mode"],True)
            if group:
                groups.add(group);grouped+=1
            else: ungrouped+=1
        return dict(groups=len(groups),grouped_works=grouped,ungrouped_works=ungrouped,
                    vote_units=len(groups)+ungrouped)

    def stats(self):
        r=self.db.execute("SELECT count(*),sum(profile IS NOT NULL) FROM refs").fetchone()
        return dict(indexed=int(r[0]),measured=int(r[1] or 0))

    def next_genre(self):
        with self.db:
            row=self.db.execute("SELECT value FROM state WHERE name='genre'").fetchone()
            i=row[0] if row else 0
            self.db.execute("INSERT OR REPLACE INTO state VALUES('genre',?)",(i+1,))
        return GENRES[i % len(GENRES)]
