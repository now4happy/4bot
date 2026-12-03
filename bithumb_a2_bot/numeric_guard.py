#!/usr/bin/env python3
"""Input validation for money, quantity and config numbers (v1.0.8 item 2).

Every number that decides a trade or a balance check passes through here
before it is used. NaN, +/-infinity, negative values where the domain
forbids them, booleans and missing values are rejected with NumericError
(a ValueError subclass), so callers fail closed.

Why it matters: Python comparisons with NaN are always False, so a check
written as `if diff > tol: fail` passes silently when diff is NaN.
"""

import math


class NumericError(ValueError):
    pass


def finite(value, name, minimum=None, maximum=None):
    """Return value as float. Raise NumericError unless it is a finite
    number within [minimum, maximum] (bounds optional, inclusive)."""
    if value is None:
        raise NumericError(name + ' missing')
    if isinstance(value, bool):
        raise NumericError(name + ' is a boolean')
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise NumericError(name + ' is not a number')
    if not math.isfinite(number):
        raise NumericError(name + ' is not finite')
    if minimum is not None and number < minimum:
        raise NumericError(name + ' below %s' % minimum)
    if maximum is not None and number > maximum:
        raise NumericError(name + ' above %s' % maximum)
    return number


def account_amounts(acc):
    """(balance, locked) of one /v1/accounts entry, both finite and >= 0.

    balance is required. locked may be absent or null: the existing
    fixtures and the bot treat that as zero, so it is accepted as 0.0.
    A present locked value must still be a finite non-negative number.
    """
    if not isinstance(acc, dict):
        raise NumericError('account entry is not an object')
    balance = finite(acc.get('balance'), 'balance', minimum=0.0)
    raw_locked = acc.get('locked')
    locked = 0.0 if raw_locked is None else finite(
        raw_locked, 'locked', minimum=0.0)
    return balance, locked


def check_config_numbers(cfg):
    """Validate the config values the trading math reads. Raises
    NumericError naming the first bad key. Called at load (BTC) and when
    the ETH config is built, so a bad ETH value refuses ETH only."""
    finite(cfg.get('fee'), 'fee', minimum=0.0, maximum=0.5)
    finite(cfg.get('slippage'), 'slippage', minimum=0.0, maximum=0.5)
    finite(cfg.get('risk'), 'risk', minimum=0.0, maximum=1.0)
    if float(cfg['risk']) <= 0.0:
        raise NumericError('risk must be above 0')
    finite(cfg.get('min_order'), 'min_order', minimum=0.0)
    if float(cfg['min_order']) <= 0.0:
        raise NumericError('min_order must be above 0')
    finite(cfg.get('capital'), 'capital', minimum=0.0)
    live = cfg.get('live')
    if live is None:
        # No live section at all: a paper-only config. Live numbers are
        # only read on the live path, so there is nothing to check here.
        # (The signal-driver test config is built this way.)
        return
    if not isinstance(live, dict):
        raise NumericError('live is not an object')
    cap = finite(live.get('capital'), 'live.capital', minimum=0.0)
    if cap <= 0.0:
        raise NumericError('live.capital must be above 0')
