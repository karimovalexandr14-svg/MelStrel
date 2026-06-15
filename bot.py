import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardButton,
    InlineKeyboardMarkup, LabeledPrice, PreCheckoutQuery
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.exceptions import TelegramBadRequest

# ========== НАСТРОЙКИ ==========
BOT_TOKEN = "8909373494:AAHHQfK-_CA1zcFkFmsZrwdPCa_Qn0pA67Y"
ADMIN_ID = 5167683534
ADMIN_USERNAME = "@BCEMXD"
STAR_RATE = 1.3

# ========== ПРОВЕРЕННЫЕ ПРЕМИУМ ЭМОДЗИ ==========
# Используем только проверенные ID
EMOJI_IDS = {
    "crown": "5368324170671202286",
    "star": "5463289097336405244",
    "sparkles": "5325547803936572038",
    "diamond": "5461009483314517035",
    "fire": "5289722755871162900",
    "money": "5246881840073038932",
    "rocket": "5435866620209669289",
    "shield": "5192800857422326393",
    "globe": "5388573210600032228",
    "key": "5307843983102204243",
    "lock": "5373051318229148900",
    "check": "6298435038388161910",
    "cross": "5372865660500067203",
    "hourglass": "5269539162654010758",
    "card": "5281010633754551656",
    "bank": "5458747216665522019",
    "trophy": "5461051561109103305",
    "gem": "5262957185402431641",
    "gift": "5467533036125969374",
}


# Функция для создания entity премиум-эмодзи
def premium_emoji(emoji_id, fallback):
    """Создает entity для премиум-эмодзи"""
    return {
        "type": "custom_emoji",
        "offset": 0,  # Будет установлено позже
        "length": 1,
        "custom_emoji_id": emoji_id
    }

# Функция для вставки премиум-эмодзи в текст
def add_premium_emoji(text, emoji_name, position=None):
    """Вставляет премиум-эмодзи в текст и возвращает entities"""
    if emoji_name not in EMOJI_IDS:
        return text, []
    
    emoji_id = EMOJI_IDS[emoji_name]
    fallback = {
        "crown": "👑", "star": "⭐️", "sparkles": "✨", "diamond": "💎",
        "fire": "🔥", "money": "💰", "rocket": "🚀", "shield": "🛡",
        "globe": "🌐", "key": "🔑", "lock": "🔒", "check": "✅",
        "cross": "❌", "hourglass": "⏳", "card": "💳", "bank": "🏦",
        "trophy": "🏆", "gem": "💠", "gift": "🎁"
    }.get(emoji_name, "⭐️")
    
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'

# Для упрощения создадим класс с готовыми HTML-строками
class E:
    crown = add_premium_emoji("", "crown")
    star = add_premium_emoji("", "star")
    sparkles = add_premium_emoji("", "sparkles")
    diamond = add_premium_emoji("", "diamond")
    fire = add_premium_emoji("", "fire")
    money = add_premium_emoji("", "money")
    rocket = add_premium_emoji("", "rocket")
    shield = add_premium_emoji("", "shield")
    globe = add_premium_emoji("", "globe")
    key = add_premium_emoji("", "key")
    lock = add_premium_emoji("", "lock")
    check = add_premium_emoji("", "check")
    cross = add_premium_emoji("", "cross")
    hourglass = add_premium_emoji("", "hourglass")
    card = add_premium_emoji("", "card")
    bank = add_premium_emoji("", "bank")
    trophy = add_premium_emoji("", "trophy")
    gem = add_premium_emoji("", "gem")
    gift = add_premium_emoji("", "gift")

# ========== КАТАЛОГ ==========
CATALOG = {
    "+1": {"country": "США", "price_rub": 75, "flag": "🇺🇸"},
    "+91": {"country": "Индия", "price_rub": 75, "flag": "🇮🇳"},
    "+62": {"country": "Индонезия", "price_rub": 90, "flag": "🇮🇩"},
    "+57": {"country": "Колумбия", "price_rub": 85, "flag": "🇨🇴"},
    "+95": {"country": "Мьянма", "price_rub": 65, "flag": "🇲🇲"},
    "+880": {"country": "Бангладеш", "price_rub": 75, "flag": "🇧🇩"},
    "+51": {"country": "Бразилия", "price_rub": 110, "flag": "🇧🇷"},
    "+1_ca": {"country": "Канада", "price_rub": 110, "flag": "🇨🇦"},
    "+52": {"country": "Мексика", "price_rub": 155, "flag": "🇲🇽"},
    "+90": {"country": "Турция", "price_rub": 180, "flag": "🇹🇷"},
    "+56": {"country": "Чили", "price_rub": 85, "flag": "🇨🇱"},
    "+27": {"country": "ЮАР", "price_rub": 160, "flag": "🇿🇦"},
}

