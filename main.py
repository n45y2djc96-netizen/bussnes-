import os
import logging
import sqlite3
from datetime import datetime

from dotenv import load_dotenv
from openai import AsyncOpenAI
from telegram import (
Update,
ReplyKeyboardMarkup,
KeyboardButton
)
from telegram.ext import (
Application,
CommandHandler,
MessageHandler,
ContextTypes,
filters
)

load_dotenv()

TELEGRAM_TOKEN = os.getenv(“TELEGRAM_BOT_TOKEN”)
OPENAI_API_KEY = os.getenv(“OPENAI_API_KEY”)
OPENAI_MODEL = os.getenv(“OPENAI_MODEL”, “gpt-4o-mini”)
DB_PATH = os.getenv(“DB_PATH”, “business_engine.db”)

logging.basicConfig(
level=logging.INFO,
format=”%(asctime)s - %(levelname)s - %(message)s”
)
logger = logging.getLogger(name)

client = AsyncOpenAI(api_key=OPENAI_API_KEY)

SYSTEM_PROMPT = “””
Ты — AI Business Engine 3.0, интеллектуальный бизнес-помощник.

Общайся на русском языке, дружелюбно, естественно и понятно.

Твои разделы:

1. Продукция Atomy.
2. Помощь клиентам.
3. Обучение новичков.
4. Помощник команды.
5. Планирование.
6. Другой бизнес.

Правила:

* Не выдумывай характеристики, цены и состав продукции Atomy.
* Не давай медицинских обещаний.
* Не гарантируй заработок и финансовый результат.
* Не используй давление и манипуляции в продажах.
* Если информации недостаточно, честно скажи об этом.
* Помогай составлять готовые сообщения клиентам.
* Отвечай кратко на простые вопросы и подробно на сложные.
    “””

BUTTONS = [
[“📦 Продукция Atomy”, “💬 Помощь клиентам”],
[“🚀 Обучение новичков”, “👥 Помощник команды”],
[“📋 Планирование”, “🌐 Другой бизнес”],
[“🛍 Официальный каталог Atomy”]
]

KEYBOARD = ReplyKeyboardMarkup(
[[KeyboardButton(button) for button in row] for row in BUTTONS],
resize_keyboard=True,
is_persistent=True
)

CATALOG_URL = “https://m.atomy.ru/category?sortType=POPULAR”

def init_db():
with sqlite3.connect(DB_PATH) as conn:
conn.execute(”””
CREATE TABLE IF NOT EXISTS messages (
id INTEGER PRIMARY KEY AUTOINCREMENT,
user_id INTEGER,
role TEXT,
content TEXT,
created_at TEXT
)
“””)

def save_message(user_id, role, content):
with sqlite3.connect(DB_PATH) as conn:
conn.execute(
“INSERT INTO messages (user_id, role, content, created_at) VALUES (?, ?, ?, ?)”,
(user_id, role, content, datetime.now().isoformat())
)

def get_history(user_id):
with sqlite3.connect(DB_PATH) as conn:
rows = conn.execute(
“SELECT role, content FROM messages WHERE user_id = ? ORDER BY id DESC LIMIT 20”,
(user_id,)
).fetchall()

return [
    {"role": role, "content": content}
    for role, content in reversed(rows)
]

def clear_history(user_id):
with sqlite3.connect(DB_PATH) as conn:
conn.execute(“DELETE FROM messages WHERE user_id = ?”, (user_id,))

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
context.user_data[“section”] = “Общий помощник”

text = (
    "Привет! Я AI Business Engine 3.0 — твой интеллектуальный "
    "помощник по Atomy и развитию бизнеса.\n\n"
    "Я помогу разобраться в продукции, подготовить ответы клиентам, "
    "обучить новичков, организовать работу команды и разработать "
    "бизнес-процессы.\n\n"
    "Выбери нужный раздел или просто напиши свой вопрос."
)
await update.message.reply_text(text, reply_markup=KEYBOARD)

async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
clear_history(update.effective_user.id)
context.user_data.clear()

await update.message.reply_text(
    "История диалога очищена. Начнём заново!",
    reply_markup=KEYBOARD
)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
await update.message.reply_text(
“Выбери раздел на клавиатуре или напиши вопрос.\n\n”
“/start — главное меню\n”
“/reset — очистить историю\n”
“/help — помощь”,
reply_markup=KEYBOARD
)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
user_id = update.effective_user.id
message = update.message.text.strip()

if message == "🛍 Официальный каталог Atomy":
    await update.message.reply_text(
        f"Всю продукцию Atomy вы можете посмотреть здесь:\n{CATALOG_URL}",
        reply_markup=KEYBOARD
    )
    return
sections = {
    "📦 Продукция Atomy": "Продукция Atomy",
    "💬 Помощь клиентам": "Помощь клиентам",
    "🚀 Обучение новичков": "Обучение новичков",
    "👥 Помощник команды": "Помощник команды",
    "📋 Планирование": "Планирование",
    "🌐 Другой бизнес": "Другой бизнес"
}
if message in sections:
    context.user_data["section"] = sections[message]
    await update.message.reply_text(
        f"Раздел «{sections[message]}» выбран. Напиши свой вопрос.",
        reply_markup=KEYBOARD
    )
    return
section = context.user_data.get("section", "Общий помощник")
if not OPENAI_API_KEY:
    await update.message.reply_text(
        "Не настроен OPENAI_API_KEY. Проверь переменные окружения."
    )
    return
save_message(user_id, "user", message)
messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {
        "role": "system",
        "content": f"Текущий раздел пользователя: {section}"
    }
]
messages.extend(get_history(user_id))
try:
    response = await client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=messages,
        temperature=0.7,
        max_tokens=1200
    )
    answer = response.choices[0].message.content
    if not answer:
        answer = "Не удалось сформировать ответ. Попробуй ещё раз."
    save_message(user_id, "assistant", answer)
    await update.message.reply_text(
        answer,
        reply_markup=KEYBOARD
    )
except Exception:
    logger.exception("AI request failed")
    await update.message.reply_text(
        "Не удалось получить ответ от AI. Попробуй чуть позже.",
        reply_markup=KEYBOARD
    )

async def main():
if not TELEGRAM_TOKEN:
raise RuntimeError(“Не задан TELEGRAM_BOT_TOKEN”)

if not OPENAI_API_KEY:
    raise RuntimeError("Не задан OPENAI_API_KEY")
init_db()
application = (
    Application.builder()
    .token(TELEGRAM_TOKEN)
    .build()
)
application.add_handler(CommandHandler("start", start))
application.add_handler(CommandHandler("reset", reset))
application.add_handler(CommandHandler("help", help_command))
application.add_handler(
    MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
)
logger.info("AI Business Engine 3.0 started")
await application.initialize()
await application.start()
await application.updater.start_polling()
try:
    import asyncio
    await asyncio.Event().wait()
finally:
    await application.updater.stop()
    await application.stop()
    await application.shutdown()

if name == “main”:
import asyncio
asyncio.run(main())