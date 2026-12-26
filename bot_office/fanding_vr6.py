#!/usr/bin/env python3
# v2.3.6 (2026-12-21) 테슬라 페이퍼 동안 VR6 자동환전에서 테슬라 몫 제외 (환전도 테스트)
# ==========================================================
# FILE: /opt/bot-office/fanding_vr6.py   (FANDING_VR6_vNEXT)
#  vNEXT (2026-12-26, app-fix248): 휴장일·주말에는 직전 거래일 마감 뒤의 daily_check 를 빈 보고로 덮지 않고 남김. 주문·환전 불변.
#  vNEXT (2026-12-26, app-fix238): daily_check 에서 자동주문 꺼짐을 정지로 적지 않고 auto_order 로 따로 남김. 주문·환전 불변.
#  vNEXT (2026-12-26, app-fix236):10분마다 VR6 계좌를 읽어 당일 기초·체결·잔고·가용금·정지를 daily_check 에 남김. 주문·환전 불변.
#  v2.2.4 (2026-12-13, 방 테슬라 v29 백테스트·메리츠 페이퍼 방): 메리츠 2번 계좌를 같이 쓰는 TSLA v29(meritz_tsla) 필요 달러를
#    자동환전 계산에 넣음 — tsla_need_usd() (브리핑 _tsla_need 와 같은 읽기: 설정 mode·initial_seed_usd·pending_seed_usd·state_dir,
#    장부 engine.cash, 장부 없으면 시드 전액, live 아니면 0).
#    · 역자동환전: 남길 달러 = max($1,000, VR6 앞으로 쓸 달러) + TSLA 필요 달러. TSLA 를 못 읽으면 역환전 안 함(로그만).
#    · 정방향 자동환전: 부족 = VR6 필요 + TSLA 필요 − 추정 예수금. TSLA 를 못 읽으면 자동환전 안 함(알림 줄 + 버튼).
#    · 수동 환전·표시용 부족 줄·주문 로직은 그대로.
#  2.7.1 (2026-11-26, 판52 VR6 레이더): 주문표 알림 전에 📡 [VR6 레이더] 현황판을 먼저 보냄 (토스 스나이퍼 레이더 기준). 표에 있는 값만 씀.
#  2.7.0 (2026-11-19, 방 telegram-bot-menu-review 3차): 배수·환전 금액을 숫자 버튼 대신 입력창으로(범위 안내) · 배수는 지금 값→새 값 확인 후 적용 · 단순 이모티콘 제거. 주문·환전 실행 로직 불변.
# 팬딩 VR6기 (TQQQ) — 2주에 한 번 게시글의 표 이미지를 받아 판독 → 메리츠 VR6 계좌에 2주 기간잔량 지정가 예약
#
#  v1.6.0 (2026-11-10) 체결된 매수 줄을 뺀 남은 필요 달러(remaining_need_usd) 추가 — 예약 조회 누적체결수량(acml_cntg_qty) 기준.
#    need_usd()는 그대로(사이클 총액). 남은 필요는 브리핑(need.json)에서만 씀. 조회 실패·행 없음이면 전액으로 폴백.
#  2.6.1 (2026-11-06, 사무실 v1.3.5) 날짜 기준 수정: 표 맨 위 날짜(start_md)를 표 기간 시작일로 삼는다.
#    진행일(next_due)과 정확히 같아야 하던 점검 → '표 시작일이 진행일 기준 14일(interval_days) 안' + '직전 회차 표 시작일과 비교
#    (같으면 중복 표 실패, 14일의 배수만큼 뒤면 다음 회차 정상, 그 밖은 다른 회차 의심 실패)'. 길이(10~12일)·첫 발주일은
#    표 시작일 기준 그대로. next_due·last_done·interval_days·/vr6일정·AI 2회 판독·가격 범위·매도 합계·주문 로직은 그대로.
#  2.6.0 (2026-11-04, 사무실 v1.2.4) 자동주문 켤 때 시간 선택(판독후 1시간뒤 / 첫 발주일 마감 1시간전, 모드 없는 기존 ON 은 마감 10분 전 그대로·지난 시각 소급 안 함) · 메뉴 토글 3종을 동작 표시 버튼으로(⚡ 켜기 / 💤 끄기, 옛 글자는 별칭)
#  2.5.0 (2026-11-04) 자동환전을 주문표 알림 '전'에 실행(알림은 환전 후 달러+환전 줄, 중단·시간 밖이면 바로 알림+수동 버튼) · 정/역방향 우대 시간 평일 09:00~15:30 만 · VR6 원화 역자동환전(💱 역자동환전 토글, 기본 꺼짐, 메리츠 mnec_clcd 2)
#  2.4.0 (2026-11-04) 환전 직관화(💱 환전 → 금액 고르기 버튼 → 확인 → [✅ $XXX 환전 실행]) + VR6 부족금 자동환전(💱 자동환전 토글, 기본 꺼짐, 추정 기준·$10 반올림·회차당 1번, VR6 키만)
#  2.3.0 (2026-10-31) 날짜 대조 강화 (P 날짜 오독과 같은 문제 방지): 진행일과 표 기간 시작이 정확히 일치해야 하고,
#    기간은 시작+11일(보통 월~다음 주 금) 기준으로 10~12일만 통과. 1차 날짜가 기대와 다르고 2차 날짜가 기대와
#    일치하며 숫자(최소·최대·기준·줄)가 모두 같으면 2차 날짜로 정정하고, 아니면 자동주문을 막고 날짜 불일치를 알림에 표시.
#    주문·배수·계좌·환전 로직은 바꾸지 않음. 수동 주문 버튼은 그대로 (점검 실패를 보고 직접 확인 후 누를 수 있음).
#  2.2.1 (2026-10-29) 버튼 글자에서 'VR6' 빼기 (사용자 요청): 📝 주문표 💱 환전 🤖 자동 켜짐/꺼짐 📐 배수 🩺 진단 🔄 재판독 🛠 도구 🏠 처음
#    · 🛠 도구: 📋 받은 표 📅 일정 ⏭ 지금 진행 ❓ 도움말 ⬅️ 메뉴 · P 와 같은 글자는 fanding_trade.route_shared 가 지금 메뉴 기준으로
#      /vr6… 명령으로 바꿔서 넘김 · 새 명령 /vr6도구 · /vr6자동전환 · 예전 'VR6' 글자 버튼도 그대로 동작
#  2.2.0 (2026-10-29) 메뉴 정리 (사용자 시안): 📝 VR6 주문표 💱 VR6 환전 🤖 VR6 자동(누르면 즉시 켜짐↔꺼짐) 📐 VR6 배수
#    🩺 VR6 진단 🔄 VR6 재판독 🛠 VR6 도구 🏠 처음 · 🛠 VR6 도구: 📋 VR6 받은 표 📅 VR6 일정 ⏭ VR6 지금 진행 ❓ VR6 도움말 ⬅️ VR6 메뉴
#    · 버튼 글자에 'VR6' 를 붙임 (P 버튼과 같은 글자면 봇이 구분 못 함) · 메뉴를 열면 상태 두 줄만 · 예전 버튼 글자도 동작
#  2.1.0 (2026-10-29) 환전 버튼 + 09:00 알림
#    - 주문표 알림은 KST 09:00 (메리츠 예약 접수·환전이 되는 시각). 표가 그 전에 오면 09:00 까지 모아 두었다가 보냄
#    - 보유 달러(예수금)가 매수 필요 달러보다 적으면 [💱 환전 금액 확인] 버튼 → 확인 화면 → [✅ 환전 실행]
#      (2차 확인 · 10분 안 · 실행 직전 환율이 1% 넘게 바뀌면 중단 · VR6 계좌 키로만). /vr6환전 · /vr6환전 300
#    - 밤 마감 30분 전 알림은 결정 대기(버튼 안 누름)이거나 달러가 부족할 때만. 자동환전은 없음
#    - 잔고가 표와 달라도 막지 않음: 매도 합계(표×배수) > 매도가능 → 가장 높은 매도가 줄부터 모자란 만큼 줄여 주문
#      (매도가능은 처음 접수 직전에 다시 조회) · 잔고 조회 실패 → 매도 표 수량 그대로 · 보유 수량 차이는 참고 표시만
#    - 거래소 번호를 한 번 알아내면 vr6_exch_seen.json 에 저장 (TQQQ 0주가 돼도 주문 가능)
#  2.0.0 (2026-10-29) 주문 단계 추가
#    - 글의 이미지 중 '매수계획/매도계획' 표를 AI 로 찾아 2번 교차 판독(fanding_trade.vision 사용, P 와 같은 AI)
#    - VR 검산: 매수점 = 최소값 ÷ (체결 전 개수), 매도점 = 최대값 ÷ (체결 전 개수), Pool 은 매수마다 빼고 매도마다 더함.
#      숫자가 하나라도 안 맞으면 '판독 의심' → 자동주문 안 함
#    - 배수: 표는 1배수(줄마다 1주). 배수 ×N 이면 줄마다 N주, 가격은 그대로
#    - 주문: 지정가("1") · 기간잔량("2") · 장개시 발주("0") · 시작일=표 기간 첫 거래일(마감 지난 날은 건너뜀) · 종료일=표 끝날
#      매수·매도 모두. 4번 봇 [✅ 주문]/[❌] · 안 누르면 첫 발주일 예약마감(08:30 ET) 10분 전에 자동주문(점검 모두 통과 시)
#    - 계좌: VR6 전용 키 /etc/bot-office/meritz_vr6.json (P 키와 별도, 토큰 파일도 별도). 키 없으면 주문 안 함
#    - 알림에 매수 필요 달러·보유 달러·부족액 표시 (환전은 사용자가 직접. 자동환전 없음)
#    - 이전 회차 주문은 기간이 끝나면 증권사에서 없어지므로 취소하지 않음
#    - 명령 추가: /vr6주문 · /vr6재판독 · /vr6자동켜기 · /vr6자동끄기
#  1.0.0 표 이미지를 받아 4번 봇에 보여 주는 단계 (진행 일정·배수 관리)
#
#  fanding_trade.py(기존 P 흐름)와 분리: 상태는 vr6.json 따로. fanding_trade.py 가 이 파일을 불러 쓰며,
#  이 파일이 오류가 나도 P 흐름이 멈추지 않도록 fanding_trade.py 쪽에서 예외를 막는다.
#  웹서버(bot-office 계정)는 INBOX 에 파일만 쓰고, 상태 저장·주문은 상시 프로그램(root)만 한다.
# ==========================================================
import fcntl, hashlib, html, json, os, re, tempfile, time, urllib.parse, uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

VERSION = "2.7.5"
R = Path(os.environ.get("OFFICE_ROOT", "/"))
HOME = R / "var/lib/bot-office/fanding"
INBOX = HOME / "inbox"
VDIR = HOME / "vr6"
STATE, LOCKF = HOME / "vr6.json", HOME / ".vr6.lock"
KST, ET = ZoneInfo("Asia/Seoul"), ZoneInfo("America/New_York")
KEYS_VR6 = R / "etc/bot-office/meritz_vr6.json"     # VR6 계좌 키 (P 의 meritz.json 과 별도, GitHub 에 올리지 않음)
TOKEN_VR6 = HOME / "meritz_vr6_token.json"
WEEK = "월화수목금토일"

# 게시글 https://fanding.kr/@laofus/post/226323 은 2026-10-26(월)에 직접 진행한 회차 → 다음은 2주 뒤 월요일
DEFAULTS = {
    "symbol": "TQQQ",
    "multiplier": 2,
    "interval_days": 14,
    "next_due": "2026-11-09",
    "last_done": "2026-10-26",
    "last_post_id": 226323,
    "force": False,
    "seen": [],
    "cycles": {},
    "pc": {},
    "alerted": "",
    # 2.0.0 주문 단계
    "auto_order": True,          # 버튼 안 누르면 첫 발주일 마감 10분 전 자동주문 (점검 모두 통과 시)
    "price_market": "OQ",        # 메리츠 시세 조회 거래소 (TQQQ = 나스닥 OQ)
    "exch_id": "",               # 예약주문 거래소 번호. 비우면 VR6 계좌 잔고에서 찾음
    "cutoff_et": "08:30",        # 예약 마감으로 보는 시각 (미국 동부, 정규장 1시간 전) — P 와 같은 기준
    "alarm_before_min": 30,
    "auto_before_min": 10,
    "submit_kst": "09:01",       # 메리츠 예약 접수는 한국시간 09:00 부터
    "notice_kst": "09:00",       # 주문표 알림 시각 (그 전에 받은 표는 이때 보냄)
    "plans": {},
}

MENU_LABEL, HOME_LABEL = "VR6 매매", "처음"
OLD_MENU_LABELS = ("VR6 메뉴", "VR6 메뉴")      # 예전 키보드·도구에서 돌아오기
# 화면 글자 (P 와 같은 글자 💱 환전·🤖 자동·📐 배수·🩺 진단·🔄 재판독·🛠 도구·❓ 도움말·⬅️ 메뉴 는
#  fanding_trade.route_shared 가 VR6 메뉴일 때 아래 /vr6… 명령으로 바꿔서 넘김)
KB_MAIN = [["주문표", "환전"], ["AUTO", "배수"], ["FXAUTO", "RFXAUTO"], ["진단", "재판독"], ["도구", "처음"]]
KB_TOOLS = [["받은 표", "일정"], ["지금 진행", "도움말"], ["메뉴"]]
AUTO_ON, AUTO_OFF = "자동 켜짐", "자동 꺼짐"          # 옛 글자 (fanding_trade.route_shared 별칭으로만)
# 2.6.0 메뉴 토글 = 동작 표시 (꺼져 있으면 ⚡ 켜기, 켜져 있으면 💤 끄기). P 와 같은 글자 → route_shared 가 /vr6… 로 넘김
AUTO_ON_BTN, AUTO_OFF_BTN = "자동 켜기", "자동 끄기"
FX_ON_BTN, FX_OFF_BTN = "자동환전 켜기", "자동환전 끄기"
RFX_ON_BTN, RFX_OFF_BTN = "역자동환전 켜기", "역자동환전 끄기"
BUTTONS = {"주문표": "/vr6주문", "받은 표": "/vr6표", "일정": "/vr6일정", "지금 진행": "/vr6지금",
           # 2.2.0 글자 (VR6 붙은 버튼)
           "VR6 주문표": "/vr6주문", "VR6 환전": "/vr6환전", "VR6 배수": "/vr6배수", "VR6 진단": "/vr6진단",
           "VR6 재판독": "/vr6재판독", "VR6 받은 표": "/vr6표", "VR6 일정": "/vr6일정",
           "VR6 지금 진행": "/vr6지금", "VR6 도움말": "/vr6도움말", "VR6 도구": "/vr6도구",
           "VR6 자동 켜짐": "/vr6자동전환", "VR6 자동 꺼짐": "/vr6자동전환",
           # 2.2.0 전 버튼 글자
           "VR6 주문": "/vr6주문", "VR6 표": "/vr6표", "VR6 지금 진행": "/vr6지금"}

HELP = ("📋 /vr6주문 이번 회차 주문표·주문 상태 (버튼 다시 띄우기)\n"
        "📋 /vr6표 최근에 받은 표 다시 보기 · /vr6재판독 받은 표를 다시 판독\n"
        "📐 /vr6배수 입력창에 숫자(1~50) 보내면 확인 후 바뀜 (/vr6배수 10 도 확인 화면으로)\n"
        "⏰ /vr6일정 다음 진행일 · /vr6일정 2026-11-09 날짜 바꾸기 · /vr6지금 일정과 상관없이 PC가 다음에 확인할 때 바로 진행\n"
        "🤖 /vr6자동켜기 · /vr6자동끄기 버튼 안 누를 때 자동주문\n"
        "💱 /vr6환전 금액(0 초과 ~ $99,999)을 숫자로 보내기 → 확인 → 실행 · /vr6환전 300 바로 확인 화면 (실행은 확인 버튼에서만)\n"
        "💱 /vr6자동환전 부족금 자동환전 상태 · /vr6자동환전켜기 · /vr6자동환전끄기 (VR6 계좌만, 기본 꺼짐, 평일 09:00~15:30)\n"
        "💱 /vr6역환전자동 남는 달러 원화로 역자동환전 상태 · /vr6역환전자동켜기 · /vr6역환전자동끄기 (VR6 계좌만, 기본 꺼짐)\n"
        "🔄 /vr6진단 PC 연락·계좌 연결·마지막 진행 상태")


