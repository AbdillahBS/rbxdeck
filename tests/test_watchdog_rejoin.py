"""Jaga AFK: baca log Roblox tiruan -> tutup -> pilih server lain -> masuk lagi; internet mati; 429; jeda bertahap."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests import helpers
import afk_watchdog
from afk_watchdog import AfkWatchdog
import requests

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
PLACE = "127888232241302"
DEAD = "3c90e0cf-b632-486e-810a-627e8b08037e"
GOOD2 = "bbbbbbbb-0000-0000-0000-000000000002"
ONE_SLOT = "aaaaaaaa-0000-0000-0000-000000000001"


class _Resp:
    def __init__(self, code, data):
        self.status_code, self._d = code, data

    def json(self):
        return self._d


class _NoSleep:
    def __getattr__(self, k):
        return getattr(time, k)

    @staticmethod
    def sleep(s):
        pass


class Launcher(helpers.FakeLauncher):
    def launch_single_account(self, uid, target):
        self.launched.append((uid, dict(target)))
        self.account_targets[uid] = dict(target)     # seperti peluncur asli
        return True, f"@{uid} diluncurkan (tiruan)."


def public():
    return {"place_id": PLACE, "mode": "public", "link_code": None, "job_id": ""}


class RejoinTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.api_calls, self.api_plan = [], []
        self._orig = (afk_watchdog.time, afk_watchdog.requests.get, afk_watchdog.requests.head)
        afk_watchdog.time = _NoSleep()
        afk_watchdog.requests.get = self._servers
        afk_watchdog.requests.head = lambda *a, **k: _Resp(200, {})
        self.procs = []
        self.store = helpers.FakeStore({"111": "dummy_a", "222": "dummy_b"})

    def tearDown(self):
        afk_watchdog.time, afk_watchdog.requests.get, afk_watchdog.requests.head = self._orig
        for p in self.procs:
            if p.poll() is None:
                p.kill()
            p.wait()
        self.tmp.cleanup()

    def _servers(self, url, timeout=0):
        self.api_calls.append(url)
        code = self.api_plan.pop(0) if self.api_plan else 200
        if code != 200:
            return _Resp(code, {"errors": [{"code": 0}]})
        return _Resp(200, {"data": [{"id": DEAD, "playing": 2, "maxPlayers": 12},
                                    {"id": ONE_SLOT, "playing": 11, "maxPlayers": 12},
                                    {"id": GOOD2, "playing": 8, "maxPlayers": 12}]})

    def watchdog(self, la):
        w = AfkWatchdog(self.store, la, helpers.FakeWinMgr())
        w.auto_rejoin_enabled = True
        w._hung_roblox_pids = lambda: set()
        w.logs = []
        w.on_log_callback = w.logs.append
        return w

    def test_dead_server_detect_and_rejoin_elsewhere(self):
        la = Launcher()
        w = self.watchdog(la)
        for uid, src in (("111", "roblox_279.log"), ("222", "roblox_lost.log")):
            copy = os.path.join(self.tmp.name, f"tes_{uid}.log")
            shutil.copyfile(os.path.join(FIX, src), copy)
            p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
            self.procs.append(p)
            la.account_targets[uid] = public()
            la.active_pids[uid] = p.pid
            la.account_launch_times[uid] = time.time() - 3600
            w._pid_to_log[p.pid] = copy

        w._check_disconnects_and_rejoin()
        self.assertEqual(sorted(w._pending_rejoins), ["111", "222"])
        for p in self.procs:
            p.wait(timeout=10)                                   # proses yang nyangkut ditutup
        self.assertTrue(all(w._avoid_server.get(u) == (PLACE, DEAD) for u in ("111", "222")))
        self.assertTrue(any("kode 279, server tidak merespons" in l for l in w.logs))
        self.assertTrue(any("koneksi ke server terputus" in l for l in w.logs))
        n = len(w.logs)
        w._check_disconnects_and_rejoin()
        self.assertEqual(len(w.logs), n, "tidak lapor dobel")

        for u in list(w._pending_rejoins):
            w._pending_rejoins[u] = 0
        w._check_disconnects_and_rejoin()
        self.assertEqual(len(la.launched), 2)
        jobs = {t["job_id"] for _, t in la.launched}
        self.assertEqual(jobs, {GOOD2})                          # bukan server mati, bukan yang tinggal 1 slot
        self.assertTrue(all(t["mode"] == "job" for _, t in la.launched))
        self.assertEqual(len(self.api_calls), 1)                 # daftar server cuma diambil sekali
        self.assertTrue(all(la.account_targets[u]["mode"] == "public" for u in ("111", "222")))

    def test_backoff(self):
        w = self.watchdog(Launcher())
        w.rejoin_delay_sec = 35
        self.assertEqual([w._next_delay("x") for _ in range(5)], [35, 70, 140, 280, 280])

    def test_internet_down_waits_without_using_quota(self):
        la = Launcher()
        w = self.watchdog(la)
        la.account_targets["111"] = public()
        w._pending_rejoins["111"] = 0

        def no_net(*a, **k):
            raise requests.ConnectionError("tes: internet mati")
        afk_watchdog.requests.head = no_net
        w._check_disconnects_and_rejoin()
        w._check_disconnects_and_rejoin()
        self.assertEqual(la.launched, [])
        self.assertFalse(w._rejoin_history.get("111"))
        self.assertEqual(sum("belum bisa dihubungi" in l for l in w.logs), 1)
        afk_watchdog.requests.head = lambda *a, **k: _Resp(200, {})
        w._net_checked_ts = 0
        w._pending_rejoins["111"] = 0
        w._check_disconnects_and_rejoin()
        self.assertEqual(len(la.launched), 1)
        self.assertTrue(any("Koneksi kembali" in l for l in w.logs))

    def test_server_list_429(self):
        la = Launcher()
        w = self.watchdog(la)
        la.account_targets["111"] = public()
        w._avoid_server["111"] = (PLACE, DEAD)
        self.api_plan[:] = [429, 200]
        w._pending_rejoins["111"] = 0
        w._check_disconnects_and_rejoin()
        self.assertEqual(la.launched, [])
        self.assertGreater(w._pending_rejoins.get("111", 0), time.time())
        w._pending_rejoins["111"] = 0
        w._check_disconnects_and_rejoin()
        self.assertEqual(la.launched[0][1]["mode"], "job")
        # ditolak terus: setelah 3x pakai server publik biasa
        la2 = Launcher()
        w2 = self.watchdog(la2)
        la2.account_targets["111"] = public()
        w2._avoid_server["111"] = (PLACE, DEAD)
        self.api_plan[:] = [429, 429, 429, 429]
        for _ in range(4):
            w2._pending_rejoins["111"] = 0
            w2._check_disconnects_and_rejoin()
        self.assertEqual(len(la2.launched), 1)
        self.assertEqual(la2.launched[0][1]["mode"], "public")

    def test_private_server_not_redirected(self):
        w = self.watchdog(Launcher())
        w._avoid_server["111"] = (PLACE, DEAD)
        priv = {"place_id": PLACE, "mode": "private", "link_code": "abc", "job_id": ""}
        self.assertIs(w._rejoin_target("111", priv), priv)


if __name__ == "__main__":
    unittest.main()
