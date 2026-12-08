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
- [About the PDF](#about-the-pdf)

[IEEE-format PDF](docs/submission/read-the-room.pdf) · [LaTeX source](docs/final/final-blog-structure.tex) · [Dataset access](docs/PUBLIC_DATASET_ACCESS.md) · Video: coming soon

In many online chats, a sticker often says more than the message next to it. Picking the right one is about intent, not wording, and that turns out to be hard to search for. We set out to build a recommender for DCCON, the community-made meme stickers of DCInside, and to test it on conversations where the earlier message changes what a reply means.

**Key findings**

- A local vision language model turned 6,504 stickers into text records we could search. When it misread an image, the mistake usually carried through the whole record.
- On 20 real chats from the KakaoChatData dataset, the best embedding models found at least one suitable sticker for 17 of them, but more than half of the stickers they returned were rated Bad.
- Adding the whole conversation to the search query made results worse. On 48 conversations we wrote for testing, the Good rate fell from 48% to 24%.
- Having a small language model (SLM) describe the sticker we needed, then pick among the search results, brought the Good rate back to the reply-only level. On 40 KakaoChatData conversations it cut the Bad rate from about 50% to about 20%, but it didn’t find more good stickers.

Two Claude models rated the final results by looking at the sticker images. We haven’t had people rate them yet.

## I. Introduction

Imagine replying “미쳤다 ㅋㅋ” (roughly, “that’s insane”) to a friend. If they just told you they won a scholarship, you want a celebratory sticker. If they just lost their assignment file an hour before the deadline, you want shock, or sympathy. Same words, opposite intent.

![The same Korean reply conveys celebration in one chat and sympathy or shock in the other](docs/blog/en/same_message.png)

A good sticker recommender has to work out what the user means, and that depends on what came before.

Tag search can’t do that on its own. DCCON listings come with package-level tags and sticker titles, but they rarely say how an individual sticker is meant to be used, and a caption or a grin doesn’t tell you whether it’s sincere or sarcastic. Before we could search by reaction, we had to write a description of each sticker’s intended use ourselves.

The task itself is easy to state: given the other person’s message and the reply the user is about to send, return a sticker from a fixed catalog. Often more than one sticker fits, and a sticker can be on topic and still send the wrong reaction.

We worked through it in five stages. We built the catalog, ran small pilots to decide what a sticker record should contain, annotated the catalog with a local vision language model, benchmarked nine embedding models with human ratings, and finally tested whether conversation context and an SLM improve recommendations.

![Five project stages, from collecting the catalog to the final comparison; each lists what it produced and what it taught us](docs/blog/en/fig2-progression.png)

The project addresses four questions:

1. How should we describe meme stickers so we can find one that fits a conversation?
2. What useful information, and what errors, come out of synthetic annotation?
3. How well do different embedding models retrieve suitable stickers?
4. Can an SLM improve recommendations by turning the conversation into a better query for vector search, or by choosing among the retrieved candidates?

## II. Datasets

### A. Collecting the sticker catalog

We wrote a [Python crawler](crawler/crawl_dccon.py) that reads DCInside’s weekly DCCON ranking, takes the top 100 packages, and downloads every sticker in each one. For each package we saved its title, description, creator, and tags; for each sticker, its title, source URL, and image properties. Pillow identifies the image format and GIF frame timings, and SHA-256 hashes catch byte-identical files.

Here is what we gathered on November 12, 2026:

| Property | Count |
| --- | ---: |
| Packages | 100 |
| Sticker records | 8,245 |
| Successful image downloads | 8,218 |
| Failed image downloads | 27 |
| Unique image hashes among successful downloads | 8,052 |

That gave us the images, but not what we needed to search them. Package names and sticker titles mostly identify a collection or act as internal labels. They rarely said what a sticker means or when someone would send it.

### B. Turning images into searchable text

You can’t match chat text against a picture directly, so we first had to put each sticker into words. Qwen3.8-Flash-Next, a vision language model running on our own desktop GPU (Section II.E), wrote a record for every sticker: the text in the image, what it shows, the reaction it conveys, when you’d use it, and a few messages someone might send with it. At search time we embed those records and return the image each one belongs to.

We wanted the records to say how a sticker gets used, not just what it looks like. Take a character holding out its arms. That’s the picture. “Comforting a friend” is when you’d send it, and “I’ll be here for you” is the kind of thing you’d type next to it. We kept these in separate fields so we could test which one works best for search.

Doing this up front means the slow part happens only once. Records are generated once, stored, and reused across every embedding model and conversation, so nothing has to look at thousands of images at query time. We didn’t train any model on the records; they are documents that pretrained embedding models search. The example messages are synthetic: they show how the model thinks each sticker would be used, not how people actually used it. The catch is that search only knows what the record says. If the model misreads a caption or guesses the wrong intent, that mistake ends up in every field. So every record stays linked to its original image, and every evaluation in this post rates the image, not the text. The prompt, preprocessing, and generation settings are in [Appendices A and B](docs/final/appendices.tex).

We still think it’s a fair trade. There’s no record of which DCCON people actually send after which messages, so generating examples was the practical way to link the images to chat text. They don’t have to be perfect labels, just close to what someone might type, since nothing is scored against them. And because the records are built ahead of time, a bad one can be spotted and regenerated without touching anything else.

### C. Pilot tests: working out what to search

Before annotating thousands of stickers, we ran five small pilots on subsets of a few hundred. Each used a different subset and procedure, so they are exploration rather than benchmarks.

| Pilot | Data | Main investigation |
| --- | --- | --- |
| 1 | 378 annotated stickers | Descriptions, examples, situations, conversational context, image retrieval, and generated queries |
| 2 | 32-image trial, expanded to 320 stickers | Image-grounded annotations, direct retrieval, query generation, and candidate selection |
| 3 | 320 stickers with 9,600 example messages | Example-based retrieval, encoder comparison, and emotion signals |
| 4 | 32 individually inspected stickers with 960 examples | Example diversity, aggregation, and similarity cutoffs |
| 5 | 320 stickers with several annotation fields | Weighted signals, rank fusion, and example clustering |

**Pilot 1: descriptions can point at the wrong reaction.** We embedded image descriptions, captions, and usage tags with multilingual E5-small, then indexed 1,890 example replies and 1,890 usage situations separately. We also tried SigLIP 2 image search, adding the previous message to the query, and having a local Qwen3.5-2B write reaction or visual descriptions. The interface showed which text produced each match. In one case, a message of surprised admiration at a friend’s success retrieved an apology sticker first. When we rewrote the query by hand as admiration and congratulations, a praising sticker came out on top. That suggested searching with a description of the intended reaction rather than the raw message.

**Pilot 2: grounding records in the image.** We generated annotations from the images themselves, starting with 32 stickers and growing to 320 (160 static, 160 GIFs) across all 100 packages. Records separated visible text, visual description, reaction intent, evidence, and uncertainty. GIFs were shown as five frames spread across playback, so the model could see changes a first-frame preview would miss. On this index we compared direct retrieval, SLM-written queries, and SLM selection from the top ten. A generated query found a hugging sticker for a comfort message that direct retrieval had missed. Selection, though, sometimes chose an unsuitable sticker, even for a plain announcement where it was allowed to pick nothing. A 24-query side test of E5-small against a Korean-tuned version reshuffled the rankings without a clear winner on slang or context.

**Pilot 3: emotions aren’t reactions.** We generated 30 Korean example messages for each of the 320 stickers (9,600 in total), compared E5-small with KURE-v3, and tried aggregating example similarities. We also ran an emotion classifier trained on KOTE (a Korean dataset of online comments tagged with 43 emotions) on the input and rewarded stickers with overlapping emotion tags. That made emotion contributions visible and exposed the problem: being sad yourself and comforting someone who is sad share vocabulary but call for different stickers.

**Pilot 4: thresholds as a filter.** For 32 hand-inspected stickers with 960 examples, the interface showed every rank, each sticker’s closest example, and how many examples contributed. A similarity cutoff of 0.85 counted 53 matches with E5 and none with KURE-v3, so the same number means very different things for different models. A cutoff can still be a useful filter for dropping weak matches, but it has to be tuned for each model.

**Pilot 5: combining signals.** We combined example similarity, emotion overlap, image text, reaction intent, and visual description using weighted sums, weighted reciprocal-rank fusion, per-signal cutoffs, and example clustering. We didn’t settle on final weights, but that wasn’t the main goal. Seeing every signal side by side gave us a feel for which ones mattered and how changing one reshuffled the results. For example, an emotion match could lift a sticker whose situation was wrong.

Together, the pilots told us what the final record needed: separate fields for different kinds of information, an explicit sender intent, and recorded uncertainty and provenance.

### D. The annotation schema

| Field | Purpose |
| --- | --- |
| image_text | Text visibly present in the image |
| visual | Observable appearance and sampled animation changes |
| reactions | Reaction intents and supporting evidence |
| emotions | Optional emotion labels with evidence |
| usage | Sender intent, suitable contexts, unsuitable contexts, and tone |
| examples | Ten synthetic messages from the sticker sender’s perspective |
| uncertain | Ambiguous observations or interpretations |

Two principles shaped the schema. First, observation and interpretation stay apart. A caption or an object is evidence; sarcasm or affection is an interpretation that should point to that evidence. Second, examples are written from the sender’s side. A comforting sticker gets comforting messages, not descriptions of the other person’s distress.

We also allowed zero to three emotion labels instead of forcing three. The vision model picks them from the 43-label KOTE vocabulary, so they are the model’s choices, not classifier probabilities. And we cut the examples from 30 to ten per sticker, with instructions and checks against repetition. We made that call because our compute was limited, not because we tested ten against thirty.

### E. Generating annotations on a desktop GPU

We ran SC117’s abliterated IQ3_S build of [Qwen3.8-Flash-Next](https://huggingface.co/SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF). Many DCCONs lean on rough slang, teasing, and strong reactions, and we hoped this build would write examples closer to how people actually talk online. We used Strata because it let us run the quantized model on our desktop and gave our Python scripts a local API for sending images and saving responses. The machine had an AMD Ryzen 9 5950X, 64 GB of RAM, and an RTX 3090 with 24 GB of VRAM.

Static images became RGB PNGs with transparency flattened onto white, and animations became five-frame strips sampled at 0, 25, 50, 75, and 100% of playback. Before scaling up, we revised the prompt against small schema trials. We also compared high and low thinking on three images. More reasoning didn’t fix recognition errors. We ran the main generation with thinking off.

For the full run, we sent images one at a time with the temperature at zero and a 3,000-token cap on each answer. Every answer went through a script that checked it was valid JSON, used only allowed emotion labels, had ten examples that were all different once spacing and punctuation were ignored, and didn’t copy the image’s caption into more than two of them. Anything that failed was retried, and we saved the raw response and the error so we could see what went wrong.

The runs took about 33 hours 24 minutes of worker time, or about 63 hours from first request to last saved result including pauses and restarts, at a median of 14 seconds per successful image ([run report](datasets/strata-2026-11-30/run-report.md#how-long-did-it-take)). We planned to annotate all 8,218 images, but the machine failed before the batch finished, so the 6,504 completed records became our catalog.

| Property | Count |
| --- | ---: |
| Annotated sticker records | 6,504 |
| Static records | 3,953 |
| Animated records | 2,551 |
| Unique image hashes | 6,369 |
| Synthetic example-message occurrences | 65,040 |
| Distinct example strings | 46,999 |

![Catalog and annotation counts, annotation coverage, and the most frequent emotion labels](docs/blog/en/fig3-dataset.png)

*Annotation status of the 8,218 downloaded images, the static and animated split, and the twelve most frequent of the 43 emotion labels (a record can carry up to three).*

The [annotation snapshot](datasets/strata-2026-11-30) includes the prompts, settings, and provenance. Every record passed the format checks; Section IV.B shows what format checks miss.

### F. Conversation data

Real conversations come from [KakaoChatData](https://github.com/Ludobico/KakaoChatData), which holds 73,384 message–reply pairs. It’s a public GitHub dataset, made for chatbot development, that was built from AI Hub’s Korean everyday-conversation data. Its author kept only one-to-one chats whose replies come from women in their twenties and removed personal information. We treat `req` as the other person’s message and `res` as the user’s reply. We drew two samples from it: a small random one for choosing models (Section III.B), and a screened one in which the earlier message changes how the reply reads (Section III.C).

> **Placeholder:** test conversations for the final comparison. To be written after the final experiments are rerun.

## III. Methodology

### A. Embedding models

We compared nine embedding models, all used off the shelf without fine-tuning: KURE-v1, Korean Snowflake Arctic Embed, Kanana-2-1.3B, BGE-M3, multilingual E5-large, Harrier-0.6B, Qwen3-Embedding-0.6B, Qwen3-Embedding-4B, and KURE-v2. Eight produce a single vector per text; KURE-v2 uses token-level late interaction.

We searched each sticker through its ten example messages. The query was the other person’s message plus the user’s reply, and each example was compared on its own: if the query was close to any one of them, say “I’ll be here for you,” that sticker ranked high. Other settings followed each model’s own recommendations.

As a lexical baseline, we added BM25 (classic keyword search that ranks by shared words, giving rare words more weight) over the reply text against each sticker’s grouped examples.

### B. Picking embedding models with human ratings

To decide which embedding models to keep, we picked 20 real KakaoChatData conversations at random. We skipped replies shorter than 2 or longer than 40 characters, and rows that pack several messages into one. For each conversation, every model searched the whole catalog and returned its top five stickers. All nine models searched with the other person’s message plus the reply, and BM25 searched with the reply alone.

One of us then rated every sticker in a simple tool that showed only the conversation and the sticker images, with GIFs playable. It hid which model returned each sticker, its score, and its generated description, so none of those could sway the rating. Each sticker got one of three labels:

- **Good (+1):** fits the reply naturally in context.
- **Neutral (0):** neither clearly fitting nor clearly wrong.
- **Bad (−1):** awkward, conflicting, or inappropriate.

If the same image came up more than once for a conversation, it was rated once but counted every time it appeared. To sum up each model in one number, we used the mean rating: the number of Good stickers minus the number of Bad ones, divided by the total. It runs from −1 (all Bad) to +1 (all Good).

We also report two simpler numbers. The Bad rate is the share of stickers rated Bad. Success@5 is the share of conversations where at least one of the five stickers was Good, which tells us whether a good option showed up at all, even if the rest of the list was poor.

In total, that came to 1,000 ratings from one person. Because we used these same conversations to pick models, we treat the results as a development check, not a final test.

### C. Finding conversations where context matters

In a random sample, most replies mean the same thing with or without the previous message, so they tell us little about whether context helps. We screened the KakaoChatData pairs in two steps. A judge first interpreted the reply alone, then interpreted it with the previous message and decided whether the right reaction changed:

- **Strong:** the reply alone would lead to an unsuitable reaction.
- **Weak:** context resolves an ambiguity or changes the tone or intensity.
- **Same:** context doesn’t materially change the reaction.
- **None:** no sticker would suit the exchange.

The judge was Claude Haiku 5.5 with reasoning effort set to none. Candidates for the retained pool were judged repeatedly, and the majority label was kept.

| Label | Pairs |
| --- | ---: |
| Strong | 753 |
| Weak | 6,885 |
| Same | 38,840 |
| None | 14,266 |
| Total screened | 60,744 |
| Retained: Strong + Weak | 7,638 |

That keeps 12.57% of the screened pairs. The labels measure whether a reply’s reading changes once context is added; the pool is not a set of deliberately built pairs with one reply under two contexts. They are also model judgments, and spot checks turned up questionable keeps, including unsupported readings and message–reply pairs that don’t connect.

### D. The final comparison

The final comparison runs six methods on the same conversations, and each returns one sticker per conversation. Five were planned in advance. The sixth, Context+Pick, is the second workflow of our demo, and we added it as an extra condition.

> **Placeholder:** test conversations and search setup for the final comparison. To be written after the final experiments are rerun.

**Embedders.** We used the three chosen in Section IV.C: [BGE-M3](https://arxiv.org/abs/2402.03216), [multilingual E5-large](https://arxiv.org/abs/2402.05672), and [Qwen3-Embedding-0.6B](https://arxiv.org/abs/2506.05176), each set up the way its authors recommend.

**SLM.** We used Qwen3.5-4B (ggml-org GGUF, Q8_0) served by [llama.cpp](https://github.com/ggml-org/llama.cpp) in Docker on one NVIDIA RTX A6000. Reasoning was off, temperature zero, and output constrained by a JSON schema, with an 8,192-token context and at most 1,024 new tokens for a record and 256 for a selection. The SLM sees the last six turns of the conversation. The prompts are in the “SLM Recommendation Prompts” section of the [technical appendices](docs/final/appendices.tex); the settings table there belongs to an earlier laptop prototype.

| Method | What it does |
| --- | --- |
| Random | Draws uniformly from the 6,504 stickers, three draws per conversation |
| Reply | Embeds only the user’s last message and returns the nearest sticker |
| Context | Embeds the whole conversation, with speaker labels, and returns the nearest sticker |
| Gen | The SLM writes a full sticker record for an imagined sticker that would fit; we embed it like a catalog record and return the nearest sticker |
| Gen+Pick | Uses the same generated record, then the SLM picks one of the ten nearest stickers |
| Context+Pick *(extra)* | The SLM picks one of the ten stickers nearest to the conversation |

When the SLM picks, it sees the conversation plus a short profile of each candidate: what the sender means, where it fits, its tone, its emotions, and any text in the image.

Each method changes one thing from the one before it. Random shows what you’d get by chance. Reply checks how far plain text matching goes. Context adds the earlier messages. Gen has the SLM spell out what kind of sticker is needed before searching, and Gen+Pick lets it choose from the top ten instead of taking the closest match. Gen and Gen+Pick start from the same ten candidates, and so do Context and Context+Pick, so any difference within each pair comes from the picking step alone.

We ran every method except Random once with each of the three embedding models, so each one answered 264 requests (88 conversations × 3 models). Random drew three stickers per conversation instead, so every method ends up with three answers per conversation.

![How each compared method builds its query and picks its final answer](docs/blog/en/fig5-workflows.png)

*Blue steps embed text with one of the three embedders, orange steps call the SLM, and every method searches the same 6,504 sticker records.*

Our [demo page](experiments/chat/index.html) runs Gen and Context+Pick side by side on any conversation you type. Gen shows the sticker record the SLM wrote and the five closest stickers; Context+Pick shows the ten closest stickers, the one the SLM chose, and why. Take “나 또 1등함” / “이번에도 공부 하나도 안 했는데” / “와 대단하다” (“I came first again” / “And I didn’t study at all this time either” / “Wow, impressive”). Gen returned a sincere praise sticker after 3.4 seconds of SLM time. Context+Pick read the reply as sarcastic and chose its eighth candidate in under a second.

![The demo page showing both workflows for one conversation](docs/blog/demo.png)

*The demo on a prompt-development conversation. It illustrates the interface and is not a result.*

### E. Evaluation with model judges

Two model judges rated the final comparison: Claude Opus 5.5 and Claude Sonnet 5.5, run as Claude Code subagents with default settings on December 8, 2026. Each judge’s work was split across seven independent sessions, four for the constructed set and three for the KakaoChatData sample, each covering 12 to 14 conversations.

The judges looked at rating sheets rendered as images. A sheet shows the conversation with the reply marked, followed by up to eight shuffled, numbered stickers that the methods returned for it; conversations with more stickers continue onto further sheets. Still stickers appear as one image and animated ones as three frames: first, middle, and last. Byte-identical images share one number, so each judge rated each distinct image once, and that rating counts for every method that returned it. The judges saw no method names, similarity scores, annotations, screening labels, or intended reactions. There were 268 sheets, 147 for the constructed set and 121 for the KakaoChatData sample.

The prompt is the judge prompt from the [technical appendices](docs/final/appendices.tex), adjusted only for the sheet layout; the exact text is `JUDGE_PROMPT` in [evaluate.py](experiments/chat/evaluate.py). It uses the Good/Neutral/Bad rubric from Section III.B, asks for a reason and the visual evidence behind each label, and lets the judge mark an image it can’t judge. We had the judges rate images rather than annotations on purpose: if an annotation is wrong, judging it would reward a method for repeating the mistake.

Each judge rated 1,034 stickers for the constructed set and 873 for the KakaoChatData sample. For BGE-M3 this includes all ten Gen candidates for every conversation, which separates “nothing suitable was retrieved” from “something suitable was retrieved but not chosen.” We did this for one embedder only, to keep the number of ratings manageable.

**Metrics.** We report the Good rate, Bad rate, mean rating (as in Section III.B), output failures, and time per request. A conversation for which a method returned nothing stays in the denominator as neither Good nor Bad and counts as an output failure. Strong and weak KakaoChatData cases, and paired and single constructed conversations, are reported separately. Intervals are 95% percentile bootstrap intervals over conversations, with 2,000 resamples. Time is measured on the server with requests sent one at a time. For Gen it is the SLM record time plus search time, and Gen+Pick adds the pick call.

We report each judge separately and a pooled view, in which each judge’s label counts once, so a pooled rate is the average of the two. Where we need one verdict per sticker, such as whether both stickers of a contrast pair were Good, pooled Good means both judges said Good. Agreement is reported as the share of matching labels and as Cohen’s kappa.

People can rate the same sheets. A file named `ratings-<name>.<part>.json` placed next to the judges’ files is scored by the same script as one more judge.

## IV. Evaluation & Analysis

### A. The pilots: similar text isn’t a suitable sticker

Across the pilots, the same gap kept appearing between what is textually similar and what actually fits. Description search retrieved an apology for a message of admiration. Example search matched similar phrases from different situations. Emotion overlap promoted stickers whose specific meaning didn’t fit the exchange.

Generated queries sometimes helped by spelling out the reaction we needed, but they brought their own errors: dropped intent, confusion about who was speaking, invented visual details, and copies of the examples in the prompt. Candidate selection could only choose from what retrieval returned, and it sometimes chose something inappropriate even though it was allowed to pick nothing.

### B. Annotation quality: valid JSON, wrong meaning

We audited eight successful records from an earlier generation snapshot, with an AI assistant checking each one against its image. All eight passed structural validation. One was usable as-is for exploratory retrieval, three needed edits, and four needed to be redone. Eight records can’t estimate dataset-wide accuracy, and this wasn’t an expert human review, but the error patterns were concrete:

- Stylized or cropped text was transcribed incorrectly.
- Objects and actions were misidentified.
- Animation changes were invented from sparse frames.
- Emotion labels went beyond the visible evidence.
- Synthetic examples repeated one meaning or inherited an incorrect interpretation.

The worst failures cascade. If the model reads an object as money, the reactions, contexts, and all ten examples become about money. A record can be valid JSON and internally consistent while describing the wrong sticker.

![Two annotation records from the audit, one judged usable and one with a visual error](docs/blog/en/fig4-record.png)

*Record (a) was judged usable. In record (b) the model says the hand squashes the character’s cheeks when it actually holds the body, and that error carries into the reaction, an emotion label, and the examples. Field values are translated.*

### C. Development results: good candidates, poor lists

The [development leaderboard](experiments/results/human-eval/queries-20/top3-selection.json) has 100 rated positions per system across 20 conversations.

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

*Each bar is 100 rated sticker positions across 20 conversations.*

All embedding rows use the same context-plus-reply queries against the example messages. BM25 uses the reply alone, so it differs from them in both method and input. We carried the top three by mean rating, Qwen3-Embedding-0.6B, multilingual E5-large, and BGE-M3, into the final comparison. That ordering holds for this sample and rubric, not in general.

A bigger problem was the gap between finding a good candidate and returning a good list. E5-large and BGE-M3 each found at least one Good sticker for 17 of 20 conversations, yet 54% and 57% of their recommendations were Bad. That gap is why we tried better queries and candidate selection next. Model size wasn’t decisive either: Qwen3-Embedding-0.6B beat its 4B sibling here, though with 20 conversations and one rater the top scores are close.

The embedders also disagree a lot about what to return. Over the 20 development chats, the pairwise overlap of their top five ranged from 4.0% to 20.0%. In the two demo workflows, measured on the nine conversations we used to write the SLM prompts, overlap was 15.6% to 26.7% for SLM-written records (top five) and 13.3% to 20.0% for raw conversations (top ten). Overlap isn’t relevance, but it does mean the choice of embedder changes what a user would see.

![Share of retrieved stickers that two embedders have in common](docs/blog/en/fig6-embedding-agreement.png)

*Mean overlap for each pair of embedders, for the development queries (20 chats, top five) and for the two demo workflows (nine conversations).*

### D. Final comparison results

*These numbers come from our first run of the final comparison. We are redoing it, so they will change.*

We ran the comparison on 40 KakaoChatData conversations and 48 constructed ones. Unless noted, every number here is a pooled rating from the two Claude judges. Each pooled row rests on 240 ratings for the KakaoChatData sample and 288 for the constructed set: three outputs per conversation, two judges. Per-judge, per-embedder, and per-subset numbers are in [final-results.json](experiments/results/chat/final-results.json).

KakaoChatData sample, 40 conversations (20 strong, 20 weak):

| Method | Good rate [95% interval] | Bad rate | Mean rating | Output failures | Median time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Random | 2.5% [0.8, 5.0] | 64.6% | −0.62 | 0 | — |
| Reply | 22.5% [15.0, 30.8] | 49.6% | −0.27 | 0 | 0.05 s |
| Context | 20.8% [13.8, 28.3] | 49.2% | −0.28 | 0 | 0.05 s |
| Gen | 19.6% [12.5, 27.9] | 21.2% | −0.02 | 3 of 120 | 3.18 s |
| Gen+Pick | 21.7% [14.2, 30.0] | 18.8% | +0.03 | 3 of 120 | 4.10 s |
| *Extra:* Context+Pick | 25.4% [16.7, 34.2] | 38.3% | −0.13 | 0 | 1.04 s |

Constructed conversations, 48 conversations (16 contrast pairs, 16 single):

| Method | Good rate [95% interval] | Bad rate | Mean rating | Output failures | Median time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Random | 7.0% [3.1, 11.5] | 54.0% | −0.47 | 0 | — |
| Reply | 48.3% [40.3, 56.2] | 25.0% | +0.23 | 0 | 0.05 s |
| Context | 23.6% [16.7, 30.6] | 42.4% | −0.19 | 0 | 0.05 s |
| Gen | 39.9% [30.9, 49.6] | 18.8% | +0.21 | 4 of 144 | 3.18 s |
| Gen+Pick | 47.6% [38.2, 56.9] | 18.4% | +0.29 | 4 of 144 | 4.10 s |
| *Extra:* Context+Pick | 37.5% [28.1, 47.2] | 31.9% | +0.06 | 0 | 1.04 s |

Output failures count requests, out of conversations × 3 embedders, for which a method returned no sticker. Median time is per recommendation over both sets. One Random sticker that Sonnet marked as impossible to judge is excluded from the constructed-set rates.

![Good, Neutral, and Bad shares for each method on both conversation sets](docs/blog/en/fig9-final-ratings.png)

*Share of pooled model-judge labels for each method, with its Good rate, 95% interval, and mean rating on the right.*

#### Retrieval beats chance on both sets

Every embedding method was rated Good more often than Random on both sets, and no method’s interval overlaps Random’s. On the constructed set, Reply reached 48.3% Good against Random’s 7.0%. Retrieval over the annotation records finds stickers the judges accept far more often than chance does.

#### Raw context makes retrieval worse

We expected the full conversation to help. On the constructed set it did the opposite: Context fell to 23.6% Good from Reply’s 48.3%, and the two intervals don’t overlap. The drop holds for every embedder: BGE-M3 went from 52.1% to 34.4%, multilingual E5-large from 38.5% to 15.6%, and Qwen3-Embedding-0.6B from 54.2% to 20.8%. On the two-turn KakaoChatData conversations, the two methods were indistinguishable (22.5% and 20.8% Good, 49.6% and 49.2% Bad).

#### The SLM recovers quality and mostly removes bad picks

On the constructed set, Gen brought the Good rate back to 39.9% and Gen+Pick to 47.6%, level with Reply, with a lower Bad rate (18.4% against 25.0%). The three intervals overlap, so we can’t rank them. Both judges agree on the order Context, then Gen, then Gen+Pick; they disagree on whether Gen+Pick beats Reply.

On the KakaoChatData sample, all five embedding methods sit between 19.6% and 25.4% Good, with overlapping intervals. Where they differ is the Bad rate: about 50% for Reply and Context, but 21.2% for Gen and 18.8% for Gen+Pick. Those labels moved to Neutral, which rose from 67 and 72 of 240 to 136 and 137, while Good stayed between 47 and 54. Context+Pick lands in between on both sets (38.3% and 31.9% Bad), and its Good intervals overlap with every other embedding method.

#### No embedder wins consistently

No embedder is ahead across methods and sets. With 40 or 48 conversations per estimate, a few points between embedders is within sampling noise. The one large gap is Context on the constructed set, described above.

![Good rate per method and embedder against the random reference](docs/blog/en/fig10-by-embedder.png)

*Pooled Good rate for each method and embedder over 40 or 48 conversations. The dashed line marks Random.*

#### Contrast pairs: reading context changes the answer, not the outcome

Split by screening label, the KakaoChatData sample has 20 conversations per subset, and no method shows a clear difference between strong and weak cases. We don’t read anything into that split.

The contrast pairs are the sharper test. Reply can’t tell the two contexts of a pair apart, and it returned the same sticker for both in all 48 pairs (16 pairs × 3 embedders). Yet it had the most pairs in which both stickers were rated Good by both judges: 14 of 48. The methods that read the context returned different stickers for the two contexts almost every time (the same sticker in only 1 to 4 of 48), but both answers were Good in only 1 to 6 of 48. A generic sticker, such as a plain “고생했어” (“you worked hard”), often works in both contexts, and switching stickers rarely beats it.

Per judge, Opus rated both stickers Good in 19 of 48 pairs for Reply and at most 7 for any other method. Sonnet did so in 14 for Reply and 13 for Gen+Pick.

![Good rate by screening label and by paired or single conversation, with contrast-pair counts](docs/blog/en/fig11-context.png)

*Left: the KakaoChatData sample split by screening label. Right: the constructed set split into paired and single conversations, with the number of pairs whose two stickers were both rated Good by both judges and the number that received one sticker for both contexts.*

#### Selection: the right sticker is often there but not picked

The SLM changed the sticker most of the time, keeping the nearest candidate in only 12 to 15 of 88 conversations per embedder. Compared with the nearest candidate, its pick was rated higher about as often as lower on the KakaoChatData sample (37 and 36 conversations, summed over the three embedders) and somewhat more often higher on the constructed set (46 and 35). With Qwen3-Embedding-0.6B on the constructed set, it was rated lower more often than higher (14 and 10).

Rating all ten BGE-M3 candidates shows what was available. Over both sets, both judges rated at least one of the ten Good in 58 of 86 conversations (two conversations had no output). The nearest candidate was Good in 20 of those, and the SLM’s pick in 26. On the KakaoChatData sample alone the counts are 18, 5, and 5 of 39; on the constructed set, 40, 15, and 21 of 47. A suitable sticker was usually there, and it usually wasn’t chosen.

![What SLM selection changed, and whether a Good sticker was among the ten candidates](docs/blog/en/fig12-selection.png)

*Left: the SLM’s pick compared with the nearest Gen candidate, per embedder, over both sets. Right: for BGE-M3, how often both judges rated a Good sticker among the ten candidates, as the nearest candidate, or as the SLM’s pick.*

#### Failures and latency

In 7 of 264 generation requests, the SLM hit the 1,024-token limit inside an unterminated JSON string, so both Gen and Gen+Pick returned nothing. Constructed conversation T47 failed in all three sessions, as did one KakaoChatData pair. T14 failed only in the Qwen3-Embedding-0.6B session, while the other two sessions produced the same valid record. So temperature zero didn’t guarantee identical output across server restarts. Where generation succeeded in all three sessions, though, the record was identical across them for all 46 such constructed conversations and all 39 such KakaoChatData pairs. The other 792 requests (Reply, Context, and Context+Pick) had no failures, and the demo workflows had returned valid output for all 162 prompt-development requests.

Plain embedding took about 0.05 s per recommendation (median). Context+Pick took 1.04 s, Gen 3.18 s, and Gen+Pick 4.10 s, measured one request at a time on one GPU shared by the SLM and the embedder.

![Median and 95th-percentile time per method](docs/blog/en/fig13-method-latency.png)

*Median (bars) and 95th percentile (ticks) of server-side time per recommendation, over 264 requests per method, or 257 for Gen and Gen+Pick, whose seven failed requests have no time.*

#### Examples

The figure below shows three contrast pairs, the sticker each of four methods returned with BGE-M3, and each judge’s label (Opus, then Sonnet). We picked these after seeing the results to show three different outcomes, so they aren’t representative. In P10 (“맛있겠다”, “looks delicious”), Reply returned one sticker that both judges rated Bad in both contexts, while Gen+Pick returned stickers both judges rated Good in both. In P06 (“고생했어”, “you worked hard”), Reply’s single sticker was rated Good by both judges in both contexts, while Gen returned a sticker rated Bad by at least one judge in each. In P01 (“그래 잘했다”, “well, good job”), Gen+Pick chose a sticker that both judges rated Bad in both contexts.

![Three contrast pairs with the sticker each method returned and each judge’s label](docs/blog/en/fig14-examples.png)

*Each row is one constructed conversation with its intended reaction (hidden from the methods and judges), the first frame of each method’s sticker, and one label per judge.*

One sticker, a dancing character with no text, came up three times across these six conversations (T11 with Gen, T12 and T02 with Gen+Pick) and was rated Bad by both judges every time. The figure shows only first frames, while the judges saw three frames of each animation, so a frame can look unrelated to its label (T02, Context).

#### How much the judges agree

The judges gave the same label to 67.1% of the 873 KakaoChatData stickers (Cohen’s kappa 0.47) and 71.8% of the 1,033 constructed stickers that both assessed (kappa 0.58). Outright Good-versus-Bad conflicts were rare: 10 KakaoChatData stickers and 14 constructed ones. Most disagreements involve Neutral. On the KakaoChatData sample, Opus said Bad where Sonnet said Neutral for 162 stickers, so Sonnet’s Bad rates there are lower: 42.5% against 56.7% for Reply, and 55.8% against 73.3% for Random. The judging sessions also differed in how often they used Neutral.

So we lean only on comparisons that hold for both judges:

- Every embedding method is rated Good more often than Random.
- Context is below Reply on the constructed set (Opus 22.2% against 48.6%; Sonnet 25.0% against 47.9%).
- Context, Gen, and Gen+Pick rise in that order on the constructed set (Opus 22.2%, 36.8%, 44.4%; Sonnet 25.0%, 43.1%, 50.7%).
- Gen and Gen+Pick lower the Bad rate on the KakaoChatData sample (Opus from 56.7% and 51.7% for Reply and Context to 29.2% and 24.2%; Sonnet from 42.5% and 46.7% to 13.3% and 13.3%).

They disagree on Gen+Pick against Reply on the constructed set: Sonnet puts it slightly above (50.7% against 47.9%), Opus slightly below (44.4% against 48.6%).

### E. Limitations

**Different communities.** We tested DCCON stickers on conversations from a different setting. KakaoChatData collects replies from women in their twenties in one-to-one chats, while [DCInside’s 2026 audience report](https://nstatic.dcinside.com/ad/2026/pptfile/2026_dcinside_ad.pdf#page=6) gives a site-wide split of 55% men and 45% women that varies by forum. The chats and the sticker catalog may differ in slang, tone, and references, and the site-wide figures don’t describe who made or used these particular stickers ([KakaoChatData documentation](https://github.com/Ludobico/KakaoChatData#kakaodata)).

**Synthetic annotations.** The records contain semantic errors. Repeated messages and duplicate images also mean that record counts overstate the amount of independent content.

**Few human ratings.** One person rated the 20 development chats, which we used to spot common mistakes and pick three models. No person has rated the final comparison.

**Model-built test data.** The KakaoChatData pool was screened by a model, a strong label doesn’t prove that a human reader would agree the reaction changed, and the 40 sampled pairs haven’t been reviewed by a person. Each has only two turns. The constructed conversations were written by a language model and haven’t been reviewed either. They are cleaner and more explicit than real chats, so they show how the methods behave under a controlled contrast, not how often such contrasts occur.

**Model judges.** All final ratings come from two models of one family. They saw three frames of each animation, and they may share blind spots with the annotation model and the SLM, especially for community-specific or ironic uses. Their absolute rates differ, most of all the Bad rates on the KakaoChatData sample, and the sessions varied in their use of Neutral, so conclusions should rest on comparisons both judges support.

**Small samples, one configuration.** With 40 and 48 conversations, intervals are wide and small differences between methods or embedders are noise. We used one SLM, one prompt per step, one run at temperature zero, and one generation length limit, which caused the output failures. Timings are for one user at a time on one GPU shared with the embedder.

**Not comparable with development results.** The final comparison searched full sticker records and returned one sticker per method. The development evaluation searched example messages, rated five stickers per query, and had one human rater.

## V. Related Work

Gao et al. introduced the Sticker Response Selector, which models candidate sticker images together with multi-turn dialogue context, and established conversational sticker selection as a task that needs both visual and dialogue understanding ([Learning to Respond with Stickers](https://arxiv.org/abs/2003.04679)). We take a different route: synthetic text representations searched by pretrained retrieval models.

Wang and Jurgens studied GIF replies using a large collection of text–GIF conversation turns and the PEPE model, connecting visual replies with how they are received ([An Animated Picture Says at Least a Thousand Words](https://aclanthology.org/2021.findings-emnlp.276/)). We share their focus on conversational appropriateness, with Korean community stickers and a smaller catalog.

STICKERCONV uses collaborative agents to construct multimodal empathetic dialogues and generate text-and-sticker responses ([STICKERCONV](https://aclanthology.org/2024.acl-long.417/)). It is a close example of synthetic data for sticker communication; our generated messages instead serve as retrieval documents for an existing catalog.

PerSRV combines offline sticker understanding with online retrieval and personalized ranking, and documents how general-purpose vision-language models struggle with sticker semantics ([PerSRV](https://arxiv.org/abs/2410.21801)). That matches the annotation problems we saw, though we focus on conversational fit and don’t evaluate personalization.

The final comparison borrows three ideas from retrieval and evaluation research. HyDE has a language model write a hypothetical document that is embedded in place of the query ([Precise Zero-Shot Dense Retrieval without Relevance Labels](https://arxiv.org/abs/2212.10496)), and Query2doc expands the query with a generated pseudo-document ([Query2doc](https://arxiv.org/abs/2303.07678)). Our Gen method follows this idea, with the SLM writing a sticker record in the same schema as the catalog. RankGPT has a large language model reorder retrieved candidates ([Is ChatGPT Good at Search?](https://arxiv.org/abs/2304.09542)); our pick step asks a small local model to choose one of ten and explain why. Contrast sets test a model with small, deliberate input changes that flip the correct output ([Evaluating Models’ Local Decision Boundaries via Contrast Sets](https://arxiv.org/abs/2004.02709)). Our contrast pairs hold the final reply fixed and change only the context, so the right reaction flips while the text to match stays the same.

### Project tools

The crawler uses Python and Pillow, and the raw snapshot is hosted on Cloudflare R2. The pilots used sentence embeddings and FAISS; the main dense search scored normalized vectors directly. For the final comparison, the SLM ran on the [llama.cpp](https://github.com/ggml-org/llama.cpp) server in Docker, and the embedders ran with PyTorch on the same GPU server. [chat_server.py](experiments/scripts/chat_server.py) serves the demo page and its API, [run_cases.py](experiments/chat/run_cases.py) sends the conversations and saves every answer, and [evaluate.py](experiments/chat/evaluate.py) draws the rating sheets and scores the ratings. [make_figures.py](docs/blog/make_figures.py) draws the figures as HTML and renders them with headless Chrome and Pillow. Scores are in [final-results.json](experiments/results/chat/final-results.json), and every server answer for the constructed and development conversations is in [experiments/results/chat](experiments/results/chat). The [experiment guide](experiments) links to the configurations and scripts.

## VI. Conclusion: Discussion

We started with a folder of meme images and a question: can you search them by what someone means? Five pilots shaped the annotation format, from how we sample GIF frames to writing examples from the sender’s side, and a local vision language model turned 6,504 stickers into searchable records with 65,040 example messages.

Retrieval over those records clearly beats chance, and a good candidate is usually somewhere in the results, but it often isn’t at the top. Adding the raw conversation to the query made things worse on our constructed set, cutting the Good rate from 48% to 24%. Having an SLM describe the target sticker first and then choose among candidates brought it back to the reply-only level and, on real KakaoChatData chats, cut bad picks from about half to about a fifth. When the context flipped the intended reaction, the methods that read it changed their answer almost every time but rarely got both sides right, and a suitable sticker often sat among the ten candidates without being chosen.

One plausible reason this is hard is community-specific meme knowledge. A sticker’s conventional use can depend on references, irony, and shared habits that aren’t visible in the image and that shift over time. We didn’t measure that, so it remains a hypothesis. The failures we did observe have more immediate causes: OCR mistakes, visual hallucinations, unsupported emotion labels, confusion about the sender’s direction, and repetitive examples. Fixing those records may matter as much as adding a stronger model after retrieval.

### What’s next

- Have people rate the final comparison, using the same sheets and scoring script, and review the KakaoChatData sample.
- Review image observations and usage interpretations separately, and add verified community usage examples.
- Give the models better animation input, and improve how the SLM chooses among retrieved candidates.
- Evaluate with several human reviewers on a reviewed context-sensitive set kept apart from development data, alongside ordinary conversations that show everyday behavior.

Overall, a searchable catalog isn’t yet a reliable recommender. The representation has to preserve the reaction a person means to send, and the evaluation has to check that the recommended sticker actually sends it.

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
