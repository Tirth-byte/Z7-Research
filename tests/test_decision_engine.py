"""Tests for weighted decision engine and explainability invariants."""

import numpy as np
import pandas as pd
import pytest

from trading_engine.config import DecisionConfig, FACTOR_NAMES
from trading_engine.decision_engine import evaluate_row


def test_invalid_weights_raise() -> None:
    with pytest.raises(ValueError, match="sum to 1.0"):
        DecisionConfig(
            weights={
                "trend": 0.5,
                "momentum": 0.5,
                "volatility": 0.5,
                "volume": 0.0,
                "rejection": 0.0,
            }
        )


def test_decision_thresholds_and_contributions() -> None:
    cfg = DecisionConfig()
    dt = pd.Timestamp("2024-06-01")

    bull_row = pd.Series(
        {"trend": 0.8, "momentum": 0.6, "volatility": 0.4, "volume": 0.2, "rejection": 0.2}
    )
    rec = evaluate_row(dt, "TCS.NS", bull_row, cfg)
    expected = 0.30 * 0.8 + 0.25 * 0.6 + 0.15 * 0.4 + 0.15 * 0.2 + 0.15 * 0.2
    assert rec.decision == "BUY"
    assert rec.composite_score == pytest.approx(expected)
    assert sum(rec.factor_contributions.values()) == pytest.approx(rec.composite_score)
    assert "BUY" in rec.reason and "trend" in rec.reason

    bear_row = pd.Series(
        {"trend": -0.6, "momentum": -0.4, "volatility": -0.2, "volume": -0.2, "rejection": -0.2}
    )
    rec_sell = evaluate_row(dt, "TCS.NS", bear_row, cfg)
    assert rec_sell.decision == "SELL"
    assert "SELL" in rec_sell.reason

    neutral_row = pd.Series(
        {"trend": 0.1, "momentum": 0.0, "volatility": 0.1, "volume": 0.0, "rejection": -0.1}
    )
    rec_flat = evaluate_row(dt, "TCS.NS", neutral_row, cfg)
    assert rec_flat.decision == "STAY OUT"
    assert "STAY OUT" in rec_flat.reason


def test_nan_active_factor_forces_stay_out() -> None:
    cfg = DecisionConfig()
    row = pd.Series(
        {"trend": 0.9, "momentum": 0.9, "volatility": np.nan, "volume": 0.9, "rejection": 0.9}
    )
    rec = evaluate_row(pd.Timestamp("2024-01-10"), "INFY.NS", row, cfg)
    assert rec.decision == "STAY OUT"
    assert np.isnan(rec.composite_score)
    assert "volatility" in rec.reason
    for name in FACTOR_NAMES:
        assert name in rec.factor_scores
