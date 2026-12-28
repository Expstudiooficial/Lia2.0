"""Finite local theories for controlled natural-language hypotheticals.

Facts and explicit negations are distinct atoms. Missing evidence is unknown.
The theory lives in a chat frame and never writes an imagined world to the KB.
"""

from __future__ import annotations

from collections import defaultdict, deque
from itertools import product
import re
from .deliberation import Answer, LimitReached


def opposite(atom):
    return atom[1:] if atom.startswith("!") else "!" + atom


def plural_to_class(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if re.search(r"(?:ches|shes|xes|sses|zzes)$", word):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "is", "us")) and len(word) > 2:
        return word[:-1]
    return word


def words(s):
    return re.sub(r"^(?:a |an |the )", "", s.strip())


def capitalize(s):
    return s[:1].upper() + s[1:]


def show(atom):
    positive = atom.lstrip("!")
    if atom.startswith("!"):
        if re.search(r" (?:is|are|can|will|has|was) ", positive):
            positive = re.sub(
                r" (is|are|can|will|has|was) ", r" \1 not ", positive, count=1
            )
        else:
            positive = "not (" + positive + ")"
    return capitalize(positive)


def literal(text):
    """Canonical zero-arity predicates, including explicit negation and simple modality."""
    q = text.strip(" ,.!?")
    if match := re.fullmatch(r"([a-z0-9_-]+) is (true|false)", q):
        return ("!" if match[2] == "false" else "") + match[1]
    q = (
        q.replace("isn't ", "is not ")
        .replace("aren't ", "are not ")
        .replace("won't ", "will not ")
        .replace("can't ", "can not ")
    )
    q = re.sub(r"\b(?:will be|would be)\b", "is", q)
    q = re.sub(r"\b(is|are) (not )?(?:a|an) ", r"\1 \2", q)
    if not re.fullmatch(r"[a-z0-9][a-z0-9' -]{0,88}", q) or re.search(
        r"\b(?:if|then|unless|either|or|and|except|only|usually|sometimes|possibly|probably|always|never|might|maybe|cannot|must|should|could|doesn't|don't)\b",
        q,
    ):
        return
    if q.count(" not ") + (q.startswith("not ")) > 1:
        return
    q = re.sub("^(?:it is (?:not true|false) that )", "not ", q)
    negative = bool(re.search(r"\bnot\b", q))
    base = re.sub(r"\bnot ", "", q)
    if not base or base.endswith((" not", " is", " are", " can", " will")):
        return
    return ("!" if negative else "") + base


def question(q):
    """Return mode and declarative form. Only invert structures that can be reversed."""
    q = q.strip(", ?.")
    if re.fullmatch(
        r"(?:can|could) (?:all )?(?:of )?(?:these|those|they|the statements|the claims)(?: all)? be (?:true|correct|consistent)(?: at once| together)?|(?:is|are) (?:it|this|that|they|these) (?:consistent|possible)|is there a contradiction",
        q,
    ):
        return "consistent", ""
    if m := re.fullmatch(
        r"(?:what (?:could|would|might) (?:explain|cause|account for)|why (?:might|could)) (?:the fact that )?(.+)",
        q,
    ):
        return "explain", literal(m[1])
    if m := re.fullmatch(
        r"(?:does it follow that|is it (?:true|certain|possible) that|can (?:we|i|you) (?:deduce|infer|conclude|prove|say|assume) (?:that )?|must it be (?:the case )?that) ?(.+)",
        q,
    ):
        return "must", literal(m[1])
    if m := re.fullmatch(
        r"(must|could|might|would|will|can) ((?:the )?[\w'-]+) (?:be|is) (.+)", q
    ):
        return ("must" if m[1] == "must" else "query"), literal(f"{m[2]} is {m[3]}")
    if m := re.fullmatch(r"must (.+)", q):
        return "must", literal(m[1])
    if m := re.fullmatch(r"(is|are|was|will|can|has) ((?:the )?[\w'-]+) (.+)", q):
        return "query", literal(f"{m[2]} {m[1]} {m[3]}")
    if m := re.fullmatch(
        r"(?:is|does|can|will) ([\w'-]+)(?: true| follow| hold| happen)?", q
    ):
        return "query", literal(m[1])
    if m := re.fullmatch(r"(?:is|does) (.+?) (?:true|follow|hold)", q):
        return "query", literal(m[1])
    if m := re.fullmatch(
        r"what (?:follows|happens|can we (?:conclude|infer|deduce)|is implied)(?: next| now| from this)?",
        q,
    ):
        return "closure", ""
    return "", None


