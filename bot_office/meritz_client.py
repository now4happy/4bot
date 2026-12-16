#!/usr/bin/env python3
# ==========================================================
# FILE: /opt/bot-office/meritz_client.py   (MERITZ_CLIENT_vNEXT)
# V1.1: 예약주문 발주 시간 선택 (장개시 0 / 장마감 10분 전 1 / 장마감 30분 전 2 / 장개시 30분 후 3)
# v1.6.4 (2026-12-02): 판 74 — 7번 meritz_api v2.26.0 과 같은 고침 이식 (7번 2026-12-01 21:44:10 UTC 시세 조회 EGW00121 틱 사망 사건). 새로 갈아 끼운 토큰이 메리츠에서 60초 넘게 유효해지지 않을 수 있는데 GET 재시도는 같은 토큰으로 20초·40초만 기다리고 재발급은 120초 간격에 막혀 있어 호출이 죽던 구멍(공용 v1.6.3도 같은 구조). 고침: ① 20초·40초 재시도가 모두 실패하면 토큰 나이가 120초(TOKEN_FRESH_MIN_INTERVAL)가 될 때까지만 더 기다렸다가 딱 1번 재발급하고 같은 20초·40초로 다시 재시도 (GET만) ② 첫 EGW 시각·토큰 지문·발급 시각·나이·재시도 회차·재발급을 로그에 남김 (토큰 값은 안 남김 — sha256 앞 12자 지문만). POST는 그대로 재전송 없음 (판 68). 재발급 최소 간격 120초·매매 로직·수량·가격은 안 건드림. 한 번의 GET이 최악 약 3분 멈출 수 있음
# v1.6.3 (2026-12-01): 판 69 — POST가 EGW00121/123으로 거절되면 오래된 캐시 토큰을 무효화하고 갱신함 (클로드 1번 검증 지적). 발급 120초 안에는 재발급 안 함 (유효화 지연은 GET 대기 재시도가 처리). POST 재전송 없음, 원래 오류 그대로. EGW00200은 토큰 갱신 안 함.
# v1.6.2 (2026-12-01): 판 68 — POST 자동 재전송 중단 (세라핀 검토 반영). EGW00121/123·EGW00200 재시도는 조회(GET)만 함. 예약주문·예약취소·환전 POST는 EGW를 받으면 즉시 올리고 호출부가 대조 뒤에만 재전송함.
# v1.6.1 (2026-12-01): 판 67 — 토큰 만료 때 재발급 폭주 고침 (7번 판 66과 같은 수정 이식. 11-30 7번 EGW00123 사례: 토큰 만료 때마다 호출마다 새 토큰을 발급하면 발급 직후 토큰이 유효해지기도 전에 다음 토큰이 나와 유효화가 계속 밀림. fresh 발급 120초 최소 간격 + 같은 토큰으로 20초·40초 대기 재시도)
# V1.2: 살아 있는 예약주문 목록 조회 (앱에서 직접 취소한 건 구분)
# V1.3: USD 추정 예수금 조회(estm_frcr_amt) + 환전 적용환율/환전신청 초안 (버튼·명령에 연결하지 않음)
# V1.4: KRW 예수금 조회 + 환전 버튼 연결 (실행은 2차 확인 버튼에서만)
# V1.5: 계좌별 키·토큰 파일 선택 (VR6 계좌 = /etc/bot-office/meritz_vr6.json) · 예약주문에 예약방식·종료일 옵션
#       (기간잔량 "2" 등). 인자를 안 주면 기존(P)과 똑같이 일반예약 "1"·시작=종료일
# v1.5.7: KRW 예수금 조회 경로 교체 — 해외 외화잔고(/accounts/v1/me/overseas/currencies, KRW 행 없음) → 국내 예수금 상세(/accounts/v1/me/deposit, data.tfam) (2026-11-10)
# v1.6.0: VR6 남은 필요 계산용 예약 전체 조회(reserved_rows) 추가 — 체결수량(acml_cntg_qty)·취소분 포함 (2026-11-10)
# 메리츠증권 Open API 최소 연결 (해외주식: 현재가·잔고·예약주문)
#  - 키는 /etc/bot-office/meritz.json 에만 둡니다 (GitHub 에 절대 올리지 않음)
#    {"app_key": "...", "app_secret": "..."}
#  - 토큰은 만료 전까지 /var/lib/bot-office/fanding/meritz_token.json 에 두고 재사용
# ==========================================================
import hashlib, json, logging, math, os, time, urllib.error, urllib.parse, urllib.request, uuid
from contextvars import ContextVar
from pathlib import Path

