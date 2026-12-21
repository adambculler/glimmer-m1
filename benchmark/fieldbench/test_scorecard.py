"""Regression checks against the included study; never run a live model."""
import copy
from pathlib import Path
import unittest


class Score(unittest.TestCase):
    def test_rebuild_and_refuse_mismatches(self):
        from results import load, samples
        from scorecard import build
        source=Path(__file__).with_name('runs')/'ledger.jsonl'
        rows,blocks=samples(load(source))
        report=build(rows,blocks)
        self.assertEqual(set(report['tasks']),{'code','document','holdout_sql'})
        self.assertEqual(report['tasks']['code']['candidate']['attempts'],6)
        self.assertEqual(report['tasks']['document']['baseline']['attempts'],12)
        self.assertAlmostEqual(report['tasks']['code']['rate_change_pct'],12.728,places=2)
        self.assertAlmostEqual(report['tasks']['document']['time_saved_pct'],4.264,places=2)
        self.assertEqual(report['tasks']['holdout_sql']['candidate']['passed'],18)
        self.assertEqual(report['tasks']['holdout_sql']['baseline']['passed'],15)
        self.assertIsNone(report['tasks']['holdout_sql']['baseline']['seconds'])
        self.assertIsNone(report['tasks']['holdout_sql']['rate_change_pct'])
        self.assertEqual(report['tasks']['holdout_sql']['same_problems'],6)
        self.assertEqual(report['tasks']['holdout_sql']['comparable_problems'],5)
        self.assertEqual(report['tasks']['holdout_sql']['lower_median_wait'],4)
        self.assertIsNone(report['accounting']['drawdown']['baseline_seconds'])
        i=next(i for i,r in enumerate(rows) if r['label']=='lengths-2-installed-p7')
        for update in (dict(seed=123456),dict(excluded='power'),dict(task_hash='mismatch')):
            altered=list(rows)
            altered[i]=dict(rows[i],**update)
            with self.assertRaises(ValueError):
                build(altered,blocks)
        with self.assertRaises(ValueError):
            build(rows[:i]+rows[i+1:],blocks)
        altered=copy.deepcopy(blocks)
        next(b for b in altered if b['label']=='lengths-2-installed-p7')['drafts']=6
        with self.assertRaises(ValueError):
            build(rows,altered)

    def test_reuse_requires_fresh_matched_pairs_and_long_gate_keeps_the_miss(self):
        from results import load, samples
        from scorecard import build
        rows,blocks=samples(load(Path(__file__).with_name('runs')/'ledger.jsonl'))
        review=build(rows,blocks)
        a,b=review['document_reuse']
        self.assertEqual(a['matched_questions'],3)
        self.assertAlmostEqual(a['fresh_seconds'],104.707,places=2)
        self.assertAlmostEqual(a['reused_seconds'],6.506,places=2)
        self.assertAlmostEqual(b['reused_seconds'],5.956,places=2)
        self.assertTrue(93<a['time_saved_pct']<94)
        speed=review['long_code']
        self.assertEqual([x['passed'] for x in speed],[True,False,True])
        self.assertAlmostEqual(speed[1]['tps30'],638/30)
        self.assertGreater(speed[1]['elapsed'],max(speed[0]['elapsed'],speed[2]['elapsed']))
        i=next(i for i,r in enumerate(rows) if r['label']=='guidefacts-1-installed-base' and r['cached'])
        for update in (dict(cached=0),dict(answer_sha256='incorrect'),dict(task_hash='mismatch'),
                       dict(prompt_tokens=1),dict(seed=123),dict(passed=False)):
            altered=rows.copy()
            altered[i]=dict(rows[i],**update)
            with self.assertRaises(ValueError):
                build(altered,blocks)
        with self.assertRaises(ValueError):
            build([r for r in rows if r['task']!='speed'],blocks)

    def test_quick_profile_counts_and_pins(self):
        from results import load,samples
        from scorecard import build
        rows,blocks=samples(load(Path(__file__).with_name('runs')/'ledger.jsonl'))
        panel=build(rows,blocks)['profiles']
        self.assertEqual(panel['current']['code_review']['passed'],12)
        self.assertAlmostEqual(panel['current']['code_review']['server_tok_s'],44.94,places=2)
        self.assertAlmostEqual(panel['smaller']['reference_fresh']['seconds'],99.325,places=2)
        for task,n in {'code':6,'document':6,'holdout_sql':6,'code_review':6}.items():
            self.assertEqual(panel['quick'][task]['attempts'],n)
            self.assertEqual(panel['quick'][task]['passed'],n)
        self.assertAlmostEqual(panel['quick']['code']['server_tok_s'],42.71,places=2)
        self.assertAlmostEqual(panel['quick']['document']['server_tok_s'],43.463,places=2)
        self.assertAlmostEqual(panel['quick']['code_review']['seconds'],12.051,places=2)
        self.assertNotIn('reference_fresh',panel['quick'])
        altered=[dict(b,effort='medium') if b['label']=='reviewset-3-installed-low7ub256' else b for b in blocks]
        with self.assertRaises(ValueError):
            build(rows,altered)
        changed=[dict(r,task_hash='nonmatching') if r['label']=='focused-7-installed-low7ub256' else r for r in rows]
        with self.assertRaises(ValueError):
            build(changed,blocks)


