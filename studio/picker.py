"""Rights-filtered music search, audition and excerpt ranking."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import quote, urljoin, urlsplit

import numpy as np
import requests

from . import score

ARCHIVE='https://archive.org'
CC0='https://creativecommons.org/publicdomain/zero/1.0/'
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


def request(url,limit,deadline,**kwargs):
    for _ in range(5):
        parsed=urlsplit(url)
        if (parsed.scheme!='https' or not re.fullmatch(r'(?:[a-z0-9-]+\.)*(?:archive\.org|openverse\.org|freesound\.org|jamendo\.com|wikimedia\.org)',parsed.netloc)
                or time.monotonic()>=deadline):
            raise ValueError('Unsafe source or deadline')
        with requests.get(url,stream=True,allow_redirects=False,timeout=(5,10),**kwargs) as r:
            if r.is_redirect:
                url=urljoin(url,r.headers['Location'])
                kwargs={}
                continue
            r.raise_for_status()
            body=bytearray()
            for chunk in r.iter_content(65536):
                if len(body)+len(chunk)>limit or time.monotonic()>deadline:
                    raise ValueError('Download limit')
                body.extend(chunk)
            return bytes(body)
    raise ValueError('Redirect limit')


def catalog(profile,trends,deadline):
    # Only fixed genre terms are sent to the catalog, never the owner's brief.
    terms=' OR '.join('"'+g+'"' for g in profile['genres'])
    query=f'mediatype:audio AND licenseurl:"{CC0}" AND ({terms})'
    raw=request(ARCHIVE+'/advancedsearch.php',2_000_000,deadline,
                params={'q':query,'fl[]':['identifier','title','creator','subject'],'rows':150,'output':'json'})
    rows=json.loads(raw)['response']['docs']
    def relevance(row):
        text=str(row).lower()
        match=sum(1/(i+1) for i,g in enumerate(profile['genres']) if g in text)
        return match+trend_fit(text,trends)
    return sorted(rows,key=relevance,reverse=True)


def trend_fit(text,trends):
    return max((min(.3,.06*r['channels']) for r in trends[:8]
                if len(r['title'])>=8 and r['title'].lower() in text.lower()),default=0)


def download(row,cache,deadline):
    key=row['identifier']
    if not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,119}',key):
        return
    info=json.loads(request(ARCHIVE+'/metadata/'+key,3_000_000,deadline))
    m=info['metadata']
    if (m.get('identifier')!=key or m.get('mediatype')!='audio' or m.get('licenseurl')!=CC0
            or info.get('is_dark') or m.get('access-restricted-item')):
        return
    for f in info['files']:
        name=f['name']
        if (not name.lower().endswith('.mp3') or re.search(r'[/\\?#\x00-\x1f]',name)
                or not 0<int(f.get('size',0))<=16_000_000):
            continue
        data=request(ARCHIVE+'/download/'+key+'/'+quote(name,safe=''),16_000_000,deadline)
        if len(data)!=int(f['size']) or hashlib.sha1(data).hexdigest()!=f.get('sha1'):
            continue
        digest=hashlib.sha256(data).hexdigest()
        meta=dict(title=str(f.get('title') or m.get('title') or name)[:100],
                  artist=str(m.get('creator') or '')[:80],tags=str(m.get('subject',''))[:300],
                  source=ARCHIVE+'/details/'+key,license=CC0,id=digest,filename=name)
        (cache/(digest+'.mp3')).write_bytes(data)
        (cache/(digest+'.json')).write_text(json.dumps(meta))
        return meta


def openverse(profile,cache,deadline):
    """Use only public CC0 music previews from known audio hosts."""
    url='https://api.openverse.org/v1/audio/'
    for genre in profile['genres'][:2]:
        params=dict(q=genre,license='cc0',category='music',page_size=20)
        rows=json.loads(request(url,2_000_000,deadline,params=params))['results']
        for row in rows:
            if (row.get('license')!='cc0' or row.get('license_url')!=CC0 or row.get('mature')
                    or row.get('category')!='music' or not re.fullmatch('[a-f0-9-]{36}',row.get('id',''))):
                continue
            media=row.get('url') or ''
            if not urlsplit(media).path.lower().endswith('.mp3'):
                media=row.get('preview_url') or ''
            if not media or not urlsplit(media).path.lower().endswith('.mp3'):
                continue
            try:
                raw=request(media,16_000_000,deadline)
            except (ValueError,requests.RequestException):
                continue
            digest=hashlib.sha256(raw).hexdigest()
            meta=dict(title=str(row.get('title') or 'Untitled')[:100],artist=str(row.get('creator') or '')[:80],
                      tags=genre,source='https://openverse.org/audio/'+row['id'],license=CC0,id=digest)
            (cache/(digest+'.mp3')).write_bytes(raw)
            (cache/(digest+'.json')).write_text(json.dumps(meta))
            yield meta


def pool(cache,profile,trends,online,progress):
    cache.mkdir(parents=True,exist_ok=True)
    found={}
    for file in sorted(cache.glob('*.json'),key=lambda f:f.stat().st_mtime):
        try:
            r=json.loads(file.read_text())
            if (r['license']==CC0 and r['id']==file.stem and re.fullmatch('[a-f0-9]{64}',file.stem)
                    and re.fullmatch(r'https://(?:archive\.org/details/[\w.-]+|openverse\.org/audio/[a-f0-9-]{36})',r['source'])):
                found[file.stem]=r
        except (ValueError,TypeError,KeyError,OSError):
            continue
    if online:
        deadline=time.monotonic()+55
        added=0
        try:
            rows=catalog(profile,trends,deadline)
            progress(f'Music search: {len(rows)} catalog results. Checking CC0 metadata and audio.')
            known={x['source'] for x in found.values()}
            for row in rows[:16]:
                if time.monotonic()>deadline or added>=6:
                    break
                try:
                    if ARCHIVE+'/details/'+row['identifier'] in known:
                        continue
                    item=download(row,cache,deadline)
                    if item and item['id'] not in found:
                        found[item['id']]=item
                        added+=1
                except (requests.RequestException,ValueError,KeyError,TypeError,OSError,AttributeError):
                    continue
        except (requests.RequestException,ValueError,KeyError,TypeError,OSError,AttributeError):
            progress('Archive search unavailable.')
        if added<4:
            try:
                for item in openverse(profile,cache,time.monotonic()+40):
                    if item['id'] not in found:
                        found[item['id']]=item
                        added+=1
                    if added>=6:
                        break
            except (requests.RequestException,ValueError,KeyError,TypeError,OSError,AttributeError):
                progress('Openverse search unavailable. Checking cached recordings.')
    # Keep only the most recent 48 content-addressed recordings.
    for key in list(found)[:-48]:
        found.pop(key)
        for ext in ('.mp3','.json'):
            try:
                (cache/(key+ext)).unlink(missing_ok=True)
            except OSError:
                pass
    return list(found.values())


def audition(items,profile,trends,seconds,avoid,prepare,fit,style):
    best=None
    report=[]
    for path,item in items:
        try:
            mus=prepare(path,seconds)
            if not mus or mus['dur']<seconds or np.max(mus['rms']) < -55:
                continue
            quality,section=fit(mus,seconds,profile['energy'],style)
            bpm=float(mus['bpm'])
            delta=min(abs(bpm*k-profile['bpm']) for k in (.5,1,2))
            context=' '.join(str(item.get(k,'')) for k in ('title','tags','artist')).lower()
            affinity=max((.55/(i+1) for i,g in enumerate(profile['genres']) if g in context),default=0)
            value=quality+affinity+trend_fit(context,trends)-delta/55
            if not math.isfinite(value) or quality<.1 or (value<.15 and item.get('source')!='original synthesis'):
                continue
            if item['id'] in avoid[-6:]:
                value-=1.5
            report.append(dict(title=item['title'],score=round(value,3),start=section['start'],bpm=round(bpm)))
            if best is None or value>best[0]:
                best=value,mus,dict(item,section=section['start'],why=section['why'],bpm=round(bpm))
        except (ValueError,KeyError,IndexError,TypeError,OSError,subprocess.SubprocessError):
            continue
    if best:
        return best[1],dict(best[2],auditions=report,target=profile)
    return None,None


def pick(cache,wd,brief,motion,ref_bpm,trends,seconds,avoid,online,prepare,fit,style,progress,seed):
    profile=direction(brief,motion,ref_bpm,trends)
    cache=cache/'cc0_music'
    rows=pool(cache,profile,trends,online,progress)
    def clips():
        relevant=[r for r in rows if any(g in str(r).lower() for g in profile['genres']) or trend_fit(str(r),trends)]
        ranked=sorted(reversed(relevant),key=lambda r:(r['id'] in avoid[-6:],-sum(g in str(r).lower() for g in profile['genres'])))
        for i,r in enumerate(ranked[:8]):
            try:
                raw=(cache/(r['id']+'.mp3')).read_bytes()
                if hashlib.sha256(raw).hexdigest()!=r['id']:
                    continue
                path=wd/f'audition-{i}.wav'
                subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-protocol_whitelist','pipe',
                    '-f','mp3','-i','pipe:0','-vn','-t','240','-ar','48000','-ac','2',str(path)],
                    input=raw,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=60)
                yield path,r
            except (OSError,subprocess.SubprocessError):
                continue
    args=(profile,trends,seconds,avoid,prepare,fit,style)
    music,sound=audition(clips(),*args)
    if music is None and os.getenv('EDITOR_ORIGINAL_SCORE','1')=='1':
        progress('No usable cleared recording. Comparing original instrumental arrangements.')
        music,sound=audition(score.alternatives(wd,seconds,profile['bpm'],seed),*args)
    return music,sound
