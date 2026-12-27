"""Persistent cross-platform LiveBridge configuration and legacy one-time migration."""

from __future__ import annotations

import json
import logging
import os
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from . import DEFAULT_GITHUB_REPO
from .paths import (
    config_file_path,
    default_transcript_dir,
    legacy_gemini_sermon_config_path,
    legacy_gemini_sermon_usage_path,
    usage_file_path,
)
from .profiles import GlossaryEntry, ProfileStore
from .secrets import SecretStore

log = logging.getLogger(__name__)

ActiveDirection = Literal["a_to_b", "b_to_a"]
VoiceMode = Literal["replicate", "preset"]
ThemeMode = Literal["dark", "light"]
UsagePlanMode = Literal["free", "paid"]
UILanguage = Literal["en", "fr", "tr", "es"]
CaptionBgMode = Literal["dark", "light", "chroma_green", "chroma_blue"]

CURATED_VOICES: list[dict[str, str]] = [
    {"name": "Kore", "gender": "Female", "style": "Firm, clear"},
    {"name": "Aoede", "gender": "Female", "style": "Warm, articulate"},
    {"name": "Leda", "gender": "Female", "style": "Calm, gentle"},
    {"name": "Zephyr", "gender": "Female", "style": "Bright, expressive"},
    {"name": "Sulafat", "gender": "Female", "style": "Warm, composed"},
    {"name": "Charon", "gender": "Male", "style": "Informative, steady"},
    {"name": "Orus", "gender": "Male", "style": "Firm, resonant"},
    {"name": "Fenrir", "gender": "Male", "style": "Strong, engaging"},
    {"name": "Puck", "gender": "Male", "style": "Upbeat, natural"},
    {"name": "Iapetus", "gender": "Male", "style": "Clear, calm"},
]

DEFAULT_FAVORITE_PAIRS: list[list[str]] = [
    ["en", "es"],
    ["fr", "tr"],
    ["en", "fr"],
    ["en", "de"],
    ["en", "ar"],
]


