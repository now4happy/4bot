"""판 12 (k 규칙 재검토) 검증 스크립트.

사용 (저장소의 p-verify/ 폴더에서):
    python3 -I 18_verify_k_recheck.py p_data_v18.json
- 같은 폴더의 15_verify_k_pattern.py (판 10)의 가격식·플래그 계산을 그대로 불러 쓴다 (변경 없음).
- 첫 줄: 입력·판 10 스크립트 sha256 대조. 표준 라이브러리만 사용. 난수 없음 (출력은 항상 같다).
- 사후 탐색(섹션 4)은 규칙이 아니라 관찰이다. 근거 없는 규칙은 만들지 않는다.
"""
import hashlib, importlib.util, math, os, sys

EXPECT_SHA_DATA = 'b6fe90984c1ddef70ad531ed3a48e1ce476e0a7ff635789df6bf21db400012c9'   # p_data_v18.json (노션 기준 파일 목록의 값)
EXPECT_SHA_V10 = None   # 판 10 스크립트 해시는 아래에서 출력만 한다 (커밋 6d9db6b9 값과 대조는 이 세션에서 못 함 — 미확인)
FOUR = ['2026-11-16', '2026-11-23', '2026-11-24', '2026-11-27']


def load_v10():
    here = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(here, '15_verify_k_pattern.py')
    sha = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    spec = importlib.util.spec_from_file_location('v10', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return sha, m


def hyper_tail(N, K, n, x):
    """초기하분포 P(X >= x): 전체 N, 표시 K, 뽑은 n."""
    tot = math.comb(N, n)
    return sum(math.comb(K, i) * math.comb(N - K, n - i) for i in range(x, min(K, n) + 1)) / tot


def main(path):
    sha10, v = load_v10()
    sha, data = v.load(path)
    ok_sha = (sha == EXPECT_SHA_DATA)
    print(f"입력 해시 {sha[:8]} {'일치' if ok_sha else '불일치(!!)'} — 기대 {EXPECT_SHA_DATA[:8]}")
    print(f"판 10 스크립트 해시 {sha10[:8]} (커밋 6d9db6b9 값과 대조는 미확인)")
    rows = v.prepare_rows(data)
    out = v.build(rows)
    M = v.meas(out)
    new = [r for r in M if r['date'] >= v.NEW_REGIME]
    old = [r for r in M if r['date'] < v.NEW_REGIME]
    byd = {r['date']: r for r in M}
    notA_new = [r for r in new if not r['A']]
    notA_all = [r for r in M if not r['A']]
    checks = []
    def chk(name, cond): checks.append((name, bool(cond)))
    chk('데이터 해시 일치', ok_sha)
    chk('입력 391행, 분석 390행', len(data) == 391 and len(rows) == 390)
    chk('신 체제 잴 수 있는 행 19 (판 10의 18 + 11-27)', len(new) == 19 and '2026-11-27' in byd)

    # [1] A/B/C 적중 (v18)
    def hits(rs, f): return sum(1 for r in rs if abs(r['k'] - f(r)) <= v.TOL_K), len(rs)
    print("\n[1] v18 기준 A/B/C 적중 (|Δk| ≤ 0.10; A 행 2개는 분모에서 뺌)")
    for nm, f in (('k=0만', lambda r: 0), ('B만', lambda r: 1 if r['B'] else 0), ('C만', lambda r: -1 if r['C'] else 0), ('A/B/C (B+C)', lambda r: r['k_abc'])):
        a = hits(notA_all, f); o = hits([r for r in old if not r['A']], f); n_ = hits(notA_new, f)
        print(f"  {nm:12s} 전체 {a[0]}/{a[1]} | 구 {o[0]}/{o[1]} | 신 {n_[0]}/{n_[1]}")
    abc_new = hits(notA_new, lambda r: r['k_abc'])
    chk('신 체제 A/B/C 11/17', abc_new == (11, 17))

    # [2] 네 번 실패
    print("\n[2] 실패 4건: A/B/C 예측과 실제 (k 단위 0.50달러)")
    print("날짜        요일(종가일) 기본가  실제   k      A B C  A/B/C예측  잔차k   dq  qty1 잔금")
    wdn = '월화수목금토일'
    for d in FOUR:
        r = byd[d]
        print(f"{d}  {wdn[r['wd']]}          {r['base']:6.2f} {r['act']:6.2f} {r['k']:+6.2f}  {'Y' if r['A'] else '-'} {'Y' if r['B'] else '-'} {'Y' if r['C'] else '-'}  {r['k_abc']:+d}        {r['resid']:+6.2f} {r['dq']:+4d} {r['qty1']:4d} {r['cash']:8.2f}")
    fails = [d for d in FOUR if abs(byd[d]['resid']) > v.TOL_K]
    print(f"  → A/B/C가 설명한 실패: {4 - len(fails)}건, 못 설명한 실패: {len(fails)}건 ({', '.join(fails)})")
    chk('실패 4건 모두 A/B/C 예측 불일치', len(fails) == 4)

    # [3] C 방향 점검
    print("\n[3] C 정의 방향 점검 (신 체제 매도 체결 날, dq<0)")
    print("  판 10 스크립트의 C = 종가 ≤ 체결가×(1−0.4%) (종가가 체결가보다 0.4% 이상 낮음). 일일 기록 11-27 행의 'C 성립'은 체결가가 종가보다 낮다는 (체결가/종가−1 = −4.16%) 반대 방향으로 적혀 있다.")
    print("날짜        종가/체결가−1  체결가/종가−1  k      C(스크립트)  C(반대방향)")
    sell = [r for r in new if r['dq'] < 0]
    fire_s = 0; fire_f = 0; hit_s = 0; hit_f = 0
    for r in sell:
        a = (r['close'] / r['P'] - 1) * 100; b = (r['P'] / r['close'] - 1) * 100
        cs = r['close'] <= r['P'] * (1 - 0.004); cf = r['P'] <= r['close'] * (1 - 0.004)
        pred_s = -1 if cs else 0; pred_f = -1 if cf else 0
        hit_s += abs(r['k'] - pred_s) <= v.TOL_K; hit_f += abs(r['k'] - pred_f) <= v.TOL_K
        print(f"{r['date']}  {a:+8.2f}%     {b:+8.2f}%    {r['k']:+6.2f}  {'발동' if cs else '-':8s}   {'발동' if cf else '-'}")
    print(f"  매도 체결 {len(sell)}일 중 예측 적중(k = −1 또는 0): 스크립트 방향 {hit_s}/{len(sell)}, 반대 방향 {hit_f}/{len(sell)}")
    r27 = byd['2026-11-27']
    print(f"  11-27: 스크립트 방향 C는 발동하지 않음 → A/B/C 예측 0, 실제 k {r27['k']:+.2f} (일일 기록의 예측 −0.50과도, 0과도 불일치)")
    chk('반대 방향 C는 스크립트 방향보다 적중이 적다', hit_f < hit_s)
    chk('11-27 스크립트 C 미발동', not r27['C'])

    # [4] 월요일 (종가일 기준)
    print("\n[4] 월요일 (종가일 기준 요일) — 신 체제")
    mon = [r for r in new if r['wd'] == 0]
    print("  월요일 " + str(len(mon)) + "개: " + ', '.join(f"{r['date'][5:]}:{r['k']:+.2f}" for r in mon) + f" → k<−0.25 {sum(r['k'] < -v.BIG_K for r in mon)}개")
    nonmon = [r for r in new if r['wd'] != 0]
    print(f"  월요일 아닌 {len(nonmon)}개: k<−0.25 {sum(r['k'] < -v.BIG_K for r in nonmon)}개, k>+0.25 {sum(r['k'] > v.BIG_K for r in nonmon)}개, k=0 {sum(abs(r['k']) <= v.TOL_K for r in nonmon)}개")
    mon_old = [r for r in old if r['wd'] == 0]
    print(f"  구 체제 월요일 {len(mon_old)}개: k=0 {sum(abs(r['k']) <= v.TOL_K for r in mon_old)}개")
    print("  월요일 잔차 (k − A/B/C): " + ', '.join(f"{r['date'][5:]}:{r['resid']:+.2f}" for r in mon))
    print("  주의: 월요일 5개 중 11-09는 C(−1)만으로 설명돼 −2 가 없다. 신 체제 시작일 10-26이 월요일이라 월요일과 체제 전환이 분리되지 않는다.")
    last = max(r['date'] for r in out)
    print(f"  v18 마지막 종가일 {last} (금). 종가일 11-30(월) 행은 v18에 없음 → 판정 대기.")
    chk('신 체제 월요일 5개 전부 k<0', len(mon) == 5 and all(r['k'] < 0 for r in mon))
    chk('v18 마지막 종가일 2026-11-27', last == '2026-11-27')

    # [5] 사후 관찰: 현금이 1번 줄 수량을 제한하는 날
    print("\n[5] 사후 관찰 (규칙 아님): 1번 줄 수량 = floor(잔금 ÷ 실제 1번 줄 가격) 인 날")
    def cl(r): return r['qty1'] == math.floor(r['cash'] / r['act'])
    C_all = [r for r in M if cl(r)]
    C_new = [r for r in new if cl(r)]
    big = lambda r: abs(r['k']) > v.BIG_K
    print(f"  전체 {len(M)}행 중 해당 {len(C_all)}행 (구 {len(C_all) - len(C_new)}, 신 {len(C_new)}). 큰 k(|k|>0.25): 해당 {sum(big(r) for r in C_all)}/{len(C_all)}, 비해당 {sum(big(r) for r in M if not cl(r))}/{len(M) - len(C_all)}")
    Kbig = sum(big(r) for r in M)
    p_all = hyper_tail(len(M), Kbig, len(C_all), sum(big(r) for r in C_all))
    print(f"  초기하 꼬리확률 P(해당 {len(C_all)}행 중 큰 k ≥ {sum(big(r) for r in C_all)}) = {p_all:.2e} (전체 큰 k {Kbig}개 기준; 항목 선택이 사후이고 신 체제와 겹침)")
    print("  신 체제 해당 행 (A/B/C 잔차 포함):")
    for r in C_new:
        print(f"    {r['date']} 요일 {wdn[r['wd']]} qty1 {r['qty1']:2d} k {r['k']:+6.2f} A/B/C {r['k_abc']:+d} 잔차 {r['resid']:+6.2f}{'  (A 행)' if r['A'] else ''}")
    Cn = [r for r in C_new if not r['A']]
    Nn = [r for r in notA_new if not cl(r)]
    print(f"  신 체제 A 제외: 해당 {len(Cn)}행 중 큰 잔차(|잔차|>0.25) {sum(abs(r['resid']) > v.BIG_K for r in Cn)}개, 비해당 {len(Nn)}행 중 {sum(abs(r['resid']) > v.BIG_K for r in Nn)}개 ({', '.join(r['date'][5:] for r in Nn if abs(r['resid']) > v.BIG_K)})")
    print("  해당인데 k=0인 행: " + ', '.join(f"{r['date']}(qty1 {r['qty1']}, 잔금/기본가 {r['cash_vs_base']:.2f})" for r in C_all if abs(r['k']) <= v.TOL_K))
    print("  → 해당 행의 k가 0인 날과 아닌 날을 가르는 변수는 못 찾았다. 규칙 아님. 해당 여부는 신 체제에서 잔금이 바닥난 상태와 겹친다 (구 체제 해당 행은 모두 k=0).")
    chk('관찰: 해당 행 19', len(C_all) == 19)

    # [6] 정리
    print("\n[6] 정리")
    print("  A/B/C는 네 번 실패(11-16, 11-23, 11-24, 11-27)를 하나도 설명하지 못한다.")
    print("  새 규칙·수정안: 채택할 것 없음. 월요일 −2 는 관찰(표본 5, 체제와 겹침), 현금 제한은 사후 관찰이다.")
    print("  비정수 잔차(−2.49 −2.14 −3.46 +3.81 +0.79)는 정수 k 틀 밖이다.")

    print("\n[내부 점검]")
    for n_, c in checks: print(f"  {'통과' if c else '실패'}: {n_}")
    ok = sum(c for _, c in checks)
    print(f"내부 점검 {ok}/{len(checks)}")
    return 0 if ok == len(checks) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'p_data_v18.json'))
