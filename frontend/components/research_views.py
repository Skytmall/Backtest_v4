
"""Historical results and parameter composition views."""

from pathlib import Path
import json

from frontend.charts.interactive_canvas import InteractiveCanvas
from backend.research.result_labels import display_name
import numpy as np
import pandas as pd

from PySide6.QtCore import (
    Qt, QAbstractTableModel, QModelIndex,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QFormLayout, QLabel, QPushButton,
    QComboBox, QSpinBox, QTableView,
    QFileDialog, QSlider, QDialog,
    QDialogButtonBox, QCheckBox, QListWidget, QListWidgetItem,
)

from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import (
    FigureCanvasQTAgg, NavigationToolbar2QT,
)
from matplotlib.colors import Normalize
from matplotlib.patches import Rectangle
from matplotlib import colormaps

from backend.research.batch_research_result import METRICS


IDENTITY = [
    "run_id", "task_id", "instrument",
    "strategy", "backend", "status",
]

OPTIONAL_METRICS = {"annual_trade_count_mean", "annual_trade_count_median"}
REQUIRED = set(IDENTITY + ["parameters"] + list(METRICS)) - OPTIONAL_METRICS

METRIC_LABELS = {
    "total_return_pct": "總報酬率",
    "max_drawdown_pct": "最大回撤",
    "cagr_pct": "年化複合報酬率",
    "sharpe": "夏普比率",
    "completed_trades": "交易次數",
    "win_rate": "勝率",
    "average_trade_return_pct": "平均交易報酬",
    "profit_factor": "獲利因子",
    "final_equity": "期末總資產",
    "annual_trade_count_mean": "年度平均交易次數",
    "annual_trade_count_median": "年度交易次數中位數",
}


def read_results(paths, existing=None):
    frames = []
    errors = []

    for path in dict.fromkeys(map(str, paths)):
        try:
            if Path(path).suffix.lower() == ".duckdb":
                from backend.research.batch_duckdb import read_database
                frame, metadata = read_database(path)
            else:
                frame = pd.read_csv(path, dtype={key: str for key in IDENTITY + ["parameters"]},
                                    keep_default_na=False)
                meta_path = Path(path).with_name("metadata.json")
                metadata = json.loads(meta_path.read_text(encoding="utf-8-sig")) if meta_path.is_file() else {}
            frame["environment_name"] = Path(metadata.get("source_environment") or Path(path).parent.name).stem
            environment = metadata.get("environment") or {}
            frame["period"] = (str(environment.get("start_date", "?")) + " ~ " + str(environment.get("end_date", "?"))) if environment.get("filter_dates") else "全部行情／未知期間"
            study = environment.get('research_study') or {}
            frame['study_id'] = study.get('study_id', '')
            frame['study_execution'] = study.get('study_execution', '')
            frame['study_period'] = study.get('name', '')
            frame['study_role'] = study.get('role', '')
            frame['study_fold'] = study.get('fold', '')
            frame['_initial_cash'] = environment.get('initial_cash')
            for key in OPTIONAL_METRICS:
                if key not in frame:
                    frame[key] = np.nan

            if not REQUIRED.issubset(frame.columns):
                raise ValueError("結果欄位不相容")

            if frame[["run_id", "task_id"]].eq("").any().any():
                raise ValueError("缺少任務識別資料")

            parameters = [
                json.loads(value)
                for value in frame["parameters"]
            ]

            if not all(
                isinstance(value, dict)
                for value in parameters
            ):
                raise ValueError("無效參數內容")

            frame["parameters"] = [json.dumps(value, ensure_ascii=False, sort_keys=True, default=str) for value in parameters]
            expanded = pd.DataFrame(
                parameters, index=frame.index
            ).add_prefix("param:")

            frame = pd.concat(
                [frame, expanded], axis=1
            )

            frame["_source_file"] = path

            for key in METRICS:
                frame[key] = pd.to_numeric(
                    frame[key], errors="coerce"
                ).replace([np.inf, -np.inf], np.nan)

            if Path(path).suffix.lower() == '.duckdb' and metadata.get('benchmark_method') == 'per_instrument_buy_and_hold_first_open_mark_close':
                try:
                    from backend.research.batch_duckdb import read_holding_returns
                    hold = read_holding_returns(path)
                    frame['holding_return_pct'] = frame['instrument'].map(hold)
                    frame['excess_return_pct'] = frame['total_return_pct'] - frame['holding_return_pct']
                except Exception as exc:
                    errors.append(f"{path}: 基準資料無法讀取：{exc}")
            frames.append(frame)

        except MemoryError:
            raise
        except Exception as exc:
            errors.append(f"{path}: {exc}")

    if not frames:
        raise ValueError(
            "沒有可載入的結果檔。\n"
            + "\n".join(errors)
        )

    if existing is not None and not existing.empty:
        frames.insert(0, existing)

    result = pd.concat(
        frames, ignore_index=True, sort=False
    )

    duplicated = result.duplicated(
        ["run_id", "task_id"], keep="first"
    )

    duplicate_count = int(duplicated.sum())

    result = result.loc[
        ~duplicated
    ].reset_index(drop=True)

    return result, duplicate_count, errors


