"""Text clean-up shared by the voice engines."""

import unicodedata

_MARKDOWN = str.maketrans("", "", "*_`~|#>")


def speakable(text: str) -> str | None:
    """Drop Markdown marks and emoji, which would be read aloud. None if nothing is left."""
    text = text.translate(_MARKDOWN)
    text = "".join(c for c in text if unicodedata.category(c) not in ("So", "Sk")).strip()
    return text if any(c.isalnum() for c in text) else None
