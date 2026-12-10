import os
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

load_dotenv()

LOCAL_TZ = timezone(timedelta(hours=6, minutes=30), name="UTC+06:30")


def now_local() -> datetime:
    return datetime.now(LOCAL_TZ)


def to_local_dt(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(LOCAL_TZ)

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
DATABASE_URL: str = os.getenv("DATABASE_URL", "")
WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "")
WEBHOOK_SECRET: str = os.getenv("WEBHOOK_SECRET", "")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing in .env file")

# Normalize cloud PostgreSQL URLs (Render / Railway / Neon) for psycopg v3
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)