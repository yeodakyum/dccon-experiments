"""Manim scenes for the project video: one Scene per slide, timed from build/timeline.json.

render_manim.py renders every scene at 1920x1080 / 30 fps and joins them into build/manim/slides.mp4.
Quick look at one slide's final state:   FAST=1 manim -ql -s scenes.py Dev      (UPTO=2 stops after build step 2)

Layout is written in screen pixels (1920x1080, origin top-left); text is placed by its baseline.
"""
import json
import os
import re

import numpy as np
from manim import *

config.frame_height = 10.8
config.frame_width = 19.2
config.background_color = "#fbfbf9"

HERE = os.path.dirname(os.path.abspath(__file__))
ST = os.path.join(HERE, "assets", "stickers")
FPS = 30
LEAD = 0.25    # a slide starts this long before its first word (compose.py uses the same value)
PRE = 0.15     # a build step starts this long before the word that triggers it
OUT_T = 0.35   # content fade at the end of a slide
FAST = os.environ.get("FAST") == "1"
UPTO = int(os.environ.get("UPTO", "99"))

BG, CARD, LINE, TEXT, MUTED, FAINT = "#fbfbf9", "#ffffff", "#e7e5df", "#191919", "#6b6a66", "#a6a49e"
BLUE, BLUE_SOFT, BLUE_INK = "#257de0", "#e8f1fc", "#1f5fae"
ORANGE, ORANGE_SOFT, ORANGE_INK = "#f47230", "#fdeee7", "#b8481a"
NEUTRAL, YEL, THEM, GOLD = "#d5d5d0", "#fee500", "#efeeea", "#ffd84a"
SECTIONS = ["Introduction", "Dataset", "Annotation", "Embedding models", "Evaluation set",
            "Methods", "Results", "Demo", "Conclusion"]
NOTOP = {"title", "github"}


# ---------------------------------------------------------------- timing
def load_spans():
    tl = json.load(open(os.path.join(HERE, "build", "timeline.json")))
    order = []
    for b in tl["beats"]:
        if not order or order[-1]["slide"] != b["slide"]:
            order.append(dict(slide=b["slide"], sec=b["sec"], beats=[]))
        order[-1]["beats"].append(b)
    for k, o in enumerate(order):
        o["t0"] = 0.0 if k == 0 else o["beats"][0]["start"] - LEAD
    for k, o in enumerate(order):
        o["t1"] = order[k + 1]["t0"] if k + 1 < len(order) else tl["duration"]
        o["prev"] = order[k - 1]["slide"] if k else None
        o["prev_sec"] = order[k - 1]["sec"] if k else None
        o["next"] = order[k + 1]["slide"] if k + 1 < len(order) else None
        last = o["beats"][0]["step"]
        ev = [(0.0, last)]
        for b in o["beats"]:
            if b["step"] is not None and b["step"] != last:
                ev.append((b["start"] - o["t0"], b["step"]))
                last = b["step"]
            for ts, st in b["subs"]:
                if st != last:
                    ev.append((ts - o["t0"], st))
                    last = st
        o["events"] = ev
    return {o["slide"]: o for o in order}


SPANS = load_spans()


# ---------------------------------------------------------------- geometry and text
def U(px):
    return px / 100


def P(x, y):
    return np.array([x / 100 - 9.6, 5.4 - y / 100, 0.0])


WEIGHT = {300: "LIGHT", 400: "NORMAL", 500: "MEDIUM", 600: "SEMIBOLD", 700: "BOLD", 800: "ULTRABOLD", 900: "HEAVY"}
FSK = 0.721   # manim font_size per pixel of em, measured for Pretendard at this frame size


def markup(s, bc=TEXT):
    return (s.replace("<b>", f'<span weight="700" foreground="{bc}">').replace("</b>", "</span>")
             .replace("<i>", f'<span foreground="{MUTED}">').replace("</i>", "</span>"))


def T(s, px=30, w=400, c=TEXT, font="Pretendard", bc=None):
    """Text whose baseline is known: an 'H' is set in front, measured and removed."""
    rich = "<" in s
    cls = MarkupText if rich else Text
    body = markup(s, bc or c) if rich else s
    m = cls("H" + body, font=font, font_size=px * FSK, weight=WEIGHT[w], color=c)
    h = m[0]
    base = h.get_bottom()[1]
    m.remove(h)
    m.boff = base - m.get_center()[1]
    m.style = (px, w, c, font, bc)
    return m


def place(m, x, yb, al="l"):
    m.shift(UP * ((5.4 - yb / 100) - (m.get_center()[1] + m.boff)))
    if al == "l":
        m.shift(RIGHT * (U(x) - 9.6 - m.get_left()[0]))
    elif al == "r":
        m.shift(RIGHT * (U(x) - 9.6 - m.get_right()[0]))
    else:
        m.shift(RIGHT * (U(x) - 9.6 - m.get_center()[0]))
    m.anchor = (x, yb, al)
    return m


def tx(s, x, yb, px=30, w=400, c=TEXT, al="l", **kw):
    return place(T(s, px, w, c, **kw), x, yb, al)


def wpx(m):
    return m.width * 100


def lines(ls, x, yb, px=30, w=400, c=TEXT, lh=None, al="l", **kw):
    lh = lh or px * 1.4
    return VGroup(*[tx(s, x, yb + k * lh, px, w, c, al, **kw) for k, s in enumerate(ls) if s])


def rr(x, y, w, h, r=26, fill=CARD, stroke=LINE, sw=2, fo=1.0, corners=None):
    """Rounded rectangle by its top-left corner. corners = (UL, DL, DR, UR) radii in px."""
    rad = [U(c) for c in corners] if corners else U(r)
    m = RoundedRectangle(corner_radius=rad, width=U(w), height=U(h))
    m.set_fill(fill, fo)
    m.set_stroke(stroke or fill, sw if sw else 0, opacity=1 if sw else 0)
    return m.move_to(P(x + w / 2, y + h / 2))


def ring(x, y, w, h, r=26, color=BLUE, sw=4, pad=6):
    return rr(x - pad, y - pad, w + 2 * pad, h + 2 * pad, r + pad, fill=BG, stroke=color, sw=sw, fo=0)


def dashed(x, y, w, h, r=26, color="#cfcdc7", sw=2, n=70):
    return DashedVMobject(rr(x, y, w, h, r, fill=BG, stroke=color, sw=sw, fo=0), num_dashes=n, dashed_ratio=0.55)


def veil(x, y, w, h):
    return Rectangle(width=U(w), height=U(h)).set_fill(BG, 0.74).set_stroke(width=0).move_to(P(x + w / 2, y + h / 2))


def hline(x0, x1, y, color=LINE, sw=2, dash=False):
    ln = Line(P(x0, y), P(x1, y)).set_stroke(color, sw)
    return DashedLine(P(x0, y), P(x1, y), dash_length=0.08, dashed_ratio=0.5).set_stroke(color, sw) if dash else ln


def arrow(x0, y0, x1, y1, color="#c3c1bb", sw=5, tip=22):
    return Arrow(P(x0, y0), P(x1, y1), buff=0, stroke_width=sw, color=color, tip_length=U(tip),
                 max_stroke_width_to_length_ratio=100, max_tip_length_to_length_ratio=0.6)


def tile(sid, x, y, s, r=None, sw=2, stroke=LINE, pad=0.04):
    r = s * 0.11 if r is None else r
    bg = rr(x, y, s, s, r, CARD, stroke, sw)
    im = ImageMobject(os.path.join(ST, sid + ".png"))
    im.set_resampling_algorithm(RESAMPLING_ALGORITHMS["bicubic"])
    im.height = U(s * (1 - 2 * pad))
    im.move_to(bg.get_center())
    g = Group(bg, im)
    g.box = (x, y, s, s)
    return g


def chip(s, x, y, px=26, w=600, fill=THEM, c="#55534e", padx=20, pady=8, r=None, stroke=None, sw=2, dash=False):
    t = T(s, px, w, c)
    h = px * 1.2 + 2 * pady
    wd = wpx(t) + 2 * padx
    r = h / 2 if r is None else r
    if dash:
        bg = VGroup(rr(x, y, wd, h, r, fill, None, 0), dashed(x, y, wd, h, r, stroke or "#c9c7c1", sw, 40))
    else:
        bg = rr(x, y, wd, h, r, fill, stroke, sw if stroke else 0)
    place(t, x + padx, y + h / 2 + 0.354 * px)
    g = VGroup(bg, t)
    g.w, g.h = wd, h
    return g


def chip_row(items, x, y, gap=12, maxw=None, row_gap=12, **kw):
    """items: [(text, kw)], wrapped to maxw. Returns VGroup of chips."""
    g, cx, cy = VGroup(), x, y
    for s, ckw in items:
        c = chip(s, 0, 0, **{**kw, **ckw})
        if maxw and cx > x and cx + c.w > x + maxw:
            cx, cy = x, cy + c.h + row_gap
        c.shift(P(cx, cy) - c[0].get_corner(UL) if not isinstance(c[0], VGroup) else P(cx, cy) - c[0][0].get_corner(UL))
        g.add(c)
        cx += c.w + gap
    return g


def bubble(main, sub=None, kind="me", x=0, y=0, al="l", px=32, subpx=22, padx=28, pady=18):
    mt = T(main, px, 400, TEXT)
    st = T(sub, subpx, 400, "#7f7200" if kind == "me" else "#777674") if sub else None
    iw = max(wpx(mt), wpx(st) if st else 0)
    ih = px * 1.35 + (subpx * 1.3 + 2 if st else 0)
    w, h = iw + 2 * padx, ih + 2 * pady
    x0 = x - w if al == "r" else x
    big, small = 30, 10
    corners = (big, big, small, big) if kind == "me" else (big, small, big, big)
    box = rr(x0, y, w, h, fill=YEL if kind == "me" else THEM, stroke=None, sw=0, corners=corners)
    side = "r" if kind == "me" else "l"
    tx_x = x0 + w - padx if side == "r" else x0 + padx
    place(mt, tx_x, y + pady + px * 1.35 / 2 + 0.354 * px, side)
    g = VGroup(box, mt)
    if st:
        place(st, tx_x, y + pady + px * 1.35 + 2 + subpx * 1.3 / 2 + 0.354 * subpx, side)
        g.add(st)
    g.box = (x0, y, w, h)
    return g


