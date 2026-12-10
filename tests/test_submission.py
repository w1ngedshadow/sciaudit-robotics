import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.check_submission import FILES, check
from src.validation import ROOT


class SubmissionTest(unittest.TestCase):
    def test_complete_team_then_missing_review_and_undocumented_change(self):
        examples = ROOT / "data/examples"

        def example(filename):
            return json.loads((examples / filename).read_text("utf-8"))

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Две синтетические статьи с шестью утверждениями каждая.
            files = {name: [] for name in ("inputs", "paper_sources", *FILES)}
            for paper_id, author, reviewer in [("A", "alice", "bob"), ("B", "bob", "alice")]:
                paper = dict(example("SYNTH_P01.json"), paper_id=paper_id)
                path = root / f"{paper_id}.json"
                path.write_text(json.dumps(paper), encoding="utf-8")
                files["paper_sources"].append(dict(example("paper_sources.jsonl"), paper_id=paper_id, version="demo"))
                for n in range(6):
                    instance = f"{paper_id}_{n}"
                    for name, rows in files.items():
                        if name == "paper_sources":
                            continue
                        row = dict(example(name + ".jsonl"), instance_id=instance)
                        if name == "inputs":
                            row.update(paper_id=paper_id, article_path=str(path))
                        elif name == "reviews":
                            row.update(author_id=author, reviewer_id=reviewer)
                        elif "annotator_id" in row:
                            row["annotator_id"] = author
                            if name == "final_annotations":
                                row["reviewer_id"] = reviewer
                        rows.append(row)

            def save():
                for name, rows in files.items():
                    (root / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")

            save()
            self.assertEqual(check(root), [])
            files["reviews"].pop()
            files["agent_corrected"][0]["supporting_eids"] = ["b004"]
            save()
            problems = "\n".join(check(root))
            self.assertIn("B_5", problems)
            self.assertIn("agent_corrected, A_0", problems)
