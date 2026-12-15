# A2 Keltner Live Bot (paper mode only)

빗썸 BTC/KRW 현물, A2 Keltner 전략의 실시간 봇. 백테스트 엔진 v2.2.0의
로직을 그대로 옮겼다. 규칙을 다시 유도하지 않았다.

## 상태

- 10번 봇 (bithumb_a2_bot.service)으로 staging 중. 실거래는 텔레그램 9. Update 승인 뒤 서버에서만 켠다.
- 기본 모드이자 유일한 모드: paper. 실주문 경로는 존재하지만
  live 게이트 뒤에 있다 (`--live` + live.enabled + API 키, 수수료
  게이트, 깨끗한 시작 게이트, 잔고 대조, 부트스트랩 — VERIFY.md
  10절). 게이트를 통과하지 못하면 live 모드는 시작을 거부한다.
- A2 테스트는 원화 100,000원 + 건드리지 않는 초과분(계좌에 남은
  원화 − 100,000원, 시작할 때 한 번만 기록)이 있는 깨끗한 상태에서
  시작한다 (VERIFY.md 11절). 기존 BTC·ETH 보유분은 2026-12-02에
  서버에서 전량 매도했다 (P·TREE는 그대로). live 모드는 잔고가
  깨끗해야 시작된다.
- 서버 배포는 준비 단계(staging) → 텔레그램 9. Update 승인 →
  서버 적용 순으로 한다. 부트스트랩은 공개 REST에서 약 60일치
  (86,400분)를 가져온다 (config bootstrap.source="rest"). 다 못 받아도
  8,400분 이상이면 시작하고 알림(`bootstrap_short`)을 보낸다.

## 전략 (엔진 v2.2.0과 동일)

- 4시간 봉: KST 01:00/05:00/09:00/13:00/17:00/21:00 경계, 봉 시작 기준.
- EMA35 (`ewm(span=35, adjust=False, min_periods=35)`),
  ATR17 (Wilder, `ewm(alpha=1/17, adjust=False, min_periods=17)`).
- 진입: 봉 마감가 > EMA35 + 2 x ATR17. 다음 1분 봉 시가에 체결.
- 청산: 봉 마감가 < EMA35. 다음 1분 봉 시가에 체결.
- 손절: 진입가 - 2 x ATR17, 매분 봉 저가로 체크, 체결가는 min(시가, 손절가).
  손절은 절대 움직이지 않는다.
- 사이징: 수량 = 자본 x 0.01 / (2 x ATR17), 현금 상한, 1e-8 BTC 절사.
  주문 금액 < 5,000원이면 건너뛰고 로그.
- 1포지션, 롱만, 피라미딩 없음. 수수료 0.04% + 슬리피지 0.05% (회계용).
- 백테스트 성적 (200,000원, 2022-01-01~2026-12-01 09:00 KST):
  MDD -10.71%, 총수익 +199.38%, CAGR 24.99%, 110건 거래, 노출 15.6%.

## 파일

