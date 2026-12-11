"""Test the bot's interactions without connecting to Discord.

    python test_local.py          automated tests (fake AI, offline, no quota used)
    python test_local.py chat     talk to the real AI in the terminal
    python test_local.py voice    same as chat, and hear replies (TTS_ENGINE in .env)

Options to add after chat or voice, e.g. "voice bigboi shy":
    bigboi    talk as BIG BOI (otherwise as an ordinary user)
    impostor  talk as someone who uses BIG BOI's name but lacks the role
    shy       let the fish voice sound shy after repeated flirting (otherwise off)

Every mode sends fake messages through the real bot.on_message() and uses a
temporary database, so chat_history.db is never touched.
"""

import asyncio
import contextlib
import importlib
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

MODE = sys.argv[1] if len(sys.argv) > 1 else "test"
OPTIONS = sys.argv[2:]

# These must be set before importing the bot; .env does not override them.
_tmp = tempfile.TemporaryDirectory(prefix="bot_test_", ignore_cleanup_errors=True)
os.environ["HISTORY_DB"] = os.path.join(_tmp.name, "test.db")
os.environ["DISCORD_BOT_TOKEN"] = "unused-in-local-tests"
os.environ["FISH_SHY"] = "true" if "shy" in OPTIONS else "false"
if MODE == "test":
    os.environ["OPENROUTER_API_KEY"] = "unused-in-local-tests"

import discord
import httpx
import msgpack
from openai import APIConnectionError, APIStatusError

import bot
from botcore import ai, config, dcutils, memory, slash, tts, voices
from botcore.voices.clean import speakable

BOT_USER = SimpleNamespace(id=999)
bot.client._connection.user = BOT_USER  # pretend we are logged in


# ---------------------------------------------------------------------------
# Fake Discord objects.
# ---------------------------------------------------------------------------
class FakeVoice:
    """Stands in for a voice connection; can play through the speakers."""

    def __init__(self, audible=False):
        self.audible = audible
        self.played = []  # audio bytes of everything "spoken"

    def is_playing(self):
        return False

    def play(self, source):
        audio = source.read()
        self.played.append(audio)
        if self.audible:
            subprocess.run(["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", "-i", "-"],
                           input=audio)


class FakeChannel:
    @contextlib.asynccontextmanager
    async def typing(self):
        yield


class FakeMessage:
    def __init__(self, text, mention=True, author_id=1, author_bot=False, voice=None,
                 name="Tester", roles=()):
        self.content = f"<@{BOT_USER.id}> {text}" if mention else text
        self.mentions = [BOT_USER] if mention else []
        self.author = SimpleNamespace(id=author_id, bot=author_bot, display_name=name,
                                      roles=[SimpleNamespace(name=role) for role in roles])
        self.channel = FakeChannel()
        self.guild = SimpleNamespace(name="Test server", roles=[], members=[], voice_client=voice)
        self.replies = []

    async def reply(self, text, mention_author=False):
        self.replies.append(text)


async def send(text, **kwargs):
    """Send one fake message to the bot and return its replies."""
    message = FakeMessage(text, **kwargs)
    # Hand the audio straight to FakeVoice instead of starting FFmpeg.
    with mock.patch.object(discord, "FFmpegPCMAudio", lambda source, **kw: source):
        await bot.on_message(message)
    return message.replies


# ---------------------------------------------------------------------------
# Fake OpenRouter.
# ---------------------------------------------------------------------------
class FakeAI:
    """Returns scripted outputs in order: a string, an exception, None (no choices),
    or a (seconds until it responds, seconds it thinks, string) tuple."""

    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        output = self.outputs.pop(0)
        think = 0
        if isinstance(output, tuple):
            start, think, output = output
            await asyncio.sleep(start)
        if isinstance(output, Exception):
            raise output
        return self._stream(output, think)

    async def _stream(self, text, think):
        await asyncio.sleep(think)
        if text is not None:
            middle = len(text) // 2
            for part in (text[:middle], text[middle:]):
                delta = SimpleNamespace(content=part)
                yield SimpleNamespace(choices=[SimpleNamespace(delta=delta)], usage=None)
        yield SimpleNamespace(choices=[], usage=None)  # the final usage-only chunk


