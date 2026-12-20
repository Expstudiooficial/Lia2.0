"""Typed knowledge graph with provenance, confidence and contradiction checks.

MCC cell: CELL-001 (Knowledge)
"""
from __future__ import annotations

import hashlib
import json
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Optional

# Predicates that may hold only one object per subject. A second, different
# object for the same subject is reported as a contradiction.
# located_in is deliberately NOT functional: a city is located in a
# region AND a country AND a continent (run 14 checker: 68 false
# "functional conflicts" made the contradiction sweep useless).
FUNCTIONAL_PREDICATES = {"born_in", "capital_of", "created_by"}
NEGATIONS = {"is_a": "is_not_a", "is_not_a": "is_a", "has": "has_not", "has_not": "has"}


def normalize_term(term: str) -> str:
    """Normalize a concept term: lowercase, underscores, singular-ish."""
    t = term.strip().lower().replace("-", " ").replace("_", " ")
    t = " ".join(t.split())
    for article in ("the ", "a ", "an "):
        if t.startswith(article):
            t = t[len(article):]
    # Very small, explicit singularization for regular English plurals.
    if t.endswith("ies") and len(t) > 4:
        t = t[:-3] + "y"
    elif t.endswith("ses") or t.endswith("xes") or t.endswith("ches"):
        t = t[:-2]
    elif t.endswith("s") and not t.endswith(
            ("ss", "sis", "us", "is")) and len(t) > 3:
        t = t[:-1]
    return t.replace(" ", "_")


@dataclass
class Fact:
    subject: str
    predicate: str
    object: str
    confidence: float = 1.0
    provenance: str = "seed"
    kind: str = "fact"  # "fact" | "hypothesis" | "derived"
    id: str = field(default="")

    def __post_init__(self) -> None:
        self.subject = normalize_term(self.subject)
        # Predicates are verbs/relations: never singularize them
        # ("causes" must not become "caus").
        self.predicate = "_".join(self.predicate.strip().lower().split())
        self.object = normalize_term(self.object)
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if self.kind not in {"fact", "hypothesis", "derived"}:
            raise ValueError(f"unknown fact kind: {self.kind}")
        if not self.id:
            raw = f"{self.subject}|{self.predicate}|{self.object}|{self.kind}"
            self.id = "F-" + hashlib.sha1(raw.encode()).hexdigest()[:10]

    def triple(self) -> tuple[str, str, str]:
        return (self.subject, self.predicate, self.object)

    def describe(self) -> str:
        subject = self.subject.replace("_", " ")
        object_ = self.object.replace("_", " ")
        if self.predicate == "is_a":
            article = "an" if object_[:1] in "aeiou" else "a"
            return f"{subject} is {article} {object_}"
        if self.predicate == "is_not_a":
            article = "an" if object_[:1] in "aeiou" else "a"
            return f"{subject} is not {article} {object_}"
        return f"{subject} {self.predicate.replace('_', ' ')} {object_}"


@dataclass
class Contradiction:
    existing: Fact
    incoming: Fact
    reason: str


# Russian geography/language facts (run 10, R focus: regions, cities,
# rivers, borders). Kept in code, loaded by the engine after the seed
# file, so the seed JSON stays the single source for older facts and
# these stay auditable next to the graph that stores them. Each
# subject has at most one located_in / capital_of object (functional
# predicates), matching the seed style.
_RUSSIAN_DISTRICTS = (
    "central_federal_district", "northwestern_federal_district",
    "southern_federal_district", "north_caucasian_federal_district",
    "volga_federal_district", "ural_federal_district",
    "siberian_federal_district", "far_eastern_federal_district",
)
# (republic, capital city)
_RUSSIAN_REPUBLICS = (
    ("tatarstan", "kazan"), ("bashkortostan", "ufa"),
    ("sakha", "yakutsk"), ("dagestan", "makhachkala"),
    ("chechnya", "grozny"), ("buryatia", "ulan_ude"),
    ("karelia", "petrozavodsk"), ("komi", "syktyvkar"),
    ("mordovia", "saransk"), ("udmurtia", "izhevsk"),
)
# (oblast/krai, administrative centre)
_RUSSIAN_REGIONS = (
    ("moscow_oblast", "krasnogorsk"),
    ("leningrad_oblast", "gatchina"),
    ("novosibirsk_oblast", "novosibirsk"),
    ("sverdlovsk_oblast", "yekaterinburg"),
    ("samara_oblast", "samara"), ("omsk_oblast", "omsk"),
    ("khabarovsk_krai", "khabarovsk"),
    ("primorsky_krai", "vladivostok"),
    ("krasnoyarsk_krai", "krasnoyarsk"),
    ("krasnodar_krai", "krasnodar"),
    ("rostov_oblast", "rostov_on_don"),
    ("kaliningrad_oblast", "kaliningrad"),
)
# (river, flows into)
_RUSSIAN_RIVERS = (
    ("volga", "caspian_sea"), ("ob", "kara_sea"),
    ("yenisei", "kara_sea"), ("lena", "laptev_sea"),
    ("amur", "sea_of_okhotsk"), ("don", "sea_of_azov"),
    ("neva", "gulf_of_finland"), ("kama", "volga"),
    ("oka", "volga"), ("irtysh", "ob"), ("angara", "yenisei"),
    ("northern_dvina", "white_sea"), ("pechora", "barents_sea"),
)
_RUSSIAN_BORDERS = (
    "china", "mongolia", "kazakhstan", "ukraine", "belarus",
    "finland", "norway", "estonia", "latvia", "lithuania",
    "poland", "georgia", "azerbaijan", "north_korea",
)


