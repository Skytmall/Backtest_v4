"""Selective result export dialog, sharing result-series definitions with charts."""
from pathlib import Path
from datetime import datetime
import json, re, uuid
from collections import OrderedDict
from types import SimpleNamespace
import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QLabel,QCheckBox,QSpinBox,QGroupBox,QGridLayout,QDialogButtonBox,QPushButton,QFileDialog,QMessageBox,QProgressDialog,QApplication,QScrollArea,QWidget)
from backend.research.result_xlsx import TABLES, METRIC_FIELDS, WorkbookStream, detail_tables, identity_frame

class ResultExportDialog(QDialog):
    def __init__(self,page,parent=None):
        super().__init__(parent or page); self.page=page
        self.setWindowTitle('批次匯出回測數值'); self.resize(630,670)
        layout=QVBoxLayout(self); self.scope=QComboBox()
        for text,key in [('目前選取的回測組合','current'),('表格多選組合','selected'),('目前分類及篩選後的組合','filtered'),('全部回測組合','all')]: self.scope.addItem(text,key)
        self.scope.setCurrentIndex(2); layout.addWidget(QLabel('匯出範圍')); layout.addWidget(self.scope)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); body=QWidget(); inner=QVBoxLayout(body); scroll.setWidget(body); layout.addWidget(scroll,1)
        self.checks={}
        groups=[('基本績效',('metrics','parameters')),('績效時間序列',('equity','cumulative','excess','daily','monthly','annual','drawdown','volatility','sharpe','invested')),('交易統計',('trades','profit','daily_hist','trade_hist')),('行情及指標',('market','indicators','holding')),('詳細資料',('fills','assets','rejections','orders','quality','environment'))]
        for label,keys in groups:
            box=QGroupBox(label); grid=QGridLayout(box)
            for i,key in enumerate(keys):
                cb=QCheckBox(TABLES[key]); cb.setChecked(key in ('metrics','parameters')); self.checks[key]=cb; grid.addWidget(cb,i//2,i%2)
            inner.addWidget(box)
        row=QHBoxLayout()
        for name,val in [('全選',True),('清除',False)]:
            b=QPushButton(name); b.clicked.connect(lambda _=False,v=val:[cb.setChecked(v) for cb in self.checks.values()]); row.addWidget(b)
        layout.addLayout(row)
        self.window=QSpinBox(); self.window.setRange(2,1000); self.window.setValue(page.performance_charts.window_size.value()); layout.addWidget(QLabel('滾動觀察日數')); layout.addWidget(self.window)
        self.mode=QComboBox()
        for text,key in [('單一 XLSX，各類資料分工作表','one'),('每個批次獨立 XLSX','batch'),('每個組合獨立 XLSX','task')]: self.mode.addItem(text,key)
        layout.addWidget(self.mode)
        self.join=QCheckBox('合併同一回測組合的相容日序列（原始行情及成交仍獨立）'); layout.addWidget(self.join)
        layout.addWidget(QLabel('純數值，不使用 Excel COM；缺漏資料另列註記。'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
    def export(self):
        if not self.exec(): return
        p=self.page; keys=[k for k,cb in self.checks.items() if cb.isChecked()]
        if not keys: return
        scope=self.scope.currentData(); table=p.batch_table
        ids=list(dict.fromkeys(int(table.item(i,0).data(Qt.ItemDataRole.UserRole)) for i in range(table.rowCount()) if table.item(i,0) is not None and (scope!='filtered' or not table.isRowHidden(i))))
        if scope=='current': ids=[p._selected_result_index] if p._selected_result_index is not None else []
        elif scope=='selected': ids=list(dict.fromkeys(int(table.item(i.row(),0).data(Qt.ItemDataRole.UserRole)) for i in table.selectionModel().selectedRows() if not table.isRowHidden(i.row())))
        if not ids:
            QMessageBox.information(p,'匯出','沒有符合範圍的回測組合'); return
        mode=self.mode.currentData()
        if mode=='one':
            path,_=QFileDialog.getSaveFileName(p,'匯出 XLSX',str(p.settings.output_directory('exports')/'backtest_values.xlsx'),'Excel (*.xlsx)')
            if not path: return
            output=Path(path).with_suffix('.xlsx')
        else:
            path=QFileDialog.getExistingDirectory(p,'選擇匯出資料夾',str(p.settings.output_directory('exports')))
            if not path: return
            output=Path(path)/('backtest_values_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]); output.mkdir()
        from backend.research.batch_research_result import result_row
        from backend.backtest.benchmark_analysis import hold_key,buy_and_hold
        options=p.settings.effective()['indicator_research']; lang=options['excel_language']; digits=options['excel_decimal_places']
        progress=QProgressDialog('匯出回測數值','停止後續匯出',0,len(ids),p); progress.setWindowModality(Qt.WindowModality.ApplicationModal); progress.setMinimumDuration(0)
        saved=bool(p._saved_rows); live=p._batch_task_records or p._research_records
        if not saved and not live:
            QMessageBox.warning(p,'匯出','缺少可識別的結果資料'); return
        if mode=='batch' and saved: ids.sort(key=lambda i:str(p._saved_rows[i]['run_id']))
        # One fixed summary schema, even when strategies have different parameters.
        param_names=set()
        for i in ids:
            params=json.loads(p._saved_rows[i]['parameters']) if saved else live[i].parameters
            param_names.update('param:'+k for k in params)
        metric_columns=[*METRIC_FIELDS,*sorted(param_names)]
        metadata_cache={}; market_cache=OrderedDict()
        full_required=bool(set(keys)&{'fills','orders','rejections','assets','indicators','invested','trades','profit','trade_hist'})
        nav_required=bool(set(keys)&{'metrics','parameters','equity','cumulative','excess','daily','monthly','annual','drawdown','volatility','sharpe','daily_hist'})
        hold_required=bool(set(keys)&{'metrics','parameters','holding','equity','cumulative','excess','drawdown'})
        current=None; writer=None; seen=set(); written=[]; errors=[]; cancelled=False
        try:
            for n,i in enumerate(ids):
                progress.setValue(n); QApplication.processEvents()
                if progress.wasCanceled(): cancelled=True; break
                row=None
                if saved: row=p._saved_rows[i]
                else:
                    record=live[i]; row=result_row(record,str(getattr(p,'_export_run_id','live')),p._audits_by_instrument); row['environment_name']='本次回測'; row['period']=str(p._report_parameters.get('start_date',''))+' ~ '+str(p._report_parameters.get('end_date',''))
                group='all' if mode=='one' else str(row['run_id']) if mode=='batch' else f'{n+1:06d}_{row["task_id"]}'
                if group!=current:
                    if writer is not None: writer.save(); written.append(str(writer.path))
                    file=output if mode=='one' else output/(re.sub(r'[^\w.-]','_',group)[:100]+'.xlsx')
                    writer=WorkbookStream(file,lang,digits); current=group; seen=set()
                try:
                    result=market=holding=None; env={}; audit={}
                    if saved:
                        from backend.research.batch_duckdb import read_metadata,restore_result,read_market,read_equity
                        source=Path(row['_source_file']); db=source if source.suffix.lower()=='.duckdb' else source.with_name('results.duckdb')
                        if db.is_file():
                            if db not in metadata_cache: metadata_cache[db]=read_metadata(db)
                            meta=metadata_cache[db]; env=meta['environment']; audit=meta.get('audits',{}).get(row['instrument'],{})
                            if row.get('status')=='completed':
                                if full_required: result=restore_result(db,str(row['task_id']))
                                elif nav_required:
                                    try: result=SimpleNamespace(equity_curve=read_equity(db,str(row['task_id'])))
                                    except ValueError: result=None # SUMMARY has no daily NAV
                            cache_key=(str(db),row['instrument'])
                            if cache_key not in market_cache:
                                holding=read_market(db,hold_key(row['instrument'])) if hold_required else None
                                market=read_market(db,row['instrument']) if 'market' in keys or (hold_required and holding is None) else None
                                market_cache[cache_key]=(market,holding)
                                if len(market_cache)>8: market_cache.popitem(last=False)
                            market,holding=market_cache[cache_key]; market_cache.move_to_end(cache_key)
                        elif source.with_name('metadata.json').is_file():
                            meta=json.loads(source.with_name('metadata.json').read_text(encoding='utf-8-sig')); env=meta.get('environment',{}); audit=meta.get('audits',{}).get(row['instrument'],{})
                    else:
                        result=record.result; env=p._research_environment or p._report_parameters; audit=p._audits_by_instrument.get(row['instrument'],{}); market=p._market_frames.get(row['instrument']); holding=p._market_frames.get(hold_key(row['instrument']))
                        if market is None and len(live)==1: market=p._market_frame
                    if holding is None and market is not None and env.get('initial_cash') is not None: holding=buy_and_hold(market,env['initial_cash'],env.get('commission_rate',0))
                    daily_join=None
                    for key,frame in detail_tables(row,result,market,holding,env,audit,keys,self.window.value()):
                        if key in ('metrics','parameters'): frame=frame.reindex(columns=metric_columns)
                        if key in ('market','holding'):
                            shared=(str(row['run_id']),str(row['instrument']),key)
                            if shared in seen: continue
                            seen.add(shared)
                        if self.join.isChecked() and key in ('equity','cumulative','excess','daily','drawdown','volatility','sharpe') and 'date' in frame and not frame.date.duplicated().any():
                            cols=[c for c in frame.columns if c not in ('run_id','task_id','environment_name','instrument','strategy','backend','period','date')]
                            block=frame[['date',*cols]].rename(columns={c:key+'_'+c for c in cols})
                            daily_join=block if daily_join is None else daily_join.merge(block,on='date',how='outer',validate='one_to_one')
                        else: writer.append(key,frame)
                    if daily_join is not None: writer.append('daily_join',identity_frame(daily_join.sort_values('date'),row))
                except Exception as exc:
                    errors.append(str(row['task_id'])+': '+str(exc)); writer.append('notes',identity_frame(pd.DataFrame([{'table':'export','note':str(exc)}]),row))
            if writer is not None: writer.save(); written.append(str(writer.path))
            progress.setValue(len(ids)); progress.close()
            QMessageBox.information(p,'匯出結果',f'已儲存 {len(written)} 份 XLSX；異常 {len(errors)} 組'+('；使用者停止' if cancelled else '')+'\n'+str(output))
        except Exception as exc:
            progress.close(); QMessageBox.warning(p,'匯出失敗',str(exc))
