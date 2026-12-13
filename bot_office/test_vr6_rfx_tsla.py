# VR6 자동환전·역자동환전 계산에 같은 계좌(메리츠 2번) TSLA v29 필요 달러 포함 — 시험 (v2.2.4 2026-12-13)
# 방: 테슬라 v29 백테스트·메리츠 페이퍼 방
# 실서버·실계좌·네트워크·텔레그램 없이 가짜 폴더(R·HOME 바꿔치기)와 가짜 클라이언트로만 돈다. 숫자는 전부 자리표시자.
# 실행: cd bot_office && python3 -I -m unittest test_vr6_rfx_tsla -v
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fanding_vr6 as fv          # noqa: E402
import fanding_trade as ft        # noqa: E402

NOW = datetime(2026, 12, 14, 10, 0, tzinfo=fv.KST)       # 월요일 10:00 KST (우대 시간 안)
CYCLE = "2026-12-14"


class FakeClient:
    def __init__(self, est, cash=None):
        self.est, self.cash = est, cash if cash is not None else est

    def usd_estimated(self):
        return self.est

    def usd_cash(self):
        return self.cash


class FakeTg:
    def __init__(self):
        self.sent = []

    def send(self, text, *a, **k):
        self.sent.append(text)


class _Root:
    """가짜 서버 루트: etc/meritz-tsla/config.json, var/lib/meritz-tsla/data/ledger.json, VR6 상태·키 자리"""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "etc/meritz-tsla").mkdir(parents=True)
        (self.root / "etc/bot-office").mkdir(parents=True)
        (self.root / "etc/bot-office/meritz_vr6.json").write_text("{}", encoding="utf-8")   # 자리만 (내용 안 읽음)
        self.data = self.root / "var/lib/meritz-tsla/data"
        self.data.mkdir(parents=True)
        self.home = self.root / "var/lib/bot-office/fanding"
        self.home.mkdir(parents=True)

    def config(self, **kw):
        cfg = {"mode": "live", "initial_seed_usd": 1000.0, "state_dir": "/var/lib/meritz-tsla/data"}
        cfg.update(kw)
        (self.root / "etc/meritz-tsla/config.json").write_text(json.dumps(cfg), encoding="utf-8")

    def ledger(self, cash, seed=1000.0, raw=None):
        text = raw if raw is not None else json.dumps({"engine": {"cash": cash, "initial_seed": seed}})
        (self.data / "ledger.json").write_text(text, encoding="utf-8")

    def vr6_state(self, **kw):
        st = {"auto_rfx": {"on": True, "at": "2026-12-01T00:00:00+09:00"},
              "auto_fx": {"on": True, "at": "2026-12-01T00:00:00+09:00"}}
        st.update(kw)
        (self.home / "vr6.json").write_text(json.dumps(st), encoding="utf-8")

    def patches(self):
        return [mock.patch.object(fv, "R", self.root),
                mock.patch.object(fv, "HOME", self.home),
                mock.patch.object(fv, "STATE", self.home / "vr6.json"),
                mock.patch.object(fv, "LOCKF", self.home / ".vr6.lock"),
                mock.patch.object(fv, "KEYS_VR6", self.root / "etc/bot-office/meritz_vr6.json"),
                mock.patch.object(fv, "replay", lambda *a, **k: None)]

    def close(self):
        self._tmp.cleanup()


class Base(unittest.TestCase):
    def setUp(self):
        self.r = _Root()
        for p in self.r.patches():
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.r.close)


# ---------------------------------------------------------- TSLA 필요 달러 읽기
class TslaNeedTest(Base):
    def test_no_ledger_is_full_seed(self):
        self.r.config()
        self.assertEqual(fv.tsla_need_usd(), Decimal("1000.0"))

    def test_ledger_cash(self):
        self.r.config()
        self.r.ledger(cash=400.0)
        self.assertEqual(fv.tsla_need_usd(), Decimal("400.0"))

    def test_pending_seed_applied(self):
        self.r.config(pending_seed_usd=1500.0)
        self.r.ledger(cash=400.0, seed=1000.0)
        self.assertEqual(fv.tsla_need_usd(), Decimal("900.0"))

    def test_paper_mode_is_zero(self):
        self.r.config(mode="paper")
        self.r.ledger(cash=400.0)
        self.assertEqual(fv.tsla_need_usd(), Decimal(0))

    def test_missing_config_is_none(self):
        self.assertIsNone(fv.tsla_need_usd())

    def test_broken_ledger_is_none(self):
        self.r.config()
        self.r.ledger(cash=None, raw="{not json")
        self.assertIsNone(fv.tsla_need_usd())

    def test_bad_seed_is_none(self):
        self.r.config(initial_seed_usd="abc")
        self.assertIsNone(fv.tsla_need_usd())


