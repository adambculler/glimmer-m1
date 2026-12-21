"""Compare fresh reads and changed questions about one pinned, public-domain style guide."""
import argparse
import hashlib
from pathlib import Path
from compare import execute
from study import measure, warm


QUESTIONS=(
    'Return the default number of spaces per indentation level, the standard maximum line length, '
    'and the recommended limit for flowing docstrings or comments. Only digits separated by single | characters, no spaces.',
    'Under Comments, return the exact titles of the three subsections in order. Separate them with a single | character, no padding. Only titles.',
    'Copy verbatim both paragraphs in the Block Comments subsection. Preserve line breaks, spaces and backticks as written, '
    'including the empty line. Return only the body without the heading and without Markdown fences.',
    'Return the single sentence under the final Copyright heading exactly as it appears. Only the sentence.',
)
MODES=('pairs','fresh','single','facts','copy')
PANELS=(*MODES,'reading')


def guide():
    raw=(Path(__file__).with_name('data')/'pep-0008.rst').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='22de752ce27929ad02e734c6fbb1f434a641eb9573daa1571ec2980a0555132a':
        raise ValueError('fixture_changed')
    return raw.decode()


def requests(mode):
    if mode not in MODES:
        raise ValueError('unknown_mode')
    prefix='Use the following public Python style guide as reference material.\n\n'+guide()+'\n\nQuestion: '
    result=[]
    order=(2,) if mode=='copy' else (0,1,3) if mode in ('facts','single') else (0,1,2)
    for pos,i in enumerate(order):
        result.append((i,False,prefix+QUESTIONS[i]))
        if mode in ('pairs','facts'):
            j=order[pos-1]
            result.append((j,True,prefix+QUESTIONS[j]))
    return result


def correct(index,value):
    if index not in range(len(QUESTIONS)):
        raise ValueError('unknown_question')
    excerpt=guide().split('Block Comments\n--------------\n\n',1)[1].split('\n\nInline Comments',1)[0]
    copyright_text=guide().split('Copyright\n=========\n\n',1)[1].strip()
    return value.strip()==('4|79|72','Block Comments|Inline Comments|Documentation Strings',excerpt,copyright_text)[index]


def measure_guide(server, mode):
    if mode=='reading':
        # Reuse the exact code triplet, including its single discarded warmup.
        measure(server,'coding')
        mode='single'
    else:
        warm(server)
    for index,reuse,text in requests(mode):
        row,answer,_=server.chat([dict(role='user',content=text)],1024,4510+index,cache=reuse)
        ok=correct(index,answer) and row['finish']=='stop' and not row['looping']
        server.event('sample',task='reference_reuse' if reuse else 'reference_fresh',suite=mode,
                     question=index,grade=ok,answer_exact=correct(index,answer),**row)
        if row['looping']:
            raise RuntimeError('repetition_guard')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('suite',choices=PANELS)
    parser.add_argument('order',nargs='+')
    parser.add_argument('--tag',required=True)
    args=parser.parse_args()
    if args.suite in ('pairs','facts') and any(name.startswith('meta:') for name in args.order):
        parser.error('This cache comparison requires llama.cpp.')
    execute(args.order,args.suite,args.tag,method=measure_guide)
