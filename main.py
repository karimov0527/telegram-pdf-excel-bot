from __future__ import annotations

import asyncio
import logging
import sys

from aiogram.types import BotCommand
from aiogram.utils.token import TokenValidationError

from app.bot import create_bot, create_dispatcher
from app.services.document_store import init_db
from app.utils.config import get_settings
from app.utils.logging_setup import setup_logging

logger = logging.getLogger(__name__)


async def main() -> None:
    setup_logging()
    settings = get_settings()
    init_db(settings.db_path)
    bot = create_bot(settings)
    dispatcher = create_dispatcher()
    dispatcher['settings'] = settings

    await bot.set_my_commands(
        [
            BotCommand(command='start', description='Botni ishga tushirish'),
            BotCommand(command='help', description='Yordam'),
            BotCommand(command='files', description='Eski hujjatlar'),
        ]
    )

    logger.info('Bot started')
    await dispatcher.start_polling(bot, settings=settings)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except ValueError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    except TokenValidationError:
        print(
            'BOT_TOKEN is invalid. Check the .env file and paste the real token from @BotFather.',
            file=sys.stderr,
        )
        sys.exit(1)
