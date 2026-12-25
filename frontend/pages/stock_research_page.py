
from __future__ import annotations

import json
import pandas as pd

from pathlib import Path

from PySide6.QtCore import QDate, QThread, Signal
from PySide6.QtCore import QIODeviceBase, QSaveFile
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QPlainTextEdit, QDateEdit, QPushButton,
    QComboBox, QProgressBar, QFileDialog, QMessageBox,
)

from frontend.components.ui_common import (
    TriStateTable, make_item, show_error, compact,
)
from frontend.pages.backtest_page import MarketMissingConfirmation
from backend.research.stock_research import (
    normalize_symbols, run_stock_research,
)


class StockResearchWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)
    phase = Signal(str)

    def __init__(self, symbols, start, end, computing, parent=None, *, policy_context=None, error_policy=None, confirm_missing=None, cache_settings=None):
        super().__init__(parent)
        self.symbols = symbols
        self.start_date = start
        self.end_date = end
        self.computing = computing
        self.policy_context = policy_context
        self.error_policy = error_policy
        self.confirm_missing = confirm_missing
        self.cache_settings = cache_settings

    def run(self):
        try:
            result = run_stock_research(
                self.symbols,
                self.start_date,
                self.end_date,
                self.computing,
                progress=self.progress.emit,
                phase=self.phase.emit,
                missing_data_policy=self.policy_context[0] if self.policy_context else None,
                policy_source=self.policy_context[1] if self.policy_context else "explicit",
                error_policy=self.error_policy, confirm_missing=self.confirm_missing, cache_settings=self.cache_settings,
            )

            self.succeeded.emit(result)

        except Exception:
            import traceback
            self.failed.emit(traceback.format_exc())


