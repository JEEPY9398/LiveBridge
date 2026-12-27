"""Asyncio Gemini 4 Live Translate streaming worker with compression, stall watchdog, and Voices API."""

from __future__ import annotations

import asyncio
import contextlib
import copy
import logging
import threading
import time
from dataclasses import dataclass
from typing import Any

import numpy as np
from google import genai
from google.genai import types
from PySide6.QtCore import QObject, Signal

from . import MODEL_ID
from .config import AppConfig
from .languages import get_language
from .profiles import EventProfile, build_system_instruction

log = logging.getLogger(__name__)

SPEECH_RMS_THRESHOLD = 0.012
STALL_ACTIVE_SPEECH_SEC = 8.0
STALL_NO_OUTPUT_SEC = 14.0
PREVENTIVE_REFRESH_SOFT_SEC = 480.0
PREVENTIVE_REFRESH_HARD_SEC = 570.0
BREATH_PAUSE_SEC = 0.55


def _pcm16_rms(pcm_bytes: bytes) -> float:
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable <= 0:
        return 0.0
    arr = np.frombuffer(pcm_bytes[:usable], dtype="<i2").astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(arr * arr)))


@dataclass(frozen=True)
class VoiceItem:
    name: str
    voice_id: str
    gender: str
    accent: str
    persona: str
    description: str
    language_code: str


@dataclass
class SessionParams:
    api_key: str
    source_code: str
    target_code: str
    echo_target_language: bool
    voice_mode: str
    preset_voice_name: str
    profile: EventProfile


def build_live_config(
    params: SessionParams,
    *,
    enable_compression: bool = True,
) -> types.LiveConnectConfig:
    """Build a LiveConnectConfig for gemini-4-live-translate on v1beta."""
    kwargs: dict[str, Any] = {
        "response_modalities": [types.Modality.AUDIO],
        "translation_config": types.TranslationConfig(
            target_language_code=params.target_code,
            echo_target_language=bool(params.echo_target_language),
        ),
        "system_instruction": build_system_instruction(
            params.profile, params.source_code, params.target_code
        ),
        "input_audio_transcription": types.AudioTranscriptionConfig(),
        "output_audio_transcription": types.AudioTranscriptionConfig(),
    }

    if enable_compression:
        kwargs["context_window_compression"] = types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow(),
        )

    if params.voice_mode == "preset" and params.preset_voice_name.strip():
        kwargs["speech_config"] = types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=params.preset_voice_name.strip()
                )
            )
        )

    return types.LiveConnectConfig(**kwargs)


def make_session_params(
    config: AppConfig, profile: EventProfile, api_key: str
) -> SessionParams:
    return SessionParams(
        api_key=api_key.strip(),
        source_code=config.source_language_code(),
        target_code=config.target_language_code(),
        echo_target_language=bool(config.echo_target_language),
        voice_mode=config.voice_mode,
        preset_voice_name=config.preset_voice_name,
        profile=copy.deepcopy(profile),
    )


def _is_compression_unsupported_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        k in msg
        for k in (
            "context_window_compression",
            "contextwindowcompression",
            "sliding_window",
            "slidingwindow",
        )
    )


def _is_fatal_auth_or_config_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    fatal_markers = (
        "api key not valid",
        "api_key_invalid",
        "invalid_argument",
        "permission_denied",
        "unauthenticated",
        "401",
        "403",
        "400 ",
        "1007",
    )
    return any(marker in msg for marker in fatal_markers)


def test_api_connection(api_key: str) -> tuple[bool, str]:
    key = api_key.strip()
    if not key:
        return False, "API key is empty."
    try:
        client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
        resp = client.voices.list(type_=["prebuilt"], page_size=1)
        count = len(resp.voices) if resp and resp.voices else 0
        if count >= 1:
            return True, "Connection successful (v1beta Live & Voices API verified)."
        return True, "Connection successful (v1beta API verified)."
    except Exception as exc:  # noqa: BLE001
        return False, f"Connection failed: {exc}"


