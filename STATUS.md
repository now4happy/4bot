# STATUS — 서버가 자동으로 쓰는 현재 상태

> ⚠️ 이 파일은 업데이트 비서가 자동으로 씁니다. **손으로 고치지 마세요** (고쳐도 다음 기록 때 덮어씀).
> 규칙·설명은 START.md · docs/handoff/ · 작업 기록은 docs/log/ 에 새 파일로.

- 갱신: 2026-12-21 11:44 (KST) · 계기: 업데이트 적용 (staging: 앱 정상 판정용 daily_check 기록 추가 (vNEXT))

## 봇별 현재 상태

| 봇 | 서비스 | 상태 | 버전 | 마지막 적용 | 내용 |
|---|---|---|---|---|---|
| 1번 한투 라오어 | `han4384tubot` | 🟢 실행 중 (12-21 11:43 KST부터) | v1.0.8 | 2026-12-21 11:44 | 앱 정상 판정용 daily_check 기록 추가 (vNEXT) |
| 2번 토스 스나이퍼 | `toss_sniper` | 🟢 실행 중 (12-10 13:02 KST부터) | v1.3.1 | 2026-12-09 15:48 | 판79: 암살자 모의 결산 발송 막음 (orig_sniper/assassin_plugin.py, CHANGE |
| 3번 토스 적립 | `toss_dca` | ⚪ 꺼짐 | - | - | - |
| 4번 빗썸 적립 | `bithumb_bot` | ⚪ 꺼짐 | v4.4.2 | 2026-11-26 15:26 | 판 54 (빗썸 v4.4.2): 자산 상황판을 📡 [빗썸 레이더] 형식으로 바꿈 |
| 5번 사무실 비서 | `bot-office` | ⚪ 꺼짐 | v2.3.8 | 2026-12-21 11:44 | 앱 정상 판정용 daily_check 기록 추가 (vNEXT) |
| 10번 빗썸 A2 켈트너 | `bithumb_a2_bot` | 🟢 실행 중 (12-15 10:15 KST부터) | v1.1.7 | 2026-12-15 10:15 | a2: BTC 수량 허용오차를 ETH 규칙 max(1e-6, 장부 0.1%)으로 통일 (vNEXT) |
| 메리츠 SOXL 하이브리드모드 | `meritz_laoer` | 🟢 실행 중 (12-21 11:44 KST부터) | v1.6.8 | 2026-12-21 11:44 | 앱 정상 판정용 daily_check 기록 추가 (vNEXT) |
| 메리츠 적립(구) | `meritz_dca` | ⚪ 꺼짐 | - | - | - |
| 5번 SGOV | `meritz_sgov` | 🟢 실행 중 (12-21 11:44 KST부터) | v1.5.4 | 2026-12-21 11:44 | 앱 정상 판정용 daily_check 기록 추가 (vNEXT) |

## 사무실 상시 서비스

- 7번 비서(브리핑·PC감시) `bot-office-secretary`: 🟢 실행 중 (12-21 10:12 KST부터)
- 5번 팬딩 가격표 `bot-office-fanding`: 🟢 실행 중 (12-21 11:44 KST부터)
- 사무실 터널 `bot-office-tunnel`: ⚪ 꺼짐
- 6번 업데이트 비서 `bot-updater`: 🟢 실행 중 (12-18 08:08 KST부터)
- 실패 상태로 남은 서비스·타이머: `run-u21070.service`
- 디스크 사용: 67% (남은 6.9GB)

## 최근 적용 10건

- 2026-12-21 11:44 · 메리츠 SOXL 하이브리드모드 v1.6.8 · main.py, meritz_api.py · 앱 정상 판정용 daily_check 기록 추가 (vNEXT)
- 2026-12-21 11:44 · 5번 사무실 비서 v2.3.8 · fanding_daily.py, fanding_trade.py, fanding_vr6.py · 앱 정상 판정용 daily_check 기록 추가 (vNEXT)
- 2026-12-21 11:44 · 5번 SGOV v1.5.4 · bridge.py, main.py, meritz_api.py · 앱 정상 판정용 daily_check 기록 추가 (vNEXT)
- 2026-12-21 11:44 · 1번 한투 라오어 v1.0.8 · kis_order_engine.py · 앱 정상 판정용 daily_check 기록 추가 (vNEXT)
- 2026-12-21 10:32 · 5번 사무실 비서 v2.3.7 · fanding_trade.py, fanding_vr6.py · VR6/P 판독 불일치 시 세번째 AI 검증 다수결 (vNEXT)
- 2026-12-21 10:13 · 5번 사무실 비서 v2.3.6 · fanding_vr6.py, office_briefing.py · VR6 자동환전 테슬라 페이퍼 몫 제외 (vNEXT)
- 2026-12-21 09:36 · 5번 SGOV v1.5.3 · main.py · SGOV 자동환전 8433 환율 재조회 거절 재시도 (vNEXT)
- 2026-12-19 08:28 · 5번 SGOV v1.5.2 · main.py · SGOV 자동환전 실패 시 5번 방 알림 (vNEXT)
- 2026-12-18 10:08 · 메리츠 SOXL 하이브리드모드 v1.6.7 · main.py · 7번 메리츠 v2.30.1: 보조 상태 저장 장애 시 매도 판단 지속 및 주문 차단 알림 구분 (#38)
- 2026-12-17 09:40 · 5번 SGOV v1.5.1 · sgov.py · SGOV 알림 관문 (a)/(b) 통과·걸림 표시 (vNEXT)

## 대기 중인 업로드 (아직 승인 안 됨)

- 없음

## AI·사람 작업 순서 (요약)

1. 이 파일과 START.md 를 먼저 읽는다. 위 표가 서버의 실제 상태다 (다른 문서의 '현재 상태'보다 우선).
2. 고칠 파일은 **main 의 최신본**을 받아서 고친다 (기억·예전 대화의 파일로 고치지 않는다).
3. 고친 파일은 staging 에 올리고 6. Update 에서 승인한다. 예전 파일로 덮어쓰면 승인 알림에 🚨 경고가 뜬다.
4. 작업 기록은 docs/log/날짜_AI이름_작업.md 새 파일로 남긴다 (공용 문서를 여럿이 고치지 않는다).
