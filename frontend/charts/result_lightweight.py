"""Lightweight result series owned by the JS chart, not stale wrapper objects."""
import json
import numpy as np
import pandas as pd
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QCheckBox,QPushButton,QLabel
from frontend.components.result_format import display_name, unit_for


class ResultLightweight(QWidget):
    def __init__(self,parent=None,dual=False):
        super().__init__(parent)
        from lightweight_charts.widgets import QtChart
        layout=QVBoxLayout(self); layout.setContentsMargins(0,0,0,0)
        self.controls=QVBoxLayout(); layout.addLayout(self.controls)
        self.chart=QtChart(self)
        self.panes=[self.chart]
        if dual:
            self.chart.resize(1,.67)
            self.panes.append(self.chart.create_subchart(width=1,height=.33,sync=True))
        for pane in self.panes:
            pane.hide_data(); pane.legend(visible=False)
        view=self.chart.get_webview(); view.setMinimumHeight(300); layout.addWidget(view,1)
        self.fit_button=QPushButton('重設視圖'); self.fit_button.clicked.connect(self.fit); self.controls.addWidget(self.fit_button)
        self._generation=0
        self._visibility={}
        self._signature=None

    def fit(self):
        for p in self.panes:
            p.run_script(f'{p.id}.chart.priceScale("right").applyOptions({{autoScale:true}}); {p.id}.chart.timeScale().fitContent();')

    def set_frames(self,frames,digits=2,language='zh'):
        self._generation+=1
        generation=self._generation
        signature=tuple(tuple(f.columns[1:]) if f is not None else () for f in frames)
        if signature!=self._signature: self._visibility={}
        self._signature=signature
        while self.controls.count()>1:
            item=self.controls.takeAt(1)
            if item.widget(): item.widget().setEnabled(False); item.widget().hide(); item.widget().deleteLater()
        for index,pane in enumerate(self.panes):
            frame=frames[index] if index<len(frames) else None
            entries=[]
            row_widget=QWidget(self); row=QHBoxLayout(row_widget); row.setContentsMargins(0,0,0,0)
            row.addWidget(QLabel('X: '+display_name('date',language)+' | Y:'))
            if frame is not None and not frame.empty:
                time=pd.to_datetime(frame.iloc[:,0]); time=time.dt.tz_convert('Asia/Taipei').dt.tz_localize(None) if time.dt.tz is not None else time; time=time.astype('datetime64[ns]')
                colors=['#d64545','#3978c6','#ba8b36','#9a72b5']
                for j,col in enumerate(frame.columns[1:]):
                    if col=='window': continue
                    values=pd.to_numeric(frame[col],errors='coerce').to_numpy(dtype=float)
                    data=[{'time':int(t.value//10**9),**({'value':float(v)} if np.isfinite(v) else {})} for t,v in zip(time,values) if pd.notna(t)]
                    data=sorted({p['time']:p for p in data}.values(),key=lambda p:p['time'])
                    key=(index,str(col)); visible=self._visibility.get(key, col!='excess_pct' or 'strategy_return_pct' not in frame)
                    self._visibility[key]=visible
                    name=display_name(col,language); unit=unit_for(col,language)
                    entries.append(dict(key=str(col),name=name,unit=unit,color=colors[j%len(colors)],data=data,visible=visible))
                    check=QCheckBox(name); check.setChecked(visible)
                    check.setStyleSheet(f'QCheckBox {{color:{colors[j%len(colors)]};}}')
                    def toggle(checked,key=key,pane=pane,gen=generation):
                        if gen!=self._generation: return
                        self._visibility[key]=checked
                        pane.run_script(''';(()=>{const p=CHART,s=p.__bvResult; if(!s||s.generation!==GEN)return; const x=s.lines.find(x=>x.key===KEY); if(!x)return; x.series.applyOptions({visible:VISIBLE,lastValueVisible:VISIBLE,priceLineVisible:false}); s.tip.style.display='none'; p.chart.priceScale('right').applyOptions({autoScale:true});})();'''.replace('CHART',pane.id).replace('GEN',str(gen)).replace('KEY',json.dumps(key[1])).replace('VISIBLE',json.dumps(checked)))
                    check.toggled.connect(toggle); row.addWidget(check)
            row.addStretch(1); self.controls.addWidget(row_widget)
            # The whole old series set, handlers and new series are replaced in one queued JS operation.
            # removeSeries is the chart API; wrapper delete/show_data semantics vary by version.
            script=r''';(()=>{const p=CHART,c=p.chart,gen=GEN,digits=DIGITS,entries=ENTRIES;
                const old=p.__bvResult;
                if(old){if(old.generation>gen)return; c.unsubscribeCrosshairMove(old.handler); document.removeEventListener('pointermove',old.move); old.tip.remove(); for(const x of old.lines)c.removeSeries(x.series);}
                const lines=[];
                for(const x of entries){const opts={color:x.color,lineWidth:2,priceLineVisible:false,lastValueVisible:x.visible,visible:x.visible,title:x.name,priceFormat:{type:'custom',minMove:Math.pow(10,-digits),formatter:v=>v.toFixed(digits)+x.unit}};
                    const series=typeof c.addLineSeries==='function'?c.addLineSeries(opts):c.addSeries(LightweightCharts.LineSeries,opts); series.setData(x.data); lines.push({...x,series});}
                const tip=document.createElement('div'); tip.className='bv-result-tip'; Object.assign(tip.style,{position:'fixed',zIndex:'2147483647',pointerEvents:'none',display:'none',background:'#20252e',color:'#fff',padding:'6px 9px',borderRadius:'4px',whiteSpace:'pre-line',fontSize:'12px',maxWidth:'280px'}); document.body.appendChild(tip);
                let pointer={x:0,y:0}; const place=()=>{const w=tip.offsetWidth,h=tip.offsetHeight; tip.style.left=Math.max(0,Math.min(innerWidth-w,pointer.x+(pointer.x+w+16>innerWidth?-w-14:14)))+'px';tip.style.top=Math.max(0,Math.min(innerHeight-h,pointer.y+(pointer.y+h+16>innerHeight?-h-14:14)))+'px';};
                const move=e=>{pointer={x:e.clientX,y:e.clientY};if(tip.style.display!=='none')place();}; document.addEventListener('pointermove',move);
                const handler=e=>{if(!e.point || !e.time || !e.seriesData){tip.style.display='none';return;} const rows=[typeof e.time==='number'?new Date(e.time*1000).toISOString().slice(0,10):typeof e.time==='string'?e.time:[e.time.year,String(e.time.month).padStart(2,'0'),String(e.time.day).padStart(2,'0')].join('-')];
                for(const x of lines){if(x.series.options().visible===false)continue;const v=e.seriesData.get(x.series);if(v&&Number.isFinite(v.value))rows.push(x.name+': '+v.value.toFixed(digits)+x.unit);}
                if(rows.length===1){tip.style.display='none';return;}document.querySelectorAll('.bv-result-tip').forEach(t=>{if(t!==tip)t.style.display='none';});tip.textContent=rows.join('\n');tip.style.display='block';place();};
                c.subscribeCrosshairMove(handler);p.__bvResult={generation:gen,lines,tip,move,handler};c.priceScale('right').applyOptions({autoScale:true});c.timeScale().fitContent();})();'''
            pane.run_script(script.replace('CHART',pane.id).replace('GEN',str(generation)).replace('DIGITS',str(int(digits))).replace('ENTRIES',json.dumps(entries,ensure_ascii=True,allow_nan=False)))
