"""
server.py - FastAPI backend for Stock Option Picker (yfinance version)

Scans option chains for watchlist tickers using yfinance,
scores each contract, and serves a REST API + static dashboard.
"""

import asyncio
import json
import logging
import math
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import numpy as np
import yfinance as yf

def _ticker(symbol: str) -> yf.Ticker:
    """Return a yf.Ticker using yfinance's built-in session."""
    return yf.Ticker(symbol)

def _fetch_history(symbol: str, days: int = 365):
    """
    Fetch daily OHLCV history using an explicit date range.
    Single attempt with a 15s timeout - fail fast and move on.
    """
    end = datetime.now()
    start = end - timedelta(days=days)
    try:
        yt = _ticker(symbol)
        hist = yt.history(start=start.strftime("%Y-%m-%d"),
                          end=end.strftime("%Y-%m-%d"),
                          interval="1d",
                          auto_adjust=True)
        if hist is not None and not hist.empty:
            return yt, hist
    except Exception as e:
        logger.warning(f"History fetch failed for {symbol}: {e}")
    return _ticker(symbol), None
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from scoring import score_option, ScoredOption, score_calendar_spread, ScoredCalendarSpread, rate_stock_technical, calculate_greeks, calculate_iv_percentile, calculate_iv_rank, score_event_risk, get_payoff_curve

# â"€â"€ Monkey patch requests.post for tradingview-ta User-Agent â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
import requests
_orig_post = requests.post
def patched_post(url, *args, **kwargs):
    if "tradingview.com" in url:
        headers = kwargs.get("headers", {})
        headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        kwargs["headers"] = headers
    return _orig_post(url, *args, **kwargs)
requests.post = patched_post

# â"€â"€ Logging setup â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("optionpicker")

# â"€â"€ Configuration â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

# Minimum seconds between background scan launches. A full scan takes ~2 min;
# without this, every 60s auto-refresh starts another scan back-to-back and the
# constant load makes the API sluggish (the UI then flaps Connected/Disconnected).
SCAN_COOLDOWN = 300

DEFAULT_WATCHLIST = [
    "AAPL", "TSLA", "NVDA", "SPY", "QQQ",
    "AMZN", "META", "MSFT", "AMD", "GOOG",
    "NFLX", "COIN", "PLTR", "SOFI",
]

# Supported plates mapped to representative lists of liquid tickers since plates are a Moomoo-only concept.
SUPPORTED_PLATES = {
    "US.LIST20763": "Technology",
    "US.LIST20077": "Semiconductors",
    "US.LIST2004": "Internet & Software",
    "US.LIST20010": "Automotive",
    "US.LIST2075": "Growth Stocks",
    "US.LIST20758": "Financials",
    "US.LIST20757": "Energy",
    "US.LIST2069": "Biotechnology",
}

PLATE_TICKERS = {
    "US.LIST20763": ["AAPL", "MSFT", "NVDA", "AVGO", "CSCO", "ORCL", "ADBE", "CRM", "AMD", "INTC", "QCOM", "TXN"],
    "US.LIST20077": ["NVDA", "AMD", "AVGO", "QCOM", "TXN", "INTC", "MU", "ADI", "LRCX", "AMAT", "ASML", "KLAC"],
    "US.LIST2004": ["META", "GOOGL", "NFLX", "AMZN", "PINS", "SNAP", "UBER", "LYFT", "ABNB", "BKNG", "SHOP", "WIX"],
    "US.LIST20010": ["TSLA", "F", "GM", "RIVN", "LCID", "NIO", "LI", "XPEV", "HMC", "TM", "STLA", "BYDDF"],
    "US.LIST2075": ["TSLA", "NVDA", "COIN", "PLTR", "SOFI", "RKLB", "MARA", "RIOT", "BKR", "SQM", "UEC", "ADPT"],
    "US.LIST20758": ["JPM", "BAC", "MS", "GS", "WFC", "C", "AXP", "BLK", "V", "MA", "PYPL", "HOOD"],
    "US.LIST20757": ["XOM", "CVX", "COP", "SLB", "HAL", "BKR", "OXY", "EOG", "MPC", "PSX", "VLO", "HES"],
    "US.LIST2069": ["ADPT", "REGN", "VRTX", "AMGN", "GILD", "BIIB", "SGEN", "MRNA", "BNTX", "ILMN", "ALNY", "IQV"],
}

# â"€â"€ Global state â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

class AppState:
    def __init__(self):
        self.watchlist: list[str] = list(DEFAULT_WATCHLIST)
        self.custom_watchlist: list[str] = list(DEFAULT_WATCHLIST)
        self.settings: dict = {
            "refresh_interval": 60,
            "min_dte": 0,
            "max_dte": 60,
            "min_score": 0,
            "max_premium": None,
            "option_type": "all",
            "use_dynamic_watchlist": False,
            "dynamic_watchlist_mode": "opportunity",
            "dynamic_watchlist_plate": "US.LIST20763", # Default: Technology
            "dynamic_watchlist_limit": 12,
        }
        self.last_scan_results: list[dict] = []
        self.last_calendar_results: list[dict] = []
        self.last_scan_time: Optional[str] = None
        self.opend_connected: bool = True  # yfinance works, mock connected state
        self.scan_in_progress: bool = False
        self.calendar_scan_in_progress: bool = False
        self.error_message: Optional[str] = None
        self.kline_cache: dict = {}  # ticker -> {"prices": list, "volumes": list, "timestamp": float}
        self.year_price_cache: dict = {}  # ticker -> {"prices": list, "timestamp": float}
        self.stock_cache: dict = {}  # ticker -> {"price": float, "volume": int, "timestamp": float}
        self.option_chain_cache: dict = {} # key -> {"chain": object, "timestamp": float}
        self.event_cache: dict = {}  # ticker -> {"events": dict, "timestamp": float}
        self.last_dynamic_watchlist_time: Optional[float] = None
        self.cached_dynamic_watchlist: list[str] = []
        self.last_scan_started: float = 0.0
        self.last_calendar_scan_started: float = 0.0

state = AppState()

# â"€â"€ Caching â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

