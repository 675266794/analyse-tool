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
