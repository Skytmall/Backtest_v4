"""Streaming values-only result export. No GUI, formulas, COM or downloads."""
from pathlib import Path
from decimal import Decimal
from datetime import datetime, date
import json, math, os, tempfile
import numpy as np
import pandas as pd
from backend.research.result_series import result_series

TABLES={
 'metrics':'績效指標','parameters':'參數回測結果','equity':'資產淨值','cumulative':'累積報酬率','excess':'累積超額報酬率','daily':'每日報酬率','monthly':'月報酬率','annual':'年度報酬率','drawdown':'回撤','volatility':'滾動波動率','sharpe':'滾動夏普比率','invested':'資金使用率','trades':'逐筆交易報酬率','profit':'逐筆交易損益','daily_hist':'日報酬率分箱統計','trade_hist':'交易報酬率分箱統計','market':'原始行情','indicators':'技術指標','holding':'Buy and Hold','fills':'成交紀錄','assets':'資產資料','rejections':'拒絕訂單','orders':'訂單紀錄','quality':'行情品質','environment':'回測環境與參數'}
LABELS={'run_id':'執行編號','task_id':'組合編號','environment_name':'批次','instrument':'股票代碼','strategy':'策略','backend':'運算後端','status':'狀態','error':'錯誤原因','parameters':'參數','date':'日期','as_of':'估值時間','year':'年度','month':'月份','return_pct':'報酬率','total_return_pct':'總報酬率','max_drawdown_pct':'最大回撤','cagr_pct':'年化複合報酬率','sharpe':'夏普比率','completed_trades':'交易次數','win_rate':'勝率','average_trade_return_pct':'平均交易報酬率','profit_factor':'獲利因子','annual_trade_count_mean':'年均交易次數','annual_trade_count_median':'年度交易次數中位數','final_equity':'期末資產','open':'開盤價','high':'最高價','low':'最低價','close':'收盤價','volume':'成交量','timestamp':'行情時間','available_at':'可用時間','cash':'現金','equity':'淨值','period':'期間','holding_return_pct':'持有報酬率','holding_cagr_pct':'持有年化報酬率','holding_max_drawdown_pct':'持有最大回撤','holding_sharpe':'持有夏普比率','holding_volatility_pct':'持有年化波動率','volatility_pct':'年化波動率','annual_return_gap_pct':'年化報酬差額','excess_return_pct':'超額報酬率','alpha_pct':'Alpha','beta':'Beta','information_ratio':'資訊比率','strategy_equity':'策略淨值','holding_equity':'持有淨值','strategy_return_pct':'策略報酬率','strategy_drawdown_pct':'策略回撤','holding_drawdown_pct':'持有回撤','excess_pct':'超額報酬率','trade_no':'交易編號','profit':'損益','count':'次數','bin_left_pct':'分箱下界','bin_right_pct':'分箱上界','window':'觀察日數','invested_pct':'資金使用率','quantity':'股數','price':'價格','fee':'費用','tax':'交易稅','action':'方向','order_id':'訂單編號','filled_at':'成交時間','placed_at':'下單時間','reason':'原因','trading_date':'交易日期','key':'項目','value':'內容','table':'表格','note':'註記','market_id':'行情識別碼','coverage_ratio':'覆蓋率','missing_dates':'缺漏日期','position_management':'部位管理','quantity':'股數','lookback':'回看期數','rsv_period':'RSV期間','k_period':'K平滑期數','d_period':'D平滑期數','overbought':'超買值','oversold':'超賣值','daily_join':'日序列合併','notes':'缺漏註記','timestamp_ns':'行情時間','available_at_ns':'可用時間'}
IDENTITY=('run_id','task_id','environment_name','instrument','strategy','backend','period')
PCT={'win_rate'}

METRIC_FIELDS = ('run_id','task_id','environment_name','instrument','strategy','backend','period','status','error','total_return_pct','max_drawdown_pct','cagr_pct','sharpe','volatility_pct','completed_trades','win_rate','average_trade_return_pct','profit_factor','annual_trade_count_mean','annual_trade_count_median','final_equity','holding_return_pct','holding_cagr_pct','holding_max_drawdown_pct','holding_sharpe','holding_volatility_pct','excess_return_pct','annual_return_gap_pct','alpha_pct','beta','information_ratio','coverage_ratio','missing_dates','position_management')

def is_percent(key): return key.endswith('_pct') or key in PCT

def _value(v):
    if v is None: return None
    if isinstance(v,(dict,list,tuple)): return json.dumps(v,ensure_ascii=False,default=str)
    if pd.isna(v): return None
    if isinstance(v,(pd.Timestamp,datetime,date)): return v.isoformat()
    if isinstance(v,(float,Decimal,np.floating)): return float(v) if math.isfinite(float(v)) else None
    if isinstance(v,np.integer): return int(v)
    if isinstance(v,np.bool_): return bool(v)
    return v if isinstance(v,(str,int,bool)) else str(v)

