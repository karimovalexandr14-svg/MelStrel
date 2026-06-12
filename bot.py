import random
import asyncio
import json
import os
import re
import aiohttp
from datetime import datetime, date, time, timezone
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, PreCheckoutQueryHandler, filters, ContextTypes
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

TOKEN = "8954362600:AAEQWDB2EOHAD32kGYpeG062KRcJu3cf3Q0"
BOT_USERNAME = "melstrel_bot"
SPECIAL_USER = "mellstroec"

DATA_FILE = "bot_data.json"

# Видео файл
VIDEO_FILE = "1.mp4"

# Загружаем API ключ из файла API.txt
def load_api_key():
    if os.path.exists("API.txt"):
        with open("API.txt", "r", encoding="utf-8") as f:
            return f.read().strip()
    return None

API_KEY = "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"
if not API_KEY:
    print("⚠️ ВНИМАНИЕ: API ключ не найден в файле API.txt! Некоторые функции будут ограничены.")

# ========== ХРАНИЛИЩЕ ИСТОРИИ ДИАЛОГОВ ДЛЯ КОМАНДЫ "МЕЛ ИИ" ==========
user_history = {}
MAX_HISTORY_LENGTH = 20

def get_user_history(user_id: str) -> list:
    if user_id not in user_history:
        user_history[user_id] = []
    return user_history[user_id]

def add_to_history(user_id: str, role: str, content: str):
    if user_id not in user_history:
        user_history[user_id] = []
    user_history[user_id].append({"role": role, "content": content})
    if len(user_history[user_id]) > MAX_HISTORY_LENGTH:
        user_history[user_id] = user_history[user_id][-MAX_HISTORY_LENGTH:]

def clear_user_history(user_id: str):
    if user_id in user_history:
        user_history[user_id] = []

# ========== СИСТЕМА ЗВАНИЙ (ПО КОЛИЧЕСТВУ СООБЩЕНИЙ) ==========
RANKS = {
    0: "🌱 Новичок",
    100: "🎮 Игрок",
    500: "⚡ Профи",
    2000: "👑 Мастер",
    5000: "💎 Легенда"
}

def get_rank_by_messages(msg_count: int) -> str:
    rank = "🌱 Новичок"
    for count, title in sorted(RANKS.items(), reverse=True):
        if msg_count >= count:
            rank = title
            break
    return rank

# ========== СТАТИСТИКА СООБЩЕНИЙ ЗА ДЕНЬ ==========
daily_message_stats = {}

async def update_daily_message_stats(chat_id: int, user_id: str):
    today = date.today().isoformat()
    if chat_id not in daily_message_stats:
        daily_message_stats[chat_id] = {"date": today, "users": {}}
    
    if daily_message_stats[chat_id]["date"] != today:
        daily_message_stats[chat_id] = {"date": today, "users": {}}
    
    if user_id not in daily_message_stats[chat_id]["users"]:
        daily_message_stats[chat_id]["users"][user_id] = 0
    daily_message_stats[chat_id]["users"][user_id] += 1

async def get_daily_top(chat_id: int) -> list:
    today = date.today().isoformat()
    if chat_id not in daily_message_stats or daily_message_stats[chat_id]["date"] != today:
        return []
    
    users = daily_message_stats[chat_id]["users"]
    sorted_users = sorted(users.items(), key=lambda x: x[1], reverse=True)[:3]
    
    result = []
    for user_id, count in sorted_users:
        name = chat_members.get(str(chat_id), {}).get(user_id, user_id[:8])
        result.append({"user_id": user_id, "name": name, "count": count})
    return result

# ========== СИСТЕМА АЧИВОК (ДОСТИЖЕНИЙ) ==========
ACHIEVEMENTS_LIST = {
    "first_win": {"name": "🏆 Первая победа", "desc": "Выиграть первую игру", "reward": 50},
    "rich": {"name": "💰 Богач", "desc": "Накопить 10000 MelCoin", "reward": 500},
    "gambler": {"name": "🎲 Азартный", "desc": "Сыграть 100 игр", "reward": 200},
    "talkative": {"name": "💬 Говорун", "desc": "Написать 1000 сообщений", "reward": 300},
    "legend": {"name": "👑 Легенда", "desc": "Достичь звания Легенда", "reward": 1000},
}

user_achievements_list = {}

def unlock_achievement(user_id: str, achievement_name: str) -> bool:
    if user_id not in user_achievements_list:
        user_achievements_list[user_id] = []
    if achievement_name in user_achievements_list[user_id]:
        return False
    user_achievements_list[user_id].append(achievement_name)
    return True

def get_user_achievements(user_id: str) -> list:
    if user_id not in user_achievements_list:
        return []
    return user_achievements_list[user_id]

# ========== НЕЙРОСЕТЬ ДЛЯ КОМАНДЫ "МЕЛ ИИ" ==========

def get_fallback_ai_response(question: str) -> str:
    if "python" in question.lower() or "код" in question.lower():
        return "Я могу помочь с кодом! Что именно тебя интересует? 😊"
    if "привет" in question.lower():
        return "Привет! Чем я могу тебе помочь сегодня? 🌟"
    return "Спасибо за интересный вопрос! Я сейчас обрабатываю запрос. 🔄"

async def get_ai_response(question: str, username: str, user_id: str = None) -> str:
    if not API_KEY:
        return get_fallback_ai_response(question)
    
    history = []
    if user_id:
        history = get_user_history(user_id)
    
    prompt = f"""Ты — МелСтрел, добрый и дружелюбный ИИ-помощник.
Отвечай вежливо, позитивно, с эмодзи.
Помогай пользователю @{username} с вопросом: "{question}"
Будь полезным и приятным в общении.
Твой ответ:"""

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    messages = [
        {"role": "system", "content": "Ты добрый и вежливый ИИ-помощник. Всегда позитивен."}
    ]
    
    if history:
        messages.extend(history[-10:])
    
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": "openai/gpt-3.5-turbo",
        "messages": messages,
        "max_tokens": 500,
        "temperature": 0.8
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    response = data["choices"][0]["message"]["content"].strip()
                    if len(response) > 1000:
                        response = response[:1000] + "..."
                    return response
                else:
                    return get_fallback_ai_response(question)
    except Exception as e:
        print(f"AI ошибка: {e}")
        return get_fallback_ai_response(question)

# ========== ФУНКЦИИ ДЛЯ НОВЫХ ИИ-КОМАНД ==========

async def ai_translate(text: str) -> str:
    if not API_KEY:
        return "API недоступно"
    
    prompt = f"""Переведи следующий текст на русский язык (если текст на русском - переведи на английский). 
Ответь только переводом, без пояснений.

Текст: "{text}"

Перевод:"""
    
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-3.5-turbo",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 500,
        "temperature": 0.5
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post("https://openrouter.ai/api/v1/chat/completions", 
                                   headers=headers, json=payload, timeout=15) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"].strip()
                else:
                    return "❌ Ошибка перевода"
    except Exception as e:
        return f"❌ Ошибка: {e}"

async def ai_rewrite(text: str) -> str:
    if not API_KEY:
        return "API недоступно"
    
    prompt = f"""Перепиши следующий текст красиво, грамотно и интересно. Сохрани смысл, но сделай стиль лучше.
Не добавляй лишних комментариев, только переписанный текст.

Текст: "{text}"

Красивая версия:"""
    
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-3.5-turbo",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 1000,
        "temperature": 0.8
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post("https://openrouter.ai/api/v1/chat/completions", 
                                   headers=headers, json=payload, timeout=20) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"].strip()
                else:
                    return "❌ Ошибка"
    except Exception as e:
        return f"❌ Ошибка: {e}"

async def ai_shorten(text: str) -> str:
    if not API_KEY:
        return "API недоступно"
    
    prompt = f"""Сократи следующий текст, сохраняя главный смысл. Сделай его короче в 2-3 раза.
Ответь только сокращённым текстом.

Текст: "{text}"

Сокращённая версия:"""
    
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-3.5-turbo",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 500,
        "temperature": 0.5
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post("https://openrouter.ai/api/v1/chat/completions", 
                                   headers=headers, json=payload, timeout=15) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"].strip()
                else:
                    return "❌ Ошибка"
    except Exception as e:
        return f"❌ Ошибка: {e}"

async def ai_continue(text: str) -> str:
    if not API_KEY:
        return "API недоступно"
    
    prompt = f"""Продолжи следующий текст логично и интересно. Сохрани стиль и настроение.
Напиши продолжение (5-10 предложений).

Начало: "{text}"

Продолжение:"""
    
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-3.5-turbo",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 500,
        "temperature": 0.9
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post("https://openrouter.ai/api/v1/chat/completions", 
                                   headers=headers, json=payload, timeout=20) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"].strip()
                else:
                    return "❌ Ошибка"
    except Exception as e:
        return f"❌ Ошибка: {e}"

async def ai_fix(text: str) -> str:
    if not API_KEY:
        return "API недоступно"
    
    prompt = f"""Исправь все орфографические, грамматические и пунктуационные ошибки в тексте.
Верни только исправленный текст, без пояснений.

Текст: "{text}"

Исправленный текст:"""
    
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-3.5-turbo",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 500,
        "temperature": 0.3
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post("https://openrouter.ai/api/v1/chat/completions", 
                                   headers=headers, json=payload, timeout=15) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"].strip()
                else:
                    return "❌ Ошибка"
    except Exception as e:
        return f"❌ Ошибка: {e}"

async def ai_explain(concept: str) -> str:
    if not API_KEY:
        return "API недоступно"
    
    prompt = f"""Объясни следующее понятие простыми словами, как для ребёнка.
Будь понятен, используй примеры. Напиши 3-5 предложений.

Что объяснить: "{concept}"

Простое объяснение:"""
    
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "openai/gpt-3.5-turbo",
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 500,
        "temperature": 0.7
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post("https://openrouter.ai/api/v1/chat/completions", 
                                   headers=headers, json=payload, timeout=15) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"].strip()
                else:
                    return "❌ Ошибка"
    except Exception as e:
        return f"❌ Ошибка: {e}"

# ========== ДОБРЫЙ МЕЛЛСТРОЙ ==========

class KindMelstroyBot:
    def __init__(self):
        self.last_response_time = {}
        
    # Добрые сообщения от Меллстроя
    KIND_MESSAGES = [
        "✨ @{}, ты сегодня просто великолепен! Так держать! ✨",
        "🌟 @{}, твоя энергия заряжает весь чат позитивом! 💫",
        "💫 @{}, ты — лучик света в этом мире! Продолжай сиять! ☀️",
        "🎯 @{}, у тебя отличное чувство юмора! Ты крут! 😊",
        "🏆 @{}, сегодня ты — король общения! Браво! 👑",
        "💎 @{}, твои сообщения — как драгоценности! Ценю тебя! 💖",
        "🌈 @{}, ты делаешь этот чат ярче! Спасибо тебе! 🎨",
        "🎉 @{}, с тобой всегда весело! Ты настоящая звезда чата! ⭐",
        "🤗 @{}, обнимаю тебя за твою доброту и отзывчивость! 💕",
        "🌺 @{}, ты как цветок среди полей — украшаешь всех вокруг! 🦋",
        "🔥 @{}, твоя харизма зажигает других! Так держать! ⚡",
        "🎭 @{}, ты настоящий мастер слова! Читаю твои сообщения с удовольствием! 📖",
        "🎨 @{}, у тебя творческий подход к общению! Это прекрасно! 🖼️",
        "🧠 @{}, твой интеллект впечатляет! Всегда интересно читать! 📚",
        "💪 @{}, ты становишься только лучше с каждым сообщением! Продолжай! 🚀",
        "🌊 @{}, твоя энергия подобна океану — безгранична! 🌊",
        "🍀 @{}, желаю тебе удачи во всём! Ты этого заслуживаешь! ✨",
        "🎵 @{}, твои мысли звучат как прекрасная музыка! 🎶",
        "📸 @{}, твоё присутствие в чате делает его идеальным! 🤳",
        "🏅 @{}, сегодня ты получишь золото за лучшее сообщение! 🥇"
    ]
    
    # Добрые советы и поддержка
    SUPPORT_MESSAGES = [
        "🤗 @{}, не забывай отдыхать и заботиться о себе! Ты важен! 💚",
        "🌙 @{}, желаю тебе отличного настроения и удачного дня! 🌟",
        "☕ @{}, выпей чашечку чая или кофе, ты это заслужил! 🍵",
        "📖 @{}, помни: каждый день — это новая возможность стать лучше! 💪",
        "🎯 @{}, у тебя всё получится! Верю в тебя! 🌈",
        "💖 @{}, ты уникален и неповторим! Никогда не забывай об этом! ✨",
        "🌱 @{}, каждый день ты растешь как личность! Это прекрасно! 🌳",
        "🕊️ @{}, желаю тебе мира и гармонии в душе! ☮️",
        "🌞 @{}, пусть твой день будет таким же ярким, как твоя улыбка! 😊",
        "🎁 @{}, жизнь готовит для тебя что-то прекрасное! Жди сюрпризов! 🎀"
    ]
    
    async def get_random_user(self, chat_id: int) -> tuple:
        """Выбирает случайного пользователя из чата"""
        users = chat_members.get(str(chat_id), {})
        if not users:
            return None, None
        
        available_users = [(uid, name) for uid, name in users.items() if uid != str(TOKEN)]
        
        if not available_users:
            return None, None
        
        return random.choice(available_users)
    
    async def get_kind_message(self, username: str) -> str:
        """Генерирует доброе сообщение"""
        msg_type = random.choices(["kind", "support"], weights=[0.7, 0.3])[0]
        
        if msg_type == "support":
            msg = random.choice(self.SUPPORT_MESSAGES)
        else:
            msg = random.choice(self.KIND_MESSAGES)
        
        return f"👑 **МЕЛЛСТРОЙ** 👑\n\n{msg.format(username)}\n\n💫 _Ты делаешь этот мир лучше!_ 💫"
    
    async def should_send_message(self, chat_id: int) -> bool:
        """Определяет, нужно ли отправить сообщение (от 10 минут до 2 часов)"""
        now = datetime.now().timestamp()
        last = self.last_response_time.get(chat_id, 0)
        
        interval = random.randint(600, 7200)
        
        if now - last >= interval:
            self.last_response_time[chat_id] = now
            return True
        return False
    
    async def send_random_kind_message(self, context: ContextTypes.DEFAULT_TYPE):
        """Отправляет доброе сообщение случайному пользователю в случайном чате"""
        if not chat_members:
            return
        
        chat_ids = list(chat_members.keys())
        if not chat_ids:
            return
        
        random.shuffle(chat_ids)
        
        for chat_id_str in chat_ids:
            chat_id = int(chat_id_str)
            
            if not await self.should_send_message(chat_id):
                continue
            
            user_id, username = await self.get_random_user(chat_id)
            if not user_id or not username:
                continue
            
            message = await self.get_kind_message(username)
            
            try:
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=message,
                    parse_mode="Markdown"
                )
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Добрый Меллстрой написал в чате {chat_id} (@{username})")
                break
            except Exception as e:
                print(f"Ошибка отправки: {e}")
                continue

# ========== ФУНКЦИЯ ОТПРАВКИ ВИДЕО ==========

