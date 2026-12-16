"""Migrazione 7: accessi di Claude (connettore MCP con OAuth) e link per caricare foto dal telefono.

Solo tabelle nuove. I token si salvano solo come impronta SHA-256, mai in chiaro.
"""
import sqlite3

TABLES = [
    """CREATE TABLE IF NOT EXISTS oauth_clients (
        id INTEGER NOT NULL,
        client_id VARCHAR(64) NOT NULL UNIQUE,
        name VARCHAR(200),
        redirect_uris JSON,
        created_at DATETIME,
        PRIMARY KEY (id)
    )""",
    """CREATE TABLE IF NOT EXISTS oauth_codes (
        id INTEGER NOT NULL,
        code_hash VARCHAR(64) NOT NULL UNIQUE,
        client_id VARCHAR(64) NOT NULL,
        operator_id INTEGER NOT NULL REFERENCES operators(id),
        signature_id INTEGER REFERENCES signatures(id),
        redirect_uri VARCHAR(1000) NOT NULL,
        code_challenge VARCHAR(128) NOT NULL,
        scope VARCHAR(200),
        expires_at DATETIME NOT NULL,
        used_at DATETIME,
        PRIMARY KEY (id)
    )""",
    """CREATE TABLE IF NOT EXISTS oauth_tokens (
        id INTEGER NOT NULL,
        access_hash VARCHAR(64) NOT NULL UNIQUE,
        refresh_hash VARCHAR(64) UNIQUE,
        client_id VARCHAR(64) NOT NULL,
        operator_id INTEGER NOT NULL REFERENCES operators(id),
        signature_id INTEGER REFERENCES signatures(id),
        scope VARCHAR(200),
        expires_at DATETIME NOT NULL,
        refresh_expires_at DATETIME,
        created_at DATETIME,
        last_used_at DATETIME,
        revoked_at DATETIME,
        PRIMARY KEY (id)
    )""",
    """CREATE TABLE IF NOT EXISTS upload_links (
        id INTEGER NOT NULL,
        token_hash VARCHAR(64) NOT NULL UNIQUE,
        entity_type VARCHAR(20) NOT NULL,
        entity_id INTEGER NOT NULL,
        operator_id INTEGER NOT NULL REFERENCES operators(id),
        signature_id INTEGER REFERENCES signatures(id),
        expires_at DATETIME NOT NULL,
        uploads INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME,
        PRIMARY KEY (id)
    )""",
]


def apply(conn: sqlite3.Connection) -> None:
    for ddl in TABLES:
        conn.execute(ddl)
