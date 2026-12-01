"""Unified exploratory analysis and chronological studies (P08)."""
from pathlib import Path
from datetime import date, timedelta
import json

import numpy as np
import pandas as pd
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
    QComboBox, QLineEdit, QFileDialog, QTabWidget, QSpinBox, QDoubleSpinBox,
    QCheckBox, QSplitter, QScrollArea, QTableView, QDateEdit, QDialog,
    QDialogButtonBox, QListWidget, QListWidgetItem, QAbstractItemView,
    QMessageBox,
)
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from frontend.charts.interactive_canvas import InteractiveCanvas
from frontend.components.research_views import (
    read_results, choose_files, choose_directory, CompositionView, LayerHeatmapView,
    choose_fixed_parameters, FrameModel, METRIC_LABELS,
)
from frontend.components.result_format import format_metric, WrappingLabel, PERCENT_KEYS, display_name
from backend.research import advanced_statistics as stats
from backend.research.batch_research_result import METRICS


LABELS = {**METRIC_LABELS, 'run_id':'批次 ID', 'environment_name':'環境名稱',
          'instrument':'股票', 'strategy':'策略', 'backend':'運算後端', 'period':'回測期間',
          'parameters':'完整參數組合', 'study_id':'研究 ID', 'study_execution':'研究執行 ID', 'study_period':'研究期間名稱',
          'study_role':'IS／OOS 角色', 'study_fold':'滾動輪次', 'holding_return_pct':'個股持有報酬率', 'excess_return_pct':'超額報酬率'}
METHODS = [('中位數','median'),('平均數','mean'),('樣本標準差','std'),('樣本變異數','var'),
           ('最大值','max'),('最小值','min'),('有效樣本數','count'),('四分位距','iqr'),
           ('百分位數','quantile'),('正值比例','positive')]
VIEWS = [('表格','table'),('熱力圖','heatmap'),('折線圖','line'),('長條圖','bar'),('箱型圖','box'),
         ('直方圖','histogram'),('散布圖','scatter'),('分層熱力圖','layer_heatmap'),('參數成分圖','composition')]


def label(key):
    return LABELS.get(key, str(key).removeprefix('param:'))


def combo(items=()):
    w = QComboBox()
    for text, value in items:
        w.addItem(text, value)
    return w


def reset_combo(w, items):
    prev = w.currentData()
    old = w.blockSignals(True)
    w.clear()
    for text, value in items:
        w.addItem(str(text), value)
    i = w.findData(prev)
    if i >= 0:
        w.setCurrentIndex(i)
    w.blockSignals(old)


def spin(lo, hi, value):
    w = QSpinBox(); w.setRange(lo, hi); w.setValue(value); return w


def date_field(value):
    w=QDateEdit(QDate.fromString(value, 'yyyy-MM-dd')); w.setCalendarPopup(True); w.setDisplayFormat('yyyy-MM-dd'); return w


def text_date(widget):
    return widget.date().toString('yyyy-MM-dd')


def multiselect(parent, title, options, selected=None):
    """None means all; an empty checked selection means no matching data."""
    dialog=QDialog(parent); dialog.setWindowTitle(title); dialog.resize(430, 480)
    layout=QVBoxLayout(dialog); search=QLineEdit(); search.setPlaceholderText('搜尋'); layout.addWidget(search)
    rows=QListWidget(); layout.addWidget(rows)
    for text, value in options:
        item=QListWidgetItem(str(text)); item.setData(Qt.ItemDataRole.UserRole,value)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if selected is None or value in selected else Qt.CheckState.Unchecked)
        rows.addItem(item)
    def visible(query):
        for i in range(rows.count()):
            item=rows.item(i); item.setHidden(query.casefold() not in item.text().casefold())
    search.textChanged.connect(visible)
    actions=QHBoxLayout(); layout.addLayout(actions)
    def set_visible(state):
        for i in range(rows.count()):
            if not rows.item(i).isHidden(): rows.item(i).setCheckState(state)
    for title_,state in [('全選可見',Qt.CheckState.Checked),('取消可見',Qt.CheckState.Unchecked)]:
        button=QPushButton(title_); button.clicked.connect(lambda _=False,s=state:set_visible(s)); actions.addWidget(button)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
    if dialog.exec()!=QDialog.DialogCode.Accepted:
        return False, selected
    return True, {rows.item(i).data(Qt.ItemDataRole.UserRole) for i in range(rows.count()) if rows.item(i).checkState()==Qt.CheckState.Checked}


