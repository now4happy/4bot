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

v1.1.6 (2026-12-14):
- A candle whose minute is not over yet (start + 1 minute > now, KST) is
  dropped and picked up complete on a later poll. The engine ignores a
  minute it has already seen, so a partial candle must never reach it.
- A malformed candle row (wrong length, non-numeric field) raises
  FeedError like any other feed fault, never a bare ValueError/TypeError.
- feed_url_for(): the REST URL must name the coin (BTC_KRW / ETH_KRW).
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
    try:
        out = [candle_to_minute(r) for r in data]
    except (ValueError, TypeError, IndexError, OverflowError, OSError) as exc:
        raise FeedError('bad candle row: ' + type(exc).__name__)
    out.sort(key=lambda m: m[0])
    return out


def now_kst():
    """Current time as a naive KST datetime (same form as candle times)."""
    return datetime.now(KST).replace(tzinfo=None)


def closed_minutes(minutes, now=None):
    """Only minutes that are over: start + 1 minute <= now (naive KST)."""
    now = now if now is not None else now_kst()
    return [m for m in minutes if m[0] + timedelta(minutes=1) <= now]


SYMBOL_MARK = '/candlestick/'


def feed_url_for(url, coin):
    """The REST candle URL for `coin`, or ValueError when it names another coin.

    - No URL: the default URL with the coin's symbol.
    - A Bithumb candlestick URL (.../candlestick/<SYM>/1m): <SYM> must be
      <coin>_KRW, else ValueError (the coin refuses to start).
    - Any other URL (tests, mirrors) is used as given.
    """
    symbol = str(coin).upper() + '_KRW'
    if not url:
        return DEFAULT_URL.replace('/BTC_KRW/', '/' + symbol + '/')
    text = str(url)
    if SYMBOL_MARK in text:
        seg = text.split(SYMBOL_MARK, 1)[1].split('/', 1)[0].split('?', 1)[0]
        if seg.upper() != symbol:
            raise ValueError('feed url symbol %s does not match coin %s'
                             % (seg, coin))
    return text


class BithumbFeed:
    """Polling feed for Bithumb BTC/KRW 1m candles."""

    def __init__(self, url=DEFAULT_URL, timeout=10, max_retries=3,
                 now_fn=None):
        self.url = url
        self.timeout = timeout
        self.max_retries = max_retries
        self.now_fn = now_fn or now_kst

    def fetch_once(self):
        """One HTTP call. Returns a sorted list of minute tuples."""
        req = urllib.request.Request(self.url, headers={'User-Agent': USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise FeedError('fetch failed: ' + str(exc))
        except Exception as exc:  # e.g. http.client.IncompleteRead
            raise FeedError('fetch failed: ' + type(exc).__name__)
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
        # R1: the clock is read BEFORE the request. A slow reply must not
        # turn the minute that was running at request time into a closed one.
        asked_at = self.now_fn()
        candles = closed_minutes(self.fetch_with_retry(), asked_at)
        if last_seen is None:
            return candles
        return [m for m in candles if m[0] > last_seen]
