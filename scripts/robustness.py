"""Подготовка, проверка и оценка парных вариантов входа."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.score import final_index
from src.validation import ROOT, read_jsonl, read_paper, record_index, validate_file


TRANSFORMS = ("claim_paraphrase", "article_format")


def format_paper(source, target):
    paper = read_paper(source)
    if source.resolve() == target.resolve():
        raise ValueError("Для копии статьи нужен отдельный путь")
    changed = 0
    for block in paper["blocks"]:
        text = block["text"]
        if block["kind"] == "table":
            formatted = text.replace(" | ", "  |  ")
        elif block["kind"] in {"caption", "text"}:
            if "\n" in text:
                formatted = text.replace("\n\n", "\n\n\n")
            else:
                formatted = re.sub(r"(?<=[.!?]) (?=[A-Z])", "\n", text)
        else:
            continue
        changed += formatted != text
        block["text"] = formatted
    if not changed:
        raise ValueError("В этой статье выбранные преобразования ничего не изменили")
    # Повторный запуск принимает уже подготовленную идентичную копию.
    if target.exists():
        if read_paper(target) != paper:
            raise ValueError(f"{target}: по этому пути уже находится другая статья")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(paper, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return changed


def check_layout(original, variant):
    """Проверяет неизменность метаданных, порядка блоков, текста и строк таблиц."""
    def metadata(record, exclude):
        return {key: value for key, value in record.items() if key != exclude}

    if metadata(original, "blocks") != metadata(variant, "blocks"):
        raise ValueError("Изменены метаданные статьи")
    if len(original["blocks"]) != len(variant["blocks"]):
        raise ValueError("Изменилось число блоков")
    changed = 0
    for before, after in zip(original["blocks"], variant["blocks"]):
        if metadata(before, "text") != metadata(after, "text"):
            raise ValueError(f"Изменены ID, порядок или метаданные блока {before['bid']}")
        old, new = before["text"], after["text"]
        if old.split() != new.split():
            raise ValueError(f"Изменено содержимое блока {before['bid']}")
        if before["kind"] == "table":
            old_rows = [line.split() for line in old.splitlines() if line.strip()]
            new_rows = [line.split() for line in new.splitlines() if line.strip()]
            if old_rows != new_rows:
                raise ValueError(f"Изменились строки таблицы {before['bid']}")
        changed += old != new
    if not changed:
        raise ValueError("Оформление текста не изменилось")


def check_inputs(source_path, variant_dir, ready=False):
    sources = record_index(source_path, "input")
    variants = record_index(variant_dir / "inputs.jsonl", "input")
    if sources.keys() & variants.keys():
        raise ValueError("ID варианта совпадает с ID исходного утверждения")
    manifest = {}
    pairs = defaultdict(set)
    papers = {}
    layouts = set()
    for location, row in read_jsonl(variant_dir / "manifest.jsonl"):
        sid, vid, kind = (row.get(k) for k in ("source_instance_id", "variant_instance_id", "transformation"))
        if not isinstance(sid, str) or sid not in sources or not isinstance(vid, str) or vid not in variants:
            raise ValueError(f"{location}: неизвестный исходный ID или ID варианта")
        if kind not in TRANSFORMS or kind in pairs[sid] or vid in manifest:
            raise ValueError(f"{location}: неверный или повторный вариант {sid}, {vid}, {kind}")
        checked = row.get("semantic_equivalence_checked")
        reviewer = row.get("checked_by")
        if type(checked) is not bool or (checked and not (isinstance(reviewer, str) and reviewer.strip())):
            raise ValueError(f"{location}: неверные сведения о проверке эквивалентности")
        original, variant = sources[sid], variants[vid]
        paths = tuple((ROOT / r["article_path"]).resolve() for r in (original, variant))
        for path, entry in zip(paths, (original, variant)):
            if path not in papers:
                papers[path] = read_paper(path)
            if entry["paper_id"] != papers[path]["paper_id"]:
                raise ValueError(f"{vid}: paper_id не совпадает с содержимым {path}")
        if kind == "claim_paraphrase":
            expected_claim = {**original["claim"], "text": variant["claim"]["text"]}
            if paths[0] != paths[1] or expected_claim != variant["claim"] or original["claim"] == expected_claim:
                raise ValueError(f"{vid}: при перефразировании должен измениться только текст утверждения")
        else:
            if paths[0] == paths[1] or original["claim"] != variant["claim"]:
                raise ValueError(f"{vid}: для форматирования нужны отдельная статья и исходный claim")
            if paths not in layouts:
                check_layout(papers[paths[0]], papers[paths[1]])
                layouts.add(paths)
        pairs[sid].add(kind)
        manifest[vid] = row
    if variants.keys() != manifest.keys() or any(kinds != set(TRANSFORMS) for kinds in pairs.values()):
        raise ValueError("Для каждого выбранного claim нужны оба варианта и запись манифеста для каждого входа")
    pending = sum(row["transformation"] == "claim_paraphrase" and not row["semantic_equivalence_checked"]
                  for row in manifest.values())
    if ready and (len(pairs) < 8 or pending):
        raise ValueError(f"Исходных утверждений {len(pairs)} из минимум 8. Ожидают сверки перефразировок: {pending}")
    return manifest


def compare(manifest, originals, variants, gold):
    """Сравнивает только выбранные оригиналы, отдельно для двух преобразований."""
    if variants.keys() != manifest.keys():
        raise ValueError("Набор предсказаний для вариантов расходится с манифестом")
    totals = defaultdict(Counter)
    differences = []
    for vid, row in manifest.items():
        sid, kind = row["source_instance_id"], row["transformation"]
        if sid not in originals or sid not in gold:
            raise ValueError(f"{sid}: отсутствует исходный ответ или итоговая разметка")
        before, after = originals[sid], variants[vid]
        expected = gold[sid]["verdict"]
        old, new = before["verdict"], after["verdict"]
        old_ids, new_ids = set(before["predicted_eids"]), set(after["predicted_eids"])
        count = totals[kind]
        count["n"] += 1
        count["verdict"] += old == new
        count["ids"] += old_ids == new_ids
        count["before"] += old == expected
        count["after"] += new == expected
        if old != new or old_ids != new_ids:
            differences.append(f"{vid}: {old} → {new}, эталон {expected}, "
                               f"убраны {sorted(old_ids - new_ids)}, добавлены {sorted(new_ids - old_ids)}")
    lines = []
    for kind, counts in sorted(totals.items()):
        lines.append(kind)
        for key, label in (("verdict", "Вердикт совпал"), ("ids", "Набор ссылок совпал"),
                           ("before", "Accuracy до"), ("after", "Accuracy после")):
            lines.append(f"  {label}: {counts[key]}/{counts['n']} ({counts[key] / counts['n']:.1%})")
    return lines + differences


def run_settings(log_path, predictions):
    """Проверяет, что ответы взяты из завершённого запуска, и возвращает его настройки."""
    events = read_jsonl(log_path)
    _, first = next(events)
    if first.get("stage") != "settings" or not first.get("agent_sha256"):
        raise ValueError(f"{log_path}: журнал не содержит версии агента")
    saved = {}
    last_stage = first["stage"]
    for location, event in events:
        last_stage = event.get("stage")
        if last_stage == "self_check":
            instance = event.get("instance_id")
            if not isinstance(instance, str) or instance in saved:
                raise ValueError(f"{location}: пропущенный или повторный ID проверки")
            saved[instance] = event.get("prediction")
    if last_stage != "complete" or saved != predictions:
        raise ValueError(f"{log_path}: журнал не соответствует полному файлу предсказаний")
    return {k: v for k, v in first.items() if k not in {"input_sha256", "papers_sha256"}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    formatter = commands.add_parser("format")
    formatter.add_argument("source", type=Path)
    formatter.add_argument("target", type=Path)
    checker = commands.add_parser("check")
    scorer = commands.add_parser("score")
    for command in (checker, scorer):
        command.add_argument("--ready", action="store_true", help="Проверить минимум в 8 claims и подтверждения")
        command.add_argument("--inputs", type=Path, default=ROOT / "data/submission/inputs.jsonl")
        command.add_argument("--dir", type=Path, default=ROOT / "data/robustness")
    scorer.add_argument("--original", type=Path, default=ROOT / "data/submission/agent_raw.jsonl")
    scorer.add_argument("--gold", type=Path, default=ROOT / "data/submission/final_annotations.jsonl")
    scorer.add_argument("--original-log", type=Path, help="Журнал запуска исходных утверждений")
    scorer.add_argument("--variant-log", type=Path, help="Журнал запуска вариантов")
    args = parser.parse_args()
    try:
        if args.command == "format":
            print(f"Изменено оформление блоков: {format_paper(args.source, args.target)}")
            return 0
        manifest = check_inputs(args.inputs, args.dir, ready=args.ready)
        paraphrases = [r for r in manifest.values() if r["transformation"] == "claim_paraphrase"]
        checked = sum(row["semantic_equivalence_checked"] for row in paraphrases)
        print(f"Проверено входов: {len(manifest)}. Подтверждено перефразировок: {checked}/{len(paraphrases)}")
        if args.command == "score":
            validate_file("prediction", args.original, args.inputs)
            validate_file("prediction", args.dir / "predictions.jsonl", args.dir / "inputs.jsonl")
            validate_file("annotation", args.gold, args.inputs)
            originals = record_index(args.original, "prediction")
            variants = record_index(args.dir / "predictions.jsonl", "prediction")
            if bool(args.original_log) != bool(args.variant_log):
                raise ValueError("Для сверки настроек укажите оба журнала")
            if args.original_log and run_settings(args.original_log, originals) != run_settings(args.variant_log, variants):
                raise ValueError("Модель, настройки или версия агента различаются между запусками")
            results = compare(manifest, originals, variants, final_index(args.gold))
            print("\n".join(results))
    except (ValueError, OSError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
