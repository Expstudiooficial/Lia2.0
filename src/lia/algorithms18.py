"""Run 18 staging algorithms for LIA 2.0 (NTOC/PI, stdlib only).

30 distinct, deterministic, self-contained functions intended to be moved
verbatim to ``src/lia/algorithms18.py`` and registered in
``lia.nci.ALGORITHM_REGISTRY`` (114 -> 144). None duplicates an existing
registry callable: e.g. ``parse_roman`` is the inverse of the existing
the Roman numeral formatter, ``levenshtein_alignment`` returns an edit
script (existing ``edit_distance`` returns only a number), and
``keyword_density`` is a frequency ratio (existing ``keyword_extract``
ranks keywords). No pretrained models, no external APIs.
"""
from __future__ import annotations

import heapq
import math
import re
from collections import Counter, deque

__all__ = [
    "dijkstra_shortest_paths", "topological_sort_kahn",
    "union_find_components", "bfs_levels",
    "levenshtein_alignment", "ngram_similarity", "split_sentences",
    "keyword_density", "extended_gcd", "prime_sieve", "reduce_fraction",
    "matrix_multiply", "matrix_transpose", "matrix_determinant",
    "median_value", "mode_values", "variance_stddev", "percentile_value",
    "compound_interest", "solve_quadratic", "binary_search_index",
    "quicksort_values", "mergesort_values", "top_k_largest",
    "run_length_encode", "luhn_valid", "isbn_valid", "convert_base",
    "parse_roman", "weekday_zeller",
]


# --- graph ---------------------------------------------------------------
def dijkstra_shortest_paths(graph, start):
    """Shortest distances from ``start`` in a weighted graph.

    ``graph`` maps node -> {neighbour: non-negative weight}. Returns
    {node: distance} for every reachable node (start = 0). Raises
    ValueError on a negative weight. Unreachable nodes are omitted.
    """
    dist = {start: 0}
    heap = [(0, 0, start)]
    counter = 1
    while heap:
        d, _, node = heapq.heappop(heap)
        if d != dist.get(node):
            continue
        for nbr, w in graph.get(node, {}).items():
            if w < 0:
                raise ValueError("negative edge weight")
            nd = d + w
            if nbr not in dist or nd < dist[nbr]:
                dist[nbr] = nd
                heapq.heappush(heap, (nd, counter, nbr))
                counter += 1
    return dist


def topological_sort_kahn(graph):
    """Kahn topological order of a DAG: node -> iterable of successors.

    Deterministic: ready nodes are taken in sorted-by-repr order.
    Raises ValueError if the graph contains a cycle.
    """
    nodes = set(graph)
    for succ in graph.values():
        nodes.update(succ)
    indeg = {n: 0 for n in nodes}
    for succ in graph.values():
        for s in succ:
            indeg[s] += 1
    ready = sorted((n for n in nodes if indeg[n] == 0), key=repr)
    out = []
    while ready:
        node = ready.pop(0)
        out.append(node)
        for s in sorted(graph.get(node, ()), key=repr):
            indeg[s] -= 1
            if indeg[s] == 0:
                ready.append(s)
        ready.sort(key=repr)
    if len(out) != len(nodes):
        raise ValueError("graph contains a cycle")
    return out


def union_find_components(items, pairs):
    """Connected groups via union-find with path compression + union by rank.

    ``pairs`` are (a, b) unions over ``items``. Returns a list of sorted
    lists (sorted by repr), groups ordered by their first element.
    """
    parent = {x: x for x in items}
    rank = {x: 0 for x in items}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        if a not in parent or b not in parent:
            raise ValueError("pair references unknown item")
        ra, rb = find(a), find(b)
        if ra == rb:
            continue
        if rank[ra] < rank[rb]:
            ra, rb = rb, ra
        parent[rb] = ra
        if rank[ra] == rank[rb]:
            rank[ra] += 1
    groups = {}
    for x in items:
        groups.setdefault(find(x), []).append(x)
    result = [sorted(g, key=repr) for g in groups.values()]
    return sorted(result, key=lambda g: repr(g[0]) if g else "")


def bfs_levels(graph, start):
    """Breadth-first levels from ``start``: list of lists, level 0 = [start].

    ``graph`` maps node -> iterable of neighbours. Each level is sorted
    by repr for determinism; visited nodes never repeat.
    """
    if start not in graph and not any(start in v for v in graph.values()):
        return [[start]]
    seen = {start}
    levels, frontier = [], [start]
    while frontier:
        levels.append(sorted(frontier, key=repr))
        nxt = []
        for node in frontier:
            for nbr in graph.get(node, ()):
                if nbr not in seen:
                    seen.add(nbr)
                    nxt.append(nbr)
        frontier = nxt
    return levels


