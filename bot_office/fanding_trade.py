#!/usr/bin/env python3
# ==========================================================
# FILE: /opt/bot-office/fanding_trade.py   (FANDING_TRADE_vNEXT)
# vNEXT (2026-12-22): 환전 8433(환율 재조회 거절, 미실행 확정)은 환율 재조회 후 즉시 재시도(최대 3회, P·VR6 자동 정·역방향 + P 수동). 다른 거절·불확실은 기존대로 재시도 없음
# v2.2.4 (2026-12-13, 방 테슬라 v29 백테스트·메리츠 페이퍼 방): rfx_amount 에 extra_keep(기본 0) 추가 — VR6 가 같은 계좌 TSLA 필요 달러를 더 남길 때만 씀. P 계산 불변.
# v1.6.2 (2026-11-26, 판51 P 레이더): 표 알림 전에 📡 [P매매 레이더] 현황판을 먼저 보냄 (토스 스나이퍼 레이더 기준). 표에 있는 값만 씀. [수익금 분리] SGOV 분리분은 값이 없어서 뺌.
# v1.6.1 (2026-11-24, 방 fanding-label-privacy): 가격표 표기를 종가 날짜에서 팬딩 게시글 제목으로 — 텔레그램 메시지에서 "{종가 날짜} 가격표"를 "프라이버시 {M/D} 가격표"로 바꿈 (글 제목 날짜 = us_date, 종가일 다음 거래일; post URL이 비어 있어도 us_date에서 유도) · price_label() 헬퍼 추가 · 시트 내부 키·로그·주문·환전·판독 로직 불변
# v1.6.0 (2026-11-19, 방 telegram-bot-menu-review 3차): 4번 메뉴 정리 — 첫 화면 4칸(P 매매·VR6 매매·전체 현황·전체 도움말) · 배수(P)·환전 금액·배수 맞추기 일수를 숫자 버튼 대신 입력창으로(범위 안내) · 배수는 지금 값→새 값 확인 후 적용 · 단순 이모티콘 제거(예전 키보드 글자도 같은 버튼으로 읽음)
#        · 주문·매수·매도·자동환전·재예약·재판독 판단 로직은 바꾸지 않음 (환전 확인 화면·10분 유효·1% 환율 변동 중단은 그대로)
# v1.5.9 (2026-11-18, 방 fanding-autoorder-read30): 자동주문 모드 A '판독후 30분뒤' 시각을 이름대로 — max(알림일 09:30, 실제 알림 발송 시각+30분)
#        · 평소 표(알림 09:00 발송) 09:30 그대로, 늦게 읽힌 표(10:11 발송)는 10:41 자동주문 (발송 시각은 분 단위 내림)
#        · late 는 안전망으로 유지: 계산된 시각 자체가 지난 경우(봇 꺼짐 등)·모드를 그 시각 뒤에 켠 경우·발송 기록 없음 · 한 번 late 면 알림 재발송으로 시각이 밀려도 계속 late
#        · 알림 문구의 자동주문 시각이 이번 발송 시각 기준으로 나오게 발송 시각을 문구 만들기 전에 잡음(전송 실패 시 되돌림)
#        · 모드 B(마감 1시간전)·legacy(마감 10분 전)·주문·검산·버튼 로직 불변
# 사무실 v1.8.6 (2026-11-14): 봇 이름·번호 새 1~9번 목록으로 표시 문자열만 정리 (전략·종목·금액·enabled 그대로)
# 1.1.0: 글 안의 이미지 여러 장 중 가격표만 Gemini 로 골라냄 (순서 바뀌어도 OK) · 가격표 없으면 알림
#        · 이 파일이 바뀌면 상시 프로그램·비서가 스스로 새 코드로 다시 불러옴 (업데이트 비서 적용 후 재시작 불필요)
# 1.2.0: 매매 규칙 분석용 기록 시작 — 가격표의 모든 칸(잔금·사이클 시작$·실현수익 등)과 주문 결과를
#        /var/lib/bot-office/fanding/history.jsonl 에 하루 한 줄씩 영구 보관 (서버에만, GitHub 에 안 올라감)
# 1.3.0: 팬딩 전용 텔레그램 봇 지원(/etc/bot-office/telegram_fanding.json 이 있으면 그 봇으로 알림·버튼·명령)
#        · Gemini 바쁨(503)·시간초과 → 재시도·예비 모델, 실패한 이미지는 2분 뒤 다시 시도, 알림은 한 번만
#        · 과거 가격표 수집(윈도우가 하루 10개씩 보냄) → 알림·주문 없이 기록만
# 1.4.0: 이미지 판독 AI 2개 — Gemini 가 안 되면 DeepSeek(deepseek-flash)로 자동 전환, 그날 되는 쪽을 기억
#        (DeepSeek 키는 미팅룸과 같은 /etc/bot-office/ai.env 의 DEEPSEEK_API_KEY 사용) · /판독 명령으로 상태 확인
# 1.5.0: 가격표 판별을 '읽어보고 판단'으로 변경 — AI 가 아니라고 해도 날짜·종가가 메리츠 실제 종가와 맞으면 가격표로 인정
#        (AI 의 판별 실수로 가격표를 놓치는 문제 해결) · 판별 이유를 기록 · 처리 끝난 가격표 이미지는 서버에서 자동 삭제
# 1.5.1: 1.5.0 판독 형식이 비어 있던 오류 수정 · 없어진 예비 모델(gemini-2.5-flash) 대신 기본 모델 재시도 → DeepSeek
# 1.5.2: DeepSeek 를 먼저 사용(Gemini API 무료 한도 문제) · DeepSeek 답이 형식에 안 맞으면 한 번 더 요청
#        · Gemini 한도초과(429)는 기다리지 않고 바로 넘어감 · 확인용 두 번째 판독이 실패해도 가격표는 알림(자동주문만 막음)
# 1.6.0: 예약 발주 시간 설정(기본: 장마감 30분 전 = 30분 VWAP) · /재예약 (오늘 예약 취소 후 새 시간으로 다시)
#        · 확인용 두 번째 판독은 첫 번째와 다른 AI 로 (DeepSeek ↔ Gemini 교차 확인)
# 1.6.1: /재예약 때 메리츠 앱에서 이미 직접 취소한 예약은 건너뜀(살아 있는 예약 목록 확인) · /재예약강제 추가
# 1.6.2: 금요일 가격표는 월요일 아침에 받아도 됨 → '가격표 안 옴' 알림을 토요일이 아닌 월요일에 확인
# 1.0.1: 웹서버(bot-office 계정)가 텔레그램 키를 못 읽는 문제 → 윈도우 알림은 파일로 넘겨 이 프로그램이 전송 / 설정 저장 시 권한 유지
# 1.7.2: 하단 버튼 메뉴(/start)·배수/자동주문/발주시간 선택 버튼 — 기존 명령과 같은 기능을 버튼으로 (7번 비서의 팬딩 메뉴 공용)
# 1.8.0: 4번 봇 메뉴를 [🅿 P 메뉴](기존 가격표 매매 11버튼) · [🅥 VR6 메뉴](fanding_vr6.py, TQQQ 2주 1회 표 수신)로 분리
#        · 윈도우 업로드에 X-Fanding-Kind: vr6* 경로 추가(기존 P 업로드·판독·주문 흐름은 그대로)
# 1.8.3 (사무실 v1.0.47): ① 접수 일부 실패(partial) → 마감 전까지 10분 간격 최대 3번 자동 재시도
#        (재시도 전 메리츠 '살아 있는 예약' 수를 확인해 이미 접수된 게 있을 수 있으면 자동 재시도 안 함 → 중복주문 방지 ·
#         증권사 경고는 계속 버튼 확인) ② 가격표 미도착 조기 알림 09:40(KST) — 한국 PC 연결·수집 단계와 함께, [🔄 재판독] 버튼
# 1.8.4: 팬딩 자료 누락 진단 — 진단은 바로 하고 최신만 저장, 텔레그램 메시지는 한국시간 09:00에 발송
# 1.8.5: 자료 누락 진단 — 이상이면 즉시 알람, 정상이면 기존 09:00 흐름 유지 (v3의 09:00 일괄 지연 폐지)
#        · 첫 판독은 하남 PC 켜짐 07:50 + 10분인 08:00 KST부터 · 이상 알람은 당일 1회, 다음 날 이상이면 다시 알람
#        · 09:00 전에 해결되면 메시지 없음 · 같은 문제가 계속되면 다음 날 09:00에도 다시 발송 (v3)
# 1.8.7: 환전 버튼 — 부족이 있을 때만 가격표 알림에 [💱 환전 금액 확인] 버튼
#        · /환전 [금액] 으로 금액 변경 가능, 실행은 2차 확인 버튼으로만. 자동환전 없음
#        · 실행 직전 적용환율 재확인, 1% 이상 변동·10분 초과·대기 정보 없음이면 실행 중단, 중복 실행 방지
# 1.8.6: 매수 자금 참고 — 환전 판단 기준을 추정 예수금으로 변경 (사용자 결정 2026-10-28)
#        · 추정 예수금(estm_frcr_amt, 미결제 포함, 앱 기준)을 주 표시, 예수금은 참고로 표시
#        · 환전 필요 달러 = 추정 기준 부족, 예수금 기준 부족은 참고로만 표시
#        · 추정액이 결제 가능액이 아닐 수 있다는 경고 문구 포함 · 환전 버튼은 아직 연결하지 않음
# 1.8.8 (사무실 v1.0.59 예정): 아침 팬딩 알림 2건 정리 (2026-10-29 08:00·08:51 KST 알림)
#        ① 'PC 연결 확인 안 됨' — 고정 08:00이 아니라 한국 PC 감시가 본 실제 켜진 시각 + 10분 뒤부터 판단
#          (pc_collector_grace_min, 기본 10) · PC 감시도 보고 없으면 'PC 꺼짐·인터넷 끊김 의심'으로 구분
#          · 알림에 한국 PC·수집기 상태 2줄 추가 · 보류·미전송은 한 줄 JSON(replay)로 남김
#        ② 재수집 글 안의 예전 가격표(필요 종가일보다 과거 + 종가도 지금 시세와 다름)는 알림 없이 기록만
#          · 날짜는 과거인데 종가가 지금 시세와 맞으면 '날짜 오독 의심'으로 알림(주문 안 함)
# 1.9.0 (사무실 v1.0.63 예정): 잔고가 표와 달라도 자동주문이 막히지 않게 (사용자 결정 2026-10-29)
#        ① 매도 합계(표×배수) > 계좌 매도가능 → 가장 높은 매도가 줄부터 모자란 수량만큼 줄여 주문 (점검 실패 아님)
#          · 매도가능 수량은 처음 접수 직전에 다시 조회 (재시도·실패 줄 다시 넣기 때는 처음 수량 그대로 → 중복 방지)
#        ② 잔고 조회 실패 → 매도는 표 수량 그대로 (점검 실패 아님, 증권사가 거절하면 그 줄만 실패)
#        ③ 거래소 번호를 잔고에서 한 번 알아내면 exch_seen.json 에 저장 → 0주가 돼도 계속 사용
#        · 보유 수량 차이는 지금처럼 참고 표시만 (사용자가 직접 처리)
# 1.10.0 (사무실 v1.0.64): 4번 봇 메뉴 정리 (사용자 시안 2026-10-29)
#        · 처음: [🅿 P 매매][🅥 VR6 매매][❓ 도움말] · P: 📋 가격표 💱 환전 🤖 자동(누르면 즉시 켜짐↔꺼짐) 📐 배수 🩺 진단 🔄 재판독 🛠 도구 🏠 처음
#          🛠 도구: ⏱ 발주시간 🔁 재예약 ⚠️ 재예약 강제 🧠 판독 AI 🗂 과거 수집 ❓ 도움말 ⬅️ P 메뉴 · 메뉴를 열면 상태 한 줄만
#        · 비서 팬딩 메뉴 잔재 제거: menu_rows(), 비서용 모듈 다시 불러오기(_reload_if_changed — 돌고 있는 본 프로그램을
#          다시 불러오는 위험) · secretary_message/secretary_callback → bot_message/bot_callback (4번 봇 전용)
#        · 예전 버튼 글자(🅿 P 메뉴·🏠 메인 메뉴 등)도 계속 동작
# 1.10.1 (사무실 v1.0.65): VR6 버튼 글자에서 'VR6' 빼기 (사용자 요청 — 산만함) → P·VR6 가 같은 글자 버튼을 씀
#        · 하단 버튼은 글자만 오므로, 마지막으로 띄운 키보드가 P/VR6 중 무엇인지 menu_mode.json 에 기억해서
#          같은 글자(💱 환전·🤖 자동·📐 배수·🩺 진단·🔄 재판독·🛠 도구·❓ 도움말·⬅️ 메뉴)를 그 메뉴로 보냄 (route_shared)
#        · 키보드를 보낼 때마다 TG.send 가 모드를 기록 → 화면에 보이는 키보드와 항상 같음 · 확인 메시지에 🅿/🅥 표시
#          · 한 글을 다 봤는데 필요한 날짜 표가 없으면 기존처럼 1번 알림 + 읽은 날짜 표시
# 1.10.2: 날짜 오독 때 다른 AI로 날짜·주문 핵심 숫자 교차 확인, 불일치 시 주문 제외
#         · 이미지+필요 종가일/글+필요 종가일 알림 1회, 새 요청 ID 재판독 허용
# 1.10.3: PC v1.5.4의 1차 실패 대기/09:00 단 1회/영구 정지 게이트; 주문 로직 불변
# 1.11.0 (사무실 v1.1.7): 미국 휴장일 반영 — 필요 종가일·다음 주문일이 휴장일(주말 포함)을 건너뜀
#        · US_CLOSED 표(office_briefing.py와 동일, NYSE 공식) + is_trading_day() · 조기 마감일은 장 열린 날
#        · 평일 동작 그대로, 네트워크 조회 없음 · 표에 없는 연도는 주말만 건너뜀
# 1.11.1 (사무실 v1.1.9): 윈도우 PC 정상 노트 2종(과거자료 진행·오늘 자료 확보 완료)은 텔레그램 대신 서버 로그만
#        · 과거 수집 완료(✅)·미확보·로그인 풀림 등 그 외 노트는 그대로 전송 (모르면 보냄) · VERSION 변수 1.11.1로 맞춤
# 1.11.2 (사무실 v1.2.0): 가격표·주문 완료 메시지 간결화 — 💵 달러(숫자 앞·정수 반올림, 조회 불가 시 예전 순서)·📦 보유 수량 비교만
#        · 참고 줄(예수금·부족·여유·긴 설명·계좌 조회 시각)과 매수·매도 줄의 (표 숫자) 제거 · 표시만, 계산·주문 그대로
# 1.14.0 (사무실 v1.2.4): 자동주문 켤 때 시간 선택(판독후 1시간뒤 / 마감 1시간전, 모드 없는 기존 ON 은 마감 10분 전 그대로·지난 시각 소급 안 함) · 메뉴 토글 3종을 동작 표시 버튼으로(⚡ 켜기 / 💤 끄기, 옛 글자는 별칭)
# 1.14.5: 자동환전 $10 단위를 반올림(half-up) → 올림(ceiling)으로 — 반올림이 내림이 되면 부족이 남아 매수 자금이 모자람 (2026-11-11, 부족 $942.16 → $940 환전돼 매수 $2 부족 사례)
# 1.14.6: 배수 맞추기 주단위 + 나머지 하루 더 (사용자 지시 2026-11-11) — 일수 선택지 6/12/24일 → 5/10/20일(주 단위), 나머지는 마지막 예정일에 몰아넣지 않고 예정일이 끝난 다음 날에 한 번에 삼 (예: 20주·6일이면 3주씩 6일 + 마지막 날 2주, 총 7일)
# 1.14.7: 자동주문 모드 A를 알림 1시간 뒤 → 30분 뒤로 (사용자 지시 2026-11-14, 월요일 09:30 자동주문)
# 1.14.4 (사무실 v1.3.4): 검산 오탐 + 주문 버튼 사라짐 수정 (사용자 지시 2026-11-06, P 표 33차 종가 40.87 사례)
#        ① 매도가 상한을 종가 2배만으로 보지 않음 → 직전 가격표 최고 매도가 +10% (없으면 보유 평단 2배) 와 비교.
#          기준이 없으면 '이상한 매도가' 대신 '기준 없음, 확인 필요' (통과 아님 = 자동주문 판정은 예전과 같음)
#        ② 검산 메시지의 매수·매도 수량은 배수 곱한 뒤 수량 (예: 101.14 × 50주 = 알림·주문 수량과 같은 기준)
#        ③ 점검 미통과로 자동주문 시각에 '자동주문 안 함'이 되면 버튼을 지우던 것 → 상태는 결정 대기 그대로·버튼 유지
#          (마감 전까지 ✅/❌ 로 직접 결정) · /가격표 다시 보내기도 버튼 붙음 · 버튼 붙은 메시지를 모두 기억해 마감·자동승인 때 함께 정리
#        · 매수 범위·개수·매수 총액·매도 합계 검사, 자동주문 가능 판정, 버튼 문구·callback_data·주문 접수 흐름 불변
# v1.5.1: 배수 맞추기 (따라잡기 매수) — 배수를 올렸을 때 부족한 보유를 메뉴에서 정한 일수 동안 매일 예약매수에 조금씩 추가
#        · P 메뉴 [📈 배수 맞추기] (/맞추기): 부족분(표 보유×배수−실제 보유)을 보여주고 일수(5/10/20일 + 직접 입력)를 고르면 확인 후 시작
#        · 하루치 수량 = 부족분÷일수(내림), 나머지는 예정일이 끝난 다음 날에 한 번에 삼 · 가장 낮은 매수가 줄에 더함 · 30분 VWAP 그대로
#        · 하루치 수량은 그날 시트에 한 번만 계산해 저장(검산·접수·재시도·재예약이 같은 값 재사용 → 중복주문 방지)
#        · 남은 수량은 매일 부족분으로 다시 계산(미체결은 다음 날로 이월, 종료일만 밀림) · 부족분 0이면 계획 종료 알림 · 메뉴에서 중단 가능
#        · 검산 매수 총액에 따라잡기 포함(max_buy_usd 그대로) · 현금 부족 시 그날 수량 줄임·건너뜀 · 표 주문 계산(raw_lines)은 그대로
# v1.5.5 (사무실 v1.5.5): 자동환전 원화 조회 중단 수정 (지시 2026-11-10, P 회차 $370 중단 사례) — P·VR6 공용 auto_fx_execute
#        ① 원화 예수금 조회 불가(KRW 행 없음·예외)를 '중단'으로 보지 않고 환전 실행에 맡김 (환전은 원자적 1회 POST →
#          원화가 모자라면 증권사가 거절, 돈 안 움직임). 원화를 읽었고 모자라면 예전처럼 중단
#        ② 환전 실행 MeritzError: 원화 부족 계열 거절(정방향) → stop "원화 부족 (증권사 응답: rsp_cd rsp_msg)" ·
#          그 외 MeritzError → uncertain 에 str(e) 그대로 · 네트워크/타임아웃 등 그 외 예외 → uncertain (예외 이름)
#        · 환율 1% 변동·중복 금지·우대 시간·fx_auto_amount·토글·주문표·추정 예수금 검사, 수동 💱 화면, 역방향 원화 검사(없음) 불변
# 1.14.3 (사무실 v1.3.1): 과거자료 다운을 버튼으로 (사용자 지시 2026-11-05) — 매매·주문·판독·알림 로직 불변
#        ① loop() 의 past_sheet_telegram.tick() 호출 삭제 → 매일 자동 전송 없음
#        ② 🛠 도구에 [📥 과거자료 다운] (/과거자료다운): 누르면 숫자 파일을 바로 갱신(history 가 바뀐 경우만) → 5칸 검사 →
#          4번 팬딩 봇으로 1번 전송 → 줄 수·날짜 범위·빠진 매매일 답장 · /빠진날짜 는 전송 없이 목록만
#        ③ 🩺 진단·🔄 재판독 버튼을 P 메뉴에서 🛠 도구로 옮김 (/진단·/재판독 글자 명령·알림 안 버튼은 그대로)
# 1.14.2 (사무실 v1.3.0): 과거 가격표 숫자 파일을 4번 팬딩 봇으로 보냄 — past_sheet_telegram.tick() 호출 1줄
#        (파일이 오늘 새로 갱신되고 내용이 바뀐 날 1번만 · 숫자 파일 1개만 · 기존 팬딩 봇 설정 · 매매 로직 불변)
# 1.14.1 (사무실 v1.3.0): 과거 가격표 숫자 파일 자동 갱신 — 매일 12:00 KST 뒤(과거 수집 시간대 8~12시 이후),
#        history.jsonl 이 바뀌었을 때만 export_past_sheet.auto_export() 를 이 서비스 계정으로 실행 (10분에 한 번 확인)
#        · 원본 읽기만 · 알림·주문·state.json 안 건드림 · 실패해도 매매 루프 계속 (서비스 로그 한 줄만) · 매매 로직 불변
# 1.13.0: 자동환전을 가격표 알림 '전'에 실행(알림은 환전 후 달러+환전 줄, 중단·시간 밖이면 바로 알림+수동 버튼) · 정/역방향 우대 시간 평일 09:00~15:30 만 · P 원화 역자동환전(💱 역자동환전 토글, 기본 꺼짐, 메리츠 mnec_clcd 2)
# 1.12.0: 환전 직관화(💱 환전 → 금액 고르기 버튼 → 확인 → [✅ $XXX 환전 실행]) + P 부족금 자동환전(💱 자동환전 토글, 기본 꺼짐, 추정 기준·$10 올림·회차당 1번, P 키만)
# 팬딩 가격표 → 숫자 확인 → 메리츠 Limit VWAP 예약주문 (SOXL)
#
#  흐름
#   1) 윈도우 PC 가 가격표 이미지를 사무실 주소(/api/fanding/upload)로 올림 → inbox 에 저장
#   2) 이 프로그램(bot-office-fanding.service)이 Gemini 로 두 번 읽어 숫자가 같은지 확인 + 안전점검
#   3) 사무실 비서 봇으로 [✅ 주문] [❌ 이번엔 안 함] 알림 (원본 이미지 첨부)
#   4) 승인되면 한국시간 09:01 이후 메리츠 예약주문(Limit VWAP, 장개시 발주) 접수
#   5) 버튼을 안 누르면: 예약 마감 30분 전 알림 → 10분 전 자동주문 (안전점검 전부 통과한 경우만)
#
#  파일 (GitHub 에 올라가지 않는 곳)
#   /etc/bot-office/fanding.json       설정 (업로드 암호, 종목, 한도 등)
#   /etc/bot-office/meritz.json        메리츠 앱키
#   /var/lib/bot-office/fanding/       상태·이미지 (가격표는 서버에만 보관)
#
#  명령
#   python3 fanding_trade.py loop          서비스로 상시 실행
#   python3 fanding_trade.py check         메리츠 조회 테스트 (주문 안 함)
#   python3 fanding_trade.py parse 그림    Gemini 판독 + 점검만 (알림·주문 안 함)
#   python3 fanding_trade.py inject 그림   서버에서 직접 그림 넣기 (윈도우 없이 테스트)
#   python3 fanding_trade.py status        현재 상태 출력
# ==========================================================
import base64, fcntl, hashlib, hmac, html, json, os, re, sys, tempfile, time, urllib.error, urllib.parse, urllib.request, uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

# --- alert-hub: 기존 전송은 그대로, 자율 알림만 hub DB에 복사 (실패해도 봇은 계속) ---
try:
    import sys as _hub_sys
    _HUB_ROOT = "/home/gieokkim/alert-hub"
    if _HUB_ROOT not in _hub_sys.path:
        _hub_sys.path.insert(0, _HUB_ROOT)
    from alert_hub.notify import heartbeat as _hub_heartbeat, notify as _hub_notify
except Exception:
    _hub_heartbeat = None
    _hub_notify = None

def _hub_beat(bot):
    try:
        if _hub_heartbeat:
            _hub_heartbeat(bot)
    except Exception:
        pass

def _hub_alert(bot, level, text):
    try:
        if _hub_notify:
            import re as _hub_re
            _hub_notify(bot, level, _hub_re.sub(r"<[^>]+>", "", str(text)))
    except Exception:
        pass

VERSION = "v1.6.7"
R = Path(os.environ.get("OFFICE_ROOT", "/"))
CFG = R / "etc/bot-office/fanding.json"
GEMINI_CFG = R / "etc/bot-office/gemini.json"
AI_ENV = R / "etc/bot-office/ai.env"          # 미팅룸과 같은 키 파일 (DEEPSEEK_API_KEY=...)
TELEGRAM_CFG = R / "etc/bot-office/telegram.json"
FANDING_TG_CFG = R / "etc/bot-office/telegram_fanding.json"   # 팬딩 전용 봇 (있으면 이걸 씀)
HOME = R / "var/lib/bot-office/fanding"
INBOX, IMAGES = HOME / "inbox", HOME / "images"
HISTORY = HOME / "history.jsonl"
STATE, LOCKF = HOME / "state.json", HOME / ".lock"
TELEGRAM_API = os.environ.get("OFFICE_TELEGRAM_API", "https://api.telegram.org")
KST, ET = ZoneInfo("Asia/Seoul"), ZoneInfo("America/New_York")
RESERVE_NAMES = {"0": "장개시", "1": "장마감 10분 전", "2": "장마감 30분 전", "3": "장개시 30분 후"}
LAST_PROVIDER = {"name": ""}

DEFAULTS = {
    "symbol": "SOXL",
    "price_market": "AX",        # 메리츠 현재가 조회용 거래소 구분 (SOXL: NYSE Arca → 보통 AX). check 명령으로 확인
    "exch_id": "",               # 예약주문용 거래소 번호. 비우면 잔고에서 자동으로 찾음
    "multiplier": 5,             # 처음 배수 (이후엔 4번 팬딩 봇 배수 로 변경)
    "max_buy_usd": 8000,         # 1회 매수 총액 한도(배수 적용 후). 넘으면 주문 막음
    "auto_order": True,          # 버튼 안 누르면 마감 10분 전 자동주문
    "submit_kst": "09:01",       # 예약주문 접수 시작 (한국시간)
    "reserve_time": "2",         # 예약 발주 시간: "2" 장마감 30분 전(30분 VWAP) · "1" 장마감 10분 전 · "0" 장개시 · "3" 장개시 30분 후
    "cutoff_et": "08:30",        # 예약 마감으로 보는 시각 (미국 동부시간, 정규장 9:30 1시간 전)
    "alarm_before_min": 30,
    "auto_before_min": 10,
    "missing_alert_kst": "11:00",  # 이 시각까지 가격표가 안 오면 알림
    "missing_early_kst": "09:40",  # 조기 알림 (PC 연결·수집 단계 함께)
    "pc_on_kst": "07:50",        # 하남 PC 평일 켜짐 시각 (한국시간, 참고용)
    "diag_send_kst": "09:00",  # 자동 진단 메시지 발송 시각 (한국시간)
    "auto_retry_max": 3,           # 접수 일부 실패 자동 재시도 횟수 (0 이면 끔)
    "auto_retry_min": 10,          # 자동 재시도 간격(분)
    "gemini_model": "gemini-3.8-flash",
    "gemini_fallback": "",                   # Gemini 예비 모델 (비우면 기본 모델로 재시도 → 그래도 안 되면 DeepSeek)
    "vision_order": ["gemini", "deepseek"],  # 이미지 판독 AI 순서 (앞에서 안 되면 다음)
    "deepseek_model": "deepseek-flash",
    "upload_token": "",
}


# ---------------------------------------------------------- 공통
def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(p, data, mode=0o600):
    if p == STATE and isinstance(data, dict):
        data = data.copy()
        data.pop("daily_check", None)
        try:
            from fanding_daily import attach
            return _write_state(p, attach(data, vr6=False), mode)
        except Exception:
            pass
    return _write_state(p, data, mode)


def _write_state(p, data, mode):
    """원자적 저장. 이미 있는 파일이면 소유자·그룹·권한을 그대로 유지 (웹서버가 계속 읽을 수 있게)"""
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        st = p.stat(); uid, gid, mode = st.st_uid, st.st_gid, st.st_mode & 0o777
    except FileNotFoundError:
        st = p.parent.stat(); uid, gid = st.st_uid, st.st_gid
    fd, tmp = tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush(); os.fsync(f.fileno())
        try:
            os.chown(tmp, uid, gid)
        except PermissionError:
            pass
        os.chmod(tmp, mode)
        os.replace(tmp, p)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def cfg():
    c = dict(DEFAULTS)
    c.update(load(CFG, {}))
    return c


@contextmanager
def locked_state():
    """비서 봇(버튼)과 이 프로그램이 동시에 상태를 고치지 않도록 잠금"""
    HOME.mkdir(parents=True, exist_ok=True)
    with open(LOCKF, "a") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        st = load(STATE, {})
        st.setdefault("sheets", {})
        if "multiplier" not in st:
            st["multiplier"] = int(cfg()["multiplier"])
        yield st
        save(STATE, st)
        fcntl.flock(lf, fcntl.LOCK_UN)


