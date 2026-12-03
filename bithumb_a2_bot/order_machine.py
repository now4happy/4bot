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

import time
import uuid

try:
    import replay_log as RL
except ImportError:  # pragma: no cover
    RL = None

OPEN_STATES = ('CREATED', 'SUBMITTED', 'PARTIAL', 'UNKNOWN')
TERMINAL_STATES = ('FILLED', 'CANCELLED', 'FAILED')


def _now_iso():
    return time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())


class OrderMachine:
    """One open order per (kind, position_id); no automatic retries."""

    def __init__(self, api, alert=None, coin='BTC'):
        # api: object with place_order(coin, side, qty_or_total, ord_type)
        # and get_order(uuid) -> (ok, result). alert: callable(kind, detail)
        # or None (alerts are then only recorded via RL).
        self.api = api
        self.alert = alert
        self.coin = coin
        self.orders = {}  # local_id -> record dict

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
            if order['state'] not in OPEN_STATES:
                continue
            if kind is not None and order['kind'] != kind:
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
    def place(self, side, kind, qty_or_total, position_id=None):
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
            'local_id': uuid.uuid4().hex, 'side': side, 'kind': kind,
            'qty_or_total': qty_or_total, 'exchange_uuid': None,
            'state': 'CREATED', 'filled_qty': 0.0, 'filled_funds': 0.0,
            'avg_price': None, 'fee_paid': 0.0,
            'created_at': _now_iso(), 'updated_at': _now_iso(),
            'attempts': 1, 'last_error': None, 'position_id': position_id,
        }
        self.orders[order['local_id']] = order
        ord_type = 'price' if (side == 'bid' and kind == 'entry') else 'market'
        try:
            ok, result = self.api.place_order(self.coin, side, qty_or_total,
                                              ord_type)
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
        if not ok:
            order['state'] = 'FAILED'
            order['last_error'] = str(result)[:300]
            order['updated_at'] = _now_iso()
            self._log('order_submit', order, 'failed', 'order_rejected')
            self._alert('order_failed', 'order rejected by exchange')
            return order, 'order_rejected'
        order['exchange_uuid'] = result.get('uuid') if isinstance(result, dict) else None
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
        exchange_uuid = order.get('exchange_uuid')
        if not exchange_uuid:
            order['state'] = 'UNKNOWN'
            order['last_error'] = 'no_exchange_uuid'
            order['updated_at'] = _now_iso()
            return order
        try:
            ok, result = self.api.get_order(exchange_uuid)
        except Exception as exc:
            order['state'] = 'UNKNOWN'
            order['last_error'] = str(exc)[:300]
            order['updated_at'] = _now_iso()
            self._alert('order_unknown', 'order status lookup failed')
            return order
        if not ok or not isinstance(result, dict):
            order['state'] = 'UNKNOWN'
            order['last_error'] = str(result)[:300]
            order['updated_at'] = _now_iso()
            self._alert('order_unknown', 'order status lookup failed')
            return order
        self._apply_status(order, result)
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
            if order['avg_price'] is None and order['filled_funds'] > 0:
                order['avg_price'] = order['filled_funds'] / executed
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
            if order['state'] in OPEN_STATES:
                self.poll(order)
        return self.open_orders()

    # -- persistence ---------------------------------------------------
    def state(self):
        return {'orders': [dict(o) for o in self.orders.values()]}

    @classmethod
    def restore(cls, api, alert, saved, coin='BTC'):
        obj = cls(api, alert, coin=coin)
        if isinstance(saved, dict):
            for order in saved.get('orders', []):
                if isinstance(order, dict) and order.get('local_id'):
                    obj.orders[order['local_id']] = dict(order)
        return obj
