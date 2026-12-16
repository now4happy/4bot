# 2026-12-16 claude — 한투 부족액 차이 추적 (vNEXT)

방: 한투 환전 오류 해결

## 왜

- 2026-12-16 아침 09:10과 10:10 부족 메시지의 차이가 그 사이 환전액과 몇 달러 맞지 않았다.
- 차이를 확정할 기록이 없었다.
  - need.json은 매시간 덮어쓴다.
  - briefing_state/history는 날짜 파일 1개를 덮어쓴다.
  - 보유 구성 항목과 필요 구성은 어디에도 저장되지 않는다.

## 바꾼 것 (기록·표시만, 보유·필요·부족 계산과 판정·소비자 동작은 그대로)

1. `bot_office/office_briefing.py`: 한투 USD 줄의 구성을 계산한다. **공개 need.json에는 넣지 않는다** (Muse 결정, 2026-12-16).
   - `holding_parts`: 예수금, 미결제 매도, 미결제 매수. 예수금 + 매도 − 매수를 센트 반올림하고 음수를 0으로 자르면 holding이다.
   - `need_parts`: 종목별 1회분과 reverse 여부, 1회분 합계, 수수료 버퍼, 여유 센트. 합계에 여유와 버퍼를 붙이면 need다.
   - 이 구성은 브리핑 재발행(`--print`, 환경변수 `BRIEFING_TRACE=1`)의 stdout `_trace` 키로만 나간다.
   - `briefing/run.py`는 need.json을 쓰기 전에 `_trace`를 떼어 스냅샷에만 넣는다.
   - need.json, history, latest, 메시지, 로그에는 들어가지 않는다 (회귀시험으로 확인).
   - 추적 필드를 만들다 실패해도 need.json과 발송은 그대로다. nan·inf가 있으면 `_trace`를 빼고 낸다.
2. `bot_office/briefing/run.py`, `state.py`, `need_table.py`: 계산한 실행마다 `~/briefing_state/need_runs/<UTC시각>_<run_id>.json`을 1개 남긴다.
   - 내용: need.json 원본, 한투 구성(`trace`, 이 실행의 재발행이 성공했을 때만), 계산 결과, 보낸 글자, 전송 상태.
   - 저장과 정리는 `O_NOFOLLOW`로 연 디렉터리 FD 기준으로 한다. need_runs가 링크면 아무것도 하지 않는다.
   - 비공개: need_runs 폴더는 0700(이미 있어도 저장 때 FD 기준으로 맞춤), 스냅샷 파일은 0600이다. umask와 무관하다. 권한을 못 맞추면 내용을 쓰지 않는다 (발송은 그대로).
   - 저장은 메시지를 보낸 뒤에 한다. 저장·정리가 실패해도 발송과 종료코드는 그대로다.
   - 정리는 need_runs/ 안의 이 이름 형식 파일만 지운다. 보관 기간은 30일, 최대 500개다.
3. `bot_office/briefing/render.py`: 레이더 메시지의 모든 USD 줄(한투·토스·메리츠 등) 부족액을 정수 올림 대신 센트까지 보여 준다. 센트 아래는 올린다. 표시만 바뀌고 계산·판정은 그대로다.
   - 합계는 각 줄에 표시한 금액의 합이다.
   - 줄 모양은 그대로다.

시험은 `bot_office/test_hantu_shortage_trace.py`에 있다. 자세한 조사·시험 결과는 서버 인수인계 문서에 있다.
