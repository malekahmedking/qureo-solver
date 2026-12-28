"""PostgreSQL adapter shared by the Telegram bot and web portal."""
import os, secrets
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
DATABASE_URL=os.environ.get("DATABASE_URL","")
ALPHABET="ABCDEFGHJKMNPQRSTUVWXYZ23456789"
@contextmanager
def db():
    if not DATABASE_URL: raise RuntimeError("DATABASE_URL is required")
    c=psycopg.connect(DATABASE_URL.replace("postgres://","postgresql://",1),row_factory=dict_row,connect_timeout=10)
    try: yield c; c.commit()
    except Exception: c.rollback(); raise
    finally: c.close()
def init():
    root=os.path.dirname(__file__)
    for name in ("001_shared_accounts.sql","002_dynamic_curriculum.sql","003_portal_runtime.sql","004_bot_shared_accounts.sql","005_question_bank.sql"):
        with db() as c:
            with open(os.path.join(root,"migrations",name),encoding="utf-8") as f:c.execute(f.read())
def _user(c,uid):
    r=c.execute("""SELECT u.id,t.telegram_user_id AS tg_id,COALESCE(u.portal_username,t.telegram_username) AS site_username,
    (s.status='active') AS paid,u.display_name FROM app_users u JOIN telegram_accounts t ON t.app_user_id=u.id
    LEFT JOIN subscriptions s ON s.app_user_id=u.id WHERE u.id=%s""",(uid,)).fetchone()
    if not r:return None
    r=dict(r);r["chapters_done"]=c.execute("SELECT COUNT(*) AS n FROM chapter_access WHERE app_user_id=%s",(uid,)).fetchone()["n"];return r
def get_or_create_user(tg_id):
    with db() as c:
        r=c.execute("SELECT app_user_id FROM telegram_accounts WHERE telegram_user_id=%s",(tg_id,)).fetchone()
        if r:uid=r["app_user_id"]
        else:
            uid=c.execute("INSERT INTO app_users(display_name) VALUES (%s) RETURNING id",(f"Telegram {tg_id}",)).fetchone()["id"]
            c.execute("INSERT INTO telegram_accounts(telegram_user_id,app_user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",(tg_id,uid))
            uid=c.execute("SELECT app_user_id FROM telegram_accounts WHERE telegram_user_id=%s",(tg_id,)).fetchone()["app_user_id"]
        c.execute("INSERT INTO subscriptions(app_user_id,status) VALUES (%s,'free') ON CONFLICT DO NOTHING",(uid,))
        return _user(c,uid)
def get_user(user_id):
    with db() as c:return _user(c,user_id)
def get_user_by_tg_id(tg_id):
    with db() as c:
        r=c.execute("SELECT app_user_id FROM telegram_accounts WHERE telegram_user_id=%s",(tg_id,)).fetchone()
        return _user(c,r["app_user_id"]) if r else None
def list_users(limit=50):
    with db() as c:
        ids=c.execute("SELECT app_user_id FROM telegram_accounts ORDER BY linked_at DESC LIMIT %s",(limit,)).fetchall()
        return [_user(c,x["app_user_id"]) for x in ids]
def set_site_username(user_id,username):
    with db() as c:c.execute("UPDATE app_users SET portal_username=%s WHERE id=%s",(username,user_id))
def set_paid(user_id,paid):
    st="active" if paid else "free"
    with db() as c:c.execute("""INSERT INTO subscriptions(app_user_id,status,activated_at) VALUES (%s,%s,CASE WHEN %s THEN now() ELSE NULL END)
    ON CONFLICT(app_user_id) DO UPDATE SET status=EXCLUDED.status,activated_at=EXCLUDED.activated_at,updated_at=now()""",(user_id,st,bool(paid)))
    return True
def get_or_create_pay_code(user_id):
    with db() as c:
        r=c.execute("SELECT code FROM telegram_payment_codes WHERE app_user_id=%s AND status='pending'",(user_id,)).fetchone()
        if r:return r["code"]
        for _ in range(20):
            raw="".join(secrets.choice(ALPHABET) for _ in range(6));code=raw[:3]+"-"+raw[3:]
            r=c.execute("INSERT INTO telegram_payment_codes(code,app_user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING code",(code,user_id)).fetchone()
            if r:return r["code"]
        raise RuntimeError("Payment code generation failed")
def pending_code_for(user_id):
    with db() as c:
        r=c.execute("SELECT code FROM telegram_payment_codes WHERE app_user_id=%s AND status='pending'",(user_id,)).fetchone()
        return r["code"] if r else None