# ---------------------------------------------------------- 저장
def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(p, data, mode=0o660):
    if p == STATE and isinstance(data, dict):
        data = data.copy()
        kept = data.pop("daily_check", None)
        try:
            if __package__:
                from .fanding_daily import attach
            else:
                from fanding_daily import attach
            return _write_state(p, attach(data, vr6=True, kept=kept), mode)
        except Exception:
            pass
    return _write_state(p, data, mode)


def _write_state(p, data, mode):
    """원자적 저장. 이미 있는 파일이면 소유자·그룹·권한 유지 (웹서버가 읽을 수 있게)"""
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = p.stat(); uid, gid, mode = st.st_uid, st.st_gid, st.st_mode & 0o777
    except FileNotFoundError:
        st = p.parent.stat(); uid, gid = st.st_uid, st.st_gid
    fd, tmp = tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush(); os.fsync(f.fileno())
        try:
            os.chown(tmp, uid, gid)
        except PermissionError:
            pass
        os.chmod(tmp, mode)
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _fill(st):
    for k, v in DEFAULTS.items():
        if k not in st:
            st[k] = json.loads(json.dumps(v))
    return st


@contextmanager
def locked():
    HOME.mkdir(parents=True, exist_ok=True)
    with open(LOCKF, "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        st = _fill(load(STATE, {}))
        yield st
        save(STATE, st)
        fcntl.flock(lf, fcntl.LOCK_UN)


def today_kst(now=None):
    return (now or datetime.now(KST)).date()


def _d(s):
    return date.fromisoformat(s)


def _wd(d):
    return WEEK[d.weekday()]


def _post_id(url):
    m = re.search(r"/(?:post|posts|p)/(\d+)", url or "")
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------- 웹 수신 (fanding_trade.http_upload 가 토큰 확인 뒤 넘김)
def status_reply(now=None):
    """윈도우 PC 가 '오늘 진행일인가?' 물어볼 때 답. 읽기만 한다."""
    readable = STATE.exists() and os.access(STATE, os.R_OK)
    st = _fill(load(STATE, {}))
    due = bool(st["force"]) or today_kst(now) >= _d(st["next_due"])
    return {"ok": True, "vr6": {"due": due, "cycle": st["next_due"], "last_post_id": int(st["last_post_id"]),
                                "multiplier": st["multiplier"], "symbol": st["symbol"], "force": bool(st["force"]),
                                "state_ok": bool(readable or not STATE.exists())}}


def http_upload(h):
    """X-Fanding-Kind: vr6-status(질문) · vr6(이미지) · vr6-done(한 글 전송 끝). 웹서버는 INBOX 에 파일만 쓴다."""
    kind = h.headers.get("X-Fanding-Kind", "")
    try:
        n = int(h.headers.get("Content-Length", "0"))
    except ValueError:
        n = 0
    stamp = f"{int(time.time())}_{uuid.uuid4().hex[:6]}"
    try:
        INBOX.mkdir(parents=True, exist_ok=True)
        if kind == "vr6-status":
            if n:
                h.rfile.read(min(n, 4096))
            (INBOX / f"{stamp}.vr6ping").write_text(json.dumps(
                {"at": time.time(), "version": h.headers.get("X-Fanding-Version", "")[:20]}), encoding="utf-8")
            return h.send(200, status_reply())
        if kind == "vr6-done":
            if n:
                h.rfile.read(min(n, 4096))
            meta = {"post": h.headers.get("X-Fanding-Post", "")[:300], "count": h.headers.get("X-Fanding-Count", "")[:4],
                    "at": time.time()}
            (INBOX / f"{stamp}.vr6done").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            return h.send(200, {"ok": True})
        if kind == "vr6":
            if not 1000 < n <= 8_000_000:
                return h.send(400, {"error": "bad_size"})
            h.connection.settimeout(60)
            data = h.rfile.read(n)
            if not (data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG" or data[:4] == b"RIFF"):
                return h.send(400, {"error": "not_image"})
            name = f"{int(time.time())}_{hashlib.sha256(data).hexdigest()[:10]}"
            meta = {"kind": "vr6", "post": h.headers.get("X-Fanding-Post", "")[:300],
                    "idx": h.headers.get("X-Fanding-Index", "")[:4], "count": h.headers.get("X-Fanding-Count", "")[:4]}
            (INBOX / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False))
            (INBOX / f"{name}.img").write_bytes(data)
            return h.send(200, {"ok": True})
    except OSError as e:
        return h.send(500, {"error": "save_failed", "detail": str(e)[:200]})
    return h.send(400, {"error": "bad_kind"})


# ---------------------------------------------------------- 상시 프로그램이 INBOX 처리
def _vr6_images_waiting():
    for f in INBOX.glob("*.img"):
        if load(f.with_suffix(".json"), {}).get("kind") == "vr6":
            return True
    return False


def process_inbox(tg):
    INBOX.mkdir(parents=True, exist_ok=True)
    for f in sorted(INBOX.glob("*.vr6ping")):
        info = load(f, {})
        with locked() as st:
            st["pc"] = {"at": info.get("at", time.time()), "version": info.get("version", "")}
        f.unlink(missing_ok=True)
    for f in sorted(INBOX.glob("*.img")):
        mf = f.with_suffix(".json")
        meta = load(mf, {})
        if meta.get("kind") != "vr6":
            continue
        _handle_image(tg, f.read_bytes(), meta)      # 오류가 나면 파일을 지우지 않아 다음 순회에 다시 시도
        f.unlink(missing_ok=True)
        mf.unlink(missing_ok=True)
    if _vr6_images_waiting():
        return                                  # 이미지를 다 처리한 뒤에 '끝' 표시를 처리
    for f in sorted(INBOX.glob("*.vr6done")):
        _handle_done(tg, load(f, {}))
        f.unlink(missing_ok=True)


def _handle_image(tg, data, meta):
    """이미지는 조용히 저장만 (2.0.0). 글 전송이 끝나면(_handle_done) 주문표를 찾아 한 번에 알림"""
    sha = hashlib.sha256(data).hexdigest()
    ext = "png" if data[:4] == b"\x89PNG" else "jpg"
    with locked() as st:
        dup = sha in st["seen"] and not st["force"]
        cycle = st["next_due"]
    if dup:
        print("VR6 이미 받은 이미지 → 무시", flush=True)
        return "dup"
    VDIR.mkdir(parents=True, exist_ok=True)
    name = f"{cycle}_{sha[:8]}.{ext}"
    (VDIR / name).write_bytes(data)
    with locked() as st:
        st["seen"] = ([x for x in st["seen"] if x != sha] + [sha])[-80:]
        cyc = st["cycles"].setdefault(cycle, {"images": [], "post": meta.get("post", "")})
        if name not in cyc["images"]:
            cyc["images"].append(name)
        for k in sorted(st["cycles"])[:-12]:
            st["cycles"].pop(k, None)
    return "ok"


def _handle_done(tg, meta, now=None):
    pid = _post_id(meta.get("post", ""))
    today = today_kst(now)
    with locked() as st:
        cycle = st["next_due"]
        images = st["cycles"].get(cycle, {}).get("images", [])
        advanced = today >= _d(cycle)
        if pid > int(st["last_post_id"]):
            st["last_post_id"] = pid
        if advanced:
            nxt = _d(cycle)
            while nxt <= today:
                nxt += timedelta(days=int(st["interval_days"]))
            st["next_due"] = nxt.isoformat()
            st["last_done"] = today.isoformat()
            st["alerted"] = ""
        st["force"] = False
        mult, sym, nd = st["multiplier"], st["symbol"], _d(st["next_due"])
    tail = (f"다음 진행 예정: {nd.isoformat()}({_wd(nd)})" if advanced
            else f"(일정 밖 수동 전송이라 다음 진행일은 그대로: {nd.isoformat()}({_wd(nd)}))")
    tg.send(f"✅ [VR6 표 수신 완료] · {sym} · 배수 ×{mult}\n받은 이미지 {len(images)}장 · 글 번호 {pid or '?'}\n{tail}\n"
            "주문표(매수계획·매도계획)를 찾아 판독할게요…")
    try:
        build_plan(tg, cycle, now=now)
    except Exception as e:      # 판독 오류로 '끝' 파일이 계속 남아 AI 를 반복 호출하지 않게, 알리고 끝낸다
        replay("vr6_plan_build", "failed", type(e).__name__, event_type="decision", cycle=cycle)
        tg.send(f"⚠️ [VR6 주문표 판독 오류]\n{html.escape(str(e))[:300]}\n주문하지 않았어요. /vr6재판독 으로 다시 해 보세요.")


# ---------------------------------------------------------- 로그 (start.md 2절: 한 줄 JSON, 금액·식별자 없음)
def replay(event, outcome, reason="", event_type="decision", **fields):
    try:
        now = datetime.now(timezone.utc)
        print(json.dumps({"ts_utc": now.isoformat(timespec="seconds"),
                          "ts_kst": now.astimezone(KST).isoformat(timespec="seconds"),
                          "correlation_id": fields.pop("cid", ""), "service": "fanding-vr6", "actor": "scheduler",
                          "event_type": event_type, "event": event, "outcome": outcome, "reason": reason,
                          "version": VERSION, **fields}, ensure_ascii=False), flush=True)
    except Exception:
        pass


# ---------------------------------------------------------- 표 판독 (AI 는 fanding_trade.vision 사용)
_ROW = {"type": "OBJECT", "properties": {"qty": {"type": "INTEGER", "description": "잔여개수"},
                                          "price": {"type": "NUMBER", "description": "매수점/매도점"},
                                          "pool": {"type": "NUMBER", "description": "Pool"}},
        "required": ["qty", "price", "pool"]}
PLAN_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "is_vr_plan": {"type": "BOOLEAN"},
        "reason": {"type": "STRING"},
        "title": {"type": "STRING", "description": "맨 위 제목 (예: VR 6기 41주차)"},
        "start_md": {"type": "STRING", "description": "기간 시작 MM-DD (예: 10월 26일 → 10-26)"},
        "end_md": {"type": "STRING", "description": "기간 끝 MM-DD (예: 11월 6일 → 11-06)"},
        "min_value": {"type": "NUMBER", "description": "매수계획 표의 노란 칸 최소값"},
        "buy_base_qty": {"type": "INTEGER", "description": "매수계획 노란 줄 잔여개수"},
        "buy_base_pool": {"type": "NUMBER", "description": "매수계획 노란 줄 Pool"},
        "buys": {"type": "ARRAY", "items": _ROW},
        "max_value": {"type": "NUMBER", "description": "매도계획 표의 노란 칸 최대값"},
        "sell_base_qty": {"type": "INTEGER", "description": "매도계획 노란 줄 잔여개수"},
        "sell_base_pool": {"type": "NUMBER", "description": "매도계획 노란 줄 Pool"},
        "sells": {"type": "ARRAY", "items": _ROW},
    },
    "required": ["is_vr_plan", "start_md", "end_md", "min_value", "max_value", "buy_base_qty", "sell_base_qty",
                 "buys", "sells"],
}
PLAN_PROMPTS = [
    "이 이미지가 VR(밸류 리밸런싱) '매수계획 / 매도계획' 표인지 판단하고, 맞으면 숫자를 그대로 옮기세요. 계산·추측 금지.\n"
    "특징: 맨 위 'VR 6기 주차 < 월 일 ~ 월 일 >' 제목, 왼쪽 '매수계획 2주간 기간잔량 지정가 예약매수' 표"
    "(칸: 최소값 | 잔여개수 | 매수점 | Pool), 오른쪽 '매도계획' 표(칸: 최대값 | 잔여개수 | 매도점 | Pool).\n"
    "맞으면 is_vr_plan=true. 각 표의 노란 첫 줄(최소값·최대값, 잔여개수, Pool)은 min_value/max_value, *_base_qty, *_base_pool 에,\n"
    "그 아래 줄(매수점·매도점이 빨간 숫자로 있는 줄)은 위에서 아래 순서로 buys / sells 에 {qty: 잔여개수, price: 매수점·매도점, pool: Pool}.\n"
    "기간은 start_md, end_md 를 MM-DD 로. 아니면 is_vr_plan=false 로 하고 숫자 칸은 0, 배열은 빈 배열.",
    "Transcribe this VR trading plan image exactly. Do not compute or guess. If it is not the two-table plan "
    "(left '매수계획' with columns 최소값/잔여개수/매수점/Pool, right '매도계획' with columns 최대값/잔여개수/매도점/Pool), "
    "set is_vr_plan=false. Otherwise: title = top title; start_md/end_md = the date range in the title as MM-DD; "
    "min_value, buy_base_qty, buy_base_pool = the yellow first row of the buy table; buys = each following row top to bottom "
    "as {qty: 잔여개수, price: 매수점, pool: Pool}; max_value, sell_base_qty, sell_base_pool and sells likewise for the sell table. "
    "Copy every decimal digit exactly.",
]


def _ft():
    import fanding_trade          # 같은 폴더. AI 판독 순서·키 설정을 P 와 함께 쓴다
    return fanding_trade


def _num(v, nd=2):
    try:
        x = float(str(v).replace(",", "").replace("$", ""))
        return round(x, nd) if x == x else None
    except (TypeError, ValueError):
        return None


def _md(v):
    m = re.search(r"(\d{1,2})\D+(\d{1,2})", str(v or ""))
    return f"{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else ""


def normalize(r):
    def rows(lst):
        out = []
        for x in lst or []:
            try:
                q = int(x.get("qty"))
            except (TypeError, ValueError, AttributeError):
                continue
            pr, pool = _num(x.get("price")), _num(x.get("pool"))
            if pr and pr > 0:
                out.append({"qty": q, "price": pr, "pool": pool})
        return out
    flag = r.get("is_vr_plan")
    flag = flag if isinstance(flag, bool) else str(flag).strip().lower() in ("true", "yes", "1")
    toint = lambda v: int(v) if str(v).strip().lstrip("-").isdigit() else None
    return {"is_plan": flag, "title": str(r.get("title") or "")[:60], "start_md": _md(r.get("start_md")),
            "end_md": _md(r.get("end_md")), "min_value": _num(r.get("min_value")), "max_value": _num(r.get("max_value")),
            "buy_base_qty": toint(r.get("buy_base_qty")), "buy_base_pool": _num(r.get("buy_base_pool")),
            "sell_base_qty": toint(r.get("sell_base_qty")), "sell_base_pool": _num(r.get("sell_base_pool")),
            "buys": rows(r.get("buys")), "sells": rows(r.get("sells"))}


def core(p):
    rows = lambda lst: tuple((x["qty"], x["price"], x["pool"]) for x in lst)
    return (p["start_md"], p["end_md"], p["min_value"], p["max_value"], p["buy_base_qty"], p["buy_base_pool"],
            p["sell_base_qty"], p["sell_base_pool"], rows(p["buys"]), rows(p["sells"]))


def read_plan(img, avoid=""):
    ft = _ft()
    p = normalize(ft.vision(img, PLAN_PROMPTS[1 if avoid else 0], PLAN_SCHEMA, 3072, avoid=avoid))
    return p, ft.LAST_PROVIDER.get("name", "")


