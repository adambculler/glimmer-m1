"""Offline internal-consistency checks. This is not independent validation of model quality."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re

from codecheck import cases as traces
from filebench import suite as portfolio
from holdout import suite as challenge
from panel import cases
from reference import requests as questions
from results import load, samples
from study import output_cap
from trial import digest, task_hash


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def signature(seed,prompt,cap):
    return task_hash(dict(messages=[dict(role='user',content=prompt)],seed=seed,temperature=1.,top_p=.95,
                          top_k=64,stream=True,stream_options=dict(include_usage=True),max_tokens=cap))


def expected_reviews():
    return {seed:(name,digest(key)) for name,seed,_,key in traces()}


def requests():
    known={}
    for _,seed,text,_ in traces():
        known['traces','code_review',seed]=signature(seed,text,2048)
    for suite in ('screen','practical','coding','edits','mixed'):
        for task,seed,text in cases(suite):
            known[suite,task,seed]=signature(seed,text,output_cap(task))
    for suite in ('pairs','fresh','facts','single','copy'):
        for i,reuse,text in questions(suite):
            task='reference_reuse' if reuse else 'reference_fresh'
            known[suite,task,4510+i]=signature(4510+i,text,1024)
    for key,seed,text in challenge():
        known['holdout','holdout_sql',seed]=signature(seed,text,3072)
    for task,key,seed,text,_ in portfolio():
        known['portfolio',task,seed]=signature(seed,text,1536)
        known['copy_audit',task,seed]=known['portfolio',task,seed]
    return known


def check_measurement(r):
    n,t,start=r['generated'],r['elapsed'],r['ttft']
    check(type(n) is int and n>=2 and 0<=start<t,'wrong count or duration')
    check(r['visible'] is None or start<=r['visible']<=t,'visible time')
    check(math.isclose(r['tps'],(n-1)/(t-start),rel_tol=1e-8),'client rate')
    check(math.isclose(r['end_to_end'],n/t,rel_tol=1e-8),'end-to-end rate')
    check(re.fullmatch(r'[a-f0-9]{64}',r['answer_sha256']),'answer digest')
    if r.get('drafted') is not None:
        check(0<=r['accepted']<=r['drafted'] and r['accepted']<=n,'draft counts')
    if r.get('tps30') is not None:
        w=r['window']
        check(r['task']=='speed' and r['limit'] is None,'capped or mismatched gate')
        a,b=w['first_count'],w['end_count']
        check(0<a<=b<=n and w['first_t']<=w['last_t']<=w['first_t']+30<w['next_t']<=t,'window span')
        points=w['points']
        check(len(points)>=3 and len(points)<=w['observations'] and points[0]==[0,a],'first observation')
        check(all(x[0]<=y[0] and x[1]<=y[1]<=n for x,y in zip(points,points[1:])),'reversed counters')
        check(points[-2][1]==b and math.isclose(points[-2][0],w['last_t']-w['first_t'],abs_tol=.0001)
              and math.isclose(points[-1][0],w['next_t']-w['first_t'],abs_tol=.0001),'missing bracket')
        check(math.isclose((b-a)/30,r['tps30'],rel_tol=1e-8),'window rate')
    if r.get('inspect_only'):
        check(r['task']=='copy_edit' and r['suite']=='copy_audit' and r['looping'] and r['grade']
              and r['finish']=='stop' and not r['answer_repetition'] and not r['reason_repetition'],'wrong diagnostic flag')
    if r.get('task')=='copy_edit' and r['grade']:
        check(r['expected_sha256']==r['stripped_sha256'],'file edit mismatch')
    if r.get('task','').startswith('needle_') and r['grade']:
        check(r['size_ok'] and r['expected_sha256']==r['stripped_sha256'],'retrieval mismatch')
    return True


def check_retrieval(e,placement,context):
    """Independently regenerate the expected labels; no model or tokenizer needed."""
    import random
    from longform import SHADES, PLANTS, THINGS, target, within
    p=placement
    name=e['task'].removeprefix('needle_')
    seed={'half':9331,'gate':9463,'full':9689}.get(name)
    check(seed and p['point']==name and p['seed']==seed==e['seed'],'retrieval identity')
    goal=target(context,name)
    check(context==e['window_size'] and p['goal']==goal,'different window')
    check(0<p['records'] and abs(p['body_tokens']-(goal-220))<=32,'invalid journal size')
    check(len(p['positions'])==3 and all(abs(x-y)<=.02 for x,y in zip(p['positions'],(.1,.5,.9))),
          'incorrect needle positions')
    check(e['size_ok'] and within(context,name,e['prompt_tokens']),'different prompt budget')
    check(e['limit']==768 and e['cached']==0 and not e['looping'] and e['finish']=='stop','invalid retrieval')
    rng=random.Random(f'journal::{context}::{name}::{seed}')
    labels=[]
    while len(labels)<3:
        label=' '.join(rng.choice(parts) for parts in (SHADES,PLANTS,THINGS))
        if label not in labels:
            labels.append(label)
    check(digest('|'.join(labels))==e['expected_sha256']==e['stripped_sha256'],'wrong exhibit labels')
    return True


def audit(events):
    rows,blocks=samples(events)
    check(bool(blocks),'no blocks')
    ids={b['run']:b for b in blocks}
    check(len(ids)==len(blocks),'duplicate block')
    known=requests()
    examples=expected_reviews()
    valid=Counter()
    for b in blocks:
        check(b['stopped'] and b['status'] in ('ok','void'),'unclosed '+b['label'])
    placements={}
    for e in events:
        b=ids[e['run']]
        if b['excluded']:
            continue
        if e['event']=='placement':
            key=e['run'],e['point']
            check(key not in placements,'duplicate placement')
            placements[key]=e
        if e['event'] not in ('sample','gate'):
            continue
        check_measurement(e)
        if e['task'].startswith('needle_') and e['grade']:
            key=e['run'],e['task'].removeprefix('needle_')
            check(key in placements,'missing earlier placement')
            check_retrieval(e,placements.pop(key),b['context'])
            valid['matched_retrieval']+=1
        if e['event']=='sample':
            key=e['suite'],e['task'],e['seed']
            check(e['task_hash']==known.get(key),'different prompt, seed or sampling: '+e['label'])
            if e['task']=='code_review':
                check((e['subtask'],e['expected_sha256'])==examples.get(e['seed']),'review identity')
                same=e['expected_sha256']==e['stripped_sha256']
                check(same==e['answer_exact'] and e['grade']==(same and e['finish']=='stop' and not e['looping']),
                      'wrong review grade')
            valid['matched_signatures']+=1
        valid[e['event']]+=1
    check(sum(b['attempted'] for b in blocks)==len(rows),'missing measurement')
    valid.update(dict(attempts=len(blocks),excluded_blocks=sum(bool(b['excluded']) for b in blocks),
                      measured=len(rows),passed=sum(not r['excluded'] and r['passed'] for r in rows)))
    return dict(valid)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ledger',type=Path,default=Path('runs/ledger.jsonl'))
    print(json.dumps(audit(load(p.parse_args().ledger)),sort_keys=True))
