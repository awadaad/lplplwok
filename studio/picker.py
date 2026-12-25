"""Authorized local music audition and excerpt ranking (no external audio acquisition)."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import random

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


def inventory(root):
    root=Path(root)
    if not root.is_dir():
        return []
    media=[]
    for base,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if not (Path(base)/d).is_symlink())
        for name in sorted(files):
            path=Path(base)/name
            if len(media)>=5000:
                return media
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
            except (OSError,ValueError,TypeError):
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


def audition(items,profile,trends,seconds,avoid,prepare,fit,style):
    best=None
    report=[]
    style=dict(style or {}, require_audible_excerpt=True)
    for path,item in items:
        try:
            mus=prepare(path,seconds)
            if not mus or mus['dur']<seconds:
                report.append(dict(title=item['title'],id=item['id'],status="rejected: short, silent or unreadable"))
                continue
            quality,section=fit(mus,seconds,profile['energy'],style)
            if not audible_excerpt(mus, section['start'], seconds):
                report.append(dict(title=item['title'],id=item['id'],status='rejected: no audible excerpt evidence'))
                continue
            bpm=float(mus['bpm'])
            delta=min(abs(bpm*k-profile['bpm']) for k in (.5,1,2))
            context=' '.join(str(item.get(k,'')) for k in ('title','tags','artist')).lower()
            affinity=max((.55/(i+1) for i,g in enumerate(profile['genres']) if g in context),default=0)
            value=quality+affinity+trend_fit(context,trends)-delta/55
            if not math.isfinite(value):
                report.append(dict(title=item['title'],id=item['id'],status="rejected: invalid section score"))
                continue
            confidence="low" if quality<.1 or value<.15 else "measured candidate"
            if item['id'] in avoid[-6:]:
                value-=1.5
            report.append(dict(title=item['title'],id=item['id'],status='auditioned',score=round(value,3),
                               confidence=confidence,start=section['start'],bpm=round(bpm),reason=section.get('why','')))
            if best is None or value>best[0]:
                best=value,mus,dict(item,section=section['start'],why=section['why'],bpm=round(bpm),fit_confidence=confidence)
        except (ValueError,KeyError,IndexError,TypeError,OSError,subprocess.SubprocessError) as error:
            report.append(dict(title=item['title'],id=item['id'],status='rejected: '+type(error).__name__))
            continue
    if best:
        for record in report:
            record['selected']=record['id']==best[2]['id']
        return best[1],dict(best[2],auditions=report,target=profile)
    return None,None


def pick(cache,wd,brief,motion,ref_bpm,trends,seconds,avoid,online,prepare,fit,style,progress,seed):
    """Audition authorized existing recordings, using public metadata only for taste.
    No external audio downloads, synthesis or substitution.
    """
    profile=direction(brief,motion,ref_bpm,trends)
    rows=inventory(library_path(cache))
    if not rows:
        progress("No authorized local soundtrack library available. No music fabricated.")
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
    # scanning bounded (96 ranked + 64 exploratory file probes, at most
    # twenty actual decodes) so alias-heavy libraries cannot stall a job.
    progress(f"Finding distinct authorized recordings in {len(rows)} indexed files.")
    seen=set()
    checked=0
    def collect(entries,target,scan_limit):
        nonlocal checked
        result=[]
        for _ in range(scan_limit):
            if len(result)>=target:
                break
            try:
                path,row=next(entries)
            except StopIteration:
                break
            checked+=1
            if checked%24==0:
                progress(f"Checked {checked} local files; {len(seen)} distinct recording candidates found.")
            try: digest=fingerprint(path)
            except OSError: continue
            if digest in seen: continue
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
    shortlist=top+collect(iter(rest),20-len(top),64)
    cap_note="; scan bound reached with other files not checked" if len(shortlist)<20 and checked<len(rows) else ""
    progress(f"Auditioning {len(shortlist)} distinct authorized recordings ({checked} indexed files checked{cap_note}).")
    style=dict(style or {},target_energy=profile['energy'])
    return audition(shortlist,profile,trends,seconds,avoid,prepare,fit,style)
