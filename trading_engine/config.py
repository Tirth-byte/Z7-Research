"""Central configuration with documented and justified parameters.

All parameters are fixed BEFORE inspecting the final untouched test split.
Do NOT tune parameters against the final test set.
"""

from dataclasses import dataclass, field
from typing import Dict, List


# Five liquid, cross-sector Nifty 50 constituents (NSE delivery equities).
# Selected for high daily liquidity, multi-year history, and sector diversity
# (Energy/Telecom, IT, Banking). All share prices allow clean integer sizing
# under ₹25,000 max position exposure on ₹1,00,000 capital.
DEFAULT_UNIVERSE: List[str] = [
    "RELIANCE.NS",
    "TCS.NS",
    "HDFCBANK.NS",
    "INFY.NS",
    "ICICIBANK.NS",
]

FACTOR_NAMES: List[str] = [
    "trend",
    "momentum",
    "volatility",
    "volume",
    "rejection",
]


@dataclass(frozen=True)
class FactorConfig:
    """Parameters governing the five normalized [-1, +1] factors."""

    # 1. Trend Alignment: dual EMA spread + price vs fast EMA.
    # 20/50/100 spans roughly 1, 2.5, and 5 trading months — shorter than
    # 50/200 so we preserve more usable history while avoiding daily noise.
    ema_fast: int = 20
    ema_mid: int = 50
    ema_slow: int = 100
    trend_scale: float = 0.04  # ~4% blended EMA spread saturates tanh gently

    # 2. Price Momentum: volatility-adjusted blended 10d/20d ROC.
    roc_short: int = 10
    roc_long: int = 20
    atr_window: int = 14
    momentum_scale: float = 1.5  # z-like ratio of return to expected ATR move

    # 3. Volatility Regime: trailing percentile rank of 20d realized vol.
    vol_window: int = 20
    vol_lookback: int = 120  # ~6 trading months of regime history

    # 4. Volume Pressure: Chaikin Money Flow (10-day signed CLV volume ratio).
    volume_window: int = 10

    # 5. Custom Candle-Rejection Imbalance: smoothed (lower_wick - upper_wick)/range.
    # 5-day EMA smooths single-candle noise while preserving multi-day absorption.
    rejection_ema: int = 5


@dataclass(frozen=True)
class DecisionConfig:
    """Weights and hysteresis thresholds for the explainable decision engine."""

    # Sum to 1.0. Core directional edge (trend + momentum = 0.55) leads;
    # regime, flow, and candle rejection each contribute 0.15 as confirmation.
    weights: Dict[str, float] = field(
        default_factory=lambda: {
            "trend": 0.30,
            "momentum": 0.25,
            "volatility": 0.15,
            "volume": 0.15,
            "rejection": 0.15,
        }
    )

    # Hysteresis thresholds prevent whipsawing near zero:
    # require stronger conviction to enter (BUY >= +0.25) than to exit (SELL <= -0.15).
    buy_threshold: float = 0.25
    sell_threshold: float = -0.15

    def __post_init__(self) -> None:
        missing = set(FACTOR_NAMES) - set(self.weights.keys())
        if missing:
            raise ValueError(f"Missing factor weights: {sorted(missing)}")
        total = sum(self.weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Factor weights must sum to 1.0, got {total:.6f}")
        if self.buy_threshold <= self.sell_threshold:
            raise ValueError("buy_threshold must be strictly greater than sell_threshold")


@dataclass(frozen=True)
class RiskConfig:
    """Portfolio and per-trade risk management rules.

    Every limit is chosen conservatively for a ₹1,00,000 retail NSE account.
    """

    # Starting simulated capital in INR (₹1,00,000).
    initial_capital: float = 100_000.0

    # Risk 1.0% of current equity per trade (₹1,000 at start).
    # Surviving 10 consecutive stop-outs still leaves ~90% of capital intact.
    risk_per_trade_pct: float = 0.01

    # Cap any single position at 25% of current equity (₹25,000 at start).
    # With 5 stocks in the universe, this allows up to 4 concurrent positions
    # without single-name concentration risk.
    max_position_exposure_pct: float = 0.25

    # Stop-loss distance = max(atr_stop_multiplier * ATR_14, min_stop_pct * entry).
    # 2.0 * ATR accommodates normal daily swing noise; 3% floor avoids tiny stops.
    atr_stop_multiplier: float = 2.0
    min_stop_pct: float = 0.03

    # Portfolio drawdown circuit breaker: halt NEW entries when peak-to-trough
    # drawdown reaches 12%. Protects capital during prolonged bear regimes.
    max_portfolio_drawdown_pct: float = 0.12

    # Monthly profit target: 2.0% per calendar month (~26.8% annualized).
    # Ambitious benchmark reported honestly against every month's actual return.
    monthly_profit_target_pct: float = 0.02


@dataclass(frozen=True)
class CostConfig:
    """Estimated NSE equity delivery transaction costs + slippage.

    Approximates a standard Indian discount broker (e.g., Zerodha delivery):
      - Brokerage: 0% on equity delivery
      - STT (Securities Transaction Tax): 0.10% on buy AND 0.10% on sell
      - Exchange txn charge (NSE): 0.00297% on turnover
      - SEBI turnover fee: 0.0001% on turnover
      - Stamp duty: 0.015% on buy only
      - GST: 18% on (brokerage + exchange txn + SEBI)
      - DP charge: ₹15.93 flat per sell order (CDSL + broker, incl. GST)
      - Slippage: 0.05% (5 bps) unfavorable price impact per side
    """

    brokerage_pct: float = 0.0
    stt_buy_pct: float = 0.001
    stt_sell_pct: float = 0.001
    exchange_txn_pct: float = 0.0000297
    sebi_fee_pct: float = 0.000001
    stamp_duty_buy_pct: float = 0.00015
    gst_rate: float = 0.18
    dp_charge_sell: float = 15.93
    slippage_pct: float = 0.0005


@dataclass(frozen=True)
class BacktestConfig:
    """Data range and strict chronological development / test split."""

    universe: List[str] = field(default_factory=lambda: list(DEFAULT_UNIVERSE))
    data_start: str = "2022-01-01"
    data_end: str = "2026-12-26"

    # Indicators need ~120+ trading days of warm-up (vol_lookback=120 + vol_window=20).
    # Development split starts AFTER warm-up; final test split is NEVER used for tuning.
    dev_start: str = "2022-09-01"
    dev_end: str = "2025-06-30"
    test_start: str = "2025-07-01"
    test_end: str = "2026-12-26"

    factors: FactorConfig = field(default_factory=FactorConfig)
    decision: DecisionConfig = field(default_factory=DecisionConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    costs: CostConfig = field(default_factory=CostConfig)
