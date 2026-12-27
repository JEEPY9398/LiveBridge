"""Live bilingual transcript model with compact sentence-aware cards and MD/TXT/SRT/VTT exports."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .languages import get_language

DEFAULT_TURN_GAP_SECONDS = 3.0
DEFAULT_SOFT_MAX_CHARS = 260
DEFAULT_HARD_MAX_CHARS = 420
_SENTENCE_END_CHARS = (".", "!", "?", "…")


def pair_badge(source_code: str, target_code: str) -> str:
    return f"{get_language(source_code).badge} → {get_language(target_code).badge}"


def _append_fragment(existing: str, fragment: str) -> str:
    if not fragment:
        return existing
    if not existing:
        return fragment.lstrip()
    no_space_before = (" ", "\n", ".", ",", ";", ":", "!", "?", ")", "]", "'", "’", "-", "…")
    if existing[-1].isspace() or existing[-1] in ("'", "’", "-", "(") or fragment[0] in no_space_before:
        return existing + fragment
    return existing + " " + fragment


def _format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _format_vtt_timestamp(seconds: float) -> str:
    return _format_srt_timestamp(seconds).replace(",", ".")


@dataclass
class TranscriptEntry:
    entry_id: int
    timestamp: datetime
    source_code: str
    target_code: str
    source_text: str = ""
    translated_text: str = ""
    last_updated: datetime = field(default_factory=datetime.now)
    start_offset_sec: float = 0.0
    end_offset_sec: float = 0.0

    def time_str(self) -> str:
        return self.timestamp.strftime("%H:%M:%S")


class TranscriptSession:
    """Manages chronological transcript cards and exports to Markdown, TXT, SRT, and WebVTT."""

    def __init__(
        self,
        started_at: datetime | None = None,
        turn_gap_seconds: float = DEFAULT_TURN_GAP_SECONDS,
        soft_max_chars: int = DEFAULT_SOFT_MAX_CHARS,
        hard_max_chars: int = DEFAULT_HARD_MAX_CHARS,
    ) -> None:
        self.started_at: datetime = started_at or datetime.now()
        self.turn_gap_seconds: float = turn_gap_seconds
        self.soft_max_chars: int = max(80, int(soft_max_chars))
        self.hard_max_chars: int = max(self.soft_max_chars + 40, int(hard_max_chars))
        self.entries: list[TranscriptEntry] = []
        self._next_id: int = 1
        self._auto_save_path: Path | None = None
        self._sealed_for_next: bool = False
        self.profile_name: str = ""
        self.event_topic: str = ""
        self.key_references: str = ""
        self.speaker_names: str = ""

    def set_metadata(
        self,
        *,
        profile_name: str = "",
        event_topic: str = "",
        key_references: str = "",
        speaker_names: str = "",
    ) -> None:
        self.profile_name = profile_name.strip()
        self.event_topic = event_topic.strip()
        self.key_references = key_references.strip()
        self.speaker_names = speaker_names.strip()

    def clear(self) -> None:
        self.entries.clear()
        self.started_at = datetime.now()
        self._next_id = 1
        self._auto_save_path = None
        self._sealed_for_next = False

    def _should_seal_after_update(self, entry: TranscriptEntry, updated_side: str) -> bool:
        max_len = max(len(entry.source_text), len(entry.translated_text))
        if max_len >= self.hard_max_chars:
            return True
        if max_len >= self.soft_max_chars:
            dst_stripped = entry.translated_text.rstrip()
            if updated_side == "output" and dst_stripped.endswith(_SENTENCE_END_CHARS):
                return True
            src_stripped = entry.source_text.rstrip()
            if updated_side == "input" and not dst_stripped and src_stripped.endswith(_SENTENCE_END_CHARS):
                return True
        return False

    def _offset_from_start(self, now: datetime) -> float:
        return max(0.0, (now - self.started_at).total_seconds())

    def _get_or_create_entry(
        self, source_code: str, target_code: str, now: datetime
    ) -> tuple[TranscriptEntry, bool]:
        if self.entries and not self._sealed_for_next:
            last = self.entries[-1]
            elapsed = (now - last.last_updated).total_seconds()
            if (
                last.source_code == source_code
                and last.target_code == target_code
                and elapsed <= self.turn_gap_seconds
            ):
                last.last_updated = now
                last.end_offset_sec = max(last.end_offset_sec, self._offset_from_start(now))
                return last, False

        self._sealed_for_next = False
        offset = self._offset_from_start(now)
        entry = TranscriptEntry(
            entry_id=self._next_id,
            timestamp=now,
            source_code=source_code,
            target_code=target_code,
            last_updated=now,
            start_offset_sec=offset,
            end_offset_sec=offset,
        )
        self._next_id += 1
        self.entries.append(entry)
        return entry, True

    def add_input_fragment(
        self,
        text: str,
        source_code: str,
        target_code: str,
        now: datetime | None = None,
    ) -> tuple[TranscriptEntry, bool]:
        now = now or datetime.now()
        entry, is_new = self._get_or_create_entry(source_code, target_code, now)
        entry.source_text = _append_fragment(entry.source_text, text)
        entry.last_updated = now
        entry.end_offset_sec = max(entry.end_offset_sec, self._offset_from_start(now))
        if self._should_seal_after_update(entry, "input"):
            self._sealed_for_next = True
        return entry, is_new

    def add_output_fragment(
        self,
        text: str,
        source_code: str,
        target_code: str,
        now: datetime | None = None,
    ) -> tuple[TranscriptEntry, bool]:
        now = now or datetime.now()
        entry, is_new = self._get_or_create_entry(source_code, target_code, now)
        entry.translated_text = _append_fragment(entry.translated_text, text)
        entry.last_updated = now
        entry.end_offset_sec = max(entry.end_offset_sec, self._offset_from_start(now))
        if self._should_seal_after_update(entry, "output"):
            self._sealed_for_next = True
        return entry, is_new

    def seal_current_turn(self) -> None:
        if self.entries:
            self._sealed_for_next = True

    # ------------------------------------------------------------------
    # Exporters: Markdown (.md), Plain Text (.txt), SubRip (.srt), WebVTT (.vtt)
    # ------------------------------------------------------------------
    def to_markdown(self) -> str:
        lines: list[str] = [
            f"# LiveBridge Transcript — {self.started_at.strftime('%Y-%m-%d %H:%M')}",
            "",
        ]
        if self.profile_name:
            lines.append(f"- **Profile:** {self.profile_name}")
        if self.event_topic:
            lines.append(f"- **Topic:** {self.event_topic}")
        if self.key_references:
            lines.append(f"- **References:** {self.key_references}")
        if self.speaker_names:
            lines.append(f"- **Speaker(s):** {self.speaker_names}")
        if any((self.profile_name, self.event_topic, self.key_references, self.speaker_names)):
            lines.append("")
        lines.append("---")
        lines.append("")

        for entry in self.entries:
            src_b = get_language(entry.source_code).badge
            dst_b = get_language(entry.target_code).badge
            lines.append(f"### [{entry.time_str()}] {pair_badge(entry.source_code, entry.target_code)}")
            if entry.source_text:
                lines.append(f"> **{src_b}:** {entry.source_text}")
            if entry.translated_text:
                lines.append(f"**{dst_b}:** {entry.translated_text}")
            lines.append("")

        return "\n".join(lines).rstrip() + "\n"

    def to_text(self) -> str:
        lines: list[str] = [
            f"LiveBridge Transcript - {self.started_at.strftime('%Y-%m-%d %H:%M')}",
            "=" * 56,
        ]
        if self.profile_name:
            lines.append(f"Profile: {self.profile_name}")
        if self.event_topic:
            lines.append(f"Topic: {self.event_topic}")
        if self.key_references:
            lines.append(f"References: {self.key_references}")
        if self.speaker_names:
            lines.append(f"Speaker(s): {self.speaker_names}")
        lines.append("")

        for entry in self.entries:
            src_b = get_language(entry.source_code).badge
            dst_b = get_language(entry.target_code).badge
            lines.append(f"[{entry.time_str()}] ({pair_badge(entry.source_code, entry.target_code)})")
            if entry.source_text:
                lines.append(f"  {src_b}: {entry.source_text}")
            if entry.translated_text:
                lines.append(f"  {dst_b}: {entry.translated_text}")
            lines.append("")

        return "\n".join(lines).rstrip() + "\n"

    def _subtitle_cues(self, include_source: bool = False) -> list[tuple[float, float, str]]:
        cues: list[tuple[float, float, str]] = []
        for idx, entry in enumerate(self.entries):
            text = entry.translated_text.strip() or entry.source_text.strip()
            if not text:
                continue
            start = max(0.0, entry.start_offset_sec)
            end = max(entry.end_offset_sec, start + 2.0)
            if idx + 1 < len(self.entries):
                next_start = self.entries[idx + 1].start_offset_sec
                if next_start > start + 0.5:
                    end = min(end, next_start - 0.05)
            body = text
            if include_source and entry.source_text.strip() and entry.translated_text.strip():
                body = f"{entry.translated_text.strip()}\n[{entry.source_text.strip()}]"
            cues.append((start, max(end, start + 0.5), body))
        return cues

    def to_srt(self, include_source: bool = False) -> str:
        blocks: list[str] = []
        for idx, (start, end, body) in enumerate(self._subtitle_cues(include_source), start=1):
            blocks.append(
                f"{idx}\n{_format_srt_timestamp(start)} --> {_format_srt_timestamp(end)}\n{body}\n"
            )
        return "\n".join(blocks)

    def to_vtt(self, include_source: bool = False) -> str:
        blocks: list[str] = ["WEBVTT\n"]
        for start, end, body in self._subtitle_cues(include_source):
            blocks.append(
                f"{_format_vtt_timestamp(start)} --> {_format_vtt_timestamp(end)}\n{body}\n"
            )
        return "\n".join(blocks)

    def save_to_file(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        suffix = path.suffix.lower()
        if suffix == ".md":
            content = self.to_markdown()
        elif suffix == ".srt":
            content = self.to_srt()
        elif suffix == ".vtt":
            content = self.to_vtt()
        else:
            content = self.to_text()
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
        return path

    def auto_save(self, save_dir: Path) -> Path | None:
        if not self.entries:
            return None
        if self._auto_save_path is None:
            stamp = self.started_at.strftime("%Y-%m-%d_%H-%M-%S")
            self._auto_save_path = save_dir / f"livebridge_{stamp}.md"
        return self.save_to_file(self._auto_save_path)
