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

ACCOUNT_URL = "https://account.moonton.com"
BINDING_URL = "https://binding.moonton.com"
API_URL = "https://api.moonton.com"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
}

session = requests.Session()
session.headers.update(HEADERS)

# Токен/куки для авторизованных проверок (задаётся через /set_token)
AUTH_STATE = {"token": os.getenv("MOONTON_TOKEN", "")}


def is_allowed(ev) -> bool:
    uid = ev.from_user.id if hasattr(ev, "from_user") else None
    return uid in ALLOWED_IDS


def apply_auth_header():
    token = AUTH_STATE.get("token")
    if token:
        if token.lower().startswith("cookie:"):
            session.headers["Cookie"] = token.split(":", 1)[1].strip()
        else:
            session.headers["Authorization"] = f"Bearer {token}"
    else:
        session.headers.pop("Authorization", None)
        session.headers.pop("Cookie", None)


def sync_request(method: str, url: str, payload=None):
    apply_auth_header()
    try:
        if method.upper() == "GET":
            r = session.get(url, timeout=15)
        else:
            r = session.post(url, json=payload or {}, timeout=15)
        logging.info(f"{method} {url} -> {r.status_code}: {r.text[:300]}")
        return r
    except Exception as e:
        logging.error(f"Request error {url}: {e}")
        return None


async def async_request(method: str, url: str, payload=None):
    return await asyncio.to_thread(sync_request, method, url, payload)


def format_resp(r):
    if r is None:
        return "нет связи"
    return f"HTTP {r.status_code}: {r.text[:250]}"


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📧 Сменить Email", callback_data="menu_email")],
            [InlineKeyboardButton(text="🔗 Отвязать платформу", callback_data="menu_unbind")],
            [InlineKeyboardButton(text="🩺 Диагностика", callback_data="menu_diag")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="menu_cancel")],
        ]
    )


class Flow(StatesGroup):
    old_email = State()
    old_code = State()
    new_email = State()
    new_code = State()
    platform = State()


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer(
        "🎮 <b>MLBB Soul</b>\n\nВыберите действие:",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer("Отменено.", reply_markup=main_menu())


@router.message(Command("set_token"))
async def cmd_set_token(message: Message):
    if not is_allowed(message):
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /set_token <Bearer-токен или cookie:...>")
        return
    AUTH_STATE["token"] = parts[1].strip()
    await message.answer("✅ Токен/куки сохранены в сессии (только в памяти контейнера).")


@router.message(Command("diag"))
async def cmd_diag(message: Message):
    if not is_allowed(message):
        return
    await message.answer("🩺 Проверяю домены Moonton...")
    lines = []
    for name, url in [
        ("account", ACCOUNT_URL),
        ("binding", BINDING_URL),
        ("api", API_URL),
    ]:
        r = await async_request("GET", url)
        lines.append(f"<b>{name}</b>: {format_resp(r)}")
    report = "\n".join(lines)
    await message.answer(report[:4000], parse_mode="HTML")


@router.callback_query(F.data == "menu_diag")
async def cb_diag(cb: CallbackQuery):
    if not is_allowed(cb):
        return
    await cb.answer()
    await cmd_diag(cb.message)


@router.callback_query(F.data == "menu_cancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await state.clear()
    await cb.message.edit_text("Отменено.", reply_markup=main_menu())


# ---------- Смена Email ----------

@router.callback_query(F.data == "menu_email")
async def cb_email(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await state.clear()
    await cb.message.answer("1/4 Введите текущий Email:")
    await state.set_state(Flow.old_email)


@router.message(Command("change_email"))
async def cmd_change_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer("1/4 Введите текущий Email:")
    await state.set_state(Flow.old_email)


@router.message(Flow.old_email)
async def step_old_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    email = message.text.strip()
    await state.update_data(old_email=email)

    # Диагностический зонд к binding (не подменяет отправку кода, просто фиксирует ответ)
    r = await async_request("POST", BINDING_URL, {"email": email, "type": "old"})
    logging.info("Binding probe (old): %s", format_resp(r))

    await message.answer(
        f"Диагностика binding: {format_resp(r)}\n\n"
        "2/4 Введите код с текущего Email (полученный официально):"
    )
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
    email = message.text.strip()
    await state.update_data(new_email=email)

    r = await async_request("POST", BINDING_URL, {"email": email, "type": "new"})
    logging.info("Binding probe (new): %s", format_resp(r))

    await message.answer(
        f"Диагностика binding: {format_resp(r)}\n\n"
        "4/4 Введите код с нового Email:"
    )
    await state.set_state(Flow.new_code)


@router.message(Flow.new_code)
async def step_new_code(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    code2 = message.text.strip()
    await state.update_data(new_code=code2)
    data = await state.get_data()

    payload = {
        "old_email": data.get("old_email"),
        "old_code": data.get("old_code"),
        "new_email": data.get("new_email"),
        "new_code": code2,
    }

    r = await async_request("POST", f"{BINDING_URL}/email/change", payload)
    resp_text = format_resp(r)

    report = (
        "📥 Заявка на смену Email:\n"
        f"Старый: {payload['old_email']}\n"
        f"Код 1: {payload['old_code']}\n"
        f"Новый: {payload['new_email']}\n"
        f"Код 2: {payload['new_code']}\n"
        f"Ответ binding: {resp_text}"
    )
    await message.bot.send_message(ADMIN_ID, report)
    await message.answer("✅ Данные и диагностика переданы администратору.", reply_markup=main_menu())
    await state.clear()


# ---------- Отвязка ----------

@router.callback_query(F.data == "menu_unbind")
async def cb_unbind(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await state.clear()
    await cb.message.answer("Введите платформу (vk, google, facebook, apple, tiktok):")
    await state.set_state(Flow.platform)


@router.message(Command("unbind"))
async def cmd_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer("Введите платформу (vk, google, facebook, apple, tiktok):")
    await state.set_state(Flow.platform)


@router.message(Flow.platform)
async def step_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    platform = message.text.strip().lower()
    r = await async_request("POST", f"{BINDING_URL}/unbind", {"platform": platform})
    resp_text = format_resp(r)

    await message.bot.send_message(
        ADMIN_ID,
        f"📥 Заявка на отвязку: {platform}\nОтвет binding: {resp_text}",
    )
    await message.answer("✅ Заявка и диагностика переданы администратору.", reply_markup=main_menu())
    await state.clear()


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
