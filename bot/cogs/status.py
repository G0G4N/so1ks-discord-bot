import random

import discord
from discord.ext import commands, tasks


JOKE_STATUSES = [
    ("custom", "Playing with the production database 💀"),
    ("custom", "Watching the server catch fire 🔥"),
    ("playing", "Minecraft at 2 FPS"),
    ("custom", "The server fans are screaming"),
    ("custom", "Watching Logan break the code"),
    ("playing", "hide and seek with bugs"),
    ("custom", "Making questionable life choices"),
    ("custom", "PostgreSQL is crying again"),

    # Basement server lore
    ("custom", "Powered by basement dust"),
    ("custom", "The basement has claimed another victim"),
    ("listening", "to the hard drives suffer"),
    ("watching", "the CPU hit 100%"),
    ("custom", "99.9% uptime, 0% sanity"),
    ("custom", "Please don't unplug me"),
    ("custom", "Running on hopes and ethernet cables"),

    # Developer suffering
    ("playing", "Russian roulette with dependencies"),
    ("custom", "It worked on my machine"),
    ("custom", "TODO: Fix everything"),
    ("watching", "the logs get worse"),
    ("custom", "One bug fixed, seven more discovered"),
    ("custom", "404: Motivation not found"),
    ("custom", "git push --force and pray"),
    ("custom", "SyntaxError: brain not found"),

    # PostgreSQL and Docker
    ("custom", "PostgreSQL has trust issues"),
    ("watching", "Docker restart itself"),
    ("custom", "SELECT * FROM regrets;"),
    ("custom", "Container healthy, developer not"),
    ("custom", "The database knows too much"),
    ("custom", "Another migration, another mistake"),

    # Gaming chaos
    ("playing", "Minecraft with 9000 ms ping"),
    ("playing", "chess against a toaster"),
    ("custom", "Skill issue detected"),
    ("custom", "Respawning... eventually"),
    ("listening", "Minecraft cave noises"),
    ("custom", "The lag is a feature, not a bug"),
    ("playing", "Palworld at 240i"),
]


class Status(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.rotate_status.start()

    async def cog_unload(self):
        self.rotate_status.cancel()

    @tasks.loop(minutes=1)
    async def rotate_status(self):
        kind, text = random.choice(JOKE_STATUSES)

        if kind == "playing":
            activity = discord.Game(name=text)
        elif kind == "watching":
            activity = discord.Activity(
                type=discord.ActivityType.watching,
                name=text,
            )
        elif kind == "listening":
            activity = discord.Activity(
                type=discord.ActivityType.listening,
                name=text,
            )
        else:
            activity = discord.CustomActivity(name=text)

        await self.bot.change_presence(
            status=discord.Status.online,
            activity=activity,
        )

    @rotate_status.before_loop
    async def before_rotate_status(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Status(bot))
