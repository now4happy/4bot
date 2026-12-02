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
    'feed_disconnect': '피드 끊김',
    'feed_reconnect': '피드 재연결',
    'feed_stale': '피드 정체',
    'data_gap': '데이터 공백',
    'state_corrupt': '상태 파일 손상',
    'dust_held': '먼지 포지션 보유 중',
    'stop_triggered': '손절 감지 (웹소켓 틱)',
    'order_failed': '주문 실패',
    'order_unknown': '주문 상태 미확인',
    'reconcile_mismatch': '잔고 불일치',
    'kill_switch': '킬 스위치 발동',
    'failsafe_halt': '페일세이프 중단',
    'live_fee_mismatch': '실수수료 불일치',
    'clean_start_blocked': '깨끗한 시작 차단',
}


def format_alert(kind, detail, when=None):
    """Build the alert text. Pure function, no network, no credentials."""
    label = LABELS.get(kind, kind)
    stamp = (when or datetime.now()).strftime('%Y-%m-%d %H:%M:%S')
    return '[A2 켈트너 paper] ' + label + ' | ' + stamp + ' | ' + str(detail)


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

    def send(self, kind, detail, when=None):
        """Send one alert. Returns (ok, reason). Never raises."""
        text = format_alert(kind, detail, when)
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
