"""Frozen measured-seed → style / actual prompt-data audit, no media or models.

Run once on the exact historical checkout then on the proposed runtime; the
holdout is predeclared. This compares routing, not rendered preference or model
responses. All discovery/search/vision/media calls are prohibited or mocked.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import random
import sys
import tempfile
from unittest import mock
import os

ROOT=Path(__file__).resolve().parents[1]
SEED=ROOT/'studio/reference_seed.json'
HOLDOUT=ROOT/'evaluation/reference_use_holdout.json'


def evaluate(section='all'):
    import editor_ai as editor
    from studio import references,director,competition
    raw=SEED.read_bytes();controls=json.loads(HOLDOUT.read_text())
    assert hashlib.sha256(raw).hexdigest()==controls['seed_sha256']
    rows=json.loads(raw)['records'];assert len(rows)==68
    keys={'curated:'+r['payload']['sha256']:i for i,r in enumerate(rows)}
    titles={r['payload']['title']:i for i,r in enumerate(rows)}
    tracked=[]
    original=references.Index.route_measured_scene
    def route(index,query,limit=12,**kwargs):
        direct,advisory=original(index,query,limit=limit,**kwargs)
        tracked.append(dict(query=query,scene_query=kwargs.get('scene_query'),
                            direct=[keys[r['key']] for r in direct],advisory=[keys[r['key']] for r in advisory]))
        return direct,advisory
    def no(*a,**k):raise AssertionError('external media/model/subprocess prohibited')
    stat_keys=('shot','shot_main','shot_intro','hits','bw','lum','sat','bpm','drop','on_beat','palette','format','learned')
    def brief_ids(profiles):
        return [titles[x['title']] for x in profiles if x.get('relevance')=='brief match']
    def prompt_rows(profiles):
        return [dict(index=titles[x['title']],relevance=x.get('relevance'),
                     numeric=sorted(k for k,v in (x.get('techniques') or {}).items() if type(v) in (int,float))) for x in profiles]
    def extract(prompt):return json.loads(prompt.split('Data: ',1)[1])
    def one(case,contamination,root):
        q=case['query']; extra=[case['extra']] if contamination else []
        profile=editor.find_inspiration(q+' edit',root,None,topic=q,deep=0,
                            extra_queries=extra,song=case['song'] if contamination else None)
        receipt=tracked.pop();assert not tracked
        assert profile['measured_library']==68
        ref=editor.reference_style(None,profile);rng=random.Random(741)
        style=editor.make_style('montage','auto',profile,ref,rng)
        opts={'topic':q,'pace':'auto','excluded_presets':()}
        style_name=editor.choose_edit_style(opts,profile,None,rng)
        update=editor.EDIT_STYLES.get(style_name) or {}
        nominal=update.get('shot',style['shot'])
        preset_shot=editor.learned_preset_pace(nominal,ref,profile) if 'shot' in update else nominal
        # This is the exact historical slicing or the new production prompt
        # projection. Actual downstream prompt builders and critic evidence
        # are called; fake ask output is only an abstention, never a quality vote.
        projector=getattr(references,'prompt_profiles',None)
        direct_prompt=projector(profile,limit=4) if projector else profile['reference_profiles'][:7]
        context=dict(subject=q,brief=q,reference={k:profile[k] for k in ('shot','bw','bpm','palette','format') if k in profile},
                     reference_profiles=direct_prompt)
        cards=[dict(n=i,source=i,time=.2,fits=[phase]) for i,phase in enumerate(director.STORY_PHASES,1)]
        ask=mock.Mock(return_value=None)
        director.story_treatment(cards,[],context,ask,'offline-test-card-placeholder')
        story=extract(ask.call_args.args[0])['context']['reference_profiles']
        effects=extract(director.effect_prompt([],context))['context']['reference_profiles']
        critic=competition.evidence({'timeline':[{'dur':1.}], 'pace':1.,'insp':profile}, {'watch':{'joins':[]}})['reference_techniques']
        with mock.patch.object(editor,'ai_json',return_value=None) as title_ask:
            editor.ai_texts(q,None,[],profile,None)
            title_data=extract(title_ask.call_args.args[0])
        return dict(route=receipt,watched=profile['watched'],direct_visible=brief_ids(profile['reference_profiles']),
            aggregates={k:profile[k] for k in stat_keys if k in profile},
            style={k:style[k] for k in ('shot','palette','hits')},preset=style_name,preset_shot=preset_shot,
            story=prompt_rows(story),effects=prompt_rows(effects),critic=prompt_rows(critic),
            title_reference_ids=[titles[t] for t in title_data['reference_titles'] if t in titles],
            audit_cross_style=[titles[x['title']] for x in profile['reference_profiles'] if x['relevance']=='cross-style inspiration'])
    output={}
    for subset in ('calibration','holdout'):
        if section not in ('all',subset):continue
        results=[]
        for case in controls[subset]:
            # Same fresh seed and controlled external calls. Re-querying
            # rotates only the cross-style discovery cursor, not the seed.
            with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
                root=Path(td)
                for name,val in dict(CACHE=root,DATA=root,_search=mock.Mock(return_value=[]),
                    _stream_reference_visual=no,measure_clip=no,ai_json=no,sh=no).items():
                    stack.enter_context(mock.patch.object(editor,name,val))
                stack.enter_context(mock.patch.dict(editor.AI,{'ok':False}))
                stack.enter_context(mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty')}))
                stack.enter_context(mock.patch.object(references.Index,'route_measured_scene',route))
                assert editor.bootstrap_reference_knowledge()==68
                clean=one(case,False,root);changed=one(case,True,root)
            allowed=set(case['acceptable'])
            def grade(r):
                direct=r['route']['direct']
                return dict(first=bool(direct and direct[0] in allowed),top3=bool(allowed.intersection(direct[:3])),
                            any=bool(allowed.intersection(direct)),false_admit=not allowed and bool(direct),
                            unmatched_votes=sum(i not in allowed for i in direct),
                            prompt_leak=sum(x['relevance']!='brief match' for k in ('story','effects','critic') for x in r[k]),
                            title_not_direct=sum(x not in direct for x in r['title_reference_ids']))
            equal_fields=('aggregates','style','preset','preset_shot','story','effects','critic','title_reference_ids')
            results.append(dict(id=case['id'],acceptable=case['acceptable'],clean=clean,perturbed=changed,
                clean_grade=grade(clean),perturbed_grade=grade(changed),
                same_direct=clean['route']['direct']==changed['route']['direct'],
                same={k:clean[k]==changed[k] for k in equal_fields}))
        positive=[r for r in results if r['acceptable']];absent=[r for r in results if not r['acceptable']]
        summary=dict(cases=len(results),positive=len(positive),absent=len(absent),
                     same_direct=sum(r['same_direct'] for r in results),
                     same={k:sum(r['same'][k] for r in results) for k in results[0]['same']},
                     grades={side:dict(first=sum(r[side]['first'] for r in positive),top3=sum(r[side]['top3'] for r in positive),
                        any=sum(r[side]['any'] for r in positive),false_admit=sum(r[side]['false_admit'] for r in absent),
                        prompt_leak=sum(r[side]['prompt_leak'] for r in results),title_not_direct=sum(r[side]['title_not_direct'] for r in results),
                        unmatched_votes=sum(r[side]['unmatched_votes'] for r in results)) for side in ('clean_grade','perturbed_grade')})
        output[subset]=dict(summary=summary,results=results)
    return dict(seed_sha256=controls['seed_sha256'],holdout_sha256=hashlib.sha256(HOLDOUT.read_bytes()).hexdigest(),
                model_calls=0,network_calls=0,media_reads=0,scope='actual code routes and pure prompts, no creative/perceptual verdict',**output)


def main():
    p=argparse.ArgumentParser();p.add_argument('--section',choices=['all','calibration','holdout'],default='all');p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    def deny(event,args):
        if event.startswith('socket.'):raise AssertionError('network prohibited')
    sys.addaudithook(deny)
    result=evaluate(a.section)
    a.out.write_text(json.dumps(result,ensure_ascii=True,indent=2)+'\n')
    print(json.dumps({k:v['summary'] for k,v in result.items() if isinstance(v,dict) and 'summary' in v},indent=2))

if __name__=='__main__':main()
