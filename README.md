# SciAudit Robotics

Проверка научных утверждений по полным текстам статей. Сравниваем ручную разметку, однопроходную LLM и агента с этапами retrieval → verification → self-check.

## Статьи

| Статья — № в списке | Участник | Использование | Утверждений |
| --- | --- | --- | --- |
| [№ 2 — LIBERO-Plus, CVPR 2026](https://openaccess.thecvf.com/content/CVPR2026/html/Fei_LIBERO-Plus_A_Progressive_Robustness_Benchmark_for_Visual-Language-Action_Models_CVPR_2026_paper.html) | Багдалов Камиль | Разработка и настройка | 8 |
| [№ 137 — SAM2Act, ICML 2025](https://proceedings.mlr.press/v267/fang25c.html) | Горошко Егор | Контрольная оценка без настройки | 6 |

Команда **tony2phones**, два участника. Для контрольной оценки SAM2Act использована `nvidia/nemotron-3.5-super-vl:free` при `temperature=0`. [Вклад участников](reports/contributions.md) · [Настройки эксперимента](logs/sam2act/settings.json)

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

`data/examples/` содержит учебные примеры шаблона. В части SAM2Act сохранены полный текст, шесть входов, ручные ответы, исходные и проверенные ответы обоих методов и итоговая разметка. Отзывы Егора по восьми утверждениям LIBERO-Plus находятся в `data/submission/reviews.jsonl`.

## Проверка данных

Из корня репозитория (Python 3.10+):

```bash
python -m pip install -r requirements.txt
python scripts/validate.py --kind input --path data/submission/inputs.jsonl
python scripts/validate.py --kind annotation --path data/submission/manual.jsonl --inputs data/submission/inputs.jsonl
```

Для ответа модели используйте `--kind prediction`, для независимой проверки — `--kind review`. В `--inputs` передайте утверждения, на которые ссылается файл. Проверка находит статью каждого утверждения по его `article_path` и сверяет ID доказательств с блоками этой статьи.

## Запуск модели и агента

Для воспроизведения SAM2Act задайте в окружении `LLM_URL=https://openrouter.ai/api/v1/chat/completions` и `LLM_MODEL=nvidia/nemotron-3.5-super-vl:free`. Ключ передаётся через `LLM_API_KEY`. Оба метода запрашивают JSON при `temperature=0`. Baseline отправляет утверждение и все блоки статьи за один запрос. Агент выбирает до восьми блоков для проверки.

```bash
python run.py --method agent --input data/examples/inputs.jsonl --output outputs/demo_agent.jsonl
python run.py --method baseline --input data/examples/inputs.jsonl --output outputs/demo_baseline.jsonl
python scripts/validate.py --kind prediction --path outputs/demo_agent.jsonl --inputs data/examples/inputs.jsonl
```

Для каждого утверждения агент делает три запроса к модели с `temperature=0`. Первый даёт список проверяемых деталей и поисковых слов. Python ранжирует все блоки по совпадениям, придавая больший вес редким словам. До восьми найденных блоков целиком поступают на проверку. Второй запрос даёт черновой вердикт, третий сверяет его с теми же блоками. В отдельном журнале каждого запуска в `logs/` сохраняются настройки, кандидаты с оценками, оба ответа и причина решения при перепроверке.

Если связь прервалась, повторите ту же команду с `--resume-log ПУТЬ_К_ЖУРНАЛУ`. Агент проверит контрольные суммы кода, входов, статей и настройки модели. Он перенесёт завершённые проверки из журнала и повторит прерванное утверждение с первого шага. Итоговый JSONL записывается после завершения всего набора.

## Устойчивость

Для каждого выбранного утверждения подготовьте пару `claim_paraphrase` и `article_format`. Другой участник сверяет смысл перефразировки и указывает в манифесте `checked_by` и `semantic_equivalence_checked: true`. Для копии статьи команда `check` автоматически сверяет все слова, числа, строки таблиц и ID блоков. Режим `check --ready` дополнительно требует восемь пар и подтверждение каждой перефразировки.

```bash
python scripts/robustness.py format data/papers/SAM2ACT.json data/robustness/papers/SAM2ACT_format.json
python scripts/robustness.py check
```

## Команды для итоговой сдачи

```bash
python run.py --method baseline --input data/submission/inputs.jsonl --output outputs/llm_raw.jsonl
python run.py --method agent --input data/submission/inputs.jsonl --output outputs/agent_raw.jsonl
python scripts/check_submission.py --data-dir data/submission
python scripts/score.py --gold data/submission/final_annotations.jsonl --pred data/submission/agent_raw.jsonl
```

Для отдельной оценки SAM2Act добавьте к команде подсчёта `--inputs data/submission/inputs.jsonl --paper-id SAM2ACT`. Опция `--corrected data/submission/agent_corrected.jsonl` добавляет число исправлений и время человеческой проверки. Для однопроходной модели используйте пару `llm_raw.jsonl` и `llm_corrected.jsonl`.

После выбора версии агента выполните на той же модели и с теми же настройками:

```bash
python scripts/robustness.py check --ready
python run.py --method agent --input data/robustness/inputs.jsonl --output data/robustness/predictions.jsonl
python scripts/robustness.py score --ready
```

Для автоматической сверки версии агента, модели, параметров и связи результатов с журналами добавьте к последней команде `--original-log` и `--variant-log` с путями к соответствующим журналам.

Вердикты: `warranted`, `overclaimed`, `contradicted`, `insufficient`. Все ссылки на evidence должны указывать на реальные `bid` соответствующей статьи. Исходные ответы моделей и исправления храним отдельно.

Основа: [шаблон преподавателя](https://github.com/mcpushka/project-repo). Полные тексты статей добавляются при наличии права на распространение; иначе предоставляется воспроизводимый способ подготовки.
