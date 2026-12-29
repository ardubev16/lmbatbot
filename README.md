# LMBATBOT

Lonigo Maggiore di Brenta Arzignano Trento Bot

## `/tldr`

Replies with an LLM generated summary of the latest messages in the group:

- `/tldr 100`: last 100 messages
- `/tldr 10m`: messages from the last 10 minutes (`m`, `h` and `d` are supported)

At most 1000 messages are summarized at a time.

| Variable              | Description                                                                    |
| --------------------- | ------------------------------------------------------------------------------ |
| `TLDR_CHAT_IDS`       | JSON list of the chat IDs where the command is active, e.g. `[-1001234567890]` |
| `LLM_BASE_URL`        | Base URL of an OpenAI-compatible API, e.g. `https://api.openai.com/v1`         |
| `LLM_API_KEY`         | API key                                                                        |
| `LLM_MODEL`           | Model name                                                                     |
| `TLDR_RETENTION_DAYS` | Days messages are kept in the database, defaults to 7                          |

The command is disabled unless both `TLDR_CHAT_IDS` and all the `LLM_*` variables are set. Messages are only stored for
the chats in `TLDR_CHAT_IDS`, everywhere else the command is ignored.

Telegram bots cannot read the chat history, so the bot stores group messages as they arrive and can only summarize
what was sent after the command was enabled. To receive all messages the bot must either have
[privacy mode](https://core.telegram.org/bots/features#privacy-mode) disabled (then be re-added to the group) or be a
group admin.