def _russian_facts() -> list[tuple[str, str, str]]:
    facts: list[tuple[str, str, str]] = [
        ("federal_district", "is_a", "region"),
        ("republic", "is_a", "federal_subject"),
        ("oblast", "is_a", "federal_subject"),
        ("krai", "is_a", "federal_subject"),
        ("federal_subject", "is_a", "region"),
        ("russia", "official_language", "russian"),
        ("belarus", "official_language", "russian"),
        ("kazakhstan", "official_language", "russian"),
        ("kyrgyzstan", "official_language", "russian"),
        ("russian", "is_a", "east_slavic_language"),
        ("east_slavic_language", "is_a", "slavic_language"),
        ("moscow", "located_in", "russia"),
        ("moscow", "is_a", "city"),
        ("saint_petersburg", "located_in", "russia"),
        ("saint_petersburg", "is_a", "city"),
        ("siberia", "located_in", "russia"),
        ("siberia", "is_a", "region"),
        ("ural_mountains", "located_in", "russia"),
        ("ural_mountains", "is_a", "mountain_range"),
        ("lake_baikal", "located_in", "russia"),
        ("lake_baikal", "is_a", "lake"),
        ("caspian_sea", "is_a", "lake"),
        ("elbrus", "located_in", "russia"),
        ("elbrus", "is_a", "mountain"),
        ("sakhalin", "is_a", "island"),
        ("sakhalin", "located_in", "russia"),
        ("kamchatka", "is_a", "peninsula"),
        ("kamchatka", "located_in", "russia"),
    ]
    for district in _RUSSIAN_DISTRICTS:
        facts.append((district, "is_a", "federal_district"))
        facts.append((district, "located_in", "russia"))
    for republic, capital in _RUSSIAN_REPUBLICS:
        facts.append((republic, "is_a", "republic"))
        facts.append((republic, "located_in", "russia"))
        facts.append((capital, "capital_of", republic))
        facts.append((capital, "located_in", republic))
        facts.append((capital, "is_a", "city"))
    for region, centre in _RUSSIAN_REGIONS:
        kind = "krai" if region.endswith("_krai") else "oblast"
        facts.append((region, "is_a", kind))
        facts.append((region, "located_in", "russia"))
        facts.append((centre, "capital_of", region))
        facts.append((centre, "located_in", region))
        facts.append((centre, "is_a", "city"))
    for river, mouth in _RUSSIAN_RIVERS:
        if river != "volga":  # volga is_a river is already in seed
            facts.append((river, "is_a", "river"))
        facts.append((river, "flows_into", mouth))
        if river not in {"volga", "amur"}:
            # volga located_in europe is in seed (functional);
            # amur/ural form borders, not purely inside Russia.
            facts.append((river, "located_in", "russia"))
    for neighbour in _RUSSIAN_BORDERS:
        facts.append(("russia", "borders", neighbour))
    return facts


RUSSIAN_FACTS = tuple(_russian_facts())


# Ukrainian geography/language facts (run 11, R focus: oblasts,
# cities, rivers, borders, language relations). Same style as the
# Russian facts above: each subject has at most one located_in /
# capital_of object (functional predicates). Note Kyiv located_in
# ukraine / capital_of ukraine may already be in the seed file;
# load_ukrainian_facts is idempotent and counts only net new facts.
_UKRAINIAN_OBLASTS = (
    ("vinnytsia_oblast", "vinnytsia"), ("volyn_oblast", "lutsk"),
    ("dnipropetrovsk_oblast", "dnipro"),
    ("donetsk_oblast", "kramatorsk"),
    ("zhytomyr_oblast", "zhytomyr"),
    ("zakarpattia_oblast", "uzhhorod"),
    ("zaporizhzhia_oblast", "zaporizhzhia"),
    ("ivano_frankivsk_oblast", "ivano_frankivsk"),
    ("kyiv_oblast", "kyiv"), ("kirovohrad_oblast", "kropyvnytskyi"),
    ("luhansk_oblast", "siverskodonetsk"),
    ("lviv_oblast", "lviv"), ("mykolaiv_oblast", "mykolaiv"),
    ("odesa_oblast", "odesa"), ("poltava_oblast", "poltava"),
    ("rivne_oblast", "rivne"), ("sumy_oblast", "sumy"),
    ("ternopil_oblast", "ternopil"),
    ("kharkiv_oblast", "kharkiv"), ("kherson_oblast", "kherson"),
    ("khmelnytskyi_oblast", "khmelnytskyi"),
    ("cherkasy_oblast", "cherkasy"),
    ("chernivtsi_oblast", "chernivtsi"),
    ("chernihiv_oblast", "chernihiv"),
)
# (river, flows into)
_UKRAINIAN_RIVERS = (
    ("dnipro_river", "black_sea"), ("dnieper", "black_sea"),
    ("dnister", "black_sea"), ("southern_bug", "black_sea"),
    ("danube", "black_sea"), ("desna", "dnipro_river"),
    ("prypiat", "dnipro_river"), ("siverskyi_donets", "don"),
    ("tisza", "danube"), ("prut", "danube"),
)
_UKRAINIAN_BORDERS = (
    "poland", "slovakia", "hungary", "romania", "moldova",
    "belarus", "russia",
)
_UKRAINIAN_CITIES = (
    "kyiv", "lviv", "kharkiv", "odesa", "dnipro", "zaporizhzhia",
    "vinnytsia", "poltava", "chernihiv", "cherkasy", "zhytomyr",
    "sumy", "rivne", "lutsk", "uzhhorod", "ivano_frankivsk",
    "ternopil", "khmelnytskyi", "chernivtsi", "mykolaiv",
    "kherson", "kropyvnytskyi",
)


def _ukrainian_facts() -> list[tuple[str, str, str]]:
    facts: list[tuple[str, str, str]] = [
        ("oblast", "is_a", "region"),
        ("ukraine", "official_language", "ukrainian"),
        ("ukrainian", "is_a", "east_slavic_language"),
        ("east_slavic_language", "is_a", "slavic_language"),
        ("ukrainian", "related_to", "russian"),
        ("ukrainian", "related_to", "belarusian"),
        ("ukrainian", "uses_script", "cyrillic"),
        ("russian", "uses_script", "cyrillic"),
        ("kyiv", "located_in", "ukraine"),
        ("kyiv", "is_a", "city"),
        ("kyiv", "capital_of", "ukraine"),
        ("carpathians", "located_in", "ukraine"),
        ("carpathians", "is_a", "mountain_range"),
        ("hoverla", "located_in", "ukraine"),
        ("hoverla", "is_a", "mountain"),
        ("crimea", "is_a", "peninsula"),
        ("black_sea", "is_a", "sea"),
        ("sea_of_azov", "is_a", "sea"),
        ("ukraine", "borders_sea", "black_sea"),
        ("ukraine", "borders_sea", "sea_of_azov"),
        ("ukraine", "located_in", "europe"),
        ("dnipro_river", "is_a", "river"),
        ("dnister", "is_a", "river"),
        ("southern_bug", "is_a", "river"),
        ("desna", "is_a", "river"),
        ("prypiat", "is_a", "river"),
        ("siverskyi_donets", "is_a", "river"),
    ]
    for oblast, centre in _UKRAINIAN_OBLASTS:
        facts.append((oblast, "is_a", "oblast"))
        facts.append((oblast, "located_in", "ukraine"))
        if centre != "kyiv":
            # kyiv capital_of ukraine above; capital_of is a
            # functional predicate, so no second capital_of fact.
            facts.append((centre, "capital_of", oblast))
        facts.append((centre, "is_a", "city"))
        if centre != "kyiv":
            # kyiv located_in ukraine above (functional predicate).
            facts.append((centre, "located_in", oblast))
    for city in _UKRAINIAN_CITIES:
        facts.append((city, "is_a", "city"))
    for river, mouth in _UKRAINIAN_RIVERS:
        facts.append((river, "flows_into", mouth))
        if river not in {"danube", "tisza", "prut", "dnieper"}:
            facts.append((river, "located_in", "ukraine"))
    for neighbour in _UKRAINIAN_BORDERS:
        facts.append(("ukraine", "borders", neighbour))
    return list(dict.fromkeys(facts))


