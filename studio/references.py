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

from .cut_evidence import source_binding, same_binding

REFERENCE_BYTE_BINDING = "sha256-stat-before-after-v1"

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
STILL_OBSERVATION_TEXT = ("why_good", "text", "text_style", "color", "content")


def valid_sample_times(value):
    """Exact bounded source-second coordinates, never supplied by the model."""
    if not isinstance(value, list) or not 1 <= len(value) <= 9:
        return None
    if not all(type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 86400 for x in value):
        return None
    times = [round(float(x), 3) for x in value]
    return times if all(a < b for a, b in zip(times, times[1:])) else None


def still_advice_profile(profile):
    """Use measured metrics plus advisory visible observations, not guessed motion.

    Keep historical observations in the index/seed for audit and retrieval.
    Sparse stills do not establish transition/effect intensity, authored
    temporal techniques or full-work structure. Do not feed those legacy
    model claims to the director as evidence; never replace by invented zeros.
    """
    result = dict(profile)
    ai = profile.get("ai")
    if isinstance(ai, dict):
        safe = {k: ai[k] for k in STILL_OBSERVATION_TEXT + ("sample_progression", "sample_times") if k in ai}
        if safe:
            result["ai"] = safe
        else:
            result.pop("ai", None)
    return result

MEASURED_MODES = frozenset(("local-authorized","licensed-visual-only","curated-visual-only"))


# Extra safety for an actual user visual brief, not generic lexical research.
# These are explicit domain/role terms, never names, popularity or exact
# identity/scene proof. No source-specific ranking thresholds or new aliases.
_AUTO_SUBJECT=re.compile(r"\b(?:cars?|automotive|automobiles?|lowriders?|supercars?|hypercars?)\b",re.I)
_ANALOG_PREFIX=re.compile(r"\b(?:like|inspired by|style of|aesthetic of|music by|song by|soundtrack by|audio from|soundtrack from|song from|track from|music from|set to|cut to)\s+(?:a |an |the )?$",re.I)
_ANALOG_SUFFIX=re.compile(r"^\s*[- ]?\s*(?:inspired|style|aesthetic|vibe|soundtrack|audio|song|track|lyrics)\b",re.I)
_SECONDARY_AUTO=re.compile(r"\b(?:with|alongside|beside|behind)\s+(?:a |an |the )?$",re.I)
_RAP_SUBJECT_PREFIX=re.compile(r"\b(?:of|about|tribute to|profile of|portrait of|story of|documentary about)\s+(?:a |an |the )?$",re.I)
_RAP_SUBJECT_SUFFIX=re.compile(r"^\s*(?:portrait|documentary|biography|tribute|memorial|visuals?|footage|montage|edit|showcase)\b",re.I)


def visual_domain_admitted(query,row):
    """Abstain on explicitly incompatible direct user visual reference votes.

    This is deliberately separate from historical lexical/discovery and scene
    evaluation: a shared word such as 'night' or 'artist' is not automotive or
    rap subject evidence. Broad mixed-sport, secondary-object and style/audio
    cues are not treated as a new primary visual domain. A car-domain match
    still cannot establish nighttime, vehicle model, identity or quality.
    """
    from studio import sports_scene,vocal_scene
    q=sports_scene.positive_request(str(query))
    for m in re.finditer(r"\b"+vocal_scene.ROLE+r"\b",q,re.I):
        prefix=q[max(0,m.start()-64):m.start()];suffix=q[m.end():m.end()+64]
        if (_ANALOG_PREFIX.search(prefix) or _ANALOG_SUFFIX.match(suffix)
                or vocal_scene.AUDIO_PREFIX.search(prefix) or vocal_scene.AUDIO_SUFFIX.match(suffix)):
            continue
        # A requested artist role as subject is not just vocal action. It may
        # be a named person's portrait/tribute; no name is hardcoded and the
        # current source-bound rap registry cannot establish even that role.
        if (m.start()==0 or not suffix.strip() or _RAP_SUBJECT_PREFIX.search(prefix)
                or _RAP_SUBJECT_SUFFIX.match(suffix)):
            return False
    families=sports_scene.present(q,sports_scene.FAMILIES)
    if families-{"motorsport"}:return True  # don't force mixed sporting briefs into car-only coverage
    primary=False
    for m in _AUTO_SUBJECT.finditer(q):
        before=q[max(0,m.start()-64):m.start()];after=q[m.end():m.end()+64]
        if _ANALOG_PREFIX.search(before) or _ANALOG_SUFFIX.match(after) or _SECONDARY_AUTO.search(before):continue
        primary=True;break
    if not primary:return True
    if not isinstance(row,dict):return False
    tags=row.get("tags");tags=tags if isinstance(tags,list) else []
    primary_label=" ".join([str(row.get("title") or ""),*(str(x) for x in tags if isinstance(x,str))])
    profile=row.get("profile");profile=profile if isinstance(profile,dict) else {}
    ai=profile.get("ai");ai=ai if isinstance(ai,dict) else {}
    observed=ai.get("content");observed=observed if isinstance(observed,str) else ""
    if row.get("mode")=="local-authorized":
        # Explicit owner reference naming is an owner choice, not visual
        # verification. Preserve it without inferring the requested identity.
        aliases=row.get("aliases");aliases=aliases if isinstance(aliases,list) else []
        return bool(_AUTO_SUBJECT.search(primary_label+" "+" ".join(x for x in aliases if isinstance(x,str))) or _AUTO_SUBJECT.search(observed))
    return bool(row.get("mode") in ("curated-visual-only","licensed-visual-only")
                and _AUTO_SUBJECT.search(primary_label) and _AUTO_SUBJECT.search(observed))



