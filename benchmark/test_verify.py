from pathlib import Path
import csv
import hashlib
import json
import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import verify


class DiscoveryTraces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (verify.ROOT/'fieldbench/tables/samples.csv').open(newline='') as f:
            cls.rows=list(csv.DictReader(f))

    def test_task_by_task_discovery_contrast(self):
        pairs=verify.trace_breakdown(self.rows)
        self.assertEqual([p['seed'] for p in pairs],list(range(8301,8307)))
        self.assertEqual(len({p['case'] for p in pairs}),6)
        for pair in pairs:
            for key in ('elapsed','server_tps','generated'):
                self.assertLess(pair[key][1],pair[key][0])

    def test_first_three_onoff_controls_hold_answer_and_length_fixed(self):
        view=verify.draft_view(self.rows)
        self.assertEqual(list(view),['code','document'])
        for key,counts in [('code',213),('document',181)]:
            self.assertEqual(view[key]['generated'],(counts,)*3)
            for name in ('server_tps','elapsed'):
                a,off,b=view[key][name]
                self.assertTrue(off<min(a,b) if name=='server_tps' else off>max(a,b))

    def test_refuse_to_treat_different_work_as_matched(self):
        one=next(row for row in self.rows if row['label']=='onoff-2-installed-plain')
        rest=[r for r in self.rows if r is not one]
        self.assertRaises(ValueError,verify.draft_view,rest)
        self.assertRaises(ValueError,verify.draft_view,self.rows+[one])
        for field,bad in [('excluded','void'),('answer_sha256','other'),('input_hash','other'),('generated','38'),
                          ('cached','1'),('drafted','7'),('passed','False'),('finish','length'),('server_tps','nan')]:
            with self.subTest(field=field):
                modified=[dict(x,**{field:bad}) if x is one else x for x in self.rows]
                self.assertRaises(ValueError,verify.draft_view,modified)

    def test_ineligible_or_unmatched_tasks_not_allowed(self):
        chosen='reviewset-3-installed-low7ub256'
        one=next(x for x in self.rows if x['label']==chosen)
        rest=[x for x in self.rows if x is not one]
        self.assertRaises(ValueError,verify.trace_breakdown,rest)
        self.assertRaises(ValueError,verify.trace_breakdown,self.rows+[one])
        for key,val in [('excluded','void'),('task_hash','new'),('answer_sha256','other'),('cached','1'),
                        ('answer_exact','False'),('seed','9999'),('prompt_tokens','100'),('elapsed','nan')]:
            with self.subTest(field=key):
                self.assertRaises(ValueError,verify.trace_breakdown,rest+[dict(one,**{key:val})])

    def test_edit_overlap_from_public_reference_and_flags_only(self):
        info=verify.edit_diagnostics(self.rows)
        self.assertEqual((info['responses'],info['raw_matches'],info['excluded'],info['usable_passes']),(8,8,2,4))
        self.assertEqual(len(info['joint_only']),3)
        self.assertEqual({x['case'] for x in info['joint_only']},{'identity'})
        self.assertEqual({x['lower_bound'] for x in info['joint_only']},{79})
        self.assertEqual({x['distinct'] for x in info['joint_only']},{164})
        self.assertTrue(info['fixture_control'])

    def test_no_overlap_claim_without_all_evidence(self):
        sample=next(row for row in self.rows if row['task']=='copy_edit' and row['subtask']=='identity'
                    and row['label'].startswith('jointcheck-1-'))
        others=[r for r in self.rows if r is not sample]
        for field,bad in [('answer_sha256','a'*64),('answer_repetition','True'),('reason_repetition',''),
                          ('passed','True'),('inspect_only','False'),('grade','False')]:
            with self.subTest(field=field):
                self.assertRaises(ValueError,verify.edit_diagnostics,others+[dict(sample,**{field:bad})])
        self.assertEqual(verify.shared_minimum(20,20),0)
        self.assertEqual(verify.shared_minimum(164,164),79)
        self.assertEqual(verify.shared_minimum(165,165),80)


class RepeatedTraces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (verify.ROOT/'confirmation/requests.csv').open(encoding='utf-8',newline='') as f:
            cls.rows=[r for r in csv.DictReader(f) if r['label'].startswith('ntrace-')]

    def test_two_arms_equal_visible_answers_and_fewer_generated_tokens(self):
        reps=verify.trace_breakdown(self.rows,'confirmation')
        self.assertEqual([r['seed'] for r in reps],list(range(8301,8307)))
        for r in reps:
            for metric in ('elapsed','server_tps','generated'):
                self.assertLess(r[metric][1],r[metric][0])
        self.assertEqual(reps[0]['generated'],(871,383))
        self.assertEqual(reps[-1]['generated'],(523,347))

    def test_later_first_event_but_earlier_visible_text_on_every_repeat(self):
        self.assertEqual(len(self.rows),12)
        for first,second in zip(self.rows[:6],self.rows[6:]):
            with self.subTest(seed=first['seed']):
                self.assertEqual(first['seed'],second['seed'])
                self.assertEqual(first['retoken_answer'],second['retoken_answer'])
                self.assertGreater(int(first['retoken_reason']),int(second['retoken_reason']))
                self.assertLess(float(first['ttft']),float(second['ttft']))
                self.assertGreater(float(first['visible']),float(second['visible']))

    def test_incomplete_or_nonmatching_repeat_is_not_confirmation(self):
        self.assertRaises(ValueError,verify.trace_breakdown,self.rows,'unknown')
        for seq in [self.rows,self.rows[1:],self.rows*2]:
            self.assertRaises(ValueError,verify.trace_breakdown,seq)
        first,*rest=self.rows
        self.assertRaises(ValueError,verify.trace_breakdown,rest,'confirmation')
        self.assertRaises(ValueError,verify.trace_breakdown,self.rows*2,'confirmation')
        for key,val in [('seed','1234'),('task','wrong'),('task_hash','other'),('cached','99'),
                        ('answer_sha256','other'),('answer_exact','False'),('generated','nan')]:
            bad=[dict(first,**{key:val}),*rest]
            self.assertRaises(ValueError,verify.trace_breakdown,bad,'confirmation')


