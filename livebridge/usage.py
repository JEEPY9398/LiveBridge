"""Local API usage ledger, token/cost estimator, and Free/Paid quota tracker."""

from __future__ import annotations

import json
import os
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .languages import get_language
from .paths import usage_file_path

INPUT_PRICE_PER_MILLION = 3.50
OUTPUT_PRICE_PER_MILLION = 21.00
AUDIO_TOKENS_PER_SECOND = 25.0
MAX_RECENT_SESSIONS = 25


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return (
        max(0, input_tokens) * (INPUT_PRICE_PER_MILLION / 1_000_000.0)
        + max(0, output_tokens) * (OUTPUT_PRICE_PER_MILLION / 1_000_000.0)
    )


def format_tokens(count: int) -> str:
    if count >= 1_000_000:
        return f"{count / 1_000_000:.2f}M"
    if count >= 1_000:
        return f"{count / 1_000:.1f}k"
    return str(count)


def format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}h {mins:02d}m"
    if mins > 0:
        return f"{mins}m {secs:02d}s"
    return f"{secs}s"


@dataclass
class SessionUsageRecord:
    started_at: str
    direction: str
    active_seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    used_server_metrics: bool = False


@dataclass
class UsageSnapshot:
    session_active: bool
    session_seconds: float
    session_input_tokens: int
    session_output_tokens: int
    session_cached_tokens: int
    session_total_tokens: int
    session_cost_usd: float
    session_used_server_metrics: bool
    service_tier: str

    rolling_tpm: int
    tokens_per_minute: float
    projected_60m_tokens: int
    projected_60m_cost_usd: float

    today_tokens: int
    today_input_tokens: int
    today_output_tokens: int
    today_seconds: float
    today_cost_usd: float
    today_sessions: int

    month_tokens: int
    month_seconds: float
    month_cost_usd: float

    all_time_tokens: int
    all_time_cost_usd: float

    recent_sessions: list[SessionUsageRecord] = field(default_factory=list)