def vr_math(p):
    """VR 표 검산. [(통과?, 설명)] — 표 숫자끼리 맞는지만 본다 (AI 오독 잡기)"""
    out = []
    add = lambda ok, msg: out.append({"ok": bool(ok), "msg": msg})
    mn, mx = p.get("min_value") or 0, p.get("max_value") or 0
    for side, base_q, base_pool, rows, lim in (("매수", p["buy_base_qty"], p["buy_base_pool"], p["buys"], mn),
                                               ("매도", p["sell_base_qty"], p["sell_base_pool"], p["sells"], mx)):
        if not rows:
            add(True, f"{side} 줄 없음 (표에 {side}이 없는 회차)"); continue
        if not base_q or not lim or base_pool is None:
            add(False, f"{side} 표 첫 줄(기준 개수·{'최소값' if side == '매수' else '최대값'}·Pool)을 못 읽음"); continue
        bad, q, pool = [], base_q, base_pool
        step = 1 if side == "매수" else -1
        for r in rows:
            exp_q = q + step
            exp_price = round(lim / q, 2)               # 체결 전 개수로 나눈 값
            exp_pool = round(pool - r["price"] if side == "매수" else pool + r["price"], 2)
            if r["qty"] != exp_q:
                bad.append(f"개수 {r['qty']}(기대 {exp_q})")
            if abs(r["price"] - exp_price) > 0.011:
                bad.append(f"{r['price']:g}(계산 {exp_price:g})")
            if r["pool"] is None or abs(r["pool"] - exp_pool) > 0.011:
                bad.append(f"Pool {r['pool']}(계산 {exp_pool:g})")
            if side == "매수" and exp_pool < -0.005:
                bad.append("Pool 이 0 아래")
            q, pool = exp_q, exp_pool if r["pool"] is None else r["pool"]
        add(not bad, f"{side} 검산 {len(rows)}줄 일치 ({'최소값' if side == '매수' else '최대값'}÷개수, Pool 누적)" if not bad
            else f"{side} 검산 불일치: " + ", ".join(bad[:6]))
    if p["buy_base_qty"] and p["sell_base_qty"]:
        add(p["buy_base_qty"] == p["sell_base_qty"], f"기준 보유 개수 매수표 {p['buy_base_qty']} / 매도표 {p['sell_base_qty']}")
    if p["buy_base_pool"] is not None and p["sell_base_pool"] is not None:
        add(abs(p["buy_base_pool"] - p["sell_base_pool"]) <= 0.011, "기준 Pool 매수표·매도표 같음")
    return out


def table_dates(p, ref):
    """표의 MM-DD 기간 → 실제 날짜 (연도는 진행일에 가장 가까운 해)"""
    try:
        sm, sd = map(int, p["start_md"].split("-")); em, ed = map(int, p["end_md"].split("-"))
        cands = [date(y, sm, sd) for y in (ref.year - 1, ref.year, ref.year + 1)]
        start = min(cands, key=lambda d: abs((d - ref).days))
        end = date(start.year, em, ed)
        if end < start:
            end = date(start.year + 1, em, ed)
        return start, end
    except (ValueError, AttributeError):
        return None, None


def table_start_checks(plan, st):
    """2.6.1: 표 맨 위 날짜(표 기간 시작일) 기준 날짜 점검 → [(ok, msg)].
    ① 범위: 진행일-interval_days ≤ 표 시작일 ≤ 진행일 (예: 진행일 11-09 → 10-26~11-09 시작 표 정상)
    ② 직전 회차 표(다른 회차 중 가장 최근 회차)가 있으면 시작일끼리 비교: 같음=중복 표, interval_days 배수만큼 뒤=다음 회차, 그 밖=다른 회차 의심"""
    s, nd = _d(plan["start"]), _d(plan["cycle"])
    iv = max(1, int(st.get("interval_days") or 14))
    out = []
    lo = nd - timedelta(days=iv)
    in_range = lo <= s <= nd
    out.append((in_range, f"표 시작일 {s}({_wd(s)}) · 표 맨 위 날짜 기준 (진행일 {nd} 기준 {lo}~{nd} 안이면 정상)"
                + ("" if in_range else " → 다른 회차 표 의심, 자동주문 안 함")))
    prev = [(k, pl.get("start")) for k, pl in (st.get("plans") or {}).items()
            if k < plan["cycle"] and isinstance(pl, dict) and pl.get("start")]
    if prev:
        pk, ps = max(prev)
        diff = (s - _d(ps)).days
        if diff == 0:
            out.append((False, f"직전 회차({pk}) 표 시작일 {ps} 와 같음 → 같은 표 중복 의심, 자동주문 안 함"))
        elif diff > 0 and diff % iv == 0:
            out.append((True, f"직전 회차({pk}) 표 시작일 {ps} → {diff}일 뒤 (다음 회차 표)"))
        else:
            out.append((False, f"직전 회차({pk}) 표 시작일 {ps} 와 {diff:+d}일 차이 ({iv}일 배수 아님) → 다른 회차 표 의심, 자동주문 안 함"))
    return out


def expected_period(cycle):
    """진행일 기준 기대 표 기간: 시작=진행일(월요일), 끝=진행일+11일(다음 주 금요일)."""
    ref = _d(cycle)
    return ref, ref + timedelta(days=11)


def _plan_numbers(p):
    """날짜를 제외한 판독 숫자만: 2차 판독으로 날짜를 정정할 때 숫자 일치 여부를 본다."""
    return (p.get("min_value"), p.get("max_value"), p.get("buy_base_qty"), p.get("buy_base_pool"),
            p.get("sell_base_qty"), p.get("sell_base_pool"),
            tuple((x["qty"], x["price"], x["pool"]) for x in p.get("buys", [])),
            tuple((x["qty"], x["price"], x["pool"]) for x in p.get("sells", [])))


# ---------------------------------------------------------- 시간 계산
def _hm(s):
    h, m = str(s).split(":")
    return int(h), int(m)


def cutoff_kst(d, st):
    h, m = _hm(st["cutoff_et"])
    return datetime(d.year, d.month, d.day, h, m, tzinfo=ET).astimezone(KST)


def first_order_day(start, end, now, st):
    """표 기간 안에서 아직 예약 마감 전인 첫 평일 (휴장일은 고려 안 함 — 기간잔량이라 다음 날 다시 나감)"""
    d = start
    while d <= end:
        if d.weekday() < 5 and now < cutoff_kst(d, st):
            return d
        d += timedelta(days=1)
    return None


def deadlines(plan, st):
    cut = cutoff_kst(_d(plan["order_start"]), st)
    return cut - timedelta(minutes=int(st["alarm_before_min"])), cut - timedelta(minutes=int(st["auto_before_min"])), cut


# ---------------------------------------------------------- 메리츠 VR6 계좌 (조회는 읽기만)
def client():
    from meritz_client import Meritz
    return Meritz(KEYS_VR6, token_cache=TOKEN_VR6)


def account(st, m=None):
    snap = {"at": datetime.now(KST).isoformat(timespec="minutes"), "errors": []}
    if not KEYS_VR6.exists():
        snap["errors"].append("VR6 계좌 키 파일 없음 (/etc/bot-office/meritz_vr6.json)")
        return snap
    try:
        m = m or client()
    except Exception as e:
        snap["errors"].append(f"키 파일 읽기 오류: {type(e).__name__}"); return snap
    try:
        pr = m.price(st["symbol"], st["price_market"])
        snap.update(price=pr["price"], prev_close=pr["prev_close"])
    except Exception as e:
        snap["errors"].append(f"시세: {str(e)[:120]}")
    try:
        hold, sellable, exch, avg = m.holding(st["symbol"])
        snap.update(holding=hold, sellable=sellable, exch_id=exch)
        if exch and seen_exch(st["symbol"]) != exch:            # 0주가 돼도 쓰도록 저장
            d = load(EXCH_SEEN, {}); d[st["symbol"]] = exch; save(EXCH_SEEN, d, 0o600)
    except Exception as e:
        snap["errors"].append(f"잔고: {str(e)[:120]}")
    for k, fn in (("usd_cash", "usd_cash"), ("usd_est", "usd_estimated")):
        try:
            snap[k] = getattr(m, fn)()
        except Exception:
            pass
    return snap


# ---------------------------------------------------------- 주문표 만들기
def raw_lines(plan):
    """[(side, price, qty)] — 표의 줄마다 배수만큼"""
    k = int(plan["mult"])
    p = plan["parsed"]
    return [("buy", r["price"], k) for r in p["buys"]] + [("sell", r["price"], k) for r in p["sells"]]


def cap_sells(lines, sellable):
    """매도 합계가 매도가능보다 많으면 가장 높은 매도가 줄부터 모자란 만큼 줄임 (줄 순서·개수 그대로, 0 가능)"""
    if sellable is None:
        return list(lines), 0
    short = sum(q for s, _, q in lines if s == "sell") - int(sellable)
    out, cut = list(lines), 0
    for i in sorted((i for i, (s, _, _) in enumerate(out) if s == "sell"), key=lambda i: -out[i][1]):
        if short <= 0:
            break
        s, pr, q = out[i]
        d = min(q, short)
        out[i] = (s, pr, q - d)
        short -= d; cut += d
    return out, cut


def order_lines(plan, keep_zero=False):
    """실제로 넣을 주문 (매도가능이 모자라면 줄인 수량). keep_zero=True 면 표 줄 순서 그대로(0 포함)"""
    lines, _ = cap_sells(raw_lines(plan), (plan.get("account") or {}).get("sellable"))
    return lines if keep_zero else [x for x in lines if x[2] > 0]


EXCH_SEEN = HOME / "vr6_exch_seen.json"


def seen_exch(symbol):
    return load(EXCH_SEEN, {}).get(symbol)


def need_usd(plan):
    return round(sum(pr * q for s, pr, q in order_lines(plan) if s == "buy"), 2)


def remaining_need_usd(plan, rows=None):
    """체결된 매수 줄을 뺀 남은 필요 달러 (브리핑 need.json용).
    rows: meritz_client.reserved_rows() 원본 행 목록. None이면 체결 정보를 몰라 전액(need_usd)을 돌려준다.
    주문표의 매수 줄마다 접수된 예약(rsev_acpt_srno == 주문 no)을 찾아 누적체결수량(acml_cntg_qty)을 빼고,
    취소된 행(rsev_cncl_yn "Y")은 남은 수량 0, 행이 없으면 전액으로 계산한다 (조회 실패를 체결로 보지 않음).
    need_usd()는 바꾸지 않는다 (사이클 총액, 텔레그램·밤 체크·자동환전은 그대로)."""
    if not plan:
        return None
    if rows is None:
        return need_usd(plan)
    by_no = {}
    for r in rows or []:
        try:
            by_no[int(r.get("rsev_acpt_srno"))] = r
        except (TypeError, ValueError):
            continue
    orders = {}
    for o in (plan.get("orders") or []):
        try:
            orders[int(o.get("i"))] = o
        except (TypeError, ValueError):
            continue
    total = 0.0
    for i, (side, price, qty) in enumerate(order_lines(plan, keep_zero=True)):
        if side != "buy" or qty <= 0:
            continue
        remain = qty
        o = orders.get(i)
        no = None
        if o is not None:
            try:
                no = int(o.get("no")) if o.get("no") is not None else None
            except (TypeError, ValueError):
                no = None
        if no is not None and no in by_no:
            row = by_no[no]
            if str(row.get("rsev_cncl_yn", "N")).upper() == "Y":
                remain = 0
            else:
                try:
                    filled = float(row.get("acml_cntg_qty") or 0)
                except (TypeError, ValueError):
                    filled = 0
                remain = max(0, qty - filled)
        total += price * remain
    return round(total, 2)


def run_checks(plan, st, now):
    p, acc, k = plan["parsed"], plan.get("account") or {}, int(plan["mult"])
    out = []
    add = lambda ok, msg: out.append({"ok": bool(ok), "msg": msg})
    add(plan.get("reads_agree"), "AI 두 번 판독 결과 일치" if plan.get("reads_agree")
        else "AI 두 번 판독 결과가 다르거나 확인 판독 실패 → 숫자 꼭 확인")
    out += vr_math(p)
    if not p["buys"] and not p["sells"]:
        add(False, "주문 줄을 하나도 못 읽음")
    s, e = plan.get("start"), plan.get("end")
    if not s:
        add(False, "표의 기간(시작~끝 날짜)을 못 읽음")
    else:
        exp_s, exp_e = expected_period(plan["cycle"])
        if plan.get("date_corrected"):
            add(True, f"표 기간 날짜 정정됨: 1차 판독 날짜와 달라 2차 판독 날짜로 바로잡음 (기대 {exp_s}~{exp_e})")
        for ok_d, msg_d in table_start_checks(plan, st):      # 2.6.1: 진행일 일치 대신 표 시작일 기준
            add(ok_d, msg_d)
        span = (_d(e) - _d(s)).days if e else -1
        add(10 <= span <= 12, f"표 기간 {s}~{e} · 길이 {span}일 (표 시작일 기준, 보통 11일)" + ("" if 10 <= span <= 12 else " → 기간이 기대와 다름"))
        add(bool(plan.get("order_start")), f"첫 발주일 {plan.get('order_start')} (미국 날짜)" if plan.get("order_start")
            else "표 기간 안에 예약 마감 전인 날이 남지 않음")
    add(1 <= k <= 50, f"배수 ×{k}")
    cur = acc.get("price")
    if cur:
        bad = [r["price"] for r in p["buys"] if not 0.5 * cur <= r["price"] <= 1.5 * cur] + \
              [r["price"] for r in p["sells"] if not 0.5 * cur <= r["price"] <= 2.0 * cur]
        add(not bad, f"가격 범위 정상 (현재가 {cur:g} 기준)" if not bad else f"현재가 {cur:g} 와 너무 먼 가격: {bad[:5]}")
    else:
        add(False, "메리츠 시세 확인 실패 → 가격 대조 못 함")
    sell_q = sum(q for sd, pr, q in raw_lines(plan) if sd == "sell")
    if sell_q:                                   # 잔고 차이로는 막지 않음 (사용자 결정 2026-10-29)
        sa = acc.get("sellable")
        if sa is None:
            add(True, "잔고 조회 실패 → 매도는 표 수량 그대로 (증권사가 거절하면 그 줄만 실패)")
        elif sell_q <= sa:
            add(True, f"매도 합계 {sell_q}주 ≤ 매도가능 {sa}주")
        else:
            add(True, f"매도가능 {sa}주 < 표 매도 {sell_q}주 → 가장 높은 매도가부터 {sell_q - sa}주 줄여 주문")
    if not (st.get("exch_id") or acc.get("exch_id") or seen_exch(st["symbol"])):
        add(False, "거래소 번호를 모름 (VR6 계좌 잔고에 TQQQ 가 없으면 vr6.json 에 exch_id 설정 필요)")
    if not KEYS_VR6.exists():
        add(False, "VR6 계좌 키 없음 (/etc/bot-office/meritz_vr6.json) → 주문 못 함")
    return out, all(x["ok"] for x in out)


def info_lines(plan):
    acc, p, k = plan.get("account") or {}, plan["parsed"], int(plan["mult"])
    need = need_usd(plan)
    L = ["\n💰 [매수 자금 (VR6 계좌)]", f"· 매수 줄이 모두 체결될 때 필요한 달러: ${need:,.2f}"]
    cash, est = acc.get("usd_cash"), acc.get("usd_est")
    L.append("· 보유 달러(예수금): " + (f"${cash:,.2f}" if cash is not None else "조회 불가"))
    if est is not None:
        L.append(f"· 외화 추정 예수금(미결제 포함): ${est:,.2f}")
    gap = usd_gap(plan, acc)
    if gap is None:
        L.append("· TSLA 포함 부족액 확인 불가")
    else:
        L.append(f"· ⚠️ TSLA 포함 부족: ${gap:,.2f} → 환전 필요" if gap > 0 else f"· 부족 없음 (여유 ${-gap:,.2f})")
    L.append("· 부족하면 아래 [환전 금액 확인] 버튼이나 /vr6환전 으로 환전할 수 있어요 (확인 후 실행).")
    base = p.get("buy_base_qty") or p.get("sell_base_qty")
    if base:
        L.append("\n🏛️ [보유 수량 비교]")
        exp = base * k
        if acc.get("holding") is not None:
            diff = acc["holding"] - exp
            L.append(f"· 표 {base}주 × {k} = {exp}주 / VR6 계좌 {acc['holding']}주" + (" (일치)" if not diff else f" (차이 {diff:+d}주)"))
        else:
            L.append(f"· 표 {base}주 × {k} = {exp}주 / VR6 계좌 조회 불가")
    cur = acc.get("price")
    if cur and any(r["price"] >= cur for r in p["buys"]):
        L.append(f"· 참고: 현재가({cur:g})보다 높은 매수점이 있어 첫날 장 시작에 바로 체결될 수 있어요.")
    if acc.get("errors"):
        L.append("· 조회 오류: " + html.escape(" / ".join(acc["errors"]))[:300])
    return L


