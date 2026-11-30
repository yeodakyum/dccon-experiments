# DCCON generated annotations · 2026-11-30 snapshot

**6,504 image records and 65,040 synthetic Korean chat examples**, generated locally with Strata's API-reported **Qwen3.8-Flash-Next IQ3_S**, with **thinking disabled**. This is a partial, unreviewed snapshot of an 8,218-image annotation target. It is useful as raw experimental material, not clean evaluation ground truth.

| Coverage | Records |
| --- | ---: |
| Successful annotations | 6,504 |
| Current full-pass failures | 105 |
| Still queued | 1,609 |
| Available source-image target | 8,218 |

Successful rows include 3,953 static and 2,551 animated images, representing 6,369 unique byte hashes. Different sticker IDs can refer to byte-identical images. The source crawl contains 8,245 sticker records across 100 packages; its 27 originally failed image downloads are outside this annotation target.

The last saved generation progress was **2026-11-30 08:52:12 KST**. The report found the local worker and API offline despite stale saved status saying running. This directory is a fixed snapshot, not live progress.

## Files

| File | Contents |
| --- | --- |
| [annotations.jsonl](annotations.jsonl) | All 6,504 successful annotation rows, with portable provenance |
| [packages.jsonl](packages.jsonl) | Original package metadata for annotated packages |
| [coverage.jsonl](coverage.jsonl) | Every available source ID marked successful, failed or pending |
| [failures.jsonl](failures.jsonl) | 105 current full-pass failures and recorded errors |
| [prompts.jsonl](prompts.jsonl) | Exact distinct per-attempt-success prompt texts, addressed by SHA-256 |
| [model-settings.json](model-settings.json) | API-reported model identity and exact client setting variants |
| [summary.json](summary.json) | Snapshot counts and source identity |
| [run-metrics.json](run-metrics.json) | Frozen runtime/session statistics and hardware evidence |
| [run-report.md](run-report.md) | Full report, timing methods, complete initial prompts and limitations |
| [quality-audit.md](quality-audit.md) | Illustrated review of eight samples and all their examples |
| [quality-audit.json](quality-audit.json) | Machine-readable qualitative review |
| [thinking-trials.md](thinking-trials.md) | Separate high/low thinking tests; those trial outputs are not merged here |
| [checksums.sha256](checksums.sha256) | SHA-256 checksums of the published files |

Original image bytes remain in the [existing public snapshot](../../docs/PUBLIC_DATASET_ACCESS.md). Each annotation has a directly usable `image_url` and an original `image_sha256`. The local generation request/response files, derived PNG inputs and model weights are not included in this Git snapshot. Their meaningful provenance is retained through exact prompt/settings hashes, source/input hashes, request times, attempts, usage and timings.

## Read the dataset

From the repository root:

```python
import json
from pathlib import Path

base = Path("datasets/strata-2026-11-30")
with (base / "annotations.jsonl").open(encoding="utf-8") as stream:
    row = json.loads(next(stream))

print(row["id"], row["image_url"])
print(row["image_text"], row["kote_emotions"])
print(row["examples"])  # exactly 10 generated sender messages

prompts = {
    item["sha256"]: item["text"]
    for item in map(json.loads, (base / "prompts.jsonl").read_text(encoding="utf-8").splitlines())
}
settings = json.loads((base / "model-settings.json").read_text(encoding="utf-8"))
generation = row["generation"]
print(prompts[generation["prompt_sha256"]])
print(settings["settings_by_sha256"][generation["settings_sha256"]])
```

Download an original image from `image_url` and verify its bytes against `image_sha256`. `image_path` is the original path inside the public source snapshot or a locally downloaded `data/week/` dataset; it is not a path to an image committed here. Join package metadata on `package_id`.

## Schema

Each row retains source IDs/title/metadata and these generated fields:

- `image_text`: OCR strings.
- `visual`: image appearance or sampled GIF changes.
- `reactions`: intent/evidence pairs.
- `emotions`: 0–3 KOTE-vocabulary label/evidence pairs; `kote_emotions` is the compatibility label list.
- `usage`: sender_intent, suitable_contexts, avoid_contexts, tone.
- `examples`: ten synthetic Korean chat messages from the sticker sender's perspective.
- `uncertain`: model-reported ambiguity.
- `generation`: run name, exact prompt/settings hashes, source-input hash, time, attempts and response usage/timings.
- `review_status=unreviewed`, `release_ready=false`.

Emotion tags were selected by the same vision model from the KOTE vocabulary. They are not KOTE classifier predictions or calibrated probabilities. Examples are synthetic, not observed real-world usage.

## Inference and timing

Production requests used model ID `iq3_s`, temperature 0, max_tokens 3000, stream false, concurrency 1 and `enable_thinking=false`. Later requests also explicitly set `reasoning_effort=none`; the original 1,000-image run omitted that field. All 6,504 final successful responses report zero reasoning tokens. Unspecified sampling parameters used server defaults; no inference seed or full model-weight hash was recorded.

Static inputs were white-composited PNGs. GIFs used a five-frame PNG strip sampled at cumulative playback time 0/25/50/75/100%. The original image SHA and derived input SHA are separate. Sparse GIF sampling may miss events.

Main non-thinking sessions accumulated approximately **33h 24m of observed runtime** across pauses and restarts. Successful-item processing sums to **29h 48m**; mean/median successful-item latency was **16.49/14.01 seconds**, including per-item preprocessing/downloads/retries. These figures are not pure GPU time or complete token accounting. The [run report](run-report.md) explains the reconstruction and calendar spans.

## Quality limitations

A fixed-seed qualitative audit of eight samples found one broadly usable for exploratory retrieval, three needing edits and four needing reannotation. The sample is too small to estimate dataset-wide accuracy. Errors included OCR misreads, invented visual events, unsupported emotions and semantically repetitive examples. All eight had passed structural checks.

Preserve these limitations when using the data. Split train/evaluation sets by package_id and prevent identical hashes crossing splits. No train/test split or recommendation benchmark is supplied.

## Export provenance

The source was the combined local successful checkpoint dataset; its SHA-256 is recorded in summary.json. All exported prompt hashes and derived PNG hashes were checked against local generation artifacts. The original annotation fields are retained. Machine-local artifact paths were replaced with portable prompt/settings references and the run name.

The exporter is [export_dataset_snapshot.py](../../experiments/tagging/export_dataset_snapshot.py). Recreating this exact snapshot requires the local checkpoint/request/input folders described in the report; cloning this repository alone provides the published annotations, prompts, settings, reports and original-image URLs.
