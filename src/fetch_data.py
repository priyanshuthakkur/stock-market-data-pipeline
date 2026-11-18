"""
fetch_data.py
--------------
Pulls daily stock price time series from Alpha Vantage's free REST API
and saves the raw JSON response to disk.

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

load_dotenv()  # reads ALPHA_VANTAGE_API_KEY from a local .env file

BASE_URL = "https://www.alphavantage.co/query"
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


def fetch_with_retry(
    symbol: str,
    api_key: str,
    max_retries: int = MAX_RETRIES,
    backoff_seconds: float = RETRY_BACKOFF_SECONDS,
    sleep=time.sleep,
) -> dict:
    """Fetch one symbol, retrying with linear backoff if Alpha Vantage rate-limits us."""
    for attempt in range(1, max_retries + 1):
        try:
            return fetch_daily_prices(symbol, api_key)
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
    api_key = os.getenv("ALPHA_VANTAGE_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "ALPHA_VANTAGE_API_KEY not set. Get a free key at "
            "https://www.alphavantage.co/support/#api-key and add it to a .env file:\n"
            "  ALPHA_VANTAGE_API_KEY=your_key_here"
        )

    for i, symbol in enumerate(symbols or DEFAULT_SYMBOLS):
        if i > 0:
            time.sleep(SECONDS_BETWEEN_CALLS)  # stay under the free-tier per-second limit
        print(f"Fetching {symbol}...")
        raw = fetch_with_retry(symbol, api_key)
        path = save_raw(symbol, raw)
        print(f"  saved -> {path}")


if __name__ == "__main__":
    run()