def plan_text(plan, st, head="📋 [VR6 주문표]"):
    p, k = plan["parsed"], int(plan["mult"])
    L = [f"{head} · {html.escape(p.get('title') or '')} · {st['symbol']} · 배수 ×{k}",
         f"📅 기간 {plan.get('start') or '?'} ~ {plan.get('end') or '?'} · 첫 발주일 {plan.get('order_start') or '-'} (미국)",
         "📐 주문 방식: 지정가 · 기간잔량 · 장개시 발주 (줄마다 " + f"{k}주)"]
    if p["buys"]:
        L.append(f"\n📈 [매수 {len(p['buys'])}줄] (최소값 {p.get('min_value')})")
        L += [f"· {r['price']:g} × {k}주 → 보유 {r['qty'] * k}주" for r in p["buys"]]
    if p["sells"]:
        L.append(f"\n📉 [매도 {len(p['sells'])}줄] (최대값 {p.get('max_value')})")
        capped = [q for sd, _, q in order_lines(plan, keep_zero=True) if sd == "sell"]
        for r, q in zip(p["sells"], capped):
            L.append(f"· {r['price']:g} × {q}주 → 보유 {r['qty'] * k}주" if q == k else
                     f"· {r['price']:g} × {q}주 (표 {k}주 → 매도가능 부족으로 줄임)")
    L += info_lines(plan)
    bad = [x for x in plan["checks"] if not x["ok"]]
    L.append("\n" + ("✅ [안전점검] 모두 통과" if not bad else f"⚠️ [안전점검] {len(bad)}건 미통과"))
    L += ["· " + html.escape(x["msg"]) for x in plan["checks"]]
    if plan["status"] == "pending" and plan.get("order_start"):
        _, auto, cut = deadlines(plan, st)
        mode = auto_mode(st)
        if mode:
            auto = auto_mode_time(plan, st, mode)
        if not st["auto_order"]:
            L.append(f"\n⏰ 자동주문 꺼짐 · 버튼으로 결정해 주세요 (마감 {cut:%m-%d %H:%M} KST)")
        elif plan.get("auto_late"):
            L.append(f"\n⏰ {AUTO_MODES[mode] if mode else '자동주문'}({auto:%m-%d %H:%M})가 지나 자동주문 안 해요 · 버튼으로 결정해 주세요 (마감 {cut:%m-%d %H:%M} KST)")
        elif plan["auto_ok"]:
            L.append(f"\n⏰ 버튼을 안 누르면 {auto:%m-%d %H:%M} KST 에 자동주문해요." + (f" ({AUTO_MODES[mode]})" if mode else ""))
        else:
            L.append("\n⚠️ 점검 미통과라 자동주문 안 해요. 숫자를 확인하고 직접 [주문] 하거나 앱에서 주문해 주세요.")
    return "\n".join(L)


def radar_text(plan, st):
    """📡 [VR6 레이더] — 토스 스나이퍼 레이더 형식. 표(plan)에 있는 값만 씀 (없는 값은 빼).
    판52: Pool은 매도 줄 중 마지막 pool(누적). [다음 자동주문]은 대기 중이면 예약마감, 제출 완료면 다음 표 날짜."""
    p = plan.get("parsed") or {}
    acc = plan.get("account") or {}
    start, end = plan.get("start") or "-", plan.get("end") or "-"
    buys = p.get("buys") or []
    sells = p.get("sells") or []
    if buys:
        buy_s = f"매수 {len(buys)}다리 · 다음 {buys[0]['price']:g} · 필요 ${need_usd(plan):,.2f}"
    else:
        buy_s = "매수 없음"
    if sells:
        sell_s = f"매도 {len(sells)}줄 · 다음 {sells[0]['price']:g}"
    else:
        sell_s = "매도 없음"
    holding = acc.get("holding")
    hold_s = f"{holding}주" if holding is not None else "-"
    pool = None
    for r in sells:
        if r.get("pool") is not None:
            pool = r["pool"]
    pool_s = f"${float(pool):,.2f}" if pool is not None else "-"
    cash = acc.get("usd_cash")
    cash_s = f"${float(cash):,.2f}" if cash is not None else "-"
    gap = usd_gap(plan, acc)
    gap_s = "합산 확인 불가" if gap is None else (f"합산 부족 ${gap:,.2f}" if gap > 0 else "부족 없음")
    if plan.get("status") == "pending" and plan.get("order_start"):
        _, _, cut = deadlines(plan, st)
        next_s = f"예약마감 {cut:%m/%d %H:%M} KST"
    else:
        nxt = st.get("next_due")
        next_s = f"다음 표 {nxt}" if nxt else "다음 표 -"
    L = ["📡 [VR6 레이더] (" + ("🟢 가동중" if st.get("auto_order") else "🔴 꺼짐") + f" · {start}~{end})",
         f"📊 [매수계획] {buy_s}",
         f"📉 [매도계획] {sell_s}",
         f"🏛️ [보유] {hold_s} · Pool {pool_s}",
         f"💱 [달러] 보유 {cash_s} · {gap_s}",
         f"⏰ [다음 자동주문] {next_s}",
         f"🕐 {datetime.now(KST).strftime('%Y-%m-%d %H:%M')} KST"]
    return "\n".join(L)


def usd_gap(plan, acc=None):
    """VR6 매수 필요 달러 + TSLA 현금 - 보유 달러(예수금). 조회 못 하면 None"""
    cash = (acc if acc is not None else plan.get("account") or {}).get("usd_cash")
    tsla = tsla_need_usd()
    return None if cash is None or tsla is None else round(need_usd(plan) + float(tsla) - cash, 2)


def fx_row(plan, acc=None):
    gap = usd_gap(plan, acc)
    if gap is None or gap <= 0:
        return []
    return [[{"text": f"환전 금액 확인 (부족 ${gap:,.2f})", "callback_data": f"vm:fc:{plan['cycle']}:{plan['ver']}"}]]


def plan_rows(plan, decide=True):
    key = f"{plan['cycle']}:{plan['ver']}"
    rows = [[{"text": "주문", "callback_data": f"vm:ok:{key}"}, {"text": "이번엔 안 함", "callback_data": f"vm:no:{key}"}]] if decide else []
    return rows + fx_row(plan)


def build_plan(tg, cycle, now=None):
    """받은 이미지 중 주문표를 찾아 판독·점검하고 4번 봇에 알림. 주문은 tick 이 낸다"""
    now = now or datetime.now(KST)
    st0 = _fill(load(STATE, {}))
    names = [n for n in st0["cycles"].get(cycle, {}).get("images", []) if (VDIR / n).exists()]
    old = st0["plans"].get(cycle)
    if old and old["status"] in ("submitting", "submitted", "partial", "retry", "retry_warn", "approved"):
        tg.send("📋 [VR6 이번 회차는 이미 주문을 진행했어요] · 새로 판독하지 않아요. 상태: /vr6주문")
        return None
    found = None
    for n in reversed(names):                 # 주문표는 보통 글의 마지막 이미지 → 뒤에서부터
        data = (VDIR / n).read_bytes()
        first, ai1 = read_plan(data)
        replay("vr6_image_judged", "ok", "plan" if first["is_plan"] else "not_plan", cycle=cycle, ai=ai1)
        if first["is_plan"] and (first["buys"] or first["sells"]):
            found = (n, data, first, ai1); break
    if not found:
        tg.send(f"⚠️ [VR6 주문표를 못 찾았어요] (이미지 {len(names)}장 확인)\n주문하지 않아요. 받은 표: /vr6표 · 다시: /vr6재판독")
        replay("vr6_plan_found", "skipped", "no_plan_image", event_type="user_visible", cycle=cycle)
        return None
    n, data, first, ai1 = found
    try:
        second, ai2 = read_plan(data, avoid=ai1)
    except Exception as e:
        print("VR6 확인 판독 실패:", e, flush=True)
        second, ai2 = None, ""
    # P 날짜 오독과 같은 경우: 1차 날짜가 기대와 다르고, 2차 날짜가 기대와 일치하며 숫자까지 같으면 2차 날짜로 정정한다.
    # 숫자가 다르거나 2차 날짜도 기대와 다르면 정정하지 않고, 아래 날짜 점검에서 자동주문을 막는다.
    date_corrected = False
    if second:
        exp_s, exp_e = expected_period(cycle)
        exp_md = (f"{exp_s.month:02d}-{exp_s.day:02d}", f"{exp_e.month:02d}-{exp_e.day:02d}")
        first_md = (first.get("start_md"), first.get("end_md"))
        second_md = (second.get("start_md"), second.get("end_md"))
        if first_md != exp_md and second_md == exp_md and _plan_numbers(first) == _plan_numbers(second):
            first = dict(first, start_md=second["start_md"], end_md=second["end_md"])
            date_corrected = True
            replay("vr6_date_crosscheck", "corrected", "second_date_expected_numbers_agree",
                   event_type="decision", cycle=cycle, first_date="-".join(first_md),
                   second_date="-".join(second_md), expected="-".join(exp_md), first_ai=ai1, second_ai=ai2)
        elif first_md != second_md:
            replay("vr6_date_crosscheck", "mismatch", "first_second_date_differ",
                   event_type="decision", cycle=cycle, first_date="-".join(first_md),
                   second_date="-".join(second_md), expected="-".join(exp_md), first_ai=ai1, second_ai=ai2)
    agree = bool(second) and core(first) == core(second)
    ai3 = ""
    if not agree:
        # 풀이님 지시(2026-12-21): 두 판독이 다르면 막고 끝내지 말고 다른 AI로 한 번 더 검증해 다수결로 진행
        try:
            third, ai3 = read_plan(data, avoid=ai2 or ai1)
            if core(third) == core(first):
                agree = True
            elif second and core(third) == core(second):
                first, agree = second, True
            replay("vr6_third_read", "agree" if agree else "mismatch", "majority" if agree else "no_majority",
                   event_type="decision", cycle=cycle, first_ai=ai1, second_ai=ai2, third_ai=ai3)
        except Exception as e:
            print("VR6 세 번째 판독 실패:", e, flush=True)
    with locked() as st:
        start, end = table_dates(first, _d(cycle))
        o_start = first_order_day(start, end, now, st) if start else None
        plan = {"cycle": cycle, "img": n, "parsed": first, "reads_agree": agree, "date_corrected": date_corrected, "ai": [ai1, ai2, ai3] if ai3 else [ai1, ai2],
                "mult": int(st["multiplier"]), "start": start.isoformat() if start else "",
                "end": end.isoformat() if end else "", "order_start": o_start.isoformat() if o_start else "",
                "status": "pending", "orders": [], "ver": int((old or {}).get("ver", 0)) + 1, "alarm_sent": False,
                "received": now.isoformat(timespec="minutes")}
    plan["account"] = account(st)
    head = "📋 [VR6 주문표 도착]" if not old else "📋 [VR6 주문표 (다시 판독)]"
    with locked() as st:
        plan["checks"], plan["auto_ok"] = run_checks(plan, st, now)
        if old and old.get("msg_id"):
            tg.clear_buttons(old["msg_id"])
        hold = now < notice_time(now, st)
        if hold:
            plan["notice_pending"], plan["notice_head"] = True, head
        st["plans"][cycle] = plan
        for k in sorted(st["plans"])[:-6]:
            st["plans"].pop(k, None)
    if hold:
        replay("vr6_plan_ready", "skipped", "held_until_notice_time", event_type="user_visible", cycle=cycle,
               reads_agree=agree, failed_checks=len([x for x in plan["checks"] if not x["ok"]]))
        print(f"VR6 주문표 준비 완료 → {_fill(load(STATE, {}))['notice_kst']} KST 에 알림", flush=True)
        return plan
    send_plan_notice(tg, cycle, head)
    return _fill(load(STATE, {}))["plans"].get(cycle)


def notice_time(now, st):
    h, m = _hm(st["notice_kst"])
    return now.replace(hour=h, minute=m, second=0, microsecond=0)


def send_plan_notice(tg, cycle, head, refresh=False):
    """주문표 사진 + 내용 + 버튼. refresh=True 면 (09:00 보류 뒤) 계좌·점검을 다시 보고 보냄"""
    st = _fill(load(STATE, {}))
    plan = st["plans"].get(cycle)
    if not plan:
        return
    if refresh:
        acc = account(st)
        with locked() as st:
            pl = st["plans"][cycle]
            pl["account"] = acc
            pl["checks"], pl["auto_ok"] = run_checks(pl, st, datetime.now(KST))
            plan = dict(pl)
    try:                                   # 2.5.0: 자동환전이 켜져 있으면 알림 전에 먼저 환전 → 환전 후 달러 + 환전 줄
        if auto_fx_before_notice(cycle):
            st = _fill(load(STATE, {}))
            plan = dict(st["plans"].get(cycle) or plan)
    except Exception as e:
        print("VR6 알림 전 자동환전 오류:", type(e).__name__, e, flush=True)
    text = plan_text(plan, st, head)
    if plan.get("auto_fx_lines"):
        text += "\n\n" + "\n".join(plan["auto_fx_lines"])
    # 판52 VR6 레이더: 주문표 알림 전에 현황판을 먼저 보냄. 이 버전 표에 1번만.
    radar_sent = False
    if plan.get("radar_sent_ver") != plan.get("ver"):
        try:
            rr = tg.send(radar_text(plan, st))
            if (rr or {}).get("message_id"):
                radar_sent = True
        except Exception as e:
            print("VR6 레이더 발송 실패:", type(e).__name__, flush=True)
    tg.photo(VDIR / plan["img"], f"VR6 주문표 · {html.escape(plan['parsed'].get('title') or cycle)}")
    r = tg.send(text, plan_rows(plan, decide=plan["status"] == "pending" and bool(plan["order_start"])) or None)
    with locked() as st:
        if cycle in st["plans"]:
            st["plans"][cycle]["msg_id"] = (r or {}).get("message_id")
            st["plans"][cycle].pop("notice_pending", None)
            if radar_sent:
                st["plans"][cycle]["radar_sent_ver"] = plan.get("ver")
            if (r or {}).get("message_id"):
                st["plans"][cycle]["notice_sent_at"] = datetime.now(KST).isoformat()   # 2.6.0: 판독후 1시간뒤 소급 판단용
    replay("vr6_plan_ready", "ok" if plan["auto_ok"] else "partial", "" if plan["auto_ok"] else "checks_failed",
           event_type="user_visible", cycle=cycle, reads_agree=plan.get("reads_agree"),
           buy_rows=len(plan["parsed"]["buys"]), sell_rows=len(plan["parsed"]["sells"]), mult=plan["mult"],
           failed_checks=len([x for x in plan["checks"] if not x["ok"]]), message_id=(r or {}).get("message_id"))


# ---------------------------------------------------------- 주문 접수 (tick 에서만 호출)
def submit(tg, cycle, confirm_warn=False):
    from meritz_client import WarnNeeded
    st = _fill(load(STATE, {}))
    plan = st["plans"][cycle]
    m = client()
    if not plan["orders"]:          # 처음 접수에만 매도가능 다시 조회 (재시도 때는 수량 고정 → 중복 방지)
        acc0 = account(st, m)
        if acc0.get("sellable") is not None:
            with locked() as st2:
                st2["plans"][cycle]["account"] = acc0
                plan = st2["plans"][cycle]
    exch = st.get("exch_id") or (plan.get("account") or {}).get("exch_id") or seen_exch(st["symbol"])
    if not exch:
        exch = account(st, m).get("exch_id")
    if not exch:
        raise RuntimeError("거래소 번호(exch_id)를 몰라 주문 못 함")
    sd, ed = plan["order_start"].replace("-", ""), plan["end"].replace("-", "")
    done = {(o["side"], o["price"], o["i"]) for o in plan["orders"] if o.get("no")}
    orders = [o for o in plan["orders"] if o.get("no")]
    for i, (side, price, qty) in enumerate(order_lines(plan, keep_zero=True)):
        if qty <= 0 or (side, price, i) in done:
            continue
        o = {"side": side, "price": price, "qty": qty, "i": i, "at": datetime.now(KST).isoformat(timespec="seconds")}
        try:
            r = m.reserve(side, st["symbol"], exch, qty, price, sd, aspr="1", confirm_warn=confirm_warn,
                          hour_code="0", rsev_cls="2", date_end=ed)
            o["no"] = r["no"]
        except WarnNeeded as e:
            o["warn"] = str(e)
        except Exception as e:
            o["err"] = str(e)
        replay("vr6_reserve", "ok" if o.get("no") else "failed", "warn" if o.get("warn") else ("" if o.get("no") else "error"),
               event_type="external_call", cycle=cycle, side=side, line=i, broker_no=o.get("no"))
        orders.append(o)
        time.sleep(0.3)
    n_total = len(order_lines(plan))
    ok = len([o for o in orders if o.get("no")]) == n_total
    acc = account(st, m)
    with locked() as st2:
        pl = st2["plans"][cycle]
        pl["orders"], pl["status"] = sorted(orders, key=lambda o: o["i"]), "submitted" if ok else "partial"
        pl["account_after"] = acc
        plan = pl
    L = [f"{'✅ [VR6 메리츠 예약주문 완료]' if ok else '⚠️ [VR6 메리츠 예약주문 일부 실패]'} · {cycle} 회차 · "
         f"{'자동' if plan.get('approved_by') == 'auto' else '승인'}",
         f"기간잔량 지정가 · 장개시 발주 · {plan['order_start']} ~ {plan['end']} (미국)"]
    for o in plan["orders"]:
        tag = f"접수 #{o['no']}" if o.get("no") else (f"증권사 경고: {o['warn']}" if o.get("warn") else f"{o.get('err')}")
        L.append(f"{'매수' if o['side'] == 'buy' else '매도'} {o['price']:g} × {o['qty']} → {html.escape(str(tag))[:160]}")
    rows = None
    key = f"{cycle}:{plan['ver']}"
    if any(o.get("warn") for o in plan["orders"]):
        L.append("\n증권사 '주문 착오 방지' 경고예요. 숫자가 맞으면 아래 버튼으로 경고 확인 후 다시 넣어요.")
        rows = [[{"text": "경고 확인하고 주문", "callback_data": f"vm:wy:{key}"}]]
    elif not ok:
        rows = [[{"text": "실패한 것만 다시", "callback_data": f"vm:re:{key}"}]]
    plan = dict(plan, account=acc)
    L += info_lines(plan)
    r = tg.send("\n".join(L), rows)
    replay("vr6_orders_result", "ok" if ok else "partial", event_type="user_visible", cycle=cycle,
           accepted=len([o for o in orders if o.get("no")]), total=n_total, message_id=(r or {}).get("message_id"))