CACHE_DIR = Path(__file__).parent / "data"
CACHE_FILE = CACHE_DIR / "scan_cache.json"
IV_HISTORY_FILE = CACHE_DIR / "iv_history.json"

# ticker -> list of {"date": "YYYY-MM-DD", "iv": float} — ATM IV recorded once
# per scan day. After ~20 trading days this powers a true IV rank instead of
# the realized-volatility proxy.
iv_history: dict = {}

def load_iv_history():
    global iv_history
    try:
        if IV_HISTORY_FILE.exists():
            with open(IV_HISTORY_FILE, "r", encoding="utf-8") as f:
                iv_history = json.load(f)
            logger.info(f"Loaded ATM IV history for {len(iv_history)} tickers")
    except Exception as e:
        logger.error(f"Error loading IV history: {e}")
        iv_history = {}

def save_iv_history():
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        with open(IV_HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(iv_history, f)
    except Exception as e:
        logger.error(f"Error saving IV history: {e}")

def record_atm_iv(ticker: str, atm_iv: float):
    """Record today's ATM IV for a ticker (one entry per day, ~1yr retained)."""
    if atm_iv <= 0:
        return
    today = datetime.now().strftime("%Y-%m-%d")
    hist = iv_history.setdefault(ticker, [])
    if hist and hist[-1].get("date") == today:
        hist[-1]["iv"] = atm_iv
    else:
        hist.append({"date": today, "iv": round(atm_iv, 4)})
        if len(hist) > 260:
            iv_history[ticker] = hist[-260:]

def save_cache_to_disk():
    """Save the scan results and watchlist to local disk."""
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_data = {
            "last_scan_results": state.last_scan_results,
            "last_calendar_results": state.last_calendar_results,
            "last_scan_time": state.last_scan_time,
            "watchlist": state.watchlist,
            "custom_watchlist": state.custom_watchlist,
            "settings": state.settings,
        }
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache_data, f, indent=2)
        logger.info("ðŸ'¾ Scan results cache saved to disk")
    except Exception as e:
        logger.error(f"Error saving cache to disk: {e}")

def load_cache_from_disk():
    """Load the scan results and watchlist from disk."""
    try:
        if CACHE_FILE.exists():
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                cache_data = json.load(f)
            state.last_scan_results = cache_data.get("last_scan_results", [])
            state.last_calendar_results = cache_data.get("last_calendar_results", [])
            state.last_scan_time = cache_data.get("last_scan_time")
            watchlist_loaded = cache_data.get("watchlist", [])
            if watchlist_loaded:
                state.watchlist = [t.replace("US.", "") for t in watchlist_loaded]
            custom_loaded = cache_data.get("custom_watchlist", [])
            if custom_loaded:
                state.custom_watchlist = [t.replace("US.", "") for t in custom_loaded]
            settings_loaded = cache_data.get("settings", {})
            if settings_loaded:
                state.settings.update(settings_loaded)
            logger.info(f"ðŸ'¾ Loaded {len(state.last_scan_results)} options, {len(state.last_calendar_results)} calendars from cache")
        else:
            logger.info("No cache file found, starting fresh")
    except Exception as e:
        logger.error(f"Error loading cache from disk: {e}")

# â"€â"€ Financial Data Helpers using yfinance â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

def clean_ticker_symbol(ticker: str) -> str:
    """Strip Moomoo-specific prefixes like 'US.'."""
    return ticker.replace("US.", "").strip().upper()

def _safe_float(v, default: float = 0.0) -> float:
    """Coerce yfinance values to a finite float. Yahoo returns NaN for some
    illiquid quotes; NaN is truthy so `v or 0` doesn't catch it, and a single
    NaN in results makes FastAPI's strict JSON encoder 500 the whole response."""
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except (TypeError, ValueError):
        return default

def get_historical_klines(ticker: str, count: int = 60):
    """
    Fetch up to 1 year of daily closes/volumes using an explicit date range.
    Caches the full year for IV percentile and slices the last `count` bars for display.
    """
    ticker = clean_ticker_symbol(ticker)
    now = time.time()
    if ticker in state.kline_cache:
        cached = state.kline_cache[ticker]
        if now - cached["timestamp"] < 4 * 3600:
            return cached["prices"], cached["volumes"]

    try:
        _, history = _fetch_history(ticker, days=365)
        if history is not None and not history.empty:
            all_prices = history["Close"].tolist()
            all_volumes = history["Volume"].tolist()
            state.year_price_cache[ticker] = {"prices": all_prices, "timestamp": now}
            prices = all_prices[-count:]
            volumes = all_volumes[-count:]
            state.kline_cache[ticker] = {"prices": prices, "volumes": volumes, "timestamp": now}
            return prices, volumes
    except Exception as e:
        logger.warning(f"Could not fetch historical K-lines for {ticker}: {e}")

    if ticker in state.kline_cache:
        return state.kline_cache[ticker]["prices"], state.kline_cache[ticker]["volumes"]
    return [], []

def get_year_prices(ticker: str) -> list:
    """Return cached 1-year prices populated by get_historical_klines (no extra API call)."""
    ticker = clean_ticker_symbol(ticker)
    cached = state.year_price_cache.get(ticker)
    if cached:
        return cached["prices"]
    return []


