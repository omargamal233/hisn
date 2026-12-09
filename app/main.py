"""FastAPI endpoints for login, scoped Q&A, and PDF upload."""

import logging
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.security import OAuth2PasswordRequestForm
from pgvector import Vector
from psycopg import Error as PsycopgError
from pydantic import BaseModel, Field

from app.auth import (
    ACCESS_TOKEN_MINUTES,
    CurrentUser,
    authenticate_user,
    create_access_token,
    get_current_user,
)
from app.db import get_conn
from app.guard import check_question, is_prompt_injection

logger = logging.getLogger(__name__)
app = FastAPI(title="Hisn", version="1.0.0")

MAX_QUESTION_CHARS = 4_000
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_PDF_PAGES = 300
MAX_TOP_K = 10


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    k: int = Field(default=5, ge=1, le=MAX_TOP_K)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


def _record_audit(user_id: int, action: str, chunk_ids: list[int]) -> None:
    # Do not persist the raw question here; it may contain personal information.
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_log (user_id, action, question, chunk_ids)
            VALUES (%s, %s, NULL, %s)
            """,
            (user_id, action, chunk_ids),
        )


def _not_found_message(question: str) -> str:
    if any("\u0600" <= char <= "\u06ff" for char in question):
        return "لم أجد هذه المعلومة في المستندات المتاحة."
    return "I couldn't find that information in the available documents."


@app.post("/login", response_model=TokenResponse)
def login(form: OAuth2PasswordRequestForm = Depends()) -> TokenResponse:
    try:
        user = authenticate_user(form.username, form.password)
    except PsycopgError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable.",
        ) from None

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        token = create_access_token(user["id"])
    except RuntimeError:
        logger.exception("JWT signing is not configured")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        ) from None
    return TokenResponse(
        access_token=token,
        expires_in=ACCESS_TOKEN_MINUTES * 60,
    )


@app.post("/query")
def query_documents(
    request: QueryRequest,
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question must not be blank.")
    if check_question(question).flagged:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The question contains instructions that the assistant cannot follow.",
        )
    if not user.group_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has no document groups assigned.",
        )

    try:
        from app.retrieval import search

        retrieved_chunks = search(question, user.tenant_id, user.group_ids, request.k)
        chunks = []
        rejected_chunk_ids = []
        for chunk in retrieved_chunks:
            title_and_text = f"{chunk.get('title', '')}\n{chunk.get('text', '')}"
            if is_prompt_injection(title_and_text):
                rejected_chunk_ids.append(chunk["chunk_id"])
            else:
                chunks.append(chunk)
        if rejected_chunk_ids:
            _record_audit(user.id, "injection_chunk_filtered", rejected_chunk_ids)

        if chunks:
            from app.llm import answer
            result = answer(question, chunks)
            response = {
                "found": result["found"],
                "answer": result["answer"],
                "citations": result["citations"],
            }
        else:
            response = {
                "found": False,
                "answer": _not_found_message(question),
                "citations": [],
            }
        _record_audit(user.id, "query", [chunk["chunk_id"] for chunk in retrieved_chunks])
        return response
    except HTTPException:
        raise
    except Exception:
        logger.exception("Document query failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The document question service is temporarily unavailable.",
        ) from None


@app.get("/groups")
def list_document_groups(user: CurrentUser = Depends(get_current_user)) -> dict:
    """Return only the document groups this account is allowed to use."""
    try:
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT id, name
                FROM groups
                WHERE tenant_id = %s AND id = ANY(%s)
                ORDER BY name
                """,
                (user.tenant_id, user.group_ids),
            ).fetchall()
    except PsycopgError:
        logger.exception("Could not load document groups")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document groups are temporarily unavailable.",
        ) from None
    return {"groups": [{"id": row[0], "name": row[1]} for row in rows]}


