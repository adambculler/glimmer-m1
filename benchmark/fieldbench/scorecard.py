"""Recompute the short panels, accounting, document reuse and long-code gates offline.

For the bundled ledger only. Independent of the main bracket (safety) decision.
A missing result must not quietly reduce the denominator, even if a file is edited.
"""
import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
from statistics import median

from results import load, samples
from trial import Config


SCREEN=(('onoff-3-installed-base','onoff-5-installed-base','lengths-1-installed-base',
         'lengths-3-installed-base'),('onoff-4-installed-p7','lengths-2-installed-p7'))
QUERIES=(('queries-1-installed-base','queries-3-installed-base','diagnosis-2-installed-base'),
         ('queries-2-installed-p7','diagnosis-1-installed-p7','diagnosis-3-installed-p7'))


def select(rows,blocks,task,labels,probabilistic,**settings):
    selected=[]
    expected=asdict(Config(probabilistic=probabilistic,**settings))
    count={'holdout_sql':6,'code_review':6,'speed':1}.get(task,3)
    for name in labels:
        hits=[b for b in blocks if b['label']==name]
        if len(hits)!=1:
            raise ValueError('missing or repeated label: '+name)
        b=hits[0]
        if (b['excluded'] or b['status']!='ok' or not b['stopped'] or b['engine']!='llama.cpp-b13489-b4db4ebf8'
            or any(b.get(k)!=v for k,v in expected.items())):
            raise ValueError('not a matching completed block: '+name)
        part=[r for r in rows if r['label']==name and r['task']==task]
        keys={(r['seed'],r['task_hash'],r['subtask']) for r in part}
        if len(part)!=count or len(keys)!=count or any(r['excluded'] or r['run']!=b['run'] for r in part):
            raise ValueError('missing, excluded or duplicated rows: '+name)
        selected.extend(part)
    return selected


def summary(group,labels):
    passed=sum(r['passed'] for r in group)
    complete=passed==len(group)
    return dict(blocks=labels,attempts=len(group),passed=passed,
                server_tok_s=median(r['server_tps'] for r in group) if complete else None,
                seconds=median(r['elapsed'] for r in group) if complete else None)


def reuse(rows,blocks,name,trial):
    fresh,again=[select(rows,blocks,'reference_'+mode,[name],trial) for mode in ('fresh','reuse')]
    order=[r for r in rows if r['label']==name]
    if (len(order)!=6 or [r['task'] for r in order]!=['reference_fresh','reference_reuse']*3
        or any(x['question']==y['question'] for x,y in zip(fresh,again))):
        raise ValueError('follow-ups must follow a different question')
    keys=('question','seed','task_hash','prompt_tokens','answer_sha256')
    def signatures(group):
        return sorted(tuple(row[k] for k in keys) for row in group)
    if (signatures(fresh)!=signatures(again) or {r['question'] for r in fresh}!={0,1,3}
        or any(not r['passed'] or not r['answer_exact'] or not r['answer_sha256'] for r in order)
        or any(r['cached']!=0 for r in fresh)
        or any(not .8*r['prompt_tokens']<=r['cached']<r['prompt_tokens'] for r in again)):
        raise ValueError('unmatched questions, answers or reuse counters')
    a,b=[median(r['elapsed'] for r in g) for g in (fresh,again)]
    return dict(block=name,matched_questions=len(fresh),fresh_seconds=a,reused_seconds=b,
                time_saved_pct=100*(1-b/a),fresh_ttft=median(r['ttft'] for r in fresh),
                reused_ttft=median(r['ttft'] for r in again),cached_tokens=sorted(r['cached'] for r in again))


def long_code(rows,blocks):
    result=[]
    for i,name in enumerate(('gates-1-installed-base','gates-2-installed-p7','gates-3-installed-base')):
        row,=select(rows,blocks,'speed',[name],i==1)
        if not row['tps30'] or row['finish']!='stop' or row['looping'] or row['passed']!=(row['tps30']>=21.5):
            raise ValueError('missing or inconsistent long-task gate')
        result.append({k:row[k] for k in ('label','task_hash','passed','syntax_only','tps30','elapsed',
                                          'server_tps','generated','retoken_answer','retoken_reason')})
    if len({r['task_hash'] for r in result})!=1:
        raise ValueError('long tasks differ')
    return result


def profiles(rows,blocks):
    # Raw summaries, not a new single-knob bracket. Omit untested combinations.
    quick=('focused-5-installed-low7ub256','focused-7-installed-low7ub256')
    definitions={
        'current':({},dict(code=SCREEN[0],document=SCREEN[0],holdout_sql=QUERIES[0],
                           code_review=('reviewset-1-installed-base','reviewset-5-installed-base'),
                           reference_fresh=('readcheck-1-installed-base','readcheck-3-installed-base'))),
        'smaller':(dict(ubatch=256),dict(reference_fresh=('readcheck-2-installed-ub256',),
                                        code_review=('reviewset-2-installed-ub256','reviewset-4-installed-ub256'))),
        'quick':(dict(ubatch=256,effort='low'),dict(code=quick,document=quick,
                   holdout_sql=('fastsql-2-installed-low7ub256',),code_review=('reviewset-3-installed-low7ub256',)))
    }
    report={}
    signatures={}
    for profile,(settings,tasks) in definitions.items():
        report[profile]={}
        for task,labels in tasks.items():
            group=select(rows,blocks,task,labels,False,**settings)
            counts=Counter((r['task_hash'],r['seed'],r['subtask']) for r in group)
            if set(counts.values())!={len(labels)} or signatures.setdefault(task,set(counts))!=set(counts):
                raise ValueError('different tasks within or across profiles: '+task)
            report[profile][task]=summary(group,labels)
    return report


def build(rows,blocks):
    tasks={}
    accounting={}
    for task in ('code','document','holdout_sql'):
        labels=QUERIES if task=='holdout_sql' else SCREEN
        groups=[select(rows,blocks,task,names,bool(side)) for side,names in enumerate(labels)]
        counts=[Counter((r['seed'],r['task_hash'],r['subtask']) for r in g) for g in groups]
        if counts[0].keys()!=counts[1].keys() or any(set(c.values())!={len(names)} for c,names in zip(counts,labels)):
            raise ValueError('problem set or frequency differs: '+task)
        a,b=[summary(group,names) for group,names in zip(groups,labels)]
        rate=wait=None
        if a['seconds'] and b['seconds']:
            rate=100*(b['server_tok_s']/a['server_tok_s']-1)
            wait=100*(1-b['seconds']/a['seconds'])
        comparable=sooner=0
        for seed,_,subtask in counts[0]:
            pairs=[[r for r in group if r['seed']==seed and r['subtask']==subtask] for group in groups]
            values=[median(r['elapsed'] for r in p) if all(r['passed'] for r in p) else None for p in pairs]
            if None not in values:
                comparable+=1
                sooner+=int(values[1]<values[0])
            if task=='holdout_sql':
                accounting[subtask]=dict(baseline_seconds=values[0],trial_seconds=values[1])
        tasks[task]=dict(baseline=a,candidate=b,rate_change_pct=rate,time_saved_pct=wait,
                         same_problems=len(counts[0]),comparable_problems=comparable,lower_median_wait=sooner)
    paired=[reuse(rows,blocks,label,bool(i)) for i,label in enumerate(
        ('guidefacts-1-installed-base','guidefacts-2-installed-p7'))]
    return dict(tasks=tasks,accounting=accounting,document_reuse=paired,long_code=long_code(rows,blocks),
                profiles=profiles(rows,blocks))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ledger',type=Path,default=Path('runs/ledger.jsonl'))
    p.add_argument('--out',type=Path,default=Path('tables'))
    args=p.parse_args()
    result=build(*samples(load(args.ledger)))
    args.out.mkdir(exist_ok=True,parents=True)
    (args.out/'scorecard.json').write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    for name,row in result['tasks'].items():
        trial=row['candidate']
        print(name,trial['passed'],'/',trial['attempts'],'passed; median server tok/s:',
              round(trial['server_tok_s'],3) if trial['server_tok_s'] else 'unscored')