class AnalysisModel(FrameModel):
    def __init__(self, parent=None):
        super().__init__(parent); self.value_metric=None; self.percent=False
    def data(self,index,role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role not in (Qt.ItemDataRole.DisplayRole,Qt.ItemDataRole.ToolTipRole): return None
        v=self.frame.iat[index.row(),index.column()]
        if pd.isna(v): return '不適用'
        if isinstance(v,(int,float,np.integer,np.floating)):
            if index.column()==0 and self.value_metric: return str(v)
            if self.value_metric:
                if self.value_metric=='count': return str(int(v))
                if self.value_metric=='p': return f'{v:.6g}'
                return f'{v:.{self.digits}f}'+('%' if self.percent else '')
            key=self.frame.columns[index.column()]
            if key=='P 值': return f'{v:.6g}'
            if key in ('配對樣本數','observations','total','success','matched_n','study_fold'): return str(int(v))
            return format_metric(v,key,self.digits)
        return str(v)


class AdvancedAnalysisPage(QWidget):
    def __init__(self, settings, parent=None):
        super().__init__(parent); self.settings=settings
        self.raw_data=pd.DataFrame(); self.data=pd.DataFrame(); self.filters={}; self.fixed={}
        self._revision=0; self._group_cache=None; self._chart_host=None; self.figure=None
        self._pair_keys=None; self._matrix_fields=None; self._study_env=None; self._study_frame=pd.DataFrame()
        self._study_results=pd.DataFrame(); self._table_frames={}; self._time_plan=[]; self._active_study=None
        root=QVBoxLayout(self)
        actions=QHBoxLayout(); root.addLayout(actions)
        for title,callback in [('載入批次結果',self.load_results),('載入資料夾',self.load_folder),('追加資料',self.append_results),('清除資料',self.clear_results),('匯出表格',self.save_table),('匯出圖表',self.save_figure)]:
            b=QPushButton(title); b.clicked.connect(callback); actions.addWidget(b)
        self.info=WrappingLabel('尚未載入批次結果'); root.addWidget(self.info)
        self.chart_tabs=QTabWidget(); root.addWidget(self.chart_tabs,1)
        self._build_analysis(); self._build_time()
        self._update_controls()

    def _language(self):
        return self.settings.effective().get("indicator_research",{}).get("excel_language","zh")

    def _label(self,key):
        return display_name(key,self._language())

    def _digits(self):
        return int(self.settings.effective().get('indicator_research',{}).get('excel_decimal_places',2))

    def _split(self, host):
        layout=QVBoxLayout(host); row=QHBoxLayout(); layout.addLayout(row)
        toggle=QPushButton('收合／展開設定'); row.addWidget(toggle); row.addStretch(1)
        splitter=QSplitter(Qt.Orientation.Horizontal); layout.addWidget(splitter,1)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); splitter.addWidget(scroll)
        left=QWidget(); scroll.setWidget(left); controls=QVBoxLayout(left)
        right=QWidget(); splitter.addWidget(right); output=QVBoxLayout(right)
        splitter.setStretchFactor(0,0); splitter.setStretchFactor(1,1); splitter.setSizes([320,900])
        toggle.clicked.connect(lambda: scroll.setVisible(not scroll.isVisible()))
        return controls,output

    def _build_analysis(self):
        page=QWidget(); self.chart_tabs.addTab(page,'自訂分析'); left,right=self._split(page)
        self.filter_buttons={}
        left.addWidget(QLabel('資料篩選（可多選）'))
        form=QFormLayout(); left.addLayout(form)
        for field in ('run_id','strategy','instrument','backend','study_id','study_execution','study_role'):
            b=QPushButton('全部'); b.clicked.connect(lambda _=False,f=field:self._choose_filter(f)); form.addRow(self._label(field),b); self.filter_buttons[field]=b
        self.fixed_button=QPushButton('選擇固定參數'); self.fixed_button.clicked.connect(self._choose_fixed); form.addRow('固定參數',self.fixed_button)
        self.common=QCheckBox('僅保留所有選定批次共同樣本'); left.addWidget(self.common); self.common.toggled.connect(lambda _: self._refresh_daily())
        self.mode=combo([('分組統計','group'),('相關性分析','corr')]); form.addRow('分析模式',self.mode)
        self.form=QFormLayout(); left.addLayout(self.form)
        self.view=combo(VIEWS); self.x=combo(); self.y=combo(); self.metric=combo(); self.agg=combo(METHODS); self.quantile=spin(0,100,50)
        self.layer=combo(); self.sort=combo([('由高至低',False),('由低至高',True)])
        self.color_mode=combo([('數值色階','value'),('排名色階','rank')]); self.scope=combo([('全部','all'),('前 N 組','count'),('前 N%','percent')]); self.range=spin(1,1000000,100)
        self.corr_mode=combo([('兩個數值變數','pair'),('數值相關矩陣','matrix'),('跨組績效相關','group_pair'),('跨組相關矩陣','group_matrix'),('兩任務每日報酬率','daily')])
        self.corr_method=combo([('Spearman','spearman'),('Pearson','pearson'),('Kendall τ-b','kendall')]); self.cx=combo(); self.cy=combo(); self.dim=combo(); self.gx=combo(); self.gy=combo()
        self.key_button=QPushButton('選擇配對識別欄位'); self.key_button.clicked.connect(self._choose_keys)
        self.matrix_button=QPushButton('選擇數值欄位'); self.matrix_button.clicked.connect(self._choose_matrix)
        self.daily_a=combo(); self.daily_b=combo(); self.corr_agg=combo([('平均數','mean'),('中位數','median')])
        for title,w in [('呈現方式',self.view),('X 軸／欄分組',self.x),('Y 軸／列分組',self.y),('績效指標',self.metric),('統計方式',self.agg),('百分位（%）',self.quantile),('分層維度',self.layer),('色階',self.color_mode),('排序',self.sort),('顯示範圍',self.scope),('N／百分比',self.range),('相關性類型',self.corr_mode),('相關係數',self.corr_method),('X 數值',self.cx),('Y 數值',self.cy),('矩陣欄位',self.matrix_button),('比較維度',self.dim),('X 組別',self.gx),('Y 組別',self.gy),('配對欄位',self.key_button),('同組多筆彙整',self.corr_agg),('任務 A',self.daily_a),('任務 B',self.daily_b)]:
            self.form.addRow(title,w)
        self.analyze=QPushButton('執行分析'); self.analyze.clicked.connect(self.draw); left.addWidget(self.analyze); left.addStretch(1)
        for w in (self.mode,self.view,self.agg,self.scope,self.corr_mode): w.currentIndexChanged.connect(self._update_controls)
        self.dim.currentIndexChanged.connect(self._dimension_changed)
        self.view.currentIndexChanged.connect(self._redisplay)
        self.result_info=WrappingLabel('選擇資料及分析設定後執行'); right.addWidget(self.result_info)
        self.output_tabs=QTabWidget(); right.addWidget(self.output_tabs,1)
        self.plot_page=QWidget(); self.plot_layout=QVBoxLayout(self.plot_page); self.output_tabs.addTab(self.plot_page,'圖表')
        self.models={}; self.tables={}
        for name,title in [('values','統計表'),('counts','有效樣本'),('pvalues','P 值'),('pairs','配對明細')]:
            table=QTableView(); model=AnalysisModel(table); model.language=self._language(); model.digits=self._digits(); table.setModel(model); self.output_tabs.addTab(table,title); self.tables[name]=table; self.models[name]=model
        self._clear_outputs()

    def _build_time(self):
        page=QWidget(); self.chart_tabs.addTab(page,'時間分割測試'); left,right=self._split(page)
        row=QHBoxLayout(); left.addLayout(row)
        for title,callback in [('擷取目前 ENV',self._current_env),('載入 ENV',self._file_env)]:
            b=QPushButton(title); b.clicked.connect(callback); row.addWidget(b)
        self.env_info=WrappingLabel('獨立回測請先擷取或載入 ENV；既有結果切割使用自訂分析篩選結果。'); left.addWidget(self.env_info)
        self.time_form=QFormLayout(); left.addLayout(self.time_form)
        self.time_mode=combo([('一般分期','split'),('固定 IS／OOS','is_oos'),('Walk-forward','walk')])
        self.time_execution=combo([('獨立期間回測','rerun'),('切割既有 FULL 淨值','existing')])
        today=date.today(); self.start=date_field((today-timedelta(days=365*3)).isoformat()); self.end=date_field(today.isoformat())
        self.time_count=spin(2,100,3); self.cuts=QLineEdit(); self.cuts.setPlaceholderText('逗號分隔子期首日 YYYY-MM-DD（留空等分）')
        self.include_full=QCheckBox('包含 Full'); self.include_full.setChecked(True)
        self.ratio=spin(1,99,70); self.is_months=spin(1,600,36); self.oos_months=spin(1,600,12); self.step_months=spin(1,600,12)
        self.rank_metric=combo([(self._label(m),m) for m in METRICS]); self.rank_metric.setCurrentIndex(self.rank_metric.findData('sharpe'))
        self.rank_mode=combo([('前 N 組','top_n'),('前 N%','top_pct'),('績效門檻','threshold')]); self.rank_value=QDoubleSpinBox(); self.rank_value.setRange(-1e12,1e12); self.rank_value.setDecimals(4); self.rank_value.setValue(10)
        self.rank_order=combo([('較大較佳',False),('較小較佳',True)])
        self.rank_sample=combo([('IS 共同有效股票','common_available'),('各參數可用股票','available'),('全部指定股票','all_requested')])
        for title,w in [('測試模式',self.time_mode),('執行方式',self.time_execution),('開始日期',self.start),('結束日期',self.end),('分割數量',self.time_count),('自訂分割點',self.cuts),('完整期間',self.include_full),('IS 比例（%）',self.ratio),('IS 長度（月）',self.is_months),('OOS 長度（月）',self.oos_months),('移動步距（月）',self.step_months),('IS 排名指標',self.rank_metric),('IS 篩選方式',self.rank_mode),('N／百分比／門檻',self.rank_value),('排名方向',self.rank_order),('IS 樣本規則',self.rank_sample)]: self.time_form.addRow(title,w)
        self.time_notice=WrappingLabel(''); left.addWidget(self.time_notice)
        for title,callback in [('預覽期間',self._preview),('加入研究任務佇列／切割既有結果',self._submit_time),('加入並開始序列',lambda:self._submit_time(start=True)),('將切割結果加入自訂分析',self._use_segments),('彙整已載入研究結果',self.refresh_study_results)]:
            b=QPushButton(title); b.clicked.connect(callback); left.addWidget(b)
        left.addStretch(1)
        self.time_info=WrappingLabel('尚未產生測試期間'); right.addWidget(self.time_info)
        self.time_tabs=QTabWidget(); right.addWidget(self.time_tabs,1)
        self.time_models={}
        for name,title in [('plan','期間與角色'),('result','子期間統計'),('summary','跨期彙整'),('paired','IS／OOS 配對'),('decay','IS／OOS 差異')]:
            table=QTableView(); model=AnalysisModel(table); model.language=self._language(); model.digits=self._digits(); table.setModel(model); self.time_models[name]=model; self.time_tabs.addTab(table,title)
        self.time_mode.currentIndexChanged.connect(self._update_time_controls); self.time_execution.currentIndexChanged.connect(self._update_time_controls)
        self._update_time_controls()

    def _show_rows(self, form, widgets, visible):
        for w in widgets: form.setRowVisible(w,w in visible)

    def _update_controls(self,*_):
        group=self.mode.currentData()=='group'; kind=self.view.currentData(); corr=self.corr_mode.currentData()
        gw=[self.view,self.x,self.y,self.metric,self.agg,self.quantile,self.layer,self.color_mode,self.sort,self.scope,self.range]
        cw=[self.corr_mode,self.corr_method,self.cx,self.cy,self.matrix_button,self.dim,self.gx,self.gy,self.key_button,self.corr_agg,self.daily_a,self.daily_b]
        show=set()
        if group:
            show.update([self.view,self.metric])
            if kind not in ('histogram','composition'): show.add(self.x)
            if kind in ('table','heatmap','line','bar','box','layer_heatmap'): show.add(self.y)
            if kind in ('table','heatmap','line','bar','layer_heatmap'): show.add(self.agg)
            if self.agg in show and self.agg.currentData()=='quantile': show.add(self.quantile)
            if kind=='layer_heatmap': show.add(self.layer)
            if kind=='composition':
                show.update([self.color_mode,self.sort,self.scope])
                if self.scope.currentData()!='all': show.add(self.range)
        else:
            show.update([self.corr_mode,self.corr_method])
            if corr=='pair': show.update([self.cx,self.cy])
            elif corr=='matrix': show.add(self.matrix_button)
            elif corr=='daily': show.update([self.daily_a,self.daily_b])
            else:
                show.update([self.dim,self.metric,self.key_button,self.corr_agg])
                if corr=='group_pair': show.update([self.gx,self.gy])
        if not self.data.empty:
            axis_fields=self._numerics() if group and kind=='scatter' else self._dimensions()
            current=[self.x.itemData(i) for i in range(self.x.count())]
            if current!=axis_fields:
                reset_combo(self.x,[(self._label(k),k) for k in axis_fields])
        self.range.setMaximum(100 if self.scope.currentData()=='percent' else 1000000)
        self._show_rows(self.form,gw+cw,show)
        if not group and corr=='daily': self._refresh_daily()

    def _update_time_controls(self,*_):
        mode=self.time_mode.currentData(); existing=self.time_execution.currentData()=='existing'
        if mode!='split' and existing:
            self.time_execution.setCurrentIndex(0); existing=False
        widgets=[self.time_count,self.cuts,self.include_full,self.ratio,self.is_months,self.oos_months,self.step_months,self.rank_metric,self.rank_mode,self.rank_value,self.rank_order,self.rank_sample]
        visible=set()
        if mode=='split': visible.update([self.time_count,self.cuts,self.include_full])
        elif mode=='is_oos': visible.add(self.ratio)
        else: visible.update([self.is_months,self.oos_months,self.step_months])
        if mode!='split': visible.update([self.rank_metric,self.rank_mode,self.rank_value,self.rank_order,self.rank_sample])
        self._show_rows(self.time_form,widgets,visible)
        self.time_notice.setText('既有 FULL：延續原持倉，只切割實際淨值，不重新回測。' if existing else '獨立回測：各期重新初始化資金、持倉；使用既有行情缺漏與運算設定，指標暖機依現有引擎。'+(' IS 按各策略平均績效及所選 IS 樣本規則排名；OOS 只執行鎖定參數。' if mode!='split' else ''))

    def _choose_filter(self, field):
        if field not in self.data: return
        vals=sorted(self.data[field].dropna().unique(),key=str)
        names={}
        if field=='run_id' and 'environment_name' in self.data:
            names=self.data.drop_duplicates('run_id').set_index('run_id')['environment_name'].to_dict()
        ok,selected=multiselect(self,self._label(field),[(f'{names[v]} | {v}' if v in names else str(v),v) for v in vals],self.filters.get(field))
        if ok:
            self.filters[field]=None if len(selected)==len(vals) else selected
            self.filter_buttons[field].setText('全部' if self.filters[field] is None else f'{len(selected)} 項')
            self._group_cache=None; self._refresh_daily()

    def _choose_fixed(self):
        try:
            frame=self._filtered(apply_fixed=False)
            value=choose_fixed_parameters(self,frame,self.fixed)
            if value is not None:
                self.fixed=value; self.fixed_button.setText(f'已固定 {len(value)} 項'); self._group_cache=None; self._refresh_daily()
        except Exception as exc: self.info.setText(str(exc))

    def _choose_keys(self):
        options=[(self._label(k),k) for k in self._dimensions() if k not in ('run_id','environment_name','study_id',self.dim.currentData())]
        ok,result=multiselect(self,'配對識別欄位（同一組內可彙整多筆）',options,self._pair_keys)
        if ok: self._pair_keys=result; self.key_button.setText(f'{len(result)} 個配對欄位')

    def _choose_matrix(self):
        ok,result=multiselect(self,'相關矩陣數值變數',[(self._label(k),k) for k in self._numerics()],self._matrix_fields)
        if ok: self._matrix_fields=result; self.matrix_button.setText(f'{len(result)} 個數值欄位')

    def _dimensions(self):
        return [k for k in ['run_id','environment_name','instrument','strategy','backend','period','parameters','study_id','study_execution','study_period','study_role','study_fold'] if k in self.data and self.data[k].notna().any() and not self.data[k].astype(str).eq('').all()] + [k for k in self.data if k.startswith('param:') and self.data[k].notna().any()]

    def _numerics(self):
        return [k for k in self.data if (k in METRICS or k.startswith('param:') or k in ('holding_return_pct','excess_return_pct','alpha_pct','beta','information_ratio','observations')) and stats.numeric(self.data[k]).notna().any()]

    def _dimension_changed(self,*_):
        dim=self.dim.currentData()
        if dim not in self.data: return
        groups=sorted(self.data[dim].dropna().unique(),key=str)
        for w in (self.gx,self.gy): reset_combo(w,[(str(v),v) for v in groups])
        if self.gx.currentData()==self.gy.currentData() and len(groups)>1: self.gy.setCurrentIndex(1)
        # Across strategies or parameters, match stocks and period, not strategy-specific parameter names.
        base=['instrument','strategy','parameters','backend','period']
        if dim in ('run_id','environment_name','period','study_period','study_role','study_fold','study_id','study_execution'): base.remove('period')
        if dim=='strategy': base=[k for k in base if k not in ('strategy','parameters','backend')]
        if dim=='instrument': base.remove('instrument')
        if dim=='backend': base.remove('backend')
        if dim=='parameters' or str(dim).startswith('param:'):
            base.remove('parameters')
            if str(dim).startswith('param:'):
                base += [k for k in self._dimensions() if k.startswith('param:') and k!=dim and self.data[k].notna().all()]
        self._pair_keys={k for k in base if k in self.data and k!=dim}; self.key_button.setText(f'{len(self._pair_keys)} 個配對欄位')

    def _refresh_daily(self):
        if self.mode.currentData()!='corr' or self.corr_mode.currentData()!='daily': return
        try: frame=self._filtered()
        except Exception: frame=pd.DataFrame()
        items=[]
        for i,r in frame.iterrows():
            if Path(str(r.get('_source_file',''))).suffix.lower()=='.duckdb':
                items.append((f"{r.get('environment_name','')} | {r['instrument']} | {r['strategy']} | {r['task_id']}",str(i)))
        for w in (self.daily_a,self.daily_b): reset_combo(w,items)
        if self.daily_a.currentData()==self.daily_b.currentData() and len(items)>1: self.daily_b.setCurrentIndex(1)

    def _filtered(self,apply_fixed=True):
        frame=self.data
        for k,values in self.filters.items():
            if values is not None and k in frame: frame=frame.loc[frame[k].isin(values)]
        if apply_fixed:
            for k,v in self.fixed.items():
                field='param:'+k
                if field not in frame: raise ValueError('缺少固定參數 '+k)
                try: mask=stats.numeric(frame[field]).eq(float(v))
                except (ValueError,TypeError): mask=frame[field].astype(str).eq(str(v))
                frame=frame.loc[mask]
        if self.common.isChecked():
            runs=self.filters.get('run_id')
            if runs is None:
                selected_runs=self.raw_data
                for key in ('study_id','study_execution','study_role'):
                    if self.filters.get(key) is not None and key in selected_runs:
                        selected_runs=selected_runs.loc[selected_runs[key].isin(self.filters[key])]
                runs=selected_runs['run_id'].unique()
            frame=stats.common_runs(frame,runs)
        if frame.empty: raise ValueError('篩選後沒有有效結果。')
        return frame

    def load_results(self):
        paths=choose_files(self.settings,self)
        if paths: self.load_paths(paths)
    def load_folder(self):
        paths=choose_directory(self.settings,self)
        if paths: self.load_paths(paths)
    def append_results(self):
        paths=choose_files(self.settings,self)
        if paths: self.load_paths(paths,append=True)
    def load_paths(self,paths,append=False):
        try:
            frame,duplicates,errors=read_results(paths,self.raw_data if append else None)
            self.set_results(frame)
            self.info.setText(f'載入 {len(frame):,} 組；成功 {len(self.data):,} 組；重複跳過 {duplicates:,}；失敗檔案 {len(errors)}。')
            self.info.setToolTip('\n'.join(errors)); return True
        except Exception as exc: self.info.setText(str(exc)); return False
    def clear_results(self):
        self.set_results(pd.DataFrame()); self._clear_outputs(); self.result_info.setText('尚未載入結果')
        self._study_results=pd.DataFrame()
        for name in ('result','summary','paired','decay'): self.time_models[name].set_frame(pd.DataFrame())
    def set_results(self,frame):
        self.raw_data=frame.reset_index(drop=True).copy()
        self.data=self.raw_data.loc[self.raw_data['status'].eq('completed')].copy() if 'status' in self.raw_data else pd.DataFrame()
        self.filters.clear(); self.fixed={}; self.fixed_button.setText('選擇固定參數')
        for w in self.filter_buttons.values(): w.setText('全部')
        self._revision+=1; self._group_cache=None; self._matrix_fields=None; self._clear_outputs()
        dims=self._dimensions(); nums=self._numerics(); dimension_items=[(self._label(k),k) for k in dims]; num_items=[(self._label(k),k) for k in nums]
        for w in (self.x,self.layer,self.dim): reset_combo(w,dimension_items)
        reset_combo(self.y,[('不分組',None),*dimension_items])
        for w in (self.metric,self.cx,self.cy): reset_combo(w,num_items)
        if self.x.currentData() not in dims or self.x.currentData()=='run_id':
            param=next((k for k in dims if k.startswith('param:')),None)
            if param: self.x.setCurrentIndex(self.x.findData(param))
        if self.metric.findData('cagr_pct')>=0: self.metric.setCurrentIndex(self.metric.findData('cagr_pct'))
        if self.cx.currentData()==self.cy.currentData() and len(nums)>1: self.cy.setCurrentIndex(1)
        self._dimension_changed(); self._refresh_daily(); self._update_controls()
        if 'study_id' in self.raw_data and self.raw_data['study_id'].fillna('').astype(str).ne('').any():
            self.refresh_study_results(silent=True)
        self.info.setText(f'已載入 {len(self.raw_data):,} 組；成功 {len(self.data):,} 組')

    def _clear_plot(self):
        while self.plot_layout.count():
            item=self.plot_layout.takeAt(0); w=item.widget()
            if w is not None: w.deleteLater()
        self.figure=None; self._chart_host=None
    def _clear_outputs(self):
        self._clear_plot(); self._table_frames={}
        for model in self.models.values(): model.set_frame(pd.DataFrame())
    def _table(self,name,frame,metric=None,percent=False):
        self._table_frames[name]=frame.copy(); model=self.models[name]; model.digits=self._digits(); model.language=self._language(); model.value_metric=metric; model.percent=percent; model.set_frame(frame)
    def _canvas(self):
        self._clear_plot(); self.figure=Figure(constrained_layout=True); canvas=InteractiveCanvas(self.figure); canvas.digits=self._digits()
        self.plot_layout.addWidget(NavigationToolbar2QT(canvas,self.plot_page)); self.plot_layout.addWidget(canvas,1)
        return self.figure.add_subplot(111),canvas
    @staticmethod
    def _matrix_table(matrix, title='分組'):
        out=matrix.copy(); out.index.name=title; return out.reset_index()
    @staticmethod
    def _ticks(ax,axis,values):
        stride=max(1,int(np.ceil(len(values)/16))); ids=list(range(0,len(values),stride)); names=[str(values[i]) for i in ids]
        if axis=='x': ax.set_xticks(ids,names,rotation=35,ha='right')
        else: ax.set_yticks(ids,names)
    def _heat(self,ax,matrix,corr=False):
        a=matrix.to_numpy(float); image=ax.imshow(np.ma.masked_invalid(a),aspect='auto',origin='lower',interpolation='nearest',cmap='RdBu_r' if corr else 'viridis',vmin=-1 if corr else None,vmax=1 if corr else None)
        self._ticks(ax,'x',[self._label(c) for c in matrix.columns] if corr else list(matrix.columns)); self._ticks(ax,'y',[self._label(c) for c in matrix.index] if corr else list(matrix.index)); self.figure.colorbar(image,ax=ax)
        if a.size<=120:
            for i,j in np.ndindex(a.shape):
                if np.isfinite(a[i,j]): ax.text(j,i,f'{a[i,j]:.{self._digits()}f}',ha='center',va='center',fontsize=8,color='white' if image.norm(a[i,j])<.35 else 'black')
        def coord(x,y):
            i,j=int(round(y)),int(round(x))
            return f'{matrix.index[i]} / {matrix.columns[j]} : {a[i,j]:.{self._digits()}f}' if 0<=i<a.shape[0] and 0<=j<a.shape[1] else ''
        ax.format_coord=coord

    def _group_key(self):
        return (self._revision,self.x.currentData(),self.y.currentData(),self.metric.currentData(),self.agg.currentData(),self.quantile.value(),self.common.isChecked(),repr(self.filters),repr(self.fixed))
    def _redisplay(self,*_):
        if self.mode.currentData()=='group' and self._group_cache and self._group_cache[0]==self._group_key() and self.view.currentData() in ('table','heatmap','line','bar'):
            self.draw()
    def draw(self):
        try:
            self._clear_outputs(); frame=self._filtered()
            if self.mode.currentData()=='corr': self._draw_correlation(frame); return
            kind=self.view.currentData(); metric=self.metric.currentData(); x=self.x.currentData(); y=self.y.currentData(); method=self.agg.currentData()
            if metric not in frame: raise ValueError('請選擇有效數值欄位')
            if kind=='composition':
                f=frame.loc[stats.numeric(frame[metric]).notna()].sort_values(metric,ascending=self.sort.currentData(),kind='stable')
                if self.scope.currentData()=='count': f=f.head(self.range.value())
                if self.scope.currentData()=='percent': f=f.head(max(1,int(np.ceil(len(f)*self.range.value()/100))))
                self._chart_host=CompositionView(f,frame,metric,self.sort.currentData(),self.color_mode.currentData(),language=self._language(),digits=self._digits()); self.plot_layout.addWidget(self._chart_host); self._table('values',f.drop(columns=['_source_file'],errors='ignore')); self.output_tabs.setCurrentIndex(0); self.result_info.setText(f'成分圖 | {len(f)} 筆'); return
            if kind=='layer_heatmap':
                layer=self.layer.currentData()
                if len({x,y,layer})!=3 or None in (x,y,layer): raise ValueError('分層熱力圖需要三個不同維度')
                if method not in ('mean','median','min','max','std','count','var'): raise ValueError('分層熱力圖不支援此彙整方式')
                self._chart_host=LayerHeatmapView(frame,x,y,layer,metric,method,language=self._language(),digits=self._digits()); self.plot_layout.addWidget(self._chart_host); self.output_tabs.setCurrentIndex(0); self.result_info.setText(f'分層熱力圖 | {len(frame)} 筆'); return
            if kind in ('histogram','scatter','box'):
                self._draw_raw(frame,kind,x,y,metric); return
            if self._group_cache and self._group_cache[0]==self._group_key(): _,matrix,counts,valid_frame=self._group_cache
            else:
                matrix,counts,valid_frame=stats.group_matrix(frame,x,y,metric,method,self.quantile.value()/100)
                self._group_cache=(self._group_key(),matrix,counts,valid_frame)
            percent=method=='positive' or (metric in (PERCENT_KEYS | {'holding_return_pct'}) and method not in ('count','var'))
            total=matrix.copy(); totals_count=counts.copy(); col='整體（原始樣本）'
            group_y=y or '__overall__'
            total[col]=[stats.aggregate(valid_frame.loc[valid_frame[group_y].eq(i),metric],method,self.quantile.value()/100) for i in matrix.index]
            totals_count[col]=[stats.numeric(valid_frame.loc[valid_frame[group_y].eq(i),metric]).count() for i in counts.index]
            total.loc['整體（原始樣本）']=[stats.aggregate(valid_frame.loc[valid_frame[x].eq(c),metric],method,self.quantile.value()/100) for c in matrix.columns]+[stats.aggregate(valid_frame[metric],method,self.quantile.value()/100)]
            totals_count.loc['整體（原始樣本）']=[stats.numeric(valid_frame.loc[valid_frame[x].eq(c),metric]).count() for c in counts.columns]+[stats.numeric(valid_frame[metric]).count()]
            self._table('values',self._matrix_table(total,self._label(y) if y else '分組'),'count' if method=='count' else metric,percent)
            self._table('counts',self._matrix_table(totals_count,self._label(y) if y else '分組'),'count')
            overall=stats.aggregate(valid_frame[metric],method,self.quantile.value()/100)
            overall_text='不適用' if pd.isna(overall) else f'{overall:.{self._digits()}f}'+('%' if percent else '')
            self.result_info.setText(f'{self._label(metric)}｜{self.agg.currentText()}｜有效值 {stats.numeric(valid_frame[metric]).count():,}／{len(frame):,}｜整體 {overall_text}；總計由原始樣本重算。')
            if kind=='table': self.output_tabs.setCurrentIndex(1); return
            ax,canvas=self._canvas()
            if kind=='heatmap': self._heat(ax,matrix)
            else:
                pos=np.arange(len(matrix.columns))
                for i,(name,row) in enumerate(matrix.iterrows()):
                    if kind=='line': ax.plot(pos,row.to_numpy(float),marker='o',label=str(name))
                    else:
                        width=.8/max(1,len(matrix)); ax.bar(pos+(i-(len(matrix)-1)/2)*width,row.to_numpy(float),width,label=str(name))
                self._ticks(ax,'x',list(matrix.columns)); ax.legend(loc='best')
            ax.set_xlabel(self._label(x)); ax.set_ylabel(self._label(y) if kind=='heatmap' and y else self._label(metric)); canvas.draw_idle(); self.output_tabs.setCurrentIndex(0)
        except Exception as exc: self.result_info.setText(str(exc))

    def _draw_raw(self,frame,kind,x,y,metric):
        ax,canvas=self._canvas()
        if kind=='histogram':
            values=stats.numeric(frame[metric]).dropna(); ax.hist(values,bins='auto'); ax.set_xlabel(self._label(metric)); ax.set_ylabel(display_name("count",self._language())); self._table('values',pd.DataFrame({metric:values}))
        elif kind=='scatter':
            paired=stats.paired_variables(frame,x,metric)
            if paired.empty: raise ValueError('散布圖需要兩個有效數值欄位；請選擇數值 X 軸。')
            ax.scatter(paired.X,paired.Y,s=8,alpha=.6); ax.set_xlabel(self._label(x)); ax.set_ylabel(self._label(metric)); self._table('pairs',paired.join(frame[['run_id','task_id','instrument','strategy']]))
        else:
            cols=list(dict.fromkeys([x,metric]+([y] if y else []))); f=frame[cols].copy(); f[metric]=stats.numeric(f[metric]); f=f.dropna()
            if f.empty: raise ValueError('沒有有效數值')
            groups=list(f.groupby([x,y] if y else x,observed=True,sort=True)[metric]); ax.boxplot([v.to_numpy() for _,v in groups],positions=np.arange(len(groups))); self._ticks(ax,'x',[k for k,_ in groups]); ax.set_ylabel(self._label(metric)); self._table('values',f)
        canvas.draw_idle(); self.output_tabs.setCurrentIndex(0); self.result_info.setText(f'{self.view.currentText()}｜篩選後 {len(frame):,} 組')

    def _draw_correlation(self,frame):
        kind=self.corr_mode.currentData(); method=self.corr_method.currentData(); names=None; counts=None
        if kind=='daily':
            from backend.research.batch_duckdb import read_equity
            ia,ib=self.daily_a.currentData(),self.daily_b.currentData()
            if ia is None or ib is None or ia==ib: raise ValueError('請選擇兩組不同 DuckDB FULL 任務')
            a,b=frame.loc[int(ia)],frame.loc[int(ib)]
            # Align NAV dates first, then calculate returns over identical intervals.
            pairs=stats.matched_daily_returns(stats.daily_nav(read_equity(a['_source_file'],a['task_id'])),stats.daily_nav(read_equity(b['_source_file'],b['task_id']))); names=('任務 A 觀測期間報酬率','任務 B 觀測期間報酬率')
        elif kind=='pair':
            x,y=self.cx.currentData(),self.cy.currentData(); pairs=stats.paired_variables(frame,x,y); names=(self._label(x),self._label(y))
        elif kind=='matrix':
            fields=[c for c in self._numerics() if self._matrix_fields is None or c in self._matrix_fields]
            if len(fields)<2: raise ValueError('至少選擇兩個數值變數')
            matrix=frame[fields].apply(stats.numeric)
        else:
            dim=self.dim.currentData(); keys=sorted(self._pair_keys or []); metric=self.metric.currentData()
            matrix,counts=stats.group_series(frame,dim,metric,keys,self.corr_agg.currentData())
            if kind=='group_pair':
                x,y=self.gx.currentData(),self.gy.currentData()
                if x==y or x not in matrix or y not in matrix: raise ValueError('請選擇兩個有效組別')
                pairs=matrix[[x,y]].dropna(); pairs.columns=['X','Y']; names=(str(x),str(y))
        if kind in ('matrix','group_matrix'):
            if len(matrix.columns)<2: raise ValueError('至少需要兩個組別')
            r,p,n=stats.correlation_matrix(matrix,method)
            self._table('values',self._matrix_table(r),'correlation'); self._table('pvalues',self._matrix_table(p),'p'); self._table('counts',self._matrix_table(n),'count')
            self._table('pairs',matrix.reset_index()); ax,canvas=self._canvas(); self._heat(ax,r,corr=True); canvas.draw_idle()
            self.result_info.setText(f'{self.corr_method.currentText()} 相關矩陣｜逐對有效樣本；P 值為未調整的探索性檢定，樣本相依時不可直接推論。')
        else:
            r,p,n=stats.correlation(pairs.X,pairs.Y,method); self._table('values',pd.DataFrame([{'相關係數':r,'P 值':p,'配對樣本數':n}]))
            details=pairs.join(frame[['run_id','task_id','instrument','strategy']]) if kind=='pair' else pairs.reset_index()
            self._table('pairs',details)
            if counts is not None: self._table('counts',counts.reset_index())
            ax,canvas=self._canvas(); ax.scatter(pairs.X,pairs.Y,s=9,alpha=.6); ax.set_xlabel(names[0]); ax.set_ylabel(names[1]); canvas.draw_idle()
            self.result_info.setText(f'{self.corr_method.currentText()} = {r:.{self._digits()}f}｜P = {p:.6g}｜配對 N = {n:,}；常數／不足三筆不估計。P 值未調整，時間序列或重複股票相依時僅供探索。'+(' 僅配對起迄觀測日相同的報酬區間。' if kind=='daily' else ''))
        self.output_tabs.setCurrentIndex(0)

    def _set_env(self,env,source):
        self._study_env=env
        if env.get('start_date'): self.start.setDate(QDate.fromString(env['start_date'],'yyyy-MM-dd'))
        if env.get('end_date'): self.end.setDate(QDate.fromString(env['end_date'],'yyyy-MM-dd'))
        self.env_info.setText(f'{source}｜{len(env.get("instruments") or [env["instrument"]])} 檔股票｜獨立 ENV 快照')
    def _current_env(self):
        try: self._set_env(self.window().backtest_page._collect_environment_v2(),'目前回測環境')
        except Exception as exc: self.time_info.setText(str(exc))
    def _file_env(self):
        from backend.backtest.backtest_environment import load_environment
        path,_=QFileDialog.getOpenFileName(self,'載入 ENV',str(self.settings.output_directory('environments')),'ENV (*.json *.env)')
        if path:
            try: self._set_env(load_environment(path),Path(path).name)
            except Exception as exc: self.time_info.setText(str(exc))
    def _plan(self):
        return stats.periods(text_date(self.start),text_date(self.end),mode=self.time_mode.currentData(),count=self.time_count.value(),ratio=self.ratio.value(),cuts=[v.strip() for v in self.cuts.text().split(',') if v.strip()],is_months=self.is_months.value(),oos_months=self.oos_months.value(),step_months=self.step_months.value(),full=self.include_full.isChecked())
    def _preview(self):
        try:
            self._time_plan=self._plan(); model=self.time_models['plan']; model.set_frame(pd.DataFrame(self._time_plan)); self.time_tabs.setCurrentIndex(0)
            self.time_info.setText(f'{len(self._time_plan)} 個期間；相鄰分割使用不重疊的日期。OOS 任務數待 IS 結果鎖定後確定。')
            return self._time_plan
        except Exception as exc: self.time_info.setText(str(exc)); return None
    def _submit_time(self, checked=False, *, start=False):
        try:
            plan=self._preview()
            if not plan: return
            if self.time_execution.currentData()=='existing': self._cut_existing(plan); return
            if self._study_env is None: raise ValueError('請先擷取目前 ENV 或載入 ENV。')
            selection=dict(metric=self.rank_metric.currentData(),mode=self.rank_mode.currentData(),value=self.rank_value.value(),ascending=self.rank_order.currentData(),sample=self.rank_sample.currentData())
            queue=self.window().task_queue_page
            if selection['mode']=='top_n' and (selection['value']<1 or int(selection['value'])!=selection['value']): raise ValueError('前 N 組必須為正整數')
            if selection['mode']=='top_pct' and not 0<selection['value']<=100: raise ValueError('前 N% 須介於 0 至 100%')
            if start and queue.files.count() and QMessageBox.question(self,'開始序列','佇列已有任務；加入後會從佇列開頭依序執行。是否繼續？',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes: return
            study=queue.add_study(self._study_env,plan,selection)
            self._active_study=study
            if start:
                win=self.window(); win.nav.setCurrentRow(win._navigation_pages.index(3)); queue.start()
            self.time_info.setText(f'研究 {study} 已加入 {len(plan)} 個 ENV。到股票回測頁開始序列任務；結果將自動接入自訂分析。')
        except Exception as exc: self.time_info.setText(str(exc))
    def _cut_existing(self,plan):
        from backend.research.batch_duckdb import read_equity
        import uuid
        frame=self._filtered(); rows=[]; errors=[]; study=uuid.uuid4().hex[:12]
        for _,r in frame.iterrows():
            try:
                path=str(r.get('_source_file',''))
                if Path(path).suffix.lower()!='.duckdb': raise ValueError('無 FULL DuckDB')
                nav=stats.daily_nav(read_equity(path,r['task_id']))
                if nav.empty: raise ValueError('無資產資料')
                for period in plan:
                    # Refuse periods outside original coverage; no fabricated pre/post history.
                    raw_period=str(r.get('period','')).split(' ~ ')
                    if len(raw_period)==2 and raw_period[0]!='?':
                        if period['start']<raw_period[0] or period['end']>raw_period[1]: continue
                    elif period['start']<str(nav.index[0]) or period['end']>str(nav.index[-1]): continue
                    m=stats.segment_metrics(nav,period['start'],period['end'],r.get('_initial_cash'))
                    if not m['observations']: continue
                    row=r.to_dict(); row.update({k:np.nan for k in (*METRICS,'holding_return_pct','excess_return_pct','alpha_pct','beta','information_ratio')}); row.update(m)
                    row.update(run_id=f'{r["run_id"]}_{study}_{period["name"]}',task_id=str(r['task_id']),period=f'{period["start"]} ~ {period["end"]}',study_id=study,study_execution=study,study_period=period['name'],study_role=period['role'],study_fold=period['fold'],environment_name=f'{r.get("environment_name","")} / {period["name"]}',_source_file='')
                    rows.append(row)
            except Exception as exc: errors.append(f'{r.get("task_id")}: {exc}')
        self._study_results=pd.DataFrame(rows)
        if not rows: raise ValueError('沒有可切割的 FULL 資料；'+ '; '.join(errors[:5]))
        self.time_models['result'].set_frame(self._study_results[[k for k in ('study_period','instrument','strategy','parameters','observations','total_return_pct','cagr_pct','max_drawdown_pct','sharpe') if k in self._study_results]])
        summary=self._study_results.groupby('study_period')[['total_return_pct','cagr_pct','max_drawdown_pct','sharpe']].agg(['mean','median','std','count'])
        summary.columns=[' '.join(c) for c in summary.columns]; self.time_models['summary'].set_frame(summary.reset_index())
        self.time_tabs.setCurrentIndex(1); self.time_info.setText(f'切割完成 {len(rows):,} 組；{len(errors)} 筆無法讀取。淨值延續原持倉，不等同獨立回測；交易統計不重新分配。'); self.time_info.setToolTip('\n'.join(errors))
    def refresh_study_results(self, checked=False, silent=False):
        try:
            if 'study_id' not in self.raw_data: raise ValueError('未載入研究結果')
            frame=self.raw_data.loc[self.raw_data.study_id.fillna('').astype(str).ne('')].copy()
            if self._active_study and self._active_study in set(frame.study_id):
                frame=frame.loc[frame.study_id.eq(self._active_study)]
            if frame.empty: raise ValueError('未載入研究結果')
            cols=[k for k in ('study_id','study_execution','study_period','study_role','study_fold','instrument','strategy','parameters','status',*METRICS,'excess_return_pct') if k in frame]
            self.time_models['result'].set_frame(frame[cols].reset_index(drop=True))
            self.time_models['summary'].set_frame(stats.study_summary(frame))
            for name in ('paired','decay'): self.time_models[name].set_frame(pd.DataFrame())
            if frame.study_role.eq('oos').any():
                pairs,decay=stats.matched_study(frame,self.rank_metric.currentData())
                self.time_models['paired'].set_frame(pairs); self.time_models['decay'].set_frame(decay)
            if not silent:
                self.time_tabs.setCurrentIndex(2)
                self.time_info.setText(f'研究結果 {len(frame):,} 組；IS/OOS 配對僅含鎖定且成功的 OOS 樣本，排名相關不代表全部 IS 候選。')
        except Exception as exc:
            if not silent: self.time_info.setText(str(exc))

    def _use_segments(self):
        if self._study_results.empty: self.time_info.setText('尚無切割結果'); return
        self.set_results(pd.concat([self.raw_data,self._study_results],ignore_index=True).drop_duplicates(['run_id','task_id'])); self.chart_tabs.setCurrentIndex(0)
    def save_table(self):
        try:
            if self.chart_tabs.currentIndex()==1:
                model=self.time_models[('plan','result','summary','paired','decay')[self.time_tabs.currentIndex()]]; frame=model.frame
            else:
                key={1:'values',2:'counts',3:'pvalues',4:'pairs'}.get(self.output_tabs.currentIndex(),'values'); frame=self._table_frames.get(key,pd.DataFrame())
            if frame.empty: raise ValueError('沒有可匯出的表格')
            path,_=QFileDialog.getSaveFileName(self,'匯出表格',str(self.settings.output_directory('exports')/'analysis.csv'),'CSV (*.csv)')
            if path: frame.rename(columns=lambda k:self._label(k)).to_csv(path,index=False,encoding='utf-8-sig'); self.info.setText('已匯出 '+path)
        except Exception as exc: self.info.setText(str(exc))
    def save_figure(self):
        try:
            figure=self.figure or getattr(self._chart_host,'figure',None)
            if figure is None: raise ValueError('尚無可匯出圖表')
            path,_=QFileDialog.getSaveFileName(self,'匯出圖表',str(self.settings.output_directory('exports')/'analysis.png'),'PNG (*.png);;PDF (*.pdf)')
            if path: figure.savefig(path); self.info.setText('已匯出 '+path)
        except Exception as exc: self.info.setText(str(exc))
