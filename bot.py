import asyncio
import logging
import os

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()

if os.environ.get('DATABASE_URL'):
    import db_postgres as db  # noqa: E402
else:
    import db  # noqa: E402
import solver  # noqa: E402
import learning_engine  # noqa: E402

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
VODAFONE_NUMBER = os.environ.get("VODAFONE_NUMBER", "01033828612")
FREE_CHAPTERS = int(os.environ.get("FREE_CHAPTERS", "4"))
PRICE_TEXT = os.environ.get("PRICE_TEXT", "30 جنيه")
SITE_URL = os.environ.get("SITE_URL", "https://qureo-solver.prod.page")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")
_locks = {}


def lock_for(user_id):
    return _locks.setdefault(user_id, asyncio.Lock())


def is_admin(tg_id):
    return tg_id == ADMIN_ID


def home_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🌐 فتح الموقع وربط الحساب", url=SITE_URL)],
        [
            InlineKeyboardButton("📊 حالة الحساب", callback_data="menu:status"),
            InlineKeyboardButton("💳 الاشتراك", callback_data="menu:subscription"),
        ],
        [InlineKeyboardButton("📚 المناهج والفصول", callback_data="menu:curriculum")],
        [InlineKeyboardButton("🧠 المساعدة التعليمية", callback_data="menu:learning")],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.get_or_create_user(update.effective_user.id)
    await update.message.reply_text(
        "أهلاً بيك في Qureo Solver. اختار الخدمة من الأزرار الموجودة تحت.",
        reply_markup=home_keyboard(),
    )


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    user = db.get_or_create_user(q.from_user.id)

    if q.data == "menu:status":
        used = db.chapter_access_count(user["id"])
        state = "اشتراك كامل مفعّل ✅" if user["paid"] else f"مجاني — {max(0, FREE_CHAPTERS-used)} فصول مجانية متبقية"
        await q.message.reply_text(
            f"حالة الحساب: {state}\\nالفصول التي فتحتها: {used}",
            reply_markup=home_keyboard(),
        )
    elif q.data == "menu:subscription":
        if user["paid"]:
            message = "اشتراكك الكامل مفعّل بالفعل ✅"
        elif db.chapter_access_count(user["id"]) >= FREE_CHAPTERS:
            await send_payment_info(q.message, user)
            return
        else:
            remaining = FREE_CHAPTERS - db.chapter_access_count(user["id"])
            message = (
                f"الاشتراك الكامل بـ {PRICE_TEXT}.\n"
                f"رقم فودافون كاش: {VODAFONE_NUMBER}\n"
                f"رقم التواصل: {VODAFONE_NUMBER}\n"
                f"متبقي لك {remaining} فصول مجانية."
            )
        await q.message.reply_text(message, reply_markup=home_keyboard())
    elif q.data == "menu:curriculum":
        await show_years(q.message)
    elif q.data == "menu:learning":
        await q.message.reply_text(
            "افتح فصلًا من قائمة المناهج أولًا، ثم أرسل سؤالك هنا. "
            "المساعد يشرح المفاهيم ويدرّبك، ولا ينفّذ التقييمات المدرسية بدلًا منك.",
            reply_markup=home_keyboard(),
        )


async def account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_or_create_user(update.effective_user.id)
    if not context.args:
        await update.message.reply_text("افتح الموقع من زر «فتح الموقع وربط الحساب».")
        return
    db.set_site_username(user["id"], context.args[0][:100])
    await update.message.reply_text("تمام، اتسجّل اسم الحساب. استخدم الأزرار لمتابعة حسابك.")


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_or_create_user(update.effective_user.id)
    used = db.chapter_access_count(user["id"])
    state = "اشتراك كامل مفعّل ✅" if user["paid"] else f"مجاني — {max(0, FREE_CHAPTERS-used)} فصول مجانية متبقية"
    await update.message.reply_text(
        f"الفصول التي فتحتها: {used}\\nالحالة: {state}",
        reply_markup=home_keyboard(),
    )


async def send_payment_info(message, user):
    code = db.get_or_create_pay_code(user["id"])
    await message.reply_text(
        f"انتهت الفصول المجانية ({FREE_CHAPTERS}).\n\n"
        f"للاشتراك الكامل:\n"
        f"1) حوّل {PRICE_TEXT} على فودافون كاش: {VODAFONE_NUMBER}\n"
        f"2) رقم التواصل: {VODAFONE_NUMBER}\n"
        f"3) كود حسابك: {code}\n"
        "4) ابعت صورة التحويل هنا لمراجعتها."
    )


async def solve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار «المناهج والفصول»، وافتح الفصل الذي تريد المذاكرة فيه، ثم أرسل سؤالك هنا.",
        reply_markup=home_keyboard(),
    )


