"""Copy the stickers the slides show into assets/stickers/ (first frame for GIFs; five frames for the strip),
and draw the repository QR code into assets/qr.png."""
import json
import os

import qrcode
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
DATA = os.path.join(REPO, "data", "week")
OUT = os.path.join(HERE, "assets", "stickers")

GRID = [  # drawn characters only, no photos of real people
    "176627-7678780", "154129-5070061", "166518-5678875", "137267-7001634", "175760-7361729", "176304-7618970",
    "175918-7698907", "166499-5677829", "176503-7758590", "176612-7656816", "171100-6425719", "170728-7401700",
    "171847-6169609", "165198-5611201", "176740-7720353", "176747-7734682", "175798-7764081", "175310-7668852",
    "173617-7744635", "176047-7757803", "176298-7724092", "175882-7534450", "163269-7620822", "175964-7441788",
]
SINGLE = {
    "cry": "171100-6425661",      # 엉엉ㅠ, sadness
    "comfort": "92234-2521056",   # a dumpling comforting a crying dumpling
    "ghost": "171686-6203565",    # record (a) of the quality audit
}
STRIP = "173617-7744635"          # cat turns around and raises a star (8 frames)
RAW_PACKAGE = "154129"            # 생각이많아진애옹: every sticker titled with a number
REPO_URL = "https://github.com/yeodakyum/dccon-experiments"


def load_rows():
    rows = {}
    for line in open(os.path.join(DATA, "stickers.jsonl")):
        r = json.loads(line)
        rows[f"{r['package_id']}-{r['sticker_id']}"] = r
    return rows


def save(im, name, size=None):
    im = im.convert("RGBA")
    if size:
        im = im.resize((size, size), Image.LANCZOS)
    im.save(os.path.join(OUT, name + ".png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = load_rows()
    for sid in GRID + list(SINGLE.values()):
        im = Image.open(os.path.join(DATA, rows[sid]["image_path"]))
        im.seek(0)
        save(im, sid)
    im = Image.open(os.path.join(DATA, rows[STRIP]["image_path"]))
    n = im.n_frames
    for k, p in enumerate((0, 0.25, 0.5, 0.75, 1.0)):
        im.seek(round(p * (n - 1)))
        save(im, f"strip-{k}")
    raw = [r for r in rows.values() if r["package_id"] == RAW_PACKAGE and r["image_status"] == "ok"]
    raw.sort(key=lambda r: r["sort"])
    meta = []
    for r in raw[:6]:
        im = Image.open(os.path.join(DATA, r["image_path"]))
        im.seek(0)
        save(im, f"raw-{r['sort']}")
        meta.append(dict(sort=r["sort"], title=r["title"]))
    pk = {json.loads(l)["package_id"]: json.loads(l) for l in open(os.path.join(DATA, "packages.jsonl"))}[RAW_PACKAGE]
    json.dump(dict(package=dict(title=pk["title"], tags=pk["tags"], rank=pk["rank"], description=pk["description"]),
                   stickers=meta), open(os.path.join(OUT, "raw.json"), "w"), ensure_ascii=False, indent=1)
    qrcode.make(REPO_URL, border=1, box_size=12).save(os.path.join(HERE, "assets", "qr.png"))
    print("ok", len(os.listdir(OUT)), "files;", pk["title"], pk["tags"], repr(pk["description"])[:80], meta)


if __name__ == "__main__":
    main()
