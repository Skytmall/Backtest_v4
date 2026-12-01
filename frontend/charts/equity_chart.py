"""Native PySide6 equity and drawdown chart."""

from __future__ import annotations

import math

import pandas as pd

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget
from frontend.components.ui_common import DOWN

class EquityChart(QWidget):
    """Draw equity and drawdown from a backtest equity DataFrame."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._equity: list[float] = []
        self._drawdown: list[float] = []
        self._dates = []
        self._start = 0
        self._end = 0
        self._hover = None
        self._drag = None
        self._base_equity = None
        self.setMouseTracking(True)
        self.setMinimumHeight(340)

    def set_equity(self, frame: pd.DataFrame, initial_equity=None) -> None:
        if "equity" not in frame.columns:
            raise ValueError("Equity curve must contain 'equity'.")

        values = pd.to_numeric(
            frame["equity"], errors="raise"
        ).astype(float)

        if not values.map(math.isfinite).all():
            raise ValueError("Equity contains non-finite values.")

        if (values < 0).any():
            raise ValueError("Equity must not be negative.")

        peak = -math.inf
        if initial_equity is not None:
            peak = float(initial_equity)
            if not math.isfinite(peak) or peak <= 0:
                raise ValueError("Initial equity must be finite and positive.")
        self._equity = values.tolist()
        self._base_equity = float(initial_equity) if initial_equity is not None else (self._equity[0] if self._equity else None)
        drawdown = []

        for value in self._equity:
            peak = max(peak, value)
            drawdown.append(
                ((value / peak) - 1.0) * 100.0
                if peak > 0
                else 0.0
            )

        self._drawdown = drawdown
        self._dates = pd.to_datetime(frame["as_of"], utc=True).dt.tz_convert("Asia/Taipei").dt.strftime("%Y-%m-%d").tolist() if "as_of" in frame else [str(i+1) for i in range(len(values))]
        self._start, self._end = 0, len(values)
        self._hover = None
        self.update()

    def clear_chart(self) -> None:
        self._equity = []
        self._drawdown = []
        self._dates = []
        self._start = self._end = 0
        self._hover = None
        self.update()

    def _draw_series(
        self,
        painter: QPainter,
        area: QRectF,
        values: list[float],
        color: QColor,
        title: str,
        unit: str,
    ) -> None:
        painter.setPen(QColor("#777777"))
        painter.drawText(
            QRectF(area.left(), area.top() - 23, area.width(), 21),
            Qt.AlignmentFlag.AlignLeft,
            title,
        )

        actual_minimum = min(values)
        actual_maximum = max(values)
        minimum = actual_minimum
        maximum = actual_maximum

        if maximum == minimum:
            padding = max(abs(maximum) * 0.01, 1.0)
            minimum -= padding
            maximum += padding

        painter.setPen(QPen(QColor("#888888"), 1))
        painter.drawLine(
            QPointF(area.left(), area.bottom()),
            QPointF(area.right(), area.bottom()),
        )

        painter.drawLine(
            QPointF(area.left(), area.top()),
            QPointF(area.left(), area.bottom()),
        )

        painter.setPen(self.palette().text().color())
        for i in range(5):
            y = area.bottom() - i * area.height() / 4
            amount = minimum + i * (maximum - minimum) / 4
            painter.drawText(QRectF(0, y - 9, area.left() - 4, 18),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             f"{amount:,.2f}{unit}")
        visible_dates = self._dates[self._start:self._end]
        if visible_dates:
            for fraction in (0, .5, 1):
                i = round(fraction * (len(visible_dates) - 1))
                x = area.left() + fraction * area.width()
                painter.drawText(QRectF(x - 53, area.bottom() + 2, 106, 18),
                                 Qt.AlignmentFlag.AlignHCenter, visible_dates[i])

        path = QPainterPath()

        for index, value in enumerate(values):
            fraction_x = (
                index / (len(values) - 1)
                if len(values) > 1
                else 0.5
            )
            fraction_y = (
                (value - minimum) / (maximum - minimum)
            )

            point = QPointF(
                area.left() + fraction_x * area.width(),
                area.bottom() - fraction_y * area.height(),
            )

            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)

        painter.setPen(QPen(color, 2))
        painter.drawPath(path)
        if self._hover is not None and self._start <= self._hover < self._end:
            i = self._hover - self._start
            x = area.left() + (i / (len(values) - 1) if len(values) > 1 else .5) * area.width()
            y = area.bottom() - (values[i] - minimum) / (maximum - minimum) * area.height()
            painter.setPen(QPen(QColor("#888888"), 1, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
        if self._drag is not None and self._drag[0] == Qt.MouseButton.RightButton:
            left, right = sorted((self._drag[1], self._drag[2]))
            painter.fillRect(QRectF(left, area.top(), right-left, area.height()).intersected(area), QColor(100, 140, 180, 50))
        if len(values) == 1:
            painter.setBrush(color)
            painter.drawEllipse(point, 4, 4)
            painter.setBrush(Qt.BrushStyle.NoBrush)

        painter.setPen(self.palette().text().color())

        info_height = max(
            18,
            painter.fontMetrics().height() + 4
        )

        info_area = QRectF(
            area.left(),
            area.top() - info_height - 4,
            area.width(),
            info_height,
        )

        maximum_text = (
            f"最高：{actual_maximum:,.2f}{unit}"
        )
        minimum_text = (
            f"最低：{actual_minimum:,.2f}{unit}"
        )

        required_width = (
            painter.fontMetrics().horizontalAdvance(maximum_text)
            + painter.fontMetrics().horizontalAdvance(minimum_text)
            + 20
        )

        if required_width <= info_area.width():
            painter.drawText(
                info_area,
                Qt.AlignmentFlag.AlignLeft
                | Qt.AlignmentFlag.AlignVCenter,
                maximum_text,
            )
            painter.drawText(
                info_area,
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter,
                minimum_text,
            )
        else:
            painter.drawText(
                info_area.adjusted(
                    0, -info_height, 0, -info_height
                ),
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter,
                maximum_text,
            )
            painter.drawText(
                info_area,
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter,
                minimum_text,
            )
        if len(values) == 1 or (unit == "%" and actual_minimum == actual_maximum == 0):
            painter.drawText(
                area.adjusted(6, 22, -6, -22),
                Qt.AlignmentFlag.AlignCenter,
                "單一估值點（非趨勢）" if len(values) == 1 else "回撤 0.00%",
            )

    def wheelEvent(self, event):
        # Ctrl-wheel zoom; ordinary wheel remains available to the enclosing page.
        if not self._equity or not (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            event.ignore()
            return
        count = self._end - self._start
        new_count = max(min(10, len(self._equity)), min(len(self._equity), round(count * (.8 if event.angleDelta().y() > 0 else 1.25))))
        frac = max(0., min(1., (event.position().x() - 110) / max(1, self.width() - 170)))
        anchor = self._start + frac * max(count - 1, 0)
        self._start = max(0, min(len(self._equity) - new_count, round(anchor - frac * (new_count - 1))))
        self._end = self._start + new_count
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self._drag = None
        self._start, self._end = 0, len(self._equity)
        self.update()

    def _x_fraction(self, x):
        return max(0., min(1., (x - 110) / max(1, self.width() - 170)))

    def mousePressEvent(self, event):
        if self._equity and event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            x = event.position().x()
            self._drag = (event.button(), x, x, self._start, self._end)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag is not None:
            button, x, _, start, end = self._drag
            if button == Qt.MouseButton.RightButton and abs(event.position().x() - x) > 6:
                a, b = sorted((self._x_fraction(x), self._x_fraction(event.position().x())))
                self._start = start + round(a * (end - start - 1))
                self._end = min(end, max(self._start + 1, start + round(b * (end - start - 1)) + 1))
            self._drag = None
            self.update()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if not self._equity:
            return
        x = event.position().x()
        if self._drag is not None:
            button, origin, _, start, end = self._drag
            self._drag = (button, origin, x, start, end)
            if button == Qt.MouseButton.LeftButton:
                count = end - start
                shift = round((origin - x) / max(1, self.width()-170) * max(count-1, 1))
                self._start = max(0, min(len(self._equity)-count, start+shift))
                self._end = self._start + count
        index = self._start + round(self._x_fraction(x) * max(self._end - self._start - 1, 0))
        self._hover = index
        ret = (self._equity[index] / self._base_equity - 1) * 100 if self._base_equity else None
        change = f"\n累積報酬：{ret:.2f}%" if ret is not None else ""
        self.setToolTip(f"{self._dates[index]}\n資產：{self._equity[index]:,.2f}{change}\n回撤：{self._drawdown[index]:.2f}%\nCtrl+滾輪縮放、左鍵平移、右鍵框選、雙擊重設")
        self.update()

    def leaveEvent(self, event):
        self._hover = None
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing, True
        )

        painter.fillRect(self.rect(), self.palette().base())

        if not self._equity:
            painter.setPen(self.palette().text().color())
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "尚無回測績效資料",
            )
            painter.end()
            return

        width = self.width()
        height = self.height()

        if width < 240 or height < 200:
            painter.end()
            return

        margin_left = 110
        margin_right = 60
        chart_width = max(
            20, width - margin_left - margin_right
        )

        label_height = max(
            18, painter.fontMetrics().height() + 4
        )

        top = max(75, label_height * 3 + 12)
        gap = max(70, label_height * 3 + 12)
        available = height - top - gap - 25

        if available < 60:
            painter.end()
            return

        first_height = available * 0.58
        second_top = top + first_height + gap
        second_height = available - first_height

        equity_area = QRectF(
            margin_left, top, chart_width, first_height
        )
        drawdown_area = QRectF(
            margin_left,
            second_top,
            chart_width,
            second_height,
        )

        self._draw_series(
            painter,
            equity_area,
            self._equity[self._start:self._end],
            QColor("#3979b9"),
            "資產曲線",
            "",
        )

        self._draw_series(
            painter,
            drawdown_area,
            self._drawdown[self._start:self._end],
            QColor(DOWN),
            "回撤",
            "%",
        )

        painter.end()
