"""Render every manim scene in scenes.py and join them, frame-exact, into build/manim/slides.mp4.

The joined track runs for the whole narration. The slide before the demo is held through the demo; compose.py puts the
recorded demo on top of that stretch.

python render_manim.py              # render all scenes (in parallel), then join
python render_manim.py Dev Results  # re-render only these scenes, then join
"""
import glob
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "build", "manim")
FPS = 30
JOBS = int(os.environ.get("JOBS", "4"))


def frames(t):
    return int(round(t * FPS))


def main():
    sys.path.insert(0, HERE)
    import scenes  # noqa: E402  (reads build/timeline.json)

    order = [c for c in scenes.ORDER]
    only = set(sys.argv[1:])
    todo = [c.__name__ for c in order if not only or c.__name__ in only]
    groups = [todo[i::JOBS] for i in range(JOBS) if todo[i::JOBS]]

    def run(job):
        k, names = job
        cmd = [sys.executable, "-m", "manim", "-r", "1920,1080", "--fps", str(FPS), "--disable_caching",
               "--media_dir", os.path.join(MEDIA, f"job{k}"), "--progress_bar", "none", os.path.join(HERE, "scenes.py"), *names]
        r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"manim failed for {names}:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
        print("rendered", " ".join(names), file=sys.stderr, flush=True)

    with ThreadPoolExecutor(len(groups)) as ex:
        list(ex.map(run, enumerate(groups)))   # one media dir per process: manim's text cache is not shared safely

    # join: each clip is padded (last frame held) or trimmed to its exact span on the global frame grid
    total = int(math.ceil(scenes.SPANS["github"]["t1"] * FPS))
    inputs, chains, labels = [], [], []
    for k, c in enumerate(order):
        sp = scenes.SPANS[c.SLIDE]
        end = sp["t1"]
        if sp["next"] == "demo":
            end = scenes.SPANS[scenes.SPANS["demo"]["next"]]["t0"]
        n = (total if k == len(order) - 1 else frames(end)) - frames(sp["t0"])
        clip = max(glob.glob(os.path.join(MEDIA, "**", "1080p30", c.__name__ + ".mp4"), recursive=True), key=os.path.getmtime)
        inputs += ["-i", clip]
        chains.append(f"[{k}:v]tpad=stop_mode=clone:stop_duration={n / FPS + 2:.2f},trim=end_frame={n},setpts=PTS-STARTPTS[v{k}]")
        labels.append(f"[v{k}]")
    graph = ";".join(chains) + ";" + "".join(labels) + f"concat=n={len(order)}:v=1:a=0[out]"
    out = os.path.join(MEDIA, "slides.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", graph, "-map", "[out]",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-pix_fmt", "yuv420p", "-r", str(FPS), out],
                   check=True)
    got = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                          "stream=nb_read_frames", "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip()
    print(f"slides.mp4: {got} frames (expected {total})")


if __name__ == "__main__":
    main()
