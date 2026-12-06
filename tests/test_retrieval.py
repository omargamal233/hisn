import sys
from types import SimpleNamespace

from app import retrieval


def test_search_returns_chunk_id_for_citations(monkeypatch):
    row = (42, 7, "Policy", "policy.pdf", 3, "en", "Relevant text", 0.9)

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params):
            return SimpleNamespace(fetchall=lambda: [row])

    monkeypatch.setattr(retrieval, "Vector", lambda values: values)
    monkeypatch.setattr(retrieval, "get_conn", lambda: Connection())
    monkeypatch.setitem(
        sys.modules,
        "app.embedder",
        SimpleNamespace(embed=lambda texts: [[0.1, 0.2]]),
    )

    chunks = retrieval.search("question", tenant_id=1, group_ids=[2])

    assert chunks[0]["chunk_id"] == 42
    assert "id" not in chunks[0]
