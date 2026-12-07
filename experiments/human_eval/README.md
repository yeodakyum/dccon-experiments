# Human evaluation

A local, blind sticker evaluator for the existing 20 sampled Korean chats. It uses original PNG/JPEG/GIF files and saved search results. No model downloads, GPU, API key, or Python dependencies are needed.

From the repository root:

```powershell
python experiments/human_eval/app.py
```

Open http://127.0.0.1:8766. The server listens only on this computer. Keep it running while evaluating; stop with Ctrl+C and rerun to resume.

## Rate each sticker

Read the other person’s message and your reply, then choose **Good**, **Neutral**, or **Bad** under each of the five stickers.

- **Good (+1):** fits naturally with your reply.
- **Neutral (0):** neither a clear fit nor clearly wrong.
- **Bad (−1):** awkward, conflicting, or inappropriate for this chat. This is explicit negative feedback.
- **Unrated:** unfinished; it never silently becomes Neutral.

Every selection saves immediately. Bad ratings expose an optional reason field, saved when you leave the field. Rate all five to enable Next set. Watch GIFs before deciding; click a sticker to enlarge it. Skip defers unfinished work. Previous set reviews earlier sets in this page session. Clear removes a rating; Undo restores the previous label and reason within the page session.

## Consistent overlapping results

A rating is keyed by **conversation text + original image SHA-256 + evaluator**. Both the other person’s message and your reply are part of the context. Text matching uses NFC Unicode normalization and trims leading/trailing whitespace; it does not infer similarity or merge different contexts.

The same image for the same conversation automatically reuses your saved label and negative reason across models, conditions, query IDs with identical text, and sticker IDs with byte-identical images. Reused selections are visibly marked. Changing one updates every matching occurrence. The same sticker in a different conversation needs its own rating. Similar-looking images with different byte hashes are separate.

Fully rated overlapping result sets complete automatically. Progress shows unique conversation/image decisions as well as completed result sets, so you do not have to make the same decision twice. Change evaluator name and click Switch to keep another person’s ratings separate.

## Model comparison and top three

The default main comparison covers **200 result sets**: nine embedding models × 20 chats using B (context + reply → examples), plus BM25’s 20 reply-only baseline sets. The optional full scope covers 560 result sets across A, B, and C. Each set has five sticker slots; reused labels reduce the number of unique decisions required. BM25 is shown separately and cannot take a shortlist slot.

Model identities, retrieval scores, generated descriptions, and synthetic examples stay hidden while rating. Query blocks and systems are shuffled reproducibly per evaluator. Looking at Results reveals model identities.

The primary model score is **(Good − Bad) ÷ rated sticker slots**, from −1 to +1. Every model has 20 × 5 slots when complete, and each retrieved slot contributes to that model’s score even when its underlying human label was reused. Neutral contributes zero. Results show Good/Neutral/Bad counts and progress. Unrated slots are excluded from provisional means; model selection requires all nine embedding models to be fully rated in the chosen condition.

Choose the top three within one condition. Higher-scoring models must be included; ties at the boundary are resolved manually. Changing any sticker rating clears that evaluator’s saved shortlist for the current results dataset, since labels can affect multiple systems. The JSON export also includes Success@5 (at least one Good among five, over fully rated chats) and Bad rate.

## Saved feedback and exports

Ratings, change history, and shortlists are saved transactionally in `runs/human-eval/queries-20/evaluations.sqlite3`, ignored by Git. Browser storage retains only the evaluator name. Keep the database to resume across browsers. Ratings use the same stable context/image key when compatible result files are loaded later; shortlists are separated by dataset fingerprint.

JSON exports include labels, signed values, optional reasons, `negative_feedback`, exact chat text, image SHA-256, matching sticker IDs, and every contributing model/condition/rank. CSV contains one row per rated conversation/image pair with the same feedback and occurrence mapping. These are direct positive/neutral/negative examples for subsequent analysis; the evaluator does not train any model automatically.

The previous binary evaluation runs were reset for this version. Embedding arrays, source datasets, and saved search results are preserved. The same 20 chats used to choose models are development data, not an independent final benchmark.

## Inputs and checks

Defaults:

- Results: `runs/search/queries-20/results.jsonl`.
- Annotations: `datasets/strata-2026-11-30/annotations.jsonl`.
- Images: `data/week/`, falling back to `runs/search/queries-20/share/images/`.

Override with `--results`, `--snapshot`, `--images`, `--database`, or `--port`. Missing images and incomplete system coverage fail at startup.

```powershell
python -m unittest discover -s experiments/human_eval -v
```

Tests use temporary databases, covering reuse, isolation between contexts, Neutral versus unrated, negative scoring, persistence, exports, and shortlist ties.
