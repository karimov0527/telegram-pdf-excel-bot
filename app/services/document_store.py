from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class StoredDocument:
    id: int
    user_id: int
    filename: str
    content: bytes
    created_at: str


def init_db(db_path: str | Path) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            '''
            CREATE TABLE IF NOT EXISTS excel_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                content BLOB NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            '''
        )
        connection.commit()


def save_document(db_path: str | Path, user_id: int, filename: str, content: bytes) -> int:
    with sqlite3.connect(db_path) as connection:
        cursor = connection.execute(
            'INSERT INTO excel_documents (user_id, filename, content) VALUES (?, ?, ?)',
            (user_id, filename, content),
        )
        connection.commit()
        return int(cursor.lastrowid)


def update_document(db_path: str | Path, document_id: int, filename: str, content: bytes) -> None:
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            'UPDATE excel_documents SET filename = ?, content = ? WHERE id = ?',
            (filename, content, document_id),
        )
        connection.commit()


def list_documents(db_path: str | Path, user_id: int) -> list[StoredDocument]:
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            'SELECT id, user_id, filename, content, created_at FROM excel_documents WHERE user_id = ? ORDER BY id DESC',
            (user_id,),
        ).fetchall()
    return [StoredDocument(*row) for row in rows]


def get_document(db_path: str | Path, document_id: int, user_id: int) -> StoredDocument | None:
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            'SELECT id, user_id, filename, content, created_at FROM excel_documents WHERE id = ? AND user_id = ?',
            (document_id, user_id),
        ).fetchone()
    return StoredDocument(*row) if row else None


def delete_document(db_path: str | Path, document_id: int, user_id: int) -> bool:
    with sqlite3.connect(db_path) as connection:
        cursor = connection.execute(
            'DELETE FROM excel_documents WHERE id = ? AND user_id = ?',
            (document_id, user_id),
        )
        connection.commit()
        return cursor.rowcount > 0
