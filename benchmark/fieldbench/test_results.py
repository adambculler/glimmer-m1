import json
from pathlib import Path
import tempfile
import unittest


class ResultTest(unittest.TestCase):
    def test_count_not_cherry_pick(self):
        from results import samples, pooled, make_tables
        def block(name,abort='',bad=False):
            events=[dict(run=name,label=name,event='start',at=101,engine='A',config={'drafts':7,'context':16384}),
                    dict(run=name,label=name,event='host',at=101,sample=dict(ac=True,pressure=1,serious=False,driver=4,wired=5,nonreclaim=15,swapouts=0,competing=False)),
                    dict(run=name,label=name,event='ready',at=104,startup=3,only_loopback=True,context=16384),
                    dict(run=name,label=name,event='warmup',at=105,grade=True,finish='stop',tps=555)]
            for n in range(3):
                events.append(dict(run=name,label=name,event='sample',task='code',suite='screen',seed=n,subtask='alfa',question=2,syntax_only=False,
                         input_hash='f'+str(n),at=110,grade=not (bad and n==1),finish='stop',looping=False,
                         elapsed=1+n,visible=1.0,ttft=.5,prompt_tokens=20,generated=12,reason_chars=30,
                         answer_chars=7,cached=0,retoken_reason=8,retoken_answer=3,tps=10+n,server_tps=9+n,
                         accepted=3,drafted=6,gpu_load=[97],answer_sha256='a'))
            events.append(dict(run=name,label=name,event='end',at=112,why=abort,status='void' if abort else 'ok',stopped=True))
            return events
        raw=block('valid')+block('broken','competing_load')+block('partial',bad=True)+block('a-1-base')
        rows,blocks=samples(raw)
        self.assertEqual(len(blocks),4)
        self.assertEqual(len(rows),12)
        self.assertEqual(rows[0]['subtask'],'alfa')
        self.assertEqual(rows[0]['question'],2)
        self.assertIs(rows[0]['syntax_only'],False)
        self.assertIsNone(rows[0]['size_ok'])
        self.assertIn('native_decode_ms',rows[0])
        a=pooled(rows,'code',['valid','partial','broken','a-1-base'])
        self.assertEqual(a['attempts'],6)
        self.assertEqual(a['passed'],5)
        self.assertEqual(a['excluded'],6)
        self.assertEqual(a['server_tps'],10)
        self.assertEqual(a['accept_pct'],50)
        self.assertEqual(a['gap_median'],1)
        self.assertFalse(a['all_pass'])
        self.assertTrue(pooled(rows,'code',['valid'])['all_pass'])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            make_tables(raw,path)
            self.assertTrue((path/'blocks.csv').is_file())
            self.assertEqual(len((path/'samples.csv').read_text().splitlines()),13)
            self.assertIn('competing_load',(path/'blocks.csv').read_text())

    def test_fail_closed(self):
        from results import samples
        self.assertEqual(samples([]),([],[]))
        with self.assertRaises(ValueError):
            samples([dict(event='sample',label='orphan',run='no-start')])
