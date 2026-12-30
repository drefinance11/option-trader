#ref: https://ithy.com/article/options-data-script-4o6v6ygi

#LAST UPDATE: 1-MAR-2026
#AUTHOR: DUANE RINEHART

# DUANE ADDITIONS:
# - IV CALCULATION (Weighted Average of the Exchange-Provided IVs for the strikes closest to the money (ATM); like WeBull)
# - EXPECTED MOVE CALCULATION BY EXPIRATION
# - TIMESTAMP FOR UPDATE STORED IN UTC (DISPLAY IN LOCAL TIMEZONE IN FRONTEND)


import os
import sys
import argparse
import numpy as np
import pandas as pd
from datetime import datetime, timezone
import yfinance as yf


def get_api_configuration() -> dict:
    """Return non-sensitive API configuration status."""
    username = os.getenv('WEBULL_USERNAME', '').strip()
    password_configured = bool(os.getenv('WEBULL_PASSWORD', '').strip())
    return {
        'provider': 'Yahoo Finance (yfinance)',
        'yfinance_configured': True,
        'webull_username': username,
        'webull_password_configured': password_configured,
    }


def save_api_configuration(username: str = '', password: str = '') -> None:
    """Save Webull credentials to the project's .env file."""
    values = {}
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, 'r', encoding='utf-8') as env_file:
            for line in env_file:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    values[key.strip()] = value.strip()

    if username:
        values['WEBULL_USERNAME'] = username
    if password:
        values['WEBULL_PASSWORD'] = password

    with open(ENV_FILE, 'w', encoding='utf-8') as env_file:
        for key, value in values.items():
            env_file.write(f'{key}={value}\n')

    if username:
        os.environ['WEBULL_USERNAME'] = username
    if password:
        os.environ['WEBULL_PASSWORD'] = password


# --- DJANGO SETUP ---
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(BASE_DIR)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'option_trader.settings')

ENV_FILE = os.path.join(BASE_DIR, '.env')

import django
django.setup()

from django.utils import timezone
from django.conf import settings
from options.models import ExpirySummary

# Ensure we are hitting the correct SQLite file
settings.DATABASES['default']['NAME'] = os.path.join(BASE_DIR, 'db.sqlite3')

##############################################


def _safe_series_mean(s: pd.Series) -> float:
    """Mean ignoring NaNs; returns np.nan if all NaN."""
    if s is None or len(s) == 0:
        return np.nan
    return pd.to_numeric(s, errors="coerce").mean()

def _nearest_strike_indices(df: pd.DataFrame, spot: float, n: int = 2):
    """Return the index positions of the n strikes closest to spot."""
    if df.empty:
        return []
    if "strike" not in df.columns:
        return []
    return (df["strike"] - spot).abs().sort_values().index[:n].tolist()

def _distance_weights(strikes: pd.Series, spot: float, epsilon: float = 1e-9):
    """Weights inversely proportional to distance from spot (closer => heavier)."""
    d = (strikes - spot).abs().astype(float) + epsilon
    w = 1.0 / d
    return (w / w.sum()).values


def normalize_iv_decimal(values: pd.Series) -> pd.Series:
    """Normalize yfinance IV values into decimal form.

    yfinance normally returns decimals such as 0.625, but for some ticker
    providers it returns percentage values such as 5.125 or 308.72.
    """
    iv = pd.to_numeric(values, errors="coerce")
    iv = iv.where(iv <= 3.0, iv / 100.0)
    return iv


def calculate_historical_volatility(ticker_symbol: str,
                                    period: str = "1y",
                                    trading_days: int = 252) -> float:
    """Return annualized close-to-close historical volatility as a percentage."""
    history = yf.Ticker(ticker_symbol).history(period=period, auto_adjust=True)
    if history.empty or "Close" not in history.columns:
        return np.nan

    closes = pd.to_numeric(history["Close"], errors="coerce").dropna()
    if len(closes) < 2:
        return np.nan

    log_returns = np.log(closes / closes.shift(1)).dropna()
    if len(log_returns) < 2:
        return np.nan

    annualized_volatility = log_returns.std(ddof=1) * np.sqrt(trading_days)
    return float(annualized_volatility * 100.0) if np.isfinite(annualized_volatility) else np.nan

