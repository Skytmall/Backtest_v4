"""Lazy single-result performance charts; no calculation until shown."""
from frontend.components.result_format import display_name, unit_for
from frontend.charts.interactive_canvas import InteractiveCanvas
from backend.research.result_series import result_series
import numpy as np
import pandas as pd
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QSpinBox, QCheckBox
from backend.backtest.benchmark_analysis import daily_equity, daily_benchmark

class PerformanceCharts(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = None
        self._canvas = None
        self._dirty = True
        self.digits = 2; self.language="zh"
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
        self.use_lightweight=QCheckBox('Lightweight（時間序列）'); self.use_lightweight.setChecked(True)
        row.addWidget(self.use_lightweight); self.use_lightweight.toggled.connect(self.invalidate)
        self._lw=None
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
            if self._lw is not None: self._lw.hide()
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
            self._toolbar=NavigationToolbar2QT(self._canvas,self)
            self._layout.addWidget(self._toolbar)
            self._layout.addWidget(self._canvas, 1)
        self._canvas.reset_interaction()
        self._canvas.digits = self.digits
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        equity, initial, advanced, benchmark = self._data
        keys = ('cumulative','excess','monthly','annual','daily_hist','volatility','sharpe','drawdown','trade_hist','profit','invested')
        key = keys[self.kind.currentIndex()]
        data = result_series(equity,initial,advanced,benchmark,key,self.window_size.value())
        if key=="cumulative" and "holding_return_pct" in data:
            data["excess_pct"]=data["strategy_return_pct"]-data["holding_return_pct"]
        self.info.setText("依實際觀察日計算；缺漏不補值。")
        self._canvas.show(); self._toolbar.show()
        if self._lw is not None: self._lw.hide()
        if self.use_lightweight.isChecked() and key in ('cumulative','excess','volatility','sharpe','drawdown','invested') and not data.empty:
            try:
                from frontend.charts.result_lightweight import ResultLightweight
                if self._lw is None:
                    self._lw=ResultLightweight(self); self._layout.addWidget(self._lw,1)
                self._lw.set_frames([data],self.digits,self.language); self._lw.show()
                self._canvas.hide(); self._toolbar.hide(); return
            except Exception as exc:
                if self._lw is not None: self._lw.hide()
                self.info.setText('Lightweight 無法使用，改用既有圖表：'+str(exc))
        if data.empty:
            self.info.setText("未保存所需資料，無法繪製。")
        elif key == 'monthly':
            table = data.pivot(index='year',columns='month',values='return_pct').reindex(columns=range(1,13))
            image=ax.imshow(table.to_numpy(),aspect='auto',cmap='RdYlGn_r')
            ax.set_xticks(range(12), list(range(1,13)))
            ax.set_yticks(range(len(table)),table.index); ax.set_xlabel(display_name('month',self.language)); ax.set_ylabel(display_name('year',self.language))
            self.figure.colorbar(image,ax=ax,label=display_name('Return (%)',self.language))
            def cell_text(x,y):
                col,row=int(np.floor(x+.5)),int(np.floor(y+.5))
                if 0 <= row < len(table) and 0 <= col < 12:
                    v=table.iat[row,col]
                    return f'{table.index[row]}-{col+1:02d}  ' + (f'{v:.{self.digits}f}%' if pd.notna(v) else '無資料')
                return ''
            ax.format_coord=cell_text
            self.info.setText('月末淨值相較前月末；首期以初始資金計，缺月不補值。')
        elif key.endswith('_hist'):
            ax.bar(data.bin_left_pct,data['count'],width=data.bin_right_pct-data.bin_left_pct,align='edge')
            ax.set_xlabel(display_name('Return (%)',self.language)); ax.set_ylabel(display_name('Count',self.language))
        elif key in ('annual','profit'):
            ax.bar(data.iloc[:,0].astype(str) if key=='annual' else data.iloc[:,0],data.iloc[:,1])
            ax.set_xlabel(display_name('year' if key=='annual' else 'trade_no',self.language)); ax.set_ylabel(display_name('Return (%)' if key=='annual' else 'Profit',self.language))
        else:
            for name in data.columns[1:]:
                if name=='window': continue
                label=display_name(name,self.language)
                line,=ax.plot(data.iloc[:,0],data[name],label=label,color='#3978c6' if name.startswith('holding') else '#ba8b36' if name=='excess_pct' else '#cf3838')
                if key=='cumulative' and name=='excess_pct': line.set_visible(False)
            if ax.lines: ax.legend(); ax.relim(visible_only=True); ax.autoscale_view()
            ax.set_xlabel(display_name('date',self.language)); ax.set_ylabel(display_name('Sharpe' if key=='sharpe' else 'Excess (pp)' if key=='excess' else 'Return / excess' if key=='cumulative' else 'Percent (%)',self.language))
        ax.grid(alpha=.2)
        self._canvas.draw_idle()
