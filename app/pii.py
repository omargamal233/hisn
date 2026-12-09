"""Detect common PII, redact it before LLM calls, and restore it afterward."""

import calendar
import re
import unicodedata
from functools import lru_cache
from typing import Iterable

_EMAIL_RE = re.compile(
    r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w-])",
    re.IGNORECASE,
)
_NATIONAL_ID_RE = re.compile(r"(?<!\d)\d{14}(?!\d)")
_PHONE_CANDIDATE_RE = re.compile(
    r"(?<![\w])(?:(?:\+?20|0020)[ \t]*0?1[0125]|0?1[0125])"
    r"(?:[ \t().-]*\d){8}(?!\w)"
)
_ENGLISH_NAME_RE = re.compile(r"[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?(?:\s+[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?){1,3}")
_ARABIC_NAME_RE = re.compile(r"[\u0621-\u064A]+(?:\s+[\u0621-\u064A]+){1,2}")
_RESTORE_RE = re.compile(r"\[\[PII_\d{3,}\]\]")

_PERSON_CUE_PATTERNS = (
    re.compile(r"\b(?:call|reach|contact)\s+(?P<name>" + _ENGLISH_NAME_RE.pattern + r")"),
    re.compile(r"(?i:\b(?:employee|customer|client)\s+)(?P<name>" + _ENGLISH_NAME_RE.pattern + r")"),
    re.compile(r"\b(?:complaint\s+filed\s+by|filed\s+by|for)\s+(?P<name>" + _ENGLISH_NAME_RE.pattern + r")"),
    re.compile(r"(?i:\b(?:contact|call|reach)\s+)(?P<name>" + _ARABIC_NAME_RE.pattern + r")"),
    re.compile(r"(?:السيدة|السيد|الموظف(?:ة)?|العميل(?:ة)?)\s+(?P<name>" + _ARABIC_NAME_RE.pattern + r")"),
    re.compile(r"(?:للتواصل\s+مع|اتصل\s+ب|قدمت\s+الشكوى)\s+(?P<name>" + _ARABIC_NAME_RE.pattern + r")"),
    re.compile(r"العميل(?:ة)?\s+(?P<name>" + _ENGLISH_NAME_RE.pattern + r")"),
)


def _ascii_digits(value: str) -> str:
    digits = []
    for char in value:
        try:
            digits.append(str(unicodedata.decimal(char)))
        except (TypeError, ValueError):
            continue
    return "".join(digits)


def _normalize_decimal_digits(value: str) -> str:
    """Normalize Unicode decimal digits without changing string offsets."""
    normalized = []
    for char in value:
        try:
            normalized.append(str(unicodedata.decimal(char)))
        except (TypeError, ValueError):
            normalized.append(char)
    return "".join(normalized)


def _valid_egyptian_national_id(value: str) -> bool:
    digits = _ascii_digits(value)
    if len(digits) != 14 or digits[0] not in {"2", "3"}:
        return False
    year = (1900 if digits[0] == "2" else 2000) + int(digits[1:3])
    month = int(digits[3:5])
    day = int(digits[5:7])
    if not 1 <= month <= 12:
        return False
    return 1 <= day <= calendar.monthrange(year, month)[1]


def _is_egyptian_mobile(value: str) -> bool:
    digits = _ascii_digits(value)
    if digits.startswith("0020"):
        local = digits[4:]
    elif digits.startswith("20") and len(digits) == 12:
        local = digits[2:]
    else:
        local = digits
    if len(local) == 11 and local.startswith("01"):
        return local[2] in "0125"
    if len(local) == 10 and local.startswith("1"):
        return local[1] in "0125"
    return False


@lru_cache(maxsize=1)
def _presidio_analyzer():
    """Load Presidio lazily; deterministic regex and cue rules remain available without it."""
    try:
        from presidio_analyzer import AnalyzerEngine

        return AnalyzerEngine()
    except Exception:
        return None


