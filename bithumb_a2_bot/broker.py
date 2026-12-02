#!/usr/bin/env python3
"""Order execution for the A2 live bot.

PaperBroker is the ONLY broker that can run. It simulates fills with the
exact arithmetic of engine.Account.trade (buy price = ref * (1 + slip),
sell price = ref * (1 - slip), fee = qty * price * fee_rate) and records
every intended order. Nothing is sent to any exchange.

LiveBroker exists only as a refusal: instantiating it or calling any of its
methods raises RuntimeError. There is deliberately no code path in this
repository that can place a real order. A future live deployment must be a
separate, reviewed change; it cannot happen by flipping a flag here.
"""

import math


class PaperBroker:
    """Simulated fills. Intended orders are logged, never sent anywhere."""

    def __init__(self, fee, slippage):
        self.fee_rate = float(fee)
        self.slip = float(slippage)
        self.orders = []  # every intended order, filled or not

    def fill(self, t, side, qty, ref, reason):
        """Execute a fill exactly like engine.Account.trade.

        side +1 buy, -1 sell. Returns (fill price, fee).
        """
        price = ref * (1.0 + side * self.slip)
        fee = qty * price * self.fee_rate
        self.orders.append({'time': t, 'side': 'buy' if side > 0 else 'sell',
                            'qty': qty, 'ref_price': ref, 'fill_price': price,
                            'fee': fee, 'reason': reason, 'mode': 'paper'})
        return price, fee

    def log_intended(self, t, side, qty, ref, reason, note=''):
        """Record an order that was intended but not filled (e.g. skipped)."""
        self.orders.append({'time': t, 'side': side, 'qty': qty,
                            'ref_price': ref, 'fill_price': None, 'fee': 0.0,
                            'reason': reason, 'mode': 'paper', 'note': note})

    def record_fill(self, fill):
        """Mirror a fill computed by KeltnerEngine into the order log.

        The engine owns the accounting (identical to the backtest); this only
        keeps the audit trail of intended/filled orders in one place.
        """
        row = dict(fill)
        row['mode'] = 'paper'
        self.orders.append(row)


class LiveBroker:
    """Refusal stub. There is no live order path in this repository."""

    def __init__(self, *args, **kwargs):
        raise RuntimeError(
            'live trading is not implemented in a2_live: paper mode only. '
            'A live broker must be added as a separate reviewed change.')

    def fill(self, *args, **kwargs):
        raise RuntimeError('live trading is not implemented in a2_live.')

    def log_intended(self, *args, **kwargs):
        raise RuntimeError('live trading is not implemented in a2_live.')
