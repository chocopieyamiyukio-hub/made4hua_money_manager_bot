import asyncio
import logging
from app.bot.dispatcher import bot, dp
from app.database import init_db

logging.basicConfig(level=logging.INFO)


async def main() -> None:
    init_db()
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Starting Money Management Bot in polling mode...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())