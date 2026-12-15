#!/usr/bin/env python3
"""A2 Keltner live bot (paper by default, live behind gates).

Usage:
    python3 bot.py --config config.json            # resume from state, or bootstrap
    python3 bot.py --config config.json --bootstrap <parquet file or monthly dir>
    python3 bot.py --config config.json --once     # one poll cycle, then exit
    python3 bot.py --config config.json --live     # live mode (see gates below)

Paper mode (default): the original behaviour. No private endpoint is
ever called. LiveBroker cannot be constructed.

Live mode (--live): requires ALL THREE of --live, config live.enabled
true, and Bithumb API keys (env BITHUMB_ACCESS_KEY /
BITHUMB_SECRET_KEY or the bithumb.env file named by live.env_file).
Any one missing refuses to start. Startup gates, in order:
  (1) keys present,
  (2) GET /v1/orders/chance: the lookup must succeed and bid
      min_total must equal config min_order. The chance bid/ask fee is
      the exchange standard rate, so it is only logged, never compared:
      the first order goes out without a fee pre-check. The fee is
      verified on real fills instead: the realized fee rate of the coin's finished orders
      with executed funds (orders.json: TERMINAL_STATES) must be within
      5% of config fee (both cumulative and per settled order).
      Mismatch or startup gate failure on one coin blocks new entries
      for that coin only (cross-coin isolation); exits/monitoring
      continue for any confirmed holding,
  (2b) clean start: GET /v1/accounts must show no BTC/ETH above
      1e-8 and KRW at least live.capital (else block entries / refuse
      fresh allocation + alert clean_start_blocked; existing holdings
      are never auto-liquidated). KRW above live.capital is recorded
      once as krw_excess (exchange KRW minus live capital) and never
      traded; reconciliation expects exchange KRW to equal local cash +
      krw_excess,
  (3) balance reconciliation: local state vs exchange accounts and open
      orders (mismatch blocks entries while maintaining monitoring/exits
      for confirmed holdings),
  (4) bootstrap (config bootstrap.source: "parquet" default, "rest"
      = public v1 1-minute candles via bootstrap_rest.py).
A fresh live start warms the indicators up and then resets the paper
ledger to the exchange balances; if the exchange already holds BTC
the start is refused/blocked (a held position cannot be mapped to a
Keltner position with a stop).

In live mode, when the engine emits a fill (paper accounting, kept
as the strategy ledger), the bot places a real market order through
the order machine (bithumb_api.place_order): market buy by KRW total
for entries, market sell by BTC quantity for exits. Before every
order: kill switch, fail-safe, power and balance reconciliation are
checked. A failed or unanswered order (UNKNOWN) is never reordered;
entries halt (sticky) and the mismatch is alerted. Actual fills
(average price, quantity, fee) are written to the RL audit log, and
any divergence from the paper ledger is recorded there. The dust
policy is unchanged: a sell under 5,000 KRW is skipped and the
position is held.

- 1m candles arrive only after the minute closes, so in paper mode a stop
  fill is PRICED as the engine prices it (min(open, stop) of the minute
  that touched the stop) but is only LEARNED about ~1 minute later. A real
  deployment would need exchange stop orders or websocket ticks to match
  the backtest fill timing; see VERIFY.md.
- SIGINT/SIGTERM save state and exit cleanly.
"""

import argparse
import copy
import json
import math
import os
import signal
import sys
import time
import uuid
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import replay_log as RL  # noqa: E402
from alerts import AlertSender  # noqa: E402
from bithumb_api import BithumbApi  # noqa: E402
from bootstrap_rest import BootstrapError, bootstrap_rest  # noqa: E402
from broker import LiveBroker, PaperBroker  # noqa: E402
from failsafe import FailSafe  # noqa: E402
from feed import BithumbFeed, FeedError, SYMBOL_MARK, feed_url_for  # noqa: E402
from keltner_live import KeltnerEngine, floor_qty  # noqa: E402
from kill_switch import KillSwitch  # noqa: E402
from numeric_guard import (NumericError, account_amounts,  # noqa: E402
                           check_config_numbers, finite)
from order_machine import (OPEN_STATES, TERMINAL_STATES,  # noqa: E402
                           VALID_STATES, OrderMachine, is_valid_order_record)
from live_recovery import (BALANCE_FAIL_LIMIT, LOOKUP_FAIL_LIMIT,  # noqa: E402
                           MAX_EXIT_ORDERS, TERMINAL_OK, Recovery,
                           complete_exit, exit_quantity, owned_tolerance)
from reconcile import (FLOAT_SLACK, over_tolerance,  # noqa: E402
                       qty_tolerance_for, reconcile)
from shared_krw import (SharedKrw, SharedLedgerError,  # noqa: E402
                        other_coin)
from state import StateStore  # noqa: E402
from stop_monitor import StopMonitor  # noqa: E402
from ws_feed import BithumbWsFeed  # noqa: E402

try:
    from a2_panel import A2Panel, MultiCoinPanel  # noqa: E402
except ImportError:  # pragma: no cover
    A2Panel = MultiCoinPanel = None


MIN_SEED = 10000.0  # smallest seed (capital) the panel may set

# v1.1.6 (B8): the same alert (kind + text) is sent at most once per this
# many seconds; repeats in between are counted and the count is added to
# the next one that goes out.
ALERT_REPEAT_SECONDS = 3600

# Manual reasons about an exit. They do NOT stop selling by themselves
# (R1b: the sell behaviour is the same as e6bdcdf1). Whether the exit is
# really stopped is read from the state _drive_exit acts on, see
# Bot._exit_stop_state(). While an EXIT_PENDING exists and it is not
# really stopped, these show as "수동 확인 필요, 원인이 풀리면 매도".
EXIT_MANUAL = frozenset([
    'exit_locked_balance', 'exit_duplicate_open', 'exit_storage_frozen',
    'exit_lookup_limit', 'exit_unmatched_intent', 'exit_ambiguous_intent',
    'accounts_unavailable_exit', 'exit_persist_failed', 'excess_holding',
    'exit_order_failed', 'exit_order_not_found', 'exit_order_rejected',
    'exit_order_limit', 'ledger_flat_on_exit'])

# Reconciliation failures that are not a ledger mismatch: the balance
# could not be read at all. Entries pause while it lasts and resume
# by themselves once the read works again; a real mismatch (krw/qty)
# still halts until a person looks.
TRANSIENT_RECONCILE_REASONS = frozenset(['accounts_unavailable'])

COIN_STATE_OK = 'ok'
COIN_STATE_ENTRY_BLOCKED = 'entry_blocked'
COIN_STATE_MONITOR_RECOVERY = 'monitor_recovery'


def load_config(path):
    with open(path, 'r', encoding='utf-8') as f:
        cfg = json.load(f)
    if cfg.get('mode') != 'paper':
        raise SystemExit('refusing to run: mode is not "paper" (got '
                         + str(cfg.get('mode')) + ')')
    if cfg.get('strategy') != 'keltner':
        raise SystemExit('refusing to run: strategy is not "keltner"')
    try:
        check_config_numbers(cfg)
    except NumericError as exc:
        raise SystemExit('refusing to run: config number invalid: ' + str(exc))
    return cfg


def should_bootstrap(engine):
    """Whether a live start must warm the indicators from history.

    A fresh engine (just created, no minute processed yet) needs the
    bootstrap; a resumed engine already carries its indicator state
    (last_minute is set) and must not replay history over it. Keying
    this off the state file's existence is wrong: a paper state file
    can exist while the engine is fresh, and then the bootstrap would
    be skipped and the bot would sit unready for ~6 days (35 x 4H bars
    at live speed).
    """
    return engine.last_minute is None


def _real_number(value):
    """Return finite float if value is an int/float (not bool), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _fsync_dir(path):
    """Fsync parent directory of path so os.replace / unlink is durable."""
    dir_path = os.path.dirname(os.path.abspath(path)) or '.'
    if not hasattr(os, 'open'):
        return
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


def _atomic_write_json(path, data):
    """Atomically write JSON with file + parent directory fsync."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    _fsync_dir(path)


def _is_complete_sidecar_record(rec):
    """True only for complete, valid-state dict records from exit_intents.json."""
    if not is_valid_order_record(rec):
        return False
    lid = rec.get('local_id')
    if not isinstance(lid, str) or not lid:
        return False
    if rec.get('side') not in ('bid', 'ask'):
        return False
    kind = rec.get('kind')
    if not isinstance(kind, str) or not kind:
        return False
    qty = _real_number(rec.get('qty_or_total'))
    if qty is None or qty <= 0.0:
        return False
    return True


def _short_ident_prefix(value, limit=8):
    """Return a sanitized short prefix of an order identifier, or None."""
    if value is None or isinstance(value, (bool, dict, list, tuple, set)):
        return None
    text = str(value).strip()
    if not text:
        return None
    safe = ''.join(ch if (ch.isalnum() or ch in '-_.') else '?' for ch in text)
    return safe[:limit]


def _order_short_ident(order, fallback_key=None):
    """Extract (field_name, short_prefix) without exposing full identifiers."""
    for field in ('local_id', 'order_id', 'exchange_uuid',
                  'client_order_id', 'uuid', 'id'):
        if field in order:
            prefix = _short_ident_prefix(order.get(field))
            if prefix:
                return field, prefix
    if isinstance(fallback_key, str):
        prefix = _short_ident_prefix(fallback_key)
        if prefix:
            return 'local_id', prefix
    return 'id', 'none'


def _describe_bad_state(order):
    """Safe, bounded description of a missing or unrecognized order state."""
    if 'state' not in order:
        return 'missing'
    state = order.get('state')
    if state is None:
        return 'None'
    if not isinstance(state, str):
        return 'type:' + type(state).__name__
    stripped = state.strip()
    if not stripped:
        return 'empty'
    safe = ''.join(ch if (ch.isalnum() or ch in '-_.') else '?' for ch in stripped)
    return safe[:24]


def _booked_capital(owner, coin):
    """Amount booked for coin in the shared ledger, or None. owner is
    a Bot or the SharedKrw itself."""
    shared = getattr(owner, 'shared', owner)
    if shared is None or not coin:
        return None
    try:
        data = shared.load()
    except Exception:
        return None
    if not data:
        return None
    booked = (data.get('booked') or {}).get(coin)
    return float(booked) if booked is not None else None


def is_live_state(raw, engine, cfg, booked=None):
    """True when a state file was written by a live run.

    A paper state must never resume as live (wrong cash, no excess
    recorded). Capital alone proved that only while the seed could
    not change: a panel seed change sets capital to the new seed and
    books the same amount in the shared ledger. Accept the explicit
    live marker (written on every live persist), the config capital
    (states from before the marker), or the booked amount
    (seed-changed states from before the marker).
    """
    if isinstance(raw, dict) and raw.get('live'):
        return True
    if engine.capital == cfg['live']['capital']:
        return True
    return booked is not None and engine.capital == booked


def load_live_engine(bot, cfg, start_excess):
    """Load the engine for a live start: resume a live state file, or
    start fresh with live capital and the clean-start excess."""
    if bot.store.exists():
        try:
            raw = bot.store.load()
            engine = KeltnerEngine.from_state(raw)
        except Exception as exc:
            bot._alert('state_corrupt', 'state.json load failed: '
                       + type(exc).__name__ + ' ' + str(exc)[:200])
            raise
        if not is_live_state(raw, engine, cfg,
                             _booked_capital(bot, bot.coin)):
            engine = make_engine(cfg, live=True)
            engine.krw_excess = start_excess
        return engine
    engine = make_engine(cfg, live=True)
    engine.krw_excess = start_excess
    return engine


def is_live_resume(bot, cfg):
    """True when the state file is a warmed-up live ledger."""
    if not bot.store.exists():
        return False
    try:
        raw = bot.store.load()
        engine = KeltnerEngine.from_state(raw)
    except Exception:
        return False  # load_live_engine reports the corruption
    return (is_live_state(raw, engine, cfg,
                          _booked_capital(bot, bot.coin))
            and engine.last_minute is not None)


def strategy_params_line(cfg, coin):
    """One start-log line with the strategy parameters in use (v1.1.6 A12).
    Values are shown as configured; nothing is changed or checked here."""
    p = cfg.get('params', {}) if isinstance(cfg, dict) else {}
    return ('%s strategy params: ema_period=%s atr_period=%s multiplier=%s '
            'stop_atr=%s risk=%s fee=%s slippage=%s min_order=%s'
            % (coin, p.get('ema_period'), p.get('atr_period'),
               p.get('multiplier'), p.get('stop_atr'), cfg.get('risk'),
               cfg.get('fee'), cfg.get('slippage'), cfg.get('min_order')))


def make_engine(cfg, live=False):
    p = cfg['params']
    capital = cfg['live']['capital'] if live else cfg['capital']
    return KeltnerEngine(capital, cfg['fee'], cfg['slippage'],
                         cfg['min_order'], cfg['risk'], p['ema_period'],
                         p['atr_period'], p['multiplier'], p['stop_atr'],
                         keep_equity=False)


def bootstrap(engine, path):
    """Replay local 1m parquet minutes through the engine (warm-up only)."""
    import pandas as pd
    if os.path.isdir(path):
        files = sorted([os.path.join(path, f) for f in os.listdir(path)
                        if f.startswith('btc_1m_') and f.endswith('.parquet')])
        frames = [pd.read_parquet(f) for f in files]
        raw = pd.concat(frames, ignore_index=True) if frames else None
    else:
        raw = pd.read_parquet(path)
    if raw is None or len(raw) == 0:
        raise SystemExit('bootstrap: no data in ' + path)
    raw = raw.sort_values('time_kst')
    n = 0
    for row in raw.itertuples(index=False):
        t = row.time_kst
        if hasattr(t, 'to_pydatetime'):
            t = t.to_pydatetime()
        engine.process_minute(t, float(row.open), float(row.high),
                              float(row.low), float(row.close),
                              float(row.volume))
        n += 1
    return n


def eth_enabled(cfg):
    return bool(cfg.get('coins', {}).get('ETH', {}).get('enabled'))


def coin_config(cfg, coin):
    """The ETH config: the shared (BTC) config plus coins.ETH overrides.

    live.enabled is NOT inherited: ETH trades live only when
    coins.ETH.live.enabled is explicitly true.
    """
    out = json.loads(json.dumps(cfg))
    over = cfg.get('coins', {}).get(coin, {})
    out.setdefault('live', {})['enabled'] = False
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key].update(value)
        else:
            out[key] = value
    # v1.1.6 (A8): without its own feed.url the coin inherited the BTC
    # candle URL. A Bithumb candlestick URL is rebuilt for this coin; an
    # explicit coins.<coin>.feed.url is kept (and checked in Bot).
    feed = out.get('feed')
    over_feed = over.get('feed') if isinstance(over.get('feed'), dict) else {}
    if (isinstance(feed, dict) and 'url' not in over_feed
            and isinstance(feed.get('url'), str)
            and SYMBOL_MARK in feed['url']):
        head, tail = feed['url'].split(SYMBOL_MARK, 1)
        rest = tail.split('/', 1)[1] if '/' in tail else ''
        feed['url'] = (head + SYMBOL_MARK + coin.upper() + '_KRW'
                       + ('/' + rest if rest else ''))
    return out


def check_fee_gate(chance, cfg):
    """Check GET /v1/orders/chance: lookup success and min_total only.

    Returns (ok, reason). chance is the parsed response dict, or an
    error string when the lookup itself failed.

    The chance bid/ask fee is the exchange standard rate, NOT the
    account's effective rate, so it is never compared here. The fee
    rate is verified against real fills (check_fee_rate).
    """
    if not isinstance(chance, dict):
        return False, 'chance_lookup_failed'
    if cfg.get('live', {}).get('min_order_check', True):
        try:
            raw_min_total = chance['market']['bid']['min_total']
        except (KeyError, TypeError):
            return False, 'chance_missing_min_total'
        try:
            min_total = finite(raw_min_total, 'min_total')
        except NumericError:
            return False, 'chance_unparseable_min_total'
        try:
            min_order = finite(cfg.get('min_order'), 'min_order')
        except NumericError:
            return False, 'config_invalid_min_order'
        if abs(min_total - min_order) > 1e-9:
            return False, ('min_total_mismatch: min_total=%s '
                           'config_min_order=%s'
                           % (min_total, cfg['min_order']))
    return True, None


def log_chance_fee(chance, coin):
    """Record the chance (standard) fee once, for information only."""
    bid, ask = chance.get('bid_fee'), chance.get('ask_fee')
    print('%s chance standard fee (info only): bid_fee=%s ask_fee=%s'
          % (coin, bid, ask))
    try:
        RL.audit('chance_fee_info', coin=coin, bid_fee=bid, ask_fee=ask)
    except Exception:
        pass


