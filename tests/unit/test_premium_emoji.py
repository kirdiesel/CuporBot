"""Смоук на реестр премиум-эмодзи (SPEC §4.5)."""
from __future__ import annotations

import re

from app.bot.premium_emoji import EID, pe


def test_pe_wraps_in_tg_emoji_tag() -> None:
    rendered = pe(EID.CHECK)
    assert re.fullmatch(rf'<tg-emoji emoji-id="{EID.CHECK}">.+</tg-emoji>', rendered)


def test_every_eid_has_fallback() -> None:
    from app.bot.premium_emoji import _FALLBACKS

    for name in dir(EID):
        if name.startswith("_"):
            continue
        value = getattr(EID, name)
        if not isinstance(value, str) or not value.isdigit():
            continue
        assert value in _FALLBACKS, f"EID.{name} не имеет fallback-эмодзи"


def test_new_v3_emojis_present() -> None:
    # Три ID, которых не было в v2 (см. аудит)
    for eid in (EID.CRYPTOBOT, EID.ADD_TEXT, EID.RATIO):
        assert eid and eid.isdigit()
