# ==========================================================
# FILE: meritz_laoer/meritz_api.py   (MERITZ_LAOER v2.27.0 · 판 78 적용환율 원문)
# v2.27.0 (2026-12-07): 판 78 — fx_applied_raw()·fx_applied_sell_raw() 추가 (tltr_aply_byrt·tltr_aply_slrt 원문 문자열 + exrt_stnd_time 반환). 기존 fx_applied()·fx_applied_sell() float 반환은 유지.
# v2.26.0 (2026-12-02): 판 74 — 7번 스나이퍼 시세 조회 EGW00121 틱 사망 고침 (2026-12-01 21:44:10 UTC 사건). 근본 원인: 만료 직전 갈아 끼운 새 토큰이 메리츠 쪽에서 60초를 넘어 유효해지지 않았는데(관측 ≥122초),
#   GET 재시도는 같은 토큰으로 20초·40초(합 60초)만 기다리고 재발급은 120초 간격에 막혀 있어서 그 사이에 틱이 죽음 (판 66이 남긴 구멍). 고침: ① 20초·40초 재시도가 모두 실패하면 새 토큰 나이가 120초(TOKEN_FRESH_MIN_INTERVAL)가 될 때까지만 더 기다렸다가 딱 1번 재발급하고 같은 20초·40초로 다시 재시도 (GET만)
#   ② 첫 EGW 시각·토큰 지문·발급 시각·나이·재시도 회차·재발급을 로그에 남김 (토큰 값은 안 남김 — sha256 앞 12자 지문만). POST는 그대로 재전송 없음 (판 68). 재발급 최소 간격 120초·매매 로직·수량·가격·60초 규칙은 안 건드림
# v2.25.0 (2026-12-01): 판 69 — POST가 EGW00121/123으로 거절되면 오래된 캐시 토큰을 무효화하고 갱신함 (클로드 1번 검증 지적). 발급 120초 안에는 재발급 안 함 (유효화 지연은 GET 대기 재시도가 처리). POST 재전송 없음, 원래 오류 그대로. EGW00200은 토큰 갱신 안 함.
# v2.24.0 (2026-12-01): 판 68 — POST 자동 재전송 중단 (세라핀 검토 반영). EGW00121/123·EGW00200 재시도는 조회(GET)만 함. 주문·정정·취소·환전 POST는 EGW를 받으면 즉시 올리고 호출부가 대조 뒤에만 재전송함. EGW가 업무 처리 전 거절이라는 공식 보장이 없어 중복 주문 위험이 있기 때문. 멱등 키 없음.
# v2.23.0 (2026-12-01): 판 66 — 토큰 만료 때 재발급 폭주 고침 (11-30 09:39·21:40 EGW00123 사례). 토큰이 만료되면 _call 이 틱마다 token(fresh=True) 로 새 토큰을 발급했는데, 발급 직후 토큰이 메리츠 쪽에 아직 유효하지 않은 상태에서 다음 틱이 또 새 토큰을 발급해 유효화가 계속 뒤로 밀림 — 3초 틱마다 EGW00123 반복되다 틱이 멈춘 뒤에야 살아남. 그래서 (1) fresh 발급은 최소 간격 안에는 캐시 토큰을 그대로 쓰고, (2) EGW00121/123 에는 같은 토큰으로 20초·40초 대기하며 최대 3번 재시도함. 주문·조회 경로 모두 같은 _call 을 씀
# v2.22.0 (2026-11-28): 판 63 — 7번 역환전(달러→원화 자동환전) 추가 (아침 환전 전, 내일 필요액 남기고 초과분만, 하루 상한 공유)
# v2.15.0 (2026-11-25, 판 41 할 일 1): modify_order 추가 — POST /trading/v1/overseas/orders/modify. 요청 본문 필드명 미확인(cancel·order 에서 확인된 필드 재사용으로 가정), 라이브 호출 안 해 봄
# v2.12.0 (2026-11-24, 판 39 할 일 6): minute_candles(symbol, mrkt_cls_code, delayed) 추가 — GET /market/v1/overseas/candles/minutes (hour_cls_code=60). 응답 필드명 미확인 → 후보 키로 읽고 못 찾으면 MeritzError (값을 지어내지 않음)
# v2.2.6 (2026-11-20, 판 16 본격): fills_rows(date_from, date_to, time_key="") — 체결 행의 체결 시각을 time_key 로 읽어 row["t"] 에 담음 (체결 반영 순서용). 체결 시각 필드 이름은 이 ZIP 의 근거 파일(공식 openapi.json 없음)에서 확인 못 해 '미확인' —
#   time_key 가 비어 있으면(기본) t 는 None → main 이 매도를 먼저 반영. 설정 fill_time_field 에 필드 이름을 넣으면 그 값을 씀. 나머지 함수·반환 모양은 그대로
# v2.0.9 (2026-11-19, 판 11): usd_cash()가 estm_frcr_amt를 읽게 고침 (Q27 원인 고침). frcr_amt는 주식 가치를 포함해 메리츠 앱 외화예수금과 달라서 바꿈 — 서버 진단 2026-11-19 + 공식 openapi.json 대조 확인. estm_frcr_amt가 없거나 빈 값이면 MeritzError (되돌림 없음 — 틀린 값으로 거래하지 않게).
# v2.0.6 (2026-11-19, 판 8): 버전 표기만 올림 — staging 에 빠진 v2.0.4 파일(notifier·tg_menu·accum_strategy)을 v2.0.5 main·meritz_api 와 한 묶음으로 맞춤 (ImportError 해소). 코드 로직 변경 없음
# v2.0.5 (2026-11-19): fills_rows 가 체결 행 심볼을 ovrs_stck_symb_iscd 가 없으면 iscd 로도 읽음 (실제 체결 내역 응답에는 iscd 만 있음 — Muse 서버 확인). holding()·open_orders_today() 는 그대로
# v2.0.4 (2026-11-19): MeritzError.definite(서버가 오류 코드로 분명히 거절 = True) 구분 · order() 가 네트워크 오류·시간 초과를 '응답 못 받음'(definite=False)으로 바꿔 던짐 ·
#   fills_rows(체결 행 목록, 심볼 있으면 포함) 추가 — fills() 결과는 그대로. 주문 응답을 못 받았을 때 main 이 자동으로 확인하는 데 씀
# 메리츠증권 Open API — 무한매수 봇용 최소 연결 (해외주식 현재가·일봉·잔고·외화예수금·장운영·즉시주문·체결내역)
# v2.0.0 (2026-11-18): 자동환전용 krw_cash(읽기)·fx_exchange(환전 신청 POST, main.auto_fx 에서만 호출) 추가 — 형식은 meritz_dca_bot 과 같음.
#   fx_applied_rate 추가 (읽기 전용: GET /forex/v1/rates/applied, 매수=mnec_clcd '1' 의 tltr_aply_byrt).
#   적립봇의 회차 금액(원→달러) 환산용. 형식은 meritz_dca_bot/meritz_api.py 와 같음. 환전 신청(POST)은 넣지 않음
# v1.0.0 (2026-11-08): 첫 버전. 토큰·호출 부분은 bot_office/meritz_client.py(V1.5) 방식을 따르되 파일을 공유하지 않음
#   - 키 파일 경로는 기본값 없음(설정 key_file 필수) → P·VR6 키(/etc/bot-office/...)를 실수로 읽지 않음
#   - 토큰 캐시도 이 봇 전용 (state_dir/data/meritz_token.json)
#   - 주문: POST /trading/v1/overseas/orders/buy|sell (공식 openapi.json 2026-10-28)
#     LOC = oder_cls_code "32" + 조건 "7" · MOC = "34" + "7"(가격 0) · 지정가 = "01" + "0"
#   - 앱키에 계좌가 묶임(공식 README) → 계좌번호는 요청에 넣지 않음. 계좌 확인은 키 지문으로 함
# ==========================================================
import hashlib
import json
import logging
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