def rule(text):
    # one-way implication, no affirming the consequent
    conditional = re.fullmatch(r"(?:if|whenever|when) (.+?)(?:,? then |, )(.+)", text)
    reverse = re.fullmatch(r"(.+?) if (.+)", text)
    causes = re.fullmatch(
        r"(.+?) (?:causes|implies|leads to|results in|triggers|->|=>) (.+)", text
    )
    if conditional:
        left, right = conditional.groups()
    elif reverse:
        right, left = reverse.groups()
    elif causes:
        left, right = causes.groups()
    else:
        return
    # Inclusive disjunction in the premise becomes two rules. A disjunctive
    # conclusion would be underdetermined, so that form is deliberately rejected.
    body = left.strip(", ")
    if " and " in body and " or " in body:
        return
    heads = list(map(literal, right.split(" and ")))
    branches = [
        tuple(map(literal, group.split(" and "))) for group in body.split(" or ")
    ]
    if not all(heads) or not all(all(b) for b in branches):
        return
    return [(tuple(dict.fromkeys(b)), h) for b in branches for h in heads]


def closure(facts, rules, turn):
    """Queue each new fact once. An implication fires after its final premise."""
    proof = {a: () for a in facts}
    depth = dict.fromkeys(facts, 0)
    need = [len(body) for body, _ in rules]
    dependents = defaultdict(list)
    for i, (body, head) in enumerate(rules):
        for atom in body:
            dependents[atom].append(i)
    queue = deque(proof)
    limited = False
    while queue:
        atom = queue.popleft()
        for i in dependents[atom]:
            turn.charge(bytes_used=384 * len(proof) + 512 * len(rules))
            need[i] -= 1
            body, head = rules[i]
            if need[i] or head in proof:
                continue
            distance = 1 + max(depth[x] for x in body)
            if distance > turn.budget.max_depth:
                limited = True
                continue
            turn.charge(depth=distance)
            proof[head] = body
            depth[head] = distance
            queue.append(head)
    if limited and any(not n and rules[i][1] not in proof for i, n in enumerate(need)):
        raise LimitReached("depth")
    return proof


def backward(goal, facts, rules, turn):
    """Independent top-down proof or set of missing assumptions, with cycle cuts."""
    by_head = defaultdict(list)
    for body, head in rules:
        by_head[head].append(body)
    proven = set(facts)

    def visit(target, path):
        if target in proven:
            return True
        if target in path:
            return False
        if len(path) >= turn.budget.max_depth:
            return False
        for branch in by_head[target]:
            turn.charge(depth=len(path) + 1)
            if all(visit(part, path | {target}) for part in branch):
                proven.add(target)
                return True
        return False

    return visit(goal, set())


def hypotheses(target, rules, known, turn):
    """Construct small missing-premise sets. Replay to reject cyclic or inconsistent ones."""
    by_head = defaultdict(list)
    for body, head in rules:
        by_head[head].append(body)
    cap = 4 + turn.verification * 4

    def missing(atom, path):
        if atom in known and path:
            return [frozenset()]
        if atom in path or opposite(atom) in known:
            return []
        if not by_head[atom]:
            return [frozenset([atom])] if path else []
        if len(path) >= turn.budget.max_depth:
            raise LimitReached("depth")
        possibilities = set()
        for deps in by_head[atom]:
            turn.charge(depth=len(path) + 1)
            groups = [missing(x, path | {atom}) for x in deps]
            for items in product(*groups):
                turn.charge()
                candidate = frozenset().union(*items)
                if candidate and not any(opposite(x) in candidate for x in candidate):
                    possibilities.add(candidate)
                if len(possibilities) >= cap:
                    break
        return sorted(possibilities, key=lambda x: (len(x), sorted(x)))[:cap]

    answers = []
    for proposal in missing(target, set()):
        if any(s <= proposal for s in answers):
            continue
        model = closure(list(known) + sorted(proposal), rules, turn)
        if target in model and not any(opposite(x) in model for x in model):
            answers.append(proposal)
    return answers