# ---------------------------------------------------------- 시간표 처리 (fanding_trade.loop 이 20초마다 부름)
def tick(tg, now=None):
    now = now or datetime.now(KST)
    with locked() as st:
        due = _d(st["next_due"])
        late = (today_kst(now) > due) or (today_kst(now) == due and now.hour >= 18)
        send_late = late and st["alerted"] != st["next_due"]
        if send_late:
            st["alerted"] = st["next_due"]
        pc = st.get("pc") or {}
    if send_late:
        seen = datetime.fromtimestamp(pc["at"], KST).strftime("%m-%d %H:%M") if pc.get("at") else "기록 없음"
        tg.send(f"⚠️ [VR6 진행일({due.isoformat()}, {_wd(due)})이 지났는데 아직 표를 못 받았어요]\n"
                f"PC가 마지막으로 서버에 물어본 때: {seen}\nWindows PC가 켜져 있는지, 팬딩 로그인이 풀리지 않았는지 확인하고 "
                "PC에서 py fanding_vr6.py run 을 실행하세요. 상태는 /vr6진단")
    todo, notices, fx_check = [], [], []
    with locked() as st:
        for cycle, pl in st["plans"].items():
            if pl.get("notice_pending") and now >= notice_time(now, st):
                notices.append((cycle, pl.get("notice_head") or "📋 [VR6 주문표 도착]"))
                pl["notice_pending"] = False
            # 밤 마감 30분 전: 이미 승인·접수된 회차는 달러가 모자랄 때만 알림 (결정 대기는 아래에서 따로)
            if (pl["status"] in ("approved", "submitting", "submitted", "partial", "retry", "retry_warn")
                    and pl.get("order_start") and not pl.get("alarm_sent")):
                alarm, _, cut = deadlines(pl, st)
                if alarm <= now < cut:
                    pl["alarm_sent"] = True
                    fx_check.append(cycle)
            if pl["status"] == "submitting" and time.time() - pl.get("submit_t", 0) > 600:
                pl["status"] = "partial"
                tg.send(f"VR6 {cycle} 회차 주문 접수 도중 프로그램이 다시 켜졌어요. 메리츠 앱에서 접수 여부를 확인해 주세요.",
                        [[{"text": "빠진 것만 다시", "callback_data": f"vm:re:{cycle}:{pl['ver']}"}]])
            if pl["status"] not in ("pending", "approved", "retry", "retry_warn") or not pl.get("order_start"):
                continue
            alarm, auto, cut = deadlines(pl, st)
            if now >= cut:                       # 첫 발주일 마감이 지남 → 기간 안의 다음 평일로 미룸
                nxt = first_order_day(_d(pl["order_start"]) + timedelta(days=1), _d(pl["end"]), now, st)
                tg.clear_buttons(pl.get("msg_id"))
                if not nxt:
                    pl["status"] = "expired"
                    tg.send(f"VR6 {cycle} 회차: 표 기간 안에 예약 마감 전인 날이 남지 않아 이번 주문은 넘어갑니다.")
                    continue
                pl["order_start"], pl["alarm_sent"] = nxt.isoformat(), False
                alarm, auto, cut = deadlines(pl, st)
                r = tg.send(f"VR6 {cycle} 회차: 마감이 지나 첫 발주일을 {nxt.isoformat()}(미국)로 미뤘어요. "
                            f"새 마감 {cut:%m-%d %H:%M} KST", plan_rows(pl) if pl["status"] == "pending" else None)
                if pl["status"] == "pending":
                    pl["msg_id"] = (r or {}).get("message_id")
            if pl["status"] == "pending" and st["auto_order"]:
                mode = auto_mode(st)
                at = auto_mode_time(pl, st, mode)
                due = auto_due(pl, st, now)
                if due == "late" and not pl.get("auto_late"):      # 고른 시각이 이미 지남 → 소급 자동주문 안 함, 수동 결정
                    pl["auto_late"] = True
                    tg.send(f"⏰ [VR6 {AUTO_MODES[mode]}({at:%H:%M})가 이미 지나] · {cycle} 회차는 자동주문 안 해요.\n"
                            "주문하려면 아래 버튼으로 결정해 주세요.", plan_rows(pl))
                    continue
                if due == "fire":
                    tg.clear_buttons(pl.get("msg_id"))
                    if pl["auto_ok"]:
                        pl["status"], pl["approved_by"] = "approved", "auto"
                        tg.send(f"🤖 [버튼이 안 눌려 VR6 자동주문 진행] · {cycle} 회차 (점검 모두 통과)")
                    else:
                        pl["status"] = "skipped"
                        bad = "\n".join("  · " + html.escape(x["msg"]) for x in pl["checks"] if not x["ok"])
                        tg.send(f"⏸️ [VR6 자동주문 안 함] · {cycle} 회차\n안전점검을 통과 못 했어요:\n{bad}\n"
                                "필요하면 메리츠 앱에서 직접 주문해 주세요.")
                    replay("vr6_auto_decision", "ok" if pl["auto_ok"] else "skipped",
                           "" if pl["auto_ok"] else "checks_failed", cycle=cycle)
                    continue
                if now >= alarm and not pl.get("alarm_sent"):
                    pl["alarm_sent"] = True
                    tg.send(f"⏰ [VR6 주문 확인 마감 30분 전] · {cycle} 회차\n"
                            + (f"{at:%H:%M} 에 " if not mode else f"{AUTO_MODES[mode]}({at:%H:%M}) ")
                            + (("자동주문합니다." if pl["auto_ok"] else "점검 미통과라 자동주문 안 합니다.") if not pl.get("auto_late")
                               else "시각이 지나 자동주문 안 합니다.")
                            + f"\n매수 필요 달러 ${need_usd(pl):,.2f} — 부족하면 아래 버튼으로 환전할 수 있어요.", plan_rows(pl))
                    continue
            if pl["status"] == "pending" and not st["auto_order"] and now >= alarm and not pl.get("alarm_sent"):
                pl["alarm_sent"] = True
                tg.send(f"⏰ [VR6 결정 대기 · 마감 30분 전] · {cycle} 회차\n자동주문이 꺼져 있어요. 주문하려면 아래 [주문]을 "
                        f"눌러 주세요 (마감 {cut:%H:%M} KST, 지나면 다음 거래일로 미뤄요).", plan_rows(pl))
                continue
            if pl["status"] in ("approved", "retry", "retry_warn") and (now.hour, now.minute) >= _hm(st["submit_kst"]):
                todo.append((cycle, pl["status"] == "retry_warn"))
                pl["status"], pl["submit_t"] = "submitting", time.time()
    for cycle, head in notices:
        try:
            send_plan_notice(tg, cycle, head, refresh=True)
        except Exception as e:
            print("VR6 09:00 알림 오류:", type(e).__name__, e, flush=True)
    for cycle in fx_check:
        try:
            st = _fill(load(STATE, {}))
            pl = st["plans"][cycle]
            acc = account(st)
            gap = usd_gap(pl, acc)
            if gap is not None and gap > 0:
                tg.send(f"⚠️ [VR6 달러 부족] · {cycle} 회차\n매수 줄이 모두 체결되려면 ${need_usd(pl):,.2f} 필요 · "
                        f"보유 달러 ${acc['usd_cash']:,.2f} → TSLA 포함 ${gap:,.2f} 부족\n"
                        "예약은 걸려 있지만 달러가 없으면 매수가 거절될 수 있어요.", fx_row(pl, acc))
            replay("vr6_night_fx_check", "ok" if gap is not None else "failed",
                   "short" if (gap or 0) > 0 else ("enough" if gap is not None else "account_error"),
                   event_type="user_visible", cycle=cycle)
        except Exception as e:
            print("VR6 달러 확인 오류:", type(e).__name__, e, flush=True)
    for cycle, warn in todo:
        try:
            submit(tg, cycle, confirm_warn=warn)
        except Exception as e:
            with locked() as st:
                pl = st["plans"][cycle]; pl["status"] = "partial"; ver = pl["ver"]
            replay("vr6_submit", "failed", type(e).__name__, event_type="external_call", cycle=cycle)
            tg.send(f"⚠️ [VR6 주문 접수 오류] · {cycle}\n{html.escape(str(e))[:400]}",
                    [[{"text": "다시 시도", "callback_data": f"vm:re:{cycle}:{ver}"}]])
    try:
        auto_fx_tick(tg, now)            # 부족금 자동환전 (켜졌을 때만, VR6 키로만)
    except Exception as e:
        print("VR6 자동환전 점검 오류:", type(e).__name__, e, flush=True)
    try:
        auto_rfx_tick(tg, now)           # 원화 역자동환전 (켜졌을 때만, VR6 키로만, 조건 미달은 조용히)
    except Exception as e:
        print("VR6 역자동환전 점검 오류:", type(e).__name__, e, flush=True)
    try:
        daily_tick()                     # 당일 체결·가용금·정지 관측 (읽기 조회만)
    except Exception as e:
        print("VR6 당일 관측 오류:", type(e).__name__, flush=True)


def daily_tick():
    """10분마다 VR6 계좌를 읽어 daily_obs 에 남김 → save() 가 daily_check 로 옮김. 주문·환전 없음"""
    from fanding_daily import due, observe
    st = _fill(load(STATE, {}))
    if not KEYS_VR6.exists() or not due(st, datetime.now(KST)):
        return
    auto = st.get("auto_order")
    # 이 봇에는 정지 스위치가 없다. 자동주문이 꺼져도 승인한 회차는 접수되므로 정지로 적지 않고 따로 남긴다.
    obs = observe(st, client(), vr6=True, paused=False if type(auto) is bool else None, auto_order=auto)
    with locked() as s2:
        s2["daily_obs"] = obs


# ---------------------------------------------------------- 환전 (2.4.0: 금액 고르기 버튼 + 부족금 자동환전, VR6 키로만)
# 수동: 💱 환전 → 금액 고르기 → 확인 화면(아직 실행 아님) → [✅ $XXX 환전 실행]. /vr6환전 300 은 바로 확인 화면.
#       실행 버튼 10분 유효 · 실행 직전 환율 1% 초과 변동 중단 · 대기 정보 1회용(중복 방지) · 결과 불확실하면 다시 안 함.
# 자동: VR6 계좌만 · 기본 꺼짐(P 토글과 따로, vr6.json) · 켠 뒤 받은 주문표의 알림이 나간 뒤 1번 · 추정 예수금 기준.
#       금액·멈춤 규칙은 P 와 같음 (fanding_trade.fx_auto_amount · auto_fx_execute 에 VR6 클라이언트를 넘김).
FX_TTL_MINUTES = 10
FX_SKIP_STATUS = ("cancelled", "expired")
_FX_PICK = {}          # 금액 고르기 화면의 계좌 숫자 (메모리에만)


