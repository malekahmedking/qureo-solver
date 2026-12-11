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

import db  # noqa: E402  (بعد load_dotenv عشان DB_PATH)
import solver  # noqa: E402

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
VODAFONE_NUMBER = os.environ.get("VODAFONE_NUMBER", "ضع_الرقم_هنا")
FREE_CHAPTERS = int(os.environ.get("FREE_CHAPTERS", "4"))
PRICE_TEXT = os.environ.get("PRICE_TEXT", "المبلغ")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")

_locks = {}  # قفل لكل مستخدم عشان مفيش تنفيذين في نفس الوقت


def lock_for(user_id):
    return _locks.setdefault(user_id, asyncio.Lock())


def is_admin(tg_id):
    return tg_id == ADMIN_ID


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.get_or_create_user(update.effective_user.id)
    await update.message.reply_text(
        "أهلاً! أول %d فصول مجاناً.\n\n"
        "1) اكتب: /account اسم_المستخدم_على_الموقع\n"
        "2) اكتب: /solve عشان نبدأ\n"
        "3) /status لمتابعة التقدم" % FREE_CHAPTERS
    )


async def account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_or_create_user(update.effective_user.id)
    if not context.args:
        await update.message.reply_text("اكتب كده: /account اسم_المستخدم")
        return
    db.set_site_username(user["id"], context.args[0][:100])
    await update.message.reply_text("تمام، اتسجّل الحساب. اكتب /solve عشان نبدأ.")


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_or_create_user(update.effective_user.id)
    state = "مفتوح بالكامل ✅" if user["paid"] else f"مجاني ({FREE_CHAPTERS} فصول)"
    await update.message.reply_text(
        f"الفصول المنفذة: {user['chapters_done']}\nالحالة: {state}"
    )


async def send_payment_info(message, user):
    code = db.get_or_create_pay_code(user["id"])
    await message.reply_text(
        f"خلّصت الفصول المجانية ({FREE_CHAPTERS}).\n\n"
        f"لو عايز تكمّل:\n"
        f"1) حوّل {PRICE_TEXT} على فودافون كاش: {VODAFONE_NUMBER}\n"
        f"2) كود حسابك: {code}\n"
        f"3) ابعت هنا صورة التحويل وبعدها هنفتحلك الحساب."
    )


async def solve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_or_create_user(update.effective_user.id)
    if not user["site_username"]:
        await update.message.reply_text("الأول اكتب: /account اسم_المستخدم")
        return

    async with lock_for(user["id"]):
        while True:
            user = db.get_user(user["id"])
            if not db.can_solve(user, FREE_CHAPTERS):
                await send_payment_info(update.message, user)
                return
            chapter_no = user["chapters_done"] + 1
            try:
                msg = await asyncio.to_thread(
                    solver.run_chapter, user["site_username"], chapter_no
                )
            except solver.NoMoreChapters:
                await update.message.reply_text("خلّصنا كل الفصول 🎉")
                return
            except Exception:
                log.exception("solver failed")
                await update.message.reply_text(
                    "حصلت مشكلة وإحنا بنحل الفصل. جرّب /solve تاني بعد شوية."
                )
                return
            db.record_chapter(user["id"])
            await update.message.reply_text(f"✅ {msg}")


async def on_payment_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = db.get_or_create_user(update.effective_user.id)
    code = db.pending_code_for(user["id"])
    if not code:
        await update.message.reply_text("مفيش كود دفع على حسابك لسه. اكتب /solve الأول.")
        return
    tg = update.effective_user
    caption = (
        f"طلب فتح حساب\nالاسم: {tg.full_name}\nTelegram ID: {tg.id}\n"
        f"الكود: {code}"
    )
    kb = InlineKeyboardMarkup(
        [[
            InlineKeyboardButton("✅ قبول", callback_data=f"ok:{code}"),
            InlineKeyboardButton("❌ رفض", callback_data=f"no:{code}"),
        ]]
    )
    if update.message.photo:
        await context.bot.send_photo(
            ADMIN_ID, update.message.photo[-1].file_id, caption=caption, reply_markup=kb
        )
    else:
        await context.bot.send_document(
            ADMIN_ID, update.message.document.file_id, caption=caption, reply_markup=kb
        )
    await update.message.reply_text("استلمنا صورة التحويل، هنراجعها ونفتحلك الحساب.")


async def _approve(context, code):
    user = db.approve_code(code)
    if user:
        await context.bot.send_message(
            user["tg_id"], "تم فتح حسابك بالكامل ✅ اكتب /solve لتكمّل."
        )
    return user


async def _reject(context, code):
    user = db.reject_code(code)
    if user:
        await context.bot.send_message(
            user["tg_id"],
            "ما قدرناش نتأكد من التحويل. ابعت صورة أوضح أو كلّمنا.",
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
        await update.message.reply_text("اكتب: /approve الكود")
        return
    user = await _approve(context, context.args[0])
    await update.message.reply_text("اتفتح الحساب ✅" if user else "كود غلط أو اتستخدم قبل كده.")


def main():
    db.init()
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("account", account))
    app.add_handler(CommandHandler("solve", solve))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("approve", approve_cmd))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, on_payment_photo))
    app.run_polling()


if __name__ == "__main__":
    main()
