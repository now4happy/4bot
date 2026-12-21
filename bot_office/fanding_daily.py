"""저장용 복사본에만 당일 판독·계좌 조회 결과를 붙인다."""
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def attach(data, vr6):
    now = datetime.now(KST)
    day = now.date().isoformat()
    field, account, symbol, source, stamp = (
        ("plans", "fanding.vr6", "TQQQ", "account", "at") if vr6 else
        ("sheets", "fanding.p", "SOXL", "market", "account_at"))
    rows = [r for k, r in data.get(field, {}).items()
            if str(r.get("us_date") or k).replace("-", "") == day.replace("-", "")]
    row = rows[0] if len(rows) == 1 else {}
    snap = row.get(source) or {}
    if snap.get(stamp):
        at = datetime.fromisoformat(snap[stamp])
        if at.tzinfo is None or at.astimezone(KST).date() != now.date() or at > now:
            snap = {}
    else:
        snap = {}
    approved = row.get("status") in ("approved", "submitting", "submitted", "partial")
    pos = dict(opening=None, filled_buy=None, filled_sell=None, balance=snap.get("holding"))
    report = dict(account=account, session=day, checked=now.isoformat(),
                  expires=(now + timedelta(minutes=15)).isoformat(),
                  positions={symbol: pos}, available=snap.get("usd_cash"), paused=None,
                  approval="approved" if approved else row.get("status"),
                  reads_agree=row.get("reads_agree"), decision="issue",
                  unconfirmed=len(row.get("orders") or []) or None)
    return dict(data, daily_check=report)
