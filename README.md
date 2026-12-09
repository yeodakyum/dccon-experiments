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

[IEEE-format PDF](docs/submission/read-the-room.pdf) · [LaTeX source](docs/final/final-blog-structure.tex) · [Dataset access](docs/PUBLIC_DATASET_ACCESS.md) · [Video](https://pub-f4a951017f0947809066cb604e7fdb81.r2.dev/dccon/dccon.mp4)

<video src="https://pub-f4a951017f0947809066cb604e7fdb81.r2.dev/dccon/dccon.mp4" controls width="100%"></video>

In online chats, a sticker often carries more of the reaction than the message next to it, and choosing one depends on what the sender means. We build a recommender for DCCON, the community-made meme stickers of DCInside, and test it on conversations where the earlier message changes what a reply means.

The catalog holds 8,218 stickers from the top 100 weekly DCCON packages, 6,504 of which a vision language model annotated with searchable text records. We benchmark nine embedding models on human ratings of 20 conversations and compare six recommendation methods on 256 context-dependent KakaoChatData conversations, judged by two GPT models. Searching the annotation records beat random choice, and adding the earlier message to the query didn’t help. Having a small language model (SLM) first describe a fitting sticker and searching with that description raised the Good rate from 34% to 52% and cut the Bad rate from 39% to 14%. Letting it then choose among the ten nearest stickers added nothing measurable, even though a sticker both judges rated Good was among BGE-M3’s ten candidates in 242 of 256 conversations.

## I. Introduction

The reply “미쳤다 ㅋㅋ” (roughly, “that’s insane”) calls for a celebratory sticker when a friend’s previous message says they won a scholarship, and for shock or sympathy when it says they lost their assignment file an hour before the deadline.

![The same Korean reply conveys celebration in one chat and sympathy or shock in the other](docs/blog/en/same_message.png)

A good sticker recommender has to work out what the user means, and that depends on what came before. Tag search can’t do this. DCCON’s package-level tags and sticker titles rarely say how an individual sticker is meant to be used, and a caption or a grin doesn’t show whether it’s sincere or sarcastic. Searching by reaction needs a description of each sticker’s intended use, which the catalog lacks.

Given the other person’s message and the reply the user is about to send, the system returns a sticker from a fixed catalog. Often more than one sticker fits, and a sticker can be on topic and still send the wrong reaction.

![Five project stages, from collecting the catalog to the final comparison; each lists what it produced and what it taught us](docs/blog/en/fig2-progression.png)

We address four questions:

1. How should we describe meme stickers so we can find one that fits a conversation?
2. What useful information, and what errors, come out of synthetic annotation?
3. How well do different embedding models retrieve suitable stickers?
4. Can an SLM improve recommendations by turning the conversation into a better query for vector search, or by choosing among the retrieved candidates?

## II. Datasets

### A. Collecting the sticker catalog

A [Python crawler](crawler/crawl_dccon.py) takes the top 100 packages of DCInside’s weekly DCCON ranking of November 12, 2026, and downloads every sticker in each. It stores each package’s title, description, creator, and tags, and each sticker’s title, source URL, and image properties, with a hash that identifies byte-identical files.

| Property                                       | Count |
| ---------------------------------------------- | ----: |
| Packages                                       |   100 |
| Sticker records                                | 8,245 |
| Successful image downloads                     | 8,218 |
| Failed image downloads                         |    27 |
| Unique image hashes among successful downloads | 8,052 |

### B. Turning images into searchable text

Chat text can’t be matched against a picture directly, so a vision language model (Section II.E) writes a record for every sticker: the text in the image, what it shows, the reaction it conveys, when you’d use it, and ten messages someone might send with it. At search time the records are embedded, and each match returns the image its record belongs to.

Each record describes how a sticker is used as well as how it looks. For a character holding out its arms, the visual field records the open arms, the usage field records comforting a friend, and an example message might be “I’ll be here for you.”

There is no dataset that shows what DCCON people send after which messages, so the example messages are synthetic and show how the model expects each sticker to be used.

### C. Pilot tests

Five small pilots informed the record format. Each used its own subset and procedure, so the findings (Section IV.A) are exploratory, rather than end results.

| Pilot | Data                                                 | Main investigation                                                                                 |
| ----- | ---------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| 1     | 378 annotated stickers                               | Descriptions, examples, situations, conversational context, image retrieval, and generated queries |
| 2     | 32-image trial, expanded to 320 stickers             | Image-grounded annotations, direct retrieval, query generation, and candidate selection            |
| 3     | 320 stickers with 9,600 example messages             | Example-based retrieval, encoder comparison, and emotion signals                                   |
| 4     | 32 individually inspected stickers with 960 examples | Example diversity, aggregation, and similarity cutoffs                                             |
| 5     | 320 stickers with several annotation fields          | Weighted signals, rank fusion, and example clustering                                              |

The pilots set three requirements for the final record: separate fields for different kinds of information, an explicit sender intent, and recorded uncertainty and provenance.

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

The schema keeps observation apart from interpretation: a caption or an object is evidence, and sarcasm or affection is an interpretation that should point to that evidence. Examples are written from the sender’s side, so a comforting sticker gets comforting messages, not descriptions of the other person’s distress.

A record carries zero to three emotion labels, which the vision language model picks from the 43 labels of KOTE, a Korean dataset of online comments.

### E. Generating annotations

The annotation model is an abliterated build of [Qwen3.8-Flash-Next](https://huggingface.co/SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF), chosen because many DCCONs lean on rough slang, teasing, and strong reactions.

Animations become five-frame strips sampled at 0, 25, 50, 75, and 100% of playback. Thinking is off and the temperature is zero. A validator requires valid JSON, only allowed emotion labels, and ten examples that are all different once spacing and punctuation are ignored, with the image’s caption copied into no more than two of them.

Annotation covers 6,504 of the 8,218 downloaded images, because generation stopped early with an equipment failure.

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

The [annotation snapshot](datasets/strata-2026-11-30) includes the prompts, settings, and provenance.

### F. Conversation data

Conversations come from [KakaoChatData](https://github.com/Ludobico/KakaoChatData), 73,384 message–reply pairs built from AI Hub’s Korean everyday-conversation data. Its author kept only one-to-one chats whose replies come from women in their twenties and removed personal information. We treat each message as the other person’s and each reply as the user’s.

## III. Methodology

### A. Embedding models

We compare nine embedding models with Korean capabilities, all used off the shelf: KURE-v1, Korean Snowflake Arctic Embed, Kanana-2-1.3B, BGE-M3, multilingual E5-large, Harrier-0.6B, Qwen3-Embedding-0.6B, Qwen3-Embedding-4B, and KURE-v2. Eight produce a single vector per text; KURE-v2 uses token-level late interaction.

In this development comparison, the query is the other person’s message plus the user’s reply, and a sticker ranks high if the query is close to any one of its ten example messages. As a lexical baseline, BM25 keyword search matches the reply alone against each sticker’s grouped examples.

### B. Picking embedding models with human ratings

We compared the embedding models on 20 KakaoChatData conversations drawn at random, excluding replies shorter than 2 or longer than 40 characters and rows that pack several messages into one. For each conversation, every model searched the whole catalog and returned its top five stickers.

One author rated every sticker from the conversation and the sticker images alone, without seeing which model returned it, its score, or its generated description. Each sticker got one of three labels:

- Good (+1): fits the reply naturally in context.
- Neutral (0): neither clearly fitting nor clearly wrong.
- Bad (−1): awkward, conflicting, or inappropriate.

The mean rating is the number of Good stickers minus the number of Bad ones, divided by the total, and runs from −1 (all Bad) to +1 (all Good). The Bad rate is the share of stickers rated Bad. Success@5 is the share of conversations where at least one of the five stickers was Good.

This gives 1,000 human-evaluated ratings to rank and select models for the next step.

### C. Finding conversations where context matters

In a random sample, most replies mean the same thing with or without the previous message, so we screen the KakaoChatData pairs in two steps. A judge first interprets the reply alone, then interprets it with the previous message and decides whether the right reaction changes:

- Strong: the reply alone would lead to an unsuitable reaction.
- Weak: context resolves an ambiguity or changes the tone or intensity.
- Same: context doesn’t materially change the reaction.
- None: no sticker would suit the exchange.

The judge is Claude Haiku 5.5. Candidates for the retained pool were judged repeatedly and given the majority label.

| Label                   |  Pairs |
| ----------------------- | -----: |
| Strong                  |    753 |
| Weak                    |  6,885 |
| Same                    | 38,840 |
| None                    | 14,266 |
| Total screened          | 60,744 |
| Retained: Strong + Weak |  7,638 |

The retained pool is 12.57% of the screened pairs. The labels are model judgments, and spot checks of the pool found unsupported readings and message–reply pairs that don’t connect.

### D. The final comparison

The final comparison runs six methods on the same conversations, and each returns one sticker per conversation. Context+Pick, the second workflow of the demo below, is reported as an extra condition.

The test set is 256 two-turn pairs—128 strong and 128 weak—selected from the Claude Haiku 5.5 pool of Section III.C. Because many pooled pairs don’t connect, we narrowed the pool and had Claude Fable 5.2 select the final 256 in four steps:

1. Keep replies of 2 to 40 characters with no slash delimiter in either message: 753 strong and 6,883 weak pairs.
2. Have Claude Fable 5.2 score all 753 strong pairs and 1,000 random weak pairs on whether the reply clearly answers the previous message (connected, 0–2), carries a reaction a sticker could express (reaction, 0–2), changes meaning with context (context, 0–2), and is free of personal details and broken text (clean, 0–1).
3. Keep pairs with connected 2, reaction 2, clean 1, and context at least 1: 336 of the 1,753 pairs (162 strong, 174 weak).
4. Have Claude Fable 5.2 review the 336 passing pairs and select the final 128 strong and 128 weak pairs, leaving out pairs about death, crime, disaster, or suicide, links that were still ambiguous, and near-duplicates from the same conversation.

All embedding methods search one index per embedder, with one document per sticker built from its whole record. The embedders are the three picked in Section IV.C: [BGE-M3](https://arxiv.org/abs/2402.03216), [multilingual E5-large](https://arxiv.org/abs/2402.05672), and [Qwen3-Embedding-0.6B](https://arxiv.org/abs/2506.05176). The SLM is Qwen3.5-9B, with reasoning off and temperature zero, and it sees the whole conversation.

| Method                 | What it does                                                                                                                                |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Random                 | Draws uniformly from the 6,504 stickers, three draws per conversation                                                                       |
| Reply                  | Embeds only the user’s last message and returns the nearest sticker                                                                         |
| Context                | Embeds the whole conversation, with speaker labels, and returns the nearest sticker                                                         |
| Gen                    | The SLM describes a sticker that would fit, in the same fields as a catalog record; we embed the description and return the nearest sticker |
| Gen+Pick               | Uses the same description, then the SLM picks one of the ten nearest stickers                                                               |
| Context+Pick _(extra)_ | The SLM picks one of the ten stickers nearest to the conversation                                                                           |

When the SLM picks, it sees the conversation plus a short profile of each candidate: what the sender means, where it fits, its tone, its emotions, and any text in the image.

Gen and Gen+Pick start from the same ten candidates, as do Context and Context+Pick, so any difference within each pair comes from the picking step alone. Every method except Random ran once per embedder, giving 768 answers each (256 conversations × 3 embedders).

![How each compared method builds its query and picks its final answer](docs/blog/en/fig5-workflows.png)

_Blue steps embed text with one of the three embedders, orange steps call the SLM, and every method searches the same 6,504 sticker records._

The demo page runs Gen and Context+Pick side by side on any conversation. Given “나 또 1등함” / “이번에도 공부 하나도 안 했는데” / “와 대단하다” (“I came first again” / “And I didn’t study at all this time either” / “Wow, impressive”), Gen returned a sincere praise sticker, while Context+Pick read the reply as sarcastic and chose its eighth candidate.

![The demo page showing both workflows for one conversation](docs/blog/demo.png)

_The demo on one of the prompt-development conversations._

### E. Evaluation with model judges

Two GPT models judged the final comparison: `gpt-6.2-sol` (Sol) and `gpt-6.1-terra` (Terra).

A sheet shows the conversation with the reply marked, followed by up to eight shuffled, numbered stickers, with animations shown as their first, middle, and last frames. Method names, similarity scores, annotations, screening labels, and the SLM’s reasons are hidden. Judges use the Good/Neutral/Bad rubric of Section III.B, give a reason and the visual evidence behind each label, and may answer “can’t judge.” Because judges rate the images themselves, a method can’t score by repeating an annotation error.

For BGE-M3 the judges also rated all ten Gen candidates, which separates “nothing suitable was retrieved” from “something suitable was retrieved but not chosen.”

**Metrics.** The mean rating is defined as in Section III.B. A sticker marked “can’t judge” is dropped from that judge’s rates. Intervals are 95% bootstrap intervals over conversations, with 2,000 resamples. A pooled rate is the average of the two judges’ rates; where a measure needs one verdict per sticker, pooled Good means both judges said Good. Time covers the whole recommendation, including SLM calls.

## IV. Evaluation & Analysis

### A. Pilot findings

In the pilots, stickers with textually similar records often didn’t fit the conversation. A message of surprised admiration retrieved an apology sticker first, and rewriting the query by hand as admiration and congratulations put a praising sticker on top, which suggested searching with a description of the intended reaction. Example search matched similar phrases from different situations. Emotion overlap promoted stickers whose situation was wrong: being sad yourself and comforting someone who is sad share vocabulary but call for different stickers.

Generated queries sometimes helped by spelling out the needed reaction, as when one found a hugging sticker for a comfort message that direct retrieval had missed. They also dropped intent, confused who was speaking, invented visual details, and copied the examples in the prompt. Candidate selection sometimes chose something inappropriate even though it was allowed to pick nothing.

This suggested careful design of image annotation, and highlighted the potential usefulness of an SLM.

### B. Annotation quality

The records show several kinds of error:

- Stylized or cropped text was transcribed incorrectly.
- Objects and actions were misidentified.
- Animation changes were invented from sparse frames.
- Emotion labels went beyond the visible evidence.
- Synthetic examples repeated one meaning or inherited an incorrect interpretation.

The worst errors spread through the whole record. If the model reads an object as money, the reactions, contexts, and all ten examples become about money. A record can be valid JSON and internally consistent while describing the wrong sticker.

![Two annotation records from the audit, one judged usable and one with a visual error](docs/blog/en/fig4-record.png)

_Record (a) was judged usable. In record (b) the hand holds the character’s body, but the model says it squashes the cheeks; that error carries into the reaction, an emotion label, and the examples. Field values are translated._

### C. Development results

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

The top three by mean rating, Qwen3-Embedding-0.6B, multilingual E5-large, and BGE-M3, go on to the final comparison.

Retrieval often found a good candidate but returned a poor list. E5-large and BGE-M3 each found at least one Good sticker for 17 of 20 conversations, yet 54% and 57% of their recommendations were Bad. This gap motivates the query generation and candidate selection of the final comparison. Model size wasn’t decisive: Qwen3-Embedding-0.6B beat its 4B sibling, though with 20 conversations and one rater the top scores are close.

The embedders also return largely different stickers. Over the 20 development chats, the pairwise overlap of their top five ranged from 4.0% to 20.0%. In the two demo workflows, on nine conversations, overlap was 15.6% to 26.7% for the SLM’s descriptions (top five) and 13.3% to 20.0% for raw conversations (top ten).

![Share of retrieved stickers that two embedders have in common](docs/blog/en/fig6-embedding-agreement.png)

_Mean overlap for each pair of embedders, for the development queries (20 chats, top five) and for the two demo workflows (nine conversations)._

### D. Final comparison results

Numbers are pooled over the two judges unless noted, so each row rests on 1,536 ratings (768 outputs × 2 judges).

| Method                | Good rate [95% interval] | Bad rate | Mean rating | Output failures | Median time |
| --------------------- | -----------------------: | -------: | ----------: | --------------: | ----------: |
| Random                |       14.5% [12.2, 16.7] |    40.4% |       −0.26 |               0 |           — |
| Reply                 |       34.4% [30.8, 38.0] |    39.1% |       −0.05 |               0 |      0.86 s |
| Context               |       25.7% [22.7, 28.9] |    45.2% |       −0.20 |               0 |      0.85 s |
| Gen                   |       52.3% [48.7, 56.1] |    13.7% |       +0.39 |               0 |      6.10 s |
| Gen+Pick              |       55.9% [52.3, 59.6] |    12.5% |       +0.43 |               0 |      8.99 s |
| _Extra:_ Context+Pick |       38.0% [34.6, 41.4] |    34.1% |       +0.04 |               0 |      2.76 s |

Median time is over BGE-M3 and multilingual E5-large. Two Gen+Pick ratings were marked “can’t judge” and are excluded.

![Good, Neutral, and Bad shares for each method on the 256 KakaoChatData conversations](docs/blog/en/fig9-final-ratings.png)

_Pooled label shares for each method over the 256 conversations, with its Good rate, 95% interval, and mean rating on the right._

#### Retrieval against Random

Every embedding method beats Random on Good rate with no interval overlap. On Bad rate, Reply and Context are no better than Random.

#### Adding conversation context

Adding the previous message hurt. Context’s Good rate is below Reply’s, the narrowest of the pooled gaps we report: the two intervals separate by under two points. The drop appears with every embedder: BGE-M3 went from 38.1% to 29.7% and multilingual E5-large from 23.0% to 17.8%, both with overlapping intervals, and Qwen3-Embedding-0.6B from 42.0% to 29.7%, without overlap. The top sticker stayed the same in 53, 56, and 40 of the 256 conversations.

#### SLM generation and selection

Gen made the largest difference. Gen and Gen+Pick are both above Reply and Context on Good rate and below them on Bad rate with no overlap. Per embedder the Good-rate gap holds everywhere except Gen against Reply with Qwen3-Embedding-0.6B, whose intervals overlap ([45.5, 57.0] and [36.5, 47.7]). Gen’s top sticker matched Context’s in only 10, 2, and 3 conversations. The design doesn’t show whether the gain comes from the SLM’s reading of the conversation or from the form of its description.

Gen and Gen+Pick are indistinguishable: their Good-rate intervals overlap, and so do their Bad-rate intervals ([11.3, 16.1] and [10.5, 14.7]).

Context+Pick beats Context, which returns the nearest of the same ten candidates. It is indistinguishable from Reply and below both Gen methods.

#### Differences between embedders

The embedders differ only on Reply and Context, where multilingual E5-large trails the other two. BGE-M3 and Qwen3-Embedding-0.6B are indistinguishable throughout. With the SLM involved, all three are indistinguishable: 51.2% to 54.5% Good for Gen, 54.1% to 57.8% for Gen+Pick, and 33.2% to 40.4% for Context+Pick.

![Good rate per method and embedder against the random reference](docs/blog/en/fig10-by-embedder.png)

_Pooled Good rate for each method and embedder. The dashed line marks Random._

#### Screening labels

Strong and weak cases overlap for every method on both Good and Bad rate; the largest gap is Gen’s 50.0% against 54.7%. Within each subset, Context and Reply also overlap: 25.9% against 35.2% Good on strong cases and 25.5% against 33.6% on weak ones.

![Good rate by screening label for each method](docs/blog/en/fig11-context.png)

_Pooled Good rate for each method on the 128 strong and the 128 weak conversations._

#### Candidate selection

The SLM usually replaced the nearest candidate, keeping it in only 38, 42, and 42 of the 256 conversations with BGE-M3, multilingual E5-large, and Qwen3-Embedding-0.6B. With each sticker scored by the mean of the two judges’ labels (Good +1, Neutral 0, Bad −1), the pick beat the nearest candidate in 73, 77, and 82 conversations, tied in 83, 74, and 68, and lost in 62, 63, and 64, a small net gain.

In the full BGE-M3 candidate lists, a suitable sticker was usually retrieved but often not chosen. Both judges rated at least one of the ten Good in 242 of the 256 conversations, about four of ten on average. The nearest candidate was Good for both judges in 111 conversations and the SLM’s pick in 125, so in 117 conversations a Good sticker was available and the pick wasn’t one. Each judge alone shows the same pattern: a Good sticker among the ten in 244 conversations for Terra and 255 for Sol, the nearest candidate Good in 123 and 156, and the pick in 133 and 163.

![What SLM selection changed, and whether a Good sticker was among the ten candidates](docs/blog/en/fig12-selection.png)

_Left: the SLM’s pick against Gen’s nearest candidate, per embedder. Right: for BGE-M3, conversations in which both judges rated a Good sticker among the ten, as the nearest candidate, or as the pick._

#### Failures and latency

Every method returned a sticker for every conversation. Over BGE-M3 and multilingual E5-large, the 95th-percentile time per recommendation was 2.56 s for Reply, 2.78 s for Context, 11.93 s for Context+Pick, 22.06 s for Gen, and 26.78 s for Gen+Pick.

![Median and 95th-percentile time per method](docs/blog/en/fig13-method-latency.png)

_Median (bars) and 95th percentile (ticks) of server-side time per recommendation, over 512 requests per method (BGE-M3 and multilingual E5-large)._

#### Judge agreement

The judges gave the same label to 75.2% of the 5,930 ratings both made (Cohen’s kappa 0.62). Good-versus-Bad conflicts were rare, at 103. Most disagreements were Sol saying Good where Terra said Neutral (640, against 193 the other way), so Sol’s Good rates are higher for every method.

The main comparisons hold for each judge:

- Every embedding method beats Random on Good rate.
- Context is below Reply on Good rate (Terra 23.7% [20.4, 27.1] against 32.7% [28.9, 36.5]; Sol 27.7% [24.2, 31.3] against 36.1% [32.2, 40.0]).
- Gen and Gen+Pick beat Reply and Context on both Good and Bad rate (Terra 48.8% and 51.5% Good against 32.7% and 23.7%; Sol 55.9% and 60.4% against 36.1% and 27.7%).
- Gen and Gen+Pick are indistinguishable.

### E. Limitations

**Model judges.** Due to various limitations, human ratings for the final experiment were not possible. Its ratings come from two GPT-family models from the same developer, which saw three frames per animation and may share blind spots with the annotation model and the SLM, especially for community-specific or ironic uses. Human ratings exist only for the 20 development chats.

**Different communities.** KakaoChatData replies come from women in their twenties ([KakaoChatData documentation](https://github.com/Ludobico/KakaoChatData#kakaodata)), while [DCInside’s 2026 audience report](https://nstatic.dcinside.com/ad/2026/pptfile/2026_dcinside_ad.pdf#page=6) gives a site-wide split of 55% men and 45% women that varies by forum. The chats and the sticker catalog may differ in slang, tone, and references.

**Synthetic annotations.** The records contain semantic errors. Repeated messages and duplicate images also mean that record counts overstate the amount of independent content.

**Meme knowledge.** The annotation model, the SLM, and the judges may lack community-specific meme knowledge. A sticker’s conventional use can depend on references, irony, and shared habits that aren’t visible in the image and that shift over time, and we didn’t test how much of this the models know (Section VI).

**Curated two-turn data.** Language models screened and chose the 256 pairs, and concrete human evaluations were not performed. They are clear, context-dependent exchanges rather than a sample of Kakao chat in general, and each gives only one message of context.

**One configuration.** Each step uses one prompt and one run at temperature zero; run-to-run variation is not measured.

**Not comparable with development results.** The final comparison searched full sticker records and returned one sticker per method. The development evaluation searched example messages, rated five stickers per query, and had one human rater.

## V. Related Work

Gao et al. introduced the Sticker Response Selector, which models candidate sticker images together with multi-turn dialogue context ([Learning to Respond with Stickers](https://arxiv.org/abs/2003.04679)). We instead search synthetic text representations with pretrained retrieval models.

Wang and Jurgens studied GIF replies using a large collection of text–GIF conversation turns and the PEPE model, connecting visual replies with how they are received ([An Animated Picture Says at Least a Thousand Words](https://aclanthology.org/2021.findings-emnlp.276/)). We share their focus on conversational appropriateness, with Korean community stickers and a smaller catalog.

STICKERCONV uses collaborative agents to construct multimodal empathetic dialogues and generate text-and-sticker responses ([STICKERCONV](https://aclanthology.org/2024.acl-long.417/)). It is a close example of synthetic data for sticker communication; our generated messages instead serve as retrieval documents for an existing catalog.

PerSRV combines offline sticker understanding with online retrieval and personalized ranking, and documents how general-purpose vision-language models struggle with sticker semantics ([PerSRV](https://arxiv.org/abs/2410.21801)). That matches the annotation errors of Section IV.B, though we focus on conversational fit and don’t evaluate personalization.

HyDE has a language model write a hypothetical document that is embedded in place of the query ([Precise Zero-Shot Dense Retrieval without Relevance Labels](https://arxiv.org/abs/2212.10496)), and Query2doc expands the query with a generated pseudo-document ([Query2doc](https://arxiv.org/abs/2303.07678)). Our Gen method follows this idea, with the SLM describing the sticker it wants in the same fields as the catalog records. RankGPT has a large language model reorder retrieved candidates ([Is ChatGPT Good at Search?](https://arxiv.org/abs/2304.09542)); our pick step asks a small language model to choose one of ten and explain why.

## VI. Conclusion: Discussion

Having the SLM describe the needed sticker before searching raised the Good rate from 34% to 52%. Letting it then pick among the ten nearest stickers added no measurable gain: a sticker both judges rated Good was among BGE-M3’s ten candidates in 242 of 256 conversations, but the SLM picked one in only 125.

Community-specific meme knowledge may be one cause, as LLMs might not have enough knowledge to understand images, though we didn’t test this. A sticker’s conventional use can depend on references, irony, and shared habits that aren’t visible in the image and that shift over time. The observed failures have more immediate causes: OCR mistakes, visual hallucinations, unsupported emotion labels, confusion about the sender’s direction, and repetitive examples. Fixing those records may matter as much as adding a stronger model after retrieval.

### References

1. S. Gao et al., “Learning to Respond with Stickers: A Framework of Unifying Multi-Modality in Multi-Turn Dialog,” The Web Conference, 2020. [Paper](https://arxiv.org/abs/2003.04679).
2. X. Wang and D. Jurgens, “An Animated Picture Says at Least a Thousand Words: Selecting Gif-based Replies in Multimodal Dialog,” Findings of EMNLP, 2021. [Paper](https://aclanthology.org/2021.findings-emnlp.276/).
3. Y. Zhang et al., “STICKERCONV: Generating Multimodal Empathetic Responses from Scratch,” ACL, 2024. [Paper](https://aclanthology.org/2024.acl-long.417/).
4. H. E. M. Chee et al., “PerSRV: Personalized Sticker Retrieval with Vision-Language Model,” The Web Conference, 2025. [Paper](https://arxiv.org/abs/2410.21801).
5. Ludobico, “KakaoChatData.” [Source repository](https://github.com/Ludobico/KakaoChatData).
6. DCInside, “2026 Advertising Product Guide,” p. 6. [Audience report](https://nstatic.dcinside.com/ad/2026/pptfile/2026_dcinside_ad.pdf#page=6).
7. L. Gao et al., “Precise Zero-Shot Dense Retrieval without Relevance Labels,” ACL, 2023. [Paper](https://arxiv.org/abs/2212.10496).
8. L. Wang et al., “Query2doc: Query Expansion with Large Language Models,” EMNLP, 2023. [Paper](https://arxiv.org/abs/2303.07678).
9. W. Sun et al., “Is ChatGPT Good at Search? Investigating Large Language Models as Re-Ranking Agents,” EMNLP, 2023. [Paper](https://arxiv.org/abs/2304.09542).
10. J. Chen et al., “M3-Embedding: Multi-Linguality, Multi-Functionality, Multi-Granularity Text Embeddings Through Self-Knowledge Distillation,” Findings of ACL, 2024. [Paper](https://arxiv.org/abs/2402.03216).
11. L. Wang et al., “Multilingual E5 Text Embeddings: A Technical Report,” arXiv:2402.05672, 2024. [Paper](https://arxiv.org/abs/2402.05672).
12. Y. Zhang et al., “Qwen3 Embedding: Advancing Text Embedding and Reranking Through Foundation Models,” arXiv:2506.05176, 2025. [Paper](https://arxiv.org/abs/2506.05176).

## About the PDF

The [IEEE-format PDF](docs/submission/read-the-room.pdf) is this README typeset with [its LaTeX source](docs/final/final-blog-structure.tex), with the [technical appendices](docs/final/appendices.tex) at the end.

<details>
<summary>Build the PDF</summary>

Use a TeX installation with XeLaTeX, IEEEtran, xeCJK, and the TeX Gyre fonts. Install Noto Sans CJK KR for the Korean text. The source also supports Apple SD Gothic Neo on macOS.

```sh
cd docs/final
latexmk -xelatex final-blog-structure.tex
```

Without a TeX installation, [Tectonic](https://tectonic-typesetting.github.io) builds it in one step and downloads the packages it needs:

```sh
cd docs/final
tectonic final-blog-structure.tex
cp final-blog-structure.pdf ../submission/read-the-room.pdf
```

</details>
