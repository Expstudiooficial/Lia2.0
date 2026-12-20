"""Small exact planning algorithms and checkable certificates."""

from __future__ import annotations

import heapq
import re
from collections import defaultdict

from .constraints import NAME, label, route
from .deliberation import Answer, LimitReached

DURATION = r"(\d{1,6})\s*(minutes?|mins?|hours?|hrs?|h)\b"
CAPACITY = re.compile(
    rf"\b(?:i (?:only )?have|i've got|we have|limit(?: is| of)?|budget(?: is| of)?|within|fit in|only|in|available time(?: is)?|up to) {DURATION}"
)
TASK = re.compile(
    rf"\b({NAME}) (?:takes?|needs?|lasts?|requires?|costs?) {DURATION}(?: (?:and (?:gives|earns|is worth|scores)|for|worth) (\d{{1,6}}) (?:points?|pts))?"
)
TIME_HINT = r"\b(?:most time|maximi[sz]e (?:the )?time|longest|fill|as much time|closest|use (?:up|the most)|least (?:free|unused)|without (?:going )?over)\b"


def minutes(n, unit):
    return int(n) * (60 if unit.startswith("h") else 1)


def pack(items, cap, turn):
    """0/1 knapsack with sparse reachable weights. Stable ties favour less time."""
    best = {0: (0, ())}
    for i, (_, duration, reward) in enumerate(items):
        for weight, (value, picks) in list(best.items()):
            turn.charge(bytes_used=len(best) * (640 + 16 * len(items)))
            total = weight + duration
            if total > cap:
                continue
            candidate = value + reward
            if total not in best or candidate > best[total][0]:
                best[total] = (candidate, picks + (i,))
    weight = max(best, key=lambda w: (best[w][0], -w))
    value, picks = best[weight]
    turn.event(
        "optimize", f"Compared {len(best)} reachable totals without repeating tasks"
    )
    if (
        len(set(picks)) != len(picks)
        or weight > cap
        or sum(items[i][1] for i in picks) != weight
        or sum(items[i][2] for i in picks) != value
    ):
        raise LimitReached("verification")
    if turn.verification >= 2 and len(items) <= (18 if turn.verification == 3 else 14):
        # Exhaustive DFS is independent of the sparse DP. Cut overweight branches.
        def visit(i, w, v):
            turn.charge(depth=i)
            if i >= len(items):
                return v, -w
            skip = visit(i + 1, w, v)
            _, size, points = items[i]
            return (
                skip
                if w + size > cap
                else max(skip, visit(i + 1, w + size, v + points))
            )

        if visit(0, 0, 0) != (value, -weight):
            raise LimitReached("verification")
        turn.event("verify", "Enumerated feasible subsets and confirmed the optimum")
    elif turn.verification >= 1 and cap < 500000 and all(w == v for _, w, v in items):
        mask = (1 << (cap + 1)) - 1
        possible = 1
        for _, w, _ in items:
            turn.charge()
            if w <= cap:
                possible = (possible | possible << w) & mask
        if possible.bit_length() - 1 != weight:
            raise LimitReached("verification")
        turn.event("verify", "Recomputed reachable minutes with a bitset")
    return picks, weight, value


