# 1번 한투 라오어 변경 기록

## v1.0.8 · 2026-12-21 11:44 (KST)
- 파일: kis_order_engine.py
- 내용: 앱 정상 판정용 daily_check 기록 추가 (vNEXT)
- 브랜치: staging

## v1.0.7 · 2026-12-02 08:16 (KST)
- 파일: strategy_v14.py
- 내용: 1번 한투 V14 매수 지정가 상한 (SOXL 6008 체결 0건 수정)
- 브랜치: staging

## v1.0.6 · 2026-11-20 13:53 (KST)
- 파일: kis_order_engine.py
- 내용: audit-fix-v2 r4 + r4-fix: 7번 v2.2.13, 6번 v1.3.4, 1번 v1.0.6
- 브랜치: staging

## v1.0.5 · 2026-11-20 12:17 (KST)
- 파일: kis_order_engine.py, main.py, scheduler_core.py, scheduler_regular.py, scheduler_vwap.py
- 내용: audit-fix-v2 r3: 7번 탑쌓기 전용 (사다리 삭제) + 전 봇 구멍 고침, 7번 v2.2.10, 사무실 v1.9.5 (bot_updater 병합)
- 브랜치: staging

## v1.0.4 · 2026-11-19 20:54 (KST)
- 파일: kis_order_engine.py, order_executor.py, scheduler_regular.py
- 내용: fix(audit): 1번 보유 조회 실패 구분·타임아웃 중복 방지, 6번 v1.3.2, 7번 v2.2.1
- 브랜치: staging

## v1.0.4 · 2026-11-19 (KST)
- 파일: kis_order_engine.py, order_executor.py, scheduler_regular.py
- 내용: fix: 감사 구멍 고침 — 보유 조회 실패 구분(빈 {}와 실패 구분, 실패면 주문 계획 안 짬), 타임아웃 재시도 전 미체결·체결·예약 원장 조회로 중복 주문 방지
- 브랜치: staging

## v1.0.3 · 2026-11-01 17:16 (KST)
- 파일: main.py, scheduler_regular.py
- 내용: feat: alert-hub 연동 3차 — 1번 한투 자율 알림
- 브랜치: staging

## v1.0.2 · 2026-11-01 14:47 (KST)
- 파일: scheduler_sniper.py
- 내용: feat: alert-hub 연동 1차 — 전 봇 하트비트 + 사무실·팬딩 자율 알림
- 브랜치: staging

## v1.0.1 · 2026-10-25 17:36 (KST)
- 파일: callback_config_handler.py, plugin_updater.py, telegram_commands.py
- 내용: 안내 문구 수정 2번봇
- 브랜치: staging

