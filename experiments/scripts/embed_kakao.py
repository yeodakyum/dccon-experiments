"""Encode the full Kakao corpus as queries with the human-selected embedders.

    .venv/Scripts/python.exe experiments/scripts/embed_kakao.py

No source rows are filtered. Identical query texts are encoded once. Output:
    corpus/queries.jsonl       original CSV order and kakao-<row> IDs
    corpus/texts.json          unique texts in vector order (reply then dialogue)
    corpus/reply.rows.npy      CSV row -> vector row for reply-only queries
    corpus/dialogue.rows.npy   CSV row -> vector row for context+reply queries
    <model>/vectors.npy        normalized float16, [unique texts, dimension]
    <model>/meta.json          pinned model revision, prefixes, checks and timing

For a model, vectors[corpus/dialogue.rows.npy] returns one query vector per CSV
row. These query vectors search the existing sticker-document vectors; they
are not new sticker annotations. Completed chunks are resumable. Input/config
changes require a fresh output directory, never replacement of the old corpus.
"""
import argparse
import csv
from datetime import datetime, timezone
import gc
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import time

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path, value):
    temporary = path.with_suffix(path.suffix + ".writing")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def digest_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_corpus(source, limit=None):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"req", "res"} <= set(reader.fieldnames or []):
            raise ValueError("CSV must contain req and res columns")
        queries = [{"id": f"kakao-{i}", "source_row": i, "req": row["req"], "res": row["res"]}
                   for i, row in enumerate(reader)]
    if any(not isinstance(q[field], str) for q in queries for field in ("req", "res")):
        raise ValueError("Missing req/res value; inspect the source instead of silently filtering it")
    if limit:
        queries = queries[:limit]
    if not queries:
        raise ValueError("Empty source")
    index, mappings = {}, {}
    for form in ("reply", "dialogue"):
        texts = [q["res"] if form == "reply" else f"상대: {q['req']}\n나: {q['res']}" for q in queries]
        mappings[form] = np.array([index.setdefault(text, len(index)) for text in texts], dtype=np.int64)
    return queries, list(index), mappings


def validate_vectors(vectors, dim):
    if vectors.ndim != 2 or vectors.shape[1] != dim or not np.isfinite(vectors).all():
        raise ValueError("Invalid vector shape or nonfinite values")
    norms = np.linalg.norm(vectors.astype(np.float32), axis=1)
    if not np.allclose(norms, 1, atol=0.01):
        raise ValueError(f"Non-normalized vectors: {norms.min()}..{norms.max()}")
    return float(norms.min()), float(norms.max())


def prepare_corpus(out, source, selection, configs, common, limit):
    queries, texts, mappings = build_corpus(source, limit)
    provenance = source.with_name("source.json")
    manifest = {"schema": "dccon.kakao-query-embeddings.v1", "source_sha256": digest_file(source),
                "source": json.loads(provenance.read_text(encoding="utf-8")) if provenance.exists() else None,
                "selected_models": selection["models"], "selection_sha256": hashlib.sha256(
                    json.dumps(selection, sort_keys=True).encode()).hexdigest(),
                "rows": len(queries), "unique_texts": len(texts), "limit": limit,
                "empty_reply_rows": sum(not query["res"] for query in queries),
                "slash_delimited_rows": sum("/" in query["req"] or "/" in query["res"] for query in queries),
                "model_configs": {name: configs[name] for name in selection["models"]},
                "query_task": common["retrieval_tasks"]["dialogue"],
                "max_tokens": common["encoding"]["max_tokens"], "normalization": "l2", "storage_dtype": "float16"}
    fingerprint = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    manifest["fingerprint"] = fingerprint
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    if manifest_path.exists():
        if json.loads(manifest_path.read_text(encoding="utf-8")) != manifest:
            raise ValueError("Output belongs to different inputs/configuration. Use a new --out directory.")
    else:
        atomic_json(manifest_path, manifest)
    corpus = out / "corpus"
    corpus.mkdir(exist_ok=True)
    payloads = {"queries.jsonl": "".join(json.dumps(q, ensure_ascii=False) + "\n" for q in queries),
                "texts.json": json.dumps(texts, ensure_ascii=False)}
    for name, payload in payloads.items():
        target = corpus / name
        if target.exists():
            if target.read_text(encoding="utf-8") != payload:
                raise ValueError(f"Existing corpus differs: {target}")
        else:
            temporary = target.with_suffix(target.suffix + ".writing")
            temporary.write_text(payload, encoding="utf-8")
            temporary.replace(target)
    for form, mapping in mappings.items():
        target = corpus / f"{form}.rows.npy"
        if target.exists():
            if not np.array_equal(np.load(target, allow_pickle=False), mapping):
                raise ValueError(f"Existing row mapping differs: {target}")
        else:
            with target.with_suffix(".writing").open("wb") as stream:
                np.save(stream, mapping)
            target.with_suffix(".writing").replace(target)
    return manifest, texts


