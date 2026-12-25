# SO1KS Discord Bot

A Discord bot that connects SO1KS events to a Discord server. It publishes and
updates event posts, lets linked members RSVP with buttons, and provides slash
commands for checking the bot and viewing upcoming events.

## Features

- `/events` privately lists upcoming and in-progress events.
- `/ping` checks whether the bot is online.
- Approved events are posted and synced to the configured events channel.
- Event posts show status, activity, start and end times (including TBD times),
  location, RSVP lists, recurrence information, and creator.
- Accept, Tentative, and Decline buttons save RSVPs for members with a linked
  SO1KS account. Buttons close when the event ends.
- The bot's playful Discord activity rotates every minute.

Event posts are synchronized every five seconds. The activity rotation interval
is configured separately in `bot/cogs/status.py`.

## Requirements

- Python 3.12 or later
- A Discord application and bot token
- Access to the SO1KS PostgreSQL events and authentication databases

The bot expects the database tables `events`, `event_rsvps`,
`discord_event_messages`, and `public.discord_accounts` to already exist. The
website manages event data; this bot does not create or migrate those tables.

## Configuration

Create a local `.env` file in the project directory:

```dotenv
DISCORD_BOT_TOKEN=your_bot_token
DISCORD_GUILD_ID=your_discord_server_id
DISCORD_EVENTS_CHANNEL_ID=your_events_channel_id
SO1KS_EVENTS_DATABASE_URL=postgresql://user:password@host:5432/events_database
SO1KS_AUTH_DATABASE_URL=postgresql://user:password@host:5432/auth_database

# Optional: link shown to members who have not connected their SO1KS account.
SO1KS_ACCOUNT_LINK_URL=https://example.com/account
```

Keep `.env` private. It is excluded by `.gitignore`; never commit real tokens,
database passwords, or connection strings.

The bot needs permission to view the configured channel, send messages, embed
links, and read message history. Enable the `bot` and `applications.commands`
scopes when inviting it to a server.

## Run locally

From the project directory:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m dotenv run -- python -m bot.main
```

On Windows PowerShell, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

The included `Dockerfile` can also be used to build a container image. The
container must receive the same environment variables and have network access
to both PostgreSQL databases.
