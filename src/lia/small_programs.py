"""Generate and revise single functions from typed tasks, including affine unit maps."""

from __future__ import annotations

import ast
import re
import textwrap
from fractions import Fraction
from .deliberation import Answer
from .code_targets import checked_name, identifier, language
from .measures import UNITS, UNIT


def unit_pair(text):
    for m in re.finditer(
        rf"(?<!\w)({UNIT}) (?:to|into|in|->|as) (?:degrees? )?({UNIT})(?!\w)", text
    ):
        if m[1] in UNITS and m[2] in UNITS:
            return m[1], m[2]


def fraction(n):
    return (
        str(n.numerator) if n.denominator == 1 else f"({n.numerator} / {n.denominator})"
    )


def unit_function(a, b):
    ad, scale, zero = UNITS[a]
    bd, target, offset = UNITS[b]
    if ad != bd:
        raise ValueError(
            f"{a} measures {ad} and {b} measures {bd}. What conversion relationship should I use?"
        )
    mul = scale / target
    add = (zero - offset) / target
    expr = "value"
    if mul != 1:
        expr += f" * {fraction(mul)}"
    if add:
        expr += (" + " if add >= 0 else " - ") + fraction(abs(add))
    return (
        f"return {expr}",
        f"Converts {a} to {b}. The scale and offset come from the {ad} unit definitions.",
    )


# (recognizer, default function, Python, JavaScript, explanation)
PROGRAMS = [
    (
        r"\b(?:prime(?: number)?|primality)\b",
        "is_prime",
        """if value < 2 or int(value) != value:
    return False
for divisor in range(2, int(value ** 0.5) + 1):
    if value % divisor == 0:
        return False
return True""",
        """if (!Number.isSafeInteger(value) || value < 2) return false;
for (let d = 2; d * d <= value; d++) {
  if (value % d === 0) return false;
}
return true;""",
        "A composite integer has a factor no larger than its square root. This is for ordinary small integers.",
    ),
    (
        r"\bfactorial\b",
        "factorial",
        """if value < 0 or value > 1000 or int(value) != value:
    raise ValueError("Use an integer from 0 to 1000")
result = 1
for n in range(2, int(value) + 1):
    result *= n
return result""",
        """if (!Number.isInteger(value) || value < 0 || value > 170) throw new RangeError("Use an integer from 0 to 170");
let result = 1;
for (let n = 2; n <= value; n++) result *= n;
return result;""",
        "Starts at one, so zero factorial is one. JavaScript numbers can lose integer precision on large results.",
    ),
    (
        r"\bleap year\b",
        "is_leap_year",
        "return value % 400 == 0 or (value % 4 == 0 and value % 100 != 0)",
        "return value % 400 === 0 || (value % 4 === 0 && value % 100 !== 0);",
        "In the Gregorian calendar, century years must be divisible by 400.",
    ),
    (
        r"\bcircumference\b.*\bcircle\b|\bcircle\b.*\bcircumference\b",
        "circumference",
        "return 2 * 3.141592653589793 * value",
        "return 2 * Math.PI * value;",
        "Pass the radius in your chosen length unit.",
    ),
    (
        r"\barea\b.*\bcircle\b|\bcircle\b.*\barea\b",
        "circle_area",
        "return 3.141592653589793 * value ** 2",
        "return Math.PI * value ** 2;",
        "Pass the radius. The result is in square units.",
    ),
    (
        r"\b(?:volume|capacity)\b.*\bsphere\b|\bsphere\b.*\bvolume\b",
        "sphere_volume",
        "return 4 / 3 * 3.141592653589793 * value ** 3",
        "return (4 / 3) * Math.PI * value ** 3;",
        "Pass the radius. The result is in cubic units.",
    ),
    (
        r"\b(?:palindrome|palindromic)\b",
        "is_palindrome",
        """letters = "".join(c for c in value.lower() if c.isalnum())
return letters == letters[::-1]""",
        r"""const letters = Array.from(value.toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""));
return letters.join("") === letters.reverse().join("");""",
        "Compares letters and digits in both directions, ignoring punctuation and case.",
    ),
    (
        r"\b(?:count|number of)\b.*\bvowels?\b",
        "count_vowels",
        'return sum(1 for c in value.lower() if c in "aeiou")',
        "return (value.match(/[aeiou]/gi) || []).length;",
        "Counts occurrences of the five English vowel letters.",
    ),
    (
        r"\b(?:to|into|create|generate|make|build) (?:an? )?(?:url )?slug\b|\bslugify\b",
        "slugify",
        """chars = (c if c.isascii() and c.isalnum() else " " for c in value.lower())
return "-".join("".join(chars).split())""",
        """return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");""",
        "Builds an ASCII URL slug. Non-ASCII characters become separators.",
    ),
    (
        r"\b(?:word (?:frequency|frequencies)|count (?:how often )?each word)\b",
        "word_frequencies",
        """counts = {}
for word in value.lower().split():
    counts[word] = counts.get(word, 0) + 1
return counts""",
        r"""const counts = Object.create(null);
for (const word of value.toLowerCase().split(/\s+/).filter(Boolean)) {
  counts[word] = (counts[word] || 0) + 1;
}
return counts;""",
        "Groups whitespace-separated words without case distinctions. Punctuation stays attached.",
    ),
    (
        r"\b(?:fibonacci|fib)\b",
        "fibonacci",
        """if int(value) != value or not 0 <= value <= 10000:
    raise ValueError("Use an integer from 0 to 10000")
a, b = 0, 1
for i in range(int(value)):
    a, b = b, a + b
return a""",
        """if (!Number.isInteger(value) || value < 0 || value > 78) throw new RangeError("Use an integer from 0 to 78");
let a = 0, b = 1;
for (let i = 0; i < value; i++) [a, b] = [b, a + b];
return a;""",
        "Returns the term at a zero-based index using two running values.",
    ),
    (
        r"\b(?:sum of|add up|sum) (?:the |its )?digits\b",
        "sum_digits",
        "return sum(int(digit) for digit in str(abs(value)))",
        "return Array.from(String(Math.abs(value)), Number).reduce((a,b) => a+b, 0);",
        "Pass an integer. The sign is ignored.",
    ),
    (
        r"\b(?:reverse|flip) (?:a |the |an? given )?(?:string|word|text)\b",
        "reverse_text",
        "return value[::-1]",
        "return Array.from(value).reverse().join('');",
        "Reverses the sequence of Unicode code points.",
    ),
]


