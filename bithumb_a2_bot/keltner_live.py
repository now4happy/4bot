#!/usr/bin/env python3
"""A2 Keltner live-trading core (paper mode only).

Mirrors the v2.2.0 backtest engine (bithumb-btc-hybrid/a_bundle_v2/engine.py)
for the `keltner` strategy, minute by minute, in pure stdlib Python so the
same code path runs in replay and in the live loop.

Engine facts copied from engine.py (do not re-derive from the original repo):
- 4H bars: resample(m1, 4h, offset 1h) -> boundaries 01:00/05:00/09:00/13:00/
  17:00/21:00 KST. A bar is indexed by its start; it closes at start + 4h.
- Signals (per completed 4H bar, close c, EMA35 mid, ATR17 a, all Wilder):
  entry = c > mid + 2 * a ; exit = c < mid ; stop_dist = 2 * a.
  ready once mid and a are both non-NaN (bar 35), then stays ready.
- ema(): pandas ewm(span=n, adjust=False, min_periods=n) -> recursion
  y[0] = x[0], y[i] = alpha * x[i] + (1 - alpha) * y[i-1], alpha = 2 / (n + 1).
- atr(): TR = max(high - low, |high - prev_close|, |low - prev_close|),
  then wilder(TR, n) = ewm(alpha=1/n, adjust=False, min_periods=n).
  First bar TR = high - low (no previous close).
- simulate() per-minute order: (1) exits at the bar open (signal exit only;
  keltner has no bar-close stop and no max hold), (2) entry, (3) intraminute
  stop. A slot freed by this bar's own exit is NOT reused at this open.
- Entry at the first minute open at/after the bar close: ref = open,
  price = ref * (1 + slip), stop = price - stop_dist, dist = stop_dist.
  q = risk * equity_now / dist, capped by cash / (price * (1 + fee)),
  floored to 1e-8 BTC. Skip + log if q * price < min_order.
- Intraminute stop (mode intrabar): if low <= stop, sell at
  min(open, stop), reason 'stop'. The stop never moves for keltner.
- Sell min-order: notional = qty * ref * (1 - slip); if < min_order the
  sell is skipped and logged once per reason per position; the position
  stays open and the sell is retried on later minutes (stop) or later
  bar opens (signal).
- Fills price exactly like Account.trade: buy price = ref * (1 + slip),
  sell price = ref * (1 - slip), fee = qty * price * fee_rate.
- Timestamps are 1-minute bar START times in KST (same assumption as the
  engine; unconfirmed against the exchange).

Paper mode only: this module never touches the network and never places
orders. It emits fill records; broker.py decides what to do with them.
"""

import json
import math
from datetime import datetime, timedelta

VERSION = '1.0.0'
ENGINE_VERSION = '2.2.0'

MINUTE = timedelta(minutes=1)
H4 = timedelta(hours=4)

# 4H bar boundaries in KST (from resample offset 1h).
BAR_START_HOURS = (1, 5, 9, 13, 17, 21)


def bar_start(t):
    """Start of the 4H bar containing minute t (t is a naive KST datetime)."""
    base = t - timedelta(hours=1)
    floored = base.replace(hour=base.hour - (base.hour % 4), minute=0,
                           second=0, microsecond=0)
    return floored + timedelta(hours=1)


def floor_qty(q):
    """Same as engine.floor_qty: floor to 1e-8 BTC."""
    return math.floor(q * 1e8 + 1e-6) / 1e8


class Ema:
    """Incremental pandas ewm(span=n, adjust=False, min_periods=n)."""

    def __init__(self, n):
        self.n = n
        self.alpha = 2.0 / (n + 1)
        self.value = None
        self.count = 0

    def update(self, x):
        self.count += 1
        if self.value is None:
            self.value = float(x)
        else:
            self.value = self.alpha * float(x) + (1.0 - self.alpha) * self.value
        return self.value if self.count >= self.n else None

    def state(self):
        return {'n': self.n, 'value': self.value, 'count': self.count}

    @classmethod
    def from_state(cls, s):
        obj = cls(s['n'])
        obj.value = s['value']
        obj.count = s['count']
        return obj


