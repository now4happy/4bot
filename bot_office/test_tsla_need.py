# VR6 일정과 테슬라 전략 현금 및 계좌 잔액 배정 시험
# 실서버·네트워크·텔레그램 없이 가짜 폴더(OFFICE_ROOT 대신 R 바꿔치기)와 가짜 함수로만 돈다. 숫자는 전부 자리표시자.
# 실행: cd bot_office && python3 -I -m unittest test_tsla_need -v
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import office_briefing as ob                       # noqa: E402
from briefing import need_table, render, run       # noqa: E402

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 14, 8, 0, tzinfo=KST)


class _Root:
    """가짜 서버 루트: etc/meritz-tsla/config.json, var/lib/meritz-tsla/data/ledger.json"""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "etc/meritz-tsla").mkdir(parents=True)
        self.data = self.root / "var/lib/meritz-tsla/data"
        self.data.mkdir(parents=True)

    def config(self, **kw):
        cfg = {"mode": "live", "initial_seed_usd": 1000.0, "state_dir": "/var/lib/meritz-tsla/data"}
        cfg.update(kw)
        (self.root / "etc/meritz-tsla/config.json").write_text(json.dumps(cfg), encoding="utf-8")

    def ledger(self, cash, seed=1000.0, raw=None):
        text = raw if raw is not None else json.dumps({"engine": {"cash": cash, "initial_seed": seed}, "halted": ""})
        (self.data / "ledger.json").write_text(text, encoding="utf-8")

    def patch(self):
        return mock.patch.object(ob, "R", self.root)

    def close(self):
        self._tmp.cleanup()


class TslaNeedTest(unittest.TestCase):
    def setUp(self):
        self.r = _Root()

    def tearDown(self):
        self.r.close()

    def need(self):
        with self.r.patch():
            return ob._tsla_need()

    # ---- 장부 없음: 실전 시작 전 → 시드 전액
    def test_no_ledger_is_full_seed(self):
        self.r.config()
        self.assertEqual(self.need(), 1000.0)

    def test_no_ledger_with_pending_seed_uses_pending(self):
        self.r.config(pending_seed_usd=1500.0)
        self.assertEqual(self.need(), 1500.0)

    # ---- 장부 있음: 전략 현금
    def test_ledger_cash(self):
        self.r.config()
        self.r.ledger(cash=400.0)
        self.assertEqual(self.need(), 400.0)

    def test_ledger_cash_with_pending_seed_increase(self):
        self.r.config(pending_seed_usd=1500.0)
        self.r.ledger(cash=400.0, seed=1000.0)
        self.assertEqual(self.need(), 900.0)            # 400 + (1500 − 1000)

    def test_pending_seed_refused_keeps_cash(self):
        self.r.config(pending_seed_usd=500.0)
        self.r.ledger(cash=100.0, seed=1000.0)          # 100 − 500 < 0 → 봇이 거부 → 현금 그대로
        self.assertEqual(self.need(), 100.0)

    def test_paper_mode_needs_nothing(self):
        self.r.config(mode="paper")
        self.assertEqual(self.need(), 0.0)

    # ---- 읽기 실패: None (확인 불가)
    def test_config_missing_is_unknown(self):
        self.assertIsNone(self.need())

    def test_config_broken_is_unknown(self):
        (self.r.root / "etc/meritz-tsla/config.json").write_text("{깨짐", encoding="utf-8")
        self.assertIsNone(self.need())

    def test_seed_invalid_is_unknown(self):
        self.r.config(initial_seed_usd="abc")
        self.assertIsNone(self.need())

    def test_ledger_broken_is_unknown(self):
        self.r.config()
        self.r.ledger(cash=0, raw="{깨짐")
        self.assertIsNone(self.need())

    def test_ledger_without_engine_is_unknown(self):
        self.r.config()
        self.r.ledger(cash=0, raw=json.dumps({"halted": ""}))
        self.assertIsNone(self.need())

    def test_ledger_unreadable_is_unknown_not_full_seed(self):
        self.r.config()
        self.r.ledger(cash=400.0)
        with self.r.patch(), mock.patch.object(Path, "stat", side_effect=PermissionError("권한")):
            self.assertIsNone(ob._tsla_need())


    def doc(self, est=1000, vr6=300):
        with self.r.patch():
            return _need_doc(est, vr6)

    def line(self, *args):
        return _meritz(self.doc(*args))[1]

    def test_no_ledger_and_shared_balance(self):
        self.r.config(auto_fx_enabled=True)
        doc = self.doc()
        vr6, tsla = _meritz(doc)
        self.assertEqual(vr6["need"], 300)
        self.assertEqual(tsla, dict(label="테슬라", currency="USD", holding=700,
                                    need=1000, sufficient=False, auto_fx="on"))
        self.assertEqual(doc["total_need_usd"], 1400)
        self.assertIn("· 메리츠 테슬라 USD 300 부족", _radar(doc))
        self.assertIn("📊 [합계] USD 300", _radar(doc))
        self.assertIn("오늘 계좌 완충", _radar(self.doc(1300)))

    def test_strategy_cash_line(self):
        self.r.config(pending_seed_usd=1100)
        self.r.ledger(cash=400)
        line = self.line()
        self.assertEqual(line["need"], 500)
        self.assertEqual(line["auto_fx"], "off")
        self.assertTrue(line["sufficient"])

    def test_unknown_keeps_line_and_blocks_all_clear(self):
        for source in ("missing", "invalid", "ledger"):
            with self.subTest(source=source):
                if source == "invalid":
                    self.r.config(initial_seed_usd="abc")
                if source == "ledger":
                    self.r.config()
                    self.r.ledger(0, raw="{")
                doc = self.doc(2000)
                vr6, tsla = _meritz(doc)
                self.assertEqual(vr6["need"], 300)
                self.assertIsNone(tsla["need"])
                self.assertIsNone(tsla["sufficient"])
                self.assertIn("메리츠 테슬라 USD: 확인 불가", _radar(doc))
                self.assertNotIn("완충", _radar(doc))

    def test_paper_json(self):
        self.r.config(mode="paper")
        doc = self.doc()
        json.dumps(doc, ensure_ascii=False, allow_nan=False)
        self.assertEqual(_meritz(doc)[1]["need"], 0)

    def test_residual_floor_and_unknown(self):
        self.r.config()
        self.assertEqual(self.line(50)["holding"], 0)
        self.assertIsNone(self.line(None)["holding"])
        self.assertIsNone(self.line(500, None)["holding"])
        self.assertEqual(self.line(500, 0)["holding"], 500)


