import unittest


class RecipeTests(unittest.TestCase):
    def test_single_recipe_and_fail_closed(self):
        from dataclasses import asdict
        from trial import Config
        from recipe import inventory
        cfg=Config(probabilistic=True)
        def start(run,conf=cfg,eng='llama.cpp-b13489'):
            return dict(event='start',engine=eng,label='case-'+run,run=run,
                        config=asdict(conf),normalized=conf.command('llama-server','WEIGHTS',50000))
        variants=[start('a'),start('b'),start('c',Config(context=16384,probabilistic=True)),
                  start('d',eng='llama.cpp-b13489+metal'),start('bad')]
        blocks=[dict(label=e['label'],run=e['run'],excluded='abort' if e['run']=='bad' else '',
                     stopped=True,status='ok') for e in variants]
        def sample(run,task,passed=True):
            return dict(run=run,event='gate',task=task,passed=passed,excluded='',
                        tps30=22.5,limit=None,syntax_only=True)
        events=variants+[dict(event='ready',run=e['run'],model='Muse-Glimmer-1.5-30B-INT4',
                              context=e['config']['context'],only_loopback=True) for e in variants]
        rows=[sample('a',task) for task in ['chat','reason','tool_request','tool_reply','vision','speed']]
        rows+=[sample('b','needle_half'),sample('b','needle_gate'),sample('b','needle_full',False),
               sample('c','needle_full'),sample('d','needle_full'),sample('bad','needle_full')]
        recipes=inventory(events,rows,blocks)
        self.assertEqual(len(recipes),3)
        r=recipes[0]
        self.assertEqual(r['blocks'],['case-a','case-b'])
        self.assertFalse(r['all_checks_observed_and_passed'])
        self.assertEqual(r['checks']['needle_full'],dict(attempts=1,passed=0))
        self.assertEqual(r['checks']['speed'],dict(attempts=1,passed=1))
        self.assertEqual(len(r['argv_sha256']),64)
        rows[8]['passed']=True
        self.assertTrue(inventory(events,rows,blocks)[0]['all_checks_observed_and_passed'])
        rows[5]['limit']=3072
        self.assertFalse(inventory(events,rows,blocks)[0]['all_checks_observed_and_passed'])
        variants[0]['normalized'][-1]='none'
        with self.assertRaisesRegex(ValueError,'launch'):
            inventory(events,rows,blocks)
