import unittest
import importlib.util


class RealCodeTest(unittest.TestCase):
    def test_readonly_query_grader(self):
        self.assertIsNotNone(importlib.util.find_spec('workload'), 'longer code task missing')
        from workload import check_query
        valid = '''WITH totals AS (
          SELECT branch, category, SUM(cents) AS net
          FROM journal WHERE posted = 1 GROUP BY branch, category
        ), ranked AS (
          SELECT branch, category, net,
          ROW_NUMBER() OVER (PARTITION BY branch ORDER BY net DESC, category ASC) AS rn
          FROM totals
        ) SELECT branch, category, net FROM ranked WHERE rn <= 2 ORDER BY branch, rn'''
        self.assertTrue(check_query(valid))
        self.assertTrue(check_query('```sql\n'+valid+';\n```'))
        for broken in (valid.replace('posted = 1','1=1'),valid.replace('<= 2','= 1'),
                       valid.replace('category ASC','category DESC'),valid.replace('SUM','MAX'),
                       valid+'; DROP TABLE journal', 'ATTACH DATABASE \'x\' AS ext',
                       'PRAGMA compile_options', 'SELECT 1','DELETE FROM journal',
                       'SELECT randomblob(30000) FROM journal', 'SELECT load_extension(\'no\')'):
            self.assertFalse(check_query(broken))
