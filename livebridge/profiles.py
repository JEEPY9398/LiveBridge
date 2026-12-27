"""Reusable event/domain profiles, structured glossaries, JSON/CSV import-export, and prompt builder."""

from __future__ import annotations

import copy
import csv
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from .languages import get_language
from .paths import profiles_file_path

ToneMode = Literal["neutral", "formal", "conversational", "reverent"]

# Protestant/Evangelical FR <-> TR theological & Bible book glossary pack
CHURCH_FR_TR_GLOSSARY: list[tuple[str, str]] = [
    ("Dieu", "Tanrı"),
    ("le Seigneur", "Rab"),
    ("Jésus-Christ", "İsa Mesih"),
    ("le Saint-Esprit", "Kutsal Ruh"),
    ("la grâce", "lütuf"),
    ("la miséricorde", "merhamet"),
    ("le salut", "kurtuluş"),
    ("la foi", "iman"),
    ("le péché", "günah"),
    ("la repentance", "tövbe"),
    ("le pardon", "bağışlanma"),
    ("la rédemption", "kurtulmalık / fidyeyle kurtuluş"),
    ("la justification", "aklanma"),
    ("la sanctification", "kutsallaşma"),
    ("la justice (de Dieu)", "doğruluk"),
    ("l'alliance", "antlaşma"),
    ("l'Évangile / la Bonne Nouvelle", "Müjde / İncil"),
    ("la croix", "çarmıh"),
    ("la résurrection", "diriliş"),
    ("le baptême", "vaftiz"),
    ("la Sainte Cène", "Rab'bin Sofrası"),
    ("le Royaume de Dieu", "Tanrı'nın Egemenliği"),
    ("la vie éternelle", "sonsuz yaşam"),
    ("la louange", "övgü"),
    ("l'adoration", "tapınma"),
    ("la prière", "dua"),
    ("la bénédiction", "bereket / kutsama"),
    ("l'Église", "Kilise"),
    ("le pasteur", "pastör / çoban"),
    ("l'ancien", "ihtiyar"),
    ("le disciple", "öğrenci"),
    ("l'apôtre", "elçi"),
    ("le prophète", "peygamber"),
    ("les Écritures / la Bible", "Kutsal Yazılar / Kutsal Kitap"),
    ("le verset", "ayet"),
    ("le chapitre", "bölüm"),
    ("Amen", "Amin"),
    ("Alléluia", "Haleluya"),
    ("Genèse", "Yaratılış"),
    ("Exode", "Mısır'dan Çıkış"),
    ("Psaumes", "Mezmurlar"),
    ("Proverbes", "Özdeyişler"),
    ("Ésaïe", "Yeşaya"),
    ("Jérémie", "Yeremya"),
    ("Matthieu", "Matta"),
    ("Marc", "Markos"),
    ("Luc", "Luka"),
    ("Jean", "Yuhanna"),
    ("Actes des Apôtres", "Elçilerin İşleri"),
    ("Romains", "Romalılar"),
    ("Corinthiens", "Korintliler"),
    ("Galates", "Galatyalılar"),
    ("Éphésiens", "Efesliler"),
    ("Philippiens", "Filipililer"),
    ("Colossiens", "Koloseliler"),
    ("Hébreux", "İbraniler"),
    ("Jacques", "Yakup"),
    ("Pierre", "Petrus"),
    ("Apocalypse", "Vahiy"),
]


@dataclass
class GlossaryEntry:
    term_a: str
    term_b: str
    notes: str = ""


@dataclass
class EventProfile:
    profile_id: str
    name: str
    domain: str = "general"
    is_builtin: bool = False
    lang_a: str = "en"
    lang_b: str = "es"
    tone: ToneMode = "neutral"
    context_summary: str = ""
    topic: str = ""
    key_references: str = ""
    proper_names: str = ""
    glossary: list[GlossaryEntry] = field(default_factory=list)
    extra_notes: str = ""

    def has_active_context(self) -> bool:
        return bool(
            self.topic.strip()
            or self.key_references.strip()
            or self.proper_names.strip()
            or self.extra_notes.strip()
            or self.glossary
        )

    def to_dict(self) -> dict:
        data = asdict(self)
        return data

    @classmethod
    def from_dict(cls, raw: dict) -> "EventProfile":
        entries_raw = raw.get("glossary", [])
        glossary: list[GlossaryEntry] = []
        if isinstance(entries_raw, list):
            for item in entries_raw:
                if isinstance(item, dict):
                    ta = str(item.get("term_a", "")).strip()
                    tb = str(item.get("term_b", "")).strip()
                    notes = str(item.get("notes", "")).strip()
                    if ta or tb:
                        glossary.append(GlossaryEntry(term_a=ta, term_b=tb, notes=notes))
        tone = str(raw.get("tone", "neutral"))
        if tone not in ("neutral", "formal", "conversational", "reverent"):
            tone = "neutral"
        return cls(
            profile_id=str(raw.get("profile_id") or f"custom_{uuid.uuid4().hex[:8]}"),
            name=str(raw.get("name") or "Untitled Profile"),
            domain=str(raw.get("domain") or "custom"),
            is_builtin=bool(raw.get("is_builtin", False)),
            lang_a=str(raw.get("lang_a") or "en"),
            lang_b=str(raw.get("lang_b") or "es"),
            tone=tone,  # type: ignore[arg-type]
            context_summary=str(raw.get("context_summary") or ""),
            topic=str(raw.get("topic") or ""),
            key_references=str(raw.get("key_references") or ""),
            proper_names=str(raw.get("proper_names") or ""),
            glossary=glossary,
            extra_notes=str(raw.get("extra_notes") or ""),
        )


