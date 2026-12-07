"""Compare full-corpus query vectors with the original 20-query B results.

This is a compatibility/regression check, not a new relevance evaluation.
"""
import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "runs/kakao-embeddings/full")
    args = parser.parse_args()
    base = args.out
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    corpus = rows(base / "corpus/queries.jsonl")
    source_rows = {q["id"]: i for i, q in enumerate(corpus)}
    mapping = np.load(base / "corpus/dialogue.rows.npy", allow_pickle=False)
    documents = ROOT / "runs/embeddings/strata-2026-11-30"
    stickers = rows(documents / "corpus/stickers.jsonl")
    example_rows = np.asarray([row["examples"] for row in stickers], dtype=np.int64)
    original = rows(ROOT / "runs/search/queries-20/results.jsonl")
    report = {"condition": "B", "purpose": "numerical compatibility with original retrieval, not relevance accuracy", "models": {}}
    for model in manifest["selected_models"]:
        if not (base / model / "meta.json").exists():
            continue
        expected = [r for r in original if r["model"] == model and r["condition"] == "B"]
        indices = []
        for record in expected:
            row = source_rows[record["query"]["id"]]
            assert all(corpus[row][key] == record["query"][key] for key in ("req", "res"))
            indices.append(mapping[row])
        vectors = np.load(base / model / "vectors.npy", mmap_mode="r", allow_pickle=False)
        queries = vectors[np.array(indices)].astype(np.float32)
        docs = np.load(documents / model / "examples.npy", mmap_mode="r", allow_pickle=False).astype(np.float32)
        scores = (queries @ docs.T)[:, example_rows].max(-1)
        predicted = [[stickers[i]["id"] for i in row.argsort()[::-1][:5]] for row in scores]
        previous = [[item["id"] for item in r["top"]] for r in expected]
        lookup = {row["id"]: i for i, row in enumerate(stickers)}
        deltas = [abs(float(scores[j, lookup[item["id"]]]) - item["score"])
                  for j, record in enumerate(expected) for item in record["top"]]
        report["models"][model] = {"queries": len(expected),
                                   "same_top1": sum(a[0] == b[0] for a, b in zip(predicted, previous)),
                                   "same_top5_order": sum(a == b for a, b in zip(predicted, previous)),
                                   "top5_overlap_fraction": sum(len(set(a) & set(b)) for a, b in zip(predicted, previous)) / (5 * len(expected)),
                                   "max_score_difference_on_original_top5": max(deltas),
                                   "changed_top1_cases": [
                                       {"query_id": expected[i]["query"]["id"], "old_top1": old[0],
                                        "new_top1": new[0],
                                        "old_top1_top2_score_margin": expected[i]["top"][0]["score"] - expected[i]["top"][1]["score"]}
                                       for i, (new, old) in enumerate(zip(predicted, previous)) if new[0] != old[0]]}
        print(model, json.dumps(report["models"][model]), flush=True)
        del docs
    (base / "retrieval-regression.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
