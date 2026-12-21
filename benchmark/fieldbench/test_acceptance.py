import unittest
import base64
import struct
import zlib


class GateTests(unittest.TestCase):
    def test_safe_image(self):
        from acceptance import panels_png
        raw=base64.b64decode(panels_png(),validate=True)
        self.assertTrue(raw.startswith(b'\x89PNG\r\n\x1a\n'))
        w,h=struct.unpack('>II',raw[16:24])
        start=raw.index(b'IDAT')
        n=struct.unpack('>I',raw[start-4:start])[0]
        rows=zlib.decompress(raw[start+4:start+4+n])
        self.assertEqual(h*(3*w+1),len(rows))
        self.assertEqual(bytes([0,0,255]),rows[1:4])
        self.assertEqual(bytes([255,255,0]),rows[-3:])

    def test_no_actual_function_dispatch(self):
        from acceptance import valid_call, RESULT
        valid={'type':'function','id':'sample','function':{'name':'lookup_shelf','arguments':'{"item":"maple"}'}}
        self.assertTrue(valid_call([valid]))
        for calls in ([],[valid,valid],[dict(valid,id='')],[dict(valid,type='shell')],
                      [dict(valid,function={'name':'other','arguments':'{}'})],
                      [dict(valid,function={'name':'lookup_shelf','arguments':'{"item":"maple","x":1}'})],
                      [dict(valid,function={'name':'lookup_shelf','arguments':'not json'})]):
            self.assertFalse(valid_call(calls))
        self.assertIsInstance(RESULT,str)

    def test_first_30s_not_delayed_by_hidden_markers(self):
        from meter import Stream
        s=Stream('test')
        for t,n in [(2,1),(2.1,3),(3,16),(31.95,650),(32.05,655),(35,687)]:
            s.add(t,dict(model='test',choices=[{'delta':{'content':'a' if n>=16 else ''}}],timings={'predicted_n':n}))
        s.add(36,dict(choices=[{'delta':{},'finish_reason':'stop'}],usage={'prompt_tokens':130,'completion_tokens':687}))
        result=s.metrics(36.1,True)
        self.assertEqual(result['tps30'],649/30)
        self.assertEqual(result['window']['end_count'],650)
        self.assertLess(result['window']['last_t'],32)
        self.assertGreater(result['window']['next_t'],32)
        s.trace=[(2.1,1),(32.5,5)]
        self.assertIsNone(s.metrics(36.1,True)['tps30'])
