"""Render structured site briefs as standalone pages, optionally with a local server."""

from __future__ import annotations

from html import escape
import json
import re
from .site_art import illustration
from .site_widgets import WIDGETS, render_widget

# Name, mark, accent, lead, introduction, collection, three entries.
COLLECTIONS = {
    "studio": (
        "Forma",
        "orbit",
        "green",
        "Make good things move.",
        "A small independent design studio shaping identities, digital spaces and objects in motion.",
        "Selected work",
        ("Orbit / Identity", "Field Notes / Editorial", "Radio Club / Motion"),
    ),
    "photography": (
        "Still Studio",
        "camera",
        "orange",
        "Light, held still.",
        "Photography in natural light. Portraits, quiet landscapes and the moments in between.",
        "Portfolio",
        (
            "On the ridge / Landscapes",
            "After hours / Portraits",
            "Passing through / Street",
        ),
    ),
    "portfolio": (
        "Alex Rivera",
        "orbit",
        "purple",
        "I build for the web.",
        "Designer and developer working where typography, code and everyday tools meet.",
        "Projects",
        ("Atlas / City guide", "Signal / Music player", "Paper / Notes app"),
    ),
    "bakery": (
        "Early Bird",
        "bread",
        "orange",
        "Warm from the oven.",
        "Small batches of slow-fermented bread, golden pastries and cakes to take home.",
        "Today's menu",
        ("Country sourdough / $7", "Cardamom bun / $4", "Lemon loaf / $6"),
    ),
    "coffee": (
        "Daybreak",
        "cup",
        "teal",
        "Good mornings start here.",
        "Single-origin coffee, slow afternoons and a seat by the window. Come in for a fresh roast.",
        "Coffee menu",
        ("House espresso / $3", "Oat latte / $5", "Cold brew / $5"),
    ),
    "pizza": (
        "Pomodoro",
        "pizza",
        "red",
        "One more slice.",
        "Hand-stretched pizza with a blistered crust. Our dough rests for two days before it meets the fire.",
        "Pizza menu",
        ("Margherita / $13", "Mushroom & sage / $16", "Spicy pepperoni / $17"),
    ),
    "music": (
        "Afterglow",
        "record",
        "pink",
        "Turn up the night.",
        "New music, live sets and a meeting place for curious ears. Find your next favorite artist.",
        "Live lineup",
        ("18:00 / Glass Garden", "20:00 / Northbound", "22:00 / Electric Bay"),
    ),
    "games": (
        "New Level",
        "play",
        "blue",
        "Ready to play?",
        "An independent game studio making colorful worlds for solo explorers and friends on the couch.",
        "Our games",
        ("Side Quest / Adventure", "Arc Light / Arcade", "Paper Town / Puzzle"),
    ),
    "bike": (
        "Wheelhouse",
        "bike",
        "gold",
        "Back on two wheels.",
        "Bike repair and careful tune-ups for daily commuters and weekend riders.",
        "Workshop",
        ("Flat repair / $18", "Brake service / $32", "Full tune-up / $95"),
    ),
    "flowers": (
        "Wild Stem",
        "flower",
        "pink",
        "Flowers in season.",
        "Fresh stems and hand-tied bouquets, composed one bunch at a time.",
        "Bouquets",
        ("Wild meadow / $36", "Morning roses / $44", "Seasonal mix / $28"),
    ),
    "books": (
        "Margin",
        "book",
        "blue",
        "Find your next chapter.",
        "A neighborhood book shop with independent fiction, essays and illustrated books.",
        "Staff picks",
        (
            "The Odyssey / Homer",
            "Persuasion / Jane Austen",
            "The Time Machine / H. G. Wells",
        ),
    ),
    "architecture": (
        "Plane",
        "arch",
        "gold",
        "Spaces to live in.",
        "An architecture and interiors practice with a focus on daylight, proportion and honest materials.",
        "Buildings",
        (
            "Courtyard house / Residential",
            "Brick hall / Community",
            "West wing / Restoration",
        ),
    ),
    "fitness": (
        "Momentum",
        "orbit",
        "green",
        "Move at your pace.",
        "Strength training, small-group fitness classes and room to recover between sessions.",
        "Class schedule",
        ("07:00 / Strength", "12:00 / Mobility", "18:00 / Conditioning"),
    ),
    "travel": (
        "Wayfinder",
        "travel",
        "teal",
        "Take the long way.",
        "A travel journal about slow journeys, local kitchens and trails worth waking up early for.",
        "Field notes",
        ("Madeira / Ridge walks", "Kyoto / Back streets", "Porto / River paths"),
    ),
    "restaurant": (
        "Olive",
        "flower",
        "red",
        "Dinner is served.",
        "A neighborhood restaurant with seasonal dishes, fresh pasta and a table for friends.",
        "Menu",
        ("Roasted squash / $11", "Wild mushroom pasta / $21", "Panna cotta / $9"),
    ),
    "shop": (
        "Objects",
        "arch",
        "blue",
        "Everyday essentials.",
        "A small shop for useful things with beautiful details. Explore the latest collection.",
        "Shop",
        ("Canvas tote / $28", "Stoneware mug / $18", "Pocket notebook / $9"),
    ),
    "blog": (
        "Looseleaf",
        "book",
        "gold",
        "Notes from the week.",
        "A personal blog about things I notice, projects I'm making and what I'm learning along the way.",
        "Latest posts",
        ("A slower morning / Journal", "Making time / Process", "On the shelf / Books"),
    ),
    "tool": (
        "Pocket Tools",
        "orbit",
        "blue",
        "Small tools, big help.",
        "A simple collection of browser tools. Everything here runs on your device.",
        "Tools",
        (),
    ),
}

