"""topic_signature + bump sign.

Signature: hash from 3-5 meaningful tokens in task title/summary. Формула
заморожена под Sprint 4: выкидываем слова ≤ 2 букв, берём первые 5
токенов после очистки, sha1[:16].
"""
from __future__ import annotations

import hashlib
import re


_STOP = {
    "нужно", "надо", "можно", "было", "были", "будет",
    "для", "при", "без", "нет", "как", "что", "это",
    "в", "к", "с", "у", "на", "от", "по", "и", "ли", "же",
}


def topic_signature_from(text: str | None) -> str | None:
    if not text:
        return None
    cleaned = re.sub(r"[^0-9A-Za-zА-Яа-яЁё\s]", " ", text).lower()
    tokens = [t for t in cleaned.split() if len(t) >= 3 and t not in _STOP]
    if not tokens:
        return None
    key = "_".join(tokens[:5])
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