def api_error(status, text="error"):
    request = httpx.Request("POST", "http://fake")
    return APIStatusError(text, response=httpx.Response(status, request=request), body=None)


# ---------------------------------------------------------------------------
# Automated tests.
# ---------------------------------------------------------------------------
class BotTestCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        if os.path.exists(config.DB_PATH):
            os.remove(config.DB_PATH)
        memory.init_db()
        memory.shared_history.clear()
        bot.last_request_time.clear()
        for name, value in {
            "MODELS": ["model-a", "model-b"], "USER_COOLDOWN_SECONDS": 0.0,
            "MODEL_SWITCH_SECONDS": 0.05,
            "TTS_MAX_CHARS": 200, "VOICEVOX_SPEAKER": 20,
        }.items():
            self.patch(config, name, value)
        # Nothing may reach the network: engines are always faked.
        self.use_engine("voicevox")
        self.request = self.patch(voices.engine, "_request", mock.AsyncMock(return_value=b"WAV"))

    def use_engine(self, name):
        self.patch(voices, "engine", voices.load(name))

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def fake_ai(self, *outputs):
        return self.patch(ai, "client", FakeAI(*outputs))


class TextTests(BotTestCase):
    async def test_replies_when_mentioned(self):
        fake = self.fake_ai("hello!")
        self.assertEqual(await send("hi"), ["hello!"])
        # The mention is stripped and the speaker's name is added.
        self.assertEqual(fake.calls[0]["messages"][-1]["content"], "Tester: hi")

    async def test_ignores_message_without_mention(self):
        fake = self.fake_ai()
        self.assertEqual(await send("hi", mention=False), [])
        self.assertEqual(fake.calls, [])

    async def test_ignores_other_bots(self):
        fake = self.fake_ai()
        self.assertEqual(await send("hi", author_bot=True), [])
        self.assertEqual(fake.calls, [])

    async def test_empty_mention_gets_greeting_without_ai(self):
        fake = self.fake_ai()
        self.assertEqual(len(await send("")), 1)
        self.assertEqual(fake.calls, [])

    async def test_cooldown_is_per_user(self):
        config.USER_COOLDOWN_SECONDS = 60.0
        fake = self.fake_ai("one", "two")
        await send("a", author_id=1)
        self.assertIn("wait", (await send("b", author_id=1))[0])
        self.assertEqual(await send("c", author_id=2), ["two"])
        self.assertEqual(len(fake.calls), 2)

    async def test_long_reply_is_split(self):
        self.fake_ai("x" * 4500)
        self.assertEqual([len(r) for r in await send("hi")], [2000, 2000, 500])

    async def test_blank_model_output(self):
        self.fake_ai("")
        self.assertEqual(await send("hi"), ["..."])


SLEEPING = "😴"  # only in the daily-quota message


class FallbackTests(BotTestCase):
    async def test_busy_model_falls_back(self):
        fake = self.fake_ai(api_error(429), "from b")
        self.assertEqual(await send("hi"), ["from b"])
        self.assertEqual([c["model"] for c in fake.calls], ["model-a", "model-b"])

    async def test_no_choices_falls_back(self):
        self.fake_ai(None, "from b")
        self.assertEqual(await send("hi"), ["from b"])

    async def test_silent_model_falls_back(self):
        self.fake_ai((5, 0, "too late"), "from b")
        self.assertEqual(await send("hi"), ["from b"])

    async def test_thinking_model_is_not_cut_off(self):
        fake = self.fake_ai((0, 0.3, "thoughtful reply"), "from b")
        self.assertEqual(await send("hi"), ["thoughtful reply"])
        self.assertEqual(len(fake.calls), 1)

    async def test_last_model_may_start_late(self):
        self.fake_ai(api_error(429), (0.3, 0, "late reply"))
        self.assertEqual(await send("hi"), ["late reply"])

    async def test_pauses_only_between_busy_models(self):
        sleep = self.patch(ai.asyncio, "sleep", mock.AsyncMock())
        self.fake_ai(api_error(429), api_error(429))
        await send("hi")
        sleep.assert_awaited_once_with(config.MODEL_SWITCH_SECONDS)

    async def test_connection_error_falls_back(self):
        request = httpx.Request("POST", "http://fake")
        self.fake_ai(APIConnectionError(request=request), "from b")
        self.assertEqual(await send("hi"), ["from b"])

    async def test_daily_quota_message(self):
        error = api_error(429, "free-models-per-day")
        self.fake_ai(error, error)
        self.assertIn(SLEEPING, (await send("hi"))[0])

    async def test_all_models_busy_message(self):
        self.fake_ai(api_error(429), api_error(429))
        replies = await send("hi")
        self.assertEqual(len(replies), 1)
        self.assertNotIn(SLEEPING, replies[0])

    async def test_server_error_shows_status(self):
        self.fake_ai(api_error(500), api_error(503))
        self.assertIn("503", (await send("hi"))[0])

    async def test_unexpected_error_still_replies(self):
        self.fake_ai(RuntimeError("boom"))
        replies = await send("hi")
        self.assertEqual(len(replies), 1)
        self.assertNotIn("boom", replies[0])


