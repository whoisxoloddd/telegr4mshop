import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
import uvicorn

import config
from app import app

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    buttons = []
    if config.PUBLIC_URL.startswith("https://"):
        buttons.append([InlineKeyboardButton("🛍 Открыть магазин", web_app=WebAppInfo(url=config.PUBLIC_URL))])
    buttons.append([InlineKeyboardButton("📢 Канал", url="https://t.me/" + config.CHANNEL_USERNAME.lstrip("@"))])
    await update.message.reply_text(
        "Добро пожаловать в магазин.",
        reply_markup=InlineKeyboardMarkup(buttons),
    )

async def run_web():
    server = uvicorn.Server(
        uvicorn.Config(app, host="0.0.0.0", port=8000, log_level="info")
    )
    await server.serve()

async def run_bot():
    if not config.BOT_TOKEN:
        print("BOT_TOKEN не указан в .env")
        return
    application = ApplicationBuilder().token(config.BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start_handler))
    await application.initialize()
    await application.start()
    await application.updater.start_polling(drop_pending_updates=True)
    print("Telegram-бот запущен")
    try:
        await asyncio.Event().wait()
    finally:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()

async def main():
    await asyncio.gather(run_web(), run_bot())

if __name__ == "__main__":
    asyncio.run(main())
