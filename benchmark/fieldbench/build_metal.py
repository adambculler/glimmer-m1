"""Out-of-tree b13489 Metal backend experiment. Does not edit a checkout or an installation.

Uses the pinned project’s source lists and embedded Metal program layout. See GGML-LICENSE.txt.
Produces a standalone test directory using a local release for all non-Metal components.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

PIN='b4db4ebf88c515e9d525c4065748741e0912e829'
OPS='6192bd875b1a0bf947e3e9dd068a79718d90d20c8f5710480bdb16adf3979317'
SHADER='594be4a2da36815cc3d4e2db6ce86dc9f11a28fc0b6d494d660e7c7ded462251'
BASE='e390cfd69d5e6b612a0622c2fd1dad6da6f3d073ac89a1bd1157eec1e9a41403'
DEVICE='1dd545fd6ebc9aaf3c62fe035967fc8d8772c5546a826caccca926bca3d3f58a'
LIB='libggml-metal.1.3.0.dylib'
HERE=Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def output(args,where=None):
    return subprocess.check_output(args,cwd=where,text=True).strip()


def verify(src):
    rev=output(['git','rev-parse','HEAD'],src)
    if rev!=PIN or output(['git','status','--porcelain','--untracked-files=all','--','ggml'],src):
        raise ValueError('requires_clean_pinned_ggml')
    if not (src/'ggml/include/ggml.h').is_file():
        raise ValueError('missing_ggml_headers')
    return rev


def guard_dest(runtime,output_dir):
    if output_dir.exists() or output_dir.is_symlink() or output_dir.resolve().is_relative_to(runtime.resolve()):
        raise ValueError('requires_new_sibling_or_external_destination')


def sources(root):
    cmake=(root/'ggml/src/ggml-metal/CMakeLists.txt').read_text()
    function_list=cmake.split('ggml_add_backend_library(ggml-metal',1)[1].split(')',1)[0].split()
    kernel_list=cmake.split('set(METALLIB_KERNEL_SOURCES',1)[1].split(')',1)[0].split()
    if not all(re.fullmatch(r'ggml-metal[-a-z]*\.(cpp|m)',f) for f in function_list):
        raise ValueError('unexpected_source_list')
    if not all(re.fullmatch(r'kernels/\w+\.metal',k) for k in kernel_list):
        raise ValueError('unexpected_kernel_list')
    return function_list,[Path(k).stem for k in kernel_list]


def transform(variant,dispatch,shader):
    if sha(dispatch.encode())!=OPS or sha(shader.encode())!=SHADER:
        raise ValueError('source_pin_mismatch')
    if variant in ('stock','tile1','tile2','shape2'):
        return dispatch,shader
    if variant!='wide':
        raise ValueError('unknown_variant')
    # Reuse one dequantization across eight input vectors, only on Q4_K batch 8.
    # Keep the reduction order, precision, shape checks and all other paths intact.
    marker='        auto pipeline = ggml_metal_library_get_pipeline_mul_mv_ext(lib, op, nsg, nxpsg, r1ptg);'
    anchor=next(line for line in shader.splitlines() if 'kernel_mul_mv_ext_q4_K_f32_r1_4"' in line)
    addition=anchor.replace('_r1_4"','_r1_8"').replace('disp<4,','disp<8,')
    change=('        if (op->src[0]->type == GGML_TYPE_Q4_K && ne11 == 8) {\n'
            '            r1ptg = 8;\n        }\n\n')
    if dispatch.count(marker)!=1 or shader.count(anchor)!=1 or 'disp<8,' not in addition:
        raise ValueError('unexpected_dispatch')
    return dispatch.replace(marker,change+marker),shader.replace(anchor,anchor+'\n'+addition)


def tile(variant,device):
    if sha(device.encode())!=DEVICE:
        raise ValueError('device_pin_mismatch')
    if variant in ('stock','wide'):
        return device
    if variant not in ('tile1','tile2','shape2'):
        raise ValueError('unreviewed_grid')
    cap=int(variant[-1])
    mark='    res.nt = ggml_metal_halve_to_limit(GGML_METAL_MMA_NT_MAX, std::min(nt_smem, nt_rows));'
    if device.count(mark)!=1:
        raise ValueError('unexpected_grid')
    scope=' && ne00 == 6656 && ne01 == 4096' if variant=='shape2' else ''
    change=(f'\n    if (type == GGML_TYPE_Q4_K && res.rt == 1{scope}) {{\n'
            f'        res.nt = std::min(res.nt, {cap});\n    }}')
    return device.replace(mark,mark+change)


def embedded(directory,kind,override=None):
    k=directory/'kernels'
    source=override if override is not None else (k/(kind+'.metal')).read_text()
    files=['common.h','dequantize.h','quantize.h','fa_common.metal','fa_vec_common.metal']
    headers=[(k/file).read_text() for file in files if file=='common.h' or f'#include "{file}"' in source]
    lines=[]
    for line in ''.join(headers+[source]).splitlines(keepends=True):
        if '#pragma once' in line or any(f'#include "{f}"' in line for f in files):
            continue
        if '__embed_ggml-common.h__' in line:
            line=(directory.parent/'ggml-common.h').read_text()
        if '#include "ggml-metal-impl.h"' in line:
            line=(directory/'ggml-metal-impl.h').read_text()
        lines.append(line)
    return ''.join(lines)


def copy_release(runtime,dest):
    checks=(HERE/'evidence/runtime.sha256').read_text().splitlines()+[BASE+'  libggml-base.1.dylib']
    for entry in checks:
        expected,name=entry.split()
        if not re.fullmatch(r'[\w.\-]+',name) or sha((runtime/name).read_bytes())!=expected:
            raise ValueError('base_release_mismatch')
    for item in sorted(runtime.iterdir()):
        if item.name!='llama-server' and not item.name.endswith('.dylib'):
            continue
        if item.name==LIB or (item.name.startswith('libllama-') and item.name.endswith('-impl.dylib')
                              and item.name!='libllama-server-impl.dylib'):
            continue
        if not item.is_file() or item.resolve().parent!=runtime:
            raise ValueError('external_release_symlink')
        if item.is_symlink():
            link=item.readlink()
            if link.name!=str(link):
                raise ValueError('unexpected_symlink')
            (dest/item.name).symlink_to(link)
        else:
            shutil.copy2(item,dest/item.name)


def build(source,runtime,dest,variant):
    source,runtime=source.resolve(),runtime.resolve()
    guard_dest(runtime,dest)
    guard_dest(source,dest)
    verify(source)
    folder=source/'ggml/src/ggml-metal'
    functions,kinds=sources(source)
    host,shader=transform(variant,(folder/'ggml-metal-ops.cpp').read_text(),(folder/'kernels/mul_mv.metal').read_text())
    device=tile(variant,(folder/'ggml-metal-device.cpp').read_text())
    dest=dest.resolve()
    dest.mkdir(mode=0o700,parents=True,exist_ok=False)
    copy_release(runtime,dest)
    meta={'pin':PIN,'variant':variant,'sdk':output(['xcrun','--sdk','macosx','--show-sdk-version']),
          'compiler':output(['clang++','--version']).splitlines()[0],'ops':sha(host.encode()),
          'shader':sha(shader.encode()),'device':sha(device.encode()),'embedded':{}}
    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp)
        assembly=['.section __DATA,__ggml_metallib']
        for k in kinds:
            src=embedded(folder,k,shader if k=='mul_mv' else None)
            (temp/(k+'.metal')).write_text(src)
            meta['embedded'][k]=sha(src.encode())
            sym='_ggml_metallib_'+k
            assembly.extend([f'.globl {sym}_start',f'{sym}_start:',f'.incbin "{k}.metal"',
                             f'.globl {sym}_end',f'{sym}_end:'])
        subprocess.run(['clang','-x','assembler','-c','-','-o','embedded.o'],cwd=temp,
                       input='\n'.join(assembly)+'\n',text=True,check=True)
        flags=['-O3','-DNDEBUG','-DGGML_METAL_NDEBUG','-DGGML_METAL_EMBED_LIBRARY','-DGGML_SHARED',
               '-DGGML_BACKEND_BUILD','-DGGML_BACKEND_SHARED','-fPIC','-pthread','-ffile-prefix-map='+str(source)+'=checkout']
        meta['flags']=flags[:-1]+['-ffile-prefix-map=SOURCE=checkout']
        flags+=['-I'+str(source/'ggml/include'),'-I'+str(folder.parent),'-I'+str(folder)]
        objects=['embedded.o']
        for file in functions:
            obj=file+'.o'
            compiler=['clang++','-std=c++17','-x','c++'] if file.endswith('.cpp') else ['clang','-std=gnu11','-x','objective-c']
            data=({'ggml-metal-ops.cpp':host,'ggml-metal-device.cpp':device}.get(file)
                  or (folder/file).read_text())
            subprocess.run(compiler+flags+['-c','-','-o',obj],cwd=temp,input=data,text=True,check=True)
            objects.append(obj)
        subprocess.run(['clang++','-dynamiclib',*objects,'-o',str(dest/LIB),'-L'+str(dest),'-lggml-base',
                        '-install_name','@rpath/libggml-metal.1.dylib','-compatibility_version','1.0.0',
                        '-current_version','1.3.0','-Wl,-rpath,@loader_path','-framework','Foundation',
                        '-framework','Metal','-framework','MetalKit'],cwd=temp,check=True)
    meta['sha256']=sha((dest/LIB).read_bytes())
    meta['standalone']=all(f.resolve().parent==dest and f.is_file() for f in dest.iterdir())
    if not meta['standalone']:
        raise RuntimeError('unresolved_copy')
    (dest/'metal-build.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
    print(variant,meta['sha256'],len(meta['embedded']),'kernels')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('variant',choices=['stock','wide','tile1','tile2','shape2'])
    for key in ('source','runtime','dest'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    build(a.source,a.runtime,a.dest,a.variant)
