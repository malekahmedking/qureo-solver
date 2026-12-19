import hashlib, hmac, json, os, re, time, uuid
import urllib.request, urllib.error
from pathlib import Path
from contextlib import contextmanager
from typing import Optional
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

ROOT=Path(__file__).resolve().parent.parent
BOT_TOKEN=os.getenv("BOT_TOKEN",""); BOT_USERNAME=os.getenv("BOT_USERNAME","qureo_solve_1_bot")
ADMIN_ID=int(os.getenv("ADMIN_ID","0")); DATABASE_URL=os.getenv("DATABASE_URL","")
SESSION_SECRET=os.getenv("SESSION_SECRET",""); FREE_CHAPTERS=int(os.getenv("FREE_CHAPTERS","4"))
VODAFONE_NUMBER=os.getenv("VODAFONE_NUMBER","01033828612"); PRICE_TEXT=os.getenv("PRICE_TEXT","30 جنيه")
COOKIE_SECURE=os.getenv("COOKIE_SECURE","1")=="1"; UPLOAD_DIR=Path(os.getenv("PRIVATE_UPLOAD_DIR",str(ROOT/"private_uploads")))
app=FastAPI(title="Qureo Solver Portal")

@contextmanager
def db():
    if not DATABASE_URL: raise RuntimeError("DATABASE_URL is not configured")
    conn=psycopg.connect(DATABASE_URL.replace("postgres://","postgresql://",1),row_factory=dict_row,connect_timeout=10)
    try:
        yield conn; conn.commit()
    except Exception:
        conn.rollback(); raise
    finally: conn.close()

def migrate():
    for name in ("001_shared_accounts.sql","002_dynamic_curriculum.sql","003_portal_runtime.sql","004_bot_shared_accounts.sql"):
        with db() as c: c.execute((ROOT/"migrations"/name).read_text(encoding="utf-8"))

def valid_telegram(data):
    if not BOT_TOKEN or "hash" not in data: return False
    fields={k:str(v) for k,v in data.items() if k!="hash" and v is not None}
    check="\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret=hashlib.sha256(BOT_TOKEN.encode()).digest()
    expected=hmac.new(secret,check.encode(),hashlib.sha256).hexdigest()
    try: age=time.time()-int(data.get("auth_date",0))
    except (ValueError,TypeError): return False
    return hmac.compare_digest(expected,str(data["hash"])) and 0<=age<=86400

def make_cookie(uid,tid):
    exp=int(time.time())+604800; body=f"{uid}.{tid}.{exp}"
    sig=hmac.new(SESSION_SECRET.encode(),body.encode(),hashlib.sha256).hexdigest()
    return body+"."+sig

def parse_session(token):
    try:
        uid,tid,exp,sig=token.rsplit(".",3); body=f"{uid}.{tid}.{exp}"
        expected=hmac.new(SESSION_SECRET.encode(),body.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,sig) or int(exp)<time.time(): return None
        return uid,int(tid)
    except Exception: return None

def user_for(req):
    s=parse_session(req.cookies.get("qureo_session",""))
    if not s: raise HTTPException(401,"سجّل الدخول باستخدام تيليجرام.")
    with db() as c:
        u=c.execute("""SELECT u.id,u.display_name,t.telegram_user_id,t.telegram_username,
        COALESCE(s.status,'free') AS subscription_status FROM app_users u
        JOIN telegram_accounts t ON t.app_user_id=u.id LEFT JOIN subscriptions s ON s.app_user_id=u.id
        WHERE u.id=%s AND t.telegram_user_id=%s""",s).fetchone()
    if not u: raise HTTPException(401,"الحساب غير موجود.")
    return u

def admin(req):
    u=user_for(req)
    if not ADMIN_ID or u["telegram_user_id"]!=ADMIN_ID: raise HTTPException(403,"للإدارة فقط.")
    return u

class TelegramIn(BaseModel):
    id:int; first_name:str; auth_date:int; hash:str
    last_name:Optional[str]=None; username:Optional[str]=None; photo_url:Optional[str]=None
class YearIn(BaseModel): code:str; name:str
class SubjectIn(BaseModel): year_id:int; name:str
class ChapterIn(BaseModel): subject_id:int; number:int; title:str
class ReviewIn(BaseModel): decision:str
class TutorIn(BaseModel): chapter_id:int; question:str

