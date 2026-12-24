# -*- coding: utf-8 -*-
"""离线日志诊断引擎测试。"""

import unittest

from modsdk_mcp.diagnostics import diagnose_log


class DiagnosticsTest(unittest.TestCase):
    def test_audit_error_24_and_whitelist(self):
        res = diagnose_log("上传失败：错误码 24; ImportError: No module named requests")
        ids = {f["id"] for f in res["findings"]}
        self.assertIn("AUDIT-ERR-24", ids)
        self.assertIn("PY-WHITELIST-CHECK", ids)
        wl = next(f for f in res["findings"] if f["id"] == "PY-WHITELIST-CHECK")
        self.assertFalse(wl["in_official_whitelist"])

    def test_event_keyerror_lookup(self):
        res = diagnose_log("KeyError: 'playerId' in ClientItemUseOnEvent", event_name="ClientItemUseOnEvent")
        ev = next(f for f in res["findings"] if f["id"] == "PY-EVENT-KEYERROR")
        self.assertIn("entityId", ev["fix"])
        self.assertIn("isFirstUse", ev["fix"])

    def test_311_worldgen_and_ct_and_physx(self):
        self.assertIn("WG-HEIGHT-INVALID", {f["id"] for f in diagnose_log("netease:height invalid range")["findings"]})
        self.assertIn("CT-NOT-WORKING", {f["id"] for f in diagnose_log("netease:connected_texture ignored")["findings"]})
        self.assertIn("PHYSX-SMOOTHING", {f["id"] for f in diagnose_log("SetClientVisualSmoothing failed with commonblock")["findings"]})
        self.assertIn("AUDIO-FADE-ERROR", {f["id"] for f in diagnose_log("PlayCustomMusic TypeError: fadeIn")["findings"]})


if __name__ == "__main__":
    unittest.main()
