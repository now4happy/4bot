# FILE: meritz_dca_bot/test_sgov_service.py (MERITZ_DCA v1.4.9)
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent / "bot_office"))
import main as app
import office_briefing as briefing
import bot_updater as updater


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = Mock()
        self.cfg = {"is_master_active": True, "stocks": {"NVDA": {"enabled": False}}}
        for p in (patch.dict(app.RUN, dry=False, gate=[], sgov_only=True),
                  patch.dict(app.SETTINGS, {}, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.stub(app, "RL").once.return_value = False
        self.stub(app.DcaConfigManager, "load").return_value = self.cfg
        self.market = self.stub(app, "us_market_open")
        self.market.return_value = True
        self.fills = self.stub(app, "sync_fills")
        self.step = self.stub(app.SG, "sgov_step")
        self.step.return_value = {}
        self.order = self.stub(app, "_order")
        self.registration = self.stub(app, "sync_holdings_from_meritz")
        self.stock = self.stub(app, "ensure_cycle_fields")
        self.n7 = self.stub(app, "n7_market_multipliers")

    def stub(self, obj, name):
        p = patch.object(obj, name)
        self.addCleanup(p.stop)
        return p.start()

    async def test_start(self):
        self.stub(app, "refresh_settings").return_value = {"state_dir": "."}
        self.stub(app, "make_client").return_value = self.client, []
        self.stub(app.signal, "signal")
        forbidden = [self.stub(app, k) for k in
                     ("polling_loop", "build_panel_view", "send_panel", "load_telegram")]
        scheduler = self.stub(app, "scheduler_loop")
        bridge = self.stub(app, "bridge_loop")
        await app.run_service(sgov_only=True)
        scheduler.assert_awaited_once_with(self.client)
        bridge.assert_awaited_once_with(self.client)
        for fn in forbidden:
            fn.assert_not_called()

    async def test_scheduler_tick(self):
        app.SETTINGS["enabled"] = app.RUN["key_ok"] = True
        now = app.datetime(2026, 12, 14, 11, tzinfo=app.EST_TZ)
        self.stub(app, "datetime").now.return_value = now
        for name in ("refresh_settings", "_hub_beat", "maybe_table_range_notice"):
            self.stub(app, name)
        fx = self.stub(app, "maybe_auto_fx")
        rfx = self.stub(app, "maybe_auto_rfx")
        daily = self.stub(app.SG, "sgov_daily_refresh")
        missed = self.stub(app, "check_missed_trades_alert")
        with patch.dict(app.runtime_info), patch.object(app.asyncio, "sleep", side_effect=StopAsyncIteration):
            with self.assertRaises(StopAsyncIteration):
                await app.scheduler_loop(self.client)
        for fn in (fx, rfx, daily):
            fn.assert_awaited_once_with(self.client)
        self.step.assert_awaited_once()
        app._hub_beat.assert_called_once_with("5번 SGOV")
        missed.assert_not_called()
        self.registration.assert_not_called()

    async def test_sgov_table_range_notice(self):
        self.stub(app, "table_range_notices").return_value = [
            ("us", "미국 휴장일 표", "2027-01-01", "2026-12-25")]
        panel = self.stub(app, "send_panel")
        alert = self.stub(app, "_hub_alert")
        with tempfile.TemporaryDirectory() as state, patch.object(app, "_NOTICED_RANGE", set()):
            app.SETTINGS["state_dir"] = state
            await app.maybe_table_range_notice()
            alert.assert_called_once()
            self.assertEqual(alert.call_args.args[:2], ("5번 SGOV", "info"))
            self.assertIn("us_2027-01-01", app._NOTICED_RANGE)
            self.assertTrue(app._table_notice_path("us", "2027-01-01").is_file())
            await app.maybe_table_range_notice()
            app._NOTICED_RANGE.clear()  # 재시작 후에는 파일만으로 중복 방지
            await app.maybe_table_range_notice()
            alert.assert_called_once()
            panel.assert_not_called()
            app.RL.err.assert_not_called()

    async def test_sgov_gate_alert(self):
        app.RUN["gate"] = ["blocked"]
        app.RL.once.side_effect = [True, False]
        panel = self.stub(app, "send_panel")
        alert = self.stub(app, "_hub_alert")
        await app.execute_us_step(self.client)
        await app.execute_us_step(self.client)
        panel.assert_not_called()
        alert.assert_called_once()
        self.assertEqual(alert.call_args.args[:2], ("5번 SGOV", "critical"))
        self.step.assert_not_called()
        self.order.assert_not_called()

    async def test_legacy_gate_panel(self):
        app.RUN.update(sgov_only=False, gate=["blocked"])
        app.RL.once.return_value = True
        panel = self.stub(app, "send_panel")
        alert = self.stub(app, "_hub_alert")
        await app.execute_us_step(self.client)
        self.assertEqual(app.hub_name(), "6번 메리츠 적립")
        panel.assert_called_once()
        alert.assert_not_called()

    async def test_closed_guards(self):
        for gate, master, market in ((["blocked"], True, True), ([], False, True), ([], True, False)):
            app.RUN["gate"] = gate
            self.cfg["is_master_active"] = master
            self.market.return_value = market
            await app.execute_us_step(self.client)
        for fn in (self.step, self.order, self.fills, self.registration):
            fn.assert_not_called()

    async def test_open(self):
        calls = Mock()
        calls.attach_mock(self.fills, "fills")
        calls.attach_mock(self.step, "step")
        await app.execute_us_step(self.client)
        self.assertEqual([c[0] for c in calls.mock_calls], ["fills", "step", "fills"])
        self.step.assert_awaited_once()
        for fn in (self.stock, self.registration, self.n7, self.order):
            fn.assert_not_called()

    async def test_fx(self):
        self.stub(app.SG, "sgov_fx_need").return_value = 1
        for stocks in ({}, self.cfg["stocks"], {"NVDA": {"enabled": True}}):
            self.assertEqual(await app.dca_fx_plan(self.client, {"stocks": stocks}), 1)
        self.n7.assert_not_called()
        self.client.get_reference_price.assert_not_called()

    async def test_snapshot(self):
        self.stub(app.SG, "sgov_fx_need").side_effect = [0, 1]
        self.stub(app, "is_trading_day").return_value = False
        self.stub(app, "_next_trading_day").return_value = app.datetime.now().date()
        self.client.api.usd_estimated.return_value = 0
        snap = await app.build_bridge_snapshot(self.client)
        self.assertEqual((snap["need_total"], snap["need_sgov"], snap["need_stock"]), (1, 1, 0))

    async def test_bridge(self):
        preview = self.stub(app, "fx_confirm_info")
        preview.return_value = (0, 0, None)
        run = self.stub(app, "run_fx_from_confirm")
        run.return_value = "dry_run"
        toggle = self.stub(app, "sgov_menu_action")
        toggle.return_value = "ok"
        self.cfg["sgov"] = {"enabled": False}
        kinds = ["snapshot", "fx_preview", "fx_run", "sgov_enable"]
        self.stub(app.BR, "pending_requests").return_value = [
            (k, {"type": k, "args": {"on": True}}, None, None) for k in kinds]
        write = self.stub(app.BR, "write_result")
        self.assertEqual(await app.bridge_pass(self.client), len(kinds))
        self.assertEqual([c.args[3] for c in write.call_args_list], ["processing", "ok"] * len(kinds))
        preview.assert_awaited_once_with(self.client)
        run.assert_awaited_once_with(self.client)
        toggle.assert_awaited_once_with("sgov_toggle")

    async def test_fx_preview_scope(self):
        self.stub(app, "fx_confirm_info").return_value = (1, 0, 1)
        for only, scope in ((True, "SGOV분"), (False, "적립 + SGOV 합산분")):
            with self.subTest(sgov_only=only):
                app.RUN["sgov_only"] = only
                status, message, _ = await app.bridge_handle({"type": "fx_preview"}, self.client)
                self.assertEqual(status, "ok")
                self.assertTrue(message.splitlines()[0].endswith(" · " + scope))

    def test_briefing(self):
        load = self.stub(briefing, "load")
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                self.cfg["stocks"]["NVDA"]["enabled"] = enabled
                load.side_effect = [{"enabled": True}, self.cfg]
                self.assertEqual(briefing._meritz_dca_need_detail(), (0.0, []))
                load.assert_not_called()


class DeploymentTests(unittest.TestCase):
    def test_lock(self):
        async def running(**kwargs):
            for only in (True, False):
                self.assertEqual(app.start_service(sgov_only=only), 75)

        with tempfile.TemporaryDirectory() as state, patch.object(app, "load_settings", return_value={"state_dir": state}), patch.object(app, "run_service", running):
            self.assertEqual(app.start_service(sgov_only=True), 0)
            self.assertEqual(app.start_service(), 0)

    def test_updater(self):
        unit = "meritz_sgov.service"
        with patch.object(updater, "sh") as sh:
            self.assertFalse(updater.restart_service("meritz_dca.service", True))
            sh.assert_not_called()
        with patch.object(updater, "targets", return_value={unit: str(HERE)}), patch.object(updater, "REPO", str(HERE.parent)):
            files = ["meritz_dca_bot/" + f for f in ("sgov_service.py", "test_sgov_service.py", "systemd/meritz_sgov.service")]
            self.assertEqual(updater.classify(files), ({unit: files[:1]}, []))
        self.assertIn((updater.NAMES[unit], unit), briefing.UNITS)


class GateTextTests(unittest.TestCase):
    def test_a_pass_b_fail(self):
        gi = {"rate": 1353.75, "avg": 1404.74, "jump": 2.50, "jump_basis": "meritz"}
        g = app.SG.eval_gates(gi, 1.5)
        a, b = app.SG._gate_txt(gi, g, 1.5, 36)
        self.assertEqual(a, "(a) ✅ 통과 — 적용환율 1353.75 < 36개월 평균 1404.74")
        self.assertEqual(b, "(b) ⛔ 걸림 — 7일 전 대비 +2.50% (기준 1.5% 이상, meritz)")

    def test_both_pass(self):
        gi = {"rate": 1342.60, "avg": 1403.07, "jump": 0.65, "jump_basis": "meritz"}
        g = app.SG.eval_gates(gi, 1.5)
        a, b = app.SG._gate_txt(gi, g, 1.5, 36)
        self.assertIn("(a) ✅ 통과", a)
        self.assertIn("(b) ✅ 통과", b)
        self.assertIn("기준 1.5% 미만", b)

    def test_missing_data_is_fail(self):
        gi = {"rate": None, "avg": None, "jump": None, "jump_basis": None, "avg_why": "history_stale"}
        g = app.SG.eval_gates(gi, 1.5)
        a, b = app.SG._gate_txt(gi, g, 1.5, 36)
        self.assertIn("(a) ⛔ 걸림", a)
        self.assertIn("(b) ⛔ 걸림", b)


class FxFailAlertTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = Mock()
        self.cfg = {"is_master_active": True, "stocks": {}}
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (patch.dict(app.RUN, dry=False, gate=[], sgov_only=True, key_ok=True),
                  patch.dict(app.SETTINGS, {"enabled": True, "auto_fx": {"on": True},
                                            "state_dir": self.tmp.name}, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.stub(app.DcaConfigManager, "load").return_value = self.cfg
        self.stub(app, "kr_fx_day").return_value = True
        self.stub(app, "live_gate").return_value = None
        self.stub(app, "dca_fx_plan").return_value = 772.79
        self.alert = self.stub(app.BR, "write_alert")
        self.client.api.usd_estimated.return_value = 95.11
        self.client.api.fx_applied_rate.return_value = {"rate": 1338.6, "exrt_stnd_time": "090000"}
        self.client.api.krw_cash.return_value = 5000000
        self.now = app.datetime(2026, 12, 18, 9, 0, tzinfo=app.FX_KST)

    def stub(self, obj, name):
        p = patch.object(obj, name)
        self.addCleanup(p.stop)
        return p.start()

    async def test_uncertain_alerts(self):
        self.client.api.fx_exchange.side_effect = RuntimeError("boom")
        self.assertEqual(await app.maybe_auto_fx(self.client, now=self.now), "uncertain")
        self.alert.assert_called_once()
        kind, day, text = self.alert.call_args.args[1:]
        self.assertEqual((kind, day), ("fx_failed", "2026-12-18"))
        self.assertIn("자동환전 실패", text)
        self.assertIn("불확실", text)
        self.assertIn("$772.79", text)

    async def test_krw_short_alerts(self):
        self.client.api.krw_cash.return_value = 1000
        self.assertEqual(await app.maybe_auto_fx(self.client, now=self.now), "krw_short")
        self.alert.assert_called_once()
        self.assertIn("원화 잔고가 부족", self.alert.call_args.args[3])
        self.client.api.fx_exchange.assert_not_called()

    async def test_success_no_alert(self):
        self.assertEqual(await app.maybe_auto_fx(self.client, now=self.now), "ok")
        self.alert.assert_not_called()


class Fx8433RetryTests(FxFailAlertTests):
    async def test_8433_rejected_then_retry_ok(self):
        self.client.api.fx_exchange.side_effect = app.MeritzError(
            "API 8433 환율 재조회 후 처리하세요. — 환율변동", code="8433")
        self.assertEqual(await app.maybe_auto_fx(self.client, now=self.now), "rejected")
        self.alert.assert_not_called()
        record = app.json.loads((app.Path(self.tmp.name) / "auto_fx_2026-12-18.json").read_text())
        self.assertEqual((record["result"], record["code"], record["attempts"]),
                         ("rejected_retryable", "8433", 1))
        # 6분 안에는 다시 시도하지 않음
        soon = self.now + app.timedelta(minutes=3)
        self.assertEqual(await app.maybe_auto_fx(self.client, now=soon), "rejected")
        self.client.api.fx_exchange.assert_called_once()
        # 6분 뒤 재시도 성공
        self.client.api.fx_exchange.side_effect = None
        later = self.now + app.timedelta(minutes=7)
        self.assertEqual(await app.maybe_auto_fx(self.client, now=later), "ok")
        self.alert.assert_not_called()
