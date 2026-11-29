"""Run in project root with installed GUI dependencies; no download/backtest."""
import os
import sys
import unittest
from pathlib import Path
from decimal import Decimal
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path.cwd()))
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QScrollArea,
    QComboBox, QSpinBox, QDateEdit, QLabel)
from frontend.components.ui_common import (TriStateTable, make_item, install_wheel_guard,
    signed_color, UP, DOWN, sort_key, ordered_rows)

app = QApplication.instance() or QApplication([])
install_wheel_guard()

class SharedTests(unittest.TestCase):
    def test_order_exact_numeric_missing_ties(self):
        table = TriStateTable()
        table.setColumnCount(2)
        table.setRowCount(5)
        for i, x in enumerate([Decimal('10'), None, Decimal('-2'), Decimal('2'), Decimal('2')]):
            table.setItem(i, 0, make_item(i))
            table.setItem(i, 1, make_item(x, '不適用' if x is None else str(x)))
        table.capture_order()
        table.setCurrentCell(3, 0)
        table.selectRow(3)
        def ids(): return [int(table.item(i, 0).text()) for i in range(5)]
        def selected(): return [int(table.item(i.row(),0).text()) for i in table.selectedIndexes() if i.column()==0]
        table.cycle_sort(1)
        self.assertEqual(ids(), [2,3,4,0,1])
        self.assertEqual(selected(), [3])
        table.cycle_sort(1)
        self.assertEqual(ids(), [0,3,4,2,1])
        self.assertEqual(selected(), [3])
        table.cycle_sort(1)
        self.assertEqual(ids(), [0,1,2,3,4])
        table.cycle_sort(1)
        table.cycle_sort(0)
        self.assertEqual(ids(), [0,1,2,3,4])
        self.assertEqual(table._sort_state, 1)
        table.close()

    def test_header_click_cycle(self):
        table = TriStateTable()
        table.setColumnCount(1)
        table.setRowCount(2)
        table.setItem(0,0,make_item(20))
        table.setItem(1,0,make_item(2))
        table.capture_order()
        header=table.horizontalHeader()
        for expected, state in [('2',1), ('20',2), ('20',0)]:
            header.sectionClicked.emit(0)
            self.assertEqual(table.item(0,0).text(),expected)
            self.assertEqual(table._sort_state,state)
        table.close()

    def test_wheel_guard_values_and_scroll(self):
        scroll=QScrollArea(); scroll.resize(300,200); scroll.setWidgetResizable(True)
        page=QWidget(); layout=QVBoxLayout(page)
        combo=QComboBox(); combo.addItems(['a','b','c']); combo.setCurrentIndex(1)
        spin=QSpinBox(); spin.setValue(8)
        date=QDateEdit(); before=date.date()
        for w in (combo,spin,date): layout.addWidget(w)
        spacer=QLabel('test'); spacer.setMinimumHeight(900); layout.addWidget(spacer)
        scroll.setWidget(page); scroll.show(); app.processEvents()
        def wheel(w):
            pos=w.rect().center(); glob=w.mapToGlobal(pos)
            event=QWheelEvent(QPointF(pos),QPointF(glob),QPoint(),QPoint(0,-120),
                Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False)
            QApplication.sendEvent(w,event); app.processEvents()
        for w in (combo,spin,date):
            w.setFocus(); wheel(w)
        self.assertEqual(combo.currentIndex(),1)
        self.assertEqual(spin.value(),8)
        self.assertEqual(date.date(),before)
        self.assertGreater(scroll.verticalScrollBar().value(),0)
        scroll.close()

    def test_chart_style_api(self):
        import inspect
        from lightweight_charts.widgets import QtChart
        inspect.signature(QtChart.candle_style).bind(None,up_color=UP,down_color=DOWN,
            border_up_color=UP,border_down_color=DOWN,wick_up_color=UP,wick_down_color=DOWN)
        inspect.signature(QtChart.volume_config).bind(None,up_color=UP,down_color=DOWN)

    def test_colors(self):
        self.assertEqual(signed_color(1),UP)
        self.assertEqual(signed_color(-1),DOWN)
        self.assertIsNone(signed_color(0))
        self.assertIsNone(signed_color(None))

