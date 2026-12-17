# =====================================================================
# FILE: meritz_dca_bot/sgov.py   (MERITZ_DCA v1.5.1)
# v1.5.1 (2026-12-17): 건너뜀 알림·미리보기 관문 (a)/(b) 줄에 ✅ 통과 / ⛔ 걸림 표시, proceed3 다음 회차 안내 한 줄 (표시만. 판단·수량·주문·환전·장부 그대로)
# (수정: 2026-12-04, dca-bugs): buy_plan 수량이 정확한 배수(트렌치금액에서 1주)인 경우 부동소수점 오차 수정
# v1.4.7 (2026-12-05): 판 76 — SGOV 매수·이월 로그를 6번 방 대신 bridge 알림 파일로 (비서봇이 5번 방으로 보냄, 문구 그대로). 실전(live)만 bridge로, 모의는 6번 보고 그대로.
# v1.3.8 (2026-12-01): 판 66 — 관문 (a) 환율 자료: FRED 기본 + 야후 자동 폴백. FRED 요청의 meritz-dca User-Agent 제거(requests 기본값), 한 번에 한 출처의 전체 시계열만 사용(이어붙이지 않음),
#   cache_newer 는 같은 출처 안에서만, 캐시에 provider·primary_ok_kst 기록, 두 출처의 (a) 판정이 다르면 source_disagree 건너뜀 (관문 식·X·회차·수량·주문·환전·장부 그대로)
#   Muse 검증 수정 (2026-12-01): 야후 받기에 브라우저 User-Agent 추가 — 서버에서 requests 기본 UA는 야후 429, 브라우저 UA는 200 확인
# v1.3.7 (2026-11-28): 판 60 — 알림 이모티콘 구분 추가 (표시만. 매매 판단·수량·가격·주문·장부·환전 그대로)
# v1.3.2 (2026-11-19, audit-fix 6-1): buy_cash_buffer_pct 값이 없을 때의 대체값 1.0 → 10.0 (설정 기본값과 맞춤). SGOV 매수 수량 계산(ORDER_BUFFER_PCT 10%)은 그대로
# SGOV(미국 초단기 국채 ETF) 회차 적립 — NKE/QLD 적립과 같은 봇·같은 4번 계좌, 판단 공식은 완전히 따로.
# v1.2.9 (2026-11-17): 환율 재시도 창 캐시 폴백 + 시장가 주문 여유 10%(ORDER_BUFFER_PCT)·수량 0 구분 + 오래된 FRED 자료로 캐시 덮지 않기(cache_newer)
# v1.2.7 (2026-11-14): sgov_step 의 SGOV 알림 7곳을 4번 방(send_panel) 대신 bridge 알림 파일(bridge.write_alert)로 — 비서봇이 자기 방으로 보냄 (문구 그대로)
# v1.2.5 (2026-11-14): 환율 자료 조회 실패 시 저장된 캐시 폴백.
# v1.1.0 (2026-11-13): 첫 버전.
# v1.1.2 (2026-11-13): HIST_FETCH urllib -> requests (서버에서 urllib FRED 타임아웃, requests·curl은 0.2초 정상)
#   - 설정: 상태 파일의 최상위 "sgov" 블록 (stocks 옆). stocks["SGOV"] 로 넣지 않음
#   - 모으기만: 익절·N7 배수·분할매도·½ 매수 없음
#   - 환율 관문 2개 (둘 다 통과해야 매수, 아니면 그 회차는 맨 뒤로 붙임 — 다음 회차에 몰아 사지 않음)
#     (a) 회차 날 메리츠 적용환율 < 최근 fx_avg_months(36)개월 USD/KRW 일별 종가 평균 (공개 자료: FRED 기본, 안 되면 야후. 하루 1번 받아 저장)
#         자료 받기 실패·기간 부족 → 그 회차 건너뜀 (안전 쪽: 매수 없음)
#     (b) 회차 날 환율이 7일 전보다 skip_jump_pct(기본 1.5)% 이상 오름 → 건너뜀
#   - 연속 건너뜀은 메뉴 설정(skip_cap_mode): review(기본) / proceed3
#   - 현금 분리: SGOV 대기 달러(wait_usd)·회차 예약분은 적립 매수가 쓰지 못함. 금액은 설정에만 (코드에 달러 금액 없음)
#   - 모의(dry_run): 주문·환전 API 를 부르지 않음 (주문은 main._order 의 모의 경로, 환전은 부르지 않음)
# v1.2.0 (2026-11-13): SGOV 패널 금색 표식
# =====================================================================
# v1.3.3 (2026-11-20, audit-fix-v2 5-1~5-6): 총 회차 수 증가 문구·관문 (a) 출처 주의 문구·아침 환전액에 주문 여유 10%·달러 부족 미룸 15분·예정일 격자(휴장 보정 누적 방지)·휴장일 표 범위 밖 보류+알림
import calendar
import copy
import requests
from datetime import date, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from t_core import *
import bridge as BR   # v1.2.7: SGOV 알림 파일 (표준 라이브러리만)

SKIP_X_CHOICES = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0)
CAP_MODES = {
    "review": "3회 연속 건너뛰면 재점검 (강제 매수 없음)",
    "proceed3": "3회째는 절대 조건만 통과하면 진행",
}
FX_HISTORY_URL_DEFAULT = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXKOUS"   # FRED 공개 CSV (키 없음)
FX_HISTORY_URL_YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/USDKRW=X?range=5y&interval=1d"   # v1.3.8: 폴백 (키 없음)
FX_YAHOO_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"   # v1.3.8 Muse 검증 수정: 야후는 기본 UA를 429로 막아 브라우저 UA를 씀 (서버 확인)
FRESH_DAYS = 10               # v1.3.8: 마지막 날짜가 이 안이면 최신 (weekly_jump 의 기존 10일 한도)
HIST_RETRY_SEC = 1800          # 받기 실패 뒤 다시 시도까지 (그동안 관문 (a) = 실패)
REF_TOLERANCE_DAYS = 3         # '7일 전' 환율이 그날 없으면 최대 3일 더 앞까지 찾음

SGOV_DEFAULTS = {
    "enabled": False, "symbol": "SGOV",
    "target_usd_total": 0.0, "tranche_usd": 0.0, "first_tranche_usd": 0.0,
    "tranches_total": 0, "tranches_done": 0, "interval_days": 0, "next_due_date": "",
    "skip_jump_pct": 1.5, "skip_cap_mode": "review", "fx_avg_months": 36,
    "due_grid": "",                        # audit-fix 5-5: 휴장일 보정 전 일정 격자 (예정일이 밀리지 않게)
    "wait_usd": 0.0,                       # SGOV 대기 달러 (분배금 + 정수 주문 남은 돈) — 적립 매수에 쓰지 않음
    "skip_streak": 0, "skip_streak_b": 0, "skips_total": 0, "review_hold": False,
    "last_exec_date": "", "last_decision": {},
    "ledger": {"qty": 0.0, "principal": 0.0, "distributions_usd": 0.0},
}
# 설치 때 settings.json 의 "sgov" 에서 처음 한 번만 가져오는 값 (enabled 는 가져오지 않음 → 메뉴에서 직접 켬)
SEED_KEYS = ("symbol", "target_usd_total", "tranche_usd", "first_tranche_usd", "tranches_total", "interval_days",
             "next_due_date", "skip_jump_pct", "skip_cap_mode", "fx_avg_months")
# 회차 판단이 저장하는 값 (메뉴에서 바꾸는 enabled·skip_jump_pct·skip_cap_mode 는 덮어쓰지 않음)
PROGRESS_KEYS = ("tranches_total", "tranches_done", "next_due_date", "due_grid", "wait_usd", "skip_streak", "skip_streak_b",
                 "skips_total", "review_hold", "last_exec_date", "last_decision")

_HIST = {"fail_ts": 0.0, "fail_day": ""}
# audit-fix 5-4 (풀이님 결정 2026-11-20 09:35): 달러 부족으로 미루면 메시지를 보내고, 그날은 다시 확인하지 않는다 (900초 재확인 없앰).
_DEFER = {"day": "", "ts": 0.0, "reserve": 0.0, "tries": 0}
_DAILY = {"day": ""}


def HIST_FETCH(url):
    """공개 환율 자료 받기 (테스트에서 바꿔 끼움). 실패하면 예외"""
    r = requests.get(url, timeout=15)   # v1.3.8: User-Agent 는 requests 기본값 (meritz-dca UA 는 FRED 에서 응답 없음 — 2026-12-01 서버 확인)
    r.raise_for_status()
    return r.content.decode("utf-8", "replace")


def HIST_FETCH_YAHOO(url):
    """v1.3.8: 폴백(야후) 받기 (테스트에서 바꿔 끼움). 실패하면 예외"""
    r = requests.get(url, headers={"User-Agent": FX_YAHOO_USER_AGENT}, timeout=15)
    r.raise_for_status()
    return r.content.decode("utf-8", "replace")


def HIST_NOW():
    """v1.3.8: 야후 '당일 값 버림' 기준 시각 (테스트에서 바꿔 끼움)"""
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- 설정 블록
def sgov_block(cfg: dict) -> dict:
    """cfg["sgov"] 를 기본값으로 채워 돌려줌 (없으면 만들고 settings.sgov 에서 금액·일정만 처음 1번 가져옴)."""
    sg = cfg.get("sgov")
    if not isinstance(sg, dict):
        sg = copy.deepcopy(SGOV_DEFAULTS)
        seed = SETTINGS.get("sgov") if isinstance(SETTINGS.get("sgov"), dict) else {}
        for k in SEED_KEYS:
            if k in seed: sg[k] = copy.deepcopy(seed[k])
        cfg["sgov"] = sg
    for k, v in SGOV_DEFAULTS.items():
        if k not in sg: sg[k] = copy.deepcopy(v)
    if not isinstance(sg.get("ledger"), dict): sg["ledger"] = copy.deepcopy(SGOV_DEFAULTS["ledger"])
    for k, v in SGOV_DEFAULTS["ledger"].items():
        sg["ledger"].setdefault(k, v)
    sg["symbol"] = str(sg.get("symbol") or "SGOV").strip().upper()
    return sg


def sgov_symbol(cfg: dict) -> str:
    sg = cfg.get("sgov") if isinstance(cfg.get("sgov"), dict) else {}
    return str(sg.get("symbol") or "SGOV").strip().upper()


def _f(v, d=0.0):
    try: return float(v)
    except (TypeError, ValueError): return d


def _d(s):
    try: return date.fromisoformat(str(s))
    except (TypeError, ValueError): return None


def sgov_problems(sg: dict) -> list:
    """켜져 있을 때 설정 검사 → 문제 목록 (빈 목록 = 통과). 문제가 있으면 회차 판단·주문 안 함"""
    if not sg.get("enabled"): return []
    bad = []
    tot, tr, fst = _f(sg.get("target_usd_total")), _f(sg.get("tranche_usd")), _f(sg.get("first_tranche_usd"))
    n = int(_f(sg.get("tranches_total")))
    if tot <= 0: bad.append("target_usd_total 없음")
    if tr <= 0: bad.append("tranche_usd 없음")
    if fst <= 0: bad.append("first_tranche_usd 없음")
    elif tr > 0 and fst > tr: bad.append("first_tranche_usd 가 tranche_usd 보다 큼 (첫 회차는 작게)")
    if n < 1: bad.append("tranches_total 1 이상")
    if int(_f(sg.get("interval_days"))) < 1: bad.append("interval_days 1 이상")
    if not _d(sg.get("next_due_date")): bad.append("next_due_date 날짜 아님 (YYYY-MM-DD, 미국 동부)")
    if _f(sg.get("skip_jump_pct")) <= 0: bad.append("skip_jump_pct 0 이하")
    if sg.get("skip_cap_mode") not in CAP_MODES: bad.append("skip_cap_mode 는 review / proceed3")
    if int(_f(sg.get("fx_avg_months"))) < 1: bad.append("fx_avg_months 1 이상")
    if tot > 0 and tr > 0 and fst > 0 and n >= 1 and fst + tr * (n - 1 - int(_f(sg.get("skips_total")))) > tot * 1.01:
        bad.append("회차 금액 합계가 target_usd_total 보다 큼")
    return bad


def tranche_amount(sg: dict) -> float:
    """이번 회차 금액: 첫 매수는 first_tranche_usd, 그 뒤는 tranche_usd (건너뛴 회차는 맨 뒤로 붙어 같은 금액)"""
    return _f(sg.get("first_tranche_usd")) if int(_f(sg.get("tranches_done"))) == 0 else _f(sg.get("tranche_usd"))


def _to_trading_day(d):
    while not is_trading_day(d): d += timedelta(days=1)
    return d


def next_due_pair(due_str: str, interval: int, today_str: str, grid_str=None):
    """audit-fix 5-5: 다음 회차 = (거래일로 맞추기 전) 격자 날짜 + 간격. 격자는 휴장일 보정에 밀리지 않고 처음 일정 그대로 이어진다.
    반환 (예정일, 격자일). 저장된 격자일이 현재 예정일과 맞지 않으면(메뉴에서 예정일을 직접 고친 경우) 예정일을 기준으로 다시 시작."""
    t = _d(today_str); step = timedelta(days=max(1, int(interval)))
    due = _d(due_str); grid = _d(grid_str)
    if grid is not None and due is not None and _to_trading_day(grid) == due:
        base = grid
    else:
        base = due or t
    g = base + step
    while g <= t: g += step
    return _to_trading_day(g).isoformat(), g.isoformat()


def next_due_after(due_str: str, interval: int, today_str: str, grid_str=None) -> str:
    """다음 회차 날짜 = 격자 날짜(이번 일정 + 간격, 오늘보다 뒤) → 미국 거래일로 맞춤 (5-5: grid_str 로 밀림 방지)"""
    return next_due_pair(due_str, interval, today_str, grid_str)[0]


def _advance_due(sg: dict, today_str: str):
    sg["next_due_date"], sg["due_grid"] = next_due_pair(sg.get("next_due_date"), int(_f(sg.get("interval_days"), 1)), today_str, sg.get("due_grid"))


# ---------------------------------------------------------------- 환율 자료 (공개 일별 종가 + 메리츠 적용환율 기록)
def _state(name):
    return Path(SETTINGS.get("state_dir") or ".") / name


