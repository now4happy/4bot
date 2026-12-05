# VERIFY — 팬딩 P · VR6 서버 직접 수집기 이식 (INBOX 직접 기록)

- 작성일: 2026-12-05
- 작업 브랜치: `fanding-server-fetch-antigravity` (기준 `main` `b2f6202a`)
- 범위: 워크트리 코드 작성·로컬/가짜 브라우저 검증까지 (서버 적용·실거래·주문·`git push` 미실행)
- 불변 범위: [fanding_trade.py](../../../bot_office/fanding_trade.py)(Gemini `gemini-3.8-flash`, `/etc/bot-office/gemini.json`, 순서 `["gemini", "deepseek"]`), [fanding_vr6.py](../../../bot_office/fanding_vr6.py), [fanding_direct_upload.py](../../../bot_office/fanding_direct_upload.py) 의 판독·알림·주문·안전점검(`reads_agree`, `auto_ok`, 날짜 교차 확인) 및 Plan B(Muse 크론) 로직 **0줄 변경**.

---

## 1. 변경·신규 파일 목록 (모두 `bot_office/` 내 Python 코드 + 문서)

| 파일 | 역할 | 크기 / 줄수 | sha256 앞 16자 |
|---|---|---|---|
| `bot_office/fanding_fetch_server.py` | P 서버 수집기 (`v1.8.1`) — 시리즈 1933, `stop_at` 11:30, 5분 간격, HTTP 미사용·`fanding_direct_upload`로 INBOX 직접 기록, `SHA-256` 중복 제거, `test` 명령, 공유 프로필 잠금 | 31,556B / 724줄 | `b251045ee33b248a` |
| `bot_office/fanding_vr6_server.py` | VR6 서버 수집기 (`v1.1.0`, 신규) — 시리즈 2393, `vr6_stop_at` 23:00, 5분 간격, `due=False` 시 Playwright 미import, 끝까지 스크롤·이미지 바이트 검사·해시 안정성 재확인 후 `fanding_direct_upload`로 INBOX 직접 기록 (`{name}.json` + `{name}.img` + `{stamp}.vr6done`) | 30,163B / 740줄 | `d8c74975dbae38da` |
| `bot_office/test_fanding_fetch_server.py` | P 수집기 검증 스크립트 (`fanding_direct_upload` INBOX 직접 기록, 중복 제거, `cmd_test`, Playwright 브라우저 검증) | 19,646B / 366줄 | `cdd0d63d7ee42e98` |
| `bot_office/test_fanding_vr6_server.py` | VR6 수집기 검증 스크립트 (`due=False`, 해시 안정성 3종, `fanding_direct_upload` INBOX 기록, 토큰 검증, Playwright 9장 lazy-load 브라우저 검증) | 14,599B / 325줄 | `e760e6838903f9bc` |
| `docs/log/2026-12-05_antigravity_fanding-server-fetch/VERIFY.md` | 본 검증 문서 | - | - |

- `bot_office/bot_updater.py` `classify()` 기준: 4개 `.py` 파일은 `bot-office.service` 배포 대상이며 `.md` 파일은 통과하고 유닛/의존성 파일은 포함하지 않음.

---

## 2. 로컬 실행 검증 결과 (직접 관측)

| 항목 | 실행 명령 / 방법 | 결과 | 비고 |
|---|---|---|---|
| Python 3.10 문법 + `py_compile` | `ast.parse(..., feature_version=(3, 10))` + `py_compile.compile` (4개 `.py`) | **PASS (4/4)** | f-string 내부 같은 따옴표 없음 |
| P 수집기 + `fanding_direct_upload` + Playwright 브라우저 | `python bot_office/test_fanding_fetch_server.py bot_office/fanding_fetch_server.py --browser` | **51/52 PASS (1 FAIL)** | 유일한 FAIL은 Windows NTFS에서 `os.chmod(PROFILE, 0o700)` 권한 비트가 바뀌지 않는 `브라우저: 프로필 폴더 권한 700` 체크 |
| VR6 수집기 + `fanding_direct_upload` + Playwright 브라우저 | `python bot_office/test_fanding_vr6_server.py bot_office/fanding_vr6_server.py --browser` | **21/21 PASS** | `due=False` 미접속, `due=True` + SHA-256 중복제거, 해시 교체 안정화, 미안정 시 `.vr6done` 미기록, `test=True` 저장, 9장(마지막 lazy-load 이미지 포함) 바이트 일치 |
| `test_audit_fix_v2.py` 4번 섹션 | `test_4_1_*` ~ `test_4_3_*` (스텁 `fanding_trade`) | **8/8 PASS** | 기존 P 판정·주말 접속 규칙 유지 |
| 불변 파일 무변경 확인 | `git diff --stat bot_office/fanding_trade.py bot_office/fanding_vr6.py bot_office/fanding_direct_upload.py` | **0줄 변경** | 판독·알림·주문·안전점검·`direct_upload` 그대로 유지 |

---

## 3. 서버(GCP VM) 실환경 검증 항목 — `미확인` 목록 (Muse 검증 대상)

이 워크트리는 Windows 로컬 환경이며 GCP VM SSH 접속, 실제 팬딩 로그인 세션/쿠키, `/etc/bot-office/fanding.json` (`upload_token` 등), `/etc/bot-office/gemini.json`, `/var/lib/bot-office/fanding/` 실상태 파일이 없으므로 아래 항목은 모두 **미확인**입니다.

