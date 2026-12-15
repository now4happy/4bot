#!/usr/bin/env python3
"""Telegram fault alerts for the A2 Keltner live bot (paper mode only).

Established pattern (from the user's other bots, see
~/memory/domains/01-trading.md): each bot has its own dedicated Telegram
bot (e.g. Hybrid27552bot for the 475050 live bot). The token lives ONLY in
a `telegram.env` file on the server (mode 600), never in any repo or chat.
Alerts are sent with the standard Bot API:
POST https://api.telegram.org/bot<token>/sendMessage
{"chat_id": ..., "text": ...}.

This module follows that pattern exactly:
- The token/chat id come from (in order): explicit arguments, the
  environment variables A2_TELEGRAM_BOT_TOKEN / A2_TELEGRAM_CHAT_ID, or a
  telegram.env file (keys TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID, or
  BOT_TOKEN / CHAT_ID). The env file path comes from the bot config
  (`alerts.env_file`); nothing is hard-coded here.
- If no token/chat id is configured, send() is a no-op that records the
  alert text in self.logged and returns (False, 'unconfigured'). The bot
  writes those records to events.jsonl, so the alert trail exists even
  without Telegram. Nothing is ever asked of the user here.
- The token is NEVER written to any log, file, return value or alert text.
  Only the boolean `configured` is observable.
- send() never raises: network or API failures return (False, reason)
  and are recorded, so a Telegram outage can never crash the bot.

Alert kinds (all paper-mode fault alerts):
  feed_disconnect, feed_reconnect, data_gap, state_corrupt, dust_held,
  stop_triggered.
"""

import json
import os
import urllib.error
import urllib.request
from datetime import datetime

API_URL = 'https://api.telegram.org/bot{token}/sendMessage'

LABELS = {
    'feed_disconnect': '시세 끊김',
    'feed_reconnect': '시세 복구',
    'feed_stale': '시세 정체',
    'data_gap': '시세 공백',
    'state_corrupt': '상태 파일 손상',
    'dust_held': '잔량 매도 미뤄짐',
    'stop_triggered': '손절 가격 도달',
    'order_failed': '주문 실패',
    'order_unknown': '주문 결과 확인 중',
    'order_state_unknown': '주문 상태 확인 필요',
    'order_save_failed': '주문 기록 저장 실패',
    'reconcile_mismatch': '잔고 불일치',
    'kill_switch': '일시정지 중',
    'failsafe_halt': '안전 중단',
    'live_fee_mismatch': '수수료 불일치',
    'clean_start_blocked': '시작 차단',
    'seed_changed': '시드 변경',
    'seed_change_failed': '시드 변경 실패',
    'balance_unavailable': '잔고 조회 실패',
    'balance_recovered': '잔고 조회 복구',
    'manual_hold': '수동 확인 필요',
    'entry_skipped': '진입 건너뜀',
    'entry_filled': '매수 체결 확정',
    'exit_completed': '청산 완료',
    'no_real_exit': '실물 없는 청산 신호',
    'exit_stopped_holding': '청산 멈춤 (코인 보유 중)',
    'bootstrap_short': '지표 준비 데이터 부족',
    'exit_waiting_locked': '청산 대기 (잠긴 수량)',
    'exit_residual': '청산 잔량 정리',
    'exit_waiting_remainder': '청산 대기 (팔 잔량 없음)',
}

# One plain line under the headline: what it means / what happens next.
# Kinds missing here (seed_changed) carry the whole message in detail.
CONSEQUENCES = {
    'feed_disconnect': '시세를 못 받고 있어. 복구되면 알려줄게.',
    'feed_reconnect': '시세 다시 받고 있어.',
    'feed_stale': '시세가 한동안 안 들어오고 있어.',
    'data_gap': '시세 데이터에 공백이 있었어.',
    'state_corrupt': '상태 파일을 못 읽어 시작을 못 했어. 확인이 필요해.',
    'dust_held': '남은 수량이 적어 매도가 미뤄지고 있어.',
    'stop_triggered': '손절 가격에 닿았어.',
    'order_failed': '주문이 나가지 않았어.',
    'order_unknown': '주문 결과를 확인 중이야. 확정되면 알려줄게.',
    'order_state_unknown': '주문 기록 상태가 불분명해 신규 진입을 중단했어. '
                           '수동 확인이 필요해.',
    'order_save_failed': '주문 기록을 저장하지 못해 신규 진입을 중단했어. '
                         '디스크 상태 확인이 필요해.',
    'reconcile_mismatch': '장부와 계좌 잔고가 달라 신규 진입을 중단했어. '
                          '확인이 필요해.',
    'kill_switch': '일시정지 중이라 신규 진입을 안 했어.',
    'failsafe_halt': '안전을 위해 신규 진입을 중단했어.',
    'live_fee_mismatch': '실제 수수료가 설정과 달라 진입을 중단했어. '
                         '최저 수수료 연장을 확인해줘.',
    'clean_start_blocked': '계좌에 코인이 남아 있어 시작을 막았어.',
    'seed_change_failed': '시드를 바꾸지 못했어.',
    'balance_unavailable': '계좌 잔고를 못 읽어 신규 진입을 잠시 '
                           '멈췄어. 복구되면 자동으로 다시 시작해.',
    'balance_recovered': '잔고 다시 읽고 있어. 신규 진입 재개했어.',
    'manual_hold': '사람이 확인해야 하는 상태라 신규 진입을 멈췄어. '
                   '자동으로 풀리지 않아.',
    'entry_skipped': '진입 신호가 났지만 실제 매수는 하지 않았어. '
                     '이 포지션은 장부에만 있고, 청산 신호가 와도 실제로 팔지 않아.',
    'entry_filled': '실제 매수가 체결됐어.',
    'exit_completed': '청산이 끝났어.',
    'no_real_exit': '실제로 사지 않은 포지션의 청산 신호라 실제 매도는 하지 않았어.',
    'exit_stopped_holding': '봇 코인이 남아 있는데 청산이 멈춰 있어. '
                            '사람이 확인하기 전에는 팔지 않아. 1시간마다 다시 알려줘.',
    'bootstrap_short': '지표 준비용 과거 시세를 목표만큼 받지 못했어. '
                       '최소 기준은 넘어서 그대로 시작했어.',
    'exit_waiting_locked': '거래소에 잠긴 수량이 허용오차 안에서 남아 있어. '
                           '잠긴 수량은 팔지 않고, 풀리면 청산을 끝내.',
    'exit_residual': '청산을 끝내면서 장부와 계좌의 작은 차이(허용오차 안)를 '
                     '정리했어. 숫자는 아래에 있어.',
    'exit_waiting_remainder': '봇 장부에는 팔 수량이 남았는데 계좌에 쓸 수 있는 '
                              '수량이 없어. 청산을 끝내지 않고 기다려. '
                              '확인이 필요해.',
}


