"""Проверка этапов агента на синтетической статье без вызова внешней модели."""

import unittest
from unittest.mock import Mock

from src.agent import PLAN, REVIEW, VERIFY, check_claim
from src.validation import ROOT, read_paper, read_records


class AgentTest(unittest.TestCase):
    def setUp(self):
        examples = ROOT / "data/examples"
        self.record = next(read_records(examples / "inputs.jsonl", "input"))[1]
        self.paper = read_paper(examples / "SYNTH_P01.json")
        self.plan = {"checks": ["Check Method Z accuracy on Dataset A."],
                     "search_terms": ["Method Z", "accuracy", "Dataset A"]}
        self.draft = {
            "instance_id": "demo_01", "verdict": "contradicted", "confidence": 0.6,
            "predicted_eids": ["b003"], "issue_tags": ["numerical_inconsistency"],
            "rationale_short": "The accuracy is 79.5%.",
        }
        self.final = {
            **self.draft, "verdict": "warranted", "issue_tags": [],
            "rationale_short": "Table 1 reports 82.0% for Method Z on Dataset A.",
        }
        self.review = {"prediction": self.final, "review_note": "79.5% belongs to Baseline R."}

    def test_self_check_receives_original_evidence_and_can_change_draft(self):
        ask = Mock(side_effect=[self.plan, self.draft, self.review])
        log_step = Mock()
        answer = check_claim(self.record, self.paper, ask, log_step)
        stages = [call.args[0] for call in ask.call_args_list]
        self.assertEqual(stages, [PLAN, VERIFY, REVIEW])
        context = ask.call_args_list[-1].args[1]
        self.assertEqual(context["draft"]["verdict"], "contradicted")
        table = next(block for block in context["blocks"] if block["bid"] == "b003")
        self.assertIn("Baseline R = 79.5%", table["text"])
        self.assertEqual(answer, self.final)
        self.assertEqual([call.args[0] for call in log_step.call_args_list],
                         ["analysis", "retrieval", "verification", "self_check"])

    def test_final_cannot_cite_existing_block_outside_retrieval(self):
        self.paper["blocks"].append({"bid": "extra", "text": "XYZ", "kind": "text"})
        self.final["predicted_eids"] = ["extra"]
        ask = Mock(side_effect=[self.plan, self.draft, self.review])
        with self.assertRaisesRegex(ValueError, "extra"):
            check_claim(self.record, self.paper, ask, Mock())

    def test_flat_self_check_preserves_the_actual_model_response(self):
        ask = Mock(side_effect=[self.plan, self.draft, self.final])
        log_step = Mock()
        answer = check_claim(self.record, self.paper, ask, log_step)
        self.assertEqual(answer, self.final)
        event = log_step.call_args.args[1]
        self.assertEqual(event["response_format"], "flat")
        self.assertIsNone(event["review_note"])
        self.assertIn("verdict", event["changed_fields"])
        self.assertEqual(ask.call_count, 3)

    def test_flat_self_check_rejects_bad_evidence_and_incomplete_predictions(self):
        for invalid in ({**self.final, "predicted_eids": ["missing"]},
                        {k:v for k,v in self.final.items() if k != "instance_id"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                check_claim(self.record, self.paper, Mock(side_effect=[self.plan, self.draft, invalid]), Mock())

    def test_empty_retrieval_allows_insufficient(self):
        self.paper["blocks"] = [{"bid": "extra", "text": "XYZ", "kind": "text"}]
        self.final.update(verdict="insufficient", predicted_eids=[],
                          issue_tags=["evidence_missing_or_incomplete"],
                          rationale_short="No accuracy results are available.")
        self.review["review_note"] = "The draft cites an unavailable block."
        ask = Mock(side_effect=[self.plan, self.draft, self.review])
        answer = check_claim(self.record, self.paper, ask, Mock())
        self.assertEqual(answer["verdict"], "insufficient")
        self.assertEqual(ask.call_args_list[-1].args[1]["unknown_eids"], ["b003"])
