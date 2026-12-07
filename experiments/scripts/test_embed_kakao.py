import csv
from pathlib import Path
import tempfile
import unittest

import numpy as np

from embed_kakao import ROOT, build_corpus, prepare_corpus, validate_vectors
from search import query_text


class KakaoCorpusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "runs", prefix="kakao-test-")
        self.base = Path(self.temp.name)
        self.source = self.base / "data.csv"
        with self.source.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["req", "res"])
            writer.writerows([["a, b", "same"], ["different\ncontext", "same"], ["a, b", "same"], ["slash/turn", ""]])

    def tearDown(self):
        self.temp.cleanup()

    def test_row_identity_and_query_text_mapping(self):
        queries, texts, mappings = build_corpus(self.source)
        self.assertEqual(len(queries), 4)
        self.assertEqual([q["id"] for q in queries], ["kakao-0", "kakao-1", "kakao-2", "kakao-3"])
        self.assertEqual(queries[1]["req"], "different\ncontext")
        self.assertEqual(queries[3]["res"], "")
        for form in ("reply", "dialogue"):
            for i, query in enumerate(queries):
                self.assertEqual(texts[mappings[form][i]], query_text(query, form))
        self.assertEqual(mappings["reply"][0], mappings["reply"][1])
        self.assertNotEqual(mappings["dialogue"][0], mappings["dialogue"][1])
        self.assertEqual(mappings["dialogue"][0], mappings["dialogue"][2])

    def test_resume_rejects_changed_source_or_limit(self):
        selection = {"models": ["test"]}
        configs = {"test": {"dim": 3}}
        common = {"retrieval_tasks": {"dialogue": "task"}, "encoding": {"max_tokens": 512}}
        out = self.base / "run"
        first, _ = prepare_corpus(out, self.source, selection, configs, common, None)
        again, _ = prepare_corpus(out, self.source, selection, configs, common, None)
        self.assertEqual(first, again)
        with self.assertRaises(ValueError):
            prepare_corpus(out, self.source, selection, configs, common, 2)
        with self.source.open("a", encoding="utf-8") as stream:
            stream.write("new,row\n")
        with self.assertRaises(ValueError):
            prepare_corpus(out, self.source, selection, configs, common, None)

    def test_vector_checks_reject_corruption(self):
        validate_vectors(np.eye(3, dtype=np.float16), 3)
        for vectors in (np.zeros((2, 3)), np.full((2, 3), np.nan), np.eye(2)):
            with self.assertRaises(ValueError):
                validate_vectors(vectors, 3)


if __name__ == "__main__":
    unittest.main()
