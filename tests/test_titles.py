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
