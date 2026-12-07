"""Run: python -m unittest discover -s experiments/human_eval -v."""
from collections import defaultdict
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import Catalog, Evaluation, ROOT, ThreadingHTTPServer, handler


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = Catalog(ROOT / "runs/search/queries-20/results.jsonl",
                              ROOT / "datasets/strata-2026-11-30", ROOT / "data/week")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "runs", prefix="sticker-eval-test-")
        self.database = Path(self.temp.name) / "test.sqlite3"
        self.evaluation = Evaluation(self.catalog, self.database)

    def tearDown(self):
        self.temp.cleanup()

    def test_blind_coverage_and_scope(self):
        tasks = self.catalog.public_tasks("tester")
        self.assertEqual(len(tasks), 560)
        self.assertEqual(len({t["query"]["id"] for t in tasks}), 20)
        self.assertEqual(sum("main" in t["scopes"] for t in tasks), 200)
        self.assertEqual(sum("B" in t["scopes"] for t in tasks), 180)
        self.assertTrue(all(len(t["candidates"]) == 5 for t in tasks))
        self.assertTrue(all(not {"model", "condition", "score"} & t.keys() for t in tasks))
        self.assertEqual(tasks, self.catalog.public_tasks("tester"))
        self.assertNotEqual([t["id"] for t in tasks], [t["id"] for t in self.catalog.public_tasks("other")])

    def test_overlap_reuses_rating_and_negative_reason(self):
        pair = next(key for key, item in self.catalog.items.items()
                    if len({r["model"] for r in item["occurrences"]}) > 1)
        self.evaluation.rate("one", pair, "bad", "wrong tone")
        loaded = Evaluation(self.catalog, self.database).ratings("one")
        self.assertEqual(loaded[pair]["label"], "bad")
        self.assertEqual(loaded[pair]["note"], "wrong tone")
        matching = [task for task in self.catalog.public_tasks("one")
                    if any(candidate["key"] == pair for candidate in task["candidates"])]
        self.assertGreater(len(matching), 1)
        exported = self.evaluation.export("one")["ratings"]
        self.assertEqual(len(exported), 1)
        self.assertTrue(exported[0]["negative_feedback"])
        self.assertEqual(exported[0]["value"], -1)
        self.assertEqual(self.evaluation.ratings("two"), {})

    def test_different_context_does_not_share_rating(self):
        by_image = defaultdict(list)
        for key, item in self.catalog.items.items():
            by_image[item["image_sha256"]].append(key)
        keys = next(values for values in by_image.values() if len(values) > 1)
        self.assertNotEqual(self.catalog.items[keys[0]]["context_key"], self.catalog.items[keys[1]]["context_key"])
        self.evaluation.rate("one", keys[0], "good")
        self.assertNotIn(keys[1], self.evaluation.ratings("one"))

    def test_neutral_is_rated_and_unrated_is_not_neutral(self):
        pair = next(iter(self.catalog.items))
        self.evaluation.rate("one", pair, "neutral")
        self.assertEqual(self.evaluation.ratings("one")[pair]["label"], "neutral")
        self.assertEqual(self.evaluation.export("one")["ratings"][0]["value"], 0)
        self.evaluation.rate("one", pair, None)
        self.assertNotIn(pair, self.evaluation.ratings("one"))
        for value in ("false", False, 1, []):
            with self.assertRaises(ValueError):
                self.evaluation.rate("one", pair, value)

    def fixture(self):
        internal, task_items, items = {}, {}, {}
        for model in ("a", "b", "c", "d"):
            for query in range(2):
                task = f"{model}-{query}"
                internal[task] = {"model": model, "condition": "B"}
                task_items[task] = [f"{task}-{i}" for i in range(5)]
                items.update({pair: {} for pair in task_items[task]})
        return SimpleNamespace(fingerprint="fixture", systems=[(m, "B") for m in "abcd"],
                               internal=internal, task_items=task_items, items=items)

    def test_bad_feedback_penalizes_score_and_shortlist(self):
        catalog = self.fixture()
        evaluation = Evaluation(catalog, self.database)
        with self.assertRaises(ValueError):
            evaluation.shortlist("one", "B", ["a", "b", "c"])
        for task, pairs in catalog.task_items.items():
            label = {"a": "good", "b": "neutral", "c": "neutral", "d": "bad"}[task[0]]
            for pair in pairs:
                evaluation.rate("one", pair, label)
        board = evaluation.leaderboard("one", "B")
        self.assertTrue(board["complete"])
        self.assertFalse(board["tie_at_cutoff"])
        self.assertEqual([r["score"] for r in board["rows"]], [1, 0, 0, -1])
        self.assertEqual(board["suggested"], ["a", "b", "c"])
        self.assertEqual(board["rows"][-1]["bad"], 10)
        self.assertEqual(board["rows"][0]["success_at_5"], 1)
        with self.assertRaises(ValueError):
            evaluation.shortlist("one", "B", ["b", "c", "d"])
        evaluation.shortlist("one", "B", ["a", "b", "c"])
        self.assertEqual(evaluation.leaderboard("one", "B")["selected"], ["a", "b", "c"])
        evaluation.rate("one", "a-0-0", "bad")
        self.assertEqual(evaluation.leaderboard("one", "B")["selected"], [])

    def test_ties_are_not_arbitrarily_shortlisted(self):
        catalog = self.fixture()
        evaluation = Evaluation(catalog, self.database)
        for pair in catalog.items:
            evaluation.rate("one", pair, "neutral")
        board = evaluation.leaderboard("one", "B")
        self.assertTrue(board["tie_at_cutoff"])
        self.assertEqual(board["suggested"], [])
        evaluation.shortlist("one", "B", ["a", "b", "d"])

    def test_duplicate_ids_and_exact_text_have_same_key(self):
        root = Path(self.temp.name)
        (root / "images").mkdir()
        annotation_rows = []
        for i in range(5):
            (root / "images" / f"{i}.png").write_bytes(b"test image")
            annotation_rows.append({"id": str(i), "image_path": f"images/{i}.png", "image_sha256": f"hash-{i}"})
        (root / "annotations.jsonl").write_text("\n".join(json.dumps(r) for r in annotation_rows), encoding="utf-8")
        records = [{"model": "a", "condition": "B", "query": {"id": q, "req": "same context", "res": "same reply"},
                    "top": [{"id": str(i)} for i in range(5)]} for q in ("query1", "query2")]
        (root / "results.jsonl").write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
        catalog = Catalog(root / "results.jsonl", root, root)
        self.assertEqual(len(catalog.items), 5)
        # A different sticker ID with the same byte hash must also reuse its key.
        annotation_rows[1]["image_sha256"] = "hash-0"
        (root / "annotations.jsonl").write_text("\n".join(json.dumps(r) for r in annotation_rows), encoding="utf-8")
        self.assertEqual(len(Catalog(root / "results.jsonl", root, root).items), 4)

    def test_http_save_images_and_negative_feedback_export(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(self.evaluation))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/api/session?evaluator=http-test") as response:
                session = json.load(response)
            candidate = session["tasks"][0]["candidates"][0]
            with urlopen(base + candidate["image"]) as response:
                self.assertTrue(response.headers["Content-Type"].startswith("image/"))
            payload = json.dumps({"evaluator": "http-test", "pair": candidate["key"], "label": "bad", "note": "wrong tone"}).encode()
            headers = {"Content-Type": "application/json", "X-Eval-Token": session["token"]}
            with urlopen(Request(base + "/api/rate", data=payload, headers=headers)) as response:
                self.assertEqual(response.status, 200)
            with urlopen(base + "/api/export.json?evaluator=http-test") as response:
                exported = json.load(response)
            self.assertEqual(exported["ratings"][0]["label"], "bad")
            self.assertTrue(exported["ratings"][0]["negative_feedback"])
            self.assertEqual(exported["ratings"][0]["note"], "wrong tone")
            with urlopen(base + "/api/export.csv?evaluator=http-test") as response:
                self.assertIn("wrong tone", response.read().decode("utf-8-sig"))
            with self.assertRaises(HTTPError) as rejected:
                urlopen(Request(base + "/api/rate", data=payload, headers={"Content-Type": "application/json"}))
            self.assertEqual(rejected.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