def choose_files(settings, parent):
    paths, _ = QFileDialog.getOpenFileNames(
        parent, "載入批次結果",
        str(settings.output_directory("backtests")),
        "回測結果 (*.duckdb *.csv);;DuckDB (*.duckdb);;CSV (*.csv)",
    )

    return paths


def choose_directory(settings, parent):
    folder = QFileDialog.getExistingDirectory(
        parent, "選擇結果資料夾",
        str(settings.output_directory("backtests")),
    )

    if not folder:
        return []

    databases = sorted(Path(folder).rglob("results.duckdb"))
    return databases + [p for p in sorted(Path(folder).rglob("results.csv"))
                        if not p.with_name("results.duckdb").is_file()]


def parameter_columns(frame):
    return [
        column for column in frame.columns
        if column.startswith("param:")
        and frame[column].notna().any()
    ]


def parameter_colors(values, reference, mode):
    reference = pd.to_numeric(
        reference, errors="coerce"
    ).to_numpy(dtype=float)

    reference = np.unique(
        reference[np.isfinite(reference)]
    )

    values = pd.to_numeric(
        values, errors="coerce"
    ).to_numpy(dtype=float)

    output = np.full(
        len(values), np.nan, dtype=float
    )

    valid = np.isfinite(values)

    if not len(reference):
        return output

    if len(reference) == 1:
        output[valid] = 0.5

    elif mode == "rank":
        output[valid] = (
            np.searchsorted(reference, values[valid])
            / (len(reference) - 1)
        )

    else:
        output[valid] = (
            (values[valid] - reference[0])
            / (reference[-1] - reference[0])
        )

    return np.clip(output, 0, 1)


class FrameModel(QAbstractTableModel):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.frame = pd.DataFrame()
        self.digits = 2
        self.language = "zh"
        self.metric_key = None

    def set_frame(self, frame):
        self.beginResetModel()
        self.frame = frame
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.frame)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.frame.columns)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None

        if role not in (
            Qt.ItemDataRole.DisplayRole,
            Qt.ItemDataRole.ToolTipRole,
        ):
            return None

        value = self.frame.iat[
            index.row(), index.column()
        ]

        if pd.isna(value):
            return "不適用"

        if isinstance(value, (float, np.floating, int, np.integer)):
            from frontend.components.result_format import format_metric
            key = self.frame.columns[index.column()]
            if self.metric_key is not None and (key == "指標統計" or (getattr(self, "pivot_values", False) and index.column() > 0)):
                key = self.metric_key
            if str(key).startswith("param:"):
                return str(value)
            return format_metric(value, key, self.digits)

        if self.frame.columns[index.column()] == "status":
            return {"completed":"完成","failed":"失敗","skipped":"跳過"}.get(str(value),str(value))
        return str(value)

    def headerData(self, section, orientation, role):
        if role != Qt.ItemDataRole.DisplayRole:
            return None

        if orientation == Qt.Orientation.Horizontal:
            key = self.frame.columns[section]
            return display_name(key,self.language)

        return str(self.frame.index[section] + 1)


