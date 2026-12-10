# SciAudit Robotics

Проект команды **tony2phones**. Сравниваем ручную разметку научных утверждений, однопроходную языковую модель и агента с поиском доказательств и отдельной перепроверкой вердикта.

| Участник | Статья и номер в списке | Роль статьи | Утверждений |
|---|---|---|---:|
| Егор Горошко | № 137, SAM2Act (ICML 2025) | Контрольная оценка | 6 |
| Камиль Багдалов | № 2, LIBERO-Plus (CVPR 2026) | Разработка | 8 |

[Отчёт](reports/report.md) · [Вклад участников](reports/contributions.md) · [Источники статей](data/submission/paper_sources.jsonl)

## Подготовка данных

Из корня репозитория установите зависимости для Python 3.10 или новее:

```bash
python -m pip install -r requirements.txt
```

Текст SAM2Act уже разбит на блоки в `data/papers/SAM2ACT.json`; таблицы переведены в текстовый формат. © 2025 Haoquan Fang и соавторы. [Публикация ICML](https://proceedings.mlr.press/v267/fang25c.html) · [Лицензия CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Для LIBERO-Plus скачайте основной PDF в рабочую папку под именем `LIBERO_PLUS.pdf`. Нужна утилита `pdftotext` из Poppler (проверено с версией 23.13). Скрипт проверяет контрольную сумму PDF и точное совпадение извлечённого текста с версией эксперимента. Он создаёт исходную статью и её форматированную копию для проверки устойчивости. [PDF издателя CVPR](https://openaccess.thecvf.com/content/CVPR2026/papers/Fei_LIBERO-Plus_A_Progressive_Robustness_Benchmark_for_Visual-Language-Action_Models_CVPR_2026_paper.pdf)

```bash
python scripts/prepare_libero.py LIBERO_PLUS.pdf
```

Если установлено несколько утилит с таким именем, укажите путь к нужной через `--pdftotext`.

## Проверка сохранённых результатов

В `data/submission/` собраны 14 исходных утверждений, вердикты, исправления, независимые отзывы и итоговая разметка. В `data/robustness/` находятся 16 изменённых входов для восьми утверждений, соответствия с оригиналами и предсказания. Следующие команды работают локально без ключа API.

```bash
python scripts/check_submission.py
python scripts/score.py --gold data/submission/final_annotations.jsonl --pred data/submission/llm_raw.jsonl --corrected data/submission/llm_corrected.jsonl --inputs data/submission/inputs.jsonl
python scripts/score.py --gold data/submission/final_annotations.jsonl --pred data/submission/agent_raw.jsonl --corrected data/submission/agent_corrected.jsonl --inputs data/submission/inputs.jsonl
python scripts/robustness.py score --ready
python -m unittest discover -s tests
```

Для отдельной контрольной оценки добавьте к команде `score.py` параметр `--paper-id SAM2ACT`. Форматы записей определены в `schemas/`. В `logs/sam2act/` и `logs/libero/` сохранены настройки, найденные блоки, черновые и итоговые решения. В `data/examples/` находятся небольшие примеры преподавательского шаблона, на них выполняются тесты.

## Повторный запуск через API

Задайте в окружении `LLM_URL=https://openrouter.ai/api/v1/chat/completions`, `LLM_MODEL=nvidia/nemotron-3.5-super-vl:free` и свой `LLM_API_KEY`. Температура равна 0. Однопроходная модель получает всю статью за один запрос. Для исходного утверждения или его варианта агент делает три запроса: план, проверка отобранных блоков и самопроверка.

```bash
python run.py --method baseline --input data/submission/inputs.jsonl --output outputs/llm_raw.jsonl
python run.py --method agent --input data/submission/inputs.jsonl --output outputs/agent_raw.jsonl
python run.py --method agent --input data/robustness/inputs.jsonl --output outputs/robustness_predictions.jsonl
```

Чтобы продолжить прерванный запуск агента, повторите команду с `--resume-log` и путём к его журналу. Программа сверит версию кода, настройки, входы и полные тексты, затем пропустит уже завершённые утверждения. [Шаблон проекта](https://github.com/mcpushka/project-repo)
