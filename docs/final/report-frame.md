# Read the Room: Building and Evaluating Korean Meme Sticker Retrieval

Comprehensive report/blog frame · 2026-12-07

This is the planning frame, before trimming or writing the full prose. It follows the work from collection through pilots, dataset construction, experiment design, human evaluation, context-sensitive query selection, SLM-assisted recommendation, and discussion. The final SLM stage is part of the outline; its experimental results remain pending. Earlier query-generation and candidate-selection trials remain part of the pilot history and motivate the later system.

The existing `final-blog-structure.tex` is an earlier prose draft. This frame supersedes its outline for the next writing pass; that file has not been rewritten here. In particular, its claims that embedding results are unavailable are outdated.

## Narrative to carry through the whole report

> We downloaded roughly eight thousand stickers from DCInside's weekly top 100 packages. Before annotating them at scale, we ran small pilots to work out what information a sticker record should contain and how to retrieve it from a conversation. Those trials shaped a structured dataset generated on a local machine through Strata. We then compared embedding models, randomly sampled conversations, and rated the retrieved stickers. The completed comparison found some suitable results but many unsuitable recommendations. We also pruned Kakao conversation pairs to focus on cases where the preceding message changes the reply's interpretation. The next stage adds an SLM before retrieval or after candidate retrieval to address the gap between surface wording and intended reaction. Its results will be added when ready, followed by an analysis of what worked, what failed, and what should change.

The recurring question is: **how do we turn a community meme image into a representation of when someone would actually send it?**

Use an accessible student technical-blog voice: what we tried, why we tried it, what we saw, and what we changed. Include unsuccessful attempts. Avoid making this read like a list of tools or claiming the initial plan was the final implementation.

Working conclusion to investigate, rather than assume: useful candidates can appear even when the overall recommendation list is poor. Community-specific meaning may be one difficulty, alongside directly observed OCR, visual, sender-intent, and synthetic-example errors.

## Front matter

- Working title above; revisit after the remaining experiments finish. Keep personalization out of the title while it remains unimplemented/unevaluated.
- Members: Shin Yunsu and Yeo Dakyum; Department of Information Systems, Hanyang University; existing draft emails.
- Abstract: write last. One sentence each for the problem, development process, dataset, evaluation, and supported lesson.
- Keywords: Korean stickers, meme interpretation, synthetic annotations, embedding retrieval, human evaluation.
- Contents near the top, repository/data links, and the eventual explanation/demo recording link.
- Retain the six main sections below for the IEEE-style submission. Keep the full detail in the blog or supplementary material before deciding what fits the PDF.

## I. Introduction — Why a sticker needs more than a keyword

### A. Start with a conversational example

- The same short reply can express relief, disbelief, teasing, or irritation depending on the preceding message.
- Use an invented pair with the same final reply and different prior turns. The pilot's `됐어 ㅋㅋ` relief-versus-annoyance example is a candidate.
- Show why literal caption overlap or a visually matching expression can still recommend the wrong reaction.
- Explain DCCON and a package in one or two sentences for readers unfamiliar with DCInside.

### B. Define the task

- Input: the other person's message and the message the user intends to send.
- Output for the completed embedding study: five ranked stickers from the annotated catalog.
- A good result should fit the sender's reaction, tone, and context. Several different stickers can be suitable.
- Distinguish conversational suitability from image recognition, caption matching, and emotion classification.
- Do not assert how commercial messenger recommendation systems work without sources.

### C. Introduce the project progression and questions

1. What information does the collected catalog lack for conversational retrieval?
2. What did small pilots teach us about annotation fields, GIF inputs, usage examples, and retrieval scores?
3. Can a local model produce a usable searchable dataset at this scale, and what errors survive validation?
4. Which embedding systems produce the most suitable results in our completed human comparison?
5. How can we select conversations that actually test context-dependent interpretation?
6. Can an SLM improve recommendation by interpreting a conversation before retrieval or selecting among retrieved candidates? Results pending.
7. What do the failures suggest about community-specific meaning and the next experiments?

End the introduction with the sequence: **collect → explore → construct → compare → rate → focus the context test → add SLM reasoning → analyze**. Present this as an empirical development project, without promising a successful final recommender.

## II. Datasets — What we collected and what each dataset means

This section introduces the data inventory. Section III explains how the pilots led to the generated dataset, so the development story remains chronological there.

### A. Original DCInside collection

- Weekly top 100 **packages**, rather than the top 100 individual stickers.
- Ranking fetched on November 12, 2026; retain the exact snapshot timestamp in the data table or supplement.
- Ranking API order → package-detail responses → every returned detail item → original image bytes.
- Preserve ranking and response provenance, package membership, source paths, image properties, animation timing, and SHA-256 hashes.
- Mention the request interval, retries, atomic writes, and resumability briefly; put implementation details in the supplement.
- Explain that the displayed package count can differ from the detail endpoint's returned items.

