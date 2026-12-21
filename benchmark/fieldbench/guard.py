"""Conservative machine-wide macOS guardrails. No process names or paths are logged."""
import os
import plistlib
import re
import subprocess
import time

GIB = 1 << 30
# Below recommendedMaxWorkingSetSize measured by device.m on this M1 Max.
METAL_CAP = 48 * GIB
HOST_RESERVE = 6 * GIB


def output(*command):
    return subprocess.check_output(command, timeout=6, text=True)


def active_connections(ports):
    if any(type(p) is not int or not 1<=p<=65535 for p in ports):
        raise ValueError('bad_guard_port')
    if not ports:
        return False
    probe = subprocess.run(['/usr/sbin/lsof', '-nP', '-t', '-a', '-sTCP:ESTABLISHED',
                            '-iTCP:' + ','.join(map(str, ports))], capture_output=True, timeout=3)
    if probe.returncode not in (0, 1) or probe.stderr:
        raise RuntimeError('Unable to inspect competing traffic')
    return bool(probe.stdout)


def battery_percent(text):
    # The AC indicator can remain set while GPU load drains an undersized supply.
    lines=[s for s in text.splitlines() if 'InternalBattery' in s]
    if not lines:
        return None
    m=re.search(r'\s(\d{1,3})%',lines[0])
    if len(lines)!=1 or not m or int(m[1])>100:
        raise ValueError('unreadable_battery')
    return int(m[1])


def snapshot(ports=()):
    raw = output('/usr/bin/vm_stat')
    pages = int(re.search(r'page size of (\d+)', raw)[1])
    stats = {k: int(v) for k, v in re.findall(r'^([^:\n]+):\s+(\d+)\.', raw, re.M)}
    wired = stats['Pages wired down'] * pages
    anon = stats['Anonymous pages'] * pages
    compressed = stats['Pages occupied by compressor'] * pages
    devices = plistlib.loads(subprocess.check_output(
        ['/usr/sbin/ioreg', '-r', '-c', 'IOAccelerator', '-d', '1', '-a'], timeout=6))
    if len(devices) != 1:
        raise RuntimeError('Need one visible Apple GPU')
    driver = devices[0]['PerformanceStatistics']
    gpu = driver['In use system memory']
    phys, pressure = map(int, output('/usr/sbin/sysctl', '-n', 'hw.memsize',
                                    'kern.memorystatus_vm_pressure_level').split())
    power = output('/usr/bin/pmset', '-g', 'live')
    profile = int(re.search(r'\bpowermode\s+(\d+)', power)[1])
    thermal = output('/usr/bin/pmset', '-g', 'therm')
    alerts = re.findall(r'(?:Thermal|Performance)_Warning_Level\s*=\s*(\d+)', thermal, re.I)
    limits = re.findall(r'CPU_(?:Speed|Scheduler)_Limit\s*=\s*(\d+)', thermal)
    competing = active_connections(ports)
    battery=output('/usr/bin/pmset', '-g', 'batt')
    return dict(at=round(time.time(), 3), physical=phys, pressure=pressure, ac='AC Power' in
                battery.splitlines()[0], battery_pct=battery_percent(battery), profile=profile,
                serious=any(int(a) for a in alerts) or any(int(v)<100 for v in limits),
                competing=competing, load=driver['Device Utilization %'], driver=gpu,
                wired=wired, anon=anon, compressed=compressed, swapouts=stats['Swapouts'],
                nonreclaim=max(gpu, wired) + anon + compressed)


def reject(s, initial, extra):
    if not s['ac'] or s['profile'] != initial['profile'] or s['serious']:
        return 'power_or_thermal'
    remaining=s.get('battery_pct')
    if (remaining is None and initial.get('battery_pct') is not None) or (remaining is not None and remaining<=15):
        return 'battery_reserve'
    if s['pressure'] != 1 or s['swapouts'] > initial['swapouts']:
        return 'memory_pressure_or_swapout'
    if s['nonreclaim'] + extra > s['physical'] - HOST_RESERVE:
        return 'host_reserve'
    if s['driver'] + extra > METAL_CAP:
        return 'driver_reserve'
    if s['competing'] or (extra and s['load'] > 20):
        return 'competing_load'
    return ''
