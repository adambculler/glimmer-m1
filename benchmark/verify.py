"""Single offline entry point. Python 3.12 with SQLite; no model or service required."""
from contextlib import contextmanager
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
from statistics import median
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
REQUIRED={'verify.py','test_verify.py','fieldbench/SHA256SUMS','fieldbench/runs/ledger.jsonl',
          'request_audit.py','test_request_audit.py','summarize.py','test_summarize.py',
          'records/confirmation.jsonl','records/reservations.json','records/admission.json',
          'qualification/FROZEN.sha256','qualification/tables.py','confirmation/report.json'}


def need(value,why):
    if not value:
        raise ValueError(why)


def seal(root,required=()):
    manifest=root/'SHA256SUMS'
    need(manifest.is_file() and not manifest.is_symlink(),'missing checksum list')
    names=set()
    for line in manifest.read_text('ascii').splitlines():
        entry=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9][A-Za-z0-9._+-]*(?:/[A-Za-z0-9][A-Za-z0-9._+-]*)*)',line)
        need(entry and entry[2] not in names,'unsafe or duplicate entry')
        name=entry[2]
        names.add(name)
        p=root/name
        need(p.resolve()==p and p.is_file() and p.stat().st_nlink==1,'missing file or link')
        with p.open('rb') as f:
            need(hashlib.file_digest(f,'sha256').hexdigest()==entry[1],'checksum mismatch: '+name)
    need(bool(names) and set(required)<=names and len({n.casefold() for n in names})==len(names),'invalid manifest')
    seen=set()
    for p in root.rglob('*'):
        need(not p.is_symlink() and not p.name.startswith('.'),'hidden entry or link: use a clean extraction')
        if p.is_dir():
            need(any(p.iterdir()),'unexpected empty directory')
            continue
        need(p.is_file(),'unexpected special file')
        seen.add(p.relative_to(root).as_posix())
    need(seen==names|{'SHA256SUMS'},'unlisted files: use a clean extraction and the -B option')
    return len(names)


def admission(rows):
    flags={'may_start','established','normal_pressure','thermal_warning','ac'}
    numbers={'listeners','gpu_pct','driver_gib','host_gib','adapter_w','charge','pack_ma','instant_ma',
             'input_mw','input_mv','input_ma'}
    reasons={'','competing_load','power_or_thermal','battery_reserve','memory_pressure_or_swapout',
             'host_reserve','driver_reserve','initial_charge','power_unreliable','magnetic_supply_or_reserve'}
    for row in rows:
        need(set(row)==flags|numbers|{'stop'},'unexpected receipt field')
        need(all(type(row[k]) is bool for k in flags) and row['stop'] in reasons,'admission flag')
        need(all(type(row[k]) in (int,float) and math.isfinite(row[k]) for k in numbers),'admission number')
        need(0<=row['charge']<=100 and row['listeners']>=1,'admission range')
        need(row['may_start']==(not row['stop']),'admission result')
        if row['established'] or not row['ac'] or row['thermal_warning'] or not row['normal_pressure']:
            need(not row['may_start'],'unsafe admission')
    return len(rows)


def trace_breakdown(rows,phase='original'):
    """Matched comparisons within one phase. Never pool the two sets of controls."""
    choices={
        'original':('reviewset-1-installed-base','reviewset-3-installed-low7ub256','reviewset-5-installed-base'),
        'confirmation':('ntrace-1-installed-base','ntrace-2-installed-low7ub256'),
    }
    need(phase in choices,'unknown phase')
    labels=choices[phase]
    matched={}
    for row in rows:
        if row['label'] not in labels:
            continue
        key=int(row['seed']),row['label']
        need(key not in matched and key[0] in range(8301,8307),'duplicate or unexpected trace')
        need(row['task']=='code_review' and not row['excluded'] and row['finish']=='stop'
             and row['passed']==row['answer_exact']=='True' and row['cached']=='0','ineligible trace')
        matched[key]=row
    need(len(matched)==6*len(labels),'missing trace')
    result=[]
    for seed in range(8301,8307):
        group=[matched[seed,label] for label in labels]
        for field in ('subtask','task_hash','prompt_tokens','answer_sha256'):
            need(group[0][field] and len({r[field] for r in group})==1,'unmatched trace: '+field)
        pair={'case':group[0]['subtask'],'seed':seed}
        for field in ('elapsed','server_tps','generated'):
            values=[float(r[field]) for r in group]
            need(all(math.isfinite(v) and v>0 for v in values),'invalid trace metric')
            pair[field]=(median(values[::2]),values[1])
        result.append(pair)
    return result


