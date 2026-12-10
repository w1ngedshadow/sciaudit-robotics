from __future__ import annotations
import json, sys
from .paper_loader import load_paper

def validate(paper_path: str, inputs_path: str, manual_path: str) -> list[str]:
    paper = load_paper(paper_path); bids = {b["bid"] for b in paper["blocks"]}; errors=[]; ids=set()
    claims=[]; labels=[]
    for line in open(inputs_path, encoding="utf-8"):
        if line.strip():
            x=json.loads(line); claims.append(x)
            if x["instance_id"] in ids: errors.append("duplicate instance_id")
            ids.add(x["instance_id"])
    for line in open(manual_path, encoding="utf-8"):
        if line.strip():
            x=json.loads(line); labels.append(x)
            if x["verdict"] not in {"warranted","overclaimed","contradicted","insufficient"}: errors.append("bad verdict")
            if not 0 <= x["confidence"] <= 1: errors.append("bad confidence")
            errors.extend(f"missing evidence {b}" for b in x["evidence"] if b not in bids)
    if {x["instance_id"] for x in claims} != {x["instance_id"] for x in labels}: errors.append("input/manual ids differ")
    return errors

if __name__ == "__main__":
    errs=validate(*sys.argv[1:]); print("OK" if not errs else "\n".join(errs)); raise SystemExit(bool(errs))