UKRAINIAN_FACTS = tuple(_ukrainian_facts())


# Romanian geography/language facts (run 13, R focus: counties
# (judete) with their seats, cities, rivers, borders, language
# relations). Same style as the Russian/Ukrainian facts above:
# each subject has at most one located_in / capital_of object
# (functional predicates), so Bucharest keeps capital_of romania
# from the seed and gets no second capital_of fact, and the
# Carpathians keep located_in ukraine (southern_carpathians is
# the Romanian range). load_romanian_facts is idempotent.
# (county, county seat)
_ROMANIAN_COUNTIES = (
    ("alba_county", "alba_iulia"), ("arad_county", "arad"),
    ("arges_county", "pitesti"), ("bacau_county", "bacau"),
    ("bihor_county", "oradea"),
    ("bistrita_nasaud_county", "bistrita"),
    ("botosani_county", "botosani"), ("brasov_county", "brasov"),
    ("braila_county", "braila"), ("buzau_county", "buzau"),
    ("caras_severin_county", "resita"),
    ("calarasi_county", "calarasi"), ("cluj_county", "cluj_napoca"),
    ("constanta_county", "constanta"),
    ("covasna_county", "sfantu_gheorghe"),
    ("dambovita_county", "targoviste"), ("dolj_county", "craiova"),
    ("galati_county", "galati"), ("giurgiu_county", "giurgiu"),
    ("gorj_county", "targu_jiu"),
    ("harghita_county", "miercurea_ciuc"),
    ("hunedoara_county", "deva"), ("ialomita_county", "slobozia"),
    ("iasi_county", "iasi"), ("ilfov_county", "buftea"),
    ("maramures_county", "baia_mare"),
    ("mehedinti_county", "drobeta_turnu_severin"),
    ("mures_county", "targu_mures"),
    ("neamt_county", "piatra_neamt"), ("olt_county", "slatina"),
    ("prahova_county", "ploiesti"),
    ("satu_mare_county", "satu_mare"), ("salaj_county", "zalau"),
    ("sibiu_county", "sibiu"), ("suceava_county", "suceava"),
    ("teleorman_county", "alexandria"),
    ("timis_county", "timisoara"), ("tulcea_county", "tulcea"),
    ("vaslui_county", "vaslui"),
    ("valcea_county", "ramnicu_valcea"),
    ("vrancea_county", "focsani"),
)
# (river, flows into)
_ROMANIAN_RIVERS = (
    ("mures", "tisza"), ("olt", "danube"), ("siret", "danube"),
    ("ialomita", "danube"), ("arges", "danube"),
    ("dambovita", "arges"), ("jiu", "danube"),
    ("somes", "tisza"), ("prut", "danube"),
)
_ROMANIAN_BORDERS = ("ukraine", "moldova", "bulgaria", "serbia",
                     "hungary")


def _romanian_facts() -> list[tuple[str, str, str]]:
    facts: list[tuple[str, str, str]] = [
        ("county", "is_a", "region"),
        ("romania", "official_language", "romanian"),
        ("romanian", "is_a", "romance_language"),
        ("romance_language", "is_a", "indo_european_language"),
        ("romanian", "related_to", "italian"),
        ("romanian", "related_to", "spanish"),
        ("romanian", "related_to", "french"),
        ("romanian", "related_to", "portuguese"),
        ("romanian", "uses_script", "latin"),
        ("bucharest", "is_a", "city"),
        ("bucharest", "located_in", "romania"),
        ("southern_carpathians", "located_in", "romania"),
        ("southern_carpathians", "is_a", "mountain_range"),
        ("moldoveanu", "located_in", "romania"),
        ("moldoveanu", "is_a", "mountain"),
        ("moldoveanu", "highest_point_of", "romania"),
        ("black_sea", "is_a", "sea"),
        ("romania", "borders_sea", "black_sea"),
        ("danube_delta", "located_in", "romania"),
        ("danube_delta", "is_a", "delta"),
        ("transylvania", "located_in", "romania"),
        ("transylvania", "is_a", "region"),
        ("moldavia", "located_in", "romania"),
        ("moldavia", "is_a", "region"),
        ("wallachia", "located_in", "romania"),
        ("wallachia", "is_a", "region"),
        ("dobrogea", "located_in", "romania"),
        ("dobrogea", "is_a", "region"),
        ("banat", "located_in", "romania"),
        ("banat", "is_a", "region"),
    ]
    for county, seat in _ROMANIAN_COUNTIES:
        facts.append((county, "is_a", "county"))
        facts.append((county, "located_in", "romania"))
        facts.append((seat, "capital_of", county))
        facts.append((seat, "is_a", "city"))
        facts.append((seat, "located_in", county))
    for river, mouth in _ROMANIAN_RIVERS:
        facts.append((river, "is_a", "river"))
        facts.append((river, "flows_into", mouth))
        if river not in {"prut"}:  # prut forms the Moldova border
            facts.append((river, "located_in", "romania"))
    for neighbour in _ROMANIAN_BORDERS:
        facts.append(("romania", "borders", neighbour))
    return list(dict.fromkeys(facts))


ROMANIAN_FACTS = tuple(_romanian_facts())


