"""Central configuration: loads .env and exposes all settings + constants.

This is the only place that reads environment variables, so every other
module imports its settings from here.
"""

import datetime
import os
import re

from dotenv import load_dotenv

load_dotenv()

# --- Required secrets (no default → the bot refuses to start if missing) ----
DISCORD_BOT_TOKEN = os.environ["DISCORD_BOT_TOKEN"]
OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]

# --- Models (comma-separated; tried left-to-right, fallback on 429/errors) --
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")
MODELS = [m.strip() for m in OPENROUTER_MODEL.split(",") if m.strip()]
# Before switching models: how long to wait for a silent model to start
# responding, and how long to pause after a busy one.
MODEL_SWITCH_SECONDS = float(os.getenv("MODEL_SWITCH_SECONDS", "2.5"))

# --- Behaviour --------------------------------------------------------------
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "2048"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.6"))
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "10"))
USER_COOLDOWN_SECONDS = float(os.getenv("USER_COOLDOWN_SECONDS", "5"))
DB_PATH = os.getenv("HISTORY_DB", "chat_history.db")
TZ_OFFSET_HOURS = float(os.getenv("TZ_OFFSET_HOURS", "7"))
LOCAL_TZ = datetime.timezone(datetime.timedelta(hours=TZ_OFFSET_HOURS))
ENABLE_MEMBERS = os.getenv("ENABLE_MEMBERS", "false").lower() in ("1", "true", "yes")
GUILD_ID = os.getenv("GUILD_ID", "").strip()
# The boss needs both this name and this role; the name alone is an impostor.
BOSS_NAME = os.getenv("BOSS_NAME", "BIG BOI")
BOSS_ROLE = os.getenv("BOSS_ROLE", "Big Boi")

# --- Voice ------------------------------------------------------------------
JOIN_SOUND = os.getenv("JOIN_SOUND", "sounds/join.mp3")
KURU_SOUND = os.getenv("KURU_SOUND", "sounds/kuru.mp3")
FFMPEG_PATH = os.getenv("FFMPEG_PATH", "ffmpeg")

# Voice engine for spoken replies: off, voicevox (Japanese), edge or fish (Thai).
TTS_ENGINE = os.getenv("TTS_ENGINE", "off").strip().lower()
# Only synthesize the first N characters (keeps CPU synthesis fast).
TTS_MAX_CHARS = int(os.getenv("TTS_MAX_CHARS", "200"))

# --- VOICEVOX (Japanese text-to-speech) -------------------------------------
# URL of the VOICEVOX ENGINE (run it via Docker). If the bot runs on the same
# machine as the engine, localhost is correct.
VOICEVOX_URL = os.getenv("VOICEVOX_URL", "http://localhost:50021")
# Speaker/style id. Find it with: GET /speakers (e.g. 3 = ずんだもん ノーマル).
VOICEVOX_SPEAKER = int(os.getenv("VOICEVOX_SPEAKER", "3"))

# --- Edge TTS (online voices; the default is multilingual) ------------------
EDGE_VOICE = os.getenv("EDGE_VOICE", "en-US-EmmaMultilingualNeural")

# --- Fish Audio (expressive voices) -----------------------------------------
FISH_API_KEY = os.getenv("FISH_API_KEY", "")
# Clip of the voice to copy; needs a .txt next to it with the words spoken in it.
FISH_VOICE = os.getenv("FISH_VOICE", "sounds/fish_voice.mp3")
# Semitones to raise (or lower, if negative) the voice; 0 = unchanged.
FISH_PITCH = float(os.getenv("FISH_PITCH", "0"))
# Whether the bot may sound shy after someone flirts several times in a row.
FISH_SHY = os.getenv("FISH_SHY", "false").lower() in ("1", "true", "yes")

# --- Prompt / notes ---------------------------------------------------------
SYSTEM_PROMPT = os.environ["SYSTEM_PROMPT"]  # required: the bot's personality

