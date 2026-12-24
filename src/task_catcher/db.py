"""Очередь сообщений на SQLite (SQLAlchemy).

Один файл базы, два процесса:
- listener (async, драйвер aiosqlite) только добавляет сообщения;
- dispatcher (sync, драйвер sqlite3) берёт сообщения по одному и меняет статус.

Модель и формат времени общие, функции разделены на async- и sync-часть.
Каждая операция — отдельная короткая транзакция, поэтому блокировка записи
не держится, пока работает агент.
Все метки времени: UTC, ISO 8601 (`datetime.now(UTC).isoformat()`).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import (
    URL,
    CheckConstraint,
    Engine,
    Index,
    Text,
    UniqueConstraint,
    column,
    create_engine,
    event,
    select,
    update,
)
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.schema import CreateIndex, CreateTable

# Сколько секунд соединение ждёт освобождения блокировки, прежде чем упасть
# с `database is locked` (пишущий в SQLite всегда один).
DB_TIMEOUT = 5.0

NEW = "new"
PROCESSING = "processing"
DONE = "done"
FAILED = "failed"


class Base(DeclarativeBase):
    # Без этого `str` стал бы VARCHAR, а STRICT-таблица его не принимает.
    type_annotation_map = {str: Text}


class Message(Base):
    """Строка таблицы `messages` — задача в очереди."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(column("status").in_([NEW, PROCESSING, DONE, FAILED])),
        UniqueConstraint("chat_id", "message_id"),
        Index("idx_messages_status_id", "status", "id"),
        {"sqlite_strict": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int]
    message_id: Mapped[int]
    sender_id: Mapped[int | None]
    sent_at: Mapped[str]
    text: Mapped[str]
    status: Mapped[str] = mapped_column(server_default=NEW)
    created_at: Mapped[str]
    started_at: Mapped[str | None]
    finished_at: Mapped[str | None]
    error: Mapped[str | None]
    result: Mapped[str | None]


@dataclass(frozen=True)
class IncomingMessage:
    chat_id: int
    message_id: int
    sender_id: int | None
    sent_at: datetime
    text: str


# `IF NOT EXISTS` в самом запросе: listener и dispatcher могут стартовать разом.
_SCHEMA = [
    CreateTable(Message.__table__, if_not_exists=True),
    *(CreateIndex(index, if_not_exists=True) for index in Message.__table__.indexes),
]


def now() -> str:
    return datetime.now(UTC).isoformat()


def _url(db_path: Path, driver: str) -> URL:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return URL.create(driver, database=str(db_path))


def _enable_wal(dbapi_connection, _connection_record) -> None:
    # Единственный текстовый запрос: для PRAGMA в SQLAlchemy нет конструкции.
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.close()


async def init_db(db_path: Path) -> AsyncEngine:
    """Создаёт engine и схему, если её ещё нет.

    Закрывать (`await engine.dispose()`) должен вызывающий код.
    """
    engine = create_async_engine(
        _url(db_path, "sqlite+aiosqlite"), connect_args={"timeout": DB_TIMEOUT}
    )
    event.listen(engine.sync_engine, "connect", _enable_wal)
    try:
        async with engine.begin() as conn:
            for statement in _SCHEMA:
                await conn.execute(statement)
    except BaseException:
        await engine.dispose()
        raise
    return engine


async def save_message(engine: AsyncEngine, message: IncomingMessage) -> bool:
    """Кладёт сообщение в очередь. `False`, если такое уже есть (дубль).

    Пропускается только дубль: прочие нарушения ограничений — исключение.
    """
    statement = (
        insert(Message)
        .values(
            chat_id=message.chat_id,
            message_id=message.message_id,
            sender_id=message.sender_id,
            sent_at=message.sent_at.astimezone(UTC).isoformat(),
            text=message.text,
            created_at=now(),
        )
        .on_conflict_do_nothing(index_elements=["chat_id", "message_id"])
    )
    async with engine.begin() as conn:
        result = await conn.execute(statement)
    return result.rowcount == 1


# ---------------------------------------------------------------- sync: dispatcher


def init_db_sync(db_path: Path) -> Engine:
    """Sync-аналог `init_db`. Закрывать (`engine.dispose()`) должен вызывающий код."""
    engine = create_engine(
        _url(db_path, "sqlite"), connect_args={"timeout": DB_TIMEOUT}
    )
    event.listen(engine, "connect", _enable_wal)
    try:
        with engine.begin() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)
    except BaseException:
        engine.dispose()
        raise
    return engine


def claim_next(engine: Engine) -> Message | None:
    """Атомарно берёт самое старое `new` в работу (`processing`)."""
    oldest = (
        select(Message.id)
        .where(Message.status == NEW)
        .order_by(Message.id)
        .limit(1)
        .scalar_subquery()
    )
    statement = (
        update(Message)
        .where(Message.id == oldest)
        .values(status=PROCESSING, started_at=now())
        .returning(Message)
    )
    # expire_on_commit=False: объект читается и после закрытия сессии.
    with Session(engine, expire_on_commit=False) as session, session.begin():
        return session.scalars(statement).one_or_none()


def finish_message(
    engine: Engine,
    row_id: int,
    status: str,
    error: str | None = None,
    result: str | None = None,
) -> None:
    """Записывает итог (статус, ошибка, ответ агента, время окончания) одним UPDATE."""
    statement = (
        update(Message)
        .where(Message.id == row_id)
        .values(status=status, error=error, result=result, finished_at=now())
    )
    with engine.begin() as conn:
        conn.execute(statement)


def requeue_processing(engine: Engine) -> int:
    """Возвращает в очередь задачи, брошенные при падении dispatcher.

    Корректно только для одного dispatcher.
    """
    statement = (
        update(Message)
        .where(Message.status == PROCESSING)
        .values(status=NEW, started_at=None)
    )
    with engine.begin() as conn:
        return conn.execute(statement).rowcount
