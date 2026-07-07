"""Persistent per-symbol decision memory backed by saved analysis records."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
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
    favorite_toggled = pyqtSignal(str, bool)
    favorite_activated = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("决策记忆")
        title.setObjectName("toolbarTitle")
        header.addWidget(title)
        header.addStretch()
        self._favorite_button = QPushButton("☆ 收藏")
        self._favorite_button.setCheckable(True)
        self._favorite_button.clicked.connect(self._toggle_favorite)
        header.addWidget(self._favorite_button)
        layout.addLayout(header)

        self._scope = QLabel("尚未选择股票")
        self._scope.setObjectName("mutedLabel")
        layout.addWidget(self._scope)

        self._cache_summary = QLabel("本地 K 线缓存: 暂无")
        self._cache_summary.setWordWrap(True)
        self._cache_summary.setObjectName("mutedLabel")
        layout.addWidget(self._cache_summary)

        favorites_label = QLabel("收藏品种")
        favorites_label.setStyleSheet("font-weight: 600;")
        layout.addWidget(favorites_label)

        self._favorites = QListWidget()
        self._favorites.setMaximumHeight(150)
        self._favorites.itemClicked.connect(self._activate_favorite)
        self._favorites.itemActivated.connect(self._activate_favorite)
        layout.addWidget(self._favorites)

        self._latest = QLabel("暂无历史决策")
        self._latest.setWordWrap(True)
        self._latest.setStyleSheet("padding: 8px; border: 1px solid #30363d; background: #161b22;")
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

        self._symbol = ""

    @staticmethod
    def _stats_text(stats: list[Any], *, multiline: bool = True) -> str:
        if not stats:
            return "本地 K 线缓存: 暂无"
        separator = "\n" if multiline else "; "
        parts = []
        for item in stats:
            source = f"{item.data_source}/{item.exchange}" if item.exchange else item.data_source
            gaps = f", 可能缺口 {item.possible_gap_count}" if item.possible_gap_count else ""
            parts.append(
                f"{item.timeframe}: {item.bar_count} 根, "
                f"{item.first_date} → {item.last_date} ({source}{gaps})"
            )
        return "本地 K 线缓存:\n" + separator.join(parts)

    def set_memory(
        self,
        symbol: str,
        timeframe: str,
        records: list[Any],
        *,
        is_favorite: bool,
        cache_stats: list[Any],
        favorite_stats: dict[str, list[Any]],
    ) -> None:
        self._symbol = symbol
        self._favorite_button.blockSignals(True)
        self._favorite_button.setChecked(is_favorite)
        self._favorite_button.setText("★ 已收藏" if is_favorite else "☆ 收藏")
        self._favorite_button.setEnabled(bool(symbol))
        self._favorite_button.blockSignals(False)
        self._cache_summary.setText(self._stats_text(cache_stats))

        self._favorites.clear()
        for favorite in sorted(favorite_stats):
            stats = favorite_stats[favorite]
            total = sum(item.bar_count for item in stats)
            ranges = ""
            if stats:
                first = min(item.first_date for item in stats)
                last = max(item.last_date for item in stats)
                ranges = f" · {first} → {last}"
            item = QListWidgetItem(f"★ {favorite} · {total} 根{ranges}")
            item.setData(Qt.ItemDataRole.UserRole, favorite)
            item.setToolTip("点击切换到该品种; 取消收藏不会删除缓存")
            self._favorites.addItem(item)

        self.set_records(symbol, timeframe, records)

    def set_records(self, symbol: str, timeframe: str, records: list[Any]) -> None:
        self._symbol = symbol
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

    def _toggle_favorite(self, checked: bool) -> None:
        if not self._symbol:
            return
        self._favorite_button.setText("★ 已收藏" if checked else "☆ 收藏")
        self.favorite_toggled.emit(self._symbol, checked)

    def _activate_favorite(self, item: QListWidgetItem) -> None:
        symbol = item.data(Qt.ItemDataRole.UserRole)
        if symbol:
            self.favorite_activated.emit(str(symbol))

    def _activate_item(self, item: QListWidgetItem) -> None:
        record = item.data(Qt.ItemDataRole.UserRole)
        if record is not None:
            self.record_activated.emit(record)