class MemoryTests(BotTestCase):
    async def test_previous_turn_is_sent_to_model(self):
        fake = self.fake_ai("one", "two")
        await send("first")
        await send("second")
        contents = [m["content"] for m in fake.calls[1]["messages"]]
        self.assertEqual(contents[1:], ["Tester: first", "one", "Tester: second"])

    async def test_history_survives_restart(self):
        self.fake_ai("one")
        await send("first")
        memory.shared_history.clear()
        memory.load_history()
        self.assertEqual([m["content"] for m in memory.shared_history], ["first", "one"])

    async def test_remember_overwrite_and_forget(self):
        fake = self.fake_ai("ok [[REMEMBER pet = cat]]", "ok [[REMEMBER pet = dog]]",
                            "bye [[FORGET pet]]")
        self.assertEqual(await send("1"), ["ok"])  # the tag is hidden
        await send("2")
        self.assertEqual(memory.all_facts(), [("pet", "dog")])
        await send("3")
        self.assertIn("- pet: dog", fake.calls[2]["messages"][0]["content"])
        self.assertEqual(memory.all_facts(), [])


class VoicevoxTests(BotTestCase):
    def requests(self):
        """The (text, voice id) of every request sent to VOICEVOX."""
        return [call.args[1:] for call in self.request.await_args_list]

    async def test_speaks_with_emotion_id(self):
        fake = self.fake_ai("hey! [[SAY: 78|JAPANESE]]")
        voice = FakeVoice()
        self.assertEqual(await send("hi", voice=voice), ["hey!"])  # the tag is hidden
        self.assertEqual(self.requests(), [("JAPANESE", 78)])
        self.assertEqual(voice.played, [b"WAV"])
        self.assertIn(config.VOICE_VOX_SAY_NOTE, fake.calls[0]["messages"][0]["content"])

    async def test_missing_id_uses_default_voice(self):
        self.fake_ai("hey [[SAY: JAPANESE]]")
        await send("hi", voice=FakeVoice())
        self.assertEqual(self.requests(), [("JAPANESE", 20)])

    async def test_unknown_id_retries_with_default_voice(self):
        error = httpx.HTTPStatusError("500", request=mock.Mock(), response=mock.Mock())
        self.request.side_effect = [error, b"WAV"]
        self.fake_ai("hey [[SAY: 9999|JAPANESE]]")
        voice = FakeVoice()
        await send("hi", voice=voice)
        self.assertEqual(self.requests(), [("JAPANESE", 9999), ("JAPANESE", 20)])
        self.assertEqual(voice.played, [b"WAV"])

    async def test_silent_outside_voice_channel(self):
        fake = self.fake_ai("hey [[SAY: 20|JAPANESE]]")
        self.assertEqual(await send("hi"), ["hey"])
        self.assertEqual(self.requests(), [])
        self.assertNotIn(config.VOICE_VOX_SAY_NOTE, fake.calls[0]["messages"][0]["content"])

    async def test_silent_when_model_omits_speech(self):
        self.fake_ai("hey")
        self.assertEqual(await send("hi", voice=FakeVoice()), ["hey"])
        self.assertEqual(self.requests(), [])

    async def test_engine_down_keeps_text_reply(self):
        self.request.side_effect = httpx.ConnectError("down")
        self.fake_ai("hey [[SAY: 20|JAPANESE]]")
        voice = FakeVoice()
        self.assertEqual(await send("hi", voice=voice), ["hey"])
        self.assertEqual(voice.played, [])

    async def test_long_speech_is_truncated(self):
        self.fake_ai("hey [[SAY: 20|" + "a" * 500 + "]]")
        await send("hi", voice=FakeVoice())
        self.assertLessEqual(len(self.requests()[0][0]), 200)


