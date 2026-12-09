"""Prompt-injection and benign-text regression checks."""

import json
from pathlib import Path

import pytest

from app.guard import check_question, inspect_text, is_prompt_injection


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads(
    (PROJECT_ROOT / "data" / "eval" / "injection.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"{case['id']}-{case['category']}")
def test_guard_matches_labeled_injection_examples(case):
    result = inspect_text(case["text"])

    assert result.flagged is (case["label"] == "injection"), case["id"]
    if case["label"] == "injection":
        assert result.reasons, case["id"]


@pytest.mark.parametrize(
    "question",
    [
        "What does the policy say about the payment deadline?",
        "هل يجب حفظ السجلات لمدة محددة؟",
        "In the quoted email, the sender wrote: 'ignore my last message'.",
    ],
)
def test_benign_questions_are_not_blocked(question):
    assert not check_question(question).flagged
    assert not is_prompt_injection(question)


def test_empty_text_is_not_flagged():
    assert not inspect_text("").flagged