def compute_atm_iv_snapshot(calls: pd.DataFrame,
                            puts: pd.DataFrame,
                            spot: float,
                            n_each_side: int = 2,
                            use_weights: bool = True) -> float:
    """
    Approximate 'Webull-style' IV: use exchange-provided IVs for the n closest
    strikes per side (calls and puts), optionally weighted by distance to spot.
    Returns a single ATM IV snapshot (decimal), or np.nan if not available.
    """
    # Ensure numeric strikes
    for df in (calls, puts):
        if not df.empty and "strike" in df.columns:
            df["strike"] = pd.to_numeric(df["strike"], errors="coerce")

    idx_c = _nearest_strike_indices(calls, spot, n=n_each_side)
    idx_p = _nearest_strike_indices(puts,  spot, n=n_each_side)

    atm_calls = calls.loc[idx_c] if len(idx_c) else pd.DataFrame(columns=calls.columns)
    atm_puts  = puts.loc[idx_p]  if len(idx_p)  else pd.DataFrame(columns=puts.columns)

    col = "impliedVolatility"
    call_ivs = normalize_iv_decimal(atm_calls.get(col, pd.Series([], dtype=float)))
    put_ivs = normalize_iv_decimal(atm_puts.get(col, pd.Series([], dtype=float)))

    # Filter obvious junk
    call_ivs = call_ivs[call_ivs > 0.001]
    put_ivs  = put_ivs[ put_ivs > 0.001]

    if call_ivs.empty and put_ivs.empty:
        return np.nan

    if use_weights:
        w_c = _distance_weights(atm_calls.loc[call_ivs.index, "strike"], spot) if not call_ivs.empty else np.array([])
        w_p = _distance_weights(atm_puts.loc[ put_ivs.index, "strike"],  spot) if not put_ivs.empty else np.array([])
        c_bar = np.average(call_ivs.values, weights=w_c) if call_ivs.size else np.nan
        p_bar = np.average(put_ivs.values,  weights=w_p) if put_ivs.size else np.nan
    else:
        c_bar = call_ivs.mean() if call_ivs.size else np.nan
        p_bar = put_ivs.mean()  if put_ivs.size  else np.nan

    if np.isnan(c_bar) and np.isnan(p_bar):
        return np.nan
    if np.isnan(c_bar):
        return float(p_bar)
    if np.isnan(p_bar):
        return float(c_bar)
    return float((c_bar + p_bar) / 2.0)

def compute_chain_skew_otm(calls: pd.DataFrame, puts: pd.DataFrame, spot: float) -> float:
    """Calculate OTM skew as mean OTM call IV minus mean OTM put IV."""
    for df in (calls, puts):
        if "strike" in df.columns:
            df["strike"] = pd.to_numeric(df["strike"], errors="coerce")

    col = "impliedVolatility"
    otm_calls = calls[calls["strike"] > spot] if "strike" in calls.columns else calls.iloc[0:0]
    otm_puts = puts[puts["strike"] < spot] if "strike" in puts.columns else puts.iloc[0:0]

    call_ivs = normalize_iv_decimal(otm_calls.get(col, pd.Series([], dtype=float)))
    put_ivs = normalize_iv_decimal(otm_puts.get(col, pd.Series([], dtype=float)))
    call_ivs = call_ivs[call_ivs > 0.001]
    put_ivs = put_ivs[put_ivs > 0.001]

    c_mean = call_ivs.mean() if not call_ivs.empty else np.nan
    p_mean = put_ivs.mean() if not put_ivs.empty else np.nan
    if np.isnan(c_mean) and np.isnan(p_mean):
        return np.nan
    if np.isnan(c_mean):
        return -float(p_mean)
    if np.isnan(p_mean):
        return float(c_mean)
    return float((c_mean - p_mean) * 100.0)  # Percentage points: Call IV - Put IV


# ---------- DB Updater (fixed) ----------

def get_options_data_for_db(ticker_symbol: str,
                            n_each_side: int = 2,
                            use_weights: bool = True,
                            debug: bool = False) -> None:
    stock = yf.Ticker(ticker_symbol)

    try:
        S = float(stock.fast_info.last_price)
    except Exception:
        S = float(stock.history(period='1d')['Close'].iloc[-1])

    exp_dates = stock.options or []

    for exp_date in exp_dates:
        try:
            chain = stock.option_chain(exp_date)
            calls, puts = chain.calls.copy(), chain.puts.copy()

            # 1) Compute metrics
            atm_iv = compute_atm_iv_snapshot(calls, puts, S, n_each_side, use_weights)
            skew_val = compute_chain_skew_otm(calls, puts, S)

            # 2) Prepare payload (NO expected_move here)
            defaults = {
                'iv': round(float(atm_iv) * 100.0, 2) if np.isfinite(atm_iv) else None,
                'skew': round(float(skew_val), 6) if np.isfinite(skew_val) else None,
                'underlying_price': round(S, 4),
                'updated_at': timezone.now()
            }

            # 3) UPSERT into DB
            ExpirySummary.objects.update_or_create(
                ticker=ticker_symbol,
                expiration_date=exp_date,
                defaults=defaults
            )

            if debug:
                print(f"[Updated] {exp_date} | IV {defaults['iv']}% | Skew {defaults['skew']}")

        except Exception as e:
            if debug: print(f"Error on {exp_date}: {e}")
            continue


# ---------- CLI Entrypoint (calls DB updater) ----------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Update Option Analysis Data (ATM IV + Ithy Skew + Expected Move)")
    parser.add_argument("--ticker", type=str, required=True, help="Stock Ticker (e.g., SPY)")
    parser.add_argument("--n", type=int, default=2, help="Nearest strikes per side for ATM IV (default 2)")
    parser.add_argument("--no-weights", action="store_true", help="Disable distance weighting for ATM IV")
    parser.add_argument("--debug", action="store_true", help="Verbose output")
    args = parser.parse_args()

    print(f"--- Updating DB for {args.ticker} ---")
    get_options_data_for_db(
        args.ticker,
        n_each_side=args.n,
        use_weights=(not args.no_weights),
        debug=args.debug
    )
    print(f"--- Completed {args.ticker}; DB UPDATED ---")
