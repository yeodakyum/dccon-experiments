"""Search the Stage 1 embeddings with real chat turns and show each model's top stickers.

    python experiments/scripts/search.py --sample 20                 # write data/kakao/queries-20.jsonl
    python experiments/scripts/search.py --model all                 # server, main image
    python experiments/scripts/search.py --model all --env pylate    # server, pylate image
    python experiments/scripts/search.py --report                    # Mac: runs/search/<name>/report.html

Queries come from data/kakao/KakaoData.csv (req = the other person's message, res = my
reply; https://github.com/Ludobico/KakaoChatData, not redistributed here). Conditions:
    A  reply only            -> examples index (sticker score = max over its examples)
    B  context + reply       -> examples index
    C  context + reply       -> reaction index
Each run appends one JSON line per (model, condition, query) to results.jsonl.
"""
import argparse
import csv
import html
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "experiments" / "configs"
TOP_K = 5
CONDITIONS = {"A": ("reply", "examples"), "B": ("dialogue", "examples"), "C": ("dialogue", "reaction")}


def sample_queries(source, count, seed):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    # ponytail: plain seeded sample of short single-message replies; stratify by
    # reaction type once the judge shows which kinds of replies suit a sticker.
    pool = [(i, r) for i, r in enumerate(rows) if 2 <= len(r["res"]) <= 40 and "/" not in r["res"]]
    picked = sorted(random.Random(seed).sample(pool, count))
    return [{"id": f"kakao-{i}", "req": r["req"], "res": r["res"]} for i, r in picked]


def query_text(query, form):
    return query["res"] if form == "reply" else f"상대: {query['req']}\n나: {query['res']}"


def char_bigrams(text):
    text = "".join(text.split())
    return [text[i:i + 2] for i in range(max(len(text) - 1, 1))]


def top_stickers(scores, stickers):
    order = scores.argsort()[::-1][:TOP_K]
    return [{"id": stickers[i]["id"], "score": round(float(scores[i]), 4)} for i in order]


def search_model(name, config, common, corpus, queries, stickers, device):
    import numpy as np

    import embed  # same directory: model loaders (needs numpy, so not imported on the Mac)

    example_ids = np.array([s["examples"] for s in stickers])
    task = common["retrieval_tasks"]["dialogue"]
    if config.get("kind") == "bm25":
        import bm25s

        retriever = bm25s.BM25()
        documents = [[g for i in s["examples"] for g in char_bigrams(corpus["examples"][i])] for s in stickers]
        retriever.index(documents, show_progress=False)
        for query in queries:  # keyword baseline: reply text against each sticker's ten examples
            scores = retriever.get_scores(char_bigrams(query["res"]))
            yield "A", query, top_stickers(scores, stickers)
        return

    late = config.get("kind") == "late_interaction"
    encode, _ = (embed.load_late_interaction if late else embed.load_single_vector)(config, common, device)
    for condition, (form, set_name) in CONDITIONS.items():
        documents = np.load(corpus["dir"] / name / f"{set_name}.npy").astype(np.float32)
        vectors, offsets = encode([query_text(q, form) for q in queries], query_task=task)
        if late:
            starts = np.load(corpus["dir"] / name / f"{set_name}.offsets.npy")[:-1]
            # MaxSim: best document token per query token, summed over query tokens.
            per_document = np.stack([
                np.maximum.reduceat(vectors[offsets[i]:offsets[i + 1]] @ documents.T, starts, axis=1).sum(0)
                for i in range(len(queries))])
        else:
            per_document = vectors @ documents.T
        per_sticker = per_document[:, example_ids].max(-1) if set_name == "examples" else per_document
        for query, scores in zip(queries, per_sticker):
            yield condition, query, top_stickers(scores, stickers)


