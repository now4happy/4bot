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
  (2) GET /v1/orders/chance: real bid/ask fee must equal config fee
      and bid min_total must equal config min_order (else refuse +
      alert + exit; the 4bot has no such gate),
  (2b) clean start: GET /v1/accounts must show no BTC/ETH above
      1e-8 and KRW at least live.capital (else refuse + alert
      clean_start_blocked + exit; the existing holdings are sold in
      a separate step, not by this bot). KRW above live.capital is
      recorded once as krw_excess (exchange KRW minus live capital)
      and never traded; reconciliation expects exchange KRW to equal
      local cash + krw_excess.
  (3) balance reconciliation: local state vs exchange accounts
      (else refuse + alert + exit),
  (4) bootstrap (config bootstrap.source: "parquet" default, "rest"
      = public v1 1-minute candles via bootstrap_rest.py).
A fresh live start warms the indicators up and then resets the paper
ledger to the exchange balances; if the exchange already holds BTC
the start is refused (a held position cannot be mapped to a Keltner
position with a stop).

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
import json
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
from feed import BithumbFeed, FeedError  # noqa: E402
from keltner_live import KeltnerEngine, floor_qty  # noqa: E402
from kill_switch import KillSwitch  # noqa: E402
from order_machine import OPEN_STATES, OrderMachine  # noqa: E402
from live_recovery import (BALANCE_FAIL_LIMIT, LOOKUP_FAIL_LIMIT,  # noqa: E402
                           MAX_EXIT_ORDERS, TERMINAL_OK, Recovery,
                           complete_exit, exit_quantity, owned_tolerance)
from reconcile import qty_tolerance_for, reconcile  # noqa: E402
from shared_krw import (SharedKrw, SharedLedgerError,  # noqa: E402
                        other_coin)
from state import StateStore  # noqa: E402
from stop_monitor import StopMonitor  # noqa: E402
from ws_feed import BithumbWsFeed  # noqa: E402

try:
    from a2_panel import A2Panel, MultiCoinPanel  # noqa: E402
except ImportError:  # pragma: no cover
    A2Panel = MultiCoinPanel = None


def load_config(path):
    with open(path, 'r', encoding='utf-8') as f:
        cfg = json.load(f)
    if cfg.get('mode') != 'paper':
        raise SystemExit('refusing to run: mode is not "paper" (got '
                         + str(cfg.get('mode')) + ')')
    if cfg.get('strategy') != 'keltner':
        raise SystemExit('refusing to run: strategy is not "keltner"')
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


def load_live_engine(bot, cfg, start_excess):
    """Load the engine for a live start: resume a live state file, or
    start fresh with live capital and the clean-start excess.

    A state file from a paper run is NOT a live resume: its capital is
    the paper capital, not the live capital. Resuming it would trade
    the paper ledger (wrong cash, no excess recorded) and fail
    reconciliation. Detect it by capital -- a live state always has
    capital == live.capital -- and start fresh instead.
    """
    if bot.store.exists():
        try:
            engine = KeltnerEngine.from_state(bot.store.load())
        except Exception as exc:
            bot._alert('state_corrupt', 'state.json load failed: '
                       + type(exc).__name__ + ' ' + str(exc)[:200])
            raise
        if engine.capital != cfg['live']['capital']:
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
        engine = KeltnerEngine.from_state(bot.store.load())
    except Exception:
        return False  # load_live_engine reports the corruption
    return (engine.capital == cfg['live']['capital']
            and engine.last_minute is not None)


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
    return out


