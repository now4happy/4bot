# 5번 SGOV 변경 기록

## v1.5.4 · 2026-12-21 11:44 (KST)
- 파일: bridge.py, main.py, meritz_api.py
- 내용: 앱 정상 판정용 daily_check 기록 추가 (vNEXT)
- 브랜치: staging

## v1.5.3 · 2026-12-21 09:36 (KST)
- 파일: main.py
- 내용: SGOV 자동환전 8433 환율 재조회 거절 재시도 (vNEXT)
- 브랜치: staging

## v1.5.2 · 2026-12-19 08:28 (KST)
- 파일: main.py
- 내용: SGOV 자동환전 실패 시 5번 방 알림 (vNEXT)
- 브랜치: staging

## v1.5.1 · 2026-12-17 09:40 (KST)
- 파일: sgov.py
- 내용: SGOV 알림 관문 (a)/(b) 통과·걸림 표시 (vNEXT)
- 브랜치: staging

## v1.5.0 · 2026-12-15 13:25 (KST)
- 파일: t_core.py
- 내용: SGOV 후속 정리: 시험·서비스 원본 등록, 표시 이름 5번 SGOV로 정리 (vNEXT)
- 브랜치: staging

## v1.4.9 · 2026-12-14 10:40 (KST)
- 파일: main.py, meritz_api.py, sgov_service.py, t_core.py
- 내용: 브리핑 부족 2차 보완: 3099 실제 거절 근거, need_table 함께 배포
- 브랜치: staging

## v1.4.8 · 2026-12-14 10:09 (KST)
- 파일: main.py
- 내용: 사무실 vNEXT: 시세 서비스 시트 행 이동 대응 (토스 행 의미 변경 포함)
- 브랜치: staging

## v1.4.7 · 2026-12-05 09:03 (KST)
- 파일: main.py, sgov.py, t_core.py
- 내용: 판 76: SGOV 매수·체결 알림 6번 방에서 bridge(5번 방)로 이동 + 알림 파일 주기 정리 (meritz_dca v1.4.7)
- 브랜치: staging

## v1.4.6 · 2026-12-04 14:57 (KST)
- 파일: main.py, sgov.py, t_core.py, t_ui.py
- 내용: 오르카 버그 헌트 2026-12-04: a2·dca·office 수정 (검증 통과)
- 브랜치: staging

## v1.4.5 · 2026-12-02 10:48 (KST)
- 파일: meritz_api.py
- 내용: 판 74: 토큰 EGW00121 고침 (7번 v2.26.0 · 6번 v1.3.6 · 공용 v1.6.4)
- 브랜치: staging

## v1.4.4 · 2026-12-02 (KST) — 작성, 미적용
- 파일: meritz_dca_bot/meritz_api.py
- 내용: 판 74: meritz_api.py v1.3.6 — 7번 v2.26.0과 같은 토큰 고침 이식. 새 토큰이 메리츠에서 60초 넘게 유효해지지 않으면 GET 조회가 죽던 구멍(v1.3.5도 같은 구조)을 막음: 20초·40초 재시도 실패 시 토큰 나이 120초까지 기다렸다 재발급 1번 + 20초·40초 재시도 (GET만). 첫 EGW 시각·토큰 지문·발급 시각·나이·재시도 회차 로그 추가 (토큰 값 없음). POST 재전송 없음(판 68), 재발급 최소 간격 120초·매매 로직 그대로. 한 번의 GET이 최악 약 3분 멈출 수 있음 (풀이님 허용 결정, 판 74 Q8)
- 브랜치: staging (Muse가 검증 뒤 올림 — 클로드는 push 안 함)

## v1.4.3 · 2026-12-01 08:08 (KST)
- 파일: main.py
- 내용: 판 70: 매도 실패 알림 구멍 메움 — 6번 익절 거절·분할매도 실패 즉시 알림, 7번 틱 조회 실패 알림에 문맥 추가
- 브랜치: staging

