# Read the Room: Building and Evaluating Korean Meme Sticker Retrieval

**English** · [한국어 (earlier project draft)](README.ko.md)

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

<details>
<summary>Build the PDF</summary>

Use a TeX installation with XeLaTeX, IEEEtran, xeCJK, and the TeX Gyre fonts. Install Noto Sans CJK KR for the Korean text. The source also supports Apple SD Gothic Neo on macOS.

```sh
cd docs/final
latexmk -xelatex final-blog-structure.tex
```

</details>

We built a sticker recommender for Korean chats using DCCON, the meme stickers people make for DCInside. We collected 8,218 images from the site’s weekly top 100 packages, then ran five pilots to figure out how to describe each sticker and search for it. A local vision language model annotated 6,504 stickers and wrote ten example replies for each. We tested nine embedding models on 20 Kakao conversations. Some models found a good sticker in 17 of the 20 chats, but even the best scoring model returned more bad suggestions than good ones. That led us to build a set of conversations where context can change the meaning of a reply. On that set, we plan to compare random choice, reply-only search, search with context, and two versions that use a small language model to write a search query or choose a sticker.

## I. Introduction

Consider two conversations. In one, a friend announces that they received a scholarship. In the other, they say their assignment file disappeared shortly before the deadline. A reply such as “미쳤다 ㅋㅋ”—roughly “that’s insane”—could appear in either conversation. A celebratory sticker might fit the first exchange, while a shocked or sympathetic sticker would be more appropriate for the second.

![The same Korean reply conveys celebration in one chat and sympathy or shock in the other](docs/blog/en/same_message.png)

The previous message tells us how to read the reply. In the scholarship chat, “미쳤다 ㅋㅋ” is a way to celebrate with a friend. In the lost-file chat, it can show shock or sympathy.

Text search based on tags works when artists label individual stickers with useful descriptions of their reactions. DCCON’s public listings give us package-level tags and sticker titles, but they do not consistently tell us how each image is meant to be used. A caption or a smile can still leave us guessing whether the sticker is sincere or sarcastic. We therefore needed to describe the stickers ourselves before we could search them by reaction.

Our goal is to recommend a sticker that fits a message within its conversation. The input is the other person’s message together with the reply the user intends to send. The output is a sticker from a fixed catalog. Several stickers may be suitable, and a recommendation can be topically related while still expressing the wrong reaction.

We started by downloading the stickers and running small pilots to see what made them easier to search. We used a local vision language model to write the annotations, compared nine embedding models, and rated the results by hand. The results helped us design a final comparison that tests how much context and a small language model can help.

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

The [published annotation snapshot](datasets/strata-2026-11-30) contains the original prompts, settings, and provenance. The records passed format checks. We discuss examples of incorrect captions, visual descriptions, and suggested uses in Section IV.B.

### F. Conversation Data

