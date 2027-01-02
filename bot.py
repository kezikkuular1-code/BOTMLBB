import asyncio
import logging
import os
import requests
from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

API_TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("API_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or "ВСТАВЬ_ТОКЕН"
)

ADMIN_ID = 8356074979
ALLOWED_IDS = [8356074979]

logging.basicConfig(level=logging.INFO)
router = Router()


def is_allowed(event) -> bool:
    user = getattr(event, "from_user", None)
    return bool(user and user.id in ALLOWED_IDS)


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📧 Сменить Email", callback_data="menu_email")],
            [InlineKeyboardButton(text="🔗 Отвязать платформу", callback_data="menu_unbind")],
            [InlineKeyboardButton(text="🩺 Диагностика", callback_data="menu_diag")],
            [InlineKeyboardButton(text="ℹ️ Справка", callback_data="menu_help")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="menu_cancel")],
        ]
    )


class Flow(StatesGroup):
    old_email = State()
    old_code = State()
    new_email = State()
    new_code = State()
    platform = State()


# ---------- ДИАГНОСТИКА ----------

DIAG_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

DIAG_URLS = [
    "https://account.mobilelegends.com",
    "https://account.moonton.com",
    "https://binding.moonton.com",
    "https://sg-api.mobilelegends.com/base/getBaseInfo",
]


def _sync_diag(url: str) -> str:
    try:
        r = requests.get(
            url,
            headers=DIAG_HEADERS,
            timeout=(3, 5),
            allow_redirects=False,
        )
        loc = r.headers.get("Location", "-")
        body = (r.text or "")[:100].replace("\n", " ").replace("\r", " ")
        return f"{url}\nHTTP {r.status_code} | Location: {loc}\nBody: {body}"
    except Exception as e:
        return f"{url}\nERROR: {type(e).__name__}: {e}"


# ---------- КОМАНДЫ И МЕНЮ ----------

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer("🎮 MLBB Soul\n\nВыберите действие:", reply_markup=main_menu())


@router.message(Command("help"))
async def cmd_help(message: Message):
    if not is_allowed(message):
        return
    text = (
        "ℹ️ Справка\n\n"
        "1) Смена Email: /change_email или кнопка в меню.\n"
        "Шаги: текущий Email → код с текущей почты → новый Email → код с новой почты.\n"
        "Коды приходят только официально от Moonton (на почту/в игру). Бот их сам не запрашивает.\n\n"
        "2) Отвязка платформы: /unbind или кнопка в меню.\n\n"
        "3) Диагностика: /diag — проверка доступности доменов Moonton с сервера бота.\n\n"
        "Официальная смена почты: https://account.mobilelegends.com → Account Center → Change Email Address.\n"
        "Если старая почта недоступна — обратитесь в поддержку Moonton из игры."
    )
    await message.answer(text)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer("Отменено.", reply_markup=main_menu())


@router.message(Command("diag"))
async def cmd_diag(message: Message):
    if not is_allowed(message):
        return
    await message.answer("🩺 Проверяю по одному домену...")
    for url in DIAG_URLS:
        await message.answer(f"⏳ Проверяю: {url}")
        try:
            res = await asyncio.wait_for(asyncio.to_thread(_sync_diag, url), timeout=7)
        except asyncio.TimeoutError:
            res = f"{url}\nTIMEOUT (>7 сек): DNS или сеть Bothost не отвечает"
        logging.info("DIAG: %s", res)
        await message.answer(res[:1500])


@router.callback_query(F.data == "menu_diag")
async def cb_diag(cb: CallbackQuery):
    if not is_allowed(cb):
        return
    await cb.answer()
    await cmd_diag(cb.message)


@router.callback_query(F.data == "menu_help")
async def cb_help(cb: CallbackQuery):
    if not is_allowed(cb):
        return
    await cb.answer()
    await cmd_help(cb.message)


@router.callback_query(F.data == "menu_cancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await state.clear()
    await cb.message.answer("Отменено.", reply_markup=main_menu())


# ---------- СМЕНА EMAIL ----------

async def start_email_flow(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("1/4 Введите текущий Email:")
    await state.set_state(Flow.old_email)


@router.message(Command("change_email"))
async def cmd_change_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await start_email_flow(message, state)


@router.callback_query(F.data == "menu_email")
async def cb_email(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await start_email_flow(cb.message, state)


@router.message(Flow.old_email)
async def step_old_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.update_data(old_email=message.text.strip())
    await message.answer("2/4 Введите код с текущего Email (официальный код от Moonton):")
    await state.set_state(Flow.old_code)


@router.message(Flow.old_code)
async def step_old_code(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.update_data(old_code=message.text.strip())
    await message.answer("3/4 Введите новый Email:")
    await state.set_state(Flow.new_email)


@router.message(Flow.new_email)
async def step_new_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.update_data(new_email=message.text.strip())
    await message.answer("4/4 Введите код с нового Email (официальный код от Moonton):")
    await state.set_state(Flow.new_code)


@router.message(Flow.new_code)
async def step_new_code(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    code2 = message.text.strip()
    await state.update_data(new_code=code2)
    data = await state.get_data()

    report = (
        "📥 Заявка на смену Email:\n\n"
        f"Старый Email: {data.get('old_email')}\n"
        f"Код 1: {data.get('old_code')}\n"
        f"Новый Email: {data.get('new_email')}\n"
        f"Код 2: {code2}\n"
        f"User ID: {message.from_user.id}"
    )
    await message.bot.send_message(ADMIN_ID, report)
    await message.answer("✅ Данные приняты и переданы администратору.", reply_markup=main_menu())
    await state.clear()


# ---------- ОТВЯЗКА ----------

async def start_unbind_flow(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Введите платформу для отвязки (vk, google, facebook, apple, tiktok):")
    await state.set_state(Flow.platform)


@router.message(Command("unbind"))
async def cmd_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await start_unbind_flow(message, state)


@router.callback_query(F.data == "menu_unbind")
async def cb_unbind(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await start_unbind_flow(cb.message, state)


@router.message(Flow.platform)
async def step_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    platform = message.text.strip().lower()
    report = (
        "📥 Заявка на отвязку платформы:\n\n"
        f"Платформа: {platform}\n"
        f"User ID: {message.from_user.id}"
    )
    await message.bot.send_message(ADMIN_ID, report)
    await message.answer("✅ Заявка на отвязку передана администратору.", reply_markup=main_menu())
    await state.clear()


# ---------- ЗАПУСК ----------

async def main():
    if not API_TOKEN or API_TOKEN == "ВСТАВЬ_ТОКЕН":
        raise RuntimeError("Не задан токен бота")

    storage = MemoryStorage()
    bot = Bot(token=API_TOKEN)
    dp = Dispatcher(storage=storage)
    dp.include_router(router)

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
