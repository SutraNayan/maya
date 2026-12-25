"""The pretend caller. It talks to a bot exactly the way Twilio Media Streams does.

It opens a WebSocket, sends Twilio's `connected` and `start` messages, then streams the caller's
voice in 20 ms pieces, in real time. It notes when the bot's audio arrives, so the numbers mean
the same as they would on a real call.
"""

import asyncio
import base64
import json
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from typing import Any, cast

import numpy as np
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from practice_calls.audio import FRAME_BYTES, FRAME_S, RATE, SILENCE, from_ulaw, to_ulaw
from practice_calls.script import ECHO, Script

QUIET_S = 1.2  # the bot counts as finished after this long with nothing left to play
CLOSE_WAIT_S = 2.0
ECHO_GAIN = 10 ** (-15 / 20)
NORMAL_CLOSE = (1000, 1001)

Piece = tuple[float, bytes]  # (seconds from the start of the call, μ-law audio)


@dataclass
class Call:
    """What happened on one practice call. Times are seconds from the start of the call."""

    script: Script
    caller: list[Piece] = field(default_factory=list[Piece])
    bot: list[Piece] = field(default_factory=list[Piece])
    bot_arrived: list[float] = field(default_factory=list[float])
    turn_starts: list[float] = field(default_factory=list[float])
    turn_ends: list[float] = field(default_factory=list[float])
    cleared: list[float] = field(default_factory=list[float])
    hung_up_at: float | None = None
    error: str | None = None


class _Line:
    def __init__(self, ws: ClientConnection, call: Call, waits: tuple[float, float]) -> None:
        self.ws, self.call = ws, call
        self.greeting_wait_s, self.reply_wait_s = waits
        self.stream = "MZ" + uuid.uuid4().hex
        self.began = time.monotonic()
        self.speech = b""
        self.said = asyncio.Event()
        self.closed = asyncio.Event()
        self.bot_done_at = 0.0
        self.echo: deque[bytes] = deque(maxlen=500)
        self.noise = call.script.noise_audio()
        self.noise_at = 0

    def now(self) -> float:
        return time.monotonic() - self.began

    async def send(self, message: dict[str, Any]) -> None:
        await self.ws.send(json.dumps({**message, "streamSid": self.stream}))

    def _background(self) -> bytes:
        if self.call.script.noise == ECHO:
            return self.echo.popleft() if self.echo else SILENCE * FRAME_BYTES
        if len(self.noise) < FRAME_BYTES:
            return SILENCE * FRAME_BYTES
        if self.noise_at + FRAME_BYTES > len(self.noise):
            self.noise_at = 0
        self.noise_at += FRAME_BYTES
        return self.noise[self.noise_at - FRAME_BYTES : self.noise_at]

    def _next_frame(self) -> bytes:
        if not self.speech:
            return self._background()
        frame, self.speech = self.speech[:FRAME_BYTES], self.speech[FRAME_BYTES:]
        return frame.ljust(FRAME_BYTES, SILENCE)

    async def talk(self) -> None:
        """Send one 20 ms piece every 20 ms: the caller's words, or the noise between them."""
        tick = time.monotonic()
        while True:
            speaking = bool(self.speech)
            frame = self._next_frame()
            self.call.caller.append((self.now(), frame))
            payload = base64.b64encode(frame).decode()
            await self.send({"event": "media", "media": {"payload": payload}})
            if speaking and not self.speech:
                self.call.turn_ends.append(self.now())
                self.said.set()
            tick += FRAME_S
            await asyncio.sleep(max(0.0, tick - time.monotonic()))

    def _hear(self, audio: bytes) -> None:
        now = self.now()
        self.call.bot_arrived.append(now)
        self.bot_done_at = max(now, self.bot_done_at)
        self.call.bot.append((self.bot_done_at, audio))
        self.bot_done_at += len(audio) / RATE
        if self.call.script.noise == ECHO:
            quiet = to_ulaw((from_ulaw(audio) * ECHO_GAIN).astype(np.int16))
            for i in range(0, len(quiet), FRAME_BYTES):
                self.echo.append(quiet[i : i + FRAME_BYTES].ljust(FRAME_BYTES, SILENCE))

    def _clear(self) -> None:
        """The bot was interrupted: drop whatever it had queued but not played yet."""
        now = self.now()
        self.call.cleared.append(now)
        kept = [(at, data[: max(0, int((now - at) * RATE))]) for at, data in self.call.bot]
        self.call.bot = [(at, data) for at, data in kept if data]
        self.bot_done_at = now
        self.echo.clear()

    async def listen(self) -> None:
        async for raw in self.ws:
            message = cast(dict[str, Any], json.loads(raw))
            match message.get("event"):
                case "media":
                    self._hear(base64.b64decode(message["media"]["payload"]))
                case "clear":
                    self._clear()
                case "mark":  # Twilio sends a mark back once the audio before it has played
                    await self.send({"event": "mark", "mark": message.get("mark", {})})
                case _:
                    pass

    async def _bot_finishes(self, since: float, wait_s: float) -> None:
        """Wait for a reply that starts after `since` and ends, or give up after wait_s."""
        while True:
            await asyncio.sleep(FRAME_S)
            replied = bool(self.call.bot_arrived) and self.call.bot_arrived[-1] > since
            if replied and self.now() > self.bot_done_at + QUIET_S:
                return
            if not replied and self.now() - since > wait_s:
                return

    async def _bot_is_talking(self, since: float, seconds: float) -> None:
        """Wait until the bot has talked for `seconds`, to talk over it."""
        while self.now() - since < self.reply_wait_s:
            await asyncio.sleep(FRAME_S)
            heard = [at for at in self.call.bot_arrived if at > since]
            if heard and self.now() - heard[0] >= seconds:
                return

    async def _say(self, index: int) -> None:
        self.said.clear()
        self.call.turn_starts.append(self.now())
        self.speech = self.call.script.turn_audio(index)
        await self.said.wait()

    async def follow_script(self) -> None:
        turns = self.call.script.turns
        since = 0.0
        if turns[0].barge_in_after_s is None:  # hear the greeting out first
            await self._bot_finishes(since, self.greeting_wait_s)
        for index, turn in enumerate(turns):
            if turn.barge_in_after_s is not None:
                await self._bot_is_talking(since, turn.barge_in_after_s)
            await self._say(index)
            since = self.call.turn_ends[-1]
            following = turns[index + 1] if index + 1 < len(turns) else None
            if following is None or following.barge_in_after_s is None:
                await self._bot_finishes(since, self.reply_wait_s)
                await asyncio.sleep(turn.pause_after_s if turn.language != "none" else 0)

    async def start(self, parameters: dict[str, str]) -> None:
        await self.ws.send(
            json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"})
        )
        self.began = time.monotonic()
        details = {
            "streamSid": self.stream,
            "callSid": "CA" + uuid.uuid4().hex,
            "accountSid": "AC" + "0" * 32,
            "tracks": ["inbound"],
            "customParameters": parameters,
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": RATE, "channels": 1},
        }
        await self.send({"event": "start", "start": details})


