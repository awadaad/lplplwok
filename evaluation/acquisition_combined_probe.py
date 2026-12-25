"""Local combined smoke; independently authored silent picture fixtures only.
Provider/discovery and native downloader process are mocked. Actual transport
receipt parser, FFprobe/local decode/commit hash, raw visual analysis, trusted
synthetic track matcher, acquisition_receipt, aggregate and gather are live.
This proves plumbing and synthetic track decisions, not real face recognition.
"""
from pathlib import Path
import tempfile,hashlib,shutil,json,sys,re,os,ast,inspect
from contextlib import ExitStack
from types import SimpleNamespace
from unittest import mock
import cv2,numpy as np

def offline(event,args):
    if event.startswith("socket."):raise RuntimeError("No external network in combined smoke")
def vid(i):return f"video{i:06d}"
def generate(path,i):
    w,h=640,480
    out=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),30,(w,h))
    assert out.isOpened()
    rng=np.random.default_rng(42+i)
    tex=rng.integers(30,180,(h,w,3),dtype=np.uint8)
    try:
        for j in range(240):
            if j<30:
                im=np.full((h,w,3),(10,10,20),np.uint8)
                cv2.putText(im,'TITLE',(85,260),cv2.FONT_HERSHEY_SIMPLEX,3,(230,230,230),7)
            else:
                im=np.roll(tex,j*7,axis=1).copy()
                x=int((j-30)*9%440)
                cv2.rectangle(im,(x,110),(x+140,360),(40,190,40),-1)
                cv2.putText(im,'ACTION',(12,50),cv2.FONT_HERSHEY_SIMPLEX,1.4,(250,250,250),4)
            out.write(im)
    finally:out.release()

def entry(i,d=60.):
    return dict(id=vid(i),duration=d,title=f'Ava Star interview fixture {i}',channel=f'fixture-channel-{i}',site='yt')


