"""Blind, local per-sticker evaluation; Python standard library only.

    python experiments/human_eval/app.py

Open http://127.0.0.1:8766. Progress is saved in runs/human-eval/queries-20/.
No embedding models, API calls, or network image downloads are needed.
"""
import argparse
import csv
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
from pathlib import Path
import random
import secrets
import sqlite3
import unicodedata
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONDITIONS = {"A": "Reply → examples", "B": "Context + reply → examples", "C": "Context + reply → reaction"}
VALUES = {"good": 1, "neutral": 0, "bad": -1}


def rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def evaluator_name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 40:
        raise ValueError("Enter an evaluator name (1–40 characters).")
    return value.strip()


class Catalog:
    def __init__(self, results, snapshot, images):
        self.results_path = Path(results)
        records = rows(results)
        annotations = {r["id"]: r for r in rows(Path(snapshot) / "annotations.jsonl")}
        self.internal, self.queries, self.images, self.items, self.task_items = {}, {}, {}, {}, {}
        identities = set()
        for record in records:
            model, condition, query = record["model"], record["condition"], record["query"]
            identity = (model, condition, query["id"])
            if identity in identities or condition not in CONDITIONS:
                raise ValueError(f"Duplicate or invalid result: {identity}")
            identities.add(identity)
            if query["id"] in self.queries and self.queries[query["id"]] != query:
                raise ValueError("Inconsistent query text")
            self.queries[query["id"]] = query
            top = record["top"]
            if len(top) != 5 or len({t["id"] for t in top}) != 5:
                raise ValueError(f"Expected five distinct stickers: {identity}")
            task_id = sha256(json.dumps(identity).encode()).hexdigest()[:24]
            self.internal[task_id] = record
            context = [unicodedata.normalize("NFC", query[field]).strip() for field in ("req", "res")]
            context_key = sha256(json.dumps(context, ensure_ascii=False).encode()).hexdigest()
            self.task_items[task_id] = []
            for index, item in enumerate(top):
                annotation = annotations[item["id"]]
                pair_key = sha256((context_key + ":" + annotation["image_sha256"]).encode()).hexdigest()
                self.task_items[task_id].append(pair_key)
                pair = self.items.setdefault(pair_key, {"context_key": context_key,
                    "image_sha256": annotation["image_sha256"], "query": query,
                    "query_ids": set(), "sticker_ids": set(), "occurrences": []})
                pair["query_ids"].add(query["id"])
                pair["sticker_ids"].add(item["id"])
                pair["occurrences"].append({"task": task_id, "model": model, "condition": condition,
                                            "query_id": query["id"], "sticker_id": item["id"], "rank": index + 1})
                relative = Path(annotation["image_path"])
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("Invalid annotation image path")
                candidates = [Path(images) / relative, self.results_path.parent / "share" / relative]
                image = next((p for p in candidates if p.is_file()), None)
                if image is None:
                    raise ValueError(f"Missing local image: {item['id']}")
                self.images[(task_id, index)] = image
        if not records:
            raise ValueError("No search results found")
        self.systems = sorted({(r["model"], r["condition"]) for r in records})
        for model, condition in self.systems:
            found = {r["query"]["id"] for r in records if (r["model"], r["condition"]) == (model, condition)}
            if found != self.queries.keys():
                raise ValueError(f"Incomplete query coverage for {model}/{condition}")
        identity = [(task_id, [annotations[t["id"]]["image_sha256"] for t in record["top"]])
                    for task_id, record in sorted(self.internal.items())]
        self.fingerprint = sha256(self.results_path.read_bytes() + json.dumps(identity).encode()).hexdigest()

    def public_tasks(self, evaluator):
        """Randomize query blocks and systems reproducibly for each evaluator."""
        rng = random.Random(sha256((self.fingerprint + evaluator).encode()).hexdigest())
        queries = list(self.queries)
        rng.shuffle(queries)
        tasks = []
        for query_id in queries:
            group = [(key, r) for key, r in self.internal.items() if r["query"]["id"] == query_id]
            rng.shuffle(group)
            for key, record in group:
                # Scope membership is allowed; model identity and scores stay server-side.
                scopes = ["all", record["condition"]]
                if record["condition"] == "B" or record["model"] == "bm25":
                    scopes.append("main")
                tasks.append({"id": key, "query": record["query"], "scopes": scopes,
                              "candidates": [{"key": pair, "image": f"/image/{key}/{i}"}
                                             for i, pair in enumerate(self.task_items[key])]})
        return tasks


