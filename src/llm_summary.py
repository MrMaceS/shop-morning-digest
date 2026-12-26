"""LLM только переписывает готовые строки человеческим языком. Код проверяет результат."""
import json
import os
import re
from collections import Counter
from pathlib import Path

import requests

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "summary.txt"
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


class NotConfigured(ValueError):
    pass


def safe_reason(error):
    """Причина без текста исключения: requests кладёт в него заголовки (ключ) и URL."""
    if isinstance(error, NotConfigured):
        return str(error)
    if isinstance(error, requests.HTTPError) and error.response is not None:
        return f"HTTP {error.response.status_code}"
    return f"ошибка запроса или ответа ({type(error).__name__})"


def _numbers(text):
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "", text)  # 13 500 == 13500
    return Counter(n.replace(",", ".") for n in NUMBER.findall(text))


def validate(llm_lines, source_lines, problems):
    """Построчно: тот же значок и SKU, те же числа, то же действие."""
    if len(llm_lines) != len(source_lines):
        return False
    for new, old, problem in zip(llm_lines, source_lines, problems):
        head = old.split(":", 1)[0] + ":"
        tail = "→ " + problem["action"]
        if not (new.startswith(head) and new.endswith(tail)):
            return False
        if _numbers(new[len(head):]) != _numbers(old[len(head):]):
            return False
    return True


def rewrite_lines(source_lines):
    key, model = os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL")
    if not key or not model:
        raise NotConfigured("LLM_API_KEY или LLM_MODEL не заданы в .env")
    base_url = os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1"
    prompt = PROMPT_PATH.read_text(encoding="utf-8").replace(
        "{lines_json}", json.dumps(source_lines, ensure_ascii=False, indent=2))
    response = requests.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": model, "temperature": 0.2,
              "messages": [{"role": "user", "content": prompt}]},
        timeout=30,
    )
    response.raise_for_status()
    text = response.json()["choices"][0]["message"]["content"]
    return [line.strip() for line in text.splitlines() if line.strip()]


def check_llm():
    """Один тестовый вызов с той же проверкой, что и в сводке."""
    problems = [{"action": "запланировать поставку"}]
    lines = ["🟡 TEST-01: остаток 40 шт, хватит на 5.0 дн. → запланировать поставку"]
    try:
        if validate(rewrite_lines(lines), lines, problems):
            return True, "модель ответила, проверка пройдена"
        return False, "модель ответила, но проверка не пройдена"
    except Exception as error:
        return False, safe_reason(error)
