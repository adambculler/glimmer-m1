"""Six distinct, graded tasks. Keep apart from the short screen and copy workloads."""
import argparse
from collections import defaultdict
import random
import re
import sqlite3

from compare import execute
from study import warm
from workload import allow


INTRO=('Write one read-only SQLite query. The only table is journal(id INTEGER PRIMARY KEY, branch TEXT, '
       'category TEXT, cents INTEGER, posted INTEGER). All fields are non-NULL. IDs increase chronologically, '
       'amounts are signed, and posted is either 1 or 0. Posted means posted=1. ')
TASKS={
    'balance':('For every posted entry give the running balance of posted cents in its branch up to and including '
               'that id. Output id, branch, running balance. Sort by id ascending.'),
    'cancelled':('Using only posted entries, find branch/category pairs with a zero total that include both positive '
                 'and negative cents. Output branch, category, number of posted entries including zeros. Sort by '
                 'branch and category ascending.'),
    'latest':('Within each branch/category pair, find the last posted entry. Only keep pairs where that last '
              'posted amount is negative. Output branch, category, id, cents. Sort by branch and category ascending.'),
    'drawdown':('For each branch with posted entries, accumulate posted cents by id from a zero starting balance. '
                'Find the largest drop from a running peak to the current balance. Include zero in all peaks; '
                'a branch that never declines has a drop of zero. Output branch, largest drop as nonnegative '
                'integer cents. Sort by branch ascending.'),
    'unposted':('List branches with at least one entry but no posted entries whatsoever. Show branch, total '
                'number of entries, sum of their cents. Sort by branch ascending.'),
    'ties':('For every branch with posted entries, show every posted entry tied for the largest absolute '
            'amount in that branch, even if the maximum is zero. Output branch, id, signed cents. '
            'Sort by branch then id, both ascending.'),
}


def suite():
    return [(key,7410+i,INTRO+text+' Return only SQL, no explanation.') for i,(key,text) in enumerate(TASKS.items())]


def cases():
    fixed=[(4,'A','A',-90,1),(5,'A','A',90,1),(9,'B','C',0,1),(12,'A','A',0,1),
           (14,'A','B',-3,1),(18,'A','B',810,0),(21,'C','B',-30,1),(25,'C','A',-30,1),
           (27,'D','A',12,1),(29,'E','B',0,0),(33,'E','A',-5,0),(34,'F','X',11,0)]
    yield fixed
    yield []
    for seed in (19,128,3902):
        rng=random.Random(seed)
        rows=[(100+3*i,rng.choice('ABCD'),rng.choice('ABCD'),rng.randint(-9,9),rng.choice((0,1,1)))
              for i in range(60)] + fixed
        rng.shuffle(rows)
        yield rows


def expected(task,entries):
    eligible=[r for r in sorted(entries) if r[-1]]
    balances=defaultdict(int)
    peaks=defaultdict(int)
    drops=defaultdict(int)
    running=[]
    branches=defaultdict(list)
    pairs=defaultdict(list)
    for i,b,c,v,p in sorted(entries):
        branches[b].append((v,p))
        if p:
            balances[b]+=v
            peaks[b]=max(peaks[b],balances[b])
            drops[b]=max(drops[b],peaks[b]-balances[b])
            running.append((i,b,balances[b]))
            pairs[b,c].append((i,v))
    if task=='balance':
        return running
    if task=='cancelled':
        return sorted((b,c,len(v)) for (b,c),v in pairs.items()
                      if sum(s for i,s in v)==0 and any(s!=0 for i,s in v))
    if task=='latest':
        return sorted((b,c,*v[-1]) for (b,c),v in pairs.items() if v[-1][1]<0)
    if task=='drawdown':
        return sorted(drops.items())
    if task=='unposted':
        return sorted((b,len(v),sum(s for s,p in v)) for b,v in branches.items() if not any(p for s,p in v))
    if task=='ties':
        maximum={b:max(abs(s) for s,p in v if p) for b,v in branches.items() if b in balances}
        return sorted((b,i,v) for i,b,c,v,p in eligible if abs(v)==maximum[b])
    raise ValueError('unknown_task')


def allowed(action,a,b,db,source):
    if action==sqlite3.SQLITE_FUNCTION and (b or '').lower() in ('min','max','abs','count','coalesce','ifnull','first_value','last_value'):
        return sqlite3.SQLITE_OK
    return allow(action,a,b,db,source)


def verify(task,text):
    return diagnose(task,text)=='passed'


def diagnose(task,text):
    if task not in TASKS:
        raise ValueError('unknown_task')
    code=text.strip()
    block=re.fullmatch(r'```(?:sql|sqlite)?\s*\n(.*)\n```',code,re.S|re.I)
    if block:
        code=block[1].strip()
    if len(code)>5000 or not re.match(r'^(WITH|SELECT)\b',code,re.I):
        return 'format'
    for fixture,entries in enumerate(cases(),1):
        answer=expected(task,entries)
        db=sqlite3.connect(':memory:')
        try:
            db.execute('PRAGMA temp_store=MEMORY')
            db.execute('CREATE TABLE journal(id INTEGER PRIMARY KEY,branch TEXT,category TEXT,cents INTEGER,posted INTEGER)')
            db.executemany('INSERT INTO journal VALUES(?,?,?,?,?)',entries)
            db.execute('PRAGMA query_only=ON')
            db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED,0)
            db.setlimit(sqlite3.SQLITE_LIMIT_VDBE_OP,20000)
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,32768)
            db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN,64)
            db.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT,4)
            db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH,100)
            denied=False
            def authorize(*args):
                nonlocal denied
                answer=allowed(*args)
                if answer!=sqlite3.SQLITE_OK:
                    denied=True
                return answer
            db.set_authorizer(authorize)
            ticks=iter(range(250))
            db.set_progress_handler(lambda: 0 if next(ticks,None) is not None else 1,1000)
            if db.execute(code).fetchmany(len(answer)+1)!=answer:
                return 'fixture_'+str(fixture)
        except sqlite3.Error as err:
            if denied:
                return 'denied'
            if getattr(err,'sqlite_errorcode',None)==sqlite3.SQLITE_INTERRUPT:
                return 'work_budget'
            return 'sqlite'
        except (MemoryError,ValueError):
            return 'limit'
        finally:
            db.close()
    return 'passed'


def challenge(server,mode):
    warm(server)
    for key,seed,text in suite():
        row,reply,_=server.chat([dict(role='user',content=text)],3072,seed)
        result=diagnose(key,reply) if row['finish']=='stop' and not row['looping'] else 'finish_or_loop'
        valid=result=='passed'
        server.event('sample',task='holdout_sql',suite=mode,subtask=key,answer_check=result,grade=valid,**row)
        if row['looping']:
            raise RuntimeError('repetition_guard')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('order',nargs='+')
    p.add_argument('--tag',required=True)
    args=p.parse_args()
    execute(args.order,'holdout',args.tag,method=challenge)
