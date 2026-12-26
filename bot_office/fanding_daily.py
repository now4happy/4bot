"""저장용 복사본에만 당일 판독·계좌 조회 결과를 붙인다."""
from datetime import date, datetime, time, timedelta, timezone

KST = timezone(timedelta(hours=9))
OBS_EVERY, OBS_MAX_AGE = 600, 900   # 초. 10분마다 관측하고 15분이 지난 관측은 쓰지 않는다
MARKET_OPEN, FILLS_FINAL = time(9, 30), time(16, 30)   # 미국 동부


def _new_york(now):
    from zoneinfo import ZoneInfo
    return now.astimezone(ZoneInfo("America/New_York"))


def _session_row(data, vr6, day):
    session = day.isoformat()

    def today(key, row):
        if not isinstance(row, dict):
            return False
        if vr6 and row.get("status") == "skipped" and row.get("orders") == []:
            return False
        if vr6 and not row.get("us_date") and ("order_start" in row or "end" in row):
            try:
                return date.fromisoformat(row["order_start"]) <= day <= date.fromisoformat(row["end"])
            except (KeyError, TypeError, ValueError):
                return False
        return str(row.get("us_date") or key) in (session, session.replace("-", ""))

    rows = [r for k, r in (data.get("plans" if vr6 else "sheets") or {}).items() if today(k, r)]
    return rows[0] if len(rows) == 1 else {}


def _count(value):
    """0 이상의 정수. 증권사 글자 숫자도 받고, 빈칸·음수·소수는 None."""
    try:
        number = float(str(value).replace(",", ""))
        return int(number) if number >= 0 and number.is_integer() else None
    except (TypeError, ValueError, OverflowError):
        return None


def _reservations(client, row, orders, vr6):
    """{예약번호: (누적 체결, 취소 여부)}. 같은 번호가 두 번 나오면 어느 쪽인지 몰라 뺀다."""
    start, end = (row["order_start"], row["end"]) if vr6 else (row["us_date"],) * 2
    start, end = start.replace("-", ""), end.replace("-", "")
    placed = [str(o["at"])[:10].replace("-", "") for o in orders if o.get("at")]
    found, repeated = {}, set()
    for item in client.reserved_rows(min([start] + placed), end):
        no, qty = _count(item.get("rsev_acpt_srno")), _count(item.get("acml_cntg_qty"))
        if no is None or qty is None:
            continue
        if no in found:
            repeated.add(no)
        found[no] = (qty, str(item.get("rsev_cncl_yn", "N")).upper() == "Y")
    return {no: value for no, value in found.items() if no not in repeated}


def observe(data, client, vr6, paused, now=None, auto_order=None):
    """증권사 읽기 조회로 당일 기초·체결·잔고·예수금을 관측한다. 못 읽은 값은 None.

    auto_order 는 정지와 따로 남긴다. 꺼져 있어도 사용자가 승인한 주문은 접수된다.
    기초 잔고와 예약별 누적 체결 시작값은 개장 전 관측만 인정한다. 당일 체결 = 누적 − 시작값."""
    now = now or datetime.now(KST)
    local = _new_york(now)
    session = local.date().isoformat()
    row = _session_row(data, vr6, local.date())
    orders = [o for o in row.get("orders") or [] if isinstance(o, dict)]
    before = data.get("daily_obs")
    if not isinstance(before, dict) or before.get("session") != session:
        before = {}

    def read(fn):
        try:
            return fn()
        except Exception:
            return None

    listed = read(lambda: _reservations(client, row, orders, vr6)) if orders else {}
    held = read(lambda: client.holding("TQQQ" if vr6 else "SOXL"))
    holding = _count(held[0]) if held else None

    opening, opening_at, base = (before.get(k) for k in ("opening", "opening_at", "base"))
    if local.time() < MARKET_OPEN and holding is not None and listed is not None:
        opening, opening_at = holding, now.isoformat()
        base = {str(no): qty for no, (qty, _) in listed.items()}

    fills, unconfirmed = dict(buy=0, sell=0), 0
    for order in orders:
        no = _count(order.get("no"))
        done, cancelled = (listed or {}).get(no, (None, False))
        if done is None or not (cancelled or done == order.get("qty") or local.time() >= FILLS_FINAL):
            unconfirmed += 1
        first = (base or {}).get(str(no))
        if first is None:
            try:                       # 기초 관측 뒤에 접수한 예약만 시작값 0 이 확실하다
                if datetime.fromisoformat(order["at"]) > datetime.fromisoformat(opening_at):
                    first = 0
            except (KeyError, TypeError, ValueError):
                pass
        side = order.get("side")
        if None in (done, first) or done < first or side not in fills:
            fills = {}                 # 하나라도 모르면 합계도 모른다
        elif fills:
            fills[side] += done - first
    if not orders:                     # 예약이 없으면 체결 조회 증빙도 없다
        fills, unconfirmed = {}, None
    return dict(session=session, at=now.isoformat(), opening=opening, opening_at=opening_at, base=base,
                filled_buy=fills.get("buy"), filled_sell=fills.get("sell"), holding=holding,
                usd_cash=read(client.usd_cash), unconfirmed=unconfirmed,
                paused=paused if type(paused) is bool else None,
                auto_order=auto_order if type(auto_order) is bool else None)


