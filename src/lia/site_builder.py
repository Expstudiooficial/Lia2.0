"""Plan and revise one offline web project per chat. No code is run or saved here."""

from __future__ import annotations
import ast
import re
from .deliberation import Answer
from .site_pages import build, COLORS
from .site_widgets import WIDGETS

SITE = r"(?:web\s*(?:site|page|app(?:lication)?)|site|home ?page|landing ?page|portfolio|html|web|webovu? stranku|stranku|webstranku|blog|page|ui|card|form|dashboard|game|hru|hra|timer|stopwatch|tracker|picker|converter|navbar|hero(?: section)?|gallery|resume|faq|quiz|flashcards|menu|pricing|fortnite(?: clone)?|battle ?royale|arena(?: game| shooter)?|2d shooter|shooter(?: game)?|snake(?: game)?|neon snake|minecraft(?: clone)?|voxel(?: craft| game| sandbox)?|terraria(?: clone)?|block (?:sandbox|game)|craft game|3d (?:game|shooter|engine|world|maze)|raycaster|fps game|gta(?: 6)?(?: clone)?|doom(?: clone)?|sidebar(?: navigation)?|navigation|kanban(?: board)?|board|player(?: ui)?|accordion|carousel|tabs|modal|todo app|notes app|music player|weather|profile|checkout|countdown|pricing table|contact form|login form|signup form|app)"
ACTIONS = r"(?:code|write|make|build|put together|design|develop|create|generate|give|show|gimme|implement|program|draft|craft|spin up|napis|urob|sprav|vytvor|nakoduj|naprogramuj)"
SECTIONS = {
    "wordcount": r"(?:word|character) (?:counter|count)",
    "counter": r"(?:click |tap |button )?counter|increment(?: and decrement)?|count clicks",
    "todo": r"to[ -]?do(?: list)?|task (?:manager|list|tracker)",
    "timer": r"timer|pomodoro|countdown",
    "tip": r"(?:tip|gratuity) (?:calculator|splitter)|bill splitter|split (?:a |the )?bill",
    "calculator": r"(?:basic |simple )?calculator",
    "notes": r"notes?(?: app| editor)?|notepad",
    "temperature": r"temperature converter|celsius to fahrenheit|fahrenheit to celsius",
    "clock": r"(?:digital |live )?clock",
    "guess": r"number guessing game|guess (?:the |a )?number(?: game)?",
    "arena": r"fortnite|battle ?royale|arena (?:game|shooter)|2d shooter|shooter game|survival arena",
    "snake": r"snake(?: game)?|neon snake",
    "raycaster": r"3d (?:game|shooter|engine|world|maze)|raycaster|fps game|gta(?: 6)?(?: clone)?|doom(?: clone)?",
    "voxel": r"minecraft|voxel|terraria|block (?:sandbox|game)|craft game",
    "kanban": r"kanban(?: board)?|task board|scrum board",
    "testimonials": r"testimonials?|reviews?",
    "center": r"center(?:ed)?(?: the layout| layout)?",
    "contact": r"contact(?: section| info)?|get in touch|kontakt",
    "about": r"about(?: us| me| section)?|o nas",
    "menu": r"(?:price |food )?menu",
    "faq": r"faqs?|frequently asked questions",
    "pricing": r"prices?|pricing|plans|cennik",
    "gallery": r"(?:image |photo )?gallery|gallery|galeria|galeriu",
    "theme": r"(?:dark mode |theme |dark |light |dark light )(?:switch(?:er)?|toggle|button)|switch themes|toggle (?:dark mode|themes?)",
    "cart": r"(?:shopping )?cart|add to cart|basket",
    "footer": r"footer",
    "responsive": r"responsive(?: for mobile)?|mobile[- ]friendly",
    "button": r"(?:another |extra |cta |action )?button",
    "icons": r"icons?",
    "font": r"(?:bigger|larger|smaller|modern|clean|bold)?\s*font(?:\s+bigger|\s+larger|\s+smaller)?|text size",
    "shadow": r"shadows?|elevation",
    "rounded": r"rounded(?: corners)?|border[- ]radius",
    "search": r"search(?: bar| box| input)?",
    "sidebar": r"sidebar|side nav(?:igation)?",
    "cards": r"cards?|grid",
    "hero": r"hero(?: banner| section)?",
    "modal": r"modal|popup|dialog",
    "animation": r"animations?|transitions?",
    "badge": r"badges?|tags?",
    "stats": r"stats|metrics|charts?",
}
KINDS = {
    "pizza": r"pizza|pizzeria",
    "coffee": r"coffee|coffeehouse|cafe|kaviaren",
    "bakery": r"baker(?:y|ies)?|pastries|bread|pekaren",
    "flowers": r"florists?|flower(?:s| shop)?|bouquet",
    "bike": r"bikes?|bicycles?|cycling",
    "music": r"music(?:ian|al)?|records?|singer|band|festival|concert|dj|album|rapper",
    "games": r"gam(?:e|ing|er)s?|arcade|esports?",
    "architecture": r"architect(?:s|ure|ural)?|interior design",
    "fitness": r"fitness|gyms?|yoga|workouts?|training",
    "photography": r"photograph(?:y|er|s)?|photos?|photo studio",
    "travel": r"travel(?:ler|er)?|tourism|tourist|trip",
    "books": r"books?(?: ?shop|store)?|library",
    "restaurant": r"restaurant|diner|food(?: truck)?|bistro|bar",
    "shop": r"shop|store|e-?commerce|storefront",
    "blog": r"blog|journal",
    "portfolio": r"portfolio|developer|personal|about me|designer|freelanc(?:er|e)",
}
UNSUPPORTED = {
    "login or accounts": r"log ?in|sign ?in|sign ?up|authentication|oauth|accounts?|passwords?",
    "payments": r"(?:credit card|stripe|payments?|checkout|paypal)",
    "storing data": r"database|persistent storage|save to (?:the )?server|back[ -]?end|sqlite|postgres",
    "live services": r"real[ -]?time|live chat|websocket|chat ?bot|weather (?:app|forecast)|api integration|streaming|upload",
    "a form that sends messages": r"contact form|send emails?|email form|newsletter|booking form",
    "external images": r"stock photos?|real (?:pictures|photos)|from unsplash",
}
TITLE = re.compile(
    r"""(?:\b(?:called|named|titled|with (?:the )?(?:name|title)|rename (?:it|the site) to|názov|nazov)\s*[:=]?\s*|\b(?:call|name|title|rename) it )(?:"([^"\n]{1,96})"|[“‘]([^”’\n]{1,96})[”’]|'([^'\n]{1,96})'|([\w& .'+-]{1,80}?)(?=\s+(?:in|and|using|with|for|that|please|pls|to|but|as|on|where|w/|v)\b|[,;?!]|\.(?:\s|$)|$))""",
    re.I,
)
COLOR = r"\b(?:" + "|".join(COLORS) + r")\b|#[a-f0-9]{6}\b"
REMOVAL = r"(?:remove|exclude|delete|drop|skip|hide|omit|don't (?:add|include|use)|do not (?:add|include|use)|without|no|not)(?: (?:the|any|an?|more|a|my|extra|using|with|in|a working|a simple)){0,3} $"