def emit(task, state, turn):
    name = checked_name(task["name"])
    lang = task["lang"]
    op = task["op"]
    if op == "convert":
        body, detail = unit_function(*task["units"])
        if lang == "javascript":
            body += ";"
    else:
        _, _, py, js, detail = next(p for p in PROGRAMS if p[1] == op)
        body = py if lang == "python" else js
    if lang == "python":
        src = f"def {name}(value):\n" + textwrap.indent(body, "    ")
        ast.parse(src)
        turn.event("verify", "Parsed Python source without executing it")
    else:
        src = f"function {name}(value) {{\n" + textwrap.indent(body, "  ") + "\n}"
        turn.event("compile", "Prepared a JavaScript function")
    state["program"] = task
    block = f"```{lang}\n{src}\n```"
    return Answer(block + "\n\n" + detail, "how_to_code", 0.9, (detail,), block)


def file_task(q, state, turn):
    if not re.search(r"\b(?:text file|file|txt)\b", q):
        return
    if re.search(
        r"\b(?:all files|dir|folder|csv|pdf|binary|json|yaml|spreadsheet|recursive|xml)\b",
        q,
    ):
        return
    if re.search(r"\b(?:count|number of)\b.*\b(?:words|lines|characters)\b", q):
        metric = re.search(r"\b(words|lines|characters)\b", q)[1]
        term = {"words": "len(line.split())", "lines": "1", "characters": "len(line)"}[
            metric
        ]
        src = f"""from pathlib import Path
import argparse


def count_{metric}(path):
    with Path(path).open("r", encoding="utf-8", newline="") as stream:
        return sum({term} for line in stream)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    print(count_{metric}(args.path))"""
        ast.parse(src)
        block = f"```python\n{src}\n```"
        note = "Save as count.py, then run `python count.py notes.txt`. It reads a UTF-8 file one line at a time."
        turn.event(
            "build", "Prepared a streaming file reader without opening any files"
        )
        return Answer(block + "\n\n" + note, "how_to_code", 0.9, (note,), block)