Planned source-data table:

| Item | Frozen source snapshot |
| --- | ---: |
| Packages | 100 |
| Sticker rows | 8,245 |
| Successfully downloaded image records | 8,218 |
| Failed image downloads | 27 |
| Unique image byte hashes among available records | 8,052 |

State that the source summary records `complete=false` because image failures remain. “8,218 images” counts successful records, including repeated image bytes.

### B. Why the original metadata was insufficient

- Package names and individual titles are catalog metadata, not descriptions of conversational use.
- The worklog reports that 4,918 of 8,245 individual titles were numeric-only. Use this as a motivation, with the count rechecked before final prose.
- A picture's literal appearance does not fully specify sarcasm, friendly teasing, intensity, or who is expressing a feeling.
- Lead into the need to design synthetic annotations through pilots.

### C. Generated annotation snapshot

| Item | November 30 frozen annotation snapshot |
| --- | ---: |
| Available-source target | 8,218 |
| Successful annotation records | 6,504 |
| Current full-pass failures | 105 |
| Pending records | 1,609 |
| Static / animated records | 3,953 / 2,551 |
| Unique image hashes | 6,369 |
| Synthetic message occurrences | 65,040 |
| Distinct synthetic message strings | 46,999 |

- The annotation snapshot is partial and unreviewed. “Successful” means the output passed structural checks.
- There are ten messages per sticker record, but repeated strings across stickers reduce the distinct example index to 46,999 documents.
- Do not confuse the downloaded catalog, the annotated subset, and the example-vector count.
- Introduce the record fields briefly; explain their development and generation in Section III.

### D. Conversation source for evaluation

- KakaoData has 73,384 `req`/`res` pairs in the pinned source record.
- `req` is treated as the other person's message and `res` as the user's reply by the retrieval script.
- The first evaluation used 20 sampled pairs, not all 73,384 pairs.
- Describe these as pairs from the source corpus; do not assume every row is a coherent naturally adjacent conversation.
- Keep source sentences out of the public-facing frame. Use invented explanatory examples and review redistribution permissions before quoting corpus text in the final report.
- Give the pinned repository revision and file hash in reproducibility material.

### E. Pruned context-sensitive Kakao conversation set

- Treat this as a distinct evaluation-data asset, separate from both synthetic sticker annotations and the first random 20-chat comparison.
- The supplied `labels.jsonl` verifies the main screening run directly: judge `anthropic/claude-haiku-5.5`, effort `none`, prompt fingerprint `503b9fef`.
- The file is an append-only screening cache containing 62,923 lines across several trial configurations. Selecting the final configuration yields 60,744 unique source IDs; do not combine verdicts across trials.

| Final screening label | Pairs | Meaning for this project |
| --- | ---: | --- |
| Strong | 753 | Reply-only interpretation would lead to an unsuitable reaction once context is considered |
| Weak | 6,885 | Context clarifies an ambiguous reaction or changes its tone/intensity |
| Same | 38,840 | Context does not materially change the needed reaction |
| None | 14,266 | Judge finds no suitable sticker use in the exchange |
| Retained: Strong + Weak | 7,638 | 12.57% of screened pairs |

- Each retained record preserves the source message/reply, a reply-only reading, a context-aware reading, a reason, and votes. Those interpretations are model judgments, not observed human intent.
- This targets **the same reply interpreted without versus with its preceding message**. It is not automatically a paired counterfactual benchmark containing the exact same reply under two deliberately varied contexts.
- Among retained records there are 7,590 distinct trimmed/NFC-normalized reply strings; only 16 reply strings recur across records. There are no exact duplicate message/reply pairs.
- The supplied file has no human-review acceptance field. Describe the pool as model-screened context-sensitive data unless a later review artifact establishes otherwise; reserve the final evaluated subset size until it is fixed.
- Keep the original conversation text local. The saved inspection summary contains counts, configuration, hash, and source IDs rather than conversation text.

## III. Methodology — How the pilots shaped the dataset and experiments

### A. Pilot 1: Decide what a sticker should be searched by

- Start with 378 available synthetic annotation records, each linked to an original image.
- Compare combined description/caption/tags, individual example replies, and usage-situation documents with multilingual E5-small.
- The example and situation indexes each contained 1,890 entries; repeated hits for one sticker used the best-scoring entry.
- Explore combining rankings and caption matches, adding preceding conversation, and SigLIP 2 image search.
- Record that early image retrieval used the first GIF frame, motivating richer animated inputs later.
- Retain the historical local Qwen query-generation trials as exploratory work; discuss their intent omissions and prompt copying briefly or in supplementary notes.
- Anchor case: success-related surprise retrieved an apology first; a manual admiration/congratulations query retrieved a praising sticker. This illustrates a representation problem rather than a benchmark improvement.
- Other case: nearly identical words about being interrupted matched a different situation. Surface similarity can miss the intended use.

