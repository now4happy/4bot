#!/usr/bin/env python3
# 사무실 v2.2.8 (2026-12-14): 현금 알람 서버 이전 시험
# 실서버·네트워크·텔레그램 없이 가짜 시트/실시간 값으로만 돈다. 숫자는 전부 자리표시자.
# 실행: cd bot_office && python3 test_cash_alarm.py -v
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import office_briefing as ob                       # noqa: E402


def sheet(manual=1000.0, fx=1000.0, e32=500.0, e34=500.0, e37=500.0, b84=2500.0):
    # 수동 6칸 합 = manual (만원), 폴백 칸도 만원
    cells = {"F14": fx, "E32": e32, "E34": e34, "E37": e37, "B84": b84}
    for c in ob.CASH_MANUAL_CELLS:
        cells[c] = manual / len(ob.CASH_MANUAL_CELLS)
    return cells


def live(meritz=10000.0, toss=5000.0, bithumb=5000000.0):
    # fx=1000 기준: 메리츠 1000만원 + 토스 500만원 + 빗썸 500만원
    return {"meritz_usd": meritz, "toss_usd": toss, "bithumb_krw": bithumb}


class CashAlarmTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.state = Path(self._tmp.name) / "cash_alarm_state.json"
        self.sent = []

    def tearDown(self):
        self._tmp.cleanup()

    def send_ok(self, text):
        self.sent.append(text)
        return True

    def check(self, sheet_v, live_v, **kw):
        return ob.cash_alarm_check(send_fn=self.send_ok, sheet=sheet_v,
                                   live=live_v, state_path=self.state, **kw)

    def test_boundary_exactly_limit_alerts(self):
        # 수동 1000 + 실시간 2000 = 3000만원 = 3.0 (천만원) → 이하라 알람
        self.assertEqual(self.check(sheet(), live()), "alerted")
        self.assertEqual(len(self.sent), 1)
        self.assertNotIn("3000", self.sent[0])   # 금액 미표시
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertTrue(st["alerted"])
        self.assertNotIn("cash", json.dumps(st))

    def test_above_limit_no_alert(self):
        self.assertEqual(self.check(sheet(manual=1001.0), live()), "ok")
        self.assertEqual(self.sent, [])

    def test_duplicate_suppressed(self):
        self.assertEqual(self.check(sheet(), live()), "alerted")
        self.assertEqual(self.check(sheet(), live()), "already")
        self.assertEqual(len(self.sent), 1)

    def test_recovery_resets_then_alerts_again(self):
        self.assertEqual(self.check(sheet(), live()), "alerted")
        self.assertEqual(self.check(sheet(manual=2000.0), live()), "recovered")
        self.assertFalse(json.loads(self.state.read_text(encoding="utf-8"))["alerted"])
        self.assertEqual(self.check(sheet(), live()), "alerted")
        self.assertEqual(len(self.sent), 2)

    def test_item_fallback_to_sheet(self):
        # 메리츠 실패 → E32(500만원) 사용: 1000+500+500+500=2500만원 → 알람
        lv = live(meritz=None)
        self.assertEqual(ob.cash_total_10m(sheet(), lv), 2.5)
        self.assertEqual(self.check(sheet(), lv), "alerted")

    def test_all_live_fail_uses_b84(self):
        lv = {"meritz_usd": None, "toss_usd": None, "bithumb_krw": None}
        self.assertEqual(ob.cash_total_10m(sheet(b84=3500.0), lv), 3.5)
        self.assertEqual(self.check(sheet(b84=3500.0), lv), "ok")
        self.assertEqual(self.sent, [])

    def test_sheet_failure_no_send_state_unchanged(self):
        self.state.write_text(json.dumps({"alerted": True}), encoding="utf-8")
        with mock.patch.object(ob, "_cash_sheet_values",
                               side_effect=RuntimeError("sheet down")):
            result = ob.cash_alarm_check(send_fn=self.send_ok, live=live(),
                                         state_path=self.state)
        self.assertEqual(result, "error")
        self.assertEqual(self.sent, [])
        self.assertTrue(json.loads(self.state.read_text(encoding="utf-8"))["alerted"])

    def test_send_failure_not_marked_alerted(self):
        result = ob.cash_alarm_check(send_fn=lambda text: False, sheet=sheet(),
                                     live=live(), state_path=self.state)
        self.assertEqual(result, "error")
        self.assertFalse(self.state.exists())

    def test_disabled_switch(self):
        self.assertEqual(self.check(sheet(), live(), cfg={"enabled": False}), "off")
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