def now_kst():
    return datetime.now(KST)


def hm(s):
    h, m = s.split(":")
    return int(h), int(m)


# 미국 정규장 휴장일 (조기 마감일은 장이 열린 날이라 넣지 않음)
# 출처: NYSE Group 2026·2027·2028 Holiday and Early Closings Calendar (2025-12-23 발표),
#       https://www.nyse.com/markets/hours-calendars — office_briefing.py 의 US_CLOSED 와 같은 표
# 2029년 이후는 표 확장이 필요하다 (표에 없는 연도는 주말만 건너뜀)
US_CLOSED = {
    2026: "01-01 01-19 02-16 04-03 05-25 06-19 07-03 09-07 11-26 12-25",
    2027: "01-01 01-18 02-15 03-26 05-31 06-18 07-05 09-06 11-25 12-24",
    2028: "01-17 02-21 04-14 05-29 06-19 07-04 09-04 11-23 12-25",
}


def is_trading_day(d):
    """미국 정규장이 열리는 날: 월~금이면서 휴장일 표에 없는 날"""
    if d.weekday() >= 5:
        return False
    return d.strftime("%m-%d") not in US_CLOSED.get(d.year, "").split()


def last_session_date(now=None):
    """지금 기준 마지막으로 끝난 미국 정규장 날짜 (주말·휴장일 제외)"""
    e = (now or now_kst()).astimezone(ET)
    d = e.date()
    if e.weekday() >= 5 or (e.hour, e.minute) < (16, 0):
        d -= timedelta(days=1)
    while not is_trading_day(d):
        d -= timedelta(days=1)
    return d


def next_session_date(sheet_date):
    """표 날짜 다음으로 장이 열리는 미국 날짜 (주말·휴장일 제외)"""
    d = sheet_date + timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return d


def price_label(sheet_or_date):
    """사용자용 가격표 표기: '프라이버시 M/D'. 글 제목 날짜 = 종가일 다음 거래일.
    시트면 us_date(YYYYMMDD)에서, 날짜 문자열이면 next_session_date()로 유도한다.
    us_date가 없고 날짜도 못 읽으면 날짜 문자열 그대로 돌려준다 (표기만, 계산·주문 불변)."""
    if isinstance(sheet_or_date, dict):
        us = sheet_or_date.get("us_date") or ""
        d = sheet_or_date.get("date") or ""
    else:
        us = ""
        d = str(sheet_or_date or "")
    if re.fullmatch(r"\d{8}", us):
        return f"프라이버시 {int(us[4:6])}/{int(us[6:8])}"
    try:
        nxt = next_session_date(datetime.strptime(d, "%Y-%m-%d").date())
        return f"프라이버시 {nxt.month}/{nxt.day}"
    except Exception:
        return d


def fmt_money(x):
    return f"${x:,.2f}"


# ---------------------------------------------------------- 텔레그램
class TG:
    def __init__(self):
        own = load(FANDING_TG_CFG, {})
        c = own if own.get("token") else load(TELEGRAM_CFG, {})
        self.own = bool(own.get("token"))        # 팬딩 전용 봇이면 이 프로그램이 직접 메시지를 받음
        self.token, self.chat = c.get("token"), str(c.get("chat_id", ""))

    def buttons(self, msg_id, rows):
        if not msg_id:
            return
        try:
            self._post("editMessageReplyMarkup", {"chat_id": self.chat, "message_id": msg_id,
                                                  "reply_markup": {"inline_keyboard": rows or []}})
        except Exception:
            pass

    def answer(self, cb_id, text=""):
        try:
            self._post("answerCallbackQuery", {"callback_query_id": cb_id, "text": text[:180]})
        except Exception:
            pass

    def updates(self, offset, timeout=15):
        q = {"timeout": timeout, "allowed_updates": json.dumps(["message", "callback_query"])}
        if offset:
            q["offset"] = offset
        url = f"{TELEGRAM_API}/bot{self.token}/getUpdates?" + urllib.parse.urlencode(q)
        with urllib.request.urlopen(url, timeout=timeout + 10) as r:
            return json.load(r).get("result", [])

    def _post(self, method, payload):
        req = urllib.request.Request(f"{TELEGRAM_API}/bot{self.token}/{method}", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r).get("result", {})

    def send(self, text, rows=None, keyboard=None):
        if keyboard and not rows:
            remember_menu(keyboard)     # 지금 화면의 하단 키보드가 P/VR6 중 무엇인지 기억 (같은 글자 버튼 구분용)
        p = {"chat_id": self.chat, "text": text[:3900], "parse_mode": "HTML", "disable_web_page_preview": True}
        if rows:
            p["reply_markup"] = {"inline_keyboard": rows}
        elif keyboard:   # 채팅창 아래에 계속 떠 있는 버튼
            p["reply_markup"] = {"keyboard": keyboard, "resize_keyboard": True, "is_persistent": True}
        try:
            return self._post("sendMessage", p)
        except Exception as e:
            print("텔레그램 전송 실패:", e, flush=True); return {}

    def photo(self, path, caption, rows=None):
        b = uuid.uuid4().hex
        fields = {"chat_id": self.chat, "caption": caption[:1000], "parse_mode": "HTML"}
        if rows:
            fields["reply_markup"] = json.dumps({"inline_keyboard": rows})
        parts = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="photo"; filename="sheet.jpg"\r\n'
                     f'Content-Type: image/jpeg\r\n\r\n'.encode() + Path(path).read_bytes() + b"\r\n")
        parts.append(f"--{b}--\r\n".encode())
        req = urllib.request.Request(f"{TELEGRAM_API}/bot{self.token}/sendPhoto", data=b"".join(parts), method="POST",
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r).get("result", {})
        except Exception as e:
            print("사진 전송 실패:", e, flush=True)
            return self.send(caption, rows)

    def edit(self, msg_id, text, rows=None):
        """보낸 글을 고쳐 씀 (환전 금액 고르기 화면). 고쳤거나 내용이 같으면 True, 안 되면 False"""
        if not msg_id:
            return False
        try:
            self._post("editMessageText", {"chat_id": self.chat, "message_id": msg_id, "text": text[:3900],
                                           "parse_mode": "HTML", "disable_web_page_preview": True,
                                           "reply_markup": {"inline_keyboard": rows or []}})
            return True
        except urllib.error.HTTPError as e:
            try:
                return "not modified" in e.read().decode("utf-8", "ignore")
            except Exception:
                return False
        except Exception:
            return False

    def clear_buttons(self, msg_id):
        if not msg_id:
            return
        try:
            self._post("editMessageReplyMarkup", {"chat_id": self.chat, "message_id": msg_id,
                                                  "reply_markup": {"inline_keyboard": []}})
        except Exception:
            pass


# ---------------------------------------------------------- Gemini 판독
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "close_date": {"type": "STRING", "description": "종가날짜 YYYY-MM-DD"},
        "close": {"type": "NUMBER", "description": "종가"},
        "avg_price": {"type": "NUMBER", "description": "보유 평단"},
        "holding_qty": {"type": "INTEGER", "description": "현재 보유 개수"},
        "cycle": {"type": "STRING", "description": "현사이클 차수 (예: 33차)"},
        "cycle_start_date": {"type": "STRING", "description": "현사이클시작 날짜 (예: 10/2)"},
        "prev_trade_qty": {"type": "INTEGER", "description": "직전 매매 개수"},
        "cycle_start_usd": {"type": "NUMBER", "description": "현사이클 시작 $"},
        "cash_usd": {"type": "NUMBER", "description": "잔금 $"},
        "realized_today_usd": {"type": "NUMBER", "description": "당일실현 $ (비어 있으면 생략)"},
        "cycle_realized_usd": {"type": "NUMBER", "description": "현사이클 실현수익 $ (음수 가능)"},
        "total_return_pct": {"type": "NUMBER", "description": "올해 총 수익률 % 숫자만"},
        "total_realized_usd": {"type": "NUMBER", "description": "올해 누적실현수익"},
        "buys": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "price": {"type": "NUMBER"}, "qty": {"type": "INTEGER"}}, "required": ["price", "qty"]}},
        "sells": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "price": {"type": "NUMBER"}, "qty": {"type": "INTEGER"}}, "required": ["price", "qty"]}},
    },
    "required": ["close_date", "close", "buys", "sells"],
}
COMBINED_SCHEMA = {"type": "OBJECT", "properties": dict(SCHEMA["properties"], is_price_sheet={"type": "BOOLEAN"},
                                                        reason={"type": "STRING"}),
                   "required": ["is_price_sheet", "close_date", "close", "buys", "sells"]}

PROMPTS = [
    "이 이미지는 미국주식 매매 가격표(표)입니다. 표에 적힌 숫자만 그대로 옮겨 적으세요. 추측하지 마세요.\n"
    "- 'Limit Vwap 매수가 / 개수' 칸의 각 줄 → buys (비어 있는 줄은 넣지 않음)\n"
    "- 'Limit Vwap 매도가 / 개수' 칸의 각 줄 → sells (위에서 아래 순서, 비어 있는 줄은 넣지 않음)\n"
    "- 종가날짜(예: 2026. 10. 22 → 2026-10-22), 종가, 보유 평단, 현재 보유 개수, 현사이클 차수\n"
    "- 현사이클시작 날짜, 직전 매매 개수, 현사이클 시작 $, 잔금 $, 당일실현 $, 현사이클 실현수익 $, 총 수익률 %, 누적실현수익 (있는 것만)\n"
    "가격은 소수점까지 정확히, 개수는 정수로 적으세요.",
    "Transcribe this trading price sheet exactly. Do not guess or compute anything.\n"
    "buys = every filled row under the BUY table (매수가, 개수). sells = every filled row under the SELL table "
    "(매도가, 개수), top to bottom. Skip empty rows. close_date = 종가날짜 as YYYY-MM-DD. close = 종가. "
    "avg_price = 보유 평단. holding_qty = 현재 보유 개수. cycle = 현사이클 차수. Copy every decimal digit exactly.",
]


CLASSIFY_SCHEMA = {"type": "OBJECT", "properties": {
    "is_price_sheet": {"type": "BOOLEAN"}, "reason": {"type": "STRING"}}, "required": ["is_price_sheet"]}
CLASSIFY_PROMPT = ("이 이미지가 미국주식 매매 '가격표'인지 판단하세요. 가격표의 특징: 'Limit Vwap' 제목 아래 "
                   "'매수가/개수' 표와 '매도가/개수' 표, 그리고 '종가날짜', '종가', '보유 평단' 칸이 숫자와 함께 있음. "
                   "안내문·공지·차트·광고·설명 이미지는 가격표가 아닙니다.")


