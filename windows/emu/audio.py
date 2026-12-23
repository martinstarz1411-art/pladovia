"""Audio output with resampling and dynamic rate control (no crackling)."""
from __future__ import annotations

import threading

import numpy as np

OUT_RATE = 48000


class Resampler:
    """Linear interpolation, phase-continuous between blocks."""

    def __init__(self, in_rate: float, out_rate: float = OUT_RATE):
        self.base_step = in_rate / out_rate
        self.phase = 0.0
        self.prev = np.zeros((1, 2), np.float32)

    def process(self, x: np.ndarray, adjust: float = 0.0) -> np.ndarray:
        n = len(x)
        if n == 0:
            return np.zeros((0, 2), np.int16)
        step = self.base_step * (1.0 + adjust)
        xs = np.concatenate([self.prev, x.astype(np.float32)])
        k = int(np.ceil((n - self.phase) / step))
        if k <= 0:
            self.phase -= n
            self.prev = xs[-1:]
            return np.zeros((0, 2), np.int16)
        ts = self.phase + step * np.arange(k)
        ts = ts[ts < n]
        k = len(ts)
        i = ts.astype(np.int64)
        f = (ts - i).astype(np.float32)[:, None]
        out = xs[i] * (1.0 - f) + xs[i + 1] * f
        self.phase = self.phase + k * step - n
        self.prev = xs[-1:]
        return np.clip(out, -32768, 32767).astype(np.int16)


class AudioOut:
    def __init__(self, volume: float = 0.8, latency_ms: int = 64):
        self.volume = volume
        self.muted = False
        self.lock = threading.Lock()
        self.buf = bytearray()
        self.target = int(OUT_RATE * latency_ms / 1000) * 4  # bytes
        self.max_fill = self.target * 3
        self.resampler = Resampler(32768)
        self.max_adjust = 0.01
        self.device = None
        self.underruns = 0
        self.error = ""
        self._open()

    def _open(self):
        try:
            from pygame._sdl2 import audio as sdl_audio, sdl2
            sdl2.init_subsystem(sdl2.INIT_AUDIO)         # nothing else starts it (the mixer is not used)
            self.device = sdl_audio.AudioDevice(
                devicename=None, iscapture=False, frequency=OUT_RATE,
                audioformat=sdl_audio.AUDIO_S16, numchannels=2,
                chunksize=512, allowed_changes=0, callback=self._callback)
            self.device.pause(0)
        except Exception as exc:  # no audio device: keep playing silently
            self.error = repr(exc)
            self.device = None

    def set_input_rate(self, rate: float):
        self.resampler = Resampler(rate)
        with self.lock:
            self.buf.clear()

    def _callback(self, dev, stream):
        n = len(stream)
        with self.lock:
            avail = len(self.buf)
            take = min(n, avail - (avail % 4))
            if take:
                stream[:take] = self.buf[:take]
                del self.buf[:take]
        if take < n:
            stream[take:] = b"\x00" * (n - take)
            self.underruns += 1   # every gap counts (a partial one crackles, too)

    def fill(self) -> int:
        return len(self.buf)

    def push(self, frames: np.ndarray):
        """frames: int16 (n,2) at core rate."""
        if self.device is None:
            return
        fill = len(self.buf)
        adjust = (fill - self.target) / self.target * self.max_adjust
        adjust = max(-self.max_adjust, min(self.max_adjust, adjust))
        out = self.resampler.process(frames, adjust)
        if self.muted or self.volume <= 0:
            out = np.zeros_like(out)
        elif self.volume < 0.999:
            out = (out.astype(np.float32) * self.volume).astype(np.int16)
        data = out.tobytes()
        with self.lock:
            if len(self.buf) + len(data) > self.max_fill:
                # too much buffered (e.g. after a stall): drop the oldest data
                drop = len(self.buf) + len(data) - self.target
                drop -= drop % 4
                del self.buf[:min(drop, len(self.buf))]
            self.buf += data

    def trim(self):
        """Shorten the buffer to its target level (e.g. after a frame rate correction)."""
        with self.lock:
            extra = len(self.buf) - self.target
            extra -= extra % 4
            if extra > 0:
                del self.buf[:extra]

    def clear(self):
        with self.lock:
            self.buf.clear()

    def close(self):
        if self.device is not None:
            try:
                self.device.pause(1)
                self.device.close()
            except Exception:
                pass
            self.device = None
