import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# src/task_catcher/config.py → корень проекта.
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    api_id: int
    api_hash: str = field(repr=False)
    chats: tuple[int, ...]
    db_path: Path
    log_dir: Path
    poll_interval: float
    # Корень проекта агента (uv run agentic-harness запускается оттуда).
    # Нужен только dispatcher, поэтому не обязателен для listener.
    agent_dir: Path | None
    agent_timeout: float

    def __post_init__(self) -> None:
        if not self.chats:
            raise ValueError("CHATS пуст")


CONFIG = Config(
    api_id=int(os.environ["API_ID"]),
    api_hash=os.environ["API_HASH"],
    chats=tuple(int(x) for x in os.environ["CHATS"].split(",") if x.strip()),
    # Относительные пути считаются от корня проекта, абсолютные берутся как есть.
    db_path=PROJECT_ROOT / os.environ.get("DB_PATH", "task_catcher.db"),
    log_dir=PROJECT_ROOT / os.environ.get("LOG_DIR", "logs"),
    poll_interval=float(os.environ.get("POLL_INTERVAL", "1.0")),
    agent_dir=Path(os.environ["AGENT_DIR"]) if os.environ.get("AGENT_DIR") else None,
    agent_timeout=float(os.environ.get("AGENT_TIMEOUT", "600")),
)
