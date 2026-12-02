#!/usr/bin/env python3
"""Bithumb public websocket feed (read-only, no API key needed).

Endpoint: wss://pubwss.bithumb.com/pub/ws (legacy public socket, still live).
Subscribe: {"type": "transaction", "symbols": ["BTC_KRW"]} for trades.
Messages:
- {"status": "0000", "resmsg": "Connected Successfully"} (handshake)
- {"status": "0000", "resmsg": "Filter Registered Successfully"} (subscribe ack)
- {"type": "transaction", "content": {"list": [{"symbol": "BTC_KRW",
  "contPrice": "80345000", "contQty": "0.00048777",
  "contDtm": "2026-12-02 11:21:49.103594", "buySellGb": "2", ...}, ...]}}
  contDtm is KST (exchange server time). Prices are KRW integers as strings.

Verified from this VM on 2026-12-02: connect + subscribe + 3 messages in
~21 s (the wait was for the 3rd message, not the connect). Trade price at
the time was ~80,345,000 KRW.

This module only ever opens a public market-data socket. It never calls any
private/order endpoint and never places an order. A bad message is counted
and skipped; it can never crash the bot. Reconnects use backoff
(2s, 5s, 10s, 30s, then 30s) and every reconnect is recorded.
"""

import json
import threading
import time
from datetime import datetime

try:
    import websocket
except ImportError:  # pragma: no cover - websocket-client not installed
    websocket = None

WS_URL = 'wss://pubwss.bithumb.com/pub/ws'
SYMBOL = 'BTC_KRW'

# Backoff sequence (seconds) after a disconnect. First retry is quick so a
# brief blip costs little; it then grows and caps at 30 s.
BACKOFFS = (2.0, 5.0, 10.0, 30.0)


def backoff_delay(attempt):
    """Delay before reconnect attempt N (0-based): 2, 5, 10, 30, 30, ..."""
    if attempt < len(BACKOFFS):
        return BACKOFFS[attempt]
    return BACKOFFS[-1]


def parse_trade_message(raw):
    """Parse one websocket message.

    Returns a list of (price float, tick time datetime naive KST) for a
    transaction message, or None for handshake/ack/other messages.
    Raises ValueError on malformed input (the caller counts and skips it).
    """
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8')
    try:
        msg = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError('bad json: ' + str(exc))
    if not isinstance(msg, dict):
        raise ValueError('message is not an object')
    if msg.get('type') != 'transaction':
        return None
    content = msg.get('content')
    if not isinstance(content, dict):
        raise ValueError('transaction without content object')
    trades = content.get('list')
    if not isinstance(trades, list):
        raise ValueError('transaction without trade list')
    out = []
    for row in trades:
        if not isinstance(row, dict):
            raise ValueError('trade row is not an object')
        try:
            price = float(row['contPrice'])
            tick_time = datetime.strptime(row['contDtm'],
                                          '%Y-%m-%d %H:%M:%S.%f')
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError('bad trade row: ' + str(exc))
        out.append((price, tick_time))
    return out


class BithumbWsFeed:
    """Live BTC/KRW trade feed over the Bithumb public websocket.

    Runs a WebSocketApp in a background thread. The latest trade price is
    available via latest(); an optional on_trade callback is called for
    every parsed trade (used by the stop monitor). All state is guarded by
    a lock; callbacks never raise into the websocket thread.
    """

    def __init__(self, url=WS_URL, symbol=SYMBOL, on_trade=None,
                 ws_app_factory=None):
        if websocket is None:
            raise RuntimeError('websocket-client is not installed: '
                               'pip install websocket-client==1.8.0')
        self.url = url
        self.symbol = symbol
        self.on_trade = on_trade
        self._factory = ws_app_factory or websocket.WebSocketApp
        self._lock = threading.Lock()
        self._latest = None  # (price, tick_time)
        self._last_message_time = None
        self._connected = False
        self._stop = threading.Event()
        self._thread = None
        self._ws = None  # current WebSocketApp, so stop() can close it
        self.reconnects = 0
        self.bad_messages = 0
        self.messages = 0
        self.trades = 0
        self.events = []  # {'time', 'event', 'detail'}

    # -- state ---------------------------------------------------------
    def _record(self, event, detail=''):
        with self._lock:
            self.events.append({'time': datetime.now(), 'event': event,
                                'detail': detail})

    def latest(self):
        """Most recent trade as (price, tick_time), or None if none yet."""
        with self._lock:
            return self._latest

    def is_connected(self):
        with self._lock:
            return self._connected

    def last_message_time(self):
        with self._lock:
            return self._last_message_time

    def is_stale(self, now=None, threshold_seconds=120):
        """True when connected but no message for threshold_seconds.

        now is a naive datetime (defaults to now). A disconnected feed
        is not "stale" -- it is disconnected (handled separately). A
        connected feed that never delivered a message counts as stale.
        """
        if now is None:
            now = datetime.now()
        with self._lock:
            if not self._connected:
                return False
            if self._last_message_time is None:
                return True
            return (now - self._last_message_time).total_seconds() > threshold_seconds

    # -- websocket callbacks (run in the socket thread) -----------------
    def _on_open(self, ws):
        with self._lock:
            self._connected = True
        self._record('connected', self.url)
        ws.send(json.dumps({'type': 'transaction',
                            'symbols': [self.symbol]}))

    def _on_close(self, ws, code, reason):
        with self._lock:
            self._connected = False
        self._record('disconnected', 'code=' + str(code)
                     + ' reason=' + str(reason))

    def _on_error(self, ws, err):
        self._record('error', str(err))

    def _on_message(self, ws, raw):
        with self._lock:
            self._last_message_time = datetime.now()
            self.messages += 1
        try:
            parsed = parse_trade_message(raw)
        except ValueError as exc:
            with self._lock:
                self.bad_messages += 1
            self._record('bad_message', str(exc)[:200])
            return
        if parsed is None:
            return
        with self._lock:
            for price, tick_time in parsed:
                self._latest = (price, tick_time)
                self.trades += 1
        if self.on_trade is not None:
            for price, tick_time in parsed:
                try:
                    self.on_trade(price, tick_time)
                except Exception as exc:  # never crash the socket thread
                    self._record('callback_error', str(exc)[:200])

    # -- run loop ------------------------------------------------------
    def _connect_once(self):
        ws = self._factory(
            self.url,
            on_open=self._on_open,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close)
        self._ws = ws
        try:
            ws.run_forever(ping_interval=10, ping_timeout=5)
        finally:
            self._ws = None

    def _run_loop(self):
        attempt = 0
        while not self._stop.is_set():
            try:
                self._connect_once()
            except Exception as exc:  # connect itself failed
                self._record('connect_error', str(exc)[:200])
            if self._stop.is_set():
                break
            self.reconnects += 1
            delay = backoff_delay(attempt)
            attempt += 1
            self._record('reconnect', 'retry in %.0fs (attempt %d)'
                         % (delay, attempt))
            self._stop.wait(delay)

    def start(self):
        """Start the background thread. Returns True if started."""
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True,
                                        name='bithumb-ws')
        self._thread.start()
        return True

    def stop(self):
        """Stop the background thread. Returns True if it was running."""
        if self._thread is None:
            return False
        self._stop.set()
        ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
        self._thread.join(timeout=10)
        return True