**Transition:** titles and generic descriptions were insufficient; the dataset needed explicit usage, sender intent, and evidence tied to the image.

### B. Pilot 2: Ground the annotation in the actual image

- Groq-hosted vision annotation: 32-image trial, expanded to 320 stickers across 100 packages, balanced between static images and GIFs.
- Separate visible text, visual description, reaction intent/evidence, and uncertainty.
- Supply five duration-sampled GIF frames instead of only the first frame.
- Compare direct retrieval and the historical generated-query/candidate-selection routes; keep those preliminary routes distinct from unfinished final SLM experiments.
- Explain reaction direction: comforting someone is different from describing one's own sadness.
- Keep the comfort failure and absence of a suitable candidate in the raw top ten as useful design observations.
- Retain the 24-query multilingual-E5-small versus Korean-tuned E5 comparison: rankings changed and slang outcomes were mixed; it did not establish a general winner.
- Preserve the small pilot's timing and prompt-format observations in the supplement if the main narrative becomes too long.

**Transition:** fields must distinguish observations from interpretations, and search inspection must expose what text caused a match.

### C. Pilot 3: Inspect examples and emotion signals together

- Unified inspection interface; E5-small and KURE-v3 options.
- Generate 30 Korean message examples for each of 320 stickers: 9,600 examples.
- Try similarity aggregation and an emotion-overlap bonus; show the matched examples and tags.
- Explain why the sender's intended reaction can differ from the emotion mentioned in the conversation.
- Distinguish KOTE classifier outputs used in these pilots from the KOTE-vocabulary labels later chosen by the annotation model.
- Mark mocked integration checks as implementation checks, rather than successful live recommendation experiments.

### D. Pilot 4: Test example diversity and score cutoffs

- Individually inspected 16 static images and 16 GIF strips; 30 examples per sticker, 960 total.
- Inspect the full 32-sticker ranking and each sticker's closest example.
- Apply optional similarity cutoffs before aggregation.
- A cutoff of 0.85 counted 53 E5 example matches but zero KURE-v3 matches in the recorded trial. Raw thresholds do not transfer across encoders.
- Preserve the separate Qwen example-generation attempt and its incomplete batch as an attempted path, without treating it as a completed corpus.

### E. Pilot 5: Try combining signals and reducing repetition

- Compare examples, emotion overlap, image text, reaction intent, and visual description.
- Inspect weighted sum and weighted reciprocal-rank fusion, per-signal cutoffs, and full component ranks.
- Try per-sticker clustering of similar examples, representative examples, an example-count cap, and optional cluster-size weighting.
- Record the default weights as interface starting points, not tuned or optimal parameters.
- Failure case: shared emotion tags can promote a sticker whose specific situation does not match the reply.
- Explain why different pilot corpora, query routes, and scoring rules prevent a direct accuracy comparison across Pilots 1–5.

### F. Translate the pilot findings into the final record format

| Pilot problem or design question | Dataset/design response | Remaining weakness |
| --- | --- | --- |
| Titles do not explain usage | Image-grounded annotation | Reading an image still does not reveal every community convention |
| Literal description and intended reaction differ | Separate observations, reaction evidence, and usage | The model can infer unsupported intent |
| Comfort versus self-pity / sender confusion | Explicit sender intent and sender-perspective examples | Direction can still be wrong |
| Forced emotion assignment | Allow 0–3 labels with evidence and uncertainty | Plausible labels may remain weakly grounded |
| GIF first frame misses changes | Five duration-sampled frames | Sparse samples still omit motion |
| Thirty examples can repeat one meaning | Ten examples, diversity instructions, duplicate checks | String uniqueness does not ensure semantic diversity |
| Multiple search signals are useful to inspect | Preserve fields independently | The final evaluated representations use only selected fields |
| Generation can stop or return malformed JSON | Checkpoints, validation, bounded retries, raw provenance | Structural success is not semantic correctness |

State explicitly that choosing ten examples was a generation/design decision; no completed experiment proves ten outperforms thirty.

### G. Move generation to the local machine through Strata

- Separate the hosted Groq pilot from the main local generation run.
- Python handles source lookup/download, hash checks, preprocessing, requests, validation, and checkpoint/export files.
- Strata desktop exposes the local OpenAI-compatible API serving the vision model.
- API-reported identity: Qwen3.8-Flash-Next IQ3_S, model ID `iq3_s`. Preserve the qualifier because a full model-weight hash was not recorded.
- Historical machine: Windows 11, Ryzen 9 5950X, about 64 GB RAM, RTX 3090 24 GB. This describes the generation machine, not every machine used in the project.
- Main settings: thinking off, temperature 0, 3,000-token output budget, sequential requests. Later runs explicitly set `reasoning_effort=none`.
- Static images: white-composited RGB PNG; GIFs: 0/25/50/75/100% playback-time strip. Retain original and derived-input hashes separately.
- Do not infer local compute residency or exact engine internals from the API model name.

