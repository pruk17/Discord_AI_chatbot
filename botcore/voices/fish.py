"""Expressive voices from Fish Audio, copying the voice in a sample clip."""

import asyncio
import logging
from pathlib import Path

import httpx
import msgpack

from .. import config
from .clean import speakable

log = logging.getLogger(config.LOGGER_NAME)

# Free under fair-use limits; works with a $0 balance.
MODEL = "s3-pro-free"

# Asks the AI for the tone of voice, e.g. "smug, teasing".
SAY_NOTE = config.FISH_SAY_NOTE + (config.FISH_SHY_NOTE if config.FISH_SHY else "")

# The clip to copy, and a .txt next to it with the exact words spoken in it.
_clip = Path(config.FISH_VOICE)
_REFERENCE = {
    "audio": _clip.read_bytes(),
    "text": _clip.with_suffix(".txt").read_text(encoding="utf-8").strip(),
}


def script(reply: str, say: str | None) -> str | None:
    text = speakable(reply)
    return f"[{say.strip('[]')}] {text}" if text and say else text


async def synthesize(text: str) -> bytes:
    async with httpx.AsyncClient(timeout=60) as http:
        # A sample clip can only be sent as MessagePack, not JSON.
        response = await http.post(
            "https://api.fish.audio/v1/tts",
            headers={
                "Authorization": f"Bearer {config.FISH_API_KEY}",
                "Content-Type": "application/msgpack",
                "model": MODEL,
            },
            content=msgpack.packb({"text": text, "references": [_REFERENCE], "format": "mp3"}),
        )
    response.raise_for_status()
    return await shift_pitch(response.content, config.FISH_PITCH)


async def shift_pitch(audio: bytes, semitones: float) -> bytes:
    """Raise or lower the voice with FFmpeg. Returns it unchanged if that fails."""
    if not semitones:
        return audio
    ratio = 2 ** (semitones / 12)
    ffmpeg = await asyncio.create_subprocess_exec(
        config.FFMPEG_PATH, "-loglevel", "error", "-i", "pipe:0",
        "-af", f"rubberband=pitch={ratio:.6f}", "-b:a", "128k", "-f", "mp3", "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    shifted, error = await ffmpeg.communicate(audio)
    if ffmpeg.returncode:
        log.warning("Could not change the pitch: %s", error.decode(errors="replace").strip())
        return audio
    return shifted
