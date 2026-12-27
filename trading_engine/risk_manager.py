"""Risk management: sizing, exposure cap, gap-aware stop-loss, drawdown halt."""

from dataclasses import dataclass
import math
from typing import Optional

from trading_engine.config import CostConfig, RiskConfig
from trading_engine.costs import estimate_buy_unit_cost


@dataclass(frozen=True)
class PositionSizingResult:
    """Result of risk-based position sizing for a proposed BUY order."""

    approved: bool
    shares: int
    stop_price: float
    stop_distance: float
    risk_budget: float
    max_exposure: float
    binding_constraint: str  # "risk", "exposure", "cash", or rejection reason


@dataclass(frozen=True)
class StopCheckResult:
    """Result of checking a stop-loss against a single OHLC bar."""

    triggered: bool
    exit_price: Optional[float] = None
    reason: str = ""


def compute_stop_price(entry_price: float, atr_value: float, config: RiskConfig) -> float:
    """Compute initial protective stop-loss price for a long position.

    Stop distance = max(atr_stop_multiplier * ATR_14, min_stop_pct * entry_price).
    """
    if entry_price <= 0:
        raise ValueError(f"entry_price must be positive, got {entry_price}")
    atr_dist = config.atr_stop_multiplier * max(atr_value, 0.0)
    min_dist = config.min_stop_pct * entry_price
    stop_distance = max(atr_dist, min_dist)
    return max(entry_price - stop_distance, 0.01)


def size_long_position(
    equity: float,
    available_cash: float,
    entry_open_price: float,
    atr_value: float,
    risk_config: RiskConfig,
    cost_config: CostConfig,
    drawdown_halted: bool = False,
) -> PositionSizingResult:
    """Determine integer share count using risk-based sizing + caps.

    Applies three constraints and takes the minimum:
      1. Risk budget:    floor((equity * risk_per_trade_pct) / stop_distance)
      2. Max exposure:   floor((equity * max_position_exposure_pct) / entry_open_price)
      3. Available cash: floor(available_cash / estimated_buy_unit_cost)
    """
    if drawdown_halted:
        return PositionSizingResult(
            approved=False,
            shares=0,
            stop_price=0.0,
            stop_distance=0.0,
            risk_budget=0.0,
            max_exposure=0.0,
            binding_constraint="drawdown_halt",
        )

    if equity <= 0 or entry_open_price <= 0 or not math.isfinite(atr_value) or atr_value <= 0:
        return PositionSizingResult(
            approved=False,
            shares=0,
            stop_price=0.0,
            stop_distance=0.0,
            risk_budget=0.0,
            max_exposure=0.0,
            binding_constraint="invalid_inputs",
        )

    stop_price = compute_stop_price(entry_open_price, atr_value, risk_config)
    stop_distance = entry_open_price - stop_price
    risk_budget = equity * risk_config.risk_per_trade_pct
    max_exposure = equity * risk_config.max_position_exposure_pct

    shares_by_risk = int(math.floor(risk_budget / stop_distance))
    shares_by_exposure = int(math.floor(max_exposure / entry_open_price))
    unit_cost = estimate_buy_unit_cost(entry_open_price, cost_config)
    shares_by_cash = int(math.floor(max(available_cash, 0.0) / unit_cost))

    candidates = {
        "risk": shares_by_risk,
        "exposure": shares_by_exposure,
        "cash": shares_by_cash,
    }
    binding_constraint = min(candidates, key=candidates.get)
    final_shares = candidates[binding_constraint]

    if final_shares <= 0:
        return PositionSizingResult(
            approved=False,
            shares=0,
            stop_price=stop_price,
            stop_distance=stop_distance,
            risk_budget=risk_budget,
            max_exposure=max_exposure,
            binding_constraint=f"insufficient_{binding_constraint}",
        )

    return PositionSizingResult(
        approved=True,
        shares=final_shares,
        stop_price=stop_price,
        stop_distance=stop_distance,
        risk_budget=risk_budget,
        max_exposure=max_exposure,
        binding_constraint=binding_constraint,
    )


def check_stop_loss_gap_aware(
    stop_price: float,
    bar_open: float,
    bar_low: float,
) -> StopCheckResult:
    """Check whether a long position's stop-loss triggered on a daily bar.

    Realistic gap handling:
      - If Open <= stop_price (overnight gap down): exit at Open, NOT stop_price.
      - Else if Low <= stop_price (intraday breach): exit at stop_price.
    Slippage and transaction fees are applied afterward by the backtester.
    """
    if bar_open <= stop_price:
        return StopCheckResult(triggered=True, exit_price=bar_open, reason="STOP_LOSS_GAP_OPEN")
    if bar_low <= stop_price:
        return StopCheckResult(triggered=True, exit_price=stop_price, reason="STOP_LOSS_INTRADAY")
    return StopCheckResult(triggered=False, exit_price=None, reason="")


def is_drawdown_breached(
    current_equity: float,
    peak_equity: float,
    risk_config: RiskConfig,
) -> bool:
    """Return True when peak-to-trough drawdown meets/exceeds configured limit."""
    if peak_equity <= 0:
        return False
    drawdown = (peak_equity - current_equity) / peak_equity
    return drawdown >= risk_config.max_portfolio_drawdown_pct
