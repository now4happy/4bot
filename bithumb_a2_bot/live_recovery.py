#!/usr/bin/env python3
"""Phase 2 recovery state (design v3.2 sections 2, 3, 8, 9).

Everything that must survive a crash lives in one file, pending.json,
written atomically (temp file + fsync + os.replace):

  exit_pending   EXIT_PENDING record (2.1), or None
  entry_pending  ENTRY_PENDING record (8.1), or None
  ledger         real-fill ledger of the current cycle (3.1), per local_id
  drift          cumulative drift in KRW (3.3) and its flags
  manual         reasons waiting for a person; never cleared automatically
  no_real_entries (v1.1.6 R2) every engine position whose real entry was
                 skipped (pause, entry block, balance read failure), keyed
                 by position id: its exit sells nothing and leaves no
                 EXIT_PENDING. Pruned only after state.json was saved, see
                 prune_no_real_entries().
  no_real_entry  (v1.1.6) the latest of those marks, the single-mark form
                 written before R2. Still read (and kept in step) so an
                 older pending.json, or an older bot, sees the same mark.
  alerted_anomalies (v1.1.6) order-record anomaly signatures already alerted,
                 so a restart alerts only new ones

Rules enforced here (not in the bot):
- A pending record is committed before the order it describes is sent.
- Entries are blocked while any pending record, manual reason or drift
  breach exists (2.2, 8.3, 3.3).
- The drift is reset only by reset_cycle(), which the bot calls when the
  exit is confirmed complete and the position is flat (3.3).
- Completion is decided by complete_exit(checks) with all of A~G True.
  The A~G definitions are PROVISIONAL (see VERIFY.md, Muse question 1).

Numbers fixed by the design: DRIFT_RATE 0.5%, DRIFT_FLOOR 5,000 KRW
(= min_order), 5 polls for balance and lookup failures (7.3, 7.4),
at most 3 exit orders per exit (7.6 remainder orders).
"""

import json
from datetime import datetime
import math
import os

from order_machine import TERMINAL_STATES
from reconcile import over_tolerance, qty_tolerance_for

DRIFT_RATE = 0.005
DRIFT_FLOOR = 5000.0
BALANCE_FAIL_LIMIT = 5      # 7.3
LOOKUP_FAIL_LIMIT = 5       # 7.4
MAX_EXIT_ORDERS = 3         # 7.6 remainder orders per exit, cap
COMPLETION_KEYS = ('A', 'B', 'C', 'D', 'E', 'F', 'G')
TERMINAL_OK = ('FILLED', 'CANCELLED')
# Q3: explicit terminal order states eligible for realized fee/funds settlement.
# FAILED orders may still carry partial execution details if reported, or 0.0.
FEE_SETTLE_STATES = TERMINAL_STATES  # ('FILLED', 'CANCELLED', 'FAILED', 'NOT_FOUND')