def approve_code(code):
    with db() as c:
        r=c.execute("UPDATE telegram_payment_codes SET status='approved' WHERE code=%s AND status='pending' RETURNING app_user_id",(code.strip().upper(),)).fetchone()
        if not r:return None
        c.execute("""INSERT INTO subscriptions(app_user_id,status,activated_at) VALUES (%s,'active',now())
        ON CONFLICT(app_user_id) DO UPDATE SET status='active',activated_at=now(),updated_at=now()""",(r["app_user_id"],))
        return _user(c,r["app_user_id"])
def reject_code(code):
    with db() as c:
        r=c.execute("UPDATE telegram_payment_codes SET status='rejected' WHERE code=%s AND status='pending' RETURNING app_user_id",(code.strip().upper(),)).fetchone()
        return _user(c,r["app_user_id"]) if r else None
def list_years():
    with db() as c:return [dict(x) for x in c.execute("SELECT id,code,name FROM curriculum_years WHERE is_active ORDER BY sort_order,id").fetchall()]
def add_year(code,name):
    with db() as c:return c.execute("INSERT INTO curriculum_years(code,name) VALUES (%s,%s) RETURNING id",(code.strip(),name.strip())).fetchone()["id"]
def get_year_by_code(code):
    with db() as c:
        r=c.execute("SELECT id,code,name FROM curriculum_years WHERE code=%s AND is_active",(code.strip(),)).fetchone()
        return dict(r) if r else None
def set_user_year(user_id,year_id):
    with db() as c:c.execute("""INSERT INTO user_curriculum_enrollments(app_user_id,curriculum_year_id) VALUES (%s,%s)
    ON CONFLICT(app_user_id) DO UPDATE SET curriculum_year_id=EXCLUDED.curriculum_year_id,updated_at=now()""",(user_id,year_id))
def list_subjects(year_id):
    with db() as c:return [dict(x) for x in c.execute("SELECT id,name FROM curriculum_subjects WHERE curriculum_year_id=%s AND is_active ORDER BY sort_order,id",(year_id,)).fetchall()]
def add_subject(year_id,name):
    with db() as c:return c.execute("INSERT INTO curriculum_subjects(curriculum_year_id,name) VALUES (%s,%s) RETURNING id",(year_id,name.strip())).fetchone()["id"]
def get_subject(year_id,name):
    with db() as c:
        r=c.execute("SELECT id,name FROM curriculum_subjects WHERE curriculum_year_id=%s AND name=%s AND is_active",(year_id,name.strip())).fetchone()
        return dict(r) if r else None
def list_chapters(subject_id):
    with db() as c:return [dict(x) for x in c.execute("SELECT id,chapter_number,title FROM curriculum_chapters WHERE subject_id=%s AND is_active ORDER BY sort_order,chapter_number",(subject_id,)).fetchall()]
def add_chapter(subject_id,number,title):
    with db() as c:return c.execute("INSERT INTO curriculum_chapters(subject_id,chapter_number,title) VALUES (%s,%s,%s) RETURNING id",(subject_id,number,title.strip())).fetchone()["id"]
def get_chapter_details(chapter_id):
    with db() as c:
        r=c.execute("""SELECT ch.id,ch.chapter_number,ch.title,s.name AS subject_name,y.name AS year_name
        FROM curriculum_chapters ch JOIN curriculum_subjects s ON s.id=ch.subject_id
        JOIN curriculum_years y ON y.id=s.curriculum_year_id WHERE ch.id=%s AND ch.is_active""",(chapter_id,)).fetchone()
        return dict(r) if r else None
def open_chapter_for_user(user_id,chapter_id,free_limit):
    with db() as c:
        sub=c.execute("SELECT status FROM subscriptions WHERE app_user_id=%s",(user_id,)).fetchone();paid=bool(sub and sub["status"]=="active")
        already=c.execute("SELECT 1 FROM chapter_access WHERE app_user_id=%s AND chapter_id=%s",(user_id,chapter_id)).fetchone()
        n=c.execute("SELECT COUNT(*) AS n FROM chapter_access WHERE app_user_id=%s",(user_id,)).fetchone()["n"]
        if already:return True,n
        if not paid and n>=free_limit:return False,n
        c.execute("INSERT INTO chapter_access(app_user_id,chapter_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",(user_id,chapter_id))
        return True,n+1
def chapter_access_count(user_id):
    with db() as c:return c.execute("SELECT COUNT(*) AS n FROM chapter_access WHERE app_user_id=%s",(user_id,)).fetchone()["n"]
