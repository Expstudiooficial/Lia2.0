"""Small, reversible conversations about what to do next.

An invitation opens a choice. Only a reply to that choice can accept it.
Activities produce chat text. An agreement never authorizes tools.
"""

from __future__ import annotations
from dataclasses import dataclass
import re
from .deliberation import Answer


@dataclass(frozen=True)
class Activity:
    name: str
    pitch: str
    start: str
    why: str
    next: str


MENU = {
    "calc": Activity(
        "a calculator",
        "Let's write a Python calculator that checks for invalid input.",
        """Save this as calculator.py. Run it with python calculator.py.
```python
from operator import add, sub, mul, truediv

operations = {"+": add, "-": sub, "*": mul, "/": truediv}
try:
    left = float(input("First number: "))
    op = input("Operation (+, -, *, /): ").strip()
    right = float(input("Second number: "))
    print(operations[op](left, right))
except ValueError:
    print("Enter numbers like 3 or 2.5.")
except KeyError:
    print("Choose +, -, * or /.")
except ZeroDivisionError:
    print("You can't divide by zero.")
```""",
        "The dictionary maps each symbol to a function. The program calls the function with your two numbers.",
        "Try 8 divided by 2, then 8 divided by 0. You should get 4.0 and then a warning.",
    ),
    "code": Activity(
        "a tiny Python game",
        "Let's build a tiny guessing game in Python. You pick a number from 1 to 5 and the computer tells you if you got it.",
        """Here's a playable first round. Save it as game.py.
```python
from random import randint

secret = randint(1, 5)
guess = input("Pick a number from 1 to 5: ").strip()
if guess == str(secret):
    print("You got it!")
else:
    print("It was", secret)
```
Run it with `python game.py`. Want to add three tries?""",
        "The computer picks one of five numbers. We compare your answer as text, so typing a word won't crash the game.",
        """This version gives you three tries and a hint after each miss.
```python
from random import randint

secret = randint(1, 5)
for _ in range(3):
    guess = input("Pick 1 to 5: ").strip()
    if guess not in ("1", "2", "3", "4", "5"):
        print("That costs a try. Enter a digit from 1 to 5.")
    elif int(guess) == secret:
        print("You got it!")
        break
    else:
        print("Higher!" if int(guess) < secret else "Lower!")
else:
    print("It was", secret)
```""",
    ),
    "study": Activity(
        "a flashcard quiz",
        "Let's build a Python flashcard quiz for studying. You can swap in your own questions.",
        """Save this as quiz.py. Edit the two cards to practice a different subject.
```python
cards = [("Capital of Italy?", "Rome"), ("7 times 8?", "56")]
score = 0
for question, answer in cards:
    guess = input(question + " ").strip()
    if guess.casefold() == answer.casefold():
        score += 1
    else:
        print("Answer:", answer)
print(f"{score}/{len(cards)} correct")
```
Run `python quiz.py` in the folder where you saved it.""",
        "Each card has a question and its answer. The loop asks one at a time and ignores differences in capitalization.",
        """Add a card before the loop for every new question. For example, `cards.append(("Largest planet?", "Jupiter"))`. Then run the quiz again.""",
    ),
    "web": Activity(
        "a one-button web app",
        "Let's make a web app that counts clicks. One file, no setup.",
        """Save this as index.html and open it in a browser. Each tap adds one.
```html
<!doctype html>
<html lang="en"><title>Counter</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{display:grid;place-items:center;min-height:90vh;background:#171c29}
button{border:none;border-radius:2rem;padding:1rem 2rem;font:2rem system-ui;background:#7ef4ca}</style>
<button id="tap">Click me</button>
<script>
const tap = document.querySelector('#tap');
let count = 0;
tap.onclick = () => { tap.textContent = ++count; };
</script></html>
```""",
        "A click runs the little function in the script. It adds one to the count and puts the result on the button.",
        "To add a reset, put `<button id=\"reset\">Reset</button>` before the script. Inside the script add `document.querySelector('#reset').onclick = () => { count = 0; tap.textContent = 0; };`.",
    ),
    "music": Activity(
        "a song hook",
        "Let's write a song hook about missing the last train, with a bass line that sounds like wheels on a track.",
        """Try singing this over a slow four-count.

“Last train, lights out, your hand in mine.
We missed the ride but we bought some time.”

I'd start with a quiet piano, then bring in the bass on “time”. Want a chord progression?""",
        "The first line sounds like a problem. The second gives it a different meaning. That little turn makes it easier to remember.",
        "Try A minor, F, C, then G. Give each chord four beats at 88 BPM. For an instrumental sketch, send `/music lofi 16s piano bass 88 bpm`.",
    ),
    "art": Activity(
        "a drawing challenge",
        "Let's design a tiny robot that grows a garden on its back.",
        "Start with a tipped flowerpot for a body, two folding legs and a single glowing eye. Give it one sunflower that's taller than the robot. What color should the light be?",
        "The big flower makes the robot look small. The tilted pot suggests it's moving even in a still picture.",
        "Try setting it on a wet street at dusk. Let the glow of its eye reflect in a puddle. For a first robot sketch, send `/image 3d robot sunset square`.",
    ),
    "riddle": Activity(
        "a quick riddle",
        "Let's try a quick riddle together. I'll give you three clues and you guess the object.",
        "I have keys but no locks. I have a space but no room. You can enter but can't go inside. What am I?",
        "The answer is a keyboard. The clues point to its keys, space bar and Enter key.",
        "Here's a hint. You might be using it to type your answer.",
    ),
    "story": Activity(
        "a two-line story",
        "Let's invent a story together. I'll start it and you decide what happens next.",
        "Every night at midnight, the elevator stopped at a floor that didn't exist. Tonight, someone held the door open for you. Do you get in or stay put?",
        "It's a story where an ordinary place has one impossible rule. We can make it funny or spooky.",
        "On the wall is an old photo of the building. You're standing at a window on the missing floor. What do you do?",
    ),
    "talk": Activity(
        "a chat",
        "Let's just talk for a bit. What's something that's been on your mind lately?",
        "If you could instantly get good at one thing, what would you pick?",
        "It can be easier to talk about something you'd love to try than to talk about your whole day.",
        "Here's another one. What was the last thing that made you laugh out loud?",
    ),
    "food": Activity(
        "a quick meal",
        "If you have eggs and bread, I'd go for scrambled eggs on toast. What have you got in the kitchen?",
        "Toast the bread. Beat two eggs, cook them gently in a lightly oiled pan, stirring until set, and put them on the toast. Add pepper or herbs if you have them.",
        "It's quick, needs one pan, and works with lots of leftovers.",
        "Another easy option is tomato pasta. Warm chopped tomatoes in oil with garlic, then toss with cooked pasta and a splash of its cooking water.",
    ),
    "skgame": Activity(
        "hru s hádankou",
        "Skúsme spolu krátku hádanku. Dám ti tri indície a ty uhádneš predmet.",
        "Mám klávesy, medzerník a Enter. Vieš, čo som?",
        "Je to klávesnica. Medzerník aj Enter sú na nej.",
        "Pomôcka. Používaš ma pri písaní správ na počítači.",
    ),
    "skmusic": Activity(
        "refrén pesničky",
        "Skúsme napísať krátky refrén o poslednom vlaku.",
        "Posledný vlak nám ušiel zas, no zrazu máme na seba čas. Chceš k tomu aj akordy?",
        "Slová „zas“ a „čas“ sa rýmujú. Druhý verš mení smolu na príjemné prekvapenie.",
        "Skús akordy Am, F, C a G. Každý hraj na štyri doby.",
    ),
    "skcode": Activity(
        "malý program v Pythone",
        "Spravme si v Pythone krátku hru s hádaním čísla.",
        """Ulož si tento kód ako hra.py a spusti ho príkazom `python hra.py`.
```python
from random import randint

cislo = randint(1, 5)
tip = input("Hádaj číslo od 1 do 5: ").strip()
print("Správne!" if tip == str(cislo) else f"Bolo to {cislo}.")
```""",
        "Počítač si vyberie číslo od 1 do 5 a porovná ho s tvojím tipom.",
        "Skús zväčšiť rozsah na 1 až 10. Uprav obe čísla päť v programe.",
    ),
}

