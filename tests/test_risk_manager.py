"""Tests for position sizing, gap-aware stop-losses, and drawdown breaker."""

import pytest

from trading_engine.config import CostConfig, RiskConfig
from trading_engine.risk_manager import (
    check_stop_loss_gap_aware,
    compute_stop_price,
    is_drawdown_breached,
    size_long_position,
)


def test_risk_based_sizing_and_exposure_cap() -> None:
    risk_cfg = RiskConfig(
        initial_capital=100_000.0,
        risk_per_trade_pct=0.01,          # ₹1,000 risk budget
        max_position_exposure_pct=0.25,   # ₹25,000 max exposure
        atr_stop_multiplier=2.0,
        min_stop_pct=0.03,
    )
    cost_cfg = CostConfig()

    # High ATR -> stop distance = 2 * 50 = 100 -> risk allows 10 shares (₹10,000 exposure < ₹25,000 cap)
    res_risk = size_long_position(
        equity=100_000.0,
        available_cash=100_000.0,
        entry_open_price=1000.0,
        atr_value=50.0,
        risk_config=risk_cfg,
        cost_config=cost_cfg,
    )
    assert res_risk.approved is True
    assert res_risk.shares == 10
    assert res_risk.binding_constraint == "risk"
    assert res_risk.stop_price == pytest.approx(900.0)

    # Tiny ATR -> min_stop_pct (3% = ₹30) -> risk allows 33 shares, but exposure caps at 25 shares!
    res_exp = size_long_position(
        equity=100_000.0,
        available_cash=100_000.0,
        entry_open_price=1000.0,
        atr_value=5.0,
        risk_config=risk_cfg,
        cost_config=cost_cfg,
    )
    assert res_exp.approved is True
    assert res_exp.shares == 25
    assert res_exp.binding_constraint == "exposure"
    assert res_exp.stop_price == pytest.approx(970.0)


def test_cash_constraint_and_drawdown_halt() -> None:
    risk_cfg = RiskConfig()
    cost_cfg = CostConfig()

    res_cash = size_long_position(
        equity=100_000.0,
        available_cash=3_000.0,
        entry_open_price=1000.0,
        atr_value=20.0,
        risk_config=risk_cfg,
        cost_config=cost_cfg,
    )
    assert res_cash.approved is True
    assert res_cash.shares == 2  # 3 shares + fees + slippage exceeds ₹3,000
    assert res_cash.binding_constraint == "cash"

    res_halt = size_long_position(
        equity=85_000.0,
        available_cash=85_000.0,
        entry_open_price=1000.0,
        atr_value=20.0,
        risk_config=risk_cfg,
        cost_config=cost_cfg,
        drawdown_halted=True,
    )
    assert res_halt.approved is False
    assert res_halt.shares == 0
    assert res_halt.binding_constraint == "drawdown_halt"


def test_gap_aware_stop_loss() -> None:
    # Gap down below stop -> MUST fill at Open (920), NOT stop_price (950)
    gap = check_stop_loss_gap_aware(stop_price=950.0, bar_open=920.0, bar_low=910.0)
    assert gap.triggered is True
    assert gap.exit_price == pytest.approx(920.0)
    assert gap.reason == "STOP_LOSS_GAP_OPEN"

    # Intraday breach without gap -> fills at stop_price (950)
    intra = check_stop_loss_gap_aware(stop_price=950.0, bar_open=980.0, bar_low=940.0)
    assert intra.triggered is True
    assert intra.exit_price == pytest.approx(950.0)
    assert intra.reason == "STOP_LOSS_INTRADAY"

    # Not breached
    safe = check_stop_loss_gap_aware(stop_price=950.0, bar_open=980.0, bar_low=951.0)
    assert safe.triggered is False
    assert safe.exit_price is None


def test_drawdown_breaker() -> None:
    cfg = RiskConfig(max_portfolio_drawdown_pct=0.12)
    assert is_drawdown_breached(88_000.0, 100_000.0, cfg) is True
    assert is_drawdown_breached(88_001.0, 100_000.0, cfg) is False
    assert compute_stop_price(1000.0, 10.0, cfg) == pytest.approx(970.0)
