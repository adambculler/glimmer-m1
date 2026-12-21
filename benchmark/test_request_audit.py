"""Negative controls use edited copies of public measurements, not server mocks."""
from copy import deepcopy
from pathlib import Path
import unittest

import request_audit
from results import load


class PayloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history=load(Path(__file__).resolve().parent/'fieldbench/runs/ledger.jsonl')

    def select(self,prefix):
        return deepcopy([e for e in self.history if e['label'].startswith(prefix)])

    def test_verified_payloads_on_two_windows_and_both_efforts(self):
        view=request_audit.replay(self.history)
        self.assertEqual(view,{'journal':5,'uncapped':7})
        self.assertEqual(request_audit.replay(self.select('ctx16k-'))['journal'],3)

    def test_incomplete_attempt_is_not_counted(self):
        stopped=self.select('widefull-')
        self.assertTrue(stopped)
        self.assertEqual(request_audit.replay(stopped),{'journal':0,'uncapped':0})

    def test_journal_length_record_count_placement_and_answer(self):
        for event,key,value in [('placement','records',0),('placement','records',32769),
                                ('placement','records',501),('placement','positions',[.1,.5,.7]),
                                ('placement','body_tokens',1),('gate','stripped_sha256','0'*64),
                                ('gate','input_hash','0'*64),('gate','task_hash','0'*64),
                                ('gate','seed',9689),('gate','cached',1)]:
            with self.subTest(key=key,value=value):
                rows=self.select('widehalf-')
                next(e for e in rows if e['event']==event)[key]=value
                with self.assertRaises(ValueError):
                    request_audit.replay(rows)

    def test_unclaimed_placement_or_swapped_order_fails(self):
        rows=self.select('widegate-')
        i=next(i for i,e in enumerate(rows) if e['event']=='placement')
        j=next(j for j,e in enumerate(rows) if e['event']=='gate')
        rows[i],rows[j]=rows[j],rows[i]
        with self.assertRaises(ValueError):
            request_audit.replay(rows)
        with self.assertRaises(ValueError):
            request_audit.replay([e for e in rows if e['event']!='gate'])

    def test_uncapped_is_not_a_capped_or_reused_response(self):
        for key,value in [('limit',1024),('seed',6201),('input_hash','0'*64),
                          ('task_hash','0'*64),('cached',25)]:
            with self.subTest(key=key):
                rows=self.select('cleangates-')
                next(e for e in rows if e.get('task')=='speed')[key]=value
                with self.assertRaises(ValueError):
                    request_audit.replay(rows)

    def test_request_effort_belongs_to_the_process(self):
        rows=self.select('cleangates-')
        rows[0]['config']['effort']='medium'
        with self.assertRaises(ValueError):
            request_audit.replay(rows)

    def test_style_guide_replay_counts_only_specified_comparisons(self):
        self.assertEqual(request_audit.guide_check(self.history),
                         {'checked':15,'fresh':12,'retained':3,'literal':15})
        self.assertEqual(request_audit.guide_check(self.select('guidefacts-1-')),
                         {'checked':6,'fresh':3,'retained':3,'literal':6})

    def test_style_guide_binds_payload_and_cache_mode(self):
        for position,key,value in [(0,'cached',1),(1,'cached',0),(1,'cached',5000),
                                   (1,'question',0),(1,'seed',4510),(0,'limit',768),
                                   (1,'input_hash','0'*64),(0,'task_hash','0'*64),
                                   (0,'task','reference_reuse')]:
            with self.subTest(position=position,key=key):
                rows=self.select('guidefacts-1-')
                [r for r in rows if r.get('task','').startswith('reference_')][position][key]=value
                with self.assertRaises(ValueError):
                    request_audit.guide_check(rows)

    def test_style_guide_reports_literal_matches_separately(self):
        # A historical grade may have ignored outer whitespace. The additional
        # byte-for-byte diagnostic must not promote or demote that grade.
        rows=self.select('guidefacts-1-')
        sample=next(r for r in rows if r.get('task')=='reference_fresh')
        sample['answer_sha256']='0'*64
        self.assertEqual(request_audit.guide_check(rows)['literal'],5)
        self.assertTrue(sample['grade'])

    def test_style_guide_order_and_coverage(self):
        for change in ('remove','swap'):
            rows=self.select('guidefacts-1-')
            first,second,*_= [i for i,r in enumerate(rows) if r.get('task')=='reference_fresh']
            if change=='remove':
                del rows[first]
            else:
                rows[first],rows[second]=rows[second],rows[first]
            with self.assertRaises(ValueError):
                request_audit.guide_check(rows)


if __name__=='__main__':
    unittest.main()
