"""Shared Unicode text normalization helpers for ASHA Voice Copilot evals."""

import re
import unicodedata


def normalise(text: str) -> str:
    """
    Lowercase, NFC-normalise, strip punctuation, collapse whitespace.
    Handles Malayalam, Devanagari, Tamil, Kannada, Telugu, Bengali scripts
    alongside Latin/English mixed text.
    """
    text = unicodedata.normalize("NFC", text)
    text = text.lower()
    cleaned = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat.startswith(("L", "M", "N")) or ch in (" ", "."):
            cleaned.append(ch)
        else:
            cleaned.append(" ")
    separated = re.sub(r"(?<=\d)(?=(?:mmhg|kg|mg|g)\b)", " ", "".join(cleaned))
    return " ".join(separated.split())


def token_pattern(token: str) -> str:
    """Match a standalone normalized phrase, preserving decimal boundaries."""
    value = normalise(token)
    if not value:
        return r"(?!)"
    return rf"(?<!\w)(?<!\d\.){re.escape(value)}(?!\w|\.\d)"
