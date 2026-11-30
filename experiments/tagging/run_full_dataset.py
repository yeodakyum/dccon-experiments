"""Continue the full frozen snapshot; preserve earlier runs and supervise resume."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from urllib.request import urlopen

from build_final_sample import validate
from strata_batch import dump, digest, jsonl, utc

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'data/strata_full_no_thinking_v1'
BASELINES = [ROOT/'data'/name for name in (
    'strata_1000_v1', 'strata_1000_no_thinking_remaining_v1',
    'strata_additional_2000_no_thinking_v1')]


def round_robin(rows):
    rng = random.Random(42)
    groups = defaultdict(list)
    for row in rows:
        groups[row['package_id']].append(row)
    keys = sorted(groups)
    rng.shuffle(keys)
    for pool in groups.values():
        rng.shuffle(pool)
    result = []
    while any(groups.values()):
        for key in keys:
            if groups[key]:
                result.append(groups[key].pop())
    return result


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    selection_path = OUT/'remaining-selection.json'
    full = [r for r in jsonl(ROOT/'data/week/stickers.jsonl') if r.get('image_status')=='ok']
    saved = {}
    for folder in BASELINES:
        for f in sorted((folder/'records').glob('*.json')):
            row = json.loads(f.read_text(encoding='utf-8'))
            validate(row)
            if row['id'] in saved:
                raise ValueError('Overlapping baseline ID: '+row['id'])
            saved[row['id']] = row
    if selection_path.exists():
        selection = json.loads(selection_path.read_text(encoding='utf-8'))['selection']
    else:
        prior = []
        attempted = set()
        for folder in BASELINES:
            for name in ('records','failures'):
                attempted.update(f.stem for f in (folder/name).glob('*.json'))
        paused_selection = json.loads((BASELINES[-1]/'run.json').read_text(encoding='utf-8'))['selection']
        for row in paused_selection:
            key = row['package_id']+'-'+row['sticker_id']
            if key not in attempted:
                prior.append(row)
        prior_ids = {r['package_id']+'-'+r['sticker_id'] for r in prior}
        unseen, failed = [], []
        for row in full:
            key = row['package_id']+'-'+row['sticker_id']
            if key in saved or key in prior_ids:
                continue
            (failed if key in attempted else unseen).append(row)
        selection = prior+round_robin(unseen)+round_robin(failed)
        dump(selection_path,{'created_at':utc(),'full_count':len(full),'baseline_successful':len(saved),'selection':selection,'priority_counts':{'unfinished_paused_batch':len(prior),'not_previously_attempted':len(unseen),'earlier_failures':len(failed)},'selection_method':'All successful-source manifest rows minus preserved successes, no byte-hash deduplication; unfinished paused batch first, unseen images next, failed images last','manifest_sha256':digest((ROOT/'data/week/stickers.jsonl').read_bytes())})
    ids = {r['package_id']+'-'+r['sticker_id'] for r in selection}
    full_ids = {r['package_id']+'-'+r['sticker_id'] for r in full}
    if len(ids)!=len(selection) or ids&saved.keys() or ids|saved.keys()!=full_ids:
        raise ValueError('Full selection and baseline do not form an exact partition')
    return selection_path,len(selection),len(saved),len(full)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    args = parser.parse_args()
    selection_path,count,baseline,total = prepare()
    command = [sys.executable,'-u',str(Path(__file__).with_name('strata_batch.py')),
        '--count',str(count),'--output',str(OUT),'--selection-from',str(selection_path),
        '--baseline-runs',*[str(p) for p in BASELINES],
        '--no-thinking','--max-tokens','3000']
    print(json.dumps({'full':total,'baseline_successful':baseline,'queued':count}),flush=True)
    if not args.run:
        subprocess.run(command,check=True,cwd=ROOT)
        return
    lock = (OUT/'supervisor.lock').open('a+b')
    if os.name=='nt':
        import msvcrt
        if (OUT/'supervisor.lock').stat().st_size==0:
            lock.write(b'0'); lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    started = utc()
    restarts = 0

    def status(state, **extra):
        dump(OUT/'supervisor.json',{'status':state,'pid':os.getpid(),'started_at':started,'updated_at':utc(),'restarts':restarts,**extra})

    def wait_seconds(seconds):
        for _ in range(seconds):
            if (OUT/'STOP').exists():
                return
            time.sleep(1)

    while not (OUT/'STOP').exists():
        try:
            with urlopen('http://127.0.0.1:47831/v1/models',timeout=15) as response:
                models = json.load(response)
            if not any(m['id']=='iq3_s' and 'image' in m.get('architecture',{}).get('input_modalities',[]) for m in models.get('data',[])):
                raise RuntimeError('iq3_s image model is not loaded')
        except Exception as error:
            status('waiting_for_local_model',error=str(error))
            wait_seconds(20)
            continue
        status('running')
        print('Starting/resuming worker',utc(),flush=True)
        with (OUT/'worker-stdout.log').open('a',encoding='utf-8') as stdout, (OUT/'worker-stderr.log').open('a',encoding='utf-8') as stderr:
            child = subprocess.Popen(command+['--run'],cwd=ROOT,stdout=stdout,stderr=stderr)
            status('running',worker_pid=child.pid)
            child.wait()
        summary = {}
        try:
            summary = json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):
            pass
        if (OUT/'STOP').exists() or summary.get('status')=='stopped':
            status('stopped',worker_exit_code=child.returncode)
            return
        if summary.get('complete') is True:
            status('finished',worker_exit_code=child.returncode)
            return
        restarts+=1
        status('retrying_worker',worker_exit_code=child.returncode)
        print('Worker exited; checkpoint resume in 20 seconds',child.returncode,flush=True)
        wait_seconds(20)
    status('stopped')


if __name__=='__main__':
    main()
