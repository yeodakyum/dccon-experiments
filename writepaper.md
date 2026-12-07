# Instructions for Claude: continue the final project blog/paper

## Task and current draft

Continue writing the English final blog/paper for ITE351 AI & Applications.
Edit `docs/final/final-blog-structure.tex`, which is now a prose draft despite its filename. Preserve the six main sections and the development narrative below. Read `AGENTS.md` before working. The user wants an accessible technical project story, with an IEEE conference-style PDF for submission.

Do not treat this file or the current draft as evidence that experiments succeeded. Inspect the actual code, frozen data, run logs and results before making factual claims. Do not fabricate results or silently promote plans into completed work.

## User-approved narrative

The flow must be:

1. We collected the original DCCON sticker dataset.
2. We tried various small pilots to understand representations, retrieval and context.
3. From those experiments, we developed a larger synthetic dataset using Qwen3.8-Flash-Next.
4. We tested various embedding models and representations on the synthetic data.
5. To improve recommendations, we introduced an SLM before or after retrieval.

The latest two-method chat demo is the culmination of this process, not the entire project. Explain what motivated each transition. Introducing the SLM to improve results is the goal; claim measured improvement only when evaluation supports it. Earlier pilots already included SLM trials, so do not imply that the final demo was the first use of an SLM.

## Writing and structure

Write in English. Use direct, natural prose appropriate for a student technical blog. Explain what we tried, why, what we observed and what we changed. Avoid filling the paper with handoff language, download progress, missing-checkout warnings, operational checklists or speculative model lists. Keep development notes outside the reader-facing narrative.

Keep these main sections:

- I. Introduction: a concrete conversational ambiguity, motivation, project progression and questions.
- II. Datasets: original collection, synthetic annotation snapshot, record fields, provenance and limitations.
- III. Methodology: pilots, scaling annotation, embedding comparison, and the two SLM workflows.
- IV. Evaluation & Analysis: traceable pilot observations, actual embedding results, SLM results, examples, latency and limitations.
- V. Related Work: closest verified studies and tools actually used.
- VI. Conclusion: Discussion: findings supported by results, lessons and future work.

Use a running example: the same praise-like last message can express sincere congratulations after good news or sarcasm after repeated boasting. Include both successes and failures. A changed ranking does not necessarily mean better relevance.

The previous project examples were supplied as style references, not grading evidence. Useful examples:

- https://github.com/lucaslbld/GP01-AI-and-Application-project : six-section narrative and concrete external-image failures.
- https://github.com/randyf333/AI-ApplicationsProject : dataset, preprocessing and model choices connected to motivation.
- https://github.com/nameismain/Loan-Approval-Prediction : compact comparison table and separate reproducibility material.
- https://github.com/arinnaqza/AI-Driven-Smart-Flight-Price-Prediction : dataset preparation, explained figures and presentation link.

## Assignment requirements

