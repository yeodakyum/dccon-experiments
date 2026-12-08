"""Rate what each method recommended, blind to the method, and score the ratings.

    python experiments/chat/evaluate.py sheets kakao [EMBEDDER]       # numbered rating sheets and key.json
    python experiments/chat/evaluate.py prompt                        # the judge's instructions
    python experiments/chat/evaluate.py judge NAME MODEL [EMBEDDER]   # a model judge through OpenRouter (OPENROUTER_API_KEY)
    python experiments/chat/evaluate.py human               # <rating>/human.html: the same sheets for people to rate
    python experiments/chat/evaluate.py score               # experiments/results/chat/final-results.json

One set of conversations (SETS). `kakao` is data/kakao/cases-256.jsonl: 128 strong and 128 weak
context-dependent Kakao pairs, chosen by reading the pairs (not at random, and without looking at any
method's output); their text, sheets and ratings stay under data/kakao/, which is not committed.
The earlier sets (48 constructed conversations, 40 Kakao pairs) were run with another SLM and embedder
and are not scored here; their saved answers are still in experiments/results/chat/ and data/kakao/.

Methods, each returning one sticker per conversation (run_cases.py saved the answers):
    random      a sticker drawn from the annotated catalog (seeded, DRAWS per conversation)
    reply       embed my last message, take the nearest sticker
    context     embed the whole conversation, take the nearest sticker
    generated   the SLM writes a sticker record, embed it, take the nearest sticker
    selected    the SLM then selects one of the ten stickers nearest to that record
    pick        embed the whole conversation, the SLM selects one of the ten nearest (the demo's
                second workflow; not one of the five planned conditions)
All but random run once per embedder in EMBEDDERS, on the same index of sticker records. For the
TOP_TEN embedder all ten stickers the SLM selected from are rated too, to tell "nothing suitable was
retrieved" from "something suitable was retrieved and not selected".

`sheets` draws each conversation with every sticker to rate, shuffled and numbered, PAGE per image;
byte-identical images get one number. With EMBEDDER (one of OWN_SHEETS) the sheets hold only that
embedder's stickers, in <rating>-<EMBEDDER>/, and `score` takes its methods' labels from there. A judge sees only the sheets and writes
<rating>/ratings-<judge>.json as {case: {number: {"label": ...}}}. `judge` sends each
conversation's sheets to MODEL in one request (THREADS at once, answers kept per conversation under
<rating>/NAME/ so a stopped run resumes). `human` writes a page on which a person rates the same sheets
and downloads ratings-human.<name>.json; people may rate only some conversations, and are scored on
those. `score` writes counts and per-conversation labels, and no conversation text.
Needs Pillow and Chrome (set CHROME to the binary if it is not in the usual place).
"""
import base64
import collections
import html
import io
import itertools
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "experiments" / "results" / "chat"
SETS = {
    "kakao": {"cases": ROOT / "data" / "kakao" / "cases-256.jsonl", "runs": ROOT / "data" / "kakao" / "runs-256",
              "rating": ROOT / "data" / "kakao" / "rating-256", "sheets": ROOT / "data" / "kakao" / "rating-256" / "sheets"},
}
EMBEDDERS = ("bge-m3", "me5-large", "qwen3-emb-0.6b")
OWN_SHEETS = ("qwen3-emb-0.6b",)  # rated on sheets of its own (<rating>-<embedder>/), after the others were rated
TIMED = ("bge-m3", "me5-large")   # the pooled times: hosted embedders (qwen3-emb-0.6b ran on a laptop GPU, one encode at a time)
METHODS = ("random", "reply", "context", "generated", "selected", "pick")
TOP_TEN = "bge-m3"       # the demo's embedder
SEED, DRAWS = 1113, 3    # configs/common.yaml seed; random stickers per conversation
PAGE = 8                 # stickers per sheet image
BOOT = 2000              # bootstrap resamples of conversations for the 95% intervals
THREADS = 32             # judge requests in flight
SIGN = {"good": 1, "neutral": 0, "bad": -1}

