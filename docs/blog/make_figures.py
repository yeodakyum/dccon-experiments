"""Draw the blog figures (docs/blog/en/*.png and docs/blog/ko/*.png) from the repository's data.

    python docs/blog/make_figures.py              # every figure, both languages
    python docs/blog/make_figures.py workflows    # only figures whose name contains the word

Each figure is an HTML page, rendered by headless Chrome and cropped with Pillow, so it needs
Pillow and Chrome (set CHROME to the binary if it is not in the usual place). Counts are read from
datasets/strata-2026-11-30/, runs/search/queries-20/results.jsonl and experiments/results/chat/.
Sticker images come from data/week/ when the snapshot is downloaded, otherwise from each record's
public image_url.
"""
import base64
import collections
import html
import io
import itertools
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "datasets" / "strata-2026-11-30"
CATALOG = {"packages": 100, "rows": 8245, "images": 8218}   # data/week/summary.json, 2026-11-12 crawl
EMBEDDERS = {"bge-m3": "BGE-M3", "me5-large": "mE5-large", "qwen3-emb-0.6b": "Qwen3-Emb-0.6B"}
PAIRS = list(itertools.combinations(EMBEDDERS, 2))
SERIES = ["#257de0", "#f47230", "#00b894"]                   # validated: dataviz palette slots 1-3
WIDTH, SCALE, BACKGROUND = 1200, 2, "#fbfbf9"
LANG = "en"

CSS = """
*{box-sizing:border-box} body{margin:0;background:%s;color:#191919;
  font:16px/1.5 Pretendard,"Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif;word-break:keep-all}
.fig{width:%dpx;padding:28px 32px 32px} .row{display:flex;gap:20px} .row>*{flex:1;min-width:0}
.card{background:#fff;border-radius:14px;box-shadow:0 0 0 1px rgba(11,11,11,.10);padding:20px 22px}
h2{font-size:17px;margin:0 0 12px;font-weight:700} .dim{color:#666} small{display:block;color:#666;font-size:13px}
.tag{display:inline-block;font-weight:700;font-size:15px;margin-bottom:14px}
.chip{display:inline-block;border-radius:999px;background:#f1f1ee;padding:1px 10px;margin:2px 4px 2px 0;font-size:14px}
.bubble{max-width:78%%;padding:9px 14px;border-radius:16px;margin:6px 0;background:#f1f1ee;width:fit-content}
.bubble.me{margin-left:auto;color:#fff} .bubble.me small{color:rgba(255,255,255,.85)}
mark{background:#ffe1d2;border-radius:3px;padding:0 2px}
.swatch{display:inline-block;width:11px;height:11px;border-radius:3px;margin:0 6px 0 14px;vertical-align:-1px}
.swatch:first-child{margin-left:0} img{display:block;border-radius:10px;background:#fff}
""" % (BACKGROUND, WIDTH)


def t(en, ko):
    return ko if LANG == "ko" else en


def esc(text):
    return html.escape(str(text))


def gloss(korean, english):
    """Korean text as it is in the data; the English figure adds a translation under it."""
    return esc(korean) + (f"<small>{esc(english)}</small>" if LANG == "en" else "")


def jsonl(path):
    with open(path, encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def load():
    records = {row["id"]: row for row in jsonl(SNAPSHOT / "annotations.jsonl")}
    summary = json.loads((SNAPSHOT / "summary.json").read_text())
    search = jsonl(ROOT / "runs" / "search" / "queries-20" / "results.jsonl")
    chat = ROOT / "experiments" / "results" / "chat"
    return {"records": records, "summary": summary, "search": search,
            "cases": {stem: jsonl(ROOT / "experiments" / "chat" / f"{stem}.jsonl") for stem in ("dev-cases", "test-cases")},
            "runs": {stem: {name: jsonl(chat / f"{stem}-{name}.jsonl") for name in EMBEDDERS} for stem in ("dev-cases", "test-cases")},
            "results": json.loads((chat / "final-results.json").read_text())}


def thumb(record, size):
    """<img> of the sticker's first frame on white, embedded in the page."""
    local = ROOT / "data" / "week" / record["image_path"]
    data = local.read_bytes() if local.exists() else urllib.request.urlopen(record["image_url"], timeout=60).read()
    image = Image.open(io.BytesIO(data))
    image.seek(0)
    image = image.convert("RGBA").resize((size * SCALE, size * SCALE), Image.LANCZOS)
    flat = Image.new("RGBA", image.size, "white")
    flat.alpha_composite(image)
    buffer = io.BytesIO()
    flat.convert("RGB").save(buffer, "PNG")
    return f'<img width="{size}" height="{size}" src="data:image/png;base64,{base64.b64encode(buffer.getvalue()).decode()}">'


def render(name, body):
    chrome = os.environ.get("CHROME") or next(
        (p for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome"),
                     shutil.which("chromium"), shutil.which("chromium-browser")) if p and Path(p).exists()), None)
    if not chrome:
        sys.exit("Chrome not found; set CHROME to its binary")
    out = ROOT / "docs" / "blog" / LANG / f"{name}.png"
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "figure.html"
        page.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}</style><div class="fig">{body}</div>',
                        encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        f"--force-device-scale-factor={SCALE}", f"--window-size={WIDTH},4000",
                        f"--screenshot={Path(folder) / 'shot.png'}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
        shot = Image.open(Path(folder) / "shot.png").convert("RGB")
    # The page is taller than the figure: cut below the last row that is not background.
    bottom = ImageChops.difference(shot, Image.new("RGB", shot.size, BACKGROUND)).getbbox()[3]
    shot.crop((0, 0, shot.width, min(shot.height, bottom + 32 * SCALE))).save(out, optimize=True)
    print(out.relative_to(ROOT))


# ---- Figure 1: the same reply after two different contexts ----

def same_message(d):
    def panel(tag, color, turns, reading):
        bubbles = "".join(f'<div class="bubble{" me" if mine else ""}"{f" style=background:{color}" if mine else ""}>'
                          f'{gloss(ko, en)}</div>' for mine, ko, en in turns)
        return (f'<div class="card" style="display:flex;flex-direction:column"><div class="tag">{tag}</div>{bubbles}'
                f'<div style="margin-top:auto;padding-top:12px;border-top:1px solid #e7e7e7">'
                f'<span class="dim">{t("Reaction the reply calls for", "이 답장이 요구하는 반응")}</span><br><b>{reading}</b></div></div>')
    reply = (True, "와 대단하다", "Wow, impressive")
    return '<div class="row">' + panel(
        t("(a) After good news", "(a) 좋은 소식 뒤"), SERIES[0],
        [(False, "나 드디어 취업했어!!", "I finally got a job!!"), reply],
        t("sincere congratulations", "진심 어린 축하")) + panel(
        t("(b) After repeated boasting", "(b) 거듭된 자랑 뒤"), SERIES[1],
        [(False, "나 또 1등함", "I came first again"),
         (False, "이번에도 공부 하나도 안 했는데", "And I didn't study at all this time either"), reply],
        t("sarcastic praise", "비꼬는 칭찬")) + "</div>"


# ---- Figure 2: how the project developed ----

