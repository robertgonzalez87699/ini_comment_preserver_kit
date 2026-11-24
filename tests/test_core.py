import os
import tempfile
import unittest

from ini_comment_preserver_kit import (
    IniDocument,
    IniError,
    dump,
    dumps,
    load,
    loads,
)


class TestRoundTrip(unittest.TestCase):
    def test_exact_round_trip(self):
        text = (
            "; leading comment\n"
            "[section]\n"
            "key = value ; inline\n"
            "# another comment\n"
            "other :  spaced value\n"
            "\n"
            "[second]\n"
            "x=1\n"
        )
        doc = loads(text)
        self.assertEqual(dumps(doc), text)

    def test_round_trip_crlf(self):
        text = "[s]\r\na = 1\r\n; comment\r\n"
        doc = loads(text)
        self.assertEqual(dumps(doc), text)

    def test_round_trip_no_trailing_newline(self):
        text = "[s]\na = 1"
        doc = loads(text)
        self.assertEqual(dumps(doc), text)

    def test_round_trip_empty(self):
        doc = loads("")
        self.assertEqual(dumps(doc), "")

    def test_round_trip_only_comments(self):
        text = "; one\n; two\n"
        doc = loads(text)
        self.assertEqual(dumps(doc), text)


class TestAccessors(unittest.TestCase):
    def setUp(self):
        self.text = (
            "global = 1\n"
            "[alpha]\n"
            "a = 1\n"
            "b = 2 ; inline\n"
            "[beta]\n"
            "c = 3\n"
        )
        self.doc = loads(self.text)

    def test_sections(self):
        self.assertEqual(self.doc.sections(), ["alpha", "beta"])

    def test_has_section(self):
        self.assertTrue(self.doc.has_section("alpha"))
        self.assertTrue(self.doc.has_section("beta"))
        self.assertFalse(self.doc.has_section("gamma"))

    def test_keys_order(self):
        self.assertEqual(self.doc.keys("alpha"), ["a", "b"])
        self.assertEqual(self.doc.keys("beta"), ["c"])
        self.assertEqual(self.doc.keys(""), ["global"])

    def test_get_raw_preserves_inline_comment(self):
        self.assertEqual(self.doc.get("alpha", "b"), " 2 ; inline")

    def test_get_clean_strips_inline_comment(self):
        self.assertEqual(self.doc.get_clean("alpha", "b"), "2")

    def test_get_default(self):
        self.assertIsNone(self.doc.get("alpha", "missing"))
        self.assertEqual(self.doc.get("alpha", "missing", "fallback"), "fallback")

    def test_get_clean_default(self):
        self.assertIsNone(self.doc.get_clean("alpha", "missing"))
        self.assertEqual(self.doc.get_clean("alpha", "missing", "fb"), "fb")


class TestMutation(unittest.TestCase):
    def test_set_existing_preserves_whitespace(self):
        text = "[s]\nkey   =   old ; comment\n"
        doc = loads(text)
        doc.set("s", "key", "new")
        self.assertEqual(dumps(doc), "[s]\nkey   =   new ; comment\n")

    def test_set_new_key_in_existing_section(self):
        text = "[s]\na = 1\n"
        doc = loads(text)
        doc.set("s", "b", "2")
        self.assertEqual(dumps(doc), "[s]\na = 1\nb = 2\n")

    def test_set_new_section(self):
        text = "[s]\na = 1\n"
        doc = loads(text)
        doc.set("t", "b", "2")
        self.assertEqual(dumps(doc), "[s]\na = 1\n\n[t]\nb = 2\n")

    def test_remove_key(self):
        text = "[s]\na = 1\nb = 2\n"
        doc = loads(text)
        self.assertTrue(doc.remove("s", "a"))
        self.assertEqual(dumps(doc), "[s]\nb = 2\n")
        self.assertFalse(doc.remove("s", "missing"))

    def test_add_comment_at_end(self):
        text = "[s]\na = 1\n"
        doc = loads(text)
        doc.add_comment("; trailing")
        self.assertEqual(dumps(doc), "[s]\na = 1\n; trailing\n")

    def test_add_comment_in_section(self):
        text = "[s]\na = 1\n\n[t]\nb = 2\n"
        doc = loads(text)
        doc.add_comment("; note", section="s")
        self.assertEqual(dumps(doc), "[s]\na = 1\n; note\n\n[t]\nb = 2\n")


class TestFiles(unittest.TestCase):
    def test_load_dump_round_trip(self):
        text = "; c\n[s]\na = 1\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "test.ini")
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
            doc = load(path)
            self.assertEqual(dumps(doc), text)
            out_path = os.path.join(tmp, "out.ini")
            dump(doc, out_path)
            with open(out_path, "r", encoding="utf-8", newline="") as fh:
                self.assertEqual(fh.read(), text)


if __name__ == "__main__":
    unittest.main()