class HistoricalResultsPage(QWidget):

    def __init__(self, settings, on_transfer, parent=None, on_open_result=None, on_loaded=None):
        super().__init__(parent)

        self.settings = settings
        self.on_transfer = on_transfer
        self.on_open_result = on_open_result
        self.on_loaded = on_loaded
        self.data = pd.DataFrame()
        self.filtered = pd.DataFrame()
        self.page = 0

        layout = QVBoxLayout(self)
        actions = QHBoxLayout()

        for title, callback in (
            ("匯入結果", self.load_files),
            ("載入資料夾", self.load_folder),
            ("追加結果", lambda: self.load_files(True)),
            ("批次間比較", self.compare_batches),
            ("清除", self.clear),
            ("傳送至進階分析", self.transfer),
        ):
            button = QPushButton(title)
            button.clicked.connect(
                lambda checked=False, fn=callback: fn()
            )
            actions.addWidget(button)

        layout.addLayout(actions)

        filters = QFormLayout()

        self.strategy = QComboBox()
        self.stock = QComboBox()
        self.run = QComboBox()
        self.backend = QComboBox()
        self.status_filter = QComboBox()

        self.status_filter.addItem("全部", None)
        self.status_filter.addItem("成功", "completed")
        self.status_filter.addItem("失敗", "failed")

        self.performance_metric = QComboBox()

        for key in METRICS:
            self.performance_metric.addItem(
                METRIC_LABELS.get(key, key), key
            )

        self.order = QComboBox()
        self.order.addItem("由高至低", False)
        self.order.addItem("由低至高", True)

        for name, widget in (
            ("批次", self.run),
            ("策略", self.strategy),
            ("股票", self.stock),
            ("後端", self.backend),
            ("狀態", self.status_filter),
            ("排序指標", self.performance_metric),
            ("排序方向", self.order),
        ):
            filters.addRow(name, widget)
            widget.currentIndexChanged.connect(
                self.refresh_filter
            )

        layout.addLayout(filters)

        self.info = QLabel("尚未載入歷史結果")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)

        self.model = FrameModel(self)
        self.model.language=self.settings.effective().get("indicator_research",{}).get("excel_language","zh")
        self.model.digits = int(self.settings.effective().get("indicator_research", {}).get("excel_decimal_places", 2))
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.doubleClicked.connect(self.open_detail)
        layout.addWidget(self.table, 1)

        controls = QHBoxLayout()

        previous = QPushButton("上一頁")
        previous.clicked.connect(
            lambda: self.change_page(-1)
        )

        following = QPushButton("下一頁")
        following.clicked.connect(
            lambda: self.change_page(1)
        )

        self.page_size = QSpinBox()
        self.page_size.setRange(1, 100000)
        self.page_size.setValue(1000)
        self.page_size.valueChanged.connect(
            self.refresh_filter
        )

        self.page_label = QLabel()

        controls.addWidget(previous)
        controls.addWidget(following)
        controls.addWidget(QLabel("每頁筆數"))
        controls.addWidget(self.page_size)
        controls.addWidget(self.page_label)

        layout.addLayout(controls)

    def load_files(self, append=False):
        paths = choose_files(self.settings, self)
        if paths:
            self.load_paths(paths, append)

    def load_folder(self):
        paths = choose_directory(self.settings, self)
        if paths:
            self.load_paths(paths)

    def load_paths(self, paths, append=False):
        try:
            data, duplicates, errors = read_results(
                paths, self.data if append else None
            )

            self.set_data(data)

            message = (
                f"載入 {len(data):,} 組；"
                f"重複 {duplicates:,} 組已跳過；"
                f"失敗檔案 {len(errors)} 份"
            )

            self.info.setText(message)
            self.info.setToolTip("\n".join(errors))
            if self.on_loaded is not None: self.on_loaded(self.data)
            return True

        except Exception as exc:
            self.info.setText(str(exc))
            return False

    def set_data(self, data):
        self.data = data

        for combo, column in (
            (self.strategy, "strategy"),
            (self.stock, "instrument"),
            (self.run, "run_id"),
            (self.backend, "backend"),
        ):
            old = combo.blockSignals(True)

            combo.clear()
            combo.addItem("全部", None)

            if column in data:
                for value in sorted(
                    data[column].dropna().unique()
                ):
                    combo.addItem(str(value), value)

            combo.blockSignals(old)

        self.refresh_filter()

    def refresh_filter(self, *_):
        if self.data.empty:
            self.filtered = self.data
            self.render_page()
            return

        frame = self.data

        for widget, column in (
            (self.strategy, "strategy"),
            (self.stock, "instrument"),
            (self.run, "run_id"),
            (self.backend, "backend"),
            (self.status_filter, "status"),
        ):
            value = widget.currentData()

            if value is not None:
                frame = frame.loc[
                    frame[column].eq(value)
                ]

        self.filtered = frame.sort_values(
            self.performance_metric.currentData(),
            ascending=self.order.currentData(),
            kind="stable",
            na_position="last",
        )

        self.page = 0
        self.render_page()

    def change_page(self, offset):
        self.page = max(0, self.page + offset)
        self.render_page()

    def render_page(self):
        opts=self.settings.effective().get("indicator_research",{})
        self.model.language=opts.get("excel_language","zh"); self.model.digits=opts.get("excel_decimal_places",2)
        size = self.page_size.value()

        total = max(
            1, (len(self.filtered) + size - 1) // size
        )

        self.page = min(self.page, total - 1)

        frame = self.filtered.iloc[
            self.page * size:(self.page + 1) * size
        ]

        columns = [
            key for key in (
                "environment_name", "period", *IDENTITY,
                *parameter_columns(frame),
                *METRICS,
                "error",
            )
            if key in frame
        ]

        self.model.set_frame(frame[columns])

        self.page_label.setText(
            f"{self.page + 1}/{total} 頁 | "
            f"{len(self.filtered):,} 組"
        )

    def open_detail(self, index):
        if not index.isValid() or self.on_open_result is None:
            return
        row = self.filtered.iloc[self.page * self.page_size.value() + index.row()]
        path = Path(row["_source_file"])
        if path.suffix.lower() != ".duckdb":
            path = path.with_name("results.duckdb")
        if not path.is_file() or row["status"] != "completed":
            self.info.setText("無可還原的完整結果；保留表格績效。")
            return
        try:
            self.on_open_result(path, str(row["task_id"]), row)
        except Exception as exc:
            self.info.setText(str(exc))

    def compare_batches(self):
        if self.data.empty:
            self.info.setText("尚未載入結果")
            return
        dialog = BatchComparisonDialog(self.filtered, self)
        dialog.exec()

    def clear(self):
        self.set_data(pd.DataFrame())
        self.info.setText("已清除載入資料")
        if self.on_loaded is not None: self.on_loaded(self.data)

    def transfer(self):
        if not self.filtered.empty:
            self.on_transfer(self.filtered.copy())


