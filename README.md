# Pretty Good AI Voice Bot

Python voice caller bot for the Pretty Good AI engineering challenge. The bot places outbound calls to the assessment number, behaves like a scenario-driven patient, records/transcribes each conversation, and stores evidence for bug review.

## What This Does

- Calls only the Pretty Good AI assessment number: `+18054398008`
- Runs realistic patient scenarios from `scenarios/*.yaml`
- Streams live phone audio through Twilio Media Streams to OpenAI Realtime
- Saves transcripts and MP3 recordings under `calls/`
- Includes a bug report with transcript and recording references

## Project Structure

```text
src/pgai_bot/
  cli.py              CLI entrypoint: server, doctor, call, batch
  caller.py           Twilio outbound call creation and TwiML stream setup
  server.py           FastAPI webhooks and Twilio Media Stream WebSocket
  realtime_bridge.py  OpenAI Realtime WebSocket bridge
  scenarios.py        YAML scenario loader and patient prompt builder
  recordings.py       Twilio recording download helper
  doctor.py           Local setup/configuration checks
  artifacts.py        Call artifact helpers

scenarios/            Patient test scenarios
calls/                Submitted call transcripts and MP3 recordings
reports/              Bug report
docs/                 Architecture document
```

## Setup

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the project:

```powershell
pip install -e ".[dev]"
```

Create a local environment file:

```powershell
Copy-Item .env.example .env
```

Fill in `.env`:

```env
OPENAI_API_KEY=...

TWILIO_ACCOUNT_SID=...
TWILIO_AUTH_TOKEN=...
TWILIO_FROM_NUMBER=+15105550123

PUBLIC_BASE_URL=https://your-ngrok-domain.ngrok-free.dev
PGAI_TEST_NUMBER=+18054398008

OPENAI_REALTIME_MODEL=gpt-realtime-2
OPENAI_TRANSCRIBE_MODEL=gpt-4o-transcribe
OPENAI_REALTIME_VOICE=marin
OPENAI_REALTIME_URL=wss://api.openai.com/v1/realtime
CALL_OUTPUT_DIR=calls
```

Do not change `PGAI_TEST_NUMBER`. The code refuses to call any number other than `+18054398008`.

## Tunnel

Twilio needs a public HTTPS/WebSocket URL for webhooks. Start ngrok:

```powershell
ngrok http 8000
```

Copy the HTTPS URL into `.env` as `PUBLIC_BASE_URL`.

## Run

Recommended single-command path after setup:

```powershell
pgai-bot demo --scenario appointment_simple
```

This command starts the local server if needed, starts or reuses an ngrok tunnel to port 8000, updates `.env` with the public URL, waits for `/health`, places the call, waits for completion, downloads the recording, and saves the call evidence.

Run the full planned scenario set:

```powershell
pgai-bot demo --batch --limit 10
```

By default, `demo` stops any server/ngrok subprocesses that it started after the call finishes. Keep them running for additional manual calls:

```powershell
pgai-bot demo --scenario appointment_simple --keep-running
```

## Advanced Manual Mode

Start the local webhook/media server:

```powershell
pgai-bot server
```

The server exposes:

```text
GET  /health
POST /twilio/status
POST /twilio/recording
WS   /twilio/media
```

Check local readiness:

```powershell
pgai-bot doctor
```

List scenarios:

```powershell
pgai-bot scenarios
```

Run one call manually:

```powershell
pgai-bot call --scenario appointment_simple
```

Run a batch manually:

```powershell
pgai-bot batch --limit 10
```

## Call Artifacts

The submitted evidence is under `calls/<timestamp>-<scenario>-<call-sid>/`:

```text
transcript.txt   Timestamped turns for the patient bot and Athena agent
recording.mp3    Full call audio recording
```

The submitted run includes 10 completed calls. Each call directory contains both sides of the conversation in `transcript.txt` and the corresponding audio in `recording.mp3`. `reports/bug_report.md` contains the findings.

When you run the bot locally, it may also generate helper JSON files such as `metadata.json`, `recording.json`, and `analysis.json`. Those are operational artifacts and are not required for the GitHub submission.

## Known Limitations

- Twilio trial accounts cannot call unverified numbers. The Twilio account must be upgraded or funded before calling `+18054398008`.
- A public HTTPS tunnel is required for Twilio webhooks and WebSocket media streaming. This project was tested with ngrok.
- ngrok free URLs can change when the tunnel restarts; update `PUBLIC_BASE_URL` if that happens.
- Call quality depends on realtime model latency, network conditions, and Twilio Media Stream stability.
- The bot is scenario-driven, not a production patient simulator. It is optimized for this assessment's evidence-gathering workflow.

## Safety Notes

- Never commit `.env` or API credentials.
- Use one Twilio caller number for all assessment calls.
- Review recordings before submission to make sure every call is coherent and complete.
