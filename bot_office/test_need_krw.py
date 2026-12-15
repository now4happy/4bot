# 브리핑 부족 계산 시험 — 한투 필요액 고정 · 자동환전 계좌 원화 반영(테슬라·VR6·P·4번/SGOV) (v2.3.2 2026-12-14)
# v2.3.3 (2026-12-15): 한투 보유 = USD_ORDERABLE(주문가능 원금), 필요 = 1회분 ÷ 수수료 버퍼 — 한투 줄 기대값만 맞춤
# 방: 테슬라 v29 백테스트·메리츠 페이퍼 방
# 실서버·실계좌·네트워크·텔레그램 없이 가짜 폴더(R 바꿔치기)와 가짜 메리츠 클라이언트로만 돈다. 숫자는 전부 자리표시자.
# 실행: cd bot_office && python3 -m unittest test_need_krw -v
import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import office_briefing as ob                       # noqa: E402
from briefing import need_table, render, run       # noqa: E402

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 14, 11, 10, tzinfo=KST)


class _Root:
    """가짜 서버 루트: 테슬라 설정 + 메리츠 키 파일 자리 (내용은 가짜)."""

    def __init__(self, tsla_fx=False, tsla_seed=1000.0):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "etc/meritz-tsla").mkdir(parents=True)
        (self.root / "var/lib/meritz-tsla/data").mkdir(parents=True)
        cfg = {"mode": "live", "initial_seed_usd": tsla_seed, "state_dir": "/var/lib/meritz-tsla/data",
               "auto_fx_enabled": tsla_fx}
        (self.root / "etc/meritz-tsla/config.json").write_text(json.dumps(cfg), encoding="utf-8")
        for p in ("etc/bot-office/meritz.json", "etc/bot-office/meritz_vr6.json", "etc/meritz-accum/meritz_keys.json"):
            (self.root / p).parent.mkdir(parents=True, exist_ok=True)
            (self.root / p).write_text("{}", encoding="utf-8")

    def close(self):
        self._tmp.cleanup()


def _fake_dollar_check(now, info):
    info.update({"toss": mock.Mock(buying_power=lambda c: 0.0), "usd": 500.0, "total": 100.0,
                 "krw_need": None, "master": False})


def _need_doc(root, accounts, krw=None, fx=None, fanding=None, kis=None, hantu=0.0, dca=0.0, sgov_need=None):
    """accounts: {label: USD 추정}. krw: {label: 원화 달러 환산 | None}. fx: {label: on/off}."""
    krw, fx, fanding = krw or {}, fx or {}, fanding or {}
    calls = []

    def krw_usd(label, cache=None):
        calls.append(label)
        return krw.get(label)

    def sgov(now, h, a):
        return None if sgov_need is None else ob._need_line("USD", h, sgov_need, a, label="SGOV")

    settings = {"auto_fx": {"on": fx.get("3번") == "on"}}
    real_load = ob.load

    def load(p, default):
        if str(p).endswith("etc/meritz-accum/settings.json"):
            return settings
        return real_load(p, default)

    with mock.patch.object(ob, "R", root.root), \
         mock.patch.object(ob, "load", load), \
         mock.patch.object(ob, "section_dollar_check", _fake_dollar_check), \
         mock.patch.object(ob, "barbell_seed_line", lambda toss, usd: None), \
         mock.patch.object(ob, "meritz_fetch", lambda: [(k, {"USD": v}, None) for k, v in accounts.items()]), \
         mock.patch.object(ob, "_meritz_amount", lambda by, cur, field: by["USD"]), \
         mock.patch.object(ob, "_auto_fx", lambda kind: fx.get(kind, "off")), \
         mock.patch.object(ob, "_meritz_krw_usd", krw_usd), \
         mock.patch.object(ob, "_fanding_need", lambda kind, now=None: fanding.get(kind, 0.0)), \
         mock.patch.object(ob, "_meritz_dca_need_detail", return_value=(dca, [])), \
         mock.patch.object(ob, "_sgov_need_line", sgov), \
         mock.patch.object(ob, "kis_balances", lambda: kis if kis is not None else {"USD": 0.0, "USD_ORDERABLE": 0.0, "KRW": 0.0}), \
         mock.patch.object(ob, "_hantu_need", lambda: hantu), \
         mock.patch.object(ob, "bithumb_accounts", lambda: {"KRW": {"balance": "10000"}}), \
         mock.patch.object(ob, "_bithumb_need", lambda now, accs: 0.0):
        doc = ob.need_data(NOW)
    doc["_krw_calls"] = calls
    return doc


