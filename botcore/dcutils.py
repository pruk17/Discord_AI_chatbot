"""Small Discord message helpers shared across modules."""

import unicodedata

import discord

from . import config


def split_message(text: str) -> list[str]:
    """Split a long reply into <=2000 char chunks Discord will accept."""
    limit = config.DISCORD_MESSAGE_LIMIT
    return [text[i : i + limit] for i in range(0, len(text), limit)] or ["(empty)"]


def _plain(name: str) -> str:
    """Reduce a name to lowercase letters and digits, so "Big-Boi" matches "BIG BOI"."""
    return "".join(c for c in unicodedata.normalize("NFKC", name).casefold() if c.isalnum())


def speaker_name(author) -> str:
    """The name to show the AI, exposing anyone who only pretends to be the boss."""
    if _plain(config.BOSS_NAME) not in _plain(author.display_name):
        return author.display_name
    roles = [role.name for role in getattr(author, "roles", [])]  # none in DMs
    if config.BOSS_ROLE in roles:
        return config.BOSS_NAME
    return f"{author.display_name} (impostor)"


async def send_interaction(interaction: discord.Interaction, text: str, ephemeral: bool = False):
    """Reply to a slash command, splitting long text across follow-ups."""
    chunks = split_message(text)
    await interaction.response.send_message(chunks[0], ephemeral=ephemeral)
    for chunk in chunks[1:]:
        await interaction.followup.send(chunk, ephemeral=ephemeral)
