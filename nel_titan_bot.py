"""
Nel-titan Telegram bot
- Promo-code registration with manual admin approval/rejection
- Admin-controlled demo signal messages every 3 minutes
- Random illustrative multipliers from 1.50x to 3.50x

IMPORTANT: Random multipliers are display-only examples, not predictions of
Aviator outcomes and not evidence of a verified signal or guaranteed win.
"""

import logging
import os
import random
from datetime import datetime, time
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = 8173040921
PROMO_CODE = "1w_92572"
TZ = ZoneInfo("Africa/Lagos")
SIGNAL_INTERVAL_SECONDS = 180

ASK_PLAYER_ID, ASK_PROMO_CODE = range(2)
pending_users = {}  # user_id -> {"player_id": str, "promo_code": str}
approved_users = set()
signal_job = None

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def is_admin(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id == ADMIN_ID)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id == ADMIN_ID:
        await update.message.reply_text(
            "👋 Welcome, Nel-titan admin.\n\n"
            "Commands:\n"
            "/pending - view pending registrations\n"
            "/startsignals - send the first demo signal now, then every 3 minutes\n"
            "/stopsignals - stop the signal schedule\n"
            "/status - show bot status\n"
            "/help - show help"
        )
        return ConversationHandler.END

    if user.id in approved_users:
        await update.message.reply_text(
            "✅ Your registration is approved.\nUse /signals to view the current demo signal format."
        )
        return ConversationHandler.END

    await update.message.reply_text(
        "👋 Welcome to NEL-TITAN AVIATOR VIP.\n\n"
        "To request access, use /register and submit your Player ID and promo code.\n"
        "Registration is subject to manual administrator review."
    )
    return ConversationHandler.END


async def register(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id == ADMIN_ID:
        await update.message.reply_text("Admin accounts do not need registration.")
        return ConversationHandler.END
    if user.id in approved_users:
        await update.message.reply_text("✅ Your registration is already approved.")
        return ConversationHandler.END

    await update.message.reply_text("Please enter your Player ID:")
    return ASK_PLAYER_ID


async def receive_player_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    player_id = update.message.text.strip()
    if not player_id or len(player_id) > 80:
        await update.message.reply_text("That Player ID doesn't look right. Please enter it again.")
        return ASK_PLAYER_ID
    context.user_data["player_id"] = player_id
    await update.message.reply_text("Now enter the promo code:")
    return ASK_PROMO_CODE


async def receive_promo_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    entered_code = update.message.text.strip()
    if entered_code != PROMO_CODE:
        await update.message.reply_text("❌ Promo code not recognised. Registration rejected. Use /register to try again.")
        return ConversationHandler.END

    player_id = context.user_data.get("player_id", "")
    pending_users[user.id] = {"player_id": player_id, "promo_code": entered_code}
    username = f"@{user.username}" if user.username else "(no username)"
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ ACCEPT", callback_data=f"approve:{user.id}"),
        InlineKeyboardButton("❌ REJECT", callback_data=f"reject:{user.id}"),
    ]])

    try:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                "🔔 NEW REGISTRATION REQUEST\n\n"
                f"👤 Name: {user.full_name}\n"
                f"🔗 Username: {username}\n"
                f"🆔 Telegram ID: {user.id}\n"
                f"🎮 Player ID submitted: {player_id}\n"
                f"🎟 Promo code: {entered_code}\n\n"
                "⚠️ Please review the details manually."
            ),
            reply_markup=keyboard,
        )
        await update.message.reply_text(
            "🕒 Your registration request has been sent to the administrator.\n"
            "You'll receive a message when it is accepted or rejected."
        )
    except Exception:
        logger.exception("Could not notify admin")
        await update.message.reply_text(
            "I couldn't reach the administrator. Ask the admin to open this bot and send /start, then try again."
        )
        pending_users.pop(user.id, None)
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Registration cancelled. Use /register whenever you're ready.")
    return ConversationHandler.END


