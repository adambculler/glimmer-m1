"""Additive checks for a 140 W M1 Max laptop run. No service management."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import statistics
import subprocess
import sys
import threading
import time

CORE=Path(__file__).resolve().parents[1]/'fieldbench'
sys.path.insert(0,str(CORE))
from trial import Session, GIB, HOST
from guard import snapshot, reject, active_connections
from verify_assets import check_list

METAL='libggml-metal.1.3.0.dylib'
BUILD='llama.cpp-b13489-b4db4ebf8'
STOCK='ca98aa791176d6ff43e15aa8255bf67e49ec4007255d86518207759777874205'
INSTALLED='b0ca331afff81176bd9f72882ff55211d7ca6ce52982407672be22632d753ef6'


def integer(value,low,high):
    if type(value) is not int or not low<=value<=high:
        raise ValueError('unreliable_sensor')
    return value


def signed(n):
    integer(n,-30000,2**64-1)
    for size in (64,32):
        if 2**size-30000<=n<2**size:
            n-=2**size
    return integer(n,-30000,30000)


def numeric(b):
    try:
        t=b['PowerTelemetryData']
        if b['MaxCapacity']!=100 or not all(type(b[k]) is bool for k in
            ('ExternalConnected','IsCharging','AtCriticalLevel')):
            raise ValueError('bad_pack_state')
        return dict(pct=integer(b['CurrentCapacity'],0,100),ac=b['ExternalConnected'],
                    critical=b['AtCriticalLevel'],charging=b['IsCharging'],
                    ma=signed(b['Amperage']),instant_ma=signed(b['InstantAmperage']),
                    mv=integer(b['Voltage'],6000,20000),watts=integer(b['AdapterDetails']['Watts'],0,250),
                    mw=integer(t['SystemPowerIn'],0,200000),in_ma=integer(t['SystemCurrentIn'],0,7500),
                    in_mv=integer(t['SystemVoltageIn'],0,32000),ticks=integer(t['SystemPowerInAccumulatorCount'],0,2**63),
                    errors=integer(t['PowerTelemetryErrorCount'],0,2**63))
    except (TypeError,KeyError) as exc:
        raise ValueError('missing_pack_field') from exc


def swap_used(text):
    m=re.search(r'\bused\s*=\s*(\d+)(?:\.(\d{1,2}))?M\b',text)
    if not m:
        raise ValueError('unreadable_swap')
    return int(m[1])*100+int((m[2] or '').ljust(2,'0'))


def battery():
    data=plistlib.loads(subprocess.check_output(['/usr/sbin/ioreg','-r','-c','AppleSmartBattery','-d','1','-a'],timeout=4))
    if len(data)!=1:
        raise ValueError('pack_unavailable')
    state=numeric(data[0])
    state['swap']=swap_used(subprocess.check_output(['/usr/sbin/sysctl','-n','vm.swapusage'],text=True,timeout=4))
    return state


def issue(series):
    first,last=series[0],series[-1]
    if not last['ac'] or last['watts']!=140 or last['critical'] or last['pct']<50:
        return 'magnetic_supply_or_reserve'
    if last['swap']>first['swap']:
        return 'swap_growth'
    if (last['mw']<=0 or last['in_ma']<=0 or last['in_mv']<25000 or last['errors']!=first['errors']
        or last['ticks']<first['ticks']):
        return 'power_unreliable'
    if first['pct']-last['pct']>=2:
        return 'battery_trend'
    if len(series)==1:
        return ''
    recent=[]
    for p in reversed(series):
        recent.append(p)
        if last['age']-p['age']>=60:
            if last['ticks']<=p['ticks'] or len(recent)<10:
                return 'power_stale'
            for channel in ('ma','instant_ma'):
                values=[v[channel] for v in recent]
                if statistics.mean(values)<-200 and sum(x<0 for x in values)>=.75*len(values):
                    return 'sustained_discharge'
            break
    return ''


def proved(series):
    """Power admission for long tests needs measured demand, fresh sensors and reserve."""
    loaded=[p for p in series if p['gpu']>=60]
    if len(loaded)<20 or loaded[-1]['age']-loaded[0]['age']<60:
        return False
    return (all(not issue(series[:i+1]) for i in range(len(series)))
            and loaded[-1]['ticks']>loaded[0]['ticks'] and min(p['pct'] for p in series)>=60
            and series[-1]['pct']>=series[0]['pct']-1
            and statistics.median(p['mw'] for p in loaded)>20000
            and all(statistics.mean(p[k] for p in loaded)>=-200 for k in ('ma','instant_ma')))


def mapped(root,lines):
    seen=set()
    for line in lines:
        if not line.startswith('n/'):
            continue
        file=Path(line[1:]).resolve()
        if file.name=='llama-server' or file.name.startswith(('libggml','libllama','libmtmd')):
            if file.parent!=root.resolve():
                return False
            seen.add(file.name)
    return {'llama-server',METAL,'libllama-server-impl.dylib'}<=seen and not any(
        name.startswith('libggml-metal') and name!=METAL for name in seen)


def ports(text):
    values=tuple(int(x) for x in text.split(','))
    if len(values)!=len(set(values)) or not all(1<=p<=65535 for p in values):
        raise ValueError('invalid_protected_ports')
    return values


def owners(text,required):
    result={}
    pid=None
    for line in text.splitlines():
        if line.startswith('p'):
            pid=int(line[1:])
        if line.startswith('n'):
            m=re.fullmatch(r'n127\.0\.0\.1:(\d+)',line)
            if not m or not pid or int(m[1]) in result:
                raise ValueError('listener_identity')
            result[int(m[1])]=pid
    if set(result)!=set(required):
        raise ValueError('missing_protected_listener')
    return result


def listeners(required):
    cmd=['/usr/sbin/lsof','-nP','-a','-iTCP:'+','.join(map(str,required)),'-sTCP:LISTEN','-Fpn']
    return owners(subprocess.check_output(cmd,text=True,timeout=5),required)


def pins(root,clean):
    lines=(CORE/'evidence/runtime.sha256').read_text().splitlines()
    if clean:
        meta=json.loads((root/'metal-build.json').read_text())
        expected=json.loads((CORE/'evidence/backend-manifests.json').read_text())['clean']
        if meta!=expected or meta.get('sha256')!=STOCK:
            raise ValueError('unexpected_stock_build')
        lines=[line.replace(INSTALLED,STOCK) if line.endswith('  '+METAL) else line for line in lines]
    if check_list(root,lines)!=11:
        raise ValueError('runtime_count')
    if any(f.is_symlink() and f.resolve().parent!=root.resolve() for f in root.glob('*.dylib')):
        raise ValueError('outside_dependency')
    return STOCK if clean else INSTALLED


def preflight():
    protected=ports(os.environ['M1_GUARD_PORTS'])
    before=listeners(protected)
    snap=snapshot(protected)
    pack=battery()
    why=reject(snap,snap,27*GIB) or issue([pack])
    if why or snap['battery_pct'] is None or abs(snap['battery_pct']-pack['pct'])>1 or pack['pct']<60:
        raise RuntimeError(why or 'initial_charge')
    if active_connections(protected):
        raise RuntimeError('competing_load')
    if not int(os.environ['M1_STOP_AT'])>time.time()+int(os.environ['M1_LIMIT'])+30:
        raise RuntimeError('insufficient_time')
    return before


class Guarded(Session):
    def __init__(self,cfg,label):
        super().__init__(cfg,label)
        self.owners=preflight()
        self.sample_lock=threading.Lock()
        self.series=[]
        self.series_end=None
        self.clean='-clean-' in label
        if self.port in self.protected:
            raise RuntimeError('guard_port_collision')
        self.pin=pins(Path(self.command()[0]).parent,self.clean)

    def runtime_id(self):
        name=super().runtime_id()
        if name!=BUILD+('+stock-'+STOCK[:12] if self.clean else ''):
            raise ValueError('runtime_mismatch')
        return name

    def time_check(self):
        super().time_check()
        if self.series_end is not None and time.monotonic()>=self.series_end:
            raise RuntimeError('series_limit')

    def check(self,extra=0):
        with self.sample_lock:
            self.sample(extra)

    def sample(self,extra):
        super().check(extra)
        host=self.snapshots[-1]
        pack=battery()
        pack.update(age=round(time.monotonic()-self.started,3),gpu=host['load'])
        self.series.append(pack)
        self.event('pack',**pack)
        stop=issue(self.series)
        if stop:
            raise RuntimeError(stop)
        if host['battery_pct'] is None or abs(host['battery_pct']-pack['pct'])>1:
            raise RuntimeError('charge_inconsistent')
        if (extra or self.done.is_set()) and listeners(self.protected)!=self.owners:
            raise RuntimeError('listener_change')
        self.time_check()

    def verify_server(self):
        super().verify_server()
        root=Path(self.command()[0]).parent
        lines=subprocess.check_output(['/usr/sbin/lsof','-nP','-a','-p',str(self.process.pid),
                                       '-d','txt','-Fn'],text=True,timeout=8).splitlines()
        slots=self.request('/slots')
        if (not mapped(root,lines) or not self.listening() or len(slots)!=1 or
                slots[0].get('speculative') is not True or slots[0].get('n_ctx')!=262144):
            raise RuntimeError('unverified_private_service')
        if hashlib.sha256((root/METAL).read_bytes()).hexdigest()!=self.pin:
            raise RuntimeError('changed_backend')
        self.event('identity',sha256=self.pin,paths=True,one_slot=True,private=True)

    def prepare(self,payload):
        self.time_check()
        if self.abort or not self.listening():
            raise RuntimeError(self.abort or 'listener_lost')
        if (payload.get('reasoning_effort')!=self.cfg.effort or payload.get('temperature')!=1.0
                or payload.get('top_k')!=64 or payload.get('top_p')!=.95):
            raise ValueError('sampling_changed')
        self.event('request',effort=payload['reasoning_effort'],seed=payload['seed'],
                   cache=payload['cache_prompt'],limit=payload.get('max_tokens'))
        return super().prepare(payload)
