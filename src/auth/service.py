import hashlib
import hmac
import json
import os
import sqlite3
from typing import Any, Dict, List, Optional

from .db import get_connection


def _hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        expected = _hash_password(password, bytes.fromhex(salt_hex)).split("$", 1)[1]
        return hmac.compare_digest(expected, digest_hex)
    except ValueError:
        return False


def register_user(username: str, password: str) -> tuple[bool, str]:
    clean_user = username.strip().lower()
    if len(clean_user) < 3 or len(password) < 6:
        return False, "Tên đăng nhập tối thiểu 3 ký tự và mật khẩu tối thiểu 6 ký tự."
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (clean_user, _hash_password(password)),
            )
        return True, "Đăng ký thành công. Bạn có thể đăng nhập."
    except sqlite3.IntegrityError:
        return False, "Tên đăng nhập đã tồn tại."


def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    clean_user = username.strip().lower()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (clean_user,),
        ).fetchone()
    if row and _verify_password(password, row["password_hash"]):
        return {"id": row["id"], "username": row["username"]}
    return None


def list_conversations(user_id: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, updated_at
            FROM conversations
            WHERE user_id = ?
            ORDER BY updated_at DESC, id DESC
            """,
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def create_conversation(user_id: int, title: str = "Cuộc trò chuyện mới") -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO conversations (user_id, title) VALUES (?, ?)",
            (user_id, title),
        )
        return int(cur.lastrowid)


def delete_conversation(user_id: int, conversation_id: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )


def get_messages(conversation_id: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT role, content, sources_json
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id ASC
            """,
            (conversation_id,),
        ).fetchall()
    result: List[Dict[str, Any]] = []
    for r in rows:
        sources = json.loads(r["sources_json"]) if r["sources_json"] else []
        result.append({"role": r["role"], "content": r["content"], "sources": sources})
    return result


def append_message(
    conversation_id: int,
    role: str,
    content: str,
    sources: Optional[List[Dict[str, Any]]] = None,
    auto_title_if_first: bool = False,
) -> None:
    sources_json = json.dumps(sources, ensure_ascii=False) if sources else None
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO messages (conversation_id, role, content, sources_json)
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, role, content, sources_json),
        )
        if auto_title_if_first and role == "user":
            short_title = " ".join(content.strip().split())[:42] or "Cuộc trò chuyện mới"
            conn.execute(
                """
                UPDATE conversations
                SET title = CASE WHEN title = 'Cuộc trò chuyện mới' THEN ? ELSE title END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (short_title, conversation_id),
            )
        else:
            conn.execute(
                "UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (conversation_id,),
            )