def prompt_profiles(inspiration, limit=4):
    """Only direct measured evidence enters automatic creative prompts.

    Keep cross-style and scene-unestablished context in the reference/audit
    report. A possible technique analogy is not an applicable style vote or
    an objective target for a candidate judge. Scoped/discovery-only records
    are not silently promoted, even if they carry a plausible title or label.
    """
    if (type(limit) is not int or limit <= 0 or not isinstance(inspiration,dict)
            or inspiration.get("learned") is not True
            or type(inspiration.get("watched")) is not int or inspiration["watched"]<=0):
        return []
    rows=inspiration.get("reference_profiles")
    if not isinstance(rows,list):return []
    return [p for p in rows if isinstance(p,dict) and p.get("relevance")=="brief match"
            and isinstance(p.get("mode"),str) and p["mode"] in MEASURED_MODES and not p.get("scene_admission")
            and isinstance(p.get("techniques"),dict) and p["techniques"]][:min(limit,inspiration["watched"])]

BUNDLED_REFERENCE_SHA256 = "758bed43dfcdfc37a4cd3b470f32cbb88ae3db5e61b246bda27347e8a75381a4"  # pragma: allowlist secret
# Exact model already independently verified on the hosted content-only pilot.
# A future model pin needs its own reviewed migration; never trust a tag alone.
SEED_CONTENT_MODEL = "qwen3-vl:4b-instruct"
SEED_CONTENT_MODEL_SHA256 = "84f7ed8042fa7cdbd902f7dcb7d0370e032095047cc3244179f263b77b5bc318"  # pragma: allowlist secret


