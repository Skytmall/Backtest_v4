
"""Backtest_v4 native desktop GUI.

Version: 1.2.0

PySide6 / Qt Widgets.
No browser, HTTP server, or web frontend.

Initial functional pages:
- Global and environment configuration
- Local workspace and file management
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QLayout,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from backend.settings.app_settings import AppSettings
from frontend.pages.settings_editor import SettingsEditor
from frontend.pages.market_data_page import MarketDataPage
from frontend.pages.backtest_page import BacktestPage
from frontend.pages.stock_research_page import StockResearchPage
from frontend.pages.indicator_research_page import IndicatorResearchPage
from frontend.pages.task_queue_page import TaskQueuePage
from frontend.pages.advanced_analysis_page import AdvancedAnalysisPage
from frontend.components.research_views import HistoricalResultsPage
from frontend.components.ui_common import install_wheel_guard, show_error


__version__ = "1.2.0"


class DesktopWindow(QMainWindow):
    """Main window for the formal Backtest_v4 application."""

    def __init__(self) -> None:
        super().__init__()

        install_wheel_guard()
        self.settings = AppSettings()

        self.setWindowTitle("Backtest_v4")
        self.resize(1050, 760)
        self.setMinimumSize(800, 550)

        central = QWidget(self)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(6)

        self.sidebar = QFrame(central)
        self.sidebar.setObjectName("researchSidebar")
        self.sidebar.setFixedWidth(190)

        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(5, 5, 5, 5)
        sidebar_layout.setSpacing(6)

        self.nav_toggle = QPushButton("收合選單")
        self.nav_toggle.clicked.connect(self._toggle_navigation)
        sidebar_layout.addWidget(self.nav_toggle)

        self.nav = QListWidget()
        self.nav.addItems([
            "總覽",
            "市場資料",
            "市場資料匯出",
            "股票研究",
            "股票回測",
            "結果分析",
            "進階分析",
            "檔案管理",
            "設定",
        ])
        sidebar_layout.addWidget(self.nav)

        main_layout.addWidget(self.sidebar)

        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        main_layout.addWidget(self.tabs, stretch=1)

        self.setCentralWidget(central)

        self._build_overview()
        self._build_settings()
        self._build_files()
        self._build_backtest()
        self._build_results_page()

        self.market_data_page = MarketDataPage(
            settings=self.settings,
            parent=self,
        )

        self.tabs.addTab(
            self.market_data_page,
            "市場資料",
        )

        self.indicator_research_page = IndicatorResearchPage(self.settings, parent=self)
        self.tabs.addTab(self.indicator_research_page, "市場資料匯出")

        self.stock_research_page = StockResearchPage(
            settings=self.settings,
            on_transfer=self._transfer_stock_group,
            parent=self,
        )

        self.stock_research_index = self.tabs.addTab(
            self.stock_research_page, "股票研究"
        )

        self.task_queue_page = TaskQueuePage(
            settings=self.settings,
            backtest_page=self.backtest_page,
            parent=self,
        )

        self.backtest_page.attach_task_queue(self.task_queue_page)

        self.advanced_analysis_page = AdvancedAnalysisPage(
            settings=self.settings,
            parent=self,
        )

        self.advanced_analysis_index = self.tabs.addTab(
            self.advanced_analysis_page, "進階分析"
        )

        self._navigation_pages = (
            0,  # 總覽
            5,  # 市場資料
            6,  # 市場資料匯出
            self.stock_research_index,  # 股票研究
            3,  # 股票回測
            4,  # 結果分析
            self.advanced_analysis_index,
            2,  # 檔案管理
            1,  # 設定
        )

        self.nav.currentRowChanged.connect(self._navigate)
        self.nav.setCurrentRow(0)

        self.statusBar().showMessage("Backtest_v4 GUI 已啟動")
        self.refresh()

    @staticmethod
    def _placeholder_page(
        title: str,
        description: str,
    ) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        heading = QLabel(title)
        heading.setStyleSheet(
            "font-size: 22px; font-weight: bold;"
        )
        layout.addWidget(heading)

        message = QLabel(description)
        message.setWordWrap(True)
        layout.addWidget(message)

        layout.addStretch()
        return page

    def _toggle_navigation(self) -> None:
        expanded = not self.nav.isHidden()

        if expanded:
            self.nav.hide()
            self.sidebar.setFixedWidth(48)
            self.nav_toggle.setText("☰")
            self.nav_toggle.setToolTip("展開導覽列")
        else:
            self.sidebar.setFixedWidth(190)
            self.nav.show()
            self.nav_toggle.setText("收合選單")
            self.nav_toggle.setToolTip("收合導覽列")

    def _navigate(self, index: int) -> None:
        if index < 0 or index >= len(self._navigation_pages):
            return

        self.tabs.setCurrentIndex(
            self._navigation_pages[index]
        )

        if self._navigation_pages[index] == 4:
            self.results_tabs.setCurrentIndex(0)

            self.statusBar().showMessage(
                "結果分析：顯示股票回測中的績效圖表",
                5000,
            )

    def _run(
        self,
        operation: Callable[[], None],
    ) -> None:
        """Report application errors without hiding them."""
        try:
            operation()
        except Exception as exc:
            show_error(self, "操作失敗", f"{type(exc).__name__}: {exc}")

    @staticmethod
    def _button(
        text: str,
        operation: Callable[[], None],
    ) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(operation)
        return button

    def _build_overview(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)

        title = QLabel("Backtest_v4")
        title.setStyleSheet(
            "font-size: 24px; font-weight: bold;"
        )
        layout.addWidget(title)

        layout.addWidget(QLabel(
            "股票回測與研究工具"
        ))

        self.overview_label = QLabel()
        self.overview_label.setWordWrap(True)
        self.overview_label.setTextInteractionFlags(
            self.overview_label.textInteractionFlags()
        )

        layout.addWidget(self.overview_label)
        layout.addStretch()

        self.tabs.addTab(page, "總覽")

    def _build_settings(self) -> None:
        self.settings_page = SettingsEditor(
            settings=self.settings,
            on_saved=self.refresh,
            parent=self,
        )
        self.tabs.addTab(self.settings_page, "設定")

    def _build_files(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)

        workspace_group = QGroupBox("本機存檔資料夾")
        workspace_layout = QVBoxLayout(workspace_group)

        self.workspace_label = QLabel()
        self.workspace_label.setWordWrap(True)
        self.workspace_label.setTextInteractionFlags(
            self.workspace_label.textInteractionFlags()
        )
        workspace_layout.addWidget(self.workspace_label)

        workspace_buttons = QHBoxLayout()

        workspace_buttons.addWidget(self._button(
            "選擇存檔資料夾",
            lambda: self._run(self._choose_workspace),
        ))
        workspace_buttons.addWidget(self._button(
            "建立資料夾結構",
            lambda: self._run(self._prepare_workspace),
        ))
        workspace_buttons.addWidget(self._button(
            "開啟存檔資料夾",
            lambda: self._run(self._open_workspace),
        ))

        workspace_layout.addLayout(workspace_buttons)
        layout.addWidget(workspace_group)

        file_group = QGroupBox("本機檔案輸入與輸出")
        file_layout = QVBoxLayout(file_group)

        file_layout.addWidget(QLabel(
            "匯入檔案會複製到匯入資料夾，"
            "不會刪除原始檔案。"
        ))

        file_buttons = QHBoxLayout()

        file_buttons.addWidget(self._button(
            "匯入本機檔案",
            lambda: self._run(self._import_file),
        ))
        file_buttons.addWidget(self._button(
            "匯出目前生效設定",
            lambda: self._run(self._export_settings),
        ))

        file_layout.addLayout(file_buttons)
        layout.addWidget(file_group)

        layout.addWidget(QLabel(
            "儲存目錄依用途分為匯入、匯出、回測結果、"
            "報告、紀錄及環境檔。"
        ))

        layout.addStretch()
        self.tabs.addTab(page, "檔案管理")

    def _build_backtest(self) -> None:
        self.backtest_page = BacktestPage(
            settings=self.settings,
            parent=self,
        )
        self.tabs.addTab(
            self.backtest_page,
            "股票回測",
        )

    def _build_results_page(self) -> None:
        """Move existing result widgets to a dedicated analysis page."""

        self.results_page = QWidget()
        layout = QVBoxLayout(self.results_page)

        self.results_tabs = self.backtest_page.results_tabs
        font = self.backtest_page.font()
        self.results_page.setFont(font)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        action_row = QHBoxLayout()
        export_values = QPushButton('批次匯出 XLSX 數值')
        def export_selected():
            if self.backtest_page._worker is not None or self.task_queue_page.active: return
            from frontend.components.result_export_dialog import ResultExportDialog
            ResultExportDialog(self.backtest_page,self).export()
        export_values.clicked.connect(export_selected)
        action_row.addWidget(export_values)
        restore_env=QPushButton("還原所選結果 ENV"); restore_env.clicked.connect(self.backtest_page.restore_result_environment); action_row.addWidget(restore_env)
        action_row.addStretch(1); layout.addLayout(action_row)
        layout.addWidget(self.backtest_page.selected_result_label)
        layout.addWidget(self.backtest_page.performance_panel)
        layout.addWidget(self.backtest_page.benchmark_panel)
        layout.addWidget(self.results_tabs, stretch=1)

        self.historical_results_page = HistoricalResultsPage(
            settings=self.settings,
            on_transfer=self._transfer_history_to_analysis,
            on_open_result=self.backtest_page.open_saved_result,
            on_loaded=self.backtest_page.load_saved_rows,
            parent=self,
        )

        self.results_tabs.addTab(
            self.historical_results_page,
            "歷史批次結果",
        )

        self.results_scroll = QScrollArea(self)
        self.results_scroll.setWidgetResizable(True)
        self.results_scroll.setWidget(self.results_page)
        self.tabs.addTab(self.results_scroll, "結果分析")

    def _open_imported_results(self, paths=None, append=False):
        from frontend.components.research_views import choose_files
        paths = paths or choose_files(self.settings, self)
        if paths and self.historical_results_page.load_paths(paths, append=append):
            self.nav.setCurrentRow(self._navigation_pages.index(4))
            self.results_tabs.setCurrentWidget(self.backtest_page.batch_result_page)

    def _transfer_history_to_analysis(self, frame):
        self.advanced_analysis_page.set_results(frame)

        self.nav.setCurrentRow(
            self._navigation_pages.index(
                self.advanced_analysis_index
            )
        )

        self.advanced_analysis_page.chart_tabs.setCurrentIndex(0)

    def _transfer_stock_group(self, symbols):
        from PySide6.QtWidgets import QListWidgetItem

        page = self.backtest_page

        if page._worker is not None:
            raise RuntimeError("回測執行中，不可替換股票。")

        symbols = list(dict.fromkeys(
            page._normalize_symbol(symbol)
            for symbol in symbols
        ))

        answer = QMessageBox.question(
            self,
            "確認替換股票清單",
            f"將以所選 {len(symbols)} 檔股票替換目前清單。"
            "回測日期及策略參數保持不變。",
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        page.data_source.setCurrentIndex(
            page.data_source.findData("yfinance")
        )

        old = page.stock_list.blockSignals(True)

        try:
            page.stock_list.clear()

            for symbol in symbols:
                item = QListWidgetItem(symbol)
                item.setFlags(
                    item.flags() | Qt.ItemFlag.ItemIsUserCheckable
                )
                item.setCheckState(Qt.CheckState.Checked)
                page.stock_list.addItem(item)

        finally:
            page.stock_list.blockSignals(old)

        page._refresh_task_count()
        self.nav.setCurrentRow(
            self._navigation_pages.index(3)
        )

    def closeEvent(self, event) -> None:
        if self.task_queue_page.active:
            QMessageBox.warning(
                self,
                "序列任務執行中",
                "請先停止後續任務，並等待目前 ENV 完成。",
            )
            event.ignore()
            return

        export_worker = self.indicator_research_page._worker
        if export_worker is not None and export_worker.isRunning():
            QMessageBox.warning(self, "研究資料匯出中", "請於匯出完成後關閉。")
            event.ignore()
            return

        research_worker = self.stock_research_page._worker

        if research_worker is not None and research_worker.isRunning():
            QMessageBox.warning(
                self, "股票研究執行中", "請於研究完成後關閉。"
            )
            event.ignore()
            return

        worker = self.backtest_page._worker

        if worker is not None and worker.isRunning():
            QMessageBox.warning(
                self,
                "回測執行中",
                "請在回測完成後關閉視窗。",
            )
            event.ignore()
            return

        super().closeEvent(event)

    def refresh(self) -> None:
        global_settings = self.settings.load_global()
        environment = global_settings.get(
            "environment_file", ""
        )

        try:
            effective = self.settings.effective()
            workspace = self.settings.workspace(
                effective,
                create=False,
            )
        except Exception as exc:
            self.workspace_label.setText(
                "無法解析存檔資料夾"
            )
            self.overview_label.setText(
                f"設定載入失敗：{type(exc).__name__}: {exc}"
            )
            raise

        self.workspace_label.setText(str(workspace))
        if hasattr(self, "backtest_page"):
            self.backtest_page._refresh_position_management_label()

        self.overview_label.setText(
            f"全局設定：{self.settings.global_path}\n"
            f"環境檔：{environment or '未使用'}\n"
            f"有效存檔路徑：{workspace}\n\n"
            "請在「設定」頁修改使用偏好。\n"
            "本機檔案操作位於「檔案管理」頁。"
        )

    def _choose_workspace(self) -> None:
        current = self.settings.workspace(
            create=False
        )

        directory = QFileDialog.getExistingDirectory(
            self,
            "選擇本機存檔資料夾",
            str(
                current if current.exists()
                else self.settings.project_root
            ),
        )

        if not directory:
            return

        self.settings.save_global({
            "storage": {"root": str(Path(directory).resolve())}
        })

        self.refresh()

        if (
            self.settings.workspace(create=False)
            != Path(directory).resolve()
        ):
            QMessageBox.information(
                self,
                "環境檔覆蓋",
                "全局存檔路徑已更新，但目前環境檔"
                "仍覆蓋 storage.root，"
                "因此實際生效路徑不同。",
            )

    def _prepare_workspace(self) -> None:
        paths = self.settings.prepare_workspace()

        self.statusBar().showMessage(
            f"已建立 {len(paths)} 個資料夾",
            5000,
        )

        QMessageBox.information(
            self,
            "建立完成",
            "\n".join(str(path) for path in paths.values()),
        )

    def _open_workspace(self) -> None:
        directory = self.settings.workspace()

        if not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(directory))
        ):
            raise RuntimeError(
                f"無法開啟資料夾：{directory}"
            )

    def _import_file(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "選擇要匯入的檔案",
            str(self.settings.project_root),
            "All Files (*)",
        )

        if not filename:
            return

        source = Path(filename).resolve()
        directory = self.settings.output_directory(
            "imports"
        )
        destination = directory / source.name

        if destination.exists():
            raise FileExistsError(
                f"目的檔案已存在，未覆寫：{destination}"
            )

        if not source.is_file():
            raise FileNotFoundError(source)

        # Exclusive destination creation prevents overwrite races.
        with source.open("rb") as reader:
            with destination.open("xb") as writer:
                try:
                    shutil.copyfileobj(reader, writer)
                except BaseException:
                    destination.unlink(missing_ok=True)
                    raise

        self.statusBar().showMessage(
            f"已匯入：{destination}",
            8000,
        )

    def _export_settings(self) -> None:
        directory = self.settings.output_directory(
            "exports"
        )

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "匯出目前生效設定",
            str(directory / "effective_settings.json"),
            "JSON Files (*.json)",
        )

        if not filename:
            return

        target = Path(filename).resolve()
        data = self.settings.effective()

        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")

        if target.exists():
            answer = QMessageBox.question(
                self,
                "確認覆寫",
                f"檔案已存在，確定覆寫？\n{target}",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        # Reuse the settings module's atomic JSON writer.
        # save_global() must not be used for exports:
        # it would modify the actual global configuration.
        import os
        import tempfile

        temporary: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=target.parent,
                prefix=".export-",
                suffix=".tmp",
                delete=False,
            ) as stream:
                temporary = Path(stream.name)
                json.dump(
                    data,
                    stream,
                    ensure_ascii=False,
                    indent=2,
                )
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())

            os.replace(temporary, target)

        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

        self.statusBar().showMessage(
            f"已匯出：{target}",
            8000,
        )


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("Backtest_v4")

    window = DesktopWindow()
    window.show()

    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
 
