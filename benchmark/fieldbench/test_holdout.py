import unittest


class Holdout(unittest.TestCase):
    def test_accept_reference_and_fail_subtle_errors(self):
        from holdout import TASKS, verify
        cases={
            'balance':('SELECT id,branch,SUM(cents) OVER (PARTITION BY branch ORDER BY id) FROM journal WHERE posted=1 ORDER BY id', 'posted=1','posted>=0'),
            'cancelled':('SELECT branch,category,count(*) FROM journal WHERE posted=1 GROUP BY branch,category HAVING sum(cents)=0 AND min(cents)<0 AND max(cents)>0 ORDER BY branch,category', ' AND min(cents)<0 AND max(cents)>0',''),
            'latest':('WITH r AS (SELECT *,row_number() over(partition by branch,category order by id desc) AS n FROM journal WHERE posted=1) SELECT branch,category,id,cents FROM r WHERE n=1 AND cents<0 ORDER BY branch,category', 'posted=1','posted=1 AND cents<0'),
            'drawdown':('WITH bal AS (SELECT id,branch,sum(cents) OVER (PARTITION BY branch ORDER BY id) AS s FROM journal WHERE posted=1), peak AS (SELECT branch,s,max(s) OVER (PARTITION BY branch ORDER BY id) AS p FROM bal) SELECT branch,max(max(0,p)-s) FROM peak GROUP BY branch ORDER BY branch', 'max(0,p)','p'),
            'unposted':('SELECT branch,count(*),sum(cents) FROM journal GROUP BY branch HAVING sum(posted)=0 ORDER BY branch', 'sum(posted)=0','min(posted)=0'),
            'ties':('WITH r AS (SELECT *,rank() OVER(PARTITION BY branch ORDER BY abs(cents) DESC) AS n FROM journal WHERE posted=1) SELECT branch,id,cents FROM r WHERE n=1 ORDER BY branch,id', 'rank()','row_number()'),
        }
        self.assertEqual(list(cases),list(TASKS))
        for task,(correct,text,bug) in cases.items():
            self.assertTrue(verify(task,correct),task)
            self.assertFalse(verify(task,correct.replace(text,bug)),task)
            self.assertFalse(verify(task,correct+'; SELECT 1'),task)

    def test_nonidentifying_failure_reasons(self):
        from holdout import diagnose
        ref='SELECT id,branch,SUM(cents) OVER (PARTITION BY branch ORDER BY id) FROM journal WHERE posted=1 ORDER BY id'
        self.assertEqual(diagnose('balance',ref),'passed')
        self.assertEqual(diagnose('balance','No SQL'),'format')
        self.assertEqual(diagnose('balance','SELECT 1'),'fixture_1')
        self.assertEqual(diagnose('balance','SELECT random()'),'denied')
        self.assertEqual(diagnose('balance','SELECT FROM bad'),'sqlite')
        self.assertEqual(diagnose('balance','SELECT 1; SELECT 2'),'sqlite')

    def test_restricted_and_reproducible(self):
        from holdout import verify, suite, cases
        self.assertEqual(list(cases()),list(cases()))
        self.assertEqual(5,len(list(cases())))
        self.assertEqual(6,len(set(text for key,seed,text in suite())))
        for bad in ['DROP TABLE journal','PRAGMA table_info(journal)', 'SELECT load_extension(\'x\')',
                    'SELECT printf(\'hi\')','WITH a AS(SELECT 3) DELETE FROM journal',
                    'SELECT * FROM sqlite_master','SELECT randomblob(2097152)','SELECT * FROM journal; SELECT 2']:
            self.assertFalse(verify('ties',bad))
        with self.assertRaises(ValueError):
            verify('bad_task','SELECT 2')
