from __future__ import annotations
import json, sys
from .paper_loader import load_paper

def validate(paper_path: str, inputs_path: str, manual_path: str) -> list[str]:
    paper = load_paper(paper_path); bids = {b["bid"] for b in paper["blocks"]}; errors=[]; ids=set()
    claims=[]; labels=[]
    for line in open(inputs_path, encoding="utf-8"):
        if line.strip():
            x=json.loads(line); claims.append(x)
            if not isinstance(x.get("claim"), dict) or not x["claim"].get("text"): errors.append("claim must be an object with text")
            if not x.get("article_path"): errors.append("missing article_path")
            if x["instance_id"] in ids: errors.append("duplicate instance_id")
            ids.add(x["instance_id"])
    for line in open(manual_path, encoding="utf-8"):
        if line.strip():
            x=json.loads(line); labels.append(x)
            required={"method","supporting_eids","rationale","annotator_id","reviewer_id","changes_from_raw","review_status","human_minutes"}
            errors.extend(f"missing manual field {k}" for k in required if k not in x)
            if x["verdict"] not in {"warranted","overclaimed","contradicted","insufficient"}: errors.append("bad verdict")
            if not isinstance(x.get("human_minutes"), (int, float)) or x["human_minutes"] < 0: errors.append("bad human_minutes")
            errors.extend(f"missing evidence {b}" for b in x.get("supporting_eids", []) if b not in bids)
    if {x["instance_id"] for x in claims} != {x["instance_id"] for x in labels}: errors.append("input/manual ids differ")
    return errors

if __name__ == "__main__":
    errs=validate(*sys.argv[1:]); print("OK" if not errs else "\n".join(errs)); raise SystemExit(bool(errs))
