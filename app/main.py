from contextlib import asynccontextmanager
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
from app.api.routes import router as api_router
from app.bot.dispatcher import bot, dp
from app.config import WEBHOOK_SECRET
from app.database import init_db
from pathlib import Path
from fastapi.responses import HTMLResponse

DASHBOARD_PATH = Path(__file__).resolve().parent / "templates" / "dashboard.html"


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page():
    return DASHBOARD_PATH.read_text(encoding="utf-8")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
    await bot.session.close()


app = FastAPI(
    title="Telegram Money Management Bot API",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(api_router)


@app.get("/")
def root():
    return {"message": "Money Management Bot API is running!"}


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    if WEBHOOK_SECRET and x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    data = await request.json()
    update = Update.model_validate(data, context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}