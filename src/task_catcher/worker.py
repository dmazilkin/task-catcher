import asyncio

import aiosqlite
from telethon import TelegramClient, events

from task_catcher.config import load_settings
from task_catcher.db import IncomingMessage, init_db, save_message


def make_on_message(conn: aiosqlite.Connection):
    async def on_message(event: events.NewMessage.Event) -> None:
        if not event.raw_text:
            return

        message = IncomingMessage(
            chat_id=event.chat_id,
            message_id=event.id,
            sender_id=event.sender_id,
            sent_at=event.date,
            text=event.raw_text,
        )
        saved = await save_message(conn, message)
        state = "сохранено" if saved else "дубль, пропущено"
        print(
            f"[{message.sent_at.isoformat()}] "
            f"chat={message.chat_id} msg={message.message_id} ({state}): "
            f"{message.text}"
        )

    return on_message


async def main() -> None:
    settings = load_settings(require_chats=True)
    conn = await init_db(settings.db_path)
    client = TelegramClient("reader", settings.api_id, settings.api_hash)

    try:
        await client.start()
        await client.get_dialogs()  # прогревает кэш чатов для новой сессии
        client.add_event_handler(
            make_on_message(conn),
            events.NewMessage(chats=settings.chats),
        )

        print(
            f"Слушаю чаты {settings.chats} → {settings.db_path}, "
            "Ctrl+C для выхода"
        )
        await client.run_until_disconnected()
    finally:
        await client.disconnect()
        await conn.close()


def run() -> None:
    asyncio.run(main())


if __name__ == "__main__":
    run()