def _lines(doc, name):
    return next(a["lines"] for a in doc["accounts"] if a["name"] == name)


def _by_label(doc):
    return {ln.get("label"): ln for ln in _lines(doc, "메리츠")}


def _radar(doc):
    doc = {k: v for k, v in doc.items() if not k.startswith("_")}
    ncfg = run.load_config()["need"]
    rows, totals = need_table.build_rows(doc, ncfg, seed_reader=lambda c: {"total": 1.0, "day": 0.1})
    res = {"rows": rows, "totals": totals, "notes": [], "stale": False, "as_of": doc["as_of_kst"]}
    return render.need_message(res, "2026-12-14", "t")


# ---------------------------------------------------------------- 1. 한투 필요액 고정
class HantuNeedFixed(unittest.TestCase):
    def setUp(self):
        self.r = _Root()

    def tearDown(self):
        self.r.close()

    def hantu(self, kis):
        return _lines(_need_doc(self.r, {}, kis=kis, hantu=672.0), "한투")[0]

    def test_need_does_not_move_with_today_buy(self):
        # 필요액은 1회분 합계(÷ 수수료 버퍼) 고정 — 아침·낮 보유가 달라도 필요액은 같다 (체결액을 필요액에서 빼지 않음)
        want = ob.hantu_need_with_buffer(672.0)
        morning = self.hantu({"USD": 700.0, "USD_ORDERABLE": 700.0, "KRW": 0.0})
        noon = self.hantu({"USD": 700.0, "USD_ORDERABLE": 690.0, "KRW": 0.0})
        self.assertEqual(morning["need"], want)
        self.assertEqual(noon["need"], want)
        self.assertTrue(morning["sufficient"])
        self.assertTrue(noon["sufficient"])

    def test_orderable_missing_is_unknown(self):
        # 주문가능 원금을 못 구하면 예수금이 있어도 보유는 확인 불가 — 예수금으로 폴백하지 않음
        line = self.hantu({"USD": 100000.0, "USD_ORDERABLE": None, "KRW": 0.0})
        self.assertIsNone(line["holding"])
        self.assertIsNone(line["sufficient"])

    def test_hantu_krw_not_added(self):
        # 한투는 자동환전이 없다 — 원화를 보유에 넣지 않는다
        line = self.hantu({"USD": 100.0, "USD_ORDERABLE": 100.0, "KRW": 5_000_000.0})
        self.assertEqual(line["holding"], 100.0)
        self.assertFalse(line["sufficient"])

    def test_hantu_unknown_stays_unknown(self):
        line = _lines(_need_doc(self.r, {}, kis={"USD": 100.0, "USD_ORDERABLE": 100.0, "KRW": 0.0}, hantu=None), "한투")[0]
        self.assertIsNone(line["need"])