DOMAINS = {
    "music": r"music|songs?|beats?|music production|melody|making music|sing|singing|pulse|lyrics|a tune",
    "art": r"art|arts|drawing|draw|paint|painting|images?|pictures?|prism|sketch|design",
    "web": r"apps?|websites?|web ?apps?|web pages?|javascript|html|js",
    "study": r"flashcards?|quizzes|quiz|something (?:useful )?for (?:students|school|studying)",
    "code": r"code|coding|program|programming|python|py|script|game in python",
    "story": r"story|stories|writing|write a story|storytelling",
    "riddle": r"riddles?|puzzle|games?|something fun|something (?:easy|small|quick|simple)",
    "talk": r"chill|hang out|chat|chatting|just talk|talking|something to talk about|talk|conversation",
    "food": r"cook|cooking|dinner|eat|lunch|breakfast|food",
}
PICK = r"(?:(?:i (?:don't know|don't care|have no idea|am not sure)|i'm not sure|whatever|either|anything|not sure|no idea|up to you|your (?:call|choice|pick)|you decide|you choose|you pick) ?){1,3}|(?:can you |could you |why don't you |i'll let you |you |just )?(?:pick|choose|decide|surprise me)(?: one| something| for me| for us| yourself)?"
YES = r"(?:yes|ya|yup|yep|sure|bet|alright|aight|yeah|ok|okay|cool|fine|sounds (?:good|great|cool|fun)|that sounds (?:good|great|fun|cool)|let's (?:do (?:it|that|this)|go|start|try it)|go (?:ahead|for it|on)|i'm (?:in|down)|why not|do (?:it|that)|start|show me|hit me|bring it on|give it a go|please do|i like (?:it|that)|ano|jasne|dobre|podme|skusme|daj|jj|dajme|podme na to|skusme to|dajme nieco male)"
SLOT = r"(?:(?:a|an|the|little|some|small|simple|quick|tiny|cool|our|new|my|me|make|making|writing|building|creating|doing|try|create|build|do|write|play|work on|start|together|bit of|in|to|with|something) ){0,7}"
INVITE = r"(?:(?:do |would |are |can |could )?you (?:want to|want|feel like|like to|down to|down for|up for|up to)|want to|down to|up for|would you like to|let's|shall we|should we|how about|what about|can we|could we|why don't we|i (?:want to|feel like)|i'd like to)"
TIME = r"(?: (?:right now|now|today|tonight|next|for fun|together|this evening|later|tomorrow|this weekend|at home|this time|instead)){0,3}"
OPENER = r"(?:(?:i don't know|i have no idea|not sure|i'm not sure|i'm (?:kind of |so |really |a bit )?bored|i don't really know|no idea|i guess|you tell me|tell me|like|so|now|then|well|but|yeah|and|maybe|actually|let's see|just) ){0,5}"
PLAN = (
    r"(?:what (?:do you (?:think|reckon|suggest|recommend)(?: that)? |would you (?:say|suggest) )?"
    r"(?:(?:are |will |can |shall |should |could |would |do )?(?:we|we're|you|i|you guys)"
    r"(?: (?:are|should|could|can|will|would|shall|might|want to|want us to|like to|feel like|going to|even|actually|suggest we|be|just|maybe|both)){0,4}|to)"
    r" (?:do|work on|make|build|try|start with|doing|working on|create|play|talk about|do next|do together|learn|explore|code|cook|eat|draw|write|do for fun)"
    r"|what (?:do you (?:suggest|recommend)|would you (?:suggest|recommend)|now|next|about us)"
    r"|what(?: is|'s) (?:the |our )?(?:plan|next|move)|what(?: is|'s) (?:the |our )?(?:plan|move) for (?:today|tonight|tomorrow|this weekend)"
    r"|(?:got |have you got |do you have )?(?:any |some |a )?(?:cool |good |fun |project )?(?:ideas?|suggestions?|plans?)"
    r"|(?:give me|suggest|pick) (?:something (?:fun )?(?:to do|to make|to build)|an idea|a project|some ideas|a topic)"
    r"|(?:i'm|i am|i feel) (?:kind of |so |really |a bit )?bored|i need (?:some )?ideas|help me decide what to do|surprise me)"
)