def callout(ls, x, y, w=None, px=30, lh=42, padx=30, pady=22):
    ts = [T(s, px, 500, "#ffffff", bc=GOLD) for s in ls]
    w = w or max(wpx(t) for t in ts) + 2 * padx
    h = 2 * pady + lh * len(ls)
    box = rr(x, y, w, h, 22, TEXT, None, 0)
    for k, t in enumerate(ts):
        place(t, x + padx, y + pady + lh * k + lh / 2 + 0.354 * px)
    g = VGroup(box, *ts)
    g.box = (x, y, w, h)
    return g


def counter(final, x, yb, px, w=800, c=TEXT, al="l"):
    m = tx(final, x, yb, px, w, c, al)
    m.final = final
    return m


def count(m, rt=1.2):
    """Animate a counter from zero to its final text."""
    final = m.final
    mm = re.search(r"[\d,]*\.?\d+", final)
    s = mm.group()
    dec = len(s.split(".")[1]) if "." in s else 0
    val = float(s.replace(",", ""))
    pre, post = final[:mm.start()], final[mm.end():]
    px, w, c, font, bc = m.style
    x, yb, al = m.anchor

    def fmt(v):
        return pre + (f"{v:,.{dec}f}" if "," in s else f"{v:.{dec}f}") + post

    def upd(mob, a):
        new = place(T(fmt(val * a) if a < 1 else final, px, w, c, font, bc), x, yb, al)
        mob.become(new.set_fill(opacity=min(1.0, a * 6)))

    # an introducer, so it is drawn above the card that fades in with it
    return UpdateFromAlphaFunc(m, upd, rate_func=rate_functions.ease_out_cubic, run_time=rt, introducer=True)


def header(sec):
    num = tx(f"{sec:02d}", 120, 71, 22, 800, BLUE)
    name = tx(SECTIONS[sec - 1], 120 + wpx(num) + 12, 71, 22, 600, MUTED)
    segs = VGroup()
    for i in range(9):
        col = "#b9d4f3" if i + 1 < sec else BLUE if i + 1 == sec else "#e6e4de"
        segs.add(rr(1356 + i * 50, 60, 44, 6, 3, col, None, 0))
    return VGroup(VGroup(num, name), segs)


# ---------------------------------------------------------------- scene base
class Slide(Scene):
    SLIDE = ""

    def construct(self):
        sp = self.sp = SPANS[self.SLIDE]
        self.dur = sp["t1"] - sp["t0"]
        self.deadline = 0.0
        self.pending = []
        self.keep = []
        self.header_in()
        self.build()
        ev, step = sp["events"], None
        for k, (t, st) in enumerate(ev):
            nxt = ev[k + 1][0] if k + 1 < len(ev) else self.dur - OUT_T - 0.1
            self.wait_until(t - PRE if k else 0.0)
            self.deadline = nxt - PRE - 0.05
            for s in ([st] if step is None else range(step + 1, st + 1)):
                if s <= UPTO:
                    getattr(self, f"s{s}")()
            step = st
        if self.pending:
            self.go()
        if not FAST and sp["next"] not in (None, "demo"):
            self.wait_until(self.dur - OUT_T)
            keep = [] if sp["next"] in NOTOP else self.keep
            fade = [m for m in self.mobjects if m not in keep]
            if fade:
                self.play(*[FadeOut(m) for m in fade], run_time=OUT_T)
        self.wait_until(self.dur)

    # header: carried over from the previous slide, changed when the section changes
    def header_in(self):
        sp = self.sp
        if self.SLIDE in NOTOP:
            return
        new = header(sp["sec"])
        if sp["prev"] in (None, "demo") or sp["prev"] in NOTOP:
            self.pending.append(FadeIn(new, run_time=0.6))
            self.keep = [new]
        elif sp["prev_sec"] != sp["sec"]:
            old = header(sp["prev_sec"])
            self.add(old)
            self.pending += [FadeOut(old[0], shift=UP * 0.12), FadeIn(new[0], shift=UP * 0.12),
                             Transform(old[1], new[1])]
            self.keep = [old, old[1], new[0]]
        else:
            self.add(new)
            self.keep = [new]

    def build(self):
        pass

    def go(self, *anims, rt=0.8, **kw):
        anims = list(anims) + self.pending
        self.pending = []
        if not anims:
            return
        if FAST:
            self.play(*anims, run_time=1 / FPS)
            return
        left = self.deadline - self.renderer.time
        self.play(*anims, run_time=max(2 / FPS, min(rt, left)), **kw)

    def wait_until(self, t):
        if FAST:
            return
        dt = t - self.renderer.time
        if dt >= 1 / FPS - 1e-6:
            self.wait(dt)

    # shared pieces
    def title(self, s, lede=None, lede_lines=None):
        self.h2 = tx(s, 120, 206, 60, 800)
        anims = [Write(self.h2, run_time=0.9)]
        if lede or lede_lines:
            self.lede = lines(lede_lines or [lede], 120, 268, 30, 400, MUTED, lh=44)
            anims.append(FadeIn(self.lede, shift=UP * 0.12))
        return anims

    def stagger(self, ms, lag=0.1, **kw):
        return LaggedStart(*[FadeIn(m, **kw) for m in ms], lag_ratio=lag)


# ---------------------------------------------------------------- 1 · introduction
class Title(Slide):
    SLIDE = "title"
    IDS = ["154129-5070061", "strip-4", "175760-7361729", "166518-5678875", "170728-7401700", "92234-2521056",
           "176612-7656816", "137267-7001634", "176304-7618970"]

    def build(self):
        self.kick = tx("ITE351  ·  GROUP PROJECT", 142, 296, 28, 700, BLUE)
        self.h1 = tx("Read the Room", 134, 432, 128, 900)
        self.sub = lines(["Building and Evaluating Korean", "Meme Sticker Retrieval"], 140, 522, 46, 500, "#4a4945", lh=60)
        self.who = VGroup(tx("Shin Yunsu · Yeo Dakyum", 140, 702, 30, 700),
                          tx("Department of Information Systems, Hanyang University", 140, 750, 30, 400, MUTED))
        self.tiles = []
        for i, sid in enumerate(self.IDS):
            r, c = divmod(i, 3)
            t = tile(sid, 1160 + c * 222, 170 + r * 222 + (14 if i % 2 else 0), 196)
            t.rotate((-3 if i % 2 == 0 else 2.5) * DEGREES)
            self.tiles.append(t)

    def s0(self):
        self.go(FadeIn(self.kick, shift=RIGHT * 0.2), Write(self.h1), rt=1.2)
        self.go(FadeIn(self.sub, shift=UP * 0.15),
                LaggedStart(*[FadeIn(t, scale=0.6, shift=DOWN * 0.2) for t in self.tiles], lag_ratio=0.12), rt=1.4)
        self.go(FadeIn(self.who, shift=UP * 0.1), rt=0.5)


class Task(Slide):
    SLIDE = "task"

    def build(self):
        self.card = rr(120, 380, 720, 384)
        self.tag1 = tx("THE OTHER PERSON", 164, 438, 22, 700, FAINT)
        self.b1 = bubble("나 장학금 받았어!!", "I got the scholarship!!", "them", 164, 452)
        self.tag2 = tx("THE USER'S REPLY", 796, 600, 22, 700, FAINT, "r")
        self.tag2o = tx("THE USER'S REPLY", 796, 600, 22, 700, ORANGE, "r")
        self.b2 = bubble("미쳤다 ㅋㅋ", "That's insane lol", "me", 796, 614, "r")
        x, y, w, h = self.b2.box
        self.ring = ring(x, y, w, h, 30, ORANGE, 5, 4)
        self.a1 = arrow(858, 572, 918, 572)
        self.eng = VGroup(rr(936, 452, 340, 240, 26, BLUE, None, 0),
                          tx("Recommender", 1106, 576, 34, 800, "#ffffff", "c"),
                          tx("searches the catalog", 1106, 620, 22, 500, "#dbe8f9", "c"))
        self.a2 = arrow(1294, 572, 1354, 572)
        self.out = Group(tile("strip-4", 1400, 402, 300, 26, 4, BLUE), tx("a sticker that fits", 1550, 750, 26, 400, MUTED, "c"))
        self.dot = Dot(P(840, 572), radius=U(9), color=ORANGE)

    def s0(self):
        self.go(*self.title("Sticker recommendation for Korean chats", lede_lines=[
            "The input is a two-person conversation ending with the user's reply.",
            "The output is one sticker from a fixed catalog."]), rt=0.9)
        self.go(FadeIn(self.card, shift=UP * 0.15), FadeIn(VGroup(self.tag1, self.b1), shift=RIGHT * 0.2), rt=0.6)
        self.go(FadeIn(VGroup(self.tag2, self.b2), shift=LEFT * 0.2), rt=0.5)

    def s1(self):
        self.go(Create(self.ring), FadeOut(self.tag2), FadeIn(self.tag2o), rt=0.6)

    def s2(self):
        self.go(GrowArrow(self.a1), FadeIn(self.eng, scale=0.85), rt=0.6)
        self.go(MoveAlongPath(self.dot, Line(P(860, 572), P(1106, 572))), rt=0.5)
        self.remove(self.dot)
        self.go(Indicate(self.eng, scale_factor=1.04, color=BLUE), GrowArrow(self.a2), rt=0.5)
        self.go(FadeIn(self.out, scale=0.6), rt=0.6)


