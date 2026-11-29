"""Stored market data export page."""

from pathlib import Path

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QFormLayout,
    QLabel,
    QComboBox,
    QLineEdit,
    QPushButton,
    QFileDialog,
    QMessageBox,
)

from backend.storage.market_database import (
    DATA_DIRECTORY,
    DEFAULT_FILENAME,
    list_batches,
)

from backend.storage.market_excel_export import (
    export_market_excel,
)


class MarketDataPage(QWidget):

    def __init__(self, settings, parent=None):
        super().__init__(parent)

        self.settings = settings

        layout = QVBoxLayout(self)

        title = QLabel("市場資料")
        title.setStyleSheet(
            "font-size: 22px; font-weight: bold;"
        )
        layout.addWidget(title)

        layout.addWidget(QLabel(
            "將已儲存的原始行情匯出至 Excel，"
            "不執行交易策略或修改行情。"
        ))

        form = QFormLayout()

        self.database = QComboBox()
        self.batch = QComboBox()

        self.interval = QLineEdit()
        self.start_date = QLineEdit()
        self.end_date = QLineEdit()

        self.start_date.setPlaceholderText(
            "YYYY-MM-DD（留空不限）"
        )

        self.end_date.setPlaceholderText(
            "YYYY-MM-DD（留空不限）"
        )

        self.interval.setPlaceholderText(
            "留空代表全部頻率"
        )

        self.interval.setText(
            str(
                self.settings.effective()
                ["market"]["default_interval"]
            )
        )

        form.addRow("行情資料庫", self.database)
        form.addRow("股票及資料批次", self.batch)
        form.addRow("行情頻率", self.interval)
        form.addRow("開始日期", self.start_date)
        form.addRow("結束日期", self.end_date)

        layout.addLayout(form)

        refresh = QPushButton("重新整理資料庫")
        refresh.clicked.connect(self.refresh_databases)
        layout.addWidget(refresh)

        self.export_button = QPushButton(
            "匯出行情至 Excel"
        )
        self.export_button.clicked.connect(self.export)
        layout.addWidget(self.export_button)

        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        layout.addStretch()

        self.database.currentIndexChanged.connect(
            self.refresh_batches
        )

        self.refresh_databases()

    def refresh_databases(self):
        old = self.database.currentText()

        files = sorted(
            path.name
            for path in DATA_DIRECTORY.glob("*.db")
            if path.is_file()
        )

        self.database.blockSignals(True)

        try:
            self.database.clear()
            self.database.addItems(files)

            preferred = old or DEFAULT_FILENAME
            index = self.database.findText(preferred)

            if index >= 0:
                self.database.setCurrentIndex(index)

        finally:
            self.database.blockSignals(False)

        self.refresh_batches()

    def refresh_batches(self):
        self.batch.clear()
        self.export_button.setEnabled(False)

        filename = self.database.currentText()

        if not filename:
            self.status.setText("尚無本機行情資料庫。")
            return

        try:
            batches = list_batches(filename=filename)

            for row in batches.itertuples(index=False):
                label = (
                    f"{row.instrument_id} | "
                    f"{row.source} | "
                    f"{row.retrieved_at} | "
                    f"{row.validation_status} | "
                    f"{row.batch_id[:8]}"
                )

                self.batch.addItem(label, row.batch_id)

            self.export_button.setEnabled(
                self.batch.count() > 0
            )

            self.status.setText(
                f"可用資料批次：{self.batch.count()}"
            )

        except Exception as exc:
            self.status.setText(
                f"資料庫讀取失敗：{exc}"
            )

    def export(self):
        try:
            batch_id = self.batch.currentData()

            if not batch_id:
                raise ValueError("請先選擇資料批次。")

            directory = self.settings.output_directory(
                "exports"
            )

            default_path = directory / (
                f"market_{batch_id[:8]}.xlsx"
            )

            filename, _ = QFileDialog.getSaveFileName(
                self,
                "匯出原始行情",
                str(default_path),
                "Excel (*.xlsx)",
            )

            if not filename:
                return

            target = Path(filename)

            if target.suffix.lower() != ".xlsx":
                target = target.with_suffix(".xlsx")

            result = export_market_excel(
                destination=target,
                batch_id=batch_id,
                filename=self.database.currentText(),
                interval=self.interval.text().strip() or None,
                start_date=self.start_date.text().strip() or None,
                end_date=self.end_date.text().strip() or None,
            )

            message = (
                f"已匯出 {result['rows']} 筆行情\n"
                f"{result['path']}"
            )

            self.status.setText(message)

            QMessageBox.information(
                self, "匯出完成", message
            )

        except Exception as exc:
            QMessageBox.critical(
                self, "匯出失敗", str(exc)
            )