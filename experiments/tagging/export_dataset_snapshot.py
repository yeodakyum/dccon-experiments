"""Export portable annotations and exact prompt/settings provenance for Git."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
from urllib.parse import quote

PUBLIC = 'https://pub-f4a951017f0947809066cb604e7fdb81.r2.dev/dccon/week/20261112T112907Z/'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def write_rows(path, rows):
    path.write_text(''.join(json.dumps(row, ensure_ascii=False)+'\n' for row in rows), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root, out = args.source_root.resolve(), args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    batch = root/'data/strata_full_no_thinking_v1'
    combined = batch/'combined-dataset.jsonl'
    source_bytes = combined.read_bytes()
    rows = [json.loads(line) for line in source_bytes.decode('utf-8').splitlines() if line.strip()]
    report = json.loads((root/'data/run_report_20261130/snapshot.json').read_text(encoding='utf-8'))
    if len(rows) != report['combined_rows']:
        raise ValueError('Live dataset differs from report snapshot; create a fresh report first')
    prompts, settings, exported = {}, {}, []
    for original in rows:
        row = copy.deepcopy(original)
        artifact = (batch/original.get('artifact_root', '.')).resolve()
        generation = row['generation']
        request = json.loads((artifact/generation['request_file']).read_text(encoding='utf-8'))
        prompt = request['prompt']
        prompt_hash = sha(prompt.encode())
        if prompt_hash != generation['prompt_sha256']:
            raise ValueError('Prompt hash mismatch: '+row['id'])
        request_settings = request['settings']
        if request_settings['chat_template_kwargs']['enable_thinking'] is not False:
            raise ValueError('Thinking-enabled row in production snapshot')
        if generation['usage']['completion_tokens_details']['reasoning_tokens'] != 0:
            raise ValueError('Unexpected reasoning tokens: '+row['id'])
        if len(row['examples']) != 10 or len(set(row['examples'])) != 10:
            raise ValueError('Invalid examples: '+row['id'])
        if sha((artifact/generation['input_path']).read_bytes()) != generation['input_sha256']:
            raise ValueError('Input PNG hash mismatch: '+row['id'])
        settings_hash = sha(canonical(request_settings))
        prompts[prompt_hash] = prompt
        settings[settings_hash] = request_settings
        generation['settings_sha256'] = settings_hash
        generation['run'] = artifact.name
        for field in ('request_file', 'response_file', 'input_path'):
            generation.pop(field, None)
        row.pop('artifact_root', None)
        row['image_url'] = PUBLIC+quote(row['image_path'], safe='/')
        row['review_status'] = 'unreviewed'
        row['release_ready'] = False
        exported.append(row)
    if len({r['id'] for r in exported}) != len(exported):
        raise ValueError('Duplicate annotation IDs')
    write_rows(out/'annotations.jsonl', exported)
    write_rows(out/'prompts.jsonl', [{'sha256':key, 'text':prompts[key]} for key in sorted(prompts)])
    model = report['model_info']['response']['data'][0]
    write_json(out/'model-settings.json', {
        'api_protocol':'OpenAI-compatible chat completions',
        'model_id':model['id'], 'reported_label':model['meta']['label'],
        'context_length':model['context_length'], 'architecture':model['architecture'],
        'model_weight_sha256':None,
        'note':'Model metadata is API-reported; no independent weight hash was captured.',
        'settings_by_sha256':settings,
        'prompt_reference':'generation.prompt_sha256 joins prompts.jsonl',
        'settings_reference':'generation.settings_sha256 joins settings_by_sha256'})
    success_ids = {r['id'] for r in exported}
    failures = [json.loads(f.read_text(encoding='utf-8')) for f in sorted((batch/'failures').glob('*.json'))]
    failure_ids = {r['id'] for r in failures}
    write_rows(out/'failures.jsonl', failures)
    coverage = []
    for source in read_rows(root/'data/week/stickers.jsonl'):
        if source.get('image_status') != 'ok':
            continue
        key = source['package_id']+'-'+source['sticker_id']
        status = 'successful' if key in success_ids else 'failed' if key in failure_ids else 'pending'
        coverage.append({'id':key,'package_id':source['package_id'],'sticker_id':source['sticker_id'],
            'status':status,'image_path':source['image_path'],'image_sha256':source['sha256'],
            'image_url':PUBLIC+quote(source['image_path'],safe='/')})
    write_rows(out/'coverage.jsonl', coverage)
    packages = {r['package_id'] for r in exported}
    write_rows(out/'packages.jsonl', [r for r in read_rows(root/'data/week/packages.jsonl') if r['package_id'] in packages])
    stats = copy.deepcopy(report)
    stats.pop('full_config')
    stats['model_info'] = {'model_id':model['id'],'reported_label':model['meta']['label'],
        'context_length':model['context_length'],'architecture':model['architecture']}
    write_json(out/'run-metrics.json', stats)
    summary = {'schema_version':'dccon.annotation.v1','snapshot_date':'2026-11-30',
        'exported_at':datetime.now(timezone.utc).isoformat(), 'source_snapshot_url':PUBLIC,
        'source_combined_sha256':sha(source_bytes),'target':len(coverage),'successful':len(exported),
        'failed':len(failures),'pending':sum(r['status']=='pending' for r in coverage),
        'examples':sum(len(r['examples']) for r in exported),
        'static':sum(not r['is_gif'] for r in exported),'animated':sum(r['is_gif'] for r in exported),
        'unique_image_hashes':len({r['image_sha256'] for r in exported}),
        'distinct_prompts':len(prompts),'distinct_settings':len(settings),
        'original_crawl_failed_images':27,'review_status':'unreviewed','release_ready':False,
        'original_images':'Referenced by public image_url; original image bytes are not copied into Git.',
        'last_saved_progress_at':report['combined_summary']['updated_at']}
    if summary['successful']+summary['failed']+summary['pending'] != summary['target']:
        raise ValueError('Coverage does not reconcile')
    write_json(out/'summary.json',summary)
    report_text=(root/'docs/dataset-run-report-2026-11-30.md').read_text(encoding='utf-8')
    report_text=report_text.replace('(quality-audit-2026-11-30.md)','(quality-audit.md)').replace('(strata-thinking-test.md)','(thinking-trials.md)')
    report_text='> Published snapshot note: historical data/ paths below describe local run artifacts. Portable annotations, exact prompts/settings, metrics and source-image URLs are provided beside this report. Raw per-attempt responses and derived input images remain local.\n\n'+report_text
    (out/'run-report.md').write_text(report_text,encoding='utf-8')
    quality=(root/'docs/quality-audit-2026-11-30.md').read_text(encoding='utf-8')
    quality=quality.replace('C:/Users/KN/dccon-experiments/data/quality_audit_20261130/','quality-samples/')
    (out/'quality-audit.md').write_text(quality,encoding='utf-8')
    shutil.copyfile(root/'docs/strata-thinking-test.md',out/'thinking-trials.md')
    shutil.copyfile(root/'data/quality_audit_20261130/audit.json',out/'quality-audit.json')
    samples = out/'quality-samples'; samples.mkdir(exist_ok=True)
    for p in sorted((root/'data/quality_audit_20261130').glob('*.png')):
        shutil.copyfile(p,samples/p.name)
    shutil.copyfile(root/'data/quality_audit_20261130/static-contact-sheet.jpg',samples/'static-contact-sheet.jpg')
    for path in out.rglob('*'):
        if path.is_file() and path.suffix in ('.md','.json','.jsonl'):
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
    checksums = []
    for path in sorted(out.rglob('*')):
        if path.is_file() and path.name != 'checksums.sha256':
            checksums.append(sha(path.read_bytes())+'  '+path.relative_to(out).as_posix())
    (out/'checksums.sha256').write_bytes(('\n'.join(checksums)+'\n').encode())
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