def draft_view(rows):
    """Compare the historical seven/off/seven bracket at identical effort, not with quick."""
    names=('onoff-1-installed-base','onoff-2-installed-plain','onoff-3-installed-base')
    subset=[r for r in rows if r['label'] in names]
    by_key={(r['label'],int(r['seed'])):r for r in subset}
    need(len(by_key)==len(subset)==18,'unexpected drafting rows')
    view={}
    for task,seeds in [('code',(1701,1711,1721)),('document',(1702,1712,1722))]:
        for seed in seeds:
            need(all((name,seed) in by_key for name in names),'missing drafting control')
            triplet=[by_key[name,seed] for name in names]
            for i,row in enumerate(triplet):
                need(row['task']==task and row['passed']=='True' and not row['excluded'] and
                     row['finish']=='stop' and row['cached']=='0' and row['looping']=='False','ineligible drafting row')
                drafted,accepted=int(row['drafted']),int(row['accepted'])
                need((drafted==accepted==0) if i==1 else (drafted>=accepted>0),'drafting status')
            for key in ('task_hash','input_hash','answer_sha256','prompt_tokens','generated','retoken_answer','retoken_reason'):
                need(triplet[0][key] and len({r[key] for r in triplet})==1,'draft comparison mismatch: '+key)
        view[task]={}
        for field in ('elapsed','server_tps','generated'):
            sets=[[float(by_key[name,s][field]) for s in seeds] for name in names]
            need(all(math.isfinite(x) and x>0 for group in sets for x in group),'invalid drafting metric')
            view[task][field]=tuple(median(group) for group in sets)
    return view


def series_view(events,summary):
    """Check the published single-seed comparison, not a pass rule for other runs."""
    need(summary and summary['complete'] and summary['reason']=='count','no complete series')
    data=[e for e in events if e['label']=='nseries-1-installed-low7ub256']
    keys=[e for e in data if e['event'] in ('series_start','series_item','gate','series_end')]
    n=summary['n']
    need(n==20 and [e['event'] for e in keys]==['series_start']+['series_item','gate']*n+['series_end'],
         'series order')
    stop=keys[-1]['seconds']
    need(0<stop<=1800 and stop==summary['seconds'] and keys[-1]['completed']==n,'duration or count')
    gates=keys[2:-1:2]
    offsets=[e['offset'] for e in keys[1:-1:2]]
    need(offsets[0]>=0,'early request')
    for a,b,r in zip(offsets,offsets[1:]+[stop],gates):
        need(0<r['elapsed']<=b-a and r['finish']=='stop' and not r['looping'] and r['grade']
             and r['syntax_only'] and r['task']=='speed' and not r['cached'] and r['seed']==6241
             and r['limit'] is None and r['generated']>0,'overlapping or dissimilar request')
    fixed=('input_hash','prompt_tokens','answer_sha256','generated','retoken_answer',
           'retoken_reason','drafted','accepted')
    need(all(len({r[k] for r in gates})==1 for k in fixed),'changed workload')
    generated=sum(r['generated'] for r in gates)
    # Post-hoc context only: loaded pack readings between each item and its gate.
    packs=[]
    live=False
    for e in data:
        if e['event']=='series_item':
            packs.append([])
            live=True
        elif e['event']=='gate':
            live=False
        elif live and e['event']=='pack' and e['gpu']>=60:
            packs[-1].append(e)
    need(all(packs),'missing loaded readings')
    windows=[]
    for subset in (packs[:5],packs[-5:]):
        samples=[p for group in subset for p in group]
        windows.append(dict(loaded=len(samples),gpu=median(p['gpu'] for p in samples),
                            input_w=median(p['mw'] for p in samples)/1000))
    return dict(count=n,unique=len({r['answer_sha256'] for r in gates}),generated=generated,
                rate=generated/stop,unattributed_s=stop-sum(r['elapsed'] for r in gates),windows=windows)


