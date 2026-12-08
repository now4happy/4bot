# -*- coding: utf-8 -*-
"""
FILE: toss_sniper/toss_hook_patch.py  (토스 토큰 공유 훅 · 동기화 뒤 자동 재적용)

plugin_updater 의 `git reset --hard` 는 toss_api.py 와 plugin_updater.py 를 원작본으로 덮는다.
이 파일은 원작에 없는 파일이라 reset 뒤에도 남고, 두 파일에 훅을 다시 넣는다.
 · toss_api.py      : API_EDITS (원문이 정확히 1번씩 있을 때만 · 전부 아니면 아무것도 안 바꿈)
 · plugin_updater.py: UPDATER_BLOCK (동기화 함수를 감싸 다음 동기화에도 재적용되게 함)
안 맞으면 원작 파일을 그대로 두고 알림만 남긴다. 예외는 밖으로 던지지 않는다. 매매 로직은 건드리지 않는다.
"""
from __future__ import annotations

import logging
import os
from typing import Tuple

logger = logging.getLogger("toss_sniper.toss_hook_patch")

HOOK_ALERT = "⚠️ 토큰 공유 훅 재적용 실패(3곳 토큰 공유 끊김)"
UPDATER_MARKER = "# [🔗토스 토큰 공유 HOOK] 동기화 뒤 재적용"
_MAIN_GUARD = 'if __name__ == "__main__":'

UPDATER_BLOCK = UPDATER_MARKER + '''
try:
    import toss_hook_patch as _THP

    _execute_git_pull_and_preflight_sync = _THP.wrap_sync(
        _execute_git_pull_and_preflight_sync, get_bot_base_dir
    )
except Exception as _thp_exc:
    logger.error("🚨 [토큰 공유 훅] 재적용 연결 실패: %r", _thp_exc)


'''

# (원작 문구, 바꿀 문구)
API_EDITS = (
    # 1. 공유 모듈 import
    (
        '''    _HTTPX_KEEPALIVE_OK = False

from toss_api_core import (
''',
        '''    _HTTPX_KEEPALIVE_OK = False

try:  # [🔗토스 토큰 공유 HOOK] 브리핑과 토큰 1개를 같이 씀 (없으면 원작대로 직접 발급)
    import toss_token_share as _TTS
except Exception:
    _TTS = None

from toss_api_core import (
''',
    ),
    # 2. 거절된 토큰을 인자로 받는다 (락을 기다리기 전에 확정)
    (
        '''    async def _ensure_access_token(self, force_refresh: bool = False) -> str:
        if (
''',
        '''    async def _ensure_access_token(
        self, force_refresh: bool = False, bad_token: str = ""
    ) -> str:
        # [🔗토스 토큰 공유 HOOK] 락을 기다리는 동안 다른 요청이 갱신해도 '거절된 토큰'은 바뀌지 않게
        rejected = bad_token or (self._access_token if force_refresh else "")
        if (
''',
    ),
    # 3. 직접 발급 전에 공유 토큰
    (
        '''            status_code, payload = await asyncio.wait_for(
                asyncio.to_thread(
                    self._execute_http_sync,
                    "POST",
                    url,
                    headers,
                    form_data,
                    "AUTH",
                    10.0,
                ),
                timeout=12.0,
            )
''',
        '''            # [🔗토스 토큰 공유 HOOK] 직접 발급하면 브리핑 토큰이 취소(401)되므로 공유 토큰이 먼저.
            # 거절된 토큰을 알 때만 force. 직접 POST 는 공유 불가(None)일 때만.
            shared = None
            if _TTS is not None:
                try:
                    shared = await asyncio.wait_for(
                        asyncio.to_thread(
                            _TTS.try_acquire,
                            self.base_url,
                            self.client_id,
                            self.client_secret,
                            force=bool(rejected),
                            bad_token=rejected,
                            who="2번 스나이퍼",
                        ),
                        timeout=25.0,
                    )
                except asyncio.TimeoutError:
                    raise  # 스레드가 아직 발급 중일 수 있어 직접 발급하지 않음
                except Exception as exc:
                    logger.warning("[토큰 공유] 사용 불가: %s", type(exc).__name__)
            if shared and shared[0] == "ok":
                self._access_token = shared[1]
                self._token_expires_mono = time.monotonic() + float(shared[2])
                return self._access_token

            if shared:  # ("fail", HTTP상태, 응답)
                status_code, payload = shared[1], shared[2]
            else:
                status_code, payload = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._execute_http_sync,
                        "POST",
                        url,
                        headers,
                        form_data,
                        "AUTH",
                        10.0,
                    ),
                    timeout=12.0,
                )
''',
    ),
    # 4~6. 401 로 거절된 '그 요청의 토큰'을 넘긴다
    (
        '''        force_token_refresh: bool = False
        for attempt in range(max_retries + 1):
''',
        '''        force_token_refresh: bool = False
        rejected_token: str = ""  # [🔗토스 토큰 공유 HOOK]
        for attempt in range(max_retries + 1):
''',
    ),
    (
        '''                token = await self._ensure_access_token(
                    force_refresh=force_token_refresh
                )
                force_token_refresh = False
''',
        '''                token = await self._ensure_access_token(
                    force_refresh=force_token_refresh,
                    bad_token=rejected_token,
                )
                force_token_refresh = False
                rejected_token = ""
''',
    ),
    (
        '''                    self._access_token = ""
                    force_token_refresh = True
''',
        '''                    rejected_token = token  # [🔗토스 토큰 공유 HOOK]
                    if self._access_token == token:  # 이미 교체된 새 토큰은 지우지 않음
                        self._access_token = ""
                    force_token_refresh = True
''',
    ),
)


