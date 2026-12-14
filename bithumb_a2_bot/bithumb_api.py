#!/usr/bin/env python3
"""Bithumb private API client for the A2 Keltner live bot.

Vendor of ~/workspace/4bot/bithumb_laoeo_bot/b_core.py (BOT_VERSION
v4.3.3, live in production there), rewritten on the standard library
only: urllib instead of requests, hand-rolled JWT HS256 (hmac/hashlib/
base64) instead of PyJWT. The meaning is identical to b_core:

- bithumb_headers(query_params=None): JWT HS256, claims access_key /
  nonce (uuid4) / timestamp (epoch ms); when query_params is given,
  query_hash = SHA-512 hex of the urlencoded params and
  query_hash_alg = "SHA512". Header: Authorization: Bearer <jwt>,
  Content-Type: application/json.
- place_order(coin, side, price_or_vol, ord_type):
  POST https://api.bithumb.com/v1/orders, body {"market": "KRW-<coin>",
  "side": side, "ord_type": ord_type}; ord_type "price" puts the KRW
  total (int) in the price field, anything else puts the quantity in
  the volume field. Market buy = ("bid", KRW total, "price"),
  market sell = ("ask", quantity, "market"). Returns (ok, result);
  ok is True only on HTTP 200/201. No response (exception) returns
  (False, str(exc)) -- the caller must treat that as "may have filled"
  and must NOT reorder (the 4bot pattern).
- get_accounts(): GET https://api.bithumb.com/v1/accounts, 200 returns
  the JSON list (currency/balance/locked/avg_buy_price); on failure
  returns [] and records RL.err.
- get_ticker(coin): GET https://api.bithumb.com/v1/ticker?markets=KRW-<coin>.

v1.1.6 (2026-12-14): an order POST that ends in HTTP 5xx, an empty body or
a body that is not a JSON object is NOT a clean rejection: the exchange
may have taken the order. place_order / place_order_v2 then return
(False, '<reason>') -- a string, which the order machine treats as
UNKNOWN ("may have filled", resolved by lookup, never reordered). Only a
4xx answer with a JSON error object stays (False, dict) = FAILED.

Differences from b_core (meaning-preserving only):
- urllib.request instead of requests; no User-Agent header (b_core
  sends none on the private API either).
- JWT is built by hand instead of PyJWT (same header/payload/signing).
- The HTTP call goes through one small method (_http) so tests can
  stub it; no real network is ever used in tests.
- get_order(uuid) and get_order_chance(market) are NEW here: b_core
  has no order-status lookup. They use the same JWT header scheme and
  the documented GET /v1/order?uuid= / GET /v1/orders/chance shapes,
  so they are UNVERIFIED until the first live run (see VERIFY.md 10).

Secrets: the access key, secret key, JWT and Authorization header are
never written to any log, return value or exception message. Keys are
read (1) from explicit constructor arguments, (2) from the environment
BITHUMB_ACCESS_KEY / BITHUMB_SECRET_KEY, (3) from the env file named
by live.env_file (keys BITHUMB_ACCESS_KEY / BITHUMB_SECRET_KEY).
No key is ever asked for or stored by this module.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from urllib.parse import urlencode

try:
    import replay_log as RL
except ImportError:  # pragma: no cover - replay_log ships with a2_live
    RL = None

API_BASE = 'https://api.bithumb.com'
CLIENT_ORDER_ID_RE = re.compile(r'^[A-Za-z0-9_-]{1,36}$')

_SECRET_PATTERNS = [
    re.compile(r'(?i)bearer\s+[A-Za-z0-9._~+/=-]+'),
    re.compile(r'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}'),
]


def _safe_text(value):
    """Strip anything that looks like a token/JWT from an error string."""
    s = str(value)
    for pat in _SECRET_PATTERNS:
        s = pat.sub('<hidden>', s)
    return s[:300]


def _read_env_file(path):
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


def resolve_keys(access_key=None, secret_key=None, env_file=None):
    """Resolve API keys: (1) explicit args, (2) environment, (3) env file.

    Returns (access_key, secret_key) with '' for anything missing.
    """
    access = (access_key or '').strip()
    secret = (secret_key or '').strip()
    if not access:
        access = os.environ.get('BITHUMB_ACCESS_KEY', '').strip()
    if not secret:
        secret = os.environ.get('BITHUMB_SECRET_KEY', '').strip()
    if (not access or not secret) and env_file:
        env = _read_env_file(env_file)
        if not access:
            access = env.get('BITHUMB_ACCESS_KEY', '').strip()
        if not secret:
            secret = env.get('BITHUMB_SECRET_KEY', '').strip()
    return access, secret


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def sign_jwt(access_key, secret_key, query_params=None):
    """Build a Bithumb JWT exactly as b_core does (PyJWT HS256)."""
    payload = {'access_key': access_key, 'nonce': str(uuid.uuid4()),
               'timestamp': round(time.time() * 1000)}
    if query_params:
        m = hashlib.sha512()
        m.update(urlencode(query_params).encode())
        payload['query_hash'] = m.hexdigest()
        payload['query_hash_alg'] = 'SHA512'
    header = {'alg': 'HS256', 'typ': 'JWT'}
    header_b64 = _b64url(json.dumps(header, separators=(',', ':')).encode())
    payload_b64 = _b64url(json.dumps(payload, separators=(',', ':')).encode())
    signing_input = (header_b64 + '.' + payload_b64).encode('ascii')
    sig = hmac.new(secret_key.encode('utf-8'), signing_input,
                   hashlib.sha256).digest()
    return header_b64 + '.' + payload_b64 + '.' + _b64url(sig)


def _default_http(method, url, headers, body):
    """One HTTP call. Returns (status int, raw bytes).

    HTTPError is converted to its status + body so the caller can map
    non-200 statuses; other transport errors propagate.
    """
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read()
        except Exception:
            return exc.code, b''


def _is_error_object(parsed):
    """A confirmable exchange error: {"error": {"name"/"message": ...}}."""
    if not isinstance(parsed, dict):
        return False
    err = parsed.get('error')
    return (isinstance(err, dict)
            and bool(err.get('name') or err.get('message')))


def _order_reply(ok, status, parsed, id_keys=('uuid',)):
    """(ok, result) for an order POST.

    - 2xx with a JSON object holding an order id -> (True, parsed).
    - 4xx with a real error object {"error": {name|message}} ->
      (False, parsed): a clean rejection (FAILED).
    - Anything else -- 5xx, no status, empty or unparseable body, an
      empty or id-less 2xx object, an empty 4xx object -- cannot be
      confirmed either way: (False, str) so the order stays UNKNOWN
      ("may have filled", resolved by lookup, never reordered).
    """
    if ok:
        if isinstance(parsed, dict) and any(parsed.get(k) for k in id_keys):
            return True, parsed
        return False, ('bithumb_http_%s_no_order_id_maybe_filled' % status)
    if (isinstance(status, int) and 400 <= status < 500
            and _is_error_object(parsed)):
        return False, parsed
    return False, ('bithumb_http_%s_unclear_maybe_filled' % status)


class BithumbApi:
    """Bithumb private API, stdlib only. See the module docstring."""

    def __init__(self, access_key=None, secret_key=None, env_file=None,
                 http_handler=None):
        self.access_key, self.secret_key = resolve_keys(
            access_key, secret_key, env_file)
        self.env_file = env_file
        # http_handler(method, url, headers, body_bytes) -> (status, bytes).
        # Tests inject a stub here; production uses _default_http.
        self._http = http_handler or _default_http

    @property
    def has_keys(self):
        return bool(self.access_key and self.secret_key)

    def bithumb_headers(self, query_params=None):
        return {
            'Authorization': 'Bearer ' + sign_jwt(
                self.access_key, self.secret_key, query_params),
            'Content-Type': 'application/json',
        }

    def _call(self, method, path, query_params=None, body=None):
        """Signed call. Returns (status, parsed JSON or None)."""
        url = API_BASE + path
        headers = self.bithumb_headers(query_params)
        data = None
        if body is not None:
            data = json.dumps(body).encode('utf-8')
        status, raw = self._http(method, url, headers, data)
        try:
            parsed = json.loads(raw.decode('utf-8')) if raw else None
        except (ValueError, UnicodeDecodeError):
            parsed = None
        return status, parsed

    def place_order(self, coin, side, price_or_vol, ord_type):
        """Same contract as b_core.place_order: (ok, result).

        ok is True only on HTTP 200/201. A transport failure returns
        (False, str(exc)): the order MAY have filled, so the caller
        must not reorder (see order_machine.py UNKNOWN handling).
        """
        t0 = time.time()
        try:
            body = {'market': 'KRW-' + coin, 'side': side,
                    'ord_type': ord_type}
            if ord_type == 'price':
                body['price'] = str(int(price_or_vol))
            else:
                body['volume'] = str(price_or_vol)
            status, parsed = self._call('POST', '/v1/orders',
                                        query_params=body, body=body)
            ok = status in (200, 201)
            if RL is not None:
                try:
                    chain = 'ord-' + (RL.ref(
                        '%s|%s|%s' % (coin, side, t0)) or 'x')
                    bid = parsed.get('uuid') if isinstance(parsed, dict) else None
                    aref = RL.audit('order_submit', chain=chain, coin=coin,
                                    side=side, ord_type=ord_type,
                                    size=price_or_vol, http=status,
                                    broker_order_id=bid,
                                    response=parsed if isinstance(parsed, dict)
                                    else str(parsed)[:300])
                    reason = None if ok else (
                        'no_response_maybe_filled' if status is None
                        else 'bithumb_http_%s' % status)
                    RL.ev('external_call', 'order_submit',
                          'ok' if ok else 'failed', reason,
                          actor='scheduler', level='INFO' if ok else 'ERROR',
                          chain=chain, side=side, coin_ref=RL.ref(coin),
                          broker_ref=RL.ref(bid), broker_id_found=bool(bid),
                          fill_check='not_available',
                          ms=int((time.time() - t0) * 1000), audit_ref=aref)
                except Exception:
                    pass
            return _order_reply(ok, status, parsed)
        except Exception as exc:  # no response: may have filled
            if RL is not None:
                try:
                    RL.err('bithumb_order', exc,
                           reason='no_response_maybe_filled')
                except Exception:
                    pass
            return False, _safe_text(exc)

    def place_order_v2(self, coin, side, price_or_vol, ord_type, client_order_id):
        """ETH only (design 0.2): POST /v2/orders with client_order_id.

        Body fields per the official single-order reference: market,
        side (bid/ask), order_type (limit/price/market/best), price or
        volume (strings), client_order_id (1-36 chars, [A-Za-z0-9_-]).
        Same contract as place_order: (ok, result); ok only on HTTP
        200/201. A transport failure returns (False, str) -- the order
        MAY have filled. An invalid client_order_id is refused locally
        as an error dict, so nothing is sent (FAILED, not UNKNOWN).
        """
        if not CLIENT_ORDER_ID_RE.match(client_order_id or ''):
            return False, {'error': {'name': 'invalid_client_order_id',
                                     'message': 'local validation'}}
        t0 = time.time()
        try:
            body = {'market': 'KRW-' + coin, 'side': side,
                    'order_type': ord_type,
                    'client_order_id': client_order_id}
            if ord_type == 'price':
                body['price'] = str(int(price_or_vol))
            else:
                body['volume'] = str(price_or_vol)
            status, parsed = self._call('POST', '/v2/orders',
                                        query_params=body, body=body)
            ok = status in (200, 201)
            if RL is not None:
                try:
                    bid = parsed.get('order_id') if isinstance(parsed, dict) else None
                    RL.ev('external_call', 'order_submit',
                          'ok' if ok else 'failed',
                          None if ok else 'bithumb_http_%s' % status,
                          actor='scheduler', level='INFO' if ok else 'ERROR',
                          chain='ord2-' + client_order_id[:8], side=side,
                          coin_ref=RL.ref(coin), broker_ref=RL.ref(bid),
                          broker_id_found=bool(bid), api='v2',
                          ms=int((time.time() - t0) * 1000))
                except Exception:
                    pass
            return _order_reply(ok, status, parsed, id_keys=('order_id', 'uuid'))
        except Exception as exc:  # no response: may have filled
            if RL is not None:
                try:
                    RL.err('bithumb_order_v2', exc,
                           reason='no_response_maybe_filled')
                except Exception:
                    pass
            return False, _safe_text(exc)

    def get_order_by_client_id(self, client_order_id):
        """GET /v1/order?client_order_id=<id> (design 7.1 step a).

        The official reference accepts uuid or client_order_id. Returns
        (ok, parsed). A missing order is a 404 with error name
        order_not_found (official error page). UNVERIFIED: whether a
        v2-created order is found through this v1 lookup (design 12.3).
        """
        try:
            params = {'client_order_id': client_order_id}
            query = '?' + urlencode(params)
            status, parsed = self._call('GET', '/v1/order' + query,
                                        query_params=params)
            return status in (200, 201), parsed
        except Exception as exc:
            return False, _safe_text(exc)

    def get_accounts(self):
        """Same contract as b_core.get_accounts: list, [] on failure."""
        try:
            status, parsed = self._call('GET', '/v1/accounts')
            if status == 200 and isinstance(parsed, list):
                if RL is not None:
                    try:
                        RL.count('bithumb_accounts_ok')
                    except Exception:
                        pass
                return parsed
            if RL is not None:
                try:
                    RL.err('bithumb_accounts',
                           RuntimeError('HTTP %s' % status),
                           reason='bithumb_http_%s' % status)
                except Exception:
                    pass
        except Exception as exc:
            if RL is not None:
                try:
                    RL.err('bithumb_accounts', exc)
                except Exception:
                    pass
        return []

    def get_ticker(self, coin):
        """Same contract as b_core.get_ticker: dict or None."""
        try:
            status, parsed = self._call(
                'GET', '/v1/ticker?markets=KRW-' + coin)
            if status == 200 and isinstance(parsed, list) and parsed:
                if RL is not None:
                    try:
                        RL.count('bithumb_ticker_ok')
                    except Exception:
                        pass
                return parsed[0]
            if RL is not None:
                try:
                    RL.err('bithumb_ticker',
                           RuntimeError('HTTP %s' % status),
                           reason='bithumb_http_%s' % status,
                           coin_ref=RL.ref(coin))
                except Exception:
                    pass
        except Exception as exc:
            if RL is not None:
                try:
                    RL.err('bithumb_ticker', exc, coin_ref=RL.ref(coin))
                except Exception:
                    pass
        return None

    def get_order(self, order_uuid):
        """Order status lookup (NOT in b_core; documented API shape).

        GET /v1/order?uuid=<uuid> with the same JWT header, query_hash
        over {"uuid": <uuid>}. Returns (ok, result); result has state
        wait/watch/done/cancel, executed_volume, remaining_volume and
        trades[]. UNVERIFIED against the live exchange until the first
        live run (see VERIFY.md 10).
        """
        try:
            params = {'uuid': order_uuid}
            query = '?' + urlencode(params)
            status, parsed = self._call('GET', '/v1/order' + query,
                                        query_params=params)
            return status in (200, 201), parsed
        except Exception as exc:
            return False, _safe_text(exc)

    def get_orders(self, market='KRW-BTC', states=('wait', 'watch', 'done', 'cancel'),
                   limit=50):
        """List recent open/closed orders for a market via GET /v1/orders."""
        try:
            params = {'market': market, 'limit': str(int(limit))}
            if states:
                params['states[]'] = list(states)
            query = '?' + urlencode(params, doseq=True)
            status, parsed = self._call('GET', '/v1/orders' + query,
                                        query_params=params)
            return status in (200, 201), parsed
        except Exception as exc:
            return False, _safe_text(exc)

    def get_order_chance(self, market='KRW-BTC'):
        """Fee/min-order gate (NOT in b_core; documented API shape).

        GET /v1/orders/chance?market=KRW-BTC. Returns (ok, result);
        result has bid_fee/ask_fee and market.bid.min_total. UNVERIFIED
        against the live exchange until the first live run.
        """
        try:
            params = {'market': market}
            query = '?' + urlencode(params)
            status, parsed = self._call('GET', '/v1/orders/chance' + query,
                                        query_params=params)
            return status in (200, 201), parsed
        except Exception as exc:
            return False, _safe_text(exc)


# -- module-level wrappers with the b_core signatures ------------------
# The bot constructs BithumbApi explicitly; these exist so call sites
# that used b_core's module functions keep the same call shape. The
# default client resolves keys from the environment / env file lazily.

_default_client = None


def _default():
    global _default_client
    if _default_client is None:
        _default_client = BithumbApi()
    return _default_client


def bithumb_headers(query_params=None):
    return _default().bithumb_headers(query_params)


def place_order(coin, side, price_or_vol, ord_type):
    return _default().place_order(coin, side, price_or_vol, ord_type)


def get_accounts():
    return _default().get_accounts()


def get_ticker(coin):
    return _default().get_ticker(coin)
