"""Explicitly chosen engines. No network downloads, credentials, daemon or fallback."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import time
from metal_runner import MetaConfig, MetalSession
from study import measure, variant
from trial import ROOT, Session, output_dir, valid_tag


def choose(name):
    engine,code=name.split(':')
    if engine in ('installed','b13547','b13550','stock','wide','clean','shape2'):
        return Session,variant(code)
    if engine!='meta':
        raise ValueError('unexpected_engine')
    options={'base':{}, 'plain':{'drafts':0},'q4':{'kv':'q4_gs32_zpf16'},
             'short':{'context':131072}, 'low7':{'effort':'low'}, 'narrow':{'context':16384},
             'noha':{'helion_attention':False},'nolinear':{'optimized_linears':False}}
    for d in (3,5,7,11,15):
        options[f'd{d}']={'drafts':d}
    if code not in options:
        raise ValueError('unexpected_meta_setting')
    return MetalSession,MetaConfig(**options[code])


def execute(names, suite, tag, method=measure):
    if not valid_tag(tag) or not 1<=len(names)<=9:
        raise ValueError('invalid_batch')
    configs=[(name,*choose(name)) for name in names]
    home=Path(os.environ.get('M1_BUILDS',ROOT.parent/'engines')).resolve()
    folders={'installed':(os.getenv('M1_ENGINE'),os.getenv('M1_MODELS')),
             'meta':(home/'meta-rc7/bin/muse-inference',home/'metal-int4-text-vision')}
    for key in ('stock','wide','clean','shape2'):
        folders[key]=(home/f'metal-{key}/llama-server',os.getenv('M1_MODELS'))
    for v in ('b13547','b13550'):
        folders[v]=(home/f'llama-{v}/llama-server',os.getenv('M1_MODELS'))
    out=output_dir()
    (out/'configs').mkdir(exist_ok=True,parents=True)
    for i,(name,cls,cfg) in enumerate(configs):
        key=name.split(':')[0]
        engine,model_dir=folders[key]
        if not engine or not model_dir or not Path(engine).is_file() or not Path(model_dir).is_dir():
            raise RuntimeError('missing_local_install')
        if key in ('stock','wide','clean','shape2') and not (Path(engine).parent/'metal-build.json').is_file():
            raise ValueError('missing_backend_manifest')
        label=f'{tag}-{i+1}-{name.replace(":","-")}'
        with (out/'configs'/(label+'.json')).open('x') as f:
            json.dump(dict(engine=key,config=asdict(cfg),suite=suite),f,indent=2,sort_keys=True)
        saved={k:os.getenv(k) for k in ('M1_ENGINE','M1_MODELS')}
        try:
            os.environ.update(M1_ENGINE=str(engine),M1_MODELS=str(model_dir))
            with cls(cfg,label) as server:
                method(server,suite)
        finally:
            for k,value in saved.items():
                if value is not None:
                    os.environ[k]=value
                else:
                    os.environ.pop(k,None)
        if i+1<len(configs):
            time.sleep(3)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite',choices=['screen','practical','mixed','edits','coding'])
    parser.add_argument('order',nargs='+')
    parser.add_argument('--tag',required=True)
    args=parser.parse_args()
    execute(args.order,args.suite,args.tag)
