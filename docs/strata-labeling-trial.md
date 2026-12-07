# Strata local API labeling trial

On 2026-11-27, three available DCCON images from distinct packages were labeled using the local Strata v0.2.22 API at `http://127.0.0.1:47831/v1/chat/completions`. `/v1/models` reported the loaded `iq3_s` model (Qwen3.8-Flash-Next IQ3_S) with text and image input support. No API key was required by this local instance.

The trial reused `experiments/tagging/tagging_gui.py`'s Korean annotation prompts. Inputs were two static PNGs and one GIF converted to the existing five-frame, duration-based strip. Package names and previous annotations were not supplied. Temperature was zero, the output budget was 1,800 tokens, and thinking was disabled. This is a convenience sample, not a quality benchmark.

| Sticker | Input | Wall time | Visual review |
| --- | --- | --- | --- |
| 175404-7626564 | Static, text and cats | 8.08 s | Recognized the broad scene and arrow, but transcribed `슴가?` as `숨가?`. The OCR error affected reaction interpretation. |
| 175997-7692675 | Blurred static character | 4.30 s | Correctly returned no text and noted blur. Embarrassment and a red face are weakly supported; blue eyes and image blur dominate the visible evidence. |
| 173617-7744628 | Animated cat, five frames | 4.66 s | Cat description and small lateral movement broadly fit the strip. Satisfaction and head shaking remain interpretations; closed eyes are not clearly supported by the small dot eyes in the sampled frames. |

All three returned fenced JSON that parsed successfully and contained the expected annotation fields. UTF-8 result files preserve Korean correctly; the Windows console initially displayed mojibake. The mean request time was 5.68 seconds. This small warm-model sample does not establish full-dataset throughput or labeling accuracy.

Local artifacts are in `data/strata_sample/`: original API responses and prompts, `sample.json` source records, PNG inputs, and parsed `annotations.jsonl`. Run `.\.venv\Scripts\python.exe experiments/tagging/strata_sample.py` from the repository root to resume this trial; existing response files are skipped. The script currently targets this machine's API address and model ID. Review OCR and inferred reactions before using these draft annotations as evaluation truth.