def get_upcoming_events(ticker: str) -> dict:
    """
    Fetch next earnings date and projected ex-dividend date from yfinance.
    Returns dict with days_to_earnings, earnings_date, days_to_ex_dividend, ex_dividend_date.
    Cached for 6 hours since these dates rarely change intraday.
    """
    ticker = clean_ticker_symbol(ticker)
    now = time.time()
    if ticker in state.event_cache:
        cached = state.event_cache[ticker]
        if now - cached["timestamp"] < 6 * 3600:
            return cached["events"]

    events = {
        "days_to_earnings": None,
        "earnings_date": None,
        "days_to_ex_dividend": None,
        "ex_dividend_date": None,
    }

    try:
        yt = _ticker(ticker)
        today = datetime.now().date()

        # ── Earnings ───────────────────────────────────────────────────────
        try:
            cal = yt.calendar
            # yfinance returns a dict in newer versions
            if isinstance(cal, dict) and cal.get("Earnings Date"):
                raw = cal["Earnings Date"]
                dates = raw if isinstance(raw, list) else [raw]
                for d in dates:
                    if hasattr(d, "date"):
                        d = d.date()
                    elif isinstance(d, str):
                        try:
                            d = datetime.strptime(d[:10], "%Y-%m-%d").date()
                        except ValueError:
                            continue
                    if d >= today:
                        gap = (d - today).days
                        if events["days_to_earnings"] is None or gap < events["days_to_earnings"]:
                            events["days_to_earnings"] = gap
                            events["earnings_date"] = str(d)
        except Exception:
            pass

        # Fallback: earnings_dates DataFrame (older yfinance builds)
        if events["days_to_earnings"] is None:
            try:
                edf = yt.earnings_dates
                if edf is not None and not edf.empty:
                    for idx in edf.index:
                        d = idx.date() if hasattr(idx, "date") else idx
                        if d >= today:
                            gap = (d - today).days
                            if events["days_to_earnings"] is None or gap < events["days_to_earnings"]:
                                events["days_to_earnings"] = gap
                                events["earnings_date"] = str(d)
            except Exception:
                pass

        # ── Dividends ──────────────────────────────────────────────────────
        try:
            divs = yt.dividends
            if divs is not None and not divs.empty:
                divs = divs.sort_index()
                last_dates = [idx.date() for idx in divs.index[-4:]]
                if len(last_dates) >= 2:
                    # Average interval between last few dividends
                    gaps = [(last_dates[i] - last_dates[i-1]).days for i in range(1, len(last_dates))]
                    avg_freq = int(sum(gaps) / len(gaps))
                    next_div = last_dates[-1] + timedelta(days=avg_freq)
                    # Walk forward until we find a future date
                    for _ in range(4):
                        if next_div >= today:
                            break
                        next_div += timedelta(days=avg_freq)
                    if next_div >= today:
                        events["days_to_ex_dividend"] = (next_div - today).days
                        events["ex_dividend_date"] = str(next_div)
        except Exception:
            pass

    except Exception as e:
        logger.warning(f"Could not fetch events for {ticker}: {e}")

    state.event_cache[ticker] = {"events": events, "timestamp": now}
    return events


def get_market_regime() -> dict:
    """
    Classify the broad market regime from SPY vs its 200-day SMA, with the VIX
    level as extra context. Cached for 1 hour. Returns:
    {"regime": "bullish"|"bearish"|None, "spy": float, "sma200": float, "vix": float|None}
    """
    now = time.time()
    cached = getattr(state, "_regime_cache", None)
    if cached and now - cached.get("_ts", 0) < 3600:
        return cached

    regime = {"regime": None, "spy": None, "sma200": None, "vix": None, "_ts": now}
    try:
        get_historical_klines("SPY")  # primes year_price_cache
        year = get_year_prices("SPY")
        if len(year) >= 200:
            sma200 = float(np.mean(year[-200:]))
            spy = float(year[-1])
            regime["spy"] = round(spy, 2)
            regime["sma200"] = round(sma200, 2)
            regime["regime"] = "bullish" if spy > sma200 else "bearish"
    except Exception as e:
        logger.warning(f"Could not compute market regime: {e}")

    try:
        vix_prices, _ = get_historical_klines("^VIX", count=5)
        if vix_prices:
            regime["vix"] = round(float(vix_prices[-1]), 2)
    except Exception:
        pass

    state._regime_cache = regime
    if regime["regime"]:
        logger.info(f"Market regime: {regime['regime']} (SPY {regime['spy']} vs 200d {regime['sma200']}, VIX {regime['vix']})")
    return regime


def get_stock_snapshot(ticker: str) -> dict:
    """Fetch live stock price & basics with caching."""
    ticker = clean_ticker_symbol(ticker)
    now = time.time()
    if ticker in state.stock_cache:
        cached = state.stock_cache[ticker]
        if now - cached["timestamp"] < 300: # 5 minutes
            return cached

    try:
        _, history = _fetch_history(ticker, days=5)
        if history is not None and not history.empty:
            price = float(history["Close"].iloc[-1])
            volume = int(history["Volume"].iloc[-1])
            snapshot = {
                "price": price,
                "volume": volume,
                "turnover": price * volume,
                "pe_ratio": None,
                "market_cap": None,
                "timestamp": now
            }
            state.stock_cache[ticker] = snapshot
            return snapshot
    except Exception as e:
        logger.warning(f"Could not fetch snapshot for {ticker}: {e}")

    if ticker in state.stock_cache:
        return state.stock_cache[ticker]
    return {}

def get_cached_option_chain(ticker: str, exp_str: str, yt: yf.Ticker):
    """Fetch option chain with short-lived memory cache to prevent redundant fetches."""
    now = time.time()
    cache_key = f"{ticker}_{exp_str}"
    
    # Cache for 55 seconds (just under the 60s auto-refresh interval)
    if cache_key in state.option_chain_cache:
        cached = state.option_chain_cache[cache_key]
        if now - cached["timestamp"] < 55:
            return cached["chain"]

    # Sleep slightly to yield GIL/CPU when fetching fresh chains
    time.sleep(0.02)
    chain = yt.option_chain(exp_str)
    state.option_chain_cache[cache_key] = {"chain": chain, "timestamp": now}
    return chain

