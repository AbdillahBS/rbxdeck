"""Tanda "Perlu login ulang": dipasang saat Roblox menolak cookie, dicabut saat diterima lagi."""
import json
import os
import tempfile
import threading
import unittest

from tests import helpers  # noqa: F401
import afk_watchdog as aw
import core_launcher as C
import requests


class _Resp:
    def __init__(self, code):
        self.status_code = code


class CookieCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "accounts.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"accounts": {"1": {"user_id": "1", "username": "tes_a", "cookie_enc": "x"},
                                    "2": {"user_id": "2", "username": "tes_b", "cookie_enc": "x"}},
                       "favorites": [], "teams": {}}, f)
        self.st = C.AccountStore(self.path)
        self.st.get_cookie = lambda uid: "_|WARNING:palsu"
        self.http = 200
        self._orig = (C.requests.get, C.subprocess.Popen)
        C.requests.get = self._get

    def tearDown(self):
        C.requests.get, C.subprocess.Popen = self._orig
        self.tmp.cleanup()

    def _get(self, url, headers=None, timeout=None):
        if self.http == "err":
            raise requests.ConnectionError()
        return _Resp(self.http)

    def saved(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_flag_and_atomic_save(self):
        changes = []
        self.st.on_change = lambda: changes.append(1)
        self.assertTrue(self.st.set_login_expired("1", True))
        self.assertIs(self.saved()["accounts"]["1"]["login_expired"], True)
        self.assertFalse(self.st.set_login_expired("1", True))
        self.assertEqual(len(changes), 1)
        self.assertTrue(self.st.set_login_expired("1", False))
        self.assertNotIn("login_expired", self.saved()["accounts"]["1"])
        errs = []

        def spam():
            for _ in range(40):
                try:
                    self.st.save()
                except Exception as e:  # pragma: no cover
                    errs.append(e)
        ts = [threading.Thread(target=spam) for _ in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errs, [])
        self.assertEqual(self.saved()["accounts"]["2"]["username"], "tes_b")
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_check_cookie(self):
        self.assertIs(self.st.check_cookie("1"), True)
        self.http = 401
        self.assertIs(self.st.check_cookie("1"), False)
        self.http = "err"
        self.assertIsNone(self.st.check_cookie("1"))
        self.http = 500
        self.assertIsNone(self.st.check_cookie("1"))

    def test_launcher_marks_and_clears(self):
        class Mutex:
            def enable(self): return True, "ok"
            def close_idle_tray_roblox(self, keep_pids=()): return False
            def get_running_roblox_pids(self): return []
        L = C.RobloxLauncher(self.st, Mutex())
        L.get_default_exe = lambda: r"C:\palsu\RobloxPlayerBeta.exe"
        L.get_auth_ticket = lambda c: (False, "Cookie expired / tidak valid")
        ok, _ = L.launch_single_account("2", {"place_id": "1", "mode": "public"})
        self.assertFalse(ok)
        self.assertIs(self.st.accounts["2"].get("login_expired"), True)
        L.get_auth_ticket = lambda c: (True, "tiket")

        def no_roblox(*a, **k):
            raise OSError("tes: Roblox tidak dijalankan")
        C.subprocess.Popen = no_roblox
        L.launch_single_account("2", {"place_id": "1", "mode": "public"})
        self.assertNotIn("login_expired", self.st.accounts["2"])

    def test_watchdog_stops_and_rechecks(self):
        st = self.st

        class WL(helpers.FakeLauncher):
            def launch_single_account(s, uid, t):
                st.set_login_expired(uid, True)
                return False, "@tes_b: Cookie expired / tidak valid"
        la = WL()
        la.account_targets["2"] = {"place_id": "1", "mode": "public"}
        w = aw.AfkWatchdog(st, la, helpers.FakeWinMgr())
        w._internet_ok = lambda: True
        w._hung_roblox_pids = lambda: set()
        notes = []
        w.on_notify = lambda t, imp: notes.append((imp, t))
        w._pending_rejoins["2"] = 0
        w._check_disconnects_and_rejoin()
        self.assertNotIn("2", la.account_targets)
        self.assertTrue(any(imp and "perlu login ulang" in t for imp, t in notes))
        # pengecekan rutin cookie akun yang dijaga
        st.set_login_expired("2", False)
        la.account_targets["2"] = {"place_id": "1"}
        notes.clear()
        self.http = 401
        w._check_cookies()
        self.assertIs(st.accounts["2"].get("login_expired"), True)
        self.assertTrue(any(imp and "kedaluwarsa" in t for imp, t in notes))
        n = len(notes)
        w._check_cookies()
        self.assertEqual(len(notes), n, "tidak lapor dobel")
        self.http = 200
        w._check_cookies()
        self.assertNotIn("login_expired", st.accounts["2"])


if __name__ == "__main__":
    unittest.main()
