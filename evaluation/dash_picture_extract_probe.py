"""Bounded no-audio DASH sample evidence. Fixed official ITEC 2014 manifest
SHAs, video representations, and three non-overlapping 10s segments per work.
Not a full source visual profile. All file bytes transient; only hashes,
measured scoped observations and numerical evidence are retained.
"""
import json,os,math,re,time,hashlib,struct,subprocess,tempfile,sys
from pathlib import Path
from statistics import median
from urllib.parse import urljoin,urlparse
from xml.etree import ElementTree as ET
import requests

ROOT=None
REPO=Path(__file__).resolve().parents[1]
SOURCES=[
    dict(key='BigBuckBunny',title='Big Buck Bunny',creator='Sacha Goedegebure / Blender Foundation (Peach Open Movie Project)',license='CC BY 3.0',rights='https://peach.blender.org/about/',duration=596.46,manifest_sha256='1df20d78b17cea556c6a28fd3806e08e06e09753414ea640245c3131f7e08d27',bandwidth=503270,dimensions=[854,480],segments=[12,30,48],expected_prefix='bunny_503270bps/',genre='animation/cinema'), # pragma: allowlist secret -- public manifest digest
    dict(key='ElephantsDream',title='Elephants Dream',creator='Bassam Kurdali / Orange Open Movie Project, Blender Foundation and Netherlands Media Art Institute',license='CC BY 2.5',rights='https://orange.blender.org/press/',duration=653.79,manifest_sha256='232a28392373c8f241d6bab622a5a8b7e7d74912d5de196cab8e260467401191',bandwidth=502277,dimensions=[854,480],segments=[14,33,53],expected_prefix='ed_502277bps/',genre='animation/cinema'), # pragma: allowlist secret -- public manifest digest
    dict(key='TearsOfSteel',title='Tears of Steel',creator='Ian Hubert / Blender Institute (Mango Open Movie Project)',license='CC BY 3.0',rights='https://mango.blender.org/about/',duration=734.17,manifest_sha256='5ae57d4d2836e1c1d8b7fb214cde169eac3055b3b951f3317c8620470c66b69a',bandwidth=805701,dimensions=[640,360],segments=[15,37,59],expected_prefix='tos_805701bps/',genre='cinema/VFX'), # pragma: allowlist secret -- public manifest digest
]
PER_SOURCE_CAP=24*1024*1024
PER_OBJECT_CAP=8*1024*1024
NS={'m':'urn:mpeg:dash:schema:mpd:2011'}
DATASET='https://dash.itec.aau.at/dash-dataset/'
BASE='https://ftp.itec.aau.at/datasets/DASHDataset2014/'
def sha(b):return hashlib.sha256(b).hexdigest()
def u32(b,p=0):return struct.unpack_from('>I',b,p)[0]
def u64(b,p=0):return struct.unpack_from('>Q',b,p)[0]
def fail(m): raise ValueError(m)
def need(c,m):
    if not c: fail(m)
def boxlist(b):
    pos=0
    while pos<len(b):
        need(pos+8<=len(b),'truncated box header')
        z=u32(b,pos);tp=b[pos+4:pos+8];h=8
        if z==1:
            need(pos+16<=len(b),'truncated extended header')
            z=u64(b,pos+8);h=16
        need(z>=h and pos+z<=len(b),'invalid box size')
        yield tp,b[pos+h:pos+z],pos,z
        pos+=z
def child(data,tp):
    v=[b for t,b,_,_ in boxlist(data) if t==tp]
    need(len(v)==1,f'expected exactly one {tp.decode()}');return v[0]
def fullbox_id(data):
    need(len(data)>=8,'fullbox ID missing');return u32(data,4)
def init_info(data):
    tops=list(boxlist(data));need(set(t for t,_,_,_ in tops)<={b'ftyp',b'moov',b'free',b'wide'},'unexpected init top-level box (no media permitted)')
    moov=child(data,b'moov')
    trak=child(moov,b'trak')
    mdia=child(trak,b'mdia'); hdlr=child(mdia,b'hdlr')
    need(hdlr[8:12]==b'vide','only one vide track permitted')
    tkhd=child(trak,b'tkhd');mdhd=child(mdia,b'mdhd')
    need(tkhd[0] in(0,1) and mdhd[0] in(0,1),'unsupported init fullbox')
    track=u32(tkhd,20 if tkhd[0] else 12)
    timescale=u32(mdhd,20 if mdhd[0] else 12)
    need(track>0 and timescale>0,'bad init track ID/timescale')
    stsd=child(child(child(mdia,b'minf'),b'stbl'),b'stsd')
    need(u32(stsd,4)==1 and len(stsd)>=16 and stsd[12:16] in (b'avc1',b'avc3'),'clear AVC video sample entry required')
    return dict(track=track,timescale=timescale,handler='vide',codec=stsd[12:16].decode())
