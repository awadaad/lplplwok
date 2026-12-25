"""The optional review utility is measured-only, read-only and fail-closed."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import numpy as np

from studio import references, semantic_retrieval as sr


class FakeEncoder:
    """Predeclared unit vectors to test routing; never presented as model inference."""
    def encode(self,text):
        vectors=[]
        for line in text:
            low=line.casefold()
            v=[1.,0.] if "mountain" in low else [0.,1.]
            vectors.append(v)
        return np.asarray(vectors,np.float32)


class SemanticReviewTests(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.root=Path(self.home.name)
        self.db=self.root/"references.sqlite"
        with references.Index(self.db) as ix:
            # Distinct known measured references. No media or sound generated.
            one=self.root/"mountain.txt";one.write_text("measured fixture 1")
            two=self.root/"cat.txt";two.write_text("measured fixture 2")
            self.assertTrue(ix.register_local(one,dict(dur=12.,shot=1.,ai=dict(content="Mountain range"))))
            self.assertTrue(ix.register_local(two,dict(dur=12.,shot=1.,ai=dict(content="Cat asleep"))))
            ix.add([dict(site="yt",id="abcdefghijk",title="mountain exact viral hit",tags=["mountain"])])
        self.digest=lambda:hashlib.sha256(self.db.read_bytes()).hexdigest()

    @mock.patch.object(sr,"Encoder",return_value=FakeEncoder())
    def test_measured_candidate_excludes_discovery_and_preserves_db(self,_):
        before=self.digest()
        r=sr.review_candidate(self.db,"mountain",self.root)
        self.assertEqual(r["status"],"candidate")
        self.assertTrue(r["review_only"])
        self.assertEqual(r["candidate"]["mode"],"local-authorized")
        self.assertEqual(r["candidate"]["title"],"mountain")
        self.assertEqual(r["measured_candidates"],2)
        self.assertEqual(before,self.digest())
        self.assertNotIn("profile",r["candidate"])

    def test_missing_or_unverified_artifacts_never_autopull(self):
        with mock.patch.object(sr,"Encoder",side_effect=FileNotFoundError):
            r=sr.review_candidate(self.db,"mountain",self.root)
        self.assertEqual(r["status"],"unavailable")
        self.assertNotIn("candidate",r)

    def test_near_ties_low_confidence_and_nonfinite_abstain(self):
        encoder=mock.Mock()
        for vec in (np.array([[.70,.71],[.70,.71]]),np.array([[.20,.98],[.1,.99]]),
                    np.array([[float("nan"),1.],[0.,1.]])):
            encoder.encode.side_effect=[np.array([[1.,0.]]),vec]
            with mock.patch.object(sr,"Encoder",return_value=encoder):
                r=sr.review_candidate(self.db,"mountain",self.root)
                self.assertEqual(r["status"],"abstained")
                self.assertNotIn("candidate",r)

    @mock.patch.object(sr,"Encoder")
    def test_bounds_and_unknown_measurement_modes_stop_before_model(self,encoder):
        with mock.patch.object(sr,"MAX_RECORDS",1):
            self.assertEqual(sr.review_candidate(self.db,"mountain",self.root)["status"],"abstained")
        with references.Index(self.db) as ix,ix.db:
            ix.db.execute("UPDATE refs SET mode='unverified' WHERE profile IS NOT NULL")
        self.assertEqual(sr.review_candidate(self.db,"mountain",self.root)["status"],"abstained")
        self.assertEqual(sr.review_candidate(self.db,"x"*513,self.root)["status"],"abstained")
        encoder.assert_not_called()

    @mock.patch.object(sr,"Encoder",return_value=FakeEncoder())
    def test_ineligible_provider_cannot_be_promoted_by_a_claimed_profile(self,_):
        with references.Index(self.db) as ix,ix.db:
            ix.db.execute("UPDATE refs SET profile=?,mode='licensed-visual-only' WHERE key='yt:abcdefghijk'",
                          ('{"dur":12,"shot":1}',))
        r=sr.review_candidate(self.db,"mountain",self.root)
        self.assertEqual(r["status"],"candidate")
        self.assertEqual(r["measured_candidates"],2)
        self.assertEqual(r["candidate"]["mode"],"local-authorized")

    def test_wrong_digest_precedes_model_runtime_import(self):
        # Actual dummy artifact is not a trusted model and may not be parsed.
        (self.root/"minilm.onnx").write_bytes(b"not an ONNX graph")
        (self.root/"tokenizer.json").write_text("{}")
        r=sr.review_candidate(self.db,"mountain",self.root)
        self.assertEqual(r["status"],"unavailable")

    def test_frozen_original_22_lexical_holdout_survives_expanded_seed(self):
        from evaluation.semantic_retrieval import corpus, CALIBRATION, HELD_OUT, summarize
        with tempfile.TemporaryDirectory() as t, references.Index(Path(t)/"frozen.sqlite") as index:
            keys,descriptions=corpus(index)
            self.assertEqual(len(keys),22)
            self.assertEqual(len(descriptions),22)
            for queries,expected in ((CALIBRATION,(2,4,4)),(HELD_OUT,(5,14,8))):
                rows=[dict(labels=labels) for query,labels in queries]
                ranking=[[keys.index(r["key"]) for r in index.retrieve(query,limit=3,measured=True)]
                         for query,labels in queries]
                scores=summarize(rows,ranking)
                self.assertEqual((scores["correct_first"],scores["wrong_first"],scores["negative_false_accept"]),expected)
        # Reproduces only the frozen lexical control. No dense model is loaded.
