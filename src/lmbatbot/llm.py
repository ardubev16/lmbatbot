import httpx

from lmbatbot.settings import settings

TIMEOUT_SECONDS = 120


class LLMError(Exception):
    """Error while querying the LLM."""


async def complete(system_prompt: str, user_prompt: str) -> str:
    """Query the `/chat/completions` endpoint of an OpenAI-compatible API."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(
                f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.LLM_API_KEY.get_secret_value()}"},
                json={
                    "model": settings.LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        msg = f"LLM request failed: {e!r}"
        raise LLMError(msg) from e
    except (ValueError, KeyError, IndexError, TypeError) as e:
        msg = f"Unexpected LLM response: {e!r}"
        raise LLMError(msg) from e

    if not isinstance(content, str) or not content.strip():
        msg = "LLM returned an empty response"
        raise LLMError(msg)
    return content.strip()