def _vision_json(text, schema):
    """Only accept a complete final JSON object with the required fields."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I).strip()
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        raise RuntimeError("최종 JSON이 비었거나 불완전함") from None
    if not isinstance(value, dict) or any(k not in value for k in schema.get("required", [])):
        raise RuntimeError("최종 JSON 필수 항목 누락")
    return value


def _vision_error(exc):
    # Never expose provider response bodies, credentials or input image data.
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} (모델·키·권한·한도 확인)"
    if isinstance(exc, (TimeoutError, OSError)):
        return "연결 오류 또는 시간 초과"
    return str(exc)[:120] if isinstance(exc, RuntimeError) else type(exc).__name__


def _gemini(img_bytes, prompt, schema, max_tokens=2048):
    g = load(GEMINI_CFG, {})
    key = g.get("api_key")
    if not key:
        raise RuntimeError("Gemini 키 없음 (/etc/bot-office/gemini.json)")
    mime = "image/png" if img_bytes[:4] == b"\x89PNG" else ("image/webp" if img_bytes[:4] == b"RIFF" else "image/jpeg")
    payload = {
        "contents": [{"parts": [{"inline_data": {"mime_type": mime, "data": base64.b64encode(img_bytes).decode()}},
                                {"text": prompt}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                             "responseSchema": schema, "maxOutputTokens": max(max_tokens, 8192)},
    }
    c = cfg()
    tries = [c["gemini_model"], c.get("gemini_fallback") or c["gemini_model"], c.get("gemini_fallback") or c["gemini_model"]]
    last = None
    for i, model in enumerate(tries):
        gc = payload["generationConfig"]
        if model.startswith("gemini-3"):
            gc["thinkingConfig"] = {"thinkingLevel": "low"}
        else:
            gc.pop("thinkingConfig", None)
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                     data=json.dumps(payload).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                d = json.load(r)
            try:
                import gemini_usage
                gemini_usage.record(d, model)
            except Exception as usage_error:
                print("Gemini usage record failed:", type(usage_error).__name__, flush=True)
            cand = (d.get("candidates") or [{}])[0]
            finish = cand.get("finishReason", "UNKNOWN")
            if finish not in ("STOP",):
                raise RuntimeError(f"Gemini 판독 중단 ({finish})")
            text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []) if not p.get("thought"))
            try:
                return _vision_json(text, schema)
            except RuntimeError:
                raise RuntimeError("Gemini 최종 JSON이 비었거나 불완전함") from None
        except RuntimeError as e:
            last = e
            if "MAX_TOKENS" in str(e):
                gc["maxOutputTokens"] = min(16384, gc["maxOutputTokens"] * 2)
            elif "JSON" not in str(e):
                raise
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429:
                raise RuntimeError("Gemini API 사용 한도 초과(429) — 앱 요금제와 API 한도는 별개")
            if e.code not in (500, 502, 503, 504):
                raise
        except (TimeoutError, OSError) as e:      # 시간초과·연결 끊김
            last = e
        print(f"Gemini 바쁨({type(last).__name__}) → {[5, 15, 0][i]}초 뒤 다시 ({model})", flush=True)
        time.sleep([5, 15, 0][i])
    else:
        raise RuntimeError("Gemini 응답 실패: " + _vision_error(last))


def _env_key(name):
    try:
        for line in AI_ENV.read_text(encoding="utf-8").splitlines():
            k, _, v = line.strip().partition("=")
            if k.strip() == name:
                return v.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def _schema_hint(schema):
    props = schema.get("properties", {})
    return "{" + ", ".join(f'"{k}": {v.get("type", "").lower()}' for k, v in props.items()) + "}"


def _deepseek(img_bytes, prompt, schema, max_tokens=2048, _again=False):
    key = _env_key("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("DeepSeek 키 없음 (/etc/bot-office/ai.env 의 DEEPSEEK_API_KEY)")
    mime = "image/png" if img_bytes[:4] == b"\x89PNG" else ("image/webp" if img_bytes[:4] == b"RIFF" else "image/jpeg")
    text = (prompt + "\n\n반드시 아래 형식의 JSON 객체 하나만 출력하세요. 설명·코드블록 없이.\n" + _schema_hint(schema)
            + "\nbuys/sells 는 [{\"price\": 숫자, \"qty\": 정수}] 배열입니다." * ("buys" in schema.get("properties", {})))
    if _again:
        text = "중요: 이번에는 설명 없이 JSON 객체 하나만, 반드시 { 로 시작해서 } 로 끝나게 출력하세요.\n\n" + text
    body = {"model": cfg()["deepseek_model"], "temperature": 0, "max_tokens": max(max_tokens, 6000),
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64," + base64.b64encode(img_bytes).decode()}}]}]}
    last = None
    for i in range(3):
        req = urllib.request.Request("https://api.deepseek.com/chat/completions", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.load(r)
            break
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"DeepSeek 오류 HTTP {e.code}")
        except (TimeoutError, OSError) as e:
            last = e
        time.sleep([5, 15, 0][i])
    else:
        raise RuntimeError(f"DeepSeek 응답 없음: {last}")
    msg = (d.get("choices") or [{}])[0].get("message") or {}
    finish = (d.get("choices") or [{}])[0].get("finish_reason")
    try:
        if finish != "stop":
            raise RuntimeError("DeepSeek 판독 중단")
        return _vision_json(msg.get("content") or "", schema)
    except RuntimeError:
        if not _again:
            return _deepseek(img_bytes, prompt, schema, max_tokens, _again=True)
        raise RuntimeError("DeepSeek 최종 JSON이 비었거나 불완전함 (추론 내용은 주문값으로 사용 안 함)") from None


PROVIDERS = {"gemini": _gemini, "deepseek": _deepseek}


def vision(img_bytes, prompt, schema, max_tokens=2048, avoid=""):
    """그날 되는 AI 로 이미지 판독. 실패하면 다음 AI 로 넘어가고, 성공한 AI 를 오늘 먼저 쓰도록 기억"""
    order = [p for p in cfg().get("vision_order", ["gemini", "deepseek"]) if p in PROVIDERS]
    today = now_kst().date().isoformat()
    st = load(STATE, {})
    best = (st.get("vision_today") or {})
    if best.get("date") == today and best.get("provider") in order:
        order.remove(best["provider"]); order.insert(0, best["provider"])
    if "gemini" in order:
        order.remove("gemini"); order.insert(0, "gemini")
    if avoid in order and len(order) > 1:          # 교차 확인: 방금 쓴 AI 는 맨 뒤로
        order.remove(avoid); order.append(avoid)
    errors = []
    for prov in order:
        try:
            r = PROVIDERS[prov](img_bytes, prompt, schema, max_tokens)
        except Exception as e:
            errors.append(f"{prov}: {_vision_error(e)}")
            print("판독 AI 실패 →", prov, e, flush=True)
            continue
        with locked_state() as s2:
            s2["vision_last_attempt"] = {"date": today, "at": now_kst().isoformat(), "ok": True,
                                         "provider": prov, "errors": errors}
        if not avoid:
            with locked_state() as s2:
                s2["vision_today"] = {"date": today, "provider": prov, "errors": errors}
        LAST_PROVIDER["name"] = prov
        return r
    with locked_state() as s2:
        s2["vision_last_attempt"] = {"date": today, "at": now_kst().isoformat(), "ok": False, "errors": errors}
    raise RuntimeError("판독 AI 모두 실패 · " + " / ".join(errors))


BRIDGE = HOME / "windows-control.json"
BRIDGE_LOCK = HOME / ".windows-control.lock"


@contextmanager
def bridge_state():
    HOME.mkdir(parents=True, exist_ok=True)
    fd = os.open(BRIDGE_LOCK, os.O_CREAT | os.O_RDWR, 0o660)
    try:
        parent = HOME.stat()
        try:
            os.fchown(fd, parent.st_uid, parent.st_gid)
            os.fchmod(fd, 0o660)
        except PermissionError:
            pass
        with os.fdopen(fd, "a") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            st = load(BRIDGE, {})
            yield st
            save(BRIDGE, st, 0o660)
    finally:
        pass


def fanding_scan_paused(bridge):
    """PC 수집 버전별 중단 정보는 서버에 남긴다. 서버 자동 재요청 차단용."""
    return (bridge.get("scan_gate") or {}).get("policy") in ("waiting_09", "retry_09", "stopped")

# 1.10.3: PC v1.5.4의 1차 실패 대기/09:00 단 1회/영구 정지 게이트; 주문 로직 불변
def request_scan(reason="manual"):
    now = time.time()
    expected = last_session_date().isoformat()
    with bridge_state() as b:
        if fanding_scan_paused(b):
            gate = b.get("scan_gate") or {}
            return ("PC 수집기는 추가 사이트 요청을 받지 않습니다. KST 09:00 재시도 1회만 허용됩니다."
                    if gate.get("policy") in ("waiting_09", "retry_09") else
                    "PC 수집기는 같은 버전에서 정지되었습니다. 코드 업데이트 또는 PC 정지 표시 직접 삭제 전까지 사이트 요청 없음.")
        req = b.get("request") or {}
        if now - req.get("at", 0) < 300:
            return "최근 요청이 대기/처리 중입니다. /진단 으로 확인하세요."
        b["request"] = {"id": uuid.uuid4().hex, "at": now, "expected": expected, "reason": reason}
    return f"윈도우 PC에 사이트 재접속·최신 자료 재판독 요청을 등록했습니다.\n필요 종가일: {expected} (게시일과 다름)\nPC 대기 프로그램 실행 중이면 약30초 내 확인합니다."

def sheet_ready(sheet):
    return bool(sheet and (sheet.get("reads_agree") or sheet.get("status") in
                          ("submitted", "partial", "submitting")))


def pending_live_images():
    """P 수집은 VR6/과거 자료의 판독 대기 때문에 막지 않는다."""
    return sum(1 for image in INBOX.glob("*.img")
               if (lambda meta: meta.get("kind") != "vr6" and meta.get("mode") != "history")(
                   load(image.with_suffix(".json"), {})))


def http_control(h):
    token = cfg().get("upload_token") or ""
    if len(token) < 20 or not hmac.compare_digest(h.headers.get("X-Fanding-Token", "").encode(), token.encode()):
        return h.send(403, {"error": "bad_token"})
    try:
        expected = last_session_date().isoformat()
        ready = sheet_ready(load(STATE, {}).get("sheets", {}).get(expected))
        if h.command == "POST":
            n = int(h.headers.get("Content-Length", "0"))
            if not 0 < n <= 4096:
                return h.send(400, {"error": "bad_size"})
            d = json.loads(h.rfile.read(n))
            stages = {"idle", "connecting", "listing", "images", "uploading", "parsing", "history", "sent", "daily_done", "daily_stopped", "logged_out", "no_posts", "no_image", "error", "server_error"}
            if not isinstance(d, dict) or d.get("stage") not in stages:
                return h.send(400, {"error": "bad_stage"})
            policy = d.get("scan_policy", "legacy")
            if policy not in ("legacy", "first", "waiting_09", "retry_09", "stopped", "ready"):
                return h.send(400, {"error": "bad_scan_policy"})
            with bridge_state() as b:
                b["pc"] = {"at": time.time(), "stage": d["stage"], "version": str(d.get("version", ""))[:20],
                           "request_id": str(d.get("request_id", ""))[:32],
                           "mode": str(d.get("mode", ""))[:10],
                           "run_path": str(d.get("run_path", ""))[:240]}
                b["scan_gate"] = {"policy": policy, "version": str(d.get("version", ""))[:20],
                                  "expected": expected, "at": time.time()}
                req = b.get("request") or {}
                if not ready and policy == "retry_09":
                    now = now_kst()
                    key = str(d.get("version", "")) + ":" + now.date().isoformat() + ":" + expected
                    # 한국시간 09:00 이후, 이 날짜/버전의 재시도 요청을 딱 한 번만 생성한다.
                    if now.hour >= 9 and b.get("retry_09_request_key") != key:
                        b["retry_09_request_key"] = key
                        b["request"] = {"id": uuid.uuid4().hex, "at": time.time(),
                                        "expected": expected, "reason": "retry_09"}
                elif (d.get("want_scan") is True and policy in ("legacy", "first") and not ready
                      and (req.get("expected") != expected or time.time() - req.get("at", 0) > 1800)):
                    b["request"] = {"id": uuid.uuid4().hex, "at": time.time(),
                                    "expected": expected, "reason": "pc_start"}
        with bridge_state() as b:
            req = b.get("request") or {}
            active = req if time.time() - req.get("at", 0) <= 1800 else None
        expected = last_session_date().isoformat()
        sheet = load(STATE, {}).get("sheets", {}).get(expected) or {}
        ready = sheet_ready(sheet)
        return h.send(200, {"ok": True, "request": active, "expected": expected,
                            "ready": ready, "pending_images": pending_live_images()})
    except (ValueError, TypeError):
        return h.send(400, {"error": "bad_json"})
    except OSError:
        return h.send(500, {"error": "control_storage_failed"})

def diagnosis():
    b, st = load(BRIDGE, {}), load(STATE, {})
    pc = b.get("pc") or {}
    age = max(0, int(time.time() - pc.get("at", 0))) if pc.get("at") else None
    expected = last_session_date().isoformat()
    sh = st.get("sheets", {}).get(expected)
    stages = {"idle":"대기", "connecting":"사이트 접속", "listing":"글 목록 탐색", "images":"이미지 다운로드", "uploading":"서버 전송", "parsing":"서버 판독 대기", "history":"과거 자료 수집", "daily_done":"하루 작업 완료·PC 수집기 종료", "daily_stopped":"종료 시각 도달·자료 확인 필요", "sent":"전송 완료", "logged_out":"로그인 필요", "no_posts":"글 목록 없음", "no_image":"이미지 없음", "error":"PC 수집 오류", "server_error":"서버 연결/전송 오류"}
    lines = [f"팬딩 연결 진단 · v{VERSION}", f"필요 종가일: {expected} (월요일은 금요일 종가, 토요일 게시 가능)",
             "윈도우 연결: " + (f"{age}초 전" if age is not None else "새 수집기 연결 기록 없음"),
             "PC 단계: " + stages.get(pc.get("stage"), "미확인"),
             "PC 수집기 버전: " + str(pc.get("version") or "미확인"),
             "PC 실행 파일: " + str(pc.get("run_path") or "미확인(구버전 또는 미연결)"),
             "당일분 가격표: " + (str(sh.get("status")) if sh else "미확보"),
             f"수신함 대기: {len(list(INBOX.glob('*.img')))}장",
             "최근 서버 수신: " + str((b.get("last_received") or {}).get("at", "미확인"))]
    if age is None or age > 180:
        lines.append("확인 위치: 한국 PC 전원·작업 스케줄러·run.bat·서버 control 경로/통신")
        if age is None:
            lines.append("연결 기록이 없으면 구형 수집기 또는 /api/fanding/control 미연결 가능. PC 꺼짐으로 단정할 수 없습니다.")
    lines.append("재접속 요청: /재판독 · 서버는 PC 전원을 켜거나 로그인을 대신할 수 없습니다.")
    return "\n".join(lines)


def recovery_tick(tg):
    now = now_kst()
    auto_window = now.weekday() < 5 and 8 <= now.hour < 12
    latest_request = load(BRIDGE, {}).get("request") or {}
    manual = latest_request.get("reason") == "manual" and time.time() - latest_request.get("at", 0) < 1800
    if not auto_window and not manual:
        return
    expected = last_session_date(now).isoformat()
    st = load(STATE, {})
    sheet = st.get("sheets", {}).get(expected)
    missing = not sheet_ready(sheet)
    b = load(BRIDGE, {})
    pc = b.get("pc") or {}
    req = b.get("request") or {}
    if fanding_scan_paused(b):
        return  # 1.5.4 PC가 진단 1회만 발송: 서버 재요청·중복 진단 둘 다 차단
    if auto_window and missing and time.time() - req.get("at", 0) >= 1800:
        request_scan("missing")
    problem = None
    active_limit = 900 if pc.get("stage") in ("connecting", "listing", "images", "uploading", "history", "parsing") else 180
    if not pc.get("at") or time.time() - pc["at"] > active_limit:
        # 1.8.8: '켜지고 10분 뒤'는 고정 08:00이 아니라 한국 PC 감시가 본 실제 켜진 시각 기준
        mon = pc_monitor_view(now)
        grace = int(cfg().get("pc_collector_grace_min", 10) or 0) * 60
        if mon["online"] and mon["on_for"] is not None and mon["on_for"] < grace and not manual:
            replay("collector_check_waiting", "skipped", "pc_on_under_grace",
                   pc_on_min=mon["on_for"] // 60, grace_min=grace // 60, expected=expected)
            return
        if mon["online"]:
            problem = "PC는 켜져 있음 · 팬딩 수집기 연결 없음: 작업 스케줄러·run.bat 실행 확인"
        elif mon["known"]:
            problem = "PC 연결 확인 안 됨: 한국 PC 감시도 보고 없음 → PC 전원·인터넷 확인"
        else:
            problem = "PC 연결 확인 안 됨: run.bat·스케줄러·서버 control 경로/통신 확인 (PC 전원 꺼짐으로 단정하지 않음)"
    elif pc.get("stage") in ("logged_out", "no_posts", "no_image", "error", "server_error", "daily_stopped"):
        problem = "윈도우 단계 실패: " + pc["stage"] + " · /진단 확인"
    attempt = st.get("vision_last_attempt") or {}
    if missing and attempt.get("date") == now.date().isoformat() and not attempt.get("ok"):
        problem = "서버 AI 판독 실패: /판독 에서 제공자별 오류 확인"
    # v4: 이상이면 즉시 알람, 정상이면 기존 09:00 흐름을 건드리지 않는다.
    # v3의 09:00 일괄 지연을 폐지한다. 08:00 첫 판독에서 이상이 나오면
    # 09:00까지 기다리지 않고 바로 알려서, 09:00 주문 전에 PC를 다시 시작할 시간을 준다.
    # 정상이면 이 함수에서 진단 메시지를 보내지 않는다. 가격표 알림·주문 흐름이 09:00에 그대로 온다.
    if not problem:
        with bridge_state() as control:
            control.pop("pending_diag", None)
            control.pop("diag_sent_key", None)
        return
    if not (missing or manual):
        return
    if problem:
        key = now.date().isoformat() + ":" + problem
        with bridge_state() as control:
            if control.get("alert_key") == key:
                return
            control["alert_key"] = key
        reply = tg.send("🔍 [팬딩 자료 누락 진단]\n" + html.escape(problem) + "\n필요 종가일: " + expected
                        + "\n" + pc_status_lines()
                        + "\n재접속·재수집 요청은 자동 등록됩니다. /재판독 으로도 요청 가능")
        replay("diag_alert", "ok" if isinstance(reply, dict) and reply.get("message_id") else "failed",
               "" if isinstance(reply, dict) and reply.get("message_id") else "telegram_send_failed",
               event_type="user_visible", problem=problem.split(":")[0], expected=expected,
               message_id=(reply or {}).get("message_id") if isinstance(reply, dict) else None)


def pc_monitor_view(now=None):
    """한국 PC 감시(pc-monitor.json): 보고가 살아 있는지, 켜진 지 몇 초인지 (이번 켜짐 기준)"""
    try:
        pc = (load(HOME / "pc-monitor.json", {}) or {}).get("pc") or {}
    except Exception:
        pc = {}
    t = time.time()
    online = bool(pc.get("at") and t - pc["at"] <= 300)
    first = pc.get("first_at")
    on_for = int(t - first) if online and first else None
    return {"known": bool(pc.get("at")), "online": online, "on_for": on_for}


def vision_status():
    st = load(STATE, {})
    today = now_kst().date().isoformat()
    v, attempt = st.get("vision_today") or {}, st.get("vision_last_attempt") or {}
    names = {"gemini": "Gemini", "deepseek": "DeepSeek"}
    lines = [f"팬딩 판독 상태 · v{VERSION}"]
    if v.get("date") == today:
        lines.append("오늘 1차 판독 성공: " + names.get(v.get("provider"), "확인 필요"))
    else:
        lines.append("오늘 1차 판독 성공 기록 없음 (이미지 미수신·중복·실패 가능)")
    if attempt.get("date") == today:
        lines.append("최근 시도: " + str(attempt.get("at", "")) + (" · 성공" if attempt.get("ok") else " · 실패"))
        if attempt.get("errors"):
            lines.append("최근 시도 오류: " + html.escape(" / ".join(attempt["errors"])))
    elif v.get("date"):
        lines.append("마지막 1차 성공일: " + html.escape(str(v["date"])))
    pending = list(INBOX.glob("*.img"))
    lines.append(f"수신함 대기: {len(pending)}장")
    lines.append("기본 순서: " + " → ".join(names.get(p, p) for p in cfg()["vision_order"]))
    return "\n".join(lines)


def read_and_judge(img_bytes):
    """한 번에 '가격표인지 + 숫자 읽기'. (AI판정, 읽은 값, 이유)"""
    prompt = (CLASSIFY_PROMPT + "\n\n가격표가 맞으면 is_price_sheet=true 로 하고 아래 지시대로 숫자를 옮기세요. "
              "아니면 is_price_sheet=false, 숫자 칸은 0 이나 빈 배열로 두세요.\n\n" + PROMPTS[0])
    r = vision(img_bytes, prompt, COMBINED_SCHEMA)
    flag = r.get("is_price_sheet")
    flag = flag if isinstance(flag, bool) else str(flag).strip().lower() in ("true", "yes", "1")
    return flag, normalize(r), str(r.get("reason") or "")[:120]


def judge_sheet(flag, parsed, market=None):
    """가격표로 인정할지. AI 판정 + 숫자 모양 + (있으면) 메리츠 종가 대조"""
    looks = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", parsed.get("close_date") or "")) and (parsed.get("close") or 0) > 0 \
        and bool(parsed.get("buys") or parsed.get("sells"))
    strong = False
    if looks and market and market.get("price"):
        refs = [x for x in (market.get("price"), market.get("prev_close")) if x]
        strong = parsed["close_date"] == last_session_date().isoformat() and \
            any(abs(parsed["close"] - x) / x <= 0.005 for x in refs)
    return (flag and looks) or strong, strong


def is_price_sheet(img_bytes):
    r = vision(img_bytes, CLASSIFY_PROMPT, CLASSIFY_SCHEMA, 512)
    return bool(r.get("is_price_sheet")), str(r.get("reason") or "")[:120]


def gemini_read(img_bytes, prompt, avoid=""):
    return normalize(vision(img_bytes, prompt, SCHEMA, avoid=avoid))


def normalize(p):
    def rows(lst):
        out = []
        for r in lst or []:
            try:
                price, qty = round(float(r["price"]), 4), int(r["qty"])
            except (KeyError, TypeError, ValueError):
                continue
            if price > 0 and qty > 0:
                out.append({"price": price, "qty": qty})
        return out
    date = str(p.get("close_date", "")).strip()
    m = re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", date)
    date = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else date
    num = lambda k: round(float(p[k]), 4) if p.get(k) not in (None, "") else None
    return {"close_date": date, "close": num("close"), "avg_price": num("avg_price"),
            "holding_qty": int(p["holding_qty"]) if p.get("holding_qty") not in (None, "") else None,
            "cycle": str(p.get("cycle") or ""), "buys": rows(p.get("buys")), "sells": rows(p.get("sells")),
            "extra": {k: p.get(k) for k in ("cycle_start_date", "prev_trade_qty", "cycle_start_usd", "cash_usd",
                                            "realized_today_usd", "cycle_realized_usd", "total_return_pct",
                                            "total_realized_usd") if p.get(k) not in (None, "")}}


def log_history(kind, data):
    """매매 규칙 분석용 영구 기록 (한 줄 = 한 사건). 실패해도 매매에는 영향 없음"""
    try:
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        with open(HISTORY, "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": kind, "at": now_kst().isoformat(), **data}, ensure_ascii=False) + "\n")
    except Exception as e:
        print("기록 실패:", e, flush=True)


def replay(event, outcome, reason="", event_type="decision", **fields):
    """start.md 2절: 서비스 로그에 한 줄 JSON. 금액·식별자는 넣지 않는다."""
    try:
        now = datetime.now(timezone.utc)
        print(json.dumps({"ts_utc": now.isoformat(timespec="seconds"),
                          "ts_kst": now.astimezone(KST).isoformat(timespec="seconds"),
                          "service": "fanding", "actor": "scheduler", "event_type": event_type,
                          "event": event, "outcome": outcome, "reason": reason, "version": VERSION, **fields},
                         ensure_ascii=False), flush=True)
    except Exception:
        pass


def core(p):
    return (p["close_date"], p["close"], tuple((r["price"], r["qty"]) for r in p["buys"]),
            tuple((r["price"], r["qty"]) for r in p["sells"]))


# ---------------------------------------------------------- 안전점검
def check_rows(rows, mult):
    """1.14.4 검산 메시지용 줄 표시 — 배수 곱한 뒤 수량 (알림·주문 수량과 같은 기준)"""
    return ", ".join(f"{r['price']:g} × {r['qty'] * mult}주" for r in rows)


def sell_ref(sheet, market=None):
    """1.14.4 매도가 상한 기준: (설명, 상한) 또는 None.
    ① 직전 가격표(종가일이 이번보다 앞선 가장 최근 표 = 어제·직전 회차)의 최고 매도가 +10%
    ② 없으면 보유 평단(표 → 계좌) × 2   ③ 둘 다 없으면 None"""
    p = sheet["parsed"]
    cur = str(p.get("close_date") or "")
    try:
        sheets = load(STATE, {}).get("sheets") or {}
    except Exception:
        sheets = {}
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", cur):
        for d in sorted(sheets, reverse=True):
            prev = (sheets[d] or {}).get("parsed") or {}
            if d < cur and prev.get("sells"):
                top = max(float(r["price"]) for r in prev["sells"])
                return f"직전 가격표 {d} 최고 매도가 {top:g} +10%", round(top * 1.10, 4)
    for name, avg in (("표 보유 평단", p.get("avg_price")), ("계좌 평단", (market or {}).get("avg"))):
        try:
            avg = float(avg)
        except (TypeError, ValueError):
            continue
        if avg > 0:
            return f"{name} {avg:g} ×2", round(avg * 2.0, 4)
    return None


def run_checks(sheet, mult, market=None):
    """[(통과?, 설명)] 과 자동주문 가능 여부. market = {'price','prev_close','holding','sellable','exch_id'}"""
    c = cfg()
    p = sheet["parsed"]
    out = []
    add = lambda ok, msg: out.append({"ok": bool(ok), "msg": msg})

    add(sheet.get("reads_agree"), "AI 두 번 판독 결과 일치" if sheet.get("reads_agree")
        else "AI 두 번 판독 결과가 다르거나 확인 판독 실패 → 숫자 꼭 확인")
    exp = last_session_date().isoformat()
    add(p["close_date"] == exp, f"종가날짜 {p['close_date']} (오늘 기대값 {exp})")
    if not p["buys"] and not p["sells"]:
        add(False, "주문 줄을 하나도 못 읽음")
    close = p.get("close") or 0
    if market and market.get("price"):
        refs = [x for x in (market["price"], market.get("prev_close")) if x]
        ok = close and any(abs(close - x) / x <= 0.003 for x in refs)
        add(ok, f"표의 종가 {close} ↔ 메리츠 시세 {' / '.join(str(x) for x in refs)}")
    else:
        add(False, "메리츠 시세 확인 실패 → 종가 대조 못 함")
    if close:
        bad_b = [r for r in p["buys"] if not 0.80 * close <= r["price"] <= 1.10 * close]
        add(not bad_b, "매수가 범위 정상 (종가 -20%~+10%)" if not bad_b else f"이상한 매수가: {check_rows(bad_b, mult)}")
        # 1.14.4: 매도 상한 = max(종가 2배, 기준 상한). 하한(종가 -10%)은 그대로
        low_s = [r for r in p["sells"] if r["price"] < 0.90 * close]
        high = [r for r in p["sells"] if r["price"] > 2.0 * close]
        ref = sell_ref(sheet, market) if high else None
        up = max(2.0 * close, ref[1]) if ref else 2.0 * close
        high_bad = [r for r in high if r["price"] > up]
        if low_s:
            add(False, f"이상한 매도가 (종가 -10% 아래): {check_rows(low_s, mult)}")
        if high and not ref:
            add(False, f"매도가 기준 없음, 확인 필요: {check_rows(high, mult)} (종가 2배 {2.0 * close:g} 초과 · 직전 가격표·평단 없음)")
        elif high_bad:
            add(False, f"이상한 매도가: {check_rows(high_bad, mult)} (상한 {up:g} · 기준 {ref[0]})")
        if not low_s and (not high or (ref and not high_bad)):
            add(True, "매도가 범위 정상 (종가 -10%~+100%)" if not high else
                f"매도가 범위 정상 (종가 -10% ~ 상한 {up:g} · 기준 {ref[0]})")
    bad_q = [r for r in p["buys"] + p["sells"] if not 1 <= r["qty"] <= 500]
    add(not bad_q, "개수 범위 정상" if not bad_q else f"이상한 개수: {bad_q}")
    buy_total = sum(r["price"] * r["qty"] * mult for r in p["buys"])
    cq = int(sheet.get("catchup_qty") or 0)
    cp = sheet.get("catchup_price")
    cu_note = ""
    if cq > 0 and cp is not None:
        buy_total += float(cp) * cq
        cu_note = f" · 따라잡기 {cq}주 × {cp:g} 포함"
    add(buy_total <= float(c["max_buy_usd"]), f"매수 총액 {fmt_money(buy_total)} (한도 {fmt_money(float(c['max_buy_usd']))}){cu_note}")
    sell_qty = sum(r["qty"] * mult for r in p["sells"])
    if market and market.get("sellable") is not None:        # 1.9.0: 잔고 차이로 막지 않음
        s_ok = market["sellable"]
        add(True, f"매도 합계 {sell_qty}주 ≤ 매도가능 {s_ok}주" if sell_qty <= s_ok else
            f"매도가능 {s_ok}주 < 표 매도 {sell_qty}주 → 가장 높은 매도가부터 {sell_qty - s_ok}주 줄여 주문")
    elif sell_qty:
        add(True, "잔고 조회 실패 → 매도는 표 수량 그대로 (증권사가 거절하면 그 줄만 실패)")
    if market and market.get("holding") is not None and p.get("holding_qty"):
        add(True, f"참고: 표 보유 {p['holding_qty']}×{mult}={p['holding_qty'] * mult}주 / 내 계좌 {market['holding']}주")
    if not (cfg().get("exch_id") or (market or {}).get("exch_id") or seen_exch(cfg()["symbol"])):
        add(False, "거래소 번호를 모름 (설정 exch_id 필요)")
    auto_ok = all(x["ok"] for x in out)
    return out, auto_ok


def account_snapshot(client=None):
    snap = {"account_at": now_kst().isoformat()}
    try:
        if client is None:
            from meritz_client import Meritz
            client = Meritz()
    except Exception:
        return snap
    try:
        hold, sellable, exch, avg = client.holding(cfg()["symbol"])
        snap.update(holding=hold, sellable=sellable, exch_id=exch, avg=avg)
        remember_exch(cfg()["symbol"], exch)
    except Exception:
        pass
    try:
        snap["usd_cash"] = client.usd_cash()
    except Exception:
        pass
    try:
        snap["usd_est"] = client.usd_estimated()
    except Exception:
        pass
    return snap


def account_lines(sheet, snapshot=None):
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
    market = (sheet.get("market") or {}) if snapshot is None else snapshot
    def number(value):
        try:
            if value is None or isinstance(value, bool): return None
            n = Decimal(str(value))
            return n if n.is_finite() else None
        except (InvalidOperation, ValueError):
            return None
    mult = number(sheet.get("mult"))
    need = sum((Decimal(str(price)) * qty for side, price, qty in order_lines(sheet) if side == "buy"), Decimal(0))
    cash = number(market.get("usd_cash"))
    est = number(market.get("usd_est"))
    cash_gap = max(Decimal(0), need - cash) if cash is not None else None
    est_gap = max(Decimal(0), need - est) if est is not None else None
    est_surplus = max(Decimal(0), est - need) if est is not None else None
    # 사용자 결정(2026-10-28): 환전 판단 기준은 추정 예수금. 예수금 기준 부족은 참고로만 표시한다.
    def whole(x):   # 소수점 첫째 자리에서 반올림한 정수, 천 단위 쉼표
        return f"${x.quantize(Decimal(1), rounding=ROUND_HALF_UP):,}"
    lines = ["\n💰 [달러]",
             f"· {whole(est)} 보유 달러" if est is not None else "· 보유 달러: 조회 불가",
             f"· {whole(need)} 표 매수 필요 달러",
             f"· {whole(est_gap)} 환전 필요 달러" if est_gap is not None else "· 환전 필요 달러: 계산 보류"]
    target = number(sheet["parsed"].get("holding_qty"))
    actual = number(market.get("holding"))
    lines.append("\n🏛️ [보유 수량 비교]")
    if target is None or mult is None or actual is None:
        lines.append("· 차이 계산 보류: 표 보유 개수 또는 계좌 수량 확인 필요")
    else:
        expected = target * mult
        difference = actual - expected
        lines.append(f"· 표 {target:g}주 × {mult:g} = {expected:g}주 / 실제 {actual:g}주")
        lines.append("· 차이: " + (f"{difference:+g}주 (실제 보유가 {abs(difference):g}주 {'많음' if difference > 0 else '적음'})" if difference else "0주 (일치)"))
    return lines


def market_snapshot():
    """메리츠에서 시세·잔고. 실패해도 None 대신 부분 정보"""
    c = cfg()
    snap = {}
    try:
        from meritz_client import Meritz
        m = Meritz()
    except Exception as e:
        snap["error"] = f"메리츠 설정 오류: {e}"; return snap
    try:
        pr = m.price(c["symbol"], c["price_market"])
        snap.update(price=pr["price"], prev_close=pr["prev_close"])
    except Exception as e:
        snap["error"] = f"시세: {e}"
    try:
        hold, sellable, exch, avg = m.holding(c["symbol"])
        snap.update(holding=hold, sellable=sellable, exch_id=exch, avg=avg)
        remember_exch(c["symbol"], exch)
    except Exception as e:
        snap["error"] = (snap.get("error", "") + f" / 잔고: {e}").strip(" /")
    try:
        snap["usd_cash"] = m.usd_cash()
    except Exception:
        pass
    try:
        snap["usd_est"] = m.usd_estimated()
    except Exception:
        pass
    snap["account_at"] = now_kst().isoformat()
    return snap


# ---------------------------------------------------------- 알림 만들기
def deadlines(sheet):
    c = cfg()
    us = datetime.strptime(sheet["us_date"], "%Y%m%d").date()
    h, m = hm(c["cutoff_et"])
    cutoff = datetime(us.year, us.month, us.day, h, m, tzinfo=ET).astimezone(KST)
    return (cutoff - timedelta(minutes=int(c["alarm_before_min"])),
            cutoff - timedelta(minutes=int(c["auto_before_min"])), cutoff)


def cap_sells(lines, sellable):
    """매도 합계가 매도가능보다 많으면 가장 높은 매도가 줄부터 모자란 만큼 줄임. 줄 순서·개수는 그대로(0 가능)"""
    if sellable is None:
        return list(lines), 0
    short = sum(q for s, _, q in lines if s == "sell") - int(sellable)
    if short <= 0:
        return list(lines), 0
    out, cut = list(lines), 0
    for i in sorted((i for i, (s, _, _) in enumerate(out) if s == "sell"), key=lambda i: -out[i][1]):
        if short <= 0:
            break
        s, pr, q = out[i]
        d = min(q, short)
        out[i] = (s, pr, q - d)
        short -= d; cut += d
    return out, cut


# ---------------------------------------------------------- 배수 맞추기 (따라잡기 매수, v1.5.1)
CATCHUP_DAY_PRESETS = (5, 10, 20)


def _catchup_int(value):
    """수량·배수를 정수로. 없거나 이상하면 None."""
    try:
        if value is None or isinstance(value, bool):
            return None
        return int(float(str(value)))
    except (TypeError, ValueError):
        return None


def catchup_plan(st):
    """활성 배수 맞추기 계획 dict. 없으면 None."""
    p = (st or {}).get("catchup_plan")
    return p if isinstance(p, dict) and p.get("active") else None


def catchup_gap(sheet, mult, market):
    """부족분 = 표 보유 × 목표 배수 − 실제 보유. 표 보유·실제 보유가 없으면 None."""
    target = _catchup_int((sheet.get("parsed") or {}).get("holding_qty"))
    actual = _catchup_int((market or {}).get("holding"))
    m = _catchup_int(mult)
    if target is None or actual is None or m is None:
        return None
    return target * m - actual


def catchup_lowest_buy_price(sheet):
    """표 매수 줄 중 가장 낮은 가격. 매수 줄이 없으면 None."""
    buys = (sheet.get("parsed") or {}).get("buys") or []
    if not buys:
        return None
    try:
        return min(float(r["price"]) for r in buys)
    except (TypeError, ValueError, KeyError):
        return None


def catchup_daily_qty(plan, gap):
    """그날 따라잡기 수량. gap: 오늘 부족분. 마지막 예정일에도 하루치만 사고,
    남은 나머지는 예정일이 끝난 다음 날에 한 번에 산다 (하루 더)."""
    if gap is None or gap <= 0:
        return 0
    daily = int(plan.get("daily") or 0)
    if daily <= 0:
        return 0
    if int(plan.get("applied", 0)) >= int(plan.get("days", 1)):
        # 예정일 이후: 남은 나머지를 한 번에 산다 (미체결 등으로 더 남았으면 나머지씩 나눠서)
        rem = int(plan.get("remainder") or 0)
        return min(rem if rem > 0 else daily, gap)
    return min(daily, gap)


def apply_catchup_to_sheet(st, sheet, market):
    """그날 시트에 따라잡기 수량·가격을 한 번만 계산해서 저장한다.
    이미 저장돼 있으면(재판독 등) 그대로 둔다. 계획이 없거나 부족분이 없거나 매수 줄이 없으면 저장하지 않는다.
    반환: (qty, price, ended). ended=True면 부족분이 없어 계획이 끝나서 지웠다는 뜻."""
    if sheet.get("catchup_qty") is not None:
        return int(sheet.get("catchup_qty") or 0), sheet.get("catchup_price"), False
    plan = catchup_plan(st)
    if not plan:
        return 0, None, False
    mult = int(plan.get("target_mult") or sheet.get("mult") or 0)
    gap = catchup_gap(sheet, mult, market)
    if gap is None:
        return 0, None, False
    if gap <= 0:
        # 부족분이 없음 → 계획 종료 (알림은 호출한 쪽에서 보낸다)
        st.pop("catchup_plan", None)
        return 0, None, True
    price = catchup_lowest_buy_price(sheet)
    if price is None:
        return 0, None, False  # 매수 줄이 없어서 오늘은 못 함
    qty = catchup_daily_qty(plan, gap)
    if qty <= 0:
        return 0, None, False
    sheet["catchup_qty"] = int(qty)
    sheet["catchup_price"] = float(price)
    plan["applied"] = int(plan.get("applied", 0)) + 1
    return int(qty), float(price), False


def clear_catchup_from_sheet(sheet):
    """시트에 저장된 그날 따라잡기 수량·가격을 지운다 (계획 중단 시)."""
    sheet.pop("catchup_qty", None)
    sheet.pop("catchup_price", None)


def raw_lines(sheet):
    mult = sheet["mult"]
    p = sheet["parsed"]
    return ([("buy", r["price"], r["qty"] * mult) for r in p["buys"]] +
            [("sell", r["price"], r["qty"] * mult) for r in p["sells"]])


def order_lines(sheet, keep_zero=False):
    """실제로 넣을 주문. 매도가능이 모자라면 가장 높은 매도가부터 줄인 수량.
    배수 맞추기: 그날 시트에 저장된 따라잡기 수량을 가장 낮은 매수가 줄에 더한다.
    (저장된 값만 써서 재시도·재예약 때도 같은 수량 → 중복주문 방지. 표 주문 계산은 그대로.)"""
    lines, _ = cap_sells(raw_lines(sheet), (sheet.get("market") or {}).get("sellable"))
    cq = int(sheet.get("catchup_qty") or 0)
    cp = sheet.get("catchup_price")
    if cq > 0 and cp is not None:
        buys = [(i, pr) for i, (s, pr, q) in enumerate(lines) if s == "buy"]
        if buys:
            bi, bpr = min(buys, key=lambda t: t[1])
            if abs(float(bpr) - float(cp)) < 1e-6:
                s, pr, q = lines[bi]
                lines[bi] = (s, pr, q + cq)
            # 저장된 가격과 안 맞으면(재판독으로 가격 변경) 그날 따라잡기를 넣지 않는다
    return lines if keep_zero else [x for x in lines if x[2] > 0]


EXCH_SEEN = HOME / "exch_seen.json"


def remember_exch(symbol, exch):
    """잔고에서 알아낸 거래소 번호 저장 (0주가 돼도 쓰도록)"""
    try:
        if exch and load(EXCH_SEEN, {}).get(symbol) != exch:
            d = load(EXCH_SEEN, {}); d[symbol] = exch; save(EXCH_SEEN, d)
    except Exception as e:
        print("거래소 번호 저장 실패:", e, flush=True)


def seen_exch(symbol):
    return load(EXCH_SEEN, {}).get(symbol)


def sheet_text(sheet, head="📋 [팬딩 가격표 도착]"):
    c = cfg()
    p, mult = sheet["parsed"], sheet["mult"]
    alarm, auto, cutoff = deadlines(sheet)
    us = datetime.strptime(sheet["us_date"], "%Y%m%d")
    L = [head, f"· {c['symbol']} · {html.escape(p['close_date'])} 종가 {p['close']} · {html.escape(p.get('cycle') or '')}",
         f"📐 배수 ×{mult} · 주문일(미국) {us:%m/%d} · Limit VWAP 예약 · {RESERVE_NAMES.get(str(c.get('reserve_time', '2')), '')} 발주"]
    lines = list(zip(raw_lines(sheet), order_lines(sheet, keep_zero=True)))
    for side_name, side in (("매수", "buy"), ("매도", "sell")):
        rows = [(price, qty, rq) for (s, price, rq), (_, _, qty) in lines if s == side]
        if not rows:
            continue
        L.append(f"🛒 [{side_name}]")
        for price, qty, rq in rows:
            cut = f" ← 매도가능 부족으로 {rq}에서 줄임" if qty < rq else ""
            L.append(f"· {price:g} × {qty} → {fmt_money(price * qty)}{cut}")
    cq = int(sheet.get("catchup_qty") or 0)
    cp = sheet.get("catchup_price")
    if cq > 0 and cp is not None:
        L.append(f"📐 배수 맞추기: {cq}주가 가장 낮은 매수가({cp:g})에 포함돼 있어요  {fmt_money(float(cp) * cq)}")
    bad = [x for x in sheet["checks"] if not x["ok"]]
    if bad:
        L.append("\n⚠️ [확인 필요]")
        L += [f"· {html.escape(x['msg'])}" for x in bad]
    else:
        L.append("\n✅ 안전점검 모두 통과")
    sub = datetime(*now_kst().timetuple()[:3], *hm(c["submit_kst"]), tzinfo=KST)
    L.append(f"\n⏰ 주문 접수: 승인 후 {('지금 바로' if now_kst() >= sub else c['submit_kst'] + ' 이후')}")
    mode = auto_mode(c)
    if c["auto_order"] and mode:
        at = auto_mode_time(sheet, mode)
        L.append(f"⏰ {AUTO_MODES[mode]} {at:%H:%M} " +
                 (("자동주문" if sheet["auto_ok"] else "자동주문 안 함(점검 미통과)") if not sheet.get("auto_late")
                  else "자동주문 안 함(시각 지남 · 버튼으로 결정)") + f" · 마감 {cutoff:%m/%d %H:%M}")
    elif c["auto_order"]:
        L.append(f"⏰ 마감 {alarm:%m/%d %H:%M} 알림 → {auto:%H:%M} " +
                 ("자동주문" if sheet["auto_ok"] else "자동주문 안 함(점검 미통과)"))
    else:
        L.append(f"⏰ 마감 {cutoff:%m/%d %H:%M} (자동주문 꺼짐)")
    L += account_lines(sheet)
    return "\n".join(L)


def radar_text(sheet):
    """📡 [P매매 레이더] — 토스 스나이퍼 레이더 형식. 표(sheet)에 있는 값만 씀 (없는 값은 빼).
    판51: [수익금 분리] SGOV 분리분은 코드에 값이 없어서 뺌. [오늘 매매]는 실제 주문 수량(×배수).
    [보유] 평단은 표 평단. [다음 표]는 내일 새벽 5시 판독."""
    p = sheet.get("parsed") or {}
    ex = p.get("extra") or {}
    mult = sheet.get("mult") or 1
    c = cfg()
    season = str(p.get("close_date") or "")[:4] or "-"
    close = p.get("close")
    buys = p.get("buys") or []
    sells = p.get("sells") or []
    buy_n = "매수 없음" if not buys else f"매수 {len(buys)}줄"
    sell_n = "매도 없음" if not sells else f"매도 {len(sells)}줄"
    orders = order_lines(sheet)
    ob = [(pr, q) for (s, pr, q) in orders if s == "buy"]
    os_ = [(pr, q) for (s, pr, q) in orders if s == "sell"]
    ob_s = "없음" if not ob else " · ".join(f"{pr:g}×{q}" for pr, q in ob)
    os_s = "없음" if not os_ else " · ".join(f"{pr:g}×{q}" for pr, q in os_)
    status = STATUS_KO.get(str(sheet.get("status") or ""), str(sheet.get("status") or ""))
    hold = p.get("holding_qty")
    hold_m = f"{int(float(hold) * mult)}주" if hold is not None else "-"
    avg = p.get("avg_price")
    avg_s = f"${float(avg):,.2f}" if avg is not None else "-"
    cash = ex.get("cash_usd")
    cash_s = f"${float(cash):,.2f}" if cash is not None else "-"
    tot = ex.get("total_realized_usd")
    ret = ex.get("total_return_pct")
    nxt = now_kst() + timedelta(days=1)
    L = ["📡 [P매매 레이더] (" + ("🟢 가동중" if c.get("auto_order") else "🔴 꺼짐") + f" · {season} 시즌)",
         (f"📈 SOXL 종가 ${float(close):,.2f}" if close is not None else "📈 SOXL 종가 -")
         + f" · 오늘 표 결과: {buy_n} · {sell_n}",
         f"🛒 [오늘 매매] 매수 {ob_s} · 매도 {os_s}" + (f" · {status}" if status else ""),
         f"🏛️ [보유] {hold_m} · 표 평단 {avg_s} · 잔금 {cash_s}"]
    if tot is not None or ret is not None:
        tot_s = f"+${float(tot):,.2f}" if tot is not None and float(tot) >= 0 else (f"-${abs(float(tot)):,.2f}" if tot is not None else "-")
        ret_s = f"+{float(ret):.2f}%" if ret is not None and float(ret) >= 0 else (f"{float(ret):.2f}%" if ret is not None else "-")
        L.append(f"💰 [시즌 실현수익] {tot_s} · 총수익률 {ret_s}")
    L += [f"🎯 [다음 표] 내일({nxt:%m/%d}) 새벽 5시 판독",
          f"🕐 {now_kst().strftime('%Y-%m-%d %H:%M')} KST"]
    return "\n".join(L)


# ---------------------------------------------------------- 환전 (1.12.0)
# 수동: 💱 환전 → 금액 고르기(버튼) → 확인 화면(아직 실행 아님) → [✅ $XXX 환전 실행] → 완료 화면.
#       /환전 [금액] 은 바로 확인 화면. 실행은 확인 화면의 실행 버튼에서만 (10분 유효 · 실행 직전 환율 1% 초과 변동 중단 ·
#       대기 정보 1회용 = 중복 방지 · 결과 불확실하면 다시 실행 안 함).
# 자동(부족금 자동환전): P 계좌만 · 기본 꺼짐 · 켠 뒤 도착한 가격표만 · 알림을 보낸 뒤 추정 기준 부족이 계산될 때 1회.
#       금액 = 부족 $10 이상 → $10 단위 반올림(5 이상 올림), $0 초과 $10 미만 → $100, $0 이하 → 안 함.
#       멈춤(다시 안 함, 바로 알림): 원화 부족 · 실행 직전 환율 1% 이상 변동 · 같은 회차 이미 함 · 결과 불확실.
FX_TTL_MINUTES = 10
FX_RATE_MAX_CHANGE = None  # (예전 이름 유지)
FX_PRESETS = (100, 300, 500, 1000)   # v1.6.0: 숫자 버튼은 없앰 (입력창으로). 옛 상수는 호환용으로만 남김
FX_STEP, FX_MAX_PICK = 100, 99999
FX_SKIP_STATUS = ("cancelled", "expired")
FX_NO_SHEET = "아직 몰라요 (주문표 없음)"
FX_PICK_CACHE_SEC = 600
_FX_PICK = {}          # 금액 고르기 화면의 계좌 숫자 (메모리에만 둠, 파일에 남기지 않음)
AUTO_FX_ON_LABEL, AUTO_FX_OFF_LABEL = "자동환전 켜짐", "자동환전 꺼짐"


# ---------- v1.6.0: 숫자 입력창 (버튼 대신 숫자를 직접 보냄) · 지금 값 → 새 값 확인 · 이모티콘 없는 글자
_EMOJI_RE = re.compile("(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u25A0-\u25FF\u2300-\u23FF\u2900-\u297F\uFE0F\u200D])+ ?")
import types as _types
# 이 파일이 직접 실행(__main__)돼도, VR6 쪽 import 사본과 같은 대기 정보를 쓰도록 공용 자리에 둔다
_MS = sys.modules.setdefault("_fanding_menu_state", _types.ModuleType("_fanding_menu_state"))
if not hasattr(_MS, "AWAIT"):
    _MS.AWAIT, _MS.CFM = {}, {}
_AWAIT = _MS.AWAIT   # 지금 기다리는 숫자 입력 1개 (메모리만): {"kind": mult|vr6mult|fx|catchup, "ts", ...}
AWAIT_SEC = 600      # 입력 기다리는 시간 (다른 봇 메뉴의 "10분 안"과 같음)
CONFIRM_SEC = 60     # 지금 → 새 값 확인 버튼 유효 시간
_CFM = _MS.CFM       # 확인 대기 (메모리만): {"mult": (n, ts), "vr6mult": (n, ts)}


def _plain(t):
    """예전 하단 키보드(이모티콘 글자)가 폰에 남아 있어도 같은 버튼으로 읽도록 이모티콘만 뺀다"""
    return _EMOJI_RE.sub("", t or "").strip()


def explain_text(name, now, rng, meaning, effect, example):
    """금액·배수 입력 설명 (채팅 본문). 항목: 지금 값 · 넣을 수 있는 값 · 무슨 뜻 · 바꾸면 · 예시"""
    return (f"📐 [{name}]\n지금 값: {now}\n넣을 수 있는 값: {rng}\n무슨 뜻: {meaning}\n"
            f"바꾸면: {effect} (주문은 바로 나가지 않아요)\n새 값을 숫자로 보내 주세요. 예: {example}")


def await_set(kind, **kw):
    _AWAIT.clear(); _AWAIT.update(kind=kind, ts=time.time(), **kw)


def await_handle(tg, t):
    """기다리던 숫자 입력이면 처리하고 True. 숫자가 아니면(버튼·명령) 입력 대기를 풀고 False"""
    if not _AWAIT:
        return False
    aw = dict(_AWAIT)
    if time.time() - aw["ts"] > AWAIT_SEC:
        _AWAIT.clear(); return False
    if not re.fullmatch(r"[\$\d.,\s]+", t or ""):
        _AWAIT.clear(); return False
    kind = aw["kind"]
    if kind in ("mult", "vr6mult", "catchup"):
        hi = 60 if kind == "catchup" else 50
        if not re.fullmatch(r"\d+", t.strip()) or not 1 <= int(t) <= hi:
            tg.send(("거래일 수는 1~60 사이 정수로" if kind == "catchup" else "배수는 1~50 사이 정수로") + " 보내 주세요. (예: " + ("12" if kind == "catchup" else "6") + ")")
            return True
        n = int(t); _AWAIT.clear()
        if kind == "mult":
            mult_confirm(tg, n)
        elif kind == "vr6mult":
            import fanding_vr6
            fanding_vr6.mult_confirm(tg, n)
        else:
            with locked_state() as st:
                catchup_confirm(tg, st, n)
        return True
    if kind == "fx":
        amt = fx_parse_amount(t)
        if amt is None or amt > FX_MAX_PICK:
            tg.send(f"금액은 0 초과 ${FX_MAX_PICK:,} 이하 숫자로 보내 주세요. (예: 1500)")
            return True
        _AWAIT.clear()
        if aw.get("prefix") == "vm":
            import fanding_vr6
            fanding_vr6.fx_show(tg, amount=amt)
        else:
            fx_show_calc(tg, amount=amt, sheet=None)
        return True
    _AWAIT.clear()
    return False


def fx_parse_amount(s):
    """챗 입력 금액 파싱. '$1,933.45', '1933.45', '1933' → Decimal. 아니면 None."""
    from decimal import Decimal, InvalidOperation
    if s is None:
        return None
    cleaned = str(s).replace("$", "").replace(",", "").replace(" ", "").strip()
    if not cleaned:
        return None
    try:
        v = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None
    if not v.is_finite() or v <= 0:
        return None
    return v


def _dec(x):
    from decimal import Decimal, InvalidOperation
    try:
        if x is None or isinstance(x, bool):
            return None
        d = Decimal(str(x).replace(",", ""))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def fx_money(d):
    return f"${d:,.2f}" if d is not None else "조회 불가"


def fx_cb_amount(d):
    """버튼 데이터용 금액 글자 ('300', '123.45')"""
    s = f"{d:.2f}".rstrip("0").rstrip(".")
    return s or "0"


def fx_auto_amount(gap):
    """자동환전 금액 (Decimal) 또는 None. $10 이상 → $10 단위 올림(ceiling, 부족이 남지 않게), $0 초과 $10 미만 → $100"""
    from decimal import Decimal, ROUND_CEILING
    g = _dec(gap)
    if g is None or g <= 0:
        return None
    if g < 10:
        return Decimal(100)
    return (g / 10).quantize(Decimal(1), rounding=ROUND_CEILING) * 10


def fx_current_sheet(st=None, now=None):
    """이번 회차 가격표: 주문일(us_date)이 오늘 이후이고 취소·마감 아닌 가장 최근 것. 없으면 None"""
    st = st if st is not None else load(STATE, {})
    today = (now or now_kst()).strftime("%Y%m%d")
    for d in sorted((st.get("sheets") or {}), reverse=True):
        sh = st["sheets"][d]
        if sh.get("status") not in FX_SKIP_STATUS and str(sh.get("us_date") or "") >= today:
            return sh
    return None


def fx_need(sheet):
    """가격표 매수 줄이 모두 체결될 때 필요한 달러 (Decimal) 또는 None"""
    from decimal import Decimal
    if not sheet:
        return None
    try:
        return sum((Decimal(str(price)) * qty for side, price, qty in order_lines(sheet) if side == "buy"), Decimal(0))
    except Exception:
        return None


def fx_est_gap(sheet):
    """추정 기준 부족액(Decimal) 또는 None. sheet['market']에 usd_est가 없으면 None."""
    from decimal import Decimal
    try:
        est = _dec((sheet.get("market") or {}).get("usd_est"))
        need = fx_need(sheet)
        if est is None or need is None:
            return None
        gap = need - est
        return gap if gap > 0 else Decimal(0)
    except Exception:
        return None


def track_buttons(sheet, res):
    """1.14.4 버튼(/)이 붙은 메시지 번호를 기억 → 마감·자동승인 때 모두 정리"""
    mid = (res or {}).get("message_id")
    if mid and mid != sheet.get("msg_id"):
        sheet["btn_msgs"] = ([x for x in sheet.get("btn_msgs") or [] if x != mid] + [mid])[-10:]
    return res


def clear_sheet_buttons(tg, sheet):
    """1.14.4 가격표 알림 + 다시 보낸 버튼 메시지의 버튼을 모두 지움 (마감·자동승인·새 알림 때만)"""
    for mid in [sheet.get("msg_id")] + list(sheet.get("btn_msgs") or []):
        tg.clear_buttons(mid)
    sheet["btn_msgs"] = []


def sheet_rows(sheet):
    k = f"{sheet['date']}:{sheet['ver']}"
    rows = [[{"text": "주문", "callback_data": f"fd:ok:{k}"}, {"text": "이번엔 안 함", "callback_data": f"fd:no:{k}"}]]
    gap = fx_est_gap(sheet)
    if gap is not None and gap > 0:
        rows.append([{"text": "환전 금액 확인", "callback_data": f"fx:calc:{k}"}])
    return rows


def fx_pick_info(sheet=None, fresh=True):
    """금액 고르기 화면 숫자: 보유 달러(추정·예수금)·이번 회차 필요 달러·부족액. 조회 실패는 None"""
    from decimal import Decimal, ROUND_UP
    if not fresh and _FX_PICK and time.time() - _FX_PICK.get("t", 0) < FX_PICK_CACHE_SEC:
        return dict(_FX_PICK)
    sheet = sheet or fx_current_sheet()
    need = fx_need(sheet)
    est = cash = None
    try:
        from meritz_client import Meritz
        m = Meritz()
        try:
            est = _dec(m.usd_estimated())
        except Exception:
            pass
        try:
            cash = _dec(m.usd_cash())
        except Exception:
            pass
    except Exception:
        pass
    gap = None
    if need is not None and est is not None:
        gap = max(Decimal(0), need - est).quantize(Decimal("0.01"), rounding=ROUND_UP)
    info = {"need": need, "est": est, "cash": cash, "gap": gap,
            "sheet_date": (sheet or {}).get("date") if need is not None else None, "t": time.time()}
    _FX_PICK.clear(); _FX_PICK.update(info)
    return dict(info)


def fx_pick_view(info, amount, title="💱 [P 환전 — 금액 입력]", prefix="fx"):
    """금액 입력 화면 (글자, 버튼). VR6 도 같은 틀을 씀 (prefix 만 다름). v1.6.0: 숫자 버튼(±$100·프리셋) 없앰 → 숫자를 직접 보냄"""
    from decimal import Decimal
    amount = amount if amount is not None else Decimal(0)
    L = [title,
         f"💰 지금 값: 보유 달러 {fx_money(info.get('est'))} (추정 예수금)"
         + (f" · 예수금 {fx_money(info.get('cash'))}" if info.get("cash") is not None else ""),
         "· 이번 회차 필요 달러: " + (f"{fx_money(info['need'])}" + (f" ({info['sheet_date']})" if info.get("sheet_date") else "")
                                if info.get("need") is not None else FX_NO_SHEET)]
    gap = info.get("gap")
    if gap is not None:
        L.append("· 부족액(추정 기준): " + (fx_money(gap) if gap > 0 else "없음"))
    L += [f"📐 넣을 수 있는 값: 0 초과 ~ ${FX_MAX_PICK:,} (달러)",
          "무슨 뜻: 원화를 달러로 바꿀 금액(환전)이에요.",
          "바꾸면: 확인 화면에서 적용환율·필요 원화를 보여 주고, 실행 버튼을 눌러야 환전돼요 (10분 안 · 환율이 1% 넘게 바뀌면 실행 안 함).",
          "새 값을 숫자로 보내 주세요. 예: 1500" + (f" (부족액을 채우려면 {fx_cb_amount(gap)})" if gap is not None and gap > 0 else "")]
    if amount > 0:
        L.append(f"\n💰 지금 입력된 금액: {fx_money(amount)}")
    rows = []
    if amount > 0:
        rows.append([{"text": f"{fx_money(amount)}로 확인 화면", "callback_data": f"{prefix}:cf:{fx_cb_amount(amount)}"}])
    rows.append([{"text": "취소", "callback_data": f"{prefix}:cancel" if prefix == "fx" else f"{prefix}:fn"}])
    return "\n".join(L), rows


def fx_screen(tg_s, text, rows, msg_id=None):
    """같은 메시지를 고쳐 쓰기(버튼 화면 이어가기). 안 되면 새로 보냄"""
    edit = getattr(tg_s, "edit", None)
    if msg_id and edit and edit(msg_id, text, rows):
        return
    tg_s.send(text, rows)


def fx_open_picker(tg_s, amount=None, sheet=None, msg_id=None, fresh=True):
    """환전 버튼·/환전: 금액 고르기 화면. 실행하지 않는다"""
    from decimal import Decimal
    info = fx_pick_info(sheet, fresh=fresh)
    if amount is None:
        amount = info["gap"] if info.get("gap") is not None and info["gap"] > 0 else Decimal(0)
    text, rows = fx_pick_view(info, amount)
    fx_screen(tg_s, text, rows, msg_id)
    await_set("fx", prefix="fx")
    return True


def fx_show_calc(tg_s, amount=None, sheet=None, msg_id=None):
    """환전 확인 화면 (아직 실행 아님). 금액이 없으면 금액 고르기 화면. 대기 정보를 state에 저장한다."""
    from decimal import Decimal, ROUND_UP
    if amount is None or amount <= 0:
        return fx_open_picker(tg_s, amount=None, sheet=sheet, msg_id=msg_id)
    amount = amount.quantize(Decimal("0.01"))
    back = {"text": "금액 다시 입력", "callback_data": f"fx:pk:{fx_cb_amount(amount)}"}
    cancel = {"text": "취소", "callback_data": "fx:cancel"}
    try:
        from meritz_client import Meritz
        m = Meritz()
        rate_info = m.fx_applied_rate()
        rate = Decimal(str(rate_info["rate"]))
        exrt_time = str(rate_info.get("exrt_stnd_time") or "")
    except Exception as e:
        fx_screen(tg_s, f"💱 [P 환전 — 확인]\n적용환율을 못 가져왔어요 ({html.escape(type(e).__name__)}). "
                  "환전 가능 시간(평일 낮)인지 확인하고 다시 눌러 주세요. 돈은 움직이지 않았어요.", [[back, cancel]], msg_id)
        return True
    try:
        krw = _dec(m.krw_cash())
    except Exception:
        krw = None
    krw_needed = amount * rate
    short = (krw_needed - krw).quantize(Decimal(1), rounding=ROUND_UP) if krw is not None and krw < krw_needed else None
    L = ["💱 [P 환전 — 확인] (아직 실행하지 않았어요)"]
    if short is not None:
        L.append(f"⚠️ 원화가 {short:,.0f}원 모자라요 — 그래서 실행 버튼이 없어요. 원화를 먼저 넣거나 금액을 줄여 주세요.")
    L += [f"· 환전할 달러: {fx_money(amount)}",
          f"· 적용환율: {rate:,.4f} (기준 {html.escape(exrt_time)})",
          f"· 필요 원화(추정): 약 {krw_needed:,.0f}원 (수수료 별도 · 실제 금액은 실행 결과 기준)",
          "· 원화 예수금: " + (f"{krw:,.0f}원" if krw is not None else "조회 불가")]
    if short is not None:
        with locked_state() as st:
            st.pop("fx_pending", None)
        fx_screen(tg_s, "\n".join(L), [[back, cancel]], msg_id)
        return True
    with locked_state() as st:
        st["fx_pending"] = {"amount": f"{amount:.2f}", "rate": str(rate), "exrt_stnd_time": exrt_time,
                            "created_at": now_kst().isoformat(), "sheet_date": (sheet or {}).get("date")}
    L.append(f"실행 버튼은 {FX_TTL_MINUTES}분 동안 유효해요. 누르면 그때 환율을 다시 보고, 1% 넘게 바뀌었으면 실행하지 않아요.")
    fx_screen(tg_s, "\n".join(L),
              [[{"text": f"{fx_money(amount)} 환전 실행", "callback_data": f"fx:exec:{amount:.2f}"}], [back, cancel]], msg_id)
    return True


def fx_result_lines(head, amount, res, rate, after, krw_label="차감 원화"):
    """환전 완료 화면 (수동·자동, P·VR6 공용). after = 환전 뒤 계좌 조회 (usd_est·usd_cash)"""
    res = res or {}
    def val(k, unit=""):
        v = res.get(k)
        if v in (None, ""):
            return None
        d = _dec(v)
        return html.escape(f"{d:,.0f}{unit}" if d is not None and unit == "원" else f"{v}{unit}")
    after = after or {}
    est, cash = _dec(after.get("usd_est")), _dec(after.get("usd_cash"))
    return [head,
            f"· 환전한 달러: {fx_money(amount)}",
            f"· 실제 적용환율: {html.escape(str(res.get('aply_exrt') or rate))}",
            f"· {krw_label}: " + (val("tr_amt", "원") or "결과에 없음 (메리츠 앱 환전 내역에서 확인)"),
            "· 수수료: " + (val("fee") or "결과에 없음"),
            "· 거래번호: " + (val("tr_srno") or "결과에 없음"),
            f"· 환전 후 보유 달러: 추정 예수금 {fx_money(est)} · 예수금 {fx_money(cash)}"]


def fx_handle_callback(tg_s, cb):
    """fx: 버튼 처리. 실행은 대기 정보가 있고, 10분 이내이며, 환율 변동이 1% 이내일 때만 한다."""
    from decimal import Decimal, InvalidOperation
    data = cb.get("data", "")
    cb_id = cb.get("id")
    msg_id = (cb.get("message") or {}).get("message_id")
    parts = data.split(":")
    kind = parts[1] if len(parts) > 1 else ""
    if kind == "cancel":
        with locked_state() as st:
            st.pop("fx_pending", None)
        tg_s.answer(cb_id, "환전 취소했어요")
        tg_s.buttons(msg_id, [])
        tg_s.send("환전 취소했어요. 실행하지 않았어요.")
        return True
    if kind in ("pk", "cf"):
        # fx:pk:{금액} 금액 고르기 화면 (같은 메시지 고쳐 쓰기) · fx:cf:{금액} 확인 화면으로
        amt = _dec(parts[2]) if len(parts) > 2 else None
        if amt is None or amt < 0:
            tg_s.answer(cb_id, "금액이 이상해요"); return True
        amt = min(amt, Decimal(FX_MAX_PICK))
        if kind == "cf":
            if amt <= 0:
                tg_s.answer(cb_id, "금액을 먼저 골라 주세요"); return True
            tg_s.answer(cb_id, "확인 화면을 만들게요")
            return fx_show_calc(tg_s, amount=amt, sheet=fx_current_sheet(), msg_id=msg_id)
        tg_s.answer(cb_id)
        return fx_open_picker(tg_s, amount=amt, msg_id=msg_id, fresh=False)
    if kind == "calc":
        # fx:calc:{date}:{ver} — 가격표 알림의 [💱 환전 금액 확인] → 금액 고르기 (부족액 미리 선택)
        date = parts[2] if len(parts) > 2 else ""
        ver = parts[3] if len(parts) > 3 else ""
        with locked_state() as st:
            sh = st.get("sheets", {}).get(date)
            if not sh or str(sh.get("ver")) != ver:
                tg_s.answer(cb_id, "예전 알림이에요. 최신 알림의 버튼을 눌러 주세요.")
                tg_s.buttons(msg_id, [])
                return True
            sheet_copy = dict(sh)
        tg_s.answer(cb_id, "환전 금액을 골라 주세요")
        return fx_open_picker(tg_s, amount=None, sheet=sheet_copy)
    if kind == "exec":
        amount_str = parts[2] if len(parts) > 2 else ""
        try:
            amount = Decimal(amount_str)
        except (InvalidOperation, ValueError):
            tg_s.answer(cb_id, "금액이 이상해요")
            return True
        with locked_state() as st:
            pending = st.pop("fx_pending", None)
        tg_s.answer(cb_id, "환전을 확인할게요")
        tg_s.buttons(msg_id, [])
        if not pending:
            tg_s.send("환전 대기 정보가 없어요. 다시 확인 화면을 열어 주세요. (/환전 또는 환전 버튼)")
            return True
        if pending.get("amount") != f"{amount:.2f}":
            tg_s.send("환전 금액이 확인 화면과 달라요. 다시 확인 화면을 열어 주세요.")
            return True
        try:
            created = datetime.fromisoformat(str(pending.get("created_at")))
            age_min = (now_kst() - created).total_seconds() / 60.0
        except Exception:
            age_min = 999
        if age_min > FX_TTL_MINUTES:
            tg_s.send("환전 확인이 10분을 지났어요. 환율이 바뀔 수 있으니 다시 확인 화면을 열어 주세요.")
            return True
        # 실행 직전 적용환율로 다시 확인
        try:
            from meritz_client import Meritz
            m = Meritz()
            rate_info = m.fx_applied_rate()
            new_rate = Decimal(str(rate_info["rate"]))
            new_time = str(rate_info.get("exrt_stnd_time") or "")
            old_rate = Decimal(str(pending.get("rate")))
        except Exception as e:
            tg_s.send(f"환전 실행 중단: 실행 직전 적용환율 조회 실패 ({html.escape(type(e).__name__)}). 돈은 움직이지 않았어요. 다시 확인해 주세요.")
            return True
        if old_rate and abs(new_rate - old_rate) / old_rate > Decimal("0.01"):
            tg_s.send(f"환율이 바뀌었어요. 확인 화면 환율 {old_rate:,.4f} → 지금 {new_rate:,.4f} (1% 초과). 실행하지 않았어요. 새 환율로 다시 확인해 주세요.")
            return fx_show_calc(tg_s, amount=amount, sheet=None)
        # 실행 (이 지점만 실제 돈이 움직인다). 8433(환율 재조회 거절, 미실행 확정)만 환율 재조회 후 즉시 재시도(최대 3회)
        result = None
        for attempt in range(1, 4):
            _fx_mark_locked()              # 마지막 환전 시각 (역자동환전 5분 간격용)
            try:
                result = m.fx_exchange(f"{amount:.2f}", str(new_rate), new_time)
                break
            except Exception as e:
                if _fx_reject_code(e) == "8433" and attempt < 3:
                    try:
                        rate_info = m.fx_applied_rate()
                        new_rate = Decimal(str(rate_info["rate"]))
                        new_time = str(rate_info.get("exrt_stnd_time") or "")
                    except Exception:
                        tg_s.send("환전이 환율 재조회 거절(8433) 뒤 환율을 다시 못 가져와 멈췄어요. 돈은 움직이지 않았어요. 다시 확인해 주세요.")
                        return True
                    if old_rate and abs(new_rate - old_rate) / old_rate > Decimal("0.01"):
                        tg_s.send(f"환율이 바뀌었어요. 확인 화면 환율 {old_rate:,.4f} → 지금 {new_rate:,.4f} (1% 초과). 실행하지 않았어요. 새 환율로 다시 확인해 주세요.")
                        return fx_show_calc(tg_s, amount=amount, sheet=None)
                    continue
                tg_s.send(f"환전 실행 결과를 확인하지 못했어요 ({html.escape(type(e).__name__)}). "
                         "서버에서 환전이 됐을 수도 있으니, 자동으로 다시 실행하지 않았어요. "
                         "메리츠 앱의 환전 내역에서 먼저 확인해 주세요.")
                return True
        snap = account_snapshot(m)
        tg_s.send("\n".join(fx_result_lines("✅ [P 환전 완료]", amount, result, new_rate, snap)))
        return True
    tg_s.answer(cb_id, "모르는 환전 버튼이에요")
    return True


# ---------- 부족금 자동환전 · 원화 역자동환전 (P 계좌 · P 키 /etc/bot-office/meritz.json 로만)
# 1.13.0: 정방향은 가격표 알림을 보내기 '전'에 실행 (send_sheet_alert 안, 같은 잠금) → 알림은 환전 후 달러 + 환전 줄.
#         정방향·역방향 모두 우대 시간(KST 평일 09:00~15:30) 안에서만. 밖이면 그 회차는 자동환전 안 함(재시도 없음).
FX_PREF_START, FX_PREF_END = (9, 0), (15, 30)
RFX_KEEP_USD, RFX_MIN_USD, RFX_MAX_USD, FX_GAP_MIN = 1000, 100, 300000, 5
AUTO_RFX_ON_LABEL, AUTO_RFX_OFF_LABEL = "역자동환전 켜짐", "역자동환전 꺼짐"


def fx_pref_time(now=None):
    """우대 시간: 한국시간 평일(월~금) 09:00 이상 15:30 미만"""
    n = (now or now_kst()).astimezone(KST)
    return n.weekday() < 5 and FX_PREF_START <= (n.hour, n.minute) < FX_PREF_END


def _toggle_state(st, key):
    st = st if st is not None else load(STATE, {})
    af = st.get(key) if isinstance(st.get(key), dict) else {}
    return af.get("on") is True, str(af.get("at") or "")


def auto_fx_state(st=None):
    """정방향 (켜짐 여부, 켠 시각). 기록이 없으면 꺼짐"""
    return _toggle_state(st, "auto_fx")


def auto_rfx_state(st=None):
    """역방향 (켜짐 여부, 켠 시각). 정방향과 별개 · 기록이 없으면 꺼짐"""
    return _toggle_state(st, "auto_rfx")


def auto_fx_label():
    return FX_OFF_BTN if auto_fx_state()[0] else FX_ON_BTN


def auto_rfx_label():
    return RFX_OFF_BTN if auto_rfx_state()[0] else RFX_ON_BTN


def set_auto_fx(tg_s, on=None):
    """P 자동환전 켜기/끄기 (on=None 이면 반대로). VR6 토글과 따로 저장 (P 는 state.json)"""
    with locked_state() as st:
        cur, _ = auto_fx_state(st)
        new = (not cur) if on is None else bool(on)
        st["auto_fx"] = {"on": new, "at": now_kst().isoformat()}
    replay("auto_fx_toggle", "ok", "on" if new else "off", event_type="user_event")
    tg_s.send(f"💱 [P 자동환전 {'켜짐' if new else '꺼짐'}]\n"
              + ("지금부터 새로 오는 가격표에서 추정 예수금 기준 부족이 있으면 가격표 알림 전에 1번 자동환전해요 "
                 "(부족 $10 이상 → $10 단위 반올림 · $10 미만 → $100 · 평일 09:00~15:30 만). P 계좌만, VR6 에는 영향 없어요."
                 if new else "자동환전하지 않아요. 환전(수동)은 그대로 쓸 수 있어요."),
              keyboard=menu_keyboard())
    return True


def set_auto_rfx(tg_s, on=None):
    """P 원화 역자동환전 켜기/끄기 (정방향과 별개, VR6 와 별개)"""
    with locked_state() as st:
        cur, _ = auto_rfx_state(st)
        new = (not cur) if on is None else bool(on)
        st["auto_rfx"] = {"on": new, "at": now_kst().isoformat()}
    replay("auto_rfx_toggle", "ok", "on" if new else "off", event_type="user_event")
    tg_s.send(f"💱 [P 역자동환전 {'켜짐' if new else '꺼짐'}]\n"
              + (f"이번 회차 주문이 접수됐거나 남은 주문이 없으면, 평일 09:00~15:30 에 남는 달러를 원화로 1번 바꿔요 "
                 f"(보유 달러(추정) − max(${RFX_KEEP_USD:,}, 앞으로 쓸 달러), $10 내림, ${RFX_MIN_USD} 미만이면 안 함). P 계좌만."
                 if new else "역자동환전하지 않아요."),
              keyboard=menu_keyboard())
    return True


def fx_mark_exchange(st):
    """마지막 환전 시각 기록 (수동·자동·역방향 모두, 실행 직전). 역자동환전의 5분 간격 판단용"""
    st["fx_last_at"] = now_kst().isoformat()


def _fx_mark_locked():
    with locked_state() as st:
        fx_mark_exchange(st)


def auto_fx_execute(m, amount, direction="1", before_exchange=None):
    """자동환전 1회 실행. m = 그 계좌의 Meritz (P/VR6 각자 키). direction '1' 원화→달러 · '2' 달러→원화 (메리츠 mnec_clcd).
    돌려줌 (결과, 정보): 'ok'(res·rate) / 'stop'(why — 돈 안 움직임) / 'uncertain'(실행 결과 모름).
    이 함수 안의 fx_exchange 한 줄만 실제 돈이 움직인다. before_exchange 는 호출 직전에 부름(마지막 환전 시각 기록)."""
    from decimal import Decimal, ROUND_UP
    rate_args = () if direction == "1" else ("USD", "2")       # 역방향: 적용환율 조회도 mnec_clcd '2' (tltr_aply_slrt)
    try:
        r1 = m.fx_applied_rate(*rate_args)
        rate1 = Decimal(str(r1["rate"]))
        if not rate1.is_finite() or rate1 <= 0:
            raise ValueError("rate")
    except Exception as e:
        return "stop", {"why": f"적용환율 조회 실패 ({type(e).__name__}) — 환전 가능 시간이 아닐 수 있어요"}
    if direction == "1":
        try:
            krw = _dec(m.krw_cash())
        except Exception:
            krw = None
        krw_need = amount * rate1
        # v1.5.5: 외화잔고 API 는 KRW 행을 주지 않음 → 조회 불가는 '부족'이 아님. 환전 POST 에 맡김 (부족하면 증권사가 거절)
        if krw is not None and krw < krw_need:
            short = (krw_need - krw).quantize(Decimal(1), rounding=ROUND_UP)
            return "stop", {"why": f"원화가 {short:,.0f}원 모자라요 (필요 원화 약 {krw_need:,.0f}원 · 원화 예수금 {krw:,.0f}원)"}
    try:
        r2 = m.fx_applied_rate(*rate_args)
        rate2 = Decimal(str(r2["rate"]))
        time2 = str(r2.get("exrt_stnd_time") or "")
        if not rate2.is_finite() or rate2 <= 0:
            raise ValueError("rate")
    except Exception as e:
        return "stop", {"why": f"실행 직전 적용환율 재조회 실패 ({type(e).__name__})"}
    if abs(rate2 - rate1) / rate1 >= Decimal("0.01"):
        return "stop", {"why": f"실행 직전 환율이 {rate1:,.4f} → {rate2:,.4f} 로 1% 이상 바뀌었어요"}
    # 8433(환율 재조회 거절, 미실행 확정)은 환율 재조회 후 즉시 재시도(최대 3회). 다른 거절·불확실은 기존대로 종료
    for attempt in range(1, 4):
        if before_exchange:
            before_exchange()
        try:
            if direction == "1":
                res = m.fx_exchange(f"{amount:.2f}", str(rate2), time2)
            else:   # 메리츠 스펙: mnec_clcd "2" = 외화 매도(외화→원화), frcr_amt = 환전할 외화 금액, iqry_exrt = tltr_aply_slrt
                res = m.fx_exchange(f"{amount:.2f}", str(rate2), time2, crcd="USD", mnec_clcd="2")
            return "ok", {"res": res or {}, "rate": rate2}
        except Exception as e:
            if _is_meritz_error(e):                  # 증권사가 응답한 거절 (str(e) = "rsp_cd rsp_msg")
                broker = str(e).strip() or type(e).__name__
                if direction == "1" and _fx_krw_short_reject(broker):
                    return "stop", {"why": f"원화 부족 (증권사 응답: {broker})", "broker": broker}
                if _fx_reject_code(e) == "8433" and attempt < 3:
                    try:
                        r2 = m.fx_applied_rate(*rate_args)
                        rate2 = Decimal(str(r2["rate"]))
                        time2 = str(r2.get("exrt_stnd_time") or "")
                    except Exception:
                        return "stop", {"why": f"8433 거절 뒤 적용환율 재조회 실패 (증권사 응답: {broker})", "broker": broker}
                    if not rate2.is_finite() or rate2 <= 0 or abs(rate2 - rate1) / rate1 >= Decimal("0.01"):
                        return "stop", {"why": f"8433 거절 뒤 환율이 1% 이상 바뀌어 멈췄어요 ({rate1:,.4f} → {rate2:,.4f})", "broker": broker}
                    continue
                return "uncertain", {"why": broker, "broker": broker}
            return "uncertain", {"why": type(e).__name__}   # 네트워크·타임아웃 등: 실행 결과 모름


# v1.5.5: 정방향 환전 거절 중 '원화가 모자람' 계열로 보는 증권사 응답 글자 (rsp_msg 기준)
FX_KRW_SHORT_WORDS = ("부족", "가능금액", "가능 금액", "예수금", "잔고", "잔액")


def _is_meritz_error(e):
    """meritz_client.MeritzError (증권사 rsp_cd + rsp_msg) 인지. HTTP 본문이 JSON 이 아니면 'HTTP 500 경로' 형태라 부족으로 안 봄"""
    try:
        from meritz_client import MeritzError
        return isinstance(e, MeritzError)
    except Exception:
        return any(c.__name__ == "MeritzError" for c in type(e).__mro__)


def _fx_reject_code(e):
    """증권사 거절 오류 코드 (str(e) = "rsp_cd rsp_msg"). 8433만 즉시 재시도 대상."""
    if not _is_meritz_error(e):
        return ""
    parts = str(e).strip().split(None, 1)
    return parts[0] if parts else ""


def _fx_krw_short_reject(msg):
    """증권사 응답 글자가 원화 부족 계열 거절인지 (HTTP 오류 형태·토큰 발급 실패는 제외 → uncertain)"""
    s = str(msg or "")
    if s.startswith("HTTP ") or "토큰" in s:
        return False
    return any(w in s for w in FX_KRW_SHORT_WORDS)


def _after_on(at_text, on_at):
    """가격표 받은 시각이 자동환전을 켠 시각 이후인지"""
    try:
        return datetime.fromisoformat(str(at_text)) >= datetime.fromisoformat(on_at)
    except (TypeError, ValueError):
        return False


def _auto_fx_eligible(st, date, sh, now):
    on, on_at = auto_fx_state(st)
    if not on or sh.get("status") in FX_SKIP_STATUS or not _after_on(sh.get("received"), on_at):
        return False
    try:
        return now < deadlines(sh)[2]
    except Exception:
        return False


def auto_fx_core(date, sh, now=None, mark=None):
    """정방향 자동환전 판단+실행. 알림을 보내지 않고 결과만 돌려줌:
    {'result', 'lines'(가격표 알림에 넣을 줄), 'after'(환전 뒤 계좌), 'alert'(따로 알릴 글)}"""
    now = now or now_kst()
    out = {"result": "no_gap", "lines": [], "after": None, "alert": ""}
    if not fx_pref_time(now):
        out["result"] = "outside_hours"
        g = fx_est_gap(sh)
        if g is not None and g > 0:
            out["lines"] = ["우대 시간(평일 09:00~15:30) 밖이라 자동환전 안 했어요 · 필요하면 아래 버튼으로 직접 환전"]
        return out
    try:
        from meritz_client import Meritz
        m = Meritz()                       # P 키 (/etc/bot-office/meritz.json) 만
    except Exception as e:
        out.update(result="stop", lines=[f"자동환전 안 함: P 계좌 키를 못 읽었어요 ({html.escape(type(e).__name__)}) · 버튼으로 직접 환전"])
        return out
    need = fx_need(sh)
    try:
        est = _dec(m.usd_estimated())     # 판단 기준: 추정 예수금 (예수금은 참고만)
    except Exception:
        est = None
    if need is None or est is None:
        out.update(result="unknown", lines=["자동환전 안 함: 추정 예수금을 못 읽어 부족을 계산하지 못했어요 · 버튼으로 직접 환전"])
        return out
    gap = need - est
    amount = fx_auto_amount(gap)
    if amount is None:
        return out
    status, info = auto_fx_execute(m, amount, before_exchange=mark)
    base = f"부족액(추정 기준) {fx_money(gap)} → 자동환전 {fx_money(amount)}"
    if status == "stop":
        out.update(result="stop", lines=[f"⏸️ [자동환전 중단] · {base}", f"  이유: {html.escape(info['why'])}",
                                         "  돈은 움직이지 않았어요 · 이 회차는 다시 안 해요 · 아래 버튼으로 직접 환전"])
        return out
    if status == "uncertain":
        out.update(result="uncertain", lines=[f"⚠️ [자동환전 결과 확인 안 됨] · {base}",
                                              f"  ({html.escape(info['why'])}) 환전이 됐을 수도 있어 다시 하지 않아요. 메리츠 앱의 환전 내역에서 먼저 확인해 주세요."])
        return out
    after = account_snapshot(m)
    res = info["res"]
    full = fx_result_lines(f"✅ [자동환전 완료] · {base}", amount, res, info["rate"], after)
    out.update(result="ok", after=after, full=full, lines=["" + full[0]] + ["  · " + x.replace("· ", "", 1) for x in full[2:6]])
    return out


def _apply_after(sh, after):
    """환전 뒤 보유 달러로 가격표 알림을 만들도록 계좌 숫자만 바꿈 (매도가능·보유 수량은 그대로)"""
    if not after:
        return
    mk = sh.setdefault("market", {})
    for k in ("usd_est", "usd_cash"):
        if after.get(k) is not None:
            mk[k] = after[k]


def auto_fx_before_alert(st, sheet, now=None):
    """send_sheet_alert 안(잠금 안)에서 부름. 켜져 있고 처음인 회차면 알림 전에 자동환전 → 알림에 넣을 줄"""
    now = now or now_kst()
    date = sheet.get("date")
    if not date or not _auto_fx_eligible(st, date, sheet, now):
        return []
    done = st.setdefault("auto_fx_done", {})
    rec = done.get(date)
    if rec:
        if rec.get("result") == "ok" and str(rec.get("ver")) != str(sheet.get("ver")):
            rec["dup_ver"] = sheet.get("ver")
            return ["이 회차는 이미 자동환전했어요 (같은 회차는 1번만) · 더 필요하면 버튼"]
        return []
    done[date] = {"ver": sheet.get("ver"), "at": now.isoformat(timespec="seconds"), "result": "running"}
    for k in sorted(done)[:-30]:
        done.pop(k, None)
    save(STATE, st)                       # 실행 전에 '진행 중'을 파일에 남김 → 꺼졌다 켜져도 다시 안 함

    def mark():
        fx_mark_exchange(st); save(STATE, st)
    try:
        r = auto_fx_core(date, sheet, now, mark=mark)
    except Exception as e:
        print("P 자동환전 오류:", type(e).__name__, flush=True)
        r = {"result": "error", "lines": [f"자동환전 처리 오류 ({html.escape(type(e).__name__)}) · 다시 하지 않아요 · 메리츠 앱 환전 내역 확인 후 버튼"],
             "after": None}
    done[date]["result"] = r["result"]
    _apply_after(sheet, r.get("after"))
    save(STATE, st)
    replay("auto_fx", "ok" if r["result"] == "ok" else ("skipped" if r["result"] in ("no_gap", "unknown", "outside_hours") else "failed"),
           r["result"], event_type="external_call" if r["result"] in ("ok", "uncertain") else "decision", sheet=date, when="before_alert")
    if r["result"] in ("stop", "uncertain", "error"):
        _hub_alert('4번 팬딩 가격표', 'warning', "P 자동환전 " + r["result"] + " · " + date)
    return r["lines"]


def auto_fx_tick(tg, now=None):
    """예비 경로: 알림이 이미 나간 가격표(잠금 밖 경로)에서 아직 처리 안 된 회차. 보통은 auto_fx_before_alert 가 먼저 처리"""
    now = now or now_kst()
    st = load(STATE, {})
    if not auto_fx_state(st)[0]:
        return
    done = st.get("auto_fx_done") or {}
    for date in sorted(st.get("sheets") or {}):
        sh = st["sheets"][date]
        if sh.get("notice_pending") or not sh.get("notice_sent_at") or not _auto_fx_eligible(st, date, sh, now):
            continue
        rec = done.get(date)
        if rec:
            if (rec.get("result") == "ok" and str(rec.get("ver")) != str(sh.get("ver"))
                    and str(rec.get("dup_ver")) != str(sh.get("ver"))):
                with locked_state() as s2:
                    s2.setdefault("auto_fx_done", {}).setdefault(date, {})["dup_ver"] = sh.get("ver")
                tg.send(f"⏸️ [P 자동환전 안 함] · {price_label(sh)} 가격표 (새 판독)\n"
                        "이 회차는 이미 자동환전했어요. 같은 회차는 1번만 해요. 더 필요하면 환전으로 직접 해 주세요.")
            continue
        _auto_fx_one(tg, date, sh, now)


def _auto_fx_one(tg, date, sh, now):
    with locked_state() as st:            # 먼저 '진행 중'으로 적어 두고 실행 → 꺼졌다 켜져도 다시 안 함 (중복 방지)
        d = st.setdefault("auto_fx_done", {})
        if date in d:
            return
        d[date] = {"ver": sh.get("ver"), "at": now_kst().isoformat(timespec="seconds"), "result": "running"}
        for k in sorted(d)[:-30]:
            d.pop(k, None)
    try:
        r = auto_fx_core(date, sh, now, mark=_fx_mark_locked)
    except Exception as e:
        print("P 자동환전 오류:", type(e).__name__, flush=True)
        r = {"result": "error", "lines": [f"자동환전 처리 오류 ({html.escape(type(e).__name__)}) · 다시 하지 않아요 · 메리츠 앱 환전 내역 확인"]}
    with locked_state() as st:
        st.setdefault("auto_fx_done", {}).setdefault(date, {})["result"] = r["result"]
    if r.get("full"):                      # 알림이 이미 나간 뒤라 따로 완료 알림 (전체 항목)
        tg.send(f"P · {price_label(sh)} 가격표\n" + "\n".join(r["full"]))
    elif r["lines"]:
        tg.send(f"💱 [P 자동환전] · {price_label(sh)} 가격표\n" + "\n".join(r["lines"]))
    replay("auto_fx", "ok" if r["result"] == "ok" else ("skipped" if r["result"] in ("no_gap", "unknown", "outside_hours") else "failed"),
           r["result"], event_type="external_call" if r["result"] in ("ok", "uncertain") else "decision", sheet=date, when="after_alert")


# ---------- 원화 역자동환전 (달러 → 원화, P 계좌만)
def rfx_amount(est, need, extra_keep=0):
    """역자동환전 금액 = 보유 달러(추정) − (max($1,000, 앞으로 쓸 달러) + extra_keep) 를 $10 내림. $100 미만이면 None.
    extra_keep: 같은 계좌의 다른 전략이 쓸 달러 (VR6 계좌의 TSLA). 못 읽은 값(None)이면 None(안 함)."""
    from decimal import Decimal, ROUND_FLOOR
    e, n, x = _dec(est), _dec(need), _dec(extra_keep)
    if e is None or n is None or x is None or x < 0:
        return None
    raw = e - (max(Decimal(RFX_KEEP_USD), n) + x)
    if raw <= 0:
        return None
    amt = (raw / 10).quantize(Decimal(1), rounding=ROUND_FLOOR) * 10
    return amt if amt >= RFX_MIN_USD else None


def _minutes_since(iso, now):
    try:
        return (now - datetime.fromisoformat(str(iso))).total_seconds() / 60
    except (TypeError, ValueError):
        return None


def rfx_cycle(st, now=None):
    """역자동환전 판단용 이번 회차: (회차 키, 앞으로 쓸 달러) 또는 None(주문 미완료·회차 모름 → 안 함).
    이번 회차 = 주문일(us_date)이 오늘 이후인 가장 최근 가격표. 접수 완료면 매수 필요 달러, 안 함·자동주문 안 함이면 0."""
    from decimal import Decimal
    today = (now or now_kst()).strftime("%Y%m%d")
    sheets = st.get("sheets") or {}
    cur = [sheets[d] for d in sorted(sheets) if str(sheets[d].get("us_date") or "") >= today]
    if not cur:
        return None
    sh = cur[-1]
    if sh.get("status") == "submitted":
        return sh["date"], fx_need(sh)
    if sh.get("status") in ("cancelled", "skipped") or (sh.get("status") == "pending" and sh.get("auto_skipped")):
        return sh["date"], Decimal(0)             # 1.14.4: 자동주문 안 함(버튼 유지)도 예전 skipped 와 같은 판단
    return None                                   # 결정 대기·접수 중·일부 실패 등 → 주문 미완료


def auto_rfx_tick(tg, now=None):
    """tick 끝에서 부름. 조건이 모두 맞을 때만 회차당 1번. 조건 미달은 조용히 넘어감"""
    now = now or now_kst()
    st = load(STATE, {})
    if not auto_rfx_state(st)[0] or not fx_pref_time(now):
        return
    cyc = rfx_cycle(st, now)
    if not cyc or cyc[1] is None:
        return
    key, need = cyc
    if key in (st.get("auto_rfx_done") or {}):
        return
    gap = _minutes_since(st.get("fx_last_at"), now)
    if gap is not None and gap < FX_GAP_MIN:
        return
    try:
        from meritz_client import Meritz
        m = Meritz()                       # P 키만
        est = _dec(m.usd_estimated())
    except Exception:
        return
    amount = rfx_amount(est, need)
    if amount is None:
        return
    with locked_state() as s2:             # 실행 전에 '진행 중' 기록 (같은 회차 1번)
        d = s2.setdefault("auto_rfx_done", {})
        if key in d:
            return
        d[key] = {"at": now_kst().isoformat(timespec="seconds"), "result": "running"}
        for k in sorted(d)[:-30]:
            d.pop(k, None)
    result = _auto_rfx_run(tg, m, key, amount, est, need)
    with locked_state() as s2:
        s2.setdefault("auto_rfx_done", {}).setdefault(key, {})["result"] = result
    replay("auto_rfx", "ok" if result == "ok" else "failed", result,
           event_type="external_call" if result in ("ok", "uncertain") else "decision", sheet=key)


def _auto_rfx_run(tg, m, key, amount, est, need):
    head = f"💱 [P 역자동환전"
    base = f"· 보유 달러(추정) {fx_money(est)} − 남길 달러 {fx_money(max(_dec(RFX_KEEP_USD), need))} → {fx_money(amount)}"
    try:
        cash = _dec(m.usd_cash())
    except Exception:
        cash = None
    why = ""
    if amount > RFX_MAX_USD:
        why = f"1회 최대 USD {RFX_MAX_USD:,} 를 넘어요"
    elif cash is None:
        why = "결제된 달러(예수금)를 못 읽었어요"
    elif amount > cash:
        why = f"결제된 달러(예수금 {fx_money(cash)})보다 많아요 — 미결제 달러는 원화로 못 바꿀 수 있어요"
    if why:
        tg.send(f"{head} 중단] · {key} 회차\n{base}\n{html.escape(why)}\n돈은 움직이지 않았어요. 이 회차는 다시 안 해요.")
        return "stop"
    status, info = auto_fx_execute(m, amount, direction="2", before_exchange=_fx_mark_locked)
    if status == "stop":
        tg.send(f"{head} 중단] · {key} 회차\n{base}\n{html.escape(info['why'])}\n돈은 움직이지 않았어요. 이 회차는 다시 안 해요.")
        return "stop"
    if status == "uncertain":
        tg.send(f"⚠️ [P 역자동환전 결과 확인 안 됨] · {key} 회차\n{base}\n"
                f"실행 결과를 확인하지 못했어요 ({html.escape(info['why'])}). 환전이 됐을 수도 있어 다시 하지 않아요.\n"
                "메리츠 앱의 환전 내역에서 먼저 확인해 주세요.")
        return "uncertain"
    after = account_snapshot(m)
    text = "\n".join(fx_result_lines(f"✅ [P 역자동환전 완료] · {key} 회차", amount, info["res"], info["rate"], after,
                                     krw_label="입금 원화") + [base])
    tg.send(text); _hub_alert('4번 팬딩 가격표', 'info', text)
    return "ok"


def sheet_notice_time(sheet):
    """판독 결과와 주문 버튼은 해당 주문일 한국시간 09:00부터 발송."""
    day = datetime.strptime(sheet["us_date"], "%Y%m%d")
    return day.replace(hour=9, minute=0, second=0, microsecond=0, tzinfo=KST)


def send_sheet_alert(tg, sheet, head="📋 [팬딩 가격표 도착]", st=None):
    sheet["notice_not_before"] = sheet_notice_time(sheet).isoformat()
    sheet["notice_head"] = head
    if now_kst() < sheet_notice_time(sheet):
        # 원본 이미지·판독 결과·점검·배수는 기존 state에 저장한다.
        # tick에서 발송하므로 PC가 작업을 마치거나 서버가 재시작해도 유지된다.
        sheet["notice_pending"] = True
        return False
    if st is not None and not sheet.get("auto_fx_lines"):
        # 1.13.0: 자동환전이 켜져 있으면 알림 전에 먼저 환전 (같은 잠금 안). 알림은 환전 후 달러로 + 환전 줄
        try:
            lines = auto_fx_before_alert(st, sheet)
        except Exception as e:
            print("P 알림 전 자동환전 오류:", type(e).__name__, e, flush=True)
            lines = []
        if lines:
            sheet["auto_fx_lines"] = lines          # 알림 전송이 실패해 다시 보낼 때도 같은 줄
    clear_sheet_buttons(tg, sheet)          # 예전 알림 버튼만 지우고, 아래 새 알림에 버튼을 붙임
    img = IMAGES / (sheet.get("img") or "_none_")
    # 1.5.9: 알림 문구의 자동주문 시각(모드 A = 발송 시각 + 30분)이 이번 발송 시각 기준으로 나오도록 발송 시각을 먼저 잡아 둠
    #        (전송 실패 시 아래에서 원래 값으로 되돌림)
    sent_at = now_kst().isoformat()
    prev_sent = sheet.get("notice_sent_at")
    sheet["notice_sent_at"] = sent_at
    text = sheet_text(sheet, head)
    if sheet.get("auto_fx_lines"):
        text += "\n\n" + "\n".join(sheet["auto_fx_lines"])
    # 판51 P 레이더: 표 알림 전에 현황판을 먼저 보냄. 메인 09:00 알림에만, 이 버전 표에 1번만.
    if head == "📋 [팬딩 가격표 도착]" and sheet.get("radar_sent_ver") != sheet.get("ver"):
        try:
            rr = tg.send(radar_text(sheet))
            if (rr or {}).get("message_id"):
                sheet["radar_sent_ver"] = sheet.get("ver")
        except Exception as e:
            print("P 레이더 발송 실패:", type(e).__name__, flush=True)
    if img.is_file() and len(text.encode("utf-16-le")) // 2 > 950:
        tg.photo(img, head)
        res = tg.send(text, sheet_rows(sheet))
    else:
        res = tg.photo(img, text, sheet_rows(sheet)) if img.is_file() else tg.send(text, sheet_rows(sheet))
    if not (res or {}).get("message_id"):   # 1.14.4: 글 전송 실패(HTML 오류 등) → 태그 뺀 글 + 버튼으로 한 번 더
        plain = html.escape(html.unescape(re.sub(r"<[^>]+>", "", text)))
        res = tg.send(plain, sheet_rows(sheet))
    sheet["msg_id"] = (res or {}).get("message_id")
    sheet["notice_pending"] = not bool(sheet["msg_id"])
    if not sheet["notice_pending"]:
        sheet["notice_sent_at"] = sent_at
        _hub_alert('4번 팬딩 가격표','info',text)
    elif prev_sent is None:
        sheet.pop("notice_sent_at", None)   # 전송 실패 → 발송 기록 없음 그대로
    else:
        sheet["notice_sent_at"] = prev_sent
    return not sheet["notice_pending"]


# ---------------------------------------------------------- 새 가격표 처리
PC_NOTE_DAILY_DONE = ("오늘 필요 자료 확보·PC 수집 작업 완료. 수집기를 자동 종료합니다. "
                      "재판독이 필요하면 PC에서 run.bat를 다시 실행하세요.")


def pc_note_is_routine(note):
    """정상 진행 노트(텔레그램 안 보냄)인지. 정확히 아는 2종만 True, 그 외·완료()·빈 노트는 False(보냄)"""
    t = (note or "").strip()
    if t == PC_NOTE_DAILY_DONE:
        return True
    return (t.startswith("과거 자료 PC 저장 ") and "개 글 · 서버 신규 전송 " in t
            and "개 글 · 남은 글 " in t and "과거 글 수집 완료" not in t)


def process_inbox(tg):
    INBOX.mkdir(parents=True, exist_ok=True)
    try:   # VR6 자료는 따로 처리 (오류가 나도 P 가격표 처리는 계속)
        import fanding_vr6
        fanding_vr6.process_inbox(tg)
    except Exception as e:
        print("VR6 수신 처리 오류:", type(e).__name__, e, flush=True)
    for f in sorted(INBOX.glob("*.note")):
        note = f.read_text(encoding="utf-8", errors="replace")[:300]
        if pc_note_is_routine(note):
            print("PC 노트 정상 → 텔레그램 미전송:", note.strip()[:60], flush=True)
        else:
            tg.send("🖥️ [윈도우 PC (팬딩)]\n" + html.escape(note))
        f.unlink(missing_ok=True)
    for f in sorted(INBOX.glob("*.img")):
        mf = f.with_suffix(".json")
        meta = load(mf, {})
        if meta.get("kind") == "vr6":
            continue                                  # VR6 이미지는 fanding_vr6 가 처리 (P 판독 대상 아님)
        if meta.get("retry_at", 0) > time.time():
            continue                                  # 잠시 뒤 다시 시도할 이미지
        data = f.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        try:
            kind = handle_history_image(data, sha, meta) if meta.get("mode") == "history" else handle_image(tg, data, sha, meta)
        except Exception as e:
            n = int(meta.get("tries", 0)) + 1
            print(f"가격표 처리 오류({n}번째):", type(e).__name__, e, flush=True)
            if n == 1 and meta.get("mode") != "history":
                tg.send("⚠️ [팬딩 서버 판독 단계 실패]\n이미지 수신은 완료됐지만 AI 처리 실패. 2분 뒤 재시도합니다. /판독 · /진단 확인")
                _hub_alert('4번 팬딩 가격표','warning','팬딩 서버 판독 단계 실패: 이미지 수신 완료, AI 처리 실패, 2분 뒤 재시도')
            if n < 5:                                 # 2분 뒤 다시 (Gemini 일시 장애 대비)
                meta.update(tries=n, retry_at=time.time() + 120, last_error=str(e)[:200])
                mf.write_text(json.dumps(meta, ensure_ascii=False))
                continue
            kind = "error"
            if meta.get("mode") != "history":
                tg.send(f"⚠️ [팬딩 가격표 처리 실패] (5번 시도)\n{html.escape(str(e))[:300]}\n"
                        "윈도우 PC에서 py fanding_fetch.py send 로 다시 보내거나 가격표를 직접 확인해 주세요.")
                _hub_alert('4번 팬딩 가격표','critical','팬딩 가격표 처리 실패 (5번 시도)')
        f.unlink(missing_ok=True)
        mf.unlink(missing_ok=True)
        if meta.get("mode") != "history":
            batch_done(tg, meta, kind)


def handle_history_image(data, sha, meta):
    """과거 가격표: 알림·주문 없이 기록만 (Gemini 판독 1번)"""
    with locked_state() as st:
        known = st.setdefault("kinds2", {})
        if known.get(sha):
            return known[sha]
    flag, parsed, why = read_and_judge(data)
    ok, _ = judge_sheet(flag, parsed)
    kind = "sheet" if ok else "other"
    if ok:
        log_history("past_sheet", {"date": parsed.get("close_date"), "parsed": parsed, "post": meta.get("post", "")})
    with locked_state() as st:
        st["kinds2"][sha] = kind
        st["kinds2"] = dict(list(st["kinds2"].items())[-800:])
        if ok:
            st["past_count"] = int(st.get("past_count", 0)) + 1
    return kind


def batch_done(tg, meta, kind):
    """한 글의 이미지 n장을 다 처리한 뒤, 글+필요 종가일당 누락 알림 한 번만 보낸다."""
    bid, n = meta.get("batch"), int(meta.get("count") or 0)
    if not bid or n <= 0:
        return
    with locked_state() as st:
        b = st.setdefault("batches", {}).setdefault(bid, {"n": n, "done": 0, "kinds": [], "at": time.time()})
        b["done"] += 1
        b["kinds"].append(kind)
        if b["done"] >= b["n"]:
            st["batches"].pop(bid, None)
            post = str(meta.get("post") or "").rstrip("/")
            post_key = hashlib.sha256(post.encode("utf-8")).hexdigest() if post else "batch:" + bid
            notice_key = str(meta.get("expected") or "") + ":" + post_key
            if any(k in ("wrong_date", "wrong_date_dup") for k in b["kinds"]) and not any(k in ("sheet", "sheet_dup") for k in b["kinds"]):
                # 초안에서 빠져 있던 부분 복원: 날짜 오독 배치 알림도 글+필요 종가일당 1회만 보낸다.
                # 이미지별 오독 알림과 중복되지 않게, 이 배치 알림은 1회로 제한한다.
                alerted = st.setdefault("wrong_date_post_alerted", {})
                if notice_key not in alerted:
                    alerted[notice_key] = now_kst().isoformat()
                    st["wrong_date_post_alerted"] = dict(list(alerted.items())[-800:])
                    seen = (st.get("wrong_dates") or {}).get(bid, "")
                    tg.send("최근 글 판독 완료: 필요한 종가일의 가격표를 아직 찾지 못했습니다."
                            + (" (이 글에서 읽은 종가일: " + html.escape(seen) + ")" if seen else "")
                            + " /진단 확인 · 다음 자동 재접속에서 재확인합니다.")
            elif not any(k in ("sheet", "sheet_dup", "error") for k in b["kinds"]):
                alerted = st.setdefault("missing_post_alerted", {})
                if notice_key not in alerted:
                    alerted[notice_key] = now_kst().isoformat()
                    st["missing_post_alerted"] = dict(list(alerted.items())[-800:])
                    tg.send(f"⚠️ [팬딩 글에서 가격표를 못 찾았어요]\n이미지 {b['n']}장을 확인했지만 모두 가격표가 아니었어요."
                            f"\n글: {html.escape(meta.get('post', ''))[:200]}\n가격표가 다른 글에 올라왔는지 확인해 주세요.")
        for k in [k for k, v in st["batches"].items() if time.time() - v.get("at", 0) > 86400]:
            st["batches"].pop(k, None)

def handle_image(tg, data, sha, meta):
    """sheet / sheet_dup / wrong_date / wrong_date_dup / other"""
    expected = meta.get("expected")
    # 필요한 종가일과 이미지 해시가 모두 같아야 중복으로 판단한다.
    wrong_key = f"{expected}:{sha}" if expected else ""
    attempt = str(meta.get("request_id") or meta.get("batch") or meta.get("at") or "")
    with locked_state() as st:
        known = st.setdefault("kinds2", {})
        recorded = next((sh for sh in st["sheets"].values() if sh.get("sha") == sha), None)
        retry_incomplete = bool(meta.get("request_id") and recorded and recorded.get("status") == "pending"
                                and recorded.get("reads_agree") is False)
        if (sha in st.get("seen", []) or known.get(sha) == "sheet") and not retry_incomplete:
            print("이미 받은 가격표 → 무시", flush=True); return "sheet_dup"
        if known.get(sha) == "other" and not meta.get("request_id"):
            return "other"
        # 같은 요청의 같은 오독 이미지는 재판독하지 않되, 새 요청 ID라면 반드시 재시도한다.
        if wrong_key and attempt and st.setdefault("wrong_date_attempts", {}).get(wrong_key) == attempt:
            return "wrong_date_dup"
    market = market_snapshot()
    flag, first, why = read_and_judge(data)
    first_ai = LAST_PROVIDER["name"]
    ok, strong = judge_sheet(flag, first, market)
    print(f"판별: AI={flag} 날짜·종가일치={strong} → {'가격표' if ok else '아님'} ({why})", flush=True)
    if not ok:
        with locked_state() as st:
            st["kinds2"][sha] = "other"
            st["kinds2"] = dict(list(st["kinds2"].items())[-500:])
        return "other"
    second = None
    if expected and first.get("close_date") != expected:
        got = str(first.get("close_date") or "")
        refs = [x for x in ((market or {}).get("price"), (market or {}).get("prev_close")) if x]
        close_now = bool(first.get("close") and any(abs(first["close"] - x) / x <= 0.005 for x in refs))
        corrected = False
        second_date = ""
        second_ai = ""
        failure = "older_reference_sheet" if got and got < expected and not close_now else "date_mismatch"
        if close_now:
            try:
                second = gemini_read(data, PROMPTS[1], avoid=first_ai)
                second_ai = LAST_PROVIDER["name"]
                second_date = str(second.get("close_date") or "")
                # 기존 core의 종가/매수가/매도가 + 보유 평단/개수까지 검증한다.
                numbers_agree = (core(first)[1:] == core(second)[1:] and
                                 all(first.get(k) == second.get(k) for k in ("avg_price", "holding_qty")))
                if second_ai != first_ai and second_date == expected and numbers_agree:
                    # 원본 오독 날짜는 replay에 남기고, 저장/안전점검용 두 판독은 정정된 동일 날짜로 기록.
                    first = dict(first, close_date=expected)
                    corrected = True
                    replay("wrong_date_crosscheck", "corrected", "different_ai_numbers_agree",
                           event_type="decision", first_date=got, second_date=second_date, expected=expected,
                           first_ai=first_ai, second_ai=second_ai)
                else:
                    failure = ("same_provider" if second_ai == first_ai else
                               "second_date_mismatch" if second_date != expected else "numbers_mismatch")
            except Exception as e:
                failure = "second_read_failed"
                print("날짜 오독 교차 확인 실패:", type(e).__name__, flush=True)
        if not corrected:
            replay("wrong_date_crosscheck", "rejected", failure, event_type="decision",
                   first_date=got, second_date=second_date, expected=expected,
                   first_ai=first_ai, second_ai=second_ai)
            notify = False
            with locked_state() as st:
                st.setdefault("wrong_dates", {})[meta.get("batch") or "-"] = got
                st["wrong_dates"] = dict(list(st["wrong_dates"].items())[-20:])
                attempts = st.setdefault("wrong_date_attempts", {})
                attempts[wrong_key] = attempt
                st["wrong_date_attempts"] = dict(list(attempts.items())[-800:])
                # 예전 참고 표는 경고 없이 넘기고, 실제 날짜 오독/불일치만 이미지별 한 번 알림.
                if not (got and got < expected and not close_now):
                    alerted = st.setdefault("wrong_date_alerted", {})
                    if wrong_key not in alerted:
                        alerted[wrong_key] = now_kst().isoformat()
                        st["wrong_date_alerted"] = dict(list(alerted.items())[-800:])
                        notify = True
            if notify:
                if close_now:
                    tg.send("⚠️ [가격표 날짜 오독 의심]\n읽은 종가일 " + html.escape(got) + " / 필요 " + html.escape(expected)
                            + "\n다른 AI 교차 확인에서도 날짜·핵심 숫자를 확정하지 못했습니다.\n주문에 사용하지 않음 · /재판독 또는 가격표 직접 확인")
                else:
                    tg.send("재수집 이미지 종가일 불일치: " + html.escape(got) + " / 필요 " + html.escape(expected) + " · 주문에 사용하지 않음")
            return "wrong_date"
    if second is None:  # 날짜가 처음부터 맞던 기존 정상 가격표 경로
        try:
            second = gemini_read(data, PROMPTS[1], avoid=first_ai)
            print(f"교차 확인: 1차 {first_ai} · 2차 {LAST_PROVIDER['name']}", flush=True)
        except Exception as e:          # 기존 동작 유지: 두 번째 판독 실패 시 알림, 자동주문은 차단
            print("확인용 두 번째 판독 실패:", e, flush=True)
            second = dict(first, close=-1)
    reads = [first, second]
    agree = core(reads[0]) == core(reads[1])
    if not agree:
        # 풀이님 지시(2026-12-21): 두 판독이 다르면 다른 AI로 한 번 더 검증해 다수결로 진행
        try:
            third = gemini_read(data, PROMPTS[0], avoid=LAST_PROVIDER["name"])
            third_ai = LAST_PROVIDER["name"]
            if core(third) == core(first):
                agree = True
            elif core(third) == core(second):
                first, agree = second, True
            reads.append(third)
            replay("p_third_read", "agree" if agree else "mismatch", "majority" if agree else "no_majority",
                   event_type="decision", first_ai=first_ai, third_ai=third_ai)
        except Exception as e:
            print("세 번째 판독 실패:", e, flush=True)
    parsed = first
    IMAGES.mkdir(parents=True, exist_ok=True)
    img_name = f"{parsed['close_date'] or 'unknown'}_{sha[:8]}.jpg"
    (IMAGES / img_name).write_bytes(data)
    with locked_state() as st:
        st["seen"] = (st.get("seen", []) + [sha])[-60:]
        st.setdefault("kinds2", {})[sha] = "sheet"
        date = parsed["close_date"]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date or ""):
            tg.send("가격표에서 날짜를 못 읽었어요. 주문하지 않습니다. 직접 확인해 주세요.")
            return "sheet"
        old = st["sheets"].get(date)
        if old and old["status"] in ("submitted", "partial", "submitting"):
            tg.send(f"⚠️ [{price_label(old)} 가격표가 바뀐 것 같아요] (이미 주문 접수 후)\n자동으로 고치지 않았어요. 앱에서 직접 확인해 주세요.")
            return "sheet"
        sd = datetime.strptime(date, "%Y-%m-%d").date()
        sheet = {"date": date, "img": img_name, "sha": sha, "parsed": parsed, "reads": reads, "reads_agree": agree,
                 "market": market, "mult": int(st["multiplier"]), "status": "pending", "ver": (old or {}).get("ver", 0) + 1,
                 "us_date": next_session_date(sd).strftime("%Y%m%d"), "received": now_kst().isoformat(),
                 "post": meta.get("post", ""), "orders": [], "alarm_sent": False, "msg_id": (old or {}).get("msg_id")}
        # 배수 맞추기: 그날 따라잡기 수량을 한 번만 계산해 시트에 저장 (재판독이면 예전 저장값 재사용)
        if old and old.get("catchup_qty") is not None and catchup_plan(st):
            sheet["catchup_qty"] = old["catchup_qty"]
            sheet["catchup_price"] = old.get("catchup_price")
        _, _, cu_ended = apply_catchup_to_sheet(st, sheet, market)
        if cu_ended:
            tg.send("✅ [배수 맞추기 완료]\n부족분이 없어졌어요. 목표 배수에 맞는 보유가 됐습니다.")
        sheet["checks"], sheet["auto_ok"] = run_checks(sheet, sheet["mult"], market)
        log_history("sheet", {"date": date, "parsed": parsed, "reads_agree": agree, "market": market,
                              "mult": sheet["mult"], "us_date": sheet["us_date"], "post": sheet["post"], "img": img_name})
        if old and old["status"] == "cancelled":
            sheet["status"] = "cancelled"
        st["sheets"][date] = sheet
        for k in sorted(st["sheets"])[:-20]:
            st["sheets"].pop(k, None)
        head = "📋 [팬딩 가격표가 바뀌었어요 (새 숫자)]" if old else "📋 [팬딩 가격표 도착]"
        if sheet["status"] == "pending":
            send_sheet_alert(tg, sheet, head, st)
    if agree:   # 수익금 분리 그림자 기록 (주문·계좌 조회 없음, 실패해도 매매에 영향 없음) — 두 번 판독이 일치한 표만
        try:
            import fanding_vault
            fanding_vault.shadow_on_sheet(parsed, HOME)
        except Exception as e:
            print("vault 그림자 기록 실패(무시):", type(e).__name__, flush=True)
    return "sheet"


# ---------------------------------------------------------- 주문 접수
def pc_status_lines():
    """조기 알림용: 실제 표 수집 경로(Muse 05:00 작업 → 서버 수신) 상태 2줄.
    한국 PC·서버 수집기는 2026-11-13에 중단돼서 그쪽 보고 시간은 더 이상 보지 않는다."""
    out = []
    try:
        b = load(BRIDGE, {}) or {}
        last = b.get("last_received") or {}
        at = last.get("at")
        if at:
            s = str(at)
            shown = s[:16].replace("T", " ") if len(s) >= 16 else s
            out.append("표 수집(Muse 05:00): 최근 서버 수신 " + shown + " (" + str(last.get("mode") or "미확인") + ")")
        else:
            out.append("표 수집(Muse 05:00): 최근 서버 수신 기록 없음")
    except Exception:
        out.append("표 수집(Muse 05:00): 확인 실패")
    out.append("한국 PC 수집기는 2026-11-13에 중단됨 — PC 전원·로그인은 원인이 아님")
    return "\n".join(out)


def auto_retry(tg, sh, c, now):
    """접수 일부 실패 → 마감 전 자동 재시도 (중복주문 방지 확인 후). 상태를 'retry' 로 바꾸면 아래 접수 단계가 처리"""
    limit = int(c.get("auto_retry_max", 3) or 0)
    if limit <= 0 or sh.get("auto_retry", 0) >= limit or any(o.get("warn") for o in sh.get("orders", [])):
        return
    if now >= deadlines(sh)[2] - timedelta(minutes=2):
        return
    last = sh.get("auto_retry_at")
    if not last:
        sh["auto_retry_at"] = now.isoformat(); return          # 처음 본 실패: 간격만큼 기다렸다가
    if now - datetime.fromisoformat(last) < timedelta(minutes=int(c.get("auto_retry_min", 10))):
        return
    sh["auto_retry_at"] = now.isoformat()
    try:   # 중복 방지: 메리츠에 살아 있는 SOXL 예약 수가 우리가 접수 확인한 수보다 많으면 '실패'가 사실 접수됐을 수 있음
        from meritz_client import Meritz
        day = now.strftime("%Y%m%d")
        rows = Meritz().reserved_active(day, day)
        sym = str(c.get("symbol", "SOXL")).upper()
        mine = [r for r in rows if any(str(v).strip().upper() == sym for v in r.values())] or rows
        if len(mine) > sum(1 for o in sh["orders"] if o.get("no")):
            sh["auto_retry"] = limit
            tg.send(f"⏸️ [{sh['date']} 자동 재시도 안 함]\n실패로 기록된 주문이 메리츠에는 이미 접수됐을 수 있어요 "
                    f"(살아 있는 예약 {len(mine)}건). 메리츠 앱에서 확인 후 필요하면 [실패한 것만 다시] 버튼을 눌러 주세요.")
            return
    except Exception as e:
        sh["auto_retry"] = limit
        tg.send(f"⏸️ [{sh['date']} 자동 재시도 안 함] — 메리츠 예약 목록 확인 실패({html.escape(type(e).__name__)}). "
                "앱에서 확인 후 버튼으로 다시 넣어 주세요.")
        return
    sh["auto_retry"] = sh.get("auto_retry", 0) + 1
    sh["status"] = "retry"
    tg.send(f"🔄 [{sh['date']} 실패한 주문 자동 재시도] ({sh['auto_retry']}/{limit}) — 결과를 곧 알려 드려요.")


def submit(tg, sheet, confirm_warn=False):
    from meritz_client import Meritz, WarnNeeded
    c = cfg()
    m = Meritz()
    if not sheet["orders"]:   # 처음 접수에만 매도가능 다시 조회 (재시도·실패 줄 다시 넣기 때는 수량 고정 → 중복 방지)
        try:
            hold, sellable, ex, _ = m.holding(c["symbol"])
            sheet.setdefault("market", {}).update(holding=hold, sellable=sellable, exch_id=ex or (sheet.get("market") or {}).get("exch_id"))
            remember_exch(c["symbol"], ex)
        except Exception as e:
            print("접수 직전 잔고 조회 실패 (마지막 조회값 사용):", e, flush=True)
    exch = c.get("exch_id") or (sheet.get("market") or {}).get("exch_id") or seen_exch(c["symbol"])
    if not exch:
        exch = market_snapshot().get("exch_id")
    if not exch:
        raise RuntimeError("거래소 번호(exch_id)를 몰라 주문 못 함 → /etc/bot-office/fanding.json 에 exch_id 설정")
    done = {(o["side"], o["price"], o["qty"]) for o in sheet["orders"] if o.get("no")}
    results = []
    for side, price, qty in order_lines(sheet):
        if (side, price, qty) in done:
            continue
        o = {"side": side, "price": price, "qty": qty, "at": now_kst().isoformat()}
        try:
            r = m.reserve(side, c["symbol"], exch, qty, price, sheet["us_date"], confirm_warn=confirm_warn,
                          hour_code=str(c.get("reserve_time", "2")))
            o["no"] = r["no"]
            o["rsv_date"] = now_kst().strftime("%Y%m%d")
            o["hour"] = str(c.get("reserve_time", "2"))
        except WarnNeeded as e:
            o["warn"] = str(e)
        except Exception as e:
            o["err"] = str(e)
        sheet["orders"] = [x for x in sheet["orders"] if (x["side"], x["price"], x["qty"]) != (side, price, qty)] + [o]
        results.append(o)
        time.sleep(0.3)
    ok = all(o.get("no") for o in sheet["orders"]) and len(sheet["orders"]) == len(order_lines(sheet))
    sheet["status"] = "submitted" if ok else "partial"
    log_history("orders", {"date": sheet["date"], "us_date": sheet["us_date"], "mult": sheet["mult"],
                           "by": sheet.get("approved_by"), "orders": sheet["orders"]})
    L = [f"{'✅ [메리츠 예약주문 완료]' if ok else '⚠️ [메리츠 예약주문 일부 실패]'} · {price_label(sheet)} 가격표"
         f" · {'자동' if sheet.get('approved_by') == 'auto' else '승인'}"]
    for o in sheet["orders"]:
        tag = f"접수 #{o['no']}" if o.get("no") else (f"증권사 경고: {o['warn']}" if o.get("warn") else f"{o.get('err')}")
        L.append(f"{'매수' if o['side'] == 'buy' else '매도'} {o['price']:g} × {o['qty']} → {html.escape(str(tag))[:200]}")
    rows = None
    if any(o.get("warn") for o in sheet["orders"]):
        L.append("\n증권사 '주문 착오 방지' 경고예요. 숫자가 맞으면 아래 버튼으로 경고 확인 후 다시 넣어요.")
        rows = [[{"text": "경고 확인하고 주문", "callback_data": f"fd:wy:{sheet['date']}:{sheet['ver']}"}]]
    elif not ok:
        rows = [[{"text": "실패한 것만 다시", "callback_data": f"fd:re:{sheet['date']}:{sheet['ver']}"}]]
    L += account_lines(sheet, account_snapshot(m))
    tg.send("\n".join(L), rows)


# ---------------------------------------------------------- 시간표 처리
def cleanup_images(st):
    """처리가 끝난 가격표 이미지는 서버에서 지움 (텔레그램 알림에 원본이 남아 있음). 남은 것도 3일 지나면 삭제"""
    done = ("submitted", "cancelled", "skipped", "expired")
    for sh in st["sheets"].values():
        if sh.get("img") and sh["status"] in done:
            (IMAGES / sh["img"]).unlink(missing_ok=True)
            sh["img"] = ""
    if IMAGES.exists():
        for f in IMAGES.glob("*"):
            if time.time() - f.stat().st_mtime > 3 * 86400:
                f.unlink(missing_ok=True)


def tick(tg):
    c = cfg()
    now = now_kst()
    sub_h, sub_m = hm(c["submit_kst"])
    with locked_state() as st:
        for date, sh in st["sheets"].items():
            if sh["status"] == "partial":
                auto_retry(tg, sh, c, now)
            if sh["status"] not in ("pending", "approved", "retry", "retry_warn"):
                continue
            alarm, auto, cutoff = deadlines(sh)
            if now >= cutoff:
                if sh["status"] != "pending":
                    tg.send(f"{price_label(sh)} 가격표: 예약 마감({cutoff:%H:%M})이 지나 주문을 못 넣었어요.")
                else:
                    tg.send(f"{price_label(sh)} 가격표: 마감이 지나 이번 주문은 넘어갑니다.")
                clear_sheet_buttons(tg, sh)
                sh["status"] = "expired"
                continue
            if sh["status"] == "pending" and sh.get("notice_pending") and now >= sheet_notice_time(sh):
                send_sheet_alert(tg, sh, sh.get("notice_head") or "📋 [팬딩 가격표 도착]", st)
            if sh["status"] == "pending" and c["auto_order"]:
                due = auto_due(sh, c, now)
                if due == "late" and not sh.get("auto_late"):      # 고른 시각이 이미 지남 → 소급 자동주문 안 함, 수동 결정
                    sh["auto_late"] = True
                    mode = auto_mode(c)
                    track_buttons(sh, tg.send(f"⏰ [{AUTO_MODES[mode]}({auto_mode_time(sh, mode):%H:%M})가 이미 지나] · {price_label(sh)} 가격표는 자동주문 안 해요.\n"
                            "주문하려면 아래 버튼으로 결정해 주세요.", sheet_rows(sh)))
                    continue
                if due == "fire" and not sh.get("auto_skipped"):
                    if sh["auto_ok"]:
                        clear_sheet_buttons(tg, sh)
                        sh["status"], sh["approved_by"] = "approved", "auto"
                        tg.send(f"🤖 [버튼이 안 눌려 자동주문 진행] · {price_label(sh)} 가격표 (점검 모두 통과)")
                    else:
                        # 1.14.4: 자동주문만 안 함. 상태는 결정 대기 그대로 → 버튼 유지, 마감 전까지 직접 결정 (예전: skipped + 버튼 삭제)
                        sh["auto_skipped"] = True
                        bad = "\n".join("  · " + html.escape(x["msg"]) for x in sh["checks"] if not x["ok"])
                        track_buttons(sh, tg.send(f"⏸️ [자동주문 안 함] · {price_label(sh)} 가격표\n안전점검을 통과 못 했어요:\n{bad}\n"
                                                  f"숫자가 맞으면 마감({cutoff:%m/%d %H:%M}) 전까지 아래 주문 버튼으로 직접 주문할 수 있어요.",
                                                  sheet_rows(sh)))
                    continue
                if now >= alarm and not sh.get("alarm_sent"):
                    sh["alarm_sent"] = True
                    mode = auto_mode(c)
                    at = auto_mode_time(sh, mode)
                    left = int((at - now).total_seconds() // 60)
                    when = (f"{left}분 뒤({at:%H:%M}) " if not mode else f"{AUTO_MODES[mode]}({at:%H:%M}) ")
                    tail = (("자동주문합니다." if sh["auto_ok"] else "점검 미통과라 자동주문 안 합니다.") if not sh.get("auto_late")
                            else "시각이 지나 자동주문 안 합니다.")
                    track_buttons(sh, tg.send(f"⏰ [주문 확인 마감 30분 전] · {price_label(sh)} 가격표\n" + when + tail
                            + "\n지금 결정하려면 아래 버튼을 눌러 주세요.", sheet_rows(sh)))
                    continue
            if sh["status"] in ("approved", "retry", "retry_warn") and (now.hour, now.minute) >= (sub_h, sub_m):
                warn = sh["status"] == "retry_warn"
                sh["status"] = "submitting"
                save(STATE, st)
                try:
                    submit(tg, sh, confirm_warn=warn)
                except Exception as e:
                    sh["status"] = "partial"
                    tg.send(f"⚠️ [주문 접수 오류] · {date}\n{html.escape(str(e))[:400]}",
                            [[{"text": "다시 시도", "callback_data": f"fd:re:{date}:{sh['ver']}"}]])
        # 가격표가 안 오는 날 알림: 미국 장 다음 날 한국 오전, 정해진 시각까지 안 오면 1번만
        exp = last_session_date(now)
        key = f"missing:{exp.isoformat()}"
        due = exp + timedelta(days=3 if exp.weekday() == 4 else 1)   # 금요일 가격표는 월요일 아침에 받음
        ekey = f"missing:early:{exp.isoformat()}"
        if (exp.isoformat() not in st["sheets"] and now.date() == due and c.get("missing_early_kst")
                and (now.hour, now.minute) >= hm(c["missing_early_kst"]) and not st.get(ekey) and not st.get(key)):
            st[ekey] = True
            tg.send(f"📋 [{exp.isoformat()} 가격표가 아직 없어요] ({c['missing_early_kst']} 조기 확인)\n"
                    + pc_status_lines() + "\n휴장일이면 무시하세요. 11:00에 한 번 더 확인해요.",
                    [[{"text": "재판독 요청", "callback_data": "fm:rs"}, {"text": "진단", "callback_data": "fm:dg"}]])
        if (exp.isoformat() not in st["sheets"] and now.date() == due
                and (now.hour, now.minute) >= hm(c["missing_alert_kst"]) and not st.get(key)):
            st[key] = True
            tg.send(f"📋 [{exp.isoformat()} 가격표가 아직 안 왔어요] ({c['missing_alert_kst']} 기준)\n"
                    "Muse 05:00 표 수집이 아직 안 됐어요. (휴장일이면 무시)")
        for k in sorted(k for k in st if k.startswith("missing:"))[:-10]:
            st.pop(k, None)
        cleanup_images(st)
    try:
        auto_fx_tick(tg, now)            # 부족금 자동환전 (켜졌을 때만, 잠금 밖에서)
    except Exception as e:
        print("P 자동환전 점검 오류:", type(e).__name__, e, flush=True)
    try:
        auto_rfx_tick(tg, now)           # 원화 역자동환전 (켜졌을 때만, 조건 미달은 조용히)
    except Exception as e:
        print("P 역자동환전 점검 오류:", type(e).__name__, e, flush=True)


def loop():
    tg = TG()
    print(f"팬딩 가격표 담당 v{VERSION} 시작", flush=True)
    with locked_state() as st:   # 접수 도중 꺼졌던 건은 '일부 실패'로 돌려 다시 시도 버튼이 보이게
        for d, sh in st["sheets"].items():
            if sh["status"] == "submitting":
                sh["status"] = "partial"
                tg.send(f"{d} 가격표 주문 접수 도중 프로그램이 다시 켜졌어요. 메리츠 앱에서 접수 여부를 확인해 주세요.",
                        [[{"text": "빠진 것만 다시", "callback_data": f"fd:re:{d}:{sh['ver']}"}]])
    if tg.own:
        print("팬딩 전용 텔레그램 봇 사용 (버튼·명령을 직접 받음)", flush=True)
        if not load(HOME / "tg_offset.json", {}).get("hello"):
            tg.send(f"✅ [팬딩 봇 연결 완료] (v{VERSION})\n앞으로 팬딩 가격표 알림·주문 버튼은 여기로 와요.\n" + HELP_TEXT)
            save(HOME / "tg_offset.json", {"hello": True})
    while True:
        _hub_beat('4번 팬딩 가격표')
        try:
            process_inbox(tg)
            recovery_tick(tg)
            tick(tg)
        except Exception as e:
            print("루프 오류:", type(e).__name__, e, flush=True)
        try:
            import fanding_vr6
            fanding_vr6.tick(tg)
        except Exception as e:
            print("VR6 점검 오류:", type(e).__name__, e, flush=True)
        past_export_tick()            # 1.14.1 과거 숫자 파일 (자체 예외 처리 · 알림 없음)
        # 1.14.3: 과거 숫자 파일 자동 전송 없음 — 🛠 도구 [📥 과거자료 다운] 버튼으로만 (past_download)
        if tg.own:
            poll_own_bot(tg)          # 약 15초 동안 버튼·명령 기다림
        else:
            time.sleep(20)
        if _file_changed():   # 업데이트 비서가 새 코드를 넣으면 스스로 다시 시작
            print("새 코드 감지 → 다시 시작", flush=True)
            os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)] + sys.argv[1:])


HELP_TEXT = ("📋 /가격표 최근 가격표·주문 상태\n📐 /배수 현재 배수 · /배수 입력창에 숫자(1~50) 보내면 확인 후 바뀜 (/배수 6 도 확인 화면으로)\n"
             "📐 /맞추기 배수 맞추기(따라잡기) — 부족한 보유를 정한 거래일 수 동안 매일 조금씩 추가 매수 · /맞추기 뒤 입력창에 거래일 수(1~60) 보내기 · /맞추기 12 12일로 확인 화면\n"
             "🤖 /자동 자동주문 상태 · /자동켜기 · /자동끄기\n📜 /과거 과거 가격표 수집 현황 · /과거자료다운 과거 숫자 파일 받기(누를 때만) · /빠진날짜 빠진 매매일 목록\n"
             "🔄 /재판독 PC 사이트 재접속·최신 자료 요청 · /진단 단계별 상태\n"
             "🔍 /판독 오늘 쓰는 이미지 판독 AI (Gemini·DeepSeek)\n"
             "⏰ /발주시간 예약 발주 시간 보기·바꾸기 · /재예약 오늘 예약을 새 시간으로 다시 · /재예약강제 앱에서 직접 다 취소했을 때 취소 없이 새로 넣기\n"
             "💱 /환전 금액(0 초과 ~ $99,999)을 숫자로 보내기 → 확인 → 실행 · /환전 [금액] 바로 확인 화면 (실행은 확인 화면 버튼으로만)\n"
             "💱 /자동환전 부족금 자동환전 상태 · /자동환전켜기 · /자동환전끄기 (P 계좌만, 기본 꺼짐, 평일 09:00~15:30)\n"
             "💱 /역환전자동 남는 달러 원화로 역자동환전 상태 · /역환전자동켜기 · /역환전자동끄기 (P 계좌만, 기본 꺼짐)")

# ---------------------------------------------------------- 4번 봇 하단 버튼 메뉴
# 버튼은 기존 명령 글자와 똑같이 처리된다(새 기능이 아니라 같은 기능을 버튼으로 누르는 것).
# (key, 버튼 글자, 명령) — key 는 알림 안 인라인 버튼(fm:key)에서도 씀
MENU_ITEMS = [("pr", "가격표", "/가격표"), ("fx", "환전", "/환전"), ("mt", "배수", "/배수"),
              ("cu", "배수 맞추기", "/맞추기"),
              ("dg", "진단", "/진단"), ("rs", "재판독", "/재판독"),
              ("rt", "발주시간", "/발주시간"), ("rr", "재예약", "/재예약"), ("rf", "재예약 강제", "/재예약강제"),
              ("vi", "판독 AI", "/판독"), ("ps", "과거 수집", "/과거"), ("hp", "P 도움말", "/help"),   # 1.10.0 글자
              ("au", "자동주문", "/자동"), ("pd", "과거자료 다운", "/과거자료다운")]   # 1.14.3
MENU_ALIAS = {label: cmd for _, label, cmd in MENU_ITEMS}
MENU_ALIAS.update({"도움말": "/help"})          # 1.10.0 전 하단 버튼 글자
MENU_CMD = {key: cmd for key, _, cmd in MENU_ITEMS}

P_LABEL, VR6_LABEL, HOME_LABEL, HELP_LABEL = "P 매매", "VR6 매매", "처음", "전체 도움말"
ALL_LABEL = "전체 현황"          # v1.6.0 첫 화면 3번째 칸: P·VR6 상태를 한 번에
P_TOOLS_LABEL, P_BACK_LABEL = "도구", "메뉴"
OLD_P_LABELS = ("P 메뉴", "P 메뉴")            # 예전 키보드가 남아 있어도 동작
OLD_HOME_LABELS = ("메인 메뉴",)
AUTO_ON_LABEL, AUTO_OFF_LABEL = "자동 켜짐", "자동 꺼짐"          # 옛 글자 (별칭으로만)
# 1.14.0 메뉴 토글 = 동작 표시 (꺼져 있으면 ⚡ 켜기, 켜져 있으면 💤 끄기). P·VR6 같은 글자
AUTO_ON_BTN, AUTO_OFF_BTN = "자동 켜기", "자동 끄기"
FX_ON_BTN, FX_OFF_BTN = "자동환전 켜기", "자동환전 끄기"
RFX_ON_BTN, RFX_OFF_BTN = "역자동환전 켜기", "역자동환전 끄기"


def main_keyboard():
    """/start 첫 화면"""
    return [[{"text": P_LABEL}, {"text": VR6_LABEL}], [{"text": ALL_LABEL}, {"text": HELP_LABEL}]]


def menu_keyboard():
    """P 메뉴: 자주 쓰는 6개 + 도구·처음. 자동 버튼 글자는 지금 상태 (1.14.3: 진단·재판독은 도구로)"""
    auto = AUTO_OFF_BTN if cfg()["auto_order"] else AUTO_ON_BTN
    return [[{"text": "가격표"}, {"text": "환전"}], [{"text": auto}, {"text": "배수"}],
            [{"text": auto_fx_label()}, {"text": auto_rfx_label()}],
            [{"text": "배수 맞추기"}],
            [{"text": P_TOOLS_LABEL}, {"text": HOME_LABEL}]]


def tools_keyboard():
    return [[{"text": "발주시간"}, {"text": "재예약"}], [{"text": "재예약 강제"}, {"text": "판독 AI"}],
            [{"text": "진단"}, {"text": "재판독"}],
            [{"text": "과거 수집"}, {"text": "과거자료 다운"}], [{"text": "도움말"}, {"text": P_BACK_LABEL}]]


# ---------- P·VR6 가 같은 글자를 쓰는 버튼 → 지금 보고 있는 메뉴로 보냄 (1.10.1)
MENU_MODE = HOME / "menu_mode.json"
P_KB_MARKS, VR6_KB_MARKS, HOME_KB_MARKS = ("가격표", "발주시간"), ("주문표", "받은 표"), ("P 매매",)
SHARED = {"환전": ("/환전", "/vr6환전"), "배수": ("/배수", "/vr6배수"), "진단": ("/진단", "/vr6진단"),
          "재판독": ("/재판독", "/vr6재판독"), "도구": (P_TOOLS_LABEL, "/vr6도구"), "도움말": ("/help", "/vr6도움말"),
          "메뉴": ("/p", "/vr6"), AUTO_ON_LABEL: (AUTO_ON_LABEL, "/vr6자동전환"), AUTO_OFF_LABEL: (AUTO_OFF_LABEL, "/vr6자동전환"),
          AUTO_FX_ON_LABEL: ("/자동환전전환", "/vr6자동환전전환"), AUTO_FX_OFF_LABEL: ("/자동환전전환", "/vr6자동환전전환"),
          AUTO_RFX_ON_LABEL: ("/역환전자동전환", "/vr6역환전자동전환"), AUTO_RFX_OFF_LABEL: ("/역환전자동전환", "/vr6역환전자동전환")}
SHARED.update({AUTO_ON_BTN: ("/자동켜기", "/vr6자동켜기"), AUTO_OFF_BTN: ("/자동끄기", "/vr6자동끄기"),
               FX_ON_BTN: ("/자동환전켜기", "/vr6자동환전켜기"), FX_OFF_BTN: ("/자동환전끄기", "/vr6자동환전끄기"),
               RFX_ON_BTN: ("/역환전자동켜기", "/vr6역환전자동켜기"), RFX_OFF_BTN: ("/역환전자동끄기", "/vr6역환전자동끄기")})
TOGGLE_LABELS = (AUTO_ON_LABEL, AUTO_OFF_LABEL, AUTO_FX_ON_LABEL, AUTO_FX_OFF_LABEL, AUTO_RFX_ON_LABEL, AUTO_RFX_OFF_LABEL,
                 AUTO_ON_BTN, AUTO_OFF_BTN, FX_ON_BTN, FX_OFF_BTN, RFX_ON_BTN, RFX_OFF_BTN)   # 누르면 바로 바뀌는 버튼


def remember_menu(keyboard):
    try:
        labels = {b.get("text") for row in keyboard for b in row}
        mode = ("vr6" if labels & set(VR6_KB_MARKS) else "p" if labels & set(P_KB_MARKS)
                else "home" if labels & set(HOME_KB_MARKS) else None)
        if mode and load(MENU_MODE, {}).get("mode") != mode:
            save(MENU_MODE, {"mode": mode, "at": now_kst().isoformat(timespec="seconds")})
    except Exception as e:
        print("메뉴 모드 기록 실패:", e, flush=True)


MENU_UNKNOWN = "__menu_unknown__"


def route_shared(t):
    """같은 글자 버튼이면 지금 메뉴(P/VR6)의 명령으로 바꿈. 모르면 P (1.10.0 전 동작과 같음).
    단 자동(누르면 바로 바뀜)은 어느 메뉴인지 모르면 아무것도 바꾸지 않고 메뉴를 다시 열게 함"""
    if t not in SHARED:
        return t
    mode = load(MENU_MODE, {}).get("mode")
    if mode not in ("p", "vr6") and t in TOGGLE_LABELS:
        return MENU_UNKNOWN
    return SHARED[t][1 if mode == "vr6" else 0]


STATUS_KO = {"pending": "결정 대기", "approved": "주문 대기", "submitting": "접수 중", "submitted": "접수 완료",
             "partial": "일부 실패", "retry": "다시 접수 대기", "retry_warn": "경고 확인 후 접수 대기",
             "cancelled": "이번엔 안 함", "skipped": "자동주문 안 함", "expired": "마감 지남"}


def p_status_line():
    """📡 [P매매 레이더] — 메뉴·처음 화면용 (판55). 이모티콘으로 구역 구분."""
    c, st = cfg(), load(STATE, {})
    sheets = st.get("sheets") or {}
    last = sheets[max(sheets)] if sheets else None
    on = "🟢 가동중" if c['auto_order'] else "🔴 꺼짐"
    lines = [
        f"📡 [P매매 레이더] ({on} · {c['symbol']} · 배수 ×{st.get('multiplier', c['multiplier'])})",
        f"🤖 [자동] 자동 {'켜짐' if c['auto_order'] else '꺼짐'} · 자동환전 {'켜짐' if auto_fx_state(st)[0] else '꺼짐'} · 역자동환전 {'켜짐' if auto_rfx_state(st)[0] else '꺼짐'}",
    ]
    plan = catchup_plan(st)
    if plan:
        lines.append(f"📐 [배수 맞추기] 목표 ×{plan.get('target_mult')} · 총 {plan.get('total')}주 · "
                     f"{plan.get('days')}거래일 중 {int(plan.get('applied', 0)) + 1}거래일째")
    lines.append("📈 [최근 가격표] " + (f"{last['date']} · {STATUS_KO.get(last['status'], last['status'])}" if last else "없음"))
    return "\n".join(lines)


def main_menu_text():
    """전체 현황 (판55): P 레이더 + VR6 레이더를 쌓음. 이모티콘으로 구역 구분."""
    try:
        import fanding_vr6
        vr6 = fanding_vr6.status_line()
    except Exception:
        vr6 = "📡 [VR6 레이더] 상태를 못 읽었어요 (/vr6진단)"
    return p_status_line() + "\n" + vr6 + "\n\n아래 버튼에서 골라 주세요."


# ---------- 자동주문 시간 선택 (1.14.0): 켤 때 판독후 30분뒤(A) / 마감 1시간전(B) 중 고름. 모드 없는 ON(legacy)은 마감 10분 전
AUTO_MODES = {"A": "판독후 30분뒤", "B": "마감 1시간전"}


def auto_mode(c=None):
    """켜져 있을 때의 모드 'A'/'B', 모드 없음(legacy)·꺼짐이면 None"""
    c = c or cfg()
    m = c.get("auto_mode")
    return m if c.get("auto_order") and m in AUTO_MODES else None


def auto_mode_time(sheet, mode):
    """자동주문 시각 (KST). A = 알림일 09:00 + 30분, B = 예약 마감 − 1시간, 모드 없음 = 기존 마감 10분 전"""
    if mode == "A":
        # 1.5.9: 판독후 30분뒤 = max(알림일 09:30, 실제 알림 발송 시각 + 30분). 발송 시각은 분 단위로 내림(09:00:03 발송 → 09:30)
        base = sheet_notice_time(sheet) + timedelta(minutes=30)
        try:
            sent = datetime.fromisoformat(str(sheet.get("notice_sent_at")))
        except (TypeError, ValueError):
            return base                     # 아직 알림 발송 기록 없음 → 예전처럼 09:30
        if sent.tzinfo is None:
            sent = sent.replace(tzinfo=KST)
        return max(base, sent.replace(second=0, microsecond=0) + timedelta(minutes=30))
    if mode == "B":
        return deadlines(sheet)[2] - timedelta(hours=1)
    return deadlines(sheet)[1]


def auto_due(sh, c, now):
    """'fire'(지금 자동주문) / 'late'(고른 시각이 이미 지나 소급 안 함) / 'wait'"""
    mode = auto_mode(c)
    at = auto_mode_time(sh, mode)
    if now < at:
        return "wait"
    if not mode:
        return "fire"                       # legacy: 기존 그대로
    if sh.get("auto_late"):
        return "late"                       # 1.5.9: 한 번 late 로 정해진 표는 알림을 다시 보내 발송 시각이 밀려도 소급 자동주문 안 함
    def after(x):
        try:
            return datetime.fromisoformat(str(x)) > at
        except (TypeError, ValueError):
            return True
    if after(c.get("auto_mode_at")) or not sh.get("notice_sent_at") or after(sh.get("notice_sent_at")):
        return "late"
    return "fire"


def p_ref_sheet(now=None):
    """시간 선택 화면의 기준 가격표: 결정 대기 중인 오늘 이후 가격표, 없으면 다음 주문일(가상)"""
    now = now or now_kst()
    today = now.strftime("%Y%m%d")
    sheets = load(STATE, {}).get("sheets") or {}
    for d in sorted(sheets, reverse=True):
        if sheets[d].get("status") == "pending" and str(sheets[d].get("us_date") or "") >= today:
            return sheets[d]
    return {"us_date": next_session_date(last_session_date(now)).strftime("%Y%m%d")}


def auto_pick_rows(prefix, times):
    return [[{"text": f"{AUTO_MODES['A']} ({times['A']:%H:%M})", "callback_data": f"{prefix}:am:A"}],
            [{"text": f"{AUTO_MODES['B']} ({times['B']:%H:%M})", "callback_data": f"{prefix}:am:B"}],
            [{"text": "취소", "callback_data": f"{prefix}:am:x"}]]


def p_auto_picker(tg):
    """자동 켜기 · /자동켜기: 바로 켜지 않고 시간 선택 화면"""
    sh = p_ref_sheet()
    times = {m: auto_mode_time(sh, m) for m in AUTO_MODES}
    tg.send("🤖 [P 자동주문 켜기 — 시간을 골라줘]\n(한국시간, " + (f"{price_label(sh)} 가격표 기준)" if sh.get("date") else "다음 가격표 기준)"),
            auto_pick_rows("fm", times))
    return True


def set_p_auto(tg, mode):
    """mode 'A'/'B' → 그 시각으로 켬, None → 끔(모드 지움)"""
    c = load(CFG, {})
    if mode in AUTO_MODES:
        c.update(auto_order=True, auto_mode=mode, auto_mode_at=now_kst().isoformat())
    else:
        c["auto_order"] = False
        c.pop("auto_mode", None); c.pop("auto_mode_at", None)
    save(CFG, c)
    if mode in AUTO_MODES:
        at = auto_mode_time(p_ref_sheet(), mode)
        tg.send(f"🤖 [P 자동주문 켜짐] — {AUTO_MODES[mode]} ({at:%H:%M})에 자동주문해요 (점검 통과 시).", keyboard=menu_keyboard())
    else:
        tg.send("🤖 [P 자동주문 꺼짐] — 버튼을 안 누르면 주문하지 않아요.", keyboard=menu_keyboard())
    return True


def toggle_auto(tg):
    """옛 버튼 글자(자동 켜짐/꺼짐) 별칭: 켜져 있으면 끄고, 꺼져 있으면 시간 선택"""
    return set_p_auto(tg, None) if cfg()["auto_order"] else p_auto_picker(tg)


def _vr6_text(tg, t):
    """VR6 메뉴 글자·명령 처리. 오류가 나도 P 흐름은 계속"""
    try:
        import fanding_vr6
        return fanding_vr6.handle_text(tg, t)
    except Exception as e:
        print("VR6 명령 오류:", type(e).__name__, e, flush=True)
        tg.send("VR6 처리 중 오류가 났어요. /vr6진단 으로 확인해 주세요.")
        return True


def mult_ask(tg_s):
    """v1.6.0 /배수 (숫자 없이): 설명 + 입력 기다림. 버튼 숫자판은 없앰"""
    with locked_state() as st:
        cur = st["multiplier"]
    tg_s.send(explain_text("P 배수", f"×{cur}", "1~50 사이 정수",
                           "가격표의 수량에 곱하는 수 (표 수량 × 배수 = 실제 주문 수량)",
                           "다음 가격표부터 곱하는 수가 바뀜. 대기 중인 오늘 가격표가 있으면 거기에도 바로 적용돼요", "6"))
    await_set("mult")
    return True


def mult_confirm(tg_s, n):
    """새 배수 확인 화면 (지금 값 → 새 값). [적용][취소] 눌러야 바뀜"""
    with locked_state() as st:
        cur = st["multiplier"]
    if n == cur:
        tg_s.send(f"지금 배수가 이미 ×{cur} 예요. 바뀐 것이 없어요."); return True
    _CFM["mult"] = (n, time.time())
    tg_s.send(f"📐 [P 배수 바꾸기 확인]\n지금 값 ×{cur} → 새 값 ×{n}\n"
              "누르면 바뀌고, 대기 중인 오늘 가격표가 있으면 거기에도 바로 적용돼요. 주문은 바로 나가지 않아요.",
              [[{"text": f"×{n}로 바꾸기", "callback_data": f"fm:mc:{n}"}, {"text": "취소", "callback_data": "fm:mx"}]])
    return True


def mult_apply(tg_s, n):
    with locked_state() as st:
        old = st["multiplier"]
        st["multiplier"] = n
        sh = _pending_sheet(st)
        msg = f"배수 변경 ×{old} → ×{n}"
        if sh:
            sh["mult"], sh["ver"] = n, sh["ver"] + 1
            sh["checks"], sh["auto_ok"] = run_checks(sh, n, sh.get("market"))
            tg_s.send(msg + "\n대기 중인 오늘 가격표에도 바로 적용했어요. 새 알림의 버튼으로 결정해 주세요.")
            send_sheet_alert(TG(), sh, "📋 [배수 바뀐 가격표]", st)
        else:
            tg_s.send(msg + "\n다음 가격표부터 적용돼요.")
    return True


def auto_rows(on):
    return [[{"text": ("[선택] " if on else "") + "켜기", "callback_data": "fm:au:1"},
             {"text": ("" if on else "[선택] ") + "끄기", "callback_data": "fm:au:0"}]]


def rt_rows(cur):
    btn = lambda k: {"text": ("[선택] " if str(k) == str(cur) else "") + RESERVE_NAMES[str(k)], "callback_data": f"fm:rt:{k}"}
    return [[btn(0), btn(3)], [btn(2), btn(1)]]


def menu_text(tg_s, t):
    """버튼이 가리키는 명령 하나를 명령 글자와 똑같이 처리. 처리했으면 True"""
    if t in ("/판독", "판독"):
        tg_s.send(vision_status()); return True
    if t in ("/과거", "과거"):
        st = load(STATE, {})
        tg_s.send(f"과거 가격표 수집: {st.get('past_count', 0)}개 기록됨 (윈도우 PC가 하루 10개씩 보내요)"); return True
    if t in ("/help", "도움말"):
        tg_s.send("📖 [P 사용법]\n" + HELP_TEXT); return True
    return bot_message(tg_s, t)


def poll_own_bot(tg):
    """팬딩 전용 봇의 버튼·명령 처리 (이 봇은 이 프로그램만 받으므로 충돌 없음)"""
    off = load(HOME / "tg_offset.json", {})
    try:
        ups = tg.updates(off.get("offset"))
    except Exception as e:
        print("텔레그램 받기 오류:", type(e).__name__, e, flush=True)
        time.sleep(5); return
    for u in ups:
        off["offset"] = u["update_id"] + 1
        try:
            if "callback_query" in u:
                cb = u["callback_query"]
                if str(((cb.get("message") or {}).get("chat") or {}).get("id")) == tg.chat:
                    bot_callback(tg, cb)
            elif "message" in u:
                m = u["message"]
                if str((m.get("chat") or {}).get("id")) != tg.chat:
                    continue
                t = _plain(m.get("text") or "")     # 예전 키보드의 이모티콘 글자도 같은 버튼으로
                if await_handle(tg, t):             # 숫자 입력 기다리는 중이면 여기서 처리
                    continue
                t = route_shared(t)        # P·VR6 같은 글자 버튼 → 지금 메뉴의 명령
                t = MENU_ALIAS.get(t, t)   # 하단 버튼 글자 → 같은 명령
                if t.lower() in ("/start", "?", "메뉴", "/menu") or t in (HOME_LABEL,) + OLD_HOME_LABELS:
                    tg.send(main_menu_text(), keyboard=main_keyboard())
                elif t == ALL_LABEL or t == "/현황":
                    tg.send(main_menu_text(), keyboard=main_keyboard())
                elif t == HELP_LABEL:
                    try:
                        import fanding_vr6
                        vh = "\n\n📖 [VR6 사용법]\n" + fanding_vr6.HELP
                    except Exception:
                        vh = ""
                    tg.send("📖 [P 사용법]\n" + HELP_TEXT + vh + "\n\n· 첫 화면은 /start", keyboard=main_keyboard())
                elif t in (P_LABEL, P_BACK_LABEL) + OLD_P_LABELS or t.lower() == "/p":
                    tg.send(p_status_line() + "\n아래 버튼에서 골라 주세요. 가끔 쓰는 기능은 도구에 있어요.", keyboard=menu_keyboard())
                elif t == P_TOOLS_LABEL:
                    tg.send("🛠️ [P 도구] — 가끔 쓰는 기능", keyboard=tools_keyboard())
                elif t in (AUTO_ON_LABEL, AUTO_OFF_LABEL):
                    toggle_auto(tg)
                elif t == MENU_UNKNOWN:
                    tg.send("P·VR6 중 어느 메뉴의 버튼인지 몰라서 아무것도 바꾸지 않았어요. 메뉴를 다시 열고 눌러 주세요.",
                            keyboard=main_keyboard())
                elif t.lower() in ("/help", "도움말"):
                    tg.send("📖 [P 사용법]\n" + HELP_TEXT + "\n\n· VR6 는 /vr6 · 첫 화면은 /start",
                            keyboard=menu_keyboard())
                elif t in ("/판독", "판독"):
                    tg.send(vision_status())
                elif t in ("/재판독", "재판독", "/판독요청"):
                    tg.send(request_scan())
                elif t in ("/진단", "진단"):
                    tg.send(diagnosis())
                elif t in ("/과거", "과거"):
                    st = load(STATE, {})
                    tg.send(f"과거 가격표 수집: {st.get('past_count', 0)}개 기록됨 (윈도우 PC가 하루 10개씩 보내요)")
                elif _vr6_text(tg, t):
                    pass
                elif not bot_message(tg, t):
                    tg.send("모르는 명령이에요. /start 로 메뉴를 열어 보세요.")
        except Exception as e:
            print("버튼·명령 처리 오류:", type(e).__name__, e, flush=True)
    if ups:
        save(HOME / "tg_offset.json", off)


_VR6_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fanding_vr6.py")


def _mtimes():
    out = []
    for f in (os.path.abspath(__file__), _VR6_FILE):
        try:
            out.append(os.path.getmtime(f))
        except OSError:
            out.append(0)
    return out


_LOADED_MTIME = _mtimes()


def _file_changed():
    return _mtimes() != _LOADED_MTIME


# ---------------------------------------------------------- 1.14.1 과거 가격표 숫자 파일 자동 갱신 (알림·주문 없음)
PAST_EXPORT = {"tried": 0.0, "err_day": ""}


def past_export_tick(now=None):
    """매일 past_export_after_kst(기본 12:00) 뒤, 10분마다 history.jsonl 변경 여부만 보고 바뀌었으면 숫자 파일 갱신"""
    now = now or now_kst()
    if now.strftime("%H:%M") < str(cfg().get("past_export_after_kst", "12:00")):
        return None
    if time.time() - PAST_EXPORT["tried"] < 600:
        return None
    PAST_EXPORT["tried"] = time.time()
    try:
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "export_past_sheet.py")
        spec = importlib.util.spec_from_file_location("export_past_sheet", path)   # 매번 새로 읽음 → 추출기만 바뀌어도 재시작 불필요
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        res = mod.auto_export(HOME)
        if res.get("status") != "skip":
            replay("past_export", res.get("status", ""), event_type="backfill",
                   rows=int(res.get("count", 0)), invalid=int(res.get("invalid", 0)))
        return res
    except Exception as e:
        day = now.date().isoformat()
        if PAST_EXPORT["err_day"] != day:          # 하루 한 번만 로그 (텔레그램 없음)
            PAST_EXPORT["err_day"] = day
            replay("past_export", "error", type(e).__name__, event_type="backfill")
        return None


# ---------------------------------------------------------- 1.14.3 🛠 도구 [📥 과거자료 다운] · /빠진날짜 (누를 때만)
PAST_SEND_KO = {"no_file": "숫자 파일이 아직 없어요 (12:00 KST 뒤 자동 갱신).", "just_sent": "방금 보냈어요. 30초 뒤에 다시 눌러 주세요.",
                "too_big": "파일이 너무 커서 보내지 않았어요.", "bad_content": "정해진 5칸 밖의 내용이 있어 보내지 않았어요.",
                "empty": "숫자 파일에 줄이 없어요.", "no_fanding_bot": "팬딩 전용 봇이 아니라 보내지 않았어요.",
                "send_failed": "텔레그램 전송에 실패했어요. 잠시 뒤 다시 눌러 주세요.", "error": "보내는 중 오류가 났어요."}
PAST_FILL_NOTE = "빠진 날짜 채우기: 서버만으로는 안 돼요 (하남 컴이 그 날짜 글을 다시 보내야 함) · 숫자는 추측으로 채우지 않아요"


def _past_refresh():
    """버튼을 눌렀을 때 숫자 파일을 먼저 갱신 (history.jsonl 이 바뀐 경우만 · 12:00 조건 없음). 실패해도 있는 파일로 진행"""
    try:
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "export_past_sheet.py")
        spec = importlib.util.spec_from_file_location("export_past_sheet", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        res = mod.auto_export(HOME)
        if res.get("status") != "skip":
            replay("past_export", res.get("status", ""), "button", event_type="backfill",
                   rows=int(res.get("count", 0)), invalid=int(res.get("invalid", 0)))
        return mod
    except Exception as e:
        replay("past_export", "error", type(e).__name__, event_type="backfill")
        return None


def past_download(tg_s):
    """누를 때만 숫자 파일 1개를 4번 팬딩 봇으로 보내고, 줄 수·날짜 범위·빠진 매매일을 답장"""
    _past_refresh()
    try:
        import past_sheet_telegram
        r = past_sheet_telegram.send_now(tg_s, HOME)
    except Exception as e:
        print("과거자료 다운 오류:", type(e).__name__, flush=True)
        r = {"status": "error"}
    if r.get("status") == "sent":
        tg_s.send(f"📜 [과거자료 보냄] · {r['rows']}줄 · {r['first']} ~ {r['last']}\n"
                  + html.escape(r.get("missing") or "") + "\n" + PAST_FILL_NOTE)
    else:
        print("과거자료 다운 안 보냄:", r.get("status"), flush=True)
        tg_s.send("" + PAST_SEND_KO.get(r.get("status"), "보내지 않았어요."))
    return True


def past_missing(tg_s):
    """전송 없이 빠진 매매일 목록만"""
    mod = _past_refresh()
    try:
        cov = mod.coverage_of_file(HOME / "past_sheet_numbers.jsonl")
        tg_s.send("📜 [과거자료 빠진 매매일]\n" + html.escape(mod.missing_text(cov)) + "\n" + PAST_FILL_NOTE)
    except Exception as e:
        print("빠진 날짜 확인 오류:", type(e).__name__, flush=True)
        tg_s.send("빠진 날짜를 확인하지 못했어요 (숫자 파일 없음 또는 읽기 오류).")
    return True


# ---------------------------------------------------------- 4번 봇 글자 명령·버튼 처리
def _pending_sheet(st):
    for d in sorted(st["sheets"], reverse=True):
        if st["sheets"][d]["status"] in ("pending",):
            return st["sheets"][d]
    return None


# ---------------------------------------------------------- 배수 맞추기 — 메뉴·명령·버튼 (v1.5.1)

def _catchup_latest_sheet(st):
    """가장 최근 시트(날짜 최대). 없으면 None."""
    sheets = (st or {}).get("sheets") or {}
    if not sheets:
        return None
    return sheets[max(sheets)]


def _catchup_current_gap(st):
    """지금 부족분. (gap, sheet, target_mult, table_holding, actual) 또는 (None, ...)"""
    sheet = _catchup_latest_sheet(st)
    if not sheet:
        return None, None, None, None, None
    mult = int(st.get("multiplier") or sheet.get("mult") or 0)
    gap = catchup_gap(sheet, mult, sheet.get("market"))
    table = _catchup_int((sheet.get("parsed") or {}).get("holding_qty"))
    actual = _catchup_int((sheet.get("market") or {}).get("holding"))
    return gap, sheet, mult, table, actual


def _catchup_plan_params(total, days):
    """(유효 일수, 하루 수량, 나머지). total이 days보다 작으면 1주씩 total일."""
    if total <= 0 or days <= 0:
        return 0, 0, 0
    eff = min(int(days), int(total))
    daily = int(total) // eff
    remainder = int(total) - daily * eff
    return eff, daily, remainder


def catchup_setup(tg_s, st):
    """배수 맞추기 설정 화면. 진행 중이면 상태 + 중단 버튼, 아니면 부족분 + 일수 버튼."""
    plan = catchup_plan(st)
    if plan:
        gap, sheet, mult, table, actual = _catchup_current_gap(st)
        eff_days = int(plan.get('days', 1)) + (1 if plan.get('remainder') else 0)
        L = ["📐 [배수 맞추기 진행 중]",
             f"· 목표 배수 ×{plan.get('target_mult')} · 총 {plan.get('total')}주 · {eff_days}거래일 중 {int(plan.get('applied', 0)) + 1}거래일째",
             f"· 하루 {plan.get('daily')}주씩" + (f" · 나머지 {int(plan.get('remainder', 0))}주는 마지막에 하루 더" if plan.get('remainder') else ""),
             f"· 시작 {plan.get('started')}"]
        if gap is not None:
            L.append(f"· 지금 부족분 {gap}주" + ("" if gap > 0 else " (다 채워졌어요)"))
        tg_s.send("\n".join(L), [[{"text": "중단하기", "callback_data": "cu:stop"}]])
        return True
    gap, sheet, mult, table, actual = _catchup_current_gap(st)
    if sheet is None or gap is None:
        tg_s.send("배수 맞추기를 시작하려면 가격표가 먼저 와야 해요. 오늘 가격표가 오면 다시 눌러 주세요.")
        return True
    if gap <= 0:
        tg_s.send(f"지금은 부족분이 없어요.\n표 {table}주 × {mult} = {table * mult}주 · 실제 {actual}주")
        return True
    price = catchup_lowest_buy_price(sheet)
    L = ["📐 [배수 맞추기] — 부족한 보유를 매일 조금씩 추가 매수해요",
         f"· 표 {table}주 × {mult} = {table * mult}주 · 실제 {actual}주 → 부족 {gap}주",
         f"· 매수 가격: 가장 낮은 표 매수가 {price:g}" if price is not None else "· 매수 가격: 표 매수가",
         "· 발주: 장마감 30분 전 (30분 VWAP) 그대로",
         "",
         ]
    tg_s.send("\n".join(L) + "\n\n" + explain_text("배수 맞추기 일수", "아직 없음", "1~60 사이 정수 (거래일)",
              f"부족한 {gap}주를 며칠(거래일)에 나눠 채울지 (하루 약 부족분 ÷ 거래일 수)",
              "하루에 사는 수량이 정해져요. 확인 화면에서 한 번 더 보고 시작해요", "12"))
    await_set("catchup")
    return True


def catchup_confirm(tg_s, st, days):
    """일수 선택 후 확인 화면. [시작하기] [취소]."""
    if not 1 <= int(days) <= 60:
        tg_s.send("거래일 수는 1~60 사이로 적어 주세요. (예: /맞추기 12)")
        return True
    gap, sheet, mult, table, actual = _catchup_current_gap(st)
    if sheet is None or gap is None:
        tg_s.send("가격표가 아직 없어서 부족분을 못 재요. 오늘 가격표가 오면 다시 눌러 주세요.")
        return True
    if gap <= 0:
        tg_s.send(f"지금은 부족분이 없어요.\n표 {table}주 × {mult} = {table * mult}주 · 실제 {actual}주")
        return True
    eff, daily, rem = _catchup_plan_params(gap, int(days))
    price = catchup_lowest_buy_price(sheet)
    L = ["📐 [배수 맞추기 확인]",
         f"· 목표 배수 ×{mult} · 부족분 {gap}주 (표 {table}주 × {mult} = {table * mult}주 · 실제 {actual}주)",
         f"· 기간 {eff}거래일 · 매일 {daily}주씩" + (f" · 나머지 {rem}주는 마지막에 하루 더" if rem else ""),
         f"· 매수 가격: 가장 낮은 표 매수가 {price:g}" if price is not None else "· 매수 가격: 표 매수가",
         "· 발주: 장마감 30분 전 (30분 VWAP) 그대로",
         "· 미체결이면 다음 날로 넘어가고, 부족분이 0이 되면 자동으로 끝나요"]
    rows = [[{"text": "시작하기", "callback_data": f"cu:go:{eff}"},
             {"text": "취소", "callback_data": "cu:cancel"}]]
    tg_s.send("\n".join(L), rows)
    return True


def catchup_start(tg_s, st, days):
    """계획 시작. st['catchup_plan'] 저장. 대기 중인 오늘 가격표가 있으면 바로 적용."""
    if not 1 <= int(days) <= 60:
        tg_s.send("거래일 수는 1~60 사이로 적어 주세요. (예: /맞추기 12)")
        return True
    if catchup_plan(st):
        tg_s.send("이미 진행 중인 배수 맞추기가 있어요. 먼저 중단한 뒤에 새로 시작해 주세요.")
        return True
    gap, sheet, mult, table, actual = _catchup_current_gap(st)
    if sheet is None or gap is None:
        tg_s.send("가격표가 아직 없어서 부족분을 못 재요. 오늘 가격표가 오면 다시 눌러 주세요.")
        return True
    if gap <= 0:
        tg_s.send(f"지금은 부족분이 없어요.\n표 {table}주 × {mult} = {table * mult}주 · 실제 {actual}주")
        return True
    eff, daily, rem = _catchup_plan_params(gap, int(days))
    st["catchup_plan"] = {"active": True, "target_mult": int(mult), "total": int(gap),
                          "days": int(eff), "daily": int(daily), "remainder": int(rem),
                          "started": (sheet or {}).get("date") or now_kst().strftime("%Y-%m-%d"),
                          "applied": 0}
    # 대기 중인 오늘 가격표가 있으면 바로 적용하고 검산을 다시 돌린다
    sh = _pending_sheet(st)
    note = ""
    if sh is not None:
        apply_catchup_to_sheet(st, sh, sh.get("market"))
        sh["checks"], sh["auto_ok"] = run_checks(sh, sh["mult"], sh.get("market"))
        send_sheet_alert(TG(), sh, "📋 [배수 맞추기 적용된 가격표]", st)
        note = "\n오늘 가격표에도 바로 적용했어요. 새 알림의 버튼으로 결정해 주세요."
    tg_s.send(f"📐 [배수 맞추기 시작]\n· 목표 배수 ×{mult} · 부족분 {gap}주\n"
              f"· {eff}거래일 · 매일 {daily}주씩" + (f" · 나머지 {rem}주는 마지막에 하루 더" if rem else "") + note)
    return True


def catchup_stop(tg_s, st):
    """진행 중인 계획 중단. 대기 중인 오늘 가격표에 저장된 따라잡기도 지우고 검산을 다시 돌린다."""
    plan = catchup_plan(st)
    if not plan:
        tg_s.send("진행 중인 배수 맞추기가 없어요.")
        return True
    st.pop("catchup_plan", None)
    sh = _pending_sheet(st)
    if sh is not None and sh.get("catchup_qty") is not None:
        clear_catchup_from_sheet(sh)
        sh["checks"], sh["auto_ok"] = run_checks(sh, sh["mult"], sh.get("market"))
    gap, sheet, mult, table, actual = _catchup_current_gap(st)
    msg = (f"⏸️ [배수 맞추기 중단]\n총 {plan.get('total')}주 계획 중 {int(plan.get('applied', 0))}거래일 적용했어요."
           + (f"\n지금 부족분 {gap}주" if gap is not None else ""))
    tg_s.send(msg)
    return True


def cu_handle_callback(tg_s, cb):
    """배수 맞추기 인라인 버튼 (cu:day:<일수> · cu:go:<일수> · cu:cancel · cu:stop)."""
    data = cb.get("data", "")
    parts = data.split(":")
    cb_id = cb.get("id")
    msg_id = (cb.get("message") or {}).get("message_id")
    kind = parts[1] if len(parts) > 1 else ""
    arg = parts[2] if len(parts) > 2 else ""
    tg_s.answer(cb_id)
    if msg_id:
        tg_s.buttons(msg_id, [])  # 예전 버튼 지우기 (두 번 누름 방지)
    with locked_state() as st:
        if kind == "day":
            try:
                days = int(arg)
            except ValueError:
                tg_s.send("일수를 못 읽었어요. 다시 눌러 주세요.")
                return True
            return catchup_confirm(tg_s, st, days)
        if kind == "go":
            try:
                days = int(arg)
            except ValueError:
                tg_s.send("일수를 못 읽었어요. 다시 눌러 주세요.")
                return True
            return catchup_start(tg_s, st, days)
        if kind == "cancel":
            tg_s.send("배수 맞추기를 취소했어요.")
            return True
        if kind == "stop":
            return catchup_stop(tg_s, st)
    return True


def bot_message(tg_s, text):
    """처리했으면 True. tg_s 는 4번 팬딩 봇의 TG 객체"""
    t = text.strip()
    low = t.lower()
    if t in ("/과거자료다운", "과거자료다운", "/과거다운"):       # 1.14.3 도구 [과거자료 다운]
        return past_download(tg_s)
    if t in ("/빠진날짜", "빠진날짜"):
        return past_missing(tg_s)
    if t in ("/재판독", "재판독", "/판독요청"):
        tg_s.send(request_scan()); return True
    if t in ("/진단", "진단"):
        tg_s.send(diagnosis()); return True
    m = re.fullmatch(r"(?:/배수|배수|/mult)\s*(\d+)?", t)
    if m:
        if not m.group(1):
            return mult_ask(tg_s)
        n = int(m.group(1))
        if not 1 <= n <= 50:
            tg_s.send("배수는 1~50 사이 정수로 보내 주세요. (예: 6)"); return True
        return mult_confirm(tg_s, n)
    m = re.fullmatch(r"(?:/맞추기|맞추기)\s*(\d+)?", t)
    if m:
        with locked_state() as st:
            if m.group(1):
                return catchup_confirm(tg_s, st, int(m.group(1)))
            return catchup_setup(tg_s, st)
    if low in ("/자동", "자동", "/자동켜기", "/자동끄기") or low.startswith("/자동 "):
        if low in ("/자동켜기", "/자동 켜기", "/자동 on"):
            return p_auto_picker(tg_s)                 # 1.14.0: 바로 켜지 않고 시간 선택
        elif low in ("/자동끄기", "/자동 끄기", "/자동 off"):
            return set_p_auto(tg_s, None)
        else:
            tg_s.send(f"자동주문은 지금 {'켜짐' if cfg()['auto_order'] else '꺼짐'}.\n"
                      "아래 버튼으로 바꾸세요. (글자로는 /자동켜기 · /자동끄기)",
                      auto_rows(cfg()['auto_order'])); return True
    if low in ("/재예약강제", "재예약강제"):
        with locked_state() as st:
            sh = st["sheets"].get(sorted(st["sheets"])[-1]) if st["sheets"] else None
            if not sh or sh["status"] not in ("submitted", "partial") or now_kst() >= deadlines(sh)[2]:
                tg_s.send("다시 넣을 수 있는 주문이 없거나 마감이 지났어요."); return True
            tg_s.send(f"🔄 [{price_label(sh)} 가격표를 취소 없이 새로 넣을까요?]\n메리츠 앱에서 기존 SOXL 예약을 모두 직접 취소한 경우에만 누르세요. "
                      "하나라도 남아 있으면 주문이 두 번 나가요.",
                      [[{"text": "모두 취소했어요 · 새로 넣기", "callback_data": f"fd:rf:{sh['date']}:{sh['ver']}"},
                        {"text": "그만", "callback_data": f"fd:rx:{sh['date']}:{sh['ver']}"}]])
        return True
    if low in ("/재예약", "재예약"):
        with locked_state() as st:
            sh = st["sheets"].get(sorted(st["sheets"])[-1]) if st["sheets"] else None
            if not sh or sh["status"] not in ("submitted", "partial"):
                tg_s.send("다시 예약할 접수 완료 주문이 없어요."); return True
            if now_kst() >= deadlines(sh)[2]:
                tg_s.send("예약 마감이 지나 다시 예약할 수 없어요. 메리츠 앱에서 확인해 주세요."); return True
            new = RESERVE_NAMES.get(str(cfg().get("reserve_time", "2")))
            olds = sorted({RESERVE_NAMES.get(o.get("hour", "0"), "장개시") for o in sh["orders"] if o.get("no")})
            tg_s.send(f"🔄 [{price_label(sh)} 가격표 예약을 다시 넣을까요?]\n지금 예약({', '.join(olds)} 발주)을 모두 취소하고 "
                      f"{new} 발주로 같은 주문을 다시 넣어요.",
                      [[{"text": "취소하고 다시 예약", "callback_data": f"fd:rr:{sh['date']}:{sh['ver']}"},
                        {"text": "그대로 두기", "callback_data": f"fd:rx:{sh['date']}:{sh['ver']}"}]])
        return True
    m2 = re.fullmatch(r"/발주시간\s*([0-3])?", t)
    if m2:
        c = load(CFG, {})
        if m2.group(1):
            c["reserve_time"] = m2.group(1); save(CFG, c)
        cur = str(cfg().get("reserve_time", "2"))
        tg_s.send(f"예약 발주 시간: {RESERVE_NAMES[cur]}\n바꾸기: /발주시간 2 장마감 30분 전 · "
                  "/발주시간 1 장마감 10분 전 · /발주시간 0 장개시 · /발주시간 3 장개시 30분 후\n"
                  "(이미 접수된 주문은 /재예약 으로 바꿔요)", rt_rows(cur))
        return True
    if low in ("/가격표", "가격표", "/팬딩", "팬딩"):
        current_account = account_snapshot()
        with locked_state() as st:
            if not st["sheets"]:
                tg_s.send("아직 받은 가격표가 없어요."); return True
            d = sorted(st["sheets"])[-1]
            sh = st["sheets"][d]
            if sh["status"] == "skipped" and now_kst() < deadlines(sh)[2]:
                sh["status"], sh["auto_skipped"] = "pending", True   # 1.14.4 이전에 버튼이 지워진 표 → 마감 전이면 버튼 되살림
            label = {"pending": "결정 대기 · 자동주문 안 함(버튼으로 결정)" if sh.get("auto_skipped") else "결정 대기", "approved": "승인됨·접수 대기", "submitting": "접수 중", "submitted": "접수 완료",
                     "partial": "일부 실패", "cancelled": "안 함", "skipped": "자동주문 안 함", "expired": "마감 지남"}
            view = dict(sh, market=current_account)
            res = tg_s.send(sheet_text(view, f"📋 [최근 가격표] · 상태: {label.get(sh['status'], sh['status'])}"),
                            sheet_rows(sh) if sh["status"] == "pending" else None)
            if sh["status"] == "pending":
                track_buttons(sh, res)
        return True
    if low in ("/자동환전전환", "자동환전전환"):           # 자동환전 버튼: 누르면 바로 켜짐↔꺼짐
        return set_auto_fx(tg_s)
    if low in ("/자동환전켜기", "/자동환전끄기", "자동환전켜기", "자동환전끄기"):
        return set_auto_fx(tg_s, "켜기" in low)
    if low in ("/역환전자동전환", "역환전자동전환"):         # 역자동환전 버튼: 누르면 바로 켜짐↔꺼짐
        return set_auto_rfx(tg_s)
    if low in ("/역환전자동켜기", "/역환전자동끄기", "역환전자동켜기", "역환전자동끄기"):
        return set_auto_rfx(tg_s, "켜기" in low)
    if low in ("/역환전자동", "역환전자동"):
        on, at = auto_rfx_state()
        tg_s.send(f"P 역자동환전은 지금 {'켜짐' if on else '꺼짐'}" + (f" ({html.escape(at[:16])} 부터)" if on and at else "")
                  + "\n바꾸기: /역환전자동켜기 · /역환전자동끄기 또는 P 메뉴의 역자동환전 켜기 · 역자동환전 끄기 버튼"); return True
    if low in ("/자동환전", "자동환전"):
        on, at = auto_fx_state()
        tg_s.send(f"P 자동환전은 지금 {'켜짐' if on else '꺼짐'}" + (f" ({html.escape(at[:16])} 부터)" if on and at else "")
                  + "\n바꾸기: /자동환전켜기 · /자동환전끄기 또는 P 메뉴의 자동환전 켜기 · 자동환전 끄기 버튼"); return True
    if low == "/환전" or low == "환전" or low.startswith("/환전 "):
        arg = t[len("/환전"):].strip() if t.startswith("/환전") else ""
        if not arg:
            return fx_show_calc(tg_s, amount=None, sheet=None)
        amt = fx_parse_amount(arg)
        if amt is None:
            tg_s.send("금액을 확인해 주세요. 예: /환전 1500 · /환전 1933.45")
            return True
        return fx_show_calc(tg_s, amount=amt, sheet=None)
    return False


def bot_callback(tg_s, cb):
    data = cb.get("data", "")
    if data.startswith("vm:"):   # VR6 메뉴 안의 선택 버튼(배수·일정)
        try:
            import fanding_vr6
            return fanding_vr6.callback(tg_s, cb)
        except Exception as e:
            print("VR6 버튼 오류:", type(e).__name__, e, flush=True)
            tg_s.answer(cb.get("id"), "VR6 처리 오류")
            return True
    if data.startswith("fm:"):   # 메뉴 버튼: 같은 이름의 명령 글자를 보낸 것과 똑같이 처리
        parts = data.split(":")
        key, arg = parts[1], (parts[2] if len(parts) > 2 else "")
        tg_s.answer(cb.get("id"))
        if key == "noop":
            return True
        if key in ("mc", "mx", "mt"):         # v1.6.0 배수: 확인 단계 (mt = 예전 숫자 버튼 → 확인으로)
            tg_s.buttons((cb.get("message") or {}).get("message_id"), [])
            if key == "mx":
                _CFM.pop("mult", None); tg_s.send("배수 바꾸기를 취소했어요. 그대로예요."); return True
            if not arg.isdigit() or not 1 <= int(arg) <= 50:
                tg_s.send("배수를 못 읽었어요. 다시 /배수 로 입력해 주세요."); return True
            if key == "mt":
                return mult_confirm(tg_s, int(arg))
            pend = _CFM.pop("mult", None)
            if not pend or pend[0] != int(arg) or time.time() - pend[1] > CONFIRM_SEC:
                tg_s.send("확인 시간이 지났어요. 다시 /배수 로 입력해 주세요."); return True
            return mult_apply(tg_s, int(arg))
        if key == "am":                       # 자동주문 시간 선택 화면
            tg_s.buttons((cb.get("message") or {}).get("message_id"), [])
            if arg in AUTO_MODES:
                return set_p_auto(tg_s, arg)
            tg_s.send("취소했어요. 자동주문은 그대로 " + ("켜짐" if cfg()["auto_order"] else "꺼짐") + "이에요.\n" + p_status_line(),
                      keyboard=menu_keyboard())
            return True
        cmd = {"mt": "/배수",
               "au": {"1": "/자동켜기", "0": "/자동끄기"}.get(arg, "/자동"),
               "rt": f"/발주시간 {arg}" if arg in ("0", "1", "2", "3") else "/발주시간"}.get(key, MENU_CMD.get(key))
        if cmd:
            menu_text(tg_s, cmd)
        return True
    if data.startswith("fx:"):
        return fx_handle_callback(tg_s, cb)
    if data.startswith("cu:"):
        return cu_handle_callback(tg_s, cb)
    if not data.startswith("fd:"):
        return False
    _, kind, rest = data.split(":", 2)
    date, _, ver = rest.rpartition(":")
    cb_id = cb.get("id")
    msg_id = (cb.get("message") or {}).get("message_id")
    with locked_state() as st:
        sh = st["sheets"].get(date)
        if not sh or str(sh["ver"]) != ver:
            tg_s.answer(cb_id, "예전 알림이에요. 최신 알림의 버튼을 눌러 주세요."); tg_s.buttons(msg_id, []); return True
        if kind == "ok":
            if sh["status"] != "pending":
                tg_s.answer(cb_id, "이미 처리됐어요"); tg_s.buttons(msg_id, []); return True
            _, _, cutoff = deadlines(sh)
            if now_kst() >= cutoff:
                tg_s.answer(cb_id, "마감이 지났어요"); return True
            sh["status"], sh["approved_by"] = "approved", "button"
            tg_s.answer(cb_id, "승인했어요")
            tg_s.buttons(msg_id, [])
            c = cfg()
            when = "곧" if (now_kst().hour, now_kst().minute) >= hm(c["submit_kst"]) else f"{c['submit_kst']}에"
            tg_s.send(f"✅ [주문 승인] · {price_label(sh)} 가격표 ×{sh['mult']}\n{when} 메리츠 예약주문을 넣고 결과를 알려 드릴게요.")
        elif kind == "no":
            if sh["status"] != "pending":
                tg_s.answer(cb_id, "이미 처리됐어요"); tg_s.buttons(msg_id, []); return True
            sh["status"] = "cancelled"
            tg_s.answer(cb_id, "이번엔 주문 안 해요"); tg_s.buttons(msg_id, [])
            tg_s.send(f"{price_label(sh)} 가격표: 이번엔 주문하지 않아요. (자동주문도 안 함)")
        elif kind == "rx":
            tg_s.answer(cb_id, "그대로 둘게요"); tg_s.buttons(msg_id, [])
        elif kind == "rr":
            tg_s.buttons(msg_id, [])
            if sh["status"] not in ("submitted", "partial") or now_kst() >= deadlines(sh)[2]:
                tg_s.answer(cb_id, "다시 예약할 수 없는 상태예요"); return True
            tg_s.answer(cb_id, "취소 중…")
            from meritz_client import Meritz
            m = Meritz()
            fails, skipped = [], 0
            dates = sorted({o.get("rsv_date") or datetime.fromisoformat(o["at"]).strftime("%Y%m%d") for o in sh["orders"] if o.get("no")})
            try:
                alive = m.reserved_active(dates[0], now_kst().strftime("%Y%m%d")) if dates else []
                alive_nos = {str(int(float(r.get("rsev_acpt_srno") or 0))) for r in alive}
            except Exception as e:
                alive_nos = None
                print("예약 목록 조회 실패 (전부 취소 시도):", e, flush=True)
            for o in sh["orders"]:
                if not o.get("no"):
                    continue
                if alive_nos is not None and str(int(float(o["no"]))) not in alive_nos:
                    skipped += 1; continue           # 이미 앱에서 취소된 예약
                try:
                    m.reserve_cancel(o.get("rsv_date") or datetime.fromisoformat(o["at"]).strftime("%Y%m%d"), o["no"])
                except Exception as e:
                    fails.append(f"{o['side']} {o['price']:g}×{o['qty']}: {str(e)[:80]}")
            if fails:
                tg_s.send("⚠️ [예약 취소 일부 실패] — 새로 넣지 않았어요 (중복 방지).\n" + html.escape("\n".join(fails))
                          + "\n메리츠 앱에서 예약 내역을 확인해 주세요.")
                return True
            sh["orders"], sh["status"] = [], "approved"
            tg_s.send(f"기존 예약 정리 완료" + (f" (이미 취소돼 있던 {skipped}건은 건너뜀)" if skipped else "")
                      + f" → {RESERVE_NAMES.get(str(cfg().get('reserve_time', '2')))} 발주로 1분 안에 다시 넣을게요.")
        elif kind == "rf":
            tg_s.buttons(msg_id, [])
            if sh["status"] not in ("submitted", "partial") or now_kst() >= deadlines(sh)[2]:
                tg_s.answer(cb_id, "다시 넣을 수 없는 상태예요"); return True
            sh["orders"], sh["status"] = [], "approved"
            tg_s.answer(cb_id, "새로 넣을게요")
            tg_s.send(f"{RESERVE_NAMES.get(str(cfg().get('reserve_time', '2')))} 발주로 1분 안에 새로 넣을게요.")
        elif kind in ("wy", "re"):
            if sh["status"] != "partial":
                tg_s.answer(cb_id, "다시 넣을 주문이 없어요"); tg_s.buttons(msg_id, []); return True
            sh["status"] = "retry_warn" if kind == "wy" else "retry"
            tg_s.answer(cb_id, "다시 넣을게요"); tg_s.buttons(msg_id, [])
            tg_s.send("남은 주문을 다시 넣을게요. (1분 안에 결과 알림)")
    return True


# ---------------------------------------------------------- 웹 업로드 (server.py 에서 호출)
def http_upload(h):
    c = cfg()
    token = c.get("upload_token") or ""
    given = h.headers.get("X-Fanding-Token", "")
    if len(token) < 20 or not hmac.compare_digest(given.encode(), token.encode()):
        return h.send(403, {"error": "bad_token"})
    if h.headers.get("X-Fanding-Kind", "").startswith("vr6"):   # VR6 는 따로 처리 (P 업로드와 섞지 않음)
        try:
            import fanding_vr6
        except Exception as e:
            return h.send(500, {"error": "vr6_module", "detail": f"{type(e).__name__}"[:80]})
        return fanding_vr6.http_upload(h)
    try:
        n = int(h.headers.get("Content-Length", "0"))
    except ValueError:
        n = 0
    note = h.headers.get("X-Fanding-Note", "")
    if note:  # 윈도우 PC 상태 알림 (로그인 풀림 등) → 비서 봇으로 전달
        if n:
            h.rfile.read(min(n, 4096))
        try:
            note = urllib.parse.unquote(note)[:300]
        except Exception:
            note = note[:300]
        try:   # 전송은 상시 프로그램(root)이 함
            INBOX.mkdir(parents=True, exist_ok=True)
            (INBOX / f"{int(time.time())}_{uuid.uuid4().hex[:6]}.note").write_text(note, encoding="utf-8")
        except OSError as e:
            return h.send(500, {"error": "save_failed", "detail": str(e)[:200]})
        return h.send(200, {"ok": True})
    if not 1000 < n <= 8_000_000:
        return h.send(400, {"error": "bad_size"})
    h.connection.settimeout(60)
    data = h.rfile.read(n)
    if not (data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG" or data[:4] == b"RIFF"):
        return h.send(400, {"error": "not_image"})
    name = f"{int(time.time())}_{hashlib.sha256(data).hexdigest()[:10]}"
    meta = {"post": h.headers.get("X-Fanding-Post", "")[:300], "at": now_kst().isoformat(),
            "batch": re.sub(r"[^0-9a-f]", "", h.headers.get("X-Fanding-Batch", ""))[:16],
            "idx": h.headers.get("X-Fanding-Index", ""), "count": h.headers.get("X-Fanding-Count", ""),
            "mode": "history" if h.headers.get("X-Fanding-Mode") == "history" else "live",
            "request_id": re.sub(r"[^0-9a-f]", "", h.headers.get("X-Fanding-Request", ""))[:32],
            "expected": h.headers.get("X-Fanding-Expected", "")[:10]}
    try:
        INBOX.mkdir(parents=True, exist_ok=True)
        (INBOX / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False))
        (INBOX / f"{name}.img").write_bytes(data)
        with bridge_state() as b:
            b["last_received"] = {"at": now_kst().isoformat(), "mode": meta["mode"]}
    except OSError as e:
        return h.send(500, {"error": "save_failed", "detail": str(e)[:200]})
    return h.send(200, {"ok": True})


# ---------------------------------------------------------- 명령줄
def cmd_check():
    from meritz_client import Meritz
    c = cfg()
    m = Meritz()
    print("1) 토큰:", m.token()[:10] + "…  OK")
    for mk in (c["price_market"], "AX", "NY", "OQ"):
        try:
            p = m.price(c["symbol"], mk)
            print(f"2) {c['symbol']} 시세 [{mk}] 현재가 {p['price']} / 전일종가 {p['prev_close']}  OK")
            break
        except Exception as e:
            print(f"   시세 [{mk}] 실패: {e}")
    hold, sellable, exch, avg = m.holding(c["symbol"])
    print(f"3) 잔고 {c['symbol']}: 보유 {hold}주 · 매도가능 {sellable}주 · 평단 {avg} · 거래소번호 {exch}")
    try:
        for e in m.exchanges():
            if any(x in json.dumps(e, ensure_ascii=False) for x in ("아멕스", "AMEX", "NYSE", "뉴욕", "ARCA", "아카")):
                print("   거래소:", {k: e[k] for k in list(e)[:6]})
    except Exception as e:
        print("   거래소 목록 실패:", e)
    try:
        print("4) 미국 장운영:", m.market_hours())
    except Exception as e:
        print("4) 장운영 조회 실패:", e)
    print(f"5) 다음 주문일(미국): {next_session_date(last_session_date()).strftime('%Y%m%d')}, "
          f"예약 마감(한국): {deadlines({'us_date': next_session_date(last_session_date()).strftime('%Y%m%d')})[2]:%m/%d %H:%M}")
    print("조회만 했어요. 주문은 넣지 않았습니다.")


def cmd_parse(path):
    data = Path(path).read_bytes()
    reads = [gemini_read(data, PROMPTS[0]), gemini_read(data, PROMPTS[1])]
    print("판독1:", json.dumps(reads[0], ensure_ascii=False))
    print("판독2:", json.dumps(reads[1], ensure_ascii=False))
    st = load(STATE, {})
    mult = int(st.get("multiplier", cfg()["multiplier"]))
    sheet = {"parsed": reads[0], "reads_agree": core(reads[0]) == core(reads[1]), "mult": mult,
             "date": reads[0]["close_date"], "ver": 1, "us_date": next_session_date(last_session_date()).strftime("%Y%m%d")}
    market = market_snapshot()
    sheet["checks"], sheet["auto_ok"] = run_checks(sheet, mult, market)
    print("\n" + re.sub(r"<[^>]+>", "", sheet_text(sheet)))


def cmd_inject(path):
    INBOX.mkdir(parents=True, exist_ok=True)
    data = Path(path).read_bytes()
    name = f"{int(time.time())}_{hashlib.sha256(data).hexdigest()[:10]}"
    (INBOX / f"{name}.json").write_text(json.dumps({"post": "manual", "at": now_kst().isoformat()}))
    (INBOX / f"{name}.img").write_bytes(data)
    print("넣었어요. 20초 안에 비서 봇 알림이 와요.")


if __name__ == "__main__":
    a = sys.argv[1:] or ["status"]
    if a[0] == "loop":
        loop()
    elif a[0] == "check":
        cmd_check()
    elif a[0] == "parse" and len(a) > 1:
        cmd_parse(a[1])
    elif a[0] == "inject" and len(a) > 1:
        cmd_inject(a[1])
    else:
        st = load(STATE, {})
        print(f"v{VERSION} 배수 ×{st.get('multiplier', cfg()['multiplier'])} 자동주문 {cfg()['auto_order']}")
        for d, sh in sorted(st.get("sheets", {}).items())[-5:]:
            print(d, sh["status"], [(o["side"], o["price"], o["qty"], o.get("no") or o.get("err") or o.get("warn")) for o in sh["orders"]])
