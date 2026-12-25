"""Make practice calls to a voice bot and show how it did."""

import argparse
import asyncio
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from practice_calls.audio import save_call
from practice_calls.caller import Call, place
from practice_calls.results import Result, measure, table
from practice_calls.sample_bot import running
from practice_calls.script import Script, load_all
from practice_calls.webhook import WebhookError, answer


async def _one(script: Script, args: argparse.Namespace, sample: str | None) -> Call:
    if args.webhook:
        try:
            stream = await answer(args.webhook, os.environ["TWILIO_AUTH_TOKEN"])
        except WebhookError as problem:
            return Call(script, error=str(problem))
        return await place(script, stream.url, stream.parameters)
    return await place(script, sample or args.stream)


async def _all(scripts: Sequence[Script], args: argparse.Namespace, sample: str | None) -> int:
    results: list[Result] = []
    for script in scripts:  # one at a time, like one phone line
        print(f"Calling: {script.id}", file=sys.stderr)
        call = await _one(script, args, sample)
        if args.recordings:
            save_call(args.recordings / f"{script.id}.wav", call.caller, call.bot)
        results.append(measure(call))
    print(table(results))
    return 1 if any(result.passed is False for result in results) else 0


async def _run(scripts: Sequence[Script], args: argparse.Namespace) -> int:
    if not args.sample:
        return await _all(scripts, args, None)
    async with running() as address:
        return await _all(scripts, args, address)


def main(argv: Sequence[str] | None = None) -> int:
    known = load_all()
    parser = argparse.ArgumentParser(prog="python -m practice_calls", description=__doc__)
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--list", action="store_true", help="show the practice calls and stop")
    where.add_argument("--sample", action="store_true", help="call the built-in sample bot")
    where.add_argument("--stream", metavar="URL", help="your bot's Media Streams address (wss://)")
    where.add_argument(
        "--webhook",
        metavar="URL",
        help="your bot's voice webhook; needs TWILIO_AUTH_TOKEN in the environment",
    )
    parser.add_argument("--recordings", type=Path, metavar="FOLDER", help="save each call as a WAV")
    parser.add_argument("calls", nargs="*", metavar="CALL", help="which calls (default: all)")
    args = parser.parse_args(argv)
    if args.list:
        for script in known.values():
            print(f"{script.id}: {next((t.text for t in script.turns if t.text), 'no words')}")
        return 0
    if unknown := [name for name in args.calls if name not in known]:
        parser.error(f"I don't know this call: {', '.join(unknown)}. See --list.")
    if args.webhook and not os.environ.get("TWILIO_AUTH_TOKEN"):
        parser.error("--webhook needs TWILIO_AUTH_TOKEN in the environment")
    return asyncio.run(_run([known[name] for name in args.calls or known], args))