class Same(Slide):
    SLIDE = "same"

    def build(self):
        self.cards, self.needs = [], []
        specs = [(120, "Chat A", BLUE, "I got the scholarship!!", ["Celebrate", "Excited", "Playful"], BLUE_SOFT, BLUE_INK),
                 (982, "Chat B", ORANGE, "My file got deleted 5 min before the deadline",
                  ["Sympathize", "Shocked", "Comfort"], ORANGE_SOFT, ORANGE_INK)]
        for x, who, col, msg, chips, fill, ink in specs:
            b2 = bubble("미쳤다 ㅋㅋ", "that's insane lol", "me", x + 770, 505, "r")
            bx, by, bw, bh = b2.box
            g = VGroup(rr(x, 318, 818, 471), tx(who, x + 48, 384, 28, 800, col),
                       bubble(msg, None, "them", x + 48, 404), b2, ring(bx, by, bw, bh, 30, ORANGE, 4, 3))
            self.cards.append(g)
            need = VGroup(hline(x + 48, x + 770, 643, LINE, 2, dash=True), tx("Reaction needed", x + 48, 690, 24, 400, FAINT),
                          chip_row([(c, {}) for c in chips], x + 48, 706, px=26, w=600, fill=fill, c=ink))
            self.needs.append(need)
        self.q = callout(["Our question: <b>how do we retrieve a sticker that fits what the reply means in its context?</b>"],
                         120, 826, 1680)

    def s0(self):
        self.go(*self.title("Same reply, different reaction",
                            "Only the previous message differs. A recommender that reads only the reply returns the same sticker for both."), rt=0.9)
        self.go(self.stagger(self.cards, 0.3, shift=UP * 0.15), rt=0.9)

    def s1(self):
        n = self.needs[0]
        self.go(FadeIn(n[:2]), LaggedStart(*[FadeIn(c, scale=0.8) for c in n[2]], lag_ratio=0.25), rt=0.8)

    def s2(self):
        n = self.needs[1]
        self.go(FadeIn(n[:2]), LaggedStart(*[FadeIn(c, scale=0.8) for c in n[2]], lag_ratio=0.25), rt=0.8)

    def s3(self):
        self.go(FadeIn(self.q, shift=UP * 0.2), rt=0.6)


