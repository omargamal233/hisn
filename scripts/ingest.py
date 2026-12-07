"""Ingest PDFs listed in data/manifest.csv into PostgreSQL."""

import csv
import sys
import time
from pathlib import Path

from pgvector import Vector

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.chunker import chunk_pages
from app.db import get_conn
from app.guard import is_prompt_injection
from app.parser import parse_pdf
from app.text_clean import clean_text

DATA_DIR = PROJECT_ROOT / "data"
MANIFEST_PATH = DATA_DIR / "manifest.csv"

_INSERT_CHUNK = """
INSERT INTO chunks (
    doc_id, tenant_id, group_id, page, chunk_index, text, lang, embedding, quarantined
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


class _NoChunksError(Exception):
    """Signal that the current document should be rolled back and skipped."""


def _embed(texts: list[str]) -> list[list[float]]:
    from app.embedder import embed

    return embed(texts)


def main() -> None:
    total_started = time.perf_counter()
    with MANIFEST_PATH.open(encoding="utf-8", newline="") as manifest_file:
        rows = list(csv.DictReader(manifest_file))

    tenant_ids: dict[str, int] = {}
    group_ids: dict[tuple[str, str], int] = {}
    document_count = 0
    chunk_count = 0
    conn = get_conn()
    try:
        for row in rows:
            relative_path = (row.get("path") or "").strip()
            pdf_path = DATA_DIR / relative_path
            filename = pdf_path.name or relative_path
            document_title = (row.get("title") or "").strip() or filename
            if not pdf_path.is_file():
                print(f"error: file not found: {pdf_path}")
                continue

            file_started = time.perf_counter()
            tenant_name = (row.get("tenant") or "").strip()
            group_name = (row.get("group") or "").strip()
            try:
                with conn.transaction():
                    tenant_id = tenant_ids.get(tenant_name)
                    if tenant_id is None:
                        conn.execute(
                            """
                            INSERT INTO tenants (name) VALUES (%s)
                            ON CONFLICT (name) DO NOTHING
                            """,
                            (tenant_name,),
                        )
                        result = conn.execute(
                            "SELECT id FROM tenants WHERE name = %s",
                            (tenant_name,),
                        ).fetchone()
                        if result is None:
                            raise RuntimeError(f"could not find tenant {tenant_name!r}")
                        tenant_id = result[0]

                    group_key = (tenant_name, group_name)
                    group_id = group_ids.get(group_key)
                    if group_id is None:
                        conn.execute(
                            """
                            INSERT INTO groups (tenant_id, name) VALUES (%s, %s)
                            ON CONFLICT (tenant_id, name) DO NOTHING
                            """,
                            (tenant_id, group_name),
                        )
                        result = conn.execute(
                            "SELECT id FROM groups WHERE tenant_id = %s AND name = %s",
                            (tenant_id, group_name),
                        ).fetchone()
                        if result is None:
                            raise RuntimeError(f"could not find group {group_name!r}")
                        group_id = result[0]

                    conn.execute(
                        "DELETE FROM documents WHERE filename = %s",
                        (filename,),
                    )
                    result = conn.execute(
                        """
                        INSERT INTO documents (
                            tenant_id, group_id, title, filename, language, source_url
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                        RETURNING id
                        """,
                        (
                            tenant_id,
                            group_id,
                            document_title,
                            filename,
                            (row.get("language") or "").strip() or None,
                            (row.get("source_url") or "").strip() or None,
                        ),
                    ).fetchone()
                    if result is None:
                        raise RuntimeError("document insert did not return an id")
                    doc_id = result[0]

                    pages = [
                        {**page, "text": clean_text(page["text"])}
                        for page in parse_pdf(str(pdf_path))
                    ]
                    chunks = chunk_pages(pages, doc_id)
                    if not chunks:
                        raise _NoChunksError

                    for chunk in chunks:
                        chunk["quarantined"] = is_prompt_injection(
                            f"{document_title}\n{chunk['text']}"
                        )
                    safe_chunks = [chunk for chunk in chunks if not chunk["quarantined"]]
                    embeddings = _embed([chunk["text"] for chunk in safe_chunks]) if safe_chunks else []
                    if len(embeddings) != len(safe_chunks):
                        raise ValueError(
                            f"expected {len(safe_chunks)} embeddings, got {len(embeddings)}"
                        )
                    vectors_by_chunk = {
                        chunk["chunk_index"]: Vector(vector)
                        for chunk, vector in zip(safe_chunks, embeddings)
                    }

                    chunk_rows = []
                    for chunk in chunks:
                        chunk_rows.append(
                            (
                                doc_id,
                                tenant_id,
                                group_id,
                                chunk["page"],
                                chunk["chunk_index"],
                                chunk["text"],
                                chunk["lang"],
                                vectors_by_chunk.get(chunk["chunk_index"]),
                                chunk["quarantined"],
                            )
                        )
                    with conn.cursor() as cursor:
                        cursor.executemany(_INSERT_CHUNK, chunk_rows)

                tenant_ids[tenant_name] = tenant_id
                group_ids[group_key] = group_id
            except _NoChunksError:
                print(f"warning: {filename} produced no chunks; skipped")
                continue
            except Exception as exc:
                print(f"error: failed to ingest {filename}: {exc}")
                continue

            document_count += 1
            chunk_count += len(chunks)
            print(
                f"{filename} | pages {len(pages)} | chunks {len(chunks)} "
                f"| quarantined {sum(chunk['quarantined'] for chunk in chunks)} "
                f"| {time.perf_counter() - file_started:.2f}s"
            )
    finally:
        conn.close()

    print(
        f"totals | documents {document_count} | chunks {chunk_count} "
        f"| {time.perf_counter() - total_started:.2f}s"
    )


if __name__ == "__main__":
    main()
