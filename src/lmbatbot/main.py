import logging

from telegram import BotCommandScopeChat, Update
from telegram.error import TelegramError
from telegram.ext import Application

from lmbatbot import fun, tags, tldr
from lmbatbot.settings import settings
from lmbatbot.utils import version_command_handler

logger = logging.getLogger(__name__)


async def _set_commands(app: Application) -> None:
    commands = (
        *tags.commands,
        ("bocchi", "Bocchi"),
        ("lt", "REEEEEEEEEEEEETI"),
        ("version", "Display bot version"),
    )
    await app.bot.set_my_commands(commands)

    if not settings.tldr_enabled:
        return
    # Only show /tldr in the chats where it's active, chat commands replace the default ones
    for chat_id in settings.TLDR_CHAT_IDS:
        try:
            await app.bot.set_my_commands((*commands, *tldr.commands), scope=BotCommandScopeChat(chat_id))
        except TelegramError as e:
            # e.g. the bot is not in the chat
            logger.warning("Failed to set commands for chat `%s`: %s", chat_id, e)


def main() -> None:
    logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    application = Application.builder().token(settings.TELEGRAM_TOKEN).post_init(_set_commands).build()

    application.add_handlers(tags.handlers())
    application.add_handlers(fun.handlers())
    application.add_handler(version_command_handler())
    if settings.tldr_enabled:
        application.add_handlers(tldr.handlers())
        # Separate group, otherwise messages matched by other handlers (e.g. tags) would not be stored
        application.add_handler(tldr.store_message_handler(), group=1)

    application.run_polling(allowed_updates=Update.ALL_TYPES)