class Vr6Dates(unittest.TestCase):
    def need(self, **dates):
        plan = dict(status="submitted", end="2026-12-31", mult=2,
                    parsed={"buys": [{"price": "50"}]})
        with mock.patch.object(ob, "_fanding_state", return_value=dict(plans={"a": plan}, **dates)), \
             mock.patch.object(ob, "_vr6_reserved_rows", return_value=None):
            return ob._fanding_need("VR6", NOW.astimezone(timezone.utc))

    def test_between_dates(self):
        self.assertEqual(self.need(next_due="2026-12-21", last_done="2026-12-07"), 0)

    def test_force_between_dates(self):
        self.assertEqual(self.need(next_due="2026-12-21", last_done="2026-12-07", force=True), 100)

    def test_due_or_overdue(self):
        for due in ("2026-12-14", "2026-12-13"):
            self.assertEqual(self.need(next_due=due, last_done="2026-11-30"), 100)

    def test_advanced_today(self):
        self.assertEqual(self.need(next_due="2026-12-28", last_done="2026-12-14"), 100)

    def test_fallback(self):
        self.assertEqual(self.need(last_done="2026-12-07"), 100)
        self.assertEqual(self.need(next_due="2026-12-21", last_done="bad"), 100)


# ---- need_data → need.json 모양 → 레이더 메시지 (기존 형식 유지)
def _fake_dollar_check(now, info):
    info.update({"toss": mock.Mock(buying_power=lambda c: 0.0), "usd": 500.0, "total": 100.0,
                 "krw_need": None, "master": False})


class SharedDollars(unittest.TestCase):
    def test_sgov_residual(self):
        for cash, dca, expected in [(120, 80, 40), (50, 80, 0), (None, 80, None), (120, None, None)]:
            with self.subTest(cash=cash, dca=dca):
                lines = _meritz(_need_doc(cash, None, label="3번", dca=dca))
                self.assertEqual(lines[0]["holding"], cash)
                self.assertEqual(lines[1]["holding"], expected)
                self.assertEqual(lines[1]["sufficient"], None if expected is None else False)


def _need_doc(vr6_holding, fanding, label="VR6", dca=None):
    def sgov(now, h, a):
        if label == "3번":
            return ob._need_line("USD", h, 70, a, label="SGOV")

    with mock.patch.object(ob, "section_dollar_check", _fake_dollar_check), \
         mock.patch.object(ob, "barbell_seed_line", lambda toss, usd: None), \
         mock.patch.object(ob, "meritz_fetch", lambda: [(label, {"USD": True}, None)]), \
         mock.patch.object(ob, "_meritz_amount", lambda by, cur, field: vr6_holding), \
         mock.patch.object(ob, "_auto_fx", lambda kind: "off"), \
         mock.patch.object(ob, "_fanding_need", lambda kind, now=None: fanding), \
         mock.patch.object(ob, "_meritz_dca_need_detail", return_value=(dca, [])), \
         mock.patch.object(ob, "_sgov_need_line", sgov), \
         mock.patch.object(ob, "kis_balances", lambda: {"USD": 0.0, "USD_ORDERABLE": 0.0, "KRW": 0.0}), \
         mock.patch.object(ob, "_hantu_need", lambda: 0.0), \
         mock.patch.object(ob, "bithumb_accounts", lambda: {"KRW": {"balance": "10000"}}), \
         mock.patch.object(ob, "_bithumb_need", lambda now, accs: 0.0):
        return ob.need_data(NOW)


def _meritz(doc):
    return next(a["lines"] for a in doc["accounts"] if a["name"] == "메리츠")


def _radar(doc):
    ncfg = run.load_config()["need"]
    rows, totals = need_table.build_rows(doc, ncfg, seed_reader=lambda c: {"total": 1.0, "day": 0.1})
    res = {"rows": rows, "totals": totals, "notes": [], "stale": False, "as_of": doc["as_of_kst"]}
    return render.need_message(res, "2026-12-14", "t")


if __name__ == "__main__":
    unittest.main()
