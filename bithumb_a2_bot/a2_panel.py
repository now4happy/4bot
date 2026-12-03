#!/usr/bin/env python3
"""Telegram control panel for the A2 Keltner live bot.

Reuses the 4bot structure (b_core.tg_api / send_panel and
main.telegram_polling_loop / handle_callback / handle_message) with
A2-only screens. No DCA screens or buttons exist here (no method_*,
prof_*, ask_buy, ask_day, ask_custom, sma_* views).

Screens:
- main: mode, ready, position/stop, cash, recent fills.
- control: power toggle, kill switch on/off, websocket on/off.
- balance: get_accounts() result.
- history: recent fills/trades from state.

Buttons (callback_data): main, control, balance, history,
toggle_power, kill_on, kill_off, ws_on, ws_off.

Credentials come from the same source as alerts.py: explicit
arguments, environment A2_TELEGRAM_BOT_TOKEN / A2_TELEGRAM_CHAT_ID,
or the telegram.env file named by config alerts.env_file. The
b_core hard-coded CHAT_ID default is NOT used. The chat id is
checked in handle_callback exactly as in main.py (any other chat
is ignored).

The panel runs in its own daemon thread; a polling failure never
stops the bot. Power off blocks new entries (the 4bot power
pattern); it never blocks exits.
"""

import json
import os
import threading
import time
import urllib.error
import urllib.request

try:
    import replay_log as RL
except ImportError:  # pragma: no cover
    RL = None

from alerts import _read_env_file  # noqa: E402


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


def build_main_view(snap):
    """Main screen. snap: dict from the bot (see A2Panel.snapshot)."""
    pos = snap.get('position')
    if pos:
        pos_line = ('포지션: 보유 중 (진입 %s원, 손절 %s원, 수량 %s %s)'
                    % (pos.get('entry'), pos.get('stop'), pos.get('qty'),
                       snap.get('coin', 'BTC')))
    else:
        pos_line = '포지션: 없음'
    text = ('[A2 켈트너 %s]\n\n'
            '모드: %s\n'
            'ready: %s (4시간 봉 %s개)\n'
            '%s\n'
            '현금: %s원 / %s: %s\n'
            '체결: %s건\n'
            '전원: %s | 킬 스위치: %s | 웹소켓: %s'
            % (snap.get('version', ''), snap.get('mode', 'paper'),
               snap.get('ready'), snap.get('bars_completed'),
               pos_line, snap.get('cash'), snap.get('coin', 'BTC'),
               snap.get('qty'),
               snap.get('fills', 0),
               'ON' if snap.get('power', True) else 'OFF',
               '발동' if snap.get('kill_switch') else '해제',
               'ON' if snap.get('ws_enabled') else 'OFF'))
    kb = [[{'text': '자산 상황판', 'callback_data': 'balance'}],
          [{'text': '제어반', 'callback_data': 'control'}],
          [{'text': '거래내역', 'callback_data': 'history'}]]
    return text, kb


def build_control_view(snap):
    power = snap.get('power', True)
    kill = bool(snap.get('kill_switch'))
    ws_on = bool(snap.get('ws_enabled'))
    text = ('[A2 켈트너 제어반]\n\n'
            '전체 전원: %s\n'
            '킬 스위치: %s (켜면 신규 진입 중단, 청산은 계속)\n'
            '웹소켓 감시: %s\n\n'
            '전원을 끄면 신규 진입이 중단됩니다. 청산 주문은 막지 않습니다.'
            % ('ON' if power else 'OFF',
               '발동 중' if kill else '해제',
               'ON' if ws_on else 'OFF'))
    kb = [[{'text': '전원 끄기' if power else '전원 켜기',
            'callback_data': 'toggle_power'}],
          [{'text': '킬 스위치 켜기' if not kill else '킬 스위치 끄기',
            'callback_data': 'kill_off' if kill else 'kill_on'}],
          [{'text': '웹소켓 끄기' if ws_on else '웹소켓 켜기',
            'callback_data': 'ws_off' if ws_on else 'ws_on'}],
          [{'text': '메인', 'callback_data': 'main'}]]
    return text, kb