def _content_sample_scope(times, windows):
    """The current curated observation takes nine actual quarter-second stills.

    Long works contribute three stills per recorded window; the whole short
    single-window case contributes nine. No sample may lie in an unsampled
    gap, or at a made-up fractional position between the captured frames.
    Attribution/identity and continuous motion are not established by this.
    """
    times=valid_sample_times(times)
    if times is None or len(times)!=9 or len(windows) not in (1,3):
        return False
    count=[0]*len(windows)
    for t in times:
        owners=[i for i,(a,b) in enumerate(windows) if a-.001<=t<=b+.001]
        if len(owners)!=1:
            return False
        i=owners[0]; a=windows[i][0]
        offset=(t-a)*4
        if abs(offset-round(offset))>.008:  # independently rounded source seconds
            return False
        count[i]+=1
    return all(n==9//len(windows) for n in count)


def _pinned_content_observation(origin, profile, windows):
    ai=profile.get("ai")
    return (origin.get("model")==SEED_CONTENT_MODEL
            and origin.get("observation_model_sha256")==SEED_CONTENT_MODEL_SHA256
            and type(origin.get("observation_run")) is int and origin["observation_run"]>0
            and bool(re.fullmatch(r"[a-f0-9]{40}",origin.get("observation_commit") or ""))
            and "title-blind" in origin.get("scope", "").casefold()
            and "still" in origin.get("scope", "").casefold()
            and isinstance(ai,dict) and set(ai)=={"content","sample_times"}
            and isinstance(ai["content"],str) and ai["content"].strip().casefold() not in ("","unknown")
            and _content_sample_scope(ai["sample_times"],windows))


def _same_json(left,right):
    """Compare normalized payload/profile values, including numeric types."""
    return json.dumps(left,sort_keys=True,separators=(",",":"),allow_nan=False)==json.dumps(right,sort_keys=True,separators=(",",":"),allow_nan=False)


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
        if "sample_times" in ai:
            times=valid_sample_times(ai["sample_times"])
            if times is None:
                # Preserve independent numeric evidence; ambiguous coordinates
                # cannot be presented as a grounded visual observation.
                result.pop("ai",None)
            else:
                result["ai"]["sample_times"]=times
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

    def profile(self,key,style,mode,*,source_group=None,_measurement_byte_bound=False):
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
        if mode=="local-authorized":
            if _measurement_byte_bound:
                payload["measurement_byte_binding"]=REFERENCE_BYTE_BINDING
            else:
                # A replacement unbound import cannot inherit evidence of
                # an earlier observation against the same source digest.
                payload.pop("measurement_byte_binding",None)
        with self.db:
            # Discovery never sets this field. Only a successful explicit
            # measured registration may add a cohort; ordinary refresh keeps it.
            if source_group is not None or mode=="local-authorized":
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
        times=compact.get("ai",{}).get("sample_times")
        if times and any(not any(a-.001 <= t <= b+.001 for a,b in windows) for t in times):
            compact.pop("ai",None)  # numeric windows survive; visual observation abstains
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

    def _enrich_existing_seed(self,key,row,data,compact):
        """Fill only a still-identical, previously bundled numeric-only row.

        Owner/custom/preferred rows, old semantic observations, altered
        measurement/attribution, and ambiguous provenance remain untouched.
        Called only in the same seed transaction as index-term updates.
        """
        try:
            if row["mode"]!="curated-visual-only" or row["creator"]!=data["credit"] or not row["profile"]:
                return False
            previous=json.loads(row["payload"]); old_style=json.loads(row["profile"])
            if not isinstance(previous,dict) or not isinstance(old_style,dict) or "ai" in old_style:
                return False
            old_origin=previous.get("seed_provenance"); new_origin=data["seed_provenance"]
            old_base={k:v for k,v in previous.items() if k!="seed_provenance"}
            new_base={k:v for k,v in data.items() if k!="seed_provenance"}
            if "preferred" in old_base or "preferred" in new_base or not _same_json(old_base,new_base):
                return False
            required={"measured_on","model","validation_run","source_commit","scope","observation_run","observation_commit"}
            if not isinstance(old_origin,dict) or set(old_origin)!=required:
                return False
            if any(old_origin[k] is not None for k in ("model","observation_run","observation_commit")):
                return False
            if not isinstance(old_origin["scope"],str) or "numeric" not in old_origin["scope"].casefold() or "no model" not in old_origin["scope"].casefold():
                return False
            if any(not _same_json(old_origin[k],new_origin[k]) for k in ("measured_on","validation_run","source_commit")):
                return False
            if not _same_json(old_style,{k:v for k,v in compact.items() if k!="ai"}):
                return False
            if not _pinned_content_observation(new_origin,compact,data["sample_windows"]):
                return False
        except (ValueError,TypeError,KeyError):
            return False
        # Preserve numeric values, source group, attribution, creator, and
        # original update ordering. Add actual observed content only.
        payload=dict(previous,seed_provenance=new_origin)
        profile=dict(old_style,ai=compact["ai"])
        self.db.execute("UPDATE refs SET payload=?,profile=? WHERE key=?",(json.dumps(payload,ensure_ascii=True),json.dumps(profile),key))
        self._index_terms(key,payload,profile)
        return True

    def bootstrap_seed(self):
        """Install reviewed bundled visual evidence; safely fill missing content.

        Existing user records are authoritative. Only identical former bundled
        numeric-only records can gain the new explicitly pinned observation.
        Validate the complete file before beginning the database transaction.
        """
        self.seed_enriched=0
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
            if "observation_model_sha256" in declared:
                origin["observation_model_sha256"]=declared["observation_model_sha256"]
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
            # Legacy evidence without coordinates remains as it was. New
            # coordinate-bearing records must never claim unmeasured gaps.
            if "sample_times" in ai and any(not any(a-.001<=t<=b+.001 for a,b in measured) for t in ai["sample_times"]):
                raise ValueError("Bundled observation outside measured windows")
            if "observation_model_sha256" in origin and not _pinned_content_observation(origin,compact,measured):
                raise ValueError("Invalid pinned bundled content observation")
            # A contact sheet is diagnostic, not layout in the reference video.
            # Keep the raw model evidence in the bundle, but omit any purported
            # grid structure from the advice sent to the creative director.
            if re.search(r"\b(grid|contact sheet|tiles?)\b",ai.get("structure",""),re.I):
                compact["ai"].pop("structure",None)
            data={k:v for k,v in data.items() if k != '_hash_note'}
            data=dict(data,seed_provenance=origin)
            validated.append((key,data,compact))
        marker="reference-seed:"+digest
        inserted=enriched=0
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute("SELECT 1 FROM state WHERE name=?",(marker,)).fetchone():
                return 0
            was_seeded=bool(self.db.execute("SELECT 1 FROM state WHERE name LIKE 'reference-seed:%' LIMIT 1").fetchone())
            for key,data,compact in validated:
                if self.db.execute("SELECT 1 FROM refs WHERE key=?",("local:"+key,)).fetchone():
                    continue  # owner-local content is authoritative even when hashes agree
                key="curated:"+key
                existing=self.db.execute("SELECT * FROM refs WHERE key=?",(key,)).fetchone()
                if existing:
                    if was_seeded and self._enrich_existing_seed(key,existing,data,compact):
                        enriched+=1
                    continue
                self._put(key,data,data["credit"],time.time(),True)
                self.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",
                                (json.dumps(compact),"curated-visual-only",key))
                self._index_terms(key,data,compact)
                inserted+=1
            self.db.execute("INSERT INTO state VALUES(?,1)",(marker,))
        self.seed_enriched=enriched
        return inserted  # enriched works were already counted; never inflate library size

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

    def register_local(self,path,style,*,source_group=None,measurement_binding=None):
        """One explicitly supplied reference; an optional cohort needs explicit review.

        A caller performing an observation must supply its pre-measurement
        binding to attest immutable bytes. The older direct-import contract
        remains usable but cannot attest observation-time byte identity.
        """
        if source_group is not None and not valid_source_group(source_group): return False
        path=Path(path)
        if measurement_binding is None:
            binding=source_binding(path)
        else:
            binding=measurement_binding
            if not same_binding(path,binding):return False
        key="local:"+binding[2]
        with self.db:
            if source_group is not None:
                prior=self.db.execute("SELECT payload,mode,profile FROM refs WHERE key=?",(key,)).fetchone()
                if prior:
                    group=measured_group(json.loads(prior["payload"]),prior["mode"],prior["profile"])
                    if group and group!=source_group: return False
            self._remember_local(key,path.stem)
        return self.profile(key,style,"local-authorized",source_group=source_group,
                            _measurement_byte_bound=measurement_binding is not None)

    def ingest_local(self,root,measure,limit=4,progress=None,refresh_semantics=False):
        """Read only explicitly configured local library files; never copy.

        A current path association requires an exact fingerprint, never just
        cached size/mtime. A successful new observation must agree with the
        same source binding before/after measuring. Stored work records remain
        historical observations by recorded content digest, not a current
        file availability or byte identity claim. Rotate bounded fingerprint/measurement work
        so unchanged or failed paths cannot starve the rest.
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
        # Fingerprinting an unchanged large library on every edit is not
        # necessary: it stores historical measured works, not current media
        # availability. Every checked path is nevertheless rehashed exactly.
        for i in range(min(len(paths),max(16,4*limit))):
            if count>=limit: break
            pos=(offset+i)%len(paths)
            path=paths[pos]
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)",(cursor,(pos+1)%len(paths)))
            try:
                if path.is_symlink():continue
                binding=source_binding(path)
                key="local:"+binding[2]
                cache_key=cursor+":"+path.name
                size,mtime=binding[1][2:4]
                record=self.db.execute("SELECT profile FROM refs WHERE key=?",(key,)).fetchone()
                if record and record[0]:
                    existing=json.loads(record[0])
                    # No path hash cache is used as authorization. This path
                    # was just fingerprinted, so it may be an actual alias.
                    with self.db:
                        self._remember_local(key,path.stem)
                        self.db.execute("INSERT OR REPLACE INTO local_files VALUES(?,?,?,?)",(cache_key,size,mtime,key))
                    if not refresh_semantics or existing.get("ai",{}).get("content"): continue
                else:
                    existing={}
                if progress: progress("Learning techniques from authorized local reference "+path.stem[:50])
                count+=1
                style=measure(path)
                candidate=compact_profile(style,True)
                if not candidate or (existing and not candidate.get("ai",{}).get("content")): continue
                if self.register_local(path,style,measurement_binding=binding):
                    with self.db:self.db.execute("INSERT OR REPLACE INTO local_files VALUES(?,?,?,?)",(cache_key,size,mtime,key))
            except (OSError,ValueError,TypeError):
                continue
        return count

    def _has_grouped_evidence(self):
        return self.db.execute("""SELECT 1 FROM refs WHERE profile IS NOT NULL
            AND mode IN ('local-authorized','licensed-visual-only','curated-visual-only')
            AND json_type(payload,'$.source_group')='text' LIMIT 1""").fetchone() is not None

    def retrieve(self,query,limit=16,measured=False,*,diverse=True,scene_filter=True):
        """Rank individually searchable references; measured priors get one vote per reviewed cohort.

        Metadata discovery retains its old creator cap only. A review caller
        can opt out of cohort balancing for individual measured works; normal
        style callers never do. No title/tag similarity invents provenance.
        Explicit sports-scene safety gates only direct, diverse measured results
        after the exact lexical ranking and limit. Raw lexical/individual evidence
        is available for advisory display and independently frozen review controls.
        """
        if limit<=0: return []
        words=sorted(tokens(query))[:24]
        if not words: return []
        marks=",".join("?" for _ in words)
        clause=" AND r.profile IS NOT NULL" if measured else ""
        balanced=measured and diverse and self._has_grouped_evidence()
        # A long cohort must not consume the pre-ranking candidate cap; retain
        # the historical bound when there are no explicit measured cohorts.
        cap="" if balanced else " LIMIT 2000"
        rows=self.db.execute(f"""SELECT r.*,count(*) matches FROM terms t JOIN refs r USING(key)
            WHERE t.token IN ({marks}) {clause} GROUP BY r.key
            ORDER BY matches DESC,r.updated DESC{cap}""",words).fetchall()
        scored=[]
        # When a measured example matches several brief terms, a lone
        # shared adjective (e.g. "bright") is not comparable evidence.
        # Such examples can still inspire through general_profiles, but
        # must not silently change the measured style or pacing prior.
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
        if measured and diverse and scene_filter:
            from studio.sports_scene import direct_admitted
            result=[row for row in result if direct_admitted(query,row)]
        return result

    def route_measured_scene(self,query,limit=12,*,scene_query=None,visual_domain=False):
        """Keep exact ranked measured candidates, withhold incompatible direct priors.

        Only explicit user topic/brief should establish scene requirements; a
        soundtrack title or speculative discovery query must not invent one.
        Candidates withheld for a scene mismatch can be shown as content-only
        advisory evidence, never as applicable numerical/style votes. The
        actual user visual-brief caller enables a separate conservative domain
        guard; frozen lexical/scene-only research retains its historical scope.
        """
        from studio.sports_scene import direct_admitted
        rows=self.retrieve(query,limit=limit,measured=True,scene_filter=False)
        q=query if scene_query is None else scene_query
        direct=[];advisory=[]
        for row in rows:
            (direct if direct_admitted(q,row) and (not visual_domain or visual_domain_admitted(q,row)) else advisory).append(row)
        return direct,advisory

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
