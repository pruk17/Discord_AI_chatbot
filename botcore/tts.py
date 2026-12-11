"""Speak text in a voice channel, using the engine chosen by TTS_ENGINE."""

import io
import logging
import re

from . import config, sounds, voices

log = logging.getLogger(config.LOGGER_NAME)

# Strip Discord mention/emoji/channel tags like <@123>, <:name:id>, <#456>.
_TAG_RE = re.compile(r"<[^>]+>")


async def speak(voice_client, text: str) -> None:
    """Turn `text` into speech and play it. Failures are logged, never raised."""
    if voices.engine is None or voice_client is None:
        return
    clean = _TAG_RE.sub("", text).strip()[: config.TTS_MAX_CHARS]
    if not clean:
        return
    try:
        audio = await voices.engine.synthesize(clean)
        if audio:
            sounds.play(voice_client, io.BytesIO(audio), pipe=True)
    except Exception:
        log.exception("Speech failed (TTS_ENGINE=%s)", config.TTS_ENGINE)
