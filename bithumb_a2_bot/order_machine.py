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
- An order is attempted exactly once. A failed order (a clean 4xx
  error object) becomes FAILED and is never retried automatically.
  v1.1.6: a reply that is not a JSON object (HTTP 5xx, empty or
  unparseable body, transport error) is UNKNOWN, never FAILED.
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

import copy
import math
import time
import uuid
from datetime import datetime, timezone

try:
    import replay_log as RL
except ImportError:  # pragma: no cover
    RL = None

OPEN_STATES = ('CREATED', 'SUBMITTED', 'PARTIAL', 'UNKNOWN')
# NOT_FOUND: confirmed absent at the exchange (design 7.2) -- no fill.
TERMINAL_STATES = ('FILLED', 'CANCELLED', 'FAILED', 'NOT_FOUND')
VALID_STATES = OPEN_STATES + TERMINAL_STATES
# Design 7.2: an explicit "order not found" answer must be seen this
# many polls in a row, with the exchange balance unchanged, before the
# order is treated as never having reached the exchange.
ABSENT_CONFIRM_POLLS = 3


def is_valid_order_record(order):
    """True only for dict records with a known open or terminal state."""
    if not isinstance(order, dict):
        return False
    state = order.get('state')
    return isinstance(state, str) and state in VALID_STATES


def _now_iso():
    return time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())


def _parse_iso_ts(value):
    """Parse an ISO timestamp string to UTC epoch seconds, else None."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _amount(value):
    """A finite number >= 0 from an exchange field, else None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0.0 else None


