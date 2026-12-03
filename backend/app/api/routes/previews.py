"""Serve the project's generated demo previews with byte-range support."""

import math
import tempfile
import wave
from array import array
from functools import lru_cache
from pathlib import Path
from sys import byteorder
from threading import Lock

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(tags=["previews"])
SAMPLE_RATE = 16_000
STEP_SAMPLES = 6_000
TRACKS = {
    "night-bus": (57, 60, 64, 62, 60, 57, 55, 57, 57, 60, 64, 67, 64, 60, 55, 57),
    "glass-avenue": (64, 67, 72, 67, 65, 69, 74, 69, 67, 71, 76, 71, 65, 69, 67, 64),
    "parking-lot-stars": (
        72,
        69,
        67,
        64,
        71,
        67,
        64,
        62,
        69,
        67,
        64,
        60,
        62,
        64,
        67,
        69,
    ),
    "blue-kitchen": (53, 57, 60, 65, 62, 60, 57, 55, 57, 60, 64, 69, 67, 64, 60, 53),
    "paper-sun": (60, 64, 67, 72, 67, 64, 65, 69, 67, 71, 74, 72, 69, 65, 64, 60),
}
render_lock = Lock()


@lru_cache(maxsize=1)
def preview_directory():
    return tempfile.TemporaryDirectory(prefix="music-preview-")


def render_preview(path: Path, notes: tuple[int, ...]):
    samples = array("h")
    for midi in notes * 4:
        frequency = 440 * 2 ** ((midi - 69) / 12)
        phase_per_sample = math.tau * frequency / SAMPLE_RATE
        for index in range(STEP_SAMPLES):
            phase = phase_per_sample * index
            envelope = min(index / 200, 1, (STEP_SAMPLES - index) / 1000)
            tone = math.sin(phase) + 0.25 * math.sin(2 * phase)
            samples.append(int(4200 * envelope * tone))
    if byteorder == "big":
        samples.byteswap()
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(SAMPLE_RATE)
        stream.writeframes(samples.tobytes())


@router.get("/previews/{track}.wav", response_class=FileResponse)
def demo_preview(track: str):
    if track not in TRACKS:
        raise HTTPException(404, "Preview not found")
    with render_lock:
        path = Path(preview_directory().name) / f"{track}.wav"
        if not path.is_file():
            render_preview(path, TRACKS[track])
    return FileResponse(path, media_type="audio/wav")
