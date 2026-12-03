# 10번 빗썸 A2 켈트너 변경 기록

## v1.0.6 · 2026-12-03 14:52 (KST)
- 파일: bithumb_api.py, bot.py, order_machine.py
- 내용: 10번 빗썸 A2 켈트너: ETH 청산 복구 v3.2 1단계 — ETH 주문 경로 v2 이동 (vNEXT)
- 브랜치: staging

## v1.0.5 · 2026-12-03 10:04 (KST)
- 파일: a2_panel.py, bootstrap_rest.py, bot.py, order_machine.py, reconcile.py, shared_krw.py
- 내용: 10번 빗썸 A2 켈트너: ETH 추가 — 한 프로세스에서 BTC·ETH 두 코인 (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-03 (KST)
- 파일: bithumb_api.py, order_machine.py, bot.py
- 내용: ETH 청산 복구 v3.2 1단계 — ETH 주문 경로를 POST /v2/orders로 이동 (client_order_id 조회, 없음 3폴링 확정, 확정 시 halt·수동 확인, 자동 롤백 없음), BTC 주문 경로는 v1 그대로, ETH 실전 스위치 기본 OFF 유지
- 브랜치: staging

## v1.0.4 · 2026-12-02 16:51 (KST)
- 파일: bot.py
- 내용: 10번 빗썸 A2 켈트너: 부트스트랩 조건 수정 — 엔진이 새것이면 부트스트랩
- 브랜치: staging

## v1.0.3 · 2026-12-02 16:43 (KST)
- 파일: bot.py, reconcile.py
- 내용: 10번 빗썸 A2 켈트너: 대조 게이트 수정 — 0원 통화 항목 없음은 0으로, paper state는 실전 새로 시작
- 브랜치: staging

## v1.0.2 · 2026-12-02 16:25 (KST)
- 파일: bot.py
- 내용: 10번 빗썸 A2 켈트너: 수수료 게이트 수정 — chance 수수료 불일치는 경고로 (실제 부과 0.04% 확인)
- 브랜치: staging

# bithumb_a2_bot.service 변경 기록

## v1.0.1 · 2026-12-02 13:46 (KST)
- 파일: a2_panel.py, alerts.py, bithumb_api.py, bootstrap_rest.py, bot.py, broker.py, failsafe.py, feed.py, keltner_live.py, kill_switch.py, order_machine.py, reconcile.py, replay_log.py, state.py, stop_monitor.py, ws_feed.py
- 내용: 10번 빗썸 A2 켈트너 봇 신규 (bithumb_a2_bot.service): 실주문 경로 + 게이트 완화 + REST 부트스트랩
- 브랜치: staging

