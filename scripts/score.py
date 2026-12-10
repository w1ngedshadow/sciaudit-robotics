"""Сравнение вердиктов и ID доказательств с согласованной разметкой."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.validation import ROOT, read_records, record_index


def final_index(gold_path, *, include_disputed=False):
    gold = {}
    statuses = {"agreed", "resolved"}
    if include_disputed:
        statuses.add("disputed")
    for location, row in read_records(gold_path, "annotation"):
        if row["method"] != "final" or row["review_status"] not in statuses:
            raise ValueError(f"{location}: ожидается согласованная итоговая запись")
        if not row["reviewer_id"] or row["reviewer_id"] == row["annotator_id"]:
            raise ValueError(f"{location}: итоговой записи нужен независимый проверяющий")
        gold[row["instance_id"]] = row
    return gold


def check_ids(expected, actual):
    if expected != actual:
        raise ValueError(f"Наборы instance_id различаются. Пропущены: {sorted(expected - actual)}. "
                         f"Лишние: {sorted(actual - expected)}")


def review_time_lines(corrected):
    remaining = set(corrected)
    lines = []
    for path in sorted((ROOT / "logs").glob("*/human_review_time.json")):
        session = json.loads(path.read_text(encoding="utf-8"))
        scope = session.get("measurement_scope")
        if scope not in {"session_total", "method_totals"}:
            continue
        covered = {
            instance for instance in session.get("instance_ids", []) if instance in corrected
            and corrected[instance]["annotator_id"] == session["annotator_id"]
            and corrected[instance]["method"].removesuffix("_corrected") in session["methods"]
        }
        if not covered:
            continue
        remaining.difference_update(covered)
        if scope == "session_total":
            total = session["responses_per_method"] * len(session["methods"])
            lines.append(f'{session["paper_id"]}: общий замер {session["human_minutes"]:g} мин '
                         f'({", ".join(session["methods"])} вместе, ответов: {total}).')
        else:
            methods = sorted({corrected[i]["method"].removesuffix("_corrected") for i in covered})
            for method in methods:
                minutes = session["human_minutes_by_method"][method]
                lines.append(f'{session["paper_id"]}: проверка всей серии {method} — {minutes:g} мин '
                             f'({session["responses_per_method"]} ответов).')
    if remaining:
        minutes = sum(corrected[i]["human_minutes"] for i in remaining)
        lines.append(f"Время проверки: {minutes:g} мин, примеров: {len(remaining)}, "
                     f"в среднем {minutes / len(remaining):.2f} мин")
    return lines


def score(gold_path, pred_path, *, inputs=None, paper_id=None, corrected_path=None, include_disputed=False):
    gold = final_index(gold_path, include_disputed=True)
    predictions = record_index(pred_path, "prediction")
    corrected = record_index(corrected_path, "annotation") if corrected_path else None
    if inputs:
        claims = record_index(inputs, "input")
        selected = {i for i, row in claims.items() if paper_id is None or row["paper_id"] == paper_id}
        if not selected:
            raise ValueError(f"В утверждениях не найдена статья {paper_id}")
        for rows in (gold, predictions, corrected):
            if rows is not None:
                unknown = rows.keys() - claims.keys()
                if unknown:
                    raise ValueError(f"В файле утверждений отсутствуют instance_id: {sorted(unknown)}")
                if paper_id:
                    for other in rows.keys() - selected:
                        del rows[other]
                check_ids(selected, rows.keys())
    elif paper_id:
        raise ValueError("Для отбора контрольной статьи нужен --inputs")
    check_ids(gold.keys(), predictions.keys())
    disputed = [i for i, row in gold.items() if row["review_status"] == "disputed"]
    if disputed and not include_disputed:
        raise ValueError(f"Требуется совместное решение: {', '.join(disputed)}")

    gold_counts, pred_counts, correct_counts = Counter(), Counter(), Counter()
    matched_bids = predicted_bids = gold_bids = 0
    differences = []
    for instance, reference in gold.items():
        prediction = predictions[instance]
        expected, actual = reference["verdict"], prediction["verdict"]
        gold_counts[expected] += 1
        pred_counts[actual] += 1
        if actual == expected:
            correct_counts[expected] += 1

        cited = set(prediction["predicted_eids"])
        relevant = set(reference["supporting_eids"])
        matched_bids += len(cited & relevant)
        predicted_bids += len(cited)
        gold_bids += len(relevant)
        if actual != expected or cited != relevant:
            differences.append(
                f"{instance}: эталон {expected}, ответ {actual}, "
                f"только в эталоне {sorted(relevant - cited)}, только в ответе {sorted(cited - relevant)}"
            )

    def ratio(hits, total):
        if total == 0:
            return "0/0 (не определено)"
        return f"{hits}/{total} ({hits / total:.1%})"

    lines = [
        f"Accuracy вердикта: {ratio(sum(correct_counts.values()), len(gold))}",
        f"Precision по ID блоков: {ratio(matched_bids, predicted_bids)}",
        f"Recall по ID блоков: {ratio(matched_bids, gold_bids)}",
    ]
    if disputed:
        lines.insert(0, f"Предварительный расчёт. Ожидают согласования: {', '.join(disputed)}")
    # В macro-F1 входят классы, которые встречаются в эталоне или предсказаниях.
    classes = sorted(gold_counts.keys() | pred_counts.keys())
    f1_scores = []
    for label in classes:
        correct = correct_counts[label]
        support = gold_counts[label]
        f1_scores.append(2 * correct / (support + pred_counts[label]))
        lines.append(f"{label}: в эталоне {support}, предсказано {pred_counts[label]}, "
                     f"ошибок на примерах этого класса {support - correct}")
    lines.append(f"Macro-F1 по наблюдавшимся классам ({len(classes)}): {sum(f1_scores) / len(classes):.1%}")
    if corrected is not None:
        check_ids(gold.keys(), corrected.keys())
        methods = {row["method"] for row in corrected.values()}
        if len(methods) != 1 or not methods <= {"agent_corrected", "llm_corrected"}:
            raise ValueError("Для --corrected нужны исправленные ответы одного метода")
        verdict_changes = evidence_changes = added = removed = 0
        for instance, row in corrected.items():
            raw = predictions[instance]
            before, after = set(raw["predicted_eids"]), set(row["supporting_eids"])
            verdict_changes += row["verdict"] != raw["verdict"]
            evidence_changes += before != after
            added += len(after - before)
            removed += len(before - after)
        lines.extend([
            f"Человек изменил вердикт: {ratio(verdict_changes, len(gold))}",
            f"Человек изменил набор ссылок: {ratio(evidence_changes, len(gold))}",
            f"Добавлено ссылок: {added}, удалено: {removed}",
        ])
        lines.extend(review_time_lines(corrected))
    return lines + differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, required=True, help="Согласованная итоговая разметка")
    parser.add_argument("--pred", type=Path, required=True, help="Исходные ответы baseline или агента")
    parser.add_argument("--corrected", type=Path, help="Проверенные человеком ответы того же метода")
    parser.add_argument("--inputs", type=Path, help="Утверждения и статьи для проверки покрытия и отбора")
    parser.add_argument("--paper-id", help="Ограничить расчёт утверждениями одной статьи")
    parser.add_argument("--include-disputed", action="store_true", help="Предварительная оценка с рабочими метками спорных случаев")
    args = parser.parse_args()
    try:
        print("\n".join(score(args.gold, args.pred, inputs=args.inputs, paper_id=args.paper_id,
                              corrected_path=args.corrected, include_disputed=args.include_disputed)))
    except (OSError, ValueError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
