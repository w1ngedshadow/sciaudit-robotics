"""Лексический поиск по полному тексту статьи."""

import re
from collections import Counter
from math import log


TOP_K = 8
STOP_WORDS = set("a an and are as at by for from in is of on or the to was were with".split())


def _terms(text):
    # Сохраняем названия вроде Model2 и числа вроде 82.0 как отдельные термы.
    return set(re.findall(r"[^\W_]+(?:[.,][^\W_]+)*", text.casefold())) - STOP_WORDS


def rank_blocks(query, blocks, top_k=TOP_K):
    """Ранжирует все блоки по совпадениям, давая редким словам больший вес."""
    wanted = _terms(query)
    matches = [
        wanted & _terms(" ".join(block.get(key, "") for key in ("section", "label", "text")))
        for block in blocks
    ]
    frequency = Counter(term for terms in matches for term in terms)
    weights = {term: log(1 + len(blocks) / count) for term, count in frequency.items()}
    ranked = []
    for block, terms in zip(blocks, matches):
        if terms:
            score = sum(weights[term] for term in sorted(terms))
            ranked.append({**block, "score": round(score, 4)})
    return sorted(ranked, key=lambda block: (-block["score"], block["bid"]))[:top_k]
