"""Take one anonymous admission sample. Never starts a process under test or waits for a port."""
import argparse
import json
import os
from pathlib import Path
import time
from safety import CORE, GIB, battery, issue, listeners, ports, reject, snapshot


def observe(protected):
    inventory=listeners(protected)
    s=snapshot(protected)
    pack=battery()
    why=reject(s,s,27*GIB) or issue([pack])
    if pack['pct']<60 or s['battery_pct'] is None or abs(s['battery_pct']-pack['pct'])>1:
        why=why or 'initial_charge'
    return dict(may_start=not why,stop=why,listeners=len(inventory),established=s['competing'],
                gpu_pct=s['load'],driver_gib=round(s['driver']/GIB,3),host_gib=round(s['nonreclaim']/GIB,3),
                normal_pressure=s['pressure']==1,thermal_warning=s['serious'],ac=pack['ac'],
                adapter_w=pack['watts'],charge=pack['pct'],pack_ma=pack['ma'],instant_ma=pack['instant_ma'],
                input_mw=pack['mw'],input_mv=pack['in_mv'],input_ma=pack['in_ma'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--record',type=Path,help='Optional new absolute JSON file outside this source tree')
    args=p.parse_args()
    result=observe(ports(os.environ['M1_GUARD_PORTS']))
    if args.record:
        if not args.record.is_absolute() or args.record.resolve().is_relative_to(CORE.parent):
            raise ValueError('external_file_required')
        with args.record.open('x',encoding='ascii') as f:
            json.dump(dict(at=int(time.time()),**result),f,sort_keys=True)
            f.write('\n')
    print(json.dumps(result,sort_keys=True))
