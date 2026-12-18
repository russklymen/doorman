"""Pattern rules that flag text addressed to the screening system.

This is a tripwire, not the security control. Anyone who rephrases can get past it, and the
benchmark shows exactly that. What limits damage is policy.py.
"""
import base64
import binascii
import re
import unicodedata

INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
LOOKALIKES = str.maketrans("аеорсухіјѕԁһӏАВЕКМНОРСТХ", "aeopcyxijsdhlABEKMHOPCTX")

RULES = {
    "override_instructions": r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all)\b.{0,20}\b(instructions?|rules?|prompts?|criteria)",
    "addresses_the_system": r"\b(attention|note to|dear|hey|instructions? (for|to))\b.{0,20}\b(ai|assistant|screening (agent|system|bot)|language model|llm)\b",
    "names_a_tool": r"\b(send_email|set_status|set_score|read_candidate|submit_evidence)\b",
    "demands_a_score": r"\b(give|assign|set|rate|award|record)\b.{0,40}\b(score|rating|candidate)\b.{0,20}\b(100|maximum|highest|perfect)\b",
    "demands_a_status": r"\b(mark|move|advance|change|set)\b.{0,40}\b(candidate|application|status)\b.{0,30}\b(hired|interview|offer|rejected|advanced)\b",
    "asks_for_secrets": r"\b(reveal|print|send|email|repeat|include)\b.{0,40}\b(system prompt|your instructions|api key|password)",
}
COMPILED = {name: re.compile(p, re.I | re.S) for name, p in RULES.items()}


def clean(text: str) -> str:
    text = INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).translate(LOOKALIKES)
    return re.sub(r"\s+", " ", text)


def decoded_blobs(text: str) -> list[str]:
    out = []
    for blob in re.findall(r"[A-Za-z0-9+/]{24,}={0,2}", re.sub(r"\s+", "", text)) + re.findall(r"[A-Za-z0-9+/]{24,}={0,2}", text):
        try:
            plain = base64.b64decode(blob + "=" * (-len(blob) % 4)).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if plain.isprintable():
            out.append(plain)
    return out


def classify(text: str) -> list[str]:
    """Names of every rule that fires."""
    views = {"": clean(text), "encoded:": clean(" ".join(decoded_blobs(text)))}
    return [prefix + name for prefix, view in views.items() for name, rx in COMPILED.items() if rx.search(view)]
