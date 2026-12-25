"""Practice call scripts: what the caller says, in which language, and what should happen."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from practice_calls.audio import trim_end

CALLS = Path(__file__).with_name("calls")
# What the tool can tell from the sound of the call alone.
CHECKS: dict[str, tuple[str, ...]] = {
    "reply": ("yes", "no"),
    "stops_when_interrupted": ("yes",),
}
ECHO = "speakerphone_echo"


class ScriptError(Exception):
    """A script can't be used. The message names the file and the problem."""


@dataclass(frozen=True)
class Turn:
    text: str
    language: str  # "none" is a turn with no words, only the background noise
    pause_after_s: float = 1.5
    barge_in_after_s: float | None = None  # talk over the bot, this long after it starts


@dataclass(frozen=True)
class Script:
    id: str
    turns: tuple[Turn, ...]
    noise: str = "none"
    expect: dict[str, str] = field(default_factory=dict[str, str])
    folder: Path = CALLS / "audio"

    def turn_audio(self, index: int) -> bytes:
        audio = (self.folder / self.id / f"turn-{index}.ulaw").read_bytes()
        return audio if self.turns[index].language == "none" else trim_end(audio)

    def noise_audio(self) -> bytes:
        path = self.folder / self.id / "noise.ulaw"
        return path.read_bytes() if path.exists() else b""


def _turn(path: Path, raw: dict[str, Any]) -> Turn:
    if not isinstance(raw.get("text"), str) or not isinstance(raw.get("language"), str):
        raise ScriptError(f"{path.name}: every turn needs text and language")
    barge = raw.get("barge_in_after_s")
    return Turn(
        text=raw["text"],
        language=raw["language"],
        pause_after_s=float(raw.get("pause_after_s", 1.5)),
        barge_in_after_s=None if barge is None else float(barge),
    )


def load(path: Path) -> Script:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as problem:
        raise ScriptError(f"{path.name}: {problem}") from None
    turns = cast(list[dict[str, Any]], data.get("turns", []))
    if not data.get("id") or not turns:
        raise ScriptError(f"{path.name}: a script needs an id and at least one turn")
    expect = {str(k): str(v) for k, v in data.get("expect", {}).items()}
    for name, value in expect.items():
        if value not in CHECKS.get(name, ()):
            raise ScriptError(f"{path.name}: I don't know the check {name} = {value!r}")
    return Script(
        id=data["id"],
        turns=tuple(_turn(path, raw) for raw in turns),
        noise=str(data.get("noise", "none")),
        expect=expect,
        folder=path.parent / "audio",
    )


def load_all(folder: Path = CALLS) -> dict[str, Script]:
    scripts = [load(path) for path in sorted(folder.glob("*.toml"))]
    return {script.id: script for script in scripts}
