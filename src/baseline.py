"""Однопроходная проверка утверждения по всем блокам статьи."""

import json

from src.agent import VERIFY
from src.validation import ROOT, validate_record


def check_baseline(record, paper, ask, log_step):
    instance = record["instance_id"]
    bids = [block["bid"] for block in paper["blocks"]]
    context = {
        "instance_id": instance,
        "claim": record["claim"]["text"],
        "paper_title": paper["title"],
        "blocks": paper["blocks"],
        "prediction_schema": json.loads((ROOT / "schemas/prediction.schema.json").read_text("utf-8")),
    }
    log_step("context", {"context_bids": bids})
    answer = ask(VERIFY, context)
    log_step("response", {"prediction": answer})
    validate_record(answer, "prediction", instance)
    if answer["instance_id"] != instance:
        raise ValueError(f"{instance}: модель вернула чужой instance_id")
    if set(answer["predicted_eids"]) - set(bids):
        raise ValueError(f"{instance}: ответ ссылается на отсутствующий блок")
    if answer["verdict"] != "insufficient" and not answer["predicted_eids"]:
        raise ValueError(f"{instance}: для этого вердикта нужно доказательство")
    return answer