class WilderAtr:
    """Incremental ATR: TR then ewm(alpha=1/n, adjust=False, min_periods=n)."""

    def __init__(self, n):
        self.n = n
        self.alpha = 1.0 / n
        self.value = None
        self.count = 0
        self.prev_close = None

    def update(self, high, low, close):
        if self.prev_close is None:
            tr = float(high) - float(low)
        else:
            tr = max(float(high) - float(low),
                     abs(float(high) - self.prev_close),
                     abs(float(low) - self.prev_close))
        self.prev_close = float(close)
        self.count += 1
        if self.value is None:
            self.value = tr
        else:
            self.value = self.alpha * tr + (1.0 - self.alpha) * self.value
        return self.value if self.count >= self.n else None

    def state(self):
        return {'n': self.n, 'value': self.value, 'count': self.count,
                'prev_close': self.prev_close}

    @classmethod
    def from_state(cls, s):
        obj = cls(s['n'])
        obj.value = s['value']
        obj.count = s['count']
        obj.prev_close = s['prev_close']
        return obj


class KeltnerEngine:
    """Minute-by-minute Keltner engine. Same decisions as engine.simulate().

    Feed it 1-minute candles in ascending time order via process_minute().
    It appends fills (dicts with the same fields as the backtest fills CSV),
    closed trades, and log events (skips, gaps).
    """

    def __init__(self, capital, fee, slippage, min_order, risk,
                 ema_period=35, atr_period=17, multiplier=2, stop_atr=2,
                 keep_equity=True):
        self.keep_equity = keep_equity
        self.capital = float(capital)
        self.fee_rate = float(fee)
        self.slip = float(slippage)
        self.min_order = float(min_order)
        self.risk = float(risk)
        self.ema_period = ema_period
        self.atr_period = atr_period
        self.multiplier = multiplier
        self.stop_atr = stop_atr
        self.cash = float(capital)
        self.qty = 0.0
        self.position = None  # {time, entry, qty, stop, cost, proceeds, skipped}
        self.forming = None   # {start, open, high, low, close, volume}
        self.ema = Ema(ema_period)
        self.atr = WilderAtr(atr_period)
        self.ready = False
        self.ready_time = None
        self.bars_completed = 0
        self.last_minute = None
        self.fills = []
        self.trades = []
        self.log = []
        self.equity_series = []  # (time, equity) per processed minute
        self.last_bar = None  # last finalized 4H bar: {start, close, mid, atr}
        self.fee_total = 0.0
        self.slip_total = 0.0
        # KRW in the account above live capital, recorded once at a
        # clean live start. The bot never trades this money; it only
        # enters reconciliation (expected exchange KRW = cash + excess).
        # Not part of the strategy math. Default 0.0 (paper / old state).
        self.krw_excess = 0.0

    # -- state ---------------------------------------------------------
    def state(self):
        return {
            'version': VERSION, 'engine_version': ENGINE_VERSION,
            'capital': self.capital, 'fee': self.fee_rate, 'slippage': self.slip,
            'min_order': self.min_order, 'risk': self.risk,
            'ema_period': self.ema_period, 'atr_period': self.atr_period,
            'multiplier': self.multiplier, 'stop_atr': self.stop_atr,
            'cash': self.cash, 'qty': self.qty,
            'position': self._position_state(),
            'forming': self._forming_state(),
            'ema': self.ema.state(), 'atr': self.atr.state(),
            'ready': self.ready, 'bars_completed': self.bars_completed,
            'ready_time': self.ready_time.isoformat() if self.ready_time else None,
            'last_minute': self.last_minute.isoformat() if self.last_minute else None,
            'fee_total': self.fee_total, 'slip_total': self.slip_total,
            'krw_excess': self.krw_excess,
        }

    def _position_state(self):
        if self.position is None:
            return None
        p = dict(self.position)
        p['time'] = p['time'].isoformat()
        p['skipped'] = sorted(p['skipped'])
        return p

    def _forming_state(self):
        if self.forming is None:
            return None
        f = dict(self.forming)
        f['start'] = f['start'].isoformat()
        return f

    @classmethod
    def from_state(cls, s):
        # v1.0.8: money and quantity fields must be finite. A NaN cash or
        # krw_excess would make later comparisons pass silently, so the
        # state counts as corrupt (callers refuse or halt, never trade).
        for key in ('capital', 'cash', 'qty', 'fee_total', 'slip_total'):
            if not math.isfinite(float(s[key])):
                raise ValueError('state %s is not finite' % key)
        if 'krw_excess' in s and not math.isfinite(float(s['krw_excess'] or 0.0)):
            raise ValueError('state krw_excess is not finite')
        obj = cls(s['capital'], s['fee'], s['slippage'], s['min_order'], s['risk'],
                  s['ema_period'], s['atr_period'], s['multiplier'], s['stop_atr'])
        obj.cash = s['cash']
        obj.qty = s['qty']
        if s['position'] is not None:
            p = dict(s['position'])
            p['time'] = datetime.fromisoformat(p['time'])
            p['skipped'] = set(p['skipped'])
            obj.position = p
        if s['forming'] is not None:
            f = dict(s['forming'])
            f['start'] = datetime.fromisoformat(f['start'])
            obj.forming = f
        obj.ema = Ema.from_state(s['ema'])
        obj.atr = WilderAtr.from_state(s['atr'])
        obj.ready = s['ready']
        obj.ready_time = (datetime.fromisoformat(s['ready_time'])
                          if s.get('ready_time') else None)
        obj.bars_completed = s['bars_completed']
        obj.last_minute = (datetime.fromisoformat(s['last_minute'])
                           if s['last_minute'] else None)
        obj.fee_total = s['fee_total']
        obj.slip_total = s['slip_total']
        # Old state files have no krw_excess key: default 0.0 (no excess).
        obj.krw_excess = float(s.get('krw_excess', 0.0) or 0.0)
        return obj

    # -- accounting (identical to engine.Account.trade) ----------------
    def _trade(self, t, side, qty, ref, reason):
        """side +1 buy, -1 sell. Returns (fill price, fee)."""
        price = ref * (1.0 + side * self.slip)
        fee = qty * price * self.fee_rate
        self.cash -= side * qty * price + fee
        self.qty += side * qty
        if abs(self.qty) < 5e-9:
            self.qty = 0.0
        self.fee_total += fee
        self.slip_total += qty * abs(price - ref)
        self.fills.append({'time': t, 'side': 'buy' if side > 0 else 'sell',
                           'qty': qty, 'ref_price': ref, 'fill_price': price,
                           'fee': fee, 'reason': reason})
        return price, fee

    def _log_skip(self, t, side, notional, reason):
        self.log.append({'time': t, 'event': 'skip', 'side': side,
                         'notional': notional, 'reason': reason})

    def _sell(self, t, qty, ref, reason):
        """Sell qty at ref (fill price ref * (1 - slip)). Returns True if filled."""
        pos = self.position
        notional = qty * ref * (1.0 - self.slip)
        if notional < self.min_order:
            if reason not in pos['skipped']:
                self._log_skip(t, 'sell', notional, reason)
                pos['skipped'].add(reason)
            return False
        price, fee = self._trade(t, -1, qty, ref, reason)
        pos['proceeds'] += qty * price - fee
        pos['qty'] = floor_qty(pos['qty'] - qty)
        if pos['qty'] <= 0:
            self.trades.append({'entry_time': pos['time'], 'exit_time': t,
                                'entry_price': pos['entry'], 'qty': pos['qty0'],
                                'pnl': pos['proceeds'] - pos['cost'],
                                'reason': reason})
            self.position = None
        return True

    # -- signals -------------------------------------------------------
    def _finalize_bar(self, bar):
        """Compute indicators + signal for a completed 4H bar. Returns a signal dict."""
        c = bar['close']
        mid = self.ema.update(c)
        a = self.atr.update(bar['high'], bar['low'], c)
        self.bars_completed += 1
        self.last_bar = {'start': bar['start'], 'close': c, 'mid': mid, 'atr': a}
        if mid is not None and a is not None:
            if not self.ready:
                self.ready_time = bar['start'] + H4
            self.ready = True
        if not self.ready:
            return {'entry': False, 'exit': False, 'stop_dist': None,
                    'mid': mid, 'atr': a}
        dist = self.stop_atr * a
        return {'entry': c > mid + self.multiplier * a,
                'exit': c < mid,
                'stop_dist': dist, 'mid': mid, 'atr': a}

    # -- main loop -----------------------------------------------------
    def process_minute(self, t, o, h, l, c, vol=0.0):
        """Process one 1-minute candle. t is a naive KST datetime (bar start)."""
        if self.last_minute is not None and t <= self.last_minute:
            return  # duplicate or out-of-order minute: ignore
        if self.last_minute is not None and t - self.last_minute > MINUTE:
            missed = int((t - self.last_minute) / MINUTE) - 1
            self.log.append({'time': t, 'event': 'gap', 'side': '',
                             'notional': missed,
                             'reason': 'missed_minutes'})
        self.last_minute = t
        start = bar_start(t)
        signal = None
        if self.forming is None:
            self.forming = {'start': start, 'open': o, 'high': h, 'low': l,
                            'close': c, 'volume': vol}
        elif start != self.forming['start']:
            # The forming bar just completed (its close is this minute's open
            # time). Finalize it and act on its signal at this minute's open.
            signal = self._finalize_bar(self.forming)
            self.forming = {'start': start, 'open': o, 'high': h, 'low': l,
                            'close': c, 'volume': vol}
        else:
            f = self.forming
            f['high'] = max(f['high'], h)
            f['low'] = min(f['low'], l)
            f['close'] = c
            f['volume'] += vol
        # 1) + 2) bar-open logic: signal exit first, then entry.
        if signal is not None:
            had_position = 1 if self.position is not None else 0
            if self.position is not None and signal['exit']:
                self._sell(t, self.position['qty'], o, 'signal')
            can_enter = (signal['entry'] and had_position < 1
                         and self.position is None)
            if can_enter:
                ref = o
                price = ref * (1.0 + self.slip)
                stop = price - signal['stop_dist']
                dist = price - stop
                if not dist > 0:
                    self._log_skip(t, 'buy', 0.0, 'stop_not_below_entry')
                else:
                    eq_now = self.cash + self.qty * o
                    q = self.risk * eq_now / dist
                    q = floor_qty(max(0.0, min(q, self.cash / (price * (1.0 + self.fee_rate)))))
                    if q * price < self.min_order:
                        self._log_skip(t, 'buy', q * price, 'below_min_order')
                    else:
                        price, fee = self._trade(t, 1, q, ref, 'entry')
                        self.position = {'time': t, 'entry': price, 'qty': q,
                                         'qty0': q, 'stop': stop,
                                         'cost': q * price + fee, 'proceeds': 0.0,
                                         'skipped': set()}
        # 3) intraminute stop (mode intrabar): fill at min(open, stop).
        if self.position is not None and l <= self.position['stop']:
            self._sell(t, self.position['qty'], min(o, self.position['stop']), 'stop')
        equity = self.cash + self.qty * c
        if self.keep_equity:
            self.equity_series.append((t, equity))

    # -- reporting -----------------------------------------------------
    def equity(self):
        return self.cash + self.qty * (self.forming['close'] if self.forming else 0.0)

    def summary(self):
        return {'fills': len(self.fills), 'trades': len(self.trades),
                'fee_total': self.fee_total, 'slip_total': self.slip_total,
                'cash': self.cash, 'qty': self.qty,
                'open_position': self.position is not None,
                'ready': self.ready, 'bars_completed': self.bars_completed,
                'skips': len([e for e in self.log if e['event'] == 'skip']),
                'gaps': len([e for e in self.log if e['event'] == 'gap'])}


def max_drawdown(equity_series, initial):
    """Same as engine.max_drawdown: peak = cummax clipped at initial."""
    peak = initial
    worst = 0.0
    for _, e in equity_series:
        if e > peak:
            peak = e
        dd = e / peak - 1.0
        if dd < worst:
            worst = dd
    return worst


def state_to_json(state):
    return json.dumps(state, ensure_ascii=False, indent=2)


def state_from_json(text):
    return json.loads(text)