def wanted(q, pattern):
    """Last explicit instruction wins. Negation is local to the feature."""
    matches = list(re.finditer(r"\b(?:" + pattern + r")\b", q))
    if not matches:
        return None
    return not re.search(REMOVAL, q[: matches[-1].start()])


def subject(text):
    if not (
        m := re.search(
            r"\b(?:for|about|pre) (?:a |an |the |our |my |moju |moj )?([\w'. -]{1,65}?)(?= (?:with|including|in|using|and add|called|named|titled|please|pls|just|that|as|but|on|v|w/|w)\b|[,.;!?]|$)",
            text,
        )
    ):
        return ""
    return (
        m[1].strip(" .")
        if m[1] not in ("me", "us", "you", "free", "it", "myself", "everyone")
        else ""
    )


def feature_set(q, old):
    keys = list(old)
    for key, pattern in SECTIONS.items():
        enabled = wanted(q, pattern)
        if enabled is None:
            continue
        if key == "counter" and "wordcount" in keys and "click counter" not in q:
            continue
        if key == "calculator" and "tip" in keys and "basic calculator" not in q:
            continue
        if key == "about" and re.search(
            r"\b(?:site|page|website|portfolio) about (?!me|us)", q
        ):
            continue
        if enabled and key not in keys:
            keys.append(key)
        if not enabled and key in keys:
            keys.remove(key)
    return keys


