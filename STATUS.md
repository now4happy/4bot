# STATUS — 서버가 자동으로 쓰는 현재 상태

> ⚠️ 이 파일은 업데이트 비서가 자동으로 씁니다. **손으로 고치지 마세요** (고쳐도 다음 기록 때 덮어씀).
> 규칙·설명은 START.md · docs/handoff/ · 작업 기록은 docs/log/ 에 새 파일로.

- 갱신: 2026-12-09 15:48 (KST) · 계기: 업데이트 적용 (staging: 판79: 암살자 모의 결산 발송 막음 (orig_sniper/assassin_plugin.py, CHANGELOG v1.6.6))

## 봇별 현재 상태

| 봇 | 서비스 | 상태 | 버전 | 마지막 적용 | 내용 |
|---|---|---|---|---|---|
| 1번 한투 라오어 | `han4384tubot` | 🟢 실행 중 (12-02 08:16 KST부터) | v1.0.7 | 2026-12-02 08:16 | 1번 한투 V14 매수 지정가 상한 (SOXL 6008 체결 0건 수정) |
| 2번 토스 스나이퍼 | `toss_sniper` | 🟢 실행 중 (12-09 15:48 KST부터) | v1.3.1 | 2026-12-09 15:48 | 판79: 암살자 모의 결산 발송 막음 (orig_sniper/assassin_plugin.py, CHANGE |
| 3번 토스 적립 | `toss_dca` | ⚪ 꺼짐 | - | - | - |
| 4번 빗썸 적립 | `bithumb_bot` | ⚪ 꺼짐 | v4.4.2 | 2026-11-26 15:26 | 판 54 (빗썸 v4.4.2): 자산 상황판을 📡 [빗썸 레이더] 형식으로 바꿈 |
| 5번 사무실 비서 | `bot-office` | ⚪ 꺼짐 | v2.2.1 | 2026-12-05 13:49 | 팬딩 P·VR6 서버 직접 수집기 이식 (INBOX 직접 기록, fanding_fetch_server v1. |
| 10번 빗썸 A2 켈트너 | `bithumb_a2_bot` | 🟢 실행 중 (12-04 14:57 KST부터) | v1.0.9 | 2026-12-04 14:57 | 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과) |
| 메리츠 SOXL 하이브리드모드 | `meritz_laoer` | 🟢 실행 중 (12-09 15:47 KST부터) | v1.6.6 | 2026-12-09 15:48 | 판79: 암살자 모의 결산 발송 막음 (orig_sniper/assassin_plugin.py, CHANGE |
| 메리츠 적립 | `meritz_dca` | 🟢 실행 중 (12-05 09:03 KST부터) | v1.4.7 | 2026-12-05 09:03 | 판 76: SGOV 매수·체결 알림 6번 방에서 bridge(5번 방)로 이동 + 알림 파일 주기 정리 (m |

## 사무실 상시 서비스

- 7번 비서(브리핑·PC감시) `bot-office-secretary`: 🟢 실행 중 (12-04 14:57 KST부터)
- 5번 팬딩 가격표 `bot-office-fanding`: 🟢 실행 중 (12-02 10:47 KST부터)
- 사무실 터널 `bot-office-tunnel`: ⚪ 꺼짐
- 6번 업데이트 비서 `bot-updater`: 🟢 실행 중 (12-04 14:57 KST부터)
- 실패 상태로 남은 서비스·타이머: `bot-office-assets.service`
- 디스크 사용: 52% (남은 9.9GB)

## 최근 적용 10건

- 2026-12-09 15:48 · 메리츠 SOXL 하이브리드모드 v1.6.6 · assassin_plugin.py · 판79: 암살자 모의 결산 발송 막음 (orig_sniper/assassin_plugin.py, CHANGE
- 2026-12-09 15:48 · 2번 토스 스나이퍼 v1.3.1 · plugin_updater.py, toss_api.py, toss_hook_patch.py, toss_tok · 판79: 암살자 모의 결산 발송 막음 (orig_sniper/assassin_plugin.py, CHANGE
- 2026-12-08 10:03 · 2번 토스 스나이퍼 v1.3.0 · backdata_collector.py, main.py, tg_ui_plugin.py · 1분봉 백데이터 수집기 추가 (토스 스나이퍼 내장, 재사용 가능, 기본 꺼짐)
- 2026-12-07 13:41 · 메리츠 SOXL 하이브리드모드 v1.6.5 · main.py, meritz_api.py · 판 78: 7번 자동환전 8433 고침 (meritz_laoer v2.30.0)
- 2026-12-05 13:49 · 5번 사무실 비서 v2.2.1 · fanding_fetch_server.py, fanding_vr6_server.py, test_fanding · 팬딩 P·VR6 서버 직접 수집기 이식 (INBOX 직접 기록, fanding_fetch_server v1.
- 2026-12-05 13:49 · 5번 사무실 비서 v2.2.0 · fanding_fetch_server.py, fanding_vr6_server.py, test_fanding · 팬딩 P·VR6 서버 직접 수집기 이식 (INBOX 직접 기록, fanding_fetch_server v1.
- 2026-12-05 09:30 · 메리츠 SOXL 하이브리드모드 v1.6.4 · main.py · 판 77: 메리츠 일일결산을 토스 16:00형으로 바꿈 — 16:00 잠정 + 20:00 확정 (바뀐 게 없
- 2026-12-05 09:03 · 메리츠 적립 v1.4.7 · main.py, sgov.py, t_core.py · 판 76: SGOV 매수·체결 알림 6번 방에서 bridge(5번 방)로 이동 + 알림 파일 주기 정리 (m
- 2026-12-04 14:57 · 메리츠 적립 v1.4.6 · main.py, sgov.py, t_core.py, t_ui.py · 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과)
- 2026-12-04 14:57 · 5번 사무실 비서 v2.1.9 · bot_updater.py, office_briefing.py · 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과)

## 대기 중인 업로드 (아직 승인 안 됨)

- 없음

## AI·사람 작업 순서 (요약)

1. 이 파일과 START.md 를 먼저 읽는다. 위 표가 서버의 실제 상태다 (다른 문서의 '현재 상태'보다 우선).
2. 고칠 파일은 **main 의 최신본**을 받아서 고친다 (기억·예전 대화의 파일로 고치지 않는다).
3. 고친 파일은 staging 에 올리고 6. Update 에서 승인한다. 예전 파일로 덮어쓰면 승인 알림에 🚨 경고가 뜬다.
4. 작업 기록은 docs/log/날짜_AI이름_작업.md 새 파일로 남긴다 (공용 문서를 여럿이 고치지 않는다).
