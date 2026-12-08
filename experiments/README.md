# Experiments (plan.md)

Code is written on the Mac and run on the GPU server (`snu-gpu`) in Docker. Images, gated models, and OpenRouter calls stay on the Mac.

| Where | What | Environment |
|---|---|---|
| Mac | Snapshot images, gated models, test-set generation (OpenRouter, Claude Haiku) | `~/.local/share/venvs/dccon` (`requirements.txt` + `experiments/env/requirements-local.txt`), `.env` |
| Server | Embedders, BM25, FAISS, rerankers | image `dccon-main` |
| Server | SLM (Qwen3.5-4B) for the chat demo | image `ghcr.io/ggml-org/llama.cpp:server-cuda`, started by `chat/serve.sh` |
| Server | KURE-v2 late interaction | image `dccon-pylate` |

Model-specific prefixes, pooling, and thinking-mode switches are in `configs/`. Shared rules (512 tokens, fp16, IndexFlatIP, temperature 0, ...) are in `configs/common.yaml`.

## Setup

```bash
# Mac
cp .env.example .env                                     # fill OPENROUTER_API_KEY
python experiments/scripts/download_snapshot.py          # data/week (~2.7 GB)
python experiments/scripts/download_models.py --gated-only
bash experiments/scripts/push_hf_cache.sh                # gated models -> server NFS cache
bash experiments/scripts/sync.sh push                    # code -> ~/project/dccon-dataset

# Server (ssh snu-gpu; cd ~/project/dccon-dataset)
bash experiments/env/make_cdi_spec.sh                    # once (and after driver updates)
bash experiments/env/docker.sh build
bash experiments/env/docker.sh run main python3 experiments/scripts/download_snapshot.py --manifests-only
bash experiments/env/docker.sh run main python3 experiments/scripts/download_models.py --skip-gated
bash experiments/env/docker.sh run main   python3 experiments/scripts/smoke_test.py main
bash experiments/env/docker.sh run pylate python3 experiments/scripts/smoke_test.py pylate
```

Server notes:

- Docker uses the existing rootless daemon (`/run/user/1101/study-signal-docker.sock`). Override with `DOCKER_HOST`.
- GPU 0 shows `ERR!` in `nvidia-smi` and breaks `docker run --gpus` (NVML error). `bash experiments/env/make_cdi_spec.sh` writes a CDI spec for GPUs 1–3 (`~/.config/cdi/nvidia-gpu123.yaml`), and `docker.sh` attaches one of them. The default is GPU 1; pick another with `GPU=2` or `GPU=3`.
- The HF cache is on NFS at `/mnt/main/nsu102/hf`, mounted at `/hf`, because `/` is shared and 92% full. `OFFLINE=1` blocks Hub access during runs.
- Results go to `runs/`. Copy them to the Mac with `bash experiments/scripts/sync.sh pull`.

## Stage 1 embeddings

