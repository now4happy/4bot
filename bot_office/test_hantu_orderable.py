# 한투 보유 = 주문가능 원금 시험 (v2.3.3 2026-12-15, 검증 반영: 봇 순차 배정 센트 경계 · inf · USD 행 없음 · 지피티 반례 환전 왕복)
# 방: 한투 환전 오류 해결
# kis_balances()를 통째로 바꾸지 않고, 한투 HTTP 응답(CTRP6504R·TTTC8434R)만 가짜로 넣어 항목 선택과 계산을 시험한다.
# 실계좌·실API·네트워크·텔레그램 없이 돈다. 숫자는 전부 자리표시자.
# 실행: cd bot_office && python3 -m unittest test_hantu_orderable -v
import ast
import itertools
import json
import logging
import math
import random
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import office_briefing as ob                                  # noqa: E402
from briefing import need_table, run                          # noqa: E402
from test_need_krw import _Root, _need_doc, _lines            # noqa: E402

ONE_PORTION = 672.0          # 한투 1회분 합계 자리표시자


def _usd_row(deposit="1000", buy="0", sell="0", **extra):
    row = {"crcy_cd": "USD"}
    for key, value in (("frcr_dncl_amt_2", deposit), ("frcr_buy_amt_smtl", buy), ("frcr_sll_amt_smtl", sell)):
        if value is not None:
            row[key] = value
    row.update(extra)
    return row


def _kis(usd_rows, krw="50000", rt_cd="0"):
    """가짜 HTTP 응답으로 실제 kis_balances() 를 돌린다."""
    responses = {
        "CTRP6504R": {"rt_cd": rt_cd, "output2": usd_rows},
        "TTTC8434R": {"rt_cd": rt_cd, "output2": [{"dnca_tot_amt": krw}]},
    }
    seen = []

    def fake_http(method, url, headers=None, data=None, timeout=12):
        assert method == "GET"
        seen.append(headers["tr_id"])
        return json.loads(json.dumps(responses[headers["tr_id"]]))

    with tempfile.TemporaryDirectory() as tmp:
        token = Path(tmp) / "token.dat"
        token.write_text(json.dumps({"token": "fake-token"}), encoding="utf-8")
        env = {"APP_KEY": "fake-key", "APP_SECRET": "fake-secret", "CANO": "00000000",
               "ACNT_PRDT_CD": "01", "BRIEF_KIS_TOKEN": str(token),
               "BRIEF_KIS_ENV": str(Path(tmp) / "none.env")}
        with mock.patch.dict(os.environ, env), mock.patch.object(ob, "http", fake_http):
            result = ob.kis_balances()
    assert sorted(seen) == ["CTRP6504R", "TTTC8434R"], seen
    return result


def _load_bot_allocation():
    """한투 봇 hantu_laoer/scheduler_core.py 의 get_budget_allocation·_safe_float 원문을 그대로 가져온다.
    (모듈 import 는 pandas_market_calendars 등 서버 의존성이 필요해 함수 두 개만 ast 로 떼어 실행한다.)"""
    src_path = Path(HERE).parent / "hantu_laoer" / "scheduler_core.py"
    tree = ast.parse(src_path.read_text(encoding="utf-8"))
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)
             and n.name in ("get_budget_allocation", "_safe_float")]
    assert sorted(f.name for f in funcs) == ["_safe_float", "get_budget_allocation"]
    ns = {"math": math}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(src_path), "exec"), ns)
    return ns["get_budget_allocation"]


BOT_ALLOCATION = _load_bot_allocation()


class _BotCfg:
    """get_budget_allocation 이 읽는 cfg 자리표시자 (V14, seed/split)."""

    def __init__(self, seeds, splits):
        self.seeds, self.splits = seeds, splits

    def get_version(self, ticker):
        return "V14"

    def get_seed(self, ticker):
        return self.seeds[ticker]

    def get_split_count(self, ticker):
        return self.splits[ticker]


