import asyncio
import contextlib
from typing import Any

from fastapi import FastAPI, Form, WebSocket, WebSocketDisconnect

from pgai_bot.artifacts import append_transcript, find_call_dir, write_json
from pgai_bot.config import get_settings
from pgai_bot.realtime_bridge import AudioChunk, RealtimePatientSession
from pgai_bot.scenarios import load_scenario

app = FastAPI(title="Pretty Good AI Voice Bot")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/twilio/status")
async def twilio_status(CallSid: str = Form(""), CallStatus: str = Form("")) -> dict[str, str]:
    return {"call_sid": CallSid, "status": CallStatus}


@app.post("/twilio/recording")
async def twilio_recording(
    CallSid: str = Form(""),
    RecordingSid: str = Form(""),
    RecordingUrl: str = Form(""),
    RecordingStatus: str = Form(""),
) -> dict[str, str]:
    call_dir = find_call_dir(get_settings().call_output_dir, CallSid)
    if call_dir:
        write_json(
            call_dir / "recording.json",
            {
                "call_sid": CallSid,
                "recording_sid": RecordingSid,
                "recording_url": RecordingUrl,
                "recording_status": RecordingStatus,
            },
        )
    return {"call_sid": CallSid, "recording_sid": RecordingSid, "status": RecordingStatus}


@app.websocket("/twilio/media")
async def twilio_media(websocket: WebSocket) -> None:
    await websocket.accept()
    session: RealtimePatientSession | None = None
    forward_task: asyncio.Task[None] | None = None
    stream_sid = ""
    transcript_path = get_settings().call_output_dir / "live" / "unknown-transcript.txt"

    try:
        while True:
            message: dict[str, Any] = await websocket.receive_json()
            event = message.get("event")

            if event == "start":
                start = message.get("start", {})
                stream_sid = message.get("streamSid", "")
                params = start.get("customParameters", {})
                scenario_id = params.get("scenario_id", "appointment_simple")
                call_sid = start.get("callSid", "unknown")
                call_dir = find_call_dir(get_settings().call_output_dir, call_sid)
                if call_dir:
                    transcript_path = call_dir / "transcript.txt"
                else:
                    transcript_path = get_settings().call_output_dir / "live" / f"{call_sid}-transcript.txt"
                scenario = load_scenario(scenario_id)
                session = RealtimePatientSession(
                    scenario=scenario,
                    settings=get_settings(),
                    transcript_path=transcript_path,
                    safety_identifier=call_sid,
                )
                await session.start()
                forward_task = asyncio.create_task(
                    _forward_realtime_audio_to_twilio(websocket, session, lambda: stream_sid)
                )
                append_transcript(transcript_path, "System", f"Started scenario {scenario_id}")

            elif event == "media" and session:
                media = message.get("media", {})
                chunk = AudioChunk(
                    payload=media.get("payload", ""),
                    track=media.get("track"),
                    timestamp_ms=_safe_int(media.get("timestamp")),
                )
                await session.receive_twilio_audio(chunk)

            elif event == "stop":
                if session:
                    await session.close()
                break

    except WebSocketDisconnect:
        if session:
            await session.close()
    finally:
        if forward_task:
            forward_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await forward_task
        if session:
            await session.close()


async def _forward_realtime_audio_to_twilio(
    websocket: WebSocket,
    session: RealtimePatientSession,
    get_stream_sid: Any,
) -> None:
    while True:
        outbound = await session.next_twilio_event()
        if outbound is None:
            return

        stream_sid = get_stream_sid()
        if not stream_sid:
            continue

        if outbound.event == "media" and outbound.payload:
            await websocket.send_json(
                {
                    "event": "media",
                    "streamSid": stream_sid,
                    "media": {"payload": outbound.payload},
                }
            )
        elif outbound.event == "clear":
            await websocket.send_json(
                {
                    "event": "clear",
                    "streamSid": stream_sid,
                }
            )


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