def platform(q, old):
    kinds = []
    for name, p in [
        ("Python", r"python(?:e)?|py"),
        ("HTML", r"(?:plain |pure |static |just )?html5?|static site|frontend only"),
        ("Flask", r"flask"),
        ("Node", r"node(?:\.js|js)?"),
    ]:
        result = wanted(q, p)
        if result:
            kinds.append(name)
        elif result is False and name == old:
            old = "HTML"
    for server in ("Flask", "Node", "Python"):
        if server in kinds:
            return server
    return "HTML" if "HTML" in kinds else old


def instructions(brief):
    tech = brief["platform"]
    if tech == "HTML":
        return "Save as `index.html` and open it in a browser. The styles and artwork are included."
    port = brief.get("port", 8000)
    if tech == "Node":
        cmd = "Save as `server.cjs` and run `node server.cjs`."
    else:
        dep = (
            " Run `python -m pip install flask` first."
            if tech == "Flask"
            else " It uses the Python standard library."
        )
        cmd = f"Save as `app.py`.{dep} Run `python app.py`."
    return cmd + f" Open `http://127.0.0.1:{port}/` on this computer. Stop with Ctrl+C."


def render(brief, state, turn, short=False, notes=()):
    lang, file, src = build(brief)
    if lang == "python":
        ast.parse(src)
        turn.event("verify", "Parsed the generated Python server without starting it")
    state["site"] = brief
    features = ", ".join(brief["features"]) or "intro"
    evidence = (
        f"{brief['platform']} · {brief['kind']} · {file}",
        f"Sections · {features}",
    )
    turn.event("build", evidence[0])
    block = f"```{lang}\n{src}\n```"
    intro = instructions(brief)
    if brief["kind"] != "tool":
        intro += " Edit the example copy and contact details before publishing."
    if turn.language == "sk":
        intro = (
            "Ulož kód ako "
            + file
            + ". "
            + ("Otvor ho v prehliadači." if lang == "html" else instructions(brief))
        )
    if notes:
        intro += "\n\n" + " ".join(notes)
    text = block if short and not notes else intro + "\n\n" + block
    return Answer(
        text,
        "how_to_code",
        0.76 if notes else 0.94,
        evidence,
        block if not notes else text,
    )


