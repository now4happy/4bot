#!/usr/bin/env python3
# =====================================================================
# FILE: meritz_dca_bot/main.py   (MERITZ_DCA vNEXT)
# vNEXT (2026-12-26, app-fix247): bridge snapshot 에 판단 시각 설정(order_window_et, 뉴욕)을 추가. 기록만, 매매 불변.
# vNEXT (2026-12-26, app-fix238): SGOV 예정일 전날까지는 잔고·장부 일치, 체결·대기 0건일 때만 daily_check 판단을 skip(not_due)으로 남김. 매매 불변.
# vNEXT (2026-12-26, app-fix236):SGOV 당일 기초·체결을 파일(sgov_day.json)에 남겨 재시작 뒤에도 유지, 마지막 판단·다음 예정일을 daily_check 에 추가. 매매 불변.
# v1.5.3 (2026-12-21): 자동환전 8433(환율 재조회 거절, 환전 미실행 확정)도 3099처럼 6분 뒤 재시도(하루 최대 3회). 불확실 알림에 오류 문구 추가
# v1.5.2 (2026-12-19): 자동환전 실패·불확실 시 bridge 알림(→ 5번 방) 즉시 발송. 환전 판단·재시도 규칙 변경 없음
# v1.4.9 (2026-12-14): SGOV 전용 실행 경로와 두 진입점 공용 잠금
# (수정: 2026-12-04, dca-bugs): 휴장일 미진행 알람 오동작 수정 · 분배금 입력 숫자로 기록하던 것 거부
# v1.4.7 (2026-12-05): 판 76 — SGOV 매수·체결 알림을 6번 방에서 bridge(→ 5번 방)로 이동 + 알림 파일 주기 정리(오래된 알림 재발송 방지). 매매·주문·장부·환전 판단 변경 없음
# v1.4.4 (2026-12-02): 판 75 — 역자동환전(달러→원화, 하루 1번, settings auto_rfx 기본 꺼짐) 추가. 정방향 환전은 실행 직전 마지막 환전 시각 기록만 더함. 매매·주문·장부 변경 없음
# v1.4.0 (2026-12-01): 판 70 — 매도 실패 즉시 알림 구멍 메움. 익절 definite 거절과 분할매도 실패(거절·불확실 전부)에도 익절 불확실과 같은 수준의 즉시 알림(패널 + hub critical, 당일 1번·동일 사유 기준). 즉시 알림이 간 종목은 10:20 ET 미진행 알람 목록에서 뺌. 매매 판단·수량·재시도 규칙 변경 없음
# v1.3.9 (2026-11-28): 판 64 — 6번 남은 이모티콘 3곳 추가 (표시만. 요청 처리·검증·저장·주문·장부·환전 그대로)
# v1.3.8 (2026-11-28): 판 61 — bridge 답장 이모티콘 구분 추가 (표시만. 요청 처리·검증·저장·주문·장부·환전 그대로)
# v1.3.7 (2026-11-28): 판 60 — 알림 이모티콘 구분 추가 (표시만. 매매 판단·수량·가격·주문·장부·환전 그대로)
# 메리츠 적립 봇 (서비스 meritz_dca) — 3번 toss_dca_bot/main.py(v4.3.8) 엔진을 옮기고 토스 API 만 메리츠로 바꿈
# v1.0.0 (2026-11-08): 첫 버전.
#   - 그대로: 100일 사이클(buy_1/pause/buy_2/sell/decision) · +1%↑ ½ 매수 · 익절 10%/20% 구간 20% 매도(단계는 위로만)
#     · 정지·결정 중 익절 구간 알림만 · 가격 0/거래정지 가드 · N7 지수 배수 · 달러 부족이어도 익절 먼저
#     · 응답 끊긴 주문은 그날 재주문 안 함 · save_merged(텔레그램 변경 보존) · 주문 직전 전원/종목 재확인 · 텔레그램 조작판
#   - 바꿈: 미국주식만 · 미국 동부 10:05~15:40 · 메리츠 시장가 즉시주문(정수 주) · 평단/수량은 봇 장부(체결 내역으로 갱신)
#   - 안전장치: 기본 enabled=false·dry_run=true · 입고 확인(transfer_confirmed) · 키 지문 일치 + P/VR6/3번 키면 정지
#     · 시작 상태 주입(--inject-start) 전 실주문 없음 · 장부≠잔고면 그 종목 주문 안 함 · 체결 대기 중 재주문 안 함
#     · toss_dca 서비스가 살아 있으면 텔레그램 폴링 안 함 (같은 토큰) · USD 행 없는 빈 계좌 = $0 (멈추지 않음)
# v1.0.2 (2026-11-13): 낮 자동환전 참고가 fallback — 장 닫힌 낮에 시세 0이면 전일 종가로 환전 규모 계산, 없으면 no_price로 그날 종료 (토큰 핫픽스: t_core.TG_TOKEN 참조)
# v1.1.0 (2026-11-13): SGOV 회차 적립 (판단은 sgov.py, 같은 4번 계좌·같은 봇). NKE/QLD 동작은 그대로.
#   - 미국 단계: SGOV 회차를 먼저 판단·예약 → 적립 매수는 (USD 예수금 − SGOV 몫)으로만 달러 검사
#   - 체결 반영: kind=sgov 주문은 SGOV 장부에만 · 아침 환전 금액에 SGOV 회차 몫 더함 · 관제탑 🪙 SGOV 메뉴 · --check 미리보기
# v1.1.1 (2026-11-13): 버튼·메시지 무응답 수정 — 채팅방 검사가 `from t_core import *` 로 복사된 CHAT_ID("")를 보던 것을
#   t_core.CHAT_ID(실제 읽은 값)로 바꿈 (TG_TOKEN 핫픽스와 같은 종류). 다른 채팅방/메시지 없는 콜백은 받은 채팅방 ID·data 를
#   감사 로그에만 남김 (진단). 폴링·매매·SGOV 판단 로직은 그대로.
# v1.2.0 (2026-11-13): 하단 메뉴·자금/시드/진행률 화면 및 수동 환전 확인
# v1.2.2 (2026-11-13): 시드 설정을 2개 메뉴로 나눔 (적립 / SGOV). 저장 뒤에는 같은 그룹 메뉴로 돌아감.
# v1.2.3 (2026-11-13): 관제탑 버튼 정리 — 익절/매도비율·지수 배수를 주식 패널로 이동 (바꾼 뒤에도 주식 패널로 돌아감).
# v1.2.4 (2026-11-13): 관제탑 지금/완성 시 예상 토글 제거 (내용은 t_ui.py에).
# v1.2.6 (2026-11-14): 4번은 주식 적립만 (SGOV 메뉴 → 비서봇) · 맨밑 메뉴 [📈 상황판, ☰ 메뉴] · 비서봇 요청 파일 처리(bridge.py, 자동환전은 같은 합산 경로 1개)
# v1.3.2 (2026-11-19): audit-fix 6-2 익절 매도 응답 없음/주문번호 없음이면 sold_stage 를 올리지 않고 '확인 필요'(tp_check) 기록 후 다음 사이클에 잔고로 재확인 ·
#   6-3 진행일 보정은 s_mode 를 건드리지 않음 · 6-5 fx_auto_amount 단조 증가 max(100, ceil(gap/10)*10) · 6-1 매수 여유 기본 10% ·
#   6-6 주문 검사·SGOV·자동환전·브리핑 달러 잔고 소스 통일(usd_estimated) · 6-4(t_ui)·6-7(t_core)
# 사용:
#   python3 main.py --fingerprint     키 지문만 출력 (expected_key_fp 에 넣을 값)
#   python3 main.py --check           주문 없이 점검 + 종목별 오늘 판단 미리보기
#   python3 main.py --inject-start    입고 확인 뒤 시작 상태 주입 (settings.start → 실주문 장부)
#   python3 main.py --dry-reset       모의 장부 지우기 (다음 실행 때 실주문 장부/설정에서 다시 만듦)
#   python3 main.py                   상시 실행 (서비스용)
# =====================================================================
# v1.3.3 (2026-11-20, audit-fix-v2 6-9): 익절 외 일차·이월(buy_carry)은 주문 접수가 아니라 전량 체결 확인(sync_fills) 때 올림 — 접수만 되고 체결 안 되면 일차 그대로(오늘 재주문은 막음). 6-10 은 미확인(기록만)
import fcntl
import argparse, copy, os, re, signal, subprocess, sys
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path
from zoneinfo import ZoneInfo

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)   # 실행 위치와 상관없이 이 폴더의 부품을 씀 (meritz_laoer 와 같음)
from t_core import *
import t_core  # TG_TOKEN live global (from-import copy goes stale)
from t_ui import *
import dca_engine
import sgov as SG
import bridge as BR
from dca_engine import load_settings, config_path
from meritz_api import MeritzApi, MeritzDcaClient, MeritzError, WarnNeeded, key_fingerprint

wait_state = {"mode": None, "sym": None}

# v1.3.0: 값을 바꾸기 전 '지금 값 → 새 값' 확인 (60초). 확인을 눌러야 저장하고, 주문·환전은 나가지 않는다.
_PENDING = {"apply": None, "ts": 0.0}
CONFIRM_SEC = 60
_EMOJI_RE = re.compile("(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u25A0-\u25FF\u2300-\u23FF\u2900-\u297F\uFE0F\u200D])+ ?")

def _plain(t):
    """예전 맨밑 키보드(이모티콘 글자)가 폰에 남아 있어도 같은 버튼으로 읽도록 이모티콘만 뺀다"""
    return _EMOJI_RE.sub("", t or "").strip()

def explain(name, now, rng, meaning, effect, example):
    return (f"[{name}]\n지금 값: {now}\n넣을 수 있는 값: {rng}\n무슨 뜻: {meaning}\n"
            f"바꾸면: {effect} (주문·환전은 바로 나가지 않아요)\n새 값을 숫자로 보내 주세요. 예: {example}")

def pct_ok(x):
    return x == x and x not in (float("inf"), float("-inf")) and 0 < x <= 100   # Q1: 익절·매도비율 0 초과 100 이하

def ask_confirm(title, before, after, apply_coro, extra=""):
    """apply_coro: 확인 때 실행할 async 함수 (인자 없음)"""
    _PENDING["apply"], _PENDING["ts"] = apply_coro, time.time()
    send_panel(f"❓ [{title}] 바꿀까요?\n지금 값 → 새 값\n{before} → {after}\n" + (extra + "\n" if extra else "") +
               f"{CONFIRM_SEC}초 안에 [변경 확인]을 눌러 주세요. 주문·환전은 나가지 않고 설정 값만 바뀌어요.",
               [[{"text": "변경 확인", "callback_data": "cfm_yes"}, {"text": "취소", "callback_data": "cfm_no"}]])

STEP_KEYS = ("s_day", "s_mode", "s_target_days", "last_exec_date", "sold_stage", "has_held", "tp_alert_date", "ledger", "buy_carry", "tp_check")
_HOLD_WATCH_DAY = {}   # 정지·결정 중 보유 점검을 종목별 하루 1번만 (메모리)
_MKT = {"ts": 0.0, "code": ""}
_POLL = {"ts": 0.0, "blocked": False}

# --- alert-hub: 기존 전송은 그대로, 자율 알림만 hub DB에 복사 (실패해도 봇은 계속) ---
try:
    import sys as _hub_sys
    _HUB_ROOT = "/home/gieokkim/alert-hub"
    if _HUB_ROOT not in _hub_sys.path:
        _hub_sys.path.insert(0, _HUB_ROOT)
    from alert_hub.notify import heartbeat as _hub_heartbeat, notify as _hub_notify
except Exception:
    _hub_heartbeat = None
    _hub_notify = None

def hub_name():
    return "5번 SGOV" if RUN.get("sgov_only") else HUB_NAME


def _hub_beat(bot):
    try:
        if _hub_heartbeat:
            _hub_heartbeat(bot)
    except Exception:
        pass

def _hub_alert(bot, level, text):
    try:
        if _hub_notify:
            import re as _hub_re
            _hub_notify(bot, level, _hub_re.sub(r"<[^>]+>", "", str(text)))
    except Exception:
        pass
CB_PREFIX = ("trade_on_", "trade_off_", "detail_", "setday_", "setamt_", "next_pause_", "next_sell_", "next_buy2_", "slist_", "sgovx_", "sgovmode_")


class GateBlocked(Exception):
    """실주문 안전장치에 걸림 → 주문을 보내지 않음 (체결 없음 확정)"""


# ---------------------------------------------------------------- 설정·안전장치
def key_problems(s):
    """(문제 목록, 키 지문). 지문이 기대값과 다르거나 P/VR6/3번 키와 같으면 문제"""
    bad, fp = [], ""
    kf = s.get("key_file")
    if not kf or not os.path.isfile(kf):
        return ["메리츠 4번 키 파일 없음 (key_file)"], ""
    try:
        fp = key_fingerprint(kf)
    except Exception:
        return ["키 파일 형식 오류 (app_key/app_secret)"], ""
    exp = str(s.get("expected_key_fp") or "").strip()
    if not exp:
        bad.append("expected_key_fp 비어 있음 (--fingerprint 값 입력)")
    elif fp != exp:
        bad.append("키 지문 불일치 — 메리츠 4번 계좌 키가 아님")
    if fp in {str(x).strip() for x in (s.get("forbid_key_fps") or []) if str(x).strip()}:
        bad.append("P·VR6·3번 키와 같은 지문 — 재사용 금지")
    for other in s.get("forbid_key_files") or []:
        try:
            if os.path.realpath(other) == os.path.realpath(kf):
                bad.append("key_file 이 다른 봇 키 파일과 같은 경로 — 재사용 금지")
            elif os.path.isfile(other) and key_fingerprint(other) == fp:
                bad.append("다른 봇 키와 같은 키 — 재사용 금지")
        except Exception:
            pass
    return bad, fp


def start_problems(s):
    """settings.start 검사 → 문제 목록"""
    st = s.get("start") or {}
    bad = []
    stocks = st.get("stocks") or {}
    if not isinstance(stocks, dict) or not stocks:
        return ["start.stocks 없음"]
    for sym, v in stocks.items():
        if not is_us_symbol(sym):
            bad.append(f"{sym}: 미국 티커 아님 (한국주식 제외)"); continue
        try:
            q, pr = float(v.get("qty")), float(v.get("principal_usd"))
        except (TypeError, ValueError):
            bad.append(f"{sym}: qty/principal_usd 숫자 아님"); continue
        if q <= 0 or q != int(q): bad.append(f"{sym}: qty 는 1 이상 정수")
        if pr <= 0: bad.append(f"{sym}: principal_usd 0 이하")
        av = v.get("avg_usd")
        if av is not None and q > 0 and abs(pr / q - float(av)) > 0.01:
            bad.append(f"{sym}: avg_usd 가 principal_usd ÷ qty 와 0.01 넘게 다름")
        d = v.get("s_day", 0)
        if not isinstance(d, int) or not 0 <= d <= 100: bad.append(f"{sym}: s_day 0~100 정수")
        if v.get("sold_stage", 0) not in (0, 1, 2): bad.append(f"{sym}: sold_stage 0/1/2")
        if float(v.get("base_amount", 0) or 0) <= 0: bad.append(f"{sym}: base_amount 없음")
    for k in ("tp1_pct", "sr_pct"):
        if float(st.get(k, 0) or 0) <= 0: bad.append(f"start.{k} 없음")
    return bad


def build_start_config(s, base=None, source="settings.start"):
    """settings.start → 상태 파일 내용. base 의 다른 종목은 보존"""
    st = s.get("start") or {}
    cfg = copy.deepcopy(base) if base else copy.deepcopy(DcaConfigManager.DEFAULT_CONFIG)
    cfg.setdefault("stocks", {})
    cfg["tp1_pct"], cfg["sr_pct"] = float(st["tp1_pct"]), float(st["sr_pct"])
    cfg["n7_enabled"] = bool(st.get("n7_enabled", False))
    if isinstance(st.get("n7_state"), dict): cfg["n7_state"] = copy.deepcopy(st["n7_state"])
    cfg["is_master_active"] = bool(st.get("master_active", False))
    cfg.setdefault("pending_orders", [])
    for sym, v in (st.get("stocks") or {}).items():
        sym = sym.strip().upper(); q = float(v["qty"]); pr = round(float(v["principal_usd"]), 4)
        e = new_stock_entry(sym, v.get("name", sym), q, pr, source, float(v["base_amount"]), cfg["tp1_pct"], cfg["sr_pct"])
        e.update(enabled=bool(v.get("enabled", True)), s_mode=v.get("s_mode", "buy_1"), s_day=int(v.get("s_day", 0)),
                 s_target_days=int(v.get("s_target_days", 100)), sold_stage=int(v.get("sold_stage", 0)),
                 has_held=False, last_exec_date="", index_ref=v.get("index_ref", "SP500"), day_set=True)
        cfg["stocks"][sym] = e
    cfg["start_injected"] = datetime.now(EST_TZ).strftime("%Y-%m-%d") + ("" if source == "settings.start" else f" ({source})")
    return cfg


def live_gate(cfg=None):
    """실주문 전 통과해야 하는 조건 → 문제 목록 (빈 목록 = 통과)"""
    s = SETTINGS
    bad = []
    if not s.get("enabled"): bad.append("enabled=false")
    if s.get("dry_run", True): bad.append("dry_run=true (모의)")
    if not s.get("transfer_confirmed"): bad.append("입고 확인 전 (transfer_confirmed=false)")
    bad += key_problems(s)[0]
    real = DcaConfigManager.read_sync(config_path(s, dry=False))
    if not real.get("start_injected"): bad.append("시작 상태 주입 전 (--inject-start)")
    return bad


