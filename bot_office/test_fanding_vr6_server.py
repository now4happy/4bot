#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fanding_vr6_server.py 검증 스크립트 (로컬)

사용법:  python3 test_fanding_vr6_server.py /경로/fanding_vr6_server.py [--browser]
  - 가짜 fanding_trade.py + 실제 fanding_direct_upload.py 를 임시 폴더에 띄워 INBOX 직접 기록을 검증한다.
  - --browser : Playwright+Chromium 이 있으면 로컬 가짜 VR6 시리즈·글(9장 + 마지막 지연 로딩 이미지)로 실제 수집 시험.
"""
import ast
import hashlib
import importlib
import json
import os
import py_compile
import re
import shutil
import struct
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from zlib import compress, crc32

SRC = Path(sys.argv[1]).resolve()
WANT_BROWSER = "--browser" in sys.argv
TMP = Path(tempfile.mkdtemp(prefix="fvs_test_"))
RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  ({info})" if info and not cond else ""))


# ── 1. 스텁 fanding_trade + 실제 fanding_direct_upload + fanding_vr6 상태 ──
STUB = r'''
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
R = Path(os.environ["FVS_ROOT"])
HOME = R / "var/lib/bot-office/fanding"
INBOX = HOME / "inbox"
_CFG = {"upload_token": "T" * 32}
def cfg(): return dict(_CFG)
def now_kst(): return datetime.now(KST)
def last_session_date(): return now_kst().date()
'''

VR6_STUB = r'''
STATE_OUT = {
    "due": True,
    "cycle": "2026-12-07",
    "last_post_id": 232636,
    "multiplier": 3,
    "symbol": "TQQQ",
    "force": False,
    "state_ok": True,
}
def status_reply(now=None):
    return {"ok": True, "vr6": dict(STATE_OUT)}
'''

mod_dir = TMP / "mod"
mod_dir.mkdir()
(mod_dir / "fanding_trade.py").write_text(STUB, encoding="utf-8")
(mod_dir / "fanding_vr6.py").write_text(VR6_STUB, encoding="utf-8")
shutil.copy(SRC.with_name("fanding_direct_upload.py"), mod_dir / "fanding_direct_upload.py")
shutil.copy(SRC, mod_dir / "fanding_vr6_server.py")
os.environ["FVS_ROOT"] = str(TMP / "root")
if not hasattr(os, "chown"):
    os.chown = lambda *a: None  # Windows 로컬 시험용
sys.path.insert(0, str(mod_dir))
import fanding_trade as ft  # noqa: E402
import fanding_vr6 as fv  # noqa: E402

# ── 2. Python 3.10 문법 & f-string 검사 ──
src = SRC.read_text(encoding="utf-8")
try:
    py_compile.compile(str(SRC), doraise=True)
    ast.parse(src, feature_version=(3, 10))
    check("py_compile 및 Python 3.10 AST 문법 통과", True)
except (py_compile.PyCompileError, SyntaxError) as e:
    check("py_compile 및 Python 3.10 AST 문법 통과", False, str(e))

fvs = importlib.import_module("fanding_vr6_server")
check("모듈 import 시 playwright 를 부르지 않음(지연 import)", "playwright" not in sys.modules)
check("VR6 기본 설정(시리즈 2393 · stop_at 23:00 · retry_min 5 · image_limit 20 · recheck 60s)",
      fvs.DEFAULTS["vr6_series_url"] == "https://fanding.kr/@laofus/series/2393/"
      and fvs.DEFAULTS["vr6_stop_at"] == "23:00"
      and fvs.DEFAULTS["retry_min"] == 5
      and fvs.DEFAULTS["image_limit"] == 20
      and fvs.DEFAULTS["recheck_wait_s"] == 60)
check("HTTP /api/fanding/upload · office_url 미사용",
      "urllib.request" not in src and "office_url" not in src)

# ── 3. 이미지 검사 ──
PNG1 = b"\x89PNG\r\n\x1a\n" + os.urandom(5000)
PNG2 = b"\x89PNG\r\n\x1a\n" + os.urandom(5200)
JPG1 = b"\xff\xd8\xff" + os.urandom(5000)
WEBP1 = b"RIFF" + os.urandom(5000)
check("이미지 PNG/JPG/WebP 통과 및 1000바이트 이하/GIF 거절",
      fvs.image_ok(PNG1) == "" and fvs.image_ok(JPG1) == "" and fvs.image_ok(WEBP1) == ""
      and fvs.image_ok(b"\x89PNG" + b"0" * 996) == "bad_size"
      and fvs.image_ok(b"\x89PNG" + b"0" * 8_000_000) == "bad_size"
      and fvs.image_ok(b"GIF89a" + b"0" * 5000) == "not_image")

vc = dict(fvs.DEFAULTS, recheck_wait_s=0)

# ── 4. INBOX 직접 기록 & 해시 안정성 재확인 시험 ──
# A) due=False → 브라우저 호출 없이 not_due 반환
fv.STATE_OUT["due"] = False
called_browser = []
res, info = fvs.run_once(vc, fetcher=lambda *a: called_browser.append(a) or ("ok", "", [], []))
check("진행일 아님(due=False) → not_due 반환, 브라우저 미실행",
      res == "not_due" and "2026-12-07" in info and not called_browser, f"{res} {info}")
for p in ft.INBOX.iterdir():
    p.unlink()

# B) due=True + 해시 안정 확인 + SHA-256 중복 제거 → INBOX 직접 기록
fv.STATE_OUT["due"] = True
post_url = "https://fanding.kr/@laofus/post/240001"
slept_recheck = []
res, info = fvs.run_once(
    dict(vc, recheck_wait_s=15),
    fetcher=lambda v, lpid, frc: ("ok", post_url, [PNG1, PNG2, PNG1], [
        {"w": 800, "h": 600, "bytes": len(PNG1), "sha256": hashlib.sha256(PNG1).hexdigest()},
        {"w": 900, "h": 1200, "bytes": len(PNG2), "sha256": hashlib.sha256(PNG2).hexdigest()},
        {"w": 800, "h": 600, "bytes": len(PNG1), "sha256": hashlib.sha256(PNG1).hexdigest()},
    ]),
    rechecker=lambda v, pu: ("ok", [PNG1, PNG2, PNG1], []),
    sleep_fn=slept_recheck.append,
)
files = sorted(p.name for p in ft.INBOX.iterdir())
vr6_imgs = [f for f in files if f.endswith(".img")]
vr6_jsons = [f for f in files if f.endswith(".json")]
vr6_done = [f for f in files if f.endswith(".vr6done")]
vr6_pings = [f for f in files if f.endswith(".vr6ping")]
check("진행일(due=True) + 중복제거(3→2장) → sent + .vr6ping/.img/.json/.vr6done 기록",
      res == "sent" and slept_recheck == [15]
      and len(vr6_imgs) == 2 and len(vr6_jsons) == 2 and len(vr6_done) == 1 and len(vr6_pings) == 1,
      str(files))
metas = sorted([json.loads((ft.INBOX / f).read_text()) for f in vr6_jsons], key=lambda x: x["idx"])
check("fanding_direct_upload VR6 메타 kind=vr6, idx=0..1, count=2",
      metas[0] == {"kind": "vr6", "post": post_url, "idx": "0", "count": "2"}
      and metas[1] == {"kind": "vr6", "post": post_url, "idx": "1", "count": "2"},
      str(metas))
done_meta = json.loads((ft.INBOX / vr6_done[0]).read_text())
check("vr6done post 및 count=2 일치", done_meta["post"] == post_url and done_meta["count"] == "2")
for p in ft.INBOX.iterdir():
    p.unlink()

# C) 마지막 이미지 교체 감지 후 다음 재확인에서 안정화 → 새 이미지로 확정 기록
seq_recheck = [
    ("ok", [PNG1, JPG1], []),   # 1차 재확인: 마지막 이미지 교체됨!
    ("ok", [PNG1, JPG1], []),   # 2차 재확인: 교체된 상태로 안정!
]
res, info = fvs.run_once(
    vc,
    fetcher=lambda v, lpid, frc: ("ok", post_url, [PNG1, PNG2], []),
    rechecker=lambda v, pu: seq_recheck.pop(0),
    sleep_fn=lambda s: None,
)
imgs_c = sorted(ft.INBOX.glob("*.img"))
check("마지막 이미지 교체 후 안정화 → 교체된 JPG1 으로 확정 기록",
      res == "sent" and len(imgs_c) == 2
      and {p.read_bytes() for p in imgs_c} == {PNG1, JPG1}
      and len(list(ft.INBOX.glob("*.vr6done"))) == 1)
for p in ft.INBOX.iterdir():
    p.unlink()

# D) 재확인 동안 계속 바뀜 → images_unstable, .vr6done/이미지 미기록
changing = [
    ("ok", [PNG1, JPG1], []),
    ("ok", [PNG1, WEBP1], []),
    ("ok", [PNG1, PNG2], []),
]
res, info = fvs.run_once(
    dict(vc, recheck_max_rounds=3),
    fetcher=lambda v, lpid, frc: ("ok", post_url, [PNG1, PNG2], []),
    rechecker=lambda v, pu: changing.pop(0),
    sleep_fn=lambda s: None,
)
check("이미지 미안정(교체 중) → images_unstable, INBOX 에 .img/.vr6done 안 남김",
      res == "images_unstable" and not list(ft.INBOX.glob("*.img")) and not list(ft.INBOX.glob("*.vr6done")))
for p in ft.INBOX.iterdir():
    p.unlink()

# E) 토큰 검증 실패 → INBOX 에 아무것도 쓰지 않음
orig_token = ft._CFG["upload_token"]
ft._CFG["upload_token"] = "short"
try:
    fvs.deliver_vr6(post_url, [PNG1])
    check("토큰 불량 시 INBOX 기록 거절", False)
except fvs.FetchError:
    check("토큰 불량 시 INBOX 기록 거절", not list(ft.INBOX.iterdir()))
finally:
    ft._CFG["upload_token"] = orig_token

# F) tell() → .note 직접 기록 ([VR6] 접두어)
fvs.tell(vc, "테스트 알림")
notes = list(ft.INBOX.glob("*.note"))
check("tell() → INBOX .note 직접 기록 ([VR6] 접두어)",
      len(notes) == 1 and notes[0].read_text(encoding="utf-8") == "[VR6] 테스트 알림")
for p in ft.INBOX.iterdir():
    p.unlink()

# G) test=True → INBOX 비어 있음, test_vr6 에 저장
test_out = TMP / "vr6_test_out"
res, info = fvs.run_once(
    vc, test=True, out_dir=test_out,
    fetcher=lambda v, lpid, frc: ("ok", post_url, [PNG1, JPG1], [
        {"w": 800, "h": 600, "bytes": len(PNG1), "sha256": hashlib.sha256(PNG1).hexdigest()},
        {"w": 900, "h": 1200, "bytes": len(JPG1), "sha256": hashlib.sha256(JPG1).hexdigest()},
    ]),
)
check("test=True → test_vr6 저장, INBOX 비어 있음",
      res == "test_ok" and not list(ft.INBOX.iterdir())
      and (test_out / "vr6_240001_1.png").read_bytes() == PNG1
      and (test_out / "vr6_240001_2.jpg").read_bytes() == JPG1)

# H) cmd_run 재시도·종료 시각 루프 (가짜 시계)
clock = [datetime(2026, 12, 7, 9, 0, tzinfo=timezone(timedelta(hours=9)))]
slept = []
notified = []
seq = [("no_new_post", post_url), ("images_unstable", post_url), ("sent", f"{post_url} · 2장")]

def fake_now():
    return clock[0]

def fake_sleep(s):
    slept.append(s)
    clock[0] += timedelta(seconds=s)

res = fvs.cmd_run(
    now_fn=fake_now, sleep_fn=fake_sleep,
    runner=lambda v, force=False: seq.pop(0),
    notifier=lambda v, msg: notified.append(msg),
)
check("cmd_run: 5분(300s) 간격 재시도 후 sent 종료",
      res == "sent" and slept == [300, 300] and not notified, f"{res} {slept}")

# ── 5. 정적 보안·경계 검사 ──
check("토큰·비밀번호 하드코딩 없음",
      not re.search(r"(token|password|passwd|secret|api_key)\s*[=:]\s*['\"][^'\"]{6,}", src, re.I))
check("비밀번호는 getpass 로만 받음", "getpass.getpass(" in src and "--password" not in src)
code_lines = "\n".join(line for line in src.splitlines() if not line.lstrip().startswith("#"))
forbidden = ["vision(", "process_inbox(", "meritz_vr6", "fanding_trade.STATE", "ft.STATE", "save("]
# vr6.json 은 읽기 전용 폴백(read_text)만 허용, 쓰기 금지
hits = [f for f in forbidden if f in code_lines and f != "save("]
hits += ["write_vr6_json"] if re.search(r"vr6\.json.*write", code_lines) else []
check("판독·주문·vr6.json 쓰기·계좌를 직접 건드리지 않음", not hits, str(hits))

# ── 6. 실제 브라우저 (가짜 VR6 시리즈·글 9장 + 마지막 지연 로딩 이미지 교체 확인) ──
if WANT_BROWSER:
    try:
        import playwright  # noqa: F401
        import time as _t
        site = TMP / "site"
        (site / "@laofus/series/2393").mkdir(parents=True)
        (site / "@laofus/post/232636").mkdir(parents=True)
        (site / "@laofus/post/232700").mkdir(parents=True)
        (site / "out/@laofus/series/2393").mkdir(parents=True)
        (site / "login").mkdir()

        def png(w, h, seed=1):
            raw = b"".join(b"\x00" + bytes([(x * 7 + y + seed) % 256 for x in range(w)]) * 3 for y in range(h))
            def ch(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", crc32(t + d))
            return (b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                    + ch(b"IDAT", compress(raw)) + ch(b"IEND", b""))

        imgs_html = []
        expected_bytes = []
        for idx in range(1, 9):
            b = png(400, 350, seed=idx * 10)
            (site / f"img_{idx}.png").write_bytes(b)
            expected_bytes.append(b)
            imgs_html.append(f'<img src="/img_{idx}.png">')
        last_plan_png = png(900, 700, seed=99)
        (site / "plan_last.png").write_bytes(last_plan_png)
        expected_bytes.append(last_plan_png)
        imgs_html.append('<div style="height:2500px"></div><img loading="lazy" src="/plan_last.png">')

        (site / "@laofus/series/2393/index.html").write_text("""<html><body><div id=list>로딩…</div><script>
