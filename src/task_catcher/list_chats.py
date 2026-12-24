from telethon.sync import TelegramClient

from task_catcher.config import CONFIG


def main() -> None:
    with TelegramClient("listener", CONFIG.api_id, CONFIG.api_hash) as client:
        for d in client.iter_dialogs():
            print(d.id, d.name)


if __name__ == "__main__":
    main()