async def review_registration(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.from_user.id != ADMIN_ID:
        await query.answer("Only the bot administrator can do this.", show_alert=True)
        return

    action, user_id_text = query.data.split(":", 1)
    user_id = int(user_id_text)
    details = pending_users.pop(user_id, None)
    if not details:
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text("This request has already been handled or is no longer pending.")
        return

    if action == "approve":
        approved_users.add(user_id)
        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "✅ REGISTRATION APPROVED!\n\n"
                "Your registration has been approved by the administrator.\n"
                "Use /signals to view the demo signal format.\n\n"
                "Note: displayed multipliers are randomly generated examples, not predictions."
            ),
        )
        await query.edit_message_text(query.message.text + "\n\n✅ APPROVED by admin.")
    else:
        await context.bot.send_message(
            chat_id=user_id,
            text="❌ Your registration request was not approved. Please contact the administrator if you think this was a mistake.",
        )
        await query.edit_message_text(query.message.text + "\n\n❌ REJECTED by admin.")


def random_multiplier() -> str:
    return f"{random.randint(150, 350) / 100:.2f}x"


async def send_demo_signal(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now(TZ)
    safe_example = random_multiplier()
    risk_example = random_multiplier()
    message = (
        "🔴 LIVE Public Trade\n\n"
        f"🕒 TIME ➜ {now.strftime('%I:%M %p').lstrip('0')}\n\n"
        f"🧠 EXAMPLE 1 ➜ {safe_example}\n"
        f"🧠 EXAMPLE 2 ➜ {risk_example}\n\n"
        "⚠️ RANDOM DISPLAY EXAMPLES — NOT PREDICTIONS OR VERIFIED SIGNALS."
    )
    # Send to approved users only.
    for user_id in list(approved_users):
        try:
            await context.bot.send_message(chat_id=user_id, text=message)
        except Exception:
            logger.exception("Could not send demo signal to user %s", user_id)


async def start_signals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global signal_job
    if not is_admin(update):
        await update.message.reply_text("This command is for the administrator only.")
        return
    if signal_job and not signal_job.removed:
        await update.message.reply_text("The 3-minute demo schedule is already running.")
        return

    await send_demo_signal(context)
    signal_job = context.job_queue.run_repeating(
        send_demo_signal,
        interval=SIGNAL_INTERVAL_SECONDS,
        first=SIGNAL_INTERVAL_SECONDS,
        name="nel_titan_demo_signals",
    )
    await update.message.reply_text(
        "▶️ Demo signal schedule started. First message sent; the next will be sent in 3 minutes."
    )


async def stop_signals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global signal_job
    if not is_admin(update):
        await update.message.reply_text("This command is for the administrator only.")
        return
    if signal_job:
        signal_job.schedule_removal()
        signal_job = None
    await update.message.reply_text("⏹ Demo signal schedule stopped.")


async def pending(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.message.reply_text("Admin only.")
        return
    if not pending_users:
        await update.message.reply_text("There are no pending registrations.")
        return
    lines = ["Pending Telegram user IDs:"]
    lines.extend(f"• {uid} — Player ID: {data['player_id']}" for uid, data in pending_users.items())
    await update.message.reply_text("\n".join(lines))


async def signals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in approved_users and user_id != ADMIN_ID:
        await update.message.reply_text("🔒 Access is available after administrator approval. Use /register first.")
        return
    await update.message.reply_text(
        "Signal sessions are admin-controlled. Random multipliers are examples only; "
        "they do not predict game results."
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update):
        await update.message.reply_text("Admin only.")
        return
    running = bool(signal_job and not signal_job.removed)
    await update.message.reply_text(
        f"Approved users: {len(approved_users)}\n"
        f"Pending registrations: {len(pending_users)}\n"
        f"3-minute schedule running: {'Yes' if running else 'No'}"
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/start - welcome\n"
        "/register - submit registration\n"
        "/signals - access signal information after approval\n"
        "/cancel - cancel registration\n\n"
        "Admin: /pending, /startsignals, /stopsignals, /status"
    )


def main():
    if not BOT_TOKEN:
        raise SystemExit("Set the BOT_TOKEN environment variable before running this bot.")

    app = Application.builder().token(BOT_TOKEN).build()
    registration = ConversationHandler(
        entry_points=[CommandHandler("register", register)],
        states={
            ASK_PLAYER_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_player_id)],
            ASK_PROMO_CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_promo_code)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(registration)
    app.add_handler(CallbackQueryHandler(review_registration, pattern=r"^(approve|reject):\d+$"))
    app.add_handler(CommandHandler("pending", pending))
    app.add_handler(CommandHandler("startsignals", start_signals))
    app.add_handler(CommandHandler("stopsignals", stop_signals))
    app.add_handler(CommandHandler("signals", signals))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("help", help_command))

    print("Nel-titan is running. Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()
