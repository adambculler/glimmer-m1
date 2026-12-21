import unittest
from unittest.mock import patch
import receipt
from test_safety import pack


class Receipt(unittest.TestCase):
    def test_no_machine_names_or_port_numbers(self):
        measurements=dict(physical=64<<30,driver=1<<30,nonreclaim=20<<30,serious=False,
                          ac=True,battery_pct=80,pressure=1,profile=0,load=0,competing=True,swapouts=0)
        with (patch.object(receipt,'snapshot',return_value=measurements),
              patch.object(receipt,'battery',return_value=pack()),
              patch.object(receipt,'listeners',return_value={49153:12345})):
            result=receipt.observe((49153,))
            self.assertFalse(result['may_start'])
            self.assertEqual(result['stop'],'competing_load')
            self.assertEqual(result['listeners'],1)
            self.assertNotIn('49153',str(result))
            self.assertNotIn('12345',str(result))
            measurements['competing']=False
            self.assertTrue(receipt.observe((49153,))['may_start'])
            measurements['load']=25
            self.assertFalse(receipt.observe((49153,))['may_start'])

    def test_do_not_treat_low_reserve_as_ready(self):
        measurements=dict(physical=64<<30,driver=1<<30,nonreclaim=18<<30,serious=False,
                          ac=True,battery_pct=55,pressure=1,profile=0,load=1,competing=False,swapouts=0)
        with (patch.object(receipt,'snapshot',return_value=measurements),
              patch.object(receipt,'battery',return_value=pack(pct=55)),
              patch.object(receipt,'listeners',return_value={49153:12345})):
            self.assertFalse(receipt.observe((49153,))['may_start'])