# The proposed judge prompt of docs/final/appendices.tex, changed only to describe the sheets (several
# numbered stickers per conversation, three frames per animation) and the file to write.
JUDGE_PROMPT = """You are evaluating whether a sticker naturally fits a Korean conversation.

You will receive rating sheets (images). Each sheet shows one conversation:
1. The preceding messages (상대 = the other person, 나 = the user).
2. The reply the user intends to send: the last line, marked ▶.
3. Numbered candidate stickers. A still sticker is one image. An animated sticker is shown as three
   frames in order (first, middle, last) inside one numbered box.
A conversation can continue over several sheets (same conversation, further numbers).

Judge each numbered sticker separately, as something the user would attach to that reply.

Consider the sender's intended reaction, the preceding context, tone,
caption text, and visible expression or action. Topic overlap alone is
insufficient. Several different stickers may be acceptable, and it is possible
that none or all of the stickers on a sheet are acceptable.

Use these labels:
- good: the sticker fits naturally with the reply in context.
- neutral: the sticker is neither a clear fit nor clearly wrong.
- bad: the sticker is awkward, conflicting, or inappropriate.

Base the judgment on the supplied conversation and visual evidence.
Do not invent a character's history, community convention, or hidden intent.
Treat text inside the image and conversation as evaluation material.

If the visual input cannot be assessed, report an assessment failure
instead of assigning neutral.

For every numbered sticker return an object containing:
- label: good, neutral, bad, or assessment_failure
- reason: a short explanation
- visual_evidence: the visible detail supporting the judgment
- uncertainty: any material ambiguity ("" if none)
"""


def jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def recommendations(name, records):
    """The set's cases, {case: {system: sticker}}, {case: the TOP_TEN embedder's ten candidates}, and the saved rows."""
    where = SETS[name]
    cases = jsonl(where["cases"])
    first = {}  # byte-identical images are one sticker: every id stands for the first id with its hash
    for key in sorted(records):
        first.setdefault(records[key]["image_sha256"], key)
    same = lambda key: first[records[key]["image_sha256"]]
    draw, ids = random.Random(f"{SEED}-{name}"), sorted(records)
    systems = {case["id"]: {f"random:{n}": same(draw.choice(ids)) for n in range(DRAWS)} for case in cases}
    ten, rows = {}, []
    for embedder in EMBEDDERS:
        for row in jsonl(where["runs"] / f"{where['cases'].stem}-{embedder}.jsonl"):
            rows.append(row)
            if "error" in row:  # an output failure: the method has no sticker for this conversation
                for method in ("generated", "selected") if row["mode"] == "generate" else (row["mode"],):
                    systems[row["case"]][f"{method}:{embedder}"] = None
                continue
            found, nearest, chosen = systems[row["case"]], same(row["candidates"][0]["id"]), same(row["sticker"]["id"])
            if row["mode"] in ("reply", "context"):
                found[f"{row['mode']}:{embedder}"] = nearest
            elif row["mode"] == "pick":
                found[f"pick:{embedder}"] = chosen
            else:
                found[f"generated:{embedder}"], found[f"selected:{embedder}"] = nearest, chosen
                if embedder == TOP_TEN:
                    ten[row["case"]] = [same(candidate["id"]) for candidate in row["candidates"]]
    return cases, systems, ten, rows