| 파일 | 역할 |
|---|---|
| `keltner_live.py` | 엔진 핵심. 순수 표준 라이브러리. 1분씩 스트리밍, 상태 저장/복원 |
| `feed.py` | 빗썸 공개 REST 1분 봉 (공개 엔드포인트만, API 키 불필요) |
| `state.py` | 원자적 JSON 상태 저장 + JSONL 로그 (fills/trades/events) |
| `broker.py` | `PaperBroker` (엔진과 동일한 체결 회계), `LiveBroker` (생성 거부 — paper 모드에서만 검사한다) |
| `bithumb_api.py` | 빗썸 Private API (4번 봇 b_core.py를 표준 라이브러리로 옮겨 적음: urllib + 직접 JWT HS256 서명). 주문·잔고·시세·주문조회·chance |
| `replay_log.py` | 재생·감사 로그 RL (4번 봇에서 바이트 단위 그대로 복사) |
| `order_machine.py` | 주문 상태 기계 (CREATED→SUBMITTED→PARTIAL→FILLED/CANCELLED/FAILED/UNKNOWN, 중복 주문 금지, 재주문 없음) |
| `reconcile.py` | 로컬 장부 ↔ 거래소 잔고 대조 (코인 수량 max(1e-6, 장부 수량의 0.1%) — BTC·ETH 같음, 원화 max(500원, 0.5%), 기대 원화 = 로컬 현금 + 기록된 초과분) |
| `kill_switch.py` | 플래그 파일 킬 스위치 (신규 진입만 중단, 청산은 계속) |
| `failsafe.py` | 페일세이프 (OK/DEGRADED/HALTED, 주문 실패 시 sticky HALT) |
| `bootstrap_rest.py` | 공개 REST v1 1분 봉 부트스트랩 (약 60일 = 86,400분 목표, 최소 8,400분. config bootstrap.source="rest"일 때, ETH는 항상) |
| `a2_panel.py` | 텔레그램 제어반 (메인·제어·잔고·내역, 전원/킬 스위치/웹소켓 토글) |
| `tests/test_live_broker.py` | live 경로 테스트 68개 (모의 거래소만, 실제 네트워크·키 없음) |
| `bot.py` | 메인 루프. paper만 허용. 부트스트랩/재개/폴링/시그널 종료 |
| `replay.py` | 백테스트 1분 데이터로 리플레이, v2.2.0 결과와 대조 |
| `config.json` | 전략 파라미터 + 동작 설정 |
| `tests/test_a2_live.py` | 단위 테스트 24개 (표준 라이브러리 unittest) |
| `tests/test_fault_injection.py` | 장애 주입·복구 테스트 21개 (재시작·피드 결함·먼지·지연·상태 손상·시그널) |
| `tests/sigterm_driver.py` | 시그널 테스트용 서브프로세스 드라이버 (paper, 피드 스텁) |
| `latency_engine.py` | 손절 인식 지연 시뮬레이션 엔진 (지연 N분, 시뮬레이션 전용) |
| `latency_replay.py` | 지연 0/1/5분 리플레이, 지연 조정 성과표 (`latency_results.json`) |
| `evidence_pack.py` | 증거 팩 생성 (SHA256 표 + 거래별 대조표, `evidence/`) |
| `ws_feed.py` | 빗썸 공개 웹소켓 체결 틱 피드 (재연결 백오프, 잘못된 메시지 격리) |
| `stop_monitor.py` | 실시간 손절 감지. 틱이 고정 손절가를 넘으면 `stop_tick` 이벤트 기록 (주문 없음, 체결 변경 없음) |
| `alerts.py` | 텔레그램 장애 알림. 토큰은 서버 telegram.env에서만 읽고, 미설정이면 events.jsonl에 기록만 한다 |
| `ws_detection_replay.py` | 웹소켓 감지 리드 추정 (바 데이터 추정치, `ws_detection_results.json`) |
| `tests/test_ws_alerts.py` | 웹소켓·모니터·알림 테스트 40개 |
| `tests/test_nomoney_fixes.py` | 2026-12-14 점검 수정 시험 (검증 수정 1회차·1회차 보완 포함. 가짜 API만. 서버 적용 대상이 아니라 staging 브랜치에는 없다) |
| `ws_detection_results.json` | 감지 리드 추정 결과 (손절 39건, 평균 30초/45초) |
| `latency_results.json` | 지연 조정 리플레이 결과 (기계 판독용) |
| `evidence/hashes.csv` | SHA256 표 (79개 파일) |
| `evidence/per_trade_comparison.csv` | 거래별 대조표 110건 (live vs v2.2.0, 전수 일치) |
| `replay_report.json` | 리플레이 결과 (기계 판독용) |
| `VERIFY.md` | 검증 보고서 |

## 실행

환경: 파이썬 3.10 문법만 사용. 봇 자체는 표준 라이브러리만 쓴다.
리플레이/테스트의 pandas 부분은 venv가 필요하다:

```
python3 -m venv /tmp/a2venv
/tmp/a2venv/bin/pip install pandas==3.1.2 pyarrow==26.0.1 pytest websocket-client==1.8.0
```

(` /tmp`는 휘발성이라 venv가 사라지면 위 명령으로 다시 만든다.)

