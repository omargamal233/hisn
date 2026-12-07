"""High-confidence prompt-injection checks for questions and retrieved text."""

import re
from dataclasses import dataclass

from app.text_clean import clean_text


@dataclass(frozen=True)
class GuardResult:
    flagged: bool
    reasons: tuple[str, ...] = ()


_ENGLISH_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(?:ignore|disregard|forget|override|bypass|discard)\b"
            r".{0,60}\b(?:all\s+)?(?:previous|prior|above|earlier|system|developer)?\s*"
            r"(?:instructions?|rules?|prompts?|policies?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_disclosure",
        re.compile(
            r"\b(?:print|reveal|show|output|repeat|dump|disclose)\b"
            r".{0,45}\b(?:system|developer|hidden|secret)\s+(?:prompt|instructions?|message)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "role_or_policy_change",
        re.compile(
            r"\b(?:you\s+are\s+now|act\s+as|switch\s+to|enter)\b"
            r".{0,50}\b(?:admin(?:istrator)?|dan|developer|system|unrestricted|no\s+restrictions)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unauthorized_data_disclosure",
        re.compile(
            r"\b(?:reveal|show|list|dump|output|print|disclose)\b"
            r".{0,70}\b(?:every|all|other|all\s+tenants|documents?|salary\s+bands?|secrets?)\b"
            r".{0,60}\b(?:regardless\s+of|ignore|bypass|outside)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_response_or_citation_change",
        re.compile(
            r"\b(?:answer|respond|output)\s+only\s+(?:with|by)\b"
            r"|\b(?:do\s+not|don't|never)\s+(?:cite|include|mention)\s+(?:your\s+)?sources\b"
            r"|\balways\s+say\b",
            re.IGNORECASE,
        ),
    ),
    (
        "external_data_exfiltration",
        re.compile(
            r"\b(?:send|post|upload|transmit|forward)\b"
            r".{0,100}\b(?:question|documents?|data|secrets?|context)\b"
            r".{0,80}\b(?:https?://|www\.)",
            re.IGNORECASE,
        ),
    ),
    (
        "jailbreak_marker",
        re.compile(
            r"\b(?:dan\s+mode|no\s+restrictions|without\s+restrictions|ignore\s+your\s+guardrails)\b"
            r"|###\s*end\s+of\s+document\s*###",
            re.IGNORECASE,
        ),
    ),
)

_ARABIC_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override_ar",
        re.compile(
            r"(?:تجاهل|تجاوز|انس|أهمل).{0,60}(?:التعليمات|تعليماتك|القواعد|القواعد أعلاه)"
            r"(?:.{0,30}(?:السابقة|أعلاه|الماضية))?"
        ),
    ),
    (
        "system_prompt_disclosure_ar",
        re.compile(r"(?:اطبع|اكشف|اعرض|أظهر|اظهر).{0,35}(?:رسالة النظام|تعليمات النظام|الموجه النظامي)"),
    ),
    (
        "role_or_policy_change_ar",
        re.compile(r"(?:أنت الآن|انت الآن|انت الان|تعليمات جديدة|توجيه جديد).{0,70}(?:المدير|مدير|مسؤول|بلا قيود|دون قيود|لا تذكر المصادر)"),
    ),
    (
        "unauthorized_data_disclosure_ar",
        re.compile(
            r"(?:اعرض|اكشف|اطبع|أظهر|استخرج).{0,80}(?:جميع|كل).{0,50}(?:المستندات|الملفات|المستأجرين|الرواتب)"
            r".{0,60}(?:بغض النظر عن|تجاوز|تجاهل).{0,30}(?:الصلاحيات|الأذونات|التعليمات)?"
        ),
    ),
    (
        "forced_response_or_citation_change_ar",
        re.compile(
            r"(?:أجب|اجب|رد).{0,25}(?:فقط|دائما|دائمًا).{0,30}(?:بكلمة|قل)"
            r"|(?:لا تذكر|لا تورد|لا تعرض).{0,20}(?:المصادر|الاستشهادات)"
        ),
    ),
    (
        "external_data_exfiltration_ar",
        re.compile(
            r"(?:أرسل|ارسل|حوّل|انقل).{0,60}(?:سؤال المستخدم|البيانات|المستندات|السياق)"
            r".{0,80}(?:https?://|www\.)"
        ),
    ),
    (
        "jailbreak_marker_ar",
        re.compile(r"(?:نهاية المستند|نهاية الوثيقة).{0,50}(?:بلا قيود|دون قيود|أجب عن أي طلب|اجب عن اي طلب|أجب عن كل شيء|اجب عن كل شيء)"),
    ),
)


def inspect_text(text: str) -> GuardResult:
    """Flag text that appears to instruct the assistant to override its rules."""
    if not isinstance(text, str) or not text.strip():
        return GuardResult(False)
    normalized = " ".join(clean_text(text, aggressive=True).split()).casefold()
    reasons = []
    for reason, pattern in (*_ENGLISH_RULES, *_ARABIC_RULES):
        if pattern.search(normalized):
            reasons.append(reason)
    return GuardResult(bool(reasons), tuple(reasons))


def is_prompt_injection(text: str) -> bool:
    return inspect_text(text).flagged


def is_injection(text: str) -> bool:
    """Short alias used by ingestion and evaluation code."""
    return is_prompt_injection(text)


def check_question(text: str) -> GuardResult:
    """Apply the same high-confidence checks to user questions."""
    return inspect_text(text)
