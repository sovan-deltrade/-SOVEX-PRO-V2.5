import time
import scanner_engine as se

print("Testing CSV Parsing...")
with open("sample_100_watchlist.csv", "rb") as f:
    items = se.parse_uploaded_sheet(f, "sample_100_watchlist.csv")
print(f"Parsed {len(items)} tickers from CSV!")

print("\nTesting scanning top 10 stocks with vectorized bulk prefetch...")
t0 = time.time()
batch = items[:10]
results = se.scan_stock_batch(batch)
t1 = time.time()
print(f"Successfully analyzed {len(results)} stocks in {t1 - t0:.2f} seconds:")
for r in results:
    p = r.pattern
    print(f"-> {r.input_ticker} ({r.resolved_symbol}) | Price: {r.current_price} | Score: {r.final_score:.1f} | Label: {r.setup_label}")
    print(f"   Ext21: {r.extension_21_pct:.1f}% (Extended: {r.is_extended}) | Base Shape: {getattr(p, 'base_shape', 'N/A')}")
    print(f"   Ready: {getattr(p, 'is_ready_now', False)} ({getattr(p, 'ready_setup_type', 'N/A')}) | Pivot: {getattr(p, 'pivot_price', 0)}")

