"""Roblox macet (Not Responding) lebih dari HANG_SEC: ditutup lalu dimasukkan lagi. Pakai jendela tiruan."""
import os
import subprocess
import sys
import time
import unittest

from tests import helpers
import afk_watchdog as aw

HUNG_WINDOW = r'''
import sys, time, win32gui, win32con, win32api
wc = win32gui.WNDCLASS(); wc.lpszClassName = "WINDOWSCLIENT"; wc.lpfnWndProc = {}; wc.hInstance = win32api.GetModuleHandle(None)
win32gui.RegisterClass(wc)
win32gui.CreateWindow("WINDOWSCLIENT", "roblox tiruan", win32con.WS_OVERLAPPEDWINDOW | win32con.WS_VISIBLE,
                      -3200, -3200, 300, 200, 0, 0, wc.hInstance, None)
print("siap", flush=True)
end = time.time() + (1.5 if sys.argv[1] == "hang" else 120)
while time.time() < end:
    win32gui.PumpWaitingMessages(); time.sleep(0.05)
time.sleep(120)   # berhenti memproses pesan = "Not Responding"
'''


@unittest.skipIf(os.environ.get("CI"), "butuh desktop Windows sungguhan (jendela + IsHungAppWindow)")
class HangTest(unittest.TestCase):
    def setUp(self):
        self.hung = subprocess.Popen([sys.executable, "-c", HUNG_WINDOW, "hang"], stdout=subprocess.PIPE, text=True)
        self.ok = subprocess.Popen([sys.executable, "-c", HUNG_WINDOW, "ok"], stdout=subprocess.PIPE, text=True)
        self.hung.stdout.readline()
        self.ok.stdout.readline()

    def tearDown(self):
        for p in (self.hung, self.ok):
            if p.poll() is None:
                p.kill()
            p.wait()
            p.stdout.close()

    def test_hung_window_killed_and_rejoined(self):
        store = helpers.FakeStore({"1": "AkunMacet", "2": "AkunSehat"})
        la = helpers.FakeLauncher()
        la.launch_result = (True, "@AkunMacet masuk")
        for uid, p in (("1", self.hung), ("2", self.ok)):
            la.account_targets[uid] = {"place_id": "1", "mode": "public"}
            la.active_pids[uid] = p.pid
            la.account_launch_times[uid] = time.time()
        w = aw.AfkWatchdog(store, la, helpers.FakeWinMgr())
        w.HANG_SEC = 4
        w.rejoin_delay_sec = 1
        w._internet_ok = lambda: True
        w._map_pid_to_log_file = lambda pid: None
        notes = []
        w.on_notify = lambda t, imp: notes.append((imp, t))
        t0, seen, killed = time.time(), None, None
        while time.time() - t0 < 25 and killed is None:
            if seen is None and self.hung.pid in w._hung_roblox_pids():
                seen = time.time() - t0
            w._check_disconnects_and_rejoin()
            if self.hung.poll() is not None:
                killed = time.time() - t0
            time.sleep(0.5)
        self.assertIsNotNone(seen, "Windows tidak melaporkan jendela macet")
        self.assertIsNotNone(killed, "jendela macet tidak ditutup")
        self.assertGreaterEqual(killed - seen, 3.5, "ditutup sebelum batas waktu macet")
        self.assertIsNone(self.ok.poll(), "jendela sehat ikut ditutup")
        self.assertIn("1", w._pending_rejoins)
        self.assertNotIn("2", w._pending_rejoins)
        self.assertEqual(w.hang_events, 1)
        self.assertTrue(any("AkunMacet putus (Roblox macet (Not Responding))" in l for l in w.activity_logs))
        w._pending_rejoins["1"] = 0
        w._check_disconnects_and_rejoin()
        self.assertEqual([u for u, _ in la.launched], ["1"])


if __name__ == "__main__":
    unittest.main()