def evidence(atom, proof):
    ordered = []
    seen = set()

    def trace(x):
        if x in seen:
            return
        seen.add(x)
        deps = proof[x]
        for dep in deps:
            trace(dep)
        if deps:
            ordered.append(
                "By the rule, "
                + " and ".join(f"“{show(p)}”" for p in deps)
                + " → "
                + f"“{show(x)}”."
            )
        else:
            ordered.append("You gave “" + show(x) + "”.")

    trace(atom)
    return tuple(ordered)


def reason(model, mode, goal, turn):
    facts, rules = model["facts"], model["rules"]
    turn.event(
        "infer", f"Forward chaining over {len(facts)} fact(s) and {len(rules)} rule(s)"
    )
    proof = closure(facts, rules, turn)
    conflict = next((x for x in proof if opposite(x) in proof), None)
    if conflict:
        support = evidence(conflict, proof) + evidence(opposite(conflict), proof)
        return Answer(
            f"{'No. ' if mode=='consistent' else ''}The premises conflict. They support both “{show(conflict)}” and “{show(opposite(conflict))}”. Which premise should change?",
            "contradiction",
            0.98,
            support,
        )
    if mode == "consistent":
        return Answer(
            "Yes. These implications have a consistent set of consequences.",
            "deduction",
            0.95,
            (f"Checked {len(proof)} conclusions against their explicit negations.",),
            "Yes",
        )
    if mode == "closure":
        new = [x for x in proof if x not in facts]
        text = " ".join(show(x) + "." for x in new)
        return Answer(
            text or "The given rules add no new conclusions.",
            "deduction",
            0.98,
            tuple(" → ".join([*map(show, proof[x]), show(x)]) for x in new),
        )
    neg = opposite(goal)
    true = goal in proof
    if mode == "explain" and neg not in proof and (not true or goal in facts):
        turn.event("hypothesize", "Testing missing premises against the supplied rules")
        background = closure([x for x in facts if x != goal], rules, turn)
        if goal in background:
            return Answer(
                f"{show(goal)} follows even without assuming it.",
                "deduction",
                0.99,
                evidence(goal, background),
            )
        guesses = hypotheses(goal, rules, background, turn)
        if not guesses:
            return Answer(
                "The stated rules don't identify a cause. What might lead to that outcome?",
                "uncertain",
                0.2,
            )
        choices = [" and ".join(map(show, sorted(g))) for g in guesses[:4]]
        return Answer(
            "Possible explanations include "
            + " or ".join(f"“{x}”" for x in choices)
            + ". The rules alone don't prove any of these happened.",
            "hypothesis",
            0.35,
            tuple(
                f"Adding {c} satisfies a sufficient condition for {show(goal)}."
                for c in choices
            ),
        )
    if not true and neg not in proof:
        incoming = [body for body, head in rules if head == goal]
        missing = next(
            ([show(x) for x in body if x not in proof] for body in incoming), []
        )
        reverse = next((h for b, h in rules if goal in b and h in proof), None)
        why = (
            f"“{show(reverse)}” doesn't prove the reverse implication."
            if reverse
            else (
                "I would need " + " and ".join(f"“{x}”" for x in missing) + "."
                if missing
                else "Neither the statement nor its opposite follows from the supplied premises."
            )
        )
        text = (
            "No, not necessarily. "
            if mode == "must"
            else f"“{show(goal)}” is undetermined. "
        ) + why
        return Answer(
            text,
            "uncertain",
            0.25,
            (why,),
            "Not necessarily" if mode == "must" else "Unknown",
        )
    conclusion = goal if true else neg
    support = evidence(conclusion, proof)
    if turn.verification:
        if not backward(conclusion, facts, rules, turn):
            raise LimitReached("verification")
        turn.event("verify", "Replayed the conclusion by backward chaining")
    if turn.verification >= 2:
        # Repeat saturation from scratch in a different rule order.
        check = closure(facts, rules[::-1], turn)
        if set(check) != set(proof):
            raise LimitReached("consistency")
        turn.event("verify", "Checked invariance under reversed rule order")
    prefix = "Yes" if true else "No"
    return Answer(
        f"{prefix}. {show(conclusion)}."
        + (
            " This follows from "
            + " and ".join(f"“{show(dep)}”" for dep in proof[conclusion])
            + "."
            if proof[conclusion]
            else ""
        ),
        "deduction",
        0.99,
        support,
        prefix,
    )


