import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx

from pgai_bot.config import ASSESSMENT_NUMBER, Settings


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str

    def render(self) -> str:
        status = "OK" if self.ok else "MISSING"
        return f"[{status}] {self.name}: {self.detail}"


def run_checks(settings: Settings) -> list[CheckResult]:
    checks = [
        CheckResult(
            "OPENAI_API_KEY",
            bool(settings.openai_api_key),
            "set" if settings.openai_api_key else "add your OpenAI API key to .env",
        ),
        CheckResult(
            "TWILIO_ACCOUNT_SID",
            bool(settings.twilio_account_sid),
            "set" if settings.twilio_account_sid else "add your Twilio Account SID to .env",
        ),
        CheckResult(
            "TWILIO_AUTH_TOKEN",
            bool(settings.twilio_auth_token),
            "set" if settings.twilio_auth_token else "add your Twilio Auth Token to .env",
        ),
        CheckResult(
            "TWILIO_FROM_NUMBER",
            bool(settings.twilio_from_number),
            "set" if settings.twilio_from_number else "add your single Twilio caller number",
        ),
        CheckResult(
            "PGAI_TEST_NUMBER",
            settings.pgai_test_number == ASSESSMENT_NUMBER,
            settings.pgai_test_number,
        ),
        CheckResult(
            "PUBLIC_BASE_URL",
            settings.public_base_url.startswith("https://"),
            settings.public_base_url or "start a tunnel and set its HTTPS URL",
        ),
        _check_ngrok(),
        _check_local_server(),
    ]
    return checks


def find_ngrok() -> str | None:
    if path := shutil.which("ngrok"):
        return path

    local_app_data = Path.home() / "AppData" / "Local"
    package_root = local_app_data / "Microsoft" / "WinGet" / "Packages"
    matches = sorted(package_root.glob("Ngrok.Ngrok_*/*ngrok.exe"))
    if matches:
        return str(matches[-1])

    return None


def _check_ngrok() -> CheckResult:
    path = find_ngrok()
    return CheckResult(
        "ngrok",
        path is not None,
        path or "not found; install ngrok or use another HTTPS tunnel",
    )


def _check_local_server() -> CheckResult:
    try:
        response = httpx.get("http://127.0.0.1:8000/health", timeout=2)
        response.raise_for_status()
    except Exception as exc:
        return CheckResult("local server", False, f"not reachable on 127.0.0.1:8000 ({exc})")
    return CheckResult("local server", True, "http://127.0.0.1:8000/health returned ok")