### H. Refine the schema, prompt, and validation before scaling

- Explain `image_text`, `visual`, `reactions`, `emotions`, `usage`, `examples`, and `uncertain` with one illustrated record.
- `usage` contains sender intent, suitable contexts, avoid contexts, and tone.
- Emotion labels come from a 43-label KOTE vocabulary; the production vision model chooses labels. They are not production KOTE classifier probabilities.
- Keep package/source metadata separate from model-observed OCR; preserve model, prompt/settings hashes, image hashes, timestamps, attempts, and review status.
- Include the three-image schema trial and feedback revision: malformed/unsupported labels, repetitive messages, and hallucinated image interpretations informed checks.
- Explain bounded retries for schema/count/duplicate failures and preservation of original responses.
- Do not call outputs human-corrected labels when feedback only prompted another model response.

### I. Test thinking mode, then generate the larger snapshot

- Three-image high/low thinking trials were run separately from the main non-thinking dataset.
- Reported mean times: high 140.23 seconds, low 76.13 seconds. An object-recognition error, RAM interpreted as banknotes, persisted in both.
- These tiny trials did not establish that thinking is universally ineffective. They show extra reasoning did not resolve that particular error.
- Explain the subsequent non-thinking choice as the project decision, with throughput and observed errors as context.
- Progression: initial 1,000-image selection → resume its remaining images → additional 2,000 selection → continuation toward all available source IDs.
- Early samples used static/GIF balancing, package round-robin selection, seed 42, and hash deduplication. Full continuation targeted remaining source IDs and did not preserve those sampling guarantees.
- The frozen successes from the four main runs are 793 + 170 + 1,545 + 3,996 = 6,504. Do not add historical failure counts as if they were distinct final failed images.
- Preserve checkpointing, restart/write-failure recovery, and export provenance in a detailed supplement.
- Optional resource table: approximately 33 h 24 min observed worker-session time; 16.49/14.01 seconds mean/median successful-item processing. These include preprocessing and retries, not pure GPU inference.

### J. Set up the embedding comparison

- Use the same 6,504-sticker snapshot across models.
- Two representations: distinct example messages; one reaction document per sticker containing sender intent, suitable contexts, tone, and emotion labels.
- Example retrieval scores each sticker by its maximum matching example score; this differs from the earlier pilots' sum/average variants.
- Compare nine actual models: KURE-v1, Korean Snowflake Arctic Embed, Kanana-2-1.3B, BGE-M3, multilingual E5-large, Harrier-0.6B, Qwen3-Embedding-0.6B, Qwen3-Embedding-4B, and KURE-v2.
- Keep pilot KURE-v3 separate from the later KURE-v1/KURE-v2 runs.
- Eight systems use dense single-vector retrieval; KURE-v2 uses token-level late interaction/MaxSim. BGE-M3 is used through its dense output here.
- Preserve model-specific prefixes/pooling, the 512-token limit, float16 stored vectors, normalization, and exact scoring. Do not compare raw similarities across models as relevance scores.
- EmbeddingGemma was configured but not run because the weights were unavailable. Optional configured models are not evaluated systems.
- Technical validation checked vector counts, finite values/normalization, token offsets, annotation joins, and source-image hashes.
- Split metadata groups packages and identical-image components. Retrieval still searches the full catalog; this is not a trained model's held-out split evaluation.
- The inspection reports 3,204 synthetic strings shared across split labels, reinforcing that generated examples are not independent test queries.

### K. Add an SLM to interpret context or select a candidate — results pending

**Narrative transition:** the human comparison in Section IV shows why retrieving similar text is not sufficient. The context-sensitive set makes that gap a more direct target for the next experiment. This is an active project stage, not merely a future-work suggestion.

- Reserve a full methods subsection for the local Qwen3.5-4B SLM and the two implemented routes in `experiments/scripts/chat_server.py`.
- `features`: conversation → SLM-generated record describing an appropriate imagined sticker → shared record embedding index → highest-ranked sticker. The interface also displays five retrieved candidates.
- `pick`: conversation → shared record index → ten candidates → SLM selects one. Candidate descriptions expose intent, contexts, tone, emotion, and caption; the selector receives text, not the candidate image pixels.
- The current design uses BGE-M3 and one serialized annotation record per sticker, which differs from the earlier examples/reaction indexes. Record the final model, quantization, prompt, fields, and index revision when the experiment is frozen.
- Explain that the generated record is a search request, not a description of a real observed image. Imagined visual details and text can help or distract retrieval.
- Explain the candidate bottleneck: the selector cannot recover a suitable sticker outside its ten candidates.
- Both routes change query representation and SLM placement, so their comparison alone cannot isolate placement. A direct-conversation retrieval control on the same record index is the useful baseline; reserve it as a planned control unless its outputs exist.
- The proposed evaluation conversations come from the context-sensitive pool. State the actual selection rule, review status, sample size, and overlap exclusions after those are fixed.
- Keep this subsection in the paper frame now. Add quality, latency, errors, and examples only after the actual run and ratings are available.

