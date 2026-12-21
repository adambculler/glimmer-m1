"""One explicitly selected panel only. No retry, queue, installer or live server access."""
import argparse
from collections import defaultdict
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import time

import problems
import safety
from safety import CORE, Guarded
import acceptance
import codecheck
import compare
import filebench
import holdout
import longform
import reference
from results import load, samples
from study import warm, measure
from trial import digest, output_dir
from verify_assets import check_list

B='installed:base'
L='installed:low7'
Q='installed:low7ub256'
U='installed:ub256'
C='clean:low7ub256'
E='installed:edit7'
ORDER={
    'nfirst':('screen',(B,L,Q,L,B),420),
    'nsecond':('screen',(B,L,Q,L,B),420),
    'nbatch':('screen',(B,U,B),420),
    'nfull':('full',(C,),7200),
    'ngates':('all',(Q,C),720),
    'nseries':('series',(Q,),1990),
    'ntrace':('traces',(B,Q),960),
    'nledger':('holdout',(B,Q),960),
    'nsolve':('bounded',(B,Q),960),
    'nedit':('copy_audit',(B,E,B),680),
    'nreuse':('facts',(B,),900),
    'nread':('reading',(B,U,B),900),
    'nquickread':('single',(Q,),900),
}
HISTORY='162133799fb5fcfa7b3976865d8b6b9791d7549e321b162bf4025bf8f3f80716'


def labels():
    return [f'{key}-{i}-{name.replace(":","-")}' for key,(_,names,_) in ORDER.items()
            for i,name in enumerate(names,1)]


@lru_cache(maxsize=1)
def prior_index():
    # Historical grade transfer, NOT a second database run. No SQL from a response is executed.
    ledger=CORE/'runs/ledger.jsonl'
    if hashlib.sha256(ledger.read_bytes()).hexdigest()!=HISTORY:
        raise ValueError('history_changed')
    rows,_=samples(load(ledger))
    result={}
    for row in rows:
        if (row['task'] not in ('holdout_sql','sql') or row['excluded'] or row['looping']
                or row['finish']!='stop' or not row['answer_sha256']):
            continue
        k=(row['task_hash'],row['answer_sha256'])
        grade=row['passed']
        if k in result and result[k][0]!=grade:
            raise ValueError('ambiguous_previous_grade')
        if k not in result or row.get('answer_check'):
            result[k]=(grade,'matched_'+(row.get('answer_check') or ('pass' if grade else 'fail')))
    return result


def classify(index,task_hash,answer_hash):
    return index.get((task_hash,answer_hash),(False,'unseen_unverified'))


def safe_sql(server,mode):
    index=prior_index()
    warm(server)
    if mode=='holdout':
        order=[('holdout_sql',k,s,t,None) for k,s,t in holdout.suite()]
    elif mode=='copy_audit':
        order=list(filebench.suite())
    else:
        raise ValueError('no_query_suite')
    for task,key,seed,text,expected in order:
        row,reply,_=server.chat([dict(role='user',content=text)],3072 if mode=='holdout' else 1536,seed)
        if digest(reply)!=row['answer_sha256']:
            raise RuntimeError('response_fingerprint')
        if task=='copy_edit':
            ok=filebench.check(task,expected,reply)
            detail=dict(expected_sha256=digest(expected),stripped_sha256=digest(filebench.unfence(reply)),
                        raw_identical=reply==expected)
        else:
            ok,check=classify(index,row['task_hash'],row['answer_sha256'])
            detail=dict(answer_check=check)
        audit=mode=='copy_audit' and filebench.joint_only(task,ok,row)
        server.event('sample',task=task,subtask=key,suite=mode,grade=bool(ok and row['finish']=='stop'),
                     inspect_only=audit,**detail,**row)
        if row['looping'] and not audit:
            raise RuntimeError('repetition_guard')


def bounded(server,mode):
    warm(server)
    for key,seed,text in problems.questions():
        row,reply,calls=server.chat([dict(role='user',content=text)],2048,seed)
        detail=problems.check(key,reply)
        grade=detail['verdict']=='pass' and not calls and row['finish']=='stop' and not row['looping']
        server.event('sample',task='expression',subtask=key,suite=mode,grade=grade,
                     check=detail,unexpected_calls=bool(calls),**row)
        if row['looping']:
            raise RuntimeError('repetition_guard')


