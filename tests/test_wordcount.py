"""Run from the project root with python3 -m unittest discover -s tests."""
import contextlib
import io
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import wordcount as wc


DATA = Path(__file__).resolve().parents[1] / "data"


class WordCountTests(unittest.TestCase):
    def test_filter_before_top_n_and_keep_original_totals(self):
        counts = wc.count_words((DATA / "book2.txt").read_text(encoding="utf-8"))
        original = counts.copy()
        self.assertEqual(counts.most_common(1), [("the", 4853)])
        self.assertEqual(wc.ranked_counts(counts, "english").most_common(1), [("mr", 808)])
        ranked = wc.ranked_counts(counts, "books")
        self.assertEqual(ranked.most_common(3),
                         [("elizabeth", 605), ("darcy", 385), ("bennet", 309)])
        self.assertFalse(wc.BOOKS.intersection(ranked))
        self.assertEqual(sum(ranked.values()), 55157)
        self.assertEqual(counts, original)
        self.assertEqual(wc.ranked_counts(counts, "all"), original)

    def test_apostrophes_accents_and_block_boundaries(self):
        counts = wc.count_words("Natásha NATA\u0301SHA Don’t DON'T Rostóv")
        self.assertEqual(counts, Counter({"natásha": 2, "don't": 2, "rostóv": 1}))
        self.assertEqual(wc.ranked_counts(counts, "english"),
                         Counter({"natásha": 2, "rostóv": 1}))

    def test_empty_and_stopword_only_inputs(self):
        for text in ("", "The AND to", "‘’ ... 123"):
            self.assertFalse(wc.ranked_counts(wc.count_words(text), "books"))

    def test_legacy_preserves_original_counts(self):
        text = (DATA / "book3.txt").read_text(encoding="utf-8")
        counts = wc.count_words(text, legacy=True)
        self.assertEqual((sum(counts.values()), len(counts)), (222111, 17141))
        self.assertEqual(wc.ranked_counts(counts, "legacy").most_common(1), [("the", 14727)])

    def test_partitioning_matches_whole_file(self):
        path = DATA / "book1.txt"
        serial = wc.count_words(path.read_bytes().decode("utf-8"))
        for size in (2, 4, 8, 12):
            with self.subTest(size=size):
                merged = Counter()
                for rank in range(size):
                    merged.update(wc.count_partition(path, rank, size))
                self.assertEqual(merged, serial)
                self.assertEqual(wc.ranked_counts(merged, "books").most_common(10),
                                 wc.ranked_counts(serial, "books").most_common(10))