FEE_RATE_TOLERANCE_REL = 0.05


def _order_fee_metrics(order):
    """Extract (funds, fee, valid) from one terminal order record.

    Q3: Only TERMINAL_STATES are considered. Open orders are excluded.
    FAILED orders with filled_funds <= 0 contribute 0 and are skipped;
    FAILED orders with partial executed funds > 0 are settled like any
    other terminal order with fills. Missing/negative/non-numeric fee_paid
    on a filled terminal order is flagged as invalid (valid=False).
    """
    if not isinstance(order, dict):
        return 0.0, 0.0, True
    if order.get('state') not in TERMINAL_STATES:
        return 0.0, 0.0, True
    # v1.0.8: funds and fee must be finite. NaN or infinity, and a negative
    # funds value, are invalid (never silently treated as a clean fill).
    try:
        funds = finite(order.get('filled_funds') or 0.0, 'filled_funds')
    except NumericError:
        return 0.0, 0.0, False
    if funds < 0.0:
        return 0.0, 0.0, False
    if funds <= 0:
        return 0.0, 0.0, True
    raw_fee = order.get('fee_paid')
    if raw_fee is None:
        return funds, 0.0, False
    try:
        fee = finite(raw_fee, 'fee_paid')
    except NumericError:
        return funds, 0.0, False
    if fee < 0.0:
        return funds, fee, False
    return funds, fee, True


def order_realized_fee_rate(order):
    """Realized fee rate for one settled terminal order with filled_funds > 0.

    Returns (rate_or_None, error_reason_or_None).
    """
    if not isinstance(order, dict) or order.get('state') not in TERMINAL_STATES:
        return None, None
    funds, fee, valid = _order_fee_metrics(order)
    if not valid:
        return None, 'invalid_fee_paid'
    if funds <= 0:
        return None, None
    return fee / funds, None


def realized_fee_rate(orders):
    """sum(fee_paid) / sum(filled_funds) over unique finished orders with
    filled_funds > 0 (a partly filled CANCELLED or FAILED order counts).
    Duplicate local_ids are deduplicated. Open orders are left out.
    None when there is no such order."""
    fee = funds = 0.0
    seen_ids = set()
    for order in orders:
        if not isinstance(order, dict):
            continue
        lid = order.get('local_id')
        if lid is not None:
            if lid in seen_ids:
                continue
            seen_ids.add(lid)
        o_funds, o_fee, valid = _order_fee_metrics(order)
        if not valid:
            # Treat missing/corrupt fee as 0.0 in sum so 0.0 fails rate check
            o_fee = max(o_fee, 0.0)
        if o_funds <= 0:
            continue
        funds += o_funds
        fee += o_fee
    return fee / funds if funds > 0 else None


def check_fee_rate(rate, cfg, funds=None):
    """Realized rate against config fee, relative tolerance 5%.
    For tiny fills where KRW fee rounding (e.g. 0.01 KRW) exceeds 5%
    relative tolerance, allow an absolute 0.01 KRW rounding slack when
    funds >= min_order (or provided funds > 0).
    Returns (ok, reason)."""
    expected = float(cfg['fee'])
    rel_tol = FEE_RATE_TOLERANCE_REL * expected
    if abs(rate - expected) <= rel_tol:
        return True, None
    if funds is not None and funds > 0:
        # Exchange fees on KRW markets can be truncated/rounded to 0.01 KRW
        round_tol = 0.01 / float(funds)
        if abs(rate - expected) <= max(rel_tol, round_tol):
            return True, None
    return False, ('fee_rate_mismatch: realized=%.6f config_fee=%s'
                   % (rate, cfg['fee']))


CLEAN_START_DUST = 1e-8


def check_clean_start(accounts, live_capital):
    """Clean-start gate (live mode only): the exchange must hold no
    BTC/ETH and at least live.capital KRW.

    A2 testing starts from a clean state: live.capital KRW of trading
    money. Existing BTC/ETH holdings are sold in a separate step (not
    by this bot -- this VM has no Bithumb keys); live mode must not
    start until the balance is clean. KRW above live.capital is
    allowed: the surplus (exchange KRW minus live capital) is recorded
    in detail as krw_excess and never traded -- the caller stores it
    in the engine state at start, and reconciliation expects exchange
    KRW to equal local cash + krw_excess. KRW below live.capital
    still refuses (there is not enough trading money).

    Returns (ok, reason, detail). reason names the offending coin(s)
    but never a quantity or amount; amounts live only in detail, and
    the caller writes detail to the RL audit log, never to an alert.
    detail['krw_excess'] is the recorded surplus (>= 0 when ok);
    detail['krw_diff'] is the same value, kept for the audit log.
    """
    detail = {'holdings': {}, 'exchange_krw': None,
              'live_capital': float(live_capital),
              'krw_excess': 0.0, 'krw_diff': None}
    if not accounts:
        return False, 'accounts_unavailable', detail
    # v1.0.8: the live capital itself must be a finite positive number.
    try:
        live_cap = finite(live_capital, 'live_capital', minimum=0.0)
    except NumericError:
        return False, 'config_invalid_live_capital', detail
    if live_cap <= 0.0:
        return False, 'config_invalid_live_capital', detail
    detail['live_capital'] = live_cap
    totals = {}
    for acc in accounts:
        if not isinstance(acc, dict) or 'currency' not in acc:
            continue
        if acc['currency'] not in ('KRW', 'BTC', 'ETH'):
            continue
        try:
            balance, locked = account_amounts(acc)
        except NumericError:
            return False, 'accounts_unparseable', detail
        totals[acc['currency']] = (totals.get(acc['currency'], 0.0)
                                   + balance + locked)
    detail['holdings'] = {c: totals.get(c, 0.0) for c in ('BTC', 'ETH')}
    detail['exchange_krw'] = totals.get('KRW')
    for coin in ('BTC', 'ETH'):
        if totals.get(coin, 0.0) > CLEAN_START_DUST:
            dirty = [c for c in ('BTC', 'ETH')
                     if totals.get(c, 0.0) > CLEAN_START_DUST]
            return False, 'dirty_holdings:' + ','.join(dirty), detail
    if 'KRW' not in totals:
        return False, 'accounts_missing_currency', detail
    detail['krw_excess'] = totals['KRW'] - live_cap
    detail['krw_diff'] = detail['krw_excess']
    if detail['krw_excess'] < 0.0:
        return False, 'krw_mismatch', detail
    return True, None, detail