def encode_model(name, config, manifest, texts, out, batch_size, chunk_size, device):
    import torch
    from huggingface_hub import HfApi
    from sentence_transformers import SentenceTransformer

    directory = out / name
    directory.mkdir(exist_ok=True)
    meta_path, progress_path = directory / "meta.json", directory / "progress.json"
    prefix = config["query_prefix"].replace("{task}", manifest["query_task"])
    signature = {"corpus_fingerprint": manifest["fingerprint"], "hub_id": config["hub_id"],
                 "query_prefix": prefix, "dim": config["dim"], "dtype": "float16",
                 "max_tokens": config.get("max_tokens", manifest["max_tokens"]), "device": device}
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta["signature"] != signature or digest_file(directory / "vectors.npy") != meta["vectors_sha256"]:
            raise ValueError(f"{name}: completed output/configuration mismatch")
        print(f"[skip] {name}: verified completed vectors", flush=True)
        return meta
    if progress_path.exists():
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
        if progress["signature"] != signature:
            raise ValueError(f"{name}: checkpoint configuration mismatch")
    else:
        revision = HfApi().model_info(config["hub_id"]).sha
        progress = {"signature": signature, "revision": revision, "started_at": now(),
                    "next_row": 0, "encode_seconds": 0.0, "over_max_tokens": 0}
        atomic_json(progress_path, progress)
    print(f"[load] {name} at {progress['revision']}", flush=True)
    model = SentenceTransformer(config["hub_id"], revision=progress["revision"], device=device,
                                trust_remote_code=False, model_kwargs={"torch_dtype": torch.float16},
                                tokenizer_kwargs={"padding_side": config["padding_side"]} if "padding_side" in config else {})
    model.max_seq_length = signature["max_tokens"]
    expected = {"last_token": "lasttoken"}.get(config["pooling"], config["pooling"])
    actual = next((module.pooling_mode for module in model if hasattr(module, "pooling_mode")), None)
    if actual != expected or model.get_sentence_embedding_dimension() != config["dim"]:
        raise ValueError(f"{name}: pooling/dimension mismatch: {actual}")
    if next(model.parameters()).dtype != torch.float16:
        raise ValueError(f"{name}: expected fp16 model weights")
    temporary, final = directory / "vectors.inprogress.npy", directory / "vectors.npy"
    shape = (len(texts), config["dim"])
    if final.exists() and not temporary.exists() and progress["next_row"] == len(texts):
        # Recover an interruption after final rename and before metadata write.
        vectors = np.load(final, mmap_mode="r", allow_pickle=False)
    elif temporary.exists():
        vectors = np.load(temporary, mmap_mode="r+", allow_pickle=False)
    else:
        if progress["next_row"]:
            raise ValueError(f"{name}: checkpoint vectors are missing")
        vectors = np.lib.format.open_memmap(temporary, mode="w+", dtype=np.float16, shape=shape)
    if vectors.shape != shape or vectors.dtype != np.float16:
        raise ValueError(f"{name}: checkpoint shape/dtype mismatch")
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    for start in range(progress["next_row"], len(texts), chunk_size):
        stop = min(start + chunk_size, len(texts))
        chunk = texts[start:stop]
        token_lengths = model.tokenizer([prefix + text for text in chunk], truncation=False,
                                        return_length=True, verbose=False)["length"]
        started = time.perf_counter()
        with torch.inference_mode():
            encoded = np.asarray(model.encode(chunk, prompt=prefix, normalize_embeddings=True,
                                              batch_size=batch_size, show_progress_bar=False), dtype=np.float32)
        validate_vectors(encoded, config["dim"])
        vectors[start:stop] = encoded.astype(np.float16)
        vectors.flush()
        progress["next_row"] = stop
        progress["encode_seconds"] += time.perf_counter() - started
        progress["over_max_tokens"] += sum(length > signature["max_tokens"] for length in token_lengths)
        progress["updated_at"] = now()
        atomic_json(progress_path, progress)
        print(f"[encode] {name}: {stop}/{len(texts)} ({stop/len(texts):.1%})", flush=True)
    low, high = 10.0, 0.0
    for start in range(0, len(texts), chunk_size):
        minimum, maximum = validate_vectors(vectors[start:start + chunk_size], config["dim"])
        low, high = min(low, minimum), max(high, maximum)
    vectors._mmap.close()
    del vectors
    if temporary.exists():
        temporary.replace(final)
    meta = {"model": name, "signature": signature, "revision": progress["revision"],
            "pooling": actual, "shape": list(shape), "storage_dtype": "float16",
            "started_at": progress["started_at"], "completed_at": now(),
            "encode_seconds": round(progress["encode_seconds"], 2), "batch_size": batch_size,
            "unique_texts_over_max_tokens": progress["over_max_tokens"],
            "tokenizer_truncation_side": model.tokenizer.truncation_side,
            "norm_range": [low, high], "vectors_sha256": digest_file(final),
            "bytes": final.stat().st_size,
            "environment": {package: importlib.metadata.version(package) for package in
                            ("torch", "transformers", "sentence-transformers", "numpy")},
            "gpu": torch.cuda.get_device_name(0) if device == "cuda" else None,
            "peak_vram_mb": round(torch.cuda.max_memory_allocated() / 2**20) if device == "cuda" else None,
            "sticker_documents": str(ROOT / "runs/embeddings/strata-2026-11-30" / name)}
    atomic_json(meta_path, meta)
    del model
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
    print(f"[done] {name}: {shape}", flush=True)
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=ROOT / "data/kakao/KakaoData.csv")
    parser.add_argument("--selection", type=Path, default=ROOT / "runs/human-eval/queries-20/top3-selection.json")
    parser.add_argument("--out", type=Path, default=ROOT / "runs/kakao-embeddings/full")
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--chunk-size", type=int, default=2048)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--models", nargs="+", help="Encode a subset of the human-selected models (for staged runs)")
    parser.add_argument("--device", default="cuda", choices=("cuda", "cpu"))
    args = parser.parse_args()
    if args.batch_size < 1 or args.chunk_size < 1 or (args.limit is not None and args.limit < 1):
        parser.error("Batch size, chunk size and limit must be positive")
    os.environ.setdefault("HF_HOME", str(ROOT / "runs/model-cache"))
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    import torch
    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable. Run with the repository's .venv/Scripts/python.exe")
    selection = json.loads(args.selection.read_text(encoding="utf-8"))
    names = args.models or selection["models"]
    if not set(names) <= set(selection["models"]):
        parser.error("--models must be a subset of the human-selected models")
    configs = yaml.safe_load((ROOT / "experiments/configs/embedders.yaml").read_text(encoding="utf-8"))["models"]
    common = yaml.safe_load((ROOT / "experiments/configs/common.yaml").read_text(encoding="utf-8"))
    manifest, texts = prepare_corpus(args.out, args.source, selection, configs, common, args.limit)
    print(f"{manifest['rows']} source rows; {len(texts)} unique query texts; {selection['models']}", flush=True)
    atomic_json(args.out / "selection.json", selection)
    summary = {"started_at": now(), "rows": manifest["rows"], "unique_texts": len(texts),
               "complete": False, "models": {}, "corpus_fingerprint": manifest["fingerprint"]}
    for name in selection["models"]:
        existing = args.out / name / "meta.json"
        if existing.exists():
            meta = json.loads(existing.read_text(encoding="utf-8"))
            if meta["signature"]["corpus_fingerprint"] != manifest["fingerprint"]:
                raise ValueError(f"{name}: existing metadata belongs to a different corpus")
            summary["models"][name] = meta
    atomic_json(args.out / "summary.json", summary)
    for name in names:
        summary["models"][name] = encode_model(name, configs[name], manifest, texts, args.out,
                                               args.batch_size, args.chunk_size, args.device)
        atomic_json(args.out / "summary.json", summary)
    summary["complete"] = set(summary["models"]) == set(selection["models"])
    if summary["models"]:
        summary["started_at"] = min(meta["started_at"] for meta in summary["models"].values())
    if summary["complete"]:
        summary["completed_at"] = now()
    atomic_json(args.out / "summary.json", summary)
    print(f"Completed {len(summary['models'])}/{len(selection['models'])} selected models: {args.out}", flush=True)


if __name__ == "__main__":
    main()
