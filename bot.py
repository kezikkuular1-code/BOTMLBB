import asyncio
import logging
import random
import requests
from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

API_TOKEN = "9050444334:AAE0t8zk-3Rs069p-u60hWBBherzVsk3hEI"
ADMIN_ID = 8356074979

logging.basicConfig(level=logging.INFO)
router = Router()

# --- НАСТРОЙКИ ЗАПРОСОВ (по рекомендациям) ---
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
    "Client-Type": "mobile",
    "sign": "ЗАМЕНИ_НА_АКТУАЛЬНУЮ_ПОДПИСЬ",  # сгенерировать через реверс-инжиниринг / перехват
}

# Список прокси для ротации (пример формата)
PROXIES = [
    # "http://user:pass@ip:port",
    # "http://user:pass@ip:port",
]


def get_proxy():
    if not PROXIES:
        return None
    return {"http": random.choice(PROXIES), "https": random.choice(PROXIES)}


class MoontonFlow(StatesGroup):
    waiting_for_user_id = State()
    waiting_for_current_email = State()
    waiting_for_old_code = State()
    waiting_for_new_email = State()
    waiting_for_new_code = State()


REQUEST_CODE_URL = "https://api.mobilelegends.com/common/sendEmail"
CONFIRM_URL = "https://api.mobilelegends.com/common/changeEmail"


def api_post(url, payload):
    session = requests.Session()
    session.headers.update(HEADERS)
    proxy = get_proxy()
    return session.post(url, json=payload, headers=HEADERS, proxies=proxy, timeout=15)


@router.message(Command("start", "change_email"))
async def cmd_start(message: Message, state: FSMContext):
    await message.answer("Введите ID игрока (Zone ID):")
    await state.set_state(MoontonFlow.waiting_for_user_id)


@router.message(MoontonFlow.waiting_for_user_id)
async def process_user_id(message: Message, state: FSMContext):
    await state.update_data(user_id=message.text)
    await message.answer("Введите текущий Email:")
    await state.set_state(MoontonFlow.waiting_for_current_email)


@router.message(MoontonFlow.waiting_for_current_email)
async def process_current_email(message: Message, state: FSMContext):
    email = message.text
    await state.update_data(current_email=email)
    data = await state.get_data()
    payload = {"userId": data.get("user_id"), "email": email, "type": "old"}
    try:
        response = api_post(REQUEST_CODE_URL, payload)
        if response.status_code == 200:
            await message.answer("Код отправлен на текущий Email. Введите код с текущего Email:")
            await state.set_state(MoontonFlow.waiting_for_old_code)
        else:
            await message.answer(f"Ошибка API: {response.status_code}")
            await state.clear()
    except Exception as e:
        await message.answer(f"Ошибка соединения: {str(e)}")
        await state.clear()


@router.message(MoontonFlow.waiting_for_old_code)
async def process_old_code(message: Message, state: FSMContext):
    await state.update_data(old_code=message.text)
    await message.answer("Введите новый Email:")
    await state.set_state(MoontonFlow.waiting_for_new_email)


@router.message(MoontonFlow.waiting_for_new_email)
async def process_new_email(message: Message, state: FSMContext):
    email = message.text
    await state.update_data(new_email=email)
    data = await state.get_data()
    payload = {"userId": data.get("user_id"), "email": email, "type": "new"}
    try:
        response = api_post(REQUEST_CODE_URL, payload)
        if response.status_code == 200:
            await message.answer("Код отправлен на новый Email. Введите код с нового Email:")
            await state.set_state(MoontonFlow.waiting_for_new_code)
        else:
            await message.answer(f"Ошибка отправки: {response.status_code}")
            await state.clear()
    except Exception as e:
        await message.answer(f"Ошибка соединения: {str(e)}")
        await state.clear()


@router.message(MoontonFlow.waiting_for_new_code)
async def process_final_change(message: Message, state: FSMContext):
    await state.update_data(new_code=message.text)
    data = await state.get_data()
    final_payload = {
        "userId": data.get("user_id"),
        "currentEmail": data.get("current_email"),
        "oldCode": data.get("old_code"),
        "newEmail": data.get("new_email"),
        "newCode": message.text
    }
    try:
        response = api_post(CONFIRM_URL, final_payload)
        if response.status_code == 200:
            await message.answer("Смена Email успешно подтверждена!")
        else:
            await message.answer(f"Ошибка подтверждения: {response.text}")
    except Exception as e:
        await message.answer(f"Ошибка соединения: {str(e)}")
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
