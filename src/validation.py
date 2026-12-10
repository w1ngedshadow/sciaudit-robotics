"""Проверка формата данных и ссылок на блоки научной статьи."""

import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    "paper": "paper.schema.json",
    "input": "claim_input.schema.json",
    "prediction": "prediction.schema.json",
    "annotation": "student_annotation.schema.json",
    "review": "review.schema.json",
}


@lru_cache(maxsize=len(SCHEMAS))
def _validator(kind):
    schema = ROOT / "schemas" / SCHEMAS[kind]
    return Draft202012Validator(json.loads(schema.read_text(encoding="utf-8")))


def _reject_constant(value):
    raise ValueError(f"{value} не является числом в формате JSON")


def validate_record(record, kind, location):
    """Проверяет один объект по проектной JSON-схеме."""
    error = next(_validator(kind).iter_errors(record), None)
    if error is not None:
        raise ValueError(f"{location}, поле {error.json_path}: {error.message}")


def _decode(text, location):
    try:
        return json.loads(text, parse_constant=_reject_constant)
    except ValueError as exc:
        raise ValueError(f"{location}: ошибка JSON: {exc}") from exc


def read_jsonl(path):
    """Читает объекты JSONL, сохраняя номер строки для сообщений об ошибках."""
    count = 0
    with path.open(encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            location = f"{path}:{line_number}"
            record = _decode(line, location)
            if not isinstance(record, dict):
                raise ValueError(f"{location}: ожидается объект JSON")
            count += 1
            yield location, record
    if not count:
        raise ValueError(f"{path}: нет записей для проверки")


def read_records(path, kind):
    seen = set()
    for location, record in read_jsonl(path):
        validate_record(record, kind, location)
        instance_id = record["instance_id"]
        if instance_id in seen:
            raise ValueError(f"{location}: повторный instance_id {instance_id}")
        seen.add(instance_id)
        yield location, record


def record_index(path, kind):
    return {row["instance_id"]: row for _, row in read_records(path, kind)}


def read_paper(path):
    paper = _decode(path.read_text(encoding="utf-8-sig"), path)
    validate_record(paper, "paper", path)
    bids = set()
    for block in paper["blocks"]:
        bid = block["bid"]
        if bid in bids:
            raise ValueError(f"{path}: повторный bid {bid}")
        bids.add(bid)
    return paper


def index_inputs(path):
    papers = {}
    by_instance = {}
    for location, record in read_records(path, "input"):
        article = ROOT / record["article_path"]
        if article not in papers:
            paper = read_paper(article)
            papers[article] = paper["paper_id"], {block["bid"] for block in paper["blocks"]}
        paper_id, bids = papers[article]
        if record["paper_id"] != paper_id:
            raise ValueError(
                f"{location}: указан paper_id {record['paper_id']}, "
                f"а в {article} указан {paper_id}"
            )
        by_instance[record["instance_id"]] = (article, bids)
    return by_instance


def check_links(record, kind, by_instance, location):
    instance_id = record["instance_id"]
    if instance_id not in by_instance:
        raise ValueError(f"{location}: в исходных утверждениях нет instance_id {instance_id}")
    article, bids = by_instance[instance_id]
    evidence_field = {"prediction": "predicted_eids", "annotation": "supporting_eids",
                      "review": "suggested_eids"}[kind]
    if kind == "review" and record["author_id"] == record["reviewer_id"]:
        raise ValueError(f"{location}: автор и независимый проверяющий совпадают")
    for bid in record.get(evidence_field, []):
        if bid not in bids:
            raise ValueError(f"{location}: {instance_id}: в статье {article} нет блока {bid}")


def validate_file(kind: str, path: Path, inputs: Path | None = None) -> int:
    """Возвращает число проверенных записей или сообщает о первой ошибке."""
    if kind not in SCHEMAS:
        raise ValueError(f"Неизвестный вид данных: {kind}")
    if kind in ("paper", "input"):
        if inputs is not None:
            raise ValueError("--inputs нужен только для ответов и разметки")
        if kind == "paper":
            read_paper(path)
            return 1
        return len(index_inputs(path))

    if inputs is None:
        raise ValueError(f"Для {kind} укажите --inputs с путём к утверждениям")
    by_instance = index_inputs(inputs)
    count = 0
    for location, record in read_records(path, kind):
        check_links(record, kind, by_instance, location)
        count += 1
    return count