def main():
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix="combined-probe-private-data-") as data:
        os.environ["EDITOR_DATA"]=data
        os.environ["EDITOR_OFFLINE"]="1"
        os.environ["HF_HUB_OFFLINE"]="1"
        os.environ["TRANSFORMERS_OFFLINE"]="1"
        import editor_ai as e
        from studio import acquisition
        from studio.analysis_memo import AnalysisMemo
        if not callable(getattr(e,"acquisition_receipt",None)):
            raise RuntimeError("Requires actual reviewed creative acquisition_receipt and transport SHA implementation")
        with tempfile.TemporaryDirectory(prefix='actual-acquisition-combined-') as td, ExitStack() as stack:
            root=Path(td);dest=root/'acquired';dest.mkdir()
            a,b=np.eye(2,128,dtype=np.float32)
            indices=(0,1,10,11,12)
            authored={}
            for i in indices:
                p=root/f'authored-{vid(i)}.mp4';generate(p,i);authored[vid(i)]=p
                inf=e.media_info(p)
                assert inf['has_video'] and not inf['has_audio'] and abs(inf['duration']-8.)<.05
            real_sh=e.sh;real_analyze=e.analyze
            downloads=[];searches=[];messages=[];analyzed=[]
            def provider_search(q,n,site):
                searches.append(q)
                if 'Étoile' in q or 'en concert' in q or 'meilleurs' in q or 'moments' in q:
                    return [entry(10),entry(11),entry(12,20)]
                return [entry(0),entry(1),entry(12,20)]
            def screen(cands,name,ref,progress,limit):
                for x in cands:
                    x.update(R=.8,Q=1.,cls='highly relevant',why=['synthetic metadata candidate'],
                             qwhy=['synthetic resolution hint'],dhash=None,meta={'max_h':640,'duration':x['duration'],'title':x['title'],'license':'locally authored fixture'})
                return cands
            def native(cmd,**kw):
                if cmd[0]!='mock-yt-dlp':return real_sh(cmd,**kw)
                if '--flat-playlist' in cmd:return SimpleNamespace(returncode=0,stdout=b'{}',stderr=b'')
                assert '--print-to-file' in cmd
                assert '[acodec=none]' in cmd[cmd.index('-f')+1]
                assert '--cookies-from-browser' not in cmd
                ident=re.search(r'[?&]v=([A-Za-z0-9_-]+)',cmd[-1]).group(1)
                receipt_path=Path(cmd[cmd.index('--print-to-file')+2].replace('%%','%'))
                requested=[cmd[i+1] for i,value in enumerate(cmd) if value=='--download-sections']
                assert requested
                downloads.append((ident,requested))
                for req in requested:
                    lo,hi=map(float,req[1:].split('-'))
                    p=receipt_path.parent/f'moment_{lo:.1f}.mp4'
                    shutil.copyfile(authored[ident],p)
                    with receipt_path.open('a',encoding='utf-8') as f:f.write('\t'.join(map(json.dumps,[ident,lo,hi,str(p)]))+'\n')
                return SimpleNamespace(returncode=0,stdout=b'',stderr=b'')
            def actual_analysis(path,info,progress):
                ident=re.search(r'video\d{6}',Path(path).name).group(0)
                with mock.patch.object(e,'face_detector',return_value=None),mock.patch.object(e,'person_segmenter',return_value=None), \
                     mock.patch.object(e.cv2,'HOGDescriptor',side_effect=RuntimeError()),mock.patch.object(e,'scene_cuts',return_value=[]):
                    an=real_analyze(path,info,progress)
                # Controlled identity feature observations at authored action-marker
                # times. Images are abstract, no actual person is being identified.
                vector=a if int(ident[5:])>=10 else b
                an['fobs']=[(i,vector.copy(),(.5,.5,.3,.3),1.) for i in range(6,29,2)]
                an['embs']=[(i,vector.copy()) for i in range(6,29,2)]
                analyzed.append((ident,an['acquisition_quality_bins'],list(an['cut_times'])))
                return an
            stack.enter_context(mock.patch.object(e,'acquisition_subject_context',return_value={'facts':[('WORK','rapper')],'aliases':[],'entity_id':'Q123'}))
            stack.enter_context(mock.patch.object(e,'wikidata_is_human',return_value=True))
            stack.enter_context(mock.patch.object(e,'reference_identity',return_value={'entity_bound':True,'gallery':[a],'emb':a,'sources':['your photo']}))
            stack.enter_context(mock.patch.object(e,'person_locale',return_value={'langs':['fr'],'names':['Ava Étoile'],'country':'FR'}))
            stack.enter_context(mock.patch.object(e,'_search',side_effect=provider_search))
            stack.enter_context(mock.patch.object(e,'_ytdlp',return_value=['mock-yt-dlp','--ignore-config']))
            stack.enter_context(mock.patch.object(e,'sh',side_effect=native))
            stack.enter_context(mock.patch.object(e,'prescreen',side_effect=screen))
            stack.enter_context(mock.patch.object(e,'analyze',side_effect=actual_analysis))
            stack.enter_context(mock.patch.dict(e.YT_BLOCK,bot=False,login=False))
            stack.enter_context(mock.patch.dict(e.AI,ok=False))
            e.CANCEL.clear()
            result=e.gather_footage('Ava Star',dest,lambda text=None,**kw:messages.append(text),n_videos=8,
                                   per_video=1,clip_len=8.,brief='make an edit of Ava Star',target_length=6.,
                                   analysis_memo=AnalysisMemo())
            receipts=[];bindings=[]
            for path,meta in result:
                digest=hashlib.sha256(Path(path).read_bytes()).hexdigest()
                assert digest==meta['sha256']
                assert digest==hashlib.sha256(authored[meta['vid']].read_bytes()).hexdigest()
                info=e.media_info(path)
                assert info['has_video'] and not info['has_audio']
                rec=meta['acquisition_review']
                assert rec['sha256']==digest and rec['section_clock_verified'] is False
                if int(meta['vid'][5:])<10:assert rec['windows']==[]
                else:assert rec['windows'] and all(1.0<=w['start']<w['end']<=8.0 for w in rec['windows'])
                receipts.append(rec)
                bindings.append(dict(vid=meta['vid'],sha256=digest,decoded_duration=info['duration'],has_audio=info['has_audio']))
            coverage=acquisition.verified_coverage(receipts,6.,8.)
            assert coverage['met'], (coverage,receipts,messages[-3:])
            assert any('verified coverage target reached' in str(m) for m in messages)
            assert len({m['vid'] for _,m in result})==len(downloads)==len(result)
            assert any(int(x[0][5:])<10 for x in downloads) and any(int(x[0][5:])>=10 for x in downloads)
            assert len(analyzed)==len(result)
            print(json.dumps({'actual_silent_local_files':len(result),'native_transport_calls':downloads,
              'actual_decoded_analysis':analyzed,'receipt_windows':[{'vid':r['vid'],'identity':r['identity'],'quality':r['quality'],'relevance':r['relevance'],'windows':r['windows']} for r in receipts],
              'verified_coverage':coverage,'source_bindings':bindings,'last_progress':messages[-1],
              'scope':'Locally authored silent abstract marker pictures; actual transport receipt/decode/analysis/track/qualified-window logic, provider/prescreen/native transfer and synthetic marker observations mocked. Not real-world identity recognition, external source access or artistic quality proof.',
              'core_function_sha256':{name:hashlib.sha256(ast.dump(ast.parse(inspect.getsource(getattr(e,name))).body[0],include_attributes=False).encode()).hexdigest() for name in ('gather_footage','review_acquired_footage','_download_moments','acquisition_receipt')}},indent=2))


if __name__=="__main__":main()
