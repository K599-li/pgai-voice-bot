import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import httpx
from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from pgai_bot.artifacts import find_call_dir, write_json
from pgai_bot.caller import start_call
from pgai_bot.config import Settings
from pgai_bot.doctor import find_ngrok
from pgai_bot.recordings import download_recording
from pgai_bot.scenarios import list_scenarios, load_scenario


SERVER_URL = "http://127.0.0.1:8000"
NGROK_API_URL = "http://127.0.0.1:4040/api/tunnels"
TERMINAL_CALL_STATUSES = {"completed", "failed", "busy", "no-answer", "canceled"}


@dataclass
class DemoResult:
    scenario_id: str
    call_sid: str
    call_dir: Path
    status: str
    duration_seconds: int


class DemoRunner:
    def __init__(self, keep_running: bool = False) -> None:
        self.keep_running = keep_running
        self.server_process: subprocess.Popen[bytes] | None = None
        self.ngrok_process: subprocess.Popen[bytes] | None = None

    def run(self, scenarios: Iterable[str]) -> list[DemoResult]:
        try:
            print("[1/4] Starting local server...")
            self._ensure_server()

            print("[2/4] Starting ngrok tunnel...")
            public_url = self._ensure_ngrok_tunnel()
            self._update_public_base_url(public_url)

            print("[3/4] Waiting for health check...")
            self._wait_for_health()

            results: list[DemoResult] = []
            for scenario_id in scenarios:
                print(f"[4/4] Placing call: {scenario_id}...")
                settings = Settings()
                result = self._run_call(settings, scenario_id)
                results.append(result)
                print(f"Call completed. Evidence saved to {result.call_dir}")
            return results
        finally:
            if not self.keep_running:
                self.cleanup()

    def cleanup(self) -> None:
        self._stop_process(self.server_process, "server")
        self._stop_process(self.ngrok_process, "ngrok")
        self.server_process = None
        self.ngrok_process = None

    def _ensure_server(self) -> None:
        if self._server_is_healthy():
            print("  Local server is already healthy.")
            return

        if self._port_8000_is_open():
            raise RuntimeError(
                "Port 8000 is already in use, but /health did not respond. "
                "Stop the process using port 8000 or run pgai-bot doctor."
            )

        self.server_process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "pgai_bot.server:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            cwd=Path.cwd(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=_creation_flags(),
        )
        print("  Started local server subprocess.")

    def _ensure_ngrok_tunnel(self) -> str:
        existing = self._get_https_tunnel_to_8000()
        if existing:
            print(f"  Reusing ngrok tunnel: {existing}")
            return existing

        ngrok_path = find_ngrok()
        if not ngrok_path:
            raise RuntimeError(
                "ngrok is not installed or not on PATH. Install it from "
                "https://ngrok.com/download, then run ngrok config add-authtoken <token>."
            )

        self.ngrok_process = subprocess.Popen(
            [ngrok_path, "http", "8000", "--log=stdout"],
            cwd=Path.cwd(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=_creation_flags(),
        )

        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            tunnel = self._get_https_tunnel_to_8000()
            if tunnel:
                print(f"  Started ngrok tunnel: {tunnel}")
                return tunnel

            if self.ngrok_process.poll() is not None:
                stdout, stderr = self.ngrok_process.communicate(timeout=2)
                output = _decode_process_output(stdout, stderr)
                raise RuntimeError(_friendly_ngrok_error(output))

            time.sleep(1)

        raise RuntimeError(
            "Timed out waiting for ngrok to expose port 8000. "
            "Check ngrok auth with `ngrok config check` and try `pgai-bot doctor`."
        )

    def _wait_for_health(self) -> None:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self._server_is_healthy():
                print("  Health check passed.")
                return
            time.sleep(1)
        raise RuntimeError(
            "Timed out waiting for http://127.0.0.1:8000/health. "
            "Check .env configuration or run pgai-bot doctor."
        )

    def _run_call(self, settings: Settings, scenario_id: str) -> DemoResult:
        scenario = load_scenario(scenario_id)
        try:
            call_sid = start_call(settings, scenario)
        except TwilioRestException as exc:
            raise RuntimeError(_friendly_twilio_error(exc)) from exc

        print(f"  Started Twilio call: {call_sid}")
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        call = self._wait_for_call_to_finish(client, call_sid)

        call_dir = find_call_dir(settings.call_output_dir, call_sid)
        if not call_dir:
            raise RuntimeError(f"Call finished, but no artifact directory was found for {call_sid}.")

        recording_path = self._download_call_recording(settings, client, call_sid, call_dir)
        transcript_path = call_dir / "transcript.txt"
        transcript = transcript_path.read_text(encoding="utf-8") if transcript_path.exists() else ""
        duration = int(call.duration or 0)

        write_json(
            call_dir / "analysis.json",
            {
                "call_sid": call_sid,
                "duration_seconds": duration,
                "outcome": call.status,
                "potential_issues_found": [],
                "scenario_id": scenario_id,
                "summary": (
                    f"Demo run for {scenario_id}. Review transcript and recording for "
                    "conversation quality and candidate bugs."
                ),
                "voice_quality_notes": [
                    "Recording downloaded successfully."
                    if recording_path
                    else "No recording was downloaded.",
                    "Transcript contains both sides."
                    if "[Patient Bot" in transcript and "[Athena Agent" in transcript
                    else "Transcript may be incomplete.",
                ],
            },
        )

        return DemoResult(
            scenario_id=scenario_id,
            call_sid=call_sid,
            call_dir=call_dir,
            status=call.status,
            duration_seconds=duration,
        )

    def _wait_for_call_to_finish(self, client: Client, call_sid: str) -> object:
        deadline = time.monotonic() + 360
        while time.monotonic() < deadline:
            call = client.calls(call_sid).fetch()
            print(f"  Call status: {call.status}")
            if call.status in TERMINAL_CALL_STATUSES:
                return call
            time.sleep(10)
        raise RuntimeError(f"Timed out waiting for call {call_sid} to finish.")

    def _download_call_recording(
        self,
        settings: Settings,
        client: Client,
        call_sid: str,
        call_dir: Path,
    ) -> Path | None:
        deadline = time.monotonic() + 90
        recording = None
        while time.monotonic() < deadline:
            recordings = client.recordings.list(call_sid=call_sid, limit=1)
            if recordings:
                recording = recordings[0]
                if recording.status == "completed":
                    break
            time.sleep(5)

        if not recording:
            print("  No recording was available yet.")
            return None

        if recording.status != "completed":
            recording = client.recordings(recording.sid).fetch()
            if recording.status != "completed":
                print(f"  Recording is not completed yet: {recording.status}")
                return None

        recording_url = "https://api.twilio.com" + recording.uri.removesuffix(".json")
        output_path = download_recording(settings, recording_url, call_dir / "recording.mp3")
        write_json(
            call_dir / "recording.json",
            {
                "call_sid": call_sid,
                "duration_seconds": int(recording.duration or 0),
                "recording_format": "mp3",
                "recording_path": "recording.mp3",
                "recording_sid": recording.sid,
            },
        )
        return output_path

    def _get_https_tunnel_to_8000(self) -> str | None:
        try:
            response = httpx.get(NGROK_API_URL, timeout=2)
            response.raise_for_status()
        except httpx.HTTPError:
            return None

        for tunnel in response.json().get("tunnels", []):
            public_url = tunnel.get("public_url", "")
            addr = tunnel.get("config", {}).get("addr", "")
            if public_url.startswith("https://") and _addr_points_to_8000(addr):
                return public_url
        return None

    def _server_is_healthy(self) -> bool:
        try:
            response = httpx.get(f"{SERVER_URL}/health", timeout=2)
            return response.status_code == 200 and response.json().get("status") == "ok"
        except Exception:
            return False

    def _port_8000_is_open(self) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1)
            return sock.connect_ex(("127.0.0.1", 8000)) == 0

    def _update_public_base_url(self, public_url: str) -> None:
        env_path = Path(".env")
        if env_path.exists():
            content = env_path.read_text(encoding="utf-8-sig")
        else:
            content = ""

        lines = content.splitlines()
        updated = False
        changed = False
        next_lines: list[str] = []
        for line in lines:
            if line.startswith("PUBLIC_BASE_URL="):
                updated = True
                new_line = f"PUBLIC_BASE_URL={public_url}"
                next_lines.append(new_line)
                changed = changed or line != new_line
            else:
                next_lines.append(line)

        if not updated:
            next_lines.append(f"PUBLIC_BASE_URL={public_url}")
            changed = True

        if changed:
            env_path.write_text("\n".join(next_lines) + "\n", encoding="utf-8")
            print(f"  Updated .env PUBLIC_BASE_URL={public_url}")
        else:
            print("  .env PUBLIC_BASE_URL is already current.")

    def _stop_process(self, process: subprocess.Popen[bytes] | None, name: str) -> None:
        if not process or process.poll() is not None:
            return
        print(f"  Stopping {name} subprocess...")
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def run_demo(scenario: str | None, batch: bool, limit: int, keep_running: bool) -> list[DemoResult]:
    if batch:
        scenarios = list_scenarios()[:limit]
    elif scenario:
        scenarios = [scenario]
    else:
        raise RuntimeError("Provide --scenario <id> or --batch.")

    runner = DemoRunner(keep_running=keep_running)
    return runner.run(scenarios)


