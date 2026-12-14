#!/usr/bin/env python3
# 사무실 v2.3.1 (2026-12-14): 현금 알람 평일 04:00 점검·10:00 발송·끄기 버튼 시험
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
import office_secretary as sec                     # noqa: E402
from datetime import datetime                      # noqa: E402
from zoneinfo import ZoneInfo                      # noqa: E402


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
        return ob.cash_alarm_check(sheet=sheet_v, live=live_v,
                                   state_path=self.state, **kw)

    def send_pending(self, **kw):
        return ob.cash_alarm_send_pending(send_fn=self.send_ok,
                                          state_path=self.state, **kw)

    def test_boundary_exactly_limit_pending_then_send_at_10(self):
        # 수동 1000 + 실시간 2000 = 3000만원 = 3.0 (천만원) → 이하라 보류, 점검 때는 무발송
        self.assertEqual(self.check(sheet(), live()), "pending")
        self.assertEqual(self.sent, [])
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertTrue(st["pending"])
        self.assertFalse(st["alerted"])
        # 10:00 발송
        self.assertEqual(self.send_pending(), "alerted")
        self.assertEqual(len(self.sent), 1)
        self.assertNotIn("3000", self.sent[0])   # 금액 미표시
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertTrue(st["alerted"])
        self.assertFalse(st["pending"])
        self.assertNotIn("cash", json.dumps(st))

    def test_above_limit_no_alert(self):
        self.assertEqual(self.check(sheet(manual=1001.0), live()), "ok")
        self.assertEqual(self.send_pending(), "none")   # 보류 없으면 10시에도 무발송
        self.assertEqual(self.sent, [])

    def test_duplicate_suppressed(self):
        self.assertEqual(self.check(sheet(), live()), "pending")
        self.assertEqual(self.check(sheet(), live()), "pending")   # 보류 유지, 중복 저장 없음
        self.assertEqual(self.send_pending(), "alerted")
        self.assertEqual(self.check(sheet(), live()), "already")   # 다음 날 점검도 재발송 없음
        self.assertEqual(self.send_pending(), "none")
        self.assertEqual(len(self.sent), 1)

    def test_recovery_resets_then_alerts_again(self):
        self.assertEqual(self.check(sheet(), live()), "pending")
        self.assertEqual(self.send_pending(), "alerted")
        self.assertEqual(self.check(sheet(manual=2000.0), live()), "recovered")
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertFalse(st["alerted"])
        self.assertFalse(st["pending"])
        self.assertEqual(self.check(sheet(), live()), "pending")
        self.assertEqual(self.send_pending(), "alerted")
        self.assertEqual(len(self.sent), 2)

    def test_recovery_before_send_cancels_pending(self):
        # 04:00 부족 보류 뒤 다음 점검에서 회복하면 보류 취소 → 10시 무발송
        self.assertEqual(self.check(sheet(), live()), "pending")
        self.assertEqual(self.check(sheet(manual=2000.0), live()), "recovered")
        self.assertEqual(self.send_pending(), "none")
        self.assertEqual(self.sent, [])

    def test_item_fallback_to_sheet(self):
        # 메리츠 실패 → E32(500만원) 사용: 1000+500+500+500=2500만원 → 알람
        lv = live(meritz=None)
        self.assertEqual(ob.cash_total_10m(sheet(), lv), 2.5)
        self.assertEqual(self.check(sheet(), lv), "pending")

    def test_all_live_fail_uses_b84(self):
        lv = {"meritz_usd": None, "toss_usd": None, "bithumb_krw": None}
        self.assertEqual(ob.cash_total_10m(sheet(b84=3500.0), lv), 3.5)
        self.assertEqual(self.check(sheet(b84=3500.0), lv), "ok")
        self.assertEqual(self.sent, [])

    def test_sheet_failure_no_send_state_unchanged(self):
        self.state.write_text(json.dumps({"alerted": False, "pending": True}),
                              encoding="utf-8")
        with mock.patch.object(ob, "_cash_sheet_values",
                               side_effect=RuntimeError("sheet down")):
            result = ob.cash_alarm_check(live=live(), state_path=self.state)
        self.assertEqual(result, "error")
        self.assertEqual(self.sent, [])
        # 보류 유지 (점검 실패로 취소하지 않음)
        self.assertTrue(json.loads(self.state.read_text(encoding="utf-8"))["pending"])

    def test_send_failure_keeps_pending_for_next_day(self):
        self.assertEqual(self.check(sheet(), live()), "pending")
        result = ob.cash_alarm_send_pending(send_fn=lambda text: False,
                                            state_path=self.state)
        self.assertEqual(result, "error")
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertTrue(st["pending"])      # 다음 평일 10시에 다시 시도
        self.assertFalse(st["alerted"])
        self.assertEqual(self.send_pending(), "alerted")

    def test_disabled_switch(self):
        self.assertEqual(self.check(sheet(), live(), cfg={"enabled": False}), "off")
        self.assertEqual(self.sent, [])
        self.assertFalse(self.state.exists())   # 끈 상태에서는 보류도 안 만듦

    def test_disabled_before_send_cancels_pending(self):
        self.assertEqual(self.check(sheet(), live()), "pending")
        self.assertEqual(self.send_pending(cfg={"enabled": False}), "off")
        self.assertEqual(self.sent, [])
        self.assertFalse(json.loads(self.state.read_text(encoding="utf-8"))["pending"])


