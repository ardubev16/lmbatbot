import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from telegram import Chat, Message, MessageEntity, Update, User
from telegram.error import BadRequest

from lmbatbot import llm
from lmbatbot.database.models import ChatMessage
from lmbatbot.main import _set_commands
from lmbatbot.settings import Settings, settings
from lmbatbot.tldr import (
    MAX_REPLY_LENGTH,
    _get_messages,
    _parse_tldr_args,
    _store_message,
    handlers,
    store_message_handler,
    tldr_command_handler,
)
from lmbatbot.utils import CommandParsingError

NOW = datetime.now(tz=UTC).replace(microsecond=0)
CHAT_ID = -1001234567890


@pytest.fixture(autouse=True)
def _session(session_factory):
    with patch("lmbatbot.tldr.Session", session_factory):
        yield


def _message(message_id: int, text: str = "hi", age: timedelta = timedelta(), chat_id: int = CHAT_ID, **kwargs):
    return Message(
        message_id=message_id,
        date=NOW - age,
        chat=Chat(chat_id, "supergroup"),
        from_user=User(1, "Mario", is_bot=False, last_name="Rossi"),
        text=text,
        **kwargs,
    )


def _store(*messages: Message) -> None:
    for message in messages:
        _store_message(message, message.text or "")


def _texts(selection: int | timedelta, chat_id: int = CHAT_ID) -> list[str]:
    return [m.text for m in _get_messages(chat_id, selection, NOW)]


def _command_update() -> MagicMock:
    update = MagicMock()
    update.effective_chat.id = CHAT_ID
    update.effective_chat.send_action = AsyncMock()
    update.effective_message.date = NOW
    update.effective_message.reply_text = AsyncMock()
    return update


class TestParseArgs:
    @pytest.mark.parametrize(
        ("arg", "expected"),
        [
            ("100", 100),
            ("10m", timedelta(minutes=10)),
            ("2H", timedelta(hours=2)),
            ("1d", timedelta(days=1)),
        ],
    )
    def test_valid(self, arg, expected):
        assert _parse_tldr_args([arg]) == expected

    @pytest.mark.parametrize(
        "args",
        [None, [], ["1", "2"], ["0"], ["0m"], ["-5"], ["m"], ["10x"], ["1.5h"], ["9999999"]],
    )
    def test_invalid(self, args):
        with pytest.raises(CommandParsingError):
            _parse_tldr_args(args)


class TestMessages:
    def test_by_count_returns_latest_in_order(self):
        _store(*(_message(i, str(i)) for i in range(1, 6)))
        assert _texts(3) == ["3", "4", "5"]

    def test_by_time_frame(self):
        _store(_message(1, "old", timedelta(minutes=11)), _message(2, "new", timedelta(minutes=9)))
        assert _texts(timedelta(minutes=10)) == ["new"]

    def test_huge_time_frame(self):
        _store(_message(1, "a"))
        assert _texts(timedelta(days=999999)) == ["a"]

    def test_chats_are_isolated(self):
        _store(_message(1, "a"), _message(1, "b", chat_id=-42))
        assert _texts(10) == ["a"]

    def test_is_capped(self):
        _store(*(_message(i, str(i)) for i in range(1, 6)))
        with patch("lmbatbot.tldr.MAX_MESSAGES", 2):
            assert _texts(5) == ["4", "5"]
            assert _texts(timedelta(hours=1)) == ["4", "5"]

    def test_edit_replaces_text(self):
        _store(_message(1, "before"), _message(1, "after"))
        assert _texts(10) == ["after"]

    def test_expired_messages_are_deleted(self, session_factory):
        _store(_message(1, "expired", timedelta(days=settings.TLDR_RETENTION_DAYS, minutes=1)), _message(2, "kept"))
        with session_factory() as s:
            assert [m.text for m in s.query(ChatMessage)] == ["kept"]


class TestHandlers:
    @pytest.fixture(autouse=True)
    def _allowed_chats(self, monkeypatch):
        monkeypatch.setattr(settings, "TLDR_CHAT_IDS", [CHAT_ID])

    def test_store_message(self):
        handler = store_message_handler()
        command = MessageEntity(MessageEntity.BOT_COMMAND, 0, 5)
        assert handler.check_update(Update(1, message=_message(1)))
        assert handler.check_update(Update(1, edited_message=_message(1)))
        assert not handler.check_update(Update(1, message=_message(1, "/tldr 5", entities=[command])))
        assert not handler.check_update(Update(1, message=_message(1, chat_id=-42)))

    def test_command(self):
        (handler,) = handlers()

        def _is_handled(chat_id: int) -> bool:
            message = _message(1, "/tldr 5", chat_id=chat_id, entities=[MessageEntity(MessageEntity.BOT_COMMAND, 0, 5)])
            message.set_bot(MagicMock(username="lmbatbot"))
            return bool(handler.check_update(Update(1, message=message)))

        assert _is_handled(CHAT_ID)
        assert not _is_handled(-42)


