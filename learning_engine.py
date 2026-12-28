"""AI-assisted tutor with a chapter-scoped verified answer bank."""
import json, os, re, urllib.error, urllib.parse, urllib.request
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.getenv("DATABASE_URL", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
MATCH_THRESHOLD = float(os.getenv("QUESTION_MATCH_THRESHOLD", "0.88"))
VERIFY_THRESHOLD = float(os.getenv("ANSWER_VERIFY_THRESHOLD", "0.92"))

class LearningServiceError(RuntimeError):
    pass

@contextmanager
def _db():
    if not DATABASE_URL:
        raise LearningServiceError("قاعدة البيانات المشتركة غير مهيأة.")
    conn = psycopg.connect(DATABASE_URL.replace("postgres://", "postgresql://", 1),
                           row_factory=dict_row, connect_timeout=10)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def normalize_question(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", value)
    value = value.translate(str.maketrans({"أ":"ا","إ":"ا","آ":"ا","ى":"ي","ؤ":"و","ئ":"ي"}))
    value = re.sub(r"[؟?!،,.;:()\[\]{}«»\"']", " ", value)
    return re.sub(r"\s+", " ", value).strip()

def _gemini_json(prompt: str) -> dict:
    if not GEMINI_API_KEY:
        raise LearningServiceError("مفتاح Gemini غير مضاف في إعدادات الاستضافة.")
    model = urllib.parse.quote(GEMINI_MODEL, safe="-._")
    url = ("https://generativelanguage.googleapis.com/v1beta/models/" + model
           + ":generateContent?key=" + urllib.parse.quote(GEMINI_API_KEY, safe=""))
    payload = {"contents":[{"role":"user","parts":[{"text":prompt}]}],
               "generationConfig":{"temperature":0.2,"responseMimeType":"application/json"}}
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=50) as response:
            data = json.loads(response.read().decode("utf-8"))
        result = json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
        if not isinstance(result, dict):
            raise ValueError("Expected JSON object")
        return result
    except urllib.error.HTTPError as exc:
        raise LearningServiceError("تعذّر الاتصال بـ Gemini. راجع المفتاح واسم النموذج وحدود الاستخدام.") from exc
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise LearningServiceError("وصل رد غير مفهوم من خدمة الذكاء الاصطناعي.") from exc
    except Exception as exc:
        raise LearningServiceError("خدمة الذكاء الاصطناعي غير متاحة حاليًا.") from exc

def _chapter_context(chapter_id: int) -> dict:
    with _db() as conn:
        row = conn.execute(
            """SELECT ch.id, ch.title AS chapter_title, s.name AS subject_name, y.name AS year_name
               FROM curriculum_chapters ch
               JOIN curriculum_subjects s ON s.id=ch.subject_id
               JOIN curriculum_years y ON y.id=s.curriculum_year_id
               WHERE ch.id=%s AND ch.is_active AND s.is_active AND y.is_active""",
            (chapter_id,)).fetchone()
    if not row:
        raise LearningServiceError("الفصل المحدد غير موجود أو غير نشط.")
    return dict(row)

def _find_saved(chapter_id: int, normalized: str):
    with _db() as conn:
        row = conn.execute(
            """SELECT id, answer_text, explanation, 'exact' AS match_type
               FROM question_bank WHERE chapter_id=%s AND normalized_question=%s
               AND status='verified' LIMIT 1""", (chapter_id, normalized)).fetchone()
        if row:
            conn.execute("UPDATE question_bank SET hit_count=hit_count+1 WHERE id=%s", (row["id"],))
            return dict(row)
        if len(normalized) >= 18:
            row = conn.execute(
                """SELECT id, answer_text, explanation, similarity(normalized_question,%s) AS score,
                          'similar' AS match_type
                   FROM question_bank WHERE chapter_id=%s AND status='verified'
                     AND similarity(normalized_question,%s) >= %s
                   ORDER BY score DESC LIMIT 1""",
                (normalized, chapter_id, normalized, MATCH_THRESHOLD)).fetchone()
            if row:
                conn.execute("UPDATE question_bank SET hit_count=hit_count+1 WHERE id=%s", (row["id"],))
                return dict(row)
    return None

def answer_question(chapter_id: int, question: str) -> dict:
    question = (question or "").strip()
    if not question or len(question) > 5000:
        raise LearningServiceError("اكتب سؤالًا واضحًا في حدود 5000 حرف.")
    normalized = normalize_question(question)
    if len(normalized) < 3:
        raise LearningServiceError("السؤال قصير جدًا.")
    chapter = _chapter_context(chapter_id)
    saved = _find_saved(chapter_id, normalized)
    if saved:
        return {"answer":saved["answer_text"],"explanation":saved["explanation"],
                "source":"database","match_type":saved["match_type"],"saved":True}

    context = (f"السنة الدراسية: {chapter['year_name']}\nالمادة: {chapter['subject_name']}\n"
               f"الفصل: {chapter['chapter_title']}\nسؤال الطالب: {question}")
    draft = _gemini_json(
        "أنت مدرس مساعد دقيق باللغة العربية. ساعد الطالب على فهم السؤال والمفهوم والخطوات، "
        "مع مثال تدريبي عند الحاجة. لا تنفذ اختبارًا أو تقييمًا مدرسيًا مطلوبًا من الطالب تسليمه؛ "
        "في هذه الحالة قدم تلميحات وخطوات تفكير بدل إجابة جاهزة. إذا كانت المعطيات غير كافية فقل ذلك. "
        "أخرج JSON فقط بالمفاتيح answer و explanation و confidence (من 0 إلى 1) "
        "و suitable_for_bank (boolean).\n\n" + context)
    answer = str(draft.get("answer", "")).strip()
    explanation = str(draft.get("explanation", "")).strip()
    try:
        confidence = float(draft.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0.0
    if not answer:
        raise LearningServiceError("لم يتمكن المساعد من إعداد شرح مناسب للسؤال.")

    review = _gemini_json(
        "أنت مراجع أكاديمي مستقل. راجع الإجابة المقترحة مقارنة بالسؤال والسياق. ارفضها عند وجود "
        "خطأ أو تخمين أو نقص جوهري، وارفض الإجابة الجاهزة لتقييم مدرسي مطلوب تسليمه. "
        "لا تعتبر ثقة النموذج السابق دليلًا. أخرج JSON فقط بالمفاتيح approved (boolean)، "
        "confidence (من 0 إلى 1)، و reason.\n\n" + context + "\n\nالإجابة المقترحة:\n"
        + answer + "\n\nالشرح:\n" + explanation)
    try:
        review_score = float(review.get("confidence", 0))
    except (TypeError, ValueError):
        review_score = 0.0
    approved = (review.get("approved") is True
                and draft.get("suitable_for_bank") is True
                and min(confidence, review_score) >= VERIFY_THRESHOLD)
    if approved:
        with _db() as conn:
            conn.execute(
                """INSERT INTO question_bank
                   (chapter_id,question_text,normalized_question,answer_text,explanation,
                    status,verification_score,source,model_name)
                   VALUES (%s,%s,%s,%s,%s,'verified',%s,'ai',%s)
                   ON CONFLICT (chapter_id,normalized_question) DO UPDATE SET
                     question_text=EXCLUDED.question_text, answer_text=EXCLUDED.answer_text,
                     explanation=EXCLUDED.explanation, status='verified',
                     verification_score=EXCLUDED.verification_score, source='ai',
                     model_name=EXCLUDED.model_name, updated_at=now()""",
                (chapter_id, question, normalized, answer, explanation,
                 min(confidence, review_score), GEMINI_MODEL))
    return {"answer":answer,"explanation":explanation,"source":"gemini",
            "match_type":None,"saved":approved,
            "verification":"verified" if approved else "not_saved"}
