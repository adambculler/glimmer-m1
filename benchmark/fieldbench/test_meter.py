import importlib.util
import unittest


class StreamTests(unittest.TestCase):
    def test_excludes_first_token_and_uses_usage_not_chunk_count(self):
        self.assertIsNotNone(importlib.util.find_spec('meter'), 'meter missing')
        from meter import Stream
        stream = Stream('demo')
        stream.add(0.05, {'model': 'demo', 'choices': [{'delta': {'role': 'assistant'}}]})
        stream.add(1, {'model': 'demo', 'choices': [{'delta': {'reasoning_content': 'A thought'}}]})
        stream.add(2, {'model': 'demo', 'choices': [{'delta': {'content': 'an answer'}}]})
        stream.add(3, {'choices': [{'finish_reason': 'stop', 'delta': {}}],
                       'usage': {'completion_tokens': 17, 'prompt_tokens': 80},
                       'timings': {'cache_n': 0, 'predicted_n': 17, 'draft_n': 23, 'draft_n_accepted': 12}})
        metrics = stream.metrics(3, True)
        self.assertEqual((1, 2, 8), (metrics['ttft'], metrics['visible'], metrics['tps']))
        self.assertEqual('an answer', stream.answer)
        self.assertNotIn('thought', str(metrics))
        self.assertEqual(metrics['accepted'], 12)
        self.assertEqual(metrics['drafted'], 23)
        self.assertTrue(callable(getattr(stream, 'recount', None)))
        counted = stream.recount(lambda text: len(text.split()))
        self.assertEqual(2, counted['retoken_answer'])
        self.assertEqual(2, counted['retoken_reason'])
        self.assertNotIn('thought',str(counted))
        for key, invalid in [('cache_n', 7), ('predicted_n', 800)]:
            prev = stream.timings[key]
            stream.timings[key] = invalid
            with self.assertRaises(ValueError):
                stream.metrics(3, True)
            stream.timings[key] = prev
        with self.assertRaises(ValueError):
            Stream('demo').metrics(2, True)
        with self.assertRaises(ValueError):
            Stream('demo').add(1, {'model': 'other'})
        with self.assertRaises(ValueError):
            stream.metrics(3, False)

    def test_channel_diagnostic_does_not_change_the_guard(self):
        from meter import Stream
        text=' '.join('word'+str(i) for i in range(120))
        s=Stream('m')
        s.add(.1,dict(model='m',choices=[dict(delta={'reasoning_content':text+' '+text})]))
        s.add(.5,dict(choices=[dict(finish_reason='stop',delta={'content':text})],
                      usage=dict(prompt_tokens=100,completion_tokens=700)))
        measures=s.metrics(1.,True)
        self.assertTrue(measures['looping'])
        self.assertFalse(measures['answer_repetition'])
        self.assertFalse(measures['reason_repetition'])
        self.assertNotIn('word99',str(measures))

    def test_progress_summarizes_no_text(self):
        from meter import Stream
        s=Stream('demo')
        self.assertIsNone(s.checkpoint(3))
        for t,n in [(2,1),(30,845),(32.1,904)]:
            s.add(t,{'model':'demo','choices':[{'delta':{'reasoning_content':'nothing to retain'}}],
                     'timings':{'predicted_n':n}})
        self.assertEqual(s.checkpoint(32.1),{'seconds':32.1,'predicted':904,'answer_started':False})
        self.assertIsNone(s.checkpoint(46))
        s.add(50,{'model':'demo','choices':[{'delta':{'content':'yes'}}],'timings':{'predicted_n':1435}})
        self.assertTrue(s.checkpoint(62.2)['answer_started'])
