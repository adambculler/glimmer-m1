"""Validate new rows independently of the fixed discovery scorecard. Offline, stdlib only."""
from collections import defaultdict
from dataclasses import asdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

import problems
import run
from safety import CORE, BUILD, STOCK, INSTALLED, issue, proved
from trial import MODEL, digest
from results import load, samples
from integrity import (check, check_measurement, check_retrieval, expected_reviews,
                       requests, signature)

HERE=Path(__file__).resolve().parent
PIN='303e67638cc9a75f311f0c385b9fda73d6952186f8e6c53285b36aaa12016a3d'
RECIPE='c078395129f75b4b81933bfa151bc0eb89c1402ce7324fb946db28e54f33a35e'


def frozen():
    manifest=(HERE/'FROZEN.sha256').read_bytes()
    check(hashlib.sha256(manifest).hexdigest()==PIN,'protocol seal')
    checked=set()
    for line in manifest.decode('ascii').splitlines():
        sha,name=line.split('  ')
        path=HERE.parent/name
        check(path.resolve()==path and path.is_file() and path.is_relative_to(HERE.parent)
              and name not in checked,'protocol file')
        check(hashlib.sha256(path.read_bytes()).hexdigest()==sha,'changed protocol input: '+name)
        checked.add(name)
    return len(checked)


def roster():
    return {f'{tag}-{i}-{profile.replace(":","-")}':(suite,profile)
            for tag,(suite,names,_) in run.ORDER.items() for i,profile in enumerate(names,1)}


def one(events,kind):
    hits=[e for e in events if e['event']==kind]
    check(len(hits)==1,'missing or duplicate '+kind)
    return hits[0]


def verify_start(start,profile):
    config=run.compare.choose(profile)[1]
    expected=BUILD+('+stock-'+STOCK[:12] if profile==run.C else '')
    check(start['engine']==expected and start['config']==asdict(config),'wrong build or config')
    args=config.command('llama-server','WEIGHTS',50000)
    check(args==start['normalized'],'launch flags')
    return digest(json.dumps(args,separators=(',',':')))


def service(events,profile):
    ready=one(events,'ready')
    check(ready['context']==262144 and ready['model']==MODEL and ready['only_loopback'] is True
          and ready['speculative'] is True and ready['startup']>0,'context or identity')
    if profile==run.C:
        m=one(events,'mapped')
        check(m['variant']=='stock' and m['sha256']==STOCK and m['unambiguous'] is True,'backend')
    warm=one(events,'warmup')
    check(warm['grade'] and warm['seed']==101 and warm['finish']=='stop','warmup')


def history_links(events):
    links=[]
    for prefix,total in [('widehalf',131002),('widegate',222731)]:
        label=prefix+'-1-clean-low7ub256'
        group=[e for e in events if e['label']==label]
        rows,blocks=samples(group)
        check(len(blocks)==1 and not blocks[0]['excluded'] and len(rows)==1 and rows[0]['passed'],'prior eligibility')
        check(verify_start(one(group,'start'),run.C)==RECIPE,'prior argument hash')
        service(group,run.C)
        e=one(group,'gate')
        p=one(group,'placement')
        check_retrieval(e,p,262144)
        check(e['prompt_tokens']==total,'prior length mismatch')
        links.append(dict(label=label,input=total,positions=p['positions'],expected=e['expected_sha256'],
                          observed=e['stripped_sha256'],recipe=RECIPE,backend=STOCK))
    return links


@lru_cache(maxsize=1)
def signatures():
    result=requests()
    for _,seed,text in problems.questions():
        result['bounded','expression',seed]=signature(seed,text,2048)
    return result


def expected(suite):
    return {'screen':[1701,1702,1711,1712,1721,1722],'full':[9689],
            'all':[6201,6202,6203,6204,6205,6241],'traces':list(range(8301,8307)),
            'holdout':list(range(7410,7416)),'bounded':list(range(9501,9507)),
            'copy_audit':[1701,7510,1711,7511,1721,7512],
            'facts':[4510,4513,4511,4510,4513,4511],'reading':[1701,1711,1721,4510,4511,4513],
            'single':[4510,4511,4513]}[suite]


def check_expression(e):
    data=e['check']
    check(set(data)=={'verdict','tree','cases'},'unexpected expression data')
    if data['tree'] is None:
        result,values='format',[]
    else:
        try:
            values=problems.replay(e['subtask'],data['tree'])
            result='pass' if all(values) else 'wrong'
        except ArithmeticError:
            result,values='arithmetic',[]
    check(data['verdict']==result and data['cases']==values and
          all(type(x) is bool for x in data['cases']),'expression verdict')
    valid=result=='pass' and not e['unexpected_calls'] and e['finish']=='stop' and not e['looping']
    check(e['grade']==valid,'expression grade')


