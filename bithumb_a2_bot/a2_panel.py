#!/usr/bin/env python3
"""Telegram control panel for the A2 Keltner live bot.

Three screens, no intermediate coin picker:

- board (상황판): both coins at a glance, with the price levels that
  trigger buys and sells.
- coin (BTC / ETH): one coin's status, seed change, history,
  pause/resume.
- history (거래내역): recent fills in plain Korean.

Inline buttons under each message are the only menu; there is no
bottom reply keyboard (startup removes any stale one). Typed labels
(상황판 / BTC / ETH, and legacy BTC 설정 / ETH 설정 / 전체 상황판 /
도움말) still go straight to the matching screen. Buttons on old
panel messages (control/balance/kill_on/...) land on the matching
new screen instead of doing nothing.

Seed (capital) change: [시드 변경] asks for a number (20만 also
works), shows a confirmation with where the money comes from/goes,
and only then queues the change on the coin bot, which applies it at
its next poll and reports back by alert. The panel itself never
touches money or the ledger.

Credentials come from the same source as alerts.py: explicit
arguments, environment A2_TELEGRAM_BOT_TOKEN / A2_TELEGRAM_CHAT_ID,
or the telegram.env file named by config alerts.env_file. The chat id
is checked on every update; any other chat is ignored.

The panel runs in its own daemon thread; a polling failure never
stops the bot. Pause is the persistent kill switch: it blocks new
entries across restarts and never blocks exits.
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

try:
    import replay_log as RL
except ImportError:  # pragma: no cover
    RL = None

from alerts import _read_env_file  # noqa: E402

BOARD_LABELS = ('상황판', '전체 상황판', '잔고', '도움말', '/balance',
                '/help', '/start')
COIN_LABELS = {
    'BTC': ('BTC', 'BTC 설정', '비트코인'),
    'ETH': ('ETH', 'ETH 설정', '이더리움'),
}
SEED_INPUT_TIMEOUT = 300  # seconds to answer the seed prompt


def resolve_panel_credentials(token=None, chat_id=None, env_file=None):
    token = token or os.environ.get('A2_TELEGRAM_BOT_TOKEN')
    chat_id = chat_id or os.environ.get('A2_TELEGRAM_CHAT_ID')
    if (not token or not chat_id) and env_file:
        env = _read_env_file(env_file)
        if not token:
            token = env.get('TELEGRAM_BOT_TOKEN') or env.get('BOT_TOKEN')
        if not chat_id:
            chat_id = env.get('TELEGRAM_CHAT_ID') or env.get('CHAT_ID')
    return token, chat_id


def _default_tg_caller(token):
    def call(method, payload=None):
        url = 'https://api.telegram.org/bot%s/%s' % (token, method)
        data = json.dumps(payload or {}, ensure_ascii=False).encode('utf-8')
        req = urllib.request.Request(
            url, data=data, headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except (urllib.error.URLError, TimeoutError, OSError,
                ValueError):
            return None
    return call


# -- formatting -------------------------------------------------------

def fmt_won(value):
    if value is None:
        return '-'
    return format(int(round(float(value))), ',') + '원'


def fmt_pct(value):
    if value is None:
        return ''
    return '%+.1f%%' % value


def fmt_qty(value):
    if value is None:
        return '-'
    text = '%.8f' % float(value)
    return text.rstrip('0').rstrip('.') or '0'


def parse_seed_amount(text):
    """'200000' / '200,000' / '20만' / '20만원' -> 200000.0, else None."""
    m = re.match(r'^\s*([\d,]+(?:\.\d+)?)\s*(만)?\s*원?\s*$',
                 str(text or ''))
    if not m:
        return None
    try:
        amount = float(m.group(1).replace(',', ''))
    except ValueError:
        return None
    if m.group(2):
        amount *= 10000.0
    return amount


def _status_word(snap):
    if snap.get('paused'):
        return '일시정지'
    if snap.get('halted'):
        return '진입 중단'
    if not snap.get('ready'):
        return '지표 준비 중'
    return '가동 중'


def _halt_tags(snap):
    """Short human-readable halt reasons for operator visibility."""
    if not snap.get('halted'):
        return []
    tags = []
    reason = str(snap.get('halt_reason') or '')
    manual = snap.get('manual_reasons') or []
    if snap.get('fee_halted') or reason.startswith('fee_rate_mismatch'):
        tags.append('수수료 불일치')
    if (reason == 'order_state_unknown'
            or 'order_state_unknown' in manual):
        tags.append('주문 상태 수동 확인 필요')
    elif manual:
        tags.append('수동 확인 필요')
    if (snap.get('save_error') or reason == 'order_save_failed'
            or 'order_save_failed' in manual):
        tags.append('주문 저장 실패')
    if (snap.get('exits_blocked') or reason == 'exit_storage_frozen'
            or 'exit_storage_frozen' in manual):
        tags.append('청산 보류(저장 파일 손상)')
    if 'reconcile_mismatch' in reason or 'ledger_mismatch' in reason:
        tags.append('잔고 불일치')
    # v1.1.6 (B7): the real ledger's own entry block.
    block = str(snap.get('entry_block') or '')
    block_tag = _ENTRY_BLOCK_KO.get(block)
    if block_tag is None and block.startswith('manual:') and not manual:
        block_tag = '수동 확인 필요'
    if block_tag and block_tag not in tags:
        tags.append(block_tag)
    if not tags and reason:
        tags.append(reason[:40])
    return tags


_ENTRY_BLOCK_KO = {
    'entry_pending': '매수 결과 확인 중',
    'exit_pending': '매도 진행 중',
    'cumulative_drift': '누적 체결 차이 초과',
    'ledger_unreadable': '실장부 읽기 실패',
}


def _exit_tail(snap):
    """How the exit side stands, for the halt line."""
    if snap.get('exits_blocked'):
        return ' (신규 청산도 저장 복구 전까지 중단)'
    if snap.get('exit_stopped'):
        return ' (청산 멈춤: 수동 확인 필요 - %s)' % ', '.join(
            snap['exit_stopped'][:3])
    if snap.get('exit_waiting'):
        if snap.get('exit_coins_left', True):
            return (' (수동 확인 필요, 원인이 풀리면 매도 - %s)'
                    % ', '.join(snap['exit_waiting'][:3]))
        return (' (수동 확인 필요 - %s, 봇 코인은 다 팔았어)'
                % ', '.join(snap['exit_waiting'][:3]))
    return ' (청산은 계속 실행)'


def _dist_text(level, price):
    """' (지금보다 +5,287,581원, +8.4%)' — how far the level is from
    the current price, signed (positive = level above price)."""
    if not level or not price:
        return ''
    diff = float(level) - float(price)
    pct = diff / float(price) * 100.0
    sign = '+' if diff >= 0 else '-'
    return ' (지금보다 %s%s원, %s)' % (
        sign, format(abs(int(round(diff))), ','), fmt_pct(pct))


def _level_lines(snap, indent):
    """Buy/sell threshold lines with distance from the current price."""
    price = snap.get('price')
    lines = []
    if not snap.get('position') and snap.get('entry_level'):
        lines.append(indent + '매수 기준 %s 위로 마감하면 매수%s'
                     % (fmt_won(snap['entry_level']),
                        _dist_text(snap['entry_level'], price)))
    if snap.get('exit_level'):
        lines.append(indent + '매도 기준 %s 아래로 마감하면 매도%s'
                     % (fmt_won(snap['exit_level']),
                        _dist_text(snap['exit_level'], price)))
    return lines


def _coin_block(snap):
    """Board lines for one coin."""
    coin = snap.get('coin', '?')
    price = snap.get('price')
    pos = snap.get('position')
    head = coin + ' ' + fmt_won(price)
    if pos:
        head += ' · 보유 중'
        pct = snap.get('unrealized_pct')
        if pct is not None:
            head += ' ' + fmt_pct(pct)
    else:
        head += ' · 보유 없음'
    status = _status_word(snap)
    if status != '가동 중':
        head += ' · ' + status
        tags = _halt_tags(snap)
        if tags:
            head += ' (' + ', '.join(tags) + ')'
    lines = [head]
    if pos:
        lines.append('  진입 %s · 손절 %s · %s %s'
                     % (fmt_won(pos.get('entry')),
                        fmt_won(pos.get('stop')),
                        fmt_qty(pos.get('qty')), coin))
        if snap.get('no_real_position'):
            lines.append('  (실물 없음: 실제 매수를 건너뛴 장부 포지션)')
    if snap.get('exit_stopped'):
        lines.append('  청산 멈춤: 수동 확인 필요')
    if snap.get('ready'):
        lines.extend(_level_lines(snap, '  '))
    seed_line = '  시드 %s · 현금 %s' % (fmt_won(snap.get('capital')),
                                          fmt_won(snap.get('cash')))
    if pos:
        seed_line += ' · 평가 %s' % fmt_won(snap.get('equity'))
    lines.append(seed_line)
    return lines


def build_board_view(entries):
    """entries: [(coin, snap dict or reason string), ...] in order."""
    lines = ['[A2 켈트너 상황판]']
    row = []
    for coin, snap in entries:
        lines.append('')
        if isinstance(snap, dict):
            lines.extend(_coin_block(snap))
            row.append({'text': coin,
                        'callback_data': coin.lower() + ':main'})
        else:
            lines.append('%s 실행 안 함 (%s)' % (coin, snap))
    row.append({'text': '새로고침', 'callback_data': 'board'})
    return '\n'.join(lines), [row]


def build_coin_view(snap, others=()):
    """others: other running coins, for the navigation row. There is
    no bottom reply keyboard; inline buttons are the only menu."""
    coin = snap.get('coin', '?')
    pos = snap.get('position')
    lines = ['[%s] %s · %s'
             % (coin, _status_word(snap),
                '보유 중' if pos else '보유 없음'),
             '현재가 ' + fmt_won(snap.get('price'))]
    if pos:
        pct = snap.get('unrealized_pct')
        lines.append('진입 %s · 손절 %s · %s %s%s'
                     % (fmt_won(pos.get('entry')),
                        fmt_won(pos.get('stop')),
                        fmt_qty(pos.get('qty')), coin,
                        (' (' + fmt_pct(pct) + ')') if pct is not None
                        else ''))
        if snap.get('no_real_position'):
            lines.append('실물 없음: 실제 매수를 건너뛴 장부 포지션이라 '
                         '청산 때 실제로 팔지 않아.')
    owned = snap.get('owned_qty')
    if owned is not None and snap.get('live') and (
            owned > 0 or snap.get('exit_pending')):
        lines.append('실제 보유(봇 장부) %s %s%s'
                     % (fmt_qty(owned), coin,
                        ' · 매도 진행 중' if snap.get('exit_pending') else ''))
    if snap.get('ready'):
        lines.extend(_level_lines(snap, ''))
        if not pos and snap.get('next_buy_notional'):
            lines.append('다음 매수 예상 약 %s (손절하면 -%s)'
                         % (fmt_won(snap['next_buy_notional']),
                            fmt_won(snap.get('next_buy_risk'))))
    seed_line = '시드 %s · 현금 %s' % (fmt_won(snap.get('capital')),
                                        fmt_won(snap.get('cash')))
    if pos:
        seed_line += ' · 평가 %s' % fmt_won(snap.get('equity'))
    lines.append(seed_line)
    tags = _halt_tags(snap)
    if snap.get('halted') and tags:
        lines.append('진입 중단 사유: ' + ', '.join(tags) + _exit_tail(snap))
    elif snap.get('exit_stopped'):
        lines.append('청산 멈춤: 수동 확인 필요 - '
                     + ', '.join(snap['exit_stopped'][:3]))
    if snap.get('seed_pending'):
        lines.append('시드 변경 적용 대기 중이야.')
    prefix = coin.lower() + ':'
    kb = [[{'text': '시드 변경', 'callback_data': prefix + 'seed'},
           {'text': '거래내역', 'callback_data': prefix + 'history'}],
          [{'text': '매매 재개' if snap.get('paused') else '매매 일시정지',
            'callback_data': prefix + ('resume' if snap.get('paused')
                                       else 'pause')}]]
    nav = [{'text': '상황판', 'callback_data': 'board'}]
    for other in others:
        nav.append({'text': other,
                    'callback_data': other.lower() + ':main'})
    kb.append(nav)
    return '\n'.join(lines), kb


_REASON_KO = {'entry': '', 'stop': ' (손절)', 'signal': ' (신호)'}


def build_history_view(coin, fills):
    """fills: [{time, side, qty, price, reason}, ...] oldest first."""
    lines = ['[%s 거래내역]' % coin, '']
    if not fills:
        lines.append('아직 거래가 없어.')
    for fill in fills[-15:]:
        when = str(fill.get('time', ''))[5:16].replace('T', ' ')
        side = '매수' if fill.get('side') == 'buy' else '매도'
        lines.append('%s %s %s %s @ %s%s'
                     % (when, side, fmt_qty(fill.get('qty')), coin,
                        fmt_won(fill.get('price')),
                        _REASON_KO.get(fill.get('reason'), '')))
    kb = [[{'text': coin + ' 화면',
            'callback_data': coin.lower() + ':main'},
           {'text': '상황판', 'callback_data': 'board'}]]
    return '\n'.join(lines), kb


def build_seed_prompt_view(snap):
    coin = snap.get('coin', '?')
    lines = ['[%s 시드 변경]' % coin, '',
             '지금 시드 %s' % fmt_won(snap.get('capital'))]
    if snap.get('pool') is not None:
        lines.append('계좌 여유분 %s까지 늘릴 수 있어.'
                     % fmt_won(snap['pool']))
    lines.append('새 시드를 숫자로 보내줘. 예: 200000 또는 20만')
    if snap.get('min_seed'):
        lines.append('최소 %s부터 가능해.' % fmt_won(snap['min_seed']))
    kb = [[{'text': '취소',
            'callback_data': coin.lower() + ':seed_cancel'}]]
    return '\n'.join(lines), kb


def _seed_quote(snap, amount):
    """Estimated first-buy notional at the new seed (flat only)."""
    atr = snap.get('atr')
    price = snap.get('price')
    if not atr or not price or snap.get('position'):
        return None
    delta = amount - float(snap.get('capital') or 0.0)
    equity = float(snap.get('equity') or 0.0) + delta
    cash = float(snap.get('cash') or 0.0) + delta
    dist = float(snap.get('stop_atr') or 2) * float(atr)
    if dist <= 0 or equity <= 0 or cash <= 0:
        return None
    qty = float(snap.get('risk') or 0.01) * equity / dist
    qty = min(qty, cash / (float(price)
                           * (1.0 + float(snap.get('fee_rate') or 0.0))))
    return qty * float(price)


def build_seed_confirm_view(snap, amount):
    coin = snap.get('coin', '?')
    capital = float(snap.get('capital') or 0.0)
    delta = amount - capital
    lines = ['[%s 시드 변경 확인]' % coin, '',
             '시드 %s → %s' % (fmt_won(capital), fmt_won(amount))]
    if delta > 0:
        lines.append('늘리는 %s은 계좌 여유분에서 가져와.'
                     % fmt_won(delta))
    elif delta < 0:
        lines.append('줄이는 %s은 계좌 여유분으로 돌려놔.'
                     % fmt_won(-delta))
    quote = _seed_quote(snap, amount)
    if quote:
        lines.append('다음 매수 예상 약 %s' % fmt_won(quote))
    lines.append('확인하면 다음 점검 때 적용하고 알려줄게.')
    prefix = coin.lower() + ':'
    kb = [[{'text': '확인',
            'callback_data': prefix + 'seed_confirm:'
            + str(int(round(amount)))},
           {'text': '취소', 'callback_data': prefix + 'seed_cancel'}]]
    return '\n'.join(lines), kb


class A2Panel:
    """Telegram panel: polling loop + callback/message dispatch.

    coins: {coin: hooks dict or reason string}. Hooks:
      snapshot() -> dict (see build_coin_view fields)
      actions: {'pause': fn, 'resume': fn,
                'request_seed': fn(amount) -> (ok, message)}
      get_history() -> [{time, side, qty, price, reason}, ...]
    """

    def __init__(self, coins, token=None, chat_id=None, env_file=None,
                 tg_caller=None):
        self.token, self.chat_id = resolve_panel_credentials(
            token, chat_id, env_file)
        self.coins = dict(coins)
        self.tg_caller = tg_caller or (
            _default_tg_caller(self.token) if self.token else None)
        self._stop = threading.Event()
        self._thread = None
        self._offset = None
        self._seed_wait = None  # (coin, deadline epoch)

    @property
    def configured(self):
        return bool(self.token and self.chat_id and self.tg_caller)

    # -- sending -------------------------------------------------------
    def tg_api(self, method, payload=None):
        if self.tg_caller is None:
            return None
        try:
            return self.tg_caller(method, payload)
        except Exception:
            return None

    def send_panel(self, text, inline_kb, msg_id=None):
        payload = {'chat_id': self.chat_id, 'text': text,
                   'reply_markup': {'inline_keyboard': inline_kb}}
        if msg_id:
            payload['message_id'] = msg_id
            res = self.tg_api('editMessageText', payload)
            if res and (res.get('ok')
                        or 'not modified' in str(res.get('description', ''))):
                return
        payload.pop('message_id', None)
        self.tg_api('sendMessage', payload)

    def send_startup(self):
        """Show the board once at startup and remove any bottom reply
        keyboard: inline buttons under each message are the only
        menu. Two messages, because one reply_markup cannot carry
        both inline buttons and a keyboard removal."""
        self.show_board()
        self.tg_api('sendMessage', {
            'chat_id': self.chat_id,
            'text': '아래 키보드는 없앴어. 메뉴는 메시지 아래 버튼으로 봐.',
            'reply_markup': {'remove_keyboard': True}})

    # -- snapshots -------------------------------------------------------
    def _snap(self, coin):
        hooks = self.coins.get(coin)
        if not isinstance(hooks, dict):
            return None
        try:
            snap = hooks['snapshot']() or {}
        except Exception:
            snap = {}
        snap.setdefault('coin', coin)
        return snap

    def _entries(self):
        entries = []
        for coin, hooks in self.coins.items():
            if isinstance(hooks, dict):
                entries.append((coin, self._snap(coin)))
            else:
                entries.append((coin, hooks))
        return entries

    def _action(self, coin, name, *args):
        hooks = self.coins.get(coin)
        if not isinstance(hooks, dict):
            return None
        fn = (hooks.get('actions') or {}).get(name)
        if fn is None:
            return None
        try:
            return fn(*args)
        except Exception:
            return None

    # -- screens ---------------------------------------------------------
    def show_board(self, msg_id=None):
        self.send_panel(*build_board_view(self._entries()), msg_id)

    def _others(self, coin):
        return [c for c, hooks in self.coins.items()
                if c != coin and isinstance(hooks, dict)]

    def show_coin(self, coin, msg_id=None):
        snap = self._snap(coin)
        if snap is None:
            self.show_board(msg_id)
            return
        self.send_panel(*build_coin_view(snap, self._others(coin)),
                        msg_id)

    def show_history(self, coin, msg_id=None):
        hooks = self.coins.get(coin)
        fills = []
        if isinstance(hooks, dict) and hooks.get('get_history'):
            try:
                fills = hooks['get_history']() or []
            except Exception:
                fills = []
        self.send_panel(*build_history_view(coin, fills), msg_id)

    # -- dispatch --------------------------------------------------------
    def _chat_ok(self, chat_id):
        return str(chat_id) == str(self.chat_id)

    def handle_callback(self, cb):
        """One callback_query. Returns True if handled."""
        if not self._chat_ok(cb.get('message', {}).get('chat', {})
                             .get('id', '')):
            return False
        data = cb.get('data', '')
        msg_id = cb.get('message', {}).get('message_id')
        if RL is not None:
            try:
                RL.ev('user_event', 'tg_button', 'ok', None, actor='user',
                      button=RL.button(data), seen_message_id=msg_id)
            except Exception:
                pass
        self.tg_api('answerCallbackQuery',
                    {'callback_query_id': cb.get('id')})
        coin, sep, action = data.partition(':')
        coin = coin.upper()
        if not sep or coin not in self.coins:
            # 'board', 'home', or an unprefixed button from an old
            # message: the board is always a safe landing screen.
            self._seed_wait = None
            self.show_board(msg_id)
            return True
        if action in ('main', 'control', 'toggle_power', 'ws_on',
                      'ws_off', 'seed_cancel'):
            self._seed_wait = None
            self.show_coin(coin, msg_id)
        elif action in ('history',):
            self._seed_wait = None
            self.show_history(coin, msg_id)
        elif action in ('balance',):
            self._seed_wait = None
            self.show_board(msg_id)
        elif action in ('pause', 'kill_on'):
            self._seed_wait = None
            self._action(coin, 'pause')
            self.show_coin(coin, msg_id)
        elif action in ('resume', 'kill_off'):
            self._seed_wait = None
            self._action(coin, 'resume')
            self.show_coin(coin, msg_id)
        elif action == 'seed':
            snap = self._snap(coin)
            if snap is None:
                self.show_board(msg_id)
            else:
                self._seed_wait = (coin, time.time()
                                   + SEED_INPUT_TIMEOUT)
                self.send_panel(*build_seed_prompt_view(snap), msg_id)
        elif action.startswith('seed_confirm:'):
            self._seed_wait = None
            amount = parse_seed_amount(action.split(':', 1)[1])
            result = (self._action(coin, 'request_seed', amount)
                      if amount is not None else None)
            if isinstance(result, tuple) and len(result) == 2:
                _ok, message = result
            else:
                message = '시드 변경을 접수하지 못했어.'
            snap = self._snap(coin)
            if snap is None:
                self.send_panel(message, [], msg_id)
            else:
                text, kb = build_coin_view(snap, self._others(coin))
                self.send_panel(message + '\n\n' + text, kb, msg_id)
        else:
            self.show_coin(coin, msg_id)
        return True

    def handle_message(self, msg):
        """One message. Returns True if handled."""
        if not self._chat_ok(msg.get('chat', {}).get('id', '')):
            return False
        text = (msg.get('text') or '').strip()
        if not text:
            return False
        if self._seed_wait is not None:
            coin, deadline = self._seed_wait
            amount = parse_seed_amount(text)
            if amount is not None and time.time() <= deadline:
                self._seed_wait = None
                snap = self._snap(coin)
                if snap is not None:
                    self.send_panel(
                        *build_seed_confirm_view(snap, amount))
                    return True
            self._seed_wait = None
        if text in BOARD_LABELS:
            self.show_board()
            return True
        for coin, labels in COIN_LABELS.items():
            if text in labels:
                self.show_coin(coin)
                return True
        self.show_board()
        return True

    # -- polling loop ----------------------------------------------------
    def _fetch_updates(self):
        params = {'timeout': 20}
        if self._offset:
            params['offset'] = self._offset
        res = self.tg_api('getUpdates', params)
        if not isinstance(res, dict):
            return []
        return res.get('result', []) or []

    def polling_loop(self):
        """Long-poll getUpdates forever (until stop()). A polling
        failure sleeps and retries; it never raises into the bot."""
        while not self._stop.is_set():
            try:
                for upd in self._fetch_updates():
                    self._offset = upd.get('update_id', 0) + 1
                    try:
                        if 'callback_query' in upd:
                            self.handle_callback(upd['callback_query'])
                        elif 'message' in upd:
                            self.handle_message(upd['message'])
                    except Exception as exc:
                        if RL is not None:
                            try:
                                RL.err('tg_update_handle', exc,
                                       event_type='user_event')
                            except Exception:
                                pass
            except Exception as exc:
                if RL is not None:
                    try:
                        RL.err('tg_poll', exc)
                    except Exception:
                        pass
                self._stop.wait(3)

    def start(self):
        """Start the polling thread. Returns False if unconfigured."""
        if not self.configured:
            return False
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop.clear()
        self._thread = threading.Thread(target=self.polling_loop,
                                        daemon=True, name='a2-panel')
        self._thread.start()
        # Show the board once so the user sees the bot is up, and
        # remove any bottom reply keyboard (inline buttons only).
        try:
            self.send_startup()
        except Exception:
            pass
        return True

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
            return True
        return False


# The two-coin panel is the same class: coins maps each coin to its
# hooks, or to a reason string when that coin is not running.
MultiCoinPanel = A2Panel
