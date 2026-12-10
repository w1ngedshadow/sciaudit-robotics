# SciAudit Robotics

Проверка научных утверждений по полным текстам статей. Сравниваем ручную разметку, однопроходную LLM и агента с этапами retrieval → verification → self-check.

## Статьи

| Статья — № в списке | Участник | Использование | Планируемый минимум claims |
| --- | --- | --- | --- |
| [№ 2 — LIBERO-Plus, CVPR 2026](https://openaccess.thecvf.com/content/CVPR2026/html/Fei_LIBERO-Plus_A_Progressive_Robustness_Benchmark_for_Visual-Language-Action_Models_CVPR_2026_paper.html) | Багдалов Камиль | Разработка и настройка | 6 |
| [№ 137 — SAM2Act, ICML 2025](https://proceedings.mlr.press/v267/fang25c.html) | Горошко Егор | Контрольная оценка без настройки | 6 |

Команда: **tony2phones**, 2 участника; контакты и вклад в [contributions.md](reports/contributions.md). Модель и параметры: TODO. Дедлайн: TODO.

Текст SAM2Act в `data/papers/SAM2ACT.json` разбит на блоки, таблицы переведены в текстовый формат. © 2025 Haoquan Fang и соавторы. [Исходная публикация, ICML 2025, PMLR 267, с. 15925–15942](https://proceedings.mlr.press/v267/fang25c.html) · [Лицензия CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Файлы проекта

| Путь | Содержимое |
| --- | --- |
| `src/`, `run.py` | Загрузка статьи, поиск evidence, baseline, агент и валидация |
| `schemas/` | JSON-схемы преподавателя |
| `data/papers/` | Полные структурированные тексты со стабильными `bid` |
| `data/submission/` | Источники, claims, manual, raw, corrected, reviews и final |
| `data/robustness/` | Варианты входов, манифест и ответы агента |
| `scripts/`, `tests/` | Проверка данных, комплектности и метрик; тесты |
| `logs/`, `outputs/` | Логи этапов и результаты запусков |
| `reports/` | Отчёт и вклад участников |

`data/examples/` содержит синтетические примеры шаблона. Для SAM2Act подготовлены полный текст и ручная разметка шести утверждений с фактическим временем проверки. Независимая проверка предстоит.

## Запуск после реализации

```bash
python -m pip install -r requirements.txt
python run.py --method baseline --input data/submission/inputs.jsonl --output data/submission/llm_raw.jsonl
python run.py --method agent --input data/submission/inputs.jsonl --output data/submission/agent_raw.jsonl
python scripts/validate.py --kind input --path data/submission/inputs.jsonl
python scripts/check_submission.py --data-dir data/submission
python scripts/score.py --gold data/submission/final_annotations.jsonl --pred data/submission/agent_raw.jsonl
```

Вердикты: `warranted`, `overclaimed`, `contradicted`, `insufficient`. Все ссылки на evidence должны указывать на реальные `bid` соответствующей статьи. Исходные ответы моделей и исправления храним отдельно.

Основа: [шаблон преподавателя](https://github.com/mcpushka/project-repo). Полные тексты статей добавляются при наличии права на распространение; иначе предоставляется воспроизводимый способ подготовки.
