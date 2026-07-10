"""
scoring.py — Multi-factor options scoring engine

Scores each option contract 0–100 based on:
  - Technical signals (35%): RSI, SMA crossovers, volume, trend
  - Options flow  (45%): IV percentile, bid-ask spread, OI/volume, delta
  - Risk/reward   (20%): Premium affordability, DTE, liquidity

Calendar spread scoring 0–100 based on:
  - IV term structure (40%): Front IV vs back IV skew
  - Strike proximity  (25%): Distance from ATM
  - DTE structure     (15%): Gap between expirations
  - Cost efficiency   (10%): Net debit vs max profit potential
  - Liquidity         (10%): Combined OI and spread tightness

Grade mapping: A+ (90–100), A (80–89), B (70–79), C (60–69), D (50–59), F (<50)
"""

import math
import numpy as np
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict
from datetime import date, timedelta

try:
    from optionlab import run_strategy, Inputs as OLInputs
    _OPTIONLAB_AVAILABLE = True
except ImportError:
    _OPTIONLAB_AVAILABLE = False

# Single source of truth for the risk-free rate used in greeks, PoP, and EV.
RISK_FREE_RATE = 0.05


# ── Grade mapping ─────────────────────────────────────────────────────────────

def score_to_grade(score: float) -> str:
    if score >= 90:
        return "A+"
    elif score >= 80:
        return "A"
    elif score >= 70:
        return "B"
    elif score >= 60:
        return "C"
    elif score >= 50:
        return "D"
    else:
        return "F"


# ── Technical indicator calculations ──────────────────────────────────────────

def calculate_rsi(prices: List[float], period: int = 14) -> Optional[float]:
    """Calculate RSI using Wilder's smoothing (same as TradingView/standard)."""
    if len(prices) < period + 1:
        return None
    deltas = np.diff(prices)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)

    # Seed with simple average for first period
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))

    # Wilder's smoothing for remaining values
    for g, l in zip(gains[period:], losses[period:]):
        avg_gain = (avg_gain * (period - 1) + g) / period
        avg_loss = (avg_loss * (period - 1) + l) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def calculate_sma(prices: List[float], period: int) -> Optional[float]:
    """Calculate Simple Moving Average."""
    if len(prices) < period:
        return None
    return float(np.mean(prices[-period:]))


def calculate_ema(prices: List[float], period: int) -> Optional[float]:
    """Calculate Exponential Moving Average."""
    if len(prices) < period:
        return None
    multiplier = 2.0 / (period + 1)
    ema = prices[0]
    for price in prices[1:]:
        ema = (price - ema) * multiplier + ema
    return ema


def detect_volume_spike(volumes: List[float], threshold: float = 1.5) -> bool:
    """Detect if current volume is significantly above average."""
    if len(volumes) < 5:
        return False
    avg_vol = np.mean(volumes[:-1])
    if avg_vol == 0:
        return False
    return volumes[-1] > avg_vol * threshold


# ── Black-Scholes Greeks ──────────────────────────────────────────────────────

def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)

def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2)))

def calculate_greeks(
    underlying_price: float,
    strike: float,
    dte: int,
    iv: float,
    option_type: str,
    risk_free_rate: float = RISK_FREE_RATE,
) -> tuple[float, float, float, float]:
    """
    Black-Scholes Greeks. Returns (delta, gamma, theta, vega).
    theta is per-day, vega is per 1% IV move.
    Returns (0.5, 0, 0, 0) as safe fallback on bad inputs.
    """
    T = dte / 365.0
    if T <= 0 or iv <= 0 or underlying_price <= 0 or strike <= 0:
        return (0.5 if option_type == "CALL" else -0.5), 0.0, 0.0, 0.0

    try:
        S, K, r, sigma = underlying_price, strike, risk_free_rate, iv
        sqrt_T = math.sqrt(T)
        d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * sqrt_T)
        d2 = d1 - sigma * sqrt_T

        pdf_d1 = _norm_pdf(d1)
        gamma = pdf_d1 / (S * sigma * sqrt_T)
        vega = S * pdf_d1 * sqrt_T / 100.0  # per 1% IV

        if option_type == "CALL":
            delta = _norm_cdf(d1)
            theta = (
                -(S * pdf_d1 * sigma) / (2 * sqrt_T)
                - r * K * math.exp(-r * T) * _norm_cdf(d2)
            ) / 365.0
        else:
            delta = _norm_cdf(d1) - 1.0
            theta = (
                -(S * pdf_d1 * sigma) / (2 * sqrt_T)
                + r * K * math.exp(-r * T) * _norm_cdf(-d2)
            ) / 365.0

        return delta, gamma, theta, vega
    except Exception:
        return (0.5 if option_type == "CALL" else -0.5), 0.0, 0.0, 0.0


def calculate_iv_percentile(current_iv: float, prices: List[float], window: int = 30) -> float:
    """
    Approximate IV percentile by ranking current IV against rolling 30-day
    historical volatility (annualised) computed from the last year of prices.
    Returns a value 0–100.
    """
    if len(prices) < window + 2 or current_iv <= 0:
        return 50.0

    log_returns = np.diff(np.log(np.array(prices, dtype=float)))
    hvs = [
        float(np.std(log_returns[i - window:i]) * math.sqrt(252))
        for i in range(window, len(log_returns) + 1)
    ]

    if not hvs:
        return 50.0

    min_hv, max_hv = min(hvs), max(hvs)
    if max_hv <= min_hv:
        return 50.0

    pct = (current_iv - min_hv) / (max_hv - min_hv) * 100.0
    return max(0.0, min(100.0, pct))


# ── Event risk ───────────────────────────────────────────────────────────────