class OrderMachine:
    """One open order per (kind, position_id); no automatic retries."""

    def __init__(self, api, alert=None, coin='BTC', balance_fn=None,
                 pre_persist=None):
        # api: object with place_order(coin, side, qty_or_total, ord_type)
        # and get_order(uuid) -> (ok, result). ETH (design 0.2) also needs
        # place_order_v2(...) and get_order_by_client_id(). alert:
        # callable(kind, detail) or None. balance_fn: () -> dict of
        # currency totals, or None when unavailable (design 7.2).
        # pre_persist: optional callable(order) -> bool invoked before
        # sending an exit order to the exchange.
        self.api = api
        self.alert = alert
        self.coin = coin
        self.balance_fn = balance_fn
        self.pre_persist = pre_persist
        self.orders = {}  # local_id -> record dict
        self.corrupt_records = []  # orders.json unkeyed/non-dict rows preserved
        self.sidecar_corrupt_records = []  # frozen sidecar-only bad rows
        self.corrupt_structure = None
        self.corrupt_structures = []

    def add_corrupt_structure(self, reason):
        if not reason:
            return
        if not self.corrupt_structure:
            self.corrupt_structure = reason
        if reason not in self.corrupt_structures:
            self.corrupt_structures.append(reason)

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
    def anomalous_orders(self):
        """Records without a valid state (never silently dropped)."""
        bad = []
        structures = list(self.corrupt_structures)
        if self.corrupt_structure and self.corrupt_structure not in structures:
            structures.insert(0, self.corrupt_structure)
        for struct in structures:
            bad.append({'state': None, 'corrupt': True,
                        'reason': struct})
        for key, order in self.orders.items():
            if not is_valid_order_record(order):
                if isinstance(order, dict):
                    bad.append(order)
                else:
                    bad.append({
                        'local_id': key if isinstance(key, str) else None,
                        'state': None, 'corrupt': True,
                        'raw_type': type(order).__name__,
                    })
        for rec in self.corrupt_records:
            if isinstance(rec, dict):
                bad.append(rec)
            else:
                bad.append({'state': None, 'corrupt': True,
                            'raw_type': type(rec).__name__})
        for rec in self.sidecar_corrupt_records:
            if isinstance(rec, dict):
                bad.append(rec)
            else:
                bad.append({'state': None, 'corrupt': True,
                            'raw_type': type(rec).__name__})
        return bad

    def has_anomalous_orders(self):
        return bool(self.anomalous_orders())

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
        # Fail closed on entry/general queries when any record lacks a valid
        # state, while leaving exit queries (signal_exit/stop_exit) unblocked.
        if kind is None or kind == 'entry':
            out.extend(self.anomalous_orders())
        return out

    def has_open(self, kind=None, position_id=None):
        return bool(self.open_orders(kind=kind, position_id=position_id))

    def get(self, local_id):
        return self.orders.get(local_id)

    # -- placing -------------------------------------------------------
    def place(self, side, kind, qty_or_total, position_id=None, local_id=None,
              pre_persist=None):
        """Place one market order. Returns (order or None, reason or None).

        kind: 'entry' | 'signal_exit' | 'stop_exit'. Entry is a market
        buy by KRW total (ord_type 'price'); exits are market sells by
        BTC quantity (ord_type 'market'). A duplicate open order for
        the same (kind, position_id) is refused with reason
        'duplicate_open_order'. A no-response result becomes UNKNOWN
        (may have filled, never reordered); an HTTP error response
        becomes FAILED (attempted once, never retried).
        """
        if (kind == 'entry' or side == 'bid') and self.has_anomalous_orders():
            return None, 'unknown_order_state'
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
            'coin': self.coin,
        }
        persist_cb = pre_persist if pre_persist is not None else self.pre_persist
        self.orders[order['local_id']] = order
        if persist_cb is not None and (
                kind in ('signal_exit', 'stop_exit') or side == 'ask'):
            order['pre_submit'] = True
            try:
                persisted = bool(persist_cb(order))
            except Exception:
                persisted = False
            if not persisted:
                self.orders.pop(order['local_id'], None)
                return None, 'intent_persist_failed'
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
        if not ok and not isinstance(result, dict):
            # No usable response (transport error, HTTP 5xx, empty or
            # unparseable body -- v1.1.6): the order may have filled.
            order['state'] = 'UNKNOWN'
            order['last_error'] = str(result)[:300]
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
        if not ok and not (isinstance(result.get('error'), dict)
                           and (result['error'].get('name')
                                or result['error'].get('message'))):
            # R1: an error reply that is not a real error object (e.g. an
            # empty {}) cannot confirm a rejection: keep it UNKNOWN.
            order['state'] = 'UNKNOWN'
            order['last_error'] = 'unconfirmed_error_reply'
            order['updated_at'] = _now_iso()
            self._log('order_submit', order, 'failed',
                      'no_response_maybe_filled')
            self._alert('order_unknown',
                        'order reply unclear, may have filled; no reorder')
            return order, 'no_response_maybe_filled'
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
            if not order['exchange_uuid']:
                # R1: a success reply without an order id cannot confirm
                # the order: UNKNOWN, resolved by the intent lookup.
                order['state'] = 'UNKNOWN'
                order['last_error'] = 'no_uuid_in_response'
                order['updated_at'] = _now_iso()
                self._log('order_submit', order, 'failed', 'no_uuid')
                self._alert('order_unknown', 'order id missing in response')
                return order, 'no_order_id_in_response'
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
        if not isinstance(order, dict):
            return order
        state = order.get('state')
        if not isinstance(state, str) or state not in OPEN_STATES:
            return order
        if self.v2:
            return self._poll_v2(order)
        exchange_uuid = order.get('exchange_uuid')
        if not exchange_uuid:
            if callable(getattr(self.api, 'get_orders', None)):
                return self._poll_v1_by_intent(order)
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

    def _match_intent_candidates(self, order, rows):
        """Find exchange orders matching an intent record lacking exchange_uuid."""
        known_uuids = {
            o.get('exchange_uuid') for o in self.orders.values()
            if isinstance(o, dict)
            and o.get('local_id') != order.get('local_id')
            and isinstance(o.get('exchange_uuid'), str)
            and o.get('exchange_uuid')
        }
        intent_ts = _parse_iso_ts(order.get('created_at'))
        req = _amount(order.get('qty_or_total'))
        coin = order.get('coin') or self.coin
        market = 'KRW-' + str(coin)
        local_id = order.get('local_id')
        matches = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            uid = row.get('uuid') or row.get('order_id')
            if not uid or uid in known_uuids:
                continue
            cid = row.get('client_order_id')
            if cid:
                if cid == local_id:
                    matches.append(row)
                continue
            if row.get('market') and row.get('market') != market:
                continue
            if (row.get('side') and order.get('side')
                    and row.get('side') != order.get('side')):
                continue
            row_ts = _parse_iso_ts(row.get('created_at'))
            if intent_ts is not None and row_ts is not None:
                if row_ts < intent_ts - 60.0 or row_ts > intent_ts + 300.0:
                    continue
            if req is not None and req > 0:
                if (order.get('side') == 'ask'
                        or order.get('kind') in ('signal_exit', 'stop_exit')):
                    row_vol = _amount(row.get('volume'))
                    if row_vol is None:
                        ev = _amount(row.get('executed_volume'))
                        rv = _amount(row.get('remaining_volume'))
                        if ev is not None and rv is not None:
                            row_vol = ev + rv
                        elif ev is not None:
                            row_vol = ev
                    if row_vol is not None:
                        tol = max(1e-8, req * 1e-4)
                        if abs(row_vol - req) > tol:
                            continue
                elif order.get('side') == 'bid':
                    row_price = (_amount(row.get('price'))
                                 or _amount(row.get('executed_funds')))
                    if row_price is not None:
                        tol = max(1.0, req * 1e-3)
                        if abs(row_price - req) > tol:
                            continue
            matches.append(row)
        return matches

    def _poll_v1_by_intent(self, order):
        """Resolve a v1 order lacking exchange_uuid via exchange order list."""
        coin = order.get('coin') or self.coin
        try:
            ok, result = self.api.get_orders('KRW-' + str(coin))
        except Exception as exc:
            order['lookup_errors'] = order.get('lookup_errors', 0) + 1
            order['state'] = 'UNKNOWN'
            order['last_error'] = 'intent_lookup_error:' + str(exc)[:200]
            order['updated_at'] = _now_iso()
            self._alert('order_unknown', 'order list lookup failed')
            return order
        if not ok or not isinstance(result, list):
            order['lookup_errors'] = order.get('lookup_errors', 0) + 1
            order['state'] = 'UNKNOWN'
            order['last_error'] = 'intent_lookup_failed'
            order['updated_at'] = _now_iso()
            self._alert('order_unknown', 'order list lookup failed')
            return order
        matches = self._match_intent_candidates(order, result)
        if len(matches) == 1:
            row = matches[0]
            uid = row.get('uuid') or row.get('order_id')
            order['exchange_uuid'] = uid
            order['lookup_errors'] = 0
            if uid and callable(getattr(self.api, 'get_order', None)):
                try:
                    ok2, detail = self.api.get_order(uid)
                    if ok2 and isinstance(detail, dict):
                        row = detail
                except Exception:
                    pass
            self._apply_status(order, row)
            return order
        order['lookup_errors'] = order.get('lookup_errors', 0) + 1
        order['state'] = 'UNKNOWN'
        order['updated_at'] = _now_iso()
        what = ('entry' if order.get('kind') == 'entry'
                or order.get('side') == 'bid' else 'exit')
        if not matches:
            order['last_error'] = 'no_exchange_uuid_0_candidates'
            self._alert('order_unknown',
                        '%s order not found in exchange list yet (0 candidates)'
                        % what)
        else:
            order['last_error'] = ('ambiguous_exchange_candidates_%d'
                                   % len(matches))
            self._alert('order_unknown',
                        '%s order ambiguous in exchange list (%d candidates)'
                        % (what, len(matches)))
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
        orders = [dict(o) if isinstance(o, dict) else copy.deepcopy(o)
                  for o in self.orders.values()]
        orders.extend(copy.deepcopy(r) for r in self.corrupt_records)
        return {'orders': orders}

    @classmethod
    def restore(cls, api, alert, saved, coin='BTC', balance_fn=None,
                pre_persist=None):
        obj = cls(api, alert, coin=coin, balance_fn=balance_fn,
                  pre_persist=pre_persist)
        if saved is None:
            return obj
        if not isinstance(saved, dict):
            obj.add_corrupt_structure('saved_not_' + type(saved).__name__)
            return obj
        if 'orders' not in saved:
            if saved:
                obj.add_corrupt_structure('orders_key_missing')
            return obj
        raw_orders = saved.get('orders')
        if not isinstance(raw_orders, list):
            obj.add_corrupt_structure('orders_not_' + type(raw_orders).__name__)
            return obj
        for order in raw_orders:
            if isinstance(order, dict):
                lid = order.get('local_id')
                if isinstance(lid, str) and lid:
                    obj.orders[lid] = dict(order)
                else:
                    obj.corrupt_records.append(copy.deepcopy(order))
            else:
                obj.corrupt_records.append(copy.deepcopy(order))
        return obj