class DocumentTests(unittest.TestCase):
    def setUp(self):
        files = tempfile.TemporaryDirectory()
        self.addCleanup(files.cleanup)
        self.document = Path(files.name) / "document with spaces.txt"
        self.dictionary = self.document.with_name("custom list.txt")

    def arguments(self, *extra):
        return wc.parse_args(["--file", str(self.document), "--serial", *extra])

    def serial_output(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            wc.run(self.arguments(*extra))
        return out.getvalue()

    def test_default_is_general_english(self):
        self.assertEqual(self.arguments().mode, "english")
        self.assertEqual(len(wc.ENGLISH), 198)
        self.assertEqual(len(wc.BOOKS - wc.ENGLISH), 20)
        counts = wc.count_words("The must one like chapter said")
        self.assertEqual(set(wc.ranked_counts(counts, "english")),
                         {"must", "one", "like", "chapter", "said"})
        self.assertFalse(wc.ranked_counts(counts, "books"))

    def test_custom_dictionary_can_add_or_replace(self):
        self.dictionary.write_bytes("\ufeff # notes\r\n\r\n Café \r\nCAFE\u0301\nDON’T".encode())
        self.document.write_bytes("Café the Don't MPI".encode())
        self.assertEqual(wc.load_stopwords(self.dictionary), {"café", "don't"})
        opts = ("--stopwords", str(self.dictionary))
        added = self.serial_output(*opts)
        custom = self.serial_output("--mode", "custom", *opts)
        self.assertIn("Words after filtering: 1   removed: 3", added)
        self.assertIn("Words after filtering: 2   removed: 2", custom)
        self.assertIn("  the ", custom)
        self.assertIn("Total words: 4   unique: 4", custom)
        self.assertEqual(added.splitlines()[-1].split(",")[-2:], ["4", "4"])

    def test_invalid_options(self):
        for options in (("--rep", "0"), ("--top", "-2"), ("--mode", "custom"),
                        ("--mode", "all", "--stopwords", "list.txt"),
                        ("--mode", "legacy", "--stopwords", "list.txt"),
                        ("--label", "bad,label"), ("--mode", "unknown")):
            with self.subTest(options=options), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    self.arguments(*options)
                self.assertEqual(error.exception.code, 2)

    def test_invalid_stopword_file(self):
        for content, expected in [(b"  \n# comment\n", "no words"),
                                  (b"data\ntwo words", "line 2"), (b"\xff", "UTF-8")]:
            self.dictionary.write_bytes(content)
            with self.assertRaisesRegex(ValueError, expected):
                wc.load_stopwords(self.dictionary)

    def test_missing_input_or_dictionary(self):
        with self.assertRaisesRegex(ValueError, "rank 0"):
            self.serial_output()
        self.document.touch()
        with self.assertRaisesRegex(ValueError, "custom list"):
            self.serial_output("--stopwords", str(self.dictionary))
        with self.assertRaisesRegex(ValueError, "regular file"):
            wc.file_stamp(self.document.parent)

    def test_invalid_input_is_not_silently_truncated(self):
        for content, expected in [(b"%PDF-1.7", "plain text"), (b"PK\x03\x04", "plain text"),
                                  (b"abc \xff", "byte 4"), (b"a\0b", "NUL")]:
            self.document.write_bytes(content)
            with self.assertRaisesRegex(ValueError, expected):
                self.serial_output()

    def test_empty_file_and_all_filtered_have_distinct_messages(self):
        self.document.touch()
        self.assertIn("No words found", self.serial_output())
        self.document.write_bytes(b"the the it")
        self.assertIn("No words left after filtering", self.serial_output())

    def test_tiny_blocks_unicode_and_more_ranks_than_bytes(self):
        for contents in ("", "A", "海", "Café Café's\r\nDON’T İstanbul\tSão Paulo",
                         "a\u00a0b—c", "Z" * 65540, "uno dos tres cuatro"):
            self.document.write_bytes(contents.encode("utf-8"))
            single = wc.count_words(contents)
            for size in (1, 2, 5, 12):
                merged = Counter()
                with self.subTest(chars=len(contents), size=size), patch.object(wc, "BLOCK", 3):
                    for rank in range(size):
                        merged.update(wc.count_partition(self.document, rank, size))
                    self.assertEqual(merged.most_common(), single.most_common())

    def test_consistency_checks(self):
        self.document.write_bytes(b"data")
        first = wc.checksum(self.document)
        self.document.write_bytes(b"Data")
        second = wc.checksum(self.document)
        wc.check_inputs([(None, 4, first), (None, 4, None), (None, 4, first)])
        with self.assertRaisesRegex(ValueError, "contents differ"):
            wc.check_inputs([(None, 4, first), (None, 4, second)])
        with self.assertRaisesRegex(ValueError, "sizes differ"):
            wc.check_inputs([(None, 4, None), (None, 5, None)])
        with self.assertRaisesRegex(ValueError, "rank 1"):
            wc.check_inputs([(None, 4, None), ("missing", None, None)])

    def test_technical_document(self):
        path = DATA.parent / "README.md"
        words = wc.count_words(path.read_text(encoding="utf-8"))
        merged = Counter()
        for rank in range(3):
            merged.update(wc.count_partition(path, rank, 3))
        self.assertEqual(merged, words)
        extra = wc.load_stopwords(DATA.parent / "examples" / "stopwords.txt")
        ranked = wc.ranked_counts(merged, "english", extra)
        self.assertIn("mpi", ranked)
        self.assertTrue(merged.keys() & extra)
        self.assertFalse(ranked.keys() & extra)


if __name__ == "__main__":
    unittest.main()
