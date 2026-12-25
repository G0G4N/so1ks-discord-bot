
import asyncio
import logging
import os
from calendar import month_name
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot import database as db


log = logging.getLogger(__name__)

GUILD_ID = int(os.environ["DISCORD_GUILD_ID"])
CHANNEL_ID = int(os.environ["DISCORD_EVENTS_CHANNEL_ID"])


def is_rsvp_open(event):
    return (
        event["status"] == "approved"
        and db.event_end(event) > datetime.now(timezone.utc)
    )


def is_event_ongoing_or_upcoming(event):
    return (
        event["status"] in {"approved", "ended"}
        and db.event_end(event) > datetime.now(timezone.utc)
    )


def recurrence_description(event):
    template = event.get("recurrence_template") or {}
    if not event.get("is_recurring"):
        return None

    frequency = event.get("repeat_frequency")
    if template.get("repeat_pattern") == "weekday":
        ordinal = template.get("weekday_ordinal")
        weekday = template.get("weekday")
        if ordinal not in {"first", "second", "third", "fourth", "last"}:
            return None
        if weekday not in {
            "monday", "tuesday", "wednesday", "thursday",
            "friday", "saturday", "sunday",
        }:
            return None

        weekday_name = weekday.capitalize()
        if frequency == "yearly":
            month = template.get("month_of_year")
            if not isinstance(month, int) or not 1 <= month <= 12:
                month = event["date"].month
            return (
                f"The {ordinal} {weekday_name} of {month_name[month]} every year"
            )
        if frequency == "monthly":
            return f"The {ordinal} {weekday_name} of every month"
        return None

    units = {
        "daily": "day",
        "weekly": "week",
        "monthly": "month",
        "yearly": "year",
    }
    unit = units.get(frequency)
    if not unit:
        return None

    interval = event.get("repeat_interval") or 1
    if interval == 1:
        return f"Every {unit}"
    return f"Every {interval} {unit}s"


def attendee_list(names):
    names = names or []

    if not names:
        return "None"

    lines = []
    length = 0
    for name in names:
        name = str(name).replace("\r", " ").replace("\n", " ")
        line_length = len(name) + (1 if lines else 0)
        if length + line_length > 896:
            lines.append("...")
            break
        lines.append(name)
        length += line_length

    return "\n".join(lines)


def format_event_date(value):
    return f"{value:%B} {value.day}, {value.year}"


def make_embed(event):
    start = db.event_start(event)
    end = db.event_end(event)
    timestamp = int(start.timestamp())
    end_timestamp = int(end.timestamp())
    start_date = format_event_date(event["date"])
    end_date = format_event_date(event.get("end_date") or event["date"])

    cancelled = event["status"] == "cancelled"
    now = datetime.now(timezone.utc)
    ended = (
        not cancelled
        and end <= now
    )
    in_progress = (
        not cancelled
        and not ended
        and not event.get("time_tbd", False)
        and start <= now
    )

    if cancelled:
        status = "Cancelled"
        title = f"❌ CANCELLED: {event['name']}"
        description = (
            "**This event has been canceled. RSVPs are closed.**\n\n"
            + event["description"]
        )
        color = discord.Color.dark_grey()

    elif ended:
        status = "Ended"
        title = f"🏁 ENDED: {event['name']}"
        description = event["description"]
        color = discord.Color.greyple()

    elif in_progress:
        status = "In Progress"
        title = f"▶️ IN PROGRESS: {event['name']}"
        description = event["description"]
        color = discord.Color.gold()

    else:
        status = "Upcoming"
        title = event["name"]
        description = event["description"]
        color = discord.Color.red()

    embed = discord.Embed(
        title=title,
        description=description,
        color=color
    )

    embed.add_field(
        name="Status",
        value=status,
        inline=True
    )

    embed.add_field(
        name="Activity",
        value=event["activity"],
        inline=True
    )

    embed.add_field(
        name="When",
        value=(
            (
                f"Starts TBD ({start_date})"
                if event.get("time_tbd", False)
                else f"Starts <t:{timestamp}:f> (<t:{timestamp}:R>)"
            )
            + "\n"
            + (
                f"Ends TBD ({end_date})"
                if event.get("end_time_tbd", False)
                else f"Ends <t:{end_timestamp}:f> (<t:{end_timestamp}:R>)"
            )
        ),
        inline=False
    )

    embed.add_field(
        name="Location",
        value=event["location"],
        inline=False
    )

    embed.add_field(
        name=f"✅ Accepted ({event['accepted_count']})",
        value=attendee_list(event["accepted_names"]),
        inline=True
    )

    embed.add_field(
        name=f"❔ Tentative ({event['tentative_count']})",
        value=attendee_list(event["tentative_names"]),
        inline=True
    )

    embed.add_field(
        name=f"❌ Declined ({event['declined_count']})",
        value=attendee_list(event["declined_names"]),
        inline=True
    )

    recurrence = recurrence_description(event)
    if recurrence:
        embed.add_field(
            name="Repeats",
            value=recurrence,
            inline=False
        )

    embed.add_field(
        name="Created by",
        value=event.get("submitted_by_name") or "Unknown member",
        inline=False
    )

    embed.set_footer(text="SO1KS Events")

    return embed

