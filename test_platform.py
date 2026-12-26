import unittest
from unittest.mock import patch
import classroom as c
import teacher as t

class Platform(unittest.TestCase):
    def setUp(self):
        self.task=c.builtin("01_scores","zh-Hant")
        self.reports=[c.read_json(f) for f in sorted((c.ROOT/'evaluation/raw').glob('*.json'))]
        self.rows=[dict(parent=self.task["id"],id=d["run_id"],name=d['submission'][:-3],**c.brief(d)) for d in self.reports if d['task']=='01_scores']

    def test_means_and_counts(self):
        s=c.summary(self.rows+[dict(name='S99',status='pending')])
        self.assertEqual((s['count'],s['valid'],s['mean']),(7,6,35))
        self.assertEqual(s['counts']['T07'],['S04','S06','S08','S14'])
        self.assertEqual(s['help'],['S03','S04','S08','S14'])

    def test_reject_bad_weight(self):
        with self.assertRaises(ValueError):
            c.custom({'weights':[61,14,10,10,5]})

    def test_reference_and_custom(self):
        body=dict(title="平方",assignment="輸入整數輸出平方",guidance="依公式評分",
                  weights=[50,20,10,15,5],reference="print(int(input())**2)",
                  cases=[dict(stdin=str(i),expected_stdout=str(i*i)) for i in range(10)])
        task=c.custom(body)
        self.assertEqual(task['per_case'],5)
        body['cases'][0]['expected_stdout']='1'
        with self.assertRaisesRegex(ValueError,'T01'):
            c.custom(body)

    def test_upload_validation(self):
        with patch.object(c,'group',return_value=[]),patch.object(c,'store') as store:
            for name,src in [('a.txt','x'),('../a.py','pass'),('a.py','x'*16385)]:
                with self.assertRaises(ValueError):
                    c.schedule(self.task,[dict(name=name,source=src)])
            store.assert_not_called()

    def test_duplicate_rejected_together(self):
        with patch.object(c,'group',return_value=[]),patch.object(c,'store') as store:
            with self.assertRaises(ValueError):
                c.schedule(self.task,[dict(name='a.py',source='pass')]*2)
            store.assert_not_called()

    def test_scope_and_history(self):
        self.assertEqual(t.resolve('那他呢？',self.rows,[dict(tool='student',target='S04')],{}),('student','S04'))
        self.assertEqual(t.resolve('班上這份作業表現如何？',self.rows,[],{'tool':'student','target':'12345'}),('overview',''))
        self.assertEqual(t.resolve('請更改成績',self.rows,[],{}),('outside',''))
        self.assertEqual(t.resolve('他們的錯誤一樣嗎？',self.rows,[dict(tool="common",target="T07")],{}),("compare","T07"))
        self.assertEqual(t.resolve('這次大家考得怎樣',self.rows,[],{'tool':'overview'}),('overview',''))

    def test_missing_model_keeps_verified_stats(self):
        with patch.object(t,'group',return_value=[]),patch.object(t,'jobs_for',return_value=self.rows),patch.object(t,'save',side_effect=lambda k,d,parent:d),patch.object(t,'choose',side_effect=ConnectionError()):
            m=t.chat(self.task,'平均功能分','sample')
            self.assertFalse(m['model_ok'])
            self.assertIn('35.0/60',m['answer'])

    def test_boundary_hint(self):
        self.assertIn('及格人數',c.diagnosis(self.task,self.reports[2]))

    def test_runner_limits(self):
        from grade import execute
        case=dict(stdin='',expected_stdout='')
        self.assertEqual(execute("print('x'*17000)",case)['status'],'output_limit')
        self.assertEqual(execute("import os; assert os.getuid()==65534; assert 'GRADER_OLLAMA_URL' not in os.environ",case)['status'],'pass')

    def test_confirm_guards(self):
        row=self.rows[0]
        req=dict(id=row['id'],revision=0,run=row['run'],comment='正確',why='測試覆核',points=[15,11,10,5])
        with patch.object(c,'load',side_effect=lambda k,key:row if k=='job' else self.task),patch.object(c,'save'):
            with self.assertRaises(ValueError):
                c.confirm(req)
            req['points'][1]=10
            self.assertEqual(c.confirm(req),100)
            with self.assertRaises(ValueError):
                c.confirm(req)