## IV. Evaluation & Analysis — What we tested and what happened

### A. Build the initial conversation sample

- `search.py` samples **conversations**, not a random small sticker candidate pool.
- Eligible replies contain 2–40 characters and no `/`; seed 1113 selects 20 pairs, then preserves source-row order.
- The candidate catalog remains all 6,504 annotated sticker IDs.
- Explain that this is a small filtered random sample, not a representative sample of every possible conversation or a dedicated context-ambiguity test set.

### B. Define the retrieval conditions

| Condition | Query | Indexed representation | Saved ranking coverage | Human-rating status in saved export |
| --- | --- | --- | --- | --- |
| A | Reply only | Examples | Nine models × 20 chats | Partial |
| B | Other message + reply | Examples | Nine models × 20 chats | Complete |
| C | Other message + reply | Reaction record | Nine models × 20 chats | Partial |
| BM25 | Reply only | All examples grouped per sticker, character bigrams | 20 chats | Complete |

- Saved rankings cover 560 sets and five sticker slots per set; completed main human comparison covers 200 sets / 1,000 slots.
- Do not describe all A/B/C conditions as fully human-evaluated. Reused labels provide some partial coverage outside B.
- A versus B isolates adding context within a model and index, once ratings are complete. B versus C changes the indexed representation.
- BM25 versus B changes both retrieval method and query input; it cannot isolate a context benefit.

### C. Explain the human-rating process

- One evaluator identity (`me`) in the saved export. Do not infer an independent panel or agreement measurement.
- Show original images, including playable GIFs, beside the conversation; hide model identity, scores, generated descriptions, and synthetic examples during rating.
- Shuffle query blocks and systems reproducibly per evaluator.
- Good (+1): naturally fits the reply; Neutral (0): neither clearly fitting nor clearly wrong; Bad (−1): awkward, conflicting, or inappropriate. Unrated is distinct from Neutral.
- Reuse a decision for identical normalized conversation text + original image SHA-256 + evaluator. Each retrieved slot still contributes to its system's score.
- Main comparison: 1,000 slots correspond to 794 distinct rated context/image decisions, calculated from the saved export. The full export has 802 decisions; keep these denominators separate.
- Explain mean rating `(Good − Bad) / rated slots`, Bad rate, and Success@5 (at least one Good among five on fully rated chats).
- Do not rename Success@5 as Recall@5; the full set of relevant stickers was not exhaustively labeled.
- The same 20 chats select the top three models, so report this as development/model-selection evaluation.

### D. Present the complete main result table

Each row has 100 rated slots over 20 chats. Embedders use B; BM25 uses A.

| System | Good | Neutral | Bad | Mean rating | Success@5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3-Embedding-0.6B | 29 | 19 | 52 | −0.23 | 75% |
| multilingual E5-large | 29 | 17 | 54 | −0.25 | 85% |
| BGE-M3 | 25 | 18 | 57 | −0.32 | 85% |
| Kanana-2-1.3B | 24 | 18 | 58 | −0.34 | 70% |
| Qwen3-Embedding-4B | 21 | 21 | 58 | −0.37 | 55% |
| Korean Snowflake Arctic Embed | 22 | 15 | 63 | −0.41 | 75% |
| BM25, reply-only baseline | 21 | 16 | 63 | −0.42 | 70% |
| KURE-v1 | 20 | 13 | 67 | −0.47 | 75% |
| Harrier-0.6B | 16 | 20 | 64 | −0.48 | 55% |
| KURE-v2 | 19 | 9 | 72 | −0.53 | 60% |

Analysis prompts:

- All mean ratings are negative; even the highest-ranked model has more Bad than Good results.
- E5 and BGE-M3 have at least one Good result on 17 of 20 chats, while most individual slots remain Bad. Candidate availability and overall list quality tell different stories.
- Qwen3-Embedding-0.6B, E5-large, and BGE-M3 were selected by mean rating. Different metrics would not produce an identical ordering.
- The larger Qwen embedder did not outperform the smaller one in this sample. Keep the claim local to this study.
- General Korean retrieval rankings or model size do not determine this small task-specific ordering.
- Small differences among the leaders are descriptive, without a broad superiority or significance claim.
- Context changed all top-five orders in saved A/B rankings, but ranking sensitivity alone does not establish an improvement in suitability.

### E. Inspect annotation and recommendation failures

Keep separate evidence sources separate: the eight-row annotation audit is an assistant-led visual review, while the retrieval leaderboard is human rating.

