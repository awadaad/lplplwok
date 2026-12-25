"""Read-only actual color-shot fixture diagnostic, not a gate workaround.
Invoke against exact checkout. Only original authored color pair (silent AAC).
"""
import argparse,hashlib,json,sys,tempfile,subprocess
from pathlib import Path
from unittest import mock
import cv2,numpy as np
import PIL
from PIL import Image

def digest(x):return hashlib.sha256(x).hexdigest()

def diff(a,b):
    a=np.asarray(a);b=np.asarray(b)
    if a.shape!=b.shape:return dict(shape_a=list(a.shape),shape_b=list(b.shape),same=False)
    d=(b.astype(np.int16)-a.astype(np.int16));n=np.count_nonzero(d)
    ix=np.flatnonzero(np.any(d.reshape(len(d),-1)!=0,axis=1))
    nonzero=d[d!=0]
    result=dict(shape=list(a.shape),same=not bool(n),changed=int(n),frames=ix.tolist(),max_abs=int(np.abs(d).max()),values={str(k):int(v) for k,v in zip(*np.unique(nonzero,return_counts=True))},sha_a=digest(a.tobytes()),sha_b=digest(b.tobytes()))
    if n:result['first_diff_coordinate']=list(map(int,np.argwhere(d!=0)[0]))
    return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--checkout',required=True);parser.add_argument('--receipt',required=True);args=parser.parse_args()
    root=Path(args.checkout).resolve();sys.path.insert(0,str(root));sys.path.insert(0,str(root/'tests'))
    import editor_ai as e
    from studio import competition,critic
    from test_critic_color_shots import ActualShortColorShotTests as T,red_mask
    cv2.setNumThreads(1)
    w,h,n=T.w,T.h,sum(T.counts)
    def raw(path,filter=None,pixfmt='gray'):
        cmd=[e.FFMPEG,'-nostdin','-v','error','-xerror','-i',str(path),'-map','0:v:0','-an','-sn','-dn','-fps_mode','passthrough']
        if filter:cmd+=['-vf',filter]
        cmd+=['-pix_fmt',pixfmt,'-f','rawvideo','-']
        p=subprocess.run(cmd,capture_output=True,timeout=60,check=True)
        return p.stdout
    def metadata(path):
        p=subprocess.check_output([e.FFPROBE,'-v','error','-select_streams','v:0','-show_entries','stream=codec_name,profile,pix_fmt,width,height,color_range,color_space,color_transfer,color_primaries,sample_aspect_ratio,avg_frame_rate,nb_frames', '-of','json',str(path)],timeout=30)
        return json.loads(p)['streams'][0]
    def gray(path,filter):
        x=raw(path,filter)
        assert len(x)==n*96*54,(len(x),n*96*54,filter)
        return np.frombuffer(x,np.uint8).reshape(n,54,96)
    def pbytes(path):return Path(path).read_bytes()
    def mat_summary(x):
        if x is None:return None
        return dict(color_sha=digest(x[0]),gray_sha=digest(x[1]),context_sha=digest(json.dumps(x[2],sort_keys=True,separators=(',',':')).encode()),full_sha=T.material_hash(x),context=x[2])
    report=dict(ffmpeg=subprocess.check_output([e.FFMPEG,'-version'],timeout=20).decode(errors='replace').splitlines()[0],cv2=cv2.__version__,numpy=np.__version__,pillow=PIL.__version__,exact_test_sha=digest((root/'tests/test_critic_color_shots.py').read_bytes()))
    with tempfile.TemporaryDirectory(prefix='actual-color-shot-diagnostic-') as tmp,mock.patch.multiple(e,W=w,H=h,FPS=T.fps):
        work=Path(tmp);paths=[];results=[];metrics=[];legacy=[];red=[]
        for with_color,name in ((False,'neutral-tag'),(True,'color-tag')):
            path=work/(name+'.mp4');T.authored_master(e,path,with_color);paths.append(path)
            r=T.candidate(e,path);results.append(r);m=competition.inspect_render(r);metrics.append(m)
            seq=r['_sequence_review'];old=critic.color_sample_plan(seq['sample_frames'])
            rgb=competition.decode_review_colors(path,old,seq['display_aspect'])
            with mock.patch.object(critic,'color_review_sample_plan',return_value=old):
                oldpath,oldrecord=critic.compact_color_review(rgb,seq,work/(name+'-old.jpg'))
            oldrecord['master_sha256']=seq['master_sha256'];legacy.append(dict(r,_color_review_sheet=oldpath,_color_review=oldrecord))
            red.append(int(red_mask(competition.decode_review_colors(path,[42],seq['display_aspect'])[0]).sum()))
        report['source_metadata']=[metadata(path) for path in paths];report['source_file_hashes']=[digest(p.read_bytes()) for p in paths]
        a,b=[np.frombuffer(raw(p,pixfmt='yuv420p'),np.uint8).reshape(n,h*w*3//2) for p in paths]
        report['native_y']=diff(a[:,:h*w],b[:,:h*w]);report['native_u']=diff(a[:,h*w:h*w*5//4],b[:,h*w:h*w*5//4]);report['native_v']=diff(a[:,h*w*5//4:],b[:,h*w*5//4:]);del a,b
        pgray=[np.frombuffer(competition.decode_video(str(p)),np.uint8).reshape(n,54,96) for p in paths]
        report['production_gray']=diff(*pgray)
        report['maximum_frame_gray_diff']={str(k):int(np.count_nonzero(pgray[0][k]!=pgray[1][k])) for k in report['production_gray']['frames']}
        # Diagnostic-only alternative decode paths to identify rematrixing or range behavior.
        for name,f in (('native_y_scaled','extractplanes=y,scale=96:54,format=gray'),
                       ('explicit_709_range','scale=96:54:in_color_matrix=bt709:out_color_matrix=bt709:in_range=tv:out_range=pc,format=gray'),
                       ('native_y_range_scaled','extractplanes=y,scale=96:54:in_range=tv:out_range=pc,format=gray')):
            try:
                x,y=[gray(p,f) for p in paths]
                report[name]=dict(pair=diff(x,y),baseline_vs_production=diff(x,pgray[0]),color_vs_production=diff(y,pgray[1]))
            except (subprocess.SubprocessError,ValueError,AssertionError) as err:report[name]=dict(unsupported=type(err).__name__)
        report['rank']=[competition.rank(m) for m in metrics];report['watch_mean_cost']=[m['watch']['mean_cost'] for m in metrics];report['audio_hash']=[m['audio_hash'] for m in metrics];report['frame_counts']=[m['frames'] for m in metrics];report['faults_s']=[m['faults_s'] for m in metrics];report['silent']=[m['silent'] for m in metrics];report['actual_red_pixels_frame42']=red
        report['old_color_sha']=[digest(pbytes(r['_color_review_sheet'])) for r in legacy]
        report['gray_jpeg_sha']=[digest(pbytes(r['_sequence_sheet'])) for r in results]
        report['new_color_sha']=[digest(pbytes(r['_color_review_sheet'])) for r in results]
        with mock.patch.object(critic,'color_review_sample_plan',return_value=old):
            report['legacy_material']=[mat_summary(competition.comparison_material(r)) for r in legacy]
        report['new_material']=[mat_summary(competition.comparison_material(r)) for r in results]
        report['old_plan']=old;report['new_plans']=[r['_color_review']['sample_frames'] for r in results]
        report['old_color_equal']=report['old_color_sha'][0]==report['old_color_sha'][1]
        report['gray_jpeg_equal']=report['gray_jpeg_sha'][0]==report['gray_jpeg_sha'][1]
        report['legacy_actual_material_equal']=bool(report['legacy_material'][0]==report['legacy_material'][1])
        # Independent actual encoded tile checks beyond the original Win line95
        # stopping point. Keep exact sample/hash and original marker criteria.
        observed=[]
        for r in results:
            record=r['_color_review'];frames=record['sample_frames']
            raw=competition.decode_review_colors(r['path'],frames,record['display_aspect'])
            oldraw=competition.decode_review_colors(r['path'],old,record['display_aspect'])
            i=frames.index(42);width,height=record['tile_size'];cols=critic.compact_color_columns(len(frames));row,col=divmod(i,cols)
            with Image.open(r['_color_review_sheet']) as image:pic=np.asarray(image.convert('RGB'))
            top=5+row*(height+22)+17;left=5+col*(max(width,96)+5)+(max(width,96)-width)//2
            original=red_mask(raw[i]);seen=red_mask(pic[top:top+height,left:left+width])
            centroid_delta=float(np.max(np.abs(np.argwhere(original).mean(0)-np.argwhere(seen).mean(0)))) if original.any() and seen.any() else None
            observed.append(dict(sample_frames=frames,actual_hash_matches=bool(digest(raw.tobytes())==record['sample_decode_sha256']),baseline_views_unchanged=bool(np.array_equal(raw[[frames.index(k) for k in old]],oldraw)),raw_red_pixels=int(original.sum()),jpeg_red_pixels=int(seen.sum()),centroid_delta_px=centroid_delta,covered_shots=sorted(set(record['sample_shots'])),grid_columns=cols))
        report['actual_added_tile_checks']=observed
    # Structured full evidence is local and bounded, emit concise result.
    Path(args.receipt).write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    brief={k:v for k,v in report.items() if k not in ('legacy_material','new_material','maximum_frame_gray_diff')}
    for key in ('legacy_material','new_material'):
        brief[key]=[None if x is None else {k:v for k,v in x.items() if k!='context'} for x in report[key]]
    # Keep diagnostic evidence available in targeted CI even when a log tool
    # truncates a huge nested response; full exact JSON receipt is preserved.
    def small_delta(row):
        if 'frames' not in row:return row
        f=row['frames'];return {**row,'frames':f if len(f)<=20 else f[:10]+f[-10:],'changed_frame_count':len(f)}
    print('COLOR_DIAG_METADATA',json.dumps({k:report[k] for k in ('ffmpeg','cv2','numpy','pillow','exact_test_sha','source_metadata','source_file_hashes')},sort_keys=True),flush=True)
    print('COLOR_DIAG_NATIVE',json.dumps({k:small_delta(report[k]) for k in ('native_y','native_u','native_v')},sort_keys=True),flush=True)
    print('COLOR_DIAG_PRODUCTION_GRAY',json.dumps(small_delta(report['production_gray']),sort_keys=True),flush=True)
    print('COLOR_DIAG_CHANGED_PIXELS_PER_FRAME',json.dumps(report['maximum_frame_gray_diff'],sort_keys=True),flush=True)
    for key in ('native_y_scaled','explicit_709_range','native_y_range_scaled'):
        print('COLOR_DIAG_TRANSFORM_'+key,json.dumps({k:small_delta(v) if isinstance(v,dict) else v for k,v in report[key].items()},sort_keys=True),flush=True)
    print('COLOR_DIAG_JPEG_AND_MATERIAL',json.dumps({k:brief[k] for k in ('rank','watch_mean_cost','audio_hash','frame_counts','faults_s','silent','actual_red_pixels_frame42','old_color_equal','gray_jpeg_equal','legacy_actual_material_equal','legacy_material','new_material','old_plan','new_plans','actual_added_tile_checks')},sort_keys=True),flush=True)
if __name__=='__main__':main()
