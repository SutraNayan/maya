"""The caller, tested against tiny pretend bots that behave in a known way."""

import asyncio
import base64
import json
import wave
from collections.abc import Awaitable, Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

import numpy as np
import pytest
from websockets.asyncio.server import ServerConnection, serve

from practice_calls import webhook
from practice_calls.audio import FRAME_BYTES, RATE, from_ulaw, save_call, to_ulaw, tone, trim_end
from practice_calls.caller import Call, place
from practice_calls.cli import main
from practice_calls.results import measure, table
from practice_calls.script import CALLS, Script, ScriptError, Turn, load, load_all

Bot = Callable[[ServerConnection, dict[str, Any]], Awaitable[None]]


def make_script(folder: Path, *turns: Turn, noise: str = "none", **expect: str) -> Script:
    script = Script("t", turns or (Turn("Hello", "en-US", 0.1),), noise, dict(expect), folder)
    (folder / "t").mkdir(exist_ok=True)
    for index in range(len(script.turns)):
        (folder / "t" / f"turn-{index}.ulaw").write_bytes(tone(0.4, 300))
    return script


async def call(bot: Bot, script: Script, **options: float) -> Call:
    async with serve(lambda ws: _serve(ws, bot), "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        waits = {"limit_s": 8.0, "greeting_wait_s": 0.3, "reply_wait_s": 0.5} | options
        return await place(script, f"ws://127.0.0.1:{port}", {"token": "abc"}, **waits)


async def _serve(ws: ServerConnection, bot: Bot) -> None:
    await ws.recv()  # connected
    await bot(ws, json.loads(await ws.recv())["start"])


async def send(ws: ServerConnection, audio: bytes) -> None:
    payload = base64.b64encode(audio).decode()
    await ws.send(json.dumps({"event": "media", "media": {"payload": payload}}))


async def listen(ws: ServerConnection) -> None:
    async for _ in ws:
        pass


async def test_a_call_looks_like_twilio(tmp_path: Path) -> None:
    seen: dict[str, Any] = {}

    async def bot(ws: ServerConnection, start: dict[str, Any]) -> None:
        seen.update(start)
        async for raw in ws:
            message = json.loads(raw)
            assert message["streamSid"] == start["streamSid"]
            if message["event"] == "stop":
                seen["stopped"] = True
                return
            assert len(base64.b64decode(message["media"]["payload"])) == FRAME_BYTES

    result = await call(bot, make_script(tmp_path))
    assert result.error is None
    assert seen["customParameters"] == {"token": "abc"}
    assert seen["mediaFormat"] == {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}
    assert seen["stopped"]


async def test_reply_time_starts_when_the_caller_stops(tmp_path: Path) -> None:
    async def bot(ws: ServerConnection, _: dict[str, Any]) -> None:
        heard = 0
        async for raw in ws:
            message = json.loads(raw)
            if message["event"] == "media":
                loud = base64.b64decode(message["media"]["payload"]) != b"\xff" * FRAME_BYTES
                heard = heard + 1 if loud else heard
                if heard and not loud:
                    await asyncio.sleep(0.4)
                    await send(ws, tone(0.2, 440))
                    return await listen(ws)

    result = measure(await call(bot, make_script(tmp_path, reply="yes"), reply_wait_s=2.0))
    assert result.passed
    assert result.replies_s[0] == pytest.approx(0.42, abs=0.12)


async def test_a_silent_bot_fails_and_a_noise_needs_no_answer(tmp_path: Path) -> None:
    async def bot(ws: ServerConnection, _: dict[str, Any]) -> None:
        await listen(ws)

    silent = measure(await call(bot, make_script(tmp_path, reply="yes")))
    assert (silent.passed, silent.note) == (False, "the bot never answered the caller")
    noise = Turn("", "none")
    assert measure(await call(bot, make_script(tmp_path, noise, reply="no"))).passed


@pytest.mark.parametrize("polite", [True, False])
async def test_talking_over_the_bot(tmp_path: Path, polite: bool) -> None:
    async def bot(ws: ServerConnection, _: dict[str, Any]) -> None:
        await send(ws, tone(3.0, 440))
        async for raw in ws:
            message = json.loads(raw)
            if polite and message["event"] == "media":
                if base64.b64decode(message["media"]["payload"]) != b"\xff" * FRAME_BYTES:
                    await ws.send(json.dumps({"event": "clear"}))
                    return await listen(ws)

    turn = Turn("Wait", "en-US", 0.0, barge_in_after_s=0.3)
    made = await call(bot, make_script(tmp_path, turn, stops_when_interrupted="yes"))
    result = measure(made)
    assert result.passed is polite
    if polite:
        assert result.stop_s is not None and result.stop_s < 0.3
        assert sum(len(audio) for _, audio in made.bot) < 1.5 * RATE  # the rest was dropped


async def test_the_bot_hears_itself_on_speakerphone(tmp_path: Path) -> None:
    async def bot(ws: ServerConnection, _: dict[str, Any]) -> None:
        await send(ws, tone(0.5, 440))
        await listen(ws)

    made = await call(bot, make_script(tmp_path, noise="speakerphone_echo"))
    before_speech = [audio for at, audio in made.caller if at < made.turn_starts[0]]
    assert any(audio != b"\xff" * FRAME_BYTES for audio in before_speech)


async def test_how_the_bot_hangs_up(tmp_path: Path) -> None:
    async def politely(ws: ServerConnection, _: dict[str, Any]) -> None:
        await send(ws, tone(0.2, 440))
        await ws.close()

    async def crash(ws: ServerConnection, _: dict[str, Any]) -> None:
        await ws.close(1011)

    async def at_once(ws: ServerConnection, _: dict[str, Any]) -> None:
        await ws.close()

    script = make_script(tmp_path)
    good = await call(politely, script)
    assert good.error is None and good.hung_up_at is not None
    assert (await call(crash, script)).error == "the bot closed the line with an error (1011)"
    assert (await call(at_once, script)).error == "the bot hung up before it said anything"


async def test_a_call_that_never_ends_is_stopped(tmp_path: Path) -> None:
    async def bot(ws: ServerConnection, _: dict[str, Any]) -> None:
        while True:
            await send(ws, tone(0.5, 440))
            await asyncio.sleep(0.4)

    made = await call(bot, make_script(tmp_path), limit_s=1.0)
    assert made.error == "the call was still going after 1 seconds"


async def test_nobody_answers(tmp_path: Path) -> None:
    made = await place(make_script(tmp_path), "ws://127.0.0.1:9")
    assert made.error is not None and made.error.startswith("I couldn't connect")


def test_ulaw_survives_a_round_trip() -> None:
    pcm = np.arange(-32000, 32000, 37, dtype=np.int16)
    back = from_ulaw(to_ulaw(pcm)).astype(np.int32)
    assert np.all(np.abs(back - pcm) <= np.maximum(16, np.abs(pcm.astype(np.int32)) * 0.05))
    assert to_ulaw(np.zeros(3, dtype=np.int16)) == b"\xff\xff\xff"


def test_silence_after_the_last_word_is_dropped() -> None:
    speech = tone(0.5, 300)
    assert len(trim_end(speech + b"\xff" * RATE)) == pytest.approx(len(speech), abs=FRAME_BYTES)


def test_a_saved_call_has_the_caller_left_and_the_bot_right(tmp_path: Path) -> None:
    path = tmp_path / "new" / "call.wav"
    save_call(path, [(0.0, tone(0.5, 300))], [(1.0, tone(0.5, 300))])
    with wave.open(str(path)) as file:
        assert (file.getnchannels(), file.getframerate()) == (2, RATE)
        sound = np.frombuffer(file.readframes(file.getnframes()), dtype="<i2").reshape(-1, 2)
    assert np.abs(sound[:RATE, 0]).max() > 1000 and np.abs(sound[:RATE, 1]).max() == 0
    assert np.abs(sound[RATE:, 1]).max() > 1000


def test_every_script_loads_and_has_its_audio() -> None:
    scripts = load_all()
    assert len(scripts) == len(list(CALLS.glob("*.toml"))) >= 24
    for script in scripts.values():
        assert all(script.turn_audio(index) for index in range(len(script.turns)))
        assert bool(script.noise_audio()) == (script.noise not in ("none", "speakerphone_echo"))


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("id = ", "bad.toml"),
        ('id = "x"', "at least one turn"),
        ('id = "x"\n[[turns]]\ntext = "Hi"', "needs text and language"),
        ('id = "x"\nexpect = {sings = "yes"}\n[[turns]]\ntext="a"\nlanguage="en"', "sings"),
    ],
)
def test_a_broken_script_says_what_is_wrong(tmp_path: Path, text: str, problem: str) -> None:
    (tmp_path / "bad.toml").write_text(text)
    with pytest.raises(ScriptError, match=problem):
        load(tmp_path / "bad.toml")