def universal(clauses, query):
    """Instantiate unary universal claims only for the subject being queried."""
    rules = []
    concrete = []
    for clause in clauses:
        m = re.fullmatch(
            r"(all|every|each|no) (?:the )?([\w-]+) (?:are|is) (not )?(?:(?:a|an) )?([\w-]+)",
            clause,
        )
        if m:
            if m[1] == "no" and m[3]:
                return
            left = plural_to_class(m[2]) if m[1] == "all" else m[2]
            right = plural_to_class(m[4]) if m[1] in ("all", "no") else m[4]
            negative = bool(m[1] == "no" or m[3])
            if m[1] == "no":
                left = plural_to_class(left)
            rules.append((left, right, negative))
            if negative:
                rules.append((right, left, True))
        elif m := re.fullmatch(r"([\w'-]+) is (not )?(?:an? )?([\w-]+)", clause):
            concrete.append((m[1], m[3], bool(m[2])))
        else:
            return
    if not rules:
        return
    query_m = re.fullmatch(
        r"(?:is (?:every|each)|are all) ([\w-]+) (?:an? )?([\w-]+)", query
    )

    def membership(name, word):
        article = "an" if word[:1] in "aeiou" else "a"
        return f"{name} is {article} {word}"

    if query_m:
        a, b = query_m.groups()
        if query.startswith("are all"):
            a, b = map(plural_to_class, (a, b))
        subject = "any " + a
        facts = [membership(subject, a)]
        goal = membership(subject, b)
    elif m := re.fullmatch(
        r"(?:is|must) ([\w'-]+) (?:be )?(not )?(?:an? )?([\w-]+)", query
    ):
        subject = m[1]
        facts = [
            ("!" if neg else "") + membership(name, prop)
            for name, prop, neg in concrete
            if name == subject
        ]
        goal = ("!" if m[2] else "") + membership(subject, m[3])
    else:
        return
    instantiated = [
        ((membership(subject, a),), ("!" if neg else "") + membership(subject, b))
        for a, b, neg in rules
    ]
    return {"facts": facts, "rules": instantiated}, goal


