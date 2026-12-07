"""
Tests for the keyless Yahoo Finance source: fetching (with requests.get
replaced by a fake, so no network) and flattening its chart JSON.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import fetch_data  # noqa: E402
from clean_data import to_dataframe  # noqa: E402

# Shaped like Yahoo's real response: parallel arrays, bars stamped at the
# 09:30 New York open (14:30 UTC in winter), and a null bar Yahoo sometimes returns.
YAHOO_RAW = {
    "chart": {
        "result": [{
            "meta": {"symbol": "TEST", "exchangeTimezoneName": "America/New_York"},
            "timestamp": [1796221800, 1796308200, 1796394600],
            "indicators": {"quote": [{
                "open":   [100.0, 104.0, None],
                "high":   [105.0, 108.0, None],
                "low":    [99.0, 103.0, None],
                "close":  [104.0, 107.0, None],
                "volume": [1000000, 1200000, None],
            }]},
        }],
        "error": None,
    }
}


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def fake_get(responses):
    calls = iter(responses)
    return lambda *args, **kwargs: next(calls)


def test_no_api_key_uses_yahoo(monkeypatch):
    seen = {}

    def get(url, **kwargs):
        seen["url"] = url
        return FakeResponse(YAHOO_RAW)

    monkeypatch.setattr(fetch_data.requests, "get", get)
    assert fetch_data.fetch_with_retry("AAPL", None) == YAHOO_RAW
    assert "finance.yahoo.com" in seen["url"] and "AAPL" in seen["url"]


def test_yahoo_429_is_retried(monkeypatch):
    monkeypatch.setattr(
        fetch_data.requests, "get",
        fake_get([FakeResponse({}, status_code=429), FakeResponse(YAHOO_RAW)]),
    )
    waits = []
    assert fetch_data.fetch_with_retry("AAPL", None, sleep=waits.append) == YAHOO_RAW
    assert waits == [fetch_data.RETRY_BACKOFF_SECONDS]


def test_yahoo_unknown_symbol_raises_without_retry(monkeypatch):
    error = {"chart": {"result": None, "error": {"code": "Not Found", "description": "No data found"}}}
    monkeypatch.setattr(fetch_data.requests, "get", fake_get([FakeResponse(error)]))
    with pytest.raises(ValueError) as exc:
        fetch_data.fetch_with_retry("NOPE", None, sleep=lambda s: None)
    assert not isinstance(exc.value, fetch_data.RateLimitError)


def test_yahoo_payload_flattens_to_daily_rows():
    df = to_dataframe(YAHOO_RAW, "TEST")
    # The null bar is dropped; the two real days remain, on New York dates
    assert len(df) == 2
    assert [d.strftime("%Y-%m-%d") for d in df["date"]] == ["2026-12-02", "2026-12-03"]
    assert list(df["close"]) == [104.0, 107.0]
    assert round(df["daily_return_pct"].iloc[1], 4) == round((107 - 104) / 104 * 100, 4)
    assert list(df.columns) == ["date", "symbol", "open", "high", "low", "close", "volume", "daily_return_pct"]
