"""Actual locally authored silent PTS/object controls, no semantic model run."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import sys
import os
import math
import copy
from unittest import mock

import cv2
import numpy as np
from evaluation import semantic_packet_review as review

ROOT=Path(__file__).resolve().parents[1]
LABELS=Path(__file__).with_name('semantic_pts_holdout.json')
LABELS_SHA='6cd77df8d36bc27ac7c81b600131d8e5e33f4fa49186406ad66ea6d286eadb25'  # pragma: allowlist secret


def load_labels():
    raw=LABELS.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=LABELS_SHA:raise ValueError('Preregistered semantic PTS controls changed')
    return json.loads(raw)


def generate_cfr(path,declared):
    w,h=640,480
    out=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),declared['fps'],(w,h))
    if not out.isOpened():raise RuntimeError('Silent visual writer unavailable')
    rng=np.random.default_rng(9521)
    gray=rng.integers(30,145,(h,w),dtype=np.uint8)
    tex=cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
    try:
        for i in range(declared['frames']):
            t=i/declared['fps'];im=np.roll(tex,i*3,axis=1).copy()
            visible=any(a<=t<b for a,b in declared['authored_visible_ranges'])
            if visible:
                # Abstract red target marker with tiny dark wheels, not a
                # car/model or actual action classifier.
                x=50+(i*9%430) if t<2.5 else 245
                cv2.rectangle(im,(x,140),(x+135,280),(20,20,225),-1)
                cv2.circle(im,(x+25,280),15,(12,12,12),-1)
                cv2.circle(im,(x+110,280),15,(12,12,12),-1)
            elif 2.5<=t<3.:
                cv2.rectangle(im,(200,140),(335,280),(225,20,20),-1)
            # Other intervals intentionally lack the red marker.
            out.write(im)
    finally:out.release()


def generate_vfr(root,declared):
    manifest=root/'local-frames.txt'
    lines=[]
    for i,(gray,dur) in enumerate(zip(declared['marker_gray_levels'],declared['authored_concat_durations'])):
        path=root/f'frame-{i}.png'
        im=np.full((240,320,3),gray,np.uint8)
        cv2.rectangle(im,(100,60),(220,190),(255-gray,100,150),-1)
        cv2.putText(im,f'FRAME {i}',(85,225),cv2.FONT_HERSHEY_SIMPLEX,1.,(0,0,0),2)
        assert cv2.imwrite(str(path),im)
        lines+=["file '"+str(path)+"'","duration "+str(dur)]
    lines+=["file '"+str(root/f'frame-{len(declared["marker_gray_levels"])-1}.png')+"'"]
    manifest.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    path=root/'local-vfr.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-protocol_whitelist','file,pipe',
                    '-i',str(manifest),'-fps_mode','vfr','-an','-c:v','libx264','-pix_fmt','yuv420p',str(path)],
                   check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=30)
    return path


def marker(frame,levels):
    # Independent authored visible corner marker, not a model response.
    mean=float(np.mean(frame[:20,:20]))
    return min(range(len(levels)),key=lambda i:abs(mean-levels[i]))


def actual_static_presence(frame):
    # Actual decoded red pixels on this deliberately authored gray/blue/red
    # fixture. Not a general object/vehicle classifier.
    b,g,r=[frame[:,:,k].astype(np.int16) for k in range(3)]
    yes=float(((r-g>70)&(r-b>70)).mean())>.02
    return 'yes' if yes else 'no'


def annotations(packet,statuses):
    return {'packet_id':packet['packet_id'],'observations':[dict(frame_id=f['frame_id'],present=state,
            literal_visible_evidence='red target pixels measured in authored marker region' if state=='yes' else 'red target absent from decoded fixture')
            for f,state in zip(packet['frames'],statuses)]}


def run(root,editor=None):
    labels=load_labels()
    c=root/'cfr.mp4';generate_cfr(c,labels['cfr'])
    digest=hashlib.sha256(c.read_bytes()).hexdigest()
    packet,frames,encoded=review.decode_packet(c,labels['cfr']['requested_local_seconds'],digest,labels['cfr']['target'],'static-visible')
    assert review.validate_packet(packet,encoded,c)
    states=[actual_static_presence(f) for f in frames]
    assert states==labels['cfr']['expected_static_presence'],states
    response=annotations(packet,states)
    static=review.candidate_intervals(packet,response,labels['cfr']['known_scene_cuts'])
    assert static['intervals'] and all(w['verified'] is False for w in static['intervals'])
    assert len(static['intervals'])==3,static
    # Deliberately use the same visible marker evidence for an action query;
    # seeing a red object does not establish movement direction or technique.
    action_packet,action_frames,action_images=review.decode_packet(c,labels['cfr']['requested_local_seconds'],digest,
                                                                   'red target moving right continuously','temporal-action')
    action=review.candidate_intervals(action_packet,annotations(action_packet,states),labels['cfr']['known_scene_cuts'])
    assert action['intervals']==[],action
    unknown=copy.deepcopy(response);unknown['observations'][1]['present']='unclear'
    unknown_result=review.candidate_intervals(packet,unknown,labels['cfr']['known_scene_cuts'])
    assert len(unknown_result['intervals'])==2,unknown_result
    crossing=review.candidate_intervals(packet,response,[.5,2.5,3.])
    assert len(crossing['intervals'])==2,crossing
    # Actual eligible positive fixture evidence may reach the same receipt
    # contract only when independently annotated. Review candidate stays false.
    receipt_result=None;model_status='not initialized'
    if editor is not None:
        info=editor.media_info(str(c));assert not info['has_audio']
        with mock.patch.object(editor,'face_detector',return_value=None),mock.patch.object(editor,'person_segmenter',return_value=None), \
             mock.patch.object(editor.cv2,'HOGDescriptor',side_effect=RuntimeError()),mock.patch.object(editor,'scene_cuts',return_value=[]):
            an=editor.analyze(str(c),info,lambda *a,**k:None)
        an['acquisition_relevance_windows']=static['intervals']
        no=editor.acquisition_receipt(an,info,dict(vid='authored-static-marker',sha256=digest))
        assert not no['windows']
        # Controlled actual fixture marker annotation, never automatically
        # treating a structured model response as independently verified.
        an['acquisition_relevance_windows']=[dict(w,verified=True) for w in static['intervals']]
        yes=editor.acquisition_receipt(an,info,dict(vid='authored-static-marker',sha256=digest))
        receipt_result={'advisory_input':no,'independent_fixture_annotation':yes,
                        'scope':'Actual decoded local fixture plus independent authored marker annotation only; not current model validation.'}
        model=review.review_existing_local_model(editor,c,packet,encoded,labels['cfr']['known_scene_cuts'])
        model_status=model['status']
        assert not model['intervals']
    # Native PTS vs actual legacy resample marker audit.
    v=generate_vfr(root,labels['vfr']);vdigest=hashlib.sha256(v.read_bytes()).hexdigest()
    vp,_,vi=review.decode_packet(v,labels['vfr']['requested_local_seconds'],vdigest,'ordered abstract marker frames','static-visible')
    assert review.validate_packet(vp,vi,v)
    native=review._probe(v,'ffprobe')
    local=[float(p-native['pts'][0]) for p in native['pts']]
    full,all_frames,all_images=review.decode_packet(v,local,vdigest,'ordered abstract marker frames','static-visible')
    levels=labels['vfr']['marker_gray_levels']
    native_markers=[marker(f,levels) for f in all_frames]
    w,h=native['width'],native['height']
    step=labels['vfr']['nominal_legacy_grid_step']
    cmd=['ffmpeg','-v','error','-nostdin','-protocol_whitelist','file,pipe','-i',str(v),'-an','-sn','-dn',
         '-vf',f'fps=1/{step:.3f},scale={w}:{h}:flags=bicubic','-f','rawvideo','-pix_fmt','bgr24','-']
    raw=subprocess.run(cmd,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30).stdout
    assert len(raw)%(w*h*3)==0
    decoded=np.frombuffer(raw,np.uint8).reshape(-1,h,w,3)
    audit=[]
    for i,fr in enumerate(decoded):
        selected=marker(fr,levels);nominal=i*step+step/2
        matching=[t for t,k in zip(local,native_markers) if k==selected]
        visible_at_nominal=native_markers[max(j for j,t in enumerate(local) if t<=nominal)] if nominal>=local[0] else None
        audit.append(dict(output_index=i,nominal_label_seconds=nominal,decoded_marker=selected,
                          matching_native_local_pts=matching,native_marker_visible_at_nominal=visible_at_nominal,
                          material_timing_difference=bool(matching) and min(abs(t-nominal) for t in matching)>.1,
                          marker_mismatch=visible_at_nominal!=selected))
    return dict(labels_sha256=LABELS_SHA,cfr_packet=packet,actual_static_marker_statuses=states,
                static_advisory=static,unknown_advisory=unknown_result,cross_cut_advisory=crossing,
                temporal_action=action,actual_fixture_receipt=receipt_result,
                existing_model_status=model_status,vfr_packet=vp,vfr_native_packet=full,
                native_marker_order=native_markers,legacy_grid_audit=audit,
                scope='Actual silent native decoded PTS/pixel/image/file bindings; controlled abstract marker truth only, no real-world semantic model accuracy or production admission.')


def main():
    def offline(event,args):
        if event.startswith('socket.'):raise RuntimeError('No network during silent PTS control')
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix='semantic-pts-probe-') as td:
        root=Path(td);os.environ['EDITOR_DATA']=str(root/'editor-data');os.environ['EDITOR_OFFLINE']='1'
        import editor_ai as editor
        # This probe never starts the service or provisions a model. An
        # unavailable installed/verified local model remains unavailable.
        editor.AI['ok']=False
        r=run(root,editor=editor)
        print(json.dumps(r,indent=2,ensure_ascii=False))


if __name__=='__main__':main()