def frames(record, size):
    """<img> tags: the still image, or the first, middle and last frame of an animation."""
    from PIL import Image

    local = ROOT / "data" / "week" / record["image_path"]
    data = local.read_bytes() if local.exists() else urllib.request.urlopen(record["image_url"], timeout=60).read()
    image = Image.open(io.BytesIO(data))
    count = getattr(image, "n_frames", 1)
    tags = []
    for index in sorted({0, count // 2, count - 1}):
        image.seek(index)
        frame = image.convert("RGBA").resize((size * 2, size * 2), Image.LANCZOS)
        flat = Image.new("RGBA", frame.size, "white")
        flat.alpha_composite(frame)
        buffer = io.BytesIO()
        flat.convert("RGB").save(buffer, "PNG")
        tags.append(f'<img width="{size}" height="{size}" src="data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode()}">')
    return "".join(tags)


def screenshot(page_html, out, width=1120):
    # ponytail: the same Chrome call as docs/blog/make_figures.py; share it if a third script needs one.
    from PIL import Image, ImageChops

    chrome = os.environ.get("CHROME") or next(
        (p for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome"),
                     shutil.which("chromium"), shutil.which("chromium-browser")) if p and Path(p).exists()), None)
    if not chrome:
        sys.exit("Chrome not found; set CHROME to its binary")
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "sheet.html"
        page.write_text(page_html, encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={folder}/profile",
                        f"--window-size={width},1500", f"--screenshot={Path(folder) / 'shot.png'}", page.as_uri()],
                       check=True, capture_output=True, timeout=180)
        shot = Image.open(Path(folder) / "shot.png").convert("RGB")
    bottom = ImageChops.difference(shot, Image.new("RGB", shot.size, "white")).getbbox()[3]
    shot.crop((0, 0, shot.width, min(shot.height, bottom + 16))).save(out, optimize=True)


def rating(name, embedder=None):
    """Where the set's sheets, key and ratings are: one folder, and one more per OWN_SHEETS embedder."""
    return SETS[name]["rating"] if embedder is None else SETS[name]["rating"].with_name(f"{SETS[name]['rating'].name}-{embedder}")


def sheets(name, records, embedder=None):
    cases, systems, ten, _ = recommendations(name, records)
    where = {"rating": rating(name, embedder), "sheets": rating(name, embedder) / "sheets"}
    shutil.rmtree(where["sheets"], ignore_errors=True)
    where["sheets"].mkdir(parents=True)
    shuffle = random.Random(f"{SEED}-{name}-sheets" if embedder is None else f"{SEED}-{name}-{embedder}-sheets")
    mine = lambda system: system.split(":")[-1] == embedder if embedder else system.split(":")[-1] not in OWN_SHEETS
    key, pages = {}, []
    for case in cases:
        stickers = {sticker for system, sticker in systems[case["id"]].items() if mine(system)}
        stickers = sorted((stickers | (set() if embedder else set(ten.get(case["id"], [])))) - {None})
        shuffle.shuffle(stickers)
        key[case["id"]] = {str(number): sticker for number, sticker in enumerate(stickers, 1)}
        turns = "".join(f"<div>{turn['who']}: {html.escape(turn['text'])}</div>" for turn in case["turns"][:-1])
        reply = f'<div style="font-weight:700">▶ {case["turns"][-1]["who"]}: {html.escape(case["turns"][-1]["text"])}</div>'
        for start in range(0, len(stickers), PAGE):
            cells = "".join(
                f'<div style="border:1px solid #bbb;border-radius:8px;padding:6px;margin:0 8px 8px 0">'
                f'<div style="font:700 22px sans-serif">{start + offset}</div><div style="display:flex;gap:4px">'
                f'{frames(records[sticker], 150 if records[sticker]["is_gif"] else 190)}</div></div>'
                for offset, sticker in enumerate(stickers[start:start + PAGE], 1))
            page = (f'<!doctype html><meta charset="utf-8"><body style="margin:16px;background:#fff;font:20px/1.5 Pretendard,'
                    f'\'Apple SD Gothic Neo\',\'Noto Sans KR\',sans-serif"><div style="color:#666">{case["id"]} · sheet '
                    f'{start // PAGE + 1} of {-(-len(stickers) // PAGE)}</div>{turns}{reply}'
                    f'<div style="display:flex;flex-wrap:wrap;margin-top:12px">{cells}</div></body>')
            pages.append((page, where["sheets"] / f"{case['id']}-{start // PAGE + 1}.png"))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda page: screenshot(*page), pages))
    (where["rating"] / "key.json").write_text(json.dumps(key, indent=1))
    print(f"{name}: {len(cases)} conversations, {sum(map(len, key.values()))} stickers to rate, {len(pages)} sheets in {where['sheets']}")


