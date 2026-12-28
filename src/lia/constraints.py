"""Finite-domain ordering and comparative entailment with verifiable witnesses."""

from __future__ import annotations

import itertools
import re
from collections import defaultdict, deque

from .deliberation import Answer, LimitReached

NAME = r"[a-z0-9][a-z0-9_'-]{0,40}"
DIMENSIONS = (
    ("older", "younger", "oldest", "youngest"),
    ("taller", "shorter", "tallest", "shortest"),
    ("larger", "smaller", "largest", "smallest"),
    ("faster", "slower", "fastest", "slowest"),
    ("heavier", "lighter", "heaviest", "lightest"),
    ("hotter", "colder", "hottest", "coldest"),
    ("earlier", "later", "earliest", "latest"),
    ("richer", "poorer", "richest", "poorest"),
    ("more expensive", "cheaper", "most expensive", "cheapest"),
    ("stronger", "weaker", "strongest", "weakest"),
    ("wider", "narrower", "widest", "narrowest"),
    ("higher", "lower", "highest", "lowest"),
    ("longer", "shorter", "longest", "shortest"),
    ("closer", "farther", "closest", "farthest"),
    ("brighter", "dimmer", "brightest", "dimmest"),
    ("more popular", "less popular", "most popular", "least popular"),
    ("better", "worse", "best", "worst"),
)
COMPARATIVE = {
    term: (i, j) for i, d in enumerate(DIMENSIONS) for j, term in enumerate(d)
}
ALIASES = {
    "bigger": "larger",
    "bolder": "stronger",
    "biggest": "largest",
    "further": "farther",
    "furthest": "farthest",
}
ADJECTIVE = "|".join((*COMPARATIVE, *ALIASES))
CLAIM = re.compile(
    rf"({NAME}) (?:is|was|runs|costs|arrives) ({ADJECTIVE}) than ({NAME})"
)
QUESTION = re.compile(
    rf"(?:is|was|does) ({NAME}) (?:run |arrive |cost )?({ADJECTIVE}) than ({NAME})"
)
EXTREME = re.compile(
    rf"(?:who|which (?:one|person|item)) (?:is |was |runs |arrives )?(?:the )?({ADJECTIVE})"
)
RANKS = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "last": -1}


def label(n):
    return n[:1].upper() + n[1:]


def route(nodes):
    return " → ".join(map(label, nodes))


def path(graph, a, b, turn):
    """Shortest certificate in edges. A path from a vertex to itself must use an edge."""
    todo = deque([(a, [a])])
    seen = {a}
    while todo:
        node, history = todo.popleft()
        for other in graph.get(node, ()):
            turn.charge()
            if other == b:
                turn.charge(depth=len(history))
                return history + [b]
            if other not in seen:
                todo.append((other, [*history, other]))
                seen.add(other)
    return []


