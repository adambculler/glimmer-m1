import unittest
import problems as p


class Answers(unittest.TestCase):
    def test_solutions_and_hidden_cases(self):
        # Trusted reference formulas never enter the prompt.
        formulas = ('(x+y-1)//y', '(1 if x>=0 else -1)*((2*abs(x)+y)//(2*y))',
                    '12-(x-y+12)%24', 'x if abs(x)>=abs(y) else y',
                    '2*x+min(x,y)+min(x,2*y)', 'max(0,min(5,x+y)-max(-3,x))')
        self.assertEqual(len(p.TASKS), len(formulas))
        for (key, seed, prompt), formula in zip(p.questions(), formulas, strict=True):
            with self.subTest(key=key):
                self.assertNotIn(formula, prompt)
                self.assertGreaterEqual(len(p.TASKS[key][1]), 6)
                score = p.check(key, 'def solve(x, y): return ' + formula)
                self.assertEqual(score['verdict'], 'pass', score)
                self.assertTrue(all(p.replay(key, score['tree'])))
                self.assertEqual(len(score['cases']), len(p.TASKS[key][1]))

    def test_no_host_execution_or_unreviewed_syntax(self):
        for text in ['x.__class__', 'x if True else print(y)', 'x if x else str(y)',
                     'open(x)', 'lambda: 5', 'x**y', 'x[0]', '0.5', 'True',
                     'x << 9999999', '[x]*y', 'x or y', 'x # ' + 'a'*1200,
                     '4; print(0)', '10**50000', '+'.join(['x']*90)]:
            with self.subTest(text=text[:20]):
                self.assertEqual(p.check('cartons', 'def solve(x, y): return '+text)['verdict'], 'format')
        for text in ['@other\ndef solve(x, y): return x', 'def solve(x, y=1): return x',
                     'def solve(x, y): return 1//0', 'def solve(x, y): return x*x*x*x',
                     'def solve(x, y): return x>y', 'def solve(x, y): return x\nimport sys']:
            self.assertNotEqual(p.check('cartons', text)['verdict'], 'pass')

    def test_adversarial_misses_count(self):
        v=p.check('nearest', 'def solve(x, y): return (2*x+y)//(2*y)')
        self.assertTrue(v['cases'][0])
        self.assertEqual(v['verdict'], 'wrong')
        self.assertIn(False, v['cases'])
        self.assertRaises(ValueError,p.replay,'nearest',['read','x'])
        self.assertRaises(ValueError,p.replay,'nearest',True)
        self.assertRaises(ValueError,p.replay,'nearest',['if',1,2,['read','x']])

    def test_math_failures_are_answers_not_crashes(self):
        self.assertEqual(p.check('cartons','def solve(x, y): return y//x')['verdict'],'arithmetic')
        self.assertEqual(p.check('cartons','def solve(x, y): return 10000*10000*10000*10000*10000')['verdict'],'arithmetic')
