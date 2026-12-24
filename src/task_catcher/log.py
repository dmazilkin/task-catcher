"""Общая настройка логирования для всех процессов."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from task_catcher.config import CONFIG


def log_path(name: str) -> Path:
    # Свой файл у каждого процесса: ротация одного файла из двух процессов ломается.
    return CONFIG.log_dir / f"{name}.log"


def setup_logging(name: str) -> None:
    """Всё пишется в файл, в консоль дополнительно идут предупреждения и ошибки."""
    path = log_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    file = RotatingFileHandler(
        path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[file, console],
    )
