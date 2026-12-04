"""Database connection and table creation."""
import psycopg
from pgvector.psycopg import register_vector
from app.config import DATABASE_URL, EMBEDDING_DIM

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS tenants (
    id SERIAL PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS groups (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    UNIQUE (tenant_id, name),
    UNIQUE (id, tenant_id)
);
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'member'))
);
CREATE TABLE IF NOT EXISTS user_groups (
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    group_id INTEGER REFERENCES groups(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, group_id)
);
CREATE TABLE IF NOT EXISTS documents (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL,
    group_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    filename TEXT NOT NULL,
    language TEXT,
    source_url TEXT,
    FOREIGN KEY (group_id, tenant_id) REFERENCES groups(id, tenant_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS chunks (
    id SERIAL PRIMARY KEY,
    doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    tenant_id INTEGER NOT NULL,
    group_id INTEGER NOT NULL,
    page INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    lang TEXT NOT NULL CHECK (lang IN ('en', 'ar')),
    embedding vector({EMBEDDING_DIM}),
    quarantined BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (doc_id, page, chunk_index)
);
CREATE INDEX IF NOT EXISTS chunks_tenant_group_idx ON chunks (tenant_id, group_id);
CREATE TABLE IF NOT EXISTS audit_log (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    question TEXT,
    chunk_ids INTEGER[],
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""

def init_db() -> None:
    # plain connection: the vector type may not exist yet
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(SCHEMA)

def get_conn() -> psycopg.Connection:
    conn = psycopg.connect(DATABASE_URL)
    register_vector(conn)
    return conn

if __name__ == "__main__":
    init_db()
    print("tables ready")