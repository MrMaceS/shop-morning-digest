import os

import requests


def send_to_telegram(message):
    """True, если отправлено. Текст ошибки requests не печатаем: в нём URL с токеном."""
    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("Нет TELEGRAM_BOT_TOKEN или TELEGRAM_CHAT_ID в .env")
        return False
    try:
        response = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                 json={"chat_id": chat_id, "text": message}, timeout=15)
    except Exception as error:  # любой traceback здесь может содержать URL с токеном
        print(f"Telegram недоступен: {type(error).__name__}")
        return False
    if not response.ok:
        print(f"Telegram вернул {response.status_code}: проверьте токен и chat_id")
        return False
    print("Сводка отправлена в Telegram.")
    return True
