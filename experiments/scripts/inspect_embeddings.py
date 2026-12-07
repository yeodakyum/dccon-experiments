"""Load Stage 1 arrays without model weights and match their rows to DCCONs.

    python experiments/scripts/inspect_embeddings.py

Writes matched-stickers.jsonl, matched-search.jsonl and audit.json under
runs/inspection/<snapshot>/. Arrays are read-only memory maps; NumPy is the
only nonstandard dependency. KURE-v2 documents use token offsets, not row IDs.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reaction_text(row):
    usage = row["usage"]
    return "\n".join([
        f"의도: {usage['sender_intent']}",
        f"상황: {'; '.join(usage['suitable_contexts'])}",
        f"톤: {', '.join(usage['tone'])}",
        f"감정: {', '.join(row['kote_emotions'])}",
    ])


class EmbeddingDataset:
    """ID-based annotation join preserving the corpus's actual vector order."""

    def __init__(self, directory, snapshot):
        self.directory = Path(directory)
        self.stickers = read_jsonl(self.directory / "corpus/stickers.jsonl")
        self.examples = json.loads((self.directory / "corpus/examples.json").read_text(encoding="utf-8"))
        annotations = read_jsonl(Path(snapshot) / "annotations.jsonl")
        self.annotations = {r["id"]: r for r in annotations}
        self.index = {r["id"]: i for i, r in enumerate(self.stickers)}
        require(len(self.annotations) == len(annotations), "Duplicate annotation IDs")
        require(len(self.index) == len(self.stickers), "Duplicate corpus IDs")
        require(set(self.index) <= self.annotations.keys(), "Corpus IDs absent from annotations")
        for row in self.stickers:
            annotation = self.annotations[row["id"]]
            for key in ("package_id", "sticker_id", "image_sha256"):
                require(row[key] == annotation[key], f"{row['id']}: {key} mismatch")
            require(row["id"] == f"{row['package_id']}-{row['sticker_id']}", "Invalid composite ID")
            require(all(type(i) is int and 0 <= i < len(self.examples) for i in row["examples"]),
                    f"{row['id']}: invalid example indices")
            require([self.examples[i] for i in row["examples"]] == annotation["examples"],
                    f"{row['id']}: example text/order mismatch")
            require(row["reaction"] == reaction_text(annotation), f"{row['id']}: reaction mismatch")

    def arrays(self, model, set_name):
        require(set_name in ("examples", "reaction"), "Unknown document set")
        require(model in self.models, "Unknown model")
        directory = self.directory / model
        vectors = np.load(directory / f"{set_name}.npy", mmap_mode="r", allow_pickle=False)
        path = directory / f"{set_name}.offsets.npy"
        offsets = np.load(path, mmap_mode="r", allow_pickle=False) if path.exists() else None
        return vectors, offsets

    @property
    def models(self):
        return sorted(p.parent.name for p in self.directory.glob("*/meta.json"))

    def sticker_vectors(self, model, sticker_id, set_name="reaction"):
        """Return one array per document (one row for dense; many for KURE-v2)."""
        index = self.index[sticker_id]
        ids = [index] if set_name == "reaction" else self.stickers[index]["examples"]
        vectors, offsets = self.arrays(model, set_name)
        return [vectors[i:i + 1] if offsets is None else vectors[offsets[i]:offsets[i + 1]] for i in ids]