def domain(phrase):
    for key, pattern in DOMAINS.items():
        if re.fullmatch(
            SLOT
            + r"(?:"
            + pattern
            + r")(?: (?:something|together|with me|a bit|or something|for a bit|stuff|for fun|things|some time))?"
            + TIME,
            phrase,
        ):
            return key


def choose(q, previous):
    """Determine the subject and ordering from the invitation itself."""
    if re.fullmatch(
        r"(?:(?:have )?you |do you |can you |could you )?(?:have|got|know|suggest|think of|give me) (?:any(?:thing)?|something|some|a few|a couple of)(?: (?:ideas?|cool|fun|interesting|else|new|things?|good|easy|different)){0,4}(?: for (?:us|me|the two of us))?(?: to (?:try|do|play|make|build))?"
        + TIME,
        q,
    ):
        return ["riddle", "story"], False
    if re.fullmatch(
        r"(?:(?:can you |could you )?(?:give me |suggest |got |have you got )?(?:a couple of |some |two |any )?(?:ideas? for (?:an? )?(?:app|project|game)|(?:app|game|project) ideas?))"
        + TIME,
        q,
    ):
        return ["web", "study"], False
    if re.fullmatch(
        r"(?:(?:i don't know |you (?:choose|pick|decide) )?(?:i'm |i am )?(?:down|up) for (?:anything|whatever)(?: you (?:want|pick|like))?|whatever (?:works for|you like|you want)(?: to do)?)",
        q,
    ):
        return ["riddle", "story"], True
    q = re.sub(
        r"^what if we (made|created|built|tried|played|wrote) ",
        lambda m: "let's "
        + {
            "made": "make",
            "created": "create",
            "built": "build",
            "tried": "try",
            "played": "play",
            "wrote": "write",
        }[m[1]]
        + " ",
        q,
    )
    direct = re.fullmatch(
        r"(?:can you |could you |would you |i need you to |please )?(?:code|write|make|show|give|build|create)(?: me)? (?:something|a|an|some|a little|a simple|one)(?: (?:simple|little|quick|cool|basic|easy|tiny|fun|short|example|sample|small|in|using|game|program|script|code|example of|line of|bit of|app|python|html|javascript|for students|for school)){1,7}",
        q,
    )
    if direct:
        if re.search(r"\bjavascript\b", q) and not re.search("app|html|web", q):
            return
        if re.search("student|school", q) and "python" in q:
            return ["study"], True
        if re.search("html|web|javascript", q) or ("app" in q and "python" not in q):
            return ["web"], True
        if re.search("python|code|script|program|game", q):
            return ["code"], True
        return
    if q in {
        "can we talk",
        "can we chat",
        "could we talk",
        "can we just talk",
        "let's just talk",
    }:
        return
    if m := re.fullmatch(OPENER + INVITE + r" (.+)", q):
        options = m[1].split(" or ")
        if len(options) > 3:
            return
        keys = list(dict.fromkeys(domain(part) for part in options))
        if None not in keys:
            return keys, False
        if re.fullmatch(
            r"(?:try|do|make|build|create|start|play) (?:something|a project)(?: (?:with me|together|cool|new|interesting|creative|different|fun))?"
            + TIME,
            m[1],
        ):
            return (["riddle", "story"] if "play " in q else ["story", "code"]), False
    if m := re.fullmatch(
        OPENER + PLAN + TIME + r"(?: (?:in|with|for|on|about|using) (.+))?" + TIME, q
    ):
        if m[1] and m[1] not in ("today", "tonight", "tomorrow", "this weekend", "now"):
            key = domain(m[1])
            return ([key], False) if key else None
        if "cook" in q or re.search(r"\beat\b", q):
            return ["food"], False
        if "talk about" in q:
            return ["talk"], True
        if re.search(r"\b(?:make|code|build|create|work on|project|write)\b", q):
            return ["code", "music"], False
        if "draw" in q:
            return ["art"], False
        if "play" in q or "bored" in q:
            return ["riddle", "story"], False
        return ["riddle", "code"], False
    if re.fullmatch(
        r"(?:i don't know|i have no idea|not sure|no idea) what (?:to|we should|i should) (?:do|make|try|build|work on)"
        + TIME,
        q,
    ):
        return ["riddle", "code"], False
    if not previous and re.fullmatch(
        r"(?:i don't know |just )?(?:you (?:choose|pick|decide)|pick for me|whatever you want|anything you want|your choice)",
        q,
    ):
        return ["riddle", "code"], True


