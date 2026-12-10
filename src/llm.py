"""Клиент для API с интерфейсом Chat Completions."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class ChatModel:
    def __init__(self):
        self.url = os.environ.get("LLM_URL", "").strip()
        self.model = os.environ.get("LLM_MODEL", "").strip()
        self.key = os.environ.get("LLM_API_KEY", "").strip()
        self.calls = 0
        if not self.url or not self.model:
            raise ValueError("Укажите LLM_URL (полный адрес chat/completions) и LLM_MODEL")
        endpoint = urlsplit(self.url)
        if not endpoint.hostname or endpoint.scheme not in {"https", "http"}:
            raise ValueError("LLM_URL должен быть полным адресом HTTP или HTTPS")
        if self.key and endpoint.scheme == "http" and endpoint.hostname not in {
            "localhost", "127.0.0.1", "::1"
        }:
            raise ValueError("Для отправки API-ключа удалённому серверу используйте HTTPS")

    def ask(self, instruction, data):
        messages = [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ]
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        request = Request(
            self.url, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        if self.key:
            request.add_unredirected_header("Authorization", f"Bearer {self.key}")
        self.calls += 1
        try:
            with urlopen(request, timeout=90) as response:
                reply = json.load(response)
        except HTTPError as exc:
            raise ValueError(f"API модели вернул HTTP {exc.code}") from exc
        except URLError as exc:
            raise ValueError(f"Нет ответа от API модели: {exc.reason}") from exc
        except TimeoutError as exc:
            raise ValueError("Истекло время ожидания ответа модели") from exc

        try:
            choice = reply["choices"][0]
            if not isinstance(choice, dict):
                raise ValueError("API модели вернул элемент choices неверного формата")
            if choice.get("finish_reason") == "length":
                raise ValueError("Модель исчерпала лимит токенов до конца ответа")
            answer = json.loads(choice["message"]["content"])
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Ожидался JSON в choices[0].message.content ответа модели") from exc
        if not isinstance(answer, dict):
            raise ValueError("Модель должна вернуть JSON-объект")
        # Стандартный декодер Python также принимает NaN и Infinity вне стандарта JSON.
        json.dumps(answer, allow_nan=False)
        return answer
