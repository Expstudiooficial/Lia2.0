"""Short explanations and linked examples for beginning programmers."""

from __future__ import annotations
import re
from .deliberation import Answer

# Display name, purpose, concrete example.
LESSONS = {
    "code": (
        "Code",
        "instructions and data written in a programming language for a computer to interpret or compile",
        "A checkout program can multiply each price by its quantity and add up the totals.",
    ),
    "html": (
        "HTML",
        "a markup language that gives a web page its structure and meaning",
        "A heading tells readers and screen readers where a section starts. A button can trigger an action.",
    ),
    "css": (
        "CSS",
        "the style language that controls a web page’s layout, colors, typography and spacing",
        "A media query can turn three columns into one when the screen gets narrow.",
    ),
    "javascript": (
        "JavaScript",
        "a programming language used for browser interactions, servers and command-line tools",
        "A click handler can update a shopping cart in the browser without reloading the page.",
    ),
    "python": (
        "Python",
        "a general-purpose programming language with readable syntax and a large standard library",
        "A short Python script can read a CSV file, compute totals and print a daily report.",
    ),
    "java": (
        "Java",
        "a statically typed programming language that runs on a virtual machine",
        "A Java service can check orders and update inventory while many clients connect.",
    ),
    "sql": (
        "SQL",
        "a language for querying and changing data in relational databases",
        "A grouped query can calculate the total sales for each store.",
    ),
    "sqlite": (
        "SQLite",
        "an embedded relational database engine that can keep an entire database in a local file",
        "An offline app can use SQLite to find the newest messages in a chat.",
    ),
    "flask": (
        "Flask",
        "a small Python web framework that maps incoming HTTP requests to functions",
        "A route for the home page can return HTML. Another route can return JSON data.",
    ),
    "function": (
        "A function",
        "a reusable block of code that you call with inputs to perform a task or return a result",
        "A tip function takes the bill and the percentage and returns the tip amount.",
    ),
    "method": (
        "A method",
        "a function associated with an object or class",
        "A list’s append method adds one item at the end of that list.",
    ),
    "loop": (
        "A loop",
        "a way to repeat a block of instructions",
        "You can loop over a playlist and add up the duration of every song.",
    ),
    "for loop": (
        "A for loop",
        "a way to repeat a block of code once for each item in a sequence or range",
        "For every name in a class list, print a greeting. The loop ends after the last name.",
    ),
    "while loop": (
        "A while loop",
        "a way to repeat instructions as long as a condition stays true",
        "A game loop can keep updating the score while time remains. Something must update the condition for it to stop.",
    ),
    "variable": (
        "A variable",
        "a name that refers to a value in your program",
        "You could store 0 as the initial score and increase that value after a correct guess.",
    ),
    "website": (
        "A website",
        "a page or collection of linked pages that a browser can display, usually at a shared domain",
        "A café might have a home page, a menu and opening hours. HTML describes the content, CSS styles it and JavaScript adds behavior.",
    ),
    "server": (
        "A server",
        "a program or machine that responds to requests from other programs called clients",
        "When you open a site, a web server receives your browser’s request and sends back a page.",
    ),
    "api": (
        "An API",
        "an application programming interface, a contract for how other code can use a service or library",
        "A weather API might accept a city and return a temperature along with its unit and observation time.",
    ),
    "database": (
        "A database",
        "an organized collection of data that can be stored, searched and updated",
        "A library database might link each loan to a reader and a book so you can find overdue books.",
    ),
    "array": (
        "An array",
        "an ordered collection of values accessed by index",
        "In JavaScript the first item has index zero. Index two selects the third item.",
    ),
    "list": (
        "A list",
        "an ordered collection that can contain repeated items",
        "A Python list can keep the names of all tracks in an album, in order.",
    ),
    "dictionary": (
        "A dictionary",
        "a collection of key and value pairs that lets you retrieve a value by its key",
        "An inventory can use a product code as a key and the number in stock as its value.",
    ),
    "json": (
        "JSON",
        "a text format for exchanging structured values such as objects, arrays, numbers and strings",
        "A weather service might send an object with a city, a temperature and a time.",
    ),
    "csv": (
        "CSV",
        "a text format for rows of fields usually separated by commas",
        "A spreadsheet can export one row per order. Use a CSV reader because quoted fields can contain commas.",
    ),
    "git": (
        "Git",
        "a distributed version control system that records snapshots of your files",
        "You can make a branch for an experiment, inspect the differences, and merge it after review.",
    ),
    "compiler": (
        "A compiler",
        "a tool that translates source code into another representation, often machine code or bytecode",
        "A C compiler translates a source file to object code, which a linker can combine into a program.",
    ),
    "recursion": (
        "Recursion",
        "a technique where a function solves smaller versions of its own task",
        "A folder search examines each subfolder in the same way. An empty folder is a stopping case.",
    ),
    "algorithm": (
        "An algorithm",
        "a finite sequence of clear steps to solve a problem",
        "Binary search repeatedly halves a sorted range until it finds the target or runs out of candidates.",
    ),
    "class": (
        "A class",
        "a definition of the data and behavior shared by a family of objects",
        "A timer class can define start and stop methods. Each timer instance has its own remaining time.",
    ),
    "exception": (
        "An exception",
        "a signal that disrupts normal execution when a problem occurs",
        "A missing file can raise an exception that a program handles by asking for a different path.",
    ),
    "http": (
        "HTTP",
        "a request and response protocol for exchanging web resources",
        "A browser can send a GET request for a page. The server replies with a status, headers and usually content.",
    ),
    "dom": (
        "The DOM",
        "the document object model, a tree of objects representing a page in the browser",
        "A script can locate a heading in that tree and update its text.",
    ),
    "debugging": (
        "Debugging",
        "the process of reproducing a problem, narrowing down its cause and checking a fix",
        "Reduce the failing input, compare expected and actual output, and keep that case as a regression test.",
    ),
    "unit test": (
        "A unit test",
        "an automated check for one focused piece of behavior",
        "A test for a discount function can check a regular purchase, a zero price and a boundary percentage.",
    ),
    "frontend": (
        "The frontend",
        "the part of a program people see and interact with",
        "A search box sends a query and displays the results.",
    ),
    "backend": (
        "The backend",
        "the server-side logic and storage behind an application",
        "A shop’s backend checks stock and records an order before confirming it.",
    ),
}
ALIASES = {
    "coding": "code",
    "web site": "website",
    "site": "website",
    "web page": "website",
    "webpage": "website",
    "js": "javascript",
    "a p i": "api",
    "functions": "function",
    "loops": "loop",
    "variables": "variable",
    "structured query language": "sql",
    "for loops": "for loop",
    "while loops": "while loop",
    "apis": "api",
    "databases": "database",
    "front end": "frontend",
    "back end": "backend",
    "programming": "code",
    "cli": "command line",
}
NOCODE = r"(?:no (?:more )?(?:code|examples|coding)(?: yet| please)?|don'?t (?:build anything|(?:write|give me|include) (?:any )?code)|without (?:writing )?(?:any )?code|i'm just asking|just explain it|only explain|in simple (?:terms|words)|like i'm (?:five|5)|in programming|in python|please)"
ASK = r"(?:(?:just |briefly )?(?:tell me |explain |tell me about |describe |can you explain |can you tell me |what do you mean by |help me understand |do you know )?(?:what(?:'s| is| are| does)? |how (?:does|do) |the meaning of )?(?:an? |the )?)"


