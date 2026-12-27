"""Five mathematically defined, normalized [-1, +1] trading factors.

Every factor at date t uses ONLY OHLCV data up to and including the close of
date t (strictly causal / zero look-ahead bias).

Factor summary:
  1. trend      - Dual EMA alignment + price vs fast EMA, tanh-normalized.
  2. momentum   - Volatility-adjusted blended 10d/20d ROC, tanh-normalized.
  3. volatility - Trailing 120d percentile rank of 20d realized volatility
                  (calm regime -> positive, stressed high-vol -> negative).
  4. volume     - 10-day Chaikin Money Flow (CLV-weighted volume imbalance).
  5. rejection  - CUSTOM: 5-day EMA of candle-rejection wick imbalance
                  (lower_wick - upper_wick) / (high - low).
"""

import numpy as np
import pandas as pd

from trading_engine.config import FactorConfig


EPS = 1e-8


def compute_atr(df: pd.DataFrame, window: int = 14) -> pd.Series:
    """Compute Average True Range (Wilder-style EMA of True Range)."""
    high = df["High"]
    low = df["Low"]
    prev_close = df["Close"].shift(1)

    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    return tr.ewm(alpha=1.0 / window, min_periods=window, adjust=False).mean()


def compute_trend_alignment(df: pd.DataFrame, config: FactorConfig) -> pd.Series:
    """Factor 1: Trend Alignment in [-1, +1].

    Formula:
      r_fast  = (EMA_20 - EMA_50) / EMA_50
      r_slow  = (EMA_50 - EMA_100) / EMA_100
      r_price = (Close - EMA_20) / EMA_20
      raw     = 0.4 * r_fast + 0.4 * r_slow + 0.2 * r_price
      score   = tanh(raw / trend_scale)
    """
    close = df["Close"]
    ema_fast = close.ewm(span=config.ema_fast, min_periods=config.ema_fast, adjust=False).mean()
    ema_mid = close.ewm(span=config.ema_mid, min_periods=config.ema_mid, adjust=False).mean()
    ema_slow = close.ewm(span=config.ema_slow, min_periods=config.ema_slow, adjust=False).mean()

    r_fast = (ema_fast - ema_mid) / ema_mid.replace(0.0, np.nan)
    r_slow = (ema_mid - ema_slow) / ema_slow.replace(0.0, np.nan)
    r_price = (close - ema_fast) / ema_fast.replace(0.0, np.nan)

    raw = 0.4 * r_fast + 0.4 * r_slow + 0.2 * r_price
    score = np.tanh(raw / config.trend_scale)
    return score.rename("trend")


def compute_price_momentum(
    df: pd.DataFrame, config: FactorConfig, atr: pd.Series | None = None
) -> pd.Series:
    """Factor 2: Volatility-Adjusted Price Momentum in [-1, +1].

    Formula:
      roc_s = Close_t / Close_{t-10} - 1
      roc_l = Close_t / Close_{t-20} - 1
      atr_pct = max(ATR_14 / Close_t, 1e-4)
      raw   = (0.4 * roc_s + 0.6 * roc_l) / (atr_pct * sqrt(15))
      score = tanh(raw / momentum_scale)
    """
    close = df["Close"]
    if atr is None:
        atr = compute_atr(df, window=config.atr_window)

    roc_short = close / close.shift(config.roc_short) - 1.0
    roc_long = close / close.shift(config.roc_long) - 1.0
    blended_roc = 0.4 * roc_short + 0.6 * roc_long

    atr_pct = (atr / close.replace(0.0, np.nan)).clip(lower=1e-4)
    expected_move = atr_pct * np.sqrt(15.0)

    raw = blended_roc / expected_move
    score = np.tanh(raw / config.momentum_scale)
    return score.rename("momentum")