def score_event_risk(
    dte: int,
    days_to_earnings: Optional[int],
    days_to_ex_dividend: Optional[int],
) -> tuple[float, str]:
    """
    Returns a score penalty (0 to -30) and a warning string when upcoming
    earnings or ex-dividend dates fall within the option's DTE window.
    Earnings within DTE is the biggest risk: IV will crush after the event.
    """
    warnings = []
    penalty = 0.0

    if days_to_earnings is not None and days_to_earnings <= dte:
        if days_to_earnings <= 1:
            penalty -= 30
            warnings.append(f"EARNINGS TOMORROW — extreme IV crush risk")
        elif days_to_earnings <= 5:
            penalty -= 20
            warnings.append(f"Earnings in {days_to_earnings}d — IV crush risk")
        elif days_to_earnings <= 14:
            penalty -= 10
            warnings.append(f"Earnings in {days_to_earnings}d — elevated IV")
        else:
            warnings.append(f"Earnings in {days_to_earnings}d")

    if days_to_ex_dividend is not None and days_to_ex_dividend <= dte:
        if days_to_ex_dividend <= 3:
            penalty -= 8
            warnings.append(f"Ex-dividend in {days_to_ex_dividend}d — call risk")
        else:
            warnings.append(f"Ex-div in {days_to_ex_dividend}d")

    signal = " | ".join(warnings) if warnings else ""
    return penalty, signal


# ── Score component calculators ───────────────────────────────────────────────

def score_technical(
    prices: List[float],
    volumes: List[float],
    option_type: str,  # "CALL" or "PUT"
    year_prices: Optional[List[float]] = None,
    spy_prices: Optional[List[float]] = None,
) -> tuple[float, str]:
    """
    Score 0–100 based on technical indicators of the underlying stock.
    When a year of prices (and SPY's) is provided, also scores cross-sectional
    relative strength vs SPY and 52-week-high proximity — the two most robust
    momentum factors. Returns (score, signal_description).
    """
    signals = []
    sub_scores = []

    sma_20 = calculate_sma(prices, 20)
    sma_50 = calculate_sma(prices, 50)
    current_price = prices[-1] if prices else None

    # RSI analysis — extreme readings are gated by the SMA-50 trend so an
    # oversold stock in a downtrend (falling knife) doesn't score as a buy
    in_downtrend = sma_50 is not None and current_price is not None and current_price < sma_50
    in_uptrend = sma_50 is not None and current_price is not None and current_price > sma_50

    rsi = calculate_rsi(prices)
    if rsi is not None:
        if option_type == "CALL":
            # For calls, oversold is bullish (buy opportunity)
            if rsi < 30:
                if in_downtrend:
                    sub_scores.append(60)
                    signals.append("RSI oversold in downtrend (caution)")
                else:
                    sub_scores.append(95)
                    signals.append("RSI oversold (strong buy)")
            elif rsi < 40:
                sub_scores.append(65 if in_downtrend else 80)
                signals.append("RSI approaching oversold")
            elif 40 <= rsi <= 60:
                sub_scores.append(60)
                signals.append("RSI neutral")
            elif rsi > 70:
                sub_scores.append(30)
                signals.append("RSI overbought (caution)")
            else:
                sub_scores.append(50)
        else:  # PUT
            # For puts, overbought is bullish (buy opportunity for puts)
            if rsi > 70:
                if in_uptrend:
                    sub_scores.append(60)
                    signals.append("RSI overbought in uptrend (caution)")
                else:
                    sub_scores.append(95)
                    signals.append("RSI overbought (put opportunity)")
            elif rsi > 60:
                sub_scores.append(65 if in_uptrend else 80)
                signals.append("RSI approaching overbought")
            elif 40 <= rsi <= 60:
                sub_scores.append(60)
                signals.append("RSI neutral")
            elif rsi < 30:
                sub_scores.append(30)
                signals.append("RSI oversold (avoid puts)")
            else:
                sub_scores.append(50)

    # SMA crossover analysis
    if sma_20 is not None and sma_50 is not None and current_price is not None:
        if option_type == "CALL":
            if current_price > sma_20 > sma_50:
                sub_scores.append(90)
                signals.append("Bullish SMA alignment")
            elif current_price > sma_20:
                sub_scores.append(70)
                signals.append("Price above SMA20")
            elif current_price < sma_20 < sma_50:
                sub_scores.append(25)
                signals.append("Bearish SMA alignment")
            else:
                sub_scores.append(50)
        else:  # PUT
            if current_price < sma_20 < sma_50:
                sub_scores.append(90)
                signals.append("Bearish SMA alignment (put)")
            elif current_price < sma_20:
                sub_scores.append(70)
                signals.append("Price below SMA20 (put)")
            elif current_price > sma_20 > sma_50:
                sub_scores.append(25)
                signals.append("Bullish alignment (avoid puts)")
            else:
                sub_scores.append(50)

    # Volume spike detection
    if volumes and len(volumes) >= 5:
        if detect_volume_spike(volumes, 2.0):
            sub_scores.append(85)
            signals.append("Strong volume spike")
        elif detect_volume_spike(volumes, 1.5):
            sub_scores.append(70)
            signals.append("Elevated volume")
        else:
            sub_scores.append(50)

    # Trend momentum (price change over last 5 periods)
    if len(prices) >= 6:
        momentum = (prices[-1] - prices[-6]) / prices[-6] * 100
        if option_type == "CALL":
            if momentum > 3:
                sub_scores.append(85)
                signals.append(f"Strong uptrend ({momentum:.1f}%)")
            elif momentum > 0:
                sub_scores.append(65)
                signals.append(f"Mild uptrend ({momentum:.1f}%)")
            else:
                sub_scores.append(40)
                signals.append(f"Downtrend ({momentum:.1f}%)")
        else:
            if momentum < -3:
                sub_scores.append(85)
                signals.append(f"Strong downtrend ({momentum:.1f}%)")
            elif momentum < 0:
                sub_scores.append(65)
                signals.append(f"Mild downtrend ({momentum:.1f}%)")
            else:
                sub_scores.append(40)
                signals.append(f"Uptrend ({momentum:.1f}%)")

    # Relative strength vs SPY (6-month) — cross-sectional momentum. Stocks
    # outperforming the index tend to keep outperforming.
    if (year_prices and spy_prices
            and len(year_prices) >= 127 and len(spy_prices) >= 127
            and year_prices[-126] > 0 and spy_prices[-126] > 0):
        stock_ret = (year_prices[-1] - year_prices[-126]) / year_prices[-126]
        spy_ret = (spy_prices[-1] - spy_prices[-126]) / spy_prices[-126]
        rs = (stock_ret - spy_ret) * 100
        if option_type == "CALL":
            if rs > 10:
                sub_scores.append(90)
                signals.append(f"Strong RS vs SPY (+{rs:.0f}%)")
            elif rs > 0:
                sub_scores.append(70)
                signals.append(f"Outperforming SPY (+{rs:.0f}%)")
            elif rs > -10:
                sub_scores.append(45)
            else:
                sub_scores.append(30)
                signals.append(f"Lagging SPY ({rs:.0f}%)")
        else:  # PUT — weak relative strength is the setup
            if rs < -10:
                sub_scores.append(90)
                signals.append(f"Weak vs SPY ({rs:.0f}%)")
            elif rs < 0:
                sub_scores.append(70)
                signals.append(f"Underperforming SPY ({rs:.0f}%)")
            elif rs < 10:
                sub_scores.append(45)
            else:
                sub_scores.append(30)
                signals.append(f"Strong RS ({rs:+.0f}%) — avoid puts")

    # 52-week-high proximity — stocks near their highs keep outperforming
    if year_prices and len(year_prices) >= 200:
        year_high = max(year_prices)
        if year_high > 0:
            pct_of_high = year_prices[-1] / year_high * 100
            if option_type == "CALL":
                if pct_of_high >= 95:
                    sub_scores.append(85)
                    signals.append(f"Near 52w high ({pct_of_high:.0f}%)")
                elif pct_of_high >= 85:
                    sub_scores.append(70)
                elif pct_of_high >= 70:
                    sub_scores.append(50)
                else:
                    sub_scores.append(35)
                    signals.append(f"Far below 52w high ({pct_of_high:.0f}%)")
            else:  # PUT
                if pct_of_high <= 70:
                    sub_scores.append(85)
                    signals.append(f"Deep drawdown ({pct_of_high:.0f}% of 52w high)")
                elif pct_of_high <= 85:
                    sub_scores.append(70)
                elif pct_of_high < 95:
                    sub_scores.append(50)
                else:
                    sub_scores.append(35)
                    signals.append(f"Near 52w high — avoid puts")

    score = float(np.mean(sub_scores)) if sub_scores else 50.0
    signal = " + ".join(signals[:3]) if signals else "No signals"
    return score, signal


