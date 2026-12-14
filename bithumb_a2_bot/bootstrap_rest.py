#!/usr/bin/env python3
"""REST bootstrap for the A2 Keltner live bot (config bootstrap.source='rest').

Fetches past 1-minute candles from the public Bithumb v1 REST API and
warms the engine up through KeltnerEngine.process_minute, oldest first:

    GET https://api.bithumb.com/v1/candles/minutes/1
        ?market=KRW-BTC&count=200&to=<ISO8601>

Paging walks `to` backwards: each next page uses the oldest candle's
candle_date_time_kst. Target is 86,400 minutes (about 60 days, 432
pages of 200) with 0.12 s between pages, so EMA35/ATR17 start from a
long history (v1.1.6 2026-12-14; it was 9,000 minutes = 37 bars, which
left ~11-13% of the seed value in the indicators). At least 8,400
minutes are still the minimum: when paging stops early (an error or an
empty page) with at least that many, the warm-up goes on with what was
fetched and the shortfall is reported (`report` dict) so the caller can
alert. After the warm-up the engine must be ready and have >= 35
completed 4H bars, or startup is refused (SystemExit, after an alert).
A minute that is not over yet (start + 1 minute > now KST) is dropped.

Response shape is Upbit-style (this is a second-hand source claim,
not verified against the live endpoint yet -- the first REST
bootstrap validates the format and refuses on anything else):
    [{"candle_date_time_kst": "2026-12-02T10:00:00",
      "opening_price": ..., "high_price": ..., "low_price": ...,
      "trade_price": ..., "candle_acc_trade_volume": ...}, ...]

A candle with a missing/non-numeric/non-positive price field, or a
response that is not a list of such objects, is a format refusal, not
something to guess around. No order is ever placed during bootstrap.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from feed import closed_minutes, now_kst

CANDLES_URL = 'https://api.bithumb.com/v1/candles/minutes/1'
PAGE_SIZE = 200
TARGET_MINUTES = 60 * 24 * 60   # about 60 days (v1.1.6; was 9,000)
MIN_MINUTES = 8400
MAX_PAGES = 480                  # 432 pages needed for the target
PAGE_DELAY = 0.12
MIN_BARS = 35


class BootstrapError(Exception):
    pass


def parse_candle(row):
    """One v1 minute candle -> (datetime KST naive, o, h, l, c, volume).

    Raises BootstrapError on any format deviation.
    """
    if not isinstance(row, dict):
        raise BootstrapError('candle is not an object')
    try:
        stamp = row['candle_date_time_kst']
        t = datetime.fromisoformat(str(stamp))
        o = float(row['opening_price'])
        h = float(row['high_price'])
        l = float(row['low_price'])
        c = float(row['trade_price'])
        v = float(row.get('candle_acc_trade_volume', 0.0))
    except (KeyError, TypeError, ValueError) as exc:
        raise BootstrapError('bad candle format: ' + str(exc)[:200])
    if t.tzinfo is not None:
        t = t.replace(tzinfo=None)
    for price in (o, h, l, c):
        if price <= 0 or price != price or price in (float('inf'), float('-inf')):
            raise BootstrapError('bad candle price')
    if v < 0 or v != v:
        raise BootstrapError('bad candle volume')
    return (t, o, h, l, c, v)


def parse_candles(payload):
    """A page payload -> sorted list of minute tuples (ascending)."""
    if not isinstance(payload, list):
        raise BootstrapError('candle response is not a list')
    if not payload:
        return []
    out = [parse_candle(row) for row in payload]
    out.sort(key=lambda m: m[0])
    return out


def _default_http_get(url):
    req = urllib.request.Request(url, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BootstrapError('fetch failed: ' + str(exc)[:200])
    try:
        return json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError) as exc:
        raise BootstrapError('bad json: ' + str(exc)[:200])


def fetch_minutes_rest(target=TARGET_MINUTES, http_get=None, sleep=None,
                       market='KRW-BTC', report=None, now=None, clock=None):
    """Fetch >= target past 1-minute candles, ascending, via REST paging.

    http_get(url) -> decoded JSON payload; inject a stub in tests.
    Raises BootstrapError if fewer than MIN_MINUTES are collected or
    the format is wrong before that minimum is reached. A failure after
    the minimum stops paging and keeps what was fetched; `report` (a
    dict, optional) then gets short=True and the reason.
    """
    http_get = http_get or _default_http_get
    sleep = sleep or time.sleep
    # R1: "closed" is judged against the time BEFORE the first request
    # (the newest page). Judging after all pages (or a slow reply) would
    # accept the minute that was still running when it was fetched.
    if now is None:
        now = (clock or now_kst)()
    seen = {}
    to_param = None
    pages = 0
    stop_reason = None
    while len(seen) < target:
        params = {'market': market, 'count': PAGE_SIZE}
        if to_param:
            params['to'] = to_param
        url = CANDLES_URL + '?' + urllib.parse.urlencode(params)
        try:
            payload = http_get(url)
            minutes = parse_candles(payload)
        except BootstrapError as exc:
            if len(seen) < MIN_MINUTES:
                raise
            stop_reason = 'page_error: ' + str(exc)[:120]
            break
        if not minutes:
            stop_reason = 'empty_page'
            break
        for minute in minutes:
            seen[minute[0]] = minute
        oldest = minutes[0][0]
        oldest_stamp = oldest.strftime('%Y-%m-%dT%H:%M:%S')
        if oldest_stamp == to_param:
            stop_reason = 'no_older_page'
            break
        to_param = oldest_stamp
        pages += 1
        if len(seen) >= target:
            break
        sleep(PAGE_DELAY)
        if pages > MAX_PAGES:
            stop_reason = 'page_limit'
            break
    out = closed_minutes([seen[t] for t in sorted(seen)], now)
    if len(out) < MIN_MINUTES:
        raise BootstrapError('only %d minutes fetched, need %d'
                             % (len(out), MIN_MINUTES))
    if report is not None:
        report['minutes'] = len(out)
        report['target'] = target
        report['short'] = len(out) < target
        report['reason'] = stop_reason if len(out) < target else None
    return out


def bootstrap_rest(engine, target=TARGET_MINUTES, http_get=None,
                   sleep=None, market='KRW-BTC', report=None, now=None,
                   clock=None):
    """Warm an engine from the REST feed. Returns the minute count.

    Refuses (BootstrapError) unless the engine is ready with at
    least MIN_BARS completed 4H bars afterwards. `report` (optional
    dict) receives minutes / target / short / reason.
    """
    minutes = fetch_minutes_rest(target=target, http_get=http_get,
                                 sleep=sleep, market=market, report=report,
                                 now=now, clock=clock)
    for minute in minutes:
        engine.process_minute(*minute)
    if not engine.ready or engine.bars_completed < MIN_BARS:
        raise BootstrapError(
            'engine not ready after REST bootstrap: ready=%s bars=%d'
            % (engine.ready, engine.bars_completed))
    return len(minutes)
