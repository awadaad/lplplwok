"""Actual audition/section selection with measured numeric metadata only."""
import unittest
from pathlib import Path
import numpy as np
import editor_ai as editor
from studio import picker


class MeteredSelectionTests(unittest.TestCase):
    @staticmethod
    def analyzed(support=True,structure=False):
        dur=18.
        rms=np.full(36,-65.);rms[0]=-40.;rms[16:]=-20.
        beats=np.arange(0.,dur,.5)
        strength=np.zeros(len(beats))
        if support: strength[(beats>=8)&(beats<14)]=.8
        report=dict(path="hypothetical-authorized-recording.wav",dur=dur,bpm=120.,period=.5,
                    acc=None,rms=rms,beats_abs=beats,strength_abs=strength,
                    kinds_abs=np.array(["kick"]*len(beats)),downbeats_abs=np.array([]),
                    phrases_abs=np.array([]),drop_abs=None,sections_abs=[])
        if structure:
            report["rms"][:]=-20.
            t=np.arange(int(dur*editor.AM_HZ))/editor.AM_HZ
            energy=np.where(t<8,.9,.55)
            report.update(acc=dict(energy=energy,vocal=energy*0,pause=energy*0),
                          downbeats_abs=np.array([0.,8.]),phrases_abs=np.array([0.,8.]))
        return report

    def audition(self,mus,*,timed=True,fit=None):
        fn=fit or editor.track_fit
        profile=dict(genres=["hip hop"],energy=.94 if timed else .18,bpm=120.)
        item=dict(title="fixture",id="a"*64,tags=["hip hop"],artist="placeholder")
        return picker.audition([(Path(mus["path"]),item)],profile,[],6.,[],lambda *args:mus,
                               fn,dict(require_metered=timed))

    def test_partially_audible_unmetered_opening_does_not_hide_supported_later_window(self):
        mus=self.analyzed()
        self.assertEqual(editor.song_sections(mus,6.)[0]["start"],0.)
        self.assertTrue(picker.audible_excerpt(mus,0.,6.))
        self.assertFalse(picker.measured_beat_support(mus,0.,6.))
        self.assertTrue(picker.measured_beat_support(mus,8.,6.))
        current,sound=self.audition(mus)
        self.assertIs(current,mus)
        self.assertEqual(sound["section"],8.)
        self.assertEqual(sound["id"],"a"*64)
        self.assertEqual(sound["section_evidence"],"rms-backed")
        self.assertTrue(sound["metered"])
        self.assertEqual(sound["fit_confidence"],"low")
        editor.apply_ranked_music_window(mus,6.,sound["section"],sound)
        self.assertEqual((mus["start"],mus["L"]),(8.,6.))
        self.assertFalse(len(mus["phrases"]))
        self.assertIsNone(mus["drop"])
        np.testing.assert_array_equal(mus["beats"],np.arange(0.,6.,.5))

    def test_no_meter_or_untrusted_scorer_flag_cannot_qualify_timed_candidate(self):
        self.assertEqual(self.audition(self.analyzed(support=False)),(None,None))
        otherwise_supported=self.analyzed()
        self.assertEqual(self.audition(otherwise_supported,
            fit=lambda *a:(99.,dict(start=0.,why="guessed BPM",metered=True))),(None,None))

    def test_measured_ordinary_structural_alternate_retains_actual_phrase(self):
        mus=self.analyzed(structure=True)
        self.assertEqual(editor.song_sections(mus,6.)[0]["start"],0.)
        self.assertFalse(picker.measured_beat_support(mus,0.,6.))
        selected,sound=self.audition(mus)
        self.assertIs(selected,mus)
        self.assertEqual(sound["section"],8.)
        self.assertTrue(sound["metered"])
        self.assertNotIn("section_evidence",sound)  # genuine existing section, not false RMS rescue
        self.assertIn("phrase start",sound["why"])
        editor.apply_ranked_music_window(mus,6.,sound["section"],sound)
        self.assertEqual(mus["start"],8.)
        np.testing.assert_array_equal(mus["phrases"],np.array([0.]))
        stale=self.analyzed(structure=True)
        stale["strength_abs"][:]=0.
        stale["strength_abs"][(stale["beats_abs"]>=0)&(stale["beats_abs"]<6)]=.8
        self.assertTrue(picker.measured_beat_support(stale,0.,6.))
        with self.assertRaisesRegex(editor.UserError,"fixed source window.*measured beat support"):
            editor.apply_ranked_music_window(stale,6.,sound["section"],sound)
        self.assertNotIn("start",stale)  # no relocation to another valid interval

    def test_quiet_unmetered_opening_and_explicit_start_timestamp_are_unchanged(self):
        mus=self.analyzed()
        chosen,sound=self.audition(mus,timed=False)
        self.assertIs(chosen,mus)
        self.assertEqual(sound["section"],0.)
        self.assertNotIn("metered",sound)
        for settings,expected in ((dict(song_from="start"),0.),
                                  (dict(song_from="time",song_at=4.125),4.125)):
            with self.subTest(settings=settings):
                named=self.analyzed(support=False)
                editor.user_song_window(named,6.,settings)
                self.assertEqual(named["start"],expected)
                editor.set_music_window(named,6.,2.)
                self.assertEqual(named["start"],expected)


if __name__=="__main__":
    unittest.main()
