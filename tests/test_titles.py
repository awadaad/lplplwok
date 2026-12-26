"""Optional generated text must stay bounded and tied to the source."""
import unittest
from unittest import mock

from studio import titles


class TitleTests(unittest.TestCase):
    def test_numeric_claims_need_subject_or_spoken_evidence(self):
        reply = dict(intro_words="Mara Vale", title="Mara won 12 awards in 2024",
                     hashtags=["#Mara", "#2024"])
        result = titles.validate(reply, "Mara Vale", ["We won 12 awards"])
        self.assertEqual(result, dict(intro_words="Mara Vale", hashtags=["#Mara"]))
        result = titles.validate(reply, "Mara Vale", ["We won 12 awards in 2024"])
        self.assertEqual(result["title"], reply["title"])
        self.assertIn("#2024", result["hashtags"])

    def test_invalid_fields_do_not_discard_valid_ones(self):
        result = titles.validate(dict(intro_words=["bad"], title="Mara • dream sequence",
                                      hashtags=["#edit", "#Edit", "#not-a-tag", "#space tag", 7,
                                                "#x", "#y", "#z", "#v", "#overflow"]),
                                 "Mara", [])
        self.assertNotIn("intro_words", result)
        self.assertEqual(result["title"], "Mara • dream sequence")
        self.assertEqual(result["hashtags"], ["#edit", "#x", "#y", "#z", "#v", "#overflow"])

    def test_no_links_controls_or_overlong_text(self):
        for text in ("https://example.com", "www.example.com", "x@example.com",
                     "bad" + chr(0) + "text", "x" * 81):
            self.assertNotIn("title", titles.validate(dict(title=text), "Mara", []))
        self.assertEqual(titles.validate(None, "Mara", []), {})
        self.assertEqual(titles.validate(dict(intro_words="one two three four five"), "Mara", []), {})

    def test_malformed_transcript_segments_are_skipped(self):
        data = [None, {}, dict(sents=None),
                dict(sents=[None, {}, dict(text=12), dict(text="  "), dict(text="Line 42")])]
        self.assertEqual(titles.transcript_text(data), ["Line 42"])
        self.assertEqual(titles.validate(dict(title="Line 42"), "Mara", titles.transcript_text(data)),
                         dict(title="Line 42"))

    def test_editor_uses_grounded_model_fields(self):
        import editor_ai as editor
        answer = dict(intro_words="Mara Vale", title="Mara is 300 years old",
                      hashtags=["#Mara", "#300"])
        with mock.patch.object(editor, "ai_json", return_value=answer) as ask:
            result = editor.ai_texts("Mara Vale", "Mara Vale", [dict(sents=[])], None, None)
        self.assertEqual(result, dict(intro_words="Mara Vale", hashtags=["#Mara"]))
        self.assertIn("Do not invent dates", ask.call_args.args[0])


if __name__ == "__main__":
    unittest.main()


class ShortTitleTests(unittest.TestCase):
    def test_short_word_fully_reveals_before_fade_and_survives_foreground(self):
        import editor_ai as e
        import numpy as np
        with mock.patch.multiple(e,W=320,H=180,ensure_pkg=lambda *_:True,
                                 find_font_file=lambda *_:'fixture',person_segmenter=lambda:None):
            title=e.TitleFX([(0,.2,'ABCDEFGH')],None)
            core=np.ones((20,16),np.float32)
            letters=[dict(x=i*24,core=core,shadow=core*0,glow=core*0) for i in range(8)]
            title.letters=lambda word:dict(letters=letters,width=184,h=20,size=20)
            title.place=lambda *args:.5
            black=np.zeros((180,320,3),np.uint8)
            plain=title.apply(black,.13)
            self.assertGreater(plain[:,230:].max(),245)
            mask=np.zeros((180,320),np.float32)
            mask[60:120,:]=1
            title.seg=lambda _:mask
            layered=title.apply(black,.13)
            self.assertIsNotNone(title.seg)
            self.assertGreater(layered.sum(),.69*plain.sum())
            self.assertLess(layered.sum(),.8*plain.sum())
            self.assertFalse(title.apply(black,.2).any())