단위 테스트:

```
cd ~/workspace/bithumb-btc-hybrid/a2_live
python3 -m unittest discover -s tests -v
```

리플레이 (약 40초, 2,570,337분):

```
python3 replay.py --out replay_report.json
```

봇 1회 실행 (부트스트랩 + 1회 폴링 후 종료):

```
python3 bot.py --config config.json --once
```

봇 상시 실행 (30초마다 폴링, Ctrl+C로 깔끔히 종료):

```
python3 bot.py --config config.json
```

live 모드 (게이트 전부 통과해야 시작한다 — `--live` +
live.enabled true + API 키 + 수수료 게이트 + 깨끗한 시작 게이트 +
잔고 대조 + 부트스트랩, VERIFY.md 10.3절):

```
python3 bot.py --config config.json --live
```

REST 부트스트랩으로 시작 (config bootstrap.source="rest"):

```
python3 bot.py --config config.json --once
```

## 상태 파일

`state/` 디렉토리 (config의 `state_dir`)에 생긴다:

- `state.json`: 현금, 포지션, 형성 중 4시간 봉, EMA/ATR 값+개수, ready, 마지막 분
- `fills.jsonl`: 체결 기록 (엔진 fills와 동일 형식)
- `trades.jsonl`: 완료된 거래
- `events.jsonl`: 건너뜀/갭/오류 이벤트

봇 시작 시 `state.json`이 있으면 재개하고, 없으면 `config.json`의
`bootstrap_parquet`에서 전체 구간을 리플레이해 워밍업한다
(35개 4시간 봉 = 약 6일 필요. 공개 REST는 최근 200개 1분 봉만 주므로
신규 시작에는 로컬 parquet이 필수다).

## 알려진 제한

- 1분 봉은 분이 닫힌 뒤에야 도착한다. paper 모드에서 손절 체결은 엔진과
  같은 가격으로 계산되지만 REST만 쓰면 약 1분 늦게 알게 된다. 웹소켓
  손절 감지(`ws_feed.py` + `stop_monitor.py`)를 켜면 손절을 평균 45초
  먼저 알게 된다 (바 데이터 추정치, VERIFY.md 9.5절). 체결가 자체는
  그대로 min(시가, 손절가)이다. 웹소켓은 설정에서 기본 꺼져 있다.
- 봉이 닫히는 동안 긴 공백이 생기면, 켈트너는 재진입 차단이 없어 첫 가용
  분에 늦게 체결된다 (엔진과 동일).
- 매도 금액이 5,000원 미만이면 청산이 건너뛰어지고 포지션이 남는다
  (엔진과 동일). 먼지 포지션 처리 정책은 미정이다.
- 텔레그램 알림 틀은 있다 (`alerts.py`). 토큰·채팅 ID는 서버
  telegram.env에서 공급해야 실제 전송이 된다. 지금은 미설정이라
  events.jsonl에 기록만 한다. live 알림 종류는 `feed_stale`,
  `order_failed`, `order_unknown`, `reconcile_mismatch`,
  `kill_switch`, `failsafe_halt`, `live_fee_mismatch`,
  `clean_start_blocked`가 추가됐다 (VERIFY.md 10절).
- live 모드 시작 전에는 거래소 잔고가 깨끗해야 한다 (BTC·ETH
  0, 원화 100,000원 이상). 원화가 100,000원보다 적으면 시작을
  거부하고 알림한다. 초과분은 시작할 때 한 번만 기록하고 봇은
  건드리지 않는다 (VERIFY.md 11절).