## v1.4.3 · 2026-12-01 07:58 (KST)
- 파일: meritz_dca_bot/main.py
- 내용: 판 70 (v1.4.0): 익절 definite 거절과 분할매도 실패(거절·불확실 전부)에도 즉시 알림을 보냄 (기존 익절 불확실 알림 형식: 패널 + hub critical, 당일 1번·동일 사유 기준 RL.once). 즉시 알림이 간 종목은 10:20 ET 미진행 알람 목록에서 뺌 (중복 방지). last_exec_date는 안 건드려 다음 사이클 재시도는 그대로. 시험: 가짜 패널·hub로 익절 거절 즉시 알림 + 사유 포함 + 당일 1번 가드, 분할매도 불확실 즉시 알림 확인. 시험 파일은 검토용만으로 staging에 안 올림
- 브랜치: staging

## v1.4.2 · 2026-12-01 07:45 (KST)
- 파일: meritz_api.py, sgov.py
- 내용: 판 69: POST EGW 거절 때 오래된 캐시 토큰 갱신 (클로드 1번 검증 지적)
- 브랜치: staging

## v1.4.1 · 2026-12-01 07:22 (KST)
- 파일: meritz_api.py
- 내용: 판 68: POST 자동 재전송 중단 — EGW·EGW00200 재시도는 조회(GET)만 (세라핀 검토 반영)
- 브랜치: staging

## v1.4.2 · 2026-12-01 07:40 (KST)
- 파일: meritz_dca_bot/meritz_api.py
- 내용: 판 69 (v1.3.5): POST가 EGW00121/123으로 거절되면 오래된 캐시 토큰을 무효화하고 갱신함 (클로드 1번 검증 지적). 발급 120초 안에는 재발급 안 함. POST 재전송 없음, 원래 EGW 오류 그대로 올림. EGW00200은 토큰 갱신 안 함. 시험: 가짜 응답으로 POST EGW00123 → 전송 1회·토큰 갱신·다음 호출 새 토큰으로 성공, POST EGW00200 → 전송 1회·갱신 없음, POST EGW 10번 연속 → 발급 폭주 없음 확인. 시험 파일은 검토용만으로 staging에 안 올림
- 브랜치: staging

## v1.4.1 · 2026-12-01 07:15 (KST)
- 파일: meritz_dca_bot/meritz_api.py
- 내용: 판 68 (v1.3.4): POST 자동 재전송 중단 (세라핀 검토 반영). EGW00121/123 재시도는 조회(GET)만 하고, 시장가 주문·환전 POST는 EGW를 받으면 즉시 올림. EGW00200은 판 67 때부터 GET만 재시도. 시험: 가짜 응답으로 POST EGW 즉시 거절(재전송 0회)·GET 재시도 유지 확인. 시험 파일은 검토용만으로 staging에 안 올림
- 브랜치: staging

## v1.4.0 · 2026-12-01 07:04 (KST)
- 파일: meritz_api.py
- 내용: 판 67: 6번 적립·P/VR6 공용 클라이언트 토큰 만료 때 재발급 폭주 고침 (7번 판 66 이식)
- 브랜치: staging

## v1.3.11 · 2026-12-01 07:02 (KST)
- 파일: meritz_dca_bot/meritz_api.py
- 내용: 판 67 (v1.3.3): 6번 토큰 만료 때 재발급 폭주 고침 (7번 판 66 이식 — fresh 발급 120초 최소 간격 + 같은 토큰으로 20초·40초 대기 재시도). 시험: 가짜 시계·가짜 메리츠 응답으로 확인 — 만료 토큰 1개 발급으로 60초 안에 성공, 폭주 틱 10번에 발급 5회(구 코드 ~20회). 시험 파일은 검토용만으로 staging에 안 올림
- 브랜치: staging

## v1.3.10 · 2026-11-28 11:22 (KST)
- 파일: bridge.py, t_core.py
- 내용: 판 65 (v1.3.10): 6번 bridge 요청 목록 ts 정렬 오류 수정
- 브랜치: staging

## v1.3.9 · 2026-11-28 10:23 (KST)
- 파일: main.py, t_core.py
- 내용: 판 64 (v1.3.9): 6번 남은 이모티콘 3곳 추가
- 브랜치: staging

## v1.3.8 · 2026-11-28 06:55 (KST)
- 파일: main.py, t_core.py
- 내용: 판 61 (v1.3.8): 6번 메리츠 적립 bridge 답장 이모티콘 구분 추가
- 브랜치: staging

