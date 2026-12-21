import unittest
from pathlib import Path
import safety as s


def battery(**change):
    b=dict(CurrentCapacity=80, MaxCapacity=100, Amperage=0, InstantAmperage=0,
           IsCharging=False, ExternalConnected=True, Voltage=12000, AtCriticalLevel=False,
           AdapterDetails={'Watts':140}, PowerTelemetryData=dict(SystemPowerIn=81100,
           SystemCurrentIn=2900, SystemVoltageIn=28100, PowerTelemetryErrorCount=0,
           SystemPowerInAccumulatorCount=500))
    return {**b,**change}


def pack(t=0,**changes):
    return {**s.numeric(battery()), 'age':t, 'ticks':100+t, 'swap':123, 'gpu':96, **changes}


class Safety(unittest.TestCase):
    def test_single_preflight_does_not_need_a_clock_or_load(self):
        self.assertEqual(s.issue([dict(s.numeric(battery()),swap=100)]),'')
        self.assertEqual(s.issue([dict(s.numeric(battery()),swap=100,ac=False)]),'magnetic_supply_or_reserve')

    def test_negative_pack_readings(self):
        for value in (-613,2**64-613,2**32-613):
            self.assertEqual(s.numeric(battery(InstantAmperage=value))['instant_ma'],-613)
        for value in (None,True,2**63,50000):
            with self.assertRaises(ValueError): s.numeric(battery(Amperage=value))
        with self.assertRaises(ValueError): s.numeric(battery(PowerTelemetryData={}))
        self.assertEqual(s.swap_used('total = 123M used = 11.23M free = 12M'),1123)
        with self.assertRaises(ValueError): s.swap_used('used = ?')

    def test_an_adapter_rating_is_not_a_power_test(self):
        seq=[pack(t) for t in range(0,91,2)]
        self.assertTrue(s.proved(seq))
        self.assertFalse(s.proved(seq[:15]))
        self.assertFalse(s.proved([{**x,'gpu':1} for x in seq]))
        self.assertFalse(s.proved([{**x,'ma':-700} for x in seq]))
        self.assertFalse(s.proved([{**x,'ticks':1} for x in seq]))
        self.assertFalse(s.proved([{**x,'mw':900} for x in seq]))
        self.assertFalse(s.proved([{**x,'pct':49} for x in seq]))
        for delta in [dict(pct=77),dict(watts=65),dict(ac=False),dict(swap=124),
                      dict(critical=True),dict(errors=1),dict(mw=0),dict(in_mv=12000)]:
            with self.subTest(delta=delta): self.assertTrue(s.issue(seq+[pack(92,**delta)]))

    def test_stop_on_sustained_not_isolated_current(self):
        self.assertEqual(s.issue([pack(),pack(2,ma=-500)]),'')
        self.assertEqual(s.issue([pack(t,ma=-600) for t in range(0,65,2)]),'sustained_discharge')
        self.assertEqual(s.issue([pack(t,instant_ma=-600) for t in range(0,65,2)]),'sustained_discharge')
        self.assertEqual(s.issue([pack(t,ticks=13) for t in range(0,65,2)]),'power_stale')
        self.assertEqual(s.issue([pack(t) for t in range(0,75,2)]),'')
        self.assertEqual(s.issue([pack(),pack(2,pct=79)]),'')

    def test_map_is_unambiguous(self):
        root=Path('/fixture')
        lines=['n'+str(root/x) for x in ('llama-server',s.METAL,'libllama-server-impl.dylib')]
        self.assertTrue(s.mapped(root,lines))
        self.assertFalse(s.mapped(root,lines[1:]))
        self.assertFalse(s.mapped(root,lines+['n/elsewhere/'+s.METAL]))
        self.assertFalse(s.mapped(root,lines+['n/elsewhere/libggml-cpu.1.3.0.dylib']))

    def test_all_protected_endpoints(self):
        # Invented parser inputs only. No processes or real connections.
        import safety as s
        self.assertEqual(s.ports('50001,50002'),(50001,50002))
        for sample in ('0','1,1','-1','','bad','65536'):
            with self.assertRaises(ValueError):
                s.ports(sample)
        record='p10\nf9\nn127.0.0.1:50001'
        self.assertEqual(s.owners(record,(50001,)),{50001:10})
        self.assertEqual(s.owners(record+'\np11\nf6\nn127.0.0.1:50002',(50001,50002)),
                         {50001:10,50002:11})
        self.assertRaises(ValueError,s.owners,record,(50001,50002))
        self.assertRaises(ValueError,s.owners,'p10\nf9\nn*:50001',(50001,))
        self.assertRaises(ValueError,s.owners,record+'\n'+record,(50001,))
