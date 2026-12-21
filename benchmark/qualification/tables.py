"""Derived tables for a separate confirmation ledger. Nothing contacts a model."""
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import median

import validate as v
from validate import CORE, load, samples, run
from brackets import assess, matched
from scorecard import profiles
from safety import proved

FILES=('roster.csv','requests.csv','clocks.csv','brackets.csv','paired.csv','failures.csv',
       'power.csv','programs.csv','report.json')
CLOCKS=('elapsed','ttft','visible','prompt_tokens','cached','prompt_tps','prefill',
        'generated','retoken_reason','retoken_answer','server_tps','tps','end_to_end',
        'tps30','drafted','accepted','reason_chars','answer_chars')
DEVICE=('startup','driver_peak_gib','nonreclaim_peak_gib','wired_peak_gib')


def metric(values,valid=True):
    observed=[v for v in values if v is not None]
    ok=bool(observed) and valid and len(observed)==len(values)
    return {'n':len(observed),'min':min(observed) if ok else None,
            'median':median(observed) if ok else None,'max':max(observed) if ok else None}


def summarize(rows,blocks,task,labels,per,complete=True):
    raw=[r for r in rows if r['label'] in labels and r['task']==task]
    kept=[r for r in raw if not r['excluded']]
    machine=[b for b in blocks if b['label'] in labels and not b['excluded']]
    count=sum(r['passed'] for r in kept)
    planned=per*len(labels)
    valid=bool(planned and complete and count==len(kept)==planned and len(machine)==len(labels)
               and all(sum(r['label']==s for r in kept)==per for s in labels))
    metrics={k:metric([r[k] for r in kept],valid) for k in CLOCKS}
    metrics.update({k:metric([b[k] for b in machine],valid) for k in DEVICE})
    counts=dict(planned=planned,attempted=len(raw),excluded=len(raw)-len(kept),
                ok=count,failed=len(kept)-count,blocks=len(machine))
    return dict(labels=list(labels),qualified=valid,counts=counts,metrics=metrics)


def original(rows,blocks):
    groups={}
    for key,tasks in profiles(rows,blocks).items():
        for task,h in tasks.items():
            labels=h['blocks']
            group=summarize(rows,blocks,task,labels,h['attempts']//len(labels))
            v.check(group['metrics']['elapsed']['median']==h['seconds'] and
                    group['metrics']['server_tps']['median']==h['server_tok_s'],'prior headline discrepancy')
            groups[key+'/'+task]=group
    return groups


def confirmation(rows,blocks):
    groups={}
    spec=v.roster()
    def choose(tags,name):
        return [k for k,(_,p) in spec.items() if p==name and k.split('-')[0] in tags]
    main=('nfirst','nsecond')
    both=[k for k in spec if k.split('-')[0] in main]
    full=all(any(b['label']==k and not b['excluded'] and b['attempted']==6 for b in blocks) for k in both)
    for key,profile in [('current',run.B),('quick',run.Q),('effort',run.L)]:
        for task in ('code','document'):
            groups[key+'/'+task]=summarize(rows,blocks,task,choose(main,profile),3,full)
        if key!='effort':
            for tag,task in [('ntrace','code_review'),('nledger','holdout_sql'),('nsolve','expression')]:
                groups[key+'/'+task]=summarize(rows,blocks,task,choose([tag],profile),6)
    for tag,prefix,task,profiles_,n in [
        ('nbatch','batch','code',[run.B,run.U],3),('nbatch','batch','document',[run.B,run.U],3),
        ('nedit','edits','copy_edit',[run.B,run.E],3),('nedit','edits','sql',[run.B,run.E],3),
        ('nreuse','reuse','reference_fresh',[run.B],3),('nreuse','reuse','reference_reuse',[run.B],3),
        ('nread','reading','reference_fresh',[run.B,run.U],3),('nread','reading','code',[run.B,run.U],3),
        ('nquickread','separate','reference_fresh',[run.Q],3),('ngates','feature','speed',[run.Q,run.C],1)]:
        for profile in profiles_:
            groups[prefix+'/'+profile+'/'+task]=summarize(rows,blocks,task,choose([tag],profile),n)
    return groups


def movement(old,new):
    if not old.get('qualified') or not new.get('qualified'):
        return None
    diff={}
    for k in ('elapsed','server_tps'):
        a,b=[g['metrics'][k]['median'] for g in (old,new)]
        if not a or not b:
            return None
        diff[k+'_pct']=100*(b/a-1)
    diff['investigate']=any(abs(d)>5 for d in diff.values())
    return diff


def staggered(rows,triplet):
    """Use the locked formula on a projected three-leg order, preserving original IDs.

    assess groups requests by immutable run ID, but also requires consecutive design indices.
    These contrasts use outer controls, not adjacent controls. Never rewrite the ledger.
    """
    if len(triplet)!=3:
        return []
    projected=[]
    for i,b in enumerate(triplet,1):
        prefix,_,engine,name=b['label'].rsplit('-',3)
        projected.append(dict(b,label=f'{prefix}-{i}-{engine}-{name}'))
    return [dict(row,adjacent=False,before=triplet[0]['label'],candidate=triplet[1]['label'],
                 after=triplet[2]['label']) for row in assess(rows,projected)]


def comparisons(rows,blocks):
    checks=[dict(row,adjacent=True) for row in assess(rows,blocks)]
    for name in ('nfirst','nsecond'):
        series=[b for b in blocks if b['label'].startswith(name+'-')]
        if len(series)==5:
            for middle in (1,3):
                checks.extend(staggered(rows,[series[0],series[middle],series[4]]))
    pairs=matched(rows,checks)
    key={(x['before'],x['candidate'],x['after']):x['adjacent'] for x in checks}
    for item in pairs:
        item['adjacent']=key[item['before'],item['candidate'],item['after']]
    return checks,pairs


def drift(rows):
    if (len(rows)<10 or any(r['excluded'] or r['finish']!='stop' or r['looping'] for r in rows)
        or len({(r['task_hash'],r['seed'],r['prompt_tokens'],r['cached']) for r in rows})!=1):
        return None
    result={}
    for field in ('server_tps','tps','tps30','elapsed','generated','ttft','visible','retoken_reason','retoken_answer'):
        if any(r[field] is None for r in rows):
            result[field]=None
            continue
        start,finish=[median(r[field] for r in piece) for piece in (rows[:5],rows[-5:])]
        result[field]=dict(first5=start,last5=finish,pct=100*(finish/start-1) if start else None)
    return result


def reuse(rows):
    if len(rows)!=6 or any(r['excluded'] or not r['passed'] or not r['answer_exact'] for r in rows):
        return None
    a,b=rows[::2],rows[1::2]
    if not all(x['task']=='reference_fresh' and y['task']=='reference_reuse' and
               x['question']!=y['question'] and x['cached']==0 and
               .8*y['prompt_tokens']<=y['cached']<y['prompt_tokens'] for x,y in zip(a,b)):
        return None
    def group(part):
        return sorted((r['question'],r['seed'],r['task_hash'],r['prompt_tokens'],r['answer_sha256']) for r in part)
    if group(a)!=group(b) or {r['question'] for r in a}!={0,1,3}:
        return None
    return dict(pairs=3,hits=[r['cached'] for r in b],fresh_s=median(r['elapsed'] for r in a),
                followup_s=median(r['elapsed'] for r in b))


def power(events,blocks):
    grouped=defaultdict(list)
    for e in events:
        grouped[e['run']].append(e)
    result=[]
    for b in blocks:
        group=grouped[b['run']]
        packs=[e for e in group if e['event']=='pack']
        hosts=[e['sample'] for e in group if e['event']=='host']
        loaded=[p for p in packs if p['gpu']>=60]
        item=dict(label=b['label'],excluded=b['excluded'],samples=len(packs),loaded=len(loaded),
                  thermal_warnings=sum(bool(h['serious']) for h in hosts),
                  swapout_growth_pages=b['swapout_growth_pages'],
                  proof=bool(not b['excluded'] and proved(packs)))
        if packs:
            item.update(start_pct=packs[0]['pct'],end_pct=packs[-1]['pct'],low_pct=min(p['pct'] for p in packs),
                        watts_min=min(p['watts'] for p in packs),watts_max=max(p['watts'] for p in packs),
                        used_swap_growth=max(p['swap'] for p in packs)-packs[0]['swap'],
                        min_pack_ma=min(p['ma'] for p in packs),min_instant_ma=min(p['instant_ma'] for p in packs),
                        max_input_w=max(p['mw'] for p in packs)/1000,
                        peak_gpu=max(p['gpu'] for p in packs))
        if loaded:
            item.update(loaded_span=loaded[-1]['age']-loaded[0]['age'],
                        loaded_median_w=median(p['mw'] for p in loaded)/1000,
                        loaded_mean_pack_ma=sum(p['ma'] for p in loaded)/len(loaded),
                        loaded_mean_instant_ma=sum(p['instant_ma'] for p in loaded)/len(loaded))
        result.append(item)
    return result


def write_csv(path,records,required):
    fields=list(dict.fromkeys([*required,*(k for r in records for k in r)]))
    with path.open('w',encoding='utf-8',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=fields,lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


def render(events,reservations,out):
    v.frozen()
    historical=load(CORE/'runs/ledger.jsonl')
    old=original(*samples(historical))
    links=v.history_links(historical)
    rows,blocks=v.validate(events,reservations)
    new=confirmation(rows,blocks)
    checks,pairs=comparisons(rows,blocks)
    watts=power(events,blocks)
    plan=[]
    failures=[]
    for label,(suite,profile) in v.roster().items():
        block=next((b for b in blocks if b['label']==label),{})
        detail=block.get('excluded','reserved_not_started' if label in reservations else 'not_attempted')
        served=[r for r in rows if r['label']==label]
        ok=sum(r['passed'] and not r['excluded'] for r in served)
        plan.append(dict(label=label,suite=suite,profile=profile,**{k:x for k,x in block.items() if k!='label'},
                         disposition=detail or 'complete',usable_passes=ok))
        if detail:
            failures.append(dict(label=label,level='lifetime',reason=detail))
        for row in served:
            if row['excluded'] or not row['passed'] or row.get('syntax_only') is False:
                failures.append(dict(label=label,level='request',task=row['task'],subtask=row['subtask'],seed=row['seed'],
                                     reason=row['excluded'] or row['reason'] or 'syntax_only_failure',
                                     detail=row['answer_check'],joint=row['looping'],inspect=row['inspect_only']))
    programs=[]
    for event in events:
        if event.get('task')=='expression':
            data=event['check']
            programs.append(dict(label=event['label'],task=event['subtask'],seed=event['seed'],verdict=data['verdict'],
                                 matches=sum(data['cases']),examples=len(v.problems.TASKS[event['subtask']][1]),
                                 pattern=''.join('Y' if x else 'N' for x in data['cases']),
                                 excluded=next(b['excluded'] for b in blocks if b['run']==event['run'])))
    clocks=[]
    for phase,groups in [('discovery',old),('confirmation',new)]:
        for key,g in groups.items():
            for name,values in g['metrics'].items():
                clocks.append(dict(phase=phase,group=key,**g['counts'],qualified=g['qualified'],
                                   metric=name,**values,labels=' '.join(g['labels'])))
    series=[r for r in rows if r['label'].startswith('nseries-')]
    end=next((x for x in events if x['event']=='series_end'),None)
    sustained=None
    if series or end:
        valid=bool(end and series and not any(r['excluded'] for r in series))
        sustained=dict(complete=valid,n=len(series),seconds=end['seconds'] if end else None,
                       reason=end['reason'] if end else 'interrupted',
                       speed_passes=sum(r['passed'] and not r['excluded'] for r in series),
                       syntax_passes=sum(r['syntax_only'] and not r['excluded'] for r in series),
                       clocks={k:metric([r[k] for r in series],valid) for k in CLOCKS},
                       drift=drift(series) if valid else None)
    valid_inputs=[r['prompt_tokens'] for r in rows if r['task']=='needle_full' and r['passed'] and not r['excluded']]
    report=dict(reserved=len(reservations),started=len(blocks),not_started=len(plan)-len(blocks),
                excluded=sum(bool(b['excluded']) for b in blocks),measured=len(rows),
                passed=sum(r['passed'] and not r['excluded'] for r in rows),
                loaded_power=any(p['proof'] and p['label'].startswith(('nfirst-','nsecond-','nbatch-')) for p in watts),
                links=links,longest_exact=max([x['input'] for x in links]+valid_inputs),
                series=sustained,reuse=reuse([r for r in rows if r['label'].startswith('nreuse-')]),
                movement={k:movement(old[k],new[k]) for k in sorted(old.keys() & new.keys())},
                original=old,confirmation=new)
    out.mkdir(exist_ok=False,parents=True)
    for fn,items,keys in [('roster',plan,['label','suite','profile','disposition']),
            ('requests',rows,['label','task','seed','passed','excluded','reason']),
            ('clocks',clocks,['phase','group','metric']),('power',watts,['label','samples','loaded','proof']),
            ('brackets',checks,['before','candidate','after','task','adjacent','eligible']),
            ('paired',pairs,['before','candidate','after','task','adjacent']),
            ('programs',programs,['label','task','seed','verdict','matches','examples']),
            ('failures',failures,['label','level','reason'])]:
        write_csv(out/(fn+'.csv'),items,keys)
    (out/'report.json').write_text(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    return report
