
"""Sequential environment-file execution."""

from pathlib import Path
from datetime import datetime
import json
import os
import uuid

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

from backend.backtest.backtest_environment import load_environment


class TaskQueuePage(QWidget):

    def __init__(self, settings, backtest_page, parent=None):
        super().__init__(parent)

        self.settings = settings
        self.backtest = backtest_page
        self.active = False
        self.stop_requested = False
        self._pending = []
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
        layout.addWidget(self.files, 1)

        row = QHBoxLayout()
        self.edit_buttons = []

        for label, callback in (
            ("加入 ENV", self._add),
            ("移除", self._remove),
            ("上移", lambda: self._move(-1)),
            ("下移", lambda: self._move(1)),
            ("清空", self.files.clear),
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

            for filename in paths:
                path = str(Path(filename).resolve())

                params = load_environment(path)

                count = self._count(params)

                item = QListWidgetItem(
                    f"{Path(path).name} | {count:,} 組"
                )

                item.setData(
                    Qt.ItemDataRole.UserRole, path
                )
                item.setToolTip(path)
                self.files.addItem(item)

        except Exception as exc:
            self.log.appendPlainText(str(exc))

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

    def _remove(self):
        row = self.files.currentRow()
        if row >= 0:
            self.files.takeItem(row)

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

                params = load_environment(path)
                count = self._count(params)

                pending.append((i, path, count))

            if not pending:
                raise ValueError("請先加入 ENV 檔。")

            self._error_policy = (
                self.settings.effective()
                ["task_queue"]["error_policy"]
            )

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
                "backtest_page",
                "stock_research_page",
                "settings_page",
            ):
                widget = getattr(window, name, None)

                if widget is not None:
                    self._control_states.append(
                        (widget, widget.isEnabled())
                    )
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
                f"佇列處理完成。失敗 ENV：{self._failed_count}；"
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
            # Reload and verify the file before execution.
            if self._count(load_environment(path)) != count:
                raise RuntimeError("ENV 任務數已變更。")

            self.backtest._queue_environment_path = path
            self.backtest._queue_error = None
            self.backtest._queue_saved_result = None

            self.backtest._load_environment_file(path)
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
            self._failed_count += 1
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

