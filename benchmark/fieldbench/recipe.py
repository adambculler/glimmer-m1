"""Offline recipe inventory, grouped by actual runtime and normalized arguments.

The normalized port 50000 and WEIGHTS are placeholders, never launch suggestions.
This script does not start processes. A complete checklist is not release approval.
"""
import argparse
from collections import defaultdict
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

from results import load, samples
from trial import Config, MODEL


def inventory(events,rows,blocks):
    starts={r['run']:r for r in events if r['event']=='start'}
    ready={r['run']:r for r in events if r['event']=='ready'}
    gates=defaultdict(list)
    for row in rows:
        if row['event']=='gate':
            gates[row['run']].append(row)
    recipes={}
    for block in blocks:
        if block['excluded'] or block['status']!='ok' or not block['stopped']:
            continue
        run=block['run']
        start=starts[run]
        engine=start['engine']
        if not engine.startswith('llama.cpp-'):
            continue
        cfg=Config(**start['config'])
        argv=cfg.command('llama-server','WEIGHTS',50000)
        if argv!=start['normalized']:
            raise ValueError('launch mismatch: '+block['label'])
        data=json.dumps(argv,separators=(',',':'),ensure_ascii=True).encode('ascii')
        fingerprint=hashlib.sha256(data).hexdigest()
        names=['load','chat','reason','tool_request','tool_reply','speed',
               'needle_half','needle_gate','needle_full']
        if cfg.vision:
            names.append('vision')
        if (engine,fingerprint) not in recipes:
            recipes[engine,fingerprint]=dict(engine=engine,config=asdict(cfg),
                normalized=argv,argv_sha256=fingerprint,blocks=[],
                checks={name:dict(attempts=0,passed=0) for name in names})
        entry=recipes[engine,fingerprint]
        entry['blocks'].append(block['label'])
        result=ready[run]
        loadcheck=entry['checks']['load']
        loadcheck['attempts']+=1
        loadcheck['passed']+=int(result['only_loopback'] and result['model']==MODEL and result['context']==cfg.context)
        for row in gates[run]:
            task=row['task']
            passed=bool(row['passed'] and not row['excluded'])
            if task=='speed':
                passed=passed and row['limit'] is None and (row['tps30'] or 0)>=21.5
            item=entry['checks'][task]
            item['attempts']+=1
            item['passed']+=int(passed)
    for entry in recipes.values():
        entry['all_checks_observed_and_passed']=all(0<c['attempts']==c['passed'] for c in entry['checks'].values())
    return list(recipes.values())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger',type=Path,default=Path('runs/ledger.jsonl'))
    parser.add_argument('--out',type=Path,default=Path('tables'))
    args=parser.parse_args()
    raw=load(args.ledger)
    records=inventory(raw,*samples(raw))
    args.out.mkdir(exist_ok=True,parents=True)
    (args.out/'recipes.json').write_text(json.dumps(records,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print(len(records),'llama.cpp recipes. Inspect excluded blocks and failed requests separately.')