class Evaluation:
    def __init__(self, catalog, database):
        self.catalog, self.database = catalog, Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS item_ratings (
                    evaluator TEXT, pair TEXT, label TEXT CHECK(label IN ('good','neutral','bad')),
                    note TEXT, updated TEXT, PRIMARY KEY(evaluator,pair));
                CREATE TABLE IF NOT EXISTS item_events (
                    evaluator TEXT, pair TEXT, label TEXT, note TEXT, updated TEXT);
                CREATE TABLE IF NOT EXISTS item_shortlists (
                    dataset TEXT, evaluator TEXT, condition TEXT, models TEXT, updated TEXT,
                    PRIMARY KEY(dataset,evaluator,condition));
            """)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.database, timeout=15)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def ratings(self, evaluator):
        with self.connect() as connection:
            return {pair: {"label": label, "note": note, "updated": updated}
                    for pair, label, note, updated in connection.execute(
                        "SELECT pair,label,note,updated FROM item_ratings WHERE evaluator=?", (evaluator,))
                    if pair in self.catalog.items}

    def rate(self, evaluator, pair, label, note=""):
        if not isinstance(pair, str) or pair not in self.catalog.items:
            raise ValueError("Invalid sticker/context pair")
        if label is not None and (not isinstance(label, str) or label not in VALUES):
            raise ValueError("Choose good, neutral, or bad")
        if not isinstance(note, str) or len(note) > 1000:
            raise ValueError("Feedback must be at most 1,000 characters")
        args = (evaluator, pair, label, note.strip(), timestamp())
        with self.connect() as connection:
            if label is None:
                connection.execute("DELETE FROM item_ratings WHERE evaluator=? AND pair=?", args[:2])
            else:
                connection.execute("INSERT OR REPLACE INTO item_ratings VALUES (?,?,?,?,?)", args)
            connection.execute("INSERT INTO item_events VALUES (?,?,?,?,?)", args)
            # One pair can contribute to several models and conditions.
            connection.execute("DELETE FROM item_shortlists WHERE dataset=? AND evaluator=?",
                               (self.catalog.fingerprint, evaluator))

    def leaderboard(self, evaluator, condition):
        if condition not in CONDITIONS:
            raise ValueError("Invalid condition")
        ratings = self.ratings(evaluator)
        leaderboard = []
        for model, variant in self.catalog.systems:
            if variant != condition and model != "bm25":
                continue
            tasks = [key for key, row in self.catalog.internal.items()
                     if (row["model"], row["condition"]) == (model, variant)]
            pairs = [pair for task in tasks for pair in self.catalog.task_items[task]]
            labels = [ratings[pair]["label"] for pair in pairs if pair in ratings]
            counts = {label: labels.count(label) for label in VALUES}
            complete_tasks = [task for task in tasks if all(pair in ratings for pair in self.catalog.task_items[task])]
            successes = sum(any(ratings[pair]["label"] == "good" for pair in self.catalog.task_items[task])
                            for task in complete_tasks)
            leaderboard.append({"model": model, "condition": variant, "baseline": model == "bm25",
                                **counts, "net": counts["good"] - counts["bad"],
                                "judged": len(labels), "total": len(pairs),
                                "chats_complete": len(complete_tasks), "chats_total": len(tasks),
                                "success_at_5": successes / len(complete_tasks) if complete_tasks else None,
                                "bad_rate": counts["bad"] / len(labels) if labels else None,
                                "complete": len(labels) == len(pairs),
                                "score": (counts["good"] - counts["bad"]) / len(labels) if labels else None})
        leaderboard.sort(key=lambda row: (-(row["score"] if row["score"] is not None else -1), row["model"]))
        candidates = [r for r in leaderboard if not r["baseline"]]
        complete = bool(candidates) and all(r["complete"] for r in candidates)
        tied = complete and len(candidates) > 3 and candidates[2]["score"] == candidates[3]["score"]
        suggested = [r["model"] for r in candidates[:3]] if complete and not tied else []
        with self.connect() as connection:
            saved = connection.execute("SELECT models FROM item_shortlists WHERE dataset=? AND evaluator=? AND condition=?",
                                       (self.catalog.fingerprint, evaluator, condition)).fetchone()
        return {"rows": leaderboard, "complete": complete, "tie_at_cutoff": tied,
                "suggested": suggested, "selected": json.loads(saved[0]) if saved else []}

    def shortlist(self, evaluator, condition, models):
        board = self.leaderboard(evaluator, condition)
        eligible = {r["model"] for r in board["rows"] if not r["baseline"]}
        if not board["complete"]:
            raise ValueError("Finish all models in this condition before choosing your top three.")
        if not isinstance(models, list) or not all(isinstance(m, str) for m in models) or len(set(models)) != 3 or len(models) != 3 or not set(models) <= eligible:
            raise ValueError("Choose exactly three embedding models.")
        # Preserve every higher-scoring model; let the evaluator resolve boundary ties.
        chosen = [r for r in board["rows"] if r["model"] in models]
        floor = min(r["score"] for r in chosen)
        if any(r["score"] > floor and r["model"] not in models for r in board["rows"] if not r["baseline"]):
            raise ValueError("Include higher-scoring models before resolving ties.")
        with self.connect() as connection:
            connection.execute("INSERT OR REPLACE INTO item_shortlists VALUES (?,?,?,?,?)",
                               (self.catalog.fingerprint, evaluator, condition, json.dumps(models), timestamp()))

    def export(self, evaluator):
        ratings = self.ratings(evaluator)
        return {"schema": "dccon.human-eval.v2", "metric": "Mean sticker rating: good=+1, neutral=0, bad=-1",
                "question": "Does this sticker fit the conversation?",
                "dataset_sha256": self.catalog.fingerprint, "evaluator": evaluator, "exported_at": timestamp(),
                "ratings": [{"pair_key": pair, **rating, "value": VALUES[rating["label"]],
                             "negative_feedback": rating["label"] == "bad",
                             **{key: value for key, value in self.catalog.items[pair].items()
                                if key not in ("query_ids", "sticker_ids")},
                             "query_ids": sorted(self.catalog.items[pair]["query_ids"]),
                             "sticker_ids": sorted(self.catalog.items[pair]["sticker_ids"])}
                            for pair, rating in ratings.items()],
                "leaderboards": {c: self.leaderboard(evaluator, c) for c in CONDITIONS}}


def handler(evaluation):
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, data, mime="application/json; charset=utf-8", filename=None):
            body = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, dict) else data
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; object-src 'none'; frame-ancestors 'none'")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                url = urlsplit(self.path)
                params = parse_qs(url.query)
                if url.path in ("/", "/app.js", "/style.css"):
                    path = HERE / {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}[url.path]
                    return self.reply(200, path.read_bytes(), {"/": "text/html; charset=utf-8", "/app.js": "text/javascript; charset=utf-8", "/style.css": "text/css; charset=utf-8"}[url.path])
                if url.path.startswith("/image/"):
                    _, _, task, index = url.path.split("/")
                    path = evaluation.catalog.images.get((task, int(index)))
                    if path is None:
                        return self.reply(404, {"error": "Image not found"})
                    return self.reply(200, path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")
                if url.path.startswith("/api/"):
                    name = evaluator_name(params.get("evaluator", ["me"])[0])
                    if url.path == "/api/session":
                        return self.reply(200, {"token": token, "fingerprint": evaluation.catalog.fingerprint,
                                               "tasks": evaluation.catalog.public_tasks(name), "ratings": evaluation.ratings(name),
                                               "query_count": len(evaluation.catalog.queries), "system_count": len(evaluation.catalog.systems),
                                               "unique_pairs": len(evaluation.catalog.items)})
                    if url.path == "/api/leaderboard":
                        return self.reply(200, evaluation.leaderboard(name, params.get("condition", ["B"])[0]))
                    if url.path in ("/api/export.json", "/api/export.csv"):
                        data = evaluation.export(name)
                        if url.path.endswith(".json"):
                            return self.reply(200, data, filename="dccon-human-eval.json")
                        stream = io.StringIO(newline="")
                        writer = csv.writer(stream)
                        writer.writerow(["evaluator", "pair_key", "query_ids", "context", "reply", "sticker_ids",
                                         "image_sha256", "label", "value", "negative_feedback", "note", "occurrences"])
                        def safe_cell(value):
                            value = str(value)
                            return "'" + value if value[:1] in "=+-@\t\r" else value
                        for row in data["ratings"]:
                            writer.writerow([safe_cell(name), row["pair_key"], ";".join(row["query_ids"]),
                                             safe_cell(row["query"]["req"]), safe_cell(row["query"]["res"]),
                                             ";".join(row["sticker_ids"]), row["image_sha256"], row["label"],
                                             row["value"], row["negative_feedback"], safe_cell(row["note"]),
                                             json.dumps(row["occurrences"], ensure_ascii=False)])
                        return self.reply(200, stream.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", "dccon-human-eval.csv")
                self.reply(404, {"error": "Not found"})
            except (ValueError, KeyError, TypeError) as error:
                self.reply(400, {"error": str(error)})

        def do_POST(self):
            try:
                if self.headers.get("X-Eval-Token") != token or self.headers.get("Content-Type") != "application/json":
                    return self.reply(403, {"error": "Reload the evaluator and try again."})
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 65536:
                    return self.reply(400, {"error": "Invalid request size"})
                data = json.loads(self.rfile.read(length))
                name = evaluator_name(data["evaluator"])
                if self.path == "/api/rate":
                    evaluation.rate(name, data["pair"], data["label"], data.get("note", ""))
                elif self.path == "/api/shortlist":
                    evaluation.shortlist(name, data["condition"], data["models"])
                else:
                    return self.reply(404, {"error": "Not found"})
                self.reply(200, {"ok": True})
            except (ValueError, KeyError, TypeError) as error:
                self.reply(400, {"error": str(error)})

        def log_message(self, format, *args):
            if args and str(args[1]) not in ("200", "304"):
                super().log_message(format, *args)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--results", type=Path, default=ROOT / "runs/search/queries-20/results.jsonl")
    parser.add_argument("--snapshot", type=Path, default=ROOT / "datasets/strata-2026-11-30")
    parser.add_argument("--images", type=Path, default=ROOT / "data/week")
    parser.add_argument("--database", type=Path, default=ROOT / "runs/human-eval/queries-20/evaluations.sqlite3")
    args = parser.parse_args()
    catalog = Catalog(args.results, args.snapshot, args.images)
    evaluation = Evaluation(catalog, args.database)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(evaluation))
    print(f"Human evaluation: http://127.0.0.1:{server.server_port}", flush=True)
    print(f"{len(catalog.queries)} chats · {len(catalog.systems)} systems · {len(catalog.internal)} judgments", flush=True)
    print(f"Progress: {args.database.resolve()}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