def inspect(dataset, snapshot, source, search, out):
    out.mkdir(parents=True, exist_ok=True)
    packages = {r["package_id"]: r for r in read_jsonl(snapshot / "packages.jsonl")}
    source_rows = read_jsonl(source / "stickers.jsonl") if (source / "stickers.jsonl").exists() else []
    sources = {f"{r['package_id']}-{r['sticker_id']}": r for r in source_rows}
    failures, warnings, matched = [], [], []
    package_splits, hash_splits = defaultdict(set), defaultdict(set)
    image_counts = Counter()
    for index, row in enumerate(dataset.stickers):
        annotation = dataset.annotations[row["id"]]
        require(row["package_id"] in packages, f"{row['id']}: no package metadata")
        if source_rows:
            original = sources.get(row["id"])
            require(original is not None, f"{row['id']}: absent from crawler manifest")
            require(original["image_status"] == "ok", f"{row['id']}: unsuccessful source image")
            require(original["sha256"] == row["image_sha256"], f"{row['id']}: source hash mismatch")
            require(original["image_path"] == annotation["image_path"], f"{row['id']}: source path mismatch")
        candidates = [source / annotation["image_path"], search / "share" / annotation["image_path"]]
        present = [path for path in candidates if path.is_file()]
        for path in present:
            require(hashlib.sha256(path.read_bytes()).hexdigest() == row["image_sha256"],
                    f"{row['id']}: local image hash mismatch at {path}")
        image_counts["local" if present else "remote_only"] += 1
        package_splits[row["package_id"]].add(row["split"])
        hash_splits[row["image_sha256"]].add(row["split"])
        matched.append({
            "reaction_row": index, **row,
            "example_texts": [dataset.examples[i] for i in row["examples"]],
            "package_title": packages[row["package_id"]]["title"], "title": annotation["title"],
            "image_path": annotation["image_path"], "image_url": annotation["image_url"],
            "local_image_path": str(present[0].resolve()) if present else None,
            "image_text": annotation["image_text"], "usage": annotation["usage"],
            "kote_emotions": annotation["kote_emotions"], "review_status": annotation["review_status"],
        })
    require(not any(len(v) > 1 for v in package_splits.values()), "Package leakage across splits")
    require(not any(len(v) > 1 for v in hash_splits.values()), "Identical image leakage across splits")
    used = Counter(i for row in dataset.stickers for i in row["examples"])
    require(set(used) == set(range(len(dataset.examples))), "Unused example rows")
    example_splits = defaultdict(set)
    for row in dataset.stickers:
        for index in row["examples"]:
            example_splits[index].add(row["split"])
    cross_split_examples = sum(len(splits) > 1 for splits in example_splits.values())
    checksum_file = snapshot / "checksums.sha256"
    checksum_count = 0
    if checksum_file.exists():
        for line in checksum_file.read_text(encoding="utf-8").splitlines():
            digest, name = line.split(maxsplit=1)
            target = (snapshot / name.lstrip("*")).resolve()
            require(target.is_relative_to(snapshot.resolve()), "Checksum path outside snapshot")
            require(hashlib.sha256(target.read_bytes()).hexdigest() == digest, f"Snapshot checksum mismatch: {name}")
            checksum_count += 1
    models = {}
    for model in dataset.models:
        meta = json.loads((dataset.directory / model / "meta.json").read_text(encoding="utf-8"))
        stats = {}
        for set_name in ("examples", "reaction"):
            vectors, offsets = dataset.arrays(model, set_name)
            expected = len(dataset.examples) if set_name == "examples" else len(dataset.stickers)
            recorded = meta["sets"][set_name]
            require(vectors.dtype == np.float16 and vectors.ndim == 2, f"{model}: invalid array")
            require(vectors.shape == (recorded["vectors"], recorded["dim"]), f"{model}: metadata shape mismatch")
            require(recorded["documents"] == expected, f"{model}: document count mismatch")
            require((dataset.directory / model / f"{set_name}.npy").stat().st_size == recorded["bytes"],
                    f"{model}: file size mismatch")
            require((offsets is not None) == (meta["pooling"] == "late_interaction"), f"{model}: offset layout mismatch")
            if offsets is None:
                require(len(vectors) == expected, f"{model}: row count mismatch")
            else:
                require(offsets.dtype.kind in "iu" and offsets.shape == (expected + 1,), f"{model}: invalid offsets")
                require(offsets[0] == 0 and offsets[-1] == len(vectors) and (np.diff(offsets) > 0).all(),
                        f"{model}: invalid token boundaries")
            low, high = float("inf"), 0.0
            for start in range(0, len(vectors), 4096):
                block = vectors[start:start + 4096].astype(np.float32)
                require(np.isfinite(block).all(), f"{model}: nonfinite values")
                norms = np.linalg.norm(block, axis=1)
                low, high = min(low, float(norms.min())), max(high, float(norms.max()))
            require(low >= 0.99 and high <= 1.01, f"{model}: vectors not normalized: {low}..{high}")
            stats[set_name] = {"shape": list(vectors.shape), "dtype": str(vectors.dtype),
                               "documents": expected, "norm_range": [low, high],
                               "token_offsets": offsets is not None}
        recorded_path = ROOT / "experiments/results/embeddings" / snapshot.name / f"{model}.json"
        stats["repository_metadata_matches"] = (json.loads(recorded_path.read_text(encoding="utf-8")) == meta
                                                if recorded_path.exists() else None)
        if stats["repository_metadata_matches"] is False:
            warnings.append(f"{model}: archive metadata differs from repository")
        models[model] = stats
        print(f"Validated {model}", flush=True)

    lookup = {r["id"]: r for r in matched}
    result_path = search / "results.jsonl"
    results = read_jsonl(result_path) if result_path.exists() else []
    keys, queries, systems, ranked = set(), {}, Counter(), []
    by_query = defaultdict(dict)
    for result in results:
        query = result["query"]
        key = (result["model"], result["condition"], query["id"])
        require(key not in keys, f"Duplicate search result: {key}")
        keys.add(key)
        require(query["id"] not in queries or queries[query["id"]] == query, "Inconsistent query text")
        queries[query["id"]] = query
        systems[f"{result['model']}/{result['condition']}"] += 1
        top = result["top"]
        require(len(top) == 5 and len({r["id"] for r in top}) == 5, f"Invalid top five: {key}")
        require(all(r["id"] in lookup for r in top), f"Unmatched search sticker: {key}")
        require(all(np.isfinite(r["score"]) for r in top), f"Invalid search score: {key}")
        require(all(a["score"] >= b["score"] for a, b in zip(top, top[1:])), f"Unsorted results: {key}")
        by_query[(result["model"], query["id"])][result["condition"]] = [r["id"] for r in top]
        ranked.append({**result, "top": [{**lookup[r["id"]], "score": r["score"]} for r in top]})
    context_changes = {}
    for model in dataset.models:
        pairs = [v for (name, _), v in by_query.items() if name == model and "A" in v and "B" in v]
        context_changes[model] = {"queries": len(pairs),
                                  "top1_changed": sum(v["A"][0] != v["B"][0] for v in pairs),
                                  "top5_order_changed": sum(v["A"] != v["B"] for v in pairs)}
    expected_systems = {f"{m}/{c}" for m in dataset.models for c in "ABC"} | {"bm25/A"}
    if results and (set(systems) != expected_systems or any(n != len(queries) for n in systems.values())):
        warnings.append("Search grid incomplete or contains unexpected systems")
    if image_counts["remote_only"]:
        warnings.append(f"{image_counts['remote_only']} stickers have no local image; use image_url")
    if (source / "summary.json").exists():
        source_summary = json.loads((source / "summary.json").read_text(encoding="utf-8"))
        if not source_summary["complete"]:
            warnings.append("Crawler summary has complete=false; this audit checks the annotated subset")
    else:
        source_summary = None
    if cross_split_examples:
        warnings.append(f"{cross_split_examples} synthetic example texts occur across splits; these are not independent held-out queries")
    warnings.extend([
        "Annotations are unreviewed synthetic data; no relevance labels or Recall/MRR supplied",
        "Context rank changes measure sensitivity, not recommendation correctness",
        "Query vectors and model revision hashes are absent; search scores cannot be independently reproduced from this archive alone",
    ])
    if "embeddinggemma-300m" not in dataset.models:
        warnings.append("embeddinggemma-300m is absent; the supplied embed-main.log reports missing offline weights")
    report = {"snapshot": snapshot.name, "stickers": len(matched), "packages": len(package_splits),
              "unique_image_hashes": len(hash_splits), "example_occurrences": sum(used.values()),
              "distinct_examples": len(dataset.examples), "shared_example_texts": sum(n > 1 for n in used.values()),
              "example_texts_shared_across_splits": cross_split_examples,
              "snapshot_checksums_verified": checksum_count,
              "annotation_ids_not_embedded": sorted(dataset.annotations.keys() - dataset.index.keys()),
              "splits": {name: {"stickers": sum(r["split"] == name for r in matched),
                                  "packages": sum(name in s for s in package_splits.values())}
                         for name in sorted({r["split"] for r in matched})},
              "package_split_leaks": 0, "image_hash_split_leaks": 0,
              "local_images": dict(image_counts), "source_manifest_rows": len(source_rows),
              "source_summary": source_summary, "models": models,
              "search": {"rows": len(results), "queries": len(queries), "systems": dict(systems),
                         "unique_retrieved_stickers": len({r["id"] for row in results for r in row["top"]}),
                         "context_changes_A_vs_B": context_changes},
              "warnings": warnings, "failures": failures}
    for name, rows in (("matched-stickers.jsonl", matched), ("matched-search.jsonl", ranked),
                       ("queries.jsonl", list(queries.values()))):
        (out / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (out / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Matched {len(matched)} stickers and {len(results)} search rows -> {out}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", type=Path, default=ROOT / "datasets/strata-2026-11-30")
    parser.add_argument("--embeddings", type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / "data/week")
    parser.add_argument("--search", type=Path, default=ROOT / "runs/search/queries-20")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    dataset = EmbeddingDataset(args.embeddings or ROOT / "runs/embeddings" / args.snapshot.name, args.snapshot)
    inspect(dataset, args.snapshot, args.source, args.search,
            args.out or ROOT / "runs/inspection" / args.snapshot.name)


if __name__ == "__main__":
    main()
