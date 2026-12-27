"""QtMultimedia real-time audio capture, push-mode playback, device routing, and hotplug recovery."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QByteArray, QIODevice, QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioDevice, QAudioFormat, QAudioSink, QAudioSource, QMediaDevices

from .audio_dsp import (
    INPUT_SAMPLE_RATE,
    OUTPUT_SAMPLE_RATE,
    SpeechNoiseSuppressor,
    apply_gain_and_limiter,
    compute_level_metrics,
    float_to_pcm16,
    generate_test_chime,
    pcm16_to_float,
    resample_mono,
)

log = logging.getLogger(__name__)

# Send 60 ms chunks of 16 kHz mono Int16 PCM (= 960 samples = 1920 bytes)
CHUNK_SAMPLES_16K = 960
CHUNK_BYTES_16K = CHUNK_SAMPLES_16K * 2


@dataclass(frozen=True)
class AudioDeviceInfo:
    device_id: str  # "" indicates System Default
    label: str
    is_default: bool = False


class _AudioOutputQueue:
    """Bounded PCM byte queue feeding push-mode QAudioSink with smooth latency capping."""

    def __init__(
        self,
        bytes_per_second: int = OUTPUT_SAMPLE_RATE * 2,
        frame_bytes: int = 2,
        max_seconds: float = 4.0,
    ) -> None:
        self._buf = bytearray()
        self._bytes_per_second = max(16_000, int(bytes_per_second))
        self._frame_bytes = max(2, int(frame_bytes))
        self._max_bytes = self._align(int(self._bytes_per_second * max_seconds))
        self._trim_target_bytes = self._align(int(self._bytes_per_second * min(2.4, max_seconds * 0.6)))

    def _align(self, n: int) -> int:
        return max(0, n - (n % self._frame_bytes))

    def push(self, pcm_bytes: bytes) -> None:
        if not pcm_bytes:
            return
        self._buf.extend(pcm_bytes)
        if len(self._buf) > self._max_bytes:
            drop = self._align(len(self._buf) - self._trim_target_bytes)
            if drop > 0:
                del self._buf[:drop]
                self._apply_head_fade_in(duration_ms=15)

    def _apply_head_fade_in(self, duration_ms: int = 15) -> None:
        fade_bytes = self._align(int(self._bytes_per_second * (duration_ms / 1000.0)))
        fade_bytes = min(fade_bytes, self._align(len(self._buf)))
        if fade_bytes < 4:
            return
        arr = np.frombuffer(bytes(self._buf[:fade_bytes]), dtype="<i2").astype(np.float32)
        channels = max(1, self._frame_bytes // 2)
        frames = arr.size // channels
        if frames <= 1:
            return
        ramp = np.linspace(0.0, 1.0, frames, dtype=np.float32)
        if channels > 1:
            ramp = np.repeat(ramp, channels)
        arr[: ramp.size] *= ramp
        self._buf[:fade_bytes] = np.clip(np.round(arr), -32768, 32767).astype("<i2").tobytes()

    def pop(self, max_bytes: int) -> bytes:
        n = self._align(min(max(0, int(max_bytes)), len(self._buf)))
        if n <= 0:
            return b""
        chunk = bytes(self._buf[:n])
        del self._buf[:n]
        return chunk

    def consume(self, count: int) -> None:
        if count > 0:
            del self._buf[: min(count, len(self._buf))]

    def peek(self, max_bytes: int) -> bytes:
        n = self._align(min(max(0, int(max_bytes)), len(self._buf)))
        if n <= 0:
            return b""
        return bytes(self._buf[:n])

    def clear(self) -> None:
        self._buf.clear()

    def buffered_bytes(self) -> int:
        return len(self._buf)

    def buffered_seconds(self) -> float:
        return len(self._buf) / float(self._bytes_per_second)


class AudioEngine(QObject):
    """Manages input capture, DSP, push-mode output playback, VU metering, and device hotplug."""

    pcm_chunk_ready = Signal(bytes)
    input_level_changed = Signal(float, float, bool)
    output_level_changed = Signal(float, float, bool)
    devices_changed = Signal()
    audio_error = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._media_devices = QMediaDevices(self)
        self._media_devices.audioInputsChanged.connect(self._on_devices_changed)
        self._media_devices.audioOutputsChanged.connect(self._on_devices_changed)

        self._input_device_id: str = ""
        self._output_device_id: str = ""
        self._input_gain: float = 1.0
        self._output_volume: float = 1.0
        self._noise_suppression: bool = False
        self._streaming_enabled: bool = False

        self._source: QAudioSource | None = None
        self._source_io: QIODevice | None = None
        self._source_connected: bool = False
        self._in_rate: int = INPUT_SAMPLE_RATE
        self._in_channels: int = 1
        self._in_pcm_accum = bytearray()
        self._noise_suppressor = SpeechNoiseSuppressor(INPUT_SAMPLE_RATE)

        self._sink: QAudioSink | None = None
        self._sink_io: QIODevice | None = None
        self._out_queue: _AudioOutputQueue | None = None
        self._out_rate: int = OUTPUT_SAMPLE_RATE
        self._out_channels: int = 1

        self._out_pump_timer = QTimer(self)
        self._out_pump_timer.setInterval(15)
        self._out_pump_timer.timeout.connect(self._pump_output)

        self._out_level_decay = QTimer(self)
        self._out_level_decay.setInterval(80)
        self._out_level_decay.timeout.connect(self._decay_output_meter)
        self._last_out_rms: float = 0.0
        self._last_out_peak: float = 0.0
        self._out_level_decay.start()

    def _on_devices_changed(self) -> None:
        self.devices_changed.emit()
        # Recover cleanly if an active USB mic/interface was unplugged and replugged
        if self._source is not None and self._source.error().value != 0:
            log.info("Audio input error after hotplug; reopening input monitor")
            self.start_input_monitor()
        if self._sink is not None and self._sink.error().value != 0:
            log.info("Audio output error after hotplug; reopening output stream")
            self.start_output()

    # ------------------------------------------------------------------
    # Device discovery
    # ------------------------------------------------------------------
    def list_input_devices(self) -> list[AudioDeviceInfo]:
        default_dev = QMediaDevices.defaultAudioInput()
        default_name = default_dev.description() if not default_dev.isNull() else "None"
        result = [
            AudioDeviceInfo(
                device_id="",
                label=f"System Default ({default_name})",
                is_default=True,
            )
        ]
        for dev in QMediaDevices.audioInputs():
            dev_id = dev.id().data().decode("utf-8", errors="replace")
            result.append(AudioDeviceInfo(device_id=dev_id, label=dev.description()))
        return result

    def list_output_devices(self) -> list[AudioDeviceInfo]:
        default_dev = QMediaDevices.defaultAudioOutput()
        default_name = default_dev.description() if not default_dev.isNull() else "None"
        result = [
            AudioDeviceInfo(
                device_id="",
                label=f"System Default ({default_name})",
                is_default=True,
            )
        ]
        for dev in QMediaDevices.audioOutputs():
            dev_id = dev.id().data().decode("utf-8", errors="replace")
            result.append(AudioDeviceInfo(device_id=dev_id, label=dev.description()))
        return result

    def _resolve_input_device(self, device_id: str) -> QAudioDevice:
        if device_id:
            target = QByteArray(device_id.encode("utf-8"))
            for dev in QMediaDevices.audioInputs():
                if dev.id() == target:
                    return dev
        return QMediaDevices.defaultAudioInput()

    def _resolve_output_device(self, device_id: str) -> QAudioDevice:
        if device_id:
            target = QByteArray(device_id.encode("utf-8"))
            for dev in QMediaDevices.audioOutputs():
                if dev.id() == target:
                    return dev
        return QMediaDevices.defaultAudioOutput()

    # ------------------------------------------------------------------
    # Live parameter setters
    # ------------------------------------------------------------------
    def set_input_gain(self, gain: float) -> None:
        self._input_gain = max(0.2, min(3.0, float(gain)))

    def set_output_volume(self, volume: float) -> None:
        self._output_volume = max(0.0, min(1.5, float(volume)))

    def set_noise_suppression(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled != self._noise_suppression:
            self._noise_suppression = enabled
            self._noise_suppressor.reset()

    def set_streaming_enabled(self, enabled: bool) -> None:
        self._streaming_enabled = bool(enabled)
        if not self._streaming_enabled:
            self._in_pcm_accum.clear()

    def set_input_device(self, device_id: str) -> None:
        was_running = self._source is not None
        self._input_device_id = device_id
        if was_running:
            self.start_input_monitor()

    def set_output_device(self, device_id: str) -> None:
        was_running = self._sink is not None
        self._output_device_id = device_id
        if was_running:
            self.start_output()

    # ------------------------------------------------------------------
    # Input capture
    # ------------------------------------------------------------------
    @staticmethod
    def _choose_format(device: QAudioDevice, preferred_rate: int, preferred_channels: int = 1) -> QAudioFormat:
        fmt = QAudioFormat()
        fmt.setSampleRate(preferred_rate)
        fmt.setChannelCount(preferred_channels)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if device.isFormatSupported(fmt):
            return fmt

        pref = device.preferredFormat()
        for rate in (preferred_rate, pref.sampleRate(), 48000, 44100, 16000):
            if rate <= 0:
                continue
            for ch in (preferred_channels, pref.channelCount(), 1, 2):
                if ch <= 0:
                    continue
                cand = QAudioFormat()
                cand.setSampleRate(rate)
                cand.setChannelCount(ch)
                cand.setSampleFormat(QAudioFormat.SampleFormat.Int16)
                if device.isFormatSupported(cand):
                    return cand

        return pref

    def start_input_monitor(self) -> bool:
        self.stop_input_monitor()
        device = self._resolve_input_device(self._input_device_id)
        if device.isNull():
            self.audio_error.emit("No audio input device available.")
            return False

        fmt = self._choose_format(device, INPUT_SAMPLE_RATE, 1)
        self._in_rate = fmt.sampleRate()
        self._in_channels = fmt.channelCount()
        self._in_pcm_accum.clear()
        self._noise_suppressor.reset()

        log.info("Opening input device '%s' (%d Hz, %d ch)", device.description(), self._in_rate, self._in_channels)
        self._source = QAudioSource(device, fmt, self)
        self._source.setBufferSize(self._in_rate * self._in_channels * 2 // 5)
        self._source_io = self._source.start()
        if self._source_io is None or self._source.error().value != 0:
            err = self._source.error()
            self.stop_input_monitor()
            self.audio_error.emit(f"Could not open audio input '{device.description()}' ({err}).")
            return False

        self._source_io.readyRead.connect(self._on_input_ready)
        self._source_connected = True
        return True

    def stop_input_monitor(self) -> None:
        if self._source_io is not None:
            if self._source_connected:
                try:
                    self._source_io.readyRead.disconnect(self._on_input_ready)
                except (RuntimeError, TypeError):
                    pass
                self._source_connected = False
            self._source_io = None
        if self._source is not None:
            self._source.stop()
            self._source.deleteLater()
            self._source = None
        self._in_pcm_accum.clear()
        self.input_level_changed.emit(0.0, 0.0, False)

    def _on_input_ready(self) -> None:
        if self._source_io is None:
            return
        raw = bytes(self._source_io.readAll())
        if not raw:
            return

        samples = pcm16_to_float(raw, channels=self._in_channels)
        if samples.size == 0:
            return

        if self._in_rate != INPUT_SAMPLE_RATE:
            samples = resample_mono(samples, self._in_rate, INPUT_SAMPLE_RATE)

        if self._noise_suppression:
            samples = self._noise_suppressor.process(samples)
            if samples.size == 0:
                return

        samples = apply_gain_and_limiter(samples, self._input_gain)
        rms, peak, clipping = compute_level_metrics(samples)
        self.input_level_changed.emit(rms, peak, clipping)

        if not self._streaming_enabled:
            return

        pcm16 = float_to_pcm16(samples, channels=1)
        self._in_pcm_accum.extend(pcm16)
        while len(self._in_pcm_accum) >= CHUNK_BYTES_16K:
            chunk = bytes(self._in_pcm_accum[:CHUNK_BYTES_16K])
            del self._in_pcm_accum[:CHUNK_BYTES_16K]
            self.pcm_chunk_ready.emit(chunk)

    # ------------------------------------------------------------------
    # Output playback (push-mode QAudioSink)
    # ------------------------------------------------------------------
    def start_output(self) -> bool:
        self.stop_output()
        device = self._resolve_output_device(self._output_device_id)
        if device.isNull():
            self.audio_error.emit("No audio output device available.")
            return False

        fmt = self._choose_format(device, OUTPUT_SAMPLE_RATE, 1)
        self._out_rate = fmt.sampleRate()
        self._out_channels = fmt.channelCount()

        log.info("Opening output device '%s' (%d Hz, %d ch)", device.description(), self._out_rate, self._out_channels)
        bytes_per_sec = self._out_rate * self._out_channels * 2
        self._out_queue = _AudioOutputQueue(
            bytes_per_second=bytes_per_sec,
            frame_bytes=self._out_channels * 2,
            max_seconds=4.0,
        )

        self._sink = QAudioSink(device, fmt, self)
        self._sink.setBufferSize(max(3840, int(bytes_per_sec * 0.16)))
        self._sink_io = self._sink.start()
        if self._sink_io is None or self._sink.error().value != 0:
            err = self._sink.error()
            self.stop_output()
            self.audio_error.emit(f"Could not open audio output '{device.description()}' ({err}).")
            return False
        self._out_pump_timer.start()
        return True

    def stop_output(self) -> None:
        self._out_pump_timer.stop()
        self._sink_io = None
        if self._sink is not None:
            self._sink.stop()
            self._sink.deleteLater()
            self._sink = None
        if self._out_queue is not None:
            self._out_queue.clear()
            self._out_queue = None
        self._last_out_rms = 0.0
        self._last_out_peak = 0.0
        self.output_level_changed.emit(0.0, 0.0, False)

    def clear_output_buffer(self) -> None:
        if self._out_queue is not None:
            self._out_queue.clear()
        if self._sink is not None:
            self._sink.reset()
            self._sink_io = self._sink.start()

    def output_buffered_seconds(self) -> float:
        if self._out_queue is None:
            return 0.0
        return self._out_queue.buffered_seconds()

    def _pump_output(self) -> None:
        if self._sink is None or self._sink_io is None or self._out_queue is None:
            return
        if self._out_queue.buffered_bytes() <= 0:
            return
        free = self._sink.bytesFree()
        if free <= 0:
            return
        chunk = self._out_queue.peek(free)
        if not chunk:
            return
        written = self._sink_io.write(chunk)
        if written > 0:
            self._out_queue.consume(written)

    def play_output_pcm_24k(self, pcm_bytes: bytes) -> None:
        if not pcm_bytes:
            return
        if self._sink is None or self._sink_io is None or self._out_queue is None:
            if not self.start_output():
                return

        samples = pcm16_to_float(pcm_bytes, channels=1)
        if samples.size == 0:
            return

        if self._out_queue is not None and self._out_queue.buffered_seconds() > 1.2:
            raw_rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
            if raw_rms < 0.008:
                return

        samples = apply_gain_and_limiter(samples, self._output_volume)
        rms, peak, clipping = compute_level_metrics(samples)
        self._last_out_rms = max(rms, self._last_out_rms * 0.6)
        self._last_out_peak = max(peak, self._last_out_peak * 0.6)
        self.output_level_changed.emit(self._last_out_rms, self._last_out_peak, clipping)

        if self._out_rate != OUTPUT_SAMPLE_RATE:
            samples = resample_mono(samples, OUTPUT_SAMPLE_RATE, self._out_rate)

        out_bytes = float_to_pcm16(samples, channels=self._out_channels)
        if self._out_queue is not None:
            self._out_queue.push(out_bytes)
            self._pump_output()

    def play_test_tone(self) -> bool:
        if self._sink is None:
            if not self.start_output():
                return False
        chime_24k = generate_test_chime(OUTPUT_SAMPLE_RATE)
        chunk_bytes = 2400 * 2
        chunks = [chime_24k[i : i + chunk_bytes] for i in range(0, len(chime_24k), chunk_bytes)]

        def _feed_next(idx: int = 0) -> None:
            if idx >= len(chunks) or self._sink is None:
                return
            self.play_output_pcm_24k(chunks[idx])
            QTimer.singleShot(90, lambda: _feed_next(idx + 1))

        _feed_next(0)
        return True

    def _decay_output_meter(self) -> None:
        if self._last_out_rms > 0.005 or self._last_out_peak > 0.005:
            self._last_out_rms *= 0.72
            self._last_out_peak *= 0.78
            if self._last_out_rms < 0.005:
                self._last_out_rms = 0.0
            if self._last_out_peak < 0.005:
                self._last_out_peak = 0.0
            self.output_level_changed.emit(self._last_out_rms, self._last_out_peak, False)

    def shutdown(self) -> None:
        self._out_level_decay.stop()
        self.stop_input_monitor()
        self.stop_output()