BASE = os.environ.get("MERITZ_BASE_URL", "https://openapi.imeritz.com:9443")
OK_CODES = {"0000", "0001", "5620", "5762", "5766", "5820", "5822"}
ORDER_TYPES = {"LOC": ("32", "7"), "MOC": ("34", "7"), "LIMIT": ("01", "0")}
# 토큰 재발급 폭주 방지 (2026-11-30 EGW00123 사례 — 판 66):
#   발급 직후 토큰이 메리츠 쪽에 바로 유효하지 않을 수 있어, 만료 때마다 새 토큰을
#   발급하면 유효화가 계속 뒤로 밀린다. fresh 발급 최소 간격 + 같은 토큰 재시도 대기로 끊음.
TOKEN_FRESH_MIN_INTERVAL = 120   # fresh 토큰 발급 최소 간격 (초)
TOKEN_RETRY_DELAYS = (20, 40)    # EGW00121/123 재시도 전 대기 (초) — 합 60초. 판 74: 재발급 뒤에도 같은 값으로 한 번 더 재시도함 (재발급 1회뿐 — 한 번 호출이 최대 약 3분 멈출 수 있음)


def _utc(ts):
    """판 74 로그용: epoch → 'MM-DD HH:MM:SS' UTC (모르면 '?')"""
    try:
        return time.strftime("%m-%d %H:%M:%S", time.gmtime(float(ts)))
    except (TypeError, ValueError, OverflowError, OSError):
        return "?"


def _tok_fp(tok):
    """판 74 로그용: 토큰 sha256 앞 12자 지문 (토큰 원문은 로그·제출물에 안 씀)"""
    return hashlib.sha256(str(tok).encode()).hexdigest()[:12] if tok else "-"


class MeritzError(RuntimeError):
    definite = False          # True: 서버가 오류 코드로 분명히 거절함(주문이 안 들어감). False: 응답을 못 받았거나 불확실(주문이 들어갔을 수도 있음)


class WarnNeeded(MeritzError):
    """증권사 착오 방지 경고 → 사람이 확인해야 함 (자동으로 'Y' 재전송하지 않음)"""
    definite = True           # 경고 응답을 받았으니 주문은 안 들어간 것


