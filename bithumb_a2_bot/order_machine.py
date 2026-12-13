#!/usr/bin/env python3
"""Order state machine for the A2 Keltner live bot.

Built on top of bithumb_api.place_order's (ok, result) contract
(vendored from 4bot b_core.py). States:

    CREATED -> SUBMITTED -> PARTIAL -> FILLED | CANCELLED | FAILED | UNKNOWN

UNKNOWN means the order was sent but no usable response came back (or
a later status lookup failed). Following the 4bot pattern, an UNKNOWN
order is treated as "may have filled": no reorder is ever issued for
it, and new entries are blocked until it is resolved. The primary way
an UNKNOWN order is resolved is the balance reconciliation
(reconcile.py), not repeated status lookups.

Rules (fail closed, no stubborn retries):
- One open order per (kind, position_id): place() refuses a duplicate.
- An order is attempted exactly once. A failed order (HTTP error
  response) becomes FAILED and is never retried automatically.
- poll() looks the order up with GET /v1/order?uuid= (documented
  shape; not in b_core, unverified until the first live run). A
  lookup failure leaves the order UNKNOWN. wait/watch with
  executed_volume > 0 is PARTIAL, done is FILLED, cancel is
  CANCELLED (any executed part is recorded).
- Partial fills track executed_volume / remaining_volume / trades[]
  for quantity, remainder and volume-weighted average price.

Order record:
    {local_id (uuid4 hex, 32 chars), side, kind
     (entry/signal_exit/stop_exit), qty_or_total, exchange_uuid,
     state, filled_qty, filled_funds, avg_price, fee_paid,
     created_at, updated_at, attempts, last_error, position_id}
"""

import math
import time
import uuid

try:
    import replay_log as RL
except ImportError:  # pragma: no cover
    RL = None

OPEN_STATES = ('CREATED', 'SUBMITTED', 'PARTIAL', 'UNKNOWN')
# NOT_FOUND: confirmed absent at the exchange (design 7.2) -- no fill.
TERMINAL_STATES = ('FILLED', 'CANCELLED', 'FAILED', 'NOT_FOUND')
# Design 7.2: an explicit "order not found" answer must be seen this
# many polls in a row, with the exchange balance unchanged, before the
# order is treated as never having reached the exchange.
ABSENT_CONFIRM_POLLS = 3


def _now_iso():
    return time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())