def refresh_settings():
    """설정 파일을 다시 읽고 모드(실주문/모의)에 맞는 상태 파일을 고름. 모의 장부가 없으면 만들어 둠"""
    s = load_settings()
    if RUN.get("locked_state") and Path(s["state_dir"]).resolve() != RUN["locked_state"]:
        raise RuntimeError("state_dir 변경 시 서비스 재시작 필요")
    SETTINGS.clear(); SETTINGS.update(s)
    RUN["dry"] = bool(s.get("dry_run", True))
    os.makedirs(s["state_dir"], exist_ok=True)
    path = config_path(s)
    if RUN["dry"] and not os.path.exists(path):
        real = DcaConfigManager.read_sync(config_path(s, dry=False))
        if real.get("start_injected"):
            seed = real
        elif not start_problems(s):
            seed = build_start_config(s, source="모의: 입고 확인 없이 settings.start")
        else:
            seed = copy.deepcopy(DcaConfigManager.DEFAULT_CONFIG)
        DcaConfigManager.write_sync(seed, path)
    DcaConfigManager.use(path)
    kb, _ = key_problems(s)
    RUN["key_ok"] = not kb
    RUN["gate"] = live_gate()
    return s


# ---------------------------------------------------------------- 재생 로그 도우미 (3번과 같음)
def _snap(sym, s, **vals):
    return RL.audit("decision_input", sym=sym, mode=s.get("s_mode"), day=s.get("s_day"), target=s.get("s_target_days"),
                    sold_stage=s.get("sold_stage"), base_amount=s.get("base_amount"),
                    **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in vals.items()})

def _decide(sym, decision, outcome, reason=None, s=None, aref=None, daily=False, **kw):
    if daily and not RL.once(f"{sym}|{decision}|{reason}"):
        RL.count(f"skip:{reason}"); return
    s = s or {}
    RL.ev("decision", decision, outcome, reason, actor="scheduler", sym_ref=RL.ref(sym),
          mode=s.get("s_mode"), day=s.get("s_day"), target=s.get("s_target_days"), audit_ref=aref, **kw)

def _rejected(e) -> bool:
    """증권사가 거절한 주문(체결 안 됨)인지. 메리츠 오류는 'API 코드' 로 시작. 응답 끊김·시간초과는 False"""
    return isinstance(e, (GateBlocked, WarnNeeded)) or (isinstance(e, MeritzError) and str(e).startswith("API "))

_SELL_FAIL_ALERTED = {}   # 판 70: 매도 실패 즉시 알림이 간 종목 → {종목: ET 날짜}. 미진행 알람에서 제외해 같은 실패를 두 번 알리지 않음


def _sell_fail_code(why):
    """실패 사유 정규화 (당일 1번 가드 키용). 'API EGW00123 ...' → 'EGW00123', 그 외는 앞 40자."""
    w = str(why or "")
    if w.startswith("API "):
        parts = w.split()
        if len(parts) > 1:
            return parts[1][:20]
    return w[:40]


def _sell_fail_alert(sym, kind, stage, why, cls, today_str):
    """매도 실패 즉시 알림 (당일 1번, 동일 사유 기준). kind: 'take_profit'|'split_sell'.
    stage: 익절 차수(숫자) 또는 None(분할매도). cls: 'rejected'(거절 확정) | 'unsure'(응답 없음).
    기존 익절 불확실 알림 형식을 그대로 씀. 알림이 나가면 _SELL_FAIL_ALERTED에 기록해 미진행 알람에서 뺌."""
    code = _sell_fail_code(why)
    if not RL.once(f"{sym}|sell_fail|{kind}|{stage}|{cls}|{code}"):
        return False
    _SELL_FAIL_ALERTED[sym] = today_str
    label = f"{stage}차 익절 매도" if kind == "take_profit" else "분할매도"
    if cls == "rejected":
        title = f"⛔ [{sym} {label} 거절 — 확인 필요]"
        body = (f"• 증권사가 매도를 거절했어요. 체결되지 않았습니다. 다음 사이클에 다시 시도합니다.\n"
                f"• 메리츠 앱에서 거절 사유를 확인해 주세요.\n"
                f"• 사유: {why}")
    else:
        title = f"⚠️ [{sym} {label} 응답 없음 — 확인 필요]"
        body = (f"• 매도가 나갔는지 알 수 없어요. 다음 사이클에 메리츠 잔고를 확인하고 다시 판단합니다. 메리츠 앱에서 체결 여부도 확인해 주세요.\n"
                f"• 사유: {why}")
    send_panel(f"{title}\n{body}", [[{"text": "관제탑", "callback_data": "panel"}]])
    _hub_alert(hub_name(), "critical", f"{sym} {label} {'거절' if cls == 'rejected' else '응답 없음'} — 확인 필요")
    return True

async def _order(kind, sym, side, size, ord_id, client, cur_p, step=None):
    """주문 1건. 보내기 바로 전에 안전장치를 다시 봄. 모의면 주문 API 를 부르지 않고 현재가 체결로 가정.
    접수되면 체결 대기 목록(pending_orders)에 남김 → 체결 내역으로 장부 갱신."""
    chain = "ord-" + (RL.ref(ord_id) or "x"); t0 = time.time()
    dry = RUN.get("dry", True)
    try:
        if not dry:
            gate = live_gate()
            if gate: raise GateBlocked("; ".join(gate))
            res = await client.market_order("BUY" if side == "buy" else "SELL", sym, int(size))
        else:
            res = {"no": f"DRY-{ord_id}", "dry_fill": [float(size), round(float(size) * float(cur_p), 4)]}
    except Exception as e:
        aref = RL.audit("order_submit_failed", chain=chain, sym=sym, side=side, size=size, client_order_id=ord_id, error=str(e)[:300])
        RL.ev("external_call", "order_submit", "failed", RL.reason_of(e) if _rejected(e) else "no_response_maybe_filled",
              actor="scheduler", level="ERROR", chain=chain, kind=kind, side=side, sym_ref=RL.ref(sym),
              ms=int((time.time() - t0) * 1000), audit_ref=aref)
        raise
    bid = str(res.get("no") or "")
    aref = RL.audit("order_submit", chain=chain, sym=sym, side=side, size=size, client_order_id=ord_id, broker_order_id=bid, dry=dry)
    RL.ev("external_call", "order_submit", "ok", None, actor="scheduler", chain=chain, kind=kind, side=side,
          sym_ref=RL.ref(sym), broker_ref=RL.ref(bid), broker_id_found=bool(bid), fill_check="pending_orders",
          dry=dry, ms=int((time.time() - t0) * 1000), audit_ref=aref)
    fresh = await DcaConfigManager.load()
    fresh.setdefault("pending_orders", []).append({
        "oid": ord_id, "no": bid, "sym": sym, "side": "BUY" if side == "buy" else "SELL", "qty": float(size),
        "kind": kind, "date": datetime.now(EST_TZ).strftime("%Y-%m-%d"), "ts": time.time(),
        "applied_q": 0.0, "applied_amt": 0.0, "dry_fill": res.get("dry_fill"),
        **({"step": step} if step else {})})     # audit-fix 6-9: 일차·이월은 접수가 아니라 체결 확인(sync_fills) 때 올림
    await DcaConfigManager.save(fresh)
    return res

def _cb_parts(data):
    for p in CB_PREFIX:
        if data.startswith(p): return p.rstrip("_"), data[len(p):]
    if data.startswith("browse|"): return "browse", None
    return data[:20], None

async def save_merged(cfg: dict, sym: str, drop: bool = False):
    """매매 진행 상태만 최신 설정 파일에 덮어씀 → 매매 중 텔레그램에서 바꾼 시드·전원·종목 설정이 사라지지 않음"""
    fresh = await DcaConfigManager.load(); fs = fresh.setdefault("stocks", {})
    if drop: fs.pop(sym, None)
    elif sym in fs:
        src = cfg.get("stocks", {}).get(sym, {})
        for k in STEP_KEYS:
            if k in src: fs[sym][k] = src[k]
    await DcaConfigManager.save(fresh)


async def stock_trade_allowed(sym):
    latest = await DcaConfigManager.load()
    return (
        latest.get("is_master_active", False)
        and sym in latest.get("stocks", {})
        and bool(latest["stocks"][sym].get("enabled", True))
    )

async def _read_position(client, sym, s):
    """현재가 + 봇 장부(평단·수량). 조회만, 주문 없음"""
    cur_p = float(await client.get_current_price(sym) or 0.0)
    q, _ = ledger_of(s)
    return cur_p, ledger_avg(s), q

async def _hold_watch(client, cfg, sym, s, tp1, today_str):
    """정지·결정 중에도 익절 구간 도달 여부만 보고 알림 1회(하루 1번). 매수·매도 주문은 절대 하지 않음. (3번 R2 그대로)"""
    if s.get("tp_alert_date") == today_str or _HOLD_WATCH_DAY.get(sym) == today_str: return
    _HOLD_WATCH_DAY[sym] = today_str
    try:
        cur_p, avg_p, qty = await _read_position(client, sym, s)
    except Exception as e:
        RL.err("hold_watch", e, event_type="decision", sym_ref=RL.ref(sym)); return
    if cur_p <= 0 or avg_p <= 0 or qty <= 0: return
    prof_pct = (cur_p - avg_p) / avg_p * 100
    stg = tp_sell_stage(prof_pct, tp1, int(s.get("sold_stage", 0)))
    if stg <= 0: return
    s["tp_alert_date"] = today_str; await save_merged(cfg, sym)
    _decide(sym, "hold_watch", "ok", "tp_zone_alert_only", s, _snap(sym, s, cur_price=cur_p, avg_price=avg_p, qty=qty, profit_pct=prof_pct, stage=stg))
    mode_txt = "정지 대기" if s.get("s_mode") == "pause" else "기간 완료·결정 대기"
    send_panel(f"🔔 [{sym} {stg}차 익절 구간 도달 알림]\n• 현재 {mode_txt} 중입니다. 수익률 {prof_pct:+.2f}%\n"
               f"• 정지 중 알림이며 자동 매도가 아닙니다. 아무 주문도 내지 않았습니다.\n• 팔지 여부는 직접 결정해 주세요. (같은 종목은 하루 1번만 알림)",
               [[{"text": f"{sym} 상세", "callback_data": f"detail_{sym}"}, {"text": "관제탑", "callback_data": "panel"}]])


# ---------------------------------------------------------------- 체결 반영 (봇 장부 = 체결 내역 기준)
def _hm(s, default):
    s = str(s or default)
    return s if re.fullmatch(r"\d{2}:\d{2}", s) else default

def _order_window():
    """scheduler_loop 이 쓰는 것과 같은 판단 시작·마감 시각 (뉴욕). 기록용."""
    return [_hm(SETTINGS.get("order_time_et"), "10:05"), _hm(SETTINGS.get("order_deadline_et"), "15:40")]

def _sgov_day(client, opening, now=None):
    day = (now or datetime.now(KST_TZ)).astimezone(EST_TZ).date().isoformat()
    data = getattr(client, "_sgov_daily", {})
    if data.get("day") != day:
        data = dict(day=day, opening=opening, filled_buy=0, filled_sell=0)
        folder = (globals().get("SETTINGS") or {}).get("state_dir")
        if folder:
            # 재시작하면 메모리의 당일 체결이 사라지므로 파일에서 이어받는다.
            try: saved = json.loads((Path(folder) / "sgov_day.json").read_text(encoding="utf-8"))
            except (OSError, ValueError): saved = None
            if isinstance(saved, dict) and saved.get("day") == day:
                data = saved
            else:
                local = (now or datetime.now(KST_TZ)).astimezone(EST_TZ)
                if (local.hour, local.minute) >= (9, 30):   # 개장 뒤 첫 기록은 기초·체결 증빙이 아님
                    data.update(opening=None, filled_buy=None, filled_sell=None)
                _save_sgov_day(data)
        client._sgov_daily = data
    return data


def _save_sgov_day(data):
    try: BR.write_json_atomic(str(Path(SETTINGS["state_dir"]) / "sgov_day.json"), data)
    except Exception: pass                 # 기록 실패가 매매를 막지 않게


def _daily_sgov(client, cfg, snap):
    import time
    from datetime import timedelta

    def shares(value):
        if type(value) not in (int, float) or value < 0 or not float(value).is_integer():
            return None
        return int(value)

    now = datetime.now(KST_TZ)
    sg = cfg.get("sgov") or {}
    ledger = shares((sg.get("ledger") or {}).get("qty"))
    data = _sgov_day(client, ledger, now)
    ts, qty = getattr(client, "_sgov_balance", (0, None))
    fresh = (0 <= time.time() - ts <= 300
             and datetime.fromtimestamp(ts, EST_TZ).date().isoformat() == data["day"])
    balance = shares(qty) if fresh else None
    row = {k: shares(data[k]) for k in ("opening", "filled_buy", "filled_sell")}
    row["balance"] = balance
    pending = sum(p.get("kind") == "sgov" for p in cfg.get("pending_orders") or [])
    mode = snap["mode"]
    switches = (sg.get("enabled"), mode.get("enabled"), mode.get("master_on"))
    hold = sg.get("review_hold", False)
    paused = None
    if hold is True or any(v is False for v in switches):
        paused = True
    elif hold is False and all(v is True for v in switches):
        paused = False
    last = sg.get("last_decision") or {}
    try:
        decided, due = (datetime.fromisoformat(str(v)).date().isoformat()
                        for v in (last.get("date"), sg.get("next_due_date")))
    except ValueError:
        decided = due = None
    decision, skip_reason = "issue", None
    if (not mode["dry_run"] and not snap["sgov_problems"] and not pending
            and None not in row.values()
            and row["opening"] + row["filled_buy"] - row["filled_sell"] == balance == ledger):
        decision = None
        if (last.get("date") == data["day"] and last.get("action") in ("skip_a", "skip_b")
                and not (row["filled_buy"] or row["filled_sell"])):
            decision = "skip"
        elif (last.get("date") == data["day"] and last.get("action") == "buy"
              and row["filled_buy"] > 0):
            decision = "pass"
        elif due and decided < data["day"] < due and not (row["filled_buy"] or row["filled_sell"]):
            decision, skip_reason = "skip", "not_due"      # 예정일 전이고 잔고·장부 일치, 체결 0건
    return dict(account="sgov", session=data["day"], checked=now.isoformat(),
                expires=(now + timedelta(days=1)).isoformat(),
                positions={"SGOV": row}, available=snap["usd"], unconfirmed=pending,
                paused=paused, decision=decision, skip_reason=skip_reason,
                last_decision=dict(date=last.get("date"), action=last.get("action")),
                next_due=sg.get("next_due_date"))


