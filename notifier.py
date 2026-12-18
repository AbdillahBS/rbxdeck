"""Notifikasi ke HP lewat webhook Discord.

Jaga AFK mengirim kejadian ke sini (akun putus, gagal masuk lagi, Roblox macet, internet putus...).
Kejadian yang berdekatan digabung jadi satu pesan supaya HP tidak berbunyi terus, dan pesan yang
belum terkirim (misalnya karena internet putus) disimpan lalu dikirim saat koneksi kembali.

Setelan disimpan di rbxdeck_notif.json di samping aplikasi. File itu pribadi: link webhook memberi
siapa pun akses mengirim pesan ke channel Discord kamu, jadi jangan dibagikan.
"""
from collections import deque
from datetime import datetime
import json
from pathlib import Path
import re
import threading
import time
from typing import Callable, Deque, Optional, Tuple

import requests

RE_WEBHOOK = re.compile(r"^https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+/?$")
SUMMARY_CHOICES = (0, 1, 3, 6)  # jam; 0 = mati
AVATAR_URL = "https://rbxdeck.vercel.app/img/apple-touch-icon.png"


class DiscordNotifier:
    FILE = "rbxdeck_notif.json"
    BATCH_SEC = 15        # tunggu sebentar supaya akun yang putus bersamaan masuk satu pesan
    MAX_LEN = 1900        # batas Discord 2000 karakter per pesan
    RETRY_SEC = 30

    def __init__(self, path: str = FILE, user_agent: str = "RbxDeck"):
        self.path = Path(path)
        self.user_agent = user_agent
        self.url = ""
        self.enabled = False
        self.each_dc = False          # kabari juga setiap akun putus & masuk lagi (bukan cuma masalah)
        self.summary_hours = 0
        self.last_sent = ""
        self.last_error = ""
        self.summary_provider: Optional[Callable[[], Optional[str]]] = None

        self._queue: Deque[Tuple[float, str]] = deque(maxlen=60)
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._next_summary_ts = 0.0
        self.load()

    # ---------------- setelan ----------------
    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        url = str(data.get("url", "")).strip()
        self.url = url if RE_WEBHOOK.match(url) else ""
        self.enabled = bool(data.get("enabled")) and bool(self.url)
        self.each_dc = bool(data.get("each_dc"))
        hours = data.get("summary_hours", 0)
        self.summary_hours = hours if hours in SUMMARY_CHOICES else 0
        self._reset_summary_clock()

    def save(self):
        data = {"url": self.url, "enabled": self.enabled, "each_dc": self.each_dc,
                "summary_hours": self.summary_hours}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def configure(self, opts: dict) -> Tuple[bool, str]:
        """Ubah setelan dari halaman Jaga AFK. Mengembalikan (berhasil, pesan)."""
        if "url" in opts:
            url = str(opts.get("url") or "").strip()
            if url and not RE_WEBHOOK.match(url):
                return False, "Link webhook tidak dikenali. Salin dari Discord: Edit Channel > Integrations > Webhooks > Copy Webhook URL."
            self.url = url
            if not url:
                self.enabled = False
        if "enabled" in opts:
            if opts["enabled"] and not self.url:
                return False, "Tempel link webhook Discord dulu."
            self.enabled = bool(opts["enabled"])
        if "each_dc" in opts:
            self.each_dc = bool(opts["each_dc"])
        if "summary_hours" in opts:
            try:
                hours = int(opts["summary_hours"])
            except (TypeError, ValueError):
                hours = 0
            self.summary_hours = hours if hours in SUMMARY_CHOICES else 0
            self._reset_summary_clock()
        try:
            self.save()
        except OSError as exc:
            return False, f"Setelan notifikasi gagal disimpan: {exc}"
        if self.enabled:
            self.start()
        return True, "Setelan notifikasi disimpan."

    def state(self) -> dict:
        return {
            "url": self.url, "enabled": self.enabled, "each_dc": self.each_dc,
            "summary_hours": self.summary_hours, "last_sent": self.last_sent, "last_error": self.last_error,
            "pending": len(self._queue),
        }

    def _reset_summary_clock(self):
        self._next_summary_ts = time.time() + self.summary_hours * 3600 if self.summary_hours else 0.0

    # ---------------- kirim ----------------
    def notify(self, text: str, important: bool = True):
        """important=False dipakai untuk kejadian yang sudah ditangani sendiri (putus lalu masuk lagi)."""
        if not self.enabled or not self.url:
            return
        if not important and not self.each_dc:
            return
        with self._lock:
            self._queue.append((time.time(), text))
        self.start()
        self._wake.set()

    def send_test(self) -> Tuple[bool, str]:
        if not self.url:
            return False, "Tempel link webhook Discord dulu."
        ok, msg = self._post("✅ Tes notifikasi RbxDeck berhasil. Kabar Jaga AFK akan dikirim ke channel ini.")
        return ok, ("Pesan tes terkirim. Cek Discord di HP kamu." if ok else msg)

    def send_now(self, text: str) -> Tuple[bool, str]:
        """Kirim langsung tanpa antre (dipakai saat aplikasi ditutup)."""
        if not self.enabled or not self.url:
            return False, "Notifikasi mati."
        return self._post(text)

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._worker, name="rbxdeck-notifier", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def _worker(self):
        while not self._stop.is_set():
            self._wake.wait(timeout=60)
            self._wake.clear()
            if self._stop.is_set():
                return
            if self._queue:
                # gabungkan kejadian yang datang berdekatan
                self._stop.wait(self.BATCH_SEC)
                self._flush()
            self._maybe_summary()

    def _flush(self):
        if not self.enabled or not self.url:
            with self._lock:
                self._queue.clear()
            return
        with self._lock:
            items = list(self._queue)
        if not items:
            return
        lines, used = [], 0
        for ts, text in items:
            line = f"`{datetime.fromtimestamp(ts).strftime('%H:%M')}` {text}"
            if used + len(line) + 1 > self.MAX_LEN and lines:
                break
            lines.append(line)
            used += len(line) + 1
        ok, _ = self._post("\n".join(lines))
        if ok:
            with self._lock:
                for _ in range(len(lines)):
                    if self._queue:
                        self._queue.popleft()
            if self._queue:
                self._wake.set()
        else:
            # Internet putus / Discord sibuk: coba lagi nanti, pesan tetap disimpan
            threading.Timer(self.RETRY_SEC, self._wake.set).start()

    def _maybe_summary(self):
        if not (self.enabled and self.summary_hours and self._next_summary_ts):
            return
        if time.time() < self._next_summary_ts:
            return
        self._next_summary_ts = time.time() + self.summary_hours * 3600
        text = None
        if self.summary_provider:
            try:
                text = self.summary_provider()
            except Exception:
                text = None
        if text:
            with self._lock:
                self._queue.append((time.time(), text))
            self._flush()

    def _post(self, content: str) -> Tuple[bool, str]:
        payload = {
            "username": "RbxDeck",
            "avatar_url": AVATAR_URL,
            "content": content[:2000],
            "allowed_mentions": {"parse": []},   # nama akun tidak pernah jadi mention
        }
        for _ in range(3):
            try:
                resp = requests.post(self.url, json=payload, timeout=10,
                                     headers={"User-Agent": self.user_agent})
            except requests.RequestException:
                self.last_error = "Belum bisa terhubung ke Discord (internet putus?). Pesan dikirim nanti."
                return False, self.last_error
            if resp.status_code == 429:
                try:
                    wait = float(resp.json().get("retry_after", 2))
                except ValueError:
                    wait = 2.0
                time.sleep(min(max(wait, 0.5), 30))
                continue
            if resp.status_code in (200, 204):
                self.last_sent = datetime.now().strftime("%H:%M")
                self.last_error = ""
                return True, "ok"
            if resp.status_code in (401, 403, 404):
                self.last_error = "Webhook ditolak Discord (mungkin sudah dihapus). Buat webhook baru lalu tempel lagi."
                with self._lock:
                    self._queue.clear()
                return False, self.last_error
            self.last_error = f"Discord menolak pesan (HTTP {resp.status_code})."
            return False, self.last_error
        self.last_error = "Discord sedang membatasi pesan. Dicoba lagi nanti."
        return False, self.last_error