def rankings(q, previous, state, turn):
    if len(q) > 4500:
        return
    q = re.sub(r"\bthan (\w+) and (?=\w+ (?:is|was|runs|costs) )", r"than \1. ", q)
    clauses = re.split(r"[.;?] +|, (?:and )?", q)
    model = previous.get("comparison")
    if len(clauses) == 1 and not model:
        return
    query = clauses[-1]
    ask = QUESTION.fullmatch(query)
    extreme = EXTREME.fullmatch(query)
    consistent = bool(
        re.fullmatch(
            r"(?:can|could) (?:all )?(?:of )?(?:they|these|those|these claims|those statements|the statements)(?: all)? be (?:true|consistent|correct)(?: together| at once)?|is (?:this|that) (?:possible|consistent)|is there a contradiction",
            query,
        )
    )
    rank = bool(
        re.fullmatch(
            r"(?:rank|order|sort|list) (?:them|everyone|all|these)(?: in order)?(?: from (?:the )?[a-z ]+ to (?:the )?[a-z ]+)?",
            query,
        )
    )
    if ask or extreme or consistent or rank:
        clauses.pop()
    elif not CLAIM.fullmatch(query):
        return
    edges = []
    dim = None

    def orientation(word):
        term = ALIASES.get(word, word)
        if term in ("shorter", "shortest") and dim == 1:
            return 1, 1 if term == "shorter" else 3
        return COMPARATIVE[term]

    if not clauses:
        if not model:
            return
        edges = list(model["edges"])
        dim = model["dim"]
    else:
        for clause in clauses:
            m = CLAIM.fullmatch(clause)
            if not m:
                return
            a, word, b = m.groups()
            i, j = orientation(word)
            if j > 1:
                return
            if dim is None:
                dim = i
            if i != dim:
                return Answer(
                    "Those comparisons use different properties. Which one should I rank?",
                    "clarify",
                    0.25,
                )
            edges.append((b, a) if j == 1 else (a, b))
        if model and len(clauses) == 1 and dim == model["dim"]:
            edges = list(model["edges"]) + edges
    if not edges:
        return
    if len(edges) > 150:
        raise LimitReached("graph size")
    turn.event("order", f"Checking {len(edges)} strict comparisons for cycles")
    graph = defaultdict(list)
    nodes = set()
    for a, b in edges:
        if a == b or (cycle := path(graph, b, a, turn)):
            if model:
                state["comparison"] = model
            track = route([a, b] if a == b else [a] + cycle)
            return Answer(
                f"No. There's a contradiction in the {DIMENSIONS[dim][0]}-than chain. {track} forms a cycle.",
                "contradiction",
                0.99,
                (track,),
                "No",
            )
        graph[a].append(b)
        nodes.update((a, b))
    state["comparison"] = {"edges": edges, "dim": dim}
    name = DIMENSIONS[dim][0]
    if consistent:
        return Answer(
            f"Yes. All {len(edges)} comparisons fit an acyclic order.",
            "comparison",
            0.99,
            ("No directed cycle was found.",),
            "Yes",
        )
    if ask:
        a, word, b = ask.groups()
        i, j = orientation(word)
        if i != dim or j >= 2:
            return Answer(
                f"The comparisons are about who is {name}. I can't infer a different property.",
                "clarify",
                0.25,
            )
        if j:
            a, b = b, a
        yes = path(graph, a, b, turn)
        no = path(graph, b, a, turn)
        if not yes and not no and a != b:
            return Answer(
                f"I can't establish the relative order of {label(a)} and {label(b)} from those comparisons.",
                "uncertain",
                0.2,
                value="Unknown",
            )
        if a == b:
            return Answer(
                f"No. {label(a)} cannot be {name} than themselves.",
                "comparison",
                0.99,
                value="No",
            )
        chain = yes or no
        evidence = tuple(
            f"{label(x)} is {name} than {label(y)}." for x, y in zip(chain, chain[1:])
        )
        return Answer(
            f"{'Yes' if yes else 'No'}. {label(chain[0])} is {name} than {label(chain[-1])}.",
            "comparison",
            0.99,
            evidence,
            "Yes" if yes else "No",
        )
    if extreme:
        i, j = orientation(extreme[1])
        if i != dim or j < 2:
            return
        candidates = nodes - {edge[0 if j == 3 else 1] for edge in edges}
        if len(candidates) > 1:
            return Answer(
                f"I can't distinguish the {extreme[1]} yet. The possible choices are {', '.join(map(label,sorted(candidates)))}.",
                "uncertain",
                0.3,
            )
        choice = label(next(iter(candidates)))
        return Answer(
            f"{choice} is {extreme[1]}.",
            "comparison",
            0.99,
            ("Only one candidate remains after applying every comparison.",),
            choice,
        )
    if (
        rank
        and " from " in query
        and query.split(" from ")[-1]
        .removeprefix("the ")
        .startswith(DIMENSIONS[dim][3])
    ):
        edges = [(b, a) for a, b in edges]
        name = DIMENSIONS[dim][1]
    return schedule(
        list(sorted(nodes)), [("before", a, b) for a, b in edges], turn, name + " first"
    )


def valid(order, conditions):
    pos = {name: i for i, name in enumerate(order)}
    for relation, a, b in conditions:
        j = pos[b] if type(b) == str else (len(order) - 1 if b == -1 else b)
        i = pos[a]
        if not {
            "before": i < j,
            "next": i + 1 == j,
            "near": abs(i - j) == 1,
            "apart": abs(i - j) != 1,
            "place": i == j,
            "avoid": i != j,
        }[relation]:
            return False
    return True


