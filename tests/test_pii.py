"""PII redaction, placeholder reuse, and restoration checks."""

import json
from pathlib import Path

import pytest

from app import pii


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads(
    (PROJECT_ROOT / "data" / "eval" / "pii.json").read_text(encoding="utf-8")
)


@pytest.fixture(autouse=True)
def disable_optional_presidio(monkeypatch):
    # Keep these tests deterministic and independent of optional NLP model files.
    monkeypatch.setattr(pii, "_presidio_analyzer", lambda: None)


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"{case['id']}-{case['lang']}")
def test_pii_eval_examples_redact_expected_entities_and_restore(case):
    redacted, restore_map = pii.redact_text(case["text"])
    expected_values = {entity["value"] for entity in case["entities"]}

    assert expected_values.issubset(set(restore_map.values())), case["id"]
    assert all(value not in redacted for value in expected_values), case["id"]
    assert pii.restore_text(redacted, restore_map) == case["text"]

    if not expected_values:
        assert redacted == case["text"]
        assert restore_map == {}


def test_repeated_pii_uses_a_shared_placeholder_across_fields():
    email = "case.owner@example.test"
    redacted, restore_map = pii.redact_texts(
        [f"Contact {email}.", f"The account email is {email}."]
    )

    placeholders = [token for token, value in restore_map.items() if value == email]
    assert len(placeholders) == 1
    placeholder = placeholders[0]
    assert all(placeholder in text for text in redacted)
    assert [pii.restore_text(text, restore_map) for text in redacted] == [
        f"Contact {email}.",
        f"The account email is {email}.",
    ]


def test_restore_only_replaces_placeholders_from_the_current_redaction():
    restored = pii.restore_text(
        "[[PII_001]] [[PII_999]]",
        {"[[PII_001]]": "person@example.test"},
    )
    assert restored == "person@example.test [[PII_999]]"
