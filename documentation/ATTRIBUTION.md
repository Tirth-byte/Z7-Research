# Third-Party Attribution, API Audit & Data Licensing

**Product:** Z-7 Research (Five-Factor NSE Trading Engine & Research Terminal)  
**Affiliation Disclaimer:** Z-7 Research is an independent hackathon research project. It is **not** affiliated with, sponsored by, or endorsed by the National Stock Exchange of India Limited (NSE), TradingView, Inc., or Yahoo.

---

## 1. Primary Historical Data Source — Official NSE India (₹0)

| Item | Details |
|---|---|
| **Provider** | National Stock Exchange of India Limited (NSE) |
| **Primary Download Portal** | [https://www.nseindia.com/report-detail/eq_security](https://www.nseindia.com/report-detail/eq_security) (Security-wise Price Volume Archives, series `EQ`) |
| **Related Official Portals** | [https://data.nseindia.com/raw-data](https://data.nseindia.com/raw-data) · [https://www.nseindia.com/all-reports](https://www.nseindia.com/all-reports) |
| **Acquisition Method** | Manual browser download (₹0, no registration, no API key) imported offline via `import_nse_data.py` — no scraping or bot bypass |
| **Download Date** | `2026-12-27` |
| **Coverage** | `2022-01-03` to `2026-12-24` (**1,235 daily bars/symbol** for `RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK`) |
| **Corporate Actions Adjusted** | `RELIANCE` 1:1 bonus ex `2024-10-28` (699 pre-ex bars: OHLC ÷ 2, Volume × 2); `HDFCBANK` 1:1 bonus ex `2025-08-26` (905 pre-ex bars: OHLC ÷ 2, Volume × 2). Remaining overnight gaps ≥ 20%: **0**. Cash dividends not reinvested. |
| **Redistribution Terms** | Under NSE's Data Usage & Data Sharing Policy, underlying historical data belongs exclusively to NSE / NSE Data & Analytics Ltd. Personal/non-commercial research downloads are free; **public or commercial redistribution requires explicit authorization/licensing.** Exclude raw/cached NSE CSVs from public repositories and reproduce locally via `import_nse_data.py`. |

> **Prior Development Reference:** Initial Phase 1 prototyping used Yahoo Finance's undocumented `v8/finance/chart` endpoint (dividend-adjusted). It was replaced by official NSE `eq_security` CSVs as the primary dataset.

---

## 2. External API & Cost Audit

Z-7 Research requires **₹0** to run offline:
- **No paid APIs**, **no subscriptions**, **no API keys**, **no external AI/LLM inference calls**, and **no external CDNs**.
- Once normalized CSVs are in `data/` (imported via `import_nse_data.py`), the server and backtester make **zero outbound network requests**.

---

## 3. Third-Party Software & Library Audit

| Component | Provider / Source URL | License | Paid / Key? | Attribution & Redistribution Notes |
|---|---|---|---|---|
| **TradingView Lightweight Charts™ `v4.2.1`** | TradingView, Inc. — [github.com/tradingview/lightweight-charts](https://github.com/tradingview/lightweight-charts) · [tradingview.com](https://www.tradingview.com/) | [Apache License 2.0](http://www.apache.org/licenses/LICENSE-2.0) | No | Vendored locally in `web/vendor/lightweight-charts.standalone.production.js`. Requires preserving copyright notice, `web/vendor/NOTICE`, and public link to `https://www.tradingview.com/` (included in Methodology → Sources & Credits). |
| **Python `3.12`** | Python Software Foundation — [python.org](https://www.python.org/) | PSF License | No | Standard library powers `server.py`, `import_nse_data.py`, and validation utilities. |
| **NumPy `>=1.26.0`** | NumPy Developers — [numpy.org](https://numpy.org/) | BSD-3-Clause | No | Vectorized numerical computations. |
| **Pandas `>=2.1.0`** | NumFOCUS / Pandas — [pandas.pydata.org](https://pandas.pydata.org/) | BSD-3-Clause | No | Time-series alignment, rolling windows, CSV I/O, and report tables. |
| **pytest `>=8.0.0`** | pytest-dev — [docs.pytest.org](https://docs.pytest.org/) | MIT | No | Automated test suite (`tests/`). |

## 4. Development Assistance Attribution
- See [AI_LOG.md](AI_LOG.md) for the honest record of **ChatGPT** and **Antigravity** usage.