def site_request(raw, text, prior, state, turn, *, in_code=False):
    """Select features on normalized text but preserve literal display strings."""
    saved = prior.get("site")
    m = TITLE.search(raw)
    name = next(filter(None, m.groups())).strip() if m else None
    q = TITLE.sub(" ", text)
    header = re.search(
        r"""\b(?:headline|heading|h1|hero text)(?:\s+(?:to|saying|is))?[: ]+["“]([^"”\n]{1,96})["”]""",
        raw,
        re.I,
    )
    q = re.sub(r'["“][^"”]*["”]', " ", q)
    q = " ".join(q.strip(" ,.!?").split())
    if not q and not name:
        return
    if saved and re.fullmatch(
        r"(?:how (?:do i|can i|to) |where (?:do i|can i) )?(?:run|launch|start|preview|open|use|test|save)(?: (?:it|that|this|the (?:site|website|code|app)))?(?: locally)?",
        q,
    ):
        state["site"] = saved
        return Answer(instructions(saved), "how_to_code", 0.96)
    if saved and re.fullmatch(
        r"(?:explain|walk me through|how does) (?:it|this|that|the code|the site|the website)(?: work)?",
        q,
    ):
        state["site"] = saved
        server = saved["platform"] != "HTML"
        msg = (
            "The server listens on the loopback address and returns one page. Your other files stay outside the server. "
            if server
            else "The browser reads one local file. "
        )
        msg += "HTML gives it structure and the CSS at the top controls layout and colors. Change the --accent variable to restyle it."
        if set(saved["features"]) & (set(WIDGETS) | {"theme", "cart"}):
            msg += " The script at the bottom connects the on-page controls. Its state resets when you refresh."
        return Answer(msg, "explanation", 0.96)
    if saved and re.fullmatch(
        r"(?:(?:show|send|give|paste)(?: me)? )?(?:just |only |the |that |full |source |all )*(?:code|source|snippet|again)(?: again| please| only)?",
        q,
    ):
        return render(saved, state, turn, True)
    if re.search(
        r"\b(?:sql|sqlite|postgres|mysql)\b", q
    ) and not re.search(r"\b(?:html|web ?site|web ?page|landing page)\b", q):
        return
    if re.search(r"\b(?:markdown to html)\b", q) and re.search(r"\b(?:python|py)\b", q):
        return
    if re.search(
        r"\b(?:don't (?:build|make|write|code)|do not (?:build|make|write|code)|no code|without (?:writing )?code|just explain|no coding|not asking you to)\b",
        q,
    ):
        return
    if re.match(
        r"^(?:why |how (?:does|do|is)|what |where |who |explain |tell me about|is |are |debug |review |fix |compare |should |when |define |translate )",
        q,
    ):
        return
    web = bool(
        re.search(r"\b" + SITE + r"\b", q)
        or re.search(
            r"\b(?:python|flask|javascript|css|node(?:\.js)?|php) (?:web )?page\b", q
        )
    )
    action = bool(
        re.search(
            r"^(?:(?:we |i |i'd |i would |im |i'm |gonna |lets |let's |wanna |want to |need to |want |need |like to |like |help me |to |you |a |an |some |could |can |(?:can|could|would) (?:you|we|u|ya) |give me |please |pls |plz |bro |yo |hey |hi |me |now |just |quick |quickly |fast |also |then |actually |ok |really |would like |love to |zvladnes |chcem |mi ){0,12})"
            + ACTIONS
            + r"\b",
            q,
        )
    )
    demand = bool(
        re.match(r"^(?:i |we )?(?:need|want|would like|i'd like|chcem|potrebujem)\b", q)
    )
    widget = any(k in WIDGETS for k in feature_set(q, ()))
    explicit = bool(
        re.search(
            r"\b(?:javascript|js|html|web|in (?:the )?browser|browser based|css)\b", q
        )
    )
    terse = bool(
        re.fullmatch(
            r"(?:a |an |my |one |simple |basic |responsive |static |cool |new |nice |dark |html |python |portfolio |business |awesome |js |personal |modern |clean |please |some |the |animated |mobile-friendly |interactive |minimal |neon |glass |gradient |todo |notes |weather |music |product |contact |login |signup |faq |pricing |profile ){0,8}"
            + SITE
            + r"(?: (?:in|with|for|using|about) .+)?",
            q,
        )
    )
    if re.search(
        r"\b(?:scrap(?:e|er|ing)|crawl(?:er|ing)?|parse|extract|download|open a website|fetch|test a website|url|requests|selenium|beautifulsoup|screenshot|file named|html tags?|but i need help|i need help)\b",
        q,
    ):
        return
    if not web and re.search(
        r"\b(?:a function|algorithm|list of|array|sorting|sort|convert|conversion|unit tests?)\b",
        q,
    ):
        return
    updates = saved and (
        name
        or header
        or re.match(
            r"^(?:actually |and |now |can you |also |then |ok |please |instead |just |no[, ]+){0,4}(?:add|change|swap|redo|turn|convert|port|rename|remove|delete|put|keep|include|edit|customi[sz]e|upgrade|replace|drop|without|use|try|switch|make|give it|rebuild|show|put|in|with|python|html|flask|node|dark|light|theme|accent|pink|blue|red|green|black|white|more|no|new|do (?:it|that))\b",
            q,
        )
    )
    modify = updates and (
        name
        or header
        or re.search(
            r"\b(?:port|background|accent|theme|dark|light|brighter|darker|use html|html|python|flask|node|website|page|site|editorial|serif|font|heading|color|colour|title|text|layout)\b|"
            + COLOR,
            q,
        )
        or any(
            wanted(q, w) is not None
            for w in (*SECTIONS.values(), *UNSUPPORTED.values())
        )
    )
    if not (
        web
        and (action or demand or terse)
        or widget
        and (action or demand)
        and explicit
        or modify
    ):
        if not (
            (in_code or prior.get("choose_code"))
            and web
            and len(q.split()) <= 14
            and not re.search(
                r"\b(?:my site is|i use|i like|my website is|issue|error|broken|problem|learning|learn|idea|ideas|plan|difference|vs)\b",
                q,
            )
        ):
            return
    if re.search(
        r"\b(?:suggestions?|ideas?|brainstorm|plan for|roadmap|tutorial|outline for|guide to|how to)\b",
        q,
    ):
        return
    other = re.search(
        r"\b(?:django|next\.?js|react(?:js)?|vue(?:\.?js)?|angular|rails|laravel|php|ruby|rust|java|svelte|wordpress|fastapi|typescript|tailwind)\b",
        q,
    )
    if other and not re.search(REMOVAL, q[: other.start()]):
        return Answer(
            f"I can't generate a tested {other[0]} project here. I can make the page in HTML/CSS and JavaScript, or serve it with Python, Flask or Node. Which would you like?",
            "clarify",
            0.35,
        )
    if re.search(
        r"\b(?:make|create|start|build) (?:me )?(?:an? )?(?:new|different|another)\b", q
    ):
        saved = None
    wants_game_widget = bool(
        re.search(r"\b(?:game|hru|hra|fortnite|battle ?royale|arena|shooter|snake|minecraft|voxel|terraria|raycaster|gta|doom|3d)\b", q)
        and not re.search(r"\b(?:game studio|gaming (?:web)?site|game store|website for|site for)\b", q)
        and (action or demand)
    )
    wants_plain_site = bool(
        re.search(r"\b(?:website|web site|site|landing page|homepage|portfolio|blog)\b", q)
        and not re.search(r"\b(?:arena|shooter|fortnite|battle ?royale|snake|minecraft|voxel|terraria|raycaster|gta|doom|game|hru|hra)\b", q)
    )
    if saved and not re.match(r"^(?:add|change|swap|remove|delete|drop|without|make it|turn it|put|keep|edit)\b", q):
        saved_feats = set(saved.get("features", ()))
        if (saved_feats & {"arena", "snake", "voxel", "raycaster"}) and wants_plain_site:
            saved = None
        elif wants_game_widget and not (saved_feats & set(feature_set(q, ()))):
            saved = None
    topic = subject(q)
    if (
        topic
        and topic not in ("it", "that")
        and not modify
        and not re.search(r"\b(?:same|current|existing)\b", q)
    ):
        saved = None
    brief = dict(
        saved or {"features": [], "kind": "studio", "platform": "HTML", "dark": False}
    )
    if name:
        brief["name"] = name
    if header:
        brief["headline"] = header[1]
    if topic:
        brief["subject"] = topic
    if email := re.search(r"[\w.+-]{1,60}@[\w.-]{1,80}\.[A-Za-z]{2,20}\b", raw):
        brief["email"] = email[0]
    brief["platform"] = platform(q, brief["platform"])
    if port := re.search(r"\bport (?:to )?(\d+)\b", q):
        if len(port[1]) > 5 or not 1024 <= int(port[1]) <= 65535:
            return Answer("Choose a local port from 1024 to 65535.", "clarify", 0.3)
        brief["port"] = int(port[1])
    kinds = [k for k, p in KINDS.items() if re.search(r"\b(?:" + p + r")\b", q)]
    kind = kinds[0] if kinds else None
    if wants_game_widget and not re.search(r"\b(?:website|homepage|landing page|site)\b", q):
        brief["kind"] = "tool"
        brief["dark"] = True
    elif kind and (not saved or web or topic):
        brief["kind"] = kind
        if kind in {"music", "games"} and not saved:
            brief["dark"] = True
    elif (
        widget
        and not saved
        and not topic
        and not re.search(r"\b(?:website|homepage|landing page|site)\b", q)
    ):
        brief["kind"] = "tool"
    if re.search(r"\b(?:dark(?:er)?|night mode|black background|tmav\w*)\b", q):
        brief["dark"] = not bool(
            re.search(r"\b(?:no|not|remove|without) (?:a )?dark\b", q)
        )
    if re.search(r"\b(?:light(?:er)?(?: mode| theme)?|white background|svetl\w*)\b", q):
        brief["dark"] = False
    if re.search(r"\b(?:editorial|serif)\b", q):
        brief["editorial"] = True
    if colors := re.findall(COLOR, q):
        brief["accent"] = colors[-1]
    if (
        not saved
        and brief["kind"] != "tool"
        and not re.search(
            r"\b(?:minimal|basic|plain|bare|static|no js|no javascript|without javascript|html only|simple)\b",
            q,
        )
    ):
        brief["features"] = ["contact", "theme"]
    keys = feature_set(q, brief["features"])
    if wants_game_widget and not (set(keys) & {"arena", "snake", "raycaster", "voxel"}):
        keys.append("snake")
    if brief["kind"] == "tool" and not any(k in WIDGETS for k in keys):
        return Answer(
            "Which tool should replace it? I can add a timer, a calculator or a task list.",
            "clarify",
            0.4,
        )
    if re.search(
        r"\b(?:no (?:js|javascript)|without (?:using )?(?:js|javascript)|html only|static only)\b",
        q,
    ):
        keys = [k for k in keys if k not in WIDGETS and k not in ("theme", "cart")]
        if brief["kind"] == "tool":
            return Answer(
                "This control needs JavaScript to work in a standalone page. Can I include it?",
                "clarify",
                0.4,
            )
    brief["features"] = keys
    notes = []
    if "arena" in keys:
        notes.append(
            "Playable 2D HTML5 Canvas Battle Royale prototype (local single-player with AI bots, shrinking storm, and loot crates — not a 3D multiplayer engine)."
        )
    if "raycaster" in keys:
        notes.append(
            "Playable offline retro 3D HTML5 Canvas Raycaster prototype (pure local JS math — not an AAA Unreal/GTA 3D engine)."
        )
    if "voxel" in keys:
        notes.append(
            "Playable offline 2D HTML5 Canvas voxel/block sandbox prototype (mine, place, hotbar 1-5, day/night, localStorage save — not a 3D Java/Bedrock Minecraft engine)."
        )
    missing = [name for name, words in UNSUPPORTED.items() if wanted(q, words)]
    if missing:
        notes.append(
            "This is a local prototype. It doesn't implement "
            + ", ".join(missing)
            + "."
        )
    if (
        modify
        and saved
        and saved == brief
        and not notes
        and not web
        and not re.search(r"\b(?:html|python|flask|node|again)\b", q)
    ):
        notes.append("That didn't change the page. I kept the last revision.")
    return render(brief, state, turn, notes=notes)
