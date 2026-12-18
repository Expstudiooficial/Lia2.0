"""Aggregate completed reviewer forms against a separate randomization key."""

import argparse
import csv
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

FIELDS = ("adherence", "composition", "lighting", "geometry", "overall")


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as file:
        data = list(csv.DictReader(file))
    index = {r["id"]: r for r in data}
    if not data or len(data) != len(index):
        raise ValueError("Missing or repeated question IDs")
    return index


def tally(key, reviews):
    answers = rows(key)
    if not reviews:
        raise ValueError("No reviews")
    forms = [rows(path) for path in reviews]
    if any(form.keys() != answers.keys() for form in forms):
        raise ValueError("All forms must match the key")
    result = {"prompts": len(answers), "forms": len(forms)}
    for field in FIELDS:
        counts = Counter()
        agree = total = 0
        for number, entry in answers.items():
            first = "A" if entry["A is first folder"] == "True" else "B"
            ratings = [f[number][field].strip().upper() for f in forms]
            for rating in ratings:
                if rating not in ("A", "B", "TIE", "FAIL"):
                    raise ValueError(f"Unrated {number} {field}")
                counts[
                    (
                        rating.lower()
                        if rating in ("TIE", "FAIL")
                        else "first" if rating == first else "second"
                    )
                ] += 1
            for x, y in combinations(ratings, 2):
                total += 1
                agree += x == y
        result[field] = {
            **counts,
            "pairwise_agreement": agree / total if total else None,
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path)
    parser.add_argument("forms", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(tally(args.key, args.forms), indent=2))