class BatchComparisonDialog(QDialog):
    """Separate comparison view so the existing result page remains compact."""
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.data = data
        self.setWindowTitle("批次間比較")
        self.resize(1000, 700)
        layout = QVBoxLayout(self)
        self.rows, self.cols, self.metric, self.stat = (QComboBox() for _ in range(4))
        choices = [("ENV / 批次", "run_id"), ("股票", "instrument"), ("策略", "strategy"),
                   ("回測期間", "period"), ("ENV 名稱", "environment_name"),
                   ("完整參數", "parameters"), ("運算後端", "backend")]
        choices += [(c.removeprefix("param:"), c) for c in parameter_columns(data)]
        self.cols.addItem("不分組", None)
        for title, key in choices:
            self.rows.addItem(title, key)
            self.cols.addItem(title, key)
        self.rows.setCurrentIndex(1)
        self.cols.setCurrentIndex(1)
        for key in METRICS:
            self.metric.addItem(METRIC_LABELS.get(key, key), key)
        for title, key in (("平均數", "mean"), ("中位數", "median"), ("標準差", "std"),
                           ("最大值", "max"), ("最小值", "min"), ("有效樣本數", "count")):
            self.stat.addItem(title, key)
        controls = QFormLayout()
        for title, combo in (("列分組", self.rows), ("欄分組", self.cols),
                             ("績效指標", self.metric), ("統計方式", self.stat)):
            controls.addRow(title, combo)
            combo.currentIndexChanged.connect(self.refresh)
        self.selected_runs = QListWidget()
        self.selected_runs.setMaximumHeight(96)
        for run, group in data.groupby("run_id", sort=False):
            name = group["environment_name"].iloc[0] if "environment_name" in group else str(run)
            item = QListWidgetItem(f"{name} | {run}")
            item.setData(Qt.ItemDataRole.UserRole, run)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.selected_runs.addItem(item)
        controls.addRow("參與比較的批次", self.selected_runs)
        self.common_only = QCheckBox("僅保留共同股票＋策略＋完整參數（預設關閉）")
        controls.addRow(self.common_only)
        layout.addLayout(controls)
        self.info = QLabel("各批次及總計為樣本統計，非合併投資組合績效。")
        layout.addWidget(self.info)
        self.totals, self.pivot = FrameModel(self), FrameModel(self)
        digits = int(parent.settings.effective().get("indicator_research", {}).get("excel_decimal_places", 2)) if parent is not None and hasattr(parent, "settings") else 2
        self.totals.digits = self.pivot.digits = digits
        self.totals.language=self.pivot.language=parent.settings.effective().get("indicator_research",{}).get("excel_language","zh") if parent is not None and hasattr(parent,"settings") else "zh"
        self.pivot.pivot_values = True
        for title, model, weight in (("批次總計", self.totals, 1), ("樞紐比較", self.pivot, 3)):
            layout.addWidget(QLabel(title))
            view = QTableView()
            view.setModel(model)
            view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
            layout.addWidget(view, weight)
        self.selected_runs.itemChanged.connect(self.refresh)
        self.common_only.toggled.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        if self.data.empty:
            self.totals.set_frame(pd.DataFrame())
            self.pivot.set_frame(pd.DataFrame())
            return
        metric, stat = self.metric.currentData(), self.stat.currentData()
        self.totals.metric_key = self.pivot.metric_key = "completed_trades" if stat == "count" else metric
        selected = [self.selected_runs.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.selected_runs.count()) if self.selected_runs.item(i).checkState() == Qt.CheckState.Checked]
        frame = self.data.loc[self.data["run_id"].isin(selected)]
        valid = frame.loc[frame["status"].eq("completed")].copy()
        if self.common_only.isChecked() and selected:
            keys = ["instrument", "strategy", "parameters"]
            counts = valid.groupby(keys, dropna=False)["run_id"].transform("nunique")
            valid = valid.loc[counts.eq(len(selected))]
        totals = []
        for run, group in list(frame.groupby("run_id", sort=False)) + [("總計", frame)]:
            success = group.loc[group["status"].eq("completed")]
            compared = valid if run == "總計" else valid.loc[valid["run_id"].eq(run)]
            values = compared[metric]
            totals.append({"批次": run, "總組數": len(group), "成功": len(success),
                           "非成功": len(group)-len(success), "比較樣本": len(compared), "有效指標數": int(values.count()),
                           "指標統計": values.agg(stat) if len(values) else np.nan,
                           "交易次數合計": compared["completed_trades"].sum(min_count=1)})
        self.totals.set_frame(pd.DataFrame(totals))
        row, col = self.rows.currentData(), self.cols.currentData()
        if valid.empty or col == row:
            self.pivot.set_frame(pd.DataFrame())
            self.info.setText("沒有成功樣本，或列欄分組相同。")
            return
        self.info.setText("各批次及總計為樣本統計，非合併投資組合績效。")
        try:
            # Data are read from independent saved databases; only the selected
            # metrics and group columns enter the in-memory DuckDB query.
            import duckdb
            function = {"mean":"avg", "median":"median", "std":"stddev_samp", "max":"max", "min":"min", "count":"count"}[stat]
            query_data = pd.DataFrame({"row_key": valid[row].astype("string"), "metric_value": valid[metric]})
            if col is not None:
                query_data["col_key"] = valid[col].astype("string")
            con = duckdb.connect(":memory:")
            try:
                con.register("selected_results", query_data)
                if col is None:
                    result = con.execute(f"SELECT row_key, {function}(metric_value) AS value FROM selected_results GROUP BY row_key ORDER BY row_key").fetchdf().rename(columns={"row_key": row, "value": metric})
                else:
                    grouped = con.execute(f"SELECT row_key, col_key, {function}(metric_value) AS value FROM selected_results GROUP BY row_key, col_key ORDER BY row_key, col_key").fetchdf()
                    result = grouped.pivot(index="row_key", columns="col_key", values="value").reset_index().rename(columns={"row_key": row})
            finally:
                con.close()
            self.pivot.set_frame(result)
        except Exception as exc:
            self.info.setText("樞紐查詢失敗：" + str(exc))
            self.pivot.set_frame(pd.DataFrame())


