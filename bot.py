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

import db  # noqa: E402
import solver  # noqa: E402

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
VODAFONE_NUMBER = os.environ.get("VODAFONE_NUMBER", "01033828612")
FREE_CHAPTERS = int(os.environ.get("FREE_CHAPTERS", "4"))
PRICE_TEXT = os.environ.get("PRICE_TEXT", "30 جنيه")
SITE_URL = os.environ.get("SITE_URL", "https://qureo-solver.nimbusapps.ca")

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
        [InlineKeyboardButton("📚 المساعدة التعليمية", callback_data="menu:learning")],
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
        state = "اشتراك كامل مفعّل ✅" if user["paid"] else f"مجاني — الحد الأولي {FREE_CHAPTERS} فصول"
        await q.message.reply_text(
            f"حالة الحساب: {state}\nالفصول المسجلة: {user['chapters_done']}",
            reply_markup=home_keyboard(),
        )
    elif q.data == "menu:subscription":
        if user["paid"]:
            message = "اشتراكك الكامل مفعّل بالفعل ✅"
        else:
            message = (
                f"الحساب على الخطة المجانية حاليًا. بعد استهلاك {FREE_CHAPTERS} فصول "
                "ستظهر تعليمات طلب الاشتراك وإرسال إثبات الدفع."
            )
        await q.message.reply_text(message, reply_markup=home_keyboard())
    elif q.data == "menu:learning":
        await q.message.reply_text(
            "قسم المساعدة التعليمية مخصص لشرح الدروس والتدريب ومراجعة فهمك. "
            "لن ينفّذ الاختبارات أو التقييمات المدرسية بدلًا منك.",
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
    state = "اشتراك كامل مفعّل ✅" if user["paid"] else f"مجاني ({FREE_CHAPTERS} فصول)"
    await update.message.reply_text(
        f"الفصول المسجلة: {user['chapters_done']}\nالحالة: {state}",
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
    user = db.get_or_create_user(update.effective_user.id)
    if not user["site_username"]:
        await update.message.reply_text("افتح الموقع من زر «فتح الموقع وربط الحساب» أولاً.")
        return

    async with lock_for(user["id"]):
        user = db.get_user(user["id"])
        if not db.can_solve(user, FREE_CHAPTERS):
            await send_payment_info(update.message, user)
            return
        await update.message.reply_text(
            "تقدر تستخدم الخدمة للمساعدة في فهم المحتوى والتدريب. "
            "المنفّذ الحالي تجريبي ولا يرسل إجابات أو ينفّذ تقييمات على الموقع الخارجي."
        )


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
        lines.append(
            f"ID: {user['tg_id']} | @{user['site_username'] or 'غير مسجل'} | {status_text} | فصول: {user['chapters_done']}"
        )
    await update.message.reply_text("\n".join(lines))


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
    app.add_handler(CallbackQueryHandler(menu_callback, pattern=r"^menu:"))
    app.add_handler(CallbackQueryHandler(on_button, pattern=r"^(ok|no):"))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, on_payment_photo))
    app.run_polling()


if __name__ == "__main__":
    main()
