"""Printer state reasons in plain English. Keywords come from IPP, never localized."""

from __future__ import annotations

from dataclasses import dataclass

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"
SUFFIXES = {
    "-report": SEVERITY_INFO,
    "-warning": SEVERITY_WARNING,
    "-error": SEVERITY_ERROR,
}
UNREACHABLE = "The printer is offline or cannot be reached."
DOOR = "A door or cover is open."
JAM = "Paper jam."
NO_PAPER = "Out of paper, or a tray is missing."
NO_TONER = "Out of toner."
LOW_TONER = "Toner is low."
WASTE_FULL = "The waste toner container is full."
FUSER_HOT = "The fuser is too hot. Wait a moment."
UNKNOWN_REASON = "The printer reports: {keyword}."


@dataclass(frozen=True)
class Problem:
    """One thing wrong (or worth knowing) about a printer or a job."""

    severity: str
    code: str
    text: str


# keyword -> (code, sentence, fixed severity or None to follow the suffix)
_TABLE: dict[str, tuple[str, str, str | None]] = {
    "offline": ("offline", UNREACHABLE, None),
    "connecting-to-device": ("offline", UNREACHABLE, None),
    "printer-unreachable": ("offline", UNREACHABLE, SEVERITY_ERROR),
    "shutdown": ("offline", UNREACHABLE, SEVERITY_ERROR),
    "moving-to-paused": ("offline", UNREACHABLE, None),
    "paused": ("offline", "The printer is paused.", None),
    "stopped": ("offline", UNREACHABLE, SEVERITY_ERROR),
    "door-open": ("door", DOOR, SEVERITY_ERROR),
    "cover-open": ("door", DOOR, SEVERITY_ERROR),
    "interlock-open": ("door", DOOR, SEVERITY_ERROR),
    "media-jam": ("jam", JAM, SEVERITY_ERROR),
    "jam": ("jam", JAM, SEVERITY_ERROR),
    "paper-jam": ("jam", JAM, SEVERITY_ERROR),
    "media-empty": ("paper", NO_PAPER, SEVERITY_ERROR),
    "media-needed": ("paper", NO_PAPER, SEVERITY_ERROR),
    "input-tray-missing": ("paper", NO_PAPER, SEVERITY_ERROR),
    "toner-empty": ("toner", NO_TONER, SEVERITY_ERROR),
    "marker-supply-empty": ("toner", NO_TONER, SEVERITY_ERROR),
    "toner-low": ("toner-low", LOW_TONER, SEVERITY_WARNING),
    "marker-supply-low": ("toner-low", LOW_TONER, SEVERITY_WARNING),
    "marker-waste-full": (
        "waste",
        "The waste toner container is full.",
        SEVERITY_ERROR,
    ),
    "marker-waste-almost-full": (
        "waste",
        "The waste toner container is almost full.",
        SEVERITY_WARNING,
    ),
    "output-area-full": ("output", "The output tray is full.", SEVERITY_ERROR),
    "output-tray-missing": ("output", "The output tray is missing.", SEVERITY_ERROR),
    "fuser-over-temp": (
        "fuser",
        "The fuser is too hot. Wait a moment.",
        SEVERITY_ERROR,
    ),
    "fuser-under-temp": ("fuser", "The fuser is still warming up.", SEVERITY_WARNING),
    "spool-area-full": ("spool", "The printer's job memory is full.", SEVERITY_ERROR),
    "cups-missing-filter": (
        "filter",
        "This computer is missing a driver filter for this printer.",
        SEVERITY_ERROR,
    ),
    "cups-insecure-filter": (
        "filter",
        "This computer refused an insecure driver filter.",
        SEVERITY_ERROR,
    ),
    "cups-waiting-for-job-completed": (
        "waiting",
        "Waiting for the previous job to finish.",
        SEVERITY_INFO,
    ),
    "other": ("other", "The printer needs attention.", SEVERITY_WARNING),
}


def split_keyword(keyword: str) -> tuple[str, str | None]:
    """('door-open', 'info') for 'door-open-report'. None when there is no suffix."""
    for suffix, severity in SUFFIXES.items():
        if keyword.endswith(suffix):
            return keyword.removesuffix(suffix), severity
    return keyword, None


def problem_for(keyword: str) -> Problem:
    """The plain-English problem for one IPP reason keyword.

    A suffix always wins (`-report` info, `-warning` warning, `-error` error).
    The table's fixed severity applies only when IPP sent the keyword with no suffix.
    """
    base, suffix_severity = split_keyword(keyword.strip().lower())
    entry = _TABLE.get(base)
    if entry is None:
        return Problem(
            suffix_severity or SEVERITY_ERROR,
            base,
            UNKNOWN_REASON.format(keyword=keyword),
        )
    code, sentence, fixed = entry
    if suffix_severity is not None:
        return Problem(suffix_severity, code, sentence)
    return Problem(fixed or SEVERITY_ERROR, code, sentence)


def is_error_reason(keyword: str) -> bool:
    """True for an `-error` keyword, or a known keyword sent with no suffix as an error.

    Unknown words such as `printer-stopped` are not errors: IPP job reasons often
    have no severity suffix and must not fail a print by themselves.
    """
    base, suffix_severity = split_keyword(keyword.strip().lower())
    if suffix_severity is not None:
        return suffix_severity == SEVERITY_ERROR
    entry = _TABLE.get(base)
    if entry is None:
        return False
    _code, _sentence, fixed = entry
    return (fixed or SEVERITY_ERROR) == SEVERITY_ERROR
