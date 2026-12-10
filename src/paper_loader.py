"""Чтение полного текста с сохранением идентификаторов и метаданных статьи."""
import json
from pathlib import Path


def _reject_constant(value):
    raise ValueError(f"{value} не является числом в формате JSON")


def decode_json(text, location):
    try:
        return json.loads(text, parse_constant=_reject_constant)
    except ValueError as exc:
        raise ValueError(f"{location}: ошибка JSON: {exc}") from exc


def load_paper(path):
    path = Path(path)
    paper = decode_json(path.read_text(encoding="utf-8-sig"), path)
    if not isinstance(paper, dict) or not isinstance(paper.get("blocks"), list):
        raise ValueError(f"{path}: ожидается объект статьи со списком blocks")
    seen = set()
    for block in paper["blocks"]:
        if not isinstance(block, dict) or not isinstance(block.get("bid"), str) or not block.get("text"):
            raise ValueError(f"{path}: блоку нужны bid и текст")
        bid = block["bid"]
        if bid in seen:
            raise ValueError(f"{path}: повторный bid {bid}")
        seen.add(bid)
    return paper