def term(s):
    s = re.sub(r"^(?:an? |the )", "", s.strip(" ,.?"))
    return ALIASES.get(s, s)


def explain(text, prior, state, turn):
    former = prior.get("lesson")
    q = re.sub(r"^(?:(?:" + NOCODE + r")[ ,.:!?]+){1,4}", "", text)
    q = re.sub(r"(?:[ ,.?!.;:-]+(?:" + NOCODE + r")){1,5}$", "", q)
    q = q.strip(" .?!")
    follow = former and re.match(r"^(?:and |what about |how about )", q)
    if former and re.fullmatch(
        r"(?:(?:give|show|tell) me )?(?:a |an |one )?(?:real |simple |practical |concrete )?(?:example|example of (?:that|it)|example please)",
        q,
    ):
        state["lesson"] = former
        return Answer(LESSONS[former[-1]][2], "explanation", 0.96)
    if (
        former
        and len(former) == 2
        and re.fullmatch(
            r"(?:which|what)(?: one)?(?:'s| is| would be) (?:better|best|easier)(?: for me)?",
            q,
        )
    ):
        a, b = (LESSONS[k] for k in former)
        state["lesson"] = former
        if set(former) == {"python", "java"}:
            return Answer(
                "I'd start with Python for quick scripts and automation. Java is a better fit if your course or project needs a statically typed JVM application.",
                "compare",
                0.92,
            )
        return Answer(
            f"{a[0]} is {a[1]}. {b[0]} is {b[1]}. What are you building? That determines which fits.",
            "compare",
            0.84,
        )
    if not (
        follow
        or re.match(
            r"^(?:what|how |tell me|explain|just explain|describe|briefly|help me understand|do you know)",
            q,
        )
    ):
        return
    if follow:
        q = re.sub(r"^(?:and |what about |how about )", "", q)
    q = re.sub(r"^" + ASK, "", q)
    q = re.sub(
        r" (?:means?|is|are|do|does|work|works|used for|used to do|do exactly|exactly|actually do|in programming)$",
        "",
        q,
    )
    k = term(q)
    if k not in LESSONS:
        return
    if k in {
        "class",
        "dictionary",
        "list",
        "method",
        "exception",
        "site",
    } and not re.search(
        r"\b(?:programming|technical|python|coding|code|computer|javascript)\b", text
    ):
        return
    state["lesson"] = (former[-1:] + [k]) if follow else [k]
    title, description, example = LESSONS[k]
    turn.event("explain", f"Recognized a question about {title}")
    return Answer(
        f"{title} is {description}." + ("" if "no examples" in text else " " + example),
        "explanation",
        0.94,
    )