def check_fee_gate(chance, cfg):
    """Compare GET /v1/orders/chance against config fee / min_order.

    Returns (ok, reason). chance is the parsed response dict, or an
    error string when the lookup itself failed. This gate does not
    exist in the 4bot; it is new in A2 live mode.

    The chance bid/ask fee is the exchange standard rate, NOT the
    account's effective rate: on 2026-12-02 the chance fee was 0.0025
    while real fills were charged 0.0004 (749.25 KRW on 1,873,266.69 KRW
    of sells, and 4.32 on 10,812.76 plus 5.29 on 13,244.24). A fee
    mismatch therefore warns (returned as the reason with ok=True)
    instead of refusing live; the min_total check and a lookup
    failure still refuse.
    """
    if not isinstance(chance, dict):
        return False, 'chance_lookup_failed'
    warn = None
    if cfg.get('live', {}).get('fee_check', True):
        for key in ('bid_fee', 'ask_fee'):
            try:
                fee = float(chance.get(key))
            except (TypeError, ValueError):
                return False, 'chance_missing_' + key
            if abs(fee - float(cfg['fee'])) > 1e-12:
                warn = ('fee_mismatch: %s=%s config_fee=%s'
                        % (key, fee, cfg['fee']))
                break
    if cfg.get('live', {}).get('min_order_check', True):
        try:
            min_total = float(chance['market']['bid']['min_total'])
        except (KeyError, TypeError, ValueError):
            return False, 'chance_missing_min_total'
        if abs(min_total - float(cfg['min_order'])) > 1e-9:
            return False, ('min_total_mismatch: min_total=%s '
                           'config_min_order=%s'
                           % (min_total, cfg['min_order']))
    return True, warn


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
    totals = {}
    for acc in accounts:
        if not isinstance(acc, dict) or 'currency' not in acc:
            continue
        try:
            total = float(acc.get('balance') or 0.0)
            total += float(acc.get('locked') or 0.0)
        except (TypeError, ValueError):
            return False, 'accounts_unparseable', detail
        totals[acc['currency']] = totals.get(acc['currency'], 0.0) + total
    detail['holdings'] = {c: totals.get(c, 0.0) for c in ('BTC', 'ETH')}
    detail['exchange_krw'] = totals.get('KRW')
    for coin in ('BTC', 'ETH'):
        if totals.get(coin, 0.0) > CLEAN_START_DUST:
            dirty = [c for c in ('BTC', 'ETH')
                     if totals.get(c, 0.0) > CLEAN_START_DUST]
            return False, 'dirty_holdings:' + ','.join(dirty), detail
    if 'KRW' not in totals:
        return False, 'accounts_missing_currency', detail
    detail['krw_excess'] = totals['KRW'] - float(live_capital)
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
        self.feed = BithumbFeed(cfg['feed']['url'], cfg['feed']['timeout'],
                                cfg['feed']['max_retries'])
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
        # -- live-only state (paper mode never touches it) -------------
        self.power = True
        self.live_halted = False
        self.live_halt_reason = None
        self._ws_stale = False
        self._failsafe_alerted = False
        self._pre_poll_cash = None
        self._pre_poll_qty = None
        self.api = None
        self.machine = None
        self.recovery = None
        self._mismatch_alerted = set()
        self.kill_switch = None
        self.failsafe = None
        self.panel = None
        self._orders_path = os.path.join(state_dir, 'orders.json')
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
                                        balance_fn=self._balance_totals)
            self._load_orders()
            self.recovery = Recovery(state_dir, coin=coin,
                                     fee=cfg['fee'])
            self._recovery_adopt()

    # -- live helpers --------------------------------------------------
    def _load_orders(self):
        if self.machine is None or not os.path.exists(self._orders_path):
            return
        try:
            with open(self._orders_path, 'r', encoding='utf-8') as f:
                saved = json.load(f)
            self.machine = OrderMachine.restore(
                self.api, self._alert, saved, coin=self.coin,
                balance_fn=self._balance_totals)
        except Exception:
            pass

    def _save_orders(self):
        if self.machine is None:
            return
        try:
            tmp = self._orders_path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.machine.state(), f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self._orders_path)
        except Exception:
            pass

    def _halt_live(self, reason, alert_kind, detail):
        """Block new live entries (sticky) and alert. Exits still run."""
        self.live_halted = True
        self.live_halt_reason = reason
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
                totals[acc['currency']] = (
                    totals.get(acc['currency'], 0.0)
                    + float(acc.get('balance') or 0.0)
                    + float(acc.get('locked') or 0.0))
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
        # Two coins on one KRW balance (see shared_krw.py). BTC's
        # recorded krw_excess is the untouched pool.
        if self.coin != 'BTC' or self.engine is None:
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

    def _panel_snapshot(self):
        pos = None
        if self.engine is not None and self.engine.position is not None:
            p = self.engine.position
            pos = {'entry': p['entry'], 'stop': p['stop'], 'qty': p['qty']}
        return {
            'coin': self.coin,
            'version': self.cfg.get('version', ''),
            'mode': 'live' if self.live else 'paper',
            'ready': bool(self.engine and self.engine.ready),
            'bars_completed': self.engine.bars_completed if self.engine else 0,
            'position': pos,
            'cash': self.engine.cash if self.engine else None,
            'qty': self.engine.qty if self.engine else None,
            'fills': len(self.engine.fills) if self.engine else 0,
            'power': self.power,
            'kill_switch': bool(self.kill_switch and self.kill_switch.active()),
            'ws_enabled': bool(self.ws_feed is not None),
        }

    def _panel_history(self):
        lines = []
        if self.engine is not None:
            for fill in self.engine.fills[-15:]:
                lines.append('%s %s %s %s @ %s (%s)' % (
                    fill['time'], fill['side'], fill['qty'], self.coin,
                    fill['fill_price'], fill['reason']))
        return lines

    def _panel_accounts(self):
        if self.live and self.api is not None:
            return self.api.get_accounts()
        if self.engine is not None:
            return [{'currency': 'KRW', 'balance': self.engine.cash,
                     'locked': 0, 'avg_buy_price': 0},
                    {'currency': self.coin, 'balance': self.engine.qty,
                     'locked': 0, 'avg_buy_price': 0}]
        return []

    def _toggle_power(self):
        self.power = not self.power
        try:
            RL.ev('state_change', 'master_power', 'ok', None, actor='user',
                  after=self.power)
        except Exception:
            pass
        return self.power

    def panel_hooks(self):
        return {
            'snapshot': self._panel_snapshot,
            'actions': {
                'toggle_power': self._toggle_power,
                'kill_on': (lambda: self.kill_switch.activate()
                            if self.kill_switch else None),
                'kill_off': (lambda: self.kill_switch.deactivate()
                             if self.kill_switch else None),
                'ws_on': lambda: self.start_ws(),
                'ws_off': lambda: self.stop_ws(),
            },
            'get_accounts': self._panel_accounts,
            'get_history': self._panel_history,
        }

    def start_panel(self):
        """Start the Telegram panel thread if configured. Never raises."""
        if A2Panel is None or self.panel is not None:
            return False
        try:
            panel = A2Panel(
                env_file=self.cfg.get('alerts', {}).get('env_file'),
                **self.panel_hooks())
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
        """Send (or log, when Telegram is unconfigured) one fault alert."""
        detail = self.tag + str(detail)
        ok, reason = self.alerts.send(kind, detail)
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
            try:
                n = bootstrap_rest(self.engine, market='KRW-' + self.coin)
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

    def _persist(self):
        self.store.save(self.engine.state())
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
        self.live_halted = True
        self.live_halt_reason = self.live_halt_reason or 'reconcile_mismatch'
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
            self._alert('order_unknown', 'manual check: ' + reason + ' '
                        + str(detail)[:200])
        self.live_halted = True
        self.live_halt_reason = self.live_halt_reason or reason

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

    def _execute_live_fill(self, fill, expected_cash, expected_qty):
        """Place the real order for one engine fill.

        Entry: ENTRY_PENDING is committed before the order (8.1).
        Exit: EXIT_PENDING is committed before the order (2.1) and sold
        as min(available, bot-owned) (4.1). Returns
        (ok, new_expected_cash, new_expected_qty).
        """
        side = 'bid' if fill['side'] == 'buy' else 'ask'
        reason = fill['reason']
        kind = ('entry' if reason == 'entry'
                else ('stop_exit' if reason == 'stop' else 'signal_exit'))
        if kind == 'entry':
            if not self.power:
                self._alert('order_failed', 'entry blocked: power off')
                return False, expected_cash, expected_qty
            if self.kill_switch is not None and self.kill_switch.blocks_entry():
                self._alert('kill_switch', 'entry blocked: kill switch active')
                return False, expected_cash, expected_qty
            block = self.recovery.entry_block_reason()
            if (block is not None or self.live_halted
                    or (self.failsafe is not None
                        and self.failsafe.blocks_entry())):
                print('entry blocked: ' + str(block or 'halted'))
                return False, expected_cash, expected_qty
        ok, detail = self._reconcile_now(expected_cash, expected_qty)
        if not ok:
            if kind == 'entry':
                self._halt_live('reconcile_mismatch', 'reconcile_mismatch',
                                'balance mismatch before order: '
                                + str(detail.get('reason')))
                return False, expected_cash, expected_qty
            self._halt_mismatch_once('before exit', detail)
        if kind == 'entry':
            return self._start_entry(fill, side, expected_cash, expected_qty)
        return self._start_exit(fill, kind, expected_cash, expected_qty)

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
        pending = None
        if self.shared is not None:
            try:
                pending = self.shared.add_pending(self.coin, expected_delta)
            except (SharedLedgerError, OSError):
                # Nothing was sent: keep ENTRY_PENDING, needs a person.
                self._manual('entry_not_sent', 'shared ledger write failed')
                return False, expected_cash, expected_qty
        order, err = self.machine.place(side, 'entry', qty_or_total,
                                        position_id=pos_id, local_id=local_id)
        if order is None:
            self._manual('entry_duplicate', str(err))
            return False, expected_cash, expected_qty
        if order['state'] == 'FAILED':
            # Explicit rejection: no automatic rollback (decision 1).
            self._settle_shared(pending, side, None, expected_delta)
            self._manual('entry_rejected', order.get('last_error'))
            return False, expected_cash, expected_qty
        if order['state'] == 'UNKNOWN':
            self._settle_shared(pending, side, order, expected_delta)
            self._halt_live('order_unknown', 'order_unknown',
                            'entry status unknown; ENTRY_PENDING kept, '
                            'resolved by lookup on every poll; no reorder')
            return False, expected_cash, expected_qty
        order = self.machine.poll(order)
        self.recovery.book(order)
        self._settle_shared(pending, side, order, expected_delta)
        if order['state'] == 'FILLED':
            self.recovery.clear_entry()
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
        if filled <= 0 or (avg is not None and abs(filled - fill['qty'])
                           > qty_tolerance_for(self.coin, fill['qty'])):
            self.recovery.flag_manual('entry_ledger_mismatch')
            self._halt_live('ledger_mismatch', 'reconcile_mismatch',
                            'real fill differs from paper fill')
            return False, expected_cash, expected_qty
        expected_cash -= order['filled_funds'] + fee
        expected_qty += filled
        return True, expected_cash, expected_qty

    def _start_exit(self, fill, kind, expected_cash, expected_qty):
        rec = self.recovery
        if rec.exit_pending is not None:
            # 2.2 / 9.1: one exit at a time. The open EXIT_PENDING already
            # covers this position; the engine signal does not create one.
            print('exit signal ignored: EXIT_PENDING already present')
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
            if o and o['filled_qty'] > 0 and o['avg_price']:
                total_q += o['filled_qty']
                total_v += o['filled_qty'] * o['avg_price']
        if total_q > 0:
            return total_v / total_q
        return float(ex['paper_price'])

    def _drive_exit(self):
        """One step of an EXIT_PENDING: resolve its orders (7.1, 7.4),
        complete it if A~G hold, otherwise send the next remainder order
        (7.6) when the exchange allows it."""
        rec = self.recovery
        ex = rec.exit_pending
        if ex is None:
            return
        orders = [self.machine.get(lid) for lid in ex['local_ids']]
        for order in orders:
            if order is None:
                continue
            if order['state'] in OPEN_STATES:
                self.machine.poll(order)
            rec.book(order)
        open_orders = [o for o in orders
                       if o is not None and o['state'] in OPEN_STATES]
        if open_orders:
            for o in open_orders:
                if o['lookup_errors'] >= LOOKUP_FAIL_LIMIT:
                    self._manual('exit_lookup_limit', o['local_id'][:8])
            return
        for o in orders:
            if o is not None and o['state'] in ('FAILED', 'NOT_FOUND'):
                # 7.5: no retry; 7.2: absence is a person's call.
                self._manual('exit_order_' + o['state'].lower(),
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
        tol = owned_tolerance(self.coin, owned)
        if locked > tol:
            rec.flag_exit('locked_balance')
            self._manual('exit_locked_balance', 'locked=%s' % locked)
            return
        qty, excess = exit_quantity(owned, avail, tol)
        if excess:
            self._manual('excess_holding',
                         'exchange holds more than bot-owned; not sold')
        ref = self._exit_reference_price(ex)
        if qty <= 0:
            return
        if qty * ref < self.cfg['min_order']:
            if rec.flag_exit('dust'):
                self._alert('dust_held', 'exit remainder below min order: '
                            + str(qty) + ' ' + self.coin + ' (manual)')
            return
        qty = floor_qty(qty)
        local_id = uuid.uuid4().hex
        rec.add_exit_order(local_id, qty, ex['paper_price'])
        order, err = self.machine.place('ask', ex['kind'], qty,
                                        position_id=ex['exit_id'],
                                        local_id=local_id)
        if order is None:
            self._manual('exit_duplicate_open', str(err))
            return
        if order['state'] == 'FAILED':
            self._manual('exit_order_rejected', order.get('last_error'))
            return
        # UNKNOWN or open: resolved on the next poll, never re-sent.

    def _try_complete_exit(self):
        """2.3 completion A~G. Provisional definitions: see VERIFY.md."""
        rec = self.recovery
        ex = rec.exit_pending
        orders = [self.machine.get(lid) for lid in ex['local_ids']]
        booked = all(rec.has_order(lid) and rec.data['ledger']['orders'][lid]
                     ['booked_terminal'] for lid in ex['local_ids'])
        owned = rec.owned_qty()
        tol = owned_tolerance(self.coin, owned)
        ref = self._exit_reference_price(ex)
        accounts = self._exchange_accounts()
        avail, locked = _holding_split(accounts, self.coin) if accounts else (0.0, 0.0)
        recon_ok = False
        recon_detail = {}
        if accounts:
            recon_ok, recon_detail = self._reconcile_now(
                self.engine.cash, self.engine.qty)
        is_dust = owned > tol and owned * ref < self.cfg['min_order']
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
            and abs(float(ex_qty) - owned) <= tol
            and isinstance(krw_diff, (int, float))
            and not isinstance(krw_diff, bool)
            and isinstance(krw_tol, (int, float))
            and not isinstance(krw_tol, bool)
            and abs(float(krw_diff)) <= float(krw_tol)
        )
        checks = {
            'A': bool(orders) and all(o is not None and o['state'] in
                                      TERMINAL_OK for o in orders),
            'B': bool(orders) and booked,
            'C': owned <= tol or owned * ref < self.cfg['min_order'],
            'D': recon_ok or dust_ok,
            'E': bool(accounts) and not rec.data['manual'],
            'F': locked <= owned_tolerance(self.coin, 0.0),
            'G': self.engine.position is None and abs(self.engine.qty) < 1e-12,
        }
        ok, missing = complete_exit(checks)
        if not ok:
            return False
        rec.clear_exit()
        if owned <= tol:
            rec.reset_cycle()  # 3.3: drift reset only when flat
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
        for order in list(self.machine.orders.values()):
            if order['state'] in OPEN_STATES:
                self.machine.poll(order)
            if self.recovery.has_order(order['local_id']):
                self.recovery.book(order)
        ep = self.recovery.entry_pending
        if ep is not None:
            order = self.machine.get(ep['local_id'])
            if order is not None and order['state'] == 'FILLED':
                self.recovery.clear_entry()
                if (self.live_halted and self.live_halt_reason
                        in ('order_unknown', 'order_failed')):
                    ok, _ = self._reconcile_now(self.engine.cash,
                                                self.engine.qty)
                    if ok:
                        self.live_halted = False
                        self.live_halt_reason = None
                        print('entry resolved as filled; halt cleared')
            elif order is not None and order['state'] in (
                    'NOT_FOUND', 'FAILED', 'CANCELLED'):
                if order['filled_qty'] <= 0:
                    self._manual('entry_' + order['state'].lower(),
                                 order.get('last_error'))
        self._drive_exit()
        self._save_orders()

    def _settle_shared(self, pending, side, order, expected_delta):
        """Book the real KRW result of one order in the shared ledger.
        order None = nothing reached the exchange. UNKNOWN, or a fill
        without funds data, stays pending (both outcomes accepted)."""
        if pending is None:
            return
        try:
            if order is None or order['state'] == 'FAILED':
                self.shared.settle(self.coin, pending, 0.0)
                return
            if order['state'] == 'UNKNOWN' or (
                    order['filled_qty'] > 0 and order['filled_funds'] <= 0):
                return
            funds = order['filled_funds']
            # No fee in the response: book the config fee, so the other
            # coin's view does not drift a little with every order.
            fee = order['fee_paid'] or funds * self.cfg['fee']
            applied = -(funds + fee) if side == 'bid' else funds - fee
            remaining = 0.0
            if order['state'] in ('SUBMITTED', 'PARTIAL'):
                remaining = expected_delta - applied
            self.shared.settle(self.coin, pending, applied, remaining)
        except (SharedLedgerError, OSError):
            self._halt_live('shared_ledger', 'order_failed',
                            'shared ledger write failed')

    def _execute_live_fills(self, new_fills):
        """Execute real orders for this poll's new engine fills."""
        expected_cash = self._pre_poll_cash
        expected_qty = self._pre_poll_qty
        for fill in new_fills:
            ok, expected_cash, expected_qty = self._execute_live_fill(
                fill, expected_cash, expected_qty)
            if not ok and not self._exits_survive_mismatch():
                break  # others: later exits in this batch still run
        self._save_orders()

    def poll_once(self):
        if self.live:
            self._resolve_pending()  # 6, 7: every poll, before new minutes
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
            ok, detail = self._reconcile_now(self._pre_poll_cash,
                                             self._pre_poll_qty)
            if not ok:
                # Design 6: every reason keeps the minute loop, the signal
                # and the stop running. Only entries halt.
                self._halt_mismatch_once('at poll start', detail)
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
            self.poll_once()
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
    """(available, locked) of one currency; a missing entry is zero."""
    avail = locked = 0.0
    for acc in accounts or []:
        if isinstance(acc, dict) and acc.get('currency') == coin:
            avail += float(acc.get('balance') or 0.0)
            locked += float(acc.get('locked') or 0.0)
    return avail, locked