async def sync_fills(client):
    """체결 대기 주문을 체결 내역으로 확인 → 장부(수량·원금) 반영. 늘어난 체결분만 더함(같은 체결 두 번 안 셈).
    sync_time_et 가 지나도(또는 다음 날이 돼도) 안 끝난 주문은 있는 만큼만 반영하고 목록에서 뺌 + 알림."""
    cfg = await DcaConfigManager.load()
    pend = list(cfg.get("pending_orders") or [])
    if not pend: return 0
    now = datetime.now(EST_TZ); today = now.strftime("%Y-%m-%d"); past_sync = now.strftime("%H:%M") >= _hm(SETTINGS.get("sync_time_et"), "16:10")
    fills = {}
    real = [p for p in pend if not str(p.get("no", "")).startswith("DRY-")]
    if real:
        d0 = min(p["date"] for p in real).replace("-", ""); d1 = now.strftime("%Y%m%d")
        try: fills = await client.fills(d0, d1)
        except Exception as e:
            RL.err("fill_sync", e, event_type="external_call"); return 0
    lines, sgov_lines, keep, changed, steps_done = [], [], [], False, []
    daily_fills = []
    for p in pend:
        # 판 76: 실전 SGOV 체결은 6번 방이 아니라 bridge 알림(→ 5번 방). 모의·DRY-는 6번 그대로.
        to_bridge = (p.get("kind") == "sgov" and not RUN.get("dry", True)
                     and not str(p.get("no", "")).startswith("DRY-"))
        if str(p.get("no", "")).startswith("DRY-"):
            fq, famt = (p.get("dry_fill") or [0.0, 0.0])
            side = p["side"]
        else:
            side, fq, famt = fills.get(str(p.get("no")), (p["side"], 0.0, 0.0))
        dq, damt = round(float(fq) - float(p.get("applied_q", 0)), 6), float(famt) - float(p.get("applied_amt", 0))
        s = cfg.get("sgov") if p.get("kind") == "sgov" else cfg.get("stocks", {}).get(p["sym"])   # SGOV 체결은 SGOV 장부에만
        if dq > 1e-9 and s is not None:
            if to_bridge:
                try:
                    daily_fills.append((p["date"], ledger_of(s)[0], p["side"], dq))
                except Exception:
                    pass
            ledger_apply_fill(s, p["side"], dq, damt)
            if p["side"] == "BUY" and ledger_of(s)[0] > 0 and p.get("kind") != "sgov": s["has_held"] = True
            p["applied_q"], p["applied_amt"] = round(float(fq), 6), round(float(famt), 4); changed = True
            px = damt / dq if dq else 0.0
            (sgov_lines if to_bridge else lines).append(f"• {p['sym']} {'매수' if p['side'] == 'BUY' else '매도'} {dq:g}주 @ ${px:.2f} → 장부 {ledger_of(s)[0]:g}주 · 평단 ${ledger_avg(s):.4f}")
            RL.ev("state_change", "ledger_fill", "ok", None, actor="scheduler", sym_ref=RL.ref(p["sym"]), side=p["side"],
                  audit_ref=RL.audit("ledger_fill", sym=p["sym"], side=p["side"], fill_qty=dq, fill_amt=round(damt, 4), ledger=s.get("ledger")))
        done = float(p.get("applied_q", 0)) >= float(p["qty"]) - 1e-9
        expired = p["date"] < today or past_sync
        if done or expired:
            changed = True
            if done and isinstance(p.get("step"), dict): steps_done.append(p)      # audit-fix 6-9: 전량 체결 확인 → 일차·이월 올림
            if not done:
                (sgov_lines if to_bridge else lines).append(f"⚠️ {p['sym']} {'매수' if p['side'] == 'BUY' else '매도'} 주문 {p['qty']:g}주 중 {float(p.get('applied_q', 0)):g}주만 체결 확인 — 앱에서 확인해 주세요")
                if isinstance(p.get("step"), dict): lines.append(f"  ↳ {p['sym']} 일차·이월은 올리지 않았습니다 (체결 미완료). 체결분은 장부에 반영됨 — 관제탑에서 일차 확인·보정해 주세요")
            continue
        keep.append(p)
    if changed:
        fresh = await DcaConfigManager.load()
        for sym, s in cfg.get("stocks", {}).items():
            if sym in fresh.get("stocks", {}):
                for k in ("ledger", "has_held"):
                    if k in s: fresh["stocks"][sym][k] = s[k]
        if isinstance(cfg.get("sgov"), dict) and isinstance(fresh.get("sgov"), dict):
            fresh["sgov"]["ledger"] = cfg["sgov"].get("ledger", fresh["sgov"].get("ledger"))
        done_oids = {p["oid"] for p in pend} - {p["oid"] for p in keep}
        fresh["pending_orders"] = [p for p in (fresh.get("pending_orders") or []) if p["oid"] not in done_oids]
        for p in fresh["pending_orders"]:
            for k in keep:
                if k["oid"] == p["oid"]: p.update(applied_q=k["applied_q"], applied_amt=k["applied_amt"])
        completed = []
        for p in steps_done:                                            # audit-fix 6-9
            fs = fresh.get("stocks", {}).get(p["sym"]); st = p["step"]
            if fs is None: continue
            if int(fs.get("s_day", 0)) != int(st["day_after"]) - 1:     # 그 사이 사람이 일차를 고쳤으면 건드리지 않음
                lines.append(f"• {p['sym']} 체결 확인됐지만 일차가 그 사이 바뀌어 올리지 않았습니다 (현재 {fs.get('s_day')}일차) — 확인해 주세요"); continue
            if "carry_after" in st: fs["buy_carry"] = float(st["carry_after"])
            fs["s_day"] = int(st["day_after"])
            RL.ev("state_change", "step_day", "ok", None, actor="scheduler", sym_ref=RL.ref(p["sym"]), day_before=fs["s_day"] - 1, day_after=fs["s_day"], basis="fill_confirmed")
            lines.append(f"• {p['sym']} 체결 확인 → {fs['s_day']}/{int(st['target'])}일차")
            if fs["s_day"] >= int(st["target"]):
                fs["s_mode"] = "decision"; completed.append((p["sym"], f"{'분할매수' if p['side'] == 'BUY' else '분할매도'}({int(st['target'])}일) 완료"))
        await DcaConfigManager.save(fresh)
        try:
            for trade_day, opening, side, delta in daily_fills:
                client._sgov_balance = (0, None)
                data = _sgov_day(client, opening)
                field = {"BUY": "filled_buy", "SELL": "filled_sell"}[side]
                if trade_day != data["day"]:
                    data["opening"] = None
                elif data[field] is not None:
                    data[field] += delta
                _save_sgov_day(data)
        except Exception:
            pass
        for c_sym, c_title in completed:
            try:
                t, kb = await build_stock_detail_view(client, c_sym)
                send_panel(f"🎉 [{c_sym} {c_title} 및 자동 정지!]\n아래에서 다음 단계를 선택해 주세요!\n\n" + t, kb)
            except Exception as e: RL.err("step_complete_panel", e)
    if lines:
        send_panel("🧾 [체결 반영 · 봇 장부]\n" + "\n".join(lines), [[{"text": "보유종목 확인", "callback_data": "stock_list"}, {"text": "관제탑", "callback_data": "panel"}]])
    if sgov_lines:
        try: BR.write_alert(BR.bridge_dir(SETTINGS), "fill", today, "🧾 [체결 반영 · SGOV 장부]\n" + "\n".join(sgov_lines))
        except Exception as e: RL.err("sgov_fill_alert", e, event_type="external_call")
    return len(lines) + len(sgov_lines)


async def us_market_open(client) -> bool:
    """메리츠 장운영 코드 "004"(정규장) 일 때만 True. 5분 캐시. 조회 실패 = 오늘 이 회차는 쉼"""
    if time.time() - _MKT["ts"] < 300: return _MKT["code"] == "004"
    try: code = str(await client.us_market_status())
    except Exception as e:
        RL.err("market_status", e, event_type="external_call"); return False
    _MKT.update(ts=time.time(), code=code)
    if code != "004" and RL.once(f"market|{code}"):
        RL.ev("decision", "market_pass", "skipped", "not_regular_session", actor="scheduler", code=code)
    return code == "004"


# ---------------------------------------------------------------- 하루 매매 (3번 execute_100day_step 미국 부분)
async def execute_us_step(client):
    live = not RUN.get("dry", True)
    if live and RUN.get("gate"):
        # 실주문 모드인데 안전장치가 막힘 → 판단·주문·일차 진행 모두 안 함 (하루 1번 알림)
        if RL.once("live_gate_blocked"):
            RL.ev("decision", "market_pass", "skipped", "live_gate_blocked", actor="scheduler", count=len(RUN["gate"]))
            if RUN.get("sgov_only"):
                _hub_alert(hub_name(), "critical", "실주문 안전장치가 SGOV 주문을 차단했습니다. 설정과 키 상태를 확인하세요.")
            else:
                send_panel("⛔ [실주문 안전장치에 걸려 오늘 주문 안 함]\n" + "\n".join("• " + g for g in RUN["gate"]),
                           [[{"text": "관제탑", "callback_data": "panel"}]])
        return
    only = RUN.get("sgov_only", False)
    cfg = await DcaConfigManager.load() if only else await sync_holdings_from_meritz(client)
    if not cfg.get("is_master_active", False):
        if RL.once("master_off|us"): RL.ev("decision", "market_pass", "skipped", "master_off", actor="scheduler", market="US")
        return
    if not await us_market_open(client): return
    await sync_fills(client)
    today_str = datetime.now(EST_TZ).strftime("%Y-%m-%d")
    if only:
        result = await SG.sgov_step(client, _order, today_str, live)
        if result.get("logs"):
            _hub_alert(hub_name(), "info", "\n".join(result["logs"]))
        await sync_fills(client)
        return
    cfg = await ensure_cycle_fields()
    stocks = cfg.get("stocks", {})
    alert_k = "last_fail_alert_us"
    if cfg.get(alert_k) == today_str and (time.time() - runtime_info.get("last_retry_ts", 0.0) < 900):
        RL.count("skip:fail_alert_cooldown"); return
    runtime_info["last_retry_ts"] = time.time()
    logs, completed_syms = [], []
    tp1, sr = float(cfg.get("tp1_pct", 10.0)), float(cfg.get("sr_pct", 20.0))
    pending_syms = {p.get("sym") for p in (cfg.get("pending_orders") or [])}
    n7_mults = await n7_market_multipliers(client, cfg, False)   # N7: 꺼짐이면 {} → 모든 배수 1.0
    # v1.1.0 SGOV: 회차를 먼저 판단·예약 (sgov_step 은 예외를 밖으로 내지 않음 → 적립 매수를 막지 않음)
    sg_res = await SG.sgov_step(client, _order, today_str, live)
    sgov_reserve = round(float(sg_res.get("reserve") or 0.0), 2)
    logs += sg_res.get("logs") or []

    for sym, s in list(stocks.items()):
        if s.get("currency") == "KRW": continue                       # 한국주식은 이 봇 대상 아님
        if not s.get("enabled", True): RL.count("skip:stock_disabled"); continue
        if s.get("last_exec_date") == today_str: _decide(sym, "stock_step", "skipped", "done_today", s, daily=True); continue
        ensure_stock_cycle(s)
        s_mode, s_day, s_target = s["s_mode"], int(s["s_day"]), int(s["s_target_days"])
        if s_mode == "decision":
            _decide(sym, "stock_step", "skipped", "awaiting_user_decision", s, daily=True)
            await _hold_watch(client, cfg, sym, s, tp1, today_str); continue
        if s_mode == "pause":
            s["s_day"] = s_day + 1; s["last_exec_date"] = today_str
            if s["s_day"] >= s_target: s["s_mode"] = "decision"; completed_syms.append((sym, f"정지 대기({s_target}일) 완료"))
            _decide(sym, "pause_day", "ok", None, s)
            await save_merged(cfg, sym)
            await _hold_watch(client, cfg, sym, s, tp1, today_str); continue

        base_amt = float(s.get("base_amount", 40.0))
        try:
            fresh = await DcaConfigManager.load()   # 도중에 텔레그램에서 끈 전원·종목 설정을 바로 반영
            if not fresh.get("is_master_active", False): _decide(sym, "stock_step", "skipped", "master_turned_off", s); break
            if sym not in fresh.get("stocks", {}) or not fresh["stocks"][sym].get("enabled", True): _decide(sym, "stock_step", "skipped", "stock_turned_off", s); continue
            if sym in pending_syms:
                fail_reasons[sym] = "이전 주문 체결 확인 대기 중"
                _decide(sym, "stock_step", "skipped", "fill_pending", s, daily=True); continue
            price_err = None
            try: cur_p = float(await client.get_current_price(sym) or 0.0)
            except Exception as pe: cur_p, price_err = 0.0, str(pe)[:120]
            hold = await client.get_symbol_holdings(sym)
            broker_q, sellable = float(hold.get("qty") or 0.0), float(hold.get("sellable") or 0.0)
            chk = s.get("tp_check")
            if isinstance(chk, dict) and chk:
                # v1.3.2 (audit-fix 6-2): 지난번 익절 매도가 '응답 없음/주문번호 없음'이었음 → 메리츠 잔고로 나갔는지 재확인
                pre_q = float(chk.get("broker_qty") or 0.0); chk_stage = int(chk.get("stage") or 0)
                if broker_q < pre_q - 1e-6:
                    s["sold_stage"] = max(int(s.get("sold_stage", 0)), chk_stage); s["tp_check"] = {}
                    await save_merged(cfg, sym)
                    RL.ev("state_change", "tp_check_resolved", "ok", "sold_detected", actor="scheduler", sym_ref=RL.ref(sym), stage=chk_stage, broker_before=pre_q, broker_now=broker_q)
                    send_panel(f"🔍 [{sym} {chk_stage}차 익절 확인 필요 → 매도됨으로 확인]\n• 메리츠 잔고가 {pre_q:g}주 → {broker_q:g}주로 줄었습니다. 같은 단계를 다시 팔지 않도록 익절 단계만 올렸습니다.\n• 봇 장부 수량이 잔고와 달라져 이 종목은 주문을 쉽니다. 장부 보정은 Muse 확인이 필요합니다.", [[{"text": "관제탑", "callback_data": "panel"}]])
                else:
                    s["tp_check"] = {}; await save_merged(cfg, sym)
                    RL.ev("state_change", "tp_check_resolved", "ok", "not_sold", actor="scheduler", sym_ref=RL.ref(sym), stage=chk_stage, broker_before=pre_q, broker_now=broker_q)
            qty, avg_p = ledger_of(s)[0], ledger_avg(s)
            if abs(broker_q - qty) > 1e-6:
                # 봇 장부와 메리츠 잔고가 다름 → 실주문이면 이 종목은 오늘 주문 안 함 (입고 전·수동 매매·체결 누락)
                why = f"장부 {qty:g}주 ≠ 메리츠 잔고 {broker_q:g}주"
                if live:
                    fail_reasons[sym] = why
                    if RL.once(f"{sym}|ledger_mismatch"):
                        _decide(sym, "stock_step", "skipped", "ledger_mismatch", s, _snap(sym, s, ledger_qty=qty, broker_qty=broker_q))
                        send_panel(f"⛔ [{sym} 오늘 주문 안 함]\n• {why}\n• 입고·수동 매매·체결 누락을 확인해 주세요. 진행 일차는 그대로입니다.",
                                   [[{"text": f"{sym} 상세", "callback_data": f"detail_{sym}"}, {"text": "관제탑", "callback_data": "panel"}]])
                    continue
                if RL.once(f"{sym}|ledger_mismatch_dry"):
                    _decide(sym, "stock_step", "ok", "ledger_mismatch_dry_ignored", s, _snap(sym, s, ledger_qty=qty, broker_qty=broker_q))
                sellable = qty                                   # 모의는 장부 수량 기준으로 계속
            if qty > 0: s["has_held"] = True
            elif s.get("has_held") and qty <= 0:
                RL.ev("state_change", "stock_removed", "ok", None, actor="scheduler", sym_ref=RL.ref(sym), why="holding_zero", audit_ref=_snap(sym, s, cur_price=cur_p, qty=qty))
                stocks.pop(sym, None); await save_merged(cfg, sym, drop=True); continue
            if qty <= 0 and int(s.get("sold_stage", 0)) != 0:
                # 3번 R1 리셋 ①: 보유 0주일 때만 익절 단계 초기화 (즉시 저장)
                RL.ev("state_change", "sold_stage_reset", "ok", None, actor="scheduler", sym_ref=RL.ref(sym), why="holding_zero", stage_before=s.get("sold_stage"))
                s["sold_stage"] = 0; await save_merged(cfg, sym)
            halted = False
            if cur_p > 0:
                try: halted = stock_looks_halted(await client.get_stock_info(sym))
                except Exception: halted = False   # 상태 조회 실패만으로는 정지로 보지 않음
            if cur_p <= 0 or halted:
                # 가격 0·조회 실패·거래정지: 그날 매수·익절·분할매도 안 함 (일차 그대로) + 알림 하루 1번
                why = "halted" if halted else ("price_error" if price_err else "price_zero")
                why_txt = {"halted": "거래정지·상장폐지 상태로 보임", "price_error": "현재가 조회 실패", "price_zero": "현재가 0"}[why]
                fail_reasons[sym] = why_txt
                s["last_exec_date"] = today_str; await save_merged(cfg, sym)
                _decide(sym, "stock_step", "skipped", why, s)
                if RL.once(f"{sym}|guard|{why}"):
                    send_panel(f"⚠️ [{sym} 오늘 주문 안 함]\n• 사유: {why_txt}{(' (' + price_err + ')') if price_err else ''}\n"
                               f"• 오늘은 매수·익절·분할매도를 하지 않습니다. 진행 일차는 그대로 두었습니다.\n• 다음 거래일에 다시 확인합니다.",
                               [[{"text": f"{sym} 상세", "callback_data": f"detail_{sym}"}, {"text": "관제탑", "callback_data": "panel"}]])
                continue
            prof_pct = ((cur_p - avg_p) / avg_p) * 100 if avg_p > 0 and cur_p > 0 else 0.0
            sold_stg = int(s.get("sold_stage", 0))
            # 3번 R1: 단계는 위로만. 이미 판 단계는 다시 팔지 않음, 여러 단계를 넘으면 가장 높은 새 단계 1회만, 3차(30%) 이상 매도 없음
            target_stg = tp_sell_stage(prof_pct, tp1, sold_stg)
            if qty > 0 and avg_p > 0 and target_stg > 0:
                sell_q = min(int_sell_qty(qty, sr), int(math.floor(sellable + 1e-9)))
                if sell_q > 0:
                    if not await stock_trade_allowed(sym): _decide(sym, "take_profit", "skipped", "trade_not_allowed", s); continue
                    aref = _snap(sym, s, cur_price=cur_p, avg_price=avg_p, qty=qty, profit_pct=prof_pct, stage=target_stg, sell_qty=sell_q)
                    _decide(sym, "take_profit", "ok", None, s, aref, stage=target_stg)
                    oid = f"tp{target_stg}_{today_str}_{sym}"
                    # v1.3.2 (audit-fix 6-2): _order 결과를 확인. 응답이 끊겼거나 주문번호가 없으면 단계를 올리지 않고 '확인 필요' 기록
                    tp_unknown = None
                    try:
                        sres = await _order("take_profit", sym, "sell", sell_q, oid, client, cur_p)
                        if not isinstance(sres, dict) or not str(sres.get("no") or "").strip():
                            tp_unknown = "주문 접수 응답에 주문번호 없음"
                    except Exception as oe:
                        if _rejected(oe):
                            # 판 70: 거절도 즉시 알림 (전에는 fail_reasons만 남고 10:20 ET 미진행 알람으로만 감)
                            why = str(oe)[:160]
                            fail_reasons[sym] = why
                            RL.err("stock_step", oe, event_type="decision", sym_ref=RL.ref(sym), mode=s.get("s_mode"))
                            _sell_fail_alert(sym, "take_profit", target_stg, why, "rejected", today_str)
                            continue
                        tp_unknown = f"응답 없음: {str(oe)[:120]}"
                    if tp_unknown:
                        s["tp_check"] = {"stage": target_stg, "qty": sell_q, "broker_qty": broker_q, "date": today_str, "why": tp_unknown[:120]}
                        s["last_exec_date"] = today_str; fail_reasons.pop(sym, None); await save_merged(cfg, sym)
                        RL.ev("state_change", "tp_check_pending", "ok", "order_no_response", actor="scheduler", sym_ref=RL.ref(sym), stage=target_stg, sold_stage_unchanged=sold_stg)
                        send_panel(f"⚠️ [{sym} {target_stg}차 익절 매도 응답 없음 — 확인 필요]\n• 매도가 나갔는지 알 수 없어 익절 단계를 올리지 않았습니다. 오늘은 다시 주문하지 않습니다.\n• 다음 사이클에 메리츠 잔고로 다시 확인합니다. 메리츠 앱에서 체결 여부도 확인해 주세요.\n• 사유: {tp_unknown}", [[{"text": "관제탑", "callback_data": "panel"}]])
                        _hub_alert(hub_name(), "critical", f"{sym} {target_stg}차 익절 매도 응답 없음 — 확인 필요")
                        continue
                    s["sold_stage"] = target_stg; s["last_exec_date"] = today_str; fail_reasons.pop(sym, None)
                    logs.append(f"🎯 {sym}: {target_stg}차 익절 ({prof_pct:+.2f}% / {sell_q}주 시장가)"); await save_merged(cfg, sym); continue
                _decide(sym, "take_profit", "skipped", "no_sellable_qty", s, daily=True)
            n7m = float(n7_mults.get(n7_index_of(s), 1.0)) if s_mode in ["buy_1", "buy_2"] else 1.0
            half_buy = bool(avg_p > 0 and qty > 0 and prof_pct >= 1.0)
            buy_amt_today = calc_buy_amount(base_amt, n7m, half_buy)   # 달러 부족 검사와 실제 주문이 같은 값
            if s_mode in ["buy_1", "buy_2"]:
                buy_q, new_carry = int_buy_qty(buy_amt_today, float(s.get("buy_carry") or 0.0), cur_p, SETTINGS.get("us_int_buy_mode", "carry"))
                if buy_q > 0:
                    # 달러 부족 검사는 익절 판단 뒤에 함 (달러가 없어도 익절 매도는 진행되도록)
                    usd_bal = float(await client.get_buying_power("USD") or 0.0)
                    if sgov_reserve > 0: usd_bal = usd_bal - sgov_reserve        # (ii) SGOV 몫을 먼저 떼고 남은 달러만
                    need_amt = round(buy_q * cur_p * (1 + float(SETTINGS.get("buy_cash_buffer_pct", 10.0)) / 100.0), 2)
                    if usd_bal < need_amt:
                        fail_reasons[sym] = f"달러 부족 (필요 ${need_amt:.2f} / 보유 ${usd_bal:.2f}" + (f" · SGOV 몫 ${sgov_reserve:.2f} 제외" if sgov_reserve > 0 else "") + ")"
                        if RL.once(f"{sym}|buy|usd_insufficient"):
                            _decide(sym, "buy", "skipped", "usd_insufficient", s, _snap(sym, s, usd_need=need_amt, usd_balance=usd_bal, profit_pct=prof_pct, sgov_reserve=sgov_reserve))
                        else: RL.count("skip:usd_insufficient")
                        continue
                ord_id = f"b_{today_str}_{sym}"
                try:
                    if buy_q > 0:
                        if not await stock_trade_allowed(sym): _decide(sym, "buy", "skipped", "trade_not_allowed", s); continue
                        _decide(sym, "buy", "ok", None, s, _snap(sym, s, cur_price=cur_p, avg_price=avg_p, qty=qty, profit_pct=prof_pct, buy_amount=buy_amt_today, buy_qty=buy_q, carry_before=s.get("buy_carry"), carry_after=new_carry), half=half_buy, n7_mult=n7m)
                        await _order("buy", sym, "buy", buy_q, ord_id, client, cur_p, step={"day_after": s_day + 1, "carry_after": new_carry, "target": s_target})
                        logs.append(f"🛒 {sym}: {buy_q}주 시장가 매수 (오늘 ${buy_amt_today:.2f}{'' if not s.get('buy_carry') else ' + 이월'} · {s_day+1}/{s_target}일차)" + (f" · 지수 {n7m:.1f}배" if n7m != 1.0 else ""))
                    else:
                        _decide(sym, "buy", "ok", "carry_no_order", s, _snap(sym, s, cur_price=cur_p, buy_amount=buy_amt_today, carry_after=new_carry))
                        logs.append(f"↪{sym}: 1주 가격(${cur_p:.2f})보다 적어 주문 없이 이월 ${new_carry:.2f} ({s_day+1}/{s_target}일차)")
                except Exception as oe:
                    if _rejected(oe):
                        if isinstance(oe, (WarnNeeded, GateBlocked)):   # 사람이 봐야 하는 거절 → 오늘은 다시 시도하지 않음 (일차 그대로)
                            s["last_exec_date"] = today_str; await save_merged(cfg, sym)
                            send_panel(f"⛔ [{sym} 매수 안 함]\n• {'증권사 경고(자동 확인 안 함)' if isinstance(oe, WarnNeeded) else '실주문 안전장치'}: {str(oe)[:160]}\n• 진행 일차는 그대로입니다.", [[{"text": "관제탑", "callback_data": "panel"}]])
                            continue
                        raise   # 증권사가 거절한 주문(체결 안 됨) → 3번처럼 실패 알림 후 재시도
                    # 응답이 끊긴 주문은 체결됐을 수 있으므로 오늘은 다시 주문하지 않음 (일차는 올리지 않음)
                    s["last_exec_date"] = today_str; fail_reasons.pop(sym, None); await save_merged(cfg, sym)
                    RL.ev("state_change", "no_reorder_today", "ok", None, actor="scheduler", sym_ref=RL.ref(sym), why="order_no_response", day_unchanged=s_day)
                    send_panel(f"⚠️ [{sym} 매수 주문 응답 없음]\n• 체결됐을 수 있어 오늘은 다시 주문하지 않습니다.\n• 메리츠 앱에서 체결 여부를 확인해 주세요. (일차·장부는 그대로 — 체결됐다면 관제탑에서 일차 보정, 장부는 Muse 확인)\n• 사유: {str(oe)[:120]}", [[{"text": "관제탑", "callback_data": "panel"}]])
                    continue
                if buy_q > 0:     # audit-fix 6-9: 주문 접수만으론 일차·이월을 올리지 않음 → 전량 체결 확인 때 sync_fills 가 올림 (오늘 재주문은 막음)
                    s["last_exec_date"] = today_str; fail_reasons.pop(sym, None)
                    RL.ev("state_change", "step_wait_fill", "ok", None, actor="scheduler", sym_ref=RL.ref(sym), day_unchanged=s_day)
                    await save_merged(cfg, sym); continue
                s["buy_carry"] = new_carry
                s["s_day"] = s_day + 1; s["last_exec_date"] = today_str; fail_reasons.pop(sym, None)
                if s["s_day"] >= s_target: s["s_mode"] = "decision"; completed_syms.append((sym, f"분할매수({s_target}일) 완료"))
                RL.ev("state_change", "step_day", "ok", None, actor="scheduler", sym_ref=RL.ref(sym), day_before=s_day, day_after=s["s_day"], mode_after=s["s_mode"])
                await save_merged(cfg, sym)
            elif s_mode == "sell" and qty > 0:
                rem_days = max(1, s_target - s_day)
                sq = min(int_split_sell_qty(qty, rem_days), int(math.floor(sellable + 1e-9)))
                if sq <= 0: _decide(sym, "split_sell", "skipped", "no_sellable_qty", s, daily=True); continue
                if not await stock_trade_allowed(sym): _decide(sym, "split_sell", "skipped", "trade_not_allowed", s); continue
                _decide(sym, "split_sell", "ok", None, s, _snap(sym, s, cur_price=cur_p, avg_price=avg_p, qty=qty, sell_qty=sq, remain_days=rem_days))
                oid = f"s_{today_str}_{sym}"
                try:
                    await _order("split_sell", sym, "sell", sq, oid, client, cur_p, step={"day_after": s_day + 1, "target": s_target})
                except Exception as oe:
                    # 판 70: 분할매도 실패도 즉시 알림 (전에는 fail_reasons만 남고 10:20 ET 미진행 알람으로만 감)
                    why = str(oe)[:160]
                    fail_reasons[sym] = why
                    RL.err("stock_step", oe, event_type="decision", sym_ref=RL.ref(sym), mode=s.get("s_mode"))
                    _sell_fail_alert(sym, "split_sell", None, why, "rejected" if _rejected(oe) else "unsure", today_str)
                    continue
                s["last_exec_date"] = today_str; fail_reasons.pop(sym, None)   # audit-fix 6-9: 일차는 체결 확인 때 올림
                logs.append(f"📤 {sym}: 분할매도 주문 접수 ({sq}주 / 체결 확인 뒤 {s_day+1}/{s_target}일차)"); await save_merged(cfg, sym); continue
            elif s_mode == "sell": _decide(sym, "split_sell", "skipped", "no_holding", s, daily=True)
        except Exception as e:
            fail_reasons[sym] = str(e)[:200]
            RL.err("stock_step", e, event_type="decision", sym_ref=RL.ref(sym), mode=s.get("s_mode"))
    if logs:
        send_panel("✅ [금일 정기 매매 " + ("계획(모의)" if RUN.get("dry", True) else "주문 접수") + " 보고]\n" + "\n".join(logs),
                   [[{"text": "보유종목 확인", "callback_data": "stock_list"}, {"text": "관제탑", "callback_data": "panel"}]])
        _hub_alert(hub_name(), "info", "\n".join(logs))
    for c_sym, c_title in completed_syms:
        t, kb = await build_stock_detail_view(client, c_sym)
        send_panel(f"🎉 [{c_sym} {c_title} 및 자동 정지!]\n아래에서 다음 단계를 선택해 주세요!\n\n" + t, kb)
    await sync_fills(client)   # 모의 체결·즉시 체결은 바로 장부에


