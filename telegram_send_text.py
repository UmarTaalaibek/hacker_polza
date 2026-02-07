#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Скрипт отправки текста из .txt файла в приватный Telegram-чат через бота.

Как использовать:
1) Создать бота у @BotFather и получить TOKEN
2) Узнать chat_id:
   - написать боту сообщение
   - открыть getUpdates и посмотреть chat.id
3) Запуск:

  export TG_BOT_TOKEN="123:ABC..."
  export TG_CHAT_ID="123456789"
  python telegram_send_text.py --file message.txt

Также можно передать --token и --chat-id параметрами.
"""

import argparse
import os
import sys
import requests


def send_message(token: str, chat_id: str, text: str) -> None:
    """Отправляет сообщение в Telegram через Bot API."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }

    # timeout нужен, чтобы скрипт не зависал при проблемах сети
    r = requests.post(url, json=payload, timeout=10)

    if not r.ok:
        # Возвращаем понятную ошибку
        raise RuntimeError(f"Ошибка Telegram API: {r.status_code} {r.text}")


def main():
    ap = argparse.ArgumentParser(description="Отправка текста из .txt файла в Telegram")
    ap.add_argument("--file", required=True, help="Путь к .txt файлу")
    ap.add_argument("--token", default=os.getenv("TG_BOT_TOKEN"), help="Токен бота (или env TG_BOT_TOKEN)")
    ap.add_argument("--chat-id", default=os.getenv("TG_CHAT_ID"), help="Chat ID (или env TG_CHAT_ID)")
    args = ap.parse_args()

    # Проверяем входные данные
    if not args.token or not args.chat_id:
        print("Не указан token/chat-id. Укажи --token и --chat-id или env TG_BOT_TOKEN / TG_CHAT_ID.", file=sys.stderr)
        sys.exit(2)

    with open(args.file, "r", encoding="utf-8") as f:
        text = f.read().strip()

    if not text:
        print("Файл пустой.", file=sys.stderr)
        sys.exit(2)

    send_message(args.token, args.chat_id, text)
    print("OK: сообщение отправлено")


if __name__ == "__main__":
    main()
