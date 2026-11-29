"""Standalone parameter composition experiment. No Backtest_v4 imports."""
import sys
import json
from pathlib import Path
import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.colors import LinearSegmentedColormap
from matplotlib import colormaps

METRICS = ["total_return_pct","max_drawdown_pct","cagr_pct","sharpe",
           "completed_trades","win_rate","average_trade_return_pct",
           "profit_factor","final_equity"]
MODES = ["A 原始","B 高對比","C 集中度","D 連續性","E 自動偵測"]

def load(paths):
    data = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True)
    data = data.drop_duplicates(["run_id","task_id"])
    data = data.loc[data.status.eq("completed")].reset_index(drop=True)
    params = pd.DataFrame([json.loads(s) for s in data.parameters])
    for c in params:
        params[c] = pd.to_numeric(params[c], errors="coerce")
    for c in METRICS:
        if c in data:
            data[c] = pd.to_numeric(data[c],errors="coerce").replace([np.inf,-np.inf],np.nan)
    return pd.concat([data,params.add_prefix("param:")],axis=1)

def scores(frame, cols, reference, rank=False, window=20):
    """Both scores computed from numeric values, not rendered pixels."""
    z = np.empty((len(frame),len(cols)))
    for j,c in enumerate(cols):
        ref = np.unique(reference[c].dropna().to_numpy(float))
        v = frame[c].to_numpy(float)
        if len(ref)==1:
            z[:,j] = np.where(np.isfinite(v),.5,np.nan)
        elif rank:
            z[:,j] = np.where(np.isfinite(v),np.searchsorted(ref,v)/(len(ref)-1),np.nan)
        else:
            z[:,j] = (v-ref[0])/(ref[-1]-ref[0])
    s = pd.DataFrame(z)
    w = min(window,len(s))
    # Range-based concentration: 1 = constant, 0 = full global range.
    concentration = 1-(s.rolling(w,min_periods=w).max()-s.rolling(w,min_periods=w).min())
    # Average adjacent absolute difference over w-1 transitions.
    continuity = 1-s.diff().abs().rolling(max(1,w-1),min_periods=max(1,w-1)).mean()
    return z, concentration.to_numpy(), continuity.to_numpy()

def regions(values, threshold, minimum):
    mask = np.isfinite(values)&(values>=threshold)
    edges = np.diff(np.r_[False,mask,False].astype(int))
    return [(a,b) for a,b in zip(np.flatnonzero(edges==1),np.flatnonzero(edges==-1))
            if b-a>=minimum]

def compress(a, bins=800):
    n=len(a)
    if n<=bins: return a
    edges=np.linspace(0,n,bins+1,dtype=int)
    # Missing windows stay missing if entire bin invalid.
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore",RuntimeWarning)
        return np.array([np.nanmedian(a[l:r],axis=0) for l,r in zip(edges[:-1],edges[1:])])

