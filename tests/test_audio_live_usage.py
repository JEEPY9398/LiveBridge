"""Tests for DSP, bounded output queue, Live Translate config, and usage tracker."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from google.genai import types

from livebridge.audio_dsp import (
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
from livebridge.audio_engine import _AudioOutputQueue
from livebridge.config import AppConfig
from livebridge.live_client import (
    _is_compression_unsupported_error,
    _pcm16_rms,
    build_live_config,
    make_session_params,
)
from livebridge.profiles import EventProfile
from livebridge.usage import UsageTracker, estimate_cost_usd


def test_dsp_pipeline_and_queue_latency_cap() -> None:
    samples = 0.4 * np.sin(2 * np.pi * 440.0 * np.arange(1600) / 16000.0).astype(np.float32)
    raw = float_to_pcm16(samples)
    assert np.allclose(samples, pcm16_to_float(raw), atol=1e-3)
    assert resample_mono(np.zeros(4800, dtype=np.float32), 48000, 16000).size == 1600
    assert np.all(np.abs(apply_gain_and_limiter(np.array([0.9, -0.9], dtype=np.float32), 3.0)) <= 1.0)
    rms, peak, clip = compute_level_metrics(np.full(512, 0.99, dtype=np.float32))
    assert rms > 0.95 and peak > 0.95 and clip is True

    ns = SpeechNoiseSuppressor(INPUT_SAMPLE_RATE)
    hum = 0.25 * np.sin(2 * np.pi * 50.0 * np.arange(INPUT_SAMPLE_RATE) / INPUT_SAMPLE_RATE).astype(np.float32)
    cleaned = ns.process(hum)
    assert np.sqrt(np.mean(cleaned[INPUT_SAMPLE_RATE // 4 :] ** 2)) < 0.08
    assert len(generate_test_chime(OUTPUT_SAMPLE_RATE)) > OUTPUT_SAMPLE_RATE * 2

    q = _AudioOutputQueue(bytes_per_second=48000, frame_bytes=2, max_seconds=4.0)
    q.push(float_to_pcm16(np.full(24000 * 6, 0.5, dtype=np.float32)))
    assert 2.0 <= q.buffered_seconds() <= 2.6


def test_live_config_and_usage_tracker(tmp_path: Path) -> None:
    cfg = AppConfig(lang_a="en", lang_b="ja", active_direction="a_to_b", voice_mode="preset", preset_voice_name="Kore")
    prof = EventProfile(profile_id="conf", name="Conf", lang_a="en", lang_b="ja", tone="formal")
    params = make_session_params(cfg, prof, "test-key")

    live_cfg = build_live_config(params, enable_compression=True)
    assert live_cfg.response_modalities == [types.Modality.AUDIO]
    assert live_cfg.translation_config.target_language_code == "ja"
    assert live_cfg.context_window_compression is not None
    assert live_cfg.speech_config.voice_config.prebuilt_voice_config.voice_name == "Kore"
    assert build_live_config(params, enable_compression=False).context_window_compression is None
    assert _is_compression_unsupported_error(RuntimeError("INVALID_ARGUMENT: sliding_window")) is True
    assert _pcm16_rms(float_to_pcm16(np.full(960, 0.25, dtype=np.float32))) > 0.20

    tracker = UsageTracker(path=tmp_path / "usage.json")
    tracker.start_session("en", "ja")
    tracker.add_active_seconds(60.0)
    tracker.record_server_usage({"prompt_tokens": 2000, "response_tokens": 1800, "total_tokens": 3800, "service_tier": "free"})
    snap = tracker.snapshot()
    assert snap.today_tokens == 3800 and snap.service_tier == "free"
    assert abs(estimate_cost_usd(1_000_000, 1_000_000) - 24.50) < 1e-6
    tracker.end_session()
    assert len(UsageTracker(path=tmp_path / "usage.json").snapshot().recent_sessions) == 1