def score_options_flow(
    iv: Optional[float],
    iv_percentile: Optional[float],
    bid: Optional[float],
    ask: Optional[float],
    open_interest: int,
    volume: int,
    delta: Optional[float],
    option_type: str,
    last_price: Optional[float] = None,
) -> tuple[float, str]:
    """
    Score 0–100 based on options-specific data.
    Returns (score, signal_description).
    """
    signals = []
    sub_scores = []

    # IV Percentile — lower is better for buying (cheap options)
    if iv_percentile is not None:
        if iv_percentile < 20:
            sub_scores.append(95)
            signals.append("Very low IV (cheap entry)")
        elif iv_percentile < 35:
            sub_scores.append(80)
            signals.append("Low IV percentile")
        elif iv_percentile < 50:
            sub_scores.append(65)
            signals.append("Moderate IV")
        elif iv_percentile < 75:
            sub_scores.append(45)
            signals.append("Elevated IV")
        else:
            sub_scores.append(25)
            signals.append("High IV (expensive)")

    # Bid-Ask spread tightness
    if bid is not None and ask is not None and ask > 0:
        mid = (bid + ask) / 2
        if mid > 0:
            spread_pct = (ask - bid) / mid * 100
            if spread_pct < 3:
                sub_scores.append(90)
                signals.append("Tight bid-ask spread")
            elif spread_pct < 8:
                sub_scores.append(70)
                signals.append("Moderate spread")
            elif spread_pct < 15:
                sub_scores.append(50)
                signals.append("Wide spread")
            else:
                sub_scores.append(25)
                signals.append("Very wide spread (illiquid)")

    # Unusual activity — volume vs open interest
    if open_interest > 0 and volume > 0:
        vol_oi_ratio = volume / open_interest
        if vol_oi_ratio > 3.0:
            sub_scores.append(95)
            signals.append("Unusual activity detected")
        elif vol_oi_ratio > 1.0:
            sub_scores.append(80)
            signals.append("High volume/OI ratio")
        elif vol_oi_ratio > 0.3:
            sub_scores.append(60)
            signals.append("Normal activity")
        else:
            sub_scores.append(40)
    elif volume > 100:
        sub_scores.append(55)
    else:
        sub_scores.append(30)

    # Aggressor proxy — last trade near the ask suggests buyers lifting offers,
    # near the bid suggests sellers hitting bids. Rough, but adds directional
    # context that raw volume/OI can't.
    if (last_price and bid is not None and ask is not None
            and ask > bid and bid > 0 and volume > 50):
        position = (last_price - bid) / (ask - bid)
        if position >= 0.65:
            sub_scores.append(75)
            signals.append("Flow near ask (buy pressure)")
        elif position <= 0.35:
            sub_scores.append(45)
            signals.append("Flow near bid (sell pressure)")

    # Delta sweet spot (0.30–0.50 for buying — good risk/reward balance)
    if delta is not None:
        abs_delta = abs(delta)
        if 0.30 <= abs_delta <= 0.50:
            sub_scores.append(90)
            signals.append(f"Optimal delta ({abs_delta:.2f})")
        elif 0.20 <= abs_delta < 0.30 or 0.50 < abs_delta <= 0.60:
            sub_scores.append(70)
            signals.append(f"Good delta ({abs_delta:.2f})")
        elif abs_delta > 0.70:
            sub_scores.append(50)
            signals.append(f"Deep ITM ({abs_delta:.2f})")
        elif abs_delta < 0.15:
            sub_scores.append(30)
            signals.append(f"Far OTM ({abs_delta:.2f})")
        else:
            sub_scores.append(55)

    # Open interest (liquidity)
    if open_interest > 5000:
        sub_scores.append(90)
    elif open_interest > 1000:
        sub_scores.append(75)
    elif open_interest > 500:
        sub_scores.append(60)
    elif open_interest > 100:
        sub_scores.append(45)
    else:
        sub_scores.append(25)
        signals.append("Low liquidity")

    score = float(np.mean(sub_scores)) if sub_scores else 50.0
    signal = " + ".join(signals[:3]) if signals else "No flow signals"
    return score, signal


