import logging
from datetime import datetime, timedelta

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    filters,
    ContextTypes,
)

from google_calendar import create_meeting, get_available_slots
from config import BOT_TOKEN, OWNER_NAME, OWNER_TELEGRAM_ID

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

# Conversation states
(
    ASK_NAME,
    ASK_PHONE,
    ASK_EMAIL,
    ASK_TOPIC,
    ASK_DURATION,
    ASK_DATE,
    ASK_TIME,
    CONFIRM,
) = range(8)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text(
        f"Добро пожаловать! Это система записи на встречу с {OWNER_NAME}.\n\n"
        "Пожалуйста, представьтесь — как вас зовут?"
    )
    return ASK_NAME


async def receive_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = update.message.text.strip()
    context.user_data["name"] = name
    await update.message.reply_text(
        f"Спасибо, {name}. Пожалуйста, укажите ваш номер телефона."
    )
    return ASK_PHONE


async def receive_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["phone"] = update.message.text.strip()
    await update.message.reply_text("Спасибо. Пожалуйста, укажите вашу электронную почту.")
    return ASK_EMAIL


async def receive_email(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    email = update.message.text.strip()
    if "@" not in email or "." not in email:
        await update.message.reply_text(
            "Некорректный email. Пожалуйста, введите правильный адрес."
        )
        return ASK_EMAIL
    context.user_data["email"] = email
    await update.message.reply_text("Спасибо. Укажите тему встречи.")
    return ASK_TOPIC


async def receive_topic(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["topic"] = update.message.text.strip()
    keyboard = [
        [InlineKeyboardButton("15 минут", callback_data="dur_15")],
        [InlineKeyboardButton("30 минут", callback_data="dur_30")],
        [InlineKeyboardButton("45 минут", callback_data="dur_45")],
    ]
    await update.message.reply_text(
        "Спасибо. Выберите длительность встречи:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return ASK_DURATION


async def receive_duration(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["duration"] = int(query.data.split("_")[1])

    # Offer the next 7 working days (Mon–Fri)
    keyboard = []
    day = datetime.now() + timedelta(days=1)
    while len(keyboard) < 7:
        if day.weekday() < 5:
            keyboard.append(
                [InlineKeyboardButton(
                    day.strftime("%d.%m.%Y"),
                    callback_data="date_" + day.strftime("%Y%m%d"),
                )]
            )
        day += timedelta(days=1)

    await query.edit_message_text(
        f"Длительность: {context.user_data['duration']} минут.\n\nВыберите дату встречи:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return ASK_DATE


async def receive_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    raw = query.data.split("_")[1]  # YYYYMMDD
    context.user_data["date"] = f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
    day = datetime.strptime(context.user_data["date"], "%Y-%m-%d")

    slots = get_available_slots(day, context.user_data["duration"])
    if not slots:
        await query.edit_message_text(
            f"На {day.strftime('%d.%m.%Y')} нет свободных слотов.\n\n"
            "Пожалуйста, нажмите /start и выберите другую дату."
        )
        return ConversationHandler.END

    keyboard = [
        [InlineKeyboardButton(slot, callback_data="time_" + slot.replace(":", ""))]
        for slot in slots
    ]
    await query.edit_message_text(
        f"Свободное время на {day.strftime('%d.%m.%Y')}.\n\nВыберите время:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
    return ASK_TIME


async def receive_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    raw = query.data.split("_")[1]  # HHMM
    context.user_data["time"] = f"{raw[:2]}:{raw[2:]}"

    d = context.user_data
    day = datetime.strptime(d["date"], "%Y-%m-%d")
    text = (
        "Пожалуйста, подтвердите информацию:\n\n"
        f"Имя: {d['name']}\n"
        f"Телефон: {d['phone']}\n"
        f"Email: {d['email']}\n"
        f"Тема: {d['topic']}\n"
        f"Длительность: {d['duration']} минут\n"
        f"Дата: {day.strftime('%d.%m.%Y')}\n"
        f"Время: {d['time']}\n\n"
        "Всё верно?"
    )
    keyboard = [[
        InlineKeyboardButton("✅ Подтвердить", callback_data="confirm"),
        InlineKeyboardButton("❌ Отменить", callback_data="cancel"),
    ]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return CONFIRM


async def finalize(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "cancel":
        await query.edit_message_text("Запись отменена. Нажмите /start для повторной попытки.")
        return ConversationHandler.END

    d = context.user_data
    start_dt = datetime.strptime(f"{d['date']} {d['time']}", "%Y-%m-%d %H:%M")
    end_dt = start_dt + timedelta(minutes=d["duration"])

    description = (
        f"Уважаемый(ая) {d['name']}!\n\n"
        f"Вы успешно записаны на встречу с {OWNER_NAME}.\n\n"
        f"Телефон: {d['phone']}\n"
        f"Тема: {d['topic']}\n"
        f"Длительность: {d['duration']} минут\n\n"
        "С уважением,\nСистема записи"
    )

    try:
        link = create_meeting(
            f"Встреча: {d['name']} — {d['topic']}",
            description,
            start_dt,
            end_dt,
            d["email"],
        )
    except Exception:
        logging.exception("Failed to create calendar event")
        await query.edit_message_text(
            "Произошла ошибка при создании встречи. "
            "Пожалуйста, попробуйте позже или нажмите /start."
        )
        return ConversationHandler.END

    await query.edit_message_text(
        "Ваша встреча успешно забронирована.\n\n"
        f"Дата: {start_dt.strftime('%d.%m.%Y')}\n"
        f"Время: {d['time']}\n"
        f"Длительность: {d['duration']} минут\n"
        f"Тема: {d['topic']}\n\n"
        f"Подтверждение отправлено на {d['email']}.\n\nСпасибо!"
    )

    if OWNER_TELEGRAM_ID:
        await context.bot.send_message(
            OWNER_TELEGRAM_ID,
            "НОВАЯ ЗАПИСЬ\n\n"
            f"Имя: {d['name']}\n"
            f"Телефон: {d['phone']}\n"
            f"Email: {d['email']}\n"
            f"Тема: {d['topic']}\n"
            f"Длительность: {d['duration']} минут\n"
            f"Дата и время: {start_dt.strftime('%d.%m.%Y в %H:%M')}\n\n"
            f"{link}",
        )

    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Запись отменена. Нажмите /start для повторной попытки.")
    return ConversationHandler.END


def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN is not set. Fill it in your .env file.")

    app = Application.builder().token(BOT_TOKEN).build()

    conversation = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            ASK_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_name)],
            ASK_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_phone)],
            ASK_EMAIL: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_email)],
            ASK_TOPIC: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_topic)],
            ASK_DURATION: [CallbackQueryHandler(receive_duration, pattern="^dur_")],
            ASK_DATE: [CallbackQueryHandler(receive_date, pattern="^date_")],
            ASK_TIME: [CallbackQueryHandler(receive_time, pattern="^time_")],
            CONFIRM: [CallbackQueryHandler(finalize, pattern="^(confirm|cancel)$")],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    app.add_handler(conversation)
    print("Бот запущен!")
    app.run_polling()


if __name__ == "__main__":
    main()
