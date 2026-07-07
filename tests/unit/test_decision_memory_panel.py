from types import SimpleNamespace

from pa_agent.gui.decision_memory_panel import DecisionMemoryPanel


def _stats():
    return [
        SimpleNamespace(
            data_source="tradingview",
            exchange="NASDAQ",
            timeframe="30m",
            bar_count=860,
            first_date="2026-06-10",
            last_date="2026-07-02",
            possible_gap_count=2,
        )
    ]


def _record():
    return SimpleNamespace(
        meta=SimpleNamespace(
            timestamp_local_iso="2026-07-07T14:30:00.000",
            timeframe="30m",
        ),
        stage2_decision={
            "decision": {
                "order_direction": "无方向",
                "order_type": "不下单",
                "trade_confidence": 0,
            }
        },
    )


def test_panel_shows_favorite_and_cached_range(qtbot) -> None:
    panel = DecisionMemoryPanel()
    qtbot.addWidget(panel)
    panel.set_memory(
        "SPY",
        "30m",
        [],
        is_favorite=True,
        cache_stats=_stats(),
        favorite_stats={"SPY": _stats()},
    )
    assert panel._favorite_button.isChecked()
    assert "860" in panel._cache_summary.text()
    assert "2026-06-10" in panel._cache_summary.text()
    assert panel._favorites.count() == 1


def test_panel_emits_unstar_without_deleting_data(qtbot) -> None:
    panel = DecisionMemoryPanel()
    qtbot.addWidget(panel)
    panel.set_memory(
        "SPY",
        "30m",
        [],
        is_favorite=True,
        cache_stats=_stats(),
        favorite_stats={"SPY": _stats()},
    )
    with qtbot.waitSignal(panel.favorite_toggled) as blocker:
        panel._favorite_button.click()
    assert blocker.args == ["SPY", False]


def test_panel_shows_followup_count_and_continue_signal(qtbot) -> None:
    panel = DecisionMemoryPanel()
    qtbot.addWidget(panel)
    entry = SimpleNamespace(record=_record(), followup_count=3)

    panel.set_memory(
        "SPY",
        "30m",
        [entry],
        is_favorite=False,
        cache_stats=[],
        favorite_stats={},
    )

    assert "followups: 3" in panel._list.item(0).text()
    panel._list.setCurrentRow(0)
    assert panel._continue_btn.isEnabled()
    with qtbot.waitSignal(panel.continue_followup_requested) as blocker:
        panel._continue_btn.click()
    assert blocker.args == [entry]