def _addr_points_to_8000(addr: str) -> bool:
    return addr in {"http://localhost:8000", "http://127.0.0.1:8000", "localhost:8000", "127.0.0.1:8000"}


def _decode_process_output(stdout: bytes | None, stderr: bytes | None) -> str:
    return "\n".join(
        part.decode(errors="replace")
        for part in (stdout or b"", stderr or b"")
        if part
    )


def _friendly_ngrok_error(output: str) -> str:
    if "ERR_NGROK_4018" in output or "authtoken" in output.lower():
        return (
            "ngrok is installed but not authenticated. Run "
            "`ngrok config add-authtoken <token>`, then retry `pgai-bot demo`."
        )
    if "too old" in output or "ERR_NGROK_121" in output:
        return "ngrok is too old for this account. Run `ngrok update`, then retry `pgai-bot demo`."
    return f"ngrok failed to start:\n{output.strip()}"


def _friendly_twilio_error(exc: TwilioRestException) -> str:
    message = f"Twilio refused to start the call: {exc.msg}"
    if "Trial accounts may only make calls to verified numbers" in exc.msg:
        message += (
            "\nThis Twilio account appears to be in trial mode. Upgrade/add billing before "
            "calling the Pretty Good AI test number."
        )
    return message


def _creation_flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