R = Path(os.environ.get("OFFICE_ROOT", "/"))
KEYS = R / "etc/bot-office/meritz.json"
TOKEN_CACHE = R / "var/lib/bot-office/fanding/meritz_token.json"
BASE = os.environ.get("MERITZ_BASE_URL", "https://openapi.imeritz.com:9443")
OK_CODES = {"0000", "0001", "5620", "5762", "5766", "5820", "5822"}
# 토큰 재발급 폭주 방지 (2026-11-30 7번 EGW00123 사례 — 판 67, 판 66 이식):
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
    pass


# 정기 브리핑에서만 설정. 일반 클라이언트의 재시도 정책은 유지한다.
get_deadline = ContextVar("meritz_get_deadline", default=None)


def _remaining_timeout(seconds):
    deadline = get_deadline.get()
    if deadline is None:
        return seconds
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise MeritzError("브리핑 메리츠 조회 시간 소진")
    return min(seconds, remaining)


def _retry_sleep(delay):
    if _remaining_timeout(delay + 20) < delay + 20:
        raise MeritzError("브리핑 메리츠 재시도 시간 부족")
    time.sleep(delay)


def _mac():
    n = uuid.getnode()
    return "".join(f"{(n >> s) & 0xFF:02X}" for s in range(40, -1, -8))


