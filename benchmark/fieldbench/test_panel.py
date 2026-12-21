import importlib.util
import unittest


class PromptTests(unittest.TestCase):
    def test_seeds_scores_and_edit(self):
        self.assertIsNotNone(importlib.util.find_spec('panel'), 'panel missing')
        from panel import cases, grade, document, edit_source, edit_result
        a, b = cases('screen'), cases('screen')
        self.assertEqual(a,b)
        self.assertEqual([p[0] for p in a], ['code','document']*3)
        self.assertGreater(len(document()),11000)
        self.assertEqual(len(set(p[1] for p in a)),6)
        self.assertTrue(grade('document', 'Definitions|Redistribution|Accepting Warranty or Additional Liability'))
        self.assertFalse(grade('document', 'Definitions|Redistribution|Liability'))
        self.assertTrue(grade('code','def clamp(value, lo, hi):\n    return min(hi, max(value, lo))'))
        self.assertTrue(grade('code','```python\ndef clamp(value, lo, hi):\n    return max(lo, min(value, hi))\n```'))
        for s in ['def clamp(value, lo, hi): return 5','def clamp(value,lo,hi): return max(value,lo)',
                  'def clamp(value,lo,hi): import os; return max(lo,min(value,hi))',
                  'def clamp(value,lo,hi): return __import__("sys").exit()']:
            self.assertFalse(grade('code',s))
        self.assertTrue(grade('edit',edit_result()))
        self.assertFalse(grade('edit',edit_source()))
        self.assertNotEqual(grade('edit',edit_result()+'\n# extraneous'),True)
        self.assertEqual([r[0] for r in cases('practical')], ['sql','edit']*3)
        self.assertFalse(grade('sql','SELECT 1'))