def inspect_moof(data,track):
    moof=child(data,b'moof');traf=child(moof,b'traf')
    tfhd=child(traf,b'tfhd');need(fullbox_id(tfhd)==track,'fragment track ID differs from init')
    need(not any(t in {b'senc',b'saiz',b'saio'} for t,_,_,_ in boxlist(traf)),'encrypted fragments not permitted')
    tfdt=child(traf,b'tfdt');need(tfdt[0] in(0,1),'unsupported tfdt')
    decode_start=u64(tfdt,4) if tfdt[0] else u32(tfdt,4)
    truns=[b for t,b,_,_ in boxlist(traf) if t==b'trun']
    need(truns,'no samples');count=sum(fullbox_id(t) for t in truns)
    return dict(decode_start=decode_start,samples=count,track=track)
class Access:
    def __init__(self): self.s=requests.Session();self.total=0;self.manifest_requests=0;self.range_requests=0;self.picture_objects=0
    def allowed(self,url):
        p=urlparse(url);need(p.scheme=='https' and p.netloc=='ftp.itec.aau.at' and p.path.startswith('/datasets/DASHDataset2014/') and not p.query and not p.fragment,'unexpected URL')
    def get(self,url,limit,*,expected_status=200,headers=None,exact_size=None,expected_etag=None,expected_range=None,metadata=False):
        self.allowed(url);need(limit>0 and self.total+limit<=PER_SOURCE_CAP,'per-source cap')
        with self.s.get(url,timeout=(8,20),stream=True,allow_redirects=False,headers={'Accept-Encoding':'identity',**(headers or {})}) as r:
            need(r.status_code==expected_status,f'HTTP {r.status_code} before body')
            n=int(r.headers.get('Content-Length','-1'))
            need(0<n<=limit and (exact_size is None or n==exact_size),'unexpected Content-Length before body')
            if expected_etag is not None:need(r.headers.get('ETag')==expected_etag,'ETag differs')
            if expected_range is not None:need(r.headers.get('Content-Range')==expected_range,'Content-Range differs')
            need(r.headers.get('Content-Encoding','identity')=='identity','encoded transport rejected')
            out=bytearray()
            for chunk in r.iter_content(16384):
                out.extend(chunk);self.total+=len(chunk)
                need(len(out)<=n and self.total<=PER_SOURCE_CAP,'body exceeded limit')
            need(len(out)==n,'incomplete transfer')
            return bytes(out),dict(url=url,bytes=n,etag=r.headers.get('ETag'),sha256=sha(out))
    def head(self,url,limit):
        self.allowed(url)
        with self.s.head(url,timeout=(8,20),allow_redirects=False,headers={'Accept-Encoding':'identity'}) as r:
            need(r.status_code==200,f'HEAD HTTP {r.status_code}')
            n=int(r.headers.get('Content-Length','-1'));etag=r.headers.get('ETag')
            need(0<n<=limit and etag and not etag.startswith('W/'),'missing strong ETag or size before payload')
            return n,etag
    def readrange(self,url,a,b,total,etag):
        self.range_requests+=1
        data,_=self.get(url,b-a+1,expected_status=206,headers={'Range':f'bytes={a}-{b}','If-Match':etag},exact_size=b-a+1,expected_etag=etag,expected_range=f'bytes {a}-{b}/{total}',metadata=True)
        return data
    def fragment(self,url,init,expected_start):
        total,etag=self.head(url,PER_OBJECT_CAP)
        pos=0;all_meta=[];top=[];moof_info=[];mdats=0
        # Do not request mdat bytes until all top-level boxes and every
        # fragment track ID have proved that only the vetted picture track exists.
        while pos<total:
            need(len(top)<16 and pos+8<=total,'unexpected fragment structure')
            header=self.readrange(url,pos,pos+7,total,etag)
            size=u32(header);typ=header[4:8];hlen=8
            if size==1:
                extra=self.readrange(url,pos+8,pos+15,total,etag);size=u64(extra);header+=extra;hlen=16
            need(size>=hlen and pos+size<=total,'invalid fragment box range')
            top.append([typ.decode('ascii'),pos,size])
            if typ==b'mdat':
                mdats+=1;all_meta.append((pos,header))
            else:
                need(typ in {b'styp',b'sidx',b'moof',b'free'},f'unsupported fragment top box {typ}')
                need(size<=256*1024,'metadata box oversized')
                box=header if size==hlen else header+self.readrange(url,pos+hlen,pos+size-1,total,etag)
                all_meta.append((pos,box))
                if typ==b'moof':moof_info.append(inspect_moof(box,init['track']))
            pos+=size
        need(mdats==1 and len(moof_info)==1,'one mdat and one verified moof required')
        m=moof_info[0];need(235<=m['samples']<=245,'unexpected video sample count')
        need(abs(m['decode_start']/init['timescale']-expected_start)<=.4,'fragment decode clock not expected 10s interval')
        data,info=self.get(url,total,headers={'If-Match':etag},exact_size=total,expected_etag=etag)
        need(all(data[p:p+len(b)]==b for p,b in all_meta),'metadata changed during GET')
        self.picture_objects+=1
        return data,{**info,'moof':m,'top_boxes':top,'verified_picture_only_before_mdat':True}