def progression(d):
    summary, search = d["summary"], d["search"]
    models = len({row["model"] for row in search})
    steps = [
        (t("Collect", "수집"), t("DCInside weekly top 100", "디시인사이드 주간 인기 100"),
         [t(f"{CATALOG['packages']} packages", f"패키지 {CATALOG['packages']}개"),
          t(f"{CATALOG['images']:,} sticker images", f"스티커 이미지 {CATALOG['images']:,}장")],
         t("Titles and tags do not say when a sticker is sent.", "제목과 태그만으로는 언제 보내는 스티커인지 알 수 없다.")),
        (t("Pilots 1–5", "파일럿 1–5"), t("What should be searched?", "무엇을 검색해야 하는가?"),
         [t("32–378 stickers", "스티커 32–378개"), t("descriptions, examples, emotions, images, SLM", "묘사·예시·감정·이미지·SLM")],
         t("Search how a sticker is used, and keep what is seen apart from what is inferred.",
           "생김새가 아니라 쓰임을 검색하고, 본 것과 추론한 것을 분리한다.")),
        (t("Synthetic annotation", "합성 주석"), "Qwen3.8-Flash-Next",
         [t(f"{summary['successful']:,} records", f"레코드 {summary['successful']:,}건"),
          t(f"{summary['examples']:,} example messages", f"예시 메시지 {summary['examples']:,}개")],
         t("Valid in structure; meaning is unreviewed.", "구조는 유효하지만 의미는 검수되지 않았다.")),
        (t("Embedding comparison", "임베딩 비교"), t("Which model retrieves usable stickers?", "어떤 모델이 쓸 만한 스티커를 찾는가?"),
         [t(f"{models - 1} embedders + BM25, 20 chats, human-rated", f"임베더 {models - 1}종 + BM25, 대화 20개, 사람 평가"),
          t(f"{len(EMBEDDERS)} carried forward", f"그중 {len(EMBEDDERS)}종 사용")],
         t("A usable sticker is often among the five, yet most suggestions are rated Bad.", "다섯 개 안에 쓸 만한 스티커가 있는 경우는 많지만, 추천 대부분은 Bad로 평가된다.")),
        (t("Final comparison", "최종 비교"), t("Qwen3.5-4B + three embedders", "Qwen3.5-4B + 임베더 3종"),
         [t("random, reply, context, generated query, SLM selection", "무작위, 답장, 맥락, 생성 질의, SLM 선택"),
          t(f"{sum(found['cases'] for found in d['results']['sets'].values())} conversations, blind model judges", f"대화 {sum(found['cases'] for found in d['results']['sets'].values())}개, 블라인드 모델 판정")],
         t("Does context, a generated query, or SLM selection improve the one sticker returned?", "맥락, 생성 질의, SLM 선택이 최종 스티커 하나를 개선하는가?")),
    ]
    cards = []
    for number, (name, model, facts, lesson) in enumerate(steps, 1):
        cards.append(
            f'<div class="card" style="padding:16px 16px 14px;display:flex;flex-direction:column">'
            f'<div class="dim" style="font-size:13px;font-weight:700">{t("STAGE", "단계")} {number}</div>'
            f'<div style="font-weight:700;font-size:18px;line-height:1.3">{name}</div>'
            f'<div class="dim" style="font-size:14px;margin-bottom:10px">{model}</div>'
            + "".join(f'<div style="font-size:14.5px">· {fact}</div>' for fact in facts)
            + f'<div style="margin-top:auto;padding-top:12px;font-size:13.5px;color:#666">{lesson}</div></div>')
    arrow = '<div style="flex:none;align-self:center;color:#c2c2c2;font-size:22px;margin:0 -12px">→</div>'
    return f'<div class="row" style="gap:16px">{arrow.join(cards)}</div>'


# ---- Figure 3: what the dataset contains ----

def dataset(d):
    records, summary = d["records"], d["summary"]
    tiles = [(t("Packages", "패키지"), CATALOG["packages"]), (t("Sticker rows", "스티커 행"), CATALOG["rows"]),
             (t("Images downloaded", "내려받은 이미지"), CATALOG["images"]),
             (t("Annotated records", "주석 레코드"), summary["successful"]),
             (t("Example messages", "예시 메시지"), summary["examples"])]
    tile_row = '<div class="row" style="gap:14px;margin-bottom:20px">' + "".join(
        f'<div class="card" style="padding:14px 18px"><div class="dim" style="font-size:14px">{label}</div>'
        f'<div style="font-size:30px;font-weight:600;line-height:1.25">{value:,}</div></div>' for label, value in tiles) + "</div>"

    def split(title, parts):
        total = sum(value for _, value, _, _ in parts)
        blocks = "".join(
            f'<div style="flex:{value};background:{color};color:{ink};border-radius:4px;height:28px;padding:0 8px;'
            f'font-size:14px;line-height:28px;font-weight:600;white-space:nowrap">'
            f'{f"{value / total:.0%}" if value / total > .08 else ""}</div>' for _, value, color, ink in parts)
        legend = "".join(f'<span class="swatch" style="background:{color}"></span>{label} {value:,}' for label, value, color, _ in parts)
        return (f'<div style="margin-bottom:22px"><div style="font-size:15px;margin-bottom:6px">{title}</div>'
                f'<div style="display:flex;gap:2px">{blocks}</div><div class="dim" style="font-size:14px;margin-top:6px">{legend}</div></div>')
    left = (f'<div class="card"><h2>{t("Coverage of the frozen snapshot (2026-11-30)", "고정 스냅샷(2026-11-30)의 범위")}</h2>'
            + split(t(f"Annotation status of the {summary['target']:,} downloaded images", f"내려받은 이미지 {summary['target']:,}장의 주석 상태"),
                    [(t("annotated", "주석 완료"), summary["successful"], SERIES[0], "#fff"),
                     (t("pending", "대기"), summary["pending"], "#c9c9c4", "#191919"),
                     (t("failed", "실패"), summary["failed"], SERIES[1], "#fff")])
            + split(t("Annotated records by image type", "주석 레코드의 이미지 유형"),
                    [(t("static", "정지 이미지"), summary["static"], SERIES[0], "#fff"),
                     (t("animated (GIF)", "움직이는 이미지(GIF)"), summary["animated"], SERIES[1], "#fff")])
            + f'<div class="dim" style="font-size:14px">{t("Unique image hashes among annotated records", "주석 레코드의 고유 이미지 해시")}: '
              f'{summary["unique_image_hashes"]:,}</div></div>')
    names = {"당황/난처": "flustered", "우쭐댐/무시함": "smug / dismissive", "즐거움/신남": "fun / excited", "기쁨": "joy",
             "어이없음": "dumbfounded", "짜증": "irritation", "부끄러움": "shy", "안타까움/실망": "regret / disappointment",
             "행복": "happiness", "기대감": "anticipation", "신기함/관심": "curiosity / interest", "아껴주는": "caring"}
    counts = collections.Counter(label for record in records.values() for label in record["kote_emotions"])
    top = counts.most_common(len(names))
    bars = "".join(
        f'<div style="display:flex;align-items:center;margin:5px 0;font-size:14.5px">'
        f'<div style="width:{t(262, 120)}px;text-align:right;padding-right:10px;white-space:nowrap">{esc(label)}'
        f'{f" <span class=dim>{names[label]}</span>" if LANG == "en" else ""}</div>'
        f'<div style="width:{count / top[0][1] * 220:.0f}px;height:14px;background:{SERIES[0]};border-radius:0 4px 4px 0"></div>'
        f'<div style="padding-left:8px;font-variant-numeric:tabular-nums">{count:,}</div></div>' for label, count in top)
    right = (f'<div class="card"><h2>{t(f"Records carrying each emotion label (top {len(top)} of {len(counts)})", f"감정 라벨별 레코드 수 (전체 {len(counts)}개 중 상위 {len(top)}개)")}</h2>'
             f'{bars}<div class="dim" style="font-size:13.5px;margin-top:10px">'
             f'{t("A record can carry up to three labels.", "한 레코드에 라벨이 최대 세 개 붙는다.")}</div></div>')
    return tile_row + f'<div class="row">{left}{right}</div>'


