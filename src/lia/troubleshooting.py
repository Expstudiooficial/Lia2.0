"""Small bounded diagnostic conversations for common device symptoms."""
from dataclasses import dataclass
import re

from .language import normalize


@dataclass(frozen=True)
class Diagnosis:
    symptom: str
    stage: str


def troubleshoot(message, previous):
    q = normalize(message).strip(" .!?")
    q = q.replace("’", "'")
    if len(q) > 400:
        return None
    if isinstance(previous, Diagnosis):
        if re.search(r"\b(?:black screen|screen is black|screen went black|no display)\b", q):
            return ("Is the computer powered on (lights or fan), and is the screen completely dark "
                    "or can you see a cursor or logo?", Diagnosis("black screen", "power"))
        if previous.symptom == "black screen":
            if re.search(r"\b(?:after|since|following) (?:an? |the )?(?:update|upgrade)\b", q):
                return ("An update may be relevant. Can you see the manufacturer's logo or a login screen "
                        "when it starts, and is this Windows, macOS, or Linux?",
                        Diagnosis("black screen", "update"))
            if re.search(r"\b(?:no lights|no fan|won't turn on|wont turn on|no power)\b", q):
                return ("Check the charger and power connection first. Do any lights come on when you connect power?",
                        Diagnosis("black screen", "power"))
            if re.search(r"\b(?:no|not|never|without|cannot see|can't see|cant see|don't see|dont see)\b.{0,30}\b(?:cursor|logo|login)\b", q):
                return ("Thanks. Can you tell me whether the power light or fan is on? "
                        "Also, is it a laptop or a desktop with a separate monitor?",
                        Diagnosis("black screen", "power"))
            if re.search(r"\b(?:cursor|logo|login)\b", q):
                return ("Thanks. Which do you see: a cursor, the manufacturer's logo, or the login screen? "
                        "And what operating system is it?", Diagnosis("black screen", "system"))
        # Explicit topic changes should be handled by the rest of the engine.
        return None
    if re.fullmatch(r"(?:(?:can|could) you help me |how (?:do|can) i )?(?:fix|repair|troubleshoot) (?:my |the )?(?:computer|laptop|pc)", q):
        return ("I can help narrow it down. What happens when you try to use it: does it power on, "
                "show an error, or stay on a blank screen?", Diagnosis("computer", "symptom"))
    return None