class CompositionView(QWidget):

    def __init__(
        self, frame, reference, metric,
        ascending, color_mode, parent=None, *, language="zh", digits=2
    ):
        super().__init__(parent)

        self.language=language; self.digits=digits
        self.performance_metric = metric
        self.params = parameter_columns(frame)

        if not self.params:
            raise ValueError("沒有可分析的策略參數")

        self.frame = frame.loc[
            frame[metric].notna()
        ].sort_values(
            metric, ascending=ascending,
            kind="stable",
        ).reset_index(drop=True)

        if self.frame.empty:
            raise ValueError("沒有有效績效")

        self.count = len(self.frame)
        self.offset = 0

        self.color_values = np.column_stack([
            parameter_colors(
                self.frame[key],
                reference[key],
                color_mode,
            )
            for key in self.params
        ])

        performance = self.frame[metric].to_numpy(
            dtype=float
        )

        ref_perf = reference[metric].dropna()

        low = float(ref_perf.min())
        high = float(ref_perf.max())

        self.norm = Normalize(
            low, high if high > low else low + 1
        )

        blues = colormaps["Blues"].copy()
        blues.set_bad("#bdbdbd")

        self.rgba = np.concatenate(
            [
                blues(
                    0.15 + self.color_values * 0.80
                ),
                colormaps["RdYlGn_r"](
                    self.norm(performance)
                )[:, None, :],
            ],
            axis=1,
        )

        layout = QVBoxLayout(self)

        controls = QHBoxLayout()

        self.visible_rows = QSpinBox()
        self.visible_rows.setRange(1, self.count)
        self.visible_rows.setValue(min(100, self.count))

        self.scroll = QSlider(
            Qt.Orientation.Horizontal
        )

        self.scroll.setRange(
            0, max(
                0, self.count
                - self.visible_rows.value()
            )
        )

        controls.addWidget(QLabel("主圖顯示組數"))
        controls.addWidget(self.visible_rows)
        controls.addWidget(self.scroll, 1)
        layout.addLayout(controls)

        self.info = QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)

        self.figure = Figure(
            constrained_layout=True
        )

        self.canvas = InteractiveCanvas(
            self.figure
        )

        self.toolbar = NavigationToolbar2QT(
            self.canvas, self
        )

        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)

        grid = self.figure.add_gridspec(
            1, 2, width_ratios=[5, 1]
        )

        self.main = self.figure.add_subplot(grid[0])
        self.mini = self.figure.add_subplot(grid[1])

        self.labels = [
            display_name(key,self.language)
            for key in self.params
        ] + [display_name(metric,self.language)]

        # Median reduction for minimap display only.
        # Full-resolution values remain in the main view.
        bins = min(1000, self.count)
        edges = np.linspace(
            0, self.count, bins + 1,
            dtype=int,
        )

        reduced = []

        for left, right in zip(
            edges[:-1], edges[1:]
        ):
            block = np.nanmedian(
                self.rgba[left:right], axis=0
            )
            reduced.append(block)

        self.mini.imshow(
            np.asarray(reduced),
            origin="upper",
            aspect="auto",
            interpolation="nearest",
            extent=(
                -0.5, len(self.labels)-0.5,
                self.count-0.5, -0.5,
            ),
        )

        self.mini.set_xticks([])
        self.mini.set_title(display_name("Overview",self.language))

        self.selection = Rectangle(
            (-0.5, -0.5),
            len(self.labels),
            self.visible_rows.value(),
            fill=False,
            edgecolor="black",
            linewidth=1.5,
        )

        self.mini.add_patch(self.selection)

        self.scroll.valueChanged.connect(
            self.render
        )

        self.visible_rows.valueChanged.connect(
            self.resize_view
        )

        self.canvas.mpl_connect(
            "button_press_event", self.click
        )

        self.canvas.mpl_connect(
            "motion_notify_event", self.hover
        )

        self.render()

    def resize_view(self, value):
        self.scroll.setMaximum(
            max(0, self.count - value)
        )
        self.render()

    def render(self, *_):
        self.offset = self.scroll.value()

        end = min(
            self.count,
            self.offset + self.visible_rows.value()
        )

        self.main.clear()

        self.main.imshow(
            self.rgba[self.offset:end],
            origin="upper",
            aspect="auto",
            interpolation="nearest",
            extent=(
                -0.5, len(self.labels)-0.5,
                end-0.5, self.offset-0.5,
            ),
        )

        self.main.set_xticks(
            range(len(self.labels)),
            self.labels,
            rotation=45,
            ha="right",
        )

        self.main.set_ylabel(display_name("Performance rank (0-based)",self.language))

        self.selection.set_y(
            self.offset - 0.5
        )

        self.selection.set_height(
            end - self.offset
        )

        self.info.setText(
            f"目前顯示排名 {self.offset + 1:,}"
            f"～{end:,}／{self.count:,}"
        )

        self.canvas.draw_idle()

    def click(self, event):
        if (
            event.inaxes == self.mini
            and event.ydata is not None
        ):
            target = round(
                event.ydata
                - self.visible_rows.value() / 2
            )

            self.scroll.setValue(
                max(0, min(
                    self.scroll.maximum(), target
                ))
            )

    def hover(self, event):
        if (
            event.inaxes != self.main
            or event.ydata is None
        ):
            return

        row = int(round(event.ydata))

        if not 0 <= row < self.count:
            return

        entry = self.frame.iloc[row]

        values = " | ".join(
            f"{display_name(key,self.language)}="
            f"{entry[key]}"
            for key in self.params
        )

        self.info.setText(
            f"排名 {row + 1:,} | "
            f"{entry['instrument']} | "
            f"{values} | "
            f"{display_name(self.performance_metric,self.language)}={entry[self.performance_metric]:.{self.digits}f}"
        )