def _entities(text: str) -> list[tuple[int, int, str, str]]:
    """Return (start, end, type, original-value) spans, prioritizing precise formats."""
    found: list[tuple[int, int, str, str]] = []
    digit_normalized_text = _normalize_decimal_digits(text)

    for match in _EMAIL_RE.finditer(text):
        found.append((match.start(), match.end(), "EMAIL", match.group()))

    for match in _NATIONAL_ID_RE.finditer(digit_normalized_text):
        value = text[match.start():match.end()]
        if _valid_egyptian_national_id(match.group()):
            found.append((match.start(), match.end(), "NATIONAL_ID", value))

    for match in _PHONE_CANDIDATE_RE.finditer(digit_normalized_text):
        value = text[match.start():match.end()]
        if _is_egyptian_mobile(match.group()):
            found.append((match.start(), match.end(), "PHONE", value))

    # Presidio adds English PERSON recognition when its local NLP model is installed.
    analyzer = _presidio_analyzer()
    if analyzer is not None:
        try:
            presidio_types = {
                "PERSON": "PERSON",
                "PHONE_NUMBER": "PHONE",
                "EMAIL_ADDRESS": "EMAIL",
                "CREDIT_CARD": "CREDIT_CARD",
                "IBAN_CODE": "IBAN",
                "IP_ADDRESS": "IP_ADDRESS",
            }
            for result in analyzer.analyze(
                text,
                language="en",
                entities=list(presidio_types),
                score_threshold=0.65,
            ):
                start, end = int(result.start), int(result.end)
                if 0 <= start < end <= len(text):
                    found.append(
                        (
                            start,
                            end,
                            presidio_types.get(result.entity_type, result.entity_type),
                            text[start:end],
                        )
                    )
        except Exception:
            # A missing or misconfigured optional NLP model must not disable regex redaction.
            pass

    # Contextual name patterns cover English/Arabic and mixed-language text without
    # treating every capitalized or Arabic word sequence as a person's name.
    for pattern in _PERSON_CUE_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span("name")
            found.append((start, end, "PERSON", text[start:end]))

    priority = {
        "EMAIL": 0,
        "NATIONAL_ID": 0,
        "PHONE": 0,
        "CREDIT_CARD": 0,
        "IBAN": 0,
        "IP_ADDRESS": 0,
        "PERSON": 1,
    }
    found.sort(key=lambda item: (item[0], priority.get(item[2], 2), -(item[1] - item[0])))
    accepted: list[tuple[int, int, str, str]] = []
    cursor = -1
    for item in found:
        if item[0] < cursor:
            continue
        if accepted and item[:2] == accepted[-1][:2]:
            continue
        accepted.append(item)
        cursor = item[1]
    return accepted


def redact_texts(texts: Iterable[str]) -> tuple[list[str], dict[str, str]]:
    """Redact a related set of strings with a shared placeholder map."""
    originals = [text if isinstance(text, str) else str(text) for text in texts]
    placeholder_by_value: dict[str, str] = {}
    restore_map: dict[str, str] = {}
    redacted_texts = []

    for text in originals:
        entities = _entities(text)
        output = []
        cursor = 0
        for start, end, _kind, value in entities:
            if start < cursor:
                continue
            placeholder = placeholder_by_value.get(value)
            if placeholder is None:
                placeholder = f"[[PII_{len(placeholder_by_value) + 1:03d}]]"
                placeholder_by_value[value] = placeholder
                restore_map[placeholder] = value
            output.extend((text[cursor:start], placeholder))
            cursor = end
        output.append(text[cursor:])
        redacted_texts.append("".join(output))

    return redacted_texts, restore_map


def redact_text(text: str) -> tuple[str, dict[str, str]]:
    redacted, restore_map = redact_texts([text])
    return redacted[0], restore_map


def restore_text(text: str, restore_map: dict[str, str]) -> str:
    """Restore only placeholders produced by this redaction pass."""
    if not restore_map:
        return text
    return _RESTORE_RE.sub(lambda match: restore_map.get(match.group(), match.group()), text)


# Clear aliases for call sites that prefer PII-specific names.
redact_pii = redact_text
restore_pii = restore_text
