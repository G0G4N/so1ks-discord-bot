import os
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import psycopg
from psycopg.rows import dict_row


def connect(env_name):
    return psycopg.connect(
        os.environ[env_name],
        row_factory=dict_row
    )


def event_start(event):
    start_time = time.min if event.get("time_tbd", False) else event["time"]
    local_time = datetime.combine(event["date"], start_time)
    timezone_name = event.get("repeat_timezone")
    if timezone_name:
        return local_time.replace(
            tzinfo=ZoneInfo(timezone_name)
        ).astimezone(timezone.utc)
    return (
        local_time
        + timedelta(minutes=event["timezone_offset_minutes"])
    ).replace(tzinfo=timezone.utc)


def event_end(event):
    end_time_tbd = event.get("end_time_tbd", False)
    end_date = event.get("end_date")
    if end_date is None:
        end_date = event["date"]
        if (
            not end_time_tbd
            and not event.get("time_tbd", False)
            and event["end_time"] <= event["time"]
        ):
            end_date += timedelta(days=1)
    end_time = time.max if end_time_tbd else event["end_time"]
    local_time = datetime.combine(end_date, end_time)
    timezone_name = event.get("repeat_timezone")
    if timezone_name:
        return local_time.replace(
            tzinfo=ZoneInfo(timezone_name)
        ).astimezone(timezone.utc)
    return (
        local_time
        + timedelta(minutes=event["timezone_offset_minutes"])
    ).replace(tzinfo=timezone.utc)


def get_events():
    with connect("SO1KS_EVENTS_DATABASE_URL") as conn:
        return conn.execute("""
            SELECT e.*,
                COUNT(r.user_id) FILTER (
                    WHERE r.response = 'accepted'
                ) AS accepted_count,
                COUNT(r.user_id) FILTER (
                    WHERE r.response = 'tentative'
                ) AS tentative_count,
                COUNT(r.user_id) FILTER (
                    WHERE r.response = 'declined'
                ) AS declined_count,

                ARRAY_AGG(
                    COALESCE(
                        NULLIF(r.display_name, ''),
                        'Unknown member'
                    )
                    ORDER BY r.display_name
                ) FILTER (
                    WHERE r.response = 'accepted'
                ) AS accepted_names,

                ARRAY_AGG(
                    COALESCE(
                        NULLIF(r.display_name, ''),
                        'Unknown member'
                    )
                    ORDER BY r.display_name
                ) FILTER (
                    WHERE r.response = 'tentative'
                ) AS tentative_names,

                ARRAY_AGG(
                    COALESCE(
                        NULLIF(r.display_name, ''),
                        'Unknown member'
                    )
                    ORDER BY r.display_name
                ) FILTER (
                    WHERE r.response = 'declined'
                ) AS declined_names

            FROM events e
            LEFT JOIN event_rsvps r
                ON r.event_id = e.id

            WHERE e.status IN (
                'approved',
                'cancelled',
                'ended'
            )

            GROUP BY e.id
            ORDER BY
                e.date + e.time
                + e.timezone_offset_minutes * INTERVAL '1 minute'
        """).fetchall()


def get_message_records():
    with connect("SO1KS_EVENTS_DATABASE_URL") as conn:
        rows = conn.execute(
            "SELECT * FROM discord_event_messages"
        ).fetchall()
        return {row["event_id"]: row for row in rows}


def save_message(event_id, channel_id, message_id):
    with connect("SO1KS_EVENTS_DATABASE_URL") as conn:
        conn.execute("""
            INSERT INTO discord_event_messages
                (event_id, channel_id, message_id, last_synced_at)
            VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (event_id) DO UPDATE
            SET channel_id = EXCLUDED.channel_id,
                message_id = EXCLUDED.message_id,
                last_synced_at = CURRENT_TIMESTAMP
        """, (event_id, str(channel_id), str(message_id)))

def delete_message_record(event_id):
    with connect("SO1KS_EVENTS_DATABASE_URL") as conn:
        conn.execute(
            """
            DELETE FROM discord_event_messages
            WHERE event_id = %s
            """,
            (event_id,)
        )

def get_linked_user(discord_id):
    with connect("SO1KS_AUTH_DATABASE_URL") as conn:
        return conn.execute("""
            SELECT user_id, username
            FROM public.discord_accounts
            WHERE discord_id = %s
        """, (str(discord_id),)).fetchone()


def save_rsvp(message_id, discord_id, response):
    user = get_linked_user(discord_id)

    if not user:
        return "Your Discord account isn't linked to SO1KS."

    display_name = (user["username"] or "").strip()
    if not display_name:
        return "Your linked account has no username."

    with connect("SO1KS_EVENTS_DATABASE_URL") as conn:
        event = conn.execute("""
            SELECT e.*
            FROM events e
            JOIN discord_event_messages m ON m.event_id = e.id
            WHERE m.message_id = %s
            FOR UPDATE OF e
        """, (str(message_id),)).fetchone()

        if not event:
            return "This event is no longer available."

        if event["status"] != "approved":
            return "This event is no longer accepting RSVPs."

        if event_end(event) <= datetime.now(timezone.utc):
            return "This event has ended."

        conn.execute("""
            INSERT INTO event_rsvps
                (event_id, user_id, display_name, response)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (event_id, user_id) DO UPDATE
            SET response = EXCLUDED.response,
                display_name = EXCLUDED.display_name,
                updated_at = CURRENT_TIMESTAMP
        """, (
            event["id"],
            str(user["user_id"]),
            display_name[:255],
            response
        ))

    return None