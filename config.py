import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://127.0.0.1:8000").strip().rstrip("/")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "change_me_123").strip()

SELLER_NAME = os.getenv("SELLER_NAME", "Seller").strip()
SELLER_USERNAME = os.getenv("SELLER_USERNAME", "@username").strip()
SELLER_AVATAR = os.getenv("SELLER_AVATAR", "").strip()
SELLER_TEXT = os.getenv("SELLER_TEXT", "По вопросам и заказам").strip()
CHANNEL_NAME = os.getenv("CHANNEL_NAME", "Telegram канал").strip()
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "@channel").strip()