# Bulgarian geography/language facts (run 17, R focus: the 28
# oblasts (provinces) with their capitals, rivers, mountain ranges
# and peaks, borders, language relations). Same style as the
# Russian/Ukrainian/Romanian facts above: capital_of is functional,
# so Sofia keeps capital_of bulgaria from the seed and gets no
# second capital_of fact for its provinces. load_bulgarian_facts
# is idempotent and counts only net new facts.
# (oblast, oblast capital)
_BULGARIAN_OBLASTS = (
    ("blagoevgrad_oblast", "blagoevgrad"),
    ("burgas_oblast", "burgas"), ("varna_oblast", "varna"),
    ("veliko_tarnovo_oblast", "veliko_tarnovo"),
    ("vidin_oblast", "vidin"), ("vratsa_oblast", "vratsa"),
    ("gabrovo_oblast", "gabrovo"), ("dobrich_oblast", "dobrich"),
    ("kardzhali_oblast", "kardzhali"),
    ("kyustendil_oblast", "kyustendil"),
    ("lovech_oblast", "lovech"), ("montana_oblast", "montana"),
    ("pazardzhik_oblast", "pazardzhik"),
    ("pernik_oblast", "pernik"), ("pleven_oblast", "pleven"),
    ("plovdiv_oblast", "plovdiv"), ("razgrad_oblast", "razgrad"),
    ("ruse_oblast", "ruse"), ("silistra_oblast", "silistra"),
    ("sliven_oblast", "sliven"), ("smolyan_oblast", "smolyan"),
    ("sofia_city_oblast", "sofia"), ("sofia_oblast", "sofia"),
    ("stara_zagora_oblast", "stara_zagora"),
    ("targovishte_oblast", "targovishte"),
    ("haskovo_oblast", "haskovo"), ("shumen_oblast", "shumen"),
    ("yambol_oblast", "yambol"),
)
# (river, flows into)
_BULGARIAN_RIVERS = (
    ("iskar", "danube"), ("maritsa", "aegean_sea"),
    ("struma", "aegean_sea"), ("tundzha", "maritsa"),
    ("yantra", "danube"), ("osam", "danube"), ("vit", "danube"),
    ("lom_river", "danube"), ("ogosta", "danube"),
    ("kamchiya", "black_sea"), ("arda", "maritsa"),
    ("mesta", "aegean_sea"), ("rusenski_lom", "danube"),
    ("provadiyska", "black_sea"), ("veleka", "black_sea"),
)
_BULGARIAN_BORDERS = ("romania", "serbia", "north_macedonia",
                      "greece", "turkey")
_BULGARIAN_RANGES = (
    "rila", "pirin", "balkan_mountains", "rhodope_mountains",
    "vitosha", "osogovo", "sredna_gora", "strandzha",
)
# (peak, range)
_BULGARIAN_PEAKS = (
    ("musala", "rila"), ("vihren", "pirin"),
    ("botev_peak", "balkan_mountains"), ("cherni_vrah", "vitosha"),
    ("golyam_perelik", "rhodope_mountains"),
)


def _bulgarian_facts() -> list[tuple[str, str, str]]:
    facts: list[tuple[str, str, str]] = [
        ("oblast", "is_a", "region"),
        ("province", "is_a", "region"),
        ("bulgaria", "official_language", "bulgarian"),
        ("bulgarian", "is_a", "south_slavic_language"),
        ("south_slavic_language", "is_a", "slavic_language"),
        ("bulgarian", "related_to", "macedonian"),
        ("bulgarian", "related_to", "serbian"),
        ("bulgarian", "related_to", "russian"),
        ("bulgarian", "related_to", "ukrainian"),
        ("bulgarian", "uses_script", "cyrillic"),
        ("macedonian", "is_a", "south_slavic_language"),
        ("serbian", "is_a", "south_slavic_language"),
        ("bulgaria", "member_of", "european_union"),
        ("bulgaria", "member_of", "nato"),
        ("bulgaria", "borders_sea", "black_sea"),
        ("sofia", "is_a", "city"),
        ("sofia", "located_in", "bulgaria"),
        ("musala", "highest_point_of", "bulgaria"),
        ("aegean_sea", "is_a", "sea"),
        ("black_sea", "is_a", "sea"),
        ("danube", "is_a", "river"),
        ("thrace", "located_in", "bulgaria"),
        ("thrace", "is_a", "region"),
        ("dobrudzha", "located_in", "bulgaria"),
        ("dobrudzha", "is_a", "region"),
        ("moesia", "located_in", "bulgaria"),
        ("moesia", "is_a", "region"),
        ("danubian_plain", "located_in", "bulgaria"),
        ("danubian_plain", "is_a", "plain"),
        ("thracian_plain", "located_in", "bulgaria"),
        ("thracian_plain", "is_a", "plain"),
        ("plain", "is_a", "landform"),
        ("landform", "is_a", "geographical_feature"),
    ]
    for oblast, capital in _BULGARIAN_OBLASTS:
        facts.append((oblast, "is_a", "oblast"))
        facts.append((oblast, "part_of", "bulgaria"))
        facts.append((oblast, "located_in", "bulgaria"))
        if capital != "sofia":
            # sofia capital_of bulgaria is in the seed;
            # capital_of is functional, so no second fact.
            facts.append((capital, "capital_of", oblast))
            facts.append((capital, "located_in", oblast))
        facts.append((capital, "is_a", "city"))
    for river, mouth in _BULGARIAN_RIVERS:
        facts.append((river, "is_a", "river"))
        facts.append((river, "flows_into", mouth))
        if river not in {"maritsa", "struma", "mesta", "arda"}:
            # These form stretches of border or leave Bulgaria.
            facts.append((river, "located_in", "bulgaria"))
    for neighbour in _BULGARIAN_BORDERS:
        facts.append(("bulgaria", "borders", neighbour))
    for mountain_range in _BULGARIAN_RANGES:
        facts.append((mountain_range, "is_a", "mountain_range"))
        facts.append((mountain_range, "located_in", "bulgaria"))
    for peak, mountain_range in _BULGARIAN_PEAKS:
        facts.append((peak, "is_a", "mountain"))
        facts.append((peak, "part_of", mountain_range))
        facts.append((peak, "located_in", "bulgaria"))
    return list(dict.fromkeys(facts))


BULGARIAN_FACTS = tuple(_bulgarian_facts())


