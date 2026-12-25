"""Replay rejected candidate with its exact previous sports-only baseline."""
import json
from unittest import mock
from studio import sports_scene
from evaluation import frozen_scene_trigger_precision_policy as previous
from evaluation import performance_scene_review as review
from evaluation import performance_scene_transfer_review as transfer


def evaluate_review():
    with mock.patch.object(sports_scene,'direct_admitted',previous.direct_admitted),mock.patch.object(review,'sports_scene',previous):
        return review.evaluate()


def evaluate_transfer():
    with mock.patch.object(sports_scene,'direct_admitted',previous.direct_admitted),mock.patch.object(review,'sports_scene',previous):
        return transfer.evaluate()


if __name__=='__main__':
    print(json.dumps({'current_corpus':evaluate_review(),'historic_transfer':evaluate_transfer()},indent=2,ensure_ascii=False))
