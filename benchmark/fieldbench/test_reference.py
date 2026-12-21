import unittest


class ReferenceTests(unittest.TestCase):
    def test_fresh_and_reused_inputs_match(self):
        from reference import requests, guide
        self.assertGreater(len(guide()),50000)
        fresh,followup = requests('fresh'), requests('pairs')
        self.assertEqual(len(fresh),3)
        self.assertEqual(len(followup),6)
        self.assertEqual(fresh,followup[::2])
        self.assertCountEqual(fresh,[(i,False,text) for i,cache,text in followup[1::2]])
        self.assertTrue(all(cache for i,cache,text in followup[1::2]))
        for left,right in zip(followup,followup[1:]):
            self.assertNotEqual(left[0],right[0])
            self.assertEqual(left[2][:49000],right[2][:49000])
            self.assertIn(guide(),left[2])
        with self.assertRaises(ValueError):
            requests('typo')

    def test_reference_exactness(self):
        from reference import correct, guide
        self.assertTrue(correct(0,'4|79|72\n'))
        self.assertFalse(correct(0,'4|79|79'))
        self.assertTrue(correct(1,'Block Comments|Inline Comments|Documentation Strings'))
        self.assertFalse(correct(1,'Block Comments|Inline Comments|Documentation'))
        block=guide().split('Block Comments\n--------------\n\n',1)[1].split('\n\nInline Comments',1)[0]
        self.assertTrue(correct(2,block))
        self.assertFalse(correct(2,block.lower()))
        self.assertFalse(correct(2,block.replace('  ',' ')))
        with self.assertRaises(ValueError):
            correct(5,block)