def activity(q, prior, state, turn):
    if not q or len(q) > 280 or len(q.split()) > 40:
        return
    prev = prior.get("activity", {})
    options = prev.get("options", [])
    if not isinstance(options, list) or not all(
        isinstance(k, str) and k in MENU for k in options
    ):
        return
    current = prev.get("current", "")
    stage = prev.get("stage", "")
    if current and current not in options:
        return

    def send(keys, key="", phase="offer", line=""):
        card = MENU[key or keys[0]]
        sk = keys[0].startswith("sk")
        turn.language = "sk" if sk else "en"
        if not line:
            if phase == "offer":
                if len(keys) == 1:
                    line = card.pitch
                else:
                    names = [MENU[k].name for k in keys]
                    if sk:
                        line = (
                            f"Skúsme spolu {names[0]} alebo {names[1]}. Čo si vyberáš?"
                        )
                    else:
                        choices = ", ".join(names[:-1]) + " or " + names[-1]
                        if keys == ["riddle", "code"]:
                            line = "How about a quick riddle? Or we could make a tiny Python game together. I'd start with the riddle."
                        elif keys == ["code", "music"]:
                            line = "Let's build a tiny Python guessing game together. Or we could write a song hook. Want to try the game?"
                        elif keys == ["web", "study"]:
                            line = "We could build a one-button web counter or a Python flashcard quiz. Want to try the counter first?"
                        else:
                            line = f"How about {choices}? I'd pick {names[0]}. Want to start?"
            elif phase == "start":
                line = card.start
            elif phase == "extra":
                line = card.next
        state["activity"] = {"options": keys, "current": key or keys[0], "stage": phase}
        turn.event("context", f"{phase.title()} · {card.name}")
        return Answer(line, "how_to_code" if "```" in line else "smalltalk", 0.87)

    skq = re.sub(
        r"^(?:(?:ahoj|no|tak|cau|nazdar|lia|neviem|nevies|hej|kamo|pocuj|dobre|co myslis|ze) ){0,6}",
        "",
        q,
    )
    if skq.startswith(("by sme ", "mame ", "budeme ", "ideme ")):
        skq = "co " + skq
    if re.fullmatch(
        r"(?:(?:co|ako) (?:by |si |chcel |chcela |chceli |dnes |teraz |teda |spolu |podla teba |by sme |sme |budeme |mame |mam |mohli |mali |ideme |chces |navrhujes |aby sme ){0,6}(?:robit|spravit|urobit|vytvorit|skusit|robit dalej|spravili|robili|podniknut|vymysliet|navrhujes|odporucas)(?: dnes| teraz| spolu)?|nudim sa|daj nejaky napad|mas nejaky napad)",
        skq,
    ):
        return send(["skgame", "skcode"])
    if re.fullmatch(
        r"(?:podme|skusme|dajme|co tak|chces|mozeme) (?:si |nieco |radsej |trochu |v |spravit |napisat )*(programovat|python|pythone|kod|hru|hadanku|hudbu|pesnicku)",
        skq,
    ):
        key = (
            "skmusic"
            if re.search("hudbu|pesnicku", skq)
            else "skgame" if "hadanku" in skq else "skcode"
        )
        return send([key], key, "start")
    if current == "code" and re.fullmatch(
        r"(?:(?:can|could|would) you |please )?(?:give me |add |let me have |make it )?(?:3|three) (?:tries|chances|guesses|attempts)",
        q,
    ):
        return send(options, current, "extra")
    if options and current:
        q = re.sub(
            r"^(?:(?:well|uh|um|hmm|oh|so|alright|honestly|actually)\s+)+",
            "",
            q,
        )
        q = re.sub(
            r"^(?:nah|no|nope|actually|maybe) (?=(?:try |do )?something (?:else|different))",
            "",
            q,
        )
        q = re.sub(
            r" (?:sounds|seems|looks) (?:good|nice|great|fun|interesting|cool)$", "", q
        )
        q = re.sub(r" (?:one|idea) (?:please|sounds good)$", "", q)
        if "study" in options and re.fullmatch(
            r"(?:maybe |the |one |something |a |useful |good )*(?:for students|for school|for my class|for studying)",
            q,
        ):
            return send(options, "study", "start")
        sk = options[0].startswith("sk")
        if re.fullmatch(
            r"(?:what (?:are we doing|were we doing|were we talking about|are we talking about|did you suggest|were we working on)|where were we|what's the plan|what did (?:we|i) (?:pick|choose|decide)|o com sme sa bavili)(?: again| now)?",
            q,
        ):
            if stage == "offer":
                return send(options, current)
            return send(
                options,
                current,
                stage,
                (
                    "Pracujeme na tomto. "
                    if sk
                    else "We were working on " + MENU[current].name + ". "
                )
                + MENU[current].pitch,
            )
        if re.fullmatch(
            r"(?:wow |but |wait )?(?:why|why that|explain(?: it| that)?|how does (?:that|it) work|wdym|what do you mean|preco|ako to funguje)(?: though)?",
            q,
        ):
            if stage == "offer":
                return send(options, current, stage, MENU[current].pitch)
            return send(options, current, stage, MENU[current].why)
        if re.fullmatch(
            r"how (?:do i|to|can i) run (?:it|that|this)", q
        ) and current not in ("code", "web", "study", "skcode", "calc"):
            key = next((v for v in options if v in ("code", "web", "study")), None)
            if key:
                return send(
                    options,
                    key,
                    "start",
                    "If you mean the coding option, here's how to run it.\n\n"
                    + MENU[key].start,
                )
            return send(
                options,
                current,
                stage,
                "This one works right here in the chat. Which program did you want to run?",
            )
        if current in ("code", "web", "study", "skcode", "calc"):
            if re.fullmatch(
                r"(?:(?:how|where) (?:do|can|would|should) i |how to |how )(?:run|use|open|play|start|try|test) (?:it|that|the code|this|the game|the app)(?: on windows| on my computer)?",
                q,
            ):
                if stage == "offer":
                    return send(options, current, "start")
                filename = {
                    "code": "game.py",
                    "calc": "calculator.py",
                    "study": "quiz.py",
                    "skcode": "hra.py",
                }.get(current)
                line = (
                    f"Save the code as {filename}. Open a terminal in that folder and run `python {filename}`. On Windows you can also try `py {filename}`."
                    if filename
                    else "Save the entire snippet in index.html, then open the file in your browser. Click the button to test it."
                )
                return send(options, current, stage, line)
            if re.fullmatch(
                r"(?:(?:make|try|do|i want|let's do|can we do) )?(?:something )?(?:useful |good )?for (?:students|school|studying|my class)",
                q,
            ):
                return send(["study"], "study", "start")

        if stage in ("start", "extra") and current in ("riddle", "skgame"):
            if re.fullmatch(
                r"(?:(?:is it|do you mean|you mean|is that|i think|it's|maybe|it is|a|the|my|your|je to|asi|to je) )*(?:keyboard|key board|klavesnica)",
                q,
            ):
                return send(
                    options,
                    current,
                    "solved",
                    (
                        "Presne tak! Je to klávesnica. Chceš ďalšiu hru?"
                        if sk
                        else "You got it! The space bar and Enter key give it away. Want to try something else?"
                    ),
                )
            if re.fullmatch(
                r"(?:a |the |is it (?:a )?)?(?:piano|typewriter|computer|phone|laptop|door|lock)|(?:give me )?(?:a )?(?:clue|hint|help|pomocku)",
                q,
            ):
                return send(options, current, "extra")
            if re.fullmatch(
                r"(?:i don't know|tell me|what is it|what's the answer|i give up|neviem|vzdavam sa)",
                q,
            ):
                return send(options, current, "solved", MENU[current].why)
        if current == "story" and re.fullmatch(
            r"(?:(?:i|we|let's) )?(?:go in|step in|get in|enter|go inside|stay put|stay|run away|stay out)",
            q,
        ):
            return send(
                options,
                current,
                "extra",
                (
                    "The doors close without you. "
                    if "stay" in q
                    else "The doors slide shut behind you. "
                )
                + MENU[current].next,
            )
        if current == "art" and re.fullmatch(
            r"(?:make it |i pick |maybe )?(red|green|blue|orange|purple|yellow|white|pink|gold|cyan)",
            q,
        ):
            return send(
                options,
                current,
                "extra",
                f"Give the eye a {q.split()[-1]} glow and echo the color in a puddle under its feet. Keep the sunflower a warm gold.",
            )
        if (
            re.fullmatch(
                r"(?:no |nah |i meant |i was talking about |let's do |let's try |i want |i'll take |go with |the |try |option |number |do |maybe |dajme |tu |to )*(first|1|one|1st|prvu|prve|second|2|two|2nd|druhu|druhe|third|3|3rd|other|last|later|latter|former|dalsiu)(?: one| option| idea| please)?",
                q,
            )
            and len(options) > 1
        ):
            index = 0
            if re.search(r"\b(second|2|two|2nd|druhu|druhe)\b", q):
                index = 1
            if re.search(r"\b(third|3|3rd)\b", q):
                index = 2
            if re.search(r"\b(last|latter)\b", q):
                index = len(options) - 1
            if re.search(r"\b(other|dalsiu)\b", q):
                index = (options.index(current) + 1) % len(options)
            if index < len(options):
                return send(options, options[index], "start")
        if re.fullmatch(
            r"(?:nah|no|nope|not that|something else|anything else|different|try something else|something different|another idea|ine|nieco ine)",
            q,
        ):
            others = [k for k in options if k != current]
            if not others:
                others = (
                    ["skmusic"]
                    if sk
                    else (["story"] if current != "story" else ["music"])
                )
            return send(others)
        if re.fullmatch(
            r"(?:"
            + YES
            + r" ?)\s*(?:"
            + YES
            + r")?|"
            + r"(?:(?:"
            + YES
            + r")\s+)?(?:i (?:wanna|want to|would like to|'d like to|will|can|'ll) (?:try|do|play|start)(?: (?:it|that|this|one|the game))?|let'?s (?:try|do|play|start)(?: (?:it|that|this|the game))?|go ahead|for sure|why not|sounds good|count me in)|"
            + PICK
            + r"|vyber(?: ty)?|neviem(?: vyber ty| ty vyber)?|ty vyber|ty rozhodni",
            q,
        ):
            if stage == "offer":
                return send(options, current, "start")
            if stage == "start":
                return send(options, current, "extra")
            if stage == "extra" and current in ("skgame", "riddle"):
                return send(options, current, "solved", MENU[current].why)
            if (
                current in ("code", "web", "study", "skcode", "calc")
                and stage == "extra"
            ):
                return send(
                    options,
                    current,
                    "extra",
                    (
                        "Čo sa ti zobrazilo po spustení?"
                        if sk
                        else "Try that version and tell me what happens when you run it."
                    ),
                )
            return send(
                ["skmusic", "skcode"]
                if sk
                else [k for k in ("music", "story", "code") if k != current][:2]
            )
        if key := domain(
            re.sub(
                r"^(?:let's do|i want|actually|i prefer|the|how about|what about|i meant|i'd rather|i choose|i pick|maybe|can we do|let's|do) ",
                "",
                q,
            )
        ):
            if re.match(r"^(?:how about|what about|maybe) ", q):
                return send([key])
            if key in options:
                return send(options, key, "start")
            return send([key], key, "start")
    if prior.get("social") and re.fullmatch(
        r"(?:what (?:should|can|could) i do|what do you suggest|any (?:suggestions|ideas)|what would you do)(?: now| next)?",
        q,
    ):
        return
    if choice := choose(q, prev):
        keys, start = choice
        return send(keys, keys[0], "start" if start else "offer")