def format_alert(kind, detail, when=None, coin=None):
    """Build the alert text. Pure function, no network, no credentials.

    Headline first (what happened), then one plain line (what it
    means), then the technical detail in parentheses for diagnosis.
    `when` is accepted for compatibility; Telegram shows the time."""
    label = LABELS.get(kind, kind)
    text = str(detail)
    for prefix in ('[BTC] ', '[ETH] '):
        if text.startswith(prefix):
            if coin is None:
                coin = prefix[1:4]
            text = text[len(prefix):]
            break
    head = '[A2 켈트너] ' + ((coin + ' ') if coin else '') + label
    lines = [head]
    consequence = CONSEQUENCES.get(kind)
    if consequence:
        lines.append(consequence)
    if text:
        if kind in ('seed_changed', 'seed_change_failed'):
            lines.append(text)
        else:
            lines.append('(' + text + ')')
    return '\n'.join(lines)


def _read_env_file(path):
    """Read KEY=VALUE lines from a telegram.env file. Returns a dict."""
    out = {}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                out[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


class AlertSender:
    """Sends Telegram fault alerts, or logs them when unconfigured."""

    def __init__(self, token=None, chat_id=None, env_file=None):
        self.token = token or os.environ.get('A2_TELEGRAM_BOT_TOKEN')
        self.chat_id = chat_id or os.environ.get('A2_TELEGRAM_CHAT_ID')
        if (not self.token or not self.chat_id) and env_file:
            env = _read_env_file(env_file)
            if not self.token:
                self.token = (env.get('TELEGRAM_BOT_TOKEN')
                              or env.get('BOT_TOKEN'))
            if not self.chat_id:
                self.chat_id = (env.get('TELEGRAM_CHAT_ID')
                                or env.get('CHAT_ID'))
        self.logged = []   # alerts recorded while unconfigured (or failed)
        self.sent = []     # alerts sent successfully (kind, when, text)

    @property
    def configured(self):
        return bool(self.token and self.chat_id)

    def send(self, kind, detail, when=None, coin=None):
        """Send one alert. Returns (ok, reason). Never raises."""
        text = format_alert(kind, detail, when, coin=coin)
        stamp = when or datetime.now()
        stamp_iso = stamp.isoformat()
        if not self.configured:
            self.logged.append({'time': stamp_iso, 'event': 'alert',
                                'side': '', 'notional': 0, 'reason': kind,
                                'text': text})
            return False, 'unconfigured'
        payload = json.dumps({'chat_id': self.chat_id, 'text': text},
                             ensure_ascii=False).encode('utf-8')
        req = urllib.request.Request(
            API_URL.format(token=self.token),
            data=payload,
            headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = json.loads(resp.read().decode('utf-8'))
        except (urllib.error.URLError, TimeoutError, OSError,
                ValueError) as exc:
            self.logged.append({'time': stamp_iso, 'event': 'alert',
                                'side': '', 'notional': 0, 'reason': kind,
                                'text': text})
            return False, 'send failed: ' + str(exc)[:200]
        if isinstance(body, dict) and body.get('ok'):
            self.sent.append({'time': stamp_iso, 'event': 'alert',
                              'side': '', 'notional': 0, 'reason': kind,
                              'text': text})
            return True, 'sent'
        self.logged.append({'time': stamp_iso, 'event': 'alert',
                            'side': '', 'notional': 0, 'reason': kind,
                            'text': text})
        return False, 'telegram api error: ' + str(body)[:200]
