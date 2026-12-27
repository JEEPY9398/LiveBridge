"""Apple-styled Reusable Event Profiles & Structured Glossary Manager with JSON and CSV import/export."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..config import ThemeMode
from ..languages import SUPPORTED_LANGUAGES, format_language_label, get_language
from ..profiles import EventProfile, GlossaryEntry, ProfileStore
from .theme import get_palette


def populate_language_combo(combo: QComboBox, selected_code: str, *, compact: bool = False) -> None:
    combo.blockSignals(True)
    try:
        combo.clear()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for lang in SUPPORTED_LANGUAGES:
            label = f"{lang.name} ({lang.code})" if compact else format_language_label(lang)
            combo.addItem(label, lang.code)
        completer = combo.completer()
        if completer is not None:
            completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        idx = combo.findData(selected_code)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        if combo.lineEdit() is not None:
            combo.lineEdit().setCursorPosition(0)
    finally:
        combo.blockSignals(False)


class ProfileManagerDialog(QDialog):
    """Create, edit, import/export event profiles and structured Term A <-> Term B glossaries."""

    def __init__(
        self,
        store: ProfileStore,
        active_profile_id: str,
        theme: ThemeMode = "dark",
        is_live: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._theme = theme
        self._selected_profile_id = active_profile_id
        self._current_profile: EventProfile = store.get_profile(active_profile_id)

        self.setWindowTitle("Event Profiles & Glossaries")
        self.setModal(True)
        self.setMinimumSize(940, 660)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(14)

        if is_live:
            pal = get_palette(theme)
            live_note = QLabel(
                "A live translation session is active. Saving profile changes will smoothly "
                "reconnect (~1s) so Gemini applies the updated context and glossary."
            )
            live_note.setWordWrap(True)
            live_note.setStyleSheet(
                f"background-color: {pal.paused_bg}; color: {pal.paused}; "
                f"border: 1px solid {pal.paused_border}; border-radius: 10px; "
                f"padding: 9px 13px; font-size: 12px; font-weight: 500;"
            )
            root.addWidget(live_note)

        body = QHBoxLayout()
        body.setSpacing(16)
        root.addLayout(body, 1)

        # LEFT: macOS Sidebar Profile List + CRUD & JSON Import/Export
        left_col = QVBoxLayout()
        left_col.setSpacing(8)
        list_hdr = QLabel("PROFILES")
        list_hdr.setObjectName("SectionTitle")
        left_col.addWidget(list_hdr)

        self.profile_list = QListWidget()
        self.profile_list.setFixedWidth(268)
        self.profile_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.profile_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.profile_list.currentItemChanged.connect(self._on_profile_selected)
        left_col.addWidget(self.profile_list, 1)

        crud_row1 = QHBoxLayout()
        crud_row1.setSpacing(6)
        self.new_btn = QPushButton("New")
        self.dup_btn = QPushButton("Duplicate")
        self.del_btn = QPushButton("Delete")
        for b in (self.new_btn, self.dup_btn, self.del_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        crud_row1.addWidget(self.new_btn)
        crud_row1.addWidget(self.dup_btn)
        crud_row1.addWidget(self.del_btn)
        left_col.addLayout(crud_row1)

        crud_row2 = QHBoxLayout()
        crud_row2.setSpacing(6)
        self.import_json_btn = QPushButton("Import JSON…")
        self.export_json_btn = QPushButton("Export JSON…")
        for b in (self.import_json_btn, self.export_json_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        crud_row2.addWidget(self.import_json_btn)
        crud_row2.addWidget(self.export_json_btn)
        left_col.addLayout(crud_row2)

        self.reset_builtin_btn = QPushButton("Reset Built-in Template")
        self.reset_builtin_btn.setObjectName("GhostButton")
        self.reset_builtin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        left_col.addWidget(self.reset_builtin_btn)
        body.addLayout(left_col)

        # RIGHT: Grouped Editor Form + Clean Structured Glossary Table
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        form_card = QFrame()
        form_card.setObjectName("SettingsGroup")
        form_wrap = QVBoxLayout(form_card)
        form_wrap.setContentsMargins(16, 13, 16, 14)
        form_wrap.setSpacing(8)

        form = QFormLayout()
        form.setSpacing(9)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.name_edit = QLineEdit()
        form.addRow("Profile name:", self.name_edit)

        lang_row = QHBoxLayout()
        lang_row.setSpacing(8)
        self.lang_a_combo = QComboBox()
        self.lang_b_combo = QComboBox()
        populate_language_combo(self.lang_a_combo, "en")
        populate_language_combo(self.lang_b_combo, "es")
        lang_row.addWidget(QLabel("A:"))
        lang_row.addWidget(self.lang_a_combo, 1)
        lang_row.addWidget(QLabel("↔  B:"))
        lang_row.addWidget(self.lang_b_combo, 1)
        form.addRow("Default pair:", lang_row)

        self.tone_combo = QComboBox()
        self.tone_combo.addItem("Neutral — clear & faithful", "neutral")
        self.tone_combo.addItem("Formal — conferences & business", "formal")
        self.tone_combo.addItem("Conversational — tours & workshops", "conversational")
        self.tone_combo.addItem("Reverent — worship & ceremonies", "reverent")
        form.addRow("Tone / register:", self.tone_combo)

        self.topic_edit = QLineEdit()
        self.topic_edit.setPlaceholderText("e.g., Q4 Product Roadmap, City Architecture Tour, Romans 8")
        form.addRow("Event topic:", self.topic_edit)

        self.refs_edit = QLineEdit()
        self.refs_edit.setPlaceholderText("e.g., Agenda items, slides, landmark stops, or Bible passages")
        form.addRow("Key references:", self.refs_edit)

        self.names_edit = QLineEdit()
        self.names_edit.setPlaceholderText("e.g., Speaker names, company/church names, places")
        form.addRow("Proper names:", self.names_edit)

        self.context_edit = QPlainTextEdit()
        self.context_edit.setFixedHeight(60)
        self.context_edit.setPlaceholderText("Domain context & interpreter guidance…")
        form.addRow("Context summary:", self.context_edit)

        form_wrap.addLayout(form)
        right_col.addWidget(form_card)

        # Structured Term Glossary Table
        gl_hdr = QHBoxLayout()
        gl_hdr.setSpacing(6)
        gl_title = QLabel("GLOSSARY TERMS")
        gl_title.setObjectName("SectionTitle")
        self.add_term_btn = QPushButton("+ Add Term")
        self.add_term_btn.setObjectName("IconButton")
        self.rem_term_btn = QPushButton("Remove")
        self.rem_term_btn.setObjectName("IconButton")
        self.import_csv_btn = QPushButton("Import CSV…")
        self.import_csv_btn.setObjectName("IconButton")
        self.export_csv_btn = QPushButton("Export CSV…")
        self.export_csv_btn.setObjectName("IconButton")
        for b in (self.add_term_btn, self.rem_term_btn, self.import_csv_btn, self.export_csv_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)

        gl_hdr.addWidget(gl_title)
        gl_hdr.addStretch(1)
        gl_hdr.addWidget(self.add_term_btn)
        gl_hdr.addWidget(self.rem_term_btn)
        gl_hdr.addWidget(self.import_csv_btn)
        gl_hdr.addWidget(self.export_csv_btn)
        right_col.addLayout(gl_hdr)

        self.glossary_table = QTableWidget(0, 3)
        self.glossary_table.setHorizontalHeaderLabels(["Term A", "Term B", "Notes (optional)"])
        self.glossary_table.verticalHeader().setVisible(False)
        self.glossary_table.setAlternatingRowColors(True)
        self.glossary_table.setShowGrid(False)
        self.glossary_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.glossary_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.glossary_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.glossary_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        right_col.addWidget(self.glossary_table, 1)

        body.addLayout(right_col, 1)

        # Bottom Save/Close Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.clear_event_btn = QPushButton("Clear Topic / Names")
        self.clear_event_btn.setObjectName("GhostButton")
        self.clear_event_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_row.addWidget(self.clear_event_btn)
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        self.save_apply_btn = QPushButton("Save && Use Profile")
        self.save_apply_btn.setObjectName("PrimaryButton")
        self.save_apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_apply_btn.clicked.connect(self._on_save_and_accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.save_apply_btn)
        root.addLayout(btn_row)

        # Wire events
        self.new_btn.clicked.connect(self._on_new_profile)
        self.dup_btn.clicked.connect(self._on_duplicate_profile)
        self.del_btn.clicked.connect(self._on_delete_profile)
        self.reset_builtin_btn.clicked.connect(self._on_reset_builtin)
        self.import_json_btn.clicked.connect(self._on_import_json)
        self.export_json_btn.clicked.connect(self._on_export_json)
        self.add_term_btn.clicked.connect(self._on_add_term)
        self.rem_term_btn.clicked.connect(self._on_remove_term)
        self.import_csv_btn.clicked.connect(self._on_import_csv)
        self.export_csv_btn.clicked.connect(self._on_export_csv)
        self.clear_event_btn.clicked.connect(self._on_clear_event_fields)
        self.lang_a_combo.currentIndexChanged.connect(self._update_table_headers)
        self.lang_b_combo.currentIndexChanged.connect(self._update_table_headers)

        self._reload_profile_list(select_id=active_profile_id)

    @property
    def selected_profile_id(self) -> str:
        return self._selected_profile_id

    def _reload_profile_list(self, select_id: str) -> None:
        self.profile_list.blockSignals(True)
        try:
            self.profile_list.clear()
            target_row = 0
            for idx, prof in enumerate(self._store.list_profiles()):
                tag = "  ·  Starter" if prof.is_builtin else ""
                item = QListWidgetItem(f"{prof.name}{tag}")
                item.setData(Qt.ItemDataRole.UserRole, prof.profile_id)
                self.profile_list.addItem(item)
                if prof.profile_id == select_id:
                    target_row = idx
            self.profile_list.setCurrentRow(target_row)
        finally:
            self.profile_list.blockSignals(False)

        curr = self.profile_list.currentItem()
        if curr is not None:
            pid = str(curr.data(Qt.ItemDataRole.UserRole))
            self._load_profile_into_editor(self._store.get_profile(pid))

    def _on_profile_selected(self, current: QListWidgetItem | None, previous: QListWidgetItem | None) -> None:
        if previous is not None:
            self._persist_editor_to_store()
        if current is None:
            return
        pid = str(current.data(Qt.ItemDataRole.UserRole))
        self._load_profile_into_editor(self._store.get_profile(pid))

    def _load_profile_into_editor(self, profile: EventProfile) -> None:
        self._current_profile = profile
        self._selected_profile_id = profile.profile_id

        self.name_edit.setText(profile.name)
        idx_a = self.lang_a_combo.findData(profile.lang_a)
        self.lang_a_combo.setCurrentIndex(idx_a if idx_a >= 0 else 0)
        idx_b = self.lang_b_combo.findData(profile.lang_b)
        self.lang_b_combo.setCurrentIndex(idx_b if idx_b >= 0 else 0)

        t_idx = self.tone_combo.findData(profile.tone)
        self.tone_combo.setCurrentIndex(t_idx if t_idx >= 0 else 0)

        self.topic_edit.setText(profile.topic)
        self.refs_edit.setText(profile.key_references)
        self.names_edit.setText(profile.proper_names)
        self.context_edit.setPlainText(profile.context_summary)

        self.del_btn.setEnabled(not profile.is_builtin)
        self.reset_builtin_btn.setVisible(profile.is_builtin)

        self._populate_glossary_table(profile.glossary)
        self._update_table_headers()

    def _update_table_headers(self) -> None:
        code_a = str(self.lang_a_combo.currentData() or "en")
        code_b = str(self.lang_b_combo.currentData() or "es")
        la = get_language(code_a)
        lb = get_language(code_b)
        self.glossary_table.setHorizontalHeaderLabels(
            [f"Term ({la.name})", f"Term ({lb.name})", "Notes (optional)"]
        )

    def _populate_glossary_table(self, entries: list[GlossaryEntry]) -> None:
        self.glossary_table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            self.glossary_table.setItem(row, 0, QTableWidgetItem(entry.term_a))
            self.glossary_table.setItem(row, 1, QTableWidgetItem(entry.term_b))
            self.glossary_table.setItem(row, 2, QTableWidgetItem(entry.notes))

    def _collect_editor_profile(self) -> EventProfile:
        prof = self._current_profile
        prof.name = self.name_edit.text().strip() or "Untitled Profile"
        prof.lang_a = str(self.lang_a_combo.currentData() or prof.lang_a)
        prof.lang_b = str(self.lang_b_combo.currentData() or prof.lang_b)
        tone_val = str(self.tone_combo.currentData() or "neutral")
        if tone_val in ("neutral", "formal", "conversational", "reverent"):
            prof.tone = tone_val  # type: ignore[assignment]
        prof.topic = self.topic_edit.text().strip()
        prof.key_references = self.refs_edit.text().strip()
        prof.proper_names = self.names_edit.text().strip()
        prof.context_summary = self.context_edit.toPlainText().strip()

        entries: list[GlossaryEntry] = []
        for row in range(self.glossary_table.rowCount()):
            ta_item = self.glossary_table.item(row, 0)
            tb_item = self.glossary_table.item(row, 1)
            nt_item = self.glossary_table.item(row, 2)
            ta = ta_item.text().strip() if ta_item else ""
            tb = tb_item.text().strip() if tb_item else ""
            nt = nt_item.text().strip() if nt_item else ""
            if ta or tb:
                entries.append(GlossaryEntry(term_a=ta, term_b=tb, notes=nt))
        prof.glossary = entries
        return prof

    def _persist_editor_to_store(self) -> EventProfile:
        saved = self._store.save_profile(self._collect_editor_profile())
        self._current_profile = saved
        self._selected_profile_id = saved.profile_id
        return saved

    def _on_new_profile(self) -> None:
        self._persist_editor_to_store()
        new_prof = self._store.save_profile(
            EventProfile(
                profile_id="",
                name="Custom Event Profile",
                domain="custom",
                is_builtin=False,
                lang_a=self._current_profile.lang_a,
                lang_b=self._current_profile.lang_b,
                tone="neutral",
            )
        )
        self._reload_profile_list(select_id=new_prof.profile_id)
        self.name_edit.selectAll()
        self.name_edit.setFocus()

    def _on_duplicate_profile(self) -> None:
        saved = self._persist_editor_to_store()
        dup = self._store.duplicate_profile(saved.profile_id)
        self._reload_profile_list(select_id=dup.profile_id)

    def _on_delete_profile(self) -> None:
        if self._current_profile.is_builtin:
            return
        reply = QMessageBox.question(
            self,
            "Delete Profile?",
            f"Delete profile '{self._current_profile.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._store.delete_profile(self._current_profile.profile_id)
            self._reload_profile_list(select_id="general")

    def _on_reset_builtin(self) -> None:
        reset = self._store.reset_builtin_profile(self._current_profile.profile_id)
        if reset is not None:
            self._reload_profile_list(select_id=reset.profile_id)

    def _on_add_term(self) -> None:
        row = self.glossary_table.rowCount()
        self.glossary_table.insertRow(row)
        self.glossary_table.setItem(row, 0, QTableWidgetItem(""))
        self.glossary_table.setItem(row, 1, QTableWidgetItem(""))
        self.glossary_table.setItem(row, 2, QTableWidgetItem(""))
        self.glossary_table.setCurrentCell(row, 0)
        self.glossary_table.editItem(self.glossary_table.item(row, 0))

    def _on_remove_term(self) -> None:
        rows = sorted({idx.row() for idx in self.glossary_table.selectionModel().selectedRows()}, reverse=True)
        for r in rows:
            self.glossary_table.removeRow(r)

    def _on_import_csv(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Import Glossary CSV", str(Path.home()), "CSV Files (*.csv);;All Files (*)"
        )
        if not path_str:
            return
        try:
            imported = ProfileStore.import_glossary_csv(Path(path_str))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Import Failed", f"Could not import CSV:\n{exc}")
            return
        start = self.glossary_table.rowCount()
        self.glossary_table.setRowCount(start + len(imported))
        for offset, entry in enumerate(imported):
            r = start + offset
            self.glossary_table.setItem(r, 0, QTableWidgetItem(entry.term_a))
            self.glossary_table.setItem(r, 1, QTableWidgetItem(entry.term_b))
            self.glossary_table.setItem(r, 2, QTableWidgetItem(entry.notes))

    def _on_export_csv(self) -> None:
        prof = self._collect_editor_profile()
        default_name = f"{prof.profile_id}_glossary.csv"
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export Glossary CSV", str(Path.home() / default_name), "CSV Files (*.csv)"
        )
        if not path_str:
            return
        try:
            ProfileStore.export_glossary_csv(prof.glossary, Path(path_str))
        except OSError as exc:
            QMessageBox.warning(self, "Export Failed", f"Could not export CSV:\n{exc}")

    def _on_import_json(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self, "Import Profile JSON", str(Path.home()), "JSON Files (*.json)"
        )
        if not path_str:
            return
        try:
            self._persist_editor_to_store()
            imported = self._store.import_profile_json(Path(path_str))
            self._reload_profile_list(select_id=imported.profile_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Import Failed", f"Could not import profile:\n{exc}")

    def _on_export_json(self) -> None:
        prof = self._persist_editor_to_store()
        default_name = f"{prof.profile_id}_profile.json"
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export Profile JSON", str(Path.home() / default_name), "JSON Files (*.json)"
        )
        if not path_str:
            return
        try:
            ProfileStore.export_profile_json(prof, Path(path_str))
        except OSError as exc:
            QMessageBox.warning(self, "Export Failed", f"Could not export profile:\n{exc}")

    def _on_clear_event_fields(self) -> None:
        self.topic_edit.clear()
        self.refs_edit.clear()
        self.names_edit.clear()

    def _on_save_and_accept(self) -> None:
        self._persist_editor_to_store()
        self.accept()
