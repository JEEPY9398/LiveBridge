"""Pure NumPy/SciPy audio DSP utilities for real-time capture and playback."""

from __future__ import annotations

import math
import numpy as np
from scipy import signal

INPUT_SAMPLE_RATE = 16000
OUTPUT_SAMPLE_RATE = 24000
PCM_MAX = 32768.0


def pcm16_to_float(pcm_bytes: bytes, channels: int = 1) -> np.ndarray:
    """Convert little-endian 16-bit PCM bytes to mono float32 array in [-1.0, 1.0]."""
    if not pcm_bytes:
        return np.empty(0, dtype=np.float32)
    usable = len(pcm_bytes) - (len(pcm_bytes) % (2 * max(1, channels)))
    if usable <= 0:
        return np.empty(0, dtype=np.float32)
    samples = np.frombuffer(pcm_bytes[:usable], dtype="<i2").astype(np.float32) / PCM_MAX
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples


def float_to_pcm16(samples: np.ndarray, channels: int = 1) -> bytes:
    """Convert mono float32 array in [-1.0, 1.0] to little-endian 16-bit PCM bytes."""
    if samples.size == 0:
        return b""
    clipped = np.clip(samples, -1.0, 1.0)
    int16 = np.round(clipped * 32767.0).astype("<i2")
    if channels > 1:
        int16 = np.repeat(int16[:, np.newaxis], channels, axis=1).reshape(-1)
    return int16.tobytes()


def resample_mono(samples: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """Anti-aliased polyphase resampling for mono float32 audio."""
    if samples.size == 0 or src_rate == dst_rate:
        return samples.astype(np.float32, copy=False)
    g = math.gcd(int(src_rate), int(dst_rate))
    up = int(dst_rate) // g
    down = int(src_rate) // g
    resampled = signal.resample_poly(samples, up, down)
    return resampled.astype(np.float32, copy=False)


def apply_gain_and_limiter(samples: np.ndarray, gain: float) -> np.ndarray:
    """Apply linear gain followed by a transparent soft-knee limiter to prevent harsh clipping."""
    if samples.size == 0:
        return samples
    gained = samples * float(gain)
    threshold = 0.90
    above = np.abs(gained) > threshold
    if np.any(above):
        sign = np.sign(gained[above])
        excess = (np.abs(gained[above]) - threshold) / (1.0 - threshold)
        gained = gained.copy()
        gained[above] = sign * (threshold + (1.0 - threshold) * np.tanh(excess))
    return gained.astype(np.float32, copy=False)


def compute_level_metrics(samples: np.ndarray) -> tuple[float, float, bool]:
    """Compute perceptual VU meter levels in [0.0, 1.0] on a -60 dBFS..0 dBFS scale."""
    if samples.size == 0:
        return 0.0, 0.0, False
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    peak = float(np.max(np.abs(samples)))
    is_clipping = peak >= 0.97

    def _to_norm(val: float) -> float:
        if val <= 1e-6:
            return 0.0
        db = 20.0 * math.log10(val)
        return max(0.0, min(1.0, (db + 60.0) / 60.0))

    return _to_norm(rms), _to_norm(peak), is_clipping


class SpeechNoiseSuppressor:
    """Low-latency stateful speech noise suppressor for 16kHz venue/mic audio."""

    def __init__(self, sample_rate: int = INPUT_SAMPLE_RATE) -> None:
        self.sample_rate = sample_rate
        self.frame_size = 512
        self.hop_size = 256
        self._window = np.hanning(self.frame_size).astype(np.float32)
        self._hp_sos = signal.butter(2, 85.0, btype="highpass", fs=sample_rate, output="sos")
        self.reset()

    def reset(self) -> None:
        self._hp_zi = np.zeros((self._hp_sos.shape[0], 2), dtype=np.float64)
        self._in_buf = np.zeros(0, dtype=np.float32)
        self._ola_buf = np.zeros(self.frame_size, dtype=np.float32)
        self._noise_psd: np.ndarray | None = None
        self._prev_gain: np.ndarray | None = None
        self._init_frames = 0

    def process(self, samples: np.ndarray) -> np.ndarray:
        if samples.size == 0:
            return samples

        hp_out, self._hp_zi = signal.sosfilt(
            self._hp_sos, samples.astype(np.float64), zi=self._hp_zi
        )
        hp_f32 = hp_out.astype(np.float32)

        self._in_buf = np.concatenate((self._in_buf, hp_f32))
        out_chunks: list[np.ndarray] = []

        while self._in_buf.size >= self.frame_size:
            frame = self._in_buf[: self.frame_size] * self._window
            self._in_buf = self._in_buf[self.hop_size :]

            spec = np.fft.rfft(frame)
            mag_sq = (spec.real * spec.real + spec.imag * spec.imag) + 1e-12

            if self._noise_psd is None:
                self._noise_psd = mag_sq.copy()
                self._prev_gain = np.ones_like(mag_sq, dtype=np.float32)
            else:
                ratio = mag_sq / (self._noise_psd + 1e-12)
                if self._init_frames < 8:
                    alpha = 0.25
                    self._noise_psd = (1.0 - alpha) * self._noise_psd + alpha * mag_sq
                else:
                    down_mask = mag_sq < self._noise_psd
                    noise_like = ratio < 2.2
                    updated = self._noise_psd.copy()
                    updated[down_mask] = 0.85 * self._noise_psd[down_mask] + 0.15 * mag_sq[down_mask]
                    up_mask = (~down_mask) & noise_like
                    updated[up_mask] = 0.985 * self._noise_psd[up_mask] + 0.015 * mag_sq[up_mask]
                    self._noise_psd = updated

            self._init_frames += 1

            post_snr = mag_sq / (self._noise_psd + 1e-12)
            wiener = np.maximum(0.16, 1.0 - 1.35 / np.maximum(post_snr, 1.0))
            gain = 0.55 * self._prev_gain + 0.45 * wiener.astype(np.float32)
            self._prev_gain = gain

            clean_frame = np.fft.irfft(spec * gain, n=self.frame_size).astype(np.float32)
            self._ola_buf += clean_frame
            out_chunks.append(self._ola_buf[: self.hop_size].copy())
            self._ola_buf = np.concatenate(
                (self._ola_buf[self.hop_size :], np.zeros(self.hop_size, dtype=np.float32))
            )

        if not out_chunks:
            return np.empty(0, dtype=np.float32)
        return np.concatenate(out_chunks)


def generate_test_chime(sample_rate: int = OUTPUT_SAMPLE_RATE) -> bytes:
    """Generate a pleasant ~1.1s three-note sound-check chime (C5-E5-G5) as 16-bit mono PCM."""
    duration = 1.15
    t = np.linspace(0.0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float64)
    wave = np.zeros_like(t)

    notes = [
        (523.25, 0.00, 0.55, 0.20),
        (659.25, 0.18, 0.65, 0.20),
        (783.99, 0.36, 0.78, 0.24),
    ]
    for freq, start, length, amp in notes:
        mask = (t >= start) & (t < start + length)
        nt = t[mask] - start
        attack = np.minimum(1.0, nt / 0.018)
        decay = np.exp(-nt * 4.2)
        env = attack * decay
        tone = np.sin(2.0 * np.pi * freq * nt) + 0.18 * np.sin(4.0 * np.pi * freq * nt)
        wave[mask] += amp * env * tone

    return float_to_pcm16(wave.astype(np.float32))
