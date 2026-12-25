import os
import discord
from discord.ext import commands

TOKEN = os.environ["DISCORD_BOT_TOKEN"]
GUILD_ID = int(os.environ["DISCORD_GUILD_ID"])

intents = discord.Intents.default()

class SO1KSBot(commands.Bot):
    async def setup_hook(self):
        await self.load_extension("bot.cogs.events")
        await self.load_extension("bot.cogs.status")

        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)

bot = SO1KSBot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    print(f"SO1KS Bot online as {bot.user}")


@bot.tree.command(name="ping", description="Check if SO1KS Bot is online")
async def ping(interaction: discord.Interaction):
    if interaction.guild_id != GUILD_ID:
        await interaction.response.send_message(
            "This bot is only available in the SO1KS test server.",
            ephemeral=True
        )
        return

    await interaction.response.send_message(
        "🏓 Pong! SO1KS Bot is online!",
        ephemeral=True
    )

bot.run(TOKEN)