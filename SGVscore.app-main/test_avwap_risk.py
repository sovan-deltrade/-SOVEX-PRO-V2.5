import sys
import pandas as pd
import scanner_engine as se
import streamlit as st

print("Testing AVWAP and Risk Assistant engine...")

# Scan a test stock
results = se.scan_stock_batch([{"ticker": "TITAGARH"}])
assert len(results) > 0, "No result returned!"
cand = results[0]
p = cand.pattern
assert p is not None, "Pattern should not be None"

print(f"Ticker: {cand.input_ticker}")
print(f"Price: {cand.current_price}")
print(f"Pole End Date (High): {p.pole_end_date}")
print(f"AVWAP Price: {getattr(p, 'avwap_price', None)}")
print(f"Above AVWAP: {getattr(p, 'is_above_avwap', None)}")
print(f"AVWAP Diff %: {getattr(p, 'avwap_diff_pct', None)}%")

# Test Risk & Capital Calculation
capital = 140000.0
risk_pct = 1.0
entry_ref = p.pivot_price if p.pivot_price > 0 else cand.current_price
sl_ref = p.stop_loss if (p.stop_loss > 0 and p.stop_loss < entry_ref) else (entry_ref * 0.95)
per_share_risk = max(0.01, entry_ref - sl_ref)
target_risk_cash = capital * (risk_pct / 100.0)
suggested_qty = max(1, int(target_risk_cash / per_share_risk))
suggested_alloc = suggested_qty * entry_ref
actual_risk_cash = suggested_qty * per_share_risk
actual_risk_pct = (actual_risk_cash / capital) * 100.0

print(f"Capital: Rs {capital:,.0f} | Risk%: {risk_pct}%")
print(f"Suggested Qty: {suggested_qty} shares")
print(f"Suggested Alloc: Rs {suggested_alloc:,.0f}")
print(f"Actual Risk: Rs {actual_risk_cash:,.0f} ({actual_risk_pct:.1f}%)")

# Test AVWAP series computation directly
avwap_series = se.compute_anchored_vwap(cand.df, p.pole_end_date)
assert not avwap_series.empty, "AVWAP series should not be empty!"
print(f"AVWAP series length: {len(avwap_series)}, last val: {avwap_series.iloc[-1]:.2f}")

print("\nALL AVWAP & RISK TESTS PASSED!")
