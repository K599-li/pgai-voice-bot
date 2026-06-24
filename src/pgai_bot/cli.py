import argparse
import json
from pathlib import Path
from typing import NoReturn

from pgai_bot.scenarios import list_scenarios, load_scenario


def main() -> None:
    parser = argparse.ArgumentParser(prog="pgai-bot")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("server", help="Run the local Twilio webhook/media server.")
    subparsers.add_parser("scenarios", help="List available scenario IDs.")
    subparsers.add_parser("doctor", help="Check local setup before placing calls.")

    call_parser = subparsers.add_parser("call", help="Start one scenario call.")
    call_parser.add_argument("--scenario", required=True)

    batch_parser = subparsers.add_parser("batch", help="Start a batch of scenario calls.")
    batch_parser.add_argument("--limit", type=int, default=10)

    demo_parser = subparsers.add_parser("demo", help="Run server, ngrok, and call flow together.")
    demo_parser.add_argument("--scenario")
    demo_parser.add_argument("--batch", action="store_true")
    demo_parser.add_argument("--limit", type=int, default=10)
    demo_parser.add_argument("--keep-running", action="store_true")

    recording_parser = subparsers.add_parser("download-recording", help="Download a Twilio recording.")
    recording_parser.add_argument("--recording-url", required=True)
    recording_parser.add_argument("--output", required=True)

    args = parser.parse_args()

    if args.command == "server":
        import uvicorn

        uvicorn.run("pgai_bot.server:app", host="0.0.0.0", port=8000, reload=True)
    elif args.command == "scenarios":
        for scenario_id in list_scenarios():
            print(scenario_id)
    elif args.command == "doctor":
        from pgai_bot.config import get_settings
        from pgai_bot.doctor import run_checks

        checks = run_checks(get_settings())
        for check in checks:
            print(check.render())
        if not all(check.ok for check in checks):
            raise SystemExit(1)
    elif args.command == "call":
        from pgai_bot.config import get_settings

        settings = get_settings()
        scenario = load_scenario(args.scenario)
        call_sid = _start_call_or_exit(settings, scenario)
        print(f"Started call {call_sid} for scenario {scenario.id}")
    elif args.command == "batch":
        from pgai_bot.config import get_settings

        settings = get_settings()
        for scenario_id in list_scenarios()[: args.limit]:
            scenario = load_scenario(scenario_id)
            call_sid = _start_call_or_exit(settings, scenario)
            print(f"Started call {call_sid} for scenario {scenario.id}")
    elif args.command == "demo":
        from pgai_bot.demo import run_demo

        try:
            results = run_demo(
                scenario=args.scenario,
                batch=args.batch,
                limit=args.limit,
                keep_running=args.keep_running,
            )
        except RuntimeError as exc:
            print(f"Demo failed: {exc}")
            raise SystemExit(1) from exc

        for result in results:
            print(
                f"{result.scenario_id}: {result.status} "
                f"({result.duration_seconds}s) -> {result.call_dir}"
            )
    elif args.command == "download-recording":
        from pgai_bot.config import get_settings
        from pgai_bot.recordings import download_recording

        output_path = download_recording(
            settings=get_settings(),
            recording_url=args.recording_url,
            output_path=Path(args.output),
        )
        print(json.dumps({"recording_path": str(output_path)}, indent=2))

def _start_call_or_exit(settings: object, scenario: object) -> str | NoReturn:
    from twilio.base.exceptions import TwilioRestException

    from pgai_bot.caller import start_call

    try:
        return start_call(settings, scenario)
    except TwilioRestException as exc:
        print(f"Twilio refused to start the call: {exc.msg}")
        if "Trial accounts may only make calls to verified numbers" in exc.msg:
            print(
                "This Twilio account appears to be in trial mode. Upgrade/add billing before "
                "calling the Pretty Good AI test number."
            )
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
