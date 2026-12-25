"""Separate exact frozen historical transfer checks for performance candidate."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from studio import sports_scene
from evaluation import frozen_original22_lexical as old22
from evaluation import sports_scene_admission_review as old68
from evaluation import sports_scene_transfer_review as transfer
from evaluation import performance_scene_review as review
from evaluation.semantic_retrieval import CALIBRATION,HELD_OUT

ROOT=Path(__file__).resolve().parents[1]


def _evaluate():
    before=old22.evaluate(policy=sports_scene);after=old22.evaluate(policy=review)
    r22={}
    for phase,queries in (('calibration',CALIBRATION),('held_out',HELD_OUT)):
        a,b=before[phase],after[phase]
        lost=[q for (q,labels),x,y in zip(queries,a['ranking'],b['ranking']) if (set(x)-set(y))&set(labels)]
        r22[phase]={'baseline':a['metrics'],'candidate':b['metrics'],'lost_relevant_queries':lost}
    seed=(ROOT/'studio'/'reference_seed.json').read_bytes()
    a=old68.evaluate(seed,predicate=sports_scene.direct_admitted);b=old68.evaluate(seed,predicate=review.direct_admitted)
    r68={}
    for phase in ('calibration','challenger'):
        x,y=a['results'][phase],b['results'][phase]
        lost=[r['id'] for r,s in zip(x['cases'],y['cases']) if (set(r['admitted'])-set(s['admitted']))&set(r['known_applicable'])]
        r68[phase]={'baseline':x['scene_gate'],'candidate':y['scene_gate'],'lost_relevant_cases':lost}
    x,y=transfer.evaluate(policy=sports_scene),transfer.evaluate(policy=review)
    return dict(original22=r22,original68=r68,original49_61={'baseline':x,'candidate':y,'identical':x==y})



def evaluate():
    # The historical harness temporarily substitutes studio.sports_scene's
    # installed predicate. Bind the candidate's existing base predicate before
    # that mock, avoiding recursion without changing any candidate behavior.
    base=SimpleNamespace(direct_admitted=sports_scene.direct_admitted,positive_request=sports_scene.positive_request)
    with mock.patch.object(review,'sports_scene',base):
        return _evaluate()


if __name__=='__main__':print(json.dumps(evaluate(),indent=2))