class LayerHeatmapView(QWidget):

    def __init__(
        self, frame, x, y, layer,
        metric, aggregation, parent=None, *, language="zh", digits=2
    ):
        super().__init__(parent)

        if len({x, y, layer}) != 3:
            raise ValueError(
                "X、Y 及分層參數必須不同"
            )

        self.x = x
        self.y = y
        self.layer = layer
        self.language=language; self.digits=digits
        self.performance_metric = metric
        self.frame = frame

        self.layers = sorted(
            frame[layer].dropna().unique()
        )

        self.x_values = sorted(
            frame[x].dropna().unique()
        )

        self.y_values = sorted(
            frame[y].dropna().unique()
        )

        if not self.layers:
            raise ValueError("沒有有效分層資料")

        self.grouped = frame.groupby(
            [layer, y, x], dropna=True
        )[metric].agg(aggregation)

        self.counts = frame.groupby(
            [layer, y, x], dropna=True
        )[metric].count()

        values = self.grouped.dropna()

        if values.empty:
            raise ValueError("無有效績效資料")

        low = float(values.min())
        high = float(values.max())

        self.norm = Normalize(
            low, high if high > low else low + 1
        )

        layout = QVBoxLayout(self)

        self.label = QLabel()
        layout.addWidget(self.label)

        self.slider = QSlider(
            Qt.Orientation.Horizontal
        )

        self.slider.setRange(
            0, len(self.layers) - 1
        )

        layout.addWidget(self.slider)

        self.figure = Figure(
            constrained_layout=True
        )

        self.canvas = InteractiveCanvas(
            self.figure
        )

        self.toolbar = NavigationToolbar2QT(
            self.canvas, self
        )

        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)

        self.slider.valueChanged.connect(
            self.render
        )

        self.render(0)

    def render(self, index):
        value = self.layers[index]

        self.label.setText(
            f"{display_name(self.layer,self.language)} = {value}"
            f" ({index + 1}/{len(self.layers)})"
        )

        matrix = self.grouped.xs(
            value, level=self.layer
        ).unstack(self.x).reindex(
            index=self.y_values,
            columns=self.x_values,
        )

        counts = self.counts.xs(
            value, level=self.layer
        ).unstack(self.x).reindex(
            index=self.y_values,
            columns=self.x_values,
        )

        self.figure.clear()
        ax = self.figure.add_subplot(111)

        cmap = colormaps["RdYlGn_r"].copy()
        cmap.set_bad("#bdbdbd")

        image = ax.imshow(
            matrix.to_numpy(dtype=float),
            aspect="auto",
            origin="lower",
            interpolation="nearest",
            cmap=cmap,
            norm=self.norm,
        )

        def ticks(values):
            step = max(
                1, int(np.ceil(len(values) / 15))
            )

            return list(range(0, len(values), step))

        xt = ticks(self.x_values)
        yt = ticks(self.y_values)

        ax.set_xticks(
            xt, [str(self.x_values[i]) for i in xt],
            rotation=45,
        )

        ax.set_yticks(
            yt, [str(self.y_values[i]) for i in yt]
        )

        ax.set_xlabel(
            display_name(self.x,self.language)
        )

        ax.set_ylabel(
            display_name(self.y,self.language)
        )

        self.figure.colorbar(
            image, ax=ax, label=display_name(self.performance_metric,self.language)
        )

        def coordinate(x, y):
            i, j = round(x), round(y)

            if (
                0 <= i < len(matrix.columns)
                and 0 <= j < len(matrix.index)
            ):
                return (
                    f"x={matrix.columns[i]}, "
                    f"y={matrix.index[j]}, "
                    f"value={matrix.iloc[j, i]:.6g}, "
                    f"n={counts.iloc[j, i]:.0f}"
                )

            return ""

        ax.format_coord = coordinate

        self.canvas.draw_idle()


def choose_fixed_parameters(parent, frame, current):
    dialog = QDialog(parent)
    dialog.setWindowTitle("固定參數")

    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    controls = {}

    for column in parameter_columns(frame):
        key = column.removeprefix("param:")
        combo = QComboBox()
        combo.addItem("不固定", None)

        values = frame[column].dropna().unique()

        try:
            values = sorted(values, key=float)
        except (ValueError, TypeError):
            values = sorted(values, key=str)

        for value in values:
            value = (
                value.item()
                if hasattr(value, "item")
                else value
            )
            combo.addItem(str(value), value)

        if key in current:
            index = combo.findData(current[key])
            if index >= 0:
                combo.setCurrentIndex(index)

        form.addRow(key, combo)
        controls[key] = combo

    layout.addLayout(form)

    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok
        | QDialogButtonBox.StandardButton.Cancel
    )

    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)

    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None

    return {
        key: combo.currentData()
        for key, combo in controls.items()
        if combo.currentData() is not None
    }