async def check_missed_trades_alert(client):
    cfg = await ensure_cycle_fields()
    if not cfg.get("is_master_active", False): return
    today_str = datetime.now(EST_TZ).strftime("%Y-%m-%d")
    alert_key = "last_fail_alert_us"
    if cfg.get(alert_key) == today_str: return
    now_et = datetime.now(EST_TZ)
    if not is_trading_day(now_et.date()): return                 # 휴장일에는 미진행 알림 없음 (오늘 코드를 못 조회한 경우에도)
    # 오늘 코드는 오늘(미국 동부) 조회한 것만 믿음 — 어제 값으로 오늘 알람을 가리지 않음
    if _MKT["code"] and _MKT["code"] != "004" and datetime.fromtimestamp(_MKT["ts"], EST_TZ).date() == now_et.date(): return
    # 판 70: 즉시 알림이 이미 간 종목은 미진행 알람에서 뺌 (같은 실패를 두 번 알리지 않음)
    missed = [f"• {sym}: {fail_reasons.get(sym, '잔고/거래시간 확인 필요')}" for sym, s in cfg.get("stocks", {}).items() if s.get("enabled", True) and s.get("currency") != "KRW" and s.get("s_mode") not in ["decision", "pause"] and s.get("last_exec_date") != today_str and _SELL_FAIL_ALERTED.get(sym) != today_str]
    if missed:
        RL.ev("decision", "missed_trade_alert", "ok", None, actor="scheduler", market="US", count=len(missed))
        cfg[alert_key] = today_str; await DcaConfigManager.save(cfg)
        txt = "🚨 [매매 미진행/실패 알람 - 🇺🇸 미국장]\n\n" + "\n".join(missed)
        send_panel(txt, [[{"text": "관제탑", "callback_data": "panel"}]])
        _hub_alert(hub_name(), "critical", txt)


# ---------------------------------------------------------------- 텔레그램 버튼·메시지 (3번과 같음 + ➕ 종목 추가)
async def add_symbol_from_text(client, text):
    sym = text.strip().upper()
    if not is_us_symbol(sym):
        return None, "⚠️ 미국 티커(영문)만 넣어 주세요. 예: NKE, QLD (한국주식은 이 봇에서 안 함)"
    cfg = await DcaConfigManager.load()
    if sym == SG.sgov_symbol(cfg):
        return None, f"{sym} 는 일반 종목이 아니라 SGOV 회차 적립입니다. SGOV는 비서봇으로 옮겼어요. 비서봇 메뉴에서 봐 주세요."
    if sym in cfg.get("stocks", {}):
        return sym, f"{sym} 는 이미 목록에 있습니다."
    try:
        info = await client.get_stock_info(sym)
    except Exception as e:
        return None, f"{sym} 를 메리츠에서 찾지 못했습니다. ({str(e)[:80]})"
    q, bavg = 0.0, 0.0
    try:
        h = await client.get_symbol_holdings(sym); q, bavg = float(h.get("qty") or 0), float(h.get("broker_avg") or 0)
    except Exception: pass
    fresh = await DcaConfigManager.load()
    fresh.setdefault("stocks", {})[sym] = new_stock_entry(sym, info.get("name", sym), q, q * bavg, "broker_avg" if q > 0 else "new",
                                                         tp1=float(fresh.get("tp1_pct", 10.0)), sr=float(fresh.get("sr_pct", 20.0)))
    await DcaConfigManager.save(fresh)
    RL.ev("state_change", "stock_added_by_user", "ok", None, actor="user", sym_ref=RL.ref(sym), enabled=False, held=q > 0)
    return sym, f"{info.get('name', sym)} ({sym}) 추가 완료 — 중지 상태로 등록했습니다. 기준금액 확인 후 매매 시작을 눌러 주세요." + (
        f"\n메리츠에 이미 {q:g}주가 있어 증권사 평단으로 장부를 시작했습니다." if q > 0 else "")


def _live_chat_id() -> str:
    """v1.1.1: t_core.CHAT_ID (load_telegram 이 채운 값). `from t_core import *` 로 받은 CHAT_ID 는 import 때의 "" 로 남음"""
    return str(t_core.CHAT_ID or "").strip()


def _other_chat_diag(cb: dict, m, got: str, want: str):
    """v1.1.1 진단: 버린 콜백의 받은 채팅방 ID·data 를 서버 로그에만 남김 (어디에도 보내지 않음, 답장·answerCallbackQuery 없음).
    원값은 감사 로그(audit-*.jsonl, 권한 600)에만 · 일반 로그/저널에는 참조값·이유만 (replay_log 규칙: 일반 로그에 채팅 식별자 금지)."""
    RL.count("tg_other_chat")   # 10분 요약 카운터는 그대로
    reason = "no_message" if m is None else ("chat_id_not_loaded" if not want else "chat_mismatch")
    data = str(cb.get("data", ""))
    ctype = str(((m or {}).get("chat") or {}).get("type", "")) or None
    aref = RL.audit("tg_other_chat", reason=reason, received_chat_id=got or None, received_chat_type=ctype,
                    callback_data=data[:64], has_inline_message_id=bool(cb.get("inline_message_id")))
    RL.ev("user_event", "tg_other_chat", "skipped", reason, actor="user", level="WARN", button=RL.button(data),
          chat_type=ctype, received_ref=RL.ref(got), configured=bool(want), has_message=m is not None, audit_ref=aref)


SEED_FIELDS = {
    "NKE": ("NKE 1회 금액", "stock"), "QLD": ("QLD 1회 금액", "stock"),
    "target_usd_total": ("SGOV 총 목표", "float"),
    "tranche_usd": ("SGOV 회차 금액", "float"),
    "first_tranche_usd": ("SGOV 1회차 금액", "float"),
    "tranches_total": ("SGOV 총 회차 수", "int"),
    "interval_days": ("SGOV 회차 간격(일)", "int"),
}

# 자동환전 결과 코드 → 사용자에게 보이는 한글 문구 (Muse 직접 수정, 2026-11-13)
# maybe_auto_fx의 반환값은 내부 코드라서 그대로 보여주면 알아보기 어렵다.
FX_RESULT_KO = {
    "ok": "환전 완료",
    "outside_hours": "낮 시간(09:00–15:30 KST)이 아니어서 환전하지 않았습니다",
    "us_holiday": "미국 휴장일이라 환전하지 않았습니다",
    "kr_holiday": "한국 공휴일이라 환전하지 않았습니다 (메리츠 환전은 영업일만)",
    "disabled": "자동환전이 꺼져 있습니다",
    "key_bad": "메리츠 키 확인이 필요합니다",
    "gate_blocked": "실주문 안전장치로 환전하지 않았습니다",
    "already_done": "오늘 이미 환전했습니다",
    "rejected_limit": "오늘 환전 시도 한도에 도달해 더 시도하지 않습니다.",
    "rejected": "증권사가 환전을 거절했습니다. 거절 시각부터 6분 뒤 다시 시도할 수 있습니다.",
    "master_off": "전체 전원이 꺼져 있습니다",
    "no_price": "환율 시세가 없어 환전하지 않았습니다",
    "no_gap": "환전할 금액이 없습니다",
    "rate_error": "환율 조회 오류로 환전하지 않았습니다",
    "krw_short": "원화 잔고가 부족합니다",
    "rate_changed": "환율이 1% 이상 변해 환전을 중단했습니다",
    "dry_run": "모의 모드라 실제 환전하지 않았습니다",
    "stop": "환전을 중단했습니다",
    "uncertain": "환전 결과를 확인할 수 없습니다",
    "error": "환전 오류가 발생했습니다",
}

def seed_group(key):
    # 시드 항목이 어느 그룹인지: 적립(NKE/QLD) / SGOV(나머지)
    return "stock" if SEED_FIELDS[key][1] == "stock" else "sgov"


# v1.2.6: 예전 build_seed_menu(적립/SGOV 2개 고르기)는 뺌 — 4번 ⚙️ 시드·주식 은 적립 그룹으로 바로 감.
#   SGOV 그룹(총 목표·회차 금액·1회차 금액·총 회차 수·회차 간격)은 비서봇 ⚙️ 시드·SGOV → 요청 파일 → bridge_handle 이 같은 검증으로 저장.
SGOV_SEED_KEYS = ("target_usd_total", "tranche_usd", "first_tranche_usd", "tranches_total", "interval_days")
SGOV_MOVED = "SGOV는 비서봇으로 옮겼어요. 비서봇 메뉴에서 봐 주세요."
MENU_GONE_DCA = "🔔 메뉴는 없어졌어요. 이 봇은 알림만 보내요. SGOV 상황판·자동환전은 비서봇에서, 설정(시드·매매 규칙·전원)은 뮤즈랑 대화로 바꿔 주세요."