def builtin_profiles() -> list[EventProfile]:
    """Return fresh copies of the 5 starter domain profiles."""
    return [
        EventProfile(
            profile_id="general",
            name="General / Neutral",
            domain="general",
            is_builtin=True,
            lang_a="en",
            lang_b="es",
            tone="neutral",
            context_summary=(
                "Live simultaneous speech translation for general events, talks, and conversations. "
                "Keep translations accurate, natural, and faithful to the speaker's pacing."
            ),
        ),
        EventProfile(
            profile_id="conference",
            name="Conference / Keynote",
            domain="conference",
            is_builtin=True,
            lang_a="en",
            lang_b="fr",
            tone="formal",
            context_summary=(
                "Live keynote and conference presentation interpretation for an audience. "
                "Use polished, formal register and preserve product names, technical acronyms, and slide terminology."
            ),
        ),
        EventProfile(
            profile_id="business",
            name="Business Meeting",
            domain="business",
            is_builtin=True,
            lang_a="en",
            lang_b="de",
            tone="formal",
            context_summary=(
                "Professional business meeting and executive briefing interpretation. "
                "Preserve numbers, dates, KPIs, company names, and action items accurately."
            ),
        ),
        EventProfile(
            profile_id="tour_guide",
            name="Tour Guide / Museum",
            domain="tour_guide",
            is_builtin=True,
            lang_a="en",
            lang_b="fr",
            tone="conversational",
            context_summary=(
                "Live guided tour and museum narration for wireless headset listeners. "
                "Keep delivery warm, clear, and engaging while keeping historical landmarks and proper names accurate."
            ),
        ),
        EventProfile(
            profile_id="church_protestant",
            name="Church / Christian (Protestant)",
            domain="church",
            is_builtin=True,
            lang_a="fr",
            lang_b="tr",
            tone="reverent",
            context_summary=(
                "Live Protestant/Evangelical Christian church sermon and worship interpretation. "
                "Preserve pastoral warmth, direct address to the congregation, and standard Protestant "
                "Biblical terminology (Segond 21 / Kutsal Kitap Yeni Çeviri when translating French <-> Turkish)."
            ),
            glossary=[GlossaryEntry(term_a=fr, term_b=tr) for fr, tr in CHURCH_FR_TR_GLOSSARY],
        ),
    ]


