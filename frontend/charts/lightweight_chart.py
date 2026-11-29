"""Calendar-validated market chart for completed backtests."""

from __future__ import annotations

import json
import math

import pandas as pd
from frontend.components.ui_common import UP, DOWN

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

class MarketChart(QWidget):
    """Daily candlestick chart with execution markers and navigation."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumHeight(420)

        self._chart = None
        self._dates = []
        self._fill_dates = []
        self._view_mode = "all"
        self._generation = 0

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(6)

        controls = QHBoxLayout()

        self.show_all_button = QPushButton("顯示全部")
        self.first_fill_button = QPushButton("首筆成交")
        self.last_fill_button = QPushButton("末筆成交")

        self.show_all_button.clicked.connect(
            lambda: self._select_view("all")
        )
        self.first_fill_button.clicked.connect(
            lambda: self._select_view("first")
        )
        self.last_fill_button.clicked.connect(
            lambda: self._select_view("last")
        )

        controls.addWidget(self.show_all_button)
        controls.addWidget(self.first_fill_button)
        controls.addWidget(self.last_fill_button)
        controls.addStretch(1)

        self._layout.addLayout(controls)

        self._message = QLabel("尚無已驗證的行情資料。")
        self._message.setWordWrap(True)
        self._layout.addWidget(self._message)

        self._update_buttons()

    def _update_buttons(self):
        has_chart = (
            self._chart is not None
            and bool(self._dates)
        )

        self.show_all_button.setEnabled(has_chart)

        has_fills = has_chart and bool(self._fill_dates)

        self.first_fill_button.setEnabled(has_fills)
        self.last_fill_button.setEnabled(has_fills)

    @staticmethod
    def _chart_time(day):
        """Use UTC midnight for the chart's daily time axis."""
        return pd.Timestamp(day, tz="UTC").to_pydatetime()

    def clear_chart(self):
        """Reset chart state without discarding its Qt widget."""
        self._generation += 1

        self._dates = []
        self._fill_dates = []
        self._view_mode = "all"

        if self._chart is not None:
            try:
                self._chart.run_script(
                    """
                    ;(() => {
                        const state = window.__btFillTooltip;

                        if (state) {
                            try {
                                state.chart.unsubscribeCrosshairMove(
                                    state.handler
                                );
                            } catch (error) {
                                console.warn(
                                    "Tooltip cleanup:",
                                    error
                                );
                            }

                            if (state.element) {
                                state.element.remove();
                            }

                            delete window.__btFillTooltip;
                        }
                    })();
                    """
                )

                self._chart.clear_markers()

            except Exception:
                pass

            self._chart.get_webview().hide()

        self._message.setText("尚無已驗證的行情資料。")
        self._message.show()

        self._update_buttons()

    def _select_view(self, mode):
        if mode not in ("all", "first", "last"):
            return

        self._view_mode = mode
        self.refresh_view()

    def refresh_view(self):
        """Apply the selected view after the tab becomes visible."""
        if self._chart is None or not self._dates:
            return

        generation = self._generation

        def apply():
            if generation != self._generation:
                return

            if not self.isVisible():
                return

            webview = self._chart.get_webview()

            if not webview.isVisible() or webview.width() < 100:
                return

            try:
                if self._view_mode == "all":
                    self._chart.fit()
                    return

                if not self._fill_dates:
                    self._chart.fit()
                    return

                selected_day = (
                    self._fill_dates[0]
                    if self._view_mode == "first"
                    else self._fill_dates[-1]
                )

                index = self._dates.index(selected_day)

                # Show approximately 25 nearby trading sessions.
                start_index = max(0, index - 12)
                end_index = min(
                    len(self._dates) - 1,
                    index + 12,
                )

                if end_index <= start_index:
                    self._chart.fit()
                    return

                self._chart.set_visible_range(
                    self._chart_time(self._dates[start_index]),
                    self._chart_time(self._dates[end_index]),
                )

            except Exception as exc:
                self._message.setText(
                    "調整圖表範圍失敗："
                    f"{type(exc).__name__}: {exc}"
                )
                self._message.show()

        QTimer.singleShot(0, apply)

    def showEvent(self, event):
        super().showEvent(event)

        # A chart loaded while its tab is hidden may not yet
        # have a valid WebEngine viewport size.
        QTimer.singleShot(0, self.refresh_view)
        QTimer.singleShot(150, self.refresh_view)

    def _install_fill_tooltip(self, entries):
        """Install a proximity-based fill tooltip inside the chart."""

        if self._chart is None:
            return

        chart_id = self._chart.id

        payload = json.dumps(
            entries,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        script = """
        ;(() => {
            const chartObject = CHART_OBJECT;
            const entries = FILL_ENTRIES;

            if (!chartObject || !chartObject.chart ||
                !chartObject.series) {
                return;
            }

            const previous = window.__btFillTooltip;

            if (previous) {
                try {
                    previous.chart.unsubscribeCrosshairMove(
                        previous.handler
                    );
                } catch (error) {
                    console.warn("Tooltip replacement:", error);
                }

                if (previous.element) {
                    previous.element.remove();
                }
            }

            const tooltip = document.createElement("div");

            tooltip.style.position = "fixed";
            tooltip.style.zIndex = "2147483647";
            tooltip.style.display = "none";
            tooltip.style.pointerEvents = "none";
            tooltip.style.maxWidth = "340px";
            tooltip.style.padding = "10px 12px";
            tooltip.style.borderRadius = "7px";
            tooltip.style.background = "rgba(24, 28, 35, 0.96)";
            tooltip.style.color = "#f1f3f5";
            tooltip.style.border = "1px solid #56606d";
            tooltip.style.boxShadow =
                "0 4px 16px rgba(0, 0, 0, 0.35)";
            tooltip.style.fontSize = "12px";
            tooltip.style.lineHeight = "1.6";
            tooltip.style.whiteSpace = "pre-line";

            document.body.appendChild(tooltip);

            const groups = new Map();

            for (const entry of entries) {
                if (!groups.has(entry.time)) {
                    groups.set(entry.time, []);
                }

                groups.get(entry.time).push(entry);
            }

            function hide() {
                tooltip.style.display = "none";
            }

            function handler(param) {
                if (!param || !param.point ||
                    !Number.isFinite(param.point.x) ||
                    !Number.isFinite(param.point.y)) {
                    hide();
                    return;
                }

                const timeScale = chartObject.chart.timeScale();
                let closest = null;
                let closestDistance = Infinity;

                for (const [time, fills] of groups) {
                    const x = timeScale.timeToCoordinate(time);

                    if (x === null || !Number.isFinite(x)) {
                        continue;
                    }

                    if (Math.abs(param.point.x - x) > 12) {
                        continue;
                    }

                    for (const fill of fills) {
                        const priceY =
                            chartObject.series.priceToCoordinate(
                                fill.anchorPrice
                            );

                        if (priceY === null ||
                            !Number.isFinite(priceY)) {
                            continue;
                        }

                        const isBuy = fill.action === "BUY";

                        // Markers are drawn outside the candle
                        // extrema. Use a bounded area around
                        // their expected arrow position.
                        const arrowY = priceY + (
                            isBuy ? 23 : -23
                        );

                        const dx = Math.abs(param.point.x - x);
                        const dy = Math.abs(param.point.y - arrowY);

                        if (dy > 32) {
                            continue;
                        }

                        const distance = dx * dx + dy * dy;

                        if (distance < closestDistance) {
                            closestDistance = distance;
                            closest = {
                                time: time,
                                fills: fills
                            };
                        }
                    }
                }

                if (!closest) {
                    hide();
                    return;
                }

                const lines = [];

                for (const fill of closest.fills) {
                    const direction =
                        fill.action === "BUY" ? "買進" : "賣出";

                    lines.push(
                        direction + " · " + fill.instrument
                    );
                    lines.push(
                        "成交日期：" + fill.day
                    );
                    lines.push(
                        "成交時間：" + fill.filledAt
                    );
                    lines.push(
                        "成交價格：" + fill.price
                    );
                    lines.push(
                        "成交數量：" + fill.quantity + " 股"
                    );
                    lines.push(
                        "手續費：" + fill.fee
                    );
                    lines.push(
                        "交易稅：" + fill.tax
                    );
                    lines.push("");
                }

                tooltip.textContent =
                    lines.join("\\n").trimEnd();

                tooltip.style.display = "block";

                const chartElement =
                    document.querySelector(
                        ".tv-lightweight-charts"
                    );

                if (!chartElement) {
                    hide();
                    return;
                }

                const rect =
                    chartElement.getBoundingClientRect();

                const viewportWidth =
                    document.documentElement.clientWidth;
                const viewportHeight =
                    document.documentElement.clientHeight;

                let left =
                    rect.left + param.point.x + 18;
                let top =
                    rect.top + param.point.y + 12;

                const width = tooltip.offsetWidth;
                const height = tooltip.offsetHeight;

                if (left + width + 8 > viewportWidth) {
                    left =
                        rect.left + param.point.x -
                        width - 18;
                }

                if (top + height + 8 > viewportHeight) {
                    top =
                        rect.top + param.point.y -
                        height - 12;
                }

                tooltip.style.left =
                    Math.max(8, left) + "px";
                tooltip.style.top =
                    Math.max(8, top) + "px";
            }

            chartObject.chart.subscribeCrosshairMove(
                handler
            );

            window.__btFillTooltip = {
                chart: chartObject.chart,
                handler: handler,
                element: tooltip
            };
        })();
        """

        script = script.replace(
            "CHART_OBJECT",
            chart_id,
        ).replace(
            "FILL_ENTRIES",
            payload,
        )

        self._chart.run_script(script)

    def set_market(self, frame, fills, source_mode):
        self.clear_chart()

        if source_mode not in ("sqlite", "yfinance"):
            self._message.setText(
                "此行情來源尚未具備圖表所需的"
                "已驗證交易日期與開盤時間資料。"
            )
            return

        try:
            columns = [
                "trading_date",
                "open_at",
                "open",
                "high",
                "low",
                "close",
                "volume",
            ]

            if not all(
                column in frame.columns
                for column in columns
            ):
                raise ValueError(
                    "缺少交易日期或 OHLCV 欄位"
                )

            data = frame[columns].copy()

            data["trading_date"] = pd.to_datetime(
                data["trading_date"],
                errors="raise",
            ).dt.strftime("%Y-%m-%d")

            opening = pd.to_datetime(
                data["open_at"],
                utc=True,
                errors="raise",
            )

            opening_dates = (
                opening.dt.tz_convert("Asia/Taipei")
                .dt.strftime("%Y-%m-%d")
            )

            if not opening_dates.equals(data["trading_date"]):
                raise ValueError(
                    "交易日期與交易日曆開盤時間不一致"
                )

            if (
                data["trading_date"].duplicated().any()
                or not data["trading_date"].is_monotonic_increasing
            ):
                raise ValueError(
                    "交易日期重複或未依序排列"
                )

            for column in (
                "open",
                "high",
                "low",
                "close",
                "volume",
            ):
                data[column] = pd.to_numeric(
                    data[column],
                    errors="raise",
                )

                if not data[column].map(math.isfinite).all():
                    raise ValueError(
                        f"{column} 含無效值"
                    )

            if (
                (data[["open", "high", "low", "close"]] <= 0)
                .any().any()
                or (data["volume"] < 0).any()
                or (
                    data["high"]
                    < data[
                        ["open", "low", "close"]
                    ].max(axis=1)
                ).any()
                or (
                    data["low"]
                    > data[
                        ["open", "high", "close"]
                    ].min(axis=1)
                ).any()
            ):
                raise ValueError(
                    "OHLCV 行情值不合理"
                )

            dates = list(data["trading_date"])
            date_set = set(dates)

            openings = dict(
                zip(data["trading_date"], opening)
            )

            markers = []

            for fill in sorted(
                fills,
                key=lambda item: item.filled_at,
            ):
                filled_at = pd.Timestamp(
                    fill.filled_at
                )

                if (
                    filled_at.tzinfo is None
                    or filled_at.utcoffset() is None
                ):
                    raise ValueError(
                        "成交時間缺少時區"
                    )

                day = (
                    filled_at.tz_convert("Asia/Taipei")
                    .strftime("%Y-%m-%d")
                )

                if day not in date_set:
                    raise ValueError(
                        f"成交日期 {day} 不在已驗證行情中"
                    )

                if (
                    filled_at.tz_convert("UTC")
                    != openings[day]
                ):
                    raise ValueError(
                        f"成交時間與 {day} 的交易日曆"
                        "開盤時間不一致"
                    )

                action = fill.action.value.upper()

                if action not in ("BUY", "SELL"):
                    raise ValueError(
                        f"未知成交方向：{action}"
                    )

                markers.append(
                    (day, action, fill)
                )

            if self._chart is None:
                try:
                    from lightweight_charts.widgets import QtChart
                except ImportError as exc:
                    raise RuntimeError(
                        "需要安裝 lightweight-charts 2.1 "
                        "及其依賴；原有績效圖仍可使用"
                    ) from exc

                self._chart = QtChart(self)
                self._chart.candle_style(up_color=UP, down_color=DOWN,
                    border_up_color=UP, border_down_color=DOWN,
                    wick_up_color=UP, wick_down_color=DOWN)
                self._chart.volume_config(up_color=UP, down_color=DOWN)

                webview = self._chart.get_webview()
                webview.setMinimumHeight(340)
                webview.setSizePolicy(
                    QSizePolicy.Policy.Expanding,
                    QSizePolicy.Policy.Expanding,
                )

                self._layout.addWidget(
                    webview,
                    1,
                )

            chart_data = data.rename(
                columns={"trading_date": "time"}
            )[
                [
                    "time",
                    "open",
                    "high",
                    "low",
                    "close",
                    "volume",
                ]
            ].copy()

            # lightweight-charts 2.1 expects nanosecond-based
            # pandas datetime integers during time conversion.
            chart_data["time"] = pd.to_datetime(
                chart_data["time"],
                format="%Y-%m-%d",
                errors="raise",
            ).astype("datetime64[ns]")

            self._chart.set(chart_data)

            self._dates = dates
            self._fill_dates = sorted({
                day
                for day, _, _ in markers
            })

            tooltip_entries = []

            price_by_day = {
                row.trading_date: (
                    float(row.high),
                    float(row.low),
                )
                for row in data.itertuples(index=False)
            }

            for day, action, fill in markers:
                self._chart.marker(
                    time=self._chart_time(day),
                    position=(
                        "below"
                        if action == "BUY"
                        else "above"
                    ),
                    shape=(
                        "arrow_up"
                        if action == "BUY"
                        else "arrow_down"
                    ),
                    color=(
                        UP
                        if action == "BUY"
                        else DOWN
                    ),
                    text="",
                )

                high, low = price_by_day[day]

                tooltip_entries.append({
                    "time": int(
                        pd.Timestamp(
                            day,
                            tz="UTC",
                        ).timestamp()
                    ),
                    "day": day,
                    "action": action,
                    "instrument": str(fill.instrument_id),
                    "price": str(fill.price),
                    "quantity": str(fill.quantity),
                    "fee": str(fill.fee),
                    "tax": str(fill.tax),
                    "filledAt": (
                        pd.Timestamp(fill.filled_at)
                        .tz_convert("Asia/Taipei")
                        .strftime("%Y-%m-%d %H:%M:%S")
                    ),
                    "anchorPrice": (
                        low if action == "BUY" else high
                    ),
                })

            if tooltip_entries:
                self._install_fill_tooltip(
                    tooltip_entries
                )

            self._chart.get_webview().show()

            self._message.hide()
            self._update_buttons()

            # The user may still be on another results tab.
            # Refresh when this chart becomes visible.
            self.refresh_view()

        except Exception as exc:
            self._dates = []
            self._fill_dates = []

            if self._chart is not None:
                self._chart.get_webview().hide()

            self._message.setText(
                "行情圖無法顯示："
                f"{type(exc).__name__}: {exc}"
            )
            self._message.show()

            self._update_buttons()
