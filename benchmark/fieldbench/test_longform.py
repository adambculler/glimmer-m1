import unittest
import re


class LongTests(unittest.TestCase):
    def test_arbitrary_lengths_and_positions(self):
        from longform import build, target, within
        count=lambda x:len(x.split())
        for window in (16384,262144):
            for point in ('half','gate','full'):
                goal=target(window,point)
                text,answer,detail=build(count,window,point,7145)
                self.assertTrue(within(window,point,count(text)+155))
                self.assertLess(count(text)+155+768,window)
                self.assertLess(abs(count(text)+155-goal),170)
                self.assertEqual(len(set(answer.split('|'))),3)
                self.assertEqual(len(detail['positions']),3)
                for phrase,where,expected in zip(answer.split('|'), detail['positions'],(.1,.5,.9)):
                    self.assertEqual(text.count(phrase),1)
                    self.assertLess(abs(where-expected),.02)
                    self.assertLess(abs(count(text.split(phrase)[0])/count(text)-expected),.02)
                self.assertEqual(answer,build(count,window,point,7145)[1])
                self.assertNotEqual(answer,build(count,window,point,7147)[1])
        self.assertFalse(within(262144,'gate',24000))
        self.assertFalse(within(262144,'full',262144))
        with self.assertRaises(ValueError):
            target(262144,'wrong')

    def test_exact_no_substring(self):
        from longform import exact
        self.assertTrue(exact('c|q|m\n','c|q|m'))
        self.assertFalse(exact('c|q|m.','c|q|m'))
        self.assertFalse(exact('c|m|q','c|q|m'))

    def test_no_hidden_poison_and_guarded_counts(self):
        from longform import build
        with self.assertRaises(ValueError):
            build(lambda _:0,16384,'gate',1)
        count=lambda x:len(re.findall(r'\w+|[^\s\w]',x))
        text,answer,detail=build(count,16384,'full',34)
        self.assertNotIn('http',text)
        self.assertGreater(detail['body_tokens'],14000)
        self.assertLess(detail['body_tokens'],15360)
