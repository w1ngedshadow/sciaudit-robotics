"""One-pass baseline. Uses an API only when configured; otherwise returns a transparent draft."""
from __future__ import annotations
import json, os
from .retrieval import retrieve

def _load_local_env() -> None:
    """Load OPENAI_API_KEY from an untracked local .env file if present."""
    env_path = os.getenv("KAMIL_ENV_FILE", ".env")
    try:
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    except FileNotFoundError:
        pass

_load_local_env()

VERDICTS = {"warranted", "overclaimed", "contradicted", "insufficient"}
def predict(claim: dict, paper: dict, model: str | None = None) -> dict:
    evidence = retrieve(claim["claim"], paper["blocks"])
    # The offline path is deliberately conservative and records the exact context shown.
    if not os.getenv("OPENAI_API_KEY"):
        return {"instance_id": claim["instance_id"], "method": "baseline", "verdict": "insufficient", "confidence": 0.2, "evidence": [x["bid"] for x in evidence], "explanation": "Offline draft: an LLM key was not configured; human review is required.", "context_bids": [x["bid"] for x in evidence]}
    raise NotImplementedError("Connect the selected provider here; preserve the predictions schema and context_bids.")

def run(input_path: str, paper_path: str, output_path: str):
    from .paper_loader import load_paper
    paper = load_paper(paper_path)
    claims = [json.loads(line) for line in open(input_path, encoding="utf-8") if line.strip()]
    with open(output_path, "w", encoding="utf-8") as out:
        for claim in claims: out.write(json.dumps(predict(claim, paper), ensure_ascii=False) + "\n")
