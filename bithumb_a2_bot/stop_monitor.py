#!/usr/bin/env python3
"""Real-time stop monitor for the A2 Keltner live bot (paper mode only).

Problem it addresses: the REST 1-minute feed only tells the bot about a
stop crossing after the minute closes (plus up to one 30 s poll wait), so
the bot learns about a stop ~1 minute late. The websocket trade feed
sees the crossing tick as it happens. This monitor watches every tick
against the position's FIXED stop price and records the moment the stop
is crossed.

What it does NOT do:
- It never places an order. There is no order path in this repository.
- It never changes the fill. The fill still happens in
  KeltnerEngine.process_minute() at min(open, stop) of the minute whose
  low touched the stop. The monitor only produces detection-time evidence:
  a `stop_tick` event with the tick time and price.
- It never touches the engine. The bot (main thread) arms it with the
  current stop price after each poll; the websocket thread only calls
  on_tick(), which reads monitor-owned state under a lock. The engine is
  never read or written from the socket thread.

Arming rule (bot.py): after every poll, if the engine holds a position
the monitor is armed with that position's stop price; otherwise it is
disarmed. A stop_tick event is consumed by the bot's main thread via
drain_events() and written to events.jsonl.
"""

import threading
from datetime import datetime


class StopMonitor:
    """Watches websocket ticks against one fixed stop price."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stop_price = None   # armed stop price (KRW), or None
        self._position_time = None
        self._position_id = None  # entry-time ISO string; None = unknown
        self._triggered = None    # {'time', 'price', 'stop'} once fired
        self.events = []          # stop_tick events, in order
        self.ticks_seen = 0
        self.arms = 0

    def arm(self, stop_price, position_time, position_id=None):
        """Arm the monitor with the open position's fixed stop price.

        Called from the bot's main thread after each poll. Re-arming with
        the same stop price is a no-op; a different stop price (a new
        position) clears a previous trigger. position_id is the engine
        position's entry-time ISO string; a different id also clears
        the trigger, so a late tick from a closed position can never
        attach to a new position.
        """
        with self._lock:
            if (self._stop_price != float(stop_price)
                    or self._position_id != position_id):
                self._stop_price = float(stop_price)
                self._position_time = position_time
                self._position_id = position_id
                self._triggered = None
                self.arms += 1

    def disarm(self):
        """Disarm (no open position). Clears any pending trigger."""
        with self._lock:
            self._stop_price = None
            self._position_time = None
            self._position_id = None
            self._triggered = None

    def is_armed(self):
        with self._lock:
            return self._stop_price is not None

    def triggered(self):
        """The recorded trigger, or None if the stop has not been crossed."""
        with self._lock:
            return dict(self._triggered) if self._triggered else None

    def on_tick(self, price, tick_time):
        """Check one websocket trade tick against the armed stop.

        Returns True only on the tick that first crosses the stop
        (price <= stop). Safe to call from the websocket thread.
        """
        with self._lock:
            self.ticks_seen += 1
            if self._stop_price is None or self._triggered is not None:
                return False
            if float(price) > self._stop_price:
                return False
            self._triggered = {'time': tick_time, 'price': float(price),
                               'stop': self._stop_price}
            self.events.append({'time': tick_time, 'event': 'stop_tick',
                                'side': 'sell', 'notional': float(price),
                                'reason': 'stop_tick',
                                'stop': self._stop_price,
                                'position_id': self._position_id})
            return True

    def check(self, feed):
        """Pull the feed's latest trade and check it. Returns as on_tick."""
        latest = feed.latest()
        if latest is None:
            return False
        price, tick_time = latest
        return self.on_tick(price, tick_time)

    def drain_events(self):
        """Return pending stop_tick events and clear the queue."""
        with self._lock:
            out = list(self.events)
            self.events = []
            return out
