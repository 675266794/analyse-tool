"""Persistent per-symbol decision memory backed by saved analysis records."""
from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


def _decision_summary(record: Any) -> str:
    stage2 = getattr(record, "stage2_decision", None) or {}
    decision = stage2.get("decision") or {}
    direction = decision.get("order_direction") or "无方向"
    order_type = decision.get("order_type") or "不下单"
    confidence = decision.get("trade_confidence")
    confidence_text = f" · 置信度 {confidence}%" if confidence is not None else ""
    return f"{direction} · {order_type}{confidence_text}"


class DecisionMemoryPanel(QWidget):
    """Shows the latest decision and selectable history for a symbol."""

    record_activated = pyqtSignal(object)
    refresh_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title = QLabel("决策记忆")
        title.setObjectName("toolbarTitle")
        layout.addWidget(title)

        self._scope = QLabel("尚未选择股票")
        self._scope.setObjectName("mutedLabel")
        layout.addWidget(self._scope)

        self._latest = QLabel("暂无历史决策")
        self._latest.setWordWrap(True)
        self._latest.setStyleSheet(
            "padding: 8px; border: 1px solid #30363d; background: #161b22;"
        )
        layout.addWidget(self._latest)

        history_label = QLabel("过往决策")
        history_label.setStyleSheet("font-weight: 600;")
        layout.addWidget(history_label)

        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(self._activate_item)
        self._list.itemActivated.connect(self._activate_item)
        layout.addWidget(self._list, 1)

        hint = QLabel("双击一条记录可恢复决策与决策树")
        hint.setObjectName("mutedLabel")
        layout.addWidget(hint)

        refresh = QPushButton("刷新记录")
        refresh.clicked.connect(self.refresh_requested)
        layout.addWidget(refresh)

    def set_records(self, symbol: str, timeframe: str, records: list[Any]) -> None:
        self._scope.setText(f"{symbol or '未选择'} · {timeframe or '全部周期'}")
        self._list.clear()
        if not records:
            self._latest.setText("暂无历史决策")
            return

        latest = records[0]
        latest_meta = latest.meta
        self._latest.setText(
            f"最近一次 · {latest_meta.timestamp_local_iso}\n{_decision_summary(latest)}"
        )
        for record in records:
            meta = record.meta
            item = QListWidgetItem(
                f"{meta.timestamp_local_iso} · {meta.timeframe}\n{_decision_summary(record)}"
            )
            item.setData(Qt.ItemDataRole.UserRole, record)
            item.setToolTip("双击恢复这次决策")
            self._list.addItem(item)

    def _activate_item(self, item: QListWidgetItem) -> None:
        record = item.data(Qt.ItemDataRole.UserRole)
        if record is not None:
            self.record_activated.emit(record)