Evaluation conversations came from the [KakaoChatData repository](https://github.com/Ludobico/KakaoChatData). The pinned source contains 73,384 message–reply pairs. Our scripts treat req as the other person’s message and res as the user’s reply.

We first used a small random sample for model selection. We later screened the source for cases where the preceding message changes the interpretation of the reply. These two conversation sets serve different purposes: the first supports development, while the second targets the central context question.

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

These labels remain model judgments. Inspection found questionable retained cases, including unsupported interpretations and disconnected message–reply pairs. The pool therefore requires review when fixing the final evaluation subset.

### D. Final Five-Condition Comparison

The final experiment is designed to compare five recommendation strategies on the same context-sensitive conversations.

| Method | Procedure | Final output |
| --- | --- | --- |
| Random | Sample from the fixed catalog using a recorded seed | One sampled sticker |
| Reply-only embedding | Embed the reply and retrieve against sticker example texts | Highest-ranked sticker |
| Context-aware embedding | Embed the preceding message and reply against the same index | Highest-ranked sticker |
| Generated query + embedding | Use an SLM to generate reaction/context text, then retrieve | Highest-ranked sticker |
| Generated query + embedding + SLM selection | Reuse the generated query and retrieved candidates, then ask the SLM to choose | One selected candidate |

Here, sticker example texts are the synthetic usage messages attached to each sticker. The evaluation reply is the message from the Kakao conversation.

The comparisons address successive questions. Random selection establishes a basic reference. Reply-only retrieval tests semantic matching. Adding context tests whether the preceding message helps. Generated queries test explicit interpretation of the intended reaction. The final selection stage tests whether the SLM can improve the choice among retrieved candidates.

For the last two methods, the generated query and top-ten candidate list will be shared. One method returns the retrieval top one; the other lets the SLM choose from those candidates. This keeps query generation fixed when evaluating selection.

The local prototype uses BGE-M3 and Qwen3.5-4B. It currently supports a richer record index as well as generated-record retrieval. The controlled final comparison is specified with a common index across embedding conditions so that query construction and candidate selection can be interpreted separately. A richer record representation, if evaluated, will be identified as an additional condition.

The fifth method extends the prototype by applying selection to candidates retrieved from the generated query.

### E. Model-Based and Human Evaluation

The final comparison will use both an LLM judge and human ratings.

The model-based judge will receive the original conversation and recommended sticker, using image input or a documented GIF frame policy. It will use the same Good/Neutral/Bad rubric. Method identity, retrieval scores, screening labels, and screening rationales will be hidden.

Judging the original image is important because the generated annotation may itself be wrong. Evaluating only that annotation could reward a recommendation for reproducing an earlier error.

Human evaluation will cover all five methods on the same preselected subset of strong and weak examples. Results will be shuffled and system identities hidden. Human and model-based judgments will be reported separately, together with their agreement.

The primary comparison uses one final recommendation per method. Measures will include Good rate, Bad rate, mean signed rating, output failures, and end-to-end latency. Strong and weak cases will be reported separately.

For the selection method, we will also inspect whether a suitable sticker existed in the retrieved top ten. This separates retrieval failures from failures to choose a suitable available candidate.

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

### D. Final Experiment

The five-condition study is planned, and its results are pending.

| Method | Good rate | Bad rate | Mean rating | End-to-end latency |
| --- | ---: | ---: | ---: | ---: |
| Random | — | — | — | — |
| Reply-only embedding | — | — | — | — |
| Context-aware embedding | — | — | — | — |
| Generated query + embedding | — | — | — | — |
| Generated query + embedding + SLM selection | — | — | — | — |

The dashes indicate unmeasured results. The completed comparison will determine whether contextual input, generated queries, or selection improves final recommendations on the context-sensitive sample once it has been reviewed and fixed.

### E. Limitations

We tested DCCON stickers in conversations drawn from a different setting. KakaoChatData selected replies by women in their twenties from one-to-one chats. DCInside’s 2026 audience report gives a site-wide split of 55% men and 45% women, with the balance varying by forum. The chats and sticker catalog may differ in slang, tone, and references. The site-wide figures do not identify the people who made or used the specific stickers we collected. [KakaoChatData documentation](https://github.com/Ludobico/KakaoChatData#kakaodata) and [DCInside’s 2026 audience report](https://nstatic.dcinside.com/ad/2026/pptfile/2026_dcinside_ad.pdf#page=6).

The annotations are synthetic and contain semantic errors. Repeated messages and duplicate image records also mean that record counts overstate the amount of independent semantic content.

One person rated the results for 20 chats. We used those ratings to spot common mistakes and pick three models for the next round.

The context-sensitive pool is also model-screened. A strong label does not prove that a human reader would agree that the intended reaction changed.

Finally, generated queries and model-based judges may share difficulties with the original annotation model. Human review remains necessary when evaluating community-specific or nonliteral meanings.

## V. Related Work

Gao et al. introduced the Sticker Response Selector, which models candidate sticker images together with multi-turn dialogue context. Their work establishes conversational sticker selection as a task requiring both visual and dialogue understanding. Our project explores a different development route using synthetic textual representations and pretrained retrieval models. [Learning to Respond with Stickers](https://arxiv.org/abs/2003.04679).

Wang and Jurgens studied GIF replies using a large collection of text–GIF conversation turns and the PEPE model. Their work connects visual replies with conversational use and evaluates how those replies are received. Our project similarly treats conversational appropriateness as an evaluation target, using Korean community stickers and a smaller experimental catalog. [An Animated Picture Says at Least a Thousand Words](https://aclanthology.org/2021.findings-emnlp.276/).

STICKERCONV uses collaborative agents to construct multimodal empathetic dialogues and introduces a framework for generating text-and-sticker responses. It provides a relevant example of synthetic data construction for sticker communication. Our generated messages serve as retrieval documents associated with an existing sticker catalog. [STICKERCONV](https://aclanthology.org/2024.acl-long.417/).

PerSRV combines offline sticker semantic understanding with online retrieval and personalized ranking. It also identifies difficulties general-purpose vision-language models face when interpreting sticker semantics. This is closely related to the annotation problems observed in our project, although our current study focuses on conversational suitability and does not evaluate personalization. [PerSRV](https://arxiv.org/abs/2410.21801).

### Project tools

The crawler uses Python and Pillow, and the raw snapshot is hosted on Cloudflare R2. The pilots used sentence embeddings and FAISS. The main dense search scored normalized vectors directly, and the local recommendation prototype serves its SLM through llama.cpp. The [experiment guide](experiments) links to the configurations and scripts.

## VI. Conclusion: Discussion

We started with a raw sticker collection and ran five pilots to figure out how to make it searchable. Those pilots shaped the annotation format, from how we sampled GIF frames to how we wrote examples from the sender’s point of view. A local vision language model annotated 6,504 stickers and generated 65,040 example messages for the catalog.

The completed embedding comparison showed that suitable candidates could be retrieved, but many recommendations remained inappropriate. These results motivated a context-sensitive conversation pool and a five-condition experiment that separates direct retrieval, contextual input, generated queries, and SLM selection. Its results will determine whether those additional stages improve the final recommendation.

Community-specific meme knowledge is one possible explanation for the difficulty. A sticker’s conventional use may depend on references, irony, or shared practices that are not visible in the image. Changing conventions may also make general model knowledge insufficient. However, this project does not measure training-data coverage, knowledge recency, or differences between Korean and Western meme understanding. Those remain hypotheses.

The observed failures also have more immediate explanations: incorrect OCR, visual hallucination, unsupported emotion labels, sender-direction errors, and repetitive examples. Improving these representations may be as important as adding a more capable model after retrieval.

Future work should review image observations and usage interpretations separately, incorporate verified community usage examples, improve animation inputs, and evaluate with multiple human reviewers. A reviewed context-sensitive set should be kept separate from development examples, while ordinary conversations should remain available to show how the system behaves outside deliberately ambiguous cases.

The central lesson is that building a searchable catalog does not by itself establish a reliable recommender. The representation must preserve the reaction a person intends to convey, and the evaluation must check whether the recommended sticker expresses that reaction in context.

## References

1. S. Gao et al., “Learning to Respond with Stickers: A Framework of Unifying Multi-Modality in Multi-Turn Dialog,” The Web Conference, 2020. [Paper](https://arxiv.org/abs/2003.04679).

2. X. Wang and D. Jurgens, “An Animated Picture Says at Least a Thousand Words: Selecting Gif-based Replies in Multimodal Dialog,” Findings of EMNLP, 2021. [Paper](https://aclanthology.org/2021.findings-emnlp.276/).

3. Y. Zhang et al., “STICKERCONV: Generating Multimodal Empathetic Responses from Scratch,” ACL, 2024. [Paper](https://aclanthology.org/2024.acl-long.417/).

4. H. E. M. Chee et al., “PerSRV: Personalized Sticker Retrieval with Vision-Language Model,” The Web Conference, 2025. [Paper](https://arxiv.org/abs/2410.21801).

5. Ludobico, “KakaoChatData.” [Source repository](https://github.com/Ludobico/KakaoChatData).

6. DCInside, “2026 Advertising Product Guide,” p. 6. [Audience report](https://nstatic.dcinside.com/ad/2026/pptfile/2026_dcinside_ad.pdf#page=6).

7. “Read the Room: DCCON dataset and experiments.” [Project repository](https://github.com/yeodakyum/dccon-experiments).
