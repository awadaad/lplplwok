import copy
from fractions import Fraction
import unittest
from evaluation import hosted_factual_receipts as h

class FactualReceiptGate(unittest.TestCase):
    def fixture(self):
        fields=['state_'+h.digest(x.encode())[:16] for x in h.STATES]
        calls=[];reqs=[];samples=[];rows=[];anchors={};alignment=[]
        def add(kind,round_,img=None,cid=None,fields_order=None,verdicts=None,cues=None):
            d=h.digest(str((kind,round_,cid)).encode());r=dict(kind=kind,round=round_,request_sha256=d,valid=True)
            if img is not None:r.update(image_sha256=img,card_id=cid)
            reqs.append(r)
            c=dict(r)
            if kind=='brief':c['verdict']='complete'
            else:c.update(fields=fields_order,verdicts=verdicts,cue_sha256=cues)
            calls.append(dict(factual_receipt=c))
        add('brief',1);add('brief',2)
        for i,(phase,source,t) in enumerate(zip(h.PHASES,(1,2,0),(1.2,2.1,8.6))):
            cid=i+1;img=h.digest(str(cid).encode());us=round(t*1e6)
            sample=dict(card_id=cid,source_sha256=h.SOURCE_SHA[source],source_frame=round(t*30),source_time_us=us,image_sha256=img)
            samples.append(sample);verdicts={k:'visible' if k==fields[i] else 'contradicted' for k in fields}
            cues={k:h.digest((str(cid)+k).encode()) for k in fields}
            add('picture',1,img,cid,fields,verdicts,cues);add('picture',2,img,cid,list(reversed(fields)),verdicts,cues)
            rows.append(dict(card_id=cid,fields={k:(v,v) for k,v in verdicts.items()},cue_sha256={k:(v,v) for k,v in cues.items()}))
            anchors[phase]=dict(sample,source=source,at=t);alignment.append(dict(phase=phase,retained=True,rendered_evidence='source-time',source_sample_s=t))
        audit=dict(route='explicit_literal_facts',status='unique',model=h.MODEL_TAG,model_sha256=h.MODEL_PIN,
                   verification_scope='same weights',requests=reqs,verified_cards=[dict(s,fits=[1,2,3]) for s in samples],
                   selected_samples=samples,fact_receipts=rows,corroborated_facts=9)
        return dict(story=dict(factual_audit=audit,anchors=anchors),story_alignment=alignment),calls
    def test_exact_receipts_and_negative_changes(self):
        r,c=self.fixture();self.assertEqual(h.errors(r,c),[])
        for change in ('absent','bad_digest','bad_image','bad_frame','wrong_order','negative_fact','missing_picture'):
            x,y=copy.deepcopy((r,c));a=x['story']['factual_audit']
            if change=='absent':a['status']='abstain'
            elif change=='bad_digest':y[3]['factual_receipt']['request_sha256']='a'*64
            elif change=='bad_image':y[3]['factual_receipt']['image_sha256']='f'*64
            elif change=='bad_frame':x['story']['anchors']['payoff']['source_frame']+=1
            elif change=='wrong_order':y[3]['factual_receipt']['fields']=y[2]['factual_receipt']['fields']
            elif change=='negative_fact':
                k=next(k for k,v in a['fact_receipts'][0]['fields'].items() if v[0]=='contradicted')
                y[3]['factual_receipt']['verdicts'][k]='uncertain'
            else:y=y[:2]+y[4:]
            self.assertTrue(h.errors(x,y),change)
    def test_independent_source_epoch_receipt_and_tamper(self):
        r,_=self.fixture();story=r['story'];a=story['factual_audit'];metadata={}
        clocks=[]
        for p,sample in zip(h.PHASES,a['selected_samples']):
            sha=sample['source_sha256'];origin=1 if sha==h.SOURCE_SHA[0] else 0;tb=Fraction(1,30)
            ticks=[origin+i for i in range(400)];metadata[sha]=dict(time_base=str(tb),ticks=ticks,origin=origin)
            c=dict(n=sample['card_id'],source_sha256=sha,source_frame=sample['source_frame'],
                   source_pts=ticks[sample['source_frame']],source_origin_pts=origin,source_time_base=str(tb),
                   source_origin_us=round(tb*origin*1000000),source_time_us=sample['source_time_us'],image_sha256=sample['image_sha256'],
                   source_clock_verified='indexed_and_relative_seek' if origin else 'zero_origin_indexed')
            clocks.append(c);story['anchors'][p].update(c)
        a['source_clocks']=clocks
        self.assertEqual(h.expected_clock_errors(story,metadata),[])
        for field in ('source_pts','source_origin_pts','source_frame','source_time_us','source_origin_us'):
            broken=copy.deepcopy(story);broken['factual_audit']['source_clocks'][-1][field]+=1
            self.assertTrue(h.expected_clock_errors(broken,metadata),field)
        broken=copy.deepcopy(story);broken['anchors']['resolution']['source_clock_verified']='zero_origin_indexed'
        self.assertTrue(h.expected_clock_errors(broken,metadata))
        broken=copy.deepcopy(story);broken['factual_audit']['source_clocks']=[]
        self.assertTrue(h.expected_clock_errors(broken,metadata))

    def test_receipt_requires_actual_digest_and_optional_request(self):
        p=h.PREFIXES[0][0];r={'verdict':'complete'}
        self.assertFalse(h.receipt(p,r,{})['valid'])
        self.assertFalse(h.receipt(p,r,{'_request_evidence':{'accepted_request':'a'*64}})['valid'])
        self.assertTrue(h.receipt(p,r,{'optional':True,'_request_evidence':{'accepted_request':'a'*64}})['valid'])
        self.assertIsNone(h.receipt('unrelated creative request',r,{}))
