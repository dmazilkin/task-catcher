from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    sender_id INTEGER,
    sent_at TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(chat_id, message_id)
);

CREATE INDEX IF NOT EXISTS idx_messages_status ON messages(status);
"""


@dataclass(frozen=True)
class IncomingMessage:
    chat_id: int
    message_id: int
    sender_id: int | None
    sent_at: datetime
    text: str


async def init_db(db_path: Path) -> aiosqlite.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = await aiosqlite.connect(db_path)
    await conn.execute("PRAGMA journal_mode=WAL")
    await conn.executescript(SCHEMA)
    return conn


async def save_message(conn: aiosqlite.Connection, message: IncomingMessage) -> bool:
    async with conn.execute(
        """
        INSERT OR IGNORE INTO messages (chat_id, message_id, sender_id, sent_at, text)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            message.chat_id,
            message.message_id,
            message.sender_id,
            message.sent_at.isoformat(),
            message.text,
        ),
    ) as cursor:
        saved = cursor.rowcount == 1
    await conn.commit()
    return saved
