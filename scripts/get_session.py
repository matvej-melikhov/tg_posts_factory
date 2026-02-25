"""
Скрипт для получения Telethon StringSession.
Запустите один раз, скопируйте строку сессии в .env как TG_SESSION_STRING.

Использование:
    python scripts/get_session.py
"""
import asyncio
from telethon import TelegramClient
from telethon.sessions import StringSession


async def main():
    api_id = int(input("Введите TG_API_ID: "))
    api_hash = input("Введите TG_API_HASH: ").strip()

    async with TelegramClient(StringSession(), api_id, api_hash) as client:
        session_string = client.session.save()
        print("\n✅ Ваш TG_SESSION_STRING:")
        print(session_string)
        print("\nДобавьте его в .env файл как:")
        print(f"TG_SESSION_STRING={session_string}")


if __name__ == "__main__":
    asyncio.run(main())
