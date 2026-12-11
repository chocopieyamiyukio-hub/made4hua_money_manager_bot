from contextlib import asynccontextmanager
from pathlib import Path
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from app.api.routes import router as api_router
from app.bot.dispatcher import bot, dp
from app.config import WEBHOOK_SECRET
from app.database import init_db

DASHBOARD_PATH = Path(__file__).resolve().parent / "templates" / "dashboard.html"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield
    await bot.session.close()


app = FastAPI(
    title="Piggy Bank Telegram Bot API",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(api_router)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page():
    return HTMLResponse(
        content=DASHBOARD_PATH.read_text(encoding="utf-8"),
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/")
def root():
    return {"message": "Piggy Bank Bot API is running!"}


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
    # Keep the shared Bot session alive between webhook requests. Closing it
    # after every update forces a new HTTPS connection for every message and
    # adds avoidable latency. The app lifespan closes it during shutdown.
    await dp.feed_update(bot, update)
    return {"ok": True}