def allocation(q, prior, state, turn):
    if len(q) > 5200:
        return
    plan = prior.get("allocation")
    limit = CAPACITY.search(q)
    tasks = list(TASK.finditer(q))
    revise = plan and re.fullmatch(
        rf"(?:(?:what if|what about|how about|make (?:it|that)|change (?:it|the limit) to|actually|now|with|try)[, ]+)?(?:(?:i|we) (?:have|had) |only )?{DURATION}(?: instead| now| available| left)?",
        q,
    )
    if revise:
        items = plan["items"]
        cap = minutes(*revise.groups())
        objective = plan["objective"]
    elif (
        plan
        and len(tasks) == 1
        and (
            m := re.fullmatch(
                r"(?:actually |what if |now |change )?(.+?)(?: instead| now)?", q
            )
        )
        and TASK.fullmatch(m[1])
    ):
        items = list(plan["items"])
        cap = plan["cap"]
        objective = plan["objective"]
        item = tasks[0]
        if not any(t[0] == item[1] for t in items):
            return
        items = [
            (
                (t[0], minutes(item[2], item[3]), int(item[4]) if item[4] else t[2])
                if t[0] == item[1]
                else t
            )
            for t in items
        ]
    else:
        if len(tasks) < 2 or not (
            limit or re.search("which|what|choose|maximi|fit|fill|best", q)
        ):
            return
        if re.search(
            r"\b(?:before|after|unless|either|mandatory|must|not together|repeat|twice|can't|don't|except|break|at least|depends|including)\b",
            q,
        ):
            return Answer(
                "Some tasks have extra restrictions. Can you separate fixed commitments from optional tasks and give me the remaining time?",
                "clarify",
                0.2,
            )
        if re.search(r"\bpoints?\b", q):
            objective = "points"
        elif re.search("most tasks|as many|maximum number|most (?:jobs|activities)", q):
            objective = "count"
        elif re.search(TIME_HINT, q):
            objective = "duration"
        else:
            return
        items = [
            (m[1], minutes(m[2], m[3]), int(m[4]) if m[4] else None) for m in tasks
        ]
        if len(set(n for n, _, _ in items)) != len(items) or any(
            t <= 0 for _, t, _ in items
        ):
            return Answer(
                "Please give each task a distinct name and a positive duration.",
                "clarify",
                0.25,
            )
        if objective == "points" and any(v is None for _, _, v in items):
            return Answer("How many points is each task worth?", "clarify", 0.25)
        if not limit:
            state["allocation"] = dict(items=items, objective=objective, cap=0)
            return Answer("How much time is available for those tasks?", "clarify", 0.3)
        cap = minutes(*limit.groups())
        # Reject any leftover numbers. Mixed units in a single duration and
        # implicit quantities deserve a question, not a silently altered optimum.
        remaining = CAPACITY.sub("", TASK.sub("", q))
        if re.search(r"\d", remaining) or len(CAPACITY.findall(q)) != 1:
            return Answer(
                "I see extra numbers. Can you give one time limit and one duration per task?",
                "clarify",
                0.25,
            )
    if len(items) > 80:
        raise LimitReached("problem size")
    turn.select(max(4, len(items) + 2))
    state["allocation"] = dict(items=items, objective=objective, cap=cap)
    weighted = [
        (n, t, t if objective == "duration" else 1 if objective == "count" else v)
        for n, t, v in items
    ]
    picks, used, value = pack(weighted, cap, turn)
    chosen = ", ".join(label(items[i][0]) for i in picks)
    explanation = f"Used {used} of {cap} minutes, leaving {cap-used} " + (
        "minute." if cap - used == 1 else "minutes."
    )
    result = explanation if picks else f"No task fits within {cap} minutes."
    if picks:
        result = f"{chosen}. " + explanation
        if objective != "duration":
            result += f" This gives {value} " + (
                "points." if objective == "points" else "tasks."
            )
    proof = (" + ".join(str(items[i][1]) for i in picks) or "0") + f" = {used} minutes."
    return Answer(
        result,
        "optimization",
        0.98,
        (
            proof,
            f"Maximized {objective} over every reachable total up to {cap} minutes.",
        ),
        str(value),
    )


EDGE = re.compile(
    rf"({NAME})\s*(->|→|to|-|–|↔|and)\s*({NAME})\s*(?:costs?|takes?|is|=|:|\()?[ ]*(\d{{1,6}})\)?(?: (?:km|miles?|minutes?|mins?|hours?|units?))?"
)
GOAL = re.compile(
    rf"(?:what is |what's |find |give me )?(?:the )?(shortest|cheapest|fastest|minimum cost|best) (?:path|route|way|distance|journey) (?:from |between )?({NAME}) (?:and|to|->) ({NAME})(?: via ({NAME}))?"
)