class Bot:
    def __init__(self, cfg, state_dir, live=False, api=None, coin='BTC',
                 shared=None, tag=''):
        self.cfg = cfg
        self.coin = coin
        self.shared = shared  # SharedKrw, or None (single coin)
        self.tag = tag        # alert prefix when two coins run
        self.live = bool(live)
        self.store = StateStore(state_dir)
        self.state_dir = state_dir
        self.broker = PaperBroker(cfg['fee'], cfg['slippage'])
        try:
            feed_url = feed_url_for(cfg['feed'].get('url'), coin)
        except ValueError as exc:
            # v1.1.6 (A8): a REST candle URL for another coin would feed
            # this coin's engine the wrong market. Refuse this coin.
            raise SystemExit('refusing to start %s: %s' % (coin, exc))
        self.feed = BithumbFeed(feed_url, cfg['feed']['timeout'],
                                cfg['feed']['max_retries'])
        print(strategy_params_line(cfg, coin))
        self.engine = None
        self.logged_fills = 0
        self.logged_trades = 0
        self.logged_events = 0
        self.stop_requested = False
        # Real-time stop monitor + Telegram fault alerts (paper only).
        # The monitor never places an order; alerts never carry credentials.
        alerts_cfg = cfg.get('alerts', {})
        self.alerts = AlertSender(env_file=alerts_cfg.get('env_file'))
        self.monitor = StopMonitor()
        self.ws_feed = None
        self.feed_down = False
        self.ws_down = False
        self._ws_events_seen = 0
        self._logged_alerts = 0
        self._dust_alerted_for = None
        self.pending_events = []  # bot-level rows for events.jsonl
        self._alert_last = {}  # (kind, detail) -> [last sent ts, suppressed]
        # -- live-only state (paper mode never touches it) -------------
        self.power = True
        self.live_halted = False
        self.live_halt_reason = None
        self.coin_status = COIN_STATE_OK
        self._fee_halted = False  # fee mismatch already halted/alerted
        self._checked_fee_orders = set()  # Q4: per-order fee check dedup
        self._ws_stale = False
        self._failsafe_alerted = False
        self._pre_poll_cash = None
        self._pre_poll_qty = None
        self._pre_poll_pos_id = None  # engine position before this poll
        self.api = None
        self.machine = None
        self.recovery = None
        self._mismatch_alerted = set()
        self._order_state_alerted = set()
        self._orders_file_corrupt = False
        self._exit_intents_corrupt = False
        self._save_error = None
        self._save_error_alerted = set()
        self.kill_switch = None
        self.failsafe = None
        self.panel = None
        self._seed_request = None  # panel-queued seed, applied at poll
        self._balance_unavailable = False  # transient read failure
        self._orders_path = os.path.join(state_dir, 'orders.json')
        self._exit_intents_path = os.path.join(state_dir, 'exit_intents.json')
        if self.live:
            live_cfg = cfg.get('live', {})
            self.api = api or BithumbApi(env_file=live_cfg.get('env_file'))
            fs_cfg = cfg.get('failsafe', {})
            self.failsafe = FailSafe(
                fs_cfg.get('feed_error_limit', 3),
                fs_cfg.get('order_fail_limit', 1),
                fs_cfg.get('ws_stale_seconds', 120))
            ks_file = live_cfg.get('kill_switch_file', 'state/KILL_SWITCH')
            if not os.path.isabs(ks_file):
                ks_file = os.path.join(os.path.dirname(
                    os.path.abspath(state_dir)), ks_file)
            self.kill_switch = KillSwitch(ks_file)
            self.machine = OrderMachine(self.api, alert=self._alert,
                                        coin=coin,
                                        balance_fn=self._balance_totals,
                                        pre_persist=self._persist_exit_intent)
            self._load_orders()
            self.recovery = Recovery(state_dir, coin=coin,
                                     fee=cfg['fee'])
            self._recovery_adopt()
            self._check_order_records()
            manual_reasons = self.recovery.manual_reasons()
            if manual_reasons:
                self.live_halted = True
                if not self.live_halt_reason:
                    self.live_halt_reason = 'manual:' + str(manual_reasons[0])
                self._set_coin_status(COIN_STATE_MONITOR_RECOVERY)

    # -- live helpers --------------------------------------------------
    def _handle_order_save_error(self, which, exc):
        err_key = '%s:%s' % (which, type(exc).__name__)
        self._save_error = err_key
        self.live_halted = True
        if not self.live_halt_reason:
            self.live_halt_reason = 'order_save_failed'
        self._set_coin_status(COIN_STATE_MONITOR_RECOVERY)
        if self.recovery is not None:
            try:
                self.recovery.flag_manual('order_save_failed')
            except Exception:
                pass
        if err_key not in self._save_error_alerted:
            self._save_error_alerted.add(err_key)
            self._alert('order_save_failed',
                        '%s save failed (%s); entries halted'
                        % (which, type(exc).__name__))

    def _persist_exit_intent(self, order):
        """Persist pre-submit exit intent before any exchange sell API call."""
        if not isinstance(order, dict):
            return False
        if not (order.get('kind') in ('signal_exit', 'stop_exit')
                or order.get('side') == 'ask'):
            return True
        if self._orders_file_corrupt and self._exit_intents_corrupt:
            self._manual('exit_storage_frozen',
                         'both orders.json and exit_intents.json frozen')
            return False
        return bool(self._save_orders())

    def _register_checked_fee_order(self, order):
        if not isinstance(order, dict):
            return
        try:
            raw_funds = order.get('filled_funds')
            if isinstance(raw_funds, bool):
                return
            state = order.get('state')
            lid = order.get('local_id')
            if (isinstance(state, str) and state in TERMINAL_STATES
                    and float(raw_funds or 0.0) > 0
                    and isinstance(lid, str) and lid):
                self._checked_fee_orders.add(lid)
        except Exception:
            pass

    def _load_exit_intents(self):
        """Merge only complete, valid sidecar records into machine.orders.

        Incomplete/invalid rows stay out of machine.orders (preserved in
        sidecar_corrupt_records) and freeze exit_intents.json.
        """
        if self.machine is None or not os.path.exists(self._exit_intents_path):
            return
        try:
            with open(self._exit_intents_path, 'r', encoding='utf-8') as f:
                saved = json.load(f)
        except Exception as exc:
            self._exit_intents_corrupt = True
            self.machine.add_corrupt_structure(
                'exit_intents_load:' + type(exc).__name__)
            return
        if not isinstance(saved, dict) or not isinstance(saved.get('orders'), list):
            self._exit_intents_corrupt = True
            self.machine.add_corrupt_structure('exit_intents_invalid_shape')
            return
        for rec in saved['orders']:
            if not _is_complete_sidecar_record(rec):
                self._exit_intents_corrupt = True
                self.machine.sidecar_corrupt_records.append(
                    copy.deepcopy(rec) if isinstance(rec, (dict, list)) else rec)
                continue
            lid = rec['local_id']
            existing = self.machine.get(lid)
            if existing is None:
                self.machine.orders[lid] = dict(rec)
            elif (isinstance(existing, dict)
                  and existing.get('state') in OPEN_STATES
                  and rec.get('state') in TERMINAL_STATES):
                self.machine.orders[lid] = dict(rec)
            self._register_checked_fee_order(self.machine.get(lid))

    def _save_exit_intents(self):
        """Persist exit order records in a sidecar when orders.json is corrupt."""
        if self.machine is None or self._exit_intents_corrupt:
            return False
        exit_orders = [
            dict(o) for o in self.machine.orders.values()
            if isinstance(o, dict)
            and (o.get('kind') in ('signal_exit', 'stop_exit')
                 or o.get('side') == 'ask')
        ]
        if not exit_orders:
            return True
        try:
            _atomic_write_json(self._exit_intents_path, {'orders': exit_orders})
            return True
        except Exception as exc:
            self._handle_order_save_error('exit_intents.json', exc)
            return False

    def _load_orders(self):
        if self.machine is None:
            return
        if os.path.exists(self._orders_path):
            try:
                with open(self._orders_path, 'r', encoding='utf-8') as f:
                    saved = json.load(f)
            except Exception as exc:
                # Keep the damaged orders.json intact for manual inspection.
                self._orders_file_corrupt = True
                self.machine.add_corrupt_structure(
                    'orders_json_load:' + type(exc).__name__)
                self._load_exit_intents()
                return
            try:
                self.machine = OrderMachine.restore(
                    self.api, self._alert, saved, coin=self.coin,
                    balance_fn=self._balance_totals,
                    pre_persist=self._persist_exit_intent)
                if self.machine.corrupt_structure or self.machine.corrupt_structures:
                    self._orders_file_corrupt = True
                for o in self.machine.orders.values():
                    self._register_checked_fee_order(o)
            except Exception as exc:
                self._orders_file_corrupt = True
                if self.machine is not None:
                    self.machine.add_corrupt_structure(
                        'orders_restore:' + type(exc).__name__)
        self._load_exit_intents()

    def _save_orders(self):
        if self.machine is None:
            return True
        if self._orders_file_corrupt:
            return self._save_exit_intents()
        try:
            _atomic_write_json(self._orders_path, self.machine.state())
        except Exception as exc:
            self._handle_order_save_error('orders.json', exc)
            return False
        if (not self._exit_intents_corrupt
                and os.path.exists(self._exit_intents_path)):
            try:
                os.remove(self._exit_intents_path)
                _fsync_dir(self._exit_intents_path)
            except OSError as exc:
                self._handle_order_save_error('exit_intents.json', exc)
                return False
        return True

    def _set_coin_status(self, status):
        """Update per-coin operational status (ok / entry_blocked / monitor_recovery)."""
        if status == COIN_STATE_MONITOR_RECOVERY:
            self.coin_status = COIN_STATE_MONITOR_RECOVERY
        elif status == COIN_STATE_ENTRY_BLOCKED and self.coin_status == COIN_STATE_OK:
            self.coin_status = COIN_STATE_ENTRY_BLOCKED
        elif status == COIN_STATE_OK and not self.live_halted:
            self.coin_status = COIN_STATE_OK

    def fee_rate_gate(self):
        """Startup: verify the fee rate from this coin's own finished
        orders (both per-order and cumulative). Returns (ok, reason).
        No fill yet: skip. On a mismatch while a position or pending
        order exists, start is allowed with new entries blocked, so
        monitoring, stop and exits keep running."""
        if not self.cfg.get('live', {}).get('fee_check', True):
            return True, None
        orders = list(self.machine.orders.values())
        for order in orders:
            if not isinstance(order, dict) or order.get('state') not in TERMINAL_STATES:
                continue
            rate_one, err = order_realized_fee_rate(order)
            if err is not None:
                reason = 'fee_rate_mismatch: %s (%s)' % (
                    err, str(order.get('local_id', ''))[:8])
                if self._has_active_exposure():
                    self._halt_fee('at start with a position: ' + reason)
                    return True, None
                return False, reason
            if rate_one is not None:
                ok_one, reason_one = check_fee_rate(
                    rate_one, self.cfg, funds=order.get('filled_funds'))
                if not ok_one:
                    if self._has_active_exposure():
                        self._halt_fee('at start with a position: ' + reason_one)
                        return True, None
                    return False, reason_one
        rate = realized_fee_rate(orders)
        if rate is None:
            print(self.coin + ' fee rate check skipped: no fill yet; '
                  'every settled fill will be checked')
            return True, None
        ok, reason = check_fee_rate(rate, self.cfg)
        if ok or not self._has_active_exposure():
            return ok, reason
        self._halt_fee('at start with a position: ' + reason)
        return True, None

    def _inspect_position_exposure(self):
        """Q1: Determine whether this coin holds or may hold a position by
        cross-checking state.json, exchange accounts, and open/pending orders.

        Returns dict:
          state_readable: bool
          state_is_live: bool
          state_qty: float
          exchange_qty: float (or None if accounts unreadable)
          accounts_ok: bool
          has_open_orders: bool
          has_pending: bool
          confirmed_holding: bool
          uncertain: bool
          mismatch: bool
        """
        state_readable = False
        state_is_live = False
        state_qty = 0.0
        if self.store.exists():
            try:
                raw_state = self.store.load()
                eng = KeltnerEngine.from_state(raw_state)
                state_readable = True
                if (is_live_state(raw_state, eng, self.cfg,
                                  _booked_capital(self, self.coin))
                        and eng.last_minute is not None):
                    state_is_live = True
                    state_qty = float(eng.qty or 0.0)
            except Exception:
                state_readable = False

        accounts = self._exchange_accounts()
        accounts_ok = bool(accounts)
        exchange_qty = None
        if accounts_ok:
            try:
                exchange_qty = _holding(accounts, self.coin)
            except (TypeError, ValueError):
                accounts_ok = False
                exchange_qty = None

        has_open_orders = bool(self.machine and self.machine.open_orders())
        has_pending = bool(self.recovery and self.recovery.has_pending())
        owned_rec_qty = float(self.recovery.owned_qty()) if self.recovery else 0.0

        tol = qty_tolerance_for(self.coin, max(state_qty, owned_rec_qty,
                                               exchange_qty or 0.0))
        confirmed_holding = (
            (state_is_live and state_qty > CLEAN_START_DUST)
            or (accounts_ok and exchange_qty is not None
                and exchange_qty > CLEAN_START_DUST)
            or (owned_rec_qty > CLEAN_START_DUST)
            or has_open_orders
            or has_pending
        )
        uncertain = (
            (self.store.exists() and not state_readable)
            or (self.store.exists() and state_readable and not state_is_live
                and (state_qty > CLEAN_START_DUST
                     or (accounts_ok and exchange_qty is not None
                         and exchange_qty > CLEAN_START_DUST)))
            or not accounts_ok
        )
        mismatch = False
        if state_is_live and accounts_ok and exchange_qty is not None:
            if over_tolerance(state_qty - exchange_qty, tol,
                              state_qty, exchange_qty):
                mismatch = True
        elif not state_is_live and accounts_ok and exchange_qty is not None:
            if exchange_qty > CLEAN_START_DUST:
                mismatch = True

        return {
            'state_readable': state_readable,
            'state_is_live': state_is_live,
            'state_qty': state_qty,
            'exchange_qty': exchange_qty,
            'accounts_ok': accounts_ok,
            'has_open_orders': has_open_orders,
            'has_pending': has_pending,
            'confirmed_holding': confirmed_holding,
            'uncertain': uncertain,
            'mismatch': mismatch,
        }

    def _has_active_exposure(self):
        """True when state, exchange balance, or open/pending orders indicate
        an existing holding or in-flight order that requires exit monitoring."""
        info = self._inspect_position_exposure()
        return info['confirmed_holding']

    def _holds_saved_position(self):
        """Compatibility helper backed by multi-source exposure inspection."""
        return self._has_active_exposure()

    def _verify_fee_rate(self):
        """After a settled fill: check both the newly settled order's own
        realized fee rate (Q4) and the cumulative realized fee rate.
        A mismatch blocks new entries; exits still run."""
        if (self._fee_halted
                or not self.cfg.get('live', {}).get('fee_check', True)):
            return
        orders = list(self.machine.orders.values())
        for order in orders:
            if not isinstance(order, dict) or order.get('state') not in TERMINAL_STATES:
                continue
            lid = order.get('local_id')
            if lid is not None and lid in self._checked_fee_orders:
                continue
            rate_one, err = order_realized_fee_rate(order)
            if err is not None:
                if lid is not None:
                    self._checked_fee_orders.add(lid)
                self._halt_fee('after a fill (order %s): %s' % (
                    str(lid or '')[:8], err))
                return
            if rate_one is not None:
                if lid is not None:
                    self._checked_fee_orders.add(lid)
                ok_one, reason_one = check_fee_rate(
                    rate_one, self.cfg, funds=order.get('filled_funds'))
                if not ok_one:
                    self._halt_fee('after a fill (order %s): %s' % (
                        str(lid or '')[:8], reason_one))
                    return
        rate = realized_fee_rate(orders)
        if rate is None:
            return
        ok, reason = check_fee_rate(rate, self.cfg)
        if not ok:
            self._halt_fee('after a fill: ' + reason)

    def _halt_fee(self, detail):
        self._fee_halted = True
        self._set_coin_status(COIN_STATE_ENTRY_BLOCKED)
        self._halt_live('fee_rate_mismatch', 'live_fee_mismatch',
                        detail + '; entries blocked, exits continue')

    def _halt_live(self, reason, alert_kind, detail):
        """Block new live entries (sticky) and alert. Exits still run."""
        self.live_halted = True
        if not self.live_halt_reason:
            self.live_halt_reason = reason
        self._set_coin_status(
            COIN_STATE_MONITOR_RECOVERY if self._has_active_exposure()
            else COIN_STATE_ENTRY_BLOCKED)
        if self.failsafe is not None:
            self.failsafe.record_order_failure()
        self._alert(alert_kind, detail)

    def _exchange_accounts(self):
        if self.api is None:
            return []
        try:
            return self.api.get_accounts()
        except Exception:
            return []

    def _balance_totals(self):
        """Per-currency balance + locked, or None when unreadable.
        Used by the order machine's absence window (design 7.2)."""
        accounts = self._exchange_accounts()
        if not accounts:
            return None
        totals = {}
        try:
            for acc in accounts:
                if not isinstance(acc, dict) or 'currency' not in acc:
                    continue
                balance, locked = account_amounts(acc)
                totals[acc['currency']] = (
                    totals.get(acc['currency'], 0.0) + balance + locked)
        except (TypeError, ValueError):
            return None
        return totals

    def _reconcile_now(self, local_cash, local_qty):
        """One balance reconciliation. Returns (ok, detail).

        The recorded krw_excess (exchange KRW above live capital,
        stored in the engine state at a clean live start) is added to
        the expected exchange KRW: the bot only ever owns local_cash,
        the rest of the account is untouched money. Without an engine
        (not started yet) the excess is 0.0.
        """
        accounts = self._exchange_accounts()
        if not accounts:
            return False, {'reason': 'accounts_unavailable'}
        excess = 0.0
        if self.engine is not None:
            excess = float(getattr(self.engine, 'krw_excess', 0.0) or 0.0)
        try:
            data = self.shared.load() if self.shared is not None else None
        except SharedLedgerError:
            return False, {'reason': 'shared_ledger_unreadable'}
        if data is None:
            if self.coin != 'BTC':
                return False, {'reason': 'not_allocated'}
            return reconcile(local_cash, local_qty, accounts,
                             krw_excess=excess)
        # Two coins on one KRW balance (see shared_krw.py). The ledger
        # pool is the single source of truth for both coins: a panel
        # seed change moves pool money without touching the other
        # coin's recorded krw_excess, so that copy must not be read
        # here. (Start paths still keep krw_excess == pool.)
        excess = float(data['pool'])
        first = None
        for held in SharedKrw.candidates(data, other_coin(self.coin)):
            ok, detail = reconcile(local_cash, local_qty, accounts,
                                   krw_excess=excess + held, coin=self.coin)
            if ok:
                return ok, detail
            first = first or detail
        return False, first

    def clean_start_check(self):
        """Clean-start gate: GET /v1/accounts must show no BTC/ETH
        and at least live.capital KRW. Live mode only.

        Returns (ok, reason, detail). On failure the caller alerts
        clean_start_blocked (coin names only) and writes the amounts
        to the RL audit log only. On success detail['krw_excess'] is
        the surplus above live capital, to be recorded in the engine
        state at start (see main()).
        """
        accounts = self._exchange_accounts()
        return check_clean_start(
            accounts, self.cfg.get('live', {}).get('capital', 0))

    def _pool_available(self):
        """KRW a seed increase may draw from, or None when unknown."""
        if self.shared is not None:
            try:
                data = self.shared.load()
            except SharedLedgerError:
                return None
            if data is not None:
                return float(data['pool'])
        if self.engine is not None:
            return float(getattr(self.engine, 'krw_excess', 0.0) or 0.0)
        return None

    def _panel_snapshot(self):
        eng = self.engine
        pos = None
        price = None
        entry_level = exit_level = atr = None
        next_notional = next_risk = None
        unrealized_pct = None
        if eng is not None:
            if eng.forming is not None:
                price = eng.forming['close']
            elif eng.last_bar is not None:
                price = eng.last_bar['close']
            if eng.ready:
                # last_bar is not persisted: after a restart it is None
                # until the next 4H bar closes, but the EMA/ATR objects
                # are restored from state and hold the same values.
                mid = atr = None
                if eng.last_bar is not None:
                    mid = eng.last_bar['mid']
                    atr = eng.last_bar['atr']
                if mid is None and eng.ema.count >= eng.ema.n:
                    mid = eng.ema.value
                if atr is None and eng.atr.count >= eng.atr.n:
                    atr = eng.atr.value
                if mid is not None and atr is not None:
                    exit_level = mid
                    entry_level = mid + eng.multiplier * atr
            if eng.position is not None:
                p = eng.position
                pos = {'entry': p['entry'], 'stop': p['stop'],
                       'qty': p['qty']}
                if price and p['entry']:
                    unrealized_pct = (float(price) / float(p['entry'])
                                      - 1.0) * 100.0
            elif atr and price:
                equity = eng.cash + eng.qty * price
                dist = eng.stop_atr * atr
                if dist > 0 and equity > 0:
                    qty = eng.risk * equity / dist
                    qty = min(qty, eng.cash
                              / (price * (1.0 + eng.fee_rate)))
                    if qty > 0:
                        next_notional = qty * price
                        next_risk = qty * dist
        manual_reasons = (self.recovery.manual_reasons()
                          if self.recovery is not None else [])
        # v1.1.6 (B7): the real-ledger side, which can block entries or
        # stop an exit without any live_halted flag.
        entry_block = None
        exit_pending = False
        owned_qty = None
        no_real = False
        if self.recovery is not None:
            try:
                entry_block = self.recovery.entry_block_reason()
                exit_pending = self.recovery.exit_pending is not None
                owned_qty = self.recovery.owned_qty()
                no_real = self._no_real_exit(self._position_id())
            except Exception:
                entry_block = entry_block or 'ledger_unreadable'
        try:
            exit_stopped = self._exit_stop_state()
        except Exception:
            exit_stopped = []
        exit_waiting = (sorted(r for r in manual_reasons
                               if r in EXIT_MANUAL and r not in exit_stopped)
                        if exit_pending and not exit_stopped else [])
        return {
            'coin': self.coin,
            'live': self.live,
            'ready': bool(eng and eng.ready),
            'price': price,
            'entry_level': entry_level,
            'exit_level': exit_level,
            'atr': atr,
            'position': pos,
            'unrealized_pct': unrealized_pct,
            'capital': eng.capital if eng else None,
            'cash': eng.cash if eng else None,
            'qty': eng.qty if eng else None,
            'equity': (eng.cash + eng.qty * price
                       if eng and price else
                       (eng.cash if eng else None)),
            'next_buy_notional': next_notional,
            'next_buy_risk': next_risk,
            'risk': eng.risk if eng else None,
            'stop_atr': eng.stop_atr if eng else None,
            'fee_rate': eng.fee_rate if eng else None,
            'pool': self._pool_available(),
            'min_seed': MIN_SEED,
            'seed_pending': self._seed_request is not None,
            'paused': bool(self.kill_switch
                           and self.kill_switch.active()),
            'halted': bool(self.live_halted or self._fee_halted
                           or self.coin_status != COIN_STATE_OK
                           or manual_reasons or self._save_error
                           or entry_block),
            'entry_block': entry_block,
            'exit_pending': exit_pending,
            'exit_stopped': exit_stopped,
            'exit_waiting': exit_waiting,
            'exit_coins_left': bool(
                owned_qty is not None
                and owned_qty > owned_tolerance(self.coin, owned_qty)),
            'owned_qty': owned_qty,
            'no_real_position': no_real,
            'halt_reason': self.live_halt_reason,
            'fee_halted': bool(self._fee_halted),
            'manual_reasons': manual_reasons,
            'coin_status': self.coin_status,
            'save_error': self._save_error,
            'exits_blocked': bool(self._orders_file_corrupt
                                  and self._exit_intents_corrupt),
        }

    def _panel_history(self):
        fills = []
        if self.engine is not None:
            for fill in self.engine.fills[-15:]:
                fills.append({'time': fill['time'],
                              'side': fill['side'],
                              'qty': fill['qty'],
                              'price': fill['fill_price'],
                              'reason': fill['reason']})
        return fills

    def _toggle_power(self):
        self.power = not self.power
        try:
            RL.ev('state_change', 'master_power', 'ok', None, actor='user',
                  after=self.power)
        except Exception:
            pass
        return self.power

    # -- seed (capital) change from the panel ---------------------------
    def _seed_check(self, amount):
        """(ok, message) for a seed change to `amount`, checked
        against the current pool/cash. Pure check, nothing moves."""
        if not self.live:
            return False, '실전 모드에서만 시드를 바꿀 수 있어.'
        if self.engine is None:
            return False, '봇이 아직 시작되지 않았어.'
        if amount is None or amount != amount or amount in (
                float('inf'), float('-inf')):
            return False, '금액을 알아듣지 못했어.'
        amount = float(round(amount))
        if amount < MIN_SEED:
            return False, ('최소 %s부터 가능해.'
                           % format(int(MIN_SEED), ','))
        delta = amount - self.engine.capital
        if delta == 0:
            return False, '지금 시드와 같아.'
        if delta > 0:
            pool = self._pool_available()
            if pool is None:
                return False, '계좌 여유분을 확인하지 못했어.'
            if pool < delta:
                return False, ('계좌 여유분이 %s뿐이라 그만큼 늘릴 수 없어.'
                               % format(int(round(pool)), ','))
        elif self.engine.cash < -delta:
            return False, ('현금이 %s뿐이라 그만큼 줄일 수 없어. '
                           '보유분을 팔면 현금이 늘어나.'
                           % format(int(round(self.engine.cash)), ','))
        return True, ''

    def _request_seed(self, amount):
        """Panel action: validate and queue; applied at the next poll
        so the ledger, engine and reconciliation move together."""
        ok, message = self._seed_check(amount)
        if not ok:
            return False, message
        self._seed_request = float(round(amount))
        return True, '시드 변경 접수했어. 다음 점검 때 적용하고 알려줄게.'

    def _apply_seed_request(self):
        if self._seed_request is None:
            return
        amount = self._seed_request
        self._seed_request = None
        ok, message = self._seed_check(amount)
        if not ok:
            self._alert('seed_change_failed', message)
            return
        eng = self.engine
        old = eng.capital
        delta = amount - old
        try:
            if self.shared is not None and self.shared.load() is not None:
                new_pool = self.shared.adjust_seed(self.coin, delta)
                if self.coin == 'BTC':
                    eng.krw_excess = new_pool
            else:
                eng.krw_excess = float(eng.krw_excess or 0.0) - delta
        except SharedLedgerError as exc:
            self._alert('seed_change_failed',
                        '장부를 고치지 못했어 (' + str(exc) + ')')
            return
        eng.cash += delta
        eng.capital = amount
        self._persist()
        try:
            RL.ev('state_change', 'seed_change', 'ok', None,
                  actor='user', coin=self.coin, before=old, after=amount)
        except Exception:
            pass
        self._alert('seed_changed',
                    '시드 %s원 → %s원으로 바꿨어. 현금도 같이 조정했어.'
                    % (format(int(round(old)), ','),
                       format(int(round(amount)), ',')))

    def panel_hooks(self):
        return {
            'snapshot': self._panel_snapshot,
            'actions': {
                'pause': (lambda: self.kill_switch.activate()
                          if self.kill_switch else None),
                'resume': (lambda: self.kill_switch.deactivate()
                           if self.kill_switch else None),
                'request_seed': self._request_seed,
            },
            'get_history': self._panel_history,
        }

    def start_panel(self):
        """Start the Telegram panel thread if configured. Never raises."""
        if MultiCoinPanel is None or self.panel is not None:
            return False
        try:
            panel = MultiCoinPanel(
                {self.coin: self.panel_hooks()},
                env_file=self.cfg.get('alerts', {}).get('env_file'))
            if not panel.start():
                return False
            self.panel = panel
            return True
        except Exception:
            return False

    def stop_panel(self):
        if self.panel is not None:
            try:
                self.panel.stop()
            except Exception:
                pass
            self.panel = None

    # -- alerts / feeds ------------------------------------------------
    def _alert(self, kind, detail):
        """Send (or log, when Telegram is unconfigured) one fault alert.

        v1.1.6 (B8): an identical alert (same kind and text) within
        ALERT_REPEAT_SECONDS is not sent again; it is counted, and the
        count is shown on the next identical alert that goes out."""
        detail = self.tag + str(detail)
        key = (kind, detail)
        now = time.time()
        last = self._alert_last.get(key)
        if last is not None and now - last[0] < ALERT_REPEAT_SECONDS:
            last[1] += 1
            print('alert [' + kind + '] repeat suppressed: '
                  + str(detail)[:120])
            return False
        if last is not None and last[1]:
            detail += ' (같은 알림 %d번 생략)' % last[1]
        self._alert_last[key] = [now, 0]
        if len(self._alert_last) > 500:
            oldest = sorted(self._alert_last.items(),
                            key=lambda kv: kv[1][0])[:100]
            for k, _ in oldest:
                self._alert_last.pop(k, None)
        ok, reason = self.alerts.send(kind, detail, coin=self.coin)
        if not ok:
            print('alert [' + kind + '] not sent (' + reason + '): '
                  + str(detail)[:200])
        return ok

    def start_ws(self):
        """Start the websocket trade feed if enabled in config.

        The feed's on_trade callback is the stop monitor, so ticks are
        checked against the armed stop price as they arrive. If the feed
        cannot start, the bot keeps running on REST polling only.
        """
        ws_cfg = self.cfg.get('websocket', {})
        if not ws_cfg.get('enabled'):
            return False
        if self.ws_feed is not None:
            return True
        try:
            self.ws_feed = BithumbWsFeed(ws_cfg.get('url'),
                                         ws_cfg.get('symbol', self.coin + '_KRW'),
                                         on_trade=self.monitor.on_tick)
            self.ws_feed.start()
        except Exception as exc:
            print('websocket feed failed to start: ' + str(exc))
            self._alert('feed_disconnect', 'websocket start failed: '
                        + str(exc)[:200])
            self.ws_feed = None
            return False
        return True

    def stop_ws(self):
        """Stop the websocket feed if it is running."""
        if self.ws_feed is not None:
            self.ws_feed.stop()
            self.ws_feed = None
            return True
        return False

    def _sync_ws_events(self):
        """Turn new websocket feed events into alerts (transition only)."""
        if self.ws_feed is None:
            return
        events = self.ws_feed.events[self._ws_events_seen:]
        self._ws_events_seen = len(self.ws_feed.events)
        for ev in events:
            if ev['event'] == 'disconnected' and not self.ws_down:
                self.ws_down = True
                self._alert('feed_disconnect', 'websocket disconnected: '
                            + str(ev['detail'])[:200])
            elif ev['event'] == 'connected' and self.ws_down:
                self.ws_down = False
                self._alert('feed_reconnect', 'websocket reconnected')

    def _check_ws_stale(self):
        """Data-staleness detection: connected but quiet too long."""
        if self.ws_feed is None:
            return
        threshold = self.cfg.get('websocket', {}).get(
            'stale_after_seconds', 120)
        stale = self.ws_feed.is_stale(datetime.now(), threshold)
        if stale and not self._ws_stale:
            self._ws_stale = True
            if self.failsafe is not None:
                self.failsafe.record_ws_stale()
            self._alert('feed_stale', 'websocket quiet for over %ss; '
                        'falling back to REST polling' % threshold)
        elif not stale and self._ws_stale:
            self._ws_stale = False
            if self.failsafe is not None:
                self.failsafe.record_ws_ok()
            self._alert('feed_reconnect', 'websocket feed flowing again')

    def _position_id(self):
        """Engine position id: entry-time ISO string (no engine change)."""
        if self.engine is None or self.engine.position is None:
            return None
        t = self.engine.position['time']
        return t.isoformat() if hasattr(t, 'isoformat') else str(t)

    def _sync_monitor(self):
        """Arm/disarm the stop monitor and consume its stop_tick events."""
        if self.engine is None:
            return
        current_id = self._position_id()
        if self.engine.position is not None:
            self.monitor.arm(self.engine.position['stop'],
                             self.engine.position['time'], current_id)
        else:
            self.monitor.disarm()
        for ev in self.monitor.drain_events():
            if ev.get('position_id') != current_id:
                # Late tick from a closed position: drop it, but log it.
                self.pending_events.append(
                    {'time': ev['time'], 'event': 'stop_tick_dropped',
                     'side': '', 'notional': ev.get('notional', 0),
                     'reason': 'position_id_mismatch',
                     'position_id': ev.get('position_id')})
                print('dropped late stop_tick for closed position '
                      + str(ev.get('position_id')))
                continue
            self.pending_events.append(ev)
            tick = ev['time']
            stamp = tick.strftime('%Y-%m-%d %H:%M:%S') if hasattr(
                tick, 'strftime') else str(tick)
            self._alert('stop_triggered', 'tick ' + stamp + ' price '
                        + str(ev['notional']) + ' <= stop '
                        + str(ev.get('stop')))

    def load_or_bootstrap(self, bootstrap_path):
        if self.engine is not None:
            return 'ready'
        if self.store.exists():
            try:
                self.engine = KeltnerEngine.from_state(self.store.load())
            except Exception as exc:
                self._alert('state_corrupt', 'state.json load failed: '
                            + type(exc).__name__ + ' ' + str(exc)[:200])
                raise
            print('resumed from state: last_minute='
                  + str(self.engine.last_minute)
                  + ' ready=' + str(self.engine.ready)
                  + ' position=' + str(self.engine.position is not None))
            return 'resumed'
        self.engine = make_engine(self.cfg, live=self.live)
        source = self.cfg.get('bootstrap', {}).get('source', 'parquet')
        if self.coin != 'BTC':
            source = 'rest'  # the parquet loader reads BTC files only
        if source == 'rest':
            report = {}
            try:
                n = bootstrap_rest(self.engine, market='KRW-' + self.coin,
                                   report=report)
                self._report_bootstrap(report)
            except BootstrapError as exc:
                self._alert('state_corrupt', 'REST bootstrap failed: '
                            + str(exc)[:200])
                raise SystemExit('bootstrap refused: ' + str(exc))
            print('bootstrapped from REST: ' + str(n) + ' minutes, ready='
                  + str(self.engine.ready) + ', bars='
                  + str(self.engine.bars_completed))
        else:
            path = bootstrap_path or self.cfg['bootstrap']['parquet']
            n = bootstrap(self.engine, path)
            print('bootstrapped from ' + path + ': ' + str(n) + ' minutes, ready='
                  + str(self.engine.ready) + ', bars='
                  + str(self.engine.bars_completed))
        self._persist()
        return 'bootstrapped'

    def _report_bootstrap(self, report):
        """v1.1.6 (A5): log the warm-up length; alert when it is short of
        the target but above the minimum (the start goes on)."""
        if not isinstance(report, dict) or not report:
            return
        print('%s REST warm-up: %s of %s minutes%s' % (
            self.coin, report.get('minutes'), report.get('target'),
            (' (short: %s)' % report.get('reason')) if report.get('short')
            else ''))
        if report.get('short'):
            self._alert('bootstrap_short', '%s/%s minutes (%s)' % (
                report.get('minutes'), report.get('target'),
                report.get('reason')))

    def _drop_stale_no_real_mark(self):
        """R1/R2: prune "no real entry" marks only after state.json was
        written. Kept: the saved engine position's mark and any mark newer
        than the saved last minute (both can still be replayed after a
        restart). A pending.json write failure here keeps every mark."""
        rec = self.recovery
        if rec is None:
            return
        try:
            rec.prune_no_real_entries(self._position_id(),
                                      getattr(self.engine, 'last_minute',
                                              None))
        except Exception as exc:
            print('no-real-entry prune failed (marks kept): '
                  + type(exc).__name__)

    def _persist(self):
        state = self.engine.state()
        # Explicit live marker: after a panel seed change the capital
        # no longer equals config live.capital, and capital alone
        # must not make a live state look like a paper state.
        state['live'] = bool(self.live)
        self.store.save(state)
        self._drop_stale_no_real_mark()
        self.store.append_fills(self.engine.fills[self.logged_fills:])
        self.store.append_trades(self.engine.trades[self.logged_trades:])
        self.store.append_events(self.engine.log[self.logged_events:])
        # Bot-level events (stop_tick) and alert records go to the same
        # events.jsonl audit trail, after the engine's own events.
        if self.pending_events:
            self.store.append_events(self.pending_events)
            self.pending_events = []
        new_alerts = self.alerts.logged[self._logged_alerts:]
        if new_alerts:
            self.store.append_events(new_alerts)
            self._logged_alerts = len(self.alerts.logged)
        for fill in self.engine.fills[self.logged_fills:]:
            self.broker.record_fill(fill)
        self.logged_fills = len(self.engine.fills)
        self.logged_trades = len(self.engine.trades)
        self.logged_events = len(self.engine.log)
        self._save_orders()

    def _scan_new_log_alerts(self):
        """Alert once per new engine gap / dust-skip event."""
        for ev in self.engine.log[self.logged_events:]:
            if ev['event'] == 'gap' and ev.get('notional', 0) > 5:
                self._alert('data_gap', 'missed ' + str(ev['notional'])
                            + ' minutes at ' + str(ev['time']))
            if ev['event'] == 'skip' and self.engine.position is not None:
                pos_time = self.engine.position['time']
                if self._dust_alerted_for != pos_time:
                    self._dust_alerted_for = pos_time
                    self._alert('dust_held', 'sell skipped ('
                                + str(ev['reason']) + ') notional '
                                + str(ev['notional'])
                                + ' < min order; position held since '
                                + str(pos_time))

    # -- exits survive a mismatch (every coin except BTC) --------------
    def _exits_survive_mismatch(self):
        """Design 5.1: every coin, BTC included. Entries halt; exits run
        under the 4.1 quantity cap and the EXIT_PENDING record."""
        return True

    def _halt_mismatch_once(self, where, detail):
        reason = str(detail.get('reason'))
        if reason in TRANSIENT_RECONCILE_REASONS:
            # Not a mismatch: the balance read itself failed. Entries
            # stay blocked by the pre-order reconciliation while this
            # lasts, but nothing latches -- recovery is automatic.
            if not self._balance_unavailable:
                self._balance_unavailable = True
                self._alert('balance_unavailable',
                            'accounts read failed ' + where
                            + '; entries paused until it recovers')
            return
        self.live_halted = True
        self.live_halt_reason = self.live_halt_reason or 'reconcile_mismatch'
        self._set_coin_status(
            COIN_STATE_MONITOR_RECOVERY if self._has_active_exposure()
            else COIN_STATE_ENTRY_BLOCKED)
        if reason not in self._mismatch_alerted:
            self._mismatch_alerted.add(reason)
            self._alert('reconcile_mismatch', 'balance mismatch ' + where
                        + ': ' + reason + '; entries halted, exits continue')

    def _sellable_qty(self):
        """Quantity the exchange reports as available, floored to 1e-8.
        None when the accounts cannot be read."""
        accounts = self._exchange_accounts()
        if not accounts:
            return None
        try:
            total = sum(float(a.get('balance') or 0.0) for a in accounts
                        if isinstance(a, dict)
                        and a.get('currency') == self.coin)
        except (TypeError, ValueError):
            return None
        return floor_qty(total)

    # -- live execution ------------------------------------------------
    # -- phase 2 recovery (design 2, 3, 4, 7, 8, 9) --------------------
    def _manual(self, reason, detail):
        """Flag a condition that only a person may clear, halt entries."""
        if self.recovery.flag_manual(reason):
            self._alert('manual_hold', reason + ' ' + str(detail)[:200])
        self.live_halted = True
        self.live_halt_reason = self.live_halt_reason or reason
        self._set_coin_status(COIN_STATE_MONITOR_RECOVERY)

    def _has_anomalous_orders(self):
        return bool(self.machine and self.machine.has_anomalous_orders())

    def _collect_order_anomalies(self):
        """Inspect OrderMachine records for missing/unknown states or corrupt rows."""
        if self.machine is None:
            return []
        anomalies = []
        structures = list(getattr(self.machine, 'corrupt_structures', []) or [])
        if (self.machine.corrupt_structure
                and self.machine.corrupt_structure not in structures):
            structures.insert(0, self.machine.corrupt_structure)
        for struct in structures:
            s = str(struct)
            src = ('exit_intents.json'
                   if s.startswith('exit_intents') else 'orders.json')
            anomalies.append({
                'source': src,
                'sig': 'structure:' + s,
                'desc': '%s_invalid(%s)' % (src, s),
            })
        for key, order in self.machine.orders.items():
            if not isinstance(order, dict):
                key_prefix = _short_ident_prefix(key) if isinstance(key, str) else None
                tname = type(order).__name__
                anomalies.append({
                    'source': 'orders.json',
                    'sig': 'non_dict:%s:%s' % (key_prefix or '-', tname),
                    'desc': ('local_id=%s type=%s' % (key_prefix, tname)
                             if key_prefix else 'non_dict:' + tname),
                })
            elif not is_valid_order_record(order):
                field, prefix = _order_short_ident(order, fallback_key=key)
                state_desc = _describe_bad_state(order)
                anomalies.append({
                    'source': 'orders.json',
                    'sig': '%s:%s:%s' % (field, prefix, state_desc),
                    'desc': '%s=%s state=%s' % (field, prefix, state_desc),
                })
        for src_label, rows in (
                ('orders.json', self.machine.corrupt_records),
                ('exit_intents.json', getattr(self.machine,
                                              'sidecar_corrupt_records', [])),
        ):
            for idx, rec in enumerate(rows):
                if isinstance(rec, dict):
                    field, prefix = _order_short_ident(rec)
                    state_desc = _describe_bad_state(rec)
                    if prefix == 'none':
                        anomalies.append({
                            'source': src_label,
                            'sig': '%s:corrupt_dict#%d:%s' % (
                                src_label, idx, state_desc),
                            'desc': 'record#%d(no_id) state=%s' % (
                                idx, state_desc),
                        })
                    else:
                        anomalies.append({
                            'source': src_label,
                            'sig': '%s:%s:%s:%s' % (
                                src_label, field, prefix, state_desc),
                            'desc': '%s=%s state=%s' % (
                                field, prefix, state_desc),
                        })
                else:
                    tname = type(rec).__name__
                    anomalies.append({
                        'source': src_label,
                        'sig': '%s:corrupt_non_dict#%d:%s' % (
                            src_label, idx, tname),
                        'desc': 'record#%d(non_dict:%s)' % (idx, tname),
                    })
        return anomalies

    @staticmethod
    def _format_order_anomaly_detail(items, all_anomalies, exits_blocked=False):
        sources = []
        for item in all_anomalies:
            src = item.get('source') or 'orders.json'
            if src not in sources:
                sources.append(src)
        prefix = ('+'.join(sources) if sources else 'orders.json') + ' unknown state: '
        shown = [item['desc'] for item in items[:3]]
        extra = len(all_anomalies) - len(shown)
        summary = ', '.join(shown)
        if extra > 0:
            summary += ' (+%d more)' % extra
        tail = ('; entries & new exits halted'
                if exits_blocked else '; entries halted, exits continue')
        return prefix + summary + tail

    def _check_order_records(self):
        """Halt new entries and alert once if any order record lacks a valid state.

        Damaged records are never modified or deleted. Exits keep running
        unless both orders.json and exit_intents.json are frozen.
        """
        if not self.live or self.machine is None:
            return False
        anomalies = self._collect_order_anomalies()
        if not anomalies:
            return False
        self.live_halted = True
        if not self.live_halt_reason:
            self.live_halt_reason = 'order_state_unknown'
        self._set_coin_status(COIN_STATE_MONITOR_RECOVERY)
        had_prior_in_run = bool(self._order_state_alerted)
        new_items = []
        for item in anomalies:
            sig = item['sig']
            if sig not in self._order_state_alerted:
                self._order_state_alerted.add(sig)
                new_items.append(item)
        added_manual = False
        if self.recovery is not None:
            added_manual = self.recovery.flag_manual('order_state_unknown')
        # v1.1.6 (B8): the alerted signatures are kept in pending.json, so
        # after a restart a NEW anomaly is alerted even though the manual
        # flag was already set, and an old one is not alerted again.
        never_alerted = []
        if self.recovery is not None and new_items:
            try:
                fresh = set(self.recovery.new_anomaly_sigs(
                    [item['sig'] for item in new_items]))
                never_alerted = [i for i in new_items if i['sig'] in fresh]
            except Exception:
                never_alerted = list(new_items)
        if new_items and (added_manual or had_prior_in_run
                          or self.recovery is None or never_alerted):
            show = (new_items if (added_manual or had_prior_in_run
                                  or self.recovery is None)
                    else never_alerted)
            exits_blocked = bool(self._orders_file_corrupt
                                 and self._exit_intents_corrupt)
            self._alert('order_state_unknown',
                        self._format_order_anomaly_detail(
                            show, anomalies, exits_blocked=exits_blocked))
        return True

    def _recovery_adopt(self):
        """Restart (9): re-create records for pending orders the order
        file does not hold. They are resolved by lookup only."""
        rec = self.recovery
        ep = rec.entry_pending
        if ep is not None and self.machine.get(ep['local_id']) is None:
            self.machine.adopt(ep['local_id'], 'bid', 'entry',
                               ep['target_total'], ep.get('position_id'))
        ex = rec.exit_pending
        if ex is not None:
            for lid in ex['local_ids']:
                if self.machine.get(lid) is None:
                    led = rec.data['ledger']['orders'].get(lid, {})
                    self.machine.adopt(lid, 'ask', ex['kind'],
                                       led.get('req', 0.0), ex['exit_id'])
        if rec.has_pending():
            print('restart: PENDING present -> exit-only mode, no new entries')

    @staticmethod
    def _time_key(t):
        return t.isoformat() if hasattr(t, 'isoformat') else str(t)

    def _skip_entry(self, fill, why, alert_kind=None, alert_detail=None):
        """v1.1.6 (B1): the real entry for this engine fill is not sent.
        The engine still holds the position, so record (persisted) that
        it has no real coins: its exit then sells nothing. Alert once."""
        key = self._time_key(fill.get('time'))
        new = False
        try:
            if self.recovery.entry_pending is None:
                # R1: with an ENTRY_PENDING the replayed position may be
                # the one whose real order is in flight: never mark it.
                new = self.recovery.mark_no_real_entry(key, why,
                                                       fill.get('time'))
        except Exception as exc:
            print('no-real-entry mark failed: ' + type(exc).__name__)
        if alert_kind is not None:
            self._alert(alert_kind, alert_detail)
        if new:
            self._alert('entry_skipped', 'reason=' + str(why))
        print('entry skipped (' + str(why) + '): position ' + key
              + ' has no real coins')

    def _execute_live_fill(self, fill, expected_cash, expected_qty,
                           position_key=None):
        """Place the real order for one engine fill.

        Entry: ENTRY_PENDING is committed before the order (8.1).
        Exit: EXIT_PENDING is committed before the order (2.1) and sold
        as min(available, bot-owned) (4.1). Returns
        (ok, new_expected_cash, new_expected_qty).
        position_key: entry time (ISO) of the engine position an exit
        fill closes, when known (v1.1.6 B1).
        """
        side = 'bid' if fill['side'] == 'buy' else 'ask'
        reason = fill['reason']
        kind = ('entry' if reason == 'entry'
                else ('stop_exit' if reason == 'stop' else 'signal_exit'))
        if kind == 'entry':
            self._check_order_records()
            if not self.power:
                self._skip_entry(fill, 'power_off')
                return False, expected_cash, expected_qty
            if self.kill_switch is not None and self.kill_switch.blocks_entry():
                self._skip_entry(fill, 'paused')
                return False, expected_cash, expected_qty
            block = self.recovery.entry_block_reason()
            if (block is not None or self.live_halted
                    or (self.failsafe is not None
                        and self.failsafe.blocks_entry())):
                print('entry blocked: ' + str(block or 'halted'))
                self._skip_entry(fill, 'blocked:' + str(
                    block or self.live_halt_reason or 'failsafe'))
                return False, expected_cash, expected_qty
        ok, detail = self._reconcile_now(expected_cash, expected_qty)
        if not ok:
            if kind == 'entry':
                if str(detail.get('reason')) in (
                        TRANSIENT_RECONCILE_REASONS):
                    # Balance unreadable right now: skip this entry,
                    # do not latch a halt. The signal is gone, but the
                    # next one trades normally once reads recover.
                    self._halt_mismatch_once('before order', detail)
                    self._skip_entry(fill, 'balance_unavailable')
                    return False, expected_cash, expected_qty
                self._halt_live('reconcile_mismatch', 'reconcile_mismatch',
                                'balance mismatch before order: '
                                + str(detail.get('reason')))
                self._skip_entry(fill, 'reconcile_mismatch')
                return False, expected_cash, expected_qty
            self._halt_mismatch_once('before exit', detail)
        if kind == 'entry':
            return self._start_entry(fill, side, expected_cash, expected_qty)
        return self._start_exit(fill, kind, expected_cash, expected_qty,
                                position_key=position_key)

    def _start_entry(self, fill, side, expected_cash, expected_qty):
        qty_or_total = int(round(fill['qty'] * fill['fill_price']))
        if qty_or_total < self.cfg['min_order']:
            self._halt_live('below_min_order', 'order_failed',
                            'entry total below min order; ledger mismatch')
            return False, expected_cash, expected_qty
        expected_delta = -qty_or_total * (1.0 + self.cfg['fee'])
        local_id = uuid.uuid4().hex
        pos_id = self._position_id()
        self.recovery.commit_entry(local_id, qty_or_total, fill['time'],
                                   pos_id, fill['qty'], fill['fill_price'])
        if self.shared is not None:
            try:
                self.shared.add_pending(self.coin, expected_delta, local_id)
            except (SharedLedgerError, OSError):
                # Nothing was sent: keep ENTRY_PENDING, needs a person.
                self._manual('entry_not_sent', 'shared ledger write failed')
                return False, expected_cash, expected_qty
        order, err = self.machine.place(side, 'entry', qty_or_total,
                                        position_id=pos_id, local_id=local_id)
        if order is None:
            if err == 'unknown_order_state':
                self._check_order_records()
            else:
                self._manual('entry_duplicate', str(err))
            return False, expected_cash, expected_qty
        if order['state'] == 'FAILED':
            # Explicit rejection: no automatic rollback (decision 1).
            self.recovery.book(order)
            self._settle_shared(order)
            self._manual('entry_rejected', order.get('last_error'))
            return False, expected_cash, expected_qty
        if order['state'] == 'UNKNOWN':
            self._halt_live('order_unknown', 'order_unknown',
                            'entry status unknown; ENTRY_PENDING kept, '
                            'resolved by lookup on every poll; no reorder')
            return False, expected_cash, expected_qty
        order = self.machine.poll(order)
        self.recovery.book(order)
        self._settle_shared(order)
        self._verify_fee_rate()
        if self._entry_done(order):
            if self._cancel_fill_off(order, fill.get('qty')):
                return False, expected_cash, expected_qty
            self.recovery.clear_entry()
            self._alert_entry_filled(order)
            return self._entry_fill_result(order, fill,
                                           expected_cash, expected_qty)
        if order['state'] in ('SUBMITTED', 'PARTIAL'):
            # Still open: _resolve_pending finishes it. The expected
            # ledger advances by the executed part only.
            filled = order['filled_qty']
            if filled > 0:
                expected_cash -= order['filled_funds'] + order['fee_paid']
                expected_qty += filled
            return True, expected_cash, expected_qty
        if order['state'] == 'UNKNOWN':
            self._halt_live('order_unknown', 'order_unknown',
                            'entry status unknown after submit; no reorder')
            return False, expected_cash, expected_qty
        # NOT_FOUND or CANCELLED with no fill: nothing confirmed. The
        # position stays in the engine; a person decides (decision 1).
        self._manual('entry_' + order['state'].lower(),
                     order.get('last_error'))
        return False, expected_cash, expected_qty

    @staticmethod
    def _entry_done(order):
        """v1.1.6 (B2): an entry is finished and filled when it is FILLED,
        or CANCELLED with an executed part (a market buy by KRW total
        can end 'cancel' after spending all but a remainder)."""
        if not isinstance(order, dict):
            return False
        state = order.get('state')
        if state == 'FILLED':
            return True
        if state == 'CANCELLED':
            filled = _real_number(order.get('filled_qty'))
            return filled is not None and filled > 0.0
        return False

    def _cancel_fill_off(self, order, paper_qty):
        """R1 (B2): a CANCELLED entry with a fill outside the existing
        quantity tolerance is not taken as filled. ENTRY_PENDING stays and
        a manual check is flagged (shown on the panel). Tolerance values
        are unchanged (qty_tolerance_for). Returns True when off."""
        if not isinstance(order, dict) or order.get('state') != 'CANCELLED':
            return False
        filled = _real_number(order.get('filled_qty'))
        paper = _real_number(paper_qty)
        if filled is None or paper is None or paper <= 0.0:
            off = True
        else:
            off = over_tolerance(filled - paper,
                                 qty_tolerance_for(self.coin, paper),
                                 filled, paper)
        if off:
            self._manual('entry_ledger_mismatch',
                         'cancelled entry filled %s vs paper %s; '
                         'ENTRY_PENDING kept' % (filled, paper))
        return off

    def _alert_entry_filled(self, order):
        qty = _real_number(order.get('filled_qty'))
        avg = _real_number(order.get('avg_price'))
        detail = 'qty=%s avg=%s' % (
            ('%.8f' % qty) if qty is not None else '?',
            format(int(round(avg)), ',') if avg else '?')
        if order.get('state') == 'CANCELLED':
            detail += ' (rest of the order cancelled)'
        self._alert('entry_filled', detail)

    def _entry_fill_result(self, order, fill, expected_cash, expected_qty):
        filled = order['filled_qty']
        avg = order['avg_price']
        fee = order['fee_paid']
        try:
            RL.audit('live_fill', coin=self.coin, kind='entry', side='bid',
                     paper_qty=fill['qty'], paper_fill_price=fill['fill_price'],
                     paper_fee=fill['fee'], real_qty=filled,
                     real_avg_price=avg, real_fee=fee,
                     exchange_uuid=order.get('exchange_uuid'))
        except Exception:
            pass
        if filled <= 0 or (avg is not None and over_tolerance(
                filled - fill['qty'],
                qty_tolerance_for(self.coin, fill['qty']),
                filled, fill['qty'])):
            self.recovery.flag_manual('entry_ledger_mismatch')
            self._halt_live('ledger_mismatch', 'reconcile_mismatch',
                            'real fill differs from paper fill')
            return False, expected_cash, expected_qty
        expected_cash -= order['filled_funds'] + fee
        expected_qty += filled
        return True, expected_cash, expected_qty

    def _no_real_exit(self, position_key):
        """v1.1.6 (B1): True when this exit closes an engine position whose
        real entry was skipped AND the bot holds nothing real: no
        bot-owned quantity, no ENTRY_PENDING, no open entry order. Any
        sign of real coins keeps the normal exit path."""
        rec = self.recovery
        if not position_key or not rec.no_real_entry_for(position_key):
            return False
        if rec.entry_pending is not None or rec.exit_pending is not None:
            return False
        owned = rec.owned_qty()
        if owned > owned_tolerance(self.coin, owned):
            return False
        for o in self.machine.orders.values():
            if (isinstance(o, dict) and o.get('kind') == 'entry'
                    and o.get('state') in OPEN_STATES):
                return False
        return True

    def _start_exit(self, fill, kind, expected_cash, expected_qty,
                    position_key=None):
        rec = self.recovery
        if rec.exit_pending is not None:
            # 2.2 / 9.1: one exit at a time. The open EXIT_PENDING already
            # covers this position; the engine signal does not create one.
            print('exit signal ignored: EXIT_PENDING already present')
            return True, expected_cash, expected_qty
        if self._no_real_exit(position_key):
            # The real entry of this position was never sent: nothing to
            # sell, no backfill, no EXIT_PENDING. R1: the mark is NOT
            # cleared here. state.json still holds the position until
            # _persist() runs; a restart in between replays this exit and
            # must find the mark again. _persist() clears it once the
            # saved engine no longer holds this position.
            self._alert('no_real_exit', 'position ' + str(position_key)
                        + ' ' + kind)
            print('exit of a position without real coins: no order')
            return True, expected_cash, expected_qty
        if rec.is_ledger_empty() and fill['qty'] > 0:
            # Pre-phase-2 holding: adopt the quantity once, flagged.
            rec.backfill(fill['qty'], fill['fill_price'])
            self._alert('order_unknown', 'ledger backfilled from engine '
                        'quantity (no real fills recorded before phase 2)')
        owned = rec.owned_qty()
        if owned <= owned_tolerance(self.coin, owned):
            self._manual('ledger_flat_on_exit',
                         'exit signal but bot-owned quantity is zero')
            return False, expected_cash, expected_qty
        exit_id = 'exit:' + str(fill['time'])
        rec.commit_exit(exit_id, kind, owned, exit_id, fill['fill_price'])
        self._drive_exit()
        return True, expected_cash, expected_qty

    def _exit_reference_price(self, ex):
        """Real average of this exit's fills, else the signal price."""
        total_q = total_v = 0.0
        for lid in ex['local_ids']:
            o = self.machine.get(lid)
            if isinstance(o, dict):
                fq = _real_number(o.get('filled_qty'))
                ap = _real_number(o.get('avg_price'))
                if fq is not None and fq > 0.0 and ap is not None and ap > 0.0:
                    total_q += fq
                    total_v += fq * ap
        if total_q > 0:
            return total_v / total_q
        return float(ex['paper_price'])

    def _drive_exit(self, poll=True):
        """One step of an EXIT_PENDING (see _drive_exit_step), then the
        repeat alert while the exit is really stopped with coins held."""
        try:
            self._drive_exit_step(poll=poll)
        finally:
            self._remind_exit_stop()

    def _exit_stop_state(self):
        """R1b (B7): why the exit really sends no new sell until a person
        acts, read from the same state _drive_exit_step reads (not from the
        manual reason names). [] when it is not stopped, or is only waiting
        (open order, lock, balance read, storage) and sells again by itself.
        - an exit order record is invalid: returns before any sell
        - an exit order is FAILED / NOT_FOUND (rejected ones are FAILED):
          the loop returns at it on every poll (7.5, 7.2)
        - MAX_EXIT_ORDERS reached: no remainder order any more
        - ledger flat at the exit signal: nothing bot-owned, no EXIT_PENDING
        """
        rec = self.recovery
        if rec is None:
            return []
        ex = rec.exit_pending
        if ex is None:
            return (['ledger_flat_on_exit']
                    if 'ledger_flat_on_exit' in rec.manual_reasons() else [])
        orders = [self.machine.get(lid) for lid in ex['local_ids']]
        if any(o is not None and not is_valid_order_record(o)
               for o in orders):
            return ['order_state_unknown']
        if any(isinstance(o, dict) and o.get('state') in OPEN_STATES
               for o in orders):
            return []
        out = sorted(set('exit_order_' + o['state'].lower() for o in orders
                         if isinstance(o, dict)
                         and o.get('state') in ('FAILED', 'NOT_FOUND')))
        if out:
            return out
        if len(ex['local_ids']) >= MAX_EXIT_ORDERS:
            return ['exit_order_limit']
        return []

    def _remind_exit_stop(self):
        """R1b (N3): while the exit is really stopped and bot-owned coins
        are still held, alert every poll; _alert sends the same text at
        most once per ALERT_REPEAT_SECONDS (B8), so it repeats hourly
        instead of once."""
        rec = self.recovery
        if rec is None or rec.exit_pending is None:
            return
        try:
            stopped = self._exit_stop_state()
            owned = rec.owned_qty()
        except Exception:
            return
        if stopped and owned > owned_tolerance(self.coin, owned):
            self._alert('exit_stopped_holding', 'reason='
                        + ','.join(stopped)
                        + ' bot-owned coins still held; no sell until a '
                        'person checks')

    def _drive_exit_step(self, poll=True):
        """One step of an EXIT_PENDING: resolve its orders (7.1, 7.4),
        complete it if A~G hold, otherwise send the next remainder order
        (7.6) when the exchange allows it."""
        rec = self.recovery
        ex = rec.exit_pending
        if ex is None:
            return
        orders = [self.machine.get(lid) for lid in ex['local_ids']]
        for order in orders:
            if not isinstance(order, dict):
                continue
            cur_state = order.get('state')
            if poll and isinstance(cur_state, str) and cur_state in OPEN_STATES:
                self.machine.poll(order)
                cur_state = order.get('state')
            lid = order.get('local_id')
            if (isinstance(lid, str) and lid
                    and isinstance(cur_state, str)
                    and cur_state in VALID_STATES):
                rec.book(order)
            self._settle_shared(order)
            self._verify_fee_rate()
        invalid_exit_orders = [
            o for o in orders
            if o is not None and not is_valid_order_record(o)
        ]
        if invalid_exit_orders:
            self._check_order_records()
            return
        open_orders = [o for o in orders
                       if isinstance(o, dict) and o.get('state') in OPEN_STATES]
        if open_orders:
            for o in open_orders:
                last_err = str(o.get('last_error') or '')
                short_lid = str(o.get('local_id') or '')[:8]
                if last_err.startswith('ambiguous_exchange_candidates'):
                    self._manual('exit_ambiguous_intent', short_lid)
                elif (last_err == 'no_exchange_uuid_0_candidates'
                      or (last_err == 'no_exchange_uuid'
                          and o.get('pre_submit'))):
                    self._manual('exit_unmatched_intent', short_lid)
                elif o.get('lookup_errors', 0) >= LOOKUP_FAIL_LIMIT:
                    self._manual('exit_lookup_limit', short_lid)
            return
        for o in orders:
            if isinstance(o, dict) and o.get('state') in ('FAILED', 'NOT_FOUND'):
                # 7.5: no retry; 7.2: absence is a person's call.
                self._manual('exit_order_' + o.get('state').lower(),
                             o.get('last_error'))
                return
        if self._try_complete_exit():
            return
        owned = rec.owned_qty()
        if len(ex['local_ids']) >= MAX_EXIT_ORDERS:
            self._manual('exit_order_limit', 'remainder not sold')
            return
        accounts = self._exchange_accounts()
        if not accounts:
            if rec.bump('exit', 'balance_failures') >= BALANCE_FAIL_LIMIT:
                self._manual('accounts_unavailable_exit', 'no balance read')
            self._halt_mismatch_once('exit', {'reason': 'accounts_unavailable'})
            return
        avail, locked = _holding_split(accounts, self.coin)
        # v1.1.7 (BTC tolerance R1): the tolerance of a running exit comes
        # from the quantity the exit started with (target_qty, kept in
        # pending.json), not from the shrinking remainder.
        tol = self._exit_tolerance(ex, owned)
        if over_tolerance(locked, tol, locked, owned):
            rec.flag_exit('locked_balance')
            self._manual('exit_locked_balance', 'locked=%s' % locked)
            return
        if (locked > owned_tolerance(self.coin, 0.0)
                and rec.flag_exit('locked_wait')):
            # Inside the tolerance: no manual hold, the locked part is
            # never sold, and completion (F) waits until it is released.
            self._alert('exit_waiting_locked',
                        'locked=%.8f tolerance=%.8f basis=%.8f; not sold; '
                        'the exit completes once it is released'
                        % (locked, tol, self._exit_basis(ex, owned)))
        qty, excess = exit_quantity(owned, avail, tol)
        if excess:
            self._manual('excess_holding',
                         'exchange holds more than bot-owned; not sold')
        ref = self._exit_reference_price(ex)
        if floor_qty(qty) <= 0:
            # Nothing orderable (float noise below 1e-8 is not dust).
            # R1b: a bot-owned remainder at or above min order that the
            # exchange does not show as available keeps the exit pending
            # (as before); say so once instead of waiting silently.
            if (locked <= owned_tolerance(self.coin, 0.0)
                    and owned > owned_tolerance(self.coin, owned)
                    and not self._below_min_order(owned, ref)
                    and rec.flag_exit('remainder_unavailable')):
                self._alert('exit_waiting_remainder',
                            'bot-owned remainder %.8f, exchange available '
                            '%.8f locked %.8f: nothing to sell; the exit '
                            'stays pending (no new entries) until the '
                            'balance shows it or a person decides'
                            % (owned, avail, locked))
            return
        if self._below_min_order(qty, ref):
            if rec.flag_exit('dust'):
                self._alert('dust_held', 'exit remainder below min order: '
                            + str(qty) + ' ' + self.coin + ' (manual)')
            return
        qty = floor_qty(qty)
        if self._orders_file_corrupt and self._exit_intents_corrupt:
            self._manual('exit_storage_frozen',
                         'both orders.json and exit_intents.json frozen')
            return
        local_id = uuid.uuid4().hex
        rec.add_exit_order(local_id, qty, ex['paper_price'])
        if self.shared is not None:
            try:
                self.shared.add_pending(
                    self.coin, qty * ref * (1.0 - self.cfg['fee']), local_id)
            except (SharedLedgerError, OSError):
                # Exits are never blocked by the ledger.
                self._halt_live('shared_ledger', 'order_failed',
                                'shared ledger write failed')
        order, err = self.machine.place('ask', ex['kind'], qty,
                                        position_id=ex['exit_id'],
                                        local_id=local_id)
        if order is not None:
            self._save_orders()
        if order is None:
            if err == 'intent_persist_failed':
                self._manual('exit_persist_failed',
                             self._save_error or 'pre_submit_save_failed')
            else:
                self._manual('exit_duplicate_open', str(err))
            return
        if order['state'] == 'FAILED':
            rec.book(order)
            self._settle_shared(order)
            self._manual('exit_order_rejected', order.get('last_error'))
            return
        # UNKNOWN or open: resolved on the next poll, never re-sent.

    def _exit_basis(self, ex, owned):
        """v1.1.7 (BTC tolerance R1): the quantity a running exit started
        with (target_qty in pending.json, so it survives a restart and
        goes away with clear_exit). One fixed number per exit: split fills
        and remainder orders never add to it. Falls back to the current
        bot-owned quantity when the record has no usable value."""
        basis = _real_number(ex.get('target_qty')) if isinstance(ex, dict) else None
        if basis is None or basis < 0.0:
            basis = max(float(owned), 0.0)
        return basis

    def _exit_tolerance(self, ex, owned):
        """Quantity tolerance of a running exit: the approved
        max(1e-6, 0.1%) of the exit's starting quantity."""
        return owned_tolerance(self.coin, self._exit_basis(ex, owned))

    def _below_min_order(self, qty, ref):
        """v1.1.7 (R2): True when the order this quantity would become
        (floored to 1e-8, as _drive_exit_step sends it) is below
        min_order. Completion (C, dust) and the remainder order use this
        same test, so a remainder is either sold or closed, never both
        refused. Float rounding only is ignored: a notional of exactly
        min_order (4e-05 x 125,000,000 computed as 4999.999999999796)
        is not below it."""
        q = floor_qty(max(float(qty), 0.0))
        notional = q * float(ref)
        limit = float(self.cfg['min_order'])
        return notional < limit - FLOAT_SLACK * max(limit, abs(notional))

    def _residual_over(self, owned, tol, ex):
        """v1.1.7 (R2): the ledger residual is over the exit tolerance
        (float rounding ignored, see reconcile.over_tolerance)."""
        return owned > tol and over_tolerance(owned, tol, owned,
                                              self._exit_basis(ex, owned))

    def _report_exit_residual(self, owned, tol, basis, ex_qty, over=None):
        """v1.1.7 (BTC tolerance R1): never close an exit quietly with a
        gap. Log and alert what the ledger and the exchange still hold.

        - ledger residual inside the tolerance: written off by
          reset_cycle (the alert says how much);
        - ledger residual outside it (dust below min order): kept in the
          ledger, not written off (unchanged behaviour);
        - coins left on the exchange: not sold (not bot-owned, or locked,
          or below min order). The next balance check compares them with
          a zero ledger (tolerance 1e-6), so entries stay halted until a
          person decides."""
        floor = owned_tolerance(self.coin, 0.0)
        exch = _real_number(ex_qty)
        parts = []
        if over is None:
            over = owned > tol and over_tolerance(owned, tol, owned, basis)
        if over:
            parts.append('ledger residual %.8f kept (outside tolerance '
                         '%.8f, basis %.8f; not written off)'
                         % (owned, tol, basis))
        elif abs(owned) > 1e-12:
            parts.append('ledger residual %.8f written off (below min '
                         'order; inside tolerance %.8f, basis %.8f)'
                         % (owned, tol, basis))
        if exch is None:
            parts.append('exchange quantity unknown')
        elif exch > floor and over_tolerance(exch, floor, exch):
            parts.append('exchange still holds %.8f: not sold; the next '
                         'balance check uses a zero ledger (tolerance '
                         '%.8f) and halts entries until a person decides'
                         % (exch, floor))
        elif floor_qty(max(exch, 0.0)) > 0.0:
            # v1.1.7 (R2): at most 1e-6 is left (e.g. 0.0000005 after an
            # exit of 0.1 with 0.1000005 on the exchange). Shown too; the
            # next balance check still passes. Float noise below 1e-8 is
            # not a residual (no empty alert on a clean exit).
            parts.append('exchange still holds %.8f: not sold; within the '
                         'zero-ledger tolerance %.8f, the next balance '
                         'check passes' % (exch, floor))
        if not parts:
            return
        detail = '; '.join(parts)
        print('exit residual: ' + detail)
        self._alert('exit_residual', detail)

    def _try_complete_exit(self):
        """2.3 completion A~G. Provisional definitions: see VERIFY.md."""
        rec = self.recovery
        ex = rec.exit_pending
        orders = [self.machine.get(lid) for lid in ex['local_ids']]
        booked = all(rec.has_order(lid) and rec.data['ledger']['orders'][lid]
                     ['booked_terminal'] for lid in ex['local_ids'])
        owned = rec.owned_qty()
        tol = self._exit_tolerance(ex, owned)
        ref = self._exit_reference_price(ex)
        accounts = self._exchange_accounts()
        avail, locked = _holding_split(accounts, self.coin) if accounts else (0.0, 0.0)
        recon_ok = False
        recon_detail = {}
        if accounts:
            recon_ok, recon_detail = self._reconcile_now(
                self.engine.cash, self.engine.qty)
        over = self._residual_over(owned, tol, ex)
        is_dust = over and self._below_min_order(owned, ref)
        ex_qty = (recon_detail.get('exchange_qty')
                  if isinstance(recon_detail, dict) else None)
        recon_reason = (recon_detail.get('reason')
                        if isinstance(recon_detail, dict) else None)
        krw_diff = (recon_detail.get('krw_diff')
                    if isinstance(recon_detail, dict) else None)
        krw_tol = (recon_detail.get('krw_tolerance')
                   if isinstance(recon_detail, dict) else None)
        dust_ok = (
            is_dust
            and recon_reason == 'qty_mismatch'
            and isinstance(ex_qty, (int, float))
            and not isinstance(ex_qty, bool)
            and not over_tolerance(float(ex_qty) - owned, tol,
                                   float(ex_qty), owned)
            and isinstance(krw_diff, (int, float))
            and not isinstance(krw_diff, bool)
            and isinstance(krw_tol, (int, float))
            and not isinstance(krw_tol, bool)
            and abs(float(krw_diff)) <= float(krw_tol)
        )
        # v1.1.7 (BTC tolerance R1): the balance check against the engine
        # passes when the coin gap is inside the exit tolerance (basis =
        # the exit's starting quantity) and KRW is inside its own
        # unchanged tolerance. The residual is shown in exit_residual.
        qty_diff = (recon_detail.get('qty_diff')
                    if isinstance(recon_detail, dict) else None)
        tol_ok = (
            recon_reason == 'qty_mismatch'
            and _real_number(qty_diff) is not None
            and not over_tolerance(float(qty_diff), tol,
                                   ex_qty if _real_number(ex_qty) is not None
                                   else 0.0,
                                   self.engine.qty)
            and _real_number(krw_diff) is not None
            and _real_number(krw_tol) is not None
            and abs(float(krw_diff)) <= float(krw_tol)
        )
        checks = {
            'A': bool(orders) and all(isinstance(o, dict) and o.get('state') in
                                      TERMINAL_OK for o in orders),
            'B': bool(orders) and booked,
            # R1b: C is the rule of 2724ef47 (tolerance of the remainder
            # itself, or dust below min order). A remainder at or above
            # min order is never closed by the exit-start tolerance: it is
            # sold with a remainder order, or the exit waits as before.
            'C': (owned <= owned_tolerance(self.coin, owned)
                  or self._below_min_order(owned, ref)),
            'D': recon_ok or dust_ok or tol_ok,
            'E': bool(accounts) and not rec.data['manual'],
            'F': locked <= owned_tolerance(self.coin, 0.0),
            'G': self.engine.position is None and abs(self.engine.qty) < 1e-12,
        }
        ok, missing = complete_exit(checks)
        if not ok:
            return False
        basis = self._exit_basis(ex, owned)
        rec.clear_exit()
        if not over:
            rec.reset_cycle()  # 3.3: drift reset only when flat
        self._alert('exit_completed', '%s %s avg=%s%s' % (
            ex['kind'], ex['exit_id'],
            format(int(round(ref)), ',') if ref else '?',
            ' (dust left)' if over else ''))
        self._report_exit_residual(owned, tol, basis, ex_qty, over)
        self.pending_events.append({'time': datetime.utcnow(),
                                    'event': 'exit_completed',
                                    'side': 'ask', 'notional': 0,
                                    'reason': ex['kind'],
                                    'position_id': ex['exit_id']})
        print('exit completed: ' + ex['exit_id'])
        return True

    def _resolve_pending(self):
        """Every poll (design 6, 7.1, 7.4): re-query every open order,
        book real fills, and resolve ENTRY_PENDING and EXIT_PENDING."""
        if not self.live or self.recovery is None:
            return
        self._check_order_records()
        for order in list(self.machine.orders.values()):
            if not isinstance(order, dict):
                continue
            state = order.get('state')
            if isinstance(state, str) and state in OPEN_STATES:
                self.machine.poll(order)
            lid = order.get('local_id')
            if isinstance(lid, str) and lid and self.recovery.has_order(lid):
                cur_state = order.get('state')
                if isinstance(cur_state, str) and cur_state in VALID_STATES:
                    self.recovery.book(order)
                self._verify_fee_rate()
            self._settle_shared(order)
        ep = self.recovery.entry_pending
        if isinstance(ep, dict):
            ep_lid = ep.get('local_id')
            order = self.machine.get(ep_lid) if ep_lid else None
            if isinstance(order, dict):
                order_state = order.get('state')
                led = self.recovery.data['ledger']['orders'].get(ep_lid) or {}
                if (self._entry_done(order)
                        and self._cancel_fill_off(order,
                                                  led.get('paper_qty'))):
                    pass  # stays pending, manual check flagged
                elif self._entry_done(order):
                    self.recovery.clear_entry()
                    self._alert_entry_filled(order)
                    if (self.live_halted and self.live_halt_reason
                            in ('order_unknown', 'order_failed')
                            and not self.recovery.manual_reasons()
                            and not self._has_anomalous_orders()):
                        ok, _ = self._reconcile_now(self.engine.cash,
                                                    self.engine.qty)
                        if ok:
                            self.live_halted = False
                            self.live_halt_reason = None
                            self._set_coin_status(COIN_STATE_OK)
                            print('entry resolved as filled; halt cleared')
                elif order_state in ('NOT_FOUND', 'FAILED', 'CANCELLED'):
                    filled_qty = _real_number(order.get('filled_qty'))
                    if filled_qty is None or filled_qty <= 0.0:
                        self._manual('entry_' + order_state.lower(),
                                     order.get('last_error'))
        # Orders were looked up above: one lookup per order per poll, so
        # the 7.2 / 7.4 poll counts are real polls.
        self._drive_exit(poll=False)
        self._save_orders()

    def _settle_shared(self, order):
        """Book the real KRW result of one order in the shared ledger.
        Safe to call on every poll (the ledger books only the change).
        UNKNOWN, or a fill without funds data, stays pending (both
        outcomes accepted)."""
        if self.shared is None or not isinstance(order, dict):
            return
        local_id = order.get('local_id')
        state = order.get('state')
        side = order.get('side')
        if (not isinstance(local_id, str) or not local_id
                or not isinstance(state, str) or not state
                or state == 'UNKNOWN' or state not in VALID_STATES
                or side not in ('bid', 'ask')):
            return
        filled_qty = _real_number(order.get('filled_qty'))
        if filled_qty is None or filled_qty < 0.0:
            return
        if filled_qty > 0.0:
            filled_funds = _real_number(order.get('filled_funds'))
            if filled_funds is None or filled_funds <= 0.0:
                return
            funds = filled_funds
        else:
            funds = 0.0
        # No fee in the response: book the config fee, so the other
        # coin's view does not drift a little with every order.
        raw_fee = order.get('fee_paid')
        if raw_fee is None:
            fee = funds * self.cfg['fee']
        else:
            fee = _real_number(raw_fee)
            if fee is None or fee < 0.0:
                return
            if fee == 0.0:
                fee = funds * self.cfg['fee']
        applied = -(funds + fee) if side == 'bid' else funds - fee
        try:
            self.shared.settle(self.coin, local_id, applied,
                               state in OPEN_STATES)
        except (SharedLedgerError, OSError):
            self._halt_live('shared_ledger', 'order_failed',
                            'shared ledger write failed')

    def _execute_live_fills(self, new_fills):
        """Execute real orders for this poll's new engine fills."""
        expected_cash = self._pre_poll_cash
        expected_qty = self._pre_poll_qty
        # The engine position each exit closes: the one open before this
        # poll, or the latest entry inside this batch.
        position_key = self._pre_poll_pos_id
        for fill in new_fills:
            this_key = position_key
            if fill.get('side') == 'buy':
                this_key = self._time_key(fill.get('time'))
                position_key = this_key
            else:
                position_key = None
            try:
                ok, expected_cash, expected_qty = self._execute_live_fill(
                    fill, expected_cash, expected_qty,
                    position_key=this_key)
            except Exception as exc:
                # v1.0.8 (item 5): the old loop let this propagate and the
                # rest of the batch was lost (the engine had already moved
                # on). Keep going, and flag the fill for a person: it may
                # have reached the exchange, so it is never replayed.
                print('live fill failed: ' + type(exc).__name__)
                self._manual('live_fill_exception', type(exc).__name__)
                continue
            if not ok and not self._exits_survive_mismatch():
                break  # others: later exits in this batch still run
        self._save_orders()

    def poll_once(self):
        # A panel seed change applies here, before recovery and
        # reconciliation, so ledger/engine/balance move together.
        if self._seed_request is not None:
            try:
                self._apply_seed_request()
            except Exception as exc:
                print('seed change failed: ' + type(exc).__name__)
                self._alert('seed_change_failed',
                            '적용 중 오류가 났어 (' + type(exc).__name__
                            + ')')
        if self.live:
            self._check_order_records()
            try:
                self._resolve_pending()  # 6, 7: every poll, before new minutes
            except Exception as exc:
                # v1.0.8 (item 5): an exception in the recovery step used to
                # end the whole poll, so the minute loop, the signal and the
                # stop monitor stopped with it. The poll now goes on; the
                # manual flag blocks new entries until a person looks.
                print('recovery step failed: ' + type(exc).__name__)
                self._manual('recovery_exception', type(exc).__name__)
        try:
            minutes = self.feed.new_minutes(self.engine.last_minute)
        except FeedError as exc:
            print('feed error (will retry next poll): ' + str(exc))
            if self.live and self.failsafe is not None:
                if self.failsafe.record_feed_error():
                    self._alert('failsafe_halt',
                                'feed errors reached limit; entries halted')
            if not self.feed_down:
                self.feed_down = True
                self._alert('feed_disconnect', 'REST feed error: '
                            + str(exc)[:200])
            return 0
        if self.feed_down:
            self.feed_down = False
            self._alert('feed_reconnect', 'REST feed recovered')
        if self.live and self.failsafe is not None:
            self.failsafe.record_feed_ok()
        # Live poll-start reconciliation against the pre-poll ledger.
        if self.live:
            self._pre_poll_cash = self.engine.cash
            self._pre_poll_qty = self.engine.qty
            self._pre_poll_pos_id = self._position_id()
            ok, detail = self._reconcile_now(self._pre_poll_cash,
                                             self._pre_poll_qty)
            if not ok:
                # Design 6: every reason keeps the minute loop, the signal
                # and the stop running. Only entries halt.
                self._halt_mismatch_once('at poll start', detail)
            elif self._balance_unavailable:
                self._balance_unavailable = False
                self._alert('balance_recovered',
                            'accounts read ok again')
        new_fills_before = len(self.engine.fills)
        for (t, o, h, l, c, v) in minutes:
            self.engine.process_minute(t, o, h, l, c, v)
        self._scan_new_log_alerts()
        self._sync_monitor()
        self._sync_ws_events()
        self._check_ws_stale()
        if minutes:
            if self.live:
                new_fills = self.engine.fills[new_fills_before:]
                if new_fills:
                    self._execute_live_fills(new_fills)
            self._persist()
            print('processed ' + str(len(minutes)) + ' minutes to '
                  + str(minutes[-1][0]) + ' total fills='
                  + str(self.logged_fills) + ' position='
                  + str(self.engine.position is not None))
        return len(minutes)

    def run(self, once=False):
        self.start_ws()
        self.start_panel()
        poll = self.cfg['feed']['poll_seconds']
        while not self.stop_requested:
            poll_isolated(self)  # v1.1.6 (B10): an exception never ends the loop
            if once:
                break
            deadline = time.time() + poll
            while time.time() < deadline and not self.stop_requested:
                time.sleep(1)
        self.stop_ws()
        self.stop_panel()
        self._persist()
        print('stopped cleanly; state saved.')