def _nonneg(value):
    """A finite number >= 0, or None (missing, NaN, infinite, negative)."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0.0:
        return None
    return number


def _blank():
    return {'exit_pending': None, 'entry_pending': None,
            'ledger': {'orders': {}, 'backfilled': False},
            'drift': {'total': 0.0, 'unknown': False},
            'manual': [],
            'no_real_entry': None,
            'no_real_entries': {},
            'alerted_anomalies': []}


class Recovery:
    def __init__(self, directory, coin='BTC', fee=0.0004):
        self.coin = coin
        self.fee = fee
        os.makedirs(directory, exist_ok=True)
        self.path = os.path.join(directory, 'pending.json')
        self.data = self._load()

    # -- persistence ---------------------------------------------------
    def _load(self):
        if not os.path.exists(self.path):
            return _blank()
        with open(self.path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        base = _blank()
        base.update({k: data[k] for k in base if k in data})
        return base

    def save(self):
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(json.dumps(self.data, ensure_ascii=False, indent=2))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        dir_path = os.path.dirname(os.path.abspath(self.path)) or '.'
        if hasattr(os, 'open'):
            try:
                dir_fd = os.open(dir_path, getattr(os, 'O_RDONLY', 0))
            except OSError:
                if os.name != 'posix':
                    return
                raise
            try:
                os.fsync(dir_fd)
            except OSError:
                if os.name != 'posix':
                    return
                raise
            finally:
                os.close(dir_fd)

    # -- pending records (2.1, 8.1) ------------------------------------
    @property
    def exit_pending(self):
        return self.data['exit_pending']

    @property
    def entry_pending(self):
        return self.data['entry_pending']

    def has_pending(self):
        return self.exit_pending is not None or self.entry_pending is not None

    def commit_entry(self, local_id, target_total, signal_time, position_id,
                     paper_qty, paper_price):
        if self.entry_pending is not None:
            raise RuntimeError('ENTRY_PENDING already present')
        # A real entry for this position: a stale "no real entry" mark of
        # the SAME position must never suppress its exit (R2: only that
        # mark; marks of other positions may still be replayed after a
        # failed state.json save and are pruned by prune_no_real_entries).
        self._drop_marks([str(position_id)] if position_id else [])
        self.data['entry_pending'] = {
            'local_id': local_id, 'target_total': target_total,
            'signal_time': str(signal_time), 'position_id': position_id,
            'lookup_failures': 0}
        self.register_order(local_id, 'entry', target_total,
                            paper_qty, paper_price)
        self.save()

    def clear_entry(self):
        self.data['entry_pending'] = None
        self.save()

    def commit_exit(self, exit_id, kind, target_qty, position_id, paper_price):
        if self.exit_pending is not None:
            raise RuntimeError('EXIT_PENDING already present')
        self.data['exit_pending'] = {
            'exit_id': exit_id, 'kind': kind, 'target_qty': target_qty,
            'position_id': position_id, 'local_ids': [],
            'paper_price': float(paper_price),
            'balance_failures': 0, 'lookup_failures': 0,
            'flags': []}
        self.save()

    def add_exit_order(self, local_id, qty, price):
        self.exit_pending['local_ids'].append(local_id)
        self.register_order(local_id, 'exit', qty, qty, price)
        self.save()

    def bump(self, which, field):
        pend = self.exit_pending if which == 'exit' else self.entry_pending
        if pend is None:
            return 0
        pend[field] = pend.get(field, 0) + 1
        self.save()
        return pend[field]

    def flag_exit(self, flag):
        pend = self.exit_pending
        if pend is not None and flag not in pend['flags']:
            pend['flags'].append(flag)
            self.save()
            return True
        return False

    def clear_exit(self):
        self.data['exit_pending'] = None
        self.save()

    # -- manual holds (never cleared automatically) --------------------
    def flag_manual(self, reason):
        if reason not in self.data['manual']:
            self.data['manual'].append(reason)
            self.save()
            return True
        return False

    def manual_reasons(self):
        return list(self.data['manual'])

    # -- skipped real entries (v1.1.6) ------------------------------------
    def _marks(self):
        """Position id -> mark, the R2 history plus a legacy single mark."""
        marks = self.data.get('no_real_entries')
        if not isinstance(marks, dict):
            marks = self.data['no_real_entries'] = {}
        legacy = self.data.get('no_real_entry')
        if (isinstance(legacy, dict) and legacy.get('position_id')
                and str(legacy['position_id']) not in marks):
            marks[str(legacy['position_id'])] = dict(legacy)
        return marks

    def _sync_legacy(self):
        marks = self.data.get('no_real_entries') or {}
        if not marks:
            self.data['no_real_entry'] = None
            return
        latest = max(marks)
        self.data['no_real_entry'] = dict(marks[latest], position_id=latest)

    def mark_no_real_entry(self, position_key, reason, when=None):
        """Record that the engine position `position_key` has no real
        coins (its real entry was never sent). Persisted; returns True
        when the mark is new. R2: a new mark never replaces an older
        one; each position keeps its own mark."""
        if not position_key:
            return False
        key = str(position_key)
        marks = self._marks()
        if key in marks:
            return False
        marks[key] = {'position_id': key, 'reason': str(reason)[:80],
                      'marked_at': str(when) if when else None}
        self._sync_legacy()
        self.save()
        return True

    def no_real_entry_for(self, position_key):
        if not position_key:
            return False
        return str(position_key) in self._marks()

    def no_real_keys(self):
        return sorted(self._marks())

    def _drop_marks(self, keys):
        marks = self._marks()
        gone = [k for k in keys if k in marks]
        for k in gone:
            del marks[k]
        legacy = self.data.get('no_real_entry')
        if gone or (isinstance(legacy, dict)
                    and str(legacy.get('position_id')) not in marks):
            self._sync_legacy()
        return bool(gone)

    def clear_no_real_entry(self, position_key=None):
        """Drop one position's mark, or all marks when no key is given."""
        keys = (list(self._marks()) if position_key is None
                else [str(position_key)])
        if self._drop_marks(keys):
            self.save()

    def prune_no_real_entries(self, keep_key, saved_upto):
        """R2: called right after state.json was written. The saved engine
        can replay only the exit of its own position (keep_key) and of
        positions opened after its last minute (saved_upto). Every other
        mark belongs to a position that can never exit again: drop it.
        Marks whose time cannot be read, or any mark when saved_upto is
        unknown, are kept (the safe side). After a successful save at most
        the current position's mark is left, so no size cap is needed.
        A failed pending.json write leaves the marks on disk (safe)."""
        if saved_upto is None:
            return False
        drop = []
        for key in list(self._marks()):
            if keep_key is not None and key == str(keep_key):
                continue
            try:
                when = datetime.fromisoformat(key)
            except (TypeError, ValueError):
                continue
            try:
                if when <= saved_upto:
                    drop.append(key)
            except TypeError:
                continue
        if self._drop_marks(drop):
            self.save()
            return True
        return False

    # -- order-record anomaly alerts (v1.1.6) -----------------------------
    def new_anomaly_sigs(self, sigs):
        """Return the signatures never alerted before and remember them."""
        known = self.data.setdefault('alerted_anomalies', [])
        if not isinstance(known, list):
            known = self.data['alerted_anomalies'] = []
        new = [s for s in sigs if s not in known]
        if new:
            known.extend(new)
            del known[:-200]
            self.save()
        return new

    # -- real-fill ledger (3.1) ----------------------------------------
    def register_order(self, local_id, kind, req, paper_qty, paper_price):
        self.data['ledger']['orders'][local_id] = {
            'kind': kind, 'req': float(req), 'paper_qty': float(paper_qty),
            'paper_price': float(paper_price), 'filled_qty': 0.0,
            'funds': 0.0, 'fee': 0.0, 'booked_terminal': False}

    def has_order(self, local_id):
        return local_id in self.data['ledger']['orders']

    def book(self, order):
        """Idempotent: book the executed part of one exchange order.

        v1.0.8: funds and fee are also booked when the executed quantity is
        unchanged. An exchange can report the same fill first and the
        money figures later (a correction). The quantity never moves
        backward, and a non-finite or negative figure is ignored (the
        fee check flags such an order separately).
        """
        rec = self.data['ledger']['orders'].get(order['local_id'])
        if rec is None:
            return False
        qty = _nonneg(order.get('filled_qty'))
        if qty is not None and qty + 1e-12 >= rec['filled_qty']:
            delta = qty - rec['filled_qty']
            if delta > 1e-12:
                rec['filled_qty'] = qty
                rec['funds'] = _nonneg(order.get('filled_funds')) or 0.0
                rec['fee'] = _nonneg(order.get('fee_paid')) or 0.0
            else:
                funds = _nonneg(order.get('filled_funds'))
                fee = _nonneg(order.get('fee_paid'))
                if funds is not None and order.get('filled_funds') is not None:
                    rec['funds'] = funds
                if fee is not None and order.get('fee_paid') is not None:
                    rec['fee'] = fee
        terminal = order['state'] in FEE_SETTLE_STATES
        if terminal and not rec['booked_terminal']:
            rec['booked_terminal'] = True
            self._book_drift(rec, order)
        self.save()
        return True

    def _book_drift(self, rec, order):
        """3.3: add the accepted difference, in KRW, to the drift."""
        real_qty = rec['filled_qty']
        avg = order.get('avg_price')
        if rec['kind'] == 'entry':
            paper_qty = rec['paper_qty']
            diff_qty = real_qty - paper_qty
        else:
            diff_qty = real_qty - rec['req']
        if real_qty <= 0:
            return
        if avg is None or avg <= 0:
            self.data['drift']['unknown'] = True
            return
        self.data['drift']['total'] += abs(diff_qty) * float(avg)

    def owned_qty(self):
        """Bot-owned quantity: entry fills minus exit fills (3.0)."""
        total = 0.0
        for rec in self.data['ledger']['orders'].values():
            if rec['kind'] == 'entry':
                total += rec['filled_qty']
            else:
                total -= rec['filled_qty']
        return total

    def cost_basis(self):
        """KRW cost of the open cycle: entry funds + fee."""
        return sum(r['funds'] + r['fee'] for r in
                   self.data['ledger']['orders'].values()
                   if r['kind'] == 'entry')

    def is_ledger_empty(self):
        return not self.data['ledger']['orders']

    def backfill(self, qty, price):
        """Pre-phase-2 open position: adopt the engine quantity once and
        mark it. The drift basis is then unknown (price is a reference)."""
        lid = 'backfill-' + str(len(self.data['ledger']['orders']))
        self.data['ledger']['orders'][lid] = {
            'kind': 'entry', 'req': float(qty * price),
            'paper_qty': float(qty), 'paper_price': float(price),
            'filled_qty': float(qty), 'funds': float(qty * price),
            'fee': 0.0, 'booked_terminal': True}
        self.data['ledger']['backfilled'] = True
        self.data['drift']['unknown'] = True
        self.save()

    # -- drift (3.3) ---------------------------------------------------
    def drift_threshold(self):
        return max(self.cost_basis() * DRIFT_RATE, DRIFT_FLOOR)

    def drift_over(self):
        return (self.data['drift']['unknown']
                or self.data['drift']['total'] > self.drift_threshold())

    def drift_snapshot(self):
        return {'total': self.data['drift']['total'],
                'threshold': self.drift_threshold(),
                'unknown': self.data['drift']['unknown']}

    def reset_cycle(self):
        """Only after a confirmed flat exit (3.3): clear ledger and drift."""
        self.data['ledger'] = {'orders': {}, 'backfilled': False}
        self.data['drift'] = {'total': 0.0, 'unknown': False}
        self.save()

    # -- entry gate (2.2, 3.3, 8.3, 9.1) -------------------------------
    def entry_block_reason(self):
        if self.exit_pending is not None:
            return 'exit_pending'
        if self.entry_pending is not None:
            return 'entry_pending'
        if self.data['manual']:
            return 'manual:' + self.data['manual'][0]
        if self.drift_over():
            return 'cumulative_drift'
        return None


def exit_quantity(owned, avail, tol):
    """4.1: sell min(available, bot-owned). Returns (qty, excess).
    excess = exchange holds more than the bot owns (4.3): never sold."""
    qty = min(avail, owned)
    # v1.1.7 (R2): exactly the tolerance is not excess (float rounding).
    excess = avail > owned and over_tolerance(avail - owned, tol,
                                              avail, owned)
    return max(qty, 0.0), excess


def complete_exit(checks):
    """2.3: all of A~G must be True. Returns (ok, missing_keys)."""
    missing = [k for k in COMPLETION_KEYS if not checks.get(k)]
    return (not missing), missing


def owned_tolerance(coin, qty):
    return qty_tolerance_for(coin, max(qty, 0.0))