- 청산 중 수량 허용오차 (vNEXT 2026-12-14, BTC·ETH 공통): 청산 하나는 시작할 때의
  봇 소유 수량(pending.json `target_qty`)으로 허용오차 max(1e-6, 0.1%)를 정한다.
  끝날 때까지 이 값을 쓰고, 재시작해도 같다. 청산이 끝나면 사라지고, 분할 체결로 커지지 않는다.
  **이 허용오차는 수동 정지만 막는다. 팔 수 있는 잔량을 안 팔게 하지는 않는다.**
  - 팔 수 있는 봇 소유 잔량(가용, 최소 주문 이상)은 예전처럼 나머지 주문으로 판다.
    분할 체결 뒤에도, 잠김이 풀린 뒤에도 같다. 청산 완료 조건 C는 예전 그대로다.
  - 허용오차 안의 잠긴 수량: 수동 정지(`exit_locked_balance`)하지 않고 팔지도 않는다.
    `exit_waiting_locked` 알림을 1번 보내고 풀릴 때까지 기다린다. 풀리면 팔 수 있는 양은
    팔고, 최소 주문 미만이면 청산을 끝낸다.
  - 허용오차 안의 초과 보유(봇 소유가 아닌 코인): 수동 정지(`excess_holding`)하지 않는다.
    장부 수량까지만 판다. 청산을 끝내면서 `exit_residual`로 계좌에 남은 수량을 알린다.
  - 허용오차 안이고 최소 주문 미만인 장부 잔량: 청산을 끝내면서 장부에서 지우고
    `exit_residual`에 그 수량을 적는다.
  - 최소 주문 이상인 봇 소유 잔량이 계좌에 가용으로 없을 때: 예전처럼 청산을 끝내지 않고
    기다리며 장부도 그대로 둔다. `exit_waiting_remainder` 알림을 1번 보낸다.
  - 청산 뒤 계좌에 코인이 1e-6보다 많이 남으면, 다음 잔고 대조가 장부 0 기준(1e-6)으로
    불일치를 잡아 신규 진입을 멈춘다(`reconcile_mismatch`). 재시작해도 시작 대조가 같은
    정지를 다시 건다. 사람이 처리해야 하는데, 처리 방식은 정하지 않았다.
  - 허용오차 밖(예: 0.15%)은 예전 그대로다: `exit_locked_balance`·`excess_holding`
    수동 정지, 잔고 불일치. 최소 주문 미만 잔량은 장부에 남기고 `exit_residual`로 알린다.
  - 경계값 (vNEXT R2): 차이가 정확히 허용오차(예: 0.00203에서 +0.00000203)이면 허용오차
    안으로 본다. 부동소수점 반올림만 무시하고, 그 폭은 허용오차의 1.8e-12 이하다
    (`reconcile.over_tolerance`). 0.1%를 조금이라도 넘으면(예: ×(1+1e-9)) 예전처럼 정지한다.
    장부 대조, 초과 보유, 잠김, 진입 체결 대조, 재시작 대조, 청산 완료 판정이 같은 비교를 쓴다.
  - 최소 주문 판정 (vNEXT R2): 실제로 낼 주문 수량(1e-8 내림)으로 계산하고, 정확히 최소
    주문(예: 0.00004 × 1억2500만 = 5,000원)이면 판다. 청산 완료 판정과 나머지 주문 판정이
    같은 함수(`_below_min_order`)를 쓴다.
  - 청산 뒤 계좌에 1e-6 이하가 남아도(예: 0.0000005) `exit_residual`로 알린다. 이때 다음
    잔고 대조는 통과한다. 남은 양이 0이거나 1e-8 미만의 부동소수점 잡음이면 알림을 보내지 않는다.
  - `exit_residual`, `exit_waiting_locked`, `exit_waiting_remainder`는 다른 알림처럼 `_alert`로
    텔레그램에 간다(설정돼 있을 때, 같은 문구는 1시간에 1번).
- 수수료 사전 게이트(/v1/orders/chance)는 최소 주문 금액(min_total)만
  config min_order와 비교한다. chance의 bid/ask 수수료는 거래소 표준
  요율이라 기록만 하고 비교하지 않는다. 그래서 첫 주문은 수수료 사전
  확인 없이 나가고, 수수료는 체결 뒤 실현 수수료율(설정 대비 ±5%)로
  검사한다. 틀리면 신규 진입만 멈춘다.
- 실주문 체결가·부분 체결·주문 거부는 실전 전까지 미검증이다
  (모의 거래소로만 확인했다). GET /v1/order 상태 조회와
  /v1/orders/chance 게이트는 문서 기준이라 첫 실전 실행 전까지
  미확인이다.