def _load_bot_balance_class():
    """한투 봇 kis_order_engine.KisOrderEngine.get_account_balance 와 kis_api_client.KisApiClient._safe_float 원문을
    ast 로 떼어 가짜 엔진 클래스에 붙인다 (봇 모듈 import 는 서버 의존성이 필요해서). 네트워크는 가짜 _call_api 로만."""
    base = Path(HERE).parent / "hantu_laoer"

    def method(path, cls, name):
        tree = ast.parse((base / path).read_text(encoding="utf-8"))
        klass = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
        fn = next(n for n in klass.body if isinstance(n, ast.FunctionDef) and n.name == name)
        ns = {"math": math, "logging": logging}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(base / path), "exec"), ns)
        return ns[name]

    class FakeEngine:
        cano, acnt_prdt_cd, base_url = "00000000", "01", "https://fake.invalid"

        def __init__(self, ctrp_response):
            self.ctrp_response = ctrp_response

        def _call_api(self, tr_id, path, method_, params=None):
            assert tr_id == "CTRP6504R"
            return json.loads(json.dumps(self.ctrp_response))

        def _get_header(self, tr_id):
            return {}

        def _api_request(self, method_, url, headers, params=None):
            return types.SimpleNamespace(headers={}), {"rt_cd": "0", "output1": [], "output2": {}}

    FakeEngine.get_account_balance = method("kis_order_engine.py", "KisOrderEngine", "get_account_balance")
    FakeEngine._safe_float = method("kis_api_client.py", "KisApiClient", "_safe_float")
    return FakeEngine


BOT_ENGINE = _load_bot_balance_class()


def _bot_buys_both_from_response(usd_rows, seeds, splits):
    """같은 가짜 CTRP6504R 응답을 봇의 실제 get_account_balance → 실제 get_budget_allocation 에 넣는다."""
    cash, _holdings = BOT_ENGINE({"rt_cd": "0", "output2": usd_rows}).get_account_balance()
    _tickers, alloc = BOT_ALLOCATION(cash, ["SOXL", "TQQQ"], _BotCfg(seeds, splits))
    return all(alloc[t] >= seeds[t] / splits[t] for t in ("SOXL", "TQQQ")), cash


def _c2s(cents):
    return "%d.%02d" % divmod(int(cents), 100)


def _bot_buys_both(orderable, seeds, splits):
    """원금 orderable 일 때 봇이 SOXL·TQQQ 둘 다 1회분 이상 배정하는가 (봇 현금식 + 실제 배정 함수)."""
    cfg = _BotCfg(seeds, splits)
    _tickers, alloc = BOT_ALLOCATION(_bot_cash(orderable), ["SOXL", "TQQQ"], cfg)
    return all(alloc[t] >= seeds[t] / splits[t] for t in ("SOXL", "TQQQ"))


def _old_shortage(kis, need=ONE_PORTION):
    """수정 전 코드(v2.3.2)의 한투 줄: 보유 = 외화예수금(frcr_dncl_amt_2), 필요 = 1회분."""
    return max(need - kis["USD"], 0.0)


def _bot_cash(orderable):
    """한투 봇 get_account_balance() 의 현금 = floor(원금 × 0.9945, 센트)."""
    return max(0.0, math.floor((orderable * 0.9945) * 100) / 100.0)


class HantuLine:
    """need_data() 한투 줄 — kis 는 위 _kis() 결과(가짜 HTTP 를 거친 실제 kis_balances 값)."""

    def setUp(self):
        self.r = _Root()

    def tearDown(self):
        self.r.close()

    def line(self, kis, hantu=ONE_PORTION):
        return _lines(_need_doc(self.r, {}, kis=kis, hantu=hantu), "한투")[0]

    def shortage(self, kis):
        ln = self.line(kis)
        return round(max(ln["need"] - ln["holding"], 0.0), 2)


