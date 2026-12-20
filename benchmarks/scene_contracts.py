"""Audit saved plans from media_trial.gallery. This checks metadata, not visual quality.

Run with a gallery directory. An unsupported request fails all its checks. Object
presence in a plan cannot prove it was drawn well, or even that it is visible.
"""

from pathlib import Path
import json
import sys
from collections import Counter


def contracts():
    return [
        ("mountains", "dawn"),
        ("lake", "sunset", "cabin=1", "cabin:wooden", "+woods", "+frost", "+lights"),
        ("meadow", "dawn", "house:stone", "barn:red", "house<barn", "windmill^house"),
        ("room", "night", "armchair:blue", "window=1", "plant=2", "lamp=1"),
        ("meadow", "snow", "fox=1", "tree=1", "tree^fox"),
        ("hills", "sunset", "hiker=1", "+alpine"),
        ("table", "mug:white", "book=2", "lamp=1"),
        ("forest", "observatory=1", "aurora"),
        ("lake", "sailboat=3", "dawn"),
        ("river", "bridge=1", "castle=1", "balloon=1", "balloon^bridge"),
        ("street", "house=3", "clock tower=1", "night", "rain"),
        ("street", "bicycle:blue", "cafe=1", "sunset", "title=open road"),
        ("knot", "night", "gold", "metal"),
        ("robot", "wave", "orange", "glossy"),
        ("lunar", "astronaut=1", "rocket=1", "astronaut<rocket"),
        ("canyon", "dawn"),
        ("jellyfish", "night"),
        ("coast", "lighthouse=1", "night", "+rock"),
    ]


def check(d, test):
    objects = d.get("layers", [])
    counts = Counter(a["name"] for a in objects)
    if test.startswith("+"):
        return test[1:] in d.get("features", [])
    if test.startswith("title="):
        return d.get("title", "").casefold() == test[6:]
    if "=" in test:
        a, n = test.rsplit("=", 1)
        return counts[a] == int(n)
    if ":" in test:
        a, t = test.split(":")
        return any(
            v["name"] == a and t in (v.get("color"), v.get("material")) for v in objects
        )
    for symbol, axis in (("<", "x"), ("^", "y")):
        if symbol in test:
            a, b = test.split(symbol)
            return any(
                v["name"] == a and u["name"] == b and v[axis] < u[axis]
                for v in objects
                for u in objects
            )
    return any(
        d.get(k) == test
        for k in (
            "scene",
            "environment",
            "palette",
            "weather",
            "pose",
            "color",
            "material",
        )
    )


def evaluate(folder):
    rows = json.loads((folder / "images.json").read_text())
    if len(rows) != len(contracts()):
        raise ValueError(
            "This audit expects the original 18 media_trial requests in order"
        )
    results = []
    for row, tests in zip(rows, contracts()):
        d = (
            {}
            if "error" in row
            else json.loads((folder / (row["name"] + ".json")).read_text())["settings"]
        )
        results.append(
            dict(
                prompt=row["prompt"],
                checks={s: check(d, s) for s in tests},
                output=bool(d),
            )
        )
    passed = sum(sum(r["checks"].values()) for r in results)
    total = sum(len(r["checks"]) for r in results)
    sessions = sum(all(r["checks"].values()) for r in results)
    return dict(
        passed=passed,
        total=total,
        all_plan_checks=sessions,
        requests=len(results),
        plans=results,
    )


if __name__ == "__main__":
    for a in sys.argv[1:]:
        folder = Path(a)
        result = evaluate(folder)
        (folder / "plan-checks.json").write_text(json.dumps(result, indent=2))
        print(
            folder,
            result["passed"],
            "/",
            result["total"],
            "properties,",
            result["all_plan_checks"],
            "/",
            result["requests"],
            "complete plans",
        )
