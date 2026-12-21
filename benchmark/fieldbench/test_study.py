import importlib.util
import unittest


class SelectionTest(unittest.TestCase):
    def test_variants(self):
        self.assertIsNotNone(importlib.util.find_spec('study'), 'study interface missing')
        import study
        from trial import Config
        import dataclasses
        cases = {'plain':{'drafts':0},'d3':{'drafts':3},'p7':{'probabilistic':True},
                 'low7':{'effort':'low'}, 'edit7':{'ngram':True}, 'ub256':{'ubatch':256},
                 'low7ub256':{'effort':'low','ubatch':256},
                 'ub128':{'ubatch':128},'narrow':{'context':16384},'base':{}}
        for code, changes in cases.items():
            self.assertEqual(study.variant(code), dataclasses.replace(Config(),**changes))
        with self.assertRaises(ValueError):
            study.variant('../../unexpected')
        self.assertTrue(hasattr(study,'output_cap'))
        self.assertEqual(1536, study.output_cap('sql'))
        self.assertEqual(1536, study.output_cap('edit'))
        self.assertEqual(512, study.output_cap('document'))

    def test_trial_combinations_keep_the_other_knobs_fixed(self):
        from study import variant
        from dataclasses import replace
        for length in (5,7,8,11,15):
            standard=variant('p'+str(length))
            for suffix,delta in [('edit',dict(ngram=True)),('low',dict(effort='low')),
                                 ('ub128',dict(ubatch=128)),('ub256',dict(ubatch=256)),
                                 ('ub1024',dict(ubatch=1024)),('ub2048',dict(ubatch=2048)),
                                 ('small',dict(context=16384)),('q8',dict(kv='q8_0'))]:
                self.assertEqual(variant('p'+str(length)+suffix),replace(standard,**delta))
        for invalid in ('p0','p999999','p7editlow','p3foo','p08','p7;'):
            with self.assertRaises(ValueError):
                variant(invalid)

    def test_reading_has_one_warmup_and_two_registered_triplets(self):
        from unittest.mock import patch
        import reference
        from panel import cases
        self.assertIn('reading', reference.PANELS)
        self.assertEqual(len(cases('coding')),3)
        self.assertEqual([i for i,reuse,_ in reference.requests('single') if not reuse],[0,1,3])
        # Trace the plan only: do not create fake server responses or measurements.
        with patch.object(reference,'measure') as code, patch.object(reference,'warm') as warm, \
                patch.object(reference,'requests',return_value=[]) as questions:
            marker=object()
            reference.measure_guide(marker,'reading')
            code.assert_called_once_with(marker,'coding')
            warm.assert_not_called()
            questions.assert_called_once_with('single')
            reference.measure_guide(marker,'facts')
            warm.assert_called_once_with(marker)
            questions.assert_called_with('facts')

