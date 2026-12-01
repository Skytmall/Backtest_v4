"""Lazy Lightweight time-series renderer; no synthetic candle prices.
Matplotlib remains the explicit fallback for non-time axes and unsupported Qt builds.
"""
import json
import numpy as np
import pandas as pd
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QCheckBox,QPushButton
from PySide6.QtCore import QTimer

class ResultLightweight(QWidget):
    def __init__(self,parent=None,dual=False):
        super().__init__(parent)
        from lightweight_charts.widgets import QtChart
        layout=QVBoxLayout(self); layout.setContentsMargins(0,0,0,0)
        self.controls=QHBoxLayout(); layout.addLayout(self.controls)
        self.chart=QtChart(self)
        self.panes=[self.chart]
        if dual:
            self.chart.resize(1,.67)
            self.panes.append(self.chart.create_subchart(width=1,height=.33,sync=True))
        for chart in self.panes:
            chart.hide_data()
            chart.legend(visible=False)
        self.lines=[[] for _ in self.panes]
        view=self.chart.get_webview(); view.setMinimumHeight(300); layout.addWidget(view,1)
        self.fit_button=QPushButton('重設視圖'); self.fit_button.clicked.connect(self.fit); self.controls.addWidget(self.fit_button)
    def fit(self):
        for p in self.panes:
            p.price_scale(auto_scale=True); p.fit()
    def set_frames(self,frames,digits=2):
        for i in reversed(range(1,self.controls.count())):
            item=self.controls.takeAt(i)
            if item.widget(): item.widget().deleteLater()
        for pane,lines,frame in zip(self.panes,self.lines,frames):
            pane.run_script(f'''if ({pane.id}.__bvHover) {{ {pane.id}.chart.unsubscribeCrosshairMove({pane.id}.__bvHover.handler); document.removeEventListener('pointermove',{pane.id}.__bvHover.move); {pane.id}.__bvHover.element.remove(); delete {pane.id}.__bvHover; }}''')
            for line in lines: line.delete()
            lines.clear(); entries=[]
            if frame is None or frame.empty: continue
            time=pd.to_datetime(frame.iloc[:,0]); time=time.dt.tz_convert('Asia/Taipei').dt.tz_localize(None) if time.dt.tz is not None else time; time=time.astype('datetime64[ns]')
            colors=['#d64545','#3978c6','#479179','#9a72b5']
            for j,col in enumerate(frame.columns[1:]):
                if col=='window': continue
                values=pd.to_numeric(frame[col],errors='coerce').to_numpy(dtype=float)
                # Explicit whitespace bars preserve gaps; timestamps are UTC seconds.
                data=[{'time':int(t.value//10**9),**({'value':float(v)} if np.isfinite(v) else {})} for t,v in zip(time,values) if pd.notna(t)]
                data=list({p['time']:p for p in data}.values()); data.sort(key=lambda p:p['time'])
                line=pane.create_line(name=f'Series {j+1}',color=colors[j%len(colors)],width=2,price_line=False)
                line.precision(int(digits)); pane.run_script(f'{line.id}.series.setData({json.dumps(data,allow_nan=False)});')
                lines.append(line); entries.append('{series:'+line.id+'.series,name:'+json.dumps(str(col),ensure_ascii=True)+'}')
                check=QCheckBox(str(col)); check.setChecked(True)
                def toggle(checked,line=line,pane=pane):
                    (line.show_data if checked else line.hide_data)(); pane.price_scale(auto_scale=True)
                check.toggled.connect(toggle); self.controls.addWidget(check)
            pane.run_script(''';(()=>{const p=CHART, series=ENTRIES, digits=DIGITS;
                const tip=document.createElement('div'); Object.assign(tip.style,{position:'fixed',zIndex:'2147483647',pointerEvents:'none',display:'none',background:'#20252e',color:'#fff',padding:'6px 9px',borderRadius:'4px',whiteSpace:'pre-line',fontSize:'12px',maxWidth:'260px'}); document.body.appendChild(tip);
                let pointer={x:0,y:0}; const move=e=>{pointer={x:e.clientX,y:e.clientY}}; document.addEventListener('pointermove',move);
                const handler=e=>{if(!e.point || !e.time || !e.seriesData){tip.style.display='none';return;} const rows=[typeof e.time==='number'?new Date(e.time*1000).toISOString().slice(0,10):JSON.stringify(e.time)];
                for(const x of series){if(x.series.options().visible===false)continue; const v=e.seriesData.get(x.series); if(v && Number.isFinite(v.value)) rows.push(x.name+': '+v.value.toFixed(digits)+(x.name.endsWith('_pct')?'%':''));}
                if(rows.length===1){tip.style.display='none';return;} tip.textContent=rows.join('\\n');tip.style.display='block'; const w=tip.offsetWidth,h=tip.offsetHeight; tip.style.left=Math.max(0,Math.min(innerWidth-w,pointer.x+(pointer.x+w+16>innerWidth?-w-14:14)))+'px';tip.style.top=Math.max(0,Math.min(innerHeight-h,pointer.y+(pointer.y+h+16>innerHeight?-h-14:14)))+'px';};
                p.chart.subscribeCrosshairMove(handler);p.__bvHover={handler,element:tip,move};})();'''.replace('CHART',pane.id).replace('ENTRIES','['+','.join(entries)+']').replace('DIGITS',str(int(digits))))
        self.controls.addStretch(1)
        QTimer.singleShot(0,self.fit)
