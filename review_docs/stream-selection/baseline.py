import base64, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path
import cv2,numpy as np

def command(args,**kw):
    p=subprocess.run(args,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=25,**kw)
    return p.stdout

def source(path,w,h,fps,n,color):
    rows=[]
    for i in range(n):
        x=np.empty((h,w,3),np.uint8);x[:]=color
        cv2.rectangle(x,(3+i%15,3),(12+i%15,12),(230,230,230),-1)
        cv2.rectangle(x,(w-15,h-12),(w-5,h-3),(35,35,35),-1)
        rows.append(x.tobytes())
    command(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(fps),'-i','-','-an','-threads','1','-c:v','libx264','-preset','ultrafast','-crf','12','-pix_fmt','yuv420p','-video_track_timescale','60000',str(path)],input=b''.join(rows))

def sha(x):return hashlib.sha256(x).hexdigest()

def marker(f):
    h,w=f.shape[:2];b,g,r=map(float,np.median(f[h//3:2*h//3,w//3:2*w//3],axis=(0,1)))
    label='red' if r-b>100 and r-g>100 else 'blue' if b-r>100 and b-g>100 else 'yellow' if r-b>100 and g-b>100 else 'ambiguous'
    return dict(marker=label,bgr=[round(b,1),round(g,1),round(r,1)],sha256=sha(f.tobytes()),shape=list(f.shape))

def probe(path):
    j=json.loads(command(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']
    assert j and all(s['codec_type']=='video' for s in j),j
    return [dict(index=s['index'],width=s['width'],height=s['height'],fps=s['avg_frame_rate'],time_base=s['time_base'],start_pts=s.get('start_pts'),default=s['disposition']['default'],attached=s['disposition']['attached_pic']) for s in j]

def explicit(path,i,w,h,clock=None):
    vf='' if clock is None else f'setpts=PTS-STARTPTS,fps={clock},'
    raw=command(['ffmpeg','-v','error','-nostdin','-i',str(path),'-map',f'0:{i}','-an','-sn','-dn','-vf',vf+f'scale={w}:{h}:flags=bicubic','-frames:v','1','-f','rawvideo','-pix_fmt','bgr24','-'])
    assert len(raw)==w*h*3
    return np.frombuffer(raw,np.uint8).reshape(h,w,3)

def run(e,path):
    streams=probe(path);meta=e.media_info(str(path));assert meta['has_video'] and not meta['has_audio']
    w,h=meta['w'],meta['h'];sfps=int(round(meta['fps']))
    visible=[s for s in streams if not s['attached']];expected=visible[0]['index']
    assert (w,h)==(visible[0]['width'],visible[0]['height'])
    explicit_frames={s['index']:marker(explicit(path,s['index'],w,h)) for s in streams}
    gen=e.ffmpeg_frames(str(path),w,h)
    try:normal=marker(next(gen))
    finally:gen.close()
    r=e.ShotReader(str(path),w,h,0.,.4,sfps)
    try:
        raw_reader=r.get(0.,False);reader=marker(raw_reader);sample=r.sample_time
        sample2=marker(r.get(2/sfps,False));sample2_time=r.sample_time
    finally:r.close()
    reader_expected={s['index']:marker(explicit(path,s['index'],w,h,sfps)) for s in visible}
    rows=dict(source_sha256=sha(path.read_bytes()),streams=streams,metadata=dict(w=w,h=h,native_w=meta['native_w'],native_h=meta['native_h'],fps=meta['fps'],duration=meta['duration']),metadata_expected_stream=expected,explicit_first_frames=explicit_frames,implicit_first=normal,implicit_matching_indices=[i for i,x in explicit_frames.items() if x['sha256']==normal['sha256']],reader_first=reader,reader_actual_logical_sample=sample,reader_second=sample2,reader_second_logical_sample=sample2_time,reader_explicit_expected=reader_expected,reader_matching_indices=[i for i,x in reader_expected.items() if x['sha256']==reader['sha256']])
    d={};idx=e._story_frame_index(str(path),meta['duration'],d)
    if idx is None:
        rows['story']=dict(status='abstained',reason=d.get('reason','unknown'))
    else:
        tb,ticks=idx;origin=ticks[0];tick=ticks[0];jpeg=e._story_exact_jpeg(str(path),0,tick,tb,origin,diagnostics=d)
        if jpeg is None:rows['story']=dict(status='abstained',reason=d.get('reason','unknown'))
        else:
            pic=cv2.imdecode(np.frombuffer(base64.b64decode(jpeg[0]),np.uint8),1);assert pic is not None
            target=dict(source=0,at=0.,source_frame=0,source_pts=tick,source_origin_pts=origin,source_time_base=str(tb),source_origin_us=round(tb*origin*1000000),source_time_us=0,source_clock_verified='indexed_and_relative_seek' if origin else 'zero_origin_indexed',source_sha256=rows['source_sha256'],image_sha256=jpeg[1])
            fact=e._factual_anchor_reader_pixels(str(path),target,w,h)
            rows['story']=dict(status='decoded',native_frame_count=len(ticks),first_native_pts=tick,native_time_base=str(tb),jpeg=marker(pic),jpeg_sha256=jpeg[1],factual_picture=marker(fact) if fact is not None else None,factual_reader_equal=bool(fact is not None and np.array_equal(fact,raw_reader)))
    return rows

def main():
    import editor_ai as e
    cv2.setNumThreads(1)
    with tempfile.TemporaryDirectory(prefix='v10-stream-selection-') as tmp:
        root=Path(tmp);p=root/'primary.mp4';a=root/'alternate.mp4'
        source(p,96,160,24,16,(14,37,220));source(a,320,180,30,20,(220,40,14))
        dual=root/'dual.mp4'
        command(['ffmpeg','-v','error','-nostdin','-i',str(p),'-i',str(a),'-map','0:v:0','-map','1:v:0','-c:v','copy','-disposition:v:0','0','-disposition:v:1','default','-an',str(dual)])
        art=np.full((256,256,3),(16,220,220),np.uint8);cv2.circle(art,(20,20),9,(20,20,20),-1)
        art_path=root/'cover.jpg';assert cv2.imwrite(str(art_path),art)
        cover=root/'cover.mp4'
        command(['ffmpeg','-v','error','-nostdin','-i',str(p),'-i',str(art_path),'-map','1:v:0','-map','0:v:0','-c:v','copy','-disposition:v:0','attached_pic','-disposition:v:1','default','-an',str(cover)])
        report={name:run(e,path) for name,path in [('single',p),('dual',dual),('cover',cover)]}
        single=report['single'];assert single['reader_matching_indices']==[single['metadata_expected_stream']] and single['implicit_matching_indices']==[single['metadata_expected_stream']]
        assert single['story'].get('factual_reader_equal') is True,single
        for name,value in report.items():print(name,json.dumps(value,sort_keys=True),flush=True)
        Path(sys.argv[1]).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()
