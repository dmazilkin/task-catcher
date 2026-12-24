import contextlib
import logging
import os
import signal
import subprocess
import time

from sqlalchemy import Engine

from task_catcher.config import CONFIG
from task_catcher.db import (
    DONE,
    FAILED,
    Message,
    claim_next,
    finish_message,
    init_db_sync,
    requeue_processing,
)
from task_catcher.log import log_path, setup_logging

logger = logging.getLogger("task_catcher.dispatcher")


def dispatch_message(message: Message) -> str:
    """Запускает агента на тексте сообщения и возвращает его ответ (stdout).

    Любая неудача (нет проекта агента, таймаут, код возврата не 0) — исключение.
    """
    if CONFIG.agent_dir is None:
        raise RuntimeError("AGENT_DIR не задан в .env")

    # `--prompt=<текст>` одним аргументом: текст, начинающийся с «-», не примется за флаг.
    cmd = ["uv", "run", "agentic-harness", f"--prompt={message.text}"]
    # VIRTUAL_ENV этого проекта сбил бы `uv run` в проекте агента.
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    # `uv run` запускает агента дочерним процессом, поэтому убить только `uv` мало:
    # своя группа процессов позволяет завершить их вместе (LLM-сервер в неё не входит).
    with subprocess.Popen(
        cmd,
        cwd=CONFIG.agent_dir,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        start_new_session=True,
    ) as proc:
        try:
            stdout, stderr = proc.communicate(timeout=CONFIG.agent_timeout)
        except BaseException as exc:
            # Таймаут, Ctrl+C и любой другой выход: сам Ctrl+C до чужой группы не дойдёт.
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            if isinstance(exc, subprocess.TimeoutExpired):
                raise RuntimeError(
                    f"таймаут агента ({CONFIG.agent_timeout:g} с)"
                ) from None
            raise

    if proc.returncode != 0:
        details = stderr.strip() or "stderr пуст"
        raise RuntimeError(f"агент завершился с кодом {proc.returncode}: {details}")
    return stdout.strip()


def process_next(engine: Engine) -> bool:
    message = claim_next(engine)  # задача уже зафиксирована как processing
    if message is None:
        return False

    ids = (message.id, message.chat_id, message.message_id)
    logger.info("id=%s chat=%s msg=%s claimed text=%r", *ids, message.text)
    print(f"[dispatch] id={message.id} chat={message.chat_id} msg={message.message_id}")
    started = time.monotonic()
    try:
        result = dispatch_message(message)  # здесь нет открытой транзакции
    except Exception as exc:
        duration = time.monotonic() - started
        logger.exception("id=%s chat=%s msg=%s failed in %.1fs", *ids, duration)
        finish_message(engine, message.id, FAILED, error=str(exc))
        print(f"[dispatch] ошибка при обработке id={message.id}: {exc}")
    else:
        duration = time.monotonic() - started
        logger.info(
            "id=%s chat=%s msg=%s done in %.1fs result=%r", *ids, duration, result
        )
        finish_message(engine, message.id, DONE, result=result)
        print(f"[dispatch] id={message.id} готово")
    return True


def main() -> None:
    engine = init_db_sync(CONFIG.db_path)

    try:
        requeued = requeue_processing(engine)
        if requeued:
            logger.info("requeued=%s", requeued)
            print(f"Возвращено в new зависших сообщений: {requeued}")

        print(
            f"Слушаю очередь в {CONFIG.db_path} "
            f"(интервал {CONFIG.poll_interval}s), Ctrl+C для выхода"
        )
        print(f"Лог: {log_path('dispatcher')}")
        logger.info("started db=%s", CONFIG.db_path)
        while True:
            if not process_next(engine):
                time.sleep(CONFIG.poll_interval)
    finally:
        engine.dispose()
        logger.info("stopped")


def run() -> None:
    setup_logging("dispatcher")
    try:
        main()
    except KeyboardInterrupt:
        print("\nОстановлено")
    except Exception:
        logger.exception("dispatcher crashed.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    run()