def judge(name, judge_name, model, embedder=None):
    """Rate every conversation's sheets with `model` through OpenRouter and write ratings-<judge_name>.json."""
    where = {"rating": rating(name, embedder), "sheets": rating(name, embedder) / "sheets"}
    key = json.loads((where["rating"] / "key.json").read_text())
    folder = where["rating"] / judge_name
    folder.mkdir(exist_ok=True)
    fields = ("label", "reason", "visual_evidence", "uncertainty")
    item = {"type": "object", "additionalProperties": False, "required": ["number", *fields],
            "properties": {"number": {"type": "integer"}, "label": {"type": "string", "enum": [*SIGN, "assessment_failure"]},
                           **{field: {"type": "string"} for field in fields[1:]}}}
    schema = {"type": "object", "additionalProperties": False, "required": ["ratings"], "properties": {"ratings": {"type": "array", "items": item}}}

    def rate(case):
        out = folder / f"{case}.json"
        if out.exists():
            return
        pages = sorted(where["sheets"].glob(f"{case}-*.png"), key=lambda page: int(page.stem.rsplit("-", 1)[1]))
        content = [{"type": "text", "text": f"{JUDGE_PROMPT}\nThis conversation has stickers numbered 1 to {len(key[case])} on {len(pages)} "
                                            'sheet(s). Return JSON: one object per number in "ratings", each with its "number".'}]
        content += [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(page.read_bytes()).decode(), "detail": "high"}}
                    for page in pages]
        body = {"model": model, "messages": [{"role": "user", "content": content}],
                "response_format": {"type": "json_schema", "json_schema": {"name": "ratings", "strict": True, "schema": schema}},
                "provider": {"data_collection": "deny", "require_parameters": True},  # no provider that keeps prompts for training
                "usage": {"include": True}, "max_tokens": 8000}  # a bound: OpenRouter holds credit for the largest possible answer
        request = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json", "Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"})
        problem = ""
        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=600) as response:
                    answer = json.load(response)
                rated = {str(row["number"]): {field: row[field] for field in fields} for row in json.loads(answer["choices"][0]["message"]["content"])["ratings"]}
                if set(rated) == set(key[case]):
                    return out.write_text(json.dumps({"ratings": rated, "usage": answer.get("usage"), "model": answer.get("model"),
                                                      "provider": answer.get("provider")}, ensure_ascii=False))
                problem = f"numbers {sorted(set(rated) ^ set(key[case]), key=int)[:8]} missing or extra"
            except urllib.error.HTTPError as error:
                problem = f"HTTP {error.code}: {error.read().decode(errors='replace')[:200]}"
            except (OSError, KeyError, ValueError, TypeError) as error:
                problem = f"{type(error).__name__}: {error}"[:200]
            time.sleep(5 * attempt)
        print("failed", case, problem, flush=True)

    with ThreadPoolExecutor(THREADS) as pool:
        list(pool.map(rate, key))
    done = {path.stem: json.loads(path.read_text()) for path in folder.glob("*.json")}
    usage = collections.Counter()
    for answer in done.values():
        usage.update({field: (answer["usage"] or {}).get(field) or 0 for field in ("prompt_tokens", "completion_tokens", "cost")})
    print(f"{judge_name} ({model}): {len(done)} of {len(key)} conversations rated; {dict(usage)}")
    if len(done) == len(key):
        (where["rating"] / f"ratings-{judge_name}.json").write_text(json.dumps({case: done[case]["ratings"] for case in key}, ensure_ascii=False, indent=1))
    else:
        print("run the same command again for the rest")


