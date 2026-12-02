"""Embed the annotation snapshot's documents with the Stage 1 embedders.

    python experiments/scripts/embed.py --model kure-v1
    python experiments/scripts/embed.py --model all            # every model for this env
    python experiments/scripts/embed.py --model all --env pylate
    python experiments/scripts/embed.py --model bge-m3 --limit 200 --out runs/embeddings-smoke

Two document sets per model (plan.md Stage 1):
    examples   one vector per distinct example message; a sticker's score is the max
               over its ten examples (corpus/sticker rows list their example indices)
    reaction   one vector per sticker: sender intent, suitable contexts, tone, emotions

Output, under runs/embeddings/<snapshot>/:
    corpus/stickers.jsonl      id, package_id, split, reaction text, example indices
    corpus/examples.json       distinct example texts, in vector order
    <model>/examples.npy       float16, L2-normalized, row i == examples.json[i]
    <model>/reaction.npy       float16, L2-normalized, row i == stickers.jsonl line i
    <model>/meta.json          settings, timings, sizes
Late-interaction models (KURE-v2) save <set>.npy as all token vectors stacked and
<set>.offsets.npy with len+1 row offsets: document i is rows offsets[i]:offsets[i+1].
"""
import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "experiments" / "configs"


def reaction_text(row):
    usage = row["usage"]
    return "\n".join([
        f"의도: {usage['sender_intent']}",
        f"상황: {'; '.join(usage['suitable_contexts'])}",
        f"톤: {', '.join(usage['tone'])}",
        f"감정: {', '.join(row['kote_emotions'])}",
    ])


