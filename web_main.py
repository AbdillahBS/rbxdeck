"""
RbxDeck — aplikasi utama dengan tampilan HTML (pywebview + WebView2).

Pengganti tampilan customtkinter di main.py. Mesin di belakangnya SAMA persis:
core_launcher (akun, peluncur, kunci multi-akun), afk_watchdog (Jaga AFK), input_automation
(macro, Auto Klik, Gerak Barengan, Sentil, hotkey F6-F12), optimizer (Mode Hemat) dan
window_manager (atur jendela, F7). Yang berubah hanya cara menampilkan & menerima klik.

Jalankan:  python web_main.py
RbxDeck lama (main.py) masih bisa dipakai, tapi jangan dua-duanya sekaligus: keduanya memakai
kunci multi-akun, hotkey dan Watchdog yang sama. Versi ini menolak menyala selama main.py jalan.
"""

import ctypes
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import psutil
import pystray
import requests
import webview
import win32api
import win32clipboard
import win32con
import win32gui
import win32process
import winreg
from PIL import Image, ImageDraw

from afk_stats import STATS_FILE, AfkStats
from afk_watchdog import AfkWatchdog
from app_version import DOWNLOAD_PAGE_URL, UPDATE_INFO_URL, VERSION as APP_VERSION, is_newer
from core_launcher import AccountStore, MultiInstanceManager, RobloxLauncher
from input_automation import KEY_MAP, InputAutomationManager
from notifier import DiscordNotifier
import updater
import session_resume
from session_resume import AUTOSTART_ARG, SESSION_FILE, SessionKeeper, windows_shutting_down
from optimizer import SystemOptimizer
from window_manager import RobloxWindowManager

if getattr(sys, "frozen", False):
    # Versi exe (PyInstaller): data (accounts.json, log, setelan, macros) disimpan di samping exe,
    # tampilan webui\ ikut dibundel di dalam exe (folder sementara yang dihapus saat app ditutup).
    HERE = Path(sys.executable).resolve().parent
    RES = Path(getattr(sys, "_MEIPASS", HERE))
else:
    HERE = Path(__file__).resolve().parent
    RES = HERE
ROBLOX_EXE = "robloxplayerbeta.exe"
WINDOW_TITLE = "RbxDeck · Multi-Roblox & AFK Suite"
SINGLE_INSTANCE = "Local\\RbxDeck_HTML_SingleInstance"
# Akun yang jendelanya terbuka tapi belum masuk game selama ini (detik) diberi peringatan.
# (main.py memakai nama ini tanpa pernah mendefinisikannya, jadi peringatannya tidak pernah muncul.)
JOIN_CHECK_TIMEOUT = 90
NUDGE_KEYS = ["E", "Q", "R", "F", "1", "2", "3", "4", "Space", "left_click"]
# Alamat info versi; bisa diganti lewat variabel lingkungan untuk uji update di PC sendiri
UPDATE_URL = os.environ.get("RBXDECK_UPDATE_INFO_URL") or UPDATE_INFO_URL
LOG_FILE = "romanager.log"


def hemat_badge(key, ultimate=False) -> str:
    if ultimate:
        return "ULTIMATE"
    key = key or "standar"
    return {"standar": "BIASA", "kentang": "KENTANG"}.get(key, key.upper())


def old_app_running() -> bool:
    """RbxDeck lama (python main.py di folder ini) sedang jalan?"""
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() not in ("python.exe", "pythonw.exe"):
                continue
            if any(a.lower().endswith("main.py") and not a.lower().endswith("web_main.py") for a in p.cmdline()[1:]) \
                    and Path(p.cwd()) == HERE:
                return True
        except (psutil.Error, OSError):
            pass
    return False


def set_clipboard(text: str) -> bool:
    for _ in range(10):
        try:
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardText(text, win32clipboard.CF_UNICODETEXT)
            finally:
                win32clipboard.CloseClipboard()
            return True
        except Exception:
            time.sleep(0.05)  # dipegang aplikasi lain sesaat
    return False


# ======================================================================
# CCTV: gambar langsung jendela Roblox (thumbnail DWM) ditempel ke jendela HTML
# ======================================================================
class _DwmProps(ctypes.Structure):
    _fields_ = [
        ("dwFlags", wintypes.DWORD),
        ("rcDestination", wintypes.RECT),
        ("rcSource", wintypes.RECT),
        ("opacity", ctypes.c_ubyte),
        ("fVisible", wintypes.BOOL),
        ("fSourceClientAreaOnly", wintypes.BOOL),
    ]


_TNP_RECTDESTINATION, _TNP_RECTSOURCE, _TNP_VISIBLE, _TNP_CLIENTONLY = 0x1, 0x2, 0x8, 0x10


class CctvHost:
    """
    Thumbnail DWM digambar Windows DI ATAS isi halaman, jadi posisinya dikirim dari JavaScript
    setiap kali halaman discroll / diubah ukurannya, lalu dipotong ke area scroll yang terlihat.
    Hanya menampilkan: tidak mengubah apa pun pada jendela Roblox.
    """

    def __init__(self):
        self._dwm = ctypes.WinDLL("dwmapi")
        self._dwm.DwmRegisterThumbnail.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.POINTER(ctypes.c_void_p)]
        self._dwm.DwmUnregisterThumbnail.argtypes = [ctypes.c_void_p]
        self._dwm.DwmUpdateThumbnailProperties.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DwmProps)]
        self._thumbs = {}  # hwnd sumber -> [handle, state terakhir]
        self._lock = threading.Lock()
        self._host = 0

    def _host_hwnd(self) -> int:
        if not self._host or not win32gui.IsWindow(self._host):
            self._host = win32gui.FindWindow(None, WINDOW_TITLE) or 0
        return self._host

    def sync(self, payload: dict) -> int:
        """payload = {dpr, clip:[l,t,r,b], tiles:[{hwnd, box:[l,t,r,b]}]} dalam piksel CSS."""
        with self._lock:
            host = self._host_hwnd()
            if not host:
                return 0
            dpr = float(payload.get("dpr") or 1.0)
            px = lambda v: int(round(v * dpr))  # noqa: E731
            cl, ct, cr, cb = (px(v) for v in payload.get("clip", (0, 0, 0, 0)))
            wanted = {}
            for t in payload.get("tiles", []):
                try:
                    wanted[int(t["hwnd"])] = [px(v) for v in t["box"]]
                except (KeyError, TypeError, ValueError):
                    pass
            for hwnd in [h for h in self._thumbs if h not in wanted or not win32gui.IsWindow(h)]:
                self._drop(hwnd)
            shown = 0
            for hwnd, box in wanted.items():
                if not win32gui.IsWindow(hwnd):
                    continue
                if hwnd not in self._thumbs:
                    handle = ctypes.c_void_p()
                    if self._dwm.DwmRegisterThumbnail(host, hwnd, ctypes.byref(handle)) != 0:
                        continue
                    self._thumbs[hwnd] = [handle, None]
                shown += self._place(hwnd, box, (cl, ct, cr, cb))
            return shown

    def _place(self, hwnd: int, box, clip) -> int:
        handle, last = self._thumbs[hwnd]
        try:
            _, _, sw, sh = win32gui.GetClientRect(hwnd)
        except Exception:
            sw = sh = 0
        dest = None
        if sw > 0 and sh > 0:  # diperkecil ke taskbar: ukuran klien 0, tidak ada yang bisa digambar
            bl, bt, br, bb = box
            bw, bh = br - bl, bb - bt
            scale = min(bw / sw, bh / sh)  # pertahankan perbandingan, sisanya jadi pita gelap
            dw, dh = int(sw * scale), int(sh * scale)
            dl, dt = bl + (bw - dw) // 2, bt + (bh - dh) // 2
            dest = (dl, dt, dl + dw, dt + dh)
        visible = False
        clipped = src = None
        if dest:
            clipped = (max(dest[0], clip[0]), max(dest[1], clip[1]), min(dest[2], clip[2]), min(dest[3], clip[3]))
            visible = clipped[2] > clipped[0] and clipped[3] > clipped[1]
            if visible:
                dw, dh = dest[2] - dest[0], dest[3] - dest[1]
                fx = lambda x: int(round((x - dest[0]) * sw / dw))  # noqa: E731
                fy = lambda y: int(round((y - dest[1]) * sh / dh))  # noqa: E731
                src = (fx(clipped[0]), fy(clipped[1]), fx(clipped[2]), fy(clipped[3]))
        state = (visible, clipped, src)
        if state != last:
            props = _DwmProps()
            props.dwFlags = _TNP_VISIBLE | _TNP_CLIENTONLY
            props.fSourceClientAreaOnly = True
            props.fVisible = visible
            if visible:
                props.dwFlags |= _TNP_RECTDESTINATION | _TNP_RECTSOURCE
                props.rcDestination = wintypes.RECT(*clipped)
                props.rcSource = wintypes.RECT(*src)
            self._dwm.DwmUpdateThumbnailProperties(handle, ctypes.byref(props))
            self._thumbs[hwnd][1] = state
        return int(visible)

    def _drop(self, hwnd: int):
        handle, _ = self._thumbs.pop(hwnd)
        try:
            self._dwm.DwmUnregisterThumbnail(handle)
        except Exception:
            pass

    def clear(self):
        with self._lock:
            for hwnd in list(self._thumbs):
                self._drop(hwnd)

    def placements(self) -> dict:
        """(untuk pengujian) posisi terakhir tiap thumbnail."""
        with self._lock:
            return {h: s for h, (_, s) in self._thumbs.items()}