# ---------------------------------------------------------------- 2. 테슬라·VR6 원화 반영
class TslaKrw(unittest.TestCase):
    def tearDown(self):
        self.r.close()

    def doc(self, tsla_fx, vr6_fx, est, krw, vr6_need=200.0, seed=1000.0):
        self.r = _Root(tsla_fx=tsla_fx, tsla_seed=seed)
        return _need_doc(self.r, {"VR6": est}, krw={"VR6": krw}, fx={"VR6": vr6_fx},
                         fanding={"VR6": vr6_need})

    def test_tsla_fx_only_adds_krw_to_tsla(self):
        d = self.doc(True, "off", est=500.0, krw=1000.0)
        m = _by_label(d)
        self.assertEqual(m["VR6"]["holding"], 500.0)          # VR6 는 자동환전 꺼짐 → 원화 안 셈
        self.assertNotIn("krw_usd", m["VR6"])
        self.assertEqual(m["테슬라"]["holding"], 1300.0)       # (500 − 200) + 1000
        self.assertEqual(m["테슬라"]["krw_usd"], 1000.0)
        self.assertTrue(m["테슬라"]["sufficient"])

    def test_without_krw_tsla_short_with_krw_clear(self):
        short = self.doc(True, "off", est=500.0, krw=0.0)
        self.assertIn("· 메리츠 테슬라 USD 700 부족", _radar(short))
        self.r.close()
        clear = self.doc(True, "off", est=500.0, krw=1000.0)
        self.assertNotIn("테슬라", _radar(clear))
        self.assertIn("오늘 계좌 완충", _radar(clear))

    def test_vr6_fx_on_counts_krw_once(self):
        # 달러 100 < VR6 필요 200. 원화 1000 → VR6 줄 1100(충분), 테슬라 100+1000−200 = 900
        d = self.doc(False, "on", est=100.0, krw=1000.0)
        m = _by_label(d)
        self.assertEqual(m["VR6"]["holding"], 1100.0)
        self.assertTrue(m["VR6"]["sufficient"])
        self.assertEqual(m["테슬라"]["holding"], 900.0)
        # 부족 합계 = 필요 합계(200 + 1000) − 보유(100 + 원화 1000) = 100 (원화를 두 번 세지 않음)
        short = sum(max(m[k]["need"] - m[k]["holding"], 0.0) for k in ("VR6", "테슬라"))
        self.assertAlmostEqual(short, 100.0)
        self.assertIn("· 메리츠 테슬라 USD 100 부족", _radar(d))

    def test_both_fx_on_same_as_vr6_on(self):
        m = _by_label(self.doc(True, "on", est=100.0, krw=1000.0))
        self.assertEqual(m["VR6"]["holding"], 1100.0)
        self.assertEqual(m["테슬라"]["holding"], 900.0)

    def test_krw_fail_falls_back_to_dollars(self):
        d = self.doc(True, "on", est=500.0, krw=None)
        m = _by_label(d)
        self.assertEqual(m["VR6"]["holding"], 500.0)
        self.assertEqual(m["테슬라"]["holding"], 300.0)        # 기존처럼 달러만
        self.assertEqual(m["테슬라"]["need"], 1000.0)
        self.assertFalse(m["테슬라"]["sufficient"])           # 확인 불가(None) 아님
        self.assertNotIn("확인 불가", _radar(d))

    def test_both_fx_off_does_not_read_krw(self):
        d = self.doc(False, "off", est=500.0, krw=1000.0)
        m = _by_label(d)
        self.assertEqual(m["테슬라"]["holding"], 300.0)
        self.assertNotIn("krw_usd", m["테슬라"])
        self.assertEqual(d["_krw_calls"], [])

    def test_vr6_fx_unknown_does_not_add_krw(self):
        m = _by_label(self.doc(False, "unknown", est=500.0, krw=1000.0))
        self.assertEqual(m["VR6"]["holding"], 500.0)
        self.assertEqual(m["테슬라"]["holding"], 300.0)

    def test_usd_unknown_stays_unknown(self):
        m = _by_label(self.doc(True, "on", est=None, krw=1000.0))
        self.assertIsNone(m["VR6"]["holding"])
        self.assertIsNone(m["테슬라"]["holding"])


