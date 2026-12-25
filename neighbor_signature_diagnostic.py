"""Read-only-instrumented exact original neighbour regression.

A diagnostic is not a pass of a failed legacy assertion. Do not modify the
renderer, frames, source fixture or original .90/.10 test. Observe real
reader input native pictures, interpolation output, camera transform,
pre-encoder picture and final master frame; independently full-decode the
source at actual decoder geometry and test unique native picture identity.
"""
from contextlib import ExitStack
from pathlib import Path
import hashlib
import json
import os
import socket
import sys
from unittest import mock

import cv2
import numpy as np
import editor_ai as e
sys.path.insert(0,"tests")
from test_grounded_anchor_repair import GroundedNeighborMerge


def digest(image):
    return hashlib.sha256(np.ascontiguousarray(image).tobytes()).hexdigest()


def main():
    blocked=[];oc=socket.socket.connect;oce=socket.socket.connect_ex
    def no_network(self,*args,**kwargs):
        if self.family in (socket.AF_INET,socket.AF_INET6):
            blocked.append('network');raise AssertionError('Network prohibited')
        return oc(self,*args,**kwargs)
    def no_network_ex(self,*args,**kwargs):
        if self.family in (socket.AF_INET,socket.AF_INET6):
            blocked.append('network');raise AssertionError('Network prohibited')
        return oce(self,*args,**kwargs)
    socket.socket.connect=no_network;socket.socket.connect_ex=no_network_ex
    T=GroundedNeighborMerge;T.setUpClass();obj=T('test_actual_safe_merge_preserves_grounded_neighbor')
    orig_render=T.render;orig_init=e.ShotReader.__init__;orig_get=e.ShotReader.get
    orig_flow=e.flow_interp2;orig_xform=e.camera_transform;orig_look=e.apply_look;orig_luts=e.shot_color_luts
    orig_popen=e.subprocess.Popen
    state=dict(render=None,current=None,instances={},events=[],rendered={},luts=None)
    def monitor_render(self,name,plan,story,paths,infos):
        state['render']=name;state['current']=None
        try:
            pics,evidence=orig_render(self,name,plan,story,paths,infos)
            state['rendered'][name]=dict(plan=plan,story=story,paths=paths,infos=infos,pictures=pics,evidence=evidence)
            return pics,evidence
        finally:
            state['render']=None;state['current']=None
    def monitor_init(self,path,dw,dh,start,span,fps):
        orig_init(self,path,dw,dh,start,span,fps)
        state['instances'][id(self)]=dict(path=str(path),dw=dw,dh=dh,start=float(start),fps=fps,local=0)
    def monitor_get(self,tau,smooth,blur=0.0):
        meta=state['instances'][id(self)];i=meta['local'];meta['local']+=1
        rec=None
        # First selected red shot only, a fixed predeclared neighbourhood
        # around anchor .625s. No monitoring of arbitrary private sources.
        if state['render']=='grounded-merge' and meta['path']==str(T.paths[0]) and abs(meta['start']+tau-.625)<.09:
            rec=dict(meta,local=i,tau=float(tau),smooth=bool(smooth),blur=float(blur),hq=bool(self.hq),matrices=[],flow=[])
            state['events'].append(rec)
        state['current']=rec
        img=orig_get(self,tau,smooth,blur)
        if rec is not None:
            rec.update(sample_time=self.sample_time,last_frame_index=self.last_frame_index,raw=img.copy(),
                       reader_buf={int(k):v.copy() for k,v in self.buf.items() if abs(k-tau*self.fps)<=2.1})
        return img
    def monitor_flow(f0,f1,a,hold):
        img=orig_flow(f0,f1,a,hold)
        rec=state['current']
        if rec is not None:
            rec['flow'].append(dict(f0=f0.copy(),f1=f1.copy(),weight=float(a),actual=img.copy()))
        return img
    def monitor_transform(*args,**kwargs):
        matrix=orig_xform(*args,**kwargs)
        rec=state['current']
        if rec is not None:rec['matrices'].append((args[0],matrix.copy()))
        return matrix
    def monitor_look(img,look):
        output=orig_look(img,look);rec=state['current']
        if rec is not None:
            rec.update(look=look,prelook=img.copy(),postlook=output.copy())
        return output
    def monitor_luts(*args,**kwargs):
        luts=orig_luts(*args,**kwargs)
        if state['render']=='grounded-merge':state['luts']=luts
        return luts
    class ObserveStdin:
        def __init__(self,stream):self.stream=stream;self.index=0
        def write(self,data):
            rec=state['current']
            if rec is not None:
                rec.update(writer_index=self.index,preencode=np.frombuffer(data,np.uint8).reshape(180,320,3).copy())
            self.index+=1
            return self.stream.write(data)
        def __getattr__(self,k):return getattr(self.stream,k)
    def monitor_popen(cmd,*args,**kwargs):
        p=orig_popen(cmd,*args,**kwargs)
        if (state['render']=='grounded-merge' and isinstance(cmd,(list,tuple)) and cmd
                and str(cmd[-1]).endswith('/grounded-merge.mp4') and '-pix_fmt' in cmd
                and 'bgr24' in cmd and p.stdin is not None):
            p.stdin=ObserveStdin(p.stdin)
        return p
    try:
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(T,'render',monitor_render))
            stack.enter_context(mock.patch.object(e.ShotReader,'__init__',monitor_init))
            stack.enter_context(mock.patch.object(e.ShotReader,'get',monitor_get))
            stack.enter_context(mock.patch.object(e,'flow_interp2',monitor_flow))
            stack.enter_context(mock.patch.object(e,'camera_transform',monitor_transform))
            stack.enter_context(mock.patch.object(e,'apply_look',monitor_look))
            stack.enter_context(mock.patch.object(e,'shot_color_luts',monitor_luts))
            stack.enter_context(mock.patch.object(e.subprocess,'Popen',monitor_popen))
            stack.enter_context(mock.patch.dict(os.environ,EDITOR_RIFE='off'))
            legacy='pass'
            try:
                obj.test_actual_safe_merge_preserves_grounded_neighbor()
            except AssertionError as exc:
                legacy='fail: '+str(exc)
                print('UNCHANGED LEGACY ASSERTION',legacy,flush=True)
        old=state['rendered']['generic-merge'];new=state['rendered']['grounded-merge']
        event=new['evidence'][0];k=event['output_frame'];source=Path(T.paths[0]);actual=new['pictures'][k]
        rec=next(x for x in state['events'] if x.get('writer_index')==k)
        print('ACTUAL READER',dict({x:rec[x] for x in ('dw','dh','start','fps','local','tau','sample_time','smooth','blur','hq','writer_index','look')},
                                  event=event,matrices=[(motion,m.tolist()) for motion,m in rec['matrices']],
                                  buffer_indices=sorted(rec['reader_buf']),flow_weights=[x['weight'] for x in rec['flow']]),flush=True)
        assert len(new['pictures'])==len(old['pictures'])==75
        assert sum(r['retained'] for r in old['evidence'])==2 and all(r['retained'] for r in new['evidence'])
        assert all((r['output_frame'],r['source_sample_s'])==(s['output_frame'],s['source_sample_s']) for r,s in zip(old['evidence'][1:],new['evidence'][1:]))
        assert rec['writer_index']==k and abs(rec['start']+rec['sample_time']-event['source_sample_s'])<2e-6
        # Independently full-decode native pictures at the actual decoder
        # geometry, BEFORE any reader seek. Hash unique full raster bytes.
        native=list(e.ffmpeg_frames(str(source),rec['dw'],rec['dh'],fps=rec['fps']))
        hashes=[digest(f) for f in native]
        def exact_indices(img):
            h=digest(img);return [i for i,v in enumerate(hashes) if h==v]
        target=event['source_sample_s'];expected=(int(np.floor(.625*30)),int(np.ceil(.625*30)))
        native_brackets={i:exact_indices(f) for i,f in rec['reader_buf'].items()}
        print('FULL NATIVE exact input hashes to ordinals',native_brackets,'expected anchor bracket',expected,flush=True)
        inputs_ok=False;input_native=[]
        if rec['flow']:
            assert len(rec['flow'])==1
            flow=rec['flow'][0];pair=[exact_indices(flow['f0']),exact_indices(flow['f1'])]
            inputs_ok=all(len(x)==1 for x in pair) and tuple(x[0] for x in pair)==expected
            input_native=[x[0] for x in pair if len(x)==1]
            assert digest(flow['actual'])==digest(rec['raw'])
            print('Actual interpolation input native matches',pair,'input_sha256',[digest(flow['f0']),digest(flow['f1'])],
                  'independent_native_sha256',[hashes[x] for x in input_native],
                  'weight',flow['weight'],'returned raw sha256',digest(rec['raw']),flush=True)
        else:
            pair=exact_indices(rec['raw']);inputs_ok=len(pair)==1 and pair[0] in expected;input_native=pair
            print('Actual direct reader native matches',pair,flush=True)
        # Observe exact neutral camera transform and actual pre-encoding
        # chain. No reconstructed source selection is used as evidence.
        assert len(rec['matrices'])==1
        motion,M=rec['matrices'][0];border=cv2.BORDER_REFLECT if (motion[3] or abs(motion[1])>.05) else cv2.BORDER_REPLICATE
        assert tuple(new['infos'][0].get('box',(0.,0.,1.,1.)))==(0.,0.,1.,1.)
        lut=state['luts'][0] if state['luts'] is not None else None
        def output_ref(frame):
            f=cv2.LUT(frame,lut) if lut is not None else frame
            w=cv2.warpAffine(f,M,(320,180),flags=cv2.INTER_LINEAR,borderMode=border)
            return orig_look(w,rec['look']) if rec.get('look') else w
        raw=rec['raw'];independent_ref=output_ref(raw)
        reconstructed_prelook=cv2.warpAffine(cv2.LUT(raw,lut) if lut is not None else raw,M,(320,180),flags=cv2.INTER_LINEAR,borderMode=border)
        print('Actual camera/grade equality',dict(prelook=np.array_equal(reconstructed_prelook,rec['prelook']),
                  postlook=np.array_equal(independent_ref,rec['postlook']),preencode=np.array_equal(rec['postlook'],rec['preencode']),
                  lut=lut is not None),flush=True)
        assert np.array_equal(reconstructed_prelook,rec['prelook']) and np.array_equal(independent_ref,rec['postlook'])
        assert np.array_equal(rec['postlook'],rec['preencode'])
        sig=obj.signature(actual)
        encoder_score=float(obj.signature(rec['preencode'])@sig)
        direct=list(e.ffmpeg_frames(str(source),320,180,fps=30))
        legacy_scores=[float(obj.signature(f)@sig) for f in direct]
        geometric_scores=[float(obj.signature(output_ref(f))@sig) for f in native]
        rawsig=obj.signature(raw)
        raw_scores=[float(obj.signature(f)@rawsig) for f in native]
        def top(scores):return [(int(i),float(scores[i])) for i in np.argsort(scores)[-5:][::-1]]
        print('INDEPENDENT SCORES',dict(legacy=top(legacy_scores),geometry_native=top(geometric_scores),raw_native=top(raw_scores),
              encoder_score=encoder_score,preencoder_sha256=digest(rec['preencode']),
              final_decoded_sha256=digest(actual),legacy_result=legacy,
              legacy_margin=sorted(legacy_scores,reverse=True)[0]-sorted(legacy_scores,reverse=True)[1]),flush=True)
        if rec['flow'] and inputs_ok:
            alpha=rec['flow'][0]['weight'];linear=cv2.addWeighted(native[input_native[0]],1-alpha,native[input_native[1]],alpha,0)
            print('INDEPENDENT LINEAR bracket diagnostic',float(obj.signature(linear)@rawsig),float(obj.signature(output_ref(linear))@sig),flush=True)
        print('Marker target actual vs wrong-scene old',obj.marker(actual),obj.marker(old['pictures'][k]),'network attempts',len(blocked),flush=True)
        assert inputs_ok and encoder_score>.90 and not blocked
        assert obj.marker(actual)[0]>.05 and obj.marker(actual)[3]<.001 and obj.marker(old['pictures'][k])[3]>.05
        print('DIAGNOSTIC native bracket + actual transformed/decoded rendered chain VERIFIED. Legacy outcome explicitly:',legacy,flush=True)
    finally:T.tearDownClass()

if __name__=='__main__':main()
