"""Microsoft Edge online voices (EDGE_VOICE picks one)."""

import edge_tts

from .. import config
from .clean import speakable

SAY_NOTE = ""


def script(reply: str, say: str | None) -> str | None:
    return speakable(reply)


async def synthesize(text: str) -> bytes:
    stream = edge_tts.Communicate(text, config.EDGE_VOICE).stream()
    return b"".join([chunk["data"] async for chunk in stream if chunk["type"] == "audio"])
