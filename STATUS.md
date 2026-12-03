# STATUS — 서버가 자동으로 쓰는 현재 상태

> ⚠️ 이 파일은 업데이트 비서가 자동으로 씁니다. **손으로 고치지 마세요** (고쳐도 다음 기록 때 덮어씀).
> 규칙·설명은 START.md · docs/handoff/ · 작업 기록은 docs/log/ 에 새 파일로.

- 갱신: 2026-12-03 21:53 (KST) · 계기: 업데이트 적용 (staging: 10번 빗썸 A2 켈트너: 수수료 게이트 v3 + 세라핀 지적 수정 (vNEXT))

## 봇별 현재 상태

| 봇 | 서비스 | 상태 | 버전 | 마지막 적용 | 내용 |
|---|---|---|---|---|---|
| 1번 한투 라오어 | `han4384tubot` | 🟢 실행 중 (12-02 08:16 KST부터) | v1.0.7 | 2026-12-02 08:16 | 1번 한투 V14 매수 지정가 상한 (SOXL 6008 체결 0건 수정) |
| 2번 토스 스나이퍼 | `toss_sniper` | 🟢 실행 중 (12-03 12:41 KST부터) | v1.2.9 | 2026-12-03 12:17 | toss_sniper: staging에서 배포 불가 3개 파일 제외 (.gitignore, API.txt,  |
| 3번 토스 적립 | `toss_dca` | ⚪ 꺼짐 | - | - | - |
| 4번 빗썸 적립 | `bithumb_bot` | ⚪ 꺼짐 | v4.4.2 | 2026-11-26 15:26 | 판 54 (빗썸 v4.4.2): 자산 상황판을 📡 [빗썸 레이더] 형식으로 바꿈 |
| 5번 사무실 비서 | `bot-office` | ⚪ 꺼짐 | v2.1.8 | 2026-12-02 13:46 | 10번 빗썸 A2 켈트너 봇 신규 (bithumb_a2_bot.service): 실주문 경로 + 게이트 완화 |
| 10번 빗썸 A2 켈트너 | `bithumb_a2_bot` | 🟢 실행 중 (12-03 21:53 KST부터) | v1.0.8 | 2026-12-03 21:53 | 10번 빗썸 A2 켈트너: 수수료 게이트 v3 + 세라핀 지적 수정 (vNEXT) |
| 메리츠 SOXL 하이브리드모드 | `meritz_laoer` | 🟢 실행 중 (12-02 10:47 KST부터) | v1.6.3 | 2026-12-02 10:48 | 판 74: 토큰 EGW00121 고침 (7번 v2.26.0 · 6번 v1.3.6 · 공용 v1.6.4) |
| 메리츠 적립 | `meritz_dca` | 🟢 실행 중 (12-02 10:46 KST부터) | v1.4.5 | 2026-12-02 10:48 | 판 74: 토큰 EGW00121 고침 (7번 v2.26.0 · 6번 v1.3.6 · 공용 v1.6.4) |

## 사무실 상시 서비스

- 7번 비서(브리핑·PC감시) `bot-office-secretary`: 🟢 실행 중 (12-02 10:47 KST부터)
- 5번 팬딩 가격표 `bot-office-fanding`: 🟢 실행 중 (12-02 10:47 KST부터)
- 사무실 터널 `bot-office-tunnel`: ⚪ 꺼짐
- 6번 업데이트 비서 `bot-updater`: 🟢 실행 중 (12-02 13:46 KST부터)
- 실패 상태로 남은 서비스·타이머: `bot-office-assets.service`
- 디스크 사용: 48% (남은 10.7GB)

## 최근 적용 10건

- 2026-12-03 21:53 · 10번 빗썸 A2 켈트너 v1.0.8 · bot.py, keltner_live.py, live_recovery.py, numeric_guard.py, · 10번 빗썸 A2 켈트너: 수수료 게이트 v3 + 세라핀 지적 수정 (vNEXT)
- 2026-12-03 15:52 · 10번 빗썸 A2 켈트너 v1.0.7 · bot.py, live_recovery.py, order_machine.py · 10번 빗썸 A2 켈트너: ETH 청산 복구 v3.2 DUST 우회 수정 (vNEXT)
- 2026-12-03 14:52 · 10번 빗썸 A2 켈트너 v1.0.6 · bithumb_api.py, bot.py, order_machine.py · 10번 빗썸 A2 켈트너: ETH 청산 복구 v3.2 1단계 — ETH 주문 경로 v2 이동 (vNEXT)
- 2026-12-03 12:17 · 2번 토스 스나이퍼 v1.2.9 · assassin_plugin.py, barbell_plugin.py, defense_plugin.py, ma · toss_sniper: staging에서 배포 불가 3개 파일 제외 (.gitignore, API.txt, 
- 2026-12-03 10:04 · 10번 빗썸 A2 켈트너 v1.0.5 · a2_panel.py, bootstrap_rest.py, bot.py, order_machine.py, re · 10번 빗썸 A2 켈트너: ETH 추가 — 한 프로세스에서 BTC·ETH 두 코인 (vNEXT)
- 2026-12-02 16:51 · 10번 빗썸 A2 켈트너 v1.0.4 · bot.py · 10번 빗썸 A2 켈트너: 부트스트랩 조건 수정 — 엔진이 새것이면 부트스트랩
- 2026-12-02 16:43 · 10번 빗썸 A2 켈트너 v1.0.3 · bot.py, reconcile.py · 10번 빗썸 A2 켈트너: 대조 게이트 수정 — 0원 통화 항목 없음은 0으로, paper state는 실전
- 2026-12-02 16:25 · 10번 빗썸 A2 켈트너 v1.0.2 · bot.py · 10번 빗썸 A2 켈트너: 수수료 게이트 수정 — chance 수수료 불일치는 경고로 (실제 부과 0.04%
- 2026-12-02 13:46 · 5번 사무실 비서 v2.1.8 · bot_updater.py · 10번 빗썸 A2 켈트너 봇 신규 (bithumb_a2_bot.service): 실주문 경로 + 게이트 완화
- 2026-12-02 13:46 · 10번 빗썸 A2 켈트너 v1.0.1 · a2_panel.py, alerts.py, bithumb_api.py, bootstrap_rest.py, b · 10번 빗썸 A2 켈트너 봇 신규 (bithumb_a2_bot.service): 실주문 경로 + 게이트 완화

## 대기 중인 업로드 (아직 승인 안 됨)

- `captures/p-verify`: p-verify/05_correction_20261129.md, p-verify/14_k_pattern_analysis.md, p-verify/15_output_v16.txt, p-verify/15_verify_k_pattern.py, p-verify/16_test_k_pattern.py, p-verify/18_output.txt 외

## AI·사람 작업 순서 (요약)

1. 이 파일과 START.md 를 먼저 읽는다. 위 표가 서버의 실제 상태다 (다른 문서의 '현재 상태'보다 우선).
2. 고칠 파일은 **main 의 최신본**을 받아서 고친다 (기억·예전 대화의 파일로 고치지 않는다).
3. 고친 파일은 staging 에 올리고 6. Update 에서 승인한다. 예전 파일로 덮어쓰면 승인 알림에 🚨 경고가 뜬다.
4. 작업 기록은 docs/log/날짜_AI이름_작업.md 새 파일로 남긴다 (공용 문서를 여럿이 고치지 않는다).
