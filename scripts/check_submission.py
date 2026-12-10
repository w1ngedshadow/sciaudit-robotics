"""Проверка комплектности и согласованности файлов в data/submission."""

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.validation import ROOT, check_links, index_inputs, read_jsonl, read_records, record_index


FILES = {
    "manual": ("annotation", "manual"),
    "llm_raw": ("prediction", None),
    "llm_corrected": ("annotation", "llm_corrected"),
    "agent_raw": ("prediction", None),
    "agent_corrected": ("annotation", "agent_corrected"),
    "reviews": ("review", None),
    "final_annotations": ("annotation", "final"),
}


def check(data_dir):
    inputs = data_dir / "inputs.jsonl"
    articles = index_inputs(inputs)
    claims = record_index(inputs, "input")
    problems = []
    counts = Counter(row["paper_id"] for row in claims.values())
    if len(counts) < 2:
        problems.append("В объединённых входах команды должны быть статьи как минимум двух участников")
    for paper_id, count in counts.items():
        if count < 6:
            problems.append(f"{paper_id}: {count} утверждений, требуется минимум 6")
    for instance, row in claims.items():
        if not row["claim"].get("source_location", "").strip():
            problems.append(f"{instance}: укажите место утверждения в статье")

    try:
        sources = set()
        for location, row in read_jsonl(data_dir / "paper_sources.jsonl"):
            paper_id = row.get("paper_id")
            if not isinstance(paper_id, str) or not paper_id or paper_id in sources:
                raise ValueError(f"{location}: отсутствующий или повторный paper_id")
            if not all(row.get(field) for field in ("title", "authors", "year", "source", "version")):
                raise ValueError(f"{location}: укажите название, авторов, год, источник и версию")
            sources.add(paper_id)
        if sources != counts.keys():
            problems.append(f"Источники и входы расходятся по paper_id: {sorted(sources ^ counts.keys())}")
    except (ValueError, OSError) as exc:
        problems.append(str(exc))

    datasets = {}
    for name, (kind, method) in FILES.items():
        path = data_dir / f"{name}.jsonl"
        try:
            rows = {}
            for location, row in read_records(path, kind):
                check_links(row, kind, articles, location)
                if method and row["method"] != method:
                    raise ValueError(f"{location}: ожидается method={method}")
                rows[row["instance_id"]] = row
            missing = claims.keys() - rows.keys()
            if missing:
                problems.append(f"{name}: нет записей для {', '.join(sorted(missing))}")
            datasets[name] = rows
        except (ValueError, OSError) as exc:
            problems.append(str(exc))

    if "manual" in datasets and len({r["annotator_id"] for r in datasets["manual"].values()}) < 2:
        problems.append("В объединённой ручной разметке должны быть записи обоих участников")
    for instance in claims:
        manual = datasets.get("manual", {}).get(instance)
        review = datasets.get("reviews", {}).get(instance)
        final = datasets.get("final_annotations", {}).get(instance)
        if review and (not review["source_checked"] or (manual and review["author_id"] != manual["annotator_id"])):
            problems.append(f"{instance}: в reviews проверьте автора и подтверждение сверки с источником")
        if final:
            if final["review_status"] not in {"agreed", "resolved"} or not final["reviewer_id"]:
                problems.append(f"{instance}: итоговая запись ожидает согласования")
            if final["reviewer_id"] == final["annotator_id"] or (review and final["reviewer_id"] != review["reviewer_id"]):
                problems.append(f"{instance}: в итоговой записи должен быть независимый проверяющий из reviews")
        for prefix in ("llm", "agent"):
            raw = datasets.get(f"{prefix}_raw", {}).get(instance)
            corrected = datasets.get(f"{prefix}_corrected", {}).get(instance)
            if raw and corrected:
                changed = (raw["verdict"] != corrected["verdict"] or
                           set(raw["predicted_eids"]) != set(corrected["supporting_eids"]))
                if changed and not corrected["changes_from_raw"]:
                    problems.append(f"{prefix}_corrected, {instance}: опишите изменения вердикта или ссылок")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/submission")
    args = parser.parse_args()
    try:
        problems = check(args.data_dir)
    except (OSError, ValueError) as exc:
        problems = [str(exc)]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print("Файлы сдачи полны и согласованы по идентификаторам.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
