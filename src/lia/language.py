"""Tokenization, typo correction, intent detection and concept extraction.

MCC cell: CELL-002 (Language)
All mechanisms are explicit algorithms: edit distance for typos, scored
pattern rules plus conversational context for intent. No pretrained model.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "to", "of",
    "in", "on", "at", "for", "with", "and", "or", "but", "if", "then",
    "what", "why", "how", "when", "where", "who", "which", "do", "does",
    "did", "can", "could", "would", "should", "i", "you", "me", "my",
    "your", "it", "this", "that", "please", "tell", "about", "explain",
    # Slovak function words (diacritics-less forms, as Andrej writes them)
    "je", "su", "bol", "bola", "bolo", "a", "aj", "ale", "alebo", "ak",
    "co", "preco", "ako", "kedy", "kde", "kto", "ktory", "ktora", "ktore",
    "ja", "ty", "mi", "moj", "tvoj", "to", "toto", "tamto", "prosim",
    "povedz", "vysvetli", "o", "v", "na", "do", "z", "zo", "s", "so",
    "pre", "pri", "po", "od", "u", "za", "nad", "pod", "medzi", "ze",
    "sa", "si", "ma", "ho", "ju", "ich", "mu", "jej", "nie", "ano",
    # Czech function words (diacritics-less forms)
    "jsem", "jsi", "jsme", "jste", "jsou", "byl", "byla", "bylo", "byli",
    "a", "i", "ale", "nebo", "kdyz", "protoze", "aby", "ktery", "ktera",
    "ktere", "kteri", "tento", "tato", "toto", "ten", "ta", "jaky", "jaka",
    "jake", "kolik", "kde", "kdy", "proc", "jak", "kdo", "co", "cim",
    "mne", "me", "mi", "te", "ti", "mu", "ji", "nas", "vas", "je", "jim",
    "muj", "tvuj", "jeho", "jeji", "nas", "vas", "jejich", "se", "si",
    "ne", "ano", "uz", "jeste", "take", "taky", "jen", "velmi", "moc",
    "prosim", "dekuji", "hlavni", "mesto",
    # German function words (diacritics-less / transliterated forms)
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen",
    "einem", "einer", "ist", "sind", "war", "waren", "und", "oder",
    "aber", "wenn", "weil", "dass", "was", "wer", "wie", "wo", "wann",
    "warum", "welche", "welcher", "welches", "ich", "du", "er", "sie",
    "es", "wir", "ihr", "mein", "dein", "mir", "mich", "dir", "dich",
    "von", "zu", "in", "im", "am", "an", "auf", "mit", "fur", "fuer",
    "uber", "ueber", "nach", "vor", "bei", "aus", "als", "auch",
    "nicht", "kein", "keine", "bitte", "danke", "heute", "morgen",
    # Spanish function words (diacritics-less forms)
    "el", "la", "los", "las", "un", "una", "unos", "unas", "es", "son",
    "esta", "estan", "de", "del", "en", "a", "al", "con", "sin", "por",
    "para", "que", "cual", "cuales", "como", "cuando", "donde", "quien",
    "porque", "y", "o", "pero", "si", "no", "yo", "tu", "el", "ella",
    "nosotros", "mi", "tu", "su", "me", "te", "se", "lo", "le", "les",
    "muy", "mas", "tambien", "hoy", "ayer", "manana", "por favor",
    "gracias", "hola", "explica", "dime", "cuanto", "cuanta", "cuantos",
    # French function words (diacritics-less forms)
    "le", "la", "les", "un", "une", "des", "de", "du", "au", "aux",
    "est", "sont", "suis", "es", "sommes", "etes", "et", "ou", "mais",
    "si", "que", "qui", "quoi", "dont", "ou", "dans", "sur", "sous",
    "chez", "pour", "avec", "sans", "par", "en", "a", "je", "tu", "il",
    "elle", "nous", "vous", "ils", "elles", "me", "te", "se", "lui",
    "leur", "mon", "ton", "son", "ma", "ta", "sa", "mes", "tes", "ses",
    "ce", "cette", "ces", "ne", "pas", "plus", "tres", "aussi", "merci",
    "bonjour", "explique", "dis", "combien", "quel", "quelle", "quels",
    "quelles", "quand", "pourquoi", "comment",
    # Italian function words (diacritics-less forms)
    "il", "lo", "la", "gli", "le", "un", "uno", "una", "di", "a", "da",
    "in", "con", "su", "per", "tra", "fra", "e", "o", "ma", "se", "che",
    "chi", "cosa", "come", "quando", "dove", "perche", "quale", "quali",
    "quanto", "quanta", "quanti", "io", "tu", "lui", "lei", "noi", "voi",
    "loro", "mi", "ti", "si", "ci", "vi", "mio", "tuo", "suo", "nostro",
    "questo", "questa", "quello", "quella", "non", "anche", "molto",
    "piu", "gia", "oggi", "ieri", "domani", "grazie", "ciao", "spiega",
    "dimmi", "capitale", "differenza",
    # Polish function words (diacritics-less forms)
    "i", "a", "ale", "lub", "czy", "ze", "to", "sie", "nie", "tak",
    "jest", "sa", "byl", "byla", "bylo", "jak", "co", "kto", "gdzie",
    "kiedy", "dlaczego", "ktory", "ktora", "ktore", "ile", "jaki",
    "jaka", "jakie", "czym", "kim", "ja", "ty", "on", "ona", "my",
    "wy", "oni", "mnie", "ciebie", "moj", "twoj", "jego", "jej",
    "nasz", "w", "na", "do", "z", "ze", "od", "po", "przez", "dla",
    "o", "u", "za", "nad", "pod", "przed", "miedzy", "prosze",
    "dziekuje", "wyjasnij", "powiedz", "bardzo", "tez", "juz",
    "jeszcze", "tylko", "moze", "mozesz", "chce", "chcesz",
    # Portuguese function words (diacritics-less forms)
    "o", "a", "os", "as", "um", "uma", "uns", "umas", "de", "do", "da",
    "dos", "das", "em", "no", "na", "nos", "nas", "por", "pelo", "pela",
    "para", "com", "sem", "que", "qual", "quais", "como", "quando",
    "onde", "quem", "porque", "e", "ou", "mas", "se", "nao", "eu", "tu",
    "ele", "ela", "nos", "vos", "eles", "elas", "meu", "minha", "teu",
    "tua", "seu", "sua", "me", "te", "lhe", "muito", "mais", "tambem",
    "hoje", "ontem", "amanha", "obrigado", "obrigada", "ola", "explica",
    "diz", "quanto", "quanta", "quantos", "quantas", "esta", "estao",
    "sao", "foi", "ser", "ter", "ao", "aos",
    # Dutch function words (diacritics-less forms)
    "het", "een", "de", "van", "ik", "je", "jij", "hij", "zij", "wij",
    "u", "mijn", "jouw", "zijn", "haar", "ons", "hun", "dit", "dat",
    "deze", "die", "wat", "wie", "waar", "waarom", "hoe", "wanneer",
    "welke", "welk", "en", "of", "maar", "als", "dan", "ook", "nog",
    "wel", "niet", "geen", "aan", "met", "voor", "door", "over",
    "onder", "naar", "bij", "op", "uit", "om", "te", "in", "is",
    "ben", "bent", "was", "waren", "heb", "hebt", "heeft", "hebben",
    "kan", "kun", "kunt", "kunnen", "wil", "wilt", "moet", "mag",
    "alsjeblieft", "dank", "vandaag", "morgen", "gisteren",
    # Russian function words (Cyrillic, ё normalized to е)
    "и", "в", "во", "на", "с", "со", "к", "ко", "у", "о", "об", "от",
    "до", "по", "за", "из", "для", "не", "что", "это", "как", "а",
    "но", "или", "если", "то", "же", "бы", "ли", "я", "ты", "он",
    "она", "оно", "мы", "вы", "они", "мне", "меня", "тебе", "тебя",
    "его", "ее", "их", "мой", "моя", "твой", "наш", "ваш", "этот",
    "эта", "эти", "тот", "та", "те", "там", "тут", "здесь", "когда",
    "где", "куда", "откуда", "почему", "зачем", "который", "которая",
    "которое", "которые", "такой", "такая", "такое", "очень", "уже",
    "еще", "тоже", "также", "только", "даже", "вот", "ведь", "да",
    "нет", "быть", "был", "была", "было", "были", "будет", "есть",
    "пожалуйста", "спасибо",
    # Ukrainian function words (run 11; і/ї/є/ґ kept as written)
    "і", "й", "та", "в", "у", "на", "з", "із", "зі", "до", "по",
    "за", "від", "для", "не", "що", "це", "як", "а", "але", "або",
    "якщо", "то", "ж", "б", "би", "чи", "я", "ти", "він", "вона",
    "воно", "ми", "ви", "вони", "мені", "мене", "тобі", "тебе",
    "його", "її", "їх", "мій", "моя", "твій", "наш", "ваш", "цей",
    "ця", "ці", "той", "та", "ті", "там", "тут", "коли", "де",
    "куди", "звідки", "чому", "навіщо", "який", "яка", "яке", "які",
    "такий", "така", "таке", "дуже", "вже", "ще", "теж", "також",
    "тільки", "навіть", "ось", "так", "ні", "бути", "був", "була",
    "було", "були", "буде", "є", "будь", "ласка", "дякую",
    "скільки", "хто",
    # Hungarian function words (diacritics-less forms, run 12)
    "a", "az", "es", "vagy", "de", "ha", "hogy", "mi", "mit", "miert",
    "hogyan", "mikor", "hol", "ki", "milyen", "mennyi", "en", "te",
    "o", "mi", "ti", "ok", "nekem", "neked", "azt", "ezt", "van",
    "vannak", "volt", "lesz", "nem", "igen", "kerlek", "koszonom",
    "meg", "el", "ki", "be", "le", "fel", "at", "ra", "re", "rol",
    "bol", "tol", "hoz", "ig", "nal", "ban", "ben", "ba", "be",
    "csak", "is", "mar", "meg", "nagyon", "igen", "szia",
    # Romanian function words (diacritics-less forms, run 13).
    # Only distinctive forms: short shared ones (din/si/cu/la/de)
    # collided with other languages in typo correction (Slovak
    # "dni" was "corrected" to Romanian "din").
    "pentru", "fara", "sunt", "esti", "suntem", "sunteti",
    "fost", "care", "cand", "unde", "cine", "cata", "cati",
    "cate", "noi", "voi", "meu", "mea", "tau", "nostru",
    "acest", "aceasta", "acela", "aceea", "niste", "foarte",
    "putin", "deja", "inca", "doar", "toate", "rog",
    "multumesc", "buna", "astazi", "maine", "ieri", "acum",
    "aici", "acolo", "asa", "deci",
    # Bulgarian function words (run 17, Cyrillic as written)
    "и", "в", "на", "с", "със", "за", "от", "до", "по", "при",
    "не", "да", "е", "са", "съм", "си", "сме", "сте", "ще",
    "че", "като", "ако", "но", "или", "а", "та", "ли", "се",
    "ме", "те", "го", "я", "ни", "ви", "ги", "ми", "ти", "му",
    "й", "им", "аз", "той", "тя", "то", "ние", "вие", "те",
    "кой", "коя", "кое", "кои", "какво", "какъв", "каква",
    "къде", "кога", "защо", "как", "колко", "който", "която",
    "което", "които", "този", "тази", "това", "тези", "онзи",
    "много", "малко", "още", "вече", "също", "само", "моля",
    "благодаря", "днес", "утре", "вчера", "сега", "тук", "там",
}

# Synonym / paraphrase normalization applied before pattern matching, so
# differently worded questions with the same meaning converge.
SYNONYMS = {
    "whats": "what is", "what's": "what is", "whos": "who is",
    "capital city": "capital", "hlavne mesto": "capital",
    "tell me about": "explain", "povedz mi o": "vysvetli",
    "describe": "explain", "define": "explain", "popis": "vysvetli",
    "kids": "children", "auto": "car", "pocitac": "computer",
    "funkcia": "function", "funkciu": "function",
    # Czech -> canonical (diacritics-less forms)
    "hlavni mesto": "capital", "rekni mi o": "vysvetli",
    "popis": "vysvetli", "funkci": "function", "pocitac": "computer",
    "gravitace": "gravitacia", "fotosyntezu": "fotosynteza",
    "fotosynteza": "fotosynteza", "zvire": "zviera", "tucnak": "tucniak",
    "ptak": "vtak", "ryba": "ryba", "savec": "cicavec",
    # German -> canonical (diacritics-less and transliterated forms)
    "hauptstadt": "capital", "erklare": "vysvetli", "erklaere": "vysvetli",
    "funktion": "function", "schreibe": "napis",
    "vergleich": "porovnaj",
    # Spanish -> canonical (diacritics-less forms)
    "funcion": "function", "explica": "vysvetli", "escribe": "napis",
    "compara": "porovnaj", "ordenador": "computer",
    # French -> canonical (diacritics-less forms)
    "fonction": "function", "explique": "vysvetli", "ecris": "napis",
    "compare": "porovnaj", "ordinateur": "computer",
    "capitale": "capital",
    # Italian -> canonical (diacritics-less forms)
    "funzione": "function", "scrivi": "napis", "confronta": "porovnaj",
    "computer": "computer",
    # Polish -> canonical (diacritics-less forms)
    "stolica": "capital", "wyjasnij": "vysvetli", "napisac": "napis",
    "napisz": "napis",
    "funkcje": "function", "funkcja": "function", "funkcji": "function",
    "porownaj": "porovnaj", "komputer": "computer",
    # Portuguese -> canonical (diacritics-less forms)
    "funcao": "function", "escreve": "napis", "compara": "porovnaj",
    # Dutch -> canonical (diacritics-less forms)
    "hoofdstad": "capital", "functie": "function", "schrijf": "napis",
    "vergelijk": "porovnaj", "verklaar": "vysvetli",
    # Transliterated Russian (Latin keyboard) -> Cyrillic canonical,
    # so "privet, kak dela" reaches the same patterns as "привет".
    # Only spellings that are not words in another supported language.
    "privet": "привет", "spasibo": "спасибо",
    "pozhaluysta": "пожалуйста", "pozhalujsta": "пожалуйста",
    "horosho": "хорошо", "khorosho": "хорошо", "kak dela": "как дела",
    "chto": "что", "skolko": "сколько", "pochemu": "почему",
    "obyasni": "объясни", "napishi": "напиши",
    "funktsiya": "функция", "funktsiyu": "функцию",
    "funkciya": "функция", "funkciyu": "функцию",
    "moskva": "москва", "rossiya": "россия", "rossii": "россии",
    "stolitsa": "столица", "do svidaniya": "до свидания",
    "kto ty": "кто ты", "zdravstvuyte": "здравствуйте",
    "segodnya": "сегодня", "zavtra": "завтра", "vchera": "вчера",
    "sobaka": "собака", "koshka": "кошка", "pingvin": "пингвин",
    # Slang/short forms (run 11, try-to-answer): expand to the full
    # form so ordinary patterns match instead of honest-unknown.
    "wanna": "want to", "gonna": "going to", "gotta": "have to",
    "smth": "something", "sth": "something", "smthing": "something",
    "pls": "please", "plz": "please", "thx": "thanks",
    "idk": "i do not know", "im": "i am", "dont": "do not",
    "cant": "cannot", "wont": "will not", "yeah": "yes",
    "yep": "yes", "nope": "no", "nah": "no",
    # Transliterated Ukrainian (Latin keyboard) -> Cyrillic canonical.
    "pryvit": "привіт", "dyakuyu": "дякую", "bud laska": "будь ласка",
    "yak spravy": "як справи", "shcho": "що", "stolycya": "столиця",
    "ukrayina": "україна", "ukrayiny": "україни",
    # Hungarian -> canonical (diacritics-less forms, run 12)
    "fovaros": "capital", "fovarosa": "capital",
    "magyarazd": "vysvetli", "magyaraz": "vysvetli",
    "fuggveny": "function", "fuggvenyt": "function",
    "szamologep": "calculator", "szamologepet": "calculator",
    "jatek": "game", "jatekot": "game",
    "hasonlitsd": "porovnaj", "kulonbseg": "difference",
    # Romanian -> canonical (diacritics-less forms, run 13)
    "capitala": "capital", "functie": "function",
    "functia": "function", "scrie": "napis", "diferenta": "difference",
    "calculator": "calculator", "joc": "game", "jocul": "game",
    # Transliterated Bulgarian (Latin keyboard) -> Cyrillic
    # canonical, so "zdravey, kak si" reaches Bulgarian patterns.
    "zdravey": "здравей", "zdraveyte": "здравейте",
    "blagodarya": "благодаря", "blagodaria": "благодаря",
    "molya": "моля", "kak si": "как си", "dobro utro": "добро утро",
    "dovizhdane": "довиждане", "stolicata": "столицата",
    "balgariya": "българия", "mnogo": "много",
    "sofiya": "софия",
    # Croatian -> canonical (run 18)
    "glavni grad": "capital", "objasni mi": "vysvetli", "objasni": "vysvetli",
    "fotosinteza": "fotosynteza", "francuske": "france",
    "hrvatske": "croatia", "tko si ti": "who are you",
    # Serbian -> canonical (run 19)
    "sta je": "what is", "sta radis": "how are you",
    "ko si ti": "who are you", "srbije": "serbia",
    "beograd": "belgrade", "sabira": "add", "funkciju": "funkciu",
    "zapamti da je": "zapamataj si ze", "kako se kaze": "how do you say",
    "na engleskom": "in english", "razlika izmedu": "rozdiel medzi",
    "uzrokuje": "sposobuje", "kisu": "rain",
    "da li je": "je", "fotosintezu": "fotosyntezu",
    "fotosinteza": "fotosynteza", "francuske": "france",
    "macke": "macka", "psa": "pes", "mackou": "macka", "psom": "pes", "pingvin": "tucniak",
    "ptica": "vtak",
    "reci mi": "tell me", "sto je": "what is", "fotosinteza, objasni mi": "fotosynteza", "napisi": "napis", "usporedi": "porovnaj",
    # Animal/science words stay Spanish here: ES_CONCEPTS in the
    # engine maps them to the knowledge graph, and rewriting them to
    # Slovak would break translation questions and Spanish retrieval.
}

SLOVAK_MARKERS = {
    "ahoj", "cau", "dakujem", "prosim", "preco", "ako", "co", "je",
    "vysvetli", "zapamataj", "kolko", "aky", "aka", "ake", "dnes",
    "funkciu", "napis", "urob", "porovnaj", "rozdiel", "medzi",
    "hlavne", "mesto", "pamatas", "pamatam", "dovidenia", "nazdar",
    "servus", "vdaka", "pokracuj", "priklad", "viac", "sposobuje",
    "predpovedaj", "naplanuj", "vyries", "vypocitaj", "premen",
    "kto", "volas", "si", "dokazes", "vies", "povie", "anglicky",
    "slovensky", "preloz", "nachadza", "ktory", "kolkeho", "percent",
    "krat", "deleno", "patnast", "dvesto",
}


CZECH_MARKERS = {
    "dekuji", "nashledanou", "hlavni", "mesto", "proc", "kolik", "jaky",
    "jaka", "jake", "vysvetli", "zapamatuj", "umis", "dokazes", "jsi",
    "jsem", "jsou", "porovnej", "rozdil", "priklad", "pokracuj", "napis",
    "funkci", "spocitej", "preved", "gravitace", "fotosynteza", "tucnak",
    "zvire", "ptak", "savec", "kocka", "pes", "francie", "nemecka",
    "ceska", "cesko", "praha", "dnes", "hodin", "datum", "jak", "mas",
    "dobre", "rano", "vecer", "dobrou", "noc", "prosim", "ahoj", "cau",
    "nazdar", "servus", "kdo", "co", "kdy", "kde", "ktery", "rekni",
    "chci", "muzu", "muzes", "potrebuji", "znamena", "způsobuje",
    "zpusobuje", "predpovez", "naplanuj", "vyres", "vypocitej",
}
# Words that exist in Czech but not (in this form) in Slovak, and vice versa.
CZECH_ONLY = {
    "dekuji", "nashledanou", "hlavni", "proc", "kolik", "jaky", "jaka",
    "jake", "vysvetli", "zapamatuj", "umis", "jsi", "jsem", "jsou",
    "porovnej", "rozdil", "priklad", "pokracuj", "napis", "funkci",
    "spocitej", "preved", "gravitace", "fotosynteza", "tucnak", "zvire",
    "ptak", "savec", "kocka", "francie", "nemecka", "ceska", "jak",
    "mas", "dobrou", "ktery", "rekni", "muzu", "muzes", "potrebuji",
    "zpusobuje", "predpovez", "vyres", "vypocitej", "kdo", "znamena",
}
SLOVAK_ONLY = {
    "dakujem", "dovidenia", "hlavne", "preco", "kolko", "aky", "aka",
    "ake", "vysvetli", "zapamataj", "vies", "su", "porovnaj",
    "rozdiel", "priklad", "pokracuj", "napis", "funkciu", "vypocitaj",
    "premen", "gravitacia", "fotosynteza", "tucniak", "zviera", "vtak",
    "cicavec", "macka", "francuzska", "nemecka", "ceska", "ako",
    "dobru", "ktory", "povedz", "mozem", "mozes", "potrebujem",
    "sposobuje", "predpovedaj", "vyries", "kto", "znamena", "vdaka",
    "pamatas", "pamatam", "volas", "dokazes",
    "som", "neviem", "viem", "pocity", "pomoz", "mam", "hlupa", "hlupy",
    "myslis", "skole", "skola", "smutno", "hladny", "hladna", "nudim",
    "robime", "maj", "dik", "hrozne", "matikou", "matiku", "psy",
    "zly", "ist", "vecer", "naucim", "napisal", "parada", "modre",
    "prepac", "rokov", "robit", "funguje", "naucit", "programovat",
    "schudnut", "pocasie", "obloha", "modra", "zaujimave", "nieco",
    "chcem", "musim", "myslim", "lubim", "milujem", "tesim", "bojim",
    "rano", "vecer", "dobre", "zle", "rad", "rada",
}
# Note: a few forms coincide after diacritics stripping (napis, priklad,
# pokracuj, vysvetli, znamena, nemecka, ceska, dokazes); they are kept in
# both sets and therefore cancel out in scoring.


GERMAN_ONLY = {
    "hallo", "danke", "vielen", "auf", "wiedersehen", "tschuss",
    "hauptstadt", "was", "wer", "wie", "wo", "warum", "welcher",
    "welche", "ist", "sind", "ich", "du", "und", "oder", "nicht",
    "bitte", "guten", "morgen", "abend", "nacht", "heute", "erklare",
    "erklaere", "schreibe", "funktion", "vergleiche", "unterschied",
    "zwischen", "merke", "dass", "verursacht", "kannst", "heisst",
    "heißt", "viel", "prozent", "schwerkraft", "pinguin", "tier",
    "hund", "katze", "frankreich", "deutschland", "osterreich",
    "oesterreich", "schweiz", "slowakei", "tschechien", "zahlen",
    "addiert", "erinnerst", "plan", "erstelle", "sage", "vorher",
    "loese", "lose", "gleichung", "wandle", "rechne", "berechne",
    "dank", "hilfe", "geht", "dir", "mir", "gut", "sehr", "auch",
    "ein", "eine", "einen", "der", "die", "das", "den", "von",
    "zu", "mit", "fur", "fuer", "uber", "ueber", "mein", "dein",
    "name", "bedeutet", "beispiel", "weiter", "noch", "mal",
    "planet", "sonne", "mond", "erde", "wasser", "feuer", "luft",
    "baum", "blume", "vogel", "fisch", "pferd", "kuh", "schwein",
    "schaf", "ziege", "maus", "ratte", "wolf", "bar", "baer",
    "fuchs", "hase", "affe", "elefant", "lowe", "loewe", "tiger",
    "zebra", "giraffe", "schlange", "frosch", "schildkrote",
    "schildkroete", "schmetterling", "biene", "spinne", "ameise",
    "kafer", "kaefer", "hai", "wal", "delfin", "eule", "adler",
    "ente", "huhn", "schwan", "rabe", "taube", "sperling",
}


# Slovak number words (diacritics-less) -> values, so spoken-style math
# ("kolko je patnast percent z dvesto", "dvanast krat osem") parses like
# digit math. Compounds accumulate: "sto dvadsat pat" = 125,
# "dve tisic tristo" = 2300.
SLOVAK_NUMBER_WORDS = {
    "nula": 0, "jeden": 1, "jedna": 1, "jedno": 1, "dva": 2, "dve": 2,
    "tri": 3, "styri": 4, "pat": 5, "sest": 6, "sedem": 7, "osem": 8,
    "devat": 9, "desat": 10, "jedenast": 11, "dvanast": 12,
    "trinast": 13, "strnast": 14, "patnast": 15, "sestnast": 16,
    "sedemnast": 17, "osemnast": 18, "devatnast": 19, "dvadsat": 20,
    "tridsat": 30, "styridsat": 40, "patdesiat": 50, "sestdesiat": 60,
    "sedemdesiat": 70, "osemdesiat": 80, "devatdesiat": 90,
    "sto": 100, "dvesto": 200, "tristo": 300, "styrysto": 400,
    "patsto": 500, "seststo": 600, "sedemsto": 700, "osemsto": 800,
    "devatsto": 900,
}
SLOVAK_NUMBER_SCALES = {"tisic": 1000, "milion": 1000000}


def replace_slovak_number_words(text: str) -> str:
    """Replace Slovak number-word sequences and spoken operators."""
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if token in SLOVAK_NUMBER_WORDS or token in SLOVAK_NUMBER_SCALES:
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word in SLOVAK_NUMBER_WORDS:
                    current += SLOVAK_NUMBER_WORDS[word]
                elif word in SLOVAK_NUMBER_SCALES:
                    total += (current or 1) * SLOVAK_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    for spoken, symbol in ((" krat ", " * "), (" deleno ", " / "),
                           (" plus ", " + "), (" minus ", " - "),
                           (" percenta", " %"), (" percent", " %")):
        result = result.replace(spoken, symbol)
    return result


SPANISH_ONLY = {
    "hola", "gracias", "adios", "buenos", "dias", "buenas", "tardes",
    "noches", "por", "favor", "como", "estas", "esta", "que", "cual",
    "cuanto", "cuanta", "cuantos", "donde", "cuando", "quien", "porque",
    "capital", "espana", "mexico", "argentina", "gravedad", "pinguino",
    "perro", "gato", "pajaro", "mamifero", "animal", "agua", "tierra",
    "sol", "luna", "casa", "escuela", "libro", "ciudad", "pais", "rio",
    "montana", "arbol", "flor", "comida", "amigo", "familia", "nino",
    "nina", "hombre", "mujer", "escribe", "funcion", "codigo", "recuerda",
    "aprende", "compara", "diferencia", "entre", "explica", "significa",
    "puedes", "quiero", "necesito", "tengo", "eres", "soy", "estoy",
    "vamos", "tambien", "muy", "bien", "mal", "hoy", "manana", "ayer",
    "semana", "ano", "tiempo", "hora", "dia", "noche", "manana",
    "feliz", "triste", "grande", "pequeno", "nuevo", "viejo", "bueno",
    "malo", "rapido", "lento", "caliente", "frio", "rojo", "azul",
    "verde", "blanco", "negro", "amarillo", "uno", "dos", "tres",
    "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez",
    "quince", "veinte", "treinta", "cincuenta", "cien", "mil",
    "suma", "resta", "multiplica", "divide", "numeros", "palabra",
    "frase", "idioma", "espanol", "ingles", "eslovaco", "checo",
    "aleman", "frances", "italiano", "portugues", "europa", "america",
    "oceano", "mar", "lago", "isla", "desierto", "bosque", "playa",
    "corazon", "cerebro", "cuerpo", "ojo", "mano", "cabeza", "sangre",
    "energia", "luz", "calor", "electricidad", "celula", "atomo",
    "oxigeno", "hidrogeno", "planeta", "estrella", "universo",
    "historia", "geografia", "matematicas", "fisica", "quimica",
    "biologia", "ciencia", "conocimiento", "memoria", "razonamiento",
    "plantilla", "inteligencia", "sistema", "proyecto", "ejemplo",
    "pregunta", "respuesta", "verdad", "amor", "vida", "muerte",
    "genial", "increible", "perfecto", "claro", "vale", "vaya",
}
# Words shared with other supported languages must not decide alone.
SPANISH_ONLY -= {"animal", "capital", "europa", "america", "mar",
                 "sistema", "planeta", "atomo", "energia", "historia",
                 "biologia", "quimica", "fisica", "memoria", "dia",
                 "casa", "sol", "luna", "flor", "color"}

SPANISH_NUMBER_WORDS = {
    "cero": 0, "uno": 1, "dos": 2, "tres": 3,
    "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
    "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17,
    "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiuno": 21,
    "veintiuna": 21, "veintidos": 22, "veintitres": 23,
    "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26,
    "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
    "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100,
    "ciento": 100, "doscientos": 200, "doscientas": 200,
    "trescientos": 300, "trescientas": 300, "cuatrocientos": 400,
    "cuatrocientas": 400, "quinientos": 500, "quinientas": 500,
    "seiscientos": 600, "seiscientas": 600, "setecientos": 700,
    "setecientas": 700, "ochocientos": 800, "ochocientas": 800,
    "novecientos": 900, "novecientas": 900,
}
SPANISH_NUMBER_SCALES = {"mil": 1000, "millon": 1000000,
                         "millones": 1000000}


def replace_spanish_number_words(text: str) -> str:
    """Replace Spanish number-word sequences and spoken operators.

    "treinta y cinco" = 35, "ciento veinticinco" = 125,
    "dos mil trescientos" = 2300; "quince por ocho" = 15 * 8.
    """
    # "por ciento" is percent, not "times one hundred".
    text = text.replace(" por ciento", " %")
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if token in SPANISH_NUMBER_WORDS or token in SPANISH_NUMBER_SCALES:
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word == "y" and j + 1 < len(tokens) and \
                        tokens[j + 1].strip(".,!?") in SPANISH_NUMBER_WORDS \
                        and SPANISH_NUMBER_WORDS[
                            tokens[j + 1].strip(".,!?")] < 10:
                    j += 1
                    continue
                if word in SPANISH_NUMBER_WORDS:
                    current += SPANISH_NUMBER_WORDS[word]
                elif word in SPANISH_NUMBER_SCALES:
                    total += (current or 1) * SPANISH_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) por (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) entre (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) mas (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) menos (\d)", r"\1 - \2", result)
    return result


FRENCH_ONLY = {
    "bonjour", "merci", "beaucoup", "salut", "bonsoir", "revoir",
    "bientot", "capitale", "france", "francais", "anglais", "chien",
    "chat", "oiseau", "mammifere", "animal", "eau", "terre", "soleil",
    "lune", "maison", "ecole", "livre", "ville", "pays", "riviere",
    "montagne", "arbre", "fleur", "nourriture", "ami", "famille",
    "enfant", "homme", "femme", "ecris", "fonction", "code",
    "souviens", "apprends", "comparer", "difference", "entre",
    "explique", "signifie", "peux", "veux", "dois", "es", "suis",
    "sommes", "etes", "sont", "aussi", "tres", "bien", "mal",
    "aujourd", "hui", "demain", "hier", "semaine", "annee", "temps",
    "heure", "jour", "nuit", "matin", "soir", "heureux", "triste",
    "grand", "petit", "nouveau", "vieux", "bon", "mauvais", "rapide",
    "lent", "chaud", "froid", "rouge", "bleu", "vert", "blanc",
    "noir", "jaune", "un", "deux", "trois", "quatre", "cinq", "six",
    "sept", "huit", "neuf", "dix", "quinze", "vingt", "trente",
    "cinquante", "cent", "mille", "fois", "divise", "nombres",
    "mot", "phrase", "langue", "espagnol", "slovaque", "tcheque",
    "allemand", "italien", "portugais", "europe", "ocean", "mer",
    "lac", "ile", "desert", "foret", "plage", "coeur", "cerveau",
    "corps", "oeil", "main", "tete", "sang", "energie", "lumiere",
    "chaleur", "electricite", "cellule", "atome", "oxygene",
    "planete", "etoile", "univers", "histoire", "geographie",
    "mathematiques", "physique", "chimie", "biologie", "science",
    "connaissance", "memoire", "raisonnement", "modele",
    "intelligence", "systeme", "projet", "exemple", "question",
    "reponse", "verite", "amour", "vie", "mort", "genial",
    "incroyable", "parfait", "clair", "gravite", "pingouin",
    "photosynthese", "combien", "quelle", "quel", "quelles", "quels",
    "quand", "pourquoi", "comment", "qui", "quoi", "ou", "est",
    "dit", "appelles", "sais", "faire", "veux", "aime", "paris", "qu", "ce",
    "lyon", "marseille", "bon", "sante", "pomme", "pain", "fromage",
    "cafe", "the", "vin", "biere", "voiture", "train", "avion",
    "bateau", "velo", "rue", "pont", "gare", "aeroport", "marche",
    "magasin", "hotel", "restaurant", "banque", "poste", "musee",
    "theatre", "eglise", "chateau", "parc", "jardin", "cuisine",
    "chambre", "fenetre", "porte", "table", "chaise", "lit",
    "cheval", "vache", "mouton", "chevre", "cochon", "poule",
    "canard", "poisson", "requin", "grenouille", "serpent",
    "papillon", "abeille", "fourmi", "araignee", "loup", "renard",
    "ours", "souris", "lion", "tigre", "elephant", "singe",
    "manchot", "hibou", "aigle",
}
# Words shared with other supported languages must not decide alone.
FRENCH_ONLY -= {"animal", "europe", "mer", "systeme", "planete",
                "atome", "energie", "histoire", "biologie", "chimie",
                "physique", "memoire", "table", "parc", "train",
                "code", "question", "science", "intelligence",
                "un", "es", "si", "a", "de", "en", "que",
                "ou", "paris", "lion", "tigre", "cafe",
                "the", "vin", "orange", "capitale", "difference", "france", "lyon", "marseille"}

FRENCH_NUMBER_WORDS = {
    "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4,
    "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "onze": 11, "douze": 12, "treize": 13, "quatorze": 14,
    "quinze": 15, "seize": 16, "vingt": 20, "trente": 30,
    "quarante": 40, "cinquante": 50, "soixante": 60,
}
FRENCH_NUMBER_SCALES = {"mille": 1000, "million": 1000000,
                        "millions": 1000000}


def replace_french_number_words(text: str) -> str:
    """Replace French number-word sequences and spoken operators.

    France French is vigesimal in the tens: soixante-dix = 70
    (60 + 10, additive), quatre-vingts = 80 and quatre-vingt-dix = 90
    (special-cased), soixante et onze = 71, deux cents = 200
    (cent multiplies), mille deux cents = 1200.
    "quinze fois huit" = 15 * 8, "quinze pour cent de deux cents"
    keeps the percent sign for the math pattern.
    """
    text = text.replace(" pour cent", " %")
    # Hyphens inside number words (quatre-vingt-dix, also spaced by
    # the typo corrector) join words; a spaced minus between digits
    # stays an operator.
    text = re.sub(r"(?<=[a-z])\s*-\s*(?=[a-z])", " ", text)
    # quatre-vingt(s) is 80 as a unit; what follows adds (dix = 90...).
    text = re.sub(r"\bquatre vingts?\b", "80", text)
    tokens = text.split()
    arithmetic = any(op in text for op in
                     (" fois ", " plus ", " moins ", " divise ", " %"))
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if token in {"un", "une"} and not arithmetic:
            out.append(tokens[i]); i += 1; continue
        if token in FRENCH_NUMBER_WORDS or token in FRENCH_NUMBER_SCALES \
                or token in {"cent", "cents"} or token == "80":
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word == "et" and j + 1 < len(tokens) and \
                        tokens[j + 1].strip(".,!?") in FRENCH_NUMBER_WORDS \
                        and FRENCH_NUMBER_WORDS[
                            tokens[j + 1].strip(".,!?")] <= 11:
                    j += 1
                    continue
                if word in FRENCH_NUMBER_WORDS:
                    current += FRENCH_NUMBER_WORDS[word]
                elif word in {"cent", "cents"}:
                    current = (current or 1) * 100
                elif word == "80":
                    current += 80
                elif word in FRENCH_NUMBER_SCALES:
                    total += (current or 1) * FRENCH_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) fois (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) divise par (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) plus (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) moins (\d)", r"\1 - \2", result)
    return result



ITALIAN_ONLY = {
    "ciao", "grazie", "mille", "buongiorno", "buonasera", "buonanotte",
    "arrivederci", "prego", "scusa", "italia", "italiano", "italiana",
    "roma", "milano", "napoli", "torino", "firenze", "venezia",
    "gatto", "cane", "uccello", "mammifero", "pesce", "squalo", "rana",
    "albero", "fiore", "acqua", "terra", "sole", "luna", "casa",
    "scuola", "libro", "citta", "paese", "fiume", "montagna", "cibo",
    "amico", "famiglia", "bambino", "uomo", "donna", "scrivi",
    "funzione", "codice", "ricorda", "impara", "confronta",
    "differenza", "spiega", "spiegami", "significa", "puoi", "voglio",
    "devo", "sono", "sei", "siamo", "siete", "anche", "molto", "bene",
    "male", "oggi", "domani", "ieri", "settimana", "anno", "tempo",
    "ora", "giorno", "notte", "felice", "triste", "grande", "piccolo",
    "nuovo", "vecchio", "buono", "cattivo", "veloce", "lento", "caldo",
    "freddo", "rosso", "blu", "verde", "bianco", "nero", "giallo",
    "parola", "frase", "lingua", "inglese", "slovacco", "ceco",
    "tedesco", "francese", "spagnolo", "oceano", "mare", "lago",
    "isola", "deserto", "foresta", "spiaggia", "cuore", "cervello",
    "corpo", "occhio", "mano", "testa", "sangue", "energia", "luce",
    "calore", "elettricita", "cellula", "atomo", "ossigeno",
    "pianeta", "stella", "universo", "storia", "geografia",
    "matematica", "fisica", "chimica", "biologia", "scienza",
    "conoscenza", "memoria", "ragionamento", "modello", "intelligenza",
    "sistema", "progetto", "esempio", "domanda", "risposta", "verita",
    "amore", "vita", "morte", "gravita", "pinguino", "fotosintesi",
    "perche", "quanto", "quanta", "quanti", "quale", "quali", "come",
    "stai", "chiami", "sai", "fare", "vuoi", "piace", "cielo",
    "nuvola", "pioggia", "neve", "vento", "fuoco", "ghiaccio",
    "cavallo", "mucca", "pecora", "capra", "maiale", "gallina",
    "anatra", "serpente", "farfalla", "ape", "formica", "ragno",
    "lupo", "volpe", "orso", "topo", "leone", "tigre", "elefante",
    "scimmia", "gufo", "aquila", "cigno", "corvo", "colomba",
    "pane", "formaggio", "caffe", "vino", "birra", "macchina",
    "treno", "aereo", "nave", "bicicletta", "strada", "ponte",
    "stazione", "aeroporto", "mercato", "negozio", "banca", "posta",
    "museo", "teatro", "chiesa", "castello", "parco", "giardino",
    "cucina", "camera", "finestra", "porta", "sedia", "letto",
    "somma", "sottrai", "moltiplica", "dividi", "numeri", "numero",
    "che", "cosa", "dove", "quando", "chi", "questo", "quella",
    "fantastico", "incredibile", "perfetto", "chiaro", "esatto",
    "davvero", "continua", "ancora", "aiuto", "aiutami",
}
# Words shared with other supported languages must not decide alone.
ITALIAN_ONLY -= {"casa", "terra", "luna", "sistema", "storia",
                 "biologia", "chimica", "fisica", "memoria", "energia",
                 "numero", "modello", "progetto", "esempio", "vita",
                 "mare", "isola", "parco", "treno", "caffe", "vino",
                 "leone", "tigre", "radio", "piano", "come", "che",
                 "grande", "nuovo",
                 "tempo", "ora", "bene", "male", "sono",
                 "scienza", "matematica", "geografia", "universo",
                 "pianeta", "atomo", "cellula", "luce", "calore"}


def _italian_number_words() -> dict:
    words = {"zero": 0, "uno": 1, "una": 1, "due": 2, "tre": 3,
             "quattro": 4, "cinque": 5, "sei": 6, "sette": 7,
             "otto": 8, "nove": 9, "dieci": 10, "undici": 11,
             "dodici": 12, "tredici": 13, "quattordici": 14,
             "quindici": 15, "sedici": 16, "diciassette": 17,
             "diciotto": 18, "diciannove": 19, "venti": 20,
             "trenta": 30, "quaranta": 40, "cinquanta": 50,
             "sessanta": 60, "settanta": 70, "ottanta": 80,
             "novanta": 90, "cento": 100}
    ones = {1: "uno", 2: "due", 3: "tre", 4: "quattro", 5: "cinque",
            6: "sei", 7: "sette", 8: "otto", 9: "nove"}
    # Compounds are one word; the tens vowel drops before uno/otto
    # (ventuno, ventotto) and tre keeps its accent (trentatre).
    for tens_word, tens in (("venti", 20), ("trenta", 30),
                            ("quaranta", 40), ("cinquanta", 50),
                            ("sessanta", 60), ("settanta", 70),
                            ("ottanta", 80), ("novanta", 90)):
        for one, one_word in ones.items():
            stem = tens_word[:-1] if one in (1, 8) else tens_word
            words[stem + one_word] = tens + one
    for hundreds, word in ((200, "duecento"), (300, "trecento"),
                           (400, "quattrocento"), (500, "cinquecento"),
                           (600, "seicento"), (700, "settecento"),
                           (800, "ottocento"), (900, "novecento")):
        words[word] = hundreds
    return words


ITALIAN_NUMBER_WORDS = _italian_number_words()
ITALIAN_NUMBER_SCALES = {"mille": 1000, "mila": 1000,
                         "milione": 1000000, "milioni": 1000000}


def replace_italian_number_words(text: str) -> str:
    """Replace Italian number-word sequences and spoken operators.

    "quindici per otto" = 15 * 8, "ventuno piu tre" = 21 + 3,
    "due mila trecento" = 2300; "per cento" is percent.
    The article una/uno is only read as 1 inside arithmetic, so
    "una funzione" stays a noun phrase.
    """
    text = text.replace(" per cento", " %")
    # Number words double as ordinary words (sei = "you are" and 6,
    # tre = 3); only read them as numbers in an arithmetic context,
    # otherwise "chi sei" would become "chi 6".
    if not any(op in text for op in
               (" per ", " piu ", " meno ", " diviso ", " %",
                "quanto", "calcola")):
        return text
    tokens = text.split()
    arithmetic = True
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if token in {"uno", "una"} and not arithmetic:
            out.append(tokens[i]); i += 1; continue
        if token in ITALIAN_NUMBER_WORDS or \
                token in ITALIAN_NUMBER_SCALES:
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word in ITALIAN_NUMBER_WORDS:
                    # cento multiplies a preceding digit word
                    # (due cento is written duecento, but be lenient).
                    if word == "cento" and current:
                        current *= 100
                    else:
                        current += ITALIAN_NUMBER_WORDS[word]
                elif word in ITALIAN_NUMBER_SCALES:
                    total += (current or 1) * ITALIAN_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) per (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) diviso (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) piu (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) meno (\d)", r"\1 - \2", result)
    return result


POLISH_ONLY = {
    "czesc", "dziekuje", "dzieki", "prosze", "przepraszam", "widzenia",
    "dobranoc", "stolica", "polska", "polski", "polskiego", "warszawa",
    "krakow", "gdansk", "wroclaw", "poznan", "szczecin", "lublin",
    "wyjasnij", "grawitacja", "fotosynteze", "fotosynteza", "roznica",
    "miedzy", "napisac", "funkcje", "mozesz", "umiesz", "potrafisz",
    "kim", "jestes", "nazywam", "nazywasz", "ile", "razy", "oblicz",
    "dlaczego", "gdzie", "kiedy", "ktory", "ktora", "jaka", "jakie",
    "czym", "czy", "sie", "masz", "jest", "kot", "pies", "ptak",
    "ssak", "ryba", "rekin", "zaba", "drzewo", "roslina", "kwiat",
    "woda", "ziemia", "slonce", "ksiezyc", "deszcz", "ogien", "tlen",
    "rzeka", "gora", "morze", "jezioro", "wyspa", "las", "ksiazka",
    "szkola", "miasto", "kraj", "samochod", "pociag", "samolot",
    "jedzenie", "chleb", "mleko", "czas", "dzien", "noc", "rok",
    "przyjaciel", "rodzina", "dziecko", "mezczyzna", "kobieta",
    "milosc", "prawda", "pytanie", "odpowiedz", "slowo", "zdanie",
    "liczba", "kolor", "muzyka", "piosenka", "mozg", "serce", "cialo",
    "energia", "cieplo", "swiatlo", "komorka", "atom", "elektrycznosc",
    "ewolucja", "planeta", "gwiazda", "organizm", "pszczola", "pajak",
    "sosna", "oko", "ucho", "skrzydlo", "kon", "krowa", "owca",
    "koza", "mysz", "wilk", "lis", "zajac", "niedzwiedz", "lew",
    "motyl", "mrowka", "wieloryb", "sowa", "orzel", "kaczka",
    "kura", "labedz", "pingwin", "zwierze", "czlowiek", "jezyk",
    "polsku", "angielsku", "slowacku", "znaczy", "mowi", "zapamietaj",
    "pamietasz", "przewiduj", "zrob", "utworz", "rozwiaz", "przelicz",
    "powoduje", "przyczyna", "znajduje", "dzisiaj", "jutro", "wczoraj",
    "godzina", "swietnie", "dokladnie", "jasne", "oczywiscie",
    "fantastycznie", "niesamowite", "idealnie", "kontynuuj", "przyklad",
    "naprawde", "wiecej", "slowacja", "czechy", "niemcy", "francja",
    "wlochy", "hiszpania", "wegry", "austria", "japonia", "chiny",
    "europa", "dunaj", "wisla", "odra", "tatry", "baltyk",
    "inteligentna", "inteligentny", "pomoc", "zdolnosci",
}
# Words shared with Slovak/Czech must not decide alone.
POLISH_ONLY -= {"fotosynteza", "energia", "atom", "planeta", "organizm",
                "europa", "ryba", "las", "noc", "rok", "czas", "muzyka",
                "kolor", "pomoc", "lew", "lis", "mysz", "oko", "ucho"}

POLISH_NUMBER_WORDS = {
    "zero": 0, "jeden": 1, "jedna": 1, "jedno": 1, "dwa": 2, "dwie": 2,
    "trzy": 3, "cztery": 4, "piec": 5, "szesc": 6, "siedem": 7,
    "osiem": 8, "dziewiec": 9, "dziesiec": 10, "jedenascie": 11,
    "dwanascie": 12, "trzynascie": 13, "czternascie": 14,
    "pietnascie": 15, "szesnascie": 16, "siedemnascie": 17,
    "osiemnascie": 18, "dziewietnascie": 19, "dwadziescia": 20,
    "trzydziesci": 30, "czterdziesci": 40, "piecdziesiat": 50,
    "szescdziesiat": 60, "siedemdziesiat": 70, "osiemdziesiat": 80,
    "dziewiecdziesiat": 90, "sto": 100, "dwiescie": 200,
    "trzysta": 300, "czterysta": 400, "piecset": 500, "szescset": 600,
    "siedemset": 700, "osiemset": 800, "dziewiecset": 900,
    # genitive forms used after percent/of: "15 procent z dwustu"
    "stu": 100, "dwustu": 200, "trzystu": 300, "czterystu": 400,
    "pieciuset": 500, "szesciuset": 600, "siedmiuset": 700,
    "osmiuset": 800, "dziewieciuset": 900,
}
POLISH_NUMBER_SCALES = {"tysiac": 1000, "tysiace": 1000,
                        "tysiecy": 1000, "milion": 1000000,
                        "miliony": 1000000, "milionow": 1000000}


def replace_polish_number_words(text: str) -> str:
    """Replace Polish number-word sequences and spoken operators.

    "pietnascie razy osiem" = 15 * 8, "dwadziescia piec plus trzy"
    = 25 + 3, "dwa tysiace trzysta" = 2300, "15 procent z dwustu"
    keeps the percent sign. Only in arithmetic context, so ordinary
    words (jeden = "one/a") are not turned into digits.
    """
    text = text.replace(" procent", " %")
    if not any(op in text for op in
               (" razy ", " plus ", " minus ", " podzielic ", " %",
                "ile", "oblicz")):
        return text
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if token in POLISH_NUMBER_WORDS or token in POLISH_NUMBER_SCALES:
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word in POLISH_NUMBER_WORDS:
                    current += POLISH_NUMBER_WORDS[word]
                elif word in POLISH_NUMBER_SCALES:
                    total += (current or 1) * POLISH_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) razy (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) podzielic przez (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) plus (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) minus (\d)", r"\1 - \2", result)
    return result


PORTUGUESE_ONLY = {
    "ola", "obrigado", "obrigada", "portugal", "lisboa", "porto",
    "quem", "onde", "fotossintese", "fazer", "chuva",
    "portugues", "portuguesa", "brasil", "brasileiro", "qual", "quais",
    "quanto", "quantos", "onde", "quando", "porque", "explica",
    "explicame", "gravidade", "fotossintese", "pinguim", "cao", "gato",
    "passaro", "mamifero", "peixe", "tubarao", "arvore", "flor",
    "agua", "terra", "sol", "lua", "casa", "escola", "livro",
    "cidade", "pais", "rio", "montanha", "amigo", "familia",
    "crianca", "homem", "mulher", "escreve", "funcao", "codigo",
    "lembra", "recorda", "compara", "diferenca", "entre", "significa",
    "podes", "quero", "preciso", "tambem", "hoje", "amanha", "ontem",
    "semana", "hora", "feliz", "grande", "pequeno", "novo", "bom",
    "rapido", "vermelho", "azul", "verde", "branco", "preto",
    "amarelo", "numeros", "palavra", "lingua", "ingles", "europa",
    "oceano", "coracao", "cerebro", "corpo", "energia", "luz",
    "calor", "eletricidade", "celula", "atomo", "oxigenio", "planeta",
    "estrela", "historia", "geografia", "matematica", "fisica",
    "quimica", "biologia", "ciencia", "conhecimento", "memoria",
    "raciocinio", "modelo", "inteligencia", "sistema", "projeto",
    "exemplo", "pergunta", "resposta", "verdade", "amor", "vida",
    "computador", "programa", "programacao", "erro", "soma",
    "subtrai", "multiplica", "divide", "vezes", "mais", "menos",
    "evolucao", "continente", "organismo", "abelha", "aranha",
    "pinheiro", "olho", "orelha", "asa", "cavalo", "vaca", "ovelha",
    "cabra", "rato", "lobo", "raposa", "coelho", "urso", "leao",
    "borboleta", "formiga", "baleia", "coruja", "aguia", "pato",
    "galinha", "cisne", "serpente", "ra", "elefante", "macaco",
    "tigre", "genial", "incrivel", "perfeito", "claro", "estas",
    "estou", "somos", "como", "chamas", "chamo", "adeus", "tchau",
    "bom", "boa", "noite", "tarde", "dia", "obrigado", "por",
    "favor", "desculpa", "lembras", "lembro", "preve", "prevê",
    "capital", "franca", "alemanha", "espanha", "italia", "japao",
    "china", "eslovaquia", "polonia", "ceu", "chuva", "neve",
    "vento", "fogo", "mar", "lago", "floresta", "praia", "deserto",
    "ilha", "ponte", "estrada", "carro", "comboio", "aviao",
    "navio", "bicicleta", "mercado", "loja", "banco", "museu",
    "teatro", "igreja", "castelo", "jardim", "cozinha", "quarto",
    "janela", "porta", "cadeira", "cama", "mesa", "mao", "cabeca",
    "sangue", "osso", "pele", "cabelo", "mae", "pai", "irma",
    "irmao", "filha", "filho", "avo", "bebe", "menina", "menino",
}
# Shared with Spanish/Italian/English: must not decide alone.
PORTUGUESE_ONLY -= {"italia", "qual", "quais", "quanto", "quantos", "quando",
                    "como", "capital", "animal", "europa", "sol", "casa",
                    "escola", "terra", "lua", "rio", "flor", "mar",
                    "sistema", "historia", "energia", "planeta",
                    "programa", "erro", "claro", "genial", "bom",
                    "dia", "como", "entre", "compara", "explica",
                    "significa", "quero", "grande", "novo", "verde",
                    "azul", "amor", "vida", "corpo", "luz", "calor",
                    "atomo", "celula", "ciencia", "memoria",
                    "inteligencia", "projeto", "exemplo", "pergunta",
                    "resposta", "verdade", "lingua", "palavra",
                    "numeros", "hora", "semana", "gato",
                    "peixe", "amigo", "familia", "homem", "mulher",
                    "livro", "cidade", "pais", "montanha", "arvore",
                    "agua", "neve", "ceu",
                    "lago", "deserto", "ilha", "ponte", "banco",
                    "museu", "teatro", "igreja", "castelo", "jardim",
                    "cozinha", "quarto", "janela", "porta", "mesa",
                    "mao", "cabeca", "sangue", "pele", "mae", "pai",
                    "irma", "irmao", "bebe", "coruja", "aguia",
                    "pato", "raposa", "urso", "leao", "tigre",
                    "macaco", "elefante", "serpente", "galinha",
                    "cisne", "abelha", "aranha", "olho", "asa",
                    "cavalo", "vaca", "ovelha", "cabra", "rato",
                    "lobo", "coelho", "borboleta", "formiga",
                    "baleia", "pinheiro", "continente", "organismo",
                    "evolucao", "oxigenio", "eletricidade",
                    "coracao", "cerebro", "oceano", "ingles",
                    "amarelo", "branco", "preto", "vermelho",
                    "rapido", "pequeno", "feliz", "tambem",
                    "preciso", "codigo", "funcao", "escreve",
                    "diferenca", "gravidade", "passaro",
                    "mamifero", "tubarao", "crianca", "modelo",
                    "raciocinio", "conhecimento", "quimica",
                    "biologia", "fisica", "matematica", "geografia",
                    "estrela", "porta"}

PORTUGUESE_NUMBER_WORDS = {
    "zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3,
    "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
    "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13,
    "catorze": 14, "quatorze": 14, "quinze": 15, "dezasseis": 16,
    "dezesseis": 16, "dezassete": 17, "dezessete": 17, "dezoito": 18,
    "dezanove": 19, "dezenove": 19, "vinte": 20, "trinta": 30,
    "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70,
    "oitenta": 80, "noventa": 90, "cem": 100, "cento": 100,
    "duzentos": 200, "duzentas": 200, "trezentos": 300,
    "trezentas": 300, "quatrocentos": 400, "quinhentos": 500,
    "seiscentos": 600, "setecentos": 700, "oitocentos": 800,
    "novecentos": 900,
}
PORTUGUESE_NUMBER_SCALES = {"mil": 1000, "milhao": 1000000,
                            "milhoes": 1000000}


def replace_portuguese_number_words(text: str) -> str:
    """Replace Portuguese number-word sequences and spoken operators.

    "quinze vezes oito" = 15 * 8, "vinte e cinco mais tres" = 28,
    "quinze por cento de duzentos" keeps the percent sign, "dois mil
    trezentos" = 2300. Only in arithmetic context, so the article
    um/uma is not turned into a digit in ordinary sentences.
    """
    text = text.replace(" por cento", " %")
    if not any(op in text for op in
               (" vezes ", " mais ", " menos ", " dividido ", " %",
                "quanto", "calcula")):
        return text
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if token in PORTUGUESE_NUMBER_WORDS or \
                token in PORTUGUESE_NUMBER_SCALES:
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word == "e" and j + 1 < len(tokens) and (
                        tokens[j + 1].strip(".,!?")
                        in PORTUGUESE_NUMBER_WORDS):
                    j += 1
                    continue
                if word in PORTUGUESE_NUMBER_WORDS:
                    current += PORTUGUESE_NUMBER_WORDS[word]
                elif word in PORTUGUESE_NUMBER_SCALES:
                    total += (current or 1) * PORTUGUESE_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) vezes (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) dividido por (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) mais (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) menos (\d)", r"\1 - \2", result)
    return result


# Dutch markers. Strong markers are distinctively Dutch in this
# language set; shared spellings (hallo/dank/procent/morgen/water/
# school/land/berg/vogel/kind/nacht/licht/energie/regen/pinguin,
# German/English/Polish lookalikes) must not decide alone, so they
# live in DUTCH_WEAK and only add a single bonus point when at least
# two weak Dutch function words occur together (het/een/van/ik/je/
# wat/de/en/dat/die ...). "was/is/in" are not decisive at all.
DUTCH_ONLY = {
    "hoe", "waar", "waarom", "welke", "welk", "hoeveel", "wanneer",
    "vandaag", "gisteren", "alsjeblieft", "dankjewel", "dankuwel",
    "graag", "wel", "welkom", "goedemorgen", "goedemiddag", "goedenavond",
    "goedenacht", "ziens", "doei", "dag", "hoofdstad", "nederland",
    "nederlands", "nederlandse", "amsterdam", "rotterdam", "utrecht",
    "eindhoven", "groningen", "maastricht", "haarlem", "arnhem",
    "zwolle", "leeuwarden", "flevoland", "drenthe", "overijssel",
    "gelderland", "zeeland", "limburg", "friesland", "brabant",
    "holland", "functie", "schrijf", "schrijven", "getallen", "getal",
    "optelt", "optellen", "bereken", "reken", "verschil", "tussen",
    "vergelijk", "verklaar", "uitleggen", "onthoud", "onthouden",
    "vertaal", "betekent", "veroorzaakt", "oorzaak", "officiele",
    "taal", "spreken", "spreekt", "keer", "kat", "hond", "vis",
    "paard", "boek", "huis", "stad", "rivier", "zee", "tijd",
    "geluid", "warmte", "zwaartekracht", "fotosynthese", "zon",
    "maan", "aarde", "hemel", "lucht", "vuur", "ijs", "zijn",
    "mijn", "jij", "wij", "bij", "vrij", "kijken", "blij", "groot",
    "mooi", "leuk", "geweldig", "precies", "natuurlijk", "misschien",
    "altijd", "nooit", "vaak", "soms", "maar", "omdat", "dus",
    "toen", "terwijl", "kun", "kunt", "kunnen", "wilt", "moet",
    "gaat", "komt", "doet", "doen", "zeg", "zegt", "weet", "weten",
    "denk", "vraag", "antwoord", "voorbeeld", "kennis", "geheugen",
    "wetenschap", "geschiedenis", "aardrijkskunde", "wiskunde",
    "natuurkunde", "scheikunde", "vrouw", "kinderen", "mannen",
    "vrouwen", "mensen", "vriend", "vriendin", "leraar", "engels",
    "duits", "frans", "spaans", "italiaans", "pools", "portugees",
    "slowaaks", "tsjechisch", "duitsland", "belgie", "frankrijk",
    "spanje", "italie", "polen", "slowakije", "tsjechie",
    "oostenrijk", "hongarije", "ligt", "bevindt", "zich", "ergens",
    "nergens", "hier", "daar", "links", "eerst", "daarna",
    "vervolgens", "ben", "bent", "heeft", "hebben", "wordt",
    "worden", "ga", "wil", "mag", "kan", "zou", "zouden", "dit",
    "deze", "hun", "haar", "jouw", "ons", "enz", "enzovoort",
    "bijvoorbeeld", "namelijk", "eigenlijk", "gewoon", "even",
    "toch", "best", "heel", "erg", "veel", "weinig", "meer",
    "minder", "meest", "alle", "elke", "ieder", "iemand", "niemand",
    "iets", "niets", "alles", "andere", "zelfde", "nieuwe",
    "oude", "jonge", "goede", "slechte", "eerste", "tweede",
    "derde", "laatste", "volgende", "vorige", "andere",
}
# Shared with German/English/Polish/French/Slovak: never decisive alone.
DUTCH_ONLY -= {"water", "school", "land", "berg", "boom", "vogel",
               "kind", "man", "nacht", "licht", "energie", "hallo",
               "dank", "procent", "morgen", "wie", "als", "klein",
               "familie", "biologie", "computer", "regen", "pinguin",
               "rechts", "student", "kan", "ga", "wil", "mag",
               "dit", "veel", "meer", "alle", "eerste", "tweede",
               "derde", "nieuwe", "oude", "jonge", "goede",
               "laatste", "volgende", "vorige", "andere", "heel",
               "best", "even", "toch", "erg"}
# een/het/ik are distinctively Dutch spellings (German ein/das/ich),
# and shared nouns (vogel/pinguin/regen/nacht/licht/land/berg) only
# corroborate: alone they tie with German and stay German, but with
# een/het they make "Is een pinguin een vogel?" Dutch, not German.
DUTCH_ONLY |= {"een", "het", "ik", "vogel", "pinguin", "regen",
               "nacht", "licht", "land", "berg"}
DUTCH_WEAK = {
    "van", "je", "wat", "de", "en", "of", "te",
    "dat", "die", "aan", "met", "voor", "door", "over", "onder",
    "naar", "op", "uit", "om", "als", "wie", "hallo", "dank",
    "procent", "morgen", "water", "school", "boom",
    "kind", "man", "energie",
    "rechts", "student", "klein", "familie", "biologie",
    "computer", "tot", "nu", "dan", "ook", "nog", "wel", "niet",
    "geen", "hij", "zij", "u", "was", "waren", "heb", "hebt",
    "maal", "gedeeld", "plus", "min",
}

DUTCH_NUMBER_WORDS = {
    "nul": 0, "een": 1, "twee": 2, "drie": 3, "vier": 4, "vijf": 5,
    "zes": 6, "zeven": 7, "acht": 8, "negen": 9, "tien": 10,
    "elf": 11, "twaalf": 12, "dertien": 13, "veertien": 14,
    "vijftien": 15, "zestien": 16, "zeventien": 17, "achttien": 18,
    "negentien": 19, "twintig": 20, "dertig": 30, "veertig": 40,
    "vijftig": 50, "zestig": 60, "zeventig": 70, "tachtig": 80,
    "negentig": 90, "honderd": 100,
}
DUTCH_NUMBER_SCALES = {"duizend": 1000, "miljoen": 1000000,
                       "miljard": 1000000000}
_DUTCH_ONES = {1: "een", 2: "twee", 3: "drie", 4: "vier", 5: "vijf",
               6: "zes", 7: "zeven", 8: "acht", 9: "negen"}
_DUTCH_TENS = {20: "twintig", 30: "dertig", 40: "veertig",
               50: "vijftig", 60: "zestig", 70: "zeventig",
               80: "tachtig", 90: "negentig"}
# Compound forms (eenentwintig, vijfentwintig, tweeentwintig with
# ë stripped) for typo protection; values are decomposed, not stored.
DUTCH_NUMBER_FORMS = {
    f"{one}en{tens}" for one in _DUTCH_ONES.values()
    for tens in _DUTCH_TENS.values()}


def _dutch_number_value(token: str) -> int | None:
    """Value of one Dutch number token, decomposing compounds.

    vijfentwintig = vijf+en+twintig, tweehonderd = twee*honderd,
    honderdvijfentwintig = honderd+vijfentwintig,
    tweeduizenddriehonderd = twee*duizend+driehonderd.
    """
    if token in DUTCH_NUMBER_WORDS:
        return DUTCH_NUMBER_WORDS[token]
    for scale_word, scale in (("miljoen", 1000000),
                              ("duizend", 1000)):
        if scale_word in token:
            left, _, right = token.partition(scale_word)
            left_value = _dutch_number_value(left) if left else 1
            right_value = _dutch_number_value(right) if right else 0
            if left_value is None or right_value is None:
                return None
            return left_value * scale + right_value
    if "honderd" in token:
        left, _, right = token.partition("honderd")
        left_value = _dutch_number_value(left) if left else 1
        right_value = _dutch_number_value(right) if right else 0
        if left_value is None or right_value is None or left_value > 9:
            return None
        return left_value * 100 + right_value
    match = re.fullmatch(
        r"(een|twee|drie|vier|vijf|zes|zeven|acht|negen)en"
        r"(twintig|dertig|veertig|vijftig|zestig|zeventig|"
        r"tachtig|negentig)", token)
    if match:
        return (DUTCH_NUMBER_WORDS[match.group(1)]
                + DUTCH_NUMBER_WORDS[match.group(2)])
    return None


def replace_dutch_number_words(text: str) -> str:
    """Replace Dutch number-word sequences and spoken operators.

    "twaalf keer acht" = 12 * 8, "vijfentwintig plus drie" = 28,
    "vijftien procent van tweehonderd" keeps the percent sign for
    the math pattern. Only in arithmetic context, so the article
    "een" is not read as 1 in ordinary sentences ("een functie").
    """
    text = text.replace(" procent", " %")
    if not any(op in text for op in
               (" keer ", " maal ", " plus ", " min ",
                " gedeeld ", " %", "hoeveel", "bereken", "reken")):
        return text
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if _dutch_number_value(token) is not None \
                or token in DUTCH_NUMBER_SCALES:
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                value = _dutch_number_value(word)
                if word == "honderd" and 0 < current < 100:
                    current *= 100  # "twee honderd" = 200
                elif value is not None:
                    current += value
                elif word in DUTCH_NUMBER_SCALES:
                    total += (current or 1) * DUTCH_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) gedeeld door (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) (?:keer|maal) (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) plus (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) min (\d)", r"\1 - \2", result)
    return result


# Russian markers (Cyrillic, ё normalized to е). Russian is the first
# Cyrillic language in the rotation; Ukrainian, Bulgarian, Serbian,
# Macedonian and Belarusian come later, so detection must not be a
# hard "Cyrillic = Russian" rule: distinctive letters and marker
# words of those languages are scored too (see detect_language), and
# Russian only wins on its own markers or as the supported-language
# default when no other Cyrillic language signals at all.
RUSSIAN_ONLY = {
    "привет", "здравствуйте", "здравствуй", "спасибо", "пожалуйста",
    "извините", "извини", "простите", "прости", "что", "как", "почему",
    "сколько", "где", "когда", "кто", "какой", "какая", "какое",
    "какие", "какого", "столица", "столицу", "россия", "россии",
    "россию", "русский", "русская", "русское", "русские", "русском",
    "русски", "москва", "москвы", "москве", "санкт", "петербург",
    "сибирь", "сибири", "байкал", "волга", "объясни", "объясните",
    "расскажи", "напиши", "напишите", "функция", "функцию", "функции",
    "запомни", "запомните", "переведи", "переведите", "значит",
    "означает", "разница", "разницу", "между", "сравни", "сравните",
    "вызывает", "причина", "причину", "сегодня", "завтра", "вчера",
    "умеешь", "можешь", "можете", "дела", "хорошо", "плохо", "пока",
    "свидания", "доброе", "утро", "вечер", "ночи", "собака", "собаку",
    "кошка", "кошку", "птица", "птицу", "пингвин", "пингвина",
    "фотосинтез", "фотосинтеза", "гравитация", "гравитацию", "дождь",
    "дождя", "вода", "воды", "земля", "земли", "солнце", "луна",
    "небо", "человек", "люди", "время", "день", "дня", "ночь",
    "неделя", "месяц", "год", "года", "язык", "языка", "слово",
    "слова", "вопрос", "ответ", "знание", "знания", "память",
    "компьютер", "программа", "программу", "код", "ошибка", "ошибку",
    "пример", "наука", "математика", "физика", "химия", "биология",
    "история", "география", "энергия", "свет", "тепло", "клетка",
    "атом", "кислород", "планета", "звезда", "животное", "млекопитающее",
    "рыба", "рыбу", "дерево", "цветок", "растение", "река", "реки",
    "гора", "горы", "море", "моря", "озеро", "остров", "лес", "город",
    "города", "страна", "страны", "книга", "школа", "дом", "дома",
    "друг", "семья", "ребенок", "мужчина", "женщина", "любовь",
    "правда", "жизнь", "работа", "деньги", "число", "числа", "чисел",
    "процент", "процента", "процентов", "умножить", "разделить",
    "вычисли", "посчитай", "реши", "составь", "план", "предскажи",
    "помнишь", "находится", "находятся", "расположен", "расположена",
    "официальный", "официальная", "является", "являются", "это",
    "очень", "тоже", "также", "только", "уже", "еще", "сейчас",
    "потом", "сначала", "вместе", "конечно", "наверное", "может",
    "хочу", "хочешь", "нужно", "надо", "можно", "нельзя", "знаю",
    "знаешь", "думаю", "думаешь", "люблю", "нравится", "грустно",
    "скучно", "интересно", "круто", "отлично", "здорово", "понятно",
    "анекдот", "шутку", "погода", "погоду", "устал", "устала",
    "глупая", "глупый", "умная", "умный", "живая", "чувства",
    "английски", "английский", "английском", "словацки",
    "франция", "франции", "германия", "германии", "словакия",
    "словакии", "чехия", "польша", "испания", "италия", "португалия",
    "нидерланды", "нидерландов", "япония", "китай", "украина",
    "беларусь", "казахстан", "европа", "европе", "париж", "лондон",
    "берлин", "варшава", "прага", "вена", "рим", "лиссабон",
    "братислава", "киев", "минск", "казань", "новосибирск",
    "екатеринбург", "владивосток", "красноярск", "самара", "омск",
    "челябинск", "уфа", "волгоград", "пермь", "воронеж", "саратов",
}
# Marker words of other Cyrillic languages (future rotation entries).
# They keep e.g. Ukrainian "привіт, як справи" or Bulgarian
# "благодаря" from being claimed as Russian just for the script.
UKRAINIAN_ONLY = {
    "привіт", "вітаю", "дякую", "будь", "ласка", "що", "як", "де",
    "коли", "чому", "скільки", "хто", "справи", "доброго", "ранку",
    "вечора", "дня", "добрий", "день", "вечір", "ранок", "добраніч",
    "побачення", "україна", "україни", "україні", "україну",
    "українська", "український", "українське", "українською",
    "англійською", "словацькою", "київ", "києва", "києві", "львів",
    "львова", "харків", "одеса", "дніпро", "розкажи", "поясни",
    "столиця", "столиці", "столицю", "мова", "мови", "мову",
    "офіційна", "офіційний", "яка", "який", "яке", "які", "якого",
    "таке", "знаходиться", "знаходяться", "розташований",
    "розташована", "сьогодні", "вчора", "добре", "погано", "можеш",
    "можете", "вмієш", "вмієте", "дуже", "треба", "можна", "можу",
    "хочу", "хочеш", "знаю", "знаєш", "думаю", "думаєш", "люблю",
    "подобається", "сумно", "нудно", "цікаво", "чудово", "зрозуміло",
    "жарт", "жарту", "втомився", "втомилася", "дурна", "дурний",
    "розумна", "розумний", "почуття", "місто", "міста", "країна",
    "країни", "річка", "річки", "острів", "ліс", "будинок", "сім'я",
    "дитина", "чоловік", "жінка", "кохання", "життя", "гроші",
    "відсоток", "відсотків", "відсотки", "помножити", "поділити",
    "обчисли", "порахуй", "розв'яжи", "склади", "передбач",
    "пам'ятаєш", "запам'ятай", "переклади", "означає", "значить",
    "різниця", "різницю", "між", "порівняй", "викликає", "причина",
    "причину", "напиши", "функція", "функцію", "функції", "простий",
    "проста", "скрипт", "додає", "додавати", "сума", "суму",
    "віднімає", "множить", "ділить", "найбільше", "найменше",
    "квадрат", "парне", "непарне", "перевертає", "довжину",
    "сортує", "пташка", "пташку", "пінгвін", "пінгвіна", "кішка",
    "кішки", "кішку", "кішкою", "собакою", "тварина", "ссавець",
    "людина", "люди", "риба", "рибу", "дерево", "рослина", "квітка",
    "гравітація", "гравітацію", "сонце", "місяць", "дощ", "дощу",
    "вогонь", "кисень", "небо", "комп'ютер", "фотосинтез",
    "фотосинтезу", "еволюція", "енергія", "тепло", "світло",
    "клітина", "атом", "планета", "зірка", "організм", "бджола",
    "павук", "око", "вухо", "крило", "кінь", "корова", "вівця",
    "коза", "миша", "вовк", "лисиця", "заєць", "ведмідь", "лев",
    "метелик", "мураха", "кит", "сова", "орел", "качка", "курка",
    "лебідь", "гора", "море", "озеро", "пустеля", "книга", "школа",
    "машина", "поїзд", "літак", "їжа", "хліб", "молоко", "час",
    "ніч", "рік", "друг", "питання", "відповідь", "слово",
    "речення", "число", "колір", "музика", "пісня", "правда",
    "франція", "франції", "німеччина", "німеччини", "словаччина",
    "словаччини", "чехія", "чехії", "польща", "польщі", "угорщина",
    "австрія", "італія", "іспанія", "португалія", "нідерланди",
    "нідерландів", "японія", "китай", "білорусь", "казахстан",
    "європа", "європи", "європі", "париж", "лондон", "берлін",
    "варшава", "прага", "відень", "рим", "лісабон", "братислава",
    "мінськ", "амстердам", "дністер", "дунай", "дніпра", "десна",
    "прип'ять", "південний", "буг", "сіверський", "донець",
    "карпати", "крим", "область", "області", "район", "регіон",
    "ще", "вже", "зараз", "потім", "спочатку", "разом", "звичайно",
    "напевно", "може", "тільки", "також", "теж", "дуже",
    "вибач", "вибачте", "пробач", "будь ласка", "дякую дуже",
    "круто", "супер", "вау", "точно", "ура", "клас",
    "як справи", "що робимо", "що робити", "сказати",
    "буде", "скажи",
}
BULGARIAN_ONLY = {
    # Run 17: full Bulgarian marker set. Words shared with
    # Russian/Ukrainian (столица, вода, как, вчера, можеш) stay
    # in the set but score less than distinctive ones in
    # _cyrillic_language; ъ (a vowel in Bulgarian, a rare hard
    # sign in Russian) corroborates.
    "благодаря", "здравей", "здравейте", "моля", "как", "си",
    "столица", "столицата", "българия", "български", "българският",
    "софия", "пловдив", "варна", "бургас", "русе", "вода", "земя",
    "слънце", "днес", "утре", "вчера", "добре", "куче", "котка",
    "птица", "колко", "защо", "къде", "кога", "кой", "коя", "кое",
    "кои", "какво", "какъв", "каква", "какви", "език", "езика",
    "обясни", "обяснете", "напиши", "напишете", "функция",
    "функцията", "която", "който", "което", "които", "събира",
    "изважда", "умножава", "дели", "числа", "числото", "прави",
    "можеш", "можете", "мога", "правиш", "правите", "искам",
    "искаш", "трябва", "знам", "знаеш", "мисля", "обичам",
    "харесва", "запомни", "запомнете", "разлика", "разликата",
    "между", "причинява", "причина", "причината", "означава",
    "значи", "преведи", "преведете", "официален", "официалният",
    "говорят", "говори", "намира", "намираме", "разположен",
    "разположена", "пингвин", "пингвинът", "фотосинтеза",
    "фотосинтезата", "гравитация", "гравитацията", "дъжд", "дъжда",
    "луна", "небе", "човек", "хора", "време", "ден", "нощ",
    "седмица", "месец", "година", "години", "месеци",
    "седмици", "дни", "деца", "приятели", "книги", "градове",
    "държави", "думи", "въпроси", "отговори", "правим",
    "времето", "дума", "въпрос", "отговор",
    "знание", "памет", "компютър", "програма", "код", "грешка",
    "пример", "наука", "математика", "физика", "химия",
    "биология", "история", "география", "енергия", "светлина",
    "топлина", "клетка", "атом", "кислород", "планета", "звезда",
    "животни", "животно", "бозайник", "риба", "дърво", "цвете",
    "растение", "река", "планина", "море", "езеро", "остров",
    "гора", "град", "държава", "книга", "училище", "къща",
    "приятел", "семейство", "дете", "мъж", "жена", "любов",
    "истина", "живот", "работа", "пари", "процент", "процента",
    "изчисли", "пресметни", "реши", "състави", "план", "предскажи",
    "помниш", "утро", "вечер", "довиждане", "чао", "мерси",
    "английски", "словашки", "руски", "украински", "немски",
    "френски", "испански", "италиански", "полски", "румънски",
    "унгарски", "чешки", "франция", "германия", "словакия",
    "чехия", "полша", "испания", "италия", "португалия",
    "япония", "китай", "украйна", "русия", "европа", "париж",
    "лондон", "берлин", "варшава", "прага", "виена", "рим",
    "лисабон", "братислава", "киев", "минск", "букурещ",
    "будапеща", "атина", "белград", "скопе", "дунав", "черно",
    "витоша", "рила", "пирин", "родопи", "стара", "планина",
    "мусала", "тракия", "добруджа", "мизия", "област", "община",
    "сравни", "сравнете", "разкажи", "разкажете", "казва",
    "казваш", "казвате", "чувстваш", "виц", "тъжен", "тъжна",
    "уморен", "уморена", "щастлив", "щастлива", "гладен",
    "гладна", "скучно", "интересно", "страхотно", "чудесно",
    "браво", "ужасно", "наистина", "още", "продължи", "съм",
    "сме", "сте", "със", "че", "като", "ще", "се", "да",
    "нула", "едно", "една", "един", "две", "три", "четири",
    "пет", "шест", "седем", "осем", "девет", "десет",
    "единадесет", "дванадесет", "тринадесет", "четиринадесет",
    "петнадесет", "шестнадесет", "седемнадесет", "осемнадесет",
    "деветнадесет", "двадесет", "тридесет", "четиридесет",
    "петдесет", "шестдесет", "седемдесет", "осемдесет",
    "деветдесет", "сто", "двеста", "триста", "четиристотин",
    "петстотин", "шестстотин", "седемстотин", "осемстотин",
    "деветстотин", "хиляда", "хиляди", "милион", "милиона",
    "милиони", "милиард", "плюс", "минус",
}
BULGARIAN_TRANSLIT_ONLY = {
    "zdravey", "zdraveyte", "blagodarya", "blagodaria",
    "dovizhdane", "stolicata", "balgariya", "mnogo",
}
SERBIAN_ONLY = {
    "хвала", "здраво", "молим", "како", "си", "шта", "где", "када",
    "зашто", "колико", "србија", "београд", "вода", "земља",
    "сунце", "данас", "сутра", "јуче", "добро", "пас", "мачка",
    "добар", "лепо", "хвала лепо",
    "птица", "језик", "главни", "град",
}
BELARUSIAN_ONLY = {
    "дзякуй", "прывітанне", "калі", "ласка", "што", "як", "дзе",
    "калі", "чаму", "колькі", "беларусь", "мінск", "вада", "зямля",
    "сонца", "сёння", "заўтра", "учора", "добра", "сабака", "кот",
    "птушка", "мова", "сталіца",
}
# Transliterated Russian (Latin keyboard) strong markers.
UKRAINIAN_TRANSLIT_ONLY = {
    "pryvit", "dyakuyu", "shcho", "stolycya", "ukrayina", "ukrayiny",
}
RUSSIAN_TRANSLIT_ONLY = {
    "privet", "spasibo", "pozhaluysta", "pozhalujsta", "horosho",
    "khorosho", "skolko", "pochemu", "obyasni", "napishi", "moskva",
    "rossiya", "zdravstvuyte", "segodnya", "sobaka", "koshka",
}

# Cyrillic -> Latin transliteration for keyword matching: a Russian
# template indexed under "москва" also matches a transliterated query
# "moskva" and vice versa (dual indexing, like German umlauts).
_CYRILLIC_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e",
    "ё": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "yu", "я": "ya",
    # Ukrainian/Bulgarian/Serbian letters, for completeness.
    "і": "i", "ї": "yi", "є": "ye", "ґ": "g", "ў": "u",
    "ђ": "dj", "ћ": "c", "џ": "dz", "ѕ": "dz", "ќ": "kj",
    "ѓ": "gj", "љ": "lj", "њ": "nj", "ј": "j",
}


def transliterate_cyrillic(text: str) -> str:
    """Transliterate Cyrillic to Latin: москва -> moskva,
    спасибо -> spasibo, щука -> shchuka. Latin text passes through
    normalized, so both spellings can be indexed side by side."""
    out = "".join(_CYRILLIC_TRANSLIT.get(c, c) for c in text.lower())
    return normalize(out)


def _cyrillic_language(text: str, tokens: set) -> str | None:
    """Language of a Cyrillic text by distinctive letters + markers.

    Returns None when the text has no Cyrillic. Ukrainian і/ї/є/ґ,
    Belarusian ў, Serbian/Macedonian ђ/ћ/џ/ѕ/ќ/ѓ/љ/њ/ј are letters
    Russian does not use; Russian ы/э/ё are letters Ukrainian,
    Bulgarian and Serbian do not use. Marker words break the ties
    that letters alone cannot (e.g. Bulgarian благодаря vs Russian
    спасибо). Only when no other Cyrillic language signals at all
    does Russian win as the supported-language default.
    """
    lowered = text.lower()
    if not any("\u0400" <= c <= "\u04ff" for c in lowered):
        return None
    scores = {
        "ru": len(tokens & RUSSIAN_ONLY)
        + 2 * min(sum(lowered.count(c) for c in "ыэё"), 3),
        "uk": len(tokens & UKRAINIAN_ONLY)
        + 3 * sum(lowered.count(c) for c in "іїєґ"),
        # Distinctive Bulgarian markers (not shared with Russian,
        # Ukrainian or Serbian) count double, and ъ corroborates:
        # it is a full vowel in Bulgarian (българия, дъжд) but a
        # rare hard sign in Russian and absent in Ukrainian.
        "bg": len(tokens & BULGARIAN_ONLY)
        + 2 * len(tokens & (BULGARIAN_ONLY - RUSSIAN_ONLY
                            - UKRAINIAN_ONLY - SERBIAN_ONLY))
        + min(lowered.count("ъ"), 3),
        "sr": len(tokens & SERBIAN_ONLY)
        + 3 * sum(lowered.count(c) for c in "ђћџѕќѓљњј"),
        "be": len(tokens & BELARUSIAN_ONLY)
        + 3 * lowered.count("ў"),
    }
    # Shared words (столица, вода, как) sit in several sets and must
    # not outweigh a distinctive greeting/thanks of another language.
    best = max(scores, key=lambda code: scores[code])
    if scores[best] > scores["ru"]:
        return best
    if scores["ru"] > 0:
        distinctive = {
            "uk": UKRAINIAN_ONLY, "bg": BULGARIAN_ONLY,
            "sr": SERBIAN_ONLY, "be": BELARUSIAN_ONLY,
        }
        for code, markers in distinctive.items():
            if scores[code] == scores["ru"] and \
                    tokens & (markers - RUSSIAN_ONLY):
                return code
    return "ru"


RUSSIAN_NUMBER_WORDS = {
    "ноль": 0, "нуля": 0, "один": 1, "одна": 1, "одно": 1,
    "одного": 1, "одной": 1, "два": 2, "две": 2, "двух": 2,
    "три": 3, "трех": 3, "четыре": 4, "четырех": 4, "пять": 5,
    "пяти": 5, "шесть": 6, "шести": 6, "семь": 7, "семи": 7,
    "восемь": 8, "восьми": 8, "девять": 9, "девяти": 9,
    "десять": 10, "десяти": 10, "одиннадцать": 11, "одиннадцати": 11,
    "двенадцать": 12, "двенадцати": 12, "тринадцать": 13,
    "тринадцати": 13, "четырнадцать": 14, "четырнадцати": 14,
    "пятнадцать": 15, "пятнадцати": 15, "шестнадцать": 16,
    "шестнадцати": 16, "семнадцать": 17, "семнадцати": 17,
    "восемнадцать": 18, "восемнадцати": 18, "девятнадцать": 19,
    "девятнадцати": 19, "двадцать": 20, "двадцати": 20,
    "тридцать": 30, "тридцати": 30, "сорок": 40, "сорока": 40,
    "пятьдесят": 50, "пятидесяти": 50, "шестьдесят": 60,
    "шестидесяти": 60, "семьдесят": 70, "семидесяти": 70,
    "восемьдесят": 80, "восьмидесяти": 80, "девяносто": 90,
    "девяноста": 90, "сто": 100, "ста": 100, "двести": 200,
    "двухсот": 200, "триста": 300, "трехсот": 300,
    "четыреста": 400, "четырехсот": 400, "пятьсот": 500,
    "пятисот": 500, "шестьсот": 600, "шестисот": 600,
    "семьсот": 700, "семисот": 700, "восемьсот": 800,
    "восьмисот": 800, "девятьсот": 900, "девятисот": 900,
}
RUSSIAN_NUMBER_SCALES = {
    "тысяча": 1000, "тысячи": 1000, "тысяч": 1000, "тысячу": 1000,
    "миллион": 1000000, "миллиона": 1000000, "миллионов": 1000000,
    "миллиард": 1000000000, "миллиарда": 1000000000,
    "миллиардов": 1000000000,
}


def replace_russian_number_words(text: str) -> str:
    """Replace Russian number-word sequences and spoken operators.

    Compounds accumulate: "двадцать пять" = 25, "сто двадцать пять"
    = 125, "две тысячи триста" = 2300. Oblique forms work too:
    "пятнадцать процентов от двухсот" keeps the percent sign for the
    math pattern. "умножить на" / "разделить на" are operators.
    Only in arithmetic context, so "один" as a pronoun ("один из
    них") is not turned into a digit in ordinary sentences.
    """
    text = re.sub(r"\bпроцент(?:а|ов)?\b", "%", text)
    if not any(op in text for op in
               ("умножить", "разделить", "плюс", "минус", "%",
                "сколько", "вычисли", "посчитай", "рассчитай",
                "чему равно")):
        return text
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if token in RUSSIAN_NUMBER_WORDS or \
                token in RUSSIAN_NUMBER_SCALES:
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word in RUSSIAN_NUMBER_WORDS:
                    current += RUSSIAN_NUMBER_WORDS[word]
                elif word in RUSSIAN_NUMBER_SCALES:
                    total += (current or 1) * RUSSIAN_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) умножить на (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) умноженное на (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) разделить на (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) делить на (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) плюс (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) минус (\d)", r"\1 - \2", result)
    # Colloquial "пять на пять" = 5 * 5, only between digits.
    result = re.sub(r"(\d) на (\d)", r"\1 * \2", result)
    return result



# Ukrainian number words (run 11), incl. oblique forms used after
# відсотків від / помножити на: двохсот, п'яти, трьох. Apostrophe
# forms (п'ять, дев'ять, п'ятнадцять) are kept as written.
UKRAINIAN_NUMBER_WORDS = {
    "нуль": 0, "нуля": 0, "один": 1, "одна": 1, "одне": 1,
    "одного": 1, "однієї": 1, "два": 2, "дві": 2, "двох": 2,
    "три": 3, "трьох": 3, "чотири": 4, "чотирьох": 4,
    "п'ять": 5, "п'яти": 5, "шість": 6, "шести": 6,
    "сім": 7, "семи": 7, "вісім": 8, "восьми": 8,
    "дев'ять": 9, "дев'яти": 9, "десять": 10, "десяти": 10,
    "одинадцять": 11, "одинадцяти": 11, "дванадцять": 12,
    "дванадцяти": 12, "тринадцять": 13, "тринадцяти": 13,
    "чотирнадцять": 14, "чотирнадцяти": 14,
    "п'ятнадцять": 15, "п'ятнадцяти": 15,
    "шістнадцять": 16, "шістнадцяти": 16,
    "сімнадцять": 17, "сімнадцяти": 17,
    "вісімнадцять": 18, "вісімнадцяти": 18,
    "дев'ятнадцять": 19, "дев'ятнадцяти": 19,
    "двадцять": 20, "двадцяти": 20, "тридцять": 30,
    "тридцяти": 30, "сорок": 40, "сорока": 40,
    "п'ятдесят": 50, "п'ятдесяти": 50,
    "шістдесят": 60, "шістдесяти": 60,
    "сімдесят": 70, "сімдесяти": 70,
    "вісімдесят": 80, "вісімдесяти": 80,
    "дев'яносто": 90, "дев'яноста": 90,
    "сто": 100, "ста": 100, "двісті": 200, "двохсот": 200,
    "триста": 300, "трьохсот": 300, "чотириста": 400,
    "чотирьохсот": 400, "п'ятсот": 500, "п'ятисот": 500,
    "шістсот": 600, "шестисот": 600, "сімсот": 700,
    "семисот": 700, "вісімсот": 800, "восьмисот": 800,
    "дев'ятсот": 900, "дев'ятисот": 900,
}
UKRAINIAN_NUMBER_SCALES = {
    "тисяча": 1000, "тисячі": 1000, "тисяч": 1000, "тисячу": 1000,
    "мільйон": 1000000, "мільйона": 1000000, "мільйонів": 1000000,
    "мільярд": 1000000000, "мільярда": 1000000000,
    "мільярдів": 1000000000,
}


def replace_ukrainian_number_words(text: str) -> str:
    """Replace Ukrainian number-word sequences and spoken operators.

    Compounds accumulate: "двадцять п'ять" = 25, "сто двадцять п'ять"
    = 125, "дві тисячі триста" = 2300. Oblique forms work too:
    "п'ятнадцять відсотків від двохсот" keeps the percent sign for
    the math pattern. Only in arithmetic context, so "один" as a
    pronoun ("один з них") is not turned into a digit.
    """
    text = re.sub(r"\bвідсот(?:ок|ки|ків)\b", "%", text)
    if not any(op in text for op in
               ("помножити", "поділити", "плюс", "мінус", "%",
                "скільки", "обчисли", "порахуй", "розрахуй",
                "чому дорівнює")):
        return text
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i].strip(".,!?")
        if token in UKRAINIAN_NUMBER_WORDS or \
                token in UKRAINIAN_NUMBER_SCALES:
            total, current, j = 0, 0, i
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word in UKRAINIAN_NUMBER_WORDS:
                    current += UKRAINIAN_NUMBER_WORDS[word]
                elif word in UKRAINIAN_NUMBER_SCALES:
                    total += (current or 1) * UKRAINIAN_NUMBER_SCALES[word]
                    current = 0
                else:
                    break
                j += 1
            out.append(str(total + current))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) помножити на (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) помножене на (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) поділити на (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) ділити на (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) плюс (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) мінус (\d)", r"\1 - \2", result)
    # Colloquial "п'ять на п'ять" = 5 * 5, only between digits.
    result = re.sub(r"(\d) на (\d)", r"\1 * \2", result)
    return result


# Bulgarian number words (run 17), incl. the hundreds as single
# words (двеста, триста, четиристотин...) and the "и" joiner
# (двадесет и едно = 21, сто двадесет и пет = 125).
BULGARIAN_NUMBER_WORDS = {
    "нула": 0, "едно": 1, "един": 1, "една": 1, "две": 2,
    "два": 2, "три": 3, "четири": 4, "пет": 5, "шест": 6,
    "седем": 7, "осем": 8, "девет": 9, "десет": 10,
    "единадесет": 11, "дванадесет": 12, "тринадесет": 13,
    "четиринадесет": 14, "петнадесет": 15, "шестнадесет": 16,
    "седемнадесет": 17, "осемнадесет": 18, "деветнадесет": 19,
    "двадесет": 20, "тридесет": 30, "четиридесет": 40,
    "петдесет": 50, "шестдесет": 60, "седемдесет": 70,
    "осемдесет": 80, "деветдесет": 90, "сто": 100,
    "двеста": 200, "триста": 300, "четиристотин": 400,
    "петстотин": 500, "шестстотин": 600, "седемстотин": 700,
    "осемстотин": 800, "деветстотин": 900,
}
BULGARIAN_NUMBER_SCALES = {
    "хиляда": 1000, "хиляди": 1000, "милион": 1000000,
    "милиона": 1000000, "милиони": 1000000,
    "милиард": 1000000000, "милиарда": 1000000000,
    "милиарди": 1000000000,
}


def bulgarian_number_value(phrase: str) -> int | None:
    """Value of a Bulgarian number phrase, incl. compounds.

    "двадесет и едно" = 21, "сто двадесет и пет" = 125,
    "две хиляди триста" = 2300, "два милиона" = 2000000.
    The "и" (and) joins tens/scales to the following ones.
    """
    tokens = [t.strip(".,!?") for t in phrase.lower().split()]
    if not tokens:
        return None
    total, current, seen = 0, 0, False
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "и":
            if not seen or i + 1 >= len(tokens):
                return None
            i += 1
            continue
        if tok in BULGARIAN_NUMBER_WORDS:
            current += BULGARIAN_NUMBER_WORDS[tok]
            seen = True
        elif tok in BULGARIAN_NUMBER_SCALES:
            total += max(current, 1) * BULGARIAN_NUMBER_SCALES[tok]
            current = 0
            seen = True
        else:
            return None
        i += 1
    return total + current if seen else None


def replace_bulgarian_number_words(text: str) -> str:
    """Bulgarian spoken math -> digits.

    "колко прави петнадесет по осем" -> "колко прави 15 * 8";
    "двадесет и едно плюс девет" -> "21 + 9";
    "петнадесет процента от двеста" -> "15 % от 200".
    Only in arithmetic context, so "едно куче" (one dog) and
    "две числа" in a code request stay words. "по" is the
    multiplication operator only between digits.
    """
    arithmetic = any(op in text for op in (
        " плюс ", " минус ", " по ", "умножено", "разделено",
        "процента", "процент", "%", "колко прави", "колко е",
        "изчисли", "пресметни", "равно"))
    if not arithmetic:
        return text
    text = re.sub(r"\bпроцент(?:а|и)?\b", "%", text)
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        bare = tokens[i].strip(".,!?")
        if bare in BULGARIAN_NUMBER_WORDS or \
                bare in BULGARIAN_NUMBER_SCALES:
            j = i
            phrase = []
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word in BULGARIAN_NUMBER_WORDS or \
                        word in BULGARIAN_NUMBER_SCALES or \
                        (word == "и" and j + 1 < len(tokens)
                         and tokens[j + 1].strip(".,!?")
                         in BULGARIAN_NUMBER_WORDS):
                    phrase.append(word)
                    j += 1
                else:
                    break
            value = bulgarian_number_value(" ".join(phrase))
            if value is None:
                out.append(tokens[i])
                i += 1
            else:
                out.append(str(value))
                i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) умножено по (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) разделено на (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) делено на (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) плюс (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) минус (\d)", r"\1 - \2", result)
    result = re.sub(r"(\d) по (\d)", r"\1 * \2", result)
    return result


# Filler / slang (run 11, Andrej's "TRY TO ANSWER, NOT IDK" bug):
# "hm ok in python print (\"hello\") prints hello cool right?" used
# to end in honest-unknown about "hm". Filler words carry tone, not
# topic: they are stripped before intent matching, and known slang
# has a stored meaning so "hm means thinking" / "what does lol
# mean" / "čo znamená hm" are answered, never unknown.
# Hungarian (run 12): distinctive markers (diacritics-less). Shared
# forms (a/az/is/el/en/te/mi) are deliberately excluded so they can
# never decide the language alone; o/ő/ű letters corroborate.
HUNGARIAN_ONLY = {
    "szia", "sziasztok", "koszonom", "kerlek", "hogy", "vagy",
    "mennyi", "magyar", "magyarorszag", "magyarorszagon",
    "magyarorszagot", "budapest", "budapesten", "fovaros",
    "fovarosa", "mit", "miert", "mikor", "hol", "milyen",
    "magyarazd", "magyaraz", "ird", "irj", "fuggveny", "fuggvenyt",
    "szamologep", "szamologepet", "jatek", "jatekot", "kutya",
    "macska", "pingvin", "gravitacio", "fotoszintezis", "viz",
    "fold", "nap", "hold", "eso", "tuz", "oxigen", "nyelv",
    "nyelve", "hivatalos", "beszelnek", "mondjak", "angolul",
    "magyarul", "szlovakul", "jegyezd", "emlekszel", "tervet",
    "keszits", "josold", "oko zza", "okozza", "okoz", "jelenti",
    "jelent", "szamold", "oldd", "egyenletet", "valts", "mennyit",
    "kettő", "ketto", "harom", "negy", "ot", "hat", "het",
    "nyolc", "kilenc", "tiz", "tizenot", "husz", "szaz", "ezer",
    "szazaleka", "szor", "osztva", "plusz", "minusz", "meg",
    "viszontlatasra", "jo", "reggelt", "estet", "ejszakat",
    "napot", "vagyok", "vagyunk", "vagytok", "vannak", "szeretlek",
    "szomoru", "faradt", "boldog", "viccet", "meselj", "erdekeset",
    "balaton", "duna", "tisza", "debrecen", "szeged", "miskolc",
    "pecs", "gyor", "szlovakia", "szlovak", "csehorszag",
    "nemetorszag", "franciaorszag", "olaszorszag", "spanyolorszag",
    "lengyelorszag", "ausztria", "romania", "ukrajna", "horvatorszag",
    "szerbia", "madar", "emlos", "allat", "hal", "fa",
    "virag", "hegy", "folyo", "to", "tenger", "sziget", "erdo",
    "konyv", "iskola", "haz", "varos", "orszag", "auto", "vonat",
    "repulo", "kenyer", "tej", "sziv", "agy", "test", "energia",
    "feny", "ho", "sejt", "atom", "elektromossag", "evolucio",
    "bolygo", "csillag", "meh", "pok", "szem", "ful", "lo",
    "tehen", "juh", "kecske", "eger", "farkas", "roka", "medve",
    "oroszlán", "oroszlan", "pillango", "hangya", "bagoly", "sas",
    "kacsa", "csirke", "kigyó", "kigyo", "beka", "capa", "elefant",
    "majom", "tigris", "zsiraf", "zebra", "krokodil", "teknos",
    "osszead", "osszeadni", "kivon", "szoroz", "oszt", "negyzet",
    "kob", "paros", "paratlan", "fordit", "hossz", "szamok",
    "szam", "szamot", "szamok", "mondjak", "mondja", "ket", "szamitsd", "szamold", "hany",
    "ora", "ma", "holnap", "tegnap", "het", "ev", "ido", "ejjel",
    "reggel", "este", "delutan", "koszi", "bocsanat", "elnezest",
    "segits", "segitseg", "tudsz", "tud", "akarok", "kell",
    "szeretnek", "csinaljunk", "csinalj", "legy", "szives",
}
HUNGARIAN_ONLY.discard("oko zza")
# Short forms that are also ordinary English/other-language words
# must never decide Hungarian alone ("make a plan to build an app"
# was claimed by hu "to" = lake).
HUNGARIAN_ONLY -= {"to", "ho", "fa", "lo", "eg", "nap", "hold",
                   "fold", "hat", "hal", "dal", "szo", "ev", "jo",
                   "meg", "ot", "ki", "be", "le", "el", "a", "az"}

_HU_ONES = {"nulla": 0, "egy": 1, "ketto": 2, "ket": 2, "harom": 3,
            "negy": 4, "ot": 5, "hat": 6, "het": 7, "nyolc": 8,
            "kilenc": 9}
_HU_TEENS = {"tiz": 10, "tizenegy": 11, "tizenketto": 12,
             "tizenket": 12, "tizenharom": 13, "tizennegy": 14,
             "tizenot": 15, "tizenhat": 16, "tizenhet": 17,
             "tizennyolc": 18, "tizenkilenc": 19}
_HU_TENS = {"husz": 20, "harminc": 30, "negyven": 40, "otven": 50,
            "hatvan": 60, "hetven": 70, "nyolcvan": 80,
            "kilencven": 90}
# huszon- is the combining form of husz before ones (huszonot=25).
_HU_TENS_PREFIX = {"huszon": 20, "harminc": 30, "negyven": 40,
                   "otven": 50, "hatvan": 60, "hetven": 70,
                   "nyolcvan": 80, "kilencven": 90}


def hungarian_number_value(token: str) -> int | None:
    """Value of one Hungarian number word, incl. compounds.

    Hungarian writes compounds as one word: huszonot (25),
    szazhuszonot (125), ketszazharminc (230), ezerketszaz (1200),
    ketmillio (2000000). Decomposition is recursive over the
    scales millio > ezer > szaz, then tens/teens/ones.
    """
    token = token.strip(".,!?")
    if token in _HU_ONES:
        return _HU_ONES[token]
    if token in _HU_TEENS:
        return _HU_TEENS[token]
    if token in _HU_TENS:
        return _HU_TENS[token]
    for scale_word, scale in (("millio", 1000000), ("ezer", 1000),
                              ("szaz", 100)):
        idx = token.find(scale_word)
        if idx >= 0:
            head, tail = token[:idx], token[idx + len(scale_word):]
            head_value = hungarian_number_value(head) if head else 1
            if head_value is None or head_value >= 1000:
                return None
            tail_value = hungarian_number_value(tail) if tail else 0
            if tail_value is None or tail_value >= scale:
                return None
            return head_value * scale + tail_value
    for prefix, tens in _HU_TENS_PREFIX.items():
        if token.startswith(prefix) and len(token) > len(prefix):
            rest = hungarian_number_value(token[len(prefix):])
            if rest is not None and 1 <= rest <= 9:
                return tens + rest
            return None
    return None


def replace_hungarian_number_words(text: str) -> str:
    """Hungarian spoken math -> digits.

    "mennyi ketto meg harom" -> "mennyi 2 + 3";
    "tizenot szor nyolc" -> "15 * 8";
    "tizenot szazaleka ketszaznak" -> "15 % 200" (percent-of);
    "huszonot meg ot" -> "25 + 5". A lone "egy" is also the
    indefinite article, so it only becomes 1 inside arithmetic.
    """
    # Percent-of: "15 szazaleka 200-nak/nek" -> "15 % 200".
    text = re.sub(r"szazaleka?\s+", "% ", text)
    text = re.sub(r"(\d)(?:nak|nek)\b", r"\1", text)
    tokens = text.split()
    # "meg" is also a verbal prefix (jegyezd meg = remember), so
    # arithmetic needs an operator AND another number word besides
    # the article-like egy.
    arithmetic = any(t.strip(".,!?") in
                     {"meg", "plusz", "minusz", "szor", "osztva", "%"}
                     for t in tokens) and any(
                     hungarian_number_value(t.strip(".,!?")) is not None
                     and t.strip(".,!?") != "egy" for t in tokens)
    out: list[str] = []
    for tok in tokens:
        bare = tok.strip(".,!?")
        value = hungarian_number_value(bare)
        if value is None and bare.endswith(("nak", "nek")):
            value = hungarian_number_value(bare[:-3])
        if value is not None and (bare != "egy" or arithmetic):
            out.append(str(value))
        else:
            out.append(tok)
    result = " ".join(out)
    result = re.sub(r"(\d) (?:meg|plusz) (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) minusz (\d)", r"\1 - \2", result)
    result = re.sub(r"(\d) szor (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) osztva (\d)", r"\1 / \2", result)
    return result


# Romanian (run 13): distinctive markers (diacritics-less). Shared
# Romance/English homographs (salut is also French, este/casa/luna/
# mare/care/sat/cap are Spanish/Italian/English words) are kept out
# or handled by scoring so they never decide Romanian alone against
# a clearer other-language signal; \u0103/\u0219/\u021b letters
# corroborate strongly in detect_language.
ROMANIAN_ONLY = {
    "multumesc", "multumim", "buna", "dimineata", "seara", "ziua",
    "noapte", "revedere", "romaniei", "bucuresti", "bucurestiul",
    "roman", "romana", "romaneste", "engleza", "slovaca", "maghiara",
    "faci", "esti", "suntem", "sunteti", "cata", "cati", "cate",
    "fotosinteza", "fotosintezei", "pinguin", "pinguinul", "caine",
    "cainele", "pisica", "pasare", "pasarea", "mamifer", "apa",
    "pamant", "pamantul", "soare", "soarele", "ploaie", "ploaia",
    "foc", "focul", "limba", "limbii", "oficiala", "vorbesc",
    "vorbeste", "spune", "spuneti", "inseamna", "diferenta",
    "dintre", "provoaca", "cauza", "retine", "aminteste", "scrie",
    "functie", "functia", "numere", "numarul", "aduna", "adune",
    "calculeaza", "impartit", "inmultit", "suta", "astazi",
    "saptamana", "imi", "scuze", "ajutor", "poti", "puteti", "stii",
    "vrei", "vreau", "trebuie", "putin", "frumos", "frumoasa",
    "oras", "orasul", "tara", "tarii", "munte", "muntele", "lac",
    "lacul", "insula", "padure", "padurea", "carte", "cartea",
    "scoala", "prieten", "prietenul", "familie", "familia", "copil",
    "copilul", "barbat", "femeie", "dragoste", "adevar", "intrebare",
    "raspuns", "cuvant", "cuvantul", "propozitie", "culoare",
    "muzica", "cantec", "inima", "creier", "corp", "ochi", "mana",
    "sange", "lumina", "celula", "electricitate", "evolutie",
    "stea", "istorie", "geografie", "stiinta", "cunostinte",
    "memorie", "rationament", "inteligenta", "exemplu", "problema",
    "cluj", "timisoara", "iasi", "constanta", "craiova", "brasov",
    "galati", "ploiesti", "oradea", "dunarea", "mures", "siret",
    "carpatii", "transilvania", "muntenia", "oltenia", "banat",
    "dobrogea", "maramures", "bucovina", "judet", "judetul",
    "comuna", "strada", "pod", "tren", "masina", "paine", "lapte", "afla",
    "branza", "cal", "vaca", "oaie", "porc", "gaina", "rata",
    "sarpe", "fluture", "albina", "furnica", "paianjen", "lup",
    "vulpe", "urs", "soarece", "maimuta", "bufnita", "vultur",
    "rechin", "broasca", "balena", "delfin", "tigru", "leu",
    "girafa", "testoasa", "iepure", "veverita", "arici", "cerb",
    "caprioara", "mistret", "randunica", "barza", "corb",
    "porumbel", "vrabie", "gravitatia", "gravitatie", "oxigen",
    "oxigenul", "energia", "calculatorul", "programul", "codul",
    "greseala", "slovac", "maghiar", "ungaria", "ungariei",
    "slovacia", "slovaciei", "cehia", "germania", "franta",
    "frantei", "italiei", "spania", "spaniei",
    "portugalia", "olanda", "ucraina",
    "europei",
    "budapesta", "viena", "varsovia",
    "berlinul", "parisul", "londra", "lisabona",
    "doua", "trei", "patru", "cinci",
    "sase", "sapte", "opt", "noua", "zece", "unsprezece",
    "doisprezece", "treisprezece", "paisprezece", "cincisprezece",
    "saisprezece", "saptesprezece", "optsprezece", "nouasprezece",
    "douazeci", "treizeci", "patruzeci", "cincizeci", "saizeci",
    "saptezeci", "optzeci", "nouazeci", "sute", "mii", "milioane",
    "miliarde", "ori", "salut",
}
# "salut" is also French: it may corroborate Romanian (with the
# greeting patterns) but detect_language scores it below a clear
# French signal; see the fr/ro tie handling there.

ROMANIAN_NUMBER_WORDS = {
    "zero": 0, "unu": 1, "una": 1, "doi": 2, "doua": 2,
    "trei": 3, "patru": 4, "cinci": 5, "sase": 6, "sapte": 7,
    "opt": 8, "noua": 9, "zece": 10, "unsprezece": 11,
    "doisprezece": 12, "douasprezece": 12, "treisprezece": 13,
    "paisprezece": 14, "cincisprezece": 15, "saisprezece": 16,
    "saptesprezece": 17, "optsprezece": 18, "nouasprezece": 19,
    "douazeci": 20, "treizeci": 30, "patruzeci": 40,
    "cincizeci": 50, "saizeci": 60, "saptezeci": 70,
    "optzeci": 80, "nouazeci": 90,
}
ROMANIAN_NUMBER_SCALES = {
    "suta": 100, "sute": 100, "mie": 1000, "mii": 1000,
    "milion": 1000000, "milioane": 1000000,
    "miliard": 1000000000, "miliarde": 1000000000,
}
# un/o are the indefinite article as often as the number 1.
_RO_ARTICLE_ONES = {"un": 1, "o": 1}


def romanian_number_value(phrase: str) -> int | None:
    """Value of a Romanian number phrase, incl. compounds.

    "douazeci si unu" = 21, "o suta douazeci si cinci" = 125,
    "doua sute treizeci" = 230, "o mie doua sute" = 1200,
    "doua milioane" = 2000000. The "si" (and) joins tens/scales
    to the following ones; a bare article (un/o) counts as 1
    only inside a scale phrase ("o suta").
    """
    tokens = [t.strip(".,!?") for t in phrase.lower().split()]
    if not tokens:
        return None
    total, current, seen = 0, 0, False
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "si":
            if not seen or i + 1 >= len(tokens):
                return None
            i += 1
            continue
        if tok in ROMANIAN_NUMBER_WORDS:
            current += ROMANIAN_NUMBER_WORDS[tok]
            seen = True
        elif tok in ROMANIAN_NUMBER_SCALES:
            scale = ROMANIAN_NUMBER_SCALES[tok]
            if scale == 100:
                current = max(current, 1) * 100
            else:
                total += max(current, 1) * scale
                current = 0
            seen = True
        elif tok in _RO_ARTICLE_ONES and i + 1 < len(tokens) \
                and tokens[i + 1] in ROMANIAN_NUMBER_SCALES:
            current += 1
            seen = True
        else:
            return None
        i += 1
    return total + current if seen else None


def replace_romanian_number_words(text: str) -> str:
    """Romanian spoken math -> digits.

    "cat fac cincisprezece ori opt" -> "cat fac 15 * 8";
    "douazeci si unu plus noua" -> "21 + 9";
    "cincisprezece la suta din doua sute" -> "15 % 200".
    Only in arithmetic context, so "o noua functie" (a new
    function) and "doua numere" in a code request stay words.
    """
    arithmetic = any(op in text for op in (
        " plus ", " minus ", " ori ", "impartit", "inmultit",
        "la suta", "%", "cat fac", "cat este", "cat e ",
        "calculeaza", "egal"))
    if not arithmetic:
        return text
    text = re.sub(r"\bla suta din\b", "%", text)
    text = re.sub(r"\bprocent din\b", "%", text)
    tokens = text.split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        bare = tokens[i].strip(".,!?")
        if bare in ROMANIAN_NUMBER_WORDS or \
                bare in ROMANIAN_NUMBER_SCALES or \
                (bare in _RO_ARTICLE_ONES and i + 1 < len(tokens)
                 and tokens[i + 1].strip(".,!?")
                 in ROMANIAN_NUMBER_SCALES):
            j = i
            phrase = []
            while j < len(tokens):
                word = tokens[j].strip(".,!?")
                if word in ROMANIAN_NUMBER_WORDS or \
                        word in ROMANIAN_NUMBER_SCALES or \
                        word in _RO_ARTICLE_ONES or \
                        (word == "si" and j + 1 < len(tokens)
                         and tokens[j + 1].strip(".,!?")
                         in ROMANIAN_NUMBER_WORDS):
                    phrase.append(word)
                    j += 1
                else:
                    break
            value = romanian_number_value(" ".join(phrase))
            if value is None:
                out.append(tokens[i])
                i += 1
            else:
                out.append(str(value))
                i = j
        else:
            out.append(tokens[i])
            i += 1
    result = " ".join(out)
    result = re.sub(r"(\d) inmultit cu (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) ori (\d)", r"\1 * \2", result)
    result = re.sub(r"(\d) impartit la (\d)", r"\1 / \2", result)
    result = re.sub(r"(\d) plus (\d)", r"\1 + \2", result)
    result = re.sub(r"(\d) minus (\d)", r"\1 - \2", result)
    return result



FILLER_WORDS = {
    "hm", "hmm", "hmmm", "mhm", "uh", "um", "er", "ok", "okay",
    "lol", "haha", "hahaha", "btw", "pls", "plz", "please",
    "cool", "right", "yeah", "yep", "nah", "nope", "hej", "hey",
    "prosim", "prosím", "teda", "vlastne", "proste", "no", "tak",
    "хм", "ок", "ну", "типу", "коротше", "ось",
}
# Leading-only fillers (content words elsewhere in the sentence).
_LEADING_FILLERS = {"well", "so", "actually", "like",
                    "takze", "takže"}


def strip_fillers(text: str) -> str:
    """Remove filler/slang tone words, keeping the content.

    "hm ok in python print hello cool right" -> "in python print
    hello". Returns the original text when everything is filler
    (a bare "hm"/"ok cool" is a reaction, handled by the caller).
    """
    tokens = text.split()
    kept = [t for t in tokens
            if t.strip(".,!?") not in FILLER_WORDS]
    while kept and kept[0].strip(".,!?") in _LEADING_FILLERS \
            and len(kept) > 1:
        kept = kept[1:]
    result = " ".join(kept).strip(" .!?")
    return result or text.strip(" .!?")


# Known slang/abbreviations -> meaning (en, sk, cs, uk). A user
# teaching a new one ("hm means thinking") is stored by the engine;
# these are the built-in defaults so common slang is never unknown.
SLANG_MEANINGS = {
    "hm": ("thinking / hesitating", "premýšľanie / váhanie",
           "přemýšlení / váhání", "роздуми / вагання"),
    "hmm": ("thinking / hesitating", "premýšľanie / váhanie",
            "přemýšlení / váhání", "роздуми / вагання"),
    "lol": ("laughing out loud", "smiech nahlas (laughing out loud)",
            "smích nahlas (laughing out loud)",
            "сміх уголос (laughing out loud)"),
    "btw": ("by the way", "mimochodom (by the way)",
            "mimochodem (by the way)", "до речі (by the way)"),
    "pls": ("please", "prosím (please)", "prosím (please)",
            "будь ласка (please)"),
    "plz": ("please", "prosím (please)", "prosím (please)",
            "будь ласка (please)"),
    "thx": ("thanks", "ďakujem (thanks)", "děkuji (thanks)",
            "дякую (thanks)"),
    "idk": ("I don't know", "neviem (I don't know)",
            "nevím (I don't know)", "не знаю (I don't know)"),
    "gonna": ("going to", "chystám sa / idem (going to)",
              "chystám se / jdu (going to)",
              "збираюся (going to)"),
    "wanna": ("want to", "chcem (want to)", "chci (want to)",
              "хочу (want to)"),
    "gotta": ("have to", "musím (have to)", "musím (have to)",
              "мушу (have to)"),
    "dik": ("thanks (Slovak slang)", "ďakujem (slang)",
            "děkuji (slang)", "дякую (сленг)"),
    "diky": ("thanks (Czech/Slovak slang)", "ďakujem (slang)",
             "děkuji (slang)", "дякую (сленг)"),
    "hej": ("hey / hi", "hej / ahoj", "hej / ahoj", "гей / привіт"),
    "nah": ("no", "nie (no)", "ne (no)", "ні (no)"),
    "yep": ("yes", "áno (yes)", "ano (yes)", "так (yes)"),
    "yeah": ("yes", "áno (yes)", "ano (yes)", "так (yes)"),
    "nope": ("no", "nie (no)", "ne (no)", "ні (no)"),
    "sup": ("what's up", "čo nové (what's up)",
            "co nového (what's up)", "як справи (what's up)"),
    "bruh": ("dude / friend (slang)", "kamoš (slang)",
             "kámoš (slang)", "друже (сленг)"),
    "omg": ("oh my god", "panebože (oh my god)",
            "panebože (oh my god)", "о боже (oh my god)"),
    "tbh": ("to be honest", "úprimne (to be honest)",
            "upřímně (to be honest)", "чесно кажучи (to be honest)"),
    "imo": ("in my opinion", "podľa mňa (in my opinion)",
            "podle mě (in my opinion)",
            "на мою думку (in my opinion)"),
    "asap": ("as soon as possible",
             "čo najskôr (as soon as possible)",
             "co nejdříve (as soon as possible)",
             "якнайшвидше (as soon as possible)"),
    "fyi": ("for your information",
            "pre tvoju informáciu (for your information)",
            "pro tvou informaci (for your information)",
            "до твого відома (for your information)"),
    "cya": ("see you", "uvidíme sa (see you)",
            "uvidíme se (see you)", "побачимося (see you)"),
    "u": ("you", "ty (you)", "ty (you)", "ти (you)"),
    "ur": ("your", "tvoj (your)", "tvůj (your)", "твій (your)"),
    "ok": ("okay / agreement", "dobre / súhlas",
           "dobře / souhlas", "добре / згода"),
    "cool": ("great / impressive", "skvelé / super",
             "skvělé / super", "чудово / супер"),
    "right": ("correct", "správne", "správně", "правильно"),
    "хм": ("thinking / hesitating", "premýšľanie",
           "přemýšlení", "роздуми / вагання"),
    "ок": ("okay / agreement", "dobre / súhlas",
           "dobře / souhlas", "добре / згода"),
}


_HU_SLANG = {
    "hm": "gondolkodás / habozás", "lol": "hangos nevetés (laughing out loud)",
    "btw": "egyébként (by the way)", "pls": "kérlek (please)",
    "thx": "köszi (thanks)", "koszi": "köszönöm (szleng)",
    "szia": "helló / szia", "ok": "rendben / egyetértés",
    "cool": "menő / szuper", "idk": "nem tudom (I don't know)",
    "gonna": "fogok / készülök (going to)",
    "wanna": "akarok (want to)",
}


_RO_SLANG = {
    "hm": "gandire / ezitare", "lol": "ras cu voce tare (laughing out loud)",
    "btw": "apropo (by the way)", "pls": "te rog (please)",
    "thx": "mersi (thanks)", "mersi": "multumesc (slang)",
    "salut": "salut / buna", "ok": "bine / de acord",
    "cool": "super / tare", "idk": "nu stiu (I don't know)",
    "gonna": "o sa / urmeaza sa (going to)",
    "wanna": "vreau sa (want to)",
}


_BG_SLANG = {
    "hm": "мислене / колебание", "хм": "мислене / колебание",
    "lol": "смях на глас (laughing out loud)",
    "btw": "между другото (by the way)", "pls": "моля (please)",
    "thx": "мерси (thanks)", "мерси": "благодаря (разговорно)",
    "чао": "довиждане (разговорно)", "ок": "добре / съгласие",
    "ok": "добре / съгласие", "cool": "страхотно / супер",
    "idk": "не знам (I don't know)",
    "gonna": "ще / каня се (going to)",
    "wanna": "искам (want to)", "браво": "похвала / отлично",
    "супер": "страхотно / отлично",
}


def slang_meaning(word: str, language: str = "en") -> str | None:
    """Stored meaning of a slang/abbreviation word, or None."""
    key = word.strip().lower().strip(".,!?")
    if language == "hu" and key in _HU_SLANG:
        return _HU_SLANG[key]
    if language == "ro" and key in _RO_SLANG:
        return _RO_SLANG[key]
    if language == "bg" and key in _BG_SLANG:
        return _BG_SLANG[key]
    entry = SLANG_MEANINGS.get(key)
    if entry is None:
        return None
    index = {"en": 0, "sk": 1, "cs": 2, "uk": 3}.get(language, 0)
    return entry[index]

ENGLISH_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
    "ninety": 90,
}
ENGLISH_NUMBER_SCALES = {"hundred": 100, "thousand": 1000,
                         "million": 1000000}


def replace_english_number_words(text: str) -> str:
    """English spoken math -> digits: "twenty five plus three" ->
    "25 plus 3" (operators are rewritten separately). Only runs of
    number words collapse; a lone "one" in prose also becomes "1",
    which is harmless for intent patterns."""
    tokens = text.split()
    out, i = [], 0
    while i < len(tokens):
        if tokens[i] in ENGLISH_NUMBER_WORDS or \
                tokens[i] in ENGLISH_NUMBER_SCALES:
            total, current, seen = 0, 0, False
            while i < len(tokens) and (
                    tokens[i] in ENGLISH_NUMBER_WORDS
                    or tokens[i] in ENGLISH_NUMBER_SCALES
                    or (tokens[i] == "and" and seen and i + 1 < len(tokens)
                        and tokens[i + 1] in ENGLISH_NUMBER_WORDS)):
                tok = tokens[i]
                if tok == "and":
                    i += 1
                    continue
                if tok in ENGLISH_NUMBER_SCALES:
                    scale = ENGLISH_NUMBER_SCALES[tok]
                    if scale == 100:
                        current = max(current, 1) * 100
                    else:
                        total += max(current, 1) * scale
                        current = 0
                else:
                    current += ENGLISH_NUMBER_WORDS[tok]
                seen = True
                i += 1
            out.append(str(total + current))
        else:
            out.append(tokens[i])
            i += 1
    return " ".join(out)


def replace_verbal_operators(text: str) -> str:
    """Digit-adjacent verbal operators -> symbols, any language:
    "100 divided by 4", "7 times 8", "15 krat 7", "10 deleno 2"."""
    text = re.sub(r"(\d)\s+(?:divided by|divide by|deleno|delene|"
                  r"geteilt durch|dividido por|divise par|diviso)\s+(\d)",
                  r"\1 / \2", text)
    text = re.sub(r"(\d)\s+(?:multiplied by|times|krat|puta|mal|"
                  r"multiplicado por|fois|per|razy)\s+(\d)",
                  r"\1 * \2", text)
    text = re.sub(r"(\d)\s+(?:plus|added to|a este)\s+(\d)",
                  r"\1 + \2", text)
    text = re.sub(r"(\d)\s+(?:minus|less)\s+(\d)", r"\1 - \2", text)
    text = re.sub(r"(\d)\s+posto od\s+(\d)", r"\1% of \2", text)
    return text


def detect_language(text: str) -> str:
    """Return a language code ('nl', 'pt', 'pl', ...) by markers.

    Czech-specific letters (ř, ě, ů) and Slovak-specific letters
    (ľ, ä, ô, ĺ, ŕ) are strong signals before diacritics are stripped.
    Ambiguous shared greetings (ahoj) default to Slovak, Andrej's language.
    """
    lowered_raw = text.lower()
    # The South Slavic instruction is stronger evidence than any noun
    # inside it (e.g. pingvin also occurs in Hungarian).
    if re.match(r"^zapamti,? da je\s", normalize(text)):
        return "sr"
    tokens = set(words(normalize(text)))
    # Cyrillic script: decide by distinctive letters/markers of the
    # Cyrillic languages, not by script alone (Ukrainian/Bulgarian/
    # Serbian come later in the rotation). A mostly-Cyrillic text,
    # or one with clear Russian markers, takes this branch; a single
    # Cyrillic word inside an English question does not.
    cyrillic = _cyrillic_language(text, tokens)
    if cyrillic is not None:
        cyr_letters = sum(1 for c in lowered_raw
                          if "\u0400" <= c <= "\u04ff")
        lat_letters = sum(1 for c in lowered_raw
                          if "a" <= c <= "z" or "\u00e0" <= c <= "\u017e")
        if cyr_letters >= lat_letters or len(tokens & RUSSIAN_ONLY) >= 2 \
                or len(tokens & UKRAINIAN_ONLY) >= 2 \
                or len(tokens & BULGARIAN_ONLY) >= 2:
            return cyrillic
    # Transliterated Bulgarian on a Latin keyboard
    # ("zdravey, kak si", "blagodarya mnogo").
    if (tokens & BULGARIAN_TRANSLIT_ONLY
            or "kak si" in normalize(text)) and not (
            tokens & SLOVAK_ONLY or tokens & CZECH_ONLY
            or tokens & GERMAN_ONLY or tokens & SPANISH_ONLY
            or tokens & FRENCH_ONLY or tokens & ITALIAN_ONLY
            or tokens & POLISH_ONLY or tokens & PORTUGUESE_ONLY
            or tokens & DUTCH_ONLY
            or tokens & HUNGARIAN_ONLY
            or tokens & ROMANIAN_ONLY):
        return "bg"
    # Transliterated Ukrainian on a Latin keyboard ("pryvit, dyakuyu").
    if (tokens & UKRAINIAN_TRANSLIT_ONLY
            or "yak spravy" in normalize(text)
            or "bud laska" in normalize(text)) and not (
            tokens & SLOVAK_ONLY or tokens & CZECH_ONLY
            or tokens & GERMAN_ONLY or tokens & SPANISH_ONLY
            or tokens & FRENCH_ONLY or tokens & ITALIAN_ONLY
            or tokens & POLISH_ONLY or tokens & PORTUGUESE_ONLY
            or tokens & DUTCH_ONLY
            or tokens & HUNGARIAN_ONLY
            or tokens & ROMANIAN_ONLY):
        return "uk"
    # Transliterated Russian on a Latin keyboard ("privet, kak dela").
    if (tokens & RUSSIAN_TRANSLIT_ONLY
            or "kak dela" in normalize(text)) and not (
            tokens & SLOVAK_ONLY or tokens & CZECH_ONLY
            or tokens & GERMAN_ONLY or tokens & SPANISH_ONLY
            or tokens & FRENCH_ONLY or tokens & ITALIAN_ONLY
            or tokens & POLISH_ONLY or tokens & PORTUGUESE_ONLY
            or tokens & DUTCH_ONLY
            or tokens & HUNGARIAN_ONLY
            or tokens & ROMANIAN_ONLY):
        return "ru"
    # "wat" is English slang alone, but Dutch for "what" with any
    # other Dutch marker, so it only forces English by itself.
    if (tokens & {"ur", "pls", "thnk", "sup", "nah", "idk",
                 "gud", "hw", "cya", "bruh", "thx", "yay", "gimme",
                 "sucks", "terrible", "awful", "wanna", "gonna",
                 "hm", "hmm", "btw", "lol", "omg", "tbh"} or (
            "wat" in tokens and not (tokens & (DUTCH_ONLY | DUTCH_WEAK
                                               - {"wat"})))) and not (
            tokens & SLOVAK_ONLY or tokens & CZECH_ONLY
            or tokens & GERMAN_ONLY or tokens & SPANISH_ONLY
            or tokens & FRENCH_ONLY or tokens & ITALIAN_ONLY
            or tokens & POLISH_ONLY or tokens & PORTUGUESE_ONLY
            or tokens & DUTCH_ONLY
            or tokens & HUNGARIAN_ONLY
            or tokens & ROMANIAN_ONLY):
        return "en"
    _en_markers = {"what", "why", "how", "the", "hello", "thanks",
                   "please", "weather", "today", "tomorrow", "morning",
                   "evening", "best", "way", "sorry", "love", "stupid",
                   "alive", "feelings", "interesting", "something",
                   "should", "translate", "write", "code", "list",
                   "sort", "lose", "weight", "make", "learn", "who",
                   "are", "you", "your", "thank", "good", "does",
                   "work", "fall", "down", "things", "meaning", "life",
                   "many", "like", "feel", "think", "dream", "help",
                   "homework", "birthday", "present", "better",
                   "prefer", "biggest", "bigger", "flat", "color",
                   "divided", "times", "plus", "minus", "legs",
                   "build", "plan", "app", "calculator", "game",
                   "python", "script", "program",
                   "does", "leap", "spider", "wrote", "hungry",
                   "sad", "happy", "tired", "lonely", "angry",
                   "days", "year", "sun", "really", "idea", "ideas"}
    if len(tokens & _en_markers) >= 2 and not (
            tokens & SLOVAK_ONLY or tokens & CZECH_ONLY
            or tokens & SPANISH_ONLY or tokens & FRENCH_ONLY
            or tokens & ITALIAN_ONLY or tokens & POLISH_ONLY
            or tokens & PORTUGUESE_ONLY or tokens & DUTCH_ONLY
            or tokens & HUNGARIAN_ONLY
            or tokens & ROMANIAN_ONLY):
        return "en"
    if tokens & {"what", "why", "how", "the", "hello", "thanks", "please",
                 "weather", "today", "tomorrow", "morning", "evening",
                 "best", "way", "sorry", "love", "stupid", "alive",
                 "feelings", "interesting", "something", "should",
                 "translate", "write", "code", "list", "sort"} \
            and not (tokens & CZECH_ONLY or tokens & SLOVAK_ONLY
                     or tokens & GERMAN_ONLY or tokens & SPANISH_ONLY
                     or tokens & FRENCH_ONLY or tokens & ITALIAN_ONLY
                     or tokens & POLISH_ONLY
                     or tokens & PORTUGUESE_ONLY
                     or tokens & DUTCH_ONLY
            or tokens & HUNGARIAN_ONLY
            or tokens & ROMANIAN_ONLY):
        return "en"
    # Polish-specific letters (ł ą ę ś ć ż ź ń) are strong signals;
    # Slovak/Czech do not use them.
    # ã/õ are (in this language set) uniquely Portuguese.
    # Dutch: strong markers, plus one bonus when at least two weak
    # function words co-occur; ë/ï (België, pinguïn) only corroborate
    # an already Dutch-looking text, never decide alone.
    hu = len(tokens & HUNGARIAN_ONLY) + 2 * sum(
        lowered_raw.count(c) for c in "őű")
    # Romanian: distinctive words + strong letters ă/ș/ț (also the
    # legacy ş/ţ cedilla forms). â/î alone are also French, so they
    # only corroborate an already Romanian-looking text. A bare
    # "salut" is shared with French and must not claim Romanian
    # over a French signal, so it scores only with company.
    ro_tokens = tokens & ROMANIAN_ONLY
    ro = len(ro_tokens) + 2 * sum(
        lowered_raw.count(c) for c in "ășțşţ")
    if ro_tokens and any(c in lowered_raw for c in "âî"):
        ro += 1
    if ro_tokens == {"salut"}:
        ro = 0
    nl = len(tokens & DUTCH_ONLY)
    if len(tokens & DUTCH_WEAK) >= 2:
        nl += 1
    if nl and any(c in lowered_raw for c in "ëï"):
        nl += 1
    # "dank je/u" is Dutch; German thanks is "danke (dir)".
    if "dank je" in normalize(text) or "dank u" in normalize(text):
        nl += 2
    pt = len(tokens & PORTUGUESE_ONLY) + 2 * sum(
        lowered_raw.count(c) for c in "ãõ")
    pl = len(tokens & POLISH_ONLY) + 2 * sum(
        lowered_raw.count(c) for c in "łąęśćżźń")
    it = len(tokens & ITALIAN_ONLY)
    fr = len(tokens & FRENCH_ONLY) + 2 * sum(
        lowered_raw.count(c) for c in "œæ")
    es = len(tokens & SPANISH_ONLY) + 2 * sum(
        lowered_raw.count(c) for c in "ñ¡¿")
    # English homographs (was/name/planet/plan/bar) are German words
    # too, but alone they must not flip an English sentence to
    # German (run 14 checker: "my mother's maiden name" -> de).
    de = len(tokens & (GERMAN_ONLY - {"was", "name", "planet",
                                      "plan", "bar"})) \
        + 2 * lowered_raw.count("ß")
    # ä/ö/ü alone are weak (other languages use them); count them only
    # together with at least one German marker word.
    if de and any(c in lowered_raw for c in "äöü"):
        de += 1
    cs = len(tokens & CZECH_ONLY) + 2 * sum(
        lowered_raw.count(c) for c in "řěů")
    sk = len(tokens & SLOVAK_ONLY) + 2 * sum(
        lowered_raw.count(c) for c in "ľäôĺŕ")
    # Croatian (run 18): weighted markers, require a clear signal
    # (>=3) so Slovak/Czech shared words never flip to hr.
    if "dan danas" in normalize(text) or "danas dan" in normalize(text):
        return "sr"
    from lia.croatian import croatian_marker_score
    hr = croatian_marker_score(text)
    # Serbian (run 19): ekavian markers, strictly more than Croatian
    # so shared hvala/kako-si text stays hr/sk.
    from lia.serbian import serbian_marker_score
    sr = serbian_marker_score(text)
    if sr >= 3 and sr > hr and sr >= 2 * max(ro, hu, pt, pl, it, fr,
                                              es, de, cs, sk, nl):
        return "sr"
    if hr >= 3 and hr >= 2 * max(ro, hu, pt, pl, it, fr, es, de,
                                  cs, sk, nl):
        return "hr"
    if ro >= 1 and ro >= hu and ro >= pt and ro >= pl \
            and ro >= it and ro >= fr and ro >= es and ro >= de \
            and ro >= cs and ro >= sk and ro >= nl:
        return "ro"
    if hu >= 1 and hu >= pt and hu >= pl and hu >= it and hu >= fr \
            and hu >= es and hu >= de and hu >= cs and hu >= sk \
            and hu >= nl:
        return "hu"
    if pt >= pl and pt >= it and pt >= fr and pt >= es and pt >= de \
            and pt >= cs and pt >= sk and pt >= nl and pt >= 1:
        return "pt"
    if pl > it and pl > fr and pl > es and pl > de and pl > cs \
            and pl > sk and pl >= nl and pl >= 1:
        return "pl"
    if it > fr and it > es and it > de and it > cs and it > sk \
            and it >= nl and it >= 1:
        return "it"
    if fr > es and fr > de and fr > cs and fr > sk and fr >= nl \
            and fr >= 1:
        return "fr"
    if es > de and es > cs and es > sk and es >= nl and es >= 1:
        return "es"
    # Dutch must strictly beat German (hallo/dank/morgen are shared);
    # a tie stays German, the earlier rotation language.
    if nl > de and nl > cs and nl > sk and nl >= 1:
        return "nl"
    if de > cs and de > sk and de >= 1:
        return "de"
    if cs > sk:
        return "cs"
    if sk > 0 or tokens & SLOVAK_MARKERS:
        return "sk"
    if cs > 0:
        return "cs"
    if nl > 0:
        return "nl"
    if pt > 0:
        return "pt"
    if pl > 0:
        return "pl"
    if it > 0:
        return "it"
    if fr > 0:
        return "fr"
    if es > 0:
        return "es"
    if hu > 0:
        return "hu"
    if ro > 0:
        return "ro"
    return "en"


def apply_synonyms(normalized_text: str) -> str:
    result = normalized_text
    for phrase, replacement in sorted(SYNONYMS.items(),
                                      key=lambda kv: -len(kv[0])):
        result = re.sub(rf"\b{re.escape(phrase)}\b", replacement, result)
    return result

# Hand-authored core vocabulary used for typo correction. Seed knowledge and
# template keywords extend it at runtime via LanguageProcessor.add_vocabulary.
CORE_VOCABULARY = {
    # Croatian number/function words (run 18): typo correction must
    # not rewrite jedan->jedlo before number parsing.
    "jedan", "jedna", "dvije", "dva", "tri", "cetiri", "pet", "sest",
    "sedam", "osam", "devet", "deset", "dvadeset", "trideset",
    "cetrdeset", "pedeset", "sto", "dvjesto", "tisucu", "koliko",
    "glavni", "grad", "gdje", "tko", "hvala", "lijepa", "tjedan",
    "vrijeme", "objasni", "fotosinteza", "francuske", "hrvatske",
    # Serbian (run 19) + bug hunt: "show" must not become "shoe".
    "sta", "gde", "vreme", "mleko", "hleb", "voz", "nedelja",
    "hiljada", "hiljadu", "dete", "deca", "srbija", "srbije",
    "beograd", "sabira", "oduzima", "mnozi", "puta", "posto",
    "dovidenja", "prijatno", "show", "lepo", "vidimo", "sutra",
    "danas", "radis", "mozes", "broja", "dvesta", "koji", "koja",
    "zapamti", "uzrokuje", "kisu", "razlika", "izmedu", "macke",
    "napisi", "funkciju", "koja", "cao", "bre", "reci", "dan",
    # Entity names + code nouns (run 12 heavy-typo targets:
    # slovkia->slovakia, captial->capital, calculater->calculator)
    "slovakia", "hungary", "czechia", "austria", "poland", "germany",
    "france", "italy", "spain", "portugal", "netherlands", "ukraine",
    "russia", "romania", "croatia", "serbia", "bulgaria", "greece",
    "turkey", "britain", "ireland", "denmark", "sweden", "norway",
    "finland", "estonia", "latvia", "lithuania", "belgium",
    "switzerland", "bratislava", "budapest", "prague", "vienna",
    "warsaw", "berlin", "paris", "london", "madrid", "lisbon",
    "rome", "amsterdam", "brussels", "calculator", "calculate",
    "script", "guess", "number", "password", "generator", "todo",
    "organizer", "sorting", "visualizer", "function", "program",
    "hello", "hi", "hey", "goodbye", "bye", "thanks", "thank", "please",
    "feel", "feeling", "fell", "hats", "normal", "okay", "alright",
    "joke", "world", "cause", "causes", "caused", "later", "also", "thing", "dark", "matter", "happen",
    "will", "would", "tomorrow", "universe", "alone", "sad", "bored",
    "love", "pizza", "wrote", "meaning", "consciousness", "real",
    "sup", "nah", "idk", "pls", "please", "help", "gud", "thnk",
    "stane", "zajtra", "dnes", "robis", "delas", "citis", "mas",
    "remember", "penguin", "bird", "animal", "dog", "cat", "mammal",
    "python", "code", "function", "program", "programming", "explain",
    "what", "why", "how", "when", "where", "which", "who", "are", "is",
    "plan", "predict", "prediction", "memory", "history", "help",
    "computer", "science", "mathematics", "physics", "chemistry",
    "biology", "history", "geography", "language", "knowledge",
    "reasoning", "template", "intelligence", "system", "project",
    "create", "build", "write", "make", "debug", "error", "test",
    "difference", "differ", "between", "example", "meaning", "definition",
    "count", "choose", "dinner", "canned", "microwave",
    "water", "earth", "sun", "moon", "energy", "gravity", "cell",
    "human", "brain", "learn", "learning", "think", "thinking",
    "photosynthesis", "gravity", "capital", "france", "japan",
    # Valid everyday/tech words missing here were "corrected" into
    # foreign lookalikes (run 14 checker: tuple->teplo,
    # computing->computer, pribeh->price, maiden->maine).
    "tuple", "computing", "maiden", "thats", "story", "dragon",
    "pribeh", "teraz", "pohode", "drak", "kratky", "napis",
    # Common everyday English (bug hunt run 9: these were being
    # "corrected" into foreign lookalikes because they were unknown)
    "work", "works", "working", "cake", "like", "five", "fall", "falls",
    "falling", "down", "sort", "list", "weather", "today", "morning",
    "evening", "night", "best", "way", "lose", "weight", "alive",
    "feelings", "old", "sorry", "stupid", "interesting", "something",
    "anything", "nothing", "everything", "should", "really", "very",
    "much", "many", "more", "most", "other", "another", "first", "last",
    "new", "good", "bad", "big", "small", "long", "short", "high", "low",
    "young", "happy", "angry", "tired", "hungry", "thirsty", "sick",
    "healthy", "strong", "weak", "fast", "slow", "easy", "hard",
    "difficult", "simple", "important", "different", "same", "right",
    "wrong", "true", "false", "open", "close", "start", "stop", "begin",
    "end", "helps", "makes", "take", "takes", "get", "gets", "give",
    "gives", "see", "sees", "know", "knows", "think", "thinks", "want",
    "wants", "need", "needs", "look", "looks", "use", "uses", "find",
    "finds", "tell", "tells", "ask", "asks", "try", "tries", "call",
    "calls", "keep", "keeps", "put", "puts", "mean", "means", "become",
    "leave", "time", "year", "people", "day", "man", "woman", "child",
    "life", "hand", "part", "place", "case", "week", "question",
    "point", "home", "room", "mother", "area", "money", "story", "fact",
    "month", "book", "eye", "job", "word", "issue", "side", "kind",
    "head", "house", "service", "friend", "father", "power", "hour",
    "game", "line", "member", "law", "car", "city", "name", "team",
    "minute", "idea", "body", "information", "back", "parent", "face",
    "level", "office", "door", "health", "person", "art", "war",
    "party", "result", "change", "reason", "girl", "boy", "moment",
    "air", "teacher", "force", "education", "food", "bread", "rice",
    "milk", "coffee", "tea", "horse", "tree", "flower", "star", "sky",
    "rain", "snow", "wind", "fire", "sea", "river", "mountain", "road",
    "bridge", "school", "hospital", "store", "market", "music", "movie",
    "song", "picture", "phone", "cook", "cooking", "eat", "drink",
    "sleep", "walk", "run", "swim", "fly", "play", "read", "speak",
    "talk", "listen", "watch", "buy", "sell", "pay", "cost", "price",
    "free", "cheap", "expensive", "hot", "cold", "warm", "cool", "wet",
    "dry", "clean", "dirty", "beautiful", "pretty", "ugly", "funny",
    "boring", "careful", "ready", "busy", "quiet", "loud", "soft",
    "heavy", "light", "full", "empty", "safe", "dangerous", "sure",
    "afraid", "proud", "shy", "brave", "kind", "nice", "friendly",
    "translate", "translation", "fibonacci", "factorial",
    # German/Dutch/French function words that typo correction must
    # never rewrite (bist->best broke "Wer bist du?")
    "bist", "wer", "du", "ich", "ist", "sind", "und", "nicht",
    "ben", "bent", "heeft", "hebben", "wordt", "worden",
    "suis", "etes", "sommes", "sont", "estoy", "eres", "somos",
    "sono", "sei", "siamo", "jestem", "jestes", "jestesmy",
    "estou", "estas", "estamos", "sume", "suma", "reste", "multiplique",
    "divida", "escribe", "funcion", "numeros", "scrivi", "funzione",
    "somma", "sottrai", "moltiplica", "ecris", "fonction", "additionne",
    "schreibe", "funktion", "addiert", "napisz", "funkcja", "dodaje",
    "schrijf", "functie", "optelt", "escreve", "funcao", "soma",
    "niebo", "niebieskie", "dlaczego", "ktora", "ktory", "liczby",
    # Common everyday Slovak (diacritics-less)
    "rano", "vecer", "noc", "den", "som", "sme", "ste", "bol", "bola",
    "mam", "mas", "mame", "mate", "maju", "viem", "vies", "vie", "vieme",
    "neviem", "chcem", "chces", "chce", "musim", "musis", "mozem",
    "mozes", "potrebujem", "robim", "robis", "robi", "robit", "funguje",
    "funguju", "naucit", "programovat", "schudnut", "pocasie", "obloha",
    "modra", "zaujimave", "nieco", "vsetko", "nic", "niekto", "niekde",
    "prepac", "pocity", "pocit", "rad", "rada", "radost", "smutny",
    "smutna", "unaveny", "unavena", "stastny", "stastna", "chory",
    "zdravy", "silny", "slaby", "rychly", "pomaly", "lahko", "tazko",
    "jednoducho", "zlozito", "dolezite", "iny", "ina", "ine", "rovnaky",
    "spravny", "nespravny", "pravda", "loz", "otvor", "zatvor", "zacni",
    "skonci", "pomoz", "pomoct", "urobit", "napisat", "precitat",
    "pocut", "vidiet", "pocuvat", "hovorit", "rozpravat", "mysliet",
    "verit", "dufat", "bat", "tesit", "lubit", "milovat", "nenavidet",
    "jest", "pit", "spat", "vstavat", "ist", "chodit", "bezat",
    "plavat", "lietat", "hrat", "ucit", "pracovat", "byvat", "zit",
    "rokov", "rok", "mesiac", "tyzden", "hodina", "minuta", "sekunda",
    "cas", "miesto", "dom", "byt", "izba", "kuchyna", "kupelna",
    "zahrada", "ulica", "mesto", "dedina", "krajina", "svet", "zivot",
    "smrt", "laska", "priatel", "rodina", "matka", "otec", "dieta",
    "muz", "zena", "chlapec", "dievca", "ucitel", "student", "lekar",
    "jedlo", "chlieb", "mlieko", "kava", "caj", "pivo", "vino",
    "ovocie", "zelenina", "maso", "kurca", "torta", "kolac", "polievka",
    "salat", "hlupa", "hlupy", "blba", "blby", "mudra", "mudry",
    "pekny", "pekna", "skaredy", "velky", "maly", "dlhy", "kratky",
    "vysoky", "nizky", "mlady", "stary", "novy", "dobry", "zly",
    "teply", "studeny", "horuci", "mokry", "suchy", "cisty", "spinavy",
    "bezpecny", "nebezpecny", "isty", "hrdy", "hanblivy", "odvazny",
    "anglictiny", "slovenciny", "anglictina", "slovencina",
    "fibonacciho", "zoradit", "zoznam",
    # Slovak core vocabulary (diacritics-less forms)
    "ahoj", "cau", "nazdar", "servus", "dakujem", "vdaka", "dovidenia",
    "prosim", "vysvetli", "zapamataj", "pamatas", "preco", "kolko",
    "funkciu", "napis", "urob", "porovnaj", "rozdiel", "hlavne", "mesto",
    "pocitac", "programovanie", "kod", "chyba", "priklad", "pokracuj",
    "sposobuje", "predpovedaj", "kto", "volas", "si", "naplanuj", "vyries", "vypocitaj",
    "premen", "dnes", "zajtra", "vcera", "hodin", "datum", "zviera",
    "vtak", "ryba", "cicavec", "rastlina", "strom", "kvet", "voda",
    "zem", "slnko", "mesiac", "energia", "gravitacia", "bunka",
    "clovek", "mozog", "ucenie", "myslenie", "vedomosti", "pamat",
    "sablona", "inteligencia", "system", "projekt", "vytvor", "postav",
    "slovensko", "bratislava", "europa", "krajina", "rieka", "hora",
    "vcela", "pavuk", "borovica", "tucniak", "zviera", "vtak",
    # Czech core vocabulary (diacritics-less forms)
    "dekuji", "nashledanou", "hlavni", "mesto", "proc", "kolik", "jaky",
    "vysvetli", "zapamatuj", "umis", "jsi", "porovnej", "rozdil",
    "priklad", "pokracuj", "napis", "funkci", "spocitej", "preved",
    "gravitace", "fotosynteza", "tucnak", "zvire", "ptak", "savec",
    "kocka", "pes", "francie", "nemecko", "cesko", "praha", "pocitac",
    "programovani", "kod", "chyba", "voda", "zeme", "slunce", "mesic",
    "energie", "bunka", "clovek", "mozek", "uceni", "mysleni", "pamet",
    "sablona", "inteligence", "system", "projekt", "vytvor", "postav",
    "reka", "hora", "vcela", "pavouk", "borovice", "strom", "kvet",
    "rostlina", "ryba", "zralok", "zaba", "kyslik", "dest", "ohen",
    "evropa", "zeme", "jazyk", "cestina", "anglictina", "srdce", "telo",
    "teplo", "svetlo", "atom", "elektrina", "evoluce", "kontinent",
    "planeta", "hvezda", "organismus", "oko", "ucho", "kridla",
    "zpusobuje", "predpovez", "vyres", "vypocitej", "kdo", "znamena",
    # German core vocabulary (diacritics-less forms)
    "hallo", "danke", "wiedersehen", "hauptstadt", "schwerkraft",
    "pinguin", "tier", "hund", "katze", "vogel", "fisch", "pferd",
    "baum", "blume", "wasser", "erde", "sonne", "mond", "stern",
    "planet", "frankreich", "deutschland", "osterreich", "schweiz",
    "slowakei", "tschechien", "polen", "ungarn", "italien", "spanien",
    "funktion", "computer", "programm", "code", "fehler", "beispiel",
    "weiter", "verursacht", "erklare", "schreibe", "vergleiche",
    "unterschied", "zwischen", "merke", "erinnerst", "gleichung",
    "zahlen", "addiert", "prozent", "heute", "morgen", "abend",
    "nacht", "bitte", "hilfe", "name", "bedeutet", "wissen",
    "gedachtnis", "sprache", "deutsch", "englisch", "slowakisch",
    "tschechisch", "wissenschaft", "mathematik", "physik", "chemie",
    "biologie", "geschichte", "geographie", "energie", "licht",
    "warme", "elektrizitat", "atom", "zelle", "korper", "herz",
    "gehirn", "auge", "ohr", "flugel", "regen", "feuer", "luft",
    "fluss", "berg", "stadt", "land", "kontinent", "organismus",
    "photosynthese", "evolution", "sauerstoff", "schmetterling",
    "schildkrote", "sonnensystem", "wasserstoff", "sauerstoff",
    "pinguine", "tiere", "hunde", "katzen", "fische",
    "pferde", "baume", "blumen", "planeten", "sterne", "menschen",
    # Spanish core vocabulary (diacritics-less forms)
    "hola", "gracias", "adios", "buenos", "buenas", "tardes", "noches",
    "capital", "espana", "gravedad", "pinguino", "perro", "gato",
    "pajaro", "mamifero", "animal", "agua", "tierra", "sol", "luna",
    "casa", "escuela", "libro", "ciudad", "pais", "rio", "montana",
    "arbol", "flor", "comida", "amigo", "familia", "hombre", "mujer",
    "escribe", "funcion", "codigo", "recuerda", "aprende", "compara",
    "diferencia", "entre", "explica", "significa", "puedes", "quiero",
    "necesito", "eres", "tambien", "hoy", "manana", "ayer", "semana",
    "hora", "feliz", "grande", "pequeno", "nuevo", "bueno", "rapido",
    "rojo", "azul", "verde", "blanco", "negro", "amarillo", "numeros",
    "palabra", "idioma", "espanol", "ingles", "europa", "oceano",
    "corazon", "cerebro", "cuerpo", "energia", "luz", "calor",
    "electricidad", "celula", "atomo", "oxigeno", "planeta", "estrella",
    "historia", "geografia", "matematicas", "fisica", "quimica",
    "biologia", "ciencia", "conocimiento", "memoria", "razonamiento",
    "plantilla", "inteligencia", "sistema", "proyecto", "ejemplo",
    "pregunta", "respuesta", "verdad", "amor", "vida", "ordenador",
    "programa", "programacion", "error", "suma", "resta", "multiplica",
    "divide", "cuanto", "cual", "donde", "cuando", "quien", "porque",
    "fotosintesis", "evolucion", "continente", "organismo", "abeja",
    "arana", "pino", "ojo", "oreja", "ala", "caballo", "vaca", "oveja",
    "cabra", "raton", "lobo", "zorro", "conejo", "oso", "leon",
    "mariposa", "hormiga", "ballena", "buho", "aguila", "pato",
    "gallina", "cisne", "serpiente", "rana", "tiburon", "pez",
    "elefante", "mono", "tigre", "genial", "increible", "perfecto",
    "claro", "vale", "nakodovat", "nakoduj", "napisat", "pythone",
    "kod", "program", "vypis", "cool", "wow", "nice", "smart",
    # French core vocabulary (diacritics-less forms)
    "bonjour", "merci", "beaucoup", "salut", "bonsoir", "revoir",
    "capitale", "france", "francais", "anglais", "chien", "chat",
    "oiseau", "mammifere", "eau", "terre", "soleil", "lune",
    "maison", "ecole", "livre", "ville", "pays", "riviere",
    "montagne", "arbre", "fleur", "ami", "famille", "enfant",
    "femme", "fonction", "souviens", "explique", "signifie",
    "combien", "quelle", "quel", "quand", "pourquoi", "comment",
    "gravite", "pingouin", "photosynthese", "paris", "pomme",
    "pain", "fromage", "voiture", "avion", "bateau", "velo",
    "cheval", "vache", "poisson", "papillon", "abeille", "loup",
    "renard", "ours", "souris", "elephant", "singe", "manchot",
    "hibou", "aigle", "connaissance", "memoire", "raisonnement",
    "modele", "systeme", "projet", "exemple", "question",
    "reponse", "verite", "amour", "genial", "incroyable",
    "parfait", "clair", "aujourd", "demain", "hier", "semaine",
    "annee", "heure", "jour", "nuit", "matin", "soir", "rouge",
    "bleu", "vert", "blanc", "noir", "jaune", "fois", "divise",
    "nombres", "mot", "phrase", "langue", "coeur", "cerveau",
    "corps", "oeil", "main", "tete", "sang", "lumiere",
    "chaleur", "cellule", "oxygene", "planete", "etoile",
    "univers", "histoire", "geographie", "mathematiques",
    "physique", "chimie", "biologie", "science",
    # Polish core vocabulary (diacritics-less forms)
    "czesc", "dziekuje", "prosze", "przepraszam", "widzenia", "stolica",
    "polska", "warszawa", "krakow", "wyjasnij", "grawitacja",
    "fotosynteza", "roznica", "miedzy", "napisac", "funkcje",
    "mozesz", "umiesz", "potrafisz", "kim", "jestes", "ile", "razy",
    "oblicz", "dlaczego", "gdzie", "kiedy", "ktory", "jaka", "czym",
    "kot", "pies", "ptak", "ssak", "ryba", "drzewo", "roslina",
    "kwiat", "woda", "ziemia", "slonce", "ksiezyc", "deszcz",
    "rzeka", "gora", "morze", "jezioro", "wyspa", "ksiazka",
    "szkola", "miasto", "kraj", "samochod", "pociag", "samolot",
    "chleb", "mleko", "dzien", "przyjaciel", "rodzina", "dziecko",
    "kobieta", "milosc", "prawda", "pytanie", "odpowiedz", "slowo",
    "liczba", "kolor", "muzyka", "mozg", "serce", "cialo", "energia",
    "swiatlo", "komorka", "elektrycznosc", "ewolucja", "planeta",
    "gwiazda", "pszczola", "pajak", "oko", "ucho", "kon", "krowa",
    "owca", "koza", "mysz", "wilk", "lis", "zajac", "niedzwiedz",
    "motyl", "mrowka", "sowa", "orzel", "kaczka", "kura", "pingwin",
    "zwierze", "czlowiek", "jezyk", "polsku", "angielsku", "znaczy",
    "zapamietaj", "pamietasz", "przewiduj", "rozwiaz", "przelicz",
    "powoduje", "przyczyna", "znajduje", "dzisiaj", "jutro", "wczoraj",
    "godzina", "swietnie", "dokladnie", "jasne", "oczywiscie",
    "kontynuuj", "przyklad", "naprawde", "wiecej", "slowacja",
    "czechy", "niemcy", "francja", "wlochy", "hiszpania", "wegry",
    # Hungarian core vocabulary (diacritics-less forms, run 12)
    "szia", "koszonom", "kerlek", "magyarorszag", "budapest",
    "fovaros", "fovarosa", "kutya", "macska", "pingvin", "madar",
    "emlos", "allat", "gravitacio", "fotoszintezis", "magyarazd",
    "fuggveny", "fuggvenyt", "szamologep", "jatek", "mennyi",
    "hogy", "vagy", "miert", "mikor", "milyen", "nyelv", "hivatalos",
    "balaton", "duna", "tisza", "debrecen", "szeged", "szlovakia",
    "angolul", "magyarul", "szlovakul", "jegyezd", "emlekszel",
    "tervet", "keszits", "okozza", "jelenti", "szamold", "viszontlatasra",
    # Romanian core vocabulary (diacritics-less forms, run 13)
    "salut", "buna", "dimineata", "multumesc", "romaniei",
    "bucuresti", "capitala", "fotosinteza", "pinguin", "caine",
    "pisica", "pasare", "mamifer", "gravitatie", "gravitatia",
    "explica", "functie", "functia", "scrie", "diferenta",
    "dintre", "provoaca", "inseamna", "engleza", "romaneste",
    "slovaca", "maghiara", "retine", "calculeaza", "numere",
    "aduna", "astazi", "maine", "revedere", "oras", "tara",
    "munte", "padure", "scoala", "prieten", "copil", "barbat",
    "femeie", "dragoste", "adevar", "intrebare", "raspuns",
    "cuvant", "culoare", "muzica", "inima", "creier", "lumina",
    "celula", "electricitate", "evolutie", "stea", "istorie",
    "geografie", "stiinta", "cunostinte", "memorie", "exemplu",
    "cluj", "timisoara", "iasi", "constanta", "craiova", "brasov",
    "galati", "ploiesti", "oradea", "dunarea", "carpatii",
    "transilvania", "judet", "strada", "masina", "paine", "lapte",
    "branza", "vaca", "oaie", "gaina", "sarpe", "fluture",
    "albina", "furnica", "paianjen", "vulpe", "soarece",
    "maimuta", "bufnita", "vultur", "rechin", "broasca",
    "balena", "delfin", "girafa", "testoasa", "iepure",
    "veverita", "caprioara", "randunica", "barza", "corb",
    "porumbel", "vrabie", "apa", "pamant", "soare", "ploaie",
    "foc", "limba", "oficiala", "vorbesc", "spune", "cauza",
    "saptamana", "ajutor", "poti", "stii", "vreau", "trebuie",
    "frumos", "lac", "insula", "carte", "familie", "corp",
    "ochi", "mana", "sange", "energie", "planeta",
    "univers", "matematica", "fizica", "chimie", "biologie",
    "inteligenta", "sistem", "proiect", "problema", "animal",
    "casa", "luna", "mare", "capra", "calculator", "joc",
    "mersi", "scuze", "te rog", "cu placere", "minte", "afla",
    "napoca", "cluj",
    "tine", "masa", "zorblax",
    "japonia", "chiny", "europa", "wisla", "odra", "tatry", "baltyk",
    "inteligentna", "komputer", "programowanie", "kod", "blad",
    "procent", "liczby", "liczbe", "pythonie", "dodaje", "dodawanie",
    "ktora", "ktory", "ktore", "mnozy", "mnozenie", "dzieli",
    "najwieksza", "najmniejsza", "parzysta", "nieparzysta",
    "wiedza", "pamiec", "rozumowanie", "szablon", "inteligencja",
    "system", "projekt", "przyklad", "nauka", "matematyka", "fizyka",
    "chemia", "biologia", "historia", "geografia",
    # Portuguese core vocabulary (diacritics-less forms)
    "ola", "obrigado", "obrigada", "portugal", "lisboa", "portugues",
    "brasil", "qual", "quanto", "onde", "quando", "porque", "explica",
    "gravidade", "fotossintese", "pinguim", "cao", "passaro",
    "mamifero", "tubarao", "computador", "funcao", "codigo", "lembra",
    "compara", "diferenca", "significa", "podes", "amanha",
    "ontem", "vermelho", "amarelo", "branco", "preto", "palavra",
    "lingua", "ingles", "coracao", "cerebro", "eletricidade",
    "oxigenio", "estrela", "geografia", "matematica", "fisica",
    "quimica", "biologia", "conhecimento", "raciocinio", "modelo",
    "pergunta", "resposta", "verdade", "programacao", "vezes",
    "evolucao", "continente", "abelha", "aranha", "pinheiro",
    "orelha", "cavalo", "ovelha", "raposa", "coelho", "borboleta",
    "formiga", "baleia", "coruja", "aguia", "galinha", "serpente",
    "elefante", "macaco", "incrivel", "perfeito", "estas", "estou",
    "chamas", "adeus", "tchau", "desculpa", "lembras", "franca",
    "alemanha", "espanha", "japao", "eslovaquia", "polonia", "ceu",
    "chuva", "floresta", "praia", "comboio", "aviao", "navio",
    "bicicleta", "loja", "igreja", "castelo", "jardim", "cozinha",
    "janela", "cadeira", "cabeca", "sangue", "cabelo", "irma",
    "irmao", "menina", "menino", "crianca", "escreve", "lembrar",
    "calcula", "causa", "chuva", "numeros", "numero", "multiplica", "divide", "soma",
    "subtrai", "maior", "menor", "par", "impar", "rio", "tejo",
    "douro", "atlantico", "acores", "madeira",
    # Dutch core vocabulary (diacritics-less forms)
    "hoofdstad", "nederland", "nederlands", "amsterdam", "rotterdam",
    "utrecht", "eindhoven", "groningen", "maastricht", "haarlem",
    "alsjeblieft", "dankjewel", "goedemorgen", "goedemiddag",
    "goedenavond", "hoeveel", "waarom", "welke", "vandaag",
    "gisteren", "functie", "schrijf", "schrijven", "getallen",
    "getal", "optelt", "optellen", "bereken", "verschil", "tussen",
    "vergelijk", "verklaar", "onthoud", "vertaal", "betekent",
    "veroorzaakt", "oorzaak", "officiele", "taal", "spreken",
    "procent", "keer", "gedeeld", "vijftien", "twaalf", "twee",
    "drie", "vier", "vijf", "zes", "zeven", "acht", "negen", "tien",
    "elf", "dertien", "veertien", "zestien", "zeventien", "achttien",
    "negentien", "twintig", "dertig", "veertig", "vijftig",
    "zestig", "zeventig", "tachtig", "negentig", "honderd",
    "duizend", "miljoen", "vijfentwintig", "eenentwintig",
    "tweehonderd", "kat", "hond", "vis", "paard", "boek", "huis",
    "stad", "rivier", "zee", "tijd", "geluid", "warmte",
    "zwaartekracht", "fotosynthese", "zon", "maan", "aarde",
    "hemel", "lucht", "vuur", "ijs", "vrouw", "kinderen", "mannen",
    "vrouwen", "mensen", "vriend", "kennis", "geheugen",
    "wetenschap", "geschiedenis", "wiskunde", "voorbeeld",
    "vraag", "antwoord", "engels", "duits", "frans", "duitsland",
    "belgie", "frankrijk", "spanje", "italie", "polen", "slowakije",
    "ligt", "bevindt", "zich", "geweldig", "precies", "natuurlijk",
    "misschien", "altijd", "nooit", "omdat", "kunnen", "weten",
    "zeggen", "denken", "werken", "leren", "maken", "doen", "gaan",
    "komen", "zien", "horen", "eten", "drinken", "slapen", "lezen",
    "computer", "programma", "code", "fout", "regen", "sneeuw",
    "wind", "wolk", "boom", "bloem", "plant", "dier", "vogel",
    "pinguin", "zoogdier", "mens", "kind", "man", "dag", "nacht",
    "jaar", "week", "uur", "minuut", "seconde", "ochtend", "avond",
    "middag", "groot", "klein", "mooi", "leuk", "goed", "slecht",
    "snel", "langzaam", "warm", "koud", "rood", "blauw", "groen",
    "geel", "zwart", "wit", "grijs", "bruin", "roze", "paars",
    # English everyday words that must not be "corrected" into Spanish
    # lookalikes (compare -> compara broke English compare intent).
    # Italian core vocabulary (diacritics-less forms)
    "ciao", "grazie", "buongiorno", "buonasera", "arrivederci",
    "italia", "italiano", "roma", "gatto", "cane", "uccello",
    "mammifero", "pesce", "albero", "fiore", "acqua", "sole",
    "scuola", "libro", "citta", "paese", "fiume", "montagna",
    "amico", "famiglia", "bambino", "uomo", "donna", "scrivi",
    "funzione", "codice", "ricorda", "confronta", "differenza",
    "spiega", "spiegami", "significa", "puoi", "voglio", "sono",
    "anche", "molto", "oggi", "domani", "ieri", "settimana",
    "giorno", "notte", "grande", "piccolo", "veloce", "lento",
    "rosso", "verde", "bianco", "nero", "giallo", "parola",
    "frase", "lingua", "inglese", "slovacco", "oceano", "lago",
    "deserto", "foresta", "spiaggia", "cuore", "cervello",
    "corpo", "occhio", "mano", "testa", "sangue", "luce",
    "elettricita", "ossigeno", "stella", "storia", "geografia",
    "matematica", "chimica", "biologia", "scienza", "conoscenza",
    "ragionamento", "intelligenza", "sistema", "progetto",
    "esempio", "domanda", "risposta", "verita", "amore", "vita",
    "gravita", "pinguino", "fotosintesi", "perche", "quanto",
    "quale", "come", "stai", "chiami", "cielo", "pioggia",
    "neve", "vento", "fuoco", "cavallo", "mucca", "pecora",
    "capra", "maiale", "gallina", "anatra", "serpente",
    "farfalla", "ape", "formica", "ragno", "lupo", "volpe",
    "orso", "topo", "elefante", "scimmia", "gufo", "aquila",
    "pane", "formaggio", "macchina", "treno", "aereo", "nave",
    "strada", "ponte", "stazione", "mercato", "negozio", "banca",
    "museo", "teatro", "chiesa", "castello", "giardino", "cucina",
    "camera", "finestra", "porta", "sedia", "letto", "somma",
    "moltiplica", "dividi", "numeri", "fantastico", "perfetto",
    "esatto", "davvero", "continua", "aiuto", "mille", "prego",
    # Russian core vocabulary (Cyrillic, ё normalized to е). Typo
    # correction only matches candidates sharing the first letter,
    # so Cyrillic entries can never "correct" Latin words or the
    # reverse; they make Russian typos land on Russian words.
    "привет", "здравствуйте", "спасибо", "пожалуйста", "извини",
    "прости", "хорошо", "плохо", "сегодня", "завтра", "вчера",
    "столица", "россия", "москва", "петербург", "сибирь", "байкал",
    "волга", "объясни", "расскажи", "напиши", "функция", "функцию",
    "запомни", "переведи", "значит", "означает", "разница", "между",
    "сравни", "вызывает", "причина", "умеешь", "можешь", "дела",
    "свидания", "доброе", "утро", "вечер", "ночи", "собака", "кошка",
    "птица", "пингвин", "фотосинтез", "гравитация", "дождь", "вода",
    "земля", "солнце", "луна", "небо", "человек", "люди", "время",
    "день", "ночь", "неделя", "месяц", "год", "язык", "слово",
    "вопрос", "ответ", "знание", "память", "компьютер", "программа",
    "код", "ошибка", "пример", "наука", "математика", "физика",
    "химия", "биология", "история", "география", "энергия", "свет",
    "тепло", "клетка", "атом", "кислород", "планета", "звезда",
    "животное", "млекопитающее", "рыба", "дерево", "цветок",
    "растение", "река", "гора", "море", "озеро", "остров", "лес",
    "город", "страна", "книга", "школа", "дом", "друг", "семья",
    "ребенок", "мужчина", "женщина", "любовь", "правда", "жизнь",
    "работа", "деньги", "число", "процент", "умножить", "разделить",
    "вычисли", "посчитай", "реши", "составь", "план", "предскажи",
    "помнишь", "находится", "официальный", "является", "очень",
    "тоже", "только", "уже", "еще", "сейчас", "потом", "конечно",
    "хочу", "нужно", "можно", "знаю", "думаю", "люблю", "нравится",
    "грустно", "скучно", "интересно", "круто", "отлично", "здорово",
    "понятно", "анекдот", "погода", "устал", "устала", "глупая",
    "умная", "живая", "чувства", "английски", "русский", "русском",
    "франция", "германия", "словакия", "чехия", "польша", "испания",
    "италия", "португалия", "нидерланды", "япония", "китай",
    "украина", "беларусь", "казахстан", "европа", "париж", "лондон",
    "берлин", "варшава", "прага", "вена", "рим", "лиссабон",
    "братислава", "киев", "минск", "казань", "новосибирск",
    "екатеринбург", "владивосток", "красноярск", "самара", "омск",
    "челябинск", "уфа", "волгоград", "пермь", "воронеж", "саратов",
    "конь", "лошадь", "корова", "овца", "коза", "мышь", "волк",
    "лиса", "заяц", "медведь", "лев", "тигр", "слон", "обезьяна",
    "акула", "лягушка", "змея", "бабочка", "пчела", "муравей",
    "паук", "сова", "орел", "утка", "курица", "лебедь", "хлеб",
    "молоко", "яблоко", "цвет", "музыка", "песня", "сердце", "мозг",
    "тело", "глаз", "ухо", "рука", "нога", "голова", "еда", "мама",
    "папа", "сестра", "брат", "друг", "учитель", "студент", "врач",
    "машина", "поезд", "самолет", "корабль", "дорога", "мост",
    "улица", "магазин", "рынок", "больница", "музей", "театр",
    "церковь", "замок", "сад", "кухня", "комната", "окно", "дверь",
    "стол", "стул", "кровать", "большой", "маленький", "новый",
    "старый", "быстрый", "медленный", "теплый", "холодный",
    "красный", "синий", "зеленый", "белый", "черный", "желтый",
    "счастливый", "печальный", "важный", "легкий", "трудный",
    "сколько", "почему", "когда", "зачем", "откуда", "куда",
    "интересное", "интересный", "интересная",
    "большой", "большое", "большая", "большие", "русского",
    "русской", "русскую", "русских", "сказать", "будет", "быть",
    "может", "можно", "нужно", "надо", "хочу", "хочешь", "знаю",
    "знаешь", "думаю", "люблю", "нравится", "какой", "какая",
    "какое", "какие", "такой", "такая", "такое", "этот", "эта",
    "эти", "который", "которая", "которое", "которые",
    "compare", "comparison", "capital", "animal", "color", "idea",
    "multiplies", "multiplying",
    "error", "hotel", "radio", "piano", "guitar", "banana",
    "chocolate", "coffee", "tea", "sugar", "salt", "rice", "pasta",
    "soup", "salad", "apple", "orange", "lemon", "grape", "tomato",
    "potato", "onion", "carrot", "cheese", "milk", "bread", "egg",
    "meat", "chicken", "fish", "bird", "dog", "cat", "horse", "cow",
    "sheep", "goat", "pig", "duck", "bear", "wolf", "fox", "mouse",
    "snake", "frog", "butterfly", "bee", "ant", "spider", "turtle",
    "lion", "tiger", "elephant", "monkey", "house", "school", "book",
    "city", "country", "river", "mountain", "forest", "sea", "lake",
    "island", "beach", "desert", "valley", "cave", "stone", "sand",
    "sky", "cloud", "rain", "snow", "wind", "fire", "ice", "air",
    "mother", "father", "sister", "brother", "daughter", "son",
    "grandmother", "grandfather", "aunt", "uncle", "baby", "girl",
    "boy", "woman", "man", "friend", "family", "wife", "husband",
    "table", "chair", "bed", "door", "window", "wall", "floor",
    "garden", "street", "market", "shop", "bank", "hospital",
    "museum", "theatre", "cinema", "park", "station", "airport",
    "church", "castle", "tower", "car", "bus", "train", "airplane",
    "ship", "bicycle", "journey", "map", "ticket", "passport",
    "driver", "morning", "afternoon", "week", "month", "year",
    "hour", "minute", "second", "today", "yesterday", "tomorrow",
    "spring", "summer", "autumn", "winter", "monday", "tuesday",
    "wednesday", "thursday", "friday", "saturday", "sunday",
    "doctor", "nurse", "engineer", "lawyer", "writer", "artist",
    "musician", "actor", "cook", "waiter", "farmer", "programmer",
    "scientist", "journalist", "judge", "phone", "screen", "keyboard",
    "file", "folder", "internet", "email", "password", "user",
    "data", "network", "battery", "camera", "printer", "love",
    "joy", "fear", "anger", "surprise", "hope", "peace", "war",
    "life", "death", "dream", "thought", "feeling", "smile",
    "shirt", "trousers", "dress", "skirt", "coat", "shoe", "hat",
    "glove", "scarf", "sock", "jacket", "pocket", "football",
    "basketball", "tennis", "swimming", "cycling", "skiing", "chess",
    "ball", "team", "player", "match", "goal", "victory", "defeat",
    "champion", "medal", "head", "eye", "ear", "nose", "mouth",
    "tooth", "tongue", "neck", "shoulder", "arm", "hand", "finger",
    "leg", "foot", "knee", "heart", "blood", "bone", "skin", "hair",
    "back", "stomach", "lung", "big", "small", "new", "old", "good",
    "bad", "fast", "slow", "hot", "cold", "happy", "sad", "easy",
    "difficult", "important", "interesting", "pretty", "ugly",
    "tall", "short", "long", "strong", "weak", "rich", "poor",
    "young", "free", "busy", "tired", "red", "blue", "green",
    "yellow", "black", "white", "grey", "brown", "pink", "purple",
    # Run 10 bug hunt: valid everyday/code words the corrector was
    # rewriting into foreign lookalikes (string->strong, print->point,
    # prefer->preved, better->battery, divided->divide).
    "string", "print", "quantum", "prefer", "better", "biggest",
    "bigger", "divided", "divide", "times", "plus", "minus", "legs",
    "days", "does", "leap", "present", "birthday", "homework",
    "flat", "with", "the", "they", "them", "about", "would", "could",
    "terrible", "awful", "yay", "mate", "gimme", "wanna", "gonna",
    "sucks", "bro", "learn", "school", "really", "color", "sun",
    "earth", "planet", "jupiter", "saturn", "hamlet", "author",
    "written", "zero", "one", "two", "three", "four", "six",
    "seven", "eight", "nine", "ten", "eleven", "twelve", "twenty",
    "thirty", "forty", "fifty", "sixty", "seventy", "eighty",
    "ninety", "hundred", "thousand", "million",
    # Slovak/Czech conversational forms (hladny->hlavne, skole->sole,
    # parada->praha, myslis->mysliet, robime->robim were the bugs)
    "hladny", "hladna", "smutno", "nudim", "nudis", "robime",
    "myslis", "skole", "skola", "parada", "dik", "hrozne", "strasne",
    "matikou", "matiku", "matika", "psy", "psov", "zly", "maj",
    "naucim", "napisal", "napisala", "modre", "modry", "nebo",
    "mackou", "macka", "macky", "psom", "psa", "psovi",
    "jsem", "unaveny", "unavena", "smutny", "smutna", "stastny",
    "stastna", "vecer", "dnes", "zajtra", "ist", "vonku", "doma",
    # Slang/filler (run 11): valid words, never typo-correct them
    # into lookalikes (yeah->year was the bug).
    "hm", "hmm", "ok", "okay", "cool", "right", "lol", "btw",
    "pls", "plz", "thx", "gonna", "wanna", "gotta", "idk", "dik",
    "diky", "hej", "yeah", "yep", "nope", "nah", "script",
    "skript", "jednoduchy", "jednoduchy", "simple", "something",
    "anything", "hear", "prints", "print", "thinking", "means", "some", "any",
    "mean", "laughing",
    # Ukrainian core vocabulary (run 11). Cyrillic entries can only
    # correct Cyrillic typos; shared spellings with Russian are
    # protected by _CANDIDATE_LANG language filtering.
    "привіт", "вітаю", "дякую", "будь", "ласка", "столиця",
    "україна", "україни", "київ", "львів", "харків", "одеса",
    "поясни", "розкажи", "напиши", "функція", "функцію", "скрипт",
    "простий", "запам'ятай", "переклади", "означає", "різниця",
    "між", "порівняй", "викликає", "причина", "сьогодні",
    "завтра", "вчора", "добре", "погано", "справи", "можеш",
    "вмієш", "побачення", "доброго", "ранку", "вечора",
    "пташка", "пінгвін", "кішка", "собака", "тварина", "ссавець",
    "фотосинтез", "гравітація", "дощ", "вода", "земля", "сонце",
    "місяць", "небо", "людина", "люди", "час", "день", "ніч",
    "тиждень", "місяць", "рік", "мова", "слово", "питання",
    "відповідь", "знання", "пам'ять", "комп'ютер", "програма",
    "код", "помилка", "приклад", "наука", "математика", "фізика",
    "хімія", "біологія", "історія", "географія", "енергія",
    "світло", "тепло", "клітина", "атом", "кисень", "планета",
    "зірка", "риба", "дерево", "квітка", "рослина", "річка",
    "гора", "море", "озеро", "острів", "ліс", "місто", "країна",
    "книга", "школа", "будинок", "друг", "сім'я", "дитина",
    "чоловік", "жінка", "кохання", "правда", "життя", "робота",
    "гроші", "число", "відсоток", "помножити", "поділити",
    "обчисли", "порахуй", "розв'яжи", "склади", "план",
    "передбач", "пам'ятаєш", "знаходиться", "офіційна", "дуже",
    "теж", "також", "тільки", "вже", "ще", "зараз", "потім",
    "разом", "звичайно", "може", "хочу", "треба", "можна",
    "знаю", "думаю", "люблю", "подобається", "сумно", "нудно",
    "цікаво", "чудово", "зрозуміло", "жарт", "погода", "втомився",
    "втомилася", "дурна", "розумна", "жива", "почуття",
    "англійською", "українською", "українська", "франція",
    "німеччина", "словаччина", "чехія", "польща", "іспанія",
    "італія", "португалія", "нідерланди", "японія", "китай",
    "білорусь", "казахстан", "європа", "париж", "лондон",
    "берлін", "варшава", "прага", "відень", "рим", "лісабон",
    "братислава", "мінськ", "дніпро", "дністер", "дунай",
    "карпати", "крим", "область", "кінь", "корова", "вівця",
    "коза", "миша", "вовк", "лисиця", "ведмідь", "лев", "тигр",
    "слон", "мавпа", "акула", "жаба", "змія", "метелик", "бджола",
    "мураха", "павук", "сова", "орел", "качка", "курка", "лебідь",
    "хліб", "молоко", "яблуко", "колір", "музика", "пісня",
    "серце", "мозок", "тіло", "око", "вухо", "рука", "нога",
    "голова", "їжа", "мама", "тато", "сестра", "брат", "вчитель",
    "студент", "лікар", "машина", "поїзд", "літак", "корабель",
    "дорога", "міст", "вулиця", "магазин", "ринок", "лікарня",
    "музей", "театр", "церква", "замок", "сад", "кухня",
    "кімната", "вікно", "двері", "стіл", "стілець", "ліжко",
    "великий", "малий", "новий", "старий", "швидкий", "повільний",
    "теплий", "холодний", "червоний", "синій", "зелений", "білий",
    "чорний", "жовтий", "щасливий", "сумний", "важливий",
    "легкий", "важкий", "скільки", "чому", "коли", "навіщо",
    "звідки", "куди", "цікавий", "цікава", "цікаве",
    "кішкою", "собакою", "пташкою", "твариною", "ссавцем",
    "рибою", "країною", "містом", "річкою", "горою", "морем",
    "землею", "водою", "книгою", "школою", "сім'єю", "роботою",
    "україні", "франції", "німеччини", "словаччини", "чехії",
    "польщі", "іспанії", "італії", "португалії", "японії",
    "європі", "києві", "львові", "кішку", "собаку", "пташку", "сказати", "буде",
    "рибу", "країну", "гравітацію", "столицю", "різницю",
    "причину", "програму", "помилку", "планету",
    # Bulgarian core vocabulary (run 17). Cyrillic entries can
    # only correct Cyrillic typos; shared spellings with
    # Russian/Ukrainian are protected by _CANDIDATE_LANG.
    "здравей", "здравейте", "благодаря", "моля", "столицата",
    "българия", "софия", "пловдив", "варна", "бургас", "русе",
    "обясни", "напиши", "функция", "функцията", "която",
    "събира", "числа", "колко", "прави", "какво", "можеш",
    "правиш", "запомни", "разлика", "между", "причинява",
    "означава", "преведи", "официалният", "говорят", "намира",
    "пингвин", "пингвинът", "птица", "куче", "котка",
    "бозайник", "животно", "фотосинтеза", "фотосинтезата",
    "гравитация", "дъжд", "вода", "земя", "слънце", "луна",
    "небе", "човек", "хора", "време", "времето", "ден", "нощ",
    "седмица", "година", "години", "правим", "език", "дума",
    "въпрос", "отговор", "знание",
    "памет", "компютър", "програма", "код", "грешка", "пример",
    "наука", "математика", "физика", "химия", "биология",
    "история", "география", "енергия", "светлина", "клетка",
    "атом", "кислород", "планета", "звезда", "риба", "дърво",
    "цвете", "растение", "река", "планина", "море", "езеро",
    "остров", "гора", "град", "държава", "книга", "училище",
    "къща", "приятел", "семейство", "дете", "мъж", "жена",
    "любов", "истина", "живот", "работа", "пари", "процент",
    "изчисли", "пресметни", "реши", "план", "предскажи",
    "помниш", "утро", "вечер", "довиждане", "чао", "мерси",
    "английски", "български", "словашки", "дунав", "витоша",
    "рила", "пирин", "родопи", "мусала", "тракия", "област",
    "сравни", "разкажи", "казва", "чувстваш", "виц", "тъжен",
    "уморен", "щастлив", "гладен", "интересно", "страхотно",
    "браво", "наистина", "продължи", "кон", "крава", "овца",
    "коза", "мишка", "вълк", "лисица", "заек", "мечка", "лъв",
    "тигър", "слон", "маймуна", "акула", "жаба", "змия",
    "пеперуда", "пчела", "мравка", "паяк", "бухал", "орел",
    "патица", "кокошка", "лебел", "хляб", "мляко", "ябълка",
    "цвят", "музика", "песен", "сърце", "мозък", "тяло",
    "око", "ухо", "ръка", "крак", "глава", "храна", "майка",
    "баща", "сестра", "брат", "учител", "студент", "лекар",
    "кола", "влак", "самолет", "кораб", "път", "мост",
    "улица", "магазин", "пазар", "болница", "музей", "театър",
    "църква", "замък", "градина", "кухня", "стая", "прозорец",
    "врата", "маса", "стол", "легло", "голям", "малък", "нов",
    "стар", "бърз", "бавен", "топъл", "студен", "червен",
    "син", "зелен", "бял", "черен", "жълт", "щастлив",
    "тъжен", "важен", "лесен", "труден", "защо", "кога",
    "къде", "откъде", "накъде", "zorblax",
}

# \u0100-\u024f (Latin Extended-A/B) keeps Romanian \u0219/\u021b
# and Hungarian \u0151/\u0171 inside one token instead of splitting
# "mul\u021bumesc" into "mul" + "umesc" for the typo corrector.
TOKEN_RE = re.compile(
    r"[A-Za-zÀ-ž\u0100-\u024fЀ-ӿ0-9_']+"
    r"|[^\sA-Za-zÀ-ž\u0100-\u024fЀ-ӿ0-9_']")


def strip_accents(text: str) -> str:
    # й/ї/ў decompose under NFKD (й -> и + breve) but are distinct
    # letters, not accented variants: "русский" must not become
    # "русскии". ё -> е is kept, as Russian is often written with е.
    protected = (text.replace("й", "\ue000").replace("Й", "\ue001")
                 .replace("ї", "\ue002").replace("Ї", "\ue003")
                 .replace("ў", "\ue004").replace("Ў", "\ue005"))
    stripped = "".join(
        c for c in unicodedata.normalize("NFKD", protected)
        if not unicodedata.combining(c))
    return (stripped.replace("\ue000", "й").replace("\ue001", "Й")
            .replace("\ue002", "ї").replace("\ue003", "Ї")
            .replace("\ue004", "ў").replace("\ue005", "Ў"))


def normalize(text: str) -> str:
    # ß has no NFKD decomposition; German orthography transliterates it
    # to "ss" (heißt -> heisst), so do that before stripping accents.
    text = text.replace("ß", "ss").replace("ẞ", "SS")
    # French ligatures have no NFKD decomposition either.
    text = text.replace("œ", "oe").replace("Œ", "OE") \
        .replace("æ", "ae").replace("Æ", "AE")
    # Polish ł has no NFKD decomposition either (Łódź -> lodz).
    text = text.replace("ł", "l").replace("Ł", "L")
    return " ".join(strip_accents(text).lower().strip().split())


def transliterate(text: str) -> str:
    """German umlaut transliteration: ä->ae, ö->oe, ü->ue, ß->ss."""
    out = text.lower()
    for src, dst in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        out = out.replace(src, dst)
    return normalize(out)


# German compound parts: splitting long compounds (Hauptstadt ->
# haupt + stadt, Sonnensystem -> sonnen + system) lets a query for a
# part match templates indexed under the whole compound and vice versa.
COMPOUND_PARTS = (
    "hauptstadt", "haupt", "stadt", "sonnensystem", "sonnen", "system",
    "schwerkraft", "kraft", "wasserstoff", "sauerstoff", "stoff",
    "schildkrote", "schild", "krote", "schmetterling", "flugzeug",
    "flug", "zeug", "computer", "programm", "sprache", "wort",
    "buch", "schule", "kindergarten", "garten", "krankenhaus",
    "kranken", "haus", "bahnhof", "bahn", "hof", "flughafen",
    "hafen", "fernseher", "fern", "seher", "handy", "telefon",
    "zeitung", "zeit", "wetter", "regen", "schnee", "wind",
    "erde", "mond", "stern", "planet", "tier", "pflanze",
    "baum", "blume", "wasser", "feuer", "luft", "licht",
)


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text)


_ELISION_PREFIXES = {"l", "d", "j", "n", "s", "t", "c", "m", "qu",
                     "jusqu", "lorsqu", "puisqu", "quoiqu"}


def words(text: str) -> list[str]:
    """Word tokens, with French elisions split: l'eau -> [l, eau],
    qu'est-ce -> [qu, est, ce] (hyphen already separates), so the
    content word is indexed and detectable instead of the glued form.
    """
    result: list[str] = []
    for token in tokenize(text):
        lowered = token.lower()
        if "'" in lowered or "’" in lowered:
            parts = re.split(r"['’]", lowered)
            if len(parts) == 2 and parts[0] in _ELISION_PREFIXES \
                    and parts[1]:
                result.extend(parts)
                continue
            if all(part.isalnum() for part in parts if part):
                result.append(lowered.replace("’", "'"))
                continue
        if lowered.isalnum():
            result.append(lowered)
    return result


def keywords(text: str) -> list[str]:
    seen: list[str] = []
    # Both the diacritics-stripped form (madchen) and the German
    # transliteration (maedchen) are indexed, so either spelling of a
    # query matches either spelling in a template.
    candidates = words(normalize(text)) + words(transliterate(text))
    if any("\u0400" <= c <= "\u04ff" for c in text):
        # Cyrillic terms are also indexed transliterated (москва /
        # moskva), so either spelling of a query matches either
        # spelling in a template.
        candidates += words(transliterate_cyrillic(text))
    for w in candidates:
        if w not in STOPWORDS and w not in FILLER_WORDS \
                and (len(w) > 2 or w.isdigit()
                                   or len(w) == 2) and w not in seen:
            seen.append(w)
            for part in COMPOUND_PARTS:
                if part != w and len(w) > len(part) + 2 and (
                        w.startswith(part) or w.endswith(part)) \
                        and part not in seen:
                    seen.append(part)
    return seen


def edit_distance(a: str, b: str, max_distance: int = 3) -> int:
    """Levenshtein distance with an early-exit cap."""
    if abs(len(a) - len(b)) > max_distance:
        return max_distance + 1
    previous = list(range(len(b) + 1))
    prev_prev = None
    for i, ca in enumerate(a, 1):
        current = [i]
        row_min = i
        for j, cb in enumerate(b, 1):
            best = min(previous[j] + 1, current[j - 1] + 1,
                       previous[j - 1] + (ca != cb))
            # Adjacent transposition is one typo, not two
            # (wiht->with, worte->wrote, teh->the).
            if prev_prev is not None and j > 1 and ca == b[j - 2] \
                    and a[i - 2] == cb:
                best = min(best, prev_prev[j - 2] + 1)
            current.append(best)
            row_min = min(row_min, best)
        if row_min > max_distance:
            return max_distance + 1
        prev_prev, previous = previous, current
    return previous[-1]


def damerau_levenshtein(a: str, b: str) -> int:
    """True Damerau-Levenshtein distance (adjacent transposition = 1,
    and a substring may be edited more than once, unlike the capped
    optimal-string-alignment in edit_distance). Used to rank heavy
    typo candidates where several edits hit one word."""
    da: dict[str, int] = {}
    maxdist = len(a) + len(b)
    d = [[0] * (len(b) + 2) for _ in range(len(a) + 2)]
    d[0][0] = maxdist
    for i in range(len(a) + 1):
        d[i + 1][0] = maxdist
        d[i + 1][1] = i
    for j in range(len(b) + 1):
        d[0][j + 1] = maxdist
        d[1][j + 1] = j
    for i in range(1, len(a) + 1):
        db = 0
        for j in range(1, len(b) + 1):
            i1 = da.get(b[j - 1], 0)
            j1 = db
            cost = 1
            if a[i - 1] == b[j - 1]:
                cost = 0
                db = j
            d[i + 1][j + 1] = min(
                d[i][j] + cost,          # substitution
                d[i + 1][j] + 1,         # insertion
                d[i][j + 1] + 1,         # deletion
                d[i1][j1] + (i - i1 - 1) + 1 + (j - j1 - 1),
            )                            # transposition
        da[a[i - 1]] = i
    return d[len(a) + 1][len(b) + 1]


def consonant_skeleton(word: str) -> str:
    """Vowel-dropped skeleton: what->wht, capital->cptl,
    slovakia->slvk. Heavy typos usually keep consonants in order
    while vowels drop/swap, so an unambiguous skeleton match is a
    strong correction signal even at edit distance 2-3."""
    w = normalize(word)
    if len(w) <= 2:
        return w
    return w[0] + "".join(c for c in w[1:] if c not in "aeiou")


# Function/question words heavy-typo correction may restore even
# from 3-letter fragments (wht->what, hwo->how, wyh->why).
_FUNCTION_WORDS = {
    "what", "why", "how", "when", "where", "who", "which", "the",
    "and", "you", "are", "does", "did", "can", "could", "would",
    "should", "make", "write", "code", "please", "thanks", "hello",
    "capital", "make", "game", "calculator",
}


def heavy_typo_candidates(word: str,
                          vocabulary) -> list[tuple[int, str]]:
    """Ranked heavy-typo corrections for one word.

    Combines Damerau-Levenshtein distance with consonant-skeleton
    equality; a candidate must share the first letter (or be a
    skeleton match) so valid unknown words are not rewritten into
    unrelated lookalikes. Returns [(score, candidate), ...] best
    first; empty when nothing is close enough.
    """
    w = normalize(word)
    if len(w) < 3 or not w.isalpha():
        return []
    skeleton = consonant_skeleton(w)
    scored: list[tuple[int, str]] = []
    for candidate in vocabulary:
        if not candidate.isalpha() or candidate == w:
            continue
        if abs(len(candidate) - len(w)) > 3:
            continue
        dist = damerau_levenshtein(w, candidate)
        skel_match = consonant_skeleton(candidate) == skeleton
        # Skeleton equality alone is too weak: tuple/teplo share the
        # skeleton tpl but are different words in different languages
        # (run 14 checker). The discount needs the first two letters
        # to agree as well (slovkia/slovakia, captial/capital), or a
        # function-word candidate (wht/what).
        if skel_match and (candidate[:2] == w[:2]
                           or candidate in _FUNCTION_WORDS):
            dist = min(dist, 1)
        limit = 1 if len(w) <= 4 else 2 if len(w) <= 7 else 3
        if dist > limit:
            continue
        if candidate[0] != w[0] and not skel_match:
            continue
        scored.append((dist, candidate))
    scored.sort()
    return scored[:5]


def rank_typo_candidates(word: str, vocabulary,
                         language: str | None = None,
                         candidate_langs: dict | None = None
                         ) -> list[tuple[float, str]]:
    """Rank typo corrections by a combined score (run 17).

    heavy_typo_candidates returns bare edit distance, which ties
    constantly (captial -> capital/capitol). This ranker scores
    each candidate on distance, consonant-skeleton equality,
    shared prefix length, length difference and (when known)
    language match, so the intended word wins ties instead of
    the alphabetically first one. Lower score is better; the
    caller still refuses ambiguous near-ties. Candidates from a
    different language than ``language`` are dropped when
    ``candidate_langs`` maps word -> set of language codes.
    """
    w = normalize(word)
    if len(w) < 3 or not w.isalpha():
        return []
    skeleton = consonant_skeleton(w)
    scored: list[tuple[float, str]] = []
    for candidate in vocabulary:
        if not candidate.isalpha() or candidate == w:
            continue
        if abs(len(candidate) - len(w)) > 3:
            continue
        if language and candidate_langs:
            langs = candidate_langs.get(candidate)
            if langs and language not in langs:
                continue
        dist = damerau_levenshtein(w, candidate)
        skel_match = consonant_skeleton(candidate) == skeleton
        if skel_match and (candidate[:2] == w[:2]
                           or candidate in _FUNCTION_WORDS):
            dist = min(dist, 1)
        limit = 1 if len(w) <= 4 else 2 if len(w) <= 7 else 3
        if dist > limit:
            continue
        if candidate[0] != w[0] and not skel_match:
            continue
        prefix = 0
        for a, b in zip(w, candidate):
            if a != b:
                break
            prefix += 1
        score = (dist * 10 - prefix * 1.5
                 - (3 if skel_match else 0)
                 + abs(len(candidate) - len(w)) * 2
                 - (2 if candidate in _FUNCTION_WORDS else 0))
        scored.append((round(score, 2), candidate))
    scored.sort()
    return scored[:5]


@dataclass
class Intent:
    name: str
    confidence: float
    entities: dict = field(default_factory=dict)
    concepts: list[str] = field(default_factory=list)
    corrected_text: str = ""
    corrections: dict = field(default_factory=dict)


# Ordered intent patterns. Earlier = more specific. Patterns run against
# normalized text (lowercase, diacritics stripped, synonyms applied), so
# Slovak written without diacritics matches the same rules.
_PATTERNS: list[tuple[str, re.Pattern, float]] = [
    # Run 10 bug hunt: everyday question shapes that used to fall
    # through to statement/ask_is with the first verb as "topic"
    # (how many -> unknown about "many", who wrote -> "wrote").
    # These run before the generic copula patterns below.
    ("how_many", re.compile(r"(?:how many|how much) (?!\d|(?:better|worse|smarter|different|longer|shorter|more|less)\b)(.+?)\??$"), 0.92),
    ("how_many", re.compile(r"(?:kolko|kolik) (?!je (?:\d|hodin)|hodin)(.+?)\??$"), 0.9),
    ("who_wrote", re.compile(r"who (?:wrote|write|authored) (?:the )?(?:book )?(.+?)\??$"), 0.92),
    ("who_wrote", re.compile(r"(?:kto|kdo) (?:napisal|napisala|napsal|napsala) (.+?)\??$"), 0.92),
    ("superlative", re.compile(r"(?:what is the |whats the |which is the )?(biggest|largest|smallest|tallest|longest|fastest|heaviest) (.+?)\??$"), 0.92),
    ("superlative", re.compile(r"(?:aka|aky|ake|jaka|jaky|jake) je (najvacsia|najvacsi|najvacsie|najmensia|najmensi|nejvetsi|najdlhsia|najrychlejsia) (.+?)\??$"), 0.92),
    ("compare_size", re.compile(r"which is (bigger|larger|smaller|taller|heavier|faster),? (.+?) or (.+?)\??$"), 0.92),
    ("compare_size", re.compile(r"(?:ktora|ktory|ktera|ktery) je (vacsia|vacsi|mensia|mensi|vetsi),? (.+?) (?:alebo|nebo|a) (.+?)\??$"), 0.9),
    ("preference", re.compile(r"which (?:one )?(?:is better|do you prefer|would you prefer|is best)\??$"), 0.9),
    ("preference", re.compile(r"(?:ktory|ktora|ktore) je (?:lepsi|lepsia|lepsie|najlepsi)\??$"), 0.9),
    ("opinion", re.compile(r"what do you think (?:about|of) (.+?)\??$"), 0.92),
    ("opinion", re.compile(r"(?:co si myslis|co si myslite|jaky mas nazor|aky mas nazor) (?:o|na) (.+?)\??$"), 0.92),
    ("opinion", re.compile(r"do you (?:like|love|enjoy|hate) (.+?)\??$"), 0.92),
    ("opinion", re.compile(r"(?:mas|mate) (?:rad|rada|radi) (.+?)\??$"), 0.92),
    ("opinion", re.compile(r"(?:lubis|milujes|nenavidis) (.+?)\??$"), 0.9),
    ("opinion", re.compile(r"can you (dream|sleep|eat|drink|feel|think|learn|sing|dance)\??$"), 0.9),
    ("help_request", re.compile(r"(?:can|could|will) (?:you|u) help (?:me )?(?:with |in )?(.+?)\??$"), 0.92),
    ("help_request", re.compile(r"(?:please )?help me (?:with |in )?(.+?)\??$"), 0.92),
    ("help_request", re.compile(r"(?:pomoz|pomozte|pomuzes|pomozes) mi (?:s |so |pri )?(.+?)\??$"), 0.92),
    ("help_request", re.compile(r"(?:gimme|give me|i need|need) (?:some )?ideas? (?:for|about) (.+?)\??$"), 0.92),
    ("help_request", re.compile(r"(?:daj mi|potrebujem|chcem) (?:nejake )?(?:napady|napad|idey) (?:na|o) (.+?)\??$"), 0.92),
    ("help_request", re.compile(r"(?:ideas?|napady) (?:for|na) (.+?)\??$"), 0.88),
    # Paraphrase-first patterns (run 6 understanding upgrade): the
    # noun forms "rozdiel medzi X a Y" / "difference between X and Y"
    # and polite code/explain requests used to fall into ask_is /
    # what_is patterns further down and get irrelevant answers, even
    # though the knowledge was in the library. Specific paraphrases
    # therefore run before the generic copula patterns.
    ("compare", re.compile(r"(?:aky je |jaky je |what is the |whats the |what's the |che |qual e la |cual es la |quelle est la |was ist der )?(?:rozdiel medzi|rozdil mezi|difference between|differenza (?:c'e |ce )?tra|diferencia entre|difference entre|unterschied zwischen) (.+?) (?:a|and|e|y|et|und) (.+?)\??$"), 0.9),
    ("compare", re.compile(r"(?:porovnaj|porovnej|compare|confronta|compara|vergleiche|vergleich) (?:mi )?(?:rozdiel medzi |the difference between )?(.+?) (?:a|and|e|y|et|und|con|with) (.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"(?:could you |can you |please )?(?:write|code|create|make) (?:me )?(?:a |an )?(?:python )?(?:function|func|program|code) (?:that |to |which )?(.+)"), 0.93),
    ("how_to_code", re.compile(r"(?:write|code) (?:me )?(?:python )?(?:func|function) (.+)"), 0.92),
    ("how_to_code", re.compile(r"how do i (?:print|write|code|make) (.+?) in python"), 0.92),
    ("how_to_code", re.compile(r"(?:napis|urob|vytvor) (?:mi )?(?:v pythone )?(?:cyklus|kalkulacku|program|kod|funkciu|function) ?(.*)"), 0.92),
    ("how_to_code", re.compile(r"(?:urob|napis) (?:mi )?(.+?) v pythone"), 0.9),
    ("how_to_code", re.compile(r"(?:vies|dokazes|mozes|mohol by si) (?:mi )?(?:napisat|nakodovat|naprogramovat|urobit) (?:mi )?(?:python )?function (?:ktora |co |na |aby )?(.+)"), 0.93),
    ("how_to_code", re.compile(r"(?:napis|urob|vytvor) (?:mi )?(?:python )?function (?:ktora |co |na |aby )?(.+)"), 0.92),
    # Generic code requests (run 11 bug: "can you code me a simple
    # python script?" -> honest-unknown about "code"). A generic
    # script/program/code request is a code request even without a
    # named operation; the engine answers with a verified simple
    # script and asks what it should do next.
    ("how_to_code", re.compile(r"(?:can|could|will) (?:you|u) (?:please )?(?:code|write|make|create|build) (?:me )?(?:a |an |the )?(?:simple |small |easy |basic |advanced )?(?:python )?(calculator|calculate|game|todo(?: list| app)?|password generator|file organizer|sorting visualizer|guess(?:ing)? game) ?(.*)"), 0.95),
    ("how_to_code", re.compile(r"(?:please )?(?:code|write|make|create|build) (?:me )?(?:a |an |the )?(?:simple |small |easy |basic |advanced )?(?:python )?(calculator|calculate|game|todo(?: list| app)?|password generator|file organizer|sorting visualizer|guess(?:ing)? game) ?(.*)"), 0.94),
    ("how_to_code", re.compile(r"(?:napis|urob|vytvor|nakoduj|naprogramuj) (?:mi )?(?:jednoduchu |jednoduchy |malu |maly )?(?:python )?(kalkulacku|hru|todo|generator hesiel|organizator suborov) ?(.*)"), 0.94),
    ("how_to_code", re.compile(r"(?:can|could|will) (?:you|u) (?:please )?(?:code|write|make|create|build) (?:me )?(?:a |an |some |any )?(?:simple |small |easy |basic )?(?:python )?(?:script|program|code|function) ?(.*)"), 0.94),
    ("how_to_code", re.compile(r"(?:please )?(?:code|write|make|create|build) (?:me )?(?:a |an |some |any )?(?:simple |small |easy |basic )?(?:python )?(?:script|program|code|function) ?(.*)"), 0.93),
    ("how_to_code", re.compile(r"(?:can|could) (?:you|u) code (?:something|anything)? ?(?:for me)? ?(.*)"), 0.92),
    ("how_to_code", re.compile(r"(?:napis|urob|vytvor|nakoduj|naprogramuj) (?:mi )?(?:jednoduchy |maly |lahky |jednoduchu )?(?:python )?(?:skript|script|program|kod) ?(.*)"), 0.94),
    ("how_to_code", re.compile(r"(?:vies|dokazes|mozes|muzes|mohol by si|mohl bys) (?:mi )?(?:napisat|napsat|nakodovat|naprogramovat|urobit) (?:mi )?(?:jednoduchy |maly )?(?:python )?(?:skript|script|program|kod|function|funkciu|funkci)? ?(.*)"), 0.94),
    # Creative writing (run 14 checker: "napis mi kratky pribeh o
    # drakovi" fell into what_is about "kratky price o drakovi").
    ("creative", re.compile(r"(?:napis|write|vymysli|vytvor|compose) (?:mi |me )?(?:kratky |kratku |short |a short |a )?(?:pribeh|rozpravku|story|basen|poem|poviedku) (?:o|about) (.+?)\??$"), 0.92),
    ("what_is", re.compile(r"what does (.+?) (?:mean|stand for)\??$"), 0.92),
    ("what_is", re.compile(r"\bwhat (?:is|are) (?:a |an )?(?!the capital\b)(?![0-9])(?!.*\bcapital of\b)(?:the )?(.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\b(?:why|preco|proc|warum|porque|pourquoi|perche) (?:is|are|does|do|je|su|jsou|ist|sind|es|son|est|sont|e|sono)? ?(.+?)\??$"), 0.86),
    ("what_is", re.compile(r"(?:could you |can you |please )?(?:explain|describe|define) (?:what (?:is|are) (?:a |an |the )?)?(.+)"), 0.9),
    ("what_is", re.compile(r"(?:vies|dokazes|mozes) (?:mi )?vysvetlit (?:mi )?(?:co je (?:to )?|what is (?:a |an |the )?)?(.+)"), 0.9),
    ("what_is", re.compile(r"vysvetli (?:mi |el )?(?:co je (?:to )?)?(.+)"), 0.9),
    # Portuguese patterns (normalized text: diacritics stripped,
    # funcao->function, escreve->napis, compara->porovnaj).
    ("teach_fact", re.compile(r"(?:lembra|recorda|aprende|memoriza)(?: que)?,? que (.+?) e (?:um |uma |o |a )?(.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) esta para (.+?) como (.+?) esta para (?:que|\?)"), 0.92),
    ("compare", re.compile(r"(?:qual e a )?(?:diferenca entre) (.+?) e (.+?)\??$"), 0.92),
    ("capital", re.compile(r"(?:qual e a capital de|capital de|que cidade e a capital de) (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:resolve|resolva) (.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:converte|converter) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) (?:para|em) ([a-z/]+)"), 0.95),
    ("math", re.compile(r"(?:quanto e|calcula) (?:o )?([0-9]+(?:[.,][0-9]+)?)\s*% (?:de) ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:quanto e|quanto da|calcula|calcular) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(que dia e hoje|que horas sao|qual e a data de hoje|que data e hoje)"), 0.95),
    ("causal", re.compile(r"o que causa (.+?)\??$"), 0.9),
    ("causal", re.compile(r"qual e a causa de (.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bporque (?:e|sao)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"o que (?:e|significa) (?:o |a |os |as )?(.+?)\??$"), 0.9),
    ("what_is", re.compile(r"\bque (?:significa|quer dizer) (.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"(?:podes )?(?:napis) (?:uma |um )?(?:python )?function (?:que |para )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"(?:podes )?(?:escrever|programar|codificar) (.+)"), 0.9),
    ("plan", re.compile(r"(?:faz|cria|prepara) (?:um )?plano (?:para|de) (.+)"), 0.9),
    ("plan", re.compile(r"como (?:posso|devo) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:preve|prediz|prever) (.+)"), 0.9),
    ("memory_query", re.compile(r"o que (?:lembras|recordas)(?: sobre (.+))?"), 0.9),
    ("translate", re.compile(r"como se diz (.+?) em (ingles|portugues|eslovaco)"), 0.95),
    ("translate", re.compile(r"o que significa (.+?) em (ingles|portugues)"), 0.93),
    ("located", re.compile(r"(?:o |a )?(.+?) fica em (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"\b(?:o |a )?(.+?) e (?:um |uma )(.+?)\??$"), 0.88),
    # Dutch patterns (normalized text: diacritics stripped,
    # hoofdstad->capital, functie->function, schrijf->napis,
    # vergelijk->porovnaj, verklaar->vysvetli). Placed before the
    # Italian/Polish blocks so "capital van ..." is not stolen by
    # the Polish bare-capital pattern.
    ("teach_fact", re.compile(r"(?:onthoud|onthoudt|herinner je|bewaar)(?: dat)?,? dat (.+?) (?:een |de |het )?(.+?) is\??$"), 0.97),
    ("teach_fact", re.compile(r"(?:onthoud|onthoudt|herinner je|bewaar)(?: dat)?,? dat (.+?) is (?:een |de |het )?(.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) verhoudt zich tot (.+?) als (.+?) tot (?:wat|\?)"), 0.92),
    ("analogy", re.compile(r"(.+?) staat tot (.+?) als (.+?) tot (?:wat|\?)"), 0.92),
    ("compare", re.compile(r"(?:wat is het )?(?:verschil tussen) (?:een |de |het )?(.+?) en (?:een |de |het )?(.+?)\??$"), 0.92),
    ("compare", re.compile(r"porovnaj (?:een |de |het )?(.+?) (?:en|met) (?:een |de |het )?(.+?)\??$"), 0.9),
    ("official_language", re.compile(r"(?:wat is de officiele taal van|welke taal is officieel in|wat is de taal van) (.+?)\??$"), 0.95),
    ("official_language", re.compile(r"welke taal (?:spreken ze|spreekt men|wordt gesproken) in (.+?)\??$"), 0.93),
    ("capital", re.compile(r"(?:wat is de capital van|welke stad is de capital van|capital van) (.+?)\??$"), 0.95),
    ("equation", re.compile(r"los (.+=[^=]+?) op\??$"), 0.95),
    ("equation", re.compile(r"(?:los op|oplossen)[: ]+(.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:reken|converteer|zet om) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) (?:om naar|naar|in) ([a-z/]+)"), 0.95),
    ("convert", re.compile(r"(?:hoeveel is) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) in ([a-z/]+)"), 0.9),
    ("math", re.compile(r"(?:hoeveel is|bereken|reken uit) (?:de )?([0-9]+(?:[.,][0-9]+)?)\s*% (?:van) ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:hoeveel is|hoeveel zijn|bereken|reken uit|reken) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(welke dag is het vandaag|welke dag is het|wat is de datum van vandaag|welke datum is het vandaag|hoe laat is het|wat is de datum)"), 0.95),
    ("causal", re.compile(r"wat veroorzaakt (?:de |het |een )?(.+?)\??$"), 0.9),
    ("causal", re.compile(r"wat is de oorzaak van (?:de |het |een )?(.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bwaarom (?:is|zijn|was|waren)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"\bwat (?:is|zijn) (?:de |het |een )?(.+?)\??$"), 0.9),
    ("what_is", re.compile(r"\bwat betekent (?:de |het |een )?(.+?)(?<!in het engels)(?<!in het nederlands)\??$"), 0.9),
    ("what_is", re.compile(r"\bleg (?:de |het |een )?(.+?) uit\??$"), 0.9),
    ("what_is", re.compile(r"\bleg uit wat (?:de |het |een )?(.+?) (?:is|betekent)\??$"), 0.9),
    ("what_is", re.compile(r"vysvetli (?:de |het |een )?(.+)"), 0.88),
    ("how_to_code", re.compile(r"(?:kun|kan|wil) je (?:een |de )?(?:python )?function (?:schrijven|maken) (?:die |om |dat )?(.+)"), 0.94),
    ("how_to_code", re.compile(r"napis (?:een |de )?(?:python )?function (?:die |om |dat )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"(?:codeer|napis) (?:een )?(?:programma|code) (?:die |dat |om )?(.+)"), 0.9),
    ("plan", re.compile(r"(?:maak|bereid) (?:een )?plan (?:voor|om) (.+)"), 0.9),
    ("plan", re.compile(r"hoe (?:kan|moet) ik (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:voorspel|voorspel je) (.+)"), 0.9),
    ("memory_query", re.compile(r"wat (?:onthoud je|herinner je je|weet je nog)(?: over (.+))?"), 0.9),
    ("translate", re.compile(r"hoe zeg je (.+?) in het (engels|nederlands|slowaaks)"), 0.95),
    ("translate", re.compile(r"wat betekent (.+?) in het (engels|nederlands)"), 0.93),
    ("translate", re.compile(r"vertaal (.+?) naar het (engels|nederlands|slowaaks)"), 0.93),
    ("where_is", re.compile(r"waar (?:is|ligt|bevindt zich) (?:de |het |een )?(.+?)\??$"), 0.92),
    ("located", re.compile(r"(?:bevindt|ligt|staat) (?:de |het |een )?(.+?) (?:zich )?in (?:de |het |een )?(.+?)\??$"), 0.9),
    ("located", re.compile(r"\bis (?:de |het |een )?(.+?) in (?:de |het |een )?(.+?)\??$"), 0.88),
    ("ask_is", re.compile(r"\bis (?:een |de |het )(.+?) (?:een |de |het )(.+?)\??$"), 0.88),
    ("ask_is", re.compile(r"\bis (.+?) een (.+?)\??$"), 0.88),
    ("ask_is", re.compile(r"\bzijn (?:de |het )?(.+?) (.+?)\??$"), 0.88),
    # Bulgarian patterns (run 17; normalized Cyrillic, ъ kept).
    # Placed before Ukrainian/Russian so Bulgarian forms
    # (столицата/която/колко прави/обясни) win over shared ones.
    ("teach_fact", re.compile(r"(?:запомни|запомнете|научи),? че (.+?) е (.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) се отнася към (.+?),? както (.+?) се отнася към (?:какво|\?)"), 0.92),
    ("compare", re.compile(r"(?:каква е |коя е )?(?:разликата|разлика) между (.+?) и (.+?)\??$"), 0.92),
    ("compare", re.compile(r"(?:сравни|сравнете) (.+?) и (.+?)\??$"), 0.9),
    ("official_language", re.compile(r"(?:кой е официалният език (?:на|в)|какъв е официалният език (?:на|в)|на какъв език говорят в) (.+?)\??$"), 0.95),
    ("capital", re.compile(r"(?:коя е столицата на|столицата на|кой град е столицата на|столица на) (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:реши|решете)(?: уравнението)?[: ]+(.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:конвертирай|превърни) (-?[0-9]+(?:[.,][0-9]+)?)\s*([а-яa-z/]+) в ([а-яa-z/]+)"), 0.95),
    ("math", re.compile(r"(?:колко прави|колко е|изчисли|пресметни) ([0-9]+(?:[.,][0-9]+)?)\s*% от ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:колко прави|колко е|изчисли|пресметни|на колко е равно) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(кой ден е днес|колко е часът|коя е датата днес|каква е днешната дата|кой ден от седмицата е)"), 0.95),
    ("translate", re.compile(r"как се казва «?(.+?)»? на (английски|български|словашки|руски)"), 0.95),
    ("translate", re.compile(r"преведи «?(.+?)»? на (английски|български|словашки|руски)"), 0.95),
    ("translate", re.compile(r"какво означава «?(.+?)»? на (английски|български)"), 0.93),
    ("causal", re.compile(r"какво причинява (.+?)\??$"), 0.9),
    ("causal", re.compile(r"каква е причината за (.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bзащо (?:е|са)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"какво е (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"какво (?:означава|значи) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"(?:обясни|обяснете) (?:ми )?(.+)"), 0.9),
    ("what_is", re.compile(r"разкажи (?:ми )?за (.+)"), 0.88),
    ("what_is", re.compile(r"как работи (.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"(?:можеш ли да|можете ли да) (?:напишеш|напишете|програмираш) (?:ми )?(?:функция|програма|код|скрипт)(?: на python)?,? (?:която|който|което|което|за да)? ?(.*)"), 0.94),
    ("how_to_code", re.compile(r"(?:напиши|напишете|създай|направи) (?:ми )?(?:проста |малка |прост |малък )?(?:функция|програма|код|скрипт)(?: на python)?,? (?:която|който|което|за да)? ?(.*)"), 0.92),
    ("plan", re.compile(r"(?:направи|състави|измисли) (?:ми )?план (?:за|на)? ?(.+)"), 0.9),
    ("plan", re.compile(r"как (?:мога|да) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:предскажи|предскажете) (.+)"), 0.9),
    ("memory_query", re.compile(r"какво (?:помниш|си запомнила|си запомнил)(?: за (.+))?"), 0.9),
    ("where_is", re.compile(r"къде (?:се намира|се намират|е) (.+?)\??$"), 0.92),
    ("located", re.compile(r"(.+?) намира ли се в (.+?)\??$"), 0.92),
    ("located", re.compile(r"(.+?) се намира в (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"дали (.+?) е (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"(.+?) (.+?) ли е\??$"), 0.9),
    # Ukrainian patterns (run 11; normalized Cyrillic, і/ї/є/ґ kept,
    # apostrophes kept: п'ять, пам'ятаєш). Placed before Russian so
    # Ukrainian forms (що/як/столиця/функцію) win over Russian ones.
    ("teach_fact", re.compile(r"(?:запам'ятай|запам'ятайте|вивчи|учи),? що (.+?) (?:— |– |- )?це (.+)"), 0.97),
    ("teach_fact", re.compile(r"(?:запам'ятай|запам'ятайте),? що (.+?) є (.+)"), 0.97),
    ("teach_fact", re.compile(r"(?:запам'ятай|запам'ятайте),? що (.+?) (?:—|–|-) (.+)"), 0.96),
    ("analogy", re.compile(r"(.+?) відноситься до (.+?),? як (.+?) відноситься до (?:чого|\?)"), 0.92),
    ("compare", re.compile(r"(?:яка |у чому |в чому )?(?:різниця|відмінність) між (.+?) і (.+?)\??$"), 0.92),
    ("compare", re.compile(r"чим відрізняється (.+?) від (.+?)\??$"), 0.92),
    ("compare", re.compile(r"(?:порівняй|порівняйте) (.+?) і (.+?)\??$"), 0.9),
    ("official_language", re.compile(r"(?:яка офіційна мова в|яка офіційна мова у|яка мова офіційна в|якою мовою розмовляють в|якою мовою говорять в) (.+?)\??$"), 0.95),
    ("capital", re.compile(r"(?:яка столиця|столиця|назви столицю|яке місто є столицею) (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:розв'яжи|розв'яжіть)(?: рівняння)?[: ]+(.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:переведи|конвертуй|перетвори) (-?[0-9]+(?:[.,][0-9]+)?)\s*([а-яіїєґa-z/]+) (?:у|в) ([а-яіїєґa-z/]+)"), 0.95),
    ("math", re.compile(r"(?:скільки буде|скільки це|обчисли|порахуй|розрахуй) ([0-9]+(?:[.,][0-9]+)?)\s*% від ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:скільки буде|скільки це|обчисли|порахуй|розрахуй|чому дорівнює) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(який сьогодні день|яке сьогодні число|яка сьогодні дата|котра година|яка година|який день тижня)"), 0.95),
    ("translate", re.compile(r"як (?:сказати|буде) «?(.+?)»? (англійською|українською|словацькою|російською)"), 0.95),
    ("translate", re.compile(r"переклади «?(.+?)»? на (англійську|українську|словацьку|російську)"), 0.95),
    ("translate", re.compile(r"що означає «?(.+?)»? (англійською|українською)"), 0.93),
    ("causal", re.compile(r"що викликає (.+?)\??$"), 0.9),
    ("causal", re.compile(r"яка причина (.+?)\??$"), 0.9),
    ("causal", re.compile(r"через що (?:відбувається )?(.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bчому (?:це |так )?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"що таке (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"що (?:значить|означає) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"(?:поясни|поясніть) (?:мені )?(.+)"), 0.9),
    ("what_is", re.compile(r"розкажи (?:мені )?(?:про|про те, що) (.+)"), 0.88),
    ("what_is", re.compile(r"як працює (.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"(?:чи )?(?:можеш|вмієш|можете) (?:написати|запрограммувати) (?:мені )?(?:функцію|програму|код|скрипт)(?: на python)?,? (?:яка|який|яке|що|щоб)? ?(.*)"), 0.94),
    ("how_to_code", re.compile(r"(?:напиши|напишіть|створи|зроби) (?:мені )?(?:простий |маленький |просту )?(?:функцію|програму|код|скрипт)(?: на python)?,? (?:яка|який|яке|що|щоб|для)? ?(.*)"), 0.92),
    ("how_to_code", re.compile(r"(?:напиши|напишіть) (?:мені )?(.+?) на python\??$"), 0.9),
    ("plan", re.compile(r"(?:склади|зроби|придумай) (?:мені )?план (?:для|на)? ?(.+)"), 0.9),
    ("plan", re.compile(r"як (?:мені|я можу) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:передбач|передбачити) (.+)"), 0.9),
    ("memory_query", re.compile(r"що ти (?:пам'ятаєш|запам'ятала)(?: про (.+))?"), 0.9),
    ("where_is", re.compile(r"де (?:знаходиться|знаходяться|розташований|розташована|розташоване) (.+?)\??$"), 0.92),
    ("located", re.compile(r"(?:чи знаходиться|чи розташований|чи розташована) (.+?) в (.+?)\??$"), 0.92),
    ("located", re.compile(r"(.+?) (?:знаходиться|розташований|розташована) в (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"чи є (.+?) (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"(.+?) (?:—|–|-) це (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"(.+?) це (.+?)\??$"), 0.86),
    # Russian patterns (normalized Cyrillic text, ё->е). Translate
    # runs before what-is so "что значит собака по-английски" is a
    # translation, and teach-fact before ask-is so "запомни, что X —
    # это Y" stores the fact instead of asking about it.
    ("teach_fact", re.compile(r"(?:запомни|запомните|выучи|учи),? что (.+?) (?:— |– |- )?это (.+)"), 0.97),
    ("teach_fact", re.compile(r"(?:запомни|запомните),? что (.+?) является (.+)"), 0.97),
    ("teach_fact", re.compile(r"(?:запомни|запомните),? что (.+?) (?:—|–|-) (.+)"), 0.96),
    ("analogy", re.compile(r"(.+?) относится к (.+?),? как (.+?) относится к (?:чему|\?)"), 0.92),
    ("compare", re.compile(r"(?:какая |в чем )?(?:разница|различие) между (.+?) и (.+?)\??$"), 0.92),
    ("compare", re.compile(r"чем отличается (.+?) от (.+?)\??$"), 0.92),
    ("compare", re.compile(r"(?:сравни|сравните) (.+?) и (.+?)\??$"), 0.9),
    ("official_language", re.compile(r"(?:какой официальный язык в|какой язык официальный в|на каком языке говорят в) (.+?)\??$"), 0.95),
    ("capital", re.compile(r"(?:какая столица|столица|назови столицу|какой город является столицей) (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:реши|решите)(?: уравнение)?[: ]+(.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:переведи|конвертируй|преобразуй) (-?[0-9]+(?:[.,][0-9]+)?)\s*([а-яa-z/]+) в ([а-яa-z/]+)"), 0.95),
    ("math", re.compile(r"(?:сколько будет|сколько это|вычисли|посчитай|рассчитай) ([0-9]+(?:[.,][0-9]+)?)\s*% от ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:сколько будет|сколько это|вычисли|посчитай|рассчитай|чему равно) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(какой сегодня день|какое сегодня число|какая сегодня дата|сколько времени|который час|какой день недели)"), 0.95),
    ("translate", re.compile(r"как (?:сказать|будет) «?(.+?)»? по ?- ?(английски|русски|словацки)"), 0.95),
    ("translate", re.compile(r"переведи «?(.+?)»? на (английский|русский|словацкий)"), 0.95),
    ("translate", re.compile(r"что значит «?(.+?)»? по ?- ?(английски|русски)"), 0.93),
    ("causal", re.compile(r"что вызывает (.+?)\??$"), 0.9),
    ("causal", re.compile(r"какова причина (.+?)\??$"), 0.9),
    ("causal", re.compile(r"из-за чего (?:происходит )?(.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bпочему (?:это |так )?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"что такое (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"что (?:значит|означает) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"(?:объясни|объясните) (?:мне )?(.+)"), 0.9),
    ("what_is", re.compile(r"расскажи (?:мне )?(?:о|об|про) (.+)"), 0.88),
    ("what_is", re.compile(r"как работает (.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"(?:можешь|умеешь|можете) (?:ли )?(?:написать|запрограммировать) (?:мне )?(?:функцию|программу|код)(?: на python)?,? (?:которая|который|которое|что|чтобы)? ?(.+)"), 0.94),
    ("how_to_code", re.compile(r"(?:напиши|напишите|создай|сделай) (?:мне )?(?:функцию|программу|код)(?: на python)?,? (?:которая|который|которое|что|чтобы|для)? ?(.+)"), 0.92),
    ("how_to_code", re.compile(r"(?:напиши|напишите) (?:мне )?(.+?) на python\??$"), 0.9),
    ("plan", re.compile(r"(?:составь|сделай|придумай) (?:мне )?план (?:для|на)? ?(.+)"), 0.9),
    ("plan", re.compile(r"как (?:мне|я могу) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:предскажи|предсказать) (.+)"), 0.9),
    ("memory_query", re.compile(r"что ты (?:помнишь|запомнила)(?: о (.+))?"), 0.9),
    ("where_is", re.compile(r"где (?:находится|находятся|расположен|расположена|расположено) (.+?)\??$"), 0.92),
    ("located", re.compile(r"(?:находится ли|расположен ли|расположена ли) (.+?) в (.+?)\??$"), 0.92),
    ("located", re.compile(r"(.+?) (?:находится|расположен|расположена) в (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"является ли (.+?) (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"(.+?) (?:—|–|-) это (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"(.+?) это (.+?)\??$"), 0.86),
    # Hungarian patterns (run 12; normalized text: diacritics
    # stripped, fovarosa->capital, magyarazd->vysvetli,
    # fuggvenyt->function, szamologepet->calculator, jatekot->game).
    ("teach_fact", re.compile(r"(?:jegyezd meg|tanuld meg|emlekezz),? hogy (?:a |az )?(.+?) (?:egy )?(.+?)\??$"), 0.97),
    ("analogy", re.compile(r"(.+?) ugy aranylik (.+?)(?:hoz|hez|hoz)?,? mint (.+?) (?:mihez|\?)"), 0.92),
    ("compare", re.compile(r"(?:mi a )?difference (?:a |az )?(.+?) es (?:a |az )?(.+?) kozott\??$"), 0.92),
    ("compare", re.compile(r"porovnaj (?:a |az )?(.+?) es (?:a |az )?(.+?)\??$"), 0.9),
    ("official_language", re.compile(r"(?:mi|melyik) (?:a |az )?(.+?) hivatalos nyelve\??$"), 0.95),
    ("official_language", re.compile(r"milyen nyelven beszelnek (?:a |az )?(.+?)\??$"), 0.93),
    ("capital", re.compile(r"(?:mi|melyik varos) (?:a |az )?(.+?) capital\??$"), 0.95),
    ("equation", re.compile(r"(?:oldd meg|old meg)(?: az)?(?: egyenletet)?[: ]+(.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:valts at|konvertalj) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) ([a-z/]+)(?:ra|re|ba|be)?\??$"), 0.95),
    ("math", re.compile(r"(?:mennyi|szamold ki|szamitsd ki) ([0-9]+(?:[.,][0-9]+)?)\s*% ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:mennyi|szamold ki|szamitsd ki|mennyit er) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(milyen nap van ma|hany ora van|milyen datum van ma|mi a mai datum|hanyadika van ma)"), 0.95),
    ("translate", re.compile(r"hogy mondjak (.+?) (angolul|magyarul|szlovakul)"), 0.95),
    ("translate", re.compile(r"mit jelent (.+?) (angolul|magyarul)"), 0.93),
    ("causal", re.compile(r"mi okozza (?:a |az )?(.+?)\??$"), 0.9),
    ("causal", re.compile(r"mi (?:a |az )?(.+?) oka\??$"), 0.9),
    ("ask_why", re.compile(r"\bmiert (?:van |vannak )?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"mi (?:az a |az az |a |az )?(.+?)\??$"), 0.9),
    ("what_is", re.compile(r"mit jelent (?:a |az )?(.+?)\??$"), 0.9),
    ("what_is", re.compile(r"vysvetli (?:el )?(?:a |az )?(.+)"), 0.9),
    ("what_is", re.compile(r"meselj (?:a |az )?(.+?)(?:rol|rol|rol)?\??$"), 0.88),
    ("what_is", re.compile(r"hogyan mukodik (?:a |az )?(.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"(?:tudsz|tudnal|tudod) (?:nekem )?(?:irni|kodolni|programozni) (?:egy )?(?:python )?(?:function|programot|kodot|calculator|game)(?:,? amely|,? ami)? ?(.*)"), 0.94),
    ("how_to_code", re.compile(r"(?:ird|irj|keszits|kodolj|programozz) (?:nekem )?(?:egy )?(?:egyszeru |kis )?(?:python )?(?:function|programot|kodot|calculator|game)(?:,? amely|,? ami|,? hogy)? ?(.*)"), 0.93),
    ("how_to_code", re.compile(r"(?:ird|irj) (?:nekem )?(.+?) pythonban\??$"), 0.9),
    ("plan", re.compile(r"(?:keszits|csinalj) (?:nekem )?(?:egy )?tervet (.+)"), 0.9),
    ("plan", re.compile(r"hogyan (?:tudok|tudnek) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:josold meg|josolj) (.+)"), 0.9),
    ("memory_query", re.compile(r"mire emlekszel(?: (.+?)(?:rol|rol))?\??$"), 0.9),
    ("where_is", re.compile(r"hol (?:van|talalhato) (?:a |az )?(.+?)\??$"), 0.92),
    ("located", re.compile(r"(?:a |az )?(.+?) (?:a |az )?(.+?)(?:ban|ben|on|en) van\??$"), 0.9),
    ("ask_is", re.compile(r"(?:a |az )?(.+?) (?:egy )?(.+?)\s*-\s*e\??$"), 0.9),
    # Romanian patterns (run 13; normalized text: diacritics
    # stripped, capitala->capital, functie->function,
    # scrie->napis, diferenta->difference, joc->game).
    ("teach_fact", re.compile(r"(?:retine|tine minte|invata),? ca (?:un |o )?(.+?) este (?:un |o )?(.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) este pentru (.+?) cum (.+?) este pentru (?:ce|\?)"), 0.92),
    ("compare", re.compile(r"(?:care este |ce )?difference dintre (?:un |o )?(.+?) si (?:un |o )?(.+?)\??$"), 0.92),
    ("compare", re.compile(r"compara (?:un |o )?(.+?) si (?:un |o )?(.+?)\??$"), 0.9),
    ("official_language", re.compile(r"(?:care este limba oficiala (?:a|in)|ce limba se vorbeste in) (.+?)\??$"), 0.95),
    ("capital", re.compile(r"care este capital (?:a |al )?(.+?)\??$"), 0.95),
    ("capital", re.compile(r"capital (?!of |de |di |d'|della |del |dello |von |van |het |is |est |es |e |ist |je )(.+?)\??$"), 0.94),
    ("equation", re.compile(r"(?:rezolva|rezolvati)(?: ecuatia)?[: ]+(.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:converteste|transforma) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) in ([a-z/]+)"), 0.95),
    ("math", re.compile(r"(?:cat fac|cat este|cat e|calculeaza) ([0-9]+(?:[.,][0-9]+)?)\s*% (?:din )?([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:cat fac|cat este|cat e|calculeaza|cu cat este egal) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(ce zi este astazi|ce zi e astazi|cat este ceasul|ce data este astazi|in ce data suntem)"), 0.95),
    ("translate", re.compile(r"cum se spune (.+?) in (engleza|romana|slovaca|maghiara)"), 0.95),
    ("translate", re.compile(r"ce inseamna (.+?) in (engleza|romana)"), 0.93),
    ("causal", re.compile(r"ce provoaca (?:un |o )?(.+?)\??$"), 0.9),
    ("causal", re.compile(r"care este cauza (?:unui |unei )?(.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bde ce (?:este|sunt)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"ce este (?:un |o )?(.+?)\??$"), 0.9),
    ("what_is", re.compile(r"ce inseamna (?:un |o )?(.+?)\??$"), 0.9),
    ("what_is", re.compile(r"vysvetli (?:un |o )?(.+)"), 0.9),
    ("what_is", re.compile(r"povesteste(?: mi)? despre (.+)"), 0.88),
    ("what_is", re.compile(r"cum functioneaza (?:un |o )?(.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"(?:poti|stii) (?:sa )?(?:scrii|programezi|codifici) (?:o |un )?(?:python )?(?:function|program|cod|calculator|game)(?:,? care|,? ce)? ?(.*)"), 0.94),
    ("how_to_code", re.compile(r"napis (?:o |un )?(?:python )?(?:function|program|cod|calculator|game)(?:,? care|,? ce)? ?(.*)"), 0.93),
    ("plan", re.compile(r"(?:fa|creeaza|pregateste) (?:un )?plan (?:pentru|de) (.+)"), 0.9),
    ("plan", re.compile(r"cum (?:pot|trebuie sa) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:prezice|preziceti) (.+)"), 0.9),
    ("memory_query", re.compile(r"ce (?:tii minte|iti amintesti)(?: despre (.+))?"), 0.9),
    ("where_is", re.compile(r"unde (?:este|se afla) (?:un |o )?(.+?)\??$"), 0.92),
    ("located", re.compile(r"(?:un |o )?(.+?) se afla in (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"este (?:un |o )?(.+?) (?:un|o) (.+?)\??$"), 0.9),
    # Italian patterns (normalized text: diacritics stripped,
    # funzione->function, scrivi->napis, confronta->porovnaj,
    # capitale->capital).
    ("teach_fact", re.compile(r"(?:ricorda|impara|memorizza)(?: che)?,? che (.+?) e (?:un |una |uno |il |la |lo )?(.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) sta a (.+?) come (.+?) sta a (?:cosa|\?)"), 0.92),
    ("capital", re.compile(r"(?:qual e la capital(?: di | d'| dell'| della | del | dello )|capital(?: di | d'| dell'))(.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:risolvi) (.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:converti|convertire) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) in ([a-z/]+)"), 0.95),
    ("math", re.compile(r"(?:quanto fa|quanto e|calcola) (?:il )?([0-9]+(?:[.,][0-9]+)?)\s*% (?:di) ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:quanto fa|quanto e|calcola|calcolare) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(che giorno e oggi|che ore sono|qual e la data di oggi|che data e oggi)"), 0.95),
    ("causal", re.compile(r"cosa causa (.+?)\??$"), 0.9),
    ("causal", re.compile(r"qual e la causa di (.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bperche (?:e|sono)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"che cos'?e (?:il |la |lo |l')?(.+?)\??$"), 0.9),
    ("what_is", re.compile(r"che cosa (?:e|significa) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"cosa (?:e|significa) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"(?:spiegami|spiega) (.+)"), 0.9),
    ("how_to_code", re.compile(r"napis (?:una |un |uno )?(?:python )?function (?:python )?(?:che |per )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"(?:puoi )?(?:scrivere|programmare|codificare) (.+)"), 0.9),
    ("plan", re.compile(r"(?:fai|crea|prepara) (?:un )?piano (?:per|di) (.+)"), 0.9),
    ("plan", re.compile(r"come (?:posso|devo) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:prevedi|predici) (.+)"), 0.9),
    ("memory_query", re.compile(r"cosa ricordi(?: su (.+))?"), 0.9),
    ("translate", re.compile(r"come si dice (.+?) in (inglese|italiano|slovacco)"), 0.95),
    ("translate", re.compile(r"cosa significa (.+?) in (inglese|italiano)"), 0.93),
    ("located", re.compile(r"(?:il |la |lo |l')?(.+?) si trova in (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"\b(?:il |la |lo |l')?(.+?) e (?:un |una |uno |il |la |lo )?(.+?)\??$"), 0.88),
    # Polish patterns (normalized text: diacritics stripped, ł->l,
    # stolica->capital, wyjasnij->vysvetli, napisac->napis,
    # funkcje->function, porownaj->porovnaj).
    ("teach_fact", re.compile(r"(?:zapamietaj|naucz sie)(?:,)? ze (.+?) (?:to|jest) (.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) ma sie do (.+?) jak (.+?) do (?:czego|\?)"), 0.92),
    ("compare", re.compile(r"(?:jaka jest )?(?:roznica miedzy) (.+?) (?:a|i) (.+?)\??$"), 0.92),
    ("compare", re.compile(r"porovnaj (.+?) (?:a|i) (.+?)\??$"), 0.9),
    # Bare "capital X" is Polish "Stolica X" after synonyms; the
    # negative lookahead keeps Spanish/French/Italian/German
    # "capital de/di/von ..." for their own patterns below.
    ("capital", re.compile(r"(?:jaka jest capital|capital) (?!de |di |della |del |dello |von |van |het |of |is |est |es |e |ist |je )(.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:rozwiaz) (.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:przelicz|konwertuj) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) na ([a-z/]+)"), 0.95),
    ("math", re.compile(r"(?:ile to|ile jest|oblicz) ([0-9]+(?:[.,][0-9]+)?)\s*% z ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:ile to|ile jest|oblicz|policz) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(jaki jest dzis dzien|jaki dzis dzien|ktora jest godzina|ktora godzina|jaka jest dzis data|jaka dzis data|jaki jest dzien tygodnia)"), 0.95),
    ("causal", re.compile(r"co powoduje (.+?)\??$"), 0.9),
    ("causal", re.compile(r"jaka jest przyczyna (.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bdlaczego (?:jest|sa)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"\bco to (?:jest|sa) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"\bco (?:znaczy|oznacza) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"\bczym (?:jest|sa) (.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"(?:czy )?(?:mozesz|umiesz|potrafisz) (?:mi )?napis (?:mi )?(?:python )?function (?:w pythonie )?(?:ktora |co |aby )?(.+)"), 0.94),
    ("how_to_code", re.compile(r"(?:czy )?(?:mozesz|umiesz|potrafisz) (?:mi )?(?:naprogramowac|zakodowac|napis kod|napis program) (.+)"), 0.94),
    ("how_to_code", re.compile(r"napis (?:mi )?(?:python )?function (?:w pythonie )?(?:ktora |co |aby )?(.+)"), 0.92),
    ("plan", re.compile(r"(?:zrob|utworz|przygotuj) plan (?:na|dla) (.+)"), 0.9),
    ("plan", re.compile(r"jak (?:moge|mam) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:przewiduj|przewidz|przewidziec) (.+)"), 0.9),
    ("memory_query", re.compile(r"co pamietasz(?: o (.+))?"), 0.9),
    ("translate", re.compile(r"jak sie mowi (.+?) po (angielsku|polsku|slowacku)"), 0.95),
    ("translate", re.compile(r"co znaczy (.+?) po (angielsku|polsku)"), 0.93),
    ("located", re.compile(r"(?:czy )?(.+?) znajduje sie w (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"\bczy (.+?) (?:jest|to) (.+?)\??$"), 0.9),
    # Serbian patterns (run 19; normalized, synonyms applied:
    # sta je->what is, glavni grad->capital, razlika izmedu->
    # rozdiel medzi, uzrokuje->sposobuje, zapamti da je->
    # zapamataj si ze, napisi->napis, funkciju->funkciu).
    ("teach_fact", re.compile(r"(?:zapamataj si|zapamti)(?:,)? (?:ze|da je) (.+?) je (.+)"), 0.97),
    ("teach_fact", re.compile(r"(?:zapamataj si ze|zapamti da) je (\S+) (.+)"), 0.97),
    ("teach_fact", re.compile(r"zapamataj si ze (\S+) (\S+)$"), 0.95),
    ("compare", re.compile(r"(?:koja je |sta je )?(?:rozdiel medzi) (.+?) (?:i|a) (.+?)\??$"), 0.92),
    ("capital", re.compile(r"(?:koji je |sta je )capital (?!of |de |di |von |van )(.+?)\??$"), 0.95),
    ("datetime", re.compile(r"(koji je dan danas|koji je danas dan|koliko je sati|koji je datum danas)"), 0.95),
    ("causal", re.compile(r"(?:sta|sto) sposobuje (.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"napis funkciu (?:koja |koja|sto |da )?(.+)"), 0.92),
    ("ask_is", re.compile(r"^je (\S+) (\S+)\??$"), 0.82),
    # Slovak programming requests in natural phrasing (Andrej's Windows
    # test: "vieš mi nakodovať print hello world v pythone?").
    ("how_to_code", re.compile(r"(?:vies|dokazes|mozes|mohol by si) (?:mi )?(?:nakodovat|napisat kod|napisat program|urobit program|naprogramovat|nakodit) (.+)"), 0.95),
    ("how_to_code", re.compile(r"(?:nakoduj|naprogramuj|napis kod|napis program|urob program) (?:mi )?(?:na |pre )?(.+)"), 0.94),
    ("how_to_code", re.compile(r"(?:vies|dokazes|mozes) (?:mi )?napisat (?:python )?function (?:ktora |na )?(.+)"), 0.94),
    ("how_to_code", re.compile(r"(?:print|vypis) (.+?) (?:v pythone|v python|pomocou pythonu)"), 0.93),
    ("how_to_code", re.compile(r"(?:write|code) (?:me )?(?:a )?(?:python )?(?:program|code) (?:that |to )?(.+)"), 0.92),
    ("teach_fact", re.compile(r"remember that (.+?) (?:is|are) (?:a |an |the )?(.+)"), 0.97),
    ("teach_fact", re.compile(r"learn that (.+?) (?:is|are) (?:a |an |the )?(.+)"), 0.95),
    ("teach_fact", re.compile(r"(?:zapamataj si|pamataj si|nauc sa),? ze (.+?) je (.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) is to (.+?) as (.+?) is to (?:what|\?)"), 0.92),
    ("analogy", re.compile(r"(.+?)\s*:\s*(.+?)\s*::\s*(.+?)\s*:\s*\?"), 0.92),
    ("analogy", re.compile(r"(.+?) sa ma k (.+?) ako (.+?) k (?:comu|\?)"), 0.92),
    ("capital", re.compile(r"(?:what is the capital of|which city is the capital of|capital of) (.+?)\??$"), 0.95),
    ("capital", re.compile(r"(.+?)'?s capital(?: city)?(?: is what)?\??$"), 0.9),
    ("capital", re.compile(r"(?:ake je capital|capital)(?: von| of| de) (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:solve|vyries) (.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:convert|premen|preved) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) (?:to|in|na|do) ([a-z/]+)"), 0.95),
    ("convert", re.compile(r"(?:how many|kolko je) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) (?:in|v) ([a-z/]+)"), 0.9),
    ("convert", re.compile(r"(-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) (?:to|na) ([a-z/]+)\??$"), 0.85),
    ("math", re.compile(r"(?:what is|kolko je|koliko je) ([0-9]+(?:[.,][0-9]+)?)\s*% (?:of|z) ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:what is|calculate|compute|kolko je|koliko je|izracunaj|vypocitaj|spocitaj) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("math", re.compile(r"^(-?[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\s*=\s*\??$"), 0.9),
    ("datetime", re.compile(r"(what day is it|what is the date|what time is it|what is today|aky je dnes den|kolkeho je dnes|kolko je hodin|aky je datum|aky je dnes datum)"), 0.95),
    ("causal", re.compile(r"what causes (.+?)\??$"), 0.9),
    ("causal", re.compile(r"co sposobuje (.+?)\??$"), 0.9),
    ("causal", re.compile(r"why does (.+?) (?:cause|lead to) (.+?)\??$"), 0.9),
    # Czech patterns (diacritics-less normalized text). Specific Czech
    # forms; shared forms are already covered by Slovak patterns above.
    ("teach_fact", re.compile(r"(?:zapamatuj si|pamatuj si|nauc se),? ze (.+?) je (.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) se ma k (.+?) jako (.+?) k (?:cemu|\?)"), 0.92),
    ("capital", re.compile(r"(?:jake je capital|capital)(?: von| of)? (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:vyres) (.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:preved|premen) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) (?:na|do) ([a-z/]+)"), 0.95),
    ("math", re.compile(r"(?:kolik je) ([0-9]+(?:[.,][0-9]+)?)\s*% (?:z) ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:kolik je|spocitej|vypocitej) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(jaky je dnes den|kolikateho je dnes|kolik je hodin|jake je dnes datum|jaky je datum)"), 0.95),
    ("causal", re.compile(r"co zpusobuje (.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bproc (?:je|jsou)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"\bco (?:je|znamena) (.+?)\??$"), 0.9),
    ("how_to_code", re.compile(r"napis (?:python )?function (?:ktera |na )?(.+)"), 0.92),
    ("plan", re.compile(r"(?:udelej|vytvor) plan (?:na|pro) (.+)"), 0.9),
    ("plan", re.compile(r"jak (?:mam|muzu) (.+)"), 0.65),
    ("predict", re.compile(r"\bpredpovez (.+)"), 0.9),
    ("memory_query", re.compile(r"co si pamatujes(?: o (.+))?"), 0.9),
    ("compare", re.compile(r"(?:rozdil mezi|porovnej) (.+?) a (.+?)\??$"), 0.88),
    # German patterns (normalized text: diacritics stripped, ß->ss,
    # hauptstadt->capital, erklare->vysvetli, funktion->function).
    ("teach_fact", re.compile(r"(?:merke dir|merk dir|lerne),? dass (.+?) (?:ist|sind) (?:ein |eine |einen )?(.+)"), 0.97),
    ("teach_fact", re.compile(r"(?:merke dir|merk dir|lerne),? dass (.+?) (?:ein |eine |einen )?(.+?) (?:ist|sind)\??$"), 0.96),
    ("analogy", re.compile(r"(.+?) verhalt sich zu (.+?) wie (.+?) zu (?:was|\?)"), 0.92),
    ("capital", re.compile(r"(?:was ist die capital|wie heisst die capital|capital) von (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:lose|loese) (.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:rechne|wandle|konvertiere) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) (?:in|zu) ([a-z/]+)(?: um)?"), 0.95),
    ("convert", re.compile(r"(?:wie viel sind|wie viele) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) in ([a-z/]+)"), 0.9),
    ("math", re.compile(r"(?:wie viel ist|wie viel sind) (-?[0-9]+(?:[.,][0-9]+)?)\s*(?:%|prozent) (?:von) ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:wie viel ist|berechne|rechne) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(welcher tag ist heute|wie spat ist es|wie spaet ist es|welches datum ist heute|welcher wochentag ist heute)"), 0.95),
    ("causal", re.compile(r"was verursacht (.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bwarum (?:ist|sind)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"\bwas (?:ist|bedeutet|sind) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"vysvetli (.+)"), 0.88),
    ("how_to_code", re.compile(r"napis (?:eine |einen )?(?:python )?function (?:die |der |das )?(.+)"), 0.92),
    ("plan", re.compile(r"(?:erstelle|mache) (?:einen )?plan (?:fur|fuer|zu) (.+)"), 0.9),
    ("plan", re.compile(r"wie (?:kann|soll) ich (.+)"), 0.65),
    ("predict", re.compile(r"(?:sage vorher|prognostiziere|vorhersage) (.+)"), 0.9),
    ("memory_query", re.compile(r"(?:woran erinnerst du dich|was erinnerst du dich|was weisst du noch)(?: uber (.+))?"), 0.9),
    ("compare", re.compile(r"(?:unterschied zwischen|vergleiche|vergleich) (.+?) und (.+?)\??$"), 0.88),
    # French patterns (normalized text: diacritics stripped, elisions
    # split by the tokenizer in detect_language but patterns run on the
    # normalized string, so l'/qu' forms are written out here;
    # fonction->function, explique->vysvetli, ecris->napis,
    # capitale->capital).
    ("teach_fact", re.compile(r"(?:souviens toi|apprends|memorise)(?: que)?,? que (.+?) est (?:un |une |le |la |l')?(.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) est a (.+?) comme (.+?) est a (?:quoi|\?)"), 0.92),
    ("capital", re.compile(r"(?:quelle est la capital de|capital de|quelle ville est la capital de) (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:resous|resoudre) (.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:convertis|convertir) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) en ([a-z/]+)"), 0.95),
    ("math", re.compile(r"(?:combien font|combien fait|calcule) (?:les )?([0-9]+(?:[.,][0-9]+)?)\s*% (?:de|des) ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:combien font|combien fait|calcule|calculer) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(quel jour sommes nous|quel jour sommes-nous|quelle heure est il|quelle est la date|quel jour est on|on est quel jour)"), 0.95),
    ("causal", re.compile(r"qu'est ce qui cause (.+?)\??$"), 0.9),
    ("causal", re.compile(r"quelle est la cause de (.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bpourquoi (?:est|sont)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"qu'est ce que (?:c'est )?(?:le |la |les |l')?(.+?)\??$"), 0.9),
    ("what_is", re.compile(r"\bque (?:signifie|veut dire) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"vysvetli (.+)"), 0.88),
    ("how_to_code", re.compile(r"napis (?:une |un )?(?:python )?function (?:qui |pour )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"napis (?:une |un )?function (?:python )?(?:qui |pour )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"(?:peux tu )?(?:ecrire|programmer|coder) (.+)"), 0.9),
    ("plan", re.compile(r"(?:fais|cree|prepare) (?:un )?plan (?:pour|de) (.+)"), 0.9),
    ("plan", re.compile(r"comment (?:puis je|dois je|faire pour) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:predis|prevois) (.+)"), 0.9),
    ("memory_query", re.compile(r"de quoi te souviens tu(?: sur (.+))?"), 0.9),
    ("compare", re.compile(r"(?:difference entre|porovnaj) (.+?) et (.+?)\??$"), 0.88),
    ("translate", re.compile(r"comment dit on (.+?) en (anglais|francais|slovaque)"), 0.95),
    ("translate", re.compile(r"comment dit-on (.+?) en (anglais|francais|slovaque)"), 0.95),
    ("translate", re.compile(r"que signifie (.+?) en (anglais|francais)"), 0.93),
    ("located", re.compile(r"(?:est ce que )?(?:le |la |les |l')?(.+?) (?:est|se trouve)(?: il| elle)? en (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"\best ce que (?:le |la |les |l')?(.+?) est (?:un |une |le |la |l')?(.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"\b(?:le |la |les |l')?(.+?) est il (?:un |une |le |la )?(.+?)\??$"), 0.88),
    # Spanish patterns (normalized text: diacritics stripped,
    # funcion->function, explica->vysvetli, escribe->napis).
    ("teach_fact", re.compile(r"(?:recuerda|aprende|memoriza)(?: que)?,? que (.+?) es (?:un |una |el |la )?(.+)"), 0.97),
    ("analogy", re.compile(r"(.+?) es a (.+?) como (.+?) es a (?:que|\?)"), 0.92),
    ("capital", re.compile(r"(?:cual es la capital de|capital de|que ciudad es la capital de) (.+?)\??$"), 0.95),
    ("equation", re.compile(r"(?:resuelve|soluciona) (.+=[^=]+)"), 0.95),
    ("convert", re.compile(r"(?:convierte|convertir) (-?[0-9]+(?:[.,][0-9]+)?)\s*([a-z/]+) (?:a|en) ([a-z/]+)"), 0.95),
    ("math", re.compile(r"(?:cuanto es|calcula) (?:el )?([0-9]+(?:[.,][0-9]+)?)\s*% (?:de) ([0-9]+(?:[.,][0-9]+)?)"), 0.95),
    ("math", re.compile(r"(?:cuanto es|cuanta es|calcula|calcular) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
    ("datetime", re.compile(r"(que dia es hoy|que hora es|cual es la fecha de hoy|que fecha es hoy|que dia de la semana es hoy)"), 0.95),
    ("causal", re.compile(r"que causa (.+?)\??$"), 0.9),
    ("ask_why", re.compile(r"\bpor que (?:es|son|esta)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"\bque (?:es|son|significa) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"vysvetli (.+)"), 0.88),
    ("how_to_code", re.compile(r"napis (?:una |un )?(?:python )?function (?:que |para )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"(?:puedes )?(?:escribir|programar|codificar) (.+)"), 0.9),
    ("plan", re.compile(r"(?:haz|crea|prepara) (?:un )?plan (?:para|de) (.+)"), 0.9),
    ("plan", re.compile(r"como (?:puedo|debo) (.+)"), 0.65),
    ("predict", re.compile(r"\b(?:predice|pronostica) (.+)"), 0.9),
    ("memory_query", re.compile(r"que recuerdas(?: sobre (.+))?"), 0.9),
    ("compare", re.compile(r"(?:diferencia entre|porovnaj) (.+?) y (.+?)\??$"), 0.88),
    ("translate", re.compile(r"como se dice (.+?) en (ingles|espanol|eslovaco)"), 0.95),
    ("translate", re.compile(r"que significa (.+?) en (ingles|espanol)"), 0.93),
    ("located", re.compile(r"(?:esta|se encuentra) (.+?) en (.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"\bes (?:un |una |el |la )?(.+?) (?:un |una |el |la )?(.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"\bson (?:los |las )?(.+?) (.+?)\??$"), 0.88),
    ("translate", re.compile(r"ako sa povie (.+?) po (anglicky|slovensky|cesky|nemecky|rusky)"), 0.95),
    ("translate", re.compile(r"co znamena (.+?) po (anglicky|slovensky)"), 0.93),
    ("translate", re.compile(r"preloz (.+?) do (anglictiny|slovenciny)"), 0.93),
    ("translate", re.compile(r"how do you say (.+?) in (slovak|english|russian|ukrainian|bulgarian|romanian|hungarian)"), 0.95),
    ("translate", re.compile(r"ako sa povie (.+?) po (ukrajinsky)"), 0.95),
    ("located", re.compile(r"(?:je|nachadza sa) (.+?) v (.+?)\??$"), 0.9),
    ("located", re.compile(r"is (.+?) in (.+?)\??$"), 0.88),
    ("datetime", re.compile(r"(ktory den je dnes|kolkeho je dnes|aky je dnes datum|kolko je teraz hodin|aky den je dnes)"), 0.95),
    ("ask_is", re.compile(r"\bist (?:ein |eine |einen |der |die |das )?(.+?) (?:ein |eine |einen )?(.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"\bsind (?:die |der |das )?(.+?) (.+?)\??$"), 0.88),
    ("ask_is", re.compile(r"\b(?:is|are) (?:a |an |the )?(.+?) (?:a |an |the )?(.+?)\??$"), 0.9),
    ("ask_is", re.compile(r"^je (\S+) (\S+)\??$"), 0.82),
    ("ask_why", re.compile(r"\bwhy (?:is|are|does|do) (.+?)\??$"), 0.85),
    ("ask_why", re.compile(r"\bpreco (?:je|su)? ?(.+?)\??$"), 0.85),
    ("what_is", re.compile(r"\bwhat (?:is|are) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"(?:explain|describe|define) (.+)"), 0.85),
    ("what_is", re.compile(r"\bco (?:je|znamena) (.+?)\??$"), 0.9),
    ("what_is", re.compile(r"vysvetli (.+)"), 0.88),
    ("how_to_code", re.compile(r"(?:write|create|make|build|code) (?:a |an |the )?(?:python )?function (?:that |to )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"napis (?:python )?function (?:ktora |na )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"how (?:do i|to) (?:code|program|write) (.+)"), 0.8),
    ("plan", re.compile(r"(?:make|create|give me) (?:a )?plan (?:for|to) (.+)"), 0.9),
    ("plan", re.compile(r"(?:urob|vytvor) plan (?:na|pre) (.+)"), 0.9),
    ("plan", re.compile(r"naplanuj (.+)"), 0.88),
    ("plan", re.compile(r"how (?:do i|can i|to) (.+)"), 0.65),
    ("plan", re.compile(r"ako (?:mam|mozem) (.+)"), 0.65),
    ("plan", re.compile(r"ako sa (?:nauc\w+|zleps\w+|zacat|zacnem) (.+)"), 0.8),
    ("plan", re.compile(r"ako (schudnut|zlepsit|zacat)(?: (.+))?"), 0.8),
    ("predict", re.compile(r"\bpredict (.+)"), 0.9),
    ("predict", re.compile(r"\bpredpovedaj (.+)"), 0.9),
    ("memory_query", re.compile(r"what do you remember(?: about (.+))?"), 0.9),
    ("memory_query", re.compile(r"co si pamatas(?: o (.+))?"), 0.9),
    ("compare", re.compile(r"(?:difference between|compare) (.+?) and (.+?)\??$"), 0.88),
    ("compare", re.compile(r"(?:rozdiel medzi|porovnaj) (.+?) a (.+?)\??$"), 0.88),
    # Run 9 bug hunt: how-does-X-work / ako funguje X is an explain
    # request, not a statement; translate/code paraphrases likewise.
    ("what_is", re.compile(r"how (?:does|do) (.+?) work\??$"), 0.9),
    ("what_is", re.compile(r"ako (?:funguje|pracuje) (.+?)\??$"), 0.9),
    ("translate", re.compile(r"translate (.+?) (?:to|into) (slovak|english|czech|german)"), 0.93),
    ("translate", re.compile(r"preloz (.+?) do (anglictiny|slovenciny|cestiny|nemciny)"), 0.93),
    ("how_to_code", re.compile(r"(?:write|create|make|code) (?:me )?(?:python )?code (?:that |to |which )?(.+)"), 0.92),
    ("how_to_code", re.compile(r"(?:napis|urob|vytvor|nakoduj) (?:mi )?(?:kod|program) (?:na |ktory |co )?(.+?)(?: v pythone)?$"), 0.92),
    ("what_is", re.compile(r"(?:aky|aka|ake) je (.+?)\??$"), 0.85),
    ("math", re.compile(r"(?:what is|whats|calculate|compute|kolko je|vypocitaj) (-?\s*\(?\s*[0-9][0-9\s\+\-\*/\(\)\.\^%]*[0-9\)])\??$"), 0.95),
]

_GREETINGS = {"hello", "hi", "hey", "ahoj", "cau", "greetings", "yo",
              "cao", "sta radis", "kako si", "dobar dan",
              "good morning", "good afternoon", "good evening",
              "nazdar", "servus", "dobry den", "dobre rano", "dobry vecer",
              "dobre rano", "dobry den", "ahoj jak se mas", "jak se mas",
              "hallo", "guten tag", "guten morgen", "guten abend",
              "hallo wie geht es dir", "wie geht es dir", "servus",
              "hola", "buenos dias", "buenas tardes", "buenas noches",
              "hola como estas", "como estas", "que tal", "buenas",
              "bonjour", "salut", "bonsoir", "bonne journee",
              "bonjour comment vas tu", "comment vas tu",
              "comment allez vous", "ca va",
              "ciao", "buongiorno", "buonasera", "ciao come stai",
              "come stai", "come va", "salve",
              "czesc", "dzien dobry", "dobry wieczor", "hej",
              "czesc jak sie masz", "jak sie masz", "jak tam",
              "ola", "ola como estas", "como estas", "como vai",
              "bom dia", "boa tarde", "boa noite", "ola lia",
              "como te sentes", "tudo bem",
              "goedemorgen", "goedemiddag", "goedenavond", "hoi",
              "hallo hoe gaat het", "hoe gaat het", "hoe gaat het met je",
              "hoe is het", "dag lia", "hoi lia",
              "привет", "здравствуйте", "здравствуй", "добрый день",
              "доброе утро", "добрый вечер", "привет лия", "здарова",
              "привіт", "вітаю", "доброго ранку", "доброго дня",
              "доброго вечора", "добрий день", "добрий вечір",
              "добрий ранок", "привіт лія", "привіт як справи",
              "як справи", "hej", "hej ako sa mas",
              "здравей", "здравейте", "добро утро", "добър ден",
              "добър вечер", "здравей как си", "как си",
              "salut", "salut ce faci", "ce faci", "buna dimineata",
              "buna ziua", "buna seara", "salut lia",
              "szia", "szia hogy vagy", "hogy vagy", "jo reggelt",
              "jo napot", "jo estet", "sziasztok", "szia lia",
              "sup", "gud morning",
              "good mornin", "hw r u", "how r u", "comment ca va"}
_FAREWELLS = {"goodbye", "bye", "see you", "dovidenia", "maj sa",
              "maj sa pekne", "dobru noc", "nashledanou", "mej se",
              "mej se hezky", "dobrou noc", "auf wiedersehen",
              "tschuss", "bis bald", "gute nacht", "machs gut",
              "adios", "hasta luego", "hasta manana", "buenas noches",
              "nos vemos", "chao", "au revoir", "a bientot",
              "bonne nuit", "a demain", "bonne journee",
              "arrivederci", "a presto", "buonanotte", "a domani",
              "do widzenia", "dobranoc", "do zobaczenia", "pa",
              "milego dnia",
              "adeus", "tchau", "ate logo", "ate amanha",
              "tot ziens", "doei", "tot morgen", "goedenacht",
              "tot straks", "dag",
              "до свидания", "пока", "спокойной ночи", "до завтра",
              "увидимся", "до встречи",
              "до побачення", "бувай", "добраніч", "до завтра",
              "побачимося", "до зустрічі",
              "boa noite", "ate ja", "see ya", "see ya later",
              "see you later", "cya", "later", "cya tomorrow",
              "see you tomorrow", "see ya tomorrow", "cau zajtra",
              "uvidime sa zajtra", "maj sa pekne", "dobru noc lia",
              "довиждане", "чао", "лека нощ", "до скоро", "до утре",
              "la revedere", "pa pa", "noapte buna",
              "viszontlatasra", "szia viszlat", "jo ejszakat",
              "holnap talalkozunk"}
_THANKS = {"thanks", "thank you", "dakujem", "thx", "diky", "vdaka",
           "hvala", "hvala lepa", "hvala lijepa",
           "dakujem pekne", "vdaka moc", "dekuji", "dekuji moc",
           "dekuji pekne", "diky moc", "danke", "vielen dank",
           "danke schon", "danke sehr", "herzlichen dank",
           "gracias", "muchas gracias", "mil gracias",
           "merci", "merci beaucoup", "merci bien", "mille mercis",
           "grazie", "grazie mille", "molte grazie", "grazie tante",
           "dziekuje", "dziekuje bardzo", "dzieki", "dzieki wielkie",
           "bardzo dziekuje",
           "obrigado", "obrigada", "muito obrigado", "muito obrigada",
           "obrigado pela ajuda", "valeu",
           "dank je", "dank je wel", "dank u", "dank u wel",
           "dankjewel", "dankuwel", "hartelijk dank", "bedankt",
           "спасибо", "спасибо большое", "большое спасибо",
           "благодарю", "спасибо за помощь",
           "дякую", "дякую дуже", "дуже дякую", "дякую за допомогу",
           "щиро дякую",
           "thnk u", "thnk you", "dik", "diky", "dik moc", "diky moc",
           "благодаря", "благодаря много", "много благодаря",
           "мерси", "благодаря за помощта",
           "multumesc", "multumesc foarte mult", "multumesc mult",
           "mersi", "mersi mult",
           "koszonom", "koszonom szepen", "nagyon koszonom", "koszi",
           "thanks a lot", "thank u", "thx a lot", "thx mate",
           "thanks mate", "thx a lot mate", "thanks a lot mate"}
_FOLLOWUPS = {"why", "how", "and", "more", "continue", "really", "example",
              "preco", "ako", "viac", "pokracuj", "priklad", "naozaj",
              "proc", "jak", "dal", "opravdu", "warum", "wie",
              "weiter", "beispiel", "wirklich", "und",
              "porque", "como", "mas", "continua", "ejemplo", "de verdad",
              "pourquoi", "comment", "plus", "continue", "exemple",
              "vraiment", "perche", "come", "continua", "esempio",
              "davvero", "ancora",
              "dlaczego", "jak", "wiecej", "kontynuuj", "przyklad",
              "naprawde",
              "porque", "como", "mais", "continua", "exemplo",
              "a serio", "outra vez",
              "waarom", "hoe", "meer", "ga door", "voorbeeld",
              "echt waar", "en verder", "vertel meer",
              "почему", "как", "еще", "продолжай", "пример",
              "правда", "дальше", "расскажи еще", "и дальше",
              "чому", "як", "ще", "продовжуй", "приклад",
              "справді", "далі", "розкажи ще", "і далі",
              "miert", "hogyan", "tovabb", "peldaul", "tenyleg",
              "meselj meg",
              "de ce", "cum", "mai mult", "continua", "exemplu",
              "serios", "spune mai mult",
              "защо", "как", "още", "продължи", "пример",
              "наистина", "разкажи още", "и после"}


# Short conversational reactions: these are not knowledge questions,
# so they must never be answered with a random knowledge/opinion
# template in another language (Andrej's "cool" bug).
_REACTIONS = {
    "cool", "wow", "nice", "great", "awesome", "amazing", "ok", "okay",
    "lol", "haha", "hmm", "interesting", "super", "perfect", "good",
    "bad", "sad", "happy", "yes", "no", "maybe", "really", "oh",
    "genial", "increible", "perfecto", "vale", "vaya", "claro",
    "skvele", "super", "parada", "zaujimave", "dobre", "zle",
    "toll", "klasse", "genau", "stimmt",
    "genial", "incroyable", "parfait", "super", "exactement",
    "d'accord", "bien sur", "evidemment",
    "fantastico", "incredibile", "perfetto", "esatto", "chiaro",
    "davvero", "bene", "male",
    "swietnie", "dokladnie", "jasne", "oczywiscie", "fantastycznie",
    "niesamowite", "idealnie", "zle", "dobrze",
    "incrivel", "perfeito", "exato", "claro", "fantastico",
    "maravilha", "otimo", "boa", "fixe", "legal",
    "geweldig", "fantastisch", "leuk", "precies", "natuurlijk",
    "inderdaad", "klopt", "jammer", "helaas", "gelukkig",
    "круто", "класс", "отлично", "хорошо", "плохо", "да", "нет",
    "может быть", "вау", "здорово", "понятно", "конечно", "точно",
    "жаль", "ура", "супер",
    "чудово", "добре", "погано", "так", "ні", "можливо", "вау",
    "зрозуміло", "звичайно", "точно", "шкода", "ура", "супер",
    "клас", "ок", "хм",
    # Filler/slang reactions (run 11): tone, not topic.
    "hm", "hmm", "ok cool", "cool right", "yeah right", "yes right",
    "ok right", "lol ok", "ok lol", "right", "yeah", "yep",
    "nah", "idk", "lol what", "wtf", "huh", "bruh", "meh", "yep",
    "nope", "sure", "fine", "whatever", "yay", "terrible", "awful",
    "hrozne", "strasne", "that sucks", "sucks", "no way", "ugh",
    "ouch", "jupi", "hurra", "skoda", "fuj", "au", "parada",
    "zle", "dobre", "stastny", "smutny",
    "szuper", "kiraly", "menő", "meno", "klassz", "nagyszeru",
    "erdekes", "jo", "rossz", "szomoru", "boldog", "igen", "nem",
    "talan", "tenyleg", "hmm",
    "super", "genial", "perfect", "exact", "desigur", "bine",
    "rau", "trist", "fericit", "da", "nu", "poate", "serios",
    "супер", "страхотно", "чудесно", "браво", "добре", "зле",
    "да", "не", "може би", "наистина", "ужасно", "ок",
}


class LanguageProcessor:
    def __init__(self, vocabulary: set[str] | None = None) -> None:
        self.vocabulary = set(CORE_VOCABULARY) | (vocabulary or set())

    def add_vocabulary(self, terms) -> None:
        for term in terms:
            for w in words(str(term).replace("_", " ")):
                if len(w) > 2:
                    self.vocabulary.add(w)

    # -- typo correction ---------------------------------------------------
    # Function words are never "corrected" into other words: changing
    # "that" to "what" would break intent patterns downstream.
    # Every language's marker words are protected: template/knowledge
    # vocabulary from other languages must never "correct" them
    # (French ciel -> Italian cielo, Spanish muchas -> mucca).
    NEVER_CORRECT = STOPWORDS | ITALIAN_ONLY | FRENCH_ONLY \
        | SPANISH_ONLY | GERMAN_ONLY | CZECH_ONLY | SLOVAK_ONLY \
        | PORTUGUESE_ONLY | DUTCH_ONLY | DUTCH_WEAK \
        | POLISH_ONLY | HUNGARIAN_ONLY | ROMANIAN_ONLY | {
        "that", "with", "from", "have", "has", "had", "will", "would",
        "there", "their", "they", "them", "then", "than", "into",
        "two", "one", "three", "numbers", "number", "adds", "adding",
        "called", "named", "remember", "teach", "learn", "store",
        "zapamataj", "pamatas", "vysvetli", "kolko", "preco", "sposobuje",
        "hlavne", "mesto", "funkciu", "napis", "porovnaj", "rozdiel",
        "predpovedaj", "naplanuj", "vyries", "vypocitaj", "premen",
        "zapamatuj", "zpusobuje", "dekuji", "hlavni", "kolik", "proc",
        "vysvetli", "porovnej", "rozdil", "funkci", "spocitej", "preved",
        "secte", "scita", "odecte", "nasobi", "spocita", "odcita",
        "sectete", "vynasobi", "vydeli", "ktera", "ktery", "ktere",
        "mile", "miles", "km", "celsius", "fahrenheit", "kelvin",
        "kilometers", "meters", "grams", "liters", "hours", "minutes",
        "hauptstadt", "schwerkraft", "pinguin", "verursacht", "erklare",
        "erklaere", "schreibe", "vergleiche", "unterschied", "zwischen",
        "merke", "dass", "kannst", "heisst", "prozent", "frankreich",
        "deutschland", "wiedersehen", "vielen", "danke", "hallo",
        "guten", "morgen", "abend", "heute", "bitte", "funktion",
        "zahlen", "addiert", "erinnerst", "gleichung", "berechne",
        "meilen", "kilometer", "gramm", "kilogramm", "liter",
        "stunden", "minuten", "sekunden", "grad", "celsius",
        "povie", "anglicky", "slovensky", "preloz", "nachadza",
        "percent", "krat", "deleno", "kolkeho", "ktory",
        "hola", "gracias", "adios", "buenos", "buenas", "tardes",
        "noches", "capital", "espana", "gravedad", "pinguino", "perro",
        "gato", "pajaro", "mamifero", "escribe", "funcion", "codigo",
        "recuerda", "aprende", "compara", "diferencia", "explica",
        "significa", "puedes", "quiero", "necesito", "eres", "tambien",
        "hoy", "manana", "ayer", "cuanto", "cual", "donde", "cuando",
        "quien", "porque", "como", "estas", "esta", "numeros",
        "nakodovat", "nakoduj", "napisat", "pythone", "vypis",
        "cool", "wow", "nice", "smart", "genial", "increible",
        "dice", "dime", "llamas", "sabes", "hacer", "quieres", "gusta",
        "hay", "tiene", "tienen", "hace", "ser", "estar", "estoy",
        "estan", "somos", "tengo", "tienes", "queremos", "pueden",
        "encuentra", "busca", "vive", "viven", "come", "bebe", "habla",
        "hablan", "trabaja", "estudia", "juega", "lee", "escribo",
        "leo", "como", "bebo", "vivo", "hablo", "trabajo", "estudio",
        "bonjour", "merci", "beaucoup", "salut", "bonsoir", "capitale",
        "france", "francais", "anglais", "chien", "chat", "oiseau",
        "mammifere", "eau", "terre", "soleil", "lune", "maison",
        "ecole", "livre", "ville", "pays", "riviere", "montagne",
        "arbre", "fleur", "ami", "famille", "enfant", "femme",
        "fonction", "souviens", "explique", "signifie", "combien",
        "quelle", "quel", "quand", "pourquoi", "comment", "gravite",
        "pingouin", "photosynthese", "paris", "pomme", "pain",
        "fromage", "voiture", "avion", "bateau", "velo", "cheval",
        "vache", "poisson", "papillon", "abeille", "loup", "renard",
        "ours", "souris", "elephant", "singe", "manchot", "hibou",
        "aigle", "connaissance", "memoire", "raisonnement", "modele",
        "systeme", "projet", "exemple", "question", "reponse",
        "verite", "amour", "genial", "incroyable", "parfait", "clair",
        "aujourd", "demain", "hier", "semaine", "annee", "heure",
        "jour", "nuit", "matin", "soir", "rouge", "bleu", "vert",
        "blanc", "noir", "jaune", "fois", "divise", "nombres", "mot",
        "phrase", "langue", "coeur", "cerveau", "corps", "oeil",
        "main", "tete", "sang", "lumiere", "chaleur", "cellule",
        "oxygene", "planete", "etoile", "univers", "histoire",
        "geographie", "mathematiques", "physique", "chimie",
        "biologie", "science", "est", "sont", "suis", "sommes", "font", "europe", "additionne", "nombres", "dank", "vielen",
        "etes", "dit", "appelles", "sais", "faire", "veux", "aime",
        "peux", "dois", "entre", "difference", "comparer",
        "ciao", "grazie", "buongiorno", "buonasera", "arrivederci",
        "italia", "italiano", "roma", "gatto", "cane", "uccello",
        "mammifero", "pesce", "albero", "fiore", "acqua", "sole",
        "scuola", "libro", "citta", "paese", "fiume", "montagna",
        "amico", "famiglia", "bambino", "uomo", "donna", "scrivi",
        "funzione", "codice", "ricorda", "confronta", "differenza",
        "spiega", "spiegami", "significa", "puoi", "voglio", "sono",
        "anche", "molto", "oggi", "domani", "ieri", "settimana",
        "giorno", "notte", "grande", "piccolo", "veloce", "lento",
        "rosso", "verde", "bianco", "nero", "giallo", "parola",
        "frase", "lingua", "inglese", "slovacco", "oceano", "lago",
        "deserto", "foresta", "spiaggia", "cuore", "cervello",
        "corpo", "occhio", "mano", "testa", "sangue", "luce",
        "elettricita", "ossigeno", "stella", "storia", "geografia",
        "matematica", "chimica", "biologia", "scienza", "conoscenza",
        "ragionamento", "intelligenza", "sistema", "progetto",
        "esempio", "domanda", "risposta", "verita", "amore", "vita",
        "gravita", "pinguino", "fotosintesi", "perche", "quanto",
        "quale", "come", "stai", "chiami", "cielo", "pioggia",
        "neve", "vento", "fuoco", "cavallo", "mucca", "pecora",
        "capra", "maiale", "gallina", "anatra", "serpente",
        "farfalla", "ape", "formica", "ragno", "lupo", "volpe",
        "orso", "topo", "elefante", "scimmia", "gufo", "aquila",
        "pane", "formaggio", "macchina", "treno", "aereo", "nave",
        "strada", "ponte", "stazione", "mercato", "negozio", "banca",
        "museo", "teatro", "chiesa", "castello", "giardino", "cucina",
        "camera", "finestra", "porta", "sedia", "letto", "somma",
        "moltiplica", "dividi", "numeri", "fantastico", "perfetto",
        "esatto", "davvero", "continua", "aiuto", "mille", "prego",
        "tra", "fra", "che", "cosa", "dove", "quando", "chi",
        "fare", "puoi", "sei", "sai", "vuoi", "stai", "chiami",
        "qual", "simple", "simply", "words", "easy", "child",
        "between", "difference", "explain", "write", "function",
        "solve", "equation", "calculate", "convert", "capital",
        "questo", "quella", "dica", "dice", "dove", "trova",
    } | set(POLISH_NUMBER_WORDS) | set(POLISH_NUMBER_SCALES) \
        | set(ITALIAN_NUMBER_WORDS) | set(ITALIAN_NUMBER_SCALES) \
        | set(SLOVAK_NUMBER_WORDS) | set(SLOVAK_NUMBER_SCALES) \
        | set(SPANISH_NUMBER_WORDS) | set(SPANISH_NUMBER_SCALES) \
        | set(FRENCH_NUMBER_WORDS) | set(FRENCH_NUMBER_SCALES) \
        | set(DUTCH_NUMBER_WORDS) | set(DUTCH_NUMBER_SCALES) \
        | DUTCH_NUMBER_FORMS | RUSSIAN_ONLY | UKRAINIAN_ONLY \
        | BULGARIAN_ONLY | SERBIAN_ONLY | BELARUSIAN_ONLY \
        | set(RUSSIAN_NUMBER_WORDS) | set(RUSSIAN_NUMBER_SCALES) \
        | set(UKRAINIAN_NUMBER_WORDS) | set(UKRAINIAN_NUMBER_SCALES) \
        | set(ROMANIAN_NUMBER_WORDS) | set(ROMANIAN_NUMBER_SCALES) \
        | set(BULGARIAN_NUMBER_WORDS) | set(BULGARIAN_NUMBER_SCALES) \
        | BULGARIAN_TRANSLIT_ONLY \
        | RUSSIAN_TRANSLIT_ONLY | UKRAINIAN_TRANSLIT_ONLY \
        | FILLER_WORDS | set(SLANG_MEANINGS) | {
        "кошкой", "собакой", "птицей", "животным", "млекопитающим",
        "рыбой", "страной", "городом", "рекой", "горой", "морем",
        "землей", "водой", "книгой", "школой", "семьей", "работой",
        "россии", "франции", "германии", "словакии", "чехии",
        "польши", "испании", "италии", "португалии", "японии",
        "европе", "москве", "петербурге", "сибири", "казани",
        "кошку", "собаку", "птицу", "рыбу", "страну", "функцию",
        "гравитацию", "столицу", "разницу", "причину", "программу",
        "ошибку", "планету", "kak", "dela", "chto", "stolitsa",
        "funkciya", "funkciyu",
        "funktsiya", "funktsiyu", "rossii", "svidaniya", "segodnya",
        "zavtra", "vchera", "koshka", "pingvin", "horosho",
        "khorosho", "pozhalujsta",
        # Ukrainian inflected forms (run 11 typo protection).
        "кішкою", "собакою", "пташкою", "твариною", "ссавцем",
        "рибою", "країною", "містом", "річкою", "горою", "морем",
        "землею", "водою", "книгою", "школою", "сім'єю", "роботою",
        "україні", "франції", "німеччини", "словаччини", "чехії",
        "польщі", "іспанії", "італії", "португалії", "японії",
        "європі", "києві", "львові", "кішку", "собаку", "пташку",
        "рибу", "країну", "функцію", "гравітацію", "столицю",
        "різницю", "причину", "програму", "помилку", "планету",
        "pryvit", "dyakuyu", "shcho", "stolycya", "ukrayiny",
        # Polish inflected forms (run 12 regression: kotem->komen)
        "kotem", "psem", "kota", "psa", "kotowi", "psowi",
        "miedzy", "roznica", "jaka",
    }

    # Candidate words that belong to one language: correcting a word
    # in another language into one of these is how "quantam" became
    # Italian "quanto" and "skole" became "sole". A candidate from a
    # different language than the detected one is excluded outright.
    _CANDIDATE_LANG = {}
    for _lang, _words in (
            ("sk", SLOVAK_ONLY | {"lekar", "hlavne", "mysliet",
                                  "robim", "naucit", "modra",
                                  "teplo", "svetlo", "pribeh",
                                  "teraz", "pohode"}),
            ("cs", CZECH_ONLY | {"praha", "preved"}),
            ("de", GERMAN_ONLY | {"englisch", "slowakisch"}), ("es", SPANISH_ONLY | {"fotosintesis"}),
            ("fr", FRENCH_ONLY),
            ("it", ITALIAN_ONLY | {"sono", "quanto", "sole",
                                   "fotosintesi"}),
            ("pl", POLISH_ONLY), ("pt", PORTUGUESE_ONLY),
            ("nl", DUTCH_ONLY | {"wit", "kat", "hond", "vis"}),
            ("ru", RUSSIAN_ONLY), ("uk", UKRAINIAN_ONLY),
            ("hu", HUNGARIAN_ONLY), ("ro", ROMANIAN_ONLY),
            ("bg", BULGARIAN_ONLY),
            # English function/entity words are also English, even
            # when another language uses the same spelling (capital
            # in Portuguese must not block captial->capital in an
            # English question).
            ("en", _FUNCTION_WORDS | {"slovakia", "hungary",
                                      "calculator", "game",
                                      "price", "phone", "thank",
                                      "team", "tuple", "computing",
                                      "maiden", "thats", "story", "english"})):
        for _w in _words:
            _CANDIDATE_LANG.setdefault(_w, set()).add(_lang)
    del _lang, _words, _w

    def correct_word(self, word: str,
                     language: str | None = None) -> str:
        w = word.lower()
        if normalize(w) in self.vocabulary:
            return word  # known word written with diacritics, not a typo
        if w in self.vocabulary or w in self.NEVER_CORRECT \
                or normalize(w) in self.NEVER_CORRECT \
                or not w.isalpha():
            return word
        if len(w) <= 3:
            # Pure transposition into a known word (teh->the,
            # hwo->how), or a heavy-typo fragment of a function
            # word (wht->what: vowel dropped, skeleton preserved).
            # Anything else is slang or a valid short word.
            if len(w) == 3:
                for i in (0, 1):
                    swapped = w[:i] + w[i + 1] + w[i] + w[i + 2:]
                    if swapped in STOPWORDS or swapped in CORE_VOCABULARY:
                        return swapped
                skeleton = consonant_skeleton(w)
                matches = [c for c in _FUNCTION_WORDS
                           if consonant_skeleton(c) == skeleton
                           and damerau_levenshtein(w, c) <= 1]
                if len(matches) == 1:
                    return matches[0]
            return word
        # Elongated slang spelling: sooo->so, veeeery->very,
        # pleeease->please. Collapse 3+ repeats and accept the
        # collapsed form when it is a known word.
        collapsed = re.sub(r"(.)\1{2,}", r"\1", w)
        if collapsed != w and (collapsed in self.vocabulary
                               or collapsed in STOPWORDS
                               or len(collapsed) <= 3):
            return collapsed
        if w.endswith("s") and w[:-1] in self.vocabulary:
            return word  # regular plural of a known word, not a typo
        # Conservative correction (bug hunt 2026-12-13): the old rule
        # rewrote valid words into knowledge-graph proper names
        # (fell->cell, joke->jose, normal->norway, dark->park) and
        # the invented word became the answer topic. Now a correction
        # must share the first letter, land in the hand-authored core
        # vocabulary (never a proper name from the graph), and be a
        # single edit (two only for long words sharing a 2-letter
        # prefix). Unknown-but-valid words pass through unchanged.
        limit = 1 if len(w) < 6 else 2
        best, best_key = None, None
        for candidate in CORE_VOCABULARY:
            if candidate[0] != w[0] or abs(len(candidate) - len(w)) > limit:
                continue
            if language:
                cand_langs = self._CANDIDATE_LANG.get(candidate)
                if cand_langs and language not in cand_langs:
                    continue  # foreign lookalike, never a correction
            if limit == 2 and len(w) >= 8 and candidate[:2] != w[:2]:
                continue
            dist = edit_distance(w, candidate, limit)
            if dist > limit:
                continue
            prefix = 0
            for a, b in zip(w, candidate):
                if a != b:
                    break
                prefix += 1
            # Frequency prior: a common function/everyday word beats
            # an equally close rare or foreign word (wiht->with, not
            # Dutch wit; teh->the).
            frequent = candidate in STOPWORDS or candidate in {
                "with", "the", "they", "about", "would", "could",
                "should", "learn", "write", "wrote", "present",
                "better", "prefer", "quantum", "photosynthesis"}
            key = (dist, -prefix, 0 if frequent else 1, candidate)
            if best_key is None or key < best_key:
                best, best_key = candidate, key
        if best is not None:
            return best
        # Heavy-typo fallback (run 12): several edits in one word
        # (slovkia->slovakia, captial->capital) or a dropped vowel.
        # Only an unambiguous best candidate wins; ties prefer an
        # exact-length function/entity word, never a foreign
        # lookalike (same language filter as above).
        # Run 17: combined-score ranker (distance + skeleton +
        # prefix + length + language) instead of bare distance,
        # so ties land on the intended word. A near-tie at the
        # top (within 1 point) is still refused as ambiguous.
        heavy = rank_typo_candidates(
            w, CORE_VOCABULARY, language=language,
            candidate_langs=self._CANDIDATE_LANG)
        if heavy:
            top_score, top = heavy[0]
            rivals = [c for score, c in heavy[1:]
                      if score - top_score < 1.0]
            if not rivals:
                return top
        return word

    def correct_text(self, text: str) -> tuple[str, dict]:
        corrections: dict[str, str] = {}
        out = []
        language = detect_language(text)
        for token in tokenize(text):
            if token.isalpha():
                fixed = self.correct_word(token, language)
                if fixed.lower() != token.lower():
                    corrections[token.lower()] = fixed
                    out.append(fixed)
                    continue
            out.append(token)
        # Re-join without spaces before punctuation.
        result = ""
        for token in out:
            if result and token not in ".,!?;:)":
                result += " "
            result += token
        return result, corrections

    # -- entities / concepts -------------------------------------------------
    def extract_concepts(self, text: str) -> list[str]:
        return keywords(text)

    def extract_entities(self, text: str) -> dict:
        entities: dict[str, list[str]] = {}
        quoted = re.findall(r'"([^"]+)"', text)
        if quoted:
            entities["quoted"] = quoted
        numbers = re.findall(r"\b\d+(?:\.\d+)?\b", text)
        if numbers:
            entities["numbers"] = numbers
        proper = [t for t in tokenize(text)[1:] if t[:1].isupper() and t.isalpha()]
        if proper:
            entities["proper_nouns"] = proper
        return entities

    # -- intent --------------------------------------------------------------
    def detect_intent(self, text: str, context: dict | None = None) -> Intent:
        """Detect intent using patterns first, then conversational context.

        ``context`` may carry ``last_intent`` and ``last_topic`` from the
        previous turn, which lets short follow-ups ("why?", "and dogs?")
        inherit meaning instead of falling into a generic bucket.
        """
        context = context or {}
        # Speech recognizers often format a spoken percentage as "15%".
        if "%" in text or "percent" in text.lower():
            numbers=replace_english_number_words(text.lower().strip(" .?!"))
            percent=re.fullmatch(r"(?:(?:how much is|what is|what's|calculate) )?(\d{1,12}(?:\.\d+)?) *(?:%|percent) of (\d{1,12}(?:\.\d+)?)",numbers)
            if percent:
                return Intent("math",.95,{"expression":f"{percent[1]} / 100 * {percent[2]}"},[],text,{})
        # A newly taught name is usually absent from the vocabulary.
        # Correcting it before storage silently changes the subject.
        if re.match(r"^(?:(?:remember|learn) that |(?:zapamataj si|pamataj si|nauc sa),? ze )",
                    normalize(text)):
            corrected, corrections = text.strip(), {}
        else:
            corrected, corrections = self.correct_text(text.strip())
        lowered = " ".join(re.sub(
            r"([.!?;:])(?!\d)", " ",
            apply_synonyms(normalize(corrected)).replace(
                ",", " ")).split()).strip(" .!?¿¡")
        detected = detect_language(corrected)
        if detected == "hu":
            # pingvin is Hungarian for penguin, not transliterated
            # Russian, in a Hungarian sentence.
            lowered = lowered.replace("пингвин", "pingvin")
        if detected == "hr":
            from lia.croatian import replace_croatian_number_words
            lowered = replace_croatian_number_words(lowered)
        if detected == "sr":
            from lia.serbian import replace_serbian_number_words
            lowered = replace_serbian_number_words(lowered)
        else:
            lowered = replace_slovak_number_words(lowered)
        if detected == "en":
            lowered = replace_english_number_words(lowered)
        lowered = replace_verbal_operators(lowered)
        if detected == "es":
            lowered = replace_spanish_number_words(lowered)
        if detected == "fr":
            lowered = replace_french_number_words(lowered)
        if detected == "it":
            lowered = replace_italian_number_words(lowered)
        if detected == "pl":
            lowered = replace_polish_number_words(lowered)
        if detected == "pt":
            lowered = replace_portuguese_number_words(lowered)
        if detected == "nl":
            lowered = replace_dutch_number_words(lowered)
        if detected == "ru":
            lowered = replace_russian_number_words(lowered)
        if detected == "uk":
            lowered = replace_ukrainian_number_words(lowered)
        if detected == "hu":
            lowered = replace_hungarian_number_words(lowered)
        if detected == "ro":
            lowered = replace_romanian_number_words(lowered)
        if detected == "bg":
            lowered = replace_bulgarian_number_words(lowered)
        if detected == "hr":
            from lia.croatian import replace_croatian_number_words
            lowered = replace_croatian_number_words(lowered)
        if detected == "sr":
            from lia.serbian import replace_serbian_number_words
            lowered = replace_serbian_number_words(lowered)
        if any(w in lowered for w in ("puta", "posto", "koliko")):
            # Serbian/Croatian math often detects as sk/hr; number
            # words must still parse (petnaest puta osam = 120).
            from lia.serbian import replace_serbian_number_words
            lowered = replace_serbian_number_words(lowered)
        # Verbal operators again after number words became digits
        # ("dvadeset jedan plus tri" -> "21 plus 3" -> "21 + 3").
        lowered = replace_verbal_operators(lowered)
        concepts = self.extract_concepts(corrected)
        entities = self.extract_entities(corrected)
        entities["language"] = detected

        # Try-to-answer guard (run 11): filler/slang is tone, not
        # topic. "hm means thinking" teaches slang, "hm ok print
        # (\"hello\") prints hello cool right?" affirms a code fact,
        # "lol ok thx" is thanks, "ok cool"/"hm" is a reaction.
        # None of these may end in honest-unknown about the filler.
        _teach_slang = re.match(
            r"^([\w'\u2019\-]+) (?:means|is slang for|znamena|"
            r"означає|значит|означает|означава|значи) (.+)$", lowered)
        if _teach_slang and not lowered.startswith(
                ("what ", "co ", "що ", "что ", "какво ")):
            entities.update({"subject": _teach_slang.group(1),
                             "object": _teach_slang.group(2),
                             "topic": _teach_slang.group(1)})
            return Intent("teach_slang", 0.92, entities, concepts,
                          corrected, corrections)
        _orig_lowered = lowered
        if not re.search(
                r"(?:what does \S+ (?:mean|stand for)|"
                r"co znamena \S+|čo znamená \S+|"
                r"що означає \S+|что значит \S+|"
                r"какво означава \S+)$", lowered):
            lowered = strip_fillers(lowered)
        _tokens = lowered.split()
        _orig_tokens = _orig_lowered.split()
        _thanks_words = {"thanks", "dakujem", "dekuji", "danke",
                         "gracias", "merci", "grazie", "dziekuje",
                         "obrigado", "obrigada", "спасибо", "дякую",
                         "dik", "diky", "bedankt", "multumesc",
                         "mersi", "благодаря", "мерси", "hvala"}
        if _orig_tokens and any(t in _thanks_words
                                for t in _orig_tokens) and all(
                t in _thanks_words or t in FILLER_WORDS
                or t in {"a", "lot", "very", "much", "mate", "moc",
                         "pekne", "velmi", "дуже", "большое",
                         "велике", "foarte", "mult", "multa",
                         "много", "за", "помощта"}
                for t in _orig_tokens):
            return Intent("thanks", 0.95, entities, concepts,
                          corrected, corrections)
        if _orig_tokens and all(
                t in FILLER_WORDS or t in _REACTIONS
                for t in _orig_tokens):
            return Intent("reaction", 0.9, entities, concepts,
                          corrected, corrections)
        _print_affirm = re.search(
            r"print\s*\(\s*['\"]([^'\"]+)['\"]\s*\)\s*"
            r"prints?\s+(.+)$", _orig_lowered)
        if _print_affirm:
            entities.update({"topic": "print",
                             "code_output": _print_affirm.group(1),
                             "statement": _orig_lowered})
            return Intent("affirm", 0.93, entities, concepts,
                          corrected, corrections)
        if _orig_lowered.rstrip(" ?!.").endswith(
                ("right", "yeah", "správne", "spravne", "правильно")) \
                and len(_tokens) >= 2 and not _orig_lowered.startswith(
                    ("what", "why", "how", "when", "where", "who",
                     "co ", "ako ", "preco ", "що ", "як ", "чому ")):
            entities.update({"topic": _tokens[0] if _tokens else "",
                             "statement": lowered})
            return Intent("affirm", 0.85, entities, concepts,
                          corrected, corrections)

        # Conversational guard (Andrej's messy-input reports): short
        # small-talk with typos/slang must be answered conversationally
        # BEFORE pattern/retrieval matching, never with an entity
        # template (Unicode bell, calendar date, ...). Typo-tolerant:
        # fell~feel, hats~that's, u~you, mas~máš without diacritics.
        _smalltalk = (
            r"how (?:do you|are you|you) (?:feel|fell|feeling|doing)"
            r"|how(?:'s| is) it going|how are (?:you|u)\b"
            r"|(?:are|r) (?:you|u) (?:ok|okay|alright|fine|good)"
            r"|\bu ok\b|you ok\b"
            r"|(?:hats|thats|that is|thats not|hats not) not normal"
            r"|not normal|what(?:'s| is) wrong with you"
            r"|ako sa (?:mas|mate|citis|citite)"
            r"|co (?:robis|robite|mas nove|je nove)"
            r"|jak se (?:mas|mate|citis)"
            r"|co (?:delas|delate)"
            r"|wie geht(?:'s| es)(?: dir| ihnen)?"
            r"|como (?:estas|te sientes|te va)"
            r"|comment (?:vas tu|allez vous|te sens tu)"
            r"|come (?:stai|ti senti)"
            r"|jak sie (?:masz|czujesz)"
            r"|como (?:estas|te sentes|vai|va)"
            r"|hoe gaat het(?: met je| met jou)?|hoe is het"
            r"|ik ben (?:verdrietig|moe|blij|boos|eenzaam)"
            r"|vertel (?:me )?een grap"
            r"|what(?:'s| is) up|sup lia|hey lia how"
            r"|^sup$|^hw r u$|how r u|gud morning"
            r"|comment ca va|ca va bien"
            r"|i(?:'m| am) (?:sad|bored|tired|happy|angry|lonely|hungry)"
            r"|^im (?:sad|bored|tired|happy|hungry)"
            r"|i feel (?:sad|happy|tired|bored|lonely|angry|hungry|bad|great|awful|terrible)"
            r"|i feel like (?:crying|sleeping|eating|giving up)"
            r"|(?:im|i am) so+ (?:tired|sad|happy|bored)"
            r"|so tired today|tired today"
            r"|i had a (?:bad|terrible|awful|great|good) day"
            r"|som (?:smutny|smutna|unaveny|unavena|stastny|stastna|hladny|hladna|chory|chora)"
            r"|jsem (?:smutny|smutna|unaveny|unavena|stastny|stastna|hladovy|nemocny)"
            r"|je mi (?:smutno|zle|dobre|fajn)"
            r"|mam (?:zly|strasny|hrozny|dobry|super) den"
            r"|(?:nudim|nudis) sa|nudim se"
            r"|neviem ci (?:mam|ist)|neviem sa rozhodnut"
            r"|co (?:robime|budeme robit|ideme robit) (?:dnes|zajtra|vecer)"
            r"|what (?:shall|should) we do (?:tonight|today|tomorrow)"
            r"|co si mam dat|co mam jest"
            r"|tell me a joke|povedz mi vtip|rekni mi vtip"
            r"|want to hear a joke|hear a joke|chcem vtip"
            r"|i love you|mam ta (?:rad|rada)|lubim ta|milujem ta"
            r"|you are (?:stupid|dumb|useless)|si (?:hlupa|hlupy|blba|blby)"
            r"|^sorry$|^prepac$|^prepacte$|i am sorry|je mi luto"
            r"|how old are you|kolko mas rokov"
            r"|are you alive|do you have feelings|mas pocity"
            r"|tell me something interesting"
            r"|povedz mi nieco zaujimave"
            r"|what should (?:i|we) (?:do|make|build)|neviem co (?:mam robit|robit)"
            r"|i do not know what to do|neviem co so sebou"
            r"|(?:what is|whats|how is) the weather|weather (?:today|tomorrow)"
            r"|ake je (?:dnes |zajtra )?pocasie|pocasie (?:dnes|zajtra)"
            r"|как дела|как ты\b|как себя чувствуешь|как поживаешь"
            r"|расскажи (?:мне )?(?:анекдот|шутку)"
            r"|мне (?:грустно|скучно|одиноко|плохо)"
            r"|я (?:устал|устала|грущу|скучаю)"
            r"|люблю тебя|ты (?:глупая|глупый|дура|дурак)"
            r"|^извини$|^прости$|мне жаль"
            r"|сколько тебе лет|ты живая|у тебя есть чувства"
            r"|расскажи что ?- ?нибудь интересн"
            r"|что (?:нам|мне) (?:сделать|делать|придумать)"
            r"|какая (?:сегодня |завтра )?погода|погода (?:сегодня|завтра)"
            r"|як справи|як ти\b|як себе почуваєш|як поживаєш"
            r"|розкажи (?:мені )?(?:анекдот|жарт)"
            r"|мені (?:сумно|нудно|самотньо|погано)"
            r"|я (?:втомився|втомилася|сумую|нуджуся)"
            r"|люблю тебе|ти (?:дурна|дурний|дурепа)"
            r"|^вибач$|^пробач$|мені шкода"
            r"|скільки тобі років|ти жива|у тебе є почуття"
            r"|розкажи щось цікаве"
            r"|що (?:нам|мені) (?:зробити|робити|придумати)"
            r"|що робимо|що будемо робити"
            r"|яка (?:сьогодні |завтра )?погода|погода (?:сьогодні|завтра)"
            r"|hogy vagy|hogy erzed magad|mi ujsag|meselj (?:egy )?viccet"
            r"|szomoru vagyok|faradt vagyok|boldog vagyok|unatkozom"
            r"|szeretlek|hany eves vagy|elsz\b|vannak erzelmeid"
            r"|meselj valami erdekeset|mit csinaljunk|mit csinaljak"
            r"|milyen (?:ma |holnap )?az ido|idojaras (?:ma|holnap)"
            r"|ce faci|cum te simti|ce mai faci|spune(?: mi)? o gluma"
            r"|sunt (?:trist|trista|obosit|obosita|fericit|fericita|singur|singura)"
            r"|te iubesc|cati ani ai|esti vie|ai sentimente"
            r"|spune(?: mi)? ceva interesant|ce sa facem|ce facem"
            r"|cum este vremea|vremea (?:astazi|maine)"
            r"|как си\b|как се чувстваш|как върви"
            r"|разкажи (?:ми )?(?:виц|нещо интересно)"
            r"|тъжен съм|тъжна съм|уморен съм|уморена съм"
            r"|щастлив съм|щастлива съм|гладен съм|гладна съм"
            r"|обичам те|на колко години си|жива ли си"
            r"|имаш ли чувства|какво да (?:правим|направим)"
            r"|какво (?:ще )?правим|какво е времето"
            r"|времето (?:днес|утре)")
        if re.search(_smalltalk, lowered):
            entities["topic"] = "smalltalk"
            return Intent("smalltalk", 0.92, entities, concepts,
                          corrected, corrections)
        if lowered in _REACTIONS:
            return Intent("reaction", 0.9, entities, concepts,
                          corrected, corrections)
        _compound = (len(words(lowered)) > 4 and (
            "?" in corrected or any(
                w in lowered.split() for w in
                ("what", "how", "why", "when", "where", "who",
                 "co", "ako", "preco", "kolko")))) or \
            any(ch.isdigit() for ch in lowered)
        if lowered in _GREETINGS or _orig_lowered in _GREETINGS or (
                not _compound and any(
                lowered.startswith(g + " ") for g in _GREETINGS)):
            return Intent("greeting", 0.95, entities, concepts, corrected, corrections)
        if lowered in _FAREWELLS or lowered.startswith(
                ("goodbye", "cya ", "see you", "see ya", "maj sa",
                 "nashledanou", "auf wiedersehen", "tschuss",
                 "do widzenia", "dobranoc", "tot ziens", "doei",
                 "до свидания", "спокойной ночи",
                 "до побачення", "добраніч", "viszontlatasra",
                 "jo ejszakat", "la revedere", "noapte buna",
                 "довиждане", "лека нощ", "до скоро",
                 "dovidenja", "prijatno")):
            return Intent("farewell", 0.95, entities, concepts, corrected, corrections)
        if lowered in _THANKS or (not _compound and lowered.startswith(
                ("thank", "dekuji", "dakujem", "danke", "vielen dank",
                 "grazie", "merci", "gracias", "dziekuje", "dzieki",
                 "obrigado", "obrigada", "muito obrigado",
                 "muito obrigada", "dank je", "dank u", "dankjewel",
                 "dankuwel", "bedankt", "hartelijk dank",
                 "спасибо", "благодарю", "thx", "dik",
                 "дякую", "щиро дякую", "koszonom", "koszi",
                 "благодаря", "мерси",
                 "multumesc", "mersi", "hvala",
                 "thnk u", "thank u"))):
            return Intent("thanks", 0.95, entities, concepts, corrected, corrections)
        # Paraphrase tolerance (run 14 checker): "a čo vieš robiť?",
        # "what can you do in english please?" must hit the same
        # exact-phrase sets as the bare forms.
        _bare = re.sub(r"^(?:a|and|also|tak|no|hey|hej) +", "", lowered)
        _bare = re.sub(r" +(?:please|prosim|prosím|in english|po anglicky|po slovensky|in slovak)$", "", _bare).strip()
        _bare = re.sub(r"[, ]+(?:reci mi bre|reci mi|tell me bre|tell me|bre)$", "", _bare).strip(" ,")
        if _bare in {"who are you", "what are you", "your name",
                       "kto si", "co si", "ako sa volas", "kdo jsi", "co jsi",
               "jak se jmenujes", "wer bist du", "was bist du",
               "wie heisst du", "wie heißt du",
               "quien eres", "que eres", "como te llamas",
               "cual es tu nombre",
               "qui es tu", "qui es-tu", "qu'est ce que tu es",
               "comment t'appelles tu", "comment tu t'appelles",
               "quel est ton nom",
               "chi sei", "cosa sei", "come ti chiami",
               "qual e il tuo nome",
               "kim jestes", "czym jestes", "jak sie nazywasz",
               "jak masz na imie",
               "quem es tu", "quem es", "o que es tu", "como te chamas",
               "qual e o teu nome",
               "wie ben je", "wat ben je", "hoe heet je",
               "wat is je naam", "wie ben jij",
               "кто ты", "что ты", "как тебя зовут", "как твое имя",
               "хто ти", "що ти", "як тебе звати", "як твоє ім'я",
               "як тебе звати?",
               "ki vagy", "mi vagy", "hogy hivnak",
               "mi a neved",
               "cine esti", "ce esti", "cum te cheama",
               "care este numele tau",
               "кой си ти", "кой си", "какво си", "как се казваш",
               "какво е името ти",
               "ko si ti", "tko si ti", "sta si ti",
               "wat is ur name",
               "what is ur name", "whats ur name", "ur name"}:
            return Intent("identity", 0.95, entities, concepts, corrected, corrections)
        if _bare in {"what can you do", "help", "your abilities",
                       "co vies", "co dokazes", "pomoc", "tvoje schopnosti",
               "co vies robit", "co dokazes robit", "co vies urobit",
               "co umis", "co dokazes", "napoveda", "tvoje schopnosti",
               "was kannst du", "hilfe", "deine fahigkeiten",
               "deine faehigkeiten", "que puedes hacer", "ayuda",
               "tus habilidades", "que sabes hacer",
               "can you be smart right now", "can you be smart",
               "be smart", "are you smart", "si mudra", "bud mudra",
               "eres inteligente", "puedes ser inteligente",
               "que peux tu faire", "que peux-tu faire", "aide",
               "tes capacites", "que sais tu faire",
               "es tu intelligente", "peux tu etre intelligente",
               "cosa puoi fare", "aiuto", "le tue capacita",
               "cosa sai fare", "sei intelligente",
               "puoi essere intelligente",
               "co potrafisz", "co umiesz", "pomoc", "twoje zdolnosci",
               "czy jestes inteligentna", "badz inteligentna",
               "jestes inteligentna",
               "o que podes fazer", "ajuda", "as tuas capacidades",
               "o que sabes fazer", "es inteligente",
               "wat kun je", "wat kun je doen", "wat kan je",
               "wat kan je doen", "help", "jouw mogelijkheden",
               "ben je slim", "kun je slim zijn", "wees slim",
               "что ты умеешь", "что ты можешь", "что умеешь",
               "помоги", "помощь", "твои возможности",
               "ты умная", "будь умной", "ты умный",
               "що ти вмієш", "що ти можеш", "що вмієш",
               "допоможи", "допомога", "твої можливості",
               "ти розумна", "будь розумною", "ти розумний",
               "mit tudsz", "segitseg", "miben tudsz segiteni",
               "okos vagy", "legy okos",
               "ce stii sa faci", "ce poti face", "ajutor",
               "abilitatile tale", "esti desteapta", "fii desteapta",
               "какво можеш да правиш", "какво можеш", "помощ",
               "твоите възможности", "умна ли си", "бъди умна",
               "sta mozes da radis", "sta mozes", "sto mozes",
               "pls help me",
               "please help me", "help me", "pomoz mi", "prosim pomoz mi",
               "podes ser inteligente"}:
            if "smart" in lowered or "mudra" in lowered \
                    or "inteligente" in lowered \
                    or "intelligente" in lowered \
                    or "intelligente" in lowered \
                    or "inteligentna" in lowered \
                    or "slim" in lowered \
                    or "умн" in lowered or "розумн" in lowered \
                    or "inteligente" in lowered \
                    or "okos" in lowered or "desteapta" in lowered \
                    or "умна" in lowered:
                entities["topic"] = "smart"
            return Intent("capabilities", 0.9, entities, concepts, corrected, corrections)

        if re.fullmatch(r"[-+*/().\d\s%^]+", lowered) and \
                any(c.isdigit() for c in lowered) and \
                any(c in lowered for c in "+-*/^%"):
            entities["expression"] = lowered
            return Intent("math", 0.95, entities, concepts,
                          corrected, corrections)

        for name, pattern, confidence in _PATTERNS:
            match = pattern.search(lowered)
            if match:
                groups = [g.strip(" .!?¿¡") if g else g for g in match.groups()]
                entities["groups"] = groups
                if name in {"translate", "located"}:
                    entities.update({"subject": groups[0],
                                     "object": groups[1],
                                     "topic": groups[0]})
                elif name in {"teach_fact", "ask_is", "compare"}:
                    entities.update({"subject": groups[0], "object": groups[1]})
                elif name in {"how_many", "who_wrote", "opinion",
                              "help_request", "creative"}:
                    entities["topic"] = groups[0]
                elif name == "superlative":
                    entities.update({"quality": groups[0],
                                     "topic": groups[1]})
                elif name == "compare_size":
                    entities.update({"quality": groups[0],
                                     "subject": groups[1],
                                     "object": groups[2],
                                     "topic": groups[1]})
                elif name == "analogy":
                    entities.update({"a": groups[0], "b": groups[1],
                                     "c": groups[2]})
                elif name == "convert":
                    entities.update({"value": groups[0],
                                     "from_unit": groups[1],
                                     "to_unit": groups[2]})
                elif name in {"math", "equation"}:
                    if name == "math" and len(groups) == 2 and groups[1]:
                        entities["expression"] = f"{groups[0]} / 100 * {groups[1]}"
                    else:
                        entities["expression"] = groups[0]
                elif groups and groups[0]:
                    entities["topic"] = groups[0]
                return Intent(name, confidence, entities, concepts, corrected, corrections)

        # Contextual follow-ups: short messages that only make sense with
        # the previous topic.
        last_topic = context.get("last_topic")
        _special = {"a ty", "and you", "co mam robit",
                    "what should i do", "a potom", "and then",
                    "co dalej", "what next"}
        if (last_topic or context.get("last_intent")) and (
                lowered in _FOLLOWUPS or lowered in _special
                or len(words(lowered)) <= 3):
            # A follow-up naming a NEW entity ("a Nemecka?",
            # "and cats?") is about that entity, not the old topic:
            # repeating the previous answer verbatim was the bug.
            _markers = {"and", "a", "i", "e", "und", "а", "и", "і", "tak",
                        "also", "what", "about", "co", "o"}
            _new = [w for w in words(lowered)
                    if w not in _markers and w not in STOPWORDS]
            entities["previous_topic"] = last_topic or ""
            entities["previous_intent"] = context.get("last_intent", "")
            entities["followup_text"] = corrected
            if _new and " ".join(_new) != (last_topic or "") and \
                    lowered not in _FOLLOWUPS and \
                    lowered not in _special:
                entities["topic"] = " ".join(_new)
                entities["followup_new"] = True
                return Intent("followup", 0.85, entities, concepts,
                              corrected, corrections)
            if lowered.startswith(("and ", "a ", "а ", "и ", "і ")) \
                    or lowered.endswith("?") or lowered in _FOLLOWUPS \
                    or lowered in _special:
                entities["topic"] = last_topic or ""
                return Intent("followup", 0.8, entities, concepts,
                              corrected, corrections)

        if corrected.strip().endswith("?"):
            return Intent("question", 0.55, entities, concepts, corrected, corrections)
        return Intent("statement", 0.4, entities, concepts, corrected, corrections)