def _fx_amount(s):
    from decimal import Decimal, InvalidOperation
    try:
        v = Decimal(str(s).replace("$", "").replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None
    return v if v.is_finite() and v > 0 else None


def _fx_plan(st, now=None):
    """이번 회차 주문표: 기간 끝이 오늘 이후이고 취소·기간 지남이 아닌 가장 최근 것"""
    today = today_kst(now).isoformat()
    for k in sorted(st.get("plans") or {}, reverse=True):
        pl = st["plans"][k]
        if pl.get("status") not in FX_SKIP_STATUS and (pl.get("end") or "") >= today:
            return pl
    return None


def _fx_need(plan):
    from decimal import Decimal
    if not plan:
        return None
    try:
        return Decimal(str(need_usd(plan)))
    except Exception:
        return None


def fx_pick_info(plan=None, fresh=True):
    from decimal import Decimal, ROUND_UP
    ft = _ft()
    if not fresh and _FX_PICK and time.time() - _FX_PICK.get("t", 0) < ft.FX_PICK_CACHE_SEC:
        return dict(_FX_PICK)
    st = _fill(load(STATE, {}))
    plan = plan or _fx_plan(st)
    own, tsla = _fx_need(plan), tsla_need_usd()
    need = own + tsla if own is not None and tsla is not None else None
    est = cash = None
    if KEYS_VR6.exists():
        try:
            m = client()
            try:
                est = ft._dec(m.usd_estimated())
            except Exception:
                pass
            try:
                cash = ft._dec(m.usd_cash())
            except Exception:
                pass
        except Exception:
            pass
    gap = max(Decimal(0), need - est).quantize(Decimal("0.01"), rounding=ROUND_UP) if (need is not None and est is not None) else None
    info = {"need": need, "est": est, "cash": cash, "gap": gap,
            "sheet_date": f"{plan['cycle']} 회차 + TSLA" if need is not None else None, "t": time.time()}
    _FX_PICK.clear(); _FX_PICK.update(info)
    return dict(info)


def fx_picker(tg, amount=None, plan=None, msg_id=None, fresh=True):
    """환전 버튼·/vr6환전: 금액 고르기 화면 (실행 안 함)"""
    from decimal import Decimal
    ft = _ft()
    if not KEYS_VR6.exists():
        tg.send("VR6 계좌 키가 없어 환전할 수 없어요 (/etc/bot-office/meritz_vr6.json)."); return
    info = fx_pick_info(plan, fresh=fresh)
    if amount is None:
        amount = info["gap"] if info.get("gap") is not None and info["gap"] > 0 else Decimal(0)
    text, rows = ft.fx_pick_view(info, amount, title="💱 [VR6 환전 — 금액 입력]", prefix="vm")
    ft.fx_screen(tg, text, rows, msg_id)
    ft.await_set("fx", prefix="vm")


def fx_show(tg, amount=None, plan=None, msg_id=None):
    """환전 확인 화면 (실행 안 함). 금액이 없으면 금액 고르기 화면"""
    from decimal import Decimal, ROUND_UP
    ft = _ft()
    if amount is None or amount <= 0:
        return fx_picker(tg, amount=None, plan=plan, msg_id=msg_id)
    st = _fill(load(STATE, {}))
    plan = plan or _fx_plan(st)
    if not KEYS_VR6.exists():
        tg.send("VR6 계좌 키가 없어 환전할 수 없어요 (/etc/bot-office/meritz_vr6.json)."); return
    amount = amount.quantize(Decimal("0.01"))
    back = {"text": "금액 다시 입력", "callback_data": f"vm:pk:{ft.fx_cb_amount(amount)}"}
    cancel = {"text": "취소", "callback_data": "vm:fn"}
    try:
        m = client()
        info = m.fx_applied_rate()
        rate, rtime = Decimal(str(info["rate"])), str(info.get("exrt_stnd_time") or "")
    except Exception as e:
        ft.fx_screen(tg, f"💱 [VR6 환전 — 확인]\n적용환율을 못 가져왔어요 ({html.escape(type(e).__name__)}). "
                     "환전 가능 시간(평일 낮)인지 확인하고 다시 해 주세요. 돈은 움직이지 않았어요.", [[back, cancel]], msg_id); return
    try:
        krw = ft._dec(m.krw_cash())
    except Exception:
        krw = None
    krw_need = amount * rate
    short = (krw_need - krw).quantize(Decimal(1), rounding=ROUND_UP) if krw is not None and krw < krw_need else None
    L = ["💱 [VR6 환전 — 확인] (아직 실행하지 않았어요)"]
    if short is not None:
        L.append(f"⚠️ 원화가 {short:,.0f}원 모자라요 — 그래서 실행 버튼이 없어요. 원화를 먼저 넣거나 금액을 줄여 주세요.")
    L += [f"· 환전할 달러: ${amount:,.2f}",
          f"· 적용환율: {rate:,.4f} (기준 {html.escape(rtime)})",
          f"· 필요 원화(추정): 약 {krw_need:,.0f}원 (수수료 별도 · 실제 금액은 실행 결과 기준)",
          "· VR6 계좌 원화 예수금: " + (f"{krw:,.0f}원" if krw is not None else "조회 불가")]
    if short is not None:
        with locked() as st2:
            st2.pop("fx_pending", None)
        ft.fx_screen(tg, "\n".join(L), [[back, cancel]], msg_id)
        replay("vr6_fx_quote", "skipped", "krw_short", event_type="user_visible", cycle=(plan or {}).get("cycle"))
        return
    with locked() as st2:
        st2["fx_pending"] = {"amount": f"{amount:.2f}", "rate": str(rate), "time": rtime,
                             "created_at": datetime.now(KST).isoformat(), "cycle": (plan or {}).get("cycle")}
    L.append(f"실행 버튼은 {FX_TTL_MINUTES}분 동안 유효해요. 누르면 그때 환율을 다시 보고, 1% 넘게 바뀌었으면 실행하지 않아요.")
    ft.fx_screen(tg, "\n".join(L), [[{"text": f"${amount:,.2f} 환전 실행", "callback_data": f"vm:fx:{amount:.2f}"}],
                                    [back, cancel]], msg_id)
    replay("vr6_fx_quote", "ok", event_type="user_visible", cycle=(plan or {}).get("cycle"))


def fx_exec(tg, cb, amount_str):
    from decimal import Decimal, InvalidOperation
    msg_id = (cb.get("message") or {}).get("message_id")
    tg.answer(cb.get("id"), "환전을 확인할게요")
    tg.clear_buttons(msg_id)
    with locked() as st:
        pend = st.pop("fx_pending", None)
    try:
        amount = Decimal(amount_str)
    except (InvalidOperation, ValueError):
        tg.send("환전 금액이 이상해요. 다시 /vr6환전 으로 열어 주세요."); return
    if not pend or pend.get("amount") != f"{amount:.2f}":
        tg.send("환전 확인 정보가 없거나 금액이 달라요. /vr6환전 으로 다시 열어 주세요. (실행 안 함)"); return
    try:
        age = (datetime.now(KST) - datetime.fromisoformat(pend["created_at"])).total_seconds() / 60
    except (KeyError, ValueError):
        age = 999
    if age > FX_TTL_MINUTES:
        tg.send(f"환전 확인 후 {FX_TTL_MINUTES}분이 지났어요. 환율이 바뀔 수 있어 실행하지 않았어요. /vr6환전 으로 다시 열어 주세요."); return
    try:
        m = client()
        info = m.fx_applied_rate()
        new_rate, new_time = Decimal(str(info["rate"])), str(info.get("exrt_stnd_time") or "")
        old_rate = Decimal(pend["rate"])
    except Exception as e:
        tg.send(f"환전 중단: 실행 직전 환율 조회 실패 ({html.escape(type(e).__name__)}). 돈은 움직이지 않았어요."); return
    if old_rate and abs(new_rate - old_rate) / old_rate > Decimal("0.01"):
        tg.send(f"환율이 {old_rate:,.4f} → {new_rate:,.4f} 로 1% 넘게 바뀌어 실행하지 않았어요. 새 환율로 다시 보여 드릴게요.")
        return fx_show(tg, amount=amount)
    _mark_locked()                         # 마지막 환전 시각 (역자동환전 5분 간격용)
    try:
        res = m.fx_exchange(f"{amount:.2f}", str(new_rate), new_time)      # 이 줄만 실제 돈이 움직인다
    except Exception as e:
        replay("vr6_fx_exchange", "failed", type(e).__name__, event_type="external_call")
        tg.send(f"환전 결과를 확인하지 못했어요 ({html.escape(type(e).__name__)}: {html.escape(str(e))[:150]}).\n"
                "환전이 됐을 수도 있어 다시 실행하지 않았어요. 메리츠 앱의 환전 내역을 먼저 확인해 주세요."); return
    replay("vr6_fx_exchange", "ok", event_type="external_call", broker_no=res.get("tr_srno"))
    acc = account(_fill(load(STATE, {})), m)
    L = _ft().fx_result_lines("✅ [VR6 환전 완료]", amount, res, new_rate, acc)
    pl = _latest_plan(_fill(load(STATE, {})))
    if pl and acc.get("usd_cash") is not None:
        gap = usd_gap(pl, acc)
        if gap is None:
            L.append("· TSLA 포함 부족액 확인 불가")
        else:
            L.append(f"· {pl['cycle']} 회차 매수 필요 ${need_usd(pl):,.2f} → TSLA 포함 " + (f"예수금 기준 아직 ${gap:,.2f} 부족" if gap > 0 else "예수금 기준 충분해요"))
    tg.send("\n".join(L))


# ---------- 부족금 자동환전 · 원화 역자동환전 (VR6 계좌 · VR6 키 /etc/bot-office/meritz_vr6.json 로만)
# 2.5.0: 정방향은 주문표 알림을 보내기 '전'에 실행 (send_plan_notice 안) → 알림은 환전 후 달러 + 환전 줄.
#        정/역방향 모두 우대 시간(KST 평일 09:00~15:30) 안에서만 (fanding_trade.fx_pref_time). P 토글·기록과 따로 (vr6.json).
AUTO_FX_ON, AUTO_FX_OFF = "자동환전 켜짐", "자동환전 꺼짐"
AUTO_RFX_ON, AUTO_RFX_OFF = "역자동환전 켜짐", "역자동환전 꺼짐"


def _toggle(st, key):
    st = st if st is not None else load(STATE, {})
    af = st.get(key) if isinstance(st.get(key), dict) else {}
    return af.get("on") is True, str(af.get("at") or "")


def auto_fx_state(st=None):
    """정방향 (켜짐 여부, 켠 시각). 기록이 없으면 꺼짐. P 의 state.json 과 따로 (vr6.json)"""
    return _toggle(st, "auto_fx")


def auto_rfx_state(st=None):
    """역방향 (켜짐 여부, 켠 시각). 정방향·P 와 별개 · 기록이 없으면 꺼짐"""
    return _toggle(st, "auto_rfx")


def set_auto_fx(tg, on=None):
    with locked() as st:
        cur, _ = auto_fx_state(st)
        new = (not cur) if on is None else bool(on)
        st["auto_fx"] = {"on": new, "at": datetime.now(KST).isoformat()}
    replay("vr6_auto_fx_toggle", "ok", "on" if new else "off", event_type="user_event")
    tg.send(f"💱 [VR6 자동환전 {'켜짐' if new else '꺼짐'}]\n"
            + ("지금부터 새로 오는 주문표에서 추정 예수금 기준 부족이 있으면 주문표 알림 전에 1번 자동환전해요 "
               "(부족 $10 이상 → $10 단위 반올림 · $10 미만 → $100 · 평일 09:00~15:30 만). VR6 계좌만, P 에는 영향 없어요."
               if new else "자동환전하지 않아요. 환전(수동)은 그대로 쓸 수 있어요."), keyboard=keyboard())


def set_auto_rfx(tg, on=None):
    ft = _ft()
    with locked() as st:
        cur, _ = auto_rfx_state(st)
        new = (not cur) if on is None else bool(on)
        st["auto_rfx"] = {"on": new, "at": datetime.now(KST).isoformat()}
    replay("vr6_auto_rfx_toggle", "ok", "on" if new else "off", event_type="user_event")
    tg.send(f"💱 [VR6 역자동환전 {'켜짐' if new else '꺼짐'}]\n"
            + (f"이번 회차 주문이 접수됐거나 남은 주문이 없으면, 평일 09:00~15:30 에 남는 달러를 원화로 1번 바꿔요 "
               f"(보유 달러(추정) − max(${ft.RFX_KEEP_USD:,}, 앞으로 쓸 달러), $10 내림, ${ft.RFX_MIN_USD} 미만이면 안 함). VR6 계좌만."
               if new else "역자동환전하지 않아요."), keyboard=keyboard())


def _mark_locked():
    with locked() as st:
        st["fx_last_at"] = datetime.now(KST).isoformat()


def _auto_fx_eligible(st, pl, now):
    on, on_at = auto_fx_state(st)
    return (on and pl.get("status") not in FX_SKIP_STATUS and (pl.get("end") or "") >= today_kst(now).isoformat()
            and _ft()._after_on(pl.get("received"), on_at))


# ---------- TSLA v29(meritz_tsla) 필요 달러 — 메리츠 2번 계좌를 VR6 와 같이 씀 (v2.2.4)
TSLA_CFG = "etc/meritz-tsla/config.json"


def _tsla_num(v):
    import math
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError, OverflowError):
        return None


def tsla_need_usd():
    """TSLA 전략 현금(Decimal) — 이 계좌 달러 중 VR6 것이 아닌 몫. 못 읽으면 None (호출하는 쪽이 안전쪽으로 멈춤).
    읽기만 함. office_briefing._tsla_need 와 같은 규칙:
      · paper면 0 (테스트 환전, 실제 돈 안 움직임) · 장부(<state_dir>/ledger.json) 없으면 시드 전액(예약 시드 있으면 그것)
      · 장부 있으면 engine.cash (예약 시드 있으면 현금 += 새 시드 − 장부 시드, 음수가 되면 그대로) · 음수는 0"""
    from decimal import Decimal
    missing = object()
    cfg = load(R / TSLA_CFG, missing)
    if not isinstance(cfg, dict):
        print("[VR6 TSLA] 설정 읽기 실패: %s" % (R / TSLA_CFG), flush=True)
        return None
    try:
        mode = str(cfg.get("mode", "")).strip().lower()
        if mode == "paper":
            return Decimal(0)
        if mode != "live":
            raise ValueError("mode 확인 불가")
        seed = _tsla_num(cfg.get("initial_seed_usd"))
        raw_pending = cfg.get("pending_seed_usd")
        pending = _tsla_num(raw_pending)
        if seed is None or seed < 0 or (raw_pending is not None and (pending is None or pending < 0)):
            raise ValueError("시드 값 이상")
        state_dir = str(cfg.get("state_dir") or "").strip()
        if not state_dir:
            raise ValueError("state_dir 없음")
        ledger = R / state_dir.lstrip("/") / "ledger.json"
        try:
            ledger.stat()
        except FileNotFoundError:
            return Decimal(str(round(pending if pending is not None else seed, 2)))
        d = load(ledger, missing)
        if not isinstance(d, dict):
            raise ValueError("장부 읽기 실패")
        e = d["engine"]
        cash, led_seed = _tsla_num(e["cash"]), _tsla_num(e["initial_seed"])
        if cash is None or led_seed is None:
            raise ValueError("장부 값 이상")
        if mode == "live" and pending is not None and cash + (pending - led_seed) >= 0:
            cash += pending - led_seed
        return Decimal(str(round(max(0.0, cash), 2)))
    except (KeyError, TypeError, ValueError, AttributeError, OSError) as exc:
        print("[VR6 TSLA] 확인 불가: %s" % exc, flush=True)
        return None


def auto_fx_core(cycle, pl, now=None):
    """정방향 판단+실행 (VR6 키만). 알림은 보내지 않고 {'result','lines','after'} 를 돌려줌"""
    ft = _ft()
    now = now or datetime.now(KST)
    out = {"result": "no_gap", "lines": [], "after": None}
    if not ft.fx_pref_time(now):
        out["result"] = "outside_hours"
        est0, need0 = ft._dec((pl.get("account") or {}).get("usd_est")), _fx_need(pl)
        tsla0 = tsla_need_usd()
        if est0 is not None and need0 is not None and tsla0 is not None and need0 + tsla0 > est0:
            out["lines"] = ["우대 시간(평일 09:00~15:30) 밖이라 자동환전 안 했어요 · 필요하면 아래 버튼으로 직접 환전"]
        return out
    if not KEYS_VR6.exists():
        out.update(result="stop", lines=["자동환전 안 함: VR6 계좌 키 파일이 없어요 (/etc/bot-office/meritz_vr6.json)"]); return out
    try:
        m = client()                       # VR6 키만 (P 키 안 씀)
    except Exception as e:
        out.update(result="stop", lines=[f"자동환전 안 함: VR6 계좌 키를 못 읽었어요 ({html.escape(type(e).__name__)}) · 버튼으로 직접 환전"])
        return out
    need = _fx_need(pl)
    try:
        est = ft._dec(m.usd_estimated())   # 판단 기준: 추정 예수금 (예수금은 참고만)
    except Exception:
        est = None
    if need is None or est is None:
        out.update(result="unknown", lines=["자동환전 안 함: 추정 예수금을 못 읽어 부족을 계산하지 못했어요 · 버튼으로 직접 환전"])
        return out
    tsla = tsla_need_usd()                 # 같은 계좌의 TSLA 달러는 VR6 것으로 치지 않음
    if tsla is None:
        print("VR6 자동환전 안 함: TSLA 필요 달러 확인 불가", flush=True)
        out.update(result="unknown", lines=["자동환전 안 함: 같은 계좌 TSLA 필요 달러를 못 읽어 부족을 계산하지 못했어요 · 버튼으로 직접 환전"])
        return out
    gap = need + tsla - est
    amount = ft.fx_auto_amount(gap)
    if amount is None:
        return out
    status, info = ft.auto_fx_execute(m, amount, before_exchange=_mark_locked)
    base = f"부족액(추정 기준, TSLA {ft.fx_money(tsla)} 포함) {ft.fx_money(gap)} → 자동환전 {ft.fx_money(amount)}"
    if status == "stop":
        out.update(result="stop", lines=[f"⏸️ [자동환전 중단] · {base}", f"  이유: {html.escape(info['why'])}",
                                         "  돈은 움직이지 않았어요 · 이 회차는 다시 안 해요 · 아래 버튼으로 직접 환전"])
        return out
    if status == "uncertain":
        out.update(result="uncertain", lines=[f"⚠️ [자동환전 결과 확인 안 됨] · {base}",
                                              f"  ({html.escape(info['why'])}) 환전이 됐을 수도 있어 다시 하지 않아요. 메리츠 앱의 환전 내역에서 먼저 확인해 주세요."])
        return out
    after = account(_fill(load(STATE, {})), m)
    full = ft.fx_result_lines(f"✅ [자동환전 완료] · {base}", amount, info["res"], info["rate"], after)
    out.update(result="ok", after=after, full=full, lines=["" + full[0]] + ["  · " + x.replace("· ", "", 1) for x in full[2:6]])
    return out


