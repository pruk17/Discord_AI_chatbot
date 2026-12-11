# Discord AI Chatbot

**Version 1.1** · see [CHANGELOG.md](CHANGELOG.md) for what changed

A Discord bot that chats through AI models on **OpenRouter**, written in Python with discord.py.
Mention the bot in a server and it replies in the channel. In a voice channel, it can also speak.

- Permanent memory (SQLite): recent conversation plus saved facts
- Several AI models, with automatic switching when one is busy or silent
- Spoken replies through a choice of voice engines, with emotions
- Server owner check (for example, BIG BOI)
- A test tool that runs everything without Discord

---

## Project layout

| File | Purpose |
|------|---------|
| `bot.py` | Entry point: Discord events, command sync, startup |
| `botcore/config.py` | Loads `.env`; all settings and prompts |
| `botcore/ai.py` | Calls OpenRouter and switches models |
| `botcore/memory.py` | Chat history and facts (SQLite) |
| `botcore/slash.py` | All `/` commands |
| `botcore/dcutils.py` | Discord helpers: message splitting, owner check |
| `botcore/sounds.py` | Plays audio in voice channels |
| `botcore/tts.py` | Speaks replies with the chosen voice engine |
| `botcore/voices/` | Voice engines, one file each, plus `clean.py` (text clean-up) |
| `sounds/` | Sound effects, and the voice sample `fish` copies |
| `test_local.py` | Tests and a terminal chat, without Discord |
| `.env.example` | Settings template; copy it to `.env` |
| `discord-ai-bot.service` | systemd template for a Raspberry Pi |

`chat_history.db` is created on the first run. `.env` and `*.db` are never committed.

---

## Setup

### 1. Create the Discord bot

1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and choose **New Application**.
2. **Bot** page: press **Reset Token** and copy the token into `.env`.
3. **Bot** page, *Privileged Gateway Intents*:
   - **Message Content Intent**: required.
   - **Server Members Intent**: only if `ENABLE_MEMBERS=true`.
4. **OAuth2 > URL Generator**:
   - Scopes: `bot` and `applications.commands`
   - Permissions: `View Channels`, `Send Messages`, `Read Message History`, plus `Connect` and `Speak` for voice
5. Open the generated URL and invite the bot to your server.

### 2. Get the API keys

