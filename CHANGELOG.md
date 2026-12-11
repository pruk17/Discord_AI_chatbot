# Changelog

Current version: **1.1**

## 1.1 - 2026-12-11

### Old and new

| Area | 1.0 | 1.1 |
|------|-----|-----|
| Voice engine | VOICEVOX only | VOICEVOX, Edge or Fish Audio, chosen with `TTS_ENGINE` |
| Spoken language | Japanese | Japanese, or the language of the reply (such as Thai) |
| Emotions | 4 VOICEVOX presets | Also free wording with Fish Audio, such as `angry, annoyed` |
| Voice on/off | `TTS_ENABLED`, on by default | `TTS_ENGINE`, off by default |
| Switching models | Only when a model returned an error | Also when it is silent, unreachable or sends no answer |
| Default models | List written in the code | Set in `.env`; the code falls back to `openrouter/free` |
| Longest reply | 1024 tokens | 2048 tokens |
| Personality | Had a fallback in the code | `SYSTEM_PROMPT` in `.env` is required |
| Testing | Only on Discord | Also locally, without Discord |
| README | Thai | English |

### Added

- **Voice engines** in `botcore/voices/`, one file each. A new engine needs only a new file there.
- **Fish Audio voice** that copies a sample clip and speaks with emotion.
  - `FISH_PITCH` raises or lowers the voice.
  - `FISH_SHY` lets it sound shy after someone flirts several times in a row.
- **Edge voice**, which needs no key.
- **Server owner check** (for example, BIG BOI), by name and role.
- **`MODEL_SWITCH_SECONDS`**: how long to wait before switching models. A model that has started responding is never cut off.
- **`test_local.py`**: 43 automated tests, plus `chat` and `voice` modes with the options `bigboi`, `impostor` and `shy`.
- **`CHANGELOG.md`**: this file.

### Changed

- The out-of-quota message now matches the bot's personality.
- Emoji and Markdown are no longer read aloud by the Edge and Fish Audio voices.
- Reasoning models no longer show their thinking in replies.
- Simplified error handling, database access and voice playback code.

### Fixed

- If a model's thinking leaked into its answer, the bot could speak the prompt's example instead of the reply.

### Removed

- The `/roll` and `/calc` commands.
- The `TTS_ENABLED` setting.

### Upgrading from 1.0

1. Install the new dependencies: `pip install -r requirements.txt`
2. Make sure `SYSTEM_PROMPT` is in `.env`; the bot will not start without it.
3. Replace `TTS_ENABLED` with `TTS_ENGINE`. To keep the old voice, use `TTS_ENGINE=voicevox`.
4. Set `OPENROUTER_MODEL` if it is missing; otherwise only `openrouter/free` is used.
5. Give the server owner the role named in `BOSS_ROLE`.

## 1.0

The first version: AI chat through OpenRouter, shared memory and facts, `/` commands, and Japanese speech with VOICEVOX.
