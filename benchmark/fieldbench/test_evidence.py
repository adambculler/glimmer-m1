import unittest


class Evidence(unittest.TestCase):
    def test_read_only_counters(self):
        from metal_runner import turn_counters
        raw=('extra material\nllm_turn_stats session_id=<scratch> reason=cold prompt_tokens=154 '
             'reused_prompt_tokens=0 prefilled_prompt_tokens=154 completion_tokens=79 prefill_ms=1427.6 '
             'prefill_tok_s=120.8 decode_ms=2457.5 decode_tok_s=32.1 total_ms=3885.1 finish=stop\n')
        self.assertEqual(turn_counters(raw,154,79),dict(native_prefill_tps=120.8,native_decode_tps=32.1,
                                                      native_prefill_ms=1427.6,native_decode_ms=2457.5))
        self.assertEqual(turn_counters('',154,79),{})
        self.assertEqual(turn_counters(raw,154,59),{})
        self.assertEqual(turn_counters(raw,1,79),{})
        self.assertEqual(turn_counters(raw.replace('reused_prompt_tokens=0','reused_prompt_tokens=8'),154,79),{})

    def test_progress_only_allowlisted_numbers(self):
        from trial import progress
        self.assertIsNone(progress({}))
        self.assertIsNone(progress(dict(prompt_progress={'processed':10,'total':2})))
        self.assertIsNone(progress(dict(prompt_progress={'processed':None,'total':10})))
        got=progress(dict(prompt_progress={'processed':250,'total':500,'cache':0,'time_ms':3152.1,'text':'other'}))
        self.assertEqual(got,{'processed':250,'total':500,'cache':0,'time_ms':3152.1})

    def test_brief_log_no_content_and_no_repeated_traffic(self):
        from trial import brief
        self.assertEqual(brief('host','one',dict(load=90)),None)
        self.assertEqual(brief('sample','one',dict(grade=True,answer='avoid',task='sql')),'one sample pass')
        self.assertEqual(brief('gate','one',dict(grade=False)),'one gate fail')
        self.assertEqual(brief('progress','one',dict(processed=1024,total=2048)),'one input 1024/2048')
        self.assertEqual(brief('generation_progress','one',dict(seconds=30.42,predicted=550)),
                         'one generation 30s 550 tokens')
        self.assertEqual(brief('generation_progress','one',dict(seconds=31,predicted=None)),
                         'one generation 31s')
        self.assertEqual(brief('end','one',dict(status='ok',why='avoid')),'one end ok')
        self.assertEqual(brief('end','one',dict(status='other')),'one end interrupted')
        self.assertIsNone(brief('error','one',dict(why='avoid')))

    def test_error_classes_no_raw_output(self):
        from trial import error_classes
        self.assertEqual(error_classes('GET /health HTTP/1.1 200\n'),[])
        self.assertEqual(error_classes('OSError: cannot allocate memory\nlogin hidden\nValueError: context length not supported'),
                         ['allocation','context','invalid_value'])
        self.assertNotIn('text',str(error_classes('ValueError: text')))
