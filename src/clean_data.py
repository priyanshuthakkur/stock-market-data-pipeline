"""
clean_data.py
-------------
Transforms raw price JSON (one file per symbol, from Yahoo Finance or
Alpha Vantage) into a single, clean, analysis-ready pandas DataFrame, and
writes it out as CSV.

Usage:
    python src/clean_data.py
"""
import glob
import json
import os

import pandas as pd

RAW_DIR = "data/raw"
PROCESSED_PATH = "data/processed/clean_prices.csv"


def load_latest_raw(symbol: str, raw_dir: str = RAW_DIR) -> dict:
    files = sorted(glob.glob(os.path.join(raw_dir, f"{symbol}_*.json")))
    if not files:
        raise FileNotFoundError(f"No raw data for {symbol}. Run fetch_data.py first.")
    with open(files[-1]) as f:
        return json.load(f)


COLUMNS = ["date", "symbol", "open", "high", "low", "close", "volume", "daily_return_pct"]


def yahoo_to_dataframe(raw: dict, symbol: str) -> pd.DataFrame:
    """Flatten Yahoo Finance's chart JSON (parallel arrays) into a tidy DataFrame."""
    result = raw["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    exchange_tz = result.get("meta", {}).get("exchangeTimezoneName", "America/New_York")

    df = pd.DataFrame({
        # Bars are stamped at the market open; convert to the exchange's own
        # calendar date so a bar never lands on the wrong day.
        "date": pd.to_datetime(result["timestamp"], unit="s", utc=True)
                  .tz_convert(exchange_tz).tz_localize(None).normalize(),
        "open": quote["open"],
        "high": quote["high"],
        "low": quote["low"],
        "close": quote["close"],
        "volume": quote["volume"],
    })
    # Yahoo leaves gaps as nulls (e.g. a halted day); a bar with no close is unusable.
    df = df.dropna(subset=["close"]).drop_duplicates(subset="date", keep="last")
    df = df.sort_values("date").reset_index(drop=True)
    df[["open", "high", "low", "close", "volume"]] = df[["open", "high", "low", "close", "volume"]].astype(float)
    df["symbol"] = symbol
    df["daily_return_pct"] = df["close"].pct_change() * 100
    return df[COLUMNS]


def to_dataframe(raw: dict, symbol: str) -> pd.DataFrame:
    """Flatten a raw API response (Yahoo Finance or Alpha Vantage) into a tidy DataFrame."""
    if "chart" in raw:
        return yahoo_to_dataframe(raw, symbol)

    series = raw["Time Series (Daily)"]
    df = pd.DataFrame.from_dict(series, orient="index")

    # Alpha Vantage columns look like "1. open", "2. high" ... strip the prefix
    df.columns = [c.split(". ", 1)[1] for c in df.columns]
    df = df.astype(float)

    df.index = pd.to_datetime(df.index)
    df = df.sort_index()
    df["symbol"] = symbol
    df["daily_return_pct"] = df["close"].pct_change() * 100

    df = df.reset_index().rename(columns={"index": "date"})
    return df[COLUMNS]


def clean_all(symbols: list[str]) -> pd.DataFrame:
    frames = [to_dataframe(load_latest_raw(sym), sym) for sym in symbols]
    return pd.concat(frames, ignore_index=True)


def run(symbols: list[str] | None = None) -> pd.DataFrame:
    from fetch_data import DEFAULT_SYMBOLS  # reuse the same default list

    df = clean_all(symbols or DEFAULT_SYMBOLS)

    os.makedirs(os.path.dirname(PROCESSED_PATH), exist_ok=True)
    df.to_csv(PROCESSED_PATH, index=False)

    print(f"Cleaned {len(df)} rows across {df['symbol'].nunique()} symbols")
    print(f"Saved -> {PROCESSED_PATH}")
    print(df.head())
    return df


if __name__ == "__main__":
    run()
