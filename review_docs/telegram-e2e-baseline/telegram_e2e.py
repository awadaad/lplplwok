"""Hermetic actual managed Telegram-message-to-preview regression; not live Telegram or a creative benchmark.
Only the remote Telegram HTTP edge is simulated. Real updater Control dispatch,
Engine pipe protocol, engine_bridge Managed worker, Bot intake, SQLite journal,
source admission, make_edit/competition/native render, preview validation,
outbox, acknowledgement and restart are exercised. No real credentials/media/model.
"""
import argparse
import contextlib
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid

COMMIT='c4ecaef49afe8f97091bf7f98eb08398a86f66be'
TREE='fcf8e99f681108772ad7be9e26bccad1e97a17f4'
MANIFEST='925e2575228f7b5d5e6520f7a7311374912c87a3c2fbe47e20b4f21f2a3a067d'
TOTAL_BYTES=5395811
OWNER=424242; OTHER=424243; BOT=424244
TOKEN=str(BOT)+':'+('offline_fixture_'*2)  # intentionally fake, never connected
FILE_ID='authorized-synthetic-upload'; FILE_PATH='synthetic/Orbit.mp4'
NATURAL='Orbit cinematic edit 6s no captions no flashes no sfx'
ORIGINAL='montage 6s smooth fit original no captions no flashes no sfx'

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def require(ok,message):
    if not ok:raise AssertionError(message)

def source_check(root):
    m=(root/'SHA256SUMS').read_bytes(); require(hashlib.sha256(m).hexdigest()==MANIFEST,'wrong frozen source manifest')
    rows={name:h for h,name in (line.split('  ',1) for line in m.decode('ascii').splitlines())}
    require(len(rows)==255 and all(sha(root/name)==h for name,h in rows.items()),'frozen manifest entry mismatch')
    require(sum((root/name).stat().st_size for name in rows)+len(m)==TOTAL_BYTES,'wrong frozen package bytes')

