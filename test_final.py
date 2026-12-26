import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from app import agent



class FinalTests(unittest.TestCase):
    def test_only_format(self):
        row=dict(status="wrong_output",expected_stdout="0 0.00 0\n", actual_stdout="0 0.0 0\n")
        self.assertTrue(agent.decimal_format_only("01_scores",row))
        self.assertFalse(agent.decimal_format_only("03_words",row))
        for text in ["0 0.1 0", "0 0.0 1", "0,0.0,0", "0 0.00 0\n\n", ""]:
            self.assertFalse(agent.decimal_format_only("01_scores",dict(row,actual_stdout=text)))

    def test_no_checks_preserves_function(self):
        row=dict(status="wrong_output",case_id="T01")
        job=dict(assignment="",rubric=[],source="pass",probe_ids=[],max_checks=0)
        with patch.object(agent,"event"),patch.object(agent,"call_tool",return_value=[row]),patch.object(agent,"ask") as ask:
            result=agent.evaluate(job)
        ask.assert_not_called()
        self.assertEqual(result["status"],"needs_review")
        self.assertNotIn("total",result)

    def test_model_down(self):
        job=dict(assignment="",rubric=[],source="pass",probe_ids=[],max_checks=2)
        cases=[dict(status="pass",case_id=f"T{i:02}") for i in range(1,11)]
        with patch.object(agent,"event"),patch.object(agent,"call_tool",return_value=cases),patch.object(agent,"ask",side_effect=ConnectionError("offline")):
            result=agent.evaluate(job)
        self.assertEqual(result["status"],"pending")
        self.assertEqual(result["functional_points"],60)
        self.assertNotIn("total",result)

    def test_crash_even_with_deduction(self):
        maxima=dict(main_algorithm=15,boundary=9,specification=9,readability=5)
        draft={k:dict(points=n,evidence="L1",reason="Review this line.") for k,n in maxima.items()}
        row=dict(case_id="T02",status="runtime_error",stdin="",detail="ValueError")
        with patch.object(agent,"event"),patch.object(agent,"ask",return_value=dict(action="keep",criterion="boundary")):
            r=agent.finish_grade(dict(task="03_words",language="en"),dict(source=["L1: pass"],checked_evidence=[]),
                 dict(functional_points=0,official_passes=0),row,[row],maxima,["L1","T02"],{},draft,"")
        self.assertEqual(r["flags"][0]["code"],"edge_interrupted")
        self.assertEqual(r["total"],38)

