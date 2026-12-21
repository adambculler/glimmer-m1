"""Offline journal diagnostics: actual sizes, measured input spans and host readings."""
import argparse
from collections import defaultdict
import json
from math import isfinite
from pathlib import Path

from integrity import audit, check
from results import load, samples


def spans(points,total):
    """Use progress counters, not chunk counts or interpolated quarter times."""
    anchors=[(0,0)]
    for p in points:
        n,ms=p['processed'],p['time_ms']
        check(p['total']==total and p['cache']==0,'progress size or cache mismatch')
        check(type(n) is int and type(ms) in (int,float) and isfinite(ms),'invalid counter')
        if (n,ms)==(0,0) and len(anchors)==1:
            continue
        check(anchors[-1][0]<n<=total and anchors[-1][1]<ms,'nonmonotone progress')
        anchors.append((n,ms))
    if not total or anchors[-1][0]!=total:
        return None
    first=next(x for x in anchors if 4*x[0]>=total)
    last=next(x for x in reversed(anchors) if 4*x[0]<=3*total)
    if first[0]>last[0]:
        return None
    def segment(a,b):
        diff=b[1]-a[1]
        return dict(start=a[0],end=b[0],ms=diff,tps=1000*(b[0]-a[0])/diff)
    return dict(early=segment(anchors[0],first),late=segment(last,anchors[-1]))


def charge(host):
    values=[s.get('battery_pct') for s in host]
    if all(x is None for x in values):
        return None
    check(all(type(x) is int and 15<x<=100 for x in values),'incomplete or unsafe power readings')
    return dict(first=values[0],last=values[-1],low=min(values))


def report(events):
    # audit validates completed lifetimes, placement and exact answer independently.
    audit(events)
    _,blocks=samples(events)
    by_run=defaultdict(list)
    for e in events:
        by_run[e['run']].append(e)
    out=[]
    for b in blocks:
        raw=by_run[b['run']]
        if not any(e['event']=='placement' for e in raw):
            continue
        host=[e['sample'] for e in raw if e['event']=='host']
        base={k:b[k] for k in ('label','context','engine','excluded','driver_peak_gib',
                               'nonreclaim_peak_gib','swapout_growth_pages')}
        base['charge']=charge(host) if not b['excluded'] else None
        current=None
        for e in raw:
            if e['event']=='placement':
                check(current is None,'unfinished placement')
                current=dict(base,passed=False,point=e['point'],positions=e['positions'],
                             records=e['records'],body_tokens=e['body_tokens'])
                points=[]
                out.append(current)
            elif current is not None and e['event']=='progress':
                points.append(e)
            elif e['event']=='gate' and e['task'].startswith('needle_'):
                check(current is not None and e['task']=='needle_'+current['point'],'unmatched retrieval')
                if e['grade'] is True and not b['excluded']:
                    current.update({k:e[k] for k in ('prompt_tokens','ttft','visible','elapsed',
                                                     'prompt_tps','generated','server_tps')})
                    current.update(passed=True,spans=spans(points,e['prompt_tokens']),
                                   occupied_pct=e['prompt_tokens']*100/b['context'])
                current=None
        check(current is None or b['excluded'],'missing gate')
    return out


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger',type=Path,default=Path('runs/ledger.jsonl'))
    print(json.dumps(report(load(parser.parse_args().ledger)),indent=2,allow_nan=False))