def write_report(run, snapshot):
    with (snapshot / "annotations.jsonl").open(encoding="utf-8") as stream:
        info = {r["id"]: r for r in map(json.loads, stream)}
    results = {}
    for line in (run / "results.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        results.setdefault(row["query"]["id"], {"query": row["query"], "systems": {}})["systems"][
            (row["model"], row["condition"])] = row["top"]  # a rerun of a model replaces its rows
    images = Path("../../../data/week")  # report lives in runs/search/<name>/
    parts = ["<!doctype html><meta charset=utf-8><title>Sticker search check</title><style>"
             "body{font:14px system-ui;margin:16px}table{border-collapse:collapse}td,th{border:1px solid #ccc;"
             "padding:4px;text-align:left;vertical-align:top}img{width:72px;height:72px;object-fit:contain}"
             "h2{margin-top:32px;white-space:pre-wrap}</style>"
             "<p>A: reply → examples · B: context + reply → examples · C: context + reply → reaction</p>"]
    for entry in results.values():
        query = entry["query"]
        parts.append(f"<h2>상대: {html.escape(query['req'])}\n나: {html.escape(query['res'])}</h2><table>")
        for (model, condition), top in sorted(entry["systems"].items()):
            cells = "".join(
                f"<td><img loading=lazy src='{images / info[t['id']]['image_path']}' "
                f"title='{html.escape(info[t['id']]['usage']['sender_intent'])}'><br>{t['score']}</td>" for t in top)
            parts.append(f"<tr><th>{model}</th><th>{condition}</th>{cells}</tr>")
        parts.append("</table>")
    (run / "report.html").write_text("\n".join(parts), encoding="utf-8")
    print(f"{len(results)} queries -> {run / 'report.html'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sample", type=int, help="sample N queries from the chat CSV and exit")
    parser.add_argument("--report", action="store_true", help="build report.html from results.jsonl and exit")
    parser.add_argument("--model", help="name in embedders.yaml, or 'all'")
    parser.add_argument("--env", default="main", choices=["main", "pylate"])
    parser.add_argument("--queries", type=Path, default=ROOT / "data" / "kakao" / "queries-20.jsonl")
    parser.add_argument("--snapshot", type=Path, default=ROOT / "datasets" / "strata-2026-11-30")
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()

    import yaml
    common = yaml.safe_load((CONFIGS / "common.yaml").read_text(encoding="utf-8"))
    run = ROOT / "runs" / "search" / args.queries.stem
    if args.sample:
        target = args.queries.with_name(f"queries-{args.sample}.jsonl")
        queries = sample_queries(args.queries.with_name("KakaoData.csv"), args.sample, common["seed"])
        target.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in queries), encoding="utf-8")
        return print(f"{len(queries)} queries -> {target}")
    if args.report:
        return write_report(run, args.snapshot)

    models = yaml.safe_load((CONFIGS / "embedders.yaml").read_text(encoding="utf-8"))["models"]
    names = [n for n, c in models.items() if c["env"] == args.env] if args.model == "all" else [args.model]
    directory = ROOT / "runs" / "embeddings" / args.snapshot.name
    stickers = [json.loads(line) for line in (directory / "corpus" / "stickers.jsonl").open(encoding="utf-8")]
    corpus = {"dir": directory, "examples": json.loads((directory / "corpus" / "examples.json").read_text(encoding="utf-8"))}
    queries = [json.loads(line) for line in args.queries.open(encoding="utf-8")]
    run.mkdir(parents=True, exist_ok=True)
    with (run / "results.jsonl").open("a", encoding="utf-8") as out:
        for name in names:
            if models[name].get("kind") != "bm25" and not (directory / name / "meta.json").exists():
                print(f"[skip] {name} (no embeddings)")
                continue
            count = 0
            for condition, query, top in search_model(name, models[name], common, corpus, queries, stickers, args.device):
                out.write(json.dumps({"model": name, "condition": condition, "query": query, "top": top},
                                     ensure_ascii=False) + "\n")
                count += 1
            print(f"[ok] {name}: {count} result rows")


if __name__ == "__main__":
    main()
