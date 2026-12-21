from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run as r


class Roster(unittest.TestCase):
    def test_only_the_authorized_panels(self):
        self.assertEqual(sum(len(v[1]) for v in r.ORDER.values()),31)
        self.assertEqual([v[0] for v in r.ORDER.values()].count('full'),1)
        self.assertEqual(r.ORDER['nfirst'][1],(r.B,r.L,r.Q,r.L,r.B))
        self.assertEqual(r.ORDER['nsecond'],r.ORDER['nfirst'])
        self.assertEqual(r.ORDER['nbatch'][1],(r.B,r.U,r.B))
        self.assertEqual(r.ORDER['nfull'][1],(r.C,))
        self.assertEqual(r.ORDER['nedit'][1],(r.B,r.E,r.B))
        self.assertEqual(r.ORDER['nread'][1],(r.B,r.U,r.B))
        self.assertEqual(len(set(r.labels())),31)
        for key, (suite,names,budget) in r.ORDER.items():
            self.assertIn(suite,r.METHODS)
            self.assertTrue(0<budget<=7200)
            for name in names:
                config=r.compare.choose(name)[1]
                self.assertFalse(config.probabilistic)
                self.assertEqual((config.drafts,config.vision,config.kv),(7,True,'f16'))

    def test_fail_closed_and_no_second_attempt(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            r.admit('nfirst',out)
            self.assertRaises(RuntimeError,r.admit,'nfull',out)
            (out/'configs').mkdir()
            (out/'configs/nfirst-1-installed-base.json').touch()
            self.assertRaises(RuntimeError,r.admit,'nfirst',out)
            self.assertRaises(ValueError,r.admit,'other',out)
            for i in range(36): (out/'configs'/f'item-{i}.json').touch()
            self.assertRaises(RuntimeError,r.admit,'nsecond',out)

    def test_known_queries_are_only_compared_by_exact_hash(self):
        index=r.prior_index()
        self.assertFalse(r.classify(index,'unknown','unknown')[0])
        results=[(k,v) for k,v in index.items() if v[0] is False]
        self.assertTrue(results)
        self.assertTrue(any(v[0] for v in index.values()))
        for pair,match in index.items():
            self.assertEqual(r.classify(index,*pair),match)
            self.assertFalse(r.classify(index,'0'*64,pair[1])[0])

    def test_stop_rule_uses_monotonic_budget_not_speed_target(self):
        self.assertTrue(r.another([],1800))
        self.assertTrue(r.another([65]*19,142))
        self.assertFalse(r.another([65]*20,500))
        self.assertFalse(r.another([120],130))
        self.assertFalse(r.another([65]*5,115))

    def test_no_inference_without_checks(self):
        with patch.object(r.compare,'execute') as call, patch.dict(r.os.environ,{},clear=True):
            self.assertRaises((ValueError,RuntimeError),r.start,'nfirst')
            call.assert_not_called()

    def test_bad_power_proof_must_never_close_as_ok(self):
        with patch.object(r.Guarded,'event') as emit:
            server=object.__new__(r.Trial)
            server.label='nfirst-1-installed-base'
            server.series=[]
            with self.assertRaisesRegex(RuntimeError,'load_test_insufficient'):
                server.event('end',status='ok',why='',stopped=True)
            self.assertEqual(emit.call_args.kwargs['status'],'void')
            self.assertEqual(emit.call_args.kwargs['why'],'load_test_insufficient')

    def test_mandatory_cutoff_and_competing_activity(self):
        from unittest.mock import patch
        import safety
        from test_safety import pack
        state=dict(ac=True,serious=False,profile=0,battery_pct=80,pressure=1,swapouts=7,
                   physical=64*safety.GIB,driver=0,nonreclaim=16*safety.GIB,competing=True,load=0)
        with (patch.dict(r.os.environ,{'M1_GUARD_PORTS':'5000','M1_LIMIT':'420','M1_STOP_AT':'0'}),
              patch.object(safety,'snapshot',return_value=state),patch.object(safety,'battery',return_value=pack()),
              patch.object(safety,'active_connections',return_value=False),patch.object(safety,'listeners',return_value={5000:1})):
            with self.assertRaisesRegex(RuntimeError,'competing_load'): safety.preflight()
            state['competing']=False
            with self.assertRaisesRegex(RuntimeError,'insufficient_time'): safety.preflight()
            r.os.environ['M1_STOP_AT']=str(int(r.time.time())+1000)
            self.assertEqual(safety.preflight(),{5000:1})
