import asyncio
import json
import logging
import os
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

# Replace with your token if not using .env
BOT_TOKEN = os.getenv("BOT_TOKEN", "7954839581:AAF7EfRfR61M8Uxc2ZQxRG-XbsAetMdNobM")

# File to store subscribers
SUBSCRIBERS_FILE = "subscribers.json"
SPREAD_THRESHOLD = 0.35
CHECK_INTERVAL = 10  # seconds

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)

active_subscribers = set()

def load_subscribers():
    global active_subscribers
    if os.path.exists(SUBSCRIBERS_FILE):
        try:
            with open(SUBSCRIBERS_FILE, "r") as f:
                data = json.load(f)
                active_subscribers = set(data)
        except Exception as e:
            logging.error(f"Error loading subscribers: {e}")

def save_subscribers():
    try:
        with open(SUBSCRIBERS_FILE, "w") as f:
            json.dump(list(active_subscribers), f)
    except Exception as e:
        logging.error(f"Error saving subscribers: {e}")

@dp.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    chat_id = message.chat.id
    if chat_id not in active_subscribers:
        active_subscribers.add(chat_id)
        save_subscribers()
        await message.answer(f"Hello! You are now subscribed to WBT/USDT spread alerts. Minimum spread threshold is ${SPREAD_THRESHOLD}.")
    else:
        await message.answer("You are already subscribed to alerts.")

@dp.message(Command("stop"))
async def command_stop_handler(message: Message) -> None:
    chat_id = message.chat.id
    if chat_id in active_subscribers:
        active_subscribers.remove(chat_id)
        save_subscribers()
        await message.answer("You have been unsubscribed from alerts.")
    else:
        await message.answer("You are not currently subscribed.")

async def fetch_whitebit_price(session: aiohttp.ClientSession) -> float:
    url = "https://whitebit.com/api/v4/public/ticker"
    try:
        async with session.get(url, timeout=5) as response:
            if response.status == 200:
                data = await response.json()
                if "WBT_USDT" in data:
                    return float(data["WBT_USDT"]["last_price"])
    except Exception as e:
        logging.error(f"WhiteBIT fetch error: {e}")
    return None

async def fetch_mexc_price(session: aiohttp.ClientSession) -> float:
    url = "https://api.mexc.com/api/v3/ticker/price?symbol=WBTUSDT"
    try:
        async with session.get(url, timeout=5) as response:
            if response.status == 200:
                data = await response.json()
                if "price" in data:
                    return float(data["price"])
    except Exception as e:
        logging.error(f"MEXC fetch error: {e}")
    return None

async def check_spread_loop():
    while True:
        try:
            if not active_subscribers:
                await asyncio.sleep(CHECK_INTERVAL)
                continue
                
            async with aiohttp.ClientSession() as session:
                whitebit_price, mexc_price = await asyncio.gather(
                    fetch_whitebit_price(session),
                    fetch_mexc_price(session)
                )

                if whitebit_price is not None and mexc_price is not None:
                    spread = abs(whitebit_price - mexc_price)
                    logging.info(f"Prices -> WhiteBIT: {whitebit_price}, MEXC: {mexc_price}, Spread: {spread:.4f}")
                    
                    if spread >= SPREAD_THRESHOLD:
                        alert_msg = (
                            f"🚨 **WBT/USDT Spread Alert** 🚨\n\n"
                            f"**Spread:** `${spread:.4f}`\n\n"
                            f"⚪ WhiteBIT: `${whitebit_price:.4f}`\n"
                            f"Ⓜ️ MEXC: `${mexc_price:.4f}`\n\n"
                            f"Threshold: `${SPREAD_THRESHOLD}`"
                        )
                        for chat_id in list(active_subscribers):
                            try:
                                await bot.send_message(chat_id=chat_id, text=alert_msg, parse_mode="Markdown")
                            except Exception as e:
                                logging.error(f"Failed to send message to {chat_id}: {e}")
                else:
                    logging.warning("Failed to fetch prices from one or both exchanges.")
                    
        except asyncio.CancelledError:
            break
        except Exception as e:
            logging.error(f"Error in check_spread_loop: {e}")
            
        await asyncio.sleep(CHECK_INTERVAL)

async def main() -> None:
    load_subscribers()
    # Create the background task
    loop = asyncio.get_event_loop()
    loop.create_task(check_spread_loop())
    
    # Start polling
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot stopped.")