# General typed relationship edges (run 17, R focus): the graph
# was is_a/located_in/capital_of heavy, so multi-hop reasoning
# over causes / used_for / part_of / requires / produces chains
# had little to join on. Every edge below is a plain, checkable
# fact in the same (subject, predicate, object) shape; the
# loader is idempotent and provenance-tagged like the others.
_GENERAL_USED_FOR = (
    ("thermometer", "measuring_temperature"),
    ("barometer", "measuring_air_pressure"),
    ("telescope", "observing_stars"),
    ("microscope", "observing_cells"),
    ("compass", "finding_direction"),
    ("map", "navigation"), ("clock", "measuring_time"),
    ("ruler", "measuring_length"), ("scale", "measuring_mass"),
    ("calculator", "arithmetic"), ("keyboard", "typing"),
    ("mouse", "pointing"), ("printer", "printing"),
    ("camera", "photography"), ("microphone", "recording_sound"),
    ("speaker", "playing_sound"), ("battery", "storing_energy"),
    ("solar_panel", "generating_electricity"),
    ("wind_turbine", "generating_electricity"),
    ("dam", "storing_water"), ("bridge", "crossing_rivers"),
    ("ladder", "climbing"), ("hammer", "driving_nails"),
    ("screwdriver", "turning_screws"), ("knife", "cutting"),
    ("spoon", "eating"), ("key", "unlocking"),
    ("umbrella", "rain_protection"),
    ("helmet", "head_protection"),
    ("seat_belt", "passenger_safety"),
)
_GENERAL_PART_OF = (
    ("petal", "flower"), ("leaf", "tree"), ("branch", "tree"),
    ("root", "plant"), ("seed", "fruit"), ("wing", "bird"),
    ("fin", "fish"), ("gill", "fish"), ("horn", "cow"),
    ("tail", "dog"), ("claw", "cat"), ("trunk", "elephant"),
    ("screen", "computer"), ("keyboard", "computer"),
    ("motherboard", "computer"), ("battery", "smartphone"),
    ("wheel", "bicycle"), ("pedal", "bicycle"),
    ("sail", "sailboat"), ("anchor", "ship"),
    ("chapter", "book"), ("page", "book"), ("verse", "song"),
    ("chorus", "song"), ("neuron", "brain"),
    ("alveolus", "lung"), ("villi", "intestine"),
    ("chromosome", "cell_nucleus"), ("cell_nucleus", "cell"),
    ("mitochondrion", "cell"), ("electron", "atom"),
    ("proton", "atom"), ("neutron", "atom"),
    ("continent", "earth"), ("ocean", "earth"),
    ("atmosphere", "earth"), ("crust", "earth"),
    ("mantle", "earth"), ("core", "earth"),
)
_GENERAL_IS_A = (
    ("oak", "deciduous_tree"), ("pine", "conifer"),
    ("deciduous_tree", "tree"), ("conifer", "tree"),
    ("rose", "flowering_plant"), ("tulip", "flowering_plant"),
    ("flowering_plant", "plant"), ("moss", "plant"),
    ("fern", "plant"), ("mushroom", "fungus"),
    ("fungus", "organism"), ("bacteria", "microorganism"),
    ("microorganism", "organism"), ("virus", "microorganism"),
    ("salmon", "freshwater_fish"), ("trout", "freshwater_fish"),
    ("freshwater_fish", "fish"), ("shark", "cartilaginous_fish"),
    ("cartilaginous_fish", "fish"), ("eagle", "raptor"),
    ("owl", "raptor"), ("raptor", "bird"),
    ("penguin", "flightless_bird"), ("ostrich", "flightless_bird"),
    ("flightless_bird", "bird"), ("bat", "mammal"),
    ("whale", "mammal"), ("dolphin", "mammal"),
    ("kangaroo", "marsupial"), ("marsupial", "mammal"),
    ("frog", "amphibian"), ("salamander", "amphibian"),
    ("amphibian", "vertebrate"), ("snake", "reptile"),
    ("lizard", "reptile"), ("turtle", "reptile"),
    ("reptile", "vertebrate"), ("mammal", "vertebrate"),
    ("bird", "vertebrate"), ("fish", "vertebrate"),
    ("vertebrate", "animal"), ("insect", "arthropod"),
    ("spider", "arachnid"), ("arachnid", "arthropod"),
    ("arthropod", "invertebrate"), ("invertebrate", "animal"),
    ("iron", "metal"), ("copper", "metal"), ("gold", "metal"),
    ("metal", "element"), ("oxygen", "element"),
    ("hydrogen", "element"), ("carbon", "element"),
    ("water", "compound"), ("carbon_dioxide", "compound"),
    ("compound", "substance"), ("element", "substance"),
)
_GENERAL_CAUSES = (
    ("deforestation", "soil_erosion"),
    ("soil_erosion", "land_degradation"),
    ("greenhouse_gases", "global_warming"),
    ("global_warming", "sea_level_rise"),
    ("global_warming", "heat_waves"),
    ("pollution", "air_quality_decline"),
    ("smoking", "lung_damage"), ("exercise", "fitness"),
    ("sleep", "recovery"), ("studying", "knowledge_growth"),
    ("practice", "skill_growth"), ("rain", "river_flow"),
    ("snowmelt", "river_flow"), ("gravity", "tides"),
    ("moon_gravity", "tides"), ("sunlight", "evaporation"),
    ("evaporation", "humidity"), ("cooling", "frost"),
    ("frost", "ice_formation"), ("pressure", "compression"),
    ("electric_current", "magnetic_field"),
    ("magnet", "magnetic_field"),
    ("vaccination", "immunity"), ("infection", "immune_response"),
    ("immune_response", "antibody_production"),
)
_GENERAL_CAN_CAUSE = (
    ("smoking", "lung_cancer"), ("pollution", "asthma"),
    ("drought", "wildfire"), ("heat_wave", "wildfire"),
    ("earthquake", "building_collapse"),
    ("flood", "crop_failure"), ("frost", "crop_failure"),
    ("lack_of_sleep", "accident"), ("speeding", "accident"),
    ("virus", "pandemic"), ("bacteria", "food_poisoning"),
    ("volcano_eruption", "ash_cloud"),
)
_GENERAL_REQUIRES = (
    ("seed_germination", "water"), ("seed_germination", "warmth"),
    ("plant_growth", "sunlight"), ("plant_growth", "water"),
    ("plant_growth", "nutrients"), ("fire", "fuel"),
    ("fire", "heat"), ("electric_motor", "electricity"),
    ("light_bulb", "electricity"), ("car", "fuel"),
    ("bicycle", "rider"), ("book", "author"),
    ("song", "composer"), ("bridge", "support"),
    ("human_brain", "oxygen"), ("muscle", "energy"),
    ("computer_program", "algorithm"),
    ("algorithm", "steps"), ("learning", "practice"),
    ("memory", "attention"),
)
_GENERAL_PRODUCES = (
    ("solar_panel", "electricity"), ("wind_turbine", "electricity"),
    ("dam", "electricity"), ("tree", "oxygen"),
    ("forest", "oxygen"), ("volcano", "lava"),
    ("bee", "wax"), ("silkworm", "silk"),
    ("author", "book"), ("composer", "song"),
    ("farmer", "food"), ("baker", "bread"),
    ("sun", "sunlight"), ("sun", "heat"),
    ("battery", "electric_current"),
    ("generator", "electricity"),
)
_GENERAL_LOCATED = (
    ("sahara", "africa"), ("amazon_rainforest", "south_america"),
    ("great_barrier_reef", "australia"), ("himalaya", "asia"),
    ("alps", "europe"), ("andes", "south_america"),
    ("rocky_mountains", "north_america"),
    ("nile", "africa"), ("amazon_river", "south_america"),
    ("mississippi", "north_america"), ("yangtze", "asia"),
    ("ganges", "asia"), ("eiffel_tower", "paris"),
    ("colosseum", "rome"), ("big_ben", "london"),
    ("acropolis", "athens"), ("pyramids_of_giza", "egypt"),
    ("great_wall", "china"), ("taj_mahal", "india"),
    ("mount_fuji", "japan"), ("kilimanjaro", "tanzania"),
    ("mount_everest", "nepal"), ("grand_canyon", "united_states"),
    ("niagara_falls", "north_america"),
    ("victoria_falls", "africa"),
)
_GENERAL_BORDERS = (
    ("slovakia", "austria"), ("slovakia", "czechia"),
    ("slovakia", "poland"), ("slovakia", "ukraine"),
    ("slovakia", "hungary"), ("france", "spain"),
    ("france", "germany"), ("france", "belgium"),
    ("france", "luxembourg"), ("france", "switzerland"),
    ("france", "italy"), ("germany", "poland"),
    ("germany", "czechia"), ("germany", "austria"),
    ("germany", "denmark"), ("germany", "france"),
    ("germany", "belgium"), ("germany", "luxembourg"),
    ("germany", "switzerland"), ("bulgaria", "romania"),
    ("greece", "bulgaria"), ("greece", "turkey"),
    ("greece", "albania"), ("greece", "north_macedonia"),
    ("serbia", "bulgaria"), ("turkey", "bulgaria"),
    ("north_macedonia", "bulgaria"),
)


