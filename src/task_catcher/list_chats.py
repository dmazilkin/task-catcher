from telethon.sync import TelegramClient

from task_catcher.config import load_settings


def main() -> None:
    settings = load_settings()

    with TelegramClient("reader", settings.api_id, settings.api_hash) as client:
        for d in client.iter_dialogs():
            print(d.id, d.name)


if __name__ == "__main__":
    main()
