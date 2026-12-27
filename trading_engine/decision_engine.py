"""Explainable weighted decision engine producing BUY / SELL / STAY OUT."""

from dataclasses import dataclass
from typing import Dict

import numpy as np
import pandas as pd

from trading_engine.config import DecisionConfig, FACTOR_NAMES


@dataclass(frozen=True)
class DecisionRecord:
    """Fully auditable snapshot of one symbol's decision at market close."""

    date: pd.Timestamp
    symbol: str
    decision: str  # "BUY", "SELL", or "STAY OUT"
    composite_score: float
    factor_scores: Dict[str, float]
    factor_contributions: Dict[str, float]
    reason: str


def build_reason(
    decision: str,
    composite_score: float,
    contributions: Dict[str, float],
    config: DecisionConfig,
) -> str:
    """Generate a concise, human-readable explanation for every decision."""
    ranked = sorted(contributions.items(), key=lambda kv: kv[1], reverse=True)
    positives = [f"{name} ({val:+.3f})" for name, val in ranked if val > 0.0][:2]
    negatives = [f"{name} ({val:+.3f})" for name, val in reversed(ranked) if val < 0.0][:2]

    if decision == "BUY":
        header = f"BUY (score={composite_score:+.3f} >= {config.buy_threshold:+.2f})"
    elif decision == "SELL":
        header = f"SELL (score={composite_score:+.3f} <= {config.sell_threshold:+.2f})"
    else:
        header = (
            f"STAY OUT (score={composite_score:+.3f} in "
            f"({config.sell_threshold:+.2f}, {config.buy_threshold:+.2f}))"
        )

    parts = [header]
    if positives:
        parts.append("top drivers: " + ", ".join(positives))
    if negatives:
        parts.append("drags: " + ", ".join(negatives))
    return "; ".join(parts)


def evaluate_row(
    date: pd.Timestamp,
    symbol: str,
    factor_row: pd.Series,
    config: DecisionConfig,
) -> DecisionRecord:
    """Evaluate a single day's factor row into an explainable DecisionRecord."""
    factor_scores: Dict[str, float] = {}
    contributions: Dict[str, float] = {}

    # If any active factor is NaN (warm-up period), never emit a trade signal.
    for name in FACTOR_NAMES:
        weight = config.weights[name]
        val = factor_row.get(name, np.nan)
        if weight > 0.0 and (pd.isna(val) or not np.isfinite(float(val))):
            return DecisionRecord(
                date=date,
                symbol=symbol,
                decision="STAY OUT",
                composite_score=np.nan,
                factor_scores={n: float(factor_row.get(n, np.nan)) for n in FACTOR_NAMES},
                factor_contributions={n: np.nan for n in FACTOR_NAMES},
                reason=f"STAY OUT (insufficient history: factor '{name}' is NaN)",
            )
        fval = 0.0 if pd.isna(val) else float(val)
        factor_scores[name] = fval
        contributions[name] = weight * fval

    composite = sum(contributions.values())

    if composite >= config.buy_threshold:
        decision = "BUY"
    elif composite <= config.sell_threshold:
        decision = "SELL"
    else:
        decision = "STAY OUT"

    reason = build_reason(decision, composite, contributions, config)
    return DecisionRecord(
        date=date,
        symbol=symbol,
        decision=decision,
        composite_score=composite,
        factor_scores=factor_scores,
        factor_contributions=contributions,
        reason=reason,
    )


def generate_decisions_df(
    symbol: str,
    factors_df: pd.DataFrame,
    config: DecisionConfig | None = None,
) -> pd.DataFrame:
    """Vectorized + auditable decision table for a full factor time series."""
    cfg = config or DecisionConfig()

    # Compute weighted contributions per factor
    contrib_cols = {}
    active_names = [n for n in FACTOR_NAMES if cfg.weights[n] > 0.0]
    for name in FACTOR_NAMES:
        contrib_cols[f"contrib_{name}"] = factors_df[name] * cfg.weights[name]

    out = factors_df[FACTOR_NAMES + ["atr"]].copy()
    for col_name, series in contrib_cols.items():
        out[col_name] = series

    # Composite score is NaN if any active (non-zero-weight) factor is NaN
    active_valid = factors_df[active_names].notna().all(axis=1)
    composite = sum(contrib_cols[f"contrib_{n}"] for n in active_names)
    out["composite_score"] = composite.where(active_valid, np.nan)

    decisions = pd.Series("STAY OUT", index=out.index, dtype=object)
    decisions = decisions.where(~(active_valid & (out["composite_score"] >= cfg.buy_threshold)), "BUY")
    decisions = decisions.where(~(active_valid & (out["composite_score"] <= cfg.sell_threshold)), "SELL")
    out["decision"] = decisions
    out["symbol"] = symbol

    reasons = []
    for dt, row in out.iterrows():
        if not active_valid.loc[dt]:
            reasons.append("STAY OUT (warm-up: missing active factor value)")
        else:
            contribs = {n: float(row[f"contrib_{n}"]) for n in FACTOR_NAMES}
            reasons.append(
                build_reason(str(row["decision"]), float(row["composite_score"]), contribs, cfg)
            )
    out["reason"] = reasons
    return out