# ---- Figure 4: two annotation records, one usable and one with a visual error ----

RECORD_EN = {
    "171686-6203565": {
        "visual": "A purple ghost-shaped character. A yellow crown sits on the upper left of its head; both eyes are white ovals with no pupils. Its red mouth is wide open, as if screaming or aghast.",
        "reaction": "Expresses surprise or shock at a sudden situation. (Evidence: wide-open red mouth and white eyes without pupils)",
        "intent": "Expresses dramatic surprise or bewilderment at what the other person said or at the situation.",
        "suitable": ["a friend's sudden confession or revelation", "an unexpected turn in a game", "after making an absurd mistake"],
        "avoid": ["when sincere comfort is needed", "when declining politely"],
        "emotions": ["shock", "flustered", "surprise"], "tone": ["exaggerated", "flustered", "humorous"],
        "examples": ["Wait, is this real?", "Why so sudden lol", "I just got goosebumps", "What are you talking about"]},
    "176562-7694137": {
        "visual": "A round green-and-white character wearing a black ribbon and a white lace headband is held up with its cheeks squashed by a person's fingers. Its eyes are small dots and its mouth is slightly open.",
        "reaction": "Treats the other person playfully while showing that they are cute. (Evidence: the character is held up with its cheeks squashed by fingers)",
        "intent": "Finds the other person cute and treats them playfully, or wants to pick them up and squish them.",
        "suitable": ["reacting to a close friend's cute behavior or photo", "teasing or playing with the other person", "reacting to someone acting cute"],
        "avoid": ["when the other person shares a serious worry", "formal business conversation", "when the other person is angry or expects seriousness"],
        "emotions": ["caring", "smug / dismissive"], "tone": ["playful", "affectionate teasing", "cute"],
        "examples": ["You're so cute I could die lol", "Let me touch your cheeks", "Something this cute fits right in my hand", "So cute I picked it up"]},
}
FLAGGED = ["볼이 찌부러진 상태로", "볼이 찌부러진 채로", "with its cheeks squashed", "우쭐댐/무시함", "smug / dismissive",
           "볼 좀 만져보자", "Let me touch your cheeks"]


def record(d):
    records = d["records"]
    def card(key, tag, verdict, note, flag):
        row, en = records[key], RECORD_EN[key]
        mark = lambda text: (lambda s: [s := s.replace(esc(f), f"<mark>{esc(f)}</mark>") for f in FLAGGED][-1])(esc(text)) if flag else esc(text)
        pairs = lambda korean, english: ", ".join(f"{k} ({e})" for k, e in zip(korean, english)) if LANG == "en" else ", ".join(korean)
        reaction = row["reactions"][0]
        fields = [
            ("image_text", " / ".join(row["image_text"]) or t("(none)", "(없음)")),
            ("visual", t(en["visual"], row["visual"])),
            ("reactions[0]", t(en["reaction"], f"{reaction['intent']} (근거: {reaction['evidence']})")),
            ("emotions[].label", pairs([e["label"] for e in row["emotions"]], en["emotions"])),
            ("usage.sender_intent", t(en["intent"], row["usage"]["sender_intent"])),
            ("usage.suitable_contexts", "; ".join(t(en["suitable"], row["usage"]["suitable_contexts"]))),
            ("usage.avoid_contexts", "; ".join(t(en["avoid"], row["usage"]["avoid_contexts"]))),
            ("usage.tone", pairs(row["usage"]["tone"], en["tone"])),
            (t("examples (4 of 10)", "examples (10개 중 4개)"), " / ".join(pairs([k], [e]) for k, e in zip(row["examples"], en["examples"]))),
        ]
        table = "".join(f'<tr><td style="vertical-align:top;white-space:nowrap;padding:3px 12px 3px 0;color:#666;'
                        f'font:13px ui-monospace,Menlo,monospace">{name}</td><td style="padding:3px 0;font-size:14.5px">{mark(value)}</td></tr>'
                        for name, value in fields)
        return (f'<div class="card"><div class="tag">{tag}</div>'
                f'<div style="display:flex;gap:16px;align-items:center;margin-bottom:12px">{thumb(row, 120)}'
                f'<div><div class="dim" style="font-size:13px">{t("Audit verdict", "점검 결과")}</div><b>{verdict}</b>'
                f'<div style="font-size:14px;margin-top:4px">{note}</div></div></div><table style="border-collapse:collapse">{table}</table></div>')
    footer = (f'<div class="dim" style="font-size:13.5px;margin-top:12px">'
              + t("Field values are translated from Korean for this figure; labels, tone words and examples keep the original with a gloss. "
                  "Highlighted text in (b) is what the audit marked as unsupported by the image.",
                  "(b)에서 강조한 부분은 점검에서 이미지로 뒷받침되지 않는다고 표시한 내용이다.") + "</div>")
    return '<div class="row">' + card(
        "171686-6203565", t("(a) Record judged usable", "(a) 사용할 수 있다고 본 레코드"), t("Usable for exploratory retrieval", "탐색적 검색에 사용 가능"),
        t("The description matches the image; some examples are generic.", "묘사가 이미지와 일치한다. 일부 예시는 일반적이다."), False) + card(
        "176562-7694137", t("(b) Record with a visual error", "(b) 시각 오류가 있는 레코드"), t("Reannotate", "재주석 필요"),
        t("The hand holds the body, not the cheeks. The error carries into the reaction, an emotion label and the examples.",
          "손은 볼이 아니라 몸통을 잡고 있다. 이 오류가 반응, 감정 라벨, 예시로 이어진다."), True) + "</div>" + footer


# ---- Figure 5: how each compared method builds its query and its final answer ----