@app.on_event("startup")
def startup():
    if DATABASE_URL and SESSION_SECRET and BOT_TOKEN: migrate()

@app.get("/")
def index(): return FileResponse(ROOT/"portal"/"index.html")
@app.get("/api/config")
def config(): return {"bot_username":BOT_USERNAME,"price":PRICE_TEXT,"vodafone_number":VODAFONE_NUMBER}
@app.post("/api/auth/telegram")
def login(p:TelegramIn):
    d=p.model_dump(exclude_none=True)
    if not valid_telegram(d): raise HTTPException(401,"فشل التحقق من حساب تيليجرام.")
    name=" ".join(x for x in [p.first_name,p.last_name] if x)
    with db() as c:
        old=c.execute("SELECT app_user_id FROM telegram_accounts WHERE telegram_user_id=%s",(p.id,)).fetchone()
        if old:
            uid=old["app_user_id"]; c.execute("UPDATE app_users SET display_name=%s WHERE id=%s",(name,uid))
            c.execute("UPDATE telegram_accounts SET telegram_username=%s WHERE telegram_user_id=%s",(p.username,p.id))
        else:
            uid=c.execute("INSERT INTO app_users(display_name) VALUES (%s) RETURNING id",(name,)).fetchone()["id"]
            c.execute("INSERT INTO telegram_accounts(telegram_user_id,app_user_id,telegram_username) VALUES (%s,%s,%s)",(p.id,uid,p.username))
        c.execute("INSERT INTO subscriptions(app_user_id,status) VALUES (%s,'free') ON CONFLICT DO NOTHING",(uid,))
    r=JSONResponse({"ok":True}); r.set_cookie("qureo_session",make_cookie(str(uid),p.id),httponly=True,secure=COOKIE_SECURE,samesite="lax",max_age=604800,path="/"); return r
@app.post("/api/logout")
def logout():
    r=JSONResponse({"ok":True}); r.delete_cookie("qureo_session",path="/"); return r
@app.get("/api/me")
def me(req:Request):
    u=user_for(req)
    with db() as c: n=c.execute("SELECT COUNT(*) AS n FROM chapter_access WHERE app_user_id=%s",(u["id"],)).fetchone()["n"]
    paid=u["subscription_status"]=="active"
    return {"name":u["display_name"],"paid":paid,"subscription":u["subscription_status"],"used_free_chapters":n,"free_remaining":max(0,FREE_CHAPTERS-n),"is_admin":bool(ADMIN_ID and u["telegram_user_id"]==ADMIN_ID)}
@app.get("/api/curriculum")
def curriculum(req:Request):
    user_for(req)
    with db() as c:
        return {"years":c.execute("SELECT id,code,name FROM curriculum_years WHERE is_active ORDER BY sort_order,id").fetchall(),
        "subjects":c.execute("SELECT id,curriculum_year_id,name FROM curriculum_subjects WHERE is_active ORDER BY sort_order,id").fetchall(),
        "chapters":c.execute("SELECT id,subject_id,chapter_number,title FROM curriculum_chapters WHERE is_active ORDER BY sort_order,chapter_number").fetchall()}
@app.post("/api/chapters/{cid}/open")
def open_chapter(cid:int,req:Request):
    u=user_for(req)
    with db() as c:
        ch=c.execute("""SELECT ch.id,ch.chapter_number,ch.title,s.name AS subject_name,y.name AS year_name
        FROM curriculum_chapters ch JOIN curriculum_subjects s ON s.id=ch.subject_id
        JOIN curriculum_years y ON y.id=s.curriculum_year_id WHERE ch.id=%s AND ch.is_active AND s.is_active AND y.is_active""",(cid,)).fetchone()
        if not ch: raise HTTPException(404,"الفصل غير موجود.")
        sub=c.execute("SELECT status FROM subscriptions WHERE app_user_id=%s",(u["id"],)).fetchone()
        paid=bool(sub and sub["status"]=="active")
        already=c.execute("SELECT 1 FROM chapter_access WHERE app_user_id=%s AND chapter_id=%s",(u["id"],cid)).fetchone()
        n=c.execute("SELECT COUNT(*) AS n FROM chapter_access WHERE app_user_id=%s",(u["id"],)).fetchone()["n"]
        if not already and not paid and n>=FREE_CHAPTERS: return {"allowed":False,"payment_required":True,"used":n}
        if not already: c.execute("INSERT INTO chapter_access(app_user_id,chapter_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",(u["id"],cid))
    return {"allowed":True,"payment_required":False,"chapter":ch,"used":n if already else n+1}