def another(durations,left):
    return len(durations)<20 and left>=max(120,1.35*max(durations,default=0))


def sustained(server,mode):
    warm(server)
    durations=[]
    origin=time.monotonic()
    server.series_end=origin+1800
    server.event('series_start',seconds=1800,maximum=20)
    while another(durations,server.series_end-time.monotonic()):
        start=time.monotonic()
        server.event('series_item',number=len(durations)+1,offset=start-origin)
        acceptance.throughput(server)
        durations.append(time.monotonic()-start)
        server.time_check()
    server.event('series_end',completed=len(durations),seconds=time.monotonic()-origin,
                 reason='count' if len(durations)==20 else 'remaining_time')
    server.series_end=None


METHODS={'screen':measure,'full':longform.measure_long,'all':acceptance.qualify,
         'series':sustained,'traces':codecheck.review,'holdout':safe_sql,'bounded':bounded,
         'copy_audit':safe_sql,'facts':reference.measure_guide,'reading':reference.measure_guide,
         'single':reference.measure_guide}


class Trial(Guarded):
    def event(self,event,**data):
        if event=='end' and data.get('status')=='ok' and self.label.startswith(('nfirst-','nsecond-','nbatch-')):
            if not safety.proved(self.series):
                super().event(event,**{**data,'status':'void','why':'load_test_insufficient'})
                raise RuntimeError('load_test_insufficient')
        super().event(event,**data)
        if event in ('gate','warmup') and data.get('looping'):
            raise RuntimeError('repetition_guard')


def confirmed_load(out):
    ledger=out/'ledger.jsonl'
    if not ledger.is_file():
        return False
    events=load(ledger)
    _,blocks=samples(events)
    grouped=defaultdict(list)
    for e in events:
        if e['event']=='pack':
            grouped[e['run']].append(e)
    return any(b['label'].startswith(('nfirst-','nsecond-','nbatch-')) and not b['excluded']
               and b['attempted']==6 and safety.proved(grouped[b['run']]) for b in blocks)


def admit(key,out):
    if key not in ORDER:
        raise ValueError('not_on_roster')
    paths=list((out/'configs').glob('*.json'))
    if any(p.stem.startswith(key+'-') for p in paths):
        raise RuntimeError('already_reserved')
    if len(paths)+len(ORDER[key][1])>36:
        raise RuntimeError('budget')
    if key not in ('nfirst','nsecond','nbatch') and not confirmed_load(out):
        raise RuntimeError('no_verified_load')


def start(key):
    required={'HF_HUB_OFFLINE':'1','HF_HUB_DISABLE_TELEMETRY':'1','DO_NOT_TRACK':'1','OTEL_SDK_DISABLED':'true'}
    if (not all(os.environ.get(k)==v for k,v in required.items()) or
            not all(os.getenv(k) for k in ('M1_ENGINE','M1_MODELS','M1_OUT','M1_GUARD_PORTS','M1_STOP_AT'))):
        raise RuntimeError('incomplete_isolation')
    if not Path(os.environ['M1_OUT']).is_absolute() or output_dir().is_relative_to(CORE.parent):
        raise ValueError('use_external_absolute_output')
    if Path(os.environ['M1_ENGINE']).name!='llama-server':
        raise ValueError('wrong_executable')
    out=output_dir()
    admit(key,out)
    suite,names,timeout=ORDER[key]
    if C in names and not os.getenv('M1_BUILDS'):
        raise RuntimeError('missing_clean_root')
    os.environ.update(M1_LIMIT=str(timeout),M1_BRIEF='1')
    before=safety.preflight()
    if check_list(Path(os.environ['M1_MODELS']),(CORE/'weights.sha256').read_text().splitlines())!=3:
        raise RuntimeError('weight_pin_count')
    if suite in ('holdout','copy_audit'):
        prior_index()
    if safety.preflight()!=before:
        raise RuntimeError('protected_change')
    original=compare.Session
    try:
        compare.Session=Trial
        compare.execute(names,suite,key,method=METHODS[suite])
    finally:
        compare.Session=original
        if safety.listeners(tuple(before))!=before:
            raise RuntimeError('protected_change')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('panel',choices=list(ORDER))
    p.add_argument('--supervised',action='store_true',required=True)
    start(p.parse_args().panel)