def build_seed_group_menu(cfg, group):
    sg = SG.sgov_block(cfg)
    stocks = cfg.get("stocks", {})
    if group == "stock":
        title = "[적립 시드 — 입력만으로 주문·환전 없음]"
        keys = ["NKE", "QLD"]
    else:
        title = "[SGOV 시드 — 입력만으로 주문·환전 없음]"
        keys = ["target_usd_total", "tranche_usd", "first_tranche_usd", "tranches_total", "interval_days"]
    lines = [title]
    kb = []
    for key in keys:
        label, kind = SEED_FIELDS[key]
        if kind == "stock" and key not in stocks: continue
        val = stocks[key].get("base_amount") if kind == "stock" else sg.get(key)
        lines.append(f"• {label}: {val}")
        kb.append([{"text": label, "callback_data": f"funds_seed_{key}"}])
    kb.append([{"text": "메뉴", "callback_data": "menu"}])
    return "\n".join(lines), kb

def parse_seed_value(key, raw):
    if not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", raw.strip()):
        raise ValueError("양수 숫자만 입력하세요")
    val = Decimal(raw.strip())
    if not val.is_finite() or val <= 0: raise ValueError("0보다 커야 합니다")
    if SEED_FIELDS[key][1] == "int":
        if val != val.to_integral_value(): raise ValueError("정수를 입력하세요")
        return int(val)
    return float(val)

def validate_seed_change(sg):
    # 기존 sgov_problems는 enabled=false에서 검사를 생략하므로, 시드 수정에는 강제 검사.
    proposed = copy.deepcopy(sg)
    proposed["enabled"] = True
    problems = SG.sgov_problems(proposed)
    principal = float((sg.get("ledger") or {}).get("principal") or 0)
    total = float(sg.get("target_usd_total") or 0)
    if total < principal: problems.append("새 총 목표가 이미 매수한 장부 원금보다 작습니다")
    done = int(sg.get("tranches_done") or 0)
    n = int(sg.get("tranches_total") or 0)
    if n < done: problems.append("총 회차가 완료 회차보다 작습니다")
    # 기존 회차의 원금은 그대로 유지하고, 남은 회차만 계산.
    remaining = max(0, n - done)
    future = remaining * float(sg.get("tranche_usd") or 0)
    if done == 0 and remaining > 0:
        future += float(sg.get("first_tranche_usd") or 0) - float(sg.get("tranche_usd") or 0)
    if principal + future > total * 1.01:
        problems.append("이미 산 원금 + 남은 회차 합계가 총 목표의 101%를 초과합니다")
    if principal + future < total * 0.99:
        problems.append("남은 회차로 남은 목표를 채울 수 없습니다")
    return problems

async def save_seed_value(cfg, key, value):
    latest = await DcaConfigManager.load()
    if key in ("NKE", "QLD"):
        if key not in latest.get("stocks", {}): raise ValueError("해당 종목이 없습니다")
        latest["stocks"][key]["base_amount"] = value
    else:
        sg = SG.sgov_block(latest)
        candidate = copy.deepcopy(sg)
        candidate[key] = value
        problems = validate_seed_change(candidate)
        if problems: raise ValueError("; ".join(problems))
        # 기존 매수 회차·원금·next_due_date는 변경하지 않는다.
        latest["sgov"] = candidate
    await DcaConfigManager.save(latest)

async def fx_confirm_info(client):
    """자동환전 확인 화면 금액 (예전 show_fx_confirmation 안의 계산 그대로): (합산 필요, 보유 USD, 금액 또는 None).
    v1.2.6: 4번 버튼과 비서봇 요청(fx_preview)이 같은 계산을 씀"""
    cfg = await DcaConfigManager.load()
    need = await dca_fx_plan(client, cfg)
    usd = await asyncio.to_thread(client.api.usd_estimated)
    amount = fx_auto_amount(Decimal(str(need)) - Decimal(str(usd)))
    return need, usd, amount

async def run_fx_from_confirm(client):
    """확인 화면의 [실행] = 기존 maybe_auto_fx 1번 (시간창·enabled·자동환전 켜짐·키·안전장치·하루 1번 기록·dry-run 검사는 그 안에서 그대로).
    v1.2.6: 4번 [실행]과 비서봇 요청(fx_run)이 이 함수 하나만 부름 → 환전 경로는 하나"""
    return await maybe_auto_fx(client)

async def show_fx_confirmation(client, msg_id):
    try:
        need, usd, amount = await fx_confirm_info(client)
    except Exception as e:
        send_panel(f"⚠️ 환전 계획 확인 실패: {type(e).__name__}", [[{"text":"자금", "callback_data":"funds"}]], msg_id)
        return
    if amount is None:
        send_panel("🔔 환전할 금액 없음", [[{"text":"자금", "callback_data":"funds"}]], msg_id)
        return
    send_panel(f"💱 이 금액만큼 자동환전할까요? ~${amount:,.2f} · 적립 + SGOV 합산분\n기존 낮 자동환전 안전장치 및 시간 제한 적용",
               [[{"text":"실행", "callback_data":"funds_fx_confirm"}, {"text":"취소", "callback_data":"funds"}]], msg_id)

async def handle_callback(cb: dict, client):
    _m = cb.get("message") if isinstance(cb.get("message"), dict) else None   # 인라인 메시지 콜백 등은 message 가 없음
    got, want = str(((_m or {}).get("chat") or {}).get("id", "")).strip(), _live_chat_id()
    if not want or got != want: _other_chat_diag(cb, _m, got, want); return
    cb_id, data, msg_id = cb["id"], cb.get("data", ""), cb.get("message", {}).get("message_id")
    _act, _sym = _cb_parts(data)
    RL.ev("user_event", "tg_button", "ok", None, actor="user", button=_act, sym_ref=RL.ref(_sym), seen_message_id=msg_id)
    tg_api("answerCallbackQuery", {"callback_query_id": cb_id})
    await dispatch_action(data, msg_id, client)   # v1.2.6: 예전 메시지의 인라인 버튼도 맨밑 버튼과 같은 처리


async def dispatch_action(data: str, msg_id, client):
    """판48 최소 UI: 적립봇 메뉴 전부 제거 — 모든 버튼·글자 명령은 안내만. 설정은 뮤즈랑 대화로.
    (매매·환전·알림은 그대로 — 이 함수는 텔레그램 UI 진입점만 담당)"""
    wait_state["mode"] = None   # 입력 대기(시드·일수 등)도 해제
    send_panel(MENU_GONE_DCA, [], msg_id)
    return


async def sgov_menu_action(data):
    """SGOV 메뉴 버튼 처리 (예전 handle_sgov_callback 의 설정 바꾸기 부분 그대로) → 안내 문구 ("" = 바꾼 것 없음).
    v1.2.6: 4번에서는 부르지 않음. 비서봇 요청 파일 → bridge_handle 이 부름. 어떤 버튼도 주문·환전을 하지 않음"""
    notice = ""
    if data.startswith("sgovx_"):
        try: v = float(data.split("_", 1)[1])
        except ValueError: v = None
        if v in SG.SKIP_X_CHOICES:
            await SG.sgov_menu_set("skip_jump_pct", v)
            notice = f"✅ 7일 상승 건너뜀 기준을 {v:g}% 로 바꿨습니다. 다음 회차 판단부터 적용 (지금 매수 없음)."
    elif data.startswith("sgovmode_"):
        m = data.split("_", 1)[1]
        if m in SG.CAP_MODES:
            await SG.sgov_menu_set("skip_cap_mode", m)
            notice = f"✅ 연속 건너뜀 규칙: {SG.CAP_MODES[m]} — 다음 회차 판단부터 적용 (지금 매수 없음)."
    elif data == "sgov_review_ok":
        await SG.sgov_menu_set("review_hold", False)
        notice = "✅ 재점검 완료 — 다음 예정일에 다시 판단합니다 (지금 매수 없음)."
    elif data == "sgov_toggle":
        latest = await DcaConfigManager.load(); on = not bool(SG.sgov_block(latest).get("enabled"))
        await SG.sgov_menu_set("enabled", on)
        notice = "✅ SGOV 회차 적립을 켰습니다. 예정일이 되면 판단합니다 (지금 매수 없음)." if on else "✅ SGOV 회차 적립을 껐습니다."
    return notice


def parse_dist_amount(text):
    """분배금 입력: $·쉼표·공백·뒤의 '달러'/'USD' 만 떼고 숫자 그대로로 읽어 4자리 반올림, 0 이하 거부 → 값 또는 ValueError
    (예전처럼 숫자만 골라내면 '-12.34' 가 12.34 로, '1e3' 이 13 으로 기록됨"""
    raw = re.sub(r"[$,\s]", "", str(text))
    raw = re.sub(r"(?:달러|USD)$", "", raw, flags=re.I)
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]*)?|\.[0-9]+", raw): raise ValueError("not_a_number")
    val = round(float(raw), 4)
    if val <= 0: raise ValueError("not_a_number")
    return val


# v1.2.6 맨밑 고정 메뉴 글자 → 처리 (MAIN_ROW·MENU_ROWS·TOOLS_ROWS 글자와 같음)
FIXED_BUTTONS = {
    "상황판": "panel", "메뉴": "menu",
    "자금": "funds", "매매 규칙": "rules", "현재 상태": "panel", "종목 관리": "stocks_menu",
    "보유종목": "stock_list", "종목 추가": "add_symbol",
    "자금·주식": "funds", "시드·주식": "funds_seed_stock",
    "도구": "rules", "도움말": "help", "처음 화면": "home", "메뉴": "menu",
    "지수 연동 배수": "n7_view", "익절/매도비율": "ask_tp",
    "종목 검색": "stock_search", "진행일수 보정": "setday_pick",
}


async def handle_message(msg: dict, client):
    _want = _live_chat_id()
    if not _want or str(msg.get("chat", {}).get("id", "")).strip() != _want: return   # v1.1.1: live CHAT_ID (동작은 그대로 — 조용히 무시)
    text = _plain(msg.get("text", ""))
    if not text: return
    menu_words = {"메뉴", "관제탑", "취소", "종목", "주식", "SGOV", "자금", "보유종목", "종목 추가", "설정"}
    _btn = FIXED_BUTTONS.get(text) or REPLY_MAP.get(text)
    _kind = "button" if _btn else ("command" if text.startswith("/") else (wait_state.get("mode") or ("menu_word" if text in menu_words else "search")))
    RL.ev("user_event", "tg_message", "ok", None, actor="user", input_kind=_kind, text_len=len(text))
    if _btn:
        # v1.2.6: 맨밑 버튼 = 예전 인라인 버튼과 같음 (누르면 입력 대기 해제 후 그 버튼 처리)
        RL.ev("user_event", "tg_button", "ok", None, actor="user", button=_cb_parts(_btn)[0], via="reply_keyboard")
        await dispatch_action(_btn, None, client); return
    cfg = await ensure_cycle_fields()
    # 판48 최소 UI: 메뉴 텍스트·취소는 안내만 (입력 대기는 해제). 설정은 뮤즈랑 대화로.
    if text == "취소":
        wait_state.update(mode=None, sym=None)
        send_panel("취소했어요. 값은 그대로예요.", [])
        return
    if wait_state.get("mode") is None and (text.startswith("/") or text in menu_words):
        send_panel(MENU_GONE_DCA, [])
        return
    # 판48 최소 UI: 메뉴에서 들어간 입력 대기(시드·일수·금액 등)는 안내만 하고 해제.
    if wait_state.get("mode") is not None:
        wait_state.update(mode=None, sym=None)
        send_panel(MENU_GONE_DCA, [])
        return
    stocks = cfg.get("stocks", {}); m, sym = wait_state.get("mode"), wait_state.get("sym")
    if m == "funds_seed":
        key = wait_state.get("sym")
        if key not in SEED_FIELDS: return
        try:
            value = parse_seed_value(key, text)
        except (ValueError, TypeError) as e:
            send_panel(f"⚠️ 저장 거부: {e}. 0보다 큰 달러 숫자를 넣어 주세요.", [[{"text": "시드 설정", "callback_data": f"funds_seed_{seed_group(key)}"}]])
            return
        wait_state.update(mode=None, sym=None)
        _old = (cfg.get("stocks", {}).get(key) or {}).get("base_amount")
        async def _apply_seed(cfg=cfg, key=key, value=value):
            try:
                await save_seed_value(cfg, key, value)
            except (ValueError, TypeError) as e:
                send_panel(f"⚠️ 저장 거부: {e}", [[{"text": "시드 설정", "callback_data": f"funds_seed_{seed_group(key)}"}]]); return
            cfg2 = await DcaConfigManager.load()
            menu_text, kb = build_seed_group_menu(cfg2, seed_group(key))
            send_panel("✅ 시드 변경 저장 (주문·환전 없음)\n\n" + menu_text, kb)
        ask_confirm(SEED_FIELDS[key][0], (f"${float(_old):,.2f}" if _old is not None else "미확인"), f"${float(value):,.2f}", _apply_seed)
        return
    if m == "stock_search":
        wait_state["mode"] = None
        send_panel(*(await build_stock_list_view(client, 0, "all", "all", text)))
        return
    if m == "add_sym":
        wait_state["mode"] = None
        new_sym, note = await add_symbol_from_text(client, text)
        if new_sym:
            t, kb = await build_stock_detail_view(client, new_sym); send_panel(note + "\n\n" + t, kb)
        else:
            send_panel(note, [[{"text": "다시 입력", "callback_data": "add_symbol"}, {"text": "관제탑", "callback_data": "panel"}]])
        return
    if m == "day_sym" and sym in stocks:
        try:
            d = max(0, min(100, int("".join(ch for ch in text if ch.isdigit()))))
        except ValueError:
            RL.ev("user_event", "bad_input", "failed", "not_a_number", actor="user", wait_mode="day_sym"); send_panel("⚠️ 0~100 사이 정수만 입력해 주세요. (0은 새로 시작)", [[{"text": "돌아가기", "callback_data": f"detail_{sym}"}]]); return
        wait_state["mode"] = None
        async def _apply_day(sym=sym, d=d):
            cfg = await DcaConfigManager.load(); stocks = cfg.get("stocks", {})
            if sym not in stocks: return
            RL.ev("state_change", "step_day_manual", "ok", None, actor="user", sym_ref=RL.ref(sym), day_before=stocks[sym].get("s_day"), day_after=d)
            stocks[sym]["s_day"] = d; stocks[sym]["day_set"] = True
            # v1.3.2 (audit-fix 6-3): 진행일(s_day, day_set)만 바꾸고 s_mode 는 건드리지 않음 (매도·정지 모드 보존)
            if d == 0 and int(stocks[sym].get("sold_stage", 0)) != 0:
                # 3번 R1 리셋 ②: 진행일수 0 입력 = 새 1차 매수를 명시적으로 시작 → 익절 단계 초기화
                RL.ev("state_change", "sold_stage_reset", "ok", None, actor="user", sym_ref=RL.ref(sym), why="new_cycle_day0", stage_before=stocks[sym].get("sold_stage"))
                stocks[sym]["sold_stage"] = 0
            if d == 0: stocks[sym]["buy_carry"] = 0.0
            await DcaConfigManager.save(cfg)
            t, kb = await build_stock_detail_view(client, sym); send_panel(f"✅ [{sym}] 진행 일수가 {d}일차로 반영되었습니다!\n\n" + t, kb)
        ask_confirm(f"{sym} 진행일수 보정", f"{int(stocks[sym].get('s_day', 0))}일차", f"{d}일차", _apply_day,
                    "0 입력: 새 1차 매수를 처음부터 시작하고 익절 단계도 0으로 초기화돼요." if d == 0 else "")
        return
    if m == "amt_sym" and sym in stocks:
        try:
            val = float("".join(ch for ch in text if ch.isdigit() or ch == "."))
            if val <= 0 or val != val or val == float("inf"): raise ValueError
        except ValueError:
            RL.ev("user_event", "bad_input", "failed", "not_a_number", actor="user", wait_mode="amt_sym"); send_panel("⚠️ 0보다 큰 달러 숫자를 입력해 주세요. 예: 40", [[{"text": "돌아가기", "callback_data": f"detail_{sym}"}]]); return
        wait_state["mode"] = None
        async def _apply_amt(sym=sym, val=val):
            cfg = await DcaConfigManager.load(); stocks = cfg.get("stocks", {})
            if sym not in stocks: return
            aref = RL.audit("base_amount_change", sym=sym, before=stocks[sym].get("base_amount"), after=val)
            stocks[sym]["base_amount"] = val; await DcaConfigManager.save(cfg)
            RL.ev("state_change", "base_amount", "ok", None, actor="user", sym_ref=RL.ref(sym), audit_ref=aref)
            t, kb = await build_stock_detail_view(client, sym); send_panel(f"✅ [{sym}] 1회 기준 매수금액 변경 완료!\n\n" + t, kb)
        ask_confirm(f"{sym} 1회 기준 매수금액(시드)", f"${float(stocks[sym].get('base_amount', 40.0)):,.2f}", f"${val:,.2f}", _apply_amt)
        return
    elif m in ["next_pause", "next_sell", "next_buy2"] and sym in stocks:
        try:
            days = max(1, int("".join(ch for ch in text if ch.isdigit())))   # Q2: 하한 1일, 상한 없음
        except ValueError:
            RL.ev("user_event", "bad_input", "failed", "not_a_number", actor="user", wait_mode=m); send_panel("⚠️ 1일 이상 정수로 입력해 주세요. (예: 30. 상한 없음)", [[{"text": "돌아가기", "callback_data": f"detail_{sym}"}]]); return
        wait_state["mode"] = None
        _kind = {"next_pause": "정지", "next_sell": "분할매도", "next_buy2": "2차 매수"}[m]
        async def _apply_next(sym=sym, m=m, days=days):
            cfg = await DcaConfigManager.load(); stocks = cfg.get("stocks", {})
            if sym not in stocks: return
            mode_before = stocks[sym].get("s_mode")
            stocks[sym]["s_day"], stocks[sym]["s_target_days"], stocks[sym]["day_set"] = 0, days, True
            stocks[sym]["s_mode"] = "pause" if m == "next_pause" else ("sell" if m == "next_sell" else "buy_2")
            stocks[sym]["buy_carry"] = 0.0
            RL.ev("state_change", "next_stage", "ok", None, actor="user", sym_ref=RL.ref(sym), mode_before=mode_before, mode_after=stocks[sym]["s_mode"], target=days)
            await DcaConfigManager.save(cfg)
            t, kb = await build_stock_detail_view(client, sym); send_panel(f"✅ [{sym}] 다음 단계({days}일) 가동 시작!\n\n" + t, kb)
        ask_confirm(f"{sym} {_kind} 기간", "결정 대기", f"{_kind} {days}일 (진행 0일부터 시작)", _apply_next)
        return
    elif m == "tp":
        try:
            pts = text.split()
            if not (1 <= len(pts) <= 2): raise ValueError("count")
            new_tp = float(pts[0]); new_sr = float(pts[1]) if len(pts) == 2 else float(cfg.get("sr_pct", 20.0))
            if not (pct_ok(new_tp) and pct_ok(new_sr)): raise ValueError("range")   # Q1: 0 초과 100 이하 (예전엔 검사 없음)
        except ValueError:
            RL.ev("user_event", "bad_input", "failed", "pct_range", actor="user", wait_mode="tp"); send_panel("⚠️ 두 숫자 모두 0 초과 100 이하(%)로 띄어 써 주세요. 예: 10 20", [[{"text": "메뉴", "callback_data": "menu"}]]); return
        wait_state["mode"] = None
        tp_before = (cfg.get("tp1_pct"), cfg.get("sr_pct"))
        async def _apply_tp(new_tp=new_tp, new_sr=new_sr, tp_before=tp_before):
            cfg = await DcaConfigManager.load()
            cfg["tp1_pct"], cfg["sr_pct"] = new_tp, new_sr
            for s in cfg.get("stocks", {}).values(): s["target_profit_pct"], s["sell_ratio_pct"] = new_tp, new_sr
            RL.ev("state_change", "take_profit_rule", "ok", None, actor="user", before=list(tp_before), after=[new_tp, new_sr])
            await DcaConfigManager.save(cfg); send_panel(*(await build_stock_list_view(client, STOCK_LIST_CONTEXT["page"])))
        ask_confirm("익절 % · 매도비율 %", f"익절 {float(tp_before[0] or 10.0):g}% / 매도 {float(tp_before[1] or 20.0):g}%", f"익절 {new_tp:g}% / 매도 {new_sr:g}%", _apply_tp)
        return
    # 설정값 입력 처리를 마친 일반 메시지는 보유종목 검색으로 처리.
    matches = select_stock_items(stocks, query=text)
    exact = [sym for sym, info in matches if text.casefold() in
             (sym.casefold(), str(info.get("name", sym)).casefold())]
    if len(exact) == 1:
        send_panel(*(await build_stock_detail_view(client, exact[0])))
    else:
        send_panel(*(await build_stock_list_view(client, 0, "all", "all", text)))


