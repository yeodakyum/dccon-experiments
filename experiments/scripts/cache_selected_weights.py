"""Preload selected public model weights over HTTP, verifying Hub SHA-256.

Useful when the Hub's normal large-file downloader stalls on Windows.
Small model/tokenizer configuration files are still fetched by Transformers.
"""
import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import urllib.request

import yaml

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def main():
    selection = json.loads((ROOT / "runs/human-eval/queries-20/top3-selection.json").read_text(encoding="utf-8"))
    configs = yaml.safe_load((ROOT / "experiments/configs/embedders.yaml").read_text(encoding="utf-8"))["models"]
    cache = ROOT / "runs/model-cache/hub"
    def download(model):
        repo = configs[model]["hub_id"]
        with urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}?blobs=true", timeout=60) as response:
            info = json.load(response)
        files = {item["rfilename"]: item for item in info["siblings"]}
        filename = "model.safetensors" if "model.safetensors" in files else "pytorch_model.bin"
        item = files[filename]
        expected = item["lfs"]["sha256"]
        directory = cache / ("models--" + repo.replace("/", "--")) / "snapshots" / info["sha"]
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / filename
        if target.exists() and target.stat().st_size == item["size"] and digest(target) == expected:
            print(f"[cached] {model}", flush=True)
        else:
            temporary = target.with_suffix(target.suffix + ".direct-download")
            url = f"https://huggingface.co/{repo}/resolve/{info['sha']}/{filename}?download=true"
            for attempt in range(3):
                position = temporary.stat().st_size if temporary.exists() else 0
                if position == item["size"]:
                    break
                request = urllib.request.Request(url, headers={"Range": f"bytes={position}-"} if position else {})
                try:
                    with urllib.request.urlopen(request, timeout=120) as response:
                        append = position > 0 and response.status == 206
                        if not append:
                            position = 0
                        last = position
                        print(f"[download] {model}: {position}/{item['size']} bytes", flush=True)
                        with temporary.open("ab" if append else "wb") as stream:
                            while block := response.read(4 * 1024 * 1024):
                                stream.write(block)
                                position += len(block)
                                if position - last >= 256 * 1024 * 1024:
                                    print(f"[download] {model}: {position/item['size']:.0%}", flush=True)
                                    last = position
                    if temporary.stat().st_size != item["size"]:
                        raise OSError("Incomplete weight download")
                    break
                except OSError:
                    if attempt == 2:
                        raise
            if digest(temporary) != expected:
                raise ValueError(f"{model}: downloaded SHA-256 does not match the Hub")
            temporary.replace(target)
            print(f"[verified] {model}: {item['size']} bytes", flush=True)
        return {"model": model, "hub_id": repo, "revision": info["sha"],
                "filename": filename, "bytes": item["size"], "sha256": expected}
    with ThreadPoolExecutor(max_workers=3) as pool:
        downloads = list(pool.map(download, selection["models"]))
    (ROOT / "runs/model-cache/verified-weights.json").write_text(json.dumps(downloads, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