# ---------------------------------------------------------------- 2 · dataset
class Collect(Slide):
    SLIDE = "collect"
    IDS = ["176627-7678780", "154129-5070061", "166518-5678875", "137267-7001634", "175760-7361729", "176304-7618970",
           "175918-7698907", "166499-5677829", "176503-7758590", "176612-7656816", "171100-6425719", "170728-7401700",
           "171847-6169609", "165198-5611201", "176740-7720353", "176747-7734682", "175798-7764081", "175310-7668852",
           "173617-7744635", "176047-7757803", "176298-7724092", "175882-7534450", "163269-7620822", "175964-7441788"]

    def build(self):
        self.src = lines(["<b>DCInside</b> is a large Korean online community. <b>DCCON</b>",
                          "are the sticker packages its users make and share."], 120, 276, 26, 400, MUTED, lh=38, bc=TEXT)
        self.st1 = VGroup(rr(120, 330, 640, 214), lines(["packages: the weekly top 100", "ranking of November 12, 2026"],
                                                        156, 478, 28, 400, MUTED, lh=38))
        self.n1 = counter("100", 154, 440, 84)
        self.st2 = VGroup(rr(120, 570, 640, 214), lines(["sticker images downloaded", "(of 8,245 sticker records)"],
                                                        156, 718, 28, 400, MUTED, lh=38))
        self.n2 = counter("8,218", 154, 680, 84)
        s, g = 146, 18.8
        self.grid = [tile(sid, 830 + (i % 6) * (s + g), 246 + (i // 6) * (s + g), s, 18) for i, sid in enumerate(self.IDS)]

    def s0(self):
        self.go(*self.title("Collecting DCCON stickers"), FadeIn(self.src, shift=UP * 0.1), rt=0.9)
        self.go(LaggedStart(*[FadeIn(t, scale=0.5) for t in self.grid], lag_ratio=0.06), rt=1.6)

    def s1(self):
        self.go(FadeIn(self.st1, shift=UP * 0.15), count(self.n1, 1.0), rt=1.0)

    def s2(self):
        self.go(FadeIn(self.st2, shift=UP * 0.15), count(self.n2, 1.3), rt=1.3)


class Raw(Slide):
    SLIDE = "raw"

    def build(self):
        k1 = tx("PACKAGE", 160, 312, 24, 700, FAINT)
        name = tx("생각이많아진애옹", 160 + wpx(k1) + 22, 314, 34, 700)
        k2 = tx("TAGS", name.get_right()[0] * 100 + 960 + 52, 312, 24, 700, FAINT)
        tag = chip("#애옹이", k2.get_right()[0] * 100 + 960 + 22, 284, 26, 600)
        self.card = rr(120, 250, 1680, 402)
        self.head = VGroup(k1, name, k2, tag)
        s = (1600 - 5 * 22) / 6
        self.six = []
        for i in range(6):
            x = 160 + i * (s + 22)
            cap = VGroup(tx("title", x + s / 2 - 22, 625, 26, 400, MUTED, "r"),
                         tx(f'"{i + 1}"', x + s / 2 - 14, 625, 26, 700, TEXT, "l", font="Menlo"))
            self.six.append(Group(tile(f"raw-{i + 1}", x, 338, s, 20), cap))
        self.caps = [g[1][1] for g in self.six]
        w1 = (1680 - 52) / 3.1
        xs = [120, 120 + w1 + 26, 120 + 2 * (w1 + 26)]
        ws = [w1, w1, w1 * 1.1]
        self.notes = [
            VGroup(rr(xs[0], 680, ws[0], 166), tx("59.5%", xs[0] + 30, 734, 34, 700),
                   lines(["of the 8,218 stickers are titled with", "just a number"], xs[0] + 30, 776, 27, 400, TEXT, lh=38)),
            VGroup(rr(xs[1], 680, ws[1], 166), tx("Package-level tags", xs[1] + 30, 734, 34, 700),
                   lines(["describe the pack, not when to send", "each sticker"], xs[1] + 30, 776, 27, 400, TEXT, lh=38)),
            VGroup(rr(xs[2], 680, ws[2], 166, 26, BLUE, None, 0), tx("→ Annotate every sticker", xs[2] + 30, 734, 34, 700, "#ffffff"),
                   lines(["with text that says how and when it is", "used"], xs[2] + 30, 776, 27, 400, "#ffffff", lh=38)),
        ]

    def s0(self):
        self.go(*self.title("What the original data tells us"), FadeIn(self.card, shift=UP * 0.1), rt=0.9)
        self.go(FadeIn(self.head, shift=RIGHT * 0.15), LaggedStart(*[FadeIn(g, shift=UP * 0.15) for g in self.six], lag_ratio=0.12), rt=1.2)

    def s1(self):
        self.go(LaggedStart(*[Indicate(c, color=ORANGE, scale_factor=1.3) for c in self.caps], lag_ratio=0.08),
                self.stagger(self.notes[:2], 0.3, shift=UP * 0.15), rt=1.2)

    def s2(self):
        self.go(FadeIn(self.notes[2], shift=UP * 0.15), rt=0.6)
        self.go(Indicate(self.notes[2], scale_factor=1.03, color=BLUE), rt=0.5)


# ---------------------------------------------------------------- 3 · annotation
class Pilots(Slide):
    SLIDE = "pilots"
    P = [("378 stickers", ["Descriptions, examples,", "situations, generated", "queries"]),
         ("32 → 320\nstickers", ["Image-grounded", "annotations, candidate", "selection"]),
         ("320 stickers", ["9,600 example", "messages, encoders,", "emotion signals"]),
         ("32 stickers", ["960 examples: diversity,", "aggregation, cutoffs"]),
         ("320 stickers", ["Weighted signals, rank", "fusion, example", "clustering"])]

    def build(self):
        w = (1680 - 4 * 22) / 5
        self.cards = []
        for i, (d, t) in enumerate(self.P):
            x = 120 + i * (w + 22)
            dl = d.split("\n")
            g = VGroup(rr(x, 318, w, 276), tx(f"PILOT {i + 1}", x + 28, 366, 24, 800, BLUE),
                       lines(dl, x + 28, 410, 30, 800, TEXT, lh=36),
                       lines(t, x + 28, 410 + 36 * len(dl) + 10, 23, 400, MUTED, lh=32))
            self.cards.append(g)
        self.k = tx("Representations we searched over", 120, 668, 26, 700, MUTED)
        self.chips = chip_row([(s, {}) for s in ["Image descriptions", "Example messages", "Emotions", "Usage scenarios"]],
                              120, 692, gap=18, px=32, w=600, fill=BLUE_SOFT, c=BLUE_INK, padx=30, pady=14)

    def s0(self):
        self.go(*self.title("Five pilot experiments",
                            "Small exploratory tests, each on its own subset, before annotating the whole catalog."), rt=0.9)
        self.go(self.stagger(self.cards, 0.15, shift=UP * 0.25), rt=1.2)

    def s1(self):
        self.go(FadeIn(self.k, shift=UP * 0.1), FadeIn(self.chips[0], scale=0.8), rt=0.6)

    def s2(self):
        self.go(FadeIn(self.chips[1], scale=0.8), rt=0.45)

    def s3(self):
        self.go(FadeIn(self.chips[2], scale=0.8), rt=0.45)

    def s4(self):
        self.go(FadeIn(self.chips[3], scale=0.8), rt=0.45)


class Sad(Slide):
    SLIDE = "sad"

    def build(self):
        self.cards, self.res, self.emos = [], [], []
        for k, x in enumerate((120, 982)):
            parts = [rr(x, 320, 818, 591)]
            if k == 0:
                parts += [tx("Expressing sadness", x + 44, 376, 32, 800),
                          bubble("나 이번에도 떨어졌어..", "I failed again..", "me", x + 774, 400, "r")]
            else:
                parts += [tx("Comforting someone who is sad", x + 44, 376, 32, 800),
                          bubble("나 이번에도 떨어졌어..", "I failed again..", "them", x + 44, 400),
                          bubble("괜찮아 다음에 붙으면 되지", "It's okay, you'll pass next time", "me", x + 774, 526, "r")]
            emo = VGroup(tx("emotion", x + 44, 682, 24, 400, MUTED), chip("sadness", x + 44 + 98, 650, 26, 600))
            parts += [emo, hline(x + 44, x + 774, 713, LINE, 2, dash=True)]
            self.emos.append(emo[1])
            self.cards.append(VGroup(*parts))
            sid, b, p = (("171100-6425661", "Crying", "the sender is the one who is sad") if k == 0 else
                         ("92234-2521056", "Comforting", "the sender reassures a sad friend"))
            self.res.append(Group(tile(sid, x + 44, 733, 150), tx(b, x + 222, 797, 32, 700), tx(p, x + 222, 840, 28, 400)))

    def s0(self):
        self.go(*self.title("Similar words don't mean similar stickers",
                            "Both chats share the vocabulary of sadness, but the sender wants to do different things."), rt=0.9)
        self.go(self.stagger(self.cards, 0.3, shift=UP * 0.15), rt=0.9)
        self.go(*[Indicate(e, color=MUTED, scale_factor=1.15) for e in self.emos], rt=0.6)

    def s1(self):
        self.go(FadeIn(self.res[0], shift=UP * 0.15), rt=0.6)

    def s2(self):
        self.go(FadeIn(self.res[1], shift=UP * 0.15), rt=0.6)


class Schema(Slide):
    SLIDE = "schema"
    ROWS = [("image_text", "Text visibly present in the image", ["<i>(none)</i>"]),
            ("visual", "Observable appearance and sampled animation changes",
             ["A purple ghost-shaped character with a yellow crown; white eyes without pupils,", "red mouth wide open"]),
            ("reactions", "Reaction intents, each with supporting evidence",
             ["Surprise or shock at a sudden situation <i>(evidence: wide-open mouth, blank eyes)</i>"]),
            ("emotions", "Up to three of the 43 KOTE emotion labels", ["경악 shock · 당황/난처 flustered · 놀람 surprise"]),
            ("usage", "Sender intent, suitable and unsuitable contexts, tone",
             ["Dramatic surprise at what the other person said · <i>avoid when sincere comfort is needed</i>"]),
            ("examples", "Ten messages someone might send with the sticker",
             ["아니 이거 진짜야? <i>Wait, is this real?</i> · 헐 대박 <i>No way</i> · +8 more"]),
            ("uncertain", "Ambiguous observations or interpretations", ["Is the mouth fear or simple surprise? <i>(ambiguous)</i>"])]

    def build(self):
        self.side = Group(tile("171686-6203565", 120, 252, 340),
                          rr(120, 618, 340, 142, 22, ORANGE_SOFT, None, 0),
                          tx("Qwen3.8-Flash-Next", 146, 668, 29, 700, "#7b2f0d"),
                          lines(["vision language model writes", "one record per sticker"], 146, 706, 23, 400, "#9a3c12", lh=32))
        self.rows, self.purp, self.vals = [], [], []
        y = 252
        for key, purpose, val in self.ROWS:
            h = 22 + 34 * len(val)
            yb = y + 11 + 25
            k = tx(key, 556, yb, 24, 400, "#47463f", font="Menlo")
            pu = tx(purpose, 776, yb, 25, 400, MUTED)
            v = lines(val, 776, yb, 25, 400, TEXT, lh=34)
            sep = hline(556, 1800, y + h, "#efede8", 2)
            self.rows.append(VGroup(k, sep))
            self.purp.append(pu)
            self.vals.append(v)
            y += h

    def s0(self):
        self.go(*self.title("A structured annotation record"), rt=0.9)
        self.go(LaggedStart(*[FadeIn(VGroup(r, p), shift=UP * 0.1) for r, p in zip(self.rows, self.purp)], lag_ratio=0.12), rt=1.2)

    def s1(self):
        self.go(FadeIn(self.side, shift=RIGHT * 0.25), rt=0.7)

    def s2(self):
        self.go(LaggedStart(*[AnimationGroup(FadeOut(p, shift=RIGHT * 0.15), FadeIn(v, shift=RIGHT * 0.15),
                                             Indicate(r[0], color=ORANGE, scale_factor=1.12))
                              for r, p, v in zip(self.rows, self.purp, self.vals)], lag_ratio=0.35), rt=3.2)


class Frames(Slide):
    SLIDE = "frames"

    def build(self):
        s = (1680 - 4 * 24) / 5
        self.tiles, self.labs = [], []
        for i in range(5):
            x = 120 + i * (s + 24)
            self.tiles.append(tile(f"strip-{i}", x, 318, s, 24))
            self.labs.append(tx(f"{i * 25}%", x + s / 2, 708, 30, 700, MUTED, "c"))
        cx = [120 + i * (s + 24) + s / 2 for i in range(5)]
        self.track = Line(P(cx[0], 660), P(cx[4], 660)).set_stroke("#dedcd6", 6)
        self.ticks = VGroup(*[Dot(P(c, 660), radius=U(7), color="#c9c7c1") for c in cx])
        self.head = Dot(P(cx[0], 660), radius=U(11), color=ORANGE)
        self.cx = cx
        pill = chip("Qwen3.8-Flash-Next", 196, 762, 30, 700, ORANGE_SOFT, "#9a3c12", 30, 20, r=22)
        self.to = VGroup(tx("↳", 128, 818, 44, 400, "#c3c1bb"), pill,
                         lines(["reads the whole strip and describes the motion:", "here, the cat turns around and raises a star"],
                               196 + pill.w + 30, 800, 28, 400, MUTED, lh=38))

    def s0(self):
        self.go(*self.title("Animated stickers: five frames",
                            "For GIFs, the model sees frames sampled at five points of the animation."), rt=0.9)
        self.go(Create(self.track), FadeIn(self.ticks), FadeIn(self.head), rt=0.4)
        for i in range(5):
            mv = [self.head.animate.move_to(P(self.cx[i], 660))] if i else []
            self.go(*mv, FadeIn(self.tiles[i], scale=0.8), FadeIn(self.labs[i]), self.ticks[i].animate.set_color(ORANGE), rt=0.38)

    def s1(self):
        self.go(FadeIn(self.to, shift=UP * 0.15), rt=0.7)


class Totals(Slide):
    SLIDE = "totals"

    def build(self):
        def bar(x, y, w, parts):
            g, cx = VGroup(), x
            for k, (frac, col, label) in enumerate(parts):
                pw = w * frac
                cor = (12 if k == 0 else 0, 12 if k == 0 else 0, 12 if k == len(parts) - 1 else 0, 12 if k == len(parts) - 1 else 0)
                seg = rr(cx, y, pw, 54, fill=col, stroke=None, sw=0, corners=cor)
                g.add(VGroup(seg, tx(label, cx + 18, y + 27 + 8.5, 24, 700, "#ffffff")))
                cx += pw
            return g
        self.c1 = VGroup(rr(120, 250, 820, 400), tx("annotated stickers", 172, 472, 38, 700),
                         tx("79% of the 8,218 downloaded images", 172, 614, 26, 400, MUTED))
        self.n1 = counter("6,504", 168, 406, 150)
        self.bar1 = bar(172, 504, 716, [(0.61, BLUE, "static 3,953"), (0.39, ORANGE, "animated 2,551")])
        self.c2 = VGroup(rr(980, 250, 820, 400), tx("synthetic example messages", 1032, 472, 38, 700),
                         tx("written from the sticker sender's point of view", 1032, 614, 26, 400, MUTED))
        self.n2 = counter("65,040", 1028, 406, 150)
        self.bar2 = bar(1032, 504, 716, [(1.0, TEXT, "10 per sticker · 46,999 distinct strings")])

    def s0(self):
        self.go(*self.title("The annotated catalog"), FadeIn(self.c1, shift=UP * 0.15), count(self.n1, 1.4), rt=1.4)
        self.go(LaggedStart(*[GrowFromEdge(s, LEFT) for s in self.bar1], lag_ratio=0.9), rt=0.9)

    def s1(self):
        self.go(FadeIn(self.c2, shift=UP * 0.15), count(self.n2, 1.4), rt=1.4)
        self.go(GrowFromEdge(self.bar2[0], LEFT), rt=0.7)


# ---------------------------------------------------------------- 4 · embedding models
class Embed(Slide):
    SLIDE = "embed"

    def build(self):
        names = ["KURE-v1", "Korean Snowflake Arctic Embed", "Kanana-2-1.3B", "BGE-M3", "multilingual E5-large",
                 "Harrier-0.6B", "Qwen3-Embedding-0.6B", "Qwen3-Embedding-4B", "KURE-v2"]
        items = [(n, {}) for n in names] + [("BM25 keyword baseline", dict(dash=True, c=MUTED))]
        self.chips = chip_row(items, 120, 250, gap=14, maxw=1680, row_gap=14, px=28, w=500, fill=CARD, c=TEXT,
                              padx=26, pady=12, stroke=LINE)

        def eqcard(x, big, ls):
            w = max(330, max(wpx(T(s, 26)) for s in ls) + 68)
            return VGroup(rr(x, 436, w, 178), lines(ls, x + 34, 560, 26, 400, MUTED, lh=34)), counter(big, x + 32, 512, 72), w
        self.e1, self.n1, w1 = eqcard(120, "20", ["conversations from", "KakaoChatData"])
        self.x1 = tx("×", 120 + w1 + 45, 543, 60, 300, "#bdbbb5", "c")
        x2 = 120 + w1 + 90
        self.e2, self.n2, w2 = eqcard(x2, "5", ["stickers per model,", "searched over the whole catalog"])
        self.x2 = tx("=", x2 + w2 + 45, 543, 60, 300, "#bdbbb5", "c")
        self.e3, self.n3, _ = eqcard(x2 + w2 + 90, "1,000", ["stickers rated by hand", "(10 systems)"])
        w = (1680 - 48) / 3
        self.labs = []
        for i, (sw, col, b, s) in enumerate([("+1", BLUE, "Good", "fits the reply naturally in context"),
                                             ("0", "#b9b8b2", "Neutral", "neither clearly fitting nor wrong"),
                                             ("−1", ORANGE, "Bad", "awkward, conflicting, or inappropriate")]):
            x = 120 + i * (w + 24)
            self.labs.append(VGroup(rr(x, 668, w, 118), rr(x + 30, 693, 68, 68, 18, col, None, 0),
                                    tx(sw, x + 64, 738, 30, 800, "#ffffff", "c"), tx(b, x + 120, 718, 32, 800),
                                    tx(s, x + 120, 754, 24, 400, MUTED)))

    def s0(self):
        self.go(*self.title("Comparing embedding models"), rt=0.9)
        self.go(LaggedStart(*[FadeIn(c, shift=UP * 0.12) for c in self.chips], lag_ratio=0.12), rt=1.4)

    def s1(self):
        self.go(FadeIn(self.e1, shift=UP * 0.15), count(self.n1, 0.8), rt=0.8)

    def s2(self):
        self.go(FadeIn(self.x1), FadeIn(self.e2, shift=UP * 0.15), count(self.n2, 0.6), rt=0.6)
        self.go(FadeIn(self.x2), FadeIn(self.e3, shift=UP * 0.15), count(self.n3, 1.0), rt=1.0)

    def s3(self):
        self.go(self.stagger(self.labs, 0.25, shift=UP * 0.15), rt=0.9)


DEV = [("Qwen3-Embedding-0.6B", 29, 19, 52, "−0.23", "75%"), ("Multilingual E5-large", 29, 17, 54, "−0.25", "85%"),
       ("BGE-M3", 25, 18, 57, "−0.32", "85%"), ("Kanana-2-1.3B", 24, 18, 58, "−0.34", "70%"),
       ("Qwen3-Embedding-4B", 21, 21, 58, "−0.37", "55%"), ("Korean Snowflake Arctic Embed", 22, 15, 63, "−0.41", "75%"),
       ("BM25", 21, 16, 63, "−0.42", "70%"), ("KURE-v1", 20, 13, 67, "−0.47", "75%"),
       ("Harrier-0.6B", 16, 20, 64, "−0.48", "55%"), ("KURE-v2", 19, 9, 72, "−0.53", "60%")]


def legend(note):
    g = VGroup()
    x = 120
    for name, col in (("Good", BLUE), ("Neutral", NEUTRAL), ("Bad", ORANGE)):
        g.add(rr(x, 252, 22, 22, 6, col, None, 0))
        t = tx(name, x + 32, 271, 24, 400, MUTED)
        g.add(t)
        x += 32 + wpx(t) + 28
    g.add(tx(note, 1800, 271, 24, 400, FAINT, "r"))
    return g


def stacked(x, y, w, h, parts, px, labels):
    """parts: [(pct, fill, ink)] left to right; returns VGroup of (segment, label) and the segment boxes."""
    g, boxes, cx = VGroup(), [], x
    for k, (pct, fill, ink) in enumerate(parts):
        pw = w * pct / 100
        cor = (10 if k == 0 else 0, 10 if k == 0 else 0, 10 if k == len(parts) - 1 else 0, 10 if k == len(parts) - 1 else 0)
        seg = rr(cx, y, pw, h, fill=fill, stroke=None, sw=0, corners=cor)
        lab = tx(labels[k], cx + pw / 2, y + h / 2 + 0.354 * px, px, 700, ink, "c")
        g.add(VGroup(seg, lab))
        boxes.append((cx, y, pw, h))
        cx += pw
    return g, boxes


class Dev(Slide):
    SLIDE = "dev"

    def build(self):
        self.leg = legend("100 rated stickers per system · 20 chats")
        self.head = VGroup(tx("mean", 1618, 318, 22, 700, FAINT, "r"), tx("success@5", 1800, 318, 22, 700, FAINT, "r"))
        self.rows, self.names, self.tags, self.s5, self.badbox, self.veils = [], [], [], [], [], []
        for i, (nm, g, n, b, mean, s5) in enumerate(DEV):
            y = 336 + i * 46
            name = tx(nm, 120, y + 29, 25, 600)
            bar, boxes = stacked(614, y, 820, 40, [(g, BLUE, "#ffffff"), (n, NEUTRAL, "#3a3935"), (b, ORANGE, "#ffffff")], 22,
                                 [str(g), str(n), str(b)])
            mv = tx(mean, 1618, y + 29, 25, 600, TEXT, "r")
            sv = tx(s5, 1800, y + 29, 25, 600, TEXT, "r")
            self.rows.append((name, bar, mv, sv))
            self.names.append(name)
            if i < 3:
                self.tags.append(chip("selected", 120 + wpx(name) + 12, y + 8, 18, 800, BLUE, "#ffffff", 10, 2, r=8))
            self.s5.append(rr(1800 - wpx(sv) - 14, y - 2, wpx(sv) + 28, 44, 10, BG, TEXT, 4, 0))
            bx, by, bw, bh = boxes[2]
            self.badbox.append(rr(bx + 2, by + 2, bw - 4, bh - 4, 0, BG, TEXT, 4, 0, corners=(0, 0, 8, 8)))
            self.veils.append(veil(110, y - 3, 1700, 46))
        self.blue = [tx(DEV[i][0], 120, 336 + i * 46 + 29, 25, 600, BLUE) for i in range(3)]
        self.calls = [callout(["The 0.6B Qwen model beat its <b>4B</b> sibling: mean <b>−0.23</b> vs <b>−0.37</b>"], 120, 812),
                      callout(["E5-large and BGE-M3 found a Good sticker in the top 5 for <b>17 of 20</b> chats …"], 120, 812),
                      callout(["… yet <b>54%</b> and <b>57%</b> of their recommended stickers were rated Bad"], 120, 812)]
        self.dimmed, self.cur_call, self.hl = set(), None, []

    def focus(self, keep):
        anims = []
        for i, v in enumerate(self.veils):
            if i not in keep and i not in self.dimmed:
                anims.append(FadeIn(v))
                self.dimmed.add(i)
            elif i in keep and i in self.dimmed:
                anims.append(FadeOut(v))
                self.dimmed.discard(i)
        return anims

    def say(self, k):
        anims = [FadeIn(self.calls[k], shift=UP * 0.15)]
        if self.cur_call is not None:
            anims.append(FadeOut(self.calls[self.cur_call], shift=UP * 0.15))
        self.cur_call = k
        return anims

    def s0(self):
        self.go(*self.title("Development results: human ratings"), FadeIn(self.leg), FadeIn(self.head), rt=0.9)
        self.go(LaggedStart(*[AnimationGroup(FadeIn(r[0], shift=RIGHT * 0.1),
                                             LaggedStart(*[GrowFromEdge(s[0], LEFT) for s in r[1]], lag_ratio=0.7),
                                             FadeIn(VGroup(*[s[1] for s in r[1]], r[2], r[3])))
                              for r in self.rows], lag_ratio=0.12), rt=2.2)

    def s1(self):
        self.go(*self.focus({0, 1, 2}), *[FadeOut(self.names[i]) for i in range(3)], *[FadeIn(b) for b in self.blue],
                *[FadeIn(t, scale=0.7) for t in self.tags], rt=0.7)

    def s2(self):
        self.go(*[FadeOut(b) for b in self.blue], *[FadeIn(self.names[i]) for i in range(3)], *self.focus({0, 4}), *self.say(0), rt=0.7)

    def s3(self):
        self.hl = [self.s5[1], self.s5[2]]
        self.go(*self.focus({1, 2}), *[Create(h) for h in self.hl], *self.say(1), rt=0.7)

    def s4(self):
        old, self.hl = self.hl, [self.badbox[1], self.badbox[2]]
        self.go(*[FadeOut(h) for h in old], *[Create(h) for h in self.hl], *self.say(2), rt=0.7)


# ---------------------------------------------------------------- 5 · evaluation set
class Kakao(Slide):
    SLIDE = "kakao"

    def build(self):
        self.c1 = VGroup(rr(120, 320, 560, 178), tx("THE OTHER PERSON'S MESSAGE", 158, 370, 24, 700, FAINT))
        self.p1 = [rr(158, 392, 484 * 0.8, 30, 15, THEM, None, 0), rr(158, 434, 484 * 0.55, 30, 15, THEM, None, 0)]
        self.ar = arrow(706, 409, 766, 409)
        self.c2 = VGroup(rr(792, 320, 560, 178), tx("THE USER'S REPLY", 830, 370, 24, 700, FAINT))
        self.p2 = rr(830 + 484 * 0.4, 392, 484 * 0.6, 30, 15, YEL, None, 0)
        self.n = counter("73,384", 116, 720, 150)
        self.src = lines(["Korean message–reply pairs in <b>KakaoChatData</b>,", "built from AI Hub's everyday-conversation data"],
                         760, 660, 30, 400, MUTED, lh=44, bc=TEXT)

    def s0(self):
        self.go(*self.title("Finding conversations where context matters",
                            "In a random sample, most replies mean the same thing with or without the previous message."), rt=0.9)
        self.go(FadeIn(self.c1, shift=UP * 0.12), *[GrowFromEdge(p, LEFT) for p in self.p1], rt=0.7)
        self.go(GrowArrow(self.ar), FadeIn(self.c2, shift=UP * 0.12), GrowFromEdge(self.p2, RIGHT), rt=0.7)

    def s1(self):
        self.go(count(self.n, 1.4), FadeIn(self.src, shift=LEFT * 0.15), rt=1.4)


class Labels(Slide):
    SLIDE = "labels"
    L = [("Strong", "753", ["Context changes the", "appropriate reaction"], ORANGE),
         ("Weak", "6,885", ["Context changes the", "interpretation or tone"], BLUE),
         ("Same", "38,840", ["Context doesn't change", "the reaction"], None),
         ("None", "14,266", ["No sticker would suit", "the exchange"], None)]

    def build(self):
        w = (1680 - 72) / 4
        self.cards, self.nums, self.defs, self.defs_on, self.rings, self.veils = [], [], [], [], [], []
        for i, (nm, cnt, d, col) in enumerate(self.L):
            x = 120 + i * (w + 24)
            n = counter(cnt, x + 30, 494, 60)
            self.nums.append(n)
            card = VGroup(rr(x, 350, w, 360, 26, CARD, col or LINE, 2), tx(nm, x + 32, 414, 40, 800, col or TEXT))
            self.cards.append(card)
            self.defs.append(lines(d, x + 32, 640, 26, 400, MUTED, lh=36))
            self.defs_on.append(lines(d, x + 32, 640, 29, 600, TEXT, lh=38))
            self.rings.append(ring(x, 350, w, 360, 26, col or TEXT, 5, 4))
            self.veils.append(veil(x - 12, 338, w + 24, 384))
        self.small = [tx("pairs", 0, 494, 24, 600, FAINT) for _ in self.L]
        self.foot = tx("60,744 pairs screened · labels are model judgments", 120, 768, 26, 400, MUTED)

    def s0(self):
        self.go(*self.title("Screening pairs with Claude Haiku", lede_lines=[
            "The judge reads the reply alone, then with the previous message,",
            "and decides whether the right reaction changes."]), rt=0.9)
        anims = []
        for i, c in enumerate(self.cards):
            x = 120 + i * ((1680 - 72) / 4 + 24)
            n = self.nums[i]
            place(self.small[i], x + 30 + wpx(n) + 10, 494)
            anims.append(AnimationGroup(FadeIn(c, shift=UP * 0.2), FadeIn(self.defs[i]), count(n, 1.0)))
        self.go(LaggedStart(*anims, lag_ratio=0.18), rt=1.5)
        self.go(FadeIn(VGroup(*self.small)), FadeIn(self.foot), rt=0.4)

    def s1(self):
        self.go(Create(self.rings[0]), FadeOut(self.defs[0]), FadeIn(self.defs_on[0]),
                *[FadeIn(self.veils[i]) for i in (1, 2, 3)], rt=0.7)

    def s2(self):
        self.go(FadeOut(self.rings[0]), FadeOut(self.defs_on[0]), FadeIn(self.defs[0]), FadeIn(self.veils[0]),
                FadeOut(self.veils[1]), rt=0.4)
        self.go(Create(self.rings[1]), FadeOut(self.defs[1]), FadeIn(self.defs_on[1]), rt=0.6)


class Funnel(Slide):
    SLIDE = "funnel"
    F = [("73,384", ["message–reply", "pairs"], "KAKAOCHATDATA"), ("60,744", ["pairs screened"], "CLAUDE HAIKU 5.5"),
         ("7,638", ["strong + weak", "pairs kept"], "SCREENING"),
         ("336", ["clearly connected,", "reactive, clean pairs"], "CLAUDE FABLE 5.2"), ("256", ["final conversations"], None)]

    def build(self):
        self.cards, self.nums, self.seps = [], [], []
        x = 120
        for i, (big, p, who) in enumerate(self.F):
            w = 320 if who is None else 292
            if who is None:
                g = VGroup(rr(x, 310, w, 330, 26, TEXT, None, 0), lines(p, x + 28, 442, 27, 400, "#d9d7d2", lh=38),
                           *self.split(x + 26, 556, w - 52))
                n = counter(big, x + 26, 394, 66, 800, "#ffffff")
                self.final = (x, w)
            else:
                g = VGroup(rr(x, 310, w, 330), lines(p, x + 28, 442, 27, 400, MUTED, lh=38),
                           tx(who, x + 28, 612, 20, 700, FAINT))
                n = counter(big, x + 26, 394, 66)
            self.cards.append(g)
            self.nums.append(n)
            x += w
            if i < 4:
                self.seps.append(tx("›", x + 20, 490, 44, 400, "#c3c1bb", "c"))
                x += 40
        fx, fw = self.final
        self.ring = ring(fx, 310, fw, 330, 26, BLUE, 6, 4)
        self.tag = tx("→ the test set for the final comparison", fx + fw, 712, 30, 700, BLUE, "r")

    @staticmethod
    def split(x, y, w):
        pw = (w - 10) / 2
        out = []
        for k, (s, col) in enumerate((("128 strong", ORANGE), ("128 weak", BLUE))):
            px0 = x + k * (pw + 10)
            out += [rr(px0, y, pw, 46, 12, col, None, 0), tx(s, px0 + pw / 2, y + 31, 22, 800, "#ffffff", "c")]
        return out

    def show(self, i, rt):
        a = [FadeIn(self.cards[i], shift=UP * 0.2), count(self.nums[i], rt)]
        if i:
            a.append(FadeIn(self.seps[i - 1], shift=RIGHT * 0.15))
        return AnimationGroup(*a)

    def s0(self):
        self.go(*self.title("Building the evaluation set"), rt=0.9)
        self.go(LaggedStart(*[self.show(i, 1.0) for i in range(3)], lag_ratio=0.3), rt=1.6)

    def s1(self):
        self.go(self.show(3, 0.8), rt=0.8)

    def s2(self):
        self.go(self.show(4, 0.8), rt=0.8)

    def s3(self):
        self.go(Create(self.ring), FadeIn(self.tag, shift=LEFT * 0.2), rt=0.7)


# ---------------------------------------------------------------- 6 · methods
def pipe(items, x, y, maxw):
    """Flow of small chips with arrows, wrapped to maxw. items: [(text, kind)] kind in '', 'e', 's'."""
    g, cx, cy = VGroup(), x, y
    sty = {"": (THEM, "#4b4a45"), "e": (BLUE_SOFT, BLUE_INK), "s": (ORANGE_SOFT, ORANGE_INK)}
    for k, (s, kind) in enumerate(items):
        fill, ink = sty[kind]
        c = chip(s, 0, 0, 20, 700, fill, ink, 12, 6, r=9)
        need = c.w + (30 if k < len(items) - 1 else 0)
        if cx > x and cx + need > x + maxw:
            cx, cy = x, cy + 44
        c.shift(P(cx, cy) - c[0].get_corner(UL))
        g.add(c)
        cx += c.w + 8
        if k < len(items) - 1:
            g.add(tx("→", cx, cy + 25, 20, 700, "#b6b4ae"))
            cx += 28
    return g


class Methods(Slide):
    SLIDE = "methods"
    M = [("Random", ["Picks a random sticker from the catalog"], [("catalog", ""), ("random draw", "")]),
         ("Reply", ["Uses only the user's reply as the query"], [("reply", ""), ("embed", "e"), ("nearest sticker", "")]),
         ("Context", ["Uses the entire conversation as the query"],
          [("conversation", ""), ("embed", "e"), ("nearest sticker", "")]),
         ("Gen", ["The SLM describes a fitting sticker; the", "description is the query"],
          [("conversation", ""), ("SLM writes description", "s"), ("embed", "e"), ("nearest", "")]),
         ("Gen + Pick", ["Same description, then the SLM picks one", "of the top ten"],
          [("SLM writes description", "s"), ("embed", "e"), ("top 10", ""), ("SLM picks", "s")]),
         ("Context + Pick", ["Selection without a generated query"],
          [("conversation", ""), ("embed", "e"), ("top 10", ""), ("SLM picks", "s")])]

    def build(self):
        w = (1680 - 44) / 3
        self.g1 = tx("EMBEDDING ONLY", 120, 274, 24, 700, FAINT)
        self.g2 = tx("WITH A SMALL LANGUAGE MODEL", 120, 558, 24, 700, FAINT)
        self.slm = chip("Qwen3.5-9B", 120 + wpx(self.g2) + 16, 534, 24, 700, ORANGE_SOFT, ORANGE_INK, 16, 6, r=10)
        self.ghost, self.real, self.on = [], [], []
        for i, (nm, ds, pp) in enumerate(self.M):
            x = 120 + (i % 3) * (w + 22)
            y, h = (292, 226) if i < 3 else (574, 270)
            self.ghost.append(VGroup(dashed(x, y, w, h), tx(nm, x + 30, y + 58, 38, 800, "#cfcdc7")))
            p = pipe(pp, x + 30, 0, w - 60)
            rows = 1 + int(round((p.get_top()[1] - p.get_bottom()[1]) * 100 - 36) // 40)
            p.shift(DOWN * U(y + h - 26 - 36 - 44 * (rows - 1)))
            self.real.append(VGroup(rr(x, y, w, h), tx(nm, x + 30, y + 58, 38, 800),
                                    lines(ds, x + 30, y + 98, 25, 400, MUTED, lh=34), p))
            self.on.append(rr(x, y, w, h, 26, BG, TEXT, 3, 0))
        self.cur = None

    def reveal(self, i):
        a = [FadeOut(self.ghost[i]), FadeIn(self.real[i][:3], shift=UP * 0.1),
             LaggedStart(*[FadeIn(c, shift=RIGHT * 0.1) for c in self.real[i][3]], lag_ratio=0.15), Create(self.on[i])]
        if self.cur is not None:
            a.append(FadeOut(self.on[self.cur]))
        self.cur = i
        return a

    def s0(self):
        self.go(*self.title("Six recommendation methods"), FadeIn(self.g1), FadeIn(self.g2), rt=0.9)
        self.go(self.stagger(self.ghost, 0.12, shift=UP * 0.15), rt=0.9)

    def s1(self):
        self.go(*self.reveal(0), rt=0.8)

    def s2(self):
        self.go(*self.reveal(1), rt=0.8)

    def s3(self):
        self.go(*self.reveal(2), rt=0.8)

    def s4(self):
        self.go(FadeIn(self.slm, scale=0.8), FadeOut(self.on[2]), rt=0.6)
        self.cur = None

    def s5(self):
        self.go(*self.reveal(3), rt=0.8)

    def s6(self):
        self.go(*self.reveal(4), rt=0.8)

    def s7(self):
        self.go(*self.reveal(5), rt=0.8)


class Workflows(Slide):
    SLIDE = "workflows"

    def build(self):
        self.img = ImageMobject(os.path.join(HERE, "..", "blog", "en", "fig5-workflows.png"))
        self.img.set_resampling_algorithm(RESAMPLING_ALGORITHMS["bicubic"])
        self.img.width = U(1560)
        self.img.move_to(P(960, 246 + 1560 * 1081 / 2400 / 2))
        k = 1560 / 2400
        x0, y0 = 180, 246
        bx0, by0, bx1, by1 = 1024, 96, 1268, 800   # shared record index, in figure pixels
        self.hl = rr(x0 + bx0 * k - 8, y0 + by0 * k - 8, (bx1 - bx0) * k + 16, (by1 - by0) * k + 16, 18, BG, BLUE, 5, 0)

    def s0(self):
        self.go(*self.title("All methods search the same 6,504 records"), FadeIn(self.img, shift=UP * 0.15), rt=0.9)
        self.go(Create(self.hl), rt=0.8)
        self.go(Indicate(self.hl, color=BLUE, scale_factor=1.03), rt=0.6)


class Judges(Slide):
    SLIDE = "judges"
    IDS = ["92234-2521056", "176612-7656816", "171100-6425719", "175760-7361729", "176298-7724092", "166518-5678875"]
    START = [3, 5, 0, 4, 1, 2]   # where each sticker sits before the shuffle

    def build(self):
        self.sheet = VGroup(rr(120, 250, 1060, 462), tx("JUDGE SHEET (ILLUSTRATION)", 158, 298, 22, 700, FAINT),
                            bubble("나 이번에도 떨어졌어..", None, "them", 158, 314, px=27, padx=22, pady=12),
                            bubble("괜찮아 다음에 붙으면 되지", None, "me", 1142, 388, "r", px=27, padx=22, pady=12),
                            tx("STICKERS, SHUFFLED AND NUMBERED", 158, 494, 22, 700, FAINT))
        s = (1060 - 76 - 5 * 14) / 6
        self.slots = [158 + i * (s + 14) for i in range(6)]
        self.tiles = [tile(sid, self.slots[self.START[i]], 512, s, 16) for i, sid in enumerate(self.IDS)]
        self.s = s
        self.nos = []
        for i in range(6):
            x = self.slots[i] - 6
            self.nos.append(VGroup(rr(x, 506, 40, 40, 12, TEXT, None, 0), tx(str(i + 1), x + 20, 534, 22, 800, "#ffffff", "c")))
        self.meth = VGroup(*[tx("method hidden", self.slots[i] + s / 2, 692, 19, 700, FAINT, "c") for i in range(6)])
        self.j = [VGroup(rr(1230, 250, 570, 112), tx("Sol", 1262, 300, 34, 800), tx("gpt-6.2-sol", 1262, 340, 24, 400, MUTED, font="Menlo")),
                  VGroup(rr(1230, 384, 570, 112), tx("Terra", 1262, 434, 34, 800), tx("gpt-6.1-terra", 1262, 474, 24, 400, MUTED, font="Menlo"))]
        rw = (570 - 24) / 3
        self.rub = VGroup()
        for i, (nm, fill, ink) in enumerate([("Good", BLUE_SOFT, BLUE_INK), ("Neutral", THEM, "#55534e"), ("Bad", ORANGE_SOFT, ORANGE_INK)]):
            x = 1230 + i * (rw + 12)
            self.rub.add(VGroup(rr(x, 526, rw, 56, 14, fill, None, 0), tx(nm, x + rw / 2, 563, 26, 800, ink, "c")))
        self.hidden = lines(["Hidden from judges: <b>method names, similarity</b>", "<b>scores, annotations, and the SLM's reasons</b>.",
                             "They rate the images themselves."], 1230, 632, 26, 400, MUTED, lh=39, bc=TEXT)

    def s0(self):
        self.go(*self.title("Blind evaluation with two model judges"), FadeIn(self.sheet, shift=UP * 0.12), rt=0.9)
        self.go(LaggedStart(*[FadeIn(t, scale=0.7) for t in self.tiles], lag_ratio=0.1),
                self.stagger(self.j, 0.3, shift=LEFT * 0.2), rt=0.8)
        self.go(*[t.animate(path_arc=PI / 2).move_to(P(self.slots[i] + self.s / 2, 512 + self.s / 2))
                  for i, t in enumerate(self.tiles)], FadeIn(self.rub, shift=UP * 0.1), rt=0.9)
        self.go(LaggedStart(*[FadeIn(n, scale=0.5) for n in self.nos], lag_ratio=0.12), rt=0.6)

    def s1(self):
        self.go(LaggedStart(*[FadeIn(m, shift=UP * 0.08) for m in self.meth], lag_ratio=0.1),
                FadeIn(self.hidden, shift=UP * 0.12), rt=0.9)


# ---------------------------------------------------------------- 7 · results
RES = [("random", "Random", "", 14.5, 40.4, "14.5%", "[12.2, 16.7]"),
       ("reply", "Reply", "reply only", 34.4, 39.1, "34.4%", "[30.8, 38.0]"),
       ("context", "Context", "whole conversation", 25.7, 45.2, "25.7%", "[22.7, 28.9]"),
       ("gen", "Gen", "SLM-written query", 52.3, 13.7, "52.3%", "[48.7, 56.1]"),
       ("genpick", "Gen + Pick", "+ SLM picks 1 of 10", 55.9, 12.5, "55.9%", "[52.3, 59.6]"),
       ("ctxpick", "Context + Pick", "extra condition", 38.0, 34.1, "38.0%", "[34.6, 41.4]")]


class Results(Slide):
    SLIDE = "results"

    def build(self):
        self.leg = legend("256 conversations · 3 embedders · 2 judges, pooled")
        self.head = tx("Good rate <span weight=\"600\">[95% interval]</span>", 1336, 318, 22, 700, FAINT)
        self.rows, self.badbox, self.veils, self.numend, self.ids = [], {}, {}, {}, []
        for i, (rid, nm, sub, g, b, gt, ci) in enumerate(RES):
            y = 336 + i * 68
            n = round(100 - g - b, 1)
            name = VGroup(tx(nm, 120, y + (26 if sub else 38), 30, 600))
            if sub:
                name.add(tx(sub, 120, y + 50, 20, 600, FAINT))
            bar, boxes = stacked(548, y, 760, 56, [(g, BLUE, "#ffffff"), (n, NEUTRAL, "#3a3935"), (b, ORANGE, "#ffffff")], 25,
                                 [f"{round(g)}%", f"{round(n)}%", f"{round(b)}%"])
            g1 = tx(gt, 1336, y + 38, 28, 700)
            g2 = tx(ci, 1336 + wpx(g1) + 10, y + 38, 22, 400, FAINT)
            self.numend[rid] = 1336 + wpx(g1) + 10 + wpx(g2) + 14
            self.rows.append((name, bar, VGroup(g1, g2)))
            bx, by, bw, bh = boxes[2]
            self.badbox[rid] = rr(bx + 2, by + 2, bw - 4, bh - 4, 0, BG, TEXT, 4, 0, corners=(0, 0, 8, 8))
            self.veils[rid] = veil(110, y - 5, 1700, 66)
            self.ids.append(rid)
        self.dimmed, self.badges, self.boxed = set(), {}, []
        self.ci = self.ci_card()

    def badge(self, rid, s, up):
        i = self.ids.index(rid)
        return chip(s, self.numend[rid], 336 + i * 68 + 14, 22, 800, BLUE if up else TEXT, "#ffffff", 12, 2, r=8)

    def ci_card(self):
        X = lambda v: 154 + (v - 45) / 17 * 900
        g = VGroup(rr(120, 752, 1680, 152))
        shade = Rectangle(width=U(X(56.1) - X(52.3)), height=U(66)).set_fill(BLUE, 0.10).set_stroke(width=0)
        shade.move_to(P((X(52.3) + X(56.1)) / 2, 776 + 33))
        g.add(shade)
        self.ci_lines = []
        for nm, lo, hi, m, y, col in (("Gen", 48.7, 56.1, 52.3, 788, BLUE), ("Gen + Pick", 52.3, 59.6, 55.9, 824, TEXT)):
            ln = Line(P(X(lo), y), P(X(hi), y)).set_stroke(col, 10)
            dot = Dot(P(X(m), y), radius=U(11), color=col)
            lab = tx(nm, X(hi) + 16, y + 8, 22, 700, col)
            self.ci_lines.append((ln, dot, lab))
        ticks = VGroup(*[tx(f"{t}%", X(t), 890, 20, 400, FAINT, "c") for t in (45, 50, 55, 60)])
        g.add(ticks, lines(["The 95% intervals of <b>Gen</b> and <b>Gen + Pick</b> overlap:",
                            "the gain from picking is not statistically clear."], 1110, 820, 28, 400, TEXT, lh=40))
        return g

    def focus(self, keep):
        anims = []
        for rid, v in self.veils.items():
            if rid not in keep and rid not in self.dimmed:
                anims.append(FadeIn(v))
                self.dimmed.add(rid)
            elif rid in keep and rid in self.dimmed:
                anims.append(FadeOut(v))
                self.dimmed.discard(rid)
        return anims

    def set_badges(self, spec):
        anims = []
        for rid, b in list(self.badges.items()):
            anims.append(FadeOut(b))
            del self.badges[rid]
        for rid, (s, up) in spec.items():
            self.badges[rid] = self.badge(rid, s, up)
            anims.append(FadeIn(self.badges[rid], shift=LEFT * 0.12))
        return anims

    def s0(self):
        self.go(*self.title("Final comparison"), FadeIn(self.leg), FadeIn(self.head), rt=0.8)
        self.go(LaggedStart(*[AnimationGroup(FadeIn(r[0], shift=RIGHT * 0.1),
                                             LaggedStart(*[GrowFromEdge(s[0], LEFT) for s in r[1]], lag_ratio=0.7),
                                             FadeIn(VGroup(*[s[1] for s in r[1]]), r[2]))
                              for r in self.rows], lag_ratio=0.15), rt=1.6)

    def s1(self):
        self.go(*self.focus({"random"}), rt=0.5)

    def s2(self):
        self.go(*self.focus({"random", "reply"}), rt=0.5)

    def s3(self):
        self.go(*self.focus({"reply", "context"}), *self.set_badges({"context": ("−8.7 pts vs Reply", False)}), rt=0.6)

    def s4(self):
        self.go(*self.set_badges({"gen": ("+17.9 pts vs Reply", True)}), *self.focus({"reply", "gen"}), rt=0.6)

    def s5(self):
        self.boxed = [self.badbox["reply"], self.badbox["gen"]]
        self.go(*self.set_badges({"reply": ("Bad 39.1%", False), "gen": ("Bad 13.7%", True)}),
                *[Create(b) for b in self.boxed], rt=0.6)

    def s6(self):
        self.go(*[FadeOut(b) for b in self.boxed], *self.set_badges({"genpick": ("+3.6 pts vs Gen", True)}),
                *self.focus({"gen", "genpick"}), rt=0.6)

    def s7(self):
        self.go(FadeIn(self.ci, shift=UP * 0.15), rt=0.5)
        self.go(*[AnimationGroup(Create(ln), FadeIn(dot, scale=0.5), FadeIn(lab)) for ln, dot, lab in self.ci_lines], rt=0.8)


class Cands(Slide):
    SLIDE = "cands"
    IDS = ["176627-7678780", "175918-7698907", "170728-7401700", "176304-7618970", "175310-7668852", "176047-7757803",
           "175882-7534450", "163269-7620822", "175798-7764081", "176503-7758590"]
    B = [("A Good sticker is among the ten", "242 / 256 · 95%", 94.5, "#77756f"),
         ("The nearest candidate is Good", "111 / 256 · 43%", 43.4, "#9fc4ee"),
         ("The SLM's pick is Good", "125 / 256 · 49%", 48.8, BLUE)]

    def build(self):
        s = (1680 - 9 * 14) / 10
        self.tiles = []
        for i, sid in enumerate(self.IDS):
            x = 120 + i * (s + 14)
            no = str(i + 1)
            t = T(no, 18, 700, MUTED, font="Menlo")
            bw = wpx(t) + 18
            badge = VGroup(rr(x + s - bw + 6, 246 + s - 24, bw, 30, 8), place(t, x + s - bw / 2 + 6, 246 + s - 3, "c"))
            self.tiles.append(Group(tile(sid, x, 246, s, 16), badge))
        self.cap = tx("BGE-M3's ten nearest stickers to the Gen description, rated by both judges, for each of the 256 conversations",
                      120, 450, 26, 400, MUTED)
        self.bars = []
        for i, (lab, val, pct, col) in enumerate(self.B):
            y = 482 + i * 98
            track = rr(120, y + 40, 1680, 40, 10, "#efede8", None, 0)
            fill = rr(120, y + 40, 1680 * pct / 100, 40, 10, col, None, 0)
            self.bars.append((VGroup(tx(lab, 120, y + 28, 29, 400), tx(val, 1800, y + 28, 29, 700, TEXT, "r"), track), fill))
        self.call = callout(["In <b>117</b> conversations a Good sticker was available but the SLM picked something else:",
                             "<b>selection, not retrieval, is the bottleneck.</b>"], 120, 790, 1680, px=29, lh=40, pady=18)

    def bar(self, i):
        t, f = self.bars[i]
        return AnimationGroup(FadeIn(t, shift=UP * 0.1), GrowFromEdge(f, LEFT))

    def s0(self):
        self.go(*self.title("Was a good sticker among the ten candidates?"), rt=0.9)
        self.go(LaggedStart(*[FadeIn(t, shift=UP * 0.15) for t in self.tiles], lag_ratio=0.08), FadeIn(self.cap), rt=1.2)

    def s1(self):
        self.go(self.bar(0), rt=0.9)

    def s2(self):
        self.go(LaggedStart(self.bar(1), self.bar(2), lag_ratio=0.5), rt=1.2)

    def s3(self):
        self.go(FadeIn(self.call, shift=UP * 0.2), rt=0.6)


# ---------------------------------------------------------------- 9 · conclusion
class Summary(Slide):
    SLIDE = "summary"
    S = [(["Collected a Korean", "meme sticker", "dataset"], "8,218", ["DCCON stickers from the", "weekly top 100 packages"]),
         (["Generated", "structured", "annotations"], "6,504", ["records with 65,040 example", "messages"]),
         (["Compared nine", "embedding models"], "1,000", ["human ratings, plus a BM25", "baseline"]),
         (["Evaluated six", "recommendation", "methods"], "256", ["context-dependent", "conversations, two model", "judges"])]

    def build(self):
        w = (1680 - 72) / 4
        self.cards, self.nums = [], []
        for i, (h, big, p) in enumerate(self.S):
            x = 120 + i * (w + 24)
            pb = 652
            self.cards.append(VGroup(rr(x, 250, w, 500), rr(x + 32, 284, 64, 64, 18, BLUE, None, 0),
                                     tx(str(i + 1), x + 64, 328, 34, 800, "#ffffff", "c"),
                                     lines(h, x + 32, 410, 36, 800, TEXT, lh=43), lines(p, x + 32, pb, 25, 400, MUTED, lh=35)))
            self.nums.append(counter(big, x + 30, 602, 66))

    def show(self, i):
        return [FadeIn(self.cards[i], shift=UP * 0.2), count(self.nums[i], 1.0)]

    def s0(self):
        self.go(*self.title("Summary"), *self.show(0), rt=1.0)

    def s1(self):
        self.go(*self.show(1), rt=0.9)

    def s2(self):
        self.go(*self.show(2), rt=0.9)

    def s3(self):
        self.go(*self.show(3), rt=0.9)


class Finding(Slide):
    SLIDE = "finding"

    def build(self):
        def side(x, k, kc, h, big, bad, border):
            c = VGroup(rr(x, 250, 785, 470, 26, CARD, border, 4 if border != LINE else 2), tx(k, x + 46, 314, 26, 800, kc),
                       tx(h, x + 46, 366, 36, 700))
            n = counter(big, x + 40, 556, 140)
            return c, n, tx(f"<b>{bad}</b> Bad", x + 46, 628, 32, 400, MUTED, bc=ORANGE)
        self.l, self.ln, self.lb = side(120, "CONTEXT", FAINT, "Embed the conversation directly", "25.7%", "45.2%", LINE)
        self.w, self.wn, self.wb = side(1015, "GEN", BLUE, "Let the SLM write the retrieval query", "52.3%", "13.7%", BLUE)
        self.wring = ring(1015, 250, 785, 470, 26, BLUE, 4, 4)
        self.ar = arrow(925, 485, 995, 485, "#c3c1bb", 6, 26)

    def good(self, n):
        return tx("Good", n.get_right()[0] * 100 + 960 + 14, 556, 40, 700, MUTED)

    def s0(self):
        self.go(*self.title("Main finding"), FadeIn(self.l, shift=UP * 0.15), count(self.ln, 1.2), rt=1.2)
        self.go(FadeIn(self.good(self.ln)), FadeIn(self.lb), rt=0.5)

    def s1(self):
        self.go(GrowArrow(self.ar), FadeIn(self.w, shift=LEFT * 0.2), count(self.wn, 1.2), rt=1.2)
        self.go(FadeIn(self.good(self.wn)), FadeIn(self.wb), Create(self.wring), rt=0.6)


class Limits(Slide):
    SLIDE = "limits"
    L = [("SELECTION", "Candidate selection", [["A Good sticker was among the", "ten in <b>242</b> of 256 conversations."],
                                                ["The SLM picked one in only <b>125</b>."]]),
         ("ANNOTATION", "Annotation quality", [["Misread text and objects,", "invented animation,", "unsupported emotion labels."],
                                                ["One visual error spreads through", "the whole record."]]),
         ("EVALUATION", "Model judges", [["Final ratings come from <b>two GPT</b>", "<b>models</b>, not people."],
                                         ["Human ratings exist only for the", "20 development chats."]])]

    def build(self):
        w = (1680 - 52) / 3
        self.cards = []
        for i, (k, h, paras) in enumerate(self.L):
            x = 120 + i * (w + 26)
            g = VGroup(rr(x, 250, w, 450), tx(k, x + 42, 308, 24, 800, ORANGE), tx(h, x + 42, 362, 40, 800))
            yb = 430
            for p in paras:
                g.add(lines(p, x + 42, yb, 27, 400, MUTED, lh=40, bc=TEXT))
                yb += 40 * len(p) + 18
            self.cards.append(g)

    def s0(self):
        self.go(*self.title("What still needs work"), FadeIn(self.cards[0], shift=UP * 0.2), rt=0.9)

    def s1(self):
        self.go(FadeIn(self.cards[1], shift=UP * 0.2), rt=0.7)

    def s2(self):
        self.go(FadeIn(self.cards[2], shift=UP * 0.2), rt=0.7)


class Github(Slide):
    SLIDE = "github"

    def build(self):
        self.h = tx("Code, data access, and results", 140, 332, 64, 800)
        self.url = tx("github.com/yeodakyum/dccon-experiments", 140, 414, 44, 700, BLUE)
        self.items = VGroup()
        for k, s in enumerate(["Source code: crawler, annotation, retrieval, demo", "Dataset access instructions",
                               "Experimental results and the full write-up"]):
            yb = 500 + k * 61
            self.items.add(VGroup(Dot(P(146, yb - 11), radius=U(6), color=BLUE), tx(s, 178, yb, 32, 400, "#3c3b37")))
        qr = ImageMobject(os.path.join(HERE, "assets", "qr.png"))
        qr.set_resampling_algorithm(RESAMPLING_ALGORITHMS["nearest"])
        qr.height = U(320)
        qr.move_to(P(1590, 420))
        self.qr = Group(rr(1400, 230, 380, 430), qr, tx("scan for the repository", 1590, 626, 22, 400, MUTED, "c"))
        self.thanks = VGroup(tx("Thank you", 960, 520, 150, 900, TEXT, "c"),
                             lines(["Read the Room: Building and Evaluating Korean Meme Sticker Retrieval",
                                    "Shin Yunsu · Yeo Dakyum · Hanyang University"], 960, 604, 32, 400, MUTED, lh=51, al="c"),
                             tx("github.com/yeodakyum/dccon-experiments", 960, 724, 34, 700, BLUE, "c"))

    def s0(self):
        self.go(Write(self.h), FadeIn(self.qr, scale=0.9), rt=0.9)
        self.go(FadeIn(self.url, shift=UP * 0.1), self.stagger(self.items, 0.2, shift=RIGHT * 0.15), rt=0.9)

    def s1(self):
        self.go(*[FadeOut(m) for m in (self.h, self.url, self.items, self.qr)], rt=0.4)
        self.go(Write(self.thanks[0]), FadeIn(self.thanks[1:], shift=UP * 0.1), rt=1.2)


ORDER = [Title, Task, Same, Collect, Raw, Pilots, Sad, Schema, Frames, Totals, Embed, Dev, Kakao, Labels, Funnel,
         Methods, Workflows, Judges, Results, Cands, Summary, Finding, Limits, Github]
