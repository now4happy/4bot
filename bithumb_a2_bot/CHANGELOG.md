# 10번 빗썸 A2 켈트너 변경 기록

## v1.1.5 · 2026-12-13 14:58 (KST)
- 파일: a2_panel.py, alerts.py, bithumb_api.py, bot.py, live_recovery.py, order_machine.py, shared_krw.py, state.py
- 내용: a2: state 없는 주문 기록 시 진입 차단·청산 의도 선저장·손상 기록 격리 (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-13 (KST)
- 파일: a2_panel.py, alerts.py, bithumb_api.py, bot.py, live_recovery.py, order_machine.py, shared_krw.py, state.py
- 내용: orders.json·OrderMachine에 state 누락·None·비문자열·미정의 값·비dict 등 정상 상태(OPEN_STATES·TERMINAL_STATES) 밖의 주문 기록이 있을 때 `open_orders`/`has_open`/`place`가 조용히 건너뛰어 중복 진입을 허용하지 않도록 차단. 이상 기록 감지 시 수동 확인 플래그(`order_state_unknown`)·`live_halted`로 신규 진입 및 ETH 신규 배분만 막고 청산(매도)은 계속 허용하며, 손상 기록은 자동 삭제·수정 없이 보존하고 원인 파일(`orders.json`/`exit_intents.json`/`orders.json+exit_intents.json`)과 식별자 앞 8자를 구분한 한국어 알림(`order_state_unknown`)을 상태 전이당 1회 전송. 청산 주문은 거래소 API 호출 전 `pre_persist`로 `CREATED` 의도 기록을 `fsync`+디렉터리 `fsync`까지 선저장해 반환 전 강제 종료·응답 불명(`exchange_uuid` 미수신) 재시작 시 `get_orders`/`get_order_by_client_id` 후보 대조(0건·복수 후보 시 추가 매도 금지·수동 확인)로 중복 매도를 방지. `orders.json` 파손 시 정상 사이드카 `exit_intents.json`에만 청산 주문을 보존(`orders.json` 복구 시 완전·유효 기록만 병합 후 정리)하고, `exit_intents.json` 자체 손상 시 `_exit_intents_corrupt`로 삭제·덮어쓰기를 동결(`sidecar_corrupt_records` 격리, `orders.json` 복합 손상 동시 보존·양쪽 동결 시 해당 코인의 신규 청산 주문 차단). 저장 실패(`OSError` 등)를 무시하지 않고 `order_save_failed` 알림·수동 확인·진입 차단·패널 표시로 노출하며, `_drive_exit` 무효 `state` 가드는 해당 코인·주문으로만 한정해 타 코인 정상 청산은 계속 실행되고 `filled_qty` 없는 옛 `FILLED` 기록은 진입을 막지 않음 (vNEXT)
- 브랜치: staging

## v1.1.4 · 2026-12-13 12:38 (KST)
- 파일: bot.py, order_machine.py
- 내용: a2: 옛 주문 기록에서 복구 단계가 죽지 않게 방어 (수수료 게이트 판정 가림 수정)
- 브랜치: staging

## vNEXT · 2026-12-13 (KST)
- 파일: bot.py, order_machine.py
- 내용: orders.json에 filled_qty·state·kind 등이 누락되거나 비숫자 값인 옛 주문·손상된 기록이 남아 있을 때 `_settle_shared`, `_resolve_pending`, `_load_orders`, `OrderMachine.open_orders`/`poll_all`이 `KeyError`/`TypeError`/`ValueError`로 중단되거나 후속 정상 주문의 `_checked_fee_orders` 등록이 끊기지 않도록 방어. 옛 기록은 정산·미체결 목록에서 건너뛰고 정상 기록·진행 중인 `entry_pending` 판정 동작은 그대로 유지 (vNEXT)
- 브랜치: staging

## v1.1.3 · 2026-12-12 17:21 (KST)
- 파일: bot.py
- 내용: 10번 빗썸 A2 켈트너: 시드 변경 후 재시작 시 실전 상태 오인 수정 (vNEXT)
- 브랜치: staging

## v1.1.2 · 2026-12-12 17:12 (KST)
- 파일: a2_panel.py, alerts.py, bot.py
- 내용: 10번 빗썸 A2 켈트너: 하단 키보드 제거 + 잔고 조회 실패 자동 복구 (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-12 (KST)
- 파일: bot.py
- 내용: 시드 변경 후 재시작하면 실전 상태를 모의 상태로 오인해 BTC는 시드가 설정값으로 돌아가고 ETH는 실행 거부되던 문제 수정. 상태 파일에 실전 표시를 남기고, 표시가 없는 옛 상태는 장부 배정액과 자본이 같으면 실전으로 인정 (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-12 (KST)
- 파일: a2_panel.py, alerts.py, bot.py
- 내용: 채팅 아래 키보드 제거(메시지 아래 버튼만 메뉴, 코인 화면에 상황판·상대 코인 이동 버튼 추가). 잔고 조회 실패(accounts_unavailable)를 잔고 불일치와 분리: 조회 실패는 신규 진입만 잠시 멈추고 복구되면 자동 재개+복구 알림, 진짜 불일치만 중단 유지 (vNEXT)
- 브랜치: staging

## v1.1.1 · 2026-12-12 08:12 (KST)
- 파일: a2_panel.py, bot.py
- 내용: 10번 빗썸 A2 켈트너: 기준 가격에 현재가와의 차이 표시 (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-12 (KST)
- 파일: bot.py, a2_panel.py
- 내용: 재시작 직후 상황판에 매수·매도 기준 가격이 안 보이던 문제 수정. last_bar는 상태 파일에 저장되지 않아 다음 4시간 봉 마감까지 비어 있었음. 복원된 EMA·ATR 값으로 기준 가격을 계산하게 함. 기준 가격 옆에 현재가와의 차이(금액·%)도 표시 (vNEXT)
- 브랜치: staging

## v1.1.0 · 2026-12-12 06:07 (KST)
- 파일: a2_panel.py, alerts.py, bot.py, shared_krw.py
- 내용: 10번 빗썸 A2 켈트너: 패널 개편 + 시드 변경 + 알림 한국어 정리 (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-12 (KST)
- 파일: a2_panel.py, alerts.py, bot.py, shared_krw.py
- 내용: 텔레그램 패널 개편 (상황판에 코인별 매수·매도 기준 가격, 코인 선택 중간 화면 제거, 옛 키보드 라벨 직접 연결, 시드 변경 기능, 일시정지 하나로 통합) + 알림 메시지 한국어 정리. 시드 변경은 다음 폴에서 장부·엔진·대조가 함께 움직이게 적용하고, 대조는 장부 pool을 단일 기준으로 읽음 (vNEXT)
- 브랜치: staging

## v1.0.9 · 2026-12-04 14:57 (KST)
- 파일: bot.py, order_machine.py, shared_krw.py
- 내용: 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과)
- 브랜치: staging

## v1.0.8 · 2026-12-03 21:53 (KST)
- 파일: bot.py, keltner_live.py, live_recovery.py, numeric_guard.py, reconcile.py, shared_krw.py
- 내용: 10번 빗썸 A2 켈트너: 수수료 게이트 v3 + 세라핀 지적 수정 (vNEXT)
- 브랜치: staging

## v1.0.7 · 2026-12-03 15:52 (KST)
- 파일: bot.py, live_recovery.py, order_machine.py
- 내용: 10번 빗썸 A2 켈트너: ETH 청산 복구 v3.2 DUST 우회 수정 (vNEXT)
- 브랜치: staging

## v1.0.6 · 2026-12-03 14:52 (KST)
- 파일: bithumb_api.py, bot.py, order_machine.py
- 내용: 10번 빗썸 A2 켈트너: ETH 청산 복구 v3.2 1단계 — ETH 주문 경로 v2 이동 (vNEXT)
- 브랜치: staging

## v1.0.5 · 2026-12-03 10:04 (KST)
- 파일: a2_panel.py, bootstrap_rest.py, bot.py, order_machine.py, reconcile.py, shared_krw.py
- 내용: 10번 빗썸 A2 켈트너: ETH 추가 — 한 프로세스에서 BTC·ETH 두 코인 (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-03 (KST)
- 파일: bot.py, keltner_live.py, live_recovery.py, numeric_guard.py, reconcile.py, shared_krw.py
- 내용: 수수료 게이트 v3 — 실현 수수료율 검증(설정 0.0004 대비 상대 허용오차 5%), 교차 코인 격리, 포지션 판정(거래소 잔고·미종결 주문 대조), 주문별 실현율 검사, 독립 알림 + 세라핀 지적 수정(BTC 불확실·불일치·halt 시 ETH 배분 거부, 유한수 검사, 같은 수량 정정 장부 반영, 복구·체결 예외 시 감시 유지, locked 잔고 배분 거부) + live 절 없는 paper 설정 검사 건너뜀, ETH 실전 스위치 기본 OFF 유지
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

