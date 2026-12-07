# Additional 2,000 images · 2026-11-28

The user requested another 2,000 images after completing the original 1,000-image selection. That previous run ended with 963 successful rows and 37 final failures. Its files are preserved.

This run selects **2,000 additional images: 1,000 static and 1,000 animated**, across 100 packages. It excludes every earlier run selection by both (package_id, sticker_id) and SHA-256, including earlier failed selections and small comparison samples. Each image kind uses package round-robin sampling with seed 42. Selection is frozen in `data/strata_additional_2000_no_thinking_v1/selection.json`; the manifest hash, exact prompts and settings are stored in run.json.

At selection time, 1,838 originals were missing locally. All 2,000 originals total 790,811,435 bytes; only missing or hash-mismatched files are downloaded. Downloads use the existing public R2 snapshot and verify source SHA-256. This is not a fresh DCInside crawl.

The annotation schema and prompt remain unchanged: OCR, visual description, reaction intent/evidence, 0–3 KOTE-vocabulary emotion labels/evidence, usage contexts/tone, uncertainty and exactly 10 synthetic Korean chat examples. Results remain unreviewed drafts. Known object-recognition and semantic-duplication limitations from earlier trials still apply.

## Inference

- Local Strata OpenAI-compatible API: `http://127.0.0.1:47831/v1/chat/completions`
- Model ID: `iq3_s` (previously reported as Qwen3.8-Flash-Next IQ3_S; fresh model metadata saved in models.json)
- Thinking disabled: `chat_template_kwargs.enable_thinking=false`, `reasoning_effort=none`
- `temperature=0`, `max_tokens=3000`, `stream=false`, sequential requests
- Static images: white-composited RGB PNG. GIFs: five duration-sampled frames at 0/25/50/75/100% in a PNG strip.
- Up to three attempts per image; validation failures and API errors are preserved; final failures are isolated.

## Run and resume

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe experiments/tagging/strata_batch.py --count 2000 --output data/strata_additional_2000_no_thinking_v1 --selection-from data/strata_additional_2000_no_thinking_v1/selection.json --no-thinking --max-tokens 3000 --run
```

The batch runs as a hidden background process. Keep the computer and Strata running. The same command resumes using saved checkpoints; it does not automatically retry final failure checkpoints. Creating a STOP file in the output directory stops after the current image. A process lock prevents duplicate workers.

## Outputs

Everything for this run is stored separately in `data/strata_additional_2000_no_thinking_v1/`:

- `dataset.jsonl`: successful new images only; up to 20,000 examples if all 2,000 succeed.
- `summary.json`: processed/successful/failed counts, active image, ETA and worker PID.
- `records/`, `failures/`, `errors.jsonl`: checkpoints and failures.
- `requests/`, `responses/`, `inputs/`: exact request text/settings, raw responses and input PNGs.
- `stdout.log`, `stderr.log`: background process logs.

This output is not automatically merged into earlier datasets. Original and prior resumed batches remain available separately. `complete` means all selected images were attempted, not that every image succeeded or passed semantic review. Based on the earlier resumed batch, allow roughly 10–16 hours, with substantial variation from retries and shared GPU load. The live ETA is provisional until enough images finish.

## Resume after progress-file write failure · 2026-11-28

The worker stopped after processing 363 images (353 successful, 10 failed) because Windows denied atomic replacement of summary.json with WinError 5. The summary still showed 362, so progress was verified directly from all 353 readable success checkpoints and 10 readable failure checkpoints. Checkpoints preserved the last successful image even though its progress-summary update failed.

The batch writer now retries PermissionError up to eight attempts with bounded backoff, then reports a persistent error. A simulated transient lock and a persistent-lock case verified both paths. The worker was resumed with the same model settings and frozen selection. Successful and final-failure checkpoints were reused; remaining images continue without redoing saved successes. Original logs are preserved; resumed logs are stdout-resume-20261128.log and stderr-resume-20261128.log. ETA after restart is based only on newly processed work and needs time to stabilize.
