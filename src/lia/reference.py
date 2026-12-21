"""Small on-demand pages of exact, sourced templates beside the BM25 packs.

One .lia file per book. Each contains sorted zlib-compressed JSON pages,
a sparse JSON directory and its four-byte little-endian length. Read-only,
no database build, mmap, deserialization hooks or persisted query log.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import zlib

from .language import normalize


@dataclass(frozen=True)
class Record:
    id: str
    key: str
    intent: str
    domain: str
    text: str
    tag: object
    source: str

    def template(self):
        from .templates import Template

        return Template(
            id=self.id,
            domain=self.domain,
            intent=self.intent,
            text=self.text,
            purpose=f"{self.intent} {self.key}",
            source=self.source,
            keywords=list(dict.fromkeys([self.key, self.intent, *self.key.split()])),
        )


@lru_cache(maxsize=12)
def directory(file: Path, stamp: int, size: int, digest: str, count: int):
    with file.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(128 * 1024), b""):
            h.update(chunk)
        if f.tell() != size or h.hexdigest() != digest:
            raise ValueError(f"Damaged reference book {file.name}")
        f.seek(-4, 2)
        n = int.from_bytes(f.read(4), "little")
        if not 0 < n < min(size - 4, 2**21):
            raise ValueError("Invalid reference directory")
        f.seek(-n - 4, 2)
        pages = json.loads(f.read(n))
    keys = []
    position = rows = 0
    for start, offset, length, amount in pages:
        if (
            offset != position
            or length <= 0
            or amount <= 0
            or (keys and keys[-1] >= start)
        ):
            raise ValueError("Invalid reference page")
        keys.append(start)
        position += length
        rows += amount
    if position != size - n - 4 or rows != count:
        raise ValueError("Reference counts do not match")
    return keys, pages


@lru_cache(maxsize=8)
def _load(file, stamp, offset, length):
    with file.open("rb") as f:
        f.seek(offset)
        decoder = zlib.decompressobj()
        data = decoder.decompress(f.read(length), 2**20)
    if not decoder.eof:
        raise ValueError("Unreadable reference page")
    return json.loads(data)


class Book:
    def __init__(self, path, name, info):
        self.name = name
        self.file = path / (name + ".lia")
        self.info = info
        self.stamp = self.file.stat().st_mtime_ns
        if (
            sum(info["intents"].values()) != info["total"]
            or sum(info["domains"].values()) != info["total"]
        ):
            raise ValueError("Inconsistent reference manifest")
        self.keys, self.pages = directory(
            self.file, self.stamp, info["size"], info["sha256"], info["total"]
        )

    def rows(self, page):
        _, offset, length, expected = self.pages[page]
        data = _load(self.file, self.stamp, offset, length)
        if len(data) != expected:
            raise ValueError("Inconsistent page count")
        return data

    def record(self, page, i, row):
        key, intent, domain, text, tag = row
        return Record(
            f"ref:{self.name}:{page}:{i}",
            key,
            intent,
            domain,
            text,
            tag,
            self.info["source"],
        )

    def lookup(self, term, intent=None):
        page = bisect_right(self.keys, term) - 1
        if page < 0:
            return
        for i, row in enumerate(self.rows(page)):
            if row[0] > term:
                break
            if row[0] == term and (not intent or row[1] == intent):
                yield self.record(page, i, row)


class Library:
    """Exact subject lookup keeps word senses out of casual conversation."""

    def __init__(self, path):
        self.books = {}
        self.intents = {}
        self.domains = {}
        self.total = 0
        self.errors = []
        path = Path(path)
        if not (path / "manifest.json").is_file():
            return
        try:
            manifest = json.loads((path / "manifest.json").read_bytes())
            for name in ("words", "sound", "places", "names"):
                try:
                    book = Book(path, name, manifest[name])
                except (KeyError, OSError, TypeError, ValueError) as e:
                    self.errors.append(f"{name}: {e}")
                    continue
                self.books[name] = book
                self.total += book.info["total"]
                for key, count in book.info["intents"].items():
                    self.intents[key] = self.intents.get(key, 0) + count
                for key, count in book.info["domains"].items():
                    self.domains[key] = self.domains.get(key, 0) + count
        except (ValueError, OSError) as exc:
            self.errors.append(str(exc))

    def get(self, identifier):
        try:
            prefix, name, page, row = identifier.split(":")
            book = self.books.get(name)
            if (
                prefix != "ref"
                or not book
                or not page.isdecimal()
                or not row.isdecimal()
            ):
                return
            p, i = int(page), int(row)
            result = book.record(p, i, book.rows(p)[i])
            if result.id == identifier:
                return result
        except (IndexError, ValueError, TypeError):
            return

    def lookup(self, term, intent=None, *, book=None):
        term = normalize(term)
        for key, b in self.books.items():
            if book and key != book:
                continue
            if intent and intent not in b.info["intents"]:
                continue
            yield from b.lookup(term, intent)

    def by_intent(self, intent, limit):
        if limit <= 0:
            return
        for b in self.books.values():
            if intent not in b.info["first"]:
                continue
            for page in range(b.info["first"][intent], len(b.pages)):
                for i, row in enumerate(b.rows(page)):
                    if row[1] == intent:
                        yield b.record(page, i, row)
                        limit -= 1
                        if limit <= 0:
                            return

    def search(self, term, intent, domain, limit):
        if limit <= 0 or len(term) > 150:
            return []
        subject = normalize(term).strip(" .?!")
        first, _, rest = subject.partition(" ")
        if first in self.intents and rest and not intent:
            intent = first
            subject = rest
        if intent and intent not in self.intents:
            return []
        results = []
        for r in self.lookup(subject, intent):
            if not domain or domain == r.domain:
                results.append(r.template())
                if len(results) >= limit:
                    break
        return results
