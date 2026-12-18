from collections import deque
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta
import os
from pathlib import Path
import re
import threading
import time
import uuid
from typing import Callable, Deque, Dict, Optional

import psutil
import requests
import win32gui
import win32process

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
KEYEVENTF_SCANCODE = 0x0008
KEYEVENTF_KEYUP = 0x0002

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001

HWND_BROADCAST = 0xFFFF
WM_SYSCOMMAND = 0x0112
SC_MONITORPOWER = 0xF170
MONITOR_OFF = 2


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def parse(cls, text: str) -> "_GUID":
        g = cls()
        ctypes.memmove(ctypes.byref(g), uuid.UUID(text).bytes_le, 16)
        return g


class _POWERBROADCAST_SETTING(ctypes.Structure):
    _fields_ = [("PowerSetting", _GUID), ("DataLength", wintypes.DWORD), ("Data", ctypes.c_ubyte * 4)]


_POWER_CALLBACK = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p)


class _DEVICE_NOTIFY_SUBSCRIBE_PARAMETERS(ctypes.Structure):
    _fields_ = [("Callback", _POWER_CALLBACK), ("Context", ctypes.c_void_p)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class DisplayWatch:
    """Status layar dari Windows (GUID_CONSOLE_DISPLAY_STATE): 0 mati, 1 nyala, 2 redup, None belum tahu.

    Anti-Kick memakai SendInput, dan Windows menganggapnya seperti orang menyentuh laptop sehingga
    layar yang sudah mati ikut menyala. Dengan tahu status layar sebelum Anti-Kick, layar bisa
    dimatikan lagi sesudahnya.
    """
    GUID_CONSOLE_DISPLAY_STATE = "6fe69556-704a-47a0-8f24-c28d936fda47"
    PBT_POWERSETTINGCHANGE = 0x8013
    DEVICE_NOTIFY_CALLBACK = 2

    def __init__(self):
        self.state: Optional[int] = None
        self._handle = ctypes.c_void_p()
        self._cb = _POWER_CALLBACK(self._on_change)   # simpan referensi supaya tidak dibuang GC
        self._params = _DEVICE_NOTIFY_SUBSCRIBE_PARAMETERS(self._cb, None)
        self._guid = _GUID.parse(self.GUID_CONSOLE_DISPLAY_STATE)
        try:
            rc = ctypes.WinDLL("powrprof").PowerSettingRegisterNotification(
                ctypes.byref(self._guid), self.DEVICE_NOTIFY_CALLBACK,
                ctypes.byref(self._params), ctypes.byref(self._handle))
            self.ok = rc == 0
        except Exception:
            self.ok = False

    def _on_change(self, _ctx, typ, setting):
        try:
            if typ == self.PBT_POWERSETTINGCHANGE and setting:
                data = ctypes.cast(setting, ctypes.POINTER(_POWERBROADCAST_SETTING)).contents
                if data.DataLength >= 1:
                    self.state = int(data.Data[0])
        except Exception:
            pass
        return 0

    def is_off(self) -> bool:
        return self.ok and self.state == 0


def username_of(wd, uid: str) -> str:
    acc = wd.store.accounts.get(uid) if wd.store else None
    return acc["username"] if acc else uid


class AfkWatchdog:
    """Penjaga AFK 24 Jam: Auto-Rejoin, Fallback Server Penuh, Anti-Kick & Restart Bergilir."""

    # ---- Deteksi putus dari log Roblox ----
    # Contoh baris asli (Roblox 0.751, Des 2026):
    #   ...Z,..  [FLog::Output] ! Joining game '3c90e0cf-...' place 127888232241302 at 10.116.182.62
    #   ...Z,..  [DFLog::NetworkClient] Connection accepted from 128.116.30.33|62635
    #   ...Z,..  Warning [FLog::Network] Lost connection with reason : Lost connection to the game server, please reconnect
    #   ...Z,..  [FLog::Network] Client has been disconnected with reason: Lost connection to the game server, ...
    #   ...Z,..  [DFLog::NetworkClient] Failed to connect to server ... Disconnect code: 279. ...
    # "Client:Disconnect" sendirian BUKAN putus: baris itu muncul tiap teleport antar-place.
    RE_ANY = re.compile(
        r"Joining game|Connection accepted|Disconnect code|Error Code|with reason|"
        r"You have been kicked|GameShutdown|GameFull",
        re.IGNORECASE,
    )
    # Peka huruf besar-kecil (Roblox selalu menulis persis begini) dan 15x lebih cepat dari IGNORECASE
    RE_ANY_B = re.compile(
        rb"Joining game|Connection accepted|Disconnect code|Error Code|with reason|"
        rb"You have been kicked|GameShutdown|GameFull"
    )
    RE_TS = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z")
    RE_JOIN = re.compile(r"! Joining game '([0-9a-fA-F-]{36})' place (\d+)")
    RE_ACCEPT = re.compile(r"Connection accepted from")
    RE_CODE = re.compile(r"(?:Disconnect code|Error Code):\s*(\d+)", re.IGNORECASE)
    RE_REASON = re.compile(r"(?:Lost connection with reason\s*:|disconnected with reason\s*:)\s*([^\r\n]*)", re.IGNORECASE)
    RE_OTHER = re.compile(r"You have been kicked|GameShutdown|GameFull")

    DISCONNECT_GRACE_SEC = 20   # beri kesempatan Roblox menyambung sendiri sebelum ditutup
    JOIN_STUCK_SEC = 120        # "Joining game" tanpa "Connection accepted" selama ini = macet
    READ_CHUNK = 4 * 1024 * 1024
    MAX_REJOIN_DELAY_SEC = 300
    HANG_SEC = 120              # jendela Roblox "Not Responding" terus-menerus selama ini = macet
    NET_DOWN_NOTIFY_SEC = 120   # internet putus selama ini baru dikabarkan ke HP
    COOKIE_CHECK_SEC = 6 * 3600 # cek cookie akun yang dijaga sesering ini

    def __init__(self, store, launcher, win_mgr, optimizer=None):
        self.store = store
        self.launcher = launcher
        self.win_mgr = win_mgr
        self.optimizer = optimizer

        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._display = DisplayWatch()
        self._screen_off_logged = False

        # Pengaturan Anti-Kick
        self.anti_kick_enabled = False
        self.anti_kick_mode = "right_click"
        self.anti_kick_interval_sec = 480  # 8 menit

        # Pengaturan Auto-Rejoin
        self.auto_rejoin_enabled = False
        self.fallback_public_on_full = True
        self.rejoin_on_267 = False
        self.rejoin_on_268 = True
        self.rejoin_delay_sec = 35
        self.max_rejoins_per_hour = 10

        # Restart Bergilir & Jadwal Berhenti
        self.rolling_restart_hours = 0.0  # 0 = MATI
        self.schedule_stop_at: Optional[datetime] = None

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._log_state: Dict[str, dict] = {}
        self._pid_to_log: Dict[int, str] = {}
        self._avoid_server: Dict[str, tuple] = {}      # uid -> (place_id, job_id server yang mati)
        self._alt_server_cache: Dict[str, tuple] = {}  # place_id -> (job_id pengganti, waktu)
        self._alt_tries: Dict[str, int] = {}
        self._fail_streak: Dict[str, int] = {}
        self._net_ok = True
        self._net_checked_ts = 0.0
        self._net_wait_logged = False
        self._rejoin_history: Dict[str, Deque[float]] = {}
        self._pending_rejoins: Dict[str, float] = {}
        self.activity_logs: Deque[str] = deque(maxlen=120)
        self.on_log_callback: Optional[Callable[[str], None]] = None
        # Kabar ke HP (notifier.py): (teks, penting). penting=False = sudah ditangani sendiri.
        self.on_notify: Optional[Callable[[str, bool], None]] = None
        # Statistik per akun (afk_stats.py): (uid, jenis) jenis = dc / rejoin / fail / hang
        self.on_stat: Optional[Callable[[str, str], None]] = None
        self._hung_since: Dict[str, float] = {}
        self._net_down_since = 0.0
        self.hang_events = 0
        self._last_cookie_check = 0.0
        self._cookie_check_running = False

        self._last_anti_kick_ts = 0.0
        self._last_log_cleanup_ts = 0.0
        self.anti_kick_count = 0
        self.rejoin_count = 0
        self.disconnect_events = 0
        self.rolling_restart_count = 0

    def _log(self, msg: str):
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}"
        self.activity_logs.append(line)
        if self.on_log_callback:
            try:
                self.on_log_callback(line)
            except Exception:
                pass

    def _stat(self, uid: str, kind: str):
        if self.on_stat:
            try:
                self.on_stat(uid, kind)
            except Exception:
                pass

    def _notify(self, text: str, important: bool = True):
        if self.on_notify:
            try:
                self.on_notify(text, important)
            except Exception:
                pass

    def set_pc_anti_sleep(self, enable: bool):
        if enable:
            self._kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        else:
            self._kernel32.SetThreadExecutionState(ES_CONTINUOUS)

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._last_anti_kick_ts = time.time()
        self._last_cookie_check = time.time() - self.COOKIE_CHECK_SEC + 60   # cek pertama 1 menit setelah mulai
        # Jangan langsung bersih-bersih log saat aplikasi baru dibuka; tunggu 30 menit pertama
        self._last_log_cleanup_ts = time.time()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self._log("Watchdog AFK aktif di latar belakang.")

    def stop(self):
        self._stop_event.set()
        self.set_pc_anti_sleep(False)

    def resume_targets(self, targets: dict, first_delay: float = 10.0, gap: float = 20.0) -> list:
        """
        Lanjutkan sesi setelah laptop restart: akun dimasukkan lagi lewat antrean masuk-ulang biasa
        (menunggu internet, satu per satu berjarak `gap` detik). Mengembalikan daftar uid yang diantrekan.
        """
        now = time.time()
        queued = []
        for i, (uid, target) in enumerate(targets.items()):
            uid = str(uid)
            if uid not in self.store.accounts or uid in self.launcher.account_targets:
                continue
            # Antrean dulu, baru target: kalau terbalik, loop bisa menganggapnya "Proses Tertutup"
            self._pending_rejoins[uid] = now + first_delay + len(queued) * gap
            self.launcher.account_targets[uid] = dict(target)
            queued.append(uid)
        if queued:
            names = ", ".join(f"@{username_of(self, u)}" for u in queued[:6]) + (" ..." if len(queued) > 6 else "")
            self._log(f"Melanjutkan sesi sebelumnya: {len(queued)} akun dimasukkan lagi satu per satu ({names}).")
        return queued

    def set_stop_after_hours(self, hours: float):
        if hours <= 0:
            self.schedule_stop_at = None
            self._log("Jadwal berhenti otomatis dimatikan.")
        else:
            self.schedule_stop_at = datetime.now() + timedelta(hours=hours)
            self._log(f"Jadwal berhenti diatur pada {self.schedule_stop_at.strftime('%H:%M:%S')}.")

    def _send_right_click(self):
        inp_down = INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=MOUSEINPUT(dwFlags=MOUSEEVENTF_RIGHTDOWN)))
        inp_up = INPUT(type=INPUT_MOUSE, union=_INPUT_UNION(mi=MOUSEINPUT(dwFlags=MOUSEEVENTF_RIGHTUP)))
        arr = (INPUT * 2)(inp_down, inp_up)
        self._user32.SendInput(2, arr, ctypes.sizeof(INPUT))

    def _send_ws_tap(self):
        for sc in (0x11, 0x1F):
            down = INPUT(
                type=INPUT_KEYBOARD,
                union=_INPUT_UNION(ki=KEYBDINPUT(wScan=sc, dwFlags=KEYEVENTF_SCANCODE)),
            )
            up = INPUT(
                type=INPUT_KEYBOARD,
                union=_INPUT_UNION(ki=KEYBDINPUT(wScan=sc, dwFlags=KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP)),
            )
            self._user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
            time.sleep(0.06)
            self._user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))
            time.sleep(0.04)

    def _last_input_tick(self) -> Optional[int]:
        info = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
        try:
            if self._user32.GetLastInputInfo(ctypes.byref(info)):
                return int(info.dwTime)
        except Exception:
            pass
        return None

    def _turn_screen_off_again(self, after_tick: Optional[int]):
        """Matikan layar lagi, kecuali ada sentuhan mouse/keyboard sungguhan setelah Anti-Kick."""
        def run():
            time.sleep(0.4)
            now_tick = self._last_input_tick()
            if after_tick is not None and now_tick is not None and now_tick != after_tick:
                return  # orangnya baru saja kembali memakai laptop: biarkan layar menyala
            try:
                self._user32.PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, MONITOR_OFF)
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    def perform_anti_kick_now(self) -> int:
        windows = self.win_mgr.get_roblox_windows()
        if not windows:
            return 0
        # Layar sudah mati (Windows mematikannya karena laptop didiamkan)? Catat dulu,
        # karena input Anti-Kick di bawah akan ikut menyalakannya.
        screen_was_off = self._display.is_off()

        input_lock = getattr(self.win_mgr, "input_lock", None)
        if input_lock:
            input_lock.acquire()
        try:
            prev_fg = win32gui.GetForegroundWindow()
            try:
                prev_cursor = win32gui.GetCursorPos()
            except Exception:
                prev_cursor = None
            triggered = 0
            skipped_min = 0

            for win in windows:
                hwnd = win["hwnd"]
                if not win32gui.IsWindow(hwnd):
                    continue
                if win32gui.IsIconic(hwnd):
                    skipped_min += 1
                    continue
                try:
                    self.win_mgr._force_foreground(hwnd)
                    time.sleep(0.05)
                    l, t, r, b = win32gui.GetWindowRect(hwnd)
                    self._user32.SetCursorPos((l + r) // 2, (t + b) // 2)
                    if self.anti_kick_mode == "walk_ws":
                        self._send_ws_tap()
                    else:
                        self._send_right_click()
                    triggered += 1
                except Exception:
                    pass

            if prev_cursor:
                try:
                    self._user32.SetCursorPos(*prev_cursor)
                except Exception:
                    pass
            if prev_fg and win32gui.IsWindow(prev_fg):
                self.win_mgr._force_foreground(prev_fg)
            if screen_was_off:
                self._turn_screen_off_again(self._last_input_tick())
        finally:
            if input_lock:
                input_lock.release()

        if screen_was_off and not self._screen_off_logged:
            self._screen_off_logged = True
            self._log("Layar sedang mati: setelah Anti-Kick layar dimatikan lagi.")

        if skipped_min:
            self._log(f"Anti-Kick melewati {skipped_min} jendela yang di-minimize (pakai 'Kecil AFK', jangan minimize).")

        self.anti_kick_count += 1
        self._last_anti_kick_ts = time.time()
        self._log(f"Anti-Kick dijalankan pada {triggered} akun ({self.anti_kick_mode}).")
        return triggered

    @staticmethod
    def get_roblox_logs_dir() -> Path:
        return Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox" / "logs"

    def _map_pid_to_log_file(self, pid: int) -> Optional[str]:
        if pid in self._pid_to_log and os.path.exists(self._pid_to_log[pid]):
            return self._pid_to_log[pid]
        try:
            proc = psutil.Process(pid)
            for f in proc.open_files():
                if f.path.lower().endswith(".log") and "roblox\\logs" in f.path.lower():
                    self._pid_to_log[pid] = f.path
                    return f.path
        except psutil.Error:
            pass
        return None

    def _forget_pid_log(self, pid: Optional[int]):
        path = self._pid_to_log.pop(pid, None) if pid else None
        if path:
            self._log_state.pop(path, None)

    @classmethod
    def _line_time(cls, line: str, default: float) -> float:
        m = cls.RE_TS.match(line)
        if not m:
            return default
        try:
            from datetime import timezone
            return datetime.fromisoformat(m.group(1)).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            return default

    @staticmethod
    def _classify_reason_text(text: str) -> str:
        t = text.lower()
        if "same account" in t:
            return "CODE_273"
        if "unexpected client behavior" in t:
            return "CODE_268"
        if "idle" in t:
            return "IDLE"
        if "kick" in t:
            return "CODE_267"
        if "shut down" in t or "shutdown" in t:
            return "GameShutdown"
        if "full" in t:
            return "GameFull"
        return "LOST"

    def _feed_log_line(self, st: dict, line: str, now: float):
        if not self.RE_ANY.search(line):
            return
        ts = self._line_time(line, now)
        m = self.RE_JOIN.search(line)
        if m:
            # Percobaan masuk baru (awal, teleport, atau Roblox menyambung sendiri)
            st["join_ts"], st["job"], st["place"] = ts, m.group(1).lower(), m.group(2)
            st["reason"], st["disc_ts"] = None, 0.0
            return
        if self.RE_ACCEPT.search(line):
            st["accept_ts"] = ts
            st["reason"], st["disc_ts"] = None, 0.0
            return
        if "[FLog::Output]" in line:
            return  # tulisan dari script game, bukan pesan sistem Roblox
        reason = None
        m = self.RE_CODE.search(line)
        if m:
            reason = f"CODE_{m.group(1)}"
        else:
            m = self.RE_REASON.search(line)
            if m:
                reason = self._classify_reason_text(m.group(1))
            else:
                m = self.RE_OTHER.search(line)
                if m:
                    reason = "CODE_267" if m.group(0).lower().startswith("you have") else m.group(0)
        if not reason:
            return
        # Satu kejadian bisa tercatat di beberapa baris: simpan alasan yang paling spesifik
        if not st["reason"] or (st["reason"] == "LOST" and reason != "LOST"):
            st["reason"] = reason
        if not st["disc_ts"]:
            st["disc_ts"] = ts

    def _scan_log(self, log_path: str, now: Optional[float] = None):
        """
        Baca bagian baru log; kembalikan (alasan, job_id, place_id) bila akun putus/macet.
        Log yang baru dipantau dibaca dari awal (disaring per baris, cepat walau puluhan MB),
        jadi akun yang sudah nyangkut sebelum RbxDeck dibuka tetap ketahuan.
        """
        now = time.time() if now is None else now
        try:
            size = os.path.getsize(log_path)
        except OSError:
            return None
        st = self._log_state.get(log_path)
        if st is None:
            st = {
                "offset": 0, "partial": b"",
                "join_ts": 0.0, "job": "", "place": "", "accept_ts": 0.0,
                "reason": None, "disc_ts": 0.0, "reported_ts": 0.0,
            }
            self._log_state[log_path] = st
        if size < st["offset"]:
            st["offset"], st["partial"] = 0, b""
        if size > st["offset"]:
            try:
                with open(log_path, "rb") as f:
                    f.seek(st["offset"])
                    while st["offset"] < size:
                        data = f.read(min(size - st["offset"], self.READ_CHUNK))
                        if not data:
                            break
                        st["offset"] += len(data)
                        buf = st["partial"] + data
                        cut = buf.rfind(b"\n") + 1  # baris terakhir mungkin belum selesai ditulis
                        st["partial"] = buf[cut:]
                        # Cari kata kunci langsung di data mentah, lalu ambil barisnya saja (cepat)
                        last_start = -1
                        for m in self.RE_ANY_B.finditer(buf, 0, cut):
                            start = buf.rfind(b"\n", 0, m.start()) + 1
                            if start == last_start:
                                continue
                            last_start = start
                            end = buf.find(b"\n", m.end(), cut)
                            line = buf[start:end if end >= 0 else cut]
                            self._feed_log_line(st, line.decode("utf-8", "ignore"), now)
            except OSError:
                return None
        return self._evaluate_log_state(st, now)

    def _evaluate_log_state(self, st: dict, now: float):
        if st["reason"] and st["disc_ts"] > st["accept_ts"]:
            if now - st["disc_ts"] >= self.DISCONNECT_GRACE_SEC and st["reported_ts"] < st["disc_ts"]:
                st["reported_ts"] = st["disc_ts"]
                return st["reason"], st["job"], st["place"]
            return None
        if (st["join_ts"] > st["accept_ts"] and now - st["join_ts"] >= self.JOIN_STUCK_SEC
                and st["reported_ts"] < st["join_ts"]):
            st["reported_ts"] = st["join_ts"]
            return "JOIN_STUCK", st["job"], st["place"]
        return None

    @staticmethod
    def _reason_label(reason: str) -> str:
        labels = {
            "LOST": "koneksi ke server terputus",
            "JOIN_STUCK": "macet saat masuk server",
            "IDLE": "dikeluarkan karena diam terlalu lama",
            "CODE_279": "kode 279, server tidak merespons",
            "CODE_277": "kode 277, koneksi terputus",
            "CODE_769": "kode 769, gagal menyambung ulang",
            "GameShutdown": "server ditutup",
            "GameFull": "server penuh",
            "HANG": "Roblox macet (Not Responding)",
        }
        if reason in labels:
            return labels[reason]
        if reason.startswith("CODE_"):
            return f"kode {reason[5:]}"
        return reason

    def _next_delay(self, uid: str) -> int:
        """Jeda masuk ulang makin panjang kalau gagal berulang (direset saat berhasil masuk)."""
        streak = self._fail_streak.get(uid, 0)
        self._fail_streak[uid] = streak + 1
        return int(min(self.rejoin_delay_sec * (2 ** min(streak, 3)), self.MAX_REJOIN_DELAY_SEC))

    def _internet_ok(self) -> bool:
        now = time.time()
        if now - self._net_checked_ts < 10:
            return self._net_ok
        self._net_checked_ts = now
        try:
            requests.head("https://www.roblox.com/", timeout=6, allow_redirects=False)
            self._net_ok = True
        except requests.RequestException:
            self._net_ok = False
        return self._net_ok

    def _pick_other_server(self, place_id: str, avoid_job: str):
        """
        Server publik lain yang masih muat -> (job_id atau None, boleh_dicoba_lagi).
        Akun yang masuk ulang bersamaan diarahkan ke server yang sama (disimpan 90 detik),
        sekaligus menghemat permintaan karena API daftar server Roblox cepat menolak (HTTP 429).
        """
        cached = self._alt_server_cache.get(place_id)
        if cached and time.time() - cached[1] < 90 and cached[0] != avoid_job:
            return cached[0], False
        need = 1 + sum(
            1 for u in self._pending_rejoins
            if str((self.launcher.account_targets.get(u) or {}).get("place_id", "")) == place_id
        )
        try:
            resp = requests.get(
                f"https://games.roblox.com/v1/games/{place_id}/servers/Public"
                f"?sortOrder=Desc&limit=25&excludeFullGames=true",
                timeout=8,
            )
            if resp.status_code != 200:
                return None, True
            for srv in resp.json().get("data", []):
                sid = str(srv.get("id") or "").lower()
                if not sid or sid == avoid_job:
                    continue
                if int(srv.get("playing") or 0) + need <= int(srv.get("maxPlayers") or 0):
                    self._alt_server_cache[place_id] = (sid, time.time())
                    return sid, False
            return None, False  # tidak ada server lain yang muat: pakai publik biasa
        except (requests.RequestException, ValueError, TypeError):
            return None, True

    def _rejoin_target(self, uid: str, target: dict) -> Optional[dict]:
        """
        Roblox cenderung mengirim akun yang baru putus kembali ke server terakhirnya.
        Kalau server itu yang mati, masuk ulang akan gagal terus (kode 279), jadi pilih server lain.
        None = daftar server belum bisa diambil, coba lagi sebentar lagi.
        """
        avoid = self._avoid_server.pop(uid, None)
        if not avoid:
            return target
        place_id, dead_job = avoid
        mode = target.get("mode")
        if mode not in ("public", "job") or str(target.get("place_id", "")) != place_id:
            return target
        if mode == "job":
            if str(target.get("job_id", "")).lower() != dead_job or not self.fallback_public_on_full:
                return target
        alt, retry = self._pick_other_server(place_id, dead_job)
        if alt:
            self._alt_tries.pop(uid, None)
            return {**target, "mode": "job", "job_id": alt}
        tries = self._alt_tries.get(uid, 0)
        if retry and tries < 3:
            self._alt_tries[uid] = tries + 1
            self._avoid_server[uid] = avoid
            return None
        self._alt_tries.pop(uid, None)
        return {**target, "mode": "public"}

    def _schedule_rejoin(self, uid: str, username: str, reason: str, delay_sec: int):
        if uid in self._pending_rejoins:
            return
        if reason != "Restart Bergilir":
            self._stat(uid, "dc")

        now = time.time()
        hist = self._rejoin_history.setdefault(uid, deque())
        while hist and (now - hist[0]) > 3600:
            hist.popleft()

        if len(hist) >= self.max_rejoins_per_hour:
            # Berhenti memantau akun ini; kalau tidak, pesan ini muncul ulang tiap 2 detik
            self._log(
                f"@{username} melewati batas {self.max_rejoins_per_hour}x rejoin/jam. "
                f"Auto-Rejoin untuk akun ini dihentikan (buka manual jika perlu)."
            )
            self._notify(f"⛔ @{username} sudah {self.max_rejoins_per_hour}x masuk ulang dalam 1 jam. "
                         f"Akun ini berhenti dijaga, buka manual kalau perlu.")
            self.launcher.forget_account(uid)
            return

        self.disconnect_events += 1
        self._pending_rejoins[uid] = now + delay_sec
        self._log(f"@{username} putus ({self._reason_label(reason)}). Masuk ulang dalam {delay_sec} detik...")
        if reason != "Restart Bergilir":
            self._notify(f"🟠 @{username} putus ({self._reason_label(reason)}). Masuk ulang dalam {delay_sec} detik.",
                         important=False)

    def _check_disconnects_and_rejoin(self):
        now = time.time()
        hung_pids = self._hung_roblox_pids()

        for uid, target_info in list(self.launcher.account_targets.items()):
            acc = self.store.accounts.get(uid)
            username = acc["username"] if acc else uid
            pid = self.launcher.active_pids.get(uid)

            if pid and psutil.pid_exists(pid):
                if self._is_stuck_hung(uid, pid, hung_pids, now):
                    self.hang_events += 1
                    self._stat(uid, "hang")
                    try:
                        psutil.Process(pid).kill()
                    except psutil.Error:
                        pass
                    self._forget_pid_log(pid)
                    self.launcher.active_pids.pop(uid, None)
                    self._schedule_rejoin(uid, username, "HANG", self._next_delay(uid))
                    continue
                log_path = self._map_pid_to_log_file(pid)
                if not log_path:
                    continue
                hit = self._scan_log(log_path, now)
                st = self._log_state.get(log_path) or {}
                if st.get("accept_ts", 0) > self.launcher.account_launch_times.get(uid, now):
                    self._fail_streak.pop(uid, None)  # sudah berhasil masuk server
                if not hit:
                    continue
                reason, dead_job, dead_place = hit

                if reason == "CODE_273":
                    self._log(f"@{username} dipakai login di perangkat lain (Kode 273) — tidak dimasukkan ulang.")
                    self._notify(f"⛔ @{username} dipakai login di perangkat lain (kode 273). Tidak dimasukkan ulang.")
                    self._stat(uid, "dc")
                    self.launcher.account_targets.pop(uid, None)
                    continue
                if reason == "CODE_267" and not self.rejoin_on_267:
                    self._log(f"@{username} kena Kick (Kode 267) — dilewati.")
                    self._notify(f"⛔ @{username} di-kick oleh game (kode 267). Tidak dimasukkan ulang.")
                    self._stat(uid, "dc")
                    self.launcher.account_targets.pop(uid, None)
                    continue
                if reason == "CODE_268" and not self.rejoin_on_268:
                    self._log(f"@{username} kena Kode 268 — dilewati.")
                    self._notify(f"⛔ @{username} kena kode 268. Tidak dimasukkan ulang.")
                    self._stat(uid, "dc")
                    self.launcher.account_targets.pop(uid, None)
                    continue

                # Jika server mati/penuh & opsi fallback aktif, arahkan ke server Public
                if self.fallback_public_on_full and reason in ("GameShutdown", "GameFull", "CODE_524", "CODE_529"):
                    if target_info.get("place_id") and target_info.get("place_id") != "0" and target_info.get("mode") != "public":
                        target_info = dict(target_info)
                        target_info["mode"] = "public"
                        self.launcher.account_targets[uid] = target_info
                        self._log(f"@{username} server penuh/tutup, dialihkan ke server publik.")

                # Ingat server yang bermasalah supaya masuk ulang tidak kembali ke sana
                if dead_job and dead_place:
                    self._avoid_server[uid] = (dead_place, dead_job)

                wait_sec = 90 if reason == "CODE_268" else self._next_delay(uid)
                try:
                    psutil.Process(pid).kill()
                except psutil.Error:
                    pass
                self._forget_pid_log(pid)
                self.launcher.active_pids.pop(uid, None)
                self._schedule_rejoin(uid, username, reason, wait_sec)
            else:
                self._hung_since.pop(uid, None)
                if uid not in self._pending_rejoins and uid not in getattr(self.launcher, "_launching", ()):
                    self._forget_pid_log(pid)
                    self.launcher.active_pids.pop(uid, None)
                    self._schedule_rejoin(uid, username, "Proses Tertutup", self._next_delay(uid))

        for uid, ready_ts in list(self._pending_rejoins.items()):
            if now < ready_ts:
                continue
            target_info = self.launcher.account_targets.get(uid)
            if not target_info:
                self._pending_rejoins.pop(uid, None)
                continue

            # Internet / Roblox belum bisa dihubungi: tunggu, jangan buang jatah masuk ulang
            if not self._internet_ok():
                self._pending_rejoins[uid] = now + 30
                if not self._net_wait_logged:
                    self._net_wait_logged = True
                    self._net_down_since = now
                    self._log("Internet / Roblox belum bisa dihubungi. Masuk ulang ditunda sampai koneksi kembali...")
                continue
            if self._net_wait_logged:
                self._net_wait_logged = False
                self._log("Koneksi kembali, melanjutkan masuk ulang.")
                down = now - self._net_down_since if self._net_down_since else 0
                self._net_down_since = 0.0
                if down >= self.NET_DOWN_NOTIFY_SEC:
                    self._notify(f"🌐 Internet / Roblox sempat tidak bisa dihubungi {int(down // 60)} menit. "
                                 f"Sudah tersambung lagi, akun dimasukkan ulang.")

            launch_target = self._rejoin_target(uid, target_info)
            if launch_target is None:
                self._pending_rejoins[uid] = now + 15  # daftar server Roblox sedang menolak, coba lagi
                continue
            self._pending_rejoins.pop(uid, None)
            if launch_target is not target_info:
                acc = self.store.accounts.get(uid)
                name = acc["username"] if acc else uid
                where = "server lain" if launch_target.get("mode") == "job" else "server publik baru"
                self._log(f"@{name} diarahkan ke {where} (server lama bermasalah).")

            ok, msg = self.launcher.launch_single_account(uid, launch_target)
            if launch_target is not target_info and uid in self.launcher.account_targets:
                # Server pengganti hanya untuk sekali masuk; target asli (mis. publik) tetap disimpan
                self.launcher.account_targets[uid] = target_info
            self._rejoin_history.setdefault(uid, deque()).append(time.time())
            if ok:
                self.rejoin_count += 1
                self._stat(uid, "rejoin")
                self._log(f"[REJOIN OK] {msg}")
                self._notify(f"🟢 @{username_of(self, uid)} dimasukkan lagi ke game.", important=False)
                time.sleep(3.0)
                self.win_mgr.rename_all_windows()
                if self.optimizer:
                    if self.optimizer.cpu_cap_active:
                        self.optimizer.attach_roblox_to_cpu_job()
                    self.optimizer.trim_roblox_ram()
            else:
                self._log(f"[REJOIN GAGAL] {msg}")
                self._stat(uid, "fail")
                acc = self.store.accounts.get(uid) or {}
                if acc.get("login_expired"):
                    # Cookie ditolak: mencoba lagi tidak ada gunanya sampai akun login ulang
                    self.launcher.forget_account(uid)
                    self._log(f"@{username_of(self, uid)} perlu login ulang (cookie kedaluwarsa). Berhenti dijaga.")
                    self._notify(f"🔑 @{username_of(self, uid)} perlu login ulang: cookie kedaluwarsa, jadi tidak bisa "
                                 f"dimasukkan lagi. Login ulang lewat + Akun di RbxDeck.")
                else:
                    self._notify(f"🔴 @{username_of(self, uid)} gagal dimasukkan ulang: {msg}")

    def _check_cookies(self):
        """Cek cookie akun yang sedang dijaga, supaya yang kedaluwarsa ketahuan sebelum akunnya putus."""
        try:
            for uid in list(self.launcher.account_targets.keys()):
                if self._stop_event.is_set():
                    return
                valid = self.store.check_cookie(uid)
                if valid is False and self.store.set_login_expired(uid, True):
                    name = username_of(self, uid)
                    self._log(f"@{name} perlu login ulang (cookie kedaluwarsa). Selama masih di game akun tetap jalan.")
                    self._notify(f"🔑 @{name} perlu login ulang: cookie kedaluwarsa. Selama masih di game akun tetap "
                                 f"jalan, tapi kalau putus tidak bisa dimasukkan lagi. Login ulang lewat + Akun.")
                elif valid is True:
                    self.store.set_login_expired(uid, False)
                time.sleep(1.0)
        finally:
            self._cookie_check_running = False

    def _hung_roblox_pids(self) -> set:
        """PID Roblox yang dijaga dan jendelanya sedang "Not Responding" menurut Windows."""
        watched = {p for p in self.launcher.active_pids.values() if p}
        hung = set()
        if not watched:
            return hung

        def cb(hwnd, _):
            try:
                if win32gui.GetClassName(hwnd) != "WINDOWSCLIENT":
                    return True
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid in watched and self._user32.IsHungAppWindow(hwnd):
                    hung.add(pid)
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(cb, None)
        except Exception:
            pass
        return hung

    def _is_stuck_hung(self, uid: str, pid: int, hung_pids: set, now: float) -> bool:
        """True kalau jendela akun ini sudah macet terus-menerus selama HANG_SEC."""
        if pid not in hung_pids:
            self._hung_since.pop(uid, None)
            return False
        first = self._hung_since.setdefault(uid, now)
        if now - first < self.HANG_SEC:
            return False
        self._hung_since.pop(uid, None)
        return True

    def _prune_dead_targets(self):
        """
        Saat Auto-Rejoin MATI: lupakan akun yang prosesnya sudah tertutup.
        Tanpa ini, menyalakan Auto-Rejoin belakangan akan membuka ulang akun-akun lama yang sengaja ditutup.
        """
        for uid in list(self.launcher.account_targets.keys()):
            if uid in getattr(self.launcher, "_launching", ()):
                continue
            if not self.launcher.is_account_running(uid):
                self.launcher.forget_account(uid)
        self._pending_rejoins.clear()

    def _check_rolling_restart(self):
        """Restart 1 akun yang sudah melampaui durasi rolling_restart_hours agar tetap ringan."""
        # Restart bergilir butuh Auto-Rejoin untuk membuka kembali akunnya
        if self.rolling_restart_hours <= 0 or not self.auto_rejoin_enabled:
            return
        max_age_sec = self.rolling_restart_hours * 3600
        now = time.time()

        for uid, started_ts in list(self.launcher.account_launch_times.items()):
            if (now - started_ts) >= max_age_sec and uid not in self._pending_rejoins:
                pid = self.launcher.active_pids.get(uid)
                acc = self.store.accounts.get(uid)
                username = acc["username"] if acc else uid
                if pid and psutil.pid_exists(pid):
                    try:
                        psutil.Process(pid).kill()
                    except psutil.Error:
                        pass
                self._forget_pid_log(pid)
                self.launcher.active_pids.pop(uid, None)
                self.rolling_restart_count += 1
                self._schedule_rejoin(uid, username, "Restart Bergilir", 10)
                break  # Restart 1 akun per siklus agar tidak membebani CPU

    def _loop(self):
        while not self._stop_event.is_set():
            now = time.time()

            if self.anti_kick_enabled or self.auto_rejoin_enabled:
                self.set_pc_anti_sleep(True)
            else:
                self.set_pc_anti_sleep(False)

            if self.schedule_stop_at and datetime.now() >= self.schedule_stop_at:
                self._log("Waktu jadwal berhenti tercapai. Menutup semua jendela Roblox...")
                self._notify("⏹️ Jadwal berhenti tercapai. Semua Roblox ditutup dan Jaga AFK dimatikan.")
                self.auto_rejoin_enabled = False
                self.anti_kick_enabled = False
                self.schedule_stop_at = None
                self.launcher.account_targets.clear()
                self.launcher.mutex_mgr.close_existing_roblox()
                self.set_pc_anti_sleep(False)

            if self.anti_kick_enabled and (now - self._last_anti_kick_ts) >= self.anti_kick_interval_sec:
                self.perform_anti_kick_now()

            if self.auto_rejoin_enabled:
                self._check_disconnects_and_rejoin()
            else:
                self._prune_dead_targets()

            self._check_rolling_restart()

            if (self.auto_rejoin_enabled and not self._cookie_check_running
                    and (now - self._last_cookie_check) >= self.COOKIE_CHECK_SEC):
                self._last_cookie_check = now
                self._cookie_check_running = True
                threading.Thread(target=self._check_cookies, daemon=True).start()

            if (now - self._last_log_cleanup_ts) >= 1800 and self.optimizer:
                self._last_log_cleanup_ts = now
                if getattr(self.optimizer, "auto_junk_enabled", True):
                    try:
                        removed, mb = self.optimizer.clean_game_junk()
                    except Exception:
                        removed, mb = 0, 0
                    if removed > 0:
                        self._log(f"Auto-bersih {removed} sampah Roblox ({mb} MB).")

            time.sleep(2.0)