def screen_view(rows,panel):
    """Display only. Never changes the two-sequence decision or supplies a missing arm."""
    need(panel in ('nfirst','nsecond'),'not a primary sequence')
    names=('base','low7','low7ub256','low7','base')
    order=(('code','1701'),('document','1702'),('code','1711'),
           ('document','1712'),('code','1721'),('document','1722'))
    expected=[(f'{panel}-{i}-installed-{profile}',task,seed)
              for i,profile in enumerate(names,1) for task,seed in order]
    data=[r for r in rows if r['label'].startswith(panel+'-')]
    if [(r['label'],r['task'],r['seed']) for r in data]!=expected:
        return []
    matches={}
    groups={}
    for r in data:
        if (r['excluded'] or r['passed']!='True' or r['looping']!='False' or
                r['cached']!='0' or r['finish']!='stop' or not r['task_hash']):
            return []
        if matches.setdefault(r['seed'],r['task_hash'])!=r['task_hash']:
            return []
        groups.setdefault((r['label'].rsplit('-',1)[1],r['task']),[]).append(r)
    result=[]
    for (profile,task),group in groups.items():
        entry=dict(profile=profile,task=task,n=len(group))
        for k in ('elapsed','server_tps','generated'):
            values=[float(r[k]) for r in group if r[k]]
            if len(values)!=len(group) or not all(math.isfinite(x) and x>0 for x in values):
                return []
            entry[k]=(min(values),median(values),max(values))
        result.append(entry)
    return result