def run():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,
        QPushButton,QComboBox,QSpinBox,QDoubleSpinBox,QCheckBox,QLabel,
        QFileDialog,QListWidget,QSlider,QMessageBox)
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
    from matplotlib.patches import Rectangle
    class Demo(QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("參數成分圖 — 獨立比較實驗")
            self.resize(1250,820)
            self.data=pd.DataFrame()
            root=QVBoxLayout(self)
            row=QHBoxLayout(); root.addLayout(row)
            b=QPushButton("載入 CSV"); row.addWidget(b); b.clicked.connect(self.open)
            self.strategy=QComboBox(); self.stock=QComboBox(); self.perf=QComboBox()
            self.mode=QComboBox(); self.mode.addItems(MODES)
            self.scale=QComboBox(); self.scale.addItems(["數值","排名"])
            self.asc=QCheckBox("低至高"); self.fixed=QCheckBox("顯示固定值")
            for label,widget in [("策略",self.strategy),("股票",self.stock),("績效",self.perf),
                ("模式",self.mode),("色階",self.scale)]:
                row.addWidget(QLabel(label)); row.addWidget(widget)
            row.addWidget(self.asc); row.addWidget(self.fixed)
            row2=QHBoxLayout(); root.addLayout(row2)
            self.window=QSpinBox(); self.window.setRange(2,100000); self.window.setValue(20)
            self.threshold=QDoubleSpinBox(); self.threshold.setRange(0,1); self.threshold.setSingleStep(.05); self.threshold.setValue(.8)
            self.minimum=QSpinBox(); self.minimum.setRange(1,100000); self.minimum.setValue(5)
            self.detect=QComboBox(); self.detect.addItems(["連續性","集中度"])
            self.target=QComboBox()
            self.visible=QSpinBox(); self.visible.setRange(1,1000000); self.visible.setValue(100)
            for label,w in [("視窗",self.window),("門檻",self.threshold),("最短區段",self.minimum),
                ("偵測依據",self.detect),("參數",self.target),("主圖列數",self.visible)]:
                row2.addWidget(QLabel(label)); row2.addWidget(w)
            self.slider=QSlider(Qt.Orientation.Horizontal); root.addWidget(self.slider)
            self.info=QLabel("請載入 CSV"); self.info.setWordWrap(True); root.addWidget(self.info)
            self.fig=Figure(constrained_layout=True); self.canvas=FigureCanvasQTAgg(self.fig)
            root.addWidget(NavigationToolbar2QT(self.canvas,self))
            content=QHBoxLayout(); root.addLayout(content,1)
            content.addWidget(self.canvas,5)
            self.list=QListWidget(); content.addWidget(self.list,2)
            self.list.itemClicked.connect(self.jump)
            self.canvas.mpl_connect("button_press_event",self.click)
            self.canvas.mpl_connect("motion_notify_event",self.hover)
            for widget in [self.strategy,self.stock,self.perf,self.mode,self.scale,self.detect,self.target]:
                widget.currentIndexChanged.connect(self.refresh)
            for widget in [self.window,self.threshold,self.minimum,self.visible]:
                widget.valueChanged.connect(self.refresh)
            self.asc.toggled.connect(self.refresh); self.fixed.toggled.connect(self.refresh)
            self.slider.valueChanged.connect(self.render)
            self.busy=False
        def open(self):
            paths,_=QFileDialog.getOpenFileNames(self,"選擇結果檔","","CSV (*.csv)")
            if paths: self.load_paths(paths)
        def load_paths(self,paths):
            try:
                self.busy=True
                self.data=load(paths)
                for widget,values in [(self.strategy,sorted(self.data.strategy.unique())),
                    (self.stock,["全部"]+sorted(self.data.instrument.unique())),
                    (self.perf,[c for c in METRICS if c in self.data and self.data[c].notna().any()])]:
                    widget.clear(); widget.addItems(values)
            except Exception as e:
                QMessageBox.critical(self,"載入失敗",str(e))
            finally: self.busy=False
            self.refresh()
        def refresh(self,*_):
            if self.busy or self.data.empty: return
            try:
                ref=self.data.loc[self.data.strategy.eq(self.strategy.currentText())]
                frame=ref
                if self.stock.currentText()!="全部":
                    frame=frame.loc[frame.instrument.eq(self.stock.currentText())]
                m=self.perf.currentText()
                frame=frame.loc[frame[m].notna()].sort_values(m,ascending=self.asc.isChecked(),kind="stable").reset_index(drop=True)
                if len(frame)<2: raise ValueError("有效績效資料不足兩組")
                cols=[c for c in ref if c.startswith("param:") and ref[c].notna().any()]
                varying=[c for c in cols if ref[c].nunique()>1]
                if not varying: raise ValueError("沒有變動的數值參數")
                shown=cols if self.fixed.isChecked() else varying
                self.frame=frame; self.cols=shown; self.m=m
                self.z,self.con,self.cont=scores(frame,shown,ref,self.scale.currentIndex()==1,self.window.value())
                valid=[shown.index(c) for c in varying]
                # No silent averaging across dimensions: aggregate option uses weakest dimension.
                self.busy=True
                prev=self.target.currentText()
                self.target.clear(); self.target.addItems(["全部（最弱欄）"]+[c[6:] for c in varying])
                i=self.target.findText(prev)
                if i>=0: self.target.setCurrentIndex(i)
                self.busy=False
                selected=self.target.currentIndex()
                indices=valid if selected==0 else [valid[selected-1]]
                metric=self.cont if self.detect.currentIndex()==0 else self.con
                values=np.min(metric[:,indices],axis=1)
                self.candidates=regions(values,self.threshold.value(),self.minimum.value())
                self.list.clear()
                for a,b in self.candidates:
                    # Scores indexed by window end, not by all underlying rows.
                    self.list.addItem(f"{a+1:,}–{b:,} | {b-a} windows | {np.mean(values[a:b]):.3f}")
                self.slider.blockSignals(True)
                self.slider.setRange(0,max(0,len(frame)-self.visible.value()))
                self.slider.blockSignals(False)
                self.render()
            except Exception as e:
                self.busy=False; self.info.setText(str(e))
        def render(self,*_):
            if self.busy or not hasattr(self,"z"): return
            n=len(self.frame); start=self.slider.value(); end=min(n,start+self.visible.value())
            mode=self.mode.currentIndex()
            cmap=colormaps["Blues"] if mode==0 else LinearSegmentedColormap.from_list("contrast",["#ffffff","#69adff","#061638"])
            cmap=cmap.copy(); cmap.set_bad("#bbbbbb")
            perf=self.frame[self.m].to_numpy(float)
            ref=self.data.loc[self.data.strategy.eq(self.strategy.currentText()),self.m].dropna()
            lo,hi=ref.min(),ref.max()
            p=np.full(n,.5) if hi==lo else (perf-lo)/(hi-lo)
            # Main always retains original parameter values; overview can show derived scores.
            raw=cmap(self.z)
            raw=np.concatenate([raw,colormaps["RdYlGn_r"](p)[:,None,:]],axis=1)
            overview=self.z if mode<2 else (self.con if mode==2 or (mode==4 and self.detect.currentIndex()==1) else self.cont)
            ov=compress(np.column_stack([overview,p]))
            ocmap=cmap if mode<2 else colormaps["RdYlGn_r"]
            if mode>=2: # high score red
                ocmap=ocmap.copy(); ocmap.set_bad("#bbbbbb")
            rgba=np.concatenate([ocmap(ov[:,:-1]),colormaps["RdYlGn_r"](ov[:,-1])[:,None,:]],axis=1)
            self.fig.clear()
            grid=self.fig.add_gridspec(1,2,width_ratios=[4,2])
            self.main=self.fig.add_subplot(grid[0]); self.mini=self.fig.add_subplot(grid[1])
            labels=[c[6:] for c in self.cols]+[self.m]
            k=len(labels)
            self.main.imshow(raw[start:end],aspect="auto",interpolation="nearest",extent=(-.5,k-.5,end+.5,start+.5))
            self.mini.imshow(rgba,aspect="auto",interpolation="nearest",extent=(-.5,k-.5,n+.5,.5))
            for ax in [self.main,self.mini]:
                ax.set_xticks(range(k),labels,rotation=45,ha="right")
                ax.set_ylabel("Rank (1-based)")
                if mode:
                    for x in range(k-1): ax.axvline(x+.5,color="#777777",linewidth=.5)
            self.main.set_title("Original parameter composition")
            self.mini.set_title(["Raw overview","High contrast","Local concentration","Local continuity","Detected windows"][mode])
            self.mini.add_patch(Rectangle((-.5,start+.5),k,end-start,fill=False,edgecolor="black",linewidth=2))
            if mode==4:
                for a,b in self.candidates:
                    for ax,l,r in [(self.mini,a,b),(self.main,max(a,start),min(b,end))]:
                        if r>l: ax.add_patch(Rectangle((-.5,l+.5),k,r-l,fill=False,edgecolor="#9933cc",linewidth=1.5))
            self.info.setText(f"排名 {start+1}–{end} / {n}；候選區 {len(self.candidates)}；灰色＝無有效值／視窗不足。候選排名為視窗終點。")
            self.canvas.draw_idle()
        def jump(self,item):
            i=self.list.row(item)
            if 0<=i<len(self.candidates): self.slider.setValue(self.candidates[i][0])
        def click(self,e):
            if getattr(self,"mini",None)==e.inaxes and e.ydata is not None:
                self.slider.setValue(max(0,round(e.ydata-1-self.visible.value()/2)))
        def hover(self,e):
            if getattr(self,"main",None)==e.inaxes and e.ydata is not None:
                i=round(e.ydata)-1
                if 0<=i<len(self.frame):
                    row=self.frame.iloc[i]
                    self.info.setText(f"排名 {i+1} | {row.instrument} | "+str(json.loads(row.parameters))+f" | {self.m}={row[self.m]:.6g}")
    app=QApplication(sys.argv)
    demo=Demo(); demo.show()
    paths=sys.argv[1:] or ([str(Path(__file__).with_name("results.csv"))] if Path(__file__).with_name("results.csv").exists() else [])
    if paths: demo.load_paths(paths)
    sys.exit(app.exec())

if __name__=="__main__":
    run()
