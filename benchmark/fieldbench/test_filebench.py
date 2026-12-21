import ast
from unittest import TestCase


class Files(TestCase):
    def test_cross_channel_copy_warning_can_be_inspected_but_never_promoted(self):
        from filebench import joint_only
        row=dict(finish='stop',looping=True,answer_repetition=False,reason_repetition=False)
        self.assertTrue(joint_only('copy_edit',True,row))
        self.assertFalse(joint_only('copy_edit',False,row))
        self.assertFalse(joint_only('sql',True,row))
        for change in (dict(answer_repetition=True),dict(reason_repetition=True),dict(finish='length'),
                       dict(looping=False),dict(reason_repetition=None)):
            self.assertFalse(joint_only('copy_edit',True,{**row,**change}))
        self.assertTrue(row['looping'])

    def test_exact_renames_and_inputs(self):
        from filebench import suite, check, FILES
        from integrity import requests
        known=requests()
        rows=list(suite())
        self.assertEqual([r[0] for r in rows],['sql','copy_edit']*3)
        self.assertEqual(len({r[2] for r in rows}),6)
        for task,key,seed,text,answer in rows:
            self.assertIn(('portfolio',task,seed),known)
            if task=='sql':
                self.assertEqual(known['portfolio',task,seed],known['practical',task,seed])
                self.assertIsNone(answer)
                self.assertFalse(check(task,answer,'SELECT 1'))
            else:
                original=text.split('\n\n',1)[1]
                self.assertNotEqual(answer,original)
                self.assertIn(key,FILES)
                self.assertTrue(ast.parse(answer).body)
                self.assertFalse(check(task,answer,original))
                self.assertTrue(check(task,answer,answer+'\n'))
                self.assertTrue(check(task,answer,'```python\n'+answer+'\n```'))
                self.assertFalse(check(task,answer,answer+'\n# extra'))
                self.assertFalse(check(task,answer,answer.replace('    ','  ')))
        with self.assertRaises(ValueError):
            check('unknown',None,'anything')
