"""Voice engines. TTS_ENGINE in .env picks the one to use.

Each engine is a module in this folder that provides:
    SAY_NOTE             extra instructions for the AI, which may ask for a [[SAY: ...]] tag
    script(reply, say)   what to speak, given the visible reply and the tag's content
    synthesize(text)     async; returns audio bytes, or raises on failure

To add an engine, create its module here and list its name in ENGINES.
"""

import importlib

from .. import config

ENGINES = ("voicevox", "edge", "fish")


def load(name: str):
    """Return the engine module, or None for "off". Only that engine is imported."""
    if name == "off":
        return None
    if name not in ENGINES:
        raise ValueError(f"Unknown TTS_ENGINE {name!r}. Use one of: off, {', '.join(ENGINES)}")
    return importlib.import_module(f".{name}", __package__)


engine = load(config.TTS_ENGINE)
