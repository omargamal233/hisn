"""Vector search top-k. The access filter (tenant + group) lives here and ONLY here. Day 2-3."""

from pgvector import Vector
from app.text_clean import clean_text
from app.db import get_conn



def search(question: str, tenant_id: int, group_ids: list[int], k: int = 5) -> list[dict]:
    """Return the k most similar allowed chunks, best first."""
    if not question:
        raise ValueError("Question must not be empty.")
        return []
    if not group_ids:
        raise ValueError("Group IDs must not be empty.")
        return []
    if k <= 0:
        raise ValueError("k must be a positive integer.")
        return []
    if not isinstance(tenant_id, int) or tenant_id <= 0:
        raise ValueError("Tenant ID must be a positive integer.")
        return []
    # normalize the question text
    question = clean_text(question)
    from app.embedder import embed

    q_vector = Vector(embed([question])[0])
    with get_conn() as conn:
        query = """
                SELECT c.id AS chunk_id, c.doc_id, d.title, d.filename, c.page, c.lang, c.text,
                    1 - (c.embedding <=> %s) AS score
                FROM chunks c JOIN documents d ON d.id = c.doc_id
                WHERE c.tenant_id = %s AND c.group_id = ANY(%s) AND NOT c.quarantined
                ORDER BY c.embedding <=> %s
                LIMIT %s
                """
        results = conn.execute(query, (q_vector, tenant_id, group_ids, q_vector, k)).fetchall()
    return [{"chunk_id": row[0], "doc_id": row[1], "title": row[2], "filename": row[3], "page": row[4], "lang": row[5], "text": row[6], "score": row[7]} for row in results]