def patch_api(text: str) -> str:
    """원작 toss_api.py → 훅 적용본. 이미 있으면 그대로, 안 맞으면 ValueError."""
    if "_TTS.try_acquire" in text:
        return text
    for idx, (old, new) in enumerate(API_EDITS, 1):
        count = text.count(old)
        if count != 1:
            raise ValueError(f"toss_api.py 조각 #{idx} 이(가) {count}번 발견됨")
        text = text.replace(old, new)
    return text


def patch_updater(text: str) -> str:
    if UPDATER_MARKER in text:
        return text
    for need in ("def _execute_git_pull_and_preflight_sync(", "get_bot_base_dir", "\n" + _MAIN_GUARD):
        if need not in text:
            raise ValueError(f"plugin_updater.py 구조가 바뀜: {need.strip()} 없음")
    head, guard, tail = text.rpartition("\n" + _MAIN_GUARD)
    return head + "\n" + UPDATER_BLOCK + guard.lstrip("\n") + tail


def _apply_file(path: str, patcher) -> bool:
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8")
    crlf = "\r\n" in text
    new = patcher(text.replace("\r\n", "\n"))
    if crlf:
        new = new.replace("\n", "\r\n")
    if new == text:
        return False
    compile(new, path, "exec", dont_inherit=True)
    tmp = f"{path}.hook.tmp.{os.getpid()}"
    with open(tmp, "wb") as f:
        f.write(new.encode("utf-8"))
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, os.stat(path).st_mode)
    os.replace(tmp, path)
    return True


def reapply(target_dir: str) -> Tuple[bool, str]:
    """(성공, 알림 문구). 바꾼 것이 없으면 문구는 빈 문자열."""
    done, errors = [], []
    for name, patcher in (("toss_api.py", patch_api), ("plugin_updater.py", patch_updater)):
        try:
            if _apply_file(os.path.join(target_dir, name), patcher):
                done.append(name)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    if not os.path.isfile(os.path.join(target_dir, "toss_token_share.py")):
        errors.append("toss_token_share.py 없음")
    if errors:
        note = f"{HOOK_ALERT}: " + " / ".join(errors)
        logger.error("🚨 %s", note)
        return False, note
    if done:
        note = "🔗 토큰 공유 훅 재적용: " + ", ".join(done)
        logger.warning(note)
        return True, note
    return True, ""


def wrap_sync(sync_fn, resolve_dir):
    """동기화 함수가 어떻게 끝나든(성공·롤백·스킵) 마지막에 훅을 다시 확인·적용."""

    def wrapped(base_dir=None):
        ok, msg, changed = sync_fn(base_dir)
        _, note = reapply(resolve_dir(base_dir))
        if note:
            msg = f"{msg} · {note}"
        return ok, msg, changed

    return wrapped