async def handle_learning_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chapter_id = context.user_data.get("active_chapter_id")
    if not chapter_id:
        await update.message.reply_text(
            "افتح الفصل أولًا من «المناهج والفصول»، وبعدها ابعت سؤالك."
        )
        return
    question = (update.message.text or "").strip()
    if not question:
        return
    waiting = await update.message.reply_text("جاري البحث في بنك الأسئلة...")
    try:
        result = await asyncio.to_thread(
            learning_engine.answer_question, int(chapter_id), question
        )
        source = "من قاعدة البيانات" if result.get("source") == "database" else "من Gemini"
        saved = " وتم اعتمادها للحفظ" if result.get("saved") else ""
        answer = result.get("answer", "")
        explanation = result.get("explanation", "")
        response = f"{answer}\n\n{explanation}\n\n— المصدر: {source}{saved}"
        await waiting.edit_text(response[:4000])
    except learning_engine.LearningServiceError as exc:
        await waiting.edit_text(str(exc))
    except Exception:
        log.exception("Learning question failed")
        await waiting.edit_text("حصل خطأ أثناء معالجة السؤال. حاول مرة أخرى لاحقًا.")


async def on_payment_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_or_create_user(update.effective_user.id)
    code = db.pending_code_for(user["id"])
    if not code:
        await update.message.reply_text("مفيش كود دفع معلّق. اكتب /solve الأول.")
        return
    tg = update.effective_user
    caption = (
        f"طلب اشتراك\nالاسم: {tg.full_name}\nTelegram ID: {tg.id}\n"
        f"الكود: {code}"
    )
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ قبول الاشتراك", callback_data=f"ok:{code}"),
        InlineKeyboardButton("❌ رفض", callback_data=f"no:{code}"),
    ]])
    if update.message.photo:
        await context.bot.send_photo(
            ADMIN_ID, update.message.photo[-1].file_id, caption=caption, reply_markup=kb
        )
    else:
        await context.bot.send_document(
            ADMIN_ID, update.message.document.file_id, caption=caption, reply_markup=kb
        )
    await update.message.reply_text("استلمنا إثبات التحويل، وسيتم مراجعته.")


async def _approve(context, code):
    user = db.approve_code(code)
    if user:
        await context.bot.send_message(
            user["tg_id"], "تم تفعيل اشتراكك الكامل."
        )
    return user


async def _reject(context, code):
    user = db.reject_code(code)
    if user:
        await context.bot.send_message(
            user["tg_id"], "لم يتم اعتماد إثبات التحويل. تواصل مع الإدارة للمراجعة."
        )
    return user


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.id):
        await q.answer("مش مسموح.", show_alert=True)
        return
    action, code = q.data.split(":", 1)
    user = await (_approve(context, code) if action == "ok" else _reject(context, code))
    await q.answer()
    result = "اتقبل ✅" if action == "ok" else "اترفض ❌"
    if not user:
        result = "الكود ده اتعالج قبل كده."
    await q.edit_message_caption(f"{q.message.caption}\n\nالنتيجة: {result}")


async def approve_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("اكتب: /approve كود_الدفع")
        return
    user = await _approve(context, context.args[0])
    await update.message.reply_text("اتفتح الاشتراك الكامل ✅" if user else "الكود غير صالح أو مستخدم.")


async def grant_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("استخدم: /grant Telegram_ID")
        return
    user = db.get_user_by_tg_id(int(context.args[0]))
    if not user:
        await update.message.reply_text("مش لاقي طالب بالـ Telegram ID ده.")
        return
    db.set_paid(user["id"], True)
    await update.message.reply_text(f"تم تفعيل الاشتراك الكامل للطالب {user['tg_id']}.")


async def revoke_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("استخدم: /revoke Telegram_ID")
        return
    user = db.get_user_by_tg_id(int(context.args[0]))
    if not user:
        await update.message.reply_text("مش لاقي طالب بالـ Telegram ID ده.")
        return
    db.set_paid(user["id"], False)
    await update.message.reply_text(f"تم إيقاف الاشتراك الكامل للطالب {user['tg_id']}.")


async def users_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    users = db.list_users(limit=30)
    if not users:
        await update.message.reply_text("مفيش طلاب مسجلين لسه.")
        return
    lines = ["آخر الطلاب المسجلين:"]
    for user in users:
        status_text = "كامل" if user["paid"] else "مجاني"
        used = db.chapter_access_count(user["id"])
        lines.append(
            f"ID: {user['tg_id']} | @{user['site_username'] or 'غير مسجل'} | {status_text} | فصول مفتوحة: {used}"
        )
    await update.message.reply_text("\n".join(lines))



async def show_years(message):
    years = db.list_years()
    if not years:
        await message.reply_text("لسه مفيش سنوات دراسية مضافة. الإدارة تقدر تضيفها بأمر /addyear.")
        return
    rows = [[InlineKeyboardButton(y["name"], callback_data=f"curr:year:{y['id']}")] for y in years]
    await message.reply_text("اختار السنة الدراسية:", reply_markup=InlineKeyboardMarkup(rows))


