"""OpenRouter client and the ask_model() call (with multi-model fallback)."""

import asyncio
import datetime
import logging

import httpx
from openai import APIError, AsyncOpenAI

from . import config, memory, voices

log = logging.getLogger(config.LOGGER_NAME)

# Async OpenAI-compatible client pointed at OpenRouter. max_retries=0 so we can
# fall back to the next model ourselves instead of retrying the same busy one.
client = AsyncOpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=config.OPENROUTER_API_KEY,
    max_retries=0,
)


class NoReplyError(Exception):
    """The model finished without sending any answer."""


# Failures that mean "try the next model".
_UNAVAILABLE = (APIError, httpx.HTTPError, NoReplyError, TimeoutError)


async def _ask_one(model: str, messages: list[dict], wait: float | None):
    """Ask one model. Returns (text, usage), or raises if it is unavailable.

    `wait` only limits how long it may take to start responding. Streaming lets
    us see that moment; after it, the model may think for as long as it needs.
    """
    request = client.chat.completions.create(
        model=model,
        max_tokens=config.MAX_TOKENS,
        temperature=config.TEMPERATURE,
        messages=messages,
        stream=True,
        stream_options={"include_usage": True},
        # Keep reasoning models' chain-of-thought out of the visible reply:
        # "exclude" drops it from the response, "low" effort keeps it short
        # so it doesn't eat the whole max_tokens budget before the answer.
        extra_body={"reasoning": {"effort": "low", "exclude": True}},
    )
    stream = await asyncio.wait_for(request, wait)

    parts, usage = None, None
    async for chunk in stream:
        if chunk.choices:
            parts = (parts or []) + [chunk.choices[0].delta.content or ""]
        usage = chunk.usage or usage
    if parts is None:
        raise NoReplyError(f"{model}: no choices returned")
    return "".join(parts).strip(), usage


async def ask_model(user_text: str, author: str, guild) -> tuple[str, str | None]:
    """Send system prompt + facts + roster + history + message; fall back on errors.

    Returns (visible_text, text_to_speak). The second is for the voice engine, or
    None if there is nothing to speak.
    """
    now = datetime.datetime.now(config.LOCAL_TZ)
    time_note = (
        f"\n\nThe current date and time is {now:%Y-%m-%d %H:%M} ({now:%A}). "
        "This is the real current time — use it whenever asked about the date or time."
    )
    # Only attach the (potentially large) roster when the question seems to need it.
    roster = memory.server_roster(guild) if memory.needs_roster(user_text) else ""
    # Ask for a spoken version only when we're going to speak and the engine needs one.
    in_voice = voices.engine is not None and guild is not None and guild.voice_client is not None
    say_note = voices.engine.SAY_NOTE if in_voice else ""
    system_content = (
        config.SYSTEM_PROMPT + config.MEMORY_NOTE + say_note + time_note
        + roster + memory.facts_block()
    )
    messages = [{"role": "system", "content": system_content}]
    messages.extend(memory.format_for_model(e) for e in memory.shared_history)
    messages.append({"role": "user", "content": f"{author}: {user_text}"})

    last_error: Exception | None = None
    for model in config.MODELS:
        is_last = model == config.MODELS[-1]  # no model left to switch to
        try:
            raw, usage = await _ask_one(
                model, messages, wait=None if is_last else config.MODEL_SWITCH_SECONDS
            )
        except _UNAVAILABLE as exc:
            reason = getattr(exc, "status_code", type(exc).__name__)
            log.warning("Model %s unavailable (%s)", model, reason)
            last_error = exc
            # A silent model has already used up the wait; others pause here.
            if not is_last and not isinstance(exc, TimeoutError):
                await asyncio.sleep(config.MODEL_SWITCH_SECONDS)
            continue

        log.info("RAW MODEL OUTPUT: %r", raw)
        reply = memory.apply_and_strip_facts(raw)
        reply, say = memory.extract_speech(reply)
        speak_text = voices.engine.script(reply, say) if in_voice else None
        if not reply:
            reply = "..."

        memory.remember_turn(user_text, author, reply)

        if usage:
            log.info("Reply via %s: in=%s out=%s tokens",
                     model, usage.prompt_tokens, usage.completion_tokens)
        return reply, speak_text

    raise last_error if last_error else RuntimeError("No models configured")
