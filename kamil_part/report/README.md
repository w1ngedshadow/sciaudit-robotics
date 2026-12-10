# Часть Камиля: LIBERO-Plus

## Запуск

Для локального ключа скопируйте `.env.example` в `.env` и впишите ключ в `.env`. Файл `.env` игнорируется Git и не попадёт в ветку.

```bash
PYTHONPATH=. python3 -m src.check_data data/papers/LIBERO_PLUS.json data/submission/inputs.jsonl data/submission/manual.jsonl
PYTHONPATH=. python3 - <<'PY'
from src.paper_loader import load_paper
from src.retrieval import retrieve
p=load_paper('data/papers/LIBERO_PLUS.json')
print(len(p['blocks']))
print(retrieve('camera robustness OpenVLA-OFT', p['blocks'], top_k=3))
PY
```

Baseline без `OPENAI_API_KEY` работает в прозрачном offline-режиме: он выполняет поиск, сохраняет `context_bids` и помечает вердикт как `insufficient`, чтобы это не выдавалось за ответ модели.
