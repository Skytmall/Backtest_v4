from __future__ import annotations

from PySide6.QtCore import QDate, QThread, Signal, QUrl, QTimer
from pathlib import Path
import json
import re
from time import perf_counter
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QFormLayout, QPlainTextEdit,
    QLineEdit, QDateEdit, QComboBox, QCheckBox, QLabel, QPushButton, QProgressBar, QFileDialog, QMessageBox, QHBoxLayout, QInputDialog)
from frontend.components.ui_common import show_error
from frontend.pages.backtest_page import MarketMissingConfirmation
from backend.research.indicator_research import (parse_symbols, run_indicator_research,
    validate_formula_specs, load_formula_environment, save_formula_environment)
from backend.market.date_range_rules import resolve_start_date
from backend.settings.app_settings import validate_research_excel_options


class IndicatorResearchWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)
    phase = Signal(str)

    def __init__(self, args, parent, *, policy_source="explicit", confirm_missing=None, formula_specs=None, update_target=None, update_sheets=(), values_only=False, convert_source=None):
        super().__init__(parent)
        self.args = args
        self.policy_source = policy_source
        self.confirm_missing = confirm_missing
        self.formula_specs = formula_specs
        self.update_target = update_target
        self.update_sheets = update_sheets
        self.values_only = values_only
        self.convert_source = convert_source

    def run(self):
        try:
            if self.convert_source is not None:
                from backend.research.xlsx_values import convert_xlsx_values
                source = Path(self.convert_source)
                from time import perf_counter
                started = perf_counter()
                target = convert_xlsx_values(source, source.with_name(source.stem+'_values.xlsx'), phase=self.phase.emit)
                self.succeeded.emit({'converted_xlsx':str(target), 'directory':str(target.parent), 'elapsed_seconds':perf_counter()-started})
                return
            self.succeeded.emit(run_indicator_research(*self.args,
                progress=self.progress.emit, phase=self.phase.emit,
                policy_source=self.policy_source, confirm_missing=self.confirm_missing, formula_specs=self.formula_specs, update_target=self.update_target, update_sheets=self.update_sheets, values_only=self.values_only))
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
        effective = settings.effective()
        cfg = effective['indicator_research']
        layout = QVBoxLayout(self)
        title = QLabel('通用公式研究')
        title.setStyleSheet('font-size: 22px; font-weight: bold;')
        layout.addWidget(title)
        layout.addWidget(QLabel('每日行情與自訂 Excel 公式；純數值模式由 Excel 完整重算後轉換，不執行買賣。'))
        form = QFormLayout()
        self.symbols = QPlainTextEdit(effective['market']['default_instrument'])
        self.symbols.setMaximumHeight(100)
        form.addRow('股票（逗號或換行）', self.symbols)
        self.start, self.end = QDateEdit(), QDateEdit()
        for field in (self.start,self.end):
            field.setCalendarPopup(True)
            field.setDisplayFormat('yyyy-MM-dd')
        end = QDate.currentDate().addDays(-1)
        history = effective['application']['history']
        start = resolve_start_date(end.toPython(), history['default_years'],history['start_rule'])
        self.start.setDate(QDate(start.year,start.month,start.day))
        self.end.setDate(end)
        form.addRow('開始日期', self.start)
        form.addRow('結束日期', self.end)
        self.formulas = QPlainTextEdit()
        self.formulas.setMinimumHeight(140)
        self._set_formulas([])
        help_label = QLabel('每行：欄名\t公式（Tab 分隔）。以第 10001 列為當日；C 收盤、D 開盤、E 最高、F 最低、G 成交量。例：MA_5\t=AVERAGE(C9997:C10001)。可刪除所有公式只匯出行情。')
        help_label.setWordWrap(True)
        form.addRow('公式說明', help_label)
        form.addRow('自訂公式', self.formulas)
        env_buttons = QHBoxLayout()
        self.import_formula_env = QPushButton('匯入公式環境')
        self.export_formula_env = QPushButton('匯出公式環境')
        self.import_formula_env.clicked.connect(self._import_formula_environment)
        self.export_formula_env.clicked.connect(self._export_formula_environment)
        env_buttons.addWidget(self.import_formula_env)
        env_buttons.addWidget(self.export_formula_env)
        form.addRow('研究環境', env_buttons)
        self.basis = QComboBox()
        self.basis.addItem('還原 OHLC（依 Adj Close 比例）','adjusted')
        self.basis.addItem('未還原 OHLC','raw')
        self.basis.setCurrentIndex(self.basis.findData(cfg['price_basis']))
        form.addRow('價格基礎',self.basis)
        form.addRow('資料來源',QLabel('yfinance / TWSE 日線'))
        form.addRow('運算設定',QLabel('使用目前全域後端、Workers、執行模式與 batch_size'))
        self.output_mode = QComboBox()
        self.output_mode.addItem("建立新 XLSX（保留公式）", "new")
        self.output_mode.addItem("建立新 XLSX（純數值）", "values")
        self.output_mode.addItem("轉換既有 XLSX（純數值）", "convert")
        self.output_mode.addItem("更新既有 XLSX（指定股票工作表）", "update")
        form.addRow("輸出模式", self.output_mode)
        layout.addLayout(form)
        self.run_button = QPushButton('生成公式研究 XLSX')
        self.run_button.clicked.connect(self._execute)
        layout.addWidget(self.run_button)
        self.open_button = QPushButton('開啟輸出資料夾')
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self._open)
        layout.addWidget(self.open_button)
        self.status = QLabel('尚未執行')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        layout.addWidget(self.progress)
        self.elapsed_label = QLabel("執行時間：—")
        layout.addWidget(self.elapsed_label)
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._update_elapsed)
        self._started_at = None
        layout.addStretch()

    def _set_formulas(self, specs):
        self.formulas.setPlainText('\n'.join(name+'\t'+formula for name, formula in specs))

    def _read_formulas(self):
        specs = []
        for line in self.formulas.toPlainText().splitlines():
            if not line.strip():
                continue
            if '\t' not in line:
                raise ValueError('每一行需以 Tab 分隔欄名與公式。')
            specs.append(tuple(line.split('\t',1)))
        return [(n,f) for n,f,_,_ in validate_formula_specs(specs)]

    def _import_formula_environment(self):
        if self._worker is not None:
            return
        try:
            directory = self.settings.output_directory('environments')
            filename, _ = QFileDialog.getOpenFileName(self,'匯入公式環境',str(directory),'Excel (*.xlsx)')
            if not filename:
                return
            config, specs = load_formula_environment(filename)
            self.symbols.setPlainText(config['symbols'])
            self.start.setDate(QDate.fromString(config['start'],'yyyy-MM-dd'))
            self.end.setDate(QDate.fromString(config['end'],'yyyy-MM-dd'))
            self.basis.setCurrentIndex(self.basis.findData(config['basis']))
            self._set_formulas(specs)
            if 'output_mode' in config:
                self.output_mode.setCurrentIndex(self.output_mode.findData(config['output_mode']))
            self.status.setText('已匯入公式環境，可編輯後執行。')
        except Exception as exc:
            show_error(self,'匯入失敗',str(exc))

    def _export_formula_environment(self):
        if self._worker is not None:
            return
        try:
            specs = self._read_formulas()
            directory = self.settings.output_directory('environments')
            filename, _ = QFileDialog.getSaveFileName(self,'匯出公式環境',str(directory/'formula_environment.xlsx'),'Excel (*.xlsx)')
            if not filename:
                return
            path = Path(filename).with_suffix('.xlsx')
            if path.exists() and QMessageBox.question(self,'確認覆寫',str(path)) != QMessageBox.StandardButton.Yes:
                return
            save_formula_environment(path, {'symbols':self.symbols.toPlainText(),
                'start':self.start.date().toString('yyyy-MM-dd'), 'end':self.end.date().toString('yyyy-MM-dd'),
                'basis':self.basis.currentData(), 'output_mode':self.output_mode.currentData(),
                'data_source':'yfinance / TWSE 日線',
                'computing_snapshot':json.dumps(self.settings.load_global()['computing'],ensure_ascii=False,sort_keys=True)}, specs,
                excel_options=validate_research_excel_options(self.settings.effective()['indicator_research']))
            self.status.setText(f'已匯出：{path}')
        except Exception as exc:
            show_error(self,'匯出失敗',str(exc))

    def _execute(self):
        if self._worker is not None:
            return
        try:
            window = self.window()
            for name in ('backtest_page','stock_research_page','task_queue_page'):
                widget = getattr(window,name,None)
                if widget is not None and (getattr(widget,'_worker',None) is not None or getattr(widget,'active',False)):
                    raise RuntimeError('已有其他回測或研究執行中')
            if self.output_mode.currentData() == 'convert':
                filename, _ = QFileDialog.getOpenFileName(self, '選擇 XLSX（請先關閉 Excel）', str(self.settings.output_directory('exports')), 'Excel (*.xlsx)')
                if filename and QMessageBox.question(self, '確認純數值轉換',
                        '將在暫存副本中以 Excel 強制完整重算，確認完成並儲存後轉為純數值。原檔不覆寫。') == QMessageBox.StandardButton.Yes:
                    self._start_worker(IndicatorResearchWorker((), self, convert_source=filename))
                return
            effective = self.settings.effective()
            effective['computing'] = self.settings.load_global()['computing']
            args = (parse_symbols(self.symbols.toPlainText()),self.start.date().toPython(),
                self.end.date().toPython(),(),(),
                self.basis.currentData(),True,effective,
                self.settings.output_directory('exports',effective))
            if args[1] > args[2]:
                raise ValueError('開始日期不得晚於結束日期')
            _, policy_source = self.settings.market_policy_context(effective)
            update_target, update_sheets = None, ()
            if self.output_mode.currentData() == 'update':
                from backend.research.xlsx_safe_update import inspect_sheets
                filename, _ = QFileDialog.getOpenFileName(self, '選擇既有研究 XLSX（請先關閉 Excel）', str(args[-1]), 'Excel (*.xlsx)')
                if not filename:
                    return
                names = inspect_sheets(filename)
                text, ok = QInputDialog.getText(self, '指定工作表', '輸入欲更新的完整工作表名稱，以逗號分隔：\n' + '\n'.join(names))
                if not ok:
                    return
                update_sheets = tuple(x.strip() for x in text.split(',') if x.strip())
                if not update_sheets or len(set(update_sheets)) != len(update_sheets) or not set(update_sheets) <= set(names):
                    raise ValueError('工作表白名單無效')
                if QMessageBox.question(self, '確認更新', filename + '\n僅更新：' + ', '.join(update_sheets)) != QMessageBox.StandardButton.Yes:
                    return
                update_target = filename
            confirmation = MarketMissingConfirmation(self)
            worker = IndicatorResearchWorker(args,self, policy_source=policy_source,
                confirm_missing=confirmation.confirm, formula_specs=self._read_formulas(), update_target=update_target, update_sheets=update_sheets, values_only=self.output_mode.currentData()=="values")
            worker.finished.connect(confirmation.deleteLater)
            self._start_worker(worker)
        except Exception as exc:
            self._finished()
            show_error(self,'研究資料匯出失敗',str(exc))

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
        for widget in (self.run_button,self.symbols,self.start,self.end,self.formulas,self.basis,self.import_formula_env,self.export_formula_env,self.output_mode):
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
        match = re.match(r"Excel 轉數值：(\d+)/(\d+) 張工作表", text)
        if match:
            current, total = map(int, match.groups())
            self.progress.setRange(0, total)
            self.progress.setValue(current)
        elif text.startswith(("Excel 正在開啟", "Excel 強制完整重算", "Excel 儲存")):
            self.progress.setRange(0, 0)

    def _progress(self,done,total):
        self.progress.setRange(0,max(total,1))
        self.progress.setValue(done)

    def _completed(self,result):
        self.directory = result['directory']
        self.open_button.setEnabled(True)
        if result.get('converted_xlsx'):
            self.progress.setRange(0, 1)
            self.progress.setValue(1)
            self.status.setText('轉換完成：'+result['converted_xlsx']+f"\n耗時：{result['elapsed_seconds']:.2f} 秒")
            return
        calculation = '公式已轉為數值' if result.get('formula_calculation') == 'values_only' else '共同有效列由 Excel 開啟後計算'
        if 'conversion_elapsed_seconds' in result:
            calculation += f"；Excel 重算及轉換耗時：{result['conversion_elapsed_seconds']:.2f} 秒"
        audits = [record.get('audit', {}) for record in result.get('audits', [])]
        conflicts = sum(a.get('calendar_conflict_count', 0) for a in audits)
        excluded = sum(a.get('excluded_row_count', 0) for a in audits)
        missing = sum(a.get('missing_count', 0) for a in audits)
        self.status.setText(f"成功股票：{result['successful_symbols']}；失敗：{result['failed_symbols']}；"
            f"有效行情列：{result['rows']}；工作表列：{result.get('worksheet_rows',result['rows'])}；{calculation}\n"
            f"排除行情列：{excluded}；日曆衝突：{conflicts}；缺漏交易日：{missing}（各股票合計）\n"
            f"完整異常證據：metadata.json\n{self.directory}"
            + (f"\n已更新：{result['updated_xlsx']}\n備份：{result['backup_xlsx']}" if result.get("updated_xlsx") else ""))

    def _failed(self,message):
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText('研究資料匯出失敗')
        show_error(self,'研究資料匯出失敗',message)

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