@app.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_pdf(
    file: UploadFile = File(...),
    group_id: int = Form(..., gt=0),
    title: str | None = Form(default=None, max_length=200),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    if group_id not in user.group_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this document group.",
        )

    filename = PurePosixPath((file.filename or "").replace("\\", "/")).name
    if not filename or filename in {".", ".."} or Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(status_code=415, detail="Upload a PDF file.")

    payload = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds the 20 MB upload limit.")
    if not payload.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid PDF.")

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp_file:
            temp_file.write(payload)
            temp_path = Path(temp_file.name)
        from app.chunker import chunk_pages
        from app.parser import parse_pdf
        from app.text_clean import clean_text

        pages = [
            {**page, "text": clean_text(page["text"])}
            for page in parse_pdf(str(temp_path))
        ]
    except Exception:
        logger.exception("Could not parse uploaded PDF")
        raise HTTPException(status_code=400, detail="Could not read the uploaded PDF.") from None
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    if not pages:
        raise HTTPException(status_code=422, detail="The PDF contains no extractable text.")
    if len(pages) > MAX_PDF_PAGES:
        raise HTTPException(status_code=413, detail="PDF exceeds the 300-page limit.")

    chunks = chunk_pages(pages, doc_id=0)
    if not chunks:
        raise HTTPException(status_code=422, detail="The PDF did not produce searchable text.")
    clean_title = (title or Path(filename).stem).strip()
    if not clean_title:
        clean_title = Path(filename).stem
    for chunk in chunks:
        chunk["quarantined"] = is_prompt_injection(
            f"{clean_title}\n{chunk['text']}"
        )
    safe_chunks = [chunk for chunk in chunks if not chunk["quarantined"]]

    try:
        if safe_chunks:
            from app.embedder import embed

            vectors = embed([chunk["text"] for chunk in safe_chunks])
        else:
            vectors = []
        if len(vectors) != len(safe_chunks):
            raise RuntimeError("Embedding count did not match the chunk count.")
        vectors_by_chunk = {
            chunk["chunk_index"]: Vector(vector)
            for chunk, vector in zip(safe_chunks, vectors)
        }

        language_counts = Counter(chunk["lang"] for chunk in chunks)
        document_language = language_counts.most_common(1)[0][0]

        with get_conn() as conn:
            with conn.transaction():
                group = conn.execute(
                    "SELECT id FROM groups WHERE id = %s AND tenant_id = %s",
                    (group_id, user.tenant_id),
                ).fetchone()
                if group is None:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You do not have access to this document group.",
                    )
                document = conn.execute(
                    """
                    INSERT INTO documents (
                        tenant_id, group_id, title, filename, language, source_url
                    ) VALUES (%s, %s, %s, %s, %s, NULL)
                    RETURNING id
                    """,
                    (user.tenant_id, group_id, clean_title, filename, document_language),
                ).fetchone()
                document_id = document[0]
                rows = [
                    (
                        document_id,
                        user.tenant_id,
                        group_id,
                        chunk["page"],
                        chunk["chunk_index"],
                        chunk["text"],
                        chunk["lang"],
                        vectors_by_chunk.get(chunk["chunk_index"]),
                        chunk["quarantined"],
                    )
                    for chunk in chunks
                ]
                with conn.cursor() as cursor:
                    cursor.executemany(
                        """
                        INSERT INTO chunks (
                            doc_id, tenant_id, group_id, page, chunk_index,
                            text, lang, embedding, quarantined
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        rows,
                    )
                conn.execute(
                    """
                    INSERT INTO audit_log (user_id, action, question, chunk_ids)
                    VALUES (%s, %s, NULL, %s)
                    """,
                    (user.id, "upload", []),
                )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Could not index uploaded PDF")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The document could not be indexed right now.",
        ) from None

    return {
        "document_id": document_id,
        "title": clean_title,
        "filename": filename,
        "pages": len(pages),
        "chunks": len(chunks),
        "quarantined_chunks": sum(chunk["quarantined"] for chunk in chunks),
    }