# ========== БАЗА ДАННЫХ ==========
users = {}
pending_purchases = {}

# ========== СОСТОЯНИЯ ==========
class BuyState(StatesGroup):
    waiting_country = State()
    waiting_payment = State()

# ========== ИНИЦИАЛИЗАЦИЯ ==========
logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ========== ФУНКЦИИ ==========
def get_star_price(rub_price):
    stars = rub_price / STAR_RATE
    return max(1, int(stars + 0.99))

def get_user_data(user_id):
    if user_id not in users:
        users[user_id] = {"balance": 0, "history": [], "username": None}
    return users[user_id]

def main_menu_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="👑 Профиль 👑", callback_data="menu_profile")
    builder.button(text="⭐️ Купить аккаунт ⭐️", callback_data="menu_buy")
    builder.adjust(1)
    return builder.as_markup()

def profile_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="💰 Пополнить баланс 💰", callback_data="profile_topup")
    builder.button(text="💳 История покупок 💳", callback_data="profile_history")
    builder.button(text="🏦 Главное меню 🏦", callback_data="menu_main")
    builder.adjust(1)
    return builder.as_markup()

# ========== СТАРТ ==========
@dp.message(Command("start"))
async def cmd_start(message: Message):
    user = message.from_user
    get_user_data(user.id)
    
    welcome_text = f"""{E.crown} {E.sparkles} Добро пожаловать, {user.first_name}! {E.sparkles} {E.crown}

{E.diamond} Магазин премиум аккаунтов {E.diamond}
{E.globe} Более 12 стран в каталоге
{E.shield} Безопасные сделки через Stars
{E.rocket} Мгновенная выдача после оплаты

{E.key} Выберите действие:"""
    
    try:
        await message.answer(welcome_text, reply_markup=main_menu_keyboard(), parse_mode="HTML")
    except TelegramBadRequest as e:
        print(f"Ошибка с эмодзи: {e}")
        # Запасной вариант без премиум-эмодзи
        simple_text = f"""👑 ✨ Добро пожаловать, {user.first_name}! ✨ 👑

💎 Магазин премиум аккаунтов 💎
🌐 Более 12 стран в каталоге
🛡 Безопасные сделки через Stars
🚀 Мгновенная выдача после оплаты

🔑 Выберите действие:"""
        await message.answer(simple_text, reply_markup=main_menu_keyboard())

# ========== ГЛАВНОЕ МЕНЮ ==========
@dp.callback_query(F.data == "menu_main")
async def menu_main(callback: CallbackQuery):
    try:
        text = f"{E.crown} Главное меню {E.crown}\n\n{E.key} Выберите действие:"
        await callback.message.edit_text(text, reply_markup=main_menu_keyboard(), parse_mode="HTML")
    except TelegramBadRequest:
        text = "👑 Главное меню 👑\n\n🔑 Выберите действие:"
        await callback.message.edit_text(text, reply_markup=main_menu_keyboard())
    await callback.answer()

# ========== ПРОФИЛЬ ==========
@dp.callback_query(F.data == "menu_profile")
async def menu_profile(callback: CallbackQuery):
    user_id = callback.from_user.id
    data = get_user_data(user_id)
    username = callback.from_user.username or "Не установлен"
    
    try:
        profile_text = f"""{E.crown} Профиль {E.crown}

{E.diamond} Ник: @{username}
{E.money} Баланс: {data['balance']} ⭐️
{E.card} Куплено аккаунтов: {len(data['history'])}
{E.trophy} История покупок:
"""
        if data['history']:
            for i, item in enumerate(data['history'][-5:], 1):
                profile_text += f"{E.gem} #{i}: {item}\n"
        else:
            profile_text += f"{E.cross} Пока пусто\n"
        
        await callback.message.edit_text(profile_text, reply_markup=profile_keyboard(), parse_mode="HTML")
    except TelegramBadRequest:
        # Упрощенная версия
        profile_text = f"""👑 Профиль 👑

💎 Ник: @{username}
💰 Баланс: {data['balance']} ⭐️
💳 Куплено аккаунтов: {len(data['history'])}
🏆 История покупок:
"""
        if data['history']:
            for i, item in enumerate(data['history'][-5:], 1):
                profile_text += f"💠 #{i}: {item}\n"
        else:
            profile_text += "❌ Пока пусто\n"
        
        await callback.message.edit_text(profile_text, reply_markup=profile_keyboard())
    await callback.answer()

# ========== ИСТОРИЯ ПОКУПОК ==========
@dp.callback_query(F.data == "profile_history")
async def profile_history(callback: CallbackQuery):
    data = get_user_data(callback.from_user.id)
    if data['history']:
        text = "💳 История покупок 💳\n\n"
        for i, item in enumerate(data['history'], 1):
            text += f"💠 Покупка #{i}: {item}\n"
    else:
        text = "❌ История пуста"
    
    builder = InlineKeyboardBuilder()
    builder.button(text="🏦 Назад в профиль", callback_data="menu_profile")
    
    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()

