"""Replay the exact original22 lexical comparator without changing the model study."""
import tempfile
from pathlib import Path
from unittest import mock
from evaluation.semantic_retrieval import corpus,CALIBRATION,HELD_OUT,summarize
from evaluation import frozen_sports_scene_policy68
from studio import references,sports_scene


def evaluate(*,policy=frozen_sports_scene_policy68):
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'frozen.sqlite') as index:
        keys,desc=corpus(index)
        assert len(keys)==len(desc)==22
        result={'works':len(keys)}
        with mock.patch.object(sports_scene,'direct_admitted',policy.direct_admitted):
            for split,queries in (('calibration',CALIBRATION),('held_out',HELD_OUT)):
                rows=[dict(labels=labels) for query,labels in queries]
                ranking=[[keys.index(r['key']) for r in index.retrieve(query,limit=3,measured=True)]
                         for query,labels in queries]
                result[split]={'metrics':summarize(rows,ranking),'ranking':ranking}
    return result
