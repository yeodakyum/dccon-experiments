"""Build three additional draft dataset rows through the local Strata API."""
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import re
import time
from urllib.request import Request, urlopen

from tagging_gui import gif_strip
from tag_stickers import write_atomic

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = ROOT / 'data/final_sample_v2'
DATASET = ROOT / 'data/week'
BASE = 'http://127.0.0.1:47831/v1'
LABELS = ['불평/불만','환영/호의','감동/감탄','지긋지긋','고마움','슬픔','화남/분노','존경','기대감','우쭐댐/무시함','안타까움/실망','비장함','의심/불신','뿌듯함','편안/쾌적','신기함/관심','아껴주는','부끄러움','공포/무서움','절망','한심함','역겨움/징그러움','짜증','어이없음','패배/자기혐오','귀찮음','힘듦/지침','즐거움/신남','깨달음','죄책감','증오/혐오','흐뭇함(귀여움/예쁨)','당황/난처','경악','부담/안_내킴','서러움','재미없음','불쌍함/연민','놀람','행복','불안/걱정','기쁨','안심/신뢰']


def dump(path, value):
    write_atomic(path, json.dumps(value, ensure_ascii=False, indent=2))


def utc():
    return datetime.now(timezone.utc).isoformat()


def validate(a):
    def strings(v, maximum=None):
        if not isinstance(v, list) or any(not isinstance(s, str) or not s.strip() for s in v):
            raise ValueError('Expected nonempty strings array')
        if maximum is not None and len(v) > maximum:
            raise ValueError('Too many entries')
    for field in ('image_text', 'uncertain', 'examples'):
        strings(a[field])
    ex = a['examples']
    normalized = [re.sub(r'[\W_]+', '', s).lower() for s in ex]
    if len(ex) != 10 or len(set(normalized)) != 10 or any(len(s.splitlines()) != 1 for s in ex):
        raise ValueError('Need exactly ten distinct single-line examples')
    for text in a['image_text']:
        phrase = re.sub(r'[\W_]+', '', text)
        if len(phrase) >= 4 and sum(phrase in s for s in normalized) > 2:
            raise ValueError('Examples repeat image caption more than twice: ' + text)
    if not isinstance(a['visual'], str) or not a['visual'].strip():
        raise ValueError('Missing visual')
    for field, keys in [('reactions', ('intent', 'evidence')), ('emotions', ('label', 'evidence'))]:
        if not isinstance(a[field], list) or len(a[field]) > 3:
            raise ValueError('Invalid ' + field)
        for entry in a[field]:
            if not isinstance(entry, dict) or any(not isinstance(entry.get(k), str) or not entry[k].strip() for k in keys):
                raise ValueError('Invalid evidence entry')
    labels = [e['label'] for e in a['emotions']]
    if len(set(labels)) != len(labels) or any(e not in LABELS for e in labels):
        raise ValueError('Invalid emotion labels: ' + repr(labels) + '; copy exact labels from allowed list')
    u = a['usage']
    if not isinstance(u['sender_intent'], str) or not u['sender_intent'].strip():
        raise ValueError('Missing sender intent')
    for k in ('suitable_contexts', 'avoid_contexts', 'tone'):
        strings(u[k], 3)
    if not u['suitable_contexts']:
        raise ValueError('Missing suitable context')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'records').mkdir(exist_ok=True)
    (OUT / 'inputs').mkdir(exist_ok=True)
    template = (HERE / 'final_prompt.md').read_text(encoding='utf-8')
    prompt_base = template.replace('{{EMOTION_LABELS}}', ', '.join(LABELS))
    prompts = {False: prompt_base.replace('{{INPUT_DESCRIPTION}}', '원본 정지 이미지 한 장. 시간에 따른 동작은 추측하지 않는다.'),
               True: prompt_base.replace('{{INPUT_DESCRIPTION}}', '같은 GIF를 재생 시간 0·25·50·75·100%에서 뽑아 왼쪽부터 배치한 스트립. 백분율은 자막이 아니다. 보이는 변화만 기술하고 표본 사이의 동작은 추측하지 않는다.')}
    config = {'schema_version': 'dccon.annotation.v1', 'base_url': BASE, 'model': 'iq3_s', 'temperature': 0, 'max_tokens': 3000, 'stream': False, 'chat_template_kwargs': {'enable_thinking': False}, 'seed': 42, 'prompts': {str(k): v for k,v in prompts.items()}}
    run_path = OUT / 'run.json'
    if run_path.exists():
        run = json.loads(run_path.read_text(encoding='utf-8'))
        if run['config'] != config:
            raise ValueError('Configuration changed; use a fresh output directory')
    else:
        rows = [json.loads(s) for s in (DATASET / 'stickers.jsonl').read_text(encoding='utf-8').splitlines()]
        old = json.loads((ROOT / 'data/strata_sample/sample.json').read_text(encoding='utf-8'))
        excluded = {r['package_id'] for r in old}
        available = [r for r in rows if r.get('image_status') == 'ok' and r.get('format') in ('PNG', 'JPEG', 'WEBP', 'GIF') and (DATASET / r['image_path']).is_file() and r['package_id'] not in excluded]
        random.Random(42).shuffle(available)
        selected = []
        for animated in (False, True, False):
            r = next(r for r in available if bool(r.get('animated')) == animated and r['package_id'] not in {s['package_id'] for s in selected})
            selected.append(r)
        with urlopen(BASE + '/models', timeout=30) as response:
            model_info = json.load(response)
        run = {'started_at': utc(), 'config': config, 'models_response': model_info, 'selection': selected, 'selection_method': 'seed42 shuffled available rows; static/GIF/static; distinct packages excluding initial trial packages'}
        dump(run_path, run)
    packages = {r['package_id']: r for r in map(json.loads, (DATASET / 'packages.jsonl').read_text(encoding='utf-8').splitlines())}
    records = []
    for source in run['selection']:
        key = source['package_id'] + '-' + source['sticker_id']
        checkpoint = OUT / 'records' / (key + '.json')
        if checkpoint.exists():
            record = json.loads(checkpoint.read_text(encoding='utf-8'))
            validate(record['annotation'])
        else:
            raw_image = (DATASET / source['image_path']).read_bytes()
            if hashlib.sha256(raw_image).hexdigest() != source['sha256']:
                raise ValueError('Source hash mismatch: ' + key)
            animated = bool(source.get('animated'))
            image = gif_strip(DATASET / source['image_path']) if animated else raw_image
            mime = 'image/png' if animated else source['mime_type']
            input_path = OUT / 'inputs' / (key + ('.png' if animated else Path(source['image_path']).suffix))
            input_path.write_bytes(image)
            prompt = prompts[animated]
            body = {k: config[k] for k in ('model','temperature','max_tokens','stream','chat_template_kwargs')}
            body['messages'] = [{'role': 'user', 'content': [{'type':'text','text':prompt}, {'type':'image_url','image_url':{'url':'data:' + mime + ';base64,' + base64.b64encode(image).decode()}}]}]
            started = time.monotonic()
            requested_at = utc()
            attempts = []
            for attempt in range(3):
                with urlopen(Request(BASE + '/chat/completions', data=json.dumps(body).encode(), headers={'Content-Type':'application/json'}), timeout=300) as response:
                    result = json.load(response)
                response_name = key + '.attempt' + str(attempt+1) + '.response.json'
                dump(OUT / 'records' / response_name, result)
                try:
                    choice = result['choices'][0]
                    if choice['finish_reason'] != 'stop':
                        raise ValueError('Incomplete output: ' + key)
                    content = choice['message']['content'].strip()
                    annotation = json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', content))
                    validate(annotation)
                    attempts.append({'response_file':'records/' + response_name, 'validation':'passed'})
                    break
                except (ValueError, KeyError, TypeError) as error:
                    attempts.append({'response_file':'records/' + response_name, 'validation':str(error)})
                    dump(OUT / 'records' / (key + '.attempts.json'), attempts)
                    if attempt == 2:
                        raise
                    correction = '\n이전 출력의 검증 오류: ' + str(error) + '\n오류를 수정하고 전체 JSON을 다시 생성하라. 예문은 의미와 소재도 다양하게 작성하라.'
                    body['messages'][0]['content'][0]['text'] = prompt + correction
            dump(OUT / 'records' / (key + '.response.json'), result)
            effective_prompt = body['messages'][0]['content'][0]['text']
            record = {'id': key, 'annotation': annotation, 'generation': {'requested_at': requested_at, 'seconds': round(time.monotonic()-started,2), 'model':'iq3_s', 'prompt':effective_prompt, 'attempts':attempts, 'prompt_sha256':hashlib.sha256(effective_prompt.encode()).hexdigest(), 'input_sha256':hashlib.sha256(image).hexdigest(), 'input_path':str(input_path.relative_to(OUT)), 'response_file':str((OUT / 'records' / (key + '.response.json')).relative_to(OUT)), 'usage':result.get('usage'), 'timings':result.get('timings')}}
            dump(checkpoint, record)
        a = record['annotation']
        row = {'schema_version':config['schema_version'], 'id':key, 'package_id':source['package_id'], 'sticker_id':source['sticker_id'], 'package_title':packages[source['package_id']]['title'], 'title':source['title'], 'image_path':source['image_path'], 'image_sha256':source['sha256'], 'is_gif':bool(source.get('animated')), 'source':source, 'model':'iq3_s', 'review_status':'unreviewed', 'examples_source':'synthetic_vision_model', 'emotion_source':'vision_model_selected_kote_vocabulary', 'kote_emotions':[e['label'] for e in a['emotions']], **a, 'generation':record['generation']}
        records.append(row)
        write_atomic(OUT / 'annotations.jsonl', ''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records))
        dump(OUT / 'summary.json', {'complete':len(records)==len(run['selection']), 'count':len(records), 'examples':sum(len(r['examples']) for r in records), 'reviewed':0, 'updated_at':utc()})
        print(key, record['generation']['seconds'], row['kote_emotions'], flush=True)


if __name__ == '__main__':
    main()