class ReferenceQuality(unittest.TestCase):
    """Post-measurement checks of the fixtures and report, not a change to grading."""
    def test_literal_examples_against_alternate_calculations(self):
        from decimal import Decimal, ROUND_HALF_UP
        from problems import TASKS

        def cartons(x,y):
            q,r=divmod(x,y)
            return q+int(r>0)

        def nearest(x,y):
            return int((Decimal(x)/Decimal(y)).to_integral_value(rounding=ROUND_HALF_UP))

        def dial(x,y):
            return next(s for n in range(13) for s in (n,-n) if (x+s)%24==y)

        def magnitude(x,y):
            return max((x,y),key=lambda v:v*v)

        def tiers(x,y):
            return sum(4 if i<=y else 3 if i<=2*y else 2 for i in range(1,x+1))

        def overlap(x,y):
            return sum(1 for i in range(-3,5) if x<=i<x+y)

        rules=(cartons,nearest,dial,magnitude,tiers,overlap)
        self.assertEqual(set(TASKS),{f.__name__ for f in rules})
        self.assertEqual(sum(len(cases) for _,cases in TASKS.values()),54)
        for rule in rules:
            cases=TASKS[rule.__name__][1]
            self.assertEqual(len(cases),len({(x,y) for x,y,_ in cases}))
            for x,y,want in cases:
                with self.subTest(task=rule.__name__,x=x,y=y):
                    self.assertEqual(rule(x,y),want)

    def test_sql_matches_or_unknowns_from_both_tables(self):
        with (Path(__file__).resolve().parent/'fieldbench/tables/samples.csv').open(newline='') as f:
            old=[a for a in csv.DictReader(f) if a['task']=='holdout_sql' and not a['excluded']
                 and a['looping']=='False' and a['answer_sha256'] and a['finish']=='stop']
        with (verify.ROOT/'confirmation/requests.csv').open(newline='') as f:
            new=[a for a in csv.DictReader(f) if a['label'].startswith('nledger-')]
        self.assertEqual(len(new),12)
        unknown=[]
        for row in new:
            self.assertEqual((row['task'],row['finish'],row['excluded'],row['looping'],row['cached']),
                             ('holdout_sql','stop','','False','0'))
            matches=[a for a in old if a['task_hash']==row['task_hash'] and
                     a['answer_sha256']==row['answer_sha256']]
            if matches:
                self.assertEqual({a['passed'] for a in matches},{'True'})
                self.assertEqual((row['answer_check'],row['passed']),('matched_passed','True'))
            else:
                self.assertEqual((row['answer_check'],row['passed']),('unseen_unverified','False'))
                unknown.append((row['label'].split('-')[1],row['subtask']))
        self.assertEqual(unknown,[('1','cancelled'),('1','drawdown'),('1','ties'),
                                  ('2','drawdown'),('2','unposted')])


