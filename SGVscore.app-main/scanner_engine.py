from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from typing import Any, Callable, Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import requests
import yfinance as yf

BENCHMARKS = {
    "India (NSE / Nifty 50)": "^NSEI",
    "India (BSE / Sensex)": "^BSESN",
    "US (S&P 500)": "SPY",
    "US (Nasdaq 100)": "QQQ",
}

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache_data")
os.makedirs(CACHE_DIR, exist_ok=True)
CACHE_VERSION = "adj_v1"


@dataclass
class ScoreLine:
    code: str
    condition: str
    value: str
    points: float
    max_points: float
    guide: str
    source: str


@dataclass
class SectionScore:
    name: str
    raw: float
    max_points: float
    weight: float
    lines: list[ScoreLine]

    @property
    def weighted(self) -> float:
        if self.max_points <= 0:
            return 0.0
        return (self.raw / self.max_points) * 100.0 * self.weight


@dataclass
class PatternSetup:
    has_pattern: bool
    pattern_type: str
    pivot_price: float
    pivot_2_price: float
    stop_loss: float
    target_3r: float
    risk_pct: float
    reward_pct: float
    risk_reward_ratio: float
    pole_start_date: date
    pole_end_date: date
    pole_gain_pct: float
    pole_bars: int
    base_start_date: date
    base_end_date: date
    base_bars: int
    base_depth_pct: float
    base_high: float
    base_low: float
    distance_to_pivot_pct: float
    distance_to_pivot_2_pct: float
    is_ready_now: bool
    surfing_status: str
    hvq_pole: bool
    volume_dryup_pct: float
    contractions_info: str = ""
    handle_start_date: Optional[date] = None
    vcp_wave_data: Optional[List[Dict[str, Any]]] = None
    base_shape: str = "Orderly U-Shape"
    ready_setup_type: str = "Standard Base"
    avwap_price: float = 0.0
    is_above_avwap: bool = False
    avwap_diff_pct: float = 0.0


@dataclass
class StockCandidate:
    input_ticker: str
    resolved_symbol: str
    exchange: str
    company_name: str = ""
    industry: str = ""
    current_price: float = 0.0
    change_pct: float = 0.0
    df: pd.DataFrame = field(default_factory=pd.DataFrame)
    weekly_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    benchmark_df: Optional[pd.DataFrame] = None
    pattern: Optional[PatternSetup] = None
    sections: list[SectionScore] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def final_score(self) -> float:
        if not self.sections:
            return 0.0
        return sum(s.weighted for s in self.sections)

    @property
    def extension_21_pct(self) -> float:
        if self.df is None or self.df.empty or "EMA21" not in self.df.columns:
            return 0.0
        latest_close = float(self.df["Close"].iloc[-1])
        latest_ema21 = float(self.df["EMA21"].iloc[-1])
        if latest_ema21 <= 0:
            return 0.0
        return float((latest_close - latest_ema21) / latest_ema21 * 100.0)

    @property
    def is_extended(self) -> bool:
        # Overextension guard: >8.0% above 21 EMA means stretched, not pre-breakout coiling
        return self.extension_21_pct > 8.0

    @property
    def setup_label(self) -> str:
        if self.is_extended:
            return "EXTENDED — Wait for Pullback"
        score = self.final_score
        if score >= 80:
            return "PRIME SETUP"
        if score >= 65:
            return "DEVELOPING"
        return "AVOID / WAIT"


def clean_ticker(ticker: Any) -> str:
    if ticker is None or pd.isna(ticker):
        return ""
    t = str(ticker).strip().upper()
    t = t.replace(" ", "").replace("\t", "").replace("\n", "")
    return t


def get_candidate_symbols(ticker: str, market_mode: str = "Auto (NSE / BSE / US)") -> list[tuple[str, str]]:
    base = clean_ticker(ticker)
    if not base:
        return []
    if base.endswith(".NS"):
        return [(base, "NSE")]
    if base.endswith(".BO"):
        return [(base, "BSE")]
    if "." in base or base.startswith("^"):
        return [(base, "Direct")]

    if market_mode == "NSE only":
        return [(f"{base}.NS", "NSE")]
    if market_mode == "BSE only":
        return [(f"{base}.BO", "BSE")]
    if market_mode == "US only":
        return [(base, "US")]

    us_majors = {
        "AAPL", "NVDA", "MSFT", "AMZN", "GOOGL", "GOOG", "META", "TSLA",
        "AMD", "PLTR", "AVGO", "SUPX", "NFLX", "INTC", "QCOM", "ARM", "SMCI",
        "SPY", "QQQ", "IWM", "COIN", "CRM", "UBER", "ABNB", "SNOW"
    }
    if base in us_majors:
        return [(base, "US"), (f"{base}.NS", "NSE"), (f"{base}.BO", "BSE")]

    return [
        (f"{base}.NS", "NSE"),
        (base, "US"),
        (f"{base}.BO", "BSE"),
    ]


def flatten_yfinance(raw: pd.DataFrame) -> pd.DataFrame:
    if raw.empty:
        return raw
    out = raw.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = [str(col[0]) for col in out.columns]
    out = out.rename(columns=str.title)
    needed = ["Open", "High", "Low", "Close", "Volume"]
    for col in needed:
        if col not in out.columns:
            out[col] = np.nan
    out = out[needed + [c for c in out.columns if c not in needed]]
    out = out.dropna(subset=["Open", "High", "Low", "Close"], how="any")
    out.index = pd.to_datetime(out.index).tz_localize(None)
    out = out[~out.index.duplicated(keep="last")]
    return out.sort_index()


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    c = out["Close"]
    h = out["High"]
    l = out["Low"]
    v = out["Volume"]

    out["EMA10"] = c.ewm(span=10, adjust=False).mean()
    out["EMA20"] = c.ewm(span=20, adjust=False).mean()
    out["EMA21"] = c.ewm(span=21, adjust=False).mean()
    out["SMA50"] = c.rolling(50, min_periods=20).mean()
    out["SMA150"] = c.rolling(150, min_periods=40).mean()
    out["SMA200"] = c.rolling(200, min_periods=50).mean()
    out["VolMA20"] = v.rolling(20, min_periods=5).mean()
    out["VolMA50"] = v.rolling(50, min_periods=10).mean()

    intraday_range = (h - l).replace(0, np.nan)
    out["ADRPct"] = (intraday_range / c.replace(0, np.nan)) * 100
    out["PrevClose"] = c.shift(1)
    out["UpDay"] = c > out["PrevClose"]
    out["DownDay"] = c < out["PrevClose"]
    out["BodyPct"] = ((c - out["Open"]).abs() / c.replace(0, np.nan)) * 100
    out["ClosePosition"] = (c - l) / intraday_range

    # True Range & ATR14 (volatility metrics)
    prev_c = out["PrevClose"]
    tr1 = h - l
    tr2 = (h - prev_c).abs()
    tr3 = (l - prev_c).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    out["TR"] = tr
    out["ATR14"] = tr.rolling(14, min_periods=5).mean()
    return out