COLORS = dict(
    red="#ef493d",
    pink="#ef56a9",
    teal="#1bbab0",
    blue="#397cf6",
    purple="#9954ed",
    orange="#ff822d",
    green="#52cf71",
    gold="#eab82f",
    yellow="#f5da48",
    violet="#8957ef",
    cyan="#00d8ea",
    turquoise="#22cec3",
    indigo="#6456ed",
    lime="#bde943",
    coral="#ff7259",
    brown="#ae7149",
    navy="#203879",
    mint="#71e4b7",
    lavender="#b4a0f8",
    black="#1f2021",
    white="#ffffff",
    gray="#879298",
    grey="#879298",
    magenta="#df48c3",
)

CSS = """* { box-sizing:border-box }
html { scroll-behavior:smooth; scroll-padding-top:2rem }
body {
  margin:0; color:var(--ink); background:var(--paper);
  font:17px/1.5 system-ui,sans-serif; overflow-wrap:anywhere;
}
:root { --ink:#191a1c; --paper:#f9f8f2; color-scheme:light }
:root.dark { --ink:#f6f5ee; --paper:#151517; color-scheme:dark }
header, main, footer { width:min(1220px,90%); margin:auto }
header, nav, footer, .bar, li { display:flex; align-items:center; gap:1rem; flex-wrap:wrap }
header, footer, li { justify-content:space-between; padding:22px 0 }
nav { font-size:.94rem; gap:clamp(12px,2.7vw,42px) }
a { color:inherit; text-decoration:none }
a:hover { text-decoration:underline; text-underline-offset:.25em }
.logo { display:flex; align-items:center; font-size:1.35rem; letter-spacing:-.05em; font-weight:800; gap:10px }
.logo::before { content:""; width:21px; height:21px; background:var(--accent); border-radius:50% 50% 3px }
section, footer { border-top:1px solid color-mix(in srgb, var(--ink) 28%, transparent) }
section { padding:clamp(34px,5vw,76px) 0 }
.hero { display:grid; grid-template-columns:1fr .95fr; align-items:center; gap:6%; padding:clamp(36px,5vw,84px) 0 }
.hero>div { min-width:0 }
.eyebrow { text-transform:uppercase; font:600 .76rem ui-monospace,monospace; letter-spacing:.12em }
h1,h2,h3,p { margin:0 }
h1,h2 { text-wrap:balance; line-height:.97; letter-spacing:-.065em; font-weight:680 }
h1 { font-size:clamp(3.2rem,6.6vw,6.5rem); margin:24px 0 }
h2 { font-size:clamp(2rem,3.8vw,4rem); margin-bottom:28px }
h3 { line-height:1.18; letter-spacing:-.035em; font-size:1.4rem }
p { max-width:50ch; line-height:1.58 }
.hero p { font-size:clamp(1rem,1.42vw,1.3rem); max-width:40ch }
.art { overflow:hidden; background:var(--accent); border-radius:26px }
.art svg { display:block; width:100%; height:auto }
button, .action, input, select, textarea { font:inherit; padding:.75rem 1.15rem; border-radius:13px; max-width:100% }
button,.action { color:var(--paper); background:var(--ink); border:0; font-weight:620; cursor:pointer }
button:hover,.action:hover { transform:translateY(-2px); text-decoration:none }
.action { display:inline-block; margin-top:30px; border-radius:100px; padding:15px 25px }
:focus-visible { outline:3px solid var(--ink); outline-offset:4px }
label { display:grid; gap:6px; min-width:0 }
li label { display:block }
input,select,textarea { color:inherit; background:transparent; border:1px solid currentColor; min-width:0 }
textarea { width:100%; margin-bottom:14px }
.bar { align-items:end }
output { display:block; font-size:1.5rem; padding:.45rem 0 }
summary { cursor:pointer; padding:10px 0; font-weight:650 }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr)); gap:20px }
article,details { border-bottom:1px solid color-mix(in srgb, var(--ink) 24%, transparent); padding:12px 0 24px }
article .art { margin-bottom:16px; border-radius:16px }
article:nth-child(2) .art { background:color-mix(in srgb,var(--accent),var(--paper) 48%) }
article:nth-child(3) .art { background:color-mix(in srgb,var(--accent),var(--ink) 35%) }
article span { display:block; margin-bottom:8px; font-size:.85rem }
article button { margin-top:18px }
ul { padding-left:0 }
.filter { width:min(360px,100%); margin-bottom:20px }
.status { display:inline-block; font-size:.95rem; margin-left:10px; opacity:.85 }
.arena { display:grid; gap:12px }
.arena canvas { width:100%; height:auto; border-radius:16px; border:1px solid color-mix(in srgb,var(--ink) 28%,transparent); background:#2b4a36; cursor:crosshair }
.hud { display:flex; align-items:center; gap:12px; flex-wrap:wrap; font:600 .9rem ui-monospace,monospace }
.kanban { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr)); gap:16px; margin-top:20px }
.col { border:1px solid color-mix(in srgb,var(--ink) 24%,transparent); border-radius:16px; padding:14px }
dialog { max-width:min(480px,92vw); width:100%; border:1px solid color-mix(in srgb,var(--ink) 28%,transparent); border-radius:20px; padding:26px; background:var(--paper); color:var(--ink) }
dialog::backdrop { background:rgba(0,0,0,.55) }
dialog button { margin-top:20px }
@media (max-width:740px) {
  header { gap:16px; padding:18px 0 }
  .hero { display:flex; flex-direction:column; gap:32px; align-items:stretch }
  h1 { font-size:clamp(2.85rem,12vw,4.6rem) }
  nav { gap:14px; font-size:.88rem }
  .bar label { flex-grow:1 }
}
@media (prefers-reduced-motion:reduce) {
  html { scroll-behavior:auto }
  button:hover,.action:hover { transform:none }
}"""