async def _run(line: _Line, parameters: dict[str, str]) -> None:
    """Follow the script until it ends or the bot hangs up, whichever comes first."""
    await line.start(parameters)
    script = asyncio.create_task(line.follow_script())
    tasks = [script, asyncio.create_task(line.listen()), asyncio.create_task(line.talk())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            problem = task.exception()
            if problem is not None and not isinstance(problem, ConnectionClosed):
                raise problem
        if script not in done:  # the bot closed the line
            line.call.hung_up_at = line.now()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def _close_problem(call: Call, code: int | None) -> str | None:
    if call.hung_up_at is None:
        return None
    if code not in NORMAL_CLOSE:
        return f"the bot closed the line with an error ({code})"
    return None if call.bot_arrived else "the bot hung up before it said anything"


async def place(
    script: Script,
    url: str,
    parameters: dict[str, str] | None = None,
    *,
    limit_s: float = 90.0,
    greeting_wait_s: float = 8.0,
    reply_wait_s: float = 10.0,
) -> Call:
    """Make one practice call. Connection problems are recorded on the call, never raised."""
    call = Call(script)
    try:
        async with connect(url, open_timeout=5, close_timeout=CLOSE_WAIT_S) as ws:
            line = _Line(ws, call, (greeting_wait_s, reply_wait_s))
            try:
                await asyncio.wait_for(_run(line, parameters or {}), limit_s)
            except TimeoutError:
                call.error = f"the call was still going after {limit_s:.0f} seconds"
            if call.hung_up_at is None:
                await line.send({"event": "stop", "stop": {}})
        call.error = call.error or _close_problem(call, ws.close_code)
    except ConnectionClosed:
        call.error = call.error or "the bot dropped the line"
    except (OSError, WebSocketException, TimeoutError) as problem:
        call.error = f"I couldn't connect to the bot ({type(problem).__name__})"
    return call
