import asyncio
import contextlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import websockets
from websockets.asyncio.client import ClientConnection

from pgai_bot.artifacts import append_transcript
from pgai_bot.config import Settings
from pgai_bot.scenarios import Scenario


@dataclass
class AudioChunk:
    payload: str
    track: str | None = None
    timestamp_ms: int | None = None


@dataclass
class TwilioOutboundEvent:
    event: str
    payload: str | None = None
    name: str | None = None


class RealtimePatientSession:
    """Bridge Twilio Media Streams audio to an OpenAI Realtime voice session."""

    def __init__(
        self,
        scenario: Scenario,
        settings: Settings,
        transcript_path: Path,
        safety_identifier: str,
    ) -> None:
        self.scenario = scenario
        self.settings = settings
        self.transcript_path = transcript_path
        self.safety_identifier = safety_identifier
        self.instructions = scenario.system_prompt()
        self._ws: ClientConnection | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._twilio_events: asyncio.Queue[TwilioOutboundEvent | None] = asyncio.Queue()
        self._closed = asyncio.Event()
        self._response_active = False

    async def start(self) -> None:
        self.settings.require_realtime_config()
        self._ws = await self._connect()
        await self._send_session_update()
        self._reader_task = asyncio.create_task(self._read_openai_events())

    async def receive_twilio_audio(self, chunk: AudioChunk) -> None:
        if not chunk.payload or not self._ws:
            return
        await self._send(
            {
                "type": "input_audio_buffer.append",
                "audio": chunk.payload,
            }
        )

    async def next_twilio_event(self) -> TwilioOutboundEvent | None:
        return await self._twilio_events.get()

    async def close(self) -> None:
        if self._closed.is_set():
            return
        self._closed.set()

        if self._reader_task:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reader_task

        if self._ws:
            await self._ws.close()

        await self._twilio_events.put(None)

    async def _connect(self) -> ClientConnection:
        query = urlencode({"model": self.settings.openai_realtime_model})
        url = f"{self.settings.openai_realtime_url}?{query}"
        headers = {
            "Authorization": f"Bearer {self.settings.openai_api_key}",
            "OpenAI-Safety-Identifier": self.safety_identifier,
        }

        try:
            return await websockets.connect(url, additional_headers=headers)
        except TypeError:
            return await websockets.connect(url, extra_headers=headers)

    async def _send_session_update(self) -> None:
        audio_input: dict[str, Any] = {
            "format": {"type": "audio/pcmu"},
            "turn_detection": {
                "type": "semantic_vad",
                "eagerness": "medium",
                "create_response": True,
                "interrupt_response": True,
            },
        }
        if self.settings.openai_transcribe_model:
            audio_input["transcription"] = {
                "model": self.settings.openai_transcribe_model,
                "language": "en",
            }

        await self._send(
            {
                "type": "session.update",
                "session": {
                    "type": "realtime",
                    "model": self.settings.openai_realtime_model,
                    "instructions": self.instructions,
                    "output_modalities": ["audio"],
                    "audio": {
                        "input": audio_input,
                        "output": {
                            "format": {"type": "audio/pcmu"},
                            "voice": self.settings.openai_realtime_voice,
                        },
                    },
                },
            }
        )

    async def _read_openai_events(self) -> None:
        if not self._ws:
            return

        try:
            async for raw_event in self._ws:
                event = json.loads(raw_event)
                await self._handle_openai_event(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            append_transcript(self.transcript_path, "System", f"OpenAI bridge error: {exc}")
        finally:
            await self._twilio_events.put(None)

    async def _handle_openai_event(self, event: dict[str, Any]) -> None:
        event_type = event.get("type")

        if event_type in {"response.output_audio.delta", "response.audio.delta"}:
            delta = event.get("delta")
            if delta:
                await self._twilio_events.put(TwilioOutboundEvent(event="media", payload=delta))
            return

        if event_type == "input_audio_buffer.speech_started":
            if self._response_active:
                await self._send({"type": "response.cancel"})
            await self._twilio_events.put(TwilioOutboundEvent(event="clear"))
            return

        if event_type == "response.created":
            self._response_active = True
            return

        if event_type in {"response.done", "response.output_audio.done", "response.audio.done"}:
            self._response_active = False
            return

        if event_type in {
            "conversation.item.input_audio_transcription.completed",
            "input_audio_transcription.completed",
        }:
            transcript = event.get("transcript")
            if transcript:
                append_transcript(self.transcript_path, "Athena Agent", transcript)
            return

        if event_type in {
            "response.output_audio_transcript.done",
            "response.audio_transcript.done",
        }:
            transcript = event.get("transcript")
            if transcript:
                append_transcript(self.transcript_path, "Patient Bot", transcript)
            return

        if event_type == "error":
            message = event.get("error", {}).get("message", json.dumps(event))
            if "Cancellation failed: no active response found" in message:
                return
            append_transcript(self.transcript_path, "System", f"OpenAI error: {message}")

    async def _send(self, event: dict[str, Any]) -> None:
        if not self._ws:
            raise RuntimeError("OpenAI Realtime WebSocket is not connected")
        await self._ws.send(json.dumps(event))