_ALWAYS_KEEP_TAGS = {
    "html",
    "body",
    "header",
    "main",
    "footer",
    "nav",
    "a",
    "section",
}
_ALWAYS_KEEP_SELS = {":root", ":root.dark", "*", ":focus-visible"}
_TAG_RE = re.compile(r"<([a-zA-Z][a-zA-Z0-9-]*)\b")
_CLASS_ATTR_RE = re.compile(r'\bclass\s*=\s*"([^"]*)"')
_ID_ATTR_RE = re.compile(r'\bid\s*=\s*"([^"]*)"')
_JS_TAG_RE = re.compile(r"""createElement\(\s*["']([a-zA-Z][a-zA-Z0-9-]*)["']\s*\)""")
_JS_CLASS_RE = re.compile(
    r"""(?:className\s*=\s*["']([^"']+)["']|classList\.(?:add|toggle|remove|contains)\(\s*["']([^"']+)["'])"""
)
_JS_QUERY_RE = re.compile(r"""querySelector(?:All)?\(\s*["']([^"']+)["']\s*\)""")


def _collect_usage(html_body: str, script_text: str = ""):
    tags = {m.lower() for m in _TAG_RE.findall(html_body)}
    classes = set()
    for val in _CLASS_ATTR_RE.findall(html_body):
        classes.update(tok for tok in val.split() if tok)
    ids = set(_ID_ATTR_RE.findall(html_body))
    if script_text:
        tags.update(m.lower() for m in _JS_TAG_RE.findall(script_text))
        for a, b in _JS_CLASS_RE.findall(script_text):
            if a:
                classes.update(tok for tok in a.split() if tok)
            if b:
                classes.add(b)
        for sel in _JS_QUERY_RE.findall(script_text):
            classes.update(re.findall(r"\.([a-zA-Z_-][a-zA-Z0-9_-]*)", sel))
            ids.update(re.findall(r"#([a-zA-Z_-][a-zA-Z0-9_-]*)", sel))
    tags.update(_ALWAYS_KEEP_TAGS)
    return tags, classes, ids