def probe_local(path):
    report=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,codec_name,width,height,start_time,duration,avg_frame_rate:format=duration,start_time','-of','json',str(path)],timeout=30))
    need(len(report['streams'])==1 and report['streams'][0]['codec_type']=='video' and report['streams'][0]['codec_name']=='h264','local ffprobe did not prove single H264 video')
    return report
def run_one(row,editor):
    a=Access();url=BASE+row['key']+'/10sec/'+row['key']+'_10s_simple_2014_05_09.mpd'
    manifest,mpd=a.get(url,64*1024)
    need(sha(manifest)==row['manifest_sha256'],'MPD changed after prereg')
    need(b'<!DOCTYPE' not in manifest and b'<!ENTITY' not in manifest,'XML entities denied')
    r=ET.fromstring(manifest);need(r.attrib.get('type')=='static' and not r.findall('.//m:ContentProtection',NS),'not clear static content')
    need(not r.findall('.//m:BaseURL',NS),'unexpected base URL')
    eligible=[]
    for aset in r.findall('.//m:AdaptationSet',NS):
        for v in aset.findall('m:Representation',NS):
            if v.get('mimeType')=='video/mp4' and v.get('codecs','').startswith('avc1.') and int(v.get('bandwidth','0'))==row['bandwidth']:
                need(all(x.get('mimeType')=='video/mp4' and x.get('codecs','').startswith('avc1.') for x in aset.findall('m:Representation',NS)),'mixed/uncertain adaptation')
                eligible.append((aset,v))
    need(len(eligible)==1,'exact picture representation absent')
    aset,v=eligible[0];need([int(v.get('width')),int(v.get('height'))]==row['dimensions'] and v.get('frameRate')=='24','representation dimensions/frame rate changed')
    st=aset.find('m:SegmentTemplate',NS);need(st is not None and int(st.get('startNumber'))==1 and int(st.get('duration'))/int(st.get('timescale'))==10,'unexpected segment schedule')
    def expand(template,number=None):
        value=template.replace('$Bandwidth$',str(row['bandwidth']))
        if number is not None:value=value.replace('$Number$',str(number))
        need(value.startswith(row['expected_prefix']) and '$' not in value and '..' not in value,'unexpected path expansion')
        return urljoin(url,value)
    init_url=expand(st.get('initialization'));init_n,init_etag=a.head(init_url,128*1024)
    init_bytes,init_record=a.get(init_url,init_n,headers={'If-Match':init_etag},exact_size=init_n,expected_etag=init_etag)
    init=init_info(init_bytes)
    result={**row,'publisher':DATASET,'mpd':mpd,'init':{**init_record,**init},'scope':[],'observations':[],'limits':{'source_bytes':PER_SOURCE_CAP,'max_picture_segments':3,'audio_streams':0}}
    parts=[]
    import cv2,numpy as np
    # Keep only visually inspectable sample frames in a transient contact sheet
    # pending review; do not retain raw video, or any frames in repo.
    images=[]
    with tempfile.TemporaryDirectory(prefix='picture-only-',dir=ROOT) as td:
        td=Path(td); ip=td/'init.mp4';ip.write_bytes(init_bytes);probe_local(ip)
        for segnum in row['segments']:
            start=(segnum-1)*10
            segment,srec=a.fragment(expand(st.get('media'),segnum),init,start)
            clip=td/'sample-frag.mp4';clip.write_bytes(init_bytes+segment)
            p=probe_local(clip);q=p['streams'][0];need([q['width'],q['height']]==row['dimensions'],'local dimensions changed')
            need(abs(float(q.get('start_time','-99'))-start)<.4,'local presentation start differs')
            # Normalize only local validated picture timestamps, stream-copy.
            local=td/'sample.mp4'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',str(clip),'-map','0:v:0','-c:v','copy','-an',str(local)],check=True,timeout=45)
            q2=probe_local(local);need(abs(float(q2['format']['duration'])-10)<.25,'local duration not 10s')
            measured=editor.measure_clip(str(local),max_sec=10,thumbs=True,visual_only=True)
            need(measured is not None and abs(measured['dur']-10)<.25,'measurement incomplete')
            frames=measured.pop('_thumbs');measured.pop('_sample_start',None)
            need(frames is not None and len(frames)>=38,'sample frames missing')
            cuts=measured['_cuts'];tm=[1.,5.,9.]
            # Observe adjacent samples near at most two strongest candidate
            # histogram edges, deterministic first two interior candidates.
            pairs=[]
            for cut in [c for c in cuts if .5<c<9.5][:2]:
                k=round(cut*4); left=max(0,k-1); right=min(len(frames)-1,k+1)
                pairs.extend([left/4,right/4])
            sel=sorted(set(tm+pairs))
            for t in sel:
                image=frames[min(len(frames)-1,round(t*4))]
                images.append((start+t,cv2.resize(image,(270,152))))
            result['scope'].append([start,start+measured['dur']])
            result['observations'].append({'segment':srec,'ffprobe':p,'sample_scope':[start,start+measured['dur']],'contact_times':[start+t for t in sel],'numeric':measured})
            parts.append(measured)
            clip.unlink();local.unlink()
    from studio.curated_references import pace_evidence
    result['scoped_summary']={k:float(median(p[k] for p in parts)) for k in ('hits','bw','lum','sat','hue','aspect')}
    ev=pace_evidence(parts);ev.pop('shot',None) # No full-work or measured global shot prior.
    result['scoped_summary'].update(ev,dur=sum(p['dur'] for p in parts),format=parts[0]['format'])
    result['scoped_summary']['palette']=max(sorted(set(p['palette'] for p in parts)),key=lambda c:sum(p['palette']==c for p in parts))
    result['network']={'bytes':a.total,'metadata_ranges':a.range_requests,'picture_segments':a.picture_objects}
    result['scope_limit']='3 disjoint 10s extracts, no full-work claim, no pace prior; histogram changes are candidate events not verified human cut list.'
    # Transient contact sheet only. Caller inspects, then removes.
    cols=3;rows=math.ceil(len(images)/cols);sheet=np.zeros((rows*180,cols*270,3),np.uint8)
    for i,(t,image) in enumerate(images):
        y=(i//cols)*180;x=(i%cols)*270
        sheet[y:y+152,x:x+270]=image
        cv2.putText(sheet,f'{t:.2f}s',(x+5,y+171),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1)
    output=ROOT/f'{row["key"]}-contact.jpg';need(cv2.imwrite(str(output),sheet),'contact sheet write failed')
    return result

def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved-picture-only-sampling',action='store_true',required=True)
    parser.add_argument('--output-dir',type=Path,required=True,help='Disposable analysis directory outside the checkout')
    parser.add_argument('--keep-contact-sheets',action='store_true',help='Temporary pictures for manual review; delete after inspection')
    args=parser.parse_args()
    global ROOT
    ROOT=args.output_dir.resolve()
    need(not ROOT.is_relative_to(REPO),'output must be outside repository')
    ROOT.mkdir(parents=True,exist_ok=True)
    need(not any(ROOT.iterdir()),'output directory must be empty')
    before=time.monotonic();result=[]
    with tempfile.TemporaryDirectory(prefix='editor-no-model-',dir=ROOT) as d:
        os.environ.update(EDITOR_DATA=d,EDITOR_AI='off',EDITOR_RIFE='off',EDITOR_POSE='off',EDITOR_MATTE='off',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2')
        sys.path.insert(0,str(REPO));import editor_ai as editor
        for row in SOURCES:
            try:
                x=run_one(row,editor);result.append(x);print('SCOPED',row['key'],json.dumps({'scope':x['scope'],'summary':x['scoped_summary'],'network':x['network']}),flush=True)
            except Exception as e:
                result.append({**row,'error':type(e).__name__+': '+str(e)});print('EXCLUDED',row['key'],type(e).__name__,str(e),flush=True)
    (ROOT/'observed.json').write_text(json.dumps({'elapsed_seconds':round(time.monotonic()-before,3),'sources':result},indent=2,ensure_ascii=True)+'\n')
    if not args.keep_contact_sheets:
        for path in ROOT.glob('*-contact.jpg'):
            path.unlink()
if __name__=='__main__':main()
