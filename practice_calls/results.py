"""What the calls show: how fast the bot is, and whether each check passed."""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median

from practice_calls.caller import Call


@dataclass(frozen=True)
class Result:
    id: str
    pickup_s: float | None  # from the call starting to the bot's first sound
    replies_s: tuple[float, ...]  # from the caller finishing to the bot's first sound
    stop_s: float | None  # from the caller talking over the bot until it stops
    passed: bool | None  # None when the script has nothing to check
    note: str


def _replies(call: Call) -> list[float | None]:
    waits: list[float | None] = []
    for index, end in enumerate(call.turn_ends):
        later = call.turn_starts[index + 1] if index + 1 < len(call.turn_starts) else float("inf")
        after = [at for at in call.bot_arrived if end < at < later]
        waits.append(after[0] - end if after else None)
    return waits


def _stop(call: Call) -> float | None:
    for start, turn in zip(call.turn_starts, call.script.turns, strict=False):
        if turn.barge_in_after_s is not None:
            cleared = [at for at in call.cleared if at >= start]
            return cleared[0] - start if cleared else None
    return None


def _check(call: Call, last_reply: float | None, stop: float | None) -> tuple[bool | None, str]:
    if call.error:
        return False, call.error
    match call.script.expect:
        case {"reply": "yes"} if last_reply is None:
            return False, "the bot never answered the caller"
        case {"reply": "no"} if last_reply is not None:
            return False, "the bot answered a noise that wasn't a question"
        case {"stops_when_interrupted": "yes"} if stop is None:
            return False, "the bot kept talking over the caller"
        case expect:
            return (True, "") if expect else (None, "nothing to check; listen to the recording")


def measure(call: Call) -> Result:
    replies = _replies(call)
    stop = _stop(call)
    passed, note = _check(call, replies[-1] if replies else None, stop)
    first = call.bot_arrived[0] if call.bot_arrived else None
    return Result(
        call.script.id, first, tuple(r for r in replies if r is not None), stop, passed, note
    )


def _seconds(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f} s"


def table(results: Sequence[Result]) -> str:
    word = {True: "pass", False: "FAIL", None: "–"}
    lines = ["| Call | Picked up | Replied | Stopped | Check | Note |", "|---|---|---|---|---|---|"]
    for r in results:
        reply = _seconds(median(r.replies_s) if r.replies_s else None)
        cells = [r.id, _seconds(r.pickup_s), reply, _seconds(r.stop_s), word[r.passed], r.note]
        lines.append("| " + " | ".join(cells) + " |")
    checked = [r for r in results if r.passed is not None]
    lines += ["", f"{sum(bool(r.passed) for r in checked)} of {len(checked)} checks passed."]
    return "\n".join(lines)
