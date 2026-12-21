import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import tables as t


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h=t.load(t.CORE/'runs/ledger.jsonl')
        cls.rows,cls.blocks=t.samples(cls.h)

    def test_reference_summary_keeps_denominator_and_failures(self):
        groups=t.original(self.rows,self.blocks)
        python=groups['current/code']
        self.assertEqual((python['counts']['ok'],python['counts']['planned']),(12,12))
        self.assertAlmostEqual(python['metrics']['elapsed']['median'],7.75,places=2)
        sql=groups['current/holdout_sql']
        self.assertEqual(sql['counts']['ok'],15)
        self.assertEqual(sql['counts']['attempted'],18)
        self.assertFalse(sql['qualified'])
        self.assertIsNone(sql['metrics']['elapsed']['median'])
        self.assertEqual(sql['metrics']['elapsed']['n'],18)

    def test_missing_not_success(self):
        part=t.confirmation([],[])
        self.assertEqual(part['current/code']['counts']['planned'],12)
        self.assertEqual(part['quick/code']['counts']['planned'],6)
        self.assertFalse(part['current/code']['qualified'])
        self.assertIsNone(part['quick/code']['metrics']['elapsed']['median'])
        self.assertFalse(part['quick/code']['counts']['attempted'])
        self.assertIsNone(t.movement({},{}))

    def test_nonadjacent_keeps_real_labels_and_worse_control_does_not_help(self):
        # Use the genuine adjacent secondary screen as a cross-check of the calculation.
        sample=self.rows
        labels=['focused-4-installed-low7','focused-5-installed-low7ub256','focused-6-installed-low7']
        triplet=[next(b for b in self.blocks if b['label']==name) for name in labels]
        old=t.assess(sample,triplet)
        result=t.staggered(sample,triplet)
        self.assertEqual(len(old),2)
        for a,b in zip(old,result,strict=True):
            self.assertEqual(b['before'],labels[0])
            self.assertEqual(b['after'],labels[2])
            for k in ('eligible','regressions','elapsed_pct','tps_pct','startup_pct','protected_gain'):
                self.assertEqual(a[k],b[k])
            self.assertFalse(b['adjacent'])
        self.assertEqual(t.staggered(sample,triplet[:-1]),[])

    def test_series_has_no_thermal_story_for_one_answer(self):
        speed=[r for r in self.rows if r['task']=='speed' and r['label']=='quickgates-2-installed-low7ub256']
        self.assertEqual(t.drift(speed),None)
        self.assertEqual(t.drift(speed*10)['server_tps']['pct'],0)
        self.assertIsNone(t.drift(speed*5+[{**speed[0],'excluded':'safety'}]*5))
        self.assertIsNone(t.drift(speed*5+[{**speed[0],'task_hash':'0'*64}]*5))

    def test_actual_prior_label_times(self):
        groups=t.original(self.rows,self.blocks)
        elapsed=groups['quick/document']['metrics']['elapsed']
        self.assertEqual(elapsed['n'],6)
        self.assertTrue(elapsed['min']<=elapsed['median']<=elapsed['max'])
        self.assertEqual(t.movement(groups['quick/document'],groups['quick/document'])['elapsed_pct'],0)

    def test_empty_offline_replay_is_explicit(self):
        with TemporaryDirectory() as d:
            path=Path(d)
            out=path/'out'
            report=t.render([],[],out)
            self.assertEqual(report['reserved'],0)
            self.assertEqual(report['not_started'],31)
            self.assertEqual(report['loaded_power'],False)
            self.assertEqual(report['longest_exact'],222731)
            self.assertIsNone(report['series'])
            self.assertEqual({f.name for f in out.iterdir()},set(t.FILES))
            self.assertEqual(len((out/'roster.csv').read_text().splitlines()),32)
            self.assertEqual(len((out/'requests.csv').read_text().splitlines()),1)

    def test_fresh_and_followup_are_not_the_same_request(self):
        a=[r for r in self.rows if r['label']=='guidefacts-1-installed-base']
        self.assertEqual(len(a),6)
        self.assertEqual(t.reuse(a)['pairs'],3)
        self.assertIsNone(t.reuse(a[:5]))
        self.assertIsNone(t.reuse([{**a[0],'cached':1}]+a[1:]))
        self.assertIsNone(t.reuse(a[:1]+[{**a[1],'question':a[0]['question']}]+a[2:]))

    def test_adverse_limits(self):
        self.assertIsNone(t.metric([1,None,9])['median'])
        self.assertEqual(t.metric([2,5,3])['median'],3)
        self.assertEqual(t.metric([2,5,3],False)['median'],None)
        self.assertEqual(t.metric([])['n'],0)
