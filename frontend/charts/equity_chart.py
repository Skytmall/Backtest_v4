"""Lazy interactive strategy / holding equity and drawdown chart."""
import pandas as pd
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel
from backend.backtest.benchmark_analysis import daily_equity, daily_benchmark

class EquityChart(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumHeight(380)
        self.layout_box=QVBoxLayout(self)
        row=QHBoxLayout()
        self.mode=QComboBox()
        self.mode.addItems(['資產淨值','累積報酬率','累積超額報酬率'])
        row.addWidget(self.mode)
        row.addWidget(QLabel('滾輪縮放｜左鍵平移｜右鍵框選｜雙擊重設｜圖例切換'),1)
        self.layout_box.addLayout(row)
        self.info=QLabel('尚無回測績效資料'); self.info.setWordWrap(True)
        self.layout_box.addWidget(self.info)
        self.canvas=None; self._data=None; self._dirty=True
        self.mode.currentIndexChanged.connect(self.invalidate)

    def set_equity(self,frame,initial_equity=None,benchmark=None):
        self._data=(frame,float(initial_equity) if initial_equity is not None else float(frame['equity'].iloc[0]),benchmark) if not frame.empty else None
        self.invalidate()

    def clear_chart(self):
        self._data=None; self.invalidate()

    def invalidate(self,*_):
        self._dirty=True
        self._draw_if_visible()

    def showEvent(self,event):
        super().showEvent(event); self._draw_if_visible()

    def _draw_if_visible(self):
        if not self.isVisible() or not self._dirty: return
        self._dirty=False
        if self.canvas is None:
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
            from frontend.charts.interactive_canvas import InteractiveCanvas
            self.figure=Figure(layout='constrained')
            self.canvas=InteractiveCanvas(self.figure)
            self.layout_box.addWidget(NavigationToolbar2QT(self.canvas,self)); self.layout_box.addWidget(self.canvas,1)
        self.canvas.reset_interaction(); self.figure.clear()
        if self._data is None:
            self.info.setText('尚無完整績效資料'); self.canvas.draw_idle(); return
        frame,initial,benchmark=self._data
        strategy=daily_equity(frame); hold=daily_benchmark(benchmark) if benchmark is not None and not benchmark.empty else None
        ax, dd=self.figure.subplots(2,1,sharex=True,gridspec_kw={'height_ratios':[2,1]})
        mode=self.mode.currentIndex()
        if mode==2:
            if hold is not None:
                aligned=pd.concat([strategy.rename('s'),hold.rename('h')],axis=1,join='inner').dropna()
                ax.plot(aligned.index,(aligned.s-aligned.h)/initial*100,label='Excess return')
        else:
            for data,label,color in [(strategy,'Strategy','#cf3838'),(hold,'Buy and Hold','#3978c6')]:
                if data is None: continue
                y=data if mode==0 else (data/initial-1)*100
                ax.plot(data.index,y,label=label,color=color)
        for data,label,color in [(strategy,'Strategy','#cf3838'),(hold,'Buy and Hold','#3978c6')]:
            if data is not None: dd.plot(data.index,(data/data.cummax().clip(lower=initial)-1)*100,label=label,color=color)
        for a in (ax,dd):
            if a.lines: a.legend(loc='best')
            a.grid(alpha=.2)
        ax.set_ylabel('Equity' if mode==0 else 'Return (%)'); dd.set_ylabel('Drawdown (%)')
        self.info.setText('策略與個股買進持有使用相同初始資金；缺漏不補值。' if hold is not None else '未保存個股基準，只顯示策略。')
        self.canvas.draw_idle()
