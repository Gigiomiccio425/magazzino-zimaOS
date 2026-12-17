"""Migrazione 8: foto principale del componente (riferimento a un allegato). Solo colonna nuova."""
import sqlite3

from .util import add_column


def apply(conn: sqlite3.Connection) -> None:
    add_column(conn, "components", "photo_id INTEGER")
