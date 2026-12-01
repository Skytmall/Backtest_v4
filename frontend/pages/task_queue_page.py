
"""Sequential environment-file execution."""

from pathlib import Path
from datetime import datetime
import json
import os
import uuid
from copy import deepcopy

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QProgressBar,
    QPlainTextEdit,
)

from backend.backtest.backtest_environment import load_environment, save_environment


class TaskQueuePage(QWidget):

    def __init__(self, settings, backtest_page, parent=None):
        super().__init__(parent)

        self.settings = settings
        self.backtest = backtest_page
        self.active = False
        self.stop_requested = False
        self._pending = []
        self._snapshots = {}
        self._study_links = {}
        self._study_results = {}
        self._study_selected = {}
        self._study_execution_ids = {}
        self._current = None
        self._completed_count = 0
        self._task_total = 0
        self._control_states = []
        self._failed_count = 0
        self._failed_tasks = 0
        self._skipped_tasks = 0
        self._queue_log_path = None
        self._error_policy = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("序列回測任務"))

        self.files = QListWidget()
        self.files.setMinimumHeight(120)
        self.files.itemDoubleClicked.connect(self._open_result)
        layout.addWidget(self.files, 1)

        row = QHBoxLayout()
        self.edit_buttons = []

        for label, callback in (
            ("加入 ENV", self._add),
            ("ENV 管理", self.backtest._open_environment_manager),
            ("加入目前設定", self.add_current),
            ("載入所選設定", self._load_selected),
            ("以目前設定更新", self._update_selected),
            ("複製任務", self._clone_selected),
            ("匯出所選 ENV", self._export_selected),
            ("移除", self._remove),
            ("上移", lambda: self._move(-1)),
            ("下移", lambda: self._move(1)),
            ("清空", self._clear),
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            row.addWidget(button)
            self.edit_buttons.append(button)

        layout.addLayout(row)

        actions = QHBoxLayout()

        self.start_button = QPushButton("開始序列任務")
        self.start_button.clicked.connect(self.start)
        actions.addWidget(self.start_button)

        self.stop_button = QPushButton("完成目前 ENV 後停止")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop)
        actions.addWidget(self.stop_button)

        layout.addLayout(actions)

        self.status = QLabel("等待執行")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        layout.addWidget(QLabel("目前 ENV 進度"))
        self.current_progress = QProgressBar()
        self.current_progress.setRange(0, 1000)
        layout.addWidget(self.current_progress)

        layout.addWidget(QLabel("整體回測任務進度"))
        self.overall_progress = QProgressBar()
        self.overall_progress.setRange(0, 1000)
        layout.addWidget(self.overall_progress)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)

        layout.addWidget(QLabel(
            "每個 ENV 完成後自動保存績效。"
            "執行錯誤依全域政策處理並保存紀錄。"
        ))

    def _add(self):
        try:
            directory = self.settings.output_directory(
                "environments"
            )

            paths, _ = QFileDialog.getOpenFileNames(
                self,
                "加入回測環境檔",
                str(directory),
                "Environment Files (*.json *.env)",
            )

            self.add_paths(paths)
        except Exception as exc:
            self.log.appendPlainText(str(exc))

    def _append(self, params, name):
        key = str(name) + "_" + uuid.uuid4().hex[:8] + ".json"
        self._snapshots[key] = deepcopy(params)
        item = QListWidgetItem(f"{name} | {self._count(params):,} 組")
        item.setData(Qt.ItemDataRole.UserRole, key)
        item.setToolTip(str(name))
        self.files.addItem(item)
        return item

    def add_paths(self, paths):
        if self.active:
            raise RuntimeError("序列任務執行中")
        for filename in paths:
            path = str(Path(filename).resolve())
            try:
                self._append(load_environment(path), Path(path).stem)
            except Exception as exc:
                self.log.appendPlainText(f"[ENV ERROR] {path}: {exc}")

    def add_current(self):
        if self.active or self.backtest._worker is not None:
            return
        try:
            self._append(self.backtest._collect_environment_v2(), "目前環境")
        except Exception as exc:
            self.log.appendPlainText(str(exc))

    def add_study(self, env, periods, selection):
        """Append immutable snapshots; OOS is dependent on its IS result."""
        from backend.research.advanced_statistics import environment_for_period
        if self.active or self.backtest._worker is not None:
            raise RuntimeError("已有回測執行中")
        study = uuid.uuid4().hex[:12]
        dependencies = {}
        added = []
        try:
            for period in periods:
                params = environment_for_period(env, period)
                item = self._append(params, f"{study}_{period['name']}")
                key = item.data(Qt.ItemDataRole.UserRole)
                added.append(key)
                link = {**period, 'study_id': study, 'selection': deepcopy(selection)}
                if period['role'] == 'is':
                    dependencies[period['fold']] = key
                elif period['role'] == 'oos':
                    link['depends_on'] = dependencies[period['fold']]
                self._study_links[key] = link
        except Exception:
            for index in reversed(range(self.files.count())):
                if self.files.item(index).data(Qt.ItemDataRole.UserRole) in added:
                    self.files.takeItem(index)
            for key in added:
                self._snapshots.pop(key, None)
                self._study_links.pop(key, None)
            raise
        return study

    def study_entries(self, entries):
        from backend.research.advanced_statistics import filter_entries
        key = self._current[1] if self._current else None
        locked = self._study_selected.get(key)
        return filter_entries(entries, locked['selected']) if locked else entries

    def study_metadata(self):
        key = self._current[1] if self._current else None
        link = self._study_links.get(key)
        if link is None:
            return None
        return {**deepcopy(link), 'study_execution': self._study_execution_ids.get(link['study_id'], ''), **deepcopy(self._study_selected.get(key, {}))}

    def _params(self, key):
        return deepcopy(self._snapshots[key])

    def _load_selected(self):
        item = self.files.currentItem()
        if item is not None:
            try:
                self.backtest._load_environment_parameters(self._params(item.data(Qt.ItemDataRole.UserRole)))
            except Exception as exc:
                self.log.appendPlainText(str(exc))

    def _update_selected(self):
        item = self.files.currentItem()
        if item is not None:
            try:
                if item.data(Qt.ItemDataRole.UserRole) in self._study_links:
                    raise ValueError("研究任務固定；請移除後重新產生研究。")
                params = self.backtest._collect_environment_v2()
                self._snapshots[item.data(Qt.ItemDataRole.UserRole)] = deepcopy(params)
                item.setData(Qt.ItemDataRole.UserRole + 1, None)
                item.setText(f"{item.toolTip()} | {self._count(params):,} 組")
            except Exception as exc:
                self.log.appendPlainText(str(exc))

    def _clone_selected(self):
        item = self.files.currentItem()
        if item is not None:
            if item.data(Qt.ItemDataRole.UserRole) in self._study_links:
                self.log.appendPlainText("研究任務不可單獨複製，請重新產生研究。")
                return
            self._append(self._params(item.data(Qt.ItemDataRole.UserRole)), item.toolTip() + " (副本)")

    def _export_selected(self):
        item = self.files.currentItem()
        if item is None:
            return
        if item.data(Qt.ItemDataRole.UserRole) in self._study_links:
            self.log.appendPlainText("研究任務含依賴關係，不支援單獨匯出為一般 ENV。")
            return
        filename, _ = QFileDialog.getSaveFileName(self, "匯出 ENV", str(self.settings.output_directory("environments") / (item.toolTip() + ".json")), "JSON (*.json)")
        if filename:
            try:
                save_environment(filename, self._params(item.data(Qt.ItemDataRole.UserRole)))
            except Exception as exc:
                self.log.appendPlainText(str(exc))

    def _open_result(self, item):
        if not self.active:
            path = item.data(Qt.ItemDataRole.UserRole + 1)
            if path:
                self.window()._open_imported_results([path], append=True)

    @staticmethod
    def _count(params):
        instruments = params.get(
            "instruments", [params["instrument"]]
        )

        strategies = params.get("strategies") or [{
            "parameter_sets": params["parameter_sets"],
        }]

        return len(instruments) * sum(
            len(entry["parameter_sets"])
            for entry in strategies
        )

    def _clear(self):
        self.files.clear()
        self._snapshots.clear()
        self._study_links.clear()
        self._study_results.clear()
        self._study_selected.clear()

    def _remove(self):
        row = self.files.currentRow()
        if row >= 0:
            item = self.files.takeItem(row)
            key = item.data(Qt.ItemDataRole.UserRole)
            self._snapshots.pop(key, None)
            self._study_links.pop(key, None)

    def _move(self, offset):
        row = self.files.currentRow()
        target = row + offset

        if (
            row >= 0
            and 0 <= target < self.files.count()
        ):
            self.files.insertItem(
                target,
                self.files.takeItem(row),
            )
            self.files.setCurrentRow(target)

    def start(self):
        if self.active:
            return

        if self.backtest._worker is not None:
            self.status.setText("目前已有回測執行中。")
            return

        window = self.window()

        research = getattr(
            window, "stock_research_page", None
        )

        if (
            research is not None
            and research._worker is not None
        ):
            self.status.setText("目前已有股票研究執行中。")
            return

        try:
            pending = []

            for i in range(self.files.count()):
                item = self.files.item(i)

                path = item.data(
                    Qt.ItemDataRole.UserRole
                )

                params = self._params(path)
                count = self._count(params)

                pending.append((i, path, count))

            if not pending:
                raise ValueError("請先加入 ENV 檔。")

            positions = {key: i for i, key, _ in pending}
            for key, i in positions.items():
                dep = self._study_links.get(key, {}).get('depends_on')
                if dep and (dep not in positions or positions[dep] >= i):
                    raise ValueError("OOS 必須排在對應 IS 之後，且不可移除其 IS。")
            self._study_results.clear()
            self._study_selected.clear()
            self._study_execution_ids = {link['study_id']: uuid.uuid4().hex[:12] for link in self._study_links.values()}
            for i, _, _ in pending:
                self.files.item(i).setData(Qt.ItemDataRole.UserRole + 1, None)
            self._error_policy = (
                self.settings.effective()
                ["task_queue"]["error_policy"]
            )

            self._saved_paths = []
            self._partial_count = 0
            self._failed_count = 0
            self._failed_tasks = 0
            self._skipped_tasks = 0

            self._queue_log_path = (
                self.settings.output_directory("logs")
                / (
                    "queue_"
                    + datetime.now().strftime("%Y%m%d_%H%M%S")
                    + "_" + uuid.uuid4().hex[:8]
                    + ".jsonl"
                )
            )

            self._write_queue_event(
                "started", environments=[
                    {"path": path, "tasks": count}
                    for _, path, count in pending
                ]
            )

            self._pending = pending
            self._task_total = sum(
                entry[2] for entry in pending
            )

            self._completed_count = 0
            self._current = None
            self.stop_requested = False
            self.active = True
            self.log.clear()

            self.current_progress.setValue(0)
            self.overall_progress.setValue(0)

            self.backtest._queue_owner = self

            self._control_states = []

            # Lock other execution/configuration entry points.
            for name in (
                "stock_research_page",
                "settings_page",
            ):
                widget = getattr(window, name, None)

                if widget is not None:
                    self._control_states.append(
                        (widget, widget.isEnabled())
                    )
                    widget.setEnabled(False)

            for widget in self.backtest._queue_lock_widgets:
                self._control_states.append((widget, widget.isEnabled()))
                widget.setEnabled(False)

            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.files.setEnabled(False)

            for button in self.edit_buttons:
                button.setEnabled(False)

            QTimer.singleShot(0, self._next)

        except Exception as exc:
            if self.active:
                self._finish(str(exc))
            else:
                self.status.setText(str(exc))

    def stop(self):
        self.stop_requested = True
        self.status.setText("目前 ENV 完成後停止。")
        self.stop_button.setEnabled(False)

    def _next(self):
        if not self.active:
            return

        if self.stop_requested:
            self._finish("佇列已停止。")
            return

        if not self._pending:
            self._finish(
                f"佇列處理完成。失敗 ENV：{self._failed_count}；部分完成 ENV：{self._partial_count}；"
                f"失敗組合：{self._failed_tasks:,}；"
                f"跳過任務：{self._skipped_tasks:,}。"
            )
            return

        self._current = self._pending.pop(0)
        index, path, count = self._current

        self.files.setCurrentRow(index)
        self.current_progress.setValue(0)

        self.status.setText(
            f"執行中：{Path(path).name}"
        )

        self.log.appendPlainText(
            f"[START] {path} | {count:,} tasks"
        )

        try:
            # Execute the immutable in-memory snapshot.
            if self._count(self._params(path)) != count:
                raise RuntimeError("ENV 任務數已變更。")

            link = self._study_links.get(path, {})
            if link.get('role') == 'oos':
                import pandas as pd
                from backend.research.advanced_statistics import select_parameters
                source = self._study_results.get(link['depends_on'])
                if source is None:
                    raise ValueError("IS 無成功保存結果；跳過依賴的 OOS。")
                frame = pd.read_csv(source, dtype={'instrument': str, 'strategy': str, 'parameters': str})
                selected, scores = select_parameters(frame, self._params(path), **link['selection'])
                self._study_selected[path] = {'selected': selected, 'is_scores': scores, 'is_result': str(source)}
                actual = len(self._params(path).get('instruments') or [self._params(path)['instrument']]) * sum(map(len, selected.values()))
                self._task_total -= count - actual
                count = actual
                self._current = (index, path, count)
                self.log.appendPlainText(f"[OOS LOCKED] {count:,} tasks; IS only")
                self._write_queue_event('oos_locked', selected=selected, is_scores=scores, tasks=count)
            self.backtest._queue_environment_path = path
            self.backtest._queue_error = None
            self.backtest._queue_saved_result = None

            self.backtest._load_environment_parameters(self._params(path))
            self.backtest._execute()

            if self.backtest._worker is None:
                raise RuntimeError(
                    self.backtest._queue_error
                    or "回測未成功啟動。"
                )

        except Exception as exc:
            self._handle_environment_error(str(exc))

    def on_progress(self, completed, total):
        if not self.active or total <= 0:
            return

        completed = min(max(completed, 0), total)

        self.current_progress.setValue(
            round(1000 * completed / total)
        )

        if self._task_total:
            self.overall_progress.setValue(
                min(1000, round(
                    1000 * (
                        self._completed_count + completed
                    ) / self._task_total
                ))
            )

    def on_finished(self, saved, error):
        if not self.active:
            return

        if error:
            self._handle_environment_error(error)
            return

        if not saved:
            self._handle_environment_error(
                "回測結束，但未取得儲存結果。"
            )
            return

        if self._current is not None:
            if self._study_links.get(self._current[1], {}).get("role") == "is":
                self._study_results[self._current[1]] = str(saved["csv"])
            item = self.files.item(self._current[0])
            if item is not None:
                item.setData(Qt.ItemDataRole.UserRole + 1, str(saved.get("duckdb", saved["csv"])))
                state = "完成" if saved["success"] == saved["total"] else "部分完成" if saved["success"] else "失敗"
                item.setText(f"{item.toolTip()} | {state} | 成功 {saved['success']:,} / {saved['total']:,}")
            self._saved_paths.append(str(saved.get("duckdb", saved["csv"])))
            if self._current[1] in self._study_links:
                analysis = getattr(self.window(), 'advanced_analysis_page', None)
                if analysis is not None:
                    analysis.load_paths([str(saved.get('duckdb', saved['csv']))], append=True)
        self._completed_count += saved["total"]
        self.current_progress.setValue(1000)

        self.overall_progress.setValue(
            min(1000, round(
                1000 * self._completed_count
                / self._task_total
            ))
        )

        self.log.appendPlainText(
            f"[SAVED] {saved['directory']}\n"
            f"Success: {saved['success']} | "
            f"Failed: {saved['failed']}"
        )

        try:
            self._write_queue_event(
                "saved",
                output=str(saved["directory"]),
                total=saved["total"],
                success=saved["success"],
                failed=saved["failed"],
            )
        except Exception as exc:
            self._finish("無法保存佇列紀錄：" + str(exc))
            return

        if saved["failed"]:
            if saved["success"]: self._partial_count += 1
            else: self._failed_count += 1
            self._failed_tasks += saved["failed"]

            if self._error_policy == "strict":
                self._finish(
                    "本 ENV 含失敗組合，已保存結果。"
                )
                return

        QTimer.singleShot(0, self._next)


    def _write_queue_event(self, event, **details):
        if self._queue_log_path is None:
            raise RuntimeError("缺少佇列紀錄路徑。")

        current = self._current

        payload = {
            "time": datetime.now().astimezone().isoformat(),
            "event": event,
            "error_policy": self._error_policy,
            "environment": current[1] if current else None,
            **details,
        }

        with self._queue_log_path.open(
            "a", encoding="utf-8"
        ) as stream:
            stream.write(
                json.dumps(
                    payload,
                    ensure_ascii=False,
                    default=str,
                ) + "\n"
            )
            stream.flush()
            os.fsync(stream.fileno())

    def _handle_environment_error(self, message):
        count = self._current[2] if self._current else 0

        self._failed_count += 1
        self._skipped_tasks += count
        if self._current is not None:
            item=self.files.item(self._current[0])
            if item is not None: item.setText(f'{item.toolTip()} | 未完成（跳過 {count:,} 組）')

        try:
            self._write_queue_event(
                "environment_failed",
                error=message,
                skipped_tasks=count,
            )
        except Exception as exc:
            self._finish("無法保存錯誤紀錄：" + str(exc))
            return

        self.log.appendPlainText(
            "[FAILED] " + str(message)
        )

        # Storage and resource failures cannot safely be
        # treated as ordinary isolated task failures.
        unsafe = any(
            marker in str(message)
            for marker in (
                "MemoryError",
                "BrokenProcessPool",
                "No space left",
                "批次結果儲存失敗",
            )
        )

        if self._error_policy == "strict" or unsafe:
            self._finish(str(message))
            return

        self._completed_count += count

        if self._task_total:
            self.overall_progress.setValue(
                min(1000, round(
                    self._completed_count
                    / self._task_total * 1000
                ))
            )

        QTimer.singleShot(0, self._next)


    def _finish(self, message):
        self.active = False
        self.stop_requested = False

        self.backtest._queue_owner = None
        self.backtest._queue_environment_path = None
        self.backtest._queue_error = None
        self.backtest._queue_saved_result = None

        for widget, previous in self._control_states:
            widget.setEnabled(previous)

        self._control_states.clear()

        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.files.setEnabled(True)

        for button in self.edit_buttons:
            button.setEnabled(True)

        self.status.setText(message)
        self.log.appendPlainText("[END] " + message)
        history = getattr(self.window(), 'historical_results_page', None)
        if history is not None and getattr(self, '_saved_paths', []):
            if not history.load_paths(self._saved_paths, append=False):
                self.backtest.selected_result_label.setText('批次已結束；結果載入失敗：'+history.info.text())
            else:
                analysis=getattr(self.window(),'advanced_analysis_page',None)
                if analysis is not None:
                    try: analysis.set_results(history.data)
                    except Exception as exc: self.log.appendPlainText('進階分析接入失敗：'+str(exc))
        else:
            self.backtest.selected_result_label.setText('批次已結束；無已儲存結果')
            self.backtest.benchmark_summary.setText('尚無個股基準資料')

        if self._queue_log_path is not None:
            try:
                self._write_queue_event(
                    "finished",
                    message=message,
                    failed_environments=self._failed_count,
                    failed_tasks=self._failed_tasks,
                    skipped_tasks=self._skipped_tasks,
                )
                self.log.appendPlainText(
                    "紀錄：" + str(self._queue_log_path)
                )
            except Exception as exc:
                self.log.appendPlainText(
                    "紀錄保存失敗：" + str(exc)
                )