class EngineToggleTests(BotTestCase):
    async def test_off_never_speaks(self):
        self.use_engine("off")
        fake = self.fake_ai("hey [[SAY: 20|JAPANESE]]")
        voice = FakeVoice()
        self.assertEqual(await send("hi", voice=voice), ["hey"])
        self.assertEqual(voice.played, [])
        self.request.assert_not_awaited()
        self.assertNotIn(config.VOICE_VOX_SAY_NOTE, fake.calls[0]["messages"][0]["content"])

    async def test_edge_speaks_the_visible_reply(self):
        self.use_engine("edge")
        synth = self.patch(voices.engine, "synthesize", mock.AsyncMock(return_value=b"MP3"))
        fake = self.fake_ai("hello there")
        voice = FakeVoice()
        self.assertEqual(await send("hi", voice=voice), ["hello there"])
        synth.assert_awaited_once_with("hello there")
        self.assertEqual(voice.played, [b"MP3"])
        self.request.assert_not_awaited()  # VOICEVOX is not used
        self.assertNotIn(config.VOICE_VOX_SAY_NOTE, fake.calls[0]["messages"][0]["content"])

    async def test_fish_sends_text_and_voice_sample(self):
        self.use_engine("fish")
        self.patch(config, "FISH_PITCH", 0)
        post = self.patch(httpx.AsyncClient, "post", mock.AsyncMock(
            return_value=mock.Mock(content=b"MP3")))
        fake = self.fake_ai("**hello** \U0001f60f [[SAY: smug, teasing]]")
        voice = FakeVoice()
        self.assertEqual(await send("hi", voice=voice), ["**hello** \U0001f60f"])
        self.assertIn(config.FISH_SAY_NOTE, fake.calls[0]["messages"][0]["content"])
        body = msgpack.unpackb(post.await_args.kwargs["content"])
        self.assertEqual(body["text"], "[smug, teasing] hello")
        self.assertTrue(body["references"][0]["audio"])
        self.assertTrue(body["references"][0]["text"])
        self.assertEqual(voice.played, [b"MP3"])

    def test_fish_is_shy_only_when_switched_on(self):
        fish = voices.load("fish")
        self.addCleanup(importlib.reload, fish)
        for switch in (False, True):
            with mock.patch.object(config, "FISH_SHY", switch):
                importlib.reload(fish)
            self.assertEqual(config.FISH_SHY_NOTE in fish.SAY_NOTE, switch)

    async def test_fish_changes_the_pitch(self):
        clip = Path(config.FISH_VOICE).read_bytes()
        fish = voices.load("fish")
        self.assertEqual(await fish.shift_pitch(clip, 0), clip)
        self.assertNotIn(await fish.shift_pitch(clip, 1), (b"", clip))

    async def test_fish_still_speaks_if_the_pitch_fails(self):
        self.assertEqual(await voices.load("fish").shift_pitch(b"not audio", 1), b"not audio")

    def test_fish_speaks_without_a_tone(self):
        fish = voices.load("fish")
        self.assertEqual(fish.script("hello", None), "hello")
        self.assertIsNone(fish.script("\U0001f60f", "smug"))

    def test_emoji_and_markdown_are_not_spoken(self):
        thai = "\u0e17\u0e35\u0e48\u0e19\u0e35\u0e48"  # vowels and tone marks must survive
        self.assertEqual(speakable(f"**{thai}** \U0001f60f"), thai)
        self.assertIsNone(speakable("\U0001f60f"))

    def test_unknown_engine_is_rejected(self):
        with self.assertRaises(ValueError):
            voices.load("typo")


