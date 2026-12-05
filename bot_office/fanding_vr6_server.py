#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""팬딩 VR6 서버 직접 수집기 — fanding_vr6_server.py  (VERSION v1.1.0)

하는 일 (이것만 한다)
  서버(GCP)가 fanding.kr VR6 시리즈(https://fanding.kr/@laofus/series/2393/)에서 최신 글을 찾아,
  글 끝까지 스크롤해 표 후보 이미지(최대 20장)를 내려받고 해시가 안정됐는지 재확인한 뒤
  fanding_direct_upload 와 같은 검사·형식으로 서버 INBOX(/var/lib/bot-office/fanding/inbox)에 바로 넣는다.
  (HTTP /api/fanding/upload 를 쓰지 않음: {name}.json + {name}.img + 끝에 {stamp}.vr6done)
  그 뒤의 판독(Gemini→DeepSeek)·날짜/검산 점검·vr6.json·자동주문·텔레그램 버튼은
  기존 fanding_vr6.py / fanding_trade.py 가 그대로 한다. 이 모듈은 그 코드를 부르지도 바꾸지도 않는다.

VR6 기준 정보 (참고)
  종목 TQQQ · 메리츠 2번 계좌 · 홀수 주차 · 시리즈 https://fanding.kr/@laofus/series/2393/
  타이머 시작 09:00 KST · 계획표 이미지는 당일 아침 마지막 이미지로 교체될 수 있으므로
  글 끝까지 스크롤해 이미지 바이트·해시 안정성을 재확인한 뒤 .vr6done 을 남긴다.

쓰는 기존 함수 (읽기만)
  fanding_trade.cfg()          설정 읽기 (upload_token 등)
  fanding_trade.now_kst(), HOME, INBOX
  fanding_vr6.status_reply()   진행일(due)·last_post_id 읽기 전용 조회
  fanding_direct_upload.upload() 토큰·크기·헤더 검사 후 INBOX 에 .json/.img/.vr6done 원자 저장

명령
  run            타이머/수동 실행: vr6-status 확인 후 진행일이면 새 글 수집 (vr6_stop_at 까지 retry_min 간격)
  send           진행일·마지막 글 번호와 상관없이 최신 글을 지금 바로 INBOX 에 넣음
  test           시험 조회: 새 글·이미지를 찾는지 확인 + test_vr6 저장 (INBOX·상태 변경 없음)
  check          서버 VR6 진행 상태(due, next_due, last_post_id)만 조회해 출력 (접속·INBOX 기록 없음)
  login          한 번만: 아이디·비밀번호를 SSH 창에서 직접 입력 (화면에 안 보임, 공유 프로필에 저장)
  login-cookies  로그인 대안: 쿠키 JSON 파일을 공유 프로필에 넣고 파일은 지움
  status         로컬 수집 상태 파일 출력

비밀 규칙: 토큰·비밀번호를 코드·로그·상태 파일에 적지 않는다. 토큰은 fanding.json 에서 읽기만 한다.
"""

VERSION = "v1.1.0"

import argparse
import contextlib
try:
    import fcntl
except ImportError:  # Windows 로컬 시험 전용 (리눅스 서버에서는 항상 fcntl 사용)
    fcntl = None
import getpass
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import uuid
from datetime import date
from pathlib import Path

import fanding_direct_upload as fdu
import fanding_trade as ft

DEFAULTS = {
    "vr6_series_url": "https://fanding.kr/@laofus/series/2393/",
    "vr6_post_url": "https://fanding.kr/@laofus/post/226323/",
    "vr6_stop_at": "23:00",
    "retry_min": 5,
    "nav_timeout_s": 45,
    "image_limit": 20,
    "min_image_width": 300,
    "min_image_height": 300,
    "recheck_wait_s": 60,         # 이미지 수집 후 마지막 이미지 교체 여부 재확인 대기(초)
    "recheck_max_rounds": 3,      # 해시가 계속 바뀌면 최대 이 횟수만큼 재확인 후 미안정 시 다음 주기로 미룸
    "login_url": "https://fanding.kr/login",
    "post_regex": r"^https?://(?:www\.)?fanding\.kr/(?:[a-z]{2}/)?@laofus/(?:post|posts|p|feed|community/post|series/\d+)/(\d+)",
}

STATE_F = ft.HOME / "vr6_fetch_state.json"
PROFILE = ft.HOME / "server_fetch_profile"          # P 수집기와 공유하는 서버 전용 브라우저 프로필
LOCK_F = ft.HOME / ".vr6_fetch.lock"
PROFILE_LOCK_F = ft.HOME / ".server_fetch_profile.lock"
TEST_DIR = ft.HOME / "test_vr6"
DEBUG_DIR = ft.HOME / "vr6_fetch_debug"

BROWSER_ARGS = [  # 1GB 서버용: 가볍게
    "--disable-dev-shm-usage", "--disable-gpu", "--disable-extensions", "--mute-audio",
    "--no-first-run", "--renderer-process-limit=1", "--js-flags=--max-old-space-size=192",
]

FAIL_TEXT = {
    "logged_out": "팬딩 로그인이 풀렸어요. 서버에서 fanding_vr6_server.py login (또는 login-cookies)을 다시 해 주세요",
    "no_series": "글에서 시리즈 링크를 못 찾았어요. 설정에 vr6_series_url 을 넣어 주세요",
    "no_posts": "시리즈의 글 목록을 못 찾았어요",
    "no_new_post": "새 VR6 글이 아직 없어요 (마지막 처리한 글과 같음)",
    "no_image": "최신 글에서 표 이미지를 못 찾았어요",
    "images_unstable": "VR6 글 이미지가 교체 중이어서 다음 확인 때 다시 확인합니다",
}


class FetchError(Exception):
    pass


def log(*a):
    print(ft.now_kst().strftime("%m-%d %H:%M:%S"), *a, flush=True)


def vcfg():
    base = ft.cfg()
    sf = base.get("server_fetch") or {}
    vf = base.get("vr6_fetch") or {}
    c = dict(DEFAULTS)
    for k in ("nav_timeout_s", "login_url"):
        if k in base and base[k] is not None:
            c[k] = base[k]
        if k in sf and sf[k] is not None:
            c[k] = sf[k]
    for k in ("vr6_series_url", "vr6_post_url", "vr6_stop_at", "retry_min", "recheck_wait_s", "recheck_max_rounds"):
        if k in base and base[k] is not None:
            c[k] = base[k]
    c.update(vf)
    return c


# ── 상태 파일 (토큰·비밀번호 없음) ──
def load_state():
    try:
        return json.loads(STATE_F.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as e:
        log(f"VR6 상태 파일 읽기 실패, 빈 상태로 시작: {e}")
        return {}


def save_state(st):
    ft.HOME.mkdir(parents=True, exist_ok=True)
    tmp = STATE_F.with_name(STATE_F.name + ".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, STATE_F)


# ── 이미지 검사: fanding_direct_upload 와 같은 조건 ──
def image_ok(data):
    if not 1000 < len(data) <= 8_000_000:
        return "bad_size"
    if not (data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG" or data[:4] == b"RIFF"):
        return "not_image"
    return ""


def _img_ext(data):
    if data[:4] == b"\x89PNG":
        return ".png"
    if data[:4] == b"RIFF":
        return ".webp"
    return ".jpg"


def post_id(url):
    m = re.search(r"/(?:post|posts|p)/(\d+)", url or "") or re.search(r"/series/\d+/(\d+)", url or "")
    return int(m.group(1)) if m else 0


# ── INBOX 직접 상태 조회 · 기록 (HTTP /api/fanding/upload 미사용) ──
def get_vr6_status(ping=False):
    """fanding_vr6 상태 파일을 읽기 전용으로 확인하고, 필요 시 INBOX 에 .vr6ping 을 남긴다."""
    info = {}
    try:
        import fanding_vr6 as fv
        rep = fv.status_reply(now=ft.now_kst())
        info = (rep or {}).get("vr6") or {}
    except Exception:
        vr6_state_path = ft.HOME / "vr6.json"
        readable = vr6_state_path.exists() and os.access(vr6_state_path, os.R_OK)
        raw = {}
        try:
            if vr6_state_path.exists():
                raw = json.loads(vr6_state_path.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
        next_due = raw.get("next_due", "2026-11-09")
        force = bool(raw.get("force", False))
        try:
            due = force or ft.now_kst().date() >= date.fromisoformat(next_due)
        except Exception:
            due = force
        info = {
            "due": due,
            "cycle": next_due,
            "last_post_id": int(raw.get("last_post_id", 226323)),
            "multiplier": raw.get("multiplier", 2),
            "symbol": raw.get("symbol", "TQQQ"),
            "force": force,
            "state_ok": bool(readable or not vr6_state_path.exists()),
        }
    if ping and info:
        try:
            ft.INBOX.mkdir(parents=True, exist_ok=True)
            stamp = f"{int(time.time())}_{uuid.uuid4().hex[:6]}"
            ping_path = ft.INBOX / f"{stamp}.vr6ping"
            tmp = ping_path.with_name(f".{ping_path.name}.tmp")
            tmp.write_text(json.dumps({"at": time.time(), "version": VERSION}), encoding="utf-8")
            os.replace(tmp, ping_path)
        except Exception:
            pass
    return info


def deliver_vr6(post, images):
    """fanding_direct_upload 와 같은 검사·형식으로 INBOX 에 {name}.json/.img 및 끝 {stamp}.vr6done 기록."""
    token = ft.cfg().get("upload_token") or ""
    deduped = []
    seen = set()
    for d in images:
        h = hashlib.sha256(d).hexdigest()
        if h not in seen:
            seen.add(h)
            deduped.append(d)
    if not deduped:
        raise FetchError("저장할 이미지가 없음")
    pairs = [(f"vr6_{i}", d) for i, d in enumerate(deduped, 1)]
    try:
        names = fdu.upload("vr6", pairs, token, post=post, write=True)
    except fdu.Reject as e:
        raise FetchError(f"INBOX 기록 거절({e})")
    except OSError as e:
        raise FetchError(f"INBOX 저장 실패: {type(e).__name__}")
    log(f"INBOX VR6 기록 완료: {len(deduped)}장 + vr6done ({len(names)}개 파일)")
    return names


def tell(vc, text):
    """오류·경고 알림을 INBOX 에 .note 로 직접 쓴다 (fanding_trade.process_inbox 가 텔레그램 전달)."""
    try:
        ft.INBOX.mkdir(parents=True, exist_ok=True)
        name = f"{int(time.time())}_{uuid.uuid4().hex[:6]}.note"
        tmp = ft.INBOX / f".{name}.tmp"
        tmp.write_text("[VR6] " + text, encoding="utf-8")
        os.replace(tmp, ft.INBOX / name)
        log(f"note 남김: {text[:80]}")
    except Exception as e:
        log("INBOX note 쓰기 실패:", type(e).__name__)


# ── 브라우저 (수집할 때만 띄우고 바로 닫음, P 와 공유 프로필 잠금) ──
@contextlib.contextmanager
def profile_lock():
    ft.HOME.mkdir(parents=True, exist_ok=True)
    if fcntl is None:
        yield
        return
    fd = os.open(PROFILE_LOCK_F, os.O_CREAT | os.O_RDWR, 0o660)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


@contextlib.contextmanager
def browser(vc):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise FetchError("playwright 미설치")
    with profile_lock():
        PROFILE.mkdir(parents=True, exist_ok=True)
        os.chmod(PROFILE, 0o700)
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(PROFILE), headless=True, args=BROWSER_ARGS,
                viewport={"width": 1280, "height": 1800}, locale="ko-KR", timezone_id="Asia/Seoul")
            try:
                ctx.set_default_timeout(int(vc["nav_timeout_s"]) * 1000)

                def _route(route):
                    if route.request.resource_type in ("font", "media"):
                        return route.abort()
                    return route.continue_()
                ctx.route("**/*", _route)
                yield ctx
            finally:
                ctx.close()


def _settle(page, ms=15000):
    try:
        page.wait_for_load_state("networkidle", timeout=ms)
    except Exception:
        pass


def _looks_login(url):
    u = (url or "").lower()
    return any(k in u for k in ("/login", "/signin", "/sign-in", "/auth"))


def looks_logged_out_text(text):
    t = (text or "")[:4000]
    return ("로그인하고" in t or "익명의 팬" in t) and "로그아웃" not in t


def find_series(page, post_url):
    """VR6 글 안의 시리즈 링크를 찾아 시리즈 주소를 돌려줌 (없으면 빈 문자열)"""
    page.goto(post_url, wait_until="domcontentloaded")
    _settle(page, 10000)
    hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    found = []
    for u in hrefs:
        path = urllib.parse.urlparse(u).path.rstrip("/")
        if re.fullmatch(r"/@[^/]+/series/\d+", path) and u.split("?")[0] not in found:
            found.append(u.split("?")[0])
    log("글 안의 시리즈 링크:", found or "없음")
    return found[0] if found else ""


def _extract_post_links(hrefs, series_url, post_regex):
    m_creator = re.search(r"fanding\.kr/(@[^/]+)/", series_url)
    creator = m_creator.group(1) if m_creator else "@"
    series_path = urllib.parse.urlparse(series_url).path.rstrip("/")
    rx = re.compile(post_regex)
    out = {}
    for u in hrefs:
        clean = u.split("?")[0].split("#")[0]
        m = rx.match(clean)
        if m:
            out[clean] = int(m.group(1))
            continue
        path = urllib.parse.urlparse(clean).path.rstrip("/")
        m2 = re.search(r"/(?:post|posts|p|feed|community/post|series/\d+)/(\d+)$", path)
        if creator in path and path != series_path and m2:
            out[clean] = int(m2.group(1))
    return out


def list_posts(page, series_url, post_regex):
    """시리즈의 글을 모아 글 번호가 큰(최신) 순서로 돌려줌"""
    page.goto(series_url, wait_until="domcontentloaded")
    _settle(page, 12000)
    if _looks_login(page.url):
        return []
    for label in ("최신순", "최신"):
        try:
            btn = page.get_by_text(label, exact=True)
            if btn.count():
                btn.first.click(timeout=2500)
                page.wait_for_timeout(1800)
                break
        except Exception:
            pass
    links, same = {}, 0
    for _ in range(12):
        before = len(links)
        hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        links.update(_extract_post_links(hrefs, series_url, post_regex))
        for label in ("더보기", "더 보기"):
            try:
                more = page.get_by_text(label, exact=True)
                if more.count():
                    more.first.click(timeout=2000)
                    page.wait_for_timeout(1200)
            except Exception:
                pass
        try:
            page.mouse.wheel(0, 3000)
        except Exception:
            pass
        page.wait_for_timeout(1200)
        same = same + 1 if len(links) == before else 0
        if links and same >= 2:
            break
    posts = sorted(links, key=lambda u: links[u], reverse=True)
    top_id = links[posts[0]] if posts else "-"
    log(f"VR6 시리즈 글 {len(posts)}개 · 최신 글 번호 {top_id}")
    return posts


def grab_images(page, post_url, vc):
    """글 끝까지 스크롤해 지연 로딩 이미지 완료를 기다린 뒤, 유효한 이미지 바이트와 메타를 돌려줌"""
    page.goto(post_url, wait_until="domcontentloaded")
    _settle(page, 12000)
    if _looks_login(page.url) or looks_logged_out_text(page.inner_text("body")):
        return None, []
    # 끝까지 스크롤 (당일 아침 교체될 수 있는 마지막 이미지까지 반드시 로딩)
    page.evaluate("""async () => {
        const H = document.body.scrollHeight;
        for (let y = 0; y < H; y += 500) {
            window.scrollTo(0, y);
            await new Promise(r => setTimeout(r, 400));
        }
        window.scrollTo(0, document.body.scrollHeight);
    }""")
    min_w = int(vc.get("min_image_width", 300))
    min_h = int(vc.get("min_image_height", 300))
    limit = int(vc.get("image_limit", 20))
    for _ in range(30):
        all_done = page.evaluate(
            f"() => {{ const imgs = Array.from(document.images); "
            f"return imgs.some(i => i.complete && i.naturalWidth >= {min_w} && i.naturalHeight >= {min_h}) "
            f"&& imgs.every(i => i.complete); }}")
        if all_done:
            break
        page.wait_for_timeout(500)
    page.wait_for_timeout(1000)
    imgs = page.eval_on_selector_all(
        "img", "els => els.map((e, i) => ({i, src: e.currentSrc || e.src || '', w: e.naturalWidth, h: e.naturalHeight}))")
    cands = [x for x in imgs if x["w"] >= min_w and x["h"] >= min_h][:limit]
    out, meta_list, seen = [], [], set()
    els = page.query_selector_all("img")
    for x in cands:
        data = None
        src = x.get("src") or ""
        if src.startswith("http"):
            try:
                r = page.context.request.get(src, headers={"Referer": post_url}, timeout=30000)
                if r.ok:
                    data = r.body()
            except Exception as e:
                log("이미지 직접 받기 실패, 화면 캡처로 대신:", type(e).__name__)
        if not data or image_ok(data):
            try:
                els[x["i"]].scroll_into_view_if_needed()
                data = els[x["i"]].screenshot(type="jpeg", quality=95)
            except Exception as e:
                log("캡처 실패:", type(e).__name__)
                continue
        if image_ok(data):
            continue
        h = hashlib.sha256(data).hexdigest()
        if h not in seen:
            seen.add(h)
            out.append(data)
            meta_list.append({"w": x["w"], "h": x["h"], "bytes": len(data), "sha256": h})
    return out, meta_list


def fetch_latest(vc, last_post_id, force):
    """브라우저로 최신 글을 찾아 (결과, 글주소, 이미지들, 메타들).
    결과: ok / logged_out / no_series / no_posts / no_new_post / no_image / error
    """
    try:
        with browser(vc) as ctx:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            series = (vc.get("vr6_series_url") or "").strip()
            if not series:
                series = find_series(page, vc["vr6_post_url"])
                if _looks_login(page.url) or looks_logged_out_text(page.inner_text("body")):
                    return "logged_out", "", [], []
                if not series:
                    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(DEBUG_DIR / "vr6_post.png"), full_page=True)
                    return "no_series", "", [], []
            posts = list_posts(page, series, vc["post_regex"])
            if _looks_login(page.url) or looks_logged_out_text(page.inner_text("body")):
                return "logged_out", "", [], []
            if not posts:
                DEBUG_DIR.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(DEBUG_DIR / "vr6_series.png"), full_page=True)
                return "no_posts", series, [], []
            newest = posts[0]
            if post_id(newest) <= int(last_post_id) and not force:
                return "no_new_post", newest, [], []
            images, metas = grab_images(page, newest, vc)
            if images is None:
                return "logged_out", newest, [], []
            return ("ok" if images else "no_image"), newest, images, metas
    except FetchError as e:
        return "error", str(e), [], []
    except Exception as e:
        return "error", f"브라우저 오류 {type(e).__name__}: {str(e)[:120]}", [], []


def fetch_post_images(vc, post_url):
    """특정 글의 이미지를 다시 내려받아 해시 안정성 재확인에 쓴다."""
    try:
        with browser(vc) as ctx:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            images, metas = grab_images(page, post_url, vc)
            if images is None:
                return "logged_out", [], []
            return ("ok" if images else "no_image"), images, metas
    except FetchError as e:
        return "error", [], []
    except Exception as e:
        log(f"재확인 브라우저 오류: {type(e).__name__}: {str(e)[:100]}")
        return "error", [], []


def _hashes(images, metas=None):
    if metas and len(metas) == len(images):
        return [m.get("sha256") or hashlib.sha256(d).hexdigest() for d, m in zip(images, metas)]
    return [hashlib.sha256(d).hexdigest() for d in images]


def _ensure_stable_images(vc, post, images, metas, rechecker, sleep_fn):
    """당일 아침 마지막 이미지 교체에 대비해 대기 후 동일 글을 다시 읽어 SHA-256 목록이 일치할 때만 확정."""
    wait_s = int(vc.get("recheck_wait_s", 60) or 0)
    rounds = max(1, int(vc.get("recheck_max_rounds", 3) or 1))
    cur_imgs, cur_metas = images, metas
    cur_h = _hashes(cur_imgs, cur_metas)
    if rechecker is None:
        return "ok", cur_imgs, cur_metas
    for r_idx in range(1, rounds + 1):
        if wait_s > 0:
            log(f"이미지 해시 안정성 재확인 대기 ({wait_s}초, {r_idx}/{rounds})")
            sleep_fn(wait_s)
        res = rechecker(vc, post)
        st_code, new_imgs = res[0], res[1]
        new_metas = res[2] if len(res) > 2 else [{"bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for d in new_imgs]
        if st_code != "ok":
            return st_code, [], []
        new_h = _hashes(new_imgs, new_metas)
        if new_h == cur_h:
            log(f"VR6 이미지 해시 안정 확인 ({len(cur_imgs)}장, 마지막={cur_h[-1][:12]})")
            return "ok", cur_imgs, cur_metas
        log(f"VR6 이미지 변경 감지(재확인 {r_idx}/{rounds}) → 새 이미지로 재검증")
        cur_imgs, cur_metas, cur_h = new_imgs, new_metas, new_h
    return "images_unstable", [], []


def run_once(vc, force=False, test=False, fetcher=fetch_latest, status_fn=None,
             sender=None, rechecker=None, sleep_fn=time.sleep, out_dir=None):
    """돌려주는 값: (결과, 설명). 결과: sent / test_ok / not_due / 그 외는 실패 이유"""
    if test:
        info = {"last_post_id": 0, "cycle": "-"}
    else:
        status_fn = status_fn or (lambda: get_vr6_status(ping=True))
        info = status_fn() or {}
        if not info:
            return "server_error", "VR6 상태 확인 실패"
        if not info.get("state_ok", True):
            log("주의: VR6 상태 파일 읽기 권한 확인 필요")
        due = bool(info.get("due")) or force
        if not due:
            return "not_due", f"다음 진행일 {info.get('cycle')}"

    res = fetcher(vc, info.get("last_post_id", 0), force or bool(info.get("force")) or test)
    result, post, images = res[0], res[1], res[2]
    metas = res[3] if len(res) > 3 else [{"bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for d in images]
    if result != "ok":
        return result, post
    log(f"VR6 글 {post} · 이미지 {len(images)}장")
    for idx, m in enumerate(metas, 1):
        tail = " [마지막 이미지]" if idx == len(metas) else ""
        wh = f"{m.get('w', '?')}x{m.get('h', '?')} " if "w" in m else ""
        log(f"  [{idx}/{len(metas)}] {wh}{m['bytes']}바이트 sha256={m['sha256'][:12]}{tail}")

    if test:
        folder = TEST_DIR if out_dir is None else out_dir
        folder.mkdir(parents=True, exist_ok=True)
        pid = post_id(post)
        for i, d in enumerate(images, 1):
            (folder / f"vr6_{pid}_{i}{_img_ext(d)}").write_bytes(d)
        return "test_ok", f"{post} · {len(images)}장 → {folder}"

    # 라이브: 해시 안정성 재확인 후에만 .img + .vr6done 기록 (_handle_done 의 조기 next_due 전진 방지)
    if rechecker is None and fetcher is fetch_latest:
        rechecker = fetch_post_images
    if rechecker is not None:
        st_code, images, metas = _ensure_stable_images(vc, post, images, metas, rechecker, sleep_fn)
        if st_code != "ok":
            return st_code, post

    sender = sender or deliver_vr6
    sender(post, images)

    st = load_state()
    hashes = _hashes(images, metas)
    st["last_sent"] = {
        "at": ft.now_kst().isoformat(),
        "post": post,
        "post_id": post_id(post),
        "count": len(images),
        "last_image_sha256": hashes[-1][:16] if hashes else "",
    }
    save_state(st)
    return "sent", f"{post} · {len(images)}장"


@contextlib.contextmanager
def single_instance():
    ft.HOME.mkdir(parents=True, exist_ok=True)
    if fcntl is None:
        yield
        return
    fd = os.open(LOCK_F, os.O_CREAT | os.O_RDWR, 0o660)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("VR6 수집기가 이미 실행 중 → 종료")
            sys.exit(0)
        yield
    finally:
        os.close(fd)


def cmd_run(force=False, now_fn=None, sleep_fn=None, runner=run_once, notifier=tell):
    now_fn = now_fn or ft.now_kst
    sleep_fn = sleep_fn or time.sleep
    vc = vcfg()
    with single_instance():
        h, m = map(int, str(vc.get("vr6_stop_at", "23:00")).split(":"))
        n0 = now_fn()
        stop = n0.replace(hour=h, minute=m, second=0, microsecond=0)
        warned = set()
        while True:
            try:
                result, info = runner(vc, force=force)
            except Exception as e:
                result, info = "error", f"{type(e).__name__}: {str(e)[:120]}"
            log("결과:", result, info or "")
            st = load_state()
            st["last_run"] = {"at": now_fn().isoformat(), "result": result, "info": str(info or "")[:200]}
            save_state(st)
            if result in ("sent", "not_due"):
                return result
            if result in ("logged_out", "no_series") and result not in warned:
                warned.add(result)
                notifier(vc, FAIL_TEXT[result])
            if now_fn() >= stop:
                msg = FAIL_TEXT.get(result, f"{result} {info or ''}")[:200]
                notifier(vc, f"{vc.get('vr6_stop_at', '23:00')}까지 시도했지만 못 가져왔어요 · {msg}")
                return result
            sleep_fn(int(vc["retry_min"]) * 60)


def cmd_check():
    vc = vcfg()
    print(f"버전 {VERSION} / 시리즈 {vc['vr6_series_url']} / INBOX {ft.INBOX}")
    info = get_vr6_status(ping=False)
    print(json.dumps({"ok": bool(info), "vr6": info}, ensure_ascii=False, indent=1))
    return 0 if info else 1


def _verify_login(ctx, vc):
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    posts = list_posts(page, vc["vr6_series_url"], vc["post_regex"])
    if posts and not (_looks_login(page.url) or looks_logged_out_text(page.inner_text("body"))):
        print(f"로그인 확인됨: VR6 글 {len(posts)}개 보임, 최신 {post_id(posts[0])}")
        return True
    print("로그인 확인 실패: 글 목록이 안 보이거나 로그아웃 상태입니다.")
    return False


def cmd_login():
    vc = vcfg()
    ident = input("팬딩 아이디(이메일): ").strip()
    pw = getpass.getpass("비밀번호 (입력해도 화면에 안 보임): ")
    with browser(vc) as ctx:
        page = ctx.new_page()
        page.goto(vc["login_url"], wait_until="domcontentloaded")
        _settle(page, 10000)
        id_sel = ('input[type="email"], input[autocomplete="username"], '
                  'input[name*="email" i], input[name*="id" i], input[placeholder*="이메일"]')
        pw_sel = 'input[type="password"]'
        if page.locator(pw_sel).count() == 0 or page.locator(id_sel).count() == 0:
            DEBUG_DIR.mkdir(parents=True, exist_ok=True)
            dbg = DEBUG_DIR / "vr6_login_debug.png"
            page.screenshot(path=str(dbg))
            print(f"로그인 입력칸을 못 찾음. 화면 저장: {dbg} (소셜 로그인 계정이면 login-cookies 사용)")
            return 1
        page.locator(id_sel).first.fill(ident)
        page.locator(pw_sel).first.fill(pw)
        pw = None
        page.locator(pw_sel).first.press("Enter")
        page.wait_for_timeout(8000)
        _settle(page, 10000)
        page.close()
        ok = _verify_login(ctx, vc)
        if not ok:
            print("로그인이 안 된 것 같아요. 아이디·비밀번호를 확인하거나 login-cookies 를 쓰세요.")
        return 0 if ok else 1


def cmd_login_cookies(path, keep=False):
    vc = vcfg()
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("cookies", [])
    ss = {"no_restriction": "None", "none": "None", "lax": "Lax", "strict": "Strict", "unspecified": "Lax"}
    cookies = []
    for c in raw:
        if "fanding" not in str(c.get("domain", "")):
            continue
        k = {
            "name": c["name"],
            "value": c["value"],
            "domain": c["domain"],
            "path": c.get("path", "/"),
            "httpOnly": bool(c.get("httpOnly")),
            "secure": bool(c.get("secure")),
            "sameSite": ss.get(str(c.get("sameSite", "Lax")).lower(), "Lax"),
        }
        exp = c.get("expires", c.get("expirationDate"))
        if exp and float(exp) > 0:
            k["expires"] = float(exp)
        cookies.append(k)
    if not cookies:
        print("fanding 쿠키가 파일에 없어요.")
        return 1
    with browser(vc) as ctx:
        ctx.add_cookies(cookies)
        ok = _verify_login(ctx, vc)
    if not keep:
        os.remove(path)
        print("쿠키 파일을 지웠어요.")
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=f"팬딩 VR6 서버 직접 수집기 {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("run", "send", "test", "check", "login", "status"):
        sub.add_parser(c)
    lc = sub.add_parser("login-cookies")
    lc.add_argument("path")
    lc.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        res = cmd_run(force=False)
        sys.exit(0 if res in ("sent", "not_due") else 1)
    elif a.cmd == "send":
        res = cmd_run(force=True)
        sys.exit(0 if res in ("sent", "not_due") else 1)
    elif a.cmd == "test":
        r, info = run_once(vcfg(), test=True)
        print("결과:", r, info or "")
        if r == "test_ok":
            print("test_vr6 폴더의 마지막 이미지에 VR6 매매 계획표가 들어 있는지 확인하세요.")
        sys.exit(0 if r == "test_ok" else 1)
    elif a.cmd == "check":
        sys.exit(cmd_check())
    elif a.cmd == "login":
        sys.exit(cmd_login())
    elif a.cmd == "login-cookies":
        sys.exit(cmd_login_cookies(a.path, a.keep))
    else:
        print(json.dumps(load_state(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
