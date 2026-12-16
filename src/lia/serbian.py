"""Run 19 Serbian (sr, Latin ekavian) helpers for LIA 2.0 (stdlib only).

Staging file: to become ``src/lia/serbian.py``. Modeled on
``lia.croatian`` (run 18):
- ``serbian_number_value`` / ``replace_serbian_number_words`` mirror the
  Croatian/Romanian number-word pattern (registry: "Serbian number-word
  parser", "Serbian number decomposition").
- ``SR_MARKERS`` / ``serbian_marker_score`` feed language detection.
  Markers discriminate Serbian ekavian Latin from Croatian/Bosnian
  ijekavian (šta/ko/gde/vreme/mleko/hleb/voz/nedelja/hiljada/dete/lep
  vs što/tko/gdje/vrijeme/mlijeko/kruh/vlak/tjedan/tisuću/dijete/lijep)
  and from Slovak/Czech (shared Slavic words such as hvala/molim/kako
  are only weight 1 and never decide alone; the integration rule in
  integration_notes.md requires score >= 3 and sr > hr).
- ``EN_CONCEPTS_SR`` / ``SR_EN_TRANSLATIONS`` / ``sr_name`` mirror
  ``lia.croatian.hr_name`` (registry: "Serbian concept mapping").
- ``SR_PROTECTED_WORDS`` are folded forms typo correction must not
  rewrite (to be unioned into ``lia.language.CORE_VOCABULARY``).

Diacritic-less spellings (cetiri, sest, hiljadu, sta, gde, dovidenja)
are accepted throughout, matching LIA's typo/no-diacritics priority.
Serbian Cyrillic letters ђ/ћ (not used by Bulgarian/Russian/Macedonian,
which use ѓ/ќ/ъ) add a strong bonus, so Cyrillic Serbian is also
recognised; plain shared Cyrillic text scores 0 and stays bg/ru/uk.
"""
from __future__ import annotations

import re
import unicodedata

__all__ = [
    "serbian_number_value", "replace_serbian_number_words",
    "SR_MARKERS", "serbian_marker_score",
    "EN_CONCEPTS_SR", "SR_EN_TRANSLATIONS", "SR_DISPLAY", "sr_name",
    "SR_PROTECTED_WORDS",
]


def _fold(word: str) -> str:
    """Lowercase + strip diacritics (čćžšđ -> cczsd) for lookup."""
    # đ/Đ have no NFKD decomposition, so map them by hand first
    # (doviđenja -> dovidenja); lia.croatian._fold has the same gap.
    decomposed = unicodedata.normalize(
        "NFKD", word.lower().replace("đ", "d"))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


# --- number words ---------------------------------------------------------
# Serbian ekavian cardinals. Gendered ones (jedna/dve) and the
# stotinu/hiljadu accusative scale forms are accepted, as in Croatian.
_ONES = {
    "nula": 0, "jedan": 1, "jedna": 1, "jedno": 1, "dva": 2, "dve": 2,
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
    "sto": 100, "stotinu": 100, "dvesta": 200, "trista": 300,
    "cetiristo": 400, "petsto": 500, "seststo": 600,
    "sedamsto": 700, "osamsto": 800, "devetsto": 900,
}
_SCALES = {
    "hiljada": 1_000, "hiljade": 1_000, "hiljadu": 1_000,
    "milion": 1_000_000, "miliona": 1_000_000,
    "milijarda": 1_000_000_000, "milijarde": 1_000_000_000,
}
_NUMBER_WORDS = set(_ONES) | set(_TENS) | set(_HUNDREDS) | set(_SCALES)


