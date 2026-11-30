"""Resumable, sequential Strata draft annotation batch with frozen sampling."""
import argparse
import base64
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import random
import re
import ssl
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

from PIL import Image
import truststore

from build_final_sample import LABELS, validate
from tag_stickers import write_atomic as _write_atomic
from tagging_gui import gif_strip

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = 'https://pub-f4a951017f0947809066cb604e7fdb81.r2.dev/dccon/week/20261112T112907Z/'


def write_atomic(path, content):
    """Retry transient Windows file locks without changing checkpoint contents."""
    for attempt in range(8):
        try:
            return _write_atomic(path, content)
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(min(2, .15 * 2**attempt))


def utc():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, value):
    write_atomic(path, json.dumps(value, ensure_ascii=False, indent=2))


def jsonl(path):
    return [json.loads(s) for s in path.read_text(encoding='utf-8').splitlines() if s.strip()]


def select(rows, count, seed):
    rng = random.Random(seed)
    chosen, hashes = [], set()
    for animated, target in [(False, count // 2), (True, count - count // 2)]:
        groups = defaultdict(list)
        for row in rows:
            if row.get('image_status') == 'ok' and bool(row.get('animated')) == animated:
                groups[row['package_id']].append(row)
        keys = sorted(groups)
        rng.shuffle(keys)
        for pool in groups.values():
            rng.shuffle(pool)
        selected = []
        while len(selected) < target:
            progress = False
            for key in keys:
                while groups[key]:
                    row = groups[key].pop()
                    if row['sha256'] not in hashes:
                        hashes.add(row['sha256'])
                        selected.append(row)
                        progress = True
                        break
                if len(selected) == target:
                    break
            if not progress:
                raise ValueError('Not enough unique images for requested kind')
        chosen.append(selected)
    result = []
    for index in range(max(map(len, chosen))):
        for group in chosen:
            if index < len(group):
                result.append(group[index])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--dataset', type=Path, default=ROOT/'data/week')
    parser.add_argument('--output', type=Path, default=ROOT/'data/strata_1000_thinking_v1')
    parser.add_argument('--selection-from', type=Path, help='Reuse the exact selection from a saved run.json')
    parser.add_argument('--baseline-run', type=Path, help='Read preserved successful rows and publish a separate combined dataset')
    parser.add_argument('--baseline-runs', type=Path, nargs='+', help='Combine successful rows from multiple preserved runs')
    parser.add_argument('--thinking', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--reasoning-effort', choices=('low','medium','high'), default='high')
    parser.add_argument('--max-tokens', type=int, default=12000)
    parser.add_argument('--base-url', default='http://127.0.0.1:47831/v1')
    parser.add_argument('--model', default='iq3_s')
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    if args.count <= 0:
        parser.error('--count must be positive')
    out, dataset = args.output.resolve(), args.dataset.resolve()
    if (out/'ARCHIVE.json').exists():
        raise ValueError('Archived run is preserved; choose a new --output directory')
    out.mkdir(parents=True, exist_ok=True)
    for name in ('records','responses','inputs','requests','failures'):
        (out/name).mkdir(exist_ok=True)
    template = (Path(__file__).parent/'final_prompt.md').read_text(encoding='utf-8')
    base_prompt = template.replace('{{EMOTION_LABELS}}', ', '.join(LABELS))
    prompts = {'static':base_prompt.replace('{{INPUT_DESCRIPTION}}','정지 이미지 한 장. 투명 배경은 흰색에 합성했다. 시간에 따른 동작은 추측하지 않는다.'),
               'animated':base_prompt.replace('{{INPUT_DESCRIPTION}}','같은 GIF를 누적 재생 시간 0·25·50·75·100%에서 뽑은 PNG 스트립. 왼쪽부터 시간순이며 백분율은 자막이 아니다. 표본 사이 동작은 추측하지 않는다.')}
    settings = {'model':args.model,'temperature':0,'max_tokens':args.max_tokens,'stream':False,'chat_template_kwargs':{'enable_thinking':args.thinking}}
    if args.thinking:
        settings['reasoning_effort'] = args.reasoning_effort
    else:
        settings['reasoning_effort'] = 'none'
    config = {'schema_version':'dccon.annotation.v1','count':args.count,'seed':args.seed,'dataset':str(dataset),'base_url':args.base_url.rstrip('/'),'public_snapshot':PUBLIC,'settings':settings,'prompts':prompts,'selection':'package round robin per kind, 50/50 static/animated, byte-hash deduplicated','preprocessing':'static decoded RGBA over white PNG; animated duration-based five-frame strip','max_attempts':3}
    if args.baseline_run:
        config['baseline_run'] = str(args.baseline_run.resolve())
    if args.baseline_runs:
        config['baseline_runs'] = [str(p.resolve()) for p in args.baseline_runs]
    run_path = out/'run.json'
    if run_path.exists():
        run = json.loads(run_path.read_text(encoding='utf-8'))
        if run['config'] != config:
            raise ValueError('Run configuration changed; choose a fresh output')
    else:
        if args.selection_from:
            selection = json.loads(args.selection_from.read_text(encoding='utf-8'))['selection']
            if len(selection) != args.count:
                raise ValueError('Saved selection count differs from --count')
        else:
            selection = select(jsonl(dataset/'stickers.jsonl'),args.count,args.seed)
        run = {'created_at':utc(),'config':config,'selection':selection,'source_manifest_sha256':digest((dataset/'stickers.jsonl').read_bytes())}
        dump(run_path,run)
    baseline = []
    baseline_dirs = ([args.baseline_run] if args.baseline_run else []) + (args.baseline_runs or [])
    baseline_ids = set()
    for baseline_path in baseline_dirs:
        baseline_dir = baseline_path.resolve()
        for checkpoint in sorted((baseline_dir/'records').glob('*.json')):
            row = json.loads(checkpoint.read_text(encoding='utf-8'))
            validate(row)
            if row['id'] in baseline_ids:
                raise ValueError('Duplicate baseline image: '+row['id'])
            baseline_ids.add(row['id'])
            baseline.append({**row,'artifact_root':Path(os.path.relpath(baseline_dir,out)).as_posix()})
    if baseline_ids & {r['package_id']+'-'+r['sticker_id'] for r in run['selection']}:
        raise ValueError('Remaining selection overlaps baseline successes')
    print(json.dumps({'selected':len(run['selection']),'packages':len({r['package_id'] for r in run['selection']}),'animated':sum(bool(r.get('animated')) for r in run['selection']),'missing_local':sum(not (dataset/r['image_path']).is_file() for r in run['selection']),'source_bytes':sum(r['bytes'] for r in run['selection'])},ensure_ascii=False),flush=True)
    if not args.run:
        return
    # Hold the OS lock for the process lifetime; stale lock files are harmless.
    lock = (out/'worker.lock').open('a+b')
    lock.seek(0)
    if os.name == 'nt':
        import msvcrt
        if (out/'worker.lock').stat().st_size == 0:
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    headers = {'Content-Type':'application/json'}
    if os.environ.get('STRATA_API_KEY'):
        headers['Authorization'] = 'Bearer '+os.environ['STRATA_API_KEY']
    with urlopen(Request(config['base_url']+'/models',headers=headers),timeout=30) as response:
        models = json.load(response)
    if not any(m['id']==args.model for m in models['data']):
        raise ValueError('Requested model is not available')
    dump(out/'models.json',{'checked_at':utc(),'response':models})
    packages = {r['package_id']:r for r in jsonl(dataset/'packages.jsonl')}
    success, failures = [], []
    started = time.monotonic()
    active = None
    connection_failures = 0

    def publish(status):
        elapsed = time.monotonic()-started
        completed_new = sum(r['generation'].get('worker_started_at')==worker_started for r in success)
        write_atomic(out/'dataset.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in success))
        write_atomic(out/'errors.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in failures))
        processed = len(success)+len(failures)
        dump(out/'summary.json',{'status':status,'pid':os.getpid(),'complete':processed==len(run['selection']),'all_successful':len(success)==len(run['selection']),'selected':len(run['selection']),'processed':processed,'successful':len(success),'failed':len(failures),'examples':10*len(success),'reviewed':0,'release_ready':False,'active_id':active,'worker_started_at':worker_started,'updated_at':utc(),'elapsed_seconds':round(elapsed,1),'eta_seconds':round(elapsed/completed_new*(len(run['selection'])-processed)) if completed_new else None})
        if baseline_dirs:
            combined = baseline + [{**row,'artifact_root':'.'} for row in success]
            write_atomic(out/'combined-dataset.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in combined))
            dump(out/'combined-summary.json',{'status':status,'complete':processed==len(run['selection']),'target':len(baseline)+len(run['selection']),'baseline_successful':len(baseline),'new_successful':len(success),'successful':len(combined),'failed':len(failures),'remaining':len(run['selection'])-processed,'examples':10*len(combined),'release_ready':False,'updated_at':utc()})

    worker_started = utc()
    publish('running')
    for source in run['selection']:
        key = source['package_id']+'-'+source['sticker_id']
        checkpoint = out/'records'/(key+'.json')
        failed_path = out/'failures'/(key+'.json')
        if checkpoint.exists():
            cached = json.loads(checkpoint.read_text(encoding='utf-8'))
            validate(cached)
            success.append(cached)
            continue
        if failed_path.exists():
            failures.append(json.loads(failed_path.read_text(encoding='utf-8')))
            continue
        if (out/'STOP').exists():
            active = None
            publish('stopped')
            return
        active = key
        publish('running')
        attempts = []
        item_started = time.monotonic()
        try:
            relative = PurePosixPath(source['image_path'])
            if relative.is_absolute() or '..' in relative.parts or relative.parts[0]!='images' or '\\' in source['image_path']:
                raise ValueError('Unsafe source path')
            path = dataset.joinpath(*relative.parts)
            if path.exists():
                raw = path.read_bytes()
            else:
                raw = None
            if raw is None or digest(raw)!=source['sha256']:
                for download_attempt in range(3):
                    try:
                        request = Request(PUBLIC+quote(source['image_path'],safe='/'),headers={'User-Agent':'dccon-dataset-reader/1.0'})
                        with urlopen(request,timeout=60,context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)) as response:
                            raw = response.read()
                        if digest(raw)!=source['sha256']:
                            raise ValueError('Downloaded source hash mismatch')
                        path.parent.mkdir(parents=True,exist_ok=True)
                        temp = path.with_suffix(path.suffix+'.part')
                        temp.write_bytes(raw)
                        temp.replace(path)
                        time.sleep(.2)
                        break
                    except Exception:
                        if download_attempt==2:
                            raise
                        time.sleep(2**download_attempt)
            animated = bool(source.get('animated'))
            if animated:
                image = gif_strip(path)
            else:
                with Image.open(BytesIO(raw)) as original:
                    rgba = original.convert('RGBA')
                    canvas = Image.new('RGBA',rgba.size,'white')
                    canvas.alpha_composite(rgba)
                    buffer = BytesIO()
                    canvas.convert('RGB').save(buffer,format='PNG')
                    image = buffer.getvalue()
            input_path = out/'inputs'/(key+'.png')
            input_path.write_bytes(image)
            prompt = prompts['animated' if animated else 'static']
            requested_at = utc()
            for attempt in range(1,4):
                dump(out/'requests'/(key+f'.{attempt}.json'),{'settings':settings,'prompt':prompt,'input_path':f'inputs/{key}.png','input_sha256':digest(image),'requested_at':utc()})
                body = {**settings,'messages':[{'role':'user','content':[{'type':'text','text':prompt},{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(image).decode()}}]}]}
                try:
                    with urlopen(Request(config['base_url']+'/chat/completions',data=json.dumps(body).encode(),headers=headers),timeout=900) as response:
                        result = json.load(response)
                    dump(out/'responses'/(key+f'.{attempt}.json'),result)
                    choice = result['choices'][0]
                    if choice['finish_reason']!='stop':
                        raise ValueError('Incomplete output: '+str(choice['finish_reason']))
                    annotation = json.loads(re.sub(r'^```(?:json)?\s*|\s*```$','',choice['message']['content'].strip()))
                    validate(annotation)
                    annotation = {field:annotation[field] for field in ('image_text','visual','reactions','emotions','usage','examples','uncertain')}
                    attempts.append({'attempt':attempt,'status':'ok'})
                    break
                except Exception as error:
                    attempts.append({'attempt':attempt,'status':'error','type':type(error).__name__,'message':str(error)})
                    if attempt==3:
                        raise
                    if isinstance(error,(ValueError,KeyError,TypeError,IndexError,AttributeError)):
                        prompt = prompts['animated' if animated else 'static']+'\n이전 응답의 검증 오류: '+str(error)+'\n전체 JSON을 다시 작성하고 예문 10개와 허용 감정명을 점검하라.'
                    time.sleep(2**attempt)
            row = {'schema_version':'dccon.annotation.v1','id':key,'package_id':source['package_id'],'sticker_id':source['sticker_id'],'package_title':packages[source['package_id']]['title'],'title':source.get('title',''),'image_path':source['image_path'],'image_sha256':source['sha256'],'is_gif':animated,'source':source,'model':args.model,'review_status':'unreviewed','release_ready':False,'examples_source':'synthetic_vision_model','emotion_source':'vision_model_selected_kote_vocabulary','kote_emotions':[e['label'] for e in annotation['emotions']],**annotation,'generation':{'requested_at':requested_at,'worker_started_at':worker_started,'seconds':round(time.monotonic()-item_started,2),'attempts':attempts,'prompt_sha256':digest(prompt.encode()),'input_sha256':digest(image),'request_file':f'requests/{key}.{attempt}.json','response_file':f'responses/{key}.{attempt}.json','input_path':f'inputs/{key}.png','usage':result.get('usage'),'timings':result.get('timings')}}
            dump(checkpoint,row)
            success.append(row)
            connection_failures = 0
            print(f'{len(success)+len(failures)}/{args.count} OK {key} {row["generation"]["seconds"]}s',flush=True)
        except Exception as error:
            failure = {'id':key,'time':utc(),'type':type(error).__name__,'message':str(error),'attempts':attempts}
            dump(failed_path,failure)
            failures.append(failure)
            print(f'{len(success)+len(failures)}/{args.count} ERROR {key} {error}',flush=True)
            connection_failures += int(not isinstance(error,(ValueError,KeyError,TypeError)))
            if connection_failures>=8:
                active = None
                publish('stopped_after_connection_errors')
                return
        active = None
        publish('running')
    publish('finished')


if __name__=='__main__':
    main()