def extra_program(q, lang, state, turn):
    """Additional clean, stdlib Python & JS utility generators."""
    py_map = [
        (r"\bpassword\b", "password_generator", '''import secrets, string

def generate_password(length=16):
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    return "".join(secrets.choice(alphabet) for _ in range(max(8, length)))

if __name__ == "__main__":
    print(generate_password())''', "Uses `secrets` for cryptographically strong random passwords."),
        (r"\btodo\b|\btask list\b", "todo_cli", '''def main():
    tasks = []
    while True:
        cmd = input("[a]dd [l]ist [d]one [q]uit > ").strip().lower()
        if cmd == "a":
            tasks.append(input("Task: ").strip())
        elif cmd == "l":
            for i, t in enumerate(tasks, 1):
                print(f"{i}. {t}")
        elif cmd == "d":
            idx = int(input("Number: ")) - 1
            if 0 <= idx < len(tasks):
                tasks.pop(idx)
        elif cmd == "q":
            break

if __name__ == "__main__":
    main()''', "Simple in-memory interactive todo CLI."),
        (r"\bage calculator\b", "calculate_age", '''from datetime import date

def calculate_age(birth_year, birth_month, birth_day, today=None):
    ref = today or date.today()
    years = ref.year - birth_year
    if (ref.month, ref.day) < (birth_month, birth_day):
        years -= 1
    return years''', "Calculates exact age in full years from a birth date."),
        (r"(?<!age )\bcalculator\b", "calculator", '''def calculate(a, op, b):
    ops = {"+": a + b, "-": a - b, "*": a * b, "/": a / b if b else float("inf")}
    if op not in ops:
        raise ValueError(f"Unsupported operator: {op}")
    return ops[op]

if __name__ == "__main__":
    print(calculate(12, "*", 7))''', "Supports +, -, *, / with zero-division guard."),
        (r"\bjson format(?:ter)?\b|\bpretty[- ]?print json\b|\bformat json\b", "json_formatter", '''import json

def format_json(raw):
    return json.dumps(json.loads(raw), indent=2, sort_keys=True, ensure_ascii=False)

if __name__ == "__main__":
    print(format_json('{"b":2,"a":1}'))''', "Pretty-prints and validates JSON text using the standard library."),
        (r"\bcsv reader\b|\bread csv\b", "csv_reader", '''import csv
from pathlib import Path

def read_csv(path):
    with Path(path).open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))''', "Reads a UTF-8 CSV file into a list of dictionaries."),
        (r"\bword count(?:er)?\b", "word_counter", '''from collections import Counter

def count_words(text):
    return dict(Counter(text.lower().split()))''', "Counts occurrences of each whitespace-separated word."),
        (r"\bfile renamer\b|\brename files\b", "file_renamer", '''from pathlib import Path

def rename_with_prefix(folder, prefix):
    for p in sorted(Path(folder).iterdir()):
        if p.is_file():
            p.rename(p.with_name(f"{prefix}{p.name}"))''', "Renames every file in a folder by prepending a prefix."),
        (r"\bcountdown\b|\btimer\b", "countdown_timer", '''import time

def countdown(seconds):
    for left in range(seconds, 0, -1):
        print(f"{left}s remaining")
        time.sleep(1)
    print("Done!")''', "Prints a 1-second countdown in the terminal."),
        (r"\bguess(?:ing)? game\b", "number_guess", '''import random

def play():
    secret = random.randint(1, 100)
    while (guess := int(input("Guess (1-100): "))) != secret:
        print("Higher!" if guess < secret else "Lower!")
    print("You got it!")''', "Classic 1-100 number guessing game."),
        (r"\brock paper scissors\b", "rps_game", '''import random

def play(choice):
    beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
    bot = random.choice(list(beats))
    if choice == bot:
        return f"Tie (both chose {bot})"
    return f"You win ({choice} beats {bot})" if beats[choice] == bot else f"Bot wins ({bot} beats {choice})"''', "Rock-paper-scissors round against a random pick."),
        (r"\bhangman\b", "hangman", '''def mask_word(secret, guessed):
    return " ".join(c if c in guessed else "_" for c in secret)

def is_won(secret, guessed):
    return all(c in guessed for c in secret)''', "Core word-masking and win-check helpers for Hangman."),
        (r"\bweb scraper\b|\bscraper\b", "scraper_template", '''from urllib.request import urlopen
import re

def fetch_title(url):
    html = urlopen(url, timeout=10).read().decode("utf-8", errors="ignore")
    m = re.search(r"<title>(.*?)</title>", html, re.I | re.S)
    return m[1].strip() if m else ""''', "Stdlib template that fetches a page and extracts its <title>."),
        (r"\bunit converter\b|\btemperature converter\b", "unit_converter", '''def c_to_f(c):
    return c * 9 / 5 + 32

def km_to_miles(km):
    return km * 0.621371''', "Simple temperature and distance conversion helpers."),
        (r"\bbmi\b", "bmi_calculator", '''def bmi(weight_kg, height_m):
    if height_m <= 0:
        raise ValueError("Height must be positive")
    return round(weight_kg / (height_m ** 2), 2)''', "Calculates Body Mass Index from kg and meters."),
        (r"\btip calculator\b", "tip_calculator", '''def split_bill(total, tip_pct=15, people=1):
    grand = total * (1 + tip_pct / 100)
    return round(grand, 2), round(grand / max(1, people), 2)''', "Returns grand total and per-person share."),
        (r"\bbubble sort\b", "bubble_sort", '''def bubble_sort(items):
    arr = list(items)
    for i in range(len(arr)):
        for j in range(0, len(arr) - i - 1):
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
    return arr''', "Returns a sorted copy using bubble sort."),
        (r"\bmerge sort\b", "merge_sort", '''def merge_sort(items):
    if len(items) <= 1:
        return list(items)
    mid = len(items) // 2
    left, right = merge_sort(items[:mid]), merge_sort(items[mid:])
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            out.append(left[i]); i += 1
        else:
            out.append(right[j]); j += 1
    return out + left[i:] + right[j:]''', "Divide-and-conquer stable O(n log n) merge sort."),
        (r"\bbinary search\b", "binary_search", '''def binary_search(arr, target):
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        lo, hi = (mid + 1, hi) if arr[mid] < target else (lo, mid - 1)
    return -1''', "Iterative O(log n) binary search on a sorted sequence."),
        (r"\bfizzbuzz\b", "fizzbuzz", '''def fizzbuzz(n=100):
    out = []
    for i in range(1, n + 1):
        out.append("FizzBuzz" if i % 15 == 0 else "Fizz" if i % 3 == 0 else "Buzz" if i % 5 == 0 else str(i))
    return out''', "Returns FizzBuzz labels from 1 to n."),
        (r"\bdice roller\b|\bdice\b", "dice_roller", '''import random

def roll_dice(count=1, sides=6):
    return [random.randint(1, sides) for _ in range(count)]''', "Rolls `count` dice with `sides` faces."),
        (r"\bcoin flip\b", "coin_flip", '''import random

def flip_coin():
    return random.choice(["Heads", "Tails"])''', "Simulates a fair coin flip."),
        (r"\bstopwatch\b", "stopwatch_cli", '''import time

def stopwatch():
    input("Press Enter to start...")
    start = time.monotonic()
    input("Press Enter to stop...")
    print(f"Elapsed: {time.monotonic() - start:.2f}s")''', "Measures elapsed time with monotonic clock."),
        (r"\bmarkdown\b", "markdown_to_html", '''import re

def md_to_html(text):
    text = re.sub(r"^# (.+)$", r"<h1>\\1</h1>", text, flags=re.M)
    text = re.sub(r"\\*\\*(.+?)\\*\\*", r"<strong>\\1</strong>", text)
    return re.sub(r"\\*(.+?)\\*", r"<em>\\1</em>", text)''', "Converts basic Markdown headings, bold, and italics to HTML."),
        (r"\burl validator\b|\bvalidate url\b", "url_validator", '''from urllib.parse import urlparse

def is_valid_url(url):
    p = urlparse(url)
    return p.scheme in ("http", "https") and bool(p.netloc)''', "Checks for http/https scheme and a network host."),
        (r"\bemail validator\b|\bvalidate email\b", "email_validator", '''import re

def is_valid_email(email):
    return bool(re.fullmatch(r"[^@\\s]+@[^@\\s]+\\.[^@\\s]+", email))''', "Lightweight email format check."),
        (r"\bcaesar cipher\b|\bcaesar\b", "caesar_cipher", '''def caesar(text, shift=3):
    out = []
    for ch in text:
        if ch.isalpha():
            base = ord("A") if ch.isupper() else ord("a")
            out.append(chr((ord(ch) - base + shift) % 26 + base))
        else:
            out.append(ch)
    return "".join(out)''', "Shifts ASCII letters by `shift` positions."),
        (r"\bbase64\b", "base64_tool", '''import base64

def encode_b64(text):
    return base64.b64encode(text.encode("utf-8")).decode("ascii")

def decode_b64(token):
    return base64.b64decode(token.encode("ascii")).decode("utf-8")''', "UTF-8 safe Base64 encode/decode helpers."),
        (r"\bduplicate finder\b|\bfind duplicates\b", "duplicate_finder", '''import hashlib
from pathlib import Path

def find_duplicates(folder):
    seen, dupes = {}, []
    for p in Path(folder).rglob("*"):
        if p.is_file():
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            (dupes.append((seen[h], p)) if h in seen else seen.setdefault(h, p))
    return dupes''', "Finds duplicate files by SHA-256 content hash."),
        (r"\bfolder organizer\b|\borganize folder\b", "folder_organizer", '''from pathlib import Path
import shutil

def organize(folder):
    root = Path(folder)
    for p in list(root.iterdir()):
        if p.is_file():
            dest = root / (p.suffix.lstrip(".").lower() or "other")
            dest.mkdir(exist_ok=True)
            shutil.move(str(p), str(dest / p.name))''', "Moves files into subfolders named after their extensions."),
        (r"\blog parser\b|\bparse logs?\b", "log_parser", '''from collections import Counter

def summarize_logs(lines):
    counts = Counter()
    for line in lines:
        for level in ("ERROR", "WARNING", "INFO", "DEBUG"):
            if level in line:
                counts[level] += 1
                break
    return dict(counts)''', "Counts log entries by severity level."),
        (r"\bgrade average\b|\baverage grade\b", "grade_average", '''def grade_average(scores):
    if not scores:
        return 0.0
    return round(sum(scores) / len(scores), 2)''', "Returns the rounded mean of a list of numeric scores."),
        (r"\broman numeral\b|\broman\b", "roman_numerals", '''def int_to_roman(n):
    table = [(1000,"M"),(900,"CM"),(500,"D"),(400,"CD"),(100,"C"),(90,"XC"),
             (50,"L"),(40,"XL"),(10,"X"),(9,"IX"),(5,"V"),(4,"IV"),(1,"I")]
    out = []
    for val, sym in table:
        while n >= val:
            out.append(sym); n -= val
    return "".join(out)''', "Converts a positive integer to a Roman numeral."),
        (r"\banagram\b", "anagram_checker", '''def is_anagram(a, b):
    clean = lambda s: sorted(c for c in s.lower() if c.isalnum())
    return clean(a) == clean(b)''', "Checks whether two strings contain the same letters/digits."),
        (r"\bflatten\b", "flatten_list", '''def flatten(nested):
    out = []
    for item in nested:
        if isinstance(item, list):
            out.extend(flatten(item))
        else:
            out.append(item)
    return out''', "Recursively flattens a nested Python list."),
        (r"\btrie\b", "Trie", '''class Trie:
    def __init__(self):
        self.root = {}

    def insert(self, word):
        node = self.root
        for ch in word:
            node = node.setdefault(ch, {})
        node["$"] = True

    def starts_with(self, prefix):
        node = self.root
        for ch in prefix:
            if ch not in node:
                return False
            node = node[ch]
        return True''', "Prefix tree supporting O(len) insert and prefix search."),
        (r"\bmatrix transpose\b|\btranspose\b", "matrix_transpose", '''def transpose(matrix):
    return [list(row) for row in zip(*matrix)]''', "Transposes a 2D list of rows into columns."),
        (r"\bbalanced (?:parenthes|bracket)|\bparenthes\w* checker", "is_balanced", '''def is_balanced(text):
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    for ch in text:
        if ch in pairs.values():
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack.pop() != pairs[ch]:
                return False
    return not stack''', "Checks balanced `()`, `[]`, and `{}` delimiters using a stack."),
        (r"\bfibonacci\b", "fibonacci", '''def fibonacci(n):
    a, b = 0, 1
    out = []
    for _ in range(max(0, int(n))):
        out.append(a)
        a, b = b, a + b
    return out''', "Generates the first `n` Fibonacci numbers iteratively."),
        (r"\bcsv\b.*\baggregat|\baggregat\w*.*\bcsv\b", "aggregate_csv_column", '''import csv
from collections import defaultdict

def aggregate_csv_column(path, group_col, value_col):
    totals = defaultdict(float)
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            totals[row[group_col]] += float(row[value_col])
    return dict(totals)''', "Sums a numeric CSV column grouped by another column name."),
        (r"\bmarkdown to html\b|\bmd to html\b", "markdown_to_html", '''import html
import re

def markdown_to_html(text):
    lines = []
    for raw in text.splitlines():
        esc = html.escape(raw)
        if esc.startswith("### "):
            lines.append(f"<h3>{esc[4:]}</h3>")
        elif esc.startswith("## "):
            lines.append(f"<h2>{esc[3:]}</h2>")
        elif esc.startswith("# "):
            lines.append(f"<h1>{esc[2:]}</h1>")
        else:
            esc = re.sub(r"\\*\\*(.+?)\\*\\*", r"<strong>\\1</strong>", esc)
            lines.append(f"<p>{esc}</p>" if esc.strip() else "")
    return "\\n".join(line for line in lines if line)''', "Converts basic Markdown headings and bold text to HTML safely."),
        (r"\bmemoiz|\blru cache\b", "memoize", '''from functools import lru_cache

@lru_cache(maxsize=128)
def cached_compute(x):
    return x * x''', "Caches recent function results with `functools.lru_cache`."),
        (r"\bchunk\b|\bbatch\b", "chunk_list", '''def chunk(items, size):
    if size <= 0:
        raise ValueError("size must be positive")
    return [items[i:i + size] for i in range(0, len(items), size)]''', "Splits a sequence into fixed-size chunks."),
        (r"\bage calculator\b", "calculate_age", '''from datetime import date

def calculate_age(birth_year, birth_month, birth_day, today=None):
    ref = today or date.today()
    years = ref.year - birth_year
    if (ref.month, ref.day) < (birth_month, birth_day):
        years -= 1
    return years''', "Calculates exact age in full years from a birth date."),
        (r"\bpassword generator\b|\brandom password\b", "generate_password", '''import secrets
import string

def generate_password(length=16):
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_"
    return "".join(secrets.choice(alphabet) for _ in range(max(8, int(length))))''', "Generates a cryptographically random password using `secrets`."),
        (r"\blongest common prefix\b", "longest_common_prefix", '''def longest_common_prefix(words):
    if not words:
        return ""
    prefix = words[0]
    for word in words[1:]:
        while not word.startswith(prefix):
            prefix = prefix[:-1]
            if not prefix:
                return ""
    return prefix''', "Finds the longest shared prefix across a list of strings."),
        (r"\bword frequency\b", "word_frequency", '''from collections import Counter
import re

def word_frequency(text):
    return dict(Counter(re.findall(r"[a-zA-Z0-9']+", text.lower())))''', "Counts case-insensitive word occurrences using `Counter`."),
        (r"\bcsv parser\b|\bparse csv\b", "parse_csv", '''import csv
import io

def parse_csv(text):
    return list(csv.DictReader(io.StringIO(text)))''', "Parses CSV text into a list of dictionaries using `csv.DictReader`."),
        (r"\brate limiter\b", "RateLimiter", '''import time

class RateLimiter:
    def __init__(self, max_calls, window_s=60.0):
        self.max_calls = max_calls
        self.window_s = window_s
        self.calls = []

    def allow(self):
        now = time.monotonic()
        self.calls = [t for t in self.calls if now - t < self.window_s]
        if len(self.calls) >= self.max_calls:
            return False
        self.calls.append(now)
        return True''', "Sliding-window rate limiter using `time.monotonic()`."),
        (r"\bretry\b", "retry", '''import time

def retry(fn, attempts=3, delay=0.25):
    for i in range(attempts):
        try:
            return fn()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(delay)''', "Retries a callable with a short fixed delay between attempts."),
        (r"\burl validator\b|\bvalid url\b", "is_valid_url", '''from urllib.parse import urlparse

def is_valid_url(value):
    parsed = urlparse(value.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)''', "Validates basic `http`/`https` URLs using `urllib.parse`."),
    ]
    js_map = [
        (r"\bdebounce\b", "debounce", '''function debounce(fn, delay = 300) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}''', "Delays invoking `fn` until `delay` ms after the last call."),
        (r"\bthrottle\b", "throttle", '''function throttle(fn, interval = 250) {
  let last = 0;
  return (...args) => {
    const now = Date.now();
    if (now - last >= interval) {
      last = now;
      return fn(...args);
    }
  };
}''', "Runs `fn` at most once per `interval` ms."),
        (r"\bdeep clone\b|\bclone\b", "deepClone", '''function deepClone(value) {
  return typeof structuredClone === "function"
    ? structuredClone(value)
    : JSON.parse(JSON.stringify(value));
}''', "Uses `structuredClone` when available, with a JSON fallback."),
        (r"\bshuffle\b", "shuffleArray", '''function shuffle(items) {
  const arr = [...items];
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}''', "Fisher–Yates unbiased copy shuffle."),
        (r"\bsum of array\b|\bsum array\b", "sumArray", '''const sumArray = (nums) => nums.reduce((acc, n) => acc + n, 0);''', "Sums numeric elements in an array."),
        (r"\bfetch json\b", "fetchJson", '''async function fetchJson(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}''', "Fetches JSON and throws on non-2xx responses."),
        (r"\blocalstorage\b", "storageWrapper", '''const storage = {
  get: (key, fallback = null) => {
    try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
  },
  set: (key, val) => localStorage.setItem(key, JSON.stringify(val)),
  remove: (key) => localStorage.removeItem(key),
};''', "Safe JSON wrapper around `localStorage`."),
        (r"\bevent emitter\b", "EventEmitter", '''class EventEmitter {
  constructor() { this.events = new Map(); }
  on(event, fn) {
    const list = this.events.get(event) || [];
    this.events.set(event, [...list, fn]);
  }
  emit(event, ...args) {
    for (const fn of this.events.get(event) || []) fn(...args);
  }
}''', "Minimal publish/subscribe event emitter."),
        (r"\bcountdown\b|\btimer\b", "countdownTimer", '''function startCountdown(seconds, onTick, onDone) {
  let left = seconds;
  const id = setInterval(() => {
    onTick(left--);
    if (left < 0) { clearInterval(id); onDone?.(); }
  }, 1000);
  return () => clearInterval(id);
}''', "Cancellable 1-second countdown timer."),
        (r"\brandom hex\b|\bhex color\b", "randomHexColor", '''const randomHexColor = () => "#" + Math.floor(Math.random() * 0xffffff).toString(16).padStart(6, "0");''', "Generates a random 6-digit hex color."),
        (r"\bcapitalize\b", "capitalizeWords", '''const capitalizeWords = (str) => str.replace(/\\b\\w/g, (c) => c.toUpperCase());''', "Capitalizes the first letter of each word."),
        (r"\bflatten\b", "flattenArray", '''const flatten = (arr) => arr.flat(Infinity);''', "Recursively flattens a nested array."),
        (r"\bunique\b", "uniqueItems", '''const unique = (arr) => [...new Set(arr)];''', "Deduplicates an array while preserving order."),
        (r"\bgroup by\b", "groupByKey", '''function groupBy(items, key) {
  return items.reduce((acc, item) => {
    const k = item[key];
    (acc[k] ||= []).push(item);
    return acc;
  }, {});
}''', "Groups objects by a property name."),
        (r"\bemail regex\b|\bemail\b", "isValidEmail", '''const isValidEmail = (email) => /^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(email);''', "Lightweight email format test."),
        (r"\bretry\b", "retryAsync", '''async function retryAsync(fn, retries = 3, delay = 200) {
  for (let i = 0; i <= retries; i++) {
    try { return await fn(); } catch (err) {
      if (i === retries) throw err;
      await new Promise((r) => setTimeout(r, delay * (i + 1)));
    }
  }
}''', "Retries an async function with linear backoff."),
        (r"\bcompose\b", "compose", '''const compose = (...fns) => (x) => fns.reduceRight((acc, fn) => fn(acc), x);''', "Composes functions from right to left."),
        (r"\basync reduce\b|\bsequential.*reduce\b", "asyncReduce", '''async function asyncReduce(items, fn, initial) {
  let acc = initial;
  for (let i = 0; i < items.length; i++) {
    acc = await fn(acc, items[i], i);
  }
  return acc;
}''', "Sequentially awaits an async reducer across items."),
        (r"\bfizzbuzz\b", "fizzBuzz", '''function fizzBuzz(n = 100) {
  return Array.from({ length: n }, (_, i) => {
    const x = i + 1;
    return x % 15 === 0 ? "FizzBuzz" : x % 3 === 0 ? "Fizz" : x % 5 === 0 ? "Buzz" : String(x);
  });
}''', "Returns FizzBuzz values from 1 to n."),
        (r"\barray difference\b|\bdifference\b", "arrayDifference", '''function arrayDifference(a, b) {
  const excluded = new Set(b);
  return a.filter(item => !excluded.has(item));
}''', "Returns items in `a` that do not appear in `b` using a `Set`."),
        (r"\bcurry\b", "curry", '''function curry(fn) {
  return function curried(...args) {
    return args.length >= fn.length
      ? fn(...args)
      : (...more) => curried(...args, ...more);
  };
}''', "Converts a fixed-arity function into a curried form."),
        (r"\bsleep\b|\bdelay\b", "sleep", '''function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}''', "Returns a Promise that resolves after `ms` milliseconds."),
        (r"\bstate store\b|\bmini store\b", "createStore", '''function createStore(initial) {
  let state = initial;
  const listeners = new Set();
  return {
    get: () => state,
    set: next => { state = next; listeners.forEach(fn => fn(state)); },
    subscribe: fn => { listeners.add(fn); return () => listeners.delete(fn); },
  };
}''', "Tiny observable state store with `get`, `set`, and `subscribe`."),
        (r"\bmemoiz", "memoize", '''function memoize(fn) {
  const cache = new Map();
  return (...args) => {
    const key = JSON.stringify(args);
    if (!cache.has(key)) cache.set(key, fn(...args));
    return cache.get(key);
  };
}''', "Caches function calls by serialized arguments in a `Map`."),
        (r"\bchunk\b|\bbatch\b", "chunk", '''function chunk(items, size) {
  if (size <= 0) throw new RangeError("size must be positive");
  const out = [];
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size));
  return out;
}''', "Splits an array into fixed-size chunks."),
        (r"\bpub[ -]?sub\b|\bevent bus\b", "createPubSub", '''function createPubSub() {
  const topics = new Map();
  return {
    subscribe(topic, handler) {
      if (!topics.has(topic)) topics.set(topic, new Set());
      topics.get(topic).add(handler);
      return () => topics.get(topic)?.delete(handler);
    },
    publish(topic, payload) {
      topics.get(topic)?.forEach(handler => handler(payload));
    },
  };
}''', "Lightweight publish/subscribe event bus backed by `Map` and `Set`."),
        (r"\bquery string\b|\burl params?\b", "parseQuery", '''function parseQuery(qs) {
  return Object.fromEntries(new URLSearchParams(qs));
}''', "Parses a URL query string into a plain key-value object."),
        (r"\blocal ?storage\b", "localStore", '''const localStore = {
  get: (key, fallback = null) => {
    try { const v = localStorage.getItem(key); return v === null ? fallback : JSON.parse(v); }
    catch { return fallback; }
  },
  set: (key, value) => { localStorage.setItem(key, JSON.stringify(value)); },
  remove: key => { localStorage.removeItem(key); },
};''', "JSON-safe `localStorage` wrapper with fallback support."),
        (r"\bsession ?storage\b", "sessionStore", '''const sessionStore = {
  get: (key, fallback = null) => {
    try { const v = sessionStorage.getItem(key); return v === null ? fallback : JSON.parse(v); }
    catch { return fallback; }
  },
  set: (key, value) => { sessionStorage.setItem(key, JSON.stringify(value)); },
  remove: key => { sessionStorage.removeItem(key); },
};''', "JSON-safe `sessionStorage` wrapper with fallback support."),
        (r"\bclipboard\b", "copyToClipboard", '''async function copyToClipboard(text) {
  if (!navigator.clipboard?.writeText) throw new Error("Clipboard API unavailable");
  await navigator.clipboard.writeText(text);
}''', "Copies text to the clipboard using the async Clipboard API."),
        (r"\bcsv parser\b|\bparse csv\b", "parseCsv", '''function parseCsv(text) {
  const [header, ...rows] = text.trim().split(/\\r?\\n/).map(line => line.split(","));
  return rows.map(r => Object.fromEntries(header.map((h, i) => [h.trim(), (r[i] ?? "").trim()])));
}''', "Simple CSV-to-object-array parser for non-quoted fields."),
        (r"\bretry\b", "retry", '''async function retry(fn, attempts = 3, delayMs = 250) {
  for (let i = 0; i < attempts; i++) {
    try { return await fn(); }
    catch (err) {
      if (i === attempts - 1) throw err;
      await new Promise(r => setTimeout(r, delayMs));
    }
  }
}''', "Retries an async function up to `attempts` times."),
        (r"\bformat date\b", "formatDate", '''function formatDate(date = new Date(), locale = "en-US") {
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium" }).format(date);
}''', "Formats a Date with `Intl.DateTimeFormat`."),
    ]
    table = py_map if lang == "python" else js_map
    for pat, name, code, detail in table:
        if re.search(pat, q):
            if lang == "python":
                ast.parse(code)
                turn.event("verify", "Parsed Python source without executing it")
            else:
                turn.event("compile", "Prepared a JavaScript utility")
            state["program"] = {"op": name, "lang": lang, "name": name, "units": None}
            block = f"```{lang}\n{code}\n```"
            return Answer(block + "\n\n" + detail, "how_to_code", 0.91, (detail,), block)
    return None