def score_risk_reward(
    premium: Optional[float],
    dte: int,
    open_interest: int,
    underlying_price: Optional[float],
    strike: Optional[float],
    option_type: str,
) -> tuple[float, str]:
    """
    Score 0–100 based on risk/reward characteristics.
    Returns (score, signal_description).
    """
    signals = []
    sub_scores = []

    # Premium affordability relative to underlying
    if premium is not None and underlying_price and underlying_price > 0:
        premium_pct = (premium / underlying_price) * 100
        if premium_pct < 1.0:
            sub_scores.append(85)
            signals.append("Low cost entry")
        elif premium_pct < 3.0:
            sub_scores.append(70)
            signals.append("Moderate cost")
        elif premium_pct < 5.0:
            sub_scores.append(55)
        else:
            sub_scores.append(35)
            signals.append("Expensive premium")

    # DTE — sweet spot is 14–45 days for directional trades
    if dte <= 3:
        sub_scores.append(30)
        signals.append("Very short DTE (high theta risk)")
    elif 4 <= dte <= 7:
        sub_scores.append(50)
        signals.append("Weekly option")
    elif 14 <= dte <= 45:
        sub_scores.append(90)
        signals.append(f"Optimal DTE ({dte}d)")
    elif 7 < dte < 14:
        sub_scores.append(65)
        signals.append(f"Short-term ({dte}d)")
    elif 45 < dte <= 90:
        sub_scores.append(70)
        signals.append(f"Medium-term ({dte}d)")
    else:
        sub_scores.append(50)
        signals.append(f"Long-dated ({dte}d)")

    # Moneyness — slightly OTM is best for directional
    if strike and underlying_price and underlying_price > 0:
        if option_type == "CALL":
            moneyness = (strike - underlying_price) / underlying_price * 100
            if 0 < moneyness <= 3:
                sub_scores.append(90)
                signals.append("Slightly OTM (sweet spot)")
            elif -3 <= moneyness <= 0:
                sub_scores.append(80)
                signals.append("Slightly ITM")
            elif 3 < moneyness <= 7:
                sub_scores.append(65)
                signals.append("Moderately OTM")
            elif moneyness > 10:
                sub_scores.append(30)
                signals.append("Far OTM (lottery)")
            else:
                sub_scores.append(55)
        else:  # PUT
            moneyness = (underlying_price - strike) / underlying_price * 100
            if 0 < moneyness <= 3:
                sub_scores.append(90)
                signals.append("Slightly OTM put (sweet spot)")
            elif -3 <= moneyness <= 0:
                sub_scores.append(80)
                signals.append("Slightly ITM put")
            elif 3 < moneyness <= 7:
                sub_scores.append(65)
                signals.append("Moderately OTM put")
            elif moneyness > 10:
                sub_scores.append(30)
                signals.append("Far OTM put (lottery)")
            else:
                sub_scores.append(55)

    # Liquidity check
    if open_interest >= 1000:
        sub_scores.append(85)
    elif open_interest >= 500:
        sub_scores.append(70)
    elif open_interest >= 100:
        sub_scores.append(50)
    else:
        sub_scores.append(25)
        signals.append("Poor liquidity")

    score = float(np.mean(sub_scores)) if sub_scores else 50.0
    signal = " + ".join(signals[:3]) if signals else "No risk signals"
    return score, signal


# ── Composite scorer ──────────────────────────────────────────────────────────

@dataclass
class ScoredOption:
    """A fully scored option contract ready for the frontend."""
    ticker: str
    underlying_price: float
    option_type: str
    strike: float
    expiry: str
    dte: int
    premium: float
    bid: float
    ask: float
    iv: float
    iv_percentile: float
    delta: float
    gamma: float
    theta: float
    vega: float
    open_interest: int
    volume: int
    score: float
    grade: str
    signal: str
    event_warning: str = ""
    pop: float = 0.0           # Probability of Profit (0-1), closed-form Black-Scholes
    breakeven: float = 0.0     # Breakeven stock price at expiry
    ev: float = 0.0            # Expected profit at expiry per share (fair value edge)
    breakdown: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def calc_pop(
    underlying_price: float,
    option_type: str,
    strike: float,
    dte: int,
    premium: float,
    iv: float,
) -> tuple[float, float]:
    """
    Closed-form Black-Scholes Probability of Profit for a long single option:
    the risk-neutral probability the stock finishes past breakeven at expiry.
    Returns (pop, breakeven). Falls back to (0.0, 0.0) on bad inputs.
    """
    if dte <= 0 or iv <= 0 or underlying_price <= 0 or strike <= 0 or premium <= 0:
        return 0.0, 0.0
    is_call = option_type.upper() == "CALL"
    breakeven = strike + premium if is_call else strike - premium
    if breakeven <= 0:
        # Put breakeven at/below zero: the stock can't fall far enough to profit
        return 0.0, 0.0
    try:
        T = dte / 365.0
        sqrt_T = math.sqrt(T)
        d2 = (
            math.log(underlying_price / breakeven)
            + (RISK_FREE_RATE - 0.5 * iv ** 2) * T
        ) / (iv * sqrt_T)
        pop = _norm_cdf(d2) if is_call else _norm_cdf(-d2)
        return round(pop, 4), round(breakeven, 2)
    except Exception:
        return 0.0, 0.0