# ========== ПОПОЛНЕНИЕ БАЛАНСА ==========
@dp.callback_query(F.data == "profile_topup")
async def profile_topup(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    packages = [(50, 65), (100, 130), (200, 260), (500, 650), (1000, 1300)]
    for stars, price in packages:
        builder.button(text=f"⭐️ {stars} ⭐️ = {price}₽", callback_data=f"topup_{stars}")
    builder.button(text="🏦 Назад в профиль", callback_data="menu_profile")
    builder.adjust(1)
    
    text = "💰 Пополнение баланса 💰\n\n💎 Выберите пакет звезд:"
    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await callback.answer()

@dp.callback_query(F.data.startswith("topup_"))
async def process_topup(callback: CallbackQuery):
    stars_amount = int(callback.data.split("_")[1])
    
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title="Пополнение баланса",
        description=f"Покупка {stars_amount} звезд для баланса",
        payload=f"topup_{stars_amount}_{callback.from_user.id}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{stars_amount} Stars", amount=stars_amount)],
        start_parameter="topup",
    )
    await callback.answer()

# ========== ОБРАБОТКА ОПЛАТЫ ==========
@dp.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: Message):
    payload = message.successful_payment.invoice_payload
    
    if payload.startswith("topup_"):
        parts = payload.split("_")
        stars = int(parts[1])
        user_id = int(parts[2])
        
        data = get_user_data(user_id)
        data['balance'] += stars
        
        text = f"""✅ Баланс пополнен на {stars} ⭐️!
💰 Текущий баланс: {data['balance']} ⭐️"""
        await message.answer(text)
    
    elif payload.startswith("buy_"):
        parts = payload.split("_")
        user_id = int(parts[1])
        phone = parts[2]
        country = parts[3]
        
        data = get_user_data(user_id)
        data['history'].append(f"{country} ({phone})")
        
        await message.answer(f"""✅ Оплата прошла успешно! ✅

⏳ Ждите сообщение от администратора в этом боте
🔑 Админ свяжется с вами в ближайшее время""")
        
        # Уведомление админу
        admin_text = f"""👑 Новая покупка! 👑

💎 Покупатель: @{message.from_user.username or 'Нет username'}
💳 ID: {user_id}
🌐 Номер: {phone}
💰 Страна: {country}

🔑 Инструкция:
1. Отправьте номер аккаунта: /send_account_{user_id} НОМЕР
2. После подтверждения отправьте код: /send_code_{user_id} КОД"""
        await bot.send_message(ADMIN_ID, admin_text)
        
        pending_purchases[user_id] = {"phone": phone, "country": country, "status": "waiting_admin"}
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Отправил заявку", callback_data="request_sent")],
            [InlineKeyboardButton(text="❌ Нету такого номера", callback_data="noop")]
        ])
        await message.answer("🔑 Нажмите кнопку, когда получите номер от админа:", reply_markup=keyboard)

@dp.callback_query(F.data == "noop")
async def noop_callback(callback: CallbackQuery):
    await callback.answer("❌ Эта кнопка недоступна", show_alert=True)

@dp.callback_query(F.data == "request_sent")
async def request_sent(callback: CallbackQuery):
    await callback.answer("⏳ Ожидайте, администратор обрабатывает ваш запрос", show_alert=True)

# ========== КОМАНДЫ АДМИНА ==========
@dp.message(Command("send_account"))
async def admin_send_account(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    try:
        parts = message.text.split()
        user_id = int(parts[0].split("_")[2])
        account_number = " ".join(parts[1:])
    except:
        await message.answer("❌ Формат: /send_account_USERID номер_аккаунта")
        return
    
    if not account_number:
        await message.answer("❌ Укажите номер аккаунта после команды")
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отправил заявку", callback_data=f"confirm_account_{user_id}")],
        [InlineKeyboardButton(text="❌ Нету такого номера", callback_data="noop")]
    ])
    
    await bot.send_message(user_id, f"""💎 Сообщение от администратора 💎

🔑 Номер аккаунта: {account_number}

⭐️ Подтвердите получение:""", reply_markup=keyboard)
    await message.answer(f"✅ Номер аккаунта отправлен пользователю {user_id}")

@dp.callback_query(F.data.startswith("confirm_account_"))
async def confirm_account(callback: CallbackQuery):
    user_id = int(callback.data.split("_")[2])
    
    if user_id != callback.from_user.id:
        await callback.answer("Это не ваша покупка!", show_alert=True)
        return
    
    await bot.send_message(ADMIN_ID, f"""✅ Пользователь @{callback.from_user.username} (ID: {user_id}) подтвердил получение номера!
🔑 Отправьте код командой: /send_code_{user_id} КОД""")
    
    await callback.message.edit_text("""✅ Подтверждение отправлено администратору
⏳ Ожидайте код для входа...""")
    await callback.answer()