def _holding_split(accounts, coin):
    """(available, locked) of one currency; a missing entry is zero.
    v1.0.8: a bad entry raises NumericError (a ValueError), never 0."""
    avail = locked = 0.0
    for acc in accounts or []:
        if isinstance(acc, dict) and acc.get('currency') == coin:
            balance, lock = account_amounts(acc)
            avail += balance
            locked += lock
    return avail, locked


def _holding(accounts, coin):
    """balance + locked of one currency (a missing entry is zero)."""
    avail, locked = _holding_split(accounts, coin)
    return avail + locked


def _refuse_eth(reason):
    raise SystemExit(reason)  # start_eth() alerts once


# Startup fee-gate reasons of BTC. They do not touch the shared KRW
# ledger, and cross-coin isolation keeps ETH running when BTC only fails
# its fee gate (test_fee_gate). Every other halt, and any unknown reason,
# blocks the ETH allocation (fail closed).
FEE_ONLY_HALT_PREFIXES = (
    'fee_rate_mismatch', 'min_total_mismatch', 'chance_lookup_failed',
    'chance_missing_min_total', 'chance_unparseable_min_total')


def _halt_blocks_allocation(bot):
    if not bot.live_halted:
        return False
    reason = str(bot.live_halt_reason or '')
    return not any(reason.startswith(p) for p in FEE_ONLY_HALT_PREFIXES)


