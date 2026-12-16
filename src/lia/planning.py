"""Goal decomposition and dependency-aware planning.

MCC cell: CELL-006 (Planning)
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum


class StepStatus(Enum):
    PENDING = "pending"
    ACTIVE = "active"
    DONE = "done"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass
class Step:
    title: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    depends_on: list[str] = field(default_factory=list)
    status: StepStatus = StepStatus.PENDING
    note: str = ""


class Plan:
    def __init__(self, goal: str) -> None:
        self.goal = goal
        self.steps: list[Step] = []

    def add_step(self, title: str, depends_on: list[str] | None = None) -> Step:
        step = Step(title=title, depends_on=list(depends_on or []))
        self.steps.append(step)
        return step

    def _by_id(self, step_id: str) -> Step:
        for step in self.steps:
            if step.id == step_id:
                return step
        raise KeyError(step_id)

    def ordered_steps(self) -> list[Step]:
        """Topological order; raises ValueError on dependency cycles."""
        ordered: list[Step] = []
        visiting: set[str] = set()
        done: set[str] = set()

        def visit(step: Step) -> None:
            if step.id in done:
                return
            if step.id in visiting:
                raise ValueError(f"dependency cycle involving step '{step.title}'")
            visiting.add(step.id)
            for dep_id in step.depends_on:
                visit(self._by_id(dep_id))
            visiting.discard(step.id)
            done.add(step.id)
            ordered.append(step)

        for step in self.steps:
            visit(step)
        return ordered

    def ready_steps(self) -> list[Step]:
        done_ids = {s.id for s in self.steps if s.status is StepStatus.DONE}
        return [s for s in self.steps
                if s.status in (StepStatus.PENDING, StepStatus.ACTIVE)
                and all(dep in done_ids for dep in s.depends_on)]

    def complete(self, step_id: str, note: str = "") -> Step:
        step = self._by_id(step_id)
        step.status = StepStatus.DONE
        step.note = note
        return step

    def fail(self, step_id: str, note: str = "") -> Step:
        step = self._by_id(step_id)
        step.status = StepStatus.FAILED
        step.note = note
        # Dependents of a failed step become blocked until revised.
        for other in self.steps:
            if step_id in other.depends_on and other.status is StepStatus.PENDING:
                other.status = StepStatus.BLOCKED
        return step

    def revise_after_failure(self, failed_id: str, replacement_title: str) -> Step:
        """Insert a replacement step; blocked dependents now wait on it."""
        failed = self._by_id(failed_id)
        replacement = self.add_step(replacement_title,
                                    depends_on=list(failed.depends_on))
        for other in self.steps:
            if failed_id in other.depends_on:
                other.depends_on = [replacement.id if d == failed_id else d
                                    for d in other.depends_on]
                if other.status is StepStatus.BLOCKED:
                    other.status = StepStatus.PENDING
        return replacement

    @property
    def progress(self) -> float:
        if not self.steps:
            return 0.0
        return sum(1 for s in self.steps if s.status is StepStatus.DONE) / len(self.steps)

    @property
    def is_complete(self) -> bool:
        return bool(self.steps) and all(s.status is StepStatus.DONE for s in self.steps)

    def describe(self) -> str:
        lines = [f"Plan for: {self.goal} ({self.progress:.0%} done)"]
        for i, step in enumerate(self.ordered_steps(), 1):
            lines.append(f"{i}. [{step.status.value}] {step.title}")
        return "\n".join(lines)


# Explicit decomposition templates keyed by goal type. These are starting
# skeletons the user/engine can edit, not claims of understanding any goal.
_DECOMPOSITIONS: list[tuple[tuple[str, ...], list[str]]] = [
    (("app", "application", "program", "software", "game", "website"),
     ["Define requirements and scope", "Design architecture and interfaces",
      "Implement the core functionality", "Add the user interface",
      "Write and run tests", "Fix failures and polish", "Package and release"]),
    (("learn", "study", "master"),
     ["Survey the topic and list subtopics", "Gather reliable resources",
      "Study fundamentals with exercises", "Build a small practice project",
      "Review weak areas", "Test yourself on unseen problems"]),
    (("write", "essay", "book", "article", "story"),
     ["Define audience and purpose", "Research and collect material",
      "Create an outline", "Write the first draft",
      "Revise structure and clarity", "Proofread and publish"]),
    (("build", "make", "create"),
     ["Clarify the goal and constraints", "Research approaches",
      "Design the solution", "Build the first version",
      "Test against the goal", "Iterate and finish"]),
]


class Planner:
    def decompose(self, goal: str) -> Plan:
        lowered = goal.lower()
        titles: list[str] | None = None
        for keywords_, steps in _DECOMPOSITIONS:
            if any(k in lowered for k in keywords_):
                titles = steps
                break
        if titles is None:
            titles = ["Clarify the goal and success criteria",
                      "Gather needed information and resources",
                      "Break the work into concrete tasks",
                      "Execute the tasks in dependency order",
                      "Verify the result against the goal",
                      "Document what was learned"]
        plan = Plan(goal)
        previous: Step | None = None
        for title in titles:
            step = plan.add_step(title, depends_on=[previous.id] if previous else [])
            previous = step
        return plan
