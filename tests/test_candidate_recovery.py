"""Candidate failure and optional-repair recovery using disposable files."""
from contextlib import closing
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio import competition
from studio.speech import Cancelled


def metrics(weak=None):
    return dict(soundtrack=dict(verified=True),watch=dict(joins=[],weak=weak,mean_cost=.1),
                faults_s={k:[] for k in ('black','frozen','flashcut','soft','repeat')},
                frames=90,silent=False,av_length_gap_s=0,video_error_s=0,
                over_full_scale=0,near_static_s=[])


class RecoveryTests(unittest.TestCase):
    def run_competition(self, failures=(), repair=None, inspect=None, count=3):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temp)
        self.enterContext(mock.patch.dict(os.environ, {'EDITOR_CANDIDATES':str(count), 'EDITOR_REPAIR':'1'}))
        self.enterContext(mock.patch.object(competition, 'inspect_render', return_value=inspect or metrics()))
        self.enterContext(mock.patch.object(competition, 'refresh'))
        def render(srcs,settings,progress,work,**kw):
            if kw['seed'] in failures:
                raise OSError('fixture failure')
            work.mkdir()
            kw['out_path'].write_bytes(f"candidate {kw['seed']}".encode())
            return dict(path=kw['out_path'],mode='montage',timeline=[],excerpt={},music=True,
                        pace=.5, _preview=lambda path:path, _revise=repair, transitions={})
        return root, render

    def test_first_and_middle_failures_preserve_later_success(self):
        root, render = self.run_competition(failures=(0, 1))
        result = competition.compete(render,None,root,root,[],dict(ai=False,pace='auto',preview=False),None,root)
        self.assertEqual(Path(result['path']).read_bytes(),b'candidate 2')
        self.assertEqual(result['competition']['winner'],2)
        self.assertEqual(result['competition']['failed_trials'],[
            dict(trial=1,error_type='OSError'),dict(trial=2,error_type='OSError')])
        with closing(sqlite3.connect(root/'trials.sqlite3')) as db, db:
            self.assertEqual(db.execute('select trial,chosen from trials').fetchall(),[(2,1)])
            self.assertEqual(db.execute('select trial from trial_failures order by trial').fetchall(),[(0,),(1,)])

    def test_failure_between_successes_compares_without_index_mismatch(self):
        root, render = self.run_competition(failures=(1,))
        result = competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',preview=False),None,root)
        self.assertEqual(result['competition']['trials'],2)
        self.assertEqual(result['competition']['winner'],0)

    def test_first_failure_then_two_successes_can_compare(self):
        root, render = self.run_competition(failures=(0,))
        result = competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',preview=False),None,root)
        self.assertEqual(result['competition']['trials'],2)
        self.assertEqual(result['competition']['winner'],1)

    def test_all_fail_propagates_final_error(self):
        root, render = self.run_competition(failures=(0,1,2))
        with self.assertRaisesRegex(OSError,'fixture failure'):
            competition.compete(render,None,root,root,[],dict(ai=False,pace='auto',preview=False),None,root)
        with closing(sqlite3.connect(root/'trials.sqlite3')) as db, db:
            self.assertEqual(db.execute('select count(*) from trial_failures').fetchone()[0],3)

    def test_failed_optional_repair_keeps_original(self):
        def repair(_):
            raise OSError('fixture repair failure')
        weak = dict(index=1,time_s=1,kind='zoom')
        root, render = self.run_competition(repair=repair,inspect=metrics(weak),count=1)
        result = competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',preview=False),None,root)
        self.assertEqual(Path(result['path']).read_bytes(),b'candidate 0')
        self.assertFalse(result['competition']['revision']['accepted'])
        with closing(sqlite3.connect(root/'trials.sqlite3')) as db, db:
            self.assertIn('OSError',db.execute('select report from trials').fetchone()[0])

    def test_cancellation_during_repair_propagates(self):
        def repair(_):
            raise Cancelled()
        root, render = self.run_competition(repair=repair,inspect=metrics(dict(index=1,time_s=1,kind='zoom')),count=1)
        with self.assertRaises(Cancelled):
            competition.compete(render,None,root,root,[],dict(ai=False,pace='fast',preview=False),None,root)


if __name__ == '__main__':
    unittest.main()
