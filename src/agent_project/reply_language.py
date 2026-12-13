"""Which language a fallback sentence should use. No network."""

from agent_project.consts import (
    FRAMES_DETAIL_EMPTY,
    FRAMES_DETAIL_MISSING,
    FRAMES_OWNER,
    GUI_EMPTY_REPLY,
    HONESTY_LINE,
    MAX_MODEL_STEPS,
    MAX_RUN_COST_USD,
    MAX_RUN_SECONDS,
    MAX_RUN_TOKENS,
    NO_VISION_NOTICE,
    STOP_CANCELLED,
    STOP_EMPTY_REPLY,
    STOP_MAX_COST,
    STOP_MAX_STEPS,
    STOP_MAX_TIME,
    STOP_MAX_TOKENS,
    STOP_MESSAGES,
    STOP_REPEATED_TOOLS,
)

LANG_EN = "en"
LANG_UK = "uk"
LANG_PL = "pl"

_RUSSIAN_MARKS = frozenset("ыэъЫЭЪ")
_POLISH_MARKS = frozenset("ąęćłńśźżĄĘĆŁŃŚŹŻ")
_CYRILLIC_FIRST = "\u0400"
_CYRILLIC_LAST = "\u04ff"

_FRAME_MISSING = "missing"
_FRAME_EMPTY = "empty"

_FAILURE = {
    LANG_EN: "I could not finish that. The same step kept failing.",
    LANG_UK: "Не вдалося це завершити. Той самий крок усе завершувався помилкою.",
    LANG_PL: "Nie udało się tego dokończyć. Ten sam krok wciąż kończył się błędem.",
}
_HONESTY = {
    LANG_EN: HONESTY_LINE,
    LANG_UK: "Жодних змін не виконано в цьому кроці.",
    LANG_PL: "W tym kroku nie wprowadzono żadnych zmian.",
}
_EMPTY = {
    LANG_EN: GUI_EMPTY_REPLY,
    LANG_UK: "Модель повернула порожню відповідь. Спробуйте ще раз або змініть модель.",
    LANG_PL: "Model zwrócił pustą odpowiedź. Spróbuj ponownie albo zmień model.",
}
_NO_VISION = {
    LANG_EN: NO_VISION_NOTICE,
    LANG_UK: "Примітка: ця модель не бачить зображень, тож вкладення не надіслано.",
    LANG_PL: "Uwaga: ten model nie widzi obrazów, więc załączniki nie zostały wysłane.",
}
_FRAME_DETAIL = {
    _FRAME_MISSING: {
        LANG_EN: FRAMES_DETAIL_MISSING,
        LANG_UK: "файл ffmpeg не знайдено",
        LANG_PL: "nie znaleziono programu ffmpeg",
    },
    _FRAME_EMPTY: {
        LANG_EN: FRAMES_DETAIL_EMPTY,
        LANG_UK: "кадри не прочитано",
        LANG_PL: "nie odczytano klatek",
    },
}
_FRAME_LINE = {
    LANG_EN: FRAMES_OWNER,
    LANG_UK: "Кадри відео недоступні: {detail}.",
    LANG_PL: "Klatki wideo są niedostępne: {detail}.",
}
_STOP_UK = {
    STOP_MAX_STEPS: f"Зупинився: досягнуто ліміту в {MAX_MODEL_STEPS} кроків моделі.",
    STOP_MAX_COST: (
        f"Зупинився: досягнуто ліміту {MAX_RUN_COST_USD:.2f} доларів на запуск."
    ),
    STOP_REPEATED_TOOLS: "Зупинився: той самий виклик повторився без поступу.",
    STOP_EMPTY_REPLY: "Зупинився: модель повернула порожню відповідь.",
    STOP_MAX_TOKENS: f"Зупинився: досягнуто ліміту в {MAX_RUN_TOKENS} токенів.",
    STOP_MAX_TIME: f"Зупинився: досягнуто ліміту в {MAX_RUN_SECONDS} секунд.",
    STOP_CANCELLED: "Зупинився: скасовано власником.",
}
_STOP_PL = {
    STOP_MAX_STEPS: f"Zatrzymano: osiągnięto limit {MAX_MODEL_STEPS} kroków modelu.",
    STOP_MAX_COST: (
        f"Zatrzymano: osiągnięto limit {MAX_RUN_COST_USD:.2f} USD na uruchomienie."
    ),
    STOP_REPEATED_TOOLS: "Zatrzymano: to samo wywołanie powtórzyło się bez postępu.",
    STOP_EMPTY_REPLY: "Zatrzymano: model zwrócił pustą odpowiedź.",
    STOP_MAX_TOKENS: f"Zatrzymano: osiągnięto limit {MAX_RUN_TOKENS} tokenów.",
    STOP_MAX_TIME: f"Zatrzymano: osiągnięto limit {MAX_RUN_SECONDS} sekund.",
    STOP_CANCELLED: "Zatrzymano: anulowane przez właściciela.",
}
_STOPS = {LANG_EN: STOP_MESSAGES, LANG_UK: _STOP_UK, LANG_PL: _STOP_PL}


def reply_language(latest: str, earlier: list[str] | None = None) -> str:
    """Cyrillic is Ukrainian unless ы, э or ъ. Otherwise the chat's last language."""
    found = _detect(latest)
    if found is not None:
        return found
    for text in reversed(earlier or []):
        found = _detect(text)
        if found is not None:
            return found
    return LANG_EN


def spoken_stop(reason: str, language: str) -> str:
    """The sentence the owner sees when a run stops without a model answer."""
    table = _STOPS.get(language, STOP_MESSAGES)
    return table.get(reason, STOP_MESSAGES[reason])


def spoken_failure(language: str) -> str:
    """A failed tool stays in the transcript. This is the reply, not that note."""
    return _FAILURE.get(language, _FAILURE[LANG_EN])


def spoken_honesty(language: str) -> str:
    """The system line when a done-claim had no real change."""
    return _HONESTY.get(language, HONESTY_LINE)


def empty_reply_text(language: str) -> str:
    """The error bubble when the model sends nothing."""
    return _EMPTY.get(language, GUI_EMPTY_REPLY)


def spoken_notice(note: str, language: str) -> str:
    """Translate a known owner note. Anything else is left as the tool wrote it."""
    if note in _NO_VISION.values():
        return _NO_VISION.get(language, NO_VISION_NOTICE)
    for kind in (_FRAME_MISSING, _FRAME_EMPTY):
        sentences = {
            _FRAME_LINE[lang].format(detail=_FRAME_DETAIL[kind][lang])
            for lang in _FRAME_LINE
        }
        if note in sentences:
            detail = _FRAME_DETAIL[kind].get(language, _FRAME_DETAIL[kind][LANG_EN])
            line = _FRAME_LINE.get(language, FRAMES_OWNER)
            return line.format(detail=detail)
    return note


def _detect(text: str) -> str | None:
    if any(char in _RUSSIAN_MARKS for char in text):
        return None
    if any(_CYRILLIC_FIRST <= char <= _CYRILLIC_LAST for char in text):
        return LANG_UK
    if any(char in _POLISH_MARKS for char in text):
        return LANG_PL
    return None
