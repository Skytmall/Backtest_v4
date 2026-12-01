from __future__ import annotations

from PySide6.QtCore import QDate, QThread, Signal, QUrl, QTimer
from pathlib import Path
from time import perf_counter
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QFormLayout, QPlainTextEdit,
    QDateEdit, QComboBox, QCheckBox, QLabel, QPushButton, QProgressBar, QFileDialog, QGridLayout, QHBoxLayout)
from frontend.components.ui_common import show_error
from frontend.pages.backtest_page import MarketMissingConfirmation
from backend.research.indicator_research import parse_symbols
from backend.research.market_data_export import FIELDS, DEFAULT_FIELDS, run_market_data_export
from backend.market.date_range_rules import resolve_start_date


class IndicatorResearchWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)
    phase = Signal(str)

    def __init__(self, args, parent, *, policy_source="explicit", confirm_missing=None):
        super().__init__(parent)
        self.args = args
        self.policy_source = policy_source
        self.confirm_missing = confirm_missing

    def run(self):
        try:
            self.succeeded.emit(run_market_data_export(*self.args,
                progress=self.progress.emit, phase=self.phase.emit,
                policy_source=self.policy_source, confirm_missing=self.confirm_missing))
        except Exception:
            import traceback
            self.failed.emit(traceback.format_exc())


