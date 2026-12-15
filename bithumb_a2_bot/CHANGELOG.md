# 10번 빗썸 A2 켈트너 변경 기록

## v1.1.7 · 2026-12-15 10:15 (KST)
- 파일: alerts.py, bot.py, live_recovery.py, reconcile.py
- 내용: a2: BTC 수량 허용오차를 ETH 규칙 max(1e-6, 장부 0.1%)으로 통일 (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-14 (KST) · BTC 수량 허용오차 통일
- 파일: reconcile.py, live_recovery.py, bot.py, alerts.py, README.md
- 내용: BTC 수량 허용오차를 절대값 1e-6에서 ETH와 같은 max(1e-6, 장부 수량의 0.1%)로 바꿨다 (소유자 승인 2026-12-15 전달분).
  - qty_tolerance_for 한 곳만 바꿨다. owned_tolerance와 bot.py 판정(잔고 대조, 재시작 대조, 늦은 취소 체결, 진입 체결 대조, 실물 없음, 청산 시작·완료, 잠김 수량, 초과 보유, 청산 멈춤 알림, 패널 남은 코인)이 모두 이 값을 따른다.
  - 원화 허용오차, 전략 파라미터, 손절식, 주문 체결 판정(order_machine), 최소 수량 바닥값은 그대로다.
  - 검증 수정 1회차 (같은 vNEXT, 파일: bot.py, alerts.py, README.md)
    - 청산 중 허용오차는 청산을 시작할 때의 봇 소유 수량(pending.json `target_qty`)으로 정한다. 남은 수량이 작아져도 1e-6으로 줄지 않는다. 재시작해도 그대로이고, 청산이 끝나면 사라진다. 분할 체결에서도 커지지 않는다.
    - 잠김 0.075%: 수동 정지(exit_locked_balance)하지 않고 잠긴 수량은 팔지 않는다. `exit_waiting_locked` 알림을 1번 보내고, 풀리면 청산을 끝낸다.
    - 초과 0.075%: 장부 수량까지만 판다. 수동 정지(excess_holding) 없이 청산을 끝내고, `exit_residual`로 계좌에 남은 수량을 알린다.
    - 부족 0.075%: 가진 만큼 팔고 청산을 끝낸다. 장부 잔량은 지우고 그 수량을 `exit_residual`로 알린다. 전에는 "dust left"로 끝나 장부에 설명 없는 잔량이 남았다.
    - 청산 완료 D(잔고 대조)는 차이가 청산 허용오차 안이고 원화가 기존 원화 허용오차 안이면 통과한다.
    - 허용오차 밖(0.15%)은 그대로다: exit_locked_balance·excess_holding 수동 정지, 잔고 불일치, 최소 주문 미만 잔량은 장부에 남김. 남긴 잔량도 `exit_residual`로 알린다.
  - 검증 수정 1b회차 (같은 vNEXT, 파일: bot.py, alerts.py, README.md)
    - 1회차는 청산 시작 수량의 0.1%를 완료 조건 C에도 써서, 팔 수 있는 봇 소유 잔량(예: 0.1 BTC 청산의 5e-5, 최소 주문 이상)을 나머지 주문 없이 완료하고 장부에서 지웠다. 이것을 되돌렸다.
    - C는 2724ef47 그대로다. 팔 수 있는 잔량은 분할 체결 뒤에도, 잠김이 풀린 뒤에도 나머지 주문으로 판다.
    - 청산 시작 수량 기준 허용오차는 잠김·초과 수동 정지 판정, 완료 대조 D, 최소 주문 미만 잔량 정리에만 쓴다.
    - 최소 주문 이상 봇 소유 잔량이 계좌에 가용으로 없으면 예전처럼 청산을 끝내지 않고 기다리며 장부도 그대로 둔다. `exit_waiting_remainder` 알림을 1번 보낸다.
    - 1e-8보다 작은 부동소수 잔차로 `dust_held` 알림이 나가지 않게 했다.
    - ETH도 같은 코드로 같은 동작을 한다.
  - 검증 수정 2회차 (같은 vNEXT, 파일: reconcile.py, live_recovery.py, bot.py, README.md) — 경계값을 부동소수점이 밖으로 밀던 것 3건
    - 최소 주문 판정을 실제 주문 수량(1e-8 내림) 기준으로 바꿨다(`_below_min_order`). 정확히 5,000원인 잔량(0.00004 BTC, 가격 125,000,000원, 부동소수 4999.9999999998원)이 최소 주문 미만으로 지워지던 것을 나머지 주문으로 팔게 했다. 청산 완료 C, dust, 매도 주문 판정, 가용 없음 알림이 같은 함수를 쓴다. 확실히 작은 잔량(예: 4,998.75원)은 그대로 처리한다.
    - 수량 허용오차 비교를 `reconcile.over_tolerance` 하나로 모았다. 정확히 0.1%인 차이(0.00203 대 0.00203203)가 2.0300000000000873e-06으로 계산돼 excess_holding이 나던 것을 막았다. 무시하는 폭은 부동소수점 수준으로 허용오차의 1.8e-12 이하다. 0.1%를 넘는 차이는 그대로 정지한다.
      - 적용한 곳: 잔고 대조, exit_quantity 초과 판정, 잠김, 진입 체결 대조 2곳, 재시작 대조, 청산 완료 dust_ok·D·잔량 정리.
      - 원화 비교는 바꾸지 않았다.
    - 청산 뒤 계좌에 1e-6 이하가 남아도 `exit_residual`로 알린다. 잔량이 0이거나 1e-8 미만 잡음이면 알리지 않는다.

## v1.1.6 · 2026-12-14 21:16 (KST)
- 파일: a2_panel.py, alerts.py, bithumb_api.py, bootstrap_rest.py, bot.py, feed.py, live_recovery.py, order_machine.py
- 내용: a2: 매매로직 점검 수정 (돈 결정 없는 항목, 지피티 검증 2회차 통과) (vNEXT)
- 브랜치: staging

## vNEXT · 2026-12-14 (KST)
- 파일: a2_panel.py, alerts.py, bithumb_api.py, bootstrap_rest.py, bot.py, feed.py, live_recovery.py, order_machine.py, README.md
- 내용: a2 점검 수정 중 돈 결정이 필요 없는 것만 고침.
  - (B1) 실매수를 건너뛴 진입(일시정지·진입 중단·잔고 조회 실패·잔고 불일치)은 pending.json `no_real_entry`에 "실물 없음"으로 남긴다. 그 포지션의 청산 신호는 백필·실매도·EXIT_PENDING 없이 넘기고 알림 1회를 보낸다. 실보유·진입 대기·열린 진입 주문이 하나라도 있으면 기존 청산 경로를 그대로 탄다.
  - (B2) 진입 주문이 CANCELLED여도 filled_qty>0이면 체결로 처리한다. 기존 수량 검증은 그대로 적용한다.
  - (B3) 주문 POST가 HTTP 5xx, 빈 본문, 파싱 실패로 끝나면 FAILED가 아니라 UNKNOWN으로 두고 기존 조회·의도 대조로 푼다. 재주문은 없다.
  - (A4) 끝나지 않은 분봉(시작+1분 > 현재 KST)은 버리고 다음 폴링에서 받는다. 부트스트랩도 같다.
  - (A8) REST 분봉 URL의 코인 표기가 코인과 다르면 그 코인 시작을 거부한다. coins.ETH.feed.url이 없으면 ETH URL을 만들어 쓴다.
  - (A5) REST 부트스트랩 목표를 9,000분에서 약 60일(86,400분)로 늘렸다. 8,400분 이상이면 다 못 받아도 시작하고 `bootstrap_short` 알림을 보낸다.
  - (B7) 패널에 실장부 진입 차단 사유(매수 결과 확인 중, 매도 진행 중, 누적 차이), 청산 멈춤, 실제 보유(봇 장부), 실물 없음 포지션을 표시한다.
  - (B8) 알림 개선
    - 같은 알림은 1시간에 1번만 보내고, 생략한 횟수는 다음 알림에 붙인다.
    - 수동 확인은 전용 종류 `manual_hold`로 보낸다.
    - 진입을 건너뛰면 `entry_skipped` 알림을 보낸다.
    - 재시작 뒤 새로 생긴 이상 기록도 알린다 (알린 서명은 pending.json에 저장).
    - 진입 확정 `entry_filled`, 청산 완료 `exit_completed` 알림을 보낸다.
  - (B10) 코인이 하나여도 poll_isolated를 쓴다. 피드 행 파싱 예외는 FeedError로 바꾼다.
  - (A11) 수수료 게이트 문서를 실제 동작에 맞췄다.
  - (A12) 시작 로그에 전략 파라미터 값을 찍는다. 값은 바꾸지 않았다.
  - 검증 수정 1회차 (같은 vNEXT)
    - (B1) "실물 없음" 표식은 state.json이 그 포지션 없이 저장된 뒤에만 지운다. 청산 처리 뒤 저장 전에 재시작해도 백필·실매도가 없다. 진입 대기가 있으면 표식을 남기지 않는다.
    - (A4) 끝난 분봉 판단은 요청 보내기 전 시각을 기준으로 한다 (부트스트랩·실시간 피드 둘 다). 응답이 늦어도 진행 중 분봉을 받지 않는다.
    - (B2) 늦게 확인된 CANCELLED 진입의 체결량이 기존 허용오차 밖이면 ENTRY_PENDING을 풀지 않고 `entry_ledger_mismatch` 수동 확인으로 남긴다. 허용오차 값은 그대로다.
    - (B7) 패널 표시를 실제 매도 동작에 맞췄다. 매도 동작은 바꾸지 않았다.
      - "청산 멈춤"은 코드가 실제로 새 매도를 내지 않는 상태에서만 보인다. 사유 이름이 아니라 실제 상태로 판단한다: 청산 주문이 FAILED·NOT_FOUND(거절 포함), 청산 주문 3회 상한, 청산 주문 기록 손상, 청산 신호 때 장부 수량 0.
      - 그 밖의 청산 수동 사유(잠김, 중복 열린 주문, 저장 동결, 조회 한도, 의도 불일치·모호, 잔고 조회 실패, 의도 저장 실패, 초과 보유)는 "수동 확인 필요, 원인이 풀리면 매도"로 보인다. 원인이 풀리면 예전처럼 판다.
      - 실제 멈춤인데 봇 코인이 남아 있으면 `exit_stopped_holding` 알림을 보낸다. 같은 알림은 1시간 간격으로 다시 간다.
      - 진입만 막힌 상태의 손절·청산은 그대로 나간다.
    - (B3) 주문 응답이 200인데 주문 번호가 없거나, 4xx인데 오류 객체가 없으면 FAILED가 아니라 UNKNOWN으로 둔다. 재주문은 없다. 오류 이름·메시지가 있는 4xx는 FAILED 그대로다.
  - 검증 수정 2회차 (같은 vNEXT)
    - (B1) "실물 없음" 표식을 하나만 두지 않고 포지션마다 남긴다(pending.json `no_real_entries`). 새 건너뜀이 옛 표식을 덮어쓰지 않는다. state.json 저장이 실패하고 재시작해 같은 분봉을 다시 읽어도, 실물 없는 포지션의 청산은 백필·실매도를 내지 않는다.
    - 표식 정리는 state.json 저장이 성공한 뒤에만 한다. 저장된 엔진이 다시 청산할 수 있는 표식(현재 포지션, 저장된 마지막 분봉보다 뒤의 포지션)은 남긴다. 그래서 저장이 끝나면 표식은 많아야 현재 포지션 1개라 개수 상한을 두지 않았다.
    - 실제 진입(commit_entry)은 그 포지션의 표식만 지운다. 옛 단일 표식(`no_real_entry`)도 읽고, 최신 표식으로 같이 적어 둔다.
  - 전략 파라미터·허용오차·손절 방식은 바꾸지 않았다. (vNEXT)
- 브랜치: staging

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