def shortest(edges, start, end, turn):
    graph = defaultdict(list)
    for a, b, w in edges:
        graph[a].append((b, w))
    frontier = [(0, (start,))]
    seen = {}
    while frontier:
        cost, track = heapq.heappop(frontier)
        vertex = track[-1]
        if vertex in seen:
            continue
        seen[vertex] = cost
        if vertex == end:
            if turn.verification:
                replay = sum(
                    min(w for node, w in graph[u] if node == v)
                    for u, v in zip(track, track[1:])
                )
                if replay != cost:
                    raise LimitReached("verification")
            if turn.verification >= 2:
                distance = {start: 0}
                for _ in range(len(graph)):
                    previous = distance.copy()
                    for a, b, w in edges:
                        turn.charge()
                        if a in previous and previous[a] + w < distance.get(
                            b, float("inf")
                        ):
                            distance[b] = previous[a] + w
                    if previous == distance:
                        break
                if distance.get(end) != cost:
                    raise LimitReached("verification")
                turn.event("verify", "Confirmed minimum by independent edge relaxation")
            return track, cost
        for successor, w in graph[vertex]:
            turn.charge(
                depth=len(track), bytes_used=len(frontier) * (128 + 16 * len(track))
            )
            if successor not in seen:
                heapq.heappush(frontier, (cost + w, (*track, successor)))


def travel(q, prior, state, turn):
    if len(q) > 4000:
        return
    if not (
        prior.get("network")
        or re.search(
            r"\b(?:shortest|cheapest|fastest|minimum cost|best) (?:path|route|way|distance|journey)\b",
            q,
        )
    ):
        return
    q = re.sub(
        r"^(?:(?:the )?(?:roads|edges|connections|routes|distances|graph)(?: are)?|given|with)[ :]+",
        "",
        q,
    )
    parts = re.split(r"\s*[,;?.]\s*| and (?=\w+ (?:to |->))", q)
    matches = [GOAL.fullmatch(p) for p in parts]
    if sum(bool(m) for m in matches) != 1:
        return
    goal = next(m for m in matches if m)
    _, a, b, via = goal.groups()
    edges = []
    units = set()
    if len(parts) == 1 and prior.get("network"):
        edges, unit = prior["network"]
    else:
        for i, p in enumerate(parts):
            if matches[i]:
                continue
            m = EDGE.fullmatch(p)
            if not m:
                return
            x, arrow, y, cost = m.groups()
            if u := p[m.end(4) :].strip(") "):
                units.add(u)
            edges.append((x, y, int(cost)))
            if arrow in ("-", "–", "↔", "and"):
                edges.append((y, x, int(cost)))
        if len(units) > 1:
            return Answer("Please use one cost unit for all links.", "clarify", 0.2)
        unit = next(iter(units), "")
    if not edges:
        return
    if len(edges) > 250:
        raise LimitReached("graph size")
    turn.select(max(5, len(edges) // 2 + 2))
    turn.event("route", f"Dijkstra search over {len(edges)} directed links")
    state["network"] = (edges, unit)
    waypoints = [a, via, b] if via else [a, b]
    if any(w not in {x for e in edges for x in e[:2]} for w in waypoints):
        return Answer(
            "One of the requested stops has no listed links. Which connection should I use?",
            "clarify",
            0.2,
        )
    result = []
    total = 0
    for start, end in zip(waypoints, waypoints[1:]):
        solution = shortest(edges, start, end, turn)
        if not solution:
            return Answer(
                f"No route from {label(start)} to {label(end)} follows the listed directions.",
                "path",
                0.99,
            )
        track, cost = solution
        result += list(track[1:]) if result else list(track)
        total += cost
    return Answer(
        f"{route(result)} costs {total}" + (" " + unit if unit else "") + ".",
        "path",
        0.99,
        (
            "Arrows and ‘to’ are one-way. Dashes connect both ways.",
            f"Minimum accumulated cost {total}.",
        ),
        str(total),
    )