def schedule(names, conditions, turn, qualifier=""):
    """Propagate precedence masks. Branch only at positions with multiple options."""
    n = len(names)
    if n > 64 or len(conditions) > 180:
        raise LimitReached("problem size")
    if n == 0:
        return
    turn.event("plan", f"Propagating {len(conditions)} constraints over {n} positions")
    graph = {x: set() for x in names}
    incoming = {x: set() for x in names}
    allowed = {x: set(range(n)) for x in names}
    links = defaultdict(list)
    for op, a, b in conditions:
        turn.charge()
        if b == a and op == "near":
            return Answer(
                f"{label(a)} cannot be next to itself.", "contradiction", 0.99
            )
        if op in ("before", "next"):
            graph[a].add(b)
            incoming[b].add(a)
        if op in ("near", "apart", "next"):
            links[a].append((op, b))
            links[b].append((op, a))
        if op in ("place", "avoid"):
            slot = n - 1 if b == -1 else b
            if op == "place":
                allowed[a].intersection_update({slot})
            else:
                allowed[a].discard(slot)
    # Kahn's algorithm both detects precedence cycles and gives an initial lower bound.
    indegree = {a: len(incoming[a]) for a in names}
    order = []
    multiple = False
    frontier = sorted(x for x in names if not indegree[x])
    earliest = dict.fromkeys(names, 0)
    while frontier:
        multiple |= len(frontier) > 1
        x = frontier.pop(0)
        order.append(x)
        for y in sorted(graph[x]):
            turn.charge()
            earliest[y] = max(earliest[y], earliest[x] + 1)
            indegree[y] -= 1
            if indegree[y] == 0:
                frontier.append(y)
    if len(order) != n:
        loop = next(
            (p for x in names if indegree[x] and (p := path(graph, x, x, turn))), []
        )
        return Answer(
            "There's no valid order. The dependencies form a cycle through "
            + route(loop)
            + ".",
            "contradiction",
            0.99,
            (route(loop),),
        )
    for a in names:
        allowed[a].difference_update(range(earliest[a]))
    solutions = []
    if all(c[0] == "before" for c in conditions):
        solutions = [order]
        unique = not multiple
    else:

        def search(prefix, left):
            k = len(prefix)
            turn.charge(depth=k, bytes_used=(n + 1) * (n + len(conditions)) * 128)
            if not left:
                solutions.append(prefix)
                return
            # A missed last possible position or an unsatisfied neighbour prunes this prefix.
            if any(not allowed[a] or max(allowed[a]) < k for a in left):
                return
            pending = {
                b
                for a in prefix[:-1]
                for op, b in links[a]
                if op != "apart" and b in left
            }
            if pending:
                return
            options = [x for x in left if k in allowed[x] and not incoming[x] & left]
            for x in sorted(options, key=lambda y: (len(allowed[y]), y)):
                if any(
                    b not in left and (prefix[-1] == b) == (op == "apart")
                    for op, b in links[x]
                ):
                    continue
                search(prefix + [x], left - {x})
                if len(solutions) >= 2:
                    return

        search([], set(names))
        unique = len(solutions) == 1
    if turn.verification >= 2 and n <= (8 if turn.verification == 3 else 7):
        independent = []
        for candidate in itertools.permutations(names):
            turn.charge()
            if valid(candidate, conditions):
                independent.append(candidate)
                if len(independent) >= 2:
                    break
        if bool(independent) != bool(solutions) or (len(independent) == 1) != unique:
            raise LimitReached("verification")
        turn.event("verify", "Cross-checked feasibility and uniqueness by enumeration")
    if not solutions:
        return Answer(
            "No order satisfies all of these conditions. Which restriction can change?",
            "contradiction",
            0.98,
            ("Every admissible ordering branch was exhausted.",),
        )
    chosen = solutions[0]
    if not valid(chosen, conditions):
        raise LimitReached("verification")
    turn.event("verify", f"Checked every condition against the final positions")
    text = route(chosen)
    msg = ("The only order" if unique else "One possible order") + (
        " (" + qualifier + ")" if qualifier else ""
    )
    evidence = tuple(
        f"{label(a)} · {op} · {label(b) if type(b)==str else ('last' if b<0 else b+1)}"
        for op, a, b in conditions
    )
    return Answer(f"{msg} is {text}.", "order", 0.99, evidence, text)


