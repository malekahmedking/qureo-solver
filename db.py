"""قاعدة البيانات: المستخدمين، الفصول، وأكواد الدفع (SQLite)."""
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager

DB_PATH = os.environ.get("DB_PATH", "data.db")
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


@contextmanager
def db():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_id INTEGER UNIQUE,
                whatsapp TEXT UNIQUE,
                site_username TEXT,
                chapters_done INTEGER NOT NULL DEFAULT 0,
                paid INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pay_codes (
                code TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                status TEXT NOT NULL DEFAULT 'pending',
                created_at INTEGER NOT NULL
            );
            """
        )


def get_or_create_user(tg_id):
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()
        if row is None:
            c.execute(
                "INSERT INTO users (tg_id, created_at) VALUES (?, ?)",
                (tg_id, int(time.time())),
            )
            row = c.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()
        return dict(row)


def get_user(user_id):
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None


def get_user_by_tg_id(tg_id):
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE tg_id=?", (tg_id,)).fetchone()
        return dict(row) if row else None


def list_users(limit=50):
    with db() as c:
        rows = c.execute(
            "SELECT * FROM users ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]


def set_site_username(user_id, username):
    with db() as c:
        c.execute("UPDATE users SET site_username=? WHERE id=?", (username, user_id))


def set_paid(user_id, paid):
    """تفعيل أو إيقاف الاشتراك الكامل."""
    with db() as c:
        cur = c.execute("UPDATE users SET paid=? WHERE id=?", (1 if paid else 0, user_id))
        return cur.rowcount > 0


def can_solve(user, free_chapters):
    return bool(user["paid"]) or user["chapters_done"] < free_chapters


def record_chapter(user_id):
    with db() as c:
        c.execute(
            "UPDATE users SET chapters_done = chapters_done + 1 WHERE id=?", (user_id,)
        )
        return c.execute(
            "SELECT chapters_done FROM users WHERE id=?", (user_id,)
        ).fetchone()[0]


def get_or_create_pay_code(user_id):
    with db() as c:
        row = c.execute(
            "SELECT code FROM pay_codes WHERE user_id=? AND status='pending'",
            (user_id,),
        ).fetchone()
        if row:
            return row["code"]
        while True:
            raw = "".join(secrets.choice(ALPHABET) for _ in range(6))
            code = f"{raw[:3]}-{raw[3:]}"
            try:
                c.execute(
                    "INSERT INTO pay_codes (code, user_id, created_at) VALUES (?, ?, ?)",
                    (code, user_id, int(time.time())),
                )
                return code
            except sqlite3.IntegrityError:
                continue


def pending_code_for(user_id):
    with db() as c:
        row = c.execute(
            "SELECT code FROM pay_codes WHERE user_id=? AND status='pending'",
            (user_id,),
        ).fetchone()
        return row["code"] if row else None


def approve_code(code):
    code = code.strip().upper()
    with db() as c:
        cur = c.execute(
            "UPDATE pay_codes SET status='approved' WHERE code=? AND status='pending'",
            (code,),
        )
        if cur.rowcount == 0:
            return None
        row = c.execute("SELECT user_id FROM pay_codes WHERE code=?", (code,)).fetchone()
        c.execute("UPDATE users SET paid=1 WHERE id=?", (row["user_id"],))
        user = c.execute("SELECT * FROM users WHERE id=?", (row["user_id"],)).fetchone()
        return dict(user)


def reject_code(code):
    code = code.strip().upper()
    with db() as c:
        cur = c.execute(
            "UPDATE pay_codes SET status='rejected' WHERE code=? AND status='pending'",
            (code,),
        )
        if cur.rowcount == 0:
            return None
        row = c.execute("SELECT user_id FROM pay_codes WHERE code=?", (code,)).fetchone()
        user = c.execute("SELECT * FROM users WHERE id=?", (row["user_id"],)).fetchone()
        return dict(user)
