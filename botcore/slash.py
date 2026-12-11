"""All slash (/) commands, plus their pure-Python helpers.

Call register(client) once (from setup_hook) to attach every command to the
bot's command tree. To add a new command, define it inside register() with an
@tree.command(...) decorator — nothing else needs to change.
"""

import logging
import random

import discord
from discord import app_commands

from . import config, dcutils, memory, sounds

log = logging.getLogger(config.LOGGER_NAME)

# ---------------------------------------------------------------------------
# Pure-Python command logic (no AI, no Discord objects) — easy to unit test.
# ---------------------------------------------------------------------------
def cmd_pick(arg: str) -> str:
    options = [o.strip() for o in (arg.split(",") if "," in arg else arg.split())]
    options = [o for o in options if o]
    if len(options) < 2:
        return "ใส่ตัวเลือกอย่างน้อย 2 อันนะ เช่น `กิน นอน เที่ยว`"
    return f"🎯 ฉันเลือก: **{random.choice(options)}**"


HELP_TEXT = (
    "**สิ่งที่ฉันทำได้:**\n"
    "• พิมพ์ @ฉัน ตามด้วยข้อความ — คุยกันได้เลย 💬\n"
    "• `/remember` — สั่งให้ฉันจำ (ทับของเก่า)\n"
    "• `/forget` — ลบสิ่งที่ฉันจำไว้\n"
    "• `/facts` — ดูว่าฉันจำอะไรไว้บ้าง\n"
    "• `/pick` — สุ่มเลือกให้ 🎯\n"
    "• `/roles` / `/members` — ดูบทบาท/สมาชิก 👥\n"
    "• `/whoami` — เช็กบทบาทของตัวเอง\n"
    "• `/join` / `/leave` — เข้า/ออกช่องเสียง 🔊\n"
    "• `/kuru` — เล่นเสียง kuru 🔊\n"
    "• `/help` — แสดงเมนูนี้"
)


# ---------------------------------------------------------------------------
# Voice helpers shared by /join and /kuru.
# ---------------------------------------------------------------------------
def _caller_channel(interaction: discord.Interaction):
    """The voice channel the caller is in, or None."""
    voice_state = getattr(interaction.user, "voice", None)
    return voice_state.channel if voice_state else None


async def _connect(interaction: discord.Interaction, channel, fail_text: str) -> bool:
    """Join or move to `channel`. On failure, tell the caller and return False."""
    existing = interaction.guild.voice_client
    try:
        if existing is not None:
            await existing.move_to(channel)
        else:
            await channel.connect()
        return True
    except discord.Forbidden:
        fail_text = "ฉันไม่มีสิทธิ์เข้าช่องนี้ (ต้องมี Connect + Speak)"
    except Exception:
        log.exception("Failed to join voice channel")
    await interaction.followup.send(fail_text, ephemeral=True)
    return False


