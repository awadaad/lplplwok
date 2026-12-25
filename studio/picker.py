"""Authorized local music audition and excerpt ranking (no external audio acquisition)."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import random
import time

import numpy as np

GENRES=('phonk','trap','electronic','techno','hip hop','orchestral','cinematic','ambient','piano','synthwave','rock','drum and bass')


def direction(brief, motion, reference_bpm, trends):
    text=brief.lower()
    soft=re.search(r'\b(?:calm|slow|smooth|sad|emotional|luxury|melanchol\w*|relax\w*|gentle)\b',text)
    hard=re.search(r'\b(?:insane|fast|aggress\w*|hardest|hard edit|velocity|phonk|explosive|hype)\b',text)
    target=.18 if soft else .94 if hard else .28+.46*motion
    genres=[g for g in GENRES if re.search(r'\b'+re.escape(g)+r'\b', text)]
    if not genres:
        if soft:
            genres=['piano','ambient']
        elif re.search(r'\b(?:football|sports?|fight|boxing|action)\b',text):
            genres=['phonk','trap']
            target=max(.8,target)
        elif re.search(r'\b(?:cars?|bmw|race|racing|auto|lamborghini)\b',text):
            genres=['synthwave','techno']
        elif re.search(r'\b(?:rap|rapper|drill)\b',text):
            genres=['hip hop','trap']
        else:
            genres=['electronic','rock'] if target>.55 else ['cinematic','ambient']
    for row in trends[:6]:
        if row.get('channels',0)>=2 and (row.get('newest_days') or 0)<=90 and row.get('newest_days') is not None:
            genres.extend(g for g in GENRES if g in row['title'].lower())
    bpm=72+86*target
    if isinstance(reference_bpm,(float,int)) and 60<=reference_bpm<=200:
        bpm=.75*bpm+.25*reference_bpm
    return dict(genres=list(dict.fromkeys(genres))[:4],energy=target,bpm=round(bpm))


def trend_fit(text,trends):
    return max((min(.3,.06*r['channels']) for r in trends[:8]
                if len(r.get('title',''))>=8 and r['title'].casefold() in text.casefold()),default=0)


AUDIO_EXT = frozenset((".mp3",".wav",".flac",".m4a",".ogg",".opus",".aac",".aiff"))


def library_path(cache):
    """The owner authorizes this folder once; historical downloads are excluded."""
    return Path(os.getenv("EDITOR_MUSIC_LIBRARY") or Path(cache).parent/"music-library")


def normal_name(value):
    return " ".join(re.findall(r"[^\W_]+",str(value).casefold()))


def inventory(root, *, check=None, errors=None):
    """Enumerate eligible local files; never silently truncate the catalog."""
    root=Path(root)
    if not root.is_dir():
        return []
    media=[]
    def note_error(error):
        if errors is not None:
            errors.append(type(error).__name__)
    for base,dirs,files in os.walk(root,followlinks=False,onerror=note_error):
        if check is not None and not check():
            return media
        dirs[:]=sorted(d for d in dirs if not (Path(base)/d).is_symlink())
        for name in sorted(files):
            if check is not None and not check():
                return media
            path=Path(base)/name
            try:
                if path.suffix.casefold() not in AUDIO_EXT or path.is_symlink() or not path.is_file():
                    continue
                stat=path.stat()
                if not 0<stat.st_size<=512*1024*1024: continue
                row=dict(title=path.stem,artist="",tags=[str(path.parent.relative_to(root))],
                         source="authorized local library",filename=path.name)
                sidecar=path.with_suffix(path.suffix+".json")
                if sidecar.is_file() and not sidecar.is_symlink() and sidecar.stat().st_size<=16384:
                    try: meta=json.loads(sidecar.read_text(encoding="utf-8"))
                    except (OSError,ValueError,TypeError): meta={}
                    if isinstance(meta,dict):
                        for k in ("title","artist"):
                            if isinstance(meta.get(k),str) and meta[k].strip(): row[k]=meta[k][:160]
                        if isinstance(meta.get("tags"),list):
                            row["tags"] += [t[:80] for t in meta["tags"][:20] if isinstance(t,str)]
                media.append((path,row))
            except (OSError,ValueError,TypeError) as error:
                note_error(error)
                continue
    return media


def fingerprint(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def exact_named(root, name):
    """Never silently pick a remix, other artist, or ambiguous title."""
    key=normal_name(name)
    found={}
    for path,row in inventory(root):
        names={normal_name(path.stem),normal_name(row["title"]),
               normal_name(row["artist"]+" "+row["title"])}
        if not key or key not in names: continue
        try:
            digest=fingerprint(path)
        except OSError:
            continue
        found[digest]=(path,dict(row,id=digest))
    if len(found)>1:
        raise ValueError("Multiple recordings match that title; specify the recording or upload it")
    return next(iter(found.values()),None)


def audible_excerpt(mus, start, seconds):
    """Require measured audible energy *inside* the automatic audition.

    A whole-track peak may be outside the chosen excerpt. Use only 0.5 s
    RMS bins fully inside it so an adjacent loud intro cannot leak across
    a boundary. A single measured audible bin suffices: retain quiet builds,
    breathers and deliberate silence. This is not a musical-quality score.
    """
    dur = float(mus['dur'])
    start = float(start)
    end = start + seconds
    if not (math.isfinite(dur) and 0 <= start < end <= dur + 1e-6):
        return False
    rms = np.asarray(mus['rms'], dtype=float)
    if rms.ndim != 1:
        return False
    window = rms[math.ceil(2*start-1e-7):math.floor(2*end+1e-7)]
    return bool(np.any(np.isfinite(window) & (window >= -55)))


def rms_needs_meter(energy,style):
    """Same timed-brief admission requirement for ranking and audition."""
    style=style or {}
    return energy>=.8 or (style.get('rate') or 0.)>3.5 or bool(style.get('require_metered'))


def rms_backed_window(mus,seconds,sample_rate=48000,*,exact_start=None,prefer_metered=False):
    """One bounded legal alternate from complete measured RMS bins.

    This is used only when all existing section candidates are inaudible.
    Require a majority of measured bins, an audible opening and at least
    a second of consecutive audible evidence, with no unexplained silence
    longer than one second. Unlike a known structural build, an isolated
    pulse or long unknown hole cannot justify rescue.
    No rhythm, chorus, lyric or drop inferred from power alone.
    On replay, validate the locked sample without looking elsewhere.
    Timed briefs rank genuinely supported metered intervals first.
    If none qualify, retain the best RMS-only interval solely so the
    audition gate can report why it is unsuitable.
    """
    dur=float(mus["dur"])
    seconds=float(seconds)
    if not (math.isfinite(dur) and math.isfinite(seconds) and 1.<=seconds<=dur and sample_rate>0):
        return None
    rms=np.asarray(mus["rms"],dtype=float)
    if rms.ndim!=1:
        return None
    # Automatic auditions decode at most the first 240 seconds; never
    # rank an unmeasured or out-of-bounds section.
    bins=min(len(rms),math.floor(dur*2+1e-7),480)
    last=math.floor((dur-seconds)*sample_rate+1e-6)
    if last<0 or bins<2:
        return None
    if exact_start is None:
        starts={round(i*.5*sample_rate) for i in range(bins) if round(i*.5*sample_rate)<=last}
        starts.add(last)  # legal fractional tail, if its full bins are measured
    else:
        try:
            value=float(exact_start)
            if not math.isfinite(value):
                return None
            sample=round(value*sample_rate)
        except (TypeError,ValueError,OverflowError):
            return None
        if not (0<=sample<=last and abs(sample/sample_rate-value)<=1e-6):
            return None
        starts={sample}
    best=None
    for sample in sorted(starts):
        start=sample/sample_rate
        lo=math.ceil(2*start-1e-7)
        hi=math.floor(2*(start+seconds)+1e-7)
        if not (0<=lo<hi<=bins and hi-lo>=2):
            continue
        observed=rms[lo:hi]
        if not np.isfinite(observed).all():
            continue
        audible=observed>=-55.
        n=int(audible.sum())
        if (n*2<len(observed) or not np.any(audible[:2])
                or not np.any(audible[:-1]&audible[1:])
                or np.any(~audible[:-2]&~audible[1:-1]&~audible[2:])):
            continue
        coverage=n/len(observed)
        meter=bool(prefer_metered and measured_beat_support(mus,start,seconds))
        score=(meter,coverage,n,-sample)
        if best is None or score>best[0]:
            best=(score,dict(start=start,score=coverage,
                why=f"RMS-backed alternate ({n}/{len(observed)} measured audible bins; structural timing unverified)",
                section_evidence="rms-backed"))
    return None if best is None else best[1]


def measured_beat_support(mus,start,seconds):
    """Actual onset-strength pairs inside measured audio, not a fallback grid."""
    times=np.asarray(mus.get("beats_abs",[]),dtype=float)
    gains=np.asarray(mus.get("strength_abs",[]),dtype=float)
    rms=np.asarray(mus.get("rms",[]),dtype=float)
    if (times.ndim!=1 or gains.shape!=times.shape or rms.ndim!=1
            or not len(times) or not len(rms) or not np.isfinite(times).all()
            or np.any(np.diff(times)<=0)):
        return False
    valid=(times>=start)&(times<start+seconds)&np.isfinite(gains)&(gains>=.3)
    t=times[valid]
    ix=np.floor(2*t).astype(int)
    ok=(ix>=0)&(ix<len(rms))
    t=t[ok];ix=ix[ok]
    t=t[np.isfinite(rms[ix])&(rms[ix]>=-55.)]
    return bool(len(t)>=4 and t[-1]-t[0]>=.8 and np.all(np.diff(t)>=.1))


def audition(items,profile,trends,seconds,avoid,prepare,fit,style,*,audit=None,check=None):
    best=None
    report=[]
    style=dict(style or {}, require_audible_excerpt=True)
    for path,item in items:
        # Keep a finished valid candidate if a cooperative deadline expires;
        # do not drop previously completed work. Cancellation propagates.
        if check is not None and not check():
            break
        try:
            mus=prepare(path,seconds)
            if not mus or mus['dur']<seconds:
                report.append(dict(title=item['title'],id=item['id'],status="rejected: short, silent or unreadable"))
                continue
            quality,section=fit(mus,seconds,profile['energy'],style)
            if not audible_excerpt(mus, section['start'], seconds):
                report.append(dict(title=item['title'],id=item['id'],status='rejected: no audible excerpt evidence'))
                continue
            rms_only=section.get("section_evidence")=="rms-backed"
            unmetered=rms_only and section.get("metered") is not True
            if unmetered and rms_needs_meter(profile['energy'],style):
                report.append(dict(title=item['title'],id=item['id'],
                    status="rejected: unmetered RMS alternate does not support requested timed treatment",
                    start=section['start'],reason=section.get('why','')))
                continue
            bpm=None if unmetered else float(mus['bpm'])
            delta=0. if unmetered else min(abs(bpm*k-profile['bpm']) for k in (.5,1,2))
            context=' '.join(str(item.get(k,'')) for k in ('title','tags','artist')).lower()
            affinity=max((.55/(i+1) for i,g in enumerate(profile['genres']) if g in context),default=0)
            value=quality+affinity+trend_fit(context,trends)-delta/55
            if not math.isfinite(value):
                report.append(dict(title=item['title'],id=item['id'],status="rejected: invalid section score"))
                continue
            confidence="low" if rms_only or quality<.1 or value<.15 else "measured candidate"
            if item['id'] in avoid[-6:]:
                value-=1.5
            evidence=dict(section_evidence="rms-backed",metered=not unmetered) if rms_only else {}
            shown_bpm=None if unmetered else round(bpm)
            report.append(dict(title=item['title'],id=item['id'],status='auditioned',score=round(value,3),
                               confidence=confidence,start=section['start'],bpm=shown_bpm,
                               reason=section.get('why',''),**evidence))
            if best is None or value>best[0]:
                best=value,mus,dict(item,section=section['start'],why=section['why'],
                                    bpm=shown_bpm,fit_confidence=confidence,**evidence)
        except (ValueError,KeyError,IndexError,TypeError,OSError,RuntimeError,subprocess.SubprocessError) as error:
            report.append(dict(title=item['title'],id=item['id'],status='rejected: '+type(error).__name__))
            continue
    if best:
        for record in report:
            record['selected']=record['id']==best[2]['id']
    if audit is not None:
        audit.extend(report)
    if best:
        return best[1],dict(best[2],auditions=report,target=profile)
    return None,None


def search_failure_reason(outcome):
    """User-facing reason from observed authorized search evidence, never taste."""
    if not isinstance(outcome,dict):
        return None
    status=outcome.get("status")
    if status=="library-missing":
        return "no authorized local soundtrack library available; add recordings to EDITOR_DATA/music-library or upload an authorized recording"
    if status=="no-eligible-files":
        return "authorized soundtrack library has no eligible local audio files; add authorized recordings or upload an authorized recording"
    if status=="library-error":
        return "authorized soundtrack library could not be completely read; check local access or upload an authorized recording"
    if status=="exhausted":
        tried=outcome.get("auditioned")
        if type(tried) is int and tried>=0:
            error_count=outcome.get("unreadable_entries",0)
            incomplete=(f"; {error_count} catalog entries could not be read" if type(error_count) is int and error_count>0 else "")
            return f"no eligible authorized soundtrack after {tried} distinct recording auditions{incomplete}; add an appropriate authorized recording or upload an authorized recording"
    if status=="deadline":
        return "automatic soundtrack search stopped at its deadline; authorized library search incomplete"
    if status=="error":
        return "automatic local soundtrack analysis failed; no replacement was fabricated"
    return None


def pick(cache,wd,brief,motion,ref_bpm,trends,seconds,avoid,online,prepare,fit,style,progress,seed,
         *,exclude_ids=(),cancel_check=None,deadline=None,outcome=None):
    """Audition authorized existing recordings, using public metadata only for taste.

    Retain the usual initial relevant/exploratory batch. If it contains no
    eligible recording, continue across distinct, previously untried local
    inputs until a batch succeeds, the indexed inventory is exhausted, or a
    caller-provided cooperative monotonic deadline is reached. Cancellation
    propagates; no arbitrary second total budget implies that music is absent.
    No external audio downloads, synthesis or substitution.
    """
    if deadline is not None and (type(deadline) not in (int,float) or not math.isfinite(deadline)):
        raise ValueError("Invalid soundtrack search deadline")
    def keep_searching():
        if cancel_check is not None:
            cancel_check()
        return deadline is None or time.monotonic()<deadline
    unreadable=0
    def record(status,indexed=0,checked=0,auditioned=0):
        if outcome is not None:
            outcome.update(status=status,indexed=indexed,checked=checked,auditioned=auditioned)
            if unreadable:outcome["unreadable_entries"]=unreadable
    if not keep_searching():
        record("deadline")
        progress("Soundtrack search deadline reached before catalog review. Search incomplete; no music fabricated.")
        return None,None
    profile=direction(brief,motion,ref_bpm,trends)
    root=library_path(cache)
    inventory_errors=[]
    rows=inventory(root,check=keep_searching,errors=inventory_errors)
    unreadable=len(inventory_errors)
    if not keep_searching():
        record("deadline",indexed=len(rows))
        progress(f"Soundtrack search deadline reached during catalog review ({len(rows)} indexed files). Search incomplete; no music fabricated.")
        return None,None
    if not rows:
        if unreadable:
            record("library-error")
            progress("Authorized local soundtrack library could not be completely read. No music fabricated.")
        elif not root.is_dir():
            record("library-missing")
            progress("No authorized local soundtrack library available. Add authorized recordings or upload one. No music fabricated.")
        else:
            record("no-eligible-files")
            progress("No eligible files in the authorized local soundtrack library. No music fabricated.")
        return None,None
    def relevance(entry):
        _,row=entry
        text=' '.join(map(str,(row['title'],row['artist'],row['tags']))).casefold()
        return sum(1/(i+1) for i,g in enumerate(profile['genres']) if g in text)+trend_fit(text,trends)
    ranked=sorted(rows,key=relevance,reverse=True)
    # Audition budgets count distinct recording bytes, not filenames.
    # Otherwise duplicate aliases of one recent/unusable recording can
    # occupy all twelve relevant and eight exploratory *file* slots.
    # Full content fingerprints preserve exact recording identity. Keep
    # the usual initial 96 ranked + 64 exploratory file probe budgets and
    # up to twenty initial decodes. They are a first batch, not evidence
    # that untried authorized recordings cannot work.
    progress(f"Finding distinct authorized recordings in {len(rows)} indexed files.")
    # Failed automatic output verification is not a recent-song taste
    # penalty. A retry may exclude only exact previously failed recording
    # bytes; aliases of those bytes must not occupy the new audition budget.
    excluded={x for x in (exclude_ids or ()) if isinstance(x,str) and re.fullmatch(r"[0-9a-f]{64}",x)}
    seen=set()
    checked=0
    def collect(entries,target,scan_limit=None):
        nonlocal checked,unreadable
        result=[]
        probes=0
        while len(result)<target and (scan_limit is None or probes<scan_limit) and keep_searching():
            try:
                path,row=next(entries)
            except StopIteration:
                break
            probes+=1;checked+=1
            if checked%24==0:
                progress(f"Checked {checked} local files; {len(seen)} distinct recording candidates found.")
            try: digest=fingerprint(path)
            except OSError:
                unreadable+=1
                continue
            if digest in seen or digest in excluded: continue
            seen.add(digest)
            result.append((path,dict(row,id=digest)))
        return result

    # Keep the existing relevant-path order and seeded diverse sampling.
    # If aliases fill the ranked scan, let distinct exploratory recordings
    # use the otherwise empty slots, still bounded by the same 20 decodes.
    remaining=iter(ranked)
    top=collect(remaining,12,96)
    rest=list(remaining)
    random.Random(seed).shuffle(rest)
    remaining=iter(rest)
    shortlist=top+collect(remaining,20-len(top),64)
    cap_note="; initial scan bound reached with other files not checked" if len(shortlist)<20 and checked<len(rows) else ""
    progress(f"Auditioning {len(shortlist)} distinct authorized recordings ({checked} indexed files checked{cap_note}).")
    style=dict(style or {},target_energy=profile['energy'])
    audit=[]
    mus,sound=audition(shortlist,profile,trends,seconds,avoid,prepare,fit,style,
                       audit=audit,check=keep_searching)
    while mus is None and keep_searching() and checked<len(rows):
        progress(f"No eligible soundtrack in {len(audit)} auditions. Checking other authorized local files ({checked}/{len(rows)} checked).")
        additional=collect(remaining,20)
        if not additional:
            break
        progress(f"Auditioning {len(additional)} previously untried distinct recordings ({checked}/{len(rows)} files checked).")
        mus,sound=audition(additional,profile,trends,seconds,avoid,prepare,fit,style,
                           audit=audit,check=keep_searching)
    finished=keep_searching()
    if mus is not None:
        sound["auditions"]=audit
        record("selected",len(rows),checked,len(audit))
        if outcome is not None:outcome["deadline_reached"]=not finished
        if not finished:
            progress(f"Soundtrack search deadline reached after {len(audit)} auditions. Retaining the best completed eligible recording; search incomplete.")
        return mus,sound
    if not finished:
        record("deadline",len(rows),checked,len(audit))
        progress(f"Soundtrack search deadline reached ({checked}/{len(rows)} files checked; {len(audit)} auditions). Search incomplete; no music fabricated.")
    else:
        record("exhausted",len(rows),checked,len(audit))
        partial=f" ({unreadable} catalog entries could not be read)" if unreadable else ""
        progress(f"No eligible soundtrack after exhausting {checked} indexed files and {len(audit)} distinct recording auditions{partial}. No music fabricated.")
    return None,None
