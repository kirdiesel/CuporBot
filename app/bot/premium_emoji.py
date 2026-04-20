"""Premium emoji registry (see SPEC §4.5).

Usage in messages (HTML parse_mode):
    from app.bot.premium_emoji import EID, pe
    text = f"{pe(EID.CHECK)} Готово"
    # → <tg-emoji emoji-id="5870633910337015697">✅</tg-emoji> Готово

Usage in inline keyboard buttons:
    InlineKeyboardButton(text="Принять", callback_data=..., icon_custom_emoji_id=EID.CHECK)
"""
from __future__ import annotations

from typing import Final


class EID:
    """Emoji ID constants — use with `icon_custom_emoji_id=` and `pe()`."""

    SETTINGS      = "5870982283724328568"   # ⚙
    PROFILE       = "5870994129244131212"   # 👤
    PEOPLE        = "5870772616305839506"   # 👥
    PERSON_OK     = "5891207662678317861"   # 👤✓
    PERSON_X      = "5893192487324880883"   # 👤✗
    FILE          = "5870528606328852614"   # 📁
    SMILE         = "5870764288364252592"   # 🙂
    CHART_UP      = "5870930636742595124"   # 📈
    CHART_BAR     = "5870921681735781843"   # 📊
    HOME          = "5873147866364514353"   # 🏘
    LOCK          = "6037249452824072506"   # 🔒
    UNLOCK        = "6037496202990194718"   # 🔓
    MEGAPHONE     = "6039422865189638057"   # 📣
    CHECK         = "5870633910337015697"   # ✅
    CROSS         = "5870657884844462243"   # ❌
    PENCIL        = "5870676941614354370"   # 🖋
    TRASH         = "5870875489362513438"   # 🗑
    ARROW_DOWN    = "5893057118545646106"   # ◁/◀ back
    PAPERCLIP     = "6039451237743595514"   # 📎
    LINK          = "5769289093221454192"   # 🔗
    INFO          = "6028435952299413210"   # ℹ
    BOT           = "6030400221232501136"   # 🤖
    EYE           = "6037397706505195857"   # 👁
    EYE_HIDDEN    = "6037243349675544634"   # 🙈
    SEND_UP       = "5963103826075456248"   # ⬆
    DOWNLOAD      = "6039802767931871481"   # ⬇
    BELL          = "6039486778597970865"   # 🔔
    GIFT          = "6032644646587338669"   # 🎁
    CLOCK         = "5983150113483134607"   # ⏰
    PARTY         = "6041731551845159060"   # 🎉
    FONT          = "5870801517140775623"   # 🔡
    WRITE         = "5870753782874246579"   # ✍
    PHOTO         = "6035128606563241721"   # 🖼
    PIN           = "6042011682497106307"   # 📍
    WALLET        = "5769126056262898415"   # 👛
    BOX           = "5884479287171485878"   # 📦
    CALENDAR      = "5890937706803894250"   # 📅
    TAG           = "5886285355279193209"   # 🏷
    TIME_PASSED   = "5775896410780079073"   # 🕓
    APPS          = "5778672437122045013"   # 📦
    BRUSH         = "6050679691004612757"   # 🖌
    CODE          = "5940433880585605708"   # </>
    LOADING       = "5345906554510012647"   # 🔄
    MONEY         = "5904462880941545555"   # 🪙
    MONEY_SEND    = "5890848474563352982"   # 🪙→
    MONEY_RECEIVE = "5879814368572478751"   # 🏧
    # Добавлено в v3 из списка пользователя
    CRYPTOBOT     = "5260752406890711732"   # 👾
    ADD_TEXT      = "5771851822897566479"   # 🔡+
    RATIO         = "5778479949572738874"   # ↔


_FALLBACKS: Final[dict[str, str]] = {
    EID.SETTINGS:      "⚙️",
    EID.PROFILE:       "👤",
    EID.PEOPLE:        "👥",
    EID.PERSON_OK:     "👤",
    EID.PERSON_X:      "👤",
    EID.FILE:          "📁",
    EID.SMILE:         "🙂",
    EID.CHART_UP:      "📈",
    EID.CHART_BAR:     "📊",
    EID.HOME:          "🏠",
    EID.LOCK:          "🔒",
    EID.UNLOCK:        "🔓",
    EID.MEGAPHONE:     "📣",
    EID.CHECK:         "✅",
    EID.CROSS:         "❌",
    EID.PENCIL:        "✏️",
    EID.TRASH:         "🗑",
    EID.ARROW_DOWN:    "◁",
    EID.PAPERCLIP:     "📎",
    EID.LINK:          "🔗",
    EID.INFO:          "ℹ️",
    EID.BOT:           "🤖",
    EID.EYE:           "👁",
    EID.EYE_HIDDEN:    "🙈",
    EID.SEND_UP:       "⬆",
    EID.DOWNLOAD:      "⬇",
    EID.BELL:          "🔔",
    EID.GIFT:          "🎁",
    EID.CLOCK:         "⏰",
    EID.PARTY:         "🎉",
    EID.FONT:          "🔡",
    EID.WRITE:         "✍",
    EID.PHOTO:         "🖼",
    EID.PIN:           "📍",
    EID.WALLET:        "👛",
    EID.BOX:           "📦",
    EID.CALENDAR:      "📅",
    EID.TAG:           "🏷",
    EID.TIME_PASSED:   "🕓",
    EID.APPS:          "📦",
    EID.BRUSH:         "🖌",
    EID.CODE:          "🔨",
    EID.LOADING:       "🔄",
    EID.MONEY:         "🪙",
    EID.MONEY_SEND:    "🪙",
    EID.MONEY_RECEIVE: "🏧",
    EID.CRYPTOBOT:     "👾",
    EID.ADD_TEXT:      "🔡",
    EID.RATIO:         "↔",
}


def pe(emoji_id: str, fallback: str | None = None) -> str:
    """Render a `<tg-emoji>` HTML tag.

    Users without Telegram Premium see the `fallback` Unicode.
    """
    fb = fallback or _FALLBACKS.get(emoji_id, "•")
    return f'<tg-emoji emoji-id="{emoji_id}">{fb}</tg-emoji>'
