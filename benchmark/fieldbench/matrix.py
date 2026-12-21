"""Check exact Metal backend identity, Q4_K numerics and isolated operator speed."""
import argparse
import fcntl
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import threading
from build_metal import verify, LIB
from trial import Session,Config
from guard import GIB


def compile_probe(source,runtime,exe):
    verify(source)
    subprocess.run(['clang++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-I'+str(source/'ggml/include'),
                    str(Path(__file__).with_name('matrix.cpp')),'-L'+str(runtime),'-Wl,-rpath,'+str(runtime),
                    '-lggml-metal','-lggml-base','-framework','Foundation','-o',str(exe)],check=True)


def eligible(control,results):
    if not results or len(control)!=len(results):
        return False
    for before,after in zip(control,results):
        if before['shape']!=after['shape'] or before['output_id']!=after['output_id']:
            return False
        for r in (before,after):
            if not r['identity'] or not r['finite'] or not 0<=r['max_error']<=.002 or not 0<=r['rms_fraction']<=.001:
                return False
            if len(r['ms'])<7 or not all(math.isfinite(v) and v>0 for v in r['ms']):
                return False
    return True


def decode(data):
    stream=BytesIO(data)
    results=[]
    while header:=stream.readline():
        r=json.loads(header)
        _,rows,batch=r['shape']
        n=rows*batch*4
        payload=stream.read(n)
        if len(payload)!=n:
            raise ValueError('truncated_probe')
        r.update(output_id=hashlib.sha256(payload).hexdigest(),median_ms=statistics.median(r['ms']))
        results.append(r)
    if len(results)!=12:
        raise ValueError('missing_shape')
    return results


def measure(source,folder,index,out,build=compile_probe,unpack=decode):
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'probe'
        build(source,folder,exe)
        s=Session(Config(),'operator-'+str(index))
        s.out=out
        s.check(3*GIB)
        s.process=subprocess.Popen([str(exe),str(folder/LIB)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=s.env())
        s.thread=threading.Thread(target=s.watch,daemon=True)
        s.traffic=threading.Thread(target=s.watch_connections,daemon=True)
        s.thread.start()
        s.traffic.start()
        try:
            raw,err=s.process.communicate(timeout=180)
            if s.abort:
                raise RuntimeError(s.abort)
            if s.process.returncode:
                errors=[l[:180] for l in err.decode(errors='replace').splitlines()
                        if ('error:' in l or 'operator_check_failed' in l) and '/' not in l]
                raise RuntimeError('operator_exit_'+str(s.process.returncode),errors[:5])
            s.check()
            return unpack(raw)
        finally:
            s.done.set()
            s.thread.join(timeout=8)
            s.traffic.join(timeout=8)
            if s.process.poll() is None:
                s.process.terminate()
                s.process.wait(timeout=10)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('libraries',nargs='+',type=Path)
    cmd=parser.parse_args()
    out=cmd.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    with (Path.home()/'.m1-fieldbench.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        baseline=None
        for i,path in enumerate(cmd.libraries):
            if i:
                threading.Event().wait(3)
            path=path.resolve()
            data=measure(cmd.source.resolve(),path,i,out)
            if baseline is None:
                baseline=data
            result=dict(index=i,sha256=hashlib.sha256((path/LIB).read_bytes()).hexdigest(),
                        exact=eligible(baseline,data),results=data)
            (out/(str(i)+'.json')).write_text(json.dumps(result,indent=2)+'\n')
            print(i,result['exact'],[(x['shape'],round(x['median_ms'],4)) for x in data[-6:]],flush=True)
            if not result['exact']:
                raise RuntimeError('operator_gate_failed')


if __name__=='__main__':
    main()