def _holding(accounts, coin):
    """balance + locked of one currency (a missing entry is zero)."""
    return sum(float(a.get('balance') or 0.0) + float(a.get('locked') or 0.0)
               for a in accounts
               if isinstance(a, dict) and a.get('currency') == coin)


def _refuse_eth(reason):
    raise SystemExit(reason)  # start_eth() alerts once


def start_eth_live(eth, btc, http_get=None, sleep=None):
    """Live start of ETH. Raises SystemExit/Exception to refuse; the
    BTC bot is changed only after every ETH gate and the bootstrap pass.
    """
    cfg = eth.cfg
    ok, chance = eth.api.get_order_chance('KRW-ETH')
    gate_ok, reason = (check_fee_gate(chance, cfg) if ok
                       else (False, 'chance_lookup_failed'))
    if not gate_ok:
        _refuse_eth('fee gate failed: ' + str(reason))
    if reason:
        eth._alert('live_fee_mismatch', 'live fee gate warning: ' + reason)
    amount = float(cfg['live']['capital'])
    data = eth.shared.load()
    if data is not None:  # resume
        if not eth.store.exists():
            _refuse_eth('allocated but state is missing; manual review')
        eth.engine = KeltnerEngine.from_state(eth.store.load())
        if eth.engine.capital != amount or eth.engine.last_minute is None:
            _refuse_eth('allocated but state is not a live state')
        ok, detail = eth._reconcile_now(eth.engine.cash, eth.engine.qty)
        if not ok:
            reason = detail.get('reason')
            if not eth.recovery.has_pending() and (
                    eth.engine.position is None
                    or reason not in ('qty_mismatch', 'krw_mismatch')):
                _refuse_eth('balance mismatch: ' + str(reason))
            # Holding a position: start anyway so it can still be closed.
            eth._halt_mismatch_once('at restart', detail)
        return

    def gates():
        if btc.live_halted or btc.machine.open_orders():
            _refuse_eth('BTC has a halt or an open order; not allocating')
        pool = float(btc.engine.krw_excess)
        if pool < amount:
            _refuse_eth('BTC recorded krw_excess is below ETH capital')
        ok, detail = btc._reconcile_now(btc.engine.cash, btc.engine.qty)
        if not ok:
            _refuse_eth('BTC reconciliation failed: '
                        + str(detail.get('reason')))
        accounts = eth._exchange_accounts()
        if not accounts:
            _refuse_eth('accounts unavailable')
        if _holding(accounts, 'ETH') > CLEAN_START_DUST:
            _refuse_eth('exchange already holds ETH')
        return pool

    gates()
    engine = make_engine(cfg, live=True)
    bootstrap_rest(engine, market='KRW-ETH', http_get=http_get, sleep=sleep)
    pool = gates()  # the account may have moved during the bootstrap
    # Warm-up fills are not real: start a clean ledger.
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
        return eth, None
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
            try:
                bot._alert('failsafe_halt', bot.coin + ' poll failed: '
                           + type(exc).__name__ + '; entries halted')
            except Exception:
                pass
        return False


