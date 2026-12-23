import asyncio

import aiosqlite

from task_catcher.config import load_dispatcher_settings
from task_catcher.db import (
    StoredMessage,
    claim_next_pending,
    init_db,
    requeue_processing,
    update_message_status,
)


async def dispatch_message(message: StoredMessage) -> None:
    # Заглушка: здесь позже будет вызов агента через CLI
    print(
        f"[dispatch] id={message.id} chat={message.chat_id} "
        f"msg={message.message_id} sent_at={message.sent_at}: {message.text}"
    )


async def process_next(conn: aiosqlite.Connection) -> bool:
    message = await claim_next_pending(conn)
    if message is None:
        return False

    try:
        await dispatch_message(message)
    except Exception as exc:
        await update_message_status(conn, message.id, "failed")
        print(f"[dispatch] ошибка при обработке id={message.id}: {exc}")
    else:
        await update_message_status(conn, message.id, "done")
    return True


async def main() -> None:
    settings = load_dispatcher_settings()
    conn = await init_db(settings.db_path)

    try:
        requeued = await requeue_processing(conn)
        if requeued:
            print(f"Возвращено в pending зависших сообщений: {requeued}")

        print(
            f"Слушаю очередь в {settings.db_path} "
            f"(интервал {settings.poll_interval}s), Ctrl+C для выхода"
        )
        while True:
            processed = await process_next(conn)
            if not processed:
                await asyncio.sleep(settings.poll_interval)
    finally:
        await conn.close()


def run() -> None:
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nОстановлено")


if __name__ == "__main__":
    run()
