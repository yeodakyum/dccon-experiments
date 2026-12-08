"""Chat page and API for trying the ways a small language model (SLM) can help pick a sticker.

    bash experiments/chat/serve.sh up                     # GPU server: the SLM and this server in Docker
    python experiments/scripts/chat_server.py --check    # run both modes on one conversation and exit
    OPENROUTER_API_KEY=... python experiments/scripts/chat_server.py --hosted https://openrouter.ai/api \
        --slm-model qwen/qwen3.5-9b --provider PrimeIntellect --embedder bge-m3 --embed-model baai/bge-m3 --embed-provider DeepInfra
                                                          # no local model: the SLM and the embedder are hosted

Every sticker's annotation record (datasets/<snapshot>/annotations.jsonl) is embedded as one
text (record_text). Both modes search that one index:

    features  the SLM writes the record of the sticker that would fit the conversation, with the
              same fields as the annotations; that record is embedded the same way as the
              stickers and the nearest sticker is returned
    pick      the conversation itself is embedded, and the SLM picks one of the 10 nearest stickers

The page shows those two. The comparison in experiments/chat/run_cases.py also uses:

    text      the conversation itself is embedded and the nearest sticker is returned (no SLM)
    generate  features, then the SLM picks one of the 10 stickers nearest to the record it wrote;
              candidates[0] is what features alone would return

The first start embeds all records and saves the vectors under
runs/embeddings/<snapshot>/<embedder>/. Needs numpy, torch, sentence-transformers, and pyyaml,
and an OpenAI-compatible SLM server that takes a JSON schema and has thinking turned off
(--slm-url; serve.sh starts llama.cpp). With --hosted, both the SLM and the embedder are called
through that OpenAI-compatible API (key in OPENROUTER_API_KEY) and only numpy and pyyaml are
needed; hosted embedders take the whole text up to their own limit, not the first 512 tokens. The page is experiments/chat/index.html; it loads the
sticker images from the snapshot's public URLs.

POST /api/recommend {"mode": "features" | "pick" | "text" | "generate", "turns": [{"who": "상대" | "나", "text": ...}]}
"""
import argparse
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import yaml

import embed  # same directory: the model loader the other embedding scripts use (imports torch only when called)

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "experiments" / "configs"
PAGE = ROOT / "experiments" / "chat" / "index.html"
TOP = {"features": 5, "pick": 10, "text": 10, "generate": 10}  # stickers returned; the SLM picks among 10
SPEAKERS = ("상대", "나")

RECORD_PROMPT = """카카오톡 1:1 대화를 받습니다. 마지막 메시지를 보낸 '나'가 그 메시지에 붙일 이모티콘을 찾고 있습니다.
그 자리에 가장 알맞은 이모티콘이 있다고 상상하고, 그 이모티콘의 주석 레코드를 JSON으로 씁니다. 이 레코드로 실제 이모티콘들의 주석을 검색하므로 실제 주석처럼 씁니다.
마지막 메시지의 글자만 보지 말고, 앞 대화를 봤을 때 '나'가 실제로 전하려는 뜻과 감정을 씁니다. 대화에 나온 고유한 낱말(사람 이름, 물건, 장소)은 넣지 않습니다.

- usage.sender_intent: 이 이모티콘을 보내는 사람이 전하려는 뜻. 한 문장.
- usage.suitable_contexts: 이 이모티콘이 어울리는 대화 상황 2~3개.
- usage.avoid_contexts: 이 이모티콘을 쓰면 오해를 사거나 어울리지 않는 상황 1~2개.
- usage.tone: 말투를 나타내는 짧은 낱말 2~3개. 예: 장난스러움, 다정함, 자조적, 비꼼, 단호함, 당황.
- visual: 그 이모티콘 그림의 모습. 표정, 눈, 입, 자세, 소품을 한두 문장으로 씁니다.
- image_text: 그림 안에 적혀 있을 법한 짧은 문구. 없으면 [].
- reactions: 보내는 사람이 전하는 반응 1~2개. intent는 반응, evidence는 그림에서 그 반응이 드러나는 부분.
- emotions: 보내는 사람의 감정 1~3개. label은 정해진 감정 목록에서 고르고, evidence는 그림에서 그 감정이 드러나는 부분.
- examples: 이 이모티콘과 함께 보낼 만한 한 줄 메시지 3~5개. 친구끼리 쓰는 반말로, 계기는 서로 다르게 하고 반응은 같게 씁니다.

예시
대화:
상대: 나 드디어 합격했어
나: 미쳤다
답: {"usage": {"sender_intent": "믿기지 않을 만큼 좋은 소식에 크게 놀라며 함께 기뻐한다.", "suitable_contexts": ["친구가 합격이나 당첨 소식을 전할 때", "기다리던 일이 잘 풀렸다는 말을 들었을 때"], "avoid_contexts": ["상대가 안 좋은 일을 겪었을 때"], "tone": ["흥분", "유쾌함", "과장됨"]}, "visual": "캐릭터가 눈을 크게 뜨고 입을 벌린 채 두 팔을 번쩍 들고 있다. 주변에 반짝이는 효과가 그려져 있다.", "image_text": ["대박"], "reactions": [{"intent": "놀라며 축하함", "evidence": "크게 뜬 눈과 벌린 입, 번쩍 든 두 팔"}], "emotions": [{"label": "놀람", "evidence": "크게 뜬 눈과 벌린 입"}, {"label": "기쁨", "evidence": "번쩍 든 두 팔과 반짝이는 효과"}], "examples": ["헐 대박 진짜?", "와 미쳤다 축하해", "이게 되네 ㅋㅋㅋ", "방금 소리 질렀어"]}"""

PICK_PROMPT = """카카오톡 1:1 대화와 이모티콘 후보 목록을 받습니다. 마지막 메시지를 보낸 '나'가 그 메시지에 붙일 이모티콘을 하나 고르세요.
후보마다 번호와 함께 그 이모티콘으로 전하는 뜻, 어울리는 상황, 톤, 감정이 있고, 그림에 글자가 있으면 글자도 있습니다.
마지막 메시지의 글자만 보지 말고, 앞 대화를 봤을 때 '나'의 실제 뜻과 감정에 가장 잘 맞는 후보를 고릅니다. 뜻이 맞아도 톤이 어긋나는 후보(진지한 말에 장난스러운 그림 등)는 피합니다.
JSON으로 답합니다. reason에 고른 이유를 한 문장으로 쓰고, choice에 후보 번호를 씁니다."""

STRING = {"type": "string"}


def array(items, low, high):
    return {"type": "array", "items": items, "minItems": low, "maxItems": high}


def fields(**properties):
    """A JSON object with exactly these keys; the SLM writes them in this order."""
    return {"type": "object", "additionalProperties": False, "required": list(properties), "properties": properties}


def record_text(record):
    """The text embedded for a record: a sticker's annotation, or the record the SLM writes.

    How the sticker is used comes first, so the encoder's token limit cuts the end of the
    picture description, if anything (about 4% of the annotations are longer than 512 tokens).
    """
    usage = record["usage"]
    lines = [
        ("의도", usage["sender_intent"]),
        ("상황", "; ".join(usage["suitable_contexts"])),
        ("피할 상황", "; ".join(usage["avoid_contexts"])),
        ("톤", ", ".join(usage["tone"])),
        ("반응", "; ".join(f"{r['intent']} ({r['evidence']})" for r in record["reactions"])),
        ("감정", "; ".join(f"{e['label']} ({e['evidence']})" for e in record["emotions"])),
        ("예시", " / ".join(record["examples"])),
        ("그림 글자", " ".join(record["image_text"])),
        ("그림", record["visual"]),
    ]
    return "\n".join(f"{name}: {value}" for name, value in lines if value)


def post_json(url, body, key=None):
    """POST `body` as JSON and return the parsed answer; an HTTP error carries the server's message."""
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=180) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise OSError(f"HTTP {error.code}: {error.read().decode(errors='replace')[:300]}") from None


