"""Review a local label request across multiple invocations."""

import argparse
import json
import sys
from pathlib import Path

from .graph import workflow
from .model import Action, Conflict, ReceiptError
from .printer import LabelDesk


def handle(args):
    req = Action("local", args.task, "label", {"order": args.order})
    root = args.directory
    root.mkdir(parents=True, exist_ok=True)
    desk = LabelDesk(root / "receiver.sqlite", keyed=True)
    with workflow(root, req, desk) as flow:
        if args.command == "start":
            flow.start()
        elif not flow.snapshot().values:
            raise Conflict("start the request first")
        elif args.command in ("allow", "deny"):
            flow.reply(review_id=args.review_id, approve=args.command == "allow")
        elif args.command == "resume":
            flow.resume()
        current = flow.ledger.get(req)
        details = {
            "identity": req.identity,
            "status": current.status,
            "next": list(flow.snapshot().next),
            "review": flow.pending(),
            "result": current.result,
        }
        if args.events:
            details["events"] = flow.ledger.events(req)
        return details


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("start", "status", "allow", "deny", "resume"))
    parser.add_argument("--review-id", help="copy the ID from the reviewed request")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--task", default="pack-17")
    parser.add_argument("--order", default="A104")
    parser.add_argument("--events", action="store_true")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(handle(args), indent=2, ensure_ascii=False))
    except (ReceiptError, OSError, ValueError) as exc:
        print(f"tool-receipts: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