| Key | Where | Needed for |
|-----|-------|------------|
| `OPENROUTER_API_KEY` | [openrouter.ai](https://openrouter.ai/) > Keys | Chat (required) |
| `FISH_API_KEY` | [fish.audio](https://fish.audio/) > Developers | Only `TTS_ENGINE=fish` |

### 3. Install and run (Windows)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Fill in `.env`, then start the bot:

```powershell
.venv\Scripts\python bot.py
```

It is ready when the log shows `Bot is online`. Press **Ctrl + C** to stop.

Voice also needs **FFmpeg** (`winget install Gyan.FFmpeg`, then reopen PowerShell).

---

## Using the bot

Mention it to chat, for example `@Officer hello`. Commands:

| Command | What it does |
|---------|--------------|
| `/help` | Show the command menu |
| `/remember key value` | Save a fact (replaces the old value) |
| `/forget key` | Delete a fact |
| `/facts` | List saved facts |
| `/pick` | Choose randomly from a list |
| `/roles`, `/members` | List roles or members (needs `ENABLE_MEMBERS=true`) |
| `/whoami` | Show your own roles |
| `/join`, `/leave` | Join or leave your voice channel |
| `/kuru` | Play the kuru sound |

Commands do not use AI, so they work even when the AI quota is used up.

### Memory

| Layer | Stores | Sent to the AI |
|-------|--------|----------------|
| History | Recent messages and who said them | The last `HISTORY_LIMIT` messages |
| Facts | `key = value` pairs | Every time |

Memory is shared by every channel and survives restarts. To erase it, stop the bot and delete `chat_history.db`.

---

## Voice engines

Set `TTS_ENGINE` in `.env`. The bot speaks only while it is in a voice channel.

| Engine | Language | Emotions | Needs |
|--------|----------|----------|-------|
| `off` | - | - | - |
| `voicevox` | Japanese | 4 presets | A running VOICEVOX ENGINE |
| `edge` | Thai and others | No | Internet |
| `fish` | Thai and others | Free wording, e.g. `[angry, annoyed]` | Internet and `FISH_API_KEY` |

`fish` copies the voice in `FISH_VOICE`. Next to the clip there must be a `.txt` file with the same
name, containing the exact words spoken in it.

To add an engine, create a module in `botcore/voices/` and list it in `ENGINES` (see `botcore/voices/__init__.py`).

---

## Testing without Discord

| Command | What it does |
|---------|--------------|
| `python test_local.py` | Automated tests: fake AI, offline, no quota used |
| `python test_local.py chat` | Chat with the real AI in the terminal |
| `python test_local.py voice` | Same, and hear the replies |

Options for `chat` and `voice`:

| Option | Effect |
|--------|--------|
| `bigboi` | Talk as the server owner (otherwise as an ordinary user) |
| `impostor` | Talk as someone using the owner's name without the role |
| `shy` | Let the `fish` voice sound shy after repeated flirting |

```powershell
.venv\Scripts\python test_local.py voice bigboi shy
```

Tests use a temporary database, so the bot's real memory is never touched.

---

## Settings (`.env`)

| Variable | Purpose | Default |
|----------|---------|---------|
| `DISCORD_BOT_TOKEN` | Bot token | **required** |
| `OPENROUTER_API_KEY` | OpenRouter key | **required** |
| `SYSTEM_PROMPT` | The bot's personality and rules | **required** |
| `OPENROUTER_MODEL` | Models to try, in order, separated by commas | `openrouter/free` |
| `MODEL_SWITCH_SECONDS` | Wait before switching from a silent or busy model | `2.5` |
| `TEMPERATURE` | Randomness; 0.5-0.7 keeps a steady character | `0.6` |
| `MAX_TOKENS` | Longest reply | `2048` |
| `HISTORY_LIMIT` | Messages remembered | `10` |
| `USER_COOLDOWN_SECONDS` | Wait between one user's messages | `5` |
| `TZ_OFFSET_HOURS` | Hours from UTC (Thailand = 7) | `7` |
| `HISTORY_DB` | Memory file | `chat_history.db` |
| `ENABLE_MEMBERS` | Read members and roles (needs the intent) | `false` |
| `GUILD_ID` | Register commands in this server only, instantly | empty = all servers, up to ~1 hour |
| `BOSS_NAME` | The server owner's display name | `BIG BOI` |
| `BOSS_ROLE` | Role the owner must also have (exact spelling) | `Big Boi` |
| `JOIN_SOUND` | Sound for `/join` | `sounds/join.mp3` |
| `KURU_SOUND` | Sound for `/kuru` | `sounds/kuru.mp3` |
| `FFMPEG_PATH` | FFmpeg location | `ffmpeg` |
| `TTS_ENGINE` | `off`, `voicevox`, `edge` or `fish` | `off` |
| `TTS_MAX_CHARS` | Longest text spoken | `200` |
| `VOICEVOX_URL` | VOICEVOX ENGINE address | `http://localhost:50021` |
| `VOICEVOX_SPEAKER` | VOICEVOX voice id | `3` |
| `EDGE_VOICE` | Edge voice name | `en-US-EmmaMultilingualNeural` |
| `FISH_API_KEY` | Fish Audio key | empty |
| `FISH_VOICE` | Voice sample to copy | `sounds/fish_voice.mp3` |
| `FISH_PITCH` | Semitones higher (or lower, if negative) | `0` |
| `FISH_SHY` | Allow a shy voice after repeated flirting | `false` |

---

## Cost and limits

- **Free OpenRouter models**: 50 requests per day (1,000 after buying 10 credits), reset at 00:00 UTC (07:00 in Thailand).
- **Fish Audio**: the bot uses `s3-pro-free`, which is free under fair-use limits and separate from the OpenRouter quota.
- The bot replies only when mentioned and has a per-user cooldown, which limits usage.

## Privacy

Messages, display names, recent history and facts are sent to OpenRouter and the model's provider.
With `edge` or `fish`, the bot's spoken replies are also sent to that service.

---

## Running 24/7 on a Raspberry Pi

```bash
sudo apt update && sudo apt install -y python3 python3-venv git ffmpeg
cd <project folder>
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env
venv/bin/python bot.py
```

Once it works, press Ctrl + C, correct the user and paths in `discord-ai-bot.service`, then:

```bash
sudo cp discord-ai-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now discord-ai-bot
```

| Task | Command |
|------|---------|
| Status | `systemctl status discord-ai-bot` |
| Live log | `journalctl -u discord-ai-bot -f` |
| Restart after an update | `sudo systemctl restart discord-ai-bot` |
| Stop | `sudo systemctl stop discord-ai-bot` |

If FFmpeg lacks the `rubberband` filter, `FISH_PITCH` is ignored and the normal voice is used.