`scripts/embed.py` embeds an annotation snapshot (`datasets/strata-2026-11-30` by default) with every embedder in `configs/embedders.yaml`. Each model gets two document sets: `examples` (one vector per distinct example message; a sticker's score is the max over its examples) and `reaction` (one vector per sticker, built from sender intent, suitable contexts, tone, and emotion labels).

```bash
# Server
OFFLINE=1 bash experiments/env/docker.sh run main   python3 experiments/scripts/embed.py --model all
OFFLINE=1 bash experiments/env/docker.sh run pylate python3 experiments/scripts/embed.py --model all --env pylate
# Mac
bash experiments/scripts/sync.sh pull                    # runs/embeddings/<snapshot>/
```

Vectors are float16 and L2-normalized; the file layout is in the script's docstring. They are not in Git (`runs/` is ignored, about 1.3 GB). Per-model settings, timings, and sizes are in `results/embeddings/<snapshot>/`. The 2026-11-30 run has nine models; `embeddinggemma-300m` is missing because the gated weights were not downloaded. Encoding times were measured on a GPU shared with other jobs.

### Inspect and match downloaded embeddings

For blind human scoring of the existing 20 search queries, run `python experiments/human_eval/app.py` and open `http://127.0.0.1:8766`. The [human evaluator](human_eval/README.md) saves Good/Neutral/Bad ratings per sticker, reuses feedback for overlapping chat/image pairs, compares all nine embedders, and exports a top-three shortlist with negative feedback.

After placing downloaded results under `runs/`, run:

```bash
python experiments/scripts/inspect_embeddings.py
```

This needs NumPy and no model weights or GPU. It checks every vector for finite values and normalization, validates dense row counts and KURE-v2 token offsets, and joins corpus IDs to annotations and package metadata. If `data/week/stickers.jsonl` is present, it also checks the crawler manifest. Available images in `data/week/` and the search report's `share/images/` are verified against the original SHA-256.

Outputs under `runs/inspection/strata-2026-11-30/` include `audit.json`, `matched-stickers.jsonl` (reaction row, example indices/texts, metadata and image paths), `matched-search.jsonl` (the existing rankings enriched with matched stickers), and `queries.jsonl`. The loader's `EmbeddingDataset.sticker_vectors(model, id, set_name)` returns read-only document arrays for either dense or token-vector models. It preserves corpus vector order and joins annotations by ID.

Package and image-hash split checks do not make the generated examples independent: identical example text can occur across splits. Existing query results have no relevance labels, so context-dependent ranking changes are descriptive checks, not Recall/MRR or evidence that one model is better. Avoid rerunning `embed.py` with a different limit or snapshot in an existing output directory: it currently rewrites the corpus before skipping cached model arrays.

## Full Kakao query embeddings

The human evaluator's completed main comparison selected `qwen3-emb-0.6b`, `me5-large`, and `bge-m3` using mean sticker rating (Good +1, Neutral 0, Bad −1). The selection, full leaderboard, and exported feedback are saved under `runs/human-eval/queries-20/`; these 20 chats are development data for model selection.

`scripts/embed_kakao.py` encodes every row of `data/kakao/KakaoData.csv` as both a reply-only query and a context-plus-reply query, using the same query prefixes as `search.py`. The pinned public source has 73,384 pairs, including four empty replies and 10,234 rows with slash-delimited turns; none are dropped. `data/kakao/source.json` records the source revision and SHA-256. Identical query texts share one vector, giving 146,280 distinct texts across both forms.

On this Windows machine, use the repository environment with CUDA PyTorch:

```powershell
.venv/Scripts/python.exe experiments/scripts/embed_kakao.py
```

If the Hub's large-file downloader stalls, `python experiments/scripts/cache_selected_weights.py` preloads the selected public weights over regular HTTP, checks their published SHA-256 hashes, and resumes partial transfers. Model caches stay in ignored `runs/model-cache/`. Small model/tokenizer files still use the Hub client.

Results go to `runs/kakao-embeddings/full/`. `corpus/queries.jsonl` preserves source order and `kakao-<row>` IDs. Each model's `vectors.npy` is a read-only-loadable, float16, L2-normalized array. `corpus/reply.rows.npy` and `corpus/dialogue.rows.npy` map all 73,384 source rows to their vectors. For example:

```python
from pathlib import Path
import numpy as np

base = Path("runs/kakao-embeddings/full")
vectors = np.load(base / "qwen3-emb-0.6b/vectors.npy", mmap_mode="r")
dialogue_rows = np.load(base / "corpus/dialogue.rows.npy")
first_chat_vector = vectors[dialogue_rows[0]]
```

Per-model metadata records immutable model revisions, query prefixes, pooling, token limits/truncation counts, checksums, timings, and package versions. Chunk checkpoints permit resuming with the same command; input or configuration changes require a fresh `--out` directory. `--limit` is for smoke tests in a separate output directory. Existing sticker-document embeddings under `runs/embeddings/strata-2026-11-30/` are retained and can be searched with these query vectors. Human feedback is preserved separately; this script does not fine-tune models or generate relevance labels for ungraded chats.

## SLM chat demo and the final comparison

`scripts/chat_server.py` serves a chat page and an API that recommend one sticker for a conversation. It keeps one vector per sticker (the whole annotation record as text) for the chosen embedder and calls Qwen3.5-4B through llama.cpp. `chat/serve.sh` starts both on the GPU server:

```bash
# Server: SLM (llama.cpp, Qwen3.5-4B Q8_0) + chat server; EMBEDDER is bge-m3, me5-large or qwen3-emb-0.6b
EMBEDDER=bge-m3 bash experiments/chat/serve.sh up
# Mac: open the page through a tunnel, then http://127.0.0.1:8000
ssh -N -L 8000:127.0.0.1:18000 snu-gpu
```

The page shows two workflows: `features` (the SLM writes a sticker record, the record is embedded, the nearest sticker is returned) and `pick` (the conversation is embedded, the SLM selects one of the ten nearest). The API has two more modes for the comparison: `text` (embed the conversation, no SLM) and `generate` (`features`, then the SLM selects among the ten stickers nearest to its record).

The final comparison sends two sets of conversations through those modes for each of the three embedders, has blind judges rate every returned sticker from its image, and scores the ratings:

```bash
# Server, inside the chat container (repeat per embedder after `serve.sh up`)
python3 experiments/chat/run_cases.py experiments/chat/test-cases.jsonl --modes reply,context,pick,generate
python3 experiments/chat/run_cases.py data/kakao/final-cases.jsonl --modes reply,context,pick,generate --out data/kakao/runs
python3 experiments/chat/run_cases.py experiments/chat/dev-cases.jsonl --rounds 3
# Mac, after copying the result files back
python experiments/chat/evaluate.py sheets test     # numbered rating sheets, runs/chat/sheets/
python experiments/chat/evaluate.py sheets kakao    # data/kakao/rating/sheets/
python experiments/chat/evaluate.py prompt          # the judge's instructions
python experiments/chat/evaluate.py score           # results/chat/final-results.json
python docs/blog/make_figures.py                    # docs/blog/{en,ko}/fig*.png
```

`chat/test-cases.jsonl` holds 48 constructed conversations (16 contrast pairs that put one reply after two opposite contexts, and 16 singles), written by a model that saw neither the prompts nor any output. `chat/dev-cases.jsonl` holds the nine conversations used while the prompts were written. `data/kakao/final-cases.jsonl` (not committed) is a seeded sample of 20 strong and 20 weak pairs from the context-sensitive Kakao pool; its text, sheets and ratings stay under `data/kakao/`. Methods, the rating protocol and the output format are in the docstring of `chat/evaluate.py`.

## Saved experiment records

Compact records from the completed local runs are committed under `results/`:

- [Human evaluation](results/human-eval/queries-20/top3-selection.json): the nine-model leaderboard and selected top three; `human-feedback.json` contains the exported ratings and negative feedback.
- [Embedding inspection](results/inspection/strata-2026-11-30/audit.json): corpus, split, image, and vector checks, with the 20 queries saved alongside it.
- [Full Kakao embeddings](results/kakao-embeddings/full/summary.json): source provenance, configuration, pinned model metadata, validation, and numerical retrieval regression for all 73,384 rows.

- [Final comparison](results/chat/final-results.json): counts, rates, bootstrap intervals, judge agreement and timings for the five planned methods and one additional method on both conversation sets, with per-conversation labels and no conversation text. The same folder has every server answer for the constructed and development conversations (`test-cases-*.jsonl`, `dev-cases-*.jsonl`) and the judges' ratings of the constructed set (`rating/`).

These are copies of run records, not regenerated measurements. Large vector arrays, model caches, and SQLite databases remain local under ignored `runs/`. To reuse the saved shortlist on a fresh checkout, copy `results/human-eval/queries-20/top3-selection.json` to `runs/human-eval/queries-20/top3-selection.json` before running `scripts/embed_kakao.py`. The source CSV must also be available at the documented input path. The saved search results are tracked at `runs/search/queries-20/results.jsonl`.

## Windows pilot setup

Windows PowerShell에서 프로젝트 가상환경을 사용할 때는 저장소 루트에서 다음과 같이 실행합니다. CUDA 지원 PyTorch가 설치된 NVIDIA GPU를 자동으로 사용하며, 사용할 수 없으면 CPU로 실행합니다. 최초 검색 시 모델 가중치를 다운로드합니다.

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe experiments/pilot5/app.py
```

Pilot 1~3의 로컬 SLM 방식은 Ollama와 `ollama pull qwen3.5:2b`가 필요합니다. Groq 방식에는 별도의 API 키가 필요합니다.