def test_twilio_signature_matches_twilios_own_example() -> None:
    """The worked example in Twilio's webhook security documentation."""
    fields = [
        ("CallSid", "CA1234567890ABCDE"),
        ("Caller", "+14158675310"),
        ("Digits", "1234"),
        ("From", "+14158675310"),
        ("To", "+18005551212"),
    ]
    url = "https://example.com/myapp.php?foo=1&bar=2"
    assert webhook.signature(url, fields, "12345") == "L/OH5YylLD5NRKLltdqwSvS0BnU="


async def test_the_webhook_is_asked_the_way_twilio_asks() -> None:
    seen: dict[str, str] = {}

    class Server(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 - the library's name
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            seen.update(body=body, signature=self.headers["X-Twilio-Signature"])
            self.send_response(200 if self.path == "/voice" else 403)
            self.end_headers()
            self.wfile.write(
                b'<Response><Connect><Stream url="wss://bot.example/s?a=1&amp;b=2">'
                b'<Parameter name="token" value="t1"/></Stream></Connect></Response>'
            )

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Server)
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        stream = await webhook.answer(base + "/voice", "secret")
        with pytest.raises(webhook.WebhookError, match="403"):
            await webhook.answer(base + "/other", "secret")
    finally:
        server.shutdown()
    assert stream == webhook.Stream("wss://bot.example/s?a=1&b=2", {"token": "t1"})
    assert "From=%2B15550100199" in seen["body"] and seen["signature"]
    with pytest.raises(webhook.WebhookError, match="no <Stream>"):
        webhook.read_twiml("<Response/>")
    with pytest.raises(webhook.WebhookError, match="http"):
        await webhook.answer("ftp://x", "secret")


def test_the_whole_tool_on_the_sample_bot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = ["language-english", "interrupt-greeting", "noise-door-only"]
    assert main(["--sample", "--recordings", str(tmp_path), *calls]) == 0
    assert "2 of 2 checks passed." in capsys.readouterr().out
    assert {path.stem for path in tmp_path.glob("*.wav")} == set(calls)


def test_the_command_line_explains_itself(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    assert main(["--list"]) == 0
    assert "language-spanish: Hola" in capsys.readouterr().out
    for wrong in (["--sample", "nope"], ["--webhook", "https://x.example"], []):
        with pytest.raises(SystemExit):
            main(wrong)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    assert main(["--webhook", "http://127.0.0.1:9", "language-english"]) == 1
    out = capsys.readouterr().out
    assert "I couldn't reach the server" in out and "secret" not in out


def test_the_table_is_plain() -> None:
    call = Call(
        load_all()["explain-term"], bot_arrived=[0.5, 5.0], turn_starts=[2.0], turn_ends=[4]
    )
    assert "| explain-term | 0.5 s | 1.0 s | – | pass |  |" in table([measure(call)])
