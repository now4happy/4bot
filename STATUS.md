# STATUS — 서버가 자동으로 쓰는 현재 상태

> ⚠️ 이 파일은 업데이트 비서가 자동으로 씁니다. **손으로 고치지 마세요** (고쳐도 다음 기록 때 덮어씀).
> 규칙·설명은 START.md · docs/handoff/ · 작업 기록은 docs/log/ 에 새 파일로.

- 갱신: 2026-12-02 09:52 (KST) · 계기: 업데이트 적용 (staging: 판 75: meritz_dca_bot v1.4.4 역자동환전(달러→원화) 추가)

## 봇별 현재 상태

| 봇 | 서비스 | 상태 | 버전 | 마지막 적용 | 내용 |
|---|---|---|---|---|---|
| 1번 한투 라오어 | `han4384tubot` | 🟢 실행 중 (12-02 08:16 KST부터) | v1.0.7 | 2026-12-02 08:16 | 1번 한투 V14 매수 지정가 상한 (SOXL 6008 체결 0건 수정) |
| 2번 토스 스나이퍼 | `toss_sniper` | ⚪ 꺼짐 | v1.2.8 | 2026-11-18 19:45 | toss: 공유 토큰 복원 (a) + 동기화 뒤 훅 자동 재적용 Q5 (방 room2-toss-sniper) |
| 3번 토스 적립 | `toss_dca` | ⚪ 꺼짐 | - | - | - |
| 4번 빗썸 적립 | `bithumb_bot` | 🟢 실행 중 (11-26 15:25 KST부터) | v4.4.2 | 2026-11-26 15:26 | 판 54 (빗썸 v4.4.2): 자산 상황판을 📡 [빗썸 레이더] 형식으로 바꿈 |
| 5번 사무실 비서 | `bot-office` | ⚪ 꺼짐 | v2.1.6 | 2026-12-01 07:45 | 판 69: POST EGW 거절 때 오래된 캐시 토큰 갱신 (클로드 1번 검증 지적) |
| 메리츠 SOXL 하이브리드모드 | `meritz_laoer` | 🟢 실행 중 (12-01 10:56 KST부터) | v1.6.2 | 2026-12-01 10:57 | 판 73: 버킷 시드·F 완성 기준 금액 분리, 재제출 (meritz_laoer v2.28.0, CHANGE |
| 메리츠 적립 | `meritz_dca` | 🟢 실행 중 (12-02 09:51 KST부터) | v1.4.4 | 2026-12-02 09:52 | 판 75: meritz_dca_bot v1.4.4 역자동환전(달러→원화) 추가 |

## 사무실 상시 서비스

- 7번 비서(브리핑·PC감시) `bot-office-secretary`: 🟢 실행 중 (12-01 07:44 KST부터)
- 5번 팬딩 가격표 `bot-office-fanding`: 🟢 실행 중 (12-01 07:45 KST부터)
- 사무실 터널 `bot-office-tunnel`: ⚪ 꺼짐
- 6번 업데이트 비서 `bot-updater`: 🟢 실행 중 (11-24 09:12 KST부터)
- 실패 상태로 남은 서비스·타이머: `bot-office-assets.service`, `live-board.service`
- 디스크 사용: 46% (남은 11.1GB)

## 최근 적용 10건

- 2026-12-02 09:52 · 메리츠 적립 v1.4.4 · main.py, t_core.py, t_ui.py · 판 75: meritz_dca_bot v1.4.4 역자동환전(달러→원화) 추가
- 2026-12-02 09:35 · 메리츠 적립 v1.4.4 · meritz_dca_bot/main.py, t_core.py, t_ui.py, CHANGELOG.md, te · 판 75: 역자동환전(달러→원화) 추가 — settings.json auto_rfx {on, at, max_
- 2026-12-02 08:16 · 1번 한투 라오어 v1.0.7 · strategy_v14.py · 1번 한투 V14 매수 지정가 상한 (SOXL 6008 체결 0건 수정)
- 2026-12-01 10:57 · 메리츠 SOXL 하이브리드모드 v1.6.2 · main.py, seed_adjust.py, sniper_mode.py, tg_menu.py, tower_s · 판 73: 버킷 시드·F 완성 기준 금액 분리, 재제출 (meritz_laoer v2.28.0, CHANGE
- 2026-12-01 09:30 · 메리츠 SOXL 하이브리드모드 v1.6.1 · main.py · 판 72: 역환전 확정 거절(3099) 5분 뒤 재시도 (meritz_laoer v2.27.0)
- 2026-12-01 08:08 · 메리츠 적립 v1.4.3 · main.py · 판 70: 매도 실패 알림 구멍 메움 — 6번 익절 거절·분할매도 실패 즉시 알림, 7번 틱 조회 실패 알림
- 2026-12-01 08:08 · 메리츠 SOXL 하이브리드모드 v1.6.0 · main.py · 판 70: 매도 실패 알림 구멍 메움 — 6번 익절 거절·분할매도 실패 즉시 알림, 7번 틱 조회 실패 알림
- 2026-12-01 07:58 · 메리츠 적립 v1.4.3 · meritz_dca_bot/main.py · 판 70 (v1.4.0): 익절 definite 거절과 분할매도 실패(거절·불확실 전부)에도 즉시 알림을 보
- 2026-12-01 07:58 · 메리츠 SOXL 하이브리드모드 v1.5.10 · meritz_laoer/main.py · 판 70 (v2.23.0): 틱이 매도 판단 전에 죽으면 핸들러 알림에 어느 조회가 실패했는지 문맥을 붙임 
- 2026-12-01 07:45 · 메리츠 적립 v1.4.2 · meritz_api.py, sgov.py · 판 69: POST EGW 거절 때 오래된 캐시 토큰 갱신 (클로드 1번 검증 지적)

## 대기 중인 업로드 (아직 승인 안 됨)

- `captures/p-verify`: p-verify/05_correction_20261129.md, p-verify/14_k_pattern_analysis.md, p-verify/15_output_v16.txt, p-verify/15_verify_k_pattern.py, p-verify/16_test_k_pattern.py, p-verify/18_output.txt 외

## AI·사람 작업 순서 (요약)

1. 이 파일과 START.md 를 먼저 읽는다. 위 표가 서버의 실제 상태다 (다른 문서의 '현재 상태'보다 우선).
2. 고칠 파일은 **main 의 최신본**을 받아서 고친다 (기억·예전 대화의 파일로 고치지 않는다).
3. 고친 파일은 staging 에 올리고 6. Update 에서 승인한다. 예전 파일로 덮어쓰면 승인 알림에 🚨 경고가 뜬다.
4. 작업 기록은 docs/log/날짜_AI이름_작업.md 새 파일로 남긴다 (공용 문서를 여럿이 고치지 않는다).