# ======================================================================
# API untuk JavaScript (window.pywebview.api.*)
# Semua atribut diawali '_' supaya pywebview tidak ikut membuka isi objek mesin ke halaman.
# ======================================================================
class WebApi:
    def __init__(self, accounts_path: Path):
        self._dir = Path(accounts_path).parent
        self._store = AccountStore(str(accounts_path))
        self._window = None
        self._cctv = CctvHost()
        self._lock = threading.RLock()          # mode Irit/Normal & aturan Mode Hemat
        self._log_lock = threading.Lock()
        self._started = False
        self._closing = False
        self._logs = []                          # {time, level, source, msg}, maks 500 (sama dengan versi lama)
        self._log_total = 0                      # jumlah catatan sejak dibuka (untuk tahu ada baris baru)
        self._events = deque(maxlen=200)         # notifikasi & status untuk halaman (diambil lewat tick)
        self._event_seq = 0
        self._data_ver = 1                       # naik setiap akun / tim / favorit berubah
        self._pid_power_modes = {}
        self._policy_seen = set()
        self._mem = {"roblox_count": 0, "roblox_procs": [], "roblox_mb": 0,
                     "ram_used_gb": 0, "ram_total_gb": 0, "ram_percent": 0}
        self._mutex_warn = ""
        self._wave = {"on": True, "size": 2, "pause": 14.0, "action": "Kecilkan AFK"}
        self._ui_visible = True
        self._status_wake = threading.Event()
        self._tray = None
        self._fav_sync_running = False
        self._allowed_cache = (0.0, set())
        self._cool_cache = (0.0, None)
        self._mutex = self._launcher = self._win = self._opt = self._wd = self._inp = None
        self._update = None                      # info versi baru dari website (kalau ada)
        self._notifier = None
        self._summary_base = None
        self._update_notified = ""
        self._update_info = None    # isi info.json lengkap (file & sha256) untuk update sekali klik
        self._update_busy = False
        self._boot_notice = None    # pesan hasil update, ditampilkan sekali saat halaman siap
        self._session = SessionKeeper(str(self._dir / SESSION_FILE))
        self._session_hold = False  # sesi lama belum dijawab (lanjutkan / tidak): jangan ditimpa dulu
        self._resume_offer = None   # sesi lama yang ditawarkan untuk dilanjutkan (dibuka manual)
        self._resume_pending = None
        self._stats = AfkStats(str(self._dir / STATS_FILE))

    # ------------------------------------------------------------------
    # MULAI & SELESAI
    # ------------------------------------------------------------------
    def start(self) -> dict:
        """Dipanggil halaman setelah siap. Mesin dibuat di sini (bukan saat impor) supaya bisa ditolak dulu."""
        with self._lock:
            if self._started:
                return {"ok": True}
            if old_app_running():
                return {"ok": False, "reason": "old_app"}
            self._mutex = MultiInstanceManager()
            self._launcher = RobloxLauncher(self._store, self._mutex)
            self._win = RobloxWindowManager(self._store, self._launcher)
            self._opt = SystemOptimizer(self._launcher)
            self._wd = AfkWatchdog(self._store, self._launcher, self._win, self._opt)
            self._inp = InputAutomationManager(self._win)
            self._started = True
        self._add_log("INFO", "Sistem", "RbxDeck siap digunakan.")
        self._check_mutex()
        self._win.start_hotkey_listener()
        self._inp.nudge_targets_provider = self._nudge_target_hwnds
        self._inp.on_event = self._on_input_event
        self._inp.start_hotkeys()
        self._wd.on_log_callback = self._append_watchdog_log
        self._store.on_change = self._bump
        self._notifier = DiscordNotifier(user_agent=f"RbxDeck/{APP_VERSION}")
        self._notifier.summary_provider = self._afk_summary
        self._wd.on_notify = self._notifier.notify
        self._wd.on_stat = self._stats.add
        if self._notifier.enabled:
            self._notifier.start()
        self._wd.start()
        self._check_resume()   # sebelum status worker mulai mencatat sesi baru
        self._opt.apply_cleanup_prefs()   # Bersihkan RAM & Hapus Sampah otomatis (diingat antar sesi)
        self._start_join_checker()
        self._start_status_worker()
        self._start_update_checker()
        self._report_last_update()
        return {"ok": True}

    def _shutdown(self):
        if self._closing:
            return
        self._closing = True
        self._status_wake.set()
        if self._tray:
            try:
                self._tray.stop()
            except Exception:
                pass
            self._tray = None
        self._cctv.clear()
        if not self._started:
            return
        self._end_session()
        self._stats.save()
        self._notify_closing()
        for fn in (self._inp.stop_hotkeys, self._wd.stop, self._opt.restore_all_on_exit,
                   self._win.stop_hotkey_listener, self._mutex.disable):
            try:
                fn()
            except Exception:
                pass

    def _notify_closing(self):
        """Kabari HP kalau RbxDeck ditutup saat Jaga AFK masih menjaga akun."""
        n, wd = self._notifier, self._wd
        if not (n and n.enabled and (wd.anti_kick_enabled or wd.auto_rejoin_enabled)):
            return
        if not self._launcher.account_targets:
            return
        text = "⏹️ RbxDeck ditutup. Akun tidak dijaga lagi sampai RbxDeck dibuka."
        if windows_shutting_down():
            text = ("💻 Laptop dimatikan / restart. "
                    + ("Jaga AFK lanjut otomatis setelah laptop menyala & masuk Windows lagi."
                       if session_resume.get_autostart()["on"] else
                       "Akun tidak dijaga sampai RbxDeck dibuka lagi."))
        t = threading.Thread(target=n.send_now, args=(text,), daemon=True)
        t.start()
        t.join(4)   # jangan menahan penutupan aplikasi lama-lama

    def quit_app(self) -> bool:
        def later():
            time.sleep(0.25)  # balasan panggilan ini dikirim ke halaman dulu, baru jendela ditutup
            self._window.destroy()

        threading.Thread(target=later, daemon=True).start()
        return True

    # ---------- Tutup ke pojok (tray) ----------
    @staticmethod
    def _tray_image():
        try:
            return Image.open(RES / "webui" / "img" / "logo-256.png").convert("RGBA").resize((64, 64), Image.LANCZOS)
        except OSError:
            img = Image.new("RGB", (64, 64), color=(16, 185, 129))
            ImageDraw.Draw(img).rectangle([16, 16, 48, 48], fill=(11, 13, 16))
            return img

    def hide_to_tray(self) -> bool:
        self._ui_visible = False
        self._window.hide()
        if self._tray:
            return True
        menu = pystray.Menu(
            pystray.MenuItem("Buka RbxDeck", lambda: self._restore_from_tray(), default=True),
            pystray.MenuItem("Bersihkan RAM", lambda: self._opt.trim_roblox_ram()),
            pystray.MenuItem("Keluar Total", lambda: self._quit_from_tray()),
        )
        self._tray = pystray.Icon("RbxDeck", self._tray_image(), "RbxDeck", menu)
        threading.Thread(target=self._tray.run, daemon=True).start()
        return True

    def _restore_from_tray(self):
        if self._tray:
            self._tray.stop()
            self._tray = None
        self._window.show()
        self._ui_visible = True
        self._status_wake.set()

    def _quit_from_tray(self):
        if self._tray:
            self._tray.stop()
            self._tray = None
        self._window.destroy()

    def _on_minimized(self):
        self._ui_visible = False

    def _on_restored(self):
        self._ui_visible = True
        self._status_wake.set()

    # ------------------------------------------------------------------
    # LOG, NOTIFIKASI & DATA UNTUK HALAMAN
    # ------------------------------------------------------------------
    def _emit(self, kind: str, **data):
        with self._log_lock:
            self._event_seq += 1
            self._events.append({"id": self._event_seq, "kind": kind, **data})

    def _toast(self, title: str, msg: str, kind: str = "info", ms: int = 3600):
        self._emit("toast", title=title, msg=msg, type=kind, ms=ms)

    def _status(self, text: str):
        self._emit("status", text=text)

    def _bump(self):
        self._data_ver += 1

    def _add_log(self, level: str, source: str, message: str):
        entry = {"time": datetime.now().strftime("%H:%M:%S"), "level": level.upper(),
                 "source": source, "msg": message.strip()}
        with self._log_lock:
            self._log_total += 1
            self._logs.append(entry)
            if len(self._logs) > 500:
                self._logs = self._logs[-500:]
            try:
                with open(self._dir / LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(f"[{entry['time']}] [{entry['level']}] [{entry['source']}] {entry['msg']}\n")
            except OSError:
                pass

    @staticmethod
    def _watchdog_log_level(line: str) -> str:
        """Sama dengan RoManagerApp._watchdog_log_level: hanya kegagalan nyata yang ERROR."""
        low = line.lower()
        if "gagal" in low or "error" in low or "dihentikan" in low:
            return "ERROR"
        if "rejoin ok" in low:
            return "OK"
        if (" putus (" in low or "dilewati" in low or "melewati" in low or "dialihkan" in low or "menutup semua" in low
                or "belum bisa dihubungi" in low or "tidak dimasukkan ulang" in low):
            return "WARN"
        return "INFO"

    def _on_input_event(self, kind: str, data: dict):
        """Notifikasi dari mesin macro (dipanggil dari thread hotkey/rekam)."""
        if kind == "rec_start":
            self._emit("toast", title="Sedang merekam macro", type="error", ms=5000, tag="rec",
                       msg="Klik/tekan tombol di jendela Roblox. Tekan F9 lagi untuk berhenti.")
            self._add_log("INFO", "Macro", "Mulai merekam macro.")
        elif kind == "rec_stop":
            count, saved = int(data.get("count", 0)), data.get("saved", "")
            self._emit("toast_drop", tag="rec")
            if saved:
                self._emit("macro", action="saved", name=saved, count=count,
                           presets=self._inp.list_saved_macros())
                self._add_log("INFO", "Macro", f"Perekaman berhenti: {count} aksi, tersimpan sebagai '{saved}'.")
            elif count:
                self._toast("Perekaman berhenti", f"{count} aksi terekam (belum disimpan).", "ok")
            else:
                self._toast("Perekaman berhenti", "Belum ada aksi terekam. Klik/tekan di jendela Roblox saat merekam.", "warn")

    def _append_watchdog_log(self, line: str):
        self._add_log(self._watchdog_log_level(line), "AFK", line)

    def _accounts_payload(self) -> list:
        out = []
        for uid, acc in list(self._store.accounts.items()):
            out.append({
                "uid": str(uid),
                "username": acc.get("username", str(uid)),
                "display_name": acc.get("display_name") or "",
                "tag": acc.get("tag", ""),
                "robux": acc.get("robux", 0),
                "avatar_url": acc.get("avatar_url", ""),
                "is_main": bool(acc.get("is_main", False)),
                "has_note": bool(acc.get("note_enc") or acc.get("note")),  # isinya tidak dikirim
                "login_expired": bool(acc.get("login_expired")),
            })
        return out

    def _favorites_payload(self) -> list:
        return [{"id": f.get("id", ""), "name": f.get("name", ""), "link": f.get("link", ""),
                 "place_id": f.get("place_id", ""), "icon_url": f.get("icon_url", "")}
                for f in list(self._store.favorites)]

    def get_data(self) -> dict:
        return {
            "accounts": self._accounts_payload(),
            "teams": {k: list(v) for k, v in self._store.teams.items()},
            "favorites": self._favorites_payload(),
            "data_ver": self._data_ver,
        }

    # ---------- Pemberitahuan pembaruan ----------
    UPDATE_RECHECK_SEC = 6 * 3600   # aplikasi AFK sering dibiarkan menyala seharian

    def _start_update_checker(self):
        def worker():
            time.sleep(8)  # biarkan layar pembuka & mesin selesai dulu
            while not self._closing:
                self._check_update_once()
                end = time.time() + self.UPDATE_RECHECK_SEC
                while time.time() < end:
                    if self._closing:
                        return
                    time.sleep(5)

        threading.Thread(target=worker, daemon=True, name="update-check").start()

    def _check_update_once(self):
        """Baca info.json di website. Tidak mengirim data apa pun selain permintaan biasa."""
        try:
            r = requests.get(UPDATE_URL, timeout=10,
                             headers={"User-Agent": f"RbxDeck/{APP_VERSION}", "Cache-Control": "no-cache"})
            if r.status_code != 200:
                return
            info = r.json()
        except (requests.RequestException, ValueError):
            return
        if not isinstance(info, dict):
            return
        remote = str(info.get("version") or "").strip()
        if not remote or not is_newer(remote, APP_VERSION):
            return
        notes = [str(n) for n in (info.get("notes") or []) if str(n).strip()][:8]
        self._update_info = info
        self._update = {"version": remote, "notes": notes, "date": str(info.get("date") or ""),
                        "size_mb": info.get("size_mb") or 0}
        if self._update_notified == remote:
            return
        self._update_notified = remote
        self._add_log("INFO", "Sistem", f"Versi baru RbxDeck {remote} tersedia (kamu memakai {APP_VERSION}).")
        self._emit("update", **self._update)

    def open_download(self) -> bool:
        webbrowser.open(DOWNLOAD_PAGE_URL)
        return True

    # ---------- Update sekali klik ----------
    @staticmethod
    def _roblox_count() -> int:
        n = 0
        for proc in psutil.process_iter(["name"]):
            if (proc.info.get("name") or "").lower() == ROBLOX_EXE:
                n += 1
        return n

    def install_update(self, close_roblox: bool = False) -> dict:
        info = self._update_info
        if not self._update or not info:
            return {"ok": False, "msg": "Belum ada versi baru."}
        if not getattr(sys, "frozen", False):
            self.open_download()
            return {"ok": False, "browser": True,
                    "msg": "Update otomatis hanya untuk versi exe. Halaman download dibuka."}
        if self._update_busy:
            return {"ok": True, "started": True}
        running = self._roblox_count()
        if running and not close_roblox:
            return {"ok": False, "need_close": True, "count": running}
        self._update_busy = True
        threading.Thread(target=self._do_update, args=(dict(info), bool(close_roblox)), daemon=True).start()
        return {"ok": True, "started": True}

    def _do_update(self, info: dict, close_roblox: bool):
        version = str(info.get("version"))
        try:
            if close_roblox:
                # Matikan penjaga dulu, kalau tidak Jaga AFK langsung membuka Roblox-nya lagi
                self._wd.auto_rejoin_enabled = False
                self._wd.anti_kick_enabled = False
                self._launcher.account_targets.clear()
                self._mutex.close_existing_roblox()
                self._add_log("INFO", "Sistem", "Semua Roblox ditutup untuk memasang update.")
            self._emit("update_progress", stage="download", pct=0, text="Mengunduh update...")
            staged = updater.download_and_stage(
                info, UPDATE_URL, f"RbxDeck/{APP_VERSION}",
                on_progress=lambda pct: self._emit("update_progress", stage="download", pct=pct,
                                                   text=f"Mengunduh update... {pct}%"))
            self._emit("update_progress", stage="install", pct=100,
                       text="Memasang update. RbxDeck tertutup sebentar lalu terbuka lagi sendiri.")
            self._add_log("INFO", "Sistem", f"Memasang RbxDeck {version}...")
            updater.launch_installer(staged, HERE, version)
            time.sleep(3.0)   # halaman membaca status tiap 1,5 detik: beri waktu pesan "Memasang" tampil
            self._window.destroy()
        except Exception as exc:
            msg = str(exc) if isinstance(exc, updater.UpdateError) else f"Update gagal: {exc}"
            self._add_log("ERROR", "Sistem", msg)
            self._emit("update_progress", stage="error", pct=0, text=msg)
        finally:
            self._update_busy = False

    def _take_boot_notice(self):
        notice, self._boot_notice = self._boot_notice, None
        return notice

    def _report_last_update(self):
        result = updater.read_result(HERE)
        if not result:
            return
        if result.startswith("ok"):
            ver = result[2:].strip() or APP_VERSION
            self._add_log("OK", "Sistem", f"RbxDeck berhasil diperbarui ke versi {ver}.")
            self._boot_notice = {"title": "Update selesai", "msg": f"RbxDeck sekarang versi {ver}. Akun & setelan tetap aman.",
                                 "type": "ok"}
        else:
            why = result[5:].strip() if result.startswith("gagal") else result
            self._add_log("ERROR", "Sistem", f"Update gagal dipasang, versi lama dipakai lagi: {why}")
            self._boot_notice = {"title": "Update gagal", "msg": f"Versi lama dipakai lagi. {why}", "type": "error"}

    def get_boot(self) -> dict:
        inp = self._inp
        return {
            **self.get_data(),
            "app_version": APP_VERSION,
            "update": self._update,
            "notice": self._take_boot_notice(),
            "resume_offer": self._resume_offer,
            "client_count": len(self._launcher.find_roblox_executables()),
            "client_path": self._launcher.custom_exe_path or "",
            "hemat_badge": hemat_badge(self._opt.active_fps_key, self._opt.ultimate_active),
            "macro_presets": inp.list_saved_macros(),
            "auto_click_actions": ["left_click", "right_click", "hold_left"] + list(KEY_MAP.keys()),
            "nudge_keys": NUDGE_KEYS,
            "input": {
                "rec_kb": inp.rec_opt_keyboard, "rec_click": inp.rec_opt_mouse_click, "rec_move": inp.rec_opt_mouse_move,
                "loop": "Loop ∞" if inp.play_loop_infinite else f"{inp.play_loop_count}x",
                "speed": f"{inp.play_speed:.1f}x", "target": inp.play_target_mode,
                "multi_mode": inp.play_multi_mode,
                "targets": len(inp.macro_target_hwnds),
                "mirror_kb": inp.mirror_keyboard, "mirror_ms": inp.mirror_mouse,
                "clicker_action": inp.clicker_action, "clicker_ms": inp.clicker_interval_ms,
                "nudge_key": inp.nudge_key, "nudge_s": int(inp.nudge_interval_s),
            },
            "log_events_since": self._event_seq,
        }

    def tick(self, since: int = 0) -> dict:
        """Status yang berubah terus (dipanggil halaman tiap ~1,5 detik)."""
        m, inp, wd = self._mem, self._inp, self._wd
        with self._log_lock:
            events = [e for e in self._events if e["id"] > since]
            errs = sum(1 for e in self._logs if e["level"] == "ERROR")
            n_logs = len(self._logs)
        return {
            "count": m["roblox_count"], "roblox_mb": m["roblox_mb"], "ram_percent": m["ram_percent"],
            "running": {str(u): p for u, p in list(self._launcher.active_pids.items())},
            "mirror": bool(inp.mirror_active), "clicker": bool(inp.clicker_active),
            "recording": bool(inp.recording_active), "playback": bool(inp.playback_active),
            "nudge": bool(inp.nudge_active), "nudge_status": inp.nudge_status,
            "macro_status": inp.playback_status_text,
            "afk": bool(wd.anti_kick_enabled or wd.auto_rejoin_enabled),
            "mutex_warn": "" if self._mutex._mutex_handle else self._mutex_warn,
            "log_count": n_logs, "log_errors": errs, "log_seq": self._log_total,
            "data_ver": self._data_ver,
            "hemat_badge": hemat_badge(self._opt.active_fps_key, self._opt.ultimate_active),
            "events": events,
        }

    # ------------------------------------------------------------------
    # LATAR: status tiap 2 detik, cek masuk game, kunci multi-akun
    # ------------------------------------------------------------------
    def _start_status_worker(self):
        def worker():
            time.sleep(0.6)
            while not self._closing:
                t0 = time.perf_counter()
                try:
                    # PID akun yang sudah mati dilepas, supaya tanda hijau kartu akun hilang
                    for uid in list(self._launcher.active_pids):
                        self._launcher.is_account_running(uid)
                    self._stats.tick(list(self._launcher.active_pids))
                    self._stats.maybe_save()
                    mem = self._opt.get_memory_stats()
                    self._mem = mem
                    self._queue_hemat_policy(mem.get("roblox_procs", []))
                    self._reassert_irit()
                except Exception:
                    pass
                self._save_session()
                interval = 2.0 if self._ui_visible else 5.0
                if self._status_wake.wait(max(0.3, interval - (time.perf_counter() - t0))):
                    self._status_wake.clear()

        threading.Thread(target=worker, daemon=True, name="rbxdeck-status").start()

    def _start_join_checker(self):
        """
        Akun yang jendelanya terbuka tapi tidak pernah masuk game (biasanya ditahan verifikasi
        keamanan Roblox) diberi tahu ke pengguna. Tidak ada yang diklik / ditembus otomatis.
        """
        def worker():
            done = set()
            while not self._closing:
                time.sleep(10.0)
                try:
                    for uid, launched in list(self._launcher.account_launch_times.items()):
                        key = (uid, launched)
                        age = time.time() - launched
                        if key in done or age < 20:
                            continue
                        target = self._launcher.account_targets.get(uid) or {}
                        if target.get("mode") == "menu" or not self._launcher.is_account_running(uid):
                            done.add(key)
                            continue
                        presence = self._launcher.get_presence(uid)
                        if presence == 2:
                            done.add(key)
                        elif presence is not None and age >= JOIN_CHECK_TIMEOUT:
                            done.add(key)
                            self._warn_not_in_game(uid)
                        elif age >= JOIN_CHECK_TIMEOUT * 2:
                            done.add(key)  # server status tidak bisa dihubungi: jangan menebak
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True, name="rbxdeck-joincheck").start()

    def _warn_not_in_game(self, uid: str):
        name = self._store.accounts.get(uid, {}).get("username", uid)
        msg = (f"@{name} belum masuk game setelah {JOIN_CHECK_TIMEOUT} detik, kemungkinan kena verifikasi Roblox. "
               "Cek jendelanya; kalau halaman verifikasi menampilkan nama akun lain, jangan diteruskan.")
        self._add_log("WARN", "Launcher", msg)
        self._status(f"@{name} belum masuk game, cek jendelanya.")
        self._toast("Akun belum masuk game", msg, "warn", 20000)

    @staticmethod
    def _roblox_related_procs() -> list:
        targets = {"robloxplayerbeta.exe", "robloxplayerlauncher.exe", "robloxcrashhandler.exe"}
        found = []
        for p in psutil.process_iter(["pid", "name"]):
            try:
                if (p.info.get("name") or "").lower() in targets:
                    found.append(p)
            except psutil.Error:
                pass
        return found

    def _check_mutex(self):
        ok, msg = self._mutex.enable()
        if ok:
            self._mutex_warn = ""
            if "tray" in msg:
                self._add_log("INFO", "Sistem", msg)
            return
        existing = len(self._roblox_related_procs())
        self._mutex_warn = (
            f"Roblox sudah terbuka duluan: ada {existing} proses Roblox aktif sebelum RbxDeck siap, "
            "jadi multi-akun belum aktif."
            if existing else
            f"Kunci multi-akun masih dipakai aplikasi lain ({msg}). Multi-akun belum aktif."
        )

    def fix_mutex(self) -> dict:
        """Tutup semua proses Roblox lalu pegang kunci multi-akun (tombol di banner kuning)."""
        self._launcher.forget_all()
        closed, denied = 0, []
        for p in self._roblox_related_procs():
            try:
                p.terminate()
                closed += 1
            except psutil.AccessDenied:
                denied.append(p.pid)
            except psutil.NoSuchProcess:
                pass
        self._mutex.close_existing_roblox()
        ok, msg = False, ""
        for _ in range(4):
            time.sleep(0.35)
            ok, msg = self._mutex.enable()
            if ok:
                break
        remaining = self._roblox_related_procs()
        if ok:
            self._mutex_warn = ""
            info = (f"Mode Multi-Akun berhasil diaktifkan! ({closed} proses Roblox lama ditutup)."
                    if closed else "Mode Multi-Akun berhasil diaktifkan!")
            self._add_log("OK", "Sistem", info)
            return {"ok": True, "msg": info}
        if denied or remaining:
            reason = (f"Masih ada {len(remaining)} proses Roblox yang tidak bisa ditutup otomatis "
                      "(kemungkinan berjalan sebagai Administrator). Tutup Roblox lewat Task Manager "
                      "atau jalankan RbxDeck sebagai Administrator.")
        else:
            reason = (f"Tidak ada proses Roblox aktif, tetapi kunci multi-akun masih ditahan aplikasi lain ({msg}). "
                      "Tutup aplikasi multi-Roblox lain (Bloxstrap / Fishstrap / RbxDeck lain) lalu coba lagi.")
        self._mutex_warn = f"Gagal mengaktifkan multi-akun ({msg})."
        self._add_log("ERROR", "Sistem", f"Gagal Tutup & Aktifkan: {msg}")
        return {"ok": False, "msg": reason}

    # ------------------------------------------------------------------
    # BERANDA: game, server, akun, tim, peluncuran
    # ------------------------------------------------------------------
    def check_game(self, raw: str) -> dict:
        ok, info = self._launcher.fetch_game_metadata(raw)
        if not ok:
            return {"ok": False, "error": info.get("error", "Gagal cek game.")}
        keys = ("name", "creator", "max_players", "playing", "place_id", "icon_url")
        return {"ok": True, "info": {k: info.get(k, "") for k in keys}}

    def find_server(self, raw: str, pref: str) -> dict:
        ok, res = self._launcher.find_public_server(raw, pref)
        if not ok:
            return {"ok": False, "error": res.get("error", "Server tidak ditemukan.")}
        return {"ok": True, **{k: res.get(k) for k in ("job_id", "playing", "max_players", "ping")}}

    def my_private_server(self, raw: str) -> dict:
        ok, servers = self._launcher.fetch_my_private_servers(raw)
        if not ok or not servers:
            return {"ok": False}
        first = servers[0]
        return {"ok": True, "access_code": first["access_code"], "name": first.get("name", ""),
                "owner": first.get("owner", "")}

    def browse_exe(self) -> str:
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Roblox Player (*.exe)",))
        if not res:
            return ""
        path = res[0] if isinstance(res, (list, tuple)) else str(res)
        self._launcher.custom_exe_path = path
        return path

    def fetch_avatar(self, uid: str) -> str:
        """Foto profil yang belum ada: diambil dari Roblox lalu disimpan (sama dengan versi lama)."""
        acc = self._store.accounts.get(uid)
        if not acc:
            return ""
        url = self._store.fetch_profile_extras(uid).get("avatar_url", "")
        if url and uid in self._store.accounts:
            self._store.accounts[uid]["avatar_url"] = url
            self._store.save()
        return url

    def refresh_profiles(self) -> bool:
        def worker():
            self._store.refresh_all_accounts_info()
            self._bump()
            self._toast("Segarkan Profil", "Robux & foto profil semua akun sudah diperbarui.", "ok")
        threading.Thread(target=worker, daemon=True).start()
        return True

    def add_cookie(self, raw: str, tag: str = "", note: str = "") -> dict:
        ok, msg = self._store.add_account(raw, tag=tag, note=note)
        if ok:
            self._bump()
        return {"ok": ok, "msg": msg}

    def login_official(self) -> dict:
        """Buka jendela login roblox.com (web_login.py); cookie ditangkap di Python, tidak lewat halaman."""
        if getattr(sys, "frozen", False):
            # Versi exe: tidak ada web_login.py di samping exe -> exe memanggil dirinya sendiri
            cmd = [sys.executable, "--web-login"]
        else:
            script = HERE / "web_login.py"
            if not script.exists():
                return {"ok": False, "msg": "File web_login.py tidak ditemukan. Gunakan tab 'Pakai Cookie' atau 'Bulk Cookies'."}
            cmd = [sys.executable, str(script)]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    stdin=subprocess.DEVNULL, text=True)  # pesan ERR: lewat stdout
            cookie, err = None, ""
            for line in proc.stdout:
                line = line.strip()
                if line.startswith("COOKIE_CAPTURED:"):
                    cookie = line.split("COOKIE_CAPTURED:", 1)[1]
                elif line.startswith("ERR:"):
                    err = line.split("ERR:", 1)[1]
            proc.wait()
        except Exception as e:
            return {"ok": False, "msg": f"Gagal membuka browser login: {e}"}
        if not cookie:
            return {"ok": False, "msg": err or "Jendela login ditutup sebelum selesai."}
        return self.add_cookie(cookie)

    def open_text_file(self) -> str:
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Text Files (*.txt)", "All files (*.*)"))
        if not res:
            return ""
        try:
            with open(res[0], "r", encoding="utf-8", errors="ignore") as f:
                return f.read().strip()
        except OSError:
            return ""

    # ---------- Cadangan akun (pindah laptop / install ulang) ----------
    _BACKUP_TYPES = ("Cadangan RbxDeck (*.rbxdeck)", "Semua file (*.*)")

    def backup_accounts(self, password: str) -> dict:
        import account_backup as ab
        if len(password or "") < ab.MIN_PASSWORD:
            return {"ok": False, "msg": f"Kata sandi minimal {ab.MIN_PASSWORD} karakter."}
        if not self._store.accounts:
            return {"ok": False, "msg": "Belum ada akun untuk dicadangkan."}
        res = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=ab.default_filename(),
                                              file_types=self._BACKUP_TYPES)
        if not res:
            return {"ok": False, "cancel": True}
        path = res[0] if isinstance(res, (list, tuple)) else str(res)
        if not path.lower().endswith(ab.EXT):
            path += ab.EXT
        try:
            ok, msg, n = ab.export_backup(self._store, path, password, APP_VERSION)
        except Exception as e:
            ok, msg, n = False, f"Gagal menyimpan cadangan: {e}", 0
        self._add_log("OK" if ok else "ERROR", "Sistem", f"Cadangan akun: {msg}" + (f" ({Path(path).name})" if ok else ""))
        return {"ok": ok, "msg": msg, "count": n, "path": path if ok else ""}

    def pick_backup_file(self) -> str:
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=self._BACKUP_TYPES)
        if not res:
            return ""
        return res[0] if isinstance(res, (list, tuple)) else str(res)

    def restore_accounts(self, path: str, password: str) -> dict:
        import account_backup as ab
        if not path:
            return {"ok": False, "msg": "Pilih file cadangan dulu."}
        ok, payload = ab.read_backup(path, password or "")
        if not ok:
            return {"ok": False, "msg": payload}
        try:
            r = ab.import_payload(self._store, payload)
        except Exception as e:
            return {"ok": False, "msg": f"Gagal memulihkan: {e}"}
        msg = ab.summary_text(r)
        self._add_log("OK", "Sistem", f"Pulihkan cadangan akun: {msg}")
        self._bump()
        if r["restored"]:
            threading.Thread(target=self._check_restored_cookies, args=(r["restored"],), daemon=True).start()
        return {"ok": True, "msg": msg, **{k: v for k, v in r.items() if k != "restored"}}

    def _check_restored_cookies(self, uids: list):
        """Cookie dari cadangan bisa saja sudah kedaluwarsa: tandai yang perlu login ulang + lengkapi profilnya."""
        bad = []
        for uid in uids:
            if self._closing:
                return
            ok = self._store.check_cookie(uid)
            if ok is False:
                self._store.set_login_expired(uid, True)
                bad.append((self._store.accounts.get(uid) or {}).get("username", uid))
            time.sleep(0.4)
        if bad:
            names = ", ".join("@" + n for n in bad[:5])
            self._toast("Cadangan dipulihkan", f"Cookie {names} sudah kedaluwarsa. Tambahkan lagi akun itu lewat login.",
                        "warn", 9000)
        self._bump()

    def get_account_note(self, uid: str) -> str:
        return self._store.get_note(uid)

    def save_account_meta(self, uid: str, tag: str, note: str) -> bool:
        ok = self._store.update_account_meta(uid, tag, note)
        self._bump()
        return ok

    def copy_note(self, uid: str) -> bool:
        note = self._store.get_note(uid)
        return bool(note) and set_clipboard(note)

    def copy_text(self, text: str) -> bool:
        return set_clipboard(str(text or ""))

    def delete_account(self, uid: str) -> bool:
        if not self._store.remove_account(uid):
            return False
        self._launcher.forget_account(uid)
        self._bump()
        return True

    def create_team(self, name: str, uids: list) -> bool:
        self._store.save_team(name, [str(u) for u in uids])
        self._bump()
        return True

    def delete_team(self, name: str) -> bool:
        self._store.delete_team(name)
        self._bump()
        return True

    def launch(self, uids: list, opts: dict) -> dict:
        uids = [str(u) for u in uids if str(u) in self._store.accounts]
        if not uids:
            return {"ok": False, "title": "Pilih Akun", "error": "Centang minimal 1 akun terlebih dahulu."}
        mode = opts.get("mode") or "public"
        raw_game = (opts.get("link") or "").strip()
        extra = (opts.get("extra") or "").strip()
        if mode == "follow":
            raw_game = extra
        elif mode == "private" and not raw_game and extra:
            raw_game = extra
        elif mode != "menu" and not raw_game:
            return {"ok": False, "title": "Link Game Kosong",
                    "error": "Masukkan Place ID atau Link Private Server terlebih dahulu."}
        ok, target = self._launcher.parse_game_target(
            raw_game, mode=mode,
            job_id=extra if mode == "job" else "",
            private_code=extra if mode == "private" else "",
            cookie_for_resolve=self._store.get_cookie(uids[0]),
        )
        if not ok:
            return {"ok": False, "title": "Target Tidak Valid", "error": target["error"]}
        try:
            delay = float(str(opts.get("delay") or "5").replace(",", "."))
        except ValueError:
            delay = 5.0
        wave = dict(self._wave)
        wave_size = int(wave["size"]) if wave["on"] else 0
        wave_pause = float(wave["pause"]) if wave["on"] else 14.0
        wave_action = wave["action"]

        def on_wave_done():
            self._win.rename_all_windows()
            if self._opt.cpu_cap_active:
                self._opt.attach_roblox_to_cpu_job()
            if wave_action == "Kecilkan AFK":
                self._win.apply_preset_layout("tiny")
            elif wave_action == "Susun Grid":
                self._win.arrange_grid()
            self._opt.trim_roblox_ram()
            self._bump()

        def on_step(c, t, m):
            self._status(f"[{c}/{t}] {m}")
            low = m.lower()
            if any(k in low for k in ("gagal", "expired", "tidak valid", "rate limit", "tertutup", "error", "tidak ditemukan")):
                self._add_log("ERROR", "Launcher", f"[{c}/{t}] {m}")
            elif "diluncurkan" in low or "berhasil" in low:
                self._add_log("OK", "Launcher", f"[{c}/{t}] {m}")
            else:
                self._add_log("INFO", "Launcher", f"[{c}/{t}] {m}")

        exe = self._launcher.get_default_exe() or ""
        client = Path(exe).parent.name if "Versions" in exe else Path(exe).name
        self._add_log("INFO", "Launcher", f"Memulai antrean {len(uids)} akun (mode: {mode}, jeda: {delay}s, client: {client})...")
        pending = None if self._launcher.custom_exe_path else self._launcher.pending_update_version()
        if pending and self._roblox_related_procs():
            msg = (f"Roblox baru saja merilis update ({pending}) yang belum terpasang. Akun pertama yang dibuka akan "
                   "menjalankan installer Roblox, dan installer itu menutup semua Roblox yang sedang jalan. "
                   "Setelah update selesai, buka ulang akun yang tertutup.")
            self._add_log("WARN", "Launcher", msg)
            self._toast("Roblox sedang update", msg, "warn", 15000)

        def run_queue():
            self._launcher.launch_queue(uids, target, delay_seconds=delay, wave_size=wave_size,
                                        wave_pause_sec=wave_pause, on_wave_finished=on_wave_done,
                                        on_progress=on_step)
            self._bump()

        threading.Thread(target=run_queue, daemon=True, name="rbxdeck-queue").start()
        return {"ok": True}

    # ------------------------------------------------------------------
    # LAYAR AKTIF
    # ------------------------------------------------------------------
    def _uid_for_pid(self, pid: int):
        for uid, tracked in list(self._launcher.active_pids.items()):
            if tracked == pid:
                return uid
        return None

    def _nudge_target_hwnds(self) -> list:
        """Jendela yang boleh disentil: semua Roblox selain Akun Utama."""
        return [w["hwnd"] for w in self._win.get_roblox_windows()
                if not self._store.is_main(self._uid_for_pid(w["pid"]))]

    def _mode_for_pid(self, pid: int, default_mode: str) -> str:
        return "normal" if self._store.is_main(self._uid_for_pid(pid)) else default_mode

    def _set_pid_power_mode(self, pid: int, mode: str, remember: bool = True):
        """
        'normal' (full speed) atau 'irit' (prioritas rendah + EcoQoS + RAM dirapikan).
        remember=True (tombol manual): akun ditandai / dilepas sebagai Akun Utama.
        """
        with self._lock:
            self._pid_power_modes[pid] = mode
            if remember:
                uid = self._uid_for_pid(pid)
                if uid:
                    self._store.set_main(uid, mode == "normal")
                    self._bump()
                self._opt.set_pid_cap_exempt(pid, mode == "normal")
            elif mode == "irit":
                self._opt.set_pid_cap_exempt(pid, False)
            try:
                proc = psutil.Process(pid)
                if mode == "irit":
                    proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                    self._set_eco_qos(pid, True)
                    self._trim_single_pid(pid)
                else:
                    proc.nice(psutil.NORMAL_PRIORITY_CLASS)
                    self._set_eco_qos(pid, False)
            except Exception:
                pass

    @staticmethod
    def _set_eco_qos(pid: int, on: bool):
        """EcoQoS (Efficiency Mode Windows): proses dijalankan hemat daya."""
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.SetProcessInformation.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]

        class _Throttle(ctypes.Structure):
            _fields_ = [("Version", wintypes.DWORD), ("ControlMask", wintypes.DWORD), ("StateMask", wintypes.DWORD)]

        h = k32.OpenProcess(0x0200 | 0x0400, False, pid)
        if h:
            try:
                state = _Throttle(1, 0x1, 0x1 if on else 0x0)
                k32.SetProcessInformation(h, 4, ctypes.byref(state), ctypes.sizeof(state))
            finally:
                k32.CloseHandle(h)

    def _reassert_irit(self) -> int:
        """Roblox kadang mengembalikan prioritasnya sendiri ke Normal: akun Irit dipasang ulang."""
        fixed = 0
        with self._lock:
            items = list(self._pid_power_modes.items())
        for pid, mode in items:
            if mode != "irit":
                continue
            try:
                proc = psutil.Process(pid)
                if proc.name().lower() != ROBLOX_EXE:
                    continue  # nomor PID bekas Roblox bisa dipakai program lain
                if proc.nice() != psutil.BELOW_NORMAL_PRIORITY_CLASS:
                    proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                    self._set_eco_qos(pid, True)
                    fixed += 1
            except psutil.Error:
                pass
        return fixed

    @staticmethod
    def _trim_single_pid(pid: int):
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        ctypes.windll.psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
        try:
            h = k32.OpenProcess(0x0100 | 0x0400, False, pid)
            if h:
                ctypes.windll.psapi.EmptyWorkingSet(h)
                k32.CloseHandle(h)
        except Exception:
            pass

    def _queue_hemat_policy(self, procs):
        """Roblox yang baru muncul & sudah >= 15 detik (selesai loading) diberi aturan Mode Hemat."""
        alive = {pid for pid, _ in procs}
        self._policy_seen &= alive
        now = time.time()
        fresh = [pid for pid, started in procs if pid not in self._policy_seen and now - started >= 15]
        if fresh:
            self._policy_seen.update(fresh)
            self._apply_hemat_policy(fresh)

    def _apply_hemat_policy(self, pids):
        opt = self._opt
        hemat_on = opt.ultimate_active or opt.session_profile not in (None, "standar")
        if not (hemat_on or opt.cpu_cap_active or opt.core_reserve_active):
            return
        for pid in pids:
            if hemat_on and pid not in self._pid_power_modes:
                self._set_pid_power_mode(pid, self._mode_for_pid(pid, "irit"), remember=False)
        if opt.cpu_cap_active:
            opt.attach_roblox_to_cpu_job()
        if opt.core_reserve_active:
            opt.apply_cpu_limits(4, 0, only_pids=set(pids))

    def get_windows(self) -> list:
        default = "irit" if self._opt.cpu_cap_active else "normal"
        now = time.time()
        out = []
        for w in self._win.get_roblox_windows():
            hwnd, pid = w["hwnd"], w["pid"]
            if not win32gui.IsWindow(hwnd):
                continue
            uid = str(w.get("user_id") or "")
            acc = self._store.accounts.get(uid, {})
            ram_mb, uptime_s = 0, 0
            try:
                p = psutil.Process(pid)
                ram_mb = int(p.memory_info().rss / (1024 * 1024))
                uptime_s = int(now - p.create_time())
            except psutil.Error:
                pass
            mode = self._pid_power_modes.get(pid, self._mode_for_pid(pid, default))
            out.append({
                "hwnd": hwnd, "pid": pid, "uid": uid,
                "username": w.get("username", ""), "tag": w.get("tag", ""),
                "avatar_url": acc.get("avatar_url", ""),
                "is_main": self._store.is_main(uid), "irit": mode == "irit",
                "ram_mb": ram_mb, "uptime_s": uptime_s,
                "minimized": bool(win32gui.IsIconic(hwnd)),
            })
        return out

    def _is_roblox_hwnd(self, hwnd: int) -> bool:
        return win32gui.IsWindow(hwnd) and hwnd in {w["hwnd"] for w in self._win.get_roblox_windows()}

    def focus_window(self, hwnd) -> bool:
        hwnd = int(hwnd)
        if not self._is_roblox_hwnd(hwnd):
            return False
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            self._win._force_foreground(hwnd)  # SetForegroundWindow biasa sering diblokir Windows
            return True
        except Exception:
            return False

    def set_power(self, pid, mode: str) -> bool:
        self._set_pid_power_mode(int(pid), "irit" if mode == "irit" else "normal", remember=True)
        return True

    def trim_pid(self, pid) -> bool:
        self._trim_single_pid(int(pid))
        return True

    def resize_window(self, hwnd, w, h, front=False) -> bool:
        hwnd = int(hwnd)
        if not self._is_roblox_hwnd(hwnd):
            return False
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            left, top, right, bottom = self._win.get_work_area()
            x = left + max(0, (right - left - w) // 2)
            y = top + max(0, (bottom - top - h) // 2)
            # MoveWindow biasa ditolak Roblox: pakai cara paksa yang sama dengan tombol preset
            self._win._force_resize_window(hwnd, x, y, w, h, compact_mode=(w < 800 or h < 600))
            if front:
                self._win._force_foreground(hwnd)
            return True
        except Exception:
            return False

    def rename_window(self, hwnd, uid: str, label: str) -> bool:
        hwnd, label = int(hwnd), (label or "").strip()
        if not label or not self._is_roblox_hwnd(hwnd):
            return False
        if uid and uid in self._store.accounts:
            self._store.accounts[uid]["tag"] = label
            self._store.save()
            win32gui.SetWindowText(hwnd, f"Roblox — @{self._store.accounts[uid]['username']} ({label})")
            self._bump()
        else:
            win32gui.SetWindowText(hwnd, f"Roblox — {label}")
        return True

    def close_pid(self, pid) -> bool:
        pid = int(pid)
        if pid not in {w["pid"] for w in self._win.get_roblox_windows()}:
            return False
        # lepas dulu dari pelacakan agar Auto-Rejoin tidak membuka akun ini lagi (akun kembar)
        self._launcher.forget_pid(pid)
        self._opt.audio.release_pids([pid])
        try:
            psutil.Process(pid).terminate()
        except Exception:
            pass
        self._bump()
        return True

    def close_all(self) -> int:
        wins = self._win.get_roblox_windows()
        self._launcher.forget_all()
        pids = []
        for w in wins:
            try:
                pids.append(win32process.GetWindowThreadProcessId(w["hwnd"])[1])
            except Exception:
                pass
        self._opt.audio.release_pids(pids)
        for pid in pids:
            try:
                psutil.Process(pid).terminate()
            except Exception:
                pass
        self._bump()
        return len(pids)

    def _arrange_split(self, direction: str):
        self._win.rename_all_windows()
        wins = self._win.get_roblox_windows()
        if not wins:
            return
        left, top, right, bottom = self._win.get_work_area()
        aw, ah, n = right - left, bottom - top, len(wins)
        for i, w in enumerate(wins):
            hwnd = w["hwnd"]
            if not win32gui.IsWindow(hwnd):
                continue
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            if direction == "lr":
                cw = aw // n
                x, y, ww, hh = left + i * cw, top, cw, ah
            else:
                ch = ah // n
                x, y, ww, hh = left, top + i * ch, aw, ch
            self._win._force_resize_window(hwnd, x, y, ww, hh, compact_mode=(ww < 800 or hh < 600))

    def layout(self, action: str) -> bool:
        w = self._win
        acts = {
            "grid": w.arrange_grid,
            "mini": lambda: w.apply_preset_layout("mini"),
            "kecil": lambda: w.apply_preset_layout("kecil"),
            "tiny": lambda: w.apply_preset_layout("tiny"),
            "normal": lambda: w.apply_preset_layout("normal"),
            "lr": lambda: self._arrange_split("lr"),
            "tb": lambda: self._arrange_split("tb"),
            "minimize": w.minimize_all,
            "restore": w.restore_all,
        }
        fn = acts.get(action)
        if not fn:
            return False
        fn()
        return True

    def sleep_monitor(self) -> bool:
        self._status("Layar monitor akan dimatikan dalam 1 detik (jangan gerakkan mouse)...")
        self._opt.turn_off_monitor()
        return True

    def trim_ram(self) -> dict:
        count, saved = self._opt.trim_roblox_ram()
        self._status(f"Trim RAM selesai: {count} proses (hemat {int(saved)} MB).")
        return {"count": count, "saved": int(saved)}

    # ---------- Macro, Auto Klik, Gerak Barengan, Sentil ----------
    def set_input(self, opts: dict) -> bool:
        inp = self._inp
        for key, attr in (("rec_kb", "rec_opt_keyboard"), ("rec_click", "rec_opt_mouse_click"),
                          ("rec_move", "rec_opt_mouse_move"), ("mirror_kb", "mirror_keyboard"),
                          ("mirror_ms", "mirror_mouse")):
            if key in opts:
                setattr(inp, attr, bool(opts[key]))
        if "loop" in opts:
            v = str(opts["loop"])
            if "∞" in v:
                inp.play_loop_infinite = True
            else:
                inp.play_loop_infinite = False
                inp.play_loop_count = int(v.replace("x", ""))
        if "speed" in opts:
            inp.play_speed = float(str(opts["speed"]).replace("x", ""))
        if opts.get("target") in ("all", "active", "selected"):
            inp.play_target_mode = opts["target"]
        if opts.get("multi_mode") in ("auto", "serentak", "giliran"):
            inp.play_multi_mode = opts["multi_mode"]
        if "clicker_action" in opts:
            inp.clicker_action = str(opts["clicker_action"])
        if "clicker_ms" in opts:
            try:
                inp.clicker_interval_ms = max(50, int(opts["clicker_ms"]))
            except (TypeError, ValueError):
                pass
        if "nudge_key" in opts:
            inp.nudge_key = str(opts["nudge_key"])
        if "nudge_s" in opts:
            try:
                inp.nudge_interval_s = max(3.0, min(3600.0, float(str(opts["nudge_s"]).replace(",", "."))))
            except ValueError:
                pass
        return True

    def toggle_record(self) -> bool:
        self._inp.toggle_recording()
        return True

    def toggle_play(self) -> bool:
        self._inp.toggle_playback()
        return True

    def stop_all(self) -> bool:
        self._inp.stop_all()
        return True

    def toggle_mirror(self) -> bool:
        self._inp.toggle_mirror_mode()
        return True

    def toggle_clicker(self, opts: dict = None) -> bool:
        if opts:
            self.set_input(opts)
        self._inp.toggle_auto_clicker()
        return True

    def toggle_nudge(self, opts: dict = None) -> bool:
        if opts:
            self.set_input(opts)
        self._inp.toggle_nudge()
        return True

    def has_recording(self) -> bool:
        return bool(self._inp.recorded_events)

    def save_macro(self, name: str) -> dict:
        ok, msg = self._inp.save_macro_preset((name or "").strip())
        return {"ok": ok, "msg": msg, "presets": self._inp.list_saved_macros()}

    def delete_macro(self, name: str) -> dict:
        ok = self._inp.delete_macro_preset(name or "")
        if ok:
            self._add_log("INFO", "Macro", f"Macro '{name}' dihapus.")
        return {"ok": ok, "msg": f"Macro '{name}' dihapus." if ok else "File macro tidak ditemukan.",
                "presets": self._inp.list_saved_macros()}

    def rename_macro(self, old: str, new: str) -> dict:
        ok, msg = self._inp.rename_macro_preset(old or "", (new or "").strip())
        return {"ok": ok, "msg": msg, "presets": self._inp.list_saved_macros(),
                "name": self._inp._clean_name(new or "")}

    def load_macro(self, name: str) -> dict:
        ok, msg = self._inp.load_macro_preset(name)
        return {"ok": ok, "msg": msg}

    def get_macro_targets(self) -> dict:
        cur = set(self._inp.macro_target_hwnds)
        wins = []
        for w in self._win.get_roblox_windows():
            tag = f" [{w['tag']}]" if w.get("tag") else ""
            wins.append({"hwnd": w["hwnd"], "label": f"@{w.get('username', 'Roblox')}{tag} (PID {w['pid']})",
                         "on": (w["hwnd"] in cur) if cur else True})
        return {"wins": wins}

    def set_macro_targets(self, hwnds: list) -> int:
        self._inp.macro_target_hwnds = [int(h) for h in hwnds]
        self._inp.play_target_mode = "selected"
        return len(hwnds)

    # ---------- CCTV ----------
    def cctv_sync(self, payload: dict) -> int:
        # dipanggil tiap frame saat scroll: daftar jendela Roblox cukup dicek ulang tiap 1 detik
        stamp, allowed = self._allowed_cache
        if time.monotonic() - stamp > 1.0:
            allowed = {w["hwnd"] for w in self._win.get_roblox_windows()}
            self._allowed_cache = (time.monotonic(), allowed)
        payload = dict(payload or {})
        payload["tiles"] = [t for t in payload.get("tiles", []) if int(t.get("hwnd", 0)) in allowed]
        return self._cctv.sync(payload)

    def cctv_clear(self) -> bool:
        self._cctv.clear()
        return True

    # ------------------------------------------------------------------
    # MODE HEMAT
    # ------------------------------------------------------------------
    def get_hemat(self) -> dict:
        opt = self._opt
        hw = opt.get_hardware_summary()
        return {
            "hardware": f"{hw['gpu_text']} · {hw['threads']} Jalur Prosesor",
            "pagefile": opt.get_pagefile_and_drives(),
            "junk": opt.get_game_junk_stats(),
            "gpu_pref": self._read_gpu_pref(),
            "profiles": [
                {"key": k, "label": v["label"], "fps": v["fps"],
                 "cpu_cap": opt.PROFILE_RUNTIME[k][0], "mute": opt.PROFILE_RUNTIME[k][1]}
                for k, v in opt.FPS_PROFILES.items()
            ],
            "wave": dict(self._wave),
            **self.get_hemat_live(),
        }

    def get_hemat_live(self) -> dict:
        opt, m = self._opt, self._mem
        procs = [pid for pid, _ in m.get("roblox_procs", [])]
        irit = 0
        for pid in procs:
            try:
                if psutil.Process(pid).nice() in (psutil.BELOW_NORMAL_PRIORITY_CLASS, psutil.IDLE_PRIORITY_CLASS):
                    irit += 1
            except psutil.Error:
                pass
        main_count = sum(1 for pid in procs if self._store.is_main(self._uid_for_pid(pid)))
        key = opt.active_fps_key or "standar"
        if opt.cpu_cap_active:
            per = opt.per_account_cap_percent
            sub = f"{per:g}% per akun Irit" if per else "belum ada akun Irit"
            cpu = {"text": f"MAX {opt.cpu_cap_percent}%", "sub": sub, "cls": "amber"}
        elif opt.cooling_active:
            cpu = {"text": f"MAX {opt.cooling_percent}%", "sub": "Mode Dingin aktif", "cls": "green"}
        else:
            cpu = {"text": "MATI", "sub": "tanpa batas", "cls": "green"}
        return {
            "profile": "ultimate" if opt.ultimate_active else key,
            "session_profile": opt.session_profile,
            "ultimate": bool(opt.ultimate_active),
            "fps_cap": self._read_fps_cap(),
            "cooling_real": self._read_cooling(),
            "roblox_count": m["roblox_count"], "roblox_mb": m["roblox_mb"],
            "ram_used_gb": m["ram_used_gb"], "ram_total_gb": m["ram_total_gb"], "ram_percent": m["ram_percent"],
            "irit_count": irit, "main_count": main_count,
            "muted": len(opt.audio.muted_pids) if opt.audio.active else 0,
            "audio_active": bool(opt.audio.active),
            "cpu_cap": bool(opt.cpu_cap_active), "cpu_cap_pct": opt.cpu_cap_percent,
            "capped": opt.capped_count if opt.cpu_cap_active else 0,
            "cores": bool(opt.core_reserve_active),
            "cooling": bool(opt.cooling_active), "cool_pct": opt.cooling_percent,
            "autotrim": bool(opt.auto_trim_active),
            "trim_threshold": opt.auto_trim_threshold,
            "autojunk": bool(opt.auto_junk_enabled),
            "last_trim": opt.last_trim_summary,
            "cpu_metric": cpu,
            "badge": hemat_badge(opt.active_fps_key, opt.ultimate_active),
        }

    def _apply_power_mode_to_running(self, target_mode: str) -> int:
        # per proses (bukan per jendela): Roblox yang jendelanya belum muncul ikut diatur
        pids = [p.pid for p in self._opt.get_roblox_processes()]
        for pid in pids:
            self._set_pid_power_mode(pid, self._mode_for_pid(pid, target_mode), remember=False)
        return len(pids)

    def _restart_offer(self, msg: str, target_mode: str, n_wins: int) -> dict:
        opt = self._opt
        langsung = ["Prioritas", "RAM"] if target_mode == "irit" else ["Prioritas normal"]
        if opt.cpu_cap_active:
            langsung.append(f"Batas CPU {opt.cpu_cap_percent}%")
        if opt.audio.active:
            langsung.append("Bisukan (Akun Utama tetap bersuara)")
        applied = f"{', '.join(langsung)} SUDAH langsung berlaku ke {n_wins} akun aktif (mode {target_mode.upper()})."
        restartable = [
            {"uid": uid, "username": self._store.accounts.get(uid, {}).get("username", uid)}
            for uid in list(self._launcher.account_targets.keys())
            if self._launcher.is_account_running(uid) and not self._store.is_main(uid)
        ]
        return {"ok": True, "msg": msg, "applied": applied, "mode": target_mode, "restartable": restartable}

    def _undo_ultimate_package(self):
        """Biasa setelah Ultimate: matikan juga paket hemat yang dinyalakan Ultimate."""
        opt = self._opt
        if not opt.cleanup_prefs()["auto_trim"]:   # pilihan Bersihkan RAM Otomatis tetap diikuti
            opt.stop_auto_trim()
        if opt.cooling_active:
            opt.set_cooling_mode(False)
        opt.release_cpu_limits(keep_low=lambda pid: self._pid_power_modes.get(pid) == "irit")

    def apply_preset(self, key: str) -> dict:
        opt = self._opt
        was_ultimate = opt.ultimate_active
        ok, msg = opt.apply_fps_profile(key)
        if not ok:
            return {"ok": False, "msg": msg}
        if key == "standar" and was_ultimate:
            self._undo_ultimate_package()
        target_mode = "normal" if key == "standar" else "irit"
        n = self._apply_power_mode_to_running(target_mode)
        if key in ("hemat", "kentang"):
            opt.trim_roblox_ram()
        self._add_log("OK", "Mode Hemat", f"Profil {key} diterapkan ke {n} akun aktif.")
        return self._restart_offer(msg, target_mode, n)

    def activate_ultimate(self) -> dict:
        msg = self._opt.activate_ultimate_mode(self._win, self._wd)
        self._wave["on"] = True
        n = self._apply_power_mode_to_running("irit")
        self._add_log("OK", "Mode Hemat", f"Mode Ultimate aktif ({n} akun).")
        return self._restart_offer(msg, "irit", n)

    def restart_for_profile(self, uids: list, power_mode: str) -> bool:
        uids = [str(u) for u in uids]
        self._add_log("INFO", "Mode Hemat", f"Membuka ulang {len(uids)} akun agar profil FPS langsung berlaku...")

        def worker():
            total = len(uids)
            for idx, uid in enumerate(uids, start=1):
                ok, m = self._launcher.restart_account(uid)
                self._status(f"[Restart {idx}/{total}] {m}")
                self._add_log("OK" if ok else "ERROR", "Mode Hemat", f"[{idx}/{total}] {m}")
                if idx < total:
                    time.sleep(3.0)
            time.sleep(3.0)
            self._win.rename_all_windows()
            if self._opt.cpu_cap_active:
                self._opt.attach_roblox_to_cpu_job()
            self._opt.trim_roblox_ram()
            for w in self._win.get_roblox_windows():
                if win32gui.IsWindow(w["hwnd"]):
                    self._set_pid_power_mode(w["pid"], self._mode_for_pid(w["pid"], power_mode), remember=False)
            self._bump()

        threading.Thread(target=worker, daemon=True).start()
        return True

    def toggle_cpu_cap(self) -> dict:
        ok, msg = self._opt.set_process_cpu_cap(not self._opt.cpu_cap_active, 35)
        return {"ok": ok, "msg": msg}

    def expand_pagefile(self) -> dict:
        drv = self._opt.get_pagefile_and_drives().get("best_drive", "D:")
        ok, msg = self._opt.expand_pagefile_one_click(drv)
        return {"ok": ok, "msg": msg}

    def clean_junk(self) -> dict:
        files, mb = self._opt.clean_game_junk()
        if files:
            self._add_log("OK", "Mode Hemat", f"Hapus Sampah Game: {files} sampah Roblox dibersihkan ({mb} MB).")
        return {"files": files, "mb": mb, "junk": self._opt.get_game_junk_stats()}

    def set_gpu(self, mode: str) -> dict:
        ok, msg = self._opt.set_gpu_preference(mode if mode in ("igpu", "dgpu", "auto") else "auto")
        return {"ok": ok, "msg": msg, "gpu_pref": self._read_gpu_pref()}

    def set_cooling(self, on: bool, pct: int = 80) -> dict:
        ok, msg = self._opt.set_cooling_mode(bool(on), int(pct))
        self._cool_cache = (0.0, None)
        # saklar selalu mengikuti status asli power plan
        return {"ok": ok, "msg": msg, "active": bool(self._opt.cooling_active), "pct": self._opt.cooling_percent}

    def set_core_reserve(self, on: bool) -> dict:
        if on:
            n = self._opt.apply_cpu_limits(4, 0)
            msg = (f"{n} akun Roblox dipindah ke core belakang, Akun Utama tetap bebas." if n
                   else "Aktif. Akun Roblox yang dibuka nanti ikut dipindah ke core belakang.")
        else:
            n = self._opt.release_cpu_limits(keep_low=lambda pid: self._pid_power_modes.get(pid) == "irit")
            msg = f"Dimatikan: {n} akun Roblox boleh memakai semua core lagi."
        return {"ok": True, "msg": msg, "active": bool(self._opt.core_reserve_active)}

    def set_autotrim(self, on: bool) -> bool:
        self._opt.save_cleanup_prefs(auto_trim=bool(on))
        if on:
            self._opt.start_auto_trim(30)
        else:
            self._opt.stop_auto_trim()
        return bool(self._opt.auto_trim_active)

    def set_autojunk(self, on: bool) -> bool:
        self._opt.save_cleanup_prefs(auto_junk=bool(on))
        return bool(self._opt.auto_junk_enabled)

    def set_wave(self, opts: dict) -> dict:
        if "on" in opts:
            self._wave["on"] = bool(opts["on"])
        if "size" in opts:
            self._wave["size"] = int(str(opts["size"]).split()[0])
        if "pause" in opts:
            self._wave["pause"] = float(str(opts["pause"]).replace("s", ""))
        if opts.get("action") in ("Kecilkan AFK", "Susun Grid", "Biarkan"):
            self._wave["action"] = opts["action"]
        return dict(self._wave)

    def _read_fps_cap(self):
        try:
            text = SystemOptimizer._gbs_file().read_text(encoding="utf-8")
            m = SystemOptimizer._FPSCAP_RE.search(text)
            return int(m.group(2)) if m else None
        except (OSError, ValueError, UnicodeDecodeError, AttributeError):
            return None

    def _read_cooling(self):
        """Batas daya CPU di power plan Windows (Mode Dingin), dicek ulang paling cepat tiap 10 detik."""
        stamp, val = self._cool_cache
        if time.monotonic() - stamp < 10:
            return val
        val = None
        try:
            out = subprocess.run(
                ["powercfg", "-q", "SCHEME_CURRENT", SystemOptimizer._PROC_SUB, SystemOptimizer._PROC_MAX],
                capture_output=True, text=True, timeout=6, creationflags=0x08000000,
            ).stdout
            vals = re.findall(r"0x([0-9a-fA-F]+)", out or "")
            if len(vals) >= 2:
                ac = int(vals[-2], 16)
                val = ac if 0 < ac < 100 else None  # 100 = tanpa batas
        except Exception:
            val = None
        self._cool_cache = (time.monotonic(), val)
        return val

    def _read_gpu_pref(self) -> str:
        """Pilihan VGA Windows untuk exe Roblox yang dipakai sekarang (tiap update Roblox = folder baru)."""
        entries = {}
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SystemOptimizer._GPU_KEY) as key:
                i = 0
                while True:
                    try:
                        name, val, _ = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    i += 1
                    if name.lower().endswith(ROBLOX_EXE):
                        entries[name.lower()] = str(val)
        except OSError:
            return "auto"
        val = entries.get((self._launcher.get_default_exe() or "").lower(), "")
        if "GpuPreference=1" in val:
            return "igpu"
        if "GpuPreference=2" in val:
            return "dgpu"
        return "auto"

    # ------------------------------------------------------------------
    # JAGA AFK
    # ------------------------------------------------------------------
    def get_afk(self) -> dict:
        wd = self._wd
        with self._log_lock:
            afk = [e for e in self._logs if e["source"] == "AFK"]
        entries = []
        for e in afk[-150:]:
            m = re.match(r"^\[([0-9:]{8})\] (.*)$", e["msg"])
            entries.append({"time": m.group(1) if m else e["time"], "msg": m.group(2) if m else e["msg"],
                            "level": e["level"]})
        kicks = [e for e in entries if e["msg"].startswith("Anti-Kick dijalankan")]
        return {
            "auto_rejoin": bool(wd.auto_rejoin_enabled), "fallback": bool(wd.fallback_public_on_full),
            "r267": bool(wd.rejoin_on_267), "r268": bool(wd.rejoin_on_268),
            "delay": int(wd.rejoin_delay_sec),
            "anti_kick": bool(wd.anti_kick_enabled), "ak_min": int(wd.anti_kick_interval_sec // 60),
            "ak_mode": wd.anti_kick_mode, "rolling": float(wd.rolling_restart_hours),
            "stop_at": wd.schedule_stop_at.strftime("%H:%M") if wd.schedule_stop_at else "",
            "rejoin_count": wd.rejoin_count,
            "rejoin_fail": sum("[REJOIN GAGAL]" in e["msg"] for e in entries),
            "disconnects": wd.disconnect_events,
            "antikick_count": wd.anti_kick_count,
            "antikick_last": kicks[-1]["time"] if kicks else "",
            "rolling_count": wd.rolling_restart_count,
            "hang_count": wd.hang_events,
            "log": entries,
        }

    def set_afk(self, opts: dict) -> dict:
        wd = self._wd
        for key, attr in (("auto_rejoin", "auto_rejoin_enabled"), ("fallback", "fallback_public_on_full"),
                          ("r267", "rejoin_on_267"), ("r268", "rejoin_on_268"), ("anti_kick", "anti_kick_enabled")):
            if key in opts:
                setattr(wd, attr, bool(opts[key]))
        if "delay" in opts:
            wd.rejoin_delay_sec = int(opts["delay"])
        if "ak_min" in opts:
            wd.anti_kick_interval_sec = int(opts["ak_min"]) * 60
        if opts.get("ak_mode") in ("right_click", "walk_ws"):
            wd.anti_kick_mode = opts["ak_mode"]
        if "rolling" in opts:
            wd.rolling_restart_hours = float(opts["rolling"])
        return self.get_afk()

    def set_stop_hours(self, hours) -> dict:
        self._wd.set_stop_after_hours(float(hours or 0))
        return self.get_afk()

    def enable_all_afk(self) -> dict:
        return self.set_afk({"anti_kick": True, "auto_rejoin": True})

    def toggle_afk(self) -> bool:
        on = not (self._wd.anti_kick_enabled or self._wd.auto_rejoin_enabled)
        self._wd.anti_kick_enabled = on
        self._wd.auto_rejoin_enabled = on
        return on

    def test_antikick(self) -> int:
        return int(self._wd.perform_anti_kick_now() or 0)

    # ---------- Lanjut setelah laptop restart ----------
    def _afk_settings(self) -> dict:
        wd = self._wd
        return {"auto_rejoin": bool(wd.auto_rejoin_enabled), "fallback": bool(wd.fallback_public_on_full),
                "r267": bool(wd.rejoin_on_267), "r268": bool(wd.rejoin_on_268), "delay": int(wd.rejoin_delay_sec),
                "anti_kick": bool(wd.anti_kick_enabled), "ak_min": int(wd.anti_kick_interval_sec // 60),
                "ak_mode": wd.anti_kick_mode, "rolling": float(wd.rolling_restart_hours)}

    def _save_session(self, force: bool = False):
        if not self._started or self._session_hold or self._closing and not force:
            return
        try:
            self._session.save(self._afk_settings(), dict(self._launcher.account_targets), self._wave, force=force)
        except Exception:
            pass

    def _end_session(self):
        """Ditutup pengguna = sesi selesai. Windows mati / restart = sesi boleh dilanjutkan nanti."""
        if self._session_hold:
            return   # sesi lama belum dijawab: biarkan apa adanya
        if windows_shutting_down():
            self._save_session(force=True)
        else:
            self._session.mark_ended()

    def _check_resume(self):
        sess = self._session.resumable(self._roblox_count(), accounts=self._store.accounts)
        if not sess:
            return
        if AUTOSTART_ARG in sys.argv:
            self._resume_session(sess, auto=True)
            return
        # Dibuka manual: tanyakan dulu di halaman (sesi lama jangan ditimpa sebelum dijawab)
        self._session_hold = True
        self._resume_pending = sess
        names = [f"@{(self._store.accounts.get(u) or {}).get('username', u)}" for u in sess["targets"]]
        self._resume_offer = {"count": len(names), "names": names[:8], "age_min": sess.get("age_min", 0)}

    def resume_answer(self, yes: bool) -> dict:
        sess, self._resume_pending, self._resume_offer = self._resume_pending, None, None
        self._session_hold = False
        if not sess:
            return {"ok": False, "count": 0}
        if not yes:
            self._session.mark_ended()
            self._add_log("INFO", "AFK", "Sesi Jaga AFK sebelumnya tidak dilanjutkan.")
            return {"ok": True, "count": 0}
        if self._roblox_count():
            return {"ok": False, "count": 0, "msg": "Sudah ada Roblox yang jalan, sesi lama tidak dilanjutkan."}
        return {"ok": True, "count": self._resume_session(sess, auto=False)}

    def _resume_session(self, sess: dict, auto: bool) -> int:
        self.set_afk(sess.get("afk") or {})
        if sess.get("wave"):
            try:
                self.set_wave(sess["wave"])
            except (TypeError, ValueError):
                pass
        queued = self._wd.resume_targets(sess.get("targets") or {}, first_delay=45.0 if auto else 8.0, gap=20.0)
        if not queued:
            return 0
        self._save_session(force=True)
        why = "Laptop sempat mati / restart" if auto else "RbxDeck sempat tertutup"
        mins = sess.get("age_min", 0)
        ago = f" ({mins} menit lalu)" if mins >= 2 else ""
        if self._notifier:
            self._notifier.notify(f"🔁 {why}{ago}. Jaga AFK dilanjutkan: {len(queued)} akun dimasukkan lagi satu per satu.")
        if auto and not self._boot_notice:
            self._boot_notice = {"title": "Jaga AFK dilanjutkan",
                                 "msg": f"{why}{ago}. {len(queued)} akun dimasukkan lagi satu per satu.", "type": "ok"}
        threading.Thread(target=self._after_resume, args=(queued,), daemon=True, name="rbxdeck-resume").start()
        return len(queued)

    def _after_resume(self, uids: list):
        """Setelah semua akun lanjutan masuk: tata jendela seperti peluncuran biasa (Kecilkan AFK / Grid)."""
        deadline = time.time() + 15 * 60
        while not self._closing and time.time() < deadline:
            left = [u for u in uids if u in self._launcher.account_targets and not self._launcher.active_pids.get(u)]
            if not left:
                break
            time.sleep(5)
        if self._closing:
            return
        time.sleep(4)
        try:
            self._win.rename_all_windows()
            action = self._wave.get("action")
            if action == "Kecilkan AFK":
                self._win.apply_preset_layout("tiny")
            elif action == "Susun Grid":
                self._win.arrange_grid()
            self._opt.trim_roblox_ram()
        except Exception:
            pass
        self._bump()

    def get_stats(self, days: int = 7) -> dict:
        names = {uid: a.get("username", uid) for uid, a in self._store.accounts.items()}
        return self._stats.report(names, int(days or 7))

    def reset_stats(self) -> dict:
        self._stats.reset()
        self._add_log("INFO", "AFK", "Statistik Jaga AFK dikosongkan.")
        return self.get_stats()

    # ---------- Bahasa tampilan ----------
    UI_PREFS = "rbxdeck_ui.json"

    def get_lang(self) -> str:
        try:
            with open(self._dir / self.UI_PREFS, "r", encoding="utf-8") as f:
                lang = json.load(f).get("lang", "id")
        except (OSError, ValueError, AttributeError):
            lang = "id"
        return lang if lang in ("id", "en") else "id"

    def set_lang(self, lang: str) -> str:
        lang = lang if lang in ("id", "en") else "id"
        try:
            with open(self._dir / self.UI_PREFS, "w", encoding="utf-8") as f:
                json.dump({"lang": lang}, f)
        except OSError:
            pass
        return lang

    def get_resume(self) -> dict:
        a = session_resume.get_autostart()
        return {"autostart": a["on"], "other": a["other"]}

    def set_autostart(self, on: bool) -> dict:
        r = session_resume.set_autostart(bool(on))
        self._add_log("INFO", "Sistem", "RbxDeck " + ("ikut dibuka saat Windows menyala." if r.get("on") else
                                                     "tidak lagi dibuka saat Windows menyala."))
        return {"ok": r["ok"], "msg": r["msg"], "autostart": r["on"], "other": r["other"]}

    # ---------- Kabar ke HP (Discord) ----------
    def _afk_summary(self):
        wd = self._wd
        if not (wd.anti_kick_enabled or wd.auto_rejoin_enabled):
            return None
        targets = list(self._launcher.account_targets.keys())
        if not targets:
            return None
        running = sum(1 for uid in targets if self._launcher.is_account_running(uid))
        cur = (wd.disconnect_events, wd.rejoin_count, wd.hang_events)
        base = self._summary_base or (0, 0, 0)
        self._summary_base = cur
        dc, rj, hang = (c - b for c, b in zip(cur, base))
        icon = "📊" if running == len(targets) else "⚠️"
        text = f"{icon} Ringkasan Jaga AFK: {running}/{len(targets)} akun jalan · {dc}x putus · {rj}x masuk lagi"
        if hang:
            text += f" · {hang}x Roblox macet"
        return text + f" (sejak ringkasan sebelumnya, tiap {self._notifier.summary_hours} jam)"

    def get_notif(self) -> dict:
        return self._notifier.state() if self._notifier else {"enabled": False, "url": ""}

    def set_notif(self, opts: dict) -> dict:
        if not self._notifier:
            return {"ok": False, "msg": "RbxDeck belum siap."}
        ok, msg = self._notifier.configure(opts or {})
        if ok and opts and opts.get("enabled") is True:
            self._summary_base = (self._wd.disconnect_events, self._wd.rejoin_count, self._wd.hang_events)
        return {"ok": ok, "msg": msg, **self._notifier.state()}

    def test_notif(self, url: str = "") -> dict:
        if not self._notifier:
            return {"ok": False, "msg": "RbxDeck belum siap."}
        if url and url.strip() != self._notifier.url:
            ok, msg = self._notifier.configure({"url": url})
            if not ok:
                return {"ok": False, "msg": msg, **self._notifier.state()}
        ok, msg = self._notifier.send_test()
        return {"ok": ok, "msg": msg, **self._notifier.state()}

    # ------------------------------------------------------------------
    # FAVORIT
    # ------------------------------------------------------------------
    def add_favorite(self, link: str, name: str = "") -> dict:
        link = (link or "").strip()
        if not link:
            return {"ok": False, "msg": "Tempel link game atau Place ID terlebih dahulu."}
        ok, info = self._launcher.parse_game_target(link)
        pid = info.get("place_id", "") if ok else ""
        fav = self._store.add_favorite((name or "").strip() or f"Game {pid}", link, pid, "")
        self._bump()
        self.sync_favorites()  # nama & gambar diambil dari Roblox di latar
        return {"ok": True, "name": fav["name"]}

    def remove_favorite(self, fav_id: str) -> bool:
        self._store.remove_favorite(fav_id)
        self._bump()
        return True

    def sync_favorites(self, force: bool = False) -> bool:
        if force:
            for fav in self._store.favorites:
                fav["icon_url"] = ""
                fav["name"] = ""
            self._store.save()
            self._bump()
        if self._fav_sync_running:
            return True
        self._fav_sync_running = True

        def worker():
            try:
                for fav in list(self._store.favorites):
                    name = (fav.get("name") or "").strip()
                    needs_name = not name or name.startswith("Game ")
                    if fav.get("icon_url") and not needs_name:
                        continue
                    ok, meta = self._launcher.fetch_game_metadata(fav.get("link") or fav.get("place_id", ""))
                    if not ok:
                        continue
                    if meta.get("icon_url"):
                        fav["icon_url"] = meta["icon_url"]
                    if meta.get("place_id"):
                        fav["place_id"] = meta["place_id"]
                    if needs_name and meta.get("name"):
                        fav["name"] = meta["name"]
                    self._store.save()
                    self._bump()
            finally:
                self._fav_sync_running = False

        threading.Thread(target=worker, daemon=True).start()
        return True

    # ------------------------------------------------------------------
    # RIWAYAT LOG
    # ------------------------------------------------------------------
    def get_logs(self) -> list:
        with self._log_lock:
            return list(self._logs)

    def _filtered_logs(self, key: str) -> list:
        logs = self.get_logs()
        if key == "ERROR":
            return [e for e in logs if e["level"] == "ERROR"]
        if key in ("Launcher", "AFK"):
            return [e for e in logs if e["source"] == key]
        return logs

    @staticmethod
    def _log_text(entries) -> str:
        return "\n".join(f"[{e['time']}] [{e['level']}] [{e['source']}] {e['msg']}" for e in entries)

    def copy_logs(self, key: str = "ALL") -> bool:
        return set_clipboard(self._log_text(self._filtered_logs(key)))

    def export_logs(self) -> str:
        res = self._window.create_file_dialog(
            webview.FileDialog.SAVE, save_filename=f"romanager_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            file_types=("Text File (*.txt)",))
        if not res:
            return ""
        path = res[0] if isinstance(res, (list, tuple)) else str(res)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self._log_text(self.get_logs()))
        return path

    def clear_logs(self) -> bool:
        with self._log_lock:
            self._logs.clear()
        return True


# ======================================================================
def _initial_geometry() -> dict:
    """Ukuran & posisi awal: pas di tengah area kerja layar tempat kursor berada (tanpa taskbar).

    pywebview memakai piksel logis lalu mengalikannya dengan skala DPI, sedangkan pemusatan bawaannya
    meleset ke bawah di layar ber-skala (mis. 125%). Jadi dihitung sendiri dari area kerja monitor.
    """
    w, h = 1180, 720          # ukuran normal (piksel logis)
    min_w, min_h = 1040, 640
    try:
        hmon = win32api.MonitorFromPoint(win32api.GetCursorPos(), 2)  # MONITOR_DEFAULTTONEAREST
        left, top, right, bottom = win32api.GetMonitorInfo(hmon)["Work"]
        dpi_x, dpi_y = ctypes.c_uint(96), ctypes.c_uint(96)
        try:
            ctypes.windll.shcore.GetDpiForMonitor(int(hmon), 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
        except Exception:
            pass
        scale = max(1.0, dpi_x.value / 96)
        work_w, work_h = (right - left) / scale, (bottom - top) / scale
        w = int(min(w, work_w * 0.9))
        h = int(min(h, work_h * 0.9))
        min_w, min_h = min(min_w, w), min(min_h, h)
        x = int(left / scale + (work_w - w) / 2)
        y = int(top / scale + (work_h - h) / 2)
        return {"width": w, "height": h, "min_size": (min_w, min_h), "x": x, "y": y}
    except Exception:
        return {"width": w, "height": h, "min_size": (min_w, min_h)}


def create_window(accounts_path: Path = HERE / "accounts.json"):
    api = WebApi(accounts_path)
    window = webview.create_window(
        WINDOW_TITLE,
        str(RES / "webui" / "index.html"),
        js_api=api,
        background_color="#07090d",
        text_select=False,
        **_initial_geometry(),
    )
    api._window = window
    window.events.closing += api._shutdown
    window.events.closed += api._shutdown
    window.events.minimized += api._on_minimized
    window.events.restored += api._on_restored
    return window, api


def _already_running() -> bool:
    """Hanya 1 RbxDeck HTML sekaligus: yang kedua memunculkan jendela yang sudah ada lalu keluar."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    globals()["_INSTANCE_HANDLE"] = k32.CreateMutexW(None, False, SINGLE_INSTANCE)
    if ctypes.get_last_error() != 183:
        return False
    hwnd = win32gui.FindWindow(None, WINDOW_TITLE)
    if hwnd:
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE if win32gui.IsIconic(hwnd) else win32con.SW_SHOW)
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
    return True


def _attach_stdout_pipe():
    """Exe tanpa konsol bisa punya sys.stdout = None walau induknya memberi pipe; sambungkan ulang."""
    if sys.stdout is not None:
        return
    try:
        import msvcrt
        gsh = ctypes.windll.kernel32.GetStdHandle
        gsh.restype = ctypes.c_void_p
        h = gsh(-11)  # STD_OUTPUT_HANDLE
        if h and h != ctypes.c_void_p(-1).value:
            fd = msvcrt.open_osfhandle(h, os.O_WRONLY)
            sys.stdout = os.fdopen(fd, "w", encoding="utf-8", buffering=1)
    except Exception:
        pass


def main():
    if "--mutex-keeper" in sys.argv:
        # Versi exe: proses penjaga kunci multi-akun = exe ini sendiri (lihat MultiInstanceManager)
        import mutex_keeper
        sys.exit(mutex_keeper.main())
    if "--web-login" in sys.argv:
        # Versi exe: jendela "Login resmi Roblox" = exe ini sendiri; cookie dikirim lewat stdout (pipe)
        _attach_stdout_pipe()
        import web_login
        web_login._run_standalone_login()
        sys.exit(0)
    os.chdir(HERE)  # accounts.json, macros\, romanager.log & rbxdeck_hemat.json dibaca dari folder ini
    if _already_running():
        return
    if AUTOSTART_ARG in sys.argv and not SessionKeeper(str(HERE / SESSION_FILE)).resumable(WebApi._roblox_count()):
        # Dibuka Windows saat menyala, tapi tidak ada Jaga AFK yang terputus: tidak perlu tampil
        return
    try:
        # Taskbar mengelompokkan RbxDeck sebagai aplikasi sendiri (bukan di bawah ikon Python) + logonya
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RbxDeck.App")
    except Exception:
        pass
    # Latar WebView2 sebelum halaman termuat: hitam seperti layar pembuka (bukan abu-abu bawaan)
    os.environ.setdefault("WEBVIEW2_DEFAULT_BACKGROUND_COLOR", "FF07090D")
    create_window()
    icon = RES / "webui" / "img" / "rbxdeck.ico"
    webview.start(gui="edgechromium", debug="--debug" in sys.argv, icon=str(icon) if icon.exists() else None)


if __name__ == "__main__":
    main()