def ordering(q, prior, state, turn):
    if len(q) > 4000:
        return
    ask_edge = None
    if m_edge := re.search(
        r"\bwho (?:finished|arrived|came|went|started|goes|comes|was|is) (first|last)$",
        q,
    ):
        ask_edge = m_edge[1]
        q = re.sub(
            r"\b(?:finished|arrived|came|went|started) (?=(?:before|after) )", "", q
        )
        q = re.sub(
            r"\bwho (?:finished|arrived|came|went|started|goes|comes|was|is) (?:first|last)$",
            "what is the order",
            q,
        )
    prefix = re.match(
        r"^(?:(?:put|order|arrange|sequence|schedule|sort|organize|plan|line up)(?: these| the)?(?: tasks| jobs| steps| names| people| items| events| students| following)?(?: in order)?|what (?:is|would be) (?:the |a )?(?:correct |valid |possible )?order(?: of (?:these|the) tasks)?|find (?:a |the )?(?:valid )?order)\b[: ,]*",
        q,
    )
    old = prior.get("order")
    add = re.match(r"^(?:and |also |add |what if |now )", q) if old else None
    if not (
        prefix
        or add
        or (
            re.search(r" (?:before|after|next to) ", q)
            and re.search(r"(?:order|arrange them|who is first|who goes first)", q)
        )
    ):
        return
    clauses = q[(prefix or add).end() :] if prefix or add else q
    clauses = re.sub(
        r"(?:[.?;] )?(?:what(?:'s| is) (?:a |the )?(?:possible |valid )?order|arrange them|put them in order|who goes first)$",
        "",
        clauses,
    )
    clauses = re.sub(r"\b(?:such that|given that|with|where)\b", ",", clauses)
    clauses = re.sub(r"\bnot (?:immediately )?next to\b", "apart from", clauses)
    names = list(old["names"]) if add else []
    conditions = list(old["conditions"]) if add else []
    for c in re.split(r"\s*(?:[,;:.] ?(?:and )?|\band |\bbut )\s*", clauses):
        if not c:
            continue
        c = re.sub(
            r"\b(?:must|should|has to|needs to) (?:go |come |be )?|\b(?:goes|comes|is) ",
            "",
            c,
        )
        if m := re.fullmatch(
            rf"({NAME}) (before|after|directly after|immediately before|directly before|immediately after|adjacent to|next to|apart from|precedes|follows|depends on) ({NAME})",
            c,
        ):
            a, word, b = m.groups()
            if word in (
                "after",
                "immediately after",
                "directly after",
                "follows",
                "depends on",
            ):
                a, b = b, a
            op = (
                "apart"
                if word == "apart from"
                else (
                    "near"
                    if word in ("adjacent to", "next to")
                    else (
                        "next"
                        if word.startswith(("immediately", "directly"))
                        else "before"
                    )
                )
            )
            conditions.append((op, a, b))
            names.extend([a, b])
        elif m := re.fullmatch(
            rf"({NAME}) (not |can't be |cannot be )?({'|'.join(RANKS)})", c
        ):
            conditions.append(("avoid" if m[2] else "place", m[1], RANKS[m[3]]))
            names.append(m[1])
        elif re.fullmatch(NAME, c) and prefix:
            names.append(c)
        else:
            return
    if not conditions:
        return
    names = list(dict.fromkeys(names))
    turn.select(max(len(names) + 2, len(conditions) + 2))
    ans = schedule(names, conditions, turn)
    if ans and ans.intent == "order":
        state["order"] = {"names": names, "conditions": conditions}
        order_items = [part.strip() for part in (ans.value or "").split("→") if part.strip()]
        if order_items:
            if ask_edge == "first" or re.search(r"\b(?:who|which)\b[^.?]{0,40}\bfirst\b", q):
                ans = Answer(f"{order_items[0]} is first. {ans.text}", "order", ans.score, ans.evidence, order_items[0])
            elif ask_edge == "last" or re.search(r"\b(?:who|which)\b[^.?]{0,40}\blast\b", q):
                ans = Answer(f"{order_items[-1]} is last. {ans.text}", "order", ans.score, ans.evidence, order_items[-1])
    elif old:
        state["order"] = old
    return ans
