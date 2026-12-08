# Read the Room: Building and Evaluating Korean Meme Sticker Retrieval

**English** · [한국어](README.ko.md)

**Members**

- Shin Yunsu, Department of Information Systems, Hanyang University, ynsu102@gmail.com
- Yeo Dakyum, Department of Information Systems, Hanyang University, yeodakyum@gmail.com

## Table of contents

- [I. Introduction](#i-introduction)
- [II. Datasets](#ii-datasets)
- [III. Methodology](#iii-methodology)
- [IV. Evaluation & Analysis](#iv-evaluation--analysis)
- [V. Related Work](#v-related-work)
- [VI. Conclusion: Discussion](#vi-conclusion-discussion)
- [References](#references)
- [Technical appendices](docs/final/appendices.tex)

**Video or audio** · Recording link pending.

[IEEE-format PDF](docs/submission/read-the-room.pdf) · [LaTeX source](docs/final/final-blog-structure.tex) · [Dataset access](docs/PUBLIC_DATASET_ACCESS.md)

The PDF and its LaTeX source are the version submitted before the final comparison was run, so they still describe that comparison as planned.

<details>
<summary>Build the PDF</summary>

Use a TeX installation with XeLaTeX, IEEEtran, xeCJK, and the TeX Gyre fonts. Install Noto Sans CJK KR for the Korean text. The source also supports Apple SD Gothic Neo on macOS.

```sh
cd docs/final
latexmk -xelatex final-blog-structure.tex
```

</details>

We built a sticker recommender for Korean chats using DCCON, the meme stickers people make for DCInside. We collected 8,218 images from the site’s weekly top 100 packages, then ran five pilots to figure out how to describe each sticker and search for it. A local vision language model annotated 6,504 stickers and wrote ten example replies for each. We tested nine embedding models on 20 Kakao conversations. Some models found a good sticker in 17 of the 20 chats, but even the best scoring model returned more bad suggestions than good ones. That led us to build a set of conversations where context can change the meaning of a reply. We then compared random choice, reply-only search, search with the whole conversation, and two versions in which a small language model (SLM) writes a sticker record to search with, the second also letting the SLM choose among the ten closest stickers. Two Claude models rated the returned stickers from their images on 40 context-sensitive Kakao conversations and 48 constructed ones, and every search method was rated Good more often than random choice. On the constructed set, adding the raw conversation to the query lowered the Good rate from 48% to 24%, while the SLM versions reached 40% and 48% without exceeding reply-only search; on the Kakao sample they lowered the Bad rate from about 50% to about 20% and left the Good rate about the same.

## I. Introduction

Consider two conversations. In one, a friend announces that they received a scholarship. In the other, they say their assignment file disappeared shortly before the deadline. A reply such as “미쳤다 ㅋㅋ”—roughly “that’s insane”—could appear in either conversation. A celebratory sticker might fit the first exchange, while a shocked or sympathetic sticker would be more appropriate for the second.

![The same Korean reply conveys celebration in one chat and sympathy or shock in the other](docs/blog/en/same_message.png)

The previous message tells us how to read the reply. In the scholarship chat, “미쳤다 ㅋㅋ” is a way to celebrate with a friend. In the lost-file chat, it can show shock or sympathy.

Text search based on tags works when artists label individual stickers with useful descriptions of their reactions. DCCON’s public listings give us package-level tags and sticker titles, but they do not consistently tell us how each image is meant to be used. A caption or a smile can still leave us guessing whether the sticker is sincere or sarcastic. We therefore needed to describe the stickers ourselves before we could search them by reaction.

Our goal is to recommend a sticker that fits a message within its conversation. The input is the other person’s message together with the reply the user intends to send. The output is a sticker from a fixed catalog. Several stickers may be suitable, and a recommendation can be topically related while still expressing the wrong reaction.

We started by downloading the stickers and running small pilots to see what made them easier to search. We used a local vision language model to write the annotations, compared nine embedding models, and rated the results by hand. The results helped us design a final comparison that tests how much context and a small language model can help. We then ran that comparison, with two Claude models judging the stickers it returned.

![Five project stages, from collecting the catalog to the final comparison](docs/blog/en/fig2-progression.png)

Each stage lists what it produced and, at the bottom, what it taught us or, for the final comparison, the question it asks.

The project asks four main questions:

1. How should we describe meme stickers so we can find one that fits a conversation?

2. What useful information and errors emerge from synthetic annotation?

3. How well do different embedding models retrieve suitable stickers?

4. Can an SLM improve recommendations by interpreting the conversation before retrieval or selecting among retrieved candidates?

## II. Datasets

### A. Collecting the Original Sticker Catalog

We wrote a [Python crawler](crawler/crawl_dccon.py) that reads DCInside’s weekly DCCON ranking API, takes the top 100 packages, and fetches the full sticker list for each package. It then downloads each listed image from DCInside’s image server.

For each package, we saved its title, description, creator name, and tags when available. For each sticker, we saved the original image and a record with its title, package ID, source URL, and image properties. We used Pillow to identify the image format and record GIF frame timings, and SHA-256 hashes to find identical files.

The [November 12, 2026 snapshot](docs/PUBLIC_DATASET_ACCESS.md) contains the following:

| Property | Count |
| --- | ---: |
| Packages | 100 |
| Sticker records | 8,245 |
| Successful image downloads | 8,218 |
| Failed image downloads | 27 |
| Unique image hashes among successful downloads | 8,052 |

The downloaded catalog provided the source material, but its metadata was insufficient for conversational recommendation. Package names and individual sticker titles often identify a collection or act as internal labels. They do not consistently explain what a sticker means or when someone would send it.

### B. Turning the Images into Searchable Text

We used a vision model to describe what each sticker shows and suggest what someone might mean by sending it. This gave us a way to search the image collection using Korean chat text.

Each sticker’s record links back to the original image and holds its visible caption, visual description, likely reactions, usage contexts, and example messages. The retrieval system can embed these text fields and return the corresponding image.

We wanted those documents to describe more than appearance. A description such as “a character holding out its arms” identifies visible content, while “comforting a friend” describes a possible conversational use. An example message such as “I’ll be here for you” connects that use to the kind of language someone might actually send. Keeping these fields separate allowed us to investigate which representation worked better for retrieval.

The pilots helped us develop this distinction. Searches based on descriptions or similar words sometimes returned stickers expressing the wrong reaction. Emotion matching also proved insufficient: expressing one’s own sadness and comforting another person can involve similar emotional vocabulary while requiring different stickers. These observations motivated explicit sender intent, suitable and unsuitable contexts, tone, and sender-perspective examples.

Annotation also moved image interpretation into an offline preparation stage. Once generated, the textual records could be cached and reused across embedding models and conversations. Runtime retrieval could search these records without asking a vision model to inspect the entire catalog for every query. The original images remained linked to the records for display and evaluation.

We did not use these annotations to train the embedding models. We encoded them as searchable documents using pretrained models. The synthetic messages describe possible uses of each sticker; they are not observed conversation–sticker pairs or evaluation ground truth.

This approach introduces its own dependency: retrieval can only use the meaning preserved in the annotation. An OCR error, incorrect visual interpretation, or unsupported usage assumption can propagate into the generated examples and influence later recommendations. We therefore retained the original images, generation provenance, and uncertainty fields, and evaluated recommendations against the images themselves.

The annotation prompt, preprocessing procedure, and generation settings are provided in [Appendices A and B](docs/final/appendices.tex).

### C. Exploratory Pilots

The pilots were used to develop the dataset and experiment design. They involved different sticker subsets and retrieval procedures, so their individual results should be read as exploratory observations.

| Pilot | Data | Main investigation |
| --- | --- | --- |
| 1 | 378 annotated stickers | Descriptions, examples, situations, conversational context, image retrieval, and generated queries |
| 2 | 32-image trial, expanded to 320 stickers | Image-grounded annotations, direct retrieval, query generation, and candidate selection |
| 3 | 320 stickers with 9,600 example messages | Example-based retrieval, encoder comparison, and emotion signals |
| 4 | 32 individually inspected stickers with 960 examples | Example diversity, aggregation, and similarity cutoffs |
| 5 | 320 stickers with several annotation fields | Weighted signals, rank fusion, and example clustering |

#### Pilot 1: deciding what to search

We initially used multilingual E5-small to embed image descriptions, caption text, and usage tags. We then indexed individual example replies and usage situations separately. Each of those collections contained 1,890 entries.

We also explored SigLIP 2 image retrieval, adding preceding conversation text to queries, and generating reaction or visual descriptions with a local Qwen3.5-2B model. The interface displayed the text responsible for a match, making it possible to inspect why different routes returned different stickers.

One case illustrated the representation problem. A message expressing surprise at someone’s success retrieved an apologetic sticker first. When the query was manually rewritten as admiration and congratulations, a praising sticker became the top result. This suggested that a description of the intended reaction could be a useful search input.

#### Pilot 2: grounding annotations in images

We next generated annotations from the original images, beginning with 32 stickers and expanding to 320 across 100 packages. The larger subset contained 160 static images and 160 GIFs.

The annotation separated visible text, visual description, reaction intent, supporting evidence, and uncertainty. GIFs were represented by five frames sampled across playback time. This gave the model access to changes that a first-frame preview could miss.

Using the same annotation index, we compared direct conversation retrieval, SLM-generated queries, and SLM selection from the ten retrieved candidates. These trials exposed both useful behavior and substantial errors. In a comfort example, a generated query retrieved a hugging sticker that direct retrieval had missed. Candidate selection could nevertheless choose an inappropriate sticker, and the model sometimes selected something even when the input was an informational announcement.

A separate 24-query comparison tested multilingual E5-small against a Korean-tuned version. The rankings changed, but the outcomes on slang and contextual examples were mixed.

#### Pilot 3: examples and emotion signals

We brought the earlier routes into one interface and generated 30 Korean example messages for each of 320 stickers, producing 9,600 examples. We compared E5-small and KURE-v3 and explored aggregating example similarities.

An additional route used a KOTE emotion classifier on the input and rewarded overlap with sticker emotion tags. This made emotion contributions visible, but also exposed a limitation: two messages can share an emotion while requiring different reactions. Expressing one’s own sadness and comforting another person are different conversational acts.

#### Pilot 4: repetition and cutoffs

For 16 static stickers and 16 GIFs inspected individually, we prepared 960 example messages. The interface displayed all 32 sticker ranks, each sticker’s closest example, and the number of examples contributing to its score.

Similarity cutoffs behaved differently across encoders. In one recorded trial, a cutoff of 0.85 counted 53 example matches with E5 and none with KURE-v3. This showed why raw similarity thresholds should be interpreted within the encoder that produced them.

A separate attempt to generate 30 examples per sticker with a vision model stopped after two saved checkpoints because of validation problems, including repeated examples.

#### Pilot 5: combining signals

We combined example similarity, emotion overlap, image text, reaction intent, and visual description. The interface exposed weighted sums, weighted reciprocal-rank fusion, per-signal cutoffs, and clustering of similar examples.

These tools helped explain how particular signals affected a ranking. They did not establish optimal weights. For example, an emotion match could raise a sticker whose specific situation was inappropriate for the reply.

Together, the pilots motivated a dataset that preserved several kinds of information independently, made sender intent explicit, and recorded uncertainty and generation provenance.

See the [Pilot 1 panels and follow-up trials](docs/pilot-comparison.md#pilot-1--search-over-synthetic-annotations).

### D. Annotation Schema

The final annotation format contains the following fields:

| Field | Purpose |
| --- | --- |
| image_text | Text visibly present in the image |
| visual | Observable appearance and sampled animation changes |
| reactions | Reaction intents and supporting evidence |
| emotions | Optional emotion labels with evidence |
| usage | Sender intent, suitable contexts, unsuitable contexts, and tone |
| examples | Ten synthetic messages from the sticker sender’s perspective |
| uncertain | Ambiguous observations or interpretations |

The distinction between observation and interpretation was important. A visible caption or object belongs to the image evidence. Sarcasm, affection, or frustration is an interpretation that should be supported by that evidence.

We also made the sender’s perspective explicit. A comforting sticker should receive examples that convey comfort, rather than examples describing the recipient’s distress.

The final prompt allowed zero to three emotion labels instead of forcing every sticker to receive three. Labels were selected by the vision model from a 43-label KOTE vocabulary. They were not KOTE classifier probabilities.

We reduced the production example count from 30 to ten and added instructions and checks against repetition. This was a generation-design decision; we did not establish that ten examples outperform thirty.

### E. Generating the Annotations Locally

We ran SC117’s abliterated IQ3_S build of Qwen3.8-Flash-Next. DCCONs often rely on rough slang, teasing, and strong reactions, so we chose this build in the hope that it would write examples closer to how people actually talk online. [SC117 model card](https://huggingface.co/SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF)

We used Strata to run the quantized vision model on our desktop and give our Python scripts a local API for sending images and saving the responses.

The generation machine used an AMD Ryzen 9 5950X, approximately 64 GB of RAM, and an NVIDIA RTX 3090 with 24 GB of VRAM. Static images were converted into RGB PNG inputs with transparency composited onto white. Animated inputs were five-frame strips sampled at 0%, 25%, 50%, 75%, and 100% of playback time.

Before scaling, we ran small schema trials and revised the prompt based on observed errors. Separate high- and low-thinking tests examined three images. Additional reasoning did not resolve every recognition error: RAM modules continued to be interpreted as banknotes, which then led to money-related usage examples. We subsequently continued the main generation with thinking disabled.

The production procedure used sequential requests, temperature zero, and a 3,000-token output limit. Validation checked JSON structure, permitted emotion labels, field counts, the required ten examples, and certain forms of repetition. Failed outputs could be retried, with original responses and errors retained.

The main annotation runs took about 33 hours and 24 minutes of recorded worker time across multiple sessions. About 63 hours elapsed from the start of the first run to the last saved result, including pauses and restarts. The median time per successful image was 14 seconds, including preparation and retries. [Generation run report](datasets/strata-2026-11-30/run-report.md#how-long-did-it-take)

We planned to annotate all 8,218 downloaded images, but the computer running the model failed before the batch finished. We used the 6,504 completed records as the catalog for the retrieval experiments.

| Property | Count |
| --- | ---: |
| Annotated sticker records | 6,504 |
| Static records | 3,953 |
| Animated records | 2,551 |
| Unique image hashes | 6,369 |
| Synthetic example-message occurrences | 65,040 |
| Distinct example strings | 46,999 |

![Catalog and annotation counts, annotation coverage, and the most frequent emotion labels](docs/blog/en/fig3-dataset.png)

The panels show the annotation status of the 8,218 downloaded images, the split of annotated records into static and animated stickers, and the number of records carrying each of the twelve most frequent of the 43 emotion labels (a record can carry up to three).

The [published annotation snapshot](datasets/strata-2026-11-30) contains the original prompts, settings, and provenance. The records passed format checks. We discuss examples of incorrect captions, visual descriptions, and suggested uses in Section IV.B.

### F. Conversation Data

Evaluation conversations came from the [KakaoChatData repository](https://github.com/Ludobico/KakaoChatData). The pinned source contains 73,384 message–reply pairs. Our scripts treat req as the other person’s message and res as the user’s reply.

We first used a small random sample for model selection. We later screened the source for cases where the preceding message changes the interpretation of the reply. These two conversation sets serve different purposes: the first supports development, while the second targets the central context question.

The final comparison added a third set: 48 conversations constructed for this project ([test-cases.jsonl](experiments/chat/test-cases.jsonl)). We added them for two reasons. The Kakao source carries no license for redistribution, so this report does not quote its conversations, while the constructed conversations can be published and shown as examples. They also allow a controlled contrast. Thirty-two of them form 16 contrast pairs: in each pair the same final reply follows two contexts that call for opposite reactions, such as sincere and sarcastic praise for “그래 잘했다” (“well, good job”). The other 16 cover one everyday reaction each, such as greeting, thanks, apology, comfort, or congratulation. Twenty-five conversations have three turns and 23 have four.

A language model (Claude Opus) wrote these conversations in a separate session that was given only the task description, after the SLM prompts had been fixed. It saw neither those prompts nor any system output. Each conversation has an English gloss and a one-sentence intended reaction, which neither the recommendation methods nor the model judges of Section III.E saw. No person reviewed the conversations.

## III. Methodology

### A. Embedding Models and Representations

We compared nine embedding models:

- KURE-v1.

- Korean Snowflake Arctic Embed.

- Kanana-2-1.3B.

- BGE-M3.

- Multilingual E5-large.

- Harrier-0.6B.

- Qwen3-Embedding-0.6B.

- Qwen3-Embedding-4B.

- KURE-v2.

The models were used without task-specific fine-tuning. Eight followed a single-vector retrieval route, while KURE-v2 used token-level late interaction.

We prepared two document representations. The example representation indexed each distinct synthetic message separately and assigned a sticker the score of its best-matching example. The reaction representation created one document per sticker from sender intent, suitable contexts, tone, and emotion labels.

Model-specific prefixes and pooling were preserved. The pipeline used a 512-token limit and stored float16 vectors. Dense retrieval used normalized vectors and inner-product scoring.

The initial search conditions were:

| Condition | Query | Indexed representation |
| --- | --- | --- |
| A | Reply only | Examples |
| B | Preceding message and reply | Examples |
| C | Preceding message and reply | Reaction document |

We also included BM25 using reply text against the examples grouped under each sticker.

### B. Development Sample and Human Evaluation

The initial sample contained 20 conversation pairs selected with seed 1113. Eligible replies contained between two and 40 characters and did not include the slash delimiter used in some source rows.

Each system returned five stickers from the full annotated catalog. The completed main evaluation covered condition B for all nine embedding models and the reply-only BM25 baseline.

A local blind evaluator displayed the conversation and original sticker images. Model identities, similarity scores, generated descriptions, and synthetic examples were hidden during rating. GIFs could be played before judgment.

The rubric was:

- Good (+1): naturally fits the reply in context.

- Neutral (0): neither clearly fitting nor clearly wrong.

- Bad (−1): awkward, conflicting, or inappropriate.

The same conversation and byte-identical image reused one rating for the same evaluator. Each retrieved position still contributed to its system’s score.

The primary score was:

$$
\text{Mean rating}=\frac{\text{Good}-\text{Bad}}{\text{Rated sticker positions}}.
$$

We also reported Bad rate and Success@5, the fraction of fully rated conversations with at least one Good result among five. This is distinct from Recall@5 because we did not label every relevant sticker in the catalog.

The completed comparison contains 1,000 rated positions from one evaluator. Since these conversations were used to select models, they form a development set.

### C. Selecting Context-Sensitive Conversations

A random sample can contain many replies whose meaning is already clear. Such examples provide limited evidence about whether a system benefits from context.

We therefore screened eligible Kakao pairs through two stages. First, a judge interpreted the reply alone. Second, it interpreted the reply with the preceding message and assessed whether the appropriate reaction changed.

The labels were:

- Strong: the reply-only interpretation would lead to an unsuitable reaction in context.

- Weak: context clarifies an ambiguous reaction or changes its tone or intensity.

- Same: context does not materially change the appropriate reaction.

- None: the judge finds no suitable sticker use in the exchange.

The final screening run used the recorded Claude Haiku 5.5 model with reasoning effort set to none. Potential retained cases received repeated judgments, with the stored majority determining the final label.

| Label | Pairs |
| --- | ---: |
| Strong | 753 |
| Weak | 6,885 |
| Same | 38,840 |
| None | 14,266 |
| Total screened | 60,744 |
| Retained: Strong + Weak | 7,638 |

The retained pool represents 12.57% of screened pairs. It compares the interpretation of a reply without and with context. It does not generally contain deliberately constructed pairs where an identical reply is placed under two alternative preceding messages.

These labels remain model judgments. Inspection found questionable retained cases, including unsupported interpretations and disconnected message–reply pairs. The pool therefore requires review. The 40 pairs drawn from it for the final comparison (Section III.D) have not yet been reviewed by a person.

### D. Final Five-Condition Comparison

The final comparison tests five planned recommendation methods and one additional condition on the same conversations. Each method returns one sticker per conversation.

It uses two conversation sets. The context-sensitive Kakao sample contains 40 message–reply pairs drawn with seed 1113 from the retained pool of Section III.C, 20 labelled strong and 20 labelled weak. Eligible pairs had a reply of two to 40 characters and no slash delimiter in either message, which left 753 strong and 6,883 weak pairs. Each of these conversations has two turns: the other person’s message and the user’s reply. No person reviewed the sample, and its text is not published. The second set is the 48 constructed conversations of Section II.F. Nine further conversations ([dev-cases.jsonl](experiments/chat/dev-cases.jsonl)) were used while the SLM prompts were written; they are not part of the comparison.

Every embedding method searches the same index, built once per embedder. The index holds one document per sticker, made from the whole annotation record in this order: sender intent, suitable contexts, contexts to avoid, tone, reactions with their evidence, emotions with their evidence, example messages, text in the image, and visual description. We call it the record index. It is the richer record index of the local prototype, and it differs from the earlier specification of this comparison, which named the example-text index of Section III.A. Neither the example index nor the reaction-document index was used in the final comparison. Because all embedding methods still share one index, they differ only in the query and in whether the SLM selects.

The embedders are the three selected in Section IV.C: [BGE-M3](https://arxiv.org/abs/2402.03216), [multilingual E5-large](https://arxiv.org/abs/2402.05672), and [Qwen3-Embedding-0.6B](https://arxiv.org/abs/2506.05176), each with its own prefixes or instructions and pooling as in Section III.A. A conversation is encoded as a query. A sticker record, whether from the catalog or written by the SLM, is encoded as a document.

The SLM is Qwen3.5-4B in the ggml-org GGUF build at Q8_0 quantization, served by the [llama.cpp](https://github.com/ggml-org/llama.cpp) server in Docker (build 13043) on one NVIDIA RTX A6000. Reasoning was off, the temperature was zero, and the output was constrained by a JSON schema, with an 8,192-token context and at most 1,024 new tokens for a record and 256 for a selection. The SLM receives the last six turns of the conversation. The prompts are in the “SLM Recommendation Prompts” section of the [technical appendices](docs/final/appendices.tex); the settings table there describes the earlier laptop prototype (Q4_K_M) and does not apply to this run.

| Method | Procedure | Final output |
| --- | --- | --- |
| Random | Draw uniformly from the 6,504-sticker catalog with seed 1113, three draws per conversation | One sampled sticker per draw |
| Reply-only embedding | Embed only the user’s last message and search the record index | Highest-ranked sticker |
| Context-aware embedding | Embed the whole conversation, with speaker labels and all turns, against the same index | Highest-ranked sticker |
| Generated query + embedding | The SLM writes a full sticker record for an imagined sticker that would fit the conversation; the record is embedded like a catalog record | Highest-ranked sticker |
| Generated query + embedding + SLM selection | Take the ten stickers nearest to the same generated record, then ask the SLM to choose | One selected candidate |
| *Additional:* Context-aware embedding + SLM selection | Take the ten stickers nearest to the conversation text, then ask the SLM to choose | One selected candidate |

The generated query is a full sticker record: the SLM reads the conversation and fills in the same fields as a catalog annotation for a sticker that would fit. When selecting, the SLM sees the conversation and each candidate’s sender intent, suitable contexts, tone, emotions, and image text.

The comparisons address successive questions. Random selection establishes a basic reference. Reply-only retrieval tests semantic matching. Adding context tests whether the preceding message helps. Generated queries test explicit interpretation of the intended reaction. The final selection stage tests whether the SLM can improve the choice among retrieved candidates.

The two generated-query methods share one generated record and its ten nearest candidates. One returns the nearest candidate; the other lets the SLM choose among the same ten. This keeps query generation fixed when evaluating selection.

The last row is not one of the five planned methods. It is the second workflow of the local demo page, and we report it as an additional condition. It shares its ten candidates with context-aware embedding in the same way. The demo’s first workflow is generated query + embedding. The fifth method extends the prototype by applying selection to candidates retrieved from the generated query.

Every method other than Random was run once per embedder: 88 conversations × 3 embedders = 264 requests per method. The requests were sent in the same order in each of the three sessions, with one server restart per embedder. Random draws three stickers per conversation, so every method has three outputs per conversation.

![How each compared method builds its query and final answer around the shared record index](docs/blog/en/fig5-workflows.png)

Blue steps embed text with one of the three embedders, orange steps call the SLM, and every embedding method searches the same per-embedder record index of 6,504 stickers.

The [demo page](experiments/chat/index.html) shows the two workflows side by side for a conversation the user types as alternating turns. Workflow 1 shows the SLM’s record and the five nearest stickers. Workflow 2 shows the ten nearest stickers to the conversation, the one the SLM selected, and its stated reason. The screenshot below uses one of the nine prompt-development conversations; it illustrates the interface and is not a result.

![The demo page showing both workflows for one conversation](docs/blog/demo.png)

For the conversation “나 또 1등함” / “이번에도 공부 하나도 안 했는데” / “와 대단하다” (“I came first again” / “And I didn’t study at all this time either” / “Wow, impressive”), workflow 1 returned a sincere-praise sticker after 3,380 ms of SLM time, and workflow 2 selected its eighth candidate after 946 ms and gave sarcasm as the reason.

### E. Model-Based and Human Evaluation

Two model judges rated the final comparison: Claude Opus 5.5 and Claude Sonnet 5.5, run as Claude Code subagents with default settings on December 8, 2026. Each judge’s work was split over seven independent sessions, four for the constructed set and three for the Kakao sample, each covering 12 to 14 conversations.

The judges rated images of rating sheets. A sheet shows the conversation text with the reply to be sent marked, followed by the stickers the methods returned for that conversation, shuffled and numbered, eight per sheet; a conversation with more stickers continues on further sheets. A still sticker is shown as one image and an animated sticker as three frames in order: first, middle, and last. Byte-identical images received one number, so each judge gave one rating per distinct image, and that rating counts for every method that returned the image. The judges saw no method names, similarity scores, annotations, screening labels or rationales, and no intended reactions. There were 268 sheets, 147 for the constructed set and 121 for the Kakao sample.

The prompt is the proposed judge prompt of the [technical appendices](docs/final/appendices.tex), changed only to describe the sheets: several numbered stickers per conversation and three frames per animation. The exact text is `JUDGE_PROMPT` in [evaluate.py](experiments/chat/evaluate.py). It uses the Good/Neutral/Bad rubric of Section III.B, asks for a reason and the visual evidence behind each label, and provides an assessment-failure label for images that cannot be judged.

Judging the original image is important because the generated annotation may itself be wrong. Evaluating only that annotation could reward a recommendation for reproducing an earlier error.

Each judge rated 1,034 stickers for the constructed set and 873 for the Kakao sample. For BGE-M3 these include all ten candidates of the generated-query list for every conversation. This separates retrieval failures from failures to choose a suitable available candidate. We rated full candidate lists for BGE-M3 only, to limit the number of ratings.

The measures are Good rate, Bad rate, mean rating (Good minus Bad, divided by the number of outputs, as in Section III.B), output failures, and time per request. A conversation for which a method returned no sticker stays in the denominator as neither Good nor Bad and is counted as an output failure. Strong and weak Kakao cases, and paired and single constructed conversations, are reported separately. The 95% intervals are percentile bootstrap intervals over conversations, with 2,000 resamples and seed 1113. Time is measured on the server with requests sent one at a time. For the generated-query methods it is the SLM record time plus the search time, and selection adds the selection call. Random calls no model.

We report each judge separately and a pooled view. In the pooled view every judge’s label counts once, so a pooled rate is the average of the two judges’ rates. Where a measure needs one verdict per sticker, such as whether both stickers of a contrast pair were Good or whether a Good sticker was among the ten candidates, pooled Good means that both judges said Good. Agreement between the judges is reported as the share of stickers given the same label and as Cohen’s kappa.

Human evaluation of the final comparison was planned but has not been done: no person has rated these sheets. The same sheets can be rated by people. A file `ratings-<name>.<part>.json` placed next to the judges’ files is scored by the same script as one more judge.

## IV. Evaluation & Analysis

### A. What the Pilots Revealed

The pilots repeatedly exposed a gap between textual similarity and conversational suitability.

A description search could retrieve an apology for a message expressing admiration. Example search could match similar phrases used in different situations. Emotion overlap could promote a sticker whose specific meaning did not fit the exchange.

Generated queries sometimes helped by describing the required reaction explicitly. They also introduced errors, including omitted intent, speaker confusion, invented visual details, and repetition of prompt examples.

Candidate selection had a different limitation. It could only choose among retrieved candidates, and it sometimes chose an inappropriate sticker even when the prompt allowed no selection.

### B. Annotation Quality

A saved assistant-led visual audit examined eight successful records from an earlier generation snapshot. All eight passed structural validation. One was considered broadly usable for exploratory retrieval, three required edits, and four required reannotation.

The sample is too small to estimate dataset-wide accuracy, and it was not a human expert evaluation. Its value lies in the concrete error patterns:

- Stylized or cropped text was transcribed incorrectly.

- Objects and actions were misidentified.

- Animation changes were invented from sparse frames.

- Emotion labels exceeded the visible evidence.

- Synthetic examples repeated one meaning or inherited an incorrect interpretation.

One mistaken observation could propagate through the entire record. If an object was interpreted as money, the reaction labels, suitable contexts, and ten examples could all become money-related. A valid JSON record could therefore encode a coherent but incorrect interpretation.

![Two annotation records from the audit, one judged usable and one with a visual error](docs/blog/en/fig4-record.png)

Field values are translated for the figure: record (a) was judged usable for exploratory retrieval, while in record (b) the model described the hand as squashing the character’s cheeks when it holds the body, and that error carried into the reaction, an emotion label, and the example messages.

### C. Initial Embedding Results

The [saved development leaderboard](experiments/results/human-eval/queries-20/top3-selection.json) contains the following results. Each row contains 100 rated positions across 20 conversations.

| System | Good | Neutral | Bad | Mean rating | Success@5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3-Embedding-0.6B | 29 | 19 | 52 | −0.23 | 75% |
| Multilingual E5-large | 29 | 17 | 54 | −0.25 | 85% |
| BGE-M3 | 25 | 18 | 57 | −0.32 | 85% |
| Kanana-2-1.3B | 24 | 18 | 58 | −0.34 | 70% |
| Qwen3-Embedding-4B | 21 | 21 | 58 | −0.37 | 55% |
| Korean Snowflake Arctic Embed | 22 | 15 | 63 | −0.41 | 75% |
| BM25 | 21 | 16 | 63 | −0.42 | 70% |
| KURE-v1 | 20 | 13 | 67 | −0.47 | 75% |
| Harrier-0.6B | 16 | 20 | 64 | −0.48 | 55% |
| KURE-v2 | 19 | 9 | 72 | −0.53 | 60% |

![Good, Neutral, and Bad ratings for each embedding model and BM25](docs/final/figures/development-ratings.png)

Each bar represents 100 rated sticker positions across 20 conversations.

All embedding rows use context-plus-reply queries against examples. BM25 uses reply-only input, so its comparison with the embedding systems changes both the retrieval method and the query input.

Qwen3-Embedding-0.6B, multilingual E5-large, and BGE-M3 were selected by mean rating. This ordering applies to the development sample and rubric; it does not establish a general ranking of the models.

The most useful observation is the difference between candidate availability and list quality. E5-large and BGE-M3 each returned at least one Good result for 17 of 20 conversations. Nevertheless, 54% and 57% of their individual recommendations were Bad.

A system can therefore find something usable while still presenting a poor recommendation list. This motivated examining both query interpretation and final candidate selection.

The smaller Qwen embedder also outperformed the larger Qwen embedder in this sample. Model size alone did not determine suitability. The close scores among the leading systems should be interpreted cautiously given the sample size and single evaluator.

Ratings for the other retrieval conditions remain incomplete, so the development results do not yet establish whether adding context or changing document representation improves quality.

The three selected embedders return largely different stickers for the same query. For each query we measured the share of one embedder’s retrieved stickers that another embedder also returned. Over the 20 development chats and the top five results, the pairwise overlap ranged from 4.0% to 26.0% across conditions A, B, and C. On the record index later used in the final comparison, measured on the nine prompt-development conversations, it ranged from 15.6% to 26.7% for SLM-written records (top five) and from 13.3% to 20.0% for raw conversations (top ten). Agreement between models is not relevance, so these figures do not show which embedder retrieves better stickers. They show that the choice of embedder changes which stickers a user would see.

![Share of retrieved stickers that two embedders have in common](docs/blog/en/fig6-embedding-agreement.png)

Each bar is the mean overlap for one pair of embedders, for the three development conditions (20 chats, top five) and for the queries of the two demo workflows against the record index (nine conversations).

### D. Final Experiment

We ran the comparison of Section III.D on the 40 Kakao conversations and the 48 constructed conversations. Each judge rated 1,034 stickers for the constructed set and 873 for the Kakao sample. All results in this section are model judgments by Claude Opus 5.5 and Claude Sonnet 5.5 from the sticker images, pooled unless stated otherwise. No person rated the final comparison. Each pooled row below combines three outputs per conversation and two judges, so it rests on 240 ratings for the Kakao sample and 288 for the constructed set. The per-judge, per-embedder, and per-subset numbers are in [final-results.json](experiments/results/chat/final-results.json).

Context-sensitive Kakao sample, 40 conversations (20 strong, 20 weak):

| Method | Good rate [95% interval] | Bad rate | Mean rating | Output failures | Median time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Random | 2.5% [0.8, 5.0] | 64.6% | −0.62 | 0 | — |
| Reply-only embedding | 22.5% [15.0, 30.8] | 49.6% | −0.27 | 0 | 0.05 s |
| Context-aware embedding | 20.8% [13.8, 28.3] | 49.2% | −0.28 | 0 | 0.05 s |
| Generated query + embedding | 19.6% [12.5, 27.9] | 21.2% | −0.02 | 3 of 120 | 3.18 s |
| Generated query + embedding + SLM selection | 21.7% [14.2, 30.0] | 18.8% | +0.03 | 3 of 120 | 4.10 s |
| *Additional:* Context-aware embedding + SLM selection | 25.4% [16.7, 34.2] | 38.3% | −0.13 | 0 | 1.04 s |

Constructed conversations, 48 conversations (16 contrast pairs, 16 single):

| Method | Good rate [95% interval] | Bad rate | Mean rating | Output failures | Median time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Random | 7.0% [3.1, 11.5] | 54.0% | −0.47 | 0 | — |
| Reply-only embedding | 48.3% [40.3, 56.2] | 25.0% | +0.23 | 0 | 0.05 s |
| Context-aware embedding | 23.6% [16.7, 30.6] | 42.4% | −0.19 | 0 | 0.05 s |
| Generated query + embedding | 39.9% [30.9, 49.6] | 18.8% | +0.21 | 4 of 144 | 3.18 s |
| Generated query + embedding + SLM selection | 47.6% [38.2, 56.9] | 18.4% | +0.29 | 4 of 144 | 4.10 s |
| *Additional:* Context-aware embedding + SLM selection | 37.5% [28.1, 47.2] | 31.9% | +0.06 | 0 | 1.04 s |

Output failures count the requests, out of the conversations × 3 embedders, for which a method returned no sticker. Median time is per recommendation over both sets; Random calls no model. One Random sticker that Sonnet marked as an assessment failure is excluded from the constructed-set rates.

![Good, Neutral, and Bad shares for each method on both conversation sets](docs/blog/en/fig9-final-ratings.png)

Each bar shows the share of pooled model-judge labels (two Claude judges, not human ratings) for one method, with its Good rate, 95% interval, and mean rating on the right.

#### What the comparison shows

Random choice sets the reference. Every embedding method was rated Good more often than a random sticker on both sets, and no embedding method’s Good-rate interval overlaps Random’s. Retrieval over the annotation records finds stickers the judges accept more often than chance does.

Reply-only embedding, which matches the reply text alone, was rated Good for 48.3% of its constructed-set outputs and 22.5% of its Kakao outputs, with Bad rates of 25.0% and 49.6%.

Adding the raw conversation to the query made retrieval worse on the constructed set. Context-aware embedding lowered the Good rate from 48.3% to 23.6%, and the two intervals do not overlap. The drop appears with all three embedders: BGE-M3 fell from 52.1% to 34.4%, multilingual E5-large from 38.5% to 15.6%, and Qwen3-Embedding-0.6B from 54.2% to 20.8%. On the Kakao sample, whose conversations have two turns, the two methods were indistinguishable (22.5% and 20.8% Good, 49.6% and 49.2% Bad).

On the constructed set, the generated query brought the Good rate back to 39.9%, and adding SLM selection reached 47.6%, the level of reply-only embedding, with a lower Bad rate (18.4% against 25.0%). The Good-rate intervals of these three methods overlap, so no ordering among them is established. Both judges show the same order from context-aware embedding (lowest) to the generated query and then to selection (highest of the three), and they disagree on how selection compares with reply-only embedding (see the two judges below).

On the Kakao sample, all five embedding methods have Good rates between 19.6% and 25.4% with overlapping intervals; none is distinguishable from another. The Bad rate does differ there: about 50% for reply-only and context-aware embedding, 21.2% and 18.8% for the two generated-query methods, and 38.3% for the additional condition. Most of the difference moved to Neutral. Neutral labels rose from 67 and 72 of 240 to 136 and 137 of 240, while Good labels stayed between 47 and 54. The two generated-query methods also have the output failures, which count as neither Good nor Bad, but these are only 3 of the 120 outputs per judge.

The additional condition, which lets the SLM choose among the ten stickers nearest to the conversation, has Bad rates between those of context-aware embedding and the generated-query methods on both sets (38.3% and 31.9%). Its Good-rate intervals overlap with those of every other embedding method.

#### By embedder

No embedder is consistently ahead across methods and sets. With 40 or 48 conversations per estimate, differences of a few points between embedders are within sampling noise. The one larger gap is the one noted above: context-aware embedding on the constructed set, at 34.4% Good with BGE-M3, 15.6% with multilingual E5-large, and 20.8% with Qwen3-Embedding-0.6B.

![Good rate per method and embedder against the random reference](docs/blog/en/fig10-by-embedder.png)

Each dot is the pooled Good rate of one method with one embedder, rated by two model judges over 40 or 48 conversations, and the dashed line marks Random.

#### Context: screening labels and contrast pairs

Split by screening label, the Kakao sample has 20 conversations per subset. No method shows a clear difference between strong and weak cases, and we do not interpret the subset differences.

The contrast pairs test whether a method follows the context when the final reply stays the same. Reply-only embedding cannot tell the two contexts of a pair apart: it returned the same sticker for both in 48 of 48 pairs (16 pairs × 3 embedders). Yet it had the most pairs in which both stickers were rated Good by both judges, 14 of 48. The methods that read the context returned different stickers for the two contexts in almost every pair (the same sticker in 1 to 4 of 48), but both stickers were rated Good by both judges in only 1 to 6 of 48 pairs. Reading the context changed the answer far more often than it made both answers suitable. A sticker that is generic enough for the reply, such as a plain “고생했어” (“you worked hard”) sticker, is often judged acceptable in both contexts.

Counted per judge, Opus rated both stickers Good in 19 of 48 pairs for reply-only embedding and in at most 7 for any other method. Sonnet did so in 14 for reply-only embedding and in 13 for generated query + embedding + SLM selection.

![Good rate by screening label and by paired or single conversation, with contrast-pair counts](docs/blog/en/fig11-context.png)

The left panel splits the Kakao sample by screening label, and the right panel splits the constructed set into paired and single conversations and lists, per method, the pairs whose two stickers were both rated Good by both model judges and the pairs that received one sticker for both contexts.

#### What selection did

Selection changed the sticker in most conversations: the SLM kept the nearest candidate in 12 to 15 of 88 conversations per embedder. Compared with the nearest candidate, the selected sticker was rated higher about as often as lower on the Kakao sample (37 and 36 conversations, summed over the three embedders) and somewhat more often than lower on the constructed set (46 and 35). With Qwen3-Embedding-0.6B on the constructed set it was rated lower more often than higher (14 and 10).

All ten BGE-M3 candidates were rated, which shows whether a suitable sticker was available. Both judges rated at least one of the ten Good in 58 of 86 conversations (both sets; two conversations had no output). The nearest candidate was rated Good by both judges in 20 of them, and the SLM-selected candidate in 26. On the Kakao sample alone these counts are 18, 5, and 5 of 39; on the constructed set they are 40, 15, and 21 of 47. A suitable candidate was usually available and usually not chosen.

![What SLM selection changed, and whether a Good sticker was among the ten candidates](docs/blog/en/fig12-selection.png)

The left panel compares the selected sticker with the nearest candidate of the generated-query list for each embedder over both sets, and the right panel shows, for BGE-M3, how often both model judges rated a Good sticker among the ten, the nearest candidate, or the selected one.

#### Output failures and time

In 7 of 264 generation requests the SLM reached the 1,024-token limit inside an unterminated JSON string, so both generated-query methods returned no sticker. Constructed conversation T47 failed in all three sessions, and so did one Kakao pair. Constructed conversation T14 failed only in the Qwen3-Embedding-0.6B session, while the other two sessions produced the same valid record for it. Temperature zero therefore did not make the output identical across server restarts in every case. Where generation succeeded in all three sessions, the record was identical across them for all 46 such constructed conversations and all 39 such Kakao pairs. The other 792 requests (reply-only, context-aware, and the additional condition) had no failure. On the nine prompt-development conversations, the two demo workflows had returned valid output for all 162 requests.

Embedding alone took about 0.05 s per recommendation (median). The additional condition took 1.04 s, generated query + embedding 3.18 s, and the version with selection 4.10 s. These times are for one request at a time on one GPU shared by the SLM and the embedder.

![Median and 95th-percentile time per method](docs/blog/en/fig13-method-latency.png)

Bars show the median and ticks the 95th percentile of server-side time per recommendation, over 264 requests per method (257 for the two generated-query methods, whose seven failed requests have no time).

#### Examples

The figure below shows three contrast pairs from the constructed set, the sticker that each of four methods returned with BGE-M3, and each judge’s label (Opus, then Sonnet). We chose these pairs after seeing the results, to show three different outcomes; they are not representative cases. In P10 (“맛있겠다”, “looks delicious”), reply-only embedding returned one sticker that both judges rated Bad in both contexts, while generated query + embedding + SLM selection returned stickers that both judges rated Good in both. In P06 (“고생했어”, “you worked hard”), reply-only embedding returned one sticker that both judges rated Good in both contexts, while generated query + embedding returned a sticker rated Bad by at least one judge in each. In P01 (“그래 잘했다”, “well, good job”), SLM selection after the generated query picked a sticker that both judges rated Bad in both contexts.

![Three contrast pairs with the sticker each method returned and each judge’s label](docs/blog/en/fig14-examples.png)

Each row is one constructed conversation with its intended reaction, which neither the methods nor the model judges saw, followed by the first frame of the sticker each method returned (BGE-M3) and one label per model judge.

One sticker, a dancing character with no text, was returned three times in these six conversations (T11 generated query, T12 selection, T02 selection) and was rated Bad by both judges each time. The figure shows only each sticker’s first frame, while animated stickers were judged on three frames, so a first frame can look unrelated to its label (T02, context-aware embedding).

#### The two judges

The judges gave the same label to 67.1% of the 873 Kakao stickers (Cohen’s kappa 0.47) and to 71.8% of the 1,033 constructed stickers that both assessed (kappa 0.58). Direct conflicts were rare: one judge said Good and the other Bad for 10 Kakao and 14 constructed stickers. Most disagreements involved Neutral. On the Kakao sample Opus said Bad where Sonnet said Neutral for 162 stickers, so Sonnet’s Bad rates there are lower: 42.5% against 56.7% for reply-only embedding, and 55.8% against 73.3% for Random. The judging sessions also differed in how often they used Neutral.

We therefore rest conclusions on comparisons that hold for both judges. Both rate every embedding method Good more often than Random, both put context-aware embedding below reply-only embedding on the constructed set (Opus 22.2% against 48.6%; Sonnet 25.0% against 47.9%), and both order context-aware embedding, generated query, and selection the same way on that set (Opus 22.2%, 36.8%, 44.4%; Sonnet 25.0%, 43.1%, 50.7%). Both also show the lower Kakao Bad rate of the generated-query methods: Opus from 56.7% and 51.7% for reply-only and context-aware embedding to 29.2% and 24.2%, Sonnet from 42.5% and 46.7% to 13.3% and 13.3%. The judges disagree on selection against reply-only embedding on the constructed set. Sonnet puts selection slightly above (50.7% against 47.9%), and Opus slightly below (44.4% against 48.6%).

### E. Limitations

We tested DCCON stickers in conversations drawn from a different setting. KakaoChatData selected replies by women in their twenties from one-to-one chats. DCInside’s 2026 audience report gives a site-wide split of 55% men and 45% women, with the balance varying by forum. The chats and sticker catalog may differ in slang, tone, and references. The site-wide figures do not identify the people who made or used the specific stickers we collected. [KakaoChatData documentation](https://github.com/Ludobico/KakaoChatData#kakaodata) and [DCInside’s 2026 audience report](https://nstatic.dcinside.com/ad/2026/pptfile/2026_dcinside_ad.pdf#page=6).

The annotations are synthetic and contain semantic errors. Repeated messages and duplicate image records also mean that record counts overstate the amount of independent semantic content.

One person rated the results for 20 chats. We used those ratings to spot common mistakes and pick three models for the next round.

The context-sensitive pool is also model-screened. A strong label does not prove that a human reader would agree that the intended reaction changed.

The final comparison has further limits. All of its ratings are model judgments from two models of one family. They saw three frames of each animation, and they may share blind spots with the annotation model and the SLM, such as community-specific or ironic uses of a sticker. No person rated the final comparison. With 40 and 48 conversations the intervals are wide, and small differences between methods or embedders are within sampling noise.

The 40 Kakao conversations were drawn from the model-screened pool without human review, and each has only two turns. The constructed conversations were written by a language model and were not reviewed by a person either. They are cleaner and more explicit than real chats, so they show what the methods do under a controlled contrast; they do not show how often such a contrast occurs in real conversations.

The final comparison searched the record index, while the development evaluation searched the example index, rated five stickers per query, and had one human rater. The final numbers therefore cannot be compared directly with the development leaderboard. We also used one SLM, one prompt per step, and one run at temperature zero, with one generation length limit, which caused the output failures.

Each judge’s ratings were made in seven separate sessions, and the sessions differ in how often they used Neutral. The two judges’ absolute rates also differ, the Kakao Bad rates especially, so conclusions should rest on comparisons that hold for both judges. The timings are for one user at a time on one GPU shared with the embedder.

Finally, generated queries and model-based judges may share difficulties with the original annotation model. Human review remains necessary when evaluating community-specific or nonliteral meanings.

## V. Related Work

Gao et al. introduced the Sticker Response Selector, which models candidate sticker images together with multi-turn dialogue context. Their work establishes conversational sticker selection as a task requiring both visual and dialogue understanding. Our project explores a different development route using synthetic textual representations and pretrained retrieval models. [Learning to Respond with Stickers](https://arxiv.org/abs/2003.04679).

Wang and Jurgens studied GIF replies using a large collection of text–GIF conversation turns and the PEPE model. Their work connects visual replies with conversational use and evaluates how those replies are received. Our project similarly treats conversational appropriateness as an evaluation target, using Korean community stickers and a smaller experimental catalog. [An Animated Picture Says at Least a Thousand Words](https://aclanthology.org/2021.findings-emnlp.276/).

STICKERCONV uses collaborative agents to construct multimodal empathetic dialogues and introduces a framework for generating text-and-sticker responses. It provides a relevant example of synthetic data construction for sticker communication. Our generated messages serve as retrieval documents associated with an existing sticker catalog. [STICKERCONV](https://aclanthology.org/2024.acl-long.417/).

PerSRV combines offline sticker semantic understanding with online retrieval and personalized ranking. It also identifies difficulties general-purpose vision-language models face when interpreting sticker semantics. This is closely related to the annotation problems observed in our project, although our current study focuses on conversational suitability and does not evaluate personalization. [PerSRV](https://arxiv.org/abs/2410.21801).

The final comparison draws on three ideas from retrieval and evaluation research. HyDE has a language model write a hypothetical document that is embedded in place of the query, and Query2doc expands the query with a generated pseudo-document. Our generated query follows this idea, with the SLM writing a structured sticker record in the same format as the catalog annotations, so that the query and the documents share one schema. [Precise Zero-Shot Dense Retrieval without Relevance Labels](https://arxiv.org/abs/2212.10496) and [Query2doc](https://arxiv.org/abs/2303.07678). RankGPT lets a large language model reorder retrieved candidates; our selection step asks a small local model to choose one sticker from ten candidates and to state a reason. [Is ChatGPT Good at Search?](https://arxiv.org/abs/2304.09542). Contrast sets evaluate a model with small, deliberate changes to test inputs that change the correct output. Our contrast pairs keep the final reply fixed and change only the preceding context, so the suitable reaction reverses while the text to be matched stays the same. [Evaluating Models’ Local Decision Boundaries via Contrast Sets](https://arxiv.org/abs/2004.02709).

### Project tools

The crawler uses Python and Pillow, and the raw snapshot is hosted on Cloudflare R2. The pilots used sentence embeddings and FAISS. The main dense search scored normalized vectors directly. For the final comparison, the SLM ran on the [llama.cpp](https://github.com/ggml-org/llama.cpp) server in Docker, and the embedders computed sentence embeddings with PyTorch on the same GPU server. [chat_server.py](experiments/scripts/chat_server.py) serves the demo page and its API, [run_cases.py](experiments/chat/run_cases.py) sends the conversations and saves every answer, and [evaluate.py](experiments/chat/evaluate.py) draws the rating sheets and scores the ratings. [make_figures.py](docs/blog/make_figures.py) draws the figures as HTML and renders them with headless Chrome and Pillow. The scores are in [final-results.json](experiments/results/chat/final-results.json), and every server answer for the constructed and development conversations is in [experiments/results/chat](experiments/results/chat). The [experiment guide](experiments) links to the configurations and scripts.

## VI. Conclusion: Discussion

We started with a raw sticker collection and ran five pilots to figure out how to make it searchable. Those pilots shaped the annotation format, from how we sampled GIF frames to how we wrote examples from the sender’s point of view. A local vision language model annotated 6,504 stickers and generated 65,040 example messages for the catalog.

The completed embedding comparison showed that suitable candidates could be retrieved, but many recommendations remained inappropriate. These results motivated a context-sensitive conversation pool and a five-condition experiment that separates direct retrieval, contextual input, generated queries, and SLM selection. In that experiment, as judged by two Claude models from the sticker images, every search method was rated Good more often than random choice, and adding the raw conversation to the query lowered the Good rate on the constructed conversations from 48% to 24%. The generated query raised it to 40% and SLM selection to 48%, the reply-only level, without exceeding it; on the Kakao sample the two generated-query methods lowered the Bad rate from about 50% to about 20% while the Good rate stayed about the same. When the context reversed the intended reaction, the methods that read it changed their answer in almost every contrast pair but rarely returned a suitable sticker for both contexts, and a suitable sticker was often among the ten candidates without being selected.

Community-specific meme knowledge is one possible explanation for the difficulty. A sticker’s conventional use may depend on references, irony, or shared practices that are not visible in the image. Changing conventions may also make general model knowledge insufficient. However, this project does not measure training-data coverage, knowledge recency, or differences between Korean and Western meme understanding. Those remain hypotheses.

The observed failures also have more immediate explanations: incorrect OCR, visual hallucination, unsupported emotion labels, sender-direction errors, and repetitive examples. Improving these representations may be as important as adding a more capable model after retrieval.

The first next steps are to have people rate the final comparison, using the same sheets and scoring script, and to review the Kakao sample. Future work should then review image observations and usage interpretations separately, incorporate verified community usage examples, improve animation inputs, improve how the SLM chooses among retrieved candidates, and evaluate with multiple human reviewers. A reviewed context-sensitive set should be kept separate from development examples, while ordinary conversations should remain available to show how the system behaves outside deliberately ambiguous cases.

The central lesson is that building a searchable catalog does not by itself establish a reliable recommender. The representation must preserve the reaction a person intends to convey, and the evaluation must check whether the recommended sticker expresses that reaction in context.

## References

1. S. Gao et al., “Learning to Respond with Stickers: A Framework of Unifying Multi-Modality in Multi-Turn Dialog,” The Web Conference, 2020. [Paper](https://arxiv.org/abs/2003.04679).

2. X. Wang and D. Jurgens, “An Animated Picture Says at Least a Thousand Words: Selecting Gif-based Replies in Multimodal Dialog,” Findings of EMNLP, 2021. [Paper](https://aclanthology.org/2021.findings-emnlp.276/).

3. Y. Zhang et al., “STICKERCONV: Generating Multimodal Empathetic Responses from Scratch,” ACL, 2024. [Paper](https://aclanthology.org/2024.acl-long.417/).

4. H. E. M. Chee et al., “PerSRV: Personalized Sticker Retrieval with Vision-Language Model,” The Web Conference, 2025. [Paper](https://arxiv.org/abs/2410.21801).

5. Ludobico, “KakaoChatData.” [Source repository](https://github.com/Ludobico/KakaoChatData).

6. DCInside, “2026 Advertising Product Guide,” p. 6. [Audience report](https://nstatic.dcinside.com/ad/2026/pptfile/2026_dcinside_ad.pdf#page=6).

7. “Read the Room: DCCON dataset and experiments.” [Project repository](https://github.com/yeodakyum/dccon-experiments).

8. L. Gao et al., “Precise Zero-Shot Dense Retrieval without Relevance Labels,” ACL, 2023. [Paper](https://arxiv.org/abs/2212.10496).

9. L. Wang et al., “Query2doc: Query Expansion with Large Language Models,” EMNLP, 2023. [Paper](https://arxiv.org/abs/2303.07678).

10. W. Sun et al., “Is ChatGPT Good at Search? Investigating Large Language Models as Re-Ranking Agents,” EMNLP, 2023. [Paper](https://arxiv.org/abs/2304.09542).

11. M. Gardner et al., “Evaluating Models’ Local Decision Boundaries via Contrast Sets,” Findings of EMNLP, 2020. [Paper](https://arxiv.org/abs/2004.02709).

12. J. Chen et al., “M3-Embedding: Multi-Linguality, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation,” Findings of ACL, 2024. [Paper](https://arxiv.org/abs/2402.03216).

13. L. Wang et al., “Multilingual E5 Text Embeddings: A Technical Report,” arXiv:2402.05672, 2024. [Paper](https://arxiv.org/abs/2402.05672).

14. Y. Zhang et al., “Qwen3 Embedding: Advancing Text Embedding and Reranking Through Foundation Models,” arXiv:2506.05176, 2025. [Paper](https://arxiv.org/abs/2506.05176).

15. ggml-org, “llama.cpp.” [Source repository](https://github.com/ggml-org/llama.cpp).
