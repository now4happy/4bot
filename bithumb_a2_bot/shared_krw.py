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
            float(data['pool'])
            float(data['amount'])
            for coin in COINS:
                float(data['booked'][coin])
                for value in data['pending'][coin].values():
                    float(value)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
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

    def allocate(self, amount, pool_before, btc_cash):
        """Move `amount` from the untouched pool to ETH. Once only."""
        if self.load() is not None:
            raise SharedLedgerError('ETH is already allocated')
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

    def add_pending(self, coin, delta):
        """Record an order about to be sent. Returns its id, or None
        when ETH is not allocated (BTC alone: nothing to track)."""
        data = self.load()
        if data is None:
            return None
        key = uuid.uuid4().hex
        data['pending'][coin][key] = float(delta)
        self._save(data)
        return key

    def settle(self, coin, key, applied, remaining=0.0):
        """Book `applied` KRW (real result). Keep `remaining` pending."""
        if key is None:
            return
        data = self.load()
        if data is None:
            raise SharedLedgerError('shared ledger disappeared')
        data['booked'][coin] += float(applied)
        if remaining:
            data['pending'][coin][key] = float(remaining)
        else:
            data['pending'][coin].pop(key, None)
        self._save(data)

    @staticmethod
    def candidates(data, coin):
        """Every KRW amount `coin` may really hold right now."""
        deltas = list(data['pending'][coin].values())[-MAX_PENDING:]
        sums = [float(data['booked'][coin])]
        for delta in deltas:
            sums += [s + float(delta) for s in sums]
        return sums
