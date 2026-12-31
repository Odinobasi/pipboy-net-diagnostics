"""Tiny generated click/beep tones with a mute switch.

QtMultimedia is imported lazily. A missing multimedia backend must not
prevent the main window from opening.
"""

from __future__ import annotations

import math
import struct
import wave
from io import BytesIO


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
        self._effects: dict[str, object] = {}
        self._raw: dict[str, bytes] = {}
        try:
            self._raw["click"] = _wav_bytes(880, 40)
            self._raw["ok"] = _wav_bytes(660, 90)
            self._raw["warn"] = _wav_bytes(320, 120)
        except Exception:
            self._raw = {}

    def play(self, name: str = "click") -> None:
        if self.muted:
            return
        raw = self._raw.get(name)
        if not raw:
            return
        try:
            import tempfile
            from pathlib import Path

            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QSoundEffect

            path = Path(tempfile.gettempdir()) / f"shelterlink-{name}.wav"
            if not path.exists():
                path.write_bytes(raw)
            effect = self._effects.get(name)
            if effect is None:
                effect = QSoundEffect()
                self._effects[name] = effect
            effect.setSource(QUrl.fromLocalFile(str(path)))
            effect.setVolume(0.35)
            effect.play()
        except Exception:
            return
