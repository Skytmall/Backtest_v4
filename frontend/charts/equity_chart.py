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
        drawdown = []

        for value in self._equity:
            peak = max(peak, value)
            drawdown.append(
                ((value / peak) - 1.0) * 100.0
                if peak > 0
                else 0.0
            )

        self._drawdown = drawdown
        self.update()

    def clear_chart(self) -> None:
        self._equity = []
        self._drawdown = []
        self.update()

    @staticmethod
    def _draw_series(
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

        if width < 140 or height < 200:
            painter.end()
            return

        margin_left = 52
        margin_right = 22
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
            self._equity,
            QColor("#3979b9"),
            "資產曲線",
            "",
        )

        self._draw_series(
            painter,
            drawdown_area,
            self._drawdown,
            QColor(DOWN),
            "回撤",
            "%",
        )

        painter.end()