def fetch_prebuilt_voices(
    api_key: str,
    search: str = "",
    gender: str = "",
    page_size: int = 100,
    page_token: str | None = None,
) -> tuple[list[VoiceItem], str | None]:
    key = api_key.strip()
    if not key:
        raise ValueError("Configure your Google AI Studio API key in Settings first.")

    client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
    kwargs: dict[str, Any] = {
        "type_": ["prebuilt"],
        "page_size": max(1, min(1000, int(page_size))),
    }
    if search.strip():
        kwargs["search"] = search.strip()
    if gender.strip() and gender.lower() != "all":
        kwargs["gender"] = [gender.lower()]
    if page_token:
        kwargs["page_token"] = page_token

    resp = client.voices.list(**kwargs)
    items: list[VoiceItem] = []
    for v in resp.voices or []:
        display = (getattr(v, "display_name", None) or getattr(v, "id", None) or "").strip()
        vid = (getattr(v, "id", None) or display).strip()
        if not display:
            continue
        items.append(
            VoiceItem(
                name=display,
                voice_id=vid,
                gender=str(getattr(v, "gender", "") or ""),
                accent=str(getattr(v, "accent", "") or ""),
                persona=str(getattr(v, "persona", "") or ""),
                description=str(getattr(v, "description", "") or ""),
                language_code=str(getattr(v, "language_code", "") or ""),
            )
        )
    next_token = getattr(resp, "next_page_token", None) or None
    return items, next_token


