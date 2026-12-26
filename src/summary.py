"""Шаблонный текст сводки. Работает без LLM."""
MAX_LINES = 8
ICONS = {"critical": "🔴", "warning": "🟡"}


def problem_lines(problems):
    return [f"{ICONS[p['severity']]} {p['sku']}: {p['text']} → {p['action']}"
            for p in problems[:MAX_LINES]]


def build_summary(data_date, lines, problems, no_trend, no_last_day, total_skus, warnings):
    parts = [f"📊 Сводка по данным за {data_date:%d.%m}", ""]
    parts += lines
    if len(problems) > MAX_LINES:
        parts.append("Ещё проблемы: " + ", ".join(p["sku"] for p in problems[MAX_LINES:]))
    if not problems:
        parts.append("По проверенным правилам проблем нет.")
    if no_trend:
        who = "все товары" if len(no_trend) == total_skus else ", ".join(no_trend)
        parts += ["", f"⚠️ Мало данных для тренда, падение заказов не проверялось: {who}"]
    if no_last_day:
        parts += ["", "⚠️ Нет строки за последний день, товар не проверен: " + ", ".join(no_last_day)]
    if warnings:
        parts += ["", f"⚠️ Замечаний к CSV: {len(warnings)} (подробности в консоли)"]
    return "\n".join(parts)
