"""Cooperative, request-local limits and observable work for the PI solvers.

Numbers count the operations defined by each algorithm, not CPU instructions.
Memory limits apply to explicit search state, not the Python process.
"""

from __future__ import annotations

import time
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Callable

from .reasoning import BUDGETS, Budget, Effort


class LimitReached(Exception):
    """No conclusion can be certified within the remaining search budget."""


@dataclass(frozen=True)
class Limits:
    seconds: float | None = None
    operations: int | None = None
    depth: int | None = None
    memory_mib: int | None = None
    verification: int | None = None

    def __post_init__(self):
        if self.seconds is not None and (
            type(self.seconds) not in (int, float) or not 0 < self.seconds <= 600
        ):
            raise ValueError("Time limit must be positive and at most 600 seconds.")
        for name, lo, hi in (
            ("operations", 1, 5000000),
            ("depth", 1, 96),
            ("memory_mib", 1, 256),
            ("verification", 0, 3),
        ):
            v = getattr(self, name)
            if v is not None and (type(v) is not int or not lo <= v <= hi):
                raise ValueError(
                    f"{name} must be a whole number between {lo} and {hi}."
                )


@dataclass(frozen=True)
class Activity:
    stage: str
    label: str
    operations: int
    elapsed: float


@dataclass(frozen=True)
class Answer:
    text: str
    intent: str
    score: float = 0.85
    evidence: tuple[str, ...] = ()
    value: str = ""


active: ContextVar[Turn | None] = ContextVar("active_turn", default=None)


class Turn:
    def __init__(
        self,
        effort: Effort,
        limits: Limits | None = None,
        cancel=None,
        observe: Callable[[Activity], None] | None = None,
    ):
        self.started = time.monotonic()
        self.limits = limits or Limits()
        self.requested = effort
        self.cancel = cancel
        self.observe = observe
        self.operations = 0
        self.deepest = 0
        self.records = []
        self.corrections = {}
        self.store = None
        self.library = None
        self.references = []
        self.writes = {}
        self.language = "en"
        self.graph_ops = 0
        self._next_update = 0.0
        self._last_stage = ""
        self.select(1)

    def select(self, complexity):
        from .reasoning import Reasoner

        self.effort = (
            Reasoner.select_effort(complexity)
            if self.requested == Effort.AUTO
            else self.requested
        )
        default = BUDGETS[self.effort]
        self.budget = Budget(
            self.limits.operations or default.max_operations,
            self.limits.depth or default.max_depth,
            self.limits.seconds or default.max_seconds,
            default.strategies,
        )
        level = list(BUDGETS).index(self.effort)
        self.verification = (
            self.limits.verification
            if self.limits.verification is not None
            else (0, 1, 1, 2, 3)[level]
        )
        self.memory = (
            (self.limits.memory_mib or (1, 4, 12, 32, 64)[level]) * 1024 * 1024
        )

    def __enter__(self):
        self._token = active.set(self)
        return self

    def __exit__(self, *args):
        active.reset(self._token)

    def check(self, *, timed=True):
        if self.cancel is not None and self.cancel.is_set():
            raise InterruptedError("Cancelled")
        if timed and time.monotonic() - self.started > self.budget.max_seconds:
            raise LimitReached("time")

    def charge(self, n=1, *, depth=0, bytes_used=0):
        self.check()
        if depth > self.budget.max_depth:
            raise LimitReached("depth")
        if self.operations + n > self.budget.max_operations:
            raise LimitReached("operation")
        if bytes_used > self.memory:
            raise LimitReached("search memory")
        self.operations += n
        self.deepest = max(self.deepest, depth)
        if (
            self.observe
            and self.operations % 256 == 0
            and time.monotonic() > self._next_update
        ):
            self.event("search", f"{self.operations:,} operations", persist=False)

    def event(self, stage, label, *, persist=True):
        self.check(timed=False)
        now = time.monotonic()
        if persist and len(self.records) < 64:
            self.records.append(f"{stage} · {label}")
        self._last_stage = stage
        if self.observe:
            self._next_update = now + 0.12
            self.observe(Activity(stage, label, self.operations, now - self.started))
        self.check(timed=False)

    def graph(self, n):
        self.graph_ops += n
        self.check(timed=self.limits.seconds is not None)
        if (
            self.limits.operations
            and self.graph_ops + self.operations > self.limits.operations
        ):
            raise LimitReached("operation")

    def summary(self):
        return [
            *self.records,
            f"Graph operations {self.graph_ops:,} · search operations {self.operations:,} / {self.budget.max_operations:,} · deepest search {self.deepest} / {self.budget.max_depth} · elapsed {(time.monotonic()-self.started)*1000:.1f} ms",
        ]
