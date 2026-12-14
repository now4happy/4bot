#!/usr/bin/env python3
# ==========================================================
# FILE: /opt/bot-office/office_secretary.py   (OFFICE_SECRETARY_V3)
# 사무실 v2.2.9 (2026-12-14): 현금 알람 하루 5번 중 08:43·20:00 점검을 비서 루프에서 실행 + 알람 [🔕 끄기]/[🔔 다시 켜기] 버튼 콜백
# 사무실 v2.2.5 (2026-12-13, A1 SGOV 휴일 메시지): 매일 09:00 KST 상황판 자동 발송(maybe_daily_chart)만 휴일에 쉼.
#   쉬는 날: 한국 날짜가 토·일 / 한국 날짜가 미국 휴장일(그날 밤 미국장 없음) / 보내는 시점의 미국 동부 날짜(전날 저녁)가 평일 휴장일.
#   휴장일 표·거래일 판정은 office_briefing.US_CLOSED·is_trading_day 를 그대로 씀 (표 복제 없음, 조기 마감일은 장 열린 날).
#   표에 없는 연도는 기존 관례대로 주말만 거름 (로그에 한 줄). 수동 상황판 버튼·SGOV 알림(체결·실패·만료 요약)은 휴일에도 그대로.
# 사무실 v1.9.7 (2026-11-26, 판49 처음 화면 고침): 예전 키보드의 이모티콘 없는 "처음 화면"도 처음 화면으로 받음.
# 사무실 v1.9.6 (2026-11-26, 판48 최소 UI): SGOV 메뉴 전부 제거 — 상황판 + [자동환전 실행]·[새로고침]만 남김.
#   설정(시드·건너뜀·분배금·게이트·SGOV 켜기/끄기)은 텔레그램 버튼이 아니라 뮤즈랑 대화로 바꿈.
#   매일 09:00 KST 상황판 자동 발송 (09:00~09:30 안에 1번, maybe_daily_chart).
# 사무실 v1.9.5 (2026-11-20, audit-fix-v2 8-5): 업데이트 처리 중 오류가 나면 offset 유지(같은 입력 최대 3번 다시 처리 뒤 건너뜀, process_updates)
# 사무실 v1.8.8 (2026-11-19): 8번 비서 도움말·"모르는 명령" 안내 글자를 새 메뉴 구조(자금 · 환율 규칙 · SGOV 현황 · 도움말)에 맞춤 — 글자만 변경, 버튼 글자·구조·매매 로직 그대로
# 사무실 v1.8.7 (2026-11-14): 웹 사무실 완전 제거에 맞춰 8번 비서를 SGOV 메뉴 전용으로 정리 — 🏢 사무실·/주소·🖥 PC 상태·💰 잔액·Update 안내 삭제
#                         (남김: SGOV 메뉴 office_sgov.py · 허브 신호 · 전략·종목·금액·enabled 변경 없음)
# 사무실 v1.8.6 (2026-11-14): 봇 이름·번호 새 1~9번 목록으로 표시 문자열만 정리 (전략·종목·금액·enabled 그대로)
# 사무실 v1.8.3 (2026-11-14): SGOV 메뉴 추가 — 하단 [📈 상황판 | ☰ 메뉴](SGOV) + [🏢 사무실 메뉴](예전 ☰ 메뉴 그대로). 화면·요청은 office_sgov.py
# 사무실 v1.5.0 (2026-11-09): 브리핑 버튼·명령 제거, 잔액·메뉴 유지
# 사무실 v1.4.4 (2026-11-07): 하단 메뉴 2개 [🗞 브리핑 | ☰ 메뉴] — 나머지는 ☰ 메뉴 안 · 📊 조회 글자도 메뉴를 보여 줌 (버튼 글자·명령 그대로)
# 사무실 v1.4.5 (2026-11-07): ① 🗞 브리핑 = 수동 브리핑(--manual, 주말에도 전송) ② ☰ 메뉴에서 🔗 사무실 주소 버튼 삭제 (🏢 사무실만 · /주소 글자 명령 그대로)
# 사무실 v1.0.57 (2026-10-28): ① 🏢 사무실 버튼 (지금 사무실 주소를 바로 여는 버튼) ② ✍️ 수정 요청·결재(옛 결재함)·📋 현황 기능 삭제
#                         ③ 📊 조회 → 💰 잔액 하나로 모으고 다음 단계에서 회사 선택 (한국투자·토스·메리츠·빗썸·전체)
# 사무실 v1.0.48 (2026-10-28): ① 🖥 PC 상태 메뉴·PC 끊김/매직스플릿 알림 복구 (10/27 '메리츠 잔액 표시' 업로드 때 지워졌던 것)
#                         ② 🔗 사무실 주소(/주소 · /주소변경) — 임시 터널 주소가 바뀌면 자동 알림 + 한국 PC 변경 한 줄 (office_url.py)
# V4 (2026-10-26): 비서봇에서 팬딩 모듈 import 및 팬딩 콜백 제거. 팬딩은 전용 봇에서만 처리.
# V3 (2026-10-26): 하단 메인 메뉴·하위 메뉴 정리
# 텔레그램 "사무실 비서" 대화 담당 (항상 실행: bot-office-secretary.service)
#  - 하단 메뉴: [📈 상황판] = SGOV 상황판 (office_sgov.py) 뿐
#  안전: 등록된 대표님 채팅방(chat_id)에서 온 것만 처리.
# ==========================================================
import html, json, os, re, sys, tempfile, time, urllib.parse, urllib.request, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