The assignment PDF was read and visually checked on both pages in this chat:
`/Users/yeodakyum/Downloads/ite351-assignment-group-2-2026.pdf` (local reference; do not commit the user's Downloads files).

It asks for:

- Final blog PDF of at least four double-column pages, referring to IEEE conference templates.
- Project title and members with department, university and email.
- Table of contents near the top.
- The six sections above are recommended.
- A video/audio explanation and demo, roughly under ten minutes, with its link in the blog.
- Final PDF submission to LMS and a printed copy for the applicable presentation.

The document labels dates tentative. Do not infer a currently confirmed deadline from it.
IEEE guidance: https://www.ieee.org/conferences/publishing/templates
The draft uses `IEEEtran` conference mode. Obtain the official class/template as needed, remove instructional template text before submission, compile, and inspect every page. Do not claim the four-page requirement is met until the rendered final PDF is checked.

## Evidence to read

### Original catalog and earlier blog

- `AGENTS.md`, `crawler/README.md`, `crawler/crawl_dccon.py`
- `README.md` and `README.ko.md`: earlier in-progress blog, partly outdated.
- `docs/PUBLIC_DATASET_ACCESS.md`

The earlier blog reports 100 packages, 8,245 sticker rows, 8,218 downloaded images, 27 failed downloads and 8,052 unique image hashes for the November 12 snapshot. Verify source counts before finalizing tables. Keep raw catalog counts distinct from annotation counts.

### Pilots

- `experiments/pilot1/2026-11-23-search-experiments.md`
- `experiments/pilot1/screenshots/`
- `experiments/pilot2/README.md`, `EXPERIMENTS.md`, `results/embedding-ab.json`
- `experiments/pilot3/README.md`
- `experiments/pilot4/README.md`
- `experiments/pilot5/README.md`
- `docs/2026-11-23-to-24-worklog.md`

Pilot 1 used 378 annotations and 1,890 example/situation entries. It explored E5 text representations, SigLIP 2 images, context and Qwen3.5-2B query generation. One success-like message initially retrieved an apologetic sticker; manually rewriting it as admiration/celebration retrieved a praising sticker. SLM outputs sometimes omitted intent, invented details or repeated instructions. These are small observations, not benchmark scores.

Pilot 2 used 32 then 320 image-grounded annotation samples, equally split static/GIF, and compared direct retrieval, generated-query retrieval and SLM candidate selection. Pilots 3–5 explored integrated inspection, 30 usage examples per sticker, emotion/caption/intent/visual signals, weights, cutoffs, RRF and clustering. Default weights are not validated optimal values.

### Larger synthetic dataset

- `datasets/strata-2026-11-30/README.md`
- `summary.json`, `model-settings.json`, `prompts.jsonl`, `run-report.md`
- `quality-audit.md` and associated images

The frozen snapshot contains 6,504 records, 65,040 example messages, 3,953 static images, 2,551 GIFs and 6,369 unique image hashes. The target was 8,218; 105 failed and 1,609 remained pending. It is a partial, unreviewed snapshot.

Generation model identity is API-reported Qwen3.8-Flash-Next IQ3_S, thinking disabled. This is distinct from the local demo's Qwen3.5-4B. The eight-row assistant-led audit found four needing reannotation, three needing edits and one broadly usable; do not present this as human evaluation or dataset-wide accuracy.

### Embedding experiments

- `experiments/README.md`
- `experiments/configs/embedders.yaml`, `common.yaml`
- `experiments/scripts/embed.py`, `search.py`
- `plan.md` for historical plans, not proof of execution.

Stage-one documentation reports nine models in the November 30 run: KURE-v1, Korean Snowflake Arctic Embed, Kanana-2-1.3B, BGE-M3, multilingual E5-large, Harrier-0.6B, Qwen3-Embedding-0.6B, Qwen3-Embedding-4B and KURE-v2. EmbeddingGemma was omitted because gated weights were unavailable. Confirm actual run artifacts before final reporting.

Two stage-one representations: separate example-message vectors (max score per sticker) and one reaction document per sticker. KURE-v2 is a separate late-interaction route. Encoding completion and timing do not establish retrieval quality. Do not compare raw similarity magnitudes across models as a relevance metric.

At the time of writing this handoff, `runs/` and `results/embeddings/` were absent from this checkout. Obtain actual results from the owning run location if available. Do not claim BGE-M3 won merely because the demo uses it.

## Latest SLM chat-demo note (user-provided, December 7, 16:08 KST)

The user reported a local comparison using Qwen3.5-4B and a shared BGE-M3 record index targeting 6,504 stickers:

| Mode | SLM role | Retrieval input | Final sticker |
| --- | --- | --- | --- |
| `features` | Generate a record for an imagined appropriate sticker | Generated record text | Retrieval top one |
| `pick` | Select from ten retrieved candidates | Raw conversation text | SLM-selected candidate |

Record fields: `usage` (`sender_intent`, `suitable_contexts`, `avoid_contexts`, `tone`), `reactions`, `emotions`, `examples`, `image_text`, `visual`. `kote_emotions` was omitted as duplicate labels; IDs, paths, source and generation metadata were excluded from embedding text.

This record index differs from the earlier example/reaction indexes. Changing workflow changes both query representation and SLM placement, so the comparison does not isolate either factor by itself. A direct-conversation retrieval baseline without SLM selection is useful.

The note named `experiments/chat/index.html` and `experiments/scripts/chat_server.py`, but these were absent from this checkout when checked. It reported UI testing with a fake server only, real-model integration untested, model download in progress and index generation in progress. Those are historical statuses; inspect current files/processes before updating them.

Intended local commands:

```bash
llama-server -hf ggml-org/Qwen3.5-4B-GGUF:Q4_K_M --no-mmproj --reasoning off \
  --host 127.0.0.1 --port 8081 -c 8192 -np 2 --alias qwen3.5-4b
/opt/homebrew/Caskroom/miniconda/base/bin/python experiments/scripts/chat_server.py --check
/opt/homebrew/Caskroom/miniconda/base/bin/python experiments/scripts/chat_server.py
```

No paid API calls are intended for demo inference. Do not extend this claim to earlier dataset generation.

Pending checks: actual structured output/reasoning behavior; prompt copying; context sensitivity; latency; suitable candidate presence in top ten; final selection relevance; real-browser image/cards/errors/Korean IME behavior. Nine invented conversations are prompt-development cases, not a held-out benchmark. The 10–20-second latency estimate was not measured.

Open field questions: invented visual/evidence content in generated queries and negation problems from `avoid_contexts`. Do not remove fields or rebuild indexes solely to make the paper look better; document and evaluate any actual change.

## Next writing steps

1. Read the current draft and sources, preserving the approved progression.
2. Replace remaining handoff phrasing with reader-facing explanations where evidence allows.
3. Add a pipeline figure, a compact pilot progression table, one annotated-sticker example, and actual embedding/SLM result figures when available.
4. Reconcile old plans with implemented work. Keep personalization and unrun model/image conditions in future work.
5. Define evaluation labels, candidate pool, sample sizes, metric denominators and development/test separation before reporting numbers. The one-choice demo does not automatically support Recall@5/MRR.
6. Verify the closest related work and add accurate IEEE references with in-text citations. The current references section is a placeholder.
7. Add the actual recording and resource links, write the final abstract/conclusion from measured findings, and remove unresolved draft markers only when resolved.
8. Compile the final PDF and inspect every page for layout, figure readability and the minimum page count.

Do not publish, send messages, start paid generation, or modify unrelated files merely because these instructions mention them. The requested deliverable is the paper/blog draft and its reviewable artifacts.
