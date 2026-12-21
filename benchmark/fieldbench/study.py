"""Run an explicitly named sequence of experiments, once, in the foreground."""
import argparse
from dataclasses import asdict
import json
import time

from panel import cases, grade
from trial import Config, Session, output_dir, valid_tag


def variant(code):
    named = {'base':{},'plain':{'drafts':0},'low7':{'effort':'low'},'edit7':{'ngram':True},
             'edit0':{'ngram':True,'drafts':0},'narrow':{'context':16384},
             'text7':{'vision':False},'q8':{'kv':'q8_0'},'q4':{'kv':'q4_0'},
             'low7ub256':{'effort':'low','ubatch':256},
             'ub128':{'ubatch':128},'ub256':{'ubatch':256},
             'ub1024':{'ubatch':1024},'ub2048':{'ubatch':2048},
             'four':{'threads':4},'eight':{'threads':8}}
    variants={'':{},'edit':{'ngram':True},'low':{'effort':'low'},'small':{'context':16384},
              'q8':{'kv':'q8_0'},'q4':{'kv':'q4_0'},'ub128':{'ubatch':128},'ub256':{'ubatch':256},
              'ub1024':{'ubatch':1024},'ub2048':{'ubatch':2048}}
    for depth in range(1,16):
        named[f'd{depth}']={'drafts':depth}
        for suffix,change in variants.items():
            named[f'p{depth}{suffix}']={'drafts':depth,'probabilistic':True,**change}
    if code not in named:
        raise ValueError('unknown_variant')
    return Config(**named[code])


def warm(server):
    row, text, _ = server.chat([dict(role='user',content='Return the lowercase word cobalt only.')],256,101)
    ok = grade('warmup',text) and row['finish']=='stop'
    server.event('warmup',grade=ok,**row)
    if not ok:
        raise RuntimeError('failed_warmup')


def output_cap(task):
    return 1536 if task in ('sql','edit') else 512


def measure(server, suite):
    warm(server)
    for task,seed,text in cases(suite):
        row, answer, _ = server.chat([dict(role='user',content=text)],output_cap(task),seed)
        score = grade(task,answer)
        server.event('sample',task=task,suite=suite,grade=score,**row)
        if row['looping']:
            raise RuntimeError('repetition_guard')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite',choices=['screen','coding','edits','mixed','practical'])
    parser.add_argument('order',nargs='+')
    parser.add_argument('--tag',default='trial')
    args=parser.parse_args()
    configs=[(code,variant(code)) for code in args.order]
    if len(configs)>9:
        parser.error('Review results between batches of up to nine blocks.')
    if not valid_tag(args.tag):
        parser.error('Invalid experiment tag.')
    out = output_dir()
    (out/'configs').mkdir(exist_ok=True,parents=True)
    for i,(code,cfg) in enumerate(configs):
        label=f'{args.tag}-{i+1}-{code}'
        config_path = out/'configs'/(label+'.json')
        with config_path.open('x') as f:
            json.dump(asdict(cfg),f,sort_keys=True,indent=2)
        with Session(cfg,label) as server:
            measure(server,args.suite)
        if i+1<len(configs):
            # IOAccelerator reports the previous time slice for a short time after drain.
            time.sleep(3)


if __name__=='__main__':
    main()