# ---------------------------------------------------------------- 반복 (폴링·스케줄러)
def poll_blocked() -> bool:
    """같은 텔레그램 토큰을 쓰는 toss_dca 가 살아 있으면 True (60초 캐시). systemctl 이 없으면 막지 않음"""
    if time.time() - _POLL["ts"] < 60: return _POLL["blocked"]
    unit = str(SETTINGS.get("poll_block_service") or "").strip()
    blocked = False
    if unit:
        try: blocked = subprocess.run(["systemctl", "is-active", "--quiet", unit], timeout=5).returncode == 0
        except Exception: blocked = False
    if blocked != _POLL["blocked"] or _POLL["ts"] == 0.0:
        RL.ev("state_change", "tg_polling", "skipped" if blocked else "ok", "same_token_service_active" if blocked else None, unit=unit)
    _POLL.update(ts=time.time(), blocked=blocked)
    return blocked

async def polling_loop(client):
    offset, hooked = None, False
    while True:
        try:
            if not t_core.TG_TOKEN or poll_blocked():
                await asyncio.sleep(30); continue
            if not hooked: tg_api("deleteWebhook", {"drop_pending_updates": False}); hooked = True
            res = await asyncio.to_thread(requests.get, f"https://api.telegram.org/bot{t_core.TG_TOKEN}/getUpdates", params={"timeout": 20, "offset": offset} if offset else {"timeout": 20}, timeout=25)
            if res.status_code == 200:
                RL.count("tg_poll_ok")
                for upd in res.json().get("result", []):
                    offset = upd["update_id"] + 1
                    RL.new_cid("tg", upd["update_id"])
                    try:
                        if "callback_query" in upd: await handle_callback(upd["callback_query"], client)
                        elif "message" in upd: await handle_message(upd["message"], client)
                    except Exception as he:
                        RL.err("tg_update_handle", he, event_type="user_event"); he._rl_logged = True; raise
                    finally: RL.set_cid("")
            else:
                RL.err("tg_poll", RuntimeError(f"HTTP {res.status_code}"), reason=f"tg_http_{res.status_code}")
                await asyncio.sleep(5)   # 토큰 충돌(409)·인증 오류 시 과다 재접속 방지
        except Exception as pe:
            if not getattr(pe, "_rl_logged", False): RL.err("tg_poll", pe)
            await asyncio.sleep(3)


# FX: only the daytime scheduler calls this; no new timer or US market-status gate.
# 정방향 3099: 매도 후 5분 경과 시 매수 가능. 미처리 거절 후 6분을 기다린다.
# 근거: 2026-12-14 09:00 KST 실제 거절 응답 "API 3099 지금은 환전을 하실 수 없습니다" (환전 미실행 확인).
FX_COOLDOWN_CODE = "3099"
# 8433: "환율 재조회 후 처리하세요" — 환율이 움직여 거절된 것으로 환전 미실행이 확정이라 재시도 가능.
# 근거: 2026-12-18·12-21 09:00 KST 실제 거절 + 달러 잔고 불변 확인. 7번 판 78과 같은 처리.
FX_RETRYABLE_CODES = {FX_COOLDOWN_CODE, "8433"}
FX_MAX_ATTEMPTS = 3  # KST 하루 최초 시도 포함
FX_KST = ZoneInfo("Asia/Seoul")

def fx_auto_amount(gap):
    g = Decimal(str(gap))
    if not g.is_finite() or g <= 0: return None
    # v1.3.2 (audit-fix 6-5): 단조 증가 — max(100, ceil(gap/10)*10). gap 5 → 100, 15 → 100, 105 → 110
    return max(Decimal(100), (g / 10).quantize(Decimal(1), rounding=ROUND_CEILING) * 10)

class FxNoPrice(Exception):
    """낮 환전 계획: 라이브 시세·전일 종가 모두 없음 → 그날 환전 안 함 (no_price 기록). 2026-11-13 추가"""

async def dca_fx_plan(client, cfg):
    """Same buy-quantity and cash buffer (buy_cash_buffer_pct, default 10%) as execute_us_step; no orders.
    참고가: 라이브 시세 > 0 이면 그대로, 아니면 전일 종가 (get_reference_price, 낮 환전 규모 계산 전용)."""
    only = RUN.get("sgov_only", False)
    stocks = {} if only else (cfg.get("stocks") or {})
    pending = {p.get("sym") for p in (cfg.get("pending_orders") or [])}
    n7 = {} if only else await n7_market_multipliers(client, cfg, False)
    total = 0.0
    for sym, s in stocks.items():
        if not s.get("enabled", True) or sym in pending or s.get("currency") == "KRW": continue
        if s.get("s_mode", "buy_1") not in ("buy_1", "buy_2"): continue
        if s.get("last_exec_date") == datetime.now(EST_TZ).strftime("%Y-%m-%d"): continue
        p, _src = await client.get_reference_price(sym)
        p = float(p or 0)
        if p <= 0: raise FxNoPrice(sym)
        qty, _ = ledger_of(s)
        avg = ledger_avg(s)
        half = avg > 0 and qty > 0 and (p - avg) / avg * 100 >= 1.0
        mult = float(n7.get(n7_index_of(s), 1.0))
        budget = calc_buy_amount(float(s.get("base_amount", 40)), mult, half)
        q, _ = int_buy_qty(budget, float(s.get("buy_carry") or 0), p, SETTINGS.get("us_int_buy_mode", "carry"))
        total += round(q * p * (1 + float(SETTINGS.get("buy_cash_buffer_pct", 10.0))/100), 2)
    # v1.1.0: 오늘 밤 SGOV 회차(관문 통과 시) 몫도 아침 환전에 포함 (실패하면 0 → 적립 몫 환전은 그대로)
    # 판47: 오늘이 미국 휴장일이면 오늘 회차는 없어서 0이 나오므로, 다음 거래일 회차 몫으로 내다봄.
    #   다음 거래일에 회차가 없으면 sgov_fx_need가 0을 돌려줘서 환전 안 함 (과다 환전 없음).
    #   참고: 내다본 날짜로 관문을 보면 그날 적용환율이 미래 날짜로 한 번 기록되나, 당일 실제 환율로 덮어씀.
    today_kst = datetime.now(FX_KST)
    sgov_need = await SG.sgov_fx_need(client, cfg, today_kst.strftime("%Y-%m-%d"))
    if sgov_need <= 0 and not is_trading_day(today_kst.date()):
        nxt = _next_trading_day(today_kst.date())
        sgov_need = await SG.sgov_fx_need(client, cfg, nxt.strftime("%Y-%m-%d"))
    total += sgov_need
    return round(total, 2)


def _next_trading_day(d):
    """다음 미국 거래일 (주말·미국 휴장일 건너뜀). 판47 내다보기 환전용."""
    nxt = d + timedelta(days=1)
    while not is_trading_day(nxt):
        nxt += timedelta(days=1)
    return nxt

def _fx_record_path(day):
    return Path(SETTINGS["state_dir"]) / ("auto_fx_" + day + ".json")

def _fx_block_reason(day, now):
    try:
        record = json.loads(_fx_record_path(day).read_text(encoding="utf-8"))
        # 구버전은 문자열로 판정해 코드·횟수가 없으므로 재시도하지 않는다.
        attempts = record.get("attempts")
        if (record.get("date_kst") != day or record.get("result") != "rejected_retryable"
                or record.get("code") not in FX_RETRYABLE_CODES
                or type(attempts) is not int or not 1 <= attempts < FX_MAX_ATTEMPTS):
            return "already_done"
        at = datetime.fromisoformat(record["at"])
        return "rejected" if now - at < timedelta(minutes=6) else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return "already_done"  # 기록을 확인할 수 없으면 재시도 금지


def _fx_mark(day, result, detail="", *, now):
    """최초 기록은 배타 생성하고, 재시도는 잠금 안에서 거절 시각을 다시 확인한다."""
    p = _fx_record_path(day)
    p.parent.mkdir(parents=True, exist_ok=True)
    record = {"date_kst": day, "result": result, "detail": detail, "attempts": 1}
    try:
        with p.open("x", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False)
    except FileExistsError:
        with p.open("r+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            if _fx_block_reason(day, now):
                raise
            record["attempts"] = json.load(f)["attempts"] + 1
            f.seek(0)
            json.dump(record, f, ensure_ascii=False)
            f.truncate()
    return record["attempts"]


FX_FAIL_REASONS = {
    "no_price": "환전 금액을 계산할 시세를 못 받았습니다",
    "krw_short": "원화 잔고가 부족합니다",
    "rate_changed": "환율이 조회 사이에 크게 바뀌어 멈췄습니다",
    "rate_error": "적용환율을 제대로 못 받았습니다",
    "uncertain": "환전 결과가 불확실합니다 (이중 환전을 막으려고 오늘은 다시 시도하지 않습니다)",
    "rejected_limit": "증권사가 환전을 계속 거절해 오늘 시도를 멈췄습니다",
    "error": "자동환전 중 오류가 났습니다",
}


def _fx_fail_alert(day, reason, need=None, amount=None, extra=""):
    """자동환전 실패 → bridge 알림(→ 5번 방). 같은 날 같은 문구는 bridge 가 한 번만 보냄.
    알림 실패가 환전 판단을 막지 않음 (예외를 밖으로 내지 않음)."""
    try:
        retry = reason in ("rate_error", "error")
        lines = [f"⚠️ [SGOV 자동환전 실패 — {'다시 시도합니다' if retry else '오늘 환전 안 됨'}]",
                 f"• 이유: {FX_FAIL_REASONS.get(reason, reason)}"]
        if need is not None:
            lines.append(f"• 필요 ${float(need):,.2f}" + (f" · 환전 시도 ${float(amount):,.2f}" if amount is not None else ""))
        if extra:
            lines.append(f"• {extra}")
        lines.append("• 오늘 밤 SGOV 매수는 달러가 모자라면 미뤄집니다. 메리츠 앱에서 환전됐는지 확인해 주세요.")
        BR.write_alert(BR.bridge_dir(SETTINGS), "fx_failed", day, "\n".join(lines))
    except Exception as e:
        RL.err("fx_fail_alert", e, event_type="external_call", reason=reason)


async def maybe_auto_fx(client, now=None):
    """Daytime-only FX decision. Dry-run NEVER calls fx_exchange."""
    supplied_now = now
    now = (now or datetime.now(FX_KST)).astimezone(FX_KST)
    day = now.strftime("%Y-%m-%d")
    hm = now.strftime("%H:%M")
    if now.weekday() >= 5 or not ("09:00" <= hm <= "15:30"): return "outside_hours"
    if not kr_fx_day(now.date()):          # audit-fix 6-10: 한국 공휴일은 메리츠 환전 불가 (7번과 같은 목록)
        RL.ev("decision", "auto_fx", "skipped", "kr_holiday", actor="scheduler")
        return "kr_holiday"
    if not SETTINGS.get("enabled") or not SETTINGS.get("auto_fx",{}).get("on",False): return "disabled"
    if not RUN.get("key_ok"): return "key_bad"
    if not RUN.get("dry") and live_gate(): return "gate_blocked"
    blocked = _fx_block_reason(day, now)
    if blocked: return blocked
    cfg = await DcaConfigManager.load()
    if not cfg.get("is_master_active",False): return "master_off"
    try:
        try:
            need = await dca_fx_plan(client,cfg)
        except FxNoPrice as e:
            # 판47: 휴장이면 가격 없음도 휴장 건너뜀으로 (기존 동작 유지 — 당일 기록 안 남김)
            if not is_trading_day(now.date()):
                RL.ev("decision", "auto_fx", "skipped", "us_holiday", actor="scheduler")
                return "us_holiday"
            _fx_mark(day,"no_price",str(e),now=now)
            RL.ev("decision","auto_fx","skipped","no_price",actor="scheduler",level="WARN",symbol=str(e))
            _fx_fail_alert(day, "no_price")
            return "no_price"
        usd = Decimal(str(await asyncio.to_thread(client.api.usd_estimated)))
        amount = fx_auto_amount(Decimal(str(need))-usd)
        if amount is None:
            # 판47: 휴장 + 내다본 필요액 없음 → 휴장 건너뜀, 평일 + 필요액 없음 → no_gap (기존 동작 유지)
            if not is_trading_day(now.date()):
                RL.ev("decision", "auto_fx", "skipped", "us_holiday", actor="scheduler", need_usd=need)
                return "us_holiday"
            RL.ev("decision","auto_fx","skipped","no_gap",actor="scheduler",need_usd=need)
            return "no_gap"
        r1 = await asyncio.to_thread(client.api.fx_applied_rate)
        rate1 = Decimal(str(r1["rate"]))
        if not rate1.is_finite() or rate1 <= 0:
            _fx_fail_alert(day, "rate_error", need)
            return "rate_error"
        try: krw = Decimal(str(await asyncio.to_thread(client.api.krw_cash)))
        except Exception: krw = None
        krw_need = amount * rate1
        if krw is not None and krw < krw_need:
            _fx_mark(day,"stop","krw_short",now=now)
            _fx_fail_alert(day, "krw_short", need, amount,
                           f"필요 원화 {float(krw_need):,.0f}원 · 보유 원화 {float(krw):,.0f}원")
            return "krw_short"
        r2 = await asyncio.to_thread(client.api.fx_applied_rate)
        rate2 = Decimal(str(r2["rate"]))
        if not rate2.is_finite() or rate2 <= 0 or abs(rate2-rate1)/rate1 >= Decimal("0.01"):
            _fx_mark(day,"stop","rate_changed",now=now)
            _fx_fail_alert(day, "rate_changed", need, amount)
            return "rate_changed"
        RL.ev("decision","auto_fx","ok","dry_run" if RUN.get("dry") else "live",actor="scheduler",need_usd=need,amount_usd=float(amount),rate=float(rate2),krw_required=float(amount*rate2))
        if RUN.get("dry"):
            _fx_mark(day,"dry_run",str(amount),now=now)
            return "dry_run"
        # Persist before POST. Uncertain network results MUST NOT be retried.
        attempts = _fx_mark(day,"uncertain","before_exchange",now=now)
        _fx_mark_last()                                  # v1.4.4: 마지막 환전 시각 (역자동환전 5분 간격 판단용, 실패해도 정방향은 그대로)
        try:
            await asyncio.to_thread(client.api.fx_exchange, f"{amount:.2f}", str(rate2), str(r2.get("exrt_stnd_time") or ""))
        except MeritzError as e:
            if e.code in FX_RETRYABLE_CODES:
                at = now if supplied_now is not None else datetime.now(FX_KST)
                record = {"date_kst": day, "code": e.code, "attempts": attempts,
                          "result": "rejected_retryable" if attempts < FX_MAX_ATTEMPTS else "rejected_limit",
                          "at": at.isoformat()}
                _fx_record_path(day).write_text(json.dumps(record), encoding="utf-8")
                if attempts >= FX_MAX_ATTEMPTS:
                    _fx_fail_alert(day, "rejected_limit", need, amount)
                return "rejected" if attempts < FX_MAX_ATTEMPTS else "rejected_limit"
            _fx_fail_alert(day, "uncertain", need, amount, f"오류: {str(e)[:120]}")
            return "uncertain"
        except Exception as e:
            _fx_fail_alert(day, "uncertain", need, amount, f"오류 종류: {type(e).__name__}")
            return "uncertain"
        _fx_record_path(day).write_text(json.dumps({"date_kst":day,"result":"ok"}),encoding="utf-8")
        return "ok"
    except FileExistsError:
        return _fx_block_reason(day, now) or "already_done"
    except Exception as e:
        RL.err("auto_fx",e,event_type="decision")
        _fx_fail_alert(day, "error", extra=f"오류 종류: {type(e).__name__}")
        return "error"

# ---------------------------------------------------------------- v1.4.4 판 75: 역자동환전 (달러 → 원화, 하루 1번)
# 켜기는 settings.json auto_rfx {"on": true, "at": "", "max_usd": 1000} (Muse 대화로만 · 기본 꺼짐 · 버튼·메뉴 없음).
# 정방향(maybe_auto_fx)은 그대로. 같은 시간창·공휴일·안전장치를 쓰고, 오늘 정방향 환전이 끝났으면 안 함.
RFX_KEEP_USD, RFX_MIN_USD, FX_GAP_MIN = 1000, 100, 5   # P/VR6 역자동환전(bot_office/fanding_trade.py)과 같은 값. 지시문 판 75

def rfx_amount(est, need):
    """역자동환전 금액 = 보유 달러(추정) − max($1,000, 앞으로 쓸 달러) 를 $10 내림. $100 미만이면 None"""
    try:
        e, n = Decimal(str(est)), Decimal(str(need))
    except Exception:
        return None
    if not e.is_finite() or not n.is_finite():
        return None
    raw = e - max(Decimal(RFX_KEEP_USD), n)
    if raw <= 0:
        return None
    amt = (raw / 10).quantize(Decimal(1), rounding=ROUND_FLOOR) * 10
    return amt if amt >= RFX_MIN_USD else None

def _fx_last_path():
    return Path(SETTINGS["state_dir"]) / "fx_last_at.json"

def _fx_mark_last(now=None):
    """마지막 환전 시각(정방향·역방향 모두, 실행 직전) 기록. 성공 True. 정방향은 실패해도 흐름을 막지 않음"""
    try:
        p = _fx_last_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps({"at": (now or datetime.now(FX_KST)).isoformat()}), encoding="utf-8")
        os.replace(tmp, p)
        return True
    except Exception as e:
        RL.err("fx_last_mark", e, event_type="decision")
        return False

