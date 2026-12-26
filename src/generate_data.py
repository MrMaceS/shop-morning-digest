"""Тестовые данные без случайности, в формате из ТЗ.

sales.csv: 12 SKU за 3 дня. sales_10days.csv: те же товары за 10 дней, для тренда."""
import csv
from datetime import date, timedelta
from pathlib import Path

from .analyze import COLUMNS
from .console import use_utf8

DAYS = 10
LAST_DAY = date(2026, 12, 25)
DATA = Path(__file__).resolve().parent.parent / "data"
# sku: (цена, заказов в день, доля рекламы от выручки, остаток на последний день)
SKUS = {
    "LAMP-01": (1500, 10, 0.30, 200),  # высокий ДРР
    "LAMP-02": (2000, 8, 0.10, 150),   # последние 3 дня реклама без заказов
    "LAMP-03": (1200, 9, 0.08, 180),
    "LAMP-04": (1800, 6, 0.09, 120),
    "MUG-01": (500, 12, 0.08, 15),     # остатка на 1-2 дня
    "MUG-02": (600, 10, 0.10, 0),      # товар кончился, реклама идёт
    "MUG-03": (450, 14, 0.07, 250),
    "MUG-04": (550, 11, 0.09, 200),
    "TOWEL-01": (800, 14, 0.08, 220),  # заказы упали вдвое
    "TOWEL-02": (900, 8, 0.10, 40),    # остатка примерно на 5 дней
    "TOWEL-03": (750, 9, 0.11, 160),
    "TOWEL-04": (850, 7, 0.09, 140),
}


def generate_rows():
    rows = []
    for sku, (price, per_day, ad_share, final_stock) in SKUS.items():
        orders = [per_day + (day % 3) - 1 for day in range(DAYS)]
        ad = [round(o * price * ad_share) for o in orders]
        if sku == "LAMP-02":
            orders[-3:] = [0, 0, 0]
            ad[-3:] = [500, 520, 480]
        if sku == "TOWEL-01":
            orders[-3:] = [o // 2 for o in orders[-3:]]
            ad[-3:] = [round(o * price * ad_share) for o in orders[-3:]]
        if sku == "MUG-02":
            orders[-1] = 0
        for day in range(DAYS):
            current = LAST_DAY - timedelta(days=DAYS - 1 - day)
            stock = final_stock + sum(orders[day + 1:])
            numbers = [orders[day], orders[day] * price, ad[day], stock]
            rows.append([f"{current:%d.%m}", sku] + [f"{n:,}".replace(",", " ") for n in numbers])
    return rows


def write_csv(path, days=DAYS):
    """days: сколько последних дней записать (по умолчанию все 10)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    wanted = {f"{LAST_DAY - timedelta(days=i):%d.%m}" for i in range(days)}
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows(r for r in generate_rows() if r[0] in wanted)
        # одна нарочно битая строка: разбор не должен на ней падать
        writer.writerow([f"{LAST_DAY:%d.%m}", "LAMP-03", "", 0, 0, 0])


if __name__ == "__main__":
    use_utf8()
    write_csv(DATA / "sales.csv", days=3)
    write_csv(DATA / "sales_10days.csv")
    print(f"Записаны sales.csv и sales_10days.csv в {DATA}")
