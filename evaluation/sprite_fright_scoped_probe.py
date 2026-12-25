"""One fixed modern CC-licensed Sprite Fright picture-only DASH test edition.
No audio, complete movie, alternate source/representation, model, or raw retention.
"""
import json,os,math,time,sys,subprocess,tempfile
from pathlib import Path
from statistics import median
from urllib.parse import urljoin,urlparse
from xml.etree import ElementTree as ET
import cv2,numpy as np
ROOT=None
REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from evaluation import dash_picture_extract_probe as old
SOURCE=dict(title='Sprite Fright',creator='Matthew Luhn / co-director Hjalti Hjalmarsson / Blender Studio',
    rights='https://studio.blender.org/projects/sprite-fright/pages/about/',license='CC BY 1.0; original project explicit license, incidental logos/trademarks excluded',
    attribution='(CC) Blender Foundation | studio.blender.org',creator_source='https://www.blender.org/press/sprite-fright-open-movie/',
    provider='https://docs.gcore.com/streaming/getting-started/demo',mpd='https://demo-public.gvideo.io/videos/2675_iKbrdNMcS9ylGuw/master.mpd',
    manifest_sha256='468ca80191f7f440620fff7649f4157b259bb22e977c97087d7b01897d88c084',duration=629.869, # pragma: allowlist secret -- public manifest digest
    representation='f2-v1-x3',dims=[1118,468],fps=24,bandwidth=800000,segment_pairs=[[21,22],[53,54],[84,85]],segment_duration=6,
    scope=[[120,132],[312,324],[498,510]],cohort='blender-open-film-projects',genre='modern animation/horror-comedy cinema')
class Access(old.Access):
    def allowed(self,url):
        p=urlparse(url)
        old.need(p.scheme=='https' and p.netloc=='demo-public.gvideo.io' and p.path.startswith('/videos/2675_iKbrdNMcS9ylGuw/') and not p.query and not p.fragment,'unexpected official demo source URL')
    def fragment(self,url,init,start):
        total,etag=self.head(url,old.PER_OBJECT_CAP);pos=0;all_meta=[];top=[];infos=[];mdats=0
        while pos<total:
            old.need(len(top)<16 and pos+8<=total,'bad fragment structure')
            header=self.readrange(url,pos,pos+7,total,etag);size=old.u32(header);typ=header[4:8];hlen=8
            if size==1:
                extra=self.readrange(url,pos+8,pos+15,total,etag);size=old.u64(extra);header+=extra;hlen=16
            old.need(size>=hlen and pos+size<=total,'invalid fragment range')
            top.append([typ.decode('ascii'),pos,size])
            if typ==b'mdat':mdats+=1;all_meta.append((pos,header))
            else:
                old.need(typ in {b'styp',b'sidx',b'moof',b'free',b'prft'} and size<=256*1024,'unexpected fragment metadata')
                box=header if size==hlen else header+self.readrange(url,pos+hlen,pos+size-1,total,etag)
                all_meta.append((pos,box))
                if typ==b'moof':infos.append(old.inspect_moof(box,init['track']))
            pos+=size
        old.need(mdats==1 and len(infos)==1,'one mdat and verified moof required')
        m=infos[0]
        old.need(m['samples']==144 and abs(m['decode_start']/init['timescale']-start)<.4,'unexpected source video clock/sample count')
        data,info=self.get(url,total,headers={'If-Match':etag},exact_size=total,expected_etag=etag)
        old.need(all(data[p:p+len(b)]==b for p,b in all_meta),'metadata changed during transfer')
        self.picture_objects+=1
        return data,{**info,'moof':m,'top_boxes':top,'verified_picture_only_before_mdat':True}