class Meritz:
    def __init__(self, keys_path=KEYS, token_cache=None):
        k = json.loads(Path(keys_path).read_text(encoding="utf-8"))
        self.key, self.secret = k["app_key"].strip(), k["app_secret"].strip()
        self.token_cache = Path(token_cache) if token_cache else TOKEN_CACHE   # 계좌마다 따로 (서로 덮어쓰지 않게)

    # ---------------- 토큰
    def token(self, fresh=False):
        if not fresh:
            try:
                c = json.loads(self.token_cache.read_text())
                if c.get("key") == self.key[:6] and c.get("exp", 0) > time.time() + 120:
                    return c["token"]
            except (OSError, ValueError, KeyError):
                pass
        if fresh:
            # 방금 발급한 토큰이 메리츠 쪽에 아직 유효하지 않을 수 있음 — 최소 간격 안에는
            # 재발급하지 않고 캐시 토큰을 그대로 씀 (캐시 파일로 공유됨. 2026-11-30 7번 EGW00123 폭주 원인).
            # issued_at 이 없는 옛 캐시는 파일 mtime 으로 대신 봄.
            try:
                c = json.loads(self.token_cache.read_text())
                issued_at = c.get("issued_at")
                if issued_at is None:
                    issued_at = self.token_cache.stat().st_mtime
                if (c.get("key") == self.key[:6]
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
            with urllib.request.urlopen(req, timeout=_remaining_timeout(15)) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            raise MeritzError(f"토큰 발급 실패 HTTP {e.code}: {e.read()[:200].decode('utf-8', 'replace')}")
        tok, ttl = d["access_token"], int(d.get("expires_in", 43200))
        now = time.time()
        self.token_cache.parent.mkdir(parents=True, exist_ok=True)
        self.token_cache.write_text(json.dumps({"token": tok, "exp": now + ttl - 60, "issued_at": now, "key": self.key[:6]}))
        os.chmod(self.token_cache, 0o600)
        return tok

    # ---------------- 호출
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
            if (c.get("key") != self.key[:6]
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
            if c.get("key") != self.key[:6]:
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
                        _retry_sleep(wait + 1)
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
                _retry_sleep(delay)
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
            with urllib.request.urlopen(req, timeout=_remaining_timeout(20) if method == "GET" else 20) as r:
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
            _retry_sleep(1.2)
            return self._call(method, path, query, body, _retry=False)
        if code in ("EGW00121", "EGW00123") and method == "POST":   # 판 69: POST 거절 때 오래된 캐시 토큰만 갱신함 (재전송 없음 — 원래 오류를 그대로 올림)
            self._refresh_token_after_post_egw()
        if code not in OK_CODES:
            msg = " — ".join(x for x in (d.get("rsp_msg"), d.get("rsp_sub_msg")) if x)
            raise MeritzError(f"{code} {msg}".strip())
        return d

    # ---------------- 조회
    def price(self, symbol, mrkt_cls_code):
        d = self._call("GET", "/market/v1/overseas/prices",
                       {"mrkt_div_code": "OV", "mrkt_cls_code": mrkt_cls_code, "iscd": symbol, "dely_rltm_cls_code": "0"})
        data = d.get("data") or {}
        if not data.get("prpr"):
            raise MeritzError(f"{symbol} 시세 없음 (거래소 {mrkt_cls_code} 확인 필요)")
        return {"price": float(data["prpr"]), "prev_close": float(data.get("prdy_clpr") or 0), "raw": data}

    def holdings(self):
        rows, q = [], {}
        for _ in range(10):
            d = self._call("GET", "/accounts/v1/me/overseas/holdings", q or None)
            rows += d.get("data") or []
            if d.get("tr_cont") != "1" or not d.get("tr_cont_key"):
                break
            q = {"tr_cont": "1", "tr_cont_key": d["tr_cont_key"]}
        return rows

    def holding(self, symbol):
        """(보유수량, 매도가능수량, 거래소벤더번호, 평단). 없으면 (0, 0, None, None)"""
        for r in self.holdings():
            sym = str(r.get("ovrs_stck_symb_iscd") or r.get("iscd") or "").strip().upper()
            if sym == symbol.upper():
                f = lambda k: float(r.get(k) or 0)
                return int(f("rmnd_dqty")), int(f("seln_able_dqty")), (r.get("ovrs_exch_vndr_idno") or None), f("avrg_unpr")
        return 0, 0, None, None

    def usd_cash(self):
        """USD cash deposit only; never substitute asset valuation or estimated deposit."""
        d = self._call("GET", "/accounts/v1/me/overseas/currencies")
        if d.get("tr_cont") == "1":
            raise MeritzError("외화잔고 응답이 완전하지 않음")
        rows = d.get("data")
        if not isinstance(rows, list):
            raise MeritzError("외화잔고 형식 확인 필요")
        usd = [row for row in rows if isinstance(row, dict) and str(row.get("crcd", "")).strip().upper() == "USD"]
        if len(usd) != 1 or usd[0].get("frcr_amt") in (None, ""):
            raise MeritzError("USD 예수금 행 없음 또는 중복")
        try:
            value = float(str(usd[0]["frcr_amt"]).replace(",", ""))
        except (ValueError, TypeError):
            raise MeritzError("USD 예수금 숫자 확인 필요") from None
        if not math.isfinite(value):
            raise MeritzError("USD 예수금 숫자 확인 필요")
        return value

    def usd_estimated(self):
        """Estimated USD deposit (estm_frcr_amt, unsettled included); app '외화 추정 예수금' basis. Never use alone as spendable cash."""
        d = self._call("GET", "/accounts/v1/me/overseas/currencies")
        if d.get("tr_cont") == "1":
            raise MeritzError("외화잔고 응답이 완전하지 않음")
        rows = d.get("data")
        if not isinstance(rows, list):
            raise MeritzError("외화잔고 형식 확인 필요")
        usd = [row for row in rows if isinstance(row, dict) and str(row.get("crcd", "")).strip().upper() == "USD"]
        if len(usd) != 1 or usd[0].get("estm_frcr_amt") in (None, ""):
            raise MeritzError("USD 추정 예수금 행 없음")
        try:
            value = float(str(usd[0]["estm_frcr_amt"]).replace(",", ""))
        except (ValueError, TypeError):
            raise MeritzError("USD 추정 예수금 숫자 확인 필요") from None
        if not math.isfinite(value):
            raise MeritzError("USD 추정 예수금 숫자 확인 필요")
        return value

    def fx_applied_rate(self, crcd="USD", mnec_clcd="1"):
        """환전 적용환율 조회 (읽기 전용). 외화 매수(원화->외화)는 mnec_clcd='1', tltr_aply_byrt 사용.
        출처: 메리츠 Open API openapi.json v2026-10-22, GET /forex/v1/rates/applied"""
        d = self._call("GET", "/forex/v1/rates/applied", {"crcd": crcd, "mnec_clcd": mnec_clcd})
        data = d.get("data") or {}
        rate_key = "tltr_aply_byrt" if mnec_clcd == "1" else "tltr_aply_slrt"
        return {"rate": data.get(rate_key), "exrt_stnd_time": data.get("exrt_stnd_time"),
                "spead": data.get("spead"), "prft_aply_clcd": data.get("prft_aply_clcd"),
                "prft_aply_cls_val": data.get("prft_aply_cls_val"), "raw": data}

    def fx_exchange(self, frcr_amt, iqry_exrt, exrt_stnd_time, crcd="USD", mnec_clcd="1"):
        """실시간 환전신청 (실제 돈 이동 — 텔레그램 2차 확인 버튼에서만 호출할 것).
        스펙: POST /forex/v1/exchanges, 필수 mnec_clcd, wncr_amt, frcr_amt, exrt_stnd_time, iqry_exrt, crcd.
        스펙 예시는 wncr_amt=0, frcr_amt=외화금액으로, 원화는 적용환율로 계산된다.
        스펙상 frcr_amt 타입은 string이지만 예시는 숫자이다 — 서버 수용 여부는 실환전 전에 확인이 필요하고,
        실환전 테스트로 확인하지 않는다. 성공 rsp_cd는 '0000'이며, 기존 _call OK_CODES에 포함된다."""
        body = {"mnec_clcd": str(mnec_clcd), "crcd": crcd, "frcr_amt": str(frcr_amt),
                "wncr_amt": 0, "exrt_stnd_time": exrt_stnd_time, "iqry_exrt": str(iqry_exrt)}
        d = self._call("POST", "/forex/v1/exchanges", body=body)
        return d.get("data") or {}

    def krw_cash(self):
        """KRW cash deposit (data.tfam) — used only to check whether KRW covers an FX buy.
        출처: 메리츠 Open API openapi.json v2026-10-22 (= v2026-10-28 동일 정의),
        GET /accounts/v1/me/deposit, 성공 rsp_cd '5766'.
        구 경로 GET /accounts/v1/me/overseas/currencies 는 외화 행만 주고 KRW 행을 아예 안 줌
        (명세 설명문: '이 API 의 응답에는 wncr_ 로 시작하는 항목이 없습니다')."""
        d = self._call("GET", "/accounts/v1/me/deposit")
        data = d.get("data")
        if not isinstance(data, dict) or data.get("tfam") in (None, ""):
            raise MeritzError("KRW 예수금 확인 필요")
        try:
            value = float(str(data["tfam"]).replace(",", ""))
        except (ValueError, TypeError):
            raise MeritzError("KRW 예수금 숫자 확인 필요") from None
        if not math.isfinite(value):
            raise MeritzError("KRW 예수금 숫자 확인 필요")
        return value

    def exchanges(self):
        return self._call("GET", "/reference/v1/overseas/exchanges").get("data") or []

    def market_hours(self):
        return self._call("GET", "/reference/v1/overseas/market-hours", {"ovrs_stck_mrkt_tr_cls_code": "01"}).get("data") or {}

    # ---------------- 예약주문 (Limit VWAP, 장개시 발주)
    def reserve(self, side, symbol, exch_id, qty, price, date_us, aspr="8", confirm_warn=False, hour_code="2",
                rsev_cls="1", date_end=None):
        """예약주문 접수. 증권사 착오매매 경고가 오면 WarnNeeded 를 올림 (자동으로 '확인' 하지 않음)
        rsev_cls: "1" 일반예약(기본, 시작=종료일) · "2" 기간잔량 · "3" 기간예약. "2"/"3" 은 date_end(YYYYMMDD) 필수"""
        rsev_cls = str(rsev_cls)
        date_end = date_end or date_us
        if rsev_cls in ("2", "3") and date_end <= date_us:
            raise MeritzError("기간 예약은 종료일이 시작일보다 뒤여야 함")
        body = {"ovrs_stck_symb_iscd": symbol, "ovrs_exch_vndr_idno": exch_id, "rsev_aspr_tpcd": aspr,
                "odqt": str(int(qty)), "ovrs_stck_oder_prc": f"{price:.4f}".rstrip("0").rstrip("."),
                "warn_cnfr_yn": "Y" if confirm_warn else "N", "oder_rsev_cls_code": rsev_cls,
                "oder_rsev_hour_clcd": str(hour_code), "oder_sta_date": date_us, "oder_fin_date": date_end}
        path = f"/trading/v1/overseas/reserved-orders/{'buy' if side == 'buy' else 'sell'}"
        d = self._call("POST", path, body=body)
        data = d.get("data") or {}
        warn = str(data.get("warn_cls_code", "0")).strip()
        if warn and warn != "0":
            raise WarnNeeded(str(data.get("warn_msg") or f"경고코드 {warn}"))
        return {"no": data.get("oder_rsev_mst_no"), "msg": d.get("rsp_msg", ""), "body": body}

    def reserved_active(self, date_from, date_to):
        """아직 살아 있는(취소 안 된) 해외 예약주문 목록"""
        rows, q = [], {"iqry_sta_date": date_from, "iqry_fin_date": date_to, "seln_byov_clcd": "0",
                       "iqry_cls_code": "2", "iqry_idnt_clcd": "2"}
        for _ in range(10):
            d = self._call("GET", "/trading/v1/overseas/reserved-orders", q)
            rows += [r for r in (d.get("data") or []) if str(r.get("rsev_cncl_yn", "N")).upper() != "Y"]
            if d.get("tr_cont") != "1" or not d.get("tr_cont_key"):
                break
            q = dict(q, tr_cont="1", tr_cont_key=d["tr_cont_key"])
        return rows

    def reserved_rows(self, date_from, date_to):
        """해외 예약주문 목록 원본 행 (체결·취소분 포함).
        reserved_active()와 같은 조회이나 iqry_idnt_clcd "0"(전체)으로
        체결된 행까지 돌려준다. 각 행의 누적체결수량(acml_cntg_qty)으로
        남은 필요를 계산하는 용도 (VR6 브리핑). 취소 여부는 rsev_cncl_yn 으로 본다."""
        rows, q = [], {"iqry_sta_date": date_from, "iqry_fin_date": date_to, "seln_byov_clcd": "0",
                       "iqry_cls_code": "2", "iqry_idnt_clcd": "0"}
        for _ in range(10):
            d = self._call("GET", "/trading/v1/overseas/reserved-orders", q)
            rows += d.get("data") or []
            if d.get("tr_cont") != "1" or not d.get("tr_cont_key"):
                break
            q = dict(q, tr_cont="1", tr_cont_key=d["tr_cont_key"])
        return rows

    def reserve_cancel(self, date_kst, no):
        return self._call("POST", "/trading/v1/overseas/reserved-orders/cancel",
                          body={"oder_rsev_mst_date": date_kst, "oder_rsev_mst_no": no})


class WarnNeeded(MeritzError):
    """증권사가 '주문 착오 방지' 경고를 보냄 → 사람이 확인해야 함"""
