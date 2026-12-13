# SGOV 휴일 정기 상황판 쉬기 재현·회귀 시험 (v2.2.5 2026-12-13, A1)
# 증상: 2026-12-13(일) 09:00 KST 에 [SGOV 레이더] 상황판이 자동으로 옴 → "휴일에는 메시지 안 오게".
# 고침: office_secretary.maybe_daily_chart 만 휴일에 쉼 (daily_chart_day_off). 수동 상황판·SGOV 알림은 그대로.
# 실서버·네트워크·텔레그램 없이 가짜 텔레그램·임시 bridge 폴더·임시 상태 파일로만 돈다. 시각은 인자로 넣는 가짜 시각.
# 4번 쪽 알림 쓰기는 실제 meritz_dca_bot/bridge.py 의 write_alert 를 그대로 부른다 (import 만, 수정 없음).
# 실행: cd bot_office && python3 -I -m unittest test_sgov_holiday_chart -v
import importlib.util, io, os, sys, tempfile, unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import office_secretary as sec  # noqa: E402
import office_sgov as osg       # noqa: E402
import office_briefing as ob    # noqa: E402

_spec = importlib.util.spec_from_file_location("mdca_bridge_for_holiday_test", os.path.join(HERE, "..", "meritz_dca_bot", "bridge.py"))
BR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(BR)

KST = ZoneInfo("Asia/Seoul")


def kst(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=KST)


class _TG:
    def __init__(self):
        self.sent = []

    def send(self, text, *a, **k):
        self.sent.append(text)
        return {"message_id": len(self.sent)}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.tg = _TG()
        self.st = {}
        self._p = [mock.patch.object(sec, "STATE", self.base / "secretary.json"),
                   mock.patch.object(osg, "BRIDGE", self.base / "bridge")]
        for p in self._p:
            p.start()
        osg._PRUNE["ts"] = 0.0
        BR._ALERT_PRUNE["ts"] = 0.0

    def tearDown(self):
        for p in self._p:
            p.stop()
        self.tmp.cleanup()

    def daily(self, when):
        out = io.StringIO()
        with redirect_stdout(out):
            r = sec.maybe_daily_chart(self.tg, self.st, when)
        return r, out.getvalue()

    def charts(self):
        return [t for t in self.tg.sent if "SGOV 레이더" in t]