## v1.3.7 · 2026-11-28 05:50 (KST)
- 파일: main.py, sgov.py, t_core.py, t_ui.py
- 내용: 판 60 (v1.3.7): 6번 메리츠 적립 알림 전체 이모티콘 구분 추가
- 브랜치: staging

## v1.3.6 · 2026-11-26 14:58 (KST)
- 파일: main.py, t_core.py
- 내용: 판 48 (v1.3.6 / 사무실 v1.9.6): 최소 UI — 메뉴 전부 제거, 상황판+[자동환전 실행]·[새로고침], 09:00 자동 발송
- 브랜치: staging

## v1.3.5 · 2026-11-26 14:43 (KST)
- 파일: main.py, t_core.py
- 내용: 판 47 (v1.3.5): SGOV 자동환전 내다보기 — 휴장 아침에도 다음 거래일 회차 몫 환전
- 브랜치: staging

# 6번 메리츠 적립 변경 기록

## v1.3.4 · 2026-11-20 13:53 (KST)
- 파일: main.py, t_core.py
- 내용: audit-fix-v2 r4 + r4-fix: 7번 v2.2.13, 6번 v1.3.4, 1번 v1.0.6
- 브랜치: staging

## v1.3.3 · 2026-11-20 12:17 (KST)
- 파일: main.py, sgov.py, t_core.py
- 내용: audit-fix-v2 r3: 7번 탑쌓기 전용 (사다리 삭제) + 전 봇 구멍 고침, 7번 v2.2.10, 사무실 v1.9.5 (bot_updater 병합)
- 브랜치: staging

## v1.3.2 · 2026-11-19 20:54 (KST)
- 파일: dca_engine.py, main.py, meritz_api.py, sgov.py, t_core.py, t_ui.py
- 내용: fix(audit): 1번 보유 조회 실패 구분·타임아웃 중복 방지, 6번 v1.3.2, 7번 v2.2.1
- 브랜치: staging

## v1.3.1 · 2026-11-19 16:49 (KST)
- 파일: main.py
- 내용: 텔레그램 매매봇 메뉴 정리 3차 v3: 7번 v2.0.9 기준 재적용 + 6번 문구 정리
- 브랜치: staging

## v1.3.0 · 2026-11-19 15:40 (KST)
- 파일: main.py, sgov.py, t_core.py, t_ui.py
- 내용: 텔레그램 매매봇 메뉴 정리 3차 v2 (7번 제외): 첫 화면 4칸·금액 메뉴 설명·범위 표시·이모티콘 제거
- 브랜치: staging

## v1.2.9 · 2026-11-17 09:44 (KST)
- 파일: sgov.py, t_core.py
- 내용: meritz_dca_bot v1.2.9: SGOV 환율 재시도 창 캐시 폴백 + 시장가 주문 여유 10% + 오래된 FRED 자료 덮지 않기 (방: 3. 미국주식 적립)
- 브랜치: staging

## v1.2.8 · 2026-11-14 13:57 (KST)
- 파일: t_core.py
- 내용: bot-names-renumber: 새 1~9번 목록으로 봇 이름·번호 정리 (vNEXT)
- 브랜치: staging

## v1.2.7 · 2026-11-14 10:54 (KST)
- 파일: bridge.py, sgov.py, t_core.py
- 내용: meritz_dca_bot v1.2.7 + office vNEXT: SGOV 회차 알림을 4번 방 대신 bridge 알림 파일로 — 비서봇이 자기 방으로 1번 보냄 (방: 3. 미국주식 적립)
- 브랜치: staging

## v1.2.6 · 2026-11-14 10:25 (KST)
- 파일: bridge.py, main.py, t_core.py, t_ui.py
- 내용: meritz split: 4번 주식만·SGOV 비서봇·무매봇 메뉴 (dca v1.2.6, laoer v1.0.3, office vNEXT)
- 브랜치: staging

## v1.2.5 · 2026-11-14 08:53 (KST)
- 파일: meritz_api.py, sgov.py, t_core.py
- 내용: meritz_dca v1.2.5: 시세 0 고침 (다음 거래소 조회) + SGOV 환율 캐시 폴백 (방: 3. 미국주식 적립)
- 브랜치: staging

