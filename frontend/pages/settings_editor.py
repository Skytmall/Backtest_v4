
"""Backtest_v4 graphical and JSON settings editor.

Version: 1.1.0
Desktop-only PySide6 widget.

Global mode edits the global configuration.
Environment mode edits only explicit overrides.
"""

from __future__ import annotations

import copy
import json
import math
import os
from pathlib import Path
from typing import Any, Callable, Mapping

from PySide6.QtCore import QIODeviceBase, QSaveFile, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from backend.settings.app_settings import AppSettings
from frontend.components.ui_common import compact, show_error, install_wheel_guard


__version__ = "1.1.0"


_MISSING = object()


def _get_path(data: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    value: Any = data
    for key in path:
        if not isinstance(value, dict) or key not in value:
            return _MISSING
        value = value[key]
    return value


def _put_path(
    data: dict[str, Any],
    path: tuple[str, ...],
    value: Any,
) -> None:
    current = data
    for key in path[:-1]:
        current = current.setdefault(key, {})
    current[path[-1]] = value


class SettingsEditor(QWidget):
    """Reusable editor for global configuration and environment overrides."""

    def __init__(
        self,
        settings: AppSettings,
        on_saved: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        install_wheel_guard()
        self.settings = settings
        self.on_saved = on_saved

        self._source = "global"
        self._loaded: dict[str, Any] = {}
        self._controls: list[
            tuple[tuple[str, ...], QWidget, type, QCheckBox | None]
        ] = []
        self._active_tab = 0

        root = QVBoxLayout(self)

        source_row = QHBoxLayout()
        source_row.addWidget(QLabel("編輯對象："))

        self.source_box = QComboBox()
        self.source_box.addItem("全局設定", "global")
        self.source_box.addItem("環境檔覆蓋設定", "environment")
        compact(self.source_box, 22)
        source_row.addWidget(self.source_box)
        source_row.addStretch(1)

        self.path_label = QLabel()
        self.path_label.setWordWrap(True)
        root.addLayout(source_row)
        root.addWidget(self.path_label)

        env_row = QHBoxLayout()
        for name, method in (
            ("選擇環境檔", self.select_environment),
            ("建立環境檔", self.create_environment),
            ("解除環境檔", self.clear_environment),
        ):
            button = QPushButton(name)
            button.clicked.connect(method)
            env_row.addWidget(button)
        root.addLayout(env_row)

        self.modes = QTabWidget()

        self.form_scroll = QScrollArea()
        self.form_scroll.setWidgetResizable(True)
        self.modes.addTab(self.form_scroll, "圖形化設定")

        self.json_editor = QPlainTextEdit()
        self.modes.addTab(self.json_editor, "JSON 編輯")

        root.addWidget(self.modes, stretch=4)

        actions = QHBoxLayout()
        for name, method in (
            ("儲存設定", self.save),
            ("重新載入", self.reload),
            ("匯入 JSON", self.import_json),
            ("匯出 JSON", self.export_json),
        ):
            button = QPushButton(name)
            button.clicked.connect(method)
            actions.addWidget(button)
        root.addLayout(actions)

        self.advanced_toggle = QCheckBox("顯示進階設定及原始資料")
        root.addWidget(self.advanced_toggle)
        self.preview_label = QLabel("磁碟上的目前生效設定（唯讀）")
        root.addWidget(self.preview_label)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(160)
        root.addWidget(self.preview)
        self.modes.setTabVisible(1, False)
        self.preview_label.hide()
        self.preview.hide()
        self.advanced_toggle.toggled.connect(self._toggle_advanced)

        self.source_box.currentIndexChanged.connect(
            self._source_changed
        )
        self.modes.currentChanged.connect(self._tab_changed)

        self._load_source()

    def _error(self, exc: Exception) -> None:
        show_error(self, "設定操作失敗", str(exc))

    def _toggle_advanced(self, enabled):
        if not enabled and self.modes.currentIndex() == 1:
            self.modes.setCurrentIndex(0)
            if self.modes.currentIndex() == 1:
                self.advanced_toggle.blockSignals(True)
                self.advanced_toggle.setChecked(True)
                self.advanced_toggle.blockSignals(False)
                return
        self.modes.setTabVisible(1, enabled)
        self.preview_label.setVisible(enabled)
        self.preview.setVisible(enabled)

    def _confirm_discard(self) -> bool:
        try:
            changed = self._read_draft() != self._loaded
        except Exception:
            changed = True

        if not changed:
            return True

        answer = QMessageBox.question(
            self,
            "尚未儲存",
            "目前有未儲存的設定，確定放棄修改？",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _global(self) -> dict[str, Any]:
        return self.settings.load_global()

    def _load_source(self) -> None:
        if self._source == "global":
            self._loaded = self.settings.load_global()
            path = self.settings.global_path
        else:
            self._loaded = self.settings.load_environment()
            name = self._global().get("environment_file", "")
            if not name:
                raise ValueError("尚未選擇環境檔。")
            path = self.settings.resolve_path(name)

        self.path_label.setText(f"目前編輯：{path}")
        self._display_draft(self._loaded)
        self._update_preview()

    def _update_preview(self) -> None:
        try:
            data = self.settings.effective()
            self.preview.setPlainText(
                json.dumps(data, ensure_ascii=False, indent=2)
            )
        except Exception as exc:
            self.preview.setPlainText(
                f"無法讀取生效設定：{type(exc).__name__}: {exc}"
            )

    def _display_draft(self, draft: dict[str, Any]) -> None:
        self.json_editor.setPlainText(
            json.dumps(draft, ensure_ascii=False, indent=2)
        )
        self._render_form(draft)

    def _render_form(self, draft: dict[str, Any]) -> None:
        self._controls.clear()

        old = self.form_scroll.takeWidget()
        if old is not None:
            old.deleteLater()

        container = QWidget()
        layout = QVBoxLayout(container)

        if self._source == "global":
            computing = draft.get("computing", {})
            if not isinstance(computing, dict):
                raise ValueError("computing 必須為物件。")
            group = QGroupBox("運算設定")
            form = QFormLayout(group)

            backend = QComboBox()
            for label, value in (
                ("Python", "python"),
                ("NumPy", "numpy"),
                ("Numba", "numba"),
            ):
                backend.addItem(label, value)

            backend.setCurrentIndex(
                backend.findData(computing["backend"])
            )

            mode = QComboBox()
            for label, value in (
                ("序列運算", "sequential"),
                ("多執行緒", "multithreading"),
                ("多進程運算", "multiprocessing"),
            ):
                mode.addItem(label, value)

            mode.setCurrentIndex(
                mode.findData(computing["execution_mode"])
            )

            workers = QSpinBox()
            workers.setRange(1, 2147483647)
            workers.setValue(computing["max_workers"])
            workers.setToolTip("Windows 多進程最多 61 個工作單元。")

            def update_workers():
                workers.setEnabled(
                    mode.currentData() != "sequential"
                )

            mode.currentIndexChanged.connect(update_workers)
            update_workers()

            batch_size = QSpinBox()
            batch_size.setRange(1, 2147483647)
            batch_size.setValue(computing["batch_size"])

            result_mode = QComboBox()
            result_mode.addItem("績效摘要", "summary")
            result_mode.addItem("完整結果", "full")
            result_mode.setCurrentIndex(
                result_mode.findData(computing["result_mode"])
            )

            compact(backend, 12)
            compact(mode, 16)
            compact(workers, 8)
            compact(batch_size, 8)
            compact(result_mode, 14)

            form.addRow("運算後端", backend)
            form.addRow("運算模式", mode)
            form.addRow("平行工作單元數", workers)
            form.addRow("每批任務數", batch_size)
            form.addRow("結果模式", result_mode)
            form.addRow(
                "CPU 邏輯核心數",
                QLabel(str(os.cpu_count() or "未知"))
            )
            layout.addWidget(group)

            self._controls.extend([
                (("computing", "backend"), backend, str, None),
                (("computing", "execution_mode"), mode, str, None),
                (("computing", "max_workers"), workers, int, None),
                (("computing", "batch_size"), batch_size, int, None),
                (("computing", "result_mode"), result_mode, str, None),
            ])

        if self._source == "environment":
            global_data = self.settings.load_global()
            layout.addWidget(QLabel(
                "勾選「覆蓋」才會寫入環境檔；"
                "未勾選的欄位繼承全局設定。"
            ))
        else:
            global_data = {}

        def build_group(
            base: Mapping[str, Any],
            overrides: Mapping[str, Any],
            prefix: tuple[str, ...],
            parent_layout: QVBoxLayout,
        ) -> None:
            keys = sorted(set(base) | set(overrides))
            form = QFormLayout()
            parent_layout.addLayout(form)

            for key in keys:
                path = prefix + (key,)

                if path[0] in ("backtest", "position_management", "benchmark"):
                    continue

                if path[0] == "computing":
                    continue

                if path == ("market", "default_instrument"):
                    continue

                # Legacy research keys remain in JSON for compatibility, but raw
                # market export does not expose or use formula/indicator settings.
                if path[0] == "indicator_research" and len(path) == 2 and key not in ("excel_language", "excel_decimal_places"):
                    continue

                inherited = base.get(key, _MISSING)
                current = overrides.get(key, _MISSING)

                chosen = (
                    current if current is not _MISSING else inherited
                )

                if isinstance(chosen, dict):
                    group = QGroupBox({"application":"應用程式", "history":"歷史資料", "storage":"儲存位置", "paths":"資料夾", "market":"市場資料", "interface":"介面", "indicator_research":"Excel 匯出設定", "position_management":"全域交易部位覆寫", "benchmark":"大盤基準"}.get(key, key))
                    group_layout = QVBoxLayout(group)
                    build_group(
                        inherited if isinstance(inherited, dict) else {},
                        current if isinstance(current, dict) else {},
                        path,
                        group_layout,
                    )
                    parent_layout.addWidget(group)
                    continue

                if chosen is _MISSING:
                    continue

                wrapper = QWidget()
                row = QHBoxLayout(wrapper)
                row.setContentsMargins(0, 0, 0, 0)

                override_box: QCheckBox | None = None
                if self._source == "environment":
                    override_box = QCheckBox("覆蓋")
                    override_box.setChecked(
                        current is not _MISSING
                    )
                    row.addWidget(override_box)

                if path == (
                    "application", "history", "start_rule"
                ):
                    combo = QComboBox()
                    combo.addItem(
                        "精確往前 N 個曆年",
                        "anniversary",
                    )
                    combo.addItem(
                        "N 年前的 1 月 1 日",
                        "year_start",
                    )
                    selected = combo.findData(chosen)
                    if selected < 0:
                        raise ValueError(
                            f"Unsupported date rule: {chosen}"
                        )
                    combo.setCurrentIndex(selected)
                    editor: QWidget = combo
                    kind = str

                elif path == (
                    "market", "missing_data_policy"
                ):
                    combo = QComboBox()

                    combo.addItem(
                        "嚴格模式（預設）",
                        "strict",
                    )
                    combo.addItem(
                        "跳過並註記",
                        "skip_annotated",
                    )
                    combo.addItem(
                        "先重新下載，再跳過並註記",
                        "retry_then_skip_annotated",
                    )
                    combo.addItem(
                        "逐一確認",
                        "ask_each_time",
                    )

                    combo.setToolTip(
                        "此設定適用於可驗證交易日的行情來源（含 SQLite / CSV）。\n"
                        "CSV 缺乏明確市場及日線頻率時標示未驗證。\n"
                        "嚴格模式：缺漏時停止。\n"
                        "跳過並註記：保留缺漏紀錄，"
                        "不得產生虛構成交。\n"
                        "重新下載：網路來源重試一次；本機固定資料版本不重下載。\n"
                        "逐一確認：由使用者決定處理方式。\n"
                        "若缺漏可能改變交易時序，"
                        "仍須阻止正式回測。"
                    )

                    selected = combo.findData(chosen)

                    if selected < 0:
                        raise ValueError(
                            "Unsupported missing data policy: "
                            f"{chosen}"
                        )

                    combo.setCurrentIndex(selected)

                    editor: QWidget = combo
                    kind = str

                elif path == ("indicator_research", "excel_language"):
                    editor = QComboBox()
                    for label, value in (("繁體中文", "zh"), ("英文", "en"), ("中英並列", "both")):
                        editor.addItem(label, value)
                    index = editor.findData(chosen)
                    if index < 0:
                        raise ValueError("不支援的 Excel 輸出語言")
                    editor.setCurrentIndex(index)
                    kind = str
                elif path == ("indicator_research", "excel_decimal_places"):
                    if type(chosen) is not int or not 0 <= chosen <= 15:
                        raise ValueError("Excel 小數位數須為 0 至 15 的整數")
                    editor = QSpinBox()
                    editor.setRange(0, 15)
                    editor.setValue(chosen)
                    editor.setToolTip("僅調整顯示格式，不變更數值精度。")
                    kind = int
                elif path in (("interface", "theme"), ("interface", "language"), ("market", "default_interval")):
                    choices = {("interface", "theme"): [("跟隨系統", "system"), ("淺色", "light"), ("深色", "dark")],
                               ("interface", "language"): [("繁體中文", "zh-TW")],
                               ("market", "default_interval"): [("日線", "1d")]}[path]
                    editor = QComboBox()
                    for title, value in choices:
                        editor.addItem(title, value)
                    if editor.findData(chosen) < 0:
                        editor.addItem(str(chosen), chosen)
                    editor.setCurrentIndex(editor.findData(chosen))
                    kind = str
                elif isinstance(chosen, bool):
                    editor = QCheckBox()
                    editor.setChecked(chosen)
                    kind = bool
                else:
                    line = QLineEdit()
                    kind = type(chosen)

                    if isinstance(chosen, str):
                        line.setText(chosen)
                    else:
                        line.setText(json.dumps(
                            chosen, ensure_ascii=False
                        ))

                    editor = line

                    if (
                        key.endswith((
                            "_path", "_file",
                            "_directory", "_root"
                        ))
                        or key == "root"
                        or path[:2] == ("storage", "paths")
                    ):
                        browse = QPushButton("瀏覽")
                        browse.clicked.connect(
                            lambda _checked=False, field=line:
                            self._browse_path(field)
                        )
                        row.addWidget(browse)

                is_path = (key.endswith(("_path", "_file", "_directory", "_root"))
                           or key == "root" or path[:2] == ("storage", "paths"))
                if not is_path:
                    compact(editor, 26 if isinstance(editor, QComboBox) else 12)
                    row.addWidget(editor)
                    row.addStretch(1)
                else:
                    row.addWidget(editor, stretch=1)

                if override_box is not None:
                    editor.setEnabled(override_box.isChecked())
                    override_box.toggled.connect(
                        editor.setEnabled
                    )

                display_name = (
                    "資料缺漏時預設處理"
                    if path == (
                        "market", "missing_data_policy"
                    )
                    else {"environment_file":"環境檔", "default_years":"預設年數",
                          "start_rule":"起始日期規則", "root":"存檔資料夾", "imports":"匯入",
                          "exports":"匯出", "backtests":"回測結果", "reports":"報告",
                          "logs":"紀錄", "environments":"環境檔", "default_interval":"預設週期", "cache_enabled":"啟用行情快取", "cache_file":"行情快取資料庫", "cache_max_age_hours":"快取有效時數（0＝不自動更新）",
                          "theme":"主題", "language":"語言",
                          "enabled":"啟用", "symbol":"基準代碼", "market":"基準市場", "calendar_exchange":"交易所日曆代碼", "buy_pct":"單次買進：可用現金百分比", "sell_pct":"單次賣出：持股百分比", "excel_language":"Excel 輸出語言", "excel_decimal_places":"小數點顯示位數"}.get(key, key)
                )

                form.addRow(display_name, wrapper)
                self._controls.append(
                    (path, editor, kind, override_box)
                )

        build_group(
            global_data,
            draft,
            (),
            layout,
        )

        layout.addStretch()
        self.form_scroll.setWidget(container)

    def _browse_path(self, field: QLineEdit) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "選擇本機資料夾",
            field.text() or str(self.settings.project_root),
        )
        if chosen:
            field.setText(chosen)

    @staticmethod
    def _field_value(editor: QWidget, kind: type) -> Any:
        if isinstance(editor, QComboBox):
            return editor.currentData()

        if isinstance(editor, QSpinBox):
            return editor.value()

        if kind is bool:
            return isinstance(editor, QCheckBox) and editor.isChecked()

        if not isinstance(editor, QLineEdit):
            raise TypeError("Unsupported editor widget.")

        value = editor.text()

        if kind is str:
            return value
        if kind is int:
            return int(value)
        if kind is float:
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("浮點數必須為有限值。")
            return number

        return json.loads(value)

    def _read_draft(self) -> dict[str, Any]:
        if self._active_tab == 1:
            result = json.loads(
                self.json_editor.toPlainText()
            )
            if not isinstance(result, dict):
                raise ValueError(
                    "JSON 根節點必須是物件。"
                )
            return result

        # 保留未在圖形表單顯示的既有設定，
        # 避免覆蓋儲存時意外刪除舊欄位。
        result = copy.deepcopy(self._loaded)

        def delete_path(
            current: dict[str, Any],
            path: tuple[str, ...],
        ) -> None:
            key = path[0]

            if key not in current:
                return

            if len(path) == 1:
                current.pop(key, None)
                return

            child = current[key]
            if not isinstance(child, dict):
                return

            delete_path(child, path[1:])

            if not child:
                current.pop(key, None)

        for path, editor, kind, override in self._controls:
            if (
                override is not None
                and not override.isChecked()
            ):
                delete_path(result, path)
                continue

            value = self._field_value(editor, kind)
            _put_path(result, path, value)

        return result

    def _tab_changed(self, index: int) -> None:
        previous = self._active_tab
        try:
            if previous == 0:
                draft = self._read_draft()
                self.json_editor.setPlainText(
                    json.dumps(draft, ensure_ascii=False, indent=2)
                )
            else:
                draft = json.loads(self.json_editor.toPlainText())
                if not isinstance(draft, dict):
                    raise ValueError("JSON 根節點必須是物件。")
                self._render_form(draft)
        except Exception as exc:
            self.modes.blockSignals(True)
            self.modes.setCurrentIndex(previous)
            self.modes.blockSignals(False)
            self._error(exc)
            return

        self._active_tab = index

    def _source_changed(self, index: int) -> None:
        selected = self.source_box.itemData(index)
        if selected == self._source:
            return

        if not self._confirm_discard():
            self._reset_source_box()
            return

        previous = self._source
        self._source = selected
        try:
            self._load_source()
        except Exception as exc:
            self._source = previous
            self._reset_source_box()
            self._error(exc)

    def _reset_source_box(self) -> None:
        self.source_box.blockSignals(True)
        self.source_box.setCurrentIndex(
            0 if self._source == "global" else 1
        )
        self.source_box.blockSignals(False)

    def _notify_saved(self) -> None:
        if self.on_saved is not None:
            self.on_saved()

    def save(self) -> None:
        try:
            draft = self._read_draft()

            if self._source == "global":
                self.settings.replace_global(draft)
            else:
                self.settings.save_environment(draft)

            self._load_source()
            self._notify_saved()
            QMessageBox.information(
                self, "儲存成功", "設定已儲存。"
            )
        except Exception as exc:
            self._error(exc)

    def reload(self) -> None:
        if not self._confirm_discard():
            return
        try:
            self._load_source()
        except Exception as exc:
            self._error(exc)

    def select_environment(self) -> None:
        if not self._confirm_discard():
            return

        filename, _ = QFileDialog.getOpenFileName(
            self,
            "選擇環境檔",
            str(self.settings.project_root),
            "JSON Files (*.json)",
        )
        if not filename:
            return

        try:
            self.settings.select_environment(filename)
            self._source = "environment"
            self._reset_source_box()
            self._load_source()
            self._notify_saved()
        except Exception as exc:
            self._error(exc)

    def create_environment(self) -> None:
        if not self._confirm_discard():
            return

        try:
            folder = self.settings.output_directory("environments")
        except Exception as exc:
            self._error(exc)
            return

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "建立環境檔",
            str(folder / "environment.json"),
            "JSON Files (*.json)",
        )
        if not filename:
            return

        try:
            path = Path(filename).resolve()
            if path.suffix.lower() != ".json":
                path = path.with_suffix(".json")

            with path.open("x", encoding="utf-8") as stream:
                stream.write("{}\n")

            self.settings.select_environment(path)
            self._source = "environment"
            self._reset_source_box()
            self._load_source()
            self._notify_saved()
        except Exception as exc:
            self._error(exc)

    def clear_environment(self) -> None:
        if not self._confirm_discard():
            return

        try:
            self.settings.select_environment(None)
            self._source = "global"
            self._reset_source_box()
            self._load_source()
            self._notify_saved()
        except Exception as exc:
            self._error(exc)

    def import_json(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "匯入 JSON 設定",
            str(self.settings.project_root),
            "JSON Files (*.json)",
        )
        if not filename:
            return

        try:
            data = json.loads(
                Path(filename).read_text(encoding="utf-8")
            )
            if not isinstance(data, dict):
                raise ValueError("JSON 根節點必須是物件。")

            if not self._confirm_discard():
                return

            self._display_draft(data)
        except Exception as exc:
            self._error(exc)

    def export_json(self) -> None:
        try:
            draft = self._read_draft()
            folder = self.settings.output_directory("exports")
        except Exception as exc:
            self._error(exc)
            return

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "匯出目前編輯的設定",
            str(folder / "settings.json"),
            "JSON Files (*.json)",
        )
        if not filename:
            return

        try:
            path = Path(filename).resolve()
            if path.suffix.lower() != ".json":
                path = path.with_suffix(".json")

            file = QSaveFile(str(path))
            if not file.open(QIODeviceBase.OpenModeFlag.WriteOnly):
                raise OSError(file.errorString())

            payload = (
                json.dumps(draft, ensure_ascii=False, indent=2)
                + "\n"
            ).encode("utf-8")

            if file.write(payload) != len(payload):
                file.cancelWriting()
                raise OSError(file.errorString())

            if not file.commit():
                raise OSError(file.errorString())

            QMessageBox.information(
                self, "匯出完成", str(path)
            )
        except Exception as exc:
            self._error(exc)
