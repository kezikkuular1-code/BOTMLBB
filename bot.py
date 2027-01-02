import asyncio
import logging
import os
from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

# Токен берётся из переменных Bothost, если они заданы, иначе из строки ниже
API_TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("API_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or "ВСТАВЬ_СЮДА_ТОКЕН"
)

ADMIN_ID = 8356074979
ALLOWED_IDS = [8356074979]  # кому можно пользоваться ботом

logging.basicConfig(level=logging.INFO)
router = Router()


def is_allowed(message: Message) -> bool:
    return message.from_user.id in ALLOWED_IDS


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
    await message.answer("1/4 Введите текущий Email:")
    await state.set_state(Flow.old_email)


@router.message(Flow.old_email)
async def step_old_email(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.update_data(old_email=message.text.strip())
    await message.answer("2/4 Введите код с текущего Email:")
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
    await message.answer("4/4 Введите код с нового Email:")
    await state.set_state(Flow.new_code)


@router.message(Flow.new_code)
async def step_new_code(message: Message, state: FSMContext):
    if not is_allowed(message):
        return

    await state.update_data(new_code=message.text.strip())
    data = await state.get_data()

    report = (
        "📥 Заявка на смену Email:\n\n"
        f"Старый Email: {data.get('old_email')}\n"
        f"Код 1: {data.get('old_code')}\n"
        f"Новый Email: {data.get('new_email')}\n"
        f"Код 2: {data.get('new_code')}\n"
        f"User ID: {message.from_user.id}"
    )

    await message.bot.send_message(ADMIN_ID, report)
    await message.answer("✅ Данные приняты и переданы администратору.")
    await state.clear()


@router.message(Command("unbind"))
async def cmd_unbind(message: Message, state: FSMContext):
    if not is_allowed(message):
        return
    await state.clear()
    await message.answer("Введите платформу для отвязки (vk, google, facebook, tiktok):")
    await state.set_state(Flow.platform)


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
    await message.answer("✅ Заявка на отвязку передана администратору.")
    await state.clear()


async def main():
    if not API_TOKEN or API_TOKEN == "ВСТАВЬ_СЮДА_ТОКЕН":
        raise RuntimeError("Не задан токен бота")

    storage = MemoryStorage()
    bot = Bot(token=API_TOKEN)
    dp = Dispatcher(storage=storage)
    dp.include_router(router)

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
