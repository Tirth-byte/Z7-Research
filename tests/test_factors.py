"""Tests for factor normalization, calculation accuracy, and causality."""

import numpy as np
import pandas as pd
import pytest

from trading_engine.config import FactorConfig
from trading_engine.factors import (
    compute_all_factors,
    compute_candle_rejection,
    compute_volume_pressure,
)


def _make_ohlcv(n: int = 220, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2022-01-03", periods=n)
    log_rets = rng.normal(0.0005, 0.015, size=n)
    close = 1000.0 * np.exp(np.cumsum(log_rets))
    open_ = close * np.exp(rng.normal(0.0, 0.005, size=n))
    high = np.maximum(open_, close) * (1.0 + np.abs(rng.normal(0.0, 0.008, size=n)))
    low = np.minimum(open_, close) * (1.0 - np.abs(rng.normal(0.0, 0.008, size=n)))
    volume = rng.integers(100_000, 1_000_000, size=n).astype(float)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume},
        index=dates,
    )


def test_all_factors_strictly_bounded() -> None:
    df = _make_ohlcv(260)
    factors = compute_all_factors(df, FactorConfig())

    for col in ("trend", "momentum", "volatility", "volume", "rejection"):
        valid = factors[col].dropna()
        assert len(valid) > 50, f"Too few valid rows for {col}"
        assert (valid >= -1.0 - 1e-12).all(), f"{col} fell below -1"
        assert (valid <= 1.0 + 1e-12).all(), f"{col} exceeded +1"


def test_candle_rejection_exact_hammer_and_shooting_star() -> None:
    dates = pd.bdate_range("2024-01-01", periods=6)
    cfg = FactorConfig(rejection_ema=1)

    # Pure hammer: Open=100, Close=100, High=100, Low=90 -> lower=10, upper=0 -> +1.0
    # Pure shooting star: Open=100, Close=100, High=110, Low=100 -> lower=0, upper=10 -> -1.0
    # Flat zero-range candle: O=H=L=C=100 -> 0.0
    df = pd.DataFrame(
        {
            "Open": [100.0, 100.0, 100.0, 100.0, 100.0, 100.0],
            "High": [100.0, 110.0, 100.0, 105.0, 102.0, 110.0],
            "Low": [90.0, 100.0, 100.0, 95.0, 90.0, 98.0],
            "Close": [100.0, 100.0, 100.0, 100.0, 102.0, 98.0],
            "Volume": [1000.0] * 6,
        },
        index=dates,
    )
    rej = compute_candle_rejection(df, cfg)
    assert rej.iloc[0] == pytest.approx(1.0)
    assert rej.iloc[1] == pytest.approx(-1.0)
    assert rej.iloc[2] == pytest.approx(0.0)
    assert rej.iloc[3] == pytest.approx(0.0)
    # Bar 4: body=[100,102], lower=10, upper=0, rng=12 -> +10/12
    assert rej.iloc[4] == pytest.approx(10.0 / 12.0)
    # Bar 5: body=[98,100], lower=0, upper=10, rng=12 -> -10/12
    assert rej.iloc[5] == pytest.approx(-10.0 / 12.0)


def test_volume_pressure_exact_cmf() -> None:
    dates = pd.bdate_range("2024-01-01", periods=3)
    cfg = FactorConfig(volume_window=2)
    # Bar 0: close at high -> CLV=+1, vol=100 -> signed=+100
    # Bar 1: close at mid  -> CLV=0,  vol=100 -> signed=0
    # Bar 2: close at low  -> CLV=-1, vol=300 -> signed=-300
    df = pd.DataFrame(
        {
            "Open": [10.0, 10.0, 10.0],
            "High": [12.0, 12.0, 12.0],
            "Low": [8.0, 8.0, 8.0],
            "Close": [12.0, 10.0, 8.0],
            "Volume": [100.0, 100.0, 300.0],
        },
        index=dates,
    )
    cmf = compute_volume_pressure(df, cfg)
    assert np.isnan(cmf.iloc[0])
    assert cmf.iloc[1] == pytest.approx(100.0 / 200.0)
    assert cmf.iloc[2] == pytest.approx(-300.0 / 400.0)


def test_factors_have_no_lookahead_bias() -> None:
    df = _make_ohlcv(220, seed=7)
    cutoff = 180

    # Mutate all future bars after cutoff wildly
    df_mutated = df.copy()
    df_mutated.iloc[cutoff + 1 :, df_mutated.columns.get_loc("Open")] *= 3.0
    df_mutated.iloc[cutoff + 1 :, df_mutated.columns.get_loc("High")] *= 4.0
    df_mutated.iloc[cutoff + 1 :, df_mutated.columns.get_loc("Low")] *= 0.2
    df_mutated.iloc[cutoff + 1 :, df_mutated.columns.get_loc("Close")] *= 2.5
    df_mutated.iloc[cutoff + 1 :, df_mutated.columns.get_loc("Volume")] *= 10.0

    f_orig = compute_all_factors(df, FactorConfig()).iloc[: cutoff + 1]
    f_mut = compute_all_factors(df_mutated, FactorConfig()).iloc[: cutoff + 1]

    pd.testing.assert_frame_equal(f_orig, f_mut, check_exact=False, atol=1e-12, rtol=1e-12)