class FakeTG:
    def __init__(self, chat="123"):
        self.chat = chat
        self.sent = []       # (text, rows)
        self.answered = []
        self.button_edits = []

    def send(self, text, rows=None, reply_to=None, keyboard=None):
        self.sent.append((text, rows))
        return {}

    def answer(self, cb_id, text=""):
        self.answered.append((cb_id, text))

    def buttons(self, msg_id, rows):
        self.button_edits.append((msg_id, rows))


def callback(data, chat="123"):
    return {"id": "cb1", "data": data,
            "message": {"message_id": 7, "chat": {"id": int(chat)}}}


class CashButtonTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cfg = Path(self._tmp.name) / "cash_alarm.json"
        self.state = Path(self._tmp.name) / "cash_alarm_state.json"
        self._orig_cfg = sec.CASH_ALARM_CFG
        self._orig_state = sec.CASH_ALARM_STATE
        sec.CASH_ALARM_CFG = self.cfg
        sec.CASH_ALARM_STATE = self.state
        self.tg = FakeTG()

    def tearDown(self):
        sec.CASH_ALARM_CFG = self._orig_cfg
        sec.CASH_ALARM_STATE = self._orig_state
        self._tmp.cleanup()

    def test_off_button_cancels_pending(self):
        self.state.write_text(json.dumps({"alerted": False, "pending": True}),
                              encoding="utf-8")
        sec.handle_callback(self.tg, {}, callback("cash:off"))
        self.assertFalse(json.loads(self.state.read_text(encoding="utf-8"))["pending"])

    def test_off_button_disables_and_offers_on(self):
        sec.handle_callback(self.tg, {}, callback("cash:off"))
        self.assertEqual(json.loads(self.cfg.read_text(encoding="utf-8")),
                         {"enabled": False})
        text, rows = self.tg.sent[-1]
        self.assertIn("껐어", text)
        self.assertEqual(rows, sec.CASH_ON_ROWS)

    def test_on_button_reenables_and_offers_off(self):
        self.cfg.write_text(json.dumps({"enabled": False, "keep": 1}),
                            encoding="utf-8")
        sec.handle_callback(self.tg, {}, callback("cash:on"))
        cfg = json.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(cfg, {"enabled": True, "keep": 1})   # 다른 키 유지
        text, rows = self.tg.sent[-1]
        self.assertIn("켰어", text)
        self.assertEqual(rows, sec.CASH_OFF_ROWS)

    def test_unauthorized_chat_callback_ignored(self):
        upd = {"update_id": 1, "callback_query": callback("cash:off", chat="999")}
        offset, retry = sec.process_updates(self.tg, {}, [upd], None, {})
        self.assertFalse(retry)
        self.assertFalse(self.cfg.exists())   # 설정 안 바뀜
        self.assertEqual(self.tg.sent, [])

    def test_alarm_message_has_off_button(self):
        captured = {}

        def fake_http(method, url, headers=None, data=None, timeout=12):
            captured["payload"] = json.loads(data.decode())
            return {"ok": True}

        with mock.patch.object(ob, "load",
                               return_value={"token": "t", "chat_id": "123"}), \
                mock.patch.object(ob, "http", side_effect=fake_http):
            self.assertTrue(ob.send_cash_alarm("알람"))
        rows = captured["payload"]["reply_markup"]["inline_keyboard"]
        self.assertEqual(rows, [[{"text": "🔕 현금 알람 끄기",
                                  "callback_data": "cash:off"}]])