R = Path(os.environ.get("OFFICE_ROOT", "/"))
TELEGRAM_CFG = R / "etc/bot-office/telegram.json"
STATE = R / "var/lib/bot-office/secretary.json"
CASH_ALARM_CFG = R / "etc/bot-office/cash_alarm.json"   # 현금 알람 켜기/끄기 (office_briefing 이 읽음)
CASH_ALARM_STATE = R / "var/lib/bot-office/cash_alarm_state.json"   # 현금 알람 보류/알림 상태 (office_briefing 과 공유)
TELEGRAM_API = os.environ.get("OFFICE_TELEGRAM_API", "https://api.telegram.org")
SYSTEMCTL = os.environ.get("OFFICE_SYSTEMCTL", "systemctl")
KST, EST = ZoneInfo("Asia/Seoul"), ZoneInfo("America/New_York")

HELP = ("<b>8번 비서 사용법</b> (SGOV 상황판)\n"
        "· <b>상황판</b> 버튼 : SGOV 상황판 (보유·진행률·다음 회차)\n"
        "· 상황판 안 <b>자동환전 실행</b> : 환전할 금액 확인 뒤 실행\n"
        "· 상황판 안 <b>새로고침</b> : 지금 상태 다시 확인\n"
        "· 설정(시드·건너뜀·분배금·SGOV 켜기/끄기)은 뮤즈랑 대화로 바꿔 주세요.")


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_like(p, data, mode=0o600):
    """원래 파일의 소유자를 그대로 유지하며 원자적으로 저장 (웹 서버가 계속 읽고 쓸 수 있게)"""
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = p.stat(); uid, gid = st.st_uid, st.st_gid
    except FileNotFoundError:
        st = p.parent.stat(); uid, gid = st.st_uid, st.st_gid
    fd, tmp = tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush(); os.fsync(f.fileno())
        try:
            os.chown(tmp, uid, gid)
        except PermissionError:
            pass
        os.chmod(tmp, mode)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class TG:
    def __init__(self):
        cfg = load(TELEGRAM_CFG, {})
        self.token, self.chat = cfg.get("token"), str(cfg.get("chat_id", ""))

    def call(self, method, payload, timeout=15):
        req = urllib.request.Request(f"{TELEGRAM_API}/bot{self.token}/{method}", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def send(self, text, rows=None, reply_to=None, keyboard=None):
        p = {"chat_id": self.chat, "text": text[:3900], "parse_mode": "HTML", "disable_web_page_preview": True}
        if rows:
            p["reply_markup"] = {"inline_keyboard": rows}
        elif keyboard:   # 채팅창 아래에 계속 떠 있는 버튼
            p["reply_markup"] = {"keyboard": keyboard, "resize_keyboard": True, "is_persistent": True}
        if reply_to:
            p["reply_to_message_id"] = reply_to
        try:
            return self.call("sendMessage", p).get("result", {})
        except Exception as e:
            print("send 실패:", e, flush=True); return {}

    def buttons(self, msg_id, rows):
        try:
            self.call("editMessageReplyMarkup", {"chat_id": self.chat, "message_id": msg_id,
                                                 "reply_markup": {"inline_keyboard": rows or []}})
        except Exception as e:
            print("버튼 변경 실패:", e, flush=True)

    def answer(self, cb_id, text=""):
        try:
            self.call("answerCallbackQuery", {"callback_query_id": cb_id, "text": text[:180]})
        except Exception:
            pass

    def document(self, name, data, caption=""):
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in (("chat_id", self.chat), ("caption", caption[:900])):
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\n'
                     f'Content-Type: text/plain; charset=utf-8\r\n\r\n'.encode() + data + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(f"{TELEGRAM_API}/bot{self.token}/sendDocument", data=b"".join(parts), method="POST",
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            urllib.request.urlopen(req, timeout=30).read()
        except Exception as e:
            print("파일 전송 실패:", e, flush=True)


# ---------------------------------------------------------- 버튼 메뉴 (/start 로 하단 버튼이 뜬다)
# 버튼은 기존 글자 명령과 똑같이 처리된다. 글자를 꼭 입력해야 하는 기능(수정 내용·상품명·금액)은
# 버튼을 누르면 "다음 메시지로 보내 주세요" 안내가 뜨고, 그 다음 메시지를 알맞은 명령으로 처리한다(10분 안 · 취소는 아래 다른 버튼).
HOME = "🏠 메인 메뉴"   # 예전 하단 버튼이 남아 있을 때도 처음 화면으로
# v1.9.6 (판48): 처음 화면은 SGOV 진입 버튼 1개뿐 [📈 상황판] (office_sgov.py 가 받아서 SGOV 상황판으로)
SGOV_CHART = "📈 상황판"
SGOV_HOME = "🏠 처음 화면"
MAIN_LABELS = [[SGOV_CHART]]
MENU_KB = [[{"text": t} for t in row] for row in MAIN_LABELS]
CANCEL_ROWS = [[{"text": "✖ 취소", "callback_data": "mn:x"}]]
OFFICE_LABELS = {HOME, "❓ 도움말"}   # office_sgov.handle 에 넘기는 '비서봇 버튼 글자' (숫자 입력 대기 해제용)
try:
    import office_sgov   # v1.8.3: SGOV 메뉴 (없으면 예전 메뉴만 동작)
except Exception as _e:
    office_sgov = None
    print("SGOV 메뉴 불러오기 실패:", type(_e).__name__, flush=True)
try:
    import office_briefing as _uscal   # v2.2.5: 미국 휴장일 표(US_CLOSED)·거래일 판정(is_trading_day·calendar_known) 재사용
except Exception as _e:
    _uscal = None                       # 못 불러오면 주말만 거름 (평일 정기 상황판은 그대로 보냄)
    print("미국 휴장일 표 불러오기 실패:", type(_e).__name__, flush=True)


# ---------------------------------------------------------- 메인 루프
def handle_message(tg, st, msg):
    text = (msg.get("text") or "").strip()
    if not text:
        return
    raw = text
    if office_sgov and office_sgov.handle(tg, st, raw, OFFICE_LABELS):   # SGOV 상황판·자동환전 글자 (📈 상황판 포함)
        return
    if raw in (HOME, SGOV_HOME, "처음 화면", "메인 메뉴"):   # 판49: 예전 키보드의 이모티콘 없는 "처음 화면"도 처음 화면으로
        tg.send("🏠 <b>처음 화면</b> · 아래 버튼을 눌러 주세요", keyboard=MENU_KB); return
    low = text.lower()
    if low in ("/start", "/help", "도움말", "help", "?") or raw == "❓ 도움말":
        tg.send(HELP, keyboard=MENU_KB); return
    tg.send("모르는 명령이에요. 아래 상황판 버튼으로 써 주세요. (설정은 뮤즈랑 대화로 바꿔요.)", keyboard=MENU_KB)


CASH_OFF_ROWS = [[{"text": "🔕 현금 알람 끄기", "callback_data": "cash:off"}]]
CASH_ON_ROWS = [[{"text": "🔔 다시 켜기", "callback_data": "cash:on"}]]


def set_cash_alarm_enabled(enabled, cfg_path=None, state_path=None):
    """현금 알람 설정 파일의 enabled 만 바꾸고 나머지 키는 유지 → 성공 여부.
    끌 때는 보류(pending) 발송도 취소한다 (04:00 점검 뒤 10:00 발송 전에 꺼도 안 나가게)."""
    cfg_path = cfg_path or CASH_ALARM_CFG
    cfg = load(cfg_path, {})
    if not isinstance(cfg, dict):
        cfg = {}
    cfg["enabled"] = bool(enabled)
    try:
        save_like(cfg_path, cfg)
    except Exception as e:
        print("현금 알람 설정 저장 실패:", type(e).__name__, flush=True)
        return False
    if not enabled:
        try:
            state_path = state_path or CASH_ALARM_STATE
            state = load(state_path, {})
            if isinstance(state, dict) and state.get("pending"):
                state["pending"] = False
                save_like(state_path, state)
        except Exception as e:
            print("현금 알람 보류 취소 실패:", type(e).__name__, flush=True)
    return True


def handle_callback(tg, st, cb):
    data, cb_id = cb.get("data", ""), cb.get("id")
    msg_id = (cb.get("message") or {}).get("message_id")
    if data in ("cash:off", "cash:on"):   # 현금 알람 끄기/켜기 (허용 채팅 확인은 process_updates 가 함)
        enabled = data == "cash:on"
        if not set_cash_alarm_enabled(enabled):
            tg.answer(cb_id, "설정 저장에 실패했어요"); return
        tg.answer(cb_id, "현금 알람을 켰어요" if enabled else "현금 알람을 껐어요")
        tg.buttons(msg_id, [])   # 누른 버튼 지움
        if enabled:
            tg.send("🔔 현금 알람을 다시 켰어. 다음 점검부터 기준 이하이면 알려줄게.", rows=CASH_OFF_ROWS)
        else:
            tg.send("🔕 현금 알람을 껐어. 다시 켜고 싶으면 아래 버튼을 눌러줘.", rows=CASH_ON_ROWS)
        return
    if data == "mn:x":
        st.pop("await", None); tg.answer(cb_id, "취소했어요"); tg.buttons(msg_id, []); return
    if data.startswith(("mq:", "rb:", "ch:", "rq:", "cx:", "ap:", "apy:", "keep:", "rj:", "df:")):   # 삭제한 수정 요청·결재 버튼 (예전 메시지)
        tg.answer(cb_id, "수정 요청·결재 기능은 없어졌어요"); tg.buttons(msg_id, []); return
    tg.answer(cb_id, "없어진 버튼이에요"); tg.buttons(msg_id, [])   # v1.8.7: 예전 메시지의 삭제된 버튼(옛 잔액 회사 선택 등) — 버튼만 지움


MAX_UPDATE_TRIES = 3     # 제안값(근거 없음): 같은 입력이 계속 오류를 내도 이 횟수까지만 다시 처리하고 건너뜀 (영원히 막히지 않게)
_FAILS = {}


def process_updates(tg, st, updates, offset, fails):
    """audit-fix 8-5: 업데이트를 순서대로 처리 → (새 offset, 다시 처리할 게 있는지). 처리 중 오류가 나면 그 입력의 offset 을 올리지 않고
    이번 묶음을 멈춤 (버튼 입력이 말없이 사라지지 않음). 같은 입력이 MAX_UPDATE_TRIES 번 오류면 건너뛰고 계속"""
    for upd in updates:
        uid = upd["update_id"]
        try:
            if "message" in upd:
                m = upd["message"]
                if str((m.get("chat") or {}).get("id")) == tg.chat:
                    handle_message(tg, st, m)
            elif "callback_query" in upd:
                cb = upd["callback_query"]
                if str(((cb.get("message") or {}).get("chat") or {}).get("id")) == tg.chat:
                    handle_callback(tg, st, cb)
        except Exception as e:
            n = fails.get(uid, 0) + 1
            fails[uid] = n
            print(f"처리 오류({n}/{MAX_UPDATE_TRIES}):", type(e).__name__, e, flush=True)
            if n < MAX_UPDATE_TRIES:
                return offset, True
            print("같은 입력이 계속 오류라 건너뜁니다:", uid, flush=True)
        fails.pop(uid, None)
        offset = uid + 1
    return offset, False


# 판48: 매일 09:00 KST 상황판 자동 발송 (09:00~09:30 안에 1번). 루프가 5~30초마다 돌므로 09:00 직후에 나감.
DAILY_CHART_HOUR, DAILY_CHART_MIN = 9, 0
DAILY_CHART_WINDOW_MIN = 30


def daily_chart_day_off(now_kst):
    """v2.2.5: 정기 상황판(09:00 KST)을 쉬는 날인가 → (쉼 여부, 이유). 수동 상황판·알림에는 쓰지 않음.
    09:00 KST 는 미국 동부 전날 저녁(19~20시)이라 두 날짜를 봄:
      · 한국 날짜 D 가 토·일 → 쉼 (사람 기준 주말)
      · D 가 미국 휴장일 → 쉼 (그날 밤 미국장 없음)
      · 지금 미국 동부 날짜(D-1)가 평일 휴장일 → 쉼 (지난밤 미국장 없음). 미국 주말(일요일 저녁)은 여기서 안 막음 → 월요일 아침은 보냄"""
    d_kr = now_kst.astimezone(KST).date()
    d_us = now_kst.astimezone(EST).date()
    if d_kr.weekday() >= 5:
        return True, "주말"
    if _uscal is None:
        return False, ""
    if not _uscal.is_trading_day(d_kr):
        return True, "미국 휴장일 (오늘 밤 미국장 없음)"
    if d_us.weekday() < 5 and not _uscal.is_trading_day(d_us):
        return True, "미국 휴장일 다음 아침 (지난밤 미국장 없음)"
    return False, ""


def maybe_daily_chart(tg, st, now_kst=None):
    """09:00~09:30 KST 안에 오늘 아직 안 보냈으면 상황판 1번 보냄. → 보냈으면 True
    v2.2.5: 휴일(daily_chart_day_off)에는 보내지 않음 (chart_sent_date 는 안 바꿈, 하루 한 번 로그만)"""
    if not office_sgov:
        return False
    now_kst = now_kst or datetime.now(KST)
    today = now_kst.strftime("%Y-%m-%d")
    if st.get("chart_sent_date") == today:
        return False
    start = now_kst.replace(hour=DAILY_CHART_HOUR, minute=DAILY_CHART_MIN, second=0, microsecond=0)
    end = start + timedelta(minutes=DAILY_CHART_WINDOW_MIN)
    if not (start <= now_kst < end):
        return False
    off, why = daily_chart_day_off(now_kst)
    if off:
        if st.get("chart_skip_date") != today:
            st["chart_skip_date"] = today
            print("일일 상황판 쉼:", today, why, flush=True)
        return False
    if _uscal is not None and not _uscal.calendar_known(now_kst.date()):
        print("미국 휴장일 표에 올해가 없어 주말만 거르고 보냄 — 휴장일 표 갱신 필요:", today, flush=True)
    try:
        office_sgov.show_chart(tg, st)
    except Exception as e:
        print("일일 상황판 발송 오류:", type(e).__name__, flush=True)
        return False
    st["chart_sent_date"] = today
    try:
        save_like(STATE, st)   # 바로 저장 (다음 루프에서 중복 발송 방지)
    except Exception as e:
        print("일일 상황판 상태 저장 오류:", type(e).__name__, flush=True)
    return True



# 현금 알람: 평일 04:00 KST 한 번 점검해 기준 이하이면 보류로 저장하고,
# 같은 날 오전 10:00 KST에 부족한 경우에만 알람을 보낸다. 전부 비서 루프가 맡는다.
# 전용 타이머 유닛은 업데이터가 설치하지 않아 수동 설치가 필요하므로, 항상 도는 비서 루프에 얹는다.
# 비서가 꺼져 있으면 그날 점검/발송은 빠진다.
CASH_ALARM_JOBS = ((4, 0, "check"), (10, 0, "send"))   # (시, 분, 종류)
CASH_ALARM_WINDOW_MIN = 30


def maybe_cash_alarm(st, now_kst=None, check_fn=None):
    """점검(04:00)/발송(10:00) 시각 창(30분) 안에 오늘 그 일을 아직 안 했으면 1회 실행
    → 실행한 시각 문자열 또는 None. 실행 전에 완료로 표시해 루프가 반복 실행하지 않게 한다.
    check_fn 을 주면 check_fn(now_kst, kind) 로 부른다 (시험용)."""
    now_kst = now_kst or datetime.now(KST)
    if now_kst.weekday() >= 5:
        return None
    today = now_kst.strftime("%Y-%m-%d")
    done = st.get("cash_extra_done")
    if not isinstance(done, dict) or done.get("date") != today:
        done = {"date": today, "times": []}
        st["cash_extra_done"] = done
    for hour, minute, kind in CASH_ALARM_JOBS:
        label = "%02d:%02d" % (hour, minute)
        if label in done["times"]:
            continue
        start = now_kst.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if not (start <= now_kst < start + timedelta(minutes=CASH_ALARM_WINDOW_MIN)):
            continue
        done["times"].append(label)
        try:
            save_like(STATE, st)
        except Exception as e:
            print("현금 알람 상태 저장 오류:", type(e).__name__, flush=True)
        try:
            if check_fn is not None:
                result = check_fn(now_kst, kind)
            elif _uscal is not None and kind == "check":
                result = _uscal.cash_alarm_check(now_kst)
            elif _uscal is not None:
                result = _uscal.cash_alarm_send_pending(now_kst)
            else:
                result = "unavailable"
            print("현금 알람", "점검" if kind == "check" else "발송", label,
                  "결과:", result, flush=True)
        except Exception as e:
            print("현금 알람 오류:", type(e).__name__, flush=True)
        return label
    return None

def main():
    tg = TG()
    if not tg.token or not tg.chat:
        print("사무실 비서 텔레그램 설정 없음 (/etc/bot-office/telegram.json)", flush=True)
        time.sleep(300); return
    st = load(STATE, {})
    offset = st.get("offset")
    print("사무실 비서 대화 담당 시작", flush=True)
    while True:
        _hub_beat('8번 비서')
        waiting = 0
        try:
            waiting = office_sgov.tick(tg, st) if office_sgov else 0   # v1.8.3: SGOV 요청 결과 확인 (meritz_dca_bot 이 쓴 결과 파일 읽기만)
        except Exception as e:
            print("SGOV 결과 확인 오류:", type(e).__name__, flush=True)
        try:
            maybe_daily_chart(tg, st)   # 판48: 매일 09:00 KST 상황판 자동 발송
        except Exception as e:
            print("일일 상황판 확인 오류:", type(e).__name__, flush=True)
        try:
            maybe_cash_alarm(st)   # 현금 알람 평일 04:00 점검·10:00 발송
        except Exception as e:
            print("현금 알람 점검 확인 오류:", type(e).__name__, flush=True)
        try:
            q = {"timeout": 5 if waiting else 30, "allowed_updates": json.dumps(["message", "callback_query"])}
            if offset:
                q["offset"] = offset
            url = f"{TELEGRAM_API}/bot{tg.token}/getUpdates?" + urllib.parse.urlencode(q)
            with urllib.request.urlopen(url, timeout=40) as r:
                res = json.load(r)
            offset, retry = process_updates(tg, st, res.get("result", []), offset, _FAILS)
            if retry:
                time.sleep(2)     # audit-fix 8-5: 처리 오류 → offset 유지, 같은 입력을 다음 확인 때 다시 처리 (바로 되풀이하지 않게 잠깐 쉼)
            st.pop("pending", None)   # 옛 수정 요청 대기 기록 정리
            st["offset"] = offset
            save_like(STATE, st)
        except Exception as e:
            print("텔레그램 연결 오류:", type(e).__name__, e, flush=True)
            time.sleep(5)
        if os.environ.get("OFFICE_SECRETARY_ONCE"):
            return


if __name__ == "__main__":
    main()
