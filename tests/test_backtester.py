"""Tests for signal timing, gap execution, costs, and portfolio accounting."""

import pandas as pd
import pytest

from trading_engine.backtester import run_backtest
from trading_engine.config import BacktestConfig, CostConfig, RiskConfig


def _build_synthetic_decisions(
    dates: pd.DatetimeIndex,
    symbol: str,
    decisions: list[str],
    atr: float = 20.0,
) -> dict[str, pd.DataFrame]:
    rows = []
    for dt, dec in zip(dates, decisions):
        score = 0.5 if dec == "BUY" else (-0.5 if dec == "SELL" else 0.0)
        rows.append(
            {
                "trend": score,
                "momentum": score,
                "volatility": score,
                "volume": score,
                "rejection": score,
                "atr": atr,
                "contrib_trend": score * 0.30,
                "contrib_momentum": score * 0.25,
                "contrib_volatility": score * 0.15,
                "contrib_volume": score * 0.15,
                "contrib_rejection": score * 0.15,
                "composite_score": score,
                "decision": dec,
                "symbol": symbol,
                "reason": f"{dec} test signal",
            }
        )
    return {symbol: pd.DataFrame(rows, index=dates)}


def test_signal_at_close_executes_at_next_open_with_costs() -> None:
    dates = pd.bdate_range("2024-01-01", periods=5)
    df = pd.DataFrame(
        {
            "Open": [1000.0, 1010.0, 1020.0, 1050.0, 1060.0],
            "High": [1010.0, 1030.0, 1040.0, 1070.0, 1080.0],
            "Low": [990.0, 1005.0, 1015.0, 1040.0, 1050.0],
            "Close": [1005.0, 1025.0, 1035.0, 1060.0, 1070.0],
            "Volume": [100_000.0] * 5,
        },
        index=dates,
    )
    # Day 0 close: BUY -> must fill at Day 1 Open (1010)
    # Day 2 close: SELL -> must fill at Day 3 Open (1050)
    decs = _build_synthetic_decisions(
        dates, "TEST.NS", ["BUY", "STAY OUT", "SELL", "STAY OUT", "STAY OUT"], atr=20.0
    )
    cfg = BacktestConfig(
        universe=["TEST.NS"],
        risk=RiskConfig(initial_capital=100_000.0),
        costs=CostConfig(slippage_pct=0.001),
    )

    res = run_backtest({"TEST.NS": df}, cfg, "2024-01-01", "2024-01-10", precomputed_decisions=decs)

    assert len(res.trades) == 1
    trade = res.trades.iloc[0]
    assert trade["signal_date"] == dates[0].strftime("%Y-%m-%d")
    assert trade["entry_date"] == dates[1].strftime("%Y-%m-%d")
    assert trade["raw_entry_price"] == pytest.approx(1010.0)
    assert trade["entry_fill_price"] == pytest.approx(1010.0 * 1.001)
    assert trade["exit_signal_date"] == dates[2].strftime("%Y-%m-%d")
    assert trade["exit_date"] == dates[3].strftime("%Y-%m-%d")
    assert trade["raw_exit_price"] == pytest.approx(1050.0)
    assert trade["exit_fill_price"] == pytest.approx(1050.0 * 0.999)
    assert trade["total_fees"] > 0
    assert trade["total_slippage"] > 0

    # Strict accounting identity
    assert res.final_equity == pytest.approx(
        res.initial_capital + res.realized_pnl + res.unrealized_pnl, abs=1e-6
    )


def test_gap_down_stop_executes_at_open_not_stop_price() -> None:
    dates = pd.bdate_range("2024-01-01", periods=4)
    # Buy triggered day 0 close -> enters day 1 open at 1000 (ATR=20 -> stop=960)
    # Day 2 gaps DOWN to Open=900 (far below 960 stop!) -> must exit at 900, NOT 960
    df = pd.DataFrame(
        {
            "Open": [1000.0, 1000.0, 900.0, 910.0],
            "High": [1010.0, 1015.0, 920.0, 920.0],
            "Low": [990.0, 995.0, 890.0, 900.0],
            "Close": [1005.0, 1010.0, 910.0, 915.0],
            "Volume": [100_000.0] * 4,
        },
        index=dates,
    )
    decs = _build_synthetic_decisions(
        dates, "GAP.NS", ["BUY", "STAY OUT", "STAY OUT", "STAY OUT"], atr=20.0
    )
    cfg = BacktestConfig(
        universe=["GAP.NS"],
        risk=RiskConfig(initial_capital=100_000.0, atr_stop_multiplier=2.0, min_stop_pct=0.03),
        costs=CostConfig(slippage_pct=0.0),
    )

    res = run_backtest({"GAP.NS": df}, cfg, "2024-01-01", "2024-01-10", precomputed_decisions=decs)
    assert len(res.trades) == 1
    trade = res.trades.iloc[0]
    assert trade["exit_reason"] == "STOP_LOSS_GAP_OPEN"
    assert trade["stop_price"] == pytest.approx(960.0)
    assert trade["raw_exit_price"] == pytest.approx(900.0)
    assert res.final_equity == pytest.approx(
        res.initial_capital + res.realized_pnl + res.unrealized_pnl, abs=1e-6
    )


def test_drawdown_halt_blocks_new_entries() -> None:
    dates = pd.bdate_range("2024-01-01", periods=5)
    # Trigger a sharp gap loss exceeding max_portfolio_drawdown_pct=0.02
    df = pd.DataFrame(
        {
            "Open": [1000.0, 1000.0, 850.0, 850.0, 860.0],
            "High": [1005.0, 1005.0, 860.0, 860.0, 870.0],
            "Low": [995.0, 995.0, 840.0, 840.0, 850.0],
            "Close": [1000.0, 1000.0, 850.0, 855.0, 865.0],
            "Volume": [100_000.0] * 5,
        },
        index=dates,
    )
    # Re-issue BUY on day 3 close after drawdown halt should already be active on day 2 close
    decs = _build_synthetic_decisions(
        dates, "DD.NS", ["BUY", "STAY OUT", "BUY", "BUY", "STAY OUT"], atr=20.0
    )
    cfg = BacktestConfig(
        universe=["DD.NS"],
        risk=RiskConfig(
            initial_capital=100_000.0,
            max_position_exposure_pct=0.25,
            risk_per_trade_pct=0.05,
            max_portfolio_drawdown_pct=0.02,
        ),
        costs=CostConfig(),
    )

    res = run_backtest({"DD.NS": df}, cfg, "2024-01-01", "2024-01-10", precomputed_decisions=decs)
    assert res.drawdown_halt_triggered is True
    assert res.drawdown_halt_date == dates[2].strftime("%Y-%m-%d")
    assert len(res.trades) == 1  # Only the first trade; subsequent BUYs blocked
    assert len(res.open_positions) == 0
    assert (res.decisions["execution_note"] == "BLOCKED_DRAWDOWN_HALT").any()
