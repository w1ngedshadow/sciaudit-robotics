"""Deterministic lexical evidence retrieval. Manual labels are never consulted."""
from __future__ import annotations
import re
from collections import Counter

STOP = set("the a an and or of to in on for with under across from is are was were this that our their by as at be it its into than most all current these those".split())
def _terms(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9π]+", text.lower()) if len(t) > 2 and t not in STOP]

def retrieve(claim: str, blocks: list[dict], top_k: int = 8) -> list[dict]:
    if isinstance(claim, dict):
        claim = claim.get("text", "")
    q = Counter(_terms(claim)); results = []
    for block in blocks:
        terms = Counter(_terms(block["text"]))
        overlap = sum(min(q[t], terms[t]) for t in q)
        phrase_bonus = sum(2 for t in set(q) if t in block["text"].lower())
        score = overlap + phrase_bonus / max(len(q), 1)
        if score > 0:
            results.append({"bid": block["bid"], "score": round(score, 4), "text": block["text"], "page": block.get("page"), "section": block.get("section")})
    return sorted(results, key=lambda x: (-x["score"], x["bid"]))[:top_k]
