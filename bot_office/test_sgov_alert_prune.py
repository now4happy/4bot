# SGOV 알림 거짓 만료 요약 재현·고침 시험 (v2.2.3 2026-12-13, A1)
# 증상: 12-08 매수·체결 알림을 이미 보냈는데, 주말(새 알림 쓰기 없음) 동안 4번 쪽 알림 파일 정리(3일, 쓸 때만 돎)가 안 돌고
#       비서봇 표시 정리(4일)가 먼저 돌아 표시만 지워짐 → 남은 알림 파일이 "24시간 넘게 못 갔어요" 요약으로 다시 나감.
# 실서버·네트워크·텔레그램 없이 가짜 bridge 폴더(임시 폴더)와 가짜 텔레그램으로만 돈다. 시각은 가짜 시계(파일 mtime 도 그 시각으로 맞춤).
# 4번 쪽 알림 쓰기는 실제 meritz_dca_bot/bridge.py 의 write_alert 를 그대로 부른다 (import 만, 수정 없음).
# 실행: cd bot_office && python3 -I -m unittest test_sgov_alert_prune -v
import importlib.util, json, os, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import office_sgov as osg  # noqa: E402

_spec = importlib.util.spec_from_file_location("mdca_bridge_for_test", os.path.join(HERE, "..", "meritz_dca_bot", "bridge.py"))
BR = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(BR)

KST = timezone(timedelta(hours=9))


def kst(y, mo, d, h, mi, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=KST).timestamp()


class _TG:
    def __init__(self):
        self.sent, self.ok = [], True

    def send(self, text, *a, **k):
        if not self.ok:
            return None
        self.sent.append(text)
        return {"message_id": len(self.sent)}

    def summaries(self):
        return [t for t in self.sent if "넘게 못 갔어요" in t]


class _World:
    """가짜 bridge 폴더 + 가짜 시계. 새로 생긴 파일의 mtime 을 그때의 가짜 시각으로 맞춤 (정리 판단이 mtime 기준이라)."""

    def __init__(self, base):
        self.base = Path(base)
        self.tg = _TG()
        self.known = set()
        osg._PRUNE["ts"] = 0.0
        BR._ALERT_PRUNE["ts"] = 0.0

    def _stamp(self, now):
        for sub in ("alerts", "alerts_sent"):
            d = self.base / sub
            if not d.is_dir():
                continue
            for p in d.iterdir():
                if p not in self.known:
                    os.utime(p, (now, now))
                    self.known.add(p)
        self.known = {p for p in self.known if p.exists()}

    def write(self, kind, day, text, now):
        aid, _ = BR.write_alert(str(self.base), kind, day, text, now=now)
        self._stamp(now)
        return aid

    def tick(self, now):
        with mock.patch.object(osg, "BRIDGE", self.base):
            osg.alerts_pass(self.tg, now=now)
        self._stamp(now)

    def run(self, t0, t1, step=600):
        t = t0
        while t <= t1:
            self.tick(t)
            t += step


def _trading_night(w, y, mo, d, sec=56):
    """그날 23:30 KST 쯤 매수·체결 알림 1쌍 쓰고 바로 비서봇 tick (실제 흐름: 당일 23:30 sent)"""
    t = kst(y, mo, d, 23, 30, sec)
    day = f"{y}-{mo:02d}-{d:02d}"
    a = w.write("buy", day, f"SGOV 매수 {day}", t)
    b = w.write("fill", day, f"SGOV 체결 {day}", t + 1)
    w.tick(t + 5)
    return a, b


class SgovAlertPruneTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.w = _World(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_weekend_gap_no_false_expired_summary(self):
        """12-08~12-11 매수·체결 쌍 정상 발송 → 주말(12-12·12-13) 쓰기 없음 → 12-14 밤 다시 쓰기. 거짓 요약 0번이어야 함"""
        w = self.w
        pairs = [_trading_night(w, 2026, 12, 8, 56)]
        for d in (9, 10):
            pairs.append(_trading_night(w, 2026, 12, d, 56))
        pairs.append(_trading_night(w, 2026, 12, 11, 50))   # 12-08 알림 나이가 3일에 약간 못 미침 → 이 쓰기 정리에서 안 지워짐
        self.assertEqual(len(w.tg.sent), 8)
        self.assertEqual(w.tg.summaries(), [])
        # 12-08 알림 파일이 실제로 남아 있는지 (재현 조건)
        self.assertTrue((w.base / "alerts" / f"alert_{pairs[0][0]}.json").exists())
        # 주말: 새 알림 쓰기 없음, 비서봇은 10분마다 tick (표시 정리는 시간당 1번)
        w.run(kst(2026, 12, 11, 23, 40), kst(2026, 12, 14, 23, 20))
        self.assertEqual(w.tg.summaries(), [], "이미 보낸 알림이 거짓 만료 요약으로 다시 나감")
        # 12-14 밤 다시 쓰기 → 4번 쪽 정리가 돌아 3일 넘은 알림 파일 지움 → 그 뒤 표시도 정리돼도 요약 없음
        _trading_night(w, 2026, 12, 14, 56)
        w.run(kst(2026, 12, 14, 23, 40), kst(2026, 12, 20, 0, 0))
        self.assertEqual(w.tg.summaries(), [])
        self.assertEqual(len(w.tg.sent), 10)
        # 알림 파일이 없어진 쌍의 표시는 4일 뒤 정리됨 (표시가 쌓이지 않음)
        for a, b in pairs:
            for aid in (a, b):
                self.assertFalse((w.base / "alerts" / f"alert_{aid}.json").exists())
                self.assertFalse((w.base / "alerts_sent" / f"sent_{aid}.json").exists())

    def test_long_holiday_gap_no_false_expired_summary(self):
        """연휴처럼 새 알림 쓰기가 9일 없어도 거짓 요약 0번"""
        w = self.w
        a, b = _trading_night(w, 2026, 12, 8, 56)
        w.run(kst(2026, 12, 8, 23, 40), kst(2026, 12, 17, 23, 0))
        self.assertEqual(w.tg.summaries(), [])
        # 알림 파일이 남아 있는 동안 표시도 남아 있음
        self.assertTrue((w.base / "alerts_sent" / f"sent_{a}.json").exists())

    def test_really_stale_alert_summary_once_and_never_repeated(self):
        """진짜로 24시간 넘게 못 간 알림: 요약 1번만, 표시 4일이 지나도(알림 파일이 남아 있어도) 다시 안 감"""
        w = self.w
        w.tg.ok = False
        t = kst(2026, 12, 8, 23, 30, 56)
        w.write("buy", "2026-12-08", "SGOV 매수 못 감", t)
        w.run(t + 5, t + 86400 + 60)             # 하루 넘게 텔레그램 실패
        self.assertEqual(w.tg.sent, [])
        w.tg.ok = True
        w.run(t + 86400 + 600, kst(2026, 12, 20, 0, 0))   # 주말·연휴처럼 쓰기 없음 → 알림 파일 계속 남음
        self.assertEqual(len(w.tg.summaries()), 1)
        self.assertEqual(len(w.tg.sent), 1)
        self.assertIn("2026-12-08 23:30:56", w.tg.summaries()[0])

    def test_prune_still_removes_marks_without_alert_file(self):
        """대응 알림 파일이 없는 표시는 예전처럼 4일 뒤 정리"""
        w = self.w
        d = w.base / "alerts_sent"
        d.mkdir(parents=True)
        old, kept = "1" * 32, "2" * 32
        now = kst(2026, 12, 13, 0, 11)
        for aid in (old, kept):
            (d / f"sent_{aid}.json").write_text(json.dumps({"id": aid, "status": "sent"}), encoding="utf-8")
            os.utime(d / f"sent_{aid}.json", (now - 5 * 86400, now - 5 * 86400))
        (w.base / "alerts").mkdir()
        (w.base / "alerts" / f"alert_{kept}.json").write_text("{}", encoding="utf-8")
        with mock.patch.object(osg, "BRIDGE", w.base):
            n = osg._prune_marks(now)
        self.assertEqual(n, 1)
        self.assertFalse((d / f"sent_{old}.json").exists())
        self.assertTrue((d / f"sent_{kept}.json").exists())


if __name__ == "__main__":
    unittest.main()
