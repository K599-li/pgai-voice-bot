from pathlib import Path

import httpx

from pgai_bot.config import Settings


def download_recording(settings: Settings, recording_url: str, output_path: Path) -> Path:
    if not settings.twilio_account_sid or not settings.twilio_auth_token:
        raise RuntimeError("TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN are required")

    url = recording_url
    if not url.endswith(".mp3"):
        url = f"{url}.mp3"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with httpx.stream(
        "GET",
        url,
        auth=(settings.twilio_account_sid, settings.twilio_auth_token),
        timeout=60,
    ) as response:
        response.raise_for_status()
        with output_path.open("wb") as handle:
            for chunk in response.iter_bytes():
                handle.write(chunk)
    return output_path