def _fx_minutes_since_last(now):
    """마지막 환전 뒤 지난 분. 기록 없음 → None. 파일이 깨졌으면 예외"""
    p = _fx_last_path()
    if not p.exists():
        return None
    at = datetime.fromisoformat(str(json.loads(p.read_text(encoding="utf-8")).get("at")))
    if at.tzinfo is None:
        at = at.replace(tzinfo=FX_KST)
    return (now - at).total_seconds() / 60

def _fx_forward_result(day):
    """오늘 정방향 환전 기록의 결과. 기록 없음 → None, 읽을 수 없음 → 'unreadable'"""
    p = _fx_record_path(day)
    if not p.exists():
        return None
    try:
        return str(json.loads(p.read_text(encoding="utf-8")).get("result") or "")
    except Exception:
        return "unreadable"

def _rfx_record_path(day):
    return Path(SETTINGS["state_dir"]) / ("auto_rfx_" + day + ".json")

def _rfx_write(day, result, detail="", create=False):
    p = _rfx_record_path(day)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"date_kst": day, "result": result, "detail": detail}
    if create:
        with p.open("x", encoding="utf-8") as f:     # 이미 있으면 FileExistsError → 같은 날 2번째는 안 함
            json.dump(data, f, ensure_ascii=False)
    else:
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

def _rfx_finish(day, result, detail, base, extra=""):
    """기록(running → 결과) + 알림(자금 화면 패널 + 알림 허브). 알림이 실패해도 기록은 남김"""
    try:
        _rfx_write(day, result, detail)
    except Exception as e:
        RL.err("auto_rfx_record", e, event_type="decision")
    if result == "ok":
        txt = f"💱 [역자동환전 완료] · {base}\n✅ 환전 완료" + (f" · {extra}" if extra else "")
        level = "info"
    elif result == "stop":
        txt = f"💱 [역자동환전 중단] · {base}\n⏸️ {detail}\n돈은 움직이지 않았어요. 오늘은 다시 하지 않아요."
        level = "info"
    else:
        txt = (f"💱 [역자동환전 확인 안 됨] · {base}\n⚠️ 실행 결과를 확인하지 못했어요 ({detail}). 환전이 됐을 수도 있어 다시 하지 않아요.\n"
               "메리츠 앱의 환전 내역에서 먼저 확인해 주세요.")
        level = "critical"
    RL.ev("decision", "auto_rfx", result, detail or None, actor="scheduler", level=("INFO" if result == "ok" else "WARN"))
    try:
        send_panel(txt, [])
    except Exception as e:
        RL.err("auto_rfx_panel", e, event_type="decision")
    _hub_alert(hub_name(), level, txt)
    return result

async def maybe_auto_rfx(client, now=None):
    """역자동환전 1회 판단·실행. 어떤 예외도 밖으로 내지 않음(매매 틱을 막지 않음). Dry-run NEVER calls fx_exchange."""
    try:
        return await _auto_rfx_core(client, now)
    except Exception as e:
        RL.err("auto_rfx", e, event_type="decision")
        return "error"

async def _auto_rfx_core(client, now=None):
    now = (now or datetime.now(FX_KST)).astimezone(FX_KST)
    day = now.strftime("%Y-%m-%d")
    hm = now.strftime("%H:%M")
    on, max_usd = auto_rfx_cfg()
    if not on: return "disabled"                                                       # a
    if now.weekday() >= 5 or not ("09:00" <= hm <= "15:30"): return "outside_hours"      # b (정방향과 같은 시간창)
    if not kr_fx_day(now.date()): return "kr_holiday"                                    # c
    if not SETTINGS.get("enabled"): return "disabled"                                    # d
    if not RUN.get("key_ok"): return "key_bad"
    if not RUN.get("dry") and live_gate(): return "gate_blocked"
    cfg = await DcaConfigManager.load()
    if not cfg.get("is_master_active", False): return "master_off"                       # e
    # f: 오늘 정방향이 ok·dry_run 이면 안 함. 결과를 모르는 uncertain·읽기 실패도 안 함(돈이 움직였을 수 있음). no_gap·no_price·stop·기록 없음은 진행
    if _fx_forward_result(day) in ("ok", "dry_run", "uncertain", "unreadable"): return "forward_done"
    if _rfx_record_path(day).exists(): return "already_done"                             # g
    try:                                                                                 # h
        gap = _fx_minutes_since_last(now)
    except Exception as e:
        if RL.once("rfx_last_unreadable"): RL.err("auto_rfx_last_at", e, event_type="decision")
        return "last_unreadable"
    if gap is not None and gap < FX_GAP_MIN: return "too_soon"
    try:                                                                                 # i
        need = Decimal(str(await dca_fx_plan(client, cfg)))
        est = Decimal(str(await asyncio.to_thread(client.api.usd_estimated)))
    except Exception as e:
        if RL.once("rfx_plan_unreadable"): RL.ev("decision", "auto_rfx", "skipped", "plan_unreadable", actor="scheduler", level="WARN", error=type(e).__name__)
        return "no_data"
    amount = rfx_amount(est, need)                                                       # j
    if amount is None: return "no_gap"
    keep = max(Decimal(RFX_KEEP_USD), need)
    base = f"보유 달러(추정) ${est:,.2f} − 남길 달러 ${keep:,.2f} → ${amount:,.2f}"
    try:                                                                                 # n: 실행 전에 running 기록 (재시작해도 다시 안 함)
        _rfx_write(day, "running", "", create=True)
    except FileExistsError:
        return "already_done"
    why = ""                                                                             # k
    if amount > max_usd:
        why = f"1회 상한 ${max_usd:,.0f}를 넘어요"
    else:
        try: cash = Decimal(str(await asyncio.to_thread(client.api.usd_cash_or_zero)))
        except Exception: cash = None
        if cash is None or not cash.is_finite():
            why = "결제된 달러(예수금)를 못 읽었어요"
        elif amount > cash:
            why = f"결제된 달러(예수금 ${cash:,.2f})보다 많아요 — 미결제 달러는 원화로 못 바꿀 수 있어요"
    rate2, time2 = None, ""
    if not why:                                                                          # l
        try:
            r1 = await asyncio.to_thread(client.api.fx_applied_rate, mnec_clcd="2")
            r2 = await asyncio.to_thread(client.api.fx_applied_rate, mnec_clcd="2")
            rate1, rate2 = Decimal(str(r1["rate"])), Decimal(str(r2["rate"]))
            time2 = str(r2.get("exrt_stnd_time") or "")
            if not (rate1.is_finite() and rate2.is_finite() and rate1 > 0 and rate2 > 0): raise ValueError("rate")
        except Exception as e:
            why = f"매도 적용환율 조회 실패 ({type(e).__name__}) — 환전 가능 시간이 아닐 수 있어요"
        else:
            if abs(rate2 - rate1) / rate1 >= Decimal("0.01"):
                why = f"실행 직전 환율이 {rate1:,.4f} → {rate2:,.4f} 로 1% 이상 바뀌었어요"
    if why:
        return _rfx_finish(day, "stop", why, base)
    RL.ev("decision", "auto_rfx", "ok", "dry_run" if RUN.get("dry") else "live", actor="scheduler", need_usd=float(need), amount_usd=float(amount), rate=float(rate2))
    if RUN.get("dry"):                                                                   # m
        _rfx_write(day, "dry_run", str(amount))
        return "dry_run"
    if not _fx_mark_last(now):
        return _rfx_finish(day, "stop", "마지막 환전 시각을 기록하지 못해 환전하지 않았어요", base)
    try:                                                                                 # n: 이 호출 한 줄만 실제 돈이 움직임 (mnec_clcd 2 = 외화 매도)
        await asyncio.to_thread(client.api.fx_exchange, f"{amount:.2f}", str(rate2), time2, crcd="USD", mnec_clcd="2")
    except MeritzError as e:
        msg = str(e)
        if e.code == FX_COOLDOWN_CODE:               # 매수 후 5분 안에는 매도 불가 — 증권사가 거절, 돈 안 움직임
            return _rfx_finish(day, "stop", f"매수 직후 5분 안에는 매도할 수 없어요 ({msg})", base)
        return _rfx_finish(day, "uncertain", msg, base)
    except Exception as e:
        return _rfx_finish(day, "uncertain", type(e).__name__, base)
    return _rfx_finish(day, "ok", str(amount), base, f"적용환율 {rate2:,.2f} · 입금 원화 약 {amount * rate2:,.0f}원(환율×달러, 추정)")


_NOTICED_RANGE = set()   # 이번 실행에서 이미 알린 표 (파일 기록과 함께 쓰는 메모리 캐시)

def _table_notice_path(key, gap):
    return Path(SETTINGS["state_dir"]) / ("table_range_notice_" + key + "_" + gap + ".json")

async def maybe_table_range_notice(now=None):
    """표 범위 종료 일주일 전부터 표·종료일별로 한 번 알린다.
    SGOV 전용은 허브 호출 후 기록하고, 구 모드는 패널 전송 실패 시 다음 주기에 재시도한다."""
    try:
        today = (now or datetime.now(FX_KST)).astimezone(FX_KST).date()
        for key, name, gap, start in table_range_notices(today):
            tag = key + "_" + gap
            if tag in _NOTICED_RANGE: continue
            path = _table_notice_path(key, gap)
            if path.exists():
                _NOTICED_RANGE.add(tag); continue
            txt = (f"❓ [표 범위 끝 임박 — 풀이님께 질문]\n"
                   f"• {name}가 {gap} 부터 없습니다 (알림 시작일 {start}, 그 1주일 전).\n"
                   f"• 그 날짜부터는 휴장일·공휴일 여부를 알 수 없습니다. 지금은 아무것도 막지 않았고 환전·주문 동작도 그대로입니다.\n"
                   f"• 표를 새 연도로 늘릴지, {gap} 부터 환전을 막을지 정해 주세요. (정할 때까지 막지 않습니다)")
            only = RUN.get("sgov_only", False)
            if only:
                _hub_alert(hub_name(), "info", txt)
            else:
                res = send_panel(txt, [])
                if not (res and res.get("ok")):
                    RL.ev("decision", "table_range_notice", "failed", "send_failed", actor="scheduler", table=key, gap=gap, level="WARN")
                    continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as f:
                json.dump({"table": key, "gap": gap, "notice_date_kst": today.isoformat()}, f, ensure_ascii=False)
            _NOTICED_RANGE.add(tag)
            RL.ev("decision", "table_range_notice", "ok", None, actor="scheduler", table=key, gap=gap)
            if not only:
                _hub_alert(hub_name(), "info", txt)
    except Exception as e:
        RL.err("table_range_notice", e, event_type="decision")

# ---------------------------------------------------------------- v1.2.6 비서봇 요청·결과·상태 스냅샷 (bridge.py)
# SGOV 설정·장부의 주인은 이 봇 하나. 비서봇은 요청 파일만 쓰고, 이 봇이 검증·실행해 결과 파일을 씀.
BRIDGE_SNAPSHOT_SEC = 300    # 제안값(근거 없음): 상태 스냅샷을 다시 만드는 간격 (요청을 처리한 뒤에도 바로 다시 만듦)
SNAP_SGOV_KEYS = ("enabled", "symbol", "target_usd_total", "tranche_usd", "first_tranche_usd", "tranches_total",
                  "tranches_done", "interval_days", "next_due_date", "skip_jump_pct", "skip_cap_mode", "fx_avg_months",
                  "wait_usd", "skip_streak", "skip_streak_b", "skips_total", "review_hold", "last_decision", "ledger")


async def build_bridge_snapshot(client):
    """비서봇이 읽는 읽기 전용 상태 (키·토큰 없음). 보유 달러는 4번 자금과 같은 곳(client.api.usd_estimated)에서 읽음"""
    cfg = await DcaConfigManager.load()
    sg = SG.sgov_block(copy.deepcopy(cfg))
    now = time.time()
    snap = {"v": 1, "ts": now, "ts_kst": datetime.now(KST_TZ).strftime("%Y-%m-%d %H:%M:%S"), "bot_version": BOT_VERSION,
            "mode": {"enabled": bool(SETTINGS.get("enabled")), "dry_run": bool(RUN.get("dry", True)),
                     "auto_fx_on": bool((SETTINGS.get("auto_fx") or {}).get("on")), "auto_rfx_on": auto_rfx_on(), "master_on": bool(cfg.get("is_master_active", False))},
            "ledger_file": os.path.basename(DcaConfigManager.CONFIG_FILE or ""), "order_window_et": _order_window(),
            "usd": None, "usd_error": None, "need_total": None, "need_sgov": None, "need_stock": None, "need_error": None,
            "sgov": {k: copy.deepcopy(sg.get(k)) for k in SNAP_SGOV_KEYS}, "sgov_tranche_now": SG.tranche_amount(sg),
            "sgov_problems": SG.sgov_problems(sg), "sgov_view_text": SG.build_sgov_view(cfg)[0],
            "skip_x_choices": list(SG.SKIP_X_CHOICES), "cap_modes": dict(SG.CAP_MODES)}
    try: snap["usd"] = round(float(await asyncio.to_thread(client.api.usd_estimated)), 2)
    except Exception as e: snap["usd_error"] = type(e).__name__
    from main import FxNoPrice as _NoPrice   # funds_split(t_ui) 이 쓰는 것과 같은 모듈의 예외 (build_funds_view 와 같은 방식)
    try:
        if RUN.get("sgov_only"):
            # 휴장일 다음 거래일의 SGOV 필요액도 주식분으로 잡히지 않게 한다.
            snap["need_total"] = snap["need_sgov"] = await dca_fx_plan(client, cfg)
            snap["need_stock"] = 0.0
        else:
            snap["need_total"], snap["need_sgov"], snap["need_stock"] = await funds_split(client, cfg)
    except _NoPrice as e: snap["need_error"] = f"참고가 조회 불가: {e}"
    except Exception as e: snap["need_error"] = f"환전 계획 조회 실패: {type(e).__name__}"
    if snap["usd"] is not None and snap["need_total"] is not None:
        usd = Decimal(str(snap["usd"]))
        amt = lambda need: (lambda x: float(x) if x is not None else None)(fx_auto_amount(Decimal(str(need)) - usd))
        # 화면 표시용 (각 쪽 분만 본 값) + 실제 실행 기준(합산 부족분)
        snap["fx_amount_stock_side"], snap["fx_amount_sgov_side"] = amt(snap["need_stock"]), amt(snap["need_sgov"])
        snap["fx_amount_total"] = amt(snap["need_total"])
    try:
        daily = _daily_sgov(client, cfg, snap)
        if daily["positions"]["SGOV"]["balance"] is None:
            try:
                holding = await client.get_symbol_holdings("SGOV")
                client._sgov_balance = (time.time(), holding["qty"])
            except Exception:
                client._sgov_balance = (0, None)
            daily = _daily_sgov(client, cfg, snap)
        snap["daily_check"] = daily
    except Exception:
        checked = datetime.now(KST_TZ)
        snap["daily_check"] = dict(account="sgov", session=checked.astimezone(EST_TZ).date().isoformat(),
                                   checked=checked.isoformat(), expires=(checked + timedelta(days=1)).isoformat(),
                                   positions={"SGOV": {"balance": None}}, decision="issue")
    return snap