class Sustained(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (verify.ROOT/'records/confirmation.jsonl').open(encoding='utf-8') as f:
            cls.events=[json.loads(s) for s in f if '"nseries-1-installed-low7ub256"' in s]
        cls.summary=json.loads((verify.ROOT/'confirmation/report.json').read_bytes())['series']

    def test_interval_includes_input_and_gaps(self):
        data=verify.series_view(self.events,self.summary)
        self.assertEqual((data['count'],data['generated'],data['unique']),(20,53560,1))
        self.assertAlmostEqual(data['rate'],35.59859,places=5)
        self.assertAlmostEqual(data['unattributed_s'],0.43366,places=5)
        self.assertEqual([p['loaded'] for p in data['windows']],[204,233])
        self.assertEqual([p['gpu'] for p in data['windows']],[99,99])
        self.assertEqual([p['input_w'] for p in data['windows']],[93.721,74.594])

    def test_corrupt_series_cannot_support_the_claim(self):
        for kind,field,val in [('gate','cached',7),('gate','limit',2048),('gate','input_hash','other'),
                               ('gate','answer_sha256','other'),('gate','generated',0),('gate','syntax_only',False),
                               ('gate','elapsed',float('nan')),('gate','elapsed',999),('series_item','offset',-1),
                               ('series_end','seconds',1801),('series_end','completed',0)]:
            first=next(x for x in self.events if x['event']==kind)
            bad=[dict(x,**{field:val}) if x is first else x for x in self.events]
            with self.subTest(field=field,kind=kind):
                self.assertRaises(ValueError,verify.series_view,bad,self.summary)
        self.assertRaises(ValueError,verify.series_view,self.events,dict(self.summary,complete=False))


class SingleScreen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (verify.ROOT/'confirmation/requests.csv').open(encoding='utf-8',newline='') as f:
            cls.rows=list(csv.DictReader(f))

    def test_no_pooling_and_no_credit_for_the_void_sequence(self):
        self.assertEqual(verify.screen_view(self.rows,'nfirst'),[])
        self.assertRaises(ValueError,verify.screen_view,self.rows,'nbatch')
        view=verify.screen_view(self.rows,'nsecond')
        self.assertEqual([(d['profile'],d['task'],d['n']) for d in view],
                         [(name,k,n) for name,n in [('base',6),('low7',6),('low7ub256',3)]
                          for k in ('code','document')])
        for d in view:
            for key in ('elapsed','server_tps','generated'):
                lo,mid,hi=d[key]
                self.assertTrue(0<lo<=mid<=hi)

    def test_withhold_whole_view_on_incomplete_or_mismatched_control(self):
        one=next(r for r in self.rows if r['label']=='nsecond-4-installed-low7')
        rest=[r for r in self.rows if r is not one]
        self.assertEqual(verify.screen_view(rest,'nsecond'),[])
        self.assertEqual(verify.screen_view(self.rows+[one],'nsecond'),[])
        for name,value in [('seed','0'),('passed','False'),('finish','length'),('cached','1'),
                           ('excluded','invalid'),('task_hash','other'),('elapsed','nan'),
                           ('server_tps',''),('generated','0'),('looping','True')]:
            with self.subTest(field=name):
                changed=[dict(r,**{name:value}) if r is one else r for r in self.rows]
                self.assertEqual(verify.screen_view(changed,'nsecond'),[])


class ManifestChecks(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.fixture=self.root/'record.txt'
        self.fixture.write_bytes(b'public fixture')
        self.manifest=self.root/'SHA256SUMS'
        self.digest=hashlib.sha256(self.fixture.read_bytes()).hexdigest()
        self.line=self.digest+'  record.txt\n'
        self.manifest.write_text(self.line)

    def test_strictly_enumerated(self):
        self.assertEqual(verify.seal(self.root),1)
        self.fixture.write_bytes(b'other')
        self.assertRaises(ValueError,verify.seal,self.root)

    def test_reject_extra_content(self):
        (self.root/'new.txt').write_text('x')
        self.assertRaises(ValueError,verify.seal,self.root)

    def test_offline_launcher_fixture_does_not_bind_or_write_in_place(self):
        import trial
        old=trial.port_number
        inherited=str(self.root/'user-output')
        with patch.dict(os.environ,{'M1_OUT':inherited,'M1_LIMIT':'stale','M1_STOP_AT':'bad'}):
            with verify.offline_fixtures(), patch.object(trial.socket,'socket',side_effect=AssertionError('bind')):
                fixture=trial.Session(trial.Config(),'offline')
                out=fixture.out
                self.assertTrue(out.is_dir())
                self.assertNotEqual(str(out),inherited)
                self.assertFalse(out.is_relative_to(verify.ROOT))
                self.assertFalse(Path(inherited).exists())
                self.assertTrue(49152<=fixture.port<65536)
            self.assertFalse(out.exists())
            self.assertEqual(os.environ['M1_OUT'],inherited)
        self.assertIs(trial.port_number,old)

    def test_reject_symlink(self):
        (self.root/'link.txt').symlink_to(self.fixture)
        self.manifest.write_text(self.line+self.digest+'  link.txt\n')
        self.assertRaises(ValueError,verify.seal,self.root)

    def test_reject_bad_entries(self):
        for wrong in ('../record.txt','/record.txt','dir//record.txt','dir/../record.txt','record.txt','RECORD.txt'):
            self.manifest.write_text(self.line+self.digest+'  '+wrong+'\n')
            self.assertRaises(ValueError,verify.seal,self.root)

    def test_admission_evidence_is_not_a_server_result(self):
        row=dict(may_start=False,stop='competing_load',listeners=1,established=True,
                 gpu_pct=0,driver_gib=0,host_gib=12,normal_pressure=True,thermal_warning=False,
                 ac=True,adapter_w=140,charge=80,pack_ma=0,instant_ma=0,input_mw=4000,
                 input_mv=28000,input_ma=142)
        self.assertEqual(verify.admission([row]),1)
        self.assertRaises(ValueError,verify.admission,[dict(row,may_start=True)])
        self.assertRaises(ValueError,verify.admission,[dict(row,identifier=100)])
        self.assertRaises(ValueError,verify.admission,[dict(row,charge='unknown')])
        self.assertRaises(ValueError,verify.admission,[dict(row,stop='')])
