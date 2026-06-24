from twilio.rest import Client
from twilio.twiml.voice_response import Connect, Parameter, Stream, VoiceResponse

from pgai_bot.artifacts import new_call_dir, write_json
from pgai_bot.config import ASSESSMENT_NUMBER, Settings
from pgai_bot.scenarios import Scenario


def build_twiml(settings: Settings, scenario: Scenario) -> str:
    response = VoiceResponse()
    connect = Connect()
    stream = Stream(url=f"{settings.public_ws_base_url}/twilio/media")
    stream.append(Parameter(name="scenario_id", value=scenario.id))
    connect.append(stream)
    response.append(connect)
    return str(response)


def start_call(settings: Settings, scenario: Scenario) -> str:
    settings.require_calling_config()
    if settings.pgai_test_number != ASSESSMENT_NUMBER:
        raise RuntimeError(f"Refusing to call anything except {ASSESSMENT_NUMBER}")

    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    twiml = build_twiml(settings, scenario)
    call = client.calls.create(
        to=settings.pgai_test_number,
        from_=settings.twilio_from_number,
        twiml=twiml,
        record=True,
        recording_channels="dual",
        recording_status_callback=f"{settings.public_base_url}/twilio/recording",
        recording_status_callback_event=["completed"],
        status_callback=f"{settings.public_base_url}/twilio/status",
        status_callback_event=["initiated", "ringing", "answered", "completed"],
    )

    call_dir = new_call_dir(settings.call_output_dir, scenario.id, call.sid)
    write_json(
        call_dir / "metadata.json",
        {
            "call_sid": call.sid,
            "scenario_id": scenario.id,
            "to": settings.pgai_test_number,
            "from": settings.twilio_from_number,
            "status": getattr(call, "status", None),
        },
    )
    (call_dir / "transcript.txt").write_text("", encoding="utf-8")
    return call.sid
