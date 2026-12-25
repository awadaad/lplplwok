"""Synthetic source eligibility safety controls, not actual rap-positive data.

Written after measuring the frozen current-68 retrieval cases, but before
running these synthetic contracts. Do not tune the original heldout claims.
These deliberately include source-label negation, soundtrack-only context,
creator tag ambiguity and visual negation; current source_eligible is a
candidate under test, not an accepted production requirement.
"""
from evaluation import performance_scene_review as review


def row(title,content=None,*,mode='curated-visual-only',tags=None,times=(.5,1.,1.5),aliases=None):
    value={'mode':mode,'title':title,'tags':tags or [],'profile':{'dur':12.,'shot':1.}}
    if content is not None:value['profile']['ai']={'content':content,'sample_times':list(times)}
    if aliases is not None:value['aliases']=aliases
    return value


# Positive records below are deliberately constructed source metadata with
# explicit owner/creator assertion and visible-context description, not media.
CASES=[
    ('source_asserted_rap_concert',row('Independent rap concert - picture edition','Performer holding a microphone on stage'),True),
    ('licensed_source_explicit_vocal',row('Rap artist performance','A person on stage holding a mic',mode='licensed-visual-only'),True),
    ('owner_explicit_label',row('clip-001',mode='local-authorized',aliases=['rapper performing on stage']),True),
    ('dance_is_not_vocal',row('Hip-hop dance choreography','Performers dancing on stage'),False),
    ('soundtrack_only',row('Fashion montage with rap soundtrack','Model posing on a runway'),False),
    ('metadata_only',row('Rap concert'),False),
    ('mic_without_genre',row('Artist stage portrait','A person holding a microphone on stage'),False),
    ('untrusted_provider_alias',row('Music video','A person holding a microphone on stage',mode='licensed-visual-only',aliases=['rapper performance']),False),
    ('bad_sample_coordinates',row('Rap concert','A performer holding a microphone on stage',times=(1.,.5)),False),
    ('source_soundtrack_clause',row('Car montage with rap performance recording as background audio','A person holding a microphone on stage'),False),
    ('source_negated_rap',row('Not a rap concert; dance demonstration','Performers on stage'),False),
    ('owner_soundtrack_not_subject',row('clip-002',mode='local-authorized',aliases=['clip using rap concert audio']),False),
    ('interview_is_not_vocal_performance',row('Rap artist interview','A person holding a microphone in a studio'),False),
    ('visual_negation',row('Rap concert','No performer, microphone logo on a poster'),False),
    ('discovery_only_no_style_vote',row('Rap concert','A performer holding a microphone on stage',mode='unverified'),False),
]


def evaluate():
    out=[]
    for cid,example,expected in CASES:
        actual=review.source_eligible(example)
        out.append(dict(id=cid,expected=expected,actual=actual,correct=expected==actual))
    return {'kind':'synthetic contracts only, no real rap-positive examples or verified identity',
            'cases':out,'passed':sum(x['correct'] for x in out),'total':len(out)}


if __name__=='__main__':
    import json
    print(json.dumps(evaluate(),indent=2))