def auto_fx_before_notice(cycle, now=None):
    """send_plan_notice 에서 알림 전에 부름 (잠금 밖). 켜져 있고 처음인 회차면 먼저 자동환전 → 알림에 넣을 줄"""
    now = now or datetime.now(KST)
    with locked() as st:
        pl = st["plans"].get(cycle)
        if not pl or pl.get("auto_fx_lines") or not _auto_fx_eligible(st, pl, now):
            return []
        done = st.setdefault("auto_fx_done", {})
        rec = done.get(cycle)
        if rec:
            if rec.get("result") == "ok" and str(rec.get("ver")) != str(pl.get("ver")):
                rec["dup_ver"] = pl.get("ver")
                pl["auto_fx_lines"] = ["이 회차는 이미 자동환전했어요 (같은 회차는 1번만) · 더 필요하면 버튼"]
                return pl["auto_fx_lines"]
            return []
        done[cycle] = {"ver": pl.get("ver"), "at": now.isoformat(timespec="seconds"), "result": "running"}
        for k in sorted(done)[:-12]:
            done.pop(k, None)
        plan = dict(pl)
    try:
        r = auto_fx_core(cycle, plan, now)
    except Exception as e:
        print("VR6 자동환전 오류:", type(e).__name__, flush=True)
        r = {"result": "error", "lines": [f"자동환전 처리 오류 ({html.escape(type(e).__name__)}) · 다시 하지 않아요 · 메리츠 앱 환전 내역 확인 후 버튼"],
             "after": None}
    with locked() as st:
        st.setdefault("auto_fx_done", {}).setdefault(cycle, {})["result"] = r["result"]
        pl = st["plans"].get(cycle)
        if pl is not None:
            if r.get("after"):
                pl["account"] = r["after"]          # 환전 후 보유 달러로 알림
            if r["lines"]:
                pl["auto_fx_lines"] = r["lines"]
    replay("vr6_auto_fx", "ok" if r["result"] == "ok" else ("skipped" if r["result"] in ("no_gap", "unknown", "outside_hours") else "failed"),
           r["result"], event_type="external_call" if r["result"] in ("ok", "uncertain") else "decision", cycle=cycle, when="before_notice")
    return r["lines"]


def auto_fx_tick(tg, now=None):
    """예비 경로: 알림이 이미 나간 주문표 중 아직 처리 안 된 회차. 보통은 auto_fx_before_notice 가 먼저 처리"""
    now = now or datetime.now(KST)
    st = _fill(load(STATE, {}))
    if not auto_fx_state(st)[0]:
        return
    done = st.get("auto_fx_done") or {}
    for cycle in sorted(st["plans"]):
        pl = st["plans"][cycle]
        if pl.get("notice_pending") or "msg_id" not in pl or not _auto_fx_eligible(st, pl, now):
            continue
        rec = done.get(cycle)
        if rec:
            if (rec.get("result") == "ok" and str(rec.get("ver")) != str(pl.get("ver"))
                    and str(rec.get("dup_ver")) != str(pl.get("ver"))):
                with locked() as s2:
                    s2.setdefault("auto_fx_done", {}).setdefault(cycle, {})["dup_ver"] = pl.get("ver")
                tg.send(f"⏸️ [VR6 자동환전 안 함] · {cycle} 회차 (새 판독)\n"
                        "이 회차는 이미 자동환전했어요. 같은 회차는 1번만 해요. 더 필요하면 환전으로 직접 해 주세요.")
            continue
        _auto_fx_one(tg, cycle, pl, now)


def _auto_fx_one(tg, cycle, pl, now):
    with locked() as st:                  # 먼저 '진행 중'으로 적고 실행 → 다시 켜져도 같은 회차는 다시 안 함
        d = st.setdefault("auto_fx_done", {})
        if cycle in d:
            return
        d[cycle] = {"ver": pl.get("ver"), "at": datetime.now(KST).isoformat(timespec="seconds"), "result": "running"}
        for k in sorted(d)[:-12]:
            d.pop(k, None)
    try:
        r = auto_fx_core(cycle, pl, now)
    except Exception as e:
        print("VR6 자동환전 오류:", type(e).__name__, flush=True)
        r = {"result": "error", "lines": [f"자동환전 처리 오류 ({html.escape(type(e).__name__)}) · 다시 하지 않아요 · 메리츠 앱 환전 내역 확인"]}
    with locked() as st:
        st.setdefault("auto_fx_done", {}).setdefault(cycle, {})["result"] = r["result"]
    if r.get("full"):                      # 알림이 이미 나간 뒤라 따로 완료 알림 (전체 항목)
        tg.send(f"VR6 · {cycle} 회차\n" + "\n".join(r["full"]))
    elif r["lines"]:
        tg.send(f"💱 [VR6 자동환전] · {cycle} 회차\n" + "\n".join(r["lines"]))
    replay("vr6_auto_fx", "ok" if r["result"] == "ok" else ("skipped" if r["result"] in ("no_gap", "unknown", "outside_hours") else "failed"),
           r["result"], event_type="external_call" if r["result"] in ("ok", "uncertain") else "decision", cycle=cycle, when="after_notice")


# ---------- 원화 역자동환전 (달러 → 원화, VR6 계좌만)
def rfx_cycle(st, now=None):
    """(회차, 앞으로 쓸 달러) 또는 None. 이번 회차 = 기간 끝이 오늘 이후인 가장 최근 주문표.
    접수 완료면 매수 줄 전체 달러(기간 내내 살아 있는 예약), 안 함·자동주문 안 함이면 0. 그 밖(대기·접수 중·일부 실패)은 None"""
    from decimal import Decimal
    pl = _fx_plan(st, now)
    if not pl:
        return None
    if pl.get("status") == "submitted":
        return pl["cycle"], _fx_need(pl)
    if pl.get("status") in ("cancelled", "skipped"):
        return pl["cycle"], Decimal(0)
    return None


def auto_rfx_tick(tg, now=None):
    """tick 끝에서 부름. 조건이 모두 맞을 때만 회차당 1번. 조건 미달은 조용히 넘어감"""
    ft = _ft()
    now = now or datetime.now(KST)
    st = _fill(load(STATE, {}))
    if not auto_rfx_state(st)[0] or not ft.fx_pref_time(now) or not KEYS_VR6.exists():
        return
    cyc = rfx_cycle(st, now)
    if not cyc or cyc[1] is None:
        return
    key, need = cyc
    if key in (st.get("auto_rfx_done") or {}):
        return
    gap = ft._minutes_since(st.get("fx_last_at"), now)
    if gap is not None and gap < ft.FX_GAP_MIN:
        return
    tsla = tsla_need_usd()                 # 같은 계좌 TSLA 달러는 남김. 못 읽으면 안전쪽으로 안 함
    if tsla is None:
        print("VR6 역자동환전 안 함: TSLA 필요 달러 확인 불가", flush=True)
        return
    try:
        m = client()                       # VR6 키만
        est = ft._dec(m.usd_estimated())
    except Exception:
        return
    amount = ft.rfx_amount(est, need, extra_keep=tsla)
    if amount is None:
        return
    with locked() as s2:
        d = s2.setdefault("auto_rfx_done", {})
        if key in d:
            return
        d[key] = {"at": datetime.now(KST).isoformat(timespec="seconds"), "result": "running"}
        for k in sorted(d)[:-12]:
            d.pop(k, None)
    result = _auto_rfx_run(tg, m, key, amount, est, need, tsla)
    with locked() as s2:
        s2.setdefault("auto_rfx_done", {}).setdefault(key, {})["result"] = result
    replay("vr6_auto_rfx", "ok" if result == "ok" else "failed", result,
           event_type="external_call" if result in ("ok", "uncertain") else "decision", cycle=key)


def _auto_rfx_run(tg, m, key, amount, est, need, tsla=0):
    ft = _ft()
    head = "💱 [VR6 역자동환전"
    keep = max(ft._dec(ft.RFX_KEEP_USD), need) + ft._dec(tsla)
    base = (f"· 보유 달러(추정) {ft.fx_money(est)} − 남길 달러 {ft.fx_money(keep)} (TSLA {ft.fx_money(tsla)} 포함)"
            f" → {ft.fx_money(amount)}")
    try:
        cash = ft._dec(m.usd_cash())
    except Exception:
        cash = None
    why = ""
    if amount > ft.RFX_MAX_USD:
        why = f"1회 최대 USD {ft.RFX_MAX_USD:,} 를 넘어요"
    elif cash is None:
        why = "결제된 달러(예수금)를 못 읽었어요"
    elif amount > cash:
        why = f"결제된 달러(예수금 {ft.fx_money(cash)})보다 많아요 — 미결제 달러는 원화로 못 바꿀 수 있어요"
    if why:
        tg.send(f"{head} 중단] · {key} 회차\n{base}\n{html.escape(why)}\n돈은 움직이지 않았어요. 이 회차는 다시 안 해요.")
        return "stop"
    status, info = ft.auto_fx_execute(m, amount, direction="2", before_exchange=_mark_locked)
    if status == "stop":
        tg.send(f"{head} 중단] · {key} 회차\n{base}\n{html.escape(info['why'])}\n돈은 움직이지 않았어요. 이 회차는 다시 안 해요.")
        return "stop"
    if status == "uncertain":
        tg.send(f"⚠️ [VR6 역자동환전 결과 확인 안 됨] · {key} 회차\n{base}\n"
                f"실행 결과를 확인하지 못했어요 ({html.escape(info['why'])}). 환전이 됐을 수도 있어 다시 하지 않아요.\n"
                "메리츠 앱의 환전 내역에서 먼저 확인해 주세요.")
        return "uncertain"
    after = account(_fill(load(STATE, {})), m)
    tg.send("\n".join(ft.fx_result_lines(f"✅ [VR6 역자동환전 완료] · {key} 회차", amount, info["res"], info["rate"], after,
                                         krw_label="입금 원화") + [base]))
    return "ok"


# ---------- 자동주문 시간 선택 (2.6.0): 판독후 1시간뒤(A) / 첫 발주일 마감 1시간전(B). 모드 없는 ON(legacy)은 마감 10분 전
AUTO_MODES = {"A": "판독후 1시간뒤", "B": "마감 1시간전"}


def auto_mode(st):
    m = st.get("auto_mode")
    return m if st.get("auto_order") and m in AUTO_MODES else None


def auto_mode_time(plan, st, mode):
    """자동주문 시각 (KST). A = 표 알림일 09:00 + 1시간, B = 첫 발주일 마감 − 1시간, 모드 없음 = 기존 마감 10분 전"""
    if mode == "A":
        try:
            day = datetime.fromisoformat(str(plan.get("received"))).astimezone(KST).date()
        except (TypeError, ValueError):
            day = datetime.now(KST).date()
        h, m = _hm(st["notice_kst"])
        return datetime(day.year, day.month, day.day, h, m, tzinfo=KST) + timedelta(hours=1)
    if mode == "B":
        return deadlines(plan, st)[2] - timedelta(hours=1)
    return deadlines(plan, st)[1]


def auto_due(plan, st, now):
    """'fire' / 'late'(고른 시각이 이미 지나 소급 안 함) / 'wait'"""
    mode = auto_mode(st)
    at = auto_mode_time(plan, st, mode)
    if now < at:
        return "wait"
    if not mode:
        return "fire"                       # legacy: 기존 그대로
    noticed = plan.get("notice_sent_at") or (plan.get("received") if plan.get("msg_id") else None)
    def after(x):
        try:
            return datetime.fromisoformat(str(x)) > at
        except (TypeError, ValueError):
            return True
    return "late" if after(st.get("auto_mode_at")) or after(noticed) else "fire"


def _ref_plan(st):
    pl = _latest_plan(st)
    return pl if pl and pl["status"] == "pending" and pl.get("order_start") else None


def vr6_auto_picker(tg):
    """자동 켜기 · /vr6자동켜기: 바로 켜지 않고 시간 선택 화면"""
    st = _fill(load(STATE, {}))
    pl = _ref_plan(st)
    if pl:
        times = {m: auto_mode_time(pl, st, m) for m in AUTO_MODES}
        basis = f"{pl['cycle']} 회차 기준, 첫 발주일 {pl['order_start']}"
    else:
        due = _d(st["next_due"])
        h, m = _hm(st["notice_kst"])
        times = {"A": datetime(due.year, due.month, due.day, h, m, tzinfo=KST) + timedelta(hours=1),
                 "B": cutoff_kst(due, st) - timedelta(hours=1)}
        basis = f"다음 진행일 {due.isoformat()} 기준"
    tg.send(f"🤖 [VR6 자동주문 켜기 — 시간을 골라줘]\n(한국시간, {basis})", _ft().auto_pick_rows("vm", times))


def set_vr6_auto(tg, mode):
    """mode 'A'/'B' → 그 시각으로 켬, None → 끔(모드 지움)"""
    with locked() as st:
        if mode in AUTO_MODES:
            st.update(auto_order=True, auto_mode=mode, auto_mode_at=datetime.now(KST).isoformat())
        else:
            st["auto_order"] = False
            st.pop("auto_mode", None); st.pop("auto_mode_at", None)
    replay("vr6_auto_toggle", "ok", (mode or "off"), event_type="user_event")
    if mode in AUTO_MODES:
        st = _fill(load(STATE, {}))
        pl = _ref_plan(st)
        if pl:
            at = auto_mode_time(pl, st, mode)
        else:
            due = _d(st["next_due"])
            at = (datetime(due.year, due.month, due.day, *_hm(st["notice_kst"]), tzinfo=KST) + timedelta(hours=1)
                  if mode == "A" else cutoff_kst(due, st) - timedelta(hours=1))
        when = f"{AUTO_MODES[mode]} ({at:%H:%M}" + (", 첫 발주일 마감 기준)" if mode == "B" else ")")
        tg.send(f"🤖 [VR6 자동주문 켜짐] — {when}에 자동주문해요 (점검 통과 시).", keyboard=keyboard())
    else:
        tg.send("🤖 [VR6 자동주문 꺼짐] — 버튼을 안 누르면 주문하지 않아요.", keyboard=keyboard())


# ---------------------------------------------------------- 4번 봇 메뉴·명령
def keyboard():
    """VR6 메뉴: 자주 쓰는 6개 + 도구·처음. 자동 버튼 글자는 지금 상태"""
    st = _fill(load(STATE, {}))
    auto = AUTO_OFF_BTN if st["auto_order"] else AUTO_ON_BTN
    fxa = FX_OFF_BTN if auto_fx_state(st)[0] else FX_ON_BTN
    rfx = RFX_OFF_BTN if auto_rfx_state(st)[0] else RFX_ON_BTN
    return [[{"text": {"AUTO": auto, "FXAUTO": fxa, "RFXAUTO": rfx}.get(t, t)} for t in row] for row in KB_MAIN]


def tools_keyboard():
    return [[{"text": t} for t in row] for row in KB_TOOLS]


def alias(t):
    return BUTTONS.get(t, t)


STATUS_NAMES = {"pending": "결정 대기", "approved": "주문 대기(곧 접수)", "submitting": "접수 중", "submitted": "접수 완료",
                "partial": "일부 실패", "retry": "다시 접수 대기", "retry_warn": "경고 확인 후 접수 대기",
                "cancelled": "이번엔 안 함", "skipped": "자동주문 안 함(점검 미통과)", "expired": "기간 지남"}


def _latest_plan(st):
    return st["plans"][max(st["plans"])] if st["plans"] else None


def status_line():
    """📡 [VR6 레이더] — 메뉴·처음 화면용 (판55). 이모티콘으로 구역 구분."""
    st = _fill(load(STATE, {}))
    nd = _d(st["next_due"])
    pl = _latest_plan(st)
    last = f"{pl['cycle']} 회차 · {STATUS_NAMES.get(pl['status'], pl['status'])}" if pl else "없음"
    on = "🟢 가동중" if st['auto_order'] else "🔴 꺼짐"
    return (f"📡 [VR6 레이더] ({on} · {st['symbol']} · 배수 ×{st['multiplier']})\n"
            f"🤖 [자동] 자동 {'켜짐' if st['auto_order'] else '꺼짐'}"
            f" · 자동환전 {'켜짐' if auto_fx_state(st)[0] else '꺼짐'} · 역자동환전 {'켜짐' if auto_rfx_state(st)[0] else '꺼짐'}\n"
            f"⏰ [다음 진행] {nd.isoformat()}({_wd(nd)}) · 최근 주문표: {last}")


def summary_text(now=None):
    return status_line()


