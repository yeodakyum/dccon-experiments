"""Label a small, separate sample through Strata's local OpenAI-compatible API."""
import base64
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen

from tagging_gui import DEFAULT_PROMPT, GIF_PROMPT, gif_strip

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'data/strata_sample'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(line) for line in (ROOT / 'data/week/stickers.jsonl').read_text(encoding='utf-8').splitlines()]
    available = [r for r in rows if r.get('image_status') == 'ok' and (ROOT / 'data/week' / r['image_path']).is_file()]
    selected = []
    for animated in (False, False, True):
        candidates = [r for r in available if bool(r.get('animated')) == animated and r['package_id'] not in {s['package_id'] for s in selected}]
        if candidates:
            selected.append(candidates[0])
    (OUT / 'sample.json').write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding='utf-8')
    for row in selected:
        key = row['package_id'] + '-' + row['sticker_id']
        dest = OUT / (key + '.json')
        if dest.exists():
            continue
        path = ROOT / 'data/week' / row['image_path']
        animated = bool(row.get('animated'))
        image = gif_strip(path) if animated else path.read_bytes()
        mime = 'image/png' if animated else row['mime_type']
        (OUT / (key + ('.png' if animated else path.suffix))).write_bytes(image)
        prompt = GIF_PROMPT if animated else DEFAULT_PROMPT
        body = {'model': 'iq3_s', 'messages': [{'role': 'user', 'content': [
            {'type': 'text', 'text': prompt},
            {'type': 'image_url', 'image_url': {'url': 'data:' + mime + ';base64,' + base64.b64encode(image).decode()}}
        ]}], 'temperature': 0, 'max_tokens': 1800, 'stream': False,
            'chat_template_kwargs': {'enable_thinking': False}}
        started = time.monotonic()
        request = Request('http://127.0.0.1:47831/v1/chat/completions', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        try:
            with urlopen(request, timeout=300) as response:
                result = json.load(response)
            record = {'id': key, 'image_path': row['image_path'], 'animated': animated, 'seconds': round(time.monotonic()-started, 2), 'prompt': prompt, 'response': result}
            dest.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
            print(key, record['seconds'], json.dumps(result, ensure_ascii=False), flush=True)
        except Exception as error:
            print(key, type(error).__name__, str(error), flush=True)
            raise


if __name__ == '__main__':
    main()
