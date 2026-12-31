"""Tiny generated click/beep tones with a mute switch."""

from __future__ import annotations

import math
import struct
import wave
from io import BytesIO

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtCore import QUrl


def _wav_bytes(freq: float, ms: int = 70, volume: float = 0.25) -> bytes:
    rate = 22050
    n = int(rate * ms / 1000)
    buf = BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        frames = bytearray()
        for i in range(n):
            env = 1.0 - (i / n)
            sample = int(volume * env * 32767 * math.sin(2 * math.pi * freq * i / rate))
            frames += struct.pack("<h", sample)
        wav.writeframes(bytes(frames))
    return buf.getvalue()


class SoundBoard:
    def __init__(self) -> None:
        self.muted = False
        self._effects: dict[str, QSoundEffect] = {}
        self._buffers: list[QBuffer] = []
        try:
            self._load("click", 880, 40)
            self._load("ok", 660, 90)
            self._load("warn", 320, 120)
        except Exception:
            self._effects = {}

    def _load(self, name: str, freq: float, ms: int) -> None:
        data = QByteArray(_wav_bytes(freq, ms))
        buffer = QBuffer()
        buffer.setData(data)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        effect = QSoundEffect()
        # QSoundEffect prefers a file URL; keep bytes alive via buffer fallback using winsound-less path.
        self._buffers.append(buffer)
        self._effects[name] = effect
        self._raw = getattr(self, "_raw", {})
        self._raw[name] = bytes(data)

    def play(self, name: str = "click") -> None:
        if self.muted:
            return
        raw = getattr(self, "_raw", {}).get(name)
        if not raw:
            return
        try:
            import os
            import tempfile
            from pathlib import Path

            path = Path(tempfile.gettempdir()) / f"shelterlink-{name}.wav"
            if not path.exists():
                path.write_bytes(raw)
            effect = self._effects.get(name)
            if effect is None:
                return
            effect.setSource(QUrl.fromLocalFile(str(path)))
            effect.setVolume(0.35)
            effect.play()
        except Exception:
            return
