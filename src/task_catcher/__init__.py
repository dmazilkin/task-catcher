import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="task-catcher")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("list-chats", help="Показать ID и названия всех диалогов")
    subparsers.add_parser("listen", help="Слушать новые сообщения из CHATS (по умолчанию)")

    args = parser.parse_args()
    if args.command == "list-chats":
        from task_catcher.list_chats import main as list_chats_main

        list_chats_main()
    else:
        from task_catcher.worker import run

        run()


__all__ = ["main"]