def buttons_match(message, disabled):
    buttons = [
        component
        for row in message.components
        for component in row.children
        if component.type == discord.ComponentType.button
    ]

    expected_ids = {
        "so1ks:rsvp:accepted",
        "so1ks:rsvp:tentative",
        "so1ks:rsvp:declined",
    }

    return (
        len(buttons) == 3
        and {button.custom_id for button in buttons} == expected_ids
        and all(button.disabled == disabled for button in buttons)
    )


def account_link_view():
    url = os.environ.get("SO1KS_ACCOUNT_LINK_URL")

    if not url:
        return None

    view = discord.ui.View(timeout=180)

    view.add_item(
        discord.ui.Button(
            label="Log in to SO1KS",
            style=discord.ButtonStyle.link,
            url=url
        )
    )

    return view


class RSVPView(discord.ui.View):
    def __init__(self, disabled=False):
        super().__init__(timeout=None)

        for item in self.children:
            item.disabled = disabled

    async def respond(self, interaction, response):
        if (
            interaction.guild_id != GUILD_ID
            or interaction.channel_id != CHANNEL_ID
        ):
            await interaction.response.send_message(
                "This event isn't in the configured SO1KS channel.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        try:
            error = await asyncio.to_thread(
                db.save_rsvp,
                interaction.message.id,
                interaction.user.id,
                response
            )
        except Exception:
            log.exception("RSVP database write failed")

            await interaction.followup.send(
                "Could not save your RSVP. Please try again.",
                ephemeral=True
            )
            return

        if error:
            if error == "Your Discord account isn't linked to SO1KS.":
                await interaction.followup.send(
                    "🔗 **Your Discord account isn't linked to SO1KS.**\n\n"
                    "Log in to SO1KS, link your Discord account from your account page, "
                    "then try your RSVP again.",
                    view=account_link_view(),
                    ephemeral=True
                )
            else:
                await interaction.followup.send(
                    error,
                    ephemeral=True
                )
            return

        # Save succeeded. Tell the user immediately.
        await interaction.followup.send(
            f"Your RSVP was saved: **{response.title()}**.",
            ephemeral=True
        )

        # Refresh this event without waiting for the next sync cycle.
        cog = interaction.client.get_cog("Events")

        if cog:
            try:
                await cog.refresh_event_message(interaction.message)
            except Exception:
                log.exception("Immediate RSVP refresh failed")

    @discord.ui.button(
        label="Accept",
        style=discord.ButtonStyle.success,
        custom_id="so1ks:rsvp:accepted"
    )
    async def accept(self, interaction, button):
        await self.respond(interaction, "accepted")

    @discord.ui.button(
        label="Tentative",
        style=discord.ButtonStyle.primary,
        custom_id="so1ks:rsvp:tentative"
    )
    async def tentative(self, interaction, button):
        await self.respond(interaction, "tentative")

    @discord.ui.button(
        label="Decline",
        style=discord.ButtonStyle.danger,
        custom_id="so1ks:rsvp:declined"
    )
    async def decline(self, interaction, button):
        await self.respond(interaction, "declined")


class Events(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.sync_events.start()

    async def cog_unload(self):
        self.sync_events.cancel()

    @app_commands.command(
        name="events",
        description="View upcoming SO1KS events"
    )
    async def events(self, interaction: discord.Interaction):
        if interaction.guild_id != GUILD_ID:
            await interaction.response.send_message(
                "This command is only available in SO1KS.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        try:
            events = await asyncio.to_thread(db.get_events)
        except Exception:
            log.exception("Could not load events")

            await interaction.followup.send(
                "Could not load events.",
                ephemeral=True
            )
            return

        upcoming = [
            event
            for event in events
            if is_event_ongoing_or_upcoming(event)
        ][:10]

        if not upcoming:
            await interaction.followup.send(
                "No upcoming events.",
                ephemeral=True
            )
            return

        await interaction.followup.send(
            embeds=[make_embed(event) for event in upcoming],
            ephemeral=True
        )

    async def refresh_event_message(self, message):
        """
        Immediately refresh one Discord event message after an RSVP.
        """
        events = await asyncio.to_thread(db.get_events)
        records = await asyncio.to_thread(db.get_message_records)

        for event in events:
            record = records.get(event["id"])

            if not record:
                continue

            if str(message.id) != str(record["message_id"]):
                continue

            active = is_rsvp_open(event)
            embed = make_embed(event)

            await message.edit(
                embed=embed,
                view=RSVPView(disabled=not active)
            )
            return

    @tasks.loop(seconds=5)
    async def sync_events(self):
        channel = self.bot.get_channel(CHANNEL_ID)

        if channel is None:
            channel = await self.bot.fetch_channel(CHANNEL_ID)

        events = await asyncio.to_thread(db.get_events)
        records = await asyncio.to_thread(db.get_message_records)

        current_event_ids = {event["id"] for event in events}

        for event_id, record in records.items():
            if event_id in current_event_ids:
                continue

            try:
                message = await channel.fetch_message(
                    int(record["message_id"])
                )
                await message.delete()

            except discord.NotFound:
                pass

            except discord.HTTPException:
                log.exception(
                    "Could not delete Discord message for event %s",
                    event_id
                )
                continue

            await asyncio.to_thread(
                db.delete_message_record,
                event_id
            )

        for event in events:
            record = records.get(event["id"])
            visible = is_event_ongoing_or_upcoming(event)
            rsvp_open = is_rsvp_open(event)

            # Don't create new Discord posts for events that have already ended.
            if not record and not visible:
                continue

            embed = make_embed(event)
            view = RSVPView(disabled=not rsvp_open)

            if record:
                try:
                    message = await channel.fetch_message(
                        int(record["message_id"])
                    )

                    old_embed = (
                        message.embeds[0]
                        if message.embeds
                        else None
                    )

                    old_data = (
                        old_embed.to_dict()
                        if old_embed
                        else None
                    )

                    new_data = embed.to_dict()

                    needs_update = (
                        old_data != new_data
                        or not buttons_match(message, disabled=not rsvp_open)
                    )

                    if needs_update:
                        await message.edit(
                            embed=embed,
                            view=view
                        )

                except discord.NotFound:
                    log.warning(
                        "Discord event message missing: %s",
                        event["id"]
                    )

                except discord.HTTPException:
                    log.exception(
                        "Could not update Discord event %s",
                        event["id"]
                    )

            else:
                try:
                    message = await channel.send(
                        embed=embed,
                        view=view
                    )

                    await asyncio.to_thread(
                        db.save_message,
                        event["id"],
                        channel.id,
                        message.id
                    )

                    log.info(
                        "Published Discord event: %s",
                        event["id"]
                    )

                except discord.HTTPException:
                    log.exception(
                        "Could not publish Discord event %s",
                        event["id"]
                    )

    @sync_events.before_loop
    async def before_sync(self):
        await self.bot.wait_until_ready()

    @sync_events.error
    async def sync_error(self, error):
        log.error(
            "Event synchronization failed",
            exc_info=(
                type(error),
                error,
                error.__traceback__
            )
        )


async def setup(bot):
    # Register persistent RSVP buttons after bot restarts.
    bot.add_view(RSVPView())

    # Load the events module.
    await bot.add_cog(Events(bot))