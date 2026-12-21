"""Conservative repeated-control screen. No single bracket qualifies a release."""
import argparse
from collections import defaultdict
from pathlib import Path
import re
from statistics import median
from results import load, samples, save


HIGH=('server_tps','native_decode_tps','tps','prompt_tps','native_prefill_tps')
LOW=('elapsed','ttft','visible')
MACHINE=('startup','driver_peak_gib','nonreclaim_peak_gib')
META={'label','run','excluded','first','last','attempted','graded','status','stopped',
      'host_samples','swapout_growth_pages','wired_peak_gib',*MACHINE}


def change(values,higher):
    if any(x is None or x<=0 for x in values):
        return None
    a,b,c=values
    return 100*(b/max(a,c)-1 if higher else 1-b/min(a,c))


def assess(rows,blocks):
    by=defaultdict(list)
    for row in rows:
        if row['event']=='sample':
            by[row['run']].append(row)
    comparisons=[]
    for trio in zip(blocks,blocks[1:],blocks[2:]):
        labels=[b['label'] for b in trio]
        parts=[re.fullmatch(r'(.+)-(\d+)-([a-z0-9]+)-([a-z0-9]+)',label) for label in labels]
        if not all(parts) or len({m[1] for m in parts})!=1:
            continue
        i=int(parts[0][2])
        if [int(p[2]) for p in parts]!=[i,i+1,i+2]:
            continue
        controls=[{k:v for k,v in b.items() if k not in META} for b in trio]
        left,trial,right=controls
        if left!=right or left==trial:
            continue
        diff=sorted(k for k in left.keys() | trial.keys() if left.get(k)!=trial.get(k))
        groups=[by[b['run']] for b in trio]
        inputs=[[(r['task'],r['suite'],r['seed'],r['task_hash']) for r in g] for g in groups]
        all_tasks=sorted({r['task'] for g in groups for r in g})
        valid=(all(not b['excluded'] and b['stopped'] and b['status']=='ok' for b in trio)
               and inputs[0]==inputs[1]==inputs[2] and len(inputs[0])>=6
               and all(r['passed'] and not r['excluded'] for g in groups for r in g))
        report=[]
        adverse=set()
        device={f:change([b[f] for b in trio],False) for f in MACHINE}
        for f,v in device.items():
            if v is None or v < -3:
                adverse.add(f)
        for task in all_tasks:
            pieces=[[r for r in g if r['task']==task] for g in groups]
            if any(len({(r['task_hash'],r['seed']) for r in g})<3 for g in pieces):
                valid=False
            metrics={}
            for f in HIGH+LOW:
                values=[[r.get(f) for r in p] for p in pieces]
                triplet=[median(v) if v and None not in v else None for v in values]
                metrics[f]=gain=change(triplet,f in HIGH)
                if gain is None and f in ('tps',*LOW):
                    valid=False
                if gain is not None and gain < -3:
                    adverse.add(task+'.'+f)
            primary=next((f for f in HIGH[:3] if metrics[f] is not None),'tps')
            report.append((task,metrics,primary))
        # Secondary prefill experiment only. Matching visible data and lengths across
        # all tasks guards against mistaking a changed answer for faster prompt reads.
        fingerprints=[[(r.get('answer_sha256'),r.get('prompt_tokens'),r.get('generated')) for r in g]
                      for g in groups]
        identical=(valid and diff==['ubatch'] and fingerprints[0]==fingerprints[1]==fingerprints[2]
                   and all(all(item) for item in fingerprints[0])
                   and all(r.get('cached')==0 for g in groups for r in g))
        for task,metrics,primary in report:
            input_gain=bool(identical and task in ('document','reference_fresh')
                            and metrics['prompt_tps'] is not None and metrics['prompt_tps']>3
                            and metrics['elapsed']>0 and metrics['ttft']>0
                            and metrics['server_tps'] is not None and metrics['server_tps']>=-3
                            and metrics['tps']>=-3)
            directional=bool(valid and len(diff)==1 and metrics[primary]>0 and metrics['tps']>0)
            comparisons.append(dict(before=labels[0],candidate=labels[1],after=labels[2],task=task,
                        changed=' '.join(diff),eligible=valid,rate=primary,directional=directional,
                        protected_gain=directional and not adverse,regressions=' '.join(sorted(adverse)),
                        input_gain=input_gain,input_protected=input_gain and not adverse,
                        **{k+'_pct':v if valid else None for k,v in {**device,**metrics}.items()}))
    return comparisons


def matched(rows,checks):
    """Show each individual comparison. Never break an ineligible bracket into wins."""
    group=defaultdict(list)
    for row in rows:
        if row['event']=='sample':
            group[row['label'],row['task']].append(row)
    out=[]
    for check in checks:
        if not check['eligible']:
            continue
        fields=('before','candidate','after','task','changed','rate')
        names=[check[k] for k in fields[:3]]
        sets=[group[name,check['task']] for name in names]
        for triple in zip(*sets,strict=True):
            a,b,c=triple
            if len({(r['task_hash'],r['seed']) for r in triple})!=1:
                raise ValueError('problem mismatch')
            fingerprints=[r.get('answer_sha256') for r in triple]
            same=len(set(fingerprints))==1 if all(fingerprints) else None
            speed=change([r.get(check['rate']) for r in triple],True)
            wall=change([r['elapsed'] for r in triple],False)
            out.append(dict(**{k:check[k] for k in fields},subtask=b.get('subtask'),seed=b['seed'],
                            task_hash=b['task_hash'],same_visible_answer=same,
                            control_seconds=min(a['elapsed'],c['elapsed']),trial_seconds=b['elapsed'],
                            elapsed_pct=wall,sooner=wall>0,decode_pct=speed,faster_decode=speed>0,
                            tokens_before=a.get('generated'),tokens_trial=b.get('generated'),
                            tokens_after=c.get('generated')))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ledger',type=Path,default=Path('runs/ledger.jsonl'))
    p.add_argument('--out',type=Path,default=Path('tables'))
    args=p.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    rows,blocks=samples(load(args.ledger))
    checks=assess(rows,blocks)
    save(args.out/'matched.csv',matched(rows,checks))
    save(args.out/'brackets.csv',checks)
    print(len(checks),'workload comparisons;',sum(r['protected_gain'] for r in checks),'passed screening; not a release gate.')
