"""Statistik Jaga AFK: lama online, putus / masuk lagi / gagal / macet per akun, simpan 7 hari."""
import json
import os
import tempfile
import time
import unittest

from tests import helpers
import afk_stats as st
import afk_watchdog as aw


def ts(day: str, hour: int = 12) -> float:
    return time.mktime(time.strptime(f"{day} {hour:02d}:00:00", "%Y-%m-%d %H:%M:%S"))


class StatsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, st.STATS_FILE)
        self.s = st.AfkStats(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_online_time_and_gaps(self):
        t = ts("2026-12-18")
        self.s.tick(["1", "2"], t)            # tick pertama hanya patokan
        self.s.tick(["1", "2"], t + 5)
        self.s.tick(["1"], t + 10)
        self.s.tick(["1"], t + 10 + 3600)     # laptop tidur 1 jam: tidak dihitung
        self.s.tick(["1"], t + 3615)
        r = self.s.report({"1": "satu"}, days=1, today="2026-12-18")
        rows = {x["uid"]: x for x in r["rows"]}
        self.assertEqual(rows["1"]["online"], 15)   # 5 + 5 + (tidur dilewati) + 5
        self.assertEqual(rows["2"]["online"], 5)
        self.assertEqual(rows["1"]["name"], "satu")
        self.assertEqual(rows["2"]["name"], "2")   # akun terhapus tetap tampil dengan ID
        self.assertEqual(r["rows"][0]["uid"], "1")  # urut dari yang paling lama online

    def test_events_days_and_prune(self):
        for i, day in enumerate(["2026-12-10", "2026-12-12", "2026-12-17", "2026-12-18"]):
            self.s.add("1", "dc", ts(day))
            self.s.add("1", "rejoin", ts(day))
        self.s.add("1", "hang", ts("2026-12-18"))
        self.s.add("1", "fail", ts("2026-12-18"))
        self.s.add("1", "aneh", ts("2026-12-18"))
        self.assertNotIn("2026-12-10", self.s.days)          # lebih dari 7 hari dibuang
        r7 = self.s.report({}, days=7, today="2026-12-18")
        self.assertEqual(r7["days"], 7)
        self.assertEqual([d["day"] for d in r7["per_day"]][0], "2026-12-12")
        self.assertEqual(r7["total"]["dc"], 3)
        self.assertEqual(r7["total"]["hang"], 1)
        r1 = self.s.report({}, days=1, today="2026-12-18")
        self.assertEqual((r1["total"]["dc"], r1["total"]["fail"]), (1, 1))

    def test_save_load_and_reset(self):
        self.s.add("9", "dc")
        self.assertTrue(self.s.save())
        self.assertFalse(self.s.save())                       # tidak ada perubahan
        s2 = st.AfkStats(self.path)
        self.assertEqual(s2.report({}, days=1)["total"]["dc"], 1)
        s2.reset()
        self.assertEqual(st.AfkStats(self.path).report({}, days=7)["rows"], [])
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("rusak")
        self.assertEqual(st.AfkStats(self.path).days, {})

    def test_fmt(self):
        self.assertEqual(st.fmt_duration(59), "0 mnt")
        self.assertEqual(st.fmt_duration(3600 * 2 + 600), "2 jam 10 mnt")


class WatchdogHookTest(unittest.TestCase):
    def test_watchdog_reports_events(self):
        store = helpers.FakeStore({"1": "satu"})
        launcher = helpers.FakeLauncher()
        w = aw.AfkWatchdog(store, launcher, helpers.FakeWinMgr())
        got = []
        w.on_stat = lambda uid, kind: got.append((uid, kind))
        w._schedule_rejoin("1", "satu", "CODE_277", 30)
        w._schedule_rejoin("1", "satu", "CODE_277", 30)     # sudah antre: bukan kejadian baru
        w._pending_rejoins.clear()
        w._schedule_rejoin("1", "satu", "Restart Bergilir", 5)   # restart terjadwal bukan putus
        self.assertEqual(got, [("1", "dc")])
        # masuk lagi berhasil & gagal
        w._pending_rejoins = {"1": time.time() - 1}
        launcher.account_targets["1"] = {"place_id": "1", "mode": "public"}
        w._internet_ok = lambda: True
        w._hung_roblox_pids = lambda: set()
        launcher._launching.add("1")      # jangan dianggap tertutup lagi
        w._check_disconnects_and_rejoin()
        launcher.launch_result = (False, "gagal (palsu)")
        w._pending_rejoins = {"1": time.time() - 1}
        w._check_disconnects_and_rejoin()
        self.assertEqual([k for _, k in got], ["dc", "rejoin", "fail"])


if __name__ == "__main__":
    unittest.main()
