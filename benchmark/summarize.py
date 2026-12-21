"""Render tables from your own closed runs. No server, network, copying or publishing."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / 'qualification'), str(ROOT / 'fieldbench'), str(ROOT)]

import request_audit
import run
import tables
import validate
import verify


def require(ok, why):
    if not ok:
        raise ValueError(why)


def locations(source, dest):
    for p in (source, dest):
        require(p.is_absolute() and p.resolve() == p and not p.is_symlink(),
                'use absolute paths without links')
        require(not p.is_relative_to(ROOT) and not ROOT.is_relative_to(p),
                'keep the release and results separate')
    require(source.is_dir() and dest.parent.is_dir() and not dest.exists(),
            'use an existing run and a new table directory under an existing parent')
    require(not dest.is_relative_to(source), 'do not write into the run')


def regular(path):
    require(path.resolve() == path and path.is_file() and path.stat().st_nlink == 1,
            'expected an ordinary, unlinked file')


def read_run(source):
    configs = source / 'configs'
    require(configs.is_dir() and configs.resolve() == configs, 'missing or linked configs')
    roster = validate.roster()
    labels = set()
    for file in configs.iterdir():
        regular(file)
        require(file.suffix == '.json' and file.stem in roster, 'unknown reservation')
        suite, profile = roster[file.stem]
        expected = dict(engine=profile.split(':')[0], suite=suite,
                        config=asdict(run.compare.choose(profile)[1]))
        require(json.loads(file.read_bytes()) == expected, 'unexpected settings')
        labels.add(file.stem)
    require(labels, 'no reservations')
    log = source / 'ledger.jsonl'
    regular(log)
    events = tables.load(log)
    require(events and events[-1]['event'] == 'end', 'missing or unfinished ledger')
    return events, [name for name in roster if name in labels]


def summarize(source, dest):
    locations(source, dest)
    events, labels = read_run(source)
    request_audit.replay(events)
    return tables.render(events, labels, dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, help='your own private, closed M1_OUT directory')
    parser.add_argument('tables', type=Path, help='new, private directory outside the release and run')
    args = parser.parse_args()
    os.umask(0o077)
    verify.seal(ROOT, verify.REQUIRED)
    report = summarize(args.run, args.tables)
    print('Local measurements only. Inspect failed, excluded and missing rows separately.')
    for key in ('reserved', 'started', 'not_started', 'excluded', 'measured', 'passed'):
        print(key, report[key])
    print('Do not share private results without a separate review.')


if __name__ == '__main__':
    main()