def diagnosis(now=None):
    st = _fill(load(STATE, {}))
    pc = st.get("pc") or {}
    seen = datetime.fromtimestamp(pc["at"], KST).strftime("%Y-%m-%d %H:%M") if pc.get("at") else "아직 없음"
    cyc = st["cycles"].get(max(st["cycles"])) if st["cycles"] else None
    nd = _d(st["next_due"])
    acc = account(st)
    if acc["errors"]:
        conn = "" + html.escape(" / ".join(acc["errors"]))[:300]
    else:
        conn = (f"연결됨 · TQQQ 보유 {acc.get('holding', '?')}주(매도가능 {acc.get('sellable', '?')}) · "
                f"현재가 {acc.get('price', '?')}" + (f" · 보유 달러 ${acc['usd_cash']:,.2f}" if acc.get("usd_cash") is not None else ""))
    pl = _latest_plan(st)
    return ("🔍 [VR6 진단]\n"
            f"• PC가 마지막으로 서버에 물어본 때: {seen}" + (f" (프로그램 v{html.escape(str(pc.get('version')))})" if pc.get("version") else "") + "\n"
            f"• 다음 진행일: {nd.isoformat()}({_wd(nd)}) · 지금 진행 요청: {'켜짐' if st['force'] else '꺼짐'}\n"
            f"• 마지막 완료: {st['last_done']} · 마지막으로 처리한 글 번호: {st['last_post_id']}\n"
            f"• 최근 받은 표: {len(cyc['images']) if cyc else 0}장\n"
            f"• 최근 주문표: " + (f"{pl['cycle']} · {STATUS_NAMES.get(pl['status'], pl['status'])}" if pl else "없음") + "\n"
            f"• VR6 계좌(조회만): {conn}\n"
            f"• 자동주문: {'켜짐' if st['auto_order'] else '꺼짐'} · 상태 파일: {'있음' if STATE.exists() else '아직 없음(기본값 사용)'}")


def mult_ask(tg):
    """v1.6.0 /vr6배수 (숫자 없이): 설명 + 입력 기다림. 버튼 숫자판은 없앰"""
    ft = _ft()
    cur = _fill(load(STATE, {}))["multiplier"]
    tg.send(ft.explain_text("VR6 배수", f"×{cur}", "1~50 사이 정수",
                            "주문표의 수량에 곱하는 수 (표 수량 × 배수 = 실제 주문 수량)",
                            "다음에 받는 주문표부터 곱하는 수가 바뀜. 이미 받은 결정 대기 주문표는 그때 배수 그대로", "10"))
    ft.await_set("vr6mult")


def mult_confirm(tg, n):
    """새 배수 확인 화면 (지금 값 → 새 값). [바꾸기][취소] 눌러야 바뀜"""
    ft = _ft()
    if not 1 <= n <= 50:
        tg.send("배수는 1~50 사이 정수로 보내 주세요. (예: 10)"); return
    cur = _fill(load(STATE, {}))["multiplier"]
    if n == cur:
        tg.send(f"VR6 지금 배수가 이미 ×{cur} 예요. 바뀐 것이 없어요."); return
    ft._CFM["vr6mult"] = (n, time.time())
    tg.send(f"📐 [VR6 배수 바꾸기 확인]\n지금 값 ×{cur} → 새 값 ×{n}\n다음에 받는 주문표부터 적용돼요. 주문은 바로 나가지 않아요.",
            [[{"text": f"×{n}로 바꾸기", "callback_data": f"vm:mc:{n}"}, {"text": "취소", "callback_data": "vm:mx"}]])


def _set_mult(tg, n):
    """확인 버튼을 누른 뒤에만 호출 (실제 변경)"""
    if not 1 <= n <= 50:
        tg.send("배수는 1~50 사이 정수로 보내 주세요."); return
    with locked() as st:
        old = st["multiplier"]; st["multiplier"] = n
        pl = _latest_plan(st)
        pending = pl and pl["status"] == "pending"
    note = "\n이미 받은 주문표(결정 대기)는 그때 배수 그대로예요. 새 배수로 하려면 /vr6재판독" if pending else ""
    tg.send(f"VR6 배수 ×{old} → ×{n}\n다음에 받는 주문표부터 적용돼요.{note}")


def _shift(tg, days):
    with locked() as st:
        nd = _d(st["next_due"]) + timedelta(days=days)
        st["next_due"] = nd.isoformat(); st["alerted"] = ""
    tg.send(f"다음 진행일을 {nd.isoformat()}({_wd(nd)}) 로 바꿨어요.")


def handle_text(tg, text):
    """처리했으면 True"""
    t = alias(text.strip())
    low = t.lower()
    if t in (MENU_LABEL,) + OLD_MENU_LABELS or low in ("/vr6", "vr6"):
        tg.send(status_line() + "\n아래 버튼에서 골라 주세요. 가끔 쓰는 기능은 도구에 있어요.", keyboard=keyboard()); return True
    if low in ("/vr6도구", "vr6도구"):
        tg.send("🛠️ [VR6 도구] — 가끔 쓰는 기능", keyboard=tools_keyboard()); return True
    if low in ("/vr6자동전환", "vr6자동전환"):             # 옛 자동 버튼 별칭: 켜져 있으면 끄고, 꺼져 있으면 시간 선택
        if _fill(load(STATE, {}))["auto_order"]:
            set_vr6_auto(tg, None)
        else:
            vr6_auto_picker(tg)
        return True
    if low in ("/vr6도움말", "vr6도움말"):
        tg.send("📖 [VR6 사용법]\n" + HELP, keyboard=tools_keyboard()); return True
    m = re.fullmatch(r"(?:/vr6배수|vr6배수)\s*(\d+)?", t, re.I)
    if m:
        if m.group(1):
            mult_confirm(tg, int(m.group(1)))
        else:
            mult_ask(tg)
        return True
    m = re.fullmatch(r"(?:/vr6일정|vr6일정)\s*(\d{4}-\d{2}-\d{2})?", t, re.I)
    if m:
        if m.group(1):
            try:
                nd = date.fromisoformat(m.group(1))
            except ValueError:
                tg.send("날짜를 2026-11-09 모양으로 적어 주세요."); return True
            with locked() as st:
                st["next_due"] = nd.isoformat(); st["alerted"] = ""
            note = "" if nd.weekday() == 0 else f"\n(참고: {_wd(nd)}요일이에요. 보통은 월요일이에요.)"
            tg.send(f"다음 진행일을 {nd.isoformat()}({_wd(nd)}) 로 바꿨어요.{note}")
        else:
            st = _fill(load(STATE, {})); nd = _d(st["next_due"])
            tg.send(f"다음 진행일: {nd.isoformat()}({_wd(nd)}) · 주기 {st['interval_days']}일\n"
                    f"마지막 완료: {st['last_done']}\n날짜 바꾸기: /vr6일정 2026-11-09",
                    [[{"text": "2주 뒤로 미루기", "callback_data": "vm:sh:14"}]])
        return True
    if low in ("/vr6지금", "vr6지금"):
        with locked() as st:
            st["force"] = True
        tg.send("▶️ [VR6 지금 진행] 요청을 켰어요.\nWindows PC에서 py fanding_vr6.py run (또는 run.bat)을 실행하면 "
                "오늘이 진행일이 아니어도 최신 글의 표를 가져와요. 끝나면 요청은 꺼져요."); return True
    if low in ("/vr6표", "vr6표"):
        st = _fill(load(STATE, {}))
        cyc = st["cycles"].get(max(st["cycles"])) if st["cycles"] else None
        names = [n for n in (cyc or {}).get("images", []) if (VDIR / n).exists()][:10]
        if not names:
            tg.send("아직 받은 VR6 표가 없어요."); return True
        for i, n in enumerate(names, 1):
            tg.photo(VDIR / n, f"📋 [VR6 표] {i}/{len(names)} · {st['symbol']} · 현재 배수 ×{st['multiplier']}")
        return True
    if low in ("/vr6주문", "vr6주문"):
        st = _fill(load(STATE, {}))
        pl = _latest_plan(st)
        if not pl:
            tg.send("아직 VR6 주문표가 없어요. 표를 받으면 자동으로 판독해서 알려 드려요."); return True
        head = f"📋 [VR6 주문표] [{STATUS_NAMES.get(pl['status'], pl['status'])}]"
        r = tg.send(plan_text(pl, st, head), plan_rows(pl, decide=pl["status"] == "pending" and bool(pl.get("order_start"))) or None)
        if pl["status"] == "pending" and (r or {}).get("message_id"):
            with locked() as st2:
                old = st2["plans"][pl["cycle"]].get("msg_id")
                st2["plans"][pl["cycle"]]["msg_id"] = r["message_id"]
            tg.clear_buttons(old)
        if pl.get("orders"):
            tg.send("접수 기록\n" + "\n".join(
                f"{'매수' if o['side'] == 'buy' else '매도'} {o['price']:g} × {o['qty']} → "
                + (f"#{o['no']}" if o.get("no") else html.escape(str(o.get("warn") or o.get("err")))[:100]) for o in pl["orders"]))
        return True
    if low in ("/vr6재판독", "vr6재판독"):
        st = _fill(load(STATE, {}))
        if not st["cycles"]:
            tg.send("다시 판독할 VR6 표가 없어요."); return True
        cycle = max(st["cycles"])
        tg.send(f"VR6 {cycle} 회차 표를 다시 판독할게요 (배수 ×{st['multiplier']})…")
        try:
            build_plan(tg, cycle)
        except Exception as e:
            tg.send(f"VR6 재판독 오류: {html.escape(str(e))[:300]}")
        return True
    if low in ("/vr6자동켜기", "vr6자동켜기"):            # 2.6.0: 바로 켜지 않고 시간 선택
        vr6_auto_picker(tg); return True
    if low in ("/vr6자동끄기", "vr6자동끄기"):
        set_vr6_auto(tg, None); return True
    if low in ("/vr6자동환전전환", "vr6자동환전전환"):       # 자동환전 버튼: 누르면 바로 켜짐↔꺼짐
        set_auto_fx(tg); return True
    if low in ("/vr6자동환전켜기", "vr6자동환전켜기", "/vr6자동환전끄기", "vr6자동환전끄기"):
        set_auto_fx(tg, "켜기" in low); return True
    if low in ("/vr6역환전자동전환", "vr6역환전자동전환"):    # 역자동환전 버튼: 누르면 바로 켜짐↔꺼짐
        set_auto_rfx(tg); return True
    if low in ("/vr6역환전자동켜기", "vr6역환전자동켜기", "/vr6역환전자동끄기", "vr6역환전자동끄기"):
        set_auto_rfx(tg, "켜기" in low); return True
    if low in ("/vr6역환전자동", "vr6역환전자동"):
        on, at = auto_rfx_state()
        tg.send(f"VR6 역자동환전은 지금 {'켜짐' if on else '꺼짐'}" + (f" ({html.escape(at[:16])} 부터)" if on and at else "")
                + "\n바꾸기: /vr6역환전자동켜기 · /vr6역환전자동끄기 또는 VR6 메뉴의 역자동환전 켜기 · 역자동환전 끄기 버튼"); return True
    if low in ("/vr6자동환전", "vr6자동환전"):
        on, at = auto_fx_state()
        tg.send(f"VR6 자동환전은 지금 {'켜짐' if on else '꺼짐'}" + (f" ({html.escape(at[:16])} 부터)" if on and at else "")
                + "\n바꾸기: /vr6자동환전켜기 · /vr6자동환전끄기 또는 VR6 메뉴의 자동환전 켜기 · 자동환전 끄기 버튼"); return True
    m = re.fullmatch(r"(?:/vr6환전|vr6환전)\s*([\d,.$]+)?", t, re.I)
    if m:
        amt = None
        if m.group(1):
            amt = _fx_amount(m.group(1))
            if amt is None:
                tg.send("금액을 /vr6환전 300 처럼 적어 주세요."); return True
        fx_show(tg, amount=amt)
        return True
    if low in ("/vr6진단", "vr6진단"):
        tg.send(diagnosis()); return True
    return False


def _plan_action(tg, cb, act, cycle, ver):
    with locked() as st:
        pl = st["plans"].get(cycle)
        if not pl or str(pl["ver"]) != ver:
            tg.answer(cb.get("id"), "예전 주문표 버튼이에요"); return
        msg_id = (cb.get("message") or {}).get("message_id")
        if act in ("ok", "no"):
            if pl["status"] != "pending":
                tg.answer(cb.get("id"), f"이미 처리됨: {STATUS_NAMES.get(pl['status'], pl['status'])}"); return
            pl["status"] = "approved" if act == "ok" else "cancelled"
            pl["approved_by"] = "button"
            msg = ("VR6 주문 승인 — 곧(한국시간 09:00 이후) 메리츠에 접수해요." if act == "ok"
                   else "VR6 이번 회차는 주문하지 않아요.")
        else:
            if pl["status"] != "partial":
                tg.answer(cb.get("id"), f"지금 상태: {STATUS_NAMES.get(pl['status'], pl['status'])}"); return
            pl["status"] = "retry_warn" if act == "wy" else "retry"
            msg = "실패한 줄만 다시 접수할게요." + (" (증권사 경고 확인)" if act == "wy" else "")
    tg.answer(cb.get("id"))
    tg.clear_buttons(msg_id)
    tg.send(msg)
    replay("vr6_button", "ok", act, event_type="user_event", cycle=cycle, message_id=msg_id)


def callback(tg, cb):
    data = cb.get("data", "")
    if not data.startswith("vm:"):
        return False
    parts = data.split(":")
    if parts[1] == "am" and len(parts) == 3:          # 자동주문 시간 선택 화면
        tg.answer(cb.get("id"))
        tg.clear_buttons((cb.get("message") or {}).get("message_id"))
        if parts[2] in AUTO_MODES:
            set_vr6_auto(tg, parts[2])
        else:
            tg.send("취소했어요. 자동주문은 그대로 " + ("켜짐" if _fill(load(STATE, {}))["auto_order"] else "꺼짐") + "이에요.\n"
                    + status_line(), keyboard=keyboard())
        return True
    if parts[1] in ("ok", "no", "re", "wy") and len(parts) == 4:
        _plan_action(tg, cb, parts[1], parts[2], parts[3])
        return True
    if parts[1] == "fc" and len(parts) == 4:          # 주문표의 [환전 금액 확인] → 금액 고르기 (부족액 미리 선택)
        tg.answer(cb.get("id"), "환전 금액을 골라 주세요")
        st = _fill(load(STATE, {}))
        pl = st["plans"].get(parts[2])
        fx_picker(tg, plan=pl if pl and str(pl["ver"]) == parts[3] else None)
        return True
    if parts[1] in ("pk", "cf") and len(parts) == 3:  # 금액 고르기 버튼 · [다음: 확인 화면으로 →]
        from decimal import Decimal
        ft = _ft()
        amt = ft._dec(parts[2])
        if amt is None or amt < 0:
            tg.answer(cb.get("id"), "금액이 이상해요"); return True
        amt = min(amt, Decimal(ft.FX_MAX_PICK))
        msg_id = (cb.get("message") or {}).get("message_id")
        if parts[1] == "cf":
            if amt <= 0:
                tg.answer(cb.get("id"), "금액을 먼저 골라 주세요"); return True
            tg.answer(cb.get("id"), "확인 화면을 만들게요")
            fx_show(tg, amount=amt, msg_id=msg_id)
        else:
            tg.answer(cb.get("id"))
            fx_picker(tg, amount=amt, msg_id=msg_id, fresh=False)
        return True
    if parts[1] == "fx" and len(parts) == 3:          # [환전 실행]
        fx_exec(tg, cb, parts[2])
        return True
    if parts[1] == "fn":                               # [취소]
        with locked() as st:
            st.pop("fx_pending", None)
        tg.answer(cb.get("id"), "취소했어요")
        tg.clear_buttons((cb.get("message") or {}).get("message_id"))
        tg.send("환전 취소 · 실행하지 않았어요.")
        return True
    tg.answer(cb.get("id"))
    if parts[1] in ("mt", "mc", "mx"):                 # v1.6.0 배수: 숫자 버튼(옛 mt) → 확인 화면, mc 확인, mx 취소
        tg.clear_buttons((cb.get("message") or {}).get("message_id"))
        ft = _ft()
        if parts[1] == "mx":
            ft._CFM.pop("vr6mult", None); tg.send("VR6 배수 바꾸기를 취소했어요. 그대로예요.")
        elif len(parts) > 2 and parts[2].isdigit():
            if parts[1] == "mt":
                mult_confirm(tg, int(parts[2]))
            else:
                pend = ft._CFM.pop("vr6mult", None)
                if not pend or pend[0] != int(parts[2]) or time.time() - pend[1] > ft.CONFIRM_SEC:
                    tg.send("확인 시간이 지났어요. 다시 /vr6배수 로 입력해 주세요.")
                else:
                    _set_mult(tg, int(parts[2]))
    elif parts[1] == "sh" and len(parts) > 2 and parts[2].lstrip("-").isdigit():
        _shift(tg, int(parts[2]))
    return True