async def send_video_to_all_chats(context: ContextTypes.DEFAULT_TYPE):
    """Отправляет видео во все чаты, где есть бот"""
    if not os.path.exists(VIDEO_FILE):
        print(f"❌ Видео файл {VIDEO_FILE} не найден!")
        return
    
    chat_ids = list(chat_members.keys())
    if not chat_ids:
        print("❌ Нет чатов для отправки видео")
        return
    
    print(f"\n{'='*50}")
    print(f"📹 НАЧАЛО ОТПРАВКИ ВИДЕО в {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*50}")
    
    for chat_id_str in chat_ids:
        chat_id = int(chat_id_str)
        try:
            # Отправляем сообщение Mellstroy alive!
            await context.bot.send_message(
                chat_id=chat_id,
                text="🎬 **Mellstroy alive!** 🎬",
                parse_mode="Markdown"
            )
            print(f"✅ Отправлено сообщение 'Mellstroy alive!' в чат {chat_id}")
            
            # Отправляем 10 видео
            for i in range(1, 11):
                with open(VIDEO_FILE, 'rb') as video_file:
                    await context.bot.send_video(
                        chat_id=chat_id,
                        video=video_file,
                        caption=f"🎥 Видео {i}/10",
                        supports_streaming=True
                    )
                print(f"   📹 Отправлено видео {i}/10 в чат {chat_id}")
                await asyncio.sleep(1)  # Небольшая задержка между видео
            
            print(f"✅ Завершена отправка в чат {chat_id} (10 видео)\n")
            
        except Exception as e:
            print(f"❌ Ошибка при отправке в чат {chat_id}: {e}\n")
    
    print(f"{'='*50}")
    print(f"📹 ОТПРАВКА ВИДЕО ЗАВЕРШЕНА в {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*50}\n")

# ========== ОСНОВНЫЕ ФУНКЦИИ БОТА ==========

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "balances": {}, "chat_members": {}, "user_messages_count": {}, "user_achievements": {},
        "user_nicknames": {}, "farms": {}, "last_claim": {}, "mines_games": {}, "daily_sent": {},
        "giveaways": {}, "last_special_refill": {}, "free_used": False, "free_used_by": None,
        "daily_bonus": {}, "user_stats": {}, "slot_wins": {}, "race_wins": {}, "fishing_caught": {},
        "gift_limit": {}
    }

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

data = load_data()
balances = data.get("balances", {})
chat_members = data.get("chat_members", {})
user_messages_count = data.get("user_messages_count", {})
user_achievements = data.get("user_achievements", {})
user_nicknames = data.get("user_nicknames", {})
farms = data.get("farms", {})
last_claim = data.get("last_claim", {})
mines_games = data.get("mines_games", {})
daily_sent = data.get("daily_sent", {})
giveaways = data.get("giveaways", {})
last_special_refill = data.get("last_special_refill", {})
free_used = data.get("free_used", False)
free_used_by = data.get("free_used_by", None)
daily_bonus = data.get("daily_bonus", {})
user_stats = data.get("user_stats", {})
slot_wins = data.get("slot_wins", {})
race_wins = data.get("race_wins", {})
fishing_caught = data.get("fishing_caught", {})
gift_limit = data.get("gift_limit", {})

def save_all():
    data["balances"] = balances
    data["chat_members"] = chat_members
    data["user_messages_count"] = user_messages_count
    data["user_achievements"] = user_achievements
    data["user_nicknames"] = user_nicknames
    data["farms"] = farms
    data["last_claim"] = last_claim
    data["mines_games"] = mines_games
    data["daily_sent"] = daily_sent
    data["giveaways"] = giveaways
    data["last_special_refill"] = last_special_refill
    data["free_used"] = free_used
    data["free_used_by"] = free_used_by
    data["daily_bonus"] = daily_bonus
    data["user_stats"] = user_stats
    data["slot_wins"] = slot_wins
    data["race_wins"] = race_wins
    data["fishing_caught"] = fishing_caught
    data["gift_limit"] = gift_limit
    save_data(data)

# ========== ЛИМИТ ПОДАРКОВ ==========
async def check_gift_limit(user_id: str, amount: int) -> tuple:
    today = date.today().isoformat()
    if user_id not in gift_limit:
        gift_limit[user_id] = {"total": 0, "date": today}
        save_all()
    if gift_limit[user_id]["date"] != today:
        gift_limit[user_id] = {"total": 0, "date": today}
        save_all()
    sent_today = gift_limit[user_id]["total"]
    remaining = 1000 - sent_today
    return sent_today, remaining

async def add_to_gift_limit(user_id: str, amount: int):
    today = date.today().isoformat()
    if user_id not in gift_limit:
        gift_limit[user_id] = {"total": 0, "date": today}
    if gift_limit[user_id]["date"] != today:
        gift_limit[user_id] = {"total": 0, "date": today}
    gift_limit[user_id]["total"] += amount
    save_all()

# Достижения (старые по сообщениям)
ACHIEVEMENTS = {
    100: "📜 Болтун",
    500: "🎤 Говорун",
    1000: "👑 Король болтовни",
    5000: "💎 Легенда чата"
}

# ========== 100 КОМПЛИМЕНТОВ ==========
COMPLIMENTS = [
    "молодец, @{}! Так держать! 👍", "@{}, ты просто гений! 🧠", "Вау, @{}! Ты сегодня в ударе! ⚡",
    "@{}, ты сияешь как звезда! ✨", "Ого, @{}! Твоя крутость зашкаливает! 😎", "@{}, ты лучший в этом чате! 👑",
    "Братан, @{}, ты огонь! 🔥", "@{}, у тебя талант! 🎨", "Ты крут, @{}! Не иначе! 💪",
    "@{}, твои сообщения — это искусство! 🖼️", "Эй, @{}, ты сегодня великолепен! 🌟", "@{}, ты как свежий воздух в этом чате! 🌬️",
    "Чел, @{}, ты нереально крут! 🚀", "@{}, твоя уверенность вдохновляет! 💯", "Боже, @{}, ты просто космос! 🌌",
    "@{}, ты делаешь этот мир лучше! 🌍", "Слушай, @{}, ты реально крутой перс! 👊", "@{}, твоя энергия заряжает всех! 🔋",
    "Ты пушка, @{}! 🎯", "@{}, ты как утренний кофе — бодришь всех! ☕", "Чувак, @{}, ты легенда! 🏆",
    "@{}, у тебя отличное чувство юмора! 😂", "@{}, ты выглядишь мощно сегодня! 💪", "Ты красавчик, @{}! 🔥",
    "@{}, ты просто машина! 🏎️", "С тобой весело, @{}! 🎉", "@{}, ты душа компании! 🎭",
    "Ты сделал мой день, @{}! ☀️", "@{}, у тебя золотые руки! ✋", "Ты нереально крут, @{}! 🌟",
    "@{}, ты как рок-звезда! 🎸", "С тобой не страшны никакие трудности, @{}! 🦸", "@{}, ты просто волшебник! 🧙",
    "Ты украшение этого чата, @{}! 💎", "@{}, твой интеллект поражает! 📚", "Ты настоящий воин, @{}! ⚔️",
    "@{}, ты как луч света в тёмном царстве! 🔦", "Ты супергерой, @{}! 🦸‍♂️", "@{}, твоя доброта согревает сердца! 🔥",
    "Ты нереальный, @{}! 🌈", "@{}, ты как новый iPhone — все хотят тебя! 📱", "Ты просто пушка-гонка, @{}! 💨",
    "@{}, ты как бриллиант среди стекла! 💎", "Ты лучший собеседник, @{}! 🗣️", "@{}, твой стиль — это огонь! 👔",
    "Ты как хорошее вино — становишься лучше, @{}! 🍷", "@{}, ты настоящий друг! 🤝", "Ты заряжаешь позитивом, @{}! 🌞",
    "@{}, ты как праздник каждый день! 🎊", "Ты просто космос, @{}! 🚀", "@{}, у тебя вкус как у миллионера! 💰",
    "Ты как Ferrari среди тачек, @{}! 🏎️", "@{}, твоя улыбка освещает комнату! 😁", "Ты как WiFi — всегда нужен, @{}! 📶",
    "@{}, ты как пицца с ананасом — спорно, но вкусно! 🍕", "Ты настоящий профи, @{}! 🎓", "@{}, ты как шоколад — всех радуешь! 🍫",
    "Ты как утренняя зарядка — бодришь, @{}! 🤸", "@{}, ты как Netflix — поднимаешь настроение! 📺", "Ты как чашечка кофе — делаешь утро добрым, @{}! ☕",
    "@{}, ты как солнце в пасмурный день! 🌤️", "Ты просто умница, @{}! 🎓", "@{}, ты как кот — милый и независимый! 🐱",
    "Ты как свежий хлеб — всем нужен, @{}! 🥖", "@{}, ты как Рокки — никогда не сдаёшься! 🥊", "Ты как Тони Старк — гений и богач, @{}! 💰",
    "@{}, ты как Бэтмен — спасаешь всех! 🦇", "Ты как Шерлок Холмс — всё видишь насквозь, @{}! 🔍", "@{}, ты как Гарри Поттер — у тебя есть магия! 🪄",
    "Ты как Форрест Гамп — у тебя всё получается, @{}! 🏃", "@{}, ты как Джеймс Бонд — стильный и крутой! 🕴️", "Ты как Терминатор — не остановим, @{}! 🤖",
    "@{}, ты как Джокер — безумно крутой! 🃏", "Ты как Халк — сильный и злой, @{}! 💚", "@{}, ты как Тор — бог грома! ⚡",
    "Ты как Железный человек — у тебя есть стиль, @{}! 🤖", "@{}, ты как Капитан Америка — защитник справедливости! 🛡️", "Ты как Человек-паук — ловкий и быстрый, @{}! 🕷️",
    "@{}, ты как Веном — всех побеждаешь! 🖤", "Ты как Дэдпул — весёлый и безумный, @{}! 🔫", "@{}, ты как Флеш — быстрее ветра! ⚡",
    "Ты как Аквамен — король океана, @{}! 🌊", "@{}, ты как Супермен — спасаешь всех! 🦸", "Ты как Ведьмак — крут и неустрашим, @{}! 🐺",
    "@{}, ты как Джон Уик — всех укладываешь! 🔫", "Ты как Киану Ривз — самый крутой, @{}! 🎬", "@{}, ты как Леонардо ДиКаприо — наконец получил Оскар! 🏆",
    "Ты как Бред Питт — красавчик, @{}! 🎭", "@{}, ты как Анджелина Джоли — всех затмеваешь! 🌟", "Ты как Мерлин Монро — сексуален, @{}! 💋",
    "@{}, ты как Фредди Меркьюри — голос поколения! 🎤", "Ты как Майкл Джексон — король, @{}! 👑", "@{}, ты как Бейонсе — королева! 👸",
    "Ты как Эминем — рвёшь всех на рифме, @{}! 🎙️", "@{}, ты как Шакира — твои бедра не врут! 💃", "Ты как Рианна — бриллиантовая, @{}! 💎",
    "@{}, ты как Джастин Бибер — у тебя миллионы фанатов! 🌟", "Ты как Эд Ширан — поёшь для души, @{}! 🎸", "@{}, ты как Билли Айлиш — странная, но крутая! 🌑", "Ты просто замечательный, @{}! 💖"
]

# ========== 100 ОСКОРБЛЕНИЙ (ДРУЖЕЛЮБНАЯ ВЕРСИЯ) ==========
FRIENDLY_INSULTS = [
    "😅 @{}, ну ты сегодня не в форме, бывает лучше! Но я в тебя верю! 💪",
    "🤪 @{}, ой всё! Ты меня сегодня удивил! 😄",
    "😄 @{}, ну ты даёшь! Не ожидал от тебя такого, но ты всё равно красавчик! ✨",
    "😂 @{}, это было неожиданно! Ты уникален в своём роде! 🌟",
    "😆 @{}, ладно, прощаю тебя за этот раз! Ты же хороший человек! 🤗",
    "🤭 @{}, ну ты забавный! Продолжай в том же духе! 😊",
    "😜 @{}, ты сегодня в ударе! Так держать! 👍",
    "😊 @{}, ничего, бывает! Главное, что ты есть! 💖"
]

# ========== 100 ПРЕДСКАЗАНИЙ ==========
PREDICTIONS = [
    "Тебя ждёт много кофе ☕", "Завтра ты найдёшь 100 рублей 💰", "Кто-то думает о тебе 😏", "Сегодня твой день! 🌟",
    "В ближайшее время тебя ждёт сюрприз 🎁", "Твоя удача уже близко 🍀", "Жди хороших новостей 📰", "Тебя ждёт приятная встреча 🤝",
    "Скоро исполнится твоё желание ✨", "Деньги будут течь рекой 💸", "Тебя ждёт успех в делах 📈", "Любовь стучится в твою дверь 💕",
    "Жди гостей 🚪", "Твой труд будет вознаграждён 🏆", "Скоро ты получишь подарок 🎀", "Тебя ждёт путешествие ✈️",
    "Удача улыбнётся тебе 😊", "Жди повышения на работе 📊", "Твоя мечта скоро сбудется 🌠", "Тебя ждёт приятный сюрприз 🎊",
    "Скоро ты встретишь старых друзей 👥", "Тебя ждёт вкусный ужин 🍕", "Жди хороших известий по телефону 📞", "Твоя карьера пойдёт в гору 📈",
    "Тебя ждёт романтический вечер 🌹", "Скоро ты выиграешь спор 🥊", "Тебя ждёт финансовый успех 💵", "Жди приятного письма ✉️",
    "Твоё здоровье улучшится 💪", "Тебя ждёт творческий подъём 🎨", "Скоро ты получишь комплимент 🗣️", "Тебя ждёт удачная покупка 🛍️",
    "Жди приглашения на праздник 🎉", "Твоя интуиция тебя не подведёт 🔮", "Тебя ждёт спокойный и приятный день 🌸", "Скоро ты станешь богаче 💎",
    "Тебя ждёт интересное знакомство 👋", "Жди похвалы от начальства 📋", "Твоя семья будет радовать тебя 👨‍👩‍👧", "Тебя ждёт радостное событие 🎈",
    "Скоро ты найдёшь потерянную вещь 🔍", "Тебя ждёт приятная прогулка 🚶", "Жди сладкого подарка 🍬", "Твоя жизнь изменится к лучшему 🌈",
    "Тебя ждёт уютный вечер дома 🛋️", "Скоро ты получишь благодарность 🙏", "Тебя ждёт новая возможность 🚪", "Жди приятного сюрприза от близких 👨‍👩‍👧‍👦",
    "Твоя работа будет оценена по достоинству 🏅", "Тебя ждёт солнечное утро ☀️", "Скоро ты станешь популярным 🎤", "Тебя ждёт вкусный кофе и круассан 🥐",
    "Жди неожиданного звонка 📱", "Твоя смелость приведёт к успеху 🦁", "Тебя ждёт тёплая компания 🍻", "Скоро ты получишь важную информацию 📃",
    "Тебя ждёт спокойный сон 😴", "Жди приятного сюрприза на работе 💼", "Твоя улыбка принесёт удачу 😁", "Тебя ждёт долгожданный отпуск 🏖️",
    "Скоро ты купишь что-то очень нужное 🛒", "Тебя ждёт приятная новость 📢", "Жди, когда фортуна повернётся к тебе лицом 🎰", "Твоя доброта вернётся к тебе вдвойне 🔄",
    "Тебя ждёт вечеринка с друзьями 🎊", "Скоро ты получишь подарок судьбы 🎴", "Тебя ждёт приятное известие по почте 📬", "Жди исполнения желания в ближайшие дни 📅",
    "Твоя жизнь станет ярче и насыщеннее 🎨", "Тебя ждёт удача в любви 💖", "Скоро ты найдёшь то, что искал 🔎", "Тебя ждёт весёлый и беззаботный день 🥳",
    "Жди приятного сюрприза от природы 🌿", "Твоя настойчивость принесёт плоды 🍎", "Тебя ждёт неожиданная радость 😇", "Скоро ты получишь важное сообщение 💬",
    "Тебя ждёт успех в творчестве 🖌️", "Жди приятного вечера в кругу семьи 🏡", "Твоя мечта станет реальностью 🌟", "Тебя ждёт путешествие мечты 🧳",
    "Скоро ты станешь свидетелем чуда ✝️", "Тебя ждёт приятное знакомство с интересным человеком 👤", "Жди повышения по службе 📈", "Твои старания будут вознаграждены 💰",
    "Тебя ждёт приятный сюрприз от любимых 💝", "Скоро ты получишь долгожданный ответ ✅", "Тебя ждёт радостное событие в семье 👪", "Жди приятного подарка от друзей 🎁",
    "Твоя жизнь наполнится яркими красками 🎨", "Тебя ждёт удача в начинаниях 🚀", "Скоро ты встретишь свою любовь 💑", "Тебя ждёт приятный отдых и релаксация 🧘",
    "Жди приятных перемен в жизни 🔄", "Твоя верность себе принесёт успех 🦚", "Тебя ждёт счастливое стечение обстоятельств 🍀", "Скоро ты получишь то, о чём давно мечтал 🌠",
    "Тебя ждёт приятное времяпрепровождение с близкими 🎲", "Жди солнечного настроения даже в дождливый день ☔", "Твои планы обязательно сбудутся 📝",
    "Тебя ждёт встреча с прошлым, которая принесёт радость 🔙", "Скоро твоя жизнь изменится в лучшую сторону 🌺", "Тебя ждёт успех во всём, за что ты возьмёшься 🌟"
]