def _amount(value):
    """A finite number >= 0 from an exchange field, else None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0.0 else None


class OrderMachine:
    """One open order per (kind, position_id); no automatic retries."""

    def __init__(self, api, alert=None, coin='BTC', balance_fn=None):
        # api: object with place_order(coin, side, qty_or_total, ord_type)
        # and get_order(uuid) -> (ok, result). ETH (design 0.2) also needs
        # place_order_v2(...) and get_order_by_client_id(). alert:
        # callable(kind, detail) or None. balance_fn: () -> dict of
        # currency totals, or None when unavailable (design 7.2).
        self.api = api
        self.alert = alert
        self.coin = coin
        self.balance_fn = balance_fn
        self.orders = {}  # local_id -> record dict

    @property
    def v2(self):
        """ETH orders use POST /v2/orders (design 0.2). BTC stays on v1."""
        return self.coin == 'ETH'

    # -- helpers -------------------------------------------------------
    def _alert(self, kind, detail):
        if self.alert is not None:
            try:
                self.alert(kind, detail)
            except Exception:
                pass

    def _log(self, event, order, outcome, reason=None):
        if RL is not None:
            try:
                RL.ev('external_call', event, outcome, reason,
                      actor='scheduler', level='INFO' if outcome == 'ok' else 'ERROR',
                      chain=order['local_id'][:8],
                      coin_ref=RL.ref(self.coin),
                      broker_ref=RL.ref(order.get('exchange_uuid')),
                      audit_ref=RL.audit(
                          event, local_id=order['local_id'],
                          side=order['side'], kind=order['kind'],
                          state=order['state'],
                          qty_or_total=order['qty_or_total'],
                          filled_qty=order['filled_qty'],
                          filled_funds=order['filled_funds'],
                          avg_price=order['avg_price'],
                          exchange_uuid=order.get('exchange_uuid')))
            except Exception:
                pass

    # -- queries -------------------------------------------------------
    def open_orders(self, kind=None, position_id=None):
        out = []
        for order in self.orders.values():
            if not isinstance(order, dict):
                continue
            state = order.get('state')
            if not isinstance(state, str) or state not in OPEN_STATES:
                continue
            if kind is not None and order.get('kind') != kind:
                continue
            if position_id is not None and order.get('position_id') != position_id:
                continue
            out.append(order)
        return out

    def has_open(self, kind=None, position_id=None):
        return bool(self.open_orders(kind=kind, position_id=position_id))

    def get(self, local_id):
        return self.orders.get(local_id)

    # -- placing -------------------------------------------------------
    def place(self, side, kind, qty_or_total, position_id=None, local_id=None):
        """Place one market order. Returns (order or None, reason or None).

        kind: 'entry' | 'signal_exit' | 'stop_exit'. Entry is a market
        buy by KRW total (ord_type 'price'); exits are market sells by
        BTC quantity (ord_type 'market'). A duplicate open order for
        the same (kind, position_id) is refused with reason
        'duplicate_open_order'. A no-response result becomes UNKNOWN
        (may have filled, never reordered); an HTTP error response
        becomes FAILED (attempted once, never retried).
        """
        if self.has_open(kind=kind, position_id=position_id):
            return None, 'duplicate_open_order'
        order = {
            'local_id': local_id or uuid.uuid4().hex, 'side': side, 'kind': kind,
            'qty_or_total': qty_or_total, 'exchange_uuid': None,
            'state': 'CREATED', 'filled_qty': 0.0, 'filled_funds': 0.0,
            'avg_price': None, 'fee_paid': 0.0,
            'created_at': _now_iso(), 'updated_at': _now_iso(),
            'attempts': 1, 'last_error': None, 'position_id': position_id,
            'absent_polls': 0, 'absent_balance': None, 'lookup_errors': 0,
        }
        self.orders[order['local_id']] = order
        ord_type = 'price' if (side == 'bid' and kind == 'entry') else 'market'
        try:
            if self.v2:
                # local_id doubles as client_order_id (design 0.1).
                ok, result = self.api.place_order_v2(
                    self.coin, side, qty_or_total, ord_type, order['local_id'])
            else:
                ok, result = self.api.place_order(self.coin, side,
                                                  qty_or_total, ord_type)
        except Exception as exc:
            order['state'] = 'UNKNOWN'
            order['last_error'] = str(exc)[:300]
            order['updated_at'] = _now_iso()
            self._log('order_submit', order, 'failed',
                      'no_response_maybe_filled')
            self._alert('order_unknown',
                        'order no response, may have filled; no reorder')
            return order, 'no_response_maybe_filled'
        if not ok and isinstance(result, str):
            # No usable response: the order may have filled.
            order['state'] = 'UNKNOWN'
            order['last_error'] = result[:300]
            order['updated_at'] = _now_iso()
            self._log('order_submit', order, 'failed',
                      'no_response_maybe_filled')
            self._alert('order_unknown',
                        'order no response, may have filled; no reorder')
            return order, 'no_response_maybe_filled'
        if not ok and self.v2 and 'duplicate' in str(result).lower():
            # Design 7.5/0.2: a duplicate client_order_id is not a clean
            # rejection. Treat as UNKNOWN and resolve by lookup.
            order['state'] = 'UNKNOWN'
            order['last_error'] = 'duplicate_client_order_id'
            order['updated_at'] = _now_iso()
            self._log('order_submit', order, 'failed', 'duplicate_client_id')
            self._alert('order_unknown', 'duplicate client order id; no reorder')
            return order, 'duplicate_client_order_id'
        if not ok:
            order['state'] = 'FAILED'
            order['last_error'] = str(result)[:300]
            order['updated_at'] = _now_iso()
            self._log('order_submit', order, 'failed', 'order_rejected')
            self._alert('order_failed', 'order rejected by exchange')
            return order, 'order_rejected'
        if self.v2:
            order_id = result.get('order_id') if isinstance(result, dict) else None
            if not order_id:
                # Design 7.8: no id in the response -> UNKNOWN, resolve by
                # client_order_id lookup. Never trust response fields
                # that the docs do not show.
                order['state'] = 'UNKNOWN'
                order['last_error'] = 'no_order_id_in_response'
                order['updated_at'] = _now_iso()
                self._log('order_submit', order, 'failed', 'no_order_id')
                self._alert('order_unknown', 'order id missing in response')
                return order, 'no_order_id_in_response'
            order['exchange_uuid'] = order_id
        else:
            order['exchange_uuid'] = (result.get('uuid')
                                      if isinstance(result, dict) else None)
        order['state'] = 'SUBMITTED'
        order['updated_at'] = _now_iso()
        self._log('order_submit', order, 'ok', None)
        return order, None

    # -- polling -------------------------------------------------------
    def poll(self, order):
        """Refresh one order from the exchange. Returns the record.

        Terminal orders are returned unchanged. A lookup failure leaves
        the order UNKNOWN (no reorder, resolution via reconciliation).
        """
        if order['state'] in TERMINAL_STATES:
            return order
        if self.v2:
            return self._poll_v2(order)
        exchange_uuid = order.get('exchange_uuid')
        if not exchange_uuid:
            order['lookup_errors'] = order.get('lookup_errors', 0) + 1
            order['state'] = 'UNKNOWN'
            order['last_error'] = 'no_exchange_uuid'
            order['updated_at'] = _now_iso()
            return order
        try:
            ok, result = self.api.get_order(exchange_uuid)
        except Exception as exc:
            order['lookup_errors'] = order.get('lookup_errors', 0) + 1
            order['state'] = 'UNKNOWN'
            order['last_error'] = str(exc)[:300]
            order['updated_at'] = _now_iso()
            self._alert('order_unknown', 'order status lookup failed')
            return order
        if not ok or not isinstance(result, dict):
            order['lookup_errors'] = order.get('lookup_errors', 0) + 1
            order['state'] = 'UNKNOWN'
            order['last_error'] = str(result)[:300]
            order['updated_at'] = _now_iso()
            self._alert('order_unknown', 'order status lookup failed')
            return order
        order['lookup_errors'] = 0
        self._apply_status(order, result)
        return order

    # -- v2 (ETH) lookup and absence confirmation (design 7.1, 7.2) ----
    def _classify(self, call):
        """Run one lookup. Returns ('found', dict) | ('absent', None) |
        ('error', reason). Only an explicit order_not_found counts as
        absent; a missing response is an error, never absence."""
        try:
            ok, result = call()
        except Exception as exc:
            return 'error', str(exc)[:200]
        if ok and isinstance(result, dict):
            return 'found', result
        if (not ok and isinstance(result, dict)
                and isinstance(result.get('error'), dict)
                and str(result['error'].get('name', '')).lower()
                == 'order_not_found'):
            return 'absent', None
        return 'error', str(result)[:200]

    def _lookup_v2(self, order):
        """7.1: a) client_order_id, b) order id. Found on any -> found.
        Absent only when every lookup said absent; else error."""
        kinds = []
        kind, payload = self._classify(
            lambda: self.api.get_order_by_client_id(order['local_id']))
        if kind == 'found':
            return kind, payload
        kinds.append(kind)
        if order.get('exchange_uuid'):
            kind2, payload2 = self._classify(
                lambda: self.api.get_order(order['exchange_uuid']))
            if kind2 == 'found':
                return kind2, payload2
            kinds.append(kind2)
        if all(k == 'absent' for k in kinds):
            return 'absent', None
        return 'error', 'lookup_failed'

    def _balance_snapshot(self):
        if self.balance_fn is None:
            return None
        try:
            snap = self.balance_fn()
        except Exception:
            return None
        return dict(snap) if isinstance(snap, dict) else None

    def _poll_v2(self, order):
        kind, payload = self._lookup_v2(order)
        if kind == 'found':
            order['absent_polls'] = 0
            order['absent_balance'] = None
            order['lookup_errors'] = 0
            if not order.get('exchange_uuid') and payload.get('order_id'):
                order['exchange_uuid'] = payload.get('order_id')
            self._apply_status(order, payload)
            return order
        if kind == 'error':
            first_error = order.get('lookup_errors', 0) == 0
            order['lookup_errors'] = order.get('lookup_errors', 0) + 1
            order['absent_polls'] = 0
            order['absent_balance'] = None
            if order['state'] in ('CREATED', 'SUBMITTED', 'PARTIAL'):
                order['state'] = 'UNKNOWN'
            order['last_error'] = 'lookup_failed'
            order['updated_at'] = _now_iso()
            if first_error:
                self._alert('order_unknown', 'order status lookup failed')
            return order
        # Explicit "not found": count it, with a balance window (7.2).
        snap = self._balance_snapshot()
        if snap is None:
            order['absent_polls'] = 0
            order['absent_balance'] = None
        elif order['absent_polls'] and snap != order['absent_balance']:
            # Balance moved during the window: a fill may be landing.
            # Start the window over.
            order['absent_polls'] = 0
            order['absent_balance'] = None
        if snap is not None:
            if order['absent_polls'] == 0:
                order['absent_balance'] = snap
            order['absent_polls'] += 1
        order['lookup_errors'] = 0
        order['updated_at'] = _now_iso()
        if (snap is not None
                and order['absent_polls'] >= ABSENT_CONFIRM_POLLS):
            order['state'] = 'NOT_FOUND'
            order['last_error'] = 'absent_confirmed'
            self._log('order_poll', order, 'failed', 'absent_confirmed')
            self._alert('order_unknown',
                        'order confirmed absent at exchange; no fill; '
                        'manual check')
        else:
            order['last_error'] = 'absent_poll_%d' % order['absent_polls']
        return order

    def _apply_status(self, order, result):
        """Apply a GET /v1/order result dict to the record."""
        try:
            executed = float(result.get('executed_volume') or 0.0)
        except (TypeError, ValueError):
            executed = 0.0
        trades = result.get('trades')
        if isinstance(trades, list) and trades:
            funds = 0.0
            qty = 0.0
            fee = 0.0
            for trade in trades:
                if not isinstance(trade, dict):
                    continue
                try:
                    t_qty = float(trade.get('volume') or 0.0)
                    t_price = float(trade.get('price') or 0.0)
                    t_funds = float(trade.get('funds') or 0.0)
                except (TypeError, ValueError):
                    continue
                qty += t_qty
                funds += t_funds if t_funds else t_qty * t_price
                try:
                    fee += float(trade.get('paid_fee')
                                 or trade.get('fee') or 0.0)
                except (TypeError, ValueError):
                    pass
            if qty > 0:
                order['filled_qty'] = qty
                order['filled_funds'] = funds
                order['avg_price'] = funds / qty
                order['fee_paid'] = fee
        elif executed > 0:
            order['filled_qty'] = executed
            funds = _amount(result.get('executed_funds'))
            if funds:
                order['filled_funds'] = funds
                order['avg_price'] = funds / executed
            if order['avg_price'] is None and order['filled_funds'] > 0:
                order['avg_price'] = order['filled_funds'] / executed
        # The documented GET /v1/order reply carries the fee only in the
        # top-level paid_fee (cumulative); trades[] entries have none.
        paid = _amount(result.get('paid_fee'))
        if paid is not None and order['filled_qty'] > 0:
            order['fee_paid'] = paid
        state = result.get('state')
        if state == 'done':
            order['state'] = 'FILLED'
            if order['filled_qty'] <= 0 and executed > 0:
                order['filled_qty'] = executed
        elif state == 'cancel':
            order['state'] = 'CANCELLED'
        elif state in ('wait', 'watch'):
            order['state'] = ('PARTIAL' if order['filled_qty'] > 0
                              else 'SUBMITTED')
        else:
            # Unrecognised state: do not guess; leave as UNKNOWN.
            order['state'] = 'UNKNOWN'
            order['last_error'] = 'unknown_order_state:' + str(state)[:80]
        order['updated_at'] = _now_iso()
        self._log('order_poll', order,
                  'ok' if order['state'] != 'UNKNOWN' else 'failed',
                  None if order['state'] != 'UNKNOWN' else 'lookup_unknown_state')

    def poll_all(self):
        """Poll every open order. Returns the list of open records."""
        for order in list(self.orders.values()):
            if not isinstance(order, dict):
                continue
            state = order.get('state')
            if isinstance(state, str) and state in OPEN_STATES:
                self.poll(order)
        return self.open_orders()

    def adopt(self, local_id, side, kind, qty_or_total, position_id=None):
        """Restart (design 9): re-create an UNKNOWN record for an order
        whose pending record was committed but whose order file was not
        saved. It is resolved only by lookup (7.1), never re-sent."""
        order = {
            'local_id': local_id, 'side': side, 'kind': kind,
            'qty_or_total': qty_or_total, 'exchange_uuid': None,
            'state': 'UNKNOWN', 'filled_qty': 0.0, 'filled_funds': 0.0,
            'avg_price': None, 'fee_paid': 0.0,
            'created_at': _now_iso(), 'updated_at': _now_iso(),
            'attempts': 0, 'last_error': 'adopted_from_pending',
            'position_id': position_id,
            'absent_polls': 0, 'absent_balance': None, 'lookup_errors': 0,
        }
        self.orders[local_id] = order
        return order

    # -- persistence ---------------------------------------------------
    def state(self):
        return {'orders': [dict(o) for o in self.orders.values()]}

    @classmethod
    def restore(cls, api, alert, saved, coin='BTC', balance_fn=None):
        obj = cls(api, alert, coin=coin, balance_fn=balance_fn)
        if isinstance(saved, dict):
            for order in saved.get('orders', []):
                if isinstance(order, dict) and order.get('local_id'):
                    obj.orders[order['local_id']] = dict(order)
        return obj
