"""Phone audio: 8 kHz μ-law, the format Twilio sends and expects."""

import wave
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

RATE = 8000
FRAME_BYTES = 160  # 20 ms, Twilio's frame size
FRAME_S = 0.02
SILENCE = b"\xff"

Pcm = NDArray[np.int16]

_BIAS, _CLIP = 0x84, 32635


def _decode_table() -> Pcm:
    codes = ~np.arange(256, dtype=np.int32) & 0xFF
    size = (((codes & 0x0F) << 3) + _BIAS) << ((codes >> 4) & 0x07)
    return np.where(codes & 0x80, _BIAS - size, size - _BIAS).astype(np.int16)


_TABLE = _decode_table()


def from_ulaw(data: bytes) -> Pcm:
    return _TABLE[np.frombuffer(data, dtype=np.uint8)]


def to_ulaw(pcm: Pcm) -> bytes:
    """G.711 μ-law encoding."""
    wide = pcm.astype(np.int32)
    sign = np.where(wide < 0, 0x80, 0)
    size = np.minimum(np.abs(wide), _CLIP) + _BIAS
    exponent = np.floor(np.log2(size)).astype(np.int32) - 7
    mantissa = (size >> (exponent + 3)) & 0x0F
    return (~(sign | (exponent << 4) | mantissa) & 0xFF).astype(np.uint8).tobytes()


def tone(seconds: float, hertz: float, level: int = 6000) -> bytes:
    """A soft tone in μ-law. The sample bot "speaks" with these."""
    t = np.arange(int(seconds * RATE)) / RATE
    fade = np.minimum(1.0, np.minimum(t, seconds - t) / 0.02)
    return to_ulaw((np.sin(2 * np.pi * hertz * t) * fade * level).astype(np.int16))


def trim_end(data: bytes) -> bytes:
    """Drop the silence after the last word, so a reply is timed from when the caller stops."""
    frames = [data[i : i + FRAME_BYTES] for i in range(0, len(data), FRAME_BYTES)]
    levels = [loudness(frame) for frame in frames]
    quiet = max(levels, default=0.0) * 0.03
    last = max((i for i, level in enumerate(levels) if level > quiet), default=len(frames) - 1)
    return b"".join(frames[: last + 1])


def loudness(data: bytes) -> float:
    pcm = from_ulaw(data).astype(np.float64)
    return float(np.sqrt(np.mean(pcm * pcm))) if pcm.size else 0.0


def save_call(
    path: Path, caller: list[tuple[float, bytes]], bot: list[tuple[float, bytes]]
) -> None:
    """Save a call as a WAV file: the caller on the left, the bot on the right.

    Each piece is (seconds from the start of the call, μ-law audio).
    """
    end = max((at + len(data) / RATE for at, data in [*caller, *bot]), default=0.0)
    both = np.zeros((int(end * RATE) + RATE, 2), dtype=np.int16)
    for side, pieces in enumerate((caller, bot)):
        for at, data in pieces:
            start = int(at * RATE)
            both[start : start + len(data), side] = from_ulaw(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(both.astype("<i2").tobytes())
