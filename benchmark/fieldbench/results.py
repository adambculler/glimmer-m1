"""Recompute every table offline; keep aborted waves and show unsuccessful answers."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import median


GIB=2**30
METRICS=('server_tps','tps','elapsed','ttft','visible','generated','prompt_tokens','prompt_tps','prefill',
         'cached','tps30','end_to_end','native_decode_tps','native_prefill_tps','retoken_answer','retoken_reason',
         'native_decode_ms','native_prefill_ms',
         'reason_chars','answer_chars','accepted','drafted','useful_per_wall','gap')


def load(path):
    with Path(path).open(encoding='utf-8') as data:
        return [json.loads(line) for line in data]


def samples(events):
    runs=defaultdict(list)
    for e in events:
        runs[e['run']].append(e)
    rows=[]
    blocks=[]
    for key,events in runs.items():
        start=events[0]
        if start['event']!='start' or sum(x['event']=='start' for x in events)!=1:
            raise ValueError('missing_unique_start')
        label=start['label']
        if any(x['label']!=label for x in events):
            raise ValueError('label_mismatch')
        c=start['config']
        host=[x['sample'] for x in events if x['event']=='host']
        ready=[x for x in events if x['event']=='ready']
        warm=[x for x in events if x['event']=='warmup']
        samples=[x for x in events if x['event'] in ('sample','gate')]
        end=events[-1] if events[-1]['event']=='end' else {}
        why=end.get('why','incomplete')
        if not end.get('stopped') or end.get('status')!='ok':
            why=why or 'unconfirmed_stop'
        if label=='smoke' or label.startswith('a-'):
            why=why or 'commissioning'
        if not (len(ready)==1 and ready[0].get('only_loopback') and ready[0].get('context')==c.get('context')):
            why=why or 'server_check'
        if not (len(warm)==1 and warm[0]['grade'] and warm[0]['finish']=='stop'):
            why=why or 'warmup'
        swap=max((a['swapouts'] for a in host),default=0)-min((a['swapouts'] for a in host),default=0)
        if swap or not host or any(not a['ac'] or a['pressure']!=1 or a['serious'] or a['competing'] for a in host):
            why=why or 'guard'
        base=dict(label=label,run=key,engine=start.get('engine','commissioning'),excluded=why)
        block={**base,**c,'status':end.get('status','open'),'stopped':end.get('stopped',False),
               'startup':ready[0]['startup'] if ready else None,'host_samples':len(host),
               'attempted':len(samples),'graded':sum(bool(x['grade']) for x in samples),
               'swapout_growth_pages':swap,'first':start['at'],'last':end.get('at')}
        for k in ('driver','wired','nonreclaim'):
            block[k+'_peak_gib']=max((s[k] for s in host),default=0)/GIB
        blocks.append(block)
        for x in samples:
            reason=''
            if x['looping'] or x['grade'] is not True:
                reason='score_or_loop'
            expected_stop='tool_calls' if x['task']=='tool_request' else 'stop'
            if x['finish']!=expected_stop:
                reason='finish'
            if x['task']=='reference_reuse':
                if not x['cached'] or x['cached']<.8*x['prompt_tokens']:
                    reason=reason or 'cache_miss'
            elif x.get('cached')!=0:
                reason=reason or 'unverified_cache'
            if x['event']=='sample' and (not x.get('gpu_load') or max(x['gpu_load'])<60):
                reason=reason or 'load_unobserved'
            answer=x.get('retoken_answer')
            think=x.get('retoken_reason')
            row={**base,'event':x['event'],'task':x['task'],'suite':x.get('suite'),
                 'seed':x['seed'],'task_hash':x.get('task_hash',x['input_hash']),'input_hash':x['input_hash'],
                 'answer_sha256':x['answer_sha256'],'grade':x['grade'],'finish':x['finish'],
                 'passed':not reason,'reason':reason,'looping':x['looping']}
            row.update({k:x.get(k) for k in ('subtask','answer_check','answer_exact','question','syntax_only','size_ok','window_size','limit',
                                              'answer_repetition','reason_repetition','inspect_only',*METRICS)})
            if answer is not None and think is not None:
                row.update(gap=x['generated']-answer-think,useful_per_wall=answer/x['elapsed'])
            rows.append(row)
    return rows,blocks


def pooled(rows,task,labels):
    all_rows=[r for r in rows if r['task']==task and r['label'] in labels]
    kept=[r for r in all_rows if not r['excluded']]
    ok=[r for r in kept if r['passed']]
    summary=dict(task=task,attempts=len(kept),passed=len(ok),excluded=len(all_rows)-len(kept),
                 all_pass=bool(kept) and len(ok)==len(kept),unique_inputs=len({r['task_hash'] for r in kept}))
    for k in METRICS:
        vals=[r[k] for r in ok if r.get(k) is not None]
        summary['gap_median' if k=='gap' else k]=median(vals) if vals else None
    total=sum(r['drafted'] or 0 for r in ok)
    summary['accept_pct']=100*sum(r['accepted'] or 0 for r in ok)/total if total else None
    return summary


def save(path,records):
    with path.open('w',newline='',encoding='utf-8') as f:
        cols=list(dict.fromkeys(k for row in records for k in row))
        writer=csv.DictWriter(f,fieldnames=cols)
        writer.writeheader()
        writer.writerows(records)


def make_tables(events,out):
    rows,blocks=samples(events)
    out.mkdir(exist_ok=True,parents=True)
    save(out/'blocks.csv',blocks)
    save(out/'samples.csv',rows)
    pairs=list(dict.fromkeys((r['label'],r['task']) for r in rows))
    save(out/'medians.csv',[dict(label=label,**pooled(rows,task,[label])) for label,task in pairs])
    return rows,blocks


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ledger',type=Path,default=Path('runs/ledger.jsonl'))
    p.add_argument('--out',type=Path,default=Path('tables'))
    p.add_argument('--task')
    p.add_argument('--labels',nargs='+')
    a=p.parse_args()
    if bool(a.task)!=bool(a.labels):
        p.error('Use --task and --labels together for a pooled estimate.')
    data,blocks=make_tables(load(a.ledger),a.out)
    print(len(blocks),'server attempts;',len(data),'recorded measurements, including exclusions.')
    if a.task:
        if set(a.labels)-{r['label'] for r in data if r['task']==a.task}:
            p.error('No such measured task or label')
        print(json.dumps(pooled(data,a.task,a.labels),indent=2))