# ---------------------------------------------------------------- 1. 응답 항목 선택·계산
class OrderableFields(unittest.TestCase):
    def test_buy_250(self):
        kis = _kis([_usd_row("1000", buy="250", sell="0")])
        self.assertEqual(kis["USD_ORDERABLE"], 750.0)
        self.assertEqual(kis["USD"], 1000.0)          # 표시용 예수금은 그대로
        self.assertEqual(kis["KRW"], 50000.0)

    def test_buy_300_sell_200(self):
        self.assertEqual(_kis([_usd_row("1000", buy="300", sell="200")])["USD_ORDERABLE"], 900.0)

    def test_comma_numbers(self):
        self.assertEqual(_kis([_usd_row("1,000.50", buy="0.50", sell="0")])["USD_ORDERABLE"], 1000.0)

    def test_negative_clamped_to_zero(self):
        self.assertEqual(_kis([_usd_row("100", buy="300", sell="0")])["USD_ORDERABLE"], 0.0)

    def test_settlement_invariant(self):
        # 결제 처리: 예수금과 미결제 매수가 같은 금액만큼 같이 준다 → 주문가능 그대로 (오늘 사고의 핵심 불변식)
        before = _kis([_usd_row("1000", buy="300", sell="0")])
        after = _kis([_usd_row("700", buy="0", sell="0")])
        partial = _kis([_usd_row("850", buy="150", sell="0")])
        self.assertEqual(before["USD_ORDERABLE"], 700.0)
        self.assertEqual(after["USD_ORDERABLE"], 700.0)
        self.assertEqual(partial["USD_ORDERABLE"], 700.0)

    def test_sell_settlement_invariant(self):
        # 매도대금 결제도 같다: 예수금 +, 미결제 매도 − 같은 금액
        self.assertEqual(_kis([_usd_row("500", sell="200")])["USD_ORDERABLE"],
                         _kis([_usd_row("700", sell="0")])["USD_ORDERABLE"])

    def test_exchange_adds_exactly(self):
        before = _kis([_usd_row("1000", buy="300")])
        after = _kis([_usd_row("1234.56", buy="300")])
        self.assertAlmostEqual(after["USD_ORDERABLE"] - before["USD_ORDERABLE"], 234.56, places=9)

    def test_missing_or_bad_fields_unknown(self):
        cases = [
            _usd_row("1000", buy=None, sell="0"),       # 미결제 매수 없음
            _usd_row("1000", buy="0", sell=None),       # 미결제 매도 없음
            _usd_row("1000", buy="abc", sell="0"),      # 숫자 아님
            _usd_row("1000", buy="", sell="0"),         # 빈 값
            _usd_row("1000", buy="0", sell="nan"),      # 유한수 아님
            _usd_row("1000", buy="inf", sell="0"),      # 무한대
            _usd_row("1000", buy="0", sell="-inf"),
            _usd_row("1e400", buy="0", sell="0"),       # 넘침 → inf
            _usd_row(None, buy="0", sell="0"),          # 예수금 없음
        ]
        for row in cases:
            with self.subTest(row=row):
                self.assertIsNone(_kis([row])["USD_ORDERABLE"])

    def test_usd_row_missing(self):
        # USD 행이 없으면 (HKD 만 · 빈 목록 · null) USD·USD_ORDERABLE 모두 확인 불가, KRW 는 그대로
        for rows in ([dict(_usd_row("1000"), crcy_cd="HKD")], [], None):
            with self.subTest(rows=rows):
                kis = _kis(rows)
                self.assertIsNone(kis["USD"])
                self.assertIsNone(kis["USD_ORDERABLE"])
                self.assertEqual(kis["KRW"], 50000.0)

    def test_deposit_kept_for_display_when_pending_missing(self):
        kis = _kis([_usd_row("1000", buy=None)])
        self.assertEqual(kis["USD"], 1000.0)
        self.assertIsNone(kis["USD_ORDERABLE"])

    def test_row_selection(self):
        # USD 행만 고른다 · USD 행이 둘이면 합치지 않고 확인 불가 · 응답 실패면 확인 불가
        mixed = [dict(_usd_row("9999", buy="0"), crcy_cd="HKD"), _usd_row("1000", buy="100")]
        self.assertEqual(_kis(mixed)["USD_ORDERABLE"], 900.0)
        self.assertIsNone(_kis([_usd_row("1000"), _usd_row("1000")])["USD_ORDERABLE"])
        self.assertIsNone(_kis([_usd_row("1000")], rt_cd="1")["USD_ORDERABLE"])
        self.assertEqual(_kis(_usd_row("1000", buy="1"))["USD_ORDERABLE"], 999.0)   # output2 가 dict 인 응답

    def test_buy_today_key_removed(self):
        self.assertNotIn("USD_BUY_TODAY", _kis([_usd_row("1000", buy="100")]))


