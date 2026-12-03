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


def _account_total(accounts, currency):
    """Total (balance + locked) for one currency, or None on bad data.

    A currency with no entry means zero -- Bithumb omits zero-balance
    currencies from /v1/accounts -- so a missing entry returns 0.0.
    """
    total = 0.0
    for acc in accounts or []:
        if not isinstance(acc, dict) or acc.get('currency') != currency:
            continue
        try:
            total += float(acc.get('balance') or 0.0)
            total += float(acc.get('locked') or 0.0)
        except (TypeError, ValueError):
            return None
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
    local_cash = float(local_cash)
    local_qty = float(local_qty)
    krw_excess = float(krw_excess)
    if krw_tolerance is None:
        krw_tolerance = max(500.0, 0.005 * abs(local_cash))
    krw_tolerance = float(krw_tolerance)
    if qty_tolerance is None:
        qty_tolerance = qty_tolerance_for(coin, local_qty)
    qty_tolerance = float(qty_tolerance)
    exchange_krw = _account_total(exchange_accounts, 'KRW')
    exchange_qty = _account_total(exchange_accounts, coin)
    detail = {
        'local_cash': local_cash, 'local_qty': local_qty,
        'exchange_krw': exchange_krw, 'exchange_qty': exchange_qty,
        'krw_tolerance': krw_tolerance, 'qty_tolerance': qty_tolerance,
        'krw_excess': krw_excess,
        'expected_krw': local_cash + krw_excess,
        'krw_diff': None, 'qty_diff': None, 'reason': None,
    }
    if exchange_krw is None or exchange_qty is None:
        detail['reason'] = 'accounts_unparseable'
        return False, detail
    krw_diff = exchange_krw - (local_cash + krw_excess)
    qty_diff = exchange_qty - local_qty
    detail['krw_diff'] = krw_diff
    detail['qty_diff'] = qty_diff
    if abs(qty_diff) > qty_tolerance:
        detail['reason'] = 'qty_mismatch'
        return False, detail
    if abs(krw_diff) > krw_tolerance:
        detail['reason'] = 'krw_mismatch'
        return False, detail
    return True, detail