# ---------------------------------------------------------------- 3. 다른 계좌
class OtherAccounts(unittest.TestCase):
    def setUp(self):
        self.r = _Root()

    def tearDown(self):
        self.r.close()

    def test_p_fx_on_adds_krw(self):
        m = _by_label(_need_doc(self.r, {"P": 100.0}, krw={"P": 400.0}, fx={"P": "on"}, fanding={"P": 450.0}))
        self.assertEqual(m["P"]["holding"], 500.0)
        self.assertTrue(m["P"]["sufficient"])

    def test_p_fx_off_keeps_dollars(self):
        d = _need_doc(self.r, {"P": 100.0}, krw={"P": 400.0}, fx={"P": "off"}, fanding={"P": 450.0})
        self.assertEqual(_by_label(d)["P"]["holding"], 100.0)
        self.assertEqual(d["_krw_calls"], [])

    def test_sgov_fx_on_adds_krw(self):
        m = _by_label(_need_doc(self.r, {"3번": 50.0}, krw={"3번": 100.0}, fx={"3번": "on"}, sgov_need=120.0))
        self.assertEqual(m["3번"]["holding"], 150.0)
        self.assertEqual(m["SGOV"]["holding"], 150.0)
        self.assertEqual(m["SGOV"]["krw_usd"], 100.0)
        self.assertTrue(m["SGOV"]["sufficient"])

    def test_sgov_fx_off_keeps_dollars(self):
        m = _by_label(_need_doc(self.r, {"3번": 50.0}, krw={"3번": 100.0}, fx={"3번": "off"}, sgov_need=120.0))
        self.assertEqual(m["SGOV"]["holding"], 50.0)
        self.assertFalse(m["SGOV"]["sufficient"])

    def test_sgov_krw_fail_keeps_dollars(self):
        m = _by_label(_need_doc(self.r, {"3번": 50.0}, krw={"3번": None}, fx={"3번": "on"}, sgov_need=120.0))
        self.assertEqual(m["SGOV"]["holding"], 50.0)
        self.assertFalse(m["SGOV"]["sufficient"])

    def test_toss_and_bithumb_unchanged(self):
        d = _need_doc(self.r, {})
        toss = _lines(d, "토스")
        self.assertEqual(toss[0]["holding"], 500.0)
        self.assertEqual(toss[1]["currency"], "KRW")
        self.assertEqual(_lines(d, "빗썸")[0]["holding"], 10000.0)

    def test_json_serializable(self):
        d = _need_doc(self.r, {"P": 100.0, "VR6": 100.0, "3번": 100.0},
                      krw={"P": 1.0, "VR6": 2.0, "3번": 3.0}, fx={"P": "on", "VR6": "on", "3번": "on"})
        d.pop("_krw_calls")
        json.dumps(d, ensure_ascii=False, allow_nan=False)


# ---------------------------------------------------------------- 4. 원화 → 달러 환산 함수
class FakeMeritz:
    instances = []

    def __init__(self, keys_path, token_cache=None):
        self.rate_calls = 0
        FakeMeritz.instances.append(self)

    def krw_cash(self):
        if isinstance(FakeMeritz.krw, Exception):
            raise FakeMeritz.krw
        return FakeMeritz.krw

    def fx_applied_rate(self, crcd="USD", mnec_clcd="1"):
        self.rate_calls += 1
        if isinstance(FakeMeritz.rate, Exception):
            raise FakeMeritz.rate
        return {"rate": FakeMeritz.rate, "exrt_stnd_time": "x"}


class KrwUsdConvert(unittest.TestCase):
    def setUp(self):
        self.r = _Root()
        FakeMeritz.instances = []
        FakeMeritz.krw, FakeMeritz.rate = 1_450_000.0, "1450.00"

    def tearDown(self):
        self.r.close()

    def call(self, label="VR6", cache=None):
        fake_mod = types.SimpleNamespace(Meritz=FakeMeritz)
        with mock.patch.object(ob, "R", self.r.root), \
             mock.patch.dict(sys.modules, {"meritz_client": fake_mod}), \
             mock.patch.object(ob, "_meritz_brief_token_cache", lambda *a: Path("/nonexistent")):
            return ob._meritz_krw_usd(label, cache)

    def test_converts_with_buy_rate(self):
        self.assertEqual(self.call(), 1000.0)

    def test_rounds_down_to_cent(self):
        FakeMeritz.krw, FakeMeritz.rate = 1000.0, "3"
        self.assertEqual(self.call(), 333.33)

    def test_rate_cached_across_accounts(self):
        cache = {}
        self.call("VR6", cache)
        self.call("P", cache)
        self.assertEqual(sum(m.rate_calls for m in FakeMeritz.instances), 1)

    def test_zero_krw_skips_rate(self):
        FakeMeritz.krw = 0.0
        self.assertEqual(self.call(), 0.0)
        self.assertEqual(FakeMeritz.instances[0].rate_calls, 0)

    def test_failures_return_none(self):
        for krw, rate in [(RuntimeError("x"), "1450"), (1000.0, RuntimeError("x")), (1000.0, None),
                          (1000.0, "0"), (1000.0, "abc"), (-5.0, "1450"), (float("nan"), "1450")]:
            with self.subTest(krw=krw, rate=rate):
                FakeMeritz.krw, FakeMeritz.rate = krw, rate
                self.assertIsNone(self.call())

    def test_missing_keys_return_none(self):
        (self.r.root / "etc/bot-office/meritz_vr6.json").unlink()
        self.assertIsNone(self.call())
        self.assertEqual(FakeMeritz.instances, [])


if __name__ == "__main__":
    unittest.main()
