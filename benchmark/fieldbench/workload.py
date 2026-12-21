"""A fresh SQL coding request with synthetic journals, no external data or file access."""
from collections import defaultdict
import random
import re
import sqlite3

SQL = '''Write a single read-only SQLite query against journal(branch TEXT, category TEXT, cents INTEGER, posted INTEGER). Exclude rows where posted is not 1. For each branch, find the two categories with greatest total cents, including negative totals. Break ties by category ascending; never return more than two per branch. Include branches with a single eligible category. Return exactly branch, category, total, ordered first by branch ascending and within each branch by total descending then category ascending. Use a window function. Output only SQL; no explanation.'''


def fixtures():
    yield [('A', 'sales',10,1), ('A','service',10,1), ('A','a',5,1), ('A','a',5,1),
           ('A','d',100,0), ('B','only',-50,1), ('Z','hidden',8,0)]
    for seed in (13,25,231):
        gen = random.Random(seed)
        yield [(gen.choice('ABCDE'),gen.choice('abcdefg'),gen.randint(-30,40),
                gen.choice([0,1,1,1])) for _ in range(160)]


def expected(records):
    totals = defaultdict(int)
    for branch, category, cents, posted in records:
        if posted == 1:
            totals[branch,category] += cents
    result = []
    for branch in sorted({b for b,c in totals}):
        lines = [(b,c,s) for (b,c),s in totals.items() if b == branch]
        result.extend(sorted(lines,key=lambda x:(-x[2], x[1]))[:2])
    return result


def allow(action, a, b, db, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and db == 'main' and a == 'journal':
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and (b or '').lower() in ('row_number','sum','rank','dense_rank'):
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def check_query(text):
    code=text.strip()
    block = re.fullmatch(r'```(?:sql|sqlite)?\s*\n(.*)\n```',code,re.S|re.I)
    if block:
        code=block[1].strip()
    if (not re.match(r'^(WITH|SELECT)\b',code,re.I) or len(code)>5000 or
            not re.search(r'\bover\s*\(',code,re.I)):
        return False
    for records in fixtures():
        db=sqlite3.connect(':memory:')
        try:
            db.execute('PRAGMA temp_store=MEMORY')
            db.execute('CREATE TABLE journal(branch TEXT,category TEXT,cents INTEGER,posted INTEGER)')
            db.executemany('INSERT INTO journal VALUES(?,?,?,?)',records)
            db.execute('PRAGMA query_only=ON')
            db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED,0)
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,32768)
            db.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT,4)
            db.setlimit(sqlite3.SQLITE_LIMIT_VDBE_OP,20000)
            db.set_authorizer(allow)
            ticks=iter(range(250))
            db.set_progress_handler(lambda: 0 if next(ticks,None) is not None else 1,1000)
            if db.execute(code).fetchmany(12) != expected(records):
                return False
        except (sqlite3.Error,MemoryError,ValueError):
            return False
        finally:
            db.close()
    return True
