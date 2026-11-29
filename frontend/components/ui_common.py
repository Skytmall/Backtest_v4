"""Shared presentation-only helpers; no backtest or settings logic."""
from decimal import Decimal, InvalidOperation
from numbers import Real
from datetime import datetime
from PySide6.QtCore import QObject, QEvent, Qt, QCoreApplication, QPointF
from PySide6.QtGui import QColor, QWheelEvent
from PySide6.QtWidgets import (QApplication, QAbstractSpinBox, QComboBox,
    QAbstractScrollArea, QAbstractItemView, QTableWidget, QTableWidgetItem,
    QSizePolicy, QMessageBox)

UP = '#c93636'
DOWN = '#16834b'
SORT_ROLE = int(Qt.ItemDataRole.UserRole) + 1


def compact(widget, characters=12):
    width = max(widget.minimumSizeHint().width(),
                widget.fontMetrics().horizontalAdvance('0' * characters) + 32)
    widget.setMaximumWidth(width)
    widget.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


class WheelGuard(QObject):
    """Prevent scrolling forms from accidentally changing their values."""
    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.Wheel:
            return False
        widget = watched
        while widget is not None:
            if isinstance(widget, (QComboBox, QAbstractSpinBox)):
                if isinstance(widget, QComboBox) and widget.view().isVisible():
                    return False
                parent = widget.parentWidget()
                while parent is not None:
                    if isinstance(parent, QAbstractScrollArea):
                        viewport = parent.viewport()
                        forwarded = QWheelEvent(
                            QPointF(viewport.mapFromGlobal(event.globalPosition().toPoint())),
                            event.globalPosition(), event.pixelDelta(), event.angleDelta(),
                            event.buttons(), event.modifiers(), event.phase(), event.inverted(),
                            event.source(), event.pointingDevice())
                        QCoreApplication.sendEvent(viewport, forwarded)
                        break
                    parent = parent.parentWidget()
                event.accept()
                return True
            if isinstance(widget, QAbstractScrollArea):
                return False
            widget = widget.parentWidget() if hasattr(widget, 'parentWidget') else None
        return False


def install_wheel_guard():
    app = QApplication.instance()
    if app is None:
        raise RuntimeError('QApplication required')
    if not hasattr(app, '_backtest_wheel_guard'):
        app._backtest_wheel_guard = WheelGuard(app)
        app.installEventFilter(app._backtest_wheel_guard)


def sort_key(value, numeric=False):
    if value is None:
        return ('missing', '')
    if numeric or isinstance(value, (Real, Decimal)):
        try:
            n = Decimal(str(int(value) if isinstance(value, bool) else value))
            return ('number', str(n)) if n.is_finite() else ('missing', '')
        except (InvalidOperation, ValueError, TypeError):
            pass
    if isinstance(value, datetime):
        return ('time', value.isoformat())
    text = str(value)
    if text in ('N/A', '不適用', '--', 'NaN', 'nan', 'NaT', '<NA>'):
        return ('missing', '')
    return ('text', text.casefold())


def ordered_rows(rows, column, state):
    """Rows are (original index, sequence of sort keys). Stable ties/missing last."""
    if state == 0:
        return sorted(rows, key=lambda r: r[0])
    valid, missing = [], []
    for row in sorted(rows, key=lambda r: r[0]):
        kind, value = row[1][column]
        if kind == 'missing':
            missing.append(row)
        else:
            valid.append(row)
    def key(row):
        kind, value = row[1][column]
        return (kind, Decimal(value) if kind == 'number' else value)
    return sorted(valid, key=key, reverse=state == 2) + missing


def make_item(value, text=None, numeric=False):
    item = QTableWidgetItem(str(value) if text is None else str(text))
    item.setData(SORT_ROLE, sort_key(value, numeric))
    return item


def signed_color(value):
    try:
        n = Decimal(str(value))
        if n.is_finite() and n != 0:
            return UP if n > 0 else DOWN
    except (InvalidOperation, ValueError, TypeError):
        pass
    return None


def color_item(item, value):
    color = signed_color(value)
    if color:
        item.setForeground(QColor(color))


def color_label(label, value):
    color = signed_color(value)
    label.setStyleSheet(f'color: {color};' if color else '')


class TriStateTable(QTableWidget):
    """Manual stable row ordering, preserving cell data and selected item."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._sort_column = -1
        self._sort_state = 0
        self._original_role = SORT_ROLE + 1
        self.setSortingEnabled(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        header = self.horizontalHeader()
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(False)
        header.sectionClicked.connect(self.cycle_sort)

    def capture_order(self, reset=True):
        if reset:
            self._sort_column, self._sort_state = -1, 0
        for row in range(self.rowCount()):
            for col in range(self.columnCount()):
                item = self.item(row, col)
                if item is not None:
                    item.setData(self._original_role, row)
        self._apply_sort()

    def cycle_sort(self, column):
        if column == self._sort_column:
            self._sort_state = (self._sort_state + 1) % 3
        else:
            self._sort_column, self._sort_state = column, 1
        self._apply_sort()

    def _apply_sort(self):
        header = self.horizontalHeader()
        active = self._sort_state != 0 and 0 <= self._sort_column < self.columnCount()
        header.setSortIndicatorShown(active)
        if active:
            header.setSortIndicator(self._sort_column, Qt.SortOrder.AscendingOrder
                if self._sort_state == 1 else Qt.SortOrder.DescendingOrder)
        if not self.rowCount() or not self.columnCount():
            return
        lookup, keys = {}, []
        for row in range(self.rowCount()):
            cells = [self.item(row, col) for col in range(self.columnCount())]
            if cells[0] is None or cells[0].data(self._original_role) is None:
                return
            original = int(cells[0].data(self._original_role))
            lookup[original] = row
            keys.append((original, [tuple(c.data(SORT_ROLE) or sort_key(c.text()))
                if c is not None else ('missing', '') for c in cells]))
        target = [lookup[r[0]] for r in ordered_rows(keys, self._sort_column, self._sort_state if active else 0)]
        if target == list(range(self.rowCount())):
            return
        selected = self.currentItem()
        blocked = self.blockSignals(True)
        self.setUpdatesEnabled(False)
        try:
            rows = [[self.takeItem(row, col) for col in range(self.columnCount())]
                    for row in range(self.rowCount())]
            for new_row, old_row in enumerate(target):
                for col, item in enumerate(rows[old_row]):
                    if item is not None:
                        self.setItem(new_row, col, item)
            if selected is not None:
                self.setCurrentItem(selected)
                self.selectRow(selected.row())
        finally:
            self.setUpdatesEnabled(True)
            self.blockSignals(blocked)


def show_error(parent, title, message):
    """Keep diagnostic detail available without dumping traceback in main dialog."""
    message = str(message)
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Critical)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    readable = ('Traceback' not in message and len(message) <= 240
                and any('\u4e00' <= c <= '\u9fff' for c in message))
    box.setText(message if readable else '操作未完成，請檢查輸入設定或資料來源。')
    if not readable:
        box.setDetailedText(message)
    box.exec()
