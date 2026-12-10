"""Запуск проверки утверждений по полным текстам статей."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from src.agent import PLAN, REVIEW, TOP_K, VERIFY, check_claim
from src.baseline import check_baseline
from src.llm import ChatModel
from src.validation import ROOT, read_jsonl, read_paper, read_records, validate_record


def write_line(stream, record):
    stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def previous_steps(path, settings, claims, papers):
    """Восстанавливает из журнала только полностью завершённые утверждения."""
    events = read_jsonl(path)
    _, saved = next(events)
    if saved != settings:
        raise ValueError(f"{path}: версия агента, модель, адрес API или входные данные изменились")
    completed = {}
    steps = []
    for location, event in events:
        stage = event.get("stage")
        if stage == "input":
            steps = [event]
        elif stage in {"analysis", "retrieval", "verification", "self_check"}:
            if not steps or not event.get("instance_id") or event["instance_id"] != steps[0].get("instance_id"):
                raise ValueError(f"{location}: нарушена последовательность этапов")
            steps.append(event)
            if stage != "self_check":
                continue
            instance = event["instance_id"]
            if instance not in claims or instance in completed or [s["stage"] for s in steps] != [
                "input", "analysis", "retrieval", "verification", "self_check"
            ]:
                raise ValueError(f"{location}: некорректная запись для {instance}")
            result = event.get("prediction")
            validate_record(result, "prediction", location)
            article = papers[(ROOT / claims[instance]["article_path"]).resolve()]
            paper_ids = {b["bid"] for b in article["blocks"]}
            ranked = steps[2].get("candidates")
            if not isinstance(ranked, list) or not all(isinstance(b, dict) and isinstance(b.get("bid"), str) for b in ranked):
                raise ValueError(f"{location}: в журнале нет корректного списка кандидатов")
            candidates = {b["bid"] for b in ranked}
            if (result["instance_id"] != instance or not candidates <= paper_ids
                    or not set(result["predicted_eids"]) <= candidates
                    or (result["verdict"] != "insufficient" and not result["predicted_eids"])):
                raise ValueError(f"{location}: некорректный ответ или ссылки в сохранённой проверке")
            completed[instance] = steps
            steps = []
    return completed


def run_agent(input_path, output_path, log_dir, resume_log=None):
    return run_method("agent", input_path, output_path, log_dir, resume_log)


def run_method(method, input_path, output_path, log_dir, resume_log=None):
    if method not in {"agent", "baseline"}:
        raise ValueError(f"Неизвестный метод: {method}")
    if method == "baseline" and resume_log:
        raise ValueError("--resume-log поддерживается при запуске агента")
    model = ChatModel()
    claims = list(read_records(input_path, "input"))
    papers = {}
    for location, record in claims:
        path = (ROOT / record["article_path"]).resolve()
        if path not in papers:
            papers[path] = read_paper(path)
        if papers[path]["paper_id"] != record["paper_id"]:
            raise ValueError(f"{location}: paper_id не совпадает с указанной статьёй")
    if output_path.resolve() == input_path.resolve() or output_path.resolve() in papers:
        raise ValueError("Для результатов нужен отдельный файл")

    records = {r["instance_id"]: r for _, r in claims}
    fingerprints = {p: digest(paper) for p, paper in papers.items()}
    article_paths = {r["article_path"] for r in records.values()}
    settings = {
        "stage": "settings", "model": model.model, "temperature": 0,
        "response_format": "json_object", "endpoint_sha256": digest(model.url),
        "input_sha256": digest(records),
        "papers_sha256": {path: fingerprints[(ROOT / path).resolve()] for path in article_paths},
    }
    sources = ["run.py", "src/agent.py", "src/llm.py", "src/validation.py", "src/paper_loader.py",
               "src/retrieval.py", "schemas/prediction.schema.json"]
    if method == "agent":
        settings.update(top_k=TOP_K, prompts={"analysis": PLAN, "verification": VERIFY, "self_check": REVIEW})
        predict = check_claim
    else:
        sources.append("src/baseline.py")
        settings.update(context="full_paper", prompts={"baseline": VERIFY})
        predict = check_baseline
    settings[f"{method}_sha256"] = digest([(ROOT / name).read_text("utf-8") for name in sources])
    if resume_log and resume_log.resolve() == output_path.resolve():
        raise ValueError("Файл ответов и журнал для продолжения должны иметь разные пути")
    completed = previous_steps(resume_log, settings, records, papers) if resume_log else {}
    log_dir.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", prefix=f"{method}-", suffix=".jsonl",
                           dir=log_dir, delete=False) as journal:
        print(f"Журнал запуска: {journal.name}", file=sys.stderr)
        write_line(journal, settings)
        if resume_log:
            write_line(journal, {"stage": "resume", "source_log": resume_log.name,
                                 "completed_claims": len(completed)})
        tmp_path = None
        instance = None
        try:
            # Публикуем файл результатов только после успешной проверки всех утверждений.
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output_path.parent,
                                   delete=False) as results:
                tmp_path = Path(results.name)
                for _, record in claims:
                    instance = record["instance_id"]
                    if instance in completed:
                        for event in completed[instance]:
                            write_line(journal, event)
                        write_line(results, completed[instance][-1]["prediction"])
                        continue
                    paper = papers[(ROOT / record["article_path"]).resolve()]

                    def log_step(stage, details):
                        write_line(journal, {"instance_id": instance, "stage": stage, **details})
                        journal.flush()

                    log_step("input", {"article_path": record["article_path"],
                                       "claim": record["claim"]["text"]})
                    prediction = predict(record, paper, model.ask, log_step)
                    write_line(results, prediction)
            tmp_path.replace(output_path)
        except (ValueError, OSError) as exc:
            write_line(journal, {"stage": "error", "instance_id": instance,
                                 "message": str(exc), "llm_calls": model.calls})
            raise
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
        write_line(journal, {"stage": "complete", "claims": len(claims), "llm_calls": model.calls})
    return len(claims)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=("agent", "baseline"), required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--log-dir", type=Path, default=ROOT / "logs")
    parser.add_argument("--resume-log", type=Path, help="Продолжить прерванный запуск по его журналу")
    args = parser.parse_args(argv)
    try:
        count = run_method(args.method, args.input, args.output, args.log_dir, args.resume_log)
    except (ValueError, OSError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    print(f"Готово утверждений: {count}. Результат: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
