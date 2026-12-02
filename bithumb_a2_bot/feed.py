#!/usr/bin/env python3
"""Bithumb public 1-minute candle feed (read-only, no API key needed).

Endpoint: GET https://api.bithumb.com/public/candlestick/BTC_KRW/1m
Response: {"status": "0000", "data": [[ts_ms, open, close, high, low, volume], ...]}
Note the Bithumb field order: open, CLOSE, HIGH, low (not OHLC order).
Timestamps are milliseconds; a candle's timestamp is its bar START in KST.
The endpoint returns at most the 200 most recent candles.

This module only ever calls public (unauthenticated) endpoints. It never
calls any private/order endpoint. Network errors raise FeedError; the caller
retries with backoff and logs gaps.
"""

import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
DEFAULT_URL = 'https://api.bithumb.com/public/candlestick/BTC_KRW/1m'
USER_AGENT = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/120.0 Safari/537.36')


class FeedError(Exception):
    pass


def candle_to_minute(row):
    """One Bithumb candle row -> (datetime KST naive, open, high, low, close, volume)."""
    ts_ms, o, c, h, l, v = row
    t = datetime.fromtimestamp(ts_ms / 1000.0, tz=KST).replace(tzinfo=None)
    return (t, float(o), float(h), float(l), float(c), float(v))


def parse_candles(payload):
    """Parse a decoded JSON payload into a sorted list of minute tuples."""
    if not isinstance(payload, dict) or payload.get('status') != '0000':
        raise FeedError('bad status: ' + str(payload)[:200])
    data = payload.get('data')
    if not isinstance(data, list):
        raise FeedError('no data array')
    out = [candle_to_minute(r) for r in data]
    out.sort(key=lambda m: m[0])
    return out


class BithumbFeed:
    """Polling feed for Bithumb BTC/KRW 1m candles."""

    def __init__(self, url=DEFAULT_URL, timeout=10, max_retries=3):
        self.url = url
        self.timeout = timeout
        self.max_retries = max_retries

    def fetch_once(self):
        """One HTTP call. Returns a sorted list of minute tuples."""
        req = urllib.request.Request(self.url, headers={'User-Agent': USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise FeedError('fetch failed: ' + str(exc))
        try:
            payload = json.loads(raw.decode('utf-8'))
        except (ValueError, UnicodeDecodeError) as exc:
            raise FeedError('bad json: ' + str(exc))
        return parse_candles(payload)

    def fetch_with_retry(self):
        """Fetch with backoff (2s, 5s, 10s). Raises FeedError after max_retries."""
        delay = 2.0
        last = None
        for _ in range(self.max_retries):
            try:
                return self.fetch_once()
            except FeedError as exc:
                last = exc
                time.sleep(delay)
                delay = delay * 2.0 + 1.0
        raise last

    def new_minutes(self, last_seen):
        """Minutes strictly after last_seen (a datetime or None for all)."""
        candles = self.fetch_with_retry()
        if last_seen is None:
            return candles
        return [m for m in candles if m[0] > last_seen]