@app.post("/api/payments/proof")
async def proof(req:Request,file:UploadFile=File(...)):
    u=user_for(req)
    with db() as c:
        current=c.execute("SELECT status FROM subscriptions WHERE app_user_id=%s",(u["id"],)).fetchone()
    if current and current["status"]=="active": raise HTTPException(409,"اشتراكك الكامل مفعّل بالفعل.")
    types={"image/jpeg":".jpg","image/png":".png","application/pdf":".pdf"}
    if file.content_type not in types: raise HTTPException(415,"ارفع JPG أو PNG أو PDF.")
    raw=await file.read(8*1024*1024+1)
    if not raw or len(raw)>8*1024*1024: raise HTTPException(413,"الحد الأقصى 8 ميجابايت.")
    UPLOAD_DIR.mkdir(parents=True,exist_ok=True); key=uuid.uuid4().hex+types[file.content_type]
    (UPLOAD_DIR/key).write_bytes(raw)
    with db() as c:
        c.execute("INSERT INTO payment_submissions(app_user_id,proof_storage_key) VALUES (%s,%s)",(u["id"],key))
        c.execute("""INSERT INTO subscriptions(app_user_id,status) VALUES (%s,'pending_review')
        ON CONFLICT(app_user_id) DO UPDATE SET status='pending_review',updated_at=now()""",(u["id"],))
    return {"ok":True,"message":"وصل إثبات التحويل، وسيتم مراجعته."}
@app.get("/api/admin/summary")
def summary(req:Request):
    admin(req)
    with db() as c: return {"students":c.execute("SELECT COUNT(*) AS n FROM app_users").fetchone()["n"],"active_subscriptions":c.execute("SELECT COUNT(*) AS n FROM subscriptions WHERE status='active'").fetchone()["n"],"pending_payments":c.execute("SELECT COUNT(*) AS n FROM payment_submissions WHERE status='pending'").fetchone()["n"],"chapters":c.execute("SELECT COUNT(*) AS n FROM curriculum_chapters WHERE is_active").fetchone()["n"]}
@app.get("/api/admin/payments")
def payments(req:Request):
    admin(req)
    with db() as c: return c.execute("""SELECT p.id,p.created_at,u.display_name,t.telegram_user_id FROM payment_submissions p
    JOIN app_users u ON u.id=p.app_user_id JOIN telegram_accounts t ON t.app_user_id=u.id
    WHERE p.status='pending' ORDER BY p.created_at""").fetchall()
@app.get("/api/admin/payments/{pid}/proof")
def get_proof(pid:str,req:Request):
    admin(req)
    with db() as c: row=c.execute("SELECT proof_storage_key FROM payment_submissions WHERE id=%s",(pid,)).fetchone()
    if not row: raise HTTPException(404,"الطلب غير موجود.")
    path=(UPLOAD_DIR/row["proof_storage_key"]).resolve()
    if path.parent!=UPLOAD_DIR.resolve() or not path.is_file(): raise HTTPException(404,"الملف غير موجود.")
    return FileResponse(path)
@app.post("/api/admin/payments/{pid}/review")
def review(pid:str,p:ReviewIn,req:Request):
    a=admin(req)
    if p.decision not in ("approve","reject"): raise HTTPException(400,"قرار غير صحيح.")
    status="approved" if p.decision=="approve" else "rejected"; sub="active" if status=="approved" else "rejected"
    with db() as c:
        row=c.execute("UPDATE payment_submissions SET status=%s,reviewed_by=%s,reviewed_at=now() WHERE id=%s AND status='pending' RETURNING app_user_id",(status,a["telegram_user_id"],pid)).fetchone()
        if not row: raise HTTPException(404,"الطلب غير موجود أو تمت مراجعته.")
        c.execute("""INSERT INTO subscriptions(app_user_id,status,activated_at) VALUES (%s,%s,CASE WHEN %s='active' THEN now() ELSE NULL END)
        ON CONFLICT(app_user_id) DO UPDATE SET status=EXCLUDED.status,activated_at=EXCLUDED.activated_at,updated_at=now()""",(row["app_user_id"],sub,sub))
    return {"ok":True,"status":status}
