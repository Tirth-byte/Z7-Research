# Z-7 Research — Five-Factor NSE Trading Engine & Terminal

An explainable, zero-look-ahead, **five-factor** NSE equity trading engine paired with an institutional-grade desktop web research terminal (Light & Dark themes), built for the **Dumroo Hackathon 2026 (Problem 1 · Finance)**.

> **Branding note:** *Z-7 Research* is the product name; the trading methodology uses **five** normalized factors.  
> **Simulation only:** No real-money trading, live market feed, broker API, paid API, or API key is used.

---

## Release Directory Structure

```text
Z7-Research/
├── README.md
├── requirements.txt
├── pytest.ini
├── server.py
├── run_backtest.py
├── import_nse_data.py
├── trading_engine/
├── web/
│   └── vendor/           # TradingView Lightweight Charts v4.2.1 + NOTICE
├── tests/
├── reports/              # Pre-generated machine-readable NSE backtest reports
├── documentation/
│   ├── Z7_Research_Backtest_Report.pdf
│   ├── Z7_Research_One_Page_Design_and_AI_Log.pdf
│   ├── ATTRIBUTION.md
│   ├── AI_LOG.md
│   ├── DESIGN_AND_LIMITS.md
│   └── DEMO_SCRIPT.md
└── SUBMISSION_CHECKLIST.md
```

---

## Prerequisites

- **Python 3.10+** (tested on Python 3.12)
- Modern desktop browser (Chrome, Safari, Firefox, Edge)
- `numpy`, `pandas`, `pytest` (installed via `requirements.txt`)
- Zero paid APIs, subscriptions, or API keys required

---

## Quick Start (Installation)

```bash
cd Z7-Research
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

---

## Step 1: Authorized Official NSE Data Setup (₹0)

Raw NSE historical CSV files are **excluded** from this release package because public redistribution requires authorization from NSE / NSE Data & Analytics Ltd. You can reproduce the exact dataset locally in ~2 minutes at ₹0 cost:

1. Open [https://www.nseindia.com/report-detail/eq_security](https://www.nseindia.com/report-detail/eq_security) in a browser (no login required).
2. Download daily CSV archives (series: `EQ`, date range: `2022-01-01` to latest available) for all five instruments:
   - `RELIANCE`
   - `TCS`
   - `HDFCBANK`
   - `INFY`
   - `ICICIBANK`
3. Place the five downloaded CSV files inside `data_raw_nse/` at the project root.
4. Import, validate, and apply the two verified 1:1 bonus adjustments (`RELIANCE` `2024-10-28`, `HDFCBANK` `2025-08-26`):
   ```bash
   python import_nse_data.py --download-date YYYY-MM-DD
   ```
   This writes normalized CSVs and provenance metadata (`data/metadata.json`) into `data/`.

---

## Step 2: Regenerate Backtest Reports

```bash
python run_backtest.py
```

Outputs are written to `reports/` (`summary.json`, `ablation_dev.csv`, `monthly_returns_dev.csv`, `monthly_returns_test.csv`, `trades_dev.csv`, `trades_test.csv`, `decisions_dev.csv`, `decisions_test.csv`).

---

## Step 3: Launch the Research Terminal

```bash
python server.py
```

Open `http://127.0.0.1:8000` (or pass `--port 8765` to bind a custom port).

If `data/*.csv` have not yet been imported, `server.py` exits cleanly with an informative `[DATA SETUP REQUIRED]` message instead of substituting synthetic or unauthorized data.

### Workspaces
- **Terminal:** 3-column workstation — Market Watch (`RELIANCE`, `TCS`, `HDFCBANK`, `INFY`, `ICICIBANK`), Candlestick + Volume + EMA(20/50/100) + compact execution markers (`B`/`S`/`ST`/`G`) with live hover detail and **Historical Replay** (hides future bars & future portfolio info), Five-Factor Decision Engine, and bottom Portfolio & Executions strip.
- **Backtest:** Horizontal metrics summary, Strategy vs Buy & Hold Equity Curve, Drawdown Analysis with 12% breaker line, Monthly Returns chart & ledger, and Leave-One-Out Factor Ablation (Development Split only).
- **Trade Ledger:** Searchable, sortable closed-trade ledger with instrument, outcome, exit-reason, and date filters, CSV export, inline Trade Inspection panel, and **Open in Terminal** replay jump.
- **Risk:** Configured policies separated from observed historical outcomes, overnight gap-risk explanation, and itemized NSE delivery cost schedule.
- **Methodology:** Exact factor formulas, rationale, look-ahead bias prevention, data provenance, limitations, and **Sources & Credits** (TradingView Apache 2.0 + NSE India attribution).

---

## Step 4: Run Automated Tests

```bash
pytest
```

Expected: **14 passed** (covering factor bounds/causality, decision weights/thresholds, gap-aware stop-losses, position sizing, drawdown halt, signal timing, and exact portfolio accounting).

---

## Key Documentation (`documentation/`)

- `Z7_Research_Backtest_Report.pdf` — 3-page financial report with equity curves, drawdowns, monthly P&L, ablation, costs, and honest interpretation.
- `Z7_Research_One_Page_Design_and_AI_Log.pdf` — Mandatory one-page summary of design, limitations, omissions, and honest AI usage.
- `ATTRIBUTION.md` — Full API, dependency, license, and data-redistribution audit.
- `AI_LOG.md` — Honest AI development log (Antigravity & ChatGPT).
- `DESIGN_AND_LIMITS.md` — Markdown source of design and limits.
- `DEMO_SCRIPT.md` — 2–3 minute live evaluation walkthrough script.

---

## Troubleshooting

- **`[DATA SETUP REQUIRED]` on `python server.py`:** Complete Step 1 (`import_nse_data.py`) so all 5 CSVs exist in `data/`.
- **`Address already in use`:** Pass another port (`python server.py --port 8765`).
- **Missing columns in NSE CSV:** Ensure you downloaded from `https://www.nseindia.com/report-detail/eq_security` with series `EQ`.
- **Charts blank offline:** Verify `web/vendor/lightweight-charts.standalone.production.js` is present (no CDN access is required).
- **No trade rows in Trade Ledger:** Click **Reset** in the filter bar or verify `From` date is not after `To` date.
- **Dark / Light theme:** Use the sun/moon toggle in the top bar (`Light` / `Dark` / `System`, persisted in browser `localStorage`).

---

## Known Limitations

- Strategy is **not** profitable in absolute terms on either period (`-10.02%` Dev, `-7.60%` Final Test); risk controls outperformed Buy & Hold by `+7.61 pp` with `3.4×` lower max drawdown on the Final Test period.
- Drawdown breaker (`12%`) has no recovery rule (halted in cash after `2023-10-25` in Dev).
- Static 5-stock universe (survivorship bias), no sector cap (`HDFCBANK` + `ICICIBANK`), no trailing stops, long-only daily bars, no cash-dividend reinvestment.
- See `documentation/DESIGN_AND_LIMITS.md` and `documentation/Z7_Research_Backtest_Report.pdf` for complete details.