def _selector_used(selector: str, tags, classes, ids) -> bool:
    sel = selector.strip()
    if not sel:
        return False
    if sel in _ALWAYS_KEEP_SELS:
        return True
    # Strip attribute selectors and pseudo-elements/classes for token inspection.
    cleaned = re.sub(r"\[[^\]]*\]", "", sel)
    cleaned = re.sub(r"::?[a-zA-Z-]+(?:\([^)]*\))?", "", cleaned)
    for cls in re.findall(r"\.([a-zA-Z_-][a-zA-Z0-9_-]*)", cleaned):
        if cls not in classes:
            return False
    for id_name in re.findall(r"#([a-zA-Z_-][a-zA-Z0-9_-]*)", cleaned):
        if id_name not in ids:
            return False
    no_cls_id = re.sub(r"[.#][a-zA-Z_-][a-zA-Z0-9_-]*", " ", cleaned)
    for tok in re.findall(r"[a-zA-Z][a-zA-Z0-9-]*", no_cls_id):
        if tok.lower() not in tags:
            return False
    return True


def _prune_block(block: str, tags, classes, ids) -> list[str]:
    kept = []
    i = 0
    n = len(block)
    while i < n:
        while i < n and block[i].isspace():
            i += 1
        if i >= n:
            break
        brace = block.find("{", i)
        if brace == -1:
            break
        header = block[i:brace].strip()
        depth = 1
        j = brace + 1
        while j < n and depth > 0:
            if block[j] == "{":
                depth += 1
            elif block[j] == "}":
                depth -= 1
            j += 1
        inner = block[brace + 1 : j - 1].strip()
        if header.startswith("@media"):
            nested = _prune_block(inner, tags, classes, ids)
            if nested:
                kept.append(f"{header} {{\n  " + "\n  ".join(nested) + "\n}")
        else:
            sels = [s.strip() for s in header.split(",") if s.strip()]
            live = [s for s in sels if _selector_used(s, tags, classes, ids)]
            if live:
                body = " ".join(inner.split())
                kept.append(f"{', '.join(live)} {{ {body} }}")
        i = j
    return kept


