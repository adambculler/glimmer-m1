"""Three different small full-file edits, interleaved with the pre-existing SQL panel."""
import argparse
import hashlib
from pathlib import Path

from compare import execute
from panel import cases, grade, unfence
from study import warm
from trial import digest


FILES={
    'identity':('Identity','BackendIdentityTests','b7b57b298a6de39a64445c0939e324d02f2cd24c8998f143a0df3bf28a6b74ee'),
    'assets':('AssetTest','AssetManifestTests','27b6208018d2f80ad3f141354a389b0f8ae05c41605ff3de535bdf0e01e513b8'),
    'reference':('ReferenceTests','ReferenceDocumentTests','f65dd64267963bbee8870a1949c51253966d566063ee1d9d4ea7820f601531f0'),
}


def suite():
    sql=[r for r in cases('practical') if r[0]=='sql']
    for i,(key,(old,new,fp)) in enumerate(FILES.items()):
        data=Path(__file__).with_name('test_'+key+'.py').read_bytes()
        if hashlib.sha256(data).hexdigest()!=fp:
            raise ValueError('file_fixture_changed')
        source=data.decode().strip()
        name='class '+old+'('
        if source.count(name)!=1:
            raise ValueError('class_not_unique')
        target=source.replace(name,'class '+new+'(')
        prompt=(f'Rename only the class {old} to {new}. Return the complete Python file, preserving every '
                'other character and all indentation. No other changes, no explanation, no Markdown.\n\n'+source)
        task,seed,text=sql[i]
        yield task,'ranking',seed,text,None
        yield 'copy_edit',key,7510+i,prompt,target


def check(task,expected,reply):
    if task=='sql':
        return grade('sql',reply)
    if task=='copy_edit':
        return unfence(reply)==expected
    raise ValueError('unknown_portfolio_task')


def joint_only(task,correct,row):
    # Only diagnostic copy jobs can continue after an exact, non-repeating final file.
    # The original joint warning stays in the ledger and disqualifies the score.
    return (task=='copy_edit' and correct and row['finish']=='stop' and row['looping']
            and row.get('answer_repetition') is False and row.get('reason_repetition') is False)


def portfolio(server,mode):
    warm(server)
    for task,key,seed,text,expected in suite():
        row,reply,_=server.chat([dict(role='user',content=text)],1536,seed)
        ok=check(task,expected,reply)
        detail=dict(expected_sha256=digest(expected),stripped_sha256=digest(unfence(reply))) if expected else {}
        audit=mode=='copy_audit' and joint_only(task,ok,row)
        server.event('sample',task=task,subtask=key,suite=mode,grade=ok,inspect_only=audit,**detail,**row)
        if row['looping'] and not audit:
            raise RuntimeError('repetition_guard')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('order',nargs='+')
    p.add_argument('--tag',required=True)
    p.add_argument('--copy-audit',action='store_true',help='Record cross-channel warnings as failed samples without ending the other tasks')
    opt=p.parse_args()
    execute(opt.order,'copy_audit' if opt.copy_audit else 'portfolio',opt.tag,method=portfolio)