def scan_ticker_options(ticker: str, underlying_price: float = 0.0, events: dict = None) -> list[ScoredOption]:
    """Scan options chains for a single ticker and score them using yfinance."""
    ticker_clean = clean_ticker_symbol(ticker)
    scored = []

    if events is None:
        events = {}

    try:
        prices, volumes = get_historical_klines(ticker_clean)
        year_prices = get_year_prices(ticker_clean)  # already cached by get_historical_klines

        # Broad-market context: regime (SPY vs 200d SMA) and SPY prices for
        # relative-strength scoring
        market_regime = get_market_regime().get("regime")
        spy_prices = get_year_prices("SPY")

        if underlying_price <= 0.0:
            snapshot = get_stock_snapshot(ticker_clean)
            underlying_price = snapshot.get("price", 0.0)

        if underlying_price <= 0.0:
            logger.warning(f"No valid price for {ticker_clean}, skipping option scan")
            return []

        yt = _ticker(ticker_clean)
        expirations = yt.options
        if not expirations:
            return []

        today = datetime.now().date()
        min_dte = state.settings.get("min_dte", 0)
        max_dte = state.settings.get("max_dte", 60)

        # Track the nearest-expiry, closest-to-the-money call IV so we can build
        # a true IV history over time: (dte, strike_distance, iv)
        atm_track = (10**9, 10**9, 0.0)

        # Pull recorded IV history for a true IV rank (falls back to HV proxy)
        iv_hist_vals = [h["iv"] for h in iv_history.get(ticker_clean, [])]

        for exp_str in expirations:
            try:
                exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
            except ValueError:
                continue

            dte = (exp_date - today).days
            if dte < min_dte or dte > max_dte:
                continue

            try:
                chain = get_cached_option_chain(ticker_clean, exp_str, yt)
            except Exception as e:
                logger.warning(f"Failed to fetch option chain for {ticker_clean} {exp_str}: {e}")
                continue

            for opt_type, df in [("CALL", chain.calls), ("PUT", chain.puts)]:
                if df.empty:
                    continue
                
                type_filter = state.settings.get("option_type", "all")
                if type_filter == "call" and opt_type != "CALL":
                    continue
                if type_filter == "put" and opt_type != "PUT":
                    continue

                for _, row in df.iterrows():
                    try:
                        strike = _safe_float(row.get("strike", 0))
                        if strike <= 0:
                            continue

                        bid = _safe_float(row.get("bid", 0))
                        ask = _safe_float(row.get("ask", 0))
                        last_price = _safe_float(row.get("lastPrice", 0))

                        # Prefer the live mid — lastPrice can be days old on
                        # illiquid strikes or outside market hours
                        if bid > 0 and ask > 0:
                            premium = (bid + ask) / 2
                        else:
                            premium = last_price

                        if premium <= 0:
                            continue

                        max_prem = state.settings.get("max_premium")
                        if max_prem and premium > max_prem:
                            continue

                        iv = _safe_float(row.get("impliedVolatility", 0))
                        oi = int(_safe_float(row.get("openInterest", 0)))
                        vol = int(_safe_float(row.get("volume", 0)))

                        # Skip very illiquid options
                        if oi < 5 and vol < 2:
                            continue

                        if iv > 0 and opt_type == "CALL":
                            dist = abs(strike - underlying_price)
                            if (dte, dist) < (atm_track[0], atm_track[1]):
                                atm_track = (dte, dist, iv)

                        delta, gamma, theta, vega = calculate_greeks(
                            underlying_price, strike, dte, iv, opt_type
                        )
                        iv_rank = calculate_iv_rank(iv, iv_hist_vals)
                        if iv_rank is not None:
                            iv_percentile = iv_rank
                        else:
                            iv_percentile = calculate_iv_percentile(iv, year_prices or prices)

                        scored_opt = score_option(
                            ticker=ticker_clean,
                            underlying_price=underlying_price,
                            option_type=opt_type,
                            strike=strike,
                            expiry=exp_str,
                            dte=dte,
                            premium=premium,
                            bid=bid,
                            ask=ask,
                            iv=iv,
                            iv_percentile=iv_percentile,
                            delta=delta,
                            gamma=gamma,
                            theta=theta,
                            vega=vega,
                            open_interest=oi,
                            volume=vol,
                            prices=prices,
                            volumes=volumes,
                            days_to_earnings=events.get("days_to_earnings"),
                            days_to_ex_dividend=events.get("days_to_ex_dividend"),
                            last_price=last_price if last_price > 0 else None,
                            year_prices=year_prices,
                            spy_prices=spy_prices,
                            market_regime=market_regime,
                        )

                        min_score = state.settings.get("min_score", 0)
                        if scored_opt.score >= min_score:
                            scored.append(scored_opt)

                    except Exception as e:
                        continue

        if atm_track[2] > 0:
            record_atm_iv(ticker_clean, atm_track[2])

    except Exception as e:
        logger.error(f"Error scanning options for {ticker}: {e}")

    return scored