def prune_css(css_text: str, html_body: str, script_text: str = "") -> str:
    """Emit only CSS rules whose selectors actually exist in the rendered HTML/JS."""
    tags, classes, ids = _collect_usage(html_body, script_text)
    return "\n".join(_prune_block(css_text, tags, classes, ids))


def literal(text):
    # Prevent a literal name from breaking an HTML element, Markdown fence or Python source.
    return escape(text, quote=True).replace(chr(96), "&#96;").replace("\x00", "")


def page(brief):
    kind = brief["kind"]
    original, motif, default, heading, intro, collection, items = COLLECTIONS[kind]
    name = literal(brief.get("name") or original)
    subject = literal(brief.get("subject", ""))
    features = brief["features"]
    widgets = [key for key in features if key in WIDGETS]
    color = brief.get("accent") or default
    accent = COLORS.get(color, color)
    theme = "dark" if brief.get("dark") else "light"
    headline = literal(brief.get("headline") or heading)
    email = literal(brief.get("email") or "hello@example.com")
    if subject and kind == "studio":
        headline = (
            literal(brief.get("headline", "")) or subject[:1].upper() + subject[1:]
        )
        intro = f"Welcome to {name}. Explore our latest projects, meet the people involved and find out how to take part."
        collection = "Highlights"
        items = ("What's new", "Our story", "Upcoming events")
    tool = kind == "tool" and widgets
    if tool:
        name = literal(brief.get("name") or WIDGETS[widgets[0]][0])
        headline = name
    links = []
    scripts = []
    sections = []
    for widget in widgets:
        block, script = render_widget(widget)
        sections.append(block)
        scripts.append(script)
        links.append((widget, WIDGETS[widget][0]))
    interactive = ("theme" in features) or bool(widgets)
    if items:
        cards = []
        cart = "cart" in features
        for i, item in enumerate(items):
            title, _, detail = item.partition(" / ")
            add = f'<button data-add="{i}">Add to cart</button>' if cart else ""
            more = (
                f' <button type="button" data-detail="{i}" data-title="{literal(title)}" data-info="{literal(detail or collection)}">Details</button>'
                if interactive
                else ""
            )
            card = f"""<article>
          <span>0{i+1} &nbsp; {detail}</span>
          <h3>{title}</h3>{add}{more}
        </article>"""
            cards.append(card)
        label = "Menu" if "menu" in features else collection
        filter_box = (
            '\n      <input class="filter" type="search" placeholder="Filter items…" aria-label="Filter items">'
            if interactive and len(items) >= 3
            else ""
        )
        dialog_box = (
            '\n      <dialog id="detail"><h3 data-dtitle></h3><p data-dinfo></p><button type="button" data-dclose>Close</button></dialog>'
            if interactive
            else ""
        )
        sections.append(f"""    <section id="menu">
      <h2>{label}</h2>{filter_box}
      <div class="cards">
        {chr(10).join(cards)}
      </div>{dialog_box}
    </section>""")
        links.append(("menu", label))
        if interactive:
            scripts.append("""(() => {
  const menu = document.getElementById("menu");
  if (!menu) return;
  const input = menu.querySelector(".filter");
  if (input) {
    const cards = Array.from(menu.querySelectorAll("article"));
    input.oninput = () => {
      const q = input.value.trim().toLowerCase();
      for (const card of cards) {
        card.hidden = !!q && !card.textContent.toLowerCase().includes(q);
      }
    };
  }
  const dlg = document.getElementById("detail");
  if (dlg && typeof dlg.showModal === "function") {
    const t = dlg.querySelector("[data-dtitle]"), info = dlg.querySelector("[data-dinfo]");
    for (const btn of menu.querySelectorAll("[data-detail]")) {
      btn.onclick = () => {
        t.textContent = btn.dataset.title || "";
        info.textContent = btn.dataset.info || "";
        dlg.showModal();
      };
    }
    dlg.querySelector("[data-dclose]").onclick = () => dlg.close();
  }
})();""")
        if cart:
            sections.append("""    <section id="cart">
      <h2>Cart</h2><ul></ul>
      <output aria-live="polite">0 items</output>
      <p>Demo cart. No payments are taken.</p>
    </section>""")
            links.insert(0, ("cart", "Cart"))
            scripts.append("""(() => {
  const list = document.querySelector("#cart ul");
  const count = () => { document.querySelector("#cart output").value = list.children.length + " items"; };
  for (const add of document.querySelectorAll("[data-add]")) {
    add.onclick = () => {
      const row = document.createElement("li"), remove = document.createElement("button");
      remove.textContent = "Remove";
      remove.onclick = () => { row.remove(); count(); };
      row.append(add.parentElement.querySelector("h3").textContent, remove);
      list.append(row);
      count();
    };
  }
})();""")
    if "gallery" in features:
        arts = [
            illustration(m, name + str(i))
            for i, m in enumerate((motif, "orbit", "travel"))
        ]
        cards = "".join(
            f'<article><div class="art">{art}</div><h3>{label}</h3></article>'
            for art, label in zip(arts, ("01 / Subject", "02 / Form", "03 / Place"))
        )
        sections.append(f"""    <section id="gallery">
      <h2>Gallery</h2>
      <div class="cards">{cards}</div>
    </section>""")
        links.append(("gallery", "Gallery"))
    if "about" in features:
        sections.append(f"""    <section id="about">
      <h2>About {name}</h2>
      <p>{intro} We share new work here every month.</p>
    </section>""")
        links.append(("about", "About"))
    if "pricing" in features:
        sections.append("""    <section id="pricing">
      <h2>Pricing</h2>
      <div class="cards">
        <article><h3>Starter · $15</h3><p>One visit</p></article>
        <article><h3>Pass · $60</h3><p>Five visits</p></article>
        <article><h3>Studio · $100</h3><p>Ten visits</p></article>
      </div>
    </section>""")
        links.append(("pricing", "Pricing"))
    if "faq" in features:
        sections.append(f"""    <section id="faq">
      <h2>Frequently asked questions</h2>
      <details><summary>What is {name}?</summary><p>{intro}</p></details>
      <details><summary>How can I get in touch?</summary><p>Write to {email}.</p></details>
    </section>""")
        links.append(("faq", "FAQ"))
    if "contact" in features:
        copy_btn = (
            f' <button type="button" data-copy="{email}">Copy email</button>'
            '<output class="status" data-copy-status aria-live="polite"></output>'
            if interactive
            else ""
        )
        sections.append(f"""    <section id="contact">
      <h2>Get in touch</h2>
      <div class="bar"><a href="mailto:{email}">{email} ↗</a>{copy_btn}</div>
    </section>""")
        links.append(("contact", "Contact"))
        if interactive:
            scripts.append("""(() => {
  const btn = document.querySelector("[data-copy]"), st = document.querySelector("[data-copy-status]");
  if (!btn || !st) return;
  btn.onclick = async () => {
    const val = btn.dataset.copy || "";
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(val);
        st.value = "Copied!";
      } else {
        st.value = val;
      }
    } catch {
      st.value = val;
    }
  };
})();""")
    switch = ""
    if "theme" in features:
        switch = '<button id="theme" type="button" aria-label="Toggle dark mode">Theme ◐</button>'
        scripts.append("""const toggle = document.getElementById("theme");
function syncTheme() {
  toggle.setAttribute("aria-pressed", document.documentElement.classList.contains("dark"));
}
toggle.onclick = () => {
  document.documentElement.classList.toggle("dark");
  syncTheme();
};
syncTheme();""")
    nav = " ".join(f'<a href="#{key}">{label}</a>' for key, label in links[:4])
    if links:
        action = f'<a class="action" href="#{links[0][0]}">{links[0][1]} &nbsp; ↓</a>'
    else:
        action = ""
    if tool:
        hero = ""
        sections[0] = sections[0].replace("<h2>", "<h1>").replace("</h2>", "</h1>")
    else:
        art = illustration(motif, name + headline)
        hero = f"""    <section class="hero">
      <div>
        <span class="eyebrow">{subject or name}</span>
        <h1>{headline}</h1>
        <p>{intro}</p>
        {action}
      </div>
      <div class="art">{art}</div>
    </section>"""
    behavior = ("<script>\n" + "\n".join(scripts) + "\n</script>") if scripts else ""
    extra = ""
    if kind in {
        "books",
        "coffee",
        "flowers",
        "travel",
        "bakery",
        "restaurant",
        "photography",
    } or brief.get("editorial"):
        extra = "\nh1,h2 { font-family:Georgia,serif; font-weight:400; letter-spacing:-.055em }\n.hero .art { border-radius:50% 50% 8px 8px }"
    elif kind in {"music", "games", "fitness"}:
        extra = "\nh1,h2 { font-weight:900; text-transform:uppercase; line-height:.92 }\n.art { border-radius:4px }"
    if tool:
        extra += "\nmain { max-width:760px; min-height:65vh }\n.widget { border-top:6px solid var(--accent) }\nh1 { font-size:clamp(2.4rem,7vw,4.5rem) }"
    body_html = f"""<body id="top">
  <header>
    <a class="logo" href="#top">{name}</a>
    <nav aria-label="Main">{nav} {switch}</nav>
  </header>
  <main>
{hero}
{chr(10).join(sections)}
  </main>
  <footer><span>© {name}</span><a href="#top">Back to top ↑</a></footer>
{behavior}
</body>"""
    pruned = prune_css(CSS + extra, body_html, "\n".join(scripts))
    return f"""<!doctype html>
<html lang="en" class="{theme}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{name}</title>
  <style>
:root {{ --accent: {accent} }}
{pruned}
  </style>
</head>
{body_html}
</html>"""


