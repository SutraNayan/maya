"""A tiny stand-in bot, so you can try the tool with no accounts and no AI.

It "speaks" in soft tones: a greeting, then an answer each time the caller stops talking. It stops
when it's interrupted. It understands nothing, so it answers a barking dog as happily as a buyer.
"""

import asyncio
import base64
import json
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any, cast

from websockets.asyncio.server import ServerConnection, serve

from practice_calls.audio import FRAME_BYTES, FRAME_S, loudness, tone

LOUD = 500.0  # louder than this counts as someone talking
TALK_FRAMES = 5  # 0.1 s of talking before it counts, so a click doesn't
QUIET_FRAMES = 35  # 0.7 s of quiet means the caller has finished


class _Bot:
    def __init__(self, ws: ServerConnection) -> None:
        self.ws = ws
        self.stream = ""
        self.speaking: asyncio.Task[None] | None = None
        self.loud = self.quiet = 0
        self.caller_talking = False

    async def _speak(self, audio: bytes) -> None:
        tick = time.monotonic()
        for i in range(0, len(audio), FRAME_BYTES):
            payload = base64.b64encode(audio[i : i + FRAME_BYTES]).decode()
            await self.ws.send(
                json.dumps(
                    {"event": "media", "streamSid": self.stream, "media": {"payload": payload}}
                )
            )
            tick += FRAME_S
            await asyncio.sleep(max(0.0, tick - time.monotonic()))

    def say(self, hertz: float, seconds: float) -> None:
        self.speaking = asyncio.create_task(self._speak(tone(seconds, hertz)))

    async def _stop_speaking(self) -> None:
        if self.speaking and not self.speaking.done():
            self.speaking.cancel()
            await self.ws.send(json.dumps({"event": "clear", "streamSid": self.stream}))

    async def hear(self, frame: bytes) -> None:
        if loudness(frame) > LOUD:
            self.loud, self.quiet = self.loud + 1, 0
            if self.loud == TALK_FRAMES:
                self.caller_talking = True
                await self._stop_speaking()
        else:
            self.quiet += 1
            if self.quiet == QUIET_FRAMES:
                self.loud = 0
                if self.caller_talking:
                    self.caller_talking = False
                    self.say(330, 5.0)


async def _answer(ws: ServerConnection) -> None:
    bot = _Bot(ws)
    async for raw in ws:
        message = cast(dict[str, Any], json.loads(raw))
        if message["event"] == "start":
            bot.stream = message["start"]["streamSid"]
            bot.say(440, 3.0)
        elif message["event"] == "media":
            await bot.hear(base64.b64decode(message["media"]["payload"]))
        elif message["event"] == "stop":
            break
    if bot.speaking:
        bot.speaking.cancel()


@asynccontextmanager
async def running() -> AsyncGenerator[str]:
    """Run the sample bot on this computer and give its address."""
    async with serve(_answer, "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        yield f"ws://127.0.0.1:{port}"