# ---------------------------------------------------------- rfx_amount (fanding_trade, P 와 같이 씀)
class RfxAmountTest(unittest.TestCase):
    def test_p_unchanged(self):                       # extra_keep 안 주면 예전과 같음
        self.assertEqual(ft.rfx_amount(3000, 500), Decimal(2000))
        self.assertEqual(ft.rfx_amount(3000, 2500), Decimal(500))
        self.assertIsNone(ft.rfx_amount(1050, 0))

    def test_extra_keep_added(self):
        # 남길 돈 = max(1000, 500) + 1200 = 2200 → 3000 − 2200 = 800
        self.assertEqual(ft.rfx_amount(3000, 500, extra_keep=Decimal(1200)), Decimal(800))
        # 남길 돈 = max(1000, 1500) + 700 = 2200 → 2555 − 2200 = 355 → $10 내림 350
        self.assertEqual(ft.rfx_amount(2555, 1500, extra_keep=700), Decimal(350))

    def test_extra_keep_takes_everything(self):
        self.assertIsNone(ft.rfx_amount(3000, 500, extra_keep=2000))

    def test_extra_keep_none_or_negative_is_none(self):
        self.assertIsNone(ft.rfx_amount(3000, 500, extra_keep=None))
        self.assertIsNone(ft.rfx_amount(3000, 500, extra_keep=-1))


# ---------------------------------------------------------- 역자동환전 tick
class AutoRfxTickTest(Base):
    def run_tick(self, est, need=Decimal(500)):
        calls = []

        def fake_exec(m, amount, direction="1", before_exchange=None):
            calls.append((amount, direction))
            return "stop", {"why": "시험 — 실행 안 함"}

        tg = FakeTg()
        with mock.patch.object(fv, "rfx_cycle", lambda st, now=None: (CYCLE, need)), \
                mock.patch.object(fv, "client", lambda: FakeClient(est)), \
                mock.patch.object(ft, "auto_fx_execute", fake_exec):
            fv.auto_rfx_tick(tg, NOW)
        return calls, tg

    def test_includes_tsla_ledger_cash(self):
        self.r.config()
        self.r.ledger(cash=1200.0)
        self.r.vr6_state()
        calls, tg = self.run_tick(est=3000)
        self.assertEqual(calls, [(Decimal(800), "2")])          # 3000 − (1000 + 1200)
        self.assertIn("TSLA $1,200.00 포함", tg.sent[0])

    def test_no_ledger_keeps_full_seed(self):
        self.r.config(initial_seed_usd=1500.0)
        self.r.vr6_state()
        calls, _ = self.run_tick(est=3000)
        self.assertEqual(calls, [(Decimal(500), "2")])          # 3000 − (1000 + 1500)

    def test_tsla_unreadable_skips(self):
        self.r.vr6_state()                                       # 설정 파일 없음
        calls, tg = self.run_tick(est=3000)
        self.assertEqual(calls, [])
        self.assertEqual(tg.sent, [])
        self.assertNotIn(CYCLE, json.loads((self.r.home / "vr6.json").read_text()).get("auto_rfx_done") or {})

    def test_paper_mode_counts_zero(self):
        self.r.config(mode="paper")
        self.r.ledger(cash=1200.0)
        self.r.vr6_state()
        calls, _ = self.run_tick(est=3000)
        self.assertEqual(calls, [(Decimal(2000), "2")])         # 3000 − max(1000, 500)

    def test_tsla_takes_all_no_exchange(self):
        self.r.config()
        self.r.ledger(cash=2000.0)
        self.r.vr6_state()
        calls, _ = self.run_tick(est=3000)
        self.assertEqual(calls, [])


# ---------------------------------------------------------- 정방향 자동환전 부족 계산
class AutoFxCoreTest(Base):
    def core(self, est, need=Decimal(500)):
        calls = []

        def fake_exec(m, amount, direction="1", before_exchange=None):
            calls.append(amount)
            return "stop", {"why": "시험 — 실행 안 함"}

        with mock.patch.object(fv, "_fx_need", lambda pl: need), \
                mock.patch.object(fv, "client", lambda: FakeClient(est)), \
                mock.patch.object(ft, "auto_fx_execute", fake_exec):
            r = fv.auto_fx_core(CYCLE, {"cycle": CYCLE}, NOW)
        return r, calls

    def test_tsla_dollars_not_counted_as_vr6(self):
        self.r.config()
        self.r.ledger(cash=1200.0)
        # 예전: 500 − 1500 < 0 → 환전 안 함. 지금: 500 + 1200 − 1500 = 200 → $200
        r, calls = self.core(est=1500)
        self.assertEqual(calls, [Decimal(200)])
        self.assertIn("TSLA $1,200.00 포함", r["lines"][0])

    def test_no_gap_with_tsla(self):
        self.r.config()
        self.r.ledger(cash=1200.0)
        r, calls = self.core(est=2000)
        self.assertEqual((r["result"], calls), ("no_gap", []))

    def test_paper_mode_same_as_before(self):
        self.r.config(mode="paper")
        r, calls = self.core(est=1500)
        self.assertEqual((r["result"], calls), ("no_gap", []))

    def test_tsla_unreadable_stops(self):
        r, calls = self.core(est=100)                            # 설정 없음
        self.assertEqual((r["result"], calls), ("unknown", []))
        self.assertIn("TSLA", r["lines"][0])

    def test_outside_hours_line_counts_tsla(self):
        self.r.config()
        self.r.ledger(cash=1200.0)
        sat = datetime(2026, 12, 12, 10, 0, tzinfo=fv.KST)
        with mock.patch.object(fv, "_fx_need", lambda pl: Decimal(500)):
            r = fv.auto_fx_core(CYCLE, {"cycle": CYCLE, "account": {"usd_est": 1500}}, sat)
        self.assertEqual(r["result"], "outside_hours")
        self.assertTrue(r["lines"])                              # 500 + 1200 > 1500 → 안내 줄


if __name__ == "__main__":
    unittest.main()
