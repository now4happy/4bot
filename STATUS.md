# STATUS — 서버가 자동으로 쓰는 현재 상태

> ⚠️ 이 파일은 업데이트 비서가 자동으로 씁니다. **손으로 고치지 마세요** (고쳐도 다음 기록 때 덮어씀).
> 규칙·설명은 START.md · docs/handoff/ · 작업 기록은 docs/log/ 에 새 파일로.

- 갱신: 2026-12-05 13:49 (KST) · 계기: 업데이트 적용 (staging: 팬딩 P·VR6 서버 직접 수집기 이식 (INBOX 직접 기록, fanding_fetch_server v1.8.1 · fanding_vr6_server v1.1.0))

## 봇별 현재 상태

| 봇 | 서비스 | 상태 | 버전 | 마지막 적용 | 내용 |
|---|---|---|---|---|---|
| 1번 한투 라오어 | `han4384tubot` | 🟢 실행 중 (12-02 08:16 KST부터) | v1.0.7 | 2026-12-02 08:16 | 1번 한투 V14 매수 지정가 상한 (SOXL 6008 체결 0건 수정) |
| 2번 토스 스나이퍼 | `toss_sniper` | 🟢 실행 중 (12-03 12:41 KST부터) | v1.2.9 | 2026-12-03 12:17 | toss_sniper: staging에서 배포 불가 3개 파일 제외 (.gitignore, API.txt,  |
| 3번 토스 적립 | `toss_dca` | ⚪ 꺼짐 | - | - | - |
| 4번 빗썸 적립 | `bithumb_bot` | ⚪ 꺼짐 | v4.4.2 | 2026-11-26 15:26 | 판 54 (빗썸 v4.4.2): 자산 상황판을 📡 [빗썸 레이더] 형식으로 바꿈 |
| 5번 사무실 비서 | `bot-office` | ⚪ 꺼짐 | v2.2.0 | 2026-12-05 13:49 | 팬딩 P·VR6 서버 직접 수집기 이식 (INBOX 직접 기록, fanding_fetch_server v1. |
| 10번 빗썸 A2 켈트너 | `bithumb_a2_bot` | 🟢 실행 중 (12-04 14:57 KST부터) | v1.0.9 | 2026-12-04 14:57 | 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과) |
| 메리츠 SOXL 하이브리드모드 | `meritz_laoer` | 🟢 실행 중 (12-05 09:30 KST부터) | v1.6.4 | 2026-12-05 09:30 | 판 77: 메리츠 일일결산을 토스 16:00형으로 바꿈 — 16:00 잠정 + 20:00 확정 (바뀐 게 없 |
| 메리츠 적립 | `meritz_dca` | 🟢 실행 중 (12-05 09:03 KST부터) | v1.4.7 | 2026-12-05 09:03 | 판 76: SGOV 매수·체결 알림 6번 방에서 bridge(5번 방)로 이동 + 알림 파일 주기 정리 (m |

## 사무실 상시 서비스

- 7번 비서(브리핑·PC감시) `bot-office-secretary`: 🟢 실행 중 (12-04 14:57 KST부터)
- 5번 팬딩 가격표 `bot-office-fanding`: 🟢 실행 중 (12-02 10:47 KST부터)
- 사무실 터널 `bot-office-tunnel`: ⚪ 꺼짐
- 6번 업데이트 비서 `bot-updater`: 🟢 실행 중 (12-04 14:57 KST부터)
- 실패 상태로 남은 서비스·타이머: `bot-office-assets.service`
- 디스크 사용: 47% (남은 10.9GB)

## 최근 적용 10건

- 2026-12-05 13:49 · 5번 사무실 비서 v2.2.0 · fanding_fetch_server.py, fanding_vr6_server.py, test_fanding · 팬딩 P·VR6 서버 직접 수집기 이식 (INBOX 직접 기록, fanding_fetch_server v1.
- 2026-12-05 09:30 · 메리츠 SOXL 하이브리드모드 v1.6.4 · main.py · 판 77: 메리츠 일일결산을 토스 16:00형으로 바꿈 — 16:00 잠정 + 20:00 확정 (바뀐 게 없
- 2026-12-05 09:03 · 메리츠 적립 v1.4.7 · main.py, sgov.py, t_core.py · 판 76: SGOV 매수·체결 알림 6번 방에서 bridge(5번 방)로 이동 + 알림 파일 주기 정리 (m
- 2026-12-04 14:57 · 메리츠 적립 v1.4.6 · main.py, sgov.py, t_core.py, t_ui.py · 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과)
- 2026-12-04 14:57 · 5번 사무실 비서 v2.1.9 · bot_updater.py, office_briefing.py · 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과)
- 2026-12-04 14:57 · 10번 빗썸 A2 켈트너 v1.0.9 · bot.py, order_machine.py, shared_krw.py · 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과)
- 2026-12-03 21:53 · 10번 빗썸 A2 켈트너 v1.0.8 · bot.py, keltner_live.py, live_recovery.py, numeric_guard.py, · 10번 빗썸 A2 켈트너: 수수료 게이트 v3 + 세라핀 지적 수정 (vNEXT)
- 2026-12-03 15:52 · 10번 빗썸 A2 켈트너 v1.0.7 · bot.py, live_recovery.py, order_machine.py · 10번 빗썸 A2 켈트너: ETH 청산 복구 v3.2 DUST 우회 수정 (vNEXT)
- 2026-12-03 14:52 · 10번 빗썸 A2 켈트너 v1.0.6 · bithumb_api.py, bot.py, order_machine.py · 10번 빗썸 A2 켈트너: ETH 청산 복구 v3.2 1단계 — ETH 주문 경로 v2 이동 (vNEXT)
- 2026-12-03 12:17 · 2번 토스 스나이퍼 v1.2.9 · assassin_plugin.py, barbell_plugin.py, defense_plugin.py, ma · toss_sniper: staging에서 배포 불가 3개 파일 제외 (.gitignore, API.txt, 

## 대기 중인 업로드 (아직 승인 안 됨)

- `fanding-server-fetch-antigravity`: bot_office/fanding_fetch_server.py, bot_office/fanding_vr6_server.py, bot_office/test_fanding_fetch_server.py, bot_office/test_fanding_vr6_server.py, docs/log/2026-12-05_antigravity_fanding-server-fetch/VERIFY.md

## AI·사람 작업 순서 (요약)

1. 이 파일과 START.md 를 먼저 읽는다. 위 표가 서버의 실제 상태다 (다른 문서의 '현재 상태'보다 우선).
2. 고칠 파일은 **main 의 최신본**을 받아서 고친다 (기억·예전 대화의 파일로 고치지 않는다).
3. 고친 파일은 staging 에 올리고 6. Update 에서 승인한다. 예전 파일로 덮어쓰면 승인 알림에 🚨 경고가 뜬다.
4. 작업 기록은 docs/log/날짜_AI이름_작업.md 새 파일로 남긴다 (공용 문서를 여럿이 고치지 않는다).
