"""Trace six trusted, fixed Python examples. Only compare model answers as text."""
import argparse
from inspect import getsource

from compare import execute
from study import warm
from trial import digest


def reversals():
    pending=[]
    values=[315,70,315,-315,-55,-70,40,-40,-315,70,315,-80,55]
    for i,value in enumerate(values,1):
        for item in pending:
            if item[1]==-value:
                pending.remove(item)
                break
        else:
            pending.append((i,value))
    return f'{len(pending)}|{sum(v for _,v in pending)}|{sum(i for i,_ in pending)}'


def snapshot():
    entries={'A':[140,35],'B':[-30,-20]}
    total=lambda book:sum(sum(v) for v in book.values())
    before=total(entries)
    saved=entries.copy()
    entries['A'] += [11]
    entries['B'] = [25]
    return f'{before}|{total(entries)}|{total(saved)}'


def rounding():
    from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP
    amounts=[125,135,225,-125,-215,305,415,-305,55,85]
    tenths=[Decimal(a).scaleb(-1) for a in amounts]
    even=sum(int(a.to_integral_value(rounding=ROUND_HALF_EVEN)) for a in tenths)
    away=sum(int(a.to_integral_value(rounding=ROUND_HALF_UP)) for a in tenths)
    once=int(sum(tenths).to_integral_value(rounding=ROUND_HALF_EVEN))
    return f'{even}|{away}|{once}'


def cutoff():
    changes=[('R',2,11,70),('A',1,8,40),('S',1,9,-30),('R',1,6,20),('A',3,12,90),
             ('R',4,15,10),('S',2,10,None),('A',2,12,80),('R',3,13,None),('B',1,12,-15)]
    totals=[]
    for end in (10,12,13,15):
        book={}
        for key,version,day,cents in sorted(changes,key=lambda x:(x[2],x[1])):
            if day>end:
                break
            if cents is None:
                book.pop(key,None)
            else:
                book[key]=cents
        totals.append(str(sum(book.values())))
    return '|'.join(totals)


def segments():
    from itertools import groupby
    rows=list(zip('NNSWSSNWW',[30,-12,8,5,3,-11,8,-7,15]))
    def sums(seq):
        return [sum(n for _,n in group) for key,group in groupby(seq,key=lambda p:p[0])]
    runs=sums(rows)
    return f'{len(runs)}|{sum(map(abs,runs))}|{sum(map(abs,sums(sorted(rows))))}'


def fanout():
    postings=[('A',140),('B',25),('A',-20),('C',50),('D',-15)]
    labels=[('A',2),('A',3),('B',2),('D',7),('D',8),('D',9),('X',7)]
    joined=[]
    for key,amount in postings:
        found=[tag for account,tag in labels if account==key]
        joined.extend((amount,tag) for tag in found or [None])
    return f'{len(joined)}|{sum(v for v,_ in joined)}|{sum(v for _,v in postings)}'


def cases():
    # No generated text runs. The six functions are part of this source file.
    items=[]
    for seed,example in enumerate((reversals,snapshot,rounding,cutoff,segments,fanout),8301):
        name=example.__name__
        text=('Review this Python 3.12 test of a ledger utility. What exactly is printed? '
              'Return only the single output line, including its separators. No code fence or explanation.\n\n'
              +getsource(example)+'\nprint('+name+'())\n')
        items.append((name,seed,text,example()))
    return items


def exact(answer,key):
    return answer.strip()==key


def review(server,suite):
    warm(server)
    for name,seed,text,key in cases():
        row,answer,_=server.chat([dict(role='user',content=text)],2048,seed)
        correct=exact(answer,key)
        ok=correct and row['finish']=='stop' and not row['looping']
        server.event('sample',task='code_review',suite=suite,subtask=name,answer_exact=correct,
                     expected_sha256=digest(key),stripped_sha256=digest(answer.strip()),grade=ok,**row)
        if row['looping']:
            raise RuntimeError('repetition_guard')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('order',nargs='+')
    p.add_argument('--tag',required=True)
    args=p.parse_args()
    execute(args.order,'traces',args.tag,method=review)
