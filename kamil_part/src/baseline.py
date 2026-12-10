"""One-pass baseline. Uses an API only when configured; otherwise returns a transparent draft."""
from __future__ import annotations
import json, os
from urllib.request import Request, urlopen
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
    context = "\n\n".join(f"[{x['bid']}] {x['text']}" for x in evidence)
    prompt = f"""Classify the claim using only the evidence. Return JSON only with keys verdict, confidence, evidence, explanation. Verdict must be one of warranted, overclaimed, contradicted, insufficient.\nClaim: {claim['claim']['text']}\nEvidence:\n{context}"""
    payload = json.dumps({"model": model or os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "temperature": 0, "response_format": {"type": "json_object"}, "messages": [{"role": "system", "content": "You are a careful scientific fact checker."}, {"role": "user", "content": prompt}]}).encode()
    req = Request(os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1/chat/completions"), data=payload, headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}", "Content-Type": "application/json"})
    with urlopen(req, timeout=90) as response:
        result = json.loads(response.read())
    answer = json.loads(result["choices"][0]["message"]["content"])
    raw_confidence = answer.get("confidence", 0)
    if isinstance(raw_confidence, str):
        raw_confidence = {"high": 0.9, "medium": 0.6, "low": 0.3}.get(raw_confidence.lower(), 0.0)
    confidence = max(0.0, min(1.0, float(raw_confidence)))
    return {"instance_id": claim["instance_id"], "method": "baseline", "verdict": answer["verdict"], "confidence": confidence, "evidence": answer.get("evidence", [x["bid"] for x in evidence]), "explanation": answer.get("explanation", ""), "context_bids": [x["bid"] for x in evidence], "model": model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")}

def run(input_path: str, paper_path: str, output_path: str):
    from .paper_loader import load_paper
    paper = load_paper(paper_path)
    claims = [json.loads(line) for line in open(input_path, encoding="utf-8") if line.strip()]
    with open(output_path, "w", encoding="utf-8") as out:
        for claim in claims: out.write(json.dumps(predict(claim, paper), ensure_ascii=False) + "\n")
