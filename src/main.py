import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from .analyze import analyze, load_and_clean
from .console import use_utf8
from .llm_summary import check_llm, rewrite_lines, safe_reason, validate
from .summary import build_summary, problem_lines
from .telegram_send import send_to_telegram

ROOT = Path(__file__).resolve().parent.parent


def main():
    use_utf8()
    parser = argparse.ArgumentParser(description="Утренняя сводка по магазину")
    parser.add_argument("--data", default=ROOT / "data" / "sales.csv", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="не отправлять, только показать")
    parser.add_argument("--no-llm", action="store_true", help="только шаблонный текст")
    parser.add_argument("--check-llm", action="store_true", help="один тестовый вызов LLM")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")

    if args.check_llm:
        ok, reason = check_llm()
        print(f"{'OK' if ok else 'FAIL'}: {reason}")
        sys.exit(0 if ok else 1)

    try:
        rows, warnings = load_and_clean(args.data)
    except (OSError, ValueError) as error:
        sys.exit(f"Не удалось прочитать данные: {error}")
    for warning in warnings:
        print(f"CSV: {warning}")

    problems, no_trend, no_last_day = analyze(rows)
    lines = problem_lines(problems)
    used_llm, llm_reason = False, None
    if args.no_llm:
        llm_reason = "отключена флагом --no-llm"
    elif not lines:
        llm_reason = "нет проблем, переписывать нечего"
    else:
        try:
            new_lines = rewrite_lines(lines)
            if validate(new_lines, lines, problems):
                lines, used_llm = new_lines, True
            else:
                llm_reason = "ответ не прошёл проверку строк, артикулов, чисел или действий"
        except Exception as error:
            llm_reason = safe_reason(error)
        if llm_reason:
            print(f"LLM: {llm_reason}. Беру шаблон.")

    data_date = max(r["DATE"] for r in rows)
    total_skus = len({r["SKU"] for r in rows})
    text = build_summary(data_date, lines, problems, no_trend, no_last_day, total_skus, warnings)

    output = ROOT / "output"
    output.mkdir(exist_ok=True)
    (output / f"digest_{data_date:%m-%d}.md").write_text(text, encoding="utf-8")
    (output / f"digest_{data_date:%m-%d}.json").write_text(
        json.dumps({"llm": used_llm, "llm_reason": llm_reason, "problems": problems, "no_trend": no_trend, "no_last_day": no_last_day,
                    "csv_warnings": warnings, "summary": text}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    if args.dry_run:
        print(text)
    elif not send_to_telegram(text):
        sys.exit(1)


if __name__ == "__main__":
    main()
