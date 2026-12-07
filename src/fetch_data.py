"""
fetch_data.py
--------------
Pulls daily stock price time series from a free REST API and saves the raw
JSON response to disk, untouched.

Two sources are supported:
  * Yahoo Finance's chart endpoint (default): free, no API key or sign-up.
  * Alpha Vantage: used instead when ALPHA_VANTAGE_API_KEY is set.

This is the "ingestion" stage of the pipeline: fetch_data.py -> clean_data.py
-> load_db.py -> analyze.py

Usage:
    python src/fetch_data.py
"""
import json
import os
import time
from datetime import datetime

import requests
from dotenv import load_dotenv

load_dotenv()  # reads an optional ALPHA_VANTAGE_API_KEY from a local .env file

BASE_URL = "https://www.alphavantage.co/query"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
YAHOO_RANGE = "6mo"  # roughly the same window as Alpha Vantage's "compact" output
# Yahoo rejects requests without a browser-style User-Agent.
YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; stock-market-data-pipeline)"}
DEFAULT_SYMBOLS = ["AAPL", "MSFT", "GOOGL"]

# Alpha Vantage's free tier allows roughly 1 request per second (plus a daily
# cap). Firing the three symbols back to back trips the per-second limit, and
# the API answers with HTTP 200 plus a "Note"/"Information" message instead of
# data. So we pause between symbols and retry rate-limited calls with backoff.
SECONDS_BETWEEN_CALLS = 2
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 15


class RateLimitError(ValueError):
    """Alpha Vantage returned a rate-limit message instead of data."""


def _is_rate_limited(data: dict) -> bool:
    message = (str(data.get("Note", "")) + str(data.get("Information", ""))).lower()
    hints = ("rate limit", "per second", "per minute", "frequency", "spreading out")
    return any(hint in message for hint in hints)


def fetch_daily_prices(symbol: str, api_key: str) -> dict:
    """
    Call Alpha Vantage's TIME_SERIES_DAILY endpoint for a single symbol.

    Raises:
        ValueError: if the API returns an error or rate-limit message
        requests.HTTPError: if the HTTP request itself fails
    """
    params = {
        "function": "TIME_SERIES_DAILY",
        "symbol": symbol,
        "outputsize": "compact",  # last ~100 trading days
        "apikey": api_key,
    }
    response = requests.get(BASE_URL, params=params, timeout=10)
    response.raise_for_status()
    data = response.json()

    if "Time Series (Daily)" not in data:
        # Alpha Vantage returns 200 OK even for errors/rate limits,
        # so we have to check the payload shape ourselves.
        if _is_rate_limited(data):
            raise RateLimitError(f"Rate limited while fetching {symbol}: {data}")
        if "Error Message" in data:
            raise ValueError(f"Alpha Vantage rejected the request for {symbol}: {data['Error Message']}")
        raise ValueError(f"Unexpected response for {symbol}: {data}")

    return data


def fetch_yahoo_daily(symbol: str) -> dict:
    """
    Call Yahoo Finance's chart endpoint for one symbol (daily bars, no API key).

    Raises:
        RateLimitError: on HTTP 429, so the caller can back off and retry
        ValueError: if Yahoo returns an error or no price data
        requests.HTTPError: for any other failed HTTP request
    """
    response = requests.get(
        YAHOO_CHART_URL.format(symbol=symbol),
        params={"range": YAHOO_RANGE, "interval": "1d"},
        headers=YAHOO_HEADERS,
        timeout=10,
    )
    if response.status_code == 429:
        raise RateLimitError(f"Rate limited by Yahoo while fetching {symbol}")
    response.raise_for_status()
    data = response.json()

    chart = data.get("chart") or {}
    results = chart.get("result") or []
    if chart.get("error") or not results or not results[0].get("timestamp"):
        raise ValueError(f"No price data from Yahoo for {symbol}: {chart.get('error')}")
    return data


def fetch_with_retry(
    symbol: str,
    api_key: str,
    max_retries: int = MAX_RETRIES,
    backoff_seconds: float = RETRY_BACKOFF_SECONDS,
    sleep=time.sleep,
) -> dict:
    """
    Fetch one symbol, retrying with linear backoff if the source rate-limits us.
    Uses Alpha Vantage when an API key is given, otherwise Yahoo Finance.
    """
    for attempt in range(1, max_retries + 1):
        try:
            if api_key:
                return fetch_daily_prices(symbol, api_key)
            return fetch_yahoo_daily(symbol)
        except RateLimitError:
            if attempt == max_retries:
                raise
            wait = backoff_seconds * attempt
            print(f"  rate limited on {symbol} (attempt {attempt}/{max_retries}), retrying in {wait}s...")
            sleep(wait)


def save_raw(symbol: str, data: dict, raw_dir: str = "data/raw") -> str:
    """Persist the raw API response as timestamped JSON."""
    os.makedirs(raw_dir, exist_ok=True)
    filename = os.path.join(raw_dir, f"{symbol}_{datetime.now():%Y%m%d}.json")
    with open(filename, "w") as f:
        json.dump(data, f, indent=2)
    return filename


def run(symbols: list[str] | None = None) -> None:
    api_key = os.getenv("ALPHA_VANTAGE_API_KEY") or None
    print(f"Source: {'Alpha Vantage' if api_key else 'Yahoo Finance (no API key needed)'}")

    for i, symbol in enumerate(symbols or DEFAULT_SYMBOLS):
        if i > 0:
            time.sleep(SECONDS_BETWEEN_CALLS)  # stay polite and under free-tier limits
        print(f"Fetching {symbol}...")
        raw = fetch_with_retry(symbol, api_key)
        path = save_raw(symbol, raw)
        print(f"  saved -> {path}")


if __name__ == "__main__":
    run()