def infer(q, prior, state, turn):
    """Parse a complete conditional problem, or modify the most recent theory."""
    if len(q) > 5600:
        return
    model = prior.get("theory")
    if model:
        # Counterfactuals change a copy. Subsequent factual questions see the source assumptions.
        counter = re.fullmatch(
            r"(?:what if|what would happen if|suppose|imagine|instead assume|actually|correction)[, :]+(.+?)(?: instead| after all)?",
            q,
        )
        if counter:
            replacement, _, asked = counter[1].partition("? ")
            replacement = re.sub(r" instead$", "", replacement)
            updates = list(map(literal, replacement.split(" and ")))
            if not all(updates):
                return
            revised = dict(model)
            revised["facts"] = [
                x
                for x in model["facts"]
                if x not in updates and opposite(x) not in updates
            ] + updates
            if len(revised["facts"]) > 120:
                return Answer(
                    "This scenario is full. Start a new one with the premises you still need.",
                    "clarify",
                    0.2,
                )
            correction = q.startswith(("actually", "correction"))
            state["theory"] = revised if correction else model
            turn.event(
                "revise",
                "Updating premises" if correction else "Testing a temporary branch",
            )
            mode, goal = question(asked) if asked else (model["mode"], model["goal"])
            if goal is None:
                return
            return reason(revised, mode, goal, turn)
        mode, goal = question(q)
        if (
            goal is not None
            and not re.search(r"[.;]", q)
            and (
                mode == "consistent"
                or mode == "closure"
                or any(
                    goal.lstrip("!") == x.lstrip("!")
                    for body, h in model["rules"]
                    for x in (*body, h)
                )
                or goal in model["facts"]
                or opposite(goal) in model["facts"]
            )
        ):
            state["theory"] = dict(model, mode=mode, goal=goal)
            return reason(model, mode, goal, turn)
    if not re.search(
        r"(?:^|[.;] )(?:if |when |whenever |all |each |every |no )| (?:causes|implies|triggers|leads to|results in|->|=>) ",
        q,
    ):
        return
    # Conditional lists of class inclusions are distinct from propositional
    # antecedents. Split only if each conjunct starts with a quantifier.
    if re.match(r"^(?:if )?(?:all|every|each|no) ", q) and " then " not in q:
        q = re.sub(r"^if ", "", q)
        q = re.sub(r",? and (?=(?:all|each|every|no) )", ". ", q)
    clauses = [
        s.strip()
        for s in re.split(
            r"\s*(?:[.;?]|, +(?=(?:is|does|must|can|what|will|are) ))\s*", q
        )
        if s.strip()
    ]
    if len(clauses) < 2 or len(clauses) > 121:
        return
    query = clauses.pop()
    # A witnessed subclass plus a single universal rule only entails
    # a conclusion for the witnesses. It says nothing about the rest.
    if len(clauses) == 2:
        witnesses = re.fullmatch(r"some ([\w-]+) are ([\w-]+)", clauses[0])
        rule_text = re.fullmatch(
            r"all ([\w-]+)(?: objects| things)? (?:are )?([\w-]+)", clauses[1]
        )
        target = re.fullmatch(
            r"(?:does every|do all|is every|are all) ([\w-]+) (?:necessarily )?(?:an? )?([\w-]+)",
            query,
        )
        if witnesses and rule_text and target:
            norm = plural_to_class
            if (
                norm(witnesses[1]) == norm(target[1])
                and norm(witnesses[2]) == norm(rule_text[1])
                and norm(target[2]) == norm(rule_text[2])
                and len({norm(witnesses[1]), norm(witnesses[2]), norm(target[2])}) == 3
            ):
                turn.charge(3)
                return Answer(
                    f"Not necessarily. The first premise covers only some {witnesses[1]}. A second member outside that group could lack the property without contradicting either premise.",
                    "deduction",
                    0.95,
                    (
                        "A statement about some members does not establish a universal conclusion.",
                    ),
                    "Not necessarily",
                )
    possible = re.fullmatch(
        r"(?:can|could) (?:an? |any )([\w-]+) (?:also )?be (?:an? )?([\w-]+)", query
    )
    if possible:
        query = f"is every {possible[1]} a {possible[2]}"
    if m := re.fullmatch(
        r"(?:does (?:this|that|it) (?:prove|mean|guarantee)|is (?:that|this|it) (?:proof|evidence) that) (.+)",
        query,
    ):
        query = "does it follow that " + m[1]
    quant = universal(clauses, query)
    if possible and not quant:
        return
    if quant:
        model, goal = quant
        mode = "query"
        if possible:
            known = closure(model["facts"], model["rules"], turn)
            if goal not in known and opposite(goal) not in known:
                return Answer(
                    "The premises do not rule it out, but they don't establish an example either.",
                    "uncertain",
                    0.45,
                )
        turn.event("instantiate", "Scoped universal predicates to one subject")
    else:
        mode, goal = question(query)
        if goal is None:
            return
        model = {"rules": [], "facts": []}
        for s in clauses:
            rules = rule(s)
            if rules:
                model["rules"].extend(rules)
            else:
                premise = re.sub(r"^(?:assume|given|suppose) (?:that )?", "", s)
                atoms = list(map(literal, premise.split(" and ")))
                if not all(atoms) or any(
                    t.startswith(("all ", "every ", "no ")) for t in atoms
                ):
                    if model["rules"] or " then " in s:
                        return Answer(
                            "I couldn't separate all the conditions. Can you state each premise and its consequence separately?",
                            "clarify",
                            0.2,
                        )
                    return
                model["facts"].extend(atoms)
        if not model["rules"]:
            return
    model.update(goal=goal, mode=mode)
    state["theory"] = model
    return reason(model, mode, goal, turn)