async def bridge_handle(req: dict, client):
    """요청 1개 실행 → (상태, 문구, data). 기존 함수만 부르고, 기존 검증을 그대로 다시 함. 부분 적용 없음 (기존 함수가 한 번에 저장)"""
    t, a = req.get("type"), req.get("args") or {}
    if t == "snapshot":
        return "ok", "✅ 상태를 새로 만들었습니다.", {}
    if t == "fx_preview":
        need, usd, amount = await fx_confirm_info(client)
        if amount is None: return "ok", "🔔 환전할 금액 없음", {"need": need, "usd": float(usd), "amount": None}
        scope = "SGOV분" if RUN.get("sgov_only") else "적립 + SGOV 합산분"
        return "ok", (f"💱 이 금액만큼 자동환전할까요? ~${amount:,.2f} · {scope}\n"
                      "기존 낮 자동환전 안전장치 및 시간 제한 적용"), {"need": need, "usd": float(usd), "amount": float(amount)}
    if t == "fx_run":
        code = await run_fx_from_confirm(client)
        return ("ok" if code in ("ok", "dry_run") else "rejected"), f"{'💱' if code in ('ok', 'dry_run') else '⚠️'} 자동환전 결과: {FX_RESULT_KO.get(code, code)}", {"code": code}
    if t == "sgov_seed":
        key, raw = str(a.get("key") or ""), str(a.get("value") or "")
        if key not in SGOV_SEED_KEYS: return "rejected", "⚠️ 저장 거부: SGOV 시드 항목이 아님", {}
        try:
            value = parse_seed_value(key, raw)
            await save_seed_value(await DcaConfigManager.load(), key, value)
        except (ValueError, TypeError) as e:
            return "rejected", f"⚠️ 저장 거부: {e}", {"key": key}
        return "ok", f"✅ 시드 변경 저장 (주문·환전 없음): {SEED_FIELDS[key][0]} = {value}", {"key": key, "value": value}
    if t == "sgov_dist":
        try: val = parse_dist_amount(a.get("amount"))
        except ValueError:
            RL.ev("user_event", "bad_input", "failed", "not_a_number", actor="user", wait_mode="sgov_dist", via="bridge")
            return "rejected", "⚠️ 숫자(달러)를 입력해 주세요. 예: 12.34", {}
        await SG.sgov_add_distribution(val)
        return "ok", f"✅ 분배금 ${val:.2f} 기록 — SGOV 대기 달러로 다음 회차에 재투자합니다.", {"amount": val}
    if t in ("sgov_x", "sgov_mode", "sgov_review_ok"):
        data = {"sgov_x": f"sgovx_{a.get('x')}", "sgov_mode": f"sgovmode_{a.get('mode')}", "sgov_review_ok": "sgov_review_ok"}[t]
        notice = await sgov_menu_action(data)
        return ("ok" if notice else "rejected"), (notice or "⚠️ 허용되지 않은 값이라 바꾸지 않았습니다."), {}
    if t == "sgov_enable":
        want = a.get("on")
        if not isinstance(want, bool): return "rejected", "⚠️ on 값 오류 (true/false)", {}
        cur = bool(SG.sgov_block(await DcaConfigManager.load()).get("enabled"))
        if cur == want: return "ok", "🔔 이미 " + ("켜져" if cur else "꺼져") + " 있어 바꾸지 않았습니다.", {"enabled": cur}
        return "ok", await sgov_menu_action("sgov_toggle"), {"enabled": want}
    if t == "sgov_gate":
        lines = await SG.sgov_preview_lines(client, await DcaConfigManager.load(), datetime.now(EST_TZ).strftime("%Y-%m-%d"))
        return "ok", "🔍 [SGOV 게이트 확인 — 조회만, 주문·저장 없음]\n" + "\n".join(lines), {}
    return "invalid", "⚠️ 모르는 요청", {}


async def bridge_pass(client, now=None):
    """요청 처리 1번 + 필요하면 스냅샷 → 처리한 요청 수"""
    base = BR.bridge_dir(SETTINGS)
    n = 0
    for rid, req, bad, why in BR.pending_requests(base, now):
        rtype = (req or {}).get("type") if isinstance(req, dict) else None
        if bad:
            BR.write_result(base, rid, rtype, bad, f"⚠️ {why}")
            RL.ev("user_event", "bridge_request", "skipped", bad, actor="user", kind=str(rtype)[:20]); n += 1; continue
        BR.write_result(base, rid, rtype, "processing", "처리 중")          # 먼저 표시 → 재시작해도 다시 실행 안 함
        try: st, text, data = await bridge_handle(req, client)
        except Exception as e:
            RL.err("bridge_handle", e, event_type="user_event", kind=rtype)
            st, text, data = "error", f"⚠️ 처리 오류: {type(e).__name__}", {}
        BR.write_result(base, rid, rtype, st, text, data)
        RL.ev("user_event", "bridge_request", "ok" if st == "ok" else "failed", None if st == "ok" else st, actor="user", kind=rtype)
        n += 1
    return n


async def bridge_loop(client):
    last_snap = 0.0
    while True:
        try:
            if SETTINGS.get("state_dir"):
                n = await bridge_pass(client)
                if n or time.time() - last_snap >= float(SETTINGS.get("bridge_snapshot_sec") or BRIDGE_SNAPSHOT_SEC):
                    BR.write_snapshot(BR.bridge_dir(SETTINGS), await build_bridge_snapshot(client)); last_snap = time.time()
                    BR.cleanup_results(BR.bridge_dir(SETTINGS))
                    # 판 76: 알림 파일 정리(3일)는 새 알림 쓸 때만 돌면 새 알림이 없는 날은 파일이 남아, 표시 파일(4일)이 먼저 지워진 뒤 오래된 알림으로 다시 뜬다.
                    #   스냅샷 주기(≤300초)마다 정리해 3일 넘은 알림 파일은 표시보다 먼저 지운다 (bridge.py 주석의 설계 의도대로).
        except Exception as e:
            RL.err("bridge_loop", e, event_type="decision")
        await asyncio.sleep(5)


async def scheduler_loop(client):
    n_pass = 0
    while True:
        n_pass += 1; RL.count("scheduler_tick"); RL.tick()
        _hub_beat(hub_name())
        try:
            refresh_settings()
            await maybe_auto_fx(client)
            await maybe_auto_rfx(client)                         # v1.4.4 판 75: 역자동환전 (기본 꺼짐, 예외는 안에서 처리)
            await maybe_table_range_notice()                     # r4 질문 6: 표 범위 끝 1주일 전 알림 (막지 않음)
            if SETTINGS.get("enabled", False) and RUN.get("key_ok"):
                await SG.sgov_daily_refresh(client)            # 조회만: 공개 환율 자료 + 메리츠 적용환율 기록 (하루 1번)
            now_est = datetime.now(EST_TZ)
            if runtime_info.get("date") != now_est.strftime("%Y-%m-%d"):
                runtime_info["date"] = now_est.strftime("%Y-%m-%d"); runtime_info["count"] = 0
            hm_est = now_est.strftime("%H:%M")
            if not SETTINGS.get("enabled", False):
                if RL.once("disabled"): RL.ev("decision", "scheduler", "skipped", "enabled_false", actor="scheduler")
            elif not RUN.get("key_ok"):
                if RL.once("key_bad"): RL.ev("decision", "scheduler", "skipped", "key_check_failed", actor="scheduler", level="ERROR")
            else:
                t0, t1 = _hm(SETTINGS.get("order_time_et"), "10:05"), _hm(SETTINGS.get("order_deadline_et"), "15:40")
                if now_est.weekday() < 5 and t0 <= hm_est <= t1:
                    RL.new_cid("sch", "us", now_est.strftime("%Y-%m-%d"), n_pass)
                    await execute_us_step(client)
                    if not RUN.get("sgov_only") and hm_est >= _hm(SETTINGS.get("missed_alert_et"), "10:20"): await check_missed_trades_alert(client)
                elif (DcaConfigManager.read_sync().get("pending_orders") or []):
                    await sync_fills(client)                       # 시간 밖이어도 체결 대기분은 정리
        except Exception as e: RL.err("scheduler_pass", e, event_type="decision")
        finally: RL.set_cid("")
        await asyncio.sleep(50)

def _on_stop(signum, frame):
    RL.new_cid("svc", "stop"); RL.ev("state_change", "service_stop", "ok", None, signal=signum)
    RL._maybe_flush(force=True); os._exit(0)

def _wrap_api(api):
    """메리츠 호출: 성공은 세기만, 실패는 오류 기록 (경로 속 값은 가림). 호출 결과·예외는 그대로"""
    orig = api._call
    def _call(method, path, *a, **k):
        t0 = time.time()
        try:
            r = orig(method, path, *a, **k); RL.count("meritz_api_ok"); return r
        except Exception as e:
            RL.err("meritz_api", e, endpoint=str(path).split("?")[0], method=method, ms=int((time.time() - t0) * 1000)); raise
    api._call = _call


class _NoKeyClient:
    """키 확인 실패 시: 메리츠를 한 번도 부르지 않음 (모든 호출이 예외)"""
    def __getattr__(self, name):
        async def _fail(*a, **k): raise MeritzError("키 확인 실패 — 메리츠 호출 안 함")
        return _fail
    def cached_market(self, symbol): return (None, None)


def make_client(s):
    bad, _ = key_problems(s)
    if bad: return _NoKeyClient(), bad
    api = MeritzApi(s["key_file"], os.path.join(s["state_dir"], "meritz_token.json"))
    _wrap_api(api)
    hint = lambda sym: (((s.get("markets") or {}).get(sym) or {}).get("mrkt"), ((s.get("markets") or {}).get(sym) or {}).get("exch_id"))
    return MeritzDcaClient(api, hint), []


def start_service(*, sgov_only=False):
    import fcntl

    state = Path(load_settings()["state_dir"])
    state.mkdir(parents=True, exist_ok=True)
    # 파일은 지우지 않는다. 두 진입점 모두 같은 inode를 종료까지 잠근다.
    with (state / "meritz_dca.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("메리츠 DCA/SGOV 중복 실행 거부", file=sys.stderr)
            return 75
        RUN["locked_state"] = state.resolve()
        try:
            asyncio.run(run_service(sgov_only=sgov_only))
        finally:
            RUN.pop("locked_state", None)
    return 0


async def run_service(*, sgov_only=False):
    RUN["sgov_only"] = sgov_only
    s = refresh_settings()
    RL.setup("meritz_dca", BOT_VERSION, s["state_dir"])
    RL.new_cid("svc", "start")
    if not sgov_only: load_telegram(s.get("telegram_env_file", ""))
    client, bad = make_client(s)
    RL.ev("state_change", "service_start", "ok", None, us_window=f"{s.get('order_time_et')}-{s.get('order_deadline_et')} America/New_York",
          poll_sec=50, enabled=bool(s.get("enabled")), dry_run=bool(s.get("dry_run", True)), key_ok=not bad, tg_ok=bool(t_core.TG_TOKEN))
    signal.signal(signal.SIGTERM, _on_stop)
    if bad:
        txt = "⚠️ [메리츠 적립 키 확인 실패 — 메리츠 호출·주문 안 함]\n" + "\n".join("• " + b for b in bad)
        _hub_alert(hub_name(), "critical", txt)
        if not sgov_only and not poll_blocked(): send_panel(txt, [[{"text": "관제탑", "callback_data": "panel"}]])
    elif not sgov_only and not poll_blocked():
        t, kb = await build_panel_view(client)
        send_panel(f"✨ [메리츠 적립봇 {BOT_VERSION} 시작]\n\n" + t, kb)
    RL.set_cid("")
    tasks = [scheduler_loop(client), bridge_loop(client)]
    if not sgov_only:
        tasks.append(polling_loop(client))
    await asyncio.gather(*tasks)


# ---------------------------------------------------------------- 명령줄 (주문 없음)
async def cmd_check():
    s = refresh_settings()
    print(f"MERITZ_DCA {BOT_VERSION} 점검 (주문 없음)")
    print(f"- enabled={s.get('enabled')} dry_run={s.get('dry_run')} transfer_confirmed={s.get('transfer_confirmed')} 상태파일={os.path.basename(config_path(s))}")
    kb, fp = key_problems(s)
    print(f"- 키 지문: {fp or '-'} ({'OK' if not kb else '문제 있음'})")
    for b in kb: print("  ", b)
    print(f"- 텔레그램(3번 토큰 재사용): {'읽음' if load_telegram(s.get('telegram_env_file', '')) else '못 읽음'} · 폴링 막힘({s.get('poll_block_service')} 실행 중): {poll_blocked()}")
    sp = start_problems(s)
    print(f"- settings.start: {'OK' if not sp else '문제 있음'}")
    for b in sp: print("  ", b)
    real = DcaConfigManager.read_sync(config_path(s, dry=False))
    print(f"- 실주문 장부: {'주입됨 ' + str(real.get('start_injected')) if real.get('start_injected') else '주입 전'}")
    gate = live_gate()
    print("- 실주문 안전장치: " + ("통과" if not gate else "막힘"))
    for g in gate: print("  ·", g)
    if kb: return 1
    client, _ = make_client(s)
    try: print(f"- USD 예수금: ${await client.get_buying_power('USD'):,.2f} (USD 행 없으면 $0)")
    except Exception as e: print(f"  USD 조회 실패: {e}")
    try: print(f"- 장운영 코드: {await client.us_market_status()} (004 = 정규장)")
    except Exception as e: print(f"  장운영 조회 실패: {e}")
    cfg = await DcaConfigManager.load()
    if not cfg.get("stocks") and not sp: cfg = build_start_config(s, source="미리보기")
    tp1, sr = float(cfg.get("tp1_pct", 10)), float(cfg.get("sr_pct", 20))
    for sym, st in cfg.get("stocks", {}).items():
        try:
            m, ex, _ = await client.resolve(sym)
            cur = await client.get_current_price(sym); h = await client.get_symbol_holdings(sym)
        except Exception as e:
            print(f"  {sym}: 조회 실패 {e}"); continue
        q, avg = ledger_of(st)[0], ledger_avg(st)
        pp = (cur / avg - 1) * 100 if avg > 0 else 0.0
        stg = tp_sell_stage(pp, tp1, int(st.get("sold_stage", 0)))
        bq, _c = int_buy_qty(calc_buy_amount(float(st.get("base_amount", 40)), 1.0, q > 0 and pp >= 1.0), float(st.get("buy_carry") or 0), cur, s.get("us_int_buy_mode", "carry"))
        plan = (f"{stg}차 익절 {int_sell_qty(q, sr)}주 매도" if int_sell_qty(q, sr) > 0 else f"{stg}차 구간이나 매도 안 함 (전량 매도가 되는 수량)") if (q > 0 and stg) else (f"매수 {bq}주 (이월 ${_c:.2f})" if st.get("s_mode") in ("buy_1", "buy_2") else st.get("s_mode"))
        print(f"  {sym}: 거래소 {m}/{ex} · 현재가 ${cur:.2f} · 장부 {q:g}주 평단 ${avg:.4f} ({pp:+.2f}%) · 메리츠 {float(h.get('qty') or 0):g}주"
              f" · {st.get('s_mode')} {st.get('s_day')}/{st.get('s_target_days')} · 익절단계 {st.get('sold_stage')} → 오늘 계획: {plan} (N7 배수 미반영)")
    try:
        for line in await SG.sgov_preview_lines(client, cfg, datetime.now(EST_TZ).strftime("%Y-%m-%d")): print(line)
    except Exception as e: print(f"  SGOV 미리보기 실패: {e}")
    return 0


async def cmd_inject(overwrite=False):
    s = refresh_settings()
    bad = start_problems(s) + key_problems(s)[0]
    if not s.get("transfer_confirmed"): bad.append("transfer_confirmed=false (입고 확인 먼저)")
    real_path = config_path(s, dry=False)
    real = DcaConfigManager.read_sync(real_path)
    if real.get("start_injected") and not overwrite: bad.append(f"이미 주입됨 ({real.get('start_injected')}) — 다시 하려면 --overwrite")
    if bad:
        print("주입 안 함:\n" + "\n".join("- " + b for b in bad)); return 1
    client, _ = make_client(s)
    for sym, v in s["start"]["stocks"].items():
        h = await client.get_symbol_holdings(sym.upper())
        if abs(float(h.get("qty") or 0) - float(v["qty"])) > 1e-6:
            print(f"{sym}: 메리츠 잔고 {float(h.get('qty') or 0):g}주 ≠ 시작 수량 {float(v['qty']):g}주 — 입고 미완료 또는 다른 계좌"); return 1
    cfg = build_start_config(s, base=real)
    for sym in s["start"]["stocks"]: cfg["stocks"][sym.upper()]["has_held"] = True
    DcaConfigManager.write_sync(cfg, real_path)
    for sym, st in cfg["stocks"].items():
        if sym in {k.upper() for k in s["start"]["stocks"]}:
            print(f"장부 시작: {sym} {ledger_of(st)[0]:g}주 원금 ${ledger_of(st)[1]:.2f} 평단 ${ledger_avg(st):.4f} · {st['s_mode']} {st['s_day']}/{st['s_target_days']} · 익절단계 {st['sold_stage']}")
    print(f"전체 전원: {'ON' if cfg['is_master_active'] else 'OFF'} · N7: {'켜짐' if cfg.get('n7_enabled') else '꺼짐'}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="메리츠 적립 봇 (meritz_dca)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--fingerprint", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--inject-start", action="store_true")
    g.add_argument("--dry-reset", action="store_true")
    ap.add_argument("--overwrite", action="store_true", help="--inject-start 때 기존 장부 덮어쓰기")
    a = ap.parse_args(argv)
    if a.fingerprint:
        print(key_fingerprint(load_settings()["key_file"])); return 0
    if a.check: return asyncio.run(cmd_check())
    if a.inject_start: return asyncio.run(cmd_inject(a.overwrite))
    if a.dry_reset:
        s = load_settings(); p = config_path(s, dry=True)
        if os.path.exists(p): os.remove(p)
        print("모의 장부 지움 (다음 실행 때 다시 만듦)"); return 0
    return start_service()


if __name__ == "__main__":
    sys.exit(main())