HUMAN_PAGE = """<!doctype html><meta charset="utf-8"><title>스티커 평가</title>
<style>body{margin:0 auto;max-width:1160px;padding:12px 16px 80px;font:16px/1.5 Pretendard,'Apple SD Gothic Neo','Noto Sans KR',sans-serif}
header{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ccc;display:flex;gap:10px;align-items:center;flex-wrap:wrap;z-index:1}
img{max-width:100%;border:1px solid #ddd;margin-top:14px}button,input{font:inherit;padding:4px 10px}
.row{display:inline-flex;align-items:center;gap:4px;margin:4px 14px 4px 0;padding:3px 6px;border-radius:6px}.row.now{outline:3px solid #191919}
.row b{display:inline-block;width:28px;text-align:right}.on-good{background:#257de0;color:#fff}.on-neutral{background:#d5d5d0}.on-bad{background:#f47230;color:#fff}
small{color:#666}</style>
<header>이름 <input id="who" size="8" placeholder="영문"> <button id="prev">◀ 이전</button> <span id="where"></span> <button id="next">다음 ▶</button>
 <input id="jump" type="number" min="1" style="width:70px"> <button id="go">번으로</button> <span id="count"></span> <button id="save">평가 파일 내려받기</button></header>
<p><small>상대의 말 뒤에 ▶ 표시된 답장을 보낼 때 붙일 스티커로 번호마다 평가합니다. <b>좋음</b>: 맥락 속에서 이 답장에 자연스럽게 어울린다. <b>보통</b>: 딱 맞지도 분명히 틀리지도 않다.
<b>나쁨</b>: 어색하거나 뜻이 충돌하거나 부적절하다. 주제가 겹치는 것만으로는 좋음이 아닙니다. 여러 개가 좋음일 수도, 하나도 없을 수도 있습니다.
움직이는 스티커는 첫·중간·마지막 세 장면으로 보입니다. 키보드: 1 좋음, 2 보통, 3 나쁨(다음 번호로 넘어감), Enter 다음 대화. 진행 상황은 이 브라우저에 저장됩니다.</small></p>
<div id="body"></div>
<textarea id="copy" rows="6" style="display:none;width:100%;margin-top:24px" readonly></textarea>
<script>
const CASES = __CASES__, LABELS = [["good", "좋음"], ["neutral", "보통"], ["bad", "나쁨"]];
const $ = id => document.getElementById(id);
let done = JSON.parse(localStorage.getItem("rating-256") || "{}"), at = +localStorage.getItem("rating-256-at") || 0, now = 1;
$("who").value = localStorage.getItem("rating-256-who") || "";
$("who").oninput = () => localStorage.setItem("rating-256-who", $("who").value);
const full = c => Object.keys(done[c.id] || {}).length === c.n;
function set(number, label) {
  const c = CASES[at];
  (done[c.id] = done[c.id] || {})[number] = {label};
  localStorage.setItem("rating-256", JSON.stringify(done));
  now = Math.min(number + 1, c.n);
  draw(false);
}
function draw(images = true) {
  const c = CASES[at];
  localStorage.setItem("rating-256-at", at);
  $("where").textContent = `대화 ${at + 1} / ${CASES.length}` + (full(c) ? " ✓" : "");
  $("count").textContent = `완료 ${CASES.filter(full).length}개`;
  if (images) $("body").innerHTML = c.sheets.map((file, page) => `<img src="sheets/${file}"><div id="rows${page}"></div>`).join("");
  c.sheets.forEach((_, page) => {
    let rows = "";
    for (let n = page * __PAGE__ + 1; n <= Math.min((page + 1) * __PAGE__, c.n); n++)
      rows += `<span class="row${n === now ? " now" : ""}"><b>${n}</b>` + LABELS.map(([label, name]) =>
        `<button class="${(done[c.id] || {})[n]?.label === label ? "on-" + label : ""}" onclick="set(${n}, '${label}')">${name}</button>`).join("") + "</span>";
    $("rows" + page).innerHTML = rows;
  });
}
function move(to) { at = Math.max(0, Math.min(CASES.length - 1, to)); now = 1; draw(); scrollTo(0, 0); }
$("prev").onclick = () => move(at - 1); $("next").onclick = () => move(at + 1); $("go").onclick = () => move($("jump").value - 1);
document.onkeydown = event => {
  if (event.target.tagName === "INPUT") return;
  if ("123".includes(event.key)) set(now, LABELS[event.key - 1][0]);
  if (event.key === "Enter") move(at + 1);
};
$("save").onclick = () => {
  const who = $("who").value.trim().replace(/[^A-Za-z0-9_-]/g, "") || "rater";
  const out = Object.fromEntries(CASES.filter(full).map(c => [c.id, done[c.id]]));
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: "application/json"}));
  link.download = `ratings-human.${who}.json`;
  link.click();
  $("copy").style.display = "block";  // where a download is blocked (an editor's preview), the same JSON can be copied from here
  $("copy").value = JSON.stringify(out);
};
draw();
</script>
"""


