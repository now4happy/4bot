#!/usr/bin/env python3
"""Shared KRW ledger for the two coins on one Bithumb account.

The account has ONE KRW balance. Once ETH is allocated, each coin's
reconciliation must know what the other coin really holds:

    exchange KRW = own ledger cash + untouched pool + other coin's booked KRW

booked KRW moves only by REAL order results (funds and fee), never by
the other coin's paper ledger, so a blocked, rejected or halted order on
one coin cannot make the other coin mismatch. An order in flight (or
UNKNOWN) is kept in `pending`; the other coin accepts both outcomes.

No money is ever lent between coins: this file only describes balances.
The file is written atomically; writing it the first time is the single
commit point of the ETH allocation.
"""

import json
import os
import uuid

from numeric_guard import NumericError, finite

FILENAME = 'krw_shared.json'
COINS = ('BTC', 'ETH')
MAX_PENDING = 8


class SharedLedgerError(Exception):
    pass


def other_coin(coin):
    return 'ETH' if coin == 'BTC' else 'BTC'


class SharedKrw:
    def __init__(self, base_dir):
        self.path = os.path.join(base_dir, FILENAME)

    def load(self):
        """The ledger dict, None if ETH was never allocated, or
        SharedLedgerError if the file exists but cannot be trusted."""
        if not os.path.exists(self.path):
            return None
        try:
            with open(self.path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            # v1.0.8: every amount must be a finite number. NaN passes the
            # `pool < amount` check (always False), so it is rejected here.
            finite(data['pool'], 'pool')
            finite(data['amount'], 'amount', minimum=0.0)
            for coin in COINS:
                finite(data['booked'][coin], 'booked')
                for value in data['pending'][coin].values():
                    finite(value, 'pending')
        except (OSError, ValueError, KeyError, TypeError, AttributeError,
                NumericError) as exc:
            raise SharedLedgerError('shared ledger unreadable: '
                                    + type(exc).__name__)
        return data

    def _save(self, data):
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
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

    def allocate(self, amount, pool_before, btc_cash):
        """Move `amount` from the untouched pool to ETH. Once only."""
        if self.load() is not None:
            raise SharedLedgerError('ETH is already allocated')
        try:
            amount = finite(amount, 'amount', minimum=0.0)
            pool_before = finite(pool_before, 'pool_before')
            btc_cash = finite(btc_cash, 'btc_cash')
        except NumericError as exc:
            raise SharedLedgerError('allocation input invalid: ' + str(exc))
        if amount <= 0.0:
            raise SharedLedgerError('allocation amount must be above 0')
        if pool_before < amount:
            raise SharedLedgerError('pool below allocation amount')
        self._save({'version': 1, 'amount': float(amount),
                    'pool_before': float(pool_before),
                    'pool': float(pool_before) - float(amount),
                    'booked': {'BTC': float(btc_cash), 'ETH': float(amount)},
                    'pending': {'BTC': {}, 'ETH': {}}})

    def set_pool(self, pool, coin, booked):
        """Only for a fresh restart of one coin (its state was removed)."""
        data = self.load()
        if data is None:
            return
        data['pool'] = float(pool)
        data['booked'][coin] = float(booked)
        data['pending'][coin] = {}
        self._save(data)

    def adjust_seed(self, coin, delta):
        """Move `delta` KRW between the pool and one coin's seed.

        Positive delta grows the coin's seed out of the pool; negative
        returns seed money to the pool. Booked KRW moves with it, so
        the reconciliation identity (exchange KRW = own cash + pool +
        other booked) is preserved. Returns the new pool. Raises
        SharedLedgerError when ETH was never allocated or the pool
        cannot cover a positive delta; nothing is written then."""
        data = self.load()
        if data is None:
            raise SharedLedgerError('ETH is not allocated')
        try:
            delta = finite(delta, 'seed delta')
        except NumericError as exc:
            raise SharedLedgerError('seed delta invalid: ' + str(exc))
        if delta > 0.0 and float(data['pool']) < delta:
            raise SharedLedgerError('pool below seed increase')
        data['pool'] = float(data['pool']) - delta
        data['booked'][coin] = float(data['booked'][coin]) + delta
        self._save(data)
        return data['pool']

    def add_pending(self, coin, delta, key=None):
        """Record an order about to be sent. Returns its id, or None
        when ETH is not allocated (BTC alone: nothing to track)."""
        data = self.load()
        if data is None:
            return None
        key = key or uuid.uuid4().hex
        try:
            data['pending'][coin][key] = finite(delta, 'delta')
        except NumericError as exc:
            raise SharedLedgerError('pending delta invalid: ' + str(exc))
        self._save(data)
        return key

    def settle(self, coin, key, applied, remaining=None):
        """Book the real result of one order, `applied` being its TOTAL
        so far: only the change since the last call is added, so calling
        again (next poll, after a restart) books nothing twice.

        remaining=True (order still open) keeps the not yet filled part of the
        original estimate pending; otherwise the pending entry is dropped.
        A key this ledger never saw is ignored."""
        if key is None:
            return
        data = self.load()
        if data is None:
            raise SharedLedgerError('shared ledger disappeared')
        try:
            applied = finite(applied, 'applied')
        except NumericError as exc:
            raise SharedLedgerError('settle input invalid: ' + str(exc))
        done = data.setdefault('applied', {})
        pending = data['pending'][coin]
        if key not in pending and key not in done:
            return
        before = done.get(key, 0.0)
        left = None
        if remaining and key in pending:
            left = pending[key] + before - applied
        if applied == before and left == pending.get(key):
            return
        data['booked'][coin] += applied - before
        done[key] = applied
        if left:
            pending[key] = left
        else:
            pending.pop(key, None)
        self._save(data)

    @staticmethod
    def candidates(data, coin):
        """Every KRW amount `coin` may really hold right now."""
        deltas = list(data['pending'][coin].values())[-MAX_PENDING:]
        sums = [float(data['booked'][coin])]
        for delta in deltas:
            sums += [s + float(delta) for s in sums]
        return sums
