"""Independent fixed answers for the code-review panel. No model calls or code execution."""
import unittest


class Review(unittest.TestCase):
    def test_known_outputs_and_registered_inputs(self):
        import codecheck
        from integrity import requests, signature
        expected={
            'reversals':'3|305|33',    # unmatched entries 10, 11, 12
            'snapshot':'125|211|136',  # the old mapping still shares A but not B
            'rounding':'70|72|70',
            'cutoff':'60|145|75|85',
            'segments':'6|55|39',      # consecutive sums 18, 8, 5, -8, 8, 8
            'fanout':'9|270|180',      # multiplicities 2, 1, 2, 1, 3
        }
        cases=codecheck.cases()
        self.assertEqual(len(cases),6)
        self.assertEqual({name:key for name,_,_,key in cases},expected)
        self.assertEqual(len({seed for _,seed,_,_ in cases}),6)
        known=requests()
        for name,seed,text,key in cases:
            self.assertNotIn(key,text)
            self.assertIn('print('+name+'())',text)
            self.assertEqual(known['traces','code_review',seed],signature(seed,text,2048))
            self.assertTrue(codecheck.exact(key+'\n',key))
            for bad in (key+'|0','The answer: '+key,'```'+key+'```',key.replace('|',', ')):
                self.assertFalse(codecheck.exact(bad,key))

    def test_reference_identity_not_model_output(self):
        from trial import digest
        import codecheck
        name,seed,text,key=codecheck.cases()[0]
        from integrity import expected_reviews
        self.assertEqual(expected_reviews()[seed],(name,digest(key)))
        self.assertEqual(len(expected_reviews()),6)
