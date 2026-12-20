"""Rule-based forward/backward chaining with adaptive bounded search.

MCC cell: CELL-004 (Reasoning)
Levels differ measurably: operation budget, time budget, search depth and
which strategies run. Every run produces a trace and detects cycles.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .knowledge import Fact, KnowledgeBase, normalize_term


class Effort(Enum):
    AUTO = "auto"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    EXTRA_HIGH = "extra_high"
    ULTRA_HIGH = "ultra_high"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            normalized = "_".join(value.strip().lower().replace("-", " ").split())
            return next((e for e in cls if e.value == normalized), None)
        return None


@dataclass(frozen=True)
class Budget:
    max_operations: int
    max_depth: int
    max_seconds: float
    strategies: tuple[str, ...]


# Budgets (run 12): Andrej asked for longer reasoning in spirit
# (~0.5s LOW / 1s MEDIUM / 5s HIGH). No artificial sleeps: the
# larger operation/depth budgets buy genuinely more work --
# multi-pass verification, alternative paths, contradiction
# sweeps -- bounded by the time caps so tests stay feasible.
BUDGETS = {
    Effort.LOW: Budget(300, 2, 0.5, ("forward", "verify")),
    Effort.MEDIUM: Budget(3000, 6, 2.0,
                          ("forward", "backward", "verify")),
    Effort.HIGH: Budget(30000, 14, 10.0,
                        ("forward", "backward", "hypotheses",
                         "verify", "alternatives", "contradictions")),
    Effort.EXTRA_HIGH: Budget(180000, 28, 60.0,
        ("forward", "backward", "hypotheses", "verify", "alternatives",
         "contradictions", "cross_check")),
    Effort.ULTRA_HIGH: Budget(1200000, 64, 300.0,
        ("forward", "backward", "hypotheses", "verify", "alternatives",
         "contradictions", "cross_check", "enumerate")),
}

Triple = tuple[str, str, str]
Pattern = tuple[str, str, str]  # elements may be ?variables


@dataclass
class Rule:
    id: str
    premises: tuple[Pattern, ...]
    conclusion: Pattern
    confidence: float = 0.95
    description: str = ""


DEFAULT_RULES = [
    Rule("R-ISA-TRANSITIVE",
         (("?x", "is_a", "?y"), ("?y", "is_a", "?z")),
         ("?x", "is_a", "?z"), 0.99, "is_a is transitive"),
    Rule("R-PART-TRANSITIVE",
         (("?x", "part_of", "?y"), ("?y", "part_of", "?z")),
         ("?x", "part_of", "?z"), 0.95, "part_of is transitive"),
    Rule("R-LOCATED-TRANSITIVE",
         (("?x", "located_in", "?y"), ("?y", "located_in", "?z")),
         ("?x", "located_in", "?z"), 0.95, "located_in is transitive"),
    Rule("R-CAUSES-TRANSITIVE",
         (("?x", "causes", "?y"), ("?y", "causes", "?z")),
         ("?x", "causes", "?z"), 0.8, "causal chains propagate with lower confidence"),
    Rule("R-HAS-INHERIT",
         (("?x", "is_a", "?y"), ("?y", "has", "?z")),
         ("?x", "has", "?z"), 0.85, "members inherit typical properties of their class"),
    Rule("R-CAPITAL-LOCATED",
         (("?x", "capital_of", "?y"), ("?y", "located_in", "?z")),
         ("?x", "located_in", "?z"), 0.95,
         "a capital is located where its country is located"),
    Rule("R-CAPITAL-LANGUAGE",
         (("?x", "capital_of", "?y"), ("?y", "official_language", "?z")),
         ("?x", "official_language", "?z"), 0.9,
         "a capital shares its country's official language"),
    Rule("R-FLOWS-INTO-TRANSITIVE",
         (("?x", "flows_into", "?y"), ("?y", "flows_into", "?z")),
         ("?x", "flows_into", "?z"), 0.9,
         "water flowing into a river reaches that river's mouth"),
    Rule("R-BORDERS-SYMMETRIC",
         (("?x", "borders", "?y"),), ("?y", "borders", "?x"), 0.99,
         "bordering is symmetric"),
    Rule("R-RELATED-SYMMETRIC",
         (("?x", "related_to", "?y"),), ("?y", "related_to", "?x"),
         0.9, "relatedness is symmetric"),
    Rule("R-PART-LOCATED",
         (("?x", "part_of", "?y"), ("?y", "located_in", "?z")),
         ("?x", "located_in", "?z"), 0.9,
         "a part is located where its whole is located"),
    Rule("R-LANGUAGE-SCRIPT",
         (("?x", "official_language", "?y"),
          ("?y", "uses_script", "?z")),
         ("?x", "uses_script", "?z"), 0.85,
         "a country uses the script of its official language"),
    Rule("R-FLOWS-THROUGH-LOCATED",
         (("?x", "flows_through", "?y"), ("?y", "located_in", "?z")),
         ("?x", "flows_through", "?z"), 0.8,
         "a river flowing through a city flows through its country"),
    Rule("R-CAN-INHERIT",
         (("?x", "is_a", "?y"), ("?y", "can", "?z")),
         ("?x", "can", "?z"), 0.8, "members inherit typical abilities of their class"),
]

# Comparative relations are transitive (Jupiter > Saturn > Earth by
# diameter implies Jupiter > Earth); each comparative also has an
# inverse (larger_than <-> smaller_than) so a chain stored in one
# direction answers questions asked in the other.
COMPARATIVES = {
    "larger_than": "smaller_than", "smaller_than": "larger_than",
    "heavier_than": "lighter_than", "lighter_than": "heavier_than",
    "taller_than": "shorter_than", "shorter_than": "taller_than",
    "faster_than": "slower_than", "slower_than": "faster_than",
    "older_than": "younger_than", "younger_than": "older_than",
    "hotter_than": "colder_than", "colder_than": "hotter_than",
    "closer_than": "farther_than", "farther_than": "closer_than",
}
# Inverse (non-comparative) relation pairs.
INVERSES = {
    "capital_of": "has_capital", "has_capital": "capital_of",
    "part_of": "has_part", "has_part": "part_of",
    "located_in": "contains", "contains": "located_in",
    "causes": "caused_by", "caused_by": "causes",
    "orbits": "orbited_by", "orbited_by": "orbits",
    "flows_into": "receives_water_from",
    "receives_water_from": "flows_into",
}
for _pred, _inv in sorted({**COMPARATIVES, **INVERSES}.items()):
    if _pred in COMPARATIVES:
        DEFAULT_RULES.append(Rule(
            f"R-{_pred.upper().replace('_', '-')}-TRANSITIVE",
            (("?x", _pred, "?y"), ("?y", _pred, "?z")),
            ("?x", _pred, "?z"), 0.97, f"{_pred} is transitive"))
    DEFAULT_RULES.append(Rule(
        f"R-{_pred.upper().replace('_', '-')}-INVERSE",
        (("?x", _pred, "?y"),), ("?y", _inv, "?x"), 0.99,
        f"{_inv} is the inverse of {_pred}"))


@dataclass
class ReasoningResult:
    conclusion: Optional[Triple]
    proven: bool
    confidence: float
    effort: Effort
    operations: int
    trace: list[str] = field(default_factory=list)
    exhausted: bool = False
    explanation: str = ""

    @property
    def trace_length(self) -> int:
        """Number of reasoning steps recorded (run 12: exposed so
        effort levels are measurable, not just claimed)."""
        return len(self.trace)


def _is_var(term: str) -> bool:
    return term.startswith("?")


def _unify(pattern: Pattern, triple: Triple, bindings: dict) -> Optional[dict]:
    merged = dict(bindings)
    for p, value in zip(pattern, triple):
        if _is_var(p):
            if p in merged and merged[p] != value:
                return None
            merged[p] = value
        elif p != value:
            return None
    return merged


def _apply(pattern: Pattern, bindings: dict) -> Optional[Triple]:
    out = []
    for p in pattern:
        if _is_var(p):
            if p not in bindings:
                return None
            out.append(bindings[p])
        else:
            out.append(p)
    return tuple(out)  # type: ignore[return-value]


class Reasoner:
    def __init__(self, kb: KnowledgeBase, rules: list[Rule] | None = None,
                 budget_scale: float = 1.0) -> None:
        """``budget_scale`` > 1 trades time for depth of search: the
        operation and time budgets scale, depth/strategies do not.
        Low-memory mode uses 2.0 -- chaining state is bounded by the
        operation budget and the KB size, not by template-library
        size, so extra reasoning ops cost seconds, not gigabytes."""
        self.kb = kb
        self.rules = list(rules) if rules is not None else list(DEFAULT_RULES)
        _scale = float(budget_scale)
        if _scale != _scale or _scale in (float("inf"), float("-inf")):
            _scale = 1.0
        self.budget_scale = min(100.0, max(0.1, _scale))

    def _budget(self, effort: Effort) -> Budget:
        if effort == Effort.AUTO:
            effort = Effort.MEDIUM
        base = BUDGETS[effort]
        from .deliberation import active
        turn = active.get()
        if turn and turn.limits != type(turn.limits)():
            caps = turn.limits
            return Budget(caps.operations or int(base.max_operations * self.budget_scale),
                          caps.depth or base.max_depth, caps.seconds or min(600, base.max_seconds * self.budget_scale),
                          base.strategies)
        if self.budget_scale == 1.0:
            return base
        return Budget(
            max_operations=int(base.max_operations * self.budget_scale),
            max_depth=base.max_depth,
            max_seconds=base.max_seconds * self.budget_scale,
            strategies=base.strategies)

    # -- effort selection -----------------------------------------------------
    @staticmethod
    def select_effort(complexity: int) -> Effort:
        """AUTO policy: complexity is an explicit score from the engine."""
        if complexity <= 1:
            return Effort.LOW
        if complexity <= 4:
            return Effort.MEDIUM
        if complexity >= 26:
            return Effort.ULTRA_HIGH
        if complexity >= 14:
            return Effort.EXTRA_HIGH
        return Effort.HIGH

    def resolve(self, effort: Effort, complexity: int = 1) -> Effort:
        return self.select_effort(complexity) if effort is Effort.AUTO else effort

    # -- forward chaining --------------------------------------------------------
    def forward_chain(self, effort: Effort = Effort.MEDIUM,
                      goal: Optional[Triple] = None) -> ReasoningResult:
        budget = self._budget(effort)
        from .deliberation import active
        turn = active.get()
        if turn:
            turn.event("graph", "Forward chaining")
        started = time.monotonic()
        known: dict[Triple, Fact] = {f.triple(): f for f in self.kb.facts}
        # Predicate index: joins touch only relevant facts, so the operation
        # budget measures real inference work, not scanning the whole graph.
        by_predicate: dict[str, list[tuple[Triple, Fact]]] = {}
        for triple, fact in known.items():
            by_predicate.setdefault(triple[1], []).append((triple, fact))
        trace: list[str] = []
        operations = 0
        exhausted = False
        derived: list[Fact] = []

        # Goal-directed rule relevance: with a goal, only rules whose
        # conclusion predicate can (transitively) feed the goal
        # predicate run. Without this, inverse/comparative rules make
        # forward chaining spend its whole budget deriving inverses of
        # unrelated facts before reaching the goal chain.
        rules = self.rules
        if goal:
            relevant = {goal[1]}
            changed = True
            while changed:
                changed = False
                for rule in self.rules:
                    if rule.conclusion[1] in relevant:
                        for premise in rule.premises:
                            if premise[1] not in relevant:
                                relevant.add(premise[1])
                                changed = True
            rules = [r for r in self.rules if r.conclusion[1] in relevant]
        # Index a join only when a premise first binds that column.
        # Buckets keep insertion order so a fixed operation budget sees
        # the same candidate sequence as the exhaustive predicate scan.
        joins: dict[tuple[str, int], dict[str, list[tuple[Triple, Fact]]]] = {}
        for depth in range(budget.max_depth):
            new_facts: list[Fact] = []
            for rule in rules:
                # Join premises one at a time over the known fact set.
                partials: list[tuple[dict, float]] = [({}, 1.0)]
                for premise in rule.premises:
                    nxt: list[tuple[dict, float]] = []
                    for bindings, conf in partials:
                        candidates = by_predicate.get(premise[1], [])
                        # Prune with already-bound variables before counting
                        # operations: an index lookup, not an inference step.
                        bound = {i: bindings[term] for i, term in
                                 enumerate(premise)
                                 if _is_var(term) and term in bindings}
                        if bound:
                            pos = next(iter(bound))
                            key = (premise[1], pos)
                            if key not in joins:
                                index = joins[key] = {}
                                for pair in candidates:
                                    index.setdefault(pair[0][pos], []).append(pair)
                            candidates = joins[key].get(bound[pos], ())
                            if len(bound) > 1:
                                candidates = [pair for pair in candidates
                                              if all(pair[0][i] == value
                                                     for i, value in bound.items())]
                        for triple, fact in candidates:
                            operations += 1
                            if turn and operations % 128 == 0:
                                turn.check(timed=turn.limits.seconds is not None)
                            if operations > budget.max_operations or \
                                    time.monotonic() - started > budget.max_seconds:
                                exhausted = True
                                break
                            merged = _unify(premise, triple, bindings)
                            if merged is not None:
                                nxt.append((merged, conf * fact.confidence))
                        if exhausted:
                            break
                    partials = nxt
                    if not partials or exhausted:
                        break
                for bindings, conf in partials:
                    conclusion = _apply(rule.conclusion, bindings)
                    if conclusion and conclusion not in known:
                        fact = Fact(*conclusion, confidence=round(conf * rule.confidence, 4),
                                    provenance=f"derived:{rule.id}", kind="derived")
                        known[conclusion] = fact
                        by_predicate.setdefault(conclusion[1], []).append(
                            (conclusion, fact))
                        for (predicate, pos), index in joins.items():
                            if predicate == conclusion[1]:
                                index.setdefault(conclusion[pos], []).append(
                                    (conclusion, fact))
                        new_facts.append(fact)
                        trace.append(
                            f"[{rule.id}] derived '{fact.describe()}' "
                            f"(confidence {fact.confidence:.2f})")
                if exhausted:
                    break
            derived.extend(new_facts)
            if goal and goal in known:
                break
            if not new_facts or exhausted:
                break

        if turn:
            turn.graph(operations)
        for fact in derived:
            self.kb.add_fact(fact, check=False)

        if goal:
            fact = known.get(goal)
            return ReasoningResult(
                conclusion=goal if fact else None, proven=fact is not None,
                confidence=fact.confidence if fact else 0.0, effort=effort,
                operations=operations, trace=trace, exhausted=exhausted,
                explanation=self.explain(goal) if fact else "")
        return ReasoningResult(
            conclusion=None, proven=bool(derived),
            confidence=max((f.confidence for f in derived), default=0.0),
            effort=effort, operations=operations, trace=trace,
            exhausted=exhausted)

    # -- backward chaining ---------------------------------------------------------
    def prove(self, subject: str, predicate: str, object_: str,
              effort: Effort = Effort.MEDIUM) -> ReasoningResult:
        """Prove a goal by backward chaining, with cycle detection."""
        budget = self._budget(effort)
        goal: Triple = (normalize_term(subject), normalize_term(predicate),
                        normalize_term(object_))
        trace: list[str] = []
        from .deliberation import active
        turn = active.get()
        if turn:
            turn.event("graph", "Backward proof search")
        state = {"ops": 0, "exhausted": False, "started": time.monotonic()}

        def search(target: Triple, depth: int, visiting: frozenset) -> Optional[float]:
            if state["exhausted"]:
                return None
            if turn:
                turn.check(timed=turn.limits.seconds is not None)
            if target in visiting:  # cycle
                trace.append(f"cycle detected at {target}, branch pruned")
                return None
            state["ops"] += 1
            if state["ops"] > budget.max_operations or \
                    time.monotonic() - state["started"] > budget.max_seconds:
                state["exhausted"] = True
                return None
            direct = self.kb.query(*target)
            if direct:
                trace.append(f"fact: '{direct[0].describe()}' "
                             f"({direct[0].provenance}, confidence {direct[0].confidence:.2f})")
                return direct[0].confidence
            if depth >= budget.max_depth:
                return None
            for rule in self.rules:
                bindings = _unify(rule.conclusion, target, {})
                if bindings is None:
                    continue
                # Bind remaining premise variables by searching the KB.
                partials: list[tuple[dict, float]] = [(bindings, 1.0)]
                for premise in rule.premises:
                    nxt: list[tuple[dict, float]] = []
                    for bound, conf in partials:
                        grounded = _apply(premise, bound)
                        if grounded is not None:
                            sub = search(grounded, depth + 1, visiting | {target})
                            if sub is not None:
                                nxt.append((bound, conf * sub))
                        else:
                            # Partially bound premise: indexed lookup by the
                            # bound subject/object instead of scanning all facts.
                            subj = bound.get(premise[0]) if _is_var(premise[0]) else premise[0]
                            obj = bound.get(premise[2]) if _is_var(premise[2]) else premise[2]
                            for fact in self.kb.query(subj, premise[1], obj):
                                state["ops"] += 1
                                if state["ops"] > budget.max_operations or time.monotonic() - state["started"] > budget.max_seconds:
                                    state["exhausted"] = True
                                    return None
                                if turn and state["ops"] % 128 == 0:
                                    turn.check(timed=turn.limits.seconds is not None)
                                merged = _unify(premise, fact.triple(), bound)
                                if merged is not None:
                                    nxt.append((merged, conf * fact.confidence))
                    partials = nxt
                    if not partials:
                        break
                for _bound, conf in partials:
                    total = conf * rule.confidence
                    trace.append(f"[{rule.id}] proves '{' '.join(target)}' "
                                 f"(confidence {total:.2f})")
                    return total
            return None

        confidence = search(goal, 0, frozenset())
        if turn:
            turn.graph(state["ops"])
        return ReasoningResult(
            conclusion=goal if confidence is not None else None,
            proven=confidence is not None,
            confidence=round(confidence, 4) if confidence else 0.0,
            effort=effort, operations=state["ops"], trace=trace,
            exhausted=state["exhausted"],
            explanation=self.explain(goal) if confidence else "")

    # -- contradiction detection + comparison --------------------------------------
    def find_contradictions(self) -> list[dict]:
        """Detect explicit contradictions in the knowledge graph.

        Checks: is_a vs is_not_a on the same pair (including through
        ancestors), a comparative asserted in both directions, and a
        comparative self-loop. Returns [] when the graph is consistent
        on these checks — absence of a contradiction is not claimed
        beyond what was actually checked.
        """
        out: list[dict] = []
        triples = {f.triple() for f in self.kb.facts}
        for subject, predicate, obj in sorted(triples):
            if predicate == "is_a" and (subject, "is_not_a", obj) in triples:
                out.append({"kind": "is_a_vs_is_not_a", "subject": subject,
                            "object": obj,
                            "detail": f"{subject} is_a {obj} and "
                                      f"{subject} is_not_a {obj}"})
            if predicate in COMPARATIVES:
                if subject == obj:
                    out.append({"kind": "comparative_self_loop",
                                "subject": subject, "object": obj,
                                "detail": f"{subject} {predicate} itself"})
                elif (obj, predicate, subject) in triples and subject < obj:
                    out.append({"kind": "comparative_both_directions",
                                "subject": subject, "object": obj,
                                "detail": f"{subject} {predicate} {obj} and "
                                          f"{obj} {predicate} {subject}"})
        # Inherited contradiction: x is_a y, y is_not_a z, x is_a z.
        for subject, predicate, obj in sorted(triples):
            if predicate != "is_not_a":
                continue
            for fact in self.kb.facts:
                if fact.predicate == "is_a" and fact.object == subject \
                        and (fact.subject, "is_a", obj) in triples:
                    out.append({"kind": "inherited_is_not_a",
                                "subject": fact.subject, "object": obj,
                                "detail": f"{fact.subject} is_a {subject}, "
                                          f"{subject} is_not_a {obj}, yet "
                                          f"{fact.subject} is_a {obj}"})
        return out

    def is_not_a_reason(self, subject: str, object_: str) -> str:
        """Explain a provable 'is not a' via explicit is_not_a facts on
        the subject or any of its ancestors; '' when not provable."""
        subject = normalize_term(subject)
        object_ = normalize_term(object_)
        chain = [subject] + list(self.kb.ancestors(subject))
        for node in chain:
            if self.kb.query(node, "is_not_a", object_):
                if node == subject:
                    return f"{subject} is explicitly not a {object_}"
                return (f"{subject} is a {node}, and {node} is "
                        f"explicitly not a {object_}")
        return ""

    def compare_concepts(self, left: str, right: str) -> dict:
        """Structured comparison: shared/differing categories and any
        direct comparative relation between the two concepts."""
        left = normalize_term(left)
        right = normalize_term(right)
        left_anc = set(self.kb.ancestors(left))
        right_anc = set(self.kb.ancestors(right))
        relations = []
        for predicate in COMPARATIVES:
            if self.kb.query(left, predicate, right):
                relations.append(f"{left} {predicate} {right}")
            if self.kb.query(right, predicate, left):
                relations.append(f"{right} {predicate} {left}")
        return {"left": left, "right": right,
                "shared_categories": sorted(left_anc & right_anc),
                "left_only": sorted(left_anc - right_anc),
                "right_only": sorted(right_anc - left_anc),
                "relations": relations}

    # -- combined + explanation -------------------------------------------------------
    def answer_is_a(self, subject: str, object_: str,
                    effort: Effort = Effort.AUTO, complexity: int = 2) -> ReasoningResult:
        resolved = self.resolve(effort, complexity)
        budget = self._budget(resolved)
        if "backward" in budget.strategies:
            result = self.prove(subject, "is_a", object_, resolved)
            if result.proven:
                if "verify" in budget.strategies:
                    # Real extra work at MEDIUM/HIGH: re-verify the
                    # conclusion by independent passes and record
                    # them in the trace (no artificial delay).
                    check = self.verify_conclusion(
                        subject, "is_a", object_, resolved)
                    result.trace.extend(check["trace"])
                    result.trace.append(
                        f"verification passes: {check['passes']}")
                return result
        goal = (normalize_term(subject), "is_a", normalize_term(object_))
        return self.forward_chain(resolved, goal=goal)

    # -- deep verification / alternatives (run 12) -------------------
    def verify_conclusion(self, subject: str, predicate: str,
                          object_: str,
                          effort: Effort = Effort.MEDIUM) -> dict:
        """Multi-pass verification of one conclusion.

        Passes (more at higher effort): direct fact lookup,
        backward-chaining proof, forward-chaining to the goal,
        alternative is_a/located_in path, and a contradiction
        check for the negated conclusion. Every pass appends to
        the trace, so trace length grows with real work done.
        """
        goal: Triple = (normalize_term(subject),
                        normalize_term(predicate),
                        normalize_term(object_))
        trace: list[str] = []
        passes: dict[str, bool] = {}
        direct = self.kb.query(*goal)
        passes["direct_fact"] = bool(direct)
        trace.append(f"pass direct_fact: {'found' if direct else 'absent'}"
                     + (f" ({direct[0].provenance})" if direct else ""))
        proof = self.prove(subject, predicate, object_, effort)
        passes["backward_proof"] = proof.proven
        trace.append(f"pass backward_proof: proven={proof.proven} "
                     f"operations={proof.operations}")
        trace.extend(f"  {line}" for line in proof.trace)
        if effort not in (Effort.LOW, Effort.AUTO):
            forward = self.forward_chain(effort, goal=goal)
            passes["forward_chain"] = forward.proven
            trace.append(f"pass forward_chain: proven={forward.proven} "
                         f"operations={forward.operations}")
            trace.extend(f"  {line}" for line in forward.trace[:20])
        if effort in (Effort.HIGH, Effort.EXTRA_HIGH, Effort.ULTRA_HIGH):
            paths = self.alternative_paths(subject, object_,
                                           predicate)
            passes["alternative_paths"] = bool(paths)
            trace.append(f"pass alternative_paths: {len(paths)} "
                         f"path(s) found")
            for path in paths[:5]:
                trace.append("  path: " + " -> ".join(path))
            negated = {"is_a": "is_not_a"}.get(predicate)
            contradiction = bool(negated and self.kb.query(
                goal[0], negated, goal[2]))
            passes["no_contradiction"] = not contradiction
            trace.append(f"pass contradiction_check: "
                         f"{'CONTRADICTION' if contradiction else 'clean'}")
            sweep = self.contradiction_sweep()
            trace.append(f"pass contradiction_sweep: "
                         f"{len(sweep)} issue(s) in graph")
        proven = any(passes.get(k) for k in
                      ("direct_fact", "backward_proof",
                       "forward_chain", "alternative_paths"))
        return {"goal": goal, "proven": proven, "passes": passes,
                "trace": trace, "trace_length": len(trace),
                "effort": effort.value}

    def alternative_paths(self, start: str, goal: str,
                          predicate: str = "is_a",
                          max_paths: int = 5,
                          max_depth: int = 8) -> list[list[str]]:
        """All simple paths start->goal over one predicate (DFS,
        bounded), so a conclusion can be checked by more than the
        single shortest chain."""
        start_n, goal_n = normalize_term(start), normalize_term(goal)
        found: list[list[str]] = []
        stack: list[tuple[str, list[str]]] = [(start_n, [start_n])]
        while stack and len(found) < max_paths:
            node, path = stack.pop()
            if len(path) > max_depth:
                continue
            for fact in self.kb.query(subject=node,
                                      predicate=predicate):
                if fact.provenance.startswith("derived"):
                    continue  # paths over stored facts, not shortcuts
                if fact.object in path:
                    continue
                if fact.object == goal_n:
                    found.append(path + [goal_n])
                else:
                    stack.append((fact.object, path + [fact.object]))
        return found

    def analogy_finder(self, a: str, b: str, c: str) -> dict | None:
        """A:B :: C:? -- find a stored relation A->B that also
        holds for C, preferring specific predicates over is_a."""
        a_n, b_n, c_n = (normalize_term(a), normalize_term(b),
                         normalize_term(c))
        relations = [f for f in self.kb.query(subject=a_n)
                     if f.object == b_n]
        relations.sort(key=lambda f: f.predicate == "is_a")
        for relation in relations:
            candidates = self.kb.query(subject=c_n,
                                       predicate=relation.predicate)
            if candidates:
                return {"predicate": relation.predicate,
                        "answer": candidates[0].object,
                        "explanation": (
                            f"{c_n} {relation.predicate} "
                            f"{candidates[0].object}, just as {a_n} "
                            f"{relation.predicate} {b_n}")}
        # Inherited: A is_a B and C is_a D where D is_a B.
        if self.kb.query(a_n, "is_a", b_n):
            for ancestor in self.kb.ancestors(c_n):
                if ancestor == b_n or self.kb.query(
                        ancestor, "is_a", b_n):
                    return {"predicate": "is_a", "answer": b_n,
                            "explanation": (
                                f"{c_n} is_a {b_n} through "
                                f"{ancestor}, just as {a_n} is_a "
                                f"{b_n}")}
        return None

    def causal_chain(self, effect: str,
                     max_depth: int = 6) -> list[list[str]]:
        """All causal chains ending at effect (BFS over causes /
        can_cause reversed), longest first."""
        effect_n = normalize_term(effect)
        chains: list[list[str]] = []
        stack: list[list[str]] = [[effect_n]]
        while stack:
            chain = stack.pop()
            if len(chain) > max_depth:
                continue
            causes = [f.subject for pred in ("causes", "can_cause")
                      for f in self.kb.query(predicate=pred,
                                             object_=chain[0])]
            fresh = [c for c in causes if c not in chain]
            if not fresh:
                if len(chain) > 1:
                    chains.append(chain)
                continue
            for cause in fresh:
                stack.append([cause] + chain)
        chains.sort(key=len, reverse=True)
        return chains[:10]

    def contradiction_sweep(self) -> list[dict]:
        """find_contradictions plus functional-predicate conflicts
        and comparative cycles (a>b>c>a)."""
        issues = list(self.find_contradictions())
        from .knowledge import FUNCTIONAL_PREDICATES
        seen: dict[tuple[str, str], set[str]] = {}
        for fact in self.kb.facts:
            if fact.predicate in FUNCTIONAL_PREDICATES:
                seen.setdefault((fact.subject, fact.predicate),
                                set()).add(fact.object)
        for (subject, predicate), objects in sorted(seen.items()):
            if len(objects) > 1:
                issues.append({
                    "kind": "functional_conflict",
                    "subject": subject, "object": predicate,
                    "detail": f"{subject} {predicate} has multiple "
                              f"objects: {sorted(objects)}"})
        for predicate in COMPARATIVES:
            edges = {(f.subject, f.object) for f in self.kb.facts
                     if f.predicate == predicate}
            for start, _ in sorted(edges):
                # DFS looking for a path back to start.
                stack = [o for s_, o in edges if s_ == start]
                visited = set()
                while stack:
                    node = stack.pop()
                    if node == start:
                        issues.append({
                            "kind": "comparative_cycle",
                            "subject": start, "object": predicate,
                            "detail": f"{predicate} cycle through "
                                      f"{start}"})
                        break
                    if node in visited:
                        continue
                    visited.add(node)
                    stack.extend(o for s_, o in edges if s_ == node)
                else:
                    continue
                break
        return issues

    def explain_chain(self, subject: str, predicate: str,
                      object_: str) -> str:
        """Step-by-step explanation chain for a proven triple,
        including alternative paths when they exist."""
        goal: Triple = (normalize_term(subject),
                        normalize_term(predicate),
                        normalize_term(object_))
        base = self.explain(goal)
        paths = self.alternative_paths(subject, object_, predicate)
        if len(paths) > 1:
            alts = "; ".join(" -> ".join(p) for p in paths[1:4])
            return f"{base} Alternative paths: {alts}."
        return base

    def explain(self, goal: Triple) -> str:
        subject, predicate, object_ = goal
        # Prefer the longest stored-fact path: forward chaining may
        # have added a derived shortcut (zorblax -> animal) that
        # hides the real chain (zorblax -> penguin -> bird ->
        # animal) the explanation should show.
        stored = self.alternative_paths(subject, object_, predicate)
        if stored:
            best = max(stored, key=len)
            if len(best) > 2:
                chain = " -> ".join(
                    node.replace("_", " ") for node in best)
                steps = "; ".join(
                    f"{a.replace('_', ' ')} {predicate.replace('_', ' ')} "
                    f"{b.replace('_', ' ')}"
                    for a, b in zip(best, best[1:]))
                return f"{chain} (because {steps})"
        path = self.kb.find_path(subject, object_, predicate)
        if path is None:
            fact = self.kb.query(*goal)
            return fact[0].describe() if fact else ""
        if not path:
            return f"{subject.replace('_', ' ')} is itself"
        chain = " -> ".join([path[0].subject.replace("_", " ")] +
                             [f.object.replace("_", " ") for f in path])
        steps = "; ".join(f.describe() for f in path)
        return f"{chain} (because {steps})"