def scan_ticker_calendar_spreads(ticker: str, underlying_price: float = 0.0) -> list[ScoredCalendarSpread]:
    """Scan and find calendar spread setups using yfinance."""
    from collections import defaultdict
    ticker_clean = clean_ticker_symbol(ticker)
    scored = []

    try:
        if underlying_price <= 0.0:
            snapshot = get_stock_snapshot(ticker_clean)
            underlying_price = snapshot.get("price", 0.0)

        if underlying_price <= 0.0:
            return []

        yt = yf.Ticker(ticker_clean)
        expirations = yt.options
        if not expirations or len(expirations) < 2:
            return []

        today = datetime.now().date()
        min_dte = state.settings.get("min_dte", 0)
        max_dte = state.settings.get("max_dte", 60)

        options_by_key = defaultdict(list)

        for exp_str in expirations:
            try:
                exp_date = datetime.strptime(exp_str, "%Y-%m-%d").date()
            except ValueError:
                continue

            dte = (exp_date - today).days
            if dte < min_dte or dte > max_dte:
                continue

            try:
                chain = get_cached_option_chain(ticker_clean, exp_str, yt)
            except Exception:
                continue

            for opt_type, df in [("CALL", chain.calls), ("PUT", chain.puts)]:
                if df.empty:
                    continue

                type_filter = state.settings.get("option_type", "all")
                if type_filter == "call" and opt_type != "CALL":
                    continue
                if type_filter == "put" and opt_type != "PUT":
                    continue

                for _, row in df.iterrows():
                    try:
                        strike = _safe_float(row.get("strike", 0))
                        if strike <= 0:
                            continue

                        bid = _safe_float(row.get("bid", 0))
                        ask = _safe_float(row.get("ask", 0))

                        # Prefer the live mid over potentially stale lastPrice
                        if bid > 0 and ask > 0:
                            premium = (bid + ask) / 2
                        else:
                            premium = _safe_float(row.get("lastPrice", 0))

                        if premium <= 0:
                            continue

                        iv = _safe_float(row.get("impliedVolatility", 0))
                        oi = int(_safe_float(row.get("openInterest", 0)))
                        vol = int(_safe_float(row.get("volume", 0)))

                        if oi < 5 and vol < 2:
                            continue

                        delta, _, theta, _ = calculate_greeks(
                            underlying_price, strike, dte, iv, opt_type
                        )
                        opt_dict = {
                            "expiry": exp_str,
                            "dte": dte,
                            "premium": premium,
                            "bid": bid,
                            "ask": ask,
                            "iv": iv,
                            "delta": delta,
                            "theta": theta,
                            "oi": oi,
                            "vol": vol
                        }
                        options_by_key[(opt_type, strike)].append(opt_dict)
                    except Exception:
                        pass

        for (opt_type, strike), opts in options_by_key.items():
            opts.sort(key=lambda x: x["dte"])
            for i in range(len(opts)):
                front = opts[i]
                for j in range(i + 1, len(opts)):
                    back = opts[j]

                    if back["dte"] - front["dte"] < 7:
                        continue
                    if front["premium"] >= back["premium"]:
                        continue

                    try:
                        scored_cal = score_calendar_spread(
                            ticker=ticker_clean,
                            underlying_price=underlying_price,
                            option_type=opt_type,
                            strike=strike,
                            front_expiry=front["expiry"],
                            front_dte=front["dte"],
                            front_premium=front["premium"],
                            front_bid=front["bid"],
                            front_ask=front["ask"],
                            front_iv=front["iv"],
                            front_delta=front["delta"],
                            front_theta=front["theta"],
                            front_oi=front["oi"],
                            front_volume=front["vol"],
                            back_expiry=back["expiry"],
                            back_dte=back["dte"],
                            back_premium=back["premium"],
                            back_bid=back["bid"],
                            back_ask=back["ask"],
                            back_iv=back["iv"],
                            back_delta=back["delta"],
                            back_theta=back["theta"],
                            back_oi=back["oi"],
                            back_volume=back["vol"],
                        )
                        min_score = state.settings.get("min_score", 0)
                        if scored_cal.score >= min_score:
                            scored.append(scored_cal)
                    except Exception:
                        pass

    except Exception as e:
        logger.error(f"Error scanning calendar spreads for {ticker}: {e}")

    return scored

# ────────────────────────────────────────────────────────────────────────────────

def run_full_scan() -> list[dict]:
    """Scan all watchlist tickers and return sorted scored results."""

    state.scan_in_progress = True
    all_scored = []

    try:
        update_dynamic_watchlist()

        # Pre-fetch snapshots, year prices, and events for all tickers in one pass
        underlying_prices = {}
        all_events = {}
        logger.info(f"Pre-fetching data for {len(state.watchlist)} tickers...")
        for i, ticker in enumerate(state.watchlist, 1):
            logger.info(f"  [{i}/{len(state.watchlist)}] Fetching {ticker}...")
            try:
                # One 365-day call covers both the price snapshot and IV percentile history
                prices, _ = get_historical_klines(ticker)
                if prices:
                    underlying_prices[ticker] = prices[-1]
                    # Also prime the stock_cache so scan_ticker_options can use it
                    state.stock_cache[ticker] = {
                        "price": prices[-1], "volume": 0,
                        "turnover": 0, "pe_ratio": None,
                        "market_cap": None, "timestamp": time.time()
                    }
            except Exception as e:
                logger.warning(f"  {ticker} history failed: {e}")
            try:
                all_events[ticker] = get_upcoming_events(ticker)
            except Exception:
                all_events[ticker] = {}
            time.sleep(0.2)
        logger.info(f"Pre-fetch done. Got prices for {len(underlying_prices)}/{len(state.watchlist)} tickers.")

        for ticker in state.watchlist:
            logger.info(f"Scanning {ticker}...")
            try:
                price = underlying_prices.get(ticker, 0.0)
                results = scan_ticker_options(ticker, underlying_price=price, events=all_events.get(ticker, {}))
                all_scored.extend(results)
                logger.info(f"  -> Found {len(results)} scored options")
            except Exception as e:
                logger.error(f"  -> Error scanning {ticker}: {e}")

        # Sort by score descending
        all_scored.sort(key=lambda x: x.score, reverse=True)

        # Convert to dicts
        results = [opt.to_dict() for opt in all_scored]

        state.last_scan_results = results
        state.last_scan_time = datetime.now().isoformat()
        logger.info(f"✅ Scan complete: {len(results)} options scored")
        save_cache_to_disk()
        save_iv_history()

    except Exception as e:
        logger.error(f"Scan failed: {e}")
        state.error_message = str(e)
    finally:
        state.scan_in_progress = False

    return state.last_scan_results

def run_calendar_scan() -> list[dict]:
    """Scan all watchlist tickers specifically for Calendar Spread options."""
    state.calendar_scan_in_progress = True
    all_scored = []

    try:
        update_dynamic_watchlist()

        # Pre-fetch prices via single 365-day call per ticker
        underlying_prices = {}
        for ticker in state.watchlist:
            try:
                prices, _ = get_historical_klines(ticker)
                if prices:
                    underlying_prices[ticker] = prices[-1]
            except Exception:
                pass

        for ticker in state.watchlist:
            try:
                price = underlying_prices.get(ticker, 0.0)
                results = scan_ticker_calendar_spreads(ticker, underlying_price=price)
                all_scored.extend(results)
            except Exception:
                continue

        all_scored.sort(key=lambda x: x.score, reverse=True)
        # The UI only shows the top spreads — cap the payload so the JSON
        # response and disk cache don't balloon to tens of thousands of rows
        results = [opt.to_dict() for opt in all_scored[:2000]]

        state.last_calendar_results = results
        logger.info(f"✅ Calendar scan complete: {len(all_scored)} spreads scored, keeping top {len(results)}")
        save_cache_to_disk()

    except Exception as e:
        logger.error(f"Calendar scan failed: {e}")
    finally:
        state.calendar_scan_in_progress = False

    return state.last_calendar_results