# --- text ----------------------------------------------------------------
def levenshtein_alignment(a, b):
    """Optimal Levenshtein alignment of ``a`` to ``b`` as an edit script.

    Returns list of (op, char_a, char_b) with op in
    {'keep', 'sub', 'del', 'ins'}; applying it to ``a`` yields ``b``.
    """
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1,
                           dp[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
    ops, i, j = [], n, m
    while i or j:
        if i and j and dp[i][j] == dp[i - 1][j - 1] + (a[i - 1] != b[j - 1]):
            ops.append(("keep" if a[i - 1] == b[j - 1] else "sub",
                        a[i - 1], b[j - 1]))
            i, j = i - 1, j - 1
        elif i and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(("del", a[i - 1], ""))
            i -= 1
        else:
            ops.append(("ins", "", b[j - 1]))
            j -= 1
    return ops[::-1]


def ngram_similarity(a, b, n=2):
    """Dice coefficient over character n-grams of lowercased ``a``/``b``.

    1.0 = identical n-gram multisets, 0.0 = no shared n-gram. Strings
    shorter than ``n`` fall back to whole-string comparison.
    """
    if n < 1:
        raise ValueError("n must be >= 1")
    a, b = a.lower(), b.lower()
    if len(a) < n or len(b) < n:
        return 1.0 if a == b else 0.0
    ga = Counter(a[i:i + n] for i in range(len(a) - n + 1))
    gb = Counter(b[i:i + n] for i in range(len(b) - n + 1))
    shared = sum((ga & gb).values())
    return 2 * shared / (sum(ga.values()) + sum(gb.values()))


_ABBREV = {"mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs",
           "e.g", "i.e", "etc", "approx", "fig", "no"}


def split_sentences(text):
    """Split text into sentences on ., !, ? honouring common abbreviations
    and decimals (``3.14`` does not split). Empty text -> []."""
    text = " ".join(text.split())
    if not text:
        return []
    parts, start = [], 0
    for m in re.finditer(r"[.!?]+(?=\s|$)", text):
        before = text[start:m.start()].strip()
        last = before.rsplit(" ", 1)[-1].lower() if before else ""
        if m.group().startswith(".") and last in _ABBREV:
            continue
        parts.append(text[start:m.end()].strip())
        start = m.end()
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return [p for p in parts if p]


def keyword_density(text, keyword):
    """Fraction of word tokens in ``text`` equal to ``keyword``
    (case-insensitive, whole words; multi-word keywords count phrases).
    Returns 0.0 for empty text."""
    tokens = re.findall(r"[^\W_]+", text.lower(), flags=re.UNICODE)
    kw = re.findall(r"[^\W_]+", keyword.lower(), flags=re.UNICODE)
    if not tokens or not kw:
        return 0.0
    hits = sum(1 for i in range(len(tokens) - len(kw) + 1)
               if tokens[i:i + len(kw)] == kw)
    return hits / len(tokens)


# --- math ----------------------------------------------------------------
def extended_gcd(a, b):
    """Extended Euclid: return (g, x, y) with a*x + b*y == g == gcd(a, b),
    g >= 0. Also the basis for lcm = |a*b| // g (see ``lcm_value``)."""
    old_r, r = a, b
    old_s, s = 1, 0
    old_t, t = 0, 1
    while r:
        q = old_r // r
        old_r, r = r, old_r - q * r
        old_s, s = s, old_s - q * s
        old_t, t = t, old_t - q * t
    if old_r < 0:
        old_r, old_s, old_t = -old_r, -old_s, -old_t
    return old_r, old_s, old_t


def lcm_value(a, b):
    """Least common multiple (helper, not separately registered)."""
    if a == 0 or b == 0:
        return 0
    return abs(a * b) // extended_gcd(a, b)[0]


def prime_sieve(limit):
    """All primes <= ``limit`` via the sieve of Eratosthenes ([] if < 2)."""
    if limit < 2:
        return []
    sieve = bytearray(b"\x01") * (limit + 1)
    sieve[0:2] = b"\x00\x00"
    for i in range(2, int(limit ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i::i] = b"\x00" * len(sieve[i * i::i])
    return [i for i, ok in enumerate(sieve) if ok]


def reduce_fraction(numerator, denominator):
    """Reduce a fraction to lowest terms: (num, den) with den > 0.
    Raises ValueError for a zero denominator."""
    if denominator == 0:
        raise ValueError("zero denominator")
    if numerator == 0:
        return (0, 1)
    g = math.gcd(numerator, denominator)
    num, den = numerator // g, denominator // g
    if den < 0:
        num, den = -num, -den
    return (num, den)


def _check_matrix(m, name):
    if not m or not m[0] or any(len(r) != len(m[0]) for r in m):
        raise ValueError(f"{name} must be a non-empty rectangular matrix")
    return len(m), len(m[0])


def matrix_multiply(a, b):
    """Matrix product a (n x k) by b (k x m). ValueError on shape clash."""
    n, k = _check_matrix(a, "a")
    k2, m = _check_matrix(b, "b")
    if k != k2:
        raise ValueError("inner dimensions differ")
    return [[sum(a[i][t] * b[t][j] for t in range(k)) for j in range(m)]
            for i in range(n)]


def matrix_transpose(a):
    """Transpose of a rectangular matrix."""
    _check_matrix(a, "a")
    return [list(col) for col in zip(*a)]


def matrix_determinant(a):
    """Determinant of a small square matrix via fraction-free Bareiss
    elimination (exact for integer input). ValueError if not square."""
    n, m = _check_matrix(a, "a")
    if n != m:
        raise ValueError("matrix must be square")
    mat = [list(row) for row in a]
    sign, prev = 1, 1
    for k in range(n - 1):
        if mat[k][k] == 0:
            swap = next((i for i in range(k + 1, n) if mat[i][k] != 0), None)
            if swap is None:
                return 0
            mat[k], mat[swap] = mat[swap], mat[k]
            sign = -sign
        for i in range(k + 1, n):
            for j in range(k + 1, n):
                mat[i][j] = (mat[i][j] * mat[k][k] - mat[i][k] * mat[k][j]) // prev
            mat[i][k] = 0
        prev = mat[k][k]
    return sign * mat[n - 1][n - 1]


def median_value(values):
    """Median of a non-empty numeric sequence (mean of middle pair)."""
    vals = sorted(values)
    if not vals:
        raise ValueError("empty sequence")
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def mode_values(values):
    """All most-frequent values, sorted by repr ([] for empty input)."""
    if not values:
        return []
    counts = Counter(values)
    top = max(counts.values())
    return sorted((v for v, c in counts.items() if c == top), key=repr)


def variance_stddev(values, sample=False):
    """(variance, standard deviation); population by default, sample
    (Bessel-corrected, needs >= 2 values) when ``sample=True``."""
    vals = list(values)
    if not vals or (sample and len(vals) < 2):
        raise ValueError("not enough values")
    mean = sum(vals) / len(vals)
    var = sum((v - mean) ** 2 for v in vals) / (len(vals) - (1 if sample else 0))
    return var, math.sqrt(var)


def percentile_value(values, p):
    """p-th percentile (0..100) with linear interpolation (numpy 'linear')."""
    vals = sorted(values)
    if not vals:
        raise ValueError("empty sequence")
    if not 0 <= p <= 100:
        raise ValueError("p must be in 0..100")
    if len(vals) == 1:
        return vals[0]
    rank = p / 100 * (len(vals) - 1)
    lo, hi = math.floor(rank), math.ceil(rank)
    return vals[lo] + (vals[hi] - vals[lo]) * (rank - lo)


def compound_interest(principal, annual_rate, years, compounds_per_year=1):
    """Future value P(1 + r/n)^(n*t). Rate is a fraction (0.05 = 5%)."""
    if compounds_per_year < 1:
        raise ValueError("compounds_per_year must be >= 1")
    return principal * (1 + annual_rate / compounds_per_year) ** (
        compounds_per_year * years)


def solve_quadratic(a, b, c):
    """Real roots of a*x^2 + b*x + c = 0 as a sorted tuple: () if none,
    one root for a double root / linear case, two otherwise."""
    if a == 0:
        return () if b == 0 else (-c / b,)
    disc = b * b - 4 * a * c
    if disc < 0:
        return ()
    root = math.sqrt(disc)
    if disc == 0:
        return (-b / (2 * a),)
    return tuple(sorted(((-b - root) / (2 * a), (-b + root) / (2 * a))))


# --- data / checks -------------------------------------------------------
def binary_search_index(sorted_values, target):
    """Index of ``target`` in a sorted sequence, or -1 if absent."""
    lo, hi = 0, len(sorted_values) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if sorted_values[mid] == target:
            return mid
        if sorted_values[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1


def quicksort_values(values):
    """Quicksort (median-of-three pivot); returns a new sorted list."""
    vals = list(values)
    if len(vals) < 2:
        return vals
    pivot = sorted((vals[0], vals[len(vals) // 2], vals[-1]))[1]
    less = [v for v in vals if v < pivot]
    equal = [v for v in vals if v == pivot]
    greater = [v for v in vals if v > pivot]
    return quicksort_values(less) + equal + quicksort_values(greater)


def mergesort_values(values):
    """Stable mergesort; returns a new sorted list."""
    vals = list(values)
    if len(vals) < 2:
        return vals
    mid = len(vals) // 2
    left, right = mergesort_values(vals[:mid]), mergesort_values(vals[mid:])
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            out.append(left[i]); i += 1
        else:
            out.append(right[j]); j += 1
    return out + left[i:] + right[j:]


def top_k_largest(values, k):
    """The k largest values, descending, via a bounded heap (O(n log k))."""
    if k <= 0:
        return []
    return sorted(heapq.nlargest(k, values), reverse=True)


def run_length_encode(text):
    """Run-length encoding: 'aaabbc' -> [('a',3),('b',2),('c',1)]."""
    out = []
    for ch in text:
        if out and out[-1][0] == ch:
            out[-1] = (ch, out[-1][1] + 1)
        else:
            out.append((ch, 1))
    return out


def run_length_decode(pairs):
    """Inverse of run_length_encode (helper, not separately registered)."""
    return "".join(ch * count for ch, count in pairs)


def luhn_valid(number):
    """Luhn checksum validation for card-like digit strings (spaces and
    dashes ignored); False for non-digits or length < 2."""
    digits = re.sub(r"[\s-]", "", str(number))
    if len(digits) < 2 or not digits.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total % 10 == 0


def isbn_valid(isbn):
    """Validate an ISBN-10 (mod-11, 'X' allowed) or ISBN-13 (mod-10,
    978/979 prefix) string; hyphens/spaces ignored."""
    s = re.sub(r"[\s-]", "", str(isbn)).upper()
    if len(s) == 10 and s[:9].isdigit() and (s[9].isdigit() or s[9] == "X"):
        total = sum((10 - i) * (10 if c == "X" else int(c))
                    for i, c in enumerate(s))
        return total % 11 == 0
    if len(s) == 13 and s.isdigit() and s[:3] in ("978", "979"):
        total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(s))
        return total % 10 == 0
    return False


_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def convert_base(value, from_base, to_base):
    """Convert an integer string between bases 2..36 (sign preserved,
    output lowercase). ValueError on bad base/digit."""
    if not (2 <= from_base <= 36 and 2 <= to_base <= 36):
        raise ValueError("bases must be in 2..36")
    s = str(value).strip().lower()
    sign = ""
    if s[:1] in "+-":
        sign, s = ("-" if s[0] == "-" else ""), s[1:]
    if not s or any(_DIGITS.index(c) >= from_base if c in _DIGITS else True
                    for c in s):
        raise ValueError("invalid digit for base")
    num = int(s, from_base)
    if num == 0:
        return "0"
    out = []
    while num:
        num, rem = divmod(num, to_base)
        out.append(_DIGITS[rem])
    return sign + "".join(reversed(out))


_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_ROMAN_RE = re.compile(
    r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")


def parse_roman(text):
    """Parse a canonical Roman numeral (1..3999) to int; inverse of the
    existing ``to_roman``. ValueError on non-canonical input ('IIII')."""
    s = str(text).strip().upper()
    if not s or not _ROMAN_RE.match(s):
        raise ValueError("not a canonical roman numeral")
    total, prev = 0, 0
    for ch in reversed(s):
        v = _ROMAN[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    return total


def weekday_zeller(year, month, day):
    """Weekday via Zeller's congruence: 0=Monday .. 6=Sunday (proleptic
    Gregorian). ValueError for impossible month/day ranges."""
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        raise ValueError("month/day out of range")
    m, y = month, year
    if m < 3:
        m += 12
        y -= 1
    k, j = y % 100, y // 100
    h = (day + (13 * (m + 1)) // 5 + k + k // 4 + j // 4 + 5 * j) % 7
    # Zeller h: 0=Saturday .. 6=Friday -> convert to Mon=0
    return (h + 5) % 7
