import io
import logging
import unittest


class NativeMetrics(unittest.TestCase):
    def test_only_raw_numbers_leave_handler(self):
        from meta_stats import emit_metrics
        from metal_runner import turn_counters
        out=io.StringIO()
        record=logging.LogRecord('fixture',logging.INFO,'',1,'llm_turn_stats session_id=%s ',
            ('disallowed','free text',125,0,125,88,1000.,125.,2000.,44.,3000.,'ok'),None)
        emit_metrics(record,out)
        v=out.getvalue()
        self.assertNotIn('disallowed',v)
        self.assertNotIn('free text',v)
        self.assertEqual(44,turn_counters(v,125,88)['native_decode_tps'])
        self.assertEqual({},turn_counters(v,125,87))
        for arg in ('non-numeric',-2,True,float('nan'),float('inf')):
            record.args=(*record.args[:6],arg,*record.args[7:])
            emit_metrics(record,out)
        record.msg='llm_turn_error'
        emit_metrics(record,out)
        self.assertEqual(v,out.getvalue())

    def test_launcher_is_isolated(self):
        import os
        from unittest.mock import patch
        from metal_runner import MetalSession,MetaConfig
        with patch.dict(os.environ,M1_ENGINE='/bin/muse-inference',M1_MODELS='/models'):
            s=MetalSession(MetaConfig(),'local')
            c=s.command()
        self.assertEqual(c[0],'/bin/python')
        self.assertEqual(c[1],'-I')
        self.assertTrue(c[2].endswith('meta_stats.py'))
        self.assertEqual(c[3:],s.cfg.command('muse-inference','/models',s.port)[1:])