@dataclass
class AppConfig:
    lang_a: str = "en"
    lang_b: str = "es"
    active_direction: ActiveDirection = "a_to_b"
    favorite_pairs: list[list[str]] = field(
        default_factory=lambda: [pair[:] for pair in DEFAULT_FAVORITE_PAIRS]
    )
    active_profile_id: str = "general"
    ui_language: UILanguage = "en"
    first_run_completed: bool = False

    input_device_id: str = ""
    output_device_id: str = ""
    input_gain: float = 1.0
    output_volume: float = 1.0
    noise_suppression: bool = False

    voice_mode: VoiceMode = "replicate"
    preset_voice_name: str = "Kore"
    echo_target_language: bool = False

    theme: ThemeMode = "dark"
    transcript_font_size: int = 15
    auto_save_transcript: bool = False
    transcript_save_dir: str = field(default_factory=lambda: str(default_transcript_dir()))

    captions_font_size: int = 34
    captions_bg_mode: CaptionBgMode = "dark"
    captions_show_source: bool = True

    usage_plan_mode: UsagePlanMode = "free"
    free_daily_token_limit: int = 1_000_000
    paid_credit_budget_usd: float = 5.0

    check_updates_on_startup: bool = True
    github_repo: str = DEFAULT_GITHUB_REPO

    def source_language_code(self) -> str:
        return self.lang_a if self.active_direction == "a_to_b" else self.lang_b

    def target_language_code(self) -> str:
        return self.lang_b if self.active_direction == "a_to_b" else self.lang_a

    def effective_api_key(self, secrets: SecretStore | None = None) -> str:
        store = secrets or SecretStore()
        stored = store.get_api_key()
        if stored:
            return stored
        return os.environ.get("GEMINI_API_KEY", "").strip()

    def api_key_from_env(self, secrets: SecretStore | None = None) -> bool:
        store = secrets or SecretStore()
        return not store.get_api_key() and bool(os.environ.get("GEMINI_API_KEY", "").strip())

    def add_favorite_pair(self, code_a: str, code_b: str) -> None:
        if not code_a or not code_b or code_a == code_b:
            return
        pair = [code_a, code_b]
        existing = [p for p in self.favorite_pairs if p != pair and p != [code_b, code_a]]
        self.favorite_pairs = [pair] + existing[:11]

    def _clamp(self) -> None:
        if self.active_direction not in ("a_to_b", "b_to_a"):
            self.active_direction = "a_to_b"
        if self.voice_mode not in ("replicate", "preset"):
            self.voice_mode = "replicate"
        if self.theme not in ("dark", "light"):
            self.theme = "dark"
        if self.ui_language not in ("en", "fr", "tr", "es"):
            self.ui_language = "en"
        if self.usage_plan_mode not in ("free", "paid"):
            self.usage_plan_mode = "free"
        if self.captions_bg_mode not in ("dark", "light", "chroma_green", "chroma_blue"):
            self.captions_bg_mode = "dark"
        self.input_gain = max(0.2, min(3.0, float(self.input_gain)))
        self.output_volume = max(0.0, min(1.5, float(self.output_volume)))
        self.transcript_font_size = max(11, min(28, int(self.transcript_font_size)))
        self.captions_font_size = max(18, min(72, int(self.captions_font_size)))
        self.free_daily_token_limit = max(10_000, min(1_000_000_000, int(self.free_daily_token_limit)))
        self.paid_credit_budget_usd = max(0.5, min(100_000.0, float(self.paid_credit_budget_usd)))
        clean_pairs: list[list[str]] = []
        for p in self.favorite_pairs:
            if isinstance(p, list) and len(p) == 2 and p[0] and p[1] and p[0] != p[1]:
                clean_pairs.append([str(p[0]), str(p[1])])
        self.favorite_pairs = clean_pairs or [pair[:] for pair in DEFAULT_FAVORITE_PAIRS]

    @classmethod
    def load(
        cls,
        path: Path | None = None,
        *,
        secrets: SecretStore | None = None,
        profiles: ProfileStore | None = None,
        allow_legacy_migration: bool = True,
    ) -> "AppConfig":
        cfg_path = path or config_file_path()
        if not cfg_path.exists():
            if allow_legacy_migration and path is None:
                migrated = cls._try_migrate_legacy(secrets=secrets, profiles=profiles)
                if migrated is not None:
                    migrated.save(cfg_path)
                    return migrated
            return cls()
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in raw.items() if k in valid_fields}
        cfg = cls(**filtered)
        cfg._clamp()
        return cfg

    @classmethod
    def _try_migrate_legacy(
        cls,
        *,
        secrets: SecretStore | None = None,
        profiles: ProfileStore | None = None,
    ) -> "AppConfig | None":
        """One-time non-destructive migration from ~/.config/gemini-sermon-translator/."""
        legacy_cfg = legacy_gemini_sermon_config_path()
        if not legacy_cfg.exists():
            return None
        try:
            raw = json.loads(legacy_cfg.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(raw, dict):
            return None

        log.info("Migrating settings from %s into LiveBridge", legacy_cfg)
        cfg = cls(
            lang_a="fr",
            lang_b="tr",
            active_direction="b_to_a" if raw.get("direction") == "tr_to_fr" else "a_to_b",
            active_profile_id="church_protestant",
            first_run_completed=True,
            input_device_id=str(raw.get("input_device_id", "")),
            output_device_id=str(raw.get("output_device_id", "")),
            input_gain=float(raw.get("input_gain", 1.0)),
            output_volume=float(raw.get("output_volume", 1.0)),
            noise_suppression=bool(raw.get("noise_suppression", False)),
            voice_mode="preset" if raw.get("voice_mode") == "preset" else "replicate",
            preset_voice_name=str(raw.get("preset_voice_name", "Kore")),
            echo_target_language=bool(raw.get("echo_target_language", False)),
            theme="light" if raw.get("theme") == "light" else "dark",
            transcript_font_size=int(raw.get("transcript_font_size", 15)),
            auto_save_transcript=bool(raw.get("auto_save_transcript", False)),
            transcript_save_dir=str(raw.get("transcript_save_dir") or default_transcript_dir()),
            usage_plan_mode="paid" if raw.get("usage_plan_mode") == "paid" else "free",
            free_daily_token_limit=int(raw.get("free_daily_token_limit", 1_000_000)),
            paid_credit_budget_usd=float(raw.get("paid_credit_budget_usd", 5.0)),
        )
        cfg.add_favorite_pair("fr", "tr")
        cfg._clamp()

        legacy_key = str(raw.get("api_key", "")).strip()
        if legacy_key:
            store = secrets or SecretStore()
            if not store.get_api_key():
                store.set_api_key(legacy_key)

        # Carry over any sermon context into the Church profile
        if profiles is not None:
            church = profiles.get_profile("church_protestant")
            if raw.get("sermon_topic"):
                church.topic = str(raw["sermon_topic"])
            if raw.get("bible_passages"):
                church.key_references = str(raw["bible_passages"])
            if raw.get("speaker_names"):
                church.proper_names = str(raw["speaker_names"])
            if raw.get("custom_glossary"):
                church.extra_notes = str(raw["custom_glossary"])
                # Also parse any "term -> term" lines cleanly
                for line in str(raw["custom_glossary"]).splitlines():
                    if "->" in line:
                        a, b = [s.strip() for s in line.split("->", 1)]
                        if a and b:
                            church.glossary.append(GlossaryEntry(term_a=a, term_b=b))
            profiles.save_profile(church)

        legacy_usage = legacy_gemini_sermon_usage_path()
        dest_usage = usage_file_path()
        if legacy_usage.exists() and not dest_usage.exists():
            try:
                shutil.copy2(legacy_usage, dest_usage)
            except OSError:
                pass

        return cfg

    def save(self, path: Path | None = None) -> Path:
        self._clamp()
        cfg_path = path or config_file_path()
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cfg_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(cfg_path)
        try:
            os.chmod(cfg_path, 0o600)
        except OSError:
            pass
        return cfg_path
