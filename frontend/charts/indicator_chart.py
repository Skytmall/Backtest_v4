"""Display saved indicator series lazily, with no signal recalculation."""
from frontend.components.result_format import display_name, unit_for
from PySide6.QtWidgets import QWidget, QVBoxLayout, QComboBox, QLabel, QTabWidget, QTableWidget, QTableWidgetItem, QCheckBox
from backend.backtest.indicator_snapshot import indicator_frame, TIME_KEYS
from frontend.charts.interactive_canvas import InteractiveCanvas
import pandas as pd


class IndicatorChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = None
        self._dirty = True
        self._canvas = None
        self._lw = None
        self.digits=2; self.language="zh"
        layout = QVBoxLayout(self)
        self.info = QLabel("尚無已保存的指標資料")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.tabs = QTabWidget()
        self.plot_page = QWidget()
        self.plot_layout = QVBoxLayout(self.plot_page)
        self.field = QComboBox()
        self.plot_layout.addWidget(self.field)
        self.use_lightweight=QCheckBox("Lightweight"); self.use_lightweight.setChecked(True); self.plot_layout.addWidget(self.use_lightweight)
        self.use_lightweight.toggled.connect(self._refresh)
        self.tabs.addTab(self.plot_page, "指標曲線")
        self.table = QTableWidget()
        self.tabs.addTab(self.table, "原始數值")
        layout.addWidget(self.tabs, 1)
        self.tabs.currentChanged.connect(self._refresh)
        self.field.currentIndexChanged.connect(self._refresh)

    def set_data(self, data):
        self._data = data
        if self._lw is not None: self._lw.hide()
        self._dirty = True
        self.table.clear()
        self.table.setRowCount(0)
        self.field.blockSignals(True)
        self.field.clear()
        if data:
            for name in data:
                if name not in TIME_KEYS: self.field.addItem(display_name(name,self.language),name)
        self.field.blockSignals(False)
        if self._canvas is not None:
            self.figure.clear()
            self._canvas.draw_idle()
        self._refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self._refresh()

    def _refresh(self, *_):
        if not self.isVisible():
            return
        if not self._data:
            self.info.setText("摘要模式、舊版結果或策略未提供已計算的指標；不重新計算。")
            return
        self.info.setText("顯示原始運算值；時間為台灣時間，暖機期缺值保留。")
        if self.tabs.currentWidget() is self.table:
            if not self._dirty:
                return
            frame = indicator_frame(self._data)
            self.table.setColumnCount(len(frame.columns))
            self.table.setHorizontalHeaderLabels([display_name(k,self.language) for k in frame])
            self.table.setRowCount(len(frame))
            for i, row in enumerate(frame.itertuples(index=False, name=None)):
                for j, value in enumerate(row):
                    text = "" if pd.isna(value) else (value.tz_convert("Asia/Taipei").isoformat() if j < 2 else f"{float(value):.{self.digits}f}")
                    self.table.setItem(i, j, QTableWidgetItem(text))
            self._dirty = False
            return
        try:
            name=self.field.currentData()
            if name not in self._data: return
            if self.use_lightweight.isChecked():
                try:
                    from frontend.charts.result_lightweight import ResultLightweight
                    if self._lw is None: self._lw=ResultLightweight(self); self.plot_layout.addWidget(self._lw,1)
                    frame=pd.DataFrame({'date':pd.to_datetime(self._data['timestamp_ns'],unit='ns',utc=True),name:self._data[name]})
                    self._lw.set_frames([frame],self.digits,self.language); self._lw.show()
                    if self._canvas is not None: self._canvas.hide(); self._toolbar.hide()
                    return
                except Exception as exc:
                    self.info.setText('Lightweight 無法使用，改用既有圖表：'+str(exc))
            if self._lw is not None: self._lw.hide()
            if self._canvas is None:
                from matplotlib.figure import Figure
                from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
                self.figure = Figure(layout="constrained")
                self._canvas = InteractiveCanvas(self.figure)
                self._toolbar=NavigationToolbar2QT(self._canvas,self); self.plot_layout.addWidget(self._toolbar)
                self.plot_layout.addWidget(self._canvas, 1)
            name = self.field.currentData()
            if name not in self._data:
                return
            self._canvas.show(); self._toolbar.show(); self._canvas.digits=self.digits; self._canvas.reset_interaction()
            self.figure.clear()
            ax = self.figure.add_subplot(111)
            dates = pd.to_datetime(self._data["timestamp_ns"], unit="ns", utc=True).tz_convert("Asia/Taipei")
            ax.plot(dates, self._data[name], label=display_name(name,self.language)); ax.set_xlabel(display_name("date",self.language)); ax.set_ylabel(display_name(name,self.language))
            ax.legend()
            ax.grid(alpha=.25)
            self.figure.autofmt_xdate()
            self._canvas.draw_idle()
        except Exception as exc:
            self.info.setText("圖表無法顯示，可改用原始數值：" + str(exc))
