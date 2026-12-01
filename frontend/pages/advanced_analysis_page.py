
"""Basic parameter and performance visualization."""

import json
from pathlib import Path

from frontend.charts.interactive_canvas import InteractiveCanvas
import numpy as np
import pandas as pd

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QLineEdit,
    QFileDialog,
    QTabWidget,
    QSpinBox,
)

from backend.research.batch_research_result import METRICS
from frontend.components.research_views import (
    read_results, choose_files, choose_directory,
    CompositionView, LayerHeatmapView,
    choose_fixed_parameters,
)


class AdvancedAnalysisPage(QWidget):

    def __init__(self, settings, parent=None):
        super().__init__(parent)

        self.settings = settings
        self.data = pd.DataFrame()
        self.raw_data = pd.DataFrame()
        self.canvas = None
        self.figure = None
        self.toolbar = None

        root = QVBoxLayout(self)

        self.chart_tabs = QTabWidget()
        self.chart_tabs.setTabsClosable(True)
        self.chart_tabs.setMovable(False)
        self.chart_tabs.tabCloseRequested.connect(
            self._close_chart_tab
        )
        self.chart_tabs.currentChanged.connect(
            self._activate_chart_tab
        )

        root.addWidget(self.chart_tabs)

        self.settings_tab = QWidget()
        layout = QVBoxLayout(self.settings_tab)

        self.chart_tabs.addTab(
            self.settings_tab, "分析設定"
        )

        from PySide6.QtWidgets import QTabBar

        self.chart_tabs.tabBar().setTabButton(
            0, QTabBar.ButtonPosition.RightSide, None
        )
        self.chart_tabs.tabBar().setTabButton(
            0, QTabBar.ButtonPosition.LeftSide, None
        )

        self._chart_counter = 0

        actions = QHBoxLayout()

        for title, callback in (
            ("載入批次結果", self.load_results),
            ("載入資料夾", self.load_folder),
            ("追加 CSV", self.append_results),
            ("清除資料", self.clear_results),
            ("繪製圖表", self.draw),
            ("匯出圖表", self.save_figure),
        ):
            button = QPushButton(title)
            button.clicked.connect(callback)
            actions.addWidget(button)

        layout.addLayout(actions)

        self.info = QLabel("尚未載入批次結果")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)

        form = QFormLayout()

        self.chart_type = QComboBox()

        for title, value in (
            ("熱力圖", "heatmap"),
            ("分層熱力圖", "layer_heatmap"),
            ("參數成分圖", "composition"),
            ("直方圖", "histogram"),
            ("散布圖", "scatter"),
        ):
            self.chart_type.addItem(title, value)

        self.run = QComboBox()
        self.strategy = QComboBox()
        self.stock = QComboBox()
        self.backend = QComboBox()

        self.x_axis = QComboBox()
        self.y_axis = QComboBox()
        self.performance_metric = QComboBox()

        self.aggregation = QComboBox()

        for title, value in (
            ("中位數", "median"),
            ("平均數", "mean"),
            ("最大值", "max"),
            ("最小值", "min"),
        ):
            self.aggregation.addItem(title, value)

        self.fixed = QLineEdit()
        self.fixed.setPlaceholderText(
            'JSON，例如 {"quantity":1000,"d_period":3}'
        )

        for title, widget in (
            ("圖表類型", self.chart_type),
            ("批次", self.run),
            ("策略", self.strategy),
            ("股票", self.stock),
            ("運算後端", self.backend),
            ("X 軸", self.x_axis),
            ("Y 軸（熱力圖）", self.y_axis),
            ("績效指標", self.performance_metric),
            ("熱力圖彙整方式", self.aggregation),
            ("固定參數", self.fixed),
        ):
            form.addRow(title, widget)

        self.layer_axis = QComboBox()

        self.color_mode = QComboBox()
        self.color_mode.addItem("數值色階", "value")
        self.color_mode.addItem("排名色階", "rank")

        self.sort_order = QComboBox()
        self.sort_order.addItem("由高至低", False)
        self.sort_order.addItem("由低至高", True)

        self.display_range = QComboBox()
        self.display_range.addItem("全部", "all")
        self.display_range.addItem("前 N 組", "count")
        self.display_range.addItem("前 N%", "percent")

        self.range_value = QSpinBox()
        self.range_value.setRange(1, 1000000)
        self.range_value.setValue(100)

        self.display_range.currentIndexChanged.connect(
            self._update_chart_controls
        )

        fixed_button = QPushButton("選擇固定參數")
        fixed_button.clicked.connect(self._choose_fixed)

        form.addRow("分層維度", self.layer_axis)
        form.addRow("參數色階", self.color_mode)
        form.addRow("排序方向", self.sort_order)
        form.addRow("成分圖顯示範圍", self.display_range)
        form.addRow("N／百分比", self.range_value)
        form.addRow(fixed_button)

        layout.addLayout(form)

        layout.addStretch(1)

        self.strategy.currentIndexChanged.connect(
            self._update_axes
        )

        self.chart_type.currentIndexChanged.connect(
            self._update_chart_controls
        )

        self._update_chart_controls()

    @staticmethod
    def _choices(combo, values, all_value=True):
        previous = combo.currentData()

        blocked = combo.blockSignals(True)

        try:
            combo.clear()

            if all_value:
                combo.addItem("全部", None)

            for value in values:
                combo.addItem(str(value), str(value))

            index = combo.findData(previous)

            if index >= 0:
                combo.setCurrentIndex(index)
        finally:
            combo.blockSignals(blocked)

    def load_results(self):
        paths = choose_files(self.settings, self)
        if paths:
            self.load_paths(paths)

    def load_folder(self):
        paths = choose_directory(self.settings, self)
        if paths:
            self.load_paths(paths)

    def append_results(self):
        paths = choose_files(self.settings, self)
        if paths:
            self.load_paths(paths, append=True)

    def clear_results(self):
        self.raw_data = pd.DataFrame()
        self.data = pd.DataFrame()

        for combo in (
            self.run, self.strategy, self.stock,
            self.backend, self.x_axis, self.y_axis,
            self.layer_axis,
        ):
            combo.clear()

        self.info.setText("已清除資料；既有圖表保留")

    def load_paths(self, paths, append=False):
        try:
            frame, duplicates, errors = read_results(
                paths,
                self.raw_data if append else None,
            )

            self.set_results(frame)

            self.info.setText(
                f"載入 {len(frame):,} 組；"
                f"成功 {len(self.data):,} 組；"
                f"重複跳過 {duplicates:,} 組；"
                f"失敗檔案 {len(errors)} 份"
            )

            self.info.setToolTip("\n".join(errors))

        except Exception as exc:
            self.info.setText(str(exc))

    def set_results(self, frame):
        self.raw_data = frame

        self.data = frame.loc[
            frame["status"].eq("completed")
        ].copy()

        for widget, column, include_all in (
            (self.run, "run_id", True),
            (self.strategy, "strategy", False),
            (self.stock, "instrument", True),
            (self.backend, "backend", True),
        ):
            self._choices(
                widget,
                sorted(self.data[column].dropna().unique()),
                include_all,
            )

        self._choices(self.performance_metric, METRICS, False)
        self._update_axes()

        self.info.setText(
            f"已載入 {len(self.data):,} 組成功結果"
        )

    def _choose_fixed(self):
        try:
            frame = self.data.loc[
                self.data["strategy"].eq(
                    self.strategy.currentData()
                )
            ]

            current = json.loads(
                self.fixed.text() or "{}"
            )

            value = choose_fixed_parameters(
                self, frame, current
            )

            if value is not None:
                self.fixed.setText(
                    json.dumps(value, ensure_ascii=False)
                )

        except Exception as exc:
            self.info.setText(str(exc))


    def _update_axes(self, *_args):
        if self.data.empty:
            return

        frame = self.data.loc[
            self.data["strategy"].eq(
                self.strategy.currentData()
            )
        ]

        axes = [
            column for column in frame.columns
            if column.startswith("param:")
            and frame[column].notna().any()
        ]

        self._choices(self.x_axis, axes, False)
        self._choices(self.y_axis, axes, False)
        self._choices(self.layer_axis, axes, False)

        if len(axes) > 2:
            self.layer_axis.setCurrentIndex(2)

        if (
            len(axes) > 1
            and self.x_axis.currentData()
            == self.y_axis.currentData()
        ):
            self.y_axis.setCurrentIndex(1)

    def _update_chart_controls(self, *_args):
        kind = self.chart_type.currentData()

        heatmap = kind in (
            "heatmap", "layer_heatmap"
        )

        composition = kind == "composition"

        self.x_axis.setEnabled(
            heatmap or kind == "scatter"
        )

        self.y_axis.setEnabled(heatmap)
        self.aggregation.setEnabled(heatmap)

        self.layer_axis.setEnabled(
            kind == "layer_heatmap"
        )

        self.color_mode.setEnabled(composition)
        self.sort_order.setEnabled(composition)
        self.display_range.setEnabled(composition)

        scope = self.display_range.currentData()

        self.range_value.setMaximum(
            100 if scope == "percent" else 1000000
        )

        self.range_value.setEnabled(
            composition and scope != "all"
        )


    def _filtered(self):
        frame = self.data

        for widget, column in (
            (self.run, "run_id"),
            (self.strategy, "strategy"),
            (self.stock, "instrument"),
            (self.backend, "backend"),
        ):
            value = widget.currentData()

            if value is not None:
                frame = frame.loc[
                    frame[column].eq(value)
                ]

        if self.fixed.text().strip():
            fixed = json.loads(self.fixed.text())

            if not isinstance(fixed, dict):
                raise ValueError("固定參數必須為 JSON 物件。")

            for key, value in fixed.items():
                column = "param:" + key

                if column not in frame.columns:
                    raise ValueError(f"未知參數：{key}")

                try:
                    numeric = float(value)
                except (ValueError, TypeError):
                    mask = (
                        frame[column].astype(str)
                        == str(value)
                    )
                else:
                    mask = pd.to_numeric(
                        frame[column],
                        errors="coerce",
                    ).eq(numeric)

                frame = frame.loc[mask]

        if frame.empty:
            raise ValueError("篩選後沒有可用資料。")

        return frame


    def _close_chart_tab(self, index):
        if index <= 0:
            return

        widget = self.chart_tabs.widget(index)

        self.chart_tabs.removeTab(index)

        if widget is not None:
            widget.deleteLater()

        self._activate_chart_tab(
            self.chart_tabs.currentIndex()
        )

    def _activate_chart_tab(self, index):
        widget = self.chart_tabs.widget(index)

        self.figure = getattr(widget, "figure", None)
        self.canvas = getattr(widget, "canvas", None)
        self.toolbar = getattr(widget, "toolbar", None)

    def _ensure_canvas(self):
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_qtagg import (
            FigureCanvasQTAgg,
            NavigationToolbar2QT,
        )

        host = QWidget()
        layout = QVBoxLayout(host)

        host.figure = Figure(
            constrained_layout=True
        )

        host.canvas = InteractiveCanvas(host.figure)
        host.toolbar = NavigationToolbar2QT(
            host.canvas, host
        )

        layout.addWidget(host.toolbar)
        layout.addWidget(host.canvas, 1)

        self._chart_counter += 1

        name = (
            f"{self.chart_type.currentText()} "
            f"{self._chart_counter}"
        )

        index = self.chart_tabs.addTab(host, name)

        self.chart_tabs.setCurrentIndex(index)
        self._activate_chart_tab(index)

    def draw(self):
        try:
            if self.data.empty:
                raise ValueError("請先載入回測結果。")

            frame = self._filtered()

            metric = self.performance_metric.currentData()
            kind = self.chart_type.currentData()

            x = self.x_axis.currentData()
            y = self.y_axis.currentData()

            if kind == "composition":
                reference = self.data.loc[
                    self.data["strategy"].eq(
                        self.strategy.currentData()
                    )
                ]

                ascending = self.sort_order.currentData()

                frame = frame.loc[
                    frame[metric].notna()
                ].sort_values(
                    metric,
                    ascending=ascending,
                    kind="stable",
                )

                scope = self.display_range.currentData()

                if scope == "count":
                    frame = frame.head(
                        self.range_value.value()
                    )

                elif scope == "percent":
                    frame = frame.head(max(
                        1, int(np.ceil(
                            len(frame)
                            * self.range_value.value()
                            / 100
                        ))
                    ))

                host = CompositionView(
                    frame, reference, metric,
                    ascending,
                    self.color_mode.currentData(),
                )

                self._add_custom_chart(host)
                return

            if kind == "layer_heatmap":
                host = LayerHeatmapView(
                    frame, x, y,
                    self.layer_axis.currentData(),
                    metric,
                    self.aggregation.currentData(),
                )

                self._add_custom_chart(host)
                return

            columns = [metric]

            if kind in ("heatmap", "scatter"):
                if x is None:
                    raise ValueError("請選擇 X 軸。")
                columns.append(x)

            if kind == "heatmap":
                if y is None or x == y:
                    raise ValueError("熱力圖必須使用兩個不同參數。")
                columns.append(y)

            plot = frame[columns].copy()

            for column in columns:
                plot[column] = pd.to_numeric(
                    plot[column], errors="coerce"
                )

            plot = plot.replace(
                [np.inf, -np.inf], np.nan
            ).dropna()

            if plot.empty:
                raise ValueError("沒有有效的數值資料。")

            self._ensure_canvas()
            self.figure.clear()
            ax = self.figure.add_subplot(111)

            if kind == "heatmap":
                method = self.aggregation.currentData()

                matrix = plot.pivot_table(
                    index=y,
                    columns=x,
                    values=metric,
                    aggfunc=method,
                ).sort_index().sort_index(axis=1)

                counts = plot.pivot_table(
                    index=y,
                    columns=x,
                    values=metric,
                    aggfunc="count",
                ).reindex(
                    index=matrix.index,
                    columns=matrix.columns,
                )

                values = np.ma.masked_invalid(
                    matrix.to_numpy(dtype=float)
                )

                image = ax.imshow(
                    values,
                    origin="lower",
                    aspect="auto",
                    interpolation="nearest",
                    cmap="RdYlGn_r",
                )

                def tick_positions(size, pixels):
                    capacity = max(2, int(pixels / 28))
                    step = max(
                        1, int(np.ceil(size / capacity))
                    )

                    positions = list(range(0, size, step))

                    if positions[-1] != size - 1:
                        positions.append(size - 1)

                    return positions

                xticks = tick_positions(
                    len(matrix.columns),
                    self.canvas.width(),
                )

                yticks = tick_positions(
                    len(matrix.index),
                    self.canvas.height(),
                )

                ax.set_xticks(
                    xticks,
                    [str(matrix.columns[i]) for i in xticks],
                    rotation=45,
                    ha="right",
                )

                ax.set_yticks(
                    yticks,
                    [str(matrix.index[i]) for i in yticks],
                )

                ax.set_xlabel(x.removeprefix("param:"))
                ax.set_ylabel(y.removeprefix("param:"))

                self.figure.colorbar(
                    image, ax=ax, label=metric
                )

                ax.set_title(
                    f"{metric} | {method}"
                )

                def coordinate(xpos, ypos):
                    i = int(round(xpos))
                    j = int(round(ypos))

                    if (
                        0 <= i < len(matrix.columns)
                        and 0 <= j < len(matrix.index)
                    ):
                        return (
                            f"x={matrix.columns[i]}, "
                            f"y={matrix.index[j]}, "
                            f"value={matrix.iloc[j,i]:.6g}, "
                            f"n={counts.iloc[j,i]:.0f}"
                        )

                    return ""

                ax.format_coord = coordinate

            elif kind == "histogram":
                ax.hist(
                    plot[metric].to_numpy(),
                    bins="auto",
                )
                ax.set_xlabel(metric)
                ax.set_ylabel("Frequency")
                ax.set_title("Performance distribution")

            else:
                ax.scatter(
                    plot[x],
                    plot[metric],
                    s=8,
                    alpha=0.35,
                    rasterized=True,
                )
                ax.set_xlabel(x.removeprefix("param:"))
                ax.set_ylabel(metric)
                ax.set_title("Parameter vs performance")

            self.canvas.draw_idle()

            self.info.setText(
                f"篩選後 {len(frame):,} 組，"
                f"有效繪圖資料 {len(plot):,} 組。"
            )

        except Exception as exc:
            self.info.setText(str(exc))

    def _add_custom_chart(self, host):
        self._chart_counter += 1

        index = self.chart_tabs.addTab(
            host,
            f"{self.chart_type.currentText()} "
            f"{self._chart_counter}",
        )

        self.chart_tabs.setCurrentIndex(index)
        self._activate_chart_tab(index)

    def save_figure(self):
        if self.figure is None:
            self.info.setText("尚無圖表可匯出。")
            return

        try:
            directory = self.settings.output_directory(
                "exports"
            )

            path, _ = QFileDialog.getSaveFileName(
                self,
                "匯出圖表",
                str(Path(directory) / "analysis.png"),
                "PNG (*.png);;PDF (*.pdf)",
            )

            if path:
                self.figure.savefig(path)
                self.info.setText(f"已匯出：{path}")

        except Exception as exc:
            self.info.setText(str(exc))
