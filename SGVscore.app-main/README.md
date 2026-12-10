# ⚡ SOVEX PRO | SGVscore Pre-Breakout Contraction & VCP Scanner

**SOVEX PRO** is an interactive equity screener and charting dashboard for identifying high-probability pre-breakout bases (Volatility Contraction Patterns, Bull Flags, 10/21 EMA Pullbacks, and Anchored VWAP absorption) across Indian (NSE/BSE) and US equities.

## ✨ Key Features

- **Flexible Stock Input**:
  - Upload **CSV or Excel (`.xlsx`, `.xls`)** sheets — automatically detects tickers, ISINs, and **company names** (e.g., *Tata Consultancy Service* → `TCS`, *Apple* → `AAPL`) from **any column or any cell** across sheets.
  - Built-in curated **Preset Baskets** and **Paste** input (supports both tickers and company names).
- **Automated SGVscore (Parts A–E)**:
  - **A**: Range Structure & Contraction Tightness
  - **B**: Volume Signature & Dry-Up Inside Base
  - **C**: Macro Trend & Relative Strength vs Benchmark (`^NSEI` / `SPY`)
  - **D**: Price Behaviour Inside Range
  - **E**: Fundamental / Sector Quality Overrides
- **Trade Execution & Position Sizing**:
  - Pivot 1 (Breakout), Pivot 2 (5D Avg Anticipation), 4% Stop Loss, 3R (+12%) Target, and risk-capped position sizing.
  - Anchored VWAP (from impulse pole high) and interactive Plotly candlestick charts.
- **Scan History Center**:
  - Retains the last 2 scanned sheets with side-by-side SGVscore comparison and one-click reload.
- **Exports**:
  - TradingView-ready watchlist `.txt` export and full scored `.csv` export.

## 🚀 Run Locally

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

On Windows, double-click `Run_Sovex_Pro.bat`.

## ☁️ Deploy on Streamlit Community Cloud

1. Push this folder to a GitHub repository (see `GITHUB_DEPLOY_GUIDE.md`).
2. Go to [share.streamlit.io](https://share.streamlit.io/), select your repository, branch `main`, and main file path `streamlit_app.py`.
3. Click **Deploy** — any future `git push` updates the live site automatically.

> **Note:** Uses `yfinance` for delayed market data and NSE equity master (`EQUITY_L.csv`) for Indian company-name resolution. Intended for research and educational screening.
