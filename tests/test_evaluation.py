import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.robustness import check_inputs, check_layout, compare, format_paper
from scripts.score import review_time_lines, score
from src.validation import ROOT, read_paper, record_index


def save_rows(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


class EvaluationTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        examples = ROOT / "data/examples"
        self.input = record_index(examples / "inputs.jsonl", "input")["demo_01"]
        self.raw = record_index(examples / "agent_raw.jsonl", "prediction")["demo_01"]
        self.gold = record_index(examples / "final_annotations.jsonl", "annotation")["demo_01"]
        self.corrected = record_index(examples / "agent_corrected.jsonl", "annotation")["demo_01"]

    def test_format_preserves_rows_and_metadata(self):
        source, copy = self.root / "source.json", self.root / "copy.json"
        original = {"paper_id": "P", "title": "Trial", "blocks": [
            {"bid": "t1", "kind": "table", "text": "Method | Value\nA | 10\nB | 20"},
            {"bid": "p1", "kind": "text", "text": "First sentence. Second sentence."}
        ]}
        source.write_text(json.dumps(original), encoding="utf-8")
        self.assertEqual(format_paper(source, copy), 2)
        self.assertEqual(format_paper(source, copy), 2)
        changed = read_paper(copy)
        check_layout(original, changed)
        changed["blocks"][0]["text"] = changed["blocks"][0]["text"].replace("\n", " ", 1)
        with self.assertRaisesRegex(ValueError, "строки таблицы"):
            check_layout(original, changed)

    def test_variant_pair_and_stability_metrics(self):
        source, formatted = self.root / "paper.json", self.root / "formatted.json"
        paper = read_paper(ROOT / self.input["article_path"])
        paper["blocks"][0]["text"] += " First result. Second result."
        source.write_text(json.dumps(paper), encoding="utf-8")
        format_paper(source, formatted)
        original = {**self.input, "article_path": str(source)}
        save_rows(self.root / "source.jsonl", [original])
        paraphrase = deepcopy(original)
        paraphrase.update(instance_id="para")
        paraphrase["claim"]["text"] = "Method Z scores 82.0% on Dataset A."
        variants = [paraphrase, {**original, "instance_id": "fmt", "article_path": str(formatted)}]
        save_rows(self.root / "inputs.jsonl", variants)
        pairs = [{"source_instance_id": "demo_01", "variant_instance_id": vid, "transformation": transform,
                  "semantic_equivalence_checked": False, "checked_by": None}
                 for vid, transform in [("fmt", "article_format"), ("para", "claim_paraphrase")]]
        save_rows(self.root / "manifest.jsonl", pairs)
        manifest = check_inputs(self.root / "source.jsonl", self.root)
        with self.assertRaisesRegex(ValueError, "минимум 8"):
            check_inputs(self.root / "source.jsonl", self.root, ready=True)
        originals = {"demo_01": self.raw}
        answers = {v: {**self.raw, "instance_id": v} for v in manifest}
        answers["para"].update(verdict="insufficient", predicted_eids=[])
        lines = compare(manifest, originals, answers, {"demo_01": self.gold})
        self.assertIn("  Accuracy после: 0/1 (0.0%)", lines)
        self.assertIn("  Набор ссылок совпал: 1/1 (100.0%)", lines)
        del answers["para"]
        with self.assertRaisesRegex(ValueError, "расходится"):
            compare(manifest, originals, answers, {"demo_01": self.gold})

        # Восемь подтверждённых перефразировок, оформление проверено по самим статьям.
        ids = range(8)
        save_rows(self.root / "source.jsonl", [{**original, "instance_id": f"src{i}"} for i in ids])
        save_rows(self.root / "inputs.jsonl", [{**v, "instance_id": f"{v['instance_id']}{i}"}
                                                for i in ids for v in variants])
        for pair in pairs:
            if pair["transformation"] == "claim_paraphrase":
                pair.update(semantic_equivalence_checked=True, checked_by="reviewer")
        save_rows(self.root / "manifest.jsonl", [
            {**p, "source_instance_id": f"src{i}", "variant_instance_id": f"{p['variant_instance_id']}{i}"}
            for i in ids for p in pairs
        ])
        self.assertEqual(len(check_inputs(self.root / "source.jsonl", self.root, ready=True)), 16)

    def test_shared_time_is_reported_once_and_excluded_from_per_method_average(self):
        logdir = self.root / "logs/paper"
        logdir.mkdir(parents=True)
        session = {"measurement_scope": "session_total", "instance_ids": ["one"], "paper_id": "P",
                   "annotator_id": "author", "methods": ["llm", "agent"], "responses_per_method": 1,
                   "human_minutes": 5}
        (logdir / "human_review_time.json").write_text(json.dumps(session), encoding="utf-8")
        row = {"method": "agent_corrected", "annotator_id": "author", "human_minutes": 2}
        with patch("scripts.score.ROOT", self.root):
            lines = review_time_lines({"one": row, "two": {**row, "human_minutes": 4}})
        self.assertEqual(len(lines), 2)
        self.assertIn("общий замер 5 мин (llm, agent вместе, ответов: 2)", lines[0])
        self.assertIn("4 мин, примеров: 1", lines[1])

    def test_holdout_and_human_changes(self):
        paths = {name: self.root / f"{name}.jsonl" for name in ("gold", "raw", "corrected", "inputs")}
        save_rows(paths["inputs"], [self.input, {**self.input, "instance_id": "x", "paper_id": "SECOND"}])
        for key, row in [("gold", self.gold), ("raw", self.raw), ("corrected", self.corrected)]:
            addition = {**row, "instance_id": "x"}
            if key == "raw":
                addition.update(predicted_eids=["b002"], verdict="contradicted")
            save_rows(paths[key], [addition, row])
        lines = score(paths["gold"], paths["raw"], inputs=paths["inputs"],
                      paper_id="SECOND", corrected_path=paths["corrected"])
        self.assertIn("Accuracy вердикта: 0/1 (0.0%)", lines)
        self.assertIn("Человек изменил вердикт: 1/1 (100.0%)", lines)
        self.assertIn("Добавлено ссылок: 1, удалено: 1", lines)
        save_rows(paths["gold"], [{**self.gold, "review_status": "disputed"}, {**self.gold, "instance_id": "x"}])
        with self.assertRaisesRegex(ValueError, "Требуется совместное решение"):
            score(paths["gold"], paths["raw"])
        self.assertIn("demo_01", score(paths["gold"], paths["raw"], include_disputed=True)[0])
        other = score(paths["gold"], paths["raw"], inputs=paths["inputs"], paper_id="SECOND")
        self.assertTrue(other[0].startswith("Accuracy"))
        save_rows(paths["raw"], [self.raw])
        with self.assertRaisesRegex(ValueError, "Пропущены"):
            score(paths["gold"], paths["raw"], inputs=paths["inputs"], paper_id="SECOND")
