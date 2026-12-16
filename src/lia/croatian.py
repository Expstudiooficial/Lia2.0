"""Run 18 staging Croatian (hr) helpers for LIA 2.0 (stdlib only).

Standalone, designed to integrate later:
- ``croatian_number_value`` / ``replace_croatian_number_words`` mirror the
  existing ``romanian_number_value`` / ``replace_romanian_number_words``
  pattern in ``lia.language`` (registry: "Croatian number-word parser",
  "Croatian number decomposition").
- ``HR_MARKERS`` / ``croatian_marker_score`` feed language detection
  (markers chosen to discriminate Croatian from Serbian/Slovak/Czech:
  što/tko/gdje/vrijeme/tisuću/tjedan/kruh/vlak vs Serbian šta/ko/gde/
  vreme/hiljada/nedelja/hleb/voz).
- ``EN_CONCEPTS_HR`` / ``HR_EN_TRANSLATIONS`` / ``hr_name`` mirror
  ``lia.engine.ro_name`` (registry: "Croatian concept mapping").

Diacritic-less spellings (cetiri, sest, tisucu) are accepted throughout,
matching LIA's typo/no-diacritics understanding priority.
"""
from __future__ import annotations

import re
import unicodedata

__all__ = [
    "croatian_number_value", "replace_croatian_number_words",
    "HR_MARKERS", "croatian_marker_score",
    "EN_CONCEPTS_HR", "HR_EN_TRANSLATIONS", "HR_DISPLAY", "hr_name",
]


