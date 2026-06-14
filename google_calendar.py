import os
import uuid
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config import (
    GOOGLE_CREDENTIALS_FILE,
    GOOGLE_TOKEN_FILE,
    CALENDAR_ID,
    TIMEZONE,
    WORK_START_HOUR,
    WORK_END_HOUR,
    SLOT_STEP_MINUTES,
)

SCOPES = ["https://www.googleapis.com/auth/calendar"]


def _get_service():
    """Authorize once (browser opens on first run) and return a Calendar API client.

    The token is cached in GOOGLE_TOKEN_FILE and refreshed automatically.
    """
    creds = None
    if os.path.exists(GOOGLE_TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(GOOGLE_TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(GOOGLE_CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(GOOGLE_TOKEN_FILE, "w") as token_file:
            token_file.write(creds.to_json())
    return build("calendar", "v3", credentials=creds)


def _parse(rfc3339: str) -> datetime:
    """Parse an RFC3339 timestamp (handles the trailing 'Z')."""
    return datetime.fromisoformat(rfc3339.replace("Z", "+00:00"))


def get_available_slots(date: datetime, duration_minutes: int) -> list[str]:
    """Return free start times ('HH:MM') on `date`, within working hours,
    that fit a meeting of `duration_minutes` and don't overlap busy events."""
    service = _get_service()
    tz = ZoneInfo(TIMEZONE)

    day_start = datetime.combine(date.date(), time(WORK_START_HOUR, 0), tzinfo=tz)
    day_end = datetime.combine(date.date(), time(WORK_END_HOUR, 0), tzinfo=tz)

    body = {
        "timeMin": day_start.isoformat(),
        "timeMax": day_end.isoformat(),
        "timeZone": TIMEZONE,
        "items": [{"id": CALENDAR_ID}],
    }
    busy_raw = service.freebusy().query(body=body).execute()
    busy = [
        (_parse(b["start"]), _parse(b["end"]))
        for b in busy_raw["calendars"][CALENDAR_ID]["busy"]
    ]

    slots = []
    now = datetime.now(tz)
    step = timedelta(minutes=SLOT_STEP_MINUTES)
    duration = timedelta(minutes=duration_minutes)

    current = day_start
    while current + duration <= day_end:
        slot_end = current + duration
        overlaps = any(current < b_end and slot_end > b_start for b_start, b_end in busy)
        if current > now and not overlaps:
            slots.append(current.strftime("%H:%M"))
        current += step

    return slots


def create_meeting(summary, description, start, end, attendee_email) -> str:
    """Create a calendar event with a Google Meet link, invite the attendee,
    and return the Meet link (falls back to the event link)."""
    service = _get_service()

    event = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start.isoformat(), "timeZone": TIMEZONE},
        "end": {"dateTime": end.isoformat(), "timeZone": TIMEZONE},
        "attendees": [{"email": attendee_email}],
        "conferenceData": {
            "createRequest": {
                "requestId": str(uuid.uuid4()),
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        },
        "reminders": {"useDefault": True},
    }

    created = (
        service.events()
        .insert(
            calendarId=CALENDAR_ID,
            body=event,
            conferenceDataVersion=1,
            sendUpdates="all",
        )
        .execute()
    )
    return created.get("hangoutLink") or created.get("htmlLink", "")
