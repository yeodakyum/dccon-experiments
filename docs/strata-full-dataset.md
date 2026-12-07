# Full snapshot continuation · 2026-11-29

The user requested continuous processing of the full dataset until they ask to pause. This run uses the existing weekly snapshot, not a new ranking crawl. There are **8,218 successful-source sticker records** in the manifest, representing 8,052 unique byte hashes. All 8,218 record IDs are covered; byte-identical images under different IDs remain separate dataset rows.

## Preserved work and queue

Previously successful checkpoints are read from these folders without changing them:

| Previous run | Successful images |
| --- | ---: |
| strata_1000_v1 | 793 |
| strata_1000_no_thinking_remaining_v1 | 170 |
| strata_additional_2000_no_thinking_v1 | 1,545 |
| Total preserved | 2,508 |

The new queue has **5,710 records**, with 3,917 static images and 1,793 animated images. The unfinished part of the paused 2,000-image batch is first, images not previously attempted are next, and earlier final failures are retried last. The new frozen selection and priority counts are in `data/strata_full_no_thinking_v1/remaining-selection.json`. The old 2,000-image folder remains stopped and is not run concurrently. Its unfinished images are processed by the full-run worker instead.

This full snapshot queue does not use a 50:50 sample or remove byte duplicates. The exact external selection is authoritative; the generic batch runner's description of its default balanced sampler does not describe this external full queue. A validation check confirms the preserved success IDs and queued IDs are disjoint and together cover every successful-source ID in the manifest exactly once.

## Inference and output

The model remains the installed local `iq3_s` through Strata's OpenAI-compatible API. Image support is required. Requests use `enable_thinking=false`, `reasoning_effort=none`, temperature 0, max_tokens 3000, stream false and sequential processing. Model metadata is saved in models.json. The existing prompt/schema, GIF five-frame sampling and white-composited static PNG preprocessing remain unchanged. Each successful image has OCR, visual description, reaction and emotion evidence, usage contexts/tone, uncertainty and ten synthetic Korean chat examples. All outputs remain unreviewed drafts, with release_ready=false.

Missing source files are downloaded from the existing public R2 snapshot with SHA-256 verification. The queued original image bytes total 1,762,006,138; at preparation time 5,258 queued originals were absent locally. Source files are reused after hash checks. Existing image and annotation artifacts are preserved.

New run folder: `data/strata_full_no_thinking_v1/`.

| File | Meaning |
| --- | --- |
| remaining-selection.json | Full remaining queue, priority counts and source manifest hash |
| run.json | Frozen inference settings, exact initial prompts and selected source rows |
| summary.json | New worker progress out of 5,710 queued images |
| combined-summary.json | Full snapshot progress out of 8,218, including the 2,508 preserved successes |
| dataset.jsonl | Successful newly processed rows |
| combined-dataset.jsonl | Full combined dataset: preserved and new successes |
| records/, failures/, errors.jsonl | New checkpoints and final failures |
| requests/, responses/, inputs/ | Exact requests, original responses and derived PNG inputs |
| supervisor.json | Supervisor state, worker PID and restart count |
| stdout.log, stderr.log | Supervisor logs |
| worker-stdout.log, worker-stderr.log | Append-only worker logs, including resumed workers |

The combined file is refreshed as images finish. Its artifact_root is relative to the combined file's directory. Each row's generation.request_file, response_file and input_path refer to its artifact_root. Original image_path remains relative to data/week/. No earlier dataset is overwritten.

## Run, pause and resume

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe experiments/tagging/run_full_dataset.py --run
```

The job runs in a hidden background process. It is one continuing job, not a scheduled automation. The supervisor waits when the local image API is unavailable and resumes the worker from saved checkpoints after an unexpected worker exit. It checks for a STOP file while waiting. File-write PermissionError retries are retained. It does not change security settings, prevent sleep or automatically restart the computer. Keep the computer and Strata running.

To pause, create `data/strata_full_no_thinking_v1/STOP`. The worker saves its current item and exits before the next image; the supervisor then stops too. Resuming requires removing that STOP file and running the same command. A supervisor lock and worker lock prevent duplicate processes for this output folder.

Each image has at most three requests in this run. Final failures are preserved and skipped on an ordinary resume, avoiding an unbounded retry loop over bad outputs. The job ends after all queued images have been attempted, or on a requested pause. complete=true does not mean all images produced valid annotations: successful and failed counts must also be checked. Successful generation is not human quality approval. Source rows whose original crawler status was not ok (27 rows) are excluded; repairing those originals is outside this annotation run.
