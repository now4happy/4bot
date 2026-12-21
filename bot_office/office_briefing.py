#!/usr/bin/env python3
# 사무실 v2.3.6 (2026-12-21): 메리츠 3번 SOXL V29+TOP 계좌를 부족 계산에 추가 (필요 = F 완성 기준 × 하루 매수 F 수, 자동환전 실패 시 원화 제외). SGOV 예정일이 지나도 줄을 계속 보여주고, 오늘 자동환전이 실패로 끝났으면 원화를 보유로 세지 않음 (fx_failed 표시). 12-18·12-21 환전 실패를 브리핑이 못 잡은 문제 수정
# 사무실 v2.3.5 (2026-12-16): 한투 부족 추적 — 보유 구성(예수금·미결제 매도·미결제 매수 = holding_parts)과
#   필요 구성(종목별 1회분·reverse 여부·합계 = need_parts)을 계산 (기록 전용: 보유·필요·부족 계산은 그대로).
#   공개 need.json 에는 넣지 않는다 (Muse 결정 2026-12-16). briefing 재발행(--print + 환경변수 BRIEFING_TRACE=1)
#   stdout 의 "_trace" 키로만 내보내고, briefing.run 이 need.json 을 쓰기 전에 떼어 비공개 스냅샷(need_runs/)에만 남긴다.
# 사무실 v2.3.4 (2026-12-16): 공유 토큰 발급 시각 보존, 정기 실행 메리츠 조회 시간 제한
# 사무실 v2.3.3 (2026-12-15): 한투 부족 계산 보유 = 주문가능 원금(frcr_dncl_amt_2 + frcr_sll_amt_smtl − frcr_buy_amt_smtl, 음수 0),
#   필요 = (1회분 합계 + 2센트) ÷ 한투 봇 수수료 버퍼 0.9945 (센트 올림 · 부족액 = 그대로 환전하면 봇이 SOXL·TQQQ 1회분을 모두 배정하는 금액)
#   (외화예수금은 미결제 매수대금이 결제 때 빠져 환전 효과를 가림) · 항목 없음/숫자 아님 = 확인 불가(None), 예수금 폴백 없음
#   · 잔액 표시는 예수금(USD)과 주문가능(USD_ORDERABLE)을 나눠 표시 · 참고용 USD_BUY_TODAY 삭제 · 필요액 고정·원화 반영 그대로
# 사무실 v2.3.2 (2026-12-14): 부족 계산 — ① 한투 필요액 = SOXL·TQQQ 1회분 합계 그대로 (당일 매수 체결액 frcr_buy_amt_smtl 빼지 않음: 하루 중 흔들림 제거)
#   ② 자동환전이 켜진 메리츠 계좌(P·VR6·테슬라·4번/SGOV)는 원화 예수금을 매수 적용환율로 달러 환산해 보유에 더함 — 원화·환율 조회 실패면 달러만 (확인 불가 아님)
#   ③ 테슬라 보유 = (VR6 자동환전 켜짐) 달러+원화−VR6 필요 / (테슬라 자동환전만) max(달러−VR6 필요,0)+원화 — 원화는 한 번만 셈. 토스·한투·빗썸은 자동환전이 없어 그대로
# 사무실 v2.2.9 (2026-12-14): 현금 알람 하루 5번(평일 08:43·09:05·11:50·16:30·20:00) + 알람 메시지에 [🔕 현금 알람 끄기] 버튼
# 사무실 v2.2.8 (2026-12-14): 현금 알람 서버 이전 — 정기 실행 때 현금 합계(시트 수동 + 메리츠·토스·빗썸 실시간)를
#   계산해 기준 이하이면 보류로 저장했다가 오전 10시에 별도 텔레그램 알람 1회(중복 방지·회복 초기화, 금액 미표시). 끄기: /etc/bot-office/cash_alarm.json {"enabled": false}
# 사무실 v2.2.8 (2026-12-14): 5번 SGOV 독립 서비스 전환
# 사무실 v2.2.2 (2026-12-12): 메리츠 2번(VR6) 필요 달러에 TSLA v29(meritz_tsla) 전략 현금 포함 — 설정·장부 못 읽으면 null(확인 불가)
# 사무실 v2.1.9 (2026-12-04): 2번 스나이퍼 필요 달러가 계산 불가일 때 need.json 에 0(충분) 대신 null(확인 불가)
# 사무실 v1.9.5 (2026-11-20, audit-fix-v2 8-1·8-2·8-3): SGOV 필요 달러에 wait_usd 반영 · None 방어(_num) · 휴장일 표 범위 밖이면 need.json warnings
# 사무실 v1.8.6 (2026-11-14): 봇 이름·번호 새 1~9번 목록으로 표시 문자열만 정리 (전략·종목·금액·enabled 그대로)
# 사무실 v1.8.0 (2026-11-13): 3번 메리츠 적립 표시 및 서비스 연결 정리
"""사무실 비서 필요 금액 JSON 발행 (평일 09:00 · 16:30 KST, systemd timer)
- 읽기 전용: 주문·설정 변경 없음. 잔고 조회만 합니다.
- 오늘 필요한 달러·원화와 보유 현금은 need.json에 기록합니다 (텔레그램 정기 전송 없음).
- 사무실 v1.0.47 (2026-10-28): ① 토스 토큰 공유 연결 복구(10/27 다른 업로드로 지워졌던 것) — 2·3번 봇과 같은 토큰 사용
  ② 스나이퍼 현 장부 {"SOXL": {...}} 읽기 복구 ③ 간결 브리핑에 '토스 달러 확인'(2번 다음 1회분 + 3번 미국 적립 vs 보유 달러)
  ④ 봇 5개·서버 상태 한 줄 요약 (이상 있으면 기존처럼 상세)
- 사무실 v1.1.4 (2026-11-02): '토스 달러 확인'을 현재 매매법 기준으로 다시 계산 (읽기 전용 · 주문·환전 없음)
  ① 2번 스나이퍼 다음 1회 = 주수 × 매수가 (1회분 예산 그대로가 아님). toss_sniper 코드와 같은 식:
     1회분 예산·Case 67 이중 캡핑(compute_golden8_quota_qty), 장부 가용현금·왕복 수수료(resolve_affordable_buy_qty),
     0주 첫 진입 / 1층 공석 재장전 / 신저가 추매 갈래(sniper_plugin), 매수가능금액 0.2% 안전버퍼
  ② (과거) 당시 적립 계산 규칙  ③ 조회 실패·가동 OFF 항목은 합산 제외 표시
  ④ 부족하면 내역(2번·보유 달러·부족액)과 함께 🚨 표시, 스나이퍼 당일 추가 매수 상한은 따로 (부족 판정 제외)
- 사무실 v1.1.5 (2026-11-03): '토스 달러 확인'을 2번 v2.0.0(원작 d7b3a66) 매매법으로 다시 계산 (읽기 전용 · 주문·환전 없음)
  ① 본 그리드 1회분 = 순수 코어 자산(가용현금+본·서브·골든포켓 원가−예비수혈금, 기준시드 하한) × 8%, 수수료는 원장 계좌 수수료
  ② 서브 그리드 1회분(4%, 본 0.5회분 보호예수 뒤 유휴현금, 최대 4회분) — 대상이 아니면 '대상 아님'으로 따로 표시
  ③ 예비수혈은 필요액에 더하지 않고 경고로만 (당시 2·3번 같은 계좌) · 골든포켓은 모드가 켜졌을 때만 조건부 표시
- 사무실 v1.1.8 (2026-11-04): 브리핑 간결화 — 형식만 변경 (계산·주문·조회 로직 그대로)
  ① 통합 잔액 블록 대신 '필요 금액' 표 1개 (고정폭 <pre>, 머리말 계좌·보유·필요 1번, 숫자+아이콘, 범례 1번)
  ② 토스(달러·원화)·메리츠(P·VR6)는 이름 1번에 두 줄로 묶음 · 메리츠 보유는 추정 달러만, 필요는 '–'
  ③ 시장 일정은 평일 휴장일만 표시 (진행 중·예정 문구 없음) · 조회 실패는 휴장으로 단정하지 않고 전달 노트로
- 사무실 v1.2.7 (2026-11-05): 스나이퍼 v2.2.0(원작 골든포켓 폐기 + 기존 골든 → 지하층 보관) 대응 — 달러 계산 부분만
  ① 골든 필요 달러 조건 줄(모드 ≠ NONE) 제거 · 상수 목록에서 DEFAULT_GOLDEN_ALLIN_MODE 제거(원작에서 삭제된 상수)
  ② 순수 코어 자산 = max(기준시드, 가용현금 + 본·서브 투입원가 − 예비수혈금) — 골든/지하층 원가는 넣지 않음 (sniper_plugin core_equity 와 같음)
  ③ 지하층(basement_pocket)이 원장에 있을 때만 참고 1줄(수량·비용) — 필요 달러·코어 자산·보유 차감 어디에도 넣지 않음, 없으면 줄 없음
- 사무실 v1.3.2 (2026-11-05): '필요 금액' 표 한투에 USD 줄 추가 (USD 먼저·KRW 다음, 필요 '-', USD 조회 실패는 0 아님 + 노트) — kis_balances() 1번 호출, 그 밖 로직 그대로
- 사무실 v1.3.3 (2026-11-06): 스나이퍼 v2.3.0(원작 a4b4790 Case 91) 대응 — 달러 계산 부분만, 형식 그대로
  ① 원장 portion_mode 가 단리(SIMPLE_08PCT 등)일 때만 1회분 예산 기준 = 초기 시드 고정 (본 8%·서브 4%·서브 보호예수 0.5회분)
     복리 또는 portion_mode 없음(구 원장) = 기존 공식 그대로 (순수 코어 자산)
  ② 시멘트추가(예비시드) 무제한: 참고 1줄(현재 회분·금액·총 횟수)만 — 필요 달러 계산에는 넣지 않음 · 표시 문구 '수혈'→'시멘트추가'
  ③ 지하층 참고 줄·보유 차감 1회·실패 조회 제외 목록 그대로
- 사무실 v1.5.2 (2026-11-09): 토스 준비금 스나이퍼만 계산 — 3번 적립 합산 제외
- 사무실 v1.6.0 (2026-11-10): VR6 need를 체결 제외 남은 필요로 계산 (예약 조회 acml_cntg_qty, 실패 시 전액 폴백)
- 사무실 v1.5.0 (2026-11-09): need.json 발행·정기 텔레그램 중단 (A안)
- 사무실 v1.4.9 (2026-11-09): 필요 금액 표 한투·메리츠·빗썸 계산 및 브리핑 본문 표만 표시
- 사무실 v1.4.5 (2026-11-07): --manual 수동 브리핑(manual_run) — 7번 비서 🗞 브리핑이 주말·휴장에도 전송 (정기 scheduled_run 주말 생략은 그대로 · state.json·seen 기록 안 함)
- 사무실 v1.6.6 (4번 메리츠 need 추가) / v1.6.5 (2026-11-11): 한투 need를 당일 매수 체결액 제외 남은 필요로 계산 (frcr_buy_amt_smtl 조회, 실패 시 전액 폴백)
- 사무실 v1.7.8 (2026-11-13): 바벨 씨드 need를 SOXL 평가액 대신 투입원가(원장 본·서브 층 actual_cost) 기준으로 — 평가손실이 현금 부족처럼 보이던 문제. need = 기준시드 − SOXL 투입원가. 원장 주수 ≠ 토스 주수면 토스 평균단가×주수, 둘 다 안 되면 줄 없음
- 사무실 v1.7.7 (2026-11-13): sniper_ledger() 모의(SIM) 원장 제외 — assassin_sim_ledger가 더 새로워 실전 need 0·바벨 줄 누락이 생겼음
- 사무실 v1.7.6 (2026-11-13): 토스 키 읽기 폴백 — toss_dca_bot 삭제 뒤 스나이퍼 .env에서 읽음
- 사무실 v1.7.4 (2026-11-13): 11:00 부족액 브리핑에 바벨 씨드 부족액 줄 추가 — 바벨 모드(BARBELL_60_30_10)일 때만 need.json 토스 계좌에 '바벨 씨드' 줄을 넣는다. need = 기준시드 − SOXL평가액(보유 주수 × 현재가), holding = 토스 USD 매수가능금액, 부족액 = max(0, need − holding). 바벨 OFF·씨드 없음·SOXL 조회 실패면 줄 없음 (합산 제외). 일일 매수 필요액 계산은 그대로.
- 사무실 v1.7.8 (2026-11-13): 메리츠 4번에 SGOV 다음 회차 줄 추가 — 매수 3거래일(미국장) 전부터 보여준다. need = 다음 회차 금액(1회차면 first_tranche_usd, 이후 tranche_usd), holding = 메리츠 USD 추정잔고, 부족액 = max(0, need − holding). SGOV OFF·회차 없음·예정일 없음·3거래일 밖이면 줄 없음. 4번 적립(NKE/QLD) need는 그대로.
- 사무실 v1.8.9 (2026-11-16): 4번 메리츠 need 시세 조회 거래소 폴백 (OQ→NY→AX) — QLD가 나스닥(OQ)·뉴욕(NY)에 없어 0으로 읽혀 need가 null(확인 불가)이 되던 문제. 첫 번째 0보다 큰 시세를 쓴다 (봇 v1.2.5와 같은 방식). 전부 0이면 그대로 null.
- 사무실 v1.9.5 (2026-11-19): 4번 메리츠 need에 당일 매수 불가 종목 표시 — 0주로 나온 종목(1주 값 > 오늘 쓸 돈)을 need.json 3번 줄에 skipped로 함께 내보낸다. 아침 브리핑 표 표시용. need 합계 계산은 그대로.
"""
# 2026-10-30: 메리츠 P·VR6 2계좌 분리 조회 및 독립 토큰 캐시 (브리핑 전용, 버전은 업데이트 비서 부여)
import base64, hashlib, hmac, html, json, math, os, pwd, subprocess, sys, tempfile, time, urllib.parse, urllib.request, uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

try:  # [🔗토스 토큰 공유 HOOK] 2번 봇과 같은 토큰 사용 (새로 발급해 봇 토큰을 끊지 않음)
    import toss_token_share as _TTS
except Exception:
    _TTS = None

R = Path(os.environ.get("OFFICE_ROOT", "/"))
HOME = R / "home/gieokkim"
REPO = Path(os.environ.get("U_REPO", "/home/gieokkim"))
TOSS_DIR, SNIPER_DIR, BITHUMB_DIR = HOME / "toss_sniper", HOME / "toss_sniper", HOME / "bithumb_laoeo_bot"
TELEGRAM_CFG = R / "etc/bot-office/telegram.json"
OFFICE_URL = R / "etc/bot-office/office_url"
MARKET = R / "var/lib/bot-office/market-manual/score.json"
RISK = R / "var/lib/bot-office/risk_report.json"
CASES = R / "var/lib/bot-office/pipeline/cases.json"
TOSS_API = os.environ.get("BRIEF_TOSS_API", "https://openapi.tossinvest.com")
BITHUMB_API = os.environ.get("BRIEF_BITHUMB_API", "https://api.bithumb.com")
TELEGRAM_API = os.environ.get("BRIEF_TELEGRAM_API", "https://api.telegram.org")
KST, EST = ZoneInfo("Asia/Seoul"), ZoneInfo("America/New_York")
UNITS = [("1번 한투 라오어", "han4384tubot.service"), ("2번 토스 스나이퍼", "toss_sniper.service"),
         ("5번 SGOV", "meritz_sgov.service"), ("3번 빗썸 적립", "bithumb_bot.service"),
         ("4번 팬딩", "bot-office-fanding.service")]


SEP = "━━━━━━━━━━━━━━━"   # 항목 구분선


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def read_env(p):
    env = {}
    try:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:]
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def http(method, url, headers=None, data=None, timeout=12):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        response = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        endpoint = urllib.parse.urlsplit(url).path
        detail = ""
        try:
            body = json.loads(e.read(2000) or b"{}")
            body = body.get("error") if isinstance(body.get("error"), dict) else body
            detail = str(body.get("code") or body.get("errorCode") or body.get("message") or "")[:60]
        except Exception:
            pass
        raise RuntimeError(f"API {endpoint}: HTTP {e.code}" + (f" ({detail})" if detail else "")) from None
    with response as r:
        return json.loads(r.read(2_000_000) or b"{}")


def money(v, cur):
    return f"${v:,.2f}" if cur == "USD" else f"{v:,.0f}원"


def balance_value(value):
    """Missing/malformed API values are unavailable, never zero."""
    if value is None or isinstance(value, bool) or not str(value).strip():
        raise ValueError("잔액 값 누락")
    result = float(str(value).replace(",", ""))
    if not math.isfinite(result):
        raise ValueError("잔액 값 오류")
    return result


