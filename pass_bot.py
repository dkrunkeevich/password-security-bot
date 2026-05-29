import asyncio
import hashlib
import secrets
import string
import logging
import sqlite3
import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import CommandStart, Command

TOKEN = "ваш токен"
ADMIN_ID = ваш айди 

# Настройка логирования в файл bot.log и в консоль
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(name)s - %(message)s",
    handlers=[
        logging.FileHandler("bot.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("PasswordBot")

bot = Bot(token=TOKEN)
dp = Dispatcher()

# Инициализация базы данных
def init_db():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            join_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

# Сохранение пользователя в БД
def save_user(user_id, username, first_name):
    try:
        conn = sqlite3.connect("users.db")
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name) VALUES (?, ?, ?)",
            (user_id, username, first_name)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Ошибка сохранения юзера {user_id} в БД: {e}")

def generate_secure_password(length=16):
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    while True:
        password = ''.join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in password)
                and any(c.isupper() for c in password)
                and any(c.isdigit() for c in password)
                and any(c in "!@#$%^&*" for c in password)):
            return password

async def check_password_leak(password):
    sha1_hash = hashlib.sha1(password.encode('utf-8')).hexdigest().upper()
    prefix = sha1_hash[:5]
    suffix = sha1_hash[5:]
    url = f"https://api.pwnedpasswords.com/range/{prefix}"
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=5) as response:
                if response.status != 200:
                    logger.warning(f"API вернул статус {response.status}")
                    return None
                data = await response.text()
                
                for line in data.splitlines():
                    target_suffix, count = line.split(":")
                    if target_suffix == suffix:
                        return int(count)
                return 0
    except Exception as e:
        logger.error(f"Ошибка при запросе к API HaveIBeenPwned: {e}")
        return None

def get_main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Сгенерировать пароль")],
            [KeyboardButton(text="Как проверить свой пароль?")],
            [KeyboardButton(text="Почему бот иногда не работает?")],
        ],
        resize_keyboard=True
    )

@dp.message(CommandStart())
async def cmd_start(message: Message):
    save_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    logger.info(f"Юзер {message.from_user.id} (@{message.from_user.username}) нажал /start")
    
    await message.answer(
        "Привет! Я бот для проверки кибербезопасности твоих паролей.\n\n"
        "• Нажми кнопку ниже, чтобы создать взломостойкий пароль.\n"
        "• Или просто **отправьте мне любой текст**, и я проверю, есть ли он в базах утечек хакеров.",
        reply_markup=get_main_keyboard()
    )


@dp.message(Command("send"))
async def cmd_send_to_user(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
        
    try:
        args = message.text.split(maxsplit=2)
        if len(args) < 3:
            await message.answer("❌ Формат: /send ID ТЕКСТ")
            return
            
        target_id = int(args[1])
        text_to_send = args[2]
        
        await bot.send_message(chat_id=target_id, text=f"✉️ **Сообщение от разработчика:**\n\n{text_to_send}")
        await message.answer(f"✅ Отправлено пользователю {target_id}")
        logger.info(f"Админ отправил сообщение для {target_id}: {text_to_send}")
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: {e}")
        logger.error(f"Не удалось отправить сообщение от админа к {target_id}: {e}")

@dp.message(F.text == "Почему бот иногда не работает?")
async def ask_ans(message: Message):
    logger.info(f"Юзер {message.from_user.id} запросил причину сбоев")
    await message.answer("Потому что ничего профессионального в этом боте нет. Бот в открытом доступе.\n")
    
@dp.message(F.text == "Сгенерировать пароль")
async def handle_generation(message: Message):
    logger.info(f"Юзер {message.from_user.id} запросил генерацию")
    password = generate_secure_password()
    await message.answer(
        f" **Ваш безопасный пароль:**\n`{password}`\n\n"
        " _Нажмите на него, чтобы скопировать. Этот пароль создан через криптографический генератор и не отслеживается._"
    )

@dp.message(F.text == "Как проверить свой пароль?")
async def handle_info(message: Message):
    logger.info(f"Юзер {message.from_user.id} открыл мануал по проверке")
    await message.answer(
        " **Как работает проверка:**\n"
        "Просто отправьте мне в чат пароль, который ты хочешь проверить.\n\n"
        "Бот переведет его в хэш SHA-1 и отправит на сервис Have I Been Pwned только первые 5 символов хэша. "
        "Сам твой пароль никуда не передается, это полностью анонимно и безопасно."
    )

@dp.message(F.text)
async def handle_password_check(message: Message):
    user_password = message.text
    logger.info(f"Юзер {message.from_user.id} отправил пароль на проверку")
    
    status_msg = await message.answer("🔍 Проверяю пароль по базам утечек...")
    leak_count = await check_password_leak(user_password)
    
    if leak_count is None:
        await status_msg.edit_text("Ошибка при подключении к базе данных утечек. Попробуйте позже.")
    elif leak_count > 0:
        logger.warning(f"У юзера {message.from_user.id} найден слитый пароль! Количество сливов: {leak_count}")
        await status_msg.edit_text(
            f" **ВНИМАНИЕ! ПАРОЛЬ СЛИТ!**\n\n"
            f"Этот пароль был найден в утекших хакерских базах данных **{leak_count} раз(а)**.\n"
            f" Использовать его строго **ЗАПРЕЩЕНО**, его подберут за секунды."
        )
    else:
        await status_msg.edit_text(
            f"**Чисто!**\n\n"
            f"Этого пароля нет в известных базах утечек. Он безопасен для использования."
        )

async def main():
    init_db()
    logger.info("Бот и база данных успешно запущены.")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())