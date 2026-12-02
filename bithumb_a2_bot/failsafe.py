#!/usr/bin/env python3
"""Fail-safe for the A2 Keltner live bot.

Counters and thresholds (from config `failsafe`, defaults shown):
- consecutive feed errors >= 3 -> HALTED (new entries blocked)
- order failures >= 1 -> HALTED, sticky: an order-failure halt is
  kept until after a restart and a manual state review (fail closed).
  There is no automatic clear for it.
- websocket staleness >= 120 s -> DEGRADED (STALE): alert and fall
  back to REST polling; entries are NOT blocked, because the REST
  feed keeps the 1-minute stop detection running.

States: OK / DEGRADED / HALTED. HALTED blocks new entries; DEGRADED
does not. A feed reconnect only resets the feed-error counter; it
never clears an order-failure halt.
"""

OK = 'OK'
DEGRADED = 'DEGRADED'
HALTED = 'HALTED'


class FailSafe:
    """Fail-closed halt logic. HALTED blocks entries until reviewed."""

    def __init__(self, feed_error_limit=3, order_fail_limit=1,
                 ws_stale_seconds=120):
        self.feed_error_limit = int(feed_error_limit)
        self.order_fail_limit = int(order_fail_limit)
        self.ws_stale_seconds = int(ws_stale_seconds)
        self.feed_errors = 0
        self.order_failures = 0
        self.ws_stale = False
        self.state = OK
        self.halt_reason = None
        self._order_halt = False

    # -- state ---------------------------------------------------------
    def status(self):
        return {'state': self.state, 'feed_errors': self.feed_errors,
                'order_failures': self.order_failures,
                'ws_stale': self.ws_stale,
                'halt_reason': self.halt_reason}

    def blocks_entry(self):
        return self.state == HALTED

    def _recompute(self):
        if self._order_halt or self.feed_errors >= self.feed_error_limit:
            self.state = HALTED
            if self.halt_reason is None:
                self.halt_reason = ('order_failure' if self._order_halt
                                    else 'feed_errors')
        elif self.ws_stale:
            self.state = DEGRADED
        else:
            self.state = OK

    # -- feed ----------------------------------------------------------
    def record_feed_error(self):
        """One consecutive feed error. Returns True if this halted us."""
        self.feed_errors += 1
        if self.feed_errors >= self.feed_error_limit:
            self.halt_reason = 'feed_errors'
        self._recompute()
        return self.state == HALTED

    def record_feed_ok(self):
        """A successful feed poll: resets the feed-error counter only."""
        self.feed_errors = 0
        if not self._order_halt:
            self.halt_reason = None
        self._recompute()

    # -- orders --------------------------------------------------------
    def record_order_failure(self):
        """An order failure (FAILED or UNKNOWN). Sticky HALT."""
        self.order_failures += 1
        if self.order_failures >= self.order_fail_limit:
            self._order_halt = True
            self.halt_reason = 'order_failure'
        self._recompute()
        return self.state == HALTED

    def clear_order_halt(self):
        """Manual review only: call after a restart + state review.

        The bot never calls this on its own. Until it is called, an
        order-failure halt survives restarts of the fail-safe object
        only if the caller persists it; in-process it is sticky.
        """
        self._order_halt = False
        self.order_failures = 0
        self.halt_reason = None
        self._recompute()

    # -- websocket staleness -------------------------------------------
    def record_ws_stale(self):
        """Websocket quiet for ws_stale_seconds: DEGRADED, REST fallback."""
        self.ws_stale = True
        self._recompute()
        return self.ws_stale

    def record_ws_ok(self):
        """Websocket flowing again: clear the stale flag."""
        self.ws_stale = False
        self._recompute()

    def check_ws_stale(self, seconds_since_message):
        """True if the gap exceeds the threshold (and records it)."""
        if seconds_since_message is None:
            return self.record_ws_stale()
        if seconds_since_message >= self.ws_stale_seconds:
            return self.record_ws_stale()
        return False