# ------------------------------------------------------------------ 토스 (읽기 전용)
class Toss:
    def __init__(self, directory=None):
        env = {}
        # 명시 폴더 → 기존 적립 폴더 → 스나이퍼 폴더 (완전한 키 쌍 우선)
        for folder in (directory, TOSS_DIR, SNIPER_DIR):
            if folder is None:
                continue
            candidate = read_env(Path(folder) / ".env")
            if candidate.get("TOSS_CLIENT_ID") and candidate.get("TOSS_CLIENT_SECRET"):
                env = candidate
                break
        self.cid, self.sec = env.get("TOSS_CLIENT_ID", ""), env.get("TOSS_CLIENT_SECRET", "")
        self.token = self.acc = None

    def _get(self, path, account=True):
        """401(토큰 만료/교체 가능성)이면 새 토큰으로 딱 1회만 다시 시도한다."""
        try:
            return self._get_once(path, account)
        except RuntimeError as e:
            if "HTTP 401" not in str(e):
                raise
            self._bad = self.token or ""   # [🔗토스 토큰 공유 HOOK] 거절된 토큰 기억
            self.token = None
            time.sleep(1)
            return self._get_once(path, account)

    def _get_once(self, path, account=True):
        if not self.token and _TTS is not None:   # [🔗토스 토큰 공유 HOOK]
            try:
                sh = _TTS.try_acquire(TOSS_API, self.cid, self.sec, bool(getattr(self, "_bad", "")), getattr(self, "_bad", ""), "브리핑")
            except Exception:
                sh = None
            if sh and sh[0] == "ok":
                self.token = sh[1]
        if not self.token:
            d = http("POST", f"{TOSS_API}/oauth2/token", {"Content-Type": "application/x-www-form-urlencoded"},
                     urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": self.cid, "client_secret": self.sec}).encode())
            self.token = d.get("access_token")
            if not self.token:
                raise RuntimeError("토스 인증 실패")
        h = {"Authorization": f"Bearer {self.token}"}
        if account:
            if not self.acc:
                accs = (http("GET", f"{TOSS_API}/api/v1/accounts", h).get("result") or [])
                pick = [a for a in accs if isinstance(a, dict) and a.get("accountType") == "BROKERAGE"] or [a for a in accs if isinstance(a, dict)]
                self.acc = pick[0].get("accountSeq") if pick else None
            if self.acc is None:
                raise RuntimeError("토스 조회 계좌 없음")
            h["X-Tossinvest-Account"] = str(self.acc)
        return http("GET", f"{TOSS_API}{path}", h).get("result")

    def buying_power(self, cur):
        return balance_value((self._get(f"/api/v1/buying-power?currency={cur}") or {}).get("cashBuyingPower"))

    def holding(self, sym):
        items = (self._get(f"/api/v1/holdings?symbol={urllib.parse.quote(sym)}") or {}).get("items") or []
        it = items[0] if items and isinstance(items[0], dict) else {}
        return float(it.get("quantity") or 0), float(it.get("averagePurchasePrice") or 0), float(it.get("lastPrice") or 0)

    def price(self, sym):
        """현재가 — /api/v1/prices. 값이 없으면 오류 (0으로 바꾸지 않음)"""
        rows = self._get(f"/api/v1/prices?symbols={urllib.parse.quote(sym)}", account=False) or []
        p = num(rows[0].get("lastPrice")) if isinstance(rows, list) and rows and isinstance(rows[0], dict) else 0.0
        if p <= 0:
            raise ValueError("현재가 없음")
        return p


# ------------------------------------------------------------------ 빗썸 (읽기 전용)
def bithumb_accounts():
    env = read_env(BITHUMB_DIR / ".env_vars")
    ak, sk = env.get("BITHUMB_ACCESS_KEY", ""), env.get("BITHUMB_SECRET_KEY", "")
    if not ak or not sk:
        raise RuntimeError("빗썸 키를 찾지 못함")
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=")
    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = b64(json.dumps({"access_key": ak, "nonce": str(uuid.uuid4()), "timestamp": round(time.time() * 1000)}, separators=(",", ":")).encode())
    sig = b64(hmac.new(sk.encode(), head + b"." + body, hashlib.sha256).digest())
    res = http("GET", f"{BITHUMB_API}/v1/accounts", {"Authorization": "Bearer " + (head + b"." + body + b"." + sig).decode()})
    if not isinstance(res, list):
        raise RuntimeError("빗썸 잔액 응답 오류")
    return {a["currency"]: a for a in res if isinstance(a, dict) and "currency" in a}


def bithumb_price(coin):
    res = http("GET", f"{BITHUMB_API}/v1/ticker?markets=KRW-{coin}")
    return float(res[0]["trade_price"]) if isinstance(res, list) and res else 0.0


# ------------------------------------------------------------------ 한국투자: 기존 봇 토큰으로 GET 조회만
# 한투 봇(hantu_laoer/kis_order_engine.py get_account_balance)이 주문가능 원금에 곱하는 수수료 버퍼.
# 봇은 원금 × 버퍼(센트 아래 버림)를 1회분과 비교해, V14 종목은 모자라면 그 종목 배정을 0으로 한다 (scheduler_core.get_budget_allocation).
HANTU_FEE_BUFFER = 0.9945


def kis_usd_orderable(row):
    """CTRP6504R output2 USD 행 → 주문가능 원금 = 외화예수금 + 미결제 매도대금 − 미결제 매수대금 (음수면 0).
    한투 봇 get_account_balance()와 같은 식 (버퍼 곱하기 전). 세 항목 중 하나라도 없거나 숫자가 아니면 None.
    주의: 식 값이 음수(미결제 매수 > 예수금 + 미결제 매도)면 0 으로 자른다. 이때 부족액(= 필요 − 0)만큼 환전해도
    원금은 필요 + (음수분) 이라 '부족액만큼 환전하면 산다'가 보장되지 않는다 (음수분만큼 더 필요).
    또 봇은 현금이 0 이하이면 ovrs_ord_psbl_amt 로 대신 읽는다 — 이 경우 봇 현금은 이 식과 다를 수 있다."""
    try:
        deposit = balance_value(row.get("frcr_dncl_amt_2"))
        sold = balance_value(row.get("frcr_sll_amt_smtl"))
        bought = balance_value(row.get("frcr_buy_amt_smtl"))
    except (AttributeError, TypeError, ValueError):
        return None
    # 세 항목은 센트 단위 금액이라 합을 센트로 반올림한다 (256.02 − 56.02 = 199.99999999999997 같은 부동소수 꼬리 제거:
    # 꼬리가 남으면 필요와 센트까지 같은데도 '부족 0.00…'으로 판정된다). 봇 쪽 꼬리는 필요액 여유 2센트가 흡수한다.
    return max(0.0, round(deposit + sold - bought, 2))


# 봇은 SOXL → TQQQ 순서로 free_cash >= 1회분 을 부동소수로 차례 비교한다 (scheduler_core.get_budget_allocation).
# 봇 현금이 1회분 합계와 센트까지 같으면 free − SOXL 이 TQQQ 보다 1e-13 작게 나와 TQQQ 배정이 0 이 될 수 있다.
# 또 봇은 예수금 + 매도 − 매수를 부동소수로 다시 더하므로 (256.02 − 56.02 = 199.99999999999997) 센트 경계에서
# floor(× 0.9945) 가 1센트 떨어질 수 있다 (최대 1센트: 세 필드 오차 ≤ 수 ulp ≪ 0.01).
# 그래서 봇 현금 목표를 1회분 합계(센트 올림) + 2센트로 잡는다: floor 손실 1센트 뒤에도 1센트가 남아 순차 비교가 깨지지 않는다.
# (시뮬레이션·시험: 1센트는 실패 조합 있음, 2센트는 실패 0)
HANTU_NEED_MARGIN_CENTS = 2


def hantu_need_with_buffer(need):
    """부족 계산용 한투 필요액 = (1회분 합계 센트 올림 + 2센트) ÷ 수수료 버퍼, 센트 올림.
    한투 봇은 주문가능 원금 × 0.9945 (센트 버림)를 1회분과 비교하므로, 원금이 이 값 이상이어야 오늘 밤 1회분이 모두 배정된다.
    → 부족액(필요 − 주문가능 원금) = 그대로 환전하면 1회분을 살 수 있는 금액. need 가 None 이면 None."""
    value = _need_number(need)
    if value is None:
        return None
    cents = math.ceil(round(max(0.0, value) * 100, 6))
    if cents <= 0:
        return 0.0                  # 1회분이 없으면 필요도 0 (여유 센트를 붙이지 않음)
    cents += HANTU_NEED_MARGIN_CENTS
    return math.ceil(round(cents / HANTU_FEE_BUFFER, 6)) / 100.0


def kis_usd_parts(row):
    """주문가능 원금의 구성 항목 3개 (추적 기록용, 계산에는 안 씀). 항목별로 숫자가 아니면 그 항목만 None.
    deposit = frcr_dncl_amt_2, unsettled_sell = frcr_sll_amt_smtl, unsettled_buy = frcr_buy_amt_smtl."""
    out = {}
    for key, field in (("deposit", "frcr_dncl_amt_2"), ("unsettled_sell", "frcr_sll_amt_smtl"),
                       ("unsettled_buy", "frcr_buy_amt_smtl")):
        try:
            out[key] = balance_value(row.get(field))
        except (AttributeError, TypeError, ValueError, OverflowError):
            out[key] = None
    return out


def kis_balances():
    """한투 잔고 (읽기 전용). KRW·USD = 예수금(표시용), USD_ORDERABLE = 주문가능 원금(부족 계산용). 실패는 None.
    USD_PARTS = 주문가능 원금 구성 항목 (need.json 추적 기록용, 계산에는 안 씀)."""
    result = {"KRW": None, "USD": None, "USD_ORDERABLE": None, "USD_PARTS": None}
    try:
        env = read_env(Path(os.environ.get("BRIEF_KIS_ENV", str(HOME / ".env"))))
        key, secret, cano = (os.environ.get(k) or env.get(k, "") for k in ("APP_KEY", "APP_SECRET", "CANO"))
        product = os.environ.get("ACNT_PRDT_CD") or env.get("ACNT_PRDT_CD", "01")
        if not key or not secret or not cano or not cano.isdigit() or len(cano) != 8:
            return result
        # No token issuance, refresh, deletion, or changes to the trading bot.
        token_path = Path(os.environ.get("BRIEF_KIS_TOKEN", str(HOME / "data" / f"token_{cano}.dat")))
        token = load(token_path, {}).get("token")
        if not token:
            return result
        headers = {"authorization": "Bearer " + token, "appkey": key, "appsecret": secret,
                   "content-type": "application/json; charset=utf-8", "custtype": "P"}
        common = {"CANO": cano, "ACNT_PRDT_CD": product}
        requests = [
            ("KRW", "TTTC8434R", "/uapi/domestic-stock/v1/trading/inquire-balance",
             dict(common, AFHR_FLPR_YN="N", OFL_YN="", INQR_DVSN="01", UNPR_DVSN="01",
                  FUND_STTL_ICLD_YN="N", FNCG_AMT_AUTO_RDPT_YN="N", PRCS_DVSN="00",
                  CTX_AREA_FK100="", CTX_AREA_NK100="")),
            ("USD", "CTRP6504R", "/uapi/overseas-stock/v1/trading/inquire-present-balance",
             dict(common, WCRC_FRCR_DVSN_CD="02", NATN_CD="840", TR_MKET_CD="00", INQR_DVSN_CD="00")),
        ]
        for currency, tr_id, path, params in requests:
            try:
                response = http("GET", "https://openapi.koreainvestment.com:9443" + path
                                + "?" + urllib.parse.urlencode(params), dict(headers, tr_id=tr_id))
                if response.get("rt_cd") != "0":
                    continue
                rows = response.get("output2")
                rows = [rows] if isinstance(rows, dict) else rows
                if not isinstance(rows, list):
                    continue
                if currency == "USD":
                    # Select by currency, never assume the first row is USD or sum currencies.
                    rows = [row for row in rows if isinstance(row, dict) and row.get("crcy_cd") == "USD"]
                if len(rows) != 1 or not isinstance(rows[0], dict):
                    continue
                if currency == "KRW":
                    result["KRW"] = balance_value(rows[0].get("dnca_tot_amt"))
                    continue
                # USD = 외화예수금(frcr_dncl_amt_2) — 표시용. 미결제 매수대금이 결제 전까지 안 빠진 값이라 부족 계산에 쓰지 않는다.
                # USD_ORDERABLE = 주문가능 원금 — 부족 계산용. 항목 하나라도 없거나 숫자가 아니면 None (예수금으로 폴백하지 않음).
                row = rows[0]
                try:
                    result["USD"] = balance_value(row.get("frcr_dncl_amt_2"))
                except ValueError:
                    pass
                result["USD_ORDERABLE"] = kis_usd_orderable(row)
                try:
                    result["USD_PARTS"] = kis_usd_parts(row)
                except Exception:
                    result["USD_PARTS"] = None          # 추적 기록 실패는 잔고 조회에 영향을 주지 않는다
            except Exception:
                # Isolate KRW/USD failures and never expose authenticated URLs or keys.
                continue
    except Exception:
        pass
    return result


def balance_lines(kis, usd, krw_toss, krw_b):
    def amount(value, currency):
        return money(value, currency) if value is not None else "조회 불가"
    return ["💰 <b>통합 잔액 · 계좌별 조회</b>",
            f"🏦 한국투자 예수금: {amount(kis.get('KRW'), 'KRW')} / {amount(kis.get('USD'), 'USD')}"
            f" · USD 주문가능 {amount(kis.get('USD_ORDERABLE'), 'USD')}",
            f"🔷 토스 조회 계좌 · 현금 주문가능금액: {amount(krw_toss, 'KRW')} / {amount(usd, 'USD')}",
            f"🪙 빗썸 사용가능 원화: {amount(krw_b, 'KRW')}",
            "ℹ️ RP 미포함",
            "⚖️ 조회 항목 기준이 달라 합산하지 않음 · 부족액은 해당 계좌에서 보충"]


def sniper_balance_lines(toss):
    """Check identity before reporting 2/3 as one account; never sum duplicated cash."""
    other = Toss(SNIPER_DIR)
    if not other.cid or not other.sec:
        return ["🔷 토스 추가 인증: 조회 설정 확인 필요"]
    if other.cid == toss.cid and other.sec == toss.sec:
        return ["ℹ️ 같은 토스 인증을 쓰는 봇이 여럿이라 금액 중복표시 생략"]
    values = {}
    for currency in ("KRW", "USD"):
        try:
            values[currency] = money(other.buying_power(currency), currency)
        except Exception:
            values[currency] = "조회 불가"
    if other.acc is not None and toss.acc is not None and str(other.acc) == str(toss.acc):
        return ["ℹ️ 동일 토스 계좌 확인 · 금액 중복표시 생략"]
    return [f"🔷 토스 추가 인증 계좌 · 현금 주문가능금액: {values['KRW']} / {values['USD']}"]


def _meritz_brief_token_cache(label, shared_token, keys_path):
    """브리핑 전용 캐시. 팬딩 P/VR6 토큰은 읽기만 하며 절대 쓰지 않는다."""
    import stat
    import tempfile
    base = Path(tempfile.gettempdir()) / f"bot-office-meritz-brief-{os.getuid()}"
    try:
        base.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = base.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise PermissionError("브리핑 전용 토큰 폴더 권한 오류")
    private = base / f"{label.lower()}_token.json"
    if private.exists() or private.is_symlink():
        state = private.lstat()
        if (not stat.S_ISREG(state.st_mode) or state.st_uid != os.getuid()
                or stat.S_IMODE(state.st_mode) & 0o077):
            raise PermissionError("브리핑 전용 토큰 파일 권한 오류")

    # 기존 팬딩 유효 토큰을 전용 캐시에 복사해서 재발급을 줄인다. 원본에는 쓰지 않는다.
    try:
        with Path(shared_token).open(encoding="utf-8") as source:
            saved = json.load(source)
            issued_at = saved.get("issued_at")
            if issued_at is None:
                issued_at = os.fstat(source.fileno()).st_mtime
        key_data = json.loads(Path(keys_path).read_text(encoding="utf-8"))
        prefix = key_data["app_key"].strip()[:6]
        exp = float(saved["exp"])
        if (not isinstance(saved.get("token"), str) or not saved["token"]
                or saved.get("key") != prefix or not math.isfinite(exp)
                or exp <= time.time() + 120):
            raise ValueError("사용 가능한 공유 토큰 없음")
        local = load(private, {})
        try:
            local_exp = float(local.get("exp", 0))
        except (TypeError, ValueError, AttributeError):
            local_exp = 0
        if exp > local_exp or (exp == local_exp and isinstance(local, dict)
                               and local.get("token") == saved["token"]
                               and local.get("issued_at") is None):
            fd, tmp = tempfile.mkstemp(prefix="token_", dir=str(base))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump({"token": saved["token"], "exp": exp, "key": prefix,
                               "issued_at": issued_at}, f)
                os.replace(tmp, private)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"[MERITZ_BRIEF] {label}: 공유 토큰 사용 불가, 계좌별 전용 캐시 사용 ({type(e).__name__})", file=sys.stderr)
    return private


def _meritz_accounts():
    """메리츠 계좌 (이름, 키 경로, 공유 토큰 경로). 계좌번호·키 내용은 적지 않는다."""
    return (
        ("P", R / "etc/bot-office/meritz.json",
         R / "var/lib/bot-office/fanding/meritz_token.json"),
        ("VR6", R / "etc/bot-office/meritz_vr6.json",
         R / "var/lib/bot-office/fanding/meritz_vr6_token.json"),
        ("SOXL", R / "etc/meritz-laoer/meritz_keys.json",
         R / "var/lib/meritz-laoer/data/meritz_token.json"),
        ("3번", R / "etc/meritz-accum/meritz_keys.json",
         R / "var/lib/meritz-dca/meritz_token.json"),
    )


def _meritz_krw_usd(label, rate_cache=None):
    """자동환전이 켜진 메리츠 계좌의 원화 예수금을 달러로 환산 (읽기 전용 · 환전 안 함).
    원화 = meritz_client.krw_cash() (GET /accounts/v1/me/deposit, data.tfam),
    환율 = meritz_client.fx_applied_rate() 의 원화→달러 매수 적용환율(tltr_aply_byrt) — 자동환전(fanding_trade.auto_fx_execute)과 같은 조회.
    환율은 rate_cache(dict)에 한 번 받아 다른 계좌에도 쓴다 (계좌마다 같은 공시 환율).
    어떤 실패든 None — 호출하는 쪽은 달러만으로 계산한다 (확인 불가로 만들지 않음). 금액·키·토큰은 찍지 않는다."""
    try:
        acc = next(a for a in _meritz_accounts() if a[0] == label)
        _, keys_path, shared_token = acc
        if not keys_path.is_file():
            return None
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import meritz_client
        m = meritz_client.Meritz(keys_path, token_cache=_meritz_brief_token_cache(label, shared_token, keys_path))
        krw = _need_number(m.krw_cash())
        if krw is None or krw < 0:
            raise ValueError("원화 값 이상")
        if krw == 0:
            return 0.0
        cache = rate_cache if isinstance(rate_cache, dict) else {}
        rate = cache.get("rate")
        if rate is None:
            rate = _need_number(m.fx_applied_rate().get("rate"))
            if rate is None or rate <= 0:
                raise ValueError("환율 값 이상")
            cache["rate"] = rate
        return math.floor(krw / rate * 100) / 100.0        # 센트 아래 버림 (보유를 크게 잡지 않음)
    except Exception as e:
        print("[MERITZ_KRW] %s: 원화 반영 안 함 — %s" % (label, type(e).__name__), file=sys.stderr, flush=True)
        return None


def _with_krw(line, krw_usd):
    """원화 환산액을 보유에 더한 줄이면 krw_usd 키로 남긴다 (렌더러는 읽지 않음 · 형식 불변)."""
    if krw_usd:
        line["krw_usd"] = round(krw_usd, 2)
    return line


def meritz_fetch():
    """메리츠 P·VR6 별도 외화잔고 조회 (읽기 전용) [MERITZ_BAL_V4].
    → [(label, by_currency dict | None, 실패 사유 | None)] · 계좌/통화 합산 금지."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    result = []
    for label, keys_path, shared_token in _meritz_accounts():
        try:
            if not keys_path.is_file():
                result.append((label, None, "계좌 키 없음"))
                continue
            import meritz_client
            private_token = _meritz_brief_token_cache(label, shared_token, keys_path)
            # 키와 토큰을 둘 다 명시한다. 인자 없는 Meritz()는 VR6에서 절대 금지.
            response = meritz_client.Meritz(keys_path, token_cache=private_token)._call(
                "GET", "/accounts/v1/me/overseas/currencies")
            rows = response.get("data")
            if not isinstance(rows, list):
                raise ValueError("외화잔고 응답 형식 오류")
            by_currency = {}
            for item in rows:
                if isinstance(item, dict):
                    cur = str(item.get("crcd", "")).strip().upper()
                    if cur in ("USD", "KRW") and cur not in by_currency:
                        by_currency[cur] = item
            result.append((label, by_currency, None))
        except Exception as e:
            # API 에러 응답에는 키·토큰 내용이 섞일 수 있어 메시지는 버리고 형식만 쓴다.
            if isinstance(e, PermissionError):
                reason = "토큰/키 접근 권한 오류"
            elif isinstance(e, ValueError):
                reason = "잔고 응답 형식 오류"
            else:
                reason = f"조회 오류 ({type(e).__name__})"
            result.append((label, None, reason))
    return result


def _vr6_reserved_rows(plan):
    """VR6 예약 전체 조회 (읽기 전용, 브리핑 전용 토큰 캐시).
    meritz_fetch()와 같은 VR6 키·토큰 패턴. 실패하면 예외를 올려
    호출자가 전액(need_usd)으로 폴백하게 한다."""
    start = str(plan.get("order_start") or plan.get("start") or "").replace("-", "")
    end = str(plan.get("end") or "").replace("-", "")
    if len(start) != 8 or len(end) != 8:
        raise ValueError("VR6 계획 기간 없음")
    keys_path = R / "etc/bot-office/meritz_vr6.json"
    shared_token = R / "var/lib/bot-office/fanding/meritz_vr6_token.json"
    if not keys_path.is_file():
        raise FileNotFoundError("VR6 계좌 키 없음")
    import meritz_client
    private_token = _meritz_brief_token_cache("VR6", shared_token, keys_path)
    return meritz_client.Meritz(keys_path, token_cache=private_token).reserved_rows(start, end)


def _meritz_amount(by_currency, cur, field):
    try:
        return balance_value(by_currency[cur][field])
    except (KeyError, ValueError, TypeError, OverflowError):
        return None


def meritz_lines(fetched=None):
    """💰 잔액 메뉴용 표시 (문구는 v1.1.5 그대로). USD 추정(estm_frcr_amt)과 예수금(frcr_amt) 모두 표시."""
    result = []
    for label, by_currency, reason in (meritz_fetch() if fetched is None else fetched):
        prefix = f"🏛 메리츠 {label}"
        if by_currency is None:
            result.append(f"{prefix} | 조회 불가 ({html.escape(reason[:80])})")
            continue

        def amount(cur, field):
            v = _meritz_amount(by_currency, cur, field)
            return money(v, cur) if v is not None else "조회 불가"

        estimated, deposited = amount("USD", "estm_frcr_amt"), amount("USD", "frcr_amt")
        result.append(f"{prefix} | 추정 예수금 USD {estimated} (앱 기준) · 예수금 {deposited}")
        if "KRW" in by_currency:
            result.append(f"   ↳ KRW {amount('KRW', 'frcr_amt')}")
    return result


def toss_account_lines():
    toss = Toss()
    values = {}
    for cur in ("USD", "KRW"):
        try:
            values[cur] = money(toss.buying_power(cur), cur)
        except Exception:
            values[cur] = "조회 불가"
    return [f"🔷 토스 | USD {values['USD']} · KRW {values['KRW']}"]


def section_balances(now=None, which="all"):
    """계좌별 현금 잔액만 표시. 시간·주문 필요액·추가 안내는 출력하지 않는다."""
    names = {"kis": "한국투자", "toss": "토스", "meritz": "메리츠", "bithumb": "빗썸", "all": "전체"}
    which = which if which in names else "all"
    out = ["💰 <b>통합 잔액</b>" if which == "all" else f"💰 <b>잔액 · {names[which]}</b>"]

    if which in ("toss", "all"):
        out.extend(toss_account_lines())

    if which in ("meritz", "all"):
        out.extend(meritz_lines())

    if which in ("kis", "all"):
        try:
            kis = kis_balances()
        except Exception:
            kis = {"KRW": None, "USD": None, "USD_ORDERABLE": None}
        usd = money(kis.get("USD"), "USD") if kis.get("USD") is not None else "조회 불가"
        orderable = money(kis.get("USD_ORDERABLE"), "USD") if kis.get("USD_ORDERABLE") is not None else "조회 불가"
        krw = money(kis.get("KRW"), "KRW") if kis.get("KRW") is not None else "조회 불가"
        out.append(f"🏦 한국투자 | USD 예수금 {usd} · 주문가능 {orderable} · KRW 예수금 {krw}")

    if which in ("bithumb", "all"):
        try:
            krw = money(balance_value(bithumb_accounts().get("KRW", {}).get("balance")), "KRW")
        except Exception:
            krw = "조회 불가"
        # 빗썸 현금 계정은 KRW 기준이며 USD 현금 잔액은 제공하지 않는다.
        out.append(f"🪙 빗썸 | USD — · KRW {krw}")

    return "\n".join(out)


def next_weekday(d):
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def us_session(now_est, end_hm="15:50"):
    d = now_est.date() if now_est.strftime("%H:%M") <= end_hm else now_est.date() + timedelta(days=1)
    return next_weekday(d)


def kr_session(now_kst):
    d = now_kst.date() if now_kst.strftime("%H:%M") <= "15:00" else now_kst.date() + timedelta(days=1)
    return next_weekday(d)


# ------------------------------------------------------------------ 브리핑 구성
def section_market():
    m = load(MARKET, {})
    items, total = m.get("items") or [], m.get("total")
    if total is None:
        return ["📊 <b>시장분석실</b>", "▫️ 점수 미입력 · 사무실 시장분석실에서 금리·물가·시장심리 점수를 넣어 주세요"], None
    sig = json.dumps([total, [[x.get("name"), x.get("score")] for x in items if isinstance(x, dict)]], ensure_ascii=False)
    if load(SEEN, {}).get("market") == sig:
        return ["📊 <b>시장분석실</b> · 변동 없음"], total
    _NEW_SEEN["market"] = sig
    tag = "🟢 우호" if total >= 70 else ("🟡 중립" if total >= 40 else "🔴 주의")
    parts = " · ".join(f"{html.escape(str(x.get('name')))} {x.get('score')}" for x in items if isinstance(x, dict))
    hist = [h for h in (m.get("history") or []) if isinstance(h, dict) and h.get("total") is not None]
    diff = ""
    if len(hist) >= 2:
        d = float(hist[-1]["total"]) - float(hist[-2]["total"])
        diff = f" (직전 대비 {d:+.1f})" if abs(d) >= 0.05 else " (직전과 같음)"
    lines = ["📊 <b>시장분석실</b>", f"📈 종합 <b>{total:.1f}점</b> / 100 {tag}{diff}", f"🧮 {parts}"]
    try:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(m["updated_at"])
        if age > timedelta(days=3):
            lines.append(f"▫️ ⏰ 마지막 입력 {age.days}일 전 · 점수 갱신 권장")
    except (KeyError, ValueError, TypeError):
        pass
    return lines, float(total)


def num(value, default=0.0):
    try:
        v = float(str(value).replace(",", ""))
        return v if math.isfinite(v) else default
    except (TypeError, ValueError):
        return default


def sniper_ledger():
    """toss_sniper 실전 원장(JSON) 중 v6.0 항목(free_cash_usd/initial_seed_usd)이 있는 가장 최근 파일. 모의(SIM) 원장은 제외한다."""
    best = None
    try:
        files = [f for f in SNIPER_DIR.glob("*.json") if "ledger" in f.name.lower() and "sim" not in f.name.lower()]
    except OSError:
        files = []
    for f in files:
        data = load(f, {})
        if isinstance(data, dict) and isinstance(data.get("SOXL"), dict):   # 현 장부 형식 {"SOXL": {...}}
            data = data["SOXL"]
        if isinstance(data, dict) and ("free_cash_usd" in data or "initial_seed_usd" in data):
            try:
                mt = f.stat().st_mtime
            except OSError:
                mt = 0
            if best is None or mt > best[0]:
                best = (mt, f, data)
    return (best[1], best[2]) if best else (None, {})


# ------------------------------------------------------------------ 2번 스나이퍼 다음 1회 (v2.0.0 매매법 · 원장 읽기 전용)
# 사무실 v1.1.5 (2026-11-03): main toss_sniper v2.0.0(원작 d7b3a66) 식을 그대로 옮김. 원장 파일은 읽기만 한다.
#  · 순수 코어 자산 = max(기준시드, 가용현금 + 본·서브 투입원가 − 예비수혈금)  (sniper_plugin 매수 게이트의 core_equity · 사무실 v1.2.7: 골든/지하층 제외)
#  · 본 1회분 = quant_engine.compute_golden8_quota_qty (8% · Case 67 이중 캡핑) / 서브 1회분 = compute_sub4_quota_qty (4%)
#  · 매수 주수 = quant_engine.resolve_affordable_buy_qty (예산 상한 → 현금 → 매수가×(1+왕복 수수료))
#  · 왕복 수수료 = quant_engine.resolve_effective_round_trip_fee_rate_pct (원장 round_trip_fee_rate_pct → us_commission_rate×200 → 상수)
#  · 30% 가드·예비수혈 = quant_engine.evaluate_guard30_and_reserve_injection (최대 MAX_RESERVE_PORTIONS회분)
#  · 와이드 단차 = quant_engine.get_golden8_prog_thresholds (회차 = max(보유 회차, cycle_ratchet_max_lots))
#  · 1층 공석 재장전 = quant_engine.evaluate_l2_only_hybrid_reentry_signal (±1%, 2층 단가 이하만 · Case 73·84)
#  · 서브 가용 유휴현금 = quant_engine.compute_sub_grid_available_idle_cash (본 0.5회분 보호예수 차감)
#  · 토스 매수가능금액 0.2% 안전버퍼 = sniper_plugin (raw_bp × 0.998)
# 필요 달러는 '주수 × 매수가'(수수료·버퍼 포함 보유액 기준). 예비수혈은 새 돈이 아니라 계좌 달러 용도 전환이라 더하지 않는다.
SNIPER_BP_BUFFER_PCT = 0.2
SNIPER_CONST_FALLBACK = {   # main 2026-11-03 toss_sniper v2.0.0 값 (toss_api.py · quant_engine.py) · 사무실 v1.3.3: v2.3.0 무제한 시멘트추가 → MAX_RESERVE_PORTIONS 999999
    "ROUND_TRIP_FEE_RATE_PCT": 0.14, "PORTION_RATIO_LOCKED": 0.08, "SUB_PORTION_RATIO_4PCT": 0.04,
    "SUB_RESERVE_MAIN_PORTIONS": 0.5, "SUB_FROZEN_DAYS_TRIGGER": 5, "SUB_MAX_TOTAL_LOTS_4": 4,
    "MAX_RESERVE_PORTIONS": 999999, "MIN_DIP_BUDGET_RATIO": 0.30, "MIN_DIP_VS_L1_RATIO": 0.30,
    "DEFAULT_INITIAL_SEED_USD": 10000.0, "REENTRY_PULLBACK_DROP_PCT": -1.0, "REENTRY_BREAKOUT_RISE_PCT": 1.0,
}


def sniper_constants():
    """toss_sniper/toss_api.py · quant_engine.py 상수를 실행하지 않고 글자로만 읽는다 → (값, 안내). 못 읽은 값은 main 기준값 + 안내."""
    import ast
    vals = {}
    for fname in ("toss_api.py", "quant_engine.py"):
        try:
            body = ast.parse((SNIPER_DIR / fname).read_text(encoding="utf-8")).body
        except (OSError, SyntaxError, ValueError):
            body = []
        for node in body:
            tgt = node.target if isinstance(node, ast.AnnAssign) else (
                node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else None)
            if (isinstance(tgt, ast.Name) and tgt.id in SNIPER_CONST_FALLBACK and tgt.id not in vals
                    and node.value is not None):
                try:
                    v = ast.literal_eval(node.value)
                except (ValueError, TypeError, SyntaxError):
                    continue
                want = SNIPER_CONST_FALLBACK[tgt.id]
                if isinstance(want, str) and isinstance(v, str):
                    vals[tgt.id] = v
                elif not isinstance(want, str) and isinstance(v, (int, float)) and not isinstance(v, bool):
                    vals[tgt.id] = float(v)
    missing = [k for k in SNIPER_CONST_FALLBACK if k not in vals]
    note = "" if not missing else f"스나이퍼 상수 {len(missing)}개 확인 실패 → main 기준값 사용"
    return {k: vals.get(k, v) for k, v in SNIPER_CONST_FALLBACK.items()}, note


def _int(value):
    """toss_api.safe_int 과 같음: 정수 근처면 반올림, 아니면 내림"""
    f = num(value)
    return int(round(f)) if abs(f - round(f)) < 1e-6 else int(math.floor(f))


def _cents_floor(p):
    return math.floor((p + 1e-9) * 100.0) / 100.0


# 사무실 v1.3.3 · Case 91: = quant_engine.is_simple_income_mode (단리 표기). 서브 단리는 SIMPLE_04PCT.
SNIPER_SIMPLE_MODES = ("SIMPLE_08PCT", "FIXED_800", "SIMPLE", "INCOME", "SIMPLE_04PCT")


def sniper_is_simple(led):
    """원장 portion_mode 가 단리(인출형)인지. 필드가 없으면(구 원장) 복리로 취급."""
    return isinstance(led, dict) and str(led.get("portion_mode") or "COMP_08PCT").upper().strip() in SNIPER_SIMPLE_MODES


def golden8_target_qty(anchor_price, equity, seed, mode, exec_price, ratio):
    """= quant_engine.compute_golden8_quota_qty → (목표 주수, 1회분 예산). equity 에는 순수 코어 자산을 넣는다.
    COMP_08PCT/SUB_04PCT(복리): 예산 = max(기준시드, 코어 자산) × 비율 / 단리(SIMPLE_08PCT·SIMPLE_04PCT·FIXED_800): 예산 = 기준시드 × 비율"""
    seed = max(100.0, seed)
    budget = round((seed if mode in SNIPER_SIMPLE_MODES else max(seed, equity)) * ratio, 4)
    qty = max(1, int(math.floor((budget + 1e-9) / max(0.01, anchor_price))))
    if exec_price is not None and exec_price > 0:   # Case 67: 실제 매수가 기준 예산 상한 주수로 한 번 더 캡핑
        qty = min(max(1, int(math.floor((budget + 1e-9) / max(0.01, exec_price)))), qty)
    return qty, budget


def affordable_buy_qty(target_qty, price, free_cash, broker_bp, budget, fee_pct):
    """= quant_engine.resolve_affordable_buy_qty → (매수 주수, 주수 × 매수가). 수수료 포함 1주 값보다 현금이 적으면 0주."""
    qty = max(0, int(target_qty))
    if qty <= 0 or price <= 0:
        return 0, 0.0
    if budget is not None and budget > 0:
        qty = min(max(1, int(math.floor((budget + 1e-9) / price))), qty)
    cash = max(0.0, free_cash)
    if broker_bp is not None and broker_bp >= 0:
        cash = min(cash, broker_bp)
    unit = price * (1.0 + fee_pct / 100.0)
    if cash < unit:
        return 0, 0.0
    qty = max(0, min(qty, int(math.floor((cash + 1e-9) / unit))))
    return qty, (round(qty * price, 4) if qty > 0 else 0.0)


def _drop_pct(lots, ratchet):
    """= quant_engine.get_golden8_prog_thresholds (WIDE_RUNWAY): 회차 = max(1, 보유 회차, 사이클 최고 회차)"""
    n = max(1, lots, max(0, ratchet))
    return -1.0 if n <= 4 else (-2.0 if n <= 8 else (-3.5 if n <= 10 else -5.5))


def _sniper_buckets(raw):
    """= quant_engine.StratumBucket.from_dict (순수 원가: 단가 = 실제 원가 ÷ 주수). 앞쪽(0번)이 1층.
    upper = quant_engine.is_upper_grid_tier (본 2~7층 · 서브 2~3층 · 합병층)"""
    out = []
    for b in raw if isinstance(raw, list) else []:
        if not isinstance(b, dict) or _int(b.get("qty")) <= 0:
            continue
        q = _int(b.get("qty"))
        p = num(b.get("book_price"), num(b.get("buy_price"), 0.0))
        cost = num(b.get("actual_cost_usd"), num(b.get("book_invested_usd"), q * max(0.0, p)))
        if cost <= 0 and p > 0:
            cost = q * p
        if cost <= 0:
            continue
        cost, tag = round(cost, 4), str(b.get("lot_type") or "QUOTA_L1").upper().strip()
        upper = (tag in ("MERGED_UPPER", "SUB_MERGED") or (tag.startswith("GRID_L") and tag != "GRID_L1")
                 or (tag.startswith("SUB_L") and tag != "SUB_L1"))
        out.append({"qty": q, "cost": cost, "price": round(cost / q, 4), "lots": max(1, _int(b.get("lot_count"))),
                    "upper": upper})
    return out


def sniper_fee(led, consts):
    """= quant_engine.resolve_effective_round_trip_fee_rate_pct(state_dict=원장) → 왕복 수수료(%)"""
    rt = num(led.get("round_trip_fee_rate_pct"))
    if 0.0 < rt <= 2.0:
        return round(rt, 4)
    one = num(led.get("us_commission_rate"))
    if 0.0 < one <= 0.01:
        return round(one * 200.0, 4)
    return consts["ROUND_TRIP_FEE_RATE_PCT"]


def sniper_core(led, consts):
    """원장에서 공통 값: 기준시드·가용현금·수혈금·본/서브 층·순수 코어 자산·수수료 (지하층은 참고값만 · 계산 제외)"""
    seed = max(100.0, num(led.get("initial_seed_usd"), consts["DEFAULT_INITIAL_SEED_USD"]))
    free = max(0.0, num(led.get("free_cash_usd")))
    inj = max(0.0, num(led.get("injected_reserve_usd")))
    main_b, sub_b = _sniper_buckets(led.get("buckets")), _sniper_buckets(led.get("sub_buckets"))
    invested = sum(b["cost"] for b in main_b) + sum(b["cost"] for b in sub_b)   # 사무실 v1.2.7: 골든/지하층 원가 제외
    core = max(seed, free + invested - inj)   # sniper_plugin.execute_seed_protected_buy_gate_plugin 의 core_equity
    return {"seed": seed, "free": free, "inj": inj, "main": main_b, "sub": sub_b,
            "core": round(core, 4), "fee": sniper_fee(led, consts),
            "used_res": max(0, _int(led.get("used_reserve_portions_cnt")))}


def _need_with_buffer(qty, price, fee):
    """스나이퍼가 이 주수를 사려면: 매수가능금액 × (1 − 0.2%) ≥ 주수 × 매수가 × (1 + 왕복 수수료)
    (+0.0001: 버퍼 적용 금액을 소수 4자리로 반올림하는 만큼 — 1센트 경계에서 1주 모자라는 것 방지)"""
    need = (qty * price * (1.0 + fee / 100.0) + 0.0001) / (1.0 - SNIPER_BP_BUFFER_PCT / 100.0)
    return math.ceil(need * 100.0 - 1e-6) / 100.0


def _guard30(free, price, budget, fee, l1_cost, is_dip, used_res, consts):
    """= quant_engine.evaluate_guard30_and_reserve_injection (장부 현금만 보는 부분)
    → ('normal'|'reserve'|'deposit', 최소 필요 현금, 수혈 회분, 수혈 금액). 실제 수혈은 토스 여유 달러가 있을 때만 일어난다."""
    unit = price * (1.0 + fee / 100.0)
    min_req = max(unit, budget * consts["MIN_DIP_BUDGET_RATIO"])
    if is_dip:
        min_req = max(min_req, l1_cost * consts["MIN_DIP_VS_L1_RATIO"])
    if free >= min_req:
        return "normal", min_req, 0, 0.0
    portions = max(1, int(math.ceil((min_req - free - 1e-9) / max(0.01, budget))))
    if int(consts["MAX_RESERVE_PORTIONS"]) - used_res >= portions:
        return "reserve", min_req, portions, round(portions * budget, 4)
    return "deposit", min_req, portions, 0.0


def sniper_next_buy(led, live_price, consts):
    """2번 스나이퍼 본 그리드 '다음 1회' 매수 계산. led = 원장 SOXL dict(읽기만), live_price = SOXL 현재가(실패면 None).
    state: ok | no_cash | deposit_wait(수혈 한도 소진 → 입금 대기) | off | pending | unavailable
    ok 에 guard='reserve' 면 장부 현금이 30% 가드 미만이라 계좌 여유 달러에서 수혈받아 산다 (필요액에 수혈을 따로 더하지 않음).
    갈래가 조건부(재장전·추매)면 조건이 맞는 순간의 가격으로 계산하고, 두 갈래가 가능하면 큰 쪽을 쓴다."""
    if not isinstance(led, dict) or not led:
        return {"state": "unavailable", "why": "원장(JSON) 없음"}
    if not bool(led.get("is_active", True)):
        return {"state": "off"}
    if "initial_seed_usd" not in led or "free_cash_usd" not in led:
        return {"state": "unavailable", "why": "원장에 기준시드·가용현금 없음"}
    c = sniper_core(led, consts)
    ratio, fee, free, buckets = consts["PORTION_RATIO_LOCKED"], c["fee"], c["free"], c["main"]
    # 사무실 v1.3.3 · Case 91: 단리면 SIMPLE_08PCT(초기 시드 고정), 아니면(없음 포함) COMP_08PCT(기존 공식)
    simple = sniper_is_simple(led)
    mode = "SIMPLE_08PCT" if simple else "COMP_08PCT"
    base = {"free": round(free, 2), "fee": fee, "core": c["core"], "seed": c["seed"], "simple": simple,
            "inj": c["inj"], "used_res": c["used_res"], "note": ""}
    if str(led.get("buy_order_id") or "").strip():   # 이미 낸 주문이 '다음 1회' (따로 또 세지 않음)
        q, p = max(1, _int(led.get("ordered_qty"))), num(led.get("buy_price"))
        tag = str(led.get("pending_lot_type") or "").upper()
        return dict(base, state="pending", qty=q, price=p, order_usd=round(q * p, 2), sub=tag.startswith("SUB_"))
    live = _cents_floor(live_price) if live_price and live_price > 0 else None
    anchor = num(led.get("anchor_price"))
    pull_pct, brk_pct = consts["REENTRY_PULLBACK_DROP_PCT"], consts["REENTRY_BREAKOUT_RISE_PCT"]
    is_dip, l1_cost, topup = False, 0.0, None
    if not buckets:   # 분기 A: 0주 → 현재가 지정가 첫 1층 (15:30~16:00 ET 엔 새 사이클 진입 안 함)
        if live is None:
            return dict(base, state="unavailable", why="SOXL 현재가 조회 불가")
        branch, cond = "첫 1층 진입", f"0주 → 현재가 ${live:,.2f} 지정가"
        cands = [(max(0.01, live), anchor if anchor > 0 else max(0.01, live))]
    elif buckets[0]["upper"]:   # 분기 B-1: 1층 공석 → 기준가 ±1% (현재가 ≤ 상단 최저 단가일 때만 · 돌파는 15:30 이후 제외)
        ceil_p = min(b["price"] for b in buckets)
        ref = round(anchor if anchor > 0 else ceil_p, 4)
        pull = round(ref * (1.0 + pull_pct / 100.0), 2)
        brk = round(ref * (1.0 + brk_pct / 100.0), 2)
        branch = "1층 재장전"
        chg = (live_price - ref) / ref * 100.0 if live is not None and ref > 0 else 0.0
        if live is not None and live <= ceil_p + 1e-6 and (chg <= pull_pct or chg >= brk_pct):
            cands, cond = [(max(0.01, live), ref)], f"현재가 ${live:,.2f}가 이미 조건 충족 ({chg:+.2f}%)"
        else:
            cands = [(pull, ref)] + ([(brk, ref)] if brk <= ceil_p + 1e-6 else [])
            cond = (f"조건부: ${pull:,.2f} 이하" + (f" 또는 ${brk:,.2f} 이상" if brk <= ceil_p + 1e-6 else "")
                    + f" (상단 최저 단가 ${ceil_p:,.2f} 이하만 · 돌파는 15:30~16:00 ET 제외)")
    else:
        l1 = buckets[0]
        l1_target = max(l1["qty"], _int(led.get("l1_target_quota_qty")))
        if l1_target > l1["qty"]:   # 분기 B-0: 1층 미체결 잔량 보충 (1층 단가 재도래 때 · 수혈 없음)
            rem, l1p = l1_target - l1["qty"], round(l1["price"], 2)
            px = max(0.01, min(live, l1p)) if live is not None and live <= l1p + 1e-6 else l1p
            topup = {"rem": rem, "budget": round(rem * l1p, 4)}
            branch, cond = "1층 잔량 보충", f"조건부: 1층 단가 ${l1p:,.2f} 이하 재도래 (잔량 {rem}주)"
            cands = [(px, l1p)]
        else:   # 분기 B-2: 활성 1층 → 기억저가 대비 4단 와이드 신저가 추매 (지정가 = min(현재가, 조건가))
            lots = sum(b["lots"] for b in buckets)
            ratchet = max(lots, _int(led.get("cycle_ratchet_max_lots")))
            drop = _drop_pct(lots, ratchet)
            a = num(led.get("anchor_price"), l1["price"])
            ref = min([x for x in (l1["price"], a, num(led.get("cycle_min_buy_price"))) if x > 0] or [l1["price"]])
            trig = _cents_floor(ref * (1.0 + drop / 100.0))
            branch, is_dip, l1_cost = "신저가 추매", True, l1["cost"]
            chg = (live_price - ref) / ref * 100.0 if live is not None and ref > 0 else 0.0
            if live is not None and chg <= drop:
                cands, cond = [(max(0.01, min(live, trig)), ref)], f"현재가 ${live:,.2f}가 이미 조건 충족 ({chg:+.2f}%)"
            else:
                cands = [(max(0.01, trig), ref)]
                cond = (f"조건부: ${trig:,.2f} 이하 (기억저가 ${ref:,.2f}의 {drop:.1f}% · 회차 {lots}"
                        + (f" · 사이클 최고 {ratchet}회차 잠금" if ratchet > lots else "") + ")")
    best = None
    for px, ref_p in cands:
        if topup:
            tq, budget, guard = topup["rem"], topup["budget"], ("normal", 0.0, 0, 0.0)
        else:
            tq, budget = golden8_target_qty(ref_p, c["core"], c["seed"], mode, px, ratio)
            guard = _guard30(free, px, budget, fee, l1_cost, is_dip, c["used_res"], consts)
        cash = free + guard[3] if guard[0] == "reserve" else free   # 수혈되면 장부 현금이 그만큼 늘어난 뒤 주수 계산
        q, spent = affordable_buy_qty(tq, px, cash, None, budget, fee)
        cur = {"qty": q, "price": px, "anchor": ref_p, "budget": budget, "target": tq, "order_usd": round(spent, 2),
               "guard": guard[0], "min_req": round(guard[1], 2), "inj_portions": guard[2], "inj_usd": round(guard[3], 2),
               "cash_used": round(cash, 2)}
        if best is None or (cur["order_usd"], px) > (best["order_usd"], best["price"]):
            best = cur
    res = dict(base, branch=branch, cond=cond, **best)
    if best["guard"] == "deposit":
        return dict(res, state="deposit_wait")
    if best["qty"] <= 0:
        return dict(res, state="no_cash", unit=round(best["price"] * (1.0 + fee / 100.0), 2))
    return dict(res, state="ok", need_usd=_need_with_buffer(best["qty"], best["price"], fee))


def sniper_sub_next_buy(led, live_price, consts):
    """2번 서브 그리드 '다음 1회' (= sniper_plugin._execute_sub_grid_buy_engine_plugin, 원장 읽기 전용).
    state: ok | target_no(대상 아님 — why 에 코드 조건) | no_cash(유휴현금 부족) | unavailable.
    서브는 예비수혈·입금 알림을 쓰지 않고 '본 0.5회분 보호예수를 뺀 유휴 현금' 안에서만 산다."""
    if not isinstance(led, dict) or not led or "free_cash_usd" not in led:
        return {"state": "unavailable", "why": "원장 없음"}
    if not bool(led.get("is_active", True)):
        return {"state": "target_no", "why": "가동 OFF"}
    if str(led.get("buy_order_id") or "").strip() or str(led.get("sell_order_id") or "").strip():
        return {"state": "target_no", "why": "본·서브 미체결 주문 진행 중"}
    c = sniper_core(led, consts)
    if not c["main"]:
        return {"state": "target_no", "why": "본 그리드 0주 (서브는 본 그리드 보유 중에만)"}
    frozen = max(0, _int(led.get("main_consec_frozen_days")))
    need_days = int(consts["SUB_FROZEN_DAYS_TRIGGER"])
    sub = c["sub"]
    if not sub and frozen < need_days:
        return {"state": "target_no", "why": f"본 그리드 무매매 {frozen}일 < {need_days}일"}
    lots = sum(b["lots"] for b in sub)
    cap = max(1, _int(led.get("sub_max_total_lots")) or int(consts["SUB_MAX_TOTAL_LOTS_4"]))
    fee = c["fee"]
    # = compute_sub_grid_available_idle_cash (코어 자산 하한 DEFAULT_INITIAL_SEED_USD · 본 1회분 × 0.5 보호예수)
    c_eq = max(consts["DEFAULT_INITIAL_SEED_USD"], c["core"])
    simple = sniper_is_simple(led)   # 사무실 v1.3.3 · Case 91: 단리면 보호예수 기준도 초기 시드
    base_eq = c["seed"] if simple else c_eq
    reserved = round(round(base_eq * consts["PORTION_RATIO_LOCKED"], 4) * consts["SUB_RESERVE_MAIN_PORTIONS"], 4)
    idle = round(max(0.0, c["free"] - reserved), 4)
    base = {"free": round(c["free"], 2), "fee": fee, "reserved": round(reserved, 2), "idle": round(idle, 2),
            "lots": lots, "cap": cap}
    live = _cents_floor(live_price) if live_price and live_price > 0 else None
    sub_anchor = num(led.get("sub_anchor_price"))
    pull_pct, brk_pct = consts["REENTRY_PULLBACK_DROP_PCT"], consts["REENTRY_BREAKOUT_RISE_PCT"]
    topup = None
    if not sub:   # S-A: 서브 0주 → 현재가 지정가 서브 1층 (15:30~16:00 ET 제외)
        if live is None:
            return dict(base, state="unavailable", why="SOXL 현재가 조회 불가")
        branch, cond = "서브 첫 1층", f"본 무매매 {frozen}일 → 현재가 ${live:,.2f} 지정가"
        cands = [(max(0.01, live), sub_anchor if sub_anchor > 0 else max(0.01, live))]
    elif sub[0]["upper"]:   # S-B1: 서브 1층 공석 → ±1% 재장전
        if lots >= cap:
            return dict(base, state="target_no", why=f"서브 상한 {cap}회분 도달")
        ceil_p = min(b["price"] for b in sub)
        ref = round(sub_anchor if sub_anchor > 0 else ceil_p, 4)
        pull, brk = round(ref * (1.0 + pull_pct / 100.0), 2), round(ref * (1.0 + brk_pct / 100.0), 2)
        branch = "서브 1층 재장전"
        cands = [(pull, ref)] + ([(brk, ref)] if brk <= ceil_p + 1e-6 else [])
        cond = f"조건부: ${pull:,.2f} 이하" + (f" 또는 ${brk:,.2f} 이상" if brk <= ceil_p + 1e-6 else "")
    else:
        l1 = sub[0]
        tgt = max(l1["qty"], _int(led.get("sub_l1_target_quota_qty")))
        if tgt > l1["qty"]:   # S-B0: 서브 1층 잔량 보충
            rem, l1p = tgt - l1["qty"], round(l1["price"], 2)
            topup = {"rem": rem, "budget": round(rem * l1p, 4)}
            branch, cond = "서브 1층 잔량 보충", f"조건부: 서브 1층 단가 ${l1p:,.2f} 이하 (잔량 {rem}주)"
            cands = [(l1p, l1p)]
        else:   # S-B2: 서브 활성 1층 → 와이드 신저가 (서브 회차·서브 최고 회차)
            if lots >= cap:
                return dict(base, state="target_no", why=f"서브 상한 {cap}회분 도달")
            ratchet = max(lots, _int(led.get("sub_ratchet_max_lots")))
            drop = _drop_pct(lots, ratchet)
            a = num(led.get("sub_anchor_price"), l1["price"])
            ref = min([x for x in (l1["price"], a, num(led.get("sub_cycle_min_buy_price"))) if x > 0] or [l1["price"]])
            trig = _cents_floor(ref * (1.0 + drop / 100.0))
            branch, cond = "서브 신저가 추매", f"조건부: ${trig:,.2f} 이하 (서브 기억저가 ${ref:,.2f}의 {drop:.1f}%)"
            if live is not None and live <= trig:
                cands = [(max(0.01, min(live, trig)), ref)]
            else:
                cands = [(max(0.01, trig), ref)]
    best = None
    for px, ref_p in cands:
        if topup:
            tq, budget = topup["rem"], topup["budget"]
        else:   # = compute_sub4_quota_qty (4% · Case 67 이중 캡핑)
            tq, budget = golden8_target_qty(ref_p, c["core"], c["seed"], "SIMPLE_04PCT" if simple else "SUB_04PCT", px, consts["SUB_PORTION_RATIO_4PCT"])
        min_req = max(px * (1.0 + fee / 100.0), budget * consts["MIN_DIP_BUDGET_RATIO"])
        q, spent = affordable_buy_qty(tq, px, idle, idle, budget, fee) if idle >= min_req or topup else (0, 0.0)
        cur = {"qty": q, "price": px, "budget": budget, "target": tq, "order_usd": round(spent, 2), "min_req": round(min_req, 2)}
        if best is None or (cur["order_usd"], px) > (best["order_usd"], best["price"]):
            best = cur
    res = dict(base, branch=branch, cond=cond, **best)
    if best["qty"] <= 0:
        return dict(res, state="no_cash")
    return dict(res, state="ok", need_usd=_need_with_buffer(best["qty"], best["price"], fee))


def sniper_qty_with_bp(sn, usd):
    """지금 토스 매수가능금액(usd)으로 스나이퍼가 실제 살 주수 (sniper_plugin 과 같이 0.2% 버퍼 적용)"""
    bp = round(max(0.0, usd) * (1.0 - SNIPER_BP_BUFFER_PCT / 100.0), 4)
    cash = sn.get("cash_used", sn["free"])
    return affordable_buy_qty(sn["target"], sn["price"], cash, bp, sn["budget"], sn["fee"])[0]


def sniper_plan():
    """(호환용 — 지금 브리핑 build() 는 쓰지 않는 section_money 전용) → (다음 1회 필요, 장부 가용현금까지, 상세 줄).
    계산은 sniper_next_buy() 와 같다. 계산 못 하면 0이 아니라 '합산 제외'라고 줄에 적는다."""
    _, led = sniper_ledger()
    consts, _ = sniper_constants()
    try:
        live = Toss().price("SOXL")
    except Exception:
        live = None
    sn = sniper_next_buy(led, live, consts)
    if sn["state"] != "ok":
        return 0.0, 0.0, [f"↳ 2번 다음 1회 계산 안 됨({html.escape(str(sn.get('why') or sn['state']))}) → 합산 제외"]
    return sn["need_usd"], max(sn["need_usd"], sn["free"]), [
        f"↳ {sn['branch']} {sn['qty']}주 × ${sn['price']:,.2f} = ${sn['order_usd']:,.2f} ({sn['cond']})"]


SEEN = R / "var/lib/bot-office/briefing-calendar/seen.json"
_NEW_SEEN = {}


def section_money(now):
    """필요 달러/원화 계산. (lines, 조언 목록)"""
    now_kst, now_est = now.astimezone(KST), now.astimezone(EST)
    lines, tips = [], []
    toss, toss_err = Toss(), ""

    sn_min, sn_max, sn_lines = sniper_plan()
    pre_day = next_weekday(now_est.date() if now_est.strftime("%H:%M") <= "09:29" else now_est.date() + timedelta(days=1))

    try:
        usd = toss.buying_power("USD")
    except Exception as e:
        usd, toss_err = None, toss_err or str(e)[:80]
    try:
        krw_toss = toss.buying_power("KRW")
    except Exception as e:
        krw_toss, toss_err = None, toss_err or str(e)[:80]

    need_min, need_max = sn_min, sn_max
    lines.append("💵 <b>토스 달러 (미국장)</b>")
    lines.append(f"🎯 2번 스나이퍼 {pre_day.strftime('%m/%d')} 프리장 (SOXL)")
    lines += sn_lines
    lines.append(f"🧾 필요 합계: 1회분만 <b>${need_min:,.2f}</b> · 장부 전액까지 <b>${need_max:,.2f}</b>")
    if usd is None:
        lines.append("💵 보유 달러: 조회 실패")
    else:
        lines.append(f"💵 보유 달러: ${usd:,.2f}")
        if usd < need_min:
            lines.append(f"🚨 <b>${need_min - usd:,.2f} 부족</b> (1회분도 모자람)")
            tips.append(f"환전 필요: 최소 ${need_min - usd:,.0f} · 최대 매수까지 ${need_max - usd:,.0f}")
        elif usd < need_max:
            lines.append(f"⚠️ 장부 가용현금 전액까지는 <b>${need_max - usd:,.2f} 부족</b> (1회분은 충분)")
            tips.append(f"스나이퍼 추가 매수까지 하려면 ${need_max - usd:,.0f} 환전 권장")
        else:
            lines.append("✅ 장부 전액까지 충분")

    lines.append("")
    lines.append("🇰🇷 <b>원화</b>")
    # 4번 빗썸: 오늘(또는 내일) 19:00 정기매수
    bcfg = load(BITHUMB_DIR / "bot_config.json", {})
    bst = load(BITHUMB_DIR / "bot_state.json", {})
    buy_h = int(bcfg.get("buy_hour", 19))
    b_day = now_kst.date()   # 빗썸은 매일(주말 포함) buy_hour 이후 자정 전까지 매수
    done_map = bst.get("last_action_date") or {}
    try:
        accs, berr = bithumb_accounts(), ""
    except Exception as e:
        accs, berr = None, str(e)[:80]
    b_need, b_det = 0.0, []
    if bcfg.get("power", True):
        for coin, base in (bcfg.get("coins") or {}).items():
            try:
                base = float(base)
            except (TypeError, ValueError):
                continue
            if base <= 0:
                continue
            if done_map.get(coin) == b_day.isoformat():
                b_det.append(f"{coin} ✅완료"); continue
            half = False
            if accs:
                a = accs.get(coin, {})
                bal, avg = float(a.get("balance") or 0), float(a.get("avg_buy_price") or 0)
                try:
                    cur = bithumb_price(coin)
                except Exception:
                    cur = 0.0
                half = bal > 0 and avg > 0 and cur > 0 and (cur / avg - 1) * 100 >= 1.0
            amt = max(5000, int(base / 2) if half else base)
            b_need += amt; b_det.append(f"{coin} {amt:,.0f}원{'(½)' if half else ''}")
    try:
        krw_b = balance_value((accs or {}).get("KRW", {}).get("balance"))
    except (TypeError, ValueError):
        krw_b = None
    when = "오늘" if b_day == now_kst.date() else "내일"
    lines.append("")
    lines.append("🪙 <b>빗썸 (원화)</b>")
    lines.append(f"🔁 4번 빗썸 {when} {buy_h:02d}:00: {b_need:,.0f}원" + (f" [{', '.join(b_det)}]" if b_det else " (예정 없음)")
                 + (f" / 빗썸 원화 {krw_b:,.0f}원" if krw_b is not None else f" / 잔고 조회 실패"))
    if krw_b is not None and krw_b < b_need:
        tips.append(f"빗썸 원화 {b_need - krw_b:,.0f}원 입금 필요 ({when} {buy_h:02d}:00 전)")
    errs = [e for e in (toss_err and f"토스 {toss_err}", berr and f"빗썸 {berr}") if e]
    if errs:
        lines.append("⚠️ 조회 오류: " + html.escape(" / ".join(errs)))
    summary = balance_lines(kis_balances(), usd, krw_toss, krw_b) + sniper_balance_lines(toss)
    return summary + [""] + lines, tips


def section_dollar_check(now=None, info=None):
    """토스 달러 확인 — 2번 스나이퍼 다음 1회 vs 토스 USD 매수가능금액 (읽기 전용, 주문·환전 없음)
    · 부족 = 2번 다음 1회[수수료·0.2% 안전버퍼 포함] − 토스 USD 매수가능금액.
    · 조회 불가·가동 OFF 항목은 0으로 두지 않고 합산에서 빼며 그 사실을 표시한다.
    · 2번 당일 추가 매수(재장전·추매는 조건 충족 때만)는 상한만 따로 보여 주고 부족 판정에 넣지 않는다.
    · 예상 매도 대금은 넣지 않는다 (체결돼 원장·잔고에 반영된 현금만)."""
    now = now or datetime.now(timezone.utc)
    toss, excluded = Toss(), []
    us_day = us_session(now.astimezone(EST))
    try:
        usd = toss.buying_power("USD")
    except Exception as e:
        usd = None
        excluded.append(f"토스 보유 달러({html.escape(type(e).__name__)})")
    lines = [f"💵 <b>토스 달러 확인</b> · 미국장 {us_day.strftime('%m/%d')}"]
    warn, state, note = [], [], []   # v1.1.8: 간결 표 아래에 쓸 줄 (문구·계산은 그대로, 위치만 분류)

    def _keep(bucket, text):
        lines.append(text)
        bucket.append(text)

    # 2번 스나이퍼 다음 1회 — 본 그리드 + 서브 그리드 (v2.0.0)
    consts, const_note = sniper_constants()
    _, led = sniper_ledger()
    live = None
    if led and bool(led.get("is_active", True)):
        try:
            live = toss.price("SOXL")
        except Exception:
            live = None
    sn = sniper_next_buy(led, live, consts)
    sb = sniper_sub_next_buy(led, live, consts)
    sn_need = sb_need = 0.0
    max_res = int(consts["MAX_RESERVE_PORTIONS"])
    if sn["state"] == "ok":
        sn_need = sn["need_usd"]
        lines.append(f"🎯 2번 본 그리드 다음 1회 · {sn['branch']}: {sn['qty']}주 × ${sn['price']:,.2f} = ${sn['order_usd']:,.2f}")
        lines.append(f"   ↳ {sn['cond']}" + (" · 현재가 조회 불가→조건가 기준" if live is None else ""))
        lines.append(f"   ↳ 1회분 예산 ${sn['budget']:,.2f} " + (f"(인출형·단리 · 초기 시드 ${sn['seed']:,.2f} 고정)" if sn.get("simple") else f"(순수 코어 자산 ${sn['core']:,.2f})") + f" · 수수료 {sn['fee']:.2f}%·안전버퍼 포함 필요 ${sn_need:,.2f}")
        if sn["guard"] == "reserve":
            unalloc = (usd - sn["free"]) if usd is not None else None
            _keep(warn, f"   ↳ 💉 장부 가용현금 ${sn['free']:,.2f} < 30% 가드 ${sn['min_req']:,.2f} → 계좌 여유 달러에서 +{sn['inj_portions']}회분"
                         f"(${sn['inj_usd']:,.2f}) 시멘트추가 후 매수 (시멘트추가는 필요액에 따로 더하지 않음)"
                         + ("" if unalloc is None or unalloc > 0 else " · 지금 계좌 여유 달러 없음 → 입금 전엔 매수 보류"))
        if usd is not None:
            now_q = sniper_qty_with_bp(sn, usd)
            if now_q < sn["qty"]:
                lines.append("   ↳ 지금 보유 달러로는 " + (f"{now_q}주만 가능" if now_q else "매수 불가(0주)"))
    elif sn["state"] == "deposit_wait":
        unalloc = max(0.0, usd - sn["free"]) if usd is not None else 0.0
        rec = max(sn["budget"], sn["inj_portions"] * sn["budget"] - unalloc)
        _keep(state, f"🎯 2번 본 그리드: 시드고갈 · 계좌 여유 달러 부족(시멘트추가 {sn['used_res']}회 사용 중) → 입금 대기 (매수 없음 · 합산 제외)")
        _keep(state, f"   ↳ {sn['branch']} 최소 필요 현금 ${sn['min_req']:,.2f} · 스나이퍼 권장 입금 약 ${rec:,.2f}")
    elif sn["state"] == "no_cash":
        _keep(state, f"🎯 2번 본 그리드 다음 1회: 매수 불가 — 장부 가용현금 ${sn['free']:,.2f}가 수수료 포함 1주 ${sn['unit']:,.2f}보다 적음"
                     " (합산 제외)")
    elif sn["state"] == "off":
        _keep(state, "🎯 2번 스나이퍼: 가동 OFF → 매수 없음 (합산 제외)")
    elif sn["state"] == "pending":
        _keep(state, f"🎯 2번{' 서브' if sn.get('sub') else ''}: 미체결 매수 {sn['qty']}주 × ${sn['price']:,.2f} = ${sn['order_usd']:,.2f} 진행 중")
        excluded.append("2번 미체결 주문(보유 달러에서 이미 빠졌을 수 있음)")
    else:
        _keep(state, "🎯 2번 본 그리드 다음 1회: 계산 불가")
        excluded.append(f"2번 {html.escape(str(sn.get('why') or '계산 불가'))}")
    if sn["state"] not in ("off", "pending"):
        if sb["state"] == "ok":
            sb_need = sb["need_usd"]
            lines.append(f"🧩 2번 서브 그리드 다음 1회 · {sb['branch']}: {sb['qty']}주 × ${sb['price']:,.2f} = ${sb['order_usd']:,.2f}")
            lines.append(f"   ↳ {sb['cond']} · 서브 1회분 ${sb['budget']:,.2f} · 유휴현금 ${sb['idle']:,.2f}"
                         f"(본 0.5회분 ${sb['reserved']:,.2f} 보호) · 서브 {sb['lots']}/{sb['cap']}회분 · 필요 ${sb_need:,.2f}")
        elif sb["state"] == "target_no":
            lines.append(f"🧩 2번 서브 그리드: 대상 아님 ({html.escape(sb['why'])})")
        elif sb["state"] == "no_cash":
            _keep(note, f"🧩 2번 서브 그리드 · {sb['branch']}: 유휴현금 ${sb['idle']:,.2f}이 최소 ${sb['min_req']:,.2f}보다 적어 매수 없음 (합산 제외)")
        else:
            excluded.append(f"2번 서브 {html.escape(str(sb.get('why') or '계산 불가'))}")
    if led and bool(led.get("is_active", True)):
        # 사무실 v1.3.3 · Case 91: 시멘트추가(예비시드)는 무제한 — 참고 1줄(수량·금액)만, 필요 달러 계산 제외
        used = max(0, int(num(led.get("used_reserve_portions_cnt"))))
        tot_cnt = max(used, int(num(led.get("total_reserve_injected_cnt"))))
        _keep(warn, f"⚠️ 2번 시멘트추가: 현재 {used}회분 ${num(led.get('injected_reserve_usd')):,.2f} (총 {tot_cnt}회 · 0주 졸업 때 상환)"
                     " · 시드 고갈 때 토스 계좌 여유 달러를 횟수 제한 없이 씀 (필요 달러 계산 제외)")
    # 사무실 v1.2.7: 지하층(옛 골든포켓 보관분) 참고 1줄 — 원장에 있을 때만. 필요 달러·코어 자산·보유 차감에 넣지 않음.
    bp = led.get("basement_pocket") if isinstance(led, dict) and isinstance(led.get("basement_pocket"), dict) else {}
    if _int(bp.get("qty")) > 0 and num(bp.get("actual_cost_usd")) > 0:
        _keep(state, f"🏚️ 2번 지하층(참고): {_int(bp.get('qty'))}주 · 비용 ${num(bp.get('actual_cost_usd')):,.2f}"
                     " · 새로 사지 않음 · 필요 달러 계산 제외")
    for n in (sn.get("note"), const_note):
        if n:
            _keep(note, "   ↳ " + html.escape(n))

    total = round(sn_need + sb_need, 2)
    sn_part = (f"2번 ${sn_need:,.2f}" if sn["state"] == "ok" else
               {"off": "2번 OFF", "no_cash": "2번 매수 불가", "deposit_wait": "2번 입금 대기"}.get(sn["state"], "2번 합산 제외"))
    sn_part += (f" + 2번 서브 ${sb_need:,.2f}" if sb_need > 0 else "")
    lines.append(f"🧾 당일 예정 합계 ${total:,.2f} ({sn_part}) · 보유 "
                 + (f"${usd:,.2f}" if usd is not None else "조회 불가"))
    if usd is None:
        lines.append("❔ 보유 달러를 몰라 부족 여부 판정 보류")
    elif usd + 0.005 < total:
        lines.append(f"🚨 <b>토스 달러 ${total - usd:,.2f} 부족</b> — 미국장 전에 토스에서 환전해 주세요")
    else:
        lines.append(("✅ 계산된 항목 기준 충분" if excluded else "✅ 토스 달러 충분") + f" (여유 ${usd - total:,.2f})")
    if sn["state"] == "ok":
        extra = max(0.0, sn["free"] - usd) if usd is not None else 0.0
        lines.append(f"➕ 2번 당일 추가 매수(조건 충족 때만 · 부족 판정 제외): 본 1회당 최대 ${sn['budget']:,.2f}"
                     f" · 장부 가용현금 ${sn['free']:,.2f}까지" + (f" → 다 쓰려면 약 ${extra:,.2f} 더" if extra > 0.005 else ""))

    if excluded:
        lines.append("⚠️ 합산 제외(조회 불가 등): " + "; ".join(excluded) + " → 실제 필요액은 더 클 수 있음")
    if info is not None:   # v1.1.8 표시용 — 위에서 계산한 값을 그대로 넘김 (새 계산 없음)
        # 계산 불가(원장·현재가 못 읽음)는 0원이 아님 → need.json 에는 null 로
        unknown = sn["state"] == "unavailable" or (sn["state"] not in ("off", "pending") and sb["state"] == "unavailable")
        info.update(need_unknown=unknown, usd=usd, total=total, sn_part=sn_part, dca_part="", master=False,
                    krw_need=None, acct="", warn=warn, state=state, note=note,
                    excluded=list(excluded), toss=toss)
    return lines


def status_one_line():
    """봇 5개·서버 한 줄 요약"""
    ok = 0
    for _, unit in UNITS:
        try:
            ok += subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=5).stdout.strip() == "active"
        except Exception:
            pass
    try:
        import shutil
        du = shutil.disk_usage("/")
        disk = f"디스크 {du.used / du.total * 100:.0f}%"
    except Exception:
        disk = "디스크 확인 불가"
    try:
        out = subprocess.run(["systemctl", "list-units", "--failed", "--plain", "--no-legend", "--no-pager"],
                             capture_output=True, text=True, timeout=5).stdout
        failed = len([l for l in out.splitlines() if l.strip()])
    except Exception:
        failed = -1
    fail_txt = "실패 서비스 없음" if failed == 0 else (f"실패 서비스 {failed}개" if failed > 0 else "실패 서비스 확인 불가")
    return f"{'🤖' if ok == len(UNITS) else '⚠️'} 봇 {ok}/{len(UNITS)} 정상 · {disk} · {fail_txt}"


def section_bots():
    """이상이 있는 봇만 표시한다. 모두 정상이면 섹션을 생략한다."""
    problems = []
    for name, unit in UNITS:
        try:
            result = subprocess.run(
                ["systemctl", "is-active", unit],
                capture_output=True, text=True, timeout=5
            )
            status = result.stdout.strip() or "확인 불가"
            if result.returncode != 0 and status == "active":
                status = "확인 불가"
        except Exception:
            status = "확인 불가"
        if status != "active":
            problems.append(f"🔴 {name} · {html.escape(status)}")

    if not problems:
        return [], []
    return ["⚠️ <b>이상 봇</b>"] + problems, [line for line in problems]


def section_office():
    lines, tips = ["🏢 <b>사무실</b>"], []
    cases = (load(CASES, {}).get("cases") or {}).values()
    cnt = lambda *st: sum(1 for c in cases if isinstance(c, dict) and c.get("stage") in st)
    wait, fail, found = cnt("awaiting_approval"), cnt("apply_failed", "push_failed"), cnt("found", "drafting", "draft_failed", "verify_failed", "manual")
    lines.append(f"📝 결재 대기 {wait}건 · 확인 필요 {found}건 · 실패 {fail}건")
    if wait:
        tips.append(f"결재 대기 {wait}건 → 사무실 결재함 확인")
    if fail:
        tips.append(f"적용/업로드 실패 {fail}건 → 업무 흐름판 확인")
    rep = load(RISK, {})
    reps = [r for r in (rep.get("reports") or []) if isinstance(r, dict)]
    crit = [r for r in reps if r.get("level") == "critical"]
    warn = [r for r in reps if r.get("level") == "warning"]
    lines.append(f"🛡 리스크실: 확인 필요 {len(crit)} · 주의 {len(warn)}"
                 + (" · " + html.escape(str((crit or warn)[0].get("title", ""))[:40]) if (crit or warn) else ""))
    for r in crit[:2]:
        tips.append("리스크: " + str(r.get("title", ""))[:50])
    return lines, tips



def section_server_care():
    import subprocess
    import shutil
    import html
    from pathlib import Path
    lines = ["🛠<b>서버 관리 · 매일 08:55</b>"]
    try:
        r = subprocess.run(
            ["systemctl", "show", "bot-server-care.service",
             "-p", "ExecMainStartTimestamp", "-p", "Result",
             "-p", "ActiveState", "-p", "ExecMainStatus"],
            capture_output=True, text=True, timeout=5, check=True)
        d = dict(x.split("=", 1) for x in r.stdout.splitlines() if "=" in x)
        started = d.get("ExecMainStartTimestamp", "")
        if not started:
            status = "첫 실행 대기"
        elif d.get("ActiveState") == "activating":
            status = "관리 진행 중"
        elif d.get("Result") == "success" and d.get("ExecMainStatus") == "0":
            status = "최근 실행 성공"
        else:
            status = "최근 실행 실패 · 확인 필요"
        lines.append("🧰 관리 결과: " + status)
        if started:
            lines.append("⏰ 실행 시각: " + html.escape(started))
    except Exception:
        lines.append("🧰 관리 결과: 조회 실패")

    disk = shutil.disk_usage("/")
    lines.append(
        f"💾 현재 디스크: {disk.used/disk.total:.0%} 사용"
        f" · 여유 {disk.free/1024**3:.2f}GB")
    mem = {}
    for row in Path("/proc/meminfo").read_text().splitlines():
        key, value = row.split(":", 1)
        mem[key] = int(value.split()[0])
    lines.append(
        f"🧠 현재 가용 메모리: {mem['MemAvailable']/1024:.0f}MB"
        f" · 스왑 사용 {(mem['SwapTotal']-mem['SwapFree'])/1024:.0f}MB")
    try:
        r = subprocess.run(
            ["systemctl", "--failed", "--no-legend", "--plain", "--no-pager"],
            capture_output=True, text=True, timeout=5, check=True)
        count = len([x for x in r.stdout.splitlines() if x.strip()])
        lines.append(f"🚨 실패한 서비스: {count}개")
    except Exception:
        lines.append("🚨 실패한 서비스: 조회 실패")
    return lines

# 마지막 _hantu_need() 호출의 종목별 1회분 구성 (need.json 추적 기록용). need_data 가 호출 직전에 비우고 직후에 읽는다.
# 같은 파일 읽기 한 번에서 합계와 구성을 함께 얻기 위해서다 (따로 읽으면 그 사이 설정이 바뀌어 둘이 어긋날 수 있다).
_HANTU_NEED_PARTS = None


def _hantu_need():
    """한투 1회분 2종 합계. 파일 조회 실패와 정상적인 설정 기본값을 구분한다.
    종목별 구성 {"SOXL": {"portion", "reverse"}, ...} 은 _HANTU_NEED_PARTS 에 남긴다 (계산에는 안 씀)."""
    global _HANTU_NEED_PARTS
    _HANTU_NEED_PARTS = None
    parts = {}
    data = HOME / "hantu_laoer/data"
    missing = object()
    seed = load(data / "seed_config.json", missing)
    split = load(data / "split_config.json", missing)
    reverse = load(data / "reverse_config.json", missing)
    if not all(isinstance(x, dict) for x in (seed, split, reverse)):
        return None
    total, valid = 0.0, 0
    for ticker in ("SOXL", "TQQQ"):
        try:
            rev = reverse.get(ticker) or {}
            if not isinstance(rev, dict):
                raise ValueError("reverse config")
            if rev.get("is_active", False):
                amount = float(rev.get("rem_cash", 0.0))
                portion = amount / 4.0 if amount > 0 else 0.0
            else:
                portion = float(seed.get(ticker, 6720.0)) / float(split.get(ticker, 40.0))
            if not math.isfinite(portion) or portion < 0:
                raise ValueError("invalid portion")
            total += portion
            valid += 1
            parts[ticker] = {"portion": portion, "reverse": bool(rev.get("is_active", False))}
        except (TypeError, ValueError, ZeroDivisionError):
            parts[ticker] = None             # 이 종목은 합계에서 빠졌다 (읽기 실패)
            continue
    _HANTU_NEED_PARTS = parts
    return total if valid else None


def _finite_or_none(v):
    """need.json 에 쓸 숫자 (allow_nan=False 라 nan·inf 가 들어가면 need.json 전체가 실패한다)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


def hantu_trace_fields(usd_parts, need_parts, portion_total):
    """한투 USD 줄 추적 기록 (보유 구성·필요 구성). 계산·판정에는 쓰지 않는다. 실패하면 빈 dict (줄은 그대로).
    holding_parts: 예수금 + 미결제 매도 − 미결제 매수 (센트 반올림, 음수 0) = holding.
    need_parts: 종목별 1회분과 reverse 여부, 1회분 합계 (need = 합계에 2센트 여유와 수수료 버퍼를 붙인 값)."""
    out = {}
    try:
        if isinstance(usd_parts, dict):
            out["holding_parts"] = {k: _finite_or_none(usd_parts.get(k))
                                    for k in ("deposit", "unsettled_sell", "unsettled_buy")}
    except Exception:
        out.pop("holding_parts", None)
    try:
        if isinstance(need_parts, dict):
            tickers = {}
            for t in ("SOXL", "TQQQ"):
                p = need_parts.get(t)
                tickers[t] = ({"portion": _finite_or_none(p.get("portion")), "reverse": bool(p.get("reverse"))}
                              if isinstance(p, dict) else None)
            out["need_parts"] = {"tickers": tickers, "portion_total": _finite_or_none(portion_total),
                                 "fee_buffer": HANTU_FEE_BUFFER, "margin_cents": HANTU_NEED_MARGIN_CENTS}
    except Exception:
        out.pop("need_parts", None)
    return out


def _fanding_state(kind, path):
    """팬딩 상태 파일 읽기. 못 읽으면 원인을 stderr(서비스 로그)에 한 줄 남기고 None. 파일 내용은 찍지 않는다."""
    try:
        st = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        cause = "파일 없음 (%s)" % type(e).__name__
    except PermissionError as e:
        cause = "읽기 권한 없음 (%s)" % type(e).__name__
    except OSError as e:
        cause = "읽기 실패 (%s)" % type(e).__name__
    except ValueError as e:
        cause = "JSON 해석 실패 (%s)" % type(e).__name__
    else:
        if isinstance(st, dict):
            return st
        cause = "dict 아님 (%s)" % type(st).__name__
    print("[FANDING_NEED] %s: need 확인 불가 — 상태 파일 %s: %s" % (kind, path, cause),
          file=sys.stderr, flush=True)
    return None


def _fanding_need(kind, now=None):
    """기존 팬딩 계산 함수 우선, import 불가 시 동일한 상태·매수 줄 공식 적용."""
    path = R / "var/lib/bot-office/fanding" / ("state.json" if kind == "P" else "vr6.json")
    st = _fanding_state(kind, path)
    if st is None:
        return None
    if kind == "VR6":
        now = now or datetime.now(KST)
        now = now.astimezone(KST) if now.tzinfo else now.replace(tzinfo=KST)
        try:
            due = date.fromisoformat(st["next_due"])
            done = date.fromisoformat(st["last_done"])
        except (KeyError, TypeError, ValueError):
            pass  # 일정이 불명확하면 기존 계획 기준으로 계산
        else:
            if not st.get("force") and now.date() < due and now.date() != done:
                return 0.0
    try:
        if kind == "P":
            import fanding_trade as ft
            sheet = ft.fx_current_sheet(st, now=now)
            return 0.0 if sheet is None else (float(v) if (v := ft.fx_need(sheet)) is not None else None)
        import fanding_vr6 as fv
        plan = fv._fx_plan(st, now=now)
        if plan is None:
            return 0.0
        try:
            rows = _vr6_reserved_rows(plan)
        except Exception:
            rows = None
        return float(fv.remaining_need_usd(plan, rows))
    except Exception:
        pass
    try:
        if kind == "P":
            today = (now or datetime.now(KST)).strftime("%Y%m%d")
            plans = st.get("sheets") or {}
            selected = next((p for _, p in sorted(plans.items(), reverse=True)
                             if p.get("status") not in ("cancelled", "expired")
                             and str(p.get("us_date") or "") >= today), None)
        else:
            today = (now or datetime.now(KST)).date().isoformat()
            plans = st.get("plans") or {}
            selected = next((p for _, p in sorted(plans.items(), reverse=True)
                             if p.get("status") not in ("cancelled", "expired")
                             and (p.get("end") or "") >= today), None)
        if selected is None:
            return 0.0
        from decimal import Decimal
        mult = int(selected["mult"])
        buys = selected["parsed"]["buys"]
        # P: raw_lines의 qty * mult; VR6: 줄마다 mult주.
        amount = sum((Decimal(str(row["price"])) *
                      (int(row["qty"]) * mult if kind == "P" else mult)
                      for row in buys), Decimal(0))
        return float(amount) if kind == "P" else round(float(amount), 2)
    except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError):
        return None


TSLA_CFG = "etc/meritz-tsla/config.json"     # TSLA v29 봇(meritz_tsla) 설정. 메리츠 2번(VR6) 계좌에서 돈다.


def _tsla_need():
    """TSLA v29(meritz_tsla) 필요 달러 (읽기 전용 · 주문·설정 변경 없음). 메리츠 2번 계좌에서 별도로 표시한다.
    필요분 = 이 전략이 쓸 수 있다고 믿는 현금(전략 현금) — 바벨 씨드 줄(시드 − 투입원가 = 필요 현금)과 같은 정의.
      · 장부(state_dir/ledger.json) 없음 → 실전 시작 전: 시드 전액(initial_seed_usd)
      · 장부 있음 → engine.cash
      · 예약 시드(pending_seed_usd)가 있으면 다음 거래일 적용 결과로 계산 (tg_menu.apply_pending_seed 와 같은 식:
        현금 += 새 시드 − 장부 시드, 현금이 음수가 되면 거부되므로 그대로)
      · mode 가 live 가 아니면(paper) 실제 돈이 안 드므로 0
    설정·장부를 못 읽거나 값이 이상하면 None (확인 불가 — 완충 안 보냄)."""
    missing = object()
    cfg = load(R / TSLA_CFG, missing)
    if not isinstance(cfg, dict):
        print("[TSLA_NEED] 설정 읽기 실패: %s" % (R / TSLA_CFG), file=sys.stderr, flush=True)
        return None
    try:
        if str(cfg.get("mode", "paper")).strip().lower() != "live":
            return 0.0
        seed = _need_number(cfg.get("initial_seed_usd"))
        raw_pending = cfg.get("pending_seed_usd")
        pending = _need_number(raw_pending)
        if seed is None or seed < 0 or (raw_pending is not None and (pending is None or pending < 0)):
            raise ValueError("시드 값 이상")
        state_dir = str(cfg.get("state_dir") or "").strip()
        if not state_dir:
            raise ValueError("state_dir 없음")
        ledger = R / state_dir.lstrip("/") / "ledger.json"
        try:
            ledger.stat()                       # exists() 는 권한 오류도 '없음'으로 볼 수 있어 직접 구분한다
        except FileNotFoundError:
            return round(pending if pending is not None else seed, 2)
        d = load(ledger, missing)
        if not isinstance(d, dict):
            raise ValueError("장부 읽기 실패")
        e = d["engine"]
        cash, led_seed = _need_number(e["cash"]), _need_number(e["initial_seed"])
        if cash is None or led_seed is None:
            raise ValueError("장부 값 이상")
        if pending is not None and cash + (pending - led_seed) >= 0:
            cash += pending - led_seed
        return round(max(0.0, cash), 2)
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as exc:
        print("[TSLA_NEED] 확인 불가: %s" % exc, file=sys.stderr, flush=True)
        return None


def _tsla_auto_fx():
    cfg = load(R / TSLA_CFG, None)
    return "on" if isinstance(cfg, dict) and cfg.get("auto_fx_enabled") else "off"


def _tsla_line(est, vr6_need, krw_usd=None, vr6_fx="off"):
    """VR6 필요액을 먼저 배정한 뒤 남은 달러(+원화 환산)와 전략 현금을 비교한다.
    원화(krw_usd, 같은 2번 계좌)는 한 번만 센다:
      · VR6 자동환전 켜짐 → VR6 줄 보유에 원화가 이미 들어가 있으므로 테슬라 보유 = max(달러 + 원화 − VR6 필요, 0)
        (VR6 자동환전은 VR6 + 테슬라 부족을 함께 바꾼다 — fanding_vr6.auto_fx_core)
      · 테슬라 자동환전만 켜짐 → VR6 는 원화를 못 쓰므로 테슬라 보유 = max(달러 − VR6 필요, 0) + 원화
      · 둘 다 꺼짐 → 원화 안 셈 (기존과 같음)
    원화 조회 실패(None)는 0 으로 보고 달러만으로 계산한다."""
    cfg = load(R / TSLA_CFG, None)
    need = _tsla_need() if isinstance(cfg, dict) else None
    auto_fx = _tsla_auto_fx()
    krw = krw_usd or 0.0
    used_krw = 0.0
    if est is None or vr6_need is None:
        holding = None
    elif vr6_fx == "on":
        holding = max(est + krw - vr6_need, 0.0)
        used_krw = krw
    elif auto_fx == "on":
        holding = max(est - vr6_need, 0.0) + krw
        used_krw = krw
    else:
        holding = max(est - vr6_need, 0.0)
    return _with_krw(_need_line("USD", holding, need, auto_fx, label="테슬라"), used_krw)