def _fold(word: str) -> str:
    """Lowercase + strip diacritics (čćžšđ -> cczsd) for lookup."""
    decomposed = unicodedata.normalize("NFKD", word.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


# --- number words ---------------------------------------------------------
_ONES = {
    "nula": 0, "jedan": 1, "jedna": 1, "jedno": 1, "dva": 2, "dvije": 2,
    "tri": 3, "cetiri": 4, "pet": 5, "sest": 6, "sedam": 7, "osam": 8,
    "devet": 9, "deset": 10, "jedanaest": 11, "dvanaest": 12,
    "trinaest": 13, "cetrnaest": 14, "petnaest": 15, "sesnaest": 16,
    "sedamnaest": 17, "osamnaest": 18, "devetnaest": 19,
}
_TENS = {
    "dvadeset": 20, "trideset": 30, "cetrdeset": 40, "pedeset": 50,
    "sezdeset": 60, "sedamdeset": 70, "osamdeset": 80, "devedeset": 90,
}
_HUNDREDS = {
    "sto": 100, "stotinu": 100, "dvjesto": 200, "dvesta": 200,
    "tristo": 300, "cetiristo": 400, "petsto": 500, "seststo": 600,
    "sedamsto": 700, "osamsto": 800, "devetsto": 900,
}
_SCALES = {
    "tisuca": 1_000, "tisuce": 1_000, "tisucu": 1_000,
    "milijun": 1_000_000, "milijuna": 1_000_000,
    "milijarda": 1_000_000_000, "milijarde": 1_000_000_000,
}
_NUMBER_WORDS = set(_ONES) | set(_TENS) | set(_HUNDREDS) | set(_SCALES)


def croatian_number_value(phrase: str) -> int | None:
    """Value of a Croatian number phrase, or None if not (fully) a number.

    Examples: "dvadeset jedan" -> 21, "sto dvadeset tri" -> 123,
    "tisuću" -> 1000, "dvije tisuće petsto" -> 2500,
    "tri milijuna" -> 3000000. Gendered ones (jedna/dvije) accepted.
    A bare scale word means one of it ("tisuću" = 1000), but a scale
    after a smaller-or-equal scale is rejected ("tisuću tisuća" -> None).
    """
    tokens = [_fold(t) for t in phrase.strip().split()]
    if not tokens or any(t not in _NUMBER_WORDS for t in tokens):
        return None
    if tokens == ["nula"]:
        return 0
    if "nula" in tokens:
        return None
    total, current, last_scale, last_teen = 0, 0, None, False
    for tok in tokens:
        if tok in _SCALES:
            scale = _SCALES[tok]
            if last_scale is not None and scale >= last_scale:
                return None
            total += (current or 1) * scale
            current, last_scale, last_teen = 0, scale, False
        elif tok in _HUNDREDS:
            if current >= 100:
                return None
            current += _HUNDREDS[tok]
        elif tok in _TENS:
            if current % 100 >= 20:
                return None
            current += _TENS[tok]
        else:  # ones / teens
            if last_teen:
                return None
            if _ONES[tok] >= 10 and current % 100:
                return None
            if _ONES[tok] < 10 and current % 10:
                return None
            current += _ONES[tok]
            last_teen = _ONES[tok] >= 10
    return total + current


def replace_croatian_number_words(text: str) -> str:
    """Replace Croatian number-word phrases in text with digits.

    "imam dvadeset jedan pas" -> "imam 21 pas". Longest valid phrase
    wins; non-number words are left untouched. Single ambiguous words
    that are also common non-numbers are not in the tables, so plain
    sentences pass through unchanged.
    """
    tokens = text.split()
    out, i = [], 0
    while i < len(tokens):
        best_len, best_val = 0, None
        for j in range(i + 1, min(len(tokens), i + 8) + 1):
            chunk = [re.sub(r"[^\wčćžšđČĆŽŠĐ-]", "", t) for t in tokens[i:j]]
            if any(not c for c in chunk):
                break
            val = croatian_number_value(" ".join(chunk))
            if val is not None:
                best_len, best_val = j - i, val
        if best_len:
            # preserve trailing punctuation of the last consumed token
            tail = re.search(r"[^\wčćžšđČĆŽŠĐ-]+$",
                             tokens[i + best_len - 1])
            out.append(str(best_val) + (tail.group() if tail else ""))
            i += best_len
        else:
            out.append(tokens[i])
            i += 1
    return " ".join(out)


# --- detection markers ----------------------------------------------------
# Folded (diacritic-less) distinctive Croatian words/phrases. Weighted:
# 2 = strongly Croatian (vs Serbian/Bosnian/Slovak/Czech), 1 = supportive.
HR_MARKERS = {
    "sto": 1, "zasto": 1, "gdje": 2, "tko": 2, "kako si": 1,
    "hvala": 1, "molim": 1, "zelim": 1, "trebam": 1, "mozes": 1,
    "reci mi": 1, "objasni": 1, "napisi": 1, "dobar dan": 1,
    "lijepo": 2, "vrijeme": 2, "mlijeko": 2, "tisucu": 2, "tjedan": 2,
    "kruh": 2, "vlak": 2, "zrakoplov": 2, "sijecanj": 2, "veljaca": 2,
    "ozujak": 2, "travanj": 2, "svibanj": 2, "lipanj": 2, "srpanj": 2,
    "kolovoz": 2, "rujan": 2, "listopad": 2, "studeni": 2,
    "prosinac": 2, "hrvatski": 2, "hrvatska": 2, "covjek": 1,
    "dijete": 2, "rijeka": 1, "more": 1, "sunce": 1, "knjiga": 1,
    "skola": 1, "ucenje": 1, "pitanje": 1, "odgovor": 1, "sada": 1,
    "danas": 1, "sutra": 1, "jucer": 2, "uvijek": 2, "nikada": 1,
    "takoder": 2, "medutim": 2, "zapravo": 1, "naravno": 1,
    "bok": 1, "pozdrav": 1, "vidimo se": 1, "sretno": 1,
    "koliko": 2, "dvadeset": 2, "jedan": 1, "plus": 0, "glavni": 2, "grad": 1, "sto je": 2, "tko si": 2,
    "koji je": 1, "francuske": 1, "hrvatske": 2, "zagreb": 1,
}


def croatian_marker_score(text: str) -> int:
    """Weighted count of Croatian markers in ``text`` (folded matching,
    whole words/phrases). 0 = no Croatian signal."""
    folded = " " + re.sub(r"[^\w\s]", " ", _fold(text)) + " "
    folded = re.sub(r"\s+", " ", folded)
    return sum(w for marker, w in HR_MARKERS.items()
               if f" {marker} " in folded)


# --- concept mapping sample ------------------------------------------------
EN_CONCEPTS_HR = {
    "dog": "pas", "cat": "mačka", "horse": "konj", "cow": "krava",
    "sheep": "ovca", "goat": "koza", "pig": "svinja", "rabbit": "zec",
    "bear": "medvjed", "lion": "lav", "tiger": "tigar",
    "elephant": "slon", "monkey": "majmun", "bird": "ptica",
    "fish": "riba", "shark": "morski pas", "frog": "žaba",
    "snake": "zmija", "butterfly": "leptir", "bee": "pčela",
    "ant": "mrav", "spider": "pauk", "penguin": "pingvin",
    "owl": "sova", "eagle": "orao", "duck": "patka", "chicken": "kokoš",
    "tree": "stablo", "flower": "cvijet", "sun": "sunce",
    "moon": "mjesec", "star": "zvijezda", "water": "voda",
    "fire": "vatra", "earth": "zemlja", "sea": "more",
    "river": "rijeka", "mountain": "planina", "forest": "šuma",
    "house": "kuća", "book": "knjiga", "school": "škola",
    "computer": "računalo", "phone": "telefon", "car": "auto",
    "train": "vlak", "airplane": "zrakoplov", "bread": "kruh",
    "milk": "mlijeko", "apple": "jabuka", "friend": "prijatelj",
    "child": "dijete", "man": "čovjek", "woman": "žena",
    "time": "vrijeme", "day": "dan", "night": "noć", "week": "tjedan",
    "year": "godina", "love": "ljubav", "music": "glazba",
    "language": "jezik", "question": "pitanje", "answer": "odgovor",
}
HR_EN_TRANSLATIONS = {_fold(hr): en for en, hr in EN_CONCEPTS_HR.items()}
HR_DISPLAY = {en: hr for en, hr in EN_CONCEPTS_HR.items()}


def hr_name(term: str) -> str:
    """Croatian display name for an English concept key (mirrors ro_name);
    unknown terms fall back to the term with underscores spaced."""
    return HR_DISPLAY.get(term, term.replace("_", " "))