# ---------------------------------------------------------------- 2. 부족 계산 (need_data 한투 줄)
class HantuShortage(HantuLine, unittest.TestCase):
    def test_holding_is_orderable_not_deposit(self):
        ln = self.line(_kis([_usd_row("1000", buy="600")]))
        self.assertEqual(ln["holding"], 400.0)
        self.assertFalse(ln["sufficient"])

    def test_unknown_not_sufficient(self):
        ln = self.line(_kis([_usd_row("100000", buy=None)]))
        self.assertIsNone(ln["holding"])
        self.assertIsNone(ln["sufficient"])
        doc = _need_doc(self.r, {}, kis=_kis([_usd_row("100000", buy="abc")]), hantu=ONE_PORTION)
        doc = {k: v for k, v in doc.items() if not k.startswith("_")}
        rows, _totals = need_table.build_rows(doc, run.load_config()["need"],
                                              seed_reader=lambda c: {"total": 1.0, "day": 0.1})
        row = next(r for r in rows if r["label"] == "한투" or "한투" in str(r.get("label")))
        self.assertEqual(row["status"], "unavailable")
        self.assertTrue(need_table.has_null_holding(doc))

    def test_settlement_does_not_move_shortage(self):
        a = self.shortage(_kis([_usd_row("1000", buy="600")]))
        b = self.shortage(_kis([_usd_row("400", buy="0")]))
        self.assertGreater(a, 0)
        self.assertEqual(a, b)

    def test_exchange_reduces_shortage_exactly(self):
        a = self.shortage(_kis([_usd_row("500", buy="300")]))
        b = self.shortage(_kis([_usd_row("600", buy="300")]))
        self.assertAlmostEqual(a - b, 100.0, places=9)

    def test_incident_reproduction(self):
        # 09:10: 예수금 500 (그중 300은 전날 밤 매수 미결제), 1회분 672 → 수정 전 부족 172.
        # 사용자가 그보다 조금 많이(180) 환전, 같은 시간대에 옛 체결 결제 150 이 빠짐
        # → 10:10: 예수금 500 + 180 − 150 = 530, 미결제 매수 150.
        before = _kis([_usd_row("500", buy="300")])
        exchange = _old_shortage(before) + 8.0
        after = _kis([_usd_row(f"{500 + exchange - 150:.2f}", buy="150")])
        # 수정 전 식: 부족이 환전액(180)만큼 줄지 않고 30만 준다 → 10:10 에 다시 부족 메시지
        old_drop = _old_shortage(before) - _old_shortage(after)
        self.assertAlmostEqual(old_drop, exchange - 150.0, places=6)
        self.assertGreater(_old_shortage(after), 0.0)
        # 수정 후: 부족이 환전액만큼 정확히 준다 (결제는 주문가능 원금을 바꾸지 않음)
        new_drop = self.shortage(before) - self.shortage(after)
        self.assertAlmostEqual(new_drop, exchange, places=6)
        # 수정 후 부족만큼 환전하면 충분이 된다
        rest = self.shortage(after)
        done = _kis([_usd_row(f"{500 + exchange - 150 + rest:.2f}", buy="150")])
        self.assertTrue(self.line(done)["sufficient"])
        self.assertEqual(self.shortage(done), 0.0)

    def test_exchange_shortage_is_enough_for_bot(self):
        # need_data 경로: 부족액만큼 환전하면 실제 봇 배정 함수가 SOXL·TQQQ 둘 다 1회분을 배정한다
        seeds, splits = {"SOXL": 6720.0, "TQQQ": 8736.0}, {"SOXL": 40.0, "TQQQ": 40.0}   # 168.0 + 218.4 (검증 3-3 예)
        portion = sum(seeds[t] / splits[t] for t in seeds)
        for orderable in ("0", "123.45", "385.00"):
            with self.subTest(orderable=orderable):
                ln = self.line(_kis([_usd_row(orderable)]), hantu=portion)
                exchange = round(ln["need"] - ln["holding"], 2)
                self.assertFalse(ln["sufficient"])
                self.assertTrue(_bot_buys_both(ln["holding"] + exchange, seeds, splits))
                after = self.line(_kis([_usd_row(f"{ln['holding'] + exchange:.2f}")]), hantu=portion)
                self.assertTrue(after["sufficient"])

    def test_cent_boundary_many_seed_split(self):
        # 검증 3-3: 봇은 SOXL → TQQQ 차례로 부동소수 비교한다. 여러 seed/split 조합과 보유에서
        # '부족액만큼 정확히 환전 → 봇이 두 종목 모두 배정'이 깨지는 조합이 0 이어야 한다.
        seed_list = [x * 100.0 for x in range(10, 401, 13)] + [6720.0, 8736.0, 12345.67, 999.99]
        split_list = [20.0, 30.0, 40.0, 50.0, 60.0, 80.0]
        holds = [0.0, 123.45, 250.0]
        bad, total = [], 0
        for s1, p1, s2, p2 in itertools.product(seed_list, split_list, seed_list[::4], split_list):
            seeds, splits = {"SOXL": s1, "TQQQ": s2}, {"SOXL": p1, "TQQQ": p2}
            need = ob.hantu_need_with_buffer(s1 / p1 + s2 / p2)
            for h in holds:
                if h >= need:
                    continue
                total += 1
                if not _bot_buys_both(h + round(need - h, 2), seeds, splits):
                    bad.append((s1, p1, s2, p2, h))
        self.assertGreater(total, 10000)
        self.assertEqual(bad[:5], [])

    def test_margin_needed_without_it_fails(self):
        # 여유 0센트(= 1회분 합계 ÷ 0.9945)면 검증 3-3 예에서 TQQQ 가 0 이 된다 → 여유가 필요한 근거
        seeds, splits = {"SOXL": 6720.0, "TQQQ": 8736.0}, {"SOXL": 40.0, "TQQQ": 40.0}
        with mock.patch.object(ob, "HANTU_NEED_MARGIN_CENTS", 0):
            no_margin = ob.hantu_need_with_buffer(386.4)
        self.assertFalse(_bot_buys_both(no_margin, seeds, splits))
        self.assertTrue(_bot_buys_both(ob.hantu_need_with_buffer(386.4), seeds, splits))

    def _exchange_round_trip(self, seeds, splits, dep_c, sll_c, buy_c):
        """가짜 HTTP 환전 전 응답 → 브리핑 부족 → 부족액(센트)만큼 예수금 증가한 환전 후 응답
        → 봇 실제 get_account_balance → 실제 배정. (sufficient_after, bot_buys_both, 봇 현금, 부족액)"""
        portion = sum(seeds[t] / splits[t] for t in ("SOXL", "TQQQ"))
        before = _kis([_usd_row(_c2s(dep_c), buy=_c2s(buy_c), sell=_c2s(sll_c))])
        ln = self.line(before, hantu=portion)
        short_c = int(round((ln["need"] - ln["holding"]) * 100))
        after_rows = [_usd_row(_c2s(dep_c + short_c), buy=_c2s(buy_c), sell=_c2s(sll_c))]
        after = self.line(_kis(after_rows), hantu=portion)
        ok, cash = _bot_buys_both_from_response(after_rows, seeds, splits)
        return after["sufficient"], ok, cash, short_c / 100.0

    def test_gpt_counterexample_round_trip(self):
        # 지피티 반례: SOXL 5000/50, TQQQ 4944.5/50, 예수금 156.02, 매도 0, 매수 56.02.
        # 여유 1센트면 필요 200.00, 부족 100.00 환전 → 응답 예수금 256.02 → 봇 원금 199.99999999999997
        # → 봇 현금 198.89 → SOXL 100 배정 뒤 98.88999999999999 < 98.89 라 TQQQ 0.
        seeds, splits = {"SOXL": 5000.0, "TQQQ": 4944.5}, {"SOXL": 50.0, "TQQQ": 50.0}
        with mock.patch.object(ob, "HANTU_NEED_MARGIN_CENTS", 1):
            suff, ok, cash, short = self._exchange_round_trip(seeds, splits, 15602, 0, 5602)
        self.assertEqual((short, cash), (100.0, 198.89))
        self.assertTrue(suff)            # 브리핑은 '충분'
        self.assertFalse(ok)             # 봇은 TQQQ 0 — 여유 1센트로는 부족
        suff, ok, cash, short = self._exchange_round_trip(seeds, splits, 15602, 0, 5602)
        self.assertTrue(suff)
        self.assertTrue(ok)              # 2센트 여유: 둘 다 배정
        self.assertGreaterEqual(cash, 198.90)

    def test_round_trip_wide_three_fields(self):
        # (합계 센트 + 여유) 가 1989 의 배수라 필요 × 0.9945 가 정확히 센트에 떨어지는 경계 조합만 골라,
        # 세 필드(예수금·매도·매수)를 1억 달러까지 크게 해서 환전 전·후 응답 → 봇 실제 계산식 → 실제 배정까지 돌린다.
        rng = random.Random(20261215)
        bad, total = [], 0
        while total < 2000:
            m = ob.HANTU_NEED_MARGIN_CENTS
            c = 1989 * rng.randint(1, 5000) - m
            if c <= 2:
                continue
            sc = rng.randint(1, c - 1)
            split = float(rng.choice([1, 2, 4, 5, 10]))
            seeds = {"SOXL": sc / 100.0 * split, "TQQQ": (c - sc) / 100.0 * split}
            splits = {"SOXL": split, "TQQQ": split}
            portion = seeds["SOXL"] / split + seeds["TQQQ"] / split
            need_c = int(round(ob.hantu_need_with_buffer(portion) * 100))
            scale = rng.choice([10 ** 2, 10 ** 4, 10 ** 6, 10 ** 8, 10 ** 10])
            buy_c = rng.randint(0, scale)
            sll_c = rng.choice([0, 0, rng.randint(0, scale)])
            dep_c = buy_c - sll_c + rng.randint(0, need_c - 1)       # 원금 0 이상, 필요 미만
            if dep_c < 0:
                continue
            total += 1
            suff, ok, cash, _short = self._exchange_round_trip(seeds, splits, dep_c, sll_c, buy_c)
            if not (suff and ok):
                bad.append((seeds, dep_c, sll_c, buy_c, cash))
        self.assertEqual(bad[:3], [])

    def test_negative_principal_not_guaranteed(self):
        # 음수 원금(미결제 매수 > 예수금 + 매도)은 0 으로 자른다 (동작 유지). 이때 부족액만큼 환전해도
        # 원금 = 필요 + 음수분 이라 봇이 1회분을 못 산다 — '부족액만큼 환전하면 산다'가 보장되지 않는 경우임을 고정.
        seeds, splits = {"SOXL": 5000.0, "TQQQ": 5000.0}, {"SOXL": 50.0, "TQQQ": 50.0}
        suff, ok, _cash, short = self._exchange_round_trip(seeds, splits, 10000, 0, 15000)   # 원금 −50 → 0
        self.assertEqual(short, ob.hantu_need_with_buffer(200.0))
        self.assertFalse(ok)
        self.assertFalse(suff)            # 브리핑도 환전 뒤 다시 부족으로 보여 준다 (거짓 충분은 아님)

    def test_need_not_excessive(self):
        # 여유는 2센트(봇 현금 기준)뿐 — 필요액은 (합계 + 0.02) ÷ 0.9945 를 센트 올림한 값보다 크지 않다
        for portion in (672.0, 168.0, 166.6667, 500.01, 1234.5, 386.4):
            with self.subTest(portion=portion):
                need = ob.hantu_need_with_buffer(portion)
                self.assertLessEqual(need, math.ceil((math.ceil(portion * 100) + 2) / 0.9945) / 100.0 + 1e-9)
                self.assertGreaterEqual(_bot_cash(need), portion + 0.01 - 1e-9)

    def test_need_fixed_not_reduced_by_fills(self):
        # 필요액은 체결액(미결제 매수)과 상관없이 1회분 ÷ 버퍼 그대로 (어제 수정 유지)
        a = self.line(_kis([_usd_row("1000", buy="0")]))
        b = self.line(_kis([_usd_row("1000", buy="616")]))
        self.assertEqual(a["need"], b["need"])
        self.assertEqual(a["need"], ob.hantu_need_with_buffer(ONE_PORTION))
        self.assertGreater(a["need"], ONE_PORTION)
        self.assertLess(a["need"], ONE_PORTION * 1.006)

    def test_need_none_stays_none(self):
        self.assertIsNone(self.line(_kis([_usd_row("1000")]), hantu=None)["need"])
        self.assertIsNone(ob.hantu_need_with_buffer(None))
        self.assertEqual(ob.hantu_need_with_buffer(0.0), 0.0)     # 1회분 0 이면 여유 센트도 붙이지 않음

    def test_krw_not_added(self):
        ln = self.line(_kis([_usd_row("100")], krw="50000000"))
        self.assertEqual(ln["holding"], 100.0)


# ---------------------------------------------------------------- 3. 표시 (예수금과 주문가능을 나눔)
class Display(unittest.TestCase):
    def test_section_balances_kis(self):
        kis = _kis([_usd_row("1000", buy="250")])
        with mock.patch.object(ob, "kis_balances", lambda: kis):
            text = ob.section_balances(which="kis")
        self.assertIn("USD 예수금 " + ob.money(1000.0, "USD"), text)
        self.assertIn("주문가능 " + ob.money(750.0, "USD"), text)

    def test_section_balances_orderable_unknown(self):
        kis = _kis([_usd_row("1000", buy=None)])
        with mock.patch.object(ob, "kis_balances", lambda: kis):
            text = ob.section_balances(which="kis")
        self.assertIn("주문가능 조회 불가", text)

    def test_balance_lines(self):
        kis = _kis([_usd_row("1000", buy="250")])
        line = ob.balance_lines(kis, None, None, None)[1]
        self.assertIn("예수금", line)
        self.assertIn(ob.money(1000.0, "USD"), line)
        self.assertIn("USD 주문가능 " + ob.money(750.0, "USD"), line)


if __name__ == "__main__":
    unittest.main()
