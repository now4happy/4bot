# STATUS — 서버가 자동으로 쓰는 현재 상태

> ⚠️ 이 파일은 업데이트 비서가 자동으로 씁니다. **손으로 고치지 마세요** (고쳐도 다음 기록 때 덮어씀).
> 규칙·설명은 START.md · docs/handoff/ · 작업 기록은 docs/log/ 에 새 파일로.

- 갱신: 2026-12-15 12:28 (KST) · 계기: 업데이트 적용 (staging: briefing: 한투 보유를 주문가능 원금으로, 필요액에 수수료 버퍼 반영 (vNEXT))

## 봇별 현재 상태

| 봇 | 서비스 | 상태 | 버전 | 마지막 적용 | 내용 |
|---|---|---|---|---|---|
| 1번 한투 라오어 | `han4384tubot` | 🟢 실행 중 (12-10 13:02 KST부터) | v1.0.7 | 2026-12-02 08:16 | 1번 한투 V14 매수 지정가 상한 (SOXL 6008 체결 0건 수정) |
| 2번 토스 스나이퍼 | `toss_sniper` | 🟢 실행 중 (12-10 13:02 KST부터) | v1.3.1 | 2026-12-09 15:48 | 판79: 암살자 모의 결산 발송 막음 (orig_sniper/assassin_plugin.py, CHANGE |
| 3번 토스 적립 | `toss_dca` | ⚪ 꺼짐 | - | - | - |
| 4번 빗썸 적립 | `bithumb_bot` | ⚪ 꺼짐 | v4.4.2 | 2026-11-26 15:26 | 판 54 (빗썸 v4.4.2): 자산 상황판을 📡 [빗썸 레이더] 형식으로 바꿈 |
| 5번 사무실 비서 | `bot-office` | ⚪ 꺼짐 | v2.3.3 | 2026-12-15 12:28 | briefing: 한투 보유를 주문가능 원금으로, 필요액에 수수료 버퍼 반영 (vNEXT) |
| 10번 빗썸 A2 켈트너 | `bithumb_a2_bot` | 🟢 실행 중 (12-15 10:15 KST부터) | v1.1.7 | 2026-12-15 10:15 | a2: BTC 수량 허용오차를 ETH 규칙 max(1e-6, 장부 0.1%)으로 통일 (vNEXT) |
| 메리츠 SOXL 하이브리드모드 | `meritz_laoer` | 🟢 실행 중 (12-10 13:02 KST부터) | v1.6.6 | 2026-12-09 15:48 | 판79: 암살자 모의 결산 발송 막음 (orig_sniper/assassin_plugin.py, CHANGE |
| 메리츠 적립(구) | `meritz_dca` | ⚪ 꺼짐 | - | - | - |
| 5번 SGOV | `meritz_sgov` | 🟢 실행 중 (12-14 10:42 KST부터) | v1.4.9 | 2026-12-14 10:40 | 브리핑 부족 2차 보완: 3099 실제 거절 근거, need_table 함께 배포 |

## 사무실 상시 서비스

- 7번 비서(브리핑·PC감시) `bot-office-secretary`: 🟢 실행 중 (12-15 12:28 KST부터)
- 5번 팬딩 가격표 `bot-office-fanding`: 🟢 실행 중 (12-13 09:10 KST부터)
- 사무실 터널 `bot-office-tunnel`: ⚪ 꺼짐
- 6번 업데이트 비서 `bot-updater`: 🟢 실행 중 (12-14 10:40 KST부터)
- 실패 상태로 남은 서비스·타이머: 없음
- 디스크 사용: 76% (남은 4.9GB)

## 최근 적용 10건

- 2026-12-15 12:28 · 5번 사무실 비서 v2.3.3 · office_briefing.py, test_hantu_orderable.py, test_need_krw.p · briefing: 한투 보유를 주문가능 원금으로, 필요액에 수수료 버퍼 반영 (vNEXT)
- 2026-12-15 10:15 · 10번 빗썸 A2 켈트너 v1.1.7 · alerts.py, bot.py, live_recovery.py, reconcile.py · a2: BTC 수량 허용오차를 ETH 규칙 max(1e-6, 장부 0.1%)으로 통일 (vNEXT)
- 2026-12-14 21:16 · 10번 빗썸 A2 켈트너 v1.1.6 · a2_panel.py, alerts.py, bithumb_api.py, bootstrap_rest.py, b · a2: 매매로직 점검 수정 (돈 결정 없는 항목, 지피티 검증 2회차 통과) (vNEXT)
- 2026-12-14 12:32 · 5번 사무실 비서 v2.3.2 · office_briefing.py, test_need_krw.py · 브리핑 부족 계산 수정: 한투 필요액 고정 + 원화 반영 (vNEXT)
- 2026-12-14 11:06 · 5번 사무실 비서 v2.3.1 · office_briefing.py, office_secretary.py, test_cash_alarm.py · 사무실 vNEXT: 현금 알람 평일 04:00 점검·10:00 발송
- 2026-12-14 10:59 · 5번 사무실 비서 v2.3.0 · office_briefing.py, office_secretary.py, test_cash_alarm.py · 사무실 vNEXT: 현금 알람 점검 09:10~14:30 하루 5번
- 2026-12-14 10:55 · 5번 사무실 비서 v2.2.9 · office_briefing.py, office_secretary.py, test_cash_alarm.py · 사무실 vNEXT: 현금 알람 하루 5번 점검·텔레그램 끄기 버튼
- 2026-12-14 10:40 · 5번 사무실 비서 v2.2.8 · bot_updater.py, collect_inventory.py, office_briefing.py, te · 브리핑 부족 2차 보완: 3099 실제 거절 근거, need_table 함께 배포
- 2026-12-14 10:40 · 5번 SGOV v1.4.9 · main.py, meritz_api.py, sgov_service.py, t_core.py · 브리핑 부족 2차 보완: 3099 실제 거절 근거, need_table 함께 배포
- 2026-12-14 10:09 · 5번 사무실 비서 v2.2.7 · live_board.py, office_briefing.py, test_tsla_need.py · 사무실 vNEXT: 시세 서비스 시트 행 이동 대응 (토스 행 의미 변경 포함)

## 대기 중인 업로드 (아직 승인 안 됨)

- 없음

## AI·사람 작업 순서 (요약)

1. 이 파일과 START.md 를 먼저 읽는다. 위 표가 서버의 실제 상태다 (다른 문서의 '현재 상태'보다 우선).
2. 고칠 파일은 **main 의 최신본**을 받아서 고친다 (기억·예전 대화의 파일로 고치지 않는다).
3. 고친 파일은 staging 에 올리고 6. Update 에서 승인한다. 예전 파일로 덮어쓰면 승인 알림에 🚨 경고가 뜬다.
4. 작업 기록은 docs/log/날짜_AI이름_작업.md 새 파일로 남긴다 (공용 문서를 여럿이 고치지 않는다).