@dp.message(Command("send_code"))
async def admin_send_code(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    try:
        parts = message.text.split()
        user_id = int(parts[0].split("_")[2])
        code = " ".join(parts[1:])
    except:
        await message.answer("❌ Формат: /send_code_USERID код")
        return
    
    if not code:
        await message.answer("❌ Укажите код после команды")
        return
    
    await bot.send_message(user_id, f"""💎 Сообщение от администратора 💎

🔑 Код для входа: {code}

✅ Спасибо за покупку! ✨""")
    await message.answer(f"✅ Код отправлен пользователю {user_id}")
    
    if user_id in pending_purchases:
        pending_purchases[user_id]['status'] = 'completed'

# ========== ПОКУПКА АККАУНТА ==========
@dp.callback_query(F.data == "menu_buy")
async def menu_buy(callback: CallbackQuery, state: FSMContext):
    await state.set_state(BuyState.waiting_country)
    
    catalog_text = "🌐 Каталог аккаунтов 🌐\n\n"
    for code, info in CATALOG.items():
        stars = get_star_price(info['price_rub'])
        catalog_text += f"{info['flag']} {info['country']} ({code}) - {stars} ⭐️ ({info['price_rub']}₽)\n"
    
    catalog_text += "\n🔑 Введите код страны (например, +91):"
    
    await callback.message.edit_text(catalog_text)
    await callback.answer()

@dp.message(StateFilter(BuyState.waiting_country))
async def process_country(message: Message, state: FSMContext):
    country_code = message.text.strip()
    
    if country_code not in CATALOG:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🌐 Посмотреть каталог", callback_data="menu_buy")]
        ])
        await message.answer("❌ Страна не найдена в каталоге. Попробуйте снова.", reply_markup=keyboard)
        return
    
    country_info = CATALOG[country_code]
    stars = get_star_price(country_info['price_rub'])
    
    await state.update_data(country_code=country_code)
    await state.set_state(BuyState.waiting_payment)
    
    builder = InlineKeyboardBuilder()
    builder.button(text=f"⭐️ Оплатить {stars} ⭐️ ({country_info['price_rub']}₽)", callback_data=f"pay_{country_code}")
    builder.button(text="❌ Отмена", callback_data="menu_main")
    builder.adjust(1)
    
    text = f"""{country_info['flag']} {country_info['country']} ({country_code})

💰 Цена: {stars} ⭐️ ({country_info['price_rub']}₽)
💎 Курс: 1 ⭐️ = {STAR_RATE}₽

🔑 Нажмите кнопку ниже для оплаты:"""
    
    await message.answer(text, reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("pay_"), StateFilter(BuyState.waiting_payment))
async def process_payment(callback: CallbackQuery, state: FSMContext):
    country_code = callback.data.split("_")[1]
    country_info = CATALOG[country_code]
    stars = get_star_price(country_info['price_rub'])
    user_id = callback.from_user.id
    
    data = get_user_data(user_id)
    
    if data['balance'] >= stars:
        data['balance'] -= stars
        data['history'].append(f"{country_info['country']} ({country_code})")
        
        await callback.message.edit_text(f"""✅ Оплата прошла успешно! ✅

⏳ Ждите сообщение от администратора @{ADMIN_USERNAME}
🔑 Админ свяжется с вами в ближайшее время""")
        
        await bot.send_message(ADMIN_ID, f"""👑 Новая покупка! 👑

💎 Покупатель: @{callback.from_user.username or 'Нет username'}
💳 ID: {user_id}
🌐 Номер: {country_code}
💰 Страна: {country_info['country']}

🔑 Отправьте номер аккаунта: /send_account_{user_id} НОМЕР""")
        
        pending_purchases[user_id] = {"phone": country_code, "country": country_info['country'], "status": "waiting_admin"}
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Отправил заявку", callback_data="request_sent")],
            [InlineKeyboardButton(text="❌ Нету такого номера", callback_data="noop")]
        ])
        await bot.send_message(user_id, "🔑 Нажмите кнопку, когда получите номер от админа:", reply_markup=keyboard)
    else:
        await bot.send_invoice(
            chat_id=user_id,
            title=f"Покупка аккаунта {country_info['country']}",
            description=f"Аккаунт {country_info['country']} ({country_code})",
            payload=f"buy_{user_id}_{country_code}_{country_info['country']}",
            currency="XTR",
            prices=[LabeledPrice(label=f"Аккаунт {country_info['country']}", amount=stars)],
            start_parameter="buy_account",
        )
    
    await state.clear()
    await callback.answer()

# ========== ЗАПУСК ==========
async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    print("Бот запущен! Используйте команду /start")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())