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

        columns = {row["name"] for row in c.execute("PRAGMA table_info(users)").fetchall()}
        if "selected_year_id" not in columns:
            c.execute("ALTER TABLE users ADD COLUMN selected_year_id INTEGER")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS curriculum_years (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS curriculum_subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year_id INTEGER NOT NULL REFERENCES curriculum_years(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                UNIQUE(year_id, name)
            );
            CREATE TABLE IF NOT EXISTS curriculum_chapters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_id INTEGER NOT NULL REFERENCES curriculum_subjects(id) ON DELETE CASCADE,
                chapter_number INTEGER NOT NULL,
                title TEXT NOT NULL,
                UNIQUE(subject_id, chapter_number)
            );
            CREATE TABLE IF NOT EXISTS chapter_access (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                chapter_id INTEGER NOT NULL REFERENCES curriculum_chapters(id) ON DELETE CASCADE,
                opened_at INTEGER NOT NULL,
                PRIMARY KEY(user_id, chapter_id)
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


def list_years():
    with db() as c:
        rows = c.execute("SELECT * FROM curriculum_years WHERE active=1 ORDER BY id").fetchall()
        return [dict(row) for row in rows]


def add_year(code, name):
    with db() as c:
        cur = c.execute("INSERT INTO curriculum_years (code, name) VALUES (?, ?)", (code.strip(), name.strip()))
        return cur.lastrowid


def get_year_by_code(code):
    with db() as c:
        row = c.execute("SELECT * FROM curriculum_years WHERE code=? AND active=1", (code.strip(),)).fetchone()
        return dict(row) if row else None


def set_user_year(user_id, year_id):
    with db() as c:
        c.execute("UPDATE users SET selected_year_id=? WHERE id=?", (year_id, user_id))


def list_subjects(year_id):
    with db() as c:
        rows = c.execute("SELECT * FROM curriculum_subjects WHERE year_id=? ORDER BY id", (year_id,)).fetchall()
        return [dict(row) for row in rows]


def add_subject(year_id, name):
    with db() as c:
        cur = c.execute("INSERT INTO curriculum_subjects (year_id, name) VALUES (?, ?)", (year_id, name.strip()))
        return cur.lastrowid


def get_subject(year_id, name):
    with db() as c:
        row = c.execute("SELECT * FROM curriculum_subjects WHERE year_id=? AND name=?", (year_id, name.strip())).fetchone()
        return dict(row) if row else None


def list_chapters(subject_id):
    with db() as c:
        rows = c.execute("SELECT * FROM curriculum_chapters WHERE subject_id=? ORDER BY chapter_number", (subject_id,)).fetchall()
        return [dict(row) for row in rows]


def add_chapter(subject_id, number, title):
    with db() as c:
        cur = c.execute("INSERT INTO curriculum_chapters (subject_id, chapter_number, title) VALUES (?, ?, ?)", (subject_id, number, title.strip()))
        return cur.lastrowid


def get_chapter_details(chapter_id):
    with db() as c:
        row = c.execute(
            """SELECT ch.*, s.name AS subject_name, y.name AS year_name
               FROM curriculum_chapters ch
               JOIN curriculum_subjects s ON s.id=ch.subject_id
               JOIN curriculum_years y ON y.id=s.year_id
               WHERE ch.id=?""", (chapter_id,)
        ).fetchone()
        return dict(row) if row else None


def open_chapter_for_user(user_id, chapter_id, free_limit):
    """Count each distinct chapter once; paid users have no free-limit restriction."""
    with db() as c:
        user = c.execute("SELECT paid FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            return False, 0
        already = c.execute(
            "SELECT 1 FROM chapter_access WHERE user_id=? AND chapter_id=?",
            (user_id, chapter_id),
        ).fetchone()
        count = c.execute(
            "SELECT COUNT(*) FROM chapter_access WHERE user_id=?", (user_id,)
        ).fetchone()[0]
        if already:
            return True, count
        if not user["paid"] and count >= free_limit:
            return False, count
        c.execute(
            "INSERT INTO chapter_access (user_id, chapter_id, opened_at) VALUES (?, ?, ?)",
            (user_id, chapter_id, int(time.time())),
        )
        return True, count + 1


def chapter_access_count(user_id):
    with db() as c:
        return c.execute("SELECT COUNT(*) FROM chapter_access WHERE user_id=?", (user_id,)).fetchone()[0]
