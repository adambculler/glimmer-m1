import copy
from unittest import TestCase


class Integrity(TestCase):
    def test_proof_of_count_and_time(self):
        from integrity import check_measurement
        valid=dict(task='speed',event='gate',grade=True,finish='stop',elapsed=41,generated=935,
                   ttft=1,visible=10,retoken_reason=500,retoken_answer=426,tps=934/40,end_to_end=935/41,
                   server_tps=22.5,drafted=805,accepted=420,cached=0,limit=None,tps30=24,answer_sha256='5'*64,
                   window=dict(first_t=.91,first_count=1,last_t=30.90,next_t=30.93,end_count=721,
                               points=[[0,1],[29.99,721],[30.02,725]],observations=4))
        self.assertTrue(check_measurement(valid))
        for k,v in [('tps',26),('generated',1000),('accepted',806),('tps30',29),('ttft',42),('visible',0)]:
            with self.assertRaises(ValueError):
                check_measurement({**valid,k:v})
        for k,v in [('first_count',0),('last_t',31.01),('next_t',28),('end_count',699)]:
            changed=copy.deepcopy(valid)
            changed['window'][k]=v
            with self.assertRaises(ValueError):
                check_measurement(changed)

    def test_fact_panel_is_a_separate_matched_comparison(self):
        from integrity import requests
        from reference import requests as questions, correct, guide
        original=questions('pairs')
        new=questions('facts')
        self.assertEqual(new[::2],questions('single'))
        self.assertEqual([i for i,reuse,_ in original],[0,2,1,0,2,1])
        self.assertEqual([i for i,reuse,_ in new],[0,3,1,0,3,1])
        for a,b in zip(new[::2],new[1::2]):
            self.assertNotEqual(a[0],b[0])
            self.assertIn(guide(),a[-1])
            self.assertIn(guide(),b[-1])
        for i in (0,1,3):
            self.assertEqual(requests()['facts','reference_reuse',4510+i],
                             requests()['single','reference_fresh',4510+i])
        self.assertTrue(correct(3,'This document has been placed in the public domain.'))
        self.assertFalse(correct(3,'public domain'))
        self.assertEqual(list(questions('copy')),[original[4]])

    def test_needle_proof_checks_actual_window_seed_and_expected_digest(self):
        from integrity import check_retrieval
        from longform import build, target
        from trial import digest
        # Use a deterministic word count to exercise the generator offline, not a run result.
        size,point,seed=16384,'half',9331
        _,answer,info=build(lambda text:len(text.split()),size,point,seed)
        p=dict(point=point,seed=seed,goal=target(size,point),**info)
        e=dict(task='needle_half',grade=True,window_size=size,seed=seed,prompt_tokens=info['body_tokens']+160,
               size_ok=True,cached=0,looping=False,limit=768,finish='stop',
               expected_sha256=digest(answer),stripped_sha256=digest(answer))
        self.assertTrue(check_retrieval(e,p,size))
        for delta in (dict(prompt_tokens=2000),dict(window_size=262144),dict(seed=1),dict(cached=1),
                      dict(limit=100),dict(looping=True),dict(finish='length'),dict(size_ok=False),
                      dict(expected_sha256='e'*64,stripped_sha256='e'*64)):
            with self.assertRaises(ValueError):
                check_retrieval({**e,**delta},p,size)
        for delta in (dict(positions=[.1,.2,.9]),dict(positions=[.1,.5]),dict(records=0),
                      dict(body_tokens=200),dict(point='gate'),dict(seed=1),dict(goal=size)):
            with self.assertRaises(ValueError):
                check_retrieval(e,{**p,**delta},size)
        with self.assertRaises(ValueError):
            check_retrieval(e,p,262144)

    def test_eligible_retrieval_must_have_placement_in_the_same_block(self):
        from integrity import audit
        from longform import build, target
        from trial import digest
        size,point,seed=16384,'half',9331
        _,answer,info=build(lambda x:len(x.split()),size,point,seed)
        def row(event,**fields):
            return dict(event=event,run='case',label='case',at=1,**fields)
        raw=[row('start',config=dict(context=size)),
             row('host',sample=dict(ac=True,pressure=1,serious=False,competing=False,driver=4,wired=6,nonreclaim=10,swapouts=0)),
             row('ready',context=size,startup=1,only_loopback=True),row('warmup',grade=True,finish='stop'),
             row('placement',seed=seed,point=point,goal=target(size,point),**info),
             row('gate',task='needle_half',seed=seed,grade=True,finish='stop',window_size=size,
                 prompt_tokens=info['body_tokens']+160,size_ok=True,cached=0,looping=False,limit=768,
                 input_hash=digest('journal'),elapsed=3,ttft=2,visible=2.5,generated=12,tps=11,end_to_end=4,
                 answer_sha256=digest(answer),stripped_sha256=digest(answer),expected_sha256=digest(answer)),
             row('end',stopped=True,status='ok',why='')]
        self.assertEqual(audit(raw)['passed'],1)
        with self.assertRaisesRegex(ValueError,'placement'):
            audit(raw[:4]+raw[5:])
        with self.assertRaisesRegex(ValueError,'placement'):
            audit(raw[:4]+raw[4:5]*2+raw[5:])
        raw[4]['positions'][1]=.95
        with self.assertRaisesRegex(ValueError,'positions'):
            audit(raw)

    def test_all_workload_signatures(self):
        from integrity import requests
        req=requests()
        self.assertGreaterEqual(len(req),20)
        self.assertIn(('screen','code',1701),req)
        self.assertEqual(req['copy_audit','copy_edit',7512],req['portfolio','copy_edit',7512])
        self.assertNotEqual(req['screen','code',1701],req['screen','code',1711])
        for i in range(3):
            self.assertEqual(req['pairs','reference_reuse',4510+i],req['fresh','reference_fresh',4510+i])
        for i in range(6):
            self.assertIn(('holdout','holdout_sql',7410+i),req)