def run_coins(btc, eth, eth_reason=None, once=False, panel=None):
    """Two coins in one process: one loop, one Telegram panel."""
    bots = [b for b in (btc, eth) if b is not None]
    for b in bots:
        b.start_ws()
    if panel is None and MultiCoinPanel is not None:
        try:
            panel = MultiCoinPanel(
                {'BTC': btc.panel_hooks(),
                 'ETH': eth.panel_hooks() if eth else str(eth_reason)},
                env_file=btc.cfg.get('alerts', {}).get('env_file'))
            if not panel.start():
                panel = None
        except Exception:
            panel = None
    poll = btc.cfg['feed']['poll_seconds']
    while not btc.stop_requested:
        for b in bots:
            if btc.stop_requested:
                break
            if len(bots) == 1:
                b.poll_once()  # ETH not running: BTC behaves as before
            else:
                poll_isolated(b)
        if once:
            break
        deadline = time.time() + poll
        while time.time() < deadline and not btc.stop_requested:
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
        # Live gates: --live + live.enabled + keys, in that order.
        if not cfg.get('live', {}).get('enabled'):
            raise SystemExit('refusing live: live.enabled is not true')
        api = BithumbApi(env_file=cfg.get('live', {}).get('env_file'))
        if not api.has_keys:
            raise SystemExit('refusing live: no Bithumb API keys '
                             '(BITHUMB_ACCESS_KEY / BITHUMB_SECRET_KEY '
                             'or live.env_file)')
    else:
        api = None
        # The live broker must not exist as a runnable path; prove it refuses.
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
        # Gate (2): real fee / min_total from GET /v1/orders/chance.
        ok, chance = api.get_order_chance()
        if ok:
            gate_ok, reason = check_fee_gate(chance, cfg)
        else:
            gate_ok, reason = False, 'chance_lookup_failed'
        if not gate_ok:
            bot._alert('live_fee_mismatch',
                       'live fee gate failed: ' + str(reason))
            raise SystemExit('refusing live: fee gate failed: ' + str(reason))
        if reason:
            # Fee mismatch is a warning only: chance returns the
            # standard rate, not the account's effective rate.
            print('live fee gate warning: ' + str(reason))
            bot._alert('live_fee_mismatch',
                       'live fee gate warning: ' + str(reason))
        # Gate (2b): clean start -- no BTC/ETH holdings, KRW at least
        # live.capital. Amounts go to the RL audit log only; the
        # alert names the coin(s), never a quantity or amount.
        # detail['krw_excess'] is the surplus above live capital,
        # recorded once below (fresh start only).
        # A resumed live ledger (it may hold a position) is not put
        # through the clean-start gate again; reconciliation below
        # still checks it against the exchange.
        if is_live_resume(bot, cfg):
            ok, reason, detail = True, None, {}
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
            raise SystemExit('refusing live: clean start failed: ' + reason)
        start_excess = float(detail.get('krw_excess', 0.0) or 0.0)
        # Gate (3): reconcile the local ledger (fresh or resumed)
        # against the exchange BEFORE bootstrapping. A resumed start
        # keeps the krw_excess recorded in its state file -- the
        # gate-2b figure is only a pass/fail check and is NOT
        # re-recorded, so a deposit/withdrawal since the first start
        # shows up as a reconcile mismatch (fail closed). A fresh
        # start records the gate-2b surplus now.
        bot.engine = load_live_engine(bot, cfg, start_excess)
        data = shared.load()
        if data is not None:
            if should_bootstrap(bot.engine):
                # Fresh BTC ledger: ETH's KRW is not part of the pool.
                bot.engine.krw_excess = start_excess - data['booked']['ETH']
                shared.set_pool(bot.engine.krw_excess, 'BTC', bot.engine.cash)
            else:
                bot.engine.krw_excess = float(data['pool'])
        ok, detail = bot._reconcile_now(bot.engine.cash, bot.engine.qty)
        if not ok:
            bot._alert('reconcile_mismatch',
                       'live start refused: ' + str(detail.get('reason')))
            raise SystemExit('refusing live: balance mismatch: '
                             + str(detail))
        # Gate (4): bootstrap (parquet or REST). A fresh live start
        # warms the indicators, then resets the paper ledger to the
        # exchange balances; a held exchange position refuses start.
        if not should_bootstrap(bot.engine):
            print('resumed from state: last_minute='
                  + str(bot.engine.last_minute)
                  + ' ready=' + str(bot.engine.ready)
                  + ' position=' + str(bot.engine.position is not None))
        else:
            source = cfg.get('bootstrap', {}).get('source', 'parquet')
            if source == 'rest':
                try:
                    n = bootstrap_rest(bot.engine)
                except BootstrapError as exc:
                    bot._alert('state_corrupt', 'REST bootstrap failed: '
                               + str(exc)[:200])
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
                    total = float(acc.get('balance') or 0.0)
                    total += float(acc.get('locked') or 0.0)
                except (TypeError, ValueError):
                    continue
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
                raise SystemExit('refusing live: exchange already holds '
                                 + ','.join(dirty)
                                 + '; cannot map to a Keltner position')
            # The bot only ever owns live.capital. The rest of the
            # account stays untouched: re-derive the surplus from
            # this fresh reading (no trade happened since gate 2b, so
            # it equals start_excess unless the account moved in
            # between) and keep it in the engine state.
            live_capital = float(cfg['live']['capital'])
            bot.engine.position = None
            bot.engine.qty = 0.0
            bot.engine.cash = live_capital
            if krw_found:
                if exchange_krw < live_capital:
                    # The account moved between gate 2b and here
                    # (withdrawal): refuse rather than record a
                    # negative surplus.
                    bot._alert('clean_start_blocked',
                               'clean start blocked: KRW balance is below '
                               'live capital')
                    raise SystemExit('refusing live: clean start failed: '
                                     'krw_mismatch')
                bot.engine.krw_excess = exchange_krw - live_capital
                if data is not None:
                    bot.engine.krw_excess -= data['booked']['ETH']
                    if bot.engine.krw_excess < 0.0:
                        raise SystemExit('refusing live: clean start failed: '
                                         'krw_mismatch')
                    shared.set_pool(bot.engine.krw_excess, 'BTC',
                                    bot.engine.cash)
            bot._persist()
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