setTimeout(()=>{document.getElementById('list').innerHTML=
'<a href="/@laofus/post/232636/">45주차</a><a href="/@laofus/post/232700/">47주차</a>'},800)
</script></body></html>""", encoding="utf-8")
        (site / "@laofus/post/232700/index.html").write_text(
            "<html><body>" + "".join(imgs_html) + "</body></html>", encoding="utf-8")
        (site / "login/index.html").write_text("<html><body>login</body></html>", encoding="utf-8")
        (site / "out/@laofus/series/2393/index.html").write_text(
            "<html><script>location.href='/login/?next=/@laofus/series/2393/'</script></html>", encoding="utf-8")

        from http.server import SimpleHTTPRequestHandler
        from functools import partial

        class Q(SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        ws = ThreadingHTTPServer(("127.0.0.1", 0), partial(Q, directory=str(site)))
        threading.Thread(target=ws.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{ws.server_address[1]}"
        bvc = dict(fvs.DEFAULTS, vr6_series_url=base + "/@laofus/series/2393/",
                   post_regex=r"^http://127\.0\.0\.1:\d+/@laofus/(?:post|series/\d+)/(\d+)")
        t0 = _t.time()
        r, p_url, got_imgs, _ = fvs.fetch_latest(bvc, 232636, force=False)
        check("브라우저: 최신 글(232700) 선택 + 9장 전부(마지막 지연로딩 이미지 포함) 바이트 일치",
              r == "ok" and fvs.post_id(p_url) == 232700 and got_imgs == expected_bytes,
              f"r={r} url={p_url} count={len(got_imgs)}")
        r2, _, _2, _3 = fvs.fetch_latest(bvc, 232700, force=False)
        check("브라우저: last_post_id 와 같으면 no_new_post", r2 == "no_new_post", r2)
        r3, _, _2, _3 = fvs.fetch_latest(dict(bvc, vr6_series_url=base + "/out/@laofus/series/2393/"), 0, True)
        check("브라우저: 로그인 리다이렉트 → logged_out", r3 == "logged_out", r3)
        print(f"     (VR6 브라우저 시험 {_t.time() - t0:.1f}초)")
        ws.shutdown()
    except ImportError:
        print("SKIP 브라우저 시험: playwright 없음")

shutil.rmtree(TMP, ignore_errors=True)
fails = [n for n, ok in RESULTS if not ok]
print(f"\n합계 {len(RESULTS)}개 중 통과 {len(RESULTS) - len(fails)}개, 실패 {len(fails)}개")
sys.exit(1 if fails else 0)
