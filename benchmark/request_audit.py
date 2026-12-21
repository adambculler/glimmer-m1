"""Rebuild journal, guide and uncapped request bytes without a server or tokenizer.

The logged number of records, not a fabricated token count, sets the length of
this offline journal. The generator is deliberately independent of the live
sizing loop. Observed token counts and positions still require a hardware run.
"""
import hashlib
import json
import random

from acceptance import SPEED
from integrity import check, check_retrieval
from longform import PLANTS, SHADES, SITES, THINGS
from reference import QUESTIONS, guide
from results import samples
from trial import MODEL


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def journal(placement,window):
    n=placement['records']
    check(type(n) is int and 3<=n<=32768,'out-of-range record count')
    rng=random.Random('journal::{}::{}::{}'.format(window,placement['point'],placement['seed']))

    def next_name(used):
        while True:
            name=f'{rng.choice(SHADES)} {rng.choice(PLANTS)} {rng.choice(THINGS)}'
            if name not in used:
                return name

    names=[]
    for _ in SITES:
        names.append(next_name(names))
    inserts={round((.1+.4*j)*n):(site,name) for j,(site,name) in enumerate(zip(SITES,names))}
    check(len(inserts)==3 and max(inserts)<n,'overlapping or missing entry')
    lines=['Read this journal. There are three museum registers among ordinary records.\n']
    for index in range(n):
        # Even the three replaced lines consume all five draws of an ordinary row.
        item=next_name(names)
        who=rng.choice('crew guide conservator curator driver trainee archivist clerk'.split())
        verb=rng.choice('filed verified catalogued inspected repacked measured received'.split())
        place=rng.choice(('near the jetty','by the pier','at the gallery','above the quay','in the depot','at the annex'))
        bay=rng.randint(1,80)
        if index in inserts:
            site,name=inserts[index]
            lines.append(f'Museum register for {site}. Featured exhibit: {name}. End of museum register.\n')
        else:
            lines.append(f'Record {index+1}: the {who} {verb} the {item} {place} in bay {bay}.\n')
    lines.append('\nList the featured exhibit at Juniper Quay, Saffron Point, and Violet Reach, in this order. '
                 'Use each exact lowercase three-word exhibit label, no punctuation except for a single | between '
                 'labels, no padding or other text. Do not include the site names.')
    text=''.join(lines)
    check(all(text.count(name)==1 for name in names),'ambiguous exhibit')
    indices=[text.index(name) for name in names]
    check(indices==sorted(indices),'exhibit order')
    return text,sha('|'.join(names))


def check_payload(event,text,effort,*,cached=False,timed=False,**options):
    check(effort in ('low','medium'),'unexpected effort')
    request=dict(model=MODEL,messages=[dict(role='user',content=text)],temperature=1.0,
                 top_k=64,top_p=0.95,stream=True,stream_options={'include_usage':True},
                 seed=event['seed'],cache_prompt=cached,timings_per_token=timed,
                 reasoning_effort=effort,**options)
    content={k:v for k,v in request.items() if k not in ('model','reasoning_effort','timings_per_token','cache_prompt')}
    check(sha(json.dumps(content,sort_keys=True,separators=(',',':')))==event['task_hash'],'task mismatch')
    check(sha(json.dumps(request,separators=(',',':')))==event['input_hash'],'request mismatch')


def check_request(event,text,effort,uncapped):
    check(event['cached']==0,'unexpected cache')
    if uncapped:
        check(event['seed']==6241 and event['limit'] is None,'unexpected long coding request')
        check_payload(event,text,effort,timed=True)
    else:
        check_payload(event,text,effort,max_tokens=768,return_progress=True)


def guide_check(events):
    """Check the full prefix, changes of question, order and raw answer digests.

    These comparisons have the same three questions. No other variants or
    incomplete processes are added. The literal count does not alter grades.
    """
    doc=guide()
    prefix='Use the following public Python style guide as reference material.\n\n'+doc+'\n\nQuestion: '
    expected={0:'4|79|72',1:'Block Comments|Inline Comments|Documentation Strings',
              3:doc.split('Copyright\n=========\n\n',1)[1].strip()}
    fresh=((0,False),(1,False),(3,False))
    pairs=((0,False),(3,True),(1,False),(0,True),(3,False),(1,True))
    counts=dict(checked=0,fresh=0,retained=0,literal=0)
    _,blocks=samples(events)
    for block in blocks:
        if block['excluded']:
            continue
        label=block['label']
        if label=='guidefacts-1-installed-base' or label.startswith('nreuse-'):
            order=pairs
        elif label.startswith(('readcheck-1-','readcheck-2-','readcheck-3-','nread-','nquickread-')):
            order=fresh
        else:
            continue
        group=[e for e in events if e['run']==block['run'] and e['event']=='sample'
               and e['task'].startswith('reference_')]
        check(len(group)==len(order),'guide coverage')
        for event,(index,reuse) in zip(group,order):
            check(event['question']==index and event['seed']==4510+index and event['limit']==1024,
                  'guide question, seed or cap')
            check(event['task']==('reference_reuse' if reuse else 'reference_fresh'),'guide mode')
            hits,size=event['cached'],event['prompt_tokens']
            check(.8*size<=hits<size if reuse else hits==0,'unexpected prefix reuse')
            check_payload(event,prefix+QUESTIONS[index],block['effort'],cached=reuse,max_tokens=1024)
            counts['checked']+=1
            counts['retained' if reuse else 'fresh']+=1
            counts['literal']+=event['answer_sha256']==sha(expected[index])
    return counts


def replay(events):
    """Count verified inputs only, not successful answers or new measurements."""
    _,blocks=samples(events)
    active={b['run']:b for b in blocks if not b['excluded']}
    pending={}
    matched={'journal':0,'uncapped':0}
    for event in events:
        key=event['run']
        if key not in active:
            continue
        block=active[key]
        if event['event']=='placement':
            check(key not in pending,'journal placement reused')
            pending[key]=event
        elif event['event']=='gate':
            if event['task']=='speed':
                check_request(event,SPEED,block['effort'],True)
                matched['uncapped']+=1
            elif event['task'].startswith('needle_'):
                check(key in pending,'missing preceding placement')
                placement=pending.pop(key)
                check_retrieval(event,placement,block['context'])
                text,answer=journal(placement,block['context'])
                check(answer==event['stripped_sha256'],'exhibit digest mismatch')
                check_request(event,text,block['effort'],False)
                matched['journal']+=1
    check(not pending,'unclaimed journal placement')
    return matched