def _account_snapshot(accounts):
    """(currency, balance, locked) for KRW/BTC/ETH, sorted. Raises
    NumericError on a bad entry (the caller refuses)."""
    rows = []
    for acc in accounts or []:
        if isinstance(acc, dict) and acc.get('currency') in ('KRW', 'BTC', 'ETH'):
            balance, locked = account_amounts(acc)
            rows.append((acc['currency'], balance, locked))
    return tuple(sorted(rows))


def _build_degraded_monitor_bot(cfg, state_dir, live, api, coin, shared, tag,
                                reason, alert_kind='live_fee_mismatch'):
    """Construct a Bot in entry-blocked / monitor-recovery mode when startup
    gates detect an issue on a coin that has (or may have) an active position,
    or when starting in isolated entry-blocked mode without a position."""
    b = Bot(cfg, state_dir, live=live, api=api, coin=coin,
            shared=shared, tag=tag)
    exposure = b._inspect_position_exposure()
    loaded = False
    if b.store.exists():
        try:
            raw = b.store.load()
            eng = KeltnerEngine.from_state(raw)
            if is_live_state(raw, eng, cfg, _booked_capital(b, coin)):
                b.engine = eng
                loaded = True
        except Exception:
            loaded = False
    if not loaded:
        b.engine = make_engine(cfg, live=True)
        ex_qty = exposure.get('exchange_qty') or 0.0
        if ex_qty > CLEAN_START_DUST:
            b.engine.qty = float(ex_qty)
            b.engine.cash = 0.0
    if shared is not None:
        try:
            data = shared.load()
            if data is not None and coin == 'BTC':
                b.engine.krw_excess = float(data['pool'])
        except Exception:
            pass
    b.live_halted = True
    b.live_halt_reason = reason
    if exposure['confirmed_holding']:
        b._set_coin_status(COIN_STATE_MONITOR_RECOVERY)
    else:
        b._set_coin_status(COIN_STATE_ENTRY_BLOCKED)
    b._alert(alert_kind, reason + '; entries blocked, monitoring/exits continue')
    return b


