
"""Independent benchmark GUI."""

from __future__ import annotations

import os
import time
import threading
import traceback

from PySide6.QtCore import (
    QThread,
    Signal,
    QTimer,
)

from PySide6.QtWidgets import (
    QScrollArea,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QCheckBox,
    QSpinBox,
    QLineEdit,
    QFileDialog,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QMessageBox,
    QHeaderView,
)

from matplotlib.figure import Figure

from matplotlib.backends.backend_qtagg import (
    FigureCanvasQTAgg,
)

from frontend.components.ui_common import TriStateTable, compact, make_item, install_wheel_guard, show_error

from backend.backtest.backtest_environment import (
    load_environment,
)

from benchmarks.benchmark_workers import (
    run_benchmark_suite,
    summarize_records,
    export_report,
    psutil,
)


# ==========================================
# 背景測試執行緒
# ==========================================

class BenchmarkThread(QThread):

    status = Signal(str)
    progress = Signal(int, int, int, int)
    record = Signal(object)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, options, parent=None):

        super().__init__(parent)

        self.options = options
        self.stop_event = threading.Event()

    def request_stop(self):

        self.stop_event.set()

    def run(self):

        try:

            records = run_benchmark_suite(
                **self.options,
                stop_event=self.stop_event,
                status_callback=self.status.emit,
                progress_callback=self.progress.emit,
                record_callback=self.record.emit,
            )

            self.completed.emit(records)

        except Exception:

            self.failed.emit(
                traceback.format_exc()
            )


# ==========================================
# 主視窗
# ==========================================