async def curriculum_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    user = db.get_or_create_user(q.from_user.id)
    parts = q.data.split(":")
    if parts[1] == "years":
        await show_years(q.message)
        return
    if parts[1] == "year":
        year_id = int(parts[2])
        db.set_user_year(user["id"], year_id)
        subjects = db.list_subjects(year_id)
        if not subjects:
            await q.message.reply_text("مفيش مواد مضافة للسنة دي لسه.")
            return
        rows = [[InlineKeyboardButton(x["name"], callback_data=f"curr:subject:{x['id']}")] for x in subjects]
        rows.append([InlineKeyboardButton("↩️ تغيير السنة", callback_data="curr:years")])
        await q.message.reply_text("اختار المادة:", reply_markup=InlineKeyboardMarkup(rows))
        return
    if parts[1] == "subject":
        subject_id = int(parts[2])
        chapters = db.list_chapters(subject_id)
        if not chapters:
            await q.message.reply_text("مفيش فصول مضافة للمادة دي لسه.")
            return
        rows = [[InlineKeyboardButton(f"الفصل {x['chapter_number']}: {x['title']}", callback_data=f"curr:chapter:{x['id']}")] for x in chapters]
        rows.append([InlineKeyboardButton("↩️ اختيار سنة/مادة أخرى", callback_data="curr:years")])
        await q.message.reply_text("اختار الفصل:", reply_markup=InlineKeyboardMarkup(rows))
        return
    if parts[1] == "chapter":
        chapter_id = int(parts[2])
        chapter = db.get_chapter_details(chapter_id)
        if not chapter:
            await q.message.reply_text("الفصل غير موجود أو تم حذفه.")
            return
        allowed, used = db.open_chapter_for_user(user["id"], chapter_id, FREE_CHAPTERS)
        if not allowed:
            await send_payment_info(q.message, user)
            return
        context.user_data["active_chapter_id"] = chapter_id
        remaining = max(0, FREE_CHAPTERS - used)
        await q.message.reply_text(
            f"📘 {chapter['year_name']}\n"
            f"المادة: {chapter['subject_name']}\n"
            f"الفصل {chapter['chapter_number']}: {chapter['title']}\n\n"
            "الفصل اتضاف لحسابك. تقدر تستخدم المساعدة التعليمية لشرح المفاهيم والتدريب على أسئلة مشابهة.\n"
            + (f"متبقي {remaining} من الفصول المجانية." if not user["paid"] else "اشتراكك الكامل مفعّل."),
            reply_markup=home_keyboard(),
        )


async def addyear_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    raw = update.message.text.partition(" ")[2]
    parts = [x.strip() for x in raw.split("|", 1)]
    if len(parts) != 2 or not all(parts):
        await update.message.reply_text("استخدم: /addyear كود_السنة | اسم السنة الدراسية")
        return
    try:
        db.add_year(parts[0], parts[1])
        await update.message.reply_text("تمت إضافة السنة الدراسية.")
    except Exception:
        await update.message.reply_text("تعذرت الإضافة؛ تأكد أن كود السنة غير مستخدم.")


async def addsubject_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    parts = [x.strip() for x in update.message.text.partition(" ")[2].split("|", 1)]
    if len(parts) != 2 or not all(parts):
        await update.message.reply_text("استخدم: /addsubject كود_السنة | اسم المادة")
        return
    year = db.get_year_by_code(parts[0])
    if not year:
        await update.message.reply_text("كود السنة غير موجود. أضف السنة أولاً.")
        return
    try:
        db.add_subject(year["id"], parts[1])
        await update.message.reply_text("تمت إضافة المادة.")
    except Exception:
        await update.message.reply_text("المادة موجودة بالفعل أو تعذرت الإضافة.")


async def addchapter_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    parts = [x.strip() for x in update.message.text.partition(" ")[2].split("|", 3)]
    if len(parts) != 4 or not all(parts) or not parts[2].isdigit() or int(parts[2]) < 1:
        await update.message.reply_text("استخدم: /addchapter كود_السنة | اسم المادة | رقم الفصل | عنوان الفصل")
        return
    year = db.get_year_by_code(parts[0])
    subject = db.get_subject(year["id"], parts[1]) if year else None
    if not subject:
        await update.message.reply_text("السنة أو المادة غير موجودة. أضفهما أولاً.")
        return
    try:
        db.add_chapter(subject["id"], int(parts[2]), parts[3])
        await update.message.reply_text("تمت إضافة الفصل.")
    except Exception:
        await update.message.reply_text("رقم الفصل مكرر في المادة أو تعذرت الإضافة.")


def main():
    db.init()
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("account", account))
    app.add_handler(CommandHandler("solve", solve))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("approve", approve_cmd))
    app.add_handler(CommandHandler("grant", grant_cmd))
    app.add_handler(CommandHandler("revoke", revoke_cmd))
    app.add_handler(CommandHandler("users", users_cmd))
    app.add_handler(CommandHandler("addyear", addyear_cmd))
    app.add_handler(CommandHandler("addsubject", addsubject_cmd))
    app.add_handler(CommandHandler("addchapter", addchapter_cmd))
    app.add_handler(CallbackQueryHandler(curriculum_callback, pattern=r"^curr:"))
    app.add_handler(CallbackQueryHandler(menu_callback, pattern=r"^menu:"))
    app.add_handler(CallbackQueryHandler(on_button, pattern=r"^(ok|no):"))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, on_payment_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_learning_question))
    app.run_polling()


if __name__ == "__main__":
    main()
