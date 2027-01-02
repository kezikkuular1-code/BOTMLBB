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

SEND_CODE_URL = "https://sg-api.mobilelegends.com/base/sendVc"
ACCOUNT_URL = "https://account.mobilelegends.com"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Content-Type": "application/x-www-form-urlencoded",
    "Client-Type": "mobile",
}

session = requests.Session()
session.headers.update(HEADERS)


def is_allowed(message_or_cb) -> bool:
    if isinstance(message_or_cb, CallbackQuery):
        return message_or_cb.from_user.id in ALLOWED_IDS
    return message_or_cb.from_user.id in ALLOWED_IDS


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📧 Сменить Email", callback_data="menu_change_email")],
            [InlineKeyboardButton(text="🔗 Отвязать платформу", callback_data="menu_unbind")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="menu_cancel")],
        ]
    )


def post_request(url: str, payload: dict):
    try:
        r = session.post(url, data=payload, timeout=15)
        logging.info(f"POST {url} -> {r.status_code}: {r.text[:300]}")
        return r
    except Exception as e:
        logging.error(f"Request error {url}: {e}")
        return None


def check_moonton(r):
    if r is None:
        return False, "нет связи с сервером"
    try:
        data = r.json()
    except Exception:
        return r.status_code == 200, f"не-JSON ответ (HTTP {r.status_code})"
    code = data.get("code")
    msg = data.get("msg") or data.get("message") or ""
    if code in (0, 200):
        return True, msg or "ок"
    if code == -19999 or "区服" in str(msg):
        return False, f"неверный регион/сервер или почта не найдена (код {code}: {msg})"
    return False, f"ошибка API (код {code}: {msg})"


def build_payload(data: dict, email: str, kind: str):
    payload = {"email": email, "type": kind}
    if data.get("user_id"):
        payload["role_id"] = data["user_id"]
        payload["userId"] = data["user_id"]
    if data.get("zone_id"):
        payload["zone_id"] = data["zone_id"]
        payload["zoneId"] = data["zone_id"]
    return payload


class Flow(StatesGroup):
    user_id = State()
    zone_id = State()
    old_email = State()
    old_code = State()
    new_email = State()
    new_code = State()
    platform = State()


# ---------------- МЕНЮ / КОМАНДЫ ----------------

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer(
        "🎮 <b>MLBB Security Bot</b>\n\nВыберите действие в меню ниже:",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )


@router.message(Command("change_email"))
async def cmd_change_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await start_email_flow(message, state)


@router.message(Command("unbind"))
async def cmd_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await start_unbind_flow(message, state)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_menu())


@router.callback_query(F.data == "menu_change_email")
async def cb_change_email(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await start_email_flow(cb.message, state)


@router.callback_query(F.data == "menu_unbind")
async def cb_unbind(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await start_unbind_flow(cb.message, state)


@router.callback_query(F.data == "menu_cancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext):
    if not is_allowed(cb):
        return
    await cb.answer()
    await state.clear()
    await cb.message.edit_text("Действие отменено.", reply_markup=main_menu())


# ---------------- СМЕНА EMAIL ----------------

async def start_email_flow(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Введите ID игрока (User ID) или отправьте /skip, чтобы без ID:"
    )
    await state.set_state(Flow.user_id)


@router.message(Flow.user_id)
async def step_user_id(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    text = message.text.strip()
    await state.update_data(user_id=None if text.lower() == "/skip" else text)
    await message.answer("Введите Zone ID (число в скобках, например 8153) или /skip:")
    await state.set_state(Flow.zone_id)


@router.message(Flow.zone_id)
async def step_zone_id(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    text = message.text.strip()
    await state.update_data(zone_id=None if text.lower() == "/skip" else text)
    await message.answer("1/4 Введите текущий Email (или /cancel):")
    await state.set_state(Flow.old_email)


@router.message(Flow.old_email)
async def step_old_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    email = message.text.strip()
    await state.update_data(old_email=email)
    data = await state.get_data()
    r = post_request(SEND_CODE_URL, build_payload(data, email, "old"))
    ok, msg = check_moonton(r)
    if not ok:
        await message.answer(
            f"❌ Не удалось отправить код: {msg}\n"
            "Введите текущий Email ещё раз (или /cancel):"
        )
        return
    await message.answer("✅ Код отправлен. 2/4 Введите код с текущего Email:")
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
    data = await state.get_data()
    r = post_request(SEND_CODE_URL, build_payload(data, email, "new"))
    ok, msg = check_moonton(r)
    if not ok:
        await message.answer(
            f"❌ Не удалось отправить код на новый Email: {msg}\n"
            "Введите новый Email ещё раз:"
        )
        return
    await message.answer("✅ Код отправлен. 4/4 Введите код с нового Email:")
    await state.set_state(Flow.new_code)


@router.message(Flow.new_code)
async def step_new_code(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    new_code = message.text.strip()
    await state.update_data(new_code=new_code)
    data = await state.get_data()

    payload = {
        "old_email": data.get("old_email"),
        "old_code": data.get("old_code"),
        "new_email": data.get("new_email"),
        "new_code": new_code,
    }
    if data.get("user_id"):
        payload["user_id"] = data["user_id"]
    if data.get("zone_id"):
        payload["zone_id"] = data["zone_id"]

    r = post_request(f"{ACCOUNT_URL}/api/changeEmail", payload)
    status = f"HTTP {r.status_code}: {r.text[:200]}" if r is not None else "нет связи"

    report = (
        "📥 Заявка на смену Email:\n"
        f"User ID: {data.get('user_id')}\n"
        f"Zone ID: {data.get('zone_id')}\n"
        f"Старый: {data.get('old_email')}\n"
        f"Код 1: {data.get('old_code')}\n"
        f"Новый: {data.get('new_email')}\n"
        f"Код 2: {new_code}\n"
        f"Ответ API: {status}"
    )
    await message.bot.send_message(ADMIN_ID, report)
    await message.answer("✅ Данные приняты и переданы администратору.", reply_markup=main_menu())
    await state.clear()


# ---------------- ОТВЯЗКА ----------------

async def start_unbind_flow(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Введите платформу для отвязки (vk, google, facebook, tiktok):")
    await state.set_state(Flow.platform)


@router.message(Flow.platform)
async def step_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    platform = message.text.strip().lower()
    r = post_request(f"{ACCOUNT_URL}/api/unbind", {"platform": platform})
    status = f"HTTP {r.status_code}: {r.text[:200]}" if r is not None else "нет связи"
    await message.bot.send_message(
        ADMIN_ID,
        f"📥 Заявка на отвязку: {platform}\nОтвет API: {status}",
    )
    await message.answer("✅ Заявка на отвязку передана администратору.", reply_markup=main_menu())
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
