"""Lazy interactive strategy / holding equity and drawdown chart."""
from frontend.components.result_format import display_name, unit_for
import pandas as pd
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QCheckBox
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
        self.use_lightweight=QCheckBox("Lightweight"); self.use_lightweight.setChecked(True); row.addWidget(self.use_lightweight)
        self.use_lightweight.toggled.connect(self.invalidate); self._lw=None
        row.addWidget(QLabel('滾輪縮放｜左鍵平移｜右鍵框選｜雙擊重設｜圖例切換'),1)
        self.layout_box.addLayout(row)
        self.info=QLabel('尚無回測績效資料'); self.info.setWordWrap(True)
        self.layout_box.addWidget(self.info)
        self.digits=2; self.language="zh"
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
            self._toolbar=NavigationToolbar2QT(self.canvas,self); self.layout_box.addWidget(self._toolbar); self.layout_box.addWidget(self.canvas,1)
        self.canvas.digits=self.digits
        self.canvas.reset_interaction(); self.figure.clear()
        self.canvas.show(); self._toolbar.show()
        if self._lw is not None: self._lw.hide()
        if self._data is None:
            self.info.setText('尚無完整績效資料'); self.canvas.draw_idle(); return
        frame,initial,benchmark=self._data
        from backend.research.result_series import result_series
        mode=self.mode.currentIndex()
        upper=result_series(frame,initial,None,benchmark,('equity','cumulative','excess')[mode]); lower=result_series(frame,initial,None,benchmark,'drawdown')
        if mode==1 and 'holding_return_pct' in upper:
            upper['excess_pct']=upper['strategy_return_pct']-upper['holding_return_pct']
        if self.use_lightweight.isChecked() and not upper.empty:
            try:
                from frontend.charts.result_lightweight import ResultLightweight
                if self._lw is None: self._lw=ResultLightweight(self,dual=True); self.layout_box.addWidget(self._lw,1)
                self._lw.set_frames([upper,lower],self.digits,self.language); self._lw.show(); self.canvas.hide(); self._toolbar.hide()
                self.info.setText('策略與個股持有績效；缺漏不補值。'); return
            except Exception as exc:
                if self._lw is not None: self._lw.hide()
                self.info.setText('Lightweight 無法使用：'+str(exc))
        ax, dd=self.figure.subplots(2,1,sharex=True,gridspec_kw={'height_ratios':[2,1]})
        for axes,data in ((ax,upper),(dd,lower)):
            if data.empty: continue
            for col in data.columns[1:]:
                label=display_name(col,self.language)
                line,=axes.plot(data.iloc[:,0],data[col],label=label,color='#3978c6' if col.startswith('holding') else '#ba8b36' if col=='excess_pct' else '#cf3838')
                if mode==1 and col=='excess_pct': line.set_visible(False)
        hold=benchmark is not None and not benchmark.empty
        for a in (ax,dd):
            if a.lines: a.legend(loc='best'); a.relim(visible_only=True); a.autoscale_view()
            a.grid(alpha=.2)
        ax.set_ylabel(display_name('Equity' if mode==0 else 'Return / excess' if mode==1 else 'Excess (pp)',self.language)); dd.set_ylabel(display_name('Drawdown (%)',self.language)); dd.set_xlabel(display_name('date',self.language))
        self.info.setText('策略與個股買進持有使用相同初始資金；缺漏不補值。' if hold else '未保存個股基準，只顯示策略。')
        self.canvas.draw_idle()