class StockResearchPage(QWidget):
    def __init__(self, settings, on_transfer, parent=None):
        super().__init__(parent)

        self.settings = settings
        self.on_transfer = on_transfer
        self._worker = None
        self.result = None

        root = QVBoxLayout(self)

        heading = QLabel("股票研究")
        heading.setStyleSheet("font-size: 22px; font-weight: bold;")
        root.addWidget(heading)

        form = QFormLayout()

        self.symbols = QPlainTextEdit()
        self.symbols.setPlaceholderText(
            "輸入多檔股票代號，以逗號或換行分隔"
        )
        self.symbols.setMaximumHeight(100)
        form.addRow("股票代號", self.symbols)

        self.start = QDateEdit()
        self.end = QDateEdit()

        for field in (self.start, self.end):
            field.setCalendarPopup(True)
            field.setDisplayFormat("yyyy-MM-dd")
            compact(field, 13)

        yesterday = QDate.currentDate().addDays(-1)
        self.end.setDate(yesterday)
        self.start.setDate(yesterday.addYears(-1))

        dates = QHBoxLayout()
        dates.addWidget(self.start)
        dates.addWidget(QLabel("至"))
        dates.addWidget(self.end)
        dates.addStretch()

        form.addRow("特徵計算期間", dates)
        form.addRow("資料來源", QLabel("yfinance：還原收盤價"))
        form.addRow("特徵", QLabel("日報酬率標準差、ER"))
        form.addRow("分類方式", QLabel("中位數交叉二分法"))
        form.addRow("運算後端", QLabel("Numba"))

        root.addLayout(form)

        controls = QHBoxLayout()

        self.run_button = QPushButton("執行股票分類")
        self.run_button.clicked.connect(self._execute)
        controls.addWidget(self.run_button)

        self.export_button = QPushButton("匯出 XLSX")
        self.export_button.clicked.connect(self._export)
        self.export_button.setEnabled(False)
        controls.addWidget(self.export_button)

        self.group = QComboBox()
        self.group.addItems([
            "全部有效股票",
            "大幅趨勢型",
            "大幅震盪型",
            "緩慢趨勢型",
            "狹幅震盪型",
        ])

        controls.addWidget(self.group)

        self.transfer_button = QPushButton("送至股票回測")
        self.transfer_button.clicked.connect(self._transfer)
        self.transfer_button.setEnabled(False)
        controls.addWidget(self.transfer_button)
        controls.addStretch()

        root.addLayout(controls)

        self.status = QLabel("尚未執行")
        self.status.setWordWrap(True)
        root.addWidget(self.status)

        self.progress = QProgressBar()
        root.addWidget(self.progress)

        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        self.table = TriStateTable()
        root.addWidget(self.table, 1)

    def _execute(self):
        if self._worker is not None:
            return

        try:
            symbols = normalize_symbols(self.symbols.toPlainText())
            start = self.start.date().toPython()
            end = self.end.date().toPython()

            if start > end:
                raise ValueError("研究期間不正確。")

            effective = self.settings.effective()
            computing = self.settings.load_global()["computing"]
            policy_context = self.settings.market_policy_context(effective)
            confirmation = MarketMissingConfirmation(self)

            self.result = None
            self.table.setRowCount(0)
            self.summary.clear()
            self.progress.setValue(0)

            worker = StockResearchWorker(
                symbols, start, end, computing, self,
                policy_context=policy_context,
                error_policy=effective["task_queue"]["error_policy"],
                confirm_missing=confirmation.confirm, cache_settings=effective,
            )
            worker.finished.connect(confirmation.deleteLater)

            self._worker = worker

            self.run_button.setEnabled(False)
            self.export_button.setEnabled(False)
            self.transfer_button.setEnabled(False)
            self.symbols.setEnabled(False)
            self.start.setEnabled(False)
            self.end.setEnabled(False)

            worker.succeeded.connect(self._completed)
            worker.failed.connect(self._failed)
            worker.finished.connect(self._finished)
            worker.phase.connect(self.status.setText)
            worker.progress.connect(self._progress)
            worker.start()

        except Exception as exc:
            show_error(self, "股票研究失敗", str(exc))

    def _progress(self, done, total):
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)

    def _completed(self, result):
        self.result = result
        records = result["records"]

        columns = [
            ("symbol", "股票代號"),
            ("volatility", "日波動率 (%)"),
            ("er", "ER"),
            ("observations", "行情筆數"),
            ("group", "股票分類"),
            ("actual_start", "實際開始"),
            ("actual_end", "實際截止"),
            ("status", "狀態"),
            ("error", "失敗原因"),
        ]

        self.table.clear()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([
            label for _, label in columns
        ])
        self.table.setRowCount(len(records))

        for i, row in enumerate(records):
            for j, (key, label) in enumerate(columns):
                value = row.get(key)
                text = "" if value is None else str(value)

                if key == "volatility" and value is not None:
                    text = f"{value * 100:.6f}"

                elif key == "er" and value is not None:
                    text = f"{value:.6f}"

                self.table.setItem(
                    i, j, make_item(value, text)
                )

        self.table.capture_order()
        self.table.resizeColumnsToContents()

        valid = result["valid_count"]
        failed = result["failed_count"]
        vol = result["volatility_cutoff"]
        er = result["er_cutoff"]

        message = f"有效股票：{valid}；失敗：{failed}"

        if vol is not None:
            message += (
                f"；波動率中位數：{vol * 100:.6f}%"
                f"；ER 中位數：{er:.6f}"
            )
        else:
            message += "；有效股票不足，未建立分類。"

        self.summary.setText(message)
        self.status.setText("股票研究完成")
        self.export_button.setEnabled(True)
        self.transfer_button.setEnabled(vol is not None)

    def _failed(self, message):
        self.status.setText("研究執行失敗")
        show_error(self, "股票研究失敗", message)

    def _finished(self):
        self.run_button.setEnabled(True)
        self.symbols.setEnabled(True)
        self.start.setEnabled(True)
        self.end.setEnabled(True)

        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None

    def _export(self):
        if self.result is None:
            return

        try:
            directory = self.settings.output_directory("exports")

            filename, _ = QFileDialog.getSaveFileName(
                self,
                "匯出股票分類",
                str(directory / "stock_research.xlsx"),
                "Excel Files (*.xlsx)",
            )

            if not filename:
                return

            path = Path(filename).with_suffix(".xlsx")

            if path.exists():
                answer = QMessageBox.question(
                    self, "確認覆寫", str(path)
                )

                if answer != QMessageBox.StandardButton.Yes:
                    return

            frame = pd.DataFrame(self.result["records"])

            for key in (
                "volatility_cutoff", "er_cutoff",
                "backend", "execution_mode",
            ):
                frame[key] = self.result[key]

            from backend.research.indicator_research import write_table_xlsx
            write_table_xlsx(frame, path)

            self.status.setText(f"已匯出：{path}")

        except Exception as exc:
            show_error(self, "匯出失敗", str(exc))

    def _transfer(self):
        if self.result is None:
            return

        group = self.group.currentText()

        symbols = [
            row["symbol"]
            for row in self.result["records"]
            if row.get("status") == "completed"
            and (
                group == "全部有效股票"
                or row.get("group") == group
            )
        ]

        if not symbols:
            show_error(self, "股票研究", "此分類沒有股票。")
            return

        try:
            self.on_transfer(symbols)

        except Exception as exc:
            show_error(self, "傳送失敗", str(exc))
