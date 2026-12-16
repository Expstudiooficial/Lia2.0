"""Recall and quote prior turns without treating their text as instructions."""
import re

from .language import normalize


_RECALL = re.compile(
    r"(?:(?:can|could) you |please )?(?:repeat (?:that|your (?:last|previous) (?:answer|reply))|"
    r"say (?:that|it) again|what (?:did|were) you (?:just |last )?(?:say|saying|suggest|recommend)"
    r"(?: before| earlier| about (.+))?|what was your (?:last|previous) (?:reply|answer|suggestion))"
)
_PRIOR_USER = re.compile(r"what (?:did i (?:just |last )?(?:ask|say)|was my (?:last|previous) (?:question|message))")
_RECAP = re.compile(r"where were we|what were we (?:talking about|working on)|recap (?:our|this|the) (?:chat|conversation)")


def _quote(text: str, limit: int = 1800) -> str:
    sample = text[:limit].rstrip()
    if len(text) > limit:
        sample += "…"
    return "\n".join(f"> {line}" for line in sample.splitlines())


def recall_turn(message, context, memory, conversation_id):
    question = normalize(message).strip(" .?!").removesuffix(" please")
    match = _RECALL.fullmatch(question)
    prior_user = _PRIOR_USER.fullmatch(question)
    recap = _RECAP.fullmatch(question)
    if not (match or prior_user or recap):
        return None

    if conversation_id:
        turns = [(item.role, item.text)
                 for item in reversed(memory.history(conversation_id, limit=24))
                 if not (item.role == "lia" and item.details and
                         'Intent: reply_recall' in item.details)]
    else:
        turns = [("lia", context.get("last_reply", "")),
                 ("user", context.get("last_user_text", ""))]

    if match:
        topic = match[1]
        terms = set(re.findall(r"[^\W_]+", topic)) if topic else set()
        for role, text in turns:
            if role == "lia" and text and terms <= set(re.findall(r"[^\W_]+", normalize(text))):
                return ("I said:\n\n" + _quote(text), "reply_recall", "en", context.get("dialogue"))
    elif prior_user:
        text = next((text for role, text in turns if role == "user" and text), "")
        if text:
            return ("You said:\n\n" + _quote(text), "reply_recall", "en", context.get("dialogue"))
    else:
        human = next((text for role, text in turns if role == "user" and text), "")
        assistant = next((text for role, text in turns if role == "lia" and text), "")
        if human and assistant:
            text = f"Your last message was:\n\n{_quote(human, 450)}\n\nI replied:\n\n{_quote(assistant, 850)}"
            return text, "reply_recall", "en", context.get("dialogue")

    return ("I can’t find that in the recent messages in this chat. Which reply or topic did you mean?",
            "reply_missing", "en", context.get("dialogue"))