def workflows(d):
    records = d["records"]
    def box(kind, title, detail=""):
        style = {"slm": "background:#fff1e9;box-shadow:inset 0 0 0 1.5px #f47230", "emb": "background:#eaf2fd;box-shadow:inset 0 0 0 1.5px #257de0",
                 "io": "background:#fff;box-shadow:inset 0 0 0 1px rgba(11,11,11,.14)"}[kind]
        return (f'<div style="flex:1;border-radius:10px;padding:8px 11px;{style}"><div style="font-weight:700;font-size:14px;line-height:1.3">{title}</div>'
                f'<div style="font-size:12.5px;color:#555;line-height:1.3;margin-top:2px">{detail}</div></div>')
    arrow = '<div style="flex:none;align-self:center;color:#888;font-size:18px">→</div>'
    lane = lambda rows, *boxes: f'<div style="grid-row:{rows};grid-column:1;display:flex;gap:8px;align-self:center">{arrow.join(boxes)}{arrow}</div>'
    def out(row, name, *boxes):
        label = (f'<div style="flex:none;width:176px;align-self:center;font-weight:700;font-size:13.5px;line-height:1.25">{name}</div>')
        return f'<div style="grid-row:{row};grid-column:3;display:flex;gap:8px">{arrow}{arrow.join(boxes)}{arrow}{label}</div>'
    whole = box("io", t("Whole conversation", "대화 전체"), t("last six turns", "최근 6턴"))
    embed_text = box("emb", t("Embed the text", "텍스트 임베딩"), t("the raw text is the query", "원문이 곧 질의"))
    nearest = box("io", t("Nearest sticker", "가장 가까운 스티커"))
    ten = box("io", t("Ten nearest", "가까운 10개"), t("with their annotations", "주석과 함께"))
    select = box("slm", t("SLM selects one", "SLM이 하나 선택"), t("and states a reason", "이유도 출력"))
    name = lambda number, method: f'<span class="dim">{number}</span> {t(*METHODS[method]).replace(" (additional)", "").replace(" (추가 조건)", "")}'
    rule = lambda row: f'<div style="grid-row:{row};grid-column:1/4;border-top:1px solid #e7e7e7"></div>'
    grid = (
        '<div style="display:grid;grid-template-columns:1fr 124px 1.12fr;gap:9px 8px">'
        + lane(1, box("io", t("Reply only", "답장만"), t("my last message", "내 마지막 메시지")), embed_text)
        + out(1, name("②", "reply"), nearest)
        + rule(2)
        + lane("3/5", whole, embed_text)
        + out(3, name("③", "context"), nearest)
        + out(4, name("＋", "pick"), ten, select)
        + rule(5)
        + lane("6/8", whole, box("slm", t("SLM writes a record", "SLM이 레코드 작성"), t("of a sticker that would fit", "어울릴 스티커를 가정해")),
               box("emb", t("Embed the record", "레코드 임베딩"), t("serialized like the catalog", "카탈로그와 같은 직렬화")))
        + out(6, name("④", "generated"), nearest)
        + out(7, name("⑤", "selected"), ten, select)
        + f'<div style="grid-row:1/8;grid-column:2;display:flex;flex-direction:column;justify-content:center;text-align:center;border-radius:10px;'
          f'background:#eaf2fd;box-shadow:inset 0 0 0 1.5px #257de0;padding:10px"><div style="font-weight:700;font-size:15px;line-height:1.3">'
          f'{t("Shared record index", "공유 레코드 색인")}</div><div style="font-size:13px;color:#555;margin-top:4px">'
          f'{t(f"{len(records):,} stickers,<br>one vector each", f"스티커 {len(records):,}개,<br>스티커당 벡터 1개")}</div></div>'
        + "</div>")
    legend = (f'<div class="dim" style="font-size:14px;margin-top:16px"><span class="swatch" style="background:#f47230"></span>'
              f'{t("SLM step (Qwen3.5-4B)", "SLM 단계 (Qwen3.5-4B)")}<span class="swatch" style="background:#257de0"></span>'
              f'{t("embedding step (BGE-M3, mE5-large or Qwen3-Emb-0.6B; one index per embedder)", "임베딩 단계 (BGE-M3, mE5-large, Qwen3-Emb-0.6B 중 하나; 임베더마다 색인 하나)")}'
              f'<div style="margin-top:6px">{t("① Random draws a sticker from the same catalog with a fixed seed and calls no model. ④ and ⑤ share one generated record and its ten candidates; ③ and ＋ share theirs. ＋ is the demo&#39;s second workflow, reported as an additional condition.", "① 무작위는 같은 카탈로그에서 고정 시드로 스티커를 뽑으며 모델을 호출하지 않는다. ④와 ⑤는 생성 레코드 하나와 그 후보 10개를, ③과 ＋는 같은 후보를 공유한다. ＋는 데모의 두 번째 워크플로로, 추가 조건으로 보고한다.")}</div></div>')
    return f'<div class="card">{grid}{legend}</div>'


# ---- Figure 6: how much the three embedders' results overlap ----

def overlap(first, second):
    """Mean share of one system's retrieved stickers that the other also returned."""
    return statistics.mean(len(set(first[key]) & set(second[key])) / len(first[key]) for key in first)