@app.post("/api/admin/years")
def add_year(p:YearIn,req:Request):
    admin(req)
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,40}",p.code.strip()) or not p.name.strip(): raise HTTPException(400,"كود السنة والاسم مطلوبان.")
    with db() as c: return c.execute("INSERT INTO curriculum_years(code,name) VALUES (%s,%s) RETURNING id,code,name",(p.code.strip(),p.name.strip())).fetchone()
@app.post("/api/admin/subjects")
def add_subject(p:SubjectIn,req:Request):
    admin(req)
    if not p.name.strip(): raise HTTPException(400,"اسم المادة مطلوب.")
    with db() as c: return c.execute("INSERT INTO curriculum_subjects(curriculum_year_id,name) VALUES (%s,%s) RETURNING id,curriculum_year_id,name",(p.year_id,p.name.strip())).fetchone()
@app.post("/api/admin/chapters")
def add_chapter(p:ChapterIn,req:Request):
    admin(req)
    if p.number<1 or not p.title.strip(): raise HTTPException(400,"رقم الفصل وعنوانه مطلوبان.")
    with db() as c: return c.execute("INSERT INTO curriculum_chapters(subject_id,chapter_number,title) VALUES (%s,%s,%s) RETURNING id,subject_id,chapter_number,title",(p.subject_id,p.number,p.title.strip())).fetchone()

@app.post("/api/tutor")
def tutor(p:TutorIn,req:Request):
    u=user_for(req)
    api_key=os.getenv("OPENAI_API_KEY","")
    model=os.getenv("OPENAI_MODEL","")
    if not api_key or not model:
        raise HTTPException(503,"خدمة المساعدة الذكية لم يتم إعداد مفتاحها بعد.")
    question=p.question.strip()
    if not question or len(question)>5000:
        raise HTTPException(400,"اكتب سؤالك في حدود 5000 حرف.")
    with db() as c:
        ch=c.execute("""SELECT ch.title,s.name AS subject_name,y.name AS year_name
        FROM curriculum_chapters ch JOIN curriculum_subjects s ON s.id=ch.subject_id
        JOIN curriculum_years y ON y.id=s.curriculum_year_id WHERE ch.id=%s AND ch.is_active""",(p.chapter_id,)).fetchone()
        allowed=c.execute("SELECT 1 FROM chapter_access WHERE app_user_id=%s AND chapter_id=%s",(u["id"],p.chapter_id)).fetchone()
    if not ch or not allowed:
        raise HTTPException(403,"افتح الفصل من قائمة المناهج أولاً.")
    body={"model":model,"messages":[
        {"role":"system","content":"أنت مدرس مساعد ودود باللغة العربية. اشرح المفاهيم خطوة بخطوة، واستخدم مثالاً تعليمياً جديداً، ثم اسأل الطالب سؤال تدريب قصير. إذا أرسل الطالب سؤال اختبار أو تقييم مدرسي مطلوب منه حله، ساعده على فهم الفكرة ووجهه بخطوات وتلميحات بدلاً من تقديم إجابة جاهزة للتسليم. لا تدّعِ أنك دخلت منصة خارجية أو أكملت نشاطاً نيابة عنه. كن واضحاً إذا كانت المعلومات غير كافية."},
        {"role":"user","content":f"السنة: {ch['year_name']}\nالمادة: {ch['subject_name']}\nالفصل: {ch['title']}\nطلب الطالب: {question}"}
    ],"temperature":0.4}
    request=urllib.request.Request("https://api.openai.com/v1/chat/completions",data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+api_key,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(request,timeout=45) as response:
            result=json.loads(response.read().decode())
        answer=result["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        raise HTTPException(502,"تعذّر الاتصال بخدمة الشرح الذكي. راجع إعداد المفتاح أو رصيد الخدمة.")
    except Exception:
        raise HTTPException(502,"خدمة الشرح الذكي لم تستطع إكمال الطلب حالياً.")
    return {"answer":answer}

@app.get("/health")
def health():
    if not DATABASE_URL: return JSONResponse({"ok":False,"database":"not_configured"},status_code=503)
    with db() as c: c.execute("SELECT 1")
    return {"ok":True,"database":"connected"}