class BenchmarkWindow(QMainWindow):

    RAW_COLUMNS = [
        ("round", "輪次"),
        ("repeat", "重複次數"),
        ("result_mode", "輸出模式"),
        ("mode", "模式"),
        ("workers", "平行工作單元"),
        ("seconds", "耗時（秒）"),
        ("success_count", "成功"),
        ("failed_count", "失敗"),
        ("consistent", "一致性"),
        ("cpu_percent", "CPU %"),
        ("peak_rss_mb", "峰值 RSS MB"),
        ("peak_processes", "進程數"),
        ("load_seconds", "行情載入（秒）"),
        ("preparation_seconds", "任務準備（秒）"),
        ("verification_seconds", "驗證（秒）"),
        ("error", "錯誤"),
        ("cross_mode_consistent", "跨模式一致性"),
        ("backend", "指定後端"),
        ("actual_backend", "實際後端"),
        ("cross_backend_consistent", "跨後端一致性"),
        ("signal_consistent", "訊號一致性"),
        ("signal_verification_seconds", "訊號驗證（秒）"),
        ("cross_backend_error", "跨後端差異"),
        ("cross_mode_error", "跨模式差異"),
    ]

    SUMMARY_COLUMNS = [
        ("result_mode", "輸出模式"),
        ("mode", "模式"),
        ("workers", "平行工作單元"),
        ("runs", "有效測試"),
        ("mean_seconds", "平均耗時"),
        ("median_seconds", "中位數"),
        ("std_seconds", "標準差"),
        ("min_seconds", "最快"),
        ("max_seconds", "最慢"),
        ("speedup", "加速倍率"),
        ("efficiency_percent", "平行效率 %"),
        ("mean_cpu_percent", "平均 CPU %"),
        ("peak_rss_mb", "峰值 RSS MB"),
        ("output_speedup", "輕量化倍率"),
        ("memory_reduction_mb", "RSS 減少 MB"),
        ("memory_reduction_pct", "RSS 減少 %"),
        ("backend", "運算後端"),
        ("backend_speedup", "後端加速倍率"),
        ("backend_memory_reduction_pct", "後端 RSS 減少 %"),
    ]

    def __init__(self):

        super().__init__()
        install_wheel_guard()

        self.setWindowTitle(
            "Backtest_v4 效能測試工具"
        )

        self.params = None
        self.records = []
        self.worker = None

        self.start_time = None
        self.overall_fraction = 0.0

        self._build_ui()

        self.timer = QTimer(self)
        self.timer.timeout.connect(
            self._update_timer
        )

    # ======================================
    # 建立介面
    # ======================================

    def _build_ui(self):

        scroll_area = QScrollArea(self)
        scroll_area.setWidgetResizable(True)

        self.setCentralWidget(scroll_area)

        root = QWidget()
        scroll_area.setWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # 環境檔

        self.environment_group = QGroupBox(
            "回測環境"
        )

        env_layout = QVBoxLayout(
            self.environment_group
        )

        file_row = QHBoxLayout()

        self.environment_path = QLineEdit()
        self.environment_path.setReadOnly(True)

        browse = QPushButton("匯入環境檔")
        browse.clicked.connect(
            self._import_environment
        )

        file_row.addWidget(self.environment_path)
        file_row.addWidget(browse)

        env_layout.addLayout(file_row)

        self.environment_info = QLabel(
            "尚未匯入環境檔"
        )

        self.environment_info.setWordWrap(True)

        env_layout.addWidget(
            self.environment_info
        )

        layout.addWidget(
            self.environment_group
        )

        # 測試設定

        self.settings_group = QGroupBox(
            "測試設定"
        )

        settings_layout = QFormLayout(
            self.settings_group
        )

        settings_layout.addRow(
            "CPU 邏輯核心",
            QLabel(str(os.cpu_count() or 1)),
        )

        self.worker_counts = QLineEdit(
            "8, 12, 16"
        )

        compact(self.worker_counts, 18)
        settings_layout.addRow(
            "平行工作單元數",
            self.worker_counts,
        )

        self.repeats = QSpinBox()
        self.repeats.setRange(1, 100)
        self.repeats.setValue(3)
        compact(self.repeats, 6)

        settings_layout.addRow(
            "重複測試次數",
            self.repeats,
        )

        self.test_full = QCheckBox(
            "完整輸出"
        )
        self.test_full.setChecked(True)

        self.test_summary = QCheckBox(
            "僅績效摘要"
        )
        self.test_summary.setChecked(False)

        settings_layout.addRow(QLabel("結果輸出模式"))
        settings_layout.addRow(self.test_full)
        settings_layout.addRow(self.test_summary)

        self.test_full.toggled.connect(
            self._update_test_count
        )

        self.test_summary.toggled.connect(
            self._update_test_count
        )

        self.test_python = QCheckBox(
            "Python — 參考運算後端"
        )

        self.test_python.setChecked(True)

        self.test_numpy = QCheckBox(
            "NumPy — 數值化回測後端"
        )

        self.test_numpy.setChecked(False)

        self.test_signal_verification = QCheckBox(
            "獨立驗證原始策略與數值訊號"
        )

        self.test_signal_verification.setChecked(False)

        settings_layout.addRow(
            QLabel("運算後端")
        )

        settings_layout.addRow(
            self.test_python
        )

        settings_layout.addRow(
            self.test_numpy
        )

        settings_layout.addRow(
            self.test_signal_verification
        )

        self.test_python.toggled.connect(
            self._update_test_count
        )

        self.test_numpy.toggled.connect(
            self._update_test_count
        )

        self.test_workers = QCheckBox(
            "平行工作單元數效能比較"
        )

        self.test_workers.setChecked(True)

        self.test_sequential = QCheckBox(
            "包含序列運算"
        )

        self.test_consistency = QCheckBox(
            "回測結果與績效一致性驗證"
        )

        self.test_consistency.setChecked(True)

        self.test_resources = QCheckBox(
            "CPU 與記憶體監控"
        )

        self.test_resources.setChecked(
            psutil is not None
        )

        self.test_resources.setEnabled(
            psutil is not None
        )

        settings_layout.addRow(self.test_workers)
        settings_layout.addRow(self.test_sequential)
        settings_layout.addRow(self.test_consistency)
        settings_layout.addRow(self.test_resources)

        if psutil is None:

            settings_layout.addRow(
                QLabel("未安裝 psutil，資源監控已停用。")
            )

        self.test_count_label = QLabel()

        settings_layout.addRow(
            "預計測試",
            self.test_count_label,
        )

        self.worker_counts.textChanged.connect(
            self._update_test_count
        )

        self.repeats.valueChanged.connect(
            self._update_test_count
        )

        self.test_workers.toggled.connect(
            self._update_test_count
        )

        self.test_sequential.toggled.connect(
            self._update_test_count
        )

        layout.addWidget(self.settings_group)

        # 控制區域

        control_row = QHBoxLayout()

        self.start_button = QPushButton(
            "開始測試"
        )

        self.stop_button = QPushButton(
            "停止後續測試"
        )

        self.export_button = QPushButton(
            "匯出報告"
        )

        self.stop_button.setEnabled(False)
        self.export_button.setEnabled(False)

        self.start_button.clicked.connect(
            self._start_benchmark
        )

        self.stop_button.clicked.connect(
            self._stop_benchmark
        )

        self.export_button.clicked.connect(
            self._export
        )

        control_row.addWidget(self.start_button)
        control_row.addWidget(self.stop_button)
        control_row.addWidget(self.export_button)

        layout.addLayout(control_row)

        self.status_label = QLabel("準備就緒")

        layout.addWidget(self.status_label)

        self.round_progress = QProgressBar()
        self.overall_progress = QProgressBar()

        layout.addWidget(QLabel("當輪回測進度"))
        layout.addWidget(self.round_progress)

        layout.addWidget(QLabel("整體測試進度"))
        layout.addWidget(self.overall_progress)

        self.time_label = QLabel(
            "已執行：00:00 | 預估剩餘：--"
        )

        layout.addWidget(self.time_label)

        # 結果頁籤

        tabs = QTabWidget()
        tabs.setMinimumHeight(500)

        self.raw_table = self._create_table(
            self.RAW_COLUMNS
        )

        self.summary_table = self._create_table(
            self.SUMMARY_COLUMNS
        )

        tabs.addTab(
            self.raw_table,
            "原始測試紀錄",
        )

        tabs.addTab(
            self.summary_table,
            "統計摘要",
        )

        self.figure = Figure(
            figsize=(9, 6),
            tight_layout=True,
        )

        self.canvas = FigureCanvasQTAgg(
            self.figure
        )

        tabs.addTab(
            self.canvas,
            "效能圖表",
        )

        layout.addWidget(tabs, stretch=1)
        root.setMinimumWidth(850)
        layout.addStretch(0)

        self._update_test_count()

    # ======================================
    # 環境檔
    # ======================================

    def _import_environment(self):

        filename, _ = QFileDialog.getOpenFileName(
            self,
            "選擇回測環境檔",
            "",
            "JSON Files (*.json)",
        )

        if not filename:
            return

        try:

            params = load_environment(filename)

        except Exception as exc:

            QMessageBox.critical(
                self,
                "環境檔錯誤",
                str(exc),
            )

            return

        self.params = params
        self.environment_path.setText(filename)

        period = (
            f"{params['start_date']} ～ "
            f"{params['end_date']}"
            if params["filter_dates"]
            else "全部行情期間"
        )

        self.environment_info.setText(
            f"資料來源：{params['source_mode']}\n"
            f"股票代碼：{params['instrument']}\n"
            f"策略：{params['strategy_key']}\n"
            f"期間：{period}\n"
            f"參數組數：{len(params['parameter_sets'])}\n"
            f"初始資金：{params['initial_cash']}"
        )

        self._update_test_count()

    # ======================================
    # 測試設定
    # ======================================

    def _get_workers(self):

        if not self.test_workers.isChecked():
            return []

        values = [
            int(value.strip())
            for value in self.worker_counts.text().split(",")
            if value.strip()
        ]

        values = sorted(set(values))

        if not values:
            raise ValueError("請輸入 平行工作單元數。")

        if any(
            value < 1 or value > 61
            for value in values
        ):

            raise ValueError(
                "平行工作單元數必須介於 1～61。"
            )

        return values

    def _get_result_modes(self):

        modes = []

        if self.test_full.isChecked():
            modes.append("full")

        if self.test_summary.isChecked():
            modes.append("summary")

        return modes

    def _get_backends(self):

        backends = []

        if self.test_python.isChecked():

            backends.append("python")

        if self.test_numpy.isChecked():

            backends.append("numpy")

        return backends

    def _update_test_count(self, *_):

        try:

            workers = self._get_workers()

            configurations = (
                len(workers)
                + int(self.test_sequential.isChecked())
            )

            rounds = (
                configurations
                * self.repeats.value()
                * len(self._get_result_modes())
                * len(self._get_backends())
            )

            tasks = (
                len(self.params["parameter_sets"])
                if self.params else 0
            )

            self.test_count_label.setText(
                f"{rounds} 輪 / {rounds * tasks} 組回測"
            )

        except ValueError:

            self.test_count_label.setText(
                "平行工作單元數格式錯誤"
            )

    # ======================================
    # 執行測試
    # ======================================

    def _start_benchmark(self):

        if self.params is None:

            QMessageBox.warning(
                self,
                "缺少環境檔",
                "請先匯入回測環境檔。",
            )

            return

        try:

            workers = self._get_workers()

            result_modes = self._get_result_modes()

            backends = self._get_backends()

            if not backends:

                raise ValueError(
                    "請至少選擇一種運算後端。"
                )

            if not result_modes:
                raise ValueError(
                    "請至少選擇一種結果輸出模式。"
                )

            if (
                not workers
                and not self.test_sequential.isChecked()
            ):

                raise ValueError(
                    "請至少選擇一種運算配置。"
                )

        except ValueError as exc:

            QMessageBox.warning(
                self,
                "設定錯誤",
                str(exc),
            )

            return

        self.records.clear()

        self.raw_table.setRowCount(0)
        self.summary_table.setRowCount(0)
        self.raw_table.capture_order()
        self.summary_table.capture_order()

        self.figure.clear()
        self.canvas.draw_idle()

        self.round_progress.setValue(0)
        self.overall_progress.setValue(0)

        self.overall_fraction = 0.0

        options = {
            "params": self.params,
            "worker_counts": workers,
            "result_modes": result_modes,
            "backends": backends,

            "verify_signals": (
                self.test_signal_verification.isChecked()
            ),
            "repeats": self.repeats.value(),
            "include_sequential": (
                self.test_sequential.isChecked()
            ),
            "verify_results": (
                self.test_consistency.isChecked()
            ),
            "monitor_resources": (
                self.test_resources.isChecked()
            ),
        }

        self.worker = BenchmarkThread(
            options,
            self,
        )

        self.worker.status.connect(
            self.status_label.setText
        )

        self.worker.progress.connect(
            self._update_progress
        )

        self.worker.record.connect(
            self._receive_record
        )

        self.worker.completed.connect(
            self._completed
        )

        self.worker.failed.connect(
            self._failed
        )

        self.worker.finished.connect(
            self._restore_controls
        )

        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.export_button.setEnabled(False)

        self.settings_group.setEnabled(False)
        self.environment_group.setEnabled(False)

        self.start_time = time.perf_counter()
        self.timer.start(1000)

        self.worker.start()

    def _stop_benchmark(self):

        if self.worker is not None:

            self.worker.request_stop()

            self.stop_button.setEnabled(False)

            self.status_label.setText(
                "等待目前測試輪次完成後停止……"
            )

    # ======================================
    # 進度與時間
    # ======================================

    def _update_progress(
        self,
        completed,
        total,
        current_round,
        total_rounds,
    ):

        fraction = completed / max(total, 1)

        self.round_progress.setValue(
            int(fraction * 100)
        )

        self.overall_fraction = (
            (current_round - 1 + fraction)
            / max(total_rounds, 1)
        )

        self.overall_progress.setValue(
            int(self.overall_fraction * 100)
        )

    @staticmethod
    def _format_time(seconds):

        seconds = max(0, int(seconds))

        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        return (
            f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        )

    def _update_timer(self):

        if self.start_time is None:
            return

        elapsed = (
            time.perf_counter() - self.start_time
        )

        remaining = "--"

        if self.overall_fraction > 0:

            estimated = (
                elapsed / self.overall_fraction
                - elapsed
            )

            remaining = self._format_time(
                estimated
            )

        self.time_label.setText(
            f"已執行：{self._format_time(elapsed)} | "
            f"預估剩餘：{remaining}"
        )

    # ======================================
    # 表格
    # ======================================

    @staticmethod
    def _create_table(columns):

        table = TriStateTable()

        table.setColumnCount(len(columns))

        table.setHorizontalHeaderLabels(
            [label for _, label in columns]
        )

        table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )

        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )

        return table

    @staticmethod
    def _append_row(table, columns, record):

        row = table.rowCount()
        table.insertRow(row)

        for index, (key, _) in enumerate(columns):

            value = record.get(key)

            if value is None:
                text = "--"

            elif isinstance(value, bool):
                text = "一致" if value else "不一致"

            elif isinstance(value, float):
                text = f"{value:.3f}"

            else:
                text = str(value)

            table.setItem(
                row,
                index,
                make_item(value, {"summary":"績效摘要", "full":"完整輸出", "sequential":"序列運算", "multiprocessing":"多進程", "multithreading":"多執行緒"}.get(text, text)),
            )

    def _receive_record(self, record):

        self.records.append(record)

        self.raw_table.setRowCount(0)

        for entry in self.records:
            self._append_row(
                self.raw_table,
                self.RAW_COLUMNS,
                entry,
            )

        self.raw_table.capture_order(reset=False)
        self._refresh_summary()

    def _refresh_summary(self):

        summary = summarize_records(
            self.records
        )

        self.summary_table.setRowCount(0)

        for record in summary:

            self._append_row(
                self.summary_table,
                self.SUMMARY_COLUMNS,
                record,
            )

        self.summary_table.capture_order(reset=False)
        self._draw_charts(summary)

    # ======================================
    # 效能圖表
    # ======================================

    def _draw_charts(self, summary):

        self.figure.clear()
        from matplotlib import font_manager
        installed = {font.name for font in font_manager.fontManager.ttflist}
        chinese_font = next((name for name in ("Microsoft JhengHei", "Noto Sans CJK TC", "Microsoft YaHei") if name in installed), None)

        metrics = [
            (
                "median_seconds",
                "執行時間",
                "秒",
            ),
            (
                "speedup",
                "平行加速倍率",
                "倍",
            ),
            (
                "efficiency_percent",
                "平行效率",
                "%",
            ),
            (
                "peak_rss_mb",
                "峰值記憶體",
                "MB",
            ),
            (
                "output_speedup",
                "摘要加速倍率",
                "倍",
            ),
            (
                "memory_reduction_pct",
                "記憶體減少",
                "%",
            ),
            (
                "backend_speedup",
                "後端加速倍率",
                "倍",
            ),

            (
                "backend_memory_reduction_pct",
                "後端記憶體減少",
                "%",
            ),
        ]

        for index, (key, title, ylabel) in enumerate(
            metrics, 1
        ):

            axis = self.figure.add_subplot(
                4, 2, index
            )

            has_data = False

            for backend in ("python", "numpy"):

                for result_mode in ("full", "summary"):

                    rows = sorted(
                        [
                            row
                            for row in summary
                            if (
                                row["mode"]
                                == "multiprocessing"
                                and row.get(
                                    "backend", "python"
                                ) == backend
                                and row.get(
                                    "result_mode", "full"
                                ) == result_mode
                                and row.get(key) is not None
                            )
                        ],
                        key=lambda row: row["workers"],
                    )

                    if not rows:
                        continue

                    axis.plot(
                        [row["workers"] for row in rows],
                        [row[key] for row in rows],
                        marker="o",
                        label=(
                            f"{backend.upper()} "
                            + ("完整輸出" if result_mode == "full" else "績效摘要")
                        ),
                    )

                    has_data = True

        # title and axis labels use a CJK font when installed.
            font_options = {"fontfamily": chinese_font} if chinese_font else {}
            axis.set_title(title, **font_options)
            axis.set_xlabel("平行工作單元", **font_options)
            axis.set_ylabel(ylabel, **font_options)
            axis.grid(True, alpha=0.3)

            if has_data:
                axis.legend(prop={"family": chinese_font} if chinese_font else None)

        self.canvas.draw_idle()

    # ======================================
    # 完成及錯誤
    # ======================================

    def _completed(self, records):

        self.records = list(records)

        self.raw_table.setRowCount(0)

        for entry in self.records:
            self._append_row(
                self.raw_table,
                self.RAW_COLUMNS,
                entry,
            )

        self.raw_table.capture_order(reset=False)
        stopped = (
            self.worker is not None
            and self.worker.stop_event.is_set()
        )

        if stopped:

            self.status_label.setText(
                "測試已安全停止"
            )

        else:

            self.overall_fraction = 1.0
            self.overall_progress.setValue(100)

            self.status_label.setText(
                "全部測試完成"
            )

        self._refresh_summary()

    def _failed(self, error):

        self.status_label.setText("測試失敗")

        show_error(self, "測試錯誤", error)

    def _restore_controls(self):

        self.timer.stop()
        self._update_timer()

        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)

        self.export_button.setEnabled(
            bool(self.records)
        )

        self.settings_group.setEnabled(True)
        self.environment_group.setEnabled(True)

    def _export(self):

        directory = QFileDialog.getExistingDirectory(
            self,
            "選擇報告儲存位置",
        )

        if not directory:
            return

        try:

            paths = export_report(
                directory,
                self.records,
            )

            QMessageBox.information(
                self,
                "匯出完成",
                "\n".join(map(str, paths)),
            )

        except Exception as exc:

            QMessageBox.critical(
                self,
                "匯出失敗",
                str(exc),
            )

    def closeEvent(self, event):

        if (
            self.worker is not None
            and self.worker.isRunning()
        ):

            QMessageBox.warning(
                self,
                "測試執行中",
                "請先停止測試，等待目前輪次完成。",
            )

            event.ignore()
            return

        event.accept()
