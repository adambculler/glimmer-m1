from copy import deepcopy
import unittest
from pathlib import Path
import validate as v


class Integrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events=v.load(v.CORE/'runs/ledger.jsonl')

    def test_pinned_roster(self):
        self.assertEqual(v.frozen(),35)
        self.assertEqual(len(v.roster()),31)
        self.assertEqual(v.roster()['nfull-1-clean-low7ub256'][0],'full')

    def test_prior_exact_retrieval_linkage_and_negatives(self):
        links=v.history_links(self.events)
        self.assertEqual([x['input'] for x in links],[131002,222731])
        self.assertTrue(all(x['expected']==x['observed'] for x in links))
        bad=[deepcopy(e) for e in self.events if e['label'].startswith(('widehalf','widegate'))]
        for kind,field,value in [('mapped','sha256','0'*64),('placement','positions',[.1,.3,.9]),
                                 ('ready','context',16384),('gate','cached',200),('gate','limit',600),
                                 ('start','normalized',[]),('gate','stripped_sha256','0'*64),
                                 ('end','status','void')]:
            with self.subTest(field=field):
                row=next(e for e in bad if e['event']==kind)
                original=row[field]
                row[field]=value
                self.assertRaises(ValueError,v.history_links,bad)
                row[field]=original

    def test_source_signatures_match_the_prior_panels(self):
        index=v.signatures()
        n=0
        eligible={b['run'] for b in v.samples(self.events)[1] if not b['excluded']}
        for e in self.events:
            if e['event']!='sample' or e['run'] not in eligible:continue
            key=e.get('suite'),e['task'],e.get('seed')
            if key in index:
                self.assertEqual(index[key],e['task_hash'])
                n+=1
        self.assertEqual(n,516)
        self.assertEqual(len([k for k in index if k[0]=='bounded']),6)

    def test_empty_missing_and_unknown(self):
        self.assertEqual(v.validate([],[]),([],[]))
        self.assertRaises(ValueError,v.validate,self.events,[])
        self.assertRaises(ValueError,v.validate,[],['not-on-roster'])
        self.assertRaises(ValueError,v.validate,[],[next(iter(v.roster()))]*2)
        self.assertEqual(v.validate([],['nfirst-1-installed-base']),([],[]))

    def test_failures_are_not_a_positive_gate(self):
        key='nfull-1-clean-low7ub256'
        rows=[dict(e,label=key) for e in self.events if e['label'].startswith('widefull-')]
        requests,blocks=v.validate(rows,[key])
        self.assertEqual(requests,[])
        self.assertEqual(blocks[0]['excluded'],'competing_load')
        rows[-1].update(why='',status='ok')
        self.assertRaises(ValueError,v.validate,rows,[key])
        self.assertRaises(ValueError,v.validate,rows[:-1],[key])

    def test_seed_order(self):
        self.assertEqual(v.expected('facts'),[4510,4513,4511,4510,4513,4511])
        self.assertEqual(v.expected('copy_audit'),[1701,7510,1711,7511,1721,7512])
        self.assertEqual(v.expected('reading'),[1701,1711,1721,4510,4511,4513])

    def test_program_grade_is_replayable(self):
        check=v.problems.check('cartons','def solve(x, y): return -(-x//y)')
        v.check_expression(dict(subtask='cartons',check=check,unexpected_calls=False,
                                grade=True,looping=False,finish='stop'))
        check['cases'][0]=False
        self.assertRaises(ValueError,v.check_expression,dict(subtask='cartons',check=check,
            unexpected_calls=False,grade=True,looping=False,finish='stop'))
