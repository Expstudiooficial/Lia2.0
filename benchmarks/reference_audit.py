"""Audit every concrete record and compare normalized text with installed SQLite packs."""

from collections import Counter
import hashlib
import json
import resource
import time
from lia import LiaEngine
from lia.language import normalize
from lia.reference_queries import ipa


def main():
    start = time.perf_counter()
    engine = LiaEngine(low_memory=True)
    lib = engine.templates.reference
    try:
        assert not lib.errors, lib.errors
        known = {
            bytes.fromhex(r[0])
            for r in engine.templates._db.execute("SELECT content_hash FROM templates")
        }
        print(
            json.dumps({"sqlite_unique": len(known), "total": len(engine.templates)}),
            flush=True,
        )
        for key, book in lib.books.items():
            intents, domains = Counter(), Counter()
            last = ""
            for p in range(len(book.pages)):
                data = book.rows(p)
                assert data[0][0] == book.keys[p] and last < data[0][0]
                for i, row in enumerate(data):
                    rec = book.record(p, i, row)
                    assert (
                        rec.key >= last
                        and rec.text.strip()
                        and rec.intent
                        and rec.domain
                    )
                    last = rec.key
                    if i == 0:
                        assert lib.get(rec.id) == rec
                        assert any(t == rec for t in lib.lookup(rec.key, rec.intent))
                    if rec.intent == "pronunciation":
                        assert ipa(rec.tag)
                    digest = hashlib.sha1(normalize(rec.text).encode()).digest()
                    assert digest not in known, rec
                    known.add(digest)
                    domains[rec.domain] += 1
                    intents[rec.intent] += 1
            assert domains == book.info["domains"] and intents == book.info["intents"]
            print(
                json.dumps(
                    {
                        "book": key,
                        "entries": sum(intents.values()),
                        "pages": len(book.pages),
                        "sha256": book.info["sha256"],
                        "intents": intents,
                        "domains": domains,
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
        counts = engine.templates.stats()
        assert all(
            sum(counts[s].values()) == len(known)
            for s in ("domains", "intents", "languages")
        )
        print(
            json.dumps(
                {
                    "verified_unique_texts": len(known),
                    "elapsed_s": time.perf_counter() - start,
                    "audit_peak_kib": resource.getrusage(
                        resource.RUSAGE_SELF
                    ).ru_maxrss,
                }
            ),
            flush=True,
        )
    finally:
        engine.close()


if __name__ == "__main__":
    main()