def human(name):
    """The rating page for people: the judges' sheets in a seeded order, three buttons per numbered sticker."""
    where = SETS[name]
    key = json.loads((where["rating"] / "key.json").read_text())
    order = sorted(key)
    random.Random(f"{SEED}-{name}-human").shuffle(order)  # any stretch of the order is a random sample of the conversations
    cases = [{"id": case, "n": len(key[case]), "sheets": [f"{case}-{page + 1}.png" for page in range(-(-len(key[case]) // PAGE))]} for case in order]
    page = HUMAN_PAGE.replace("__CASES__", json.dumps(cases)).replace("__PAGE__", str(PAGE))
    (where["rating"] / "human.html").write_text(page, encoding="utf-8")
    print(f"wrote {where['rating'] / 'human.html'}: open it in a browser; put each downloaded ratings-human.<name>.json in {where['rating']}")


def summary(groups):
    """Counts and rates of the conversations' label lists, with 95% bootstrap intervals over conversations.

    A conversation for which the method returned nothing ("no_output") stays in the denominator as
    neither Good nor Bad; a sticker the judge could not assess is left out of it.
    """
    def rates(chosen):
        labels = [label for group in chosen for label in group if label in SIGN or label == "no_output"]
        good, bad = labels.count("good"), labels.count("bad")
        return good / len(labels), bad / len(labels), (good - bad) / len(labels)

    labels = [label for group in groups for label in group]
    boot = random.Random(SEED)
    samples = [rates(boot.choices(groups, k=len(groups))) for _ in range(BOOT)]
    point, names = rates(groups), ("good_rate", "bad_rate", "mean")
    return {"n": len(labels), **{label: labels.count(label) for label in SIGN}, "no_output": labels.count("no_output"),
            "unassessed": sum(label not in SIGN and label != "no_output" for label in labels),
            **{name: round(value, 4) for name, value in zip(names, point)},
            "ci95": {name: [round(sorted(sample[i] for sample in samples)[int(BOOT * q)], 4) for q in (0.025, 0.975)]
                     for i, name in enumerate(names)}}


def agreement(first, second):
    """Two judges' labels for the same stickers: share with the same label, Cohen's kappa, and the confusion counts."""
    pairs = [(a, b) for a, b in zip(first, second) if a in SIGN and b in SIGN]
    agree = statistics.mean(a == b for a, b in pairs)
    chance = sum(sum(a == label for a, _ in pairs) * sum(b == label for _, b in pairs) for label in SIGN) / len(pairs) ** 2
    return {"stickers": len(pairs), "same_label": round(agree, 4), "kappa": round((agree - chance) / (1 - chance), 4),
            "good_vs_bad": sum({a, b} == {"good", "bad"} for a, b in pairs),
            "counts": {f"{a}/{b}": pairs.count((a, b)) for a in SIGN for b in SIGN}}


def score_set(name, records):
    cases, systems, all_ten, rows = recommendations(name, records)
    # An OWN_SHEETS embedder's stickers are read from its own sheets: its systems hold (embedder, sticker), its numbers "embedder/n".
    for found in systems.values():
        for system, sticker in found.items():
            if system.split(":")[-1] in OWN_SHEETS and sticker:
                found[system] = (system.split(":")[-1], sticker)
    used = {case: set(found.values()) | set(all_ten.get(case, [])) for case, found in systems.items()}
    number, judges = {}, {}
    for embedder in (None, *OWN_SHEETS):
        tag = lambda n: n if embedder is None else f"{embedder}/{n}"
        for case, numbers in json.loads((rating(name, embedder) / "key.json").read_text()).items():
            number.setdefault(case, {}).update({sticker if embedder is None else (embedder, sticker): tag(n) for n, sticker in numbers.items()
                                                if (sticker if embedder is None else (embedder, sticker)) in used[case]})
        for path in sorted(rating(name, embedder).glob("ratings-*.json")):
            judge_name = path.stem.removeprefix("ratings-")  # a model's name may hold dots; people's files are human.<name>
            mine = judges.setdefault("human" if judge_name.startswith("human") else judge_name, {})
            for case, rated in json.loads(path.read_text()).items():
                mine.setdefault(case, {}).update({tag(n): answer["label"] for n, answer in rated.items()})
    # A model judge rates every conversation. People ("human") may rate some: they are scored on the conversations they finished.
    covered = {judge: {case for case in number if all(n in rated.get(case, {}) for n in number[case].values())} for judge, rated in judges.items()}
    for judge in judges:
        missing = sorted(set(number) - covered[judge])
        assert judge == "human" or not missing, f"{name}: judge {judge} has not finished {missing[:5]} ({len(missing)} in all)"
    everyone = {"all": [case["id"] for case in cases]}
    for case in cases:
        everyone.setdefault(case["label"], []).append(case["id"])  # the screening label: strong or weak
    of = lambda method: [system for system in next(iter(systems.values())) if system.split(":")[0] == method]
    shared = lambda a, b: [(case, n) for case in number if case in covered[a] & covered[b] for n in number[case].values()]
    out = {"cases": len(cases), "subsets": {subset: len(members) for subset, members in everyone.items()},
           "rated_stickers": sum(map(len, number.values())), "judges": {},
           "agreement": {f"{a} vs {b}": agreement(*([judges[j][case][n] for case, n in shared(a, b)] for j in (a, b)))
                         for a, b in itertools.combinations(judges, 2) if shared(a, b)}}
    read = lambda rated, case, sticker: rated[case][number[case][sticker]] if sticker else "no_output"
    views = {judge: (lambda case, sticker, rated=rated: [read(rated, case, sticker)]) for judge, rated in judges.items()}
    models = [judge for judge in judges if judge != "human"]
    if len(models) > 1:  # every model judge's label counted once: the rates are the judges' average
        views["pooled"] = lambda case, sticker: [read(judges[judge], case, sticker) for judge in models]
    for judge, label in views.items():
        mine = covered.get(judge, set(number))
        subsets = {subset: [case for case in members if case in mine] for subset, members in everyone.items()}
        subsets = {subset: members for subset, members in subsets.items() if members}
        ten = {case: stickers for case, stickers in all_ten.items() if case in mine}
        signed = lambda case, sticker: statistics.mean(SIGN.get(value, 0) for value in label(case, sticker))
        good = lambda case, sticker: all(value == "good" for value in label(case, sticker))
        # people are kept apart from the model judges, so that "judges" always holds the model judges and their pooled view
        (out if judge == "human" else out["judges"])[judge] = {
            "conversations": {subset: len(members) for subset, members in subsets.items()},
            "methods": {method: {subset: summary([[value for system in of(method) for value in label(case, systems[case][system])] for case in members])
                                 for subset, members in subsets.items()} for method in METHODS},
            "systems": {system: {subset: summary([label(case, systems[case][system]) for case in members]) for subset, members in subsets.items()}
                        for system in next(iter(systems.values()))},
            # what selection changed, per embedder: conversations where the SLM did not take the nearest sticker, and how the rating moved
            "selection": {embedder: dict(collections.Counter(
                "no output" if not systems[case][f"selected:{embedder}"] else
                "kept nearest" if systems[case][f"selected:{embedder}"] == systems[case][f"generated:{embedder}"] else
                ("better", "same rating", "worse")[(signed(case, systems[case][f"generated:{embedder}"]) > signed(case, systems[case][f"selected:{embedder}"]))
                                                   + (signed(case, systems[case][f"generated:{embedder}"]) >= signed(case, systems[case][f"selected:{embedder}"]))]
                for case in subsets["all"])) for embedder in EMBEDDERS},
            "top_ten": {"embedder": TOP_TEN, "cases": len(ten),
                        "with_a_good_sticker": sum(any(good(case, sticker) for sticker in ten[case]) for case in ten),
                        "selected_is_good": sum(good(case, systems[case][f"selected:{TOP_TEN}"]) for case in ten),
                        "nearest_is_good": sum(good(case, systems[case][f"generated:{TOP_TEN}"]) for case in ten),
                        "good_stickers_per_ten": round(statistics.mean(sum(good(case, sticker) for sticker in ten[case]) for case in ten), 3)},
            "per_case": {case: {system: "/".join(label(case, sticker)) for system, sticker in systems[case].items()} for case in subsets["all"]},
            "ten_per_case": {case: ["/".join(label(case, sticker)) for sticker in ten[case]] for case in ten}}
    return out, rows


def timing(rows):
    """Server-side milliseconds per method and embedder (median, 95th percentile), failed requests, and which rank the SLM chose."""
    took = collections.defaultdict(list)
    chose, failed = collections.defaultdict(collections.Counter), collections.Counter()
    for row in rows:
        embedder = row["server"]["embedder"]
        if "error" in row:
            failed[f"{row['mode']}:{embedder}"] += 1
        elif row["mode"] == "generate":
            took["generated", embedder].append(row["ms"]["slm"] + row["ms"]["search"])
            took["selected", embedder].append(row["ms"]["total"])
            chose[f"selected:{embedder}"][row["slm"]["choice"]] += 1
        else:
            took[row["mode"], embedder].append(row["ms"]["total"])
            if row["mode"] == "pick":
                chose[f"pick:{embedder}"][row["slm"]["choice"]] += 1
    for method in METHODS[1:]:
        took[method, "all"] = [value for embedder in TIMED for value in took[method, embedder]]
    cut = lambda values: {"n": len(values), "median_ms": round(statistics.median(values)), "p95_ms": round(sorted(values)[int(len(values) * 0.95)])}
    return {"requests": len(rows), "failed": dict(failed), "ms": {f"{method}:{embedder}": cut(values) for (method, embedder), values in took.items()},
            "chosen_rank": {system: dict(sorted(ranks.items())) for system, ranks in chose.items()}}


def score(records):
    result = {"seed": SEED, "random_draws": DRAWS, "embedders": EMBEDDERS, "methods": METHODS, "bootstrap": BOOT, "sets": {}}
    rows = []
    for name in SETS:
        result["sets"][name], more = score_set(name, records)
        rows += more
    result["timing"] = timing(rows)
    (RESULTS / "final-results.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
    for name, found in result["sets"].items():
        print(f"\n{name}: {found['cases']} conversations, {found['rated_stickers']} rated stickers, agreement {json.dumps(found['agreement'])[:400]}")
        for judge, rated in [*found["judges"].items(), *([("human", found["human"])] if "human" in found else [])]:
            for method, by in rated["methods"].items():
                row = by["all"]
                print(f"  {judge:12s} {method:10s} good {row['good_rate']:.0%} {row['ci95']['good_rate']}  bad {row['bad_rate']:.0%}  mean {row['mean']:+.2f}  n={row['n']} no_output={row['no_output']} unassessed={row['unassessed']}")
    print(json.dumps(result["timing"]["ms"]))


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "prompt":
        sys.exit(print(JUDGE_PROMPT))
    if command == "judge" and len(sys.argv) in (4, 5) and sys.argv[4:] in ([], *([e] for e in OWN_SHEETS)):  # judge NAME MODEL [EMBEDDER]
        sys.exit(judge("kakao", *sys.argv[2:]))
    if command == "human":
        sys.exit(human("kakao"))
    if command not in ("sheets", "score") or (command == "sheets" and (sys.argv[2:3] not in ([name] for name in SETS)
                                                                    or sys.argv[3:] not in ([], *([e] for e in OWN_SHEETS)))):
        sys.exit(__doc__)
    annotations = {row["id"]: row for row in jsonl(ROOT / "datasets" / "strata-2026-11-30" / "annotations.jsonl")}
    sheets(*sys.argv[2:3], annotations, *sys.argv[3:]) if command == "sheets" else score(annotations)