def start_btc_live(bot, cfg, args, shared):
    """Startup gates for BTC in live mode.
    Returns (bot_or_None, status_reason_or_None).
    Under cross-coin isolation, a BTC startup gate failure blocks BTC entries
    while keeping BTC alive for monitoring/exits (if holding) or returning a
    non-fatal entry-blocked BTC bot so ETH can still run independently.
    """
    api = bot.api
    bot._check_order_records()
    exposure = bot._inspect_position_exposure()

    # Gate (2): chance lookup / min_total, then realized fee rate.
    ok, chance = api.get_order_chance('KRW-BTC')
    if ok:
        gate_ok, reason = check_fee_gate(chance, cfg)
    else:
        gate_ok, reason = False, 'chance_lookup_failed'
    if gate_ok:
        log_chance_fee(chance, 'BTC')
        gate_ok, reason = bot.fee_rate_gate()

    if not gate_ok:
        bot._alert('live_fee_mismatch', 'live fee gate failed: ' + str(reason))
        if exposure['confirmed_holding'] or eth_enabled(cfg):
            if not bot.live_halted:
                bot.live_halted = True
                bot.live_halt_reason = str(reason)
            bot._set_coin_status(
                COIN_STATE_MONITOR_RECOVERY if exposure['confirmed_holding']
                else COIN_STATE_ENTRY_BLOCKED)
            if bot.engine is None:
                if is_live_resume(bot, cfg):
                    bot.engine = load_live_engine(bot, cfg, 0.0)
                else:
                    bot.engine = make_engine(cfg, live=True)
                    ex_qty = exposure.get('exchange_qty') or 0.0
                    if ex_qty > CLEAN_START_DUST:
                        bot.engine.qty = float(ex_qty)
                        bot.engine.cash = 0.0
                    elif not exposure['has_open_orders'] and not exposure['has_pending']:
                        cs_ok, _, cs_detail = bot.clean_start_check()
                        if cs_ok:
                            bot.engine.krw_excess = max(
                                0.0, float(cs_detail.get('krw_excess', 0.0) or 0.0))
            if exposure['uncertain'] or exposure['mismatch']:
                bot._halt_mismatch_once('at start', {
                    'reason': ('state_or_accounts_uncertain'
                               if exposure['uncertain']
                               else 'balance_position_mismatch')})
            return bot, str(reason)
        raise SystemExit('refusing live: fee gate failed: ' + str(reason))

    # Gate (2b): clean start vs live resume (using multi-source exposure check).
    if is_live_resume(bot, cfg):
        ok, reason, detail = True, None, {}
    elif exposure['confirmed_holding'] or exposure['uncertain']:
        reason = ('state_or_accounts_uncertain' if exposure['uncertain']
                  else 'dirty_holdings:BTC')
        try:
            RL.audit('clean_start_blocked', reason=reason,
                     holdings={'BTC': exposure.get('exchange_qty')},
                     exchange_krw=None,
                     live_capital=cfg.get('live', {}).get('capital', 0))
        except Exception:
            pass
        bot._alert('clean_start_blocked',
                   'clean start blocked: ' + reason
                   + '; entries blocked, monitoring confirmed holdings')
        if bot.engine is None:
            bot.engine = make_engine(cfg, live=True)
            ex_qty = exposure.get('exchange_qty') or 0.0
            if ex_qty > CLEAN_START_DUST:
                bot.engine.qty = float(ex_qty)
                bot.engine.cash = 0.0
        bot.live_halted = True
        bot.live_halt_reason = bot.live_halt_reason or reason
        bot._set_coin_status(
            COIN_STATE_MONITOR_RECOVERY if exposure['confirmed_holding']
            else COIN_STATE_ENTRY_BLOCKED)
        return bot, bot.live_halt_reason
    else:
        ok, reason, detail = bot.clean_start_check()

    if not ok:
        try:
            RL.audit('clean_start_blocked', reason=reason,
                     holdings=detail.get('holdings'),
                     exchange_krw=detail.get('exchange_krw'),
                     live_capital=detail.get('live_capital'),
                     krw_diff=detail.get('krw_diff'))
        except Exception:
            pass
        if reason.startswith('dirty_holdings:'):
            coins = reason.split(':', 1)[1]
            alert_detail = ('clean start blocked: holdings in ' + coins
                            + '; sell first, then restart')
        elif reason == 'krw_mismatch':
            alert_detail = ('clean start blocked: KRW balance is below '
                            'live capital')
        else:
            alert_detail = 'clean start blocked: ' + reason
        bot._alert('clean_start_blocked', alert_detail)
        if eth_enabled(cfg):
            bot.engine = make_engine(cfg, live=True)
            bot.live_halted = True
            bot.live_halt_reason = reason
            bot._set_coin_status(COIN_STATE_ENTRY_BLOCKED)
            return bot, reason
        raise SystemExit('refusing live: clean start failed: ' + reason)

    start_excess = float(detail.get('krw_excess', 0.0) or 0.0)
    try:
        bot.engine = load_live_engine(bot, cfg, start_excess)
    except Exception as exc:
        reason = 'state_corrupt:' + type(exc).__name__
        bot.engine = make_engine(cfg, live=True)
        ex_qty = exposure.get('exchange_qty') or 0.0
        if ex_qty > CLEAN_START_DUST:
            bot.engine.qty = float(ex_qty)
            bot.engine.cash = 0.0
        bot.live_halted = True
        bot.live_halt_reason = bot.live_halt_reason or reason
        bot._set_coin_status(
            COIN_STATE_MONITOR_RECOVERY if exposure['confirmed_holding']
            else COIN_STATE_ENTRY_BLOCKED)
        return bot, bot.live_halt_reason

    data = shared.load()
    if data is not None:
        if should_bootstrap(bot.engine):
            bot.engine.krw_excess = start_excess - data['booked']['ETH']
            shared.set_pool(bot.engine.krw_excess, 'BTC', bot.engine.cash)
        else:
            bot.engine.krw_excess = float(data['pool'])
    ok, detail = bot._reconcile_now(bot.engine.cash, bot.engine.qty)
    if not ok:
        if exposure['confirmed_holding'] or not should_bootstrap(bot.engine) or eth_enabled(cfg):
            bot._halt_mismatch_once('at start', detail)
            return bot, str(detail.get('reason'))
        bot._alert('reconcile_mismatch',
                   'live start refused: ' + str(detail.get('reason')))
        raise SystemExit('refusing live: balance mismatch: '
                         + str(detail))

    if not should_bootstrap(bot.engine):
        print('resumed from state: last_minute='
              + str(bot.engine.last_minute)
              + ' ready=' + str(bot.engine.ready)
              + ' position=' + str(bot.engine.position is not None))
    else:
        source = cfg.get('bootstrap', {}).get('source', 'parquet')
        if source == 'rest':
            report = {}
            try:
                n = bootstrap_rest(bot.engine, report=report)
                bot._report_bootstrap(report)
            except BootstrapError as exc:
                bot._alert('state_corrupt', 'REST bootstrap failed: '
                           + str(exc)[:200])
                if eth_enabled(cfg):
                    bot.live_halted = True
                    bot.live_halt_reason = 'bootstrap_failed'
                    bot._set_coin_status(COIN_STATE_ENTRY_BLOCKED)
                    return bot, 'bootstrap_failed'
                raise SystemExit('bootstrap refused: ' + str(exc))
            print('bootstrapped from REST: ' + str(n)
                  + ' minutes, ready=' + str(bot.engine.ready)
                  + ', bars=' + str(bot.engine.bars_completed))
        else:
            path = args.bootstrap or cfg['bootstrap']['parquet']
            n = bootstrap(bot.engine, path)
            print('bootstrapped from ' + path + ': ' + str(n)
                  + ' minutes, ready=' + str(bot.engine.ready)
                  + ', bars=' + str(bot.engine.bars_completed))
        accounts = bot._exchange_accounts()
        holdings = {'BTC': 0.0, 'ETH': 0.0}
        exchange_krw = bot.engine.cash
        krw_found = False
        for acc in accounts:
            if not isinstance(acc, dict):
                continue
            try:
                balance, lock = account_amounts(acc)
            except NumericError:
                # v1.0.8: an unreadable entry must not be skipped (that
                # could hide a holding). Refuse the start like a dirty one.
                bot._alert('clean_start_blocked',
                           'clean start blocked: accounts unreadable')
                if eth_enabled(cfg):
                    bot.live_halted = True
                    bot.live_halt_reason = 'accounts_unparseable'
                    bot._set_coin_status(COIN_STATE_ENTRY_BLOCKED)
                    return bot, 'accounts_unparseable'
                raise SystemExit('refusing live: accounts unreadable')
            total = balance + lock
            if acc.get('currency') in holdings:
                holdings[acc['currency']] += total
            if acc.get('currency') == 'KRW':
                exchange_krw = total
                krw_found = True
        dirty = [c for c in ('BTC', 'ETH')
                 if holdings[c] > CLEAN_START_DUST]
        if dirty:
            try:
                RL.audit('clean_start_blocked', reason='dirty_holdings',
                         holdings=holdings, exchange_krw=exchange_krw)
            except Exception:
                pass
            bot._alert('clean_start_blocked',
                       'clean start blocked: holdings in '
                       + ','.join(dirty) + '; sell first, then restart')
            if eth_enabled(cfg):
                bot.live_halted = True
                bot.live_halt_reason = 'dirty_holdings'
                bot._set_coin_status(COIN_STATE_ENTRY_BLOCKED)
                return bot, 'dirty_holdings'
            raise SystemExit('refusing live: exchange already holds '
                             + ','.join(dirty)
                             + '; cannot map to a Keltner position')
        live_capital = float(cfg['live']['capital'])
        bot.engine.position = None
        bot.engine.qty = 0.0
        bot.engine.cash = live_capital
        if krw_found:
            if exchange_krw < live_capital:
                bot._alert('clean_start_blocked',
                           'clean start blocked: KRW balance is below '
                           'live capital')
                if eth_enabled(cfg):
                    bot.live_halted = True
                    bot.live_halt_reason = 'krw_mismatch'
                    bot._set_coin_status(COIN_STATE_ENTRY_BLOCKED)
                    return bot, 'krw_mismatch'
                raise SystemExit('refusing live: clean start failed: '
                                 'krw_mismatch')
            bot.engine.krw_excess = exchange_krw - live_capital
            if data is not None:
                bot.engine.krw_excess -= data['booked']['ETH']
            if bot.engine.krw_excess < 0.0:
                if eth_enabled(cfg):
                    bot.live_halted = True
                    bot.live_halt_reason = 'krw_mismatch'
                    bot._set_coin_status(COIN_STATE_ENTRY_BLOCKED)
                    return bot, 'krw_mismatch'
                raise SystemExit('refusing live: clean start failed: '
                                 'krw_mismatch')
            shared.set_pool(bot.engine.krw_excess, 'BTC',
                            bot.engine.cash)
        bot._persist()
    return bot, (bot.live_halt_reason if bot.live_halted else None)