# 메리츠 적립 변경 기록

## v1.2.4 · 2026-11-13 16:34 (KST)
- 파일: main.py, t_core.py, t_ui.py
- 내용: meritz_dca v1.2.4: 관제탑 지금/완성 시 예상 토글 제거, 진행률은 항상 지금 기준 (방: 3. 미국주식 적립)
- 브랜치: staging

## v1.2.3 · 2026-11-13 16:23 (KST)
- 파일: main.py, t_core.py, t_ui.py
- 내용: meritz_dca v1.2.3: 하단 키보드 자금→관제탑, 관제탑 버튼을 주식/SGOV 패널로 이동 (방: 3. 미국주식 적립)
- 브랜치: staging

## v1.2.2 · 2026-11-13 15:57 (KST)
- 파일: main.py, t_core.py
- 내용: meritz_dca v1.2.2: 시드 설정을 2개 메뉴로 나눔 (방: 3. 미국주식 적립)
- 브랜치: staging

## v1.2.1 · 2026-11-13 15:53 (KST)
- 파일: t_core.py
- 내용: meritz_dca v1.2.1: 하단 키보드는 3개 메뉴만 (방: 3. 미국주식 적립)
- 브랜치: staging

## v1.2.0 · 2026-11-13 15:48 (KST)
- 파일: main.py, sgov.py, t_core.py, t_ui.py
- 내용: meritz_dca v1.2.0: 하단 고정 메뉴·자금 패널·시드 설정·진행률 그래프 (방: 3. 미국주식 적립)
- 브랜치: staging

## v1.1.1 · 2026-11-13 14:26 (KST)
- 파일: main.py, t_core.py
- 내용: 토스 브리핑 키 읽기 폴백 (TOSS_DIR → SNIPER_DIR, office_briefing vNEXT)
- 브랜치: staging

## v1.1.0 · 2026-11-13 12:38 (KST)
- 파일: main.py, sgov.py, t_core.py, t_ui.py
- 내용: SGOV 테스트 파일 staging에서 제외 (업데이터 허용 파일 아님)
- 브랜치: staging

## v1.1.0 · 2026-11-13 (KST)
- 파일: main.py, t_core.py, t_ui.py, sgov.py(새 파일), README.md
- 내용: SGOV(미국 초단기 국채 ETF) 회차 적립 — 같은 봇·같은 4번 계좌, NKE/QLD 동작은 그대로
  - 상태 파일 최상위 `sgov` 블록 (stocks 에 넣지 않음) · 모으기만 (익절·N7·분할매도·½ 매수 없음)
  - 환율 관문: (a) 적용환율 < 36개월 평균 (공개 USD/KRW 일별 종가, 하루 1번) · (b) 7일 상승 ≥ X%(기본 1.5) → 건너뜀
  - 건너뛴 회차는 맨 뒤로 · 연속 건너뜀 메뉴 설정(review 기본 / proceed3)
  - 현금 분리: SGOV 예약분·대기 달러를 적립 매수 달러 검사에서 뺌 · 아침 환전에 SGOV 몫 더함
  - 관제탑 🪙 SGOV 메뉴 (X·모드 변경, 재점검 완료, 분배금 기록, SGOV 장부 따로 표시) · --check 미리보기
- 브랜치: staging

## v1.0.2 · 2026-11-13 12:25 (KST)
- 파일: main.py, meritz_api.py, t_core.py
- 내용: 메리츠 4번 낮 자동환전 참고가 fallback (meritz_dca v1.0.2)
- 브랜치: staging

## v1.0.1 · 2026-11-12 13:20 (KST)
- 파일: main.py, meritz_api.py, t_core.py
- 내용: 메리츠 4번 need 브리핑 + 자동환전 (office_briefing vNEXT, meritz_dca v1.0.1)
- 브랜치: staging

# meritz_dca.service 변경 기록

## v1.0.0 · 2026-11-08 05:25 (KST)
- 파일: dca_engine.py, main.py, meritz_api.py, replay_log.py, t_core.py, t_ui.py
- 내용: 업데이터: NAMES에 meritz_dca.service 추가 (메리츠 적립, 사무실 vNEXT)
- 브랜치: staging

