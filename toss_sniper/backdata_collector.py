# -*- coding: utf-8 -*-
"""
# NEW: backdata_collector.py (2026-12-07 · 1분봉 백데이터 수집기)

봇 프로세스 안에서 봇의 TossApiClient(같은 토큰)로 1분봉을 과거로 받아 CSV 에 쌓는다.
- 호출은 GET /api/v1/candles (adjusted=true) 하나뿐. 주문·원장·매매 상태는 건드리지 않는다.
- 기본 꺼짐. 텔레그램 /collect 로 켜고 끈다. 설정: <봇 폴더>/backdata_collector.json
- 파일: <봇 폴더의 상위>/<종목>_1m_toss.csv  (덧붙이기만 하므로 행 순서는 최신→과거 묶음. 분석 때 정렬한다)
- 다시 켜면 파일의 가장 오래된 봉 이전부터 이어받는다. 100쪽마다 저장.
- 401 이 3번 연속이면 멈추고 스스로 꺼진다.
"""
from __future__ import annotations

import asyncio
import csv
import json
import logging
import os
import re
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

logger = logging.getLogger("toss_sniper.backdata")

ET = ZoneInfo("America/New_York")
CONFIG_NAME = "backdata_collector.json"
FIELDS = ("timestamp", "openPrice", "highPrice", "lowPrice", "closePrice", "volume", "currency")
DEFAULT_SYMBOL = "TSLA"
DEFAULT_START = "2021-12-04"
PAGE_DELAY_SEC = 0.5          # 초당 2건 미만 (토스 차트 제한 20건/초, 봇 레이더와 같이 씀)
IDLE_POLL_SEC = 5.0
CHECKPOINT_PAGES = 100
MAX_401 = 3
MAX_ERRORS = 10
MAX_STALL = 3
_SYMBOL_RE = re.compile(r"[A-Z0-9.]{1,10}")


# ---------------------------------------------------------------- 설정
def config_path(base_dir: str) -> str:
    return os.path.join(base_dir, CONFIG_NAME)