def parse_history_csv(text: str) -> list:
    """FRED CSV(날짜,값 / 빈 값 '.') → [(YYYY-MM-DD, 값)] 오름차순"""
    out = {}
    for line in str(text or "").splitlines():
        parts = [p.strip().strip('"') for p in line.split(",")]
        if len(parts) < 2 or not _d(parts[0]): continue
        try: v = float(parts[1])
        except ValueError: continue
        if v > 0: out[parts[0]] = v
    return sorted(out.items())


def _read_json(p, default):
    try: return json.loads(p.read_text(encoding="utf-8"))
    except Exception: return default


def _write_json(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def parse_history_yahoo(text: str, now=None) -> list:
    """v1.3.8: 야후 v8 chart JSON → [(YYYY-MM-DD, 값)] 오름차순. 날짜는 응답의 exchangeTimezoneName 기준.
    null·0 이하·유한하지 않은 값은 제외, 그 시간대의 오늘과 그 뒤 날짜는 버림(미완성 값). 형식 오류·중복 날짜는 예외."""
    res = json.loads(text)["chart"]["result"][0]
    tz = ZoneInfo(res["meta"]["exchangeTimezoneName"])
    stamps, values = res["timestamp"], res["indicators"]["quote"][0]["close"]
    if len(stamps) != len(values): raise ValueError("야후 날짜·값 개수 불일치")
    today = (now or HIST_NOW()).astimezone(tz).date()
    out = {}
    for ts, v in zip(stamps, values):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0: continue
        d = datetime.fromtimestamp(ts, tz).date()
        if d >= today: continue
        k = d.isoformat()
        if k in out: raise ValueError("야후 중복 날짜 " + k)
        out[k] = float(v)
    return sorted(out.items())


def _cache_provider(c: dict):
    """캐시의 출처 "fred"/"yahoo"/None. provider 키가 없는 예전 캐시는 source 글자로 추정
    (손으로 고친 메모 'FRED ... unreachable, Yahoo 대용' 때문에 yahoo 를 먼저 봄)"""
    if c.get("provider"): return c["provider"]
    src = str(c.get("source") or "").lower()
    if "yahoo" in src: return "yahoo"
    if "fred" in src: return "fred"
    return None


async def _fetch_series(fetch, parse, url, event):
    """한 출처의 전체 시계열 받기·검사. 실패하면 None (오류만 기록)"""
    try:
        closes = parse(await asyncio.to_thread(fetch, url))
        if len(closes) < 100: raise ValueError(f"자료 너무 적음 ({len(closes)}행)")
        return closes
    except Exception as e:
        RL.err(event, e, event_type="external_call")
        return None


async def get_history(today_kst: str, months: int = 36, info=None):
    """(종가 목록 또는 None, 이유). 하루 1번만 받음. 조회 실패 시 최근 캐시로 판단하며 캐시가 없으면 None.
    v1.3.8 선택 순서 (한 번에 한 출처의 전체 시계열만, 이어붙이지 않음):
      1) FRED 가 평균 검사 통과 + 마지막 날짜 10일 이내  2) 야후가 같은 조건
      3) FRED 가 평균 검사 통과(14일 이내)              4) 기존 캐시 (낡았는지는 avg_months 가 판단)
    info(dict)를 주면 provider(사용 출처)와, 오늘 두 출처를 다 받았을 때 alt(비교용 FRED 평균)를 채움."""
    info = {} if info is None else info
    p = _state("fx_usdkrw_history.json")
    c = _read_json(p, {})

    def from_cache(why):
        info["provider"] = _cache_provider(c)
        alt = c.get("alt")
        if isinstance(alt, dict) and alt.get("day") == today_kst:
            info["alt"] = alt            # 오늘 만든 비교값은 캐시로 판단해도 유지 (source_disagree 를 캐시가 우회하지 못하게)
        return [tuple(x) for x in c["closes"]], why

    alt0 = c.get("alt")
    stale_alt = isinstance(alt0, dict) and alt0.get("day") == today_kst and alt0.get("months") != int(months)
    if c.get("fetched_kst") == today_kst and c.get("closes") and not stale_alt:
        return from_cache("cache_today")
    if _HIST["fail_day"] == today_kst and time.time() - _HIST["fail_ts"] < HIST_RETRY_SEC:
        # v1.2.9: 30분 안 다시 받지 않는 것은 유지하되, 캐시가 있으면 그걸로 판단한다.
        # 2026-11-16에 이 분기가 None을 돌려줘 관문 (a)(b)가 둘 다 실패해 건너뛴 것이 원인이다.
        # v1.2.5의 except 블록과 같은 cache_stale 이유를 쓴다.
        if c.get("closes"):
            return from_cache("cache_stale")
        return None, "fetch_failed_recently"

    def usable(series):
        return series is not None and avg_months(series, today_kst, months)[2] is None

    def fresh(series):
        return usable(series) and _d(series[-1][0]) >= _d(today_kst) - timedelta(days=FRESH_DAYS)

    url = str(SETTINGS.get("sgov_fx_history_url") or FX_HISTORY_URL_DEFAULT)
    fred = await _fetch_series(HIST_FETCH, parse_history_csv, url, "sgov_fx_history")
    provider, closes, src, alt = None, None, None, None
    if fresh(fred):
        provider, closes, src = "fred", fred, url
    else:
        yahoo = await _fetch_series(HIST_FETCH_YAHOO, parse_history_yahoo, FX_HISTORY_URL_YAHOO, "sgov_fx_history_yahoo")
        if fresh(yahoo):
            provider, closes, src = "yahoo", yahoo, FX_HISTORY_URL_YAHOO
            if usable(fred):   # 둘 다 받았고 FRED 가 14일 이내 → 두 평균의 (a) 판정 비교용 (비교는 gate_inputs)
                alt = {"day": today_kst, "provider": "fred", "months": int(months), "avg": avg_months(fred, today_kst, months)[0]}
        elif usable(fred):
            provider, closes, src = "fred", fred, url

    if provider is None:       # 4) 새로 쓸 자료 없음 → 검사에 걸린 자료는 저장하지 않고 기존 캐시
        _HIST.update(fail_ts=time.time(), fail_day=today_kst)
        if fred is not None and c.get("closes"):   # FRED 수신 자체는 성공 → 수신일만 남김 (자료·fetched_kst 그대로)
            c["primary_ok_kst"] = today_kst
            _write_json(p, c)
        # v1.2.5: 최신 일별 종가가 전날 캐시에 남아 있을 수 있으므로 조회 실패 시 사용.
        if c.get("closes"):
            return from_cache("cache_stale")
        return None, "fetch_failed"

    # v1.2.9: 새로 받은 자료가 기존 캐시보다 오래됐으면(FRED 지연 등) 캐시를 덮지 않는다.
    # v1.3.8: 이 규칙은 같은 출처 안에서만. 출처가 바뀔 때는 위 선택 순서를 따른다 (야후에 고정되지 않게).
    # closes는 오름차순 정렬돼 있고, 날짜는 ISO 문자열이라 문자열 비교가 날짜 비교와 같다.
    if c.get("closes") and _cache_provider(c) == provider and closes[-1][0] < c["closes"][-1][0]:
        changed = False
        if fred is not None:
            c["primary_ok_kst"] = today_kst; changed = True
        if alt is not None:
            c["alt"] = alt; changed = True
        if changed: _write_json(p, c)
        RL.ev("external_call", "sgov_fx_history", "ok", "cache_newer", actor="scheduler", rows=len(c["closes"]), last=c["closes"][-1][0], provider=provider)
        return from_cache("cache_newer")
    data = {"fetched_kst": today_kst, "source": src.split("?")[0], "provider": provider,
            "primary_ok_kst": today_kst if fred is not None else str(c.get("primary_ok_kst") or ""), "closes": closes}
    if alt is not None: data["alt"] = alt
    _write_json(p, data)
    RL.ev("external_call", "sgov_fx_history", "ok", None, actor="scheduler", rows=len(closes), last=closes[-1][0], provider=provider)
    info["provider"] = provider
    if alt is not None: info["alt"] = alt
    return closes, "fetched"


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year; m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def avg_months(closes, today_str: str, months: int):
    """(평균, 개수, 이유). 기간이 모자라거나 최근 자료가 없으면 (None, n, 이유) — 모자란 자료로 평균 내지 않음"""
    if not closes: return None, 0, "no_history"
    t = _d(today_str); start = _add_months(t, -int(months))
    win = [(d, v) for d, v in closes if start.isoformat() <= d <= today_str]
    n = len(win)
    if n < int(months) * 15: return None, n, "history_short"
    if _d(win[0][0]) > start + timedelta(days=31): return None, n, "history_start_late"
    if _d(win[-1][0]) < t - timedelta(days=14): return None, n, "history_stale"
    return sum(v for _, v in win) / n, n, None


def record_rate(day: str, rate: float):
    """메리츠 적용환율을 날짜별로 남김 (관문 (b) 7일 전 비교용, 최근 60일만)"""
    p = _state("fx_applied_rates.json")
    d = _read_json(p, {})
    if not isinstance(d, dict): d = {}
    d[day] = round(float(rate), 4)
    keep = sorted(d)[-60:]
    _write_json(p, {k: d[k] for k in keep})


def _on_or_before(pairs: dict, target: date, tol: int):
    for i in range(tol + 1):
        k = (target - timedelta(days=i)).isoformat()
        if k in pairs: return k, float(pairs[k])
    return None, None


def weekly_jump(rate_today: float, today_kst: str, closes):
    """(오른 %, 기준, 비교 날짜). 1순위: 메리츠 적용환율 기록(같은 기준). 2순위: 공개 종가끼리 (최근 종가 vs 그 7일 전).
    둘 다 없으면 (None, "no_reference", None) → 관문 (b) 실패"""
    t = _d(today_kst)
    snaps = _read_json(_state("fx_applied_rates.json"), {})
    k, r = _on_or_before(snaps if isinstance(snaps, dict) else {}, t - timedelta(days=7), REF_TOLERANCE_DAYS)
    if r and r > 0:
        return (rate_today - r) / r * 100.0, "meritz", k
    if closes:
        hist = dict(closes)
        last = [d for d, _ in closes if d <= today_kst]
        if last and _d(last[-1]) >= t - timedelta(days=10):
            lk = last[-1]; k2, r2 = _on_or_before(hist, _d(lk) - timedelta(days=7), REF_TOLERANCE_DAYS)
            if r2 and r2 > 0:
                return (hist[lk] - r2) / r2 * 100.0, "history", f"{k2}→{lk}"
    return None, "no_reference", None


async def gate_inputs(client, sg: dict, today_kst: str) -> dict:
    """관문 판단에 쓰는 값 모으기 (조회만). 어떤 실패도 예외 대신 값 None 으로 → 관문 실패 = 매수 없음"""
    out = {"rate": None, "avg": None, "avg_n": 0, "avg_why": None, "jump": None, "jump_basis": None, "jump_ref": None}
    months = int(_f(sg.get("fx_avg_months"), 36))
    info = {}
    closes, hwhy = await get_history(today_kst, months, info)
    out["provider"] = info.get("provider")
    try:
        r = await asyncio.to_thread(client.api.fx_applied_rate)
        rate = float(r.get("rate"))
        if not math.isfinite(rate) or rate <= 0: raise ValueError("rate<=0")
        out["rate"] = rate; record_rate(today_kst, rate)
    except Exception as e:
        RL.err("sgov_fx_rate", e, event_type="external_call"); out["rate_why"] = "rate_error"
    if closes is None:
        out["avg_why"] = hwhy
    else:
        out["avg"], out["avg_n"], out["avg_why"] = avg_months(closes, today_kst, months)
    alt = info.get("alt")
    if alt and out["rate"] and out["avg"]:
        out["used_avg"], out["alt_avg"], out["alt_provider"] = out["avg"], float(alt["avg"]), alt["provider"]
        if (out["rate"] < out["avg"]) != (out["rate"] < out["alt_avg"]):   # v1.3.8: 두 출처의 (a) 판정이 다름 → 건너뜀
            out["avg"], out["avg_why"] = None, "source_disagree"
    if out["rate"]:
        out["jump"], out["jump_basis"], out["jump_ref"] = weekly_jump(out["rate"], today_kst, closes)
    return out


def eval_gates(gi: dict, x_pct: float) -> dict:
    """관문 (a)(b) 결과. 값이 없으면 그 관문은 실패 (안전 쪽)"""
    rate, avg, jump = gi.get("rate"), gi.get("avg"), gi.get("jump")
    a_ok = bool(rate and avg and rate < avg)
    b_ok = bool(jump is not None and jump < float(x_pct))
    a_why = None if a_ok else ("rate_error" if not rate else (gi.get("avg_why") or "no_avg") if not avg else "rate_not_below_avg")
    b_why = None if b_ok else ("no_reference" if jump is None else "weekly_jump")
    return {"a_ok": a_ok, "b_ok": b_ok, "a_why": a_why, "b_why": b_why}


# ---------------------------------------------------------------- 회차 판단 (적립 판단과 별개의 순수 함수)
def sgov_precheck(sg: dict, today_str: str):
    """관문 전에 걸러지는 경우 → 이유 문자열, 판단할 차례면 None"""
    if not sg.get("enabled"): return "disabled"
    if sgov_problems(sg): return "config_problem"
    if int(_f(sg.get("tranches_done"))) >= int(_f(sg.get("tranches_total"))): return "complete"
    if sg.get("last_exec_date") == today_str: return "done_today"
    due = _d(sg.get("next_due_date"))
    if not due or _d(today_str) < due: return "not_due"
    if not is_trading_day(_d(today_str)): return "not_trading_day"
    if not calendar_known(_d(today_str)): return "calendar_out_of_range"   # audit-fix 5-6: 휴장일 표에 없는 연도 → 휴장 여부를 모르므로 주문 안 함 + 알림
    if sg.get("review_hold"): return "review_hold"
    return None


def sgov_decide(sg: dict, gates: dict) -> dict:
    """관문 결과 + 연속 건너뜀 설정 → {"action": buy/skip_a/skip_b, "override_b": bool}"""
    if not gates["a_ok"]: return {"action": "skip_a", "override_b": False, "why": gates["a_why"]}
    if gates["b_ok"]: return {"action": "buy", "override_b": False, "why": None}
    if sg.get("skip_cap_mode") == "proceed3" and int(_f(sg.get("skip_streak_b"))) >= 2:
        return {"action": "buy", "override_b": True, "why": "proceed3_third"}
    return {"action": "skip_b", "override_b": False, "why": gates["b_why"]}


def apply_skip(sg: dict, kind: str, today_str: str):
    """건너뜀: 그 회차를 맨 뒤에 붙임 (tranches_total +1), 다음 예정일은 원래 간격대로 — 다음 회차에 몰아 사지 않음"""
    sg["tranches_total"] = int(_f(sg.get("tranches_total"))) + 1
    sg["skips_total"] = int(_f(sg.get("skips_total"))) + 1
    sg["skip_streak"] = int(_f(sg.get("skip_streak"))) + 1
    if kind == "b": sg["skip_streak_b"] = int(_f(sg.get("skip_streak_b"))) + 1   # (a) 건너뜀은 proceed3 횟수에 안 셈
    _advance_due(sg, today_str)
    sg["last_exec_date"] = today_str
    if sg.get("skip_cap_mode", "review") == "review" and sg["skip_streak"] >= 3:
        sg["review_hold"] = True


ORDER_BUFFER_PCT = 10.0   # 시장가 주문 때 메리츠가 따지는 여유 (근거 2: 관측 범위 5.3% 초과·10.3% 이하 — 10%로 잡으면 안전 쪽)


def buy_plan(sg: dict, price: float, buffer_pct: float, cash_usd=None) -> dict:
    """정수 주 수량 + 시장가 주문 여유 포함 필요 달러. 남은 돈은 SGOV 대기 달러로 넘김.
    메리츠 시장가 매수는 주문가능금액을 수량×가격×(1+약 10%)로 따져서, 1% 여유만으로는 주문이 거절된다 (2026-11-16 실측: 45주·44주 거절, 42주 접수).
    수량 = min(회차금 기준 int(budget // price), 현금 기준 int(cash_usd // (price × 1.10))). cash_usd 가 None 이면 회차금 기준만 (미리보기용)."""
    budget = round(tranche_amount(sg) + max(0.0, _f(sg.get("wait_usd"))), 4)
    q = int((budget + 1e-9) // price) if price > 0 else 0            # 1e-9: 정확한 배수에서 1주 모자라지 않게
    if cash_usd is not None and price > 0:
        q = min(q, int((max(0.0, float(cash_usd)) + 1e-9) // (price * (1 + ORDER_BUFFER_PCT / 100.0))))
    need = round(q * price * (1 + ORDER_BUFFER_PCT / 100.0), 2)
    return {"budget": budget, "qty": q, "need": need, "left": max(0.0, round(budget - q * price, 4))}


def apply_buy(sg: dict, plan: dict, today_str: str):
    sg["tranches_done"] = int(_f(sg.get("tranches_done"))) + 1
    sg["wait_usd"] = max(0.0, plan["left"])
    sg["skip_streak"] = 0; sg["skip_streak_b"] = 0
    _advance_due(sg, today_str)
    sg["last_exec_date"] = today_str


async def save_sgov_progress(sg: dict):
    """회차 판단 결과만 최신 설정에 씀 (메뉴에서 바꾼 X·모드·켜짐은 그대로, 장부는 체결 반영이 씀)"""
    fresh = await DcaConfigManager.load(); fsg = sgov_block(fresh)
    for k in PROGRESS_KEYS:
        if k in sg: fsg[k] = copy.deepcopy(sg[k])
    await DcaConfigManager.save(fresh)


def _kst_day():
    return datetime.now(KST_TZ).strftime("%Y-%m-%d")


def _gate_txt(gi, g, x, months=36):
    # 표시만: 어느 관문이 통과/걸림인지 줄 맨 앞에 붙임 (판단 식은 eval_gates 그대로)
    a_mark = "✅ 통과" if g["a_ok"] else "⛔ 걸림"
    b_mark = "✅ 통과" if g["b_ok"] else "⛔ 걸림"
    a = f"(a) {a_mark} — 적용환율 {gi['rate']:.2f} {'<' if g['a_ok'] else '≥'} {int(months)}개월 평균 {gi['avg']:.2f}" if gi.get("rate") and gi.get("avg") \
        else (f"(a) {a_mark} — 두 환율 자료의 판정이 다름 ({g['a_why']}) → 안전하게 건너뜀" if g["a_why"] == "source_disagree"
              else f"(a) {a_mark} — 자료 없음 ({g['a_why']}) → 안전하게 건너뜀")
    b = f"(b) {b_mark} — 7일 전 대비 {gi['jump']:+.2f}% (기준 {x:g}% {'미만' if g['b_ok'] else '이상'}, {gi.get('jump_basis')})" if gi.get("jump") is not None \
        else f"(b) {b_mark} — 7일 전 환율 없음 → 건너뜀"
    return a, b


def _alert(kind: str, day: str, text: str):
    """v1.2.7: SGOV 알림 1개 → bridge 알림 파일 (비서봇이 자기 방으로 보냄). 4번 방으로는 보내지 않음.
    문구(text)는 예전 send_panel 에 넘기던 것 그대로. 실패해도 예외를 밖으로 내지 않음 (회차 판단·예약·저장에 영향 없음)"""
    try:
        BR.write_alert(BR.bridge_dir(SETTINGS), kind, day, text)
    except Exception as e:
        RL.err("sgov_alert", e, event_type="external_call", kind=kind)


# ---------------------------------------------------------------- 하루 단계 (main.execute_us_step 이 적립 매수 전에 부름)
async def sgov_step(client, order_fn, today_str: str, live: bool) -> dict:
    """SGOV 회차 1번 판단·주문. 돌려줌 {"reserve": 적립 매수가 쓰면 안 되는 달러, "logs": [...]}.
    어떤 예외도 밖으로 내보내지 않음 → SGOV 문제로 NKE/QLD 매수가 멈추지 않음."""
    out = {"reserve": 0.0, "logs": []}
    try:
        cfg = await DcaConfigManager.load()
        raw = json.dumps(cfg.get("sgov"), sort_keys=True, ensure_ascii=False)
        sg = sgov_block(cfg)
        if json.dumps(sg, sort_keys=True, ensure_ascii=False) != raw: await DcaConfigManager.save(cfg)   # 빠진 기본값만 채워 저장
        sym = sg["symbol"]
        out["reserve"] = max(0.0, _f(sg.get("wait_usd")))          # (i) 대기 달러는 늘 SGOV 몫
        pre = sgov_precheck(sg, today_str)
        if pre:
            if pre == "config_problem" and RL.once("sgov|config_problem"):
                RL.ev("decision", "sgov_tranche", "skipped", "config_problem", actor="scheduler", n=len(sgov_problems(sg)))
                _alert("config_problem", today_str, "⚠️ [SGOV 설정 확인 필요 — 회차 판단 안 함]\n" + "\n".join("• " + b for b in sgov_problems(sg)))
            elif pre == "review_hold" and RL.once("sgov|review_hold"):
                RL.ev("decision", "sgov_tranche", "skipped", "review_hold", actor="scheduler", streak=sg.get("skip_streak"))
                _alert("review_hold", today_str, "⏸️ [SGOV 재점검 대기 — 매수 안 함]\n• 3회 연속 건너뛰어 회차를 멈췄습니다 (강제 매수 없음).\n"
                           "• 규칙·환율 자료·남은 일정을 확인한 뒤 SGOV 메뉴에서 '재점검 완료'를 눌러 주세요.")
            elif pre == "calendar_out_of_range" and RL.once("sgov|calendar_out_of_range"):
                RL.ev("decision", "sgov_tranche", "skipped", "calendar_out_of_range", actor="scheduler")
                _alert("calendar_range", today_str, "⚠️ [SGOV 휴장일 표 범위 밖 — 회차 판단·주문 안 함]\n• 휴장일 표(t_core.US_CLOSED)에 이 연도가 없어 오늘이 휴장일인지 알 수 없습니다.\n• 표를 새 연도로 늘린 뒤 다시 켜지거나 다음 회차에 진행됩니다 (건너뜀 아님, 회차 그대로).")
            elif pre not in ("disabled", "not_due", "done_today", "complete"):
                RL.count("sgov_skip:" + pre)
            return out
        n_now = int(_f(sg.get("tranches_done"))) + 1; n_tot = int(_f(sg.get("tranches_total")))
        if _DEFER["day"] == today_str:
            # audit-fix 5-4: 오늘 달러 부족으로 미룸 → 메시지는 이미 보냈으니 오늘은 다시 확인하지 않고, 잡아 둔 예약만 유지
            RL.count("sgov_skip:usd_deferred_today")
            out["reserve"] = max(out["reserve"], _DEFER["reserve"])
            return out
        x = _f(sg.get("skip_jump_pct"), 1.5)
        gi = await gate_inputs(client, sg, _kst_day())
        g = eval_gates(gi, x)
        dec = sgov_decide(sg, g)
        a_txt, b_txt = _gate_txt(gi, g, x, _f(sg.get("fx_avg_months"), 36))
        sg["last_decision"] = {"date": today_str, "action": dec["action"], "why": dec.get("why"), "rate": gi.get("rate"),
                               "avg": round(gi["avg"], 4) if gi.get("avg") else None,
                               "jump": round(gi["jump"], 4) if gi.get("jump") is not None else None, "basis": gi.get("jump_basis"),
                               "provider": gi.get("provider")}
        aref = RL.audit("sgov_decision_input", sym=sym, n=n_now, total=n_tot, x=x, mode=sg.get("skip_cap_mode"),
                        streak=sg.get("skip_streak"), streak_b=sg.get("skip_streak_b"), **{k: v for k, v in gi.items() if k != "closes"})
        if dec["action"] in ("skip_a", "skip_b"):
            kind = "a" if dec["action"] == "skip_a" else "b"
            apply_skip(sg, kind, today_str)
            await save_sgov_progress(sg)
            RL.ev("decision", "sgov_tranche", "skipped", f"gate_{kind}:{dec.get('why')}", actor="scheduler", audit_ref=aref,
                  streak=sg["skip_streak"], hold=sg.get("review_hold"))
            msg = (f"⏭️ [SGOV {n_now}회차 건너뜀 — 매수 없음]\n• {a_txt}\n• {b_txt}\n"
                   f"• 이 회차는 맨 뒤로 붙였습니다 (전체 {sg['tranches_total']}회). 다음 회차에 몰아 사지 않습니다.\n"
                   f"• 다음 예정일: {sg['next_due_date']} (미국 동부) · 연속 건너뜀 {sg['skip_streak']}회")
            if sg.get("review_hold"): msg += "\n3회 연속 → 재점검 대기로 멈춤 (SGOV 메뉴에서 '재점검 완료')"
            elif sg.get("skip_cap_mode") == "proceed3" and int(_f(sg.get("skip_streak_b"))) >= 2:
                msg += "\n• 다음 회차는 (a)만 통과하면 (b)에 걸려도 삽니다 (3회째 규칙)."
            _alert("skip", today_str, msg)
            return out
        # ---- 관문 통과 → (ii) 이 회차 달러를 먼저 예약
        buf = float(SETTINGS.get("buy_cash_buffer_pct", 10.0))
        try: price = float(await client.get_current_price(sym) or 0.0)
        except Exception as pe: price = 0.0; RL.err("sgov_price", pe, event_type="external_call")
        out["reserve"] = round(tranche_amount(sg) + max(0.0, _f(sg.get("wait_usd"))) + tranche_amount(sg) * buf / 100.0, 2)
        if price <= 0:
            if RL.once("sgov|price"):
                RL.ev("decision", "sgov_tranche", "skipped", "price_zero_deferred", actor="scheduler")
                _alert("price_deferred", today_str, f"⏳ [SGOV {n_now}회차 미룸]\n• 현재가 조회 실패 — 오늘은 주문 안 함, 다음 거래일 다시 확인 (건너뜀 아님)")
            return out
        usd_before = float(await client.get_buying_power("USD") or 0.0)   # v1.2.9: 수량이 현금에 맞춰지므로 buy_plan 보다 먼저 조회
        plan = buy_plan(sg, price, buf, usd_before)
        out["reserve"] = round(plan["need"] + plan["left"], 2)
        if live:
            try: bq = float((await client.get_symbol_holdings(sym)).get("qty") or 0.0)
            except Exception: bq = None
            lq = _f(sg["ledger"].get("qty"))
            if bq is None or abs(bq - lq) > 1e-6:
                fail_reasons[sym] = f"SGOV 장부 {lq:g}주 ≠ 메리츠 {bq if bq is not None else '?'}주"
                if RL.once("sgov|ledger_mismatch"):
                    RL.ev("decision", "sgov_tranche", "skipped", "ledger_mismatch", actor="scheduler", audit_ref=aref)
                    _alert("ledger_mismatch", today_str, f"⛔ [SGOV 오늘 주문 안 함]\n• {fail_reasons[sym]}\n• 입고·수동 매매·체결 누락을 확인해 주세요. (건너뜀 아님, 회차 그대로)")
                return out
        if plan["qty"] <= 0 and plan["budget"] < price:
            # 회차금 자체가 1주 값보다 적을 때만 주문 없이 회차 완료 (v1.2.9: 여유 때문에 수량 0이 된 경우는 아래 달러 부족 미룸으로)
            apply_buy(sg, plan, today_str); await save_sgov_progress(sg)
            RL.ev("decision", "sgov_tranche", "ok", "carry_no_order", actor="scheduler", audit_ref=aref)
            _carry_txt = f"↪SGOV {n_now}회차: 1주(${price:.2f})보다 적어 주문 없이 대기 달러 ${sg['wait_usd']:.2f} 로 넘김"
            if live: _alert("buy", today_str, _carry_txt)
            else: out["logs"].append(_carry_txt)
            out["reserve"] = round(_f(sg["wait_usd"]), 2)
            return out
        if plan["qty"] <= 0 or usd_before < plan["need"]:
            # 달러 부족: SGOV 는 미룸(건너뜀 아님, 예정일 그대로). 예약은 유지 → 적립 매수는 남은 달러로만 (부족하면 그날 쉼)
            # v1.2.9: 수량 0(회차금 ≥ 1주 값인데 10% 여유 때문에 0주)도 여기로 — need 가 0이라 안내에는 1주 필요액을 보여줌. 회차 완료·예정일 변경 없음.
            need_txt = plan["need"] if plan["qty"] > 0 else round(price * (1 + ORDER_BUFFER_PCT / 100.0), 2)
            fail_reasons[sym] = f"SGOV 달러 부족 (필요 ${need_txt:.2f} / 보유 ${usd_before:.2f})"
            _DEFER.update(day=today_str, ts=time.time(), reserve=out["reserve"], tries=(_DEFER["tries"] + 1 if _DEFER["day"] == today_str else 1))   # audit-fix 5-4
            if RL.once("sgov|usd_insufficient"):
                RL.ev("decision", "sgov_tranche", "skipped", "usd_insufficient_deferred", actor="scheduler", audit_ref=aref)
                _alert("usd_deferred", today_str, f"⏳ [SGOV {n_now}회차 미룸 — 달러 부족]\n• 필요 ${need_txt:.2f} / 보유 ${usd_before:.2f}\n"
                           f"• 건너뜀이 아니라 미룸입니다 (예정일 그대로, 오늘은 다시 확인하지 않고 다음 거래일 다시 확인).\n• SGOV 몫을 먼저 떼어 두어 적립 매수는 남은 달러로만 합니다.")
            return out
        if not (await DcaConfigManager.load()).get("is_master_active", False):
            RL.ev("decision", "sgov_tranche", "skipped", "master_turned_off", actor="scheduler"); return out
        RL.ev("decision", "sgov_tranche", "ok", "override_b" if dec["override_b"] else None, actor="scheduler", audit_ref=aref,
              qty=plan["qty"], n=n_now)
        try:
            await order_fn("sgov", sym, "buy", plan["qty"], f"sg_{today_str}_{n_now}", client, price)
        except Exception as oe:
            sg2 = sgov_block(await DcaConfigManager.load()); sg2["last_exec_date"] = today_str
            await save_sgov_progress(sg2)            # 거절·응답 없음 모두 오늘은 다시 주문하지 않음 (회차·예정일 그대로)
            _alert("order_failed", today_str, f"⚠️ [SGOV {n_now}회차 주문 안 됨]\n• {str(oe)[:160]}\n• 오늘은 다시 주문하지 않습니다. 응답이 끊긴 경우 체결됐을 수 있으니 메리츠 앱에서 확인해 주세요.")
            return out
        spent = round(plan["qty"] * price * (1 + buf / 100.0), 2)
        apply_buy(sg, plan, today_str); await save_sgov_progress(sg); fail_reasons.pop(sym, None)
        try: usd_after = float(await client.get_buying_power("USD") or 0.0)
        except Exception: usd_after = usd_before
        already = min(spent, max(0.0, usd_before - usd_after))     # 증권사가 이미 뺀 만큼은 예약에서 뺌 (두 번 막지 않게)
        out["reserve"] = round(max(0.0, spent - already) + _f(sg["wait_usd"]), 2)
        _buy_txt = (f"🛒 SGOV {n_now}/{sg['tranches_total']}회차: {plan['qty']}주 시장가 매수 (회차 예산 ${plan['budget']:.2f}"
                    f"{' · 7일 상승 기준 무시(3회째 진행)' if dec['override_b'] else ''}) · 다음 {sg['next_due_date']}")
        if live: _alert("buy", today_str, _buy_txt)
        else: out["logs"].append(_buy_txt)
    except Exception as e:
        RL.err("sgov_step", e, event_type="decision")
    return out


# ---------------------------------------------------------------- 아침 환전 금액에 SGOV 몫 더하기 (main.dca_fx_plan 이 부름)
async def sgov_fx_need(client, cfg: dict, kst_day: str) -> float:
    """오늘 밤 미국장에 SGOV 회차가 있고 관문을 지금 통과하면 회차 금액 + 대기 달러. 아니면 0. 예외는 0 (환전 쪽을 막지 않음)"""
    try:
        sg = sgov_block(copy.deepcopy(cfg))
        if sgov_precheck(sg, kst_day): return 0.0
        g = eval_gates(await gate_inputs(client, sg, kst_day), _f(sg.get("skip_jump_pct"), 1.5))
        if sgov_decide(sg, g)["action"] != "buy": return 0.0
        # audit-fix 5-3: 저녁 주문은 수량×가격×(1+ORDER_BUFFER_PCT%) 만큼 달러를 요구하므로 아침 환전액에도 같은 여유를 얹는다
        #   (여유 없이 환전하면 저녁에 '달러 부족 미룸'이 난다)
        return round((tranche_amount(sg) + max(0.0, _f(sg.get("wait_usd")))) * (1 + ORDER_BUFFER_PCT / 100.0), 2)
    except Exception as e:
        RL.err("sgov_fx_need", e, event_type="decision"); return 0.0


async def sgov_daily_refresh(client, now_kst=None):
    """낮(한국 09:00~15:30 평일) 하루 1번: 공개 환율 자료 받기 + 메리츠 적용환율 기록 (조회만, 주문·환전 없음)"""
    now = (now_kst or datetime.now(KST_TZ)).astimezone(KST_TZ)
    day, hm = now.strftime("%Y-%m-%d"), now.strftime("%H:%M")
    if now.weekday() >= 5 or not ("09:00" <= hm <= "15:30") or _DAILY["day"] == day: return
    cfg = DcaConfigManager.read_sync()
    if not (cfg.get("sgov") or {}).get("enabled"): return
    _DAILY["day"] = day
    try: await gate_inputs(client, sgov_block(cfg), day)
    except Exception as e: RL.err("sgov_daily_refresh", e, event_type="external_call")


# ---------------------------------------------------------------- 화면 (텔레그램 조작판)
def sgov_panel_line(cfg: dict) -> str:
    sg = cfg.get("sgov") if isinstance(cfg.get("sgov"), dict) else {}
    if not sg.get("enabled"): return " • SGOV 회차 적립: 꺼짐"
    lg = sg.get("ledger") or {}
    return (f" • SGOV 회차 적립: {int(_f(sg.get('tranches_done')))}/{int(_f(sg.get('tranches_total')))}회 · 다음 {sg.get('next_due_date') or '-'}"
            f" · 보유 {_f(lg.get('qty')):g}주" + (" · 재점검 대기" if sg.get("review_hold") else ""))


def build_sgov_view(cfg: dict, notice: str = ""):
    sg = sgov_block(copy.deepcopy(cfg)); lg = sg["ledger"]
    x, mode = _f(sg.get("skip_jump_pct"), 1.5), sg.get("skip_cap_mode", "review")
    q, pr = _f(lg.get("qty")), _f(lg.get("principal"))
    ld = sg.get("last_decision") or {}
    act = {"buy": "매수", "skip_a": "건너뜀 (a 평균 환율)", "skip_b": "건너뜀 (b 7일 상승)"}.get(ld.get("action"), "-")
    probs = sgov_problems(sg)
    lines = [
        f"[SGOV 달러 단기 회차 적립 ({BOT_VERSION})]",
        f"· 상태: {'켜짐' if sg.get('enabled') else '꺼짐'}" + (" · 재점검 대기 (매수 멈춤)" if sg.get("review_hold") else ""),
        f"· 회차: {int(_f(sg.get('tranches_done')))}/{int(_f(sg.get('tranches_total')))}회 완료 · 간격 {int(_f(sg.get('interval_days')))}일 · 건너뜀 누적 {int(_f(sg.get('skips_total')))}회",
        f"· 다음 예정일: {sg.get('next_due_date') or '-'} (미국 동부) · 이번 회차 ${tranche_amount(sg):,.2f}",
        f"· 연속 건너뜀: {int(_f(sg.get('skip_streak')))}회 (7일 상승 연속 {int(_f(sg.get('skip_streak_b')))}회)",
        "─────────────────",
        "[건너뜀 규칙 — 다음 회차 판단부터 적용, 바꿔도 바로 사지 않음]",
        f" • (a) 회차 날 적용환율이 최근 {int(_f(sg.get('fx_avg_months'), 36))}개월 평균보다 낮아야 매수 (적용환율=메리츠 API 값, 평균=공개 USD/KRW 일별 자료 평균, FRED 우선·안 되면 야후 — 출처·기준이 달라 같은 잣대가 아님)",
        f" • (b) 7일 전보다 {x:g}% 이상 오르면 건너뜀 (X = {x:g}%)",
        f" • 연속 건너뜀: {CAP_MODES.get(mode, mode)}",
        " • 건너뛴 회차는 맨 뒤로 붙임 (다음 회차에 몰아 사지 않음) — 총 매수 횟수가 계획보다 늘어난다 (총 회차 수 +1)",
        "─────────────────",
        "[SGOV 장부 — NKE/QLD 적립과 따로]",
        f" • 보유 {q:g}주 · 원금 ${pr:,.2f} · 평단 ${(pr / q if q > 1e-9 else 0):.4f}",
        f" • 분배금 누적 ${_f(lg.get('distributions_usd')):,.2f} · SGOV 대기 달러 ${_f(sg.get('wait_usd')):,.2f} (다음 회차에 재투자)",
        f" • 최근 판단: {ld.get('date') or '-'} {act}" + (f" · 환율 {ld['rate']:.2f} / 평균 {ld['avg']:.2f}" if ld.get("rate") and ld.get("avg") else "")
        + (f" · 7일 {ld['jump']:+.2f}%" if ld.get("jump") is not None else "")
        + (f" · 평균 자료 {ld['provider']}" if ld.get("provider") else ""),
    ]
    if probs: lines += ["설정 확인 필요:"] + ["   · " + p for p in probs[:5]]
    if notice: lines = [notice, ""] + lines
    kb = [[{"text": ("[선택] " if abs(v - x) < 1e-9 else "") + f"X {v:g}%", "callback_data": f"sgovx_{v:g}"} for v in SKIP_X_CHOICES[:3]],
          [{"text": ("[선택] " if abs(v - x) < 1e-9 else "") + f"X {v:g}%", "callback_data": f"sgovx_{v:g}"} for v in SKIP_X_CHOICES[3:]]]
    for m, label in CAP_MODES.items():
        kb.append([{"text": ("[선택] " if m == mode else "") + label, "callback_data": f"sgovmode_{m}"}])
    if sg.get("review_hold"):
        kb.append([{"text": "재점검 완료 · 다음 회차부터 다시 판단", "callback_data": "sgov_review_ok"}])
    kb.append([{"text": "분배금 기록", "callback_data": "sgov_dist"},
               {"text": "SGOV 끄기" if sg.get("enabled") else "SGOV 켜기", "callback_data": "sgov_toggle"}])
    kb.append([{"text": "새로고침", "callback_data": "sgov"}, {"text": "관제탑", "callback_data": "panel"}])
    return "\n".join(lines), kb


async def sgov_menu_set(key: str, value):
    """메뉴에서 바꾸는 값만 저장 (주문·판단 없음)"""
    fresh = await DcaConfigManager.load(); sg = sgov_block(fresh)
    before = sg.get(key); sg[key] = value
    if key == "review_hold" and value is False: sg["skip_streak"] = 0; sg["skip_streak_b"] = 0
    await DcaConfigManager.save(fresh)
    RL.ev("state_change", "sgov_" + key, "ok", None, actor="user", before=before, after=value)
    return fresh


async def sgov_add_distribution(amount: float):
    """분배금(달러) 기록 → SGOV 장부 분배금 누적 + SGOV 대기 달러 (다음 회차에 재투자). 적립 쪽 달러가 아님"""
    fresh = await DcaConfigManager.load(); sg = sgov_block(fresh)
    sg["ledger"]["distributions_usd"] = round(_f(sg["ledger"].get("distributions_usd")) + amount, 4)
    sg["wait_usd"] = round(_f(sg.get("wait_usd")) + amount, 4)
    await DcaConfigManager.save(fresh)
    RL.ev("state_change", "sgov_distribution", "ok", None, actor="user", audit_ref=RL.audit("sgov_distribution", usd=amount))
    return fresh


async def sgov_preview_lines(client, cfg: dict, today_et: str) -> list:
    """--check 용 미리보기 (주문·설정 저장 없음. 단 gate_inputs 가 환율 캐시·적용환율 기록 파일은 쓸 수 있음)"""
    sg = sgov_block(copy.deepcopy(cfg)); sym = sg["symbol"]
    out = [f"- SGOV 회차 적립: {'켜짐' if sg.get('enabled') else '꺼짐'} · {int(_f(sg.get('tranches_done')))}/{int(_f(sg.get('tranches_total')))}회"
           f" · 다음 {sg.get('next_due_date') or '-'} · X {_f(sg.get('skip_jump_pct'), 1.5):g}% · {sg.get('skip_cap_mode')}"
           f" · 장부 {_f(sg['ledger'].get('qty')):g}주 · 대기 ${_f(sg.get('wait_usd')):.2f}"]
    for p in sgov_problems(sg): out.append("  " + p)
    pre = sgov_precheck(sg, today_et)
    gi = await gate_inputs(client, sg, _kst_day())
    g = eval_gates(gi, _f(sg.get("skip_jump_pct"), 1.5))
    a, b = _gate_txt(gi, g, _f(sg.get("skip_jump_pct"), 1.5), _f(sg.get("fx_avg_months"), 36))
    out += ["  " + a, "  " + b, f"  평균 자료 출처: {gi.get('provider') or '미확인'}"]
    if pre:
        out.append(f"  → 오늘 계획: 판단 없음 ({pre})")
        return out
    dec = sgov_decide(sg, g)
    if dec["action"] != "buy":
        out.append(f"  → 오늘 계획: 건너뜀 {dec['action']} ({dec.get('why')}) — 맨 뒤로 붙임, 주문 없음")
        return out
    try:
        p = float(await client.get_current_price(sym) or 0)
        plan = buy_plan(sg, p, float(SETTINGS.get("buy_cash_buffer_pct", 10.0)))
        out.append(f"  → 오늘 계획: {sym} {plan['qty']}주 매수 (회차 ${plan['budget']:.2f}, 필요 ${plan['need']:.2f}, 남은 ${plan['left']:.2f} 대기)"
                   + (" · 7일 상승 기준 무시(3회째)" if dec["override_b"] else ""))
    except Exception as e:
        out.append(f"  {sym} 시세 조회 실패 {e}")
    return out
