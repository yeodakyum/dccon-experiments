"""Drive the real demo page (experiments/chat/index.html) with saved responses and screenshot every state.

The backend is replaced by the recorded BGE-M3 results in experiments/results/chat/dev-cases-bge-m3.jsonl
(round 1): /api/recommend resolves when the card's own loading timer reaches the recorded latency.
Sticker images load from the local crawl instead of the public bucket.
Output: build/demo/NNN.png (3x) and build/demo/shots.json (shot list with element boxes).
"""
import json
import mimetypes
import os
import re
import shutil

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
INDEX = os.path.join(REPO, "experiments", "chat", "index.html")
RESULTS = os.path.join(REPO, "experiments", "results", "chat", "dev-cases-bge-m3.jsonl")
IMAGES = os.path.join(REPO, "data", "week", "images")
OUT = os.path.join(HERE, "build", "demo")
VIEW = dict(width=960, height=860)
DSF = 3
TYPE_GAP = 0.11  # seconds per typed syllable in the video

CASES = {
    "company-dinner": [("상대", "오늘 회식 3차까지 간대"), ("나", "살려줘")],
    "praise-after-boasting": [("상대", "나 또 1등함"), ("상대", "이번에도 공부 하나도 안 했는데"), ("나", "와 대단하다")],
}

BOXES = {
    "controls": ".controls", "use1": "label:has(#use-features)", "use2": "label:has(#use-pick)", "reset": "#reset",
    "info": "#info", "log": "#log", "composer": "#composer", "who": ".who",
    "results": ".results", "cardF": ".card.features", "cardP": ".card.pick",
    "heroF": ".card.features .hero", "leadF": ".card.features .slm", "candsF": ".card.features .cands",
    "heroP": ".card.pick .hero", "slmP": ".card.pick .slm", "chosenP": ".card.pick .cands .chosen", "candsP": ".card.pick .cands",
}

STUB = """
(() => {
  const realFetch = window.fetch.bind(window);
  const json = (o) => new Response(JSON.stringify(o), { headers: { "Content-Type": "application/json" } });
  window.__pending = {};
  window.fetch = (url, opts) => {
    if (url === "/api/info") return Promise.resolve(json(window.__INFO));
    if (url === "/api/recommend") {
      const body = JSON.parse(opts.body);
      const data = window.__RESP[window.__case + "|" + body.mode];
      return new Promise((resolve) => { window.__pending[body.mode] = () => resolve(json(data)); });
    }
    return realFetch(url, opts);
  };
})();
"""

BOX_JS = """(sels) => {
  const out = {};
  for (const [k, sel] of Object.entries(sels)) {
    const e = document.querySelector(sel);
    if (!e) continue;
    const r = e.getBoundingClientRect();
    if (r.width && r.height) out[k] = [r.x, r.y, r.width, r.height];
  }
  out.rows = [...document.querySelectorAll('#log .row')].map((e) => { const r = e.firstElementChild.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; });
  return out;
}"""


def load_responses():
    resp = {}
    for line in open(RESULTS):
        r = json.loads(line)
        if r["round"] == 1 and r["case"] in CASES:
            resp[f"{r['case']}|{r['mode']}"] = r
    return resp


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    resp = load_responses()
    info = dict(slm=resp["company-dinner|features"]["server"]["slm"], embedder="bge-m3", stickers=6504)
    shots = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        ctx = browser.new_context(viewport=VIEW, device_scale_factor=DSF, color_scheme="light", reduced_motion="reduce")
        ctx.add_init_script(f"window.__RESP = {json.dumps(resp, ensure_ascii=False)}; window.__INFO = {json.dumps(info)};" + STUB)

        def image_route(route):
            rel = route.request.url.split("/images/", 1)[1].split("?")[0]
            path = os.path.join(IMAGES, rel)
            route.fulfill(path=path, content_type=mimetypes.guess_type(path)[0] or "application/octet-stream")

        ctx.route("http://demo.local/", lambda r: r.fulfill(path=INDEX, content_type="text/html; charset=utf-8"))
        ctx.route(re.compile(r"https://pub-[^/]+\.r2\.dev/.*"), image_route)
        page = ctx.new_page()
        page.goto("http://demo.local/")
        page.wait_for_function("document.querySelector('#info').textContent.includes('bge-m3')")
        page.evaluate("document.fonts.ready")

        def snap(kind, dur=0.0, **meta):
            page.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth > 0)")
            n = len(shots)
            page.screenshot(path=os.path.join(OUT, f"{n:03d}.png"))
            shots.append(dict(n=n, kind=kind, dur=dur, boxes=page.evaluate(BOX_JS, BOXES), **meta))

        def speaker(who):
            if page.get_attribute(f'.who button[data-who="{who}"]', "aria-pressed") != "true":
                page.click(f'.who button[data-who="{who}"]')
                snap("speaker", 0.35)

        def timers():
            vals = {}
            for mode in ("features", "pick"):
                t = page.text_content(f".card.{mode} .status") if page.query_selector(f".card.{mode} .status") else None
                m = re.search(r"([\d.]+)초", t or "")
                vals[mode] = float(m.group(1)) if m else None
            return vals

        snap("empty", 0.0, mark="empty")
        for case, turns in CASES.items():
            page.evaluate(f"window.__case = {json.dumps(case)}")
            for who, text in turns:
                speaker(who)
                for ch in text:
                    page.keyboard.insert_text(ch)
                    snap("type", TYPE_GAP if ch != " " else 0.05)
                page.keyboard.press("Enter")
                snap("sent", 0.45, mark=f"{case}:{who}:{text}")
            # loading: release each mode when its own timer passes the recorded latency
            need = {m: resp[f"{case}|{m}"]["ms"]["total"] / 1000 for m in ("features", "pick")}
            released, last = set(), 0.0
            while len(released) < 2:
                t = timers()
                cur = max(v for v in t.values() if v is not None) if any(v is not None for v in t.values()) else last
                for mode in ("pick", "features"):
                    if mode not in released and t[mode] is not None and t[mode] >= need[mode]:
                        page.evaluate(f"window.__pending[{json.dumps(mode)}]()")
                        page.wait_for_selector(f".card.{mode} .cands")
                        released.add(mode)
                snap("load", 0.0, clock=cur, timers=t)  # shown until the next shot's clock (set in compose)
                last = cur
            snap("done", 0.0, mark=f"{case}:done")
            if case != list(CASES)[-1]:
                page.click("#reset")
                snap("reset", 0.4, mark="reset")
        print("log overflow:", page.evaluate("[document.querySelector('#log').scrollHeight, document.querySelector('#log').clientHeight]"))
        browser.close()
    json.dump(dict(view=VIEW, dsf=DSF, shots=shots), open(os.path.join(OUT, "shots.json"), "w"), ensure_ascii=False, indent=1)
    print(len(shots), "shots")


if __name__ == "__main__":
    main()