def _bithumb_need(now, accounts):
    missing = object()
    cfg = load(BITHUMB_DIR / "bot_config.json", missing)
    st = load(BITHUMB_DIR / "bot_state.json", missing)
    if not isinstance(cfg, dict) or not isinstance(st, dict):
        return None
    try:
        if not cfg.get("power", True):
            return 0.0
        coins = cfg.get("coins") or {}
        methods = cfg.get("coin_methods") or {}
        done = st.get("last_action_date") or {}
        today = (now or datetime.now(KST)).astimezone(KST).date().isoformat()
        total = 0.0
        for coin, base in coins.items():
            base = float(base)
            if not math.isfinite(base):
                return None
            if base <= 0 or int(methods.get(coin, 1)) == 2 or done.get(coin) == today:
                continue
            a = (accounts or {}).get(coin, {})
            bal, avg = float(a.get("balance") or 0), float(a.get("avg_buy_price") or 0)
            cur = float(bithumb_price(coin)) if bal > 0 and avg > 0 else 0.0
            half = bal > 0 and avg > 0 and cur > 0 and (cur / avg - 1) * 100 >= 1.0
            total += max(5000, int(base / 2) if half else base)
        return total
    except (TypeError, ValueError, KeyError, ArithmeticError, OSError):
        return None
    except Exception:
        return None


def _auto_fx(kind):
    """메리츠 자동환전 토글: 키 미설정은 off, 상태 읽기 실패는 unknown."""
    path = R / "var/lib/bot-office/fanding" / ("state.json" if kind == "P" else "vr6.json")
    missing = object()
    st = load(path, missing)
    if not isinstance(st, dict):
        return "unknown"
    try:
        if kind == "P":
            import fanding_trade as ft
            on = ft.auto_fx_state(st)[0]
        else:
            import fanding_vr6 as fv
            on = fv.auto_fx_state(st)[0]
        return "on" if on else "off"
    except Exception:
        # 함수 import 실패 시 같은 상태 JSON의 auto_fx.on을 직접 읽는다.
        state = st.get("auto_fx", {})
        if not isinstance(state, dict):
            return "unknown"
        return "on" if bool(state.get("on", False)) else "off"


def _need_number(value):
    """JSON number 또는 null만 허용. 비정상적인 잔고/계산값은 null."""
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _need_line(currency, holding, need, auto_fx, label=None):
    holding, need = _need_number(holding), _need_number(need)
    line = {"currency": currency, "holding": holding, "need": need,
            "sufficient": holding >= need if holding is not None and need is not None else None,
            "auto_fx": auto_fx}
    if label is not None:
        line = {"label": label, **line}
    return line



# NYSE trading dates (2026–2028), copied from fanding_trade.py.
US_CLOSED = {
    2026: "01-01 01-19 02-16 04-03 05-25 06-19 07-03 09-07 11-26 12-25",
    2027: "01-01 01-18 02-15 03-26 05-31 06-18 07-05 09-06 11-25 12-24",
    2028: "01-17 02-21 04-14 05-29 06-19 07-04 09-04 11-23 12-25",
}

def is_trading_day(d):
    if d.weekday() >= 5: return False
    return d.strftime("%m-%d") not in US_CLOSED.get(d.year, "").split()


def calendar_known(d):
    """audit-fix 8-3: US_CLOSED 표에 그 연도가 있는가. 없으면 is_trading_day 는 주말만 걸러 휴장일을 모름 (평일=거래일로 계산 → 필요 달러를 적게 잡는 쪽은 아님).
    판정은 그대로 두고, 범위 밖이면 need.json 'warnings' 로 알림."""
    return d.year in US_CLOSED


def _num(v):
    """audit-fix 8-2: None·빈 값·숫자 아님 → 0.0 (float(None) TypeError 로 브리핑이 멈추지 않게)"""
    try:
        x = float(str(v).replace(",", "")) if v not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0
    return x if x == x and abs(x) != float("inf") else 0.0


def _meritz_dca_need_detail(now=None):
    # SGOV 전용 전환 후에는 장부에 활성 종목이 남아도 주식 적립을 실행하지 않는다.
    # SGOV 필요액은 _sgov_need_line에서 별도로 계산한다.
    return 0.0, []


def _meritz_dca_need(now=None):
    """Read-only 3번 need; None when price/state unavailable, never invent prices."""
    total, _skipped = _meritz_dca_need_detail(now)
    return total


def barbell_seed_line(toss, usd_cash):
    """바벨 모드일 때만: 씨드 부족액 줄 (읽기 전용). seed − SOXL 투입원가 = 필요 현금, 보유 = 토스 USD 매수가능금액.
    v1.7.8: 평가액(주수 × 현재가)을 빼면 SOXL 평가손실이 그대로 '현금 부족'으로 보여 환전해도 가격이 내리면 다시 부족해졌다.
    투입원가 = 원장 본·서브 층 actual_cost 합 (sniper_core 의 invested, 지하층 제외) — 원장 층 주수가 토스 보유 주수와 같을 때만.
    다르면 토스 평균단가 × 보유 주수. 둘 다 못 구하면 None.
    바벨 OFF·씨드 없음·SOXL 조회 실패면 None (줄 없음). 부족액 = max(0, need − holding)."""
    _, led = sniper_ledger()
    if not isinstance(led, dict):
        return None
    if str(led.get("portion_mode") or "").upper().strip() != "BARBELL_60_30_10":
        return None
    seed = num(led.get("initial_seed_usd"))
    if seed <= 0:
        return None
    try:
        qty, avg, _last = toss.holding("SOXL")
    except Exception:
        return None
    if qty is None or qty < 0:
        return None
    layers = _sniper_buckets(led.get("buckets")) + _sniper_buckets(led.get("sub_buckets"))
    led_qty = sum(b["qty"] for b in layers)
    if led_qty == int(round(qty)):
        cost = sum(b["cost"] for b in layers)          # 원장 투입원가 (스나이퍼 core_equity 와 같은 기준)
    elif qty > 0 and avg is not None and avg > 0:
        cost = qty * avg                                # 원장 ≠ 토스 → 토스 평균단가 기준
    else:
        return None
    need = round(max(0.0, seed - cost), 2)
    return _need_line("USD", usd_cash, need, "unavailable", label="바벨 씨드")


def _soxl3_settings():
    return load(R / "etc/meritz-laoer/settings.json", {})


def _soxl3_need():
    """메리츠 3번 SOXL 하루 필요 달러 = F 완성 기준 금액 × 하루 매수 F 수
    (meritz_laoer hybrid_fx_plan 과 같은 기준. 설정 없으면 기본 15000 × 1).
    꺼져 있거나 모의면 0, 설정을 못 읽으면 None(확인 불가)."""
    s = _soxl3_settings()
    if not isinstance(s, dict) or not s:
        return None
    if not s.get("enabled", False) or s.get("dry_run", True):
        return 0.0
    floor = _need_number(s.get("tower_floor_usd")) or 15000.0
    if floor <= 0:
        floor = 15000.0
    layers = s.get("tower_max_buy_layers_per_day")
    layers = int(layers) if isinstance(layers, int) and not isinstance(layers, bool) and 1 <= layers <= 3 else 1
    return round(floor * layers, 2)


def _soxl3_fx_failed_today(now):
    """오늘(KST) SOXL 3번 자동환전이 실패로 끝났으면 True. 재시도 예정 거절은 False."""
    s = _soxl3_settings()
    state_dir = R / str(s.get("state_dir", "/var/lib/meritz-laoer")).lstrip("/")
    rec = load(state_dir / "data" / ("fx_" + now.strftime("%Y-%m-%d") + ".json"), None)
    if not isinstance(rec, dict):
        return False
    result = str(rec.get("result") or "")
    return result.startswith("실패 또는 불확실") or (result.startswith("거절됨(확정") and "오늘 중단" in result)


def _sgov_fx_failed_today(now):
    """오늘(KST) SGOV 자동환전이 실패로 끝났으면 True. 재시도 예정(rejected_retryable)은
    아직 성공할 수 있어 False. 기록이 없거나 못 읽으면 False (기존 계산 유지)."""
    s = load(R / "etc/meritz-accum/settings.json", {})
    state_dir = R / str(s.get("state_dir", "/var/lib/meritz-dca")).lstrip("/")
    rec = load(state_dir / ("auto_fx_" + now.strftime("%Y-%m-%d") + ".json"), None)
    if not isinstance(rec, dict) or rec.get("date_kst") != now.strftime("%Y-%m-%d"):
        return False
    return rec.get("result") in ("uncertain", "stop", "no_price", "rejected_limit")