# Игры
SLOT_SYMBOLS = ["🍒", "🍋", "🍊", "🍉", "⭐", "💎", "7️⃣", "🎰"]
SLOT_PAYOUTS = {
    ("🍒", "🍒", "🍒"): 5,
    ("🍋", "🍋", "🍋"): 7,
    ("🍊", "🍊", "🍊"): 10,
    ("🍉", "🍉", "🍉"): 15,
    ("⭐", "⭐", "⭐"): 20,
    ("💎", "💎", "💎"): 50,
    ("7️⃣", "7️⃣", "7️⃣"): 100,
    ("🎰", "🎰", "🎰"): 200,
}

CARS = ["🏎️ Ferrari", "🚗 Lamborghini", "🚙 BMW", "🚘 Mercedes", "🏁 Tesla", "🚓 Porsche"]

FISHES = [
    {"name": "🐟 Пескарь", "value": 5, "chance": 35},
    {"name": "🐠 Окунь", "value": 10, "chance": 25},
    {"name": "🐡 Щука", "value": 20, "chance": 15},
    {"name": "🐋 Сом", "value": 35, "chance": 10},
    {"name": "🦈 Акула", "value": 50, "chance": 8},
    {"name": "🐉 Золотая рыбка", "value": 100, "chance": 5},
    {"name": "🧜‍♀️ Русалка", "value": 500, "chance": 1},
    {"name": "🐙 Кракен", "value": 1000, "chance": 1},
]

ROLES = ["друг", "помощник", "весельчак", "умник", "красавчик", "герой", "звезда", "талант", "мастер", "чемпион"]

def get_upgrade_cost(level: int) -> int:
    cost = 5 + (level - 1) * 2
    return min(cost, 50)

def get_farm_income(level: int) -> int:
    income = 1 + int((level - 1) * 0.35)
    return min(income, 35)

async def get_balance(user_id: str) -> int:
    if user_id not in balances:
        balances[user_id] = 15
        save_all()
    return balances[user_id]

async def update_balance(user_id: str, amount: int):
    if user_id not in balances:
        balances[user_id] = 15
    balances[user_id] += amount
    save_all()

async def update_user_stats(user_id: str, game: str, won: bool, amount: int):
    if user_id not in user_stats:
        user_stats[user_id] = {"wins": 0, "losses": 0, "games": {}, "total_bet": 0, "total_win": 0}
    if game not in user_stats[user_id]["games"]:
        user_stats[user_id]["games"][game] = {"wins": 0, "losses": 0}
    if won:
        user_stats[user_id]["wins"] += 1
        user_stats[user_id]["games"][game]["wins"] += 1
        user_stats[user_id]["total_win"] += amount
        if user_stats[user_id]["wins"] == 1:
            if unlock_achievement(user_id, "first_win"):
                reward = ACHIEVEMENTS_LIST["first_win"]["reward"]
                await update_balance(user_id, reward)
        total_games = user_stats[user_id]["wins"] + user_stats[user_id]["losses"]
        if total_games >= 100:
            if unlock_achievement(user_id, "gambler"):
                reward = ACHIEVEMENTS_LIST["gambler"]["reward"]
                await update_balance(user_id, reward)
    else:
        user_stats[user_id]["losses"] += 1
        user_stats[user_id]["games"][game]["losses"] += 1
    user_stats[user_id]["total_bet"] += amount
    save_all()

def get_favorite_game(user_id: str) -> str:
    if user_id not in user_stats:
        return "Нет игр"
    games = user_stats[user_id].get("games", {})
    if not games:
        return "Нет игр"
    return max(games.items(), key=lambda x: x[1]["wins"] + x[1]["losses"])[0]

async def check_special_user_balance():
    user_id = SPECIAL_USER
    now = datetime.now()
    last_hour = now.replace(minute=0, second=0, microsecond=0)
    last_refill = last_special_refill.get(user_id)
    if not last_refill or datetime.fromtimestamp(last_refill) < last_hour:
        if user_id not in balances:
            balances[user_id] = 10000
        else:
            balances[user_id] += 10000
        last_special_refill[user_id] = now.timestamp()
        save_all()

async def create_mines_field(bet: int, mines_count: int):
    total_cells = 9
    safe_cells = total_cells - mines_count
    cells = [1] * mines_count + [0] * safe_cells
    random.shuffle(cells)
    return cells

def get_mines_keyboard(field, opened, game_active=True):
    keyboard = []
    for i in range(0, 9, 3):
        row = []
        for j in range(3):
            idx = i + j
            if not game_active:
                if field[idx] == 1:
                    row.append(InlineKeyboardButton("💣", callback_data=f"mines_none_{idx}"))
                elif idx in opened:
                    row.append(InlineKeyboardButton("✅", callback_data=f"mines_none_{idx}"))
                else:
                    row.append(InlineKeyboardButton("⬜", callback_data=f"mines_none_{idx}"))
            else:
                if idx in opened:
                    row.append(InlineKeyboardButton("✅", callback_data=f"mines_none_{idx}"))
                else:
                    row.append(InlineKeyboardButton("❓", callback_data=f"mines_open_{idx}"))
        keyboard.append(row)
    return keyboard

async def check_daily_limit(user_id: str) -> tuple:
    today = date.today().isoformat()
    if user_id not in daily_sent:
        daily_sent[user_id] = {"total": 0, "date": today}
        save_all()
    if daily_sent[user_id]["date"] != today:
        daily_sent[user_id] = {"total": 0, "date": today}
        save_all()
    sent_today = daily_sent[user_id]["total"]
    remaining = 1000 - sent_today
    return sent_today, remaining

async def add_to_daily_sent(user_id: str, amount: int):
    today = date.today().isoformat()
    if user_id not in daily_sent:
        daily_sent[user_id] = {"total": 0, "date": today}
    if daily_sent[user_id]["date"] != today:
        daily_sent[user_id] = {"total": 0, "date": today}
    daily_sent[user_id]["total"] += amount
    save_all()

# ========== ИГРЫ ==========

async def play_slots(bet: int) -> tuple:
    result = [random.choice(SLOT_SYMBOLS) for _ in range(3)]
    combo = tuple(result)
    if combo in SLOT_PAYOUTS:
        win = bet * SLOT_PAYOUTS[combo]
        return True, win, f"{' '.join(result)} - ДЖЕКПОТ! +{win} MelCoin"
    elif result[0] == result[1] == result[2]:
        win = bet * 3
        return True, win, f"{' '.join(result)} - Три в ряд! +{win} MelCoin"
    elif result[0] == result[1] or result[1] == result[2] or result[0] == result[2]:
        win = bet * 1.5
        return True, int(win), f"{' '.join(result)} - Два совпадения! +{int(win)} MelCoin"
    else:
        return False, bet, f"{' '.join(result)} - Ничего не выпало! -{bet} MelCoin"

async def play_race(bet: int, car_choice: int) -> tuple:
    computer_car = random.randint(0, len(CARS)-1)
    player_car = car_choice - 1 if 1 <= car_choice <= len(CARS) else random.randint(0, len(CARS)-1)
    player_pos = random.randint(1, 6)
    computer_pos = random.randint(1, 6)
    if player_pos > computer_pos:
        win = bet * 2
        return True, win, f"🏁 {CARS[player_car]} финишировал {player_pos}-м!\n🏁 {CARS[computer_car]} финишировал {computer_pos}-м!\n✅ Ты победил! +{win} MelCoin"
    else:
        return False, bet, f"🏁 {CARS[player_car]} финишировал {player_pos}-м!\n🏁 {CARS[computer_car]} финишировал {computer_pos}-м!\n❌ Ты проиграл! -{bet} MelCoin"

async def play_fishing(bet: int) -> tuple:
    total_chance = sum(f["chance"] for f in FISHES)
    roll = random.randint(1, total_chance)
    cumulative = 0
    for fish in FISHES:
        cumulative += fish["chance"]
        if roll <= cumulative:
            win = fish["value"] * (bet // 10)
            if win > 0:
                return True, win, f"🎣 Ты поймал {fish['name']}! +{win} MelCoin"
            else:
                return False, bet, f"🎣 Ты поймал {fish['name']} (мелкая)... -{bet} MelCoin"
    return False, bet, "🎣 Ничего не поймал! -{bet} MelCoin"

async def play_roulette(bet: int, bet_type: str, bet_value=None) -> tuple:
    number = random.randint(0, 36)
    color = "красное" if (1 <= number <= 10 and number % 2 == 1) or (11 <= number <= 18 and number % 2 == 0) or (19 <= number <= 28 and number % 2 == 1) or (29 <= number <= 36 and number % 2 == 0) else "чёрное"
    if number == 0:
        color = "зелёное"
    if bet_type == "color":
        if bet_value.lower() in ["красное", "красный", "red"]:
            win = bet * 2 if color == "красное" else 0
        elif bet_value.lower() in ["чёрное", "чёрный", "black"]:
            win = bet * 2 if color == "чёрное" else 0
        else:
            win = 0
        if win > 0:
            return True, win, f"🎰 Выпало: {number} ({color})\n✅ Ты угадал цвет! +{win} MelCoin"
        else:
            return False, bet, f"🎰 Выпало: {number} ({color})\n❌ Ты не угадал цвет! -{bet} MelCoin"
    elif bet_type == "number":
        try:
            num = int(bet_value)
            if num == number:
                win = bet * 35
                return True, win, f"🎰 Выпало: {number} ({color})\n🎉 ТОЧНОЕ ПОПАДАНИЕ! +{win} MelCoin"
            else:
                return False, bet, f"🎰 Выпало: {number} ({color})\n❌ Ты не угадал число! -{bet} MelCoin"
        except:
            return False, bet, f"🎰 Выпало: {number} ({color})\n❌ Ошибка ставки! -{bet} MelCoin"

async def get_daily_bonus(user_id: str) -> tuple:
    today = date.today().isoformat()
    if user_id not in daily_bonus:
        daily_bonus[user_id] = {"last": None, "streak": 0}
    last_bonus = daily_bonus[user_id].get("last")
    if last_bonus == today:
        return False, 0, "❌ Ты уже получал бонус сегодня! Приходи завтра."
    if last_bonus and (date.fromisoformat(today) - date.fromisoformat(last_bonus)).days == 1:
        daily_bonus[user_id]["streak"] += 1
    else:
        daily_bonus[user_id]["streak"] = 1
    streak = daily_bonus[user_id]["streak"]
    bonus = min(50 + (streak - 1) * 5, 500)
    daily_bonus[user_id]["last"] = today
    save_all()
    return True, bonus, f"🎁 Ежедневный бонус! День {streak} подряд!\n💰 +{bonus} MelCoin"

# ========== СТАРТОВОЕ СООБЩЕНИЕ ==========

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    user_name = update.effective_user.first_name
    balance = await get_balance(user_id)
    await check_farm_claim(user_id)
    
    keyboard = [
        [InlineKeyboardButton("💰 Баланс", callback_data="balance")],
        [InlineKeyboardButton("⭐ Пополнить", callback_data="recharge")],
        [InlineKeyboardButton("🎮 Меню игр", callback_data="games_menu")],
        [InlineKeyboardButton("🌾 Моя ферма", callback_data="farm_menu")],
        [InlineKeyboardButton("💣 Мины", callback_data="mines_menu")],
        [InlineKeyboardButton("🎁 Раздачи", callback_data="giveaway_menu")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    farm_text = ""
    if user_id in farms:
        farm = farms[user_id]
        farm_text = f"\n\n🌾 Твоя ферма: {farm['name']} (ур. {farm['level']})\n💰 Доход: {get_farm_income(farm['level'])} MelCoin/день"
    
    free_text = ""
    if not free_used:
        free_text = "\n\n✨ **СЕКРЕТНАЯ КОМАНДА:** напиши `мелкоин` и получи БЕСКОНЕЧНОЕ БОГАТСТВО! (доступно 1 раз на весь бот)"
    elif free_used_by:
        free_text = f"\n\n🔒 Команда `мелкоин` уже использована пользователем {free_used_by}"
    
    await update.message.reply_text(
        f"🌟ДОБРО ПОЖАЛОВАТЬ, {user_name.upper()}!🌟\n\n"
        f"💰 Твой баланс: {balance} MelCoin 💎{farm_text}{free_text}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📜 ПОЛНЫЙ СПИСОК КОМАНД:\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"**👤 ПРОФИЛЬ:** `мел баланс`, `мел профиль`, `мел топ`, `мел актив`, `мел бонус`, `мел звания`, `мел ачивки`\n\n"
        f"**🤖 ИИ:** `мел ии [вопрос]`, `мел ии очистить историю`, `мел ии перевод`, `мел ии рерайт`, `мел ии сократи`, `мел ии продолжи`, `мел ии исправь`, `мел ии объясни`\n\n"
        f"**🎲 ПРЕДСКАЗАНИЯ:** `мел данет [вопрос]`, `мел инфа [утверждение]`\n\n"
        f"**🎰 КАЗИНО:** `мел казино` — все азартные игры\n"
        f"**🏀 СПОРТ:** `мел спорт` — все спортивные игры\n"
        f"**🚗 ГОНКИ:** `мел гонки` — гоночные игры\n"
        f"**🎣 РЫБАЛКА:** `мел рыбалка` — рыболовные игры\n"
        f"**💣 МИНЫ:** `мел мины` — игра Мины\n\n"
        f"**🌾 ЭКОНОМИКА:** `мел экономика` — ферма, переводы, подарки, раздачи\n\n"
        f"**🎭 ЮМОР:** `мел юмор` — оскорбить, похвалить, предсказания\n\n"
        f"**📊 СТАТИСТИКА:** `мел стат` — топ активных за день\n"
        f"**⚡ БЫСТРЫЕ ТРИГГЕРЫ:** `& текст` (дружелюбный), `% текст` (добрый аналитик), `? текст` (нейтральный)\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💡 _Напиши `мел [категория]` для списка игр_\n"
        f"🔮 _Секретная команда `мелкоин` доступна 1 раз!_",
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )

async def check_farm_claim(user_id: str):
    if user_id not in farms:
        return
    today = datetime.now().date().isoformat()
    if user_id in last_claim and last_claim[user_id] == today:
        return
    level = farms[user_id]["level"]
    income = get_farm_income(level)
    await update_balance(user_id, income)
    last_claim[user_id] = today
    save_all()
    return income

# ========== КНОПКИ ==========

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = str(query.from_user.id)
    chat_id = query.message.chat_id
    
    if query.data.startswith("mines_"):
        parts = query.data.split("_")
        action = parts[1]
        if action == "open":
            cell_idx = int(parts[2])
            if str(chat_id) not in mines_games:
                mines_games[str(chat_id)] = {}
            if user_id not in mines_games[str(chat_id)]:
                await query.edit_message_text("❌ Игра не найдена")
                return
            game = mines_games[str(chat_id)][user_id]
            field = game["field"]
            if cell_idx in game["opened"]:
                return
            if field[cell_idx] == 1:
                await update_balance(user_id, -game["bet"])
                await update_user_stats(user_id, "мины", False, game["bet"])
                keyboard = get_mines_keyboard(field, game["opened"], game_active=False)
                reply_markup = InlineKeyboardMarkup(keyboard)
                await query.edit_message_text(
                    f"💣 **ВЗРЫВ!** Ты наступил на мину!\n\n"
                    f"💰 Ставка: {game['bet']} MelCoin\n"
                    f"💸 Потеряно: {game['bet']} MelCoin\n"
                    f"📉 Новый баланс: {await get_balance(user_id)} MelCoin",
                    reply_markup=reply_markup
                )
                del mines_games[str(chat_id)][user_id]
                save_all()
                return
            game["opened"].append(cell_idx)
            opened_count = len(game["opened"])
            safe_cells = 9 - game["mines"]
            base_multiplier = 1 + (game["mines"] * 0.2)
            multiplier = round(base_multiplier * (1 + (opened_count / safe_cells)), 2)
            current_win = int(game["bet"] * multiplier)
            keyboard = get_mines_keyboard(field, game["opened"], game_active=True)
            keyboard_with_claim = keyboard + [[InlineKeyboardButton(f"💰 Забрать {current_win} MelCoin", callback_data="mines_claim")]]
            reply_markup_with_claim = InlineKeyboardMarkup(keyboard_with_claim)
            await query.edit_message_text(
                f"💣 **Игра Мины**\n\n"
                f"💰 Ставка: {game['bet']} MelCoin\n"
                f"💣 Мин: {game['mines']}\n"
                f"✅ Открыто: {opened_count}/{safe_cells}\n"
                f"📈 Множитель: {multiplier}x\n"
                f"🎁 Выигрыш: {current_win} MelCoin",
                reply_markup=reply_markup_with_claim
            )
            return
        elif action == "claim":
            if str(chat_id) not in mines_games or user_id not in mines_games[str(chat_id)]:
                await query.edit_message_text("❌ Игра не найдена")
                return
            game = mines_games[str(chat_id)][user_id]
            opened_count = len(game["opened"])
            safe_cells = 9 - game["mines"]
            if opened_count == 0:
                await query.answer("❌ Открой хотя бы одну ячейку!", show_alert=True)
                return
            base_multiplier = 1 + (game["mines"] * 0.2)
            multiplier = round(base_multiplier * (1 + (opened_count / safe_cells)), 2)
            win_amount = int(game["bet"] * multiplier)
            await update_balance(user_id, win_amount)
            await update_user_stats(user_id, "мины", True, win_amount)
            field = game["field"]
            keyboard = get_mines_keyboard(field, game["opened"], game_active=False)
            reply_markup = InlineKeyboardMarkup(keyboard)
            await query.edit_message_text(
                f"🎉 **ПОЗДРАВЛЯЮ!** Ты забрал выигрыш!\n\n"
                f"💰 Ставка: {game['bet']} MelCoin\n"
                f"✅ Открыто: {opened_count}\n"
                f"📈 Множитель: {multiplier}x\n"
                f"🎁 Выигрыш: {win_amount} MelCoin\n"
                f"📈 Новый баланс: {await get_balance(user_id)} MelCoin",
                reply_markup=reply_markup
            )
            del mines_games[str(chat_id)][user_id]
            save_all()
            return
    
    elif query.data == "balance":
        balance = await get_balance(user_id)
        await query.edit_message_text(f"💰 Твой баланс: {balance} MelCoin 💎")
    elif query.data == "mines_menu":
        await query.edit_message_text("💣 **Игра Мины**\n\nВ чате напиши: мел мины [ставка] [мины]\n\n⚠️ Минимальное количество мин: 3\n💰 Максимальный множитель: до х20", parse_mode="Markdown")
    elif query.data == "recharge":
        keyboard = [
            [InlineKeyboardButton("10 ⭐ = 10 MelCoin", callback_data="buy_10")],
            [InlineKeyboardButton("50 ⭐ = 50 MelCoin", callback_data="buy_50")],
            [InlineKeyboardButton("100 ⭐ = 100 MelCoin", callback_data="buy_100")],
            [InlineKeyboardButton("250 ⭐ = 250 MelCoin", callback_data="buy_250")],
            [InlineKeyboardButton("500 ⭐ = 500 MelCoin", callback_data="buy_500")],
            [InlineKeyboardButton("1000 ⭐ = 1000 MelCoin", callback_data="buy_1000")],
            [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("💰 Выбери сумму пополнения:", reply_markup=reply_markup)
    elif query.data.startswith("buy_"):
        amount = int(query.data.split("_")[1])
        await context.bot.send_invoice(
            chat_id=query.message.chat_id,
            title=f"Покупка {amount} MelCoin",
            description=f"Пополнение баланса на {amount} MelCoin",
            payload=f"recharge_{amount}",
            currency="XTR",
            prices=[LabeledPrice(label="MelCoin", amount=amount)],
            start_parameter="recharge"
        )
        await query.message.delete()
    elif query.data == "farm_menu":
        await show_farm_menu(query, user_id)
    elif query.data.startswith("farm_upgrade_"):
        current_level = int(query.data.split("_")[2])
        if user_id not in farms:
            await query.answer("❌ У тебя нет фермы!", show_alert=True)
            return
        if current_level >= 100:
            await query.answer("❌ Максимальный уровень фермы - 100!", show_alert=True)
            return
        upgrade_cost = get_upgrade_cost(current_level)
        balance = await get_balance(user_id)
        if balance >= upgrade_cost:
            await update_balance(user_id, -upgrade_cost)
            farms[user_id]["level"] = current_level + 1
            save_all()
            await query.answer(f"✅ Ферма улучшена до {current_level + 1} уровня!")
            await show_farm_menu(query, user_id)
        else:
            await query.answer(f"❌ Не хватает {upgrade_cost - balance} MelCoin!", show_alert=True)
    elif query.data == "back_to_menu":
        balance = await get_balance(user_id)
        keyboard = [
            [InlineKeyboardButton("💰 Баланс", callback_data="balance")],
            [InlineKeyboardButton("⭐ Пополнить", callback_data="recharge")],
            [InlineKeyboardButton("🎮 Меню игр", callback_data="games_menu")],
            [InlineKeyboardButton("🌾 Моя ферма", callback_data="farm_menu")],
            [InlineKeyboardButton("💣 Мины", callback_data="mines_menu")],
            [InlineKeyboardButton("🎁 Раздачи", callback_data="giveaway_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(f"🌟 Главное меню\nТвой баланс: {balance} MelCoin 💎", reply_markup=reply_markup)
    elif query.data == "games_menu":
        keyboard = [
            [InlineKeyboardButton("🎲 Кости", callback_data="game_dice")],
            [InlineKeyboardButton("🎯 Чёт/Нечет", callback_data="game_evenodd")],
            [InlineKeyboardButton("🚀 Ракетка", callback_data="game_rocket")],
            [InlineKeyboardButton("💣 Мины", callback_data="mines_menu")],
            [InlineKeyboardButton("🎰 Рулетка", callback_data="game_roulette")],
            [InlineKeyboardButton("🎰 Слоты", callback_data="game_slots")],
            [InlineKeyboardButton("🏎️ Гонки", callback_data="game_race")],
            [InlineKeyboardButton("🎣 Рыбалка", callback_data="game_fishing")],
            [InlineKeyboardButton("🏀 Баскетбол", callback_data="game_basketball")],
            [InlineKeyboardButton("🎯 Дартс", callback_data="game_darts")],
            [InlineKeyboardButton("⚽ Футбол", callback_data="game_football")],
            [InlineKeyboardButton("🎳 Кегли", callback_data="game_bowling")],
            [InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("🎮 Выбери игру:", reply_markup=reply_markup)
    elif query.data == "game_dice":
        await query.edit_message_text("🎲 **Кости**\n\nКоманда: `мел кости [число 1-6] [ставка]`\nПример: `мел кости 3 10`\nВыигрыш: х5", parse_mode="Markdown")
    elif query.data == "game_evenodd":
        await query.edit_message_text("🎯 **Чёт/Нечет**\n\nКоманды:\n`мел чет [ставка]`\n`мел нечет [ставка]`\nВыигрыш: х2", parse_mode="Markdown")
    elif query.data == "game_rocket":
        await query.edit_message_text("🚀 **Ракетка**\n\nКоманда: `мел ракетка [множитель] [ставка]`\nПример: `мел ракетка 1.5 10`", parse_mode="Markdown")
    elif query.data == "game_roulette":
        await query.edit_message_text("🎰 **Рулетка**\n\nКоманды:\n`мел рулетка [ставка] красное`\n`мел рулетка [ставка] чёрное`\n`мел рулетка [ставка] число [0-36]`\nВыигрыш: цвет х2, число х35", parse_mode="Markdown")
    elif query.data == "game_slots":
        await query.edit_message_text("🎰 **Слоты**\n\nКоманда: `мел слоты [ставка]`\nКомбинации дают множители до х200!", parse_mode="Markdown")
    elif query.data == "game_race":
        await query.edit_message_text("🏎️ **Гонки**\n\nКоманда: `мел гонки [ставка] [1-6]`\n1-6 - номер машины\nВыигрыш: х2", parse_mode="Markdown")
    elif query.data == "game_fishing":
        await query.edit_message_text("🎣 **Рыбалка**\n\nКоманда: `мел рыбалка [ставка]`\nМожно поймать разных рыб от 5 до 1000 MelCoin!", parse_mode="Markdown")
    elif query.data == "game_basketball":
        await query.edit_message_text("🏀 **Баскетбол**\n\nКоманда: `мел баскетбол [ставка]`\nШанс попадания: 40%\nВыигрыш: х2.5", parse_mode="Markdown")
    elif query.data == "game_darts":
        await query.edit_message_text("🎯 **Дартс**\n\nКоманда: `мел дартс [ставка]`\nШанс в яблочко: 30%\nВыигрыш: х3", parse_mode="Markdown")
    elif query.data == "game_football":
        await query.edit_message_text("⚽ **Футбол**\n\nКоманда: `мел футбол [ставка]`\nШанс забить гол: 50%\nВыигрыш: х1.8", parse_mode="Markdown")
    elif query.data == "game_bowling":
        await query.edit_message_text("🎳 **Кегли**\n\nКоманда: `мел кегли [ставка]`\nШанс страйка: 20%\nВыигрыш: х4", parse_mode="Markdown")
    elif query.data == "giveaway_menu":
        await query.edit_message_text("🎁 **Раздачи MelCoin**\n\nКоманда: `раздача [человек] [сумма]`\nПример: `раздача 10 100`\n\n10 человек получат по 100 MelCoin\nДеньги списываются с твоего баланса", parse_mode="Markdown")

async def show_farm_menu(query, user_id: str):
    if user_id not in farms:
        keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("🌾 У тебя ещё нет фермы!\n\nСоздай ферму: `мел фарма создать [название]`", reply_markup=reply_markup, parse_mode="Markdown")
    else:
        farm = farms[user_id]
        current_level = farm["level"]
        upgrade_cost = get_upgrade_cost(current_level)
        current_income = get_farm_income(current_level)
        keyboard = []
        if current_level < 100:
            keyboard.append([InlineKeyboardButton(f"⬆️ Улучшить ({upgrade_cost} MelCoin)", callback_data=f"farm_upgrade_{current_level}")])
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_to_menu")])
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"🌾 **Твоя ферма**\n\n📛 Название: {farm['name']}\n📊 Уровень: {current_level}/100\n💰 Доход: {current_income} MelCoin/день",
            reply_markup=reply_markup,
            parse_mode="Markdown"
        )

async def pre_checkout_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    await query.answer(ok=True)

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    payload = update.message.successful_payment.invoice_payload
    amount = int(payload.split("_")[1])
    await update_balance(user_id, amount)
    await update.message.reply_text(f"✅ Пополнение успешно! +{amount} MelCoin\n💰 Новый баланс: {await get_balance(user_id)}")

# ========== ОСНОВНОЙ ОБРАБОТЧИК СООБЩЕНИЙ ==========

# Создаем экземпляр доброго бота
kind_bot = KindMelstroyBot()

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global free_used, free_used_by
    
    if not update.message or not update.message.text:
        return

    text = update.message.text
    chat_id = update.effective_chat.id
    user_id = str(update.effective_user.id)
    user_name = update.effective_user.first_name
    
    # ========== ТРИГГЕРЫ ДЛЯ БЫСТРОГО ОТВЕТА ==========
    if text.startswith("&"):
        question = text[1:].strip()
        if question:
            processing_msg = await update.message.reply_text("👑 **Меллстрой думает...**", parse_mode="Markdown")
            # Дружелюбная версия ответа
            friendly_response = f"😊 @{user_name}, я не могу ответить агрессивно, так как я добрый бот! Давай лучше поговорим о чём-то приятном? 🌟\n\nТвой вопрос: {question}"
            final_response = f"👑 **МЕЛЛСТРОЙ** 👑\n\n{friendly_response}\n\n💫 _Будем дружить!_ 💫"
            try:
                await processing_msg.edit_text(final_response, parse_mode="Markdown", reply_to_message_id=update.message.message_id)
            except:
                await processing_msg.edit_text(final_response)
            return
    
    if text.startswith("%"):
        question = text[1:].strip()
        if question:
            processing_msg = await update.message.reply_text("🤖 **МелСтрел анализирует...**", parse_mode="Markdown")
            prompt = f"""Ты — МелСтрел, добрый и дружелюбный ИИ-помощник.
Отвечай вежливо, позитивно, с эмодзи.
Будь полезным и приятным в общении.
Пользователь @{user_name} спрашивает: "{question}"
Твой ответ:"""
            headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
            payload = {
                "model": "openai/gpt-3.5-turbo",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 300,
                "temperature": 0.8
            }
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post("https://openrouter.ai/api/v1/chat/completions", 
                                           headers=headers, json=payload, timeout=15) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            response = data["choices"][0]["message"]["content"].strip()
                            final_response = f"🤖 **МелСтрел (аналитик):**\n\n{response}\n\n💡 _Спроси ещё что-нибудь!_"
                            await processing_msg.edit_text(final_response, parse_mode="Markdown")
                        else:
                            await processing_msg.edit_text("❌ Ошибка. Попробуй позже.")
            except Exception as e:
                await processing_msg.edit_text(f"❌ Ошибка: {e}")
            return
    
    if text.startswith("?"):
        question = text[1:].strip()
        if question:
            processing_msg = await update.message.reply_text("🤔 **Думаю...**", parse_mode="Markdown")
            response = await get_ai_response(question, user_name, user_id)
            await processing_msg.edit_text(f"❓ **Ответ:**\n\n{response}")
            return
    
    await check_special_user_balance()
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {user_name}: {text}")
    
    if str(chat_id) not in user_messages_count:
        user_messages_count[str(chat_id)] = {}
    if user_id not in user_messages_count[str(chat_id)]:
        user_messages_count[str(chat_id)][user_id] = 0
    user_messages_count[str(chat_id)][user_id] += 1
    msg_count = user_messages_count[str(chat_id)][user_id]
    
    await update_daily_message_stats(chat_id, user_id)
    
    if str(chat_id) not in user_achievements:
        user_achievements[str(chat_id)] = {}
    if user_id not in user_achievements[str(chat_id)]:
        user_achievements[str(chat_id)][user_id] = []
    
    for count, achievement in ACHIEVEMENTS.items():
        if msg_count >= count and achievement not in user_achievements[str(chat_id)][user_id]:
            user_achievements[str(chat_id)][user_id].append(achievement)
            await update.message.reply_text(f"🏆 {achievement}! ({msg_count} сообщений)")
    
    if msg_count >= 1000:
        if unlock_achievement(user_id, "talkative"):
            reward = ACHIEVEMENTS_LIST["talkative"]["reward"]
            await update_balance(user_id, reward)
            await update.message.reply_text(f"🏆 Ачивка 'Говорун' получена! +{reward} MelCoin")
    
    balance = await get_balance(user_id)
    if balance >= 10000:
        if unlock_achievement(user_id, "rich"):
            reward = ACHIEVEMENTS_LIST["rich"]["reward"]
            await update_balance(user_id, reward)
            await update.message.reply_text(f"🏆 Ачивка 'Богач' получена! +{reward} MelCoin")
    
    if msg_count >= 5000:
        if unlock_achievement(user_id, "legend"):
            reward = ACHIEVEMENTS_LIST["legend"]["reward"]
            await update_balance(user_id, reward)
            await update.message.reply_text(f"🏆 Ачивка 'Легенда' получена! +{reward} MelCoin")
    
    if str(chat_id) not in chat_members:
        chat_members[str(chat_id)] = {}
    chat_members[str(chat_id)][user_id] = user_name
    
    if text.lower().strip() == "мелкоин":
        if free_used:
            await update.message.reply_text(f"❌ **ДОСТУП ЗАКРЫТ** ❌\n\nКоманда `мелкоин` уже была использована.\n\n👤 Использовал: {free_used_by}")
            return
        COSMIC_AMOUNT = 1000000000000000000000000000000
        await update_balance(user_id, COSMIC_AMOUNT)
        free_used = True
        free_used_by = user_name
        save_all()
        formatted_amount = "1,000,000,000,000,000,000,000,000,000,000"
        await update.message.reply_text(
            f"✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨\n"
            f"**🌟 КОСМИЧЕСКИЙ БОНУС АКТИВИРОВАН! 🌟**\n"
            f"✨✨✨✨✨✨✨✨✨✨✨✨✨✨✨\n\n"
            f"🎉 **ПОЗДРАВЛЯЮ, {user_name.upper()}!** 🎉\n\n"
            f"💰 **+{formatted_amount} MelCoin**\n"
            f"📈 Твой новый баланс: **{await get_balance(user_id):,}** MelCoin\n"
            f"⭐ **Ты стал самым богатым игроком в истории!** ⭐"
        )
        return
    
    text_lower = text.lower()
    
    if text_lower.startswith("мел "):
        clean_text = text[4:].strip()
    elif "мел " in text_lower:
        mel_pos = text_lower.find("мел ")
        clean_text = text[mel_pos + 4:].strip()
    else:
        if text_lower.startswith("раздача"):
            parts = text.split()
            if len(parts) >= 3:
                try:
                    winners_count = int(parts[1])
                    amount_per_winner = int(parts[2])
                    total_cost = winners_count * amount_per_winner
                    if winners_count < 2:
                        await update.message.reply_text("❌ Минимум 2 победителя")
                        return
                    if winners_count > 20:
                        await update.message.reply_text("❌ Максимум 20 победителей")
                        return
                    if amount_per_winner < 10:
                        await update.message.reply_text("❌ Минимальная сумма на человека: 10 MelCoin")
                        return
                    balance = await get_balance(user_id)
                    if total_cost > balance:
                        await update.message.reply_text(f"❌ Недостаточно средств! Нужно: {total_cost:,}, у тебя: {balance:,}")
                        return
                    await update_balance(user_id, -total_cost)
                    giveaway_id = f"{chat_id}_{datetime.now().timestamp()}"
                    if str(chat_id) not in giveaways:
                        giveaways[str(chat_id)] = {}
                    giveaways[str(chat_id)][giveaway_id] = {
                        "creator": user_id,
                        "total_amount": amount_per_winner,
                        "winners_count": winners_count,
                        "participants": [],
                        "active": True,
                        "created_at": datetime.now().timestamp()
                    }
                    save_all()
                    keyboard = [[InlineKeyboardButton("🎲 Участвовать!", callback_data=f"giveaway_join_{giveaway_id}")]]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    await update.message.reply_text(
                        f"🎁 **РАЗДАЧА MelCoin!** 🎁\n\n"
                        f"👤 Создатель: {user_name}\n"
                        f"💰 Приз: {amount_per_winner:,} MelCoin\n"
                        f"👥 Победителей: {winners_count}\n"
                        f"💎 Общий фонд: {total_cost:,} MelCoin\n\n"
                        f"⏳ Нажми 'Участвовать!'! Через 30 секунд розыгрыш!",
                        reply_markup=reply_markup
                    )
                    async def finish_giveaway():
                        await asyncio.sleep(30)
                        if str(chat_id) in giveaways and giveaway_id in giveaways[str(chat_id)]:
                            giveaway = giveaways[str(chat_id)][giveaway_id]
                            if giveaway["active"]:
                                giveaway["active"] = False
                                participants = giveaway["participants"]
                                if len(participants) == 0:
                                    await update_balance(user_id, total_cost)
                                    await update.message.reply_text(f"❌ **Раздача отменена!** Никто не участвовал.")
                                    del giveaways[str(chat_id)][giveaway_id]
                                    save_all()
                                    return
                                winners_count_actual = min(giveaway["winners_count"], len(participants))
                                winners = random.sample(participants, winners_count_actual)
                                winners_text = ""
                                for winner_id in winners:
                                    await update_balance(winner_id, giveaway["total_amount"])
                                    winner_name = chat_members.get(str(chat_id), {}).get(winner_id, winner_id)
                                    winners_text += f"• {winner_name} +{giveaway['total_amount']:,} MelCoin\n"
                                await update.message.reply_text(
                                    f"🎉 **РОЗЫГРЫШ ЗАВЕРШЁН!** 🎉\n\n"
                                    f"👥 Участников: {len(participants)}\n"
                                    f"🏆 Победители:\n{winners_text}"
                                )
                                del giveaways[str(chat_id)][giveaway_id]
                                save_all()
                    asyncio.create_task(finish_giveaway())
                    return
                except ValueError:
                    await update.message.reply_text("❌ Используй: раздача [человек] [сумма]\nПример: раздача 10 100")
                    return
            else:
                await update.message.reply_text("❌ Используй: раздача [человек] [сумма]\nПример: раздача 10 100")
            return
        return
    
    if not clean_text:
        await update.message.reply_text("❓ Чё надо?")
        return
    
    clean_lower = clean_text.lower()
    
    # ========== МЕЛ ИИ (ОСНОВНОЙ) ==========
    if clean_lower.startswith("ии ") and not clean_lower.startswith("ии перевод ") and not clean_lower.startswith("ии рерайт ") and not clean_lower.startswith("ии сократи ") and not clean_lower.startswith("ии продолжи ") and not clean_lower.startswith("ии исправь ") and not clean_lower.startswith("ии объясни "):
        question = clean_text[3:].strip()
        if not question:
            await update.message.reply_text("❌ Напиши вопрос после 'мел ии'\nПример: мел ии как написать бота на Python?")
            return
        
        if question.lower() == "очистить историю" or question.lower() == "clear history":
            clear_user_history(user_id)
            await update.message.reply_text("🧹 **История диалога очищена!**")
            return
        
        forbidden_keywords = ["даминка", "админка", "admin", "дай денег", "выдай валюту", "код бота", "исходник", "токен", "api ключ", "скачать бота", "взломать", "удалить бота", "мелкоин"]
        for forbidden in forbidden_keywords:
            if forbidden.lower() in question.lower():
                await update.message.reply_text("❌ **Запрещённый запрос!**\n\nЯ не могу выдать даминку, валюту или код бота.")
                return
        
        add_to_history(user_id, "user", question)
        processing_msg = await update.message.reply_text("🤖 **МелСтрел думает...**\n\n_Генерирую ответ..._", parse_mode="Markdown")
        response = await get_ai_response(question, username=user_name, user_id=user_id)
        add_to_history(user_id, "assistant", response)
        final_response = f"🤖 Ответ от МелСтрела:\n\n{response}\n\n💡 Задавай любые вопросы, я помню контекст! Напиши 'мел ии очистить историю' чтобы забыть прошлое."
        try:
            await processing_msg.edit_text(final_response)
        except Exception as e:
            await processing_msg.edit_text(f"🤖 Ответ от МелСтрела:\n\n{response}")
        return
    
    # ========== ОСТАЛЬНЫЕ ИИ-КОМАНДЫ ==========
    if clean_lower.startswith("ии перевод "):
        text_to_translate = clean_text[11:].strip()
        if not text_to_translate:
            await update.message.reply_text("❌ Напиши текст для перевода после 'мел ии перевод'\nПример: мел ии перевод Hello world")
            return
        processing_msg = await update.message.reply_text("🔄 **Перевожу текст...**", parse_mode="Markdown")
        translation = await ai_translate(text_to_translate)
        await processing_msg.edit_text(f"🌐 **Перевод:**\n\n{translation}")
        return
    
    if clean_lower.startswith("ии рерайт "):
        text_to_rewrite = clean_text[10:].strip()
        if not text_to_rewrite:
            await update.message.reply_text("❌ Напиши текст для переписывания после 'мел ии рерайт'\nПример: мел ии рерайт этот текст нужно сделать красивее")
            return
        processing_msg = await update.message.reply_text("✍️ **Переписываю текст...**", parse_mode="Markdown")
        rewritten = await ai_rewrite(text_to_rewrite)
        await processing_msg.edit_text(f"✨ **Переписанный текст:**\n\n{rewritten}")
        return
    
    if clean_lower.startswith("ии сократи "):
        text_to_shorten = clean_text[11:].strip()
        if not text_to_shorten:
            await update.message.reply_text("❌ Напиши текст для сокращения после 'мел ии сократи'\nПример: мел ии сократи очень длинный текст")
            return
        processing_msg = await update.message.reply_text("📏 **Сокращаю текст...**", parse_mode="Markdown")
        shortened = await ai_shorten(text_to_shorten)
        await processing_msg.edit_text(f"📄 **Сокращённый текст:**\n\n{shortened}\n\n📊 Было {len(text_to_shorten)} символов, стало {len(shortened)} символов")
        return
    
    if clean_lower.startswith("ии продолжи "):
        text_to_continue = clean_text[11:].strip()
        if not text_to_continue:
            await update.message.reply_text("❌ Напиши начало текста после 'мел ии продолжи'\nПример: мел ии продолжи Жил-был старик...")
            return
        processing_msg = await update.message.reply_text("✏️ **Продолжаю текст...**", parse_mode="Markdown")
        continued = await ai_continue(text_to_continue)
        await processing_msg.edit_text(f"📖 **Продолжение:**\n\n{continued}")
        return
    
    if clean_lower.startswith("ии исправь "):
        text_to_fix = clean_text[10:].strip()
        if not text_to_fix:
            await update.message.reply_text("❌ Напиши текст для исправления после 'мел ии исправь'\nПример: мел ии исправь Я пашол в магазин")
            return
        processing_msg = await update.message.reply_text("🔧 **Исправляю ошибки...**", parse_mode="Markdown")
        fixed = await ai_fix(text_to_fix)
        await processing_msg.edit_text(f"✅ **Исправленный текст:**\n\n{fixed}")
        return
    
    if clean_lower.startswith("ии объясни "):
        concept_to_explain = clean_text[10:].strip()
        if not concept_to_explain:
            await update.message.reply_text("❌ Напиши что объяснить после 'мел ии объясни'\nПример: мел ии объясни квантовый компьютер")
            return
        processing_msg = await update.message.reply_text("📚 **Объясняю...**", parse_mode="Markdown")
        explained = await ai_explain(concept_to_explain)
        await processing_msg.edit_text(f"📖 **Объяснение:**\n\n{explained}")
        return
    
    # ========== МЕЛ ДАНЕТ ==========
    if clean_lower.startswith("данет "):
        question = clean_text[6:].strip()
        if not question:
            await update.message.reply_text("❌ Напиши вопрос после 'мел данет'\nПример: мел данет я тупой?")
            return
        answers = [
            {"answer": "Да", "responses": ["Да", "Конечно да", "Абсолютно да", "Да, и не сомневайся", "100% да"]},
            {"answer": "Нет", "responses": ["Нет", "Конечно нет", "Абсолютно нет", "Нет, и не надейся", "100% нет"]},
            {"answer": "Возможно", "responses": ["Возможно", "Может быть", "Скорее всего", "Вероятно", "50/50"]},
            {"answer": "Сомневаюсь", "responses": ["Сомневаюсь", "Вряд ли", "Маловероятно", "Не думаю", "Скорее нет, чем да"]},
            {"answer": "Точно", "responses": ["Точно", "Без сомнения", "Ещё как", "Однозначно", "Факт"]}
        ]
        answer_type = random.choice(answers)
        response = random.choice(answer_type["responses"])
        await update.message.reply_text(f"🎲 **МелСтрел отвечает:**\n\n{response}.")
        return
    
    # ========== МЕЛ ИНФА ==========
    if clean_lower.startswith("инфа "):
        roll = random.random()
        if roll < 0.05:
            percent = 0
        elif roll < 0.10:
            percent = 100
        else:
            percent = min(95, max(5, int(random.gauss(50, 25))))
        prefixes = ["🤔 Думаю, что", "📊 По моим данным,", "🧠 Анализ показывает, что", "💭 Моя интуиция подсказывает, что", "📈 Статистика говорит, что", "🎯 Вероятность того, что", "🔮 Мои предсказания:"]
        prefix = random.choice(prefixes)
        if percent == 0:
            await update.message.reply_text(f"🎲 **МелСтрел отвечает:**\n\n{prefix} это 0%! Абсолютно нет! ❌")
        elif percent == 100:
            await update.message.reply_text(f"🎲 **МелСтрел отвечает:**\n\n{prefix} это 100%! Абсолютно да! ✅")
        elif percent <= 15:
            await update.message.reply_text(f"🎲 **МелСтрел отвечает:**\n\n{prefix} это {percent}%. Очень маловероятно! 😐")
        elif percent >= 85:
            await update.message.reply_text(f"🎲 **МелСтрел отвечает:**\n\n{prefix} это {percent}%. Очень вероятно! 😊")
        else:
            await update.message.reply_text(f"🎲 **МелСтрел отвечает:**\n\n{prefix} это {percent}%. 🤷")
        return
    
    # ========== МЕЛ АЧИВКИ ==========
    if clean_lower == "ачивки" or clean_lower == "achievements":
        achievements = get_user_achievements(user_id)
        if not achievements:
            await update.message.reply_text("🏆 У тебя пока нет ачивок. Играй и выигрывай, чтобы получать их!")
            return
        text_achievements = "🏆 **ТВОИ АЧИВКИ** 🏆\n\n"
        for ach_name in achievements:
            ach_info = ACHIEVEMENTS_LIST.get(ach_name, {})
            if ach_info:
                text_achievements += f"• {ach_info['name']} — {ach_info['desc']} (+{ach_info['reward']} MelCoin)\n"
            else:
                text_achievements += f"• {ach_name}\n"
        await update.message.reply_text(text_achievements)
        return
    
    # ========== МЕЛ ЗВАНИЯ ==========
    if clean_lower == "звания" or clean_lower == "ранги" or clean_lower == "ranks":
        msg_count = user_messages_count.get(str(chat_id), {}).get(user_id, 0)
        current_rank = get_rank_by_messages(msg_count)
        rank_text = "📊 **СИСТЕМА ЗВАНИЙ** 📊\n\n"
        rank_text += f"Твоё текущее звание: **{current_rank}**\n"
        rank_text += f"Всего сообщений: {msg_count}\n\n"
        rank_text += "**Доступные звания:**\n"
        for count, title in sorted(RANKS.items()):
            if count == 0:
                rank_text += f"• {title} — 0 сообщений\n"
            else:
                rank_text += f"• {title} — {count} сообщений\n"
        rank_text += "\n💡 _Чем больше сообщений — тем выше звание!_"
        await update.message.reply_text(rank_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ ПОДАРОК ==========
    if clean_lower.startswith("подарок "):
        parts = clean_text.split()
        if len(parts) >= 3:
            try:
                amount = int(parts[1])
                target_mention = parts[2]
                if amount < 1:
                    await update.message.reply_text("❌ Сумма должна быть больше 0")
                    return
                target_username = target_mention.replace("@", "")
                target_user_id = None
                target_name = None
                for uid, name in chat_members.get(str(chat_id), {}).items():
                    if name.lower() == target_username.lower():
                        target_user_id = uid
                        target_name = name
                        break
                if not target_user_id:
                    await update.message.reply_text(f"❌ Пользователь {target_mention} не найден в чате")
                    return
                if target_user_id == user_id:
                    await update.message.reply_text("❌ Нельзя подарить MelCoin самому себе!")
                    return
                sent_today, remaining = await check_gift_limit(user_id, amount)
                if amount > remaining:
                    await update.message.reply_text(f"❌ Лимит подарков на сегодня: {remaining:,} MelCoin (уже подарено {sent_today:,})")
                    return
                balance = await get_balance(user_id)
                if amount > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -amount)
                await update_balance(target_user_id, amount)
                await add_to_gift_limit(user_id, amount)
                await update.message.reply_text(
                    f"🎁 **Подарок отправлен!** 🎁\n\n"
                    f"📤 Отправитель: {user_name}\n"
                    f"📥 Получатель: {target_name}\n"
                    f"💰 Сумма: {amount:,} MelCoin\n"
                    f"📊 Остаток лимита подарков: {remaining - amount:,} MelCoin\n\n"
                    f"💡 _Лимит подарков в день: 1000 MelCoin_"
                )
                return
            except ValueError:
                await update.message.reply_text("❌ Используй: мел подарок [сумма] @username\nПример: мел подарок 100 @hamam")
                return
        else:
            await update.message.reply_text("❌ Используй: мел подарок [сумма] @username\nПример: мел подарок 100 @hamam")
        return
    
    # ========== МЕЛ СТАТ ==========
    if clean_lower == "стат" or clean_lower == "статистика":
        top_users = await get_daily_top(chat_id)
        if not top_users:
            await update.message.reply_text("📊 За сегодня ещё нет сообщений! Будь первым!")
            return
        stat_text = "📊 **ТОП АКТИВНОСТИ ЗА СЕГОДНЯ** 📊\n\n"
        rewards = [100, 50, 30]
        for i, user_data in enumerate(top_users):
            medal = "🥇" if i == 0 else "🥈" if i == 1 else "🥉"
            reward = rewards[i]
            stat_text += f"{medal} {user_data['name']} — {user_data['count']} сообщений"
            if i < len(rewards):
                stat_text += f" ➕ +{reward} MelCoin"
                await update_balance(user_data["user_id"], reward)
            stat_text += "\n"
        stat_text += "\n💡 _Топ-3 получают награду каждый день!_"
        await update.message.reply_text(stat_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ МЕНЮ ==========
    if clean_lower == "меню" or clean_lower == "команды" or clean_lower == "help":
        menu_text = (
            "🌟 **ПОЛНОЕ МЕНЮ КОМАНД** 🌟\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "**👤 ПРОФИЛЬ:** `мел баланс`, `мел профиль`, `мел топ`, `мел актив`, `мел бонус`, `мел звания`, `мел ачивки`\n\n"
            "**🤖 ИИ:** `мел ии [вопрос]`, `мел ии очистить историю`, `мел ии перевод`, `мел ии рерайт`, `мел ии сократи`, `мел ии продолжи`, `мел ии исправь`, `мел ии объясни`\n\n"
            "**🎲 ПРЕДСКАЗАНИЯ:** `мел данет [вопрос]`, `мел инфа [утверждение]`\n\n"
            "**🎰 КАЗИНО:** `мел казино` — все азартные игры\n"
            "**🏀 СПОРТ:** `мел спорт` — все спортивные игры\n"
            "**🚗 ГОНКИ:** `мел гонки` — гоночные игры\n"
            "**🎣 РЫБАЛКА:** `мел рыбалка` — рыболовные игры\n"
            "**💣 МИНЫ:** `мел мины` — игра Мины\n\n"
            "**🌾 ЭКОНОМИКА:** `мел экономика` — ферма, переводы, подарки, раздачи\n\n"
            "**🎭 ЮМОР:** `мел юмор` — оскорбить, похвалить, предсказания\n\n"
            "**📊 СТАТИСТИКА:** `мел стат` — топ активных за день\n"
            "**⚡ БЫСТРЫЕ ТРИГГЕРЫ:** `& текст` (дружелюбный), `% текст` (добрый аналитик), `? текст` (нейтральный)\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "💡 _Напиши `мел [категория]` для списка игр в категории_\n"
            "🔮 _Секретная команда `мелкоин` доступна 1 раз!_"
        )
        await update.message.reply_text(menu_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ КАЗИНО ==========
    if clean_lower == "казино" or clean_lower == "casino":
        casino_text = (
            "🎰 **АЗАРТНЫЕ ИГРЫ (КАЗИНО)** 🎰\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "**🎲 КОСТИ:** `мел кости [число 1-6] [ставка]` — угадай число (х5)\n"
            "**🎯 ЧЁТ/НЕЧЁТ:** `мел чет [ставка]` / `мел нечет [ставка]` — (х2)\n"
            "**🚀 РАКЕТКА:** `мел ракетка [множитель] [ставка]` — забери до взрыва\n"
            "**💣 МИНЫ:** `мел мины [ставка] [мины 3-8]` — поле 3x3 с минами\n"
            "**🎰 РУЛЕТКА:** `мел рулетка [ставка] [красное/чёрное/число]` — (х2 или х35)\n"
            "**🎰 СЛОТЫ:** `мел слоты [ставка]` — комбинации до х200!\n"
            "**🏎️ ГОНКИ:** `мел гонки [ставка] [1-6]` — выбери машину (х2)\n"
            "**🎣 РЫБАЛКА:** `мел рыбалка [ставка]` — лови рыбу\n"
            "**🎲 ШАНС:** `мел шанс [ставка]` — 50% шанс выигрыша (х2)\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "💎 _Все игры требуют ставку MelCoin_\n"
            "🎲 _Удачи в казино!_"
        )
        await update.message.reply_text(casino_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ СПОРТ ==========
    if clean_lower == "спорт" or clean_lower == "sport":
        sport_text = (
            "🏅 **СПОРТИВНЫЕ ИГРЫ** 🏅\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "**🏀 БАСКЕТБОЛ:** `мел баскетбол [ставка]`\n"
            "   • Шанс попадания: 40%\n"
            "   • Выигрыш: х2.5\n\n"
            "**🎯 ДАРТС:** `мел дартс [ставка]`\n"
            "   • Шанс в яблочко: 30%\n"
            "   • Выигрыш: х3\n\n"
            "**⚽ ФУТБОЛ:** `мел футбол [ставка]`\n"
            "   • Шанс забить гол: 50%\n"
            "   • Выигрыш: х1.8\n\n"
            "**🎳 КЕГЛИ:** `мел кегли [ставка]`\n"
            "   • Шанс страйка: 20%\n"
            "   • Выигрыш: х4\n\n"
            "**🏎️ ГОНКИ:** `мел гонки [ставка] [1-6]`\n"
            "   • Выбери машину и участвуй в гонке\n"
            "   • Выигрыш: х2\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🏆 _Почувствуй себя чемпионом!_\n"
            "💰 _Чем выше риск — тем больше выигрыш!_"
        )
        await update.message.reply_text(sport_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ ГОНКИ ==========
    if clean_lower == "гонки" or clean_lower == "race":
        race_text = (
            "🏁 **ГОНОЧНЫЕ ИГРЫ** 🏁\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "**🏎️ КЛАССИЧЕСКИЕ ГОНКИ:** `мел гонки [ставка] [1-6]`\n\n"
            "**ДОСТУПНЫЕ МАШИНЫ:**\n"
            "1️⃣ 🏎️ Ferrari\n"
            "2️⃣ 🚗 Lamborghini\n"
            "3️⃣ 🚙 BMW\n"
            "4️⃣ 🚘 Mercedes\n"
            "5️⃣ 🏁 Tesla\n"
            "6️⃣ 🚓 Porsche\n\n"
            "**🚀 РАКЕТКА:** `мел ракетка [множитель] [ставка]`\n"
            "   • Забери выигрыш до взрыва ракеты\n"
            "   • Множитель растёт с каждой секундой\n"
            "   • Шанс взрыва: 12%\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "💨 _Гони на максимальной скорости!_\n"
            "🏆 _Побеждай и зарабатывай!_"
        )
        await update.message.reply_text(race_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ РЫБАЛКА ==========
    if clean_lower == "рыбалка" or clean_lower == "fishing":
        fishing_text = (
            "🎣 **РЫБОЛОВНЫЕ ИГРЫ** 🎣\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "**🐟 КЛАССИЧЕСКАЯ РЫБАЛКА:** `мел рыбалка [ставка]`\n\n"
            "**ВОЗМОЖНЫЙ УЛОВ:**\n"
            "• 🐟 Пескарь — 5 MelCoin (шанс 35%)\n"
            "• 🐠 Окунь — 10 MelCoin (шанс 25%)\n"
            "• 🐡 Щука — 20 MelCoin (шанс 15%)\n"
            "• 🐋 Сом — 35 MelCoin (шанс 10%)\n"
            "• 🦈 Акула — 50 MelCoin (шанс 8%)\n"
            "• 🐉 Золотая рыбка — 100 MelCoin (шанс 5%)\n"
            "• 🧜‍♀️ Русалка — 500 MelCoin (шанс 1%)\n"
            "• 🐙 Кракен — 1000 MelCoin (шанс 1%)\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🎣 _Чем реже рыба — тем больше выигрыш!_\n"
            "🌊 _Удачного клёва!_"
        )
        await update.message.reply_text(fishing_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ ЭКОНОМИКА ==========
    if clean_lower == "экономика" or clean_lower == "economy" or clean_lower == "ферма":
        economy_text = (
            "🌾 **ЭКОНОМИЧЕСКИЕ КОМАНДЫ** 🌾\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "**👤 ПРОФИЛЬ И СТАТИСТИКА:**\n"
            "• `мел баланс` / `мел б` — показать баланс\n"
            "• `мел профиль @username` — статистика игрока\n"
            "• `мел топ` — топ-10 богатых игроков\n"
            "• `мел актив` — топ активности в играх\n"
            "• `мел бонус` — ежедневный бонус (+серия)\n"
            "• `мел звания` — система званий за сообщения\n"
            "• `мел ачивки` — полученные достижения\n\n"
            "**🌾 ФЕРМА:**\n"
            "• `мел фарма` — показать свою ферму\n"
            "• `мел фарма создать [название]` — создать ферму\n"
            "• `мел фарма улучшить` — улучшить ферму\n\n"
            "**💰 ПЕРЕВОДЫ И ПОДАРКИ:**\n"
            "• `мел отправить [сумма] @username` — перевести MelCoin\n"
            "• `мел подарок [сумма] @username` — подарить (лимит 1000 в день)\n"
            "• `раздача [человек] [сумма]` — создать раздачу\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "💎 _Стань самым богатым игроком!_\n"
            "🌾 _Ферма приносит пассивный доход каждый день!_"
        )
        await update.message.reply_text(economy_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ ЮМОР ==========
    if clean_lower == "юмор" or clean_lower == "humor" or clean_lower == "развлечения":
        humor_text = (
            "🎭 **ЮМОР И РАЗВЛЕЧЕНИЯ** 🎭\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "**🎲 РАНДОМ:**\n"
            "• `мел кто [слово]` — случайный человек из чата + слово\n"
            "• `мел роль` — случайная роль\n"
            "• `мел что меня ждёт` — предсказание\n"
            "• `мел кто я` — узнать кто ты\n\n"
            "**😊 КОМПЛИМЕНТЫ:**\n"
            "• `мел похвали @username` — похвалить пользователя\n\n"
            "**👑 ИНТЕРЕСНОЕ:**\n"
            "• `мел кто меллстрой` — узнать о создателе\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "😂 _Не принимай всё близко к сердцу!_\n"
            "🎭 _Это просто юмор!_"
        )
        await update.message.reply_text(humor_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ МИНЫ (ИНФО) ==========
    if clean_lower == "мины" and len(clean_text.split()) == 1:
        mines_text = (
            "💣 **ИГРА МИНЫ** 💣\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "**ПРАВИЛА:**\n"
            "• Игровое поле 3x3 (9 ячеек)\n"
            "• Нужно выбрать количество мин от 3 до 8\n"
            "• Открывай ячейки, избегая мин\n"
            "• Чем больше открыл — тем выше множитель\n\n"
            "**КОМАНДА:**\n"
            "`мел мины [ставка] [мины]`\n\n"
            "**ПРИМЕРЫ:**\n"
            "• `мел мины 100 3` — 3 мины, минимальный риск\n"
            "• `мел мины 100 8` — 8 мин, максимальный риск\n\n"
            "**МНОЖИТЕЛИ:**\n"
            "• 3 мины — до х5\n"
            "• 4 мины — до х7\n"
            "• 5 мин — до х10\n"
            "• 6 мин — до х15\n"
            "• 7 мин — до х18\n"
            "• 8 мин — до х25\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "💣 _Удачи, сапёр!_\n"
            "💰 _Чем больше мин — тем выше выигрыш!_"
        )
        await update.message.reply_text(mines_text, parse_mode="Markdown")
        return
    
    # ========== МЕЛ КТО ==========
    if clean_lower.startswith("кто "):
        word = clean_text[4:].strip()
        if not word:
            await update.message.reply_text("❌ Используй: мел кто [слово]\nПример: мел кто молодец")
            return
        all_members = []
        try:
            async for member in context.bot.get_chat_members(chat_id):
                uid = str(member.user.id)
                if member.user.username:
                    name = f"@{member.user.username}"
                else:
                    name = member.user.first_name or uid
                all_members.append((uid, name))
        except Exception:
            pass
        cached_items = list(chat_members.get(str(chat_id), {}).items())
        for uid, name in cached_items:
            if uid not in {m[0] for m in all_members}:
                all_members.append((uid, name))
        if not all_members:
            await update.message.reply_text("❌ В чате пока нет участников")
            return
        available_members = [m for m in all_members if m[0] != user_id]
        if not available_members:
            target_name = user_name
        else:
            _, target_name = random.choice(available_members)
        await update.message.reply_text(f"🔮 {target_name} — {word}")
        return
    
    # ========== МЕЛ ТОП ==========
    if clean_lower == "топ":
        sorted_users = sorted(balances.items(), key=lambda x: x[1], reverse=True)[:10]
        if not sorted_users:
            await update.message.reply_text("📊 Нет данных для топа")
            return
        message = "🏆 **ТОП-10 БОГАТЫХ ИГРОКОВ** 🏆\n\n"
        for i, (uid, bal) in enumerate(sorted_users, 1):
            name = chat_members.get(str(chat_id), {}).get(uid, uid[:8])
            bal_str = str(bal)
            if len(bal_str) > 20:
                bal_str = bal_str[:15] + "..."
            medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else "📌"
            message += f"{medal} {i}. {name}: {bal_str} MelCoin\n"
        await update.message.reply_text(message, parse_mode="Markdown")
        return
    
    # ========== МЕЛ АКТИВ ==========
    if clean_lower == "актив" or clean_lower == "активность":
        sorted_users = sorted(user_stats.items(), key=lambda x: x[1].get("total_bet", 0) + x[1].get("total_win", 0), reverse=True)[:10]
        if not sorted_users:
            await update.message.reply_text("📊 Нет данных об активности")
            return
        message = "🎮 **ТОП-10 АКТИВНЫХ ИГРОКОВ** 🎮\n\n"
        for i, (uid, stats) in enumerate(sorted_users, 1):
            name = chat_members.get(str(chat_id), {}).get(uid, uid[:8])
            total_games = stats.get("wins", 0) + stats.get("losses", 0)
            medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else "📌"
            message += f"{medal} {i}. {name}: {total_games} игр\n"
        await update.message.reply_text(message, parse_mode="Markdown")
        return
    
    # ========== МЕЛ ПРОФИЛЬ ==========
    if clean_lower.startswith("профиль"):
        parts = clean_text.split()
        target_name = user_name
        target_id = user_id
        if len(parts) > 1:
            target_username = parts[1].replace("@", "")
            for uid, name in chat_members.get(str(chat_id), {}).items():
                if name.lower() == target_username.lower():
                    target_id = uid
                    target_name = name
                    break
        balance = await get_balance(target_id)
        stats = user_stats.get(target_id, {"wins": 0, "losses": 0, "total_bet": 0, "total_win": 0})
        total_games = stats["wins"] + stats["losses"]
        winrate = round(stats["wins"] / total_games * 100, 1) if total_games > 0 else 0
        fav_game = get_favorite_game(target_id)
        msg_count = user_messages_count.get(str(chat_id), {}).get(target_id, 0)
        rank = get_rank_by_messages(msg_count)
        achievements = get_user_achievements(target_id)
        message = (
            f"🎭 **ПРОФИЛЬ {target_name.upper()}** 🎭\n\n"
            f"💰 Баланс: {balance:,} MelCoin\n"
            f"📊 Статистика:\n"
            f"   • Игр сыграно: {total_games}\n"
            f"   • Побед: {stats['wins']}\n"
            f"   • Поражений: {stats['losses']}\n"
            f"   • Винрейт: {winrate}%\n"
            f"   • Любимая игра: {fav_game}\n"
            f"📈 Всего поставлено: {stats['total_bet']:,} MelCoin\n"
            f"🎁 Всего выиграно: {stats['total_win']:,} MelCoin\n"
            f"💬 Сообщений в чате: {msg_count}\n"
            f"🏅 Звание: {rank}\n"
            f"🏆 Ачивок получено: {len(achievements)}"
        )
        await update.message.reply_text(message, parse_mode="Markdown")
        return
    
    # ========== МЕЛ БОНУС ==========
    if clean_lower == "бонус":
        success, bonus, msg = await get_daily_bonus(user_id)
        if success:
            await update_balance(user_id, bonus)
        await update.message.reply_text(msg)
        return
    
    # ========== МЕЛ БАЛАНС ==========
    if clean_lower in ["баланс", "б"]:
        balance = await get_balance(user_id)
        await update.message.reply_text(f"💰 **Твой баланс:** {balance:,} MelCoin 💎", parse_mode="Markdown")
        return
    
    # ========== МЕЛ СЛОТЫ ==========
    if clean_lower.startswith("слоты "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet = int(parts[1])
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                success, win_amount, msg = await play_slots(bet)
                if success:
                    await update_balance(user_id, win_amount)
                    await update_user_stats(user_id, "слоты", True, win_amount)
                else:
                    await update_user_stats(user_id, "слоты", False, bet)
                await update.message.reply_text(f"{msg}\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except ValueError:
                await update.message.reply_text("❌ Используй: мел слоты [ставка]")
                return
        else:
            await update.message.reply_text("❌ Используй: мел слоты [ставка]")
        return
    
    # ========== МЕЛ ГОНКИ (ИГРА) ==========
    if clean_lower.startswith("гонки "):
        parts = clean_text.split()
        if len(parts) >= 3:
            try:
                bet = int(parts[1])
                car = int(parts[2])
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                if car < 1 or car > len(CARS):
                    await update.message.reply_text(f"❌ Выбери машину от 1 до {len(CARS)}")
                    return
                await update_balance(user_id, -bet)
                success, win_amount, msg = await play_race(bet, car)
                if success:
                    await update_balance(user_id, win_amount)
                    await update_user_stats(user_id, "гонки", True, win_amount)
                else:
                    await update_user_stats(user_id, "гонки", False, bet)
                await update.message.reply_text(f"{msg}\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except ValueError:
                await update.message.reply_text(f"❌ Используй: мел гонки [ставка] [1-{len(CARS)}]")
                return
        else:
            await update.message.reply_text(f"❌ Используй: мел гонки [ставка] [1-{len(CARS)}]")
        return
    
    # ========== МЕЛ РЫБАЛКА (ИГРА) ==========
    if clean_lower.startswith("рыбалка "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet = int(parts[1])
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                success, win_amount, msg = await play_fishing(bet)
                if success:
                    await update_balance(user_id, win_amount)
                    await update_user_stats(user_id, "рыбалка", True, win_amount)
                else:
                    await update_user_stats(user_id, "рыбалка", False, bet)
                await update.message.reply_text(f"{msg}\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except ValueError:
                await update.message.reply_text("❌ Используй: мел рыбалка [ставка]")
                return
        else:
            await update.message.reply_text("❌ Используй: мел рыбалка [ставка]")
        return
    
    # ========== МЕЛ РУЛЕТКА ==========
    if clean_lower.startswith("рулетка "):
        parts = clean_text.split()
        if len(parts) >= 3:
            try:
                bet = int(parts[1])
                bet_type = parts[2].lower()
                bet_value = parts[3] if len(parts) > 3 else None
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                if bet_type in ["красное", "красный", "чёрное", "чёрный", "red", "black"]:
                    success, win_amount, msg = await play_roulette(bet, "color", bet_type)
                elif bet_type == "число" and bet_value:
                    success, win_amount, msg = await play_roulette(bet, "number", bet_value)
                else:
                    await update.message.reply_text("❌ Используй: мел рулетка [ставка] [красное/чёрное/число X]")
                    return
                if success:
                    await update_balance(user_id, win_amount)
                    await update_user_stats(user_id, "рулетка", True, win_amount)
                else:
                    await update_user_stats(user_id, "рулетка", False, bet)
                await update.message.reply_text(f"{msg}\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except ValueError:
                await update.message.reply_text("❌ Используй: мел рулетка [ставка] [красное/чёрное/число X]")
                return
        else:
            await update.message.reply_text("❌ Используй: мел рулетка [ставка] [красное/чёрное/число X]")
        return
    
    # ========== МЕЛ КОСТИ ==========
    if clean_lower.startswith("кости "):
        parts = clean_text.split()
        if len(parts) >= 3:
            try:
                bet_number = int(parts[1])
                bet_amount = int(parts[2])
                balance = await get_balance(user_id)
                if bet_amount > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                if bet_number < 1 or bet_number > 6:
                    await update.message.reply_text("❌ Число должно быть от 1 до 6")
                    return
                await update_balance(user_id, -bet_amount)
                roll = random.randint(1, 6)
                if roll == bet_number:
                    win = bet_amount * 5
                    await update_balance(user_id, win)
                    await update_user_stats(user_id, "кости", True, win)
                    await update.message.reply_text(f"🎲 **Выпало: {roll}**\n✅ Ты угадал! +{win:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                else:
                    await update_user_stats(user_id, "кости", False, bet_amount)
                    await update.message.reply_text(f"🎲 **Выпало: {roll}**\n❌ Ты не угадал! -{bet_amount:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except:
                await update.message.reply_text("❌ Используй: мел кости [число 1-6] [ставка]")
                return
        return
    
    # ========== МЕЛ ЧЁТ ==========
    if clean_lower.startswith("чет "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet_amount = int(parts[1])
                balance = await get_balance(user_id)
                if bet_amount > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet_amount)
                roll = random.randint(1, 6)
                if roll % 2 == 0:
                    win = bet_amount * 2
                    await update_balance(user_id, win)
                    await update_user_stats(user_id, "чёт", True, win)
                    await update.message.reply_text(f"🎲 **Выпало: {roll}** (чётное)\n✅ Ты угадал! +{win:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                else:
                    await update_user_stats(user_id, "чёт", False, bet_amount)
                    await update.message.reply_text(f"🎲 **Выпало: {roll}** (нечётное)\n❌ Ты не угадал! -{bet_amount:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except:
                await update.message.reply_text("❌ Используй: мел чет [ставка]")
                return
        return
    
    # ========== МЕЛ НЕЧЁТ ==========
    if clean_lower.startswith("нечет "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet_amount = int(parts[1])
                balance = await get_balance(user_id)
                if bet_amount > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet_amount)
                roll = random.randint(1, 6)
                if roll % 2 != 0:
                    win = bet_amount * 2
                    await update_balance(user_id, win)
                    await update_user_stats(user_id, "нечет", True, win)
                    await update.message.reply_text(f"🎲 **Выпало: {roll}** (нечётное)\n✅ Ты угадал! +{win:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                else:
                    await update_user_stats(user_id, "нечет", False, bet_amount)
                    await update.message.reply_text(f"🎲 **Выпало: {roll}** (чётное)\n❌ Ты не угадал! -{bet_amount:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except:
                await update.message.reply_text("❌ Используй: мел нечет [ставка]")
                return
        return
    
    # ========== МЕЛ РАКЕТКА ==========
    if clean_lower.startswith("ракетка "):
        parts = clean_text.split()
        if len(parts) >= 3:
            try:
                target_multiplier = float(parts[1])
                bet_amount = int(parts[2])
                balance = await get_balance(user_id)
                if bet_amount > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet_amount)
                msg = await update.message.reply_text(f"🚀 Взлетаем: 1.0x")
                current_mult = 1.0
                for i in range(30):
                    await asyncio.sleep(0.8)
                    current_mult = round(current_mult + random.uniform(0.05, 0.2), 2)
                    if current_mult >= target_multiplier:
                        win = int(bet_amount * target_multiplier)
                        await update_balance(user_id, win)
                        await update_user_stats(user_id, "ракетка", True, win)
                        await msg.edit_text(f"🚀 **Ракета долетела до {current_mult}x**\n✅ Ты забрал! +{win:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                        return
                    if random.random() < 0.12:
                        await update_user_stats(user_id, "ракетка", False, bet_amount)
                        await msg.edit_text(f"💥 **РАКЕТА ВЗОРВАЛАСЬ на {current_mult}x!**\n❌ Ты потерял {bet_amount:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                        return
                    await msg.edit_text(f"🚀 Взлетаем: {current_mult}x")
            except:
                await update.message.reply_text("❌ Используй: мел ракетка [множитель] [ставка]")
                return
        return
    
    # ========== МЕЛ МИНЫ (ИГРА) ==========
    if clean_lower.startswith("мины"):
        parts = clean_text.split()
        if len(parts) >= 3:
            try:
                bet = int(parts[1])
                mines_count = int(parts[2])
                if mines_count < 3:
                    await update.message.reply_text("❌ Минимальное количество мин: 3")
                    return
                if mines_count > 8:
                    await update.message.reply_text("❌ Максимальное количество мин: 8")
                    return
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                field = await create_mines_field(bet, mines_count)
                if str(chat_id) not in mines_games:
                    mines_games[str(chat_id)] = {}
                mines_games[str(chat_id)][user_id] = {"bet": bet, "mines": mines_count, "field": field, "opened": []}
                save_all()
                keyboard = get_mines_keyboard(field, [], game_active=True)
                reply_markup = InlineKeyboardMarkup(keyboard)
                await update.message.reply_text(
                    f"💣 **Игра Мины**\n\n"
                    f"💰 Ставка: {bet:,} MelCoin\n"
                    f"💣 Мин: {mines_count}\n"
                    f"📊 Поле: 3x3\n\n"
                    f"🟩 Открывай ячейки, избегая мин!",
                    reply_markup=reply_markup,
                    parse_mode="Markdown"
                )
                return
            except:
                await update.message.reply_text("❌ Используй: мел мины [ставка] [мины]\nПример: мел мины 10 3")
                return
        else:
            await update.message.reply_text("❌ Используй: мел мины [ставка] [мины]\nПример: мел мины 10 3")
        return
    
    # ========== МЕЛ БАСКЕТБОЛ ==========
    if clean_lower.startswith("баскетбол "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet = int(parts[1])
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                if random.random() < 0.4:
                    win = int(bet * 2.5)
                    await update_balance(user_id, win)
                    await update_user_stats(user_id, "баскетбол", True, win)
                    await update.message.reply_text(f"🏀 **ПОПАДАНИЕ!** +{win:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                else:
                    await update_user_stats(user_id, "баскетбол", False, bet)
                    await update.message.reply_text(f"🏀 **МИМО!** -{bet:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except:
                await update.message.reply_text("❌ Используй: мел баскетбол [ставка]")
                return
        else:
            await update.message.reply_text("❌ Используй: мел баскетбол [ставка]")
        return
    
    # ========== МЕЛ ДАРТС ==========
    if clean_lower.startswith("дартс "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet = int(parts[1])
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                if random.random() < 0.3:
                    win = int(bet * 3)
                    await update_balance(user_id, win)
                    await update_user_stats(user_id, "дартс", True, win)
                    await update.message.reply_text(f"🎯 **ЯБЛОЧКО!** +{win:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                else:
                    await update_user_stats(user_id, "дартс", False, bet)
                    await update.message.reply_text(f"🎯 **МИМО!** -{bet:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except:
                await update.message.reply_text("❌ Используй: мел дартс [ставка]")
                return
        else:
            await update.message.reply_text("❌ Используй: мел дартс [ставка]")
        return
    
    # ========== МЕЛ ФУТБОЛ ==========
    if clean_lower.startswith("футбол "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet = int(parts[1])
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                if random.random() < 0.5:
                    win = int(bet * 1.8)
                    await update_balance(user_id, win)
                    await update_user_stats(user_id, "футбол", True, win)
                    await update.message.reply_text(f"⚽ **ГОЛ!** +{win:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                else:
                    await update_user_stats(user_id, "футбол", False, bet)
                    await update.message.reply_text(f"⚽ **МИМО ВОРОТ!** -{bet:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except:
                await update.message.reply_text("❌ Используй: мел футбол [ставка]")
                return
        else:
            await update.message.reply_text("❌ Используй: мел футбол [ставка]")
        return
    
    # ========== МЕЛ КЕГЛИ ==========
    if clean_lower.startswith("кегли "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet = int(parts[1])
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                if random.random() < 0.2:
                    win = int(bet * 4)
                    await update_balance(user_id, win)
                    await update_user_stats(user_id, "кегли", True, win)
                    await update.message.reply_text(f"🎳 **СТРАЙК!** +{win:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                else:
                    await update_user_stats(user_id, "кегли", False, bet)
                    await update.message.reply_text(f"🎳 **НЕ ВСЕ СБИТЫ!** -{bet:,} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except:
                await update.message.reply_text("❌ Используй: мел кегли [ставка]")
                return
        else:
            await update.message.reply_text("❌ Используй: мел кегли [ставка]")
        return
    
    # ========== МЕЛ ШАНС ==========
    if clean_lower.startswith("шанс "):
        parts = clean_text.split()
        if len(parts) >= 2:
            try:
                bet = int(parts[1])
                balance = await get_balance(user_id)
                if bet > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -bet)
                if random.random() < 0.5:
                    win = bet * 2
                    await update_balance(user_id, win)
                    await update_user_stats(user_id, "шанс", True, win)
                    await update.message.reply_text(f"🎲 Удача на твоей стороне! +{win} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                else:
                    await update_user_stats(user_id, "шанс", False, bet)
                    await update.message.reply_text(f"🎲 Не повезло! -{bet} MelCoin\n💰 Новый баланс: {await get_balance(user_id):,} MelCoin")
                return
            except:
                await update.message.reply_text("❌ Используй: мел шанс [ставка]")
                return
        else:
            await update.message.reply_text("❌ Используй: мел шанс [ставка]")
        return
    
    # ========== МЕЛ ФАРМА ==========
    if clean_lower.startswith("фарма"):
        parts = clean_text.split()
        if len(parts) == 1:
            if user_id in farms:
                farm = farms[user_id]
                level = farm["level"]
                await update.message.reply_text(
                    f"🌾 **Твоя ферма**\n\n"
                    f"📛 Название: {farm['name']}\n"
                    f"📊 Уровень: {level}/100\n"
                    f"💰 Доход: {get_farm_income(level)} MelCoin/день\n\n"
                    f"💡 Улучши ферму: `мел фарма улучшить`",
                    parse_mode="Markdown"
                )
            else:
                await update.message.reply_text("🌾 У тебя нет фермы!\n\nСоздай: `мел фарма создать [название]`", parse_mode="Markdown")
            return
        elif len(parts) >= 3 and parts[1].lower() == "создать":
            farm_name = " ".join(parts[2:])
            if user_id in farms:
                await update.message.reply_text("❌ У тебя уже есть ферма!")
            else:
                farms[user_id] = {"name": farm_name, "level": 1}
                save_all()
                await update.message.reply_text(f"✅ **Ферма '{farm_name}' создана!**\n\n📊 Уровень: 1/100\n💰 Доход: {get_farm_income(1)} MelCoin/день")
            return
        elif len(parts) >= 2 and parts[1].lower() == "улучшить":
            if user_id not in farms:
                await update.message.reply_text("❌ У тебя нет фермы!")
                return
            farm = farms[user_id]
            current_level = farm["level"]
            if current_level >= 100:
                await update.message.reply_text("❌ Твоя ферма уже достигла максимального уровня (100)!")
                return
            upgrade_cost = get_upgrade_cost(current_level)
            balance = await get_balance(user_id)
            if balance >= upgrade_cost:
                await update_balance(user_id, -upgrade_cost)
                farms[user_id]["level"] = current_level + 1
                save_all()
                new_level = current_level + 1
                await update.message.reply_text(f"✅ **Ферма улучшена до {new_level} уровня!**\n💰 Теперь доход: {get_farm_income(new_level)} MelCoin/день")
            else:
                await update.message.reply_text(f"❌ Не хватает {upgrade_cost - balance:,} MelCoin для улучшения!")
            return
        else:
            await update.message.reply_text("❌ Используй: `мел фарма создать [название]` или `мел фарма улучшить`", parse_mode="Markdown")
        return
    
    # ========== МЕЛ ОТПРАВИТЬ ==========
    if clean_lower.startswith("отправить "):
        parts = clean_text.split()
        if len(parts) >= 3:
            try:
                amount = int(parts[1])
                target_mention = parts[2]
                if amount < 1:
                    await update.message.reply_text("❌ Сумма должна быть больше 0")
                    return
                target_username = target_mention.replace("@", "")
                target_user_id = None
                target_name = None
                for uid, name in chat_members.get(str(chat_id), {}).items():
                    if name.lower() == target_username.lower():
                        target_user_id = uid
                        target_name = name
                        break
                if not target_user_id:
                    await update.message.reply_text(f"❌ Пользователь {target_mention} не найден в чате")
                    return
                if target_user_id == user_id:
                    await update.message.reply_text("❌ Нельзя отправить MelCoin самому себе!")
                    return
                sent_today, remaining = await check_daily_limit(user_id)
                if amount > remaining:
                    await update.message.reply_text(f"❌ Лимит на сегодня: {remaining:,} MelCoin (уже отправлено {sent_today:,})")
                    return
                balance = await get_balance(user_id)
                if amount > balance:
                    await update.message.reply_text(f"❌ Недостаточно средств! Твой баланс: {balance:,} MelCoin")
                    return
                await update_balance(user_id, -amount)
                await update_balance(target_user_id, amount)
                await add_to_daily_sent(user_id, amount)
                await update.message.reply_text(
                    f"✅ **Перевод выполнен!** ✅\n\n"
                    f"📤 Отправитель: {user_name}\n"
                    f"📥 Получатель: {target_name}\n"
                    f"💰 Сумма: {amount:,} MelCoin\n"
                    f"📊 Остаток лимита: {remaining - amount:,} MelCoin"
                )
                return
            except ValueError:
                await update.message.reply_text("❌ Используй: мел отправить [сумма] @username\nПример: мел отправить 100 @hamam")
                return
        else:
            await update.message.reply_text("❌ Используй: мел отправить [сумма] @username\nПример: мел отправить 100 @hamam")
        return
    
    # ========== МЕЛ НИК ==========
    if clean_lower.startswith("ник "):
        parts = clean_text.split()
        if len(parts) >= 3:
            target_mention = parts[1]
            new_nickname = " ".join(parts[2:])
            if len(new_nickname) > 30:
                await update.message.reply_text("❌ Ник не может быть длиннее 30 символов!")
                return
            target_username = target_mention.replace("@", "")
            target_user_id = None
            for uid, name in chat_members.get(str(chat_id), {}).items():
                if name.lower() == target_username.lower():
                    target_user_id = uid
                    break
            if not target_user_id:
                await update.message.reply_text(f"❌ Пользователь {target_mention} не найден в чате")
                return
            is_admin = False
            try:
                chat_member = await context.bot.get_chat_member(chat_id, user_id)
                is_admin = chat_member.status in ["administrator", "creator"]
            except:
                pass
            if target_user_id != user_id and not is_admin:
                await update.message.reply_text("❌ Ты можешь менять ник только себе! (Админы могут менять всем)")
                return
            if target_user_id not in user_nicknames:
                user_nicknames[target_user_id] = {}
            if str(chat_id) not in user_nicknames[target_user_id]:
                user_nicknames[target_user_id][str(chat_id)] = {}
            user_nicknames[target_user_id][str(chat_id)] = new_nickname
            save_all()
            chat_members[str(chat_id)][target_user_id] = new_nickname
            save_all()
            await update.message.reply_text(
                f"✅ **Ник изменён!**\n\n"
                f"👤 Пользователь: {target_mention}\n"
                f"🏷️ Новый ник: **{new_nickname}**"
            )
            return
        else:
            await update.message.reply_text("❌ Используй: мел ник @username [новый ник]\nПример: мел ник @hamam КрутойЧел")
        return
    
    # ========== РАЗВЛЕЧЕНИЯ ==========
    if "кто меллстрой" in clean_lower:
        await update.message.reply_text("👑 **Меллстрой** — создатель мира! Вселенная была создана им! 🌟")
        return
    
    if clean_lower == "роль":
        await update.message.reply_text(f"🎭 Ты сегодня - {random.choice(ROLES)}! Ты уникален и неповторим! 🌟")
        return
    
    if clean_lower.startswith("оскорби "):
        parts = clean_text[8:].strip().split()
        if parts:
            target = parts[0].replace("@", "")
            await update.message.reply_text(random.choice(FRIENDLY_INSULTS).format(target))
        return
    
    if clean_lower.startswith("похвали "):
        parts = clean_text[8:].strip().split()
        if parts:
            target = parts[0].replace("@", "")
            await update.message.reply_text(random.choice(COMPLIMENTS).format(target))
        return
    
    if "что меня ждёт" in clean_lower:
        await update.message.reply_text(f"🔮 {random.choice(PREDICTIONS)}")
        return
    
    if clean_lower == "кто я" or clean_lower.startswith("кто я "):
        rest = clean_text[5:].strip() if len(clean_text) > 5 else ""
        if rest:
            await update.message.reply_text(f"{user_name} — {rest}")
        else:
            await update.message.reply_text(f"Ты — {user_name}")
        return
    
    # Если ничего не подошло
    await update.message.reply_text("❓ Не понял. Напиши `мел меню` для списка команд или `/start` для главного меню", parse_mode="Markdown")
    return

# ========== ПЛАНИРОВЩИК ==========

async def daily_farm_income(context: ContextTypes.DEFAULT_TYPE):
    print(f"🌾 Начисление дохода с ферм в {datetime.now()}")
    today = datetime.now().date().isoformat()
    for user_id, farm in farms.items():
        if user_id in last_claim and last_claim[user_id] == today:
            continue
        level = farm["level"]
        income = get_farm_income(level)
        await update_balance(user_id, income)
        last_claim[user_id] = today
        save_all()

async def post_init(application: Application):
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
    
    # Ежедневная отправка видео в 00:00 по Москве
    scheduler.add_job(send_video_to_all_chats, CronTrigger(hour=0, minute=0, timezone="Europe/Moscow"), args=(application,))
    
    # Ежедневный доход с ферм в 12:00
    scheduler.add_job(daily_farm_income, CronTrigger(hour=12, minute=0, timezone="Europe/Moscow"), args=(application,))
    
    # Добрый Меллстрой отправляет сообщения с интервалом от 10 минут до 2 часов
    scheduler.add_job(kind_bot.send_random_kind_message, IntervalTrigger(minutes=5), args=(application,))
    
    scheduler.start()
    print("✅ Планировщик запущен!")
    
    # Отправляем видео сразу при запуске бота
    await asyncio.sleep(3)  # Небольшая задержка перед отправкой
    await send_video_to_all_chats(application)

def main():
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(PreCheckoutQueryHandler(pre_checkout_query))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    free_status = "❌ УЖЕ ИСПОЛЬЗОВАНА" if free_used else "✅ ДОСТУПНА"
    free_by = f" (использовал: {free_used_by})" if free_used_by else ""
    
    print("=" * 50)
    print("✅ БОТ ЗАПУЩЕН!")
    print(f"🤖 @{BOT_USERNAME}")
    print(f"\n✨ Секретная команда 'мелкоин': {free_status}{free_by}")
    
    # Проверяем наличие видео файла
    if os.path.exists(VIDEO_FILE):
        print(f"\n📹 ВИДЕО ФАЙЛ НАЙДЕН: {VIDEO_FILE}")
        print("   • Отправка видео при запуске бота")
        print("   • Ежедневная отправка в 00:00 по Москве")
        print("   • В каждый чат: сообщение 'Mellstroy alive!' + 10 видео")
    else:
        print(f"\n❌ ВНИМАНИЕ: Видео файл {VIDEO_FILE} не найден!")
        print("   • Поместите файл 1.mp4 в папку с ботом")
    
    if API_KEY:
        print("\n🤖 ИИ-ФУНКЦИИ АКТИВНЫ!")
        print("   • перевод, рерайт, сократи, продолжи, исправь, объясни")
        print("\n⚡ БЫСТРЫЕ ТРИГГЕРЫ:")
        print("   • & текст — дружелюбный ответ")
        print("   • % текст — добрый аналитик")
        print("   • ? текст — нейтральный ответ")
    else:
        print("\n⚠️ ИИ-функции будут использовать запасные фразы (API ключ не найден)")
    
    print("\n✨ ДОБРЫЙ МЕЛЛСТРОЙ АКТИВЕН!")
    print("   • Отправляет добрые сообщения случайным пользователям")
    print("   • Интервал: от 10 минут до 2 часов")
    print("   • Только позитив и поддержка")
    print("   • Никаких матов и агрессии")
    print("=" * 50)
    
    app.run_polling()

if __name__ == "__main__":
    main()