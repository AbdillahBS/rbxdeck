"""Kabar ke HP lewat Discord: link dicek, pesan digabung, tahan saat offline, 429 dicoba lagi, dipecah < 2000."""
import json
import os
import tempfile
import time
import unittest

from tests import helpers  # noqa: F401
import notifier as N
import requests

URL = "https://discord.com/api/webhooks/123456789/abcDEF-xyz_123"


class _Resp:
    def __init__(self, code, body=None):
        self.status_code, self._b = code, body or {}

    def json(self):
        return self._b


class NotifierTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "rbxdeck_notif.json")
        self.posts, self.mode = [], "ok"
        self._orig = (N.requests.post, N.DiscordNotifier.BATCH_SEC, N.DiscordNotifier.RETRY_SEC)
        N.requests.post = self._post
        N.DiscordNotifier.BATCH_SEC, N.DiscordNotifier.RETRY_SEC = 0.4, 0.5
        self.n = N.DiscordNotifier(self.path, user_agent="RbxDeck/test")

    def tearDown(self):
        self.n.stop()
        N.requests.post, N.DiscordNotifier.BATCH_SEC, N.DiscordNotifier.RETRY_SEC = self._orig
        self.tmp.cleanup()

    def _post(self, url, json=None, timeout=None, headers=None):
        if self.mode == "down":
            raise requests.ConnectionError("offline")
        if self.mode == "429once":
            self.mode = "ok"
            return _Resp(429, {"retry_after": 0.2})
        if self.mode == "404":
            return _Resp(404)
        self.posts.append((url, json, headers))
        return _Resp(204)

    def wait_posts(self, n, timeout=4.0):
        end = time.time() + timeout
        while time.time() < end and len(self.posts) < n:
            time.sleep(0.05)
        time.sleep(0.3)

    def test_configure_and_reload(self):
        self.assertFalse(self.n.configure({"url": "https://evil.example.com/api/webhooks/1/x"})[0])
        self.assertFalse(self.n.configure({"enabled": True})[0])          # belum ada link
        self.assertTrue(self.n.configure({"url": URL, "enabled": True, "summary_hours": 3})[0])
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"url": URL, "enabled": True, "each_dc": False, "summary_hours": 3})
        n2 = N.DiscordNotifier(self.path)
        self.assertEqual((n2.url, n2.enabled, n2.summary_hours), (URL, True, 3))

    def test_send_test(self):
        self.n.configure({"url": URL})
        ok, _ = self.n.send_test()
        self.assertTrue(ok)
        _, body, headers = self.posts[-1]
        self.assertTrue(body["content"].startswith("✅"))
        self.assertEqual(headers["User-Agent"], "RbxDeck/test")
        self.assertEqual(body["allowed_mentions"], {"parse": []})

    def test_batching_and_each_dc(self):
        self.n.configure({"url": URL, "enabled": True})
        self.n.notify("🟠 @a putus", important=False)        # tiap-putus mati: tidak dikirim
        for t in ("🔴 @a gagal", "🔴 @b gagal", "⛔ @c 273"):
            self.n.notify(t)
        self.wait_posts(1)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(self.posts[0][1]["content"].count("\n"), 2)
        self.assertNotIn("putus", self.posts[0][1]["content"])
        self.posts.clear()
        self.n.configure({"each_dc": True})
        self.n.notify("🟠 @a putus", important=False)
        self.wait_posts(1)
        self.assertEqual(len(self.posts), 1)

    def test_offline_then_back_and_errors(self):
        self.n.configure({"url": URL, "enabled": True})
        self.mode = "down"
        self.n.notify("🔴 @x gagal saat offline")
        time.sleep(1.0)
        self.assertEqual(self.posts, [])
        self.assertEqual(self.n.state()["pending"], 1)
        self.assertIn("internet", self.n.state()["last_error"])
        self.mode = "ok"
        self.wait_posts(1)
        self.assertIn("offline", self.posts[0][1]["content"])
        self.assertEqual(self.n.state()["pending"], 0)
        self.posts.clear()
        self.mode = "429once"
        self.n.notify("🔴 rate")
        self.wait_posts(1)
        self.assertEqual(len(self.posts), 1)
        self.mode = "404"
        self.n.notify("🔴 webhook dihapus")
        time.sleep(1.0)
        self.assertEqual(self.n.state()["pending"], 0)
        self.assertIn("dihapus", self.n.state()["last_error"])

    def test_summary_disabled_and_split(self):
        self.n.configure({"url": URL, "enabled": True, "summary_hours": 1})
        self.n.summary_provider = lambda: "📊 Ringkasan: 7/7"
        self.n._next_summary_ts = time.time() - 1
        self.n._wake.set()
        self.wait_posts(1)
        self.assertIn("Ringkasan", self.posts[0][1]["content"])
        self.n.configure({"enabled": False})
        self.posts.clear()
        self.n.notify("x")
        time.sleep(0.8)
        self.assertEqual(self.posts, [])
        self.n.configure({"enabled": True})
        for i in range(40):
            self.n.notify(f"🔴 @akun{i} gagal dimasukkan ulang: " + "x" * 80)
        end = time.time() + 8
        while time.time() < end and sum(p[1]["content"].count("@akun") for p in self.posts) < 40:
            time.sleep(0.1)
        self.assertGreaterEqual(len(self.posts), 2)
        self.assertTrue(all(len(p[1]["content"]) <= 2000 for p in self.posts))
        self.assertEqual(sum(p[1]["content"].count("@akun") for p in self.posts), 40)


if __name__ == "__main__":
    unittest.main()