class CashAlarmScheduleTest(unittest.TestCase):
    KST = ZoneInfo("Asia/Seoul")

    def at(self, day, hour, minute):
        # 2026-12-14 월요일, 2026-12-18 금요일, 2026-12-19 토요일
        return datetime(2026, 12, day, hour, minute, tzinfo=self.KST)

    def test_jobs_are_0400_check_and_1000_send(self):
        self.assertEqual(list(sec.CASH_ALARM_JOBS),
                         [(4, 0, "check"), (10, 0, "send")])

    def test_check_and_send_each_once(self):
        st, calls = {}, []
        fn = lambda now, kind: calls.append(kind) or "ok"   # noqa: E731
        with mock.patch.object(sec, "save_like", return_value=None):
            self.assertEqual(sec.maybe_cash_alarm(st, self.at(14, 4, 0), fn), "04:00")
            self.assertIsNone(sec.maybe_cash_alarm(st, self.at(14, 4, 5), fn))
            self.assertIsNone(sec.maybe_cash_alarm(st, self.at(14, 9, 10), fn))
            self.assertEqual(sec.maybe_cash_alarm(st, self.at(14, 10, 0), fn), "10:00")
            self.assertIsNone(sec.maybe_cash_alarm(st, self.at(14, 10, 5), fn))
            # 금요일도 점검·발송
            self.assertEqual(sec.maybe_cash_alarm(st, self.at(18, 4, 0), fn), "04:00")
            self.assertEqual(sec.maybe_cash_alarm(st, self.at(18, 10, 0), fn), "10:00")
        self.assertEqual(calls, ["check", "send", "check", "send"])

    def test_outside_window_and_weekend_skip(self):
        st, calls = {}, []
        fn = lambda now, kind: calls.append(kind) or "ok"   # noqa: E731
        with mock.patch.object(sec, "save_like", return_value=None):
            for hour, minute in [(8, 43), (9, 10), (11, 50), (14, 30), (16, 30), (20, 0)]:
                self.assertIsNone(
                    sec.maybe_cash_alarm(st, self.at(14, hour, minute), fn))
            self.assertIsNone(
                sec.maybe_cash_alarm(st, self.at(19, 4, 0), fn))    # 토요일 점검 생략
            self.assertIsNone(
                sec.maybe_cash_alarm(st, self.at(19, 10, 0), fn))   # 토요일 발송 생략
        self.assertEqual(calls, [])

    def test_briefing_scheduled_run_does_not_check_cash(self):
        with mock.patch.object(ob, "write_need_json", return_value="ok"), \
                mock.patch.object(ob, "cash_alarm_check") as chk, \
                mock.patch.object(ob, "cash_alarm_send_pending") as snd:
            ob.scheduled_run(self.at(14, 9, 5))
            ob.scheduled_run(self.at(14, 16, 30))
        chk.assert_not_called()
        snd.assert_not_called()

if __name__ == "__main__":
    unittest.main()
