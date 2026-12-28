# تشغيل Qureo Solver على Blitz

## الخدمات المطلوبة

أنشئ خدمتين من نفس مستودع GitHub والفرع الذي يحتوي على دعم PostgreSQL وGemini:

1. **Qureo Portal** — خدمة Web.
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn portal.app:app --host 0.0.0.0 --port ${PORT:-8080}`
   - Health check path: `/health`

2. **Qureo Bot** — خدمة Background / Worker.
   - Build command: `pip install -r requirements.txt`
   - Start command: `python bot.py`

لا تشغّل البوت كخدمة Web، ولا تشغّل Uvicorn في خدمة البوت.

## قاعدة البيانات

أنشئ PostgreSQL واحدة فقط، واربطها بالخدمتين. يجب أن تكون قيمة `DATABASE_URL` نفسها في إعدادات الخدمتين. عند بدء كل خدمة، يطبّق الكود migrations من 001 إلى 005 تلقائيًا.

لا تنسخ رابط قاعدة البيانات إلى GitHub أو ترسله في المحادثات.

## متغيرات خدمة الموقع (Qureo Portal)

- `DATABASE_URL` — يفضّل ربط قاعدة Blitz بها كمتغير injected.
- `BOT_TOKEN` — توكن البوت، سرّي.
- `BOT_USERNAME` — اسم البوت بدون @.
- `ADMIN_ID` — رقم حساب الإدارة على Telegram.
- `SESSION_SECRET` — سر عشوائي طويل لتوقيع جلسات الدخول.
- `GEMINI_API_KEY` — مفتاح Gemini.
- `GEMINI_MODEL` — اسم نموذج متاح في مشروع Gemini، مثل `gemini-2.5-flash`.
- `COOKIE_SECURE=1`
- `PRIVATE_UPLOAD_DIR=/persistent/private_uploads` إذا كانت مساحة التخزين الدائمة مفعّلة.
- اختياري: `FREE_CHAPTERS=4`, `VODAFONE_NUMBER`, `PRICE_TEXT`.

## متغيرات خدمة البوت (Qureo Bot)

- `DATABASE_URL` — نفس قاعدة البيانات المشتركة.
- `BOT_TOKEN`
- `ADMIN_ID`
- `SITE_URL` — رابط الموقع العام بعد نشر خدمة الويب.
- `GEMINI_API_KEY`
- `GEMINI_MODEL`
- اختياري: `FREE_CHAPTERS=4`, `VODAFONE_NUMBER`, `PRICE_TEXT`.

## ترتيب الإطلاق والاختبار

1. انشر خدمة البوت أولًا بعد التأكد من وجود `DATABASE_URL` وبيانات البوت وGemini.
2. راجع Logs وتأكد من انتهاء تشغيل migrations وعدم ظهور أخطاء اتصال PostgreSQL.
3. انشر خدمة الموقع بعد إضافة متغيراته.
4. افتح `/health`؛ يجب أن يرجع `ok: true` و`database: connected`.
5. اختبر تسجيل Telegram، ربط حساب البوت والموقع، فتح فصل مجاني، وطلب اشتراك تجريبي قبل استقبال مدفوعات حقيقية.
6. اختبر سؤالًا تعليميًا في فصل تجريبي، ثم أعد السؤال للتأكد من أن الإجابة المعتمدة تُقرأ من بنك PostgreSQL.

## التخزين وإثباتات الدفع

ملفات إثبات الدفع في هذا الإصدار تُكتب في `PRIVATE_UPLOAD_DIR` على القرص. يجب أن يكون هذا المسار على قرص دائم خاص تابع لخدمة الموقع، وألا يكون مجلدًا عامًا. إذا لم توفّر الاستضافة قرصًا دائمًا، فلا تعتمد على رفع الإثباتات قبل تغيير التخزين إلى خدمة دائمة.

## تنبيهات

- لا تضع أي توكن أو مفتاح أو كلمة مرور في ملفات GitHub.
- لا تشارك `DATABASE_URL` أو `GEMINI_API_KEY` في المحادثات.
- مراجعة Gemini الآلية تقلل الأخطاء لكنها لا تضمن صحة كل إجابة؛ راجع الملاحظات قبل اعتماد البنك.
- المساعد مخصص للشرح والتدريب، ولا يسجل الدخول إلى حسابات Qureo الخارجية أو ينفّذ تقييمات مدرسية نيابة عن الطالب.