def measured(e):
    check_measurement(e)
    check(e['model']==MODEL and e['generated']>0 and e['prompt_tokens']>0,'request identity')
    task=e['task']
    if e['event']=='sample':
        check(e['task_hash']==signatures().get((e['suite'],task,e['seed'])),'wrong request signature')
    if task=='expression':
        check((e['subtask'],e['seed']) in [(k,s) for k,s,_ in problems.questions()],'expression key')
        check_expression(e)
    if task in ('sql','holdout_sql'):
        ok,reason=run.classify(run.prior_index(),e['task_hash'],e['answer_sha256'])
        check(e['answer_check']==reason and e['grade']==bool(ok and e['finish']=='stop'),'SQL digest')
        if task=='holdout_sql':
            check((e['subtask'],e['seed']) in [(k,s) for k,s,_ in run.holdout.suite()],'SQL key')
    if task=='speed':
        check(e['limit'] is None and e['seed']==6241,'speed task cap or seed')
        good=bool(e['tps30'] and e['tps30']>=21.5 and not e['looping'] and e['finish']=='stop')
        check(e['grade']==good,'speed grade')
    if task=='code_review':
        check((e['subtask'],e['expected_sha256'])==expected_reviews()[e['seed']],'review key')
        same=e['expected_sha256']==e['stripped_sha256']
        check(e['answer_exact']==same and e['grade']==(same and e['finish']=='stop' and not e['looping']),'trace grade')
    if task=='copy_edit':
        targets={s:(k,digest(target)) for t,k,s,_,target in run.filebench.suite() if t=='copy_edit'}
        check((e['subtask'],e['expected_sha256'])==targets[e['seed']],'edit target')
        check(e['raw_identical']==(e['answer_sha256']==e['expected_sha256']),'raw match')
        same=e['expected_sha256']==e['stripped_sha256']
        check(e['grade']==(same and e['finish']=='stop'),'edit grade')
        check(e['inspect_only']==run.filebench.joint_only(task,same,e),'joint flag')
    if task in ('reference_fresh','reference_reuse'):
        check(e['question']==e['seed']-4510 and e['grade']==(e['answer_exact'] and
              e['finish']=='stop' and not e['looping']),'guide grade')


def completed(group,measurements,suite,profile):
    service(group,profile)
    ident=one(group,'identity')
    check(ident['sha256']==(STOCK if profile==run.C else INSTALLED) and ident['one_slot'] and
          ident['paths'] and ident['private'],'identity evidence')
    packs=[e for e in group if e['event']=='pack']
    hosts=[e['sample'] for e in group if e['event']=='host']
    check(len(packs)==len(hosts)>=2,'power coverage')
    check(all(not issue(packs[:n+1]) and p['gpu']==h['load'] and abs(p['pct']-h['battery_pct'])<=1
              for n,(p,h) in enumerate(zip(packs,hosts))),'power issue')
    if suite=='screen':
        check(proved(packs),'initial power')
    planned=[e for e in group if e['event']=='request']
    returned=[one(group,'warmup')]+measurements
    for req,res in zip(planned,returned,strict=True):
        check(req['effort']==group[0]['config']['effort'] and req['limit']==res['limit']
              and req['seed']==res['seed'] and req['cache']==(res.get('task')=='reference_reuse'),'request settings')
    seeds=[e['seed'] for e in measurements]
    if suite=='series':
        start=one(group,'series_start')
        end=one(group,'series_end')
        items=[e for e in group if e['event']=='series_item']
        check(0<len(seeds)<=20 and len(seeds)==end['completed']==len(items) and 0<end['seconds']<=1800,
              'series duration or count')
        check(seeds==[6241]*len(seeds) and len({e['task_hash'] for e in measurements})==1 and
              start['maximum']==20 and start['seconds']==1800,'series prompt')
        check([x['number'] for x in items]==list(range(1,len(items)+1)) and
              end['reason']==('count' if len(items)==20 else 'remaining_time'),'series stop')
    else:
        order=expected(suite)
        if suite=='all' and any(x['task']=='tool_request' and not x['grade'] for x in measurements):
            order.remove(6204)
        check(seeds==order,'request order')
    if suite=='full':
        check_retrieval(one(group,'gate'),one(group,'placement'),262144)
    if suite=='facts':
        fresh,follow=measurements[::2],measurements[1::2]
        check(all(a['task']=='reference_fresh' and b['task']=='reference_reuse' and
                  a['question']!=b['question'] for a,b in zip(fresh,follow)),'pair order')
        check(sorted(e['task_hash'] for e in fresh)==sorted(e['task_hash'] for e in follow),'pair membership')


def validate(events,reservations):
    plan=roster()
    check(len(reservations)==len(set(reservations))<=36 and set(reservations)<=plan.keys(),'unexpected reservation')
    rows,blocks=samples(events)
    labels=[b['label'] for b in blocks]
    check(len(labels)==len(set(labels)) and set(labels)<=set(reservations),'unexpected or duplicate start')
    check(labels==sorted(labels,key=list(plan).index),'unexpected order')
    by=defaultdict(list)
    for e in events:
        by[e['run']].append(e)
    last=0
    loaded=False
    for b in blocks:
        group=by[b['run']]
        suite,profile=plan[b['label']]
        check(b['stopped'] and b['status'] in ('ok','void') and b['last']>=b['first']>=last,'closure or overlap')
        last=b['last']
        verify_start(one(group,'start'),profile)
        measurements=[e for e in group if e['event'] in ('sample','gate')]
        for e in measurements:
            measured(e)
        if b['excluded']:
            check(b['status']=='void' and one(group,'end').get('why'),'excluded lifetime marked successful')
            continue
        check(suite=='screen' or loaded,'no earlier loaded proof')
        completed(group,measurements,suite,profile)
        loaded=True
    return rows,blocks
