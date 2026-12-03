#!/usr/bin/env python3
"""Balance reconciliation for the A2 Keltner live bot.

The exchange balance is the source of truth; the local ledger (engine
cash/qty) must match it before any order is placed and at the start of
every poll. This is the primary fill confirmation (the 4bot pattern:
b_core has no order-status lookup, so fills are confirmed by the next
get_accounts() call).

    reconcile(local_cash, local_qty, exchange_accounts,
              krw_tolerance=None, qty_tolerance=None, krw_excess=0.0, coin='BTC')
              -> (ok, detail)

- The coin quantity (`coin`, default BTC) must match the exchange total (balance + locked)
  within qty_tolerance. Default: qty_tolerance_for(coin, local_qty) --
  BTC 1e-6; other coins max(1e-6, 0.1% of the ledger quantity).
- KRW rarely matches exactly (fees, slippage), so the KRW tolerance
  defaults to max(500 KRW, 0.5% of local cash). This is an initial
  value; see VERIFY.md section 10.
- krw_excess: KRW in the account that the bot never trades (recorded
  once at a clean live start: exchange KRW minus live capital). The
  expected exchange KRW is local_cash + krw_excess; the excess is
  carried in the bot state and restored after a restart, so a deposit
  or withdrawal by the user shows up as a mismatch. Default 0.0
  (no excess -- the old behaviour).
- A currency with no entry in the accounts list means zero: Bithumb
  omits zero-balance currencies from /v1/accounts (a clean account
  has no BTC entry). A missing entry is therefore treated as 0.0, not
  as an error; the diff checks still fail closed whenever the local
  side disagrees with the exchange.
- On mismatch: (False, detail) -- the caller must halt trading and
  alert (reconcile_mismatch). Never trade on a mismatched ledger.
"""


import math

from numeric_guard import NumericError, account_amounts, finite


def _account_total(accounts, currency):
    """Total (balance + locked) for one currency, or None on bad data.

    A currency with no entry means zero -- Bithumb omits zero-balance
    currencies from /v1/accounts -- so a missing entry returns 0.0.
    v1.0.8: an entry for this currency whose balance or locked value is
    NaN, infinite, negative or missing returns None (fail closed).
    """
    total = 0.0
    for acc in accounts or []:
        if not isinstance(acc, dict) or acc.get('currency') != currency:
            continue
        try:
            balance, locked = account_amounts(acc)
        except NumericError:
            return None
        total += balance + locked
    return total


QTY_TOLERANCE_ABS = 1e-6
QTY_TOLERANCE_REL = 0.001


def qty_tolerance_for(coin, qty):
    """Allowed gap between a ledger quantity and the exchange quantity.
    BTC keeps the absolute 1e-6."""
    if coin == 'BTC':
        return QTY_TOLERANCE_ABS
    return max(QTY_TOLERANCE_ABS, abs(float(qty)) * QTY_TOLERANCE_REL)


def reconcile(local_cash, local_qty, exchange_accounts,
              krw_tolerance=None, qty_tolerance=None, krw_excess=0.0, coin='BTC'):
    """v1.0.8: every input is checked as a finite number first. A NaN or
    infinite local value, tolerance, excess or exchange total makes the
    result (False, detail) with reason 'inputs_invalid' or
    'accounts_unparseable'. The old checks compared with `>`, which is
    always False for NaN and so passed silently."""
    detail = {
        'local_cash': None, 'local_qty': None,
        'exchange_krw': None, 'exchange_qty': None,
        'krw_tolerance': None, 'qty_tolerance': None,
        'krw_excess': None, 'expected_krw': None,
        'krw_diff': None, 'qty_diff': None, 'reason': None,
    }
    try:
        local_cash = finite(local_cash, 'local_cash')
        local_qty = finite(local_qty, 'local_qty', minimum=0.0)
        krw_excess = finite(krw_excess, 'krw_excess')
        if krw_tolerance is None:
            krw_tolerance = max(500.0, 0.005 * abs(local_cash))
        krw_tolerance = finite(krw_tolerance, 'krw_tolerance', minimum=0.0)
        if qty_tolerance is None:
            qty_tolerance = qty_tolerance_for(coin, local_qty)
        qty_tolerance = finite(qty_tolerance, 'qty_tolerance', minimum=0.0)
    except NumericError:
        detail['reason'] = 'inputs_invalid'
        return False, detail
    detail.update({
        'local_cash': local_cash, 'local_qty': local_qty,
        'krw_tolerance': krw_tolerance, 'qty_tolerance': qty_tolerance,
        'krw_excess': krw_excess,
        'expected_krw': local_cash + krw_excess,
    })
    exchange_krw = _account_total(exchange_accounts, 'KRW')
    exchange_qty = _account_total(exchange_accounts, coin)
    detail['exchange_krw'] = exchange_krw
    detail['exchange_qty'] = exchange_qty
    if exchange_krw is None or exchange_qty is None:
        detail['reason'] = 'accounts_unparseable'
        return False, detail
    krw_diff = exchange_krw - (local_cash + krw_excess)
    qty_diff = exchange_qty - local_qty
    detail['krw_diff'] = krw_diff
    detail['qty_diff'] = qty_diff
    if not (math.isfinite(krw_diff) and math.isfinite(qty_diff)):
        detail['reason'] = 'accounts_unparseable'
        return False, detail
    if abs(qty_diff) > qty_tolerance:
        detail['reason'] = 'qty_mismatch'
        return False, detail
    if abs(krw_diff) > krw_tolerance:
        detail['reason'] = 'krw_mismatch'
        return False, detail
    return True, detail