def serbian_number_value(phrase: str) -> int | None:
    """Value of a Serbian number phrase, or None if not (fully) a number.

    Examples: "dvadeset jedan" -> 21, "sto dvadeset tri" -> 123,
    "hiljadu" -> 1000, "dve hiljade petsto" -> 2500,
    "tri miliona" -> 3000000. Gendered ones (jedna/dve) accepted.
    A bare scale word means one of it ("hiljadu" = 1000), but a scale
    after a smaller-or-equal scale is rejected ("hiljadu hiljada"
    -> None). The colloquial connector "i" ("sto i dvadeset") is NOT
    accepted: "i" is also the conjunction "and", and swallowing it in
    replace_serbian_number_words would corrupt ordinary sentences.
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


def replace_serbian_number_words(text: str) -> str:
    """Replace Serbian number-word phrases in text with digits.

    "imam dvadeset jedan pas" -> "imam 21 pas". Longest valid phrase
    wins; non-number words are left untouched. Only call this when the
    text was detected Serbian: "sto" (100) and "pet" (5) are ordinary
    words in Slovak/Czech/Croatian, so gating on detection is what
    keeps those languages safe (same contract as the Croatian helper).
    """
    tokens = text.split()
    out, i = [], 0
    while i < len(tokens):
        best_len, best_val = 0, None
        for j in range(i + 1, min(len(tokens), i + 8) + 1):
            chunk = [re.sub(r"[^\wčćžšđČĆŽŠĐ-]", "", t) for t in tokens[i:j]]
            if any(not c for c in chunk):
                break
            val = serbian_number_value(" ".join(chunk))
            if val is not None:
                best_len, best_val = j - i, val
        if best_len:
            tail = re.search(r"[^\wčćžšđČĆŽŠĐ-]+$",
                             tokens[i + best_len - 1])
            out.append(str(best_val) + (tail.group() if tail else ""))
            i += best_len
        else:
            out.append(tokens[i])
            i += 1
    return " ".join(out)


# --- detection markers ----------------------------------------------------
# Folded (diacritic-less) distinctive Serbian words/phrases. Weighted:
# 2 = strongly Serbian ekavian (vs Croatian/Bosnian ijekavian and vs
# Slovak/Czech), 1 = supportive/shared. Deliberately absent: words
# identical in Croatian (hvala is 1 only with company via the >=3 rule,
# knjiga/skola/sunce/more are 1), and "sto" (Serbian 100 but folded
# Croatian što "what" -- ambiguous, must not vote either way here).
SR_MARKERS = {
    # ekavian function words / pronouns (hr/bs: što, tko, gdje, ovdje)
    "sta": 2, "sta je": 2, "sta radis": 2, "zasto": 1, "gde": 2,
    "ovde": 2, "onde": 1, "ko si": 2, "ko je": 1, "kako si": 1,
    "kako se kaze": 2, "reci mi": 1, "objasni": 1, "napisi": 1,
    "hvala": 1, "hvala lepo": 2, "molim lepo": 2, "molim": 1,
    "zelim": 1, "treba mi": 1, "mozes li": 1, "sta mozes": 2,
    "dobar dan": 1, "dobro jutro": 1, "laku noc": 1, "cao": 1,
    "zdravo": 1, "dovidenja": 2, "prijatno": 2, "vidimo se": 1,
    "srecno": 1, "da li je": 2, "ptica": 1,
    "koliko kosta": 2, "dinarima": 2, "engleskom": 1,
    "funkciju": 1, "sabira": 2, "broja": 1, "knjigu": 1, "vozu": 2,
    "januaru": 2, "avgustu": 2, "izvini": 1, "oprosti": 1,
    # ekavian everyday lexicon (hr: vrijeme, mlijeko, kruh, vlak...)
    "vreme": 2, "mleko": 2, "hleb": 2, "voz": 2, "nedelja": 2,
    "hiljada": 2, "hiljade": 2, "hiljadu": 2, "dete": 2, "deca": 2,
    "covek": 2, "reka": 2, "lep": 2, "lepo": 2, "lepa": 1,
    "juce": 2, "uvek": 2, "takode": 1, "medutim": 1, "vazduh": 2,
    "avion": 2, "fudbal": 2, "kosarka": 1, "pozoriste": 2,
    "univerzitet": 2, "istorija": 2, "hemija": 2, "nauka": 1,
    "kasika": 2, "viljuska": 2, "tanjir": 2, "solja": 2,
    "pantalone": 2, "patike": 2, "cebe": 2, "kupatilo": 2,
    "pijaca": 2, "prodavnica": 2, "apoteka": 1, "lekar": 2,
    "opstina": 2, "predsednik": 2, "pasos": 2, "plata": 2,
    "penzija": 2, "dinar": 2, "dinara": 2, "racunar": 2,
    "kompjuter": 1, "muzika": 1, "pesma": 1, "knjiga": 1,
    "skola": 1, "ucenik": 1, "nastavnik": 1, "pitanje": 1,
    "odgovor": 1, "danas": 1, "sutra": 1, "sada": 1, "nikada": 1,
    "zapravo": 1, "naravno": 1, "koliko": 1, "glavni grad": 1,
    # months (hr: siječanj, veljača, ožujak, travanj...)
    "januar": 2, "februar": 2, "mart": 1, "april": 1, "maj": 1,
    "jun": 2, "jul": 2, "avgust": 2, "septembar": 2, "oktobar": 2,
    "novembar": 2, "decembar": 2,
    # Serbia itself / colloquial Serbian
    "srbija": 2, "srbije": 2, "srbiji": 2, "srpski": 2, "srpskom": 2,
    "beograd": 2, "beograda": 2, "novi sad": 2, "vojvodina": 2,
    "bre": 2, "ej bre": 2, "sta ima": 2, "nema veze": 1,
    "u redu": 1, "vazi": 2, "bas": 1,
}


def serbian_marker_score(text: str) -> int:
    """Weighted count of Serbian markers in ``text`` (folded matching,
    whole words/phrases). 0 = no Serbian signal.

    Serbian Cyrillic ђ/ћ add +3 each (distinct letters only): they do
    not occur in Bulgarian/Russian/Ukrainian, and Macedonian uses
    ѓ/ќ instead, so they are near-proof of Serbian.
    """
    folded = " " + re.sub(r"[^\w\s]", " ", _fold(text)) + " "
    folded = re.sub(r"\s+", " ", folded)
    score = sum(w for marker, w in SR_MARKERS.items()
                if f" {marker} " in folded)
    lowered = text.lower()
    score += 3 * sum(1 for ch in "ђћ" if ch in lowered)
    return score


# --- typo protection ------------------------------------------------------
# Folded Serbian words typo correction must never rewrite into Slovak/
# Czech/Croatian lookalikes (sta->... , gde, vreme, hiljadu, beograd).
# Integration: CORE_VOCABULARY |= SR_PROTECTED_WORDS in lia.language.
SR_PROTECTED_WORDS = frozenset(
    set(_NUMBER_WORDS)
    | {m for m in SR_MARKERS if " " not in m}
    | {
        "fotosinteza", "francuske", "srbije", "beograd", "pingvin",
        "funkciju", "funkcija", "sabira", "broja", "razlika", "izmedu",
        "macke", "psa", "uzrokuje", "kisu", "zapamti", "engleskom",
        "kaze", "danas", "glavni", "grad", "objasni", "napisi",
    }
)


# --- concept mapping ------------------------------------------------------
EN_CONCEPTS_SR = {
    "dog": "pas", "cat": "mačka", "horse": "konj", "cow": "krava",
    "sheep": "ovca", "goat": "koza", "pig": "svinja", "rabbit": "zec",
    "bear": "medved", "lion": "lav", "tiger": "tigar",
    "elephant": "slon", "monkey": "majmun", "bird": "ptica",
    "fish": "riba", "shark": "ajkula", "frog": "žaba",
    "snake": "zmija", "butterfly": "leptir", "bee": "pčela",
    "ant": "mrav", "spider": "pauk", "penguin": "pingvin",
    "owl": "sova", "eagle": "orao", "duck": "patka",
    "chicken": "kokoška", "tree": "drvo", "flower": "cvet",
    "sun": "sunce", "moon": "mesec", "star": "zvezda",
    "water": "voda", "fire": "vatra", "earth": "zemlja",
    "sea": "more", "river": "reka", "mountain": "planina",
    "forest": "šuma", "house": "kuća", "book": "knjiga",
    "school": "škola", "computer": "računar", "phone": "telefon",
    "car": "auto", "train": "voz", "airplane": "avion",
    "bread": "hleb", "milk": "mleko", "apple": "jabuka",
    "friend": "prijatelj", "child": "dete", "man": "čovek",
    "woman": "žena", "time": "vreme", "day": "dan", "night": "noć",
    "week": "nedelja", "year": "godina", "love": "ljubav",
    "music": "muzika", "language": "jezik", "question": "pitanje",
    "answer": "odgovor", "rain": "kiša", "capital": "glavni grad",
    "city": "grad", "country": "država",
}
SR_EN_TRANSLATIONS = {_fold(sr): en for en, sr in EN_CONCEPTS_SR.items()}
SR_DISPLAY = {en: sr for en, sr in EN_CONCEPTS_SR.items()}


def sr_name(term: str) -> str:
    """Serbian display name for an English concept key (mirrors hr_name);
    unknown terms fall back to the term with underscores spaced."""
    return SR_DISPLAY.get(term, term.replace("_", " "))