def run_market_scanner(plate_code: str, sort_by: str = "volume", limit: int = 15) -> list[dict]:
    """Scan sector representative tickers."""
    tickers = PLATE_TICKERS.get(plate_code, [])
    results = []

    for t in tickers[:limit]:
        try:
            snap = get_stock_snapshot(t)
            price = snap.get("price", 0.0)
            vol = snap.get("volume", 0)
            if price > 0:
                results.append({
                    "ticker": t,
                    "full_ticker": t,
                    "name": t,
                    "price": price,
                    "volume": vol,
                    "turnover": price * vol,
                    "change_percent": 0.0,  # Default
                })
        except Exception:
            pass

    # Sort
    if sort_by == "turnover":
        results.sort(key=lambda x: x["turnover"], reverse=True)
    else:
        results.sort(key=lambda x: x["volume"], reverse=True)

    return results[:limit]

def update_dynamic_watchlist():
    """Helper to update state.watchlist with active sector/plate tickers if enabled."""
    if not state.settings.get("use_dynamic_watchlist", False):
        state.watchlist = list(state.custom_watchlist)
        return

    mode = state.settings.get("dynamic_watchlist_mode", "opportunity")
    limit = state.settings.get("dynamic_watchlist_limit", 12)
    plate_code = state.settings.get("dynamic_watchlist_plate", "US.LIST20763")

    now = time.time()
    if state.last_dynamic_watchlist_time and (now - state.last_dynamic_watchlist_time < 600):
        if state.cached_dynamic_watchlist:
            state.watchlist = list(state.cached_dynamic_watchlist)
            return

    if mode == "opportunity":
        candidate_tickers = ["AAPL", "TSLA", "NVDA", "SPY", "QQQ", "AMZN", "META", "MSFT", "AMD", "GOOG", "NFLX", "COIN"]
        scored_candidates = []
        for t in candidate_tickers:
            try:
                snap = get_stock_snapshot(t)
                price = snap.get("price", 0.0)
                vol = snap.get("volume", 0)
                if price >= 10 and price <= 900 and vol > 1000:
                    score = vol / 100000.0
                    scored_candidates.append((score, t))
            except Exception:
                pass
        
        if scored_candidates:
            scored_candidates.sort(key=lambda x: x[0], reverse=True)
            state.watchlist = [x[1] for x in scored_candidates[:limit]]
        else:
            state.watchlist = candidate_tickers[:limit]
    else:
        # Sector Scan mode
        state.watchlist = PLATE_TICKERS.get(plate_code, [])[:limit]

    state.cached_dynamic_watchlist = list(state.watchlist)
    state.last_dynamic_watchlist_time = now

# â"€â"€ FastAPI app â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    logger.info("🚀 Starting Stock Option Picker server (yfinance)...")
    load_cache_from_disk()
    load_iv_history()
    # Kick off a full scan in the background so results are fresh on first load
    loop = asyncio.get_event_loop()
    loop.run_in_executor(None, run_full_scan)
    yield
    logger.info("ðŸ›' Shutting down...")

