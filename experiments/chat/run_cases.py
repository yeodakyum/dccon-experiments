"""Send a file of conversations to the chat server and save every answer.

    python3 experiments/chat/run_cases.py experiments/chat/dev-cases.jsonl --rounds 3
    python3 experiments/chat/run_cases.py experiments/chat/test-cases.jsonl --modes reply,context,generate

Each line of the file is {"id", "turns": [{"who": "상대" or "나", "text"}], ...}. Writes
<out>/<file stem>-<embedder>.jsonl (the embedder the server was started with; <out> is
experiments/results/chat unless --out is given): one row per
(round, case, mode) holding the server's full answer (SLM output, candidates, timings) or its error.
Requests are sent one at a time unless --threads is given, so the timings are for a single user;
with --threads N (a hosted SLM and embedder) N requests are in flight and the timings include that load.
A request that failed is sent once more at the end and its row marked "resent". Modes:

    features, pick   the demo's two workflows (chat_server.py)
    reply            embed only my last message, take the nearest sticker (no SLM)
    context          embed the whole conversation, take the nearest sticker (no SLM)
    generate         the SLM writes a record, the nearest sticker is candidates[0], and the SLM then
                     selects one of the ten nearest ("sticker")

dev-cases.jsonl was written while the prompts were being written; test-cases.jsonl was written
afterwards by a separate model that saw neither the prompts nor any output. Answers repeat the
conversation text, so a file of Kakao pairs needs --out under data/ (not committed).
"""
import argparse
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODES = {"features": "features", "pick": "pick", "reply": "text", "context": "text", "generate": "generate"}
parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("cases", type=Path)
parser.add_argument("--base", default="http://127.0.0.1:8000")
parser.add_argument("--rounds", type=int, default=1)
parser.add_argument("--modes", default="features,pick")
parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "results" / "chat")
parser.add_argument("--threads", type=int, default=1, help="requests in flight at once")
args = parser.parse_args()


def post(mode, turns):
    body = {"mode": MODES[mode], "turns": turns[-1:] if mode == "reply" else turns}
    request = urllib.request.Request(args.base + "/api/recommend", json.dumps(body).encode(), {"Content-Type": "application/json"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        answer = {"error": f"HTTP {error.code}: {error.read().decode()[:300]}"}
    except OSError as error:                # no answer at all: the network or the server went away
        answer = {"error": f"{type(error).__name__}: {error}"}
    return {**answer, "wall_ms": round((time.perf_counter() - start) * 1000), "mode": mode}


cases = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines() if line.strip()]
modes = args.modes.split(",")
for mode in modes:                          # warm-up: load the model and the prompt cache, not recorded
    post(mode, [{"who": "상대", "text": "안녕"}, {"who": "나", "text": "안녕"}])
info = json.load(urllib.request.urlopen(args.base + "/api/info", timeout=30))
args.out.mkdir(parents=True, exist_ok=True)
jobs = [(round_number, case, mode) for round_number in range(1, args.rounds + 1) for case in cases for mode in modes]


def run(job):
    round_number, case, mode = job
    row = {"round": round_number, "case": case["id"], "server": info, **post(mode, case["turns"])}
    if "error" in row:
        again = {"round": round_number, "case": case["id"], "server": info, **post(mode, case["turns"]), "resent": 1}
        row = row if "error" in again else again
    print(round_number, case["id"], mode, row.get("error") or row["ms"], flush=True)
    return row


with ThreadPoolExecutor(args.threads) as pool, (args.out / f"{args.cases.stem}-{info['embedder']}.jsonl").open("w", encoding="utf-8") as out:
    for row in pool.map(run, jobs):  # rows are written in the order of the jobs
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
