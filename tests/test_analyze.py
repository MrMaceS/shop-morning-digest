from datetime import date, timedelta

import pytest

from src.analyze import analyze, load_and_clean
from src.generate_data import write_csv
from src.llm_summary import validate
from src.summary import build_summary, problem_lines


def rows(sku="A01", orders=(10,) * 10, stock=500, ad=50, revenue_per_order=100):
    start = date(2026, 12, 31) - timedelta(days=len(orders) - 1)
    return [{"DATE": start + timedelta(days=i), "SKU": sku, "ЗАКАЗЫ": o,
             "ВЫРУЧКА": o * revenue_per_order, "РЕКЛАМА": ad, "ОСТАТОК": stock}
            for i, o in enumerate(orders)]


def kinds(data):
    return {(p["sku"], p["type"]) for p in analyze(data)[0]}


PLANTED = {("LAMP-01", "high_drr"), ("LAMP-02", "wasted_ad"), ("MUG-01", "low_stock"),
           ("MUG-02", "out_of_stock"), ("TOWEL-02", "low_stock")}


@pytest.mark.parametrize("days, expected", [(3, PLANTED), (10, PLANTED | {("TOWEL-01", "sales_drop")})])
def test_demo_data_finds_exactly_planted_anomalies(tmp_path, days, expected):
    write_csv(tmp_path / "sales.csv", days=days)
    data, warnings = load_and_clean(tmp_path / "sales.csv")
    assert kinds(data) == expected
    assert len(warnings) == 1


def test_healthy_sku_is_silent():
    assert analyze(rows()) == ([], [], [])


@pytest.mark.parametrize("days", [1, 2, 3, 9])
def test_short_history_disables_only_the_trend(days):
    orders = (10,) * (days - 1) + (1,)
    problems, no_trend, _ = analyze(rows(orders=orders, stock=5, ad=300))
    found = {p["type"] for p in problems}
    assert "sales_drop" not in found
    assert "low_stock" in found
    assert no_trend == ["A01"]


def test_drr_works_on_one_day():
    assert ("A01", "high_drr") in kinds(rows(orders=(10,), ad=600))


def test_summary_says_trend_is_not_checked():
    data = rows(orders=(10, 10, 10))
    problems, no_trend, no_last_day = analyze(data)
    text = build_summary(data[-1]["DATE"], [], problems, no_trend, no_last_day, 1, [])
    assert "Мало данных для тренда" in text


def test_new_year_order_and_tz_number_format(tmp_path):
    path = tmp_path / "sales.csv"
    path.write_text("DATE,SKU,ЗАКАЗЫ,ВЫРУЧКА,РЕКЛАМА,ОСТАТОК\n"
                    "01.01,MUG-12,18,6 120,1 450,0\n"
                    "31.12,MUG-12,18,6 120,1 450,40\n", encoding="utf-8")
    data, warnings = load_and_clean(path)
    ordered = sorted(data, key=lambda r: r["DATE"])
    assert not warnings
    assert [f"{r['DATE']:%d.%m}" for r in ordered] == ["31.12", "01.01"]
    assert (ordered[1]["DATE"] - ordered[0]["DATE"]).days == 1
    assert ordered[0]["ВЫРУЧКА"] == 6120
    assert kinds(data) == {("MUG-12", "out_of_stock")}  # последний день 01.01, не 31.12


def test_small_numbers_do_not_trigger_drop():
    assert ("A01", "sales_drop") not in kinds(rows(orders=(2,) * 7 + (1,) * 3))


def test_llm_cannot_change_numbers_or_actions():
    problems = analyze(rows(stock=5))[0]
    lines = problem_lines(problems)
    assert validate(lines, lines, problems)
    assert not validate([lines[0].replace("5 шт", "50 шт")], lines, problems)
    assert not validate([lines[0].replace("A01", "B07")], lines, problems)
    assert not validate([lines[0] + " и поднять цену"], lines, problems)
    assert not validate(lines + ["🔴 Z99: выдумка"], lines, problems)