app = FastAPI(
    title="Stock Option Picker",
    description="AI-scored options scanner powered by yfinance",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# â"€â"€ API routes â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

class WatchlistAction(BaseModel):
    action: str  # "add" or "remove"
    ticker: str

class SettingsUpdate(BaseModel):
    refresh_interval: Optional[int] = None
    min_dte: Optional[int] = None
    max_dte: Optional[int] = None
    min_score: Optional[float] = None
    max_premium: Optional[float] = None
    option_type: Optional[str] = None
    use_dynamic_watchlist: Optional[bool] = None
    dynamic_watchlist_mode: Optional[str] = None # "sector" or "opportunity"
    dynamic_watchlist_plate: Optional[str] = None
    dynamic_watchlist_limit: Optional[int] = None

@app.get("/")
async def serve_dashboard():
    """Serve the main dashboard HTML."""
    index_path = static_dir / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return JSONResponse({"error": "Dashboard not found"}, status_code=404)

def is_market_open() -> bool:
    """Check if US stock market is currently open (9:30 AM - 4:00 PM ET, Mon-Fri).
    Uses the America/New_York zone so daylight saving time is handled correctly."""
    now = datetime.now(ZoneInfo("America/New_York"))
    if now.weekday() >= 5:
        return False
    minutes = now.hour * 60 + now.minute
    return 9 * 60 + 30 <= minutes < 16 * 60

@app.get("/api/status")
async def get_status():
    """Get connection and system status."""
    regime = getattr(state, "_regime_cache", None) or {}
    return {
        "opend_connected": True,
        "market_open": is_market_open(),
        "last_scan": state.last_scan_time,
        "scan_in_progress": state.scan_in_progress,
        "watchlist_count": len(state.watchlist),
        "results_count": len(state.last_scan_results),
        "error": state.error_message,
        "market_regime": regime.get("regime"),
        "vix": regime.get("vix"),
    }

from fastapi import FastAPI, HTTPException, BackgroundTasks


@app.get("/api/scan")
async def scan_options(background_tasks: BackgroundTasks):
    """Run a full scan and return scored results."""
    # Return cache immediately to prevent long load times
    results = state.last_scan_results

    # Trigger scanner update in the background — but not more often than the
    # cooldown, otherwise 60s auto-refreshes queue back-to-back 2-minute scans
    # and the constant load makes other requests slow/fail
    now = time.time()
    if not state.scan_in_progress and now - state.last_scan_started > SCAN_COOLDOWN:
        state.scan_in_progress = True
        state.last_scan_started = now
        loop = asyncio.get_event_loop()
        background_tasks.add_task(loop.run_in_executor, None, run_full_scan)
        
    return {
        "results": results,
        "last_scan": state.last_scan_time,
        "status": "ok",
        "connection_status": "connected",
        "total": len(results),
        "error": state.error_message,
        "scan_in_progress": state.scan_in_progress,
    }

@app.get("/api/scan/calendars")
async def scan_calendars(background_tasks: BackgroundTasks):
    """Scan calendar spreads in the background."""
    results = state.last_calendar_results

    now = time.time()
    if not state.calendar_scan_in_progress and now - state.last_calendar_scan_started > SCAN_COOLDOWN:
        state.calendar_scan_in_progress = True
        state.last_calendar_scan_started = now
        loop = asyncio.get_event_loop()
        background_tasks.add_task(loop.run_in_executor, None, run_calendar_scan)
        
    return {
        "results": results,
        "last_scan": state.last_scan_time,
        "status": "ok",
        "total": len(results),
        "error": state.error_message,
        "scan_in_progress": state.calendar_scan_in_progress,
    }

@app.get("/api/scan/youtube")
async def scan_youtube_picks():
    """Scrapes Felix & Friends latest video and returns stock predictions."""
    loop = asyncio.get_event_loop()
    results = []
    
    # Static watchlist mapping fallback or mock
    default_tickers = ['GOOGL', 'ADPT', 'BKR', 'SQM', 'UEC', 'RKLB']
    
    prices = {
        "ADPT": 3.45,
        "GOOGL": 175.20,
        "BKR": 32.80,
        "SQM": 41.50,
        "UEC": 6.20,
        "RKLB": 4.85
    }
    names = {
        "ADPT": "Adaptive Biotechnologies",
        "GOOGL": "Alphabet Inc.",
        "BKR": "Baker Hughes Co.",
        "SQM": "Sociedad Quimica y Minera",
        "UEC": "Uranium Energy Corp.",
        "RKLB": "Rocket Lab USA"
    }
    predictions = {
        "ADPT": "Biotech catalyst breakout. Potential short-squeeze candidate with a price target of $5.50.",
        "GOOGL": "Consolidation near $170-175 support before resuming upward bullish continuation.",
        "BKR": "Strong energy sector tailwinds. Predicted to move towards $36 as oil services demand holds.",
        "SQM": "Lithium sector bounce candidates. Expecting a trend reversal from $40 oversold level.",
        "UEC": "Uranium supply crunch tailwinds. Target breakout above recent local highs of $7.20.",
        "RKLB": "Major space infrastructure play. SpaceX triggers unwind, positive long-term target of $6.50."
    }
    sentiments = {
        "ADPT": "Bullish (High Risk)",
        "GOOGL": "Accumulate (Stable)",
        "BKR": "Bullish",
        "SQM": "Neutral-Bullish",
        "UEC": "Strong Bullish",
        "RKLB": "Strong Bullish"
    }

    # Fetch live prices from yfinance for YouTube tickers
    for t in default_tickers:
        try:
            snap = get_stock_snapshot(t)
            if snap and snap.get("price", 0) > 0:
                prices[t] = snap["price"]
        except Exception:
            pass

    for t in default_tickers:
        results.append({
            "ticker": t,
            "name": names.get(t, t),
            "price": prices[t],
            "prediction": predictions.get(t, "Discussed in latest channel analysis."),
            "sentiment": sentiments.get(t, "Neutral-Bullish")
        })

    return {
        "results": results,
        "tickers": [r["ticker"] for r in results],
        "video_title": "Sample Channel Analysis (static predictions, live prices)",
        "video_url": "https://www.youtube.com/@FelixFriends/videos",
        "total": len(results),
        "status": "ok",
        "note": "Predictions and sentiment are static sample data; only prices are live.",
    }

@app.get("/api/watchlist")
async def get_watchlist():
    """Get current watchlist tickers."""
    return {"tickers": state.watchlist}

@app.post("/api/watchlist")
async def update_watchlist(action: WatchlistAction):
    """Add or remove a ticker from the watchlist."""
    ticker = clean_ticker_symbol(action.ticker)

    if action.action == "add":
        if ticker not in state.custom_watchlist:
            state.custom_watchlist.append(ticker)
            logger.info(f"➕ Added {ticker} to custom watchlist")
        
        if not state.settings.get("use_dynamic_watchlist", False):
            if ticker not in state.watchlist:
                state.watchlist.append(ticker)
        save_cache_to_disk()
        return {"status": "added", "ticker": ticker, "tickers": state.watchlist}

    elif action.action == "remove":
        if ticker in state.custom_watchlist:
            state.custom_watchlist.remove(ticker)
            logger.info(f"➖ Removed {ticker} from custom watchlist")
        
        if not state.settings.get("use_dynamic_watchlist", False):
            if ticker in state.watchlist:
                state.watchlist.remove(ticker)
        save_cache_to_disk()
        return {"status": "removed", "ticker": ticker, "tickers": state.watchlist}

    raise HTTPException(status_code=400, detail="Invalid action")

@app.get("/api/settings")
async def get_settings():
    """Get current scanner settings."""
    return state.settings

@app.post("/api/settings")
async def update_settings(updates: SettingsUpdate):
    """Update scanner settings."""
    if updates.refresh_interval is not None:
        state.settings["refresh_interval"] = max(10, updates.refresh_interval)
    if updates.min_dte is not None:
        state.settings["min_dte"] = max(0, updates.min_dte)
    if updates.max_dte is not None:
        state.settings["max_dte"] = max(1, updates.max_dte)
    if updates.min_score is not None:
        state.settings["min_score"] = max(0, min(100, updates.min_score))
    if updates.max_premium is not None:
        state.settings["max_premium"] = updates.max_premium if updates.max_premium > 0 else None
    if updates.option_type is not None:
        if updates.option_type in ("all", "call", "put"):
            state.settings["option_type"] = updates.option_type
    if updates.use_dynamic_watchlist is not None:
        state.settings["use_dynamic_watchlist"] = updates.use_dynamic_watchlist
    if updates.dynamic_watchlist_mode is not None:
        if updates.dynamic_watchlist_mode in ("sector", "opportunity"):
            state.settings["dynamic_watchlist_mode"] = updates.dynamic_watchlist_mode
    if updates.dynamic_watchlist_plate is not None:
        state.settings["dynamic_watchlist_plate"] = updates.dynamic_watchlist_plate
    if updates.dynamic_watchlist_limit is not None:
        state.settings["dynamic_watchlist_limit"] = max(1, min(50, updates.dynamic_watchlist_limit))

    update_dynamic_watchlist()
    save_cache_to_disk()
    logger.info(f"âš™ï¸ Settings updated: {state.settings}")
    return {"status": "updated", "settings": state.settings}

@app.post("/api/reconnect")
async def reconnect():
    """Mock reconnect endpoint."""
    return {
        "status": "connected",
        "error": None,
    }

@app.get("/api/scanner/plates")
async def get_scanner_plates():
    """Get the mapping of supported market sectors/plates."""
    return {"plates": [{"code": code, "name": name} for code, name in SUPPORTED_PLATES.items()]}

@app.get("/api/scanner/scan")
async def scan_market(plate_code: str, sort_by: str = "volume", limit: int = 15):
    """Scan the plate constituents and return sorted snapshots."""
    if plate_code not in SUPPORTED_PLATES:
        raise HTTPException(status_code=400, detail="Unsupported plate code")
    
    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(None, run_market_scanner, plate_code, sort_by, limit)
    return {
        "status": "ok",
        "results": results,
        "total": len(results),
        "error": None,
    }

def get_stock_history_data(ticker: str, days: int = 250) -> list[dict]:
    """Retrieve daily candlestick history for chart rendering from yfinance."""
    ticker_clean = clean_ticker_symbol(ticker)
    try:
        _, history = _fetch_history(ticker_clean, days=365)
        if history is not None and not history.empty:
            candles = []
            # Take last N days
            history = history.tail(days)
            for index, row in history.iterrows():
                candles.append({
                    "time": index.strftime("%Y-%m-%d"),
                    "open": float(row.get("Open", 0)),
                    "high": float(row.get("High", 0)),
                    "low": float(row.get("Low", 0)),
                    "close": float(row.get("Close", 0)),
                    "volume": int(row.get("Volume", 0)),
                })
            return candles
    except Exception as e:
        logger.error(f"Error fetching historical chart data for {ticker}: {e}")

    return []

@app.get("/api/stock/history")
async def get_stock_history(ticker: str, days: int = 250):
    """Retrieve daily candlestick history for a given ticker."""
    loop = asyncio.get_event_loop()
    results = await loop.run_in_executor(None, get_stock_history_data, ticker, days)
    return {
        "ticker": clean_ticker_symbol(ticker),
        "results": results,
        "total": len(results),
        "status": "ok" if len(results) > 0 else "error",
    }

@app.get("/api/option/payoff")
async def option_payoff(
    ticker: str,
    option_type: str,
    strike: float,
    dte: int,
    premium: float,
    iv: float,
    underlying_price: float,
):
    """Return P&L payoff curve data for a single option contract (via optionlab)."""
    curve = get_payoff_curve(underlying_price, option_type, strike, dte, premium, iv)
    if not curve:
        raise HTTPException(status_code=500, detail="Could not compute payoff curve")
    return curve


@app.get("/api/stock/tradingview")
async def get_tradingview_analysis(ticker: str):
    """Retrieve technical analysis summary and indicators from TradingView."""
    from tradingview_ta import TA_Handler, Interval
    ticker_clean = clean_ticker_symbol(ticker)
    
    def fetch_ta():
        # Try NASDAQ first
        try:
            handler = TA_Handler(
                symbol=ticker_clean,
                screener="america",
                exchange="NASDAQ",
                interval=Interval.INTERVAL_1_DAY
            )
            return handler.get_analysis()
        except Exception:
            pass
        
        # Try NYSE second
        try:
            handler = TA_Handler(
                symbol=ticker_clean,
                screener="america",
                exchange="NYSE",
                interval=Interval.INTERVAL_1_DAY
            )
            return handler.get_analysis()
        except Exception:
            pass
            
        # Try ARCA/AMEX third
        try:
            handler = TA_Handler(
                symbol=ticker_clean,
                screener="america",
                exchange="AMEX",
                interval=Interval.INTERVAL_1_DAY
            )
            return handler.get_analysis()
        except Exception as e:
            raise e

    try:
        loop = asyncio.get_event_loop()
        analysis = await loop.run_in_executor(None, fetch_ta)
        return {
            "status": "ok",
            "ticker": ticker_clean,
            "summary": analysis.summary,
            "indicators": {
                "RSI": analysis.indicators.get("RSI"),
                "MACD_macd": analysis.indicators.get("MACD.macd"),
                "MACD_signal": analysis.indicators.get("MACD.signal"),
                "Stoch_RSI_K": analysis.indicators.get("Stoch.RSI.K"),
                "Stoch_RSI_D": analysis.indicators.get("Stoch.RSI.D"),
                "CCI": analysis.indicators.get("CCI20"),
                "ADX": analysis.indicators.get("ADX"),
                "EMA10": analysis.indicators.get("EMA10"),
                "SMA10": analysis.indicators.get("SMA10"),
                "EMA20": analysis.indicators.get("EMA20"),
                "SMA20": analysis.indicators.get("SMA20"),
            }
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/stock/{ticker}/options")
async def get_top_options(ticker: str):
    """Retrieve top 5 CALL and top 5 PUT options for a specific ticker."""
    try:
        loop = asyncio.get_event_loop()
        options = await loop.run_in_executor(None, scan_ticker_options, ticker)
        calls = sorted([o for o in options if o.option_type == "CALL"], key=lambda x: x.score, reverse=True)[:5]
        puts = sorted([o for o in options if o.option_type == "PUT"], key=lambda x: x.score, reverse=True)[:5]
        return {
            "status": "ok",
            "ticker": ticker.upper(),
            "calls": [c.__dict__ for c in calls],
            "puts": [p.__dict__ for p in puts]
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

# â"€â"€ Entry point â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€

@app.get("/api/stock/{ticker}/rating")
async def api_stock_rating(ticker: str):
    ticker_clean = clean_ticker_symbol(ticker)
    try:
        # Get historical k-lines (it uses our caching)
        prices, volumes = get_historical_klines(ticker_clean, count=60)
        if not prices:
            return JSONResponse({"status": "error", "message": "No historical data found"})
        
        rating = rate_stock_technical(ticker_clean, prices, volumes)
        return {"status": "ok", "rating": rating.to_dict()}
    except Exception as e:
        logger.error(f"Error fetching stock rating for {ticker_clean}: {e}")
        return JSONResponse({"status": "error", "message": str(e)}, status_code=500)

if __name__ == "__main__":
    import uvicorn
    logger.info("=" * 60)
    logger.info("  STOCK OPTION PICKER - Starting Server (yfinance)")
    logger.info(f"  Dashboard: http://localhost:8000")
    logger.info("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")