def shared_minimum(total,distinct):
    """Lower bound for a joint warning if both individual channels passed. See LIMITATIONS.md."""
    need(0<=distinct<=total,'invalid segment counts')
    if 2*distinct<total+48+7:
        return 0  # The other channel might be too short for its own test.
    return max(0,(2*distinct-total-7)//2+1)


def edit_diagnostics(rows):
    """Audit the original diagnostic triplet only. Never read a generated response."""
    from filebench import suite
    from meter import repeated
    from trial import digest
    public={name:(text.split('\n\n',1)[1],target) for task,name,_,text,target in suite() if task=='copy_edit'}
    edits=[r for r in rows if r['task']=='copy_edit' and r['label'].startswith('jointcheck-')]
    hits=[]
    for row in edits:
        key=row['subtask']
        _,target=public[key]
        need(row['answer_sha256']==digest(target) and int(row['answer_chars'])==len(target)
             and row['grade']=='True' and row['finish']=='stop','not the exact public output')
        if row['looping']!='True':
            continue
        need(row['answer_repetition']==row['reason_repetition']=='False' and not repeated(target)
             and row['inspect_only']=='True' and row['passed']=='False','not a joint-only warning')
        pieces=re.findall(r'\w+|[^\s\w]',target)
        chunks=[tuple(pieces[i:i+8]) for i in range(len(pieces)-7)]
        distinct=len(set(chunks))
        hits.append(dict(case=key,distinct=distinct,lower_bound=shared_minimum(len(chunks),distinct)))
    # Mechanism check using two public files only. Not a proposed reconstruction of any model output.
    source,renamed=public['assets']
    control=not repeated(source) and not repeated(renamed) and repeated(source+'\n'+renamed)
    return dict(responses=len(edits),raw_matches=len(edits),joint_only=hits,
                excluded=sum(bool(r['excluded']) for r in edits),fixture_control=control,
                usable_passes=sum(r['passed']=='True' and not r['excluded'] for r in edits))


@contextmanager
def offline_fixtures():
    """Only the offline launcher test constructs a session; no actual port or run is needed."""
    import trial
    with TemporaryDirectory() as temp:
        options={k:v for k,v in os.environ.items() if k in ('TMPDIR','TEMP','TMP','LANG','LC_ALL','PATH')}
        options['M1_OUT']=str(Path(temp).resolve()/'unit-output')
        with patch.dict(os.environ,options,clear=True), patch.object(trial,'port_number',return_value=53000):
            yield


def tests():
    total=0
    loader=unittest.TestLoader()
    for folder in (ROOT/'fieldbench',ROOT/'qualification',ROOT):
        modules=sorted(p.stem for p in folder.glob('test_*.py'))
        need(modules,'missing tests')
        suite=loader.loadTestsFromNames(modules)
        result=unittest.TextTestRunner(verbosity=1).run(suite)
        need(result.wasSuccessful() and not result.skipped and result.testsRun>0,'test gate')
        total+=result.testsRun
    return total


def main():
    need(sys.version_info>=(3,12),'use Python 3.12 with SQLite')
    need(sys.dont_write_bytecode,'run python3 -I -S -B verify.py on a clean extraction')
    count=seal(ROOT,REQUIRED)
    print(f'All {count} files in the root manifest match. No extra files.',flush=True)
    sys.path[:0]=[str(ROOT/'qualification'),str(ROOT/'fieldbench'),str(ROOT)]
    import review
    import request_audit
    import tables
    import validate
    review.review()
    with (ROOT/'fieldbench/tables/samples.csv').open(newline='',encoding='utf-8') as f:
        samples=list(csv.DictReader(f))
    print('Discovery seven/off/seven: medians per process. Same visible answer digest and lengths per seed.')
    for task,fields in draft_view(samples).items():
        print(task,'; '.join(k+' = '+' / '.join(f'{x:.2f}' for x in group) for k,group in fields.items()))
    traces=trace_breakdown(samples)
    print('Discovery only: two medium/512 runs (median) vs one low/256 run per case. Not an isolated change.')
    print('Seed   Case          Seconds       Server tokens/s    Generated incl. reasoning')
    for row in traces:
        a,b=row['elapsed']; c,d=row['server_tps']; e,g=row['generated']
        print(f"{row['seed']}   {row['case']:<11}   {a:5.2f} {b:5.2f}    {c:5.2f} {d:5.2f}        {e:g} {g:g}")
    edits=edit_diagnostics(samples)
    print(f"Discovery edit diagnostic: {edits['raw_matches']} exact, {len(edits['joint_only'])} joint warnings, "
          f"{edits['excluded']} in excluded blocks (can overlap); {edits['usable_passes']} usable passes.")
    print('Minimum cross-channel 8-piece overlaps:',[r['lower_bound'] for r in edits['joint_only']],
          'Public-file mechanism check:',edits['fixture_control'])
    inputs=validate.frozen()
    print(f'{inputs} inputs match the distribution snapshot. See PROVENANCE.md for the offline example substitution.')
    records=ROOT/'records'
    events=tables.load(records/'confirmation.jsonl')
    reserved=json.loads((records/'reservations.json').read_text())
    receipts=admission(json.loads((records/'admission.json').read_text()))
    with TemporaryDirectory() as temp:
        out=Path(temp)/'derived'
        result=tables.render(events,reserved,out)
        review.compare(out,ROOT/'confirmation',tables.FILES)
    print(f"{len(tables.FILES)} confirmation files reproduced byte-for-byte. "
          f"{result['started']} lifetimes; {result['excluded']} excluded; {result['not_started']} not started.")
    print(f"{receipts} spot checks, not inferences. Longest linked exact prompt: {result['longest_exact']:,} tokens.")
    duration=series_view(events,result['series'])
    print(f"One-seed coding series: {duration['generated']} generated / {result['series']['seconds']:.3f} s "
          f"= {duration['rate']:.2f} tokens/s including reading and gaps. Syntax, not functionality.")
    print('First/last five, loaded readings only (observational):',duration['windows'])
    for name,source in [('Discovery',tables.load(ROOT/'fieldbench/runs/ledger.jsonl')),('Confirmation',events)]:
        inputs=request_audit.replay(source)
        print(f"{name} rebuilt request digests: {inputs['journal']} journals and {inputs['uncapped']} "
              'uncapped prompts. Nonexcluded inputs only; not tokenization or functional grades.')
        print(f'{name} three-question PEP 8 comparisons, payloads and literal answers:',
              request_audit.guide_check(source))
    with (ROOT/'confirmation/requests.csv').open(encoding='utf-8',newline='') as f:
        rows=list(csv.DictReader(f))
    print('Follow-up traces: one run per case per profile. Seconds, server tokens/s, generated.')
    for item in trace_breakdown(rows,'confirmation'):
        print(item['case'],*(f'{a:.2f} / {b:.2f}' for a,b in
              (item['elapsed'],item['server_tps'],item['generated'])))
    print('Descriptive only. Individual screens do not qualify the planned two-sequence result.')
    for panel in ('nfirst','nsecond'):
        view=screen_view(rows,panel)
        if not view:
            print(panel,'withheld: inspect the roster and failure ledger.')
        for item in view:
            print(panel,item['profile'],item['task'],'n =',item['n'],end='; ')
            for name in ('elapsed','server_tps','generated'):
                lo,mid,hi=item[name]
                print(f'{name} {mid:.2f} [{lo:.2f}, {hi:.2f}]',end='  ')
            print()
    if not result['started']:
        print('NO NEW INFERENCE. An empty ledger is not a benchmark pass.')
    with offline_fixtures():
        total=tests()
    need(seal(ROOT,REQUIRED)==count,'files changed during offline replay')
    print(f'{total} offline tests passed. This checks internal consistency, not performance replication or authorship.')


if __name__=='__main__':
    main()