class ProfileStore:
    """Manages persistent event profiles alongside starter templates and JSON/CSV import-export."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or profiles_file_path()
        self._profiles: dict[str, EventProfile] = {}
        self._load()

    def _load(self) -> None:
        self._profiles = {p.profile_id: p for p in builtin_profiles()}
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        items = raw.get("profiles", []) if isinstance(raw, dict) else []
        for item in items:
            if isinstance(item, dict):
                prof = EventProfile.from_dict(item)
                self._profiles[prof.profile_id] = prof

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "profiles": [p.to_dict() for p in self._profiles.values()]}
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self._path)

    def list_profiles(self) -> list[EventProfile]:
        builtins = [p for p in self._profiles.values() if p.is_builtin]
        customs = sorted(
            [p for p in self._profiles.values() if not p.is_builtin],
            key=lambda p: p.name.lower(),
        )
        return [copy.deepcopy(p) for p in builtins + customs]

    def get_profile(self, profile_id: str) -> EventProfile:
        if profile_id in self._profiles:
            return copy.deepcopy(self._profiles[profile_id])
        return copy.deepcopy(self._profiles["general"])

    def save_profile(self, profile: EventProfile) -> EventProfile:
        cleaned = copy.deepcopy(profile)
        if not cleaned.profile_id:
            slug = re.sub(r"[^a-z0-9]+", "_", cleaned.name.lower()).strip("_") or "profile"
            cleaned.profile_id = f"{slug}_{uuid.uuid4().hex[:6]}"
        self._profiles[cleaned.profile_id] = cleaned
        self._save()
        return copy.deepcopy(cleaned)

    def duplicate_profile(self, profile_id: str, new_name: str | None = None) -> EventProfile:
        src = self.get_profile(profile_id)
        src.profile_id = f"custom_{uuid.uuid4().hex[:8]}"
        src.is_builtin = False
        src.name = new_name or f"{src.name} (Copy)"
        return self.save_profile(src)

    def delete_profile(self, profile_id: str) -> bool:
        prof = self._profiles.get(profile_id)
        if prof is None or prof.is_builtin:
            return False
        del self._profiles[profile_id]
        self._save()
        return True

    def reset_builtin_profile(self, profile_id: str) -> EventProfile | None:
        defaults = {p.profile_id: p for p in builtin_profiles()}
        if profile_id not in defaults:
            return None
        self._profiles[profile_id] = defaults[profile_id]
        self._save()
        return copy.deepcopy(defaults[profile_id])

    # ------------------------------------------------------------------
    # JSON & CSV Import / Export for team sharing
    # ------------------------------------------------------------------
    @staticmethod
    def export_profile_json(profile: EventProfile, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        payload = {"format": "livebridge-profile", "version": 1, "profile": profile.to_dict()}
        dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return dest

    def import_profile_json(self, src: Path) -> EventProfile:
        raw = json.loads(src.read_text(encoding="utf-8"))
        prof_dict = raw.get("profile", raw) if isinstance(raw, dict) else {}
        if not isinstance(prof_dict, dict):
            raise ValueError("Invalid LiveBridge profile JSON.")
        prof = EventProfile.from_dict(prof_dict)
        prof.is_builtin = False
        if prof.profile_id in self._profiles:
            prof.profile_id = f"imported_{uuid.uuid4().hex[:8]}"
        return self.save_profile(prof)

    @staticmethod
    def export_glossary_csv(entries: list[GlossaryEntry], dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["term_a", "term_b", "notes"])
            for item in entries:
                writer.writerow([item.term_a, item.term_b, item.notes])
        return dest

    @staticmethod
    def import_glossary_csv(src: Path) -> list[GlossaryEntry]:
        entries: list[GlossaryEntry] = []
        with src.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            rows = list(reader)
        if not rows:
            return entries
        first = [c.strip().lower() for c in rows[0]]
        start = 1 if (len(first) >= 2 and first[0] in ("term_a", "source", "term a", "from")) else 0
        for row in rows[start:]:
            if len(row) < 2:
                continue
            ta = row[0].strip()
            tb = row[1].strip()
            notes = row[2].strip() if len(row) >= 3 else ""
            if ta or tb:
                entries.append(GlossaryEntry(term_a=ta, term_b=tb, notes=notes))
        return entries


def _tone_guidance(tone: ToneMode) -> str:
    return {
        "neutral": "Use clear, accurate, natural spoken phrasing faithful to the speaker's tone.",
        "formal": "Use polished, formal register suitable for a professional audience or keynote.",
        "conversational": "Use warm, accessible, engaging conversational phrasing for live listeners.",
        "reverent": (
            "Preserve pastoral warmth, direct address to the audience, and reverent register "
            "appropriate for a worship or church setting."
        ),
    }.get(tone, "Use clear, natural spoken phrasing.")


def build_system_instruction(
    profile: EventProfile,
    source_code: str,
    target_code: str,
) -> str:
    """Build a setup-time Gemini 4 Live Translate system_instruction matching target_code."""
    src_lang = get_language(source_code)
    dst_lang = get_language(target_code)

    parts: list[str] = [
        f"You are a real-time simultaneous speech interpreter translating live speech "
        f"from {src_lang.name} into natural spoken {dst_lang.name}.",
        "Translate every spoken word faithfully without skipping brief affirmations, "
        "single-word openings, or transitional words before pauses.",
        _tone_guidance(profile.tone),
    ]

    if profile.context_summary.strip():
        parts.append(profile.context_summary.strip())

    # Map structured glossary terms in the exact active direction
    if profile.glossary:
        reverse = (source_code == profile.lang_b and target_code == profile.lang_a)
        pairs: list[str] = []
        for entry in profile.glossary:
            src_term = entry.term_b if reverse else entry.term_a
            dst_term = entry.term_a if reverse else entry.term_b
            if src_term and dst_term:
                pair_str = f'"{src_term}" -> "{dst_term}"'
                if entry.notes:
                    pair_str += f" ({entry.notes})"
                pairs.append(pair_str)
            elif src_term or dst_term:
                keep = src_term or dst_term
                pairs.append(f'keep "{keep}" accurate')
        if pairs:
            parts.append("Preferred terminology glossary: " + "; ".join(pairs) + ".")

    ctx: list[str] = []
    if profile.topic.strip():
        ctx.append(f"Event topic: {profile.topic.strip()}.")
    if profile.key_references.strip():
        ctx.append(f"Key references / agenda / passages: {profile.key_references.strip()}.")
    if profile.proper_names.strip():
        ctx.append(f"Keep these speaker, organization, and proper names accurate: {profile.proper_names.strip()}.")
    if profile.extra_notes.strip():
        ctx.append(f"Additional interpreter notes: {profile.extra_notes.strip()}")
    if ctx:
        parts.append(" ".join(ctx))

    return "\n".join(parts)
