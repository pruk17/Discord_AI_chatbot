"""Japanese character voices, from a VOICEVOX ENGINE server."""

import logging

import httpx

from .. import config

log = logging.getLogger(config.LOGGER_NAME)

# Asks the AI for a Japanese version of its reply, as "<voice id>|<text>".
SAY_NOTE = config.VOICE_VOX_SAY_NOTE


def script(reply: str, say: str | None) -> str | None:
    return say


async def synthesize(text: str) -> bytes:
    """Speak "<voice id>|<text>"; without an id, use the default voice."""
    voice, separator, rest = text.partition("|")
    if separator and voice.strip().isdigit():
        speaker, text = int(voice), rest
    else:
        speaker = config.VOICEVOX_SPEAKER

    async with httpx.AsyncClient(base_url=config.VOICEVOX_URL, timeout=30) as http:
        try:
            return await _request(http, text, speaker)
        except httpx.HTTPStatusError:
            # The AI may invent a voice id that doesn't exist.
            if speaker == config.VOICEVOX_SPEAKER:
                raise
            log.warning("VOICEVOX rejected voice %s, using the default", speaker)
            return await _request(http, text, config.VOICEVOX_SPEAKER)


async def _request(http: httpx.AsyncClient, text: str, speaker: int) -> bytes:
    query = await http.post("/audio_query", params={"text": text, "speaker": speaker})
    query.raise_for_status()
    audio = await http.post("/synthesis", params={"speaker": speaker}, json=query.json())
    audio.raise_for_status()
    return audio.content