| 검증 항목 | 상태 | 서버 확인 명령 (실거래·주문 없음) |
|---|---|---|
| 실서버 `test` 명령 (P · VR6 새 표 탐색) | **미확인** | `PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright python3 /opt/bot-office/fanding_fetch_server.py test` 및 `.../fanding_vr6_server.py test` |
| 실서버 `parse` (Gemini `gemini-3.8-flash` 판독 + 안전점검) | **미확인** | `python3 /opt/bot-office/fanding_trade.py parse <저장된_P_이미지_경로>` |
| 실서버 `inject` (실제 표 1장으로 끝까지 흐름 확인) | **미확인** | `python3 /opt/bot-office/fanding_trade.py inject <저장된_P_이미지_경로>` |
| 리눅스 ext4 `server_fetch_profile` `0o700` 권한 | **미확인** | `stat -c '%a' /var/lib/bot-office/fanding/server_fetch_profile` |
| 실서버 `vr6-status` 응답 (`vr6.json` 실상태 기준 `due`, `cycle`, `last_post_id`) | **미확인** | `python3 /opt/bot-office/fanding_vr6_server.py check` |
| `/etc/bot-office/fanding.json` 내 `office_url` 설정 유무 (참고: 서버용 수집기는 `office_url` 불필요, INBOX 직접 사용) | **미확인** | 서버 `/etc/bot-office/fanding.json` 확인 |
| 팬딩 로그인 세션 상태 (`server_fetch_profile` 새 프로필) | **미확인** | `login` 또는 `login-cookies`로 서버에서 신규 생성 필요 |

> **근거 파일 기준 참고**: `bot_office/fanding_vr6.py` `DEFAULTS`의 코드 기본값은 `last_post_id: 226323`, `next_due: "2026-11-09"`, `multiplier: 2`이며, 45주차 글 `232636`·다음 진행일 `2026-12-07`·배수 `3` 등 실운영 값은 서버 `/var/lib/bot-office/fanding/vr6.json`에만 있으므로 저장소 파일 기준으로는 **미확인**입니다.

---

## 4. 배포 제외: 서버 의존성 및 systemd 유닛 목록

업데이터(`bot_updater.py`)는 코드(`.py`)만 배포하고 유닛 파일과 의존성 설치는 하지 않으므로 승인 후 서버에서 직접 적용해야 합니다.

### 4.1 의존성 (Ubuntu 22.04.5 · Python 3.10.12)
1. `pip3 install playwright`
2. `PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright python3 -m playwright install --with-deps --only-shell chromium`
3. 스왑 1GB 추가 (1GB RAM 서버 보호용)

### 4.2 systemd 유닛 파일 목록 (`/etc/systemd/system/`, 저장소 미포함)
- **P 수집기 (`fanding_fetch_server.py`)**
  - `bot-office-fanding-fetch.service`: `Type=oneshot`, `WorkingDirectory=/opt/bot-office`, `Environment=PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright`, `ExecStart=/usr/bin/python3 /opt/bot-office/fanding_fetch_server.py run`, `MemoryHigh=380M`, `MemoryMax=480M` (`User=`/`Group=` 는 `bot-office-fanding.service`와 동일하게 drop-in)
  - `bot-office-fanding-fetch.timer`: 매일 `07:50 KST` (`OnCalendar=*-*-* 07:50:00 Asia/Seoul`, `Persistent=false`)
- **VR6 수집기 (`fanding_vr6_server.py`)**
  - `bot-office-vr6-fetch.service`: `Type=oneshot`, `WorkingDirectory=/opt/bot-office`, `Environment=PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright`, `ExecStart=/usr/bin/python3 /opt/bot-office/fanding_vr6_server.py run`, `MemoryHigh=380M`, `MemoryMax=480M` (`User=`/`Group=` 는 `bot-office-fanding.service`와 동일하게 drop-in)
  - `bot-office-vr6-fetch.timer`: `09:00 KST` (`OnCalendar=*-*-* 09:00:00 Asia/Seoul`, `Persistent=false`) — 당일 아침 늦게 교체되는 마지막 계획표 이미지를 놓치지 않기 위해 `07:55` 대신 `09:00 KST` 시작

---

## 5. Muse에게 묻는 질문

1. **staging 반영 및 실서버 검증**: 워크트리의 4개 `.py` 파일과 본 `VERIFY.md`를 검토한 뒤 staging에 반영하고, 실서버에서 `login` / `login-cookies`로 `server_fetch_profile`을 새로 만든 뒤 P/VR6 `test`, P `parse`·`inject` (실제 표 1장), VR6 `check`, 리눅스 `0o700` 권한을 확인해 주실 수 있나요?
2. **VR6 해시 안정성 재확인 대기 시간 (`recheck_wait_s`)**: 현재 기본값은 `60초 × 최대 3회`이며 `09:00 KST` 시작입니다. `2026-12-07` 첫 실행 시 더 긴 대기(예: 120초)가 필요할지 실운영 감각을 확인해 주실 수 있나요?
3. **`/etc/bot-office/fanding.json` 권한**: 수집기 실행 사용자(`bot-office-fanding.service` 와 동일 계정)가 `/etc/bot-office/fanding.json` 읽기 및 `/var/lib/bot-office/fanding/inbox` 쓰기 권한을 문제없이 갖는지 확인 부탁드립니다.