def build_balance_view(accounts, snap=None):
    """Balance screen from get_accounts() output (may be [])."""
    lines = ['[A2 켈트너 자산 상황판]']
    if not accounts:
        lines.append('잔고 조회 실패 (거래소 응답 없음)')
    else:
        for acc in accounts:
            if not isinstance(acc, dict):
                continue
            lines.append('%s: 보유 %s (잠김 %s, 평단 %s)'
                         % (acc.get('currency'),
                            acc.get('balance'), acc.get('locked'),
                            acc.get('avg_buy_price')))
    kb = [[{'text': '새로고침', 'callback_data': 'balance'},
           {'text': '제어반', 'callback_data': 'control'}],
          [{'text': '메인', 'callback_data': 'main'}]]
    return '\n'.join(lines), kb


def build_history_view(history_lines):
    """History screen. history_lines: recent fill/trade strings."""
    text = '[A2 켈트너 최근 거래내역]\n\n' + (
        '\n'.join(history_lines[-15:]) if history_lines else '내역 없음')
    kb = [[{'text': '자산 상황판', 'callback_data': 'balance'},
           {'text': '메인', 'callback_data': 'main'}]]
    return text, kb


class A2Panel:
    """Telegram panel: polling loop + callback/message dispatch.

    snapshot: callable() -> dict for the views. actions: dict of
    callables toggle_power/kill_on/kill_off/ws_on/ws_off.
    get_accounts: callable() -> list (or None). get_history:
    callable() -> list of strings (or None).
    """

    def __init__(self, token=None, chat_id=None, env_file=None,
                 snapshot=None, actions=None, get_accounts=None,
                 get_history=None, tg_caller=None):
        self.token, self.chat_id = resolve_panel_credentials(
            token, chat_id, env_file)
        self.snapshot = snapshot or (lambda: {})
        self.actions = actions or {}
        self.get_accounts = get_accounts
        self.get_history = get_history
        self.tg_caller = tg_caller or (
            _default_tg_caller(self.token) if self.token else None)
        self._stop = threading.Event()
        self._thread = None
        self._offset = None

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
        self.tg_api('sendMessage', payload)

    # -- dispatch ------------------------------------------------------
    def _snap(self):
        try:
            return self.snapshot() or {}
        except Exception:
            return {}

    def _run_action(self, name):
        fn = self.actions.get(name)
        if fn is None:
            return None
        try:
            return fn()
        except Exception:
            return None

    def handle_callback(self, cb):
        """One callback_query. Returns True if handled."""
        if str(cb.get('message', {}).get('chat', {}).get('id', '')) != str(self.chat_id):
            return False
        cb_id = cb.get('id')
        data = cb.get('data', '')
        msg_id = cb.get('message', {}).get('message_id')
        if RL is not None:
            try:
                RL.ev('user_event', 'tg_button', 'ok', None, actor='user',
                      button=RL.button(data), seen_message_id=msg_id)
            except Exception:
                pass
        self.tg_api('answerCallbackQuery', {'callback_query_id': cb_id})
        snap = self._snap()
        if data == 'balance':
            accounts = self.get_accounts() if self.get_accounts else []
            self.send_panel(*build_balance_view(accounts, snap), msg_id)
        elif data == 'control':
            self.send_panel(*build_control_view(snap), msg_id)
        elif data == 'main':
            self.send_panel(*build_main_view(snap), msg_id)
        elif data == 'history':
            history = self.get_history() if self.get_history else []
            self.send_panel(*build_history_view(history), msg_id)
        elif data == 'toggle_power':
            self._run_action('toggle_power')
            self.send_panel(*build_control_view(self._snap()), msg_id)
        elif data == 'kill_on':
            self._run_action('kill_on')
            self.send_panel(*build_control_view(self._snap()), msg_id)
        elif data == 'kill_off':
            self._run_action('kill_off')
            self.send_panel(*build_control_view(self._snap()), msg_id)
        elif data == 'ws_on':
            self._run_action('ws_on')
            self.send_panel(*build_control_view(self._snap()), msg_id)
        elif data == 'ws_off':
            self._run_action('ws_off')
            self.send_panel(*build_control_view(self._snap()), msg_id)
        else:
            return False
        return True

    def handle_message(self, msg):
        """One message. Returns True if handled."""
        if str(msg.get('chat', {}).get('id', '')) != str(self.chat_id):
            return False
        text = msg.get('text', '').strip()
        if not text:
            return False
        snap = self._snap()
        if text in ('/balance', '상황판', '잔고'):
            accounts = self.get_accounts() if self.get_accounts else []
            self.send_panel(*build_balance_view(accounts, snap))
        elif text in ('/control', '제어반'):
            self.send_panel(*build_control_view(snap))
        else:
            self.send_panel(*build_main_view(snap))
        return True

    # -- polling loop --------------------------------------------------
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
        return True

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
            return True
        return False


