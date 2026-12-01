"""Lazy single-result performance charts; no calculation until shown."""
from frontend.charts.interactive_canvas import InteractiveCanvas
import numpy as np
import pandas as pd
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QSpinBox
from backend.backtest.benchmark_analysis import daily_equity, daily_benchmark

class PerformanceCharts(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = None
        self._canvas = None
        self._dirty = True
        self._layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.kind = QComboBox()
        for name in ("累積報酬與 Buy and Hold", "超額報酬", "月報酬熱圖", "年度報酬", "日報酬分布", "滾動年化波動率", "滾動夏普", "回撤", "交易報酬分布", "逐筆交易損益", "資金使用率"):
            self.kind.addItem(name)
        row.addWidget(self.kind, 1)
        row.addWidget(QLabel("滾動觀察日數"))
        self.window_size = QSpinBox()
        self.window_size.setRange(2, 1000)
        self.window_size.setValue(60)
        row.addWidget(self.window_size)
        self._layout.addLayout(row)
        self.info = QLabel("尚無完整資產曲線")
        self.info.setWordWrap(True)
        self._layout.addWidget(self.info)
        self.kind.currentIndexChanged.connect(self.invalidate)
        self.window_size.valueChanged.connect(self.invalidate)

    def set_result(self, equity, initial, advanced, benchmark):
        self._data = None if equity is None else (equity, float(initial), advanced, benchmark)
        self.invalidate()

    def invalidate(self, *_):
        self._dirty = True
        self.draw_if_visible()

    def showEvent(self, event):
        super().showEvent(event)
        self.draw_if_visible()

    def draw_if_visible(self):
        if not self.isVisible() or not self._dirty:
            return
        self._dirty = False
        if self._data is None:
            self.info.setText("摘要模式或未載入完整曲線，不生成虛構資料。")
            if self._canvas is not None:
                self.figure.clear()
                self._canvas.draw_idle()
            return
        try:
            self._draw()
        except Exception as exc:
            self.info.setText("圖表無法顯示：" + str(exc))
            if self._canvas is not None:
                self.figure.clear()
                self._canvas.draw_idle()

    def _draw(self):
        if self._canvas is None:
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
            self.figure = Figure(layout="constrained")
            self._canvas = InteractiveCanvas(self.figure)
            self._layout.addWidget(NavigationToolbar2QT(self._canvas, self))
            self._layout.addWidget(self._canvas, 1)
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        equity, initial, advanced, benchmark = self._data
        daily = daily_equity(equity)
        returns = daily.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan).dropna()
        kind = self.kind.currentIndex()
        window = self.window_size.value()
        self.info.setText("依實際觀察日計算；缺漏不補值。")
        if kind in (0, 1):
            if benchmark is not None and not benchmark.empty:
                aligned = pd.concat([daily.rename("Strategy"), daily_benchmark(benchmark).rename("Benchmark")], axis=1, join="inner").dropna()
                if len(aligned) and (aligned.iloc[0] > 0).all():
                    cumulative = (aligned / initial - 1) * 100
                    if kind == 0:
                        ax.plot(cumulative.index, cumulative["Strategy"], label="Strategy")
                        ax.plot(cumulative.index, cumulative["Benchmark"], label="Buy and Hold")
                        ax.legend()
                    else:
                        ax.plot(cumulative.index, cumulative["Strategy"] - cumulative["Benchmark"])
                    self.info.setText("使用共同估值日；兩條曲線以初始資金為基準。")
                elif kind == 1:
                    self.info.setText("無共同估值日")
                else:
                    ax.plot(daily.index, (daily / initial - 1) * 100)
            elif kind == 0:
                ax.plot(daily.index, (daily / initial - 1) * 100)
                self.info.setText("個股基準資料未保存，僅顯示策略。")
            else:
                self.info.setText("個股基準資料未保存")
            ax.set_ylabel("Return (%)")
        elif kind in (2, 3):
            period = daily.index.to_period("M" if kind == 2 else "Y")
            ends = daily.groupby(period).last()
            changes = ends.pct_change(fill_method=None)
            if len(changes):
                changes.iloc[0] = ends.iloc[0] / initial - 1
            changes *= 100
            if kind == 2:
                table = pd.DataFrame({"year": changes.index.year, "month": changes.index.month, "value": changes.to_numpy()}).pivot(index="year", columns="month", values="value").reindex(columns=range(1, 13))
                image = ax.imshow(table.to_numpy(), aspect="auto", cmap="RdYlGn_r")
                ax.set_xticks(range(12), list(range(1, 13)))
                ax.set_yticks(range(len(table)), table.index)
                self.figure.colorbar(image, ax=ax, label="Return (%)")
            else:
                ax.bar(changes.index.astype(str), changes.to_numpy())
                ax.set_ylabel("Return (%)")
            self.info.setText("首末不完整期間按實際觀察值，不另年化。")
        elif kind == 4:
            ax.hist(returns * 100, bins="auto")
            ax.set_xlabel("Daily return (%)")
        elif kind in (5, 6):
            rolling = returns.rolling(window)
            sd = rolling.std(ddof=1)
            series = sd * np.sqrt(252) * 100 if kind == 5 else rolling.mean() / sd.replace(0, np.nan) * np.sqrt(252)
            ax.plot(series.index, series)
            ax.set_ylabel("Volatility (%)" if kind == 5 else "Sharpe (rf=0)")
        elif kind == 7:
            peak = daily.cummax().clip(lower=initial)
            ax.plot(daily.index, (daily / peak - 1) * 100)
            if benchmark is not None and not benchmark.empty:
                hold = daily_benchmark(benchmark)
                ax.plot(hold.index, (hold / hold.cummax().clip(lower=initial)-1)*100, label="Buy and Hold")
                ax.lines[0].set_label("Strategy")
                ax.legend()
            ax.set_ylabel("Drawdown (%)")
        elif kind in (8, 9):
            trades = advanced.get("closed_trades", [])
            values = [float(t["return_pct" if kind == 8 else "profit"]) for t in trades]
            if not values:
                self.info.setText("無已完成交易")
            elif kind == 8:
                ax.hist(values, bins="auto")
                ax.set_xlabel("Trade return (%)")
            else:
                ax.bar(np.arange(1, len(values)+1), values)
                ax.set_xlabel("Closed trade")
                ax.set_ylabel("Profit")
        elif kind == 10:
            if "cash" not in equity:
                self.info.setText("無現金明細")
            else:
                cash = pd.to_numeric(equity["cash"]).to_numpy(dtype=float)
                nav = pd.to_numeric(equity["equity"]).to_numpy(dtype=float)
                use = np.divide(cash, nav, out=np.full(len(nav), np.nan), where=nav > 0)
                ax.plot(pd.to_datetime(equity["as_of"], utc=True), (1 - use) * 100)
                ax.set_ylabel("Invested (%)")
        ax.grid(alpha=.2)
        self._canvas.draw_idle()
