"""Run from the root with PYTHONPATH=src. See README.md beside this script."""

from __future__ import annotations

import argparse
from collections import Counter
import gzip
import hashlib
import importlib
import json
from pathlib import Path
import random
import sys
import time

from scenarios import verdict
from lia import LiaEngine, Effort, __version__
from lia.memory import Memory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["public", "private", "coding"])
    parser.add_argument(
        "--out", type=Path, required=True, help="New .jsonl or .jsonl.gz file"
    )
    parser.add_argument("--group", nargs="+", help="Only these families")
    parser.add_argument("--sample", type=int, help="Maximum cases per family")
    parser.add_argument("--seed", type=int, default=1907)
    parser.add_argument("--strict", action="store_true", help="Fail if any case missed")
    parser.add_argument("--normal-memory", action="store_true")
    parser.add_argument(
        "--start",
        type=int,
        default=0,
        help="Skip this many cases for resuming a partial run",
    )
    parser.add_argument("--effort", default="auto", choices=[e.value for e in Effort])
    args = parser.parse_args()
    module = importlib.import_module(args.suite + "_cases")
    cases = list(module.cases(random.Random(args.seed)))
    dialogs = [case.prompts for case in cases]
    if len(set(dialogs)) != len(dialogs):
        raise ValueError(
            f"Duplicate prompts: {[k for k,v in Counter(dialogs).items() if v>1][:3]}"
        )
    if not cases or len(cases) < (2000 if args.suite == "media" else 10_000):
        raise ValueError("Incomplete suite")
    if args.group and not set(args.group) <= set(c.group for c in cases):
        parser.error("Unknown group")
    failures = Counter()
    seen = Counter()
    submitted = set()
    turns = 0
    start = time.monotonic()
    engine = (
        None if args.suite == "media" else LiaEngine(low_memory=not args.normal_memory)
    )
    print(
        f"LIA {__version__} | {args.suite} | seed {args.seed} | {len(cases)} cases | {len(engine.templates) if engine else 0} templates | {args.effort}",
        flush=True,
    )
    check = getattr(module, "validate", verdict)
    output = gzip.open if args.out.suffix == ".gz" else open
    try:
        with output(args.out, "xt", encoding="utf-8") as log:
            for index, case in enumerate(cases, 1):
                if index <= args.start or args.group and case.group not in args.group:
                    continue
                if args.sample and seen[case.group] >= args.sample:
                    continue
                key = hashlib.sha256(
                    json.dumps(case.prompts, ensure_ascii=False).encode()
                ).hexdigest()
                submitted.add(key)
                seen[case.group] += 1
                replies = []
                intents = []
                error = ""
                t = time.perf_counter()
                try:
                    if engine:
                        # Keep indexes warm while isolating chat, preference and profile records.
                        engine.memory.close()
                        engine.memory = Memory(":memory:")
                        cid = engine.memory.create_conversation(
                            space="code" if args.suite == "coding" else "chat"
                        )
                        for prompt in case.prompts:
                            turns += 1
                            answer = engine.respond(
                                prompt,
                                effort=Effort(args.effort),
                                conversation_id=cid,
                                store_as=prompt,
                            )
                            replies.append(answer.text)
                            intents.append(answer.intent)
                    else:
                        replies.extend(module.plan(case.prompts))
                        turns += len(replies)
                    ok = bool(check(case, replies))
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"[:300]
                    ok = False
                ms = round((time.perf_counter() - t) * 1000, 3)
                if not ok:
                    failures[case.group] += 1
                log.write(
                    json.dumps(
                        dict(
                            id=key,
                            index=index,
                            group=case.group,
                            prompts=case.prompts,
                            check=case.check,
                            expected=case.expected,
                            actual=replies,
                            intents=intents,
                            passed=ok,
                            ms=ms,
                            error=error,
                        ),
                        ensure_ascii=False,
                        allow_nan=False,
                    )
                    + "\n"
                )
                if len(submitted) % 500 == 0:
                    log.flush()
                    print(
                        f"{len(submitted)} complete, {sum(failures.values())} misses in {time.monotonic()-start:.1f}s",
                        flush=True,
                    )
    finally:
        if engine:
            engine.close()
        if hasattr(module, "close"):
            module.close()
    if not submitted:
        parser.error("No cases selected")
    for group, n in seen.items():
        print(f"{group}: {n-failures[group]}/{n}")
    print(
        f"{len(submitted)-sum(failures.values())}/{len(submitted)} passed | {turns} turns | {time.monotonic()-start:.2f}s"
    )
    return int(args.strict and bool(failures))


if __name__ == "__main__":
    sys.exit(main())
