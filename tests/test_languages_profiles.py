"""Tests for 70+ language catalog, starter profiles, JSON/CSV import-export, and prompts."""

from __future__ import annotations

from pathlib import Path

from livebridge.languages import SUPPORTED_LANGUAGES, get_language, search_languages
from livebridge.profiles import (
    EventProfile,
    GlossaryEntry,
    ProfileStore,
    build_system_instruction,
)


def test_supported_languages_catalog() -> None:
    assert len(SUPPORTED_LANGUAGES) >= 70
    assert get_language("fr").name == "French"
    assert get_language("tr").native_name == "Türkçe"
    assert any(lang.code == "ja" for lang in search_languages("日本"))
    assert any(lang.code == "pt-BR" for lang in search_languages("brazil"))


def test_profile_crud_and_json_csv_roundtrip(tmp_path: Path) -> None:
    store = ProfileStore(path=tmp_path / "profiles.json")
    names = {p.profile_id for p in store.list_profiles()}
    assert {"general", "conference", "business", "tour_guide", "church_protestant"} <= names

    # Built-in profiles cannot be deleted
    assert store.delete_profile("general") is False

    # Duplicate, customize, export JSON, re-import
    dup = store.duplicate_profile("conference", "Tech Summit 2026")
    dup.topic = "AI Infrastructure"
    dup.glossary = [GlossaryEntry("deployment pipeline", "canalización de despliegue", "DevOps")]
    store.save_profile(dup)

    json_path = tmp_path / "summit.json"
    ProfileStore.export_profile_json(dup, json_path)
    imported = store.import_profile_json(json_path)
    assert imported.name == "Tech Summit 2026"
    assert imported.profile_id != dup.profile_id
    assert len(imported.glossary) == 1
    assert store.delete_profile(imported.profile_id) is True

    # CSV glossary export/import
    csv_path = tmp_path / "glossary.csv"
    ProfileStore.export_glossary_csv(dup.glossary, csv_path)
    parsed = ProfileStore.import_glossary_csv(csv_path)
    assert len(parsed) == 1
    assert parsed[0].term_a == "deployment pipeline"
    assert parsed[0].term_b == "canalización de despliegue"


def test_direction_aware_system_instruction() -> None:
    prof = EventProfile(
        profile_id="test",
        name="Church FR-TR",
        lang_a="fr",
        lang_b="tr",
        tone="reverent",
        topic="Romans 8",
        glossary=[GlossaryEntry("la grâce", "lütuf")],
    )
    fr_to_tr = build_system_instruction(prof, "fr", "tr")
    assert "from French into natural spoken Turkish" in fr_to_tr
    assert '"la grâce" -> "lütuf"' in fr_to_tr

    tr_to_fr = build_system_instruction(prof, "tr", "fr")
    assert "from Turkish into natural spoken French" in tr_to_fr
    assert '"lütuf" -> "la grâce"' in tr_to_fr
