"""Command line: python -m support_agent <command>"""

import argparse
import logging
import sys
import time

from .config import Settings, load_settings
from .demo import DemoMailbox
from .models import MailboxError, ModelError, Result
from .service import create_service, gmail_service


def show(results: list[Result], with_drafts: bool = False) -> None:
    if not results:
        print("No new email to handle.")
    for result in results:
        category = f" ({result.category.value})" if result.category else ""
        print(f"[{result.status.value}] {result.sender}: {result.subject}{category}")
        if result.reason:
            print(f"    {result.reason}")
        if with_drafts and result.draft:
            print("\n" + result.draft + "\n")


def watch(settings: Settings) -> None:
    service = gmail_service(settings)
    print(f"Checking every {settings.poll_seconds} seconds. Press Ctrl+C to stop.")
    while True:
        try:
            show(service.process_inbox())
        except (MailboxError, ModelError) as error:  # often a network problem, so try again next time
            print(f"Error: {error}", file=sys.stderr)
        time.sleep(settings.poll_seconds)


def serve(settings: Settings, host: str, port: int) -> None:
    import uvicorn

    from .api import create_app

    uvicorn.run(create_app(settings), host=host, port=port)


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m support_agent")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="handle three sample emails, no Gmail needed")
    commands.add_parser("scan", help="check Gmail once and save draft replies")
    commands.add_parser("watch", help="keep checking Gmail")
    commands.add_parser("index", help="update the search index from the data folder")
    api = commands.add_parser("serve", help="start the HTTP API")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    try:
        settings = load_settings()
        if args.command == "demo":
            show(create_service(settings, DemoMailbox(), demo=True).process_inbox(), with_drafts=True)
        elif args.command == "scan":
            show(gmail_service(settings).process_inbox())
        elif args.command == "watch":
            watch(settings)
        elif args.command == "index":
            from .knowledge import KnowledgeBase

            count = KnowledgeBase(settings.var_dir / "knowledge").sync(settings.knowledge_dir)
            print(f"Index is up to date: {count} passages.")
        else:
            serve(settings, args.host, args.port)
    except (MailboxError, ModelError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