def run():
    a=Access();url=SOURCE['mpd'];manifest,mpd=a.get(url,64*1024)
    old.need(old.sha(manifest)==SOURCE['manifest_sha256'],'MPD changed after prereg')
    old.need(b'<!DOCTYPE' not in manifest and b'<!ENTITY' not in manifest,'XML entities denied')
    r=ET.fromstring(manifest);ns=old.NS
    old.need(r.get('type')=='static' and not r.findall('.//m:ContentProtection',ns),'unexpected MPD')
    choices=[]
    for aset in r.findall('.//m:AdaptationSet',ns):
        vs=aset.findall('m:Representation',ns)
        if vs and all(v.get('mimeType')=='video/mp4' and v.get('codecs','').startswith('avc1.') for v in vs):
            choices += [(aset,v) for v in vs if v.get('id')==SOURCE['representation']]
    old.need(len(choices)==1,'no exact clear video-only representation')
    aset,v=choices[0];period=r.find('m:Period',ns)
    old.need(all(x.find('m:BaseURL',ns) is None for x in (r,period,aset,v)),'selected video has unexpected base URL')
    old.need([int(v.get('width')),int(v.get('height'))]==SOURCE['dims'] and v.get('frameRate')=='24' and int(v.get('bandwidth'))==SOURCE['bandwidth'],'representation differs')
    st=aset.find('m:SegmentTemplate',ns);timeline=st.find('m:SegmentTimeline',ns)
    old.need(int(st.get('startNumber'))==1 and int(st.get('timescale'))==1000 and [x.attrib for x in timeline]==[{'d':'6000','r':'103'},{'d':'5833'}],'exact segment timeline changed')
    def expand(template,n=None):
        value=template.replace('$RepresentationID$',SOURCE['representation'])
        if n is not None:value=value.replace('$Number$',str(n))
        old.need('$' not in value and value.startswith('dash-') and '..' not in value and '/' not in value,'unexpected path')
        return urljoin(url,value)
    init_url=expand(st.get('initialization'));n,e=a.head(init_url,128*1024)
    ib,irec=a.get(init_url,n,headers={'If-Match':e},exact_size=n,expected_etag=e);init=old.init_info(ib)
    result={'source':SOURCE,'mpd':mpd,'init':{**irec,**init},'parts':[],'network':{}}
    images=[];parts=[]
    with tempfile.TemporaryDirectory(prefix='picture-sprite-',dir=ROOT) as td, tempfile.TemporaryDirectory(prefix='editor-no-model-',dir=ROOT) as data:
        td=Path(td);ip=td/'init.mp4';ip.write_bytes(ib);old.probe_local(ip);ip.unlink()
        os.environ.update(EDITOR_DATA=data,EDITOR_AI='off',EDITOR_RIFE='off',EDITOR_POSE='off',EDITOR_MATTE='off',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
        import editor_ai as editor
        for ns_,scope in zip(SOURCE['segment_pairs'],SOURCE['scope']):
            segments=[];refs=[]
            for number in ns_:
                seg,srec=a.fragment(expand(st.get('media'),number),init,(number-1)*6)
                segments.append(seg);refs.append(srec)
            f=td/'frag.mp4';f.write_bytes(ib+b''.join(segments))
            pr=old.probe_local(f);q=pr['streams'][0]
            old.need([q['width'],q['height']]==SOURCE['dims'] and abs(float(q['start_time'])-scope[0])<.4,'original source video clock differs')
            clip=td/'clip.mp4'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',str(f),'-map','0:v:0','-c:v','copy','-an',str(clip)],check=True,timeout=45)
            q2=old.probe_local(clip);old.need(abs(float(q2['format']['duration'])-12)<.25,'normalized picture duration differs')
            m=editor.measure_clip(str(clip),max_sec=12,thumbs=True,visual_only=True)
            old.need(m is not None and abs(m['dur']-12)<.25,'actual measurement incomplete')
            frames=m.pop('_thumbs');m.pop('_sample_start',None)
            old.need(frames is not None and len(frames)>=46,'actual stills absent')
            cuts=m['_cuts'];times=[1.,6.,11.]
            for cut in [x for x in cuts if .5<x<11.5][:2]:
                k=round(cut*4);times.extend([(k-1)/4,(k+1)/4])
            sel=sorted(set(times))
            for t in sel:images.append((scope[0]+t,cv2.resize(frames[min(len(frames)-1,round(t*4))],(270,152))))
            result['parts'].append(dict(scope=scope,segments=refs,ffprobe=pr,numeric=m,contact_times=[scope[0]+t for t in sel]))
            parts.append(m)
            f.unlink();clip.unlink()
    from studio.curated_references import pace_evidence
    ev=pace_evidence(parts);ev.pop('shot',None)
    result['scoped_summary']={k:float(median(p[k] for p in parts)) for k in ('hits','bw','lum','sat','hue','aspect')}
    result['scoped_summary'].update(ev,dur=sum(p['dur'] for p in parts),format=parts[0]['format'])
    result['network']={'bytes':a.total,'metadata_ranges':a.range_requests,'picture_segments':a.picture_objects}
    result['full_source_sha256']=None;result['advisory_only']=True
    result['scope_limit']='3 disjoint 12s picture-only extracts; no full-work claim or pace prior; histogram changes are candidate events'
    sheet=np.zeros((math.ceil(len(images)/3)*180,3*270,3),np.uint8)
    for i,(t,image) in enumerate(images):
        y=i//3*180;x=i%3*270;sheet[y:y+152,x:x+270]=image
        cv2.putText(sheet,f'{t:.2f}s',(x+5,y+171),cv2.FONT_HERSHEY_SIMPLEX,.45,(255,255,255),1)
    old.need(cv2.imwrite(str(ROOT/'sprite-contact.jpg'),sheet),'contact sheet write failed')
    result['raw_media_remaining']=False
    return result
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved-picture-only-sampling',action='store_true',required=True)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--keep-contact-sheet',action='store_true')
    args=parser.parse_args()
    ROOT=args.output_dir.resolve()
    old.need(not ROOT.is_relative_to(REPO),'output must be outside repo')
    ROOT.mkdir(parents=True,exist_ok=True)
    old.need(not any(ROOT.iterdir()),'output directory must be empty')
    start=time.monotonic();r=run();r['elapsed_seconds']=round(time.monotonic()-start,3)
    if not args.keep_contact_sheet:(ROOT/'sprite-contact.jpg').unlink()
    (ROOT/'observed.json').write_text(json.dumps(r,indent=2,ensure_ascii=True)+'\n')
    print('SCOPED',r['scoped_summary'],'NETWORK',r['network'],'SECONDS',r['elapsed_seconds'],flush=True)
