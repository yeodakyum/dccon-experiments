"""Compose the manim slide track, the recorded demo, overlays and captions into build/out/read-the-room*.mp4.

python compose.py            # full render (clean + captioned + .srt)
python compose.py --plan     # print the demo schedule and slack only
python compose.py --stills t1 t2 ...   # write single frames at those times to build/out/stills/
"""
import hashlib
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
OUT = os.path.join(BUILD, "out")
OVL = os.path.join(BUILD, "overlays")
FPS = 30
W, H = 1920, 1080
LEAD, T_SLIDE = 0.25, 0.5
BG = (251, 251, 249)
FONT = os.path.expanduser("~/Library/Fonts/Pretendard-Medium.otf")

TL = json.load(open(os.path.join(BUILD, "timeline.json")))
BEATS = TL["beats"]
DURATION = TL["duration"]


def ease(x):
    x = min(1.0, max(0.0, x))
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


# ---------------------------------------------------------------- overlays (HTML -> transparent PNG)
class Overlays:
    def __init__(self):
        self.specs, self.cache = {}, {}

    def add(self, spec):
        key = hashlib.sha1(json.dumps(spec, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:14]
        self.specs[key] = spec
        return key

    def render(self):
        os.makedirs(OVL, exist_ok=True)
        todo = [k for k in self.specs if not os.path.exists(os.path.join(OVL, k + ".png"))]
        if not todo:
            return
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            page = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            page.goto("file://" + os.path.join(HERE, "overlays.html"))
            for k in todo:
                page.evaluate("(s) => window.render(s)", self.specs[k])
                page.wait_for_timeout(30)
                page.screenshot(path=os.path.join(OVL, k + ".png"), omit_background=True)
            b.close()
        print(f"rendered {len(todo)} overlays", file=sys.stderr)

    def get(self, key):
        if key not in self.cache:
            im = Image.open(os.path.join(OVL, key + ".png")).convert("RGBA")
            box = im.getbbox() or (0, 0, 1, 1)
            self.cache[key] = (box[0], box[1], np.asarray(im.crop(box), dtype=np.float32))
        return self.cache[key]


def paste(frame, ov, alpha=1.0):
    """Alpha-composite a cropped overlay (x, y, rgba float array) onto a float RGB frame in place."""
    x, y, a = ov
    h, w = a.shape[:2]
    m = a[..., 3:4] / 255.0 * alpha
    region = frame[y:y + h, x:x + w]
    region *= 1 - m
    region += a[..., :3] * m


# ---------------------------------------------------------------- demo stage
class Demo:
    TB = 30          # title bar height, css px
    MX, MY = 480, 30  # canvas margin left / top, css px

    def __init__(self, ovl):
        d = json.load(open(os.path.join(BUILD, "demo", "shots.json")))
        self.view, self.dsf, self.shots = d["view"], d["dsf"], d["shots"]
        self.k = self.dsf
        self.cues = {b["cue"]: b for b in BEATS if b["slide"] == "demo"}
        self.ovl = ovl
        self._stage_n, self._stage = None, None
        self._build_canvas()
        self._plan()

    # canvas: 1920x1080 css at dsf, window at css (0,0)
    def _build_canvas(self):
        k = self.k
        cw, ch = W * k, H * k
        vw, vh = self.view["width"], self.view["height"]
        wx, wy = self.MX * k, self.MY * k
        ww, wh = vw * k, (vh + self.TB) * k
        r = 12 * k
        canvas = Image.new("RGB", (cw, ch), BG)
        shadow = Image.new("L", (cw // 4, ch // 4), 0)
        ImageDraw.Draw(shadow).rounded_rectangle([wx // 4, (wy + 10 * k) // 4, (wx + ww) // 4, (wy + wh + 6 * k) // 4], r // 4, fill=70)
        shadow = shadow.filter(ImageFilter.GaussianBlur(9)).resize((cw, ch), Image.BILINEAR)
        canvas.paste(Image.new("RGB", (cw, ch), (120, 118, 110)), (0, 0), shadow)
        dr = ImageDraw.Draw(canvas)
        dr.rounded_rectangle([wx - k, wy - k, wx + ww + k, wy + wh + k], r + k, fill=(214, 211, 204))
        dr.rounded_rectangle([wx, wy, wx + ww, wy + wh], r, fill=(236, 234, 229))
        for i, col in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
            cx, cy = wx + (18 + 20 * i) * k, wy + 15 * k
            dr.ellipse([cx - 6 * k, cy - 6 * k, cx + 6 * k, cy + 6 * k], fill=col)
        font = ImageFont.truetype(FONT, 13 * k)
        title = "Read the Room · 스티커 추천 테스트"
        tw = dr.textlength(title, font=font)
        dr.text((wx + ww / 2 - tw / 2, wy + 7 * k), title, font=font, fill=(107, 106, 102))
        self.canvas = canvas
        self.page_xy = (wx, wy + self.TB * k)
        corner = Image.new("L", (ww, vh * k), 0)
        ImageDraw.Draw(corner).rounded_rectangle([0, -r * 2, ww - 1, vh * k - 1], r, fill=255)
        self.page_mask = corner

    def stage(self, n):
        if self._stage_n != n:
            st = self.canvas.copy()
            page = Image.open(os.path.join(BUILD, "demo", f"{n:03d}.png")).convert("RGB")
            st.paste(page, self.page_xy, self.page_mask)
            self._stage_n, self._stage = n, st
        return self._stage

    # camera boxes are (x0, y0, x1, y1) in canvas pixels
    def overview(self):
        return (0.0, 0.0, float(W * self.k), float(H * self.k))

    def region(self, rect, pad=18, safe=(80, 190, 1840, 905), smax=2.2):
        x, y, w, h = rect
        x, y, w, h = x - pad, y + self.TB - pad, w + 2 * pad, h + 2 * pad   # viewport css -> window css
        sw, sh = safe[2] - safe[0], safe[3] - safe[1]
        s = min(sw / w, sh / h, smax)
        scx, scy = (safe[0] + safe[2]) / 2, (safe[1] + safe[3]) / 2
        cx = x + w / 2 - (scx - W / 2) / s
        cy = y + h / 2 - (scy - H / 2) / s
        x0, y0 = cx - W / 2 / s + self.MX, cy - H / 2 / s + self.MY   # canvas css
        bw, bh = W / s, H / s
        x0 = min(max(x0, 0), W - bw)
        y0 = min(max(y0, 0), H - bh)
        k = self.k
        return (x0 * k, y0 * k, (x0 + bw) * k, (y0 + bh) * k)

    def boxes(self, n):
        return self.shots[n]["boxes"]

    @staticmethod
    def union(*rects):
        x0 = min(r[0] for r in rects); y0 = min(r[1] for r in rects)
        x1 = max(r[0] + r[2] for r in rects); y1 = max(r[1] + r[3] for r in rects)
        return (x0, y0, x1 - x0, y1 - y0)

    def _plan(self):
        S, cue = self.shots, self.cues
        mark = {s["mark"]: s["n"] for s in S if s.get("mark")}
        dur = []
        for i, s in enumerate(S):
            d = s["dur"]
            nxt = S[i + 1] if i + 1 < len(S) else None
            if s["kind"] == "load":
                d = max(0.0, nxt["clock"] - s["clock"]) if nxt and nxt["kind"] == "load" else 0.1
            if s["kind"] == "sent" and nxt and nxt["kind"] == "load":
                d = 0.12
            dur.append(d)
        c1 = mark["company-dinner:done"]
        rs = mark["reset"]
        c2o = mark["praise-after-boasting:상대:이번에도 공부 하나도 안 했는데"]
        c2 = mark["praise-after-boasting:done"]
        seqs = [("case 1", cue["enter"]["start"] + 0.5, list(range(1, c1 + 1)), cue["left"]["start"] - 0.35),
                ("reset", cue["try"]["start"] + 0.3, [rs], cue["try"]["start"] + 0.8),
                ("case 2 context", cue["try"]["start"] + 0.8, list(range(rs + 1, c2o + 1)), cue["reply"]["start"] + 0.25),
                ("case 2 reply", cue["reply"]["start"] + 0.25, list(range(c2o + 1, c2 + 1)), cue["gen"]["start"] - 0.35)]
        self.schedule = [(-1e9, 0)]
        self.sent_at = {}
        self.report = []
        for name, t0, ns, deadline in seqs:
            t = t0
            for n in ns:
                self.schedule.append((t, n))
                if S[n]["kind"] == "sent":
                    self.sent_at[S[n]["mark"]] = t
                t += dur[n]
            self.report.append((name, t0, t, deadline, deadline - t))
        O = self.overview()
        b1, b2 = self.boxes(c1), self.boxes(c2)
        self.cams = [
            (cue["modes"]["start"] - 0.1, self.region(self.union(self.boxes(0)["info"], self.boxes(0)["controls"]), pad=30), 1.0),
            (cue["enter"]["start"] - 0.1, O, 0.9),
            (cue["left"]["start"] - 0.15, self.region(b1["cardF"]), 1.0),
            (cue["right"]["start"] - 0.15, self.region(b1["cardP"]), 1.0),
            (cue["try"]["start"] - 0.15, O, 0.9),
            (cue["gen"]["start"] - 0.15, self.region(self.union(b2["heroF"], b2["leadF"]), pad=24), 1.0),
            (cue["pick"]["start"] - 0.15, self.region(self.union(b2["heroP"], b2["slmP"], b2["chosenP"]), pad=24), 1.0),
            (cue["both"]["start"] - 0.15, self.region(self.union(b2["rows"][-1], b2["cardF"], b2["cardP"]), pad=20), 1.0),
        ]
        self._plan_overlays()

    def _plan_overlays(self):
        cue, add = self.cues, self.ovl.add
        cams = self.cams
        end = BEATS[[b["i"] for b in BEATS if b["slide"] == "demo"][-1] + 1]["start"] - LEAD
        self.ovs = []

        def win(t0, t1, spec, fi=0.3, fo=0.3):
            self.ovs.append((t0, t1, add(spec), (fi, fo)))

        start = cue["intro"]["start"] - LEAD
        tag = [{"type": "tag"}, {"type": "note", "html": "Recorded on the project's demo page (<b>experiments/chat</b>). Responses are replayed from a saved BGE-M3 run."}]
        left1 = {"type": "left", "k": "Demo", "title": "The project's chat page",
                 "html": "<p>Write the other person's message as <b>상대</b> and the user's reply as <b>나</b>.</p><p>Each reply gets one sticker from <b>each</b> method, side by side.</p>"}
        left2 = {"type": "left", "k": "Demo", "title": "A reply that depends on context",
                 "html": "<p>The other person boasts about coming first <b>without studying</b>.</p><p>Is “wow, impressive” sincere praise, or sarcasm?</p>"}
        g = {"company-dinner:상대:오늘 회식 3차까지 간대": ("상대", "오늘 회식 3차까지 간대", "Tonight's company dinner goes on to a third round"),
             "company-dinner:나:살려줘": ("나", "살려줘", "Save me"),
             "praise-after-boasting:상대:나 또 1등함": ("상대", "나 또 1등함", "I came first again"),
             "praise-after-boasting:상대:이번에도 공부 하나도 안 했는데": ("상대", "이번에도 공부 하나도 안 했는데", "And I didn't study at all this time either"),
             "praise-after-boasting:나:와 대단하다": ("나", "와 대단하다", "Wow, impressive")}
        z_modes, o_enter, z_left, z_right, o_try, z_gen, z_pick, z_both = [c[0] for c in cams]

        def phase(p0, p1, marks, left):
            win(p0, p1, tag + [left])
            times = [p0] + [self.sent_at[m] for m in marks] + [p1]
            for j in range(len(times) - 1):
                a, b = max(times[j], p0), min(times[j + 1], p1)
                if b <= a:
                    continue
                msgs = [g[m] for m in marks[:j]]
                win(a, b, [{"type": "right", "msgs": msgs}], fi=0.3 if a == p0 else 0, fo=0.3 if b == p1 else 0)

        c1m = ["company-dinner:상대:오늘 회식 3차까지 간대", "company-dinner:나:살려줘"]
        c2m = ["praise-after-boasting:상대:나 또 1등함", "praise-after-boasting:상대:이번에도 공부 하나도 안 했는데", "praise-after-boasting:나:와 대단하다"]
        phase(start, z_modes + 0.2, c1m, left1)
        phase(o_enter + 0.7, z_left + 0.2, c1m, left1)
        phase(o_try + 0.7, z_gen + 0.2, c2m, left2)
        # zoom callouts
        calls = [
            (z_modes, o_enter, {"cls": "", "h": "<b>방식 1</b> = Gen &nbsp;·&nbsp; <b>방식 2</b> = Context + Pick",
                                "b": "With both boxes checked, every reply runs both pipelines."}),
            (z_left, z_right, {"cls": "m1", "h": "<b>Gen</b> (방식 1): the SLM writes a record of a fitting sticker, then we search with it",
                               "b": "SLM: “Begs to be rescued from a long, tiring company dinner, in an exaggerated, joking tone.”"}),
            (z_right, o_try, {"cls": "m2", "h": "<b>Context + Pick</b> (방식 2): ten candidates for the conversation, and the SLM picks one",
                              "b": "SLM: “Reads ‘save me’ as an earnest, cute plea, and picks candidate 4.”"}),
            (z_gen, z_pick, {"cls": "m1", "h": "<b>Gen</b> → sincere praise",
                             "b": "SLM: “Expresses amazement that they came first without studying, and praises them.”"}),
            (z_pick, z_both, {"cls": "m2", "h": "<b>Context + Pick</b> → sarcasm: it picks candidate 8",
                              "b": "SLM: “Coming first without studying is self-mocking irony, so #8, which acknowledges it while lightly teasing, fits best.”"}),
            (z_both, end + 0.3, {"cls": "", "h": "Same conversation, <b>two different stickers</b>",
                                 "b": "Gen reads the reply as sincere praise · Context + Pick reads it as sarcasm"}),
        ]
        for t0, t1, c in calls:
            win(t0 + 0.75, t1 + 0.1, [dict(type="callout", **c)])

    def state_at(self, t):
        n = 0
        for ts, sn in self.schedule:
            if ts <= t:
                n = sn
            else:
                break
        return n

    def cam_at(self, t):
        box = self.overview()
        for t0, target, d in self.cams:
            if t < t0:
                break
            a = ease((t - t0) / d)
            if a >= 1:
                box = target
                continue
            # log-width + linear centre interpolation
            w0, w1 = box[2] - box[0], target[2] - target[0]
            w = math.exp(math.log(w0) + (math.log(w1) - math.log(w0)) * a)
            c0 = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            c1 = ((target[0] + target[2]) / 2, (target[1] + target[3]) / 2)
            # keep the motion of the centre proportional to the zoom progress
            f = (w0 - w) / (w0 - w1) if abs(w0 - w1) > 1e-6 else a
            cx, cy = c0[0] + (c1[0] - c0[0]) * f, c0[1] + (c1[1] - c0[1]) * f
            h = w * H / W
            box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            break
        return box

    def key(self, t):
        box = self.cam_at(t)
        ovs = tuple((k, round(self._alpha(t, t0, t1, f), 2)) for t0, t1, k, f in self.ovs if t0 <= t < t1)
        return (self.state_at(t), tuple(round(v, 1) for v in box), ovs)

    @staticmethod
    def _alpha(t, t0, t1, fade):
        fi, fo = fade
        a = 1.0 if fi <= 0 else (t - t0) / fi
        b = 1.0 if fo <= 0 else (t1 - t) / fo
        return max(0.0, min(1.0, a, b))

    def frame(self, t):
        n, box, ovs = self.key(t)
        st = self.stage(n)
        moving = any(abs(a - b) > 0.01 for a, b in zip(box, self.cam_at(t + 1 / FPS)))
        im = st.resize((W, H), Image.BILINEAR if moving else Image.LANCZOS, box=box)
        fr = np.asarray(im, dtype=np.float32).copy()
        for k, a in ovs:
            if a > 0:
                paste(fr, self.ovl.get(k), a)
        return fr


# ---------------------------------------------------------------- slide track (manim) and the demo window
SLIDES = os.path.join(BUILD, "manim", "slides.mp4")


class SlideReader:
    """Decodes build/manim/slides.mp4 one frame at a time (rgb24 bytes)."""

    def __init__(self, path, start=0.0):
        self.p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", path, "-f", "rawvideo",
                                   "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 3 * 4)
        self.last = None

    def next(self):
        buf = self.p.stdout.read(W * H * 3)
        if len(buf) == W * H * 3:
            self.last = buf
        return self.last

    def close(self):
        self.p.stdout.close()
        self.p.wait()


def demo_window():
    idx = [b["i"] for b in BEATS if b["slide"] == "demo"]
    return BEATS[idx[0]]["start"] - LEAD, BEATS[idx[-1] + 1]["start"] - LEAD


def demo_alpha(t, win):
    """0 = manim slides, 1 = recorded demo; crossfades of T_SLIDE at both ends."""
    t_in, t_out = win
    if t < t_in or t >= t_out + T_SLIDE:
        return 0.0
    if t < t_in + T_SLIDE:
        return ease((t - t_in) / T_SLIDE)
    if t < t_out:
        return 1.0
    return 1.0 - ease((t - t_out) / T_SLIDE)


class Track:
    """Slide frames from the manim track, the demo stage on top of its window."""

    def __init__(self, demo, start=0.0):
        self.reader = SlideReader(SLIDES, start)
        self.demo, self.win = demo, demo_window()
        self.dkey, self.dfr, self.dbytes = None, None, None

    def frame(self, t):
        """rgb24 bytes for time t; call once per frame, in order."""
        sl = self.reader.next()
        a = demo_alpha(t, self.win)
        if a <= 0:
            return sl
        k = self.demo.key(t)
        if k != self.dkey:
            self.dkey = k
            self.dfr = self.demo.frame(t)
            self.dbytes = np.clip(self.dfr + 0.5, 0, 255).astype(np.uint8).tobytes()
        if a >= 1:
            return self.dbytes
        s = np.frombuffer(sl, dtype=np.uint8).reshape(H, W, 3).astype(np.float32)
        return np.clip(s * (1 - a) + self.dfr * a + 0.5, 0, 255).astype(np.uint8).tobytes()


def with_caption(buf, ov):
    fr = np.frombuffer(buf, dtype=np.uint8).reshape(H, W, 3).copy()
    x, y, a = ov
    h, w = a.shape[:2]
    m = a[..., 3:4] / 255.0
    reg = fr[y:y + h, x:x + w].astype(np.float32)
    fr[y:y + h, x:x + w] = np.clip(reg * (1 - m) + a[..., :3] * m + 0.5, 0, 255).astype(np.uint8)
    return fr.tobytes()


# ---------------------------------------------------------------- captions
def caption_windows():
    wins = []
    for i, b in enumerate(BEATS):
        t0 = b["start"] - 0.1
        t1 = BEATS[i + 1]["start"] - 0.12 if i + 1 < len(BEATS) else DURATION
        wins.append((t0, t1, b["text"]))
    return wins


def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(path):
    with open(path, "w") as f:
        for n, (t0, t1, text) in enumerate(caption_windows(), 1):
            f.write(f"{n}\n{srt_time(max(0, t0))} --> {srt_time(t1)}\n{text}\n\n")


# ---------------------------------------------------------------- main
def ffmpeg(path, extra_inputs=(), extra_maps=()):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", os.path.join(BUILD, "narration.wav"), *extra_inputs, "-map", "0:v", "-map", "1:a", *extra_maps,
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", "-shortest", path]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def main():
    args = sys.argv[1:]
    os.makedirs(OUT, exist_ok=True)
    ovl = Overlays()
    demo = Demo(ovl)
    if "--plan" in args:
        for name, t0, t1, deadline, slack in demo.report:
            print(f"{name:16s} {t0:7.2f} -> {t1:7.2f}  deadline {deadline:7.2f}  slack {slack:+.2f}")
        return
    caps = [(t0, t1, ovl.add([{"type": "caption", "text": text}])) for t0, t1, text in caption_windows()]
    ovl.render()

    def cap_at(t):
        for t0, t1, k in caps:
            if t0 <= t < t1:
                return k
        return None

    if "--stills" in args:
        os.makedirs(os.path.join(OUT, "stills"), exist_ok=True)
        for s in args[args.index("--stills") + 1:]:
            t = float(s)
            buf = Track(demo, t).frame(t)
            k = cap_at(t)
            if k:
                buf = with_caption(buf, ovl.get(k))
            Image.frombytes("RGB", (W, H), buf).save(os.path.join(OUT, "stills", f"t{t:07.2f}.png"))
        return

    srt = os.path.join(OUT, "read-the-room.en.srt")
    write_srt(srt)
    clean = ffmpeg(os.path.join(OUT, "read-the-room.mp4"), ["-i", srt],
                   ["-map", "2:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng"])
    capd = ffmpeg(os.path.join(OUT, "read-the-room-captions.mp4"))
    track = Track(demo)
    n_frames = int(math.ceil(DURATION * FPS))
    last = (None, None, None)
    for n in range(n_frames):
        t = n / FPS
        buf = track.frame(t)
        ck = cap_at(t)
        if ck is None:
            cap = buf
        elif last[0] is not buf and last[0] != buf or last[1] != ck:
            cap = with_caption(buf, ovl.get(ck))
        else:
            cap = last[2]
        last = (buf, ck, cap)
        clean.stdin.write(buf)
        capd.stdin.write(cap)
        if n % (FPS * 15) == 0:
            print(f"  {t:6.1f}s / {DURATION:.1f}s", file=sys.stderr, flush=True)
    track.reader.close()
    for p in (clean, capd):
        p.stdin.close()
        p.wait()
    print("done:", os.listdir(OUT))


if __name__ == "__main__":
    main()
