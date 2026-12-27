"""Tests for compact sentence-aware transcripts and MD/TXT/SRT/VTT exports."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from livebridge.transcript import TranscriptSession


def test_compact_splitting_and_all_four_exports(tmp_path: Path) -> None:
    t0 = datetime(2026, 12, 27, 10, 0, 0)
    session = TranscriptSession(started_at=t0, soft_max_chars=120, hard_max_chars=220)
    session.set_metadata(profile_name="Conference", event_topic="Keynote", speaker_names="Dr. Kim")

    for i in range(6):
        ts = t0 + timedelta(seconds=i * 3)
        session.add_input_fragment(
            f"Welcome everyone to session {i} of our international summit today.",
            "en",
            "es",
            now=ts,
        )
        session.add_output_fragment(
            f"Bienvenidos todos a la sesión {i} de nuestra cumbre internacional hoy.",
            "en",
            "es",
            now=ts + timedelta(seconds=1),
        )

    assert len(session.entries) >= 3
    for e in session.entries:
        assert len(e.translated_text) <= 260

    md = session.to_markdown()
    assert "# LiveBridge Transcript" in md and "EN → ES" in md

    txt = session.to_text()
    assert "Profile: Conference" in txt

    srt = session.to_srt()
    assert "00:00:00,000 --> " in srt and "Bienvenidos" in srt

    vtt = session.to_vtt()
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> " in vtt

    for ext in (".md", ".txt", ".srt", ".vtt"):
        out = session.save_to_file(tmp_path / f"event{ext}")
        assert out.exists() and out.stat().st_size > 20
