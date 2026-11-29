# VERIFY — 판 12 (k 규칙 재검토), 파일명 k_recheck_v010_0_p-verify.zip

방: P 매매 검증 / 상태: 검토 대기 (최종본 아님)

## 재생성 (표준 라이브러리만, 난수 없음)
```
cd p-verify
python3 -I 18_verify_k_recheck.py p_data_v18.json > /tmp/out.txt && cmp /tmp/out.txt 18_output.txt
```
무출력이면 통과. 마지막 줄은 `내부 점검 10/10`이어야 한다. 첫 줄은 입력 해시 일치를 출력한다.

## 이 세션에서 실행한 것
- 업로드 ZIP(p12_basis_p-verify.zip)을 풀어 `p_data_v18.json` sha256이 노션 기준 파일 목록 값(b6fe9098…)과 같음을 확인.
- `18_verify_k_recheck.py` 재실행 → `18_output.txt`와 cmp 일치, 내부 점검 10/10.
- 판 10 `15_verify_k_pattern.py`를 v18에 돌려 11-16·11-23·11-24·11-27의 P·T·기본가·k가 Muse 답(노션 [사람] 구역 P12-Q3·Q5)
- 판 12 Q2~Q7 Muse 답을 보고서에 반영 (P12-Q6 정정, Q7 판정 포인트 = 종가일 11-30 행). 스크립트·출력·데이터는 그대로.과 일치함을 확인. (이 스크립트의 입력 해시 줄은 기대값이 v16이라 "불일치"로 나오는 게 정상.)
- 새 ZIP을 빈 폴더에 풀어 위 재생성 명령 실행, 출력 일치.

## 실행 안 한 것
- GitHub 커밋 6d9db6b9 대조 (이 세션 네트워크 꺼짐; 판 10 파일은 업로드 ZIP 사본 사용).
- 제3자 검증, 백테스트, 실매매·서버 시험.

## 파일 해시 (sha256)
| 파일 | sha256 |
|---|---|
| p-verify/18_verify_k_recheck.py | 96895e6b7a500f411b5d070553d257f3347caa0453ac0fbb72fb8e47e21f7abf |
| p-verify/18_output.txt | b84f920cfe6ab342481bfb80a8c28728cd50f3366bfd2037eb97821517e2cd5f |
| p-verify/18_report_k_recheck_20261129.md | 151b7d61e292bd0d02c31596e7eed82f087d2b5af94ce780d8fb32c870b05734 |
| p-verify/15_verify_k_pattern.py (판 10, 변경 없음) | c704fa790471385cc9d619796e3a7d94eb9cb22482170b07ce28396b25295234 |
| p-verify/p_data_v18.json (391행, 변경 없음) | b6fe90984c1ddef70ad531ed3a48e1ce476e0a7ff635789df6bf21db400012c9 |

ZIP 자체의 sha256은 제출 글에 적는다 (ZIP 안에 넣을 수 없음).
