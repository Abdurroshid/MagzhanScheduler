# Meeting Booking Bot

Telegram bot that books meetings on a Google Calendar. It collects name, phone,
email, topic, duration, date and time, creates an event with a Google Meet link,
emails the client, and notifies the owner in Telegram.

## Files
- `bot.py` — Telegram conversation flow
- `google_calendar.py` — Google Calendar (free slots + event creation)
- `config.py` — reads settings from `.env`
- `.env.example` — copy to `.env` and fill in

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Telegram token: message **@BotFather** → `/newbot` → copy the token.
   Get your `OWNER_TELEGRAM_ID` from **@userinfobot**.

3. Google Calendar:
   - Go to console.cloud.google.com → create a project.
   - Enable the **Google Calendar API**.
   - APIs & Services → Credentials → Create credentials → **OAuth client ID** →
     application type **Desktop app**.
   - Download the JSON and save it next to the code as `credentials.json`.

4. Config:
   ```bash
   cp .env.example .env
   ```
   Fill in `BOT_TOKEN`, `OWNER_NAME`, `OWNER_TELEGRAM_ID`, and adjust working
   hours / timezone if needed.

5. Run:
   ```bash
   python bot.py
   ```
   First run opens a browser to authorize Google. After that, `token.json` is
   reused and refreshed automatically.

## Notes
- Slots are offered for the next 7 working days (Mon–Fri), within
  `WORK_START_HOUR`–`WORK_END_HOUR`, every `SLOT_STEP_MINUTES`.
- Busy times come from Google's free/busy data, so booked slots are hidden.
- Never commit `.env`, `credentials.json`, or `token.json` (already in `.gitignore`).
