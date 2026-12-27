"""PII guardrail: find personal data and swap it for placeholders BEFORE text
reaches an LLM, a log, or a trace. Regex-based, so it has known limits
(names, street addresses, and non-US phone formats are NOT caught)."""
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
PHONE = re.compile(r"(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)")
SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")


def luhn_ok(num: str) -> bool:
    digits = [int(c) for c in num if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def mask_pii(text: str) -> tuple[str, dict]:
    """Returns (masked_text, counts). Order IDs like A1001 are NOT personal data."""
    found = {"CARD": 0, "EMAIL": 0, "SSN": 0, "PHONE": 0}

    def card_sub(m):
        if luhn_ok(m.group()):
            found["CARD"] += 1
            return "[CARD]"
        return m.group()

    text = CARD.sub(card_sub, text)            # cards first so the phone regex can't eat them
    for label, pattern in (("EMAIL", EMAIL), ("SSN", SSN), ("PHONE", PHONE)):
        text, n = pattern.subn(f"[{label}]", text)
        found[label] += n
    return text, found


def mask_obj(obj):
    """Mask every string inside nested dicts/lists (used before writing traces)."""
    if isinstance(obj, str):
        return mask_pii(obj)[0]
    if isinstance(obj, dict):
        return {k: mask_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [mask_obj(v) for v in obj]
    return obj