class WorkbookStream:
    def __init__(self,path,language='zh',digits=2,max_rows=1048576):
        from openpyxl import Workbook
        self.path=Path(path); self.book=Workbook(write_only=True); self.language=language; self.digits=digits; self.max_rows=max_rows; self.sheets={}
    def append(self,key,frame):
        from openpyxl.cell import WriteOnlyCell
        if frame is None or frame.empty: return
        columns=list(map(str,frame.columns)); signature=tuple(columns)
        state=self.sheets.get((key,signature))
        for row in frame.itertuples(index=False,name=None):
            if state is None or state[1]>=self.max_rows:
                base=TABLES.get(key,LABELS.get(key,key)) if self.language!='en' else key
                n=1; title=base[:27]
                while title in self.book.sheetnames: n+=1; title=base[:27]+'_'+str(n)
                ws=self.book.create_sheet(title); header=[]
                for col in columns:
                    zh=LABELS.get(col,col.removeprefix('param:'))
                    text=col if self.language=='en' else zh if self.language=='zh' else f'{zh} ({col})'
                    c=WriteOnlyCell(ws,value=text); c.data_type='s'; header.append(c)
                ws.append(header); state=[ws,1]; self.sheets[key,signature]=state
            ws=state[0]; cells=[]
            for col,v in zip(columns,row):
                v=_value(v)
                if isinstance(v,(int,float)) and not isinstance(v,bool):
                    if is_percent(col): v/=100
                    cell=WriteOnlyCell(ws,value=v)
                    if is_percent(col): cell.number_format='0'+('.'+'0'*self.digits if self.digits else '')+'%'
                    elif isinstance(v,float): cell.number_format='0'+('.'+'0'*self.digits if self.digits else '')
                else:
                    cell=WriteOnlyCell(ws,value=v)
                    if isinstance(v,str): cell.data_type='s' # even if it starts with '='
                cells.append(cell)
            ws.append(cells); state[1]+=1
    def save(self):
        if not self.book.sheetnames: self.book.create_sheet('無資料' if self.language!='en' else 'empty')
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(suffix='.xlsx',dir=self.path.parent); os.close(fd)
        try: self.book.save(tmp); os.replace(tmp,self.path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)


def identity_frame(frame,row,shared=False):
    frame=frame.copy()
    for k in reversed(('run_id','environment_name','instrument') if shared else IDENTITY):
        if k not in frame: frame.insert(0,k,row.get(k,''))
    return frame


def detail_tables(row,result,market,holding,env,audit,keys,window):
    from backend.backtest.indicator_snapshot import indicator_frame
    from backend.backtest.benchmark_analysis import benchmark_metrics,relative_metrics,daily_equity,daily_benchmark
    equity=getattr(result,'equity_curve',None) if result is not None else None
    advanced=None
    series_keys=set(TABLES)-{'metrics','parameters','market','holding','indicators','fills','assets','rejections','orders','quality','environment'}
    if equity is not None and set(keys)&{'trades','profit','trade_hist'}:
        from backend.backtest.performance_analysis import analyze_advanced
        advanced=analyze_advanced(equity,result.fills)
    if 'metrics' in keys or 'parameters' in keys:
        values={k:v for k,v in row.items() if not k.startswith('_') and not k.startswith('param:')}
        for k,v in json.loads(row.get('parameters') or '{}').items(): values['param:'+k]=v
        bm=benchmark_metrics(holding)
        values.update({'holding_'+k:v for k,v in bm.items() if k in ('total_return_pct','cagr_pct','max_drawdown_pct','sharpe')})
        if 'holding_total_return_pct' in values: values['holding_return_pct']=values.pop('holding_total_return_pct')
        if equity is not None:
            sd=daily_equity(equity).pct_change(fill_method=None).std(ddof=1); values['volatility_pct']=float(sd*np.sqrt(252)*100)
            values.update(relative_metrics(equity,holding))
        if holding is not None and not holding.empty:
            values['holding_volatility_pct']=float(daily_benchmark(holding).pct_change(fill_method=None).std(ddof=1)*np.sqrt(252)*100)
        if values.get('holding_cagr_pct') is not None and pd.notna(values.get('cagr_pct')) and values.get('cagr_pct')!='': values['annual_return_gap_pct']=float(values['cagr_pct'])-values['holding_cagr_pct']
        for k in ('metrics','parameters'):
            if k in keys: yield k,pd.DataFrame([values])
    for key in keys:
        if key in ('metrics','parameters'): continue
        if key=='market': frame=market
        elif key=='holding': frame=holding.rename(columns={'close':'holding_equity'}) if holding is not None else None
        elif key=='indicators': frame=indicator_frame(getattr(result,'indicator_data',None))
        elif key=='assets': frame=equity
        elif key=='environment': frame=pd.DataFrame([{'key':k,'value':v} for k,v in (env or {}).items()])
        elif key=='quality': frame=pd.DataFrame([{'key':k,'value':v} for k,v in (audit or {}).items()])
        elif key in ('fills','orders','rejections'):
            entries=getattr(result,key,()) if result is not None else ()
            data=[]
            for item in entries:
                if key=='rejections': data.append({'order_id':item.order.order_id,'reason':item.reason}); continue
                data.append({k:(getattr(item,k).value if k=='action' else getattr(item,k)) for k in ('order_id','instrument_id','action','quantity','price','fee','tax','filled_at','placed_at') if hasattr(item,k)})
            frame=pd.DataFrame(data)
        else: frame=result_series(equity,float(env['initial_cash']),advanced,holding,key,window) if equity is not None else None
        if frame is None or frame.empty: yield 'notes',identity_frame(pd.DataFrame([{'table':key,'note':'未保存資料或無有效觀測'}]),row)
        else: yield key,identity_frame(frame,row,shared=key in ('market','holding'))
