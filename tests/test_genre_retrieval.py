"""Frozen benchmark's label and metric contracts; no media or model access."""
import unittest
from unittest import mock
from evaluation import genre_retrieval as g


class GenreRetrievalTests(unittest.TestCase):
    def test_exact_frozen_corpus_and_independence(self):
        label,works,groups=g.frozen()
        self.assertEqual((len(works),len(set(groups.values()))),(49,43))
        self.assertEqual((len(label['cases']),sum(bool(c['acceptable']) for c in label['cases'])),(40,28))
        navy={h for h,p in works.items() if 'Warrior Games' in p['title']}
        self.assertEqual(len(navy),4)
        self.assertEqual(len({groups[h] for h in navy}),1)

    def test_scoring_separates_wrong_work_relaxed_family_and_absence(self):
        groups={'one':'cohort','two':'cohort','other':'unique'}
        case=dict(id='specific',genre='sports',scope='scene',brief='Scene',annotation='Known scope',acceptable=[dict(sha256='one',title='One')])
        negative=dict(id='absent',genre='rap',scope='absent_genre',brief='Absent',annotation='No work',acceptable=[])
        def row(h):return dict(sha256=h,title=h,rank=1)
        bad=g.case_result(case,[row('two')],groups)
        self.assertFalse(bad['hit3']);self.assertTrue(bad['group_hit3'])
        miss=g.case_result(negative,[row('other')],groups)
        abstained=g.case_result(negative,[],groups)
        m=g.summarize([bad,miss,abstained]);self.assertEqual(m['wrong_first'],2)
        self.assertEqual(m['negative_false_accept'],1);self.assertEqual(m['negative_abstained'],1)
        self.assertEqual(m['group_hit3'],1);self.assertEqual(m['hit3'],0)
        independent=g.independent_groups([bad]);self.assertEqual(independent['strict_retrieved_groups'],0)
        self.assertEqual(independent['relaxed_retrieved_groups'],1)

    def test_actual_evaluator_shape_and_deterministic_ranking(self):
        with mock.patch('socket.create_connection',side_effect=AssertionError('unexpected network')), \
             mock.patch('subprocess.Popen',side_effect=AssertionError('unexpected program')):
            first=g.evaluate();second=g.evaluate()
        self.assertEqual(first['metrics'],second['metrics'])
        self.assertEqual(first['cases'],second['cases'])
        m=first['metrics'];self.assertEqual(m['positives']+m['negatives'],40)
        self.assertEqual(m['admitted']+m['abstained'],40)
        self.assertEqual(m['correct_first']+m['wrong_first'],m['admitted'])
        self.assertLessEqual(m['correct_first'],m['hit3'])
        self.assertLessEqual(m['hit3'],m['positives'])
        self.assertEqual(m['relevant_slots']+m['extraneous_slots'],m['returned_slots'])
        self.assertEqual(first['by_scope']['identity_required']['negatives'],4)
        self.assertTrue(all(len(r['ranked'])<=3 for r in first['cases']))


if __name__=='__main__':unittest.main()
