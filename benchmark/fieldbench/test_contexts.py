from unittest import TestCase


class WindowStats(TestCase):
    def test_prefix_suffix_are_disjoint_observed_spans(self):
        from contexts import spans
        def tick(n,ms):
            return dict(processed=n,total=1000,time_ms=ms,cache=0)
        pts=[tick(n,ms) for n,ms in [(12,117),(258,2580),(516,5340),(745,8000),(990,12600),(1000,13100)]]
        s=spans(pts,1000)
        self.assertEqual(s['early']['end'],258)
        self.assertEqual(s['late']['start'],745)
        self.assertAlmostEqual(s['early']['tps'],100.)
        self.assertAlmostEqual(s['late']['tps'],50.)
        self.assertIsNone(spans([pts[0],pts[-1]],1000))
        self.assertIsNone(spans(pts[:-1],1000))
        self.assertIsNone(spans([],1000))
        for change in (dict(total=999),dict(cache=8),dict(processed=123),dict(time_ms=45),
                       dict(processed=1100),dict(processed=258),dict(time_ms=float('nan'))):
            with self.assertRaises(ValueError):
                spans(pts[:2]+[{**pts[2],**change}]+pts[3:],1000)

    def test_charge_is_optional_and_never_inferred(self):
        from contexts import charge
        self.assertIsNone(charge([{},{}]))
        self.assertIsNone(charge([dict(battery_pct=None)]))
        self.assertEqual(charge([dict(battery_pct=i) for i in (67,62,63)]),dict(first=67,last=63,low=62))
        for bad in (16,101,False,None):
            with self.assertRaises(ValueError):
                charge([dict(battery_pct=58),dict(battery_pct=bad),{}])
        with self.assertRaises(ValueError):
            charge([dict(battery_pct=15)])

    def test_bundled_journal_is_not_combined_across_contexts(self):
        from pathlib import Path
        from results import load
        from contexts import report
        events=load(Path(__file__).parent/'runs'/'ledger.jsonl')
        pilot=[e for e in events if e['label'].startswith('ctx16k-')]
        result=report(pilot)
        self.assertEqual(len(result),3)
        self.assertEqual([r['point'] for r in result],['half','gate','full'])
        self.assertEqual([r['positions'] for r in result],[e['positions'] for e in pilot if e['event']=='placement'])
        self.assertEqual([r['prompt_tokens'] for r in result],[8129,13870,15284])
        self.assertTrue(all(r['context']==16384 and r['charge'] is None for r in result))
        self.assertTrue(all(r['passed'] for r in result))
        # A late abort excludes even previously recorded correct answers in that lifetime.
        aborted=pilot[:-1]+[dict(pilot[-1],status='void',why='competing_load')]
        self.assertTrue(all(not r['passed'] and r['excluded']=='competing_load' for r in report(aborted)))
        with self.assertRaises(ValueError):
            report(pilot[:-1])
        bad=[dict(e,cache=1) if e['event']=='progress' else e for e in pilot]
        with self.assertRaises(ValueError):
            report(bad)
