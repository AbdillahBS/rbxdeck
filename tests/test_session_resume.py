"""Lanjut setelah laptop restart: catatan sesi, syarat dilanjutkan, daftar startup & antrean watchdog."""
import json
import os
import tempfile
import time
import unittest
import winreg

from tests import helpers  # noqa: F401  (menambahkan folder aplikasi ke sys.path)
import afk_watchdog as aw
import session_resume as sr

TARGET = {"place_id": "123", "mode": "public", "link_code": None, "job_id": ""}
AFK_ON = {"auto_rejoin": True, "anti_kick": True, "delay": 35, "ak_min": 8, "ak_mode": "right_click",
          "fallback": True, "r267": False, "r268": True, "rolling": 0.0}


class SessionKeeperTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, sr.SESSION_FILE)
        self.k = sr.SessionKeeper(self.path)

    def tearDown(self):
        self.dir.cleanup()

    def test_save_then_resumable(self):
        self.assertTrue(self.k.save(AFK_ON, {"1": TARGET, "2": TARGET}, {"action": "Kecilkan AFK"}))
        s = self.k.resumable(0)
        self.assertIsNotNone(s)
        self.assertEqual(set(s["targets"]), {"1", "2"})
        self.assertEqual(s["wave"]["action"], "Kecilkan AFK")
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_unchanged_not_rewritten_until_heartbeat(self):
        self.k.save(AFK_ON, {"1": TARGET})
        self.assertFalse(self.k.save(AFK_ON, {"1": TARGET}))
        self.k._last_write -= sr.HEARTBEAT_SEC + 1
        self.assertTrue(self.k.save(AFK_ON, {"1": TARGET}))
        self.assertTrue(self.k.save(AFK_ON, {"1": TARGET, "2": TARGET}))   # isi berubah = langsung ditulis

    def test_user_ended_is_not_resumed(self):
        self.k.save(AFK_ON, {"1": TARGET})
        self.k.mark_ended()
        self.assertIsNone(self.k.resumable(0))
        self.k.save(AFK_ON, {"1": TARGET})      # dibuka lagi & mencatat lagi = boleh lagi
        self.assertIsNotNone(self.k.resumable(0))

    def test_conditions(self):
        self.k.save(AFK_ON, {"1": TARGET})
        self.assertIsNone(self.k.resumable(2), "Roblox masih jalan = bukan habis restart")
        self.assertIsNone(self.k.resumable(0, now=time.time() + sr.RESUME_MAX_AGE_SEC + 5), "terlalu lama")
        self.k.save({**AFK_ON, "auto_rejoin": False}, {"1": TARGET})
        self.assertIsNone(self.k.resumable(0), "masuk-lagi-otomatis mati")
        self.k.save(AFK_ON, {})
        self.assertIsNone(self.k.resumable(0), "tidak ada akun yang dijaga")

    def test_accounts_filter(self):
        self.k.save(AFK_ON, {"1": TARGET, "2": TARGET, "3": TARGET})
        accs = {"1": {"username": "a"}, "2": {"username": "b", "login_expired": True}}
        s = self.k.resumable(0, accounts=accs)
        self.assertEqual(list(s["targets"]), ["1"])   # 2 perlu login ulang, 3 sudah dihapus
        self.assertIsNone(self.k.resumable(0, accounts={}))

    def test_broken_file(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{rusak")
        self.assertIsNone(self.k.resumable(0))
        self.k.mark_ended()   # tidak boleh error


class AutostartTest(unittest.TestCase):
    """Memakai nama nilai registry khusus tes, jadi daftar startup RbxDeck yang asli tidak tersentuh."""

    def setUp(self):
        self._old = sr.RUN_VALUE
        sr.RUN_VALUE = "RbxDeckUnitTest"

    def tearDown(self):
        sr.set_autostart(False)
        sr.RUN_VALUE = self._old

    def test_toggle(self):
        cmd = sr.autostart_command()
        self.assertTrue(cmd.endswith(sr.AUTOSTART_ARG))
        self.assertTrue(cmd.startswith('"'))
        r = sr.set_autostart(True)
        self.assertTrue(r["ok"] and r["on"])
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sr.RUN_KEY) as k:
            self.assertEqual(winreg.QueryValueEx(k, sr.RUN_VALUE)[0], cmd)
        r = sr.set_autostart(False)
        self.assertTrue(r["ok"] and not r["on"])
        self.assertTrue(sr.set_autostart(False)["ok"])   # mematikan dua kali tidak error

    def test_other_copy_detected(self):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sr.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, sr.RUN_VALUE, 0, winreg.REG_SZ, r'"D:\lain\RbxDeck.exe" --autostart')
        a = sr.get_autostart()
        self.assertFalse(a["on"])
        self.assertIn("lain", a["other"])


class WatchdogResumeTest(unittest.TestCase):
    def test_resume_targets_queue(self):
        store = helpers.FakeStore({"1": "satu", "2": "dua", "3": "tiga"})
        launcher = helpers.FakeLauncher()
        launcher.account_targets["3"] = dict(TARGET)          # sudah dijaga: jangan didobel
        w = aw.AfkWatchdog(store, launcher, helpers.FakeWinMgr())
        logs = []
        w.on_log_callback = logs.append
        t0 = time.time()
        q = w.resume_targets({"1": TARGET, "2": TARGET, "3": TARGET, "9": TARGET}, first_delay=10, gap=20)
        self.assertEqual(q, ["1", "2"])                        # 9 tidak ada di daftar akun
        self.assertAlmostEqual(w._pending_rejoins["1"] - t0, 10, delta=1)
        self.assertAlmostEqual(w._pending_rejoins["2"] - t0, 30, delta=1)
        self.assertEqual(launcher.account_targets["1"]["place_id"], "123")
        self.assertIsNot(launcher.account_targets["1"], TARGET)
        self.assertTrue(any("Melanjutkan sesi" in l and "@satu" in l for l in logs))
        self.assertNotIn("3", w._pending_rejoins)

    def test_queued_accounts_not_reported_as_closed(self):
        """Akun lanjutan belum punya PID: loop tidak boleh menganggapnya 'Proses Tertutup' (DC palsu)."""
        store = helpers.FakeStore({"1": "satu"})
        launcher = helpers.FakeLauncher()
        w = aw.AfkWatchdog(store, launcher, helpers.FakeWinMgr())
        w._hung_roblox_pids = lambda: set()
        w.resume_targets({"1": TARGET}, first_delay=60, gap=20)
        w._check_disconnects_and_rejoin()
        self.assertEqual(w.disconnect_events, 0)
        self.assertEqual(launcher.launched, [])
        # jedanya lewat: diluncurkan lewat jalur masuk-ulang biasa (menunggu internet dulu)
        w._pending_rejoins["1"] = time.time() - 1
        w._internet_ok = lambda: False
        w._check_disconnects_and_rejoin()
        self.assertEqual(launcher.launched, [])
        w._internet_ok = lambda: True
        w._pending_rejoins["1"] = time.time() - 1
        w._check_disconnects_and_rejoin()
        self.assertEqual([u for u, _ in launcher.launched], ["1"])
        self.assertEqual(w.rejoin_count, 1)


if __name__ == "__main__":
    unittest.main()