def embedding_agreement(d):
    search, cases = d["search"], d["runs"]["dev-cases"]
    saved = collections.defaultdict(dict)
    for row in search:
        saved[row["model"], row["condition"]][row["query"]["id"]] = [top["id"] for top in row["top"]]
    demo = collections.defaultdict(dict)
    for name, rows in cases.items():
        for row in rows:
            if row["round"] == 1:
                demo[name, row["mode"]][row["case"]] = [candidate["id"] for candidate in row["candidates"]]
    groups = [(t("Reply → examples", "답장 → 예시"), t("stage 1, top 5", "1단계, 상위 5"), saved, "A"),
              (t("Dialogue → examples", "대화 → 예시"), t("stage 1, top 5", "1단계, 상위 5"), saved, "B"),
              (t("Dialogue → reaction", "대화 → 반응"), t("stage 1, top 5", "1단계, 상위 5"), saved, "C"),
              (t("Generated record → record", "생성 레코드 → 레코드"), t("workflow 1, top 5", "워크플로 1, 상위 5"), demo, "features"),
              (t("Dialogue → record", "대화 → 레코드"), t("workflow 2, top 10", "워크플로 2, 상위 10"), demo, "pick")]
    values = [[overlap(source[a, key], source[b, key]) for a, b in PAIRS] for _, _, source, key in groups if (PAIRS[0][0], key) in source and (PAIRS[0][1], key) in source and (PAIRS[1][1], key) in source]
    groups = groups[:len(values)]
    ceiling = max(0.2, -(-max(max(row) for row in values) // 0.1) * 0.1)        # next 10% step
    height = 250
    ticks = "".join(f'<div style="position:absolute;left:0;right:0;bottom:{step / ceiling * height}px;border-top:1px solid {"#c2c2c2" if step == 0 else "#e7e7e7"}">'
                    f'<span style="position:absolute;left:-44px;top:-10px;width:36px;text-align:right;font-size:13px;color:#666">{step:.0%}</span></div>'
                    for step in [i / 10 for i in range(round(ceiling * 10) + 1)])
    columns = "".join(
        '<div style="flex:1;display:flex;flex-direction:column;align-items:center">'
        f'<div style="height:{height}px;display:flex;align-items:flex-end;gap:2px">'
        + "".join(f'<div style="width:24px;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%">'
                  f'<div style="font-size:12.5px;margin-bottom:2px">{value:.0%}</div>'
                  f'<div style="width:24px;height:{max(value / ceiling * height, 1):.0f}px;background:{color};border-radius:4px 4px 0 0"></div></div>'
                  for value, color in zip(row, SERIES))
        + f'</div><div style="font-size:14px;font-weight:600;margin-top:8px;text-align:center">{label}</div>'
          f'<div class="dim" style="font-size:13px;text-align:center">{note}</div></div>'
        for (label, note, _, _), row in zip(groups, values))
    legend = "".join(f'<span class="swatch" style="background:{color}"></span>{EMBEDDERS[a]} ↔ {EMBEDDERS[b]}' for (a, b), color in zip(PAIRS, SERIES))
    return (f'<div class="card"><h2>{t("Share of retrieved stickers that two embedders have in common", "두 임베더가 공통으로 검색한 스티커의 비율")}</h2>'
            f'<div class="dim" style="font-size:14px;margin-bottom:18px">{legend}</div>'
            f'<div style="position:relative;margin-left:48px"><div style="position:absolute;left:0;right:0;top:0;height:{height}px">{ticks}</div>'
            f'<div style="position:relative;display:flex">{columns}</div></div>'
            f'<div class="dim" style="font-size:13.5px;margin-top:14px">'
            + t("Query → document representation. Stage 1: mean over 20 chat queries. Workflows: mean over nine development conversations. "
                "Agreement between models is not relevance.",
                "질의 → 문서 표현. 1단계는 대화 질의 20개, 워크플로는 개발용 대화 9개의 평균이다. 모델 간 일치는 적합성을 뜻하지 않는다.")
            + "</div></div>")


# ---- Figure 7: what each workflow returned for the nine development conversations ----

def dev_cases(d):
    records, cases, names = d["records"], d["runs"]["dev-cases"], list(EMBEDDERS)
    first = {name: {(row["case"], row["mode"]): row for row in rows if row["round"] == 1} for name, rows in cases.items()}
    cell = "padding:8px 6px;border-top:1px solid #e7e7e7;vertical-align:top"
    head = (f'<tr><th></th><th colspan="{len(names)}" style="font-size:14.5px;padding-bottom:2px">{t("Workflow 1: nearest sticker to the generated record", "워크플로 1: 생성 레코드와 가장 가까운 스티커")}</th>'
            f'<th style="width:14px"></th><th colspan="{len(names)}" style="font-size:14.5px;padding-bottom:2px">{t("Workflow 2: sticker the SLM selected (rank among ten)", "워크플로 2: SLM이 고른 스티커 (10개 중 순위)")}</th></tr>'
            f'<tr><th style="text-align:left;font-size:13px;color:#666;font-weight:400">{t("Conversation (the last line is mine)", "대화 (마지막 줄이 나)")}</th>'
            + "".join("".join(f'<th style="font-size:13px;color:#666;font-weight:400;padding-bottom:6px">{EMBEDDERS[name]}</th>' for name in names) + filler
                      for filler in ("<th></th>", "")) + "</tr>")
    body = ""
    for number, entry in enumerate(d["cases"]["dev-cases"], 1):
        case = entry["id"]
        lines = "".join(f'<div style="{"font-weight:700" if turn["who"] == "나" else "color:#555"};font-size:14px;line-height:1.35">'
                        f'{esc(turn["text"])}{f" <span style=font-weight:400;color:#888>· {esc(english)}</span>" if LANG == "en" else ""}</div>'
                        for turn, english in zip(entry["turns"], entry["turns_en"]))
        cells = ""
        for mode in ("features", "pick"):
            for name in names:
                row = first[name][case, mode]
                rank = [candidate["id"] for candidate in row["candidates"]].index(row["sticker"]["id"]) + 1
                cells += (f'<td style="{cell};text-align:center"><div style="display:inline-block">{thumb(records[row["sticker"]["id"]], 76)}</div>'
                          + (f'<div class="dim" style="font-size:12.5px">#{rank}</div>' if mode == "pick" else "") + "</td>")
            cells += f'<td style="{cell}"></td>' if mode == "features" else ""
        body += f'<tr><td style="{cell}"><span class="dim" style="font-size:13px">{number}</span>{lines}</td>{cells}</tr>'
    return f'<div class="card"><table style="border-collapse:collapse;width:100%">{head}{body}</table></div>'


# ---- Figure 8: response time of each request ----

def latency(d):
    cases, names = d["runs"]["dev-cases"], list(EMBEDDERS)
    totals = {(name, mode): sorted(row["ms"]["total"] / 1000 for row in cases[name] if row["mode"] == mode and "error" not in row)
              for name in names for mode in ("features", "pick")}
    limit = -(-max(max(values) for values in totals.values()) // 0.5) * 0.5
    track = 760
    axis = "".join(f'<div style="position:absolute;left:{step / limit * track}px;top:0;bottom:0;border-left:1px solid {"#c2c2c2" if step == 0 else "#e7e7e7"}">'
                   f'<span style="position:absolute;bottom:-22px;left:-20px;width:40px;text-align:center;font-size:13px;color:#666">{step:g}</span></div>'
                   for step in [i * 0.5 for i in range(int(limit / 0.5) + 1)])
    blocks = ""
    for mode, title in (("features", t("Workflow 1 (features)", "워크플로 1 (features)")), ("pick", t("Workflow 2 (pick)", "워크플로 2 (pick)"))):
        rows = ""
        for name in names:
            values = totals[name, mode]
            median = statistics.median(values)
            dots = "".join(f'<div style="position:absolute;left:{value / limit * track - 6:.1f}px;top:8px;width:12px;height:12px;border-radius:50%;'
                           f'background:{SERIES[0]};opacity:.55;box-shadow:0 0 0 2px #fff"></div>' for value in values)
            rows += (f'<div style="display:flex;align-items:center;height:28px"><div style="width:150px;font-size:14px">{EMBEDDERS[name]}</div>'
                     f'<div style="position:relative;width:{track}px;height:28px">{dots}'
                     f'<div style="position:absolute;left:{median / limit * track - 1:.1f}px;top:2px;width:2px;height:24px;background:#191919"></div></div>'
                     f'<div style="font-size:14px;padding-left:14px;white-space:nowrap">{t("median", "중앙값")} {median:.2f} s</div></div>')
        blocks += f'<div style="font-weight:700;font-size:14.5px;margin:{0 if mode == "features" else 14}px 0 4px">{title}</div>{rows}'
    count = len(next(iter(totals.values())))
    return (f'<div class="card"><h2>{t("End-to-end response time per request", "요청별 전체 응답 시간")}</h2>'
            f'<div style="position:relative;padding-bottom:6px"><div style="position:absolute;left:150px;width:{track}px;top:0;bottom:0">{axis}</div>'
            f'<div style="position:relative">{blocks}</div></div>'
            f'<div class="dim" style="font-size:13.5px;margin-top:30px;margin-left:150px">'
            + t(f"seconds · each dot is one request ({count} per row: nine conversations × three rounds), the bar is the median · "
                "Qwen3.5-4B Q8_0 on one RTX A6000, requests sent one at a time",
                f"초 · 점 하나가 요청 한 건(행마다 {count}건: 대화 9개 × 3회), 세로 막대는 중앙값 · "
                "RTX A6000 한 장에서 Qwen3.5-4B Q8_0, 요청은 한 번에 하나씩")
            + "</div></div>")


# ---- Figures 9-14: the final comparison (experiments/results/chat/final-results.json) ----

METHODS = {"random": ("Random", "무작위"), "reply": ("Reply-only embedding", "답장만 임베딩"),
           "context": ("Context-aware embedding", "대화 맥락 임베딩"), "generated": ("Generated query + embedding", "생성 질의 + 임베딩"),
           "selected": ("Generated query + embedding + SLM selection", "생성 질의 + 임베딩 + SLM 선택"),
           "pick": ("Context-aware embedding + SLM selection (additional)", "대화 맥락 임베딩 + SLM 선택 (추가 조건)")}
RATING = [("good", "Good", "#257de0", "#fff"), ("neutral", "Neutral", "#d5d5d0", "#191919"), ("bad", "Bad", "#f47230", "#fff"),
          ("no_output", "No output", "#8a8a85", "#fff")]                 # blue/orange validated as a pair; gray is the midpoint
SETS = {"kakao": ("Context-sensitive Kakao sample", "맥락 의존 카카오 표본"), "test": ("Constructed conversations", "구성한 대화")}


def judged(d, name):
    """The set's results with both judges' labels pooled (or the only judge's)."""
    judges = d["results"]["sets"][name]["judges"]
    return judges.get("pooled") or next(iter(judges.values()))


def judges_note(d):
    count = len(d["results"]["sets"]["test"]["judges"]) - 1 or 1
    return t(f"{count} model judges, labels pooled" if count > 1 else "one model judge", f"모델 판정자 {count}명의 라벨을 합침" if count > 1 else "모델 판정자 1명")


def legend(items):
    return '<div class="dim" style="font-size:14px;margin-bottom:14px">' + "".join(
        f'<span style="white-space:nowrap;margin-right:14px"><span class="swatch" style="background:{color}"></span>{label}</span> ' for label, color in items) + "</div>"


def stacked(row, height=26):
    """One 100% bar of a summary's Good / Neutral / Bad (/ No output) counts."""
    rated = row["n"] - row["unassessed"]
    return '<div style="flex:1;display:flex;gap:2px">' + "".join(
        f'<div style="flex:{row[key]};min-width:0;background:{color};color:{ink};height:{height}px;line-height:{height}px;text-align:center;'
        f'font-size:13px;font-weight:600;border-radius:3px;overflow:hidden">{f"{row[key] / rated:.0%}" if row[key] / rated >= .07 else ""}</div>'
        for key, _, color, ink in RATING if row[key]) + "</div>"


def final_ratings(d):
    def card(name):
        found, sizes = judged(d, name)["methods"], d["results"]["sets"][name]["subsets"]
        detail = (t(f"{sizes['all']} conversations: {sizes['strong']} strong, {sizes['weak']} weak", f"대화 {sizes['all']}개: strong {sizes['strong']}개, weak {sizes['weak']}개")
                  if name == "kakao" else
                  t(f"{sizes['all']} conversations: {sizes['paired'] // 2} contrast pairs, {sizes['single']} singles", f"대화 {sizes['all']}개: 대조 쌍 {sizes['paired'] // 2}개, 단독 {sizes['single']}개"))
        rows = (f'<div style="display:flex;font-size:13px;color:#666"><div style="width:372px"></div><div style="flex:1">{t("share of ratings", "평가 비율")}</div>'
                f'<div style="width:236px;padding-left:14px;white-space:nowrap">{t("Good rate [95% interval] · mean", "Good 비율 [95% 구간] · 평균 평점")}</div></div>')
        for method, names in METHODS.items():
            row = found[method]["all"]
            low, high = row["ci95"]["good_rate"]
            mean = f'{row["mean"]:+.2f}'.replace("-", "−")
            rows += (f'<div style="display:flex;align-items:center;margin:7px 0"><div style="width:372px;font-size:14.5px;padding-right:12px;line-height:1.3">{t(*names)}</div>'
                     f'{stacked(row)}<div style="width:236px;padding-left:14px;font-size:14px;font-variant-numeric:tabular-nums;white-space:nowrap">'
                     f'{row["good_rate"]:.0%} <span class="dim">[{low:.0%}–{high:.0%}]</span> · {mean}</div></div>')
        return f'<div class="card" style="margin-bottom:16px"><h2>{t(*SETS[name])} <span class="dim" style="font-weight:400">· {detail}</span></h2>{rows}</div>'
    note = (f'<div class="dim" style="font-size:13.5px">'
            + t(f"Each method returns one sticker per conversation. Embedding methods pool the three embedders; Random uses {d['results']['random_draws']} seeded draws. "
                f"Ratings are model judgments of the sticker image ({judges_note(d)}), not human ratings. Interval: bootstrap over conversations.",
                f"각 방법은 대화마다 스티커 하나를 낸다. 임베딩 방법은 임베더 세 종을 합쳤고, 무작위는 시드 고정 추출 {d['results']['random_draws']}회다. "
                f"평점은 스티커 이미지를 본 모델 판정({judges_note(d)})이며 사람의 평가가 아니다. 구간은 대화 단위 부트스트랩이다.") + "</div>")
    return legend([(t(en, {"Good": "Good(적합)", "Neutral": "Neutral(중립)", "Bad": "Bad(부적합)", "No output": "출력 실패"}[en]), color) for _, en, color, _ in RATING]) + card("kakao") + card("test") + note


def by_embedder(d):
    track = 520
    def card(name):
        found = judged(d, name)
        base = found["methods"]["random"]["all"]["good_rate"]
        rates = {(method, embedder): found["systems"][f"{method}:{embedder}"]["all"]["good_rate"] for method in list(METHODS)[1:] for embedder in EMBEDDERS}
        limit = max(0.3, -(-max([base, *rates.values()]) // 0.1) * 0.1)
        axis = "".join(f'<div style="position:absolute;left:{step / limit * track}px;top:0;bottom:0;border-left:1px solid {"#c2c2c2" if step == 0 else "#e7e7e7"}">'
                       f'<span style="position:absolute;bottom:-22px;left:-20px;width:40px;text-align:center;font-size:13px;color:#666">{step:.0%}</span></div>'
                       for step in [i / 10 for i in range(round(limit * 10) + 1)])
        axis += (f'<div style="position:absolute;left:{base / limit * track}px;top:-18px;bottom:0;border-left:2px dashed #888">'
                 f'<span style="position:absolute;top:-4px;left:6px;font-size:13px;color:#555;white-space:nowrap">{t("Random", "무작위")} {base:.0%}</span></div>')
        rows = ""
        for method in list(METHODS)[1:]:
            dots = "".join(f'<div style="position:absolute;left:{rates[method, embedder] / limit * track - 7:.1f}px;top:8px;width:14px;height:14px;border-radius:50%;'
                           f'background:{color};box-shadow:0 0 0 2px #fff"></div>' for embedder, color in zip(EMBEDDERS, SERIES))
            values = "".join(f'<span class="swatch" style="background:{color};margin-left:10px"></span>{rates[method, embedder]:.0%}' for embedder, color in zip(EMBEDDERS, SERIES))
            rows += (f'<div style="display:flex;align-items:center;height:30px"><div style="width:340px;font-size:14.5px;padding-right:12px;line-height:1.2">{t(*METHODS[method])}</div>'
                     f'<div style="position:relative;width:{track}px;height:30px">{dots}</div>'
                     f'<div style="font-size:13.5px;padding-left:10px;white-space:nowrap;font-variant-numeric:tabular-nums">{values}</div></div>')
        return (f'<div class="card" style="margin-bottom:16px"><h2>{t(*SETS[name])} <span class="dim" style="font-weight:400">· {t("Good rate", "Good 비율")}, '
                f'n = {d["results"]["sets"][name]["cases"]} {t("conversations per dot", "(점 하나당 대화 수)")}</span></h2>'
                f'<div style="position:relative;padding:18px 0 6px"><div style="position:absolute;left:340px;width:{track}px;top:18px;bottom:6px">{axis}</div>'
                f'<div style="position:relative">{rows}</div></div><div style="height:22px"></div></div>')
    return (legend([(label, color) for label, color in zip(EMBEDDERS.values(), SERIES)]) + card("kakao") + card("test")
            + f'<div class="dim" style="font-size:13.5px">{t("Model-judged", "모델 판정")} ({judges_note(d)}). '
            + t("With this many conversations a difference of a few points between two dots is within sampling noise.",
                "대화 수가 이 정도일 때 두 점 사이의 몇 퍼센트포인트 차이는 표본 오차 범위 안이다.") + "</div>")


def context_effect(d):
    width = 160
    def bars(row_sets):
        return "".join(f'<div style="display:flex;align-items:center;height:17px"><div style="width:{max(row["good_rate"] * width, 1):.0f}px;height:12px;background:{color};'
                       f'border-radius:0 4px 4px 0"></div><div style="padding-left:6px;font-size:13px;font-variant-numeric:tabular-nums">{row["good_rate"]:.0%}</div></div>'
                       for row, color in row_sets)
    def card(name, title, subsets, extra=None):
        found, sizes = judged(d, name), d["results"]["sets"][name]["subsets"]
        rows = ""
        for method in METHODS:
            rows += (f'<div style="display:flex;align-items:center;margin:6px 0"><div style="flex:none;width:200px;font-size:14px;padding-right:10px;line-height:1.25">{t(*METHODS[method]).replace(" (additional)", "*").replace(" (추가 조건)", "*")}</div>'
                     f'<div style="flex:none;width:{width + 50}px">{bars([(found["methods"][method][subset], color) for (subset, _), color in zip(subsets, (SERIES[0], SERIES[2]))])}</div>'
                     + (extra(found, method) if extra else "") + "</div>")
        key = legend([(f"{label} (n = {sizes[subset]})", color) for (subset, label), color in zip(subsets, (SERIES[0], SERIES[2]))])
        return f'<div class="card"><h2>{title}</h2>{key}{rows}</div>'
    def pair_text(found, method):
        if method == "random":
            return ""
        systems = [f"{method}:{embedder}" for embedder in EMBEDDERS]
        total = d["results"]["sets"]["test"]["pairs"] * len(systems)
        return (f'<div style="font-size:13px;line-height:1.35;padding-left:6px;white-space:nowrap">{t("both Good", "둘 다 Good")} {sum(found["pairs_both_good"][s] for s in systems)}/{total}<br>'
                f'<span class="dim">{t("same sticker", "같은 스티커")} {sum(d["results"]["sets"]["test"]["pairs_same_sticker"][s] for s in systems)}/{total}</span></div>')
    return ('<div class="row">'
            + card("kakao", t("Kakao sample: Good rate by screening label", "카카오 표본: 선별 라벨별 Good 비율"),
                   [("strong", t("strong: reply alone misleads", "strong: 답장만 보면 틀림")), ("weak", t("weak: context refines", "weak: 맥락이 구체화"))])
            + card("test", t("Constructed set: Good rate, and the 16 contrast pairs", "구성한 대화: Good 비율과 대조 쌍 16개"),
                   [("paired", t("contrast pairs", "대조 쌍")), ("single", t("singles", "단독"))], pair_text)
            + "</div>" + f'<div class="dim" style="font-size:13.5px;margin-top:12px">'
            + t(f"A contrast pair is the same final reply after two contexts that call for opposite reactions. \"Both Good\": pairs (× three embedders) whose two stickers were both rated Good by every judge; "
                f"\"same sticker\": pairs that received one sticker for both contexts. * additional condition. Model-judged ({judges_note(d)}).",
                f"대조 쌍은 같은 마지막 답장을 서로 반대의 반응이 필요한 두 맥락 뒤에 둔 것이다. \"둘 다 Good\"은 두 스티커 모두 모든 판정자가 Good으로 본 쌍(× 임베더 3종), "
                f"\"같은 스티커\"는 두 맥락에 같은 스티커가 나온 쌍의 수다. * 추가 조건. 모델 판정({judges_note(d)}).") + "</div>")


def selection(d):
    outcomes = [("kept nearest", t("kept nearest", "1순위 유지"), "#d5d5d0", "#191919"), ("better", t("changed, rated higher", "변경, 평점 상승"), SERIES[0], "#fff"),
                ("same rating", t("changed, same rating", "변경, 평점 동일"), "#a9c8ee", "#191919"), ("worse", t("changed, rated lower", "변경, 평점 하락"), SERIES[1], "#fff"),
                ("no output", t("no output", "출력 실패"), "#8a8a85", "#fff")]
    counts = {embedder: collections.Counter() for embedder in EMBEDDERS}
    ten = collections.Counter()
    for name in SETS:
        found = judged(d, name)
        for embedder in EMBEDDERS:
            counts[embedder].update(found["selection"][embedder])
        ten.update({key: value for key, value in found["top_ten"].items() if isinstance(value, int)})
    rows = ""
    for embedder in EMBEDDERS:
        total = sum(counts[embedder].values())
        rows += (f'<div style="display:flex;align-items:center;margin:7px 0"><div style="width:130px;font-size:14.5px">{EMBEDDERS[embedder]}</div><div style="flex:1;display:flex;gap:2px">'
                 + "".join(f'<div style="flex:{counts[embedder][key]};min-width:0;background:{color};color:{ink};height:26px;line-height:26px;text-align:center;font-size:13px;'
                           f'font-weight:600;border-radius:3px;overflow:hidden">{counts[embedder][key] if counts[embedder][key] / total >= .05 else ""}</div>'
                           for key, _, color, ink in outcomes if counts[embedder][key]) + "</div></div>")
    left = (f'<div class="card" style="flex:1.25"><h2>{t("What SLM selection did to the generated-query result", "SLM 선택이 생성 질의 결과를 어떻게 바꿨는가")}</h2>'
            + legend([(label, color) for key, label, color, _ in outcomes if any(counts[embedder][key] for embedder in EMBEDDERS)]) + rows
            + f'<div class="dim" style="font-size:13.5px;margin-top:10px">{t(f"Conversations (both sets, {sum(counts[TOP].values())} per embedder).", f"대화 수 (두 표본 합계, 임베더당 {sum(counts[TOP].values())}개).")}</div></div>')
    bars = "".join(
        f'<div style="margin:9px 0"><div style="font-size:14px">{label}</div><div style="display:flex;align-items:center"><div style="width:{ten[key] / ten["cases"] * 300:.0f}px;height:14px;'
        f'background:{color};border-radius:0 4px 4px 0"></div><div style="padding-left:8px;font-size:14px;font-variant-numeric:tabular-nums">{ten[key]}/{ten["cases"]} ({ten[key] / ten["cases"]:.0%})</div></div></div>'
        for key, label, color in (("with_a_good_sticker", t("a Good sticker among the ten candidates", "후보 10개 안에 Good 스티커가 있음"), "#8a8a85"),
                                  ("nearest_is_good", t("the nearest candidate is Good", "1순위 후보가 Good"), SERIES[0]),
                                  ("selected_is_good", t("the SLM-selected candidate is Good", "SLM이 고른 후보가 Good"), SERIES[0])))
    right = (f'<div class="card"><h2>{t(f"Was a suitable sticker available? ({EMBEDDERS[TOP]})", f"적합한 스티커가 후보에 있었는가? ({EMBEDDERS[TOP]})")}</h2>{bars}'
             f'<div class="dim" style="font-size:13.5px;margin-top:10px">{t("All ten candidates were rated; Good means every judge said Good.", "후보 10개를 모두 평가했고, Good은 모든 판정자가 Good으로 본 경우다.")}</div></div>')
    return f'<div class="row">{left}{right}</div>'


def method_latency(d):
    timing, track = d["results"]["timing"]["ms"], 620
    limit = -(-max(timing[f"{method}:all"]["p95_ms"] for method in list(METHODS)[1:]) // 1000)
    axis = "".join(f'<div style="position:absolute;left:{step / limit * track}px;top:0;bottom:0;border-left:1px solid {"#c2c2c2" if step == 0 else "#e7e7e7"}">'
                   f'<span style="position:absolute;bottom:-22px;left:-20px;width:40px;text-align:center;font-size:13px;color:#666">{step}</span></div>' for step in range(int(limit) + 1))
    rows = ""
    for method in list(METHODS)[1:]:
        row = timing[f"{method}:all"]
        rows += (f'<div style="display:flex;align-items:center;height:32px"><div style="width:340px;font-size:14.5px;padding-right:12px;line-height:1.2">{t(*METHODS[method])}</div>'
                 f'<div style="position:relative;width:{track}px;height:32px"><div style="position:absolute;left:0;top:9px;height:14px;width:{max(row["median_ms"] / 1000 / limit * track, 2):.1f}px;'
                 f'background:{SERIES[0]};border-radius:0 4px 4px 0"></div><div style="position:absolute;left:{row["p95_ms"] / 1000 / limit * track - 1:.1f}px;top:5px;width:2px;height:22px;background:#191919"></div>'
                 f'<div style="position:absolute;left:{row["p95_ms"] / 1000 / limit * track + 8:.1f}px;top:5px;font-size:13.5px;white-space:nowrap;font-variant-numeric:tabular-nums">'
                 f'{row["median_ms"] / 1000:.2f} s <span class="dim">(p95 {row["p95_ms"] / 1000:.2f})</span></div></div></div>')
    count, done = timing["reply:all"]["n"], timing["generated:all"]["n"]
    return (f'<div class="card"><h2>{t("End-to-end time per recommendation", "추천 한 건의 전체 소요 시간")}</h2>'
            f'<div style="position:relative;padding-bottom:6px"><div style="position:absolute;left:340px;width:{track}px;top:0;bottom:6px">{axis}</div><div style="position:relative">{rows}</div></div>'
            f'<div class="dim" style="font-size:13.5px;margin-top:30px">'
            + t(f"seconds · bar: median, tick: 95th percentile, over {count} requests per method (88 conversations × three embedders; {done} for the two generated-query methods, whose failed requests have no time) · server-side, requests sent one at a time · "
                "Qwen3.5-4B Q8_0 and the embedder on one RTX A6000. Random needs no model call.",
                f"초 · 막대는 중앙값, 세로선은 95백분위수, 방법당 요청 {count}건(대화 88개 × 임베더 3종; 생성 질의를 쓰는 두 방법은 출력 실패를 뺀 {done}건) · 서버 측 시간, 요청은 한 번에 하나씩 · "
                "RTX A6000 한 장에서 Qwen3.5-4B Q8_0과 임베더 실행. 무작위는 모델 호출이 없다.") + "</div></div>")


EXAMPLE_PAIRS = ["P10", "P06", "P01"]   # one pair where the generated-query methods fit both contexts, one where reply-only does, one where selection fails
TOP = "bge-m3"


def examples(d):
    records, cases = d["records"], {case["id"]: case for case in d["cases"]["test-cases"]}
    labels = judged(d, "test")["per_case"]
    answers = {(row["case"], row["mode"]): row for row in d["runs"]["test-cases"][TOP]}
    columns = [("reply", "reply", 0), ("context", "context", 0), ("generated", "generate", 0), ("selected", "generate", None)]
    tone = {"good": ("#257de0", "#fff"), "neutral": ("#d5d5d0", "#191919"), "bad": ("#f47230", "#fff")}
    cell = "padding:10px 6px;border-top:1px solid #e7e7e7;vertical-align:top"
    head = (f'<tr><th style="text-align:left;font-size:13px;color:#666;font-weight:400">{t("Conversation (the last line is the reply)", "대화 (마지막 줄이 답장)")}</th>'
            + "".join(f'<th style="font-size:13px;font-weight:600;padding-bottom:6px;width:150px;line-height:1.25">{t(*METHODS[method]).replace(" + embedding", "").replace(" + 임베딩", "")}</th>' for method, _, _ in columns) + "</tr>")
    body = ""
    for pair in EXAMPLE_PAIRS:
        for case in (case for case in cases.values() if case["pair"] == pair):
            lines = "".join(f'<div style="{"font-weight:700" if index == len(case["turns"]) - 1 else "color:#555"};font-size:14px;line-height:1.35">'
                            f'{t("Other" if turn["who"] == "상대" else "Me", turn["who"])}: {esc(turn["text"])}{f"<small>{esc(english)}</small>" if LANG == "en" else ""}</div>'
                            for index, (turn, english) in enumerate(zip(case["turns"], case["turns_en"])))
            cells = ""
            for method, mode, rank in columns:
                row = answers[case["id"], mode]
                if "error" in row:
                    cells += f'<td style="{cell};text-align:center" class="dim">{t("no output", "출력 실패")}</td>'
                    continue
                sticker = row["candidates"][rank]["id"] if rank is not None else row["sticker"]["id"]
                badges = "".join(f'<span style="display:inline-block;border-radius:999px;padding:0 8px;margin:4px 2px 0;font-size:12.5px;font-weight:600;'
                                 f'background:{tone[label][0]};color:{tone[label][1]}">{label.capitalize()}</span>' for label in labels[case["id"]][f"{method}:{TOP}"].split("/"))
                cells += f'<td style="{cell};text-align:center"><div style="display:inline-block">{thumb(records[sticker], 96)}</div><div>{badges}</div></td>'
            body += f'<tr><td style="{cell}"><span class="dim" style="display:block;font-size:13px;line-height:1.35;margin-bottom:3px">{case["id"]} · {esc(t(case["intended_en"], case["intended"]))}</span>{lines}</td>{cells}</tr>'
    return (f'<div class="card"><table style="border-collapse:collapse;width:100%">{head}{body}</table></div>'
            f'<div class="dim" style="font-size:13.5px;margin-top:12px">'
            + t(f"Embedder: {EMBEDDERS[TOP]}. First frame of each sticker. Badges: one label per model judge. The line after the id is the reaction the conversation's author intended; judges did not see it.",
                f"임베더: {EMBEDDERS[TOP]}. 스티커의 첫 프레임. 배지는 모델 판정자별 라벨이다. id 뒤의 문장은 대화 작성자가 의도한 반응이며 판정자에게는 보여 주지 않았다.") + "</div>")


FIGURES = {"fig1-same-message": same_message, "fig2-progression": progression, "fig3-dataset": dataset, "fig4-record": record,
           "fig5-workflows": workflows, "fig6-embedding-agreement": embedding_agreement, "fig7-dev-cases": dev_cases,
           "fig8-latency": latency, "fig9-final-ratings": final_ratings, "fig10-by-embedder": by_embedder,
           "fig11-context": context_effect, "fig12-selection": selection, "fig13-method-latency": method_latency,
           "fig14-examples": examples}

if __name__ == "__main__":
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    data = load()
    for LANG in ("en", "ko"):
        for name, draw in FIGURES.items():
            if wanted in name:
                render(name, draw(data))
