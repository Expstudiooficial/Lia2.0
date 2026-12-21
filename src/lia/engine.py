"""LIA orchestrator: language -> intent -> knowledge/reasoning/templates
-> composition -> verification.

MCC cell: CELL-009 (Engine)
Honesty rule: unknown information produces an explicit admission plus a
clarifying question, never generic filler.
"""
from __future__ import annotations

import hashlib
import os
import threading
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .knowledge import KnowledgeBase, normalize_term
from .language import (LanguageProcessor, keywords, normalize,
                       slang_meaning, strip_fillers)
from .memory import Memory
from .planning import Planner
from .prediction import PredictionEngine
from .programming import (classify_code_request, detect_operation,
                          explain_generated_code, generate_program,
                          run_python_safely, simple_verified_script,
                          verify_function)
from .polish import polish_answer
from .reasoning import Effort, Reasoner
import os as _os
import time as _time
from .subagents import SubagentTeam, parse_subagents_command
from .skills import (SkillError, convert_units, describe_now,
                     evaluate_expression, format_number,
                     solve_linear_equation)
from .templates import (ScoredTemplate, TemplateStore, compose,
                        low_memory_enabled, verify_relevance)

DATA_DIR = Path(__file__).parent / "data"

# Slovak (diacritics-less) concept words -> English knowledge terms, so a
# Slovak question can reason over the same graph. Reverse map answers back.
SK_CONCEPTS = {
    "tucniak": "penguin", "vtak": "bird", "zviera": "animal",
    "pes": "dog", "macka": "cat", "cicavec": "mammal", "clovek": "human",
    "ryba": "fish", "zralok": "shark", "zaba": "frog", "strom": "tree",
    "rastlina": "plant", "kvet": "flower", "gravitacia": "gravity",
    "obloha": "sky", "modra": "blue", "modry": "blue", "pocasie": "weather",
    "veci": "things", "padaju": "fall", "pada": "fall",
    "voda": "water", "zem": "earth", "slnko": "sun", "mesiac": "moon",
    "dazd": "rain", "ohen": "fire", "kyslik": "oxygen",
    "pocitac": "computer", "slovensko": "slovakia",
    "slovenska": "slovakia", "francuzsko": "france",
    "francuzska": "france", "nemecko": "germany", "nemecka": "germany",
    "cesko": "czechia", "ceska": "czechia", "polsko": "poland",
    "polska": "poland", "madarsko": "hungary", "madarska": "hungary",
    "rakusko": "austria", "rakuska": "austria", "taliansko": "italy",
    "talianska": "italy", "spanielsko": "spain", "spanielska": "spain",
    "japonsko": "japan", "japonska": "japan", "cina": "china",
    "ciny": "china", "amerika": "united_states", "europa": "europe",
    "europy": "europe", "rieka": "river", "dunaj": "danube",
    "jazyk": "language", "slovencina": "slovak", "anglictina": "english",
    "mozog": "brain", "srdce": "heart", "telo": "body",
    "energia": "energy", "teplo": "heat", "svetlo": "light",
    "bunka": "cell", "atom": "atom", "elektrina": "electricity",
    "fotosynteza": "photosynthesis", "evolucia": "evolution",
    "krajina": "country", "mesto": "city", "kontinent": "continent",
    "planeta": "planet", "hviezda": "star", "organizmus": "organism",
    "psa": "dog", "macku": "cat", "tucniaka": "penguin",
    "mackou": "cat", "psom": "dog", "fotosyntezu": "photosynthesis",
    "gravitaciu": "gravity", "nebo": "sky", "modre": "blue",
    "vcela": "bee", "pavuk": "spider", "borovica": "pine",
    "oko": "eye", "ucho": "ear", "kridla": "wing",
    "vtaka": "bird", "zvieraťa": "animal", "zvierata": "animal",
    "slovensku": "slovakia", "europe": "europe", "bratislave": "bratislava",
    "kosiciach": "kosice", "tatrach": "tatras", "dunaji": "danube",
    "kon": "horse", "krava": "cow", "ovca": "sheep", "koza": "goat",
    "mys": "mouse", "vlk": "wolf", "liska": "fox", "zajac": "hare",
    "medved": "bear", "lev": "lion", "motyl": "butterfly",
    "mravec": "ant", "velryba": "whale", "sova": "owl", "orol": "eagle",
    "kacica": "duck", "sliepka": "chicken", "labut": "swan",
    "hora": "mountain", "les": "forest", "more": "sea",
    "jazero": "lake", "ostrov": "island", "pust": "desert",
    "kniha": "book", "skola": "school", "dom": "house",
    "auto": "car", "vlak": "train", "lietadlo": "airplane",
    "jedlo": "food", "chlieb": "bread", "mlieko": "milk",
    "cas": "time", "den": "day", "noc": "night", "rok": "year",
    "priatel": "friend", "rodina": "family", "dieta": "child",
    "muz": "man", "zena": "woman", "laska": "love",
    "pravda": "truth", "otazka": "question", "odpoved": "answer",
    "slovo": "word", "veta": "sentence", "cislo": "number",
    "farba": "color", "hudba": "music", "piesen": "song",
}
EN_CONCEPTS_SK: dict[str, str] = {}
for _sk, _en in SK_CONCEPTS.items():
    EN_CONCEPTS_SK.setdefault(_en, _sk)  # first (nominative) form wins

# Proper Slovak display forms (with diacritics) for common concepts.
SK_DISPLAY = {
    "bratislava": "Bratislava", "europe": "Európa", "tatras": "Tatry",
    "rain": "dážď", "cloud_formation": "tvorba oblakov",
    "water_vapor": "vodná para", "penguin": "tučniak",
    "animal": "zviera", "mammal": "cicavec", "dog": "pes",
    "cat": "mačka", "slovakia": "Slovensko", "france": "Francúzsko",
    "germany": "Nemecko", "czechia": "Česko", "poland": "Poľsko",
    "hungary": "Maďarsko", "austria": "Rakúsko", "italy": "Taliansko",
    "spain": "Španielsko", "japan": "Japonsko", "china": "Čína",
    "danube": "Dunaj", "gravity": "gravitácia", "water": "voda",
    "earth": "Zem", "sun": "Slnko", "moon": "Mesiac",
    "bird": "vták", "fish": "ryba", "tree": "strom",
    "plant": "rastlina", "flower": "kvet", "human": "človek",
    "computer": "počítač", "language": "jazyk", "slovak": "slovenčina",
    "english": "angličtina", "brain": "mozog", "heart": "srdce",
    "energy": "energia", "light": "svetlo", "cell": "bunka",
    "photosynthesis": "fotosyntéza", "river": "rieka",
    "mountain": "hora", "city": "mesto", "country": "krajina",
    "planet": "planéta", "star": "hviezda", "kosice": "Košice",
    "presov": "Prešov", "zilina": "Žilina", "nitra": "Nitra",
    "trnava": "Trnava", "trencin": "Trenčín", "martin": "Martin",
    "poprad": "Poprad", "banska_bystrica": "Banská Bystrica",
    "gerlachovsky_stit": "Gerlachovský štít", "vah": "Váh",
    "hron": "Hron", "morava": "Morava", "black_sea": "Čierne more",
}


def sk_name(term: str) -> str:
    return SK_DISPLAY.get(term, EN_CONCEPTS_SK.get(
        term, term.replace("_", " ")))


# Slovak <-> English word translations for "ako sa povie X po anglicky".
# Keys are diacritics-less Slovak, values English (and vice versa below).
SK_EN_TRANSLATIONS = {
    "pes": "dog", "macka": "cat", "kon": "horse", "krava": "cow",
    "ovca": "sheep", "koza": "goat", "mys": "mouse", "vlk": "wolf",
    "liska": "fox", "zajac": "hare", "medved": "bear", "lev": "lion",
    "tiger": "tiger", "slon": "elephant", "opica": "monkey",
    "vtak": "bird", "ryba": "fish", "zralok": "shark", "zaba": "frog",
    "had": "snake", "motyl": "butterfly", "vcela": "bee",
    "mravec": "ant", "pavuk": "spider", "tucniak": "penguin",
    "sova": "owl", "orol": "eagle", "kacica": "duck",
    "sliepka": "chicken", "strom": "tree", "kvet": "flower",
    "rastlina": "plant", "les": "forest", "hora": "mountain",
    "rieka": "river", "more": "sea", "jazero": "lake",
    "ostrov": "island", "voda": "water", "ohen": "fire",
    "zem": "earth", "slnko": "sun", "mesiac": "moon",
    "hviezda": "star", "planeta": "planet", "dazd": "rain",
    "sneh": "snow", "vietor": "wind", "oblak": "cloud",
    "dom": "house", "skola": "school", "mesto": "city",
    "krajina": "country", "cesta": "road", "most": "bridge",
    "auto": "car", "vlak": "train", "lietadlo": "airplane",
    "lod": "ship", "kniha": "book", "slovo": "word",
    "veta": "sentence", "jazyk": "language", "otazka": "question",
    "odpoved": "answer", "cislo": "number", "cas": "time",
    "den": "day", "noc": "night", "rok": "year", "dnes": "today",
    "zajtra": "tomorrow", "vcera": "yesterday", "clovek": "human",
    "muz": "man", "zena": "woman", "dieta": "child",
    "priatel": "friend", "rodina": "family", "matka": "mother",
    "otec": "father", "sestra": "sister", "brat": "brother",
    "srdce": "heart", "mozog": "brain", "telo": "body",
    "oko": "eye", "ucho": "ear", "ruka": "hand", "noha": "leg",
    "hlava": "head", "jedlo": "food", "chlieb": "bread",
    "mlieko": "milk", "jablko": "apple", "farba": "color",
    "hudba": "music", "piesen": "song", "laska": "love",
    "pravda": "truth", "vedomosti": "knowledge", "pamat": "memory",
    "pocitac": "computer", "funkcia": "function", "kod": "code",
    "chyba": "error", "priklad": "example", "gravitacia": "gravity",
    "energia": "energy", "svetlo": "light", "teplo": "heat",
    "kyslik": "oxygen", "bunka": "cell", "atom": "atom",
    "dakujem": "thank you", "prosim": "please", "ahoj": "hello",
    "dovidenia": "goodbye", "ano": "yes", "nie": "no",
}
EN_SK_TRANSLATIONS = {v: k for k, v in SK_EN_TRANSLATIONS.items()}

# Czech (diacritics-less) concept words -> English knowledge terms.
CS_CONCEPTS = {
    "tucnak": "penguin", "ptak": "bird", "zvire": "animal", "pes": "dog",
    "psa": "dog", "kocka": "cat", "kocku": "cat", "savec": "mammal",
    "clovek": "human", "ryba": "fish", "zralok": "shark", "zaba": "frog",
    "strom": "tree", "rostlina": "plant", "kvet": "flower",
    "gravitace": "gravity", "voda": "water", "zeme": "earth",
    "slunce": "sun", "mesic": "moon", "dest": "rain", "ohen": "fire",
    "kyslik": "oxygen", "pocitac": "computer", "slovensko": "slovakia",
    "slovenska": "slovakia", "francie": "france", "francii": "france",
    "nemecko": "germany", "nemecka": "germany", "cesko": "czechia",
    "ceska": "czechia", "polsko": "poland", "polska": "poland",
    "madarsko": "hungary", "madarska": "hungary", "rakousko": "austria",
    "rakouska": "austria", "italie": "italy", "spanelsko": "spain",
    "spanelska": "spain", "japonsko": "japan", "japonska": "japan",
    "cina": "china", "ciny": "china", "amerika": "united_states",
    "evropa": "europe", "evropy": "europe", "reka": "river",
    "dunaj": "danube", "jazyk": "language", "cestina": "czech",
    "anglictina": "english", "mozek": "brain", "srdce": "heart",
    "telo": "body", "energie": "energy", "teplo": "heat",
    "svetlo": "light", "bunka": "cell", "atom": "atom",
    "elektrina": "electricity", "fotosynteza": "photosynthesis",
    "fotosyntezu": "photosynthesis", "evoluce": "evolution",
    "zeme": "country", "mesto": "city", "kontinent": "continent",
    "planeta": "planet", "hvezda": "star", "organismus": "organism",
    "vcela": "bee", "pavouk": "spider", "borovice": "pine",
    "oko": "eye", "ucho": "ear", "kridla": "wing",
}
EN_CONCEPTS_CS: dict[str, str] = {}
for _cs, _en in CS_CONCEPTS.items():
    EN_CONCEPTS_CS.setdefault(_en, _cs)

# German (diacritics-less) concept words -> English knowledge terms.
DE_CONCEPTS = {
    "pinguin": "penguin", "pinguine": "penguin",
    "tiere": "animal", "hunde": "dog", "katzen": "cat", "vogel": "bird", "tier": "animal",
    "hund": "dog", "katze": "cat", "saugetier": "mammal",
    "saeugetier": "mammal", "mensch": "human", "fisch": "fish",
    "hai": "shark", "frosch": "frog", "baum": "tree",
    "pflanze": "plant", "blume": "flower", "schwerkraft": "gravity",
    "wasser": "water", "erde": "earth", "sonne": "sun", "mond": "moon",
    "regen": "rain", "feuer": "fire", "sauerstoff": "oxygen",
    "computer": "computer", "slowakei": "slovakia",
    "frankreich": "france", "deutschland": "germany",
    "osterreich": "austria", "oesterreich": "austria",
    "tschechien": "czechia", "polen": "poland", "ungarn": "hungary",
    "italien": "italy", "spanien": "spain", "japan": "japan",
    "china": "china", "amerika": "united_states", "europa": "europe",
    "fluss": "river", "donau": "danube", "sprache": "language",
    "deutsch": "german", "englisch": "english", "gehirn": "brain",
    "herz": "heart", "korper": "body", "koerper": "body",
    "energie": "energy", "warme": "heat", "waerme": "heat",
    "licht": "light", "zelle": "cell", "atom": "atom",
    "elektrizitat": "electricity", "photosynthese": "photosynthesis",
    "evolution": "evolution", "land": "country", "stadt": "city",
    "kontinent": "continent", "planet": "planet", "stern": "star",
    "organismus": "organism", "biene": "bee", "spinne": "spider",
    "kiefer": "pine", "auge": "eye", "ohr": "ear", "flugel": "wing",
    "fluegel": "wing", "pferd": "horse", "kuh": "cow",
    "schwein": "pig", "schaf": "sheep", "ziege": "goat",
    "maus": "mouse", "wolf": "wolf", "fuchs": "fox", "hase": "hare",
    "affe": "monkey", "elefant": "elephant", "lowe": "lion",
    "loewe": "lion", "tiger": "tiger", "schlange": "snake",
    "schmetterling": "butterfly", "ameise": "ant", "wal": "whale",
    "delfin": "dolphin", "eule": "owl", "adler": "eagle",
    "ente": "duck", "huhn": "chicken", "schwan": "swan",
    "merkur": "mercury", "venus": "venus", "mars": "mars",
    "jupiter": "jupiter", "saturn": "saturn", "uranus": "uranus",
    "neptun": "neptune", "schweiz": "switzerland",
    "niederlande": "netherlands", "belgien": "belgium",
    "danemark": "denmark", "daenemark": "denmark",
    "schweden": "sweden", "norwegen": "norway", "finnland": "finland",
    "griechenland": "greece", "kroatien": "croatia",
    "slowenien": "slovenia", "serbien": "serbia", "bulgarien": "bulgaria",
    "rumanien": "romania", "russland": "russia", "turkei": "turkey",
    "tuerkei": "turkey", "agypten": "egypt", "aegypten": "egypt",
    "brasilien": "brazil", "argentinien": "argentina",
    "australien": "australia", "neuseeland": "new_zealand",
    "kanada": "canada", "mexiko": "mexico", "indien": "india",
    "korea": "south_korea", "vietnam": "vietnam", "thailand": "thailand",
    "indonesien": "indonesia", "portugal": "portugal",
    "irland": "ireland", "island": "iceland", "estland": "estonia",
    "lettland": "latvia", "litauen": "lithuania", "malta": "malta",
    "zypern": "cyprus", "albanien": "albania", "ukraine": "ukraine",
    "weissrussland": "belarus", "georgien": "georgia",
    "armenien": "armenia", "israel": "israel", "iran": "iran",
    "irak": "iraq", "pakistan": "pakistan", "nepal": "nepal",
    "mongolei": "mongolia", "taiwan": "taiwan", "kambodscha": "cambodia",
    "malaysia": "malaysia", "singapur": "singapore",
    "philippinen": "philippines", "athen": "athens",
}
EN_CONCEPTS_DE: dict[str, str] = {}
for _de, _en in DE_CONCEPTS.items():
    EN_CONCEPTS_DE.setdefault(_en, _de)
# Prefer singular display forms over plurals.
EN_CONCEPTS_DE.update({"animal": "tier", "dog": "hund", "cat": "katze",
                       "penguin": "pinguin"})
# Display forms with proper German spelling for common answers.
DE_DISPLAY = {"frankreich": "Frankreich", "deutschland": "Deutschland",
              "osterreich": "Österreich", "slowakei": "Slowakei",
              "tschechien": "Tschechien", "polen": "Polen",
              "ungarn": "Ungarn", "italien": "Italien",
              "spanien": "Spanien", "japan": "Japan", "china": "China",
              "schweiz": "Schweiz", "pinguin": "Pinguin",
              "tier": "Tier", "vogel": "Vogel", "hund": "Hund",
              "katze": "Katze", "saugetier": "Säugetier"}

# Spanish (diacritics-less) concept words -> English knowledge terms.
ES_CONCEPTS = {
    "pinguino": "penguin", "pajaro": "bird", "animal": "animal",
    "perro": "dog", "gato": "cat", "mamifero": "mammal",
    "humano": "human", "hombre": "human", "pez": "fish",
    "tiburon": "shark", "rana": "frog", "arbol": "tree",
    "planta": "plant", "flor": "flower", "gravedad": "gravity",
    "agua": "water", "tierra": "earth", "sol": "sun", "luna": "moon",
    "lluvia": "rain", "fuego": "fire", "oxigeno": "oxygen",
    "ordenador": "computer", "computadora": "computer",
    "eslovakia": "slovakia", "eslovaquia": "slovakia",
    "francia": "france", "alemania": "germany", "chequia": "czechia",
    "polonia": "poland", "hungria": "hungary", "austria": "austria",
    "italia": "italy", "espana": "spain", "japon": "japan",
    "china": "china", "estados_unidos": "united_states",
    "europa": "europe", "rio": "river", "danubio": "danube",
    "idioma": "language", "espanol": "spanish", "ingles": "english",
    "cerebro": "brain", "corazon": "heart", "cuerpo": "body",
    "energia": "energy", "calor": "heat", "luz": "light",
    "celula": "cell", "atomo": "atom", "electricidad": "electricity",
    "fotosintesis": "photosynthesis", "evolucion": "evolution",
    "pais": "country", "ciudad": "city", "continente": "continent",
    "planeta": "planet", "estrella": "star", "organismo": "organism",
    "abeja": "bee", "arana": "spider", "pino": "pine", "ojo": "eye",
    "oreja": "ear", "ala": "wing", "caballo": "horse", "vaca": "cow",
    "oveja": "sheep", "cabra": "goat", "raton": "mouse", "lobo": "wolf",
    "zorro": "fox", "conejo": "hare", "oso": "bear", "leon": "lion",
    "mariposa": "butterfly", "hormiga": "ant", "ballena": "whale",
    "buho": "owl", "aguila": "eagle", "pato": "duck",
    "gallina": "chicken", "cisne": "swan", "montana": "mountain",
    "bosque": "forest", "mar": "sea", "lago": "lake", "isla": "island",
    "desierto": "desert", "libro": "book", "escuela": "school",
    "casa": "house", "coche": "car", "tren": "train", "avion": "airplane",
    "comida": "food", "pan": "bread", "leche": "milk", "tiempo": "time",
    "dia": "day", "noche": "night", "ano": "year", "amigo": "friend",
    "familia": "family", "nino": "child", "mujer": "woman",
    "amor": "love", "verdad": "truth", "pregunta": "question",
    "respuesta": "answer", "palabra": "word", "frase": "sentence",
    "numero": "number", "color": "color", "musica": "music",
    "cancion": "song", "mexico": "mexico", "argentina": "argentina",
    "chile": "chile", "peru": "peru", "colombia": "colombia",
    "venezuela": "venezuela", "ecuador": "ecuador", "bolivia": "bolivia",
    "paraguay": "paraguay", "uruguay": "uruguay", "cuba": "cuba",
    "guatemala": "guatemala", "honduras": "honduras",
    "nicaragua": "nicaragua", "panama": "panama",
    "costa_rica": "costa_rica", "brasil": "brazil", "portugal": "portugal",
    "grecia": "greece", "turquia": "turkey", "egipto": "egypt",
    "rusia": "russia", "ucrania": "ukraine", "canada": "canada",
    "australia": "australia", "india": "india", "corea": "south_korea",
    "mercurio": "mercury", "venus": "venus", "marte": "mars",
    "jupiter": "jupiter", "saturno": "saturn", "urano": "uranus",
    "neptuno": "neptune", "cielo": "sky", "nube": "cloud",
    "viento": "wind", "nieve": "snow", "hielo": "ice",
}
EN_CONCEPTS_ES: dict[str, str] = {}
for _es, _en in ES_CONCEPTS.items():
    EN_CONCEPTS_ES.setdefault(_en, _es)
ES_DISPLAY = {"spain": "España", "mexico": "México",
              "argentina": "Argentina", "france": "Francia",
              "germany": "Alemania", "slovakia": "Eslovaquia",
              "czechia": "Chequia", "europe": "Europa",
              "penguin": "pingüino", "bird": "pájaro", "dog": "perro",
              "cat": "gato", "mammal": "mamífero", "gravity": "gravedad",
              "rain": "lluvia", "madrid": "Madrid"}


def es_name(term: str) -> str:
    return ES_DISPLAY.get(term, EN_CONCEPTS_ES.get(
        term, term.replace("_", " ")))


# Spanish <-> English translations for "como se dice X en ingles".
ES_EN_TRANSLATIONS = {
    "perro": "dog", "gato": "cat", "caballo": "horse", "vaca": "cow",
    "oveja": "sheep", "cabra": "goat", "raton": "mouse", "lobo": "wolf",
    "zorro": "fox", "conejo": "rabbit", "oso": "bear", "leon": "lion",
    "tigre": "tiger", "elefante": "elephant", "mono": "monkey",
    "pajaro": "bird", "pez": "fish", "tiburon": "shark", "rana": "frog",
    "serpiente": "snake", "mariposa": "butterfly", "abeja": "bee",
    "hormiga": "ant", "arana": "spider", "pinguino": "penguin",
    "buho": "owl", "aguila": "eagle", "pato": "duck",
    "gallina": "chicken", "arbol": "tree", "flor": "flower",
    "planta": "plant", "bosque": "forest", "montana": "mountain",
    "rio": "river", "mar": "sea", "lago": "lake", "isla": "island",
    "agua": "water", "fuego": "fire", "tierra": "earth", "sol": "sun",
    "luna": "moon", "estrella": "star", "planeta": "planet",
    "lluvia": "rain", "nieve": "snow", "viento": "wind", "nube": "cloud",
    "casa": "house", "escuela": "school", "ciudad": "city",
    "pais": "country", "camino": "road", "puente": "bridge",
    "coche": "car", "tren": "train", "avion": "airplane",
    "barco": "ship", "libro": "book", "palabra": "word",
    "frase": "sentence", "idioma": "language", "pregunta": "question",
    "respuesta": "answer", "numero": "number", "tiempo": "time",
    "dia": "day", "noche": "night", "ano": "year", "hoy": "today",
    "manana": "tomorrow", "ayer": "yesterday", "hombre": "man",
    "mujer": "woman", "nino": "child", "amigo": "friend",
    "familia": "family", "madre": "mother", "padre": "father",
    "hermana": "sister", "hermano": "brother", "corazon": "heart",
    "cerebro": "brain", "cuerpo": "body", "ojo": "eye", "oreja": "ear",
    "mano": "hand", "pierna": "leg", "cabeza": "head",
    "comida": "food", "pan": "bread", "leche": "milk",
    "manzana": "apple", "color": "color", "musica": "music",
    "cancion": "song", "amor": "love", "verdad": "truth",
    "conocimiento": "knowledge", "memoria": "memory",
    "ordenador": "computer", "funcion": "function", "codigo": "code",
    "error": "error", "ejemplo": "example", "gravedad": "gravity",
    "energia": "energy", "luz": "light", "calor": "heat",
    "oxigeno": "oxygen", "celula": "cell", "atomo": "atom",
    "gracias": "thank you", "por favor": "please", "hola": "hello",
    "adios": "goodbye", "si": "yes", "no": "no",
}
EN_ES_TRANSLATIONS = {v: k for k, v in ES_EN_TRANSLATIONS.items()}


# French (diacritics-less) concept words -> English knowledge terms.
FR_CONCEPTS = {
    "pingouin": "penguin", "manchot": "penguin", "oiseau": "bird",
    "chien": "dog", "chat": "cat", "mammifere": "mammal",
    "humain": "human", "homme": "human", "poisson": "fish",
    "requin": "shark", "grenouille": "frog", "arbre": "tree",
    "plante": "plant", "fleur": "flower", "gravite": "gravity",
    "eau": "water", "terre": "earth", "soleil": "sun", "lune": "moon",
    "pluie": "rain", "feu": "fire", "oxygene": "oxygen",
    "ordinateur": "computer", "slovaquie": "slovakia",
    "france": "france", "allemagne": "germany", "tchequie": "czechia",
    "pologne": "poland", "hongrie": "hungary", "autriche": "austria",
    "italie": "italy", "espagne": "spain", "japon": "japan",
    "chine": "china", "etats_unis": "united_states",
    "europe": "europe", "riviere": "river", "fleuve": "river",
    "danube": "danube", "langue": "language", "francais": "french",
    "anglais": "english", "cerveau": "brain", "coeur": "heart",
    "corps": "body", "energie": "energy", "chaleur": "heat",
    "lumiere": "light", "cellule": "cell", "atome": "atom",
    "electricite": "electricity", "photosynthese": "photosynthesis",
    "evolution": "evolution", "pays": "country", "ville": "city",
    "continent": "continent", "planete": "planet", "etoile": "star",
    "organisme": "organism", "abeille": "bee", "araignee": "spider",
    "pin": "pine", "oeil": "eye", "oreille": "ear", "aile": "wing",
    "cheval": "horse", "vache": "cow", "mouton": "sheep",
    "chevre": "goat", "souris": "mouse", "loup": "wolf",
    "renard": "fox", "lievre": "hare", "ours": "bear", "lion": "lion",
    "papillon": "butterfly", "fourmi": "ant", "baleine": "whale",
    "hibou": "owl", "aigle": "eagle", "canard": "duck",
    "poule": "chicken", "cygne": "swan", "montagne": "mountain",
    "foret": "forest", "mer": "sea", "lac": "lake", "ile": "island",
    "desert": "desert", "livre": "book", "ecole": "school",
    "maison": "house", "voiture": "car", "train": "train",
    "avion": "airplane", "nourriture": "food", "pain": "bread",
    "lait": "milk", "temps": "time", "jour": "day", "nuit": "night",
    "annee": "year", "ami": "friend", "famille": "family",
    "enfant": "child", "femme": "woman", "amour": "love",
    "verite": "truth", "question": "question", "reponse": "answer",
    "mot": "word", "phrase": "sentence", "nombre": "number",
    "couleur": "color", "musique": "music", "chanson": "song",
    "belgique": "belgium", "suisse": "switzerland", "canada": "canada",
    "senegal": "senegal", "maroc": "morocco", "algerie": "algeria",
    "tunisie": "tunisia", "italie": "italy", "portugal": "portugal",
    "grece": "greece", "turquie": "turkey", "egypte": "egypt",
    "russie": "russia", "ukraine": "ukraine", "australie": "australia",
    "inde": "india", "coree": "south_korea", "mercure": "mercury",
    "venus": "venus", "mars": "mars", "jupiter": "jupiter",
    "saturne": "saturn", "uranus": "uranus", "neptune": "neptune",
    "ciel": "sky", "nuage": "cloud", "vent": "wind", "neige": "snow",
    "glace": "ice", "paris": "paris", "bratislava": "bratislava",
    "prague": "prague", "vienne": "vienna", "varsovie": "warsaw",
    "londres": "london", "bruxelles": "brussels", "berne": "bern",
    "afrique": "africa", "amerique": "america", "asie": "asia",
    "oceanie": "oceania",
}
EN_CONCEPTS_FR: dict[str, str] = {}
for _fr, _en in FR_CONCEPTS.items():
    EN_CONCEPTS_FR.setdefault(_en, _fr)
FR_DISPLAY = {"france": "la France", "germany": "l'Allemagne",
              "slovakia": "la Slovaquie", "czechia": "la Tchéquie",
              "europe": "l'Europe", "penguin": "le pingouin",
              "bird": "l'oiseau", "dog": "le chien", "cat": "le chat",
              "mammal": "le mammifère", "gravity": "la gravité",
              "rain": "la pluie", "paris": "Paris",
              "spain": "l'Espagne", "belgium": "la Belgique",
              "switzerland": "la Suisse", "canada": "le Canada",
              "africa": "l'Afrique", "senegal": "le Sénégal",
              "pari": "Paris"}


def fr_name(term: str) -> str:
    return FR_DISPLAY.get(term, EN_CONCEPTS_FR.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


# French <-> English translations for "comment dit-on X en anglais".
FR_EN_TRANSLATIONS = {
    "chien": "dog", "chat": "cat", "cheval": "horse", "vache": "cow",
    "mouton": "sheep", "chevre": "goat", "cochon": "pig",
    "lapin": "rabbit", "ours": "bear", "lion": "lion",
    "tigre": "tiger", "elephant": "elephant", "singe": "monkey",
    "oiseau": "bird", "poisson": "fish", "requin": "shark",
    "grenouille": "frog", "serpent": "snake", "papillon": "butterfly",
    "abeille": "bee", "fourmi": "ant", "araignee": "spider",
    "pingouin": "penguin", "manchot": "penguin", "hibou": "owl",
    "aigle": "eagle", "canard": "duck", "poule": "chicken",
    "arbre": "tree", "fleur": "flower", "plante": "plant",
    "foret": "forest", "montagne": "mountain", "riviere": "river",
    "mer": "sea", "lac": "lake", "ile": "island", "eau": "water",
    "feu": "fire", "terre": "earth", "soleil": "sun", "lune": "moon",
    "etoile": "star", "planete": "planet", "pluie": "rain",
    "neige": "snow", "vent": "wind", "nuage": "cloud",
    "maison": "house", "ecole": "school", "ville": "city",
    "pays": "country", "route": "road", "pont": "bridge",
    "voiture": "car", "train": "train", "avion": "airplane",
    "bateau": "ship", "livre": "book", "mot": "word",
    "phrase": "sentence", "langue": "language", "question": "question",
    "reponse": "answer", "nombre": "number", "temps": "time",
    "jour": "day", "nuit": "night", "annee": "year",
    "aujourd'hui": "today", "demain": "tomorrow", "hier": "yesterday",
    "homme": "man", "femme": "woman", "enfant": "child",
    "ami": "friend", "famille": "family", "mere": "mother",
    "pere": "father", "soeur": "sister", "frere": "brother",
    "coeur": "heart", "cerveau": "brain", "corps": "body",
    "oeil": "eye", "oreille": "ear", "main": "hand", "jambe": "leg",
    "tete": "head", "nourriture": "food", "pain": "bread",
    "lait": "milk", "pomme": "apple", "couleur": "color",
    "musique": "music", "chanson": "song", "amour": "love",
    "verite": "truth", "connaissance": "knowledge",
    "memoire": "memory", "ordinateur": "computer",
    "fonction": "function", "code": "code", "erreur": "error",
    "exemple": "example", "gravite": "gravity", "energie": "energy",
    "lumiere": "light", "chaleur": "heat", "oxygene": "oxygen",
    "cellule": "cell", "atome": "atom", "merci": "thank you",
    "bonjour": "hello", "oui": "yes", "non": "no",
}
EN_FR_TRANSLATIONS = {v: k for k, v in FR_EN_TRANSLATIONS.items()}


# Italian (diacritics-less) concept words -> English knowledge terms.
IT_CONCEPTS = {
    "pinguino": "penguin", "uccello": "bird", "cane": "dog",
    "gatto": "cat", "mammifero": "mammal", "umano": "human",
    "uomo": "human", "pesce": "fish", "squalo": "shark",
    "rana": "frog", "albero": "tree", "pianta": "plant",
    "fiore": "flower", "gravita": "gravity", "acqua": "water",
    "terra": "earth", "sole": "sun", "luna": "moon",
    "pioggia": "rain", "fuoco": "fire", "ossigeno": "oxygen",
    "computer": "computer", "slovacchia": "slovakia",
    "francia": "france", "germania": "germany", "cechia": "czechia",
    "polonia": "poland", "ungheria": "hungary", "austria": "austria",
    "italia": "italy", "spagna": "spain", "giappone": "japan",
    "cina": "china", "stati_uniti": "united_states",
    "europa": "europe", "fiume": "river", "danubio": "danube",
    "lingua": "language", "italiano": "italian", "inglese": "english",
    "cervello": "brain", "cuore": "heart", "corpo": "body",
    "energia": "energy", "calore": "heat", "luce": "light",
    "cellula": "cell", "atomo": "atom", "elettricita": "electricity",
    "fotosintesi": "photosynthesis", "evoluzione": "evolution",
    "paese": "country", "citta": "city", "continente": "continent",
    "pianeta": "planet", "stella": "star", "organismo": "organism",
    "ape": "bee", "ragno": "spider", "pino": "pine",
    "occhio": "eye", "orecchio": "ear", "ala": "wing",
    "cavallo": "horse", "mucca": "cow", "pecora": "sheep",
    "capra": "goat", "topo": "mouse", "lupo": "wolf",
    "volpe": "fox", "lepre": "hare", "orso": "bear", "leone": "lion",
    "farfalla": "butterfly", "formica": "ant", "balena": "whale",
    "gufo": "owl", "aquila": "eagle", "anatra": "duck",
    "gallina": "chicken", "cigno": "swan", "montagna": "mountain",
    "foresta": "forest", "mare": "sea", "lago": "lake",
    "isola": "island", "deserto": "desert", "libro": "book",
    "scuola": "school", "casa": "house", "macchina": "car",
    "treno": "train", "aereo": "airplane", "cibo": "food",
    "pane": "bread", "latte": "milk", "tempo": "time",
    "giorno": "day", "notte": "night", "anno": "year",
    "amico": "friend", "famiglia": "family", "bambino": "child",
    "donna": "woman", "amore": "love", "verita": "truth",
    "domanda": "question", "risposta": "answer", "parola": "word",
    "frase": "sentence", "numero": "number", "colore": "color",
    "musica": "music", "canzone": "song", "belgio": "belgium",
    "svizzera": "switzerland", "canada": "canada", "portogallo": "portugal",
    "grecia": "greece", "turchia": "turkey", "egitto": "egypt",
    "russia": "russia", "ucraina": "ukraine", "australia": "australia",
    "india": "india", "corea": "south_korea", "mercurio": "mercury",
    "venere": "venus", "marte": "mars", "giove": "jupiter",
    "saturno": "saturn", "urano": "uranus", "nettuno": "neptune",
    "cielo": "sky", "nuvola": "cloud", "vento": "wind",
    "neve": "snow", "ghiaccio": "ice", "roma": "rome",
    "parigi": "paris", "bratislava": "bratislava", "praga": "prague",
    "vienna": "vienna", "varsavia": "warsaw", "londra": "london",
    "bruxelles": "brussels", "berna": "bern", "africa": "africa",
    "america": "america", "asia": "asia", "oceania": "oceania",
    "animale": "animal", "blu": "blue", "rosso": "red",
    "verde": "green", "bianco": "white", "nero": "black",
    "giallo": "yellow",
}
EN_CONCEPTS_IT: dict[str, str] = {}
for _it, _en in IT_CONCEPTS.items():
    EN_CONCEPTS_IT.setdefault(_en, _it)
IT_DISPLAY = {"italy": "l'Italia", "france": "la Francia",
              "germany": "la Germania", "slovakia": "la Slovacchia",
              "czechia": "la Cechia", "europe": "l'Europa",
              "penguin": "il pinguino", "bird": "l'uccello",
              "dog": "il cane", "cat": "il gatto",
              "mammal": "il mammifero", "gravity": "la gravità",
              "rain": "la pioggia", "rome": "Roma", "paris": "Parigi",
              "spain": "la Spagna", "belgium": "il Belgio",
              "switzerland": "la Svizzera", "canada": "il Canada",
              "africa": "l'Africa", "sky": "il cielo"}


def it_name(term: str) -> str:
    return IT_DISPLAY.get(term, EN_CONCEPTS_IT.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


# Italian <-> English translations for "come si dice X in inglese".
IT_EN_TRANSLATIONS = {
    "cane": "dog", "gatto": "cat", "cavallo": "horse", "mucca": "cow",
    "pecora": "sheep", "capra": "goat", "maiale": "pig",
    "coniglio": "rabbit", "orso": "bear", "leone": "lion",
    "tigre": "tiger", "elefante": "elephant", "scimmia": "monkey",
    "uccello": "bird", "pesce": "fish", "squalo": "shark",
    "rana": "frog", "serpente": "snake", "farfalla": "butterfly",
    "ape": "bee", "formica": "ant", "ragno": "spider",
    "pinguino": "penguin", "gufo": "owl", "aquila": "eagle",
    "anatra": "duck", "gallina": "chicken", "albero": "tree",
    "fiore": "flower", "pianta": "plant", "foresta": "forest",
    "montagna": "mountain", "fiume": "river", "mare": "sea",
    "lago": "lake", "isola": "island", "acqua": "water",
    "fuoco": "fire", "terra": "earth", "sole": "sun", "luna": "moon",
    "stella": "star", "pianeta": "planet", "pioggia": "rain",
    "neve": "snow", "vento": "wind", "nuvola": "cloud",
    "casa": "house", "scuola": "school", "citta": "city",
    "paese": "country", "strada": "road", "ponte": "bridge",
    "macchina": "car", "treno": "train", "aereo": "airplane",
    "nave": "ship", "libro": "book", "parola": "word",
    "frase": "sentence", "lingua": "language", "domanda": "question",
    "risposta": "answer", "numero": "number", "tempo": "time",
    "giorno": "day", "notte": "night", "anno": "year",
    "oggi": "today", "domani": "tomorrow", "ieri": "yesterday",
    "uomo": "man", "donna": "woman", "bambino": "child",
    "amico": "friend", "famiglia": "family", "madre": "mother",
    "padre": "father", "sorella": "sister", "fratello": "brother",
    "cuore": "heart", "cervello": "brain", "corpo": "body",
    "occhio": "eye", "orecchio": "ear", "mano": "hand",
    "gamba": "leg", "testa": "head", "cibo": "food", "pane": "bread",
    "latte": "milk", "mela": "apple", "colore": "color",
    "musica": "music", "canzone": "song", "amore": "love",
    "verita": "truth", "conoscenza": "knowledge",
    "memoria": "memory", "computer": "computer",
    "funzione": "function", "codice": "code", "errore": "error",
    "esempio": "example", "gravita": "gravity", "energia": "energy",
    "luce": "light", "calore": "heat", "ossigeno": "oxygen",
    "cellula": "cell", "atomo": "atom", "grazie": "thank you",
    "ciao": "hello", "si": "yes", "no": "no",
}
EN_IT_TRANSLATIONS = {v: k for k, v in IT_EN_TRANSLATIONS.items()}


# Polish (diacritics-less) concept words -> English knowledge terms,
# including common inflected forms (kotem = "with a cat", Polski =
# "of Poland") so Polish questions reason over the same graph.
PL_CONCEPTS = {
    "pingwin": "penguin", "ptak": "bird", "zwierze": "animal",
    "pies": "dog", "psa": "dog", "psem": "dog", "kot": "cat",
    "kota": "cat", "kotem": "cat", "ssak": "mammal", "ssakiem": "mammal",
    "czlowiek": "human", "ryba": "fish", "rekin": "shark",
    "zaba": "frog", "drzewo": "tree", "roslina": "plant",
    "kwiat": "flower", "grawitacja": "gravity", "grawitacje": "gravity",
    "niebo": "sky", "niebieskie": "blue", "niebieski": "blue",
    "woda": "water", "ziemia": "earth", "slonce": "sun",
    "ksiezyc": "moon", "deszcz": "rain", "ogien": "fire",
    "tlen": "oxygen", "komputer": "computer", "slowacja": "slovakia",
    "slowacji": "slovakia", "francja": "france", "francji": "france",
    "niemcy": "germany", "niemiec": "germany", "czechy": "czechia",
    "czech": "czechia", "polska": "poland", "polski": "poland",
    "polskiej": "poland", "polsce": "poland", "wegry": "hungary",
    "wegier": "hungary", "austria": "austria", "austrii": "austria",
    "wlochy": "italy", "wloch": "italy", "hiszpania": "spain",
    "hiszpanii": "spain", "japonia": "japan", "japonii": "japan",
    "chiny": "china", "chin": "china", "ameryka": "united_states",
    "europa": "europe", "europie": "europe", "europy": "europe",
    "rzeka": "river", "dunaj": "danube", "wisla": "vistula",
    "jezyk": "language", "polski_jezyk": "polish",
    "angielski": "english", "mozg": "brain", "serce": "heart",
    "cialo": "body", "energia": "energy", "cieplo": "heat",
    "swiatlo": "light", "komorka": "cell", "atom": "atom",
    "elektrycznosc": "electricity", "fotosynteza": "photosynthesis",
    "fotosynteze": "photosynthesis", "ewolucja": "evolution",
    "kraj": "country", "miasto": "city", "kontynent": "continent",
    "planeta": "planet", "gwiazda": "star", "organizm": "organism",
    "pszczola": "bee", "pajak": "spider", "sosna": "pine",
    "oko": "eye", "ucho": "ear", "skrzydlo": "wing", "kon": "horse",
    "krowa": "cow", "owca": "sheep", "koza": "goat", "mysz": "mouse",
    "wilk": "wolf", "lis": "fox", "zajac": "hare",
    "niedzwiedz": "bear", "lew": "lion", "motyl": "butterfly",
    "mrowka": "ant", "wieloryb": "whale", "sowa": "owl",
    "orzel": "eagle", "kaczka": "duck", "kura": "chicken",
    "labedz": "swan", "gora": "mountain", "las": "forest",
    "morze": "sea", "jezioro": "lake", "wyspa": "island",
    "pustynia": "desert", "ksiazka": "book", "szkola": "school",
    "dom": "house", "samochod": "car", "pociag": "train",
    "samolot": "airplane", "jedzenie": "food", "chleb": "bread",
    "mleko": "milk", "czas": "time", "dzien": "day", "noc": "night",
    "rok": "year", "przyjaciel": "friend", "rodzina": "family",
    "dziecko": "child", "mezczyzna": "man", "kobieta": "woman",
    "milosc": "love", "prawda": "truth", "pytanie": "question",
    "odpowiedz": "answer", "slowo": "word", "zdanie": "sentence",
    "liczba": "number", "kolor": "color", "muzyka": "music",
    "piosenka": "song", "niebo": "sky", "niebieskie": "blue",
    "warszawa": "warsaw", "krakow": "krakow", "bratyslawa": "bratislava",
    "praga": "prague", "wieden": "vienna", "rzym": "rome",
    "paryz": "paris", "londyn": "london", "berlin": "berlin",
    "baltyk": "baltic_sea", "tatry": "tatras", "odra": "oder",
}
EN_CONCEPTS_PL: dict[str, str] = {}
for _pl, _en in PL_CONCEPTS.items():
    EN_CONCEPTS_PL.setdefault(_en, _pl)
PL_DISPLAY = {"poland": "Polska", "slovakia": "Słowacja",
              "czechia": "Czechy", "germany": "Niemcy",
              "france": "Francja", "italy": "Włochy",
              "spain": "Hiszpania", "hungary": "Węgry",
              "austria": "Austria", "japan": "Japonia",
              "china": "Chiny", "europe": "Europa",
              "warsaw": "Warszawa", "krakow": "Kraków",
              "bratislava": "Bratysława", "prague": "Praga",
              "vienna": "Wiedeń", "rome": "Rzym", "paris": "Paryż",
              "london": "Londyn", "penguin": "pingwin",
              "bird": "ptak", "dog": "pies", "cat": "kot",
              "mammal": "ssak", "gravity": "grawitacja",
              "rain": "deszcz", "sky": "niebo",
              "photosynthesis": "fotosynteza", "danube": "Dunaj",
              "vistula": "Wisła", "baltic_sea": "Morze Bałtyckie",
              "tatras": "Tatry", "oder": "Odra"}


def pl_name(term: str) -> str:
    return PL_DISPLAY.get(term, EN_CONCEPTS_PL.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


# Polish <-> English translations for "jak sie mowi X po angielsku".
PL_EN_TRANSLATIONS = {
    "pies": "dog", "kot": "cat", "kon": "horse", "krowa": "cow",
    "owca": "sheep", "koza": "goat", "swinia": "pig",
    "krolik": "rabbit", "niedzwiedz": "bear", "lew": "lion",
    "tygrys": "tiger", "slon": "elephant", "malpa": "monkey",
    "ptak": "bird", "ryba": "fish", "rekin": "shark", "zaba": "frog",
    "waz": "snake", "motyl": "butterfly", "pszczola": "bee",
    "mrowka": "ant", "pajak": "spider", "pingwin": "penguin",
    "sowa": "owl", "orzel": "eagle", "kaczka": "duck",
    "kura": "chicken", "drzewo": "tree", "kwiat": "flower",
    "roslina": "plant", "las": "forest", "gora": "mountain",
    "rzeka": "river", "morze": "sea", "jezioro": "lake",
    "wyspa": "island", "woda": "water", "ogien": "fire",
    "ziemia": "earth", "slonce": "sun", "ksiezyc": "moon",
    "gwiazda": "star", "planeta": "planet", "deszcz": "rain",
    "snieg": "snow", "wiatr": "wind", "chmura": "cloud",
    "dom": "house", "szkola": "school", "miasto": "city",
    "kraj": "country", "droga": "road", "most": "bridge",
    "samochod": "car", "pociag": "train", "samolot": "airplane",
    "statek": "ship", "ksiazka": "book", "slowo": "word",
    "zdanie": "sentence", "jezyk": "language", "pytanie": "question",
    "odpowiedz": "answer", "liczba": "number", "czas": "time",
    "dzien": "day", "noc": "night", "rok": "year",
    "dzisiaj": "today", "jutro": "tomorrow", "wczoraj": "yesterday",
    "mezczyzna": "man", "kobieta": "woman", "dziecko": "child",
    "przyjaciel": "friend", "rodzina": "family", "matka": "mother",
    "ojciec": "father", "siostra": "sister", "brat": "brother",
    "serce": "heart", "mozg": "brain", "cialo": "body",
    "oko": "eye", "ucho": "ear", "reka": "hand", "noga": "leg",
    "glowa": "head", "jedzenie": "food", "chleb": "bread",
    "mleko": "milk", "jablko": "apple", "kolor": "color",
    "muzyka": "music", "piosenka": "song", "milosc": "love",
    "prawda": "truth", "wiedza": "knowledge", "pamiec": "memory",
    "komputer": "computer", "funkcja": "function", "kod": "code",
    "blad": "error", "przyklad": "example", "grawitacja": "gravity",
    "energia": "energy", "swiatlo": "light", "cieplo": "heat",
    "tlen": "oxygen", "komorka": "cell", "atom": "atom",
    "dziekuje": "thank you", "czesc": "hello", "tak": "yes",
    "nie": "no",
}
EN_PL_TRANSLATIONS = {v: k for k, v in PL_EN_TRANSLATIONS.items()}

# Portuguese (diacritics-less) concept words -> English knowledge terms.
PT_CONCEPTS = {
    "pinguim": "penguin", "ave": "bird", "passaro": "bird",
    "animal": "animal", "cao": "dog", "gato": "cat",
    "mamifero": "mammal", "humano": "human", "peixe": "fish",
    "tubarao": "shark", "ra": "frog", "arvore": "tree",
    "planta": "plant", "flor": "flower", "gravidade": "gravity",
    "agua": "water", "terra": "earth", "sol": "sun", "lua": "moon",
    "chuva": "rain", "fogo": "fire", "oxigenio": "oxygen",
    "computador": "computer", "portugal": "portugal",
    "eslovaquia": "slovakia", "franca": "france",
    "alemanha": "germany", "chequia": "czechia",
    "polonia": "poland", "hungria": "hungary", "austria": "austria",
    "italia": "italy", "espanha": "spain", "japao": "japan",
    "china": "china", "america": "united_states",
    "europa": "europe", "rio": "river", "danubio": "danube",
    "tejo": "tagus", "douro": "douro", "lingua": "language",
    "portugues": "portuguese", "ingles": "english",
    "cerebro": "brain", "coracao": "heart", "corpo": "body",
    "energia": "energy", "calor": "heat", "luz": "light",
    "celula": "cell", "atomo": "atom", "eletricidade": "electricity",
    "fotossintese": "photosynthesis", "evolucao": "evolution",
    "pais": "country", "cidade": "city", "continente": "continent",
    "planeta": "planet", "estrela": "star", "organismo": "organism",
    "abelha": "bee", "aranha": "spider", "pinheiro": "pine",
    "olho": "eye", "orelha": "ear", "asa": "wing", "cavalo": "horse",
    "vaca": "cow", "ovelha": "sheep", "cabra": "goat", "rato": "mouse",
    "lobo": "wolf", "raposa": "fox", "coelho": "rabbit",
    "urso": "bear", "leao": "lion", "borboleta": "butterfly",
    "formiga": "ant", "baleia": "whale", "coruja": "owl",
    "aguia": "eagle", "pato": "duck", "galinha": "chicken",
    "cisne": "swan", "montanha": "mountain", "floresta": "forest",
    "mar": "sea", "lago": "lake", "ilha": "island",
    "deserto": "desert", "livro": "book", "escola": "school",
    "casa": "house", "carro": "car", "comboio": "train",
    "aviao": "airplane", "comida": "food", "pao": "bread",
    "leite": "milk", "tempo": "time", "dia": "day", "noite": "night",
    "ano": "year", "amigo": "friend", "familia": "family",
    "crianca": "child", "homem": "man", "mulher": "woman",
    "amor": "love", "verdade": "truth", "pergunta": "question",
    "resposta": "answer", "palavra": "word", "frase": "sentence",
    "numero": "number", "cor": "color", "musica": "music",
    "cancao": "song", "ceu": "sky", "azul": "blue",
    "lisboa": "lisbon", "porto": "porto", "bratislava": "bratislava",
    "praga": "prague", "viena": "vienna", "roma": "rome",
    "paris": "paris", "londres": "london", "berlim": "berlin",
    "varsovia": "warsaw", "atlantico": "atlantic_ocean",
    "acores": "azores", "madeira": "madeira",
}
EN_CONCEPTS_PT: dict[str, str] = {}
for _pt, _en in PT_CONCEPTS.items():
    EN_CONCEPTS_PT.setdefault(_en, _pt)
PT_DISPLAY = {"portugal": "Portugal", "slovakia": "a Eslováquia",
              "czechia": "a Chéquia", "germany": "a Alemanha",
              "france": "a França", "italy": "a Itália",
              "spain": "a Espanha", "hungary": "a Hungria",
              "austria": "a Áustria", "japan": "o Japão",
              "china": "a China", "europe": "a Europa",
              "lisbon": "Lisboa", "porto": "o Porto",
              "bratislava": "Bratislava", "prague": "Praga",
              "vienna": "Viena", "rome": "Roma", "paris": "Paris",
              "london": "Londres", "berlin": "Berlim",
              "warsaw": "Varsóvia", "penguin": "pinguim",
              "bird": "ave", "dog": "cão", "cat": "gato",
              "mammal": "mamífero", "gravity": "gravidade",
              "rain": "chuva", "sky": "céu",
              "photosynthesis": "fotossíntese",
              "danube": "Danúbio", "tagus": "Tejo",
              "atlantic_ocean": "oceano Atlântico"}


def pt_name(term: str) -> str:
    return PT_DISPLAY.get(term, EN_CONCEPTS_PT.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


PT_EN_TRANSLATIONS = {
    "cao": "dog", "gato": "cat", "cavalo": "horse", "vaca": "cow",
    "ovelha": "sheep", "cabra": "goat", "porco": "pig",
    "coelho": "rabbit", "urso": "bear", "leao": "lion",
    "tigre": "tiger", "elefante": "elephant", "macaco": "monkey",
    "ave": "bird", "peixe": "fish", "tubarao": "shark", "ra": "frog",
    "serpente": "snake", "borboleta": "butterfly", "abelha": "bee",
    "formiga": "ant", "aranha": "spider", "pinguim": "penguin",
    "coruja": "owl", "aguia": "eagle", "pato": "duck",
    "galinha": "chicken", "arvore": "tree", "flor": "flower",
    "planta": "plant", "floresta": "forest", "montanha": "mountain",
    "rio": "river", "mar": "sea", "lago": "lake", "ilha": "island",
    "agua": "water", "fogo": "fire", "terra": "earth", "sol": "sun",
    "lua": "moon", "estrela": "star", "planeta": "planet",
    "chuva": "rain", "neve": "snow", "vento": "wind",
    "nuvem": "cloud", "casa": "house", "escola": "school",
    "cidade": "city", "pais": "country", "estrada": "road",
    "ponte": "bridge", "carro": "car", "comboio": "train",
    "aviao": "airplane", "navio": "ship", "livro": "book",
    "palavra": "word", "frase": "sentence", "lingua": "language",
    "pergunta": "question", "resposta": "answer", "numero": "number",
    "tempo": "time", "dia": "day", "noite": "night", "ano": "year",
    "hoje": "today", "amanha": "tomorrow", "ontem": "yesterday",
    "homem": "man", "mulher": "woman", "crianca": "child",
    "amigo": "friend", "familia": "family", "mae": "mother",
    "pai": "father", "irma": "sister", "irmao": "brother",
    "coracao": "heart", "cerebro": "brain", "corpo": "body",
    "olho": "eye", "orelha": "ear", "mao": "hand", "perna": "leg",
    "cabeca": "head", "comida": "food", "pao": "bread",
    "leite": "milk", "maca": "apple", "cor": "color",
    "musica": "music", "cancao": "song", "amor": "love",
    "verdade": "truth", "conhecimento": "knowledge",
    "memoria": "memory", "computador": "computer",
    "funcao": "function", "codigo": "code", "erro": "error",
    "exemplo": "example", "gravidade": "gravity",
    "energia": "energy", "luz": "light", "calor": "heat",
    "oxigenio": "oxygen", "celula": "cell", "atomo": "atom",
    "obrigado": "thank you", "ola": "hello", "sim": "yes",
    "nao": "no",
}
EN_PT_TRANSLATIONS = {v: k for k, v in PT_EN_TRANSLATIONS.items()}


# Dutch (diacritics-less) concept words -> English knowledge terms,
# including common plurals (katten, honden, vogels, kinderen) so
# Dutch questions reason over the same graph.
NL_CONCEPTS = {
    "pinguin": "penguin", "pinguins": "penguin", "vogel": "bird",
    "vogels": "bird", "dier": "animal", "dieren": "animal",
    "hond": "dog", "honden": "dog", "kat": "cat", "katten": "cat",
    "zoogdier": "mammal", "zoogdieren": "mammal", "mens": "human",
    "mensen": "human", "vis": "fish", "vissen": "fish",
    "haai": "shark", "kikker": "frog", "boom": "tree",
    "bomen": "tree", "plant": "plant", "planten": "plant",
    "bloem": "flower", "bloemen": "flower",
    "zwaartekracht": "gravity", "water": "water", "aarde": "earth",
    "zon": "sun", "maan": "moon", "regen": "rain", "vuur": "fire",
    "zuurstof": "oxygen", "computer": "computer",
    "nederland": "netherlands", "belgie": "belgium",
    "duitsland": "germany", "frankrijk": "france",
    "slowakije": "slovakia", "tsjechie": "czechia",
    "polen": "poland", "hongarije": "hungary",
    "oostenrijk": "austria", "italie": "italy", "spanje": "spain",
    "portugal": "portugal", "japan": "japan", "china": "china",
    "engeland": "united_kingdom", "amerika": "united_states",
    "europa": "europe", "rivier": "river", "rijn": "rhine",
    "maas": "meuse", "waal": "waal", "ijssel": "ijssel",
    "schelde": "scheldt", "ijsselmeer": "ijsselmeer",
    "noordzee": "north_sea", "taal": "language",
    "nederlands": "dutch", "engels": "english", "duits": "german",
    "frans": "french", "hersenen": "brain", "hart": "heart",
    "lichaam": "body", "energie": "energy", "warmte": "heat",
    "licht": "light", "geluid": "sound", "cel": "cell",
    "atoom": "atom", "elektriciteit": "electricity",
    "fotosynthese": "photosynthesis", "evolutie": "evolution",
    "land": "country", "landen": "country", "stad": "city",
    "steden": "city", "continent": "continent",
    "planeet": "planet", "ster": "star", "organisme": "organism",
    "bij": "bee", "spin": "spider", "den": "pine", "oog": "eye",
    "oor": "ear", "vleugel": "wing", "paard": "horse",
    "paarden": "horse", "koe": "cow", "schaap": "sheep",
    "geit": "goat", "muis": "mouse", "wolf": "wolf", "vos": "fox",
    "konijn": "rabbit", "beer": "bear", "leeuw": "lion",
    "vlinder": "butterfly", "mier": "ant", "walvis": "whale",
    "uil": "owl", "adelaar": "eagle", "eend": "duck",
    "kip": "chicken", "zwaan": "swan", "berg": "mountain",
    "bergen": "mountain", "bos": "forest", "zee": "sea",
    "meer": "lake", "eiland": "island", "woestijn": "desert",
    "boek": "book", "boeken": "book", "school": "school",
    "huis": "house", "huizen": "house", "auto": "car",
    "trein": "train", "vliegtuig": "airplane", "eten": "food",
    "brood": "bread", "melk": "milk", "tijd": "time", "dag": "day",
    "dagen": "day", "nacht": "night", "nachten": "night",
    "jaar": "year", "vriend": "friend", "familie": "family",
    "kind": "child", "kinderen": "child", "man": "man",
    "mannen": "man", "vrouw": "woman", "vrouwen": "woman",
    "liefde": "love", "waarheid": "truth", "vraag": "question",
    "antwoord": "answer", "woord": "word", "zin": "sentence",
    "getal": "number", "getallen": "number", "kleur": "color",
    "muziek": "music", "lied": "song", "hemel": "sky",
    "lucht": "air", "blauw": "blue", "hoofdstad": "capital",
    "provincie": "province", "amsterdam": "amsterdam",
    "rotterdam": "rotterdam", "utrecht": "utrecht",
    "eindhoven": "eindhoven", "groningen": "groningen",
    "maastricht": "maastricht", "haarlem": "haarlem",
    "arnhem": "arnhem", "zwolle": "zwolle",
    "leeuwarden": "leeuwarden", "assen": "assen",
    "lelystad": "lelystad", "middelburg": "middelburg",
    "den haag": "the_hague", "den bosch": "s_hertogenbosch",
    "noord holland": "north_holland",
    "zuid holland": "south_holland",
    "noord brabant": "north_brabant", "zeeland": "zeeland",
    "friesland": "friesland", "drenthe": "drenthe",
    "overijssel": "overijssel", "gelderland": "gelderland",
    "flevoland": "flevoland", "limburg": "limburg",
    "provincie utrecht": "utrecht_province",
    "provincie groningen": "groningen_province",
    "brussel": "brussels", "parijs": "paris", "londen": "london",
    "berlijn": "berlin", "wenen": "vienna", "praag": "prague",
    "warschau": "warsaw", "lissabon": "lisbon", "rome": "rome",
    "bratislava": "bratislava", "donau": "danube",
    "atlantische oceaan": "atlantic_ocean", "suriname": "suriname",
    "paramaribo": "paramaribo",
}
EN_CONCEPTS_NL: dict[str, str] = {}
for _nl, _en in NL_CONCEPTS.items():
    EN_CONCEPTS_NL.setdefault(_en, _nl)
NL_DISPLAY = {"netherlands": "Nederland", "netherland": "Nederland",
              "united_state": "de Verenigde Staten",
              "brussel": "Brussel", "belgium": "België",
              "germany": "Duitsland", "france": "Frankrijk",
              "slovakia": "Slowakije", "czechia": "Tsjechië",
              "poland": "Polen", "hungary": "Hongarije",
              "austria": "Oostenrijk", "italy": "Italië",
              "spain": "Spanje", "portugal": "Portugal",
              "japan": "Japan", "china": "China", "europe": "Europa",
              "united_kingdom": "het Verenigd Koninkrijk",
              "amsterdam": "Amsterdam", "rotterdam": "Rotterdam",
              "utrecht": "Utrecht", "groningen": "Groningen",
              "maastricht": "Maastricht", "haarlem": "Haarlem",
              "the_hague": "Den Haag", "hague": "Den Haag",
              "s_hertogenbosch": "'s-Hertogenbosch",
              "north_holland": "Noord-Holland",
              "south_holland": "Zuid-Holland",
              "north_brabant": "Noord-Brabant",
              "utrecht_province": "de provincie Utrecht",
              "groningen_province": "de provincie Groningen",
              "brussels": "Brussel", "paris": "Parijs",
              "london": "Londen", "berlin": "Berlijn",
              "vienna": "Wenen", "prague": "Praag",
              "warsaw": "Warschau", "lisbon": "Lissabon",
              "rome": "Rome", "penguin": "pinguïn", "bird": "vogel",
              "dog": "hond", "cat": "kat", "mammal": "zoogdier",
              "gravity": "zwaartekracht", "rain": "regen",
              "sky": "hemel", "photosynthesis": "fotosynthese",
              "danube": "Donau", "rhine": "Rijn", "meuse": "Maas",
              "scheldt": "Schelde", "north_sea": "Noordzee",
              "dutch": "Nederlands", "english": "Engels",
              "french": "Frans", "german": "Duits",
              "portuguese": "Portugees", "spanish": "Spaans",
              "italian": "Italiaans", "polish": "Pools",
              "slovak": "Slowaaks", "czech": "Tsjechisch",
              "atlantic_ocean": "Atlantische Oceaan"}


def nl_name(term: str) -> str:
    return NL_DISPLAY.get(term, EN_CONCEPTS_NL.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


NL_EN_TRANSLATIONS = {
    "hond": "dog", "kat": "cat", "paard": "horse", "koe": "cow",
    "schaap": "sheep", "geit": "goat", "varken": "pig",
    "konijn": "rabbit", "beer": "bear", "leeuw": "lion",
    "tijger": "tiger", "olifant": "elephant", "aap": "monkey",
    "vogel": "bird", "vis": "fish", "haai": "shark",
    "kikker": "frog", "slang": "snake", "vlinder": "butterfly",
    "bij": "bee", "mier": "ant", "spin": "spider",
    "pinguin": "penguin", "uil": "owl", "adelaar": "eagle",
    "eend": "duck", "kip": "chicken", "boom": "tree",
    "bloem": "flower", "plant": "plant", "bos": "forest",
    "berg": "mountain", "rivier": "river", "zee": "sea",
    "meer": "lake", "eiland": "island", "water": "water",
    "vuur": "fire", "aarde": "earth", "zon": "sun", "maan": "moon",
    "ster": "star", "planeet": "planet", "regen": "rain",
    "sneeuw": "snow", "wind": "wind", "wolk": "cloud",
    "huis": "house", "school": "school", "stad": "city",
    "land": "country", "weg": "road", "brug": "bridge",
    "auto": "car", "trein": "train", "vliegtuig": "airplane",
    "schip": "ship", "boek": "book", "woord": "word",
    "zin": "sentence", "taal": "language", "vraag": "question",
    "antwoord": "answer", "getal": "number", "tijd": "time",
    "dag": "day", "nacht": "night", "jaar": "year",
    "vandaag": "today", "morgen": "tomorrow",
    "gisteren": "yesterday", "man": "man", "vrouw": "woman",
    "kind": "child", "vriend": "friend", "familie": "family",
    "moeder": "mother", "vader": "father", "zus": "sister",
    "broer": "brother", "hart": "heart", "hersenen": "brain",
    "lichaam": "body", "oog": "eye", "oor": "ear", "hand": "hand",
    "been": "leg", "hoofd": "head", "eten": "food",
    "brood": "bread", "melk": "milk", "appel": "apple",
    "kleur": "color", "muziek": "music", "lied": "song",
    "liefde": "love", "waarheid": "truth", "kennis": "knowledge",
    "geheugen": "memory", "computer": "computer",
    "functie": "function", "code": "code", "fout": "error",
    "voorbeeld": "example", "zwaartekracht": "gravity",
    "energie": "energy", "licht": "light", "warmte": "heat",
    "zuurstof": "oxygen", "cel": "cell", "atoom": "atom",
    "hoofdstad": "capital", "dank je": "thank you",
    "hallo": "hello", "ja": "yes", "nee": "no",
}
EN_NL_TRANSLATIONS = {v: k for k, v in NL_EN_TRANSLATIONS.items()}


# Russian concept words -> English knowledge terms, including the
# inflected forms questions actually use (genitive after столица,
# prepositional after в, instrumental after между/является).
RU_CONCEPTS = {
    "пингвин": "penguin", "пингвина": "penguin", "пингвины": "penguin",
    "птица": "bird", "птицы": "bird", "птицу": "bird",
    "птицей": "bird", "животное": "animal", "животные": "animal",
    "животным": "animal", "собака": "dog", "собаки": "dog",
    "собаку": "dog", "собакой": "dog", "кошка": "cat",
    "кошки": "cat", "кошку": "cat", "кошкой": "cat",
    "млекопитающее": "mammal", "млекопитающие": "mammal",
    "млекопитающим": "mammal", "человек": "human", "люди": "human",
    "рыба": "fish", "рыбы": "fish", "рыбу": "fish", "рыбой": "fish",
    "акула": "shark", "лягушка": "frog", "дерево": "tree",
    "деревья": "tree", "растение": "plant", "растения": "plant",
    "цветок": "flower", "цветы": "flower", "гравитация": "gravity",
    "гравитации": "gravity", "гравитацию": "gravity",
    "вода": "water", "воды": "water", "земля": "earth",
    "земли": "earth", "солнце": "sun", "солнца": "sun",
    "луна": "moon", "луны": "moon", "дождь": "rain",
    "дождя": "rain", "огонь": "fire", "кислород": "oxygen",
    "небо": "sky", "неба": "sky", "небо синее": "sky",
    "небо голубое": "sky", "синее": "blue", "синий": "blue",
    "компьютер": "computer", "компьютера": "computer",
    "россия": "russia", "россии": "russia", "россию": "russia",
    "франция": "france", "франции": "france",
    "германия": "germany", "германии": "germany",
    "словакия": "slovakia", "словакии": "slovakia",
    "чехия": "czechia", "чехии": "czechia",
    "польша": "poland", "польши": "poland",
    "венгрия": "hungary", "венгрии": "hungary",
    "австрия": "austria", "австрии": "austria",
    "италия": "italy", "италии": "italy",
    "испания": "spain", "испании": "spain",
    "португалия": "portugal", "португалии": "portugal",
    "нидерланды": "netherlands", "нидерландов": "netherlands",
    "нидерландах": "netherlands", "япония": "japan",
    "японии": "japan", "китай": "china", "китая": "china",
    "украина": "ukraine", "украины": "ukraine",
    "беларусь": "belarus", "беларуси": "belarus",
    "казахстан": "kazakhstan", "казахстана": "kazakhstan",
    "казахстане": "kazakhstan", "киргизия": "kyrgyzstan",
    "кыргызстан": "kyrgyzstan", "европа": "europe",
    "европы": "europe", "европе": "europe",
    "америка": "united_states", "сша": "united_states",
    "река": "river", "реки": "river", "дунай": "danube",
    "волга": "volga", "волги": "volga", "обь": "ob",
    "енисей": "yenisei", "лена": "lena", "амур": "amur",
    "дон": "don", "нева": "neva", "кама": "kama", "ока": "oka",
    "иртыш": "irtysh", "ангара": "angara", "печора": "pechora",
    "язык": "language", "языка": "language",
    "русский": "russian", "русского": "russian",
    "русском": "russian", "английский": "english",
    "английского": "english", "мозг": "brain", "сердце": "heart",
    "тело": "body", "энергия": "energy", "энергии": "energy",
    "тепло": "heat", "свет": "light", "клетка": "cell",
    "атом": "atom", "электричество": "electricity",
    "фотосинтез": "photosynthesis", "фотосинтеза": "photosynthesis",
    "эволюция": "evolution", "страна": "country",
    "страны": "country", "страной": "country", "город": "city",
    "города": "city", "городом": "city", "континент": "continent",
    "планета": "planet", "планету": "planet", "звезда": "star",
    "организм": "organism", "пчела": "bee", "паук": "spider",
    "сосна": "pine", "глаз": "eye", "ухо": "ear", "крыло": "wing",
    "лошадь": "horse", "конь": "horse", "корова": "cow",
    "овца": "sheep", "коза": "goat", "мышь": "mouse",
    "волк": "wolf", "лиса": "fox", "заяц": "hare",
    "медведь": "bear", "лев": "lion", "бабочка": "butterfly",
    "муравей": "ant", "кит": "whale", "сова": "owl",
    "орел": "eagle", "утка": "duck", "курица": "chicken",
    "лебедь": "swan", "гора": "mountain", "горы": "mountain",
    "лес": "forest", "море": "sea", "моря": "sea",
    "озеро": "lake", "остров": "island", "пустыня": "desert",
    "книга": "book", "школа": "school", "дом": "house",
    "машина": "car", "поезд": "train", "самолет": "airplane",
    "еда": "food", "хлеб": "bread", "молоко": "milk",
    "время": "time", "день": "day", "ночь": "night", "год": "year",
    "друг": "friend", "семья": "family", "ребенок": "child",
    "мужчина": "man", "женщина": "woman", "любовь": "love",
    "правда": "truth", "вопрос": "question", "ответ": "answer",
    "слово": "word", "предложение": "sentence", "число": "number",
    "числа": "number", "цвет": "color", "музыка": "music",
    "песня": "song", "москва": "moscow", "москвы": "moscow",
    "москве": "moscow", "санкт петербург": "saint_petersburg",
    "петербург": "saint_petersburg", "петербурга": "saint_petersburg",
    "петербурге": "saint_petersburg", "сибирь": "siberia",
    "сибири": "siberia", "байкал": "lake_baikal",
    "байкала": "lake_baikal", "урал": "ural_mountains",
    "эльбрус": "elbrus", "каспийское море": "caspian_sea",
    "каспий": "caspian_sea", "сахалин": "sakhalin",
    "камчатка": "kamchatka", "татарстан": "tatarstan",
    "татарстана": "tatarstan", "татарстане": "tatarstan",
    "башкортостан": "bashkortostan", "якутия": "sakha",
    "саха": "sakha", "дагестан": "dagestan", "чечня": "chechnya",
    "бурятия": "buryatia", "карелия": "karelia", "коми": "komi",
    "мордовия": "mordovia", "удмуртия": "udmurtia",
    "казань": "kazan", "казани": "kazan", "уфа": "ufa",
    "якутск": "yakutsk", "махачкала": "makhachkala",
    "грозный": "grozny", "улан удэ": "ulan_ude",
    "петрозаводск": "petrozavodsk", "сыктывкар": "syktyvkar",
    "саранск": "saransk", "ижевск": "izhevsk",
    "новосибирск": "novosibirsk", "новосибирска": "novosibirsk",
    "екатеринбург": "yekaterinburg",
    "екатеринбурга": "yekaterinburg", "самара": "samara",
    "самары": "samara", "омск": "omsk", "хабаровск": "khabarovsk",
    "владивосток": "vladivostok", "владивостока": "vladivostok",
    "красноярск": "krasnoyarsk", "краснодар": "krasnodar",
    "ростов на дону": "rostov_on_don", "калининград": "kaliningrad",
    "калининграда": "kaliningrad", "красногорск": "krasnogorsk",
    "гатчина": "gatchina", "париж": "paris", "парижа": "paris",
    "лондон": "london", "лондона": "london", "берлин": "berlin",
    "берлина": "berlin", "варшава": "warsaw", "варшавы": "warsaw",
    "прага": "prague", "праги": "prague", "вена": "vienna",
    "вены": "vienna", "рим": "rome", "рима": "rome",
    "лиссабон": "lisbon", "лиссабона": "lisbon",
    "братислава": "bratislava", "братиславы": "bratislava",
    "киев": "kyiv", "киева": "kyiv", "минск": "minsk",
    "минска": "minsk", "амстердам": "amsterdam",
    "амстердама": "amsterdam", "брюссель": "brussels",
    "столица": "capital", "республика": "republic",
    "область": "oblast", "край": "krai", "регион": "region",
    "федеральный округ": "federal_district",
}
EN_CONCEPTS_RU: dict[str, str] = {}
for _ru, _en in RU_CONCEPTS.items():
    EN_CONCEPTS_RU.setdefault(_en, _ru)
RU_DISPLAY = {
    "russia": "Россия", "france": "Франция", "germany": "Германия",
    "slovakia": "Словакия", "czechia": "Чехия", "poland": "Польша",
    "hungary": "Венгрия", "austria": "Австрия", "italy": "Италия",
    "spain": "Испания", "portugal": "Португалия",
    "netherlands": "Нидерланды", "netherland": "Нидерланды",
    "japan": "Япония", "china": "Китай", "ukraine": "Украина",
    "belarus": "Беларусь", "kazakhstan": "Казахстан",
    "kyrgyzstan": "Киргизия", "europe": "Европа",
    "united_states": "США", "united_kingdom": "Великобритания",
    "moscow": "Москва", "saint_petersburg": "Санкт-Петербург",
    "siberia": "Сибирь", "lake_baikal": "озеро Байкал",
    "ural_mountains": "Уральские горы", "elbrus": "Эльбрус",
    "caspian_sea": "Каспийское море", "sakhalin": "Сахалин",
    "kamchatka": "Камчатка", "tatarstan": "Татарстан",
    "bashkortostan": "Башкортостан", "sakha": "Якутия",
    "dagestan": "Дагестан", "chechnya": "Чечня",
    "buryatia": "Бурятия", "karelia": "Карелия", "komi": "Коми",
    "mordovia": "Мордовия", "udmurtia": "Удмуртия",
    "kazan": "Казань", "ufa": "Уфа", "yakutsk": "Якутск",
    "makhachkala": "Махачкала", "grozny": "Грозный",
    "ulan_ude": "Улан-Удэ", "petrozavodsk": "Петрозаводск",
    "syktyvkar": "Сыктывкар", "saransk": "Саранск",
    "izhevsk": "Ижевск", "novosibirsk": "Новосибирск",
    "yekaterinburg": "Екатеринбург", "samara": "Самара",
    "omsk": "Омск", "khabarovsk": "Хабаровск",
    "vladivostok": "Владивосток", "krasnoyarsk": "Красноярск",
    "krasnodar": "Краснодар", "rostov_on_don": "Ростов-на-Дону",
    "kaliningrad": "Калининград", "krasnogorsk": "Красногорск",
    "gatchina": "Гатчина", "paris": "Париж", "london": "Лондон",
    "berlin": "Берлин", "warsaw": "Варшава", "prague": "Прага",
    "vienna": "Вена", "rome": "Рим", "lisbon": "Лиссабон",
    "bratislava": "Братислава", "kyiv": "Киев", "kiev": "Киев",
    "minsk": "Минск", "amsterdam": "Амстердам",
    "brussels": "Брюссель", "penguin": "пингвин", "bird": "птица",
    "dog": "собака", "cat": "кошка", "mammal": "млекопитающее",
    "animal": "животное", "gravity": "гравитация",
    "rain": "дождь", "sky": "небо",
    "photosynthesis": "фотосинтез", "danube": "Дунай",
    "volga": "Волга", "ob": "Обь", "yenisei": "Енисей",
    "lena": "Лена", "amur": "Амур", "don": "Дон", "neva": "Нева",
    "russian": "русский", "english": "английский",
    "dutch": "нидерландский", "german": "немецкий",
    "french": "французский", "spanish": "испанский",
    "italian": "итальянский", "polish": "польский",
    "portuguese": "португальский", "slovak": "словацкий",
    "czech": "чешский", "city": "город", "country": "страна",
    "river": "река", "lake": "озеро", "sea": "море",
    "island": "остров", "mountain": "гора", "region": "регион",
    "republic": "республика", "oblast": "область", "krai": "край",
    "federal_district": "федеральный округ",
    "central_federal_district": "Центральный федеральный округ",
    "northwestern_federal_district":
        "Северо-Западный федеральный округ",
    "southern_federal_district": "Южный федеральный округ",
    "north_caucasian_federal_district":
        "Северо-Кавказский федеральный округ",
    "volga_federal_district": "Приволжский федеральный округ",
    "ural_federal_district": "Уральский федеральный округ",
    "siberian_federal_district": "Сибирский федеральный округ",
    "far_eastern_federal_district":
        "Дальневосточный федеральный округ",
    "moscow_oblast": "Московская область",
    "leningrad_oblast": "Ленинградская область",
    "novosibirsk_oblast": "Новосибирская область",
    "sverdlovsk_oblast": "Свердловская область",
    "samara_oblast": "Самарская область",
    "omsk_oblast": "Омская область",
    "khabarovsk_krai": "Хабаровский край",
    "primorsky_krai": "Приморский край",
    "krasnoyarsk_krai": "Красноярский край",
    "krasnodar_krai": "Краснодарский край",
    "rostov_oblast": "Ростовская область",
    "kaliningrad_oblast": "Калининградская область",
    "kara_sea": "Карское море", "laptev_sea": "море Лаптевых",
    "sea_of_okhotsk": "Охотское море", "sea_of_azov": "Азовское море",
    "gulf_of_finland": "Финский залив", "white_sea": "Белое море",
    "barents_sea": "Баренцево море",
    "cloud_formation": "образование облаков",
    "water_vapor": "водяной пар", "sunlight": "солнечный свет",
    "oxygen": "кислород", "energy": "энергия",
    "east_slavic_language": "восточнославянский язык",
    "slavic_language": "славянский язык",
}
# Genitive display for "столица России" / "официальный язык России".
RU_GENITIVE = {
    "russia": "России", "france": "Франции", "germany": "Германии",
    "slovakia": "Словакии", "czechia": "Чехии", "poland": "Польши",
    "hungary": "Венгрии", "austria": "Австрии", "italy": "Италии",
    "spain": "Испании", "portugal": "Португалии",
    "netherlands": "Нидерландов", "japan": "Японии",
    "china": "Китая", "ukraine": "Украины", "belarus": "Беларуси",
    "kazakhstan": "Казахстана", "kyrgyzstan": "Киргизии",
    "tatarstan": "Татарстана", "bashkortostan": "Башкортостана",
    "sakha": "Якутии", "dagestan": "Дагестана",
    "chechnya": "Чечни", "buryatia": "Бурятии",
    "karelia": "Карелии", "komi": "Коми", "mordovia": "Мордовии",
    "udmurtia": "Удмуртии",
}


def ru_name(term: str) -> str:
    return RU_DISPLAY.get(term, EN_CONCEPTS_RU.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


RU_EN_TRANSLATIONS = {
    "собака": "dog", "кошка": "cat", "лошадь": "horse",
    "корова": "cow", "овца": "sheep", "коза": "goat",
    "свинья": "pig", "кролик": "rabbit", "медведь": "bear",
    "лев": "lion", "тигр": "tiger", "слон": "elephant",
    "обезьяна": "monkey", "птица": "bird", "рыба": "fish",
    "акула": "shark", "лягушка": "frog", "змея": "snake",
    "бабочка": "butterfly", "пчела": "bee", "муравей": "ant",
    "паук": "spider", "пингвин": "penguin", "сова": "owl",
    "орел": "eagle", "утка": "duck", "курица": "chicken",
    "дерево": "tree", "цветок": "flower", "растение": "plant",
    "лес": "forest", "гора": "mountain", "река": "river",
    "море": "sea", "озеро": "lake", "остров": "island",
    "вода": "water", "огонь": "fire", "земля": "earth",
    "солнце": "sun", "луна": "moon", "звезда": "star",
    "планета": "planet", "дождь": "rain", "снег": "snow",
    "ветер": "wind", "облако": "cloud", "дом": "house",
    "школа": "school", "город": "city", "страна": "country",
    "дорога": "road", "мост": "bridge", "машина": "car",
    "поезд": "train", "самолет": "airplane", "корабль": "ship",
    "книга": "book", "слово": "word", "предложение": "sentence",
    "язык": "language", "вопрос": "question", "ответ": "answer",
    "число": "number", "время": "time", "день": "day",
    "ночь": "night", "год": "year", "сегодня": "today",
    "завтра": "tomorrow", "вчера": "yesterday",
    "мужчина": "man", "женщина": "woman", "ребенок": "child",
    "друг": "friend", "семья": "family", "мама": "mother",
    "папа": "father", "сестра": "sister", "брат": "brother",
    "сердце": "heart", "мозг": "brain", "тело": "body",
    "глаз": "eye", "ухо": "ear", "рука": "hand", "нога": "leg",
    "голова": "head", "еда": "food", "хлеб": "bread",
    "молоко": "milk", "яблоко": "apple", "цвет": "color",
    "музыка": "music", "песня": "song", "любовь": "love",
    "правда": "truth", "знание": "knowledge", "память": "memory",
    "компьютер": "computer", "функция": "function", "код": "code",
    "ошибка": "error", "пример": "example",
    "гравитация": "gravity", "энергия": "energy", "свет": "light",
    "тепло": "heat", "кислород": "oxygen", "клетка": "cell",
    "атом": "atom", "столица": "capital", "спасибо": "thank you",
    "привет": "hello", "да": "yes", "нет": "no",
}
EN_RU_TRANSLATIONS = {v: k for k, v in RU_EN_TRANSLATIONS.items()}

# Russian unit names -> canonical unit keys of skills.convert_units.
RU_UNITS = {
    "миля": "miles", "мили": "miles", "миль": "miles",
    "километр": "kilometers", "километра": "kilometers",
    "километров": "kilometers", "километры": "kilometers",
    "км": "km", "метр": "meters", "метра": "meters",
    "метров": "meters", "метры": "meters", "м": "m",
    "сантиметр": "centimeters", "сантиметров": "centimeters",
    "сантиметры": "centimeters", "см": "cm",
    "миллиметр": "millimeters", "миллиметров": "millimeters",
    "мм": "mm", "грамм": "grams", "граммов": "grams",
    "граммы": "grams", "г": "g", "килограмм": "kilograms",
    "килограммов": "kilograms", "килограммы": "kilograms",
    "кг": "kg", "тонна": "tonnes", "тонны": "tonnes",
    "тонн": "tonnes", "литр": "liters", "литра": "liters",
    "литров": "liters", "литры": "liters", "л": "l",
    "час": "hours", "часа": "hours", "часов": "hours",
    "часы": "hours", "минута": "minutes", "минуты": "minutes",
    "минут": "minutes", "секунда": "seconds",
    "секунды": "seconds", "секунд": "seconds",
    "день": "days", "дня": "days", "дней": "days", "дни": "days",
    "неделя": "weeks", "недели": "weeks", "недель": "weeks",
    "градус": "celsius", "градуса": "celsius",
    "градусов": "celsius", "цельсия": "celsius",
    "фаренгейта": "fahrenheit", "кельвина": "kelvin",
}


# Ukrainian concept words -> English knowledge terms (run 11),
# including inflected forms questions actually use (genitive after
# столиця, locative after в/у, instrumental after між/є).
UK_CONCEPTS = {
    "пінгвін": "penguin", "пінгвіна": "penguin", "пінгвіни": "penguin",
    "пташка": "bird", "пташки": "bird", "пташку": "bird",
    "пташкою": "bird", "птах": "bird", "тварина": "animal",
    "тварини": "animal", "твариною": "animal", "собака": "dog",
    "собаки": "dog", "собаку": "dog", "собакою": "dog",
    "кішка": "cat", "кішки": "cat", "кішку": "cat", "кішкою": "cat",
    "ссавець": "mammal", "ссавці": "mammal", "ссавцем": "mammal",
    "людина": "human", "люди": "human", "риба": "fish",
    "риби": "fish", "рибу": "fish", "рибою": "fish",
    "акула": "shark", "жаба": "frog", "дерево": "tree",
    "дерева": "tree", "рослина": "plant", "рослини": "plant",
    "квітка": "flower", "квіти": "flower", "гравітація": "gravity",
    "гравітації": "gravity", "гравітацію": "gravity",
    "вода": "water", "води": "water", "земля": "earth",
    "землі": "earth", "сонце": "sun", "сонця": "sun",
    "місяць": "moon", "місяця": "moon", "дощ": "rain",
    "дощу": "rain", "вогонь": "fire", "кисень": "oxygen",
    "небо": "sky", "неба": "sky", "небо синє": "sky",
    "синє": "blue", "синій": "blue", "синя": "blue",
    "комп'ютер": "computer", "комп'ютера": "computer",
    "україна": "ukraine", "україни": "ukraine",
    "україні": "ukraine", "україну": "ukraine",
    "росія": "russia", "росії": "russia", "росію": "russia",
    "франція": "france", "франції": "france",
    "німеччина": "germany", "німеччини": "germany",
    "словаччина": "slovakia", "словаччини": "slovakia",
    "чехія": "czechia", "чехії": "czechia",
    "польща": "poland", "польщі": "poland",
    "угорщина": "hungary", "угорщини": "hungary",
    "австрія": "austria", "австрії": "austria",
    "італія": "italy", "італії": "italy",
    "іспанія": "spain", "іспанії": "spain",
    "португалія": "portugal", "португалії": "portugal",
    "нідерланди": "netherlands", "нідерландів": "netherlands",
    "нідерландах": "netherlands", "японія": "japan",
    "японії": "japan", "китай": "china", "китаю": "china",
    "білорусь": "belarus", "білорусі": "belarus",
    "казахстан": "kazakhstan", "казахстану": "kazakhstan",
    "румунія": "romania", "румунії": "romania",
    "молдова": "moldova", "молдови": "moldova",
    "європа": "europe", "європи": "europe", "європі": "europe",
    "америка": "united_states", "сша": "united_states",
    "річка": "river", "річки": "river", "дунай": "danube",
    "дніпро": "dnipro_river", "дніпра": "dnipro_river",
    "дністер": "dnister", "дністра": "dnister",
    "десна": "desna", "десни": "desna",
    "прип'ять": "prypiat", "південний буг": "southern_bug",
    "сіверський донець": "siverskyi_donets",
    "мова": "language", "мови": "language",
    "українська": "ukrainian", "української": "ukrainian",
    "українською": "ukrainian", "англійська": "english",
    "англійської": "english", "російська": "russian",
    "мозок": "brain", "серце": "heart", "тіло": "body",
    "енергія": "energy", "енергії": "energy", "тепло": "heat",
    "світло": "light", "клітина": "cell", "атом": "atom",
    "електрика": "electricity", "фотосинтез": "photosynthesis",
    "фотосинтезу": "photosynthesis", "еволюція": "evolution",
    "країна": "country", "країни": "country", "країною": "country",
    "місто": "city", "міста": "city", "містом": "city",
    "континент": "continent", "планета": "planet",
    "планету": "planet", "зірка": "star", "організм": "organism",
    "бджола": "bee", "павук": "spider", "сосна": "pine",
    "око": "eye", "вухо": "ear", "крило": "wing",
    "кінь": "horse", "корова": "cow", "вівця": "sheep",
    "коза": "goat", "миша": "mouse", "вовк": "wolf",
    "лисиця": "fox", "заєць": "hare", "ведмідь": "bear",
    "лев": "lion", "метелик": "butterfly", "мураха": "ant",
    "кит": "whale", "сова": "owl", "орел": "eagle",
    "качка": "duck", "курка": "chicken", "лебідь": "swan",
    "гора": "mountain", "гори": "mountain", "ліс": "forest",
    "море": "sea", "моря": "sea", "озеро": "lake",
    "острів": "island", "пустеля": "desert", "книга": "book",
    "школа": "school", "будинок": "house", "машина": "car",
    "поїзд": "train", "літак": "airplane", "їжа": "food",
    "хліб": "bread", "молоко": "milk", "час": "time",
    "день": "day", "ніч": "night", "рік": "year",
    "друг": "friend", "сім'я": "family", "дитина": "child",
    "чоловік": "man", "жінка": "woman", "кохання": "love",
    "правда": "truth", "питання": "question",
    "відповідь": "answer", "слово": "word",
    "речення": "sentence", "число": "number", "числа": "number",
    "колір": "color", "музика": "music", "пісня": "song",
    "київ": "kyiv", "києва": "kyiv", "києві": "kyiv",
    "львів": "lviv", "львова": "lviv", "львові": "lviv",
    "харків": "kharkiv", "харкова": "kharkiv",
    "одеса": "odesa", "одеси": "odesa",
    "дніпро місто": "dnipro", "запоріжжя": "zaporizhzhia",
    "вінниця": "vinnytsia", "полтава": "poltava",
    "чернігів": "chernihiv", "черкаси": "cherkasy",
    "житомир": "zhytomyr", "суми": "sumy", "рівне": "rivne",
    "луцьк": "lutsk", "ужгород": "uzhhorod",
    "івано франківськ": "ivano_frankivsk",
    "тернопіль": "ternopil", "хмельницький": "khmelnytskyi",
    "чернівці": "chernivtsi", "миколаїв": "mykolaiv",
    "херсон": "kherson", "кропивницький": "kropyvnytskyi",
    "карпати": "carpathians", "говерла": "hoverla",
    "крим": "crimea", "чорне море": "black_sea",
    "азовське море": "sea_of_azov",
    "париж": "paris", "парижа": "paris", "лондон": "london",
    "лондона": "london", "берлін": "berlin", "берліна": "berlin",
    "варшава": "warsaw", "варшави": "warsaw",
    "прага": "prague", "праги": "prague",
    "відень": "vienna", "відня": "vienna",
    "рим": "rome", "рима": "rome",
    "лісабон": "lisbon", "лісабона": "lisbon",
    "братислава": "bratislava", "братислави": "bratislava",
    "москва": "moscow", "москви": "moscow",
    "мінськ": "minsk", "мінська": "minsk",
    "амстердам": "amsterdam", "амстердама": "amsterdam",
    "брюссель": "brussels",
    "столиця": "capital", "область": "oblast",
    "район": "district", "регіон": "region",
}
EN_CONCEPTS_UK: dict[str, str] = {}
for _uk, _en in UK_CONCEPTS.items():
    EN_CONCEPTS_UK.setdefault(_en, _uk)
UK_DISPLAY = {
    "ukraine": "Україна", "russia": "Росія", "france": "Франція",
    "germany": "Німеччина", "slovakia": "Словаччина",
    "czechia": "Чехія", "poland": "Польща", "hungary": "Угорщина",
    "austria": "Австрія", "italy": "Італія", "spain": "Іспанія",
    "portugal": "Португалія", "netherlands": "Нідерланди",
    "netherland": "Нідерланди", "japan": "Японія", "china": "Китай",
    "belarus": "Білорусь", "kazakhstan": "Казахстан",
    "romania": "Румунія", "moldova": "Молдова", "europe": "Європа",
    "united_states": "США", "united_kingdom": "Велика Британія",
    "kyiv": "Київ", "kiev": "Київ", "lviv": "Львів",
    "kharkiv": "Харків", "odesa": "Одеса", "dnipro": "Дніпро",
    "zaporizhzhia": "Запоріжжя", "vinnytsia": "Вінниця",
    "poltava": "Полтава", "chernihiv": "Чернігів",
    "cherkasy": "Черкаси", "zhytomyr": "Житомир", "sumy": "Суми",
    "rivne": "Рівне", "lutsk": "Луцьк", "uzhhorod": "Ужгород",
    "ivano_frankivsk": "Івано-Франківськ",
    "ternopil": "Тернопіль", "khmelnytskyi": "Хмельницький",
    "chernivtsi": "Чернівці", "mykolaiv": "Миколаїв",
    "kherson": "Херсон", "kropyvnytskyi": "Кропивницький",
    "carpathians": "Карпати", "hoverla": "Говерла",
    "crimea": "Крим", "black_sea": "Чорне море",
    "sea_of_azov": "Азовське море",
    "dnipro_river": "Дніпро", "dnieper": "Дніпро",
    "dnister": "Дністер", "southern_bug": "Південний Буг",
    "desna": "Десна", "prypiat": "Прип'ять",
    "siverskyi_donets": "Сіверський Донець",
    "danube": "Дунай", "tisza": "Тиса", "prut": "Прут",
    "don": "Дон", "moscow": "Москва", "minsk": "Мінськ",
    "paris": "Париж", "london": "Лондон", "berlin": "Берлін",
    "warsaw": "Варшава", "prague": "Прага", "vienna": "Відень",
    "rome": "Рим", "lisbon": "Лісабон",
    "bratislava": "Братислава", "amsterdam": "Амстердам",
    "brussels": "Брюссель", "penguin": "пінгвін",
    "bird": "пташка", "dog": "собака", "cat": "кішка",
    "mammal": "ссавець", "animal": "тварина",
    "gravity": "гравітація", "rain": "дощ", "sky": "небо",
    "photosynthesis": "фотосинтез",
    "ukrainian": "українська", "russian": "російська",
    "english": "англійська", "dutch": "нідерландська",
    "german": "німецька", "french": "французька",
    "spanish": "іспанська", "italian": "італійська",
    "polish": "польська", "portuguese": "португальська",
    "slovak": "словацька", "czech": "чеська",
    "city": "місто", "country": "країна", "river": "річка",
    "lake": "озеро", "sea": "море", "island": "острів",
    "mountain": "гора", "region": "регіон", "oblast": "область",
    "cloud_formation": "утворення хмар",
    "water_vapor": "водяна пара", "sunlight": "сонячне світло",
    "oxygen": "кисень", "energy": "енергія",
    "east_slavic_language": "східнослов'янська мова",
    "slavic_language": "слов'янська мова",
    "cyrillic": "кирилиця",
}
# Genitive display for "столиця України" / "офіційна мова України".
UK_GENITIVE = {
    "ukraine": "України", "russia": "Росії", "france": "Франції",
    "germany": "Німеччини", "slovakia": "Словаччини",
    "czechia": "Чехії", "poland": "Польщі", "hungary": "Угорщини",
    "austria": "Австрії", "italy": "Італії", "spain": "Іспанії",
    "portugal": "Португалії", "netherlands": "Нідерландів",
    "japan": "Японії", "china": "Китаю", "belarus": "Білорусі",
    "kazakhstan": "Казахстану", "romania": "Румунії",
    "moldova": "Молдови",
}


def uk_name(term: str) -> str:
    return UK_DISPLAY.get(term, EN_CONCEPTS_UK.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


UK_EN_TRANSLATIONS = {
    "собака": "dog", "кішка": "cat", "кінь": "horse",
    "корова": "cow", "вівця": "sheep", "коза": "goat",
    "свиня": "pig", "кролик": "rabbit", "ведмідь": "bear",
    "лев": "lion", "тигр": "tiger", "слон": "elephant",
    "мавпа": "monkey", "пташка": "bird", "риба": "fish",
    "акула": "shark", "жаба": "frog", "змія": "snake",
    "метелик": "butterfly", "бджола": "bee", "мураха": "ant",
    "павук": "spider", "пінгвін": "penguin", "сова": "owl",
    "орел": "eagle", "качка": "duck", "курка": "chicken",
    "дерево": "tree", "квітка": "flower", "рослина": "plant",
    "ліс": "forest", "гора": "mountain", "річка": "river",
    "море": "sea", "озеро": "lake", "острів": "island",
    "вода": "water", "вогонь": "fire", "земля": "earth",
    "сонце": "sun", "місяць": "moon", "зірка": "star",
    "планета": "planet", "дощ": "rain", "сніг": "snow",
    "вітер": "wind", "хмара": "cloud", "будинок": "house",
    "школа": "school", "місто": "city", "країна": "country",
    "дорога": "road", "міст": "bridge", "машина": "car",
    "поїзд": "train", "літак": "airplane", "корабель": "ship",
    "книга": "book", "слово": "word", "речення": "sentence",
    "мова": "language", "питання": "question",
    "відповідь": "answer", "число": "number", "час": "time",
    "день": "day", "ніч": "night", "рік": "year",
    "сьогодні": "today", "завтра": "tomorrow", "вчора": "yesterday",
    "чоловік": "man", "жінка": "woman", "дитина": "child",
    "друг": "friend", "сім'я": "family", "мама": "mother",
    "тато": "father", "сестра": "sister", "брат": "brother",
    "серце": "heart", "мозок": "brain", "тіло": "body",
    "око": "eye", "вухо": "ear", "рука": "hand", "нога": "leg",
    "голова": "head", "їжа": "food", "хліб": "bread",
    "молоко": "milk", "яблуко": "apple", "колір": "color",
    "музика": "music", "пісня": "song", "кохання": "love",
    "правда": "truth", "знання": "knowledge", "пам'ять": "memory",
    "комп'ютер": "computer", "функція": "function", "код": "code",
    "помилка": "error", "приклад": "example",
    "гравітація": "gravity", "енергія": "energy",
    "світло": "light", "тепло": "heat", "кисень": "oxygen",
    "клітина": "cell", "атом": "atom", "столиця": "capital",
    "дякую": "thank you", "привіт": "hello", "так": "yes",
    "ні": "no",
}
EN_UK_TRANSLATIONS = {v: k for k, v in UK_EN_TRANSLATIONS.items()}

# Ukrainian unit names -> canonical unit keys of skills.convert_units.
UK_UNITS = {
    "миля": "miles", "милі": "miles", "миль": "miles",
    "кілометр": "kilometers", "кілометра": "kilometers",
    "кілометрів": "kilometers", "кілометри": "kilometers",
    "км": "km", "метр": "meters", "метра": "meters",
    "метрів": "meters", "метри": "meters", "м": "m",
    "сантиметр": "centimeters", "сантиметрів": "centimeters",
    "сантиметри": "centimeters", "см": "cm",
    "міліметр": "millimeters", "міліметрів": "millimeters",
    "мм": "mm", "грам": "grams", "грамів": "grams",
    "грами": "grams", "г": "g", "кілограм": "kilograms",
    "кілограмів": "kilograms", "кілограми": "kilograms",
    "кг": "kg", "тонна": "tonnes", "тонни": "tonnes",
    "тонн": "tonnes", "літр": "liters", "літра": "liters",
    "літрів": "liters", "літри": "liters", "л": "l",
    "година": "hours", "години": "hours", "годин": "hours",
    "хвилина": "minutes", "хвилини": "minutes",
    "хвилин": "minutes", "секунда": "seconds",
    "секунди": "seconds", "секунд": "seconds",
    "день": "days", "дня": "days", "днів": "days", "дні": "days",
    "тиждень": "weeks", "тижні": "weeks", "тижнів": "weeks",
    "градус": "celsius", "градуса": "celsius",
    "градусів": "celsius", "цельсія": "celsius",
    "фаренгейта": "fahrenheit", "кельвіна": "kelvin",
}


# Hungarian concepts (run 12): diacritics-less normalized forms,
# including common inflected forms (fotoszintezist, esot, kutyat).
HU_CONCEPTS = {
    "pingvin": "penguin", "pingvint": "penguin", "madar": "bird",
    "madarat": "bird", "allat": "animal", "allatot": "animal",
    "kutya": "dog", "kutyat": "dog", "macska": "cat",
    "macskat": "cat", "emlos": "mammal", "ember": "human",
    "hal": "fish", "halat": "fish", "capa": "shark",
    "beka": "frog", "fa": "tree", "fat": "tree",
    "noveny": "plant", "virag": "flower", "gravitacio": "gravity",
    "gravitaciot": "gravity", "viz": "water", "vizet": "water",
    "fold": "earth", "foldet": "earth", "nap": "sun",
    "napot": "sun", "hold": "moon", "holdat": "moon",
    "eso": "rain", "esot": "rain", "tuz": "fire",
    "oxigen": "oxygen", "eg": "sky", "eget": "sky",
    "kek": "blue", "szamitogep": "computer",
    "magyarorszag": "hungary", "magyarorszagon": "hungary",
    "magyarorszagot": "hungary", "szlovakia": "slovakia",
    "szlovakiat": "slovakia", "csehorszag": "czechia",
    "nemetorszag": "germany", "franciaorszag": "france",
    "olaszorszag": "italy", "spanyolorszag": "spain",
    "portugalia": "portugal", "hollandia": "netherlands",
    "lengyelorszag": "poland", "ausztria": "austria",
    "romania": "romania", "ukrajna": "ukraine",
    "horvatorszag": "croatia", "szerbia": "serbia",
    "szlovenia": "slovenia", "oroszorszag": "russia",
    "japan": "japan", "kina": "china", "europa": "europe",
    "europaban": "europe", "amerika": "united_states",
    "folyo": "river", "duna": "danube", "dunat": "danube",
    "tisza": "tisza", "tiszat": "tisza", "balaton": "balaton",
    "nyelv": "language", "magyar": "hungarian",
    "angol": "english", "szlovak": "slovak",
    "agy": "brain", "sziv": "heart", "test": "body",
    "energia": "energy", "ho": "heat", "feny": "light",
    "sejt": "cell", "atom": "atom", "elektromossag": "electricity",
    "fotoszintezis": "photosynthesis",
    "fotoszintezist": "photosynthesis",
    "evolucio": "evolution", "orszag": "country",
    "varos": "city", "kontinens": "continent",
    "bolygo": "planet", "csillag": "star",
    "szervezet": "organism", "meh": "bee", "pok": "spider",
    "szem": "eye", "ful": "ear", "szarny": "wing",
    "lo": "horse", "tehen": "cow", "juh": "sheep",
    "kecske": "goat", "eger": "mouse", "farkas": "wolf",
    "roka": "fox", "medve": "bear", "oroszlan": "lion",
    "pillango": "butterfly", "hangya": "ant", "bagoly": "owl",
    "sas": "eagle", "kacsa": "duck", "csirke": "chicken",
    "hegy": "mountain", "erdo": "forest", "tenger": "sea",
    "to": "lake", "sziget": "island", "sivatag": "desert",
    "konyv": "book", "iskola": "school", "haz": "house",
    "auto": "car", "vonat": "train", "repulo": "airplane",
    "etel": "food", "kenyer": "bread", "tej": "milk",
    "ido": "time", "ejjel": "night", "ev": "year",
    "barat": "friend", "csalad": "family", "gyerek": "child",
    "ferfi": "man", "no": "woman", "szeretet": "love",
    "igazsag": "truth", "kerdes": "question",
    "valasz": "answer", "szo": "word", "mondat": "sentence",
    "szam": "number", "szin": "color", "zene": "music",
    "dal": "song", "budapest": "budapest",
    "budapesten": "budapest", "debrecen": "debrecen",
    "szeged": "szeged", "miskolc": "miskolc", "pecs": "pecs",
    "gyor": "gyor", "pozsony": "bratislava",
    "becs": "vienna", "praga": "prague", "varso": "warsaw",
    "berlin": "berlin", "parizs": "paris", "london": "london",
    "roma": "rome", "lisszabon": "lisbon",
    "amszterdam": "amsterdam", "kijev": "kyiv",
    "capital": "capital", "megye": "county",
    "regio": "region",
}
EN_CONCEPTS_HU: dict[str, str] = {}
for _hu, _en in HU_CONCEPTS.items():
    EN_CONCEPTS_HU.setdefault(_en, _hu)
HU_DISPLAY = {
    "hungary": "Magyarország", "slovakia": "Szlovákia",
    "czechia": "Csehország", "germany": "Németország",
    "france": "Franciaország", "italy": "Olaszország",
    "spain": "Spanyolország", "portugal": "Portugália",
    "netherlands": "Hollandia", "poland": "Lengyelország",
    "austria": "Ausztria", "romania": "Románia",
    "ukraine": "Ukrajna", "croatia": "Horvátország",
    "serbia": "Szerbia", "slovenia": "Szlovénia",
    "russia": "Oroszország", "japan": "Japán", "china": "Kína",
    "europe": "Európa", "united_states": "Egyesült Államok",
    "united_kingdom": "Egyesült Királyság",
    "budapest": "Budapest", "debrecen": "Debrecen",
    "szeged": "Szeged", "miskolc": "Miskolc", "pecs": "Pécs",
    "gyor": "Győr", "bratislava": "Pozsony", "vienna": "Bécs",
    "prague": "Prága", "warsaw": "Varsó", "berlin": "Berlin",
    "paris": "Párizs", "london": "London", "rome": "Róma",
    "lisbon": "Lisszabon", "amsterdam": "Amszterdam",
    "kyiv": "Kijev", "danube": "Duna", "tisza": "Tisza",
    "balaton": "Balaton", "penguin": "pingvin", "bird": "madár",
    "dog": "kutya", "cat": "macska", "mammal": "emlős",
    "animal": "állat", "gravity": "gravitáció", "rain": "eső",
    "sky": "ég", "photosynthesis": "fotoszintezis",
    "hungarian": "magyar", "english": "angol",
    "slovak": "szlovák", "czech": "cseh", "german": "német",
    "french": "francia", "spanish": "spanyol",
    "italian": "olasz", "polish": "lengyel",
    "portuguese": "portugál", "dutch": "holland",
    "russian": "orosz", "ukrainian": "ukrán",
    "city": "város", "country": "ország", "river": "folyó",
    "lake": "tó", "sea": "tenger", "island": "sziget",
    "mountain": "hegy", "region": "régió", "county": "megye",
    "oxygen": "oxigén", "energy": "energia",
    "ugric_language": "ugor nyelv",
    "finno_ugric_language": "finnugor nyelv",
    "uralic_language": "uráli nyelv", "latin": "latin",
    "cloud_formation": "felhőképződés",
    "water_vapor": "vízgőz", "sunlight": "napfény",
}


def hu_name(term: str) -> str:
    return HU_DISPLAY.get(term, EN_CONCEPTS_HU.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


HU_EN_TRANSLATIONS = {
    "kutya": "dog", "macska": "cat", "lo": "horse",
    "tehen": "cow", "juh": "sheep", "kecske": "goat",
    "diszno": "pig", "nyul": "rabbit", "medve": "bear",
    "oroszlan": "lion", "tigris": "tiger", "elefant": "elephant",
    "majom": "monkey", "madar": "bird", "hal": "fish",
    "capa": "shark", "beka": "frog", "kigyo": "snake",
    "pillango": "butterfly", "meh": "bee", "hangya": "ant",
    "pok": "spider", "pingvin": "penguin", "bagoly": "owl",
    "sas": "eagle", "kacsa": "duck", "csirke": "chicken",
    "fa": "tree", "virag": "flower", "noveny": "plant",
    "erdo": "forest", "hegy": "mountain", "folyo": "river",
    "tenger": "sea", "to": "lake", "sziget": "island",
    "viz": "water", "tuz": "fire", "fold": "earth",
    "nap": "sun", "hold": "moon", "csillag": "star",
    "bolygo": "planet", "eso": "rain", "ho": "snow",
    "szel": "wind", "felho": "cloud", "haz": "house",
    "iskola": "school", "varos": "city", "orszag": "country",
    "ut": "road", "hid": "bridge", "auto": "car",
    "vonat": "train", "repulo": "airplane", "hajo": "ship",
    "konyv": "book", "szo": "word", "mondat": "sentence",
    "nyelv": "language", "kerdes": "question",
    "valasz": "answer", "szam": "number", "ido": "time",
    "ejjel": "night", "ev": "year", "ma": "today",
    "holnap": "tomorrow", "tegnap": "yesterday",
    "ferfi": "man", "no": "woman", "gyerek": "child",
    "barat": "friend", "csalad": "family", "anya": "mother",
    "apa": "father", "nover": "sister", "fivér": "brother",
    "fiver": "brother", "sziv": "heart", "agy": "brain",
    "test": "body", "szem": "eye", "ful": "ear",
    "kez": "hand", "lab": "leg", "fej": "head",
    "etel": "food", "kenyer": "bread", "tej": "milk",
    "alma": "apple", "szin": "color", "zene": "music",
    "dal": "song", "szeretet": "love", "igazsag": "truth",
    "tudas": "knowledge", "emlekezet": "memory",
    "szamitogep": "computer", "fuggveny": "function",
    "kod": "code", "hiba": "error", "pelda": "example",
    "gravitacio": "gravity", "energia": "energy",
    "feny": "light", "oxigen": "oxygen", "sejt": "cell",
    "atom": "atom", "fovaros": "capital",
    "koszonom": "thank you", "szia": "hello", "igen": "yes",
    "nem": "no",
}
EN_HU_TRANSLATIONS = {v: k for k, v in HU_EN_TRANSLATIONS.items()}

HU_UNITS = {
    "merfold": "miles", "kilometer": "kilometers", "km": "km",
    "meter": "meters", "m": "m", "centimeter": "centimeters",
    "cm": "cm", "millimeter": "millimeters", "mm": "mm",
    "gramm": "grams", "g": "g", "kilogramm": "kilograms",
    "kg": "kg", "tonna": "tonnes", "liter": "liters", "l": "l",
    "ora": "hours", "orat": "hours", "perc": "minutes",
    "perct": "minutes", "masodperc": "seconds",
    "nap": "days", "het": "weeks", "celsius": "celsius",
    "fahrenheit": "fahrenheit", "kelvin": "kelvin",
}


# Romanian concepts (run 13): diacritics-less normalized forms,
# including definite-article forms (pinguinul, cainele, ploaia,
# romaniei) since Romanian attaches the article to the noun.
RO_CONCEPTS = {
    "pinguin": "penguin", "pinguinul": "penguin",
    "pasare": "bird", "pasarea": "bird", "animal": "animal",
    "animalul": "animal", "caine": "dog", "cainele": "dog",
    "pisica": "cat", "pisicile": "cat", "mamifer": "mammal",
    "om": "human", "omul": "human", "peste": "fish",
    "pestele": "fish", "rechin": "shark", "broasca": "frog",
    "copac": "tree", "copacul": "tree", "planta": "plant",
    "floare": "flower", "floarea": "flower",
    "gravitatie": "gravity", "gravitatia": "gravity",
    "apa": "water", "pamant": "earth", "pamantul": "earth",
    "soare": "sun", "soarele": "sun", "luna": "moon",
    "ploaie": "rain", "ploaia": "rain", "foc": "fire",
    "focul": "fire", "oxigen": "oxygen", "oxigenul": "oxygen",
    "cer": "sky", "cerul": "sky", "albastru": "blue",
    "albastra": "blue", "calculator": "computer",
    "calculatorul": "computer", "romania": "romania",
    "romaniei": "romania", "slovacia": "slovakia",
    "slovaciei": "slovakia", "cehia": "czechia",
    "cehiei": "czechia", "germania": "germany",
    "germaniei": "germany", "franta": "france",
    "frantei": "france", "italia": "italy", "italiei": "italy",
    "spania": "spain", "spaniei": "spain",
    "portugalia": "portugal", "portugaliei": "portugal",
    "olanda": "netherlands", "olandei": "netherlands",
    "polonia": "poland", "poloniei": "poland",
    "austria": "austria", "austriei": "austria",
    "ucraina": "ukraine", "ucrainei": "ukraine",
    "ungaria": "hungary", "ungariei": "hungary",
    "croatia": "croatia", "serbia": "serbia",
    "slovenia": "slovenia", "rusia": "russia",
    "rusiei": "russia", "japonia": "japan", "china": "china",
    "europa": "europe", "europei": "europe",
    "america": "united_states", "rau": "river", "raul": "river",
    "dunare": "danube", "dunarea": "danube", "prut": "prut",
    "prutul": "prut", "mures": "mures", "muresul": "mures",
    "olt": "olt", "oltul": "olt", "siret": "siret",
    "siretul": "siret", "limba": "language", "limbii": "language",
    "romana": "romanian", "engleza": "english",
    "slovaca": "slovak", "maghiara": "hungarian",
    "creier": "brain", "creierul": "brain", "inima": "heart",
    "corp": "body", "corpul": "body", "energie": "energy",
    "energia": "energy", "caldura": "heat", "lumina": "light",
    "celula": "cell", "atom": "atom", "atomul": "atom",
    "electricitate": "electricity",
    "fotosinteza": "photosynthesis",
    "fotosintezei": "photosynthesis", "evolutie": "evolution",
    "tara": "country", "tarii": "country", "oras": "city",
    "orasul": "city", "continent": "continent",
    "planeta": "planet", "stea": "star", "steaua": "star",
    "organism": "organism", "albina": "bee",
    "paianjen": "spider", "ochi": "eye",
    "ureche": "ear", "aripa": "wing", "cal": "horse",
    "calul": "horse", "vaca": "cow", "oaie": "sheep",
    "capra": "goat", "soarece": "mouse", "lup": "wolf",
    "lupul": "wolf", "vulpe": "fox", "urs": "bear",
    "ursul": "bear", "leu": "lion", "fluture": "butterfly",
    "furnica": "ant", "bufnita": "owl", "vultur": "eagle",
    "rata": "duck", "gaina": "chicken", "munte": "mountain",
    "muntele": "mountain", "padure": "forest",
    "padurea": "forest", "mare": "sea", "marea": "sea",
    "lac": "lake", "lacul": "lake", "insula": "island",
    "desert": "desert", "carte": "book", "cartea": "book",
    "scoala": "school", "casa": "house", "masina": "car",
    "tren": "train", "trenul": "train", "avion": "airplane",
    "avionul": "airplane", "mancare": "food", "paine": "bread",
    "lapte": "milk", "timp": "time", "timpul": "time",
    "noapte": "night", "noaptea": "night", "an": "year",
    "anul": "year", "prieten": "friend", "familie": "family",
    "familia": "family", "copil": "child", "copilul": "child",
    "barbat": "man", "femeie": "woman", "dragoste": "love",
    "adevar": "truth", "intrebare": "question",
    "raspuns": "answer", "raspunsul": "answer",
    "cuvant": "word", "cuvantul": "word",
    "propozitie": "sentence", "numar": "number",
    "numarul": "number", "culoare": "color", "muzica": "music",
    "cantec": "song", "cantecul": "song",
    "bucuresti": "bucharest", "bucurestiul": "bucharest",
    "cluj": "cluj_napoca", "cluj napoca": "cluj_napoca",
    "timisoara": "timisoara", "iasi": "iasi",
    "constanta": "constanta", "craiova": "craiova",
    "brasov": "brasov", "galati": "galati",
    "ploiesti": "ploiesti", "oradea": "oradea",
    "budapesta": "budapest", "bratislava": "bratislava",
    "viena": "vienna", "praga": "prague", "varsovia": "warsaw",
    "berlin": "berlin", "berlinul": "berlin", "paris": "paris",
    "parisul": "paris", "londra": "london", "roma": "rome",
    "lisabona": "lisbon", "amsterdam": "amsterdam",
    "kiev": "kyiv", "capital": "capital", "judet": "county",
    "judetul": "county", "regiune": "region",
    "carpatii": "carpathians", "marea neagra": "black_sea",
    "delta dunarii": "danube_delta",
    "transilvania": "transylvania", "moldova": "moldova",
    "bulgaria": "bulgaria", "bulgariei": "bulgaria",
    "zorblax": "zorblax",
}
EN_CONCEPTS_RO: dict[str, str] = {}
for _ro, _en in RO_CONCEPTS.items():
    EN_CONCEPTS_RO.setdefault(_en, _ro)
RO_DISPLAY = {
    "romania": "România", "slovakia": "Slovacia",
    "czechia": "Cehia", "germany": "Germania", "france": "Franța",
    "italy": "Italia", "spain": "Spania", "portugal": "Portugalia",
    "netherlands": "Olanda", "poland": "Polonia",
    "austria": "Austria", "ukraine": "Ucraina",
    "hungary": "Ungaria", "croatia": "Croația",
    "serbia": "Serbia", "slovenia": "Slovenia", "russia": "Rusia",
    "japan": "Japonia", "china": "China", "europe": "Europa",
    "united_states": "Statele Unite",
    "united_kingdom": "Regatul Unit", "bucharest": "București",
    "cluj_napoca": "Cluj-Napoca", "timisoara": "Timișoara",
    "iasi": "Iași", "constanta": "Constanța", "craiova": "Craiova",
    "brasov": "Brașov", "galati": "Galați", "ploiesti": "Ploiești",
    "oradea": "Oradea", "budapest": "Budapesta",
    "bratislava": "Bratislava", "vienna": "Viena",
    "prague": "Praga", "warsaw": "Varșovia", "berlin": "Berlin",
    "paris": "Paris", "london": "Londra", "rome": "Roma",
    "lisbon": "Lisabona", "amsterdam": "Amsterdam",
    "kyiv": "Kiev", "danube": "Dunărea", "prut": "Prutul",
    "mures": "Mureșul", "olt": "Oltul", "siret": "Siretul",
    "penguin": "pinguinul", "bird": "pasărea", "dog": "câinele",
    "cat": "pisica", "mammal": "mamifer", "animal": "animal",
    "gravity": "gravitația", "rain": "ploaia", "sky": "cerul",
    "photosynthesis": "fotosinteza", "romanian": "româna",
    "english": "engleza", "slovak": "slovaca",
    "hungarian": "maghiara", "czech": "ceha", "german": "germana",
    "french": "franceza", "spanish": "spaniola",
    "italian": "italiana", "polish": "poloneza",
    "portuguese": "portugheza", "dutch": "olandeza",
    "russian": "rusa", "ukrainian": "ucraineana",
    "city": "oraș", "country": "țară", "river": "râu",
    "lake": "lac", "sea": "mare", "island": "insulă",
    "mountain": "munte", "region": "regiune", "county": "județ",
    "oxygen": "oxigenul", "energy": "energia",
    "romance_language": "limbă romanică",
    "indo_european_language": "limbă indo-europeană",
    "latin": "latina", "cloud_formation": "formarea norilor",
    "water_vapor": "vapori de apă", "sunlight": "lumina soarelui",
    "black_sea": "Marea Neagră", "carpathians": "Carpații",
    "southern_carpathians": "Carpații Meridionali",
    "danube_delta": "Delta Dunării",
    "transylvania": "Transilvania", "moldavia": "Moldova",
    "wallachia": "Muntenia", "dobrogea": "Dobrogea",
    "banat": "Banatul", "moldova": "Moldova",
    "bulgaria": "Bulgaria",
    "alba_county": "județul Alba", "alba_iulia": "Alba Iulia",
    "arad_county": "județul Arad", "arad": "Arad",
    "arges_county": "județul Argeș", "pitesti": "Pitești",
    "bacau_county": "județul Bacău", "bacau": "Bacău",
    "bihor_county": "județul Bihor", "oradea": "Oradea",
    "bistrita_nasaud_county": "județul Bistrița-Năsăud", "bistrita": "Bistrița",
    "botosani_county": "județul Botoșani", "botosani": "Botoșani",
    "brasov_county": "județul Brașov", "brasov": "Brașov",
    "braila_county": "județul Brăila", "braila": "Brăila",
    "buzau_county": "județul Buzău", "buzau": "Buzău",
    "caras_severin_county": "județul Caraș-Severin", "resita": "Reșița",
    "calarasi_county": "județul Călărași", "calarasi": "Călărași",
    "cluj_county": "județul Cluj", "cluj_napoca": "Cluj-Napoca",
    "constanta_county": "județul Constanța", "constanta": "Constanța",
    "covasna_county": "județul Covasna", "sfantu_gheorghe": "Sfântu Gheorghe",
    "dambovita_county": "județul Dâmbovița", "targoviste": "Târgoviște",
    "dolj_county": "județul Dolj", "craiova": "Craiova",
    "galati_county": "județul Galați", "galati": "Galați",
    "giurgiu_county": "județul Giurgiu", "giurgiu": "Giurgiu",
    "gorj_county": "județul Gorj", "targu_jiu": "Târgu Jiu",
    "harghita_county": "județul Harghita", "miercurea_ciuc": "Miercurea Ciuc",
    "hunedoara_county": "județul Hunedoara", "deva": "Deva",
    "ialomita_county": "județul Ialomița", "slobozia": "Slobozia",
    "iasi_county": "județul Iași", "iasi": "Iași",
    "ilfov_county": "județul Ilfov", "buftea": "Buftea",
    "maramures_county": "județul Maramureș", "baia_mare": "Baia Mare",
    "mehedinti_county": "județul Mehedinți", "drobeta_turnu_severin": "Drobeta-Turnu Severin",
    "mures_county": "județul Mureș", "targu_mures": "Târgu Mureș",
    "neamt_county": "județul Neamț", "piatra_neamt": "Piatra Neamț",
    "olt_county": "județul Olt", "slatina": "Slatina",
    "prahova_county": "județul Prahova", "ploiesti": "Ploiești",
    "satu_mare_county": "județul Satu Mare", "satu_mare": "Satu Mare",
    "salaj_county": "județul Sălaj", "zalau": "Zalău",
    "sibiu_county": "județul Sibiu", "sibiu": "Sibiu",
    "suceava_county": "județul Suceava", "suceava": "Suceava",
    "teleorman_county": "județul Teleorman", "alexandria": "Alexandria",
    "timis_county": "județul Timiș", "timisoara": "Timișoara",
    "tulcea_county": "județul Tulcea", "tulcea": "Tulcea",
    "vaslui_county": "județul Vaslui", "vaslui": "Vaslui",
    "valcea_county": "județul Vâlcea", "ramnicu_valcea": "Râmnicu Vâlcea",
    "vrancea_county": "județul Vrancea", "focsani": "Focșani",
}
RO_GENITIVE = {
    "romania": "României", "slovakia": "Slovaciei",
    "czechia": "Cehiei", "germany": "Germaniei",
    "france": "Franței", "italy": "Italiei", "spain": "Spaniei",
    "portugal": "Portugaliei", "netherlands": "Olandei",
    "poland": "Poloniei", "austria": "Austriei",
    "ukraine": "Ucrainei", "hungary": "Ungariei",
    "croatia": "Croației", "serbia": "Serbiei",
    "slovenia": "Sloveniei", "russia": "Rusiei",
    "japan": "Japoniei", "china": "Chinei", "europe": "Europei",
    "bulgaria": "Bulgariei", "moldova": "Moldovei",
}


def ro_name(term: str) -> str:
    return RO_DISPLAY.get(term, EN_CONCEPTS_RO.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


RO_EN_TRANSLATIONS = {
    "caine": "dog", "pisica": "cat", "cal": "horse",
    "vaca": "cow", "oaie": "sheep", "capra": "goat",
    "porc": "pig", "iepure": "rabbit", "urs": "bear",
    "leu": "lion", "tigru": "tiger", "elefant": "elephant",
    "maimuta": "monkey", "pasare": "bird", "peste": "fish",
    "rechin": "shark", "broasca": "frog", "sarpe": "snake",
    "fluture": "butterfly", "albina": "bee", "furnica": "ant",
    "paianjen": "spider", "pinguin": "penguin",
    "bufnita": "owl", "vultur": "eagle", "rata": "duck",
    "gaina": "chicken", "copac": "tree", "floare": "flower",
    "planta": "plant", "padure": "forest", "munte": "mountain",
    "rau": "river", "mare": "sea", "lac": "lake",
    "insula": "island", "apa": "water", "foc": "fire",
    "pamant": "earth", "soare": "sun", "luna": "moon",
    "stea": "star", "planeta": "planet", "ploaie": "rain",
    "zapada": "snow", "vant": "wind", "nor": "cloud",
    "casa": "house", "scoala": "school", "oras": "city",
    "tara": "country", "drum": "road", "pod": "bridge",
    "masina": "car", "tren": "train", "avion": "airplane",
    "nava": "ship", "carte": "book", "cuvant": "word",
    "propozitie": "sentence", "limba": "language",
    "intrebare": "question", "raspuns": "answer",
    "numar": "number", "timp": "time", "noapte": "night",
    "an": "year", "astazi": "today", "maine": "tomorrow",
    "ieri": "yesterday", "barbat": "man", "femeie": "woman",
    "copil": "child", "prieten": "friend", "familie": "family",
    "mama": "mother", "tata": "father", "sora": "sister",
    "frate": "brother", "inima": "heart", "creier": "brain",
    "corp": "body", "ochi": "eye", "ureche": "ear",
    "mana": "hand", "picior": "leg", "cap": "head",
    "mancare": "food", "paine": "bread", "lapte": "milk",
    "mar": "apple", "culoare": "color", "muzica": "music",
    "cantec": "song", "dragoste": "love", "adevar": "truth",
    "cunostinte": "knowledge", "memorie": "memory",
    "calculator": "computer", "functie": "function",
    "cod": "code", "greseala": "error", "exemplu": "example",
    "gravitatie": "gravity", "energie": "energy",
    "lumina": "light", "oxigen": "oxygen", "celula": "cell",
    "atom": "atom", "capitala": "capital",
    "multumesc": "thank you", "salut": "hello", "da": "yes",
    "nu": "no",
}
EN_RO_TRANSLATIONS = {v: k for k, v in RO_EN_TRANSLATIONS.items()}

RO_UNITS = {
    "mile": "miles", "kilometri": "kilometers", "km": "km",
    "metri": "meters", "m": "m", "centimetri": "centimeters",
    "cm": "cm", "milimetri": "millimeters", "mm": "mm",
    "grame": "grams", "g": "g", "kilograme": "kilograms",
    "kg": "kg", "tone": "tonnes", "litri": "liters", "l": "l",
    "ore": "hours", "minute": "minutes", "secunde": "seconds",
    "zile": "days", "saptamani": "weeks", "celsius": "celsius",
    "fahrenheit": "fahrenheit", "kelvin": "kelvin",
}


# Bulgarian concepts (run 17): Cyrillic forms as questions use
# them, incl. definite-article forms (пингвинът, столицата,
# фотосинтезата, дъжда) since Bulgarian attaches the article.
BG_CONCEPTS = {
    "пингвин": "penguin", "пингвинът": "penguin",
    "пингвина": "penguin", "птица": "bird", "птицата": "bird",
    "животно": "animal", "животното": "animal",
    "куче": "dog", "кучето": "dog", "котка": "cat",
    "котката": "cat", "бозайник": "mammal",
    "бозайникът": "mammal", "човек": "human", "хора": "human",
    "риба": "fish", "рибата": "fish", "акула": "shark",
    "жаба": "frog", "дърво": "tree", "дървото": "tree",
    "растение": "plant", "цвете": "flower",
    "гравитация": "gravity", "гравитацията": "gravity",
    "вода": "water", "водата": "water", "земя": "earth",
    "земята": "earth", "слънце": "sun", "слънцето": "sun",
    "луна": "moon", "луната": "moon", "дъжд": "rain",
    "дъжда": "rain", "дъждът": "rain", "огън": "fire",
    "кислород": "oxygen", "небе": "sky", "небето": "sky",
    "син": "blue", "синьо": "blue", "компютър": "computer",
    "българия": "bulgaria", "българията": "bulgaria",
    "русия": "russia", "украйна": "ukraine",
    "франция": "france", "германия": "germany",
    "словакия": "slovakia", "чехия": "czechia",
    "полша": "poland", "унгария": "hungary",
    "австрия": "austria", "италия": "italy",
    "испания": "spain", "португалия": "portugal",
    "холандия": "netherlands", "япония": "japan",
    "китай": "china", "румъния": "romania",
    "молдова": "moldova", "сърбия": "serbia",
    "гърция": "greece", "турция": "turkey",
    "северна македония": "north_macedonia",
    "европа": "europe", "америка": "united_states",
    "река": "river", "реката": "river", "дунав": "danube",
    "искър": "iskar", "марица": "maritsa", "струма": "struma",
    "тунджа": "tundzha", "янтра": "yantra", "осъм": "osam",
    "вит": "vit", "камчия": "kamchiya", "арда": "arda",
    "места": "mesta", "език": "language", "езика": "language",
    "български": "bulgarian", "българският": "bulgarian",
    "английски": "english", "словашки": "slovak",
    "руски": "russian", "украински": "ukrainian",
    "мозък": "brain", "сърце": "heart", "тяло": "body",
    "енергия": "energy", "топлина": "heat",
    "светлина": "light", "клетка": "cell", "атом": "atom",
    "електричество": "electricity",
    "фотосинтеза": "photosynthesis",
    "фотосинтезата": "photosynthesis",
    "еволюция": "evolution", "държава": "country",
    "град": "city", "градът": "city", "континент": "continent",
    "планета": "planet", "звезда": "star",
    "организъм": "organism", "пчела": "bee", "паяк": "spider",
    "око": "eye", "ухо": "ear", "крило": "wing",
    "кон": "horse", "крава": "cow", "овца": "sheep",
    "коза": "goat", "мишка": "mouse", "вълк": "wolf",
    "лисица": "fox", "заек": "hare", "мечка": "bear",
    "лъв": "lion", "пеперуда": "butterfly", "мравка": "ant",
    "кит": "whale", "бухал": "owl", "орел": "eagle",
    "патица": "duck", "кокошка": "chicken", "лебел": "swan",
    "планина": "mountain", "планина": "mountain",
    "гора": "forest", "гората": "forest", "море": "sea",
    "морето": "sea", "езеро": "lake", "остров": "island",
    "пустиня": "desert", "книга": "book", "училище": "school",
    "къща": "house", "кола": "car", "влак": "train",
    "самолет": "airplane", "храна": "food", "хляб": "bread",
    "мляко": "milk", "време": "time", "ден": "day",
    "нощ": "night", "година": "year", "приятел": "friend",
    "семейство": "family", "дете": "child", "мъж": "man",
    "жена": "woman", "любов": "love", "истина": "truth",
    "въпрос": "question", "отговор": "answer", "дума": "word",
    "изречение": "sentence", "число": "number",
    "числа": "number", "цвят": "color", "музика": "music",
    "песен": "song", "софия": "sofia", "пловдив": "plovdiv",
    "варна": "varna", "бургас": "burgas", "русе": "ruse",
    "стара загора": "stara_zagora",
    "велико търново": "veliko_tarnovo",
    "благоевград": "blagoevgrad", "видин": "vidin",
    "враца": "vratsa", "габрово": "gabrovo",
    "добрич": "dobrich", "кърджали": "kardzhali",
    "кюстендил": "kyustendil", "ловеч": "lovech",
    "монтана": "montana", "пазарджик": "pazardzhik",
    "перник": "pernik", "плевен": "pleven",
    "разград": "razgrad", "силистра": "silistra",
    "сливен": "sliven", "смолян": "smolyan",
    "търговище": "targovishte", "хасково": "haskovo",
    "шумен": "shumen", "ямбол": "yambol",
    "витоша": "vitosha", "рила": "rila", "пирин": "pirin",
    "родопи": "rhodope_mountains",
    "стара планина": "balkan_mountains",
    "мусала": "musala", "тракия": "thrace",
    "добруджа": "dobrudzha", "мизия": "moesia",
    "черно море": "black_sea", "егейско море": "aegean_sea",
    "париж": "paris", "лондон": "london", "берлин": "berlin",
    "варшава": "warsaw", "прага": "prague", "виена": "vienna",
    "рим": "rome", "лисабон": "lisbon",
    "братислава": "bratislava", "киев": "kyiv",
    "минск": "minsk", "букурещ": "bucharest",
    "будапеща": "budapest", "атина": "athens",
    "белград": "belgrade", "амстердам": "amsterdam",
    "столица": "capital", "столицата": "capital",
    "област": "oblast", "регион": "region",
    "zorblax": "zorblax",
}
EN_CONCEPTS_BG: dict[str, str] = {}
for _bg, _en in BG_CONCEPTS.items():
    EN_CONCEPTS_BG.setdefault(_en, _bg)
BG_DISPLAY = {
    "bulgaria": "България", "russia": "Русия",
    "ukraine": "Украйна", "france": "Франция",
    "germany": "Германия", "slovakia": "Словакия",
    "czechia": "Чехия", "poland": "Полша",
    "hungary": "Унгария", "austria": "Австрия",
    "italy": "Италия", "spain": "Испания",
    "portugal": "Португалия", "netherlands": "Холандия",
    "netherland": "Холандия", "japan": "Япония",
    "china": "Китай", "romania": "Румъния",
    "moldova": "Молдова", "serbia": "Сърбия",
    "greece": "Гърция", "turkey": "Турция",
    "north_macedonia": "Северна Македония",
    "europe": "Европа", "united_states": "САЩ",
    "united_kingdom": "Великобритания",
    "sofia": "София", "plovdiv": "Пловдив", "varna": "Варна",
    "burga": "Бургас", "burgas": "Бургас", "ruse": "Русе",
    "stara_zagora": "Стара Загора",
    "veliko_tarnovo": "Велико Търново",
    "blagoevgrad": "Благоевград", "vidin": "Видин",
    "vratsa": "Враца", "gabrovo": "Габрово",
    "dobrich": "Добрич", "kardzhali": "Кърджали",
    "kyustendil": "Кюстендил", "lovech": "Ловеч",
    "montana": "Монтана", "pazardzhik": "Пазарджик",
    "pernik": "Перник", "pleven": "Плевен",
    "razgrad": "Разград", "silistra": "Силистра",
    "sliven": "Сливен", "smolyan": "Смолян",
    "targovishte": "Търговище", "haskovo": "Хасково",
    "shumen": "Шумен", "yambol": "Ямбол",
    "vitosha": "Витоша", "rila": "Рила", "pirin": "Пирин",
    "rhodope_mountain": "Родопи",
    "rhodope_mountains": "Родопи",
    "balkan_mountain": "Стара планина",
    "balkan_mountains": "Стара планина",
    "musala": "Мусала", "thrace": "Тракия",
    "dobrudzha": "Добруджа", "moesia": "Мизия",
    "black_sea": "Черно море", "aegean_sea": "Егейско море",
    "danube": "Дунав", "iskar": "Искър", "maritsa": "Марица",
    "struma": "Струма", "tundzha": "Тунджа",
    "yantra": "Янтра", "osam": "Осъм", "vit": "Вит",
    "kamchiya": "Камчия", "arda": "Арда", "mesta": "Места",
    "paris": "Париж", "london": "Лондон", "berlin": "Берлин",
    "warsaw": "Варшава", "prague": "Прага", "vienna": "Виена",
    "rome": "Рим", "lisbon": "Лисабон",
    "bratislava": "Братислава", "kyiv": "Киев",
    "minsk": "Минск", "bucharest": "Букурещ",
    "budapest": "Будапеща", "athen": "Атина",
    "athens": "Атина", "belgrade": "Белград",
    "amsterdam": "Амстердам", "penguin": "пингвинът",
    "bird": "птица", "dog": "кучето", "cat": "котката",
    "mammal": "бозайник", "animal": "животно",
    "gravity": "гравитацията", "rain": "дъждът",
    "sky": "небето", "photosynthesis": "фотосинтезата",
    "bulgarian": "български", "english": "английски",
    "slovak": "словашки", "russian": "руски",
    "ukrainian": "украински", "romanian": "румънски",
    "hungarian": "унгарски", "czech": "чешки",
    "german": "немски", "french": "френски",
    "spanish": "испански", "italian": "италиански",
    "polish": "полски", "portuguese": "португалски",
    "dutch": "холандски", "macedonian": "македонски",
    "serbian": "сръбски", "city": "град", "country": "държава",
    "river": "река", "lake": "езеро", "sea": "море",
    "island": "остров", "mountain": "планина",
    "region": "регион", "oblast": "област",
    "province": "област", "oxygen": "кислород",
    "energy": "енергия", "european_union": "Европейският съюз",
    "nato": "НАТО", "south_slavic_language":
        "южнославянски език",
    "slavic_language": "славянски език",
    "cyrillic": "кирилица",
    "cloud_formation": "образуване на облаци",
    "water_vapor": "водна пара", "sunlight": "слънчева светлина",
    "blagoevgrad_oblast": "област Благоевград",
    "burgas_oblast": "област Бургас",
    "varna_oblast": "област Варна",
    "veliko_tarnovo_oblast": "област Велико Търново",
    "vidin_oblast": "област Видин",
    "vratsa_oblast": "област Враца",
    "gabrovo_oblast": "област Габрово",
    "dobrich_oblast": "област Добрич",
    "kardzhali_oblast": "област Кърджали",
    "kyustendil_oblast": "област Кюстендил",
    "lovech_oblast": "област Ловеч",
    "montana_oblast": "област Монтана",
    "pazardzhik_oblast": "област Пазарджик",
    "pernik_oblast": "област Перник",
    "pleven_oblast": "област Плевен",
    "plovdiv_oblast": "област Пловдив",
    "razgrad_oblast": "област Разград",
    "ruse_oblast": "област Русе",
    "silistra_oblast": "област Силистра",
    "sliven_oblast": "област Сливен",
    "smolyan_oblast": "област Смолян",
    "sofia_city_oblast": "област София-град",
    "sofia_oblast": "Софийска област",
    "stara_zagora_oblast": "област Стара Загора",
    "targovishte_oblast": "област Търговище",
    "haskovo_oblast": "област Хасково",
    "shumen_oblast": "област Шумен",
    "yambol_oblast": "област Ямбол",
}
# "на България" style: Bulgarian has no cases, the country name
# after на is unchanged, so this maps like the other genitives.
BG_GENITIVE = {
    "bulgaria": "България", "russia": "Русия",
    "ukraine": "Украйна", "france": "Франция",
    "germany": "Германия", "slovakia": "Словакия",
    "czechia": "Чехия", "poland": "Полша",
    "hungary": "Унгария", "austria": "Австрия",
    "italy": "Италия", "spain": "Испания",
    "portugal": "Португалия", "romania": "Румъния",
    "serbia": "Сърбия", "greece": "Гърция",
    "turkey": "Турция", "north_macedonia": "Северна Македония",
}


def bg_name(term: str) -> str:
    return BG_DISPLAY.get(term, EN_CONCEPTS_BG.get(
        term, DISPLAY_NAMES.get(term, term.replace("_", " "))))


BG_EN_TRANSLATIONS = {
    "куче": "dog", "котка": "cat", "кон": "horse",
    "крава": "cow", "овца": "sheep", "коза": "goat",
    "свиня": "pig", "заек": "rabbit", "мечка": "bear",
    "лъв": "lion", "тигър": "tiger", "слон": "elephant",
    "маймуна": "monkey", "птица": "bird", "риба": "fish",
    "акула": "shark", "жаба": "frog", "змия": "snake",
    "пеперуда": "butterfly", "пчела": "bee", "мравка": "ant",
    "паяк": "spider", "пингвин": "penguin", "бухал": "owl",
    "орел": "eagle", "патица": "duck", "кокошка": "chicken",
    "дърво": "tree", "цвете": "flower", "растение": "plant",
    "гора": "forest", "планина": "mountain", "река": "river",
    "море": "sea", "езеро": "lake", "остров": "island",
    "вода": "water", "огън": "fire", "земя": "earth",
    "слънце": "sun", "луна": "moon", "звезда": "star",
    "планета": "planet", "дъжд": "rain", "сняг": "snow",
    "вятър": "wind", "облак": "cloud", "къща": "house",
    "училище": "school", "град": "city", "държава": "country",
    "път": "road", "мост": "bridge", "кола": "car",
    "влак": "train", "самолет": "airplane", "кораб": "ship",
    "книга": "book", "дума": "word", "изречение": "sentence",
    "език": "language", "въпрос": "question",
    "отговор": "answer", "число": "number", "време": "time",
    "ден": "day", "нощ": "night", "година": "year",
    "днес": "today", "утре": "tomorrow", "вчера": "yesterday",
    "мъж": "man", "жена": "woman", "дете": "child",
    "приятел": "friend", "семейство": "family",
    "майка": "mother", "баща": "father", "сестра": "sister",
    "брат": "brother", "сърце": "heart", "мозък": "brain",
    "тяло": "body", "око": "eye", "ухо": "ear", "ръка": "hand",
    "крак": "leg", "глава": "head", "храна": "food",
    "хляб": "bread", "мляко": "milk", "ябълка": "apple",
    "цвят": "color", "музика": "music", "песен": "song",
    "любов": "love", "истина": "truth", "знание": "knowledge",
    "памет": "memory", "компютър": "computer",
    "функция": "function", "код": "code", "грешка": "error",
    "пример": "example", "гравитация": "gravity",
    "енергия": "energy", "светлина": "light",
    "топлина": "heat", "кислород": "oxygen",
    "клетка": "cell", "атом": "atom", "столица": "capital",
    "благодаря": "thank you", "здравей": "hello",
    "да": "yes", "не": "no",
}
EN_BG_TRANSLATIONS = {v: k for k, v in BG_EN_TRANSLATIONS.items()}

BG_UNITS = {
    "миля": "miles", "мили": "miles",
    "километър": "kilometers", "километра": "kilometers",
    "километри": "kilometers", "км": "km",
    "метър": "meters", "метра": "meters", "метри": "meters",
    "м": "m", "сантиметър": "centimeters",
    "сантиметра": "centimeters", "сантиметри": "centimeters",
    "см": "cm", "милиметър": "millimeters",
    "милиметра": "millimeters", "мм": "mm",
    "грам": "grams", "грама": "grams", "грамове": "grams",
    "г": "g", "килограм": "kilograms",
    "килограма": "kilograms", "килограми": "kilograms",
    "кг": "kg", "тон": "tonnes", "тона": "tonnes",
    "литри": "liters", "литър": "liters", "литра": "liters",
    "л": "l", "час": "hours", "часа": "hours",
    "часове": "hours", "минута": "minutes",
    "минути": "minutes", "секунда": "seconds",
    "секунди": "seconds", "ден": "days", "дни": "days",
    "седмица": "weeks", "седмици": "weeks",
    "градус": "celsius", "градуса": "celsius",
    "целзий": "celsius", "фаренхайт": "fahrenheit",
    "келвин": "kelvin",
}


# Display names for terms whose normalized form lost a final "s".
DISPLAY_NAMES = {"pari": "Paris", "athen": "Athens", "brussel": "Brussels",
                 "mar": "Mars", "al": "Alps", "tatra": "Tatras",
                 "buenos_aire": "Buenos Aires",
                 "mexico_city": "Ciudad de México",
                 "guatemala_city": "Ciudad de Guatemala",
                 "panama_city": "Ciudad de Panamá",
                 "san_jose": "San José", "bogota": "Bogotá",
                 "asuncion": "Asunción", "lima": "Lima",
                 "santo_domingo": "Santo Domingo"}


def translate_concept(term: str) -> str:
    # Strip leading articles (der/die/das/ein/eine/einen, the/a/an) so
    # "einen Hund" and "die Schwerkraft" resolve to their concepts.
    # Dutch multiword names first: "den" is a German article below,
    # so "Den Haag" would otherwise lose its first word.
    whole = " ".join(term.strip().lower().replace("-", " ").split())
    if whole.startswith("област "):
        # "област Пловдив" -> plovdiv_oblast (Bulgarian provinces
        # are named after their capital city).
        base = BG_CONCEPTS.get(whole[len("област "):])
        if base:
            return f"{base}_oblast"
    if whole in BG_CONCEPTS:
        return BG_CONCEPTS[whole]
    if whole in RO_CONCEPTS:
        return RO_CONCEPTS[whole]
    if whole in HU_CONCEPTS:
        return HU_CONCEPTS[whole]
    if whole in UK_CONCEPTS:
        return UK_CONCEPTS[whole]
    if whole in RU_CONCEPTS:
        return RU_CONCEPTS[whole]
    if whole in NL_CONCEPTS:
        return NL_CONCEPTS[whole]
    parts = term.strip().split()
    while parts and parts[0].lower() in {
            "der", "die", "das", "den", "ein", "eine", "einen", "einem",
            "the", "a", "an", "el", "la", "los", "las", "un", "una",
            "unos", "unas", "le", "les", "une", "des", "du", "au",
            "aux", "l", "il", "lo", "gli", "uno", "d", "dell", "della",
            "del", "dello", "dei", "delle", "degli",
            "o", "os", "as", "um", "uma", "uns", "umas",
            "de", "het", "een", "un", "niste"}:
        parts = parts[1:]
    normalized = normalize_term(" ".join(parts))
    return BG_CONCEPTS.get(
        " ".join(parts).lower().replace("-", " "),
        RO_CONCEPTS.get(
        " ".join(parts).lower().replace("-", " "),
        HU_CONCEPTS.get(
        " ".join(parts).lower().replace("-", " "),
        UK_CONCEPTS.get(
        " ".join(parts).lower().replace("-", " "),
        RU_CONCEPTS.get(
        " ".join(parts).lower().replace("-", " "),
        NL_CONCEPTS.get(
        " ".join(parts).lower().replace("-", " "),
        NL_CONCEPTS.get(normalized, PT_CONCEPTS.get(
        normalized, PL_CONCEPTS.get(
        normalized,
        DE_CONCEPTS.get(
            normalized,
            CS_CONCEPTS.get(normalized,
                        SK_CONCEPTS.get(
                            normalized,
                            FR_CONCEPTS.get(
                                normalized,
                                IT_CONCEPTS.get(
                                    normalized,
                                    ES_CONCEPTS.get(normalized,
                                                    normalized)))))))))))))))


# Modifier tails that describe HOW to explain, not WHAT to explain:
# "vysvetli fotosyntezu ako pre dieta" / "explain gravity in simple
# words" must resolve to the head concept, otherwise retrieval keys
# on "dieta"/"words" and returns a vocabulary template about them.
_CONCEPT_MODIFIER_TAILS = (
    " ako pre dieta", " ako dietatu", " jednoducho", " prosim",
    " in simple words", " simply", " please", " pls", " for a child",
    " like i am five", " like im five", " like i m five",
    " step by step", " krok za krokom", " ako pre dieta",
    " en palabras simples", " simplement", " einfach",
    " in parole semplici", " semplicemente",
    " w prostych slowach", " krok po kroku", " jak dla dziecka",
    " prosze", " em palavras simples", " passo a passo",
    " como para uma crianca", " por favor",
    " in eenvoudige woorden", " stap voor stap", " alsjeblieft",
    " voor een kind",
    " простыми словами", " пожалуйста", " как для ребенка",
    " пошагово", " просто",
    " простими словами", " будь ласка", " як для дитини",
    " покроково", " просто",
    " egyszeruen", " kerlek", " lepesrol lepesre",
    " mint egy gyereknek",
    " с прости думи", " моля", " като за дете", " стъпка по стъпка",
)
_CONCEPT_HEAD_ARTICLES = {
    "the", "a", "an", "la", "le", "les", "el", "los", "las", "il",
    "lo", "gli", "un", "una", "uno", "une", "des", "der", "die",
    "das", "den", "l", "o", "os", "as", "um", "uma", "de", "het",
    "een", "a", "az",
}


def clean_concept(topic: str) -> str:
    """Head concept of an explain/what-is topic phrase."""
    text = " ".join(str(topic).lower().strip(" .!?").split())
    for tail in _CONCEPT_MODIFIER_TAILS:
        if text.endswith(tail):
            text = text[: -len(tail)].strip()
    parts = text.split()
    while parts and parts[0] in _CONCEPT_HEAD_ARTICLES:
        parts = parts[1:]
    return " ".join(parts)


GENERIC_PHRASES = (
    "as an ai", "i understand your concern", "that's a great question",
    "in today's fast-paced world", "delve into", "it's important to note",
)


@dataclass
class Response:
    text: str
    intent: str
    effort: Effort
    confidence: float = 0.5
    template_ids: list[str] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    corrections: dict = field(default_factory=dict)
    message_id: int | None = None


class LiaEngine:
    def __init__(self, memory_path: str | Path = ":memory:",
                 template_path: str | Path = ":memory:",
                 load_seed: bool = True,
                 low_memory: bool | None = None, *,
                 defer_packs: bool = False) -> None:
        """``low_memory`` (or env LIA_LOW_MEMORY=1): lean SQLite
        caches + bounded retrieval candidates, and a 2x reasoning
        operation/time budget -- slower, but no extra RAM for the
        extra thinking (see templates.TemplateStore / reasoning)."""
        self.low_memory = low_memory_enabled(low_memory)
        self._template_path = template_path
        self.kb = KnowledgeBase()
        self.language = LanguageProcessor()
        self.memory = Memory(memory_path)
        self.templates = TemplateStore(template_path,
                                       low_memory=self.low_memory)
        self.reasoner = Reasoner(
            self.kb, budget_scale=2.0 if self.low_memory else 1.0)
        self.planner = Planner()
        self.predictor = PredictionEngine()
        self._recent_template_ids: list[str] = []
        self._reaction_idx = 0
        # respond() mutates context/vocabulary/knowledge; serialize it
        # so GUI background threads cannot interleave two answers.
        self._respond_lock = threading.RLock()
        self._context: dict = {}
        self._active_chat = None
        self._chat_contexts = {}
        self.packs_pending = load_seed and defer_packs
        self._closed = False
        self.seed_counts: dict = {}
        if load_seed:
            self.seed_counts["knowledge"] = self.kb.load_json_file(
                DATA_DIR / "seed_knowledge.json")
            self.seed_counts["knowledge_ru"] = \
                self.kb.load_russian_facts()
            self.seed_counts["knowledge_uk"] = \
                self.kb.load_ukrainian_facts()
            self.seed_counts["knowledge_ro"] = \
                self.kb.load_romanian_facts()
            self.seed_counts["knowledge_bg"] = \
                self.kb.load_bulgarian_facts()
            self.seed_counts["knowledge_relationships"] = \
                self.kb.load_general_relationship_facts()
            if self.packs_pending:
                self.seed_counts["templates"] = self.templates.load_json_file(
                    DATA_DIR / "seed_templates.json")
            else:
                self._load_templates_cached()
            # Exact reference lookup is available from the very first turn.
            # It is separate from the legacy SQLite cache and its digest.
            from .reference import Library
            self.templates.reference = Library(DATA_DIR / "reference")
            self.seed_counts["reference"] = self.templates.reference.total
            self._extend_vocabulary()

    def finish_loading(self) -> None:
        """Build independently. A failed import leaves the seed store usable."""
        if not self.packs_pending:
            return
        loader = LiaEngine(load_seed=False, low_memory=self.low_memory)
        loader._template_path = self._template_path
        try:
            loader._load_templates_cached(require_disk=True)
            with self._respond_lock:
                if self._closed or not self.packs_pending:
                    return
                old = self.templates
                loader.templates.reference = old.reference
                self.templates = loader.templates
                self.seed_counts.update(loader.seed_counts)
                self.packs_pending = False
                old.close()
        finally:
            if self.templates is not loader.templates:
                loader.templates.close()
            loader.memory.close()

    def _load_templates_cached(self, *, require_disk=False) -> None:
        """Load seed + packs, using a SQLite snapshot cache when possible.

        The cache key hashes the seed file and pack manifest, so any data
        change rebuilds it. A cache whose template count does not match
        seed+manifest is discarded and rebuilt (never trusted blindly).
        """
        import json as _json
        seed_path = DATA_DIR / "seed_templates.json"
        pack_dir = DATA_DIR / "packs"
        manifest_path = pack_dir / "manifest.json"
        expected = None
        digest = hashlib.sha256(b"lia-template-cache-v2")
        digest.update(seed_path.read_bytes())
        if manifest_path.exists():
            manifest = _json.loads(manifest_path.read_text("utf-8"))
            digest.update(manifest_path.read_bytes())
            seed_count = len(_json.loads(
                seed_path.read_text("utf-8"))["templates"])
            expected = seed_count + sum(e["count"] for e in manifest["packs"])
        # Cache lives next to the app's own template DB when the
        # caller gave one (GUI storage dir; on Android Path.home()
        # may be unwritable), else ~/.cache. LIA_CACHE_DIR wins.
        _default_cache = Path.home() / ".cache" / "lia-2.0"
        if str(self._template_path) not in (":memory:", ""):
            _default_cache = (Path(self._template_path).expanduser()
                              .parent / ".lia-cache")
        cache_dir = Path(os.environ.get("LIA_CACHE_DIR",
                                        _default_cache))
        cache_file = cache_dir / f"templates-{digest.hexdigest()[:16]}.db"
        if expected is not None and cache_file.exists():
            try:
                # Open the snapshot cache file-backed instead of
                # restoring it into an in-memory DB: at 486k templates
                # the in-memory copy costs gigabytes of RAM (mega run
                # 12 measured ~2.5 GB), the file-backed store pages
                # from disk with a bounded cache. If anything writes
                # to it, the count check below discards and rebuilds
                # it next start, so it stays self-healing.
                self.templates.close()
                self.templates = TemplateStore(cache_file, low_memory=self.low_memory)
                if len(self.templates) == expected:
                    self.seed_counts["templates"] = {"cached": True}
                    self.seed_counts["packs"] = {"cached": True}
                    return
                self.templates.close()
                self.templates = TemplateStore(
                    low_memory=self.low_memory)
            except Exception:
                try:
                    self.templates.close()
                except Exception:
                    pass
                self.templates = TemplateStore(
                    low_memory=self.low_memory)
                # corrupt cache: fall through and rebuild
        # Build the cache file-backed directly: loading 486k+
        # templates into an in-memory DB first (then snapshotting)
        # peaked at ~2.5 GB RAM in mega run 12. A temp file store
        # pages to disk; on success it becomes the cache and is
        # reopened file-backed. Any failure falls back to memory.
        tmp_file = None
        if expected is not None:
            try:
                cache_dir.mkdir(parents=True, exist_ok=True)
                tmp_file = cache_file.with_suffix(
                    f".tmp-{os.getpid()}-{threading.get_ident()}")
                if tmp_file.exists():
                    tmp_file.unlink()
                self.templates.close()
                self.templates = TemplateStore(tmp_file, low_memory=self.low_memory)
                self.templates.fast_bulk_mode()
            except Exception:
                if require_disk:
                    raise
                tmp_file = None
                try:
                    self.templates.close()
                except Exception:
                    pass
                self.templates = TemplateStore(
                    low_memory=self.low_memory)
        # Always merge seed templates: deduplication makes this safe for a
        # persistent store and lets app updates add new seeds.
        self.seed_counts["templates"] = self.templates.load_json_file(
            seed_path)
        # Template packs (JSONL + manifest) bulk-load into the same SQLite
        # store; exact dedup makes re-loading a persistent store safe.
        self.seed_counts["packs"] = self.templates.load_pack_dir(pack_dir)
        if tmp_file is not None:
            # Always finish bulk mode (indexes, synchronous back on),
            # even on a count mismatch: serving from the tmp store
            # without indexes was a run-14 checker finding.
            try:
                self.templates.finish_bulk_mode()
            except Exception:
                if require_disk:
                    raise
            if require_disk and len(self.templates) != expected:
                raise RuntimeError("Incomplete library index")
            if len(self.templates) == expected:
                try:
                    self.templates.close()
                    tmp_file.replace(cache_file)
                    reopened = TemplateStore(
                        cache_file, low_memory=self.low_memory)
                    if len(reopened) == expected:
                        self.templates = reopened
                    else:
                        # Never serve an empty/short library from a
                        # failed cache swap: rebuild in memory.
                        reopened.close()
                        raise RuntimeError("cache reopen mismatch")
                except Exception:
                    if require_disk:
                        raise
                    # The loaded tmp store is gone or unusable;
                    # reload seed+packs into memory rather than
                    # silently serving 0 templates (run 14).
                    try:
                        self.templates.close()
                    except Exception:
                        pass
                    self.templates = TemplateStore(
                        low_memory=self.low_memory)
                    self.templates.load_json_file(seed_path)
                    self.templates.load_pack_dir(pack_dir)

    def close(self) -> None:
        """Release SQLite stores (eval creates an engine per case;
        without closing, in-memory template DBs accumulate)."""
        with self._respond_lock:
            self._closed = True
            self.templates.close()
            self.memory.close()

    def _extend_vocabulary(self) -> None:
        terms: list[str] = []
        for fact in self.kb.facts:
            terms += [fact.subject, fact.object]
        self.language.add_vocabulary(terms)

    # -- helpers ----------------------------------------------------------------
    def _pick_template(self, query: str, intent: str,
                       values: dict, language: str | None = None
                       ) -> tuple[str, list[str]]:
        # Language filter is strict when requested: answering an
        # English "cool" with a Czech opinion template (Andrej's
        # Windows test) is a relevance failure, not a fallback.
        results = self.templates.search(
            query, intent=intent, limit=20, language=language,
            exclude_ids=self._recent_template_ids[-5:])
        if language:
            results = [r for r in results
                       if r.template.language == language]
        # Intent in search is only a ranking boost, so a keyword-rich
        # vocabulary template can outrank the requested intent (the
        # honest-unknown reply used to come back as a translation
        # template). Exact intent wins; with a language requested, no
        # exact-intent template means the localized fallback, never a
        # wrong-intent template in the right language.
        exact = [r for r in results if r.template.intent == intent]
        if exact:
            results = exact
        elif language:
            return "", []
        if not results and not language:
            results = self.templates.search(
                query, limit=3,
                exclude_ids=self._recent_template_ids[-5:])
        if not results:
            return "", []
        best = results[0].template
        self._recent_template_ids.append(best.id)
        return best.render(values), [best.id]

    @staticmethod
    def _is_generic(text: str) -> bool:
        lowered = text.lower()
        return any(phrase in lowered for phrase in GENERIC_PHRASES)

    def _honest_unknown(self, topic: str,
                        language: str = "en") -> str:
        if topic in {"smalltalk", "reaction", "greeting", "thanks",
                     "farewell", "identity", "capabilities",
                     "statement", "question", "followup", "opinion"}:
            topic = ""
        if language == "en":
            return (f"{topic or 'That term'} is not in my knowledge yet. "
                    "Where did you see it? A sentence around it would help me work out the meaning.")
        if language == "sk":
            return (f"Zatiaľ neviem spoľahlivo určiť, čo znamená „{topic or 'to'}“. "
                    "V akej vete sa to objavilo? Skúsime význam odvodiť zo súvislostí.")
        text, _ = self._pick_template(
            f"unknown {topic}", "unknown", {"topic": topic or "that"},
            language=language)
        if text:
            return text
        fallbacks = {
            "sk": (f"O téme {topic or 'toto'} zatiaľ neviem dosť na "
                   "spoľahlivú odpoveď. Čo presne by si chcel vedieť?"),
            "cs": (f"O tématu {topic or 'tohle'} zatím nevím dost na "
                   "spolehlivou odpověď. Co přesně bys chtěl vědět?"),
            "de": (f"Über {topic or 'das'} weiß ich noch nicht genug für "
                   "eine zuverlässige Antwort. Was genau möchtest du wissen?"),
            "es": (f"Todavía no sé suficiente sobre {topic or 'eso'} para "
                   "responder con fiabilidad. ¿Qué quieres saber exactamente?"),
            "it": (f"Non so ancora abbastanza su "
                   f"{topic or 'questo'} per rispondere in modo "
                   "affidabile. Cosa vuoi sapere esattamente?"),
            "pl": (f"Nie wiem jeszcze wystarczająco dużo o "
                   f"{topic or 'tym'}, żeby odpowiedzieć niezawodnie. "
                   "Co dokładnie chcesz wiedzieć?"),
            "pt": (f"Ainda não sei o suficiente sobre "
                   f"{topic or 'isso'} para responder com confiança. "
                   "O que queres saber exatamente?"),
            "nl": (f"Ik weet nog niet genoeg over "
                   f"{topic or 'dat'} om betrouwbaar te antwoorden. "
                   "Wat wil je precies weten?"),
            "ru": (f"Я пока знаю недостаточно о теме "
                   f"{topic or 'этом'}, чтобы ответить надёжно. "
                   "Что именно ты хочешь узнать?"),
            "uk": (f"Я поки знаю недостатньо про "
                   f"{topic or 'це'}, щоб відповісти надійно. "
                   "Що саме ти хочеш дізнатися? Можу натомість "
                   "допомогти з пов'язаною темою, обчисленням, "
                   "кодом або перекладом слова."),
            "bg": (f"Все още не знам достатъчно за "
                   f"{topic or 'това'}, за да отговоря сигурно. "
                   "Какво точно искаш да знаеш? Мога вместо това "
                   "да помогна със свързана тема, изчисление, "
                   "код или превод на дума."),
            "ro": (f"Încă nu știu destule despre "
                   f"{topic or 'asta'} ca să răspund sigur. "
                   "Ce vrei să știi exact? Te pot ajuta în schimb "
                   "cu un subiect apropiat, un calcul, cod sau "
                   "traducerea unui cuvânt."),
            "hu": (f"Erről még nem tudok eleget ({topic or 'ez'}) "
                   "a megbízható válaszhoz. Pontosan mit szeretnél "
                   "tudni? Segíthetek kapcsolódó témában, "
                   "számolásban, kódban vagy fordításban is."),
            "fr": (f"Je ne sais pas encore assez de choses sur "
                   f"{topic or 'cela'} pour répondre de façon fiable. "
                   "Que veux-tu savoir exactement ?"),
        }
        return fallbacks.get(
            language,
            f"I do not know enough about {topic or 'that'} yet to answer "
            "reliably. What exactly would you like to know?")

    def _pick_slovak_template(self, query: str, intent: str,
                              values: dict) -> tuple[str, list[str]]:
        return self._pick_language_template(query, intent, values, "sk")

    def _pick_language_template(self, query: str, intent: str,
                                values: dict, language: str
                                ) -> tuple[str, list[str]]:
        results = self.templates.search(
            query, intent=intent, limit=20, language=language,
            exclude_ids=self._recent_template_ids[-5:])
        # Prefer templates of the requested intent in that language;
        # keyword hits alone can surface e.g. verb-conjugation
        # templates for "Wer bist du?" over identity templates.
        exact = [r.template for r in results
                 if r.template.language == language
                 and r.template.intent == intent]
        if intent == "thanks" and "feedback" not in query.lower() \
                and "vazb" not in query.lower():
            # Answering plain thanks with "thanks for the feedback"
            # is a non sequitur; prefer a plain acknowledgement.
            plain = [t for t in exact
                     if "väzbu" not in t.text and "vazbu" not in t.text
                     and "feedback" not in t.text.lower()]
            exact = plain or exact
            _ack = {"ru": "пожалуйста", "uk": "будь ласка",
                    "sk": "rado sa stalo",
                    "cs": "rádo se stalo", "en": "welcome",
                    "de": "gern geschehen", "it": "prego",
                    "es": "de nada", "fr": "de rien",
                    "pl": "proszę", "pt": "de nada",
                    "nl": "graag gedaan",
                    "hu": "szivesen",
                    "bg": "моля",
                    "ro": "plăcere"}.get(language)
            if _ack:
                _plain_ack = [t for t in exact
                              if _ack in t.text.lower()]
                exact = _plain_ack or exact
        if not exact:
            # Keyword search may miss every intent template (e.g.
            # "Wie heißt du?" shares no keyword with "Ich heiße
            # LIA"); fall back to the intent index in that language.
            exact = [t for t in self.templates.by_intent(intent, limit=50)
                     if t.language == language
                     and t.id not in self._recent_template_ids[-5:]]
        if not exact:
            return "", []
        best = exact[0]
        self._recent_template_ids.append(best.id)
        return best.render(values), [best.id]

    # -- main entry ----------------------------------------------------------------
    def forget_context(self, conversation_id=None):
        """Clear chat-local working memory without replaying or erasing history."""
        with self._respond_lock:
            self._chat_contexts.pop(conversation_id, None)
            if self._active_chat == conversation_id:
                self._context = {}
            if conversation_id:
                self.memory.forget_state(conversation_id)

    def _activate_context(self, conversation_id):
        """Activate a chat without replaying messages. Caller holds the turn lock."""
        from .working import restore
        if conversation_id != self._active_chat:
            self._chat_contexts[self._active_chat] = self._context
            if len(self._chat_contexts) > 32:
                del self._chat_contexts[next(iter(self._chat_contexts))]
            self._context = self._chat_contexts.pop(conversation_id, None)
            if self._context is None:
                self._context = restore(self.memory.working_state(conversation_id)) if conversation_id else {}
            self._active_chat = conversation_id
        return self._context

    def studio_snapshot(self, conversation_id):
        """Read the current immutable project specifications, including after a restart."""
        with self._respond_lock:
            ctx = self._activate_context(conversation_id)
            return {k: ctx.get(k) for k in ("song", "picture", "last_intent")}

    def render_project(self, conversation_id, project, cancel=None):
        """Commit a visual editor render with its chat's undo record in a single transaction."""
        from .prism import Picture, image_turn
        from .music import Song, music_turn
        from .projects import remember
        from .working import serialize
        if not isinstance(project,(Picture,Song)):
            raise ValueError("Expected a Prism or Pulse project.")
        with self._respond_lock:
            ctx = self._activate_context(conversation_id)
            if cancel and cancel.is_set():
                raise InterruptedError("Cancelled")
            if isinstance(project, Picture):
                key,kind="picture","image"
                text,new=image_turn("",None,None,snapshot=project,cancel=cancel)
            else:
                key,kind="song","music"
                text,new=music_turn("",None,snapshot=project,cancel=cancel)
            if cancel and cancel.is_set():
                raise InterruptedError("Cancelled")
            if new is None:
                raise ValueError(text)
            revised = dict(ctx)
            remember(revised,kind,ctx.get(key),new)
            revised.update({key:new,"last_intent":kind,"last_reply":text})
            mid=self.memory.add_message(conversation_id,"lia",text,snapshot=serialize(revised))
            if mid < 0:
                raise ValueError("The destination chat no longer exists.")
            self._context = revised
            return text,mid

    def respond(self, message: str, effort: Effort = Effort.AUTO,
                conversation_id: Optional[str] = None,
                store_as: Optional[str] = None, *, limits=None, cancel=None,
                observe=None) -> Response:
        """Run one PI turn. An attachment's expanded prompt is transient.

        observe(Activity) reports real solver events on the calling thread.
        cancel is a threading.Event. Cancellation rolls back the turn.
        """
        from copy import deepcopy
        from .deliberation import Turn, LimitReached
        from .working import serialize
        from .interpretation import route
        from .inspection import encode_message_details, inspect_response
        effort = Effort(effort)
        archived = message if store_as is None else store_as
        with self._respond_lock, Turn(effort, limits, cancel, observe) as turn:
            turn.store = self.memory
            turn.library = self.templates.reference
            turn.event("read", "Reading the request")
            self._activate_context(conversation_id)
            previous = self._context
            self._context = deepcopy(previous)
            try:
                try:
                    result = None
                    if archived == message:
                        result = route(message, self._context, turn, self.kb, self.memory, conversation_id)
                    if result is None:
                        turn.event("route", "Intent, context and local tools")
                        response = self._respond_locked(message, effort, conversation_id, store_as)
                        self._context.pop("reasoning_state", None)
                        if archived == message and response.confidence <= .4 and not message.lstrip().startswith("/"):
                            from .reference_queries import query
                            state = {}
                            result = query(message, {}, state, turn, fallback=True)
                            if result:
                                self._context["reasoning_state"] = state
                    if result is not None:
                        response = Response(result.text, result.intent, turn.effort,
                                            result.score, template_ids=turn.references,
                                            trace=list(result.evidence),
                                            corrections=turn.corrections)
                        self._context.update(last_intent=result.intent, last_reply=result.text[:1800],
                                             last_user_text=message[:1800], last_text=normalize(message),
                                             last_uncertain=result.score <= 0.4,
                                             last_language=turn.language, dialogue=None)
                    # Exclude attached content even from the next turn's snapshot.
                    if archived != message:
                        self._context = previous
                        turn.writes.clear()
                    turn.check(timed=turn.limits.seconds is not None)
                except LimitReached as exc:
                    self._context = previous
                    turn.writes.clear()
                    turn.event("limit", str(exc))
                    response = Response(f"I reached the {exc} limit before I could verify an answer. "
                                        "Try a higher limit or split the request into smaller steps.",
                                        "inconclusive", turn.effort, 0.0)
                turn.event("compose", f"Prepared {response.intent} answer")
                response.trace = [*turn.summary(), *response.trace]
                if conversation_id:
                    details = encode_message_details("Reasoning", inspect_response(response))
                    mid = self.memory.add_turn(conversation_id, archived, response.text,
                                               details, serialize(self._context), turn.writes)
                    if mid > 0:
                        response.message_id = mid
                    else:
                        self._context = previous
                elif turn.writes:
                    self.memory.apply(turn.writes)
                return response
            except BaseException:
                self._context = previous
                raise

    def _respond_locked(self, message: str, effort: Effort = Effort.AUTO,
                        conversation_id: Optional[str] = None,
                        store_as: Optional[str] = None) -> Response:
        from .deliberation import active as current_turn
        turn = current_turn.get()
        cancel = turn.cancel if turn else None
        _respond_started = _time.monotonic()
        if store_as is None or store_as == message:
            from .music import music_turn
            from .prism import image_turn, soundtrack, cover_for
            active = self._context.get("last_intent")
            previous_song = self._context.get("song")
            previous_image = self._context.get("picture")
            request = message.lower().strip(" .!?")
            from .projects import history, remember
            undo=re.fullmatch(r"(undo|redo)(?: (?:the )?(?:last )?(?:change|edit))?",request)
            from .quantities import reason as count_reason
            counts=count_reason(request,self._context)
            from .creative_edits import sequence
            from .studio_recall import inspect as inspect_studio, instruments
            recalled = inspect_studio(request,self._context) if not counts else None
            chain = sequence(request,self._context) if not counts and not recalled else None
            if recalled:
                kind, tool, text = "creative_recall", "LIA", recalled
            elif chain:
                kind, snapshot, text = chain
                tool = "Prism" if kind=="image" else "Pulse"
                if snapshot is None:
                    kind="creative_recall"
                elif kind=="image":
                    text,self._context["picture"]=image_turn("",previous_image,previous_song,snapshot=snapshot, cancel=cancel)
                else:
                    text,self._context["song"]=music_turn("",previous_song,snapshot=snapshot, cancel=cancel)
            elif counts:
                kind,tool,text="quantities","count graph",counts
            elif undo and active in ("image","music"):
                text=history(self._context,active,undo[1],cancel=cancel)
                kind,tool="creative_recall","LIA"
            elif request in {"what did we make", "show my settings", "what settings did you use",
                           "what did we create", "show my creative settings"}:
                summary = []
                if previous_image:
                    pic = previous_image
                    if pic.layers:summary.append("Layers · "+", ".join((a.color+" "+a.name).strip() for a in pic.layers))
                    summary.append(f"Prism · {pic.scene}, {pic.palette}, {pic.weather}, {pic.shape}, seed {pic.seed}")
                if previous_song:
                    song = previous_song
                    layers = instruments(song)
                    key = song.key.capitalize() or "seeded key"
                    summary.append(f"Pulse · {song.style}, {song.seconds}s, {song.bpm} BPM, {key} "
                                   f"{'minor' if song.dark else 'major'}, {layers}, "
                                   f"{'drums' if song.drums else 'no drums'}, {song.output}, seed {song.seed}")
                    if song.swaps:summary.append("Instruments · "+", ".join(f"{a} → {b}" for a,b in song.swaps))
                    if song.muted or song.solo:summary.append(f"Muted {song.muted}, solo {song.solo or 'off'}")
                    if song.singer:
                        summary.append(f"Singer: {song.singer.capitalize()}")
                    cover = cover_for(song)
                    summary.append(f"Video scene: {cover.scene}, {cover.weather}, seed {cover.seed}")
                text = "\n\n".join(summary) or "No music or images created in this chat yet."
                kind, tool = "creative_recall", "LIA"
            elif request in {"who is singing", "which singer did you use", "what voice did you use",
                             "why did you choose that cover", "what is the cover based on"}:
                if not previous_song:
                    text = "There's no track in this chat yet."
                elif "cover" in request:
                    cover = cover_for(previous_song)
                    reason = ("the picture you selected" if previous_song.backdrop else
                              f"the theme and style of the {previous_song.style} track")
                    text = f"I used {reason} for the {cover.scene} cover with the {cover.palette} palette."
                elif previous_song.singer:
                    text = f"The lead is {previous_song.singer.capitalize()}, a synthetic singing preset. Try 'use singer Kai' or 'use a female voice'."
                else:
                    text = "There's no lead singer on this track. Try 'use singer Luna'."
                kind, tool = "creative_recall", "LIA"
            elif request in {"what can you create", "what can you generate", "what tools do you have"}:
                text = ("I can help with chat and Python, compose music with Pulse and draw scenes with Prism. "
                        "Try /image city neon followed by 'make a soundtrack for it', "
                        "or /music lofi piano 15s followed by 'make an album cover for it'.")
                kind, tool = "capabilities", "LIA"
            elif request in {"make a soundtrack for it", "make music for this image",
                             "make a soundtrack for this image", "/music from image"}:
                if previous_image:
                    text, self._context["song"] = music_turn(soundtrack(previous_image), previous_song, backdrop=previous_image, cancel=cancel)
                else:
                    text = "Create a scene with /image first, then ask for a soundtrack."
                kind, tool = "music", "Pulse"
            else:
                art = image_turn(message, previous_image if active == "image" or
                                 request.startswith("/image") else None, previous_song, cancel=cancel)
                kind, tool = None, None
                if art:
                    text, self._context["picture"] = art
                    kind, tool = "image", "Prism"
                else:
                    explicit_song = re.fullmatch(r"(?:export|save) the (?:song|track) (?:as |to )?(?:a )?(?:wav|mp4)",request)
                    voice_edit = re.fullmatch(r"(?:use|switch to|add) (?:a |the )?(?:(?:male|female) (?:singer|voice)|(?:singer|voice) \w+)|remove (?:the )?singer",request)
                    music = music_turn(message, previous_song if active == "music" or explicit_song or voice_edit or
                                       request.startswith("/music") else None, cancel=cancel)
                    if music:
                        text, self._context["song"] = music
                        kind, tool = "music", "Pulse"
            if kind:
                if kind=="music":remember(self._context,kind,previous_song,self._context.get("song"))
                if kind=="image":remember(self._context,kind,previous_image,self._context.get("picture"))
                self._context.update(last_intent=active if kind=="creative_recall" else kind, dialogue=None,
                                     last_reply=text, last_user_text=message, last_uncertain=False)
                return Response(text, kind, Effort.MEDIUM,
                                trace=[f"composer={tool}"])
        # /subagents (run 7 focus): NTOC-native helper team with
        # bounded budgets and visible per-agent status/results.
        if parse_subagents_command(message.strip()) is not None:
            from .language import detect_language as _detect
            lang = _detect(message)
            if lang not in {"sk", "en"}:
                lang = "en"
            team = SubagentTeam(self)
            text = team.handle_command(message.strip(), language=lang) or ""
            return Response(text=text, intent="subagents",
                            effort=Effort.MEDIUM, confidence=0.9,
                            trace=["intent=subagents",
                                   "team=bounded-budget"])
        intent = self.language.detect_intent(message, self._context)
        complexity = 1 + len(intent.concepts) // 3
        if intent.name in {"ask_is", "compare", "plan", "how_to_code"}:
            complexity += 2
        resolved = self.reasoner.resolve(effort, complexity)
        # Effort gating (Andrej 2026-12-13): on uncertain intent,
        # HIGH composition over a wrong reading is worse than a
        # simple reply. Cap effort by intent confidence.
        if intent.confidence < 0.6:
            resolved = Effort.LOW
        elif intent.confidence < 0.75 and resolved == Effort.HIGH:
            resolved = Effort.MEDIUM
        entities = intent.entities
        slovak = entities.get("language") == "sk"
        czech = entities.get("language") == "cs"
        german = entities.get("language") == "de"
        spanish = entities.get("language") == "es"
        french = entities.get("language") == "fr"
        italian = entities.get("language") == "it"
        polish = entities.get("language") == "pl"
        portuguese = entities.get("language") == "pt"
        dutch = entities.get("language") == "nl"
        russian = entities.get("language") == "ru"
        ukrainian = entities.get("language") == "uk"
        hungarian = entities.get("language") == "hu"
        romanian = entities.get("language") == "ro"
        bulgarian = entities.get("language") == "bg"
        serbian = entities.get("language") == "sr"
        croatian = entities.get("language") == "hr"
        lang = str(entities.get("language") or "en")
        _last_lang = self._context.get("last_language")
        if _last_lang and lang != _last_lang:
            from .language import (BULGARIAN_ONLY, CZECH_ONLY,
                                   DUTCH_ONLY, FRENCH_ONLY,
                                   GERMAN_ONLY, HUNGARIAN_ONLY,
                                   ITALIAN_ONLY, POLISH_ONLY,
                                   PORTUGUESE_ONLY, ROMANIAN_ONLY,
                                   RUSSIAN_ONLY, SLOVAK_ONLY,
                                   SPANISH_ONLY, UKRAINIAN_ONLY,
                                   words as _words)
            # Distinctive Bulgarian only: shared spellings
            # (как, английски, много, вечер, година, числа)
            # must not flip a Russian/Ukrainian chat.
            _bg_strong = {"здравей", "благодаря", "българия", "български", "столицата", "какво", "колко", "можеш", "довиждане", "моля", "също", "защото", "когато", "тогава", "сега", "днес", "утре", "сутрин", "нощ", "приятел", "куче", "котка", "птица", "събира", "обясни", "разкажи", "запомни", "разликата", "причинява", "означава", "казва", "искам", "имам", "нямам", "обичам", "харесвам", "разбирам", "знам", "мога", "трябва", "съм", "сме", "сте", "със", "че", "като", "върху", "през", "преди", "кой", "коя", "кое", "кои", "къде", "кога", "защо", "който", "която", "което", "това", "този", "тази", "тези", "някой", "нещо", "нищо", "всичко", "всеки", "същия", "добре", "лошо", "голям", "малък", "въпрос", "език", "щастие", "време", "месец", "седмица", "фотосинтеза", "дъжда"}
            _strong = {"sk": SLOVAK_ONLY, "cs": CZECH_ONLY,
                       "de": GERMAN_ONLY, "es": SPANISH_ONLY,
                       "fr": FRENCH_ONLY, "it": ITALIAN_ONLY,
                       "pl": POLISH_ONLY, "pt": PORTUGUESE_ONLY,
                       "nl": DUTCH_ONLY,
                       "ru": RUSSIAN_ONLY, "hu": HUNGARIAN_ONLY,
                       "ro": ROMANIAN_ONLY, "bg": _bg_strong,
                       "uk": UKRAINIAN_ONLY}.get(lang, set())
            _tokens = set(_words(normalize(message)))
            _last_strong = {"sk": SLOVAK_ONLY, "cs": CZECH_ONLY,
                            "de": GERMAN_ONLY, "es": SPANISH_ONLY,
                            "fr": FRENCH_ONLY, "it": ITALIAN_ONLY,
                            "pl": POLISH_ONLY,
                            "pt": PORTUGUESE_ONLY,
                            "nl": DUTCH_ONLY, "ru": RUSSIAN_ONLY,
                            "hu": HUNGARIAN_ONLY,
                            "ro": ROMANIAN_ONLY,
                            "bg": _bg_strong,
                            "uk": UKRAINIAN_ONLY}.get(
                                _last_lang, set())
            # Shared words (круто in ru+uk, ahoj in sk+cs) are not
            # a language switch; only distinctive markers are.
            _clear_switch = bool(
                (_tokens & _strong) - _last_strong) or (
                lang in {"ru", "uk", "bg"}
                and _last_lang not in {"ru", "uk", "bg"} and any(
                    "\u0400" <= c <= "\u04ff" for c in message)) or (
                lang == "en" and len(_tokens & {
                    "what", "why", "how", "the", "please", "thanks",
                    "who", "are", "you", "your", "thank", "hello",
                    "good", "morning", "is", "does", "should",
                    "weather", "today",
                    # Code/action requests are clearly English even
                    # when short ("make me a python calculator"
                    # after a Slovak turn stayed Slovak: run 12).
                    "make", "me", "python", "calculator", "code",
                    "write", "create", "build", "game", "script",
                    "program", "function", "can", "could", "u",
                    "lol", "btw", "cool", "thats", "that"}) >= 2) or (
                # A clear multi-word request in another language
                # switches even without distinctive markers.
                intent.name in {"how_to_code", "capital", "math",
                                "translate", "compare", "teach_fact"}
                and len(_tokens) >= 3)
            if not _clear_switch and (
                    len(_tokens) <= 6 or intent.name in {
                        "smalltalk", "reaction", "greeting", "thanks",
                        "farewell", "statement", "question"}):
                lang = _last_lang
                slovak = lang == "sk"; czech = lang == "cs"
                german = lang == "de"; spanish = lang == "es"
                french = lang == "fr"; italian = lang == "it"
                polish = lang == "pl"; portuguese = lang == "pt"
                dutch = lang == "nl"; russian = lang == "ru"
                ukrainian = lang == "uk"; hungarian = lang == "hu"
                romanian = lang == "ro"; bulgarian = lang == "bg"
                serbian = lang == "sr"; croatian = lang == "hr"
                entities["sticky_language"] = lang
        topic = str(entities.get("topic") or
                    (intent.concepts[0] if intent.concepts else ""))
        text = ""
        template_ids: list[str] = []
        trace: list[str] = [f"intent={intent.name} ({intent.confidence:.2f})",
                            f"effort={resolved.value}"]
        confidence = intent.confidence

        # Follow-up with a new entity re-runs the previous question
        # shape on the new entity ("a Nemecka?" after a capital
        # question, "and cats?" after dogs) instead of repeating
        # the previous answer. A follow-up after smalltalk ("preco?"
        # after "Som unaveny") is conversation, not a topic query:
        # the intent name must never become the topic.
        if intent.name == "followup":
            _prev = str(entities.get("previous_intent") or "")
            if entities.get("followup_new") and _prev in {
                    "capital", "what_is", "ask_why", "explain"}:
                intent.name = "capital" if _prev == "capital" \
                    else "what_is"
                topic = str(entities.get("topic") or topic)
            elif not topic or _prev in {
                    "smalltalk", "reaction", "greeting", "thanks",
                    "farewell", "identity", "capabilities", ""}:
                intent.name = "smalltalk"
        # Well-known facts the graph cannot prove by is-a chaining
        # but that must never end in "cannot prove" (flat Earth,
        # Sun colour, blue sky in Slovak wording).
        _norm_msg = normalize(message)
        _override = None
        if ("earth" in _norm_msg or "zeme" in _norm_msg
                or "zem je" in _norm_msg) and (
                "flat" in _norm_msg or "plocha" in _norm_msg
                or "ploche" in _norm_msg):
            _override = "earth_flat"
        elif ("color" in _norm_msg or "colour" in _norm_msg
              or "farbu" in _norm_msg or "farba" in _norm_msg) and (
                "sun" in _norm_msg or "slnko" in _norm_msg
                or "slunce" in _norm_msg):
            _override = "sun_color"
        elif any(w in _norm_msg for w in ("sky", "nebo", "obloha")) \
                and any(w in _norm_msg for w in
                        ("blue", "modre", "modra", "modry", "modrou")):
            _override = "sky_blue"
        if "quantum" in _norm_msg and "physics" in _norm_msg:
            _override = "quantum_physics"
        if _override and intent.name in {
                "ask_is", "what_is", "ask_why", "question",
                "statement"}:
            intent.name = "fact_override"
            entities["override"] = _override

        from .dialogue import personal_note, plan_turn, profile_note
        planned = None
        if store_as in (None, message):
            from .reply_context import recall_turn
            from .continuity import follow
            planned = follow(message, self._context) or recall_turn(message, self._context, self.memory, conversation_id)
            if (not planned and self._context.get("last_uncertain")
                    and re.fullmatch(r"(?:(?:can|could|would) you |please )?(?:give|show)(?: me)? (?:an? |another |some )?examples?(?: please)?[.?! ]*", normalize(message))):
                planned = ("I don't know enough about that yet to give a reliable example. "
                           "If you tell me what it refers to, I can try to work through it with you.",
                           "reply_missing", "en", None)
            planned = planned or profile_note(message, self.memory, self._context)
            if not planned and intent.name != "teach_fact":
                planned = personal_note(message, self.memory, self._context)
            from .relations import resolve
            planned = (planned or resolve(message, self.kb, self._context.get("dialogue"))
                       or plan_turn(message, self._context))
        dialogue = None
        clarify_input = False
        if planned:
            text, intent.name, lang, dialogue = planned
            trace.append(f"dialogue plan={intent.name}")
            confidence = 0.3 if intent.name in {"relation_missing", "reply_missing"} else 0.8
        elif intent.name == "fact_override":
            _ov = entities.get("override")
            if _ov == "earth_flat":
                text = {
                    "sk": ("Nie, Zem nie je plochá. Je to mierne "
                           "sploštený sféroid — guľa trochu sploštená "
                           "na póloch. Vidno to z obežnej dráhy, z "
                           "rôznych časových pásiem aj z toho, ako "
                           "lode miznú za horizontom."),
                    "cs": ("Ne, Země není plochá. Je to mírně "
                           "zploštělý sféroid — koule trochu "
                           "zploštělá na pólech."),
                }.get(lang,
                      "No, the Earth is not flat. It is an oblate "
                      "spheroid — a sphere slightly flattened at the "
                      "poles. We can see that from orbit, from time "
                      "zones, and from ships disappearing hull-first "
                      "over the horizon.")
            elif _ov == "sun_color":
                text = {
                    "sk": ("Slnko je v skutočnosti biele — vyžaruje "
                           "všetky farby viditeľného svetla zhruba "
                           "rovnomerne. Žlté sa nám javí preto, lebo "
                           "atmosféra časť modrého svetla rozptýli "
                           "preč."),
                    "cs": ("Slunce je ve skutečnosti bílé — vyzařuje "
                           "všechny barvy viditelného světla zhruba "
                           "rovnoměrně."),
                }.get(lang,
                      "The Sun is actually white — it emits all "
                      "visible colours roughly evenly. It looks "
                      "yellow from the ground because the atmosphere "
                      "scatters some of the blue light away.")
            elif _ov == "quantum_physics":
                text = {
                    "sk": ("Kvantová fyzika opisuje svet veľmi "
                           "malých častíc: energia prichádza v "
                           "balíčkoch (kvantách), častice sa môžu "
                           "správať ako vlny a ich polohu vieme "
                           "predpovedať len pravdepodobnostne."),
                }.get(lang,
                      "Quantum physics describes the very small: "
                      "energy comes in packets (quanta), particles "
                      "can behave like waves, and we can only "
                      "predict their position probabilistically "
                      "until we measure them.")
            else:  # sky_blue
                text = {
                    "sk": ("Obloha je modrá, pretože molekuly vzduchu "
                           "rozptyľujú krátke modré vlnové dĺžky "
                           "slnečného svetla oveľa viac než ostatné "
                           "farby, takže modré svetlo prichádza do "
                           "tvojich očí zo všetkých smerov."),
                    "cs": ("Obloha je modrá, protože molekuly vzduchu "
                           "rozptylují krátké modré vlnové délky "
                           "slunečního světla mnohem víc než ostatní "
                           "barvy."),
                }.get(lang,
                      "The sky is blue because air molecules scatter "
                      "short blue wavelengths of sunlight much more "
                      "than other colours, so blue light reaches "
                      "your eyes from every direction.")
            confidence = 0.95

        elif intent.name == "how_many":
            _t = normalize(topic)
            _w = set(_t.split())
            legs = {"legs", "noh", "nohy"}
            year = {"year", "rok", "roku"}
            _rules = [
                ({"spider", "pavuk", "pavouk"}, legs, "8",
                 "A spider has 8 legs — that is what makes it an "
                 "arachnid, not an insect.",
                 "Pavúk má 8 nôh — práve preto je pavúkovec, "
                 "nie hmyz."),
                ({"ant", "mravec", "mravenec", "insect", "hmyz",
                  "bee", "vcela"}, legs, "6",
                 "Insects have 6 legs.",
                 "Hmyz má 6 nôh."),
                ({"dog", "pes", "cat", "macka", "kocka", "horse",
                  "kon", "cow", "krava"}, legs, "4",
                 "Dogs, cats and horses have 4 legs.",
                 "Pes, mačka aj kôň majú 4 nohy."),
                ({"bird", "vtak", "ptak", "human", "clovek"}, legs, "2",
                 "It has 2 legs.",
                 "Má 2 nohy."),
                ({"leap", "prestupny", "prestupnom"}, {"days", "dni", "dnu"}, "366",
                 "A leap year has 366 days — February gets a "
                 "29th day.",
                 "Priestupný rok má 366 dní — február má "
                 "29. deň."),
                ({"days", "dni", "dnu"}, year, "365",
                 "A normal year has 365 days (366 in a leap year).",
                 "Bežný rok má 365 dní (priestupný 366)."),
                ({"months", "mesiacov", "mesicu"}, year, "12",
                 "A year has 12 months.",
                 "Rok má 12 mesiacov."),
                ({"weeks", "tyzdnov", "tydnu"}, year, "52",
                 "A year has 52 weeks (and a day or two extra).",
                 "Rok má 52 týždňov (a deň-dva navyše)."),
                ({"hours", "hodin"}, {"day", "den", "dni"}, "24",
                 "A day has 24 hours.",
                 "Deň má 24 hodín."),
                ({"minutes", "minut"}, {"hour", "hodina", "hodinu", "hodine"}, "60",
                 "An hour has 60 minutes.",
                 "Hodina má 60 minút."),
                ({"seconds", "sekund"}, {"minute", "minuta", "minutu"}, "60",
                 "A minute has 60 seconds.",
                 "Minúta má 60 sekúnd."),
                ({"continents", "kontinentov", "kontinentu"}, None, "7",
                 "There are 7 continents in the usual model.",
                 "Kontinentov je v bežnom modeli 7."),
                ({"planets", "planet"}, {"solar", "slnecnej", "slunecni"}, "8",
                 "There are 8 planets in our solar system.",
                 "V slnečnej sústave je 8 planét."),
                ({"sides", "stran", "strany"}, {"triangle", "square", "pentagon", "trojuholnik", "stvoruholnik"}, None,
                 "A triangle has 3 sides, a square 4, a pentagon 5.",
                 "Trojuholník má 3 strany, štvorec 4, päťuholník 5."),
            ]
            text = ""
            # A duration unit alone doesn't identify the period being counted.
            # "Hours in a day" is well defined; "hours does this flight take" isn't.
            _period_query = re.fullmatch(
                r"(?:days|weeks|months|hours|minutes|seconds) "
                r"(?:(?:are (?:there )?)?in |per |does )"
                r"(?:(?:a|an|one|the) )?(?:(?:normal|leap) )?"
                r"(?:year|day|hour|minute)(?: have)?", _t)
            for _keys, _required, _num, _en, _sk in _rules:
                if not _w & _keys:
                    continue
                if _required and not _w & _required:
                    continue
                if lang == "en" and _keys & {"leap", "days", "weeks", "months", "hours", "minutes", "seconds"} and not _period_query:
                    continue
                if not _required and not (_w <= _keys | {"are", "there", "exist", "on", "earth"}):
                    continue
                text = _sk if lang in {"sk", "cs"} else _en
                if _num and _num not in text:
                    text = f"{_num}. " + text
                break
            if not text:
                _m = re.fullmatch(r"([a-z/]+) (?:are )?in (?:a |an )?"
                                  r"([a-z/]+)", _t)
                if _m:
                    try:
                        _v = convert_units(1.0, _m.group(1),
                                           _m.group(2))
                        text = (f"1 {_m.group(2)} = "
                                f"{format_number(_v)} {_m.group(1)}")
                    except Exception:
                        text = ""
            if not text:
                text = {
                    "sk": (f"To je počítacia otázka o téme "
                           f"„{topic}“ — toto číslo zatiaľ nemám "
                           "uložené. Skús sa opýtať konkrétnejšie "
                           "alebo ma ho nauč."),
                    "cs": (f"To je počítací otázka o tématu "
                           f"„{topic}“ — tohle číslo zatím nemám "
                           "uložené."),
                }.get(lang,
                      "I don’t have enough information for that count. Can you give me more context?")
                clarify_input = lang == "en"
                confidence = 0.4
            else:
                confidence = 0.95

        elif intent.name == "who_wrote":
            _t = normalize(topic).strip(" ?.")
            _authors = {
                "hamlet": "William Shakespeare",
                "macbeth": "William Shakespeare",
                "romeo and juliet": "William Shakespeare",
                "mor ho": "Samo Chalupka",
                "detvan": "Andrej Sládkovič",
                "marina": "Andrej Sládkovič",
                "slavy dcera": "Ján Kollár",
                "harry potter": "J. K. Rowling",
                "the hobbit": "J. R. R. Tolkien",
                "hobbit": "J. R. R. Tolkien",
                "lord of the rings": "J. R. R. Tolkien",
                "pride and prejudice": "Jane Austen",
                "war and peace": "Leo Tolstoy",
                "don quixote": "Miguel de Cervantes",
                "the odyssey": "Homer",
                "odyssey": "Homer",
                "iliad": "Homer",
                "babicka": "Božena Němcová",
                "the little prince": "Antoine de Saint-Exupéry",
                "maly princ": "Antoine de Saint-Exupéry",
            }
            _author = next((a for k, a in _authors.items()
                            if k in _t), None)
            if _author:
                text = {
                    "sk": f"„{topic}“ napísal {_author}.",
                    "cs": f"„{topic}“ napsal {_author}.",
                }.get(lang, f"{topic.capitalize()} was written by "
                            f"{_author}.")
                confidence = 0.95
            else:
                text = self._honest_unknown(topic, lang)
                confidence = 0.4

        elif intent.name == "superlative":
            _t = normalize(topic)
            _q = str(entities.get("quality") or "")
            _small = _q.startswith(("small", "najmens", "nejmensi"))
            if "planet" in _t:
                text = {
                    "sk": ("Najmenšia planéta slnečnej sústavy je "
                           "Merkúr." if _small else
                           "Najväčšia planéta slnečnej sústavy je "
                           "Jupiter — je ťažší než všetky ostatné "
                           "planéty dokopy."),
                    "cs": ("Nejmenší planeta sluneční soustavy je "
                           "Merkur." if _small else
                           "Největší planeta sluneční soustavy je "
                           "Jupiter."),
                }.get(lang,
                      "The smallest planet in our solar system is "
                      "Mercury." if _small else
                      "The biggest planet in our solar system is "
                      "Jupiter — it is more massive than all the "
                      "other planets combined.")
            elif "ocean" in _t:
                text = ("Najväčší oceán je Tichý oceán."
                        if lang in {"sk", "cs"} else
                        "The biggest ocean is the Pacific Ocean.")
            elif any(w in _t for w in ("country", "krajina", "stat")):
                text = ("Najväčšia krajina sveta je Rusko."
                        if lang in {"sk", "cs"} else
                        "The biggest country in the world is Russia.")
            elif any(w in _t for w in ("mountain", "hora", "vrch",
                                       "peak")):
                text = ("Najvyšší vrch sveta je Mount Everest "
                        "(8 849 m)."
                        if lang in {"sk", "cs"} else
                        "The tallest mountain on Earth is Mount "
                        "Everest (8,849 m).")
            elif any(w in _t for w in ("animal", "zviera", "zvire")):
                text = ("Najväčšie suchozemské zviera je slon "
                        "africký; najväčšie zviera vôbec je "
                        "veľryba modrá."
                        if lang in {"sk", "cs"} else
                        "The biggest land animal is the African "
                        "elephant; the biggest animal overall is "
                        "the blue whale.")
            elif any(w in _t for w in ("river", "rieka", "reka")):
                text = ("Za najdlhšiu rieku sa zvyčajne uvádza Níl "
                        "(asi 6 650 km), tesne pred Amazonkou."
                        if lang in {"sk", "cs"} else
                        "The Nile is usually listed as the longest "
                        "river (about 6,650 km), just ahead of the "
                        "Amazon.")
            else:
                text = self._honest_unknown(topic, lang)
                confidence = 0.4
            if text and confidence == intent.confidence:
                confidence = 0.95

        elif intent.name == "compare_size":
            _rank = {"sun": 100, "slnko": 100, "jupiter": 90,
                     "saturn": 80, "uranus": 70, "neptune": 65,
                     "earth": 50, "zem": 50, "venus": 45,
                     "mars": 35, "mercury": 25, "merkur": 25,
                     "moon": 15, "mesiac": 15, "elephant": 60,
                     "slon": 60, "horse": 40, "kon": 40,
                     "dog": 20, "pes": 20, "cat": 10, "macka": 10}
            _a = normalize(str(entities.get("subject") or ""))
            _b = normalize(str(entities.get("object") or ""))
            _ra = next((v for k, v in _rank.items() if k in _a), None)
            _rb = next((v for k, v in _rank.items() if k in _b), None)
            if _ra is not None and _rb is not None and _ra != _rb:
                _big, _small_n = ((_a, _b) if _ra > _rb else (_b, _a))
                _want_small = str(entities.get(
                    "quality") or "").startswith(("small", "mens"))
                _win = _small_n if _want_small else _big
                _other = _big if _want_small else _small_n
                text = {
                    "sk": (f"{_win.capitalize()} je "
                           f"{'menšia' if _want_small else 'väčšia'} "
                           f"než {_other}."),
                    "cs": (f"{_win.capitalize()} je "
                           f"{'menší' if _want_small else 'větší'} "
                           f"než {_other}."),
                }.get(lang,
                      f"{_win.capitalize()} is "
                      f"{'smaller' if _want_small else 'bigger'} "
                      f"than {_other.capitalize()}.")
                confidence = 0.95
            else:
                text = self._honest_unknown(f"{_a} / {_b}", lang)
                confidence = 0.4

        elif intent.name == "preference":
            _topics = [t for t in self._context.get(
                "last_topics", []) if t]
            if len(_topics) >= 2:
                _a, _b = _topics[-2], _topics[-1]
                if {normalize(_a), normalize(_b)} <= {
                        "dogs", "cats", "dog", "cat", "psy", "macky"}:
                    text = {
                        "sk": ("Psy aj mačky majú niečo do seba: "
                               "pes je verný parťák na von, mačka "
                               "nezávislá a tichá. Ja si vybrať "
                               "nemusím — a ty si skôr psí, či mačací "
                               "človek?"),
                    }.get(lang,
                          "Dogs and cats both have their charm: a dog "
                          "is a loyal adventure buddy, a cat is "
                          "independent and calm. I do not have to "
                          "choose — are you more of a dog or a cat "
                          "person?")
                elif {normalize(_a), normalize(_b)} <= {
                        "python", "java"}:
                    text = {
                        "sk": ("Python aj Java sú dobré: Python je "
                               "jednoduchší na učenie a rýchle "
                               "skripty, Java je silná vo veľkých "
                               "systémoch a Androide. Na začiatok "
                               "by som ti odporučila Python."),
                    }.get(lang,
                          "Python and Java are both good: Python is "
                          "easier to learn and great for quick "
                          "scripts and data, Java shines in large "
                          "systems and Android. For starting out I "
                          "would pick Python.")
                else:
                    text = {
                        "sk": (f"Medzi „{_a}“ a „{_b}“ záleží na tom, "
                               "čo od toho chceš. Povedz mi, na čo "
                               "to potrebuješ, a porovnáme to "
                               "poriadne."),
                    }.get(lang,
                          f"Between {_a} and {_b} it depends what "
                          "you need it for. Tell me the goal and we "
                          "can compare them properly.")
                confidence = 0.85
            else:
                text = {
                    "sk": ("Medzi čím a čím sa rozhoduješ? "
                           "Povedz mi obe možnosti a porovnáme ich."),
                    "cs": ("Mezi čím a čím se rozhoduješ? "
                           "Řekni mi obě možnosti."),
                }.get(lang,
                      "Between what and what? Give me both options "
                      "and we can compare them.")
                confidence = 0.7

        elif intent.name == "opinion":
            _t = normalize(topic)
            _display = {"psy": "psov", "psov": "psov",
                        "skole": "škole", "skola": "škole",
                        "dogs": "dogs", "cats": "cats"}.get(
                            _t, topic)
            if _t in {"dream", "sleep", "eat", "drink", "feel",
                      "sing", "dance", "think", "learn"}:
                text = {
                    "dream": ("I do not dream — I do not sleep at "
                              "all. When you are away I just wait; "
                              "when you write, I reason from my "
                              "stored knowledge. What did you dream "
                              "about?"),
                    "sleep": ("I do not sleep — I have no body to "
                              "rest. I am here whenever you write."),
                    "eat": ("I do not eat, but I can talk about food "
                            "all day. What is your favourite?"),
                    "feel": ("I do not have feelings like a person, "
                             "but I can understand yours and respond "
                             "to them."),
                    "think": ("I reason with explicit rules and "
                              "stored knowledge rather than "
                              "thinking like a person — but ask me "
                              "something and I will show you."),
                    "learn": ("Yes — teach me a fact and I store it "
                              "with its provenance, then reason "
                              "from it."),
                }.get(_t,
                      f"I cannot really {_t} like a person — I run "
                      "on explicit algorithms. But I can talk about "
                      "it with you.")
            elif any(w in _t for w in ("school", "skole", "skola")):
                text = {
                    "sk": ("O škole si myslím, že je dobrá, keď ťa "
                           "učí myslieť, nielen memorovať. Niekedy "
                           "je nudná, ale základy z nej používaš "
                           "celý život. A ty — čo ťa v škole baví "
                           "a čo nie?"),
                    "cs": ("O škole si myslím, že je dobrá, když tě "
                           "učí myslet, nejen memorovat."),
                }.get(lang,
                      "I think school is good when it teaches you "
                      "to think, not just to memorize. It can be "
                      "boring sometimes, but you use its foundations "
                      "your whole life. What do you like and dislike "
                      "about school?")
            elif lang in {"sk", "cs"}:
                text = (f"{_display.capitalize()} mám rada — "
                        "aspoň natoľko, nakoľko to program vie. "
                        "A ty? Čo ťa na tom baví najviac?"
                        if "myslis" not in normalize(message)
                        else
                        f"O téme {_display} si myslím, že stojí za "
                        "to pozrieť sa na ňu z viacerých strán. "
                        "Aký je tvoj názor?")
            else:
                text = (f"I do not have taste buds or feelings, so "
                        f"I cannot like {_display} the way you do — "
                        f"but I get why people like {_display}. "
                        "What do you like about it?"
                        if "think" not in normalize(message)
                        else
                        f"About {_display}: I think it is worth "
                        "looking at from a few sides before judging. "
                        "What is your take on it?")
            confidence = 0.9

        elif intent.name == "help_request":
            _t = normalize(topic)
            _msg = normalize(message)
            if any(w in _t + _msg for w in
                   ("birthday", "narodenin", "present", "darcek",
                    "gift")):
                text = {
                    "sk": ("Nápady na darček: dobrá kniha, zážitok "
                           "(kino, výlet, spoločná večera), rastlina, "
                           "spoločenská hra, niečo ručne vyrobené "
                           "alebo poukážka na to, čo má rád. Pre koho "
                           "to je a koľko chceš minúť?"),
                }.get(lang,
                      "Present ideas: a good book, an experience "
                      "(cinema, a trip, dinner together), a plant, "
                      "a board game, something handmade, or a "
                      "voucher for what they love. Who is it for, "
                      "and what is your budget?")
            elif any(w in _t for w in ("matiko", "matika", "math",
                                       "matikou")):
                text = {
                    "sk": ("S matikou ti rada pomôžem — pošli mi "
                           "konkrétny príklad a prejdeme ho krok za "
                           "krokom, alebo si precvičíme násobilku, "
                           "zlomky či rovnice. Čo ťa trápi najviac?"),
                    "cs": ("S matematikou ti ráda pomůžu — pošli mi "
                           "konkrétní příklad."),
                }.get(lang,
                      "Happy to help with math — send me the exact "
                      "problem and we will go step by step.")
            elif any(w in _t for w in ("homework", "domac", "uloha",
                                       "ukol")):
                text = {
                    "sk": ("Jasné, pomôžem ti s domácou úlohou. "
                           "Pošli mi zadanie a vyriešime ho spolu "
                           "krok za krokom, aby si tomu aj rozumel."),
                }.get(lang,
                      "Of course, I will help with your homework. "
                      "Send me the task and we will solve it "
                      "together step by step, so you actually "
                      "understand it.")
            elif "idea" in _msg or "napad" in _msg:
                text = {
                    "sk": (f"Nápady na {topic}: začni tým, čo "
                           "obdarovaný/a miluje, pridaj niečo "
                           "osobné a jednu vec, ktorú by si sám "
                           "nekúpil. Pre koho to má byť?"),
                }.get(lang,
                      f"Ideas for {topic}: start from what the "
                      "person loves, add something personal, and "
                      "one thing they would not buy themselves. "
                      "Who is it for?")
            else:
                text = {
                    "sk": (f"Jasné, pomôžem ti s tým: {topic}. "
                           "Napíš mi presne, s čím si nevieš rady, "
                           "a pôjdeme na to krok za krokom."),
                    "cs": (f"Jasně, pomůžu ti s tím: {topic}. "
                           "Napiš mi přesně, s čím si nevíš rady."),
                }.get(lang,
                      f"Sure, I can help with {topic}. Tell me the "
                      "exact part you are stuck on and we will go "
                      "step by step.")
            confidence = 0.9

        elif intent.name == "teach_slang":
            # "hm means thinking" (run 11): acknowledge and store
            # the slang meaning instead of honest-unknown. Stored
            # in long-term memory so later "what does hm mean"
            # answers from what the user taught.
            _word = str(entities.get("subject", "")).strip()
            _meaning = str(entities.get("object", "")).strip(" .!?")
            if _word and _meaning:
                self.memory.remember(
                    f"slang:{normalize(_word)}", _meaning)
                self.language.add_vocabulary([_word])
            text = {
                "sk": (f"Rozumiem, zapamätám si: „{_word}“ "
                       f"znamená {_meaning}. Ďakujem, že si ma "
                       "to naučil!"),
                "cs": (f"Rozumím, zapamatuju si: „{_word}“ "
                       f"znamená {_meaning}. Díky, že jsi mě "
                       "to naučil!"),
                "uk": (f"Зрозумів, запам'ятаю: «{_word}» "
                       f"означає {_meaning}. Дякую, що навчив!"),
                "ru": (f"Понял, запомню: «{_word}» значит "
                       f"{_meaning}. Спасибо, что научил!"),
                "bg": (f"Разбрах, ще запомня: «{_word}» означава "
                       f"{_meaning}. Благодаря, че ме научи!"),
            }.get(lang,
                  f"Got it, I'll remember: \"{_word}\" means "
                  f"{_meaning}. Thanks for teaching me!")
            confidence = 0.92

        elif intent.name == "affirm":
            # Statement + agreement tag ("... prints hello cool
            # right?", "python is cool right?"): confirm the
            # claim conversationally instead of treating the
            # filler as an unknown topic.
            _out = str(entities.get("code_output") or "").strip()
            if _out:
                text = {
                    "sk": (f"Presne tak! print(\"{_out}\") vypíše "
                           f"{_out}. Cool, však? Chceš skúsiť "
                           "ďalší príklad?"),
                    "cs": (f"Přesně tak! print(\"{_out}\") vypíše "
                           f"{_out}. Cool, že?"),
                    "uk": (f"Саме так! print(\"{_out}\") виведе "
                           f"{_out}. Круто, правда?"),
                    "ru": (f"Именно так! print(\"{_out}\") "
                           f"напечатает {_out}. Круто, правда?"),
                    "bg": (f"Точно така! print(\"{_out}\") ще "
                           f"отпечата {_out}. Страхотно, нали?"),
                }.get(lang,
                      f"Exactly right! print(\"{_out}\") prints "
                      f"{_out}. Cool, right? Want to try "
                      "another example?")
            else:
                _stmt = str(entities.get("statement") or topic)
                text = {
                    "sk": (f"Presne tak — {_stmt}. Súhlasím! "
                           "Čo ďalej?"),
                    "cs": f"Přesně tak — {_stmt}. Souhlasím! Co dál?",
                    "uk": f"Саме так — {_stmt}. Згоден! Що далі?",
                    "ru": f"Именно так — {_stmt}. Согласен! Что дальше?",
                    "bg": f"Точно така — {_stmt}. Съгласна съм! Какво следва?",
                }.get(lang,
                      f"Exactly right — {_stmt}. I agree! "
                      "What next?")
            confidence = 0.9

        elif intent.name == "teach_fact":
            subject = translate_concept(entities["subject"]).replace("_", " ")
            object_ = translate_concept(entities["object"]).replace("_", " ")
            contradictions = self.kb.teach(subject, "is_a", object_,
                                           provenance="user")
            self.language.add_vocabulary([subject, object_])
            self.memory.remember(f"fact:{normalize_term(subject)}",
                                 f"{subject} is a {object_}")
            if contradictions:
                text = (f"I stored that, but it conflicts with existing knowledge: "
                        f"{contradictions[0].reason}. Which version is correct?")
                confidence = 0.5
            elif serbian or croatian:
                from .serbian import sr_name
                text = (f"Sačuvano: {sr_name(subject)} je "
                        f"{sr_name(object_)} "
                        f"(izvor: ti si me naučio). "
                        f"Pitaj me šta iz toga sledi.")
                confidence = 0.95
            elif bulgarian:
                text = (f"Запазено: {bg_name(subject)} е "
                        f"{bg_name(object_)} "
                        f"(източник: ти ме научи). "
                        f"Попитай ме какво следва от това.")
                confidence = 0.95
            elif romanian:
                text = (f"Salvat: {ro_name(subject)} este "
                        f"{ro_name(object_)} "
                        f"(sursă: m-ai învățat tu). "
                        f"Întreabă-mă ce rezultă din asta.")
                confidence = 0.95
            elif hungarian:
                text = (f"Elmentve: {hu_name(subject)} egy "
                        f"{hu_name(object_)} "
                        f"(forrás: te tanítottad nekem). "
                        f"Kérdezd meg, mi következik belőle.")
                confidence = 0.95
            elif ukrainian:
                text = (f"Збережено: {uk_name(subject)} — це "
                        f"{uk_name(object_)} "
                        f"(джерело: ти мене цього навчив). "
                        f"Запитай, що з цього випливає.")
                confidence = 0.95
            elif russian:
                text = (f"Сохранено: {ru_name(subject)} — это "
                        f"{ru_name(object_)} "
                        f"(источник: ты меня этому научил). "
                        f"Спроси, что из этого следует.")
                confidence = 0.95
            elif dutch:
                text = (f"Opgeslagen: {nl_name(subject)} is "
                        f"{nl_name(object_)} "
                        f"(bron: je hebt me dit geleerd). "
                        f"Vraag me wat daaruit volgt.")
                confidence = 0.95
            elif portuguese:
                text = (f"Guardado: {pt_name(subject)} é "
                        f"{pt_name(object_)} "
                        f"(fonte: ensinaste-me isto). "
                        f"Pergunta-me o que daí se conclui.")
                confidence = 0.95
            elif polish:
                text = (f"Zapisane: {pl_name(subject)} to "
                        f"{pl_name(object_)} "
                        f"(źródło: nauczyłeś mnie tego). "
                        f"Zapytaj, co z tego wynika.")
                confidence = 0.95
            elif italian:
                text = (f"Salvato: {it_name(subject)} è "
                        f"{it_name(object_)} "
                        f"(fonte: me l'hai insegnato tu). "
                        f"Chiedimi cosa ne segue.")
                confidence = 0.95
            elif french:
                text = (f"Enregistré : {fr_name(subject)} est "
                        f"{fr_name(object_)} "
                        f"(source : tu me l'as enseigné). "
                        f"Demande-moi ce qui s'en déduit.")
                confidence = 0.95
            elif spanish:
                text = (f"Guardado: {es_name(subject)} es "
                        f"{es_name(object_)} "
                        f"(fuente: me lo enseñaste tú). "
                        f"Pregúntame qué se deduce de eso.")
                confidence = 0.95
            elif german:
                de_subject = DE_DISPLAY.get(
                    EN_CONCEPTS_DE.get(subject, subject), subject)
                de_object = DE_DISPLAY.get(
                    EN_CONCEPTS_DE.get(object_, object_), object_)
                text = (f"Gespeichert: {de_subject} ist {de_object} "
                        f"(Quelle: du hast es mir beigebracht). "
                        f"Frag mich, was daraus folgt.")
            elif czech:
                text = (f"Uloženo: {subject} je {object_} "
                        f"(zdroj: naučil jsi mě to ty). Zeptej se, co z toho plyne.")
            elif slovak:
                text = (f"Uložené: {sk_name(subject)} je "
                        f"{sk_name(object_)} "
                        f"(zdroj: naučil si ma to ty). Opýtaj sa, čo z toho vyplýva.")
                confidence = 0.95
            else:
                article = "an" if object_[:1].lower() in "aeiou" else "a"
                text = (f"Stored: {subject} is {article} {object_} "
                        f"(provenance: taught by you). Ask me what follows from it.")
                confidence = 0.95

        elif intent.name == "ask_is":
            subject = translate_concept(entities["subject"]).replace("_", " ")
            object_ = translate_concept(entities["object"]).replace("_", " ")
            result = self.reasoner.answer_is_a(subject, object_, resolved)
            trace += result.trace
            if result.proven:
                chain = self.reasoner.explain(
                    (normalize_term(subject), "is_a", normalize_term(object_)))
                article = "an" if object_[:1].lower() in "aeiou" else "a"
                if serbian or croatian:
                    from .serbian import sr_name
                    text = (f"Da. {sr_name(subject).capitalize()} "
                            f"je {sr_name(object_)}. "
                            f"Zaključivanje: {chain}. "
                            f"Sigurnost {result.confidence:.0%}.")
                elif bulgarian:
                    text = (f"Да. {bg_name(subject)[:1].upper() + bg_name(subject)[1:]} "
                            f"е {bg_name(object_)}. "
                            f"Разсъждение: {chain}. "
                            f"Сигурност {result.confidence:.0%}.")
                elif romanian:
                    text = (f"Da. {ro_name(subject)[:1].upper() + ro_name(subject)[1:]} "
                            f"este {ro_name(object_)}. "
                            f"Raționament: {chain}. "
                            f"Încredere {result.confidence:.0%}.")
                elif hungarian:
                    text = (f"Igen. {hu_name(subject).capitalize()} "
                            f"egy {hu_name(object_)}. "
                            f"Érvelés: {chain}. "
                            f"Bizonyosság {result.confidence:.0%}.")
                elif ukrainian:
                    text = (f"Так. {uk_name(subject).capitalize()} — це "
                            f"{uk_name(object_)}. "
                            f"Міркування: {chain}. "
                            f"Впевненість {result.confidence:.0%}.")
                elif russian:
                    text = (f"Да. {ru_name(subject).capitalize()} — это "
                            f"{ru_name(object_)}. "
                            f"Рассуждение: {chain}. "
                            f"Уверенность {result.confidence:.0%}.")
                elif dutch:
                    text = (f"Ja. {nl_name(subject).capitalize()} is "
                            f"een {nl_name(object_)}. "
                            f"Redenering: {chain}. "
                            f"Zekerheid {result.confidence:.0%}.")
                elif polish:
                    text = (f"Tak. {pl_name(subject).capitalize()} to "
                            f"{pl_name(object_)}. "
                            f"Rozumowanie: {chain}. "
                            f"Pewność {result.confidence:.0%}.")
                elif italian:
                    text = (f"Sì. {it_name(subject)} è "
                            f"{it_name(object_)}. "
                            f"Ragionamento: {chain}. "
                            f"Certezza {result.confidence:.0%}.")
                elif french:
                    text = (f"Oui. {fr_name(subject)} est "
                            f"{fr_name(object_)}. "
                            f"Raisonnement : {chain}. "
                            f"Confiance {result.confidence:.0%}.")
                elif spanish:
                    text = (f"Sí. {es_name(subject)} es "
                            f"{es_name(object_)}. "
                            f"Razonamiento: {chain}. "
                            f"Confianza {result.confidence:.0%}.")
                elif german:
                    text = (f"Ja. {DE_DISPLAY.get(EN_CONCEPTS_DE.get(subject, subject), EN_CONCEPTS_DE.get(subject, subject))} "
                            f"ist ein {DE_DISPLAY.get(EN_CONCEPTS_DE.get(object_, object_), EN_CONCEPTS_DE.get(object_, object_))}. "
                            f"Begründung: {chain}. "
                            f"Sicherheit {result.confidence:.0%}.")
                elif czech:
                    text = (f"Ano. {EN_CONCEPTS_CS.get(subject, subject)} je "
                            f"{EN_CONCEPTS_CS.get(object_, object_)}. "
                            f"Odvození: {chain}. "
                            f"Jistota {result.confidence:.0%}.")
                elif slovak:
                    text = (f"Áno. {sk_name(subject)} je "
                            f"{sk_name(object_)}. "
                            f"Odvodenie: {chain}. "
                            f"Istota {result.confidence:.0%}.")
                else:
                    text = (f"Yes. {subject.capitalize()} is {article} {object_}. "
                            f"Reasoning: {chain}. Confidence {result.confidence:.0%}.")
                confidence = result.confidence
            elif self.reasoner.is_not_a_reason(subject, object_):
                reason = self.reasoner.is_not_a_reason(subject, object_)
                if bulgarian:
                    text = f"Не. {reason}."
                elif romanian:
                    text = f"Nu. {reason}."
                elif hungarian:
                    text = f"Nem. {reason}."
                elif ukrainian:
                    text = f"Ні. {reason}."
                elif russian:
                    text = f"Нет. {reason}."
                elif dutch:
                    text = f"Nee. {reason}."
                elif italian:
                    text = f"No. {reason}."
                elif french:
                    text = f"Non. {reason}."
                elif spanish:
                    text = f"No. {reason}."
                elif german:
                    text = (f"Nein. {DE_DISPLAY.get(EN_CONCEPTS_DE.get(subject, subject), subject)} "
                            f"ist kein {DE_DISPLAY.get(EN_CONCEPTS_DE.get(object_, object_), object_)} "
                            f"({reason}).")
                elif czech:
                    text = f"Ne. {reason}."
                elif slovak:
                    text = f"Nie. {reason}."
                else:
                    text = f"No. {reason}."
                confidence = 0.9
            else:
                known = self.kb.ancestors(subject)
                if known and bulgarian:
                    text = (f"Не мога да го докажа. Знам, че "
                            f"{bg_name(subject)} е "
                            f"{', '.join(bg_name(k) for k in known)}, "
                            f"но нищо не го свързва с "
                            f"{bg_name(object_)}. Научи ме "
                            "липсващата връзка, ако съществува.")
                elif known and romanian:
                    text = (f"Nu pot dovedi asta. Știu că "
                            f"{ro_name(subject)} este "
                            f"{', '.join(ro_name(k) for k in known)}, "
                            f"dar nimic nu îl leagă de "
                            f"{ro_name(object_)}. Învață-mă "
                            "veriga lipsă, dacă există.")
                elif known and hungarian:
                    text = (f"Ezt nem tudom bizonyítani. Azt tudom, "
                            f"hogy {hu_name(subject)} egy "
                            f"{', '.join(hu_name(k) for k in known)}, "
                            f"de semmi sem köti össze ezzel: "
                            f"{hu_name(object_)}. Tanítsd meg nekem "
                            "a hiányzó láncszemet, ha létezik.")
                elif known and ukrainian:
                    text = (f"Я не можу це довести. Я знаю, що "
                            f"{uk_name(subject)} — це "
                            f"{', '.join(uk_name(k) for k in known)}, "
                            f"але ніщо не пов'язує це з "
                            f"{uk_name(object_)}. Навчи мене "
                            "відсутньої ланки, якщо вона є.")
                elif known and russian:
                    text = (f"Я не могу это доказать. Я знаю, что "
                            f"{ru_name(subject)} — это "
                            f"{', '.join(ru_name(k) for k in known)}, "
                            f"но ничто не связывает это с "
                            f"{ru_name(object_)}. Научи меня "
                            "недостающей связи, если она есть.")
                elif known and dutch:
                    text = (f"Dat kan ik niet bewijzen. Ik weet dat "
                            f"{nl_name(subject)} een "
                            f"{', '.join(nl_name(k) for k in known)} "
                            f"is, maar niets verbindt het met "
                            f"{nl_name(object_)}. Leer me de "
                            "ontbrekende schakel als die bestaat.")
                elif known and italian:
                    text = (f"Non posso dimostrarlo. So che "
                            f"{it_name(subject)} è "
                            f"{', '.join(it_name(k) for k in known)}, "
                            f"ma nulla lo collega a {it_name(object_)}. "
                            "Insegnami il collegamento mancante se esiste.")
                elif known and french:
                    text = (f"Je ne peux pas le prouver. Je sais que "
                            f"{fr_name(subject)} est "
                            f"{', '.join(fr_name(k) for k in known)}, "
                            f"mais rien ne le relie à {fr_name(object_)}. "
                            "Enseigne-moi le lien manquant s'il existe.")
                elif known and spanish:
                    text = (f"No puedo demostrarlo. Sé que "
                            f"{es_name(subject)} es "
                            f"{', '.join(es_name(k) for k in known)}, "
                            f"pero nada lo conecta con {es_name(object_)}. "
                            "Enséñame el enlace que falta si existe.")
                elif known:
                    text = (f"I cannot prove that. I know {subject} is a "
                            f"{', '.join(k.replace('_', ' ') for k in known)}, "
                            f"but nothing connects it to {object_}. "
                            "Teach me the missing link if it exists.")
                else:
                    text = self._honest_unknown(subject, lang)
                confidence = 0.4

        elif intent.name == "math":
            expression = str(entities.get("expression", ""))
            try:
                value = evaluate_expression(expression)
                text = f"{expression.strip()} = {format_number(value)}"
                confidence = 0.99
            except SkillError as exc:
                text = (f"Не мога да го изчисля сигурно: {exc}."
                        if bulgarian else
                        f"Nu pot calcula asta sigur: {exc}."
                        if romanian else
                        f"Ezt nem tudom megbízhatóan kiszámolni: {exc}."
                        if hungarian else
                        f"Я не можу надійно це обчислити: {exc}."
                        if ukrainian
                        else f"Я не могу надёжно это вычислить: {exc}."
                        if russian
                        else f"Dat kan ik niet betrouwbaar berekenen: {exc}."
                        if dutch
                        else f"Non posso calcolarlo in modo affidabile: {exc}."
                        if italian
                        else f"Neviem to spoľahlivo vypočítať: {exc}." if slovak
                        else f"Je ne peux pas calculer cela de façon fiable : {exc}."
                        if french
                        else f"No puedo calcularlo con fiabilidad: {exc}."
                        if spanish
                        else f"I cannot compute that reliably: {exc}.")
                confidence = 0.3

        elif intent.name == "equation":
            expression = str(entities.get("expression", ""))
            try:
                solution = solve_linear_equation(expression)
                if solution.value is None:
                    text = f"{expression}: {solution.explanation}."
                else:
                    text = (f"{solution.variable} = "
                            f"{format_number(solution.value)} "
                            f"({solution.explanation}).")
                confidence = 0.97
            except SkillError as exc:
                text = (f"Не мога да реша това уравнение: {exc}."
                        if bulgarian else
                        f"Nu pot rezolva ecuația aceasta: {exc}."
                        if romanian else
                        f"Ezt az egyenletet nem tudom megoldani: {exc}."
                        if hungarian else
                        f"Я не можу розв'язати це рівняння: {exc}."
                        if ukrainian
                        else f"Я не могу решить это уравнение: {exc}."
                        if russian
                        else f"Deze vergelijking kan ik niet oplossen: {exc}."
                        if dutch
                        else f"Non posso risolvere questa equazione: {exc}."
                        if italian
                        else f"Túto rovnicu neviem vyriešiť: {exc}." if slovak
                        else f"Je ne peux pas résoudre cette équation : {exc}."
                        if french
                        else f"No puedo resolver esa ecuación: {exc}."
                        if spanish
                        else f"I cannot solve that equation: {exc}.")
                confidence = 0.3

        elif intent.name == "convert":
            try:
                value = float(str(entities["value"]).replace(",", "."))
                _units = {**RU_UNITS, **UK_UNITS, **HU_UNITS,
                          **RO_UNITS, **BG_UNITS}
                converted = convert_units(
                    value,
                    _units.get(str(entities["from_unit"]).lower(),
                               entities["from_unit"]),
                    _units.get(str(entities["to_unit"]).lower(),
                               entities["to_unit"]))
                text = (f"{format_number(value)} {entities['from_unit']} = "
                        f"{format_number(converted)} {entities['to_unit']}")
                confidence = 0.99
            except (SkillError, ValueError, KeyError) as exc:
                text = (f"Преобразуването не успя: {exc}." if bulgarian
                        else f"Conversia a eșuat: {exc}." if romanian
                        else f"Az átváltás nem sikerült: {exc}." if hungarian
                        else f"Перетворення не вдалося: {exc}." if ukrainian
                        else f"Преобразование не удалось: {exc}." if russian
                        else f"De omrekening is mislukt: {exc}." if dutch
                        else f"La conversione è fallita: {exc}." if italian
                        else f"Prevod sa nepodaril: {exc}." if slovak
                        else f"La conversion a échoué : {exc}." if french
                        else f"La conversión falló: {exc}." if spanish
                        else f"Conversion failed: {exc}.")
                confidence = 0.3

        elif intent.name == "datetime":
            if serbian or croatian or lang in {"sr", "hr"}:
                from datetime import datetime as _dt
                _now = _dt.now()
                _weekdays = ["ponedeljak", "utorak", "sreda",
                             "četvrtak", "petak", "subota", "nedelja"]
                _months = ["januara", "februara", "marta", "aprila",
                           "maja", "juna", "jula", "avgusta",
                           "septembra", "oktobra", "novembra",
                           "decembra"]
                text = (f"Danas je {_weekdays[_now.weekday()]}, "
                        f"{_now.day}. {_months[_now.month - 1]} "
                        f"{_now.year}., vreme je "
                        f"{_now.hour}:{_now.minute:02d}.")
                confidence = 0.99
            elif bulgarian:
                from datetime import datetime as _dt
                _now = _dt.now()
                _weekdays = ["понеделник", "вторник", "сряда",
                             "четвъртък", "петък", "събота",
                             "неделя"]
                _months = ["януари", "февруари", "март", "април",
                           "май", "юни", "юли", "август",
                           "септември", "октомври", "ноември",
                           "декември"]
                text = (f"Днес е {_weekdays[_now.weekday()]}, "
                        f"{_now.day} {_months[_now.month - 1]} "
                        f"{_now.year} г., часът е "
                        f"{_now.hour}:{_now.minute:02d}.")
                confidence = 0.99
            elif romanian:
                from datetime import datetime as _dt
                _now = _dt.now()
                _weekdays = ["luni", "marți", "miercuri", "joi",
                             "vineri", "sâmbătă", "duminică"]
                _months = ["ianuarie", "februarie", "martie",
                           "aprilie", "mai", "iunie", "iulie",
                           "august", "septembrie", "octombrie",
                           "noiembrie", "decembrie"]
                text = (f"Astăzi este {_weekdays[_now.weekday()]}, "
                        f"{_now.day} {_months[_now.month - 1]} "
                        f"{_now.year}, ora "
                        f"{_now.hour}:{_now.minute:02d}.")
                confidence = 0.99
            elif hungarian:
                from datetime import datetime as _dt
                _now = _dt.now()
                _weekdays = ["hétfő", "kedd", "szerda", "csütörtök",
                             "péntek", "szombat", "vasárnap"]
                _months = ["január", "február", "március", "április",
                           "május", "június", "július", "augusztus",
                           "szeptember", "október", "november",
                           "december"]
                text = (f"Ma {_weekdays[_now.weekday()]} van, "
                        f"{_now.year}. {_months[_now.month - 1]} "
                        f"{_now.day}., az idő "
                        f"{_now.hour}:{_now.minute:02d}.")
                confidence = 0.99
            elif ukrainian:
                from datetime import datetime as _dt
                _now = _dt.now()
                _weekdays = ["понеділок", "вівторок", "середа",
                             "четвер", "п'ятниця", "субота",
                             "неділя"]
                _months = ["січня", "лютого", "березня", "квітня",
                           "травня", "червня", "липня", "серпня",
                           "вересня", "жовтня", "листопада",
                           "грудня"]
                text = (f"Сьогодні {_weekdays[_now.weekday()]}, "
                        f"{_now.day} {_months[_now.month - 1]} "
                        f"{_now.year} року, час "
                        f"{_now.hour}:{_now.minute:02d}.")
                confidence = 0.99
            elif russian:
                from datetime import datetime as _dt
                _now = _dt.now()
                _weekdays = ["понедельник", "вторник", "среда",
                             "четверг", "пятница", "суббота",
                             "воскресенье"]
                _months = ["января", "февраля", "марта", "апреля",
                           "мая", "июня", "июля", "августа",
                           "сентября", "октября", "ноября", "декабря"]
                text = (f"Сегодня {_weekdays[_now.weekday()]}, "
                        f"{_now.day} {_months[_now.month - 1]} "
                        f"{_now.year} года, время "
                        f"{_now.hour}:{_now.minute:02d}.")
                confidence = 0.99
            else:
                text = describe_now(
                    slovak=slovak, czech=czech, german=german,
                                spanish=spanish, french=french,
                    italian=italian, polish=polish,
                    portuguese=portuguese, dutch=dutch)
                confidence = 0.99

        elif intent.name == "capital":
            country = translate_concept(topic)
            capitals = self.kb.query(predicate="capital_of",
                                     object_=country)
            if capitals:
                city = DISPLAY_NAMES.get(
                    capitals[0].subject,
                    capitals[0].subject.replace("_", " ").title())
                if bulgarian:
                    city = bg_name(capitals[0].subject)
                if romanian:
                    city = ro_name(capitals[0].subject)
                if hungarian:
                    city = hu_name(capitals[0].subject)
                if ukrainian:
                    city = uk_name(capitals[0].subject)
                if russian:
                    city = ru_name(capitals[0].subject)
                if dutch:
                    city = {"Paris": "Parijs", "London": "Londen",
                            "Brussels": "Brussel", "Vienna": "Wenen",
                            "Prague": "Praag", "Warsaw": "Warschau",
                            "Berlin": "Berlijn", "Lisbon": "Lissabon",
                            "Rome": "Rome"}.get(city, city)
                if portuguese:
                    city = {"Lisbon": "Lisboa", "London": "Londres",
                            "Rome": "Roma", "Paris": "Paris",
                            "Vienna": "Viena", "Prague": "Praga",
                            "Warsaw": "Varsóvia", "Berlin": "Berlim",
                            "Brussels": "Bruxelas"}.get(city, city)
                if polish:
                    city = {"Warsaw": "Warszawa", "Prague": "Praga",
                            "Vienna": "Wiedeń", "Rome": "Rzym",
                            "Paris": "Paryż", "London": "Londyn",
                            "Bratislava": "Bratysława"}.get(city, city)
                if italian:
                    city = {"Rome": "Roma", "Paris": "Parigi",
                            "London": "Londra", "Vienna": "Vienna",
                            "Prague": "Praga", "Warsaw": "Varsavia",
                            "Brussels": "Bruxelles",
                            "Bern": "Berna"}.get(city, city)
                country_name = country.replace("_", " ").title()
                de_country = DE_DISPLAY.get(
                    EN_CONCEPTS_DE.get(country, ""), country_name)
                text = (f"Glavni grad: {city} ({country_name})."
                        if (serbian or croatian) else
                        f"Столицата на {BG_GENITIVE.get(country, bg_name(country))} е {city}."
                        if bulgarian else
                        f"Capitala {RO_GENITIVE.get(country, ro_name(country))} este {city}."
                        if romanian else
                        f"{hu_name(country)} fővárosa {city}."
                        if hungarian else
                        f"Столиця {UK_GENITIVE.get(country, uk_name(country))} — {city}."
                        if ukrainian else
                        f"Столица {RU_GENITIVE.get(country, ru_name(country))} — {city}."
                        if russian else
                        f"De hoofdstad van {nl_name(country)} is {city}."
                        if dutch else
                        f"A capital de {pt_name(country)} é {city}."
                        if portuguese else
                        f"Stolica: {city} ({pl_name(country)})."
                        if polish else
                        (f"La capitale di {it_name(country)} è {city}."
                         .replace("di il ", "del ")
                         .replace("di la ", "della ")
                         .replace("di l'", "dell'"))
                        if italian else
                        (f"La capitale de {fr_name(country)} est {city}."
                         .replace("de le ", "du ")
                         .replace("de les ", "des "))
                        if french else
                        f"La capital de {es_name(country)} es {city}."
                        if spanish else
                        f"Die Hauptstadt von {de_country} ist {city}."
                        if german else
                        f"Hlavní město: {city} ({country_name})." if czech
                        else f"Hlavné mesto: {city} ({country_name})." if slovak
                        else f"The capital of {country_name} is {city}.")
                confidence = capitals[0].confidence
            else:
                text = self._honest_unknown(topic, lang)
                confidence = 0.35

        elif intent.name == "causal":
            effect = translate_concept(topic)
            causes = self.kb.query(predicate="causes", object_=effect)
            also = self.kb.query(predicate="can_cause", object_=effect)
            chain = self.kb.find_path("friction", effect, "causes") \
                if effect == "wet_ground" else None
            if causes or also:
                if bulgarian:
                    names = ", ".join(bg_name(f.subject)
                                      for f in causes + also)
                    effect_name = bg_name(effect)
                elif romanian:
                    names = ", ".join(ro_name(f.subject)
                                      for f in causes + also)
                    effect_name = ro_name(effect)
                elif hungarian:
                    names = ", ".join(hu_name(f.subject)
                                      for f in causes + also)
                    effect_name = hu_name(effect)
                elif ukrainian:
                    names = ", ".join(uk_name(f.subject)
                                      for f in causes + also)
                    effect_name = uk_name(effect)
                elif russian:
                    names = ", ".join(ru_name(f.subject)
                                      for f in causes + also)
                    effect_name = ru_name(effect)
                elif dutch:
                    names = ", ".join(nl_name(f.subject)
                                      for f in causes + also)
                    effect_name = nl_name(effect)
                elif slovak:
                    names = ", ".join(sk_name(f.subject)
                                      for f in causes + also)
                    effect_name = sk_name(effect)
                else:
                    names = ", ".join(
                        f.subject.replace("_", " ") for f in causes + also)
                    effect_name = effect.replace("_", " ")
                text = (f"{bg_name(effect)[:1].upper() + bg_name(effect)[1:]} се "
                        f"причинява от: {names}."
                        if bulgarian else
                        f"{ro_name(effect)[:1].upper() + ro_name(effect)[1:]} este "
                        f"provocată de: {names}."
                        if romanian else
                        f"{hu_name(effect).capitalize()} oka: "
                        f"{names}."
                        if hungarian else
                        f"{uk_name(effect).capitalize()} викликає: "
                        f"{names}."
                        if ukrainian else
                        f"{ru_name(effect).capitalize()} вызывает: "
                        f"{names}."
                        if russian else
                        f"{nl_name(effect).capitalize()} wordt "
                        f"veroorzaakt door: {names}."
                        if dutch else
                        f"{pl_name(effect).capitalize()} jest "
                        f"powodowane przez: {names}."
                        if polish else
                        f"{it_name(effect)} è causato da: {names}."
                        if italian else
                        f"{fr_name(effect)} est causé par : {names}."
                        if french else
                        f"{es_name(effect)} es causado por: {names}."
                        if spanish else
                        f"{effect.replace('_', ' ')} wird verursacht "
                        f"durch: {names}." if german else
                        f"{effect.replace('_', ' ')} vzniká díky: {names}."
                        if czech else
                        f"{effect_name} vzniká vďaka: {names}."
                        if slovak else
                        f"{effect.replace('_', ' ').capitalize()} is caused "
                        f"by: {names}.")
                if chain:
                    text += " Chain: " + " -> ".join(
                        [chain[0].subject] + [f.object for f in chain]) + "."
                confidence = 0.85
            else:
                text = self._honest_unknown(topic, lang)
                confidence = 0.35

        elif intent.name == "analogy":
            a = translate_concept(str(entities.get("a", "")))
            b = translate_concept(str(entities.get("b", "")))
            c = translate_concept(str(entities.get("c", "")))
            relations = [f for f in self.kb.query(subject=a)
                         if f.object == b]
            answer = None
            for relation in relations:
                candidates = self.kb.query(subject=c,
                                           predicate=relation.predicate)
                if candidates:
                    answer = (relation.predicate,
                              candidates[0].object.replace("_", " "))
                    break
            if answer and bulgarian:
                text = (f"{bg_name(c)} {answer[0].replace('_', ' ')} "
                        f"{bg_name(answer[1].replace(' ', '_'))}, както "
                        f"{bg_name(a)} {answer[0].replace('_', ' ')} "
                        f"{bg_name(b)}.")
                confidence = 0.8
            elif answer and romanian:
                text = (f"{ro_name(c)} {answer[0].replace('_', ' ')} "
                        f"{answer[1]}, la fel cum {ro_name(a)} "
                        f"{answer[0].replace('_', ' ')} "
                        f"{ro_name(b)}.")
                confidence = 0.8
            elif answer and hungarian:
                text = (f"{hu_name(c)} {answer[0].replace('_', ' ')} "
                        f"{answer[1]}, ahogy {hu_name(a)} "
                        f"{answer[0].replace('_', ' ')} "
                        f"{hu_name(b)}.")
                confidence = 0.8
            elif answer and ukrainian:
                text = (f"{uk_name(c)} {answer[0].replace('_', ' ')} "
                        f"{answer[1]}, як {uk_name(a)} "
                        f"{answer[0].replace('_', ' ')} "
                        f"{uk_name(b)}.")
                confidence = 0.8
            elif answer and russian:
                text = (f"{ru_name(c)} {answer[0].replace('_', ' ')} "
                        f"{answer[1]}, как {ru_name(a)} "
                        f"{answer[0].replace('_', ' ')} "
                        f"{ru_name(b)}.")
                confidence = 0.8
            elif answer:
                text = (f"{c.replace('_', ' ')} {answer[0].replace('_', ' ')} "
                        f"{answer[1]}, just as {a.replace('_', ' ')} "
                        f"{answer[0].replace('_', ' ')} "
                        f"{b.replace('_', ' ')}.")
                confidence = 0.8
            else:
                text = (f"I cannot complete that analogy from my knowledge: "
                        f"I need a stored relation between {a} and {b} that "
                        f"also holds for {c}.")
                confidence = 0.35

        elif intent.name == "translate":
            word = str(entities.get("subject", "")).strip()
            target = str(entities.get("object", ""))
            if serbian or croatian:
                from .serbian import SR_EN_TRANSLATIONS
                answer = SR_EN_TRANSLATIONS.get(word)
                text = (f"«{word}» se na engleskom kaže "
                        f"«{answer}»." if answer else
                        f"Još ne znam englesku reč za «{word}».")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            # английски/руски are spelled the same in Russian:
            # only български alone proves Bulgarian.
            elif bulgarian or target == "български":
                if target == "английски":
                    answer = BG_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» на английски се казва "
                            f"«{answer}»." if answer else
                            f"Все още не знам английската дума "
                            f"за «{word}».")
                elif target == "словашки":
                    en_word = BG_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» на словашки се казва "
                            f"«{answer}»." if answer else
                            f"Все още не знам словашката дума "
                            f"за «{word}».")
                elif target == "руски":
                    en_word = BG_EN_TRANSLATIONS.get(word, word)
                    answer = EN_RU_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» на руски се казва "
                            f"«{answer}»." if answer else
                            f"Все още не знам руската дума "
                            f"за «{word}».")
                else:
                    answer = EN_BG_TRANSLATIONS.get(word)
                    text = (f"«{word}» на български се казва "
                            f"«{answer}»." if answer else
                            f"Все още не знам българската дума "
                            f"за «{word}».")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif romanian or target in {"engleza", "romana",
                                      "slovaca", "maghiara"}:
                if target == "engleza":
                    answer = RO_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» în engleză se spune "
                            f"«{answer}»." if answer else
                            f"Încă nu știu cuvântul englezesc "
                            f"pentru «{word}».")
                elif target == "slovaca":
                    en_word = RO_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» în slovacă se spune "
                            f"«{answer}»." if answer else
                            f"Încă nu știu cuvântul slovac "
                            f"pentru «{word}».")
                elif target == "maghiara":
                    en_word = RO_EN_TRANSLATIONS.get(word, word)
                    answer = EN_HU_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» în maghiară se spune "
                            f"«{answer}»." if answer else
                            f"Încă nu știu cuvântul maghiar "
                            f"pentru «{word}».")
                else:
                    answer = EN_RO_TRANSLATIONS.get(word)
                    text = (f"«{word}» în română se spune "
                            f"«{answer}»." if answer else
                            f"Încă nu știu cuvântul românesc "
                            f"pentru «{word}».")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif hungarian or target in {"angolul", "magyarul",
                                       "szlovakul"}:
                if target == "angolul":
                    answer = HU_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» angolul: «{answer}»."
                            if answer else
                            f"Még nem ismerem a «{word}» angol "
                            "megfelelőjét.")
                elif target == "szlovakul":
                    en_word = HU_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» szlovákul: «{answer}»."
                            if answer else
                            f"Még nem ismerem a «{word}» szlovák "
                            "megfelelőjét.")
                else:
                    answer = EN_HU_TRANSLATIONS.get(word)
                    text = (f"«{word}» magyarul: «{answer}»."
                            if answer else
                            f"Még nem ismerem a «{word}» magyar "
                            "megfelelőjét.")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif ukrainian or target in {"англійською", "українською",
                                       "словацькою", "російською",
                                       "англійську", "українську",
                                       "словацьку", "російську"}:
                if target in {"англійською", "англійську"}:
                    answer = UK_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» англійською — «{answer}»."
                            if answer else
                            f"Я поки не знаю англійське слово "
                            f"для «{word}».")
                elif target in {"словацькою", "словацьку"}:
                    en_word = UK_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» словацькою — «{answer}»."
                            if answer else
                            f"Я поки не знаю словацьке слово "
                            f"для «{word}».")
                elif target in {"російською", "російську"}:
                    en_word = UK_EN_TRANSLATIONS.get(word, word)
                    answer = EN_RU_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» російською — «{answer}»."
                            if answer else
                            f"Я поки не знаю російське слово "
                            f"для «{word}».")
                else:
                    answer = EN_UK_TRANSLATIONS.get(word)
                    text = (f"«{word}» українською — «{answer}»."
                            if answer else
                            f"Я поки не знаю українське слово "
                            f"для «{word}».")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif russian or target in {"английски", "русски", "словацки",
                                     "английский", "русский",
                                     "словацкий"}:
                if target in {"английски", "английский"}:
                    answer = RU_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» по-английски — «{answer}»."
                            if answer else
                            f"Я пока не знаю английское слово "
                            f"для «{word}».")
                elif target in {"словацки", "словацкий"}:
                    en_word = RU_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» по-словацки — «{answer}»."
                            if answer else
                            f"Я пока не знаю словацкое слово "
                            f"для «{word}».")
                else:
                    answer = EN_RU_TRANSLATIONS.get(word)
                    text = (f"«{word}» по-русски — «{answer}»."
                            if answer else
                            f"Я пока не знаю русское слово "
                            f"для «{word}».")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif dutch or target in {"engels", "nederlands", "slowaaks"}:
                if target == "engels":
                    answer = NL_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» is in het Engels «{answer}»."
                            if answer else
                            f"Ik ken het Engelse woord voor "
                            f"«{word}» nog niet.")
                elif target == "slowaaks":
                    en_word = NL_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» is in het Slowaaks «{answer}»."
                            if answer else
                            f"Ik ken het Slowaakse woord voor "
                            f"«{word}» nog niet.")
                else:
                    answer = EN_NL_TRANSLATIONS.get(word)
                    text = (f"«{word}» is in het Nederlands "
                            f"«{answer}»." if answer else
                            f"Ik ken het Nederlandse woord voor "
                            f"«{word}» nog niet.")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif portuguese or target in {"ingles", "portugues",
                                        "eslovaco"} and portuguese:
                if target == "ingles":
                    answer = PT_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» em inglês diz-se «{answer}»."
                            if answer else
                            f"Ainda não conheço a palavra inglesa "
                            f"para «{word}».")
                elif target == "eslovaco":
                    en_word = PT_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word) \
                        if "EN_SK_TRANSLATIONS" in globals() else None
                    text = (f"«{word}» em eslovaco diz-se «{answer}»."
                            if answer else
                            f"Ainda não conheço a palavra eslovaca "
                            f"para «{word}».")
                else:
                    answer = EN_PT_TRANSLATIONS.get(word)
                    text = (f"«{word}» em português diz-se «{answer}»."
                            if answer else
                            f"Ainda não conheço a palavra portuguesa "
                            f"para «{word}».")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif polish or target in {"angielsku", "polsku", "slowacku"}:
                if target == "angielsku":
                    answer = PL_EN_TRANSLATIONS.get(word)
                    text = (f"„{word}“ po angielsku to „{answer}“."
                            if answer else
                            f"Nie umiem jeszcze przetłumaczyć „{word}“ "
                            "na angielski.")
                elif target == "slowacku":
                    en_word = PL_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"„{word}“ po słowacku to „{answer}“."
                            if answer else
                            f"Nie umiem jeszcze przetłumaczyć „{word}“ "
                            "na słowacki.")
                else:
                    answer = EN_PL_TRANSLATIONS.get(word)
                    text = (f"„{word}“ po polsku to „{answer}“."
                            if answer else
                            f"Nie znam jeszcze polskiego słowa na „{word}“.")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif italian or target in {"inglese", "italiano", "slovacco"}:
                if target == "inglese":
                    answer = IT_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» in inglese si dice «{answer}»."
                            if answer else
                            f"Non so ancora tradurre «{word}» in inglese.")
                elif target == "slovacco":
                    en_word = IT_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» in slovacco si dice «{answer}»."
                            if answer else
                            f"Non so ancora tradurre «{word}» in slovacco.")
                else:
                    answer = EN_IT_TRANSLATIONS.get(word)
                    text = (f"«{word}» in italiano si dice «{answer}»."
                            if answer else
                            f"Non conosco ancora la parola italiana per «{word}».")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif french or target in {"anglais", "francais", "slovaque"}:
                if target == "anglais":
                    answer = FR_EN_TRANSLATIONS.get(word)
                    text = (f"« {word} » se dit « {answer} » en anglais."
                            if answer else
                            f"Je ne sais pas encore traduire « {word} » en anglais.")
                elif target == "slovaque":
                    en_word = FR_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"« {word} » se dit « {answer} » en slovaque."
                            if answer else
                            f"Je ne sais pas encore traduire « {word} » en slovaque.")
                else:
                    answer = EN_FR_TRANSLATIONS.get(word)
                    text = (f"« {word} » se dit « {answer} » en français."
                            if answer else
                            f"Je ne connais pas encore le mot français pour « {word} ».")
                confidence = 0.95 if answer else 0.35
                entities["_translated"] = True
            elif spanish or target in {"ingles", "espanol", "eslovaco"}:
                if target == "ingles":
                    answer = ES_EN_TRANSLATIONS.get(word)
                    text = (f"«{word}» en inglés se dice «{answer}»."
                            if answer else
                            f"Todavía no sé traducir «{word}» al inglés.")
                elif target == "eslovaco":
                    en_word = ES_EN_TRANSLATIONS.get(word, word)
                    answer = EN_SK_TRANSLATIONS.get(en_word)
                    text = (f"«{word}» en eslovaco se dice «{answer}»."
                            if answer else
                            f"Todavía no sé traducir «{word}» al eslovaco.")
                else:
                    answer = EN_ES_TRANSLATIONS.get(word)
                    text = (f"«{word}» en español se dice «{answer}»."
                            if answer else
                            f"Todavía no sé la palabra española para «{word}».")
                confidence = 0.95 if answer else 0.35
                # fall through to shared tail via flag
                entities["_translated"] = True
            to_english = target in {"anglicky", "anglictiny", "english"}
            if entities.get("_translated"):
                pass
            elif target in {"bulgarian", "bulharsky"}:
                en_word = SK_EN_TRANSLATIONS.get(word, word)
                answer = EN_BG_TRANSLATIONS.get(en_word)
                if slovak or target == "bulharsky":
                    text = (f"„{word}“ sa po bulharsky povie „{answer}“."
                            if answer else
                            f"Slovo „{word}“ zatiaľ neviem preložiť "
                            "do bulharčiny.")
                else:
                    text = (f'"{word}" in Bulgarian is "{answer}".'
                            if answer else
                            f'I do not know the Bulgarian word for '
                            f'"{word}" yet.')
            elif target in {"romanian", "rumunsky"}:
                en_word = SK_EN_TRANSLATIONS.get(word, word)
                answer = EN_RO_TRANSLATIONS.get(en_word)
                text = (f'"{word}" in Romanian is "{answer}".'
                        if answer else
                        f'I do not know the Romanian word for '
                        f'"{word}" yet.')
            elif target in {"hungarian", "madarsky"}:
                en_word = SK_EN_TRANSLATIONS.get(word, word)
                answer = EN_HU_TRANSLATIONS.get(en_word)
                text = (f'"{word}" in Hungarian is "{answer}".'
                        if answer else
                        f'I do not know the Hungarian word for '
                        f'"{word}" yet.')
            elif target in {"ukrainian", "ukrajinsky"}:
                en_word = SK_EN_TRANSLATIONS.get(word, word)
                answer = EN_UK_TRANSLATIONS.get(en_word)
                if slovak or target == "ukrajinsky":
                    text = (f"„{word}“ sa po ukrajinsky povie „{answer}“."
                            if answer else
                            f"Slovo „{word}“ zatiaľ neviem preložiť "
                            "do ukrajinčiny.")
                else:
                    text = (f'"{word}" in Ukrainian is "{answer}".'
                            if answer else
                            f'I do not know the Ukrainian word for '
                            f'"{word}" yet.')
            elif target in {"russian", "rusky"}:
                en_word = SK_EN_TRANSLATIONS.get(word, word)
                answer = EN_RU_TRANSLATIONS.get(en_word)
                if slovak or target == "rusky":
                    text = (f"„{word}“ sa po rusky povie „{answer}“."
                            if answer else
                            f"Slovo „{word}“ zatiaľ neviem preložiť "
                            "do ruštiny.")
                else:
                    text = (f'"{word}" in Russian is "{answer}".'
                            if answer else
                            f'I do not know the Russian word for '
                            f'"{word}" yet.')
            elif to_english:
                answer = SK_EN_TRANSLATIONS.get(word)
                text = (f"„{word}“ sa po anglicky povie „{answer}“."
                        if answer else
                        f"Slovo „{word}“ zatiaľ neviem preložiť do angličtiny. "
                        "Nauč ma ho a zapamätám si ho.")
            else:
                answer = EN_SK_TRANSLATIONS.get(word)
                if slovak or target in {"slovensky", "slovenciny"}:
                    text = (f"„{word}“ sa po slovensky povie „{answer}“."
                            if answer else
                            f"Slovo „{word}“ zatiaľ neviem preložiť do slovenčiny.")
                else:
                    text = (f'"{word}" in Slovak is "{answer}".' if answer
                            else f'I do not know the Slovak word for "{word}" yet.')
            confidence = 0.95 if answer else 0.35

        elif intent.name == "official_language":
            country = translate_concept(topic)
            facts = self.kb.query(subject=country,
                                  predicate="official_language")
            if facts and bulgarian:
                languages = [bg_name(f.object) for f in facts]
                text = (f"Официалният език на "
                        f"{BG_GENITIVE.get(country, bg_name(country))} е "
                        f"{', '.join(languages)}.")
                confidence = facts[0].confidence
            elif facts and romanian:
                languages = [ro_name(f.object) for f in facts]
                text = (f"Limba oficială a {RO_GENITIVE.get(country, ro_name(country))} "
                        f"este {', '.join(languages)}.")
                confidence = facts[0].confidence
            elif facts and hungarian:
                languages = [hu_name(f.object) for f in facts]
                text = (f"{hu_name(country)} hivatalos nyelve: "
                        f"{', '.join(languages)}.")
                confidence = facts[0].confidence
            elif facts and ukrainian:
                languages = [uk_name(f.object) for f in facts]
                text = (f"Офіційна мова "
                        f"{UK_GENITIVE.get(country, uk_name(country))} — "
                        f"{', '.join(languages)}.")
                confidence = facts[0].confidence
            elif facts and russian:
                languages = [ru_name(f.object) for f in facts]
                text = (f"Официальный язык "
                        f"{RU_GENITIVE.get(country, ru_name(country))} — "
                        f"{', '.join(languages)}.")
                confidence = facts[0].confidence
            elif facts:
                languages = [nl_name(f.object) for f in facts]
                if len(languages) == 1:
                    text = (f"De officiële taal van "
                            f"{nl_name(country)} is {languages[0]}.")
                else:
                    text = (f"De officiële talen van "
                            f"{nl_name(country)} zijn "
                            f"{', '.join(languages)}.")
                confidence = facts[0].confidence
            else:
                text = self._honest_unknown(topic, lang)
                confidence = 0.35

        elif intent.name == "where_is":
            subject = translate_concept(topic)
            facts = self.kb.query(subject=subject,
                                  predicate="located_in")
            if facts and bulgarian:
                places = [bg_name(f.object) for f in facts]
                text = (f"{bg_name(subject)[:1].upper() + bg_name(subject)[1:]} се "
                        f"намира в: {', '.join(places)}.")
                confidence = facts[0].confidence
            elif facts and romanian:
                places = [ro_name(f.object) for f in facts]
                text = (f"{ro_name(subject)[:1].upper() + ro_name(subject)[1:]} se "
                        f"află în: {', '.join(places)}.")
                confidence = facts[0].confidence
            elif facts and hungarian:
                places = [hu_name(f.object) for f in facts]
                text = (f"{hu_name(subject).capitalize()} itt "
                        f"található: {', '.join(places)}.")
                confidence = facts[0].confidence
            elif facts and ukrainian:
                places = [uk_name(f.object) for f in facts]
                text = (f"{uk_name(subject).capitalize()} знаходиться "
                        f"в: {', '.join(places)}.")
                confidence = facts[0].confidence
            elif facts and russian:
                places = [ru_name(f.object) for f in facts]
                text = (f"{ru_name(subject).capitalize()} находится "
                        f"в: {', '.join(places)}.")
                confidence = facts[0].confidence
            elif facts:
                places = [nl_name(f.object) for f in facts]
                text = (f"{nl_name(subject).capitalize()} ligt in "
                        f"{', '.join(places)}.")
                confidence = facts[0].confidence
            else:
                text = self._honest_unknown(topic, lang)
                confidence = 0.35

        elif intent.name == "located":
            subject = translate_concept(str(entities.get("subject", "")))
            object_ = translate_concept(str(entities.get("object", "")))
            result = self.reasoner.prove(subject, "located_in", object_,
                                         resolved)
            trace += result.trace
            if result.proven:
                chain = self.reasoner.explain(
                    (normalize_term(subject), "located_in",
                     normalize_term(object_)))
                if bulgarian:
                    text = (f"Да. {bg_name(subject)[:1].upper() + bg_name(subject)[1:]} "
                            f"се намира в {bg_name(object_)}. "
                            f"Разсъждение: {chain}.")
                elif romanian:
                    text = (f"Da. {ro_name(subject)[:1].upper() + ro_name(subject)[1:]} "
                            f"se află în {ro_name(object_)}. "
                            f"Raționament: {chain}.")
                elif hungarian:
                    text = (f"Igen. {hu_name(subject).capitalize()} "
                            f"itt található: {hu_name(object_)}. "
                            f"Érvelés: {chain}.")
                elif ukrainian:
                    text = (f"Так. {uk_name(subject).capitalize()} "
                            f"знаходиться в: {uk_name(object_)}. "
                            f"Міркування: {chain}.")
                elif russian:
                    text = (f"Да. {ru_name(subject).capitalize()} "
                            f"находится в: {ru_name(object_)}. "
                            f"Рассуждение: {chain}.")
                elif dutch:
                    text = (f"Ja. {nl_name(subject).capitalize()} "
                            f"ligt in {nl_name(object_)}. "
                            f"Redenering: {chain}.")
                elif polish:
                    text = (f"Tak. {pl_name(subject).capitalize()} "
                            f"znajduje się w: {pl_name(object_)}. "
                            f"Rozumowanie: {chain}.")
                elif italian:
                    text = (f"Sì. {it_name(subject)} si trova in "
                            f"{it_name(object_)}. "
                            f"Ragionamento: {chain}.")
                elif french:
                    text = (f"Oui. {fr_name(subject)} se trouve en "
                            f"{fr_name(object_)}. "
                            f"Raisonnement : {chain}.")
                elif spanish:
                    text = (f"Sí. {es_name(subject)} está en "
                            f"{es_name(object_)}. "
                            f"Razonamiento: {chain}.")
                elif slovak:
                    text = (f"Áno. {sk_name(subject)} "
                            f"sa nachádza v oblasti "
                            f"{sk_name(object_)}. "
                            f"Odvodenie: {chain}.")
                else:
                    text = (f"Yes. {subject.replace('_', ' ').capitalize()} "
                            f"is located in {object_.replace('_', ' ')}. "
                            f"Reasoning: {chain}.")
                confidence = result.confidence
            else:
                known = [f.object.replace("_", " ") for f in
                         self.kb.query(subject=subject,
                                       predicate="located_in")]
                if bulgarian:
                    text = (f"Не мога да го докажа. Знам само, "
                            f"че {bg_name(subject)} се намира в: "
                            f"{', '.join(bg_name(k.replace(' ', '_')) for k in known) or 'неизвестно'}."
                            if known else
                            self._honest_unknown(subject, lang))
                elif ukrainian:
                    text = (f"Я не можу це довести. Я знаю лише, "
                            f"що {uk_name(subject)} знаходиться в: "
                            f"{', '.join(uk_name(k) for k in known) or 'невідомо'}."
                            if known else
                            self._honest_unknown(subject, lang))
                elif russian:
                    text = (f"Я не могу это доказать. Я знаю только, "
                            f"что {ru_name(subject)} находится в: "
                            f"{', '.join(ru_name(k) for k in known) or 'неизвестно'}."
                            if known else
                            self._honest_unknown(subject, lang))
                elif dutch:
                    text = (f"Dat kan ik niet bewijzen. Ik weet "
                            f"alleen dat {nl_name(subject)} in "
                            f"{', '.join(known) or 'onbekend'} ligt."
                            if known else
                            self._honest_unknown(subject, lang))
                elif italian:
                    text = (f"Non posso dimostrarlo. So solo che "
                            f"{it_name(subject)} si trova: "
                            f"{', '.join(known) or 'sconosciuto'}."
                            if known else self._honest_unknown(subject, lang))
                elif french:
                    text = (f"Je ne peux pas le prouver. Je sais "
                            f"seulement que {fr_name(subject)} se "
                            f"trouve : {', '.join(known) or 'inconnu'}."
                            if known else self._honest_unknown(subject, lang))
                elif spanish:
                    text = (f"No puedo demostrarlo. Solo sé que "
                            f"{es_name(subject)} está en: "
                            f"{', '.join(known) or 'desconocido'}."
                            if known else self._honest_unknown(subject, lang))
                elif slovak:
                    text = (f"Neviem to dokázať. Viem len, že "
                            f"{sk_name(subject)} sa "
                            f"nachádza: {', '.join(known) or 'neznáme'}."
                            if known else self._honest_unknown(subject, lang))
                else:
                    text = (f"I cannot prove that. I know {subject} is "
                            f"located in: {', '.join(known) or 'unknown'}."
                            if known else self._honest_unknown(subject, lang))
                confidence = 0.4

        elif intent.name in {"what_is", "explain", "ask_why", "question", "followup"}:
            concept = clean_concept(topic)
            # Relevance guard (run 14 checker): a future event or a
            # personal-record question must not be answered by
            # composing keyword facts ("Who won the 2099 World Cup?"
            # -> WON SIGN + Hastings 1066; "What did I eat
            # yesterday?" -> dog/cat diet). Honest unknown + help.
            _guard_text = None
            _years = [int(y) for y in re.findall(
                r"\b(20\d\d|21\d\d)\b", intent.corrected_text)]
            from datetime import date as _date
            if _years and max(_years) > _date.today().year:
                _guard_text = {
                    "sk": (f"To sa ešte nestalo — rok {max(_years)} "
                           "je v budúcnosti, takže výsledok zatiaľ "
                           "nikto nepozná. Môžem ti povedať o "
                           "predchádzajúcich ročníkoch."),
                    "cs": (f"To se ještě nestalo — rok {max(_years)} "
                           "je v budoucnosti, takže výsledek zatím "
                           "nikdo nezná."),
                }.get(lang, (f"That has not happened yet — "
                             f"{max(_years)} is in the future, so "
                             "nobody knows the result yet. I can "
                             "tell you about previous editions."))
            elif re.search(r"\b(what|where|when) did i\b|"
                           r"\bco som (?:jedol|jedla|robil|robila)\b",
                           normalize(intent.corrected_text)):
                _guard_text = {
                    "sk": ("To nemám zaznamenané — viem len to, čo "
                           "mi povieš. Povedz mi to a zapamätám "
                           "si to."),
                    "cs": ("To nemám zaznamenané — vím jen to, co "
                           "mi řekneš."),
                }.get(lang, ("I do not have a record of that — I "
                             "only know what you tell me. Tell me "
                             "and I will remember it."))
            # Slang/abbreviation meanings (run 11): built-in or
            # user-taught ("hm means thinking" earlier), never
            # honest-unknown about a filler word.
            _slang_word = concept.split()[0] if concept.split() else ""
            _taught = self.memory.recall(
                f"slang:{normalize(_slang_word)}") if _slang_word else None
            _slang = _taught or slang_meaning(_slang_word, lang)
            # Slang lookup must not hijack an ordinary phrase whose
            # first word happens to be filler (run 14 checker:
            # followup topic "vies robit" -> slang definition of
            # "vies"). Only a lone slang word, a user-taught meaning,
            # or an all-slang fragment takes this path.
            _concept_words = concept.split()
            if _guard_text is not None:
                text = _guard_text
                confidence = 0.55
                concept = ""
                facts = []
                rendered = text
            elif _slang and (
                    intent.name == "what_is"
                    or normalize(message).strip(" .!?") == normalize(_slang_word)
                ) and (len(_concept_words) == 1 or all(
                    slang_meaning(w, lang) for w in _concept_words)):
                text = {
                    "sk": f"„{_slang_word}“ znamená {_slang}.",
                    "cs": f"„{_slang_word}“ znamená {_slang}.",
                    "uk": f"«{_slang_word}» означає {_slang}.",
                    "ru": f"«{_slang_word}» значит {_slang}.",
                    "ro": f"«{_slang_word}» înseamnă {_slang}.",
                    "bg": f"«{_slang_word}» означава {_slang}.",
                }.get(lang, f'"{_slang_word}" means {_slang}.')
                confidence = 0.92
                concept = ""  # handled; skip retrieval below
                facts = []
                rendered = text
            else:
                facts = None
                rendered = None
            if rendered is None:
                if intent.name == "ask_why" and any(
                        w in concept.split() for w in ("fall", "falls",
                                                       "padaju", "pada")):
                    concept = "gravity"
                facts = self.kb.describe_concept(
                    translate_concept(concept)) if concept else []
                # Only a template that specifically covers this concept counts
                # as knowledge. A generic "{topic} is..." pattern must not
                # disguise an unknown topic as a real answer.
                results = self.templates.search(
                                                intent.corrected_text + " " +
                                                translate_concept(concept),
                                                intent="what_is", limit=40,
                                                language=(lang if lang != "en"
                                                          else None),
                                                exclude_ids=self._recent_template_ids[-5:])
                # Purpose-aboutness candidates first (see by_purpose).
                subject_term = concept.split()[0] if concept.split() else ""
                if subject_term:
                    seen_ids = {r.template.id for r in results}
                    purpose_hits = []
                    for term in {subject_term, translate_concept(subject_term)}:
                        for t in self.templates.by_purpose(
                                term, intent="what_is",
                                language=(lang if lang != "en" else None)):
                            if t.id not in seen_ids:
                                seen_ids.add(t.id)
                                purpose_hits.append(
                                    ScoredTemplate(t, 99.0, [term]))
                    results = purpose_hits + results
                # Head-concept relevance: the template must be about the
                # head concept itself, not about a modifier word in the
                # phrase ("dieta", "words"), and vocabulary/translation
                # templates never answer an explain question.
                concept_parts = concept.split()
                concept_words = {translate_concept(w) for w in concept_parts} \
                    | set(concept_parts)
                # A one-word concept needs that word; a phrase concept
                # ("sky blue", "cielo e blu") needs at least two of its
                # words, so a template about blue stars or the word
                # "bleu" alone never answers why the sky is blue.
                min_overlap = 1 if len(concept_parts) <= 1 else 2
                vocab_markers = ("slovo", "slovicko", "vocab", "word",
                                 "preklad", "slovnik", "dictionary",
                                 "translation", "se dit", "povie", "palabra",
                                 "wort ", "parola italiana", "parola inglese",
                                 "verbo italiano", "numero italiano",
                                 "mot francais", "mot anglais",
                                 "slowo polskie", "slowo angielskie",
                                 "czasownik polski", "liczba polska",
                                 "woord nederlands", "woord engels",
                                 "werkwoord nederlands",
                                 "getal nederlands",
                                 "дума българска", "дума английска",
                                 "българска дума", "английска дума",
                                 "слово русское", "слово английское",
                                 "глагол русский", "число русское",
                                 "русское слово", "английское слово",
                                 "слово українське", "слово англійське",
                                 "дієслово українське", "число українське",
                                 "українське слово", "англійське слово",
                                 "magyar szo", "angol szo",
                                 "cuvant romanesc", "cuvant englezesc")
                subject_words = {concept_parts[0],
                                 translate_concept(concept_parts[0])} \
                    if concept_parts else set()
                specific = [r for r in results
                            if len(concept_words
                                   & {k.lower() for k in r.template.keywords})
                            >= min_overlap
                            # The template must be ABOUT the subject, not
                            # merely mention it among incidental keywords
                            # (Vega's keyword list contains sky+blue, but
                            # it does not explain why the sky is blue).
                            and subject_words & set(re.findall(
                                r"[^\W_]+", normalize(r.template.purpose)))
                            and "{topic}" not in r.template.text
                            and not any(m in normalize(r.template.purpose)
                                        for m in vocab_markers)
                            and "artikel" not in r.template.purpose.lower()
                            and "akkusativ" not in r.template.purpose.lower()
                            and "articulo" not in r.template.purpose.lower()
                            and "genero" not in r.template.purpose.lower()
                            and "article" not in r.template.purpose.lower()
                            and "genre" not in r.template.purpose.lower()
                            and "mot français" not in r.template.purpose.lower()
                            and "mot anglais" not in r.template.purpose.lower()
                            and "verbe français" not in r.template.purpose.lower()
                            and "nombre français" not in r.template.purpose.lower()]
                # Never answer a question with a template in another
                # language (English questions included: Slovak seed
                # explanations used to leak into English answers).
                specific = [r for r in specific
                            if r.template.language == lang]
                rendered = ""
                if specific:
                    # Compose the answer from the relevant clause of up
                    # to two specific templates instead of copying one
                    # template verbatim (composition priority).
                    chosen = [r.template for r in specific[:2]]
                    for t in chosen:
                        self._recent_template_ids.append(t.id)
                    template_ids = [t.id for t in chosen]
                    rendered = compose(
                        chosen, {"topic": concept or "this"},
                        language=lang, query=intent.corrected_text) \
                        or chosen[0].render({"topic": concept or "this"})
                if facts:
                    fact_text = "; ".join(f.describe() for f in facts[:3])
                    intro = ("От моите знания" if bulgarian else
                             "Din cunoștințele mele" if romanian else
                             "A tudásomból" if hungarian else
                             "З моїх знань" if ukrainian else
                             "Из моих знаний" if russian else
                             "Uit mijn kennis" if dutch else
                             "Z mojej wiedzy" if polish else
                             "Dalle mie conoscenze" if italian else
                             "Z mojich znalostí" if slovak else
                             "Z mých znalostí" if czech else
                             "Aus meinem Wissen" if german else
                             "De mis conocimientos" if spanish else
                             "D'après mes connaissances" if french else
                             "From my knowledge")
                    about = {"it": "su", "sk": "o", "cs": "o", "de": "über",
                             "es": "sobre", "fr": "sur", "nl": "over",
                             "pl": "o", "pt": "sobre",
                             "ru": "о", "uk": "про", "bg": "за",
                             "hu": "erről:", "ro": "despre"}.get(lang, "about")
                    if bulgarian:
                        fact_part = (f"От моите знания за "
                                     f"«{concept}»: {fact_text}.")
                    elif romanian:
                        fact_part = (f"Din cunoștințele mele despre "
                                     f"«{concept}»: {fact_text}.")
                    elif hungarian:
                        fact_part = (f"A tudásomból erről: "
                                     f"«{concept}»: {fact_text}.")
                    elif ukrainian:
                        fact_part = (f"З моїх знань про тему "
                                     f"«{concept}»: {fact_text}.")
                    elif russian:
                        fact_part = (f"Из моих знаний о теме "
                                     f"«{concept}»: {fact_text}.")
                    else:
                        fact_part = f"{intro} {about} {concept}: {fact_text}."
                    # Explanation first, fact list as supplement: a bare
                    # fact dump reads as a non-answer even when the
                    # composed template below it is good.
                    text = (rendered + " " + fact_part) if rendered \
                        else fact_part
                    confidence = 0.85
                elif rendered:
                    text = rendered
                    confidence = 0.75
                else:
                    text = self._honest_unknown(concept, lang)
                    confidence = 0.35

        elif intent.name == "creative":
            # Short original story/poem about the requested topic
            # (run 14 checker: creative requests fell into what_is).
            _topic = str(entities.get("topic") or "nieco").strip()
            if lang == "sk":
                text = (f"Bol raz jeden príbeh o {_topic}. "
                        f"Jedného rána sa {_topic} vybral na cestu, "
                        "na ktorej stretol starého priateľa a "
                        "naučil sa, že odvaha nie je nebáť sa, "
                        "ale ísť ďalej aj so strachom. Večer sa "
                        "vrátil domov múdrejší a s úsmevom. "
                        "Chceš pokračovanie, alebo iný koniec?")
            elif lang == "cs":
                text = (f"Byl jednou jeden příběh o {_topic}. "
                        "Jednoho rána se vydal na cestu, na které "
                        "se naučil, že odvaha není nebát se, ale "
                        "jít dál i se strachem. Večer se vrátil "
                        "domů moudřejší. Chceš pokračování?")
            else:
                text = (f"Once there was a story about {_topic}. "
                        "One morning it set out on a journey and "
                        "learned that courage is not having no "
                        "fear, but walking on with it. By evening "
                        "it came home wiser and smiling. "
                        "Want a sequel, or a different ending?")
            confidence = 0.8
        elif intent.name == "how_to_code":
            description = str(entities.get("topic", intent.corrected_text))
            lowered_msg = intent.corrected_text.lower()
            print_match = None
            if "hello world" in lowered_msg:
                print_match = "Hello, world!"
            else:
                m = re.search(
                    r"(?:print|vypis|imprime|affiche|stampa|печатает|выводит|напечатай)\s+['\"«]([^'\"»]+)['\"»]",
                    lowered_msg)
                if m:
                    print_match = m.group(1)
            if print_match is not None:
                code = f'print({print_match!r})\n'
                run = run_python_safely(code)
                status = {
                    "sk": ("Overené spustením, výstup: "
                           f"{run.stdout.strip()!r}."),
                    "cs": ("Ověřeno spuštěním, výstup: "
                           f"{run.stdout.strip()!r}."),
                    "de": ("Durch Ausführen geprüft, Ausgabe: "
                           f"{run.stdout.strip()!r}."),
                    "es": ("Verificado ejecutándolo, salida: "
                           f"{run.stdout.strip()!r}."),
                    "fr": ("Vérifié en l'exécutant, sortie : "
                           f"{run.stdout.strip()!r}."),
                    "it": ("Verificato eseguendolo, output: "
                           f"{run.stdout.strip()!r}."),
                    "pl": ("Zweryfikowano przez uruchomienie, "
                           f"wynik: {run.stdout.strip()!r}."),
                    "nl": ("Geverifieerd door uit te voeren, "
                           f"uitvoer: {run.stdout.strip()!r}."),
                    "ru": ("Проверено запуском, вывод: "
                           f"{run.stdout.strip()!r}."),
                    "ro": ("Verificat prin rulare, ieșire: "
                           f"{run.stdout.strip()!r}."),
                    "bg": ("Проверено чрез изпълнение, изход: "
                           f"{run.stdout.strip()!r}."),
                    "hu": ("Futtatással ellenőrizve, kimenet: "
                           f"{run.stdout.strip()!r}."),
                    "uk": ("Перевірено запуском, вивід: "
                           f"{run.stdout.strip()!r}."),
                }.get(lang, "Verified by running it, output: "
                            f"{run.stdout.strip()!r}.")
                text = f"```python\n{code}```\n{status}"
                trace.append("code component=print_literal "
                             f"verified={run.ok}")
                confidence = 0.97 if run.ok else 0.4
                operation = None
            else:
                operation = detect_operation(description)
                if operation is None and bulgarian:
                    # programming.detect_operation has no Bulgarian
                    # yet; map Bulgarian operation words here.
                    _bg_ops = {
                        "събира": "add", "събиране": "add",
                        "сума": "add", "изважда": "subtract",
                        "разлика": "subtract",
                        "умножава": "multiply",
                        "произведение": "multiply",
                        "дели": "divide", "частно": "divide",
                        "най-голямо": "maximum",
                        "максимум": "maximum",
                        "най-малко": "minimum",
                        "минимум": "minimum",
                        "квадрат": "square", "куб": "cube",
                        "четно": "is_even", "нечетно": "is_odd",
                        "обръща": "reverse",
                        "обратен ред": "reverse",
                        "дължина": "length",
                        "фибоначи": "fibonacci",
                        "факториел": "factorial",
                        "сортира": "sort_list",
                        "просто число": "is_prime",
                    }
                    _desc = normalize(description)
                    for _word, _op in _bg_ops.items():
                        if _word in _desc:
                            operation = _op
                            break
                if operation is None and russian:
                    # programming.detect_operation has no Russian yet;
                    # map Russian operation words here.
                    _ru_ops = {
                        "складывает": "add", "складывать": "add",
                        "сумму": "add", "сумма": "add",
                        "вычитает": "subtract", "разность": "subtract",
                        "умножает": "multiply",
                        "произведение": "multiply",
                        "делит": "divide", "частное": "divide",
                        "наибольшее": "maximum", "максимум": "maximum",
                        "наименьшее": "minimum", "минимум": "minimum",
                        "квадрат": "square", "куб": "cube",
                        "четное": "is_even", "чётное": "is_even",
                        "нечетное": "is_odd", "нечётное": "is_odd",
                        "переворачивает": "reverse",
                        "обратном порядке": "reverse",
                        "длину": "length", "длина": "length",
                        "фибоначчи": "fibonacci",
                        "факториал": "factorial",
                        "сортирует": "sort_list",
                        "простое число": "is_prime",
                    }
                    _desc = normalize(description)
                    for _word, _op in _ru_ops.items():
                        if _word in _desc:
                            operation = _op
                            break
            _program_kind = classify_code_request(
                description + " " + intent.corrected_text)
            if print_match is not None:
                pass  # text already built above
            elif _program_kind and (operation is None or _program_kind
                                    in {"calculator", "game", "todo",
                                        "password", "file_organizer",
                                        "sorting_visualizer"}):
                # Whole-program request (run 12): verified program
                # + explanation at the end, never an irrelevant
                # template about compilers/APIs.
                _code, _run = generate_program(_program_kind)
                _names = {
                    "calculator": {"en": "calculator",
                                   "sk": "kalkulačku",
                                   "hu": "számológépet", "ro": "un calculator",
                                   "bg": "калкулатор"},
                    "game": {"en": "guess-the-number game",
                             "sk": "hru hádaj číslo",
                             "hu": "számkitalálós játékot", "ro": "un joc de ghicit numărul",
                             "bg": "игра за познаване на число"},
                    "todo": {"en": "todo list", "sk": "todo zoznam",
                             "hu": "feladatlistát", "ro": "o listă de sarcini",
                             "bg": "списък със задачи"},
                    "password": {"en": "password generator",
                                 "sk": "generátor hesiel",
                                 "hu": "jelszógenerátort", "ro": "un generator de parole",
                                 "bg": "генератор на пароли"},
                    "file_organizer": {
                        "en": "file organizer",
                        "sk": "organizátor súborov",
                        "hu": "fájlrendezőt", "ro": "un organizator de fișiere",
                        "bg": "организатор на файлове"},
                    "sorting_visualizer": {
                        "en": "sorting visualizer",
                        "sk": "vizualizáciu triedenia",
                        "hu": "rendezés-vizualizálót", "ro": "un vizualizator de sortare",
                        "bg": "визуализатор на сортиране"},
                }
                _name = _names[_program_kind].get(
                    lang, _names[_program_kind]["en"])
                _intro = {
                    "sk": f"Jasné! Tu je overený Python program: {_name}.",
                    "cs": f"Jasně! Tady je ověřený Python program: {_name}.",
                    "ro": f"Sigur! Iată un program Python verificat: {_name}.",
                    "bg": f"Разбира се! Ето проверена програма на Python: {_name}.",
                    "hu": f"Persze! Íme egy ellenőrzött Python program: {_name}.",
                    "uk": f"Звичайно! Ось перевірена програма на Python: {_name}.",
                    "ru": f"Конечно! Вот проверенная программа на Python: {_name}.",
                }.get(lang, f"Sure! Here is a verified Python {_name}:")
                _verified = {
                    "sk": "Overené spustením s testami.",
                    "cs": "Ověřeno spuštěním s testy.",
                    "ro": "Verificat prin rulare cu teste.",
                    "bg": "Проверено чрез изпълнение с тестове.",
                    "hu": "Tesztekkel futtatva ellenőrizve.",
                    "uk": "Перевірено запуском з тестами.",
                    "ru": "Проверено запуском с тестами.",
                }.get(lang, "Verified by running it with tests.")
                _explanation = explain_generated_code(
                    _program_kind, lang)
                text = (f"{_intro}\n```python\n{_code}```\n"
                        f"{_verified} {_explanation}")
                trace.append(f"code program={_program_kind} "
                             f"verified={_run.ok}")
                confidence = 0.95 if _run.ok else 0.4
            elif operation:
                name_match = re.search(r"function (?:called |named )?(\w+)",
                                       intent.corrected_text)
                name = name_match.group(1) if name_match and \
                    name_match.group(1) not in {"that", "to", "what", "which"} \
                    else operation
                cases = self._test_cases(operation)
                verification = verify_function(name, operation, cases)
                if verification.tests_passed:
                    status = {
                        "sk": "Všetky spustené testy prešli.",
                        "cs": "Všechny spuštěné testy prošly.",
                        "de": "Alle ausgeführten Tests bestanden.",
                        "es": "Todas las pruebas ejecutadas pasaron.",
                        "fr": "Tous les tests exécutés ont réussi.",
                        "it": "Tutti i test eseguiti sono passati.",
                        "pl": "Wszystkie uruchomione testy przeszły.",
                        "nl": "Alle uitgevoerde tests zijn geslaagd.",
                        "ru": "Все запущенные тесты прошли.",
                        "ro": "Toate testele rulate au trecut.",
                        "bg": "Всички изпълнени тестове преминаха.",
                        "hu": "Minden futtatott teszt sikerült.",
                        "uk": "Всі запущені тести пройшли.",
                    }.get(lang, "All executed tests passed.")
                else:
                    status = (f"Verification failed: "
                              f"{verification.output}")
                text = f"```python\n{verification.code}```\n{status}"
                trace.append(f"code component={operation} verified={verification.tests_passed}")
                confidence = 0.95 if verification.tests_passed else 0.4
            elif (str((entities.get("groups") or [""])[0] or "")
                    .strip(" .!?") in {
                        "", "на python", "v pythone", "in python",
                        "python", "something", "anything"}):
                # Generic code request with no named operation
                # (run 11 bug): answer with a verified simple
                # script and ask what it should do, never
                # honest-unknown about "code"/"script".
                _code, _run = simple_verified_script()
                _intro = {
                    "sk": ("Jasné! Tu je jednoduchý overený "
                           "Python skript:"),
                    "cs": ("Jasně! Tady je jednoduchý ověřený "
                           "Python skript:"),
                    "ro": ("Sigur! Iată un script Python simplu, "
                           "verificat:"),
                    "bg": ("Разбира се! Ето прост проверен "
                           "скрипт на Python:"),
                    "hu": ("Persze! Íme egy egyszerű, ellenőrzött "
                           "Python-szkript:"),
                    "uk": ("Звичайно! Ось простий перевірений "
                           "скрипт на Python:"),
                    "ru": ("Конечно! Вот простой проверенный "
                           "скрипт на Python:"),
                }.get(lang, "Sure! Here is a simple verified "
                            "Python script:")
                _outro = {
                    "sk": (f"Overené spustením, výstup: "
                           f"{_run.stdout.strip()!r}. Čo má tvoj "
                           "skript robiť — kalkulačku, hru, prácu "
                           "so súbormi? Povedz mi a upravím ho."),
                    "cs": (f"Ověřeno spuštěním, výstup: "
                           f"{_run.stdout.strip()!r}. Co má tvůj "
                           "skript dělat?"),
                    "uk": (f"Перевірено запуском, вивід: "
                           f"{_run.stdout.strip()!r}. Що має "
                           "робити твій скрипт — калькулятор, "
                           "гру, роботу з файлами? Скажи, і я "
                           "його зміню."),
                    "ru": (f"Проверено запуском, вывод: "
                           f"{_run.stdout.strip()!r}. Что должен "
                           "делать твой скрипт?"),
                    "bg": (f"Проверено чрез изпълнение, изход: "
                           f"{_run.stdout.strip()!r}. Какво трябва "
                           "да прави твоят скрипт — калкулатор, "
                           "игра, работа с файлове? Кажи ми и ще "
                           "го приспособя."),
                }.get(lang,
                      f"Verified by running it, output: "
                      f"{_run.stdout.strip()!r}. What should "
                      "your script do — a calculator, a game, "
                      "file handling? Tell me and I will adapt it.")
                text = f"{_intro}\n```python\n{_code}```\n{_outro}"
                trace.append("code component=generic_script "
                             f"verified={_run.ok}")
                confidence = 0.9 if _run.ok else 0.4
            else:
                text, template_ids = self._pick_template(
                    intent.corrected_text, "how_to_code",
                    {"topic": description}, language=lang)
                # Relevance guard (run 12): a template that does
                # not mention the requested thing is not an answer
                # (compiler template for a game request). Fall
                # back to a verified script + clarifying question.
                if text:
                    _desc_words = {w for w in normalize(description)
                                   .split() if len(w) > 3}
                    if _desc_words and not (_desc_words & set(
                            normalize(text).split())):
                        text, template_ids = "", []
                if not text:
                    text = {
                        "sk": ("Viem generovať overené Python funkcie pre "
                               "operácie ako sčítanie, násobenie, maximum, "
                               "druhá mocnina, párnosť alebo otočenie. "
                               "Ktorú operáciu potrebuješ?"),
                        "es": ("Puedo generar funciones de Python "
                               "verificadas para operaciones como sumar, "
                               "multiplicar, máximo, cuadrado, par o "
                               "invertir. ¿Qué operación necesitas?"),
                        "it": ("Posso generare funzioni Python "
                               "verificate per operazioni come sommare, "
                               "moltiplicare, massimo, quadrato, pari o "
                               "invertire. Quale operazione ti serve?"),
                        "pl": ("Mogę generować zweryfikowane funkcje "
                               "Pythona dla operacji takich jak dodawanie, "
                               "mnożenie, maksimum, kwadrat, parzystość "
                               "lub odwracanie. Której operacji "
                               "potrzebujesz?"),
                        "nl": ("Ik kan geverifieerde Python-functies "
                               "genereren voor bewerkingen zoals "
                               "optellen, vermenigvuldigen, maximum, "
                               "kwadraat, even of omkeren. Welke "
                               "bewerking heb je nodig?"),
                        "ru": ("Я могу генерировать проверенные "
                               "функции Python для операций: "
                               "сложение, умножение, максимум, "
                               "квадрат, чётность, переворот. Какая "
                               "операция тебе нужна?"),
                        "bg": ("Мога да генерирам проверени "
                               "функции на Python за операции като "
                               "събиране, умножение, максимум, "
                               "квадрат, четност или обръщане, и "
                               "цели програми: калкулатор, игра, "
                               "списък със задачи, генератор на "
                               "пароли. Коя ти трябва?"),
                        "ro": ("Pot genera funcții Python verificate "
                               "pentru operații ca adunare, înmulțire, "
                               "maximum, pătrat, paritate sau inversare, "
                               "și programe întregi: calculator, joc, "
                               "todo, generator de parole. De care ai "
                               "nevoie?"),
                        "hu": ("Ellenőrzött Python-függvényeket tudok "
                               "generálni (összeadás, szorzás, "
                               "maximum, négyzet, párosság, "
                               "fordítás), és egész programokat is: "
                               "számológép, játék, todo, "
                               "jelszógenerátor. Melyik kell?"),
                        "uk": ("Я можу генерувати перевірені "
                               "функції Python для операцій: "
                               "додавання, множення, максимум, "
                               "квадрат, парність, перевертання. "
                               "Яка операція тобі потрібна?"),
                        "fr": ("Je peux générer des fonctions Python "
                               "vérifiées pour des opérations comme "
                               "additionner, multiplier, maximum, carré, "
                               "pair ou inverser. Quelle opération "
                               "te faut-il ?"),
                    }.get(lang,
                          "I can generate verified Python functions for "
                          "operations like add, multiply, maximum, square, "
                          "is_even, or reverse. Which operation do you need?")
                confidence = 0.6

        elif intent.name == "plan":
            goal = str(entities.get("topic", "your goal"))
            if lang == "bg":
                _steps = [
                    "Изясни целта и как ще разбереш, че си готов",
                    "Започни с основите, кратко и редовно",
                    "Всеки ден пробвай на малък пример",
                    "Постепенно добавяй по-трудни неща и поправяй грешките",
                    "Направи малък проект, в който използваш всичко",
                ]
                text = (f"План: {goal}. Стъпка по стъпка:\n"
                        + "\n".join(
                            f"{i}. {step}"
                            for i, step in enumerate(_steps, 1)))
            elif lang == "ro":
                _steps = [
                    "Clarifică scopul și cum știi că ai terminat",
                    "Începe cu bazele, scurt și regulat",
                    "Încearcă zilnic pe un exemplu mic",
                    "Adaugă treptat lucruri mai grele și repară greșelile",
                    "Fă un proiect mic unde folosești tot",
                ]
                text = (f"Plan: {goal}. Pas cu pas:\n"
                        + "\n".join(
                            f"{i}. {step}"
                            for i, step in enumerate(_steps, 1)))
            elif lang == "hu":
                _steps = [
                    "Tisztázd a célt, és hogyan tudod, hogy kész",
                    "Kezdd az alapokkal, röviden és rendszeresen",
                    "Minden nap próbáld ki egy kis példán",
                    "Fokozatosan jöhet a nehezebb, javítsd a hibákat",
                    "Készíts egy kis projektet, ahol mindent használsz",
                ]
                text = (f"Terv: {goal}. Lépésről lépésre:\n"
                        + "\n".join(
                            f"{i}. {step}"
                            for i, step in enumerate(_steps, 1)))
            elif lang == "uk":
                _steps = [
                    "Уточни мету і як зрозумієш, що готово",
                    "Почни з самих основ, коротко і регулярно",
                    "Щодня пробуй на маленькому прикладі",
                    "Поступово додавай складніше і виправляй помилки",
                    "Зроби маленький проєкт, де все це застосуєш",
                ]
                text = (f"План: {goal}. Крок за кроком:\n"
                        + "\n".join(
                            f"{i}. {step}"
                            for i, step in enumerate(_steps, 1)))
            elif lang in {"sk", "cs"}:
                _steps = [
                    "Ujasni si cieľ a ako spoznáš, že si hotový",
                    "Začni úplnými základmi, krátko a pravidelne",
                    "Každý deň si to vyskúšaj v praxi na malom príklade",
                    "Postupne pridávaj ťažšie veci a opravuj chyby",
                    "Urob malý projekt, kde to všetko použiješ",
                ] if lang == "sk" else [
                    "Ujasni si cíl a jak poznáš, že jsi hotový",
                    "Začni úplnými základy, krátce a pravidelně",
                    "Každý den si to vyzkoušej v praxi",
                    "Postupně přidávej těžší věci",
                    "Udělej malý projekt, kde to použiješ",
                ]
                _head = (f"Plán: {goal}. Krok za krokom, "
                         "každý krok odomkne ďalší:"
                         if lang == "sk" else
                         f"Plán: {goal}. Krok za krokem:")
                text = _head + "\n" + "\n".join(
                    f"{i}. {step}" for i, step in enumerate(_steps, 1))
                if "programov" in normalize(goal):
                    text += ("\nPri programovaní začni Pythonom: "
                             "premenné, podmienky, cykly, funkcie, "
                             "potom vlastný malý program."
                             if lang == "sk" else
                             "\nZačni Pythonem: proměnné, podmínky, "
                             "cykly, funkce.")
            else:
                plan = self.planner.decompose(goal)
                intro, template_ids = self._pick_template(
                    "plan", "plan", {"topic": goal}, language=lang)
                text = (intro + "\n" if intro else "") + plan.describe()
            confidence = 0.8

        elif intent.name == "predict":
            numbers = [float(n) for n in entities.get("numbers", [])]
            if len(numbers) >= 2:
                pred = self.predictor.predict_next_number(numbers)
                text = (f"Prediction (not a fact): {pred.statement}. "
                        f"Basis: {pred.basis}. Confidence {pred.probability:.0%}.")
                confidence = pred.probability
            else:
                text = ("Give me a sequence of numbers, for example "
                        "'predict 2, 4, 8, 16', and I will look for the pattern.")
                confidence = 0.5

        elif intent.name == "compare":
            def _clean_cmp(term: str) -> str:
                t = normalize(str(term))
                t = re.sub(r"^(?:a|an|the) +", "", t)
                t = re.sub(r" +(?:in python|v pythone|in pythone)$",
                           "", t)
                return translate_concept(t)
            subject = _clean_cmp(entities["subject"])
            object_ = _clean_cmp(entities["object"])
            left = {f.describe() for f in self.kb.describe_concept(subject)}
            right = {f.describe() for f in self.kb.describe_concept(object_)}
            shared = sorted(set(self.kb.ancestors(subject)) &
                            set(self.kb.ancestors(object_)))
            if left or right:
                def _cmp_name(term: str) -> str:
                    if bulgarian:
                        name = bg_name(term)
                        return name[:1].upper() + name[1:]
                    if romanian:
                        name = ro_name(term)
                        return name[:1].upper() + name[1:]
                    if hungarian:
                        return hu_name(term).capitalize()
                    if ukrainian:
                        return uk_name(term).capitalize()
                    if russian:
                        return ru_name(term).capitalize()
                    if dutch:
                        return nl_name(term).capitalize()
                    if polish:
                        return pl_name(term).capitalize()
                    if italian:
                        return it_name(term).capitalize()
                    if slovak:
                        return sk_name(term).capitalize()
                    if french:
                        return fr_name(term).capitalize()
                    if spanish:
                        return es_name(term).capitalize()
                    return term.capitalize()
                _none = ("няма запазени факти" if bulgarian
                         else "fără fapte salvate" if romanian
                         else "nincs tárolt tény" if hungarian
                         else "немає збережених фактів" if ukrainian
                         else "нет сохранённых фактов" if russian
                         else "no stored facts")
                text = (f"{_cmp_name(subject)}: {'; '.join(sorted(left)) or _none}. "
                        f"{_cmp_name(object_)}: {'; '.join(sorted(right)) or _none}.")
                if shared:
                    text += ((" Общи категории: " if bulgarian else
                              " Categorii comune: " if romanian else
                              " Közös kategóriák: " if hungarian else
                              " Спільні категорії: " if ukrainian else
                              " Общие категории: " if russian else
                              " Gedeelde categorieën: " if dutch else
                              " Wspólne kategorie: " if polish else
                              " Categorie condivise: " if italian else
                              " Spoločné kategórie: " if slovak else
                              " Catégories partagées : " if french else
                              " Categorías compartidas: " if spanish else
                              " Shared categories: ") +
                             ", ".join(s.replace("_", " ") for s in shared) + ".")
                confidence = 0.8
            else:
                text = self._honest_unknown(f"{subject} and {object_}", lang)
                confidence = 0.35

        elif intent.name == "memory_query":
            stored = self.memory.all_long_term()
            if stored:
                items = "; ".join(f"{k}: {v}" for k, v in list(stored.items())[:10])
                text = (f"В дългосрочната ми памет: {items}."
                        if bulgarian
                        else f"În memoria mea pe termen lung: {items}."
                        if romanian
                        else f"A hosszú távú memóriámban: {items}."
                        if hungarian
                        else f"У моїй довготривалій пам'яті: {items}."
                        if ukrainian
                        else f"В моей долговременной памяти: {items}."
                        if russian
                        else f"In mijn langetermijngeheugen heb ik: {items}."
                        if dutch
                        else f"W pamięci długoterminowej mam: {items}."
                        if polish
                        else f"Nella memoria a lungo termine ho: {items}."
                        if italian
                        else f"V dlhodobej pamäti mám: {items}." if slovak
                        else f"Dans ma mémoire à long terme, j'ai : {items}."
                        if french
                        else f"En mi memoria a largo plazo tengo: {items}."
                        if spanish
                        else f"In long-term memory I have: {items}.")
            else:
                text = ("Дългосрочната ми памет е все още "
                        "празна. Научи ме на факт и ще го запазя "
                        "заедно с източника му."
                        if bulgarian else
                        "Memoria mea pe termen lung este încă "
                        "goală. Învață-mă un fapt și îl salvez "
                        "împreună cu sursa lui."
                        if romanian else
                        "A hosszú távú memóriám még üres. "
                        "Taníts meg egy tényre, és elmentem a "
                        "forrásával együtt."
                        if hungarian else
                        "Моя довготривала пам'ять поки порожня. "
                        "Навчи мене факту, і я збережу його разом "
                        "з джерелом."
                        if ukrainian else
                        "Моя долговременная память пока пуста. "
                        "Научи меня факту, и я сохраню его вместе "
                        "с источником."
                        if russian else
                        "Mijn langetermijngeheugen is voorlopig "
                        "leeg. Leer me een feit en ik bewaar het "
                        "met de bron erbij."
                        if dutch else
                        "Moja pamięć długoterminowa jest na razie "
                        "pusta. Naucz mnie faktu, a zachowam go wraz "
                        "ze źródłem."
                        if polish else
                        "La mia memoria a lungo termine è vuota per "
                        "ora. Insegnami un fatto e lo conserverò con "
                        "la sua fonte."
                        if italian else
                        "Ma mémoire à long terme est vide pour "
                        "l'instant. Enseigne-moi un fait et je le "
                        "garderai avec sa source."
                        if french else
                        "Mi memoria a largo plazo está vacía por ahora. "
                        "Enséñame un hecho y lo guardaré con su fuente."
                        if spanish else
                        "Moja dlhodobá pamäť je zatiaľ prázdna. Nauč ma "
                        "fakt a uložím si ho aj so zdrojom." if slovak else
                        "My long-term memory is empty so far. Teach me a "
                        "fact and I will store it with its provenance.")
            confidence = 0.9

        elif intent.name == "smalltalk":
            # Conversational guard answer: same language, human,
            # never an entity template. Joke requests get a real
            # (short) joke; sadness gets empathy, not a definition.
            lowered_msg = normalize(intent.corrected_text)
            if lang in {"sr", "hr"} and any(
                    w in lowered_msg for w in
                    ("sta radis", "sto radis", "kako si")):
                text = ("Dobro sam, hvala što pitaš! Ćao, tu sam i "
                        "radim na eksplicitnim algoritmima. "
                        "Kako si ti, šta radimo danas?")
                confidence = 0.9
                lowered_msg = ""  # skip generic smalltalk below
            _last_text = str(self._context.get("last_text") or "")
            _bare = lowered_msg.strip(" .!?")
            # Run 10: follow-ups after smalltalk and feeling states
            # get a conversational answer in the same language.
            if text:
                pass  # Serbian/Croatian smalltalk answered above
            elif _bare in {"a ty", "and you", "a vy"}:
                text = {
                    "sk": ("Mám sa dobre, ďakujem! Bežím na "
                           "explicitných algoritmoch a učím sa "
                           "rozumieť ti lepšie. A ty sa máš ako?"),
                    "cs": "Mám se dobře, děkuji! A ty?",
                }.get(lang,
                      "I'm doing well, thanks! Running on explicit "
                      "algorithms and learning to understand you "
                      "better. How about you?")
            elif _bare in {"preco", "why", "proc", "warum"}:
                if any(w in _last_text for w in
                       ("unaven", "tired", "sleep", "spat")):
                    text = {
                        "sk": ("Únava väčšinou znamená, že telo aj "
                               "hlava potrebujú oddych — málo "
                               "spánku, dlhý deň alebo veľa "
                               "rozmýšľania. Skús si na chvíľu "
                               "ľahnúť alebo sa napiť vody. "
                               "Koľko si spal?"),
                        "cs": ("Únava většinou znamená, že tělo i "
                               "hlava potřebují odpočinek. Zkus si "
                               "chvíli lehnout. Kolik jsi spal?"),
                    }.get(lang,
                          "Tiredness usually means your body and "
                          "mind need rest — little sleep, a long "
                          "day, or a lot of thinking. Try lying "
                          "down for a bit. How much did you sleep?")
                elif any(w in _last_text for w in
                         ("sad", "smut", "zly den", "bad day")):
                    text = {
                        "sk": ("Niekedy sa to nazbiera — únava, "
                               "stres, jedna zlá správa. Nemusíš "
                               "vedieť presný dôvod. Chceš mi "
                               "povedať, čo sa dnes stalo?"),
                    }.get(lang,
                          "Sometimes it just piles up — tiredness, "
                          "stress, one bad message. You do not need "
                          "an exact reason. Want to tell me what "
                          "happened today?")
                else:
                    text = {
                        "sk": ("Dobrá otázka. Povedz mi trochu "
                               "viac, čo presne myslíš, a "
                               "rozoberieme to spolu."),
                    }.get(lang,
                          "Good question — tell me a bit more about "
                          "what you mean and we will work it out "
                          "together.")
            elif _bare in {"co mam robit", "what should i do",
                           "co dalej", "what next", "a potom",
                           "and then"}:
                if any(w in _last_text for w in
                       ("unaven", "tired", "sad", "smut")):
                    text = {
                        "sk": ("Najprv oddych: napi sa vody, ľahni "
                               "si na 20 minút alebo choď na krátku "
                               "prechádzku. Potom si vyber jednu "
                               "malú vec, nie všetko naraz. Chceš, "
                               "aby som ťa niečím rozptýlila?"),
                    }.get(lang,
                          "Rest first: drink some water, lie down "
                          "for 20 minutes or take a short walk. "
                          "Then pick one small thing, not everything "
                          "at once.")
                else:
                    text = {
                        "sk": ("Môžeme spolu niečo vymyslieť: "
                               "naučím ťa niečo nové, poviem vtip, "
                               "pomôžem s úlohami alebo naplánujeme "
                               "deň. Čo ťa láka najviac?"),
                    }.get(lang,
                          "We can figure something out: I can teach "
                          "you something new, tell a joke, help with "
                          "homework, or plan your day. What sounds "
                          "best?")
            elif any(w in lowered_msg for w in
                     ("happy", "stastny", "stastna", "great day",
                      "dobry den mal", "super den")) and \
                    "how" not in lowered_msg:
                text = {
                    "sk": ("To rád počujem! Šťastný deň si treba "
                           "užiť. Čo ťa tak potešilo?"),
                    "cs": ("To rád slyším! Co tě tak potěšilo?"),
                }.get(lang,
                      "Glad to hear you are happy! What made your "
                      "day so good?")
            elif any(w in lowered_msg for w in
                     ("hladny", "hladna", "hungry", "co si mam dat",
                      "co mam jest")):
                text = {
                    "sk": ("Keď si hladný, daj si niečo jednoduché "
                           "a sýte: chlieb so syrom alebo vajíčkom, "
                           "ovocie s jogurtom, cestoviny alebo "
                           "polievku. Čo máš doma v chladničke?"),
                    "cs": ("Když máš hlad, dej si něco jednoduchého: "
                           "chléb se sýrem, ovoce s jogurtem nebo "
                           "polévku."),
                }.get(lang,
                      "If you are hungry, go for something simple "
                      "and filling: bread with cheese or egg, fruit "
                      "with yogurt, pasta, or soup. What do you "
                      "have at home?")
            elif any(w in lowered_msg for w in
                     ("nudim", "bored", "nuda")):
                text = {
                    "sk": ("Nuda je signál, že hlava chce niečo "
                           "nové. Môžem ti povedať vtip, naučiť ťa "
                           "niečo zaujímavé, zahrať si slovnú hru "
                           "alebo vymyslieť mini projekt. Čo "
                           "vyberieš?"),
                    "cs": ("Nuda je signál, že hlava chce něco "
                           "nového. Můžu ti říct vtip nebo tě něco "
                           "naučit."),
                }.get(lang,
                      "Boredom means your brain wants something "
                      "new. I can tell a joke, teach you something "
                      "interesting, play a word game, or invent a "
                      "mini project. What sounds fun?")
            elif any(w in lowered_msg for w in
                     ("zly den", "bad day", "terrible day",
                      "awful day", "strasny den", "hrozny den")):
                text = {
                    "sk": ("Mrzí ma to, zlý deň vie poriadne "
                           "vyčerpať. Chceš sa o tom porozprávať, "
                           "alebo ťa mám radšej niečím rozptýliť?"),
                    "cs": ("To mě mrzí, špatný den umí vyčerpat. "
                           "Chceš si o tom promluvit?"),
                }.get(lang,
                      "I'm sorry — a bad day can really drain you. "
                      "Want to talk about it, or shall I distract "
                      "you with something?")
            elif "neviem ci" in lowered_msg or \
                    "neviem sa rozhodnut" in lowered_msg:
                text = {
                    "sk": ("Rozhodovanie je ťažké, keď obe "
                           "možnosti niečo dávajú aj berú. Ak ide "
                           "o ísť von: čerstvý vzduch a pohyb "
                           "väčšinou pomôžu, aj keď sa ti nechce. "
                           "Čo ťa drží doma?"),
                }.get(lang,
                      "Deciding is hard when both options give and "
                      "take something. Tell me both sides and we "
                      "will weigh them together.")
            elif "robime" in lowered_msg or \
                    "what shall we do" in lowered_msg or \
                    "what should we do" in lowered_msg:
                text = {
                    "sk": ("Dnes večer môžeme: pozrieť film, "
                           "zahrať hru, niečo spolu naprogramovať "
                           "alebo len tak pokecať. Ja som za hru "
                           "alebo film — čo vyberieš ty?"),
                }.get(lang,
                      "Tonight we could watch a film, play a game, "
                      "build something together, or just chat. "
                      "What are you in the mood for?")
            elif "weather" in lowered_msg or "pocasie" in lowered_msg \
                    or "погода" in lowered_msg or "погоду" in lowered_msg \
                    or "времето" in lowered_msg:
                text = {
                    "bg": ("Все още не мога да следя времето "
                           "на живо — нямам интернет и сензори. "
                           "Но мога да обясня защо вали дъжд или "
                           "как се образуват облаците."),
                    "uk": ("Я поки не можу стежити за погодою "
                           "наживо — у мене немає інтернету і "
                           "датчиків. Але я можу пояснити, чому "
                           "йде дощ або як утворюються хмари."),
                    "ru": ("Я пока не могу следить за погодой вживую — "
                           "у меня нет интернета и датчиков. Но я "
                           "могу объяснить, почему идёт дождь или "
                           "как образуются облака."),
                    "sk": ("Živé počasie zatiaľ neviem sledovať — "
                           "nemám prístup k internetu ani senzorom. "
                           "Viem ti ale vysvetliť, prečo prší alebo "
                           "ako vznikajú oblaky."),
                }.get(lang,
                      "I cannot check live weather yet — I have no "
                      "internet or sensors. I can explain why it "
                      "rains or how clouds form, though.")
            elif any(w in lowered_msg for w in
                     ("love you", "mam ta rad", "mam ta rada",
                      "lubim ta", "milujem ta", "люблю тебя",
                      "люблю тебе", "обичам те")):
                text = {
                    "bg": ("Това е мило, благодаря! Аз съм "
                           "програма, затова не чувствам любов "
                           "като човек, но много се радвам, че "
                           "прекарваш време с мен и ме развиваш."),
                    "uk": ("Це мило, дякую! Я програма, тому не "
                           "відчуваю любов як людина, але мені "
                           "дуже приємно, що ти проводиш зі мною "
                           "час і розвиваєш мене."),
                    "ru": ("Это мило, спасибо! Я программа, поэтому "
                           "не чувствую любовь как человек, но мне "
                           "очень приятно, что ты проводишь со мной "
                           "время и развиваешь меня."),
                    "sk": ("To je milé, ďakujem! Som program, takže "
                           "lásku necítim ako človek, ale veľmi si "
                           "vážim, že so mnou tráviš čas a buduješ ma."),
                }.get(lang,
                      "That's sweet, thank you! I'm a program, so I "
                      "don't feel love like a person, but I really "
                      "appreciate you spending time with me.")
            elif any(w in lowered_msg for w in
                     ("stupid", "dumb", "useless", "hlupa", "hlupy",
                      "blba", "blby", "глупая", "глупый", "дура",
                      "дурак", "дурна", "дурний", "дурепа")):
                text = {
                    "uk": ("Ай. Я ще вчуся і знаю, що іноді "
                           "відповідаю погано, — скажи, що я "
                           "зробила не так, і я спробую це "
                           "виправити."),
                    "ru": ("Ай. Я ещё учусь и знаю, что иногда "
                           "отвечаю плохо, — скажи, что я сделала "
                           "не так, и я постараюсь это исправить."),
                    "sk": ("Au. Ešte sa učím a viem, že niekedy "
                           "odpovedám zle — povedz mi, čo som "
                           "pokazila, a skúsim to opraviť."),
                }.get(lang,
                      "Ouch. I'm still learning and I know I "
                      "sometimes answer badly — tell me what I got "
                      "wrong and I'll try to fix it.")
            elif lowered_msg.strip(" .!?") in {
                    "sorry", "prepac", "prepacte", "извини",
                    "прости", "вибач", "пробач", "извинявай", "съжалявам"} or \
                    "je mi luto" in lowered_msg \
                    or "мне жаль" in lowered_msg \
                    or "мені шкода" in lowered_msg:
                text = {
                    "bg": "Всичко е наред, няма нищо. Какво правим сега?",
                    "uk": "Все гаразд, нічого страшного. Що робимо далі?",
                    "ru": "Всё в порядке, ничего страшного. Что делаем дальше?",
                    "sk": "V pohode, nič sa nestalo. Čo ideme robiť ďalej?",
                }.get(lang, "No worries at all. What shall we do next?")
            elif "how old are you" in lowered_msg or \
                    "kolko mas rokov" in lowered_msg or \
                    "сколько тебе лет" in lowered_msg or \
                    "скільки тобі років" in lowered_msg or \
                    "на колко години си" in lowered_msg:
                text = {
                    "bg": ("Нямам възраст като човек — аз съм "
                           "LIA 2.0, система, която Андрей "
                           "създава в момента. Всеки ден ставам "
                           "малко по-умна."),
                    "uk": ("У мене немає віку як у людини — я "
                           "LIA 2.0, система, яку Андрій зараз "
                           "створює. Щодня я стаю трохи розумнішою."),
                    "ru": ("У меня нет возраста как у человека — я "
                           "LIA 2.0, система, которую Андрей сейчас "
                           "создаёт. Каждый день я становлюсь "
                           "немного умнее."),
                    "sk": ("Nemám vek ako človek — som LIA 2.0, "
                           "systém, ktorý Andrej práve buduje. "
                           "Každý deň som o niečo múdrejšia."),
                }.get(lang,
                      "I don't have an age like a person — I'm LIA "
                      "2.0, a system Andrej is building right now, "
                      "getting a bit smarter every day.")
            elif any(w in lowered_msg for w in
                     ("alive", "feelings", "pocity", "живая",
                      "чувства", "жива", "почуття", "жива ли си")):
                text = {
                    "bg": ("Не съм жива и нямам чувства като "
                           "човек — работя с явни алгоритми. Но "
                           "мога да разбирам какво пишеш и да "
                           "реагирам на това как се чувстваш ти."),
                    "uk": ("Я не жива і у мене немає почуттів як "
                           "у людини — я працюю на явних "
                           "алгоритмах. Але я можу розуміти, що "
                           "ти пишеш, і реагувати на те, як "
                           "почуваєшся ти."),
                    "ru": ("Я не живая и у меня нет чувств как у "
                           "человека — я работаю на явных "
                           "алгоритмах. Но я могу понимать, что ты "
                           "пишешь, и реагировать на то, как "
                           "чувствуешь себя ты."),
                    "sk": ("Nie som živá a nemám pocity ako človek — "
                           "bežím na explicitných algoritmoch. Viem "
                           "ale rozumieť tomu, čo píšeš, a reagovať "
                           "na to, ako sa cítiš ty."),
                }.get(lang,
                      "I'm not alive and I don't have feelings like "
                      "a person — I run on explicit algorithms. But "
                      "I can understand what you write and respond "
                      "to how you feel.")
            elif "interesting" in lowered_msg or \
                    "zaujimave" in lowered_msg or \
                    "интересн" in lowered_msg or \
                    "цікаве" in lowered_msg or \
                    "интересно" in lowered_msg:
                _facts = {
                    "sk": [
                        "Tučniaky sú vtáky, ktoré nelietajú, ale "
                        "plávajú rýchlejšie, než väčšina ľudí beží.",
                        "Svetlo zo Slnka k nám letí asi 8 minút, "
                        "takže Slnko vždy vidíme v minulosti.",
                        "Med nikdy nepokazí — archeológovia našli "
                        "v hrobkách jedlý med starý tisíce rokov.",
                        "Chobotnica má tri srdcia a modrú krv.",
                    ],
                    "ru": [
                        "Пингвины — птицы, которые не летают, но "
                        "плавают быстрее, чем бежит большинство людей.",
                        "Свет от Солнца идёт к нам около 8 минут, "
                        "поэтому мы всегда видим Солнце в прошлом.",
                        "Мёд никогда не портится — археологи находили "
                        "в гробницах съедобный мёд возрастом в "
                        "тысячи лет.",
                        "У осьминога три сердца и голубая кровь.",
                    ],
                    "bg": [
                        "Пингвините са птици, които не летят, но "
                        "плуват по-бързо, отколкото повечето хора "
                        "тичат.",
                        "Светлината от Слънцето пътува до нас "
                        "около 8 минути, затова винаги виждаме "
                        "Слънцето в миналото.",
                        "Медът никога не се разваля — археолози "
                        "са намирали ядлив мед в гробници на "
                        "хиляди години.",
                        "Октоподът има три сърца и синя кръв.",
                    ],
                    "uk": [
                        "Пінгвіни — пташки, які не літають, але "
                        "плавають швидше, ніж біжить більшість людей.",
                        "Світло від Сонця йде до нас близько 8 хвилин, "
                        "тому ми завжди бачимо Сонце в минулому.",
                        "Мед ніколи не псується — археологи знаходили "
                        "в гробницях їстівний мед віком у тисячі років.",
                        "У восьминога три серця і блакитна кров.",
                    ],
                    "en": [
                        "Penguins are birds that cannot fly, but "
                        "they swim faster than most people run.",
                        "Sunlight takes about 8 minutes to reach "
                        "us, so we always see the Sun in the past.",
                        "Honey never spoils — archaeologists found "
                        "edible honey in tombs thousands of years old.",
                        "An octopus has three hearts and blue blood.",
                    ],
                }
                _pool = _facts.get(lang, _facts["en"])
                _idx = len(self._recent_template_ids) % len(_pool)
                self._recent_template_ids.append(f"fact-{_idx}")
                text = _pool[_idx]
            elif any(w in lowered_msg for w in
                     ("what should i do", "what should we",
                      "i do not know what to do", "idk what to do",
                      "do not know what to do",
                      "neviem co mam robit", "neviem co robit",
                      "neviem co so sebou", "что нам сделать",
                      "что мне делать", "что нам делать",
                      "що нам зробити", "що мені робити",
                      "що робимо", "какво да правим",
                      "какво да направим", "какво правим")):
                text = {
                    "bg": ("Можем да измислим нещо заедно: ще "
                           "те науча на нещо ново, ще разкажа "
                           "виц, ще помогна да планираме деня, "
                           "или ми кажи какво те вълнува сега."),
                    "uk": ("Ми можемо придумати щось разом: я "
                           "навчу тебе чогось нового, розповім "
                           "жарт, допоможу спланувати день, або "
                           "розкажи, що тебе зараз хвилює."),
                    "ru": ("Мы можем придумать что-нибудь вместе: "
                           "я научу тебя чему-то новому, расскажу "
                           "анекдот, помогу спланировать день, или "
                           "расскажи, что тебя сейчас волнует."),
                    "sk": ("Môžeme spolu niečo vymyslieť: naučím ťa "
                           "niečo nové, poviem ti vtip, pomôžem ti "
                           "naplánovať deň, alebo mi povedz, čo ťa "
                           "práve trápi či zaujíma."),
                }.get(lang,
                      "We can figure something out together: I can "
                      "teach you something new, tell a joke, help "
                      "plan your day, or tell me what's on your mind.")
            elif "joke" in lowered_msg or "vtip" in lowered_msg \
                    or "grap" in lowered_msg \
                    or "анекдот" in lowered_msg \
                    or "шутку" in lowered_msg \
                    or "жарт" in lowered_msg \
                    or "виц" in lowered_msg:
                text = {
                    "bg": ("Защо програмистите бъркат Хелоуин "
                           "и Коледа? Защото OCT 31 = DEC 25."),
                    "uk": ("Чому програмісти плутають Гелловін і "
                           "Різдво? Тому що OCT 31 = DEC 25."),
                    "ru": ("Почему программисты путают Хэллоуин и "
                           "Рождество? Потому что OCT 31 = DEC 25."),
                    "sk": ("Prečo programátori zamieňajú Halloween "
                           "a Vianoce? Lebo OCT 31 = DEC 25."),
                    "cs": ("Proč programátoři zaměňují Halloween "
                           "a Vánoce? Protože OCT 31 = DEC 25."),
                    "nl": ("Waarom verwarren programmeurs Halloween "
                           "en Kerstmis? Omdat OCT 31 = DEC 25."),
                }.get(lang,
                      "Why do programmers confuse Halloween and "
                      "Christmas? Because OCT 31 = DEC 25.")
            elif any(w in lowered_msg for w in
                     ("sad", "smutny", "smutna", "smutno", "bored",
                      "lonely", "tired", "angry", "unaveny",
                      "unavena", "verdrietig",
                      "eenzaam", "грустно", "скучно", "одиноко",
                      "устал", "устала", "сумно", "нудно",
                      "самотньо", "втомився", "втомилася",
                      "тъжен", "тъжна", "уморен", "уморена",
                      "самотен", "самотна")):
                text = {
                    "bg": ("Съжалявам да го чуя. Искаш ли да "
                           "говорим за това, или да те разсея с "
                           "нещо?"),
                    "uk": ("Мені шкода це чути. Хочеш поговорити "
                           "про це, або мені тебе чимось "
                           "відволікти?"),
                    "ru": ("Мне жаль это слышать. Хочешь поговорить "
                           "об этом, или мне тебя чем-нибудь "
                           "отвлечь?"),
                    "sk": ("Mrzí ma to. Chceš sa o tom porozprávať, "
                           "alebo ťa mám niečím rozptýliť?"),
                    "cs": ("To mě mrzí. Chceš si o tom promluvit, "
                           "nebo tě mám něčím rozptýlit?"),
                    "pt": ("Lamento ouvir isso. Queres falar sobre "
                           "isso ou preferes uma distração?"),
                    "nl": ("Dat spijt me om te horen. Wil je erover "
                           "praten, of zal ik je afleiden?"),
                }.get(lang,
                      "I'm sorry to hear that. Want to talk about "
                      "it, or shall I distract you with something?")
            elif "not normal" in lowered_msg:
                text = ("Ha, fair — I'm still learning, so I "
                        "sometimes answer oddly. I'm okay though. "
                        "What were you trying to ask me?")
            else:
                text = {
                    "sk": ("Mám sa dobre, ďakujem! Bežím na explicitných "
                           "algoritmoch a práve sa učím rozumieť ti "
                           "lepšie. Ako sa máš ty?"),
                    "cs": ("Ahoj! Mám se dobře, děkuji! "
                           "A jak se máš ty?"),
                    "de": "Hallo! Mir geht es gut, danke! Und dir?",
                    "es": "¡Hola! Estoy bien, ¡gracias! ¿Y tú?",
                    "fr": "Je vais bien, merci ! Et toi ?",
                    "it": "Sto bene, grazie! E tu?",
                    "pl": "U mnie dobrze, dziękuję! A u ciebie?",
                    "pt": "Olá! Estou bem, obrigada! E tu, como estás?",
                    "uk": ("У мене все добре, дякую! Я працюю "
                           "на явних алгоритмах і вчуся розуміти "
                           "тебе все краще. А як у тебе справи?"),
                    "ru": ("У меня всё хорошо, спасибо! Я работаю "
                           "на явных алгоритмах и учусь понимать "
                           "тебя всё лучше. А как у тебя дела?"),
                    "bg": ("Добре съм, благодаря! Работя с явни "
                           "алгоритми и се уча да те разбирам все "
                           "по-добре. Ти как си?"),
                    "ro": ("Sunt bine, mulțumesc! Rulez pe "
                           "algoritmi expliciți și învăț să te "
                           "înțeleg tot mai bine. Tu ce faci?"),
                    "hu": ("Jól vagyok, köszönöm! Explicit "
                           "algoritmusokon futok, és egyre jobban "
                           "tanulok megérteni téged. Te hogy vagy?"),
                    "nl": ("Het gaat goed met me, dank je! Ik draai "
                           "op expliciete algoritmen en leer je "
                           "steeds beter begrijpen. Hoe gaat het "
                           "met jou?"),
                }.get(lang,
                      "I'm doing well, thanks for asking! I'm running "
                      "on explicit algorithms and learning to "
                      "understand you better. How are you?")
            confidence = 0.92

        elif intent.name == "reaction":
            # Polarity-aware rotating reactions (run 10): "cool" in a
            # Slovak session got "that sounds frustrating", and every
            # English reaction got the identical reply. The reply now
            # matches the sentiment and rotates within its pool.
            _r = normalize(intent.corrected_text).strip(" .!?")
            _pos = {"cool", "wow", "nice", "great", "awesome",
                    "amazing", "super", "perfect", "good", "happy",
                    "yay", "genial", "increible", "perfecto",
                    "skvele", "parada", "dobre", "toll", "klasse",
                    "incroyable", "parfait", "fantastico",
                    "incredibile", "perfetto", "swietnie",
                    "fantastycznie", "incrivel", "perfeito", "otimo",
                    "fixe", "legal", "geweldig", "fantastisch",
                    "leuk", "круто", "класс", "отлично", "хорошо",
                    "вау", "здорово", "ура", "супер", "чудово",
                    "клас", "добре", "szuper", "kiraly", "klassz",
                    "страхотно", "чудесно", "браво", "супер",
                    "yeah", "right", "ok", "jupi",
                    "hurra", "stastny"}
            _neg = {"bad", "sad", "terrible", "awful", "hrozne",
                    "strasne", "that sucks", "sucks", "zle", "ugh",
                    "ouch", "au", "skoda", "fuj", "male", "jammer",
                    "helaas", "плохо", "жаль", "погано", "шкода",
                    "smutny", "зле", "ужасно", "тъжен"}
            _surprise = {"no way", "really", "wtf", "huh", "wow"}
            _rt = set(_r.split())
            _pol = ("pos" if _r in _pos or _rt & _pos else
                    "neg" if _r in _neg or _rt & _neg else
                    "surprise" if _r in _surprise else "neu")
            _pools = {
                ("en", "pos"): [
                    "Nice, glad you like it! What next?",
                    "Great — love that energy. Keep going?",
                    "Awesome! Shall we build on that?",
                    "Yay! What shall we do next?"],
                ("en", "neg"): [
                    "Oh no, sorry to hear that. What happened?",
                    "That sounds rough, sorry. Want to talk about it?",
                    "Ugh, that sucks — sorry. How can I help?"],
                ("en", "surprise"): [
                    "Really? Tell me more!",
                    "No way — how did that happen?",
                    "Wait, seriously? Go on."],
                ("en", "neu"): [
                    "Got it. What shall we do next?",
                    "Okay — and then?",
                    "Hmm, tell me more.",
                    "Fair enough. What is on your mind?"],
                ("sk", "pos"): [
                    "Super, to rád počujem! Čo ďalej?",
                    "Paráda, tak pokračujeme? Čo ďalej?",
                    "Presne tak, skvelé. Čo ideme robiť ďalej?",
                    "Jupi, tak to má byť! Čo ďalej?"],
                ("sk", "neg"): [
                    "To ma mrzí. Čo sa stalo?",
                    "To znie zle. Chceš sa o tom porozprávať?",
                    "Hrozné, mrzí ma to. Ako ti môžem pomôcť?"],
                ("sk", "surprise"): [
                    "Naozaj? Povedz mi viac!",
                    "To vážne? Ako sa to stalo?"],
                ("sk", "neu"): [
                    "Rozumiem. Čo ďalej?",
                    "Dobre, a potom?",
                    "Hmm, povedz mi viac.",
                    "Fajn. Čo máš na mysli?"],
                ("cs", "pos"): [
                    "Super, to rád slyším! Co dál?",
                    "Paráda! Pokračujeme?"],
                ("cs", "neg"): [
                    "To mě mrzí. Co se stalo?",
                    "To zní špatně. Chceš si o tom promluvit?"],
                ("cs", "surprise"): ["Opravdu? Řekni mi víc!"],
                ("cs", "neu"): ["Rozumím. Co dál?", "Dobře, a potom?"],
                ("uk", "pos"): ["Саме так, чудово! Що далі?",
                                "Саме так, круто! Що далі?"],
                ("uk", "neg"): ["Мені шкода. Що сталося?",
                                "Це звучить погано. Розкажеш?"],
                ("uk", "surprise"): ["Справді? Розкажи ще!"],
                ("uk", "neu"): ["Саме так. Що робимо далі?",
                                "Зрозуміло. Що далі?"],
                ("ru", "pos"): ["Именно так, отлично! Что дальше?",
                                "Именно, круто! Что дальше?"],
                ("ru", "neg"): ["Мне жаль. Что случилось?",
                                "Это звучит плохо. Расскажешь?"],
                ("ru", "surprise"): ["Правда? Расскажи ещё!"],
                ("ru", "neu"): ["Именно так. Что делаем дальше?",
                                "Понятно. Что дальше?"],
                ("de", "pos"): ["Genau, toll! Was kommt als Nächstes?"],
                ("de", "neg"): ["Das tut mir leid. Was ist passiert?"],
                ("de", "neu"): ["Genau. Was kommt als Nächstes?"],
                ("es", "pos"): ["¡Exacto, genial! ¿Qué sigue?"],
                ("es", "neg"): ["Lo siento. ¿Qué pasó?"],
                ("es", "neu"): ["Exacto. ¿Qué sigue?"],
                ("fr", "pos"): ["Exactement, génial ! Et ensuite ?"],
                ("fr", "neg"): ["Je suis désolée. Que s'est-il passé ?"],
                ("fr", "neu"): ["Exactement. Et ensuite ?"],
                ("it", "pos"): ["Esatto, fantastico! E poi?"],
                ("it", "neg"): ["Mi dispiace. Cosa è successo?"],
                ("it", "neu"): ["Esatto. E poi?"],
                ("pl", "pos"): ["Dokładnie, świetnie! Co dalej?"],
                ("pl", "neg"): ["Przykro mi. Co się stało?"],
                ("pl", "neu"): ["Dokładnie. Co dalej?"],
                ("pt", "pos"): ["Exatamente, ótimo! E a seguir?"],
                ("pt", "neg"): ["Lamento. O que aconteceu?"],
                ("pt", "neu"): ["Exatamente. E a seguir?"],
                ("nl", "pos"): ["Precies, geweldig! Wat doen we nu?"],
                ("nl", "neg"): ["Dat spijt me. Wat is er gebeurd?"],
                ("nl", "neu"): ["Precies. Wat doen we nu?"],
                ("ro", "pos"): ["Exact, super! Ce urmează?",
                                "Genial! Continuăm?"],
                ("ro", "neg"): ["Îmi pare rău. Ce s-a întâmplat?",
                                "Sună rău, îmi pare rău. Povestești?"],
                ("ro", "surprise"): ["Serios? Spune-mi mai mult!"],
                ("ro", "neu"): ["Înțeleg. Ce facem mai departe?",
                                "Bine, și apoi?"],
                ("bg", "pos"): ["Точно така, страхотно! Какво следва?",
                                "Браво! Продължаваме ли?"],
                ("bg", "neg"): ["Съжалявам. Какво се случи?",
                                "Звучи зле, съжалявам. Ще разкажеш ли?"],
                ("bg", "surprise"): ["Наистина? Разкажи още!"],
                ("bg", "neu"): ["Разбирам. Какво правим сега?",
                                "Добре, а после?"],
                ("hu", "pos"): ["Pontosan, szuper! Mi a következő?",
                                "Király! Folytassuk?"],
                ("hu", "neg"): ["Sajnálom. Mi történt?",
                                "Ez rosszul hangzik. Mesélsz róla?"],
                ("hu", "surprise"): ["Tényleg? Mesélj még!"],
                ("hu", "neu"): ["Értem. Mit csináljunk ezután?",
                                "Rendben, és aztán?"],
            }
            _pool = _pools.get((lang, _pol)) or _pools.get(
                (lang, "neu")) or _pools[("en", _pol)]
            self._reaction_idx += 1
            text = _pool[self._reaction_idx % len(_pool)]
            confidence = 0.85

        elif intent.name in {"greeting", "farewell", "thanks", "identity", "capabilities"}:
            if intent.name == "capabilities" and topic == "smart":
                text = {
                    "sk": ("Môžem byť taká múdra, ako mi dovoľujú moje "
                           "znalosti a pravidlá: odpovedám z uložených "
                           "faktov, odvodzujem vzťahy a priznám, keď niečo "
                           "neviem. Skús ma niečím konkrétnym."),
                    "es": ("Puedo ser tan inteligente como me permiten mis "
                           "conocimientos y reglas: respondo desde hechos "
                           "guardados, deduzco relaciones y admito cuando "
                           "no sé algo. Pruébame con algo concreto."),
                    "it": ("Posso essere intelligente quanto me lo "
                           "permettono le mie conoscenze e regole: "
                           "rispondo da fatti salvati, deduco relazioni "
                           "e ammetto quando non so qualcosa. "
                           "Provami con qualcosa di concreto."),
                    "pl": ("Mogę być tak inteligentna, jak pozwalają "
                           "mi moja wiedza i reguły: odpowiadam na "
                           "podstawie zapisanych faktów, wyprowadzam "
                           "relacje krok po kroku i przyznaję, gdy "
                           "czegoś nie wiem. Sprawdź mnie czymś "
                           "konkretnym."),
                    "nl": ("Ik kan zo slim zijn als mijn kennis en "
                           "regels toestaan: ik antwoord uit "
                           "opgeslagen feiten, leid relaties stap "
                           "voor stap af en geef toe als ik iets "
                           "niet weet. Test me met iets concreets."),
                    "pt": ("Posso ser tão inteligente quanto os meus "
                           "conhecimentos e regras permitem: respondo "
                           "a partir de factos guardados, deduzo "
                           "relações passo a passo e admito quando "
                           "não sei. Testa-me com algo concreto."),
                    "uk": ("Я можу бути настільки розумною, "
                           "наскільки дозволяють мої знання і "
                           "правила: я відповідаю зі збережених "
                           "фактів, виводжу відносини крок за "
                           "кроком і визнаю, коли чогось не знаю. "
                           "Перевір мене чимось конкретним."),
                    "ru": ("Я могу быть настолько умной, насколько "
                           "позволяют мои знания и правила: я "
                           "отвечаю из сохранённых фактов, вывожу "
                           "отношения шаг за шагом и признаю, когда "
                           "чего-то не знаю. Проверь меня чем-нибудь "
                           "конкретным."),
                    "bg": ("Мога да бъда толкова умна, колкото "
                           "ми позволяват знанията и правилата "
                           "ми: отговарям от запазени факти, "
                           "извеждам връзки стъпка по стъпка и "
                           "признавам, когато не знам нещо. "
                           "Провери ме с нещо конкретно."),
                    "ro": ("Pot fi atât de deșteaptă cât îmi permit "
                           "cunoștințele și regulile mele: răspund "
                           "din fapte salvate, deduc relații pas cu "
                           "pas și recunosc când nu știu ceva. "
                           "Încearcă-mă cu ceva concret."),
                    "fr": ("Je peux être aussi intelligente que mes "
                           "connaissances et mes règles le permettent : "
                           "je réponds à partir de faits enregistrés, je "
                           "déduis des relations et j'admets quand je ne "
                           "sais pas. Essaie-moi avec quelque chose de "
                           "concret."),
                }.get(lang,
                      "I can be as smart as my stored knowledge and rules "
                      "allow: I answer from stored facts, derive relations "
                      "step by step, and admit when I do not know. Try me "
                      "with something concrete.")
                confidence = 0.9
            elif serbian or croatian:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "to"}, lang)
            elif bulgarian:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "това"}, "bg")
            elif romanian:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "asta"}, "ro")
            elif ukrainian:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "це"}, "uk")
            elif russian:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "это"}, "ru")
            elif dutch:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "dat"}, "nl")
            elif portuguese:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "isso"}, "pt")
            elif polish:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "to"}, "pl")
            elif italian:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "questo"}, "it")
            elif french:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "cela"}, "fr")
            elif spanish:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "eso"}, "es")
            elif german:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "das"}, "de")
            elif czech:
                text, template_ids = self._pick_language_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "tohle"}, "cs")
            elif slovak:
                text, template_ids = self._pick_slovak_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "toto"})
            if not text and not (intent.name == "capabilities"
                                 and topic == "smart"):
                # Same-language template or a plain localized fallback;
                # never a template in a different language.
                text, template_ids = self._pick_template(
                    intent.corrected_text, intent.name,
                    {"topic": topic or "this"}, language=lang)
            if not text:
                fallbacks = {
                    ("sr", "greeting"): "Ćao. Dobro sam, tu sam. Na čemu radimo?",
                    ("sr", "thanks"): "Molim lepo. Kako još mogu da pomognem?",
                    ("sr", "farewell"): "Doviđenja. Vrati se kad god želiš.",
                    ("sr", "identity"): (
                        "Ja sam LIA 2.0, NTOC/PI sistem od eksplicitnih "
                        "algoritama, strukturisanog znanja i pravila "
                        "zaključivanja, a ne prethodno treniran model."),
                    ("sr", "capabilities"): (
                        "Mogu da odgovaram iz sačuvanog znanja, izvodim "
                        "veze, računam (i sa brojevima napisanim rečima), "
                        "prevodim reči, pišem proverene Python funkcije, "
                        "planiram i pamtim činjenice."),
                    ("hr", "greeting"): "Bok. Dobro sam, tu sam. Na čemu radimo?",
                    ("hr", "thanks"): "Molim lijepo. Kako još mogu pomoći?",
                    ("hr", "farewell"): "Doviđenja. Vrati se kad god želiš.",
                    ("hr", "identity"): (
                        "Ja sam LIA 2.0, NTOC/PI sustav eksplicitnih "
                        "algoritama, strukturiranog znanja i pravila "
                        "zaključivanja, a ne prethodno treniran model."),
                    ("hr", "capabilities"): (
                        "Mogu odgovarati iz spremljenog znanja, izvoditi "
                        "veze, računati, prevoditi riječi, pisati "
                        "provjerene Python funkcije, planirati i "
                        "pamtiti činjenice."),
                    ("es", "greeting"): "Hola. ¿En qué trabajamos?",
                    ("es", "thanks"): "De nada. ¿En qué más puedo ayudar?",
                    ("es", "farewell"): "Adiós. Vuelve cuando quieras.",
                    ("es", "identity"): (
                        "Soy LIA 2.0, un sistema NTOC/PI de algoritmos "
                        "explícitos, conocimientos estructurados y reglas "
                        "de razonamiento, no un modelo preentrenado."),
                    ("es", "capabilities"): (
                        "Puedo responder desde conocimientos guardados, "
                        "deducir relaciones, calcular, convertir unidades, "
                        "traducir palabras, escribir funciones de Python "
                        "verificadas, planificar y aprender hechos."),
                    ("it", "greeting"): "Ciao. Su cosa lavoriamo?",
                    ("it", "thanks"): "Prego. Come posso aiutare ancora?",
                    ("it", "farewell"): "Arrivederci. Torna quando vuoi.",
                    ("it", "identity"): (
                        "Sono LIA 2.0, un sistema NTOC/PI di algoritmi "
                        "espliciti, conoscenze strutturate e regole di "
                        "ragionamento, non un modello preaddestrato."),
                    ("it", "capabilities"): (
                        "Posso rispondere da conoscenze salvate, dedurre "
                        "relazioni, calcolare, convertire unità, tradurre "
                        "parole, scrivere funzioni Python verificate, "
                        "pianificare e imparare fatti."),
                    ("fr", "greeting"): "Bonjour. Sur quoi travaillons-nous ?",
                    ("fr", "thanks"): "De rien. Comment puis-je encore aider ?",
                    ("fr", "farewell"): "Au revoir. Reviens quand tu veux.",
                    ("fr", "identity"): (
                        "Je suis LIA 2.0, un système NTOC/PI "
                        "d'algorithmes explicites, de connaissances "
                        "structurées et de règles de raisonnement, pas "
                        "un modèle pré-entraîné."),
                    ("fr", "capabilities"): (
                        "Je peux répondre à partir de connaissances "
                        "enregistrées, déduire des relations, calculer, "
                        "convertir des unités, traduire des mots, écrire "
                        "des fonctions Python vérifiées, planifier et "
                        "apprendre des faits."),
                    ("pl", "greeting"): "Cześć. Nad czym pracujemy?",
                    ("pl", "thanks"): "Proszę bardzo. W czym jeszcze mogę pomóc?",
                    ("pl", "farewell"): "Do widzenia. Wróć, kiedy chcesz.",
                    ("pl", "identity"): (
                        "Jestem LIA 2.0, system NTOC/PI oparty na "
                        "jawnych algorytmach, ustrukturyzowanej wiedzy "
                        "i regułach rozumowania, a nie na wstępnie "
                        "wytrenowanym modelu."),
                    ("pl", "capabilities"): (
                        "Mogę odpowiadać na podstawie zapisanej wiedzy, "
                        "wyprowadzać relacje, obliczać także liczby "
                        "pisane słowami, przeliczać jednostki, tłumaczyć "
                        "polskie słowa, pisać zweryfikowane funkcje "
                        "Pythona, planować i uczyć się faktów."),
                    ("nl", "greeting"): "Hallo. Waar werken we aan?",
                    ("nl", "thanks"): "Graag gedaan. Waar kan ik nog mee helpen?",
                    ("nl", "farewell"): "Tot ziens. Kom gerust terug.",
                    ("nl", "identity"): (
                        "Ik ben LIA 2.0, een NTOC/PI-systeem van "
                        "expliciete algoritmen, gestructureerde "
                        "kennis en redeneerregels, geen vooraf "
                        "getraind model."),
                    ("nl", "capabilities"): (
                        "Ik kan antwoorden uit opgeslagen kennis, "
                        "relaties afleiden, rekenen ook met "
                        "getallen in woorden, eenheden omrekenen, "
                        "woorden vertalen, geverifieerde "
                        "Python-functies schrijven, plannen en "
                        "feiten leren."),
                    ("pt", "greeting"): "Olá. Em que trabalhamos?",
                    ("pt", "thanks"): "De nada. Em que mais posso ajudar?",
                    ("pt", "farewell"): "Adeus. Volta quando quiseres.",
                    ("pt", "identity"): (
                        "Sou a LIA 2.0, um sistema NTOC/PI de algoritmos "
                        "explícitos, conhecimento estruturado e regras "
                        "de raciocínio, não um modelo pré-treinado."),
                    ("pt", "capabilities"): (
                        "Posso responder a partir de conhecimento "
                        "guardado, deduzir relações, calcular também "
                        "com números por extenso, converter unidades, "
                        "traduzir palavras, escrever funções Python "
                        "verificadas, planear e aprender factos."),
                    ("bg", "greeting"): "Здравей. Над какво ще работим?",
                    ("bg", "thanks"): "Моля. С какво още мога да помогна?",
                    ("bg", "farewell"): "Довиждане. Връщай се, когато искаш.",
                    ("bg", "identity"): (
                        "Аз съм LIA 2.0, система NTOC/PI от явни "
                        "алгоритми, структурирани знания и правила "
                        "за разсъждение, а не предварително обучен "
                        "модел."),
                    ("bg", "capabilities"): (
                        "Мога да отговарям от запазени знания, да "
                        "извеждам връзки, да смятам (включително "
                        "числа с думи), да преобразувам единици, "
                        "да превеждам думи, да пиша проверени "
                        "функции на Python, да планирам и да "
                        "запомням факти."),
                    ("ro", "greeting"): "Salut. La ce lucrăm?",
                    ("ro", "thanks"): "Cu plăcere. Cu ce te mai pot ajuta?",
                    ("ro", "farewell"): "La revedere. Revino oricând.",
                    ("ro", "identity"): (
                        "Sunt LIA 2.0, un sistem NTOC/PI din "
                        "algoritmi expliciți, cunoștințe structurate "
                        "și reguli de raționament, nu un model "
                        "preantrenat."),
                    ("ro", "capabilities"): (
                        "Pot răspunde din cunoștințe salvate, deduce "
                        "relații, calcula (și cu numere scrise în "
                        "cuvinte), converti unități, traduce cuvinte, "
                        "scrie funcții Python verificate, planifica "
                        "și învăța fapte."),
                    ("hu", "greeting"): "Szia. Min dolgozzunk?",
                    ("hu", "thanks"): "Szívesen. Miben segíthetek még?",
                    ("hu", "farewell"): "Viszontlátásra. Gyere vissza bármikor.",
                    ("hu", "identity"): (
                        "LIA 2.0 vagyok, explicit algoritmusokra, "
                        "strukturált tudásra és érvelési szabályokra "
                        "épülő NTOC/PI rendszer, nem előre betanított "
                        "modell."),
                    ("hu", "capabilities"): (
                        "Tudok tárolt tudásból válaszolni, "
                        "kapcsolatokat levezetni, számolni (szavakkal "
                        "írt számokkal is), mértékegységeket váltani, "
                        "szavakat fordítani, ellenőrzött Python-"
                        "függvényeket és programokat írni, tervezni "
                        "és tényeket megtanulni."),
                    ("uk", "greeting"): "Привіт. Над чим будемо працювати?",
                    ("uk", "thanks"): "Будь ласка. Чим ще можу допомогти?",
                    ("uk", "farewell"): "До побачення. Повертайся, коли захочеш.",
                    ("uk", "identity"): (
                        "Я LIA 2.0, система NTOC/PI на явних "
                        "алгоритмах, структурованих знаннях і "
                        "правилах міркування, а не попередньо "
                        "навчена модель."),
                    ("uk", "capabilities"): (
                        "Я можу відповідати зі збережених знань, "
                        "виводити відносини, рахувати (в тому "
                        "числі числа словами), перетворювати "
                        "одиниці, перекладати слова, писати "
                        "перевірені функції Python, планувати і "
                        "запам'ятовувати факти."),
                    ("ru", "greeting"): "Привет. Над чем будем работать?",
                    ("ru", "thanks"): "Пожалуйста. Чем ещё могу помочь?",
                    ("ru", "farewell"): "До свидания. Возвращайся, когда захочешь.",
                    ("ru", "identity"): (
                        "Я LIA 2.0, система NTOC/PI на явных "
                        "алгоритмах, структурированных знаниях и "
                        "правилах рассуждения, а не предобученная "
                        "модель."),
                    ("ru", "capabilities"): (
                        "Я могу отвечать из сохранённых знаний, "
                        "выводить отношения, считать (в том числе "
                        "числа прописью), преобразовывать единицы, "
                        "переводить слова, писать проверенные "
                        "функции Python, планировать и запоминать "
                        "факты."),
                    ("sk", "greeting"): "Ahoj. Na čom budeme pracovať?",
                    ("sk", "farewell"): "Maj sa pekne! Ozvi sa, kedykoľvek budeš chcieť.",
                    ("sk", "thanks"): "Rado sa stalo. Som rada, že to pomohlo.",
                    ("sk", "identity"): (
                        "Som LIA 2.0, systém NTOC/PI postavený z "
                        "explicitných algoritmov, štruktúrovaných "
                        "znalostí a pravidiel pre uvažovanie, nie z "
                        "predtrénovaného modelu."),
                    ("sk", "capabilities"): (
                        "Viem odpovedať z uložených znalostí, "
                        "odvodzovať vzťahy, počítať aj so slovnými "
                        "číslami, premeniť jednotky, prekladať slová, "
                        "písať overené Python funkcie, plánovať a "
                        "učiť sa fakty, ktoré ma naučíš."),
                    ("cs", "greeting"): "Ahoj. Na čem budeme pracovat?",
                    ("cs", "farewell"): "Měj se hezky! Ozvi se kdykoli.",
                    ("cs", "thanks"): "Rádo se stalo. Jsem ráda, že to pomohlo.",
                    ("cs", "identity"): (
                        "Jsem LIA 2.0, systém NTOC/PI z explicitních "
                        "algoritmů a strukturovaných znalostí."),
                    ("cs", "capabilities"): (
                        "Umím odpovídat z uložených znalostí, "
                        "odvozovat vztahy, počítat, převádět jednotky, "
                        "psát ověřené Python funkce a učit se fakta."),
                    ("de", "greeting"): "Hallo. Woran arbeiten wir?",
                    ("de", "farewell"): "Mach's gut! Komm gern wieder.",
                    ("de", "thanks"): "Gern geschehen. Was kommt als Nächstes?",
                    ("de", "identity"): (
                        "Ich bin LIA 2.0, ein NTOC/PI-System aus "
                        "expliziten Algorithmen und strukturiertem "
                        "Wissen."),
                    ("de", "capabilities"): (
                        "Ich kann aus gespeichertem Wissen antworten, "
                        "Relationen ableiten, rechnen, Einheiten "
                        "umrechnen, Python-Funktionen schreiben und "
                        "Fakten lernen."),
                }
                fallbacks.update({
                    ("en", "greeting"): "Hello. What shall we work on?",
                    ("en", "thanks"): "You're welcome. What next?",
                    ("en", "farewell"): "Goodbye. Come back any time.",
                    ("en", "identity"): (
                        "I'm LIA 2.0, an NTOC/PI system of explicit "
                        "algorithms, structured knowledge and reasoning "
                        "rules — not a pretrained model."),
                    ("en", "capabilities"): (
                        "I can answer from stored knowledge, derive "
                        "relations step by step, calculate (also with "
                        "number words), convert units, translate "
                        "words, write verified Python functions, "
                        "plan, and learn facts you teach me."),
                })
                text = fallbacks.get(
                    (lang, intent.name),
                    "Hello. What shall we work on?")
            confidence = 0.9

        else:  # statement and anything unrecognized
            _single = intent.corrected_text.strip().strip("?!.")
            _words_in = [w for w in normalize(
                intent.corrected_text).replace("?", " ").split()
                if w.isalpha()]
            _known = [w for w in _words_in
                      if w in self.language.vocabulary
                      or w in {"the", "a", "an", "is", "are", "i",
                               "you", "me", "my", "to", "of", "in",
                               "on", "it", "that", "this", "what",
                               "how", "why", "je", "sa", "si", "a",
                               "v", "na", "to", "co", "ako", "mi"}]
            # Gibberish (no known word at all) stays honest-unknown;
            # it must never get a fake opinion template.
            _gibberish = bool(_words_in) and not _known
            if _single.isdigit():
                text = {
                    "sk": (f"{_single} — pekné číslo. Čo s ním "
                           "máme urobiť: počítať, alebo je to "
                           "odpoveď na niečo?"),
                }.get(lang,
                      f"{_single} — a fine number. What shall we "
                      "do with it: calculate, or is it an answer "
                      "to something?")
                confidence = 0.6
            elif _gibberish:
                text = self._honest_unknown(
                    _words_in[0] if _words_in else topic, lang)
                if lang == "en":
                    clarify_input = True
                    text = "I do not know enough to decode that. Is it a typo, an abbreviation or a name?"
                confidence = 0.3
            elif not _words_in:
                text = {
                    "sk": ("Počúvam ťa. O čom sa budeme rozprávať?"),
                    "cs": ("Poslouchám tě. O čem se budeme bavit?"),
                    "hu": ("Figyelek. Miről beszélgessünk?"),
                    "ro": ("Te ascult. Despre ce vorbim?"),
                    "bg": ("Слушам те. За какво ще говорим?"),
                    "uk": ("Слухаю тебе. Про що поговоримо?"),
                    "ru": ("Слушаю тебя. О чём поговорим?"),
                }.get(lang,
                      "I'm listening. What shall we talk about?")
                confidence = 0.6
            elif any(w in normalize(intent.corrected_text)
                     for w in ("learn", "naucit", "programovat",
                               "python", "coding", "code",
                               "вчити", "програмувати")) and any(
                     w in normalize(intent.corrected_text)
                     for w in ("going to", "want", "gonna", "wanna",
                               "chcem", "chci", "хочу", "learn",
                               "naucit")):
                # "gonna learn python lol": engage with the plan
                # instead of honest-unknown about the slang verb.
                text = {
                    "sk": ("Super plán! Python je skvelý začiatok — "
                           "môžem ti napísať jednoduchý skript, "
                           "vysvetliť premenné a cykly, alebo "
                           "urobiť plán učenia. Čím začneme?"),
                    "cs": ("Super plán! Python je skvělý začátek — "
                           "můžu ti napsat jednoduchý skript nebo "
                           "udělat plán učení. Čím začneme?"),
                    "uk": ("Чудовий план! Python — гарний початок: "
                           "можу написати простий скрипт, пояснити "
                           "змінні і цикли або скласти план "
                           "навчання. З чого почнемо?"),
                    "ru": ("Отличный план! Python — хорошее "
                           "начало: могу написать простой скрипт "
                           "или составить план обучения. "
                           "С чего начнём?"),
                }.get(lang,
                      "Nice plan! Python is a great place to "
                      "start — I can write you a simple script, "
                      "explain variables and loops, or make a "
                      "learning plan. Where shall we start?")
                confidence = 0.85

            else:
                text = {
                    "sk": "Rozumiem. Povedz mi trochu viac.",
                    "cs": "Rozumím. Řekni mi trochu víc.",
                    "hu": "Értem. Mesélj egy kicsit többet.",
                    "ro": "Înțeleg. Spune-mi puțin mai mult.",
                    "bg": "Разбирам. Разкажи малко повече.",
                    "uk": "Розумію. Розкажи трохи більше.",
                    "ru": "Понимаю. Расскажи немного больше.",
                }.get(lang, "I'm with you. Tell me a bit more.")
                confidence = 0.5

        if intent.name != "continuity" and self._is_generic(text):
            text = self._honest_unknown(topic, lang)
            confidence = min(confidence, 0.4)

        _conversational = {"continuity", "smalltalk", "reaction", "greeting",
                           "thanks", "farewell", "identity",
                           "capabilities", "preference", "opinion",
                           "help_request", "fact_override", "reply_recall", "reply_missing"}
        _real_topic = topic if (
            topic and intent.name not in _conversational
            and topic not in _conversational
            and topic not in {"that", "this", "it", "to", "toto"}
        ) else ""
        # Validation and polishing run immediately. Legacy pacing is opt-in.
        from .contexts import Schedule
        if intent.name == "continuity":
            trace.append("used active conversation frame")
        elif intent.name in {"relation", "relation_missing"}:
            trace.append(f"graph operation={dialogue.operation}")
        elif isinstance(dialogue, Schedule):
            trace.append("time budget allocated in whole minutes")
        elif intent.name in {"reply_recall", "reply_missing"}:
            trace.append("checked recent turns in the active conversation")
        elif clarify_input:
            trace.append("unrecognized input: request clarification")
        elif planned and intent.name in {"teach_fact", "memory_query"}:
            trace.append("personal note: preserve quoted value")
        elif "```" in text:
            trace.append("polish: skipped (code block verbatim)")
        elif text:
            _polished = polish_answer(
                text, message, effort=resolved, intent=intent.name,
                language=lang, concepts=list(intent.concepts) + ([topic] if topic else []),
                context=self._context, started_at=_respond_started,
                enforce_minimum=_os.environ.get(
                    "LIA_MIN_THINK", "0") != "0",
                trusted=intent.name in {
                    "ask_is", "capital", "math", "datetime",
                    "teach_fact", "compare", "located", "causal",
                    "translate", "how_to_code", "equation",
                    "convert", "memory_query", "plan", "question",
                    "what_is", "ask_why", "explain", "opinion"})
            text = _polished.text
            trace.extend(f"polish: {line}" for line in _polished.trace)
            trace.append(
                f"polish_score={_polished.initial_score:.2f}->"
                f"{_polished.final_score:.2f} "
                f"passes={_polished.passes} "
                f"elapsed={_polished.elapsed_seconds:.2f}s "
                f"min={_polished.minimum_seconds:.0f}s")
            if _polished.honest_unknown:
                confidence = min(confidence, 0.4)
        from .discourse import recovery
        revised = recovery(message, text, lang, self._context) if store_as is None or store_as == message else None
        if revised:
            text = revised
            confidence = min(confidence, .3)
            trace.append("Replaced unsupported answer with a context question")
        _topics = list(self._context.get("last_topics", []))
        if _real_topic and (not _topics
                            or _topics[-1] != _real_topic):
            _topics.append(_real_topic)
        self._context = {
            "last_intent": intent.name,
            "frames": self._context.get("frames", {}),
            "scene_memory": self._context.get("scene_memory", {}),
            "people": self._context.get("people", {}),
            "checkpoints": self._context.get("checkpoints", {}),
            "dialogue": dialogue,
            **{k:self._context[k] for k in ("counts","count_subject","count_proof","count_pending","music_undo","music_redo","image_undo","image_redo") if k in self._context},
            "events": self._context.get("events"),
            "orders": self._context.get("orders", {}),
            "song": self._context.get("song"),
            "picture": self._context.get("picture"),
            "notes": self._context.get("notes", {}),
            "places": self._context.get("places", {}),
            "last_place": self._context.get("last_place"),
            "last_note": self._context.get("last_note"),
            "last_language": lang,
            "last_topic": _real_topic or self._context.get(
                "last_topic", ""),
            "last_topics": _topics[-6:],
            "last_text": normalize(message),
            "last_user_text": (message if store_as is None else store_as)[:1800],
            "last_reply": text[:1800],
            "last_uncertain": confidence <= 0.4,
        }
        trace.append(f"reasoning_trace_length={len(trace)}")
        response = Response(text=text, intent=intent.name, effort=resolved,
                            confidence=confidence, template_ids=template_ids,
                            trace=trace, corrections=intent.corrections)
        return response

    @staticmethod
    def _template_is_specific(rendered: str, concept: str) -> bool:
        """A template counts as an answer only if it mentions the concept
        or contains concrete content words beyond the concept itself."""
        if not rendered:
            return False
        concept_words = set(keywords(concept))
        content = set(keywords(rendered)) - concept_words
        return len(content) >= 6

    @staticmethod
    def _test_cases(operation: str) -> list[tuple[tuple, object]]:
        cases = {
            "add": [((2, 3), 5), ((-1, 1), 0)],
            "sum": [((2, 3), 5), ((0, 0), 0)],
            "subtract": [((5, 3), 2), ((0, 4), -4)],
            "multiply": [((3, 4), 12), ((-2, 5), -10)],
            "divide": [((8, 2), 4.0), ((1, 0), None)],
            "maximum": [((3, 7), 7), ((9, 2), 9)],
            "minimum": [((3, 7), 3), ((9, 2), 2)],
            "square": [((4,), 16), ((-3,), 9)],
            "cube": [((3,), 27), ((-2,), -8)],
            "is_even": [((4,), True), ((7,), False)],
            "is_odd": [((7,), True), ((4,), False)],
            "reverse": [(("abc",), "cba"), (([1, 2],), [2, 1])],
            "length": [(("hello",), 5), (([],), 0)],
            "fibonacci": [((0,), 0), ((1,), 1), ((10,), 55)],
            "factorial": [((0,), 1), ((5,), 120)],
            "sort_list": [(([3, 1, 2],), [1, 2, 3])],
            "is_prime": [((7,), True), ((9,), False), ((2,), True)],
        }
        return cases.get(operation, [])
