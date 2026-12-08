# Read the Room: Building and Evaluating Korean Meme Sticker Retrieval

**English** · [한국어](README.ko.md)

**Members**

- Shin Yunsu, Department of Information Systems, Hanyang University, ynsu102@gmail.com
- Yeo Dakyum, Department of Information Systems, Hanyang University, yeodakyum@gmail.com

## Table of contents

- [I. Introduction](#i-introduction)
- [II. Datasets](#ii-datasets)
- [III. Methodology](#iii-methodology)
- [IV. Evaluation &amp; Analysis](#iv-evaluation--analysis)
- [V. Related Work](#v-related-work)
- [VI. Conclusion: Discussion](#vi-conclusion-discussion)
- [References](#references)
- [Technical appendices](docs/final/appendices.tex)
- [About the PDF](#about-the-pdf)

[IEEE-format PDF](docs/submission/read-the-room.pdf) · [LaTeX source](docs/final/final-blog-structure.tex) · [Dataset access](docs/PUBLIC_DATASET_ACCESS.md) · Video: coming soon

In many online chats, a sticker often says more than the message next to it. Picking one depends on what the sender means, which the words alone often don’t show. We set out to build a recommender for DCCON, the community-made meme stickers of DCInside, and to test it on conversations where the earlier message changes what a reply means.

[need to rewrite abstract]

## I. Introduction

Imagine replying “미쳤다 ㅋㅋ” (roughly, “that’s insane”) to a friend. If they just told you they won a scholarship, you want a celebratory sticker. If they just lost their assignment file an hour before the deadline, you want shock, or sympathy. Same words, opposite intent.

![The same Korean reply conveys celebration in one chat and sympathy or shock in the other](docs/blog/en/same_message.png)

A good sticker recommender has to work out what the user means, and that depends on what came before.

Tag search can’t do that on its own. DCCON’s listings come with package-level tags and sticker titles, but they rarely say how an individual sticker is meant to be used, and a caption or a grin doesn’t tell you whether it’s sincere or sarcastic. Before we could search by reaction, we had to write a description of each sticker’s intended use ourselves.

Given the other person’s message and the reply the user is about to send, the system returns a sticker from a fixed catalog. Often more than one sticker fits, and a sticker can be on topic and still send the wrong reaction.

We worked through it in five stages. We built the catalog, ran small pilots to decide what a sticker record should contain, annotated the catalog with a local vision language model, benchmarked nine embedding models with human ratings to select what embedding model to use, and finally tested whether conversation context and an SLM improve recommendations.

![Five project stages, from collecting the catalog to the final comparison; each lists what it produced and what it taught us](docs/blog/en/fig2-progression.png)

The project addresses four questions:

1. How should we describe meme stickers so we can find one that fits a conversation?
2. What useful information, and what errors, come out of synthetic annotation?
3. How well do different embedding models retrieve suitable stickers?
4. Can an SLM improve recommendations by turning the conversation into a better query for vector search, or by choosing among the retrieved candidates?

## II. Datasets

### A. Collecting the sticker catalog

We wrote a [Python crawler](crawler/crawl_dccon.py) that reads DCInside’s weekly DCCON ranking, takes the top 100 packages, and downloads every sticker in each one. For each package we saved its title, description, creator, and tags; for each sticker, its title, source URL, and image properties. Pillow identifies the image format and GIF frame timings, and SHA-256 hashes catch byte-identical files.

We ran the crawl on November 12, 2026.

| Property                                       | Count |
| ---------------------------------------------- | ----: |
| Packages                                       |   100 |
| Sticker records                                | 8,245 |
| Successful image downloads                     | 8,218 |
| Failed image downloads                         |    27 |
| Unique image hashes among successful downloads | 8,052 |

This gave us the images, but not what we needed to search them. Package names and sticker titles mostly identify a collection or act as internal labels. They did not describe what a sticker means or when someone would send it.

### B. Turning images into searchable text

One can’t match chat text against a picture directly, so we first had to put each sticker into words. Qwen3.8-Flash-Next, a vision language model running on our own desktop GPU (Section II.E), wrote a record for every sticker: the text in the image, what it shows, the reaction it conveys, when you’d use it, and a few messages someone might send with it. At search time we embed those records and return the image each one belongs to.

Each record describes how a sticker is used as well as how it looks. For a character holding out its arms, the visual field records the open arms, the usage field records comforting a friend, and an example message might be “I’ll be here for you.” We kept these in separate fields so we could test which works best for search.

The example messages are synthetic: they show how the model thinks each sticker would be used, not how people actually used it. However, this means that search only knows what the record says. If the model misreads a caption or guesses the wrong intent, that mistake ends up in every field. So every record stays linked to its original image, and every evaluation in this post rates the image, not the text.

The prompt, preprocessing, and generation settings are in [Appendices A and B](docs/final/appendices.tex).

We still think it’s a fair trade. There’s no record of which DCCON people actually send after which messages, so generating examples was the practical way to link the images to chat text. They don’t have to be perfect labels, just close to what someone might type. If this were implemented in production, users’ real use cases could be used to fit the example messages.

### C. Pilot tests

Before annotating thousands of stickers, we ran five small pilots on subsets of a few hundred. Each used a different subset and procedure, so they are more exploratory than benchmark-like.

| Pilot | Data                                                 | Main investigation                                                                                 |
| ----- | ---------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| 1     | 378 annotated stickers                               | Descriptions, examples, situations, conversational context, image retrieval, and generated queries |
| 2     | 32-image trial, expanded to 320 stickers             | Image-grounded annotations, direct retrieval, query generation, and candidate selection            |
| 3     | 320 stickers with 9,600 example messages             | Example-based retrieval, encoder comparison, and emotion signals                                   |
| 4     | 32 individually inspected stickers with 960 examples | Example diversity, aggregation, and similarity cutoffs                                             |
| 5     | 320 stickers with several annotation fields          | Weighted signals, rank fusion, and example clustering                                              |

**Pilot 1: Description search.** We embedded image descriptions, captions, and usage tags with multilingual E5-small, then indexed 1,890 example replies and 1,890 usage situations separately. We also tried SigLIP 2 image search, adding the previous message to the query, and having a local Qwen3.5-2B write reaction or visual descriptions. The interface showed which text produced each match. In one case, a message of surprised admiration at a friend’s success retrieved an apology sticker first. When we rewrote the query by hand as admiration and congratulations, a praising sticker came out on top. That suggested searching with a description of the intended reaction rather than the raw message.

**Pilot 2: SLM-based tests.** We generated annotations from the images themselves, starting with 32 stickers and growing to 320 (160 static, 160 GIFs) across all 100 packages. Records separated visible text, visual description, reaction intent, evidence, and uncertainty. GIFs were shown as five frames spread across playback, so the model could see changes a first-frame preview would miss. On this index we compared direct retrieval, SLM-written queries, and SLM selection from the top ten. A generated query found a hugging sticker for a comfort message that direct retrieval had missed. Selection, though, sometimes chose an unsuitable sticker, even for a plain announcement where it was allowed to pick nothing. A 24-query side test of E5-small against a Korean-tuned version reshuffled the rankings without a clear winner on slang or context.

**Pilot 3: Testing emotions.** We generated 30 Korean example messages for each of the 320 stickers (9,600 in total), compared E5-small with KURE-v3, and tried aggregating example similarities. We also ran an emotion classifier trained on KOTE (a Korean dataset of online comments tagged with 43 emotions) on the input and rewarded stickers with overlapping emotion tags. That made emotion contributions visible and exposed the problem: being sad yourself and comforting someone who is sad share vocabulary but call for different stickers.

**Pilot 4: Similarity cutoffs.** For 32 hand-inspected stickers with 960 examples, the interface showed every rank, each sticker’s closest example, and how many examples contributed. A similarity cutoff of 0.85 counted 53 matches with E5 and none with KURE-v3, so a cutoff has to be set separately for each model. Once tuned, it can drop weak matches.

**Pilot 5: Deciding what matters.** We combined example similarity, emotion overlap, image text, reaction intent, and visual description using weighted sums, weighted reciprocal-rank fusion, per-signal cutoffs, and example clustering. We didn’t settle on final weights, but that wasn’t the main goal. Seeing every signal side by side gave us a feel for which ones mattered and how changing one reshuffled the results. For example, an emotion match could lift a sticker whose situation was wrong.

From the pilots, we decided the final record needed separate fields for different kinds of information, an explicit sender intent, and recorded uncertainty and provenance.

### D. The annotation schema

| Field      | Purpose                                                         |
| ---------- | --------------------------------------------------------------- |
| image_text | Text visibly present in the image                               |
| visual     | Observable appearance and sampled animation changes             |
| reactions  | Reaction intents and supporting evidence                        |
| emotions   | Optional emotion labels with evidence                           |
| usage      | Sender intent, suitable contexts, unsuitable contexts, and tone |
| examples   | Ten synthetic messages from the sticker sender’s perspective    |
| uncertain  | Ambiguous observations or interpretations                       |

Two principles shaped the schema. First, observation and interpretation stay apart. A caption or an object is evidence; sarcasm or affection is an interpretation that should point to that evidence. Second, examples are written from the sender’s side. A comforting sticker gets comforting messages, not descriptions of the other person’s distress.

We also allowed zero to three emotion labels instead of forcing three. The vision language model picks them from the 43-label KOTE vocabulary, so they are the model’s choices, not classifier probabilities. And we cut the examples from 30 to ten per sticker, with instructions and checks against repetition. We made this call as our compute was limited.

### E. Generating annotations on a desktop GPU

We ran SC117’s abliterated IQ3_S build of [Qwen3.8-Flash-Next](https://huggingface.co/SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF). Many DCCONs lean on rough slang, teasing, and strong reactions, and we hoped this build would write examples closer to how people actually talk online. We used Strata, as it let us run the quantized model on our desktop and gave our Python scripts a local API for sending images and saving responses. The machine had an AMD Ryzen 9 5950X, 64 GB of RAM, and an RTX 3090 with 24 GB of VRAM.

Static images became RGB PNGs with transparency flattened onto white, and animations became five-frame strips sampled at 0, 25, 50, 75, and 100% of playback. Before scaling up, we revised the prompt against small schema trials. We also compared high and low thinking on three images. More reasoning didn’t fix recognition errors, so we ran the main generation with thinking off.

For the full run, we sent images one at a time with the temperature at zero and a 3,000-token cap on each answer. Every answer went through a script that checked it was valid JSON, used only allowed emotion labels, had ten examples that were all different once spacing and punctuation were ignored, and didn’t copy the image’s caption into more than two of them. Anything that failed was retried, and we saved the raw response and the error so we could see what went wrong.

The runs took about 33 hours 24 minutes of worker time, or about 63 hours from first request to last saved result including pauses and restarts, at a median of 14 seconds per successful image ([run report](datasets/strata-2026-11-30/run-report.md#how-long-did-it-take)). We planned to annotate all 8,218 images, but the machine failed before the batch finished, so the 6,504 completed records became our catalog.

| Property                              |  Count |
| ------------------------------------- | -----: |
| Annotated sticker records             |  6,504 |
| Static records                        |  3,953 |
| Animated records                      |  2,551 |
| Unique image hashes                   |  6,369 |
| Synthetic example-message occurrences | 65,040 |
| Distinct example strings              | 46,999 |

![Catalog and annotation counts, annotation coverage, and the most frequent emotion labels](docs/blog/en/fig3-dataset.png)

_Annotation status of the 8,218 downloaded images, the static and animated split, and the twelve most frequent of the 43 emotion labels (a record can carry up to three)._

The [annotation snapshot](datasets/strata-2026-11-30) includes the prompts, settings, and provenance. Every record passed the format checks; Section IV.B shows what format checks miss.

### F. Conversation data

Real conversations come from [KakaoChatData](https://github.com/Ludobico/KakaoChatData), which holds 73,384 message–reply pairs. It’s a public GitHub dataset, made for chatbot development, that was built from AI Hub’s Korean everyday-conversation data. Its author kept only one-to-one chats whose replies come from women in their twenties and removed personal information. We treat `req` as the other person’s message and `res` as the user’s reply. We drew two samples from it: a small random one for choosing models (Section III.B), and a screened one in which the earlier message changes how the reply reads (Section III.C).

The final comparison uses 256 pairs from the screened sample, 128 labelled strong and 128 labelled weak, which a language model chose as described in Section III.D. KakaoChatData has no license for redistribution, so this report doesn’t quote or show any of its conversations, and the 256 pairs aren’t published.

## III. Methodology

### A. Embedding models

We compared nine popular embedding models with Korean capabilities. All of them were used off the shelf without fine-tuning: KURE-v1, Korean Snowflake Arctic Embed, Kanana-2-1.3B, BGE-M3, multilingual E5-large, Harrier-0.6B, Qwen3-Embedding-0.6B, Qwen3-Embedding-4B, and KURE-v2. Eight produce a single vector per text; KURE-v2 uses token-level late interaction.

We searched each sticker through its ten example messages. The query was the other person’s message plus the user’s reply, and each example was compared on its own: if the query was close to any one of them, say “I’ll be here for you,” that sticker ranked high. Other settings followed each model’s own recommendations.

As a lexical baseline, we added BM25 (classic keyword search that ranks by shared words, giving rare words more weight) over the reply text against each sticker’s grouped examples.

### B. Picking embedding models with human ratings

To decide which embedding models to keep, we picked 20 real KakaoChatData conversations at random. We skipped replies shorter than 2 or longer than 40 characters, and rows that pack several messages into one. For each conversation, every model searched the whole catalog and returned its top five stickers. All nine models searched with the other person’s message plus the reply, and BM25 searched with the reply alone.

One of us then rated every sticker in a simple tool that showed only the conversation and the sticker images, with GIFs playable. It hid which model returned each sticker, its score, and its generated description, so none of those could sway the rating. Each sticker got one of three labels:

- **Good (+1):** fits the reply naturally in context.
- **Neutral (0):** neither clearly fitting nor clearly wrong.
- **Bad (−1):** awkward, conflicting, or inappropriate.

To sum up each model in one number, we used the mean rating: the number of Good stickers minus the number of Bad ones, divided by the total. It runs from −1 (all Bad) to +1 (all Good).

We also report two simpler numbers. The Bad rate is the share of stickers rated Bad. Success@5 is the share of conversations where at least one of the five stickers was Good, which shows whether a good option appeared at all, regardless of the rest of the list.

In total, that came to 1,000 ratings from one person. Because we used these same conversations to pick models, we treat the results as a development check, not a final test.

### C. Finding conversations where context matters

In a random sample, most replies mean the same thing with or without the previous message, so they tell us little about whether context helps. We screened the KakaoChatData pairs in two steps. A judge first interpreted the reply alone, then interpreted it with the previous message and decided whether the right reaction changed:

- **Strong:** the reply alone would lead to an unsuitable reaction.
- **Weak:** context resolves an ambiguity or changes the tone or intensity.
- **Same:** context doesn’t materially change the reaction.
- **None:** no sticker would suit the exchange.

The judge was Claude Haiku 5.5 with reasoning effort set to none. Candidates for the retained pool were judged repeatedly, and the majority label was kept.

| Label                   |  Pairs |
| ----------------------- | -----: |
| Strong                  |    753 |
| Weak                    |  6,885 |
| Same                    | 38,840 |
| None                    | 14,266 |
| Total screened          | 60,744 |
| Retained: Strong + Weak |  7,638 |

That keeps 12.57% of the screened pairs. The labels measure whether a reply’s reading changes once context is added; the pool is not a set of deliberately built pairs with one reply under two contexts. They are also model judgments, and spot checks turned up questionable keeps, including unsupported readings and message–reply pairs that don’t connect. The 256 pairs we took from it for the final comparison (Section III.D) were screened again and chosen by a language model, and no person has reviewed them either.

### D. The final comparison

The final comparison runs six methods on the same conversations, and each returns one sticker per conversation. Five were planned in advance. The sixth, Context+Pick, is the second workflow of our demo, and we added it as an extra condition.

**Test conversations.** We took 256 pairs from the screened pool of Section III.C, 128 labelled strong and 128 labelled weak. Each has two turns: the other person’s message and the user’s reply. We didn’t draw them at random. Spot checks of the pool had found many pairs whose reply doesn’t answer the message, so a random draw would mostly have tested the screening errors. A language model chose the pairs instead, in four steps:

1. We kept pairs whose reply is 2 to 40 characters long and whose messages contain no slash delimiter. That left 753 strong and 6,883 weak pairs, 7,636 in all.
2. Claude Fable 5.2, run as Claude Code subagents with default settings in seven sessions of about 250 pairs each, read all 753 strong pairs and 1,000 randomly drawn weak pairs without seeing their screening labels. It scored each pair on four criteria: **connected** (0–2), whether the reply clearly responds to this message; **reaction** (0–2), whether the reply carries a reaction or attitude a sticker could express; **context** (0–2), whether the message changes what the reply means; and **clean** (0–1), whether the pair is free of personal details, sexual or hateful content, and broken text.
3. A pair passed with connected 2, reaction 2, clean 1, and context at least 1. Of the 1,753 scored pairs, 336 passed: 162 strong and 174 weak.
4. The same model, in the Claude Code session that ran the subagents, read every pair that passed and kept 128 strong and 128 weak. It left out pairs about death, crime, disaster, or suicide, pairs whose message–reply link was still ambiguous, and near-duplicates from the same conversation.

Nobody looked at any method’s outputs, candidates, or ratings during the selection, and all 256 replies are distinct. No person has reviewed the pairs, and they aren’t published. The set is therefore a curated selection of clear, connected exchanges, not a random sample of the pool. Nine other conversations ([dev-cases.jsonl](experiments/chat/dev-cases.jsonl)) were used while we wrote the SLM prompts and aren’t part of the comparison. Our first run of this comparison, on other conversations ([test-cases.jsonl](experiments/chat/test-cases.jsonl) and a KakaoChatData sample) with a locally served SLM, isn’t reported; its saved answers for test-cases.jsonl stay in [experiments/results/chat](experiments/results/chat) only as a record.

**Search index.** Every embedding method searches the same index, built once per embedder. It holds one document per sticker, made from the whole annotation record in this order: sender intent, suitable contexts, contexts to avoid, tone, reactions and emotions with their evidence, example messages, text in the image, and visual description. This differs from the development search of Section III.A, which matched against example messages one at a time. Because all methods share one index, they differ only in the query and in whether the SLM picks.

**Embedders.** Every model in the final comparison was called through the [OpenRouter](https://openrouter.ai) API on December 8, 2026; none ran on our own hardware. The embedders, all served by DeepInfra, are [BGE-M3](https://arxiv.org/abs/2402.03216) (1,024 dimensions), [multilingual E5-large](https://arxiv.org/abs/2402.05672) (1,024 dimensions), and [Qwen3-Embedding-4B](https://arxiv.org/abs/2506.05176) (2,560 dimensions). The first two are among the three chosen in Section IV.C. The third chosen model, Qwen3-Embedding-0.6B, isn’t available on OpenRouter, so we used the larger Qwen3-Embedding-4B from the same family. That model was in the development comparison but wasn’t one of the three picked there, so the final comparison doesn’t test the third embedder our development work chose. We add each model’s prefixes ourselves (“query: ” and “passage: ” for multilingual E5-large, and the “Instruct: … Query:” form for Qwen3-Embedding-4B queries) and normalize the returned vectors. The hosted BGE-M3 and Qwen3-Embedding-4B embed the whole record, while the hosted multilingual E5-large cuts it at its 512-token context. Conversations are embedded as queries, and sticker records, whether from the catalog or written by the SLM, as documents.

**SLM.** We used Qwen3.5-9B (`qwen/qwen3.5-9b`), pinned to one OpenRouter provider (PrimeIntellect, bf16 weights) so that every request reached the same weights. Reasoning was off, temperature zero, and output constrained by a JSON schema, with at most 1,024 new tokens for a record and 256 for a selection. The SLM sees the last six turns of the conversation, which here is the whole conversation. The server retries a failed request up to five times, and retries count toward the measured time. We had planned to use Qwen3.5-4B, the model behind our local prototype and the demo below, but OpenRouter has no Qwen3.5-4B endpoint, so we used the smallest hosted Qwen3.5: the final comparison’s SLM has 9 billion parameters, not 4 billion. The prompts are unchanged and are in the “SLM Recommendation Prompts” section of the [technical appendices](docs/final/appendices.tex); the settings table there describes the locally served SLM and doesn’t apply to this run.

| Method                 | What it does                                                                                                                                  |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| Random                 | Draws uniformly from the 6,504 stickers, three draws per conversation                                                                         |
| Reply                  | Embeds only the user’s last message and returns the nearest sticker                                                                           |
| Context                | Embeds the whole conversation, with speaker labels, and returns the nearest sticker                                                           |
| Gen                    | The SLM writes a full sticker record for an imagined sticker that would fit; we embed it like a catalog record and return the nearest sticker |
| Gen+Pick               | Uses the same generated record, then the SLM picks one of the ten nearest stickers                                                            |
| Context+Pick _(extra)_ | The SLM picks one of the ten stickers nearest to the conversation                                                                             |

When the SLM picks, it sees the conversation plus a short profile of each candidate: what the sender means, where it fits, its tone, its emotions, and any text in the image.

Each method changes one thing from the one before it. Random gives the chance level. Reply tests plain text matching. Context adds the earlier messages. Gen has the SLM spell out what kind of sticker is needed before searching, and Gen+Pick lets it choose from the top ten instead of taking the closest match. Gen and Gen+Pick start from the same ten candidates, and so do Context and Context+Pick, so any difference within each pair comes from the picking step alone.

We ran every method except Random once with each of the three embedding models, so each one has 768 answers (256 conversations × 3 models). Random drew three stickers per conversation instead, so every method ends up with three answers per conversation. One generation request serves both Gen and Gen+Pick, so the recommendation server received 3,072 requests (256 conversations × 4 request types × 3 models). We sent them eight at a time per embedder, with the three embedders’ sessions running side by side.

![How each compared method builds its query and picks its final answer](docs/blog/en/fig5-workflows.png)

_Blue steps embed text with one of the three embedders, orange steps call the SLM, and every method searches the same 6,504 sticker records._

Our [demo page](experiments/chat/index.html) runs Gen and Context+Pick side by side on any conversation entered into it. Gen shows the sticker record the SLM wrote and the five closest stickers; Context+Pick shows the ten closest stickers, the one the SLM chose, and why. The demo runs on the local prototype with Qwen3.5-4B, not on the hosted models of the final comparison. For example, given “나 또 1등함” / “이번에도 공부 하나도 안 했는데” / “와 대단하다” (“I came first again” / “And I didn’t study at all this time either” / “Wow, impressive”), Gen returned a sincere praise sticker after 3.4 seconds of SLM time, while Context+Pick read the reply as sarcastic and chose its eighth candidate in under a second.

![The demo page showing both workflows for one conversation](docs/blog/demo.png)

_The demo on a prompt-development conversation, run with the local prototype. It illustrates the interface and is not a result._

### E. Evaluation with model judges

Two model judges rated the final comparison: `openai/gpt-6.2-sol` and `openai/gpt-6.1-terra`, called Sol and Terra below. Both are GPT-family models, called through OpenRouter and served by OpenAI on December 8, 2026, with default settings and no temperature or reasoning-effort parameter. Their output was constrained by a JSON schema, and the sheet images were sent at high detail. Each judge got one request per conversation holding all of that conversation’s sheets, with 32 requests in flight at a time.

The judges looked at rating sheets rendered as images. A sheet shows the conversation with the reply marked, followed by up to eight shuffled, numbered stickers that the methods returned for it; conversations with more stickers continue onto further sheets. Still stickers appear as one image and animated ones as three frames: first, middle, and last. Byte-identical images share one number, so each judge rated each distinct image once, and that rating counts for every method that returned it. The judges saw no method names, similarity scores, annotations, screening labels, or the SLM’s reasons. There were 794 sheets, two to four per conversation.

The prompt is the judge prompt from the [technical appendices](docs/final/appendices.tex), adjusted only for the sheet layout; the exact text is `JUDGE_PROMPT` in [evaluate.py](experiments/chat/evaluate.py), and each request adds one line giving the number of stickers and sheets for that conversation. It uses the Good/Neutral/Bad rubric from Section III.B, asks for a reason and the visual evidence behind each label, and lets the judge mark an image it can’t judge. It contains no example ratings. Judges rated images instead of annotations because judging a wrong annotation would reward a method for repeating the mistake. A judge runs with `python experiments/chat/evaluate.py judge <name> <model>`.

Each judge rated 5,623 stickers, 16 to 26 per conversation (median 22). For BGE-M3 this includes all ten Gen candidates for every conversation, which separates “nothing suitable was retrieved” from “something suitable was retrieved but not chosen.” We did this for one embedder only, to keep the number of ratings manageable.

**Metrics.** We report the Good rate, Bad rate, mean rating (as in Section III.B), output failures, and time per request. A conversation for which a method returned nothing stays in the denominator as neither Good nor Bad and counts as an output failure. A sticker that a judge marked as impossible to judge is left out of that judge’s rates. Strong and weak cases are reported separately. Intervals are 95% percentile bootstrap intervals over conversations, with 2,000 resamples. Time is measured at the recommendation server. Every embedding and SLM call is a round trip to OpenRouter, with eight requests in flight per embedder, so the times are hosted-API latencies under that load and can’t be compared with the local prototype. For Gen the time is the SLM record time plus search time, and Gen+Pick adds the pick call. Random calls no model.

We report each judge separately and a pooled view, in which each judge’s label counts once, so a pooled rate is the average of the two. Where we need one verdict per sticker, such as whether a Good sticker was among the ten candidates, pooled Good means both judges said Good. Agreement is reported as the share of matching labels and as Cohen’s kappa.

**Human ratings.** No person has rated the final comparison yet, but a rating page is ready. `python experiments/chat/evaluate.py human` writes a page, kept under `data/` because the sheets show KakaoChatData text, that shows the same sheets in a shuffled order with Good, Neutral, and Bad buttons for each numbered sticker. A rater downloads a `ratings-human.<name>.json` file. The scoring step then scores people on the conversations they finished, reports them separately from the model judges, and reports their agreement with each judge on the stickers both rated.

## IV. Evaluation & Analysis

### A. Pilot findings

In the pilots, stickers with textually similar records often didn’t fit the conversation. Description search retrieved an apology for a message of admiration. Example search matched similar phrases from different situations. Emotion overlap promoted stickers whose specific meaning didn’t fit the exchange.

Generated queries sometimes helped by spelling out the reaction we needed, but they brought their own errors: dropped intent, confusion about who was speaking, invented visual details, and copies of the examples in the prompt. Candidate selection could only choose from what retrieval returned, and it sometimes chose something inappropriate even though it was allowed to pick nothing.

### B. Annotation quality

In several cases, we found the vision language model failing to annotate stickers correctly:

- Stylized or cropped text was transcribed incorrectly.
- Objects and actions were misidentified.
- Animation changes were invented from sparse frames.
- Emotion labels went beyond the visible evidence.
- Synthetic examples repeated one meaning or inherited an incorrect interpretation.

The worst errors spread through the whole record. If the model reads an object as money, the reactions, contexts, and all ten examples become about money. A record can be valid JSON and internally consistent while describing the wrong sticker.

![Two annotation records from the audit, one judged usable and one with a visual error](docs/blog/en/fig4-record.png)

_Record (a) was judged usable. In record (b) the model says the hand squashes the character’s cheeks when it actually holds the body, and that error carries into the reaction, an emotion label, and the examples. Field values are translated._

### C. Development results

The [development leaderboard](experiments/results/human-eval/queries-20/top3-selection.json) has 100 rated positions per system across 20 conversations.

| System                        | Good | Neutral | Bad | Mean rating | Success@5 |
| ----------------------------- | ---: | ------: | --: | ----------: | --------: |
| Qwen3-Embedding-0.6B          |   29 |      19 |  52 |       −0.23 |       75% |
| Multilingual E5-large         |   29 |      17 |  54 |       −0.25 |       85% |
| BGE-M3                        |   25 |      18 |  57 |       −0.32 |       85% |
| Kanana-2-1.3B                 |   24 |      18 |  58 |       −0.34 |       70% |
| Qwen3-Embedding-4B            |   21 |      21 |  58 |       −0.37 |       55% |
| Korean Snowflake Arctic Embed |   22 |      15 |  63 |       −0.41 |       75% |
| BM25                          |   21 |      16 |  63 |       −0.42 |       70% |
| KURE-v1                       |   20 |      13 |  67 |       −0.47 |       75% |
| Harrier-0.6B                  |   16 |      20 |  64 |       −0.48 |       55% |
| KURE-v2                       |   19 |       9 |  72 |       −0.53 |       60% |

![Good, Neutral, and Bad ratings for each embedding model and BM25](docs/final/figures/development-ratings.png)

_Each bar is 100 rated sticker positions across 20 conversations._

All embedding rows use the same context-plus-reply queries against the example messages. BM25 uses the reply alone, so it differs from them in both method and input. We carried the top three by mean rating, Qwen3-Embedding-0.6B, multilingual E5-large, and BGE-M3, into the final comparison.

A problem was the gap between finding a good candidate and returning a good list. E5-large and BGE-M3 each found at least one Good sticker for 17 of 20 conversations, yet 54% and 57% of their recommendations were Bad. This gap is why we tried better queries and candidate selection next. Model size wasn’t decisive either: Qwen3-Embedding-0.6B beat its 4B sibling here, though with 20 conversations and one rater the top scores are close.

The embedders also disagree a lot about what to return. Over the 20 development chats, the pairwise overlap of their top five ranged from 4.0% to 20.0%. In the two demo workflows, measured on the nine conversations we used to write the SLM prompts, overlap was 15.6% to 26.7% for SLM-written records (top five) and 13.3% to 20.0% for raw conversations (top ten). Overlap itself isn’t relevance, but it does mean the choice of embedder changes what a user would see.

![Share of retrieved stickers that two embedders have in common](docs/blog/en/fig6-embedding-agreement.png)

_Mean overlap for each pair of embedders, for the development queries (20 chats, top five) and for the two demo workflows (nine conversations)._

### D. Final comparison results

We ran the comparison on the 256 KakaoChatData conversations of Section III.D (128 strong, 128 weak). Unless noted, every number here is a pooled rating from the two GPT judges, Sol and Terra; no person has rated the final comparison. Each pooled row rests on 1,536 ratings: 768 outputs (three per conversation) times two judges. Per-judge, per-embedder, and per-subset numbers are in [final-results.json](experiments/results/chat/final-results.json).

| Method                | Good rate [95% interval] | Bad rate | Mean rating | Output failures | Median time |
| --------------------- | -----------------------: | -------: | ----------: | --------------: | ----------: |
| Random                |      14.5% [12.2, 16.7] |    40.4% |       −0.26 |               0 |           — |
| Reply                 |      34.2% [30.3, 37.9] |    37.1% |       −0.03 |               0 |      0.86 s |
| Context               |      26.8% [23.6, 30.0] |    43.7% |       −0.17 |               0 |      0.85 s |
| Gen                   |      53.1% [49.3, 56.7] |    13.5% |       +0.40 |               0 |      5.57 s |
| Gen+Pick              |      55.8% [52.2, 59.4] |    11.8% |       +0.44 |               0 |      7.86 s |
| _Extra:_ Context+Pick |      38.7% [35.0, 42.4] |    32.4% |       +0.06 |               0 |      2.71 s |

Output failures count requests, out of 768 per method, for which a method returned no sticker; there were none. Median time is per recommendation over each method’s 768 requests, measured at the server through the hosted API; Random calls no model. Two ratings for Reply and two for Gen+Pick were marked impossible to judge and are left out of those rates.

![Good, Neutral, and Bad shares for each method on the 256 KakaoChatData conversations](docs/blog/en/fig9-final-ratings.png)

_Share of pooled labels from the two GPT judges (not human ratings) for each method over the 256 conversations, with its Good rate, 95% interval, and mean rating on the right._

#### Retrieval against Random

Random sets the reference: 14.5% of its stickers were rated Good and 40.4% Bad. Every embedding method was rated Good more often, and no method’s interval overlaps Random’s, so searching the annotation records finds stickers the judges accept more often than chance does. The Bad rate is a different story: Reply (37.1%) and Context (43.7%) can’t be told apart from Random there.

#### Adding conversation context

We expected the full conversation to help, but Context was rated Good for 26.8% of its outputs, below Reply’s 34.2%. The pooled intervals ([23.6, 30.0] and [30.3, 37.9]) only just miss each other, and for Terra they overlap (see Judge agreement), so this is the weakest difference we report. The drop shows up with all three embedders, though within each embedder the two intervals overlap: BGE-M3 went from 38.1% to 29.7%, multilingual E5-large from 23.1% to 17.8%, and Qwen3-Embedding-4B from 41.6% to 33.0%. Adding the message left the top sticker unchanged in 53, 56, and 60 of the 256 conversations with these three embedders. We didn’t test why the added message lowered the rate.

#### SLM generation and selection

Having the SLM write a sticker record first changed the picture. Gen was rated Good for 53.1% of its outputs and Bad for 13.5%, and Gen+Pick for 55.8% and 11.8%. Both sit above Reply and Context in Good rate and below them in Bad rate, with no overlapping intervals, and the Good-rate intervals separate the same way for every embedder and for each judge alone. The mean rating rose from −0.03 for Reply to +0.40 and +0.44. Gen’s nearest sticker matched Context’s in only 10, 2, and 9 conversations, so the generated record led retrieval somewhere else; a different sticker isn’t automatically a better one, and the ratings are what compare them.

Gen and Gen+Pick can’t be told apart: their Good-rate intervals ([49.3, 56.7] and [52.2, 59.4]) and Bad-rate intervals ([11.1, 16.2] and [9.7, 14.0]) overlap. Gen’s query differs from the conversation text in two ways, since the SLM interprets the conversation and the query takes the form of a sticker record, and we didn’t test which of the two matters.

Context+Pick, which lets the SLM choose among the ten stickers nearest to the conversation, was rated Good for 38.7% and Bad for 32.4%. That beats Context, which returns the nearest of the same ten, in both Good and Bad rate with no overlap. It can’t be told apart from Reply, and it stays below Gen and Gen+Pick in Good rate and above them in Bad rate, again without overlap.

#### Differences between embedders

In Good rate, the embedders differ only for the two methods that embed raw text. BGE-M3 and Qwen3-Embedding-4B are indistinguishable for every method. Multilingual E5-large was rated Good less often with Reply and Context: 23.1% and 17.8%, against 38.1% and 29.7% for BGE-M3 and 41.6% and 33.0% for Qwen3-Embedding-4B, with no overlap. For the three methods that involve the SLM, the embedders are indistinguishable: 51.4% to 54.5% Good for Gen, 54.1% to 57.8% for Gen+Pick, and 33.2% to 42.6% for Context+Pick. We didn’t test why multilingual E5-large falls behind on raw text.

![Good rate per method and embedder against the random reference](docs/blog/en/fig10-by-embedder.png)

_Pooled Good rate for each method and embedder over the 256 conversations, rated by the two GPT judges. The dashed line marks Random._

#### Screening labels

Split by screening label, each subset has 128 conversations. For every method the strong and weak intervals overlap, in both Good and Bad rate. The largest Good-rate gap is for Gen, at 49.7% on strong and 56.4% on weak cases. We don’t read anything into the split. Within each subset, Context and Reply can’t be told apart either: 27.2% against 35.0% Good on strong cases and 26.4% against 33.4% on weak ones.

![Good rate by screening label for each method](docs/blog/en/fig11-context.png)

_Pooled Good rate for each method on the 128 strong and the 128 weak conversations, rated by the two GPT judges._

#### Candidate selection

The SLM changed the sticker most of the time. With BGE-M3, multilingual E5-large, and Qwen3-Embedding-4B, it kept Gen’s nearest candidate in only 38, 42, and 59 of the 256 conversations. We compared its pick with that nearest candidate using the mean of the two judges’ labels (Good +1, Neutral 0, Bad −1). The pick was rated higher in 73, 77, and 73 conversations, the same in 83, 74, and 57, and lower in 62, 63, and 67. Picking helped a little more often than it hurt with every embedder and for each judge alone, but the margin is small, which fits the overlapping intervals of Gen and Gen+Pick.

Rating all ten BGE-M3 candidates shows what was available. Both judges rated at least one of the ten Good in 242 of the 256 conversations, and on average four of the ten were rated Good by both. The nearest candidate was Good for both judges in 111 conversations, and the SLM’s pick in 125. So in 117 of the 242 conversations with a Good candidate, the SLM picked a sticker the two judges didn’t both rate Good. Each judge alone shows the same pattern: a Good sticker among the ten in 244 conversations for Terra and 255 for Sol, the pick Good in 133 and 163, and the nearest in 123 and 156. A suitable sticker was nearly always there, and often not chosen.

![What SLM selection changed, and whether a Good sticker was among the ten candidates](docs/blog/en/fig12-selection.png)

_Left: the SLM’s pick compared with Gen’s nearest candidate, per embedder, over the 256 conversations, using the mean of the two judges’ labels. Right: for BGE-M3, how often both judges rated a Good sticker among the ten candidates, as the nearest candidate, or as the SLM’s pick._

#### Failures and latency

There were no output failures. All 3,072 requests to the recommendation server returned an answer, none had to be sent again, and every method returned a sticker for every conversation.

Times were measured at the server, with eight requests in flight per embedder and every embedding and SLM call going through OpenRouter. Reply and Context took a median of 0.86 s and 0.85 s per recommendation, Context+Pick 2.71 s, Gen 5.57 s, and Gen+Pick 7.86 s. The 95th percentiles were 5.80 s, 5.69 s, 12.90 s, 21.95 s, and 27.26 s. These are hosted-API latencies under that load, including network round trips and any retries, so they can’t be compared with the local prototype and don’t show how fast the methods would run on local hardware.

![Median and 95th-percentile time per method](docs/blog/en/fig13-method-latency.png)

_Median (bars) and 95th percentile (ticks) of server-side time per recommendation, over 768 requests per method (256 conversations × 3 embedders), with every model called through the hosted API and eight requests in flight per embedder._

#### Judge agreement

The judges gave the same label to 75.2% of the 5,620 stickers that both assessed (Cohen’s kappa 0.62). Outright Good-versus-Bad conflicts were rare: 92 stickers. Most disagreements involve Neutral, and most of those went one way: Terra said Neutral where Sol said Good for 629 stickers, against 171 the other way round. So Sol’s Good rates are higher for every method, for example 57.6% against 48.6% for Gen and 37.0% against 31.4% for Reply.

We therefore rely only on comparisons that hold for both judges:

- Every embedding method is rated Good more often than Random, with no overlap.
- Gen and Gen+Pick are above Reply and Context in Good rate and below them in Bad rate, again with no overlap (Terra 48.6% and 51.1% Good against 31.4% and 24.5%; Sol 57.6% and 60.5% against 37.0% and 29.2%).
- Gen and Gen+Pick can’t be told apart for either judge.

The one comparison that depends on the judge is Context against Reply: Sol’s intervals don’t overlap ([25.7, 32.7] against [33.0, 40.9]), while Terra’s do ([21.2, 28.0] against [27.3, 35.2]).

### E. Limitations

**Different communities.** We tested DCCON stickers on conversations from a different setting. KakaoChatData collects replies from women in their twenties in one-to-one chats, while [DCInside’s 2026 audience report](https://nstatic.dcinside.com/ad/2026/pptfile/2026_dcinside_ad.pdf#page=6) gives a site-wide split of 55% men and 45% women that varies by forum. The chats and the sticker catalog may differ in slang, tone, and references, and the site-wide figures don’t describe who made or used these particular stickers ([KakaoChatData documentation](https://github.com/Ludobico/KakaoChatData#kakaodata)).

**Synthetic annotations.** The records contain semantic errors. Repeated messages and duplicate images also mean that record counts overstate the amount of independent content.

**Few human ratings.** One person rated the 20 development chats, which we used to spot common mistakes and pick three models. No person has rated the final comparison. The rating page and scorer are ready (Section III.E), but until people use them, the results show what two model judges accept, not what users would choose.

**Model-built test data.** A model screened the KakaoChatData pool, and a second model chose the 256 final pairs, keeping clearly connected pairs whose reply carries a reaction a sticker could express. No person has reviewed them, so a strong label doesn’t show that a human reader would agree the reaction changed. The pairs show how the methods behave on clear, context-dependent exchanges; they aren’t a held-out benchmark and don’t represent Kakao chat in general. Each has only two turns, so the context is a single message, and longer conversations remain untested. Because KakaoChatData can’t be redistributed, this report shows no final-comparison conversation, and readers can’t inspect the cases behind the numbers.

**Model judges.** All final ratings come from two GPT-family models served by one provider. They saw three frames of each animation, and they may share blind spots with each other, with the annotation model, and with the SLM, especially for community-specific or ironic uses. Sol gives Good more often than Terra, so conclusions should rest on comparisons both judges support.

**Substituted models.** Two hosted models differ from the plan. The SLM is Qwen3.5-9B, not the Qwen3.5-4B of our prototype, and the third embedder is Qwen3-Embedding-4B, not the Qwen3-Embedding-0.6B chosen in Section IV.C. The hosted multilingual E5-large cuts each record at 512 tokens while the other two read the whole record, so the embedders didn’t see the same amount of text.

**One configuration.** We used one prompt per step and one run at temperature zero, and we didn’t measure how much the outputs vary between runs. Timings are hosted-API latencies with eight requests in flight per embedder, including network round trips and retries, so they don’t show speed on local hardware or for a single user.

**Not comparable with development results.** The final comparison searched full sticker records and returned one sticker per method. The development evaluation searched example messages, rated five stickers per query, and had one human rater.

## V. Related Work

Gao et al. introduced the Sticker Response Selector, which models candidate sticker images together with multi-turn dialogue context, and established conversational sticker selection as a task that needs both visual and dialogue understanding ([Learning to Respond with Stickers](https://arxiv.org/abs/2003.04679)). We take a different route: synthetic text representations searched by pretrained retrieval models.

Wang and Jurgens studied GIF replies using a large collection of text–GIF conversation turns and the PEPE model, connecting visual replies with how they are received ([An Animated Picture Says at Least a Thousand Words](https://aclanthology.org/2021.findings-emnlp.276/)). We share their focus on conversational appropriateness, with Korean community stickers and a smaller catalog.

STICKERCONV uses collaborative agents to construct multimodal empathetic dialogues and generate text-and-sticker responses ([STICKERCONV](https://aclanthology.org/2024.acl-long.417/)). It is a close example of synthetic data for sticker communication; our generated messages instead serve as retrieval documents for an existing catalog.

PerSRV combines offline sticker understanding with online retrieval and personalized ranking, and documents how general-purpose vision-language models struggle with sticker semantics ([PerSRV](https://arxiv.org/abs/2410.21801)). That matches the annotation problems we saw, though we focus on conversational fit and don’t evaluate personalization.

The final comparison borrows two ideas from retrieval research. HyDE has a language model write a hypothetical document that is embedded in place of the query ([Precise Zero-Shot Dense Retrieval without Relevance Labels](https://arxiv.org/abs/2212.10496)), and Query2doc expands the query with a generated pseudo-document ([Query2doc](https://arxiv.org/abs/2303.07678)). Our Gen method follows this idea, with the SLM writing a sticker record in the same schema as the catalog. RankGPT has a large language model reorder retrieved candidates ([Is ChatGPT Good at Search?](https://arxiv.org/abs/2304.09542)); our pick step asks a small language model to choose one of ten and explain why.

### Project tools

The crawler uses Python and Pillow, and the raw snapshot is hosted on Cloudflare R2. The pilots used sentence embeddings and FAISS; the main dense search scored normalized vectors directly. For the final comparison, the SLM, the embedders, and the two model judges were called through the [OpenRouter](https://openrouter.ai) API. The local prototype behind the demo page runs the SLM on the [llama.cpp](https://github.com/ggml-org/llama.cpp) server and computes the embeddings with PyTorch. [chat_server.py](experiments/scripts/chat_server.py) serves the demo page and its API, [run_cases.py](experiments/chat/run_cases.py) sends the conversations and saves every answer, and [evaluate.py](experiments/chat/evaluate.py) draws the rating sheets, sends them to the model judges, writes the rating page for people, and scores the ratings. [make_figures.py](docs/blog/make_figures.py) draws the figures as HTML and renders them with headless Chrome and Pillow. Scores are in [final-results.json](experiments/results/chat/final-results.json). The server’s answers for the final comparison repeat the KakaoChatData text and aren’t published; [experiments/results/chat](experiments/results/chat) holds the answers for the prompt-development conversations and for the first, unreported run. The [experiment guide](experiments) links to the configurations and scripts.

## VI. Conclusion: Discussion

We set out to search meme stickers by what the sender means. Five pilots shaped the annotation format, from how we sample GIF frames to writing examples from the sender’s side, and a local vision language model turned 6,504 stickers into searchable records with 65,040 example messages.

The development check showed that retrieval could find a suitable sticker while still returning many unsuitable ones. We then ran the final comparison on 256 KakaoChatData conversations that a language model chose from the context-sensitive pool, with a hosted Qwen3.5-9B as the SLM and two GPT models judging the returned stickers from their images. In their judgment, every search method beat random choice, and adding the raw conversation to the query didn’t help: Context was rated Good for 27% of its outputs against 34% for Reply, a gap that holds in the pooled view and for one judge but not the other. Having the SLM write a sticker record to search with raised the Good rate from 34% to 53% and cut the Bad rate from 37% to 14%. Letting it then pick among the ten nearest stickers gave 56% and 12%, which can’t be told apart from Gen alone. A sticker both judges rated Good was among BGE-M3’s ten candidates in 242 of the 256 conversations, but the SLM picked one in only 125. These are model judgments on a curated set, not human ratings, and they come from a 9B SLM instead of the planned 4B and from a third embedder our development work didn’t choose.

Community-specific meme knowledge may be one cause. A sticker’s conventional use can depend on references, irony, and shared habits that aren’t visible in the image and that shift over time. We didn’t measure that, so it remains a hypothesis. The failures we did observe have more immediate causes: OCR mistakes, visual hallucinations, unsupported emotion labels, confusion about the sender’s direction, and repetitive examples. Fixing those records may matter as much as adding a stronger model after retrieval.

### References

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
11. J. Chen et al., “M3-Embedding: Multi-Linguality, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation,” Findings of ACL, 2024. [Paper](https://arxiv.org/abs/2402.03216).
12. L. Wang et al., “Multilingual E5 Text Embeddings: A Technical Report,” arXiv:2402.05672, 2024. [Paper](https://arxiv.org/abs/2402.05672).
13. Y. Zhang et al., “Qwen3 Embedding: Advancing Text Embedding and Reranking Through Foundation Models,” arXiv:2506.05176, 2025. [Paper](https://arxiv.org/abs/2506.05176).
14. ggml-org, “llama.cpp.” [Source repository](https://github.com/ggml-org/llama.cpp).

## About the PDF

The [IEEE-format PDF](docs/submission/read-the-room.pdf) and its [LaTeX source](docs/final/final-blog-structure.tex) were submitted before the final comparison was run, so they still describe it as planned.

<details>
<summary>Build the PDF</summary>

Use a TeX installation with XeLaTeX, IEEEtran, xeCJK, and the TeX Gyre fonts. Install Noto Sans CJK KR for the Korean text. The source also supports Apple SD Gothic Neo on macOS.

```sh
cd docs/final
latexmk -xelatex final-blog-structure.tex
```

</details>