def _general_relationship_facts() -> list[tuple[str, str, str]]:
    facts: list[tuple[str, str, str]] = []
    for predicate, pairs in (
            ("used_for", _GENERAL_USED_FOR),
            ("part_of", _GENERAL_PART_OF),
            ("is_a", _GENERAL_IS_A),
            ("causes", _GENERAL_CAUSES),
            ("can_cause", _GENERAL_CAN_CAUSE),
            ("requires", _GENERAL_REQUIRES),
            ("produces", _GENERAL_PRODUCES),
            ("located_in", _GENERAL_LOCATED),
            ("borders", _GENERAL_BORDERS)):
        facts.extend((s, predicate, o) for s, o in pairs)
    return list(dict.fromkeys(facts))


GENERAL_RELATIONSHIP_FACTS = tuple(_general_relationship_facts())


class KnowledgeBase:
    """In-memory typed graph; persistence is handled by the memory layer.

    Hypotheses are stored separately from facts and are never silently
    promoted. Derived facts keep their provenance so explanations can show
    where a conclusion came from.
    """

    def __init__(self) -> None:
        self._facts: dict[str, Fact] = {}
        self._hypotheses: dict[str, Fact] = {}
        # Ordered id buckets preserve insertion order and distinct provenance.
        self._lookup = ({}, {}, {})

    # -- writing ---------------------------------------------------------
    def add_fact(self, fact: Fact, *, check: bool = True) -> list[Contradiction]:
        """Add a fact (or hypothesis). Returns contradictions found."""
        contradictions = self.find_contradictions(fact) if check else []
        store = self._hypotheses if fact.kind == "hypothesis" else self._facts
        existing = store.get(fact.id)
        if existing is None or fact.confidence > existing.confidence:
            if store is self._facts:
                if existing and existing.triple() != fact.triple():
                    self._unindex(existing)
                for index, key in zip(self._lookup, fact.triple()):
                    index.setdefault(key, {})[fact.id] = None
            store[fact.id] = fact
        return contradictions

    def teach(self, subject: str, predicate: str, object_: str,
              provenance: str = "user", confidence: float = 0.95) -> list[Contradiction]:
        return self.add_fact(Fact(subject, predicate, object_, confidence, provenance))

    def add_hypothesis(self, subject: str, predicate: str, object_: str,
                       provenance: str = "prediction", confidence: float = 0.5) -> Fact:
        fact = Fact(subject, predicate, object_, confidence, provenance, kind="hypothesis")
        self.add_fact(fact, check=False)
        return fact

    def remove(self, subject: str, predicate: str, object_: str) -> bool:
        probe = Fact(subject, predicate, object_)
        return self.discard_id(probe.id)

    def discard_id(self, fact_id: str) -> bool:
        """Remove a stored or derived fact and every entry in the join indexes."""
        removed = self._facts.pop(fact_id, None)
        if removed:
            self._unindex(removed)
        return removed is not None

    def _unindex(self, fact):
        for index, key in zip(self._lookup, fact.triple()):
            bucket = index[key]
            bucket.pop(fact.id, None)
            if not bucket:
                del index[key]

    # -- reading ---------------------------------------------------------
    @property
    def facts(self) -> list[Fact]:
        return list(self._facts.values())

    @property
    def hypotheses(self) -> list[Fact]:
        return list(self._hypotheses.values())

    def __len__(self) -> int:
        return len(self._facts)

    def query(self, subject: Optional[str] = None, predicate: Optional[str] = None,
              object_: Optional[str] = None, *, include_hypotheses: bool = False) -> list[Fact]:
        s = normalize_term(subject) if subject else None
        p = "_".join(predicate.strip().lower().split()) if predicate else None
        o = normalize_term(object_) if object_ else None
        buckets = [index.get(key, {}) for index, key in zip(self._lookup, (s, p, o))
                   if key is not None]
        pool = ([self._facts[i] for i in min(buckets, key=len)]
                if buckets else self.facts)
        if include_hypotheses:
            pool.extend(self.hypotheses)
        return [f for f in pool
                if (s is None or f.subject == s)
                and (p is None or f.predicate == p)
                and (o is None or f.object == o)]

    def has(self, subject: str, predicate: str, object_: str) -> bool:
        return bool(self.query(subject, predicate, object_))

    def neighbors(self, subject: str, predicate: Optional[str] = None) -> list[Fact]:
        return self.query(subject=subject, predicate=predicate)

    def find_path(self, start: str, goal: str, predicate: str = "is_a",
                  max_depth: int = 12) -> Optional[list[Fact]]:
        """Breadth-first multi-hop traversal, e.g. penguin -> bird -> animal."""
        start_n, goal_n = normalize_term(start), normalize_term(goal)
        if start_n == goal_n:
            return []
        queue: deque[tuple[str, list[Fact]]] = deque([(start_n, [])])
        seen = {start_n}
        while queue:
            node, path = queue.popleft()
            if len(path) >= max_depth:
                continue
            for fact in self.query(subject=node, predicate=predicate):
                if fact.object == goal_n:
                    return path + [fact]
                if fact.object not in seen:
                    seen.add(fact.object)
                    queue.append((fact.object, path + [fact]))
        return None

    def is_related(self, start: str, goal: str, predicate: str = "is_a",
                   max_depth: int = 12) -> Optional[list[Fact]]:
        return self.find_path(start, goal, predicate, max_depth)

    def ancestors(self, subject: str, predicate: str = "is_a") -> list[str]:
        result, seen, queue = [], set(), deque([normalize_term(subject)])
        while queue:
            node = queue.popleft()
            for fact in self.query(subject=node, predicate=predicate):
                if fact.object not in seen:
                    seen.add(fact.object)
                    result.append(fact.object)
                    queue.append(fact.object)
        return result

    def describe_concept(self, concept: str) -> list[Fact]:
        c = normalize_term(concept)
        return [f for f in self.facts if f.subject == c or f.object == c]

    # -- contradictions ----------------------------------------------------
    def find_contradictions(self, incoming: Fact) -> list[Contradiction]:
        found: list[Contradiction] = []
        negated = NEGATIONS.get(incoming.predicate)
        if negated:
            for f in self.query(incoming.subject, negated, incoming.object):
                found.append(Contradiction(f, incoming,
                    f"'{f.describe()}' contradicts '{incoming.describe()}'"))
        if incoming.predicate in FUNCTIONAL_PREDICATES:
            for f in self.query(incoming.subject, incoming.predicate):
                if f.object != incoming.object:
                    found.append(Contradiction(f, incoming,
                        f"'{incoming.predicate}' is single-valued but objects differ: "
                        f"{f.object} vs {incoming.object}"))
        return found

    # -- serialization -----------------------------------------------------
    def to_dict(self) -> dict:
        return {"facts": [asdict(f) for f in self.facts],
                "hypotheses": [asdict(f) for f in self.hypotheses]}

    def load_dict(self, data: dict) -> int:
        count = 0
        for item in data.get("facts", []):
            self.add_fact(Fact(**item), check=False)
            count += 1
        for item in data.get("hypotheses", []):
            self.add_fact(Fact(**item), check=False)
            count += 1
        return count

    def load_json_file(self, path: str | Path) -> int:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, list):  # plain list of fact dicts
            data = {"facts": data}
        return self.load_dict(data)

    def load_russian_facts(self) -> int:
        """Add the run-10 Russian facts; returns net new facts.

        Idempotent: facts already present (e.g. merged into the seed
        file later) are not double-counted.
        """
        before = len(self._facts)
        for subject, predicate, object_ in RUSSIAN_FACTS:
            self.add_fact(Fact(subject, predicate, object_,
                               confidence=0.97,
                               provenance="seed-run10-russian"),
                          check=False)
        return len(self._facts) - before

    def load_ukrainian_facts(self) -> int:
        """Add the run-11 Ukrainian facts; returns net new facts.

        Idempotent, like load_russian_facts.
        """
        before = len(self._facts)
        for subject, predicate, object_ in UKRAINIAN_FACTS:
            self.add_fact(Fact(subject, predicate, object_,
                               confidence=0.97,
                               provenance="seed-run11-ukrainian"),
                          check=False)
        return len(self._facts) - before

    def load_romanian_facts(self) -> int:
        """Add the run-13 Romanian facts; returns net new facts.

        Idempotent, like load_russian_facts.
        """
        before = len(self._facts)
        for subject, predicate, object_ in ROMANIAN_FACTS:
            self.add_fact(Fact(subject, predicate, object_,
                               confidence=0.97,
                               provenance="seed-run13-romanian"),
                          check=False)
        return len(self._facts) - before

    def load_bulgarian_facts(self) -> int:
        """Add the run-17 Bulgarian facts; returns net new facts.

        Idempotent, like load_russian_facts.
        """
        before = len(self._facts)
        for subject, predicate, object_ in BULGARIAN_FACTS:
            self.add_fact(Fact(subject, predicate, object_,
                               confidence=0.97,
                               provenance="seed-run17-bulgarian"),
                          check=False)
        return len(self._facts) - before

    def load_general_relationship_facts(self) -> int:
        """Add the run-17 general typed edges; net new facts.

        Idempotent, like load_russian_facts.
        """
        before = len(self._facts)
        for subject, predicate, object_ in \
                GENERAL_RELATIONSHIP_FACTS:
            self.add_fact(
                Fact(subject, predicate, object_,
                     confidence=0.95,
                     provenance="seed-run17-relationships"),
                check=False)
        return len(self._facts) - before

    def extend(self, facts: Iterable[Fact]) -> None:
        for fact in facts:
            self.add_fact(fact, check=False)

    # -- graph analytics (run 12, R/A focus) -------------------------
    def predicate_index(self) -> dict[str, list[Fact]]:
        """Facts grouped by predicate (the index reasoning joins on)."""
        index: dict[str, list[Fact]] = {}
        for fact in self.facts:
            index.setdefault(fact.predicate, []).append(fact)
        return index

    def degree_centrality(self, top: int = 10) -> list[tuple[str, int]]:
        """Most-connected concepts by total fact degree."""
        degree: dict[str, int] = {}
        for fact in self.facts:
            degree[fact.subject] = degree.get(fact.subject, 0) + 1
            degree[fact.object] = degree.get(fact.object, 0) + 1
        return sorted(degree.items(), key=lambda kv: -kv[1])[:top]

    def common_neighbors(self, left: str, right: str) -> list[str]:
        """Concepts related to both left and right (any predicate,
        either direction) -- shared context for comparisons."""
        def neighbors(term: str) -> set[str]:
            term_n = normalize_term(term)
            out = set()
            for fact in self.facts:
                if fact.subject == term_n:
                    out.add(fact.object)
                if fact.object == term_n:
                    out.add(fact.subject)
            return out
        return sorted(neighbors(left) & neighbors(right))

    def shortest_path_any(self, start: str, goal: str,
                          max_depth: int = 6) -> list[Fact] | None:
        """Shortest path over ALL predicates (undirected), unlike
        find_path which follows one predicate directionally."""
        start_n, goal_n = normalize_term(start), normalize_term(goal)
        if start_n == goal_n:
            return []
        queue: deque[tuple[str, list[Fact]]] = deque([(start_n, [])])
        seen = {start_n}
        while queue:
            node, path = queue.popleft()
            if len(path) >= max_depth:
                continue
            for fact in self.facts:
                if fact.subject == node:
                    nxt = fact.object
                elif fact.object == node:
                    nxt = fact.subject
                else:
                    continue
                if nxt == goal_n:
                    return path + [fact]
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append((nxt, path + [fact]))
        return None

    def connected_components(self) -> list[set[str]]:
        """Undirected connected components of the concept graph."""
        adjacency: dict[str, set[str]] = {}
        for fact in self.facts:
            adjacency.setdefault(fact.subject, set()).add(fact.object)
            adjacency.setdefault(fact.object, set()).add(fact.subject)
        components: list[set[str]] = []
        unseen = set(adjacency)
        while unseen:
            seed = unseen.pop()
            component, stack = {seed}, [seed]
            while stack:
                node = stack.pop()
                for nxt in adjacency.get(node, ()):
                    if nxt in unseen:
                        unseen.discard(nxt)
                        component.add(nxt)
                        stack.append(nxt)
            components.append(component)
        return sorted(components, key=len, reverse=True)

    def relationship_density(self) -> float:
        """Facts per concept (R-density input, measured not claimed)."""
        concepts = {f.subject for f in self.facts} | \
            {f.object for f in self.facts}
        return len(self.facts) / len(concepts) if concepts else 0.0

    def graph_metrics(self) -> dict:
        """Measured graph summary for NCI/reporting."""
        concepts = {f.subject for f in self.facts} | \
            {f.object for f in self.facts}
        return {
            "facts": len(self.facts),
            "concepts": len(concepts),
            "predicates": len({f.predicate for f in self.facts}),
            "density": round(self.relationship_density(), 3),
            "components": len(self.connected_components()),
            "top_concepts": self.degree_centrality(5),
        }

    # -- run 17 graph algorithms (A focus) -------------------------
    def relationship_path(self, start: str, goal: str,
                          predicates: Iterable[str] | None = None,
                          max_depth: int = 8) -> list[Fact] | None:
        """Shortest DIRECTED path over a chosen predicate set.

        Unlike find_path (one predicate) and shortest_path_any
        (undirected, all predicates), this follows edge direction
        over several typed relations, so a chain like
        plovdiv -located_in-> plovdiv_oblast -part_of-> bulgaria
        -member_of-> european_union is provable while the reverse
        direction correctly is not. predicates=None means every
        predicate, still directed.
        """
        start_n, goal_n = normalize_term(start), normalize_term(goal)
        if start_n == goal_n:
            return []
        allowed = None if predicates is None else {
            "_".join(p.strip().lower().split()) for p in predicates}
        adjacency: dict[str, list[Fact]] = {}
        for fact in self.facts:
            if allowed is None or fact.predicate in allowed:
                adjacency.setdefault(fact.subject, []).append(fact)
        queue: deque[tuple[str, list[Fact]]] = deque([(start_n, [])])
        seen = {start_n}
        while queue:
            node, path = queue.popleft()
            if len(path) >= max_depth:
                continue
            for fact in adjacency.get(node, ()):
                if fact.object == goal_n:
                    return path + [fact]
                if fact.object not in seen:
                    seen.add(fact.object)
                    queue.append((fact.object, path + [fact]))
        return None

    def transitive_closure(self, predicate: str = "is_a"
                           ) -> dict[str, set[str]]:
        """Full transitive closure of one predicate: every subject
        mapped to ALL concepts reachable from it (penguin ->
        {bird, flightless_bird, vertebrate, animal, ...}).
        Cycle-safe; subjects with no outgoing edge are omitted.
        """
        p = "_".join(predicate.strip().lower().split())
        adjacency: dict[str, set[str]] = {}
        for fact in self.facts:
            if fact.predicate == p:
                adjacency.setdefault(fact.subject, set()).add(fact.object)
        closure: dict[str, set[str]] = {}
        for subject in adjacency:
            reached: set[str] = set()
            stack = list(adjacency[subject])
            while stack:
                node = stack.pop()
                if node in reached:
                    continue
                reached.add(node)
                stack.extend(adjacency.get(node, ()))
            reached.discard(subject)
            closure[subject] = reached
        return closure

    def contradiction_scan(self) -> list[Contradiction]:
        """Whole-graph contradiction sweep (run 17).

        find_contradictions checks ONE incoming fact; this scans
        the stored graph itself for (a) negation pairs
        (is_a vs is_not_a, has vs has_not), (b) functional
        predicates with two different objects, and (c) is_a
        cycles (a is_a b is_a a), which no pairwise check sees.
        Each unordered conflict is reported once.
        """
        found: list[Contradiction] = []
        reported: set[tuple[str, str]] = set()

        def report(a: Fact, b: Fact, reason: str) -> None:
            key = tuple(sorted((a.id, b.id)))
            if key not in reported and a.id != b.id:
                reported.add(key)
                found.append(Contradiction(a, b, reason))

        by_triple = {f.triple(): f for f in self.facts}
        for fact in self.facts:
            negated = NEGATIONS.get(fact.predicate)
            if negated:
                other = by_triple.get(
                    (fact.subject, negated, fact.object))
                if other is not None:
                    report(fact, other,
                           f"'{fact.describe()}' contradicts "
                           f"'{other.describe()}'")
        functional: dict[tuple[str, str], list[Fact]] = {}
        for fact in self.facts:
            if fact.predicate in FUNCTIONAL_PREDICATES:
                functional.setdefault(
                    (fact.subject, fact.predicate), []).append(fact)
        for (subject, predicate), group in functional.items():
            objects = {f.object for f in group}
            if len(objects) > 1:
                first = group[0]
                for other in group[1:]:
                    if other.object != first.object:
                        report(first, other,
                               f"'{predicate}' is single-valued "
                               f"for {subject} but objects differ: "
                               f"{first.object} vs {other.object}")
        # is_a cycles: a subject reachable from itself.
        closure = self.transitive_closure("is_a")
        is_a_facts: dict[tuple[str, str], Fact] = {
            (f.subject, f.object): f for f in self.facts
            if f.predicate == "is_a"}
        for subject, reached in closure.items():
            # transitive_closure drops self; recompute reachability
            # of self through a direct neighbour instead.
            for fact in self.query(subject=subject, predicate="is_a"):
                if subject in closure.get(fact.object, set()):
                    back = is_a_facts.get((fact.object, subject))
                    report(fact, back or fact,
                           f"is_a cycle through {subject} and "
                           f"{fact.object}")
                    break
        return found
