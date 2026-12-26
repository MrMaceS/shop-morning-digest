"""Разбор CSV и правила. Все расчёты только здесь, LLM в них не участвует."""
import csv
import re
from datetime import date, timedelta
from pathlib import Path

# Пороги. «ТЗ» значит пример из задания, остальное моё допущение: уточнить у менеджера.

# 3 свежих дня против 7 предыдущих: в базе полная неделя с выходными. Допущение.
TREND_DAYS = 10
# Один день слишком шумный, три сглаживают разовый провал. Допущение.
RECENT_DAYS = 3
# Если товар был в наличии меньше 4 дней из 7, средняя по базе ненадёжна. Допущение.
MIN_BASE_DAYS = 4
# ТЗ: доля рекламы в выручке выше 15% это сигнал.
DRR_WARNING = 0.15
# Заметно выше сигнального уровня: при небольшой марже это уже убыток. Допущение.
DRR_CRITICAL = 0.25
# ТЗ: остатка меньше чем на 7 дней продаж это сигнал.
STOCK_WARNING_DAYS = 7
# За 3 дня поставку уже вряд ли успеть, нужны срочные меры. Допущение.
STOCK_CRITICAL_DAYS = 3
# Колебания до 30% считаю обычным разбросом. Допущение.
SALES_DROP = 0.30
# Ниже 3 заказов в день один заказ меняет результат на треть и больше. Допущение.
MIN_BASE_ORDERS = 3
# Траты меньше 500 руб. за окно не стоят места в короткой сводке. Допущение.
MIN_AD_SPEND = 500

COLUMNS = ["DATE", "SKU", "ЗАКАЗЫ", "ВЫРУЧКА", "РЕКЛАМА", "ОСТАТОК"]


def _parse_number(text, delimiter):
    """«31 500» из примера в ТЗ и «12,5» из русского Excel."""
    text = re.sub(r"\s", "", text)
    if delimiter != ",":
        text = text.replace(",", ".")
    value = float(text)
    if not 0 <= value < float("inf"):
        raise ValueError
    return value


def _add_years(rows):
    """В ДД.ММ нет года. Если в файле есть и начало, и конец года (разброс месяцев
    больше 6), считаем вторую половину года прошлым годом: 31.12 идёт перед 01.01.
    Год условный и нигде не показывается. Файлы длиннее полугода не поддерживаются."""
    months = [r["DATE"][1] for r in rows]
    wraps = max(months) - min(months) > 6
    for row in rows:
        day, month = row["DATE"]
        row["DATE"] = date(1999 if wraps and month > 6 else 2000, month, day)


def load_and_clean(path):
    """Возвращает (строки, предупреждения). Битые строки пропускает, но не молча."""
    try:
        Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError(f"{path} не в UTF-8. В Excel: «Сохранить как» → CSV UTF-8") from None
    with open(path, encoding="utf-8-sig", newline="") as f:
        header = f.readline()
        delimiter = next((d for d in (";", "\t") if d in header), ",")
        f.seek(0)
        reader = csv.DictReader(f, delimiter=delimiter)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"в {path} нет колонок: {', '.join(missing)}")
        rows, warnings = {}, []
        for line_no, raw in enumerate(reader, start=2):
            try:
                day, month = map(int, raw["DATE"].strip().split("."))
                date(2000, month, day)  # проверка, что такая дата бывает
                row = {"DATE": (day, month), "SKU": raw["SKU"].strip()}
                for col in COLUMNS[2:]:
                    row[col] = _parse_number(raw[col], delimiter)
                if not row["SKU"]:
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                warnings.append(f"строка {line_no} пропущена: пустое или неверное значение")
                continue
            key = (row["SKU"], row["DATE"])
            if key in rows:
                warnings.append(f"строка {line_no}: дубль {key[0]} за {day:02}.{month:02}, взята последняя")
            rows[key] = row
    if not rows:
        raise ValueError(f"в {path} нет ни одной пригодной строки")
    result = list(rows.values())
    _add_years(result)
    return result, warnings


def _problem(sku, kind, severity, text, action, money_per_day):
    return {"sku": sku, "type": kind, "severity": severity, "text": text,
            "action": action, "money_per_day": round(money_per_day)}