# ---------------------------------------------------------------------------
# Registration: attach every command to the bot's command tree.
# ---------------------------------------------------------------------------
def register(client: discord.Client) -> None:
    tree = client.tree

    @tree.command(name="help", description="แสดงเมนูคำสั่งทั้งหมด")
    async def slash_help(interaction: discord.Interaction):
        await interaction.response.send_message(HELP_TEXT, ephemeral=True)

    @tree.command(name="pick", description="สุ่มเลือกจากรายการ")
    @app_commands.describe(options="ตัวเลือกคั่นด้วยเว้นวรรคหรือจุลภาค เช่น กิน นอน เที่ยว")
    async def slash_pick(interaction: discord.Interaction, options: str):
        await interaction.response.send_message(cmd_pick(options))

    @tree.command(name="remember", description="สั่งให้บอทจำข้อมูล (ทับของเก่า)")
    @app_commands.describe(key="หัวข้อ เช่น รหัสลับ", value="ค่า เช่น 2547")
    async def slash_remember(interaction: discord.Interaction, key: str, value: str):
        memory.set_fact(key.strip(), value.strip())
        await interaction.response.send_message(f"จำแล้ว ✅  {key.strip()} = {value.strip()}")

    @tree.command(name="forget", description="ลบข้อมูลที่บอทจำไว้")
    @app_commands.describe(key="หัวข้อที่จะลบ")
    async def slash_forget(interaction: discord.Interaction, key: str):
        memory.delete_fact(key.strip())
        await interaction.response.send_message(f"ลบแล้ว 🗑️  {key.strip()}")

    @tree.command(name="facts", description="ดูข้อมูลที่บอทจำไว้ทั้งหมด")
    async def slash_facts(interaction: discord.Interaction):
        facts = memory.all_facts()
        if not facts:
            await interaction.response.send_message("ฉันยังไม่ได้จำอะไรไว้เลย", ephemeral=True)
            return
        listing = "\n".join(f"• {k}: {v}" for k, v in facts)
        await dcutils.send_interaction(interaction, "**สิ่งที่ฉันจำไว้:**\n" + listing, ephemeral=True)

    @tree.command(name="roles", description="ดูรายชื่อบทบาททั้งหมด")
    async def slash_roles(interaction: discord.Interaction):
        if not config.ENABLE_MEMBERS or interaction.guild is None:
            await interaction.response.send_message(
                "ยังเข้าถึง role ไม่ได้ — ต้องตั้ง `ENABLE_MEMBERS=true` และเปิด SERVER MEMBERS INTENT",
                ephemeral=True,
            )
            return
        roles = [r.name for r in interaction.guild.roles if r.name != "@everyone"]
        await interaction.response.send_message("**Roles:** " + (", ".join(roles) or "(ไม่มี)"))

    @tree.command(name="members", description="ดูรายชื่อสมาชิก")
    async def slash_members(interaction: discord.Interaction):
        if not config.ENABLE_MEMBERS or interaction.guild is None:
            await interaction.response.send_message(
                "ยังเข้าถึงรายชื่อสมาชิกไม่ได้ — ต้องตั้ง `ENABLE_MEMBERS=true` และเปิด SERVER MEMBERS INTENT",
                ephemeral=True,
            )
            return
        names = [m.display_name for m in interaction.guild.members if not m.bot]
        await dcutils.send_interaction(interaction, "**Members:** " + (", ".join(names) or "(ไม่มี)"))

    @tree.command(name="whoami", description="เช็กบทบาทของตัวเอง")
    async def slash_whoami(interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message("ใช้ในเซิร์ฟเวอร์เท่านั้นนะ", ephemeral=True)
            return
        my_roles = [r.name for r in interaction.user.roles if r.name != "@everyone"]
        await interaction.response.send_message(
            f"**{interaction.user.display_name}** มีบทบาท: "
            + (", ".join(my_roles) or "(ไม่มีบทบาทพิเศษ)"),
            ephemeral=True,
        )

    @tree.command(name="join", description="ให้บอทเข้าช่องเสียงที่คุณอยู่ แล้วเล่นเสียงทักทาย")
    async def slash_join(interaction: discord.Interaction):
        # Connecting to voice can take several seconds; defer so the interaction
        # token doesn't expire (Discord requires a response within 3s).
        await interaction.response.defer()
        channel = _caller_channel(interaction)
        if interaction.guild is None or channel is None:
            await interaction.followup.send("เข้าช่องเสียงก่อนนะ แล้วค่อยเรียกฉัน 🔊", ephemeral=True)
            return
        existing = interaction.guild.voice_client
        # Already in the same channel? Do nothing (guards against /join spam).
        if existing is not None and existing.channel == channel:
            await interaction.followup.send("ฉันอยู่ในช่องนี้อยู่แล้วนะ 🔊", ephemeral=True)
            return
        if not await _connect(interaction, channel, "เข้าช่องเสียงไม่สำเร็จ ลองใหม่นะ"):
            return
        note = sounds.play_sound(interaction.guild.voice_client, config.JOIN_SOUND)
        await interaction.followup.send(f"เข้าช่อง **{channel.name}** แล้ว 🔊{note}")

    @tree.command(name="leave", description="ให้บอทออกจากช่องเสียง")
    async def slash_leave(interaction: discord.Interaction):
        voice_client = interaction.guild.voice_client if interaction.guild else None
        if voice_client is None:
            await interaction.response.send_message("ฉันไม่ได้อยู่ในช่องเสียงนะ", ephemeral=True)
            return
        await voice_client.disconnect()
        await interaction.response.send_message("ออกจากช่องเสียงแล้ว 👋")

    @tree.command(name="kuru", description="เล่นเสียง kuru 🔊")
    async def slash_kuru(interaction: discord.Interaction):
        await interaction.response.defer()  # joining voice can take >3s
        if interaction.guild is None:
            await interaction.followup.send("ใช้ในเซิร์ฟเวอร์เท่านั้นนะ", ephemeral=True)
            return
        # Not in voice yet? Join the caller's channel first.
        if interaction.guild.voice_client is None:
            channel = _caller_channel(interaction)
            if channel is None:
                await interaction.followup.send("เข้าช่องเสียงก่อน หรือเรียก /join นะ", ephemeral=True)
                return
            if not await _connect(interaction, channel, "เข้าช่องเสียงไม่สำเร็จ"):
                return
        note = sounds.play_sound(interaction.guild.voice_client, config.KURU_SOUND)
        await interaction.followup.send(f"kuru~ 🔊{note}")