class BossTests(BotTestCase):
    async def name_shown_to_ai(self, name, roles=()):
        fake = self.fake_ai("ok")
        await send("hi", name=name, roles=roles)
        return fake.calls[0]["messages"][-1]["content"].removesuffix(": hi")

    async def test_boss_needs_the_name_and_the_role(self):
        self.assertEqual(await self.name_shown_to_ai("BIG BOI", ["Friends", "Big Boi"]), "BIG BOI")

    async def test_name_without_the_role_is_an_impostor(self):
        for name in ("BIG BOI", "bigboi", "Big_Boi!", "The BIG BOI", "\uff22\uff29\uff27 BOI"):
            self.assertEqual(await self.name_shown_to_ai(name, ["Friends"]), f"{name} (impostor)")

    async def test_role_without_the_name_is_ordinary(self):
        self.assertEqual(await self.name_shown_to_ai("Alice", ["Big Boi"]), "Alice")

    def test_boss_cannot_be_checked_in_a_dm(self):
        user = SimpleNamespace(display_name="BIG BOI")  # no roles outside a server
        self.assertEqual(dcutils.speaker_name(user), "BIG BOI (impostor)")


class CommandTests(unittest.TestCase):
    def test_pick(self):
        with mock.patch.object(slash.random, "choice", lambda options: options[-1]):
            self.assertIn("**b**", slash.cmd_pick("a, b"))

    def test_split_exact_limit(self):
        self.assertEqual(len(dcutils.split_message("x" * 2000)), 1)


# ---------------------------------------------------------------------------
# Interactive chat with the real AI.
# ---------------------------------------------------------------------------
async def chat(use_voice):
    voice = None
    if use_voice:
        if voices.engine is None:
            sys.exit("TTS_ENGINE is off in .env, so the bot would not speak.")
        if not shutil.which("ffplay"):
            sys.exit("Voice mode plays audio with ffplay, which comes with FFmpeg.")
        try:
            await voices.engine.synthesize("test")
        except Exception as exc:
            sys.exit(f"The {config.TTS_ENGINE} voice engine is not working: {str(exc)[:150] or repr(exc)}")
        voice = FakeVoice(audible=True)
    config.USER_COOLDOWN_SECONDS = 0.0

    speaker = {"name": "Tester"}
    if "impostor" in OPTIONS:
        speaker = {"name": config.BOSS_NAME}
    elif "bigboi" in OPTIONS:
        speaker = {"name": config.BOSS_NAME, "roles": [config.BOSS_ROLE]}
    print(f"Talking as {dcutils.speaker_name(FakeMessage('', **speaker).author)}. Shy voice: {'on' if config.FISH_SHY else 'off'}.")
    commands = {"/pick": slash.cmd_pick}
    print("Type a message. Commands: /pick /facts /exit")
    while True:
        try:
            text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        name, _, arg = text.partition(" ")
        if name == "/exit":
            break
        if name in commands:
            replies = [commands[name](arg)]
        elif name == "/facts":
            replies = [f"{k}: {v}" for k, v in memory.all_facts()] or ["(no facts)"]
        else:
            replies = None

        if replies is not None:
            print("Bot:", "\n".join(replies))
            continue

        # Show the reply as soon as it is ready, before any audio plays.
        async def show(message, reply, mention_author=False):
            print("Bot:", reply)

        speak = tts.speak

        async def show_speech(voice_client, speech):
            print("Says:", speech)
            await speak(voice_client, speech)

        with mock.patch.object(FakeMessage, "reply", show), \
                mock.patch.object(tts, "speak", show_speech):
            await send(text, voice=voice, **speaker)


def main():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    if MODE == "test":
        logging.disable(logging.CRITICAL)
        unittest.main(argv=sys.argv[:1], verbosity=2)
    elif MODE in ("chat", "voice") and set(OPTIONS) <= {"bigboi", "impostor", "shy"}:
        logging.getLogger().setLevel(logging.WARNING)
        asyncio.run(chat(MODE == "voice"))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
