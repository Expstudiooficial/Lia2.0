"""LIA Voice shares the caller's engine, templates, settings and chat history."""

import re
from .reasoning import Effort


def transcript(text):
    text = " ".join(text.split())
    if not text or re.fullmatch(r"[\[(].*[\])]|[. …♪!?]+", text):
        return ""
    return re.sub(
        r"^((?:hey|hi|hello|okay|ok|ahoj)[, ]+)leah\b", r"\1Lia", text, flags=re.I
    )


def spoken(text):
    text = re.sub(r"```.*?(?:```|$)", "The code is in the chat.", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?:https?://|file:|[A-Za-z]:[\\/]|/)[^\s]+", "", text)
    equation = re.fullmatch(r"[0-9+*/ .()-]+ = (-?[0-9.]+)", text)
    if equation:
        return f"The answer is {equation[1]}."
    text = re.sub(r"[*#_`>|]", " ", text)
    text = re.sub(r"\bLIA\b", "Lia", text)
    text = " ".join(text.split())
    if len(text) > 370:
        text = text[:350].rsplit(" ", 1)[0] + ". More in the chat."
    return text or "I put the result in the chat."


def phrases(text):
    words = spoken(text).split()
    chunk = []
    for word in words:
        chunk.append(word)
        if len(" ".join(chunk)) >= 110 or word.endswith((".", "?", "!")):
            yield " ".join(chunk)
            chunk = []
    if chunk:
        yield " ".join(chunk)


class LiaVoice:
    def __init__(self, engine, conversation_id, effort=Effort.AUTO):
        self.engine = engine
        self.conversation_id = conversation_id
        self.effort = effort
        self.generation = 0

    def interrupt(self):
        self.generation += 1
        return self.generation

    def answer(self, text):
        return self.engine.respond(
            text,
            effort=self.effort,
            conversation_id=self.conversation_id,
            store_as=text,
        )
