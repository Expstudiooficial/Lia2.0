"""Inspection of recorded PI operations."""
import json


def inspect_response(response, message: str = "") -> str:
    """Explain how the last answer was produced (no black box)."""
    if response is None:
        return "No answer yet in this session. Ask something first."
    lines = ["Answer inspector"]
    if message:
        lines.append(f"Question: {message}")
    lines += [f"Intent: {response.intent}",
              f"Reasoning effort: {response.effort.value}",
              f"Confidence: {response.confidence:.0%}"]
    if response.template_ids:
        lines.append("Templates used: " + ", ".join(response.template_ids))
    else:
        lines.append("Templates used: none (knowledge/rules/computation)")
    if response.corrections:
        lines.append("Typo corrections: " + ", ".join(
            f"{k} → {v}" for k, v in response.corrections.items()))
    if response.trace:
        lines.append("Recorded steps:\n" + "\n".join(f"{i}. {step}" for i, step in enumerate(response.trace, 1)))
    return "\n".join(lines)


def encode_message_details(label: str, text: str) -> str:
    return json.dumps([label, text[:7_000]], ensure_ascii=False)


def decode_message_details(details: str) -> tuple[str, str] | None:
    if not details:
        return None
    try:
        label, text = json.loads(details)
    except (ValueError, TypeError):
        return None
    if label in ("Reasoning", "Sources") and isinstance(text, str):
        return label, text
    return None
