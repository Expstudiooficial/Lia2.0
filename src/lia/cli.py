"""A terminal entry point for the public LIA engine."""
from __future__ import annotations

import argparse
from pathlib import Path

from . import __version__
from .engine import LiaEngine
from .inspection import inspect_response
from .reasoning import Effort
from .web_research import ResearchError, parse_web_request, research


def _search(prompt: str) -> int | None:
    request = parse_web_request(prompt)
    if request is None:
        return None
    try:
        print(research(request).render())
    except ResearchError as exc:
        print(f"Search unavailable: {exc}")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LIA 2.0 public PI starter")
    parser.add_argument("question", nargs="?", help="Ask one question and exit")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--db", type=Path, help="Keep your chat and saved notes in this SQLite file")
    parser.add_argument("--effort", choices=[effort.value for effort in Effort], default="auto")
    parser.add_argument("--reasoning", action="store_true", help="Print recorded reasoning after each answer")
    args = parser.parse_args(argv)
    if args.question:
        result = _search(args.question)
        if result is not None:
            return result
    engine = LiaEngine(memory_path=args.db or ":memory:")
    effort = Effort(args.effort)
    chat = engine.memory.create_conversation("Terminal chat") if args.db else None
    last = None
    try:
        if args.question:
            last = engine.respond(args.question, effort=effort, conversation_id=chat)
            print(last.text)
            if args.reasoning:
                print(f"\n{inspect_response(last)}")
            return 0
        print(f"LIA {__version__} · {len(engine.templates):,} starter templates · {len(engine.kb):,} facts")
        print("Type a question, /why, /web <query>, or /quit.")
        while True:
            try:
                message = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if message.casefold() in {"/quit", "/exit"}:
                return 0
            if not message:
                continue
            if message.casefold() == "/why":
                print(inspect_response(last))
                continue
            if _search(message) is not None:
                continue
            last = engine.respond(message, effort=effort, conversation_id=chat)
            print(f"LIA: {last.text}")
            if args.reasoning:
                print(inspect_response(last))
    finally:
        engine.close()
