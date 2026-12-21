"""Reproduce LIA's indexed, read-only reference packs. See docs/REFERENCE.md.

Build-time dependencies only. No network calls, executable records, pickle
or expansion of synonyms into hypothetical combinations.
"""

from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from lia.language import normalize

INPUTS = {
    "wordnet.zip": "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59",
    "cmudict-1.1.3-py3-none-any.whl": "e4d421341bf9fa774bcded8e7d6c5d73a1bf8f88edbe129207713850abac4995",
    "geonamescache-3.0.2-py3-none-any.whl": "b830e8942f2d58c7e68782dcf4dff2ffe8c4104a35ee881ed1ad4023cefcdba4",
    "babel-2.17.0-py3-none-any.whl": "4d0b53093fdfb4b21c92b5213dba5a1b23885afa8383709427046b21c366e5f2",
}
SOURCES = {
    "words": "Princeton WordNet 3.0",
    "sound": "Carnegie Mellon Pronouncing Dictionary, cmudict 1.1.3",
    "places": "GeoNames via geonamescache 3.0.2 (snapshot)",
    "names": "Unicode CLDR via Babel 2.17.0",
}


def json_bytes(data):
    return json.dumps(
        data, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def save(book, rows, out):
    """Write compressed pages grouped by lookup key. Never split a key."""
    file = out / (book + ".lia")
    counts = Counter()
    domains = Counter()
    offsets = []
    first = {}
    seen = set()
    rejected = 0
    with file.open("wb") as stream:
        page = []

        def flush():
            payload = json_bytes(page)
            assert len(payload) < 2**20
            block = zlib.compress(payload, 7)
            offsets.append([page[0][0], stream.tell(), len(block), len(page)])
            stream.write(block)
            page.clear()

        for key, intent, domain, text, tag in sorted(rows, key=lambda row: row[0]):
            digest = sha256(normalize(text).encode()).digest()
            if digest in seen:
                rejected += 1
                continue
            seen.add(digest)
            assert (
                key and intent and domain and text and not re.search(r"\{\w+\}", text)
            )
            if len(page) >= 192 and page[-1][0] != key:
                flush()
            first.setdefault(intent, len(offsets))
            page.append((key, intent, domain, text, tag))
            counts[intent] += 1
            domains[domain] += 1
        if page:
            flush()
        directory = json_bytes(offsets)
        stream.write(directory)
        stream.write(len(directory).to_bytes(4, "little"))
    print(
        book,
        file.stat().st_size,
        "bytes",
        len(seen),
        "entries",
        rejected,
        "normalized duplicates skipped",
        dict(counts),
        flush=True,
    )
    return dict(
        source=SOURCES[book],
        size=file.stat().st_size,
        sha256=sha256(file.read_bytes()).hexdigest(),
        total=len(seen),
        first=first,
        intents=counts,
        domains=domains,
    )


def lexical(wn):
    lex = {
        r.split()[0]: r.split()[1]
        for r in wn.read("wordnet/lexnames").decode().splitlines()
    }
    pos = {"noun": "n", "verb": "v", "adj": "a", "adv": "r"}
    senses = {}
    # Read the original relation pointers, including their word masks.
    for name, p in pos.items():
        for line in wn.read("wordnet/data." + name).decode().splitlines():
            if line.startswith(" "):
                continue
            bits, gloss = line.split(" | ", 1)
            tokens = bits.split()
            end = 4 + 2 * int(tokens[3], 16)
            words = [
                re.sub(r"\((?:p|a|ip)\)$", "", w.replace("_", " "))
                for w in tokens[4:end:2]
            ]
            edges = [
                tokens[j : j + 4]
                for j in range(end + 1, end + 1 + int(tokens[end]) * 4, 4)
            ]
            senses[p, tokens[0]] = words, edges, gloss.strip(), lex[tokens[1]]
    links = {
        "@": "category",
        "~": "subtype",
        "!": "antonym",
        "+": "related_form",
        "%p": "part",
        "%m": "member",
        "%s": "material",
        "#p": "part_of",
        "#m": "member_of",
        "#s": "substance_of",
        "&": "similar",
        "*": "entailment",
        ">": "cause",
    }
    labels = {
        "category": "Broader term",
        "subtype": "More specific terms",
        "antonym": "Opposite",
        "related_form": "Related forms",
        "part": "Parts",
        "member": "Members",
        "material": "Materials",
        "part_of": "Larger whole",
        "member_of": "Group membership",
        "substance_of": "Used as a substance in",
        "similar": "Similar description",
        "entailment": "Entails",
        "cause": "Causes",
        "synonym": "Synonyms",
    }
    for name, p in pos.items():
        role = {"adj": "adjective", "adv": "adverb"}.get(name, name)
        for line in wn.read("wordnet/index." + name).decode().splitlines():
            if line.startswith(" "):
                continue
            tokens = line.split()
            entry = tokens[0].replace("_", " ")
            key = normalize(entry)
            if (
                len(key) < 2
                or not key[0].isalpha()
                or not re.fullmatch(r"[\w' .-]+", key)
            ):
                continue
            for rank, offset in enumerate(tokens[-int(tokens[2]) :]):
                words, edges, gloss, domain = senses[p, offset]
                source = [j for j, w in enumerate(words) if w.lower() == entry]
                if not source:
                    continue
                term = words[source[0]]
                definition = re.split(r';\s*"', gloss)[0].strip().rstrip(".")
                if not definition:
                    continue
                tag = [role, rank, offset]

                def row(intent, text):
                    return key, intent, domain, text, tag

                yield row("definition", f"{term} ({role}) — {definition}.")
                examples = re.findall(r'"([^"]+)"', gloss)
                for example in examples:
                    if re.search(
                        r"(?<!\w)" + re.escape(entry) + r"(?!\w)", example, re.I
                    ):
                        yield row(
                            "usage", f"Example using {term} ({role}) — “{example}”"
                        )
                        break
                related = defaultdict(list)
                related["synonym"] = [w for w in words if normalize(w) != key]
                for rel, dest, kind, mask in edges:
                    if rel not in links:
                        continue
                    owner = int(mask[:2], 16) - 1
                    if owner >= 0 and owner not in source:
                        continue
                    target = int(mask[2:], 16) - 1
                    word = senses[kind, dest][0][max(0, target)]
                    if normalize(word) != key:
                        related[links[rel]].append(word)
                for intent, items in related.items():
                    unique = list(dict.fromkeys(items))[:8]
                    if not unique:
                        continue
                    verbs = {
                        "part_of": "is a part of",
                        "member_of": "belongs to",
                        "substance_of": "is found in",
                        "cause": "can cause",
                        "entailment": "entails",
                    }
                    if intent in verbs:
                        yield row(
                            intent,
                            f"{term} ({role}) {verbs[intent]} {', '.join(unique)}.",
                        )
                    else:
                        yield row(
                            intent,
                            f"{labels[intent]} for {term} ({role}) — {', '.join(unique)}.",
                        )


def speech(cmu, wn):
    # Avoid presenting strings of proper names as good lyric rhymes. Favor
    # dictionary words with recorded usage and filter sensitive word groups.
    common = {}
    for pos in ("noun", "adj", "verb", "adv"):
        for line in wn.read("wordnet/index." + pos).decode().splitlines():
            if line.startswith(" "):
                continue
            tok = line.split()
            if not re.fullmatch("[a-z]{2,18}", tok[0]):
                continue
            tags = int(tok[-int(tok[2]) - 1])
            if tags > 0:
                common[tok[0]] = max(tags, common.get(tok[0], 0))
    bad = re.compile(
        r"fuck|shit|cunt|bitch|dick|piss|asshole|porn|penis|vagina|rape|sex|breast|nigg|fag|slut|whore|bastard|cock|arse|junkie|bloody|damn|butt|tits|condom|abuse|suicide|killer|kill|murder|nazi|slave|jew|genital|urine|genocide|racial|prostitut|terrorist|dyke|drugs|pimp|negro"
    )
    rhymes = defaultdict(list)
    entries = []
    for line in cmu.read("cmudict/data/cmudict.dict").decode().splitlines():
        spelling, *phones = line.split("#")[0].split()
        word = spelling.split("(")[0]
        if not re.fullmatch("[a-z][a-z'-]+", word):
            continue
        stress = [int(p[-1]) for p in phones if p[-1].isdigit()]
        if not stress:
            continue
        ending = next(
            (
                tuple(phones[j:])
                for j in reversed(range(len(phones)))
                if phones[j].endswith(("1", "2"))
            ),
            None,
        )
        if ending and word in common and not bad.search(word):
            rhymes[ending].append(word)
        entries.append((word, phones, stress, ending))
    for k, values in rhymes.items():
        rhymes[k] = sorted(set(values), key=lambda w: (-common[w], len(w), w))
    for word, phones, stress, ending in entries:

        def row(intent, text, tag=None):
            return word, intent, "speech" if intent != "rhyme" else "lyrics", text, tag

        n = len(stress)
        yield row(
            "pronunciation",
            f"{word} in US English (ARPAbet) — {' '.join(phones)}.",
            phones,
        )
        yield row(
            "syllables",
            f"{word} has {n} syllable{'s' if n!=1 else ''} in this US pronunciation.",
            n,
        )
        if n > 1 and 1 in stress:
            primary = [str(i + 1) for i, s in enumerate(stress) if s == 1]
            yield row(
                "stress",
                f"Primary stress in {word} falls on syllable{'s' if len(primary)>1 else ''} {' and '.join(primary)}.",
                primary,
            )
        if ending and (
            mates := [
                w
                for w in rhymes[ending][:10]
                if w != word and not (len(word) > 3 and w.endswith(word))
            ][:6]
        ):
            yield row(
                "rhyme", f"US rhyme ideas for {word} — {', '.join(mates)}.", mates
            )


def places(db):
    org = json.loads(db.read("geonamescache/data/countries.json"))
    all_places = json.loads(db.read("geonamescache/data/cities1000.json"))
    for entry in sorted(all_places.values(), key=lambda x: -x["population"]):
        city = entry["name"]
        key = normalize(city)
        if len(key) < 2 or entry["countrycode"] not in org:
            continue
        country = org[entry["countrycode"]]["name"]
        lat, lon = entry["latitude"], entry["longitude"]
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        zone = entry["timezone"]
        pop = entry["population"]
        tag = [city, country, entry["countrycode"], lat, lon, entry["geonameid"]]

        def row(intent, text):
            return (
                key,
                intent,
                "places" if intent != "timezone" else "time_zones",
                text,
                tag,
            )

        article = (
            "the "
            if country
            in {
                "United States",
                "United Kingdom",
                "Netherlands",
                "Philippines",
                "United Arab Emirates",
                "Czech Republic",
                "Dominican Republic",
                "Maldives",
                "Bahamas",
                "Republic of the Congo",
                "Democratic Republic of the Congo",
                "Marshall Islands",
                "Solomon Islands",
                "Gambia",
            }
            else ""
        )
        yield row("location", f"{city} is in {article}{country}.")
        yield row(
            "coordinates", f"{city}, {country} — latitude {lat}°, longitude {lon}°."
        )
        if zone:
            yield row("timezone", f"The time zone for {city}, {country} is {zone}.")
        if pop > 0:
            yield row(
                "population",
                f"GeoNames lists {pop:,} people for {city}, {country} in this offline snapshot.",
            )


def names():
    from babel import Locale, localedata
    import babel

    assert babel.__version__ == "2.17.0"
    en = Locale.parse("en")
    for code in sorted(localedata.locale_identifiers()):
        if "_" in code or code == "en" or code not in en.languages:
            continue
        lang = Locale.parse(code)
        language = en.languages[code]
        for table, field in (
            ("languages", "language"),
            ("territories", "region"),
            ("currencies", "currency"),
            ("months", "month"),
            ("days", "weekday"),
        ):

            def data(loc):
                d = getattr(loc, table)
                return d["format"]["wide"] if field in ("month", "weekday") else d

            local = data(lang)
            for k, term in sorted(data(en).items()):
                if k not in local or not term:
                    continue
                value = local[k]
                if not value or value == term or value == k:
                    continue
                if field == "currency" and any(w in term for w in ("(", "[", "–")):
                    continue
                if field == "region" and len(k) != 2:
                    continue
                yield normalize(
                    term
                ), "translation", "language." + field, f"{term} in {language} is “{value}”.", [
                    language,
                    code,
                    value,
                ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, digest in INPUTS.items():
        path = args.inputs / name
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
        paths.append(path)
    wn, cmu, geo, cldr = map(zipfile.ZipFile, paths)
    for dest, archive, source in (
        ("WordNet", wn, "wordnet/LICENSE"),
        ("CMUdict", cmu, "cmudict/data/LICENSE"),
        ("geonamescache", geo, "geonamescache-3.0.2.dist-info/licenses/LICENSE"),
        ("Unicode", cldr, "babel/locale-data/LICENSE.unicode"),
        ("Babel", cldr, "babel-2.17.0.dist-info/LICENSE"),
    ):
        (args.output / (dest + ".txt")).write_text(
            "\n".join(
                line.rstrip() for line in archive.read(source).decode().splitlines()
            ).rstrip()
            + "\n",
            encoding="utf-8",
        )
    (args.output / "GeoNames.txt").write_text(
        "Contains modified data from GeoNames (https://www.geonames.org/), via geonamescache 3.0.2.\nLicensed under Creative Commons Attribution 4.0, https://creativecommons.org/licenses/by/4.0/.\nSelected populated places and reformatted into indexed English location, coordinate, timezone and population templates. Figures are snapshots.\n",
        encoding="utf-8",
    )
    result = {}
    for book, rows in [
        ("words", lexical(wn)),
        ("sound", speech(cmu, wn)),
        ("places", places(geo)),
        ("names", names()),
    ]:
        result[book] = save(book, rows, args.output)
    print("New records", sum(v["total"] for v in result.values()), flush=True)
    (args.output / "manifest.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