def calc_ev(
    underlying_price: float,
    option_type: str,
    strike: float,
    dte: int,
    premium: float,
    iv: float,
) -> float:
    """
    Expected profit at expiry per share under the risk-neutral lognormal model:
    E[payoff] - premium. Positive means the premium is below theoretical value
    (an edge for the buyer); negative means you're paying above fair value.
    """
    if dte <= 0 or iv <= 0 or underlying_price <= 0 or strike <= 0 or premium <= 0:
        return 0.0
    try:
        T = dte / 365.0
        sqrt_T = math.sqrt(T)
        S, K, r = underlying_price, strike, RISK_FREE_RATE
        d1 = (math.log(S / K) + (r + 0.5 * iv ** 2) * T) / (iv * sqrt_T)
        d2 = d1 - iv * sqrt_T
        growth = math.exp(r * T)
        if option_type.upper() == "CALL":
            expected_payoff = S * growth * _norm_cdf(d1) - K * _norm_cdf(d2)
        else:
            expected_payoff = K * _norm_cdf(-d2) - S * growth * _norm_cdf(-d1)
        return round(expected_payoff - premium, 2)
    except Exception:
        return 0.0


def calculate_iv_rank(current_iv: float, iv_history: List[float]) -> Optional[float]:
    """
    True IV rank (0-100) from recorded ATM IV history. Returns None when there
    isn't enough history yet, so callers can fall back to the HV proxy.
    """
    if current_iv <= 0 or not iv_history or len(iv_history) < 20:
        return None
    lo, hi = min(iv_history), max(iv_history)
    if hi <= lo:
        return None
    return max(0.0, min(100.0, (current_iv - lo) / (hi - lo) * 100.0))