def _sgov_need_line(now, holding, auto_fx):
    """SGOV 매수 3거래일 전부터: 다음 회차 금액 줄 (읽기 전용).
    SGOV OFF·회차 없음·예정일 없음·3거래일 밖이면 None (줄 없음).
    need = 다음 회차 금액(1회차면 first_tranche_usd, 이후 tranche_usd),
    holding = 메리츠 USD 추정잔고, 부족액 = max(0, need − holding).
    3거래일은 미국장 기준(is_trading_day, NYSE 휴장일 제외), 예정일은 미국 동부 날짜.
    비교는 브리핑 기준(KST 날짜)으로 한다 — 미국 동부 날짜로 비교하면 KST 아침 브리핑이 반나절 늦게 뜬다."""
    s = load(R / "etc/meritz-accum/settings.json", {})
    if not s.get("enabled", False):
        return None
    state_dir = R / str(s.get("state_dir", "/var/lib/meritz-dca")).lstrip("/")
    state = load(state_dir / ("dca_config.dry.json" if s.get("dry_run", True) else "dca_config.json"), None)
    if not isinstance(state, dict):
        return None
    sg = state.get("sgov") or {}
    if not sg.get("enabled", False):
        return None
    done = int(sg.get("tranches_done", 0) or 0)
    total = int(sg.get("tranches_total", 0) or 0)
    if done >= total:
        return None
    due_str = sg.get("next_due_date")
    if not due_str:
        return None
    try:
        due = datetime.strptime(str(due_str), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    show_from = due
    count = 0
    while count < 3:
        show_from = show_from - timedelta(days=1)
        if is_trading_day(show_from):
            count += 1
    # 브리핑은 KST 기준이라 KST 날짜로 비교한다 (미국 동부 날짜로 비교하면 KST 아침 브리핑이 반나절 늦게 뜬다).
    today = now.date()
    if today < show_from:
        return None
    # 예정일이 지나도(달러 부족으로 미뤄진 회차) 줄을 계속 보여준다 — 지나면 사라져서
    # 2026-12-21 브리핑이 미뤄진 15회차를 아예 못 보여줬다.
    amount = _num(sg.get("first_tranche_usd") if done == 0 else sg.get("tranche_usd"))      # audit-fix 8-2: None 방어
    if amount <= 0:
        return None
    amount += max(0.0, _num(sg.get("wait_usd")))    # audit-fix 8-1: 분배금 등 SGOV 대기 달러는 다음 회차에 함께 쓰므로 필요 달러에 더함 (meritz_dca_bot sgov_fx_need 와 같은 구성)
    return _need_line("USD", holding, amount, auto_fx, label="SGOV " + due.strftime("%m/%d"))


# 재발행 stdout 에 추적 기록("_trace")을 붙이라는 표시. briefing.run.reissue_cmd 만 켠다 (need.json 에는 절대 안 들어감).
TRACE_ENV = "BRIEFING_TRACE"
TRACE_KEY = "_trace"


def need_data(now=None, trace=None):
    """오늘 매수 예정 합계·보유 현금·자동환전 상태 (읽기 전용).
    trace 에 dict 를 넘기면 한투 USD 줄 구성(holding_parts·need_parts)을 trace["hantu_usd"] 에 채운다.
    반환값(= need.json 내용)에는 구성 항목을 넣지 않는다."""
    now = (now or datetime.now(KST)).astimezone(KST)
    info = {}
    section_dollar_check(now, info)  # 토스 계산식·원장 읽기 변경 없음
    toss = info["toss"]
    try:
        krw = toss.buying_power("KRW")
    except Exception:
        krw = None
    krw_need = info["krw_need"] if info["master"] else None
    toss_need = None if info.get("need_unknown") else info["total"]   # 계산 불가를 '필요 0 · 충분'으로 내보내지 않음
    toss_lines = [_need_line("USD", info["usd"], toss_need, "unavailable")]
    barbell = barbell_seed_line(toss, info["usd"])
    if barbell is not None:
        toss_lines.append(barbell)
    toss_lines.append(_need_line("KRW", krw, krw_need, "unavailable"))
    accounts = [{"name": "토스", "lines": toss_lines}]

    meritz = []
    sgov_holding = None
    auto_fx_4 = "off"
    sgov_krw = None
    rate_cache = {}
    for label, by_currency, reason in meritz_fetch():
        est = _meritz_amount(by_currency, "USD", "estm_frcr_amt") if by_currency is not None else None
        if label == "3번":
            auto_fx = "on" if load(R / "etc/meritz-accum/settings.json", {}).get("auto_fx",{}).get("on",False) else "off"
        elif label == "SOXL":
            auto_fx = "on" if _soxl3_settings().get("auto_fx_enabled", False) else "off"
        else:
            auto_fx = _auto_fx(label)
        # 원화는 자동환전이 켜진 계좌만 보유에 넣는다 (꺼짐·unknown 이면 원화는 사람이 바꿔야 하므로 넣지 않음).
        # VR6 는 테슬라 자동환전이 켜져 있어도 원화를 읽는다 (테슬라 줄에만 더함).
        want_krw = est is not None and (auto_fx == "on" or (label == "VR6" and _tsla_auto_fx() == "on"))
        krw_usd = _meritz_krw_usd(label, rate_cache) if want_krw else None
        own_krw = (krw_usd or 0.0) if auto_fx == "on" else 0.0
        est_fx = est + own_krw if est is not None else None
        if label == "3번":
            auto_fx_4 = auto_fx
            if est is not None and _sgov_fx_failed_today(now):
                # 오늘 자동환전이 실패로 끝났으면 원화는 달러가 되지 않는다 — 보유로 세지 않음.
                own_krw = 0.0
                est_fx = est
            dca_total, dca_skipped = _meritz_dca_need_detail(now)
            # 같은 달러 잔액에서 적립 몫을 먼저 확보한다.
            if est_fx is not None and dca_total is not None:
                sgov_holding = max(est_fx - dca_total, 0.0)
                sgov_krw = own_krw
            line_3 = _with_krw(_need_line("USD", est_fx, dca_total, auto_fx, label=label), own_krw)
            if dca_skipped:
                line_3["skipped"] = dca_skipped
            meritz.append(line_3)
        elif label == "SOXL":
            if est is not None and _soxl3_fx_failed_today(now):
                own_krw = 0.0
                est_fx = est
            line_soxl = _with_krw(_need_line("USD", est_fx, _soxl3_need(), auto_fx, label="SOXL 3번"), own_krw)
            if _soxl3_fx_failed_today(now):
                line_soxl["fx_failed"] = True
            meritz.append(line_soxl)
        elif label == "VR6":
            vr6_need = _fanding_need(label, now)
            meritz.append(_with_krw(_need_line("USD", est_fx, vr6_need, auto_fx, label=label), own_krw))
            meritz.append(_tsla_line(est, vr6_need, krw_usd, auto_fx))
        else:
            meritz.append(_with_krw(_need_line("USD", est_fx, _fanding_need(label, now),
                                               auto_fx, label=label), own_krw))
    sgov_line = _sgov_need_line(now, sgov_holding, auto_fx_4)
    if sgov_line is not None:
        if _sgov_fx_failed_today(now):
            sgov_line["fx_failed"] = True
        meritz.append(_with_krw(sgov_line, sgov_krw))
    accounts.append({"name": "메리츠", "lines": meritz})

    try:
        kis = kis_balances()
    except Exception:
        kis = {}
    # v2.3.2: 필요액 = 1회분 합계 그대로 (체결액을 필요액에서 빼지 않음).
    # v2.3.3: 보유 = 주문가능 원금(예수금 + 미결제 매도 − 미결제 매수). 외화예수금(frcr_dncl_amt_2)은 전날 밤
    # 매수대금이 다음 날 낮 결제 때 한꺼번에 빠지므로 보유로 쓰면 환전과 결제가 겹친 시간대에 부족이 환전액만큼
    # 줄지 않는다 (2026-12-15 사고). 예수금은 표시에만 쓴다.
    # 필요 = (1회분 합계 + 2센트) ÷ 한투 봇 수수료 버퍼 (봇이 원금 × 0.9945 로 1회분을 차례 배정하므로) — 체결액은 빼지 않음.
    global _HANTU_NEED_PARTS
    _HANTU_NEED_PARTS = None
    hantu_portion_total = _hantu_need()
    hantu_need = hantu_need_with_buffer(hantu_portion_total)
    hantu_usd = _need_line("USD", kis.get("USD_ORDERABLE"), hantu_need, "unavailable")
    # v2.3.5: 추적 기록은 trace 로만 (2026-12-16 09:10→10:10 부족 차이를 구성 항목이 없어 확정하지 못함).
    # need.json 줄(hantu_usd)은 그대로다 — 공개 저장소에 올라가므로 구성 금액을 넣지 않는다. 실패해도 줄은 그대로 나간다.
    if isinstance(trace, dict):
        try:
            trace["hantu_usd"] = hantu_trace_fields(kis.get("USD_PARTS"), _HANTU_NEED_PARTS, hantu_portion_total)
        except Exception:
            trace.pop("hantu_usd", None)
    accounts.append({"name": "한투", "lines": [
        hantu_usd,
        _need_line("KRW", kis.get("KRW"), None, "unavailable")]})

    try:
        accs = bithumb_accounts()
        bt = balance_value(accs.get("KRW", {}).get("balance"))
    except Exception:
        accs, bt = None, None
    accounts.append({"name": "빗썸", "lines": [
        _need_line("KRW", bt, _bithumb_need(now, accs), "na")]})

    totals = {"USD": 0.0, "KRW": 0.0}
    for account in accounts:
        for line in account["lines"]:
            if line["need"] is not None:
                totals[line["currency"]] += line["need"]
    out = {"ok": True, "as_of_kst": now.strftime("%Y-%m-%d %H:%M:%S"),
           "accounts": accounts, "total_need_usd": totals["USD"],
           "total_need_krw": totals["KRW"]}
    if not calendar_known(now.date()):      # audit-fix 8-3: 휴장일 표 범위 밖 → 휴장일을 모르고 계산했음을 알림 (값은 그대로, 키만 추가)
        out["warnings"] = [f"미국 휴장일 표(US_CLOSED)에 {now.year}년이 없어 평일을 모두 거래일로 계산했어요 — 휴장일 표 갱신 필요"]
    return out


def need_print_text(now=None, env=None):
    """--print 출력 (briefing 재발행이 읽음). 환경변수 BRIEFING_TRACE=1 일 때만 "_trace" 키(한투 구성)를 붙인다.
    briefing.run 은 need.json 을 쓰기 전에 이 키를 뗀다. 추적 기록이 JSON 으로 안 되면(nan 등) 키 없이 낸다."""
    env = os.environ if env is None else env
    trace = {} if env.get(TRACE_ENV) == "1" else None
    data = need_data(now, trace=trace)
    text = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    if trace:
        try:
            text = json.dumps({**data, TRACE_KEY: trace}, ensure_ascii=False, allow_nan=False, indent=2)
        except (TypeError, ValueError):
            pass                     # 추적 기록 실패는 재발행에 영향을 주지 않는다
    return text


def write_need_json(now=None):
    """REPO/need.json 원자적 발행. 계산 오류도 ok=false JSON으로 발행."""
    stamp = (now or datetime.now(KST)).astimezone(KST).strftime("%Y-%m-%d %H:%M:%S")
    try:
        result = need_data(now)
    except Exception as exc:
        result = {"ok": False, "error": (type(exc).__name__ + ": " + str(exc))[:160],
                  "as_of_kst": stamp}
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=REPO,
                                         prefix=".need_", suffix=".tmp", delete=False) as out:
            tmp = out.name
            json.dump(result, out, ensure_ascii=False, allow_nan=False, indent=2)
            out.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, REPO / "need.json")
        tmp = None
        try:
            owner = pwd.getpwuid(REPO.stat().st_uid)
            os.chown(REPO / "need.json", owner.pw_uid, owner.pw_gid)
        except OSError:
            pass
        return True
    except Exception as exc:
        print("need.json 기록 실패:", type(exc).__name__, str(exc)[:120], flush=True)
        return False
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def message_chunks(text, limit=3500):
    """Keep complete formatted lines; exceptionally long lines become escaped text."""
    def length(value):
        return len(value.encode("utf-16-le")) // 2
    # v1.1.8: <pre>…</pre> 고정폭 블록은 한 덩어리로 다룬다 (메시지 사이에서 끊기면 HTML 이 깨짐).
    # 한 블록이 limit 를 넘으면 줄 단위로 나눠 각 조각을 다시 <pre>…</pre> 로 감싼다.
    units, block = [], None
    for line in text.splitlines():
        if block is None and line.startswith("<pre>") and not line.endswith("</pre>"):
            block = [line]
        elif block is not None:
            block.append(line)
            if line.endswith("</pre>"):
                units.append(block)
                block = None
        else:
            units.append(line)
    if block is not None:   # 닫히지 않은 블록은 평소 줄로 되돌림
        units.extend(block)
    lines = []
    for unit in units:
        if isinstance(unit, list):
            whole = "\n".join(unit)
            if length(whole) <= limit:
                lines.append(whole)
                continue
            body = "\n".join(unit)[len("<pre>"):-len("</pre>")].split("\n")
            piece = []
            for row in body:
                trial = "<pre>" + "\n".join(piece + [row]) + "</pre>"
                if piece and length(trial) > limit:
                    lines.append("<pre>" + "\n".join(piece) + "</pre>")
                    piece = []
                piece.append(row[:limit - 11])
            if piece:
                lines.append("<pre>" + "\n".join(piece) + "</pre>")
            continue
        line = unit
        if length(line) <= limit:
            lines.append(line)
            continue
        from html.parser import HTMLParser
        class Plain(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.parts = []
            def handle_data(self, data):
                self.parts.append(data)
        parser = Plain()
        parser.feed(line)
        fragment = ""
        size = 0
        for char in "".join(parser.parts):
            escaped = html.escape(char)
            width = length(escaped)
            if size + width > limit:
                lines.append(fragment)
                fragment, size = "", 0
            fragment += escaped
            size += width
        if fragment:
            lines.append(fragment)
    chunks, current = [], ""
    for line in lines:
        candidate = current + "\n" + line if current else line
        if length(candidate) > limit:
            chunks.append(current)
            current = line
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def send(text):
    cfg = load(TELEGRAM_CFG, {})
    token, chat = cfg.get("token"), cfg.get("chat_id")
    if not token or not chat:
        print(text); print("\n(사무실 비서 텔레그램 설정이 없어 화면에만 출력)"); return False
    payload = {"chat_id": chat, "parse_mode": "HTML", "disable_web_page_preview": True}
    url = OFFICE_URL.read_text().strip() if OFFICE_URL.exists() else ""
    if url.startswith("https://"):
        payload["reply_markup"] = {"inline_keyboard": [[{"text": "🏢 사무실 열기", "url": url}]]}
    try:
        for chunk in message_chunks(text):
            payload["text"] = chunk
            if not http("POST", f"{TELEGRAM_API}/bot{token}/sendMessage", {"Content-Type": "application/json"}, json.dumps(payload).encode()).get("ok", False):
                return False
        return True
    except Exception as e:
        print("텔레그램 전송 실패:", e); return False


def send_cash_alarm(text):
    """현금 알람 전용 전송: [🔕 현금 알람 끄기] 인라인 버튼 포함 (사무실 열기 버튼 없음).
    콜백 cash:off 는 office_secretary.handle_callback 가 처리한다."""
    cfg = load(TELEGRAM_CFG, {})
    token, chat = cfg.get("token"), cfg.get("chat_id")
    if not token or not chat:
        print(text); print("\n(사무실 비서 텔레그램 설정이 없어 화면에만 출력)"); return False
    payload = {"chat_id": chat, "text": text, "parse_mode": "HTML",
               "disable_web_page_preview": True,
               "reply_markup": {"inline_keyboard": [[{"text": "🔕 현금 알람 끄기",
                                                      "callback_data": "cash:off"}]]}}
    try:
        return bool(http("POST", f"{TELEGRAM_API}/bot{token}/sendMessage",
                         {"Content-Type": "application/json"},
                         json.dumps(payload).encode()).get("ok", False))
    except Exception as e:
        print("현금 알람 전송 실패:", e); return False



# ------------------------------------------------------------------ 현금 알람 (서버 자동 점검)
# Muse 크론(cash-low-alarm-3-0)에서 이전: 평일 04:00 KST 한 번 현금 합계를 계산해
# 기준(천만원 단위 3.0) 이하이면 보류(pending)로 저장만 하고, 발송은 같은 날 오전 10:00에
# 별도 텔레그램 메시지로 한 번만 한다. 기준 초과이면 아무 메시지도 보내지 않는다.
# 읽기 전용(주문·환전·시트 쓰기 없음). 금액은 메시지·상태 파일에 남기지 않는다.
# 끄기: 알람 메시지의 [🔕 현금 알람 끄기] 버튼 (비서가 콜백 처리, 보류 발송도 취소) 또는 /etc/bot-office/cash_alarm.json {"enabled": false}
# 점검·발송 시각은 전부 비서 루프(office_secretary.maybe_cash_alarm)가 맡는다
CASH_ALARM_CFG = R / "etc/bot-office/cash_alarm.json"
CASH_ALARM_STATE = R / "var/lib/bot-office/cash_alarm_state.json"
CASH_ALARM_LIMIT = 3.0          # 천만원 단위 기준 (이하이면 알람)
CASH_SHEET_CELLS = ("F14", "E26", "E31", "E40", "E41", "E47", "E55",
                    "E32", "E34", "E37", "B84")
CASH_MANUAL_CELLS = ("E26", "E31", "E40", "E41", "E47", "E55")   # 수동 항목 (만원)


def _cash_sheet_values():
    """시트 '입력정리'에서 현금 계산에 필요한 칸만 읽기 전용으로 가져온다 → {칸: float}"""
    import asset_board as AB
    tok, _email = AB.google_token(AB.SA_FILE, AB.urllib_http)
    ranges = ["'" + AB.TAB + "'!" + c for c in CASH_SHEET_CELLS]
    q = [("ranges", r) for r in ranges] + [("valueRenderOption", "UNFORMATTED_VALUE")]
    url = ("https://sheets.googleapis.com/v4/spreadsheets/" + AB.SHEET_ID
           + "/values:batchGet?" + urllib.parse.urlencode(q))
    st, _hd, d = AB.urllib_http("GET", url, {"authorization": "Bearer " + tok}, None)
    if st != 200:
        raise RuntimeError("현금 알람 시트 읽기 실패 HTTP " + str(st))
    vr = d.get("valueRanges") or []
    if len(vr) != len(CASH_SHEET_CELLS):
        raise RuntimeError("현금 알람 시트 응답 범위 수 이상")
    out = {}
    for cell, rng in zip(CASH_SHEET_CELLS, vr):
        rows = rng.get("values") or []
        raw = rows[0][0] if rows and rows[0] else None
        val = AB._num(raw)
        if val is None:
            raise RuntimeError("현금 알람 시트 칸이 숫자가 아님: " + cell)
        out[cell] = val
    return out


def _cash_live_values():
    """실시간 현금 조회 (읽기 전용). 항목별 실패는 None → 시트 폴백 사용."""
    live = {"meritz_usd": None, "toss_usd": None, "bithumb_krw": None}
    try:
        from meritz_client import Meritz
        p_usd = Meritz().usd_cash()
        vr6_usd = Meritz(str(R / "etc/bot-office/meritz_vr6.json"),
                         token_cache=str(R / "var/lib/bot-office/fanding/meritz_vr6_token.json")).usd_cash()
        live["meritz_usd"] = balance_value(p_usd) + balance_value(vr6_usd)
    except Exception as e:
        print("현금 알람 메리츠 조회 실패(시트 폴백):", type(e).__name__, flush=True)
    try:
        live["toss_usd"] = Toss().buying_power("USD")
    except Exception as e:
        print("현금 알람 토스 조회 실패(시트 폴백):", type(e).__name__, flush=True)
    try:
        live["bithumb_krw"] = balance_value(bithumb_accounts().get("KRW", {}).get("balance"))
    except Exception as e:
        print("현금 알람 빗썸 조회 실패(시트 폴백):", type(e).__name__, flush=True)
    return live


def cash_total_10m(sheet, live):
    """현금 합계 (천만원 단위). sheet/live 는 위 두 함수의 반환값.
    실시간이 전부 실패하면 시트 현금 합계(B84, 만원)를 쓴다."""
    if all(live.get(k) is None for k in ("meritz_usd", "toss_usd", "bithumb_krw")):
        return sheet["B84"] / 1000.0
    fx = sheet["F14"]
    if fx <= 0:
        raise ValueError("환율 칸이 0 이하")
    total_man = sum(sheet[c] for c in CASH_MANUAL_CELLS)
    total_man += (live["meritz_usd"] * fx / 10000.0) if live.get("meritz_usd") is not None else sheet["E32"]
    total_man += (live["toss_usd"] * fx / 10000.0) if live.get("toss_usd") is not None else sheet["E34"]
    total_man += (live["bithumb_krw"] / 10000.0) if live.get("bithumb_krw") is not None else sheet["E37"]
    return total_man / 1000.0


def _cash_state_save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _cash_state_load(state_path):
    state = load(state_path, {})
    return state if isinstance(state, dict) else {}


def cash_alarm_check(now=None, sheet=None, live=None, state_path=None, cfg=None):
    """현금 점검 1회 (평일 04:00). 발송하지 않는다. 반환: off|error|pending|already|recovered|ok
    기준 이하이고 아직 안 알렸으면 보류(pending)로 저장해 10:00 발송을 기다린다.
    기준 위로 회복하면 보류·알림 상태를 초기화한다.
    시트·계산 실패 시 상태를 바꾸지 않는다 (전날 보류는 유지)."""
    cfg = load(CASH_ALARM_CFG, {}) if cfg is None else cfg
    if isinstance(cfg, dict) and cfg.get("enabled") is False:
        return "off"
    now = (now or datetime.now(KST)).astimezone(KST)
    state_path = Path(state_path) if state_path else CASH_ALARM_STATE
    try:
        sheet = _cash_sheet_values() if sheet is None else sheet
        live = _cash_live_values() if live is None else live
        total = cash_total_10m(sheet, live)
    except Exception as e:
        print("현금 알람 점검 실패(무발송):", type(e).__name__, str(e)[:120], flush=True)
        return "error"
    state = _cash_state_load(state_path)
    alerted = bool(state.get("alerted"))
    pending = bool(state.get("pending"))
    today = now.strftime("%Y-%m-%d")
    if total <= CASH_ALARM_LIMIT:
        if alerted:
            if pending:   # 이미 알린 상태의 보류는 정리
                _cash_state_save(state_path, {"alerted": True, "pending": False,
                                              "date": today, "source": "server"})
            return "already"
        if not pending:
            _cash_state_save(state_path, {"alerted": False, "pending": True,
                                          "date": today, "source": "server"})
        return "pending"
    if alerted or pending:
        _cash_state_save(state_path, {"alerted": False, "pending": False,
                                      "date": today, "source": "server"})
        return "recovered"
    return "ok"


def cash_alarm_send_pending(now=None, send_fn=None, state_path=None, cfg=None):
    """보류된 현금 알람 발송 1회 (평일 10:00). 반환: off|none|already|alerted|error
    보류가 없으면 아무것도 보내지 않는다. 꺼져 있으면 보류를 취소하고 보내지 않는다.
    발송 실패 시 보류를 유지해 다음 평일 10:00에 다시 시도한다."""
    now = (now or datetime.now(KST)).astimezone(KST)
    state_path = Path(state_path) if state_path else CASH_ALARM_STATE
    state = _cash_state_load(state_path)
    if not state.get("pending"):
        return "none"
    today = now.strftime("%Y-%m-%d")
    cfg = load(CASH_ALARM_CFG, {}) if cfg is None else cfg
    if isinstance(cfg, dict) and cfg.get("enabled") is False:
        _cash_state_save(state_path, {"alerted": bool(state.get("alerted")),
                                      "pending": False,
                                      "date": today, "source": "server"})
        return "off"
    if state.get("alerted"):
        _cash_state_save(state_path, {"alerted": True, "pending": False,
                                      "date": today, "source": "server"})
        return "already"
    text = "⚠️ 현금 알람\n현금이 정해둔 기준 이하로 떨어졌어. 현금 보충이 필요한지 확인해줘."
    if not (send_fn or send_cash_alarm)(text):
        print("현금 알람 전송 실패(보류 유지, 다음 평일 10시에 다시 시도)", flush=True)
        return "error"
    _cash_state_save(state_path, {"alerted": True, "pending": False,
                                  "date": today, "source": "server"})
    return "alerted"

def scheduled_run(now=None):
    """평일 정기 실행: 텔레그램 전송 없이 need.json만 발행. 현금 알람 점검은 비서 루프가 맡는다."""
    now = (now or datetime.now(KST)).astimezone(KST)
    if now.weekday() >= 5:
        print("주말 정기 브리핑 생략 (KST)")
        return
    # 모든 계좌에 같은 마감 시각을 적용하고 나머지 조회·파일 발행에 30초를 남긴다.
    from meritz_client import get_deadline
    scope = get_deadline.set(time.monotonic() + 90)
    try:
        print("need.json 발행 결과:", write_need_json(now))
    finally:
        get_deadline.reset(scope)


if __name__ == "__main__":
    if "--balances" in sys.argv:
        i = sys.argv.index("--balances")
        which = sys.argv[i + 1] if i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith("--") else "all"
        text = section_balances(which=which)
        print(text) if "--print" in sys.argv else send(text)
    elif "--cash-alarm-run" in sys.argv:
        # 실제 점검 1회 (주말 생략, 발송 없음·보류 저장만). 비서 루프가 04:00에 같은 함수를 직접 부른다.
        _now = datetime.now(KST)
        if _now.weekday() >= 5:
            print("주말 현금 알람 점검 생략 (KST)")
        else:
            print("현금 알람 점검 결과:", cash_alarm_check(_now))
    elif "--cash-alarm-send" in sys.argv:
        # 보류된 알람 발송 1회 (주말 생략). 비서 루프가 10:00에 같은 함수를 직접 부른다.
        _now = datetime.now(KST)
        if _now.weekday() >= 5:
            print("주말 현금 알람 발송 생략 (KST)")
        else:
            print("현금 알람 발송 결과:", cash_alarm_send_pending(_now))
    elif "--cash-check" in sys.argv:
        # 발송·상태 변경 없이 기준 이하 여부만 출력 (금액 출력 안 함)
        try:
            _total = cash_total_10m(_cash_sheet_values(), _cash_live_values())
            print("현금 기준 이하" if _total <= CASH_ALARM_LIMIT else "현금 기준 초과")
        except Exception as e:
            print("현금 점검 실패:", type(e).__name__, str(e)[:120])
    elif "--print" in sys.argv:
        print(need_print_text())
    else:
        scheduled_run()