# For TTS_ENGINE=voicevox, added ONLY when the bot is in a voice channel: it asks
# the model to also provide a Japanese spoken version (read aloud by VOICEVOX)
# while the visible text stays in the user's language.
VOICE_VOX_SAY_NOTE = (
    "\n\nYou are currently in a voice channel. You MUST add a Japanese SPOKEN version of your reply at the end. "
    "Translate your ENTIRE reply into natural, casual Japanese that conveys the SAME meaning"
    "Do NOT shorten the reply into a single short phrase.\n"
    "You MUST also include an Emotion ID that matches the mood/tone of your reply.\n"
    "Available IDs: 20(Normal), 78(Angry), 77(Sad/Crying), 66(Sexy).\n"
    "Format MUST be EXACTLY: [[SAY: <ID>|<Japanese_Text>]]\n"
    "Example: [[SAY: 78|もう、なんで準備しておかなかったの！コンビニでカッパ買ってから行きなよ、無理しないで！]]\n"
    "DO NOT output just [[SAY: text]] — the ID number and the '|' separator are MANDATORY. "
    "The Emotion ID MUST match the mood of your text (e.g. if you sound angry, use 78). "
    "DO NOT put emojis, English words, or symbols inside the [[SAY: ...]] block."
)

# For TTS_ENGINE=fish, added ONLY when the bot is in a voice channel: it asks
# the model to pick the tone of voice for its reply.
FISH_SAY_NOTE = (
    "\n\nYou are currently in a voice channel, so your reply will be spoken aloud. "
    "At the very end of your reply, add how a voice actor should say those exact "
    "words as [[SAY: <tone>]], using 1-3 English words. The tone must fit the words. "
    "Use \"smug\" for your usual self. When the moment calls for another emotion "
    "(annoyed, angry, excited, bored, gentle, ...), use that instead. "
    "Example: [[SAY: annoyed, sarcastic]]"
)

# Added after FISH_SAY_NOTE only when FISH_SHY is on.
FISH_SHY_NOTE = (
    "\n\nShyness is rare. Use a shy tone only when the same person has flirted with "
    "you in at least 3 messages in a row, counting this one: exactly [[SAY: shy]] if "
    "that person is BIG BOI, or exactly [[SAY: flustered, defensive]] for anyone else. "
    "A single compliment is not enough."
)

# Appended to the system prompt: explains the "Name:" labeling + fact tags.
MEMORY_NOTE = (
    "\n\nEach message in the history is prefixed with the speaker's Discord name "
    "(for example 'Alice: hello'). Remember who said what, and decide for yourself "
    "whether earlier information is relevant to the current question."
    "\n\nYou also have a long-term fact memory that is always visible to you below. "
    "To save a durable fact, output a tag like [[REMEMBER key = value]] "
    "(e.g. [[REMEMBER Alice's name = Bob]]). Reusing the same key overwrites the old "
    "value. To delete a fact, output [[FORGET key]]. Only remember durable, useful "
    "facts (names, preferences, important details) — not small talk. These tags are "
    "hidden from the user, so also reply normally in your message."
    "\n\nIf a message is unclear, ask a short, friendly clarifying question instead of "
    "only saying you don't understand."
)

# Tags the model may emit to manage its fact memory.
REMEMBER_RE = re.compile(r"\[\[\s*REMEMBER\s+(.+?)\s*=\s*(.+?)\s*\]\]", re.IGNORECASE | re.DOTALL)
FORGET_RE = re.compile(r"\[\[\s*FORGET\s+(.+?)\s*\]\]", re.IGNORECASE | re.DOTALL)
# The Japanese spoken version for TTS (kept out of the visible text).
SAY_RE = re.compile(r"\[\[\s*SAY:\s*(.+?)\s*\]\]", re.IGNORECASE | re.DOTALL)

# Discord hard-limits a single message to 2000 characters.
DISCORD_MESSAGE_LIMIT = 2000

# Shared logger name used across all modules.
LOGGER_NAME = "discord-ai-bot"