def generate(raw, q, prior, state, turn):
    former = prior.get("program")
    if former and re.fullmatch(
        r"(?:(?:now|actually|rewrite|show|give|use|switch|convert|do|it|that|me|the|same|thing|in|to|with|for) )*(?:python|js|javascript|py|code)(?: instead| too| again)?",
        q,
    ):
        return emit({**former, "lang": language(q, former["lang"])}, state, turn)
    if not re.search(
        r"\b(?:code|python|py|javascript|js|function|algorithm|program|script|implement|converter|class|dataclass|state machine|pipeline|manager|store)\b",
        q,
    ):
        return
    if re.match(
        r"^(?:what|does|why|explain|where|when|who|compare|should|is |help me understand|teach me)",
        q,
    ):
        return
    if not re.search(
        r"\b(?:give|make|write|implement|build|create|generate|show|function|code|script|program|napis)\b",
        q,
    ):
        return
    lang = language(q)
    if not lang:
        from .systems_code import generate_systems

        return generate_systems(raw, q, state, turn)
    if re.search(r"\bin c\b|\bc (?:program|code|function|script|example|snippet|starter)\b", q):
        from .systems_code import generate_systems

        if sys_ans := generate_systems(raw, q, state, turn):
            return sys_ans
    if re.search(r"\b(?:file|txt)\b", q):
        if ft := (file_task(q, state, turn) if lang == "python" else None):
            return ft
    pair = unit_pair(q)
    op = (
        "convert"
        if pair
        else next((p[1] for p in PROGRAMS if re.search(p[0], q)), None)
    )
    if re.search(r"\bage calculator\b", q):
        op = None
    if not op:
        if extra := extra_program(q, lang, state, turn):
            return extra
        from .code_synth import synthesize_answer

        return synthesize_answer(raw, q, lang, state, turn)
    if re.search(
        r"\b(?:not|no|don't|do not|without|instead of|use recursion|recursively|recursive|first [0-9]+|all primes|series|sequence|diameter|output only the result)\b",
        q,
    ):
        return
    if op == "convert" and re.search(
        r"\b(?:api|web|storage|interface|plot|diagram)\b", q
    ):
        return
    try:
        name = identifier(raw, op)
        return emit({"op": op, "lang": lang, "name": name, "units": pair}, state, turn)
    except ValueError as exc:
        return Answer(str(exc), "clarify", 0.25)