def weekly_from_daily(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    weekly = df.resample("W-FRI").agg({
        "Open": "first",
        "High": "max",
        "Low": "min",
        "Close": "last",
        "Volume": "sum",
    })
    weekly = weekly.dropna(subset=["Open", "High", "Low", "Close"])
    return add_indicators(weekly)


def fetch_symbol_data(symbol: str, lookback_days: int = 400) -> pd.DataFrame:
    clean_sym = re.sub(r"[^A-Za-z0-9_.-]", "", symbol)
    cache_file = os.path.join(CACHE_DIR, f"{clean_sym}_{CACHE_VERSION}.parquet")

    if os.path.exists(cache_file):
        mtime = datetime.fromtimestamp(os.path.getmtime(cache_file))
        if datetime.now() - mtime < timedelta(hours=6):
            try:
                cached_df = pd.read_parquet(cache_file)
                if not cached_df.empty:
                    return cached_df
            except Exception:
                pass

    end_dt = datetime.now().date()
    start_dt = end_dt - timedelta(days=lookback_days)
    try:
        raw = yf.download(
            symbol,
            start=start_dt.isoformat(),
            end=(end_dt + timedelta(days=1)).isoformat(),
            auto_adjust=True,
            progress=False,
            threads=False,
        )
        df = flatten_yfinance(raw)
        if not df.empty:
            df = add_indicators(df)
            try:
                df.to_parquet(cache_file)
            except Exception:
                pass
            return df
    except Exception:
        pass

    return pd.DataFrame()


def prefetch_bulk_symbols(symbols: List[str], lookback_days: int = 400) -> None:
    """Pre-downloads uncached symbols in vectorized multi-ticker batches to eliminate network latency."""
    uncached: List[str] = []
    end_dt = datetime.now().date()
    start_dt = end_dt - timedelta(days=lookback_days)

    for sym in symbols:
        clean_sym = re.sub(r"[^A-Za-z0-9_.-]", "", sym)
        cache_file = os.path.join(CACHE_DIR, f"{clean_sym}_{CACHE_VERSION}.parquet")
        if os.path.exists(cache_file):
            try:
                mtime = datetime.fromtimestamp(os.path.getmtime(cache_file))
                if datetime.now() - mtime < timedelta(hours=6):
                    continue
            except Exception:
                pass
        uncached.append(sym)

    if not uncached:
        return

    # Download in vectorized batches of up to 40 tickers for speed and high throughput
    batch_chunk_size = 40
    for i in range(0, len(uncached), batch_chunk_size):
        chunk = uncached[i:i + batch_chunk_size]
        try:
            raw = yf.download(
                chunk,
                start=start_dt.isoformat(),
                end=(end_dt + timedelta(days=1)).isoformat(),
                auto_adjust=True,
                group_by="ticker",
                threads=True,
                progress=False,
            )
            if raw is None or raw.empty:
                continue

            if isinstance(raw.columns, pd.MultiIndex) and hasattr(raw.columns, "levels") and len(raw.columns.levels) > 0:
                available_syms = list(raw.columns.levels[0])
                for sym in chunk:
                    if sym in available_syms:
                        try:
                            df_sym = raw[sym].dropna(how="all")
                            df_clean = flatten_yfinance(df_sym)
                            if not df_clean.empty and len(df_clean) >= 20:
                                df_clean = add_indicators(df_clean)
                                clean_sym = re.sub(r"[^A-Za-z0-9_.-]", "", sym)
                                c_file = os.path.join(CACHE_DIR, f"{clean_sym}_{CACHE_VERSION}.parquet")
                                df_clean.to_parquet(c_file)
                        except Exception:
                            pass
            elif len(chunk) == 1:
                sym = chunk[0]
                df_clean = flatten_yfinance(raw)
                if not df_clean.empty and len(df_clean) >= 20:
                    df_clean = add_indicators(df_clean)
                    clean_sym = re.sub(r"[^A-Za-z0-9_.-]", "", sym)
                    c_file = os.path.join(CACHE_DIR, f"{clean_sym}_{CACHE_VERSION}.parquet")
                    df_clean.to_parquet(c_file)
        except Exception:
            pass

# =========================================================================
# ADVANCED PATTERN RECOGNITION (CUP & HANDLE, VCP, BULL FLAG, FLAT BASE)
# =========================================================================

def detect_cup_and_handle(recent_df: pd.DataFrame) -> Optional[Dict[str, Any]]:
    if len(recent_df) < 30:
        return None

    n = len(recent_df)
    for handle_len in range(3, min(14, n - 20)):
        handle_df = recent_df.iloc[-handle_len:]
        cup_df = recent_df.iloc[:-handle_len]
        if len(cup_df) < 18:
            continue

        right_lip_high = float(cup_df.iloc[-6:]["High"].max())
        cup_low = float(cup_df["Low"].min())
        cup_low_idx = int(np.argmin(cup_df["Low"].values))

        if cup_low_idx < 4 or cup_low_idx > len(cup_df) - 4:
            continue

        left_lip_df = cup_df.iloc[:cup_low_idx]
        left_lip_high = float(left_lip_df["High"].max())

        lip_diff = abs(right_lip_high - left_lip_high) / left_lip_high * 100.0
        if lip_diff > 7.0:
            continue

        cup_pivot = max(left_lip_high, right_lip_high)
        cup_depth = (cup_pivot - cup_low) / cup_pivot * 100.0

        if not (10.0 <= cup_depth <= 38.0):
            continue

        handle_high = float(handle_df["High"].max())
        handle_low = float(handle_df["Low"].min())
        handle_depth = (cup_pivot - handle_low) / cup_pivot * 100.0

        if handle_depth <= 15.0 and handle_high <= cup_pivot * 1.03:
            return {
                "pattern_type": "Cup & Handle",
                "pivot_1": cup_pivot,
                "base_start": cup_df.iloc[0].name.date(),
                "base_bars": len(cup_df) + handle_len,
                "base_depth": cup_depth,
                "base_low": cup_low,
                "handle_start_date": handle_df.iloc[0].name.date(),
                "handle_depth": handle_depth,
            }
    return None


def detect_vcp_waves(base_df: pd.DataFrame) -> Tuple[bool, str, List[Dict[str, Any]]]:
    if len(base_df) < 12:
        return False, "", []

    n = len(base_df)
    seg_len = max(4, n // 3)
    c1 = base_df.iloc[:seg_len]
    c2 = base_df.iloc[seg_len:2 * seg_len]
    c3 = base_df.iloc[2 * seg_len:]

    h1, l1 = float(c1["High"].max()), float(c1["Low"].min())
    h2, l2 = float(c2["High"].max()), float(c2["Low"].min())
    h3, l3 = float(c3["High"].max()), float(c3["Low"].min()) if len(c3) >= 3 else (0.0, 0.0)

    depth1 = (h1 - l1) / h1 * 100.0 if h1 > 0 else 0.0
    depth2 = (h2 - l2) / h2 * 100.0 if h2 > 0 else 0.0
    depth3 = (h3 - l3) / h3 * 100.0 if (h3 > 0 and len(c3) >= 3) else 0.0

    w1 = {"label": "T1", "start": c1.index[0], "end": c1.index[-1], "high": h1, "low": l1, "depth": depth1}
    w2 = {"label": "T2", "start": c2.index[0], "end": c2.index[-1], "high": h2, "low": l2, "depth": depth2}
    w3 = {"label": "T3", "start": c3.index[0], "end": c3.index[-1], "high": h3, "low": l3, "depth": depth3} if len(c3) >= 3 else None

    if depth3 > 0 and w3 is not None:
        if depth1 > depth2 > depth3:
            return True, f"T1: -{depth1:.1f}% | T2: -{depth2:.1f}% | T3: -{depth3:.1f}%", [w1, w2, w3]
        elif depth1 > depth2 and depth3 <= depth2 * 1.15:
            return True, f"T1: -{depth1:.1f}% | T2: -{depth2:.1f}%", [w1, w2]
    else:
        if depth1 > depth2:
            return True, f"T1: -{depth1:.1f}% | T2: -{depth2:.1f}%", [w1, w2]

    return False, "", []


def compute_anchored_vwap(df: pd.DataFrame, anchor_date: date | pd.Timestamp) -> pd.Series:
    """Computes Anchored VWAP series starting from anchor_date up to the end of df."""
    if df is None or df.empty or "Volume" not in df.columns or "Close" not in df.columns:
        return pd.Series(dtype=float)
    try:
        anchor_ts = pd.Timestamp(anchor_date)
        mask = df.index >= anchor_ts
        if not mask.any():
            return pd.Series(dtype=float)
        sub = df.loc[mask]
        tp = (sub["High"] + sub["Low"] + sub["Close"]) / 3.0
        cum_vol = sub["Volume"].cumsum()
        cum_pv = (tp * sub["Volume"]).cumsum()
        avwap_sub = cum_pv / cum_vol.replace(0, np.nan)
        return avwap_sub
    except Exception:
        return pd.Series(dtype=float)


def detect_prebreakout_pattern(df: pd.DataFrame) -> PatternSetup:
    if len(df) < 50:
        return PatternSetup(
            has_pattern=False,
            pattern_type="Insufficient Data",
            pivot_price=0.0,
            pivot_2_price=0.0,
            stop_loss=0.0,
            target_3r=0.0,
            risk_pct=0.0,
            reward_pct=0.0,
            risk_reward_ratio=0.0,
            pole_start_date=date.today(),
            pole_end_date=date.today(),
            pole_gain_pct=0.0,
            pole_bars=0,
            base_start_date=date.today(),
            base_end_date=date.today(),
            base_bars=0,
            base_depth_pct=0.0,
            base_high=0.0,
            base_low=0.0,
            distance_to_pivot_pct=0.0,
            distance_to_pivot_2_pct=0.0,
            is_ready_now=False,
            surfing_status="No Base",
            hvq_pole=False,
            volume_dryup_pct=0.0,
        )

    recent_df = df.tail(80).copy()
    latest_bar = recent_df.iloc[-1]
    latest_close = float(latest_bar["Close"])
    latest_date = latest_bar.name.date()

    last_5_closes = recent_df.tail(5)["Close"].values
    pivot_2 = float(np.mean(last_5_closes))

    ch_result = detect_cup_and_handle(recent_df)
    is_cup_handle = (ch_result is not None)

    best_pivot_idx = -1
    best_pivot_high = 0.0
    best_pole_gain = 0.0
    best_pole_start_idx = 0

    for base_len in range(6, min(45, len(recent_df) - 15)):
        candidate_base = recent_df.iloc[-base_len:]
        candidate_pivot = float(candidate_base["High"].max())
        pivot_loc = candidate_base["High"].idxmax()
        pivot_bar_pos = recent_df.index.get_loc(pivot_loc)

        if pivot_bar_pos < 10:
            continue

        pole_search_window = recent_df.iloc[max(0, pivot_bar_pos - 30):pivot_bar_pos + 1]
        pole_low = float(pole_search_window["Low"].min())
        pole_low_idx = pole_search_window["Low"].idxmin()
        pole_low_pos = recent_df.index.get_loc(pole_low_idx)

        if pole_low <= 0:
            continue

        pole_gain = (candidate_pivot - pole_low) / pole_low * 100.0
        pole_bars = pivot_bar_pos - pole_low_pos + 1

        if pole_gain >= 18.0 and pole_bars >= 4:
            base_low = float(candidate_base["Low"].min())
            pullback_depth = (candidate_pivot - base_low) / candidate_pivot * 100.0

            if pullback_depth <= 32.0:
                if pole_gain > best_pole_gain:
                    best_pole_gain = pole_gain
                    best_pivot_high = candidate_pivot
                    best_pivot_idx = pivot_bar_pos
                    best_pole_start_idx = pole_low_pos

    if is_cup_handle:
        pivot_price = ch_result["pivot_1"]
        base_low = ch_result["base_low"]
        base_depth = ch_result["base_depth"]
        base_start_date = ch_result["base_start"]
        base_end_date = latest_date
        base_df = recent_df.loc[recent_df.index >= pd.Timestamp(base_start_date)]
        base_bars = ch_result["base_bars"]
        pole_gain = max(25.0, best_pole_gain)
        pole_bars = 12
        pole_start_date = recent_df.iloc[max(0, len(recent_df) - base_bars - 12)].name.date()
        pole_end_date = base_start_date
        has_pattern = True
        pattern_type = "Cup & Handle"
        contractions_info = f"Handle depth: -{ch_result['handle_depth']:.1f}%"
        handle_start_date = ch_result.get("handle_start_date")
        vcp_wave_data = None
    elif best_pivot_idx != -1 and best_pole_gain >= 15.0:
        pole_start_date = recent_df.iloc[best_pole_start_idx].name.date()
        pole_end_date = recent_df.iloc[best_pivot_idx].name.date()
        base_start_date = recent_df.iloc[best_pivot_idx].name.date()
        base_end_date = latest_date
        base_df = recent_df.loc[recent_df.index >= pd.Timestamp(base_start_date)]
        if base_df.empty:
            base_df = recent_df.iloc[-12:]
        pivot_price = best_pivot_high
        base_low = float(base_df["Low"].min())
        base_depth = (pivot_price - base_low) / pivot_price * 100.0
        pole_bars = best_pivot_idx - best_pole_start_idx + 1
        pole_gain = best_pole_gain
        base_bars = len(base_df)
        has_pattern = True

        is_vcp, vcp_info, vcp_waves = detect_vcp_waves(base_df)
        vcp_wave_data = vcp_waves if is_vcp else None
        if is_vcp:
            pattern_type = "Volatility Contraction Pattern (VCP)"
            contractions_info = vcp_info
        elif base_bars <= 12 and base_depth <= 16:
            pattern_type = "5-Star Bull Flag / Pennant"
            contractions_info = f"Tight Flag (-{base_depth:.1f}%)"
        elif base_depth <= 10:
            pattern_type = "High Tight Flat Base"
            contractions_info = f"Flat Box (-{base_depth:.1f}%)"
        else:
            pattern_type = "Controlled Contraction Base"
            contractions_info = f"Base (-{base_depth:.1f}%)"
        handle_start_date = None
    else:
        vcp_wave_data = None
        base_len = 15
        base_df = recent_df.iloc[-base_len:]
        pivot_price = float(base_df["High"].max())
        base_low = float(base_df["Low"].min())
        base_depth = (pivot_price - base_low) / pivot_price * 100.0
        pole_bars = 10
        pole_gain = 20.0
        pole_start_date = recent_df.iloc[-25].name.date()
        pole_end_date = base_df.iloc[0].name.date()
        base_start_date = base_df.iloc[0].name.date()
        base_end_date = latest_date
        base_bars = len(base_df)
        has_pattern = False
        pattern_type = "Consolidation Base"
        contractions_info = ""
        handle_start_date = None

    ema10_closes_above = int((base_df["Close"] >= base_df["EMA10"] * 0.99).sum())
    ema21_closes_above = int((base_df["Close"] >= base_df["EMA21"] * 0.985).sum())
    total_base_candles = max(1, len(base_df))
    ema10_pct = ema10_closes_above / total_base_candles
    ema21_pct = ema21_closes_above / total_base_candles

    if ema10_pct >= 0.75:
        surfing_status = "Surfing 10 & 21 EMA Cleanly"
    elif ema21_pct >= 0.70:
        surfing_status = "Riding 21 EMA Support"
    else:
        surfing_status = "Choppy / EMA Violations"

    pole_df = recent_df.loc[(recent_df.index >= pd.Timestamp(pole_start_date)) & (recent_df.index <= pd.Timestamp(pole_end_date))]
    pole_avg_vol = float(pole_df["Volume"].mean()) if not pole_df.empty else 1.0
    base_avg_vol = float(base_df["Volume"].mean()) if not base_df.empty else 1.0
    volume_dryup = (base_avg_vol / pole_avg_vol * 100.0) if pole_avg_vol > 0 else 100.0

    hvq_pole = False
    if not pole_df.empty and "VolMA20" in pole_df.columns:
        hvq_pole = bool(((pole_df["Volume"] >= pole_df["VolMA20"] * 1.8) & (pole_df["Close"] > pole_df["Open"])).any())

    # Base Shape Verification (Orderly U-Shape vs Violent V-Drop)
    # [NOTE: Threshold 2.5x is provisional / implemented but unvalidated until backtesting]
    base_shape = "Orderly U-Shape"
    if len(base_df) >= 4:
        daily_moves = (base_df["Close"] - base_df["Open"]) / base_df["Open"] * 100.0
        abs_ranges = (base_df["High"] - base_df["Low"]) / base_df["Close"] * 100.0
        avg_abs_range = float(abs_ranges.mean()) if not abs_ranges.empty else 2.0
        min_bar_pct = float(daily_moves.min())

        # Check for violent single-day drop exceeding 2.5x typical daily range
        if min_bar_pct < -max(4.0, 2.5 * avg_abs_range):
            base_shape = "Violent V-Drop"
        else:
            # Check for down-bar deceleration: split base into halves
            half = len(base_df) // 2
            first_half = base_df.iloc[:half]
            second_half = base_df.iloc[half:]
            first_half_down_moves = (first_half["Close"] < first_half["Open"]).sum()
            second_half_down_moves = (second_half["Close"] < second_half["Open"]).sum()
            if second_half_down_moves <= first_half_down_moves:
                base_shape = "Orderly U-Shape"
            else:
                base_shape = "Symmetrical Contraction"

    dist_to_p1 = (latest_close - pivot_price) / pivot_price * 100.0
    dist_to_p2 = (latest_close - pivot_2) / pivot_2 * 100.0

    latest_atr = float(latest_bar.get("ATR14", latest_close * 0.025))
    if latest_atr <= 0:
        latest_atr = latest_close * 0.025

    dist_p1_atr = (latest_close - pivot_price) / latest_atr
    dist_p2_atr = (latest_close - pivot_2) / latest_atr

    # Volatility/ATR-relative breakout pivot proximity:
    # Within 1.0 ATR below pivot or up to 0.4 ATR above pivot
    pivot_ready_atr = (-1.0 <= dist_p1_atr <= 0.4) or (abs(dist_p2_atr) <= 0.6)
    pivot_ready_pct = (-3.5 <= dist_to_p1 <= 1.5) or (abs(dist_to_p2) <= 1.5)
    pivot_proximity_ready = pivot_ready_atr or pivot_ready_pct

    # 10 EMA Throwback / Support condition:
    # Price is resting on / within 0.65 ATR of 10 EMA, 10 EMA is above 21 EMA, and volume is dry (<1.25x VolMA20)
    latest_ema10 = float(latest_bar.get("EMA10", latest_close))
    latest_ema21 = float(latest_bar.get("EMA21", latest_close * 0.95))
    latest_vol = float(latest_bar.get("Volume", 0))
    latest_volma20 = float(latest_bar.get("VolMA20", latest_vol or 1))

    ema10_dist_atr = abs(latest_close - latest_ema10) / latest_atr
    ema10_throwback_ready = (
        (ema10_dist_atr <= 0.65 or abs(latest_close - latest_ema10) / latest_close <= 0.012)
        and (latest_ema10 >= latest_ema21 * 0.99)
        and (latest_vol <= latest_volma20 * 1.25)
    )

    is_ready_now = bool(pivot_proximity_ready or ema10_throwback_ready)

    if pivot_ready_atr or pivot_ready_pct:
        ready_setup_type = "Breakout Pivot" if dist_to_p1 >= -1.5 else "Pivot 2 Setup"
    elif ema10_throwback_ready:
        ready_setup_type = "10 EMA Throwback"
    else:
        ready_setup_type = "Standard Base"

    recent_base_low = float(base_df.tail(6)["Low"].min())
    latest_ema21 = float(latest_bar.get("EMA21", latest_close * 0.95))
    stop_loss = max(recent_base_low * 0.99, latest_ema21 * 0.985)
    if stop_loss >= latest_close:
        stop_loss = latest_close * 0.94

    risk_pct = (latest_close - stop_loss) / latest_close * 100.0
    target_3r = latest_close + (latest_close - stop_loss) * 3.0
    reward_pct = (target_3r - latest_close) / latest_close * 100.0
    risk_reward = reward_pct / risk_pct if risk_pct > 0 else 3.0

    # Anchored VWAP from Impulse Pole High (pole_end_date)
    avwap_price = 0.0
    is_above_avwap = False
    avwap_diff_pct = 0.0
    if pole_end_date and not df.empty and "Volume" in df.columns:
        anchor_ts = pd.Timestamp(pole_end_date)
        sub_avwap = df.loc[df.index >= anchor_ts]
        if len(sub_avwap) >= 1:
            tp = (sub_avwap["High"] + sub_avwap["Low"] + sub_avwap["Close"]) / 3.0
            cum_vol = sub_avwap["Volume"].cumsum()
            if float(cum_vol.iloc[-1]) > 0:
                avwap_val = float(((tp * sub_avwap["Volume"]).cumsum() / cum_vol).iloc[-1])
                avwap_price = round(avwap_val, 2)
                is_above_avwap = bool(latest_close >= avwap_val)
                avwap_diff_pct = round(((latest_close - avwap_val) / avwap_val) * 100.0, 1)

    return PatternSetup(
        has_pattern=has_pattern,
        pattern_type=pattern_type,
        pivot_price=round(pivot_price, 2),
        pivot_2_price=round(pivot_2, 2),
        stop_loss=round(stop_loss, 2),
        target_3r=round(target_3r, 2),
        risk_pct=round(risk_pct, 2),
        reward_pct=round(reward_pct, 2),
        risk_reward_ratio=round(risk_reward, 2),
        pole_start_date=pole_start_date,
        pole_end_date=pole_end_date,
        pole_gain_pct=round(pole_gain, 1),
        pole_bars=pole_bars,
        base_start_date=base_start_date,
        base_end_date=base_end_date,
        base_bars=base_bars,
        base_depth_pct=round(base_depth, 1),
        base_high=round(pivot_price, 2),
        base_low=round(base_low, 2),
        distance_to_pivot_pct=round(dist_to_p1, 2),
        distance_to_pivot_2_pct=round(dist_to_p2, 2),
        is_ready_now=is_ready_now,
        surfing_status=surfing_status,
        hvq_pole=hvq_pole,
        volume_dryup_pct=round(volume_dryup, 1),
        contractions_info=contractions_info,
        handle_start_date=handle_start_date,
        vcp_wave_data=vcp_wave_data,
        base_shape=base_shape,
        ready_setup_type=ready_setup_type,
        avwap_price=avwap_price,
        is_above_avwap=is_above_avwap,
        avwap_diff_pct=avwap_diff_pct,
    )

def score_threshold(value: float | int | None, rules: list[tuple[Callable[[float], bool], float]]) -> float:
    if value is None or pd.isna(value):
        return 0.0
    v = float(value)
    for predicate, points in rules:
        if predicate(v):
            return float(points)
    return 0.0


def calculate_sgv_sections(
    df: pd.DataFrame,
    pattern: PatternSetup,
    benchmark_df: Optional[pd.DataFrame] = None,
    manual_overrides: Optional[Dict[str, str]] = None,
) -> Tuple[list[SectionScore], dict[str, Any]]:
    if manual_overrides is None:
        manual_overrides = {}

    latest = df.iloc[-1]
    close = float(latest["Close"])
    high_52w = float(df["High"].tail(252).max()) if len(df) >= 20 else float(df["High"].max())
    dist_52w = (high_52w - close) / high_52w * 100.0 if high_52w > 0 else 0.0

    base_df = df.loc[(df.index >= pd.Timestamp(pattern.base_start_date)) & (df.index <= pd.Timestamp(pattern.base_end_date))]
    if base_df.empty:
        base_df = df.tail(pattern.base_bars)

    range_high = pattern.base_high
    range_low = pattern.base_low
    tightness = (range_high - range_low) / range_low * 100.0 if range_low > 0 else 10.0

    # Part A: Range Structure Quality
    a1_pts = score_threshold(tightness, [
        (lambda x: x < 5.0, 20),
        (lambda x: x < 8.0, 16),
        (lambda x: x < 12.0, 12),
        (lambda x: x < 18.0, 6),
    ])
    a2_pts = score_threshold(pattern.base_bars, [
        (lambda x: x >= 20, 15),
        (lambda x: x >= 15, 12),
        (lambda x: x >= 10, 9),
        (lambda x: x >= 6, 6),
    ])
    a3_val = manual_overrides.get("a3", "All 3 swings contracting" if "VCP" in pattern.pattern_type else ("2 of 3 swings contracting" if pattern.base_bars >= 12 else "1 of 3 swings contracting"))
    a3_pts = 15.0 if a3_val == "All 3 swings contracting" else 10.0 if a3_val == "2 of 3 swings contracting" else 5.0

    a4_val = manual_overrides.get("a4", "Yes - clear higher lows forming" if pattern.surfing_status.startswith("Surfing") else "Partial - some higher lows")
    a4_pts = 10.0 if a4_val.startswith("Yes") else 5.0 if a4_val.startswith("Partial") else 0.0

    a5_pts = score_threshold(dist_52w, [
        (lambda x: x <= 10.0, 10),
        (lambda x: x <= 15.0, 8),
        (lambda x: x <= 20.0, 5),
        (lambda x: x <= 25.0, 3),
    ])
    a6_pts = score_threshold(pattern.pole_gain_pct, [
        (lambda x: x >= 40.0, 10),
        (lambda x: x >= 25.0, 8),
        (lambda x: x >= 15.0, 6),
        (lambda x: x >= 8.0, 3),
    ])
    coiling_val = "Yes - coiling toward upper boundary" if pattern.is_ready_now else "Neutral - mid-range"
    a7_pts = 10.0 if pattern.is_ready_now else 5.0

    a_lines = [
        ScoreLine("A1", "Range Tightness %", f"{tightness:.1f}%", a1_pts, 20, "<5=20 | <8=16 | <12=12 | <18=6", "Auto"),
        ScoreLine("A2", "Number of Bars Inside Range", str(pattern.base_bars), a2_pts, 15, ">=20=15 | >=15=12 | >=10=9 | >=6=6", "Auto"),
        ScoreLine("A3", "VCP-Style Contraction Pattern", a3_val, a3_pts, 15, "All 3=15 | 2 of 3=10 | 1 of 3=5", "Auto"),
        ScoreLine("A4", "Higher Lows Inside the Base", a4_val, a4_pts, 10, "Yes=10 | Partial=5", "Auto"),
        ScoreLine("A5", "Within 25% of 52-Week High", f"{dist_52w:.1f}%", a5_pts, 10, "<=10=10 | <=15=8 | <=20=5 | <=25=3", "Auto"),
        ScoreLine("A6", "Prior Move Magnitude (The Pole)", f"+{pattern.pole_gain_pct:.1f}%", a6_pts, 10, ">=40=10 | >=25=8 | >=15=6 | >=8=3", "Auto"),
        ScoreLine("A7", "Price Coiling at Pivot", coiling_val, a7_pts, 10, "Coiling=10 | Neutral=5", "Auto"),
    ]

    # Part B: Volume Signature Inside Range
    b1_pts = score_threshold(pattern.volume_dryup_pct, [
        (lambda x: x < 40.0, 25),
        (lambda x: x < 55.0, 20),
        (lambda x: x < 70.0, 14),
        (lambda x: x < 85.0, 8),
    ])
    recent_10 = base_df.tail(10)
    ultra_low_count = int((recent_10["Volume"] < recent_10["VolMA20"] * 0.55).sum()) if "VolMA20" in recent_10.columns else 1
    b2_pts = 20.0 if ultra_low_count >= 2 else 12.0 if ultra_low_count == 1 else 0.0

    dist_days = int(((base_df["DownDay"]) & (base_df["Volume"] >= base_df["VolMA20"] * 2)).sum()) if "VolMA20" in base_df.columns else 0
    b3_pts = 25.0 if dist_days == 0 else 15.0 if dist_days == 1 else 5.0 if dist_days == 2 else 0.0

    active = base_df[base_df["Volume"] > base_df["VolMA20"]] if "VolMA20" in base_df.columns else base_df
    up_cnt = int(active["UpDay"].sum()) if not active.empty else 1
    down_cnt = int(active["DownDay"].sum()) if not active.empty else 0
    up_down_ratio = up_cnt / down_cnt if down_cnt > 0 else (2.5 if up_cnt > 0 else 1.0)
    b4_pts = 20.0 if up_down_ratio >= 2.0 else 14.0 if up_down_ratio >= 1.5 else 8.0
    b5_pts = 10.0 if pattern.hvq_pole else 5.0

    b_lines = [
        ScoreLine("B1", "Volume Contraction Ratio", f"{pattern.volume_dryup_pct:.1f}%", b1_pts, 25, "<40=25 | <55=20 | <70=14 | <85=8", "Auto"),
        ScoreLine("B2", "Ultra-Low Volume Days", str(ultra_low_count), b2_pts, 20, ">=2=20 | 1=12", "Auto"),
        ScoreLine("B3", "No Heavy Selling Distribution Days", str(dist_days), b3_pts, 25, "0=25 | 1=15 | 2=5", "Auto"),
        ScoreLine("B4", "Accumulation Up/Down Ratio", f"{up_down_ratio:.1f}", b4_pts, 20, ">=2:1=20 | >=1.5=14 | ~1:1=8", "Auto"),
        ScoreLine("B5", "Prior Expansion Move Had HVQ", "Yes" if pattern.hvq_pole else "Moderate", b5_pts, 10, "Yes=10", "Auto"),
    ]

    # Part C: Macro Trend & Location
    sma50 = latest.get("SMA50", np.nan)
    sma150 = latest.get("SMA150", np.nan)
    sma200 = latest.get("SMA200", np.nan)

    is_stage2 = pd.notna(sma150) and pd.notna(sma200) and close > sma150 and close > sma200
    c1_pts = 25.0 if is_stage2 else 10.0

    mas = [sma50, sma150, sma200]
    above_cnt = sum(pd.notna(ma) and close > float(ma) for ma in mas)
    c2_pts = 20.0 if above_cnt == 3 else 12.0 if above_cnt == 2 else 5.0

    is_aligned = pd.notna(sma50) and pd.notna(sma150) and pd.notna(sma200) and sma50 > sma150 > sma200
    c3_pts = 20.0 if is_aligned else 12.0

    ema20_violations = int((base_df["Close"] < base_df["EMA20"]).sum()) if "EMA20" in base_df.columns else 0
    c4_pts = 20.0 if ema20_violations == 0 else 10.0 if ema20_violations == 1 else 0.0

    rs_label = "Outperforming benchmark"
    rs_pts = 15.0
    if benchmark_df is not None and not benchmark_df.empty and len(base_df) >= 2:
        try:
            b_start = base_df.index.min()
            b_end = base_df.index.max()
            bench_win = benchmark_df.loc[(benchmark_df.index >= b_start) & (benchmark_df.index <= b_end)]
            if len(bench_win) >= 2:
                s_ret = (float(base_df["Close"].iloc[-1]) / float(base_df["Close"].iloc[0]) - 1) * 100
                b_ret = (float(bench_win["Close"].iloc[-1]) / float(bench_win["Close"].iloc[0]) - 1) * 100
                spread = s_ret - b_ret
                if spread > 0:
                    rs_label = f"Outperforming (+{spread:.1f}%)"
                    rs_pts = 15.0
                elif spread >= -2:
                    rs_label = f"Matching ({spread:.1f}%)"
                    rs_pts = 8.0
                else:
                    rs_label = f"Underperforming ({spread:.1f}%)"
                    rs_pts = 0.0
        except Exception:
            pass

    c_lines = [
        ScoreLine("C1", "Stage Analysis - Stage 2 Base", "Stage 2 Advancing" if is_stage2 else "Stage 1 Late", c1_pts, 25, "Stage 2=25 | Stage 1 late=10", "Auto"),
        ScoreLine("C2", "Price Above 50/150/200 MAs", f"{above_cnt} of 3 MAs", c2_pts, 20, "All 3=20 | 2=12 | 1=5", "Auto"),
        ScoreLine("C3", "MA Alignment - 50 > 150 > 200", "Aligned & Trending" if is_aligned else "Mixed", c3_pts, 20, "Aligned=20 | Mixed=12", "Auto"),
        ScoreLine("C4", "EMA20 Violations During Base", f"{ema20_violations} closes below", c4_pts, 20, "0=20 | 1=10 | 2+=0", "Auto"),
        ScoreLine("C5", "Relative Strength vs Benchmark", rs_label, rs_pts, 15, "Outperform=15 | Matching=8", "Auto"),
    ]

    # Part D: Price Behaviour Inside Range
    adr_shrink = 25.0
    if len(base_df) >= 6:
        h_len = len(base_df) // 2
        first_half = base_df.iloc[:h_len]["ADRPct"].mean()
        second_half = base_df.iloc[h_len:]["ADRPct"].mean()
        if pd.notna(first_half) and first_half > 0 and pd.notna(second_half):
            adr_shrink = (first_half - second_half) / first_half * 100.0
    d1_pts = 20.0 if adr_shrink > 25.0 else 12.0 if adr_shrink >= 10.0 else 6.0

    last_5 = base_df.tail(5)
    body_pct_mean = float(last_5["BodyPct"].mean()) if not last_5.empty else 2.0
    d2_pts = 20.0 if body_pct_mean <= 1.8 else 10.0 if body_pct_mean <= 3.2 else 0.0

    d3_val = manual_overrides.get("d3", "Shakeout + strong recovery (most bullish)" if "touch" in pattern.surfing_status.lower() else "Clean range, no undercut")
    if "Shakeout" in d3_val:
        d3_pts = 20.0
    elif "Clean range" in d3_val:
        d3_pts = 15.0
    elif "Undercut" in d3_val:
        d3_pts = 5.0
    else:
        d3_pts = 0.0

    d4_val = manual_overrides.get("d4", "No gap present - neutral")
    if "Held" in d4_val:
        d4_pts = 20.0
    elif "neutral" in d4_val.lower() or "No gap" in d4_val:
        d4_pts = 10.0
    else:
        d4_pts = 0.0

    upper_closes = int((last_5["ClosePosition"] >= 0.50).sum()) if "ClosePosition" in last_5.columns else 3
    d5_pts = 20.0 if upper_closes >= 4 else 14.0 if upper_closes == 3 else 7.0

    d_lines = [
        ScoreLine("D1", "Daily Range ADR% Shrinking", f"{adr_shrink:.1f}% shrink", d1_pts, 20, ">25=20 | 10-25=12 | flat=6", "Auto"),
        ScoreLine("D2", "Candle Quality in Last 5 Bars", f"Body {body_pct_mean:.1f}%", d2_pts, 20, "Tight <=1.8=20 | Mixed=10", "Auto"),
        ScoreLine("D3", "Shakeout / Undercut Behaviour", d3_val, d3_pts, 20, "Shakeout=20 | Clean=15", "Auto"),
        ScoreLine("D4", "Gap Fill Behaviour", d4_val, d4_pts, 20, "Held=20 | Neutral=10", "Auto"),
        ScoreLine("D5", "Closes in Upper Half of Range", f"{upper_closes} of 5 bars", d5_pts, 20, "4-5=20 | 3=14 | 2=7", "Auto"),
    ]

    # Part E: Fundamental Quality & Sector
    # Default is Average for all stocks unless overridden
    e_unified = manual_overrides.get("e", "")
    
    if e_unified:
        if "Strong" in e_unified:
            e1_val = "Strong - high growth"
            e2_val = "Sector in Stage 2 advance (rising)"
            e3_val = "Positive catalyst expected / momentum"
            e1_pts, e2_pts, e3_pts = 40.0, 35.0, 25.0
        elif "Weak" in e_unified or "Avoid" in e_unified:
            e1_val = "Weak / avoid on fundamentals"
            e2_val = "Weak / lagging sector"
            e3_val = "Negative / event risk"
            e1_pts, e2_pts, e3_pts = 0.0, 0.0, 0.0
        elif "Unreviewed" in e_unified or "Zero" in e_unified:
            e1_val = "Not reviewed - no fundamental credit"
            e2_val = "Not reviewed - no sector credit"
            e3_val = "Not reviewed - no catalyst credit"
            e1_pts, e2_pts, e3_pts = 0.0, 0.0, 0.0
        else:  # Average / Default
            e1_val = "Average - acceptable quality"
            e2_val = "Sideways / mixed sector"
            e3_val = "Neutral / no clear catalyst"
            e1_pts, e2_pts, e3_pts = 25.0, 20.0, 15.0
    else:
        e1_val = manual_overrides.get("e1", "Average - acceptable quality")
        if "Strong" in e1_val:
            e1_pts = 40.0
        elif "Average" in e1_val:
            e1_pts = 25.0
        else:
            e1_pts = 0.0

        e2_val = manual_overrides.get("e2", "Sideways / mixed sector")
        if "Stage 2" in e2_val:
            e2_pts = 35.0
        elif "Sideways" in e2_val or "mixed" in e2_val.lower():
            e2_pts = 20.0
        else:
            e2_pts = 0.0

        e3_val = manual_overrides.get("e3", "Neutral / no clear catalyst")
        if "Positive" in e3_val:
            e3_pts = 25.0
        elif "Neutral" in e3_val:
            e3_pts = 15.0
        else:
            e3_pts = 0.0

    e_lines = [
        ScoreLine("E1", "Fundamental / Quality Composite", e1_val, e1_pts, 40, "Strong=40 | Average=25 | Weak=0", "Manual/Default"),
        ScoreLine("E2", "Sector Momentum", e2_val, e2_pts, 35, "Stage 2=35 | Sideways=20 | Weak=0", "Manual/Default"),
        ScoreLine("E3", "Catalyst Awareness", e3_val, e3_pts, 25, "Positive=25 | Neutral=15 | Weak=0", "Manual/Default"),
    ]

    sections = [
        SectionScore("A - Range Structure Quality", sum(l.points for l in a_lines), 90, 0.30, a_lines),
        SectionScore("B - Volume Signature Inside Range", sum(l.points for l in b_lines), 100, 0.25, b_lines),
        SectionScore("C - Macro Trend & Location", sum(l.points for l in c_lines), 100, 0.20, c_lines),
        SectionScore("D - Price Behaviour Inside Range", sum(l.points for l in d_lines), 100, 0.15, d_lines),
        SectionScore("E - Fundamental Quality & Sector", sum(l.points for l in e_lines), 100, 0.10, e_lines),
    ]

    metrics = {
        "tightness": tightness,
        "dist_52w": dist_52w,
        "ultra_low_count": ultra_low_count,
        "dist_days": dist_days,
        "up_down_ratio": up_down_ratio,
        "ema20_violations": ema20_violations,
        "adr_shrink": adr_shrink,
        "upper_closes": upper_closes,
        "base_shape": pattern.base_shape if pattern else "N/A",
        "ready_setup_type": pattern.ready_setup_type if pattern else "Standard",
    }

    return sections, metrics


_NSE_MASTER_LOCK = threading.Lock()
_NSE_MASTER_DATA: Optional[Dict[str, Any]] = None

_NAME_CACHE_LOCK = threading.Lock()
_NAME_CACHE_FILE = os.path.join(CACHE_DIR, "name_resolve_cache.json")
_NAME_RESOLVE_CACHE: Optional[Dict[str, Any]] = None

_PARSED_SHEET_CACHE: Dict[str, List[Dict[str, str]]] = {}

_CORP_SUFFIXES = {
    "limited", "ltd", "inc", "incorporated", "corp", "corporation",
    "plc", "co", "company", "pvt", "private", "llc", "llp", "sa",
    "ag", "nv", "se", "ab", "kk", "gmbh", "public",
}

_ARBITRARY_NOISE_WORDS = {
    "buy", "sell", "hold", "wait", "avoid", "watch", "watching",
    "notes", "note", "remarks", "remark", "comment", "comments",
    "status", "action", "rating", "rank", "type", "category",
    "large cap", "mid cap", "small cap", "micro cap", "flexi cap",
    "watchlist", "portfolio", "stocks", "stock", "ticker", "tickers",
    "symbol", "symbols", "company", "company name", "name", "scrip",
    "sector", "industry", "price", "cmp", "ltp", "close", "open",
    "high", "low", "volume", "vol", "date", "time", "total", "grand total",
    "average", "avg", "summary", "unnamed", "sr no", "s no", "sno",
    "sl no", "serial no", "na", "n a", "none", "null", "nil", "nan",
    "yes", "no", "true", "false", "ok", "done", "pending",
}

_TICKER_HEADERS = {
    "ticker", "tickers", "symbol", "symbols", "stock symbol", "stock code",
    "nse symbol", "nse code", "nse ticker", "bse code", "bse symbol",
    "scrip", "scrip code", "scrip symbol", "tradingsymbol", "trading symbol",
    "ticker symbol", "code", "nse", "bse",
}
_ISIN_HEADERS = {"isin", "isin number", "isin code"}
_NAME_HEADERS = {
    "company name", "company", "name of company", "stock name",
    "scrip name", "security name", "security", "name", "stock", "stocks",
    "issuer", "equity", "entity", "share name",
}
_META_HEADERS = {
    "industry", "sector", "current price", "cmp", "price", "ltp", "close",
    "open", "high", "low", "volume", "vol", "market cap", "mcap", "p/e",
    "pe", "roe", "roce", "change", "change %", "% chg", "52w high",
    "52w low", "sr no", "s.no", "s no", "sno", "sl no", "#", "date",
    "notes", "remarks", "series", "face value", "paid up value",
    "market lot", "date of listing", "isin number", "isin", "qty",
    "quantity", "avg price", "buy price", "target", "stop loss", "sl",
}


def _normalize_company_name(name: Any) -> str:
    """Normalize company name for matching by stripping punctuation and legal suffixes."""
    if name is None:
        return ""
    s = str(name).strip().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    tokens = [t for t in s.split() if t]
    while len(tokens) > 1 and tokens[-1] in _CORP_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def _normalize_header(val: Any) -> str:
    s = str(val or "").strip().lower()
    s = s.replace("_", " ").replace("-", " ")
    s = re.sub(r"\s+", " ", s)
    return s


def _load_nse_master() -> Dict[str, Any]:
    """Load and cache NSE's official equity master (Symbol, Company Name, ISIN)."""
    global _NSE_MASTER_DATA
    if _NSE_MASTER_DATA is not None:
        return _NSE_MASTER_DATA

    with _NSE_MASTER_LOCK:
        if _NSE_MASTER_DATA is not None:
            return _NSE_MASTER_DATA

        master_file = os.path.join(CACHE_DIR, "nse_equity_master.csv")
        csv_text = ""

        if os.path.exists(master_file):
            try:
                mtime = datetime.fromtimestamp(os.path.getmtime(master_file))
                if datetime.now() - mtime < timedelta(days=7):
                    with open(master_file, "r", encoding="utf-8") as f:
                        csv_text = f.read()
            except Exception:
                csv_text = ""

        if not csv_text:
            try:
                resp = requests.get(
                    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=8,
                )
                if resp.status_code == 200 and "SYMBOL" in resp.text[:300]:
                    csv_text = resp.text
                    try:
                        with open(master_file, "w", encoding="utf-8") as f:
                            f.write(csv_text)
                    except Exception:
                        pass
            except Exception:
                pass

        # Fallback to stale disk cache if offline
        if not csv_text and os.path.exists(master_file):
            try:
                with open(master_file, "r", encoding="utf-8") as f:
                    csv_text = f.read()
            except Exception:
                csv_text = ""

        symbols: set[str] = set()
        symbol_to_name: Dict[str, str] = {}
        isin_to_symbol: Dict[str, str] = {}
        exact_name_to_symbol: Dict[str, Tuple[str, str]] = {}
        norm_entries: List[Tuple[str, set[str], str, str]] = []

        if csv_text:
            try:
                df = pd.read_csv(io.StringIO(csv_text))
                df.columns = [str(c).strip() for c in df.columns]
                for _, row in df.iterrows():
                    sym = str(row.get("SYMBOL", "")).strip().upper()
                    comp = str(row.get("NAME OF COMPANY", "")).strip()
                    isin = str(row.get("ISIN NUMBER", "")).strip().upper()
                    if not sym or sym == "NAN":
                        continue
                    symbols.add(sym)
                    if comp and comp.upper() != "NAN":
                        symbol_to_name[sym] = comp
                        norm = _normalize_company_name(comp)
                        if norm and norm not in exact_name_to_symbol:
                            exact_name_to_symbol[norm] = (sym, comp)
                        if norm:
                            toks = set(norm.split())
                            norm_entries.append((norm, toks, sym, comp))
                    if isin and isin != "NAN":
                        isin_to_symbol[isin] = sym
            except Exception:
                pass

        _NSE_MASTER_DATA = {
            "symbols": symbols,
            "symbol_to_name": symbol_to_name,
            "isin_to_symbol": isin_to_symbol,
            "exact_name_to_symbol": exact_name_to_symbol,
            "norm_entries": norm_entries,
        }
        return _NSE_MASTER_DATA


def _load_name_resolve_cache() -> Dict[str, Any]:
    global _NAME_RESOLVE_CACHE
    if _NAME_RESOLVE_CACHE is not None:
        return _NAME_RESOLVE_CACHE
    with _NAME_CACHE_LOCK:
        if _NAME_RESOLVE_CACHE is not None:
            return _NAME_RESOLVE_CACHE
        data: Dict[str, Any] = {}
        if os.path.exists(_NAME_CACHE_FILE):
            try:
                with open(_NAME_CACHE_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data = loaded
            except Exception:
                data = {}
        _NAME_RESOLVE_CACHE = data
        return _NAME_RESOLVE_CACHE


def _save_name_resolve_cache() -> None:
    if _NAME_RESOLVE_CACHE is None:
        return
    with _NAME_CACHE_LOCK:
        try:
            with open(_NAME_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(_NAME_RESOLVE_CACHE, f, indent=2)
        except Exception:
            pass


def _lookup_nse_local(query: str) -> Optional[Tuple[str, str]]:
    """Fast 0ms lookup against NSE equity master by symbol, ISIN, or company name."""
    q_raw = str(query or "").strip()
    if not q_raw:
        return None
    master = _load_nse_master()
    if not master["symbols"]:
        return None

    q_upper = clean_ticker(q_raw)
    if q_upper.endswith(".NS"):
        q_upper = q_upper[:-3]

    if q_upper in master["symbols"]:
        return (q_upper, master["symbol_to_name"].get(q_upper, q_upper))

    if q_upper in master["isin_to_symbol"]:
        sym = master["isin_to_symbol"][q_upper]
        return (sym, master["symbol_to_name"].get(sym, sym))

    norm_q = _normalize_company_name(q_raw)
    if not norm_q or norm_q in _ARBITRARY_NOISE_WORDS:
        return None

    if norm_q in master["exact_name_to_symbol"]:
        return master["exact_name_to_symbol"][norm_q]

    # Fuzzy / prefix match for slight variations (e.g. "Tata Consultancy Service" -> "Tata Consultancy Services")
    if len(norm_q) < 5:
        return None

    q_tokens = set(norm_q.split())
    best_score = 0.0
    second_score = 0.0
    best_match: Optional[Tuple[str, str]] = None

    for norm_name, name_tokens, sym, comp in master["norm_entries"]:
        score = 0.0
        if len(q_tokens) >= 2 and norm_name.startswith(norm_q + " "):
            score = 0.93
        elif len(norm_q) >= 8 and norm_name.startswith(norm_q):
            score = 0.91
        else:
            # Quick length filter before SequenceMatcher
            if abs(len(norm_name) - len(norm_q)) <= max(6, int(len(norm_q) * 0.35)):
                ratio = SequenceMatcher(None, norm_q, norm_name).ratio()
                if ratio >= 0.88:
                    score = ratio
        if score > best_score:
            second_score = best_score
            best_score = score
            best_match = (sym, comp)
        elif score > second_score:
            second_score = score

    if best_match and best_score >= 0.90:
        # Require either very high fuzzy match or clear margin over 2nd best
        if best_score >= 0.94 or (best_score - second_score) >= 0.03 or len(q_tokens) >= 2:
            return best_match

    return None


def _looks_like_ticker(text: str) -> bool:
    """True when text looks like a stock symbol (no spaces, reasonable length, symbol chars)."""
    s = str(text or "").strip()
    if not s or " " in s or "\t" in s or len(s) > 20:
        return False
    return bool(re.match(r"^[A-Za-z0-9^._&-]+$", s))


def _is_non_stock_cell(val: str) -> bool:
    """Filter out numbers, dates, currencies, percentages, and obvious spreadsheet noise."""
    s = str(val or "").strip()
    if not s or len(s) < 2 or len(s) > 85:
        return True
    s_lower = s.lower()
    if s_lower in {"nan", "none", "null", "nil", "n/a", "na", "-", "--", "---", "unnamed"}:
        return True
    if s_lower.startswith("unnamed:"):
        return True
    if len(s.split()) > 9:
        return True
    if any(ch in s for ch in ("?", "!", ";", "\n")):
        return True

    # Pure numbers, formatted numbers, percentages, currency values
    stripped_num = re.sub(r"[₹$€£,%+\-\s,()]", "", s)
    if not stripped_num or re.match(r"^\d+(\.\d+)?$", stripped_num):
        return True

    # Common date strings (2026-12-08, 08/12/2026, 08-Dec-2026)
    if re.match(r"^\d{1,4}[-/]\d{1,2}[-/]\d{1,4}(\s+\d{1,2}:\d{2}.*)?$", s):
        return True
    if re.match(r"^\d{1,2}[-/\s][A-Za-z]{3,9}[-/\s]\d{2,4}$", s):
        return True

    norm = _normalize_company_name(s)
    if not norm or norm in _ARBITRARY_NOISE_WORDS:
        return True
    return False


def _classify_yf_symbol(sym: str) -> str:
    if sym.endswith(".NS"):
        return "NSE"
    if sym.endswith(".BO"):
        return "BSE"
    if "." not in sym and "=" not in sym:
        return "US"
    return "Direct"


def _search_yf_quotes(query: str) -> List[Dict[str, Any]]:
    """Query Yahoo Finance Search API with corporate-suffix-stripped fallback."""
    queries_to_try = [query.strip()]
    norm_stripped = _normalize_company_name(query)
    if norm_stripped and norm_stripped != query.strip().lower():
        queries_to_try.append(norm_stripped)

    for q in queries_to_try:
        try:
            search_obj = yf.Search(q, max_results=8)
            quotes = [
                qt for qt in (search_obj.quotes or [])
                if qt.get("symbol") and qt.get("quoteType") in ("EQUITY", "ETF")
            ]
            if quotes:
                return quotes
        except Exception:
            continue
    return []


def resolve_company_to_candidates(
    query: str,
    market_mode: str = "Auto (NSE / BSE / US)",
    strict_name_match: bool = False,
) -> Tuple[List[Tuple[str, str]], str, str]:
    """
    Resolve a company name, ISIN, or ticker string into candidate (YahooSymbol, Exchange) pairs.
    Returns (candidates_list, base_ticker, company_name).
    """
    q_raw = str(query or "").strip()
    if not q_raw:
        return [], "", ""

    # 1. Fast local NSE equity master match (when market_mode allows Indian equities)
    if market_mode != "US only":
        local_hit = _lookup_nse_local(q_raw)
        if local_hit:
            sym, comp_name = local_hit
            if market_mode == "NSE only":
                return [(f"{sym}.NS", "NSE")], sym, comp_name
            if market_mode == "BSE only":
                return [(f"{sym}.BO", "BSE")], sym, comp_name
            return [(f"{sym}.NS", "NSE"), (f"{sym}.BO", "BSE")], sym, comp_name

    # 2. Check persistent Yahoo Finance search cache
    norm_q = _normalize_company_name(q_raw)
    if strict_name_match and (not norm_q or norm_q in _ARBITRARY_NOISE_WORDS):
        return [], "", ""

    cache = _load_name_resolve_cache()
    cache_key = f"{market_mode}||{'strict' if strict_name_match else 'std'}||{q_raw.lower()}"
    if cache_key in cache:
        cached = cache[cache_key]
        cands = [(str(s), str(e)) for s, e in cached.get("candidates", [])]
        return cands, str(cached.get("base_ticker", "")), str(cached.get("company_name", ""))

    # 3. Query Yahoo Finance Search
    quotes = _search_yf_quotes(q_raw)
    if not quotes:
        return [], "", ""

    q_clean_upper = clean_ticker(q_raw)
    scored: List[Tuple[float, int, str, str, str]] = []
    exch_priority = {"NSE": 0, "US": 1, "BSE": 2, "Direct": 3}

    for idx, qt in enumerate(quotes):
        sym = str(qt.get("symbol", "")).strip()
        if not sym or "=" in sym:
            continue
        # Deprioritize preferred/notes shares (e.g. ORCL-PD, F-PB)
        is_pref_or_note = bool(re.search(r"-P[A-Z]?$", sym))
        exch_cat = _classify_yf_symbol(sym)

        if market_mode == "NSE only" and exch_cat != "NSE":
            continue
        if market_mode == "BSE only" and exch_cat != "BSE":
            continue
        if market_mode == "US only" and exch_cat != "US":
            continue

        base_sym = sym.rsplit(".", 1)[0].upper()
        q_name_raw = str(qt.get("longname") or qt.get("shortname") or "").strip()
        norm_qname = _normalize_company_name(q_name_raw)

        sim = 0.0
        if base_sym == q_clean_upper or sym.upper() == q_clean_upper:
            sim = 1.0
        elif norm_q and norm_qname:
            if norm_q == norm_qname:
                sim = 1.0
            elif norm_qname.startswith(norm_q + " ") and len(norm_q) >= 4:
                sim = 0.85 + 0.1 * (len(norm_q) / max(1, len(norm_qname)))
            else:
                sim = SequenceMatcher(None, norm_q, norm_qname).ratio()

        if strict_name_match:
            # In arbitrary-cell mode, avoid false positives on generic English words
            if sim < 0.62 and base_sym != q_clean_upper:
                continue

        # Combine name match quality with exchange priority
        # Bucket similarity into ~0.15 bands so close ties prefer NSE > US > BSE
        sim_band = round(sim * 6.0) / 6.0
        rank_tuple = (
            1 if is_pref_or_note else 0,
            -sim_band,
            exch_priority.get(exch_cat, 4),
            -sim,
            idx,
        )
        scored.append((rank_tuple[1], rank_tuple[2], sym, exch_cat, q_name_raw, rank_tuple))

    if not scored:
        return [], "", ""

    scored.sort(key=lambda x: x[5])

    candidates: List[Tuple[str, str]] = []
    seen_syms: set[str] = set()
    for item in scored:
        sym, exch_cat = item[2], item[3]
        if exch_cat == "Direct" and any(x[3] in ("NSE", "US", "BSE") for x in scored):
            continue
        if sym not in seen_syms:
            seen_syms.add(sym)
            candidates.append((sym, exch_cat))

    if not candidates:
        return [], "", ""

    top_sym = candidates[0][0]
    base_ticker = top_sym.rsplit(".", 1)[0].upper()
    top_name = scored[0][4] or base_ticker

    cache[cache_key] = {
        "candidates": candidates[:5],
        "base_ticker": base_ticker,
        "company_name": top_name,
    }
    _save_name_resolve_cache()

    return candidates[:5], base_ticker, top_name


def _read_sheet_grids(raw_bytes: bytes, filename: str) -> List[Tuple[str, List[List[str]]]]:
    """Read CSV or Excel (all non-empty sheets) into raw 2D string grids without assuming header row."""
    fname_lower = (filename or "").lower()
    grids: List[Tuple[str, List[List[str]]]] = []

    if fname_lower.endswith((".xlsx", ".xls")):
        sheets_dict = pd.read_excel(io.BytesIO(raw_bytes), sheet_name=None, header=None, dtype=str)
        for sheet_name, df in sheets_dict.items():
            if df is None or df.empty:
                continue
            grid: List[List[str]] = []
            for row in df.itertuples(index=False, name=None):
                str_row = [str(v).strip() if (v is not None and not pd.isna(v) and str(v).strip().lower() != "nan") else "" for v in row]
                if any(str_row):
                    grid.append(str_row)
            if grid:
                grids.append((str(sheet_name), grid))
        return grids

    # CSV / TSV / TXT: use csv.reader so ragged rows with arbitrary column placements never fail
    text = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except Exception:
            continue
    if not text:
        text = raw_bytes.decode("latin-1", errors="replace")

    sample = text[:4096]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except Exception:
        pass

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    grid = []
    for row in reader:
        str_row = [str(v).strip() for v in row]
        if any(str_row):
            grid.append(str_row)
    if grid:
        grids.append(("csv", grid))
    return grids


def _extract_records_from_grid(
    grid: List[List[str]],
    market_mode: str = "Auto (NSE / BSE / US)",
) -> List[Dict[str, str]]:
    """
    Extract stock items from a 2D sheet grid.
    1. Detects header row anywhere in the top rows and reads ticker/company columns regardless of column index.
    2. Falls back to scanning ALL columns & ALL cells when no recognized header columns exist.
    """
    if not grid:
        return []

    max_cols = max(len(r) for r in grid)
    norm_grid = [r + [""] * (max_cols - len(r)) for r in grid]

    # Step 1: Locate header row in the top 25 non-empty rows
    header_row_idx: Optional[int] = None
    ticker_cols: List[int] = []
    isin_cols: List[int] = []
    name_cols: List[int] = []
    meta_col_map: Dict[str, int] = {}
    excluded_meta_cols: set[int] = set()

    for r_idx in range(min(25, len(norm_grid))):
        row = norm_grid[r_idx]
        t_cols: List[int] = []
        i_cols: List[int] = []
        n_cols: List[int] = []
        m_cols: set[int] = set()
        m_map: Dict[str, int] = {}

        for c_idx, cell in enumerate(row):
            h = _normalize_header(cell)
            if not h:
                continue
            if h in _TICKER_HEADERS:
                t_cols.append(c_idx)
            elif h in _ISIN_HEADERS:
                i_cols.append(c_idx)
            elif h in _NAME_HEADERS:
                n_cols.append(c_idx)
            elif h in _META_HEADERS:
                m_cols.add(c_idx)
                if h in ("industry", "sector") and "industry" not in m_map:
                    m_map["industry"] = c_idx
                elif h in ("current price", "cmp", "price", "ltp", "close") and "price" not in m_map:
                    m_map["price"] = c_idx
                elif h in ("volume", "vol") and "volume" not in m_map:
                    m_map["volume"] = c_idx

        total_hits = len(t_cols) + len(i_cols) + len(n_cols) + len(m_cols)
        if (t_cols or n_cols) and (total_hits >= 2 or len([c for c in row if c]) <= 2 or r_idx == 0):
            header_row_idx = r_idx
            ticker_cols = t_cols
            isin_cols = i_cols
            name_cols = n_cols
            meta_col_map = m_map
            excluded_meta_cols = m_cols
            break
        elif not t_cols and not n_cols and len(m_cols) >= 2 and header_row_idx is None:
            # Header row exists with metadata headers (Price, Sector, S.No) even if stock column has an unknown header
            header_row_idx = r_idx
            excluded_meta_cols = m_cols
            meta_col_map = m_map

    records: List[Dict[str, str]] = []

    # Step 2: Structured table extraction (ticker and/or company name in ANY column)
    if header_row_idx is not None and (ticker_cols or isin_cols or name_cols):
        primary_tick_cols = ticker_cols if ticker_cols else isin_cols
        ind_col = meta_col_map.get("industry")
        price_col = meta_col_map.get("price")
        vol_col = meta_col_map.get("volume")

        for row in norm_grid[header_row_idx + 1:]:
            raw_tick_val = ""
            for tc in primary_tick_cols:
                if row[tc]:
                    raw_tick_val = row[tc]
                    break
            raw_name_val = ""
            for nc in name_cols:
                if row[nc]:
                    raw_name_val = row[nc]
                    break

            if not raw_tick_val and not raw_name_val:
                continue

            industry_val = row[ind_col] if ind_col is not None else ""
            price_val = row[price_col] if price_col is not None else ""
            vol_val = row[vol_col] if vol_col is not None else ""

            if raw_tick_val:
                if _looks_like_ticker(raw_tick_val):
                    # Check if it's an ISIN (12-char alphanumeric starting with 2 letters)
                    tick_clean = clean_ticker(raw_tick_val)
                    local_hit = _lookup_nse_local(tick_clean) if re.match(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$", tick_clean) else None
                    if local_hit:
                        tick_out, comp_out = local_hit[0], raw_name_val or local_hit[1]
                    else:
                        tick_out, comp_out = tick_clean, raw_name_val
                    records.append({
                        "ticker": tick_out,
                        "company_name": comp_out,
                        "raw_query": raw_tick_val,
                        "industry": industry_val,
                        "current_price": price_val,
                        "volume": vol_val,
                    })
                else:
                    # Ticker column actually contains a company name with spaces
                    local_hit = _lookup_nse_local(raw_tick_val)
                    tick_out = local_hit[0] if local_hit else ""
                    comp_out = raw_name_val or (local_hit[1] if local_hit else raw_tick_val)
                    records.append({
                        "ticker": tick_out or raw_tick_val,
                        "company_name": comp_out,
                        "raw_query": raw_tick_val,
                        "industry": industry_val,
                        "current_price": price_val,
                        "volume": vol_val,
                    })
            else:
                # No Ticker column (or blank ticker cell): resolve from Company Name column!
                local_hit = _lookup_nse_local(raw_name_val)
                if local_hit:
                    tick_out, comp_out = local_hit[0], raw_name_val or local_hit[1]
                else:
                    tick_out, comp_out = "", raw_name_val
                records.append({
                    "ticker": tick_out or raw_name_val,
                    "company_name": comp_out,
                    "raw_query": raw_name_val,
                    "industry": industry_val,
                    "current_price": price_val,
                    "volume": vol_val,
                })
        return records

    # Step 3: Arbitrary Cell / Any-Column Scanner (no recognized Ticker/Name columns)
    start_row = (header_row_idx + 1) if header_row_idx is not None else 0
    raw_candidates: List[str] = []
    seen_raw_lower: set[str] = set()

    for row in norm_grid[start_row:]:
        for c_idx, cell in enumerate(row):
            if c_idx in excluded_meta_cols:
                continue
            if _is_non_stock_cell(cell):
                continue
            key = cell.strip().lower()
            if key not in seen_raw_lower:
                seen_raw_lower.add(key)
                raw_candidates.append(cell.strip())

    if not raw_candidates:
        return []

    # Fast local NSE pass first; collect remaining strings for parallel yf.Search validation
    resolved_map: Dict[str, Optional[Tuple[str, str]]] = {}
    pending_remote: List[str] = []

    for cand in raw_candidates:
        local_hit = _lookup_nse_local(cand)
        if local_hit:
            resolved_map[cand] = local_hit
        else:
            pending_remote.append(cand)

    if pending_remote:
        def _validate_cell(text: str) -> Tuple[str, Optional[Tuple[str, str]]]:
            cands, base_t, comp_n = resolve_company_to_candidates(
                text, market_mode=market_mode, strict_name_match=True
            )
            if cands and base_t:
                return text, (base_t, comp_n or text)
            # If it looks like a raw ticker (e.g. uppercase 2-10 chars without spaces), keep if Yahoo has data
            if _looks_like_ticker(text) and text.isupper() and 2 <= len(text) <= 12:
                return text, (clean_ticker(text), text)
            return text, None

        with ThreadPoolExecutor(max_workers=8) as ex:
            for orig, res in ex.map(_validate_cell, pending_remote):
                resolved_map[orig] = res

    for cand in raw_candidates:
        hit = resolved_map.get(cand)
        if hit:
            tick_out, comp_out = hit
            records.append({
                "ticker": tick_out,
                "company_name": comp_out,
                "raw_query": cand,
                "industry": "",
                "current_price": "",
                "volume": "",
            })

    return records


def parse_uploaded_sheet(
    file_bytes_or_buffer: Any,
    filename: str,
    market_mode: str = "Auto (NSE / BSE / US)",
) -> List[Dict[str, str]]:
    """
    Parse any CSV or Excel sheet into stock items:
    - Detects Ticker/Symbol/Company Name columns regardless of column position.
    - Handles Excel sheets with title rows, blank rows, multiple tabs, or no headers.
    - Detects tickers and company names placed in ANY column or ANY cell.
    """
    if isinstance(file_bytes_or_buffer, (bytes, bytearray)):
        raw_bytes = bytes(file_bytes_or_buffer)
    elif hasattr(file_bytes_or_buffer, "getvalue"):
        raw_bytes = file_bytes_or_buffer.getvalue()
    else:
        raw_bytes = file_bytes_or_buffer.read()
        try:
            file_bytes_or_buffer.seek(0)
        except Exception:
            pass

    if isinstance(raw_bytes, str):
        raw_bytes = raw_bytes.encode("utf-8")

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    cache_key = f"{filename}::{market_mode}::{file_hash}"
    if cache_key in _PARSED_SHEET_CACHE:
        return [dict(r) for r in _PARSED_SHEET_CACHE[cache_key]]

    grids = _read_sheet_grids(raw_bytes, filename)
    all_records: List[Dict[str, str]] = []
    seen_keys: set[str] = set()

    for _, grid in grids:
        sheet_recs = _extract_records_from_grid(grid, market_mode=market_mode)
        for rec in sheet_recs:
            dedup_key = (rec.get("ticker") or rec.get("raw_query") or rec.get("company_name") or "").strip().upper()
            if not dedup_key or dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            all_records.append(rec)

    _PARSED_SHEET_CACHE[cache_key] = [dict(r) for r in all_records]
    return all_records


def _resolve_item_candidates(
    item: Dict[str, str],
    market_mode: str = "Auto (NSE / BSE / US)",
) -> Tuple[List[Tuple[str, str]], str, str, bool]:
    """
    Determine candidate (YahooSymbol, Exchange) pairs for an input item.
    Returns (symbol_candidates, display_ticker, display_company, used_direct_ticker).
    """
    raw_ticker_field = str(item.get("ticker", "") or "").strip()
    raw_name_field = str(item.get("company_name", "") or "").strip()
    raw_query_field = str(item.get("raw_query", "") or "").strip()

    # Check if item already has a clean direct ticker symbol
    if raw_ticker_field and _looks_like_ticker(raw_ticker_field):
        cleaned = clean_ticker(raw_ticker_field)
        # If it's an ISIN code, resolve to symbol first
        if re.match(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$", cleaned):
            cands, base_t, comp_n = resolve_company_to_candidates(cleaned, market_mode)
            if cands:
                return cands, base_t or cleaned, raw_name_field or comp_n, False
        # Mixed-case single-word names (e.g. "Apple", "Infosys") that are not NSE tickers -> resolve by company name first
        master = _load_nse_master()
        is_mixed_case_name = (
            not raw_ticker_field.isupper()
            and not raw_ticker_field.islower()
            and "." not in raw_ticker_field
            and cleaned not in master["symbols"]
        )
        if is_mixed_case_name:
            cands, base_t, comp_n = resolve_company_to_candidates(raw_ticker_field, market_mode)
            if cands:
                return cands, base_t or cleaned, raw_name_field or comp_n, False
        cands = get_candidate_symbols(cleaned, market_mode)
        return cands, cleaned, raw_name_field, True

    # Otherwise resolve via company name / arbitrary query
    query = raw_query_field or raw_ticker_field or raw_name_field
    if not query:
        return [], "", "", False

    cands, base_t, comp_n = resolve_company_to_candidates(query, market_mode)
    return cands, base_t or clean_ticker(query) or query, raw_name_field or comp_n or query, False


def analyze_single_stock(item: Dict[str, str], market_mode: str = "Auto (NSE / BSE / US)") -> Optional[StockCandidate]:
    symbol_candidates, display_ticker, display_company, used_direct = _resolve_item_candidates(item, market_mode)
    if not symbol_candidates and not display_ticker:
        return None

    df = pd.DataFrame()
    resolved_sym = ""
    exchange = ""

    for sym, exch in symbol_candidates:
        fetched = fetch_symbol_data(sym)
        if not fetched.empty:
            df = fetched
            resolved_sym = sym
            exchange = exch
            break

    # If a single-word company name (e.g. "Apple", "Infosys", "Wipro") was passed as ticker
    # and direct symbol lookup yielded nothing, retry via company-name resolution!
    if df.empty and used_direct:
        fallback_query = str(item.get("raw_query") or item.get("ticker") or item.get("company_name") or "").strip()
        if fallback_query:
            fb_cands, fb_base, fb_name = resolve_company_to_candidates(fallback_query, market_mode)
            for sym, exch in fb_cands:
                fetched = fetch_symbol_data(sym)
                if not fetched.empty:
                    df = fetched
                    resolved_sym = sym
                    exchange = exch
                    display_ticker = fb_base or display_ticker
                    display_company = display_company or fb_name or fallback_query
                    break

    if df.empty:
        return StockCandidate(
            input_ticker=display_ticker,
            resolved_symbol="",
            exchange="N/A",
            company_name=display_company,
            industry=item.get("industry", ""),
            errors=[f"No OHLCV data found for {display_company or display_ticker}"],
        )

    # Ensure input_ticker is the clean base ticker (e.g. TCS, not "TATACONSULTANCYSERVICE")
    if not _looks_like_ticker(display_ticker) or len(display_ticker) > 15:
        display_ticker = resolved_sym.rsplit(".", 1)[0].upper()

    bench_symbol = "^NSEI" if exchange in ["NSE", "BSE"] else "SPY"
    bench_df = fetch_symbol_data(bench_symbol)

    latest_bar = df.iloc[-1]
    cmp = float(latest_bar["Close"])
    prev_close = float(df.iloc[-2]["Close"]) if len(df) >= 2 else cmp
    change_pct = (cmp - prev_close) / prev_close * 100.0

    pattern = detect_prebreakout_pattern(df)
    weekly_df = weekly_from_daily(df)
    sections, metrics = calculate_sgv_sections(df, pattern, bench_df)

    return StockCandidate(
        input_ticker=display_ticker,
        resolved_symbol=resolved_sym,
        exchange=exchange,
        company_name=display_company or resolved_sym,
        industry=item.get("industry", ""),
        current_price=round(cmp, 2),
        change_pct=round(change_pct, 2),
        df=df,
        weekly_df=weekly_df,
        benchmark_df=bench_df,
        pattern=pattern,
        sections=sections,
        metrics=metrics,
    )


def scan_stock_batch(
    stock_items: List[Dict[str, str]],
    market_mode: str = "Auto (NSE / BSE / US)",
    max_workers: int = 8,
    progress_callback: Optional[Callable[[int, int], None]] = None,
) -> List[StockCandidate]:
    results: List[StockCandidate] = []
    total = len(stock_items)

    # 1. Pre-fetch benchmarks once to avoid thread contention
    try:
        fetch_symbol_data("^NSEI")
        fetch_symbol_data("SPY")
    except Exception:
        pass

    # 2. Pre-resolve any company-name-only items & vectorized bulk pre-download for primary symbols
    prepared_items: List[Dict[str, str]] = []
    primary_symbols: List[str] = []

    def _prepare_item(it: Dict[str, str]) -> Tuple[Dict[str, str], Optional[str]]:
        cands, disp_t, disp_c, _ = _resolve_item_candidates(it, market_mode)
        new_it = dict(it)
        if cands:
            base_t = cands[0][0].rsplit(".", 1)[0].upper()
            if not _looks_like_ticker(new_it.get("ticker", "")):
                new_it["ticker"] = base_t
            if not new_it.get("company_name") and disp_c:
                new_it["company_name"] = disp_c
            return new_it, cands[0][0]
        return new_it, None

    with ThreadPoolExecutor(max_workers=max_workers) as prep_ex:
        for new_it, prim_sym in prep_ex.map(_prepare_item, stock_items):
            prepared_items.append(new_it)
            if prim_sym:
                primary_symbols.append(prim_sym)

    if primary_symbols:
        try:
            prefetch_bulk_symbols(primary_symbols)
        except Exception:
            pass

    # 3. Analyze across parallel workers
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {executor.submit(analyze_single_stock, item, market_mode): item for item in prepared_items}
        completed = 0
        for future in as_completed(future_map):
            completed += 1
            if progress_callback:
                progress_callback(completed, total)
            try:
                candidate = future.result()
                if candidate is not None:
                    results.append(candidate)
            except Exception as exc:
                item = future_map[future]
                raw_ticker = clean_ticker(item.get("ticker", ""))
                results.append(StockCandidate(
                    input_ticker=raw_ticker,
                    resolved_symbol="",
                    exchange="N/A",
                    company_name=item.get("company_name", ""),
                    industry=item.get("industry", ""),
                    errors=[f"Scan failed: {exc}"],
                ))

    results.sort(key=lambda x: x.final_score, reverse=True)
    return results