def get_payoff_curve(
    underlying_price: float,
    option_type: str,
    strike: float,
    dte: int,
    premium: float,
    iv: float,
) -> dict:
    """
    Return the full P&L payoff curve from optionlab for charting.
    Returns {"prices": [...], "profits": [...], "breakeven": float, "pop": float}
    """
    if not _OPTIONLAB_AVAILABLE or dte <= 0 or iv <= 0 or underlying_price <= 0:
        return {}
    try:
        today = date.today()
        target = today + timedelta(days=dte)
        min_stock = round(underlying_price * 0.60, 2)
        max_stock = round(underlying_price * 1.40, 2)
        inputs = OLInputs(
            stock_price=float(underlying_price),
            volatility=float(iv),
            interest_rate=RISK_FREE_RATE,
            dividend_yield=0.0,
            start_date=today,
            target_date=target,
            strategy=[{
                "type": option_type.lower(),
                "strike": float(strike),
                "premium": float(max(premium, 0.01)),
                "n": 1,
                "action": "buy",
            }],
            min_stock=min_stock,
            max_stock=max_stock,
        )
        out = run_strategy(inputs)
        # Downsample 8001 points to ~200 for lightweight JSON
        prices = out.data.stock_price_array
        profits = out.data.strategy_profit
        step = max(1, len(prices) // 200)
        breakeven = 0.0
        if out.profit_ranges:
            # A long call profits ABOVE breakeven (range lower bound); a long
            # put profits BELOW breakeven (range upper bound).
            first_range = out.profit_ranges[0]
            if option_type.upper() == "PUT":
                breakeven = round(float(first_range[1]), 2)
            else:
                breakeven = round(float(first_range[0]), 2)
        return {
            "prices": [round(float(p), 2) for p in prices[::step]],
            "profits": [round(float(p), 2) for p in profits[::step]],
            "breakeven": breakeven,
            "pop": round(float(out.probability_of_profit), 4),
            "max_profit": round(float(out.maximum_return_in_the_domain), 2),
            "max_loss": round(float(out.minimum_return_in_the_domain), 2),
        }
    except Exception:
        return {}


def score_option(
    ticker: str,
    underlying_price: float,
    option_type: str,
    strike: float,
    expiry: str,
    dte: int,
    premium: float,
    bid: float,
    ask: float,
    iv: float,
    iv_percentile: float,
    delta: float,
    gamma: float,
    theta: float,
    vega: float,
    open_interest: int,
    volume: int,
    prices: List[float],
    volumes: List[float],
    days_to_earnings: Optional[int] = None,
    days_to_ex_dividend: Optional[int] = None,
    last_price: Optional[float] = None,
    year_prices: Optional[List[float]] = None,
    spy_prices: Optional[List[float]] = None,
    market_regime: Optional[str] = None,  # "bullish" | "bearish" | None
) -> ScoredOption:
    """
    Score a single option contract using all three factor categories plus event risk.
    Returns a ScoredOption with composite score, grade, signal, and event warning.
    """
    # Calculate component scores
    tech_score, tech_signal = score_technical(
        prices, volumes, option_type,
        year_prices=year_prices, spy_prices=spy_prices,
    )
    flow_score, flow_signal = score_options_flow(
        iv, iv_percentile, bid, ask, open_interest, volume, delta, option_type,
        last_price=last_price,
    )
    rr_score, rr_signal = score_risk_reward(
        premium, dte, open_interest, underlying_price, strike, option_type
    )
    event_penalty, event_warning = score_event_risk(dte, days_to_earnings, days_to_ex_dividend)

    # Weighted composite then apply event penalty (floored at 0)
    composite = (
        tech_score * 0.35 +
        flow_score * 0.45 +
        rr_score * 0.20
    )
    composite = max(0.0, composite + event_penalty)

    # Market regime filter — don't fight the tape. Penalize contracts that bet
    # against the broad market trend (SPY vs its 200-day SMA), nudge up aligned ones.
    regime_note = ""
    if market_regime == "bearish" and option_type == "CALL":
        composite = max(0.0, composite - 10)
        regime_note = "Bear regime headwind (SPY < 200d)"
    elif market_regime == "bullish" and option_type == "PUT":
        composite = max(0.0, composite - 10)
        regime_note = "Bull regime headwind (SPY > 200d)"
    elif market_regime == "bearish" and option_type == "PUT":
        composite = min(100.0, composite + 5)
    elif market_regime == "bullish" and option_type == "CALL":
        composite = min(100.0, composite + 5)

    # Probability of Profit and expected value (closed-form Black-Scholes)
    pop, breakeven = calc_pop(underlying_price, option_type, strike, dte, premium, iv)
    ev = calc_ev(underlying_price, option_type, strike, dte, premium, iv)

    # Combine top signals
    all_signals = []
    if regime_note:
        all_signals.append(regime_note)
    for s in [tech_signal, flow_signal, rr_signal]:
        parts = s.split(" + ")
        all_signals.extend(parts)
    combined_signal = " + ".join(all_signals[:3])

    return ScoredOption(
        ticker=ticker,
        underlying_price=round(underlying_price, 2),
        option_type=option_type,
        strike=round(strike, 2),
        expiry=expiry,
        dte=dte,
        premium=round(premium, 2),
        bid=round(bid, 2),
        ask=round(ask, 2),
        iv=round(iv, 4),
        iv_percentile=round(iv_percentile, 1),
        delta=round(delta, 4),
        gamma=round(gamma, 4),
        theta=round(theta, 4),
        vega=round(vega, 4),
        open_interest=open_interest,
        volume=volume,
        score=round(composite, 1),
        grade=score_to_grade(composite),
        signal=combined_signal,
        event_warning=event_warning,
        pop=pop,
        breakeven=breakeven,
        ev=ev,
        breakdown={
            "technical": round(tech_score, 1),
            "options_flow": round(flow_score, 1),
            "risk_reward": round(rr_score, 1),
        },
    )


# ══════════════════════════════════════════════════════════════════════════════
# CALENDAR SPREAD SCORING
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class ScoredCalendarSpread:
    """A fully scored calendar spread opportunity."""
    ticker: str
    underlying_price: float
    option_type: str  # CALL or PUT
    strike: float
    # Front (short) leg — near-term expiration
    front_expiry: str
    front_dte: int
    front_premium: float
    front_bid: float
    front_ask: float
    front_iv: float
    front_delta: float
    front_theta: float
    front_oi: int
    front_volume: int
    # Back (long) leg — far-term expiration
    back_expiry: str
    back_dte: int
    back_premium: float
    back_bid: float
    back_ask: float
    back_iv: float
    back_delta: float
    back_theta: float
    back_oi: int
    back_volume: int
    # Spread metrics
    net_debit: float
    iv_skew: float  # front_iv - back_iv (positive = favorable)
    theta_advantage: float  # front_theta - back_theta (net theta earned)
    dte_gap: int  # back_dte - front_dte
    # Scoring
    score: float
    grade: str
    signal: str
    breakdown: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def score_iv_term_structure(
    front_iv: float,
    back_iv: float,
) -> tuple[float, str]:
    """
    Score 0–100 based on IV term structure.
    Calendar spreads profit when front IV >= back IV (selling expensive, buying cheap).
    Weight: 40%
    """
    if front_iv <= 0 or back_iv <= 0:
        return 50.0, "IV data unavailable"

    iv_ratio = front_iv / back_iv
    iv_diff_pct = (front_iv - back_iv) / back_iv * 100

    if iv_ratio >= 1.15:
        return 95.0, f"Strong IV skew ({iv_diff_pct:+.1f}%)"
    elif iv_ratio >= 1.08:
        return 85.0, f"Good IV skew ({iv_diff_pct:+.1f}%)"
    elif iv_ratio >= 1.02:
        return 75.0, f"Mild IV skew ({iv_diff_pct:+.1f}%)"
    elif iv_ratio >= 0.98:
        return 60.0, f"Flat IV term ({iv_diff_pct:+.1f}%)"
    elif iv_ratio >= 0.92:
        return 40.0, f"Inverted skew ({iv_diff_pct:+.1f}%)"
    else:
        return 25.0, f"Strong inversion ({iv_diff_pct:+.1f}%)"


def score_strike_proximity(
    strike: float,
    underlying_price: float,
) -> tuple[float, str]:
    """
    Score 0–100 based on how close strike is to current price.
    Calendar spreads have max profit when underlying is at the strike at front expiry.
    Weight: 25%
    """
    if underlying_price <= 0:
        return 50.0, "No price data"

    distance_pct = abs(strike - underlying_price) / underlying_price * 100

    if distance_pct <= 1.0:
        return 95.0, f"ATM ({distance_pct:.1f}% away)"
    elif distance_pct <= 2.5:
        return 85.0, f"Near ATM ({distance_pct:.1f}%)"
    elif distance_pct <= 5.0:
        return 70.0, f"Slightly OTM ({distance_pct:.1f}%)"
    elif distance_pct <= 8.0:
        return 50.0, f"Moderately OTM ({distance_pct:.1f}%)"
    elif distance_pct <= 12.0:
        return 35.0, f"OTM ({distance_pct:.1f}%)"
    else:
        return 15.0, f"Far OTM ({distance_pct:.1f}%)"


def score_dte_structure(
    front_dte: int,
    back_dte: int,
) -> tuple[float, str]:
    """
    Score 0–100 based on DTE gap and front leg timing.
    Ideal: front leg 14–30 DTE, gap 14–45 days.
    Weight: 15%
    """
    dte_gap = back_dte - front_dte
    sub_scores = []
    signals = []

    # Front leg timing — sweet spot is 14–30 DTE for theta acceleration
    if 14 <= front_dte <= 30:
        sub_scores.append(90)
        signals.append(f"Optimal front DTE ({front_dte}d)")
    elif 7 <= front_dte < 14:
        sub_scores.append(70)
        signals.append(f"Short front ({front_dte}d)")
    elif 30 < front_dte <= 45:
        sub_scores.append(70)
        signals.append(f"Medium front ({front_dte}d)")
    elif front_dte < 7:
        sub_scores.append(40)
        signals.append(f"Very short front ({front_dte}d)")
    else:
        sub_scores.append(50)
        signals.append(f"Long front ({front_dte}d)")

    # DTE gap — ideal is 14–45 days between legs
    if 14 <= dte_gap <= 45:
        sub_scores.append(90)
        signals.append(f"Ideal gap ({dte_gap}d)")
    elif 7 <= dte_gap < 14:
        sub_scores.append(65)
        signals.append(f"Narrow gap ({dte_gap}d)")
    elif 45 < dte_gap <= 90:
        sub_scores.append(65)
        signals.append(f"Wide gap ({dte_gap}d)")
    elif dte_gap > 90:
        sub_scores.append(40)
        signals.append(f"Very wide gap ({dte_gap}d)")
    else:
        sub_scores.append(30)
        signals.append(f"Too narrow ({dte_gap}d)")

    score = float(np.mean(sub_scores)) if sub_scores else 50.0
    return score, " + ".join(signals)


def score_calendar_cost(
    net_debit: float,
    underlying_price: float,
    front_premium: float,
) -> tuple[float, str]:
    """
    Score 0–100 based on cost efficiency.
    Lower net debit relative to front premium = better risk/reward.
    Weight: 10%
    """
    if net_debit <= 0:
        return 85.0, "Net credit (rare)"

    if underlying_price <= 0:
        return 50.0, "No price data"

    # Net debit as % of underlying
    cost_pct = net_debit / underlying_price * 100

    # Ratio: how much of back premium is offset by front premium
    if front_premium > 0 and net_debit > 0:
        offset_ratio = front_premium / (net_debit + front_premium)
    else:
        offset_ratio = 0

    if cost_pct < 1.0 and offset_ratio > 0.4:
        return 90.0, f"Low cost ({cost_pct:.1f}%, {offset_ratio:.0%} offset)"
    elif cost_pct < 2.0:
        return 75.0, f"Moderate cost ({cost_pct:.1f}%)"
    elif cost_pct < 4.0:
        return 55.0, f"Higher cost ({cost_pct:.1f}%)"
    else:
        return 35.0, f"Expensive ({cost_pct:.1f}%)"


def score_calendar_liquidity(
    front_oi: int,
    back_oi: int,
    front_bid: float,
    front_ask: float,
    back_bid: float,
    back_ask: float,
) -> tuple[float, str]:
    """
    Score 0–100 based on combined liquidity of both legs.
    Weight: 10%
    """
    sub_scores = []
    signals = []

    # Combined open interest
    min_oi = min(front_oi, back_oi)
    if min_oi >= 1000:
        sub_scores.append(90)
    elif min_oi >= 500:
        sub_scores.append(75)
    elif min_oi >= 100:
        sub_scores.append(55)
    elif min_oi >= 25:
        sub_scores.append(35)
    else:
        sub_scores.append(15)
        signals.append("Low OI")

    # Combined spread tightness
    spreads = []
    for bid, ask, label in [(front_bid, front_ask, "front"), (back_bid, back_ask, "back")]:
        if bid and ask and ask > 0:
            mid = (bid + ask) / 2
            if mid > 0:
                spreads.append((ask - bid) / mid * 100)

    if spreads:
        avg_spread = np.mean(spreads)
        if avg_spread < 5:
            sub_scores.append(90)
            signals.append("Tight spreads")
        elif avg_spread < 10:
            sub_scores.append(70)
        elif avg_spread < 20:
            sub_scores.append(45)
            signals.append("Wide spreads")
        else:
            sub_scores.append(20)
            signals.append("Very wide spreads")

    score = float(np.mean(sub_scores)) if sub_scores else 50.0
    signal = " + ".join(signals) if signals else "Adequate liquidity"
    return score, signal


def score_calendar_spread(
    ticker: str,
    underlying_price: float,
    option_type: str,
    strike: float,
    front_expiry: str,
    front_dte: int,
    front_premium: float,
    front_bid: float,
    front_ask: float,
    front_iv: float,
    front_delta: float,
    front_theta: float,
    front_oi: int,
    front_volume: int,
    back_expiry: str,
    back_dte: int,
    back_premium: float,
    back_bid: float,
    back_ask: float,
    back_iv: float,
    back_delta: float,
    back_theta: float,
    back_oi: int,
    back_volume: int,
) -> ScoredCalendarSpread:
    """
    Score a calendar spread opportunity.
    Calendar spread = Sell front-month option + Buy back-month option at same strike.
    """
    # Net debit = back premium - front premium (what you pay to enter)
    net_debit = back_premium - front_premium

    # IV skew = front IV - back IV (positive = favorable for selling front)
    iv_skew = front_iv - back_iv

    # Theta advantage = |front_theta| - |back_theta| (net theta decay captured)
    theta_advantage = abs(front_theta) - abs(back_theta)

    dte_gap = back_dte - front_dte

    # Score each component
    iv_score, iv_signal = score_iv_term_structure(front_iv, back_iv)
    prox_score, prox_signal = score_strike_proximity(strike, underlying_price)
    dte_score, dte_signal = score_dte_structure(front_dte, back_dte)
    cost_score, cost_signal = score_calendar_cost(net_debit, underlying_price, front_premium)
    liq_score, liq_signal = score_calendar_liquidity(
        front_oi, back_oi, front_bid, front_ask, back_bid, back_ask
    )

    # Weighted composite
    composite = (
        iv_score * 0.40 +
        prox_score * 0.25 +
        dte_score * 0.15 +
        cost_score * 0.10 +
        liq_score * 0.10
    )

    # Combine signals
    all_signals = []
    for s in [iv_signal, prox_signal, dte_signal]:
        parts = s.split(" + ")
        all_signals.extend(parts)
    combined_signal = " + ".join(all_signals[:3])

    return ScoredCalendarSpread(
        ticker=ticker,
        underlying_price=round(underlying_price, 2),
        option_type=option_type,
        strike=round(strike, 2),
        front_expiry=front_expiry,
        front_dte=front_dte,
        front_premium=round(front_premium, 2),
        front_bid=round(front_bid, 2),
        front_ask=round(front_ask, 2),
        front_iv=round(front_iv, 4),
        front_delta=round(front_delta, 4),
        front_theta=round(front_theta, 4),
        front_oi=front_oi,
        front_volume=front_volume,
        back_expiry=back_expiry,
        back_dte=back_dte,
        back_premium=round(back_premium, 2),
        back_bid=round(back_bid, 2),
        back_ask=round(back_ask, 2),
        back_iv=round(back_iv, 4),
        back_delta=round(back_delta, 4),
        back_theta=round(back_theta, 4),
        back_oi=back_oi,
        back_volume=back_volume,
        net_debit=round(net_debit, 2),
        iv_skew=round(iv_skew, 4),
        theta_advantage=round(theta_advantage, 4),
        dte_gap=dte_gap,
        score=round(composite, 1),
        grade=score_to_grade(composite),
        signal=combined_signal,
        breakdown={
            "iv_term_structure": round(iv_score, 1),
            "strike_proximity": round(prox_score, 1),
            "dte_structure": round(dte_score, 1),
            "cost_efficiency": round(cost_score, 1),
            "liquidity": round(liq_score, 1),
        },
    )

@dataclass
class StockRating:
    ticker: str
    price: float
    score: float
    grade: str
    rsi: Optional[float]
    sma_20: Optional[float]
    sma_50: Optional[float]
    trend: str
    options_bias: str
    signals: List[str]

    def to_dict(self) -> dict:
        return asdict(self)

def rate_stock_technical(ticker: str, prices: List[float], volumes: List[float]) -> StockRating:
    if not prices:
        return StockRating(ticker, 0.0, 0, "F", None, None, None, "Unknown", "Unknown", [])
    
    price = prices[-1]
    rsi = calculate_rsi(prices)
    sma_20 = calculate_sma(prices, 20)
    sma_50 = calculate_sma(prices, 50)
    
    score = 50.0
    signals = []
    trend = "Neutral"

    # RSI
    if rsi is not None:
        if rsi < 30:
            score += 25
            signals.append(f"Strongly Oversold (RSI: {rsi:.1f})")
            trend = "Bullish Reversal"
        elif rsi < 40:
            score += 15
            signals.append(f"Oversold (RSI: {rsi:.1f})")
        elif rsi > 70:
            score -= 25
            signals.append(f"Strongly Overbought (RSI: {rsi:.1f})")
            trend = "Bearish Reversal"
        elif rsi > 60:
            score -= 10
            signals.append(f"Overbought (RSI: {rsi:.1f})")
        else:
            score += 5
            signals.append(f"Neutral Momentum (RSI: {rsi:.1f})")

    # Moving Averages
    if sma_20 and sma_50:
        if price > sma_20 and sma_20 > sma_50:
            score += 25
            signals.append("Strong Uptrend (Price > SMA20 > SMA50)")
            if trend == "Neutral": trend = "Strong Uptrend"
        elif price > sma_20:
            score += 10
            signals.append("Uptrend (Price > SMA20)")
            if trend == "Neutral": trend = "Uptrend"
        elif price < sma_20 and sma_20 < sma_50:
            score -= 20
            signals.append("Strong Downtrend (Price < SMA20 < SMA50)")
            if trend == "Neutral": trend = "Strong Downtrend"
        elif price < sma_20:
            score -= 10
            signals.append("Downtrend (Price < SMA20)")
            if trend == "Neutral": trend = "Downtrend"

    # Volume Spike
    if detect_volume_spike(volumes):
        score += 10
        signals.append("Recent Volume Spike Detected")

    # Normalize score to 0-100
    score = max(0.0, min(100.0, score))
    
    # Determine Options Bias
    options_bias = "NEUTRAL"
    if score >= 65:
        options_bias = "CALL (Bullish Bias)"
    elif score <= 35:
        options_bias = "PUT (Bearish Bias)"
    elif "Uptrend" in trend or "Bullish" in trend:
        options_bias = "LEAN CALL"
    elif "Downtrend" in trend or "Bearish" in trend:
        options_bias = "LEAN PUT"
    
    return StockRating(
        ticker=ticker,
        price=price,
        score=score,
        grade=score_to_grade(score),
        rsi=rsi,
        sma_20=sma_20,
        sma_50=sma_50,
        trend=trend,
        options_bias=options_bias,
        signals=signals
    )