class DailyChartHoliday(_Base):
    def test_sunday_0900_not_sent(self):
        """재현: 2026-12-13(일) 09:00 KST — 고치기 전에는 보냈음"""
        r, log = self.daily(kst(2026, 12, 13))
        self.assertFalse(r)
        self.assertEqual(self.charts(), [])
        self.assertNotIn("chart_sent_date", self.st)
        self.assertIn("주말", log)

    def test_saturday_0900_not_sent(self):
        r, _ = self.daily(kst(2026, 12, 12))
        self.assertFalse(r)
        self.assertEqual(self.charts(), [])

    def test_monday_0900_sent(self):
        """월요일 09:00 KST (미국 동부는 일요일 저녁) → 보냄"""
        r, _ = self.daily(kst(2026, 12, 14))
        self.assertTrue(r)
        self.assertEqual(len(self.charts()), 1)
        self.assertEqual(self.st.get("chart_sent_date"), "2026-12-14")
        r2, _ = self.daily(kst(2026, 12, 14, 9, 10))   # 같은 날 두 번 안 보냄 (기존 동작 유지)
        self.assertFalse(r2)
        self.assertEqual(len(self.charts()), 1)

    def test_weekdays_sent(self):
        for d in (15, 16, 17, 18):   # 2026-12-15(화)~18(금) 평일 거래일
            self.daily(kst(2026, 12, d))
        self.assertEqual(len(self.charts()), 4)

    def test_us_holiday_morning_not_sent(self):
        """한국 날짜가 미국 휴장일 (그날 밤 미국장 없음): 2026-01-19 MLK(월), 2026-12-25(금)"""
        for when in (kst(2026, 1, 19), kst(2026, 12, 25)):
            r, log = self.daily(when)
            self.assertFalse(r, when)
            self.assertIn("오늘 밤 미국장 없음", log)
        self.assertEqual(self.charts(), [])

    def test_morning_after_us_holiday_not_sent(self):
        """미국 휴장일 다음 아침 (09:00 KST = 미국 동부 휴장일 저녁, 지난밤 미국장 없음): 추수감사절 다음 금요일, MLK 다음 화요일"""
        for when in (kst(2026, 11, 27), kst(2026, 1, 20)):
            r, log = self.daily(when)
            self.assertFalse(r, when)
            self.assertIn("지난밤 미국장 없음", log)
        self.assertEqual(self.charts(), [])

    def test_summer_time_morning_after_holiday_not_sent(self):
        """미국 서머타임 중 (09:00 KST = 미국 동부 전날 20:00): 메모리얼데이 2026-05-25(월) 다음 화요일 아침 쉼, 수요일 아침 보냄"""
        r, _ = self.daily(kst(2026, 5, 26))
        self.assertFalse(r)
        r, _ = self.daily(kst(2026, 5, 27))
        self.assertTrue(r)
        self.assertEqual(len(self.charts()), 1)

    def test_monday_after_friday_holiday_sent(self):
        """금요일 휴장(2026-07-03 독립기념일 대체) 뒤 월요일 07-06 09:00 KST → 보냄 (미국 동부 일요일 저녁은 주말이라 막지 않음)"""
        r, _ = self.daily(kst(2026, 7, 3))
        self.assertFalse(r)
        r, _ = self.daily(kst(2026, 7, 6))
        self.assertTrue(r)

    def test_early_close_is_open(self):
        """조기 마감일은 장 열린 날 (표에 없음): 2026-12-24(목) 아침 보냄, 2026-11-27(금, 조기 마감) 다음 월요일 11-30 아침 보냄"""
        self.assertTrue(ob.is_trading_day(kst(2026, 12, 24).date()))
        self.assertTrue(ob.is_trading_day(kst(2026, 11, 27).date()))
        r, _ = self.daily(kst(2026, 12, 24))
        self.assertTrue(r)
        r, _ = self.daily(kst(2026, 11, 30))
        self.assertTrue(r)
        self.assertEqual(len(self.charts()), 2)

    def test_skip_logs_once_and_keeps_window(self):
        """쉬는 날은 chart_sent_date 를 안 바꾸고, 로그는 하루 한 번"""
        _, log1 = self.daily(kst(2026, 12, 13, 9, 0))
        _, log2 = self.daily(kst(2026, 12, 13, 9, 5))
        self.assertIn("일일 상황판 쉼", log1)
        self.assertEqual(log2, "")
        self.assertEqual(self.st.get("chart_skip_date"), "2026-12-13")
        self.assertNotIn("chart_sent_date", self.st)

    def test_outside_window_unchanged(self):
        r, _ = self.daily(kst(2026, 12, 14, 9, 30))
        self.assertFalse(r)
        r, _ = self.daily(kst(2026, 12, 14, 8, 59))
        self.assertFalse(r)
        self.assertEqual(self.charts(), [])

    def test_year_not_in_table_weekends_only(self):
        """표에 없는 연도(2029): 기존 관례대로 주말만 거름. 평일은 보내고 '휴장일 표 갱신 필요' 로그"""
        self.assertFalse(ob.calendar_known(kst(2029, 1, 1).date()))
        r, _ = self.daily(kst(2029, 1, 6))    # 토
        self.assertFalse(r)
        r, log = self.daily(kst(2029, 1, 1))  # 월 (실제로는 새해 휴장일이지만 표에 없음 → 보냄)
        self.assertTrue(r)
        self.assertIn("휴장일 표 갱신 필요", log)

    def test_calendar_import_failed_weekends_only(self):
        """휴장일 표를 못 불러온 경우: 주말만 거르고 평일은 보냄"""
        with mock.patch.object(sec, "_uscal", None):
            self.assertEqual(sec.daily_chart_day_off(kst(2026, 12, 13)), (True, "주말"))
            self.assertEqual(sec.daily_chart_day_off(kst(2026, 12, 25)), (False, ""))

    def test_reuses_existing_table(self):
        """표를 복제하지 않고 office_briefing 의 표를 씀 (fanding_trade 표와도 같음)"""
        self.assertIs(sec._uscal, ob)
        self.assertFalse(hasattr(sec, "US_CLOSED"))
        src = Path(HERE, "fanding_trade.py").read_text(encoding="utf-8")
        for y, days in ob.US_CLOSED.items():
            self.assertIn(f'{y}: "{days}"', src)


class ManualAndAlertsOnHoliday(_Base):
    def test_manual_chart_on_sunday(self):
        """수동 상황판 버튼은 휴일에도 응답 (날짜 검사 없음)"""
        sec.handle_message(self.tg, self.st, {"text": "📈 상황판"})
        self.assertEqual(len(self.charts()), 1)

    def test_abnormal_alerts_on_sunday(self):
        """이상 알림(주문 실패·잔고 불일치)은 휴일에도 보냄 — alerts_pass 는 날짜를 보지 않음"""
        now = kst(2026, 12, 13, 9, 1).timestamp()
        bridge = str(self.base / "bridge")
        BR.write_alert(bridge, "order_failed", "2026-12-12", "⚠️ [SGOV 1회차 주문 안 됨]\n• 시험", now=now - 60)
        BR.write_alert(bridge, "ledger_mismatch", "2026-12-12", "⛔ [SGOV 오늘 주문 안 함]\n• 시험", now=now - 30)
        n = osg.alerts_pass(self.tg, now)
        self.assertEqual(n, 2)
        self.assertTrue(any("주문 안 됨" in t for t in self.tg.sent))
        self.assertTrue(any("오늘 주문 안 함" in t for t in self.tg.sent))

    def test_expired_summary_on_sunday(self):
        """24시간 넘게 못 간 알림 요약도 휴일에 보냄"""
        now = kst(2026, 12, 13, 9, 1).timestamp()
        BR.write_alert(str(self.base / "bridge"), "fill", "2026-12-10", "체결 시험", now=now - 2 * 86400)
        osg.alerts_pass(self.tg, now)
        self.assertTrue(any("넘게 못 갔어요" in t for t in self.tg.sent))

    def test_tick_on_sunday_still_runs_alerts(self):
        """main 루프의 tick → alerts_pass 경로도 날짜 검사 없음"""
        now = kst(2026, 12, 13, 9, 1).timestamp()
        BR.write_alert(str(self.base / "bridge"), "order_failed", "2026-12-12", "주문 실패 시험", now=now - 10)
        osg.tick(self.tg, self.st, now)
        self.assertTrue(any("주문 실패 시험" in t for t in self.tg.sent))


if __name__ == "__main__":
    unittest.main()
