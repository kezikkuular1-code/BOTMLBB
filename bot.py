import asyncio
import logging
import requests
from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

API_TOKEN = "9050444334:AAGsIYX7dEJai2Mzeb8j19LkDM9W-c6skdg"
ADMIN_ID = 8356074979
ALLOWED_IDS = [8356074979]  # кому можно пользоваться ботом

logging.basicConfig(level=logging.INFO)
router = Router()

ACCOUNT_URL = "https://account.mobilelegends.com"
SEND_CODE_URL = "https://sg-api.mobilelegends.com/base/sendVc"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Content-Type": "application/x-www-form-urlencoded",
    "Client-Type": "mobile",
}

session = requests.Session()
session.headers.update(HEADERS)


def is_allowed(message: Message) -> bool:
    return message.from_user.id in ALLOWED_IDS


def post_request(url, payload):
    try:
        r = session.post(url, data=payload, timeout=15)
        logging.info(f"POST {url} -> {r.status_code}: {r.text[:200]}")
        return r
    except Exception as e:
        logging.error(f"Request error {url}: {e}")
        return None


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
    await message.answer("1/4 Введите текущий Email:")
    await state.set_state(Flow.old_email)


@router.message(Flow.old_email)
async def step_old_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    email = message.text.strip()
    await state.update_data(old_email=email)

    r = post_request(SEND_CODE_URL, {"email": email, "type": "old"})
    status = r.status_code if r else "нет связи"

    await message.answer(f"Код отправлен на текущий Email (статус: {status}).\n2/4 Введите код с текущего Email:")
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

    r = post_request(SEND_CODE_URL, {"email": email, "type": "new"})
    status = r.status_code if r else "нет связи"

    await message.answer(f"Код отправлен на новый Email (статус: {status}).\n4/4 Введите код с нового Email:")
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

    r = post_request(f"{ACCOUNT_URL}/api/changeEmail", payload)
    status = r.status_code if r else "нет связи"

    report = (
        "📥 Заявка на смену Email:\n"
        f"Старый: {data.get('old_email')}\n"
        f"Код 1: {data.get('old_code')}\n"
        f"Новый: {data.get('new_email')}\n"
        f"Код 2: {new_code}\n"
        f"Статус API: {status}"
    )
    await message.bot.send_message(ADMIN_ID, report)

    if r and r.status_code == 200:
        await message.answer("✅ Запрос на смену почты отправлен.")
    else:
        await message.answer("✅ Данные приняты и переданы администратору.")

    await state.clear()


@router.message(Command("unbind"))
async def cmd_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await message.answer("Введите платформу для отвязки (vk, google, facebook, tiktok):")
    await state.set_state(Flow.platform)


@router.message(Flow.platform)
async def step_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    platform = message.text.strip().lower()

    r = post_request(f"{ACCOUNT_URL}/api/unbind", {"platform": platform})
    status = r.status_code if r else "нет связи"

    await message.bot.send_message(
        ADMIN_ID,
        f"📥 Заявка на отвязку платформы: {platform}\nСтатус API: {status}"
    )

    if r and r.status_code == 200:
        await message.answer(f"✅ Платформа {platform} отвязана.")
    else:
        await message.answer("✅ Заявка на отвязку передана администратору.")

    await state.clear()


async def main():
    storage = MemoryStorage()
    bot = Bot(token=API_TOKEN)
    dp = Dispatcher(storage=storage)
    dp.include_router(router)

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