| Failure category | Existing evidence / example to develop | What it can support |
| --- | --- | --- |
| OCR or stylized text misread | Cropped caption; `마따끄..` transcribed as `마따고..` | The text representation can begin with incorrect content |
| Object/action hallucination | RAM interpreted as banknotes; invented tears in a GIF | A wrong premise can propagate into tags and ten examples |
| Sender-direction mismatch | Comforting someone versus expressing one's own sadness | Topic/emotion overlap can miss the sender's intended reaction |
| Unsupported emotional intensity | Mild exasperation expanded into hostile examples | Generated usage may overstate tone |
| Repetitive synthetic messages | Near duplicates within records; repeated strings across stickers | More generated messages need not mean more independent usage coverage |
| Context-insensitive or surface match | Selected pilot cases; completed B ratings with saved results | Similar wording can retrieve a pragmatically unsuitable reaction |
| Community-specific meaning | Select a clearly supported meme case during prose writing | Literal interpretation may omit a conventional use; causal explanation still needs evidence |

- The eight-row audit sampled four static and four animated records from an earlier 5,087-row success snapshot: one broadly usable, three needing edits, four needing reannotation.
- Do not convert that small assistant review into dataset-wide accuracy or call it human evaluation.
- The human export has labels but no written negative reasons. A reason taxonomy requires inspecting the cases; do not invent counts for failure categories.
- Include at least one suitable recommendation and one failure from the same evaluated setup, rather than only selecting striking failures.

### F. Construct a context-sensitive evaluation pool

- After the initial random sample, investigate pairs where context should actually change the suitable reaction.
- Explain why a context-insensitive reply is a weak probe of contextual reasoning even if it is a valid general retrieval query.
- The supplied screening cache confirms all 60,744 eligible pairs in the final run, with 753 strong and 6,885 weak records retained: 7,638 in total. Section II.E introduces this dataset; this subsection explains how and why it was pruned.
- Outline the blind reply-only interpretation followed by context-aware judgment; repeated votes for candidate cases; invented few-shot examples; prompt/config-dependent cache.
- Preserve the comparison of judge settings, batching, reasoning effort, cost, and unstable labels in the full experiment appendix.
- The handoff reports roughly four acceptable examples in each of two 15-case spot checks. Disconnected message/reply pairs were a major false-positive source.
- Screening totals are now directly verified from the supplied file. A qualitative check of five strong and five weak records found remaining concerns, including inferred motives without clear evidence, a mistaken reply-only reading, and ordinary questions retained despite the judge's question rule. This small inspection is not an acceptance-rate estimate.
- All retained labels follow the stored majority-vote rule, but voting is repeated judgment by the same model rather than independent human annotation. Some retained records have mixed votes; agreement does not establish semantic correctness.
- Two retained IDs were already in the original 20-chat model-selection sample (`kakao-17889`, `kakao-61293`), and two were calibration examples (`kakao-24876`, `kakao-55906`). Track or exclude these if claiming an independent final test set. Do not silently change the source pool.
- Do not merge these candidates into the initial 20-chat results or claim the later evaluation is finished.

### G. Record completed scaling work separately from relevance results

- The shortlisted three models encoded reply-only and context-plus-reply queries for all 73,384 source rows: 146,280 distinct query texts.
- Saved metadata includes model revisions, prefixes, pooling, hashes, timing, truncation counts, and validation.
- Numerical regression checks compare recomputed rankings with the initial 20-query results; they measure numerical compatibility, not recommendation accuracy.
- This makes broader experiments possible. It does not mean all source conversations have human relevance labels or that a larger evaluation has already succeeded.
- Keep later running experiments out of result tables until their settings, outputs, and rating scope are frozen.

### H. SLM-assisted recommendation comparison — reserved for the ongoing run

- Keep this section in the final report, with outcomes explicitly pending until the run is complete.
- Describe the fixed context-sensitive evaluation subset and which reply/context inputs each system sees. Do not present the whole 7,638-pair pool as already evaluated.
- Compare the two implemented workflows and, if run, direct retrieval on the same record index. Keep the older model-selection results as a separate experiment.
- Apply a consistent suitability rubric to final selections. For `pick`, also inspect whether the top ten contained a suitable candidate before judging the selector's choice.
- Reserve a result table with condition, conversation count, final Good/Neutral/Bad counts, output failures, and measured latency. Leave the cells pending, rather than filling them with expectations.
- Inspect paired inputs or changed-context examples separately from aggregate scores; verify that a changed recommendation is an appropriate change.
- Include one success and one failure, the generated query/candidate information, and observed response time once those are recorded.
- Any result may improve, remain poor, or worsen. The conclusion must follow the measured comparison.

### I. Limitations of this evaluation

- One evaluator and 20 development conversations; no inter-rater agreement or independent final test estimate.
- Only the main B comparison and BM25 are fully rated; incomplete A/C ratings cannot support a full context or representation ablation.
- Popularity-ranked catalog and short-reply filtering restrict coverage.
- Source conversation quality and sticker-appropriate versus purely informational replies affect difficulty.
- Synthetic text repetitions and duplicate image IDs complicate diversity claims.
- Technical correctness of embeddings does not validate annotation semantics or recommendation quality.
- Generation/runtime timings come from different machines and workloads; no controlled end-to-end latency comparison is established here.
- The larger context pool is model-screened and still includes questionable examples. Neither the `strong` label nor the majority vote proves the human-intended meaning shifted.

## V. Related Work — Place the actual project in context

- Conversational sticker/GIF recommendation: what input it uses and how suitability is evaluated.
- Synthetic sticker descriptions and usage dialogues: how image observations become searchable text, and how errors are handled.
- Korean/multilingual embedding retrieval and late interaction: explain the mechanisms needed to understand the comparison.
- Meme interpretation and community knowledge: find evidence relevant to nonliteral meaning, cultural specificity, and evolving conventions.
- Existing draft leads include SRS, StickerConv, PerSRV, and PEPE. Verify the exact papers, methods, and bibliographic details before writing claims about them.
- Cite actual models and tools used. Keep configured-but-unrun systems out of the implementation claims.
- No new literature claims are established by this planning frame; primary-source verification belongs to the prose/reference pass.

## VI. Conclusion: Discussion — What we learned and what remains uncertain

### A. Summarize what the project established

- A traceable raw sticker collection and a partial structured synthetic annotation dataset.
- An exploratory process that exposed representation and annotation-design problems before scaling.
- A completed nine-model human-rated development comparison with a reproducible rubric and shortlist.
- In that comparison, suitable candidates appeared, but the recommendation lists still contained many unsuitable stickers.
- A context-sensitive conversation pool was constructed to focus later evaluation on the intended ambiguity problem.
- **Pending final paragraph:** summarize the SLM comparison only after its measured results are available. Keep the final conclusion provisional until then.

### B. Discuss why community meme stickers may be difficult

- Literal text and facial appearance can differ from a sticker's conventional use.
- Community-specific references and changing conventions may require knowledge absent from the image and prompt.
- Our annotation prompt deliberately avoided inventing identities and unsupported public usage. This reduces unsupported claims but may also omit culturally relevant information that is not directly visible.
- General Korean fluency does not by itself establish knowledge of a specific community's sticker practices.
- Treat limited training exposure, outdated meme knowledge, and less publicly documented usage as hypotheses. The current work does not measure model training data, knowledge recency, or Western-versus-Korean meme performance.
- The poor scores cannot be attributed entirely to meme culture: observed OCR, visual, annotation, query-quality, and representation errors offer additional explanations.

### C. Future work tied to observed problems

1. Review OCR, visual claims, sender intent, and example relevance separately; repair incorrect premises before generating more examples.
2. Add verified community usage evidence, with provenance and permission, rather than asking a model to guess a meme's history.
3. Human-check the existing context-sensitive pool and retain ordinary conversations as a comparison; keep development and final evaluation separate.
4. Use multiple evaluators, report disagreement, and define how ambiguous but acceptable uses are handled.
5. Complete matched A/B/C comparisons to separate model, context, and representation effects.
6. Test semantic deduplication, example diversity, richer animation inputs, and whether unsuitable situations need an abstain option.
7. After completing the current SLM experiment, test remaining selection strategies and personalization separately; neither should be treated as an established improvement in advance.

End with the practical lesson supported by this version: constructing a large searchable dataset is only one step; the difficult part is preserving the reaction someone means to convey and checking whether the resulting recommendation actually fits.

## Figure and table inventory — Keep everything before trimming

| Asset | Intended role | Existing material / work needed |
| --- | --- | --- |
| Same-reply, different-context illustration | Open the problem concretely | Invented example; adapt pilot idea |
| End-to-end development diagram | Connect collection, pilots, generation, retrieval, rating, context pruning, and SLM stage | Include implemented routes; mark results pending |
| Raw/synthetic/evaluation data table | Prevent count confusion | Counts above and saved source files |
| Five-pilot progression table | Show what each trial taught us | `docs/pilot-comparison.md` |
| Annotated sticker and GIF input strip | Explain schema and preprocessing | Select original/derived inputs; inspect before reproducing |
| Pilot-problem → schema-decision table | Explain why the dataset took this form | Section III.F |
| Thinking-mode case comparison | Show persistent error despite extra computation | Three-image trial reports; include sample-size qualification |
| Embedding/model settings table | Make comparison interpretable | Configurations and per-model run metadata |
| Human-evaluator screenshot and rubric | Explain blind rating and labels | Capture with identities hidden; avoid publishing source chat text without review |
| Good/Neutral/Bad stacked chart | Make the main quality distribution visible | Full ten-row table in IV.D |
| Success@5 alongside Bad rate | Contrast candidate availability and list quality | Same complete result table; label denominators |
| Successful and unsuccessful recommendation panels | Connect aggregate scores to actual behavior | Inspect saved results with original images and ratings |
| Annotation-error propagation panel | Show how one wrong observation spreads | Select from schema/thinking trials or eight-row audit |
| Context-query filtering flow and spot-check examples | Document evaluation-set development | Handoff plus underlying run artifacts when available |
| Two SLM workflow diagrams | Explain generation-before-retrieval and selection-after-retrieval | Current chat-server code; no outcome claim |
| SLM result table and context-sensitive example panel | Complete the final experimental stage | Reserved; populate after the ongoing run and ratings finish |