def _in_stock(days):
    """Дни, когда товар можно было купить. Дни без остатка занижают спрос."""
    return [r for r in days if r["ОСТАТОК"] > 0 or r["ЗАКАЗЫ"] > 0]


def _avg_orders(days):
    return sum(r["ЗАКАЗЫ"] for r in days) / len(days)


def analyze(rows):
    """Возвращает (проблемы по приоритету, SKU без тренда, SKU без последнего дня)."""
    last = max(r["DATE"] for r in rows)
    window_start = last - timedelta(days=TREND_DAYS - 1)
    recent_start = last - timedelta(days=RECENT_DAYS - 1)
    problems, no_trend, no_last_day = [], [], []

    for sku in sorted({r["SKU"] for r in rows}):
        days = sorted((r for r in rows if r["SKU"] == sku and r["DATE"] >= window_start),
                      key=lambda r: r["DATE"])
        if not days or days[-1]["DATE"] != last:
            no_last_day.append(sku)
            continue
        recent = [r for r in days if r["DATE"] >= recent_start]
        base = [r for r in days if r["DATE"] < recent_start]
        has_trend = len(days) == TREND_DAYS
        if not has_trend:
            no_trend.append(sku)

        stock = days[-1]["ОСТАТОК"]
        sellable = _in_stock(days)
        speed = _avg_orders(sellable) if sellable else 0
        total_orders = sum(r["ЗАКАЗЫ"] for r in days)
        price = sum(r["ВЫРУЧКА"] for r in days) / total_orders if total_orders else 0

        if stock == 0:
            action = "пополнить остаток"
            if days[-1]["РЕКЛАМА"] > 0:
                action = "выключить рекламу и пополнить остаток"
            problems.append(_problem(sku, "out_of_stock", "critical", "товара нет в наличии",
                                     action, speed * price))
            continue  # падение продаж и ДРР здесь лишь следствие

        if speed > 0 and stock / speed < STOCK_WARNING_DAYS:
            left = stock / speed
            critical = left < STOCK_CRITICAL_DAYS
            problems.append(_problem(
                sku, "low_stock", "critical" if critical else "warning",
                f"остаток {stock:.0f} шт, хватит на {left:.1f} дн.",
                "срочно отгрузить поставку и снизить рекламу" if critical else "запланировать поставку",
                speed * price))

        ad = sum(r["РЕКЛАМА"] for r in recent)
        revenue = sum(r["ВЫРУЧКА"] for r in recent)

        if sum(r["ЗАКАЗЫ"] for r in recent) == 0 and ad >= MIN_AD_SPEND:
            problems.append(_problem(
                sku, "wasted_ad", "critical",
                f"реклама {ad:.0f} ₽ (дней: {len(recent)}), заказов нет",
                "остановить кампанию и проверить карточку", ad / len(recent)))
            continue

        if revenue > 0 and ad >= MIN_AD_SPEND and ad / revenue > DRR_WARNING:
            drr = ad / revenue
            critical = drr > DRR_CRITICAL
            problems.append(_problem(
                sku, "high_drr", "critical" if critical else "warning",
                f"ДРР {drr:.1%} (реклама {ad:.0f} ₽, выручка {revenue:.0f} ₽)",
                "снизить ставки" if critical else "проверить ключи и ставки",
                (ad - DRR_WARNING * revenue) / len(recent)))

        base_ok, recent_ok = _in_stock(base), _in_stock(recent)
        if has_trend and len(base_ok) >= MIN_BASE_DAYS and len(recent_ok) == RECENT_DAYS:
            before, now = _avg_orders(base_ok), _avg_orders(recent_ok)
            if before >= MIN_BASE_ORDERS and (before - now) / before > SALES_DROP:
                problems.append(_problem(
                    sku, "sales_drop", "warning",
                    f"заказы упали на {(before - now) / before:.0%} "
                    f"(было {before:.1f} в день, стало {now:.1f})",
                    "проверить цену, позиции и отзывы", (before - now) * price))

    problems.sort(key=lambda p: (p["severity"] != "critical", -p["money_per_day"]))
    return problems, no_trend, no_last_day