def compute_volatility_regime(df: pd.DataFrame, config: FactorConfig) -> pd.Series:
    """Factor 3: Volatility Regime in [-1, +1].

    Uses trailing percentile rank of 20-day realized log-return volatility
    within a rolling 120-day lookback window:
      pct_rank = rolling_percentile(vol_20, 120) in [0, 1]
      score    = 1 - 2 * pct_rank
    Calm/low-volatility regimes score positive (favorable for long equities);
    spiking/stressed regimes score negative (risk-off).
    """
    log_ret = np.log(df["Close"] / df["Close"].shift(1))
    vol_20 = log_ret.rolling(window=config.vol_window, min_periods=config.vol_window).std() * np.sqrt(252.0)

    def _pct_rank_last(arr: np.ndarray) -> float:
        last = arr[-1]
        if np.isnan(last):
            return np.nan
        return float(np.mean(arr <= last))

    pct_rank = vol_20.rolling(
        window=config.vol_lookback, min_periods=config.vol_lookback
    ).apply(_pct_rank_last, raw=True)

    score = (1.0 - 2.0 * pct_rank).clip(-1.0, 1.0)
    return score.rename("volatility")


def compute_volume_pressure(df: pd.DataFrame, config: FactorConfig) -> pd.Series:
    """Factor 4: Volume Pressure (Chaikin Money Flow) in [-1, +1].

    Formula:
      clv        = ((Close - Low) - (High - Close)) / (High - Low)
                   (0.0 when High == Low)
      signed_vol = clv * Volume
      score      = rolling_sum(signed_vol, 10) / rolling_sum(Volume, 10)
    """
    high = df["High"]
    low = df["Low"]
    close = df["Close"]
    volume = df["Volume"]

    rng = high - low
    clv = np.where(
        rng > EPS,
        ((close - low) - (high - close)) / rng,
        0.0,
    )
    clv_series = pd.Series(clv, index=df.index, dtype=float)

    signed_vol = clv_series * volume
    num = signed_vol.rolling(window=config.volume_window, min_periods=config.volume_window).sum()
    den = volume.rolling(window=config.volume_window, min_periods=config.volume_window).sum()

    score = np.where(den > EPS, num / den, 0.0)
    # Preserve warm-up NaNs where rolling window isn't complete
    score = pd.Series(score, index=df.index, dtype=float)
    score = score.where(num.notna() & den.notna(), np.nan).clip(-1.0, 1.0)
    return score.rename("volume")


def compute_candle_rejection(df: pd.DataFrame, config: FactorConfig) -> pd.Series:
    """Factor 5 (CUSTOM): Candle-Rejection Imbalance in [-1, +1].

    Measures the relative strength of lower vs upper candlestick wicks:
      lower_wick = min(Open, Close) - Low     (demand absorption / dip buying)
      upper_wick = High - max(Open, Close)    (supply rejection / rally selling)
      daily_rej  = (lower_wick - upper_wick) / (High - Low)   (0 when range ~ 0)
      score      = EMA_5(daily_rej)

    Positive values indicate persistent lower-wick rejection (buyers absorbing
    intraday sell-offs). Negative values indicate overhead supply rejection.
    """
    open_ = df["Open"]
    high = df["High"]
    low = df["Low"]
    close = df["Close"]

    body_low = np.minimum(open_, close)
    body_high = np.maximum(open_, close)
    lower_wick = (body_low - low).clip(lower=0.0)
    upper_wick = (high - body_high).clip(lower=0.0)
    rng = high - low

    daily_rej = np.where(rng > EPS, (lower_wick - upper_wick) / rng, 0.0)
    daily_series = pd.Series(daily_rej, index=df.index, dtype=float).clip(-1.0, 1.0)

    score = daily_series.ewm(
        span=config.rejection_ema, min_periods=config.rejection_ema, adjust=False
    ).mean()
    return score.clip(-1.0, 1.0).rename("rejection")


def compute_all_factors(df: pd.DataFrame, config: FactorConfig | None = None) -> pd.DataFrame:
    """Compute all five normalized factors plus ATR_14 for a single symbol.

    Returned DataFrame is indexed by Date and contains:
      ['trend', 'momentum', 'volatility', 'volume', 'rejection', 'atr']
    """
    cfg = config or FactorConfig()
    atr = compute_atr(df, window=cfg.atr_window).rename("atr")

    out = pd.DataFrame(
        {
            "trend": compute_trend_alignment(df, cfg),
            "momentum": compute_price_momentum(df, cfg, atr=atr),
            "volatility": compute_volatility_regime(df, cfg),
            "volume": compute_volume_pressure(df, cfg),
            "rejection": compute_candle_rejection(df, cfg),
            "atr": atr,
        },
        index=df.index,
    )
    return out