def start_eth_live(eth, btc, http_get=None, sleep=None):
    """Live start of ETH. Raises SystemExit/Exception to refuse; the
    BTC bot is changed only after every ETH gate and the bootstrap pass.
    If ETH already holds a position (via state, exchange balance, or open/
    pending orders), gate failures block entries while keeping ETH alive
    for monitoring and exits.
    """
    cfg = eth.cfg
    eth._check_order_records()
    exposure = eth._inspect_position_exposure()

    def _keep_monitoring_or_refuse(reason, alert_kind='live_fee_mismatch'):
        if exposure['confirmed_holding']:
            if eth.engine is None:
                if eth.store.exists():
                    try:
                        raw = eth.store.load()
                        eng = KeltnerEngine.from_state(raw)
                        if is_live_state(raw, eng, cfg,
                                         _booked_capital(eth, 'ETH')):
                            eth.engine = eng
                    except Exception:
                        pass
                if eth.engine is None:
                    eth.engine = make_engine(cfg, live=True)
                    ex_qty = exposure.get('exchange_qty') or 0.0
                    if ex_qty > CLEAN_START_DUST:
                        eth.engine.qty = float(ex_qty)
                        eth.engine.cash = 0.0
            eth.live_halted = True
            eth.live_halt_reason = eth.live_halt_reason or reason
            eth._set_coin_status(COIN_STATE_MONITOR_RECOVERY)
            eth._alert(alert_kind, reason + '; entries blocked, exits continue')
            return True
        _refuse_eth(reason)
        return False

    ok, chance = eth.api.get_order_chance('KRW-ETH')
    gate_ok, reason = (check_fee_gate(chance, cfg) if ok
                       else (False, 'chance_lookup_failed'))
    if not gate_ok:
        if _keep_monitoring_or_refuse('fee gate failed: ' + str(reason)):
            if exposure['uncertain'] or exposure['mismatch']:
                eth._halt_mismatch_once('at start', {
                    'reason': ('state_or_accounts_uncertain'
                               if exposure['uncertain']
                               else 'balance_position_mismatch')})
            return
    log_chance_fee(chance, 'ETH')
    rate_ok, reason = eth.fee_rate_gate()
    if not rate_ok:
        if _keep_monitoring_or_refuse('fee gate failed: ' + str(reason)):
            if exposure['uncertain'] or exposure['mismatch']:
                eth._halt_mismatch_once('at start', {
                    'reason': ('state_or_accounts_uncertain'
                               if exposure['uncertain']
                               else 'balance_position_mismatch')})
            return

    amount = float(cfg['live']['capital'])
    data = eth.shared.load()
    if data is not None:  # resume
        if not eth.store.exists():
            if _keep_monitoring_or_refuse('allocated but state is missing; manual review',
                                          alert_kind='state_corrupt'):
                return
        try:
            raw = eth.store.load()
            eth.engine = KeltnerEngine.from_state(raw)
        except Exception as exc:
            if _keep_monitoring_or_refuse('state_corrupt: ' + type(exc).__name__,
                                          alert_kind='state_corrupt'):
                return
            raise
        if (not is_live_state(raw, eth.engine, cfg,
                              _booked_capital(eth, 'ETH'))
                or eth.engine.last_minute is None):
            if _keep_monitoring_or_refuse('allocated but state is not a live state',
                                          alert_kind='clean_start_blocked'):
                return
        ok, detail = eth._reconcile_now(eth.engine.cash, eth.engine.qty)
        if not ok:
            reason = detail.get('reason')
            if not eth.recovery.has_pending() and not exposure['confirmed_holding'] and (
                    eth.engine.position is None
                    or reason not in ('qty_mismatch', 'krw_mismatch')):
                _refuse_eth('balance mismatch: ' + str(reason))
            # Holding a position: start anyway so it can still be closed.
            eth._halt_mismatch_once('at restart', detail)
        return

    if exposure['confirmed_holding'] or exposure['uncertain']:
        reason = ('state_or_accounts_uncertain' if exposure['uncertain']
                  else 'exchange already holds ETH')
        if _keep_monitoring_or_refuse(reason, alert_kind='clean_start_blocked'):
            return

    def gates():
        """v1.0.8 (item 1): every BTC uncertainty blocks the allocation, not
        only confirmed holdings. Returns a snapshot of the pool and the
        account; the caller compares two snapshots taken around the
        bootstrap, so any change in between refuses the allocation."""
        btc._check_order_records()
        btc_exposure = btc._inspect_position_exposure()
        if btc_exposure['uncertain']:
            _refuse_eth('BTC state or accounts uncertain; not allocating')
        if btc_exposure['mismatch']:
            _refuse_eth('BTC balance does not match its state; not allocating')
        if (btc.machine.open_orders() or btc_exposure['confirmed_holding']
                or btc.recovery.has_pending()):
            _refuse_eth('BTC has a halt or an open order; not allocating')
        if _halt_blocks_allocation(btc):
            _refuse_eth('BTC is halted (%s); not allocating'
                        % btc.live_halt_reason)
        block = btc.recovery.entry_block_reason()
        if block is not None:
            _refuse_eth('BTC recovery blocks entries (%s); not allocating'
                        % block)
        try:
            pool = finite(btc.engine.krw_excess, 'krw_excess')
        except NumericError as exc:
            _refuse_eth('BTC recorded krw_excess invalid: ' + str(exc))
        if pool < amount:
            _refuse_eth('BTC recorded krw_excess is below ETH capital')
        ok, detail = btc._reconcile_now(btc.engine.cash, btc.engine.qty)
        if not ok:
            _refuse_eth('BTC reconciliation failed: '
                        + str(detail.get('reason')))
        accounts = eth._exchange_accounts()
        if not accounts:
            _refuse_eth('accounts unavailable')
        try:
            snapshot = _account_snapshot(accounts)
            holding_eth = _holding(accounts, 'ETH')
        except NumericError as exc:
            _refuse_eth('accounts unreadable: ' + str(exc))
        if holding_eth > CLEAN_START_DUST:
            _refuse_eth('exchange already holds ETH')
        # Order-locked funds on the account (an open order that the bot
        # does not track, e.g. another process) would make the first ETH
        # order fail for lack of available KRW. Refuse until they clear.
        if any(locked > 0.0 for _, _, locked in snapshot):
            _refuse_eth('exchange has locked funds (open order on the '
                        'account); not allocating')
        return {'pool': pool, 'accounts': snapshot,
                'btc_cash': btc.engine.cash, 'btc_qty': btc.engine.qty}

    first = gates()
    engine = make_engine(cfg, live=True)
    report = {}
    bootstrap_rest(engine, market='KRW-ETH', http_get=http_get, sleep=sleep,
                   report=report)
    eth._report_bootstrap(report)
    second = gates()  # the account may have moved during the bootstrap
    if second != first:
        _refuse_eth('account changed during the allocation check; '
                    'not allocating')
    pool = second['pool']
    engine.position = None
    engine.qty = 0.0
    engine.cash = amount
    engine.fills, engine.trades, engine.log = [], [], []
    engine.fee_total = engine.slip_total = 0.0
    eth.engine = engine
    eth._persist()  # inert until the allocation below is written
    eth.shared.allocate(amount, pool, btc.engine.cash)  # commit point
    btc.engine.krw_excess = pool - amount
    btc._persist()


