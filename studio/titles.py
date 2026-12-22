"""Validate optional local-model titles before they enter the edit."""
import re

_URL = re.compile(r"(?i)\b(?:https?://|www\.)|[\w.+-]+@[\w.-]+\.[a-z]{2,}")
_DIGITS = re.compile(r"\d+")


def _clean(value, limit, allowed_numbers, words=None):
    if not isinstance(value, str) or any(ord(c) < 32 and c not in "\t\n\r" for c in value):
        return None
    text = " ".join(value.split())
    if not text or len(text) > limit or _URL.search(text):
        return None
    if words is not None and len(text.split()) > words:
        return None
    if any(n not in allowed_numbers for n in _DIGITS.findall(text)):
        return None
    return text


def transcript_text(analyses, limit=25):
    result = []
    for analysis in analyses or ():
        if not isinstance(analysis, dict) or not isinstance(analysis.get("sents"), list):
            continue
        for sentence in analysis["sents"]:
            text = sentence.get("text") if isinstance(sentence, dict) else None
            if isinstance(text, str) and text.strip():
                result.append(text[:180])
                if len(result) >= limit:
                    return result
    return result


def validate(reply, subject, spoken):
    """Keep independently valid fields. Numeric claims need subject or transcript text."""
    if not isinstance(reply, dict):
        return {}
    evidence = " ".join([str(subject or "")] + [str(s) for s in spoken])
    allowed_numbers = set(_DIGITS.findall(evidence))
    result = {}
    intro = _clean(reply.get("intro_words"), 40, allowed_numbers, words=4)
    title = _clean(reply.get("title"), 80, allowed_numbers)
    if intro:
        result["intro_words"] = intro
    if title:
        result["title"] = title
    tags = reply.get("hashtags")
    if isinstance(tags, list):
        valid, seen = [], set()
        for item in tags[:24]:
            if not isinstance(item, str):
                continue
            tag = item.strip().lstrip("#")
            if (not re.fullmatch(r"\w{1,30}", tag) or
                    any(n not in allowed_numbers for n in _DIGITS.findall(tag)) or tag.casefold() in seen):
                continue
            valid.append("#" + tag)
            seen.add(tag.casefold())
            if len(valid) == 6:
                break
        if valid:
            result["hashtags"] = valid
    return result
