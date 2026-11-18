"""
Tests for fetch_data.py's error handling and rate-limit retries.
requests.get is replaced with a fake, so no network call or API key is needed.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import fetch_data  # noqa: E402

GOOD = {"Time Series (Daily)": {"2026-11-17": {"4. close": "1"}}}
RATE_LIMITED = {
    "Information": "Please consider spreading out your free API requests more "
                   "sparingly (1 request per second)."
}


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def fake_get(payloads):
    calls = iter(payloads)
    return lambda *args, **kwargs: FakeResponse(next(calls))


def test_rate_limit_message_raises_rate_limit_error(monkeypatch):
    monkeypatch.setattr(fetch_data.requests, "get", fake_get([RATE_LIMITED]))
    with pytest.raises(fetch_data.RateLimitError):
        fetch_data.fetch_daily_prices("AAPL", "key")


def test_retry_succeeds_after_rate_limit(monkeypatch):
    monkeypatch.setattr(fetch_data.requests, "get", fake_get([RATE_LIMITED, GOOD]))
    waits = []
    data = fetch_data.fetch_with_retry("AAPL", "key", sleep=waits.append)
    assert data == GOOD
    assert waits == [fetch_data.RETRY_BACKOFF_SECONDS]


def test_retry_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr(fetch_data.requests, "get", fake_get([RATE_LIMITED] * 3))
    with pytest.raises(fetch_data.RateLimitError):
        fetch_data.fetch_with_retry("AAPL", "key", max_retries=3, sleep=lambda s: None)


def test_invalid_key_is_not_retried(monkeypatch):
    monkeypatch.setattr(
        fetch_data.requests, "get",
        fake_get([{"Error Message": "Invalid API call."}]),
    )
    with pytest.raises(ValueError) as exc:
        fetch_data.fetch_with_retry("AAPL", "key", sleep=lambda s: None)
    assert not isinstance(exc.value, fetch_data.RateLimitError)