def start_eth(cfg, base, btc, live, api):
    """Build and start the ETH bot. Returns (bot or None, reason).
    Never raises: an ETH problem must not stop BTC."""
    try:
        ecfg = coin_config(cfg, 'ETH')
        check_config_numbers(ecfg)  # bad ETH numbers refuse ETH only
        if live and not ecfg['live']['enabled']:
            return None, 'coins.ETH.live.enabled=false'
        state_dir = ecfg.get('state_dir', 'state_eth')
        if not os.path.isabs(state_dir):
            state_dir = os.path.join(base, state_dir)
        if os.path.abspath(state_dir) == os.path.abspath(btc.state_dir):
            return None, 'state_dir is the same as BTC'
        eth = Bot(ecfg, state_dir, live=live, api=api, coin='ETH',
                  shared=btc.shared if live else None, tag='[ETH] ')
        if (live and eth.kill_switch.path == btc.kill_switch.path):
            return None, 'kill switch file is the same as BTC'
        if live:
            start_eth_live(eth, btc)
        else:
            eth.load_or_bootstrap(None)
        return eth, (eth.live_halt_reason if eth.live_halted else None)
    except (Exception, SystemExit) as exc:
        reason = str(exc)[:200] or type(exc).__name__
        print('ETH not started: ' + reason)
        btc.alerts.send('clean_start_blocked', '[ETH] not started: ' + reason)
        return None, reason


def poll_isolated(bot):
    """One poll of one coin; its failure never reaches the other coin.
    New entries of the failing coin halt; exits keep being tried."""
    try:
        bot.poll_once()
        return True
    except Exception as exc:
        print(bot.coin + ' poll failed: ' + type(exc).__name__ + ' '
              + str(exc)[:200])
        if not bot.live_halted:
            bot.live_halted = True
            bot.live_halt_reason = 'poll_exception'
            bot._set_coin_status(
                COIN_STATE_MONITOR_RECOVERY if bot._has_active_exposure()
                else COIN_STATE_ENTRY_BLOCKED)
            try:
                bot._alert('failsafe_halt', bot.coin + ' poll failed: '
                           + type(exc).__name__ + '; entries halted')
            except Exception:
                pass
        return False


def run_coins(btc, eth, eth_reason=None, once=False, panel=None):
    """Two coins in one process: one loop, one Telegram panel."""
    bots = [b for b in (btc, eth) if b is not None]
    if not bots:
        raise SystemExit('refusing live: no runnable coin bots')
    for b in bots:
        b.start_ws()
    if panel is None and MultiCoinPanel is not None:
        try:
            panel = MultiCoinPanel(
                {'BTC': btc.panel_hooks() if btc else 'disabled',
                 'ETH': eth.panel_hooks() if eth else str(eth_reason)},
                env_file=bots[0].cfg.get('alerts', {}).get('env_file'))
            if not panel.start():
                panel = None
        except Exception:
            panel = None
    poll = bots[0].cfg['feed']['poll_seconds']
    lead = bots[0]
    while not lead.stop_requested and not any(b.stop_requested for b in bots):
        for b in bots:
            if any(x.stop_requested for x in bots):
                break
            # v1.1.6 (B10): one coin too; a poll exception halts entries
            # (alert once) and the loop keeps polling for exits.
            poll_isolated(b)
        if once:
            break
        deadline = time.time() + poll
        while time.time() < deadline and not any(b.stop_requested for b in bots):
            time.sleep(1)
    for b in bots:
        b.stop_ws()
    if panel is not None:
        panel.stop()
    for b in bots:
        try:
            b._persist()
        except Exception as exc:
            print(b.coin + ' state save failed: ' + type(exc).__name__)
    print('stopped cleanly; state saved.')


def main(argv=None):
    ap = argparse.ArgumentParser(description='A2 Keltner live bot (paper by default, live behind gates)')
    ap.add_argument('--config', default='config.json')
    ap.add_argument('--bootstrap', default=None,
                    help='parquet file or monthly dir for warm-up')
    ap.add_argument('--once', action='store_true',
                    help='run one poll cycle and exit')
    ap.add_argument('--live', action='store_true',
                    help='live mode: needs live.enabled + API keys')
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    base = os.path.dirname(os.path.abspath(args.config))
    try:
        RL.setup('a2_keltner', cfg.get('version', '1.0.0'), base)
    except Exception:
        pass
    if args.live:
        if not cfg.get('live', {}).get('enabled'):
            raise SystemExit('refusing live: live.enabled is not true')
        api = BithumbApi(env_file=cfg.get('live', {}).get('env_file'))
        if not api.has_keys:
            raise SystemExit('refusing live: no Bithumb API keys '
                             '(BITHUMB_ACCESS_KEY / BITHUMB_SECRET_KEY '
                             'or live.env_file)')
    else:
        api = None
        try:
            LiveBroker()
            raise SystemExit('BUG: LiveBroker did not refuse')
        except RuntimeError:
            pass
    state_dir = cfg.get('state_dir', 'state')
    if not os.path.isabs(state_dir):
        state_dir = os.path.join(base, state_dir)
    shared = SharedKrw(base) if args.live else None
    bot = Bot(cfg, state_dir, live=args.live, api=api, shared=shared,
              tag='[BTC] ' if eth_enabled(cfg) else '')

    def _stop(signum, frame):
        bot.stop_requested = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    if args.live:
        btc_bot, btc_reason = start_btc_live(bot, cfg, args, shared)
        if not eth_enabled(cfg):
            if btc_bot is None:
                raise SystemExit('refusing live: ' + str(btc_reason))
            btc_bot.run(once=args.once)
            return 0
        eth, eth_reason = start_eth(cfg, base, btc_bot, args.live, api)
        def _stop_all(signum, frame):
            if btc_bot is not None:
                btc_bot.stop_requested = True
            if eth is not None:
                eth.stop_requested = True
        signal.signal(signal.SIGINT, _stop_all)
        signal.signal(signal.SIGTERM, _stop_all)
        if btc_bot is None and eth is None:
            bot._alert('failsafe_halt',
                       'CRITICAL: all coins blocked/unstartable at startup '
                       '(BTC=%s, ETH=%s)' % (btc_reason, eth_reason))
            raise SystemExit('refusing live: all coins failed startup')
        run_coins(btc_bot, eth, eth_reason, once=args.once)
        return 0
    else:
        bot.load_or_bootstrap(args.bootstrap)
    if not eth_enabled(cfg):
        bot.run(once=args.once)
        return 0
    eth, eth_reason = start_eth(cfg, base, bot, args.live, api)
    run_coins(bot, eth, eth_reason, once=args.once)
    return 0


if __name__ == '__main__':
    sys.exit(main())
