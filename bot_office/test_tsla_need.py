# 메리츠 2번(VR6) 필요 달러에 TSLA v29(meritz_tsla) 필요분 포함 — 시험 (v2.2.2 2026-12-12)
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


# ---- need_data → need.json 모양 → 레이더 메시지 (기존 형식 유지)
def _fake_dollar_check(now, info):
    info.update({"toss": mock.Mock(buying_power=lambda c: 0.0), "usd": 500.0, "total": 100.0,
                 "krw_need": None, "master": False})


def _need_doc(vr6_holding, fanding, tsla):
    with mock.patch.object(ob, "section_dollar_check", _fake_dollar_check), \
         mock.patch.object(ob, "barbell_seed_line", lambda toss, usd: None), \
         mock.patch.object(ob, "meritz_fetch", lambda: [("VR6", {"USD": True}, None)]), \
         mock.patch.object(ob, "_meritz_amount", lambda by, cur, field: vr6_holding), \
         mock.patch.object(ob, "_auto_fx", lambda kind: "off"), \
         mock.patch.object(ob, "_fanding_need", lambda kind, now=None: fanding), \
         mock.patch.object(ob, "_tsla_need", lambda: tsla), \
         mock.patch.object(ob, "_sgov_need_line", lambda now, h, a: None), \
         mock.patch.object(ob, "kis_balances", lambda: {"USD": 0.0, "KRW": 0.0}), \
         mock.patch.object(ob, "_hantu_need", lambda: 0.0), \
         mock.patch.object(ob, "bithumb_accounts", lambda: {"KRW": {"balance": "10000"}}), \
         mock.patch.object(ob, "_bithumb_need", lambda now, accs: 0.0):
        return ob.need_data(NOW)


def _vr6(doc):
    return next(ln for a in doc["accounts"] if a["name"] == "메리츠" for ln in a["lines"] if ln.get("label") == "VR6")


def _radar(doc):
    ncfg = run.load_config()["need"]
    rows, totals = need_table.build_rows(doc, ncfg, seed_reader=lambda c: {"total": 1.0, "day": 0.1})
    res = {"rows": rows, "totals": totals, "notes": [], "stale": False, "as_of": doc["as_of_kst"]}
    return render.need_message(res, "2026-12-14", "t")


class NeedDataVr6Test(unittest.TestCase):
    def test_vr6_need_includes_tsla(self):
        doc = _need_doc(vr6_holding=2000.0, fanding=300.0, tsla=1000.0)
        line = _vr6(doc)
        self.assertEqual(line["need"], 1300.0)
        self.assertEqual(line["parts"], {"fanding": 300.0, "tsla": 1000.0})
        self.assertTrue(line["sufficient"])
        self.assertEqual(doc["total_need_usd"], 100.0 + 1300.0 + 0.0)   # 토스 100 + VR6 1300 + 한투 0

    def test_tsla_makes_vr6_short_and_radar_shows_it(self):
        doc = _need_doc(vr6_holding=1000.0, fanding=300.0, tsla=1000.0)   # 팬딩만이면 충분, TSLA 포함하면 300 부족
        line = _vr6(doc)
        self.assertFalse(line["sufficient"])
        msg = _radar(doc)
        self.assertIn("📡 [계좌별 부족 레이더]", msg)
        self.assertIn("· 메리츠 VR6 USD 300 부족", msg)
        self.assertIn("📊 [합계] USD 300", msg)
        self.assertNotIn("완충", msg)

    def test_all_sufficient_still_all_clear_three_lines(self):
        doc = _need_doc(vr6_holding=2000.0, fanding=300.0, tsla=1000.0)
        msg = _radar(doc)
        lines = msg.split("\n")
        self.assertEqual(len(lines), 3, msg)
        self.assertEqual(lines[1], "✅ 오늘 계좌 완충")

    def test_tsla_unknown_makes_vr6_unknown_and_blocks_all_clear(self):
        doc = _need_doc(vr6_holding=2000.0, fanding=300.0, tsla=None)
        line = _vr6(doc)
        self.assertIsNone(line["need"])
        self.assertIsNone(line["sufficient"])
        self.assertEqual(line["parts"], {"fanding": 300.0, "tsla": None})
        msg = _radar(doc)
        self.assertIn("· 메리츠 VR6 USD: 확인 불가", msg)
        self.assertNotIn("완충", msg)

    def test_fanding_unknown_still_unknown(self):
        line = _vr6(_need_doc(vr6_holding=2000.0, fanding=None, tsla=1000.0))
        self.assertIsNone(line["need"])

    def test_tsla_need_json_serializable(self):
        doc = _need_doc(vr6_holding=2000.0, fanding=0.0, tsla=0.0)
        json.dumps(doc, ensure_ascii=False, allow_nan=False)
        self.assertEqual(_vr6(doc)["need"], 0.0)


if __name__ == "__main__":
    unittest.main()