class TestSetCommands:
    @pytest.fixture
    def app(self, monkeypatch):
        monkeypatch.setattr(settings, "TLDR_CHAT_IDS", [1, 2])
        app = MagicMock()
        app.bot.set_my_commands = AsyncMock()
        return app

    async def test_only_shown_in_allowed_chats(self, app, monkeypatch):
        for name, value in (("LLM_BASE_URL", "x"), ("LLM_API_KEY", SecretStr("x")), ("LLM_MODEL", "x")):
            monkeypatch.setattr(settings, name, value)
        # A failure in one chat must not affect the others
        app.bot.set_my_commands.side_effect = [None, BadRequest("Chat not found"), None]
        await _set_commands(app)

        default, *scoped = app.bot.set_my_commands.await_args_list
        assert "tldr" not in dict(default.args[0])
        assert [call.kwargs["scope"].chat_id for call in scoped] == [1, 2]
        assert all("tldr" in dict(call.args[0]) for call in scoped)

    async def test_disabled(self, app, monkeypatch):
        monkeypatch.setattr(settings, "LLM_MODEL", "")
        await _set_commands(app)
        app.bot.set_my_commands.assert_awaited_once()


class TestCommand:
    async def test_replies_with_summary(self):
        _store(_message(1, "pizza?"), _message(2, "yes"))
        update = _command_update()
        with patch("lmbatbot.tldr.llm.complete", AsyncMock(return_value="Pizza tonight.")) as complete:
            await tldr_command_handler(update, MagicMock(args=["10m"]))

        assert complete.await_args
        assert complete.await_args.args[1] == "Mario Rossi: pizza?\nMario Rossi: yes"
        update.effective_message.reply_text.assert_awaited_once_with(
            "TL;DR of the last 2 message(s):\n\nPizza tonight.",
            do_quote=True,
        )

    @pytest.mark.parametrize(
        ("args", "expected"),
        [(["foo"], "Please use one of the following formats"), (["10"], "There are no messages")],
    )
    async def test_does_not_query_llm(self, args, expected):
        update = _command_update()
        with patch("lmbatbot.tldr.llm.complete", AsyncMock()) as complete:
            await tldr_command_handler(update, MagicMock(args=args))
        complete.assert_not_awaited()
        assert expected in update.effective_message.reply_text.await_args.args[0]

    async def test_llm_error(self):
        _store(_message(1))
        update = _command_update()
        with patch("lmbatbot.tldr.llm.complete", AsyncMock(side_effect=llm.LLMError("boom"))):
            await tldr_command_handler(update, MagicMock(args=["10"]))
        assert "Failed to generate" in update.effective_message.reply_text.await_args.args[0]

    async def test_long_summary_is_truncated(self):
        _store(_message(1))
        update = _command_update()
        with patch("lmbatbot.tldr.llm.complete", AsyncMock(return_value="a" * 5000)):
            await tldr_command_handler(update, MagicMock(args=["10"]))
        assert len(update.effective_message.reply_text.await_args.args[0]) == MAX_REPLY_LENGTH


class TestLLM:
    @pytest.fixture
    def respond(self, monkeypatch):
        """Mock the LLM API, returning the list of received requests."""
        monkeypatch.setattr(settings, "LLM_BASE_URL", "https://llm.test/v1/")
        monkeypatch.setattr(settings, "LLM_API_KEY", SecretStr("key"))
        monkeypatch.setattr(settings, "LLM_MODEL", "some-model")
        requests: list[httpx.Request] = []
        client_class = httpx.AsyncClient

        def _respond(response: httpx.Response) -> list[httpx.Request]:
            def _handle(request: httpx.Request) -> httpx.Response:
                requests.append(request)
                return response

            monkeypatch.setattr(
                "lmbatbot.llm.httpx.AsyncClient",
                lambda **kwargs: client_class(transport=httpx.MockTransport(_handle), **kwargs),
            )
            return requests

        return _respond

    async def test_success(self, respond):
        requests = respond(httpx.Response(200, json={"choices": [{"message": {"content": " summary\n"}}]}))
        assert await llm.complete("system", "user") == "summary"
        assert str(requests[0].url) == "https://llm.test/v1/chat/completions"
        assert requests[0].headers["Authorization"] == "Bearer key"
        assert json.loads(requests[0].content)["model"] == "some-model"

    @pytest.mark.parametrize(
        "response",
        [
            httpx.Response(500),
            httpx.Response(200, text="not json"),
            httpx.Response(200, json={"choices": []}),
            httpx.Response(200, json={"choices": [{"message": {"content": None}}]}),
        ],
    )
    async def test_errors(self, respond, response):
        respond(response)
        with pytest.raises(llm.LLMError):
            await llm.complete("system", "user")


class TestSettings:
    @pytest.fixture(autouse=True)
    def _env(self, monkeypatch):
        monkeypatch.setenv("TLDR_CHAT_IDS", "[]")
        for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
            monkeypatch.setenv(name, "")

    def test_disabled_when_empty(self):
        assert not Settings().tldr_enabled

    @pytest.mark.parametrize("chat_ids", ["[-100123, 5]", "[]"])
    def test_requires_chat_ids(self, monkeypatch, chat_ids):
        monkeypatch.setenv("TLDR_CHAT_IDS", chat_ids)
        for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
            monkeypatch.setenv(name, "value")
        if chat_ids == "[]":
            with pytest.raises(ValidationError, match="must be set together"):
                Settings()
        else:
            assert Settings().tldr_enabled

    def test_partial_configuration_is_rejected(self, monkeypatch):
        monkeypatch.setenv("LLM_MODEL", "m")
        with pytest.raises(ValidationError, match="must be set together"):
            Settings()
