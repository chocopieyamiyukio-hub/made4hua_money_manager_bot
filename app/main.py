from contextlib import asynccontextmanager
from aiogram.types import Update
from fastapi import FastAPI, Request
from app.api.routes import router as api_router
from app.bot.dispatcher import bot, dp
from app.config import WEBHOOK_URL
from app.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if WEBHOOK_URL:
        await bot.set_webhook(
            url=f"{WEBHOOK_URL.rstrip('/')}/webhook",
            drop_pending_updates=True,
        )
    yield
    await bot.session.close()


app = FastAPI(
    title="Telegram Money Management Bot API",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(api_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/webhook")
async def telegram_webhook(request: Request):
    data = await request.json()
    update = Update.model_validate(data, context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}