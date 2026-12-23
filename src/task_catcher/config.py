import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    api_id: int
    api_hash: str
    chats: list[int]
    db_path: Path


@dataclass(frozen=True)
class DispatcherSettings:
    db_path: Path
    poll_interval: float


def load_env(path: Path | None = None) -> None:
    if path is None:
        cwd_env = Path.cwd() / ".env"
        path = cwd_env if cwd_env.is_file() else Path(__file__).resolve().parents[2] / ".env"
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        os.environ.setdefault(key, value)


def load_settings(require_chats: bool = False) -> Settings:
    load_env()
    api_id = int(os.environ["API_ID"])
    api_hash = os.environ["API_HASH"]
    raw_chats = os.environ.get("CHATS", "")
    chats = [int(x) for x in raw_chats.split(",") if x.strip()]
    if require_chats and not chats:
        raise SystemExit("CHATS пуст")
    db_path = Path(os.environ.get("DB_PATH", "task_catcher.db"))
    return Settings(api_id=api_id, api_hash=api_hash, chats=chats, db_path=db_path)


def load_dispatcher_settings() -> DispatcherSettings:
    load_env()
    db_path = Path(os.environ.get("DB_PATH", "task_catcher.db"))
    poll_interval = float(os.environ.get("POLL_INTERVAL", "1.0"))
    return DispatcherSettings(db_path=db_path, poll_interval=poll_interval)
