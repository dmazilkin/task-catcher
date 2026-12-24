import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="task-catcher")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("list-chats", help="Показать ID и названия всех диалогов")
    subparsers.add_parser(
        "listen", help="Слушать новые сообщения из CHATS (по умолчанию)"
    )
    subparsers.add_parser("dispatch", help="Обрабатывать сообщения со статусом new")

    args = parser.parse_args()
    if args.command == "list-chats":
        from task_catcher.list_chats import main as list_chats_main

        list_chats_main()
    elif args.command == "dispatch":
        from task_catcher.dispatcher import run as dispatch_run

        dispatch_run()
    else:
        from task_catcher.listener import run

        run()


__all__ = ["main"]