class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Read real config but avoid local data enumeration and external network.
        from frontend.app import DesktopWindow
        with patch('frontend.pages.backtest_page.BacktestPage._refresh_databases', return_value=None):
            cls.window=DesktopWindow()
        cls.page=cls.window.backtest_page

    @classmethod
    def tearDownClass(cls):
        cls.window.close(); app.processEvents()

    def test_default_source_and_visibility(self):
        p=self.page
        self.assertEqual(p.data_source.currentData(),'yfinance')
        self.assertTrue(p.filter_dates.isChecked())
        self.assertFalse(p.filter_dates.isEnabled())
        self.assertTrue(p.database.isHidden())
        self.assertTrue(p.file_field.isHidden())
        p.data_source.setCurrentIndex(p.data_source.findData('csv'))
        self.assertFalse(p.file_field.isHidden())
        self.assertTrue(p.database.isHidden())
        p.data_source.setCurrentIndex(p.data_source.findData('sqlite'))
        self.assertFalse(p.database.isHidden())
        self.assertTrue(p.file_field.isHidden())
        p.data_source.setCurrentIndex(p.data_source.findData('yfinance'))

    def test_settings_advanced_visibility(self):
        p=self.window.settings_page
        self.assertFalse(p.modes.isTabVisible(1))
        self.assertTrue(p.preview.isHidden())
        p.advanced_toggle.setChecked(True)
        self.assertTrue(p.modes.isTabVisible(1))
        p.advanced_toggle.setChecked(False)
        self.assertFalse(p.modes.isTabVisible(1))

    def test_table_labels_and_sort(self):
        import pandas as pd
        p=self.page
        p._show_table(p.fills_table,pd.DataFrame({'quantity':['10','2'],'action':['BUY','SELL']}))
        self.assertEqual(p.fills_table.horizontalHeaderItem(0).text(),'交易股數')
        self.assertEqual(p.fills_table.item(0,1).text(),'買進')
        p.fills_table.cycle_sort(0)
        self.assertEqual(p.fills_table.item(0,0).text(),'2')

    def test_batch_click_after_sort(self):
        from types import SimpleNamespace
        from backend.strategies.strategy_registry import get_strategy_definition
        p=self.page
        key=p.strategy.currentData()
        definition=get_strategy_definition(key)
        parameters={param.key:param.default for param in definition.parameters}
        parameters['quantity']=100
        p._report_parameters={'strategy_mode':key,'strategy':definition.label,'instrument_id':'TWSE:2330',
            'download_symbol':'2330.TW','strategy_parameters':parameters,'initial_cash':'1000000'}
        p._audit_info={}
        p._selected_result_index=None
        results=[(dict(parameters,quantity=i),SimpleNamespace(equity_curve=None,fills=()),None) for i in (100,300,200)]
        with patch.object(p,'_display_result') as display, patch('frontend.pages.backtest_page.analyze_equity',side_effect=[
            {'total_return_pct':10,'max_drawdown_pct':-1},
            {'total_return_pct':30,'max_drawdown_pct':-3},
            {'total_return_pct':20,'max_drawdown_pct':-2}]), patch('frontend.pages.backtest_page.analyze_advanced',return_value={'sharpe':1,'cagr':0.1,'completed_trades':1}):
            p._batch_completed(results)
            self.assertEqual(p._selected_result_index,0)
            column=len(parameters)+1
            p.batch_table.cycle_sort(column)
            p.batch_table.cycle_sort(column)
            self.assertEqual(p.batch_table.item(0,0).text(),'2')
            p._select_batch_result(0,column)
            self.assertEqual(p._selected_result_index,1)
            self.assertIn('第 2 組／共 3 組',p.selected_result_label.text())
            self.assertEqual(display.call_args.args[0],results[1][1])
            p.batch_table.cycle_sort(column)
            self.assertEqual(p.batch_table.item(1,0).text(),'2')
            self.assertEqual(p._selected_result_index,1)

    def test_identity_keeps_original_index(self):
        p=self.page
        from backend.strategies.strategy_registry import get_strategy_definition
        key=p.strategy.currentData()
        definition=get_strategy_definition(key)
        p._report_parameters={'strategy_mode':key,'strategy':definition.label,'instrument_id':'TWSE:2330',
            'download_symbol':'2330.TW','strategy_parameters':{param.key:param.default for param in definition.parameters}}
        p._update_result_identity(22,121)
        self.assertIn('第 23 組／共 121 組',p.selected_result_label.text())
        self.assertIn('2330.TW',p.selected_result_label.text())
        for param in definition.parameters: self.assertIn(param.label,p.selected_result_label.text())

if __name__=='__main__':
    unittest.main(verbosity=2)