def key_fingerprint(path):
    """키 파일의 app_key 지문 (sha256 앞 12자리). 원문은 출력하지 않음"""
    k = json.loads(Path(path).read_text(encoding="utf-8"))
    return hashlib.sha256(str(k["app_key"]).strip().encode()).hexdigest()[:12]


def _mac():
    n = uuid.getnode()
    return "".join(f"{(n >> s) & 0xFF:02X}" for s in range(40, -1, -8))


def _num(v):
    try:
        x = float(str(v if v not in (None, "") else 0).replace(",", ""))
        return x if math.isfinite(x) else 0.0
    except (TypeError, ValueError):
        return 0.0


class MeritzApi:
    def __init__(self, key_file, token_cache):
        if not key_file:
            raise MeritzError("key_file 설정 없음")
        k = json.loads(Path(key_file).read_text(encoding="utf-8"))
        self.key, self.secret = k["app_key"].strip(), k["app_secret"].strip()
        self.token_cache = Path(token_cache)

    # ---------------- 토큰
    def token(self, fresh=False):
        if not fresh:
            try:
                c = json.loads(self.token_cache.read_text())
                if c.get("key") == hashlib.sha256(self.key.encode()).hexdigest()[:12] and c.get("exp", 0) > time.time() + 120:
                    return c["token"]
            except (OSError, ValueError, KeyError):
                pass
        if fresh:
            # 방금 발급한 토큰이 메리츠 쪽에 아직 유효하지 않을 수 있음 — 최소 간격 안에는
            # 재발급하지 않고 캐시 토큰을 그대로 씀 (같은 키를 쓰는 MeritzApi 인스턴스가
            # 여럿이어도 캐시 파일로 공유됨. 2026-11-30 EGW00123 폭주 원인).
            # issued_at 이 없는 옛 캐시는 파일 mtime 으로 대신 봄.
            try:
                c = json.loads(self.token_cache.read_text())
                issued_at = c.get("issued_at")
                if issued_at is None:
                    issued_at = self.token_cache.stat().st_mtime
                if (c.get("key") == hashlib.sha256(self.key.encode()).hexdigest()[:12]
                        and c.get("token")
                        and time.time() - float(issued_at) < TOKEN_FRESH_MIN_INTERVAL):
                    return c["token"]
            except (OSError, ValueError, KeyError):
                pass
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": self.key,
                                       "client_secret": self.secret, "scope": "login"}).encode()
        req = urllib.request.Request(BASE + "/oauth2/token", data=body, method="POST",
                                     headers={"content-type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            raise MeritzError(f"토큰 발급 실패 HTTP {e.code}")
        tok, ttl = d["access_token"], int(d.get("expires_in", 43200))
        now = time.time()
        self.token_cache.parent.mkdir(parents=True, exist_ok=True)
        self.token_cache.write_text(json.dumps({"token": tok, "exp": now + ttl - 60, "issued_at": now,
                                                "key": hashlib.sha256(self.key.encode()).hexdigest()[:12]}))
        os.chmod(self.token_cache, 0o600)
        return tok

    def _refresh_token_after_post_egw(self):
        """POST가 EGW00121/123으로 거절됐을 때 오래된 캐시 토큰을 무효화하고 갱신함 (판 69).
        발급 120초 안에는 재발급하지 않음 — 갓 발급한 토큰은 메리츠 쪽 유효화 지연일 수 있어
        GET 경로의 20초·40초 대기 재시도가 처리함. POST는 다시 보내지 않음.
        갱신 실패는 원래 EGW 오류를 유지하기 위해 조용히 넘김. (클로드 1번 검증 지적)"""
        try:
            c = json.loads(self.token_cache.read_text())
            issued_at = c.get("issued_at")
            if issued_at is None:
                issued_at = self.token_cache.stat().st_mtime
            if (c.get("key") != hashlib.sha256(self.key.encode()).hexdigest()[:12]
                    or time.time() - float(issued_at) < TOKEN_FRESH_MIN_INTERVAL):
                return
            self.token_cache.unlink(missing_ok=True)
        except (OSError, ValueError, KeyError):
            return
        try:
            self.token(fresh=True)
        except MeritzError:
            pass

    def _token_meta(self):
        """판 74: 캐시 토큰의 (발급 시각, 지문) — 로그·재발급 대기 계산용. 못 읽거나 키가 다르면 (None, '-'). 예외를 던지지 않음"""
        try:
            c = json.loads(self.token_cache.read_text())
            if c.get("key") != hashlib.sha256(self.key.encode()).hexdigest()[:12]:
                return None, "-"
            ia = c.get("issued_at")
            if ia is None:
                ia = self.token_cache.stat().st_mtime
            return float(ia), _tok_fp(c.get("token"))
        except (OSError, ValueError, KeyError, TypeError):
            return None, "-"

    def _retry_get_after_egw(self, method, path, query, body, code, used_tok):
        """판 74: GET 이 EGW00121/123 을 받았을 때의 재시도 (조회만 — POST 는 호출하지 않음, 판 68).
        1단계(판 66 그대로): 캐시 토큰(120초 넘게 묵었으면 여기서 재발급)으로 20초·40초 대기 재시도.
        2단계(판 74 추가): 1단계가 모두 실패하면 캐시 토큰 나이가 TOKEN_FRESH_MIN_INTERVAL 이 될 때까지만 더 기다렸다가 딱 1번 재발급하고 같은 20초·40초로 다시 재시도.
          (2026-12-01 21:43:10 UTC 사건: 새 토큰 X 가 ≥122초 유효해지지 않았고, 123초 뒤 재발급한 Y 는 바로 쓸 수 있었음 — 로그 근거, 재발급 간격 120초는 그대로)
        재발급은 token(fresh=True) 가 하며 최소 간격(120초)을 어기지 않음. 재발급을 못 하면(발급 실패·간격 안) 2단계는 건너뛰고 원래 EGW 오류를 올림. 로그에 토큰 값은 안 씀(지문만)"""
        t0 = time.time()
        ia, fp0 = self._token_meta()
        age0 = f"{int(t0 - ia)}초" if ia is not None else "미확인"
        logging.warning(f"메리츠 토큰 오류 {code} 시작 {method} {path} — 첫 EGW {_utc(t0)} UTC · 쓴 토큰 지문 {_tok_fp(used_tok)} · "
                        f"캐시 토큰 지문 {fp0} 발급 {_utc(ia)} UTC (나이 {age0})")
        self.token(fresh=True)                                 # 캐시 토큰이 120초 안이면 그대로, 넘었으면 재발급 (token() 이 간격을 지킴)
        _, fp_now = self._token_meta()
        if fp_now != fp0:
            logging.warning(f"메리츠 토큰 재발급 (1단계 시작) {fp0} → {fp_now}")
        last, n, tried = None, 0, fp_now
        for stage in (1, 2):
            if stage == 2:
                ia, fp = self._token_meta()
                if ia is not None:
                    wait = TOKEN_FRESH_MIN_INTERVAL - (time.time() - ia)
                    if wait > 0:
                        logging.warning(f"메리츠 토큰 {fp} 나이가 재발급 간격({TOKEN_FRESH_MIN_INTERVAL}초)에 닿을 때까지 {int(wait) + 1}초 더 기다림")
                        time.sleep(wait + 1)
                try:
                    self.token(fresh=True)
                except Exception as e:                          # 재발급 실패(HTTP·연결) — 원래 EGW 오류를 그대로 올림 (조회 재시도뿐이라 안전)
                    logging.warning(f"메리츠 토큰 재발급 실패 ({type(e).__name__}) — 재시도 그만둠")
                    break
                _, fp_new = self._token_meta()
                if fp_new == tried:
                    logging.warning("메리츠 토큰 재발급 안 됨(간격 안 또는 캐시 못 읽음) — 재시도 그만둠")
                    break
                logging.warning(f"메리츠 토큰 재발급 (2단계) {tried} → {fp_new}")
                tried = fp_new
            for delay in TOKEN_RETRY_DELAYS:
                n += 1
                time.sleep(delay)
                try:
                    r = self._call(method, path, query, body, _retry=False)
                    logging.warning(f"메리츠 토큰 오류 복구 — 재시도 {n}회째 성공 · 토큰 지문 {self._token_meta()[1]} · 첫 EGW 뒤 {int(time.time() - t0)}초")
                    return r
                except MeritzError as e:
                    if "EGW00121" not in str(e) and "EGW00123" not in str(e):
                        raise
                    last = e
                    _, tried = self._token_meta()
                    logging.warning(f"메리츠 토큰 재시도 {n}회째({stage}단계, 대기 {delay}초) 실패 {str(e)[:12]} · 토큰 지문 {tried}")
        logging.warning(f"메리츠 토큰 오류 포기 — 재시도 {n}회 모두 실패 · 첫 EGW 뒤 {int(time.time() - t0)}초 · 토큰 지문 {self._token_meta()[1]}")
        raise last

    def _call(self, method, path, query=None, body=None, _retry=True):
        url = BASE + path + ("?" + urllib.parse.urlencode(query) if query else "")
        tok = self.token()
        h = {"authorization": "Bearer " + tok, "mac_address": _mac(),
             "content-type": "application/json; charset=utf-8"}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:   # 메리츠는 오류를 HTTP 500 + 본문으로 보냄
            try:
                d = json.loads(e.read())
            except ValueError:
                raise MeritzError(f"HTTP {e.code} {path}")
        code = str(d.get("rsp_cd", ""))
        if code in ("EGW00121", "EGW00123") and _retry and method == "GET":   # 토큰 만료 — 조회만 재시도. POST는 자동 재전송 안 함 (판 68, 세라핀 검토: EGW가 업무 처리 전 거절이라는 공식 보장 없음)
            return self._retry_get_after_egw(method, path, query, body, code, tok)   # 판 74: 재시도 본체 (1단계 판 66 그대로 + 2단계 재발급 1회)
        if code == "EGW00200" and _retry and method == "GET":   # 초당 한도 (주문은 다시 보내지 않음)
            time.sleep(1.2)
            return self._call(method, path, query, body, _retry=False)
        if code in ("EGW00121", "EGW00123") and method == "POST":   # 판 69: POST 거절 때 오래된 캐시 토큰만 갱신함 (재전송 없음 — 원래 오류를 그대로 올림)
            self._refresh_token_after_post_egw()
        if code not in OK_CODES:
            msg = " — ".join(x for x in (d.get("rsp_msg"), d.get("rsp_sub_msg")) if x)
            e = MeritzError(f"{code} {msg}".strip())
            e.definite = True
            raise e
        return d

    # ---------------- 조회 (읽기 전용)
    def price(self, symbol, mrkt_cls_code):
        d = self._call("GET", "/market/v1/overseas/prices",
                       {"mrkt_div_code": "OV", "mrkt_cls_code": mrkt_cls_code, "iscd": symbol, "dely_rltm_cls_code": "0"})
        data = d.get("data") or {}
        if not data.get("prpr"):
            raise MeritzError(f"{symbol} 시세 없음 (거래소 {mrkt_cls_code} 확인 필요)")
        return {"price": _num(data["prpr"]), "prev_close": _num(data.get("prdy_clpr"))}

    def daily_closes(self, symbol, mrkt_cls_code):
        """최신 일봉 [(YYYYMMDD, 종가)] 최신순 (최대 40건)"""
        d = self._call("GET", "/market/v1/overseas/candles/days",
                       {"mrkt_div_code": "OV", "mrkt_cls_code": mrkt_cls_code, "iscd": symbol,
                        "dely_rltm_cls_code": "0", "mod_stpr_cls_code": "0"})
        rows = d.get("data") or []
        out = [(str(r.get("date")), _num(r.get("prpr"))) for r in rows if isinstance(r, dict) and _num(r.get("prpr")) > 0]
        return sorted(out, key=lambda x: x[0], reverse=True)

    # v2.12.0 (판 39 수정 1차): 1분봉 실제 응답 필드 (SOXL 직접 호출 40건 확인, 노션 판 39 수정 1차 페이지의 응답 행):
    #   korea_hour = 시각 한국시간 HHMMSS · korea_date = 날짜 한국시간 YYYYMMDD · oprc 시가 · hprc 고가 · lprc 저가 · prpr 종가 · cntg_vol 구간 거래량 · acml_vol 누적 거래량
    # 앞쪽이 실제 필드. 뒤쪽 후보 이름은 다른 응답 형식에 대비해 남김 (korea_hour 가 없을 때만 씀 — 이때 시각은 시간대를 모르는 값이라 tz=None)
    _MIN_KEYS = {
        "time": ("korea_hour", "time", "hour", "cntg_hour", "stck_cntg_hour", "bsop_hour", "xymd_hms"),
        "date": ("korea_date",),
        "open": ("oprc", "opnprc", "open", "stck_oprc", "opn_prc"),
        "high": ("hprc", "hgpr", "high", "stck_hgpr", "hg_prc"),
        "low": ("lprc", "lwpr", "low", "stck_lwpr", "lw_prc"),
        "close": ("prpr", "clpr", "close", "stck_prpr", "cls_prc"),
    }

    def minute_candles(self, symbol, mrkt_cls_code, delayed=False):
        """최신 1분봉 [{'t','tz','o','h','l','c'}] 오래된 것 → 최신 순. 체결 없는 분은 봉이 빠짐(간격 2분 이상 가능, 채우지 않음).
        t = korea_date + korea_hour (한국시간 YYYYMMDDHHMMSS, tz='KST') — 미국 동부 변환은 sniper_adapter.candle_min_key 가 함. 못 읽으면 MeritzError
        mrkt_cls_code: OQ/NY/AX"""
        d = self._call("GET", "/market/v1/overseas/candles/minutes",
                       {"hour_cls_code": "60", "mrkt_div_code": "OV", "mrkt_cls_code": mrkt_cls_code, "iscd": symbol,
                        "dely_rltm_cls_code": "1" if delayed else "0"})
        rows = d.get("data") or []
        if not isinstance(rows, list):
            raise MeritzError("1분봉 형식 확인 필요")
        out = []
        for r in rows:
            if not isinstance(r, dict):
                continue
            v = {}
            for k, names in self._MIN_KEYS.items():
                hit = next((r[n] for n in names if r.get(n) not in (None, "")), None)
                v[k] = hit
            if v["time"] is None or any(_num(v[k]) <= 0 for k in ("open", "high", "low", "close")):
                continue
            t, tz = str(v["time"]).strip(), None
            if r.get("korea_hour") not in (None, ""):          # 실제 응답: 한국시간. 앞자리 0 이 빠진 숫자("5100" = 00:51:00)도 6자리로 맞춤
                hh = str(r["korea_hour"]).strip()
                t = (hh.zfill(6) if hh.isdigit() else hh)
                if v["date"] not in (None, ""):
                    t = str(v["date"]).strip() + t
                tz = "KST"
            out.append({"t": t, "tz": tz, "o": _num(v["open"]), "h": _num(v["high"]),
                        "l": _num(v["low"]), "c": _num(v["close"])})
        if rows and not out:
            raise MeritzError("1분봉 필드명 확인 필요 (응답에 korea_hour·oprc·hprc·lprc·prpr 없음)")
        return sorted(out, key=lambda x: x["t"])      # 같은 날 안에서는 한국시간 문자열 순 = 시간 순 (날짜가 앞에 붙어 자정 넘김도 맞음)

    def holding(self, symbol):
        """(보유수량, 매도가능수량, 거래소벤더번호). 없으면 (0, 0, None). 평단은 일부러 돌려주지 않음(입고 평단 안 씀)"""
        q = {}
        for _ in range(10):
            d = self._call("GET", "/accounts/v1/me/overseas/holdings", q or None)
            for r in d.get("data") or []:
                sym = str(r.get("ovrs_stck_symb_iscd") or "").strip().upper()
                if sym == symbol.upper():
                    return int(_num(r.get("rmnd_dqty"))), int(_num(r.get("seln_able_dqty"))), (r.get("ovrs_exch_vndr_idno") or None)
            if d.get("tr_cont") != "1" or not d.get("tr_cont_key"):
                break
            q = {"tr_cont": "1", "tr_cont_key": d["tr_cont_key"]}
        return 0, 0, None

    def usd_cash(self):
        """USD 예수금(estm_frcr_amt)만. 앱 외화예수금과 같은 추정 외화 예수금을 읽는다.
        frcr_amt는 주식 가치를 포함해 앱 값과 다르다 — 서버 진단 2026-11-19 확인 (v2.0.9). 평가액으로 대신하지 않음"""
        d = self._call("GET", "/accounts/v1/me/overseas/currencies")
        if d.get("tr_cont") == "1":
            raise MeritzError("외화잔고 응답이 완전하지 않음")
        rows = d.get("data")
        if not isinstance(rows, list):
            raise MeritzError("외화잔고 형식 확인 필요")
        usd = [r for r in rows if isinstance(r, dict) and str(r.get("crcd", "")).strip().upper() == "USD"]
        if len(usd) != 1 or usd[0].get("estm_frcr_amt") in (None, ""):
            raise MeritzError("USD 예수금 행 없음 또는 중복")
        cash = _num(usd[0]["estm_frcr_amt"])
        try:
            self._daily_cash = (time.time(), cash)
        except Exception:
            pass
        return cash

    def _fx_applied_raw(self, mnec_clcd, rate_key, err_msg, need_tm=False):
        """적용환율 원문 문자열 조회 공통 → (원문 문자열, 기준시각 exrt_stnd_time). 읽기 전용. 못 읽으면 MeritzError"""
        d = self._call("GET", "/forex/v1/rates/applied", {"crcd": "USD", "mnec_clcd": mnec_clcd})
        data = d.get("data") or {}
        raw = data.get(rate_key)
        tm = data.get("exrt_stnd_time")
        rate_str = str(raw).strip() if raw is not None else ""
        tm_clean = str(tm).strip() if tm not in (None, "") else ""
        if not rate_str or _num(rate_str) <= 0 or (need_tm and not tm_clean):
            raise MeritzError(err_msg)
        return rate_str, (tm_clean if tm is not None else None)

    def fx_applied_raw(self):
        """메리츠 환전 적용환율 원문 (원화→달러 매수 기준) → (tltr_aply_byrt 원문 문자열, exrt_stnd_time). 읽기 전용. 못 읽으면 MeritzError"""
        return self._fx_applied_raw("1", "tltr_aply_byrt", "적용환율 없음 또는 0 이하", need_tm=False)

    def fx_applied(self):
        """메리츠 환전 적용환율 (원화→달러 매수 기준) → (원/달러, 기준시각 exrt_stnd_time). 읽기 전용. 못 읽으면 MeritzError"""
        rate_str, tm = self.fx_applied_raw()
        return _num(rate_str), tm

    def fx_applied_rate(self):
        return self.fx_applied()[0]

    def fx_applied_sell_raw(self):
        """역환전(달러→원화) 매도 기준 적용환율 원문 → (tltr_aply_slrt 원문 문자열, exrt_stnd_time). 읽기 전용. 못 읽으면 MeritzError."""
        return self._fx_applied_raw("2", "tltr_aply_slrt", "매도 적용환율 또는 기준시각 없음", need_tm=True)

    def fx_applied_sell(self):
        """역환전(달러→원화) 매도 기준 적용환율 → (원/달러, 기준시각 exrt_stnd_time). 읽기 전용. 못 읽으면 MeritzError.
        공식 openapi.json(2026-11-26판) GET /forex/v1/rates/applied: 외화 매도 = mnec_clcd '2', 환율 = tltr_aply_slrt"""
        rate_str, tm = self.fx_applied_sell_raw()
        return _num(rate_str), tm

    def krw_cash(self):
        """원화 예수금 (GET /accounts/v1/me/deposit 의 tfam) — 환전 가능 여부 확인용. 읽기 전용. meritz_dca_bot 과 같은 호출"""
        d = self._call("GET", "/accounts/v1/me/deposit")
        data = d.get("data")
        if not isinstance(data, dict) or data.get("tfam") in (None, ""):
            raise MeritzError("KRW 예수금 확인 필요")
        v = _num(data["tfam"])
        if v < 0:
            raise MeritzError("KRW 예수금 숫자 확인 필요")
        return v

    def fx_exchange(self, frcr_amt, iqry_exrt, exrt_stnd_time, crcd="USD", mnec_clcd="1"):
        """실시간 환전신청 (실제 돈 이동 — main.auto_fx(mnec_clcd '1' 원화→달러) · main.run_fx_reverse_morning(mnec_clcd '2' 달러→원화) 의 안전장치를 모두 통과했을 때만 호출).
        frcr_amt 는 두 방향 모두 외화(달러) 금액. wncr_amt=0 은 명세 예시(매수)와 같음 — 매도 예시는 명세에 없어 미확인.
        POST /forex/v1/exchanges. 호출 형식·성공 코드는 meritz_dca_bot/meritz_api.py 와 같음(스펙상 frcr_amt 는 string —
        서버 수용 여부는 실환전 전까지 미확인이며 실환전 테스트로 확인하지 않음)"""
        body = {"mnec_clcd": str(mnec_clcd), "crcd": crcd, "frcr_amt": str(frcr_amt),
                "wncr_amt": 0, "exrt_stnd_time": exrt_stnd_time, "iqry_exrt": str(iqry_exrt)}
        d = self._call("POST", "/forex/v1/exchanges", body=body)
        if str(d.get("rsp_cd")) != "0000":
            raise MeritzError("환전 성공 코드 불일치")
        return d.get("data") or {}

    def us_market_status(self):
        """미국 장운영 상태 코드 ("004" = 정규장 개시)"""
        d = self._call("GET", "/reference/v1/overseas/market-hours", {"ovrs_stck_mrkt_tr_cls_code": "01"})
        data = d.get("data")
        if isinstance(data, list):
            data = next((x for x in data if isinstance(x, dict) and str(x.get("ovrs_stck_mrkt_tr_cls_code")) == "01"), {})
        return str((data or {}).get("ovrs_mkop_cls_code", ""))

    def open_orders_today(self, symbol):
        """당일 미체결 주문 (이 계좌 전체 중 해당 심볼)"""
        d = self._call("GET", "/trading/v1/overseas/orders/today", {"cntg_cls_code": "2", "seln_byov_clcd": "0"})
        return [r for r in (d.get("data") or []) if isinstance(r, dict)
                and str(r.get("ovrs_stck_symb_iscd", "")).upper() == symbol.upper() and _num(r.get("ncnt_qty")) > 0]

    def fills_rows(self, date_from, date_to, time_key=""):
        """기간 체결 내역 [{"no", "side", "qty", "amt", "sym", "t"}] (주문번호별 합산). sym 은 ovrs_stck_symb_iscd 가 있으면 그것, 없으면 iscd (체결 내역 응답은 iscd 만 있음). 둘 다 없으면 빈 문자열.
        t = 그 주문의 가장 늦은 체결 시각 글자 (time_key 로 읽음, 같은 길이 글자끼리 비교 가능한 값이라고 가정 — 미확인). time_key 가 비었거나 응답에 없으면 None"""
        out, q = {}, {"oder_sta_date": date_from, "oder_fin_date": date_to, "cntg_cls_code": "1", "seln_byov_clcd": "0"}
        for _ in range(20):
            d = self._call("GET", "/trading/v1/overseas/orders/history", q)
            for r in d.get("data") or []:
                if not isinstance(r, dict):
                    continue
                no = str(r.get("oder_no", "")).strip()
                qty = int(_num(r.get("cntg_dqty")))
                amt = _num(r.get("cntg_camt")) or qty * _num(r.get("cntg_crnc_prc"))
                if no and qty > 0:
                    side = "SELL" if str(r.get("seln_byov_clcd")) == "1" else "BUY"
                    row = out.setdefault(no, {"no": no, "side": side, "qty": 0, "amt": 0.0,
                                              "sym": str(r.get("ovrs_stck_symb_iscd") or r.get("iscd") or "").strip().upper(), "t": None})
                    row["qty"] += qty
                    row["amt"] += amt
                    tv = str(r.get(time_key) or "").strip() if time_key else ""
                    if tv and (row.get("t") is None or tv > row["t"]):
                        row["t"] = tv
            if d.get("tr_cont") != "1" or not d.get("tr_cont_key"):
                break
            q = dict(q, tr_cont="1", tr_cont_key=d["tr_cont_key"])
        return list(out.values())

    def fills(self, date_from, date_to):
        """기간 체결 내역 {주문번호: (매수/매도, 체결수량, 체결금액)}"""
        return {r["no"]: (r["side"], r["qty"], r["amt"]) for r in self.fills_rows(date_from, date_to)}

    # ---------------- 주문 (실제 돈이 움직임 — main.py 의 안전장치를 모두 통과했을 때만 호출)
    def order(self, side, symbol, exch_id, otype, qty, price):
        if otype not in ORDER_TYPES:
            raise MeritzError(f"지원 안 하는 주문 유형 {otype}")
        cls, cond = ORDER_TYPES[otype]
        px = "0" if otype == "MOC" else f"{float(price):.4f}".rstrip("0").rstrip(".")
        body = {"ovrs_stck_symb_iscd": symbol, "ovrs_exch_vndr_idno": exch_id, "oder_cls_code": cls,
                "oder_cond_cls_code": cond, "odqt": int(qty), "ovrs_stck_oder_prc": px}
        path = f"/trading/v1/overseas/orders/{'buy' if side == 'BUY' else 'sell'}"
        try:
            d = self._call("POST", path, body=body)
        except MeritzError:
            raise
        except Exception as e:      # 시간 초과·연결 끊김·알 수 없는 응답: 주문이 들어갔는지 모름 → 불확실로 표시 (main 이 자동 확인)
            raise MeritzError(f"주문 응답을 못 받음 ({type(e).__name__}) — 주문이 들어갔는지 불확실")
        data = d.get("data") or {}
        warn = str(data.get("warn_cls_code", "0")).strip()
        if warn and warn != "0":
            raise WarnNeeded(str(data.get("warn_msg") or f"경고코드 {warn}"))
        return {"no": str(data.get("oder_no", "")), "body": body}

    def modify_order(self, oder_date, orgl_oder_no, oder_cls_code, odqt, price):
        """판 41 할 일 1: 접수된 해외주식 지정가 주문 1건의 가격을 정정함 (POST /trading/v1/overseas/orders/modify — 암살자 실전 출구 추격·스윕용).
        본문 6필드 필수 (공식 스펙 openapi.json — 수정 1차에서 확인, 클로드 5필드 가정은 틀렸음): oder_date·orgl_oder_no·oder_cls_code·odqt·ovrs_stck_oder_prc·oder_cond_cls_code.
        oder_cond_cls_code는 지정가(01) 기준 "0" (조건 없음). odqt = 정정 뒤 수량(미체결 잔량으로 보냄 — 이 필드가 '정정 수량'인지 '원 수량'인지 미확인). 응답에 새 주문번호가 오는지는 스펙에 없어 미확인 (없으면 원번호 유지).
        라이브 호출 안 해 봄 (실주문 상태 변경). 응답 못 받으면 정정이 됐는지 불확실이라 MeritzError"""
        px = f"{float(price):.4f}".rstrip("0").rstrip(".")
        body = {"oder_date": str(oder_date), "orgl_oder_no": str(orgl_oder_no), "oder_cls_code": str(oder_cls_code),
                "odqt": int(odqt), "ovrs_stck_oder_prc": px, "oder_cond_cls_code": "0"}
        try:
            d = self._call("POST", "/trading/v1/overseas/orders/modify", body=body)
        except MeritzError:
            raise
        except Exception as e:      # 시간 초과·연결 끊김·알 수 없는 응답: 정정이 됐는지 모름 → 불확실로 표시
            raise MeritzError(f"정정 응답을 못 받음 ({type(e).__name__}) — 정정이 됐는지 불확실")
        data = d.get("data") or {}
        return {"no": str(data.get("oder_no") or orgl_oder_no), "body": body}

    def cancel_order(self, oder_date, orgl_oder_no, oder_cls_code, odqt):
        """판 42: 접수된 해외주식 주문 1건을 취소함 (원작 60초 미체결 안전 취소용 — 원작 BUY_ORDER_MAX_WAIT_SEC=60.0).
        oder_date = 주문일 "YYYYMMDD" · orgl_oder_no = 원주문번호 · oder_cls_code = "01"(지정가)·"05"(시장가) 등 · odqt = 취소할 수량(미체결 잔량).
        실제 취소 호출은 실주문 상태 변경이라 라이브 테스트 안 함 (공식 스펙 확인만 — 메리츠 open-api openapi.json, POST /trading/v1/overseas/orders/cancel)."""
        body = {"oder_date": str(oder_date), "orgl_oder_no": str(orgl_oder_no),
                "oder_cls_code": str(oder_cls_code), "odqt": int(odqt)}
        try:
            d = self._call("POST", "/trading/v1/overseas/orders/cancel", body=body)
        except MeritzError:
            raise
        except Exception as e:      # 시간 초과·연결 끊김·알 수 없는 응답: 취소가 됐는지 모름 → 불확실로 표시 (main 이 자동 확인)
            raise MeritzError(f"취소 응답을 못 받음 ({type(e).__name__}) — 취소가 됐는지 불확실")
        data = d.get("data") or {}
        return {"no": str(data.get("oder_no") or orgl_oder_no), "body": body}
