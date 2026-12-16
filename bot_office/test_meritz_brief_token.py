"""정기 브리핑 토큰 회귀 시험. 임시 파일과 모의 HTTP만 사용한다."""
import io
import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import meritz_client as mc
import office_briefing as ob


class BriefToken(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.keys = self.root / "keys"
        self.keys.write_text(json.dumps(dict(app_key="dummy", app_secret="dummy")))
        self.shared = self.root / "shared"
        self.now = 2000000000
        for p in (patch.object(tempfile, "gettempdir", return_value=tmp.name),
                  patch.object(mc.time, "time", side_effect=lambda: self.now),
                  patch.object(mc.time, "monotonic", side_effect=lambda: self.now),
                  patch.object(mc.time, "sleep", side_effect=self.sleep),
                  patch.object(mc, "_mac", return_value=""),
                  patch.object(mc.logging, "warning")):
            p.start()
            self.addCleanup(p.stop)

    def sleep(self, delay):
        self.events.append(delay)
        self.now += delay

    def client(self, age, legacy=False):
        self.events = []
        saved = dict(token="old", key="dummy", exp=self.now + 3600)
        if not legacy:
            saved["issued_at"] = self.now - age
        self.shared.write_text(json.dumps(saved))
        os.utime(self.shared, (self.now - age,) * 2)
        private = ob._meritz_brief_token_cache("P", self.shared, self.keys)
        self.assertEqual(json.loads(private.read_text())["issued_at"], self.now - age)
        return mc.Meritz(self.keys, private)

    def test_reissue_before_first_sleep(self):
        for code, legacy in (("EGW00121", False), ("EGW00123", True)):
            client = self.client(120, legacy)
            original = self.shared.read_bytes()
            replies = iter([dict(rsp_cd=code), dict(access_token="new"), dict(rsp_cd="0000")])

            def respond(req, timeout):
                self.events.append(req.get_method())
                return io.BytesIO(json.dumps(next(replies)).encode())

            with patch.object(mc.urllib.request, "urlopen", respond):
                client._call("GET", "/mock")
            self.assertEqual(self.events, ["GET", "POST", 20, "GET"])
            self.assertTrue(original == self.shared.read_bytes())
            client.token_cache.unlink()

    def test_shared_deadline_and_fresh_token(self):
        client = self.client(0)

        def respond(req, timeout):
            self.events.append(req.get_method())
            return io.BytesIO(b'{"rsp_cd":"EGW00121"}')

        def publish(now):
            for _ in range(2):
                with self.assertRaisesRegex(mc.MeritzError, "시간 부족"):
                    client._call("GET", "/mock")
            self.assertEqual(self.events, ["GET", 20, "GET", 40, "GET", "GET"])

        with patch.object(mc.urllib.request, "urlopen", respond), patch.object(
                ob, "write_need_json", publish), patch("builtins.print"):
            ob.scheduled_run(datetime(2026, 12, 16, tzinfo=ob.KST))
        self.assertIsNone(mc.get_deadline.get())
