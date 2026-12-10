import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from run import main, run_agent
from scripts.robustness import run_settings
from src.agent import PLAN, REVIEW
from src.validation import ROOT, read_jsonl, record_index


class DemoModel:
    url = "http://localhost/test"
    model = "test-fixture"

    def __init__(self, fail_on_call=None):
        self.fail_on_call = fail_on_call
        self.calls = 0

    def ask(self, prompt, context):
        self.calls += 1
        if self.calls == self.fail_on_call:
            raise ValueError("simulated interruption")
        if prompt == PLAN:
            return {"checks": ["Check accuracy"], "search_terms": ["accuracy"]}
        if prompt == REVIEW:
            return {"prediction": context["draft"], "review_note": "Confirmed in Table 1."}
        return {"instance_id": context["instance_id"], "verdict": "warranted",
                "confidence": 0.9, "predicted_eids": ["b003"], "issue_tags": [],
                "rationale_short": "Table 1 reports 82.0%."}


class ResumeTest(unittest.TestCase):
    def test_baseline_cli_passes_full_paper_once_and_rejects_bad_citations(self):
        source = ROOT / "data/examples/inputs.jsonl"
        claim = record_index(source, "input")["demo_01"]
        paper = json.loads((ROOT / claim["article_path"]).read_text("utf-8-sig"))
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "baseline.jsonl"
            args = ["--method", "baseline", "--input", str(source), "--output", str(output), "--log-dir", tmp]
            with patch("run.ChatModel", return_value=DemoModel()) as factory:
                model = factory.return_value
                with patch.object(model, "ask", wraps=model.ask) as ask:
                    self.assertEqual(main(args), 0)
                    self.assertEqual(ask.call_count, 1)
                    self.assertEqual(ask.call_args.args[1]["blocks"], paper["blocks"])
                saved = output.read_bytes()
                answer = record_index(output, "prediction")["demo_01"]
                with patch.object(model, "ask", return_value={**answer, "predicted_eids": ["missing"]}):
                    self.assertEqual(main(args), 1)
                self.assertEqual(output.read_bytes(), saved)

    def test_resume_reuses_only_completed_claims_from_the_same_experiment(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output = root / "inputs.jsonl", root / "result.jsonl"
            original = record_index(ROOT / "data/examples/inputs.jsonl", "input")["demo_01"]
            rows = [original, {**original, "instance_id": "demo_02"}]
            source.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            output.write_text("previous result", encoding="utf-8")
            with patch("run.ChatModel", return_value=DemoModel(fail_on_call=5)):
                with self.assertRaisesRegex(ValueError, "simulated"):
                    run_agent(source, output, root / "first")
            self.assertEqual(output.read_text("utf-8"), "previous result")
            log = next((root / "first").glob("*.jsonl"))
            second = DemoModel()
            with patch("run.ChatModel", return_value=second):
                self.assertEqual(run_agent(source, output, root / "second", log), 2)
            self.assertEqual(second.calls, 3)
            self.assertEqual(set(record_index(output, "prediction")), {"demo_01", "demo_02"})
            replay = next((root / "second").glob("*.jsonl"))
            events = [row for _, row in read_jsonl(replay)]
            self.assertEqual(sum(r["stage"] == "self_check" for r in events), 2)
            self.assertEqual(events[-1]["llm_calls"], 3)
            results = record_index(output, "prediction")
            self.assertEqual(run_settings(replay, results)["model"], second.model)
            with self.assertRaisesRegex(ValueError, "полному файлу"):
                run_settings(log, results)
            results["demo_01"]["confidence"] = 0.1
            with self.assertRaisesRegex(ValueError, "полному файлу"):
                run_settings(replay, results)
            changed_model = DemoModel()
            changed_model.model = "other-model"
            with patch("run.ChatModel", return_value=changed_model):
                with self.assertRaisesRegex(ValueError, "изменились"):
                    run_agent(source, output, root / "third", replay)
            self.assertEqual(changed_model.calls, 0)