def build(brief):
    """Return one file. Local servers expose exactly one page, never the working tree."""
    html = page(brief)
    language = brief["platform"]
    port = brief.get("port", 8000)
    if language == "HTML":
        return "html", "index.html", html
    if language == "Node":
        src = f"""const http = require("node:http");
const page = {json.dumps(html)};
http.createServer((req, res) => {{
  if (req.url.split("?")[0] !== "/" || !["GET", "HEAD"].includes(req.method)) {{
    res.writeHead(404);
    return res.end();
  }}
  res.writeHead(200, {{"Content-Type": "text/html; charset=utf-8"}});
  res.end(req.method === "HEAD" ? undefined : page);
}}).listen({port}, "127.0.0.1", () => console.log("http://127.0.0.1:{port}"));"""
        return "javascript", "server.cjs", src
    if language == "Flask":
        src = f'''from flask import Flask, Response

app = Flask(__name__, static_folder=None)
PAGE = r"""{html}"""


@app.get("/")
def home():
    return Response(PAGE, content_type="text/html; charset=utf-8")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port={port}, debug=False)'''
    else:
        src = f'''from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = r"""{html}"""


class Site(BaseHTTPRequestHandler):
    def do_HEAD(self):
        if self.path.partition("?")[0] not in ("/", "/index.html"):
            self.send_error(404)
            return False
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(PAGE.encode("utf-8"))))
        self.end_headers()
        return True

    def do_GET(self):
        if self.do_HEAD():
            self.wfile.write(PAGE.encode("utf-8"))


if __name__ == "__main__":
    address = ("127.0.0.1", {port})
    with ThreadingHTTPServer(address, Site) as server:
        print("Open http://127.0.0.1:{port}/")
        server.serve_forever()'''
    return "python", "app.py", src
