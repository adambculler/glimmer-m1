"""Small attention screen, head width 128, KV heads 2 and query heads 32. No weights."""
import argparse
from collections import defaultdict
import fcntl
import hashlib
import io
import json
import math
from pathlib import Path
from statistics import median
import subprocess
from build_metal import verify, LIB
from matrix import measure


def sample_ok(x):
    return (x['finite'] and x['checked']>=512 and 0<=x['rms']<=.003 and 0<=x['max_error']<=.002
            and len(x['times'])>=9 and all(0<t and math.isfinite(t) for t in x['times']))


def summarize(records):
    groups=defaultdict(list)
    for rec in records:
        groups[rec['kv'],rec['batch']].append(rec)
    rows=[]
    for (kv,batch),group in groups.items():
        base=[g for g in group if g['q']==g['ne']==0]
        if len(base)!=1 or not sample_ok(base[0]):
            raise ValueError('control_invalid')
        control=base[0]
        good=[g for g in group if sample_ok(g)]
        same=[g for g in good if g['output_id']==control['output_id']]
        def time(g):
            return median(g['times'])
        def pair(g):
            return [g['q'],g['ne']]
        best=min(good,key=time)
        exact=min(same,key=time)
        rows.append(dict(batch=batch,kv=kv,stock_ms=time(control),best_measured=pair(best),
                         best_ms=time(best),best_same_bits=pair(exact),best_same_ms=time(exact),
                         good=len(good),same=len(same)))
    return rows


def compile_probe(source,folder,exe):
    verify(source)
    subprocess.run(['clang++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-I'+str(source/'ggml/include'),
                    str(Path(__file__).with_name('attention.cpp')),'-L'+str(folder),'-Wl,-rpath,'+str(folder),
                    '-lggml-metal','-lggml-base','-framework','Foundation','-o',str(exe)],check=True)


def unpack(raw):
    src=io.BytesIO(raw)
    found=set()
    records=[]
    while header:=src.readline():
        rec=json.loads(header)
        key=(rec['kv'],rec['batch'],rec['q'],rec['ne'])
        if key in found:
            raise ValueError('duplicate_cell')
        found.add(key)
        n=rec['batch']*128*32*4
        data=src.read(n)
        if len(data)!=n:
            raise ValueError('truncated_output')
        rec['output_id']=hashlib.sha256(data).hexdigest()
        records.append(rec)
    expected={(k,b,q,n) for k in (2048,3072,8192,32768) for b in (4,8,12,16)
              for q in (0,1,2,4) for n in ((1,2,4) if q else (0,))}
    if found!=expected:
        raise ValueError('missing_or_extra_cells')
    return records


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for opt in ('source','runtime','out'):
        parser.add_argument('--'+opt,type=Path,required=True)
    cmd=parser.parse_args()
    path=cmd.runtime.resolve()
    out=cmd.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    with (Path.home()/'.m1-fieldbench.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        rows=measure(cmd.source.resolve(),path,0,out,compile_probe,unpack)
        info=dict(backend=hashlib.sha256((path/LIB).read_bytes()).hexdigest(),rows=rows)
        (out/'attention.json').write_text(json.dumps(info,indent=2)+'\n')
        brief=summarize(rows)
        (out/'summary.json').write_text(json.dumps(brief,indent=2)+'\n')
        print(len(brief),'shapes;',len(rows),'variant measurements;',sum(r['same'] for r in brief),'match stock bytes.')


if __name__=='__main__':
    main()
