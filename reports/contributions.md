# Вклад участников

Команда **tony2phones**.

| Участник | Контакт | Статья |
|---|---|---|
| Егор Горошко | e.goroshko@innopolis.university · [w1ngedshadow](https://github.com/w1ngedshadow) | № 137, SAM2Act |
| Камиль Багдалов | k.bagdalov@innopolis.university · [ext11n7](https://github.com/ext11n7) | № 2, LIBERO-Plus |

## Егор Горошко

Подготовил структурированный текст SAM2Act и шесть утверждений `SAM2ACT_01`–`SAM2ACT_06` с ручной разметкой. Проверил исходные ответы обоих методов, независимо сверил восемь утверждений LIBERO-Plus и подтвердил эквивалентность двух перефразировок Камиля. [Подготовка SAM2Act](https://github.com/w1ngedshadow/sciaudit-robotics/commit/83d605102c9140f08aae42a6a97f705bebf501d1) · [Независимая проверка](https://github.com/w1ngedshadow/sciaudit-robotics/commit/3d0c07019c260ac3c0ae2fed1e4ec97ad22f46c9)

За Егором закреплены проверка утверждения по найденным блокам, самопроверка вердикта и валидация ответов. В его ветке сохранены контрольный эксперимент SAM2Act, тесты и прогон 12 вариантов. [Реализация агента](../src/agent.py) · [Валидация](../src/validation.py) · [Код и результаты](https://github.com/w1ngedshadow/sciaudit-robotics/commit/9196f06fd20a9ff1f671a379e17955d6f6406d19)

## Камиль Багдалов

Подготовил полный текст LIBERO-Plus версии CVPR и восемь утверждений `libero_kamil_001`–`libero_kamil_008`. Разметил свои утверждения, проверил ответы обоих методов, независимо проверил шесть утверждений SAM2Act и подтвердил их перефразировки. [Разметка и источники](https://github.com/w1ngedshadow/sciaudit-robotics/commit/85e2797739181d5ef41382308f49631409aa8260) · [Итоговые записи и сверка перефразировок](https://github.com/w1ngedshadow/sciaudit-robotics/commit/84353c0250a84f869f7c5b73697fbbf8f2413832)

Реализовал загрузчик полных статей с проверкой ID, исходный лексический поиск и пилотный baseline. Загрузчик вошёл в общий путь чтения статей. В итоговых экспериментах использованы общая однопроходная модель и ранжирование блоков с весами редких слов. [Исходная реализация Камиля](https://github.com/w1ngedshadow/sciaudit-robotics/commit/c59915d5dbdd69ade1c2dbeb624386c702daa871) · [Загрузчик](../src/paper_loader.py) · [Экспериментальный поиск](../src/retrieval.py) · [Однопроходная модель](../src/baseline.py)

## Совместная работа

Участники согласовали итоговую разметку по двум статьям и сопоставили вердикты, доказательства, человеческие исправления и результаты на восьми парах преобразований. [Независимые отзывы](../data/submission/reviews.jsonl) · [Итоговая разметка](../data/submission/final_annotations.jsonl) · [Отчёт](report.md)
