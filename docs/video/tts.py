"""Synthesize every narration beat with Gemini 3.8 Flash TTS (via OpenRouter) and write build/timeline.json +
build/narration.wav.

Needs OPENROUTER_API_KEY in the environment or in the repository's .env. Each beat is cached under build/audio/ by a
hash of model, voice and text, so a rerun only calls the API for sentences that changed.

If faster-whisper is installed, every clip is transcribed: the word timestamps place the mid-sentence build steps
(`at` in narration.py) and the transcript is compared with the script as a pronunciation check. Without it, the steps
are placed by character position.
"""
import difflib
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import soundfile as sf

from narration import BEATS

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
CACHE = os.path.join(BUILD, "audio")
MODEL = os.environ.get("TTS_MODEL", "google/gemini-3.8-flash-tts")
VOICE = os.environ.get("VOICE", "Charon")
URL = "https://openrouter.ai/api/v1/audio/speech"
SR = 24000
TARGET_DB = -18.0    # speech loudness every clip is matched to

LEAD_IN = 0.8        # silence before the first word
GAP_STEP = 0.40      # between sentences on the same slide
GAP_SLIDE = 0.75     # when the slide changes
GAP_SECTION = 1.15   # when the section changes
TAIL = 2.5           # hold after "Thank you."


def api_key():
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"]
    env = os.path.join(HERE, "..", "..", ".env")
    for line in open(env):
        if line.startswith("OPENROUTER_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    sys.exit("OPENROUTER_API_KEY is not set")


def synthesize(text, key):
    body = json.dumps({"model": MODEL, "input": text, "voice": VOICE, "response_format": "wav"}).encode()
    for attempt in range(6):
        req = urllib.request.Request(URL, data=body, headers={"Authorization": f"Bearer {key}",
                                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                x, sr = sf.read(io.BytesIO(r.read()), dtype="float32")
                assert sr == SR, sr
                return x if x.ndim == 1 else x.mean(axis=1)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            code = getattr(e, "code", None)
            if code not in (None, 402, 408, 429, 500, 502, 503, 504) or attempt == 5:
                raise
            time.sleep(2 + 3 * attempt)


def trim(x, thresh=0.006, pad=0.04):
    idx = np.where(np.abs(x) > thresh)[0]
    if not len(idx):
        return x
    a = max(0, idx[0] - int(pad * SR))
    b = min(len(x), idx[-1] + int(pad * SR * 2))
    return x[a:b]


def level(x):
    """Match the loudness of voiced frames to TARGET_DB, keeping peaks under -1 dBFS."""
    f = x[: len(x) // 480 * 480].reshape(-1, 480)
    rms = np.sqrt((f ** 2).mean(axis=1))
    voiced = rms[rms > rms.max() * 0.1]
    gain = 10 ** (TARGET_DB / 20) / max(1e-6, np.sqrt((voiced ** 2).mean()))
    gain = min(gain, 0.89 / max(1e-6, np.abs(x).max()))
    return (x * gain).astype(np.float32)


def words(s):
    return re.findall(r"[a-z0-9]+", s.lower().replace("-", " ").replace(",", ""))


class Aligner:
    """Word timestamps from faster-whisper, used for `at` steps and as a pronunciation check."""

    def __init__(self, needed=True):
        self.model = None
        if not needed:
            return
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            self.model = None
            print("faster-whisper not installed: steps placed by character position", file=sys.stderr)
            return
        self.model = WhisperModel(os.environ.get("WHISPER", "small.en"), device="cpu", compute_type="int8")

    def run(self, x):
        t = np.arange(0, len(x) / SR, 1 / 16000)
        x16 = np.interp(t, np.arange(len(x)) / SR, x).astype(np.float32)
        segs, _ = self.model.transcribe(x16, beam_size=5, language="en", word_timestamps=True)
        out = []
        for s in segs:
            for w in s.words:
                for p in words(w.word):
                    out.append((p, w.start))
        return out

    def place(self, say, heard, phrase):
        """Time (s) at which `phrase` starts in the clip, matched through the transcript."""
        ref = words(say)
        pre = len(words(say[: say.find(phrase)]))
        hw = [w for w, _ in heard]
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ref, hw, autojunk=False).get_opcodes():
            if i1 <= pre < i2:
                if tag == "equal":
                    return heard[j1 + pre - i1][1]
                if j1 < len(heard):
                    return heard[j1][1]
        return None


def main():
    os.makedirs(CACHE, exist_ok=True)
    key = api_key()
    jobs = []
    for i, b in enumerate(BEATS):
        say = b.get("say", b["text"])
        h = hashlib.sha1(f"{MODEL}|{VOICE}|{say}".encode()).hexdigest()[:12]
        jobs.append((i, say, os.path.join(CACHE, f"{i:03d}-{h}.wav")))
    todo = [j for j in jobs if not os.path.exists(j[2])]

    def run(job):
        i, say, path = job
        x = level(trim(synthesize(say, key)))
        sf.write(path, x, SR)
        print(f"tts {i:03d} {len(x) / SR:5.2f}s  {say[:70]}", file=sys.stderr, flush=True)

    with ThreadPoolExecutor(2) as ex:   # OpenRouter answers 402 to bursts of parallel speech requests
        list(ex.map(run, todo))

    al = Aligner(needed=any(not os.path.exists(p[:-4] + ".words.json") for _, _, p in jobs))
    clips, report = [], []
    for (i, say, path), b in zip(jobs, BEATS):
        x, _ = sf.read(path, dtype="float32")
        dur = len(x) / SR
        cache = path[:-4] + ".words.json"
        if os.path.exists(cache):
            heard = [tuple(w) for w in json.load(open(cache))]
        elif al.model:
            heard = al.run(x)
            json.dump(heard, open(cache, "w"))
        else:
            heard = None
        subs = []
        for phrase, step in b.get("at", []):
            ts = al.place(say, heard, phrase) if heard else None
            if ts is None:
                ts = dur * say.find(phrase) / len(say)
            subs.append((ts, step))
        if heard is not None:
            r = difflib.SequenceMatcher(None, words(say), [w for w, _ in heard]).ratio()
            report.append((r, i, say, " ".join(w for w, _ in heard)))
        clips.append((x, subs))

    out, beats, t = [np.zeros(int(LEAD_IN * SR), np.float32)], [], LEAD_IN
    for i, (b, (x, subs)) in enumerate(zip(BEATS, clips)):
        dur = len(x) / SR
        nxt = BEATS[i + 1] if i + 1 < len(BEATS) else None
        if nxt is None:
            gap = TAIL
        elif nxt["sec"] != b["sec"]:
            gap = GAP_SECTION
        elif nxt["slide"] != b["slide"]:
            gap = GAP_SLIDE
        else:
            gap = GAP_STEP
        gap += b.get("hold", 0.0)
        beats.append(dict(i=i, sec=b["sec"], slide=b["slide"], step=b.get("step"), cue=b.get("cue"),
                          text=b["text"], start=round(t, 3), speech=round(dur, 3), end=round(t + dur + gap, 3),
                          subs=[(round(t + s, 3), st) for s, st in subs]))
        out += [x, np.zeros(int(gap * SR), np.float32)]
        t += dur + gap
    audio = np.concatenate(out)
    sf.write(os.path.join(BUILD, "narration.wav"), audio, SR)
    json.dump(dict(duration=round(len(audio) / SR, 3), voice=f"{MODEL} / {VOICE}", beats=beats),
              open(os.path.join(BUILD, "timeline.json"), "w"), ensure_ascii=False, indent=1)

    if report:
        report.sort()
        print(f"transcript match: mean {np.mean([r for r, *_ in report]):.3f}")
        for r, i, say, heard in report[:6]:
            print(f"  {r:.2f} #{i:02d}  say:   {say}\n             heard: {heard}")
    print(f"total {len(audio) / SR:.1f}s  ({len(audio) / SR / 60:.2f} min)")
    by_sec = {}
    for b in beats:
        by_sec.setdefault(b["sec"], [b["start"], b["end"]])[1] = b["end"]
    for s, (a, e) in by_sec.items():
        print(f"  section {s}: {a:6.1f}-{e:6.1f}  ({e - a:5.1f}s)")


if __name__ == "__main__":
    main()