## Full-detail supplement / blog expansion material

Keep these details available now; placement can change during trimming:

- Crawler endpoints, ranking JSONP parsing, cookies, download/retry policy, extension detection, hashes, source snapshot and resume semantics.
- Pilot corpus/generation provenance, all eight Pilot 1 routes, pilot screenshots, E5 A/B query set, historical prompt failures and small timing observations.
- Pilot 5 weights, cutoff definitions, weighted RRF, complete-linkage clustering, representative selection, and cluster-size weighting.
- Exact static/GIF prompts, permitted emotion vocabulary, schema checks, corrective retry examples, and source versus input hashes.
- Strata app/API settings, reported model identity, hardware evidence, three-image schema/thinking trials, staged selections, session timing definitions, write/restart recovery, and partial export coverage.
- Embedding prefixes, pooling, dimensions, dtypes, truncation, vector/document counts, token offsets, split metadata, shared example strings, and validation results.
- Sampling code, condition definitions, full human rubric, rating reuse, per-condition completeness, metric equations, and shortlist rules.
- Kakao source revision/hash, candidate-filter prompts and development checks, judge variants, reported cost caveats, and full-query encoding metadata.
- SLM prompts, record serialization, retrieval candidates, selection constraints, final evaluation subset, output errors, and measured latency when available.
- Related-work references, resource links, reproduction commands, recording link, and final PDF layout checks.

## Evidence map for drafting

| Material | Owning repository sources |
| --- | --- |
| Original collection | `AGENTS.md`, `crawler/README.md`, `crawler/crawl_dccon.py`, source summary copied into `experiments/results/inspection/strata-2026-11-30/audit.json` |
| Pilot progression | `docs/pilot-comparison.md`, `docs/2026-11-23-to-24-worklog.md`, `experiments/pilot1/2026-11-23-search-experiments.md`, Pilot 2–5 READMEs/results |
| Pilot-to-schema decisions | `docs/final-dataset-sample.md`, `experiments/tagging/final_prompt.md`, tagging/generation scripts |
| Local generation and scaling | `docs/strata-labeling-trial.md`, `docs/strata-1000-batch.md`, `docs/strata-additional-2000.md`, `docs/strata-full-dataset.md`, `datasets/strata-2026-11-30/run-report.md` |
| Thinking trials | `docs/strata-thinking-test.md`, `datasets/strata-2026-11-30/thinking-trials.md` |
| Frozen annotation counts and provenance | `datasets/strata-2026-11-30/summary.json`, `annotations.jsonl`, `model-settings.json`, `prompts.jsonl`, `run-metrics.json` |
| Annotation quality examples | `datasets/strata-2026-11-30/quality-audit.md`, `quality-audit.json`; distinct from human retrieval evaluation |
| Embedding setup and inspection | `experiments/configs/embedders.yaml`, `common.yaml`, `experiments/scripts/embed.py`, `experiments/results/embeddings/`, saved inspection `audit.json` |
| Query sampling and A/B/C rankings | `experiments/scripts/search.py`, `runs/search/queries-20/results.jsonl` |
| Human evaluation and model selection | `experiments/human_eval/README.md`, `app.py`, `experiments/results/human-eval/queries-20/human-feedback.json`, `top3-selection.json` |
| Context-sensitive candidate mining | Supplied local `labels.jsonl` (SHA-256 recorded in `context-set-inspection.json`), `experiments/handoff-kakao-filter.md`, `experiments/scripts/filter_kakao.py` |
| Full query encoding | `experiments/README.md`, `experiments/scripts/embed_kakao.py`, `experiments/results/kakao-embeddings/full/` |
| Pending SLM methods/results | `experiments/scripts/chat_server.py`, `experiments/chat/index.html`, `experiments/todo-slm-chat.md`; freeze actual run settings/results when available |

## Writing pass after this frame

1. Write the collection → pilots → annotation-design → local generation narrative first, keeping the reasons for each transition.
2. Write experiment setup and the completed human results from the frozen files, with A/C and later experiments clearly separated.
3. Inspect specific images/annotations and retrieved results before assigning failure explanations.
4. Verify related work and separate observed findings from cultural/training-data hypotheses.
5. Write the introduction, abstract, and conclusion around the findings that remain supported.
6. Fill the reserved SLM methods/evaluation sections as the ongoing experiments finish, then trim repetition and move excess implementation detail to the supplement/blog.
7. Convert the agreed structure into the LaTeX draft, add figures/references/recording, compile, and inspect the final pages. Do not infer page-count compliance from the outline.