def assign_splits(rows, fractions, seed):
    """Package-level split. Packages sharing a byte-identical image stay together."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by_hash = {}
    for row in rows:
        first = by_hash.setdefault(row["image_sha256"], row["package_id"])
        parent[find(row["package_id"])] = find(first)
    groups = {}
    for row in rows:
        groups.setdefault(find(row["package_id"]), set()).add(row["package_id"])
    order = sorted(groups)
    random.Random(seed).shuffle(order)
    total = len({row["package_id"] for row in rows})
    split_of, seen, names = {}, 0, list(fractions)
    for group in order:
        position, bound = seen / total, 0.0
        for name in names:
            bound += fractions[name]
            if position < bound or name == names[-1]:
                break
        for package in groups[group]:
            split_of[package] = name
        seen += len(groups[group])
    return split_of


def build_corpus(snapshot, common, limit):
    with (snapshot / "annotations.jsonl").open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    split = common["data"]["split"]
    split_of = assign_splits(rows, {k: split[k] for k in ("train", "dev", "test")}, common["seed"])
    rows = rows[:limit] if limit else rows
    index_of, stickers = {}, []
    for row in rows:
        stickers.append({
            "id": row["id"], "package_id": row["package_id"], "sticker_id": row["sticker_id"],
            "image_sha256": row["image_sha256"], "split": split_of[row["package_id"]],
            "reaction": reaction_text(row),
            "examples": [index_of.setdefault(text, len(index_of)) for text in row["examples"]],
        })
    return stickers, list(index_of)


def write_corpus(directory, stickers, examples):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "stickers.jsonl").open("w", encoding="utf-8") as stream:
        for sticker in stickers:
            stream.write(json.dumps(sticker, ensure_ascii=False) + "\n")
    (directory / "examples.json").write_text(json.dumps(examples, ensure_ascii=False), encoding="utf-8")


def load_single_vector(config, common, device):
    import torch
    from sentence_transformers import SentenceTransformer

    dtype = getattr(torch, config.get("dtype", common["encoding"]["dtype"]))
    tokenizer_kwargs = {"padding_side": config["padding_side"]} if "padding_side" in config else {}
    model = SentenceTransformer(
        config["hub_id"], device=device, trust_remote_code=config.get("trust_remote_code", False),
        model_kwargs={"torch_dtype": dtype}, tokenizer_kwargs=tokenizer_kwargs)
    model.max_seq_length = config.get("max_tokens", common["encoding"]["max_tokens"])
    # The repo's own pooling config is used; flag it if it disagrees with embedders.yaml.
    pooling = next((m.pooling_mode for m in model if hasattr(m, "pooling_mode")), None)
    assert next(model.parameters()).dtype == dtype, "model did not load in the requested dtype"
    expected = {"last_token": "lasttoken"}.get(config["pooling"], config["pooling"])
    if pooling != expected:
        print(f"[warn] pooling is {pooling!r}, embedders.yaml says {config['pooling']!r}")

    def encode(texts, query_task=None):
        # prompt= is passed explicitly so a repo default prompt can never be applied.
        prefix = config["doc_prefix"] if query_task is None else config["query_prefix"].replace("{task}", query_task)
        vectors = model.encode(texts, prompt=prefix, normalize_embeddings=True,
                               batch_size=common["encoding"]["batch_size"], show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32), None

    return encode, pooling


def load_late_interaction(config, common, device):
    from pylate import models

    model = models.ColBERT(config["hub_id"], device=device)

    def encode(texts, query_task=None):
        vectors = model.encode(texts, is_query=query_task is not None, show_progress_bar=False,
                               batch_size=common["encoding"]["batch_size"])
        offsets = np.cumsum([0] + [len(v) for v in vectors])
        return np.concatenate([np.asarray(v, dtype=np.float32) for v in vectors]), offsets

    return encode, "late_interaction"


def check(vectors, offsets):
    assert np.isfinite(vectors).all(), "non-finite values"
    norms = np.linalg.norm(vectors[:2000], axis=1)
    assert np.allclose(norms, 1, atol=1e-2), f"not L2-normalized: {norms.min()}..{norms.max()}"
    if offsets is None:
        sample = vectors[:500]
        assert ((sample @ sample.T).argmax(1) == np.arange(len(sample))).mean() > 0.9, \
            "vectors are not distinct: nearest neighbour is rarely itself"


def embed_model(name, config, common, sets, out, device):
    import torch

    loader = load_late_interaction if config.get("kind") == "late_interaction" else load_single_vector
    started = time.perf_counter()
    encode, pooling = loader(config, common, device)
    meta = {"model": name, "hub_id": config["hub_id"], "doc_prefix": config["doc_prefix"],
            "pooling": pooling, "dtype": config.get("dtype", common["encoding"]["dtype"]),
            "max_tokens": config.get("max_tokens", common["encoding"]["max_tokens"]),
            "load_seconds": round(time.perf_counter() - started, 2), "sets": {}}
    directory = out / name
    directory.mkdir(parents=True, exist_ok=True)
    for set_name, texts in sets.items():
        if device == "cuda":
            torch.cuda.reset_peak_memory_stats()
        started = time.perf_counter()
        vectors, offsets = encode(texts)
        seconds = time.perf_counter() - started
        check(vectors, offsets)
        np.save(directory / f"{set_name}.npy", vectors.astype(np.float16))
        if offsets is not None:
            np.save(directory / f"{set_name}.offsets.npy", offsets)
        meta["sets"][set_name] = {
            "documents": len(texts), "vectors": int(vectors.shape[0]), "dim": int(vectors.shape[1]),
            "encode_seconds": round(seconds, 2), "docs_per_second": round(len(texts) / seconds, 1),
            "bytes": (directory / f"{set_name}.npy").stat().st_size,
            "peak_vram_mb": round(torch.cuda.max_memory_allocated() / 2**20) if device == "cuda" else None,
        }
        print(f"[ok] {name} {set_name}: {vectors.shape} in {seconds:.1f}s")
    (directory / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    del encode
    if device == "cuda":
        torch.cuda.empty_cache()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, help="name in embedders.yaml, or 'all'")
    parser.add_argument("--env", default="main", choices=["main", "pylate"], help="which models 'all' selects")
    parser.add_argument("--snapshot", type=Path, default=ROOT / "datasets" / "strata-2026-11-30")
    parser.add_argument("--out", type=Path, default=ROOT / "runs" / "embeddings")
    parser.add_argument("--limit", type=int, help="first N stickers only (smoke test)")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--force", action="store_true", help="re-embed models that already have meta.json")
    args = parser.parse_args()

    common = yaml.safe_load((CONFIGS / "common.yaml").read_text(encoding="utf-8"))
    models = yaml.safe_load((CONFIGS / "embedders.yaml").read_text(encoding="utf-8"))["models"]
    if args.model == "all":
        names = [n for n, c in models.items() if c.get("kind") != "bm25" and c["env"] == args.env]
    else:
        names = [args.model]

    out = args.out / args.snapshot.name
    stickers, examples = build_corpus(args.snapshot, common, args.limit)
    write_corpus(out / "corpus", stickers, examples)
    sets = {"examples": examples, "reaction": [s["reaction"] for s in stickers]}
    print(f"{len(stickers)} stickers, {len(examples)} distinct examples -> {out}")

    failed = []
    for name in names:
        if (out / name / "meta.json").exists() and not args.force:
            print(f"[skip] {name} (already embedded)")
            continue
        try:
            embed_model(name, models[name], common, sets, out, args.device)
        except Exception as error:  # keep going so one bad model does not cost the whole run
            failed.append(name)
            print(f"[fail] {name}: {type(error).__name__}: {error}")
    if failed:
        raise SystemExit(f"failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