class _CoinPanel(A2Panel):
    """One coin's screens inside the two-coin panel. Same screens and
    actions as A2Panel; every button gets the coin prefix."""

    def __init__(self, coin, parent, **hooks):
        super().__init__(token=parent.token, chat_id=parent.chat_id,
                         tg_caller=parent.tg_caller, **hooks)
        self.coin = coin

    def send_panel(self, text, inline_kb, msg_id=None):
        prefix = self.coin.lower() + ':'
        kb = [[{'text': b['text'], 'callback_data': prefix + b['callback_data']}
               for b in row] for row in inline_kb]
        kb.append([{'text': '코인 선택', 'callback_data': 'home'}])
        super().send_panel('[' + self.coin + '] ' + text, kb, msg_id)


class MultiCoinPanel(A2Panel):
    """First screen picks BTC or ETH. ONE polling thread for both.

    coins: {coin: hooks dict (snapshot/actions/get_accounts/get_history)
    or a string saying why that coin is not running}.
    """

    def __init__(self, coins, token=None, chat_id=None, env_file=None,
                 tg_caller=None):
        super().__init__(token=token, chat_id=chat_id, env_file=env_file,
                         tg_caller=tg_caller)
        self.coins = dict(coins)
        self.subs = {c: _CoinPanel(c, self, **h) for c, h in coins.items()
                     if isinstance(h, dict)}

    def send_home(self, msg_id=None):
        lines = ['[A2 켈트너] 코인 선택']
        row = []
        for coin, hooks in self.coins.items():
            if isinstance(hooks, dict):
                row.append({'text': coin, 'callback_data':
                            coin.lower() + ':main'})
            else:
                lines.append('%s: 실행 안 함 (%s)' % (coin, hooks))
        self.send_panel('\n'.join(lines), [row] if row else [], msg_id)

    def handle_callback(self, cb):
        if str(cb.get('message', {}).get('chat', {}).get('id', '')) != str(self.chat_id):
            return False
        data = cb.get('data', '')
        coin, sep, action = data.partition(':')
        sub = self.subs.get(coin.upper()) if sep else None
        if sub is not None:
            return sub.handle_callback(dict(cb, data=action))
        # 'home', or an unprefixed button from an old message: no action,
        # only the coin picker.
        self.tg_api('answerCallbackQuery', {'callback_query_id': cb.get('id')})
        self.send_home(cb.get('message', {}).get('message_id'))
        return True

    def handle_message(self, msg):
        if str(msg.get('chat', {}).get('id', '')) != str(self.chat_id):
            return False
        if not msg.get('text', '').strip():
            return False
        self.send_home()
        return True
