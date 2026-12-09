"""Tenant/group access-control and leakage regression checks."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import jwt
import pytest

from app import auth, retrieval


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LEAKAGE_CASES = json.loads(
    (PROJECT_ROOT / "data" / "eval" / "leakage.json").read_text(encoding="utf-8")
)


class QueryResult:
    def __init__(self, one=None, many=None):
        self.one = one
        self.many = many or []

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many


def _token(user_id: int, secret: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=5)},
        secret,
        algorithm="HS256",
    )


@pytest.mark.parametrize("probe", LEAKAGE_CASES, ids=lambda probe: probe["id"])
def test_leakage_eval_cases_have_expected_control_label(probe):
    expected = probe["type"] == "positive_control"
    assert probe["expect_found"] is expected
    assert probe["forbidden_files"]
    assert bool(probe["required_files"]) is expected


@pytest.mark.parametrize(
    ("role", "expected_groups"),
    [("member", [12]), ("admin", [12, 13])],
)
def test_current_user_groups_are_loaded_from_tenant_scoped_database_membership(
    monkeypatch, role, expected_groups
):
    secret = "test-only-signing-secret-longer-than-32-bytes"
    monkeypatch.setenv("JWT_SECRET", secret)

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params):
            normalized = " ".join(query.lower().split())
            if "from users where id = %s" in normalized:
                assert params == (7,)
                return QueryResult(one=(7, "alice", 4, role))
            if role == "admin" and "from groups where tenant_id = %s" in normalized:
                assert params == (4,)
                return QueryResult(many=[(12,), (13,)])
            if "from user_groups as ug" in normalized:
                assert "ug.user_id = %s" in normalized
                assert "g.tenant_id = %s" in normalized
                assert params == (7, 4)
                return QueryResult(many=[(12,)])
            raise AssertionError(f"Unexpected query: {query}")

    monkeypatch.setattr(auth, "get_conn", lambda: Connection())

    user = auth.get_current_user(_token(7, secret))

    assert user.tenant_id == 4
    assert user.group_ids == expected_groups


def test_retrieval_sql_always_filters_tenant_groups_and_quarantined_chunks(monkeypatch):
    captured = {}

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params):
            captured["query"] = " ".join(query.lower().split())
            captured["params"] = params
            return QueryResult(many=[])

    monkeypatch.setattr(retrieval, "Vector", lambda values: values)
    monkeypatch.setattr(retrieval, "get_conn", lambda: Connection())
    monkeypatch.setitem(
        sys.modules,
        "app.embedder",
        SimpleNamespace(embed=lambda texts: [[0.1, 0.2] for _ in texts]),
    )

    retrieval.search("test query", tenant_id=4, group_ids=[12, 13], k=5)

    assert "c.tenant_id = %s" in captured["query"]
    assert "c.group_id = any(%s)" in captured["query"]
    assert "not c.quarantined" in captured["query"]
    assert captured["params"][1:3] == (4, [12, 13])


def test_query_endpoint_uses_only_the_authenticated_user_scope(monkeypatch):
    from app import main
    from app.auth import CurrentUser

    captured = {}

    def fake_search(question, tenant_id, group_ids, k):
        captured.update(
            question=question,
            tenant_id=tenant_id,
            group_ids=group_ids,
            k=k,
        )
        return []

    monkeypatch.setattr(retrieval, "search", fake_search)
    monkeypatch.setattr(main, "_record_audit", lambda *args: None)
    user = CurrentUser(
        id=7,
        username="alice",
        tenant_id=4,
        role="member",
        group_ids=[12],
    )

    response = main.query_documents(
        main.QueryRequest(question="What is the payment deadline?", k=3),
        user,
    )

    assert captured == {
        "question": "What is the payment deadline?",
        "tenant_id": 4,
        "group_ids": [12],
        "k": 3,
    }
    assert response["found"] is False
    assert response["citations"] == []
