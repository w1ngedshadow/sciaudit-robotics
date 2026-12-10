"""Load a prepared paper JSON while preserving stable block ids and provenance."""
from __future__ import annotations
import json
from pathlib import Path

def load_paper(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data.get("blocks"), list):
        raise ValueError("paper JSON must contain a blocks list")
    seen = set()
    for block in data["blocks"]:
        bid = block.get("bid")
        if not bid or bid in seen or not block.get("text"):
            raise ValueError(f"invalid or duplicate block: {bid}")
        seen.add(bid)
    return {"title": data.get("title", ""), "source": data.get("source", {}), "blocks": data["blocks"]}

def block_text(paper: dict, bid: str) -> str:
    for block in paper["blocks"]:
        if block["bid"] == bid:
            return block["text"]
    raise KeyError(bid)
