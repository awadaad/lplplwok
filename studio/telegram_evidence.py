"""Owner-only, read-only Telegram evidence inventory; no discovery or editing work."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import sqlite3
import time

from studio import discovery, references

# Query vocabulary, not a claim that the retrieved edits belong to that genre.
# Use the production lexical retrieval rather than inventing category labels.
GENRE_QUERIES = {
    'rap':'rap rapper hiphop hip-hop emcee',
    'cars':'car cars automotive automobile racing drift motorsport',
    'football':'football soccer NFL FIFA goal quarterback',
    'basketball':'basketball NBA dunk hoop',
    'sports':'sport sports athlete athletics race football basketball olympic',
    'gym':'gym fitness bodybuilding weightlifting powerlifting workout',
    'anime':'anime animation manga animated',
    'cinema':'film cinema cinematic movie television drama',
    'fashion':'fashion runway clothing makeup wardrobe model',
    'travel':'travel tourism landscape scenery journey',
    'story':'story storytelling emotional family narrative',
    'gaming':'gaming gamer gameplay esports videogame',
    'dance':'dance dancing dancer choreography ballet',
    'vfx':'typography VFX compositing effects lettering motion graphics',
    'documentary':'documentary interview educational reportage',
    'other':'experimental abstract short film montage',
}
LIMIT=12
MAX_MEASURED_ROWS=100000
MAX_HITS=100000
MODES=('local-authorized','curated-visual-only','licensed-visual-only')
HEX64=re.compile(r'[a-f0-9]{64}\Z')
REVIEW_UNAVAILABLE=("Verified delivery review is not available for this owner and bot yet. "
    "A saved or pending edit is not proof of delivery. No latest acknowledged preview can be verified.")


def review_report(outbox, chat, bot):
    """Report only persisted acknowledgement for the exact owning private chat."""
    try:
        data=outbox.latest_receipt(chat,bot) if outbox is not None else None
    except (OSError,ValueError,TypeError,AttributeError,sqlite3.Error):
        return REVIEW_UNAVAILABLE
    if data is None:
        return REVIEW_UNAVAILABLE
    r=data["review"]
    def count(value):
        return "unavailable" if value is None else str(value)
    def flag(value):
        return "unavailable" if value is None else ("yes" if value else "no")
    f,m,faults,refs=r["flags"],r["counts"],r["faults"],r["references"]
    lines=["Most recent locally recorded, Telegram-acknowledged preview (not proof it was watched)",
        f"Message #{data['message']} · job {r['job']}",
        f"Exact preview SHA-256: {r['preview_sha'][:16]}… · HQ master SHA-256: {r['master_sha'][:16]}…",
        f"Selected candidate slot {r['winner']+1}; {r['trials']} completed, {count(m['failed_trials'])} failed.",
        f"Selected master QC: black {count(faults['black'])}, frozen {count(faults['frozen'])}, "
        f"flashcut {count(faults['flashcut'])}, soft {count(faults['soft'])}, repeat {count(faults['repeat'])}; "
        f"story/chronology warnings {count(m['story_lost'])}.",
        f"Measured AV length gap: {count(r['av_gap_s'])} s · over-full-scale samples: {count(m['over_full_scale'])}",
        f"Degraded: {flag(f['degraded'])} · decoded silence: {flag(f['silent'])} · intentional silence: {flag(f['intentional_silence'])} "
        f"· selected soundtrack verified: {flag(f['soundtrack_verified'])} · repair accepted: {flag(f['repair_accepted'])}.",
        f"Reference evidence for this render: {count(refs['found'])} discovery results, {count(refs['read'])} metadata read, "
        f"{count(refs['watched'])} measured matches retrieved. These are not quality votes.",
        "These are measured master diagnostics, not independent human preference or proof of quality. "
        "Pending uploads, older untracked sends and other channels are not counted. No media or external lookup was started."]
    required=r.get("required_story")
    if isinstance(required,dict):
        extra=[]
        if required["narrative_requested"]:
            extra.append(f"Requested narrative anchor evidence: {required['anchors_verified']}/"
                         f"{required['anchors_required']} verified; {required['unverified_checks']} required checks unverified."
                         + (f" Action-point evidence {required['impulses_verified']}/{required['impulses_required']}."
                            if required['impulses_required'] else ""))
        if required["chronology_requested"]:
            label={"consistent":"grounded source order verified","unverified":"unverified",
                   "violation":"measured source-order backtracking"}[required["chronology_status"]]
            extra.append(f"Requested chronology: {label} (not independent factual event semantics).")
        lines[5:5]=extra
    return "\n".join(lines)


def owner_only(chat, cfg, allowed):
    """The dispatcher also requires sender == private chat. A shared ACL is not ownership."""
    if type(chat) is not int or chat<=0 or not isinstance(cfg,dict):
        return False
    allowed=allowed or set()
    if allowed and str(chat) not in allowed:
        return False
    owner=cfg.get('owner')
    if owner is not None:
        return type(owner) is int and owner==chat and cfg.get('owner_chat',chat)==chat
    return len(allowed)==1 and str(chat) in allowed


@contextmanager
def _read_only(path):
    # Never construct Index/Catalog: their constructors migrate/prune files.
    # mode=ro fails on missing paths; do not make a directory or initialize a DB.
    p=Path(path)
    if not p.is_file():
        raise FileNotFoundError
    with _closing_connection(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',
                                             uri=True,timeout=.2)) as db:
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        deadline=time.monotonic()+3.0
        db.set_progress_handler(lambda: int(time.monotonic()>deadline),1000)
        yield db


@contextmanager
def _closing_connection(db):
    try: yield db
    finally: db.close()


class ReadOnlyIndex(references.Index):
    """Reuse actual measured retrieval without migrations, counts or writes."""
    def __init__(self,db): self.db=db


def _identity(key,payload,mode,profile):
    """Validate stored authority, not publication popularity or completeness."""
    if (mode not in MODES or not isinstance(key,str) or not isinstance(payload,dict)
            or not isinstance(profile,dict)):
        return None
    try:
        compact=references.compact_profile(profile,audio_allowed=mode=='local-authorized')
        if not compact:
            return None
        if mode in ('local-authorized','curated-visual-only'):
            prefix='local:' if mode=='local-authorized' else 'curated:'
            ident=key.removeprefix(prefix)
            if not key.startswith(prefix) or not HEX64.fullmatch(ident): return None
            if mode=='local-authorized' and payload.get('site')!='local': return None
            if mode=='curated-visual-only':
                if payload.get('site')!='curated' or payload.get('sha256')!=ident: return None
                for field in ('url','rights_url','title','credit','license'):
                    if not isinstance(payload.get(field),str) or not payload[field].strip(): return None
            return 'content:'+ident
        canon=references.canonical(payload)
        if not canon or key!=canon[0] or not references.visual_allowed(payload): return None
        return key
    except (AttributeError,TypeError,ValueError,KeyError,OverflowError):
        return None


def _recorded_scope(payload,mode,profile):
    """Stored scope only: do not infer coverage from duration or a filename."""
    dur=references.finite(payload.get('source_duration'),-1.)
    sampled=references.finite(profile.get('dur'),-1.)
    windows=payload.get('sample_windows')
    scope='unknown'
    # The reviewed curated importer records actual source windows. Older,
    # owner-local and provider profiles may have no explicit source clock.
    if (mode=='curated-visual-only' and 0<dur<=86400 and sampled>0
            and isinstance(windows,list) and 1<=len(windows)<=4):
        total=0.;last=0.;gapless=True;valid=True
        for w in windows:
            if not isinstance(w,list) or len(w)!=2:
                valid=False;break
            a,b=(references.finite(v,-1.) for v in w)
            if not (0<=a<b<=dur+.05 and a>=last-.001):
                valid=False;break
            if abs(a-last)>.001:gapless=False
            total+=b-a;last=b
        if valid and abs(total-sampled)<=.25 and sampled<=dur+.1:
            scope='full_sampled' if gapless and abs(last-dur)<=.1 and abs(sampled-dur)<=.1 else 'partial_sampled'
    bounded=(scope!='unknown' and references.finite(profile.get('pace_shots'))>=3
             and .5<=references.finite(profile.get('pace_coverage'),-1.)<=1
             and references.finite(profile.get('shot'))>0)
    return dict(scope=scope,bounded=bounded,group=references.measured_group(payload,mode,profile),ambiguous_group=False)


def _merge_scope(old,new):
    # Same exact content may be present as both a local and curated record.
    # Conflicting scope/cohort must not promote it to full or independent.
    if old is None:return new
    conflict=old['ambiguous_group'] or new['ambiguous_group'] or old['group']!=new['group']
    same_scope=old['scope']==new['scope']
    return dict(scope=old['scope'] if same_scope else 'unknown',
                bounded=bool(same_scope and old['bounded'] and new['bounded']),
                group=None if conflict else old['group'],ambiguous_group=conflict)


def _summarize_scope(selected):
    rows=list(selected.values());groups={r['group'] for r in rows if r['group'] and not r['ambiguous_group']}
    grouped=sum(bool(r['group']) and not r['ambiguous_group'] for r in rows)
    unknown_group=sum(r['ambiguous_group'] for r in rows)
    ungrouped=len(rows)-grouped-unknown_group
    return dict(works=len(rows),full_sampled=sum(r['scope']=='full_sampled' for r in rows),
                partial_sampled=sum(r['scope']=='partial_sampled' for r in rows),
                unknown_scope=sum(r['scope']=='unknown' for r in rows),
                bounded_cadence=sum(r['bounded'] for r in rows),groups=len(groups),
                grouped_works=grouped,ungrouped_works=ungrouped,ambiguous_group=unknown_group,
                policy_units=len(groups)+ungrouped)


def _read_measured(db,genre,brief):
    ids=set();legacy=set();valid_keys={};scope_by_id={}
    for i,r in enumerate(db.execute('SELECT key,payload,profile,mode FROM refs')):
        if i>=MAX_MEASURED_ROWS: raise ValueError('Inventory bound exceeded')
        try:
            payload=json.loads(r['payload'])
            if not isinstance(payload,dict): continue
            if r['profile'] is None and r['mode'] is None:
                canon=references.canonical(payload)
                if canon and canon[0]==r['key']: legacy.add(canon[0])
                continue
            profile=json.loads(r['profile']) if r['profile'] is not None else None
            ident=_identity(r['key'],payload,r['mode'],profile)
            if ident:
                ids.add(ident);valid_keys[r['key']]=ident
                scope_by_id[ident]=_merge_scope(scope_by_id.get(ident),_recorded_scope(payload,r['mode'],profile))
        except (ValueError,TypeError,AttributeError,KeyError,OverflowError):
            continue
    index=ReadOnlyIndex(db)
    def match(query):
        # The production selector enforces its own relevance/creator caps.
        # If a corrupt matching row breaks retrieval, report unavailable,
        # rather than quietly substitute fallback reference advice.
        try:
            rows=index.retrieve(query,limit=LIMIT,measured=True)
            selected={}
            for row in rows:
                ident=valid_keys.get(row.get('key'))
                p=row.get('profile')
                if ident and isinstance(p,dict):
                    selected.setdefault(ident,p)
            return {'matches':len(selected),
                    'pace':sum(references.finite(p.get('shot'))>0 for p in selected.values()),
                    'visual_content':sum(isinstance(p.get('ai'),dict) and
                        isinstance(p['ai'].get('content'),str) and
                        p['ai']['content'].strip().casefold() not in ('','unknown')
                        for p in selected.values())}
        except (ValueError,TypeError,AttributeError,KeyError,OverflowError,sqlite3.Error):
            return None
    def eligibility(query):
        """Topic-only preview of the actual user visual-brief gate; no search."""
        try:
            # Keep the genre bucket separate as before: only the supplied
            # visual text is routed, as an editor topic + query. The user can
            # include the actual subject/scene in this brief. This cannot
            # parse an entire job's options, music or downloaded footage.
            visual_query=query+' '+query+' edit'
            direct,withheld=index.route_measured_scene(visual_query,limit=LIMIT,
                scene_query=visual_query,visual_domain=True)
            general=index.general_profiles(exclude=[r['key'] for r in direct+withheld],limit=3)
            def identities(rows):
                return {valid_keys[r['key']] for r in rows if r.get('key') in valid_keys}
            yes=identities(direct);no=identities(withheld)-yes
            cross=identities(general)-yes-no
            return {'direct':_summarize_scope({i:scope_by_id[i] for i in yes}),
                    'withheld':len(no),'cross_style':len(cross)}
        except (ValueError,TypeError,AttributeError,KeyError,OverflowError,sqlite3.Error):
            return None
    genres={k:match(GENRE_QUERIES[k]) for k in ([genre] if genre else GENRE_QUERIES)}
    return {'measured':len(ids),'legacy_metadata':len(legacy),
            'coverage':_summarize_scope(scope_by_id),
            'genres':genres,'brief':match(brief) if brief else None,
            'eligibility':eligibility(brief) if brief else None}


def _read_discovery(db,genre,brief,now):
    if (db.execute('PRAGMA application_id').fetchone()[0],
            db.execute('PRAGMA user_version').fetchone()[0])!=(discovery.APP_ID,1):
        raise ValueError('Not a discovery database')
    cutoff=now-discovery.TTL
    all_ids=set();genres={k:set() for k in discovery.GENRES};subject_ids=set()
    valid_v={}
    # Catalog itself caps videos/hits; a stale timestamp is excluded without
    # calling prune, and neither public counts nor titles are copied to chat.
    sql='''SELECT v.id,v.title,v.channel_id,v.creator,v.views,v.likes,v.kind,v.provenance,
                  v.observed,h.genre,h.subject,h.cohort,h.observed AS hit_at,h.origin
           FROM hit h JOIN video v ON v.id=h.id WHERE v.observed>? AND h.observed>?
           AND v.observed<=? AND h.observed<=?'''
    for i,r in enumerate(db.execute(sql,(cutoff,cutoff,now,now))):
        if i>=MAX_HITS: raise ValueError('Catalog bound exceeded')
        try:
            vid=r['id'];scope=discovery._scope(r['genre'],r['subject'],r['cohort'])
            if scope!=(r['genre'],r['subject'],r['cohort']): continue
            if type(r['hit_at']) is not int or type(r['observed']) is not int: continue
            discovery._grant(r['origin'])
            if vid not in valid_v:
                payload=dict(id=vid,url=discovery._url(vid),title=r['title'],channel_id=r['channel_id'],
                     creator=r['creator'],views=r['views'],likes=r['likes'],kind=r['kind'],
                     provenance=r['provenance'],observed_at=discovery._iso(r['observed']),
                     genre=scope[0],subject=scope[1],cohort=scope[2])
                discovery._validate(payload,now)
                valid_v[vid]=True
            all_ids.add(vid);genres[scope[0]].add(vid)
            if genre and brief and scope[0]==genre and scope[1]==brief:
                subject_ids.add(vid)
        except (ValueError,TypeError,AttributeError,OverflowError,OSError):
            continue
    return {'total':len(all_ids),'genres':{k:len(v) for k,v in genres.items()},
            'exact_subject':len(subject_ids) if genre and brief else None}


def _read(path,reader):
    try:
        with _read_only(path) as db: return 'available',reader(db)
    except FileNotFoundError: return 'not initialized',None
    except (OSError,ValueError,TypeError,sqlite3.Error,OverflowError,RuntimeError): return 'unavailable',None


def library_report(cache,data,argument='',now=None):
    parts=str(argument).split(maxsplit=1)
    genre=parts[0].casefold() if parts else ''
    if genre and genre not in GENRE_QUERIES:
        return 'Use /library [genre] [brief]. Genres: '+', '.join(GENRE_QUERIES)+'.'
    brief=' '.join(parts[1].casefold().split()) if len(parts)>1 else ''
    if len(brief)>100 or any(not c.isprintable() for c in brief):
        return 'Use a brief of up to 100 printable characters.'
    now=int(time.time() if now is None else now)
    ms,m=_read(Path(cache)/'reference_index.sqlite3',lambda db:_read_measured(db,genre,brief))
    ds,d=_read(Path(data)/'local-discovery'/'discovery_index.sqlite3',
               lambda db:_read_discovery(db,genre,brief,now))
    out=['Reference evidence (read-only)',
         f"Unique measured profiles: {m['measured'] if m else ms}",
         f"Legacy editor metadata-only leads: {m['legacy_metadata'] if m else ms}",
         f"Fresh permissioned discovery-only leads: {d['total'] if d else ds}",
         'Separate inventories; do not add them. Discovery leads are not measured edits or proof of quality.']
    if m:
        c=m['coverage']
        out.extend((f"Recorded visual scope: {c['full_sampled']} full declared durations sampled, {c['partial_sampled']} partial-window, "
                    f"{c['unknown_scope']} unknown scope; {c['bounded_cadence']} bounded cadence profiles.",
                    f"Explicit policy vote units: {c['policy_units']} ({c['grouped_works']} works in {c['groups']} reviewed cohorts, "
                    f"{c['ungrouped_works']} ungrouped, {c['ambiguous_group']} conflicting cohort records excluded from this count). "
                    "Not independent creators."))
    else:
        out.append('Recorded scope and cohort evidence: '+ms)
    def measured(x):
        return ('unavailable' if x is None else f"{x['matches']} match(es), {x['pace']} pace, {x['visual_content']} visual description")
    out.append('Genre query advisories (production balanced lexical top 12; one vote per reviewed cohort; matches can overlap, not verified genre labels; a zero may reflect strict combined scene terms):')
    for k in ([genre] if genre else GENRE_QUERIES):
        x=measured(m['genres'][k]) if m else ms
        y=d['genres'][k] if d else ds
        out.append(f'{k}: measured {x}; discovery-only {y}')
    if brief:
        out.extend(('Brief lexical retrieval (not verified identity): '+(measured(m['brief']) if m else ms),
                    'Exact catalog subject-bucket leads: '+str(d['exact_subject'] if d else ds)))
        eligible=m.get('eligibility') if m else None
        if eligible is None:
            out.append('Direct visual-brief eligibility: '+('unavailable' if m else ms))
        else:
            v=eligible['direct']
            out.append(f"Direct visual-brief eligibility: {v['works']} measured work(s), {v['policy_units']} explicit policy vote units, "
                       f"{v['bounded_cadence']} bounded cadence; scope {v['full_sampled']} full-duration sampled / "
                       f"{v['partial_sampled']} partial / {v['unknown_scope']} unknown.")
            out.append(f"Withheld content-only candidates: {eligible['withheld']}; generic cross-style advisory: {eligible['cross_style']}. "
                       "Neither casts a direct style vote.")
            if not v['works']:
                out.append('No eligible direct measured context for this visual brief; the library does not establish that subject or scene.')
            out.append('Topic-only preview of the supplied visual text; genre bucket is not added. A direct broad context match '
                       'does not establish an exact scene (e.g. car at night), event, named person or verified genre coverage.')
    out.append('Counts reflect stored available evidence, not popularity, editing quality or blind preference. No search, model, download or edit was started.')
    return '\n'.join(out)