def due(data, now):
    """마지막 관측이 OBS_EVERY 초를 넘었거나 미국 날짜가 바뀌었으면 True."""
    try:
        at = datetime.fromisoformat(data["daily_obs"]["at"])
        return (not 0 <= (now - at).total_seconds() < OBS_EVERY
                or _new_york(at).date() != _new_york(now).date())
    except (KeyError, TypeError, ValueError):
        return True


def _keep(kept, account, now):
    """오늘이 휴장일·주말이고 kept 가 직전 거래일 정규장 마감(16:00) 뒤의 보고이면 True."""
    try:
        if kept["account"] != account or kept.get("copied_check") or kept.get("ok") is False:
            return False
        at = datetime.fromisoformat(kept["checked"])
        if at.tzinfo is None or at > now:
            return False
        day, closed = _new_york(now).date(), date.fromisoformat(kept["session"])
        if closed >= day or _new_york(at).replace(tzinfo=None) < datetime.combine(closed, time(16)):
            return False
        if __package__:                    # 휴장일 표는 봇과 같은 것을 쓴다
            from .fanding_trade import is_trading_day
        else:
            from fanding_trade import is_trading_day
        if is_trading_day(day):
            return False
        while not is_trading_day(day):
            day -= timedelta(days=1)
        return day == closed
    except Exception:                      # 확인하지 못하면 예전처럼 새 보고를 쓴다
        return False


def attach(data, vr6, now=None, kept=None):
    """kept: 저장 전 파일에 있던 보고. 휴장일에는 빈 보고로 덮지 않고 그대로 남긴다."""
    now = now or datetime.now(KST)
    day = _new_york(now).date()
    account, symbol, source, stamp = (
        ("fanding.vr6", "TQQQ", "account", "at") if vr6 else
        ("fanding.p", "SOXL", "market", "account_at"))
    session = day.isoformat()
    row = _session_row(data, vr6, day)

    def current(snap, field, limit=None):
        try:
            at = datetime.fromisoformat(snap[field])
            age = (now - at).total_seconds()
            return _new_york(at).date() == day and age >= 0 and (limit is None or age <= limit)
        except (KeyError, TypeError, ValueError, OverflowError):
            return False

    obs = data.get("daily_obs")
    observed = current(obs, "at", OBS_MAX_AGE)
    snap = obs if observed else row.get(source)
    if not observed:
        try:
            if datetime.fromisoformat(snap[stamp]).tzinfo is None or not current(snap, stamp):
                snap = {}
        except (KeyError, TypeError, ValueError):
            snap = {}

    # Only explicit account observations count. Orders may be unfilled or span sessions.
    def quantity(name):
        value = snap.get(name)
        return value if type(value) is int and value >= 0 else None

    paused = snap.get("paused") if type(snap.get("paused")) is bool else None
    approved = row.get("status") in ("approved", "submitting", "submitted", "partial")
    pos = dict(opening=quantity("opening"), filled_buy=quantity("filled_buy"),
               filled_sell=quantity("filled_sell"), balance=quantity("holding"))
    available = snap.get("usd_cash")
    unconfirmed = len(row.get("orders") or []) or None
    if observed and unconfirmed:
        unconfirmed = quantity("unconfirmed")
    decision = ("disagree" if row.get("reads_agree") is False else
                "pending" if row.get("status") == "pending" else
                "agree" if row.get("reads_agree") is True else None)
    if decision == "agree" and approved and unconfirmed == 0 and None not in pos.values():
        if pos["opening"] + pos["filled_buy"] - pos["filled_sell"] != pos["balance"]:
            decision = "issue"
        elif paused is False and available is not None:
            decision = "pass"
    report = dict(account=account, session=session, checked=now.isoformat(),
                  expires=(now + timedelta(days=1)).isoformat(),
                  positions={symbol: pos}, available=available, paused=paused,
                  approval="approved" if approved else row.get("status"),
                  reads_agree=row.get("reads_agree"), decision=decision, unconfirmed=unconfirmed)
    if type(snap.get("auto_order")) is bool:
        report["auto_order"] = snap["auto_order"]
    if _keep(kept, account, now):
        switch = {k: report[k] for k in ("auto_order",) if k in report}      # 스위치만 지금 값
        report = dict({k: v for k, v in kept.items() if k != "auto_order"}, kept_at=now.isoformat(), **switch)
    return dict(data, daily_check=report)
