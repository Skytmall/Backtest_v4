"""Presentation only: preserve underlying sortable numeric values."""
import math
from backend.research.result_labels import display_name, unit_for
from PySide6.QtWidgets import QLabel, QSizePolicy
from PySide6.QtCore import Qt

PERCENT_KEYS = {'holding_return_pct','volatility_pct','holding_volatility_pct','holding_cagr_pct','holding_max_drawdown_pct','annual_return_gap_pct','total_return_pct','max_drawdown_pct','cagr_pct','win_rate','average_trade_return_pct','excess_return_pct','alpha_pct','總報酬率','最大回撤','年化複合報酬率','勝率','平均交易報酬','平均交易報酬率'}
INTEGER_KEYS = {'completed_trades','交易次數','總組數','成功','非成功','比較樣本','有效指標數','交易次數合計'}

def format_metric(value,key,digits=2):
    if value is None: return '不適用'
    key=str(key).replace(' (%)','')
    try: number=float(value)
    except (TypeError,ValueError): return str(value)
    if not math.isfinite(number): return '不適用'
    if key in INTEGER_KEYS: return str(int(number))
    return f'{number:.{int(digits)}f}' + (unit_for(key) or ('%' if key in PERCENT_KEYS else ''))

class WrappingLabel(QLabel):
    """Let Qt's height-for-width layout handle wrapping without resize feedback."""
    def __init__(self, *args):
        super().__init__(*args)
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
