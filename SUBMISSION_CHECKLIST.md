# Z-7 Research — Dumroo Hackathon 2026 Submission Checklist

*Product name: **Z-7 Research** (five-factor trading methodology). Checked against the official Problem 1 (Finance) PDF.*

| # | Requirement / Deliverable | Status | Location / Verification |
|---|---|---|---|
| 1 | Five mathematically defined trading factors & rationale | **PASS** | `trading_engine/factors.py`, `documentation/Z7_Research_One_Page_Design_and_AI_Log.pdf`, Methodology workspace |
| 2 | Custom factor (Candle-Rejection Imbalance) | **PASS** | `compute_candle_rejection()` in `trading_engine/factors.py` |
| 3 | Explainable BUY, SELL & STAY OUT decisions | **PASS** | `trading_engine/decision_engine.py`, `reports/decisions_*.csv`, Terminal Decision Engine panel |
| 4 | Entry, exit & position-sizing rules | **PASS** | `trading_engine/config.py`, `trading_engine/risk_manager.py`, `trading_engine/backtester.py` (close signal -> next open fill) |
| 5 | Profit target & risk management | **PASS** | `2.0%/mo` target, `1.0%` risk/trade, `25%` exposure cap, gap-aware ATR stop, `12%` drawdown breaker |
| 6 | At least two years of daily historical data | **PASS** | Official NSE `eq_security` CSVs: `2022-01-03` to `2026-12-24` (1,235 bars/symbol, ~5 years); reproduced locally via `import_nse_data.py` |
| 7 | Transaction costs and slippage | **PASS** | `trading_engine/costs.py` (STT, NSE txn, SEBI, stamp duty, GST, DP charge, `0.05%` slippage/side) |
| 8 | Chronological development & final-test evaluation | **PASS** | Dev: `2022-09-01` to `2025-06-30`; Final Test: `2025-07-01` to `2026-12-24` (zero tuning; re-evaluation of existing holdout period on NSE data) |
| 9 | Factor ablation analysis | **PASS** | `reports/ablation_dev.csv`, Backtest workspace, `documentation/Z7_Research_Backtest_Report.pdf` (Dev split only) |
| 10 | Backtest report (profit by period, win rate, max DD, targets) | **PASS** | `documentation/Z7_Research_Backtest_Report.pdf` (3 pages with vector charts) + `reports/*.csv`, `reports/summary.json` |
| 11 | Working source code & installation instructions | **PASS** | `trading_engine/`, `server.py`, `run_backtest.py`, `import_nse_data.py`, `web/`, `README.md`, `requirements.txt` |
| 12 | Automated tests passing | **PASS** | `pytest`: **14 passed** (signal timing, gap stops, drawdown halt, causality, accounting identity) |
| 13 | One-page design, limits, omissions & honest AI log | **PASS** | `documentation/Z7_Research_One_Page_Design_and_AI_Log.pdf` (**exactly 1 page**, visually verified, no clipping) |
| 14 | Third-party licenses & attribution | **PASS** | `documentation/ATTRIBUTION.md`, `web/vendor/NOTICE`, Methodology -> Sources & Credits |
| 15 | Short demonstration script | **PASS** | `documentation/DEMO_SCRIPT.md` (~2-3 minute walkthrough) |
| 16 | Recorded demonstration presentation | **PASS (External / HeyClicky)** | Final demo presentation produced with HeyClicky (earlier automated Playwright/TTS recordings rejected); attach video file to submission form alongside this ZIP |
| 17 | Live browser visual walkthrough (Light & Dark themes) | **MANUAL VERIFICATION REQUIRED** | Automated Chrome DevTools screenshot capture was unavailable (`DevToolsActivePort` missing); inspect all 5 workspaces locally in a browser before recording |
| 18 | Restricted raw NSE CSVs excluded from archive | **PASS** | `data/` and `data_raw_nse/` are excluded from the release ZIP; reproducible local import instructions are provided in `README.md` |

## Data Redistribution Status
- **Restricted raw/cached NSE CSVs (`data/*.csv`, `data_raw_nse/`):** Excluded from the public release archive.
- **Included reports (`reports/*.csv`, `reports/summary.json`):** Derived strategy performance summaries, monthly returns, trade ledger, and decision logs generated from official NSE `eq_security` data (downloaded `2026-12-27`, `1,235` bars/symbol, two verified 1:1 bonus adjustments).
- **Zero paid dependencies:** No paid APIs, subscriptions, API keys, or external AI inference services are required.