class Edge:
    """Durable synthetic service event ledger, independent of production SQLite stores."""
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.db=self.root/'edge.sqlite3'
        with contextlib.closing(self.connect()) as d,d:d.execute('CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,payload TEXT NOT NULL)')
    def connect(self):return sqlite3.connect(str(self.db),timeout=10)
    def add(self,kind,payload):
        with contextlib.closing(self.connect()) as d,d:
            r=d.execute('INSERT INTO events(kind,payload) VALUES (?,?)',(kind,json.dumps(payload,ensure_ascii=True,allow_nan=False)))
            return int(r.lastrowid)
    def events(self,kind=None):
        with contextlib.closing(self.connect()) as d:
            rows=d.execute('SELECT seq,kind,payload FROM events ORDER BY seq').fetchall()
        return [dict(seq=s,kind=k,**json.loads(p)) for s,k,p in rows if kind is None or k==kind]
    def upload(self,params,opened):
        require(int(params['chat_id'])==OWNER,'unauthorized preview recipient')
        path=self.root/(uuid.uuid4().hex+'.mp4')
        with path.open('wb') as out:shutil.copyfileobj(opened,out)
        digest=sha(path); require(path.stat().st_size>100 and path.read_bytes()[4:8]==b'ftyp','not an actual MP4 payload')
        with contextlib.closing(self.connect()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            ordinal=1+db.execute("SELECT count(*) FROM events WHERE kind='upload'").fetchone()[0]
            # Natural no-song degradation is acknowledged; original-audio
            # preview has one definitive synthetic rejection, then restart retry.
            accepted=ordinal!=2
            payload=dict(ordinal=ordinal,accepted=accepted,sha256=digest,bytes=path.stat().st_size,
                file=path.name,chat=OWNER,caption=params['caption'],width=int(params['width']),
                height=int(params['height']),duration=int(params['duration']),markup=json.loads(params['reply_markup']))
            seq=db.execute('INSERT INTO events(kind,payload) VALUES (?,?)',('upload',json.dumps(payload,ensure_ascii=True))).lastrowid
        if not accepted:return {'ok':False,'error_code':503,'description':'Synthetic definitive upload rejection; no acceptance.'}
        return {'ok':True,'result':{'message_id':int(seq)+1000,'date':int(time.time()),'chat':{'id':OWNER,'type':'private'},'video':{'file_id':'synthetic-preview-'+str(seq)}}}

class Response:
    def __init__(self,result):self.result=result
    def json(self):return self.result

class Download:
    def __init__(self,path):self.path=Path(path)
    def __enter__(self):return self
    def __exit__(self,*_):return False
    def raise_for_status(self):pass
    def iter_content(self,n):
        with self.path.open('rb') as f:
            while chunk:=f.read(n):yield chunk

class Session:
    def __init__(self,edge,fixture):self.edge=edge;self.fixture=Path(fixture);self.trust_env=False
    def close(self):pass
    def post(self,url,*,data=None,files=None,json=None,timeout=None):
        prefix='https://api.telegram.org/bot'+TOKEN+'/'
        require(isinstance(url,str) and url.startswith(prefix) and '/' not in url[len(prefix):],'non-Telegram HTTP edge')
        method=url[len(prefix):];params=data if files else (json or {})
        if method=='sendVideo':return Response(self.edge.upload(params,files['video'][1]))
        if method=='getFile':
            require(params.get('file_id')==FILE_ID,'unexpected source file ID')
            self.edge.add('getFile',dict(file_id=FILE_ID))
            return Response({'ok':True,'result':{'file_path':FILE_PATH,'file_size':self.fixture.stat().st_size}})
        if method=='sendPhoto':
            require(int(params['chat_id'])==OWNER,'unauthorized contact sheet');payload=files['photo'][1].read()
            self.edge.add('photo',dict(sha256=hashlib.sha256(payload).hexdigest(),bytes=len(payload)))
            return Response({'ok':True,'result':{'message_id':900001}})
        if method in ('sendMessage','editMessageText'):
            require(int(params['chat_id'])==OWNER,'unauthorized text response')
            seq=self.edge.add(method,dict(chat=OWNER,text=str(params.get('text',''))))
            return Response({'ok':True,'result':{'message_id':seq+1000,'chat':{'id':OWNER,'type':'private'}}})
        if method in ('deleteMessage','answerCallbackQuery','editMessageCaption'):
            self.edge.add(method,{})
            return Response({'ok':True,'result':True})
        self.edge.add('unexpected_http',dict(method=method));raise AssertionError('unexpected Telegram method')
    def get(self,url,*,stream=False,timeout=None):
        require(url=='https://api.telegram.org/file/bot'+TOKEN+'/'+FILE_PATH and stream,'unexpected file download')
        self.edge.add('download',dict(sha256=sha(self.fixture),bytes=self.fixture.stat().st_size))
        return Download(self.fixture)

def child(root,edge_path,fixture):
    # Match the production bridge private stdout protocol; application logs
    # are kept separate in the disposable child's stderr log.
    reply=os.fdopen(os.dup(1),'wb');os.dup2(2,1)
    sys.path.insert(0,str(root))
    import requests
    import numpy as np
    import updater
    import editor_ai as editor
    import engine_bridge
    edge=Edge(edge_path)
    requests.Session=lambda:Session(edge,fixture)
    def fake_menu(self,method,**payload):
        require(self.token==TOKEN and method=='setMyCommands','unexpected supervisor API request')
        scope=payload.get('scope') or {};require(scope=={'type':'chat','chat_id':OWNER},'owner menu scope')
        names=[x['command'] for x in payload.get('commands',[])];require(all(x in names for x in ('help','jobs','cancel','versions','stopbot')),'owner menu incomplete')
        edge.add('menu',dict(commands=names,owner_scope=True));return True
    updater.Telegram.call=fake_menu
    def audit(event,args):
        if event in ('socket.connect','socket.connect_ex','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyname_ex','socket.sendto','os.system'):
            edge.add('blocked_network',dict(event=event));raise RuntimeError('No real network in hermetic e2e')
        if event=='socket.bind':
            address=args[1]
            if not isinstance(address,tuple) or address[0] not in ('127.0.0.1','::1') or address[1]!=0:
                edge.add('blocked_network',dict(event=event));raise RuntimeError('No real network in hermetic e2e')
        if event=='subprocess.Popen':
            exe=Path(os.fsdecode(args[0])).name.lower();argv=args[1] if isinstance(args[1],(tuple,list)) else [args[1]]
            if exe not in ('ffmpeg','ffmpeg.exe','ffprobe','ffprobe.exe') or any(isinstance(v,str) and any(x in v.lower() for x in ('http://','https://','rtmp://','tcp://','udp://')) for v in argv):
                edge.add('blocked_process',dict(executable=exe));raise RuntimeError('Only local native media subprocesses permitted')
    sys.addaudithook(audit)
    random.seed(421);np.random.seed(421)
    boot=json.loads(sys.stdin.buffer.readline());require(boot=={'token':TOKEN,'owner':OWNER,'cold_start':1},'unexpected test boot protocol')
    # The same Managed bridge, real Bot.run and real queue/worker/delivery threads.
    with updater.locked(Path(os.environ['EDITOR_DATA'])/'hermetic-engine-guard'):
        engine_bridge.run(editor,boot,sys.stdin.buffer,reply)

class OfflineSupervisorApi:
    token=TOKEN;bot=BOT
    def __init__(self,edge):self.edge=edge
    def send(self,owner,text):require(owner==OWNER,'supervisor recipient');self.edge.add('supervisor_message',dict(text=text))

def fixture_video(path):
    ff=shutil.which('ffmpeg');require(ff is not None,'ffmpeg unavailable')
    # Authored, moving, picture-only source. No music or audio synthesis.
    subprocess.run([ff,'-nostdin','-v','error','-f','lavfi','-i','testsrc2=size=480x270:rate=60','-t','12','-c:v','libx264','-threads','1','-preset','veryfast','-crf','15','-pix_fmt','yuv420p','-an',str(path)],check=True,timeout=60)

def probe(path):
    p=subprocess.check_output([shutil.which('ffprobe'),'-v','error','-count_frames','-show_streams','-show_format','-of','json',str(path)],timeout=120)
    j=json.loads(p);v=[x for x in j['streams'] if x['codec_type']=='video'];a=[x for x in j['streams'] if x['codec_type']=='audio'];require(len(v)==1 and len(a)<=1,'unexpected stream count')
    f=v[0];return dict(width=f['width'],height=f['height'],fps=f['r_frame_rate'],frames=int(f['nb_read_frames']),duration=float(f.get('duration',j['format']['duration'])),audio_streams=len(a))

def independent_silence(path,metadata):
    if not metadata['audio_streams']:return True
    raw=subprocess.check_output([shutil.which('ffmpeg'),'-nostdin','-v','error','-xerror','-i',str(path),'-map','0:a:0','-ac','2','-ar','48000','-f','s16le','-'],timeout=120)
    require(len(raw)>0 and len(raw)%4==0,'unreadable decoded audio');return not any(raw)

def actual_picture(path):
    # Independent native decode of every output picture, without reliance on
    # Telegram API metadata or the editor's JSON. Count actual motion/black.
    import numpy as np
    raw=subprocess.check_output([shutil.which('ffmpeg'),'-nostdin','-v','error','-xerror','-i',str(path),'-map','0:v:0','-an','-vf','scale=96:54,format=gray','-fps_mode','passthrough','-f','rawvideo','-'],timeout=120)
    require(len(raw)%(96*54)==0,'incomplete decoded picture')
    x=np.frombuffer(raw,np.uint8).reshape(-1,54,96);require(len(x)>1,'no actual motion frames')
    return dict(frames=len(x),different_adjacent=int(np.count_nonzero(np.any(x[1:]!=x[:-1],axis=(1,2)))),dark_frames=int(np.count_nonzero(x.mean((1,2))<5)),decoded_gray_sha256=hashlib.sha256(raw).hexdigest())

def update(uid,text=None,*,media=False,sender=OWNER,file_size=0):
    msg={'message_id':uid,'from':{'id':sender,'is_bot':False},'chat':{'id':sender,'type':'private'},'date':int(time.time())}
    if media:msg.update(caption=text,video={'file_id':FILE_ID,'file_name':'Orbit.mp4','file_size':file_size})
    else:msg['text']=text
    return {'update_id':uid,'message':msg}

def start_worker(root,data,edge,fixture,log_path):
    import updater
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('GH_','GITHUB_','GIT_','PYTHON','TELEGRAM_','SSH_','EDITOR_'))}
    env.update(EDITOR_DATA=str(data),EDITOR_AI='off',EDITOR_VISION='off',EDITOR_POSE='off',EDITOR_SEGMENT='off',EDITOR_MATTE='off',EDITOR_RIFE='off',EDITOR_SCENES='off',EDITOR_OFFLINE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',EDITOR_PUBLIC_HQ='0',EDITOR_FPS='60',EDITOR_MUSIC_LIBRARY=str(data/'empty-authorized-music'),EDITOR_REFERENCE_LIBRARY=str(data/'empty-reference-library'),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    # No overriding candidate count, planner, renderer, QC, preview, or settings.
    log=Path(log_path).open('wb')
    process=subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--worker','--checkout',str(root),'--edge',str(edge.root),'--fixture',str(fixture)],cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log)
    watcher=threading.Timer(600,lambda:process.kill() if process.poll() is None else None);watcher.daemon=True;watcher.start()
    engine=updater.Engine.__new__(updater.Engine);engine.p=process
    try:engine.cold_start(TOKEN,OWNER)
    except BaseException:
        if process.poll() is None:process.kill();process.wait()
        watcher.cancel();log.close();raise
    return engine,watcher,log

def stop_worker(handle):
    engine,watcher,log=handle
    try:require(engine.close()==0,'managed worker did not drain normally')
    finally:watcher.cancel();log.close()

def wait_idle(engine,timeout=420):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if engine.idle():return
        time.sleep(.5)
    raise AssertionError('worker did not finish within bounded harness time')

def chosen_record(cache,receipt):
    with contextlib.closing(sqlite3.connect(str(cache/'trials.sqlite3'))) as db:
        rows=db.execute('SELECT trial,report FROM trials WHERE job=? AND chosen=1',(receipt['review']['trial'],)).fetchall()
    require(len(rows)==1 and rows[0][0]==receipt['review']['winner'],'chosen actual candidate mismatch')
    return json.loads(rows[0][1])

def verify_case(cache,master,uploaded,receipt,record,source_info,*,original):
    rev=receipt['review']; metrics=record['metrics']; meta=probe(master);pv=probe(uploaded)
    require(rev['master_sha']==sha(master) and rev['preview_sha']==sha(uploaded),'exact actual master/preview receipt hash')
    require((meta['width'],meta['height'],meta['fps'],meta['frames'])==(1920,1080,'60/1',360),'actual default landscape 60fps 6s master clock')
    require(pv['fps']=='60/1' and pv['frames']==360 and abs(pv['duration']-meta['duration'])<=1/60+.001,'actual delivered preview clock')
    require(abs(meta['duration']-6)<=1/60+.001,'actual master duration')
    require(independent_silence(master,meta) and independent_silence(uploaded,pv),'unexpected non-silent audio')
    picture=actual_picture(master);require(picture['frames']==360 and picture['different_adjacent']>0,'actual source motion missing')
    require(bool(rev['flags']['degraded']) is (not original) and rev['flags']['silent'] is True and rev['flags']['intentional_silence'] is original,'automatic absent soundtrack vs intentional source-only distinguished')
    require(metrics['soundtrack_required'] is (not original) and bool(metrics.get('soundtrack_quality_issue')) is (not original),'actual soundtrack requirement/degraded evidence')
    require(all(v==0 for v in rev['faults'].values()),'selected render has video QC faults')
    timeline=record['timeline']; require(bool(timeline) and len(record['source_review'])==1,'actual source evaluation/timeline missing')
    for shot in timeline:
        require(shot['src']==0 and math.isfinite(float(shot['s'])) and math.isfinite(float(shot['span'])) and 0<=shot['s']<source_info['duration'] and shot['s']+shot['span']<=source_info['duration']+1/60+.01,'selected timeline outside exact authorized source')
    require(abs(sum(float(x['dur']) for x in timeline)-6)<=1/60+.03,'selected timeline duration bound')
    return dict(master_sha256=rev['master_sha'],preview_sha256=rev['preview_sha'],job=rev['job'],trial_job=rev['trial'],message=receipt['message'],master=meta,preview=pv,picture=picture,source_timeline_shots=len(timeline),source_review_count=len(record['source_review']),selected_faults=rev['faults'],flags=rev['flags'],soundtrack_required=metrics['soundtrack_required'],soundtrack_issue=metrics.get('soundtrack_quality_issue'),candidates=rev['trials'])

def run(root,receipt_path):
    source_check(root);sys.path.insert(0,str(root))
    import updater
    from studio.jobs import JobJournal
    from studio.outbox import PreviewOutbox
    with tempfile.TemporaryDirectory(prefix='editorai-telegram-e2e-') as td:
        home=Path(td);data=home/'data';cache=data/'.editor_cache';inbox=data/'input';controller=home/'supervisor';edge=Edge(home/'edge')
        for p in (cache,inbox,controller,data/'empty-authorized-music',data/'empty-reference-library'):p.mkdir(parents=True,exist_ok=True)
        fixture=inbox/'Orbit.mp4';fixture_video(fixture);source_info=probe(fixture);source_hash=sha(fixture)
        require(source_info['audio_streams']==0 and source_info['frames']==720 and source_info['fps']=='60/1','authored source must be silent and exact clock')
        (cache/'config.json').write_text(json.dumps({'owner':OWNER,'owner_chat':OWNER,'chats':{}}),encoding='utf-8')
        info={'owner':OWNER,'bot':BOT,'data':str(data),'offset':0};api=OfflineSupervisorApi(edge)
        updater.save(controller/'telegram.json',info)
        c=updater.Control(controller,data,None,api,info);h=None
        try:
            h=start_worker(root,data,edge,fixture,home/'child-1.log');c.engine=h[0]
            journal=JobJournal(cache/'jobs.sqlite3');outbox=PreviewOutbox(cache)
            c.dispatch(update(10,'original media',media=True,sender=OTHER,file_size=fixture.stat().st_size));wait_idle(c.engine)
            require(not journal.pending() and not edge.events('getFile'),'unauthorized request admitted')
            # Real owner command messages through production supervisor/bridge.
            for i,text in enumerate(('/ai off','/inspire off','/captions off','/layout fit'),20):c.dispatch(update(i,text))
            c.dispatch(update(30,NATURAL));jobs=journal.jobs_for_chat(OWNER);require(len(jobs)==1,'natural brief not durably admitted')
            first=jobs[0][0];pref=first['settings_snapshot'];require(pref['automusic'] is True and pref['song'] is None and pref['music_upload'] is None and pref['format']=='landscape','natural no-song admission preference')
            require(first['items']==[{'kind':'person','name':'Orbit','brief':NATURAL}],'natural brief/source subject routing')
            c.dispatch(update(31,'/jobs'));c.dispatch(update(32,'/status'));wait_idle(c.engine)
            require(not journal.pending() and outbox.count()==0,'natural job did not finish')
            first_receipt=outbox.latest_receipt(OWNER,str(BOT));require(first_receipt and first_receipt['review']['job']==first['_queue_id'],'natural preview receipt missing')
            sends=edge.events('upload');require(len(sends)==1 and sends[0]['accepted'] is True,'natural preview not acknowledged exactly once')
            require('Degraded:' in sends[0]['caption'] and 'silent' in sends[0]['caption'].lower(),'missing visible absent-soundtrack warning')
            cfg=json.loads((cache/'config.json').read_text(encoding='utf-8')); masters=list((data/'edits').glob('*.mp4'));require(len(masters)==1,'natural exact master count')
            first_master=masters[0];first_evidence=verify_case(cache,first_master,edge.root/sends[0]['file'],first_receipt,chosen_record(cache,first_receipt),source_info,original=False)
            visible=[sends[0]['caption']]+[x['text'] for k in ('sendMessage','editMessageText') for x in edge.events(k)]
            first_evidence['degraded_warning_visible']=True
            first_evidence['specific_empty_catalog_cause_visible']=any('No authorized local soundtrack' in x for x in visible)
            first_evidence['recovery_guidance_visible']=any('upload an authorized' in x.lower() or 'send an authorized audio' in x.lower() for x in visible)
            first_evidence['declared_dimensions']=[sends[0]['width'],sends[0]['height']]
            first_evidence['declared_dimensions_match_actual_preview']=first_evidence['declared_dimensions']==[first_evidence['preview']['width'],first_evidence['preview']['height']]
            require(sha(fixture)==source_hash and cfg['last'][str(OWNER)]['paths']==[str(fixture.resolve())],'original local source retained')
            c.dispatch(update(33,'/review'));require(any(str(first_receipt['message']) in x['text'] and 'Telegram-acknowledged preview' in x['text'] for x in edge.events('sendMessage')),'natural review report missing verified receipt')
            c.dispatch(update(40,ORIGINAL,media=True,file_size=fixture.stat().st_size));jobs=journal.jobs_for_chat(OWNER);require(len(jobs)==1,'uploaded original brief not durably admitted')
            second=jobs[0][0];require(second['items'][0]['kind']=='tg' and second['items'][0]['file_id']==FILE_ID and second['text']==ORIGINAL,'actual upload job identity')
            require(second['settings_snapshot']['automusic'] is True,'original request should override rather than mutate automatic default')
            c.dispatch(update(41,'/status'));wait_idle(c.engine)
            require(not journal.pending() and outbox.count()==1,'explicit rejection was not persisted for retry')
            require(outbox.latest_receipt(OWNER,str(BOT))==first_receipt,'unconfirmed preview incorrectly reported delivered')
            sends=edge.events('upload');require(len(sends)==2 and not sends[1]['accepted'],'expected definitive synthetic first upload rejection for second job')
            pending=outbox.due(now=10**12);require(len(pending)==1 and pending[0]['review']['job']==second['_queue_id'],'pending exact job review binding')
            require(pending[0]['review']['preview_sha']==sends[1]['sha256']==sha(outbox.path(pending[0]['id'])),'pending exact bytes')
            cfg=json.loads((cache/'config.json').read_text(encoding='utf-8'));last=cfg['last'][str(OWNER)];require(last['job_id']==second['_queue_id'] and len(last['paths'])==1 and sha(last['paths'][0])==source_hash,'uploaded source exact retained bytes')
            masters=list((data/'edits').glob('*.mp4'));require(len(masters)==2,'second master missing or duplicate')
            second_master=next(x for x in masters if x!=first_master);master_hash=sha(second_master)
            require(pending[0]['review']['master_sha']==master_hash,'pending master exact bytes')
            stop_worker(h);h=None
            # Simulate a stale supervisor offset after an already durable intake.
            # The production accepted ledger must prevent duplicate admission.
            restored_info=dict(info,offset=40);updater.save(controller/'telegram.json',restored_info)
            c=updater.Control(controller,data,None,api,restored_info);h=start_worker(root,data,edge,fixture,home/'child-2.log');c.engine=h[0]
            c.dispatch(update(40,ORIGINAL,media=True,file_size=fixture.stat().st_size));require(not journal.pending(),'same update re-admitted across restart')
            end=time.monotonic()+90
            while time.monotonic()<end and outbox.count():time.sleep(.5)
            require(outbox.count()==0,'production retry worker did not resume pending delivery')
            sends=edge.events('upload');require(len(sends)==3 and sends[2]['accepted'] is True and sends[1]['sha256']==sends[2]['sha256'],'exact preview retry not confirmed or duplicate')
            receipt=outbox.latest_receipt(OWNER,str(BOT));require(receipt and receipt['review']['job']==second['_queue_id'] and receipt['message']==sends[2]['seq']+1000,'second exact acknowledgement binding')
            require(sha(second_master)==master_hash and len(list((data/'edits').glob('*.mp4')))==2,'no new render/master during delivery restart')
            second_evidence=verify_case(cache,second_master,edge.root/sends[2]['file'],receipt,chosen_record(cache,receipt),source_info,original=True)
            second_evidence['declared_dimensions']=[sends[2]['width'],sends[2]['height']]
            second_evidence['declared_dimensions_match_actual_preview']=second_evidence['declared_dimensions']==[second_evidence['preview']['width'],second_evidence['preview']['height']]
            require(sends[1]['width']==sends[2]['width'] and sends[1]['height']==sends[2]['height'] and sends[1]['duration']==sends[2]['duration'] and sends[1]['caption']==sends[2]['caption'] and sends[1]['markup']==sends[2]['markup'],'restarted retry changed transport payload')
            require(len(edge.events('getFile'))==len(edge.events('download'))==1 and edge.events('download')[0]['sha256']==source_hash,'actual Telegram upload source transport duplicated or changed')
            c.dispatch(update(42,'/review'));require(any(str(receipt['message']) in x['text'] and receipt['review']['preview_sha'][:16] in x['text'] for x in edge.events('sendMessage')),'restart review does not report exact accepted preview')
            c.dispatch(update(43,'/status'));wait_idle(c.engine);stop_worker(h);h=None
            require(len(edge.events('menu'))==2,'actual private command menu not registered after restart')
            require(not any(edge.events(k) for k in ('blocked_network','blocked_process','unexpected_http')),'unexpected network or subprocess attempted')
            require(not journal.pending() and outbox.count()==0,'final queue/outbox not complete')
            with contextlib.closing(journal.connect()) as db:
                accepted=db.execute('SELECT bot,update_id FROM accepted ORDER BY update_id').fetchall()
            require(accepted==[(str(BOT),30),(str(BOT),40)],'exact durable intake ledger not preserved')
            report=dict(scope='hermetic Telegram HTTP edge only; actual managed pipe, intake, journal, native render, outbox restart and simulated acknowledgement; NOT live Telegram/model/creative preference',source_commit=COMMIT,source_tree=TREE,manifest=MANIFEST,source_sha256=source_hash,source=source_info,natural_no_song=first_evidence,explicit_original=second_evidence,unauthorized_rejected=True,actual_owner_menu_after_restart=True,job_update_ids=[30,40],duplicate_stale_offset_rejected=True,explicit_definitive_upload_rejection_then_verified_exact_retry=True,source_transport_getfile_calls=1,actual_source_downloads=1,accepted_preview_count=2,upload_attempts=3,live_telegram=False,model_used=False,external_network_attempts=0,source_media_retained_after_test=False,full_creative_quality_proven=False)
            receipt_path.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
            print('TELEGRAM_E2E '+json.dumps(report,sort_keys=True),flush=True)
        except BaseException:
            # Keep only useful bounded text diagnostics; all media stays disposable.
            for log in sorted(home.glob('child-*.log')):
                print('CHILD LOG TAIL',log.name,log.read_text(encoding='utf-8',errors='replace')[-6000:],file=sys.stderr)
            raise
        finally:
            if h is not None:
                engine,watcher,log=h
                if engine.p.poll() is None:engine.p.kill();engine.p.wait()
                watcher.cancel();log.close()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--checkout',required=True,type=Path);ap.add_argument('--receipt',type=Path);ap.add_argument('--worker',action='store_true');ap.add_argument('--edge',type=Path);ap.add_argument('--fixture',type=Path);a=ap.parse_args()
    root=a.checkout.resolve(strict=True)
    if a.worker:return child(root,a.edge,a.fixture)
    require(a.receipt is not None,'receipt required');run(root,a.receipt.resolve())

if __name__=='__main__':main()