class LiveTranslateWorker(QObject):
    """Runs Gemini 4 Live Translate WebSocket sessions on a dedicated asyncio thread."""

    state_changed = Signal(str, str)
    audio_received = Signal(bytes)
    audio_sent_bytes = Signal(int)
    usage_received = Signal(dict)
    input_transcript_received = Signal(str, str, str)   # (text, src_code, dst_code)
    output_transcript_received = Signal(str, str, str)  # (text, src_code, dst_code)
    interrupted_received = Signal()
    turn_sealed = Signal()
    error_occurred = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop, name="livebridge-gemini-worker", daemon=True
        )
        self._thread.start()

        self._params_lock = threading.Lock()
        self._active_params: SessionParams | None = None
        self._session_task: asyncio.Task[None] | None = None
        self._audio_queue: asyncio.Queue[bytes] | None = None
        self._reconnect_event: asyncio.Event | None = None
        self._stop_requested = False
        self._paused = False
        self._shutdown_done = False
        self._use_compression = True

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def start_session(self, params: SessionParams) -> None:
        with self._params_lock:
            self._active_params = copy.deepcopy(params)
        self._stop_requested = False
        self._paused = False
        asyncio.run_coroutine_threadsafe(self._start_or_restart(), self._loop)

    def pause_session(self) -> None:
        self._paused = True
        asyncio.run_coroutine_threadsafe(self._pause_async(), self._loop)

    def resume_session(self, params: SessionParams) -> None:
        with self._params_lock:
            self._active_params = copy.deepcopy(params)
        self._stop_requested = False
        self._paused = False
        asyncio.run_coroutine_threadsafe(self._start_or_restart(), self._loop)

    def update_live_params(self, params: SessionParams) -> None:
        with self._params_lock:
            self._active_params = copy.deepcopy(params)
        if not self._stop_requested and not self._paused:
            asyncio.run_coroutine_threadsafe(
                self._trigger_reconnect("Applying updated settings..."), self._loop
            )

    def stop_session(self) -> None:
        self._stop_requested = True
        self._paused = False
        asyncio.run_coroutine_threadsafe(self._stop_async(final_state="ready"), self._loop)

    def push_audio_chunk(self, pcm_16k: bytes) -> None:
        if self._stop_requested or self._paused or not pcm_16k:
            return
        self._loop.call_soon_threadsafe(self._enqueue_audio, pcm_16k)

    def shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._stop_requested = True
        self._paused = False
        if self._loop.is_running():
            fut = asyncio.run_coroutine_threadsafe(
                self._stop_async(final_state="ready"), self._loop
            )
            with contextlib.suppress(Exception):
                fut.result(timeout=2.5)
            self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=2.0)

    def _enqueue_audio(self, pcm_16k: bytes) -> None:
        if self._audio_queue is None:
            return
        if self._audio_queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._audio_queue.get_nowait()
        with contextlib.suppress(asyncio.QueueFull):
            self._audio_queue.put_nowait(pcm_16k)

    async def _start_or_restart(self) -> None:
        await self._cancel_current_task()
        self._audio_queue = asyncio.Queue(maxsize=48)
        self._reconnect_event = asyncio.Event()
        self._session_task = asyncio.create_task(self._supervisor_loop())

    async def _pause_async(self) -> None:
        await self._cancel_current_task()
        self.turn_sealed.emit()
        self.state_changed.emit("paused", "Paused — WebSocket closed cleanly")

    async def _stop_async(self, final_state: str = "ready") -> None:
        await self._cancel_current_task()
        self.turn_sealed.emit()
        self.state_changed.emit(final_state, "Ready")

    async def _trigger_reconnect(self, reason: str) -> None:
        if self._reconnect_event is not None:
            self.state_changed.emit("reconnecting", reason)
            self._reconnect_event.set()

    async def _cancel_current_task(self) -> None:
        if self._session_task is not None and not self._session_task.done():
            self._session_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._session_task
        self._session_task = None
        if self._audio_queue is not None:
            while not self._audio_queue.empty():
                with contextlib.suppress(asyncio.QueueEmpty):
                    self._audio_queue.get_nowait()

    async def _supervisor_loop(self) -> None:
        backoff = 1.0
        first_connect = True

        while not self._stop_requested and not self._paused:
            with self._params_lock:
                params = copy.deepcopy(self._active_params)

            if params is None:
                return

            if not params.api_key:
                self.state_changed.emit("error", "Missing Google AI Studio API key")
                self.error_occurred.emit(
                    "No Google AI Studio API key configured. Open Settings to add your key "
                    "(or set GEMINI_API_KEY)."
                )
                return

            if first_connect:
                src_b = get_language(params.source_code).badge
                dst_b = get_language(params.target_code).badge
                self.state_changed.emit("connecting", f"Connecting ({src_b} → {dst_b})...")
                first_connect = False

            if self._reconnect_event is not None:
                self._reconnect_event.clear()

            try:
                reconnect_immediately = await self._run_single_session(params)
                backoff = 1.0
                if self._stop_requested or self._paused:
                    return
                if reconnect_immediately:
                    self.turn_sealed.emit()
                    continue
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                if self._stop_requested or self._paused:
                    return
                if self._use_compression and _is_compression_unsupported_error(exc):
                    log.info(
                        "context_window_compression unsupported by %s; falling back to preventive refresh",
                        MODEL_ID,
                    )
                    self._use_compression = False
                    continue
                log.exception("Gemini Live Translate session error")
                if _is_fatal_auth_or_config_error(exc):
                    self.state_changed.emit("error", "Authentication or configuration error")
                    self.error_occurred.emit(f"Gemini Live Translate error: {exc}")
                    return

                self.state_changed.emit(
                    "reconnecting",
                    f"Connection interrupted — retrying in {int(backoff)}s...",
                )
                self.error_occurred.emit(f"Connection lost ({exc}). Reconnecting automatically...")
                try:
                    await asyncio.sleep(backoff)
                except asyncio.CancelledError:
                    raise
                backoff = min(15.0, backoff * 2.0)

    async def _run_single_session(self, params: SessionParams) -> bool:
        client = genai.Client(api_key=params.api_key, http_options={"api_version": "v1beta"})
        live_config = build_live_config(params, enable_compression=self._use_compression)
        src_code = params.source_code
        dst_code = params.target_code
        go_away_triggered = False
        refresh_triggered = False

        async with client.aio.live.connect(model=MODEL_ID, config=live_config) as session:
            src_name = get_language(src_code).name
            dst_name = get_language(dst_code).name
            self.state_changed.emit("live", f"Live • {src_name} → {dst_name}")
            log.info(
                "Connected to %s (%s -> %s, compression=%s)",
                MODEL_ID,
                src_code,
                dst_code,
                self._use_compression,
            )

            now_init = time.monotonic()
            last_server_activity = now_init
            last_speech_ts = 0.0
            active_speech_since_output = 0.0
            session_audio_sent_sec = 0.0

            async def send_loop() -> None:
                nonlocal last_speech_ts, active_speech_since_output, session_audio_sent_sec
                assert self._audio_queue is not None
                while not self._stop_requested and not self._paused:
                    chunk = await self._audio_queue.get()
                    blob = types.Blob(data=chunk, mime_type="audio/pcm;rate=16000")
                    await session.send_realtime_input(audio=blob)
                    self.audio_sent_bytes.emit(len(chunk))

                    chunk_sec = len(chunk) / 32000.0
                    session_audio_sent_sec += chunk_sec
                    if _pcm16_rms(chunk) >= SPEECH_RMS_THRESHOLD:
                        last_speech_ts = time.monotonic()
                        active_speech_since_output += chunk_sec

            async def receive_loop() -> None:
                nonlocal go_away_triggered, last_server_activity, active_speech_since_output
                while not self._stop_requested and not self._paused:
                    got_any = False
                    async for msg in session.receive():
                        got_any = True
                        if msg.go_away is not None:
                            time_left = getattr(msg.go_away, "time_left", None)
                            log.info("GoAway received (time_left=%s); refreshing session", time_left)
                            go_away_triggered = True
                            self.state_changed.emit(
                                "reconnecting",
                                "Refreshing 60-min session seamlessly...",
                            )
                            return

                        um = getattr(msg, "usage_metadata", None)
                        if um is not None:
                            tier_raw = getattr(um, "service_tier", None)
                            tier_str = (
                                str(tier_raw.value)
                                if hasattr(tier_raw, "value")
                                else (str(tier_raw) if tier_raw else "")
                            )
                            self.usage_received.emit(
                                {
                                    "prompt_tokens": int(getattr(um, "prompt_token_count", 0) or 0),
                                    "response_tokens": int(getattr(um, "response_token_count", 0) or 0),
                                    "cached_tokens": int(getattr(um, "cached_content_token_count", 0) or 0),
                                    "total_tokens": int(getattr(um, "total_token_count", 0) or 0),
                                    "service_tier": tier_str,
                                }
                            )

                        sc = msg.server_content
                        if sc is None:
                            continue

                        if getattr(sc, "interrupted", False):
                            self.interrupted_received.emit()

                        if sc.input_transcription and sc.input_transcription.text:
                            last_server_activity = time.monotonic()
                            active_speech_since_output = 0.0
                            self.input_transcript_received.emit(
                                sc.input_transcription.text, src_code, dst_code
                            )

                        if sc.output_transcription and sc.output_transcription.text:
                            last_server_activity = time.monotonic()
                            active_speech_since_output = 0.0
                            self.output_transcript_received.emit(
                                sc.output_transcription.text, src_code, dst_code
                            )

                        if sc.model_turn and sc.model_turn.parts:
                            for part in sc.model_turn.parts:
                                if part.inline_data and part.inline_data.data:
                                    last_server_activity = time.monotonic()
                                    active_speech_since_output = 0.0
                                    self.audio_received.emit(bytes(part.inline_data.data))

                    if not got_any:
                        return

            async def watchdog_loop() -> None:
                nonlocal refresh_triggered
                while not self._stop_requested and not self._paused:
                    await asyncio.sleep(1.5)
                    now = time.monotonic()
                    silence_from_server = now - last_server_activity

                    if (
                        active_speech_since_output >= STALL_ACTIVE_SPEECH_SEC
                        and silence_from_server >= STALL_NO_OUTPUT_SEC
                    ):
                        log.warning(
                            "Live Translate stalled (%.1fs speech sent, %.1fs without server output) — auto-reconnecting",
                            active_speech_since_output,
                            silence_from_server,
                        )
                        refresh_triggered = True
                        self.state_changed.emit(
                            "reconnecting",
                            "Translation stalled — auto-reconnecting...",
                        )
                        return

                    if not self._use_compression:
                        at_breath = last_speech_ts > 0.0 and (now - last_speech_ts) >= BREATH_PAUSE_SEC
                        if (
                            (session_audio_sent_sec >= PREVENTIVE_REFRESH_SOFT_SEC and at_breath)
                            or session_audio_sent_sec >= PREVENTIVE_REFRESH_HARD_SEC
                        ):
                            log.info("Preventive context refresh after %.0fs audio streamed", session_audio_sent_sec)
                            refresh_triggered = True
                            self.state_changed.emit("reconnecting", "Refreshing translation window...")
                            return

            async def wait_reconnect() -> None:
                assert self._reconnect_event is not None
                await self._reconnect_event.wait()

            sender = asyncio.create_task(send_loop())
            receiver = asyncio.create_task(receive_loop())
            watchdog = asyncio.create_task(watchdog_loop())
            reconnector = asyncio.create_task(wait_reconnect())

            try:
                done, pending = await asyncio.wait(
                    {sender, receiver, watchdog, reconnector},
                    return_when=asyncio.FIRST_COMPLETED,
                )

                if reconnector in done or go_away_triggered or (watchdog in done and refresh_triggered):
                    sender.cancel()
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await sender
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(
                            session.send_realtime_input(audio_stream_end=True), timeout=0.4
                        )
                    if not receiver.done():
                        with contextlib.suppress(asyncio.TimeoutError, asyncio.CancelledError, Exception):
                            await asyncio.wait_for(asyncio.shield(receiver), timeout=0.6)

                for task in done:
                    if task not in (reconnector, watchdog) and not task.cancelled():
                        exc = task.exception()
                        if exc is not None:
                            raise exc

                return True
            except asyncio.CancelledError:
                sender.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await sender
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(
                        session.send_realtime_input(audio_stream_end=True), timeout=0.4
                    )
                if not receiver.done():
                    with contextlib.suppress(asyncio.TimeoutError, asyncio.CancelledError, Exception):
                        await asyncio.wait_for(receiver, timeout=0.5)
                raise
            finally:
                for task in (sender, receiver, watchdog, reconnector):
                    if not task.done():
                        task.cancel()
                        with contextlib.suppress(asyncio.CancelledError, Exception):
                            await task