def hosted_encoder(config, url, model, key, routing):
    """embed.load_single_vector's encode(), through an OpenAI-compatible embeddings API."""
    def embed_batch(batch, tries=3):
        try:
            data = post_json(url + "/v1/embeddings", {"model": model, "input": batch, **routing}, key)["data"]
            return [row["embedding"] for row in sorted(data, key=lambda row: row["index"])]
        except (OSError, KeyError, ValueError):
            # ponytail: one request may not hold more tokens than the model's context (OpenRouter answers 404),
            # so a failed batch is sent again as two halves; a single text is tried again a few times.
            if len(batch) > 1:
                return embed_batch(batch[:len(batch) // 2]) + embed_batch(batch[len(batch) // 2:])
            if not tries:
                raise
            time.sleep(3)
            return embed_batch(batch, tries - 1)

    def encode(texts, query_task=None):
        prefix = config["doc_prefix"] if query_task is None else config["query_prefix"].replace("{task}", query_task)
        rows = []
        for start in range(0, len(texts), 16):
            rows += embed_batch([prefix + text for text in texts[start:start + 16]])
        vectors = np.asarray(rows, dtype=np.float32)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True), None
    return encode


class Recommender:
    def __init__(self, args):
        self.common = yaml.safe_load((CONFIGS / "common.yaml").read_text(encoding="utf-8"))
        config = yaml.safe_load((CONFIGS / "embedders.yaml").read_text(encoding="utf-8"))["models"][args.embedder]
        if args.device != "cuda":  # a laptop: small batches, and full precision without a GPU (half suits a Mac's GPU too)
            config = {**config, "dtype": "float32"} if args.device == "cpu" else config
            self.common["encoding"]["batch_size"] = 16
        self.embedder, self.slm_url, self.slm_model = args.embedder, args.slm_url.rstrip("/"), args.slm_model
        with (args.snapshot / "annotations.jsonl").open(encoding="utf-8") as stream:
            self.rows = [json.loads(line) for line in stream]
        self.key, self.hosted = None, {}
        if args.hosted:
            # Only providers that keep no prompts; naming one pins it, so every request meets the same weights.
            def routing(name, **more):
                return {"provider": {"data_collection": "deny", **({"only": [name]} if name else {}), **more}}
            self.key, self.slm_url = os.environ["OPENROUTER_API_KEY"], args.hosted.rstrip("/")
            self.hosted = {"reasoning": {"enabled": False}, **routing(args.provider, require_parameters=True)}
        local = not args.hosted or args.local_embedder
        if local:
            if args.hosted:  # like the hosted embedders, read the whole record rather than the first 512 tokens
                config = {**config, "max_tokens": 8192}
            self.encode, _ = embed.load_single_vector(config, self.common, args.device)
        else:
            self.encode = hosted_encoder(config, self.slm_url, args.embed_model, self.key, routing(args.embed_provider))
        # One local encode at a time (requests arrive on several threads); hosted calls can overlap.
        self.lock = threading.Semaphore(1 if local else 64)

        texts = [record_text(row) for row in self.rows]
        # ponytail: the name carries a hash of the texts, so a changed layout or snapshot is
        # embedded again; files from earlier layouts stay on disk until someone deletes them.
        digest = hashlib.sha1("\0".join(texts).encode()).hexdigest()[:8]
        path = (ROOT / "runs" / "embeddings" / args.snapshot.name / args.embedder
                / f"record-{digest}{'' if local else '-hosted'}.npy")  # hosted vectors are kept apart from local ones
        if not path.exists():
            print(f"embedding {len(texts)} sticker records (first start only) ...")
            started, chunks = time.perf_counter(), []
            for start in range(0, len(texts), 400):
                chunks.append(self.encode(texts[start:start + 400])[0])
                print(f"  {min(start + 400, len(texts))}/{len(texts)}  {time.perf_counter() - started:.0f}s", flush=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, np.concatenate(chunks).astype(np.float16))
        self.vectors = np.load(path).astype(np.float32)
        assert len(self.vectors) == len(self.rows), f"{path} does not match the annotations"

        emotions = sorted({label for row in self.rows for label in row["kote_emotions"]})
        self.record_schema = fields(
            usage=fields(sender_intent=STRING, suitable_contexts=array(STRING, 2, 3),
                         avoid_contexts=array(STRING, 1, 2), tone=array(STRING, 2, 3)),
            visual=STRING, image_text=array(STRING, 0, 2),
            reactions=array(fields(intent=STRING, evidence=STRING), 1, 2),
            # only the labels the stickers are annotated with, so every label can match
            emotions=array(fields(label={"enum": emotions}, evidence=STRING), 1, 3),
            examples=array(STRING, 3, 5))

    def ask(self, system, user, schema, max_tokens):
        """The SLM's JSON answer, constrained to `schema`, and the milliseconds it took."""
        body = {
            "model": self.slm_model, "temperature": self.common["slm"]["temperature"], "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
            **self.hosted,
        }
        started = time.perf_counter()
        for attempt in range(5 if self.hosted else 1):  # a hosted API is tried again; the time includes the retries
            try:
                content = post_json(self.slm_url + "/v1/chat/completions", body, self.key)["choices"][0]["message"]["content"]
                return json.loads(content), round((time.perf_counter() - started) * 1000)
            except (OSError, KeyError, ValueError, TypeError) as error:
                failure = error
                time.sleep(2 * attempt)
        raise RuntimeError(f"SLM 서버({self.slm_url}) 호출에 실패했습니다: {failure}") from failure

    def sticker(self, index, score):
        row = self.rows[index]
        return {"id": row["id"], "image": row["image_url"], "package_title": row["package_title"],
                "intent": row["usage"]["sender_intent"], "tone": row["usage"]["tone"],
                "emotions": row["kote_emotions"], "image_text": row["image_text"], "score": round(float(score), 4)}

    def search(self, text, task, count):
        """Row numbers of the `count` nearest stickers, all scores, and the milliseconds it took.

        `task` is None when `text` is a record (encoded like the sticker records), or the
        instruction for models that take one when `text` is a conversation.
        """
        started = time.perf_counter()
        with self.lock:
            vector = self.encode([text], query_task=task)[0][0]
        scores = self.vectors @ vector
        found, seen = [], set()
        for index in np.argsort(-scores):
            if self.rows[index]["image_sha256"] not in seen:  # the same image appears in several packages
                seen.add(self.rows[index]["image_sha256"])
                found.append(int(index))
                if len(found) == count:
                    break
        return found, scores, round((time.perf_counter() - started) * 1000)

    def write_record(self, dialogue):
        """The SLM's record of a sticker that would fit the conversation, and the milliseconds it took."""
        answer, ms = self.ask(RECORD_PROMPT, f"대화:\n{dialogue}", self.record_schema, 1024)
        # The annotation's key order; kote_emotions repeats the emotion labels, as it does in every annotation.
        return {"image_text": answer["image_text"], "visual": answer["visual"], "reactions": answer["reactions"],
                "emotions": answer["emotions"], "kote_emotions": [e["label"] for e in answer["emotions"]],
                "usage": answer["usage"], "examples": answer["examples"]}, ms

    def choose(self, dialogue, found):
        """The SLM's {reason, choice} among the found stickers, and the milliseconds it took."""
        listing = "\n".join(
            f"{number}. 뜻: {row['usage']['sender_intent']} / 상황: {'; '.join(row['usage']['suitable_contexts'])}"
            f" / 톤: {', '.join(row['usage']['tone'])} / 감정: {', '.join(row['kote_emotions'])}"
            + (f" / 글자: {' '.join(row['image_text'])}" if row["image_text"] else "")
            for number, row in enumerate((self.rows[index] for index in found), 1))
        schema = fields(reason=STRING, choice={"enum": list(range(1, len(found) + 1))})
        return self.ask(PICK_PROMPT, f"대화:\n{dialogue}\n\n후보:\n{listing}", schema, 256)

    def recommend(self, mode, turns):
        started = time.perf_counter()
        turns = [(turn["who"], " ".join(turn["text"].split())) for turn in turns if turn["text"].strip()]
        if mode not in TOP or not turns or any(who not in SPEAKERS for who, _ in turns):
            raise ValueError(f"mode는 {', '.join(TOP)} 중 하나, turns는 who가 '상대' 또는 '나'인 메시지 목록이어야 합니다.")
        dialogue = "\n".join(f"{who}: {text}" for who, text in turns[-self.common["slm"]["context_turns"]:])
        slm, ms = None, {}
        if mode in ("features", "generate"):
            slm, ms["slm"] = self.write_record(dialogue)
            query, task = record_text(slm), None
        else:
            query, task = dialogue, self.common["retrieval_tasks"]["dialogue"]
        found, scores, ms["search"] = self.search(query, task, TOP[mode])
        chosen = found[0]
        if mode in ("pick", "generate"):
            choice, pick_ms = self.choose(dialogue, found)
            chosen = found[choice["choice"] - 1]
            if mode == "pick":
                slm, ms["slm"] = choice, pick_ms
            else:
                slm, ms["pick"] = {"record": slm, **choice}, pick_ms
        return {"mode": mode, "sticker": self.sticker(chosen, scores[chosen]),
                "candidates": [self.sticker(index, scores[index]) for index in found], "query": query, "slm": slm,
                "ms": {**ms, "total": round((time.perf_counter() - started) * 1000)}}


class Handler(BaseHTTPRequestHandler):
    recommender = None

    def reply(self, status, body, kind="application/json; charset=utf-8"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.unquote(self.path.split("?")[0])
        if path == "/":
            return self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if path == "/api/info":
            r = self.recommender
            return self.reply(200, {"slm": r.slm_model, "embedder": r.embedder, "stickers": len(r.rows)})
        self.reply(404, {"error": "없는 주소입니다."})

    def do_POST(self):
        if self.path != "/api/recommend":
            return self.reply(404, {"error": "없는 주소입니다."})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            self.reply(200, self.recommender.recommend(body["mode"], body["turns"]))
        except (ValueError, KeyError, TypeError, AttributeError) as error:  # a malformed request
            self.reply(400, {"error": str(error) or type(error).__name__})
        except RuntimeError as error:  # the SLM server is down or answered badly
            self.reply(502, {"error": str(error)})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--embedder", default="bge-m3", help="single-vector model in embedders.yaml")
    parser.add_argument("--snapshot", type=Path, default=ROOT / "datasets" / "strata-2026-11-30")
    parser.add_argument("--device", default="cuda", help="cuda, mps (Mac), or cpu")
    parser.add_argument("--slm-url", default="http://127.0.0.1:8081", help="OpenAI-compatible server running the SLM")
    parser.add_argument("--slm-model", default="qwen3.5-4b", help="model name sent to the SLM server")
    parser.add_argument("--hosted", default="", help="OpenAI-compatible API for both the SLM and the embedder, "
                        "for example https://openrouter.ai/api (key in OPENROUTER_API_KEY); nothing is loaded here")
    parser.add_argument("--embed-model", default="", help="with --hosted: the embedder's name at that API")
    parser.add_argument("--provider", default="", help="with --hosted: the one OpenRouter provider to use for the SLM")
    parser.add_argument("--embed-provider", default="", help="with --hosted: the one OpenRouter provider to use for the embedder")
    parser.add_argument("--local-embedder", action="store_true", help="with --hosted: run the embedder here "
                        "(--device) and call only the SLM, for an embedder OpenRouter does not serve")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 inside a container")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--check", action="store_true", help="run both modes on one conversation and exit")
    args = parser.parse_args()

    recommender = Recommender(args)
    print(f"{len(recommender.rows)} stickers, embedder {args.embedder} on {args.hosted or args.device}, "
          f"SLM {args.slm_model} at {recommender.slm_url}")
    if args.check:
        turns = [{"who": "상대", "text": "나 어제 헤어졌어"}, {"who": "나", "text": "잘됐네"}]
        for mode in ("features", "pick"):
            result = recommender.recommend(mode, turns)
            print(f"\n[{mode}] {result['ms']}\n  SLM: {json.dumps(result['slm'], ensure_ascii=False)}\n"
                  f"  추천: {result['sticker']['id']} ({result['sticker']['score']}) {result['sticker']['intent']}")
            for rank, candidate in enumerate(result["candidates"], 1):
                print(f"   {rank}. {candidate['id']} {candidate['score']} {candidate['intent'][:60]}")
        return
    Handler.recommender = recommender
    print(f"serving on {args.host}:{args.port}", flush=True)
    ThreadingHTTPServer.request_queue_size = 64  # the default backlog of 5 resets connections when run_cases sends many at once
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