def load_config(base_dir: str) -> Dict[str, Any]:
    cfg: Dict[str, Any] = {"enabled": False, "symbol": DEFAULT_SYMBOL, "start": DEFAULT_START}
    try:
        with open(config_path(base_dir), encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            cfg.update(saved)
    except (OSError, ValueError):
        pass          # 파일이 없거나 깨지면 꺼짐
    cfg["enabled"] = cfg.get("enabled") is True
    return cfg


def save_config(base_dir: str, cfg: Dict[str, Any]) -> None:
    tmp = config_path(base_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, config_path(base_dir))


def output_path(base_dir: str, cfg: Dict[str, Any]) -> str:
    out_dir = str(cfg.get("out_dir") or "") or os.path.dirname(os.path.abspath(base_dir))
    return os.path.join(out_dir, f"{cfg['symbol']}_1m_toss.csv")


def _same_job(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return all(a.get(k) == b.get(k) for k in ("symbol", "start", "out_dir"))


# ---------------------------------------------------------------- 텔레그램 명령
def handle_command(base_dir: str, text: str, progress: Optional[Dict[str, Any]] = None) -> str:
    """/collect · /collect on [종목 [시작일]] · /collect off → 답장 문구."""
    parts = str(text or "").split()[1:]
    cfg = load_config(base_dir)
    action = parts[0].lower() if parts else "status"
    usage = "사용법: <code>/collect on</code> · <code>/collect on NVDA 2023-01-01</code> · <code>/collect off</code>"

    if action == "off":
        cfg["enabled"] = False
        save_config(base_dir, cfg)
        return f"⏹ 백데이터 수집 끔 ({cfg['symbol']}). 받은 데이터는 파일에 남고, 다시 켜면 이어받습니다."

    if action == "on":
        if len(parts) >= 2:
            symbol = parts[1].upper()
            if not _SYMBOL_RE.fullmatch(symbol):
                return "종목 코드가 올바르지 않습니다.\n" + usage
            if len(parts) >= 3:
                start = parts[2]
            elif symbol == cfg["symbol"]:
                start = cfg["start"]
            elif symbol == DEFAULT_SYMBOL:
                start = DEFAULT_START
            else:
                return f"{symbol} 은 시작일도 같이 적어 주세요.\n" + usage
            try:
                start = date.fromisoformat(start).isoformat()
            except ValueError:
                return "시작일은 2023-01-01 형식입니다.\n" + usage
            cfg["symbol"], cfg["start"] = symbol, start
        cfg["enabled"] = True
        cfg.pop("last_result", None)
        save_config(base_dir, cfg)
        return (
            f"▶️ 백데이터 수집 켬: <b>{cfg['symbol']}</b> 1분봉, {cfg['start']} 까지\n"
            f"파일: <code>{output_path(base_dir, cfg)}</code>"
        )

    if action != "status":
        return usage

    lines = [
        f"📦 백데이터 수집: {'켜짐' if cfg['enabled'] else '꺼짐'} · {cfg['symbol']} · {cfg['start']} 까지",
    ]
    p = progress or {}
    if cfg["enabled"] and p.get("symbol") == cfg["symbol"]:
        lines.append(f"진행: {p.get('pages', 0)}쪽 · {p.get('rows', 0)}행 · 가장 오래된 {p.get('oldest') or '-'}")
    if cfg.get("last_result"):
        lines.append(f"마지막 결과: {cfg['last_result']}")
    lines.append(usage)
    return "\n".join(lines)


# ---------------------------------------------------------------- CSV
def _parse_ts(value: Any) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=ET)


def scan_csv(path: str) -> Tuple[int, str, str]:
    """(행 수, 가장 오래된 시각, 가장 새 시각). 중간에 끊긴 마지막 줄은 잘라낸다."""
    if not os.path.exists(path):
        return 0, "", ""
    with open(path, "rb+") as f:
        size = f.seek(0, os.SEEK_END)
        if size:
            f.seek(max(0, size - 4096))
            tail = f.read()
            if not tail.endswith(b"\n"):
                f.truncate(size - len(tail) + tail.rfind(b"\n") + 1)
    count, lo, hi = 0, None, None
    lo_s = hi_s = ""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            return 0, "", ""
        if tuple(header) != FIELDS:
            raise ValueError("기존 CSV 의 열이 달라서 덧붙이지 않습니다")
        for row in reader:
            ts = _parse_ts(row[0]) if row else None
            if ts is None:
                continue
            count += 1
            if lo is None or ts < lo:
                lo, lo_s = ts, row[0]
            if hi is None or ts > hi:
                hi, hi_s = ts, row[0]
    return count, lo_s, hi_s


def append_rows(path: str, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    new_file = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore", restval="")
        if new_file:
            w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- 수집
async def _fetch_page(api: Any, symbol: str, before: str) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    # api.get_candles 는 401 을 삼키고 adjusted 를 뺀 재시도를 하므로 _request 를 직접 쓴다.
    params: Dict[str, Any] = {"symbol": symbol, "interval": "1m", "count": 200, "adjusted": True}
    if before:
        params["before"] = before
    res = await api._request(
        method="GET",
        path="/api/v1/candles",
        params=params,
        require_account=False,
        rate_group="MARKET_DATA_CHART",
        max_retries=0,
    )
    return api._parse_candle_page_result(res)


async def collect(
    api: Any,
    symbol: str,
    start: str,
    path: str,
    keep_going: Callable[[], bool],
    progress: Dict[str, Any],
    sleep: Callable[[float], Any] = asyncio.sleep,
) -> Dict[str, Any]:
    """start(미국 동부 날짜)까지 과거로 받는다. 결과 dict 의 stop 이 멈춘 이유."""
    start_d = date.fromisoformat(start)
    rows, oldest_s, newest_s = await asyncio.to_thread(scan_csv, path)
    oldest = _parse_ts(oldest_s) if oldest_s else None
    before = oldest_s
    pending: List[Dict[str, Any]] = []
    pages = denied = errors = stall = 0
    progress.update(symbol=symbol, pages=0, rows=rows, oldest=oldest_s)
    stop = "start_reached" if oldest and oldest.astimezone(ET).date() <= start_d else ""

    try:
        while not stop:
            if not keep_going():
                stop = "turned_off"
                break
            used_token = getattr(api, "_access_token", "")
            try:
                candles, next_before = await _fetch_page(api, symbol, before)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                status = getattr(exc, "status_code", 0)
                if status == 401:
                    denied += 1
                    if denied >= MAX_401:
                        stop = "unauthorized_3_times"
                        break
                    await sleep(5.0)
                    # 매매 루프가 이미 새 토큰을 받았으면 그걸 쓰고, 그대로면 한 번 갱신한다.
                    if getattr(api, "_access_token", "") in ("", used_token):
                        try:
                            await api._ensure_access_token(force_refresh=True)
                        except Exception as token_exc:
                            logger.warning("백데이터 토큰 갱신 실패: %s", type(token_exc).__name__)
                else:
                    errors += 1
                    logger.warning("백데이터 조회 실패 %d/%d: %s %s", errors, MAX_ERRORS, type(exc).__name__, status or "")
                    if errors >= MAX_ERRORS:
                        stop = f"errors_{status or type(exc).__name__}"
                        break
                    await sleep(min(60.0, 2.0 ** errors))
                continue

            denied = errors = 0
            pages += 1
            older: List[Tuple[datetime, Dict[str, Any]]] = []
            for c in candles:
                ts = _parse_ts(c.get("timestamp"))
                if ts is not None and (oldest is None or ts < oldest):
                    older.append((ts, c))
            older.sort(key=lambda x: x[0], reverse=True)

            for ts, c in older:
                if oldest is not None and ts >= oldest:
                    continue          # 같은 쪽 안의 중복
                if ts.astimezone(ET).date() < start_d:
                    stop = "start_reached"
                    break
                pending.append(c)
                rows += 1
                oldest, oldest_s = ts, str(c["timestamp"])
                newest_s = newest_s or oldest_s

            progress.update(pages=pages, rows=rows, oldest=oldest_s)
            if pages % CHECKPOINT_PAGES == 0:
                chunk, pending = pending, []
                await asyncio.to_thread(append_rows, path, chunk)
                logger.info("📦 백데이터 %s: %d쪽 · %d행 · 가장 오래된 %s", symbol, pages, rows, oldest_s)
            if stop:
                break
            if not next_before:
                stop = "server_end"
                break
            stall = 0 if older else stall + 1
            if stall >= MAX_STALL:
                stop = "no_progress"
                break
            before = next_before
            await sleep(PAGE_DELAY_SEC)
    finally:
        # 봇 종료·재시작(취소)에도 받은 만큼은 남긴다.
        chunk, pending = pending, []
        append_rows(path, chunk)

    return {"stop": stop, "symbol": symbol, "rows": rows, "oldest": oldest_s, "newest": newest_s, "pages": pages}


async def _wait(shutdown: asyncio.Event, seconds: float) -> None:
    try:
        await asyncio.wait_for(shutdown.wait(), timeout=seconds)
    except asyncio.TimeoutError:
        pass


async def backdata_collector_loop(context: Any) -> None:
    """봇의 별도 태스크. 꺼져 있으면 설정만 보고 쉰다. 예외는 밖으로 내보내지 않는다."""
    shutdown: asyncio.Event = context.shutdown_event
    progress: Dict[str, Any] = {}
    context.backdata_progress = progress
    while not shutdown.is_set():
        try:
            base_dir = context.base_dir
            cfg = load_config(base_dir)
            if not cfg["enabled"]:
                await _wait(shutdown, IDLE_POLL_SEC)
                continue

            def keep_going(job: Dict[str, Any] = cfg) -> bool:
                now = load_config(base_dir)
                return not shutdown.is_set() and now["enabled"] and _same_job(now, job)

            path = output_path(base_dir, cfg)
            logger.info("📦 백데이터 수집 시작: %s → %s (%s 까지)", cfg["symbol"], path, cfg["start"])
            try:
                result = await collect(
                    context.api, cfg["symbol"], cfg["start"], path, keep_going, progress,
                    sleep=lambda s: _wait(shutdown, s),
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                result = {"stop": f"failed: {type(exc).__name__}: {exc}", "symbol": cfg["symbol"]}

            if result["stop"] == "turned_off":
                logger.info("📦 백데이터 수집 중지: %s", result)
                continue
            summary = (
                f"{result['symbol']} · {result['stop']} · {result.get('rows', 0)}행 · "
                f"{result.get('oldest') or '-'} ~ {result.get('newest') or '-'} · {result.get('pages', 0)}쪽"
            )
            logger.info("📦 백데이터 수집 종료: %s", summary)
            latest = load_config(base_dir)
            if _same_job(latest, cfg):
                latest["enabled"] = False
                latest["last_result"] = summary
                save_config(base_dir, latest)
            try:
                await context.send_slim_alert(title="📦 백데이터 수집 종료", body=summary)
            except Exception:
                pass
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("백데이터 루프 예외(매매와 분리): %s", exc)
            await _wait(shutdown, 60.0)