class UsageTracker:
    """Tracks live session tokens, rolling TPM, daily/monthly totals, and budget progress."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or usage_file_path()
        self._data: dict[str, Any] = self._load()

        self._session_active = False
        self._session_started_at: str = ""
        self._session_pair_label: str = ""
        self._session_seconds: float = 0.0
        self._server_input_tokens: int = 0
        self._server_output_tokens: int = 0
        self._server_cached_tokens: int = 0
        self._server_total_tokens: int = 0
        self._got_server_usage: bool = False
        self._service_tier: str = ""
        self._input_audio_seconds: float = 0.0
        self._output_audio_seconds: float = 0.0
        self._tpm_events: deque[tuple[float, int]] = deque()
        self._last_fallback_total: int = 0

    @staticmethod
    def _today_key() -> str:
        return datetime.now().strftime("%Y-%m-%d")

    @staticmethod
    def _month_key() -> str:
        return datetime.now().strftime("%Y-%m")

    def _empty_store(self) -> dict[str, Any]:
        return {
            "daily": {},
            "monthly": {},
            "all_time": {
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "seconds": 0.0,
                "cost_usd": 0.0,
                "sessions": 0,
            },
            "recent_sessions": [],
        }

    def _load(self) -> dict[str, Any]:
        if not self._path.exists():
            return self._empty_store()
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and "all_time" in raw:
                raw.setdefault("daily", {})
                raw.setdefault("monthly", {})
                raw.setdefault("recent_sessions", [])
                return raw
        except (OSError, json.JSONDecodeError):
            pass
        return self._empty_store()

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self._path)

    def start_session(self, source_code: str, target_code: str) -> None:
        if self._session_active:
            self.end_session()
        self._session_active = True
        self._session_started_at = datetime.now().strftime("%Y-%m-%d %H:%M")
        self._session_pair_label = f"{get_language(source_code).badge} → {get_language(target_code).badge}"
        self._session_seconds = 0.0
        self._server_input_tokens = 0
        self._server_output_tokens = 0
        self._server_cached_tokens = 0
        self._server_total_tokens = 0
        self._got_server_usage = False
        self._input_audio_seconds = 0.0
        self._output_audio_seconds = 0.0
        self._last_fallback_total = 0
        self._tpm_events.clear()

    def set_pair(self, source_code: str, target_code: str) -> None:
        self._session_pair_label = f"{get_language(source_code).badge} → {get_language(target_code).badge}"

    def add_active_seconds(self, seconds: float) -> None:
        if self._session_active and seconds > 0:
            self._session_seconds += float(seconds)

    def record_input_audio_bytes(self, num_bytes: int) -> None:
        if not self._session_active or num_bytes <= 0:
            return
        self._input_audio_seconds += num_bytes / 32000.0
        if not self._got_server_usage:
            self._record_fallback_tpm()

    def record_output_audio_bytes(self, num_bytes: int) -> None:
        if not self._session_active or num_bytes <= 0:
            return
        self._output_audio_seconds += num_bytes / 48000.0
        if not self._got_server_usage:
            self._record_fallback_tpm()

    def record_server_usage(self, payload: dict[str, Any]) -> None:
        in_tok = int(payload.get("prompt_tokens") or 0)
        out_tok = int(payload.get("response_tokens") or 0)
        cached_tok = int(payload.get("cached_tokens") or 0)
        total_tok = int(payload.get("total_tokens") or (in_tok + out_tok))
        tier = str(payload.get("service_tier") or "").strip()
        if tier:
            self._service_tier = tier

        if total_tok <= 0 and in_tok <= 0 and out_tok <= 0:
            return
        if not self._got_server_usage:
            self._tpm_events.clear()
            self._got_server_usage = True

        self._server_input_tokens += in_tok
        self._server_output_tokens += out_tok
        self._server_cached_tokens += cached_tok
        self._server_total_tokens += total_tok
        self._record_tpm(total_tok)

    def _record_fallback_tpm(self) -> None:
        est_total = self._current_input_tokens() + self._current_output_tokens()
        delta = est_total - self._last_fallback_total
        if delta > 0:
            self._last_fallback_total = est_total
            self._record_tpm(delta)

    def _record_tpm(self, delta_tokens: int) -> None:
        now = time.monotonic()
        self._tpm_events.append((now, delta_tokens))
        self._prune_tpm(now)

    def _prune_tpm(self, now: float | None = None) -> None:
        now = now if now is not None else time.monotonic()
        cutoff = now - 60.0
        while self._tpm_events and self._tpm_events[0][0] < cutoff:
            self._tpm_events.popleft()

    def _current_input_tokens(self) -> int:
        if self._got_server_usage:
            return self._server_input_tokens
        return int(round(self._input_audio_seconds * AUDIO_TOKENS_PER_SECOND))

    def _current_output_tokens(self) -> int:
        if self._got_server_usage:
            return self._server_output_tokens
        return int(round(self._output_audio_seconds * AUDIO_TOKENS_PER_SECOND))

    def _current_total_tokens(self) -> int:
        if self._got_server_usage:
            return max(self._server_total_tokens, self._server_input_tokens + self._server_output_tokens)
        return self._current_input_tokens() + self._current_output_tokens()

    def end_session(self) -> None:
        if not self._session_active:
            return

        in_tok = self._current_input_tokens()
        out_tok = self._current_output_tokens()
        total_tok = self._current_total_tokens()
        secs = self._session_seconds
        cost = estimate_cost_usd(in_tok, out_tok)

        if total_tok > 0 or secs >= 1.0:
            today = self._today_key()
            month = self._month_key()
            for bucket_map, key in ((self._data["daily"], today), (self._data["monthly"], month)):
                b = bucket_map.setdefault(
                    key,
                    {
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "total_tokens": 0,
                        "seconds": 0.0,
                        "cost_usd": 0.0,
                        "sessions": 0,
                    },
                )
                b["input_tokens"] += in_tok
                b["output_tokens"] += out_tok
                b["total_tokens"] += total_tok
                b["seconds"] += secs
                b["cost_usd"] += cost
                b["sessions"] += 1

            at = self._data["all_time"]
            at["input_tokens"] += in_tok
            at["output_tokens"] += out_tok
            at["total_tokens"] += total_tok
            at["seconds"] += secs
            at["cost_usd"] += cost
            at["sessions"] += 1

            rec = SessionUsageRecord(
                started_at=self._session_started_at,
                direction=self._session_pair_label,
                active_seconds=secs,
                input_tokens=in_tok,
                output_tokens=out_tok,
                cached_tokens=self._server_cached_tokens,
                total_tokens=total_tok,
                estimated_cost_usd=cost,
                used_server_metrics=self._got_server_usage,
            )
            recent: list[dict[str, Any]] = self._data["recent_sessions"]
            recent.insert(0, asdict(rec))
            del recent[MAX_RECENT_SESSIONS:]
            self._save()

        self._session_active = False
        self._tpm_events.clear()

    def reset_today(self) -> None:
        self._data["daily"].pop(self._today_key(), None)
        self._save()

    def reset_all(self) -> None:
        self._data = self._empty_store()
        self._save()

    def snapshot(self) -> UsageSnapshot:
        self._prune_tpm()
        rolling_tpm = sum(tok for _, tok in self._tpm_events)

        cur_in = self._current_input_tokens() if self._session_active else 0
        cur_out = self._current_output_tokens() if self._session_active else 0
        cur_cached = self._server_cached_tokens if self._session_active else 0
        cur_total = self._current_total_tokens() if self._session_active else 0
        cur_secs = self._session_seconds if self._session_active else 0.0
        cur_cost = estimate_cost_usd(cur_in, cur_out)

        if cur_secs >= 15.0 and cur_total > 0:
            tpm = (cur_total / cur_secs) * 60.0
            cost_per_hr = (cur_cost / cur_secs) * 3600.0
        elif rolling_tpm > 0:
            tpm = float(rolling_tpm)
            cost_per_hr = estimate_cost_usd(int(tpm * 0.5), int(tpm * 0.5)) * 60.0
        else:
            tpm = AUDIO_TOKENS_PER_SECOND * 2.0 * 60.0
            cost_per_hr = estimate_cost_usd(
                int(AUDIO_TOKENS_PER_SECOND * 3600), int(AUDIO_TOKENS_PER_SECOND * 3600)
            )

        proj_60m_tokens = int(round(tpm * 60.0))

        today_b = self._data["daily"].get(self._today_key(), {})
        month_b = self._data["monthly"].get(self._month_key(), {})
        at_b = self._data["all_time"]

        recent = [
            SessionUsageRecord(**{k: v for k, v in item.items() if k in SessionUsageRecord.__dataclass_fields__})
            for item in self._data.get("recent_sessions", [])
            if isinstance(item, dict)
        ]

        return UsageSnapshot(
            session_active=self._session_active,
            session_seconds=cur_secs,
            session_input_tokens=cur_in,
            session_output_tokens=cur_out,
            session_cached_tokens=cur_cached,
            session_total_tokens=cur_total,
            session_cost_usd=cur_cost,
            session_used_server_metrics=self._got_server_usage,
            service_tier=self._service_tier,
            rolling_tpm=rolling_tpm,
            tokens_per_minute=tpm,
            projected_60m_tokens=proj_60m_tokens,
            projected_60m_cost_usd=cost_per_hr,
            today_tokens=int(today_b.get("total_tokens", 0)) + cur_total,
            today_input_tokens=int(today_b.get("input_tokens", 0)) + cur_in,
            today_output_tokens=int(today_b.get("output_tokens", 0)) + cur_out,
            today_seconds=float(today_b.get("seconds", 0.0)) + cur_secs,
            today_cost_usd=float(today_b.get("cost_usd", 0.0)) + cur_cost,
            today_sessions=int(today_b.get("sessions", 0)) + (1 if self._session_active else 0),
            month_tokens=int(month_b.get("total_tokens", 0)) + cur_total,
            month_seconds=float(month_b.get("seconds", 0.0)) + cur_secs,
            month_cost_usd=float(month_b.get("cost_usd", 0.0)) + cur_cost,
            all_time_tokens=int(at_b.get("total_tokens", 0)) + cur_total,
            all_time_cost_usd=float(at_b.get("cost_usd", 0.0)) + cur_cost,
            recent_sessions=recent,
        )
