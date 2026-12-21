"""Offline identity check for existing, trusted assets, never a downloader or installer."""
import argparse
import hashlib
import json
from pathlib import Path
import re


HERE=Path(__file__).resolve().parent


def check_list(root,lines):
    names=set()
    for line in lines:
        m=re.fullmatch(r'([a-f0-9]{64})  ([a-zA-Z0-9][a-zA-Z0-9._-]+)',line)
        if not m or m[2] in names:
            raise ValueError('invalid_manifest')
        key=m[2]
        names.add(key)
        file=root/key
        if not file.is_file() or file.is_symlink():
            raise ValueError('missing_real_asset: '+key)
        with file.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=m[1]:
                raise ValueError('digest_mismatch: '+key)
    if not names:
        raise ValueError('empty_manifest')
    return len(names)


def check_packages(expected,installed):
    def canonical(lines):
        result={}
        for line in lines:
            m=re.fullmatch(r'([-a-zA-Z0-9_.]+)==([0-9A-Za-z.+_-]+)',line)
            if not m:
                raise ValueError('invalid_package_pin')
            name=re.sub(r'[-_.]+','-',m[1]).lower()
            if name in result:
                raise ValueError('overlapping_distributions')
            result[name]=m[2]
        return result
    pins=canonical(expected)
    if not pins or pins!=canonical(installed):
        raise ValueError('different_runtime_packages')
    return len(pins)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for opt in ('runtime','weights','metal','archives'):
        parser.add_argument('--'+opt,type=Path)
    parser.add_argument('--packages',action='store_true',help='Check the current isolated Meta Python environment')
    args=parser.parse_args()
    if not any(vars(args).values()):
        parser.error('Specify the directory for at least one asset group.')
    evidence=HERE/'evidence'
    if args.packages:
        import importlib.metadata as metadata
        installed=[d.metadata['Name']+'=='+d.version for d in metadata.distributions()]
        pins=(evidence/'requirements-mac.txt').read_text().splitlines()
        print('packages',check_packages(pins,installed),'verified')
    for name,path in [('runtime',evidence/'runtime.sha256'),('weights',HERE/'weights.sha256')]:
        folder=getattr(args,name)
        if folder:
            print(name,check_list(folder,path.read_text().splitlines()),'verified')
    sources=json.loads((evidence/'downloads.json').read_text())
    for name,keys in [('metal',('model.pte','pos_embed.bin')),('archives',('b13547','b13550','meta-rc7'))]:
        folder=getattr(args,name)
        if folder:
            lines=[sources[k]['sha256']+'  '+sources[k]['filename'] for k in keys]
            print(name,check_list(folder,lines),'verified')


if __name__=='__main__':
    main()
