import asyncio
import logging
import textwrap

from sqlalchemy.ext.asyncio import AsyncEngine
from telethon import TelegramClient, events, utils

from task_catcher.config import CONFIG
from task_catcher.db import IncomingMessage, init_db, save_message
from task_catcher.log import log_path, setup_logging

logger = logging.getLogger("task_catcher.listener")
client = TelegramClient("listener", CONFIG.api_id, CONFIG.api_hash)


def format_message(message: IncomingMessage, title: str, status: str) -> str:
    time = message.sent_at.astimezone().strftime("%H:%M:%S")
    text = textwrap.indent(message.text, "    ")
    return f"{time}  {title} {message.chat_id}  [{status}]\n{text}"


def format_welcome() -> str:
    line = "-" * 50
    chats = "\n".join(f"    {chat_id}" for chat_id in CONFIG.chats)
    return (
        f"{line}\n"
        "Listener запущен. Для остановки: Ctrl+C\n"
        f"База: {CONFIG.db_path}\n"
        f"Лог: {log_path('listener')}\n"
        f"Чаты:\n{chats}\n"
        f"{line}"
    )


class Listener:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine

    async def on_message(self, event: events.NewMessage.Event) -> None:
        if not event.raw_text:
            return

        message = IncomingMessage(
            chat_id=event.chat_id,
            message_id=event.id,
            sender_id=event.sender_id,
            sent_at=event.date,
            text=event.raw_text,
        )
        ids = (message.chat_id, message.message_id)
        try:
            saved = await save_message(self.engine, message)
        except Exception:
            logger.exception("chat=%s msg=%s failed text=%r", *ids, message.text)
            status = "не добавлено: ошибка записи"
        else:
            result = "added" if saved else "duplicate"
            logger.info("chat=%s msg=%s %s text=%r", *ids, result, message.text)
            status = "добавлено" if saved else "не добавлено: дубль"
            title = utils.get_display_name(await event.get_chat())
            print(format_message(message, title, status))


async def main() -> None:
    engine = await init_db(CONFIG.db_path)
    listener = Listener(engine)
    client.add_event_handler(
        listener.on_message,
        events.NewMessage(chats=CONFIG.chats),
    )

    try:
        async with client:
            print(format_welcome())
            logger.info("started chats=%s", CONFIG.chats)
            await client.run_until_disconnected()
    finally:
        await engine.dispose()
        logger.info("stopped")
        print("База остановлена.")


def run() -> None:
    setup_logging("listener")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Listener остановлен.")
    except Exception:
        logger.exception("listener crashed.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    run()