class IndicatorResearchPage(QWidget):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._worker = None
        self._locks = []
        self.directory = None
        self.output_root = None
        effective = settings.effective()
        layout = QVBoxLayout(self)
        title = QLabel('市場資料匯出')
        title.setStyleSheet('font-size: 22px; font-weight: bold;')
        layout.addWidget(title)
        info = QLabel('只匯出來源市場數據，不啟動 Excel、不產生公式。技術指標與衍生資料由外部 VBA 計算。')
        info.setWordWrap(True); layout.addWidget(info)
        form = QFormLayout()
        self.symbols = QPlainTextEdit(effective['market']['default_instrument'])
        self.symbols.setMaximumHeight(100)
        form.addRow('股票（逗號或換行）', self.symbols)
        self.start, self.end = QDateEdit(), QDateEdit()
        for field in (self.start, self.end):
            field.setCalendarPopup(True); field.setDisplayFormat('yyyy-MM-dd')
        end = QDate.currentDate().addDays(-1)
        history = effective['application']['history']
        start = resolve_start_date(end.toPython(), history['default_years'], history['start_rule'])
        self.start.setDate(QDate(start.year,start.month,start.day)); self.end.setDate(end)
        form.addRow('開始日期', self.start); form.addRow('結束日期', self.end)
        self.field_checks = {}
        field_grid = QGridLayout()
        for i, (name, label, _) in enumerate(FIELDS):
            check = QCheckBox(label); check.setChecked(name in DEFAULT_FIELDS)
            self.field_checks[name] = check; field_grid.addWidget(check, i//3, i%3)
        form.addRow('匯出欄位', field_grid)
        explanation = QLabel('日期與股票代碼固定輸出。成交金額、買賣量、成交筆數只在來源實際提供時填值，否則留白並記錄於 metadata.json。')
        explanation.setWordWrap(True); form.addRow('欄位說明', explanation)
        form.addRow('價格基礎', QLabel('來源未還原 OHLCV；可另外勾選來源還原收盤價，不推算還原 OHLC。'))
        form.addRow('資料來源', QLabel('yfinance / TWSE 日線'))
        form.addRow('缺漏及錯誤政策', QLabel('使用目前有效的全域／環境設定'))
        form.addRow('運算設定', QLabel('直接寫入市場數據；不執行策略或指標運算'))
        self.output_mode = QComboBox()
        self.output_mode.addItem('單一 XLSX（每檔股票獨立工作表）', 'combined')
        self.output_mode.addItem('每檔股票獨立 XLSX', 'per_symbol')
        form.addRow('檔案配置', self.output_mode)
        folder_row = QHBoxLayout()
        self.folder_label = QLabel('使用全域匯出資料夾'); self.folder_label.setWordWrap(True)
        self.folder_button = QPushButton('選擇資料夾'); self.folder_button.clicked.connect(self._choose_folder)
        folder_row.addWidget(self.folder_label, 1); folder_row.addWidget(self.folder_button)
        form.addRow('輸出位置', folder_row)
        layout.addLayout(form)
        self.run_button = QPushButton('匯出市場資料 XLSX'); self.run_button.clicked.connect(self._execute)
        layout.addWidget(self.run_button)
        self.open_button = QPushButton('開啟輸出資料夾'); self.open_button.setEnabled(False); self.open_button.clicked.connect(self._open)
        layout.addWidget(self.open_button)
        self.status = QLabel('尚未執行'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.progress = QProgressBar(); layout.addWidget(self.progress)
        self.elapsed_label = QLabel('執行時間：—'); layout.addWidget(self.elapsed_label)
        self._elapsed_timer = QTimer(self); self._elapsed_timer.setInterval(1000); self._elapsed_timer.timeout.connect(self._update_elapsed)
        self._started_at = None
        layout.addStretch()

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, '選擇輸出位置', str(self.output_root or self.settings.output_directory('exports')))
        if folder:
            self.output_root = Path(folder); self.folder_label.setText(folder)

    def _execute(self):
        if self._worker is not None:
            return
        try:
            window = self.window()
            for name in ('backtest_page','stock_research_page','task_queue_page'):
                widget = getattr(window,name,None)
                if widget is not None and (getattr(widget,'_worker',None) is not None or getattr(widget,'active',False)):
                    raise RuntimeError('已有其他回測或研究執行中')
            effective = self.settings.effective()
            fields = tuple(name for name, check in self.field_checks.items() if check.isChecked())
            if not fields: raise ValueError('至少勾選一項資料欄位')
            args = (parse_symbols(self.symbols.toPlainText()), self.start.date().toPython(), self.end.date().toPython(),
                    effective, self.output_root or self.settings.output_directory('exports',effective), fields, self.output_mode.currentData())
            if args[1] > args[2]: raise ValueError('開始日期不得晚於結束日期')
            _, policy_source = self.settings.market_policy_context(effective)
            confirmation = MarketMissingConfirmation(self)
            worker = IndicatorResearchWorker(args, self, policy_source=policy_source, confirm_missing=confirmation.confirm)
            worker.finished.connect(confirmation.deleteLater)
            self._start_worker(worker)
        except Exception as exc:
            self._finished()
            show_error(self,'市場資料匯出失敗',str(exc))

    def _start_worker(self,worker):
        window = self.window()
        worker.succeeded.connect(self._completed)
        worker.failed.connect(self._failed)
        worker.phase.connect(self._phase)
        worker.progress.connect(self._progress)
        worker.finished.connect(self._finished)
        self._worker = worker
        self.directory = None
        self.open_button.setEnabled(False)
        self.progress.setValue(0)
        for widget in (self.run_button,self.symbols,self.start,self.end,self.output_mode,self.folder_button,*self.field_checks.values()):
            self._locks.append((widget,widget.isEnabled()))
            widget.setEnabled(False)
        for name in ('backtest_page','stock_research_page','task_queue_page','settings_page'):
            widget = getattr(window,name,None)
            if widget is not None:
                self._locks.append((widget,widget.isEnabled()))
                widget.setEnabled(False)
        self._started_at = perf_counter()
        self._update_elapsed()
        self._elapsed_timer.start()
        worker.start()

    def _update_elapsed(self):
        if self._started_at is not None:
            self.elapsed_label.setText(f"執行時間：{perf_counter()-self._started_at:.1f} 秒")

    def _phase(self, text):
        self.status.setText(text)

    def _progress(self,done,total):
        self.progress.setRange(0,max(total,1))
        self.progress.setValue(done)

    def _completed(self,result):
        self.directory = result['directory']
        self.open_button.setEnabled(True)
        audits = [record.get('audit', {}) for record in result.get('audits', [])]
        conflicts = sum(a.get('calendar_conflict_count', 0) for a in audits)
        excluded = sum(a.get('excluded_row_count', 0) for a in audits)
        missing = sum(a.get('missing_count', 0) for a in audits)
        absent_fields = {}
        for record in result.get('audits', []):
            for field, info in record.get('field_availability', {}).items():
                if not info['available']:
                    absent_fields[field] = absent_fields.get(field, 0) + 1
        labels = {name: label for name, label, _ in FIELDS}
        absent = '；'.join(f'{labels[field]}：{count} 檔' for field, count in absent_fields.items())
        self.status.setText(f"成功股票：{result['successful_symbols']}；失敗：{result['failed_symbols']}；"
            f"有效行情列：{result['rows']}；工作表列：{result.get('worksheet_rows',result['rows'])}；純數值、無公式\n"
            f"排除行情列：{excluded}；日曆衝突：{conflicts}；缺漏交易日：{missing}（各股票合計）\n"
            f"缺少來源欄位保留空白：{absent or '無'}\n詳見 metadata.json\n{self.directory}"
           )

    def _failed(self,message):
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText('市場資料匯出失敗')
        show_error(self,'市場資料匯出失敗',message)

    def _finished(self):
        self._elapsed_timer.stop()
        self._update_elapsed()
        self._started_at = None
        for widget, enabled in self._locks:
            widget.setEnabled(enabled)
        self._locks.clear()
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None

    def _open(self):
        if self.directory and not QDesktopServices.openUrl(QUrl.fromLocalFile(self.directory)):
            show_error(self,'開啟失敗',self.directory)
