import unittest


class Brackets(unittest.TestCase):
    def test_same_wave_adjacent_controls_no_hidden_regressions(self):
        from brackets import assess, matched
        def run(i,mode,rate,lag,**kw):
            engine='engine-v0'
            block=dict(label=f'case-{i}-installed-{mode}',run=str(i),context=8192,engine=engine,excluded='',startup=1,
                       driver_peak_gib=13,nonreclaim_peak_gib=26,host_samples=57,swapout_growth_pages=0,
                       first=i*20,last=i*20+10,attempted=6,graded=6,stopped=True,status='ok',wired_peak_gib=12,
                       drafts=7 if mode=='base' else 5)
            block.update(kw)
            rows=[]
            for task in ['code','document']:
                for n in [1,2,3]:
                    rows.append(dict(task=task,label=block['label'],event='sample',suite='screen',run=str(i),
                               task_hash=task+str(n),seed=n,passed=True,excluded=block['excluded'],
                               server_tps=rate,tps=rate*1.01,prompt_tps=100,elapsed=lag,visible=lag-.25,ttft=.5))
            return block,rows
        def compare(*triplet):
            blocks,groups=zip(*triplet)
            return assess([r for g in groups for r in g],list(blocks))
        a,b,c=run(1,'base',31,3),run(2,'altered',37,2.5),run(3,'base',32,3)
        good=compare(a,b,c)
        self.assertEqual(len(good),2)
        self.assertTrue(all(r['protected_gain'] for r in good))
        self.assertAlmostEqual(good[0]['server_tps_pct'],100*(37/32-1))
        self.assertAlmostEqual(good[0]['elapsed_pct'],100*(1-2.5/3))
        # Do not mistake a win on medians for fewer seconds on each problem.
        b[1][1]['elapsed']=4
        b[1][1]['answer_sha256']='different'
        rows=a[1]+b[1]+c[1]
        blocks=[a[0],b[0],c[0]]
        pairs=matched(rows,assess(rows,blocks))
        self.assertEqual(len(pairs),6)
        self.assertEqual(sum(p['sooner'] for p in pairs),5)
        self.assertAlmostEqual(pairs[1]['elapsed_pct'],100*(1-4/3))
        self.assertTrue(pairs[1]['faster_decode'])
        self.assertIsNone(pairs[1]['same_visible_answer'])
        for r in rows:
            r.setdefault('answer_sha256','same')
        pairs=matched(rows,assess(rows,blocks))
        self.assertEqual(sum(p['same_visible_answer'] for p in pairs),5)
        b[1][1]['elapsed']=2.5
        b[1][1]['passed']=False
        self.assertEqual(matched(rows,assess(rows,blocks)),[])
        self.assertTrue(all(not r['eligible'] for r in compare(a,b,c)))
        for other in [run(2,'altered',37,3.2),run(2,'altered',37,2.5,startup=1.08),
                      run(2,'altered',37,2.5,driver_peak_gib=14),run(2,'altered',38,2,excluded='swap'),
                      run(2,'altered',38,2,context=4096)]:
            self.assertTrue(all(not r['protected_gain'] for r in compare(a,other,c)))
        mid=run(2,'altered',37,2.5)
        mid[1][2]['task_hash']='different'
        self.assertTrue(all(not r['eligible'] for r in compare(a,mid,c)))
        mid[0]['label']='another-2-installed-altered'
        self.assertEqual(compare(a,mid,c),[])

    def test_distinguish_input_savings_from_generation_and_keep_regressions(self):
        from pathlib import Path
        from brackets import assess
        from results import load, samples
        rows,blocks=samples(load(Path(__file__).with_name('runs')/'ledger.jsonl'))
        def candidate(data=rows,runs=blocks):
            return next(r for r in assess(data,runs) if r['candidate']=='smaller-2-installed-ub256'
                        and r['task']=='document')
        record=candidate()
        self.assertFalse(record['protected_gain'])
        self.assertTrue(record['input_gain'])
        self.assertTrue(record['input_protected'])
        self.assertGreater(record['prompt_tps_pct'],6)
        self.assertFalse(any(r['input_gain'] for r in assess(rows,blocks) if r['candidate'].startswith('batch-')))
        i=next(i for i,r in enumerate(rows) if r['label']==record['candidate'] and r['task']=='document')
        for update in (dict(answer_sha256='different'),dict(cached=100),dict(prompt_tokens=123),
                       dict(passed=False),dict(generated=0)):
            changed=rows.copy()
            changed[i]=dict(rows[i],**update)
            self.assertFalse(candidate(changed)['input_gain'])
        slowed=[dict(r,startup=100) if r['label']==record['candidate'] else r for r in blocks]
        self.assertFalse(candidate(runs=slowed)['input_protected'])
        self.assertTrue(candidate(runs=slowed)['input_gain'])

