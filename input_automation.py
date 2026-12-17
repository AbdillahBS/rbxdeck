import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import queue
import threading
import time
import zlib
from typing import Callable, Dict, List, Optional, Tuple

import win32api
import win32con
import win32gui
import win32process
import win32ui

try:
    from overlay_notice import AMBER, BLUE, GRAY, GREEN, RED, OverlayNotice
except Exception:  # indikator melayang bersifat tambahan: tanpa itu fitur tetap jalan
    OverlayNotice = None
    RED = GREEN = AMBER = BLUE = GRAY = (148, 163, 184)

# Mapping tombol umum untuk Quick Auto Clicker & tampilan nama tombol
KEY_MAP: Dict[str, int] = {
    "W": 0x57,
    "A": 0x41,
    "S": 0x53,
    "D": 0x44,
    "Space": win32con.VK_SPACE,
    "E": 0x45,
    "F": 0x46,
    "R": 0x52,
    "Q": 0x51,
    "Shift": win32con.VK_LSHIFT,
    "1": 0x31,
    "2": 0x32,
    "3": 0x33,
    "4": 0x34,
}

VK_TO_NAME: Dict[int, str] = {v: k for k, v in KEY_MAP.items()}
VK_TO_NAME.update(
    {
        win32con.VK_RETURN: "Enter",
        win32con.VK_TAB: "Tab",
        win32con.VK_CONTROL: "Ctrl",
        win32con.VK_LCONTROL: "LCtrl",
        win32con.VK_MENU: "Alt",
        win32con.VK_UP: "Up",
        win32con.VK_DOWN: "Down",
        win32con.VK_LEFT: "Left",
        win32con.VK_RIGHT: "Right",
    }
)

EXTENDED_VKS = {
    win32con.VK_UP,
    win32con.VK_DOWN,
    win32con.VK_LEFT,
    win32con.VK_RIGHT,
    win32con.VK_HOME,
    win32con.VK_END,
    win32con.VK_PRIOR,
    win32con.VK_NEXT,
    win32con.VK_INSERT,
    win32con.VK_DELETE,
    win32con.VK_RCONTROL,
    win32con.VK_RMENU,
}

# Hotkey internal aplikasi (tidak ikut direkam/ditiru ke game)
RESERVED_HOTKEYS = {
    win32con.VK_F6,
    win32con.VK_F7,
    win32con.VK_F8,
    win32con.VK_F9,
    win32con.VK_F10,
    win32con.VK_F12,  # Stop darurat (bukan ESC, karena ESC = tombol menu di Roblox)
}

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
WM_QUIT = 0x0012
LLKHF_INJECTED = 0x00000010
LLMHF_INJECTED = 0x00000001
SMTO_ABORTIFHUNG = 0x0002

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000

BUTTON_FLAGS = {
    ("left", True): MOUSEEVENTF_LEFTDOWN,
    ("left", False): MOUSEEVENTF_LEFTUP,
    ("right", True): MOUSEEVENTF_RIGHTDOWN,
    ("right", False): MOUSEEVENTF_RIGHTUP,
}


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


# ---------------------------------------------------------------------------
# Hasil uji langsung di Roblox (Iron Soul, 2 akun, mode Normal & Irit, 2026-12-17):
# * Roblox HANYA membaca input saat jendelanya aktif. PostMessage/SendMessage ke jendela di belakang
#   (juga dengan trik WM_ACTIVATE/WM_SETFOCUS) tidak terbaca sama sekali, dan menyuntik kode ke Roblox
#   berisiko banned (anti-cheat). Jadi input dikirim dengan "pindah kilat": jendela dinaikkan sesaat,
#   input dikirim (SendInput), lalu kembali ke jendelamu.
# * Pindah jendela lewat SetForegroundWindow + gerak mouse 0 piksel: 3-15 ms
#   (cara lama AttachThreadInput: 120-400 ms, cara lebih lama lagi menunggu 1 detik penuh).
# * Tombol terbaca begitu Roblox selesai memproses aktivasi (ditunggu dengan SendMessageTimeout WM_NULL).
# * Klik tombol UI Roblox butuh kursor bergerak bertahap (1 gerakan pendahuluan, lalu ke titik), dan
#   jendela harus tetap aktif sampai frame berikutnya memproses klik. Saat Irit (CPU dibatasi) semua jeda
#   itu membesar, jadi jeda dihitung dari lamanya jendela tersebut bereaksi saat diaktifkan.
# * Jendela Roblox yang lama di belakang "tertidur": setelah diaktifkan bisa >0,8 dtk belum menggambar
#   frame apa pun, dan klik yang tiba sebelum frame pertama diabaikan. Karena itu mesin MENUNGGU FRAME
#   (memotret jendela & melihat gambarnya berganti) sebelum mengklik dan sebelum meninggalkan jendela.
# * Tombol yang ditahan (WASD) dilepas Roblox begitu jendelanya ditinggal: jalan tidak bisa benar-benar
#   bersamaan di banyak jendela.
# ---------------------------------------------------------------------------
KEY_HOLD_SEC = 0.06
LONG_HOLD_SEC = 0.35      # ditahan lebih lama dari ini = gerakan jalan/tahan, bukan tap
BG_CLICK_MIN_SEC = 1.0    # Auto Klik: akun yang di belakang paling cepat dikunjungi tiap 1 detik
USER_BUSY_SEC = 0.35      # ada input asli darimu dalam rentang ini = jangan rebut jendela dulu
USER_BUSY_MAX_DEFER = 2.0
# Tombol jalan tidak dicerminkan: tahan tombol tidak bertahan saat jendela berganti.
MOVE_VKS = {0x57, 0x41, 0x53, 0x44, win32con.VK_UP, win32con.VK_DOWN, win32con.VK_LEFT, win32con.VK_RIGHT}


class InputAutomationManager:
    """
    Mengelola:
    1. Macro Recorder & Player [F9 / F10]
    2. Gerak Barengan / Synchronizer [F8]
    3. Quick Auto Clicker [F6]
    4. Sentil Berkala
    """

    def __init__(self, win_mgr):
        self.win_mgr = win_mgr
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        self.user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        self.user32.CallNextHookEx.restype = ctypes.c_ssize_t
        self.user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
        self.user32.SetWindowsHookExW.restype = wintypes.HHOOK
        self.user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        self.user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
        self.user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.user32.PostThreadMessageW.restype = wintypes.BOOL
        self.user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        self.user32.SetForegroundWindow.restype = wintypes.BOOL
        self.user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                                    wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        self.user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        self.user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        self.user32.PrintWindow.restype = wintypes.BOOL
        # Wajib: tanpa restype, handle 64-bit terpotong jadi int dan SetWindowsHookExW gagal diam-diam
        # (akibatnya semua hotkey, rekam macro, dan Gerak Barengan mati).
        self.kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self.kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        # --- State Quick Auto Clicker [F6] ---
        self.clicker_active = False
        self.clicker_action = "left_click"
        self.clicker_interval_ms = 1000
        self._clicker_thread: Optional[threading.Thread] = None
        self._clicker_gen = 0

        # --- State Synchronizer / Gerak Barengan [F8] ---
        self.mirror_active = False
        self.mirror_keyboard = True
        self.mirror_mouse = True
        self.precision_hold_enabled = True
        self._mirror_queue: "queue.Queue[tuple]" = queue.Queue()
        self._mirror_worker_thread: Optional[threading.Thread] = None
        self._mirror_held_vks: set = set()
        self._mirror_held_buttons: set = set()

        # --- State Sentil Berkala (akun selain Akun Utama digilir tiap sekian detik) ---
        self.nudge_active = False
        self.nudge_key = "E"
        self.nudge_interval_s = 10.0
        self.nudge_status = "Sentil mati."
        self.nudge_targets_provider: Optional[Callable[[], List[int]]] = None
        self._nudge_gen = 0

        # --- State Macro Recorder & Player [F9 / F10] ---
        self.recording_active = False
        self.playback_active = False
        self.rec_opt_keyboard = True
        self.rec_opt_mouse_click = True
        self.rec_opt_mouse_move = False

        self.recorded_events: List[dict] = []
        self._record_start_ts = 0.0
        self._last_event_ts = 0.0
        self._last_move_ts = 0.0
        self._rec_held_vks: set = set()
        self._rec_held_buttons: set = set()
        self._rec_last_rel = (0.5, 0.5)
        self._rec_notice_ts = 0.0
        self.autosave_recordings = True
        self.last_saved_macro = ""

        self.play_loop_infinite = True
        self.play_loop_count = 1
        self.play_loop_delay_sec = 0.5
        self.play_speed = 1.0
        self.play_target_mode = "all"  # "all" | "active" | "selected"
        self.play_multi_mode = "auto"  # banyak akun: "auto" | "serentak" | "giliran"
        self.macro_target_hwnds: List[int] = []
        self.playback_status_text = "Siap merekam."
        self._playback_thread: Optional[threading.Thread] = None
        self._play_gen = 0

        self.macros_dir = Path("macros")
        self.macros_dir.mkdir(exist_ok=True)
        self.on_state_change: Optional[Callable[[], None]] = None
        # on_event(kind, data): "rec_start", "rec_stop" (count, saved) -> dipakai app untuk notifikasi
        self.on_event: Optional[Callable[[str, dict], None]] = None
        self.notice = OverlayNotice() if OverlayNotice else None

        # Hook thread state
        self._hook_running = False
        self._hook_thread: Optional[threading.Thread] = None
        self._hook_tid: int = 0
        self._kb_hook = None
        self._ms_hook = None
        self._kb_proc = None
        self._ms_proc = None
        # Pakai kunci yang sama dengan Anti-Kick (watchdog) agar tidak saling rebut fokus/kursor
        self._io_lock = getattr(win_mgr, "input_lock", None) or threading.RLock()
        self._sweeping = False            # sedang mengunjungi jendela lain: input asli jangan dicerminkan
        self._last_user_input = 0.0       # waktu (monotonic) input asli terakhir darimu
        # Hotkey F6/F8/F9/F10/F12 "ditelan" saat jendela aktif = Roblox, supaya tidak ikut sampai ke game
        # (F9 = Developer Console Roblox, F10 = ganti kualitas grafis). Ctrl/Shift tidak dipakai sebagai
        # tambahan karena di banyak game itu tombol aksi (mis. Iron Soul: LCtrl = Lock, LShift = Dash).
        self.swallow_hotkeys = True
        self._hotkeys_down: set = set()   # cegah auto-repeat Windows memicu hotkey berkali-kali
        self._lag: Dict[int, float] = {}  # lama tiap jendela bereaksi saat diaktifkan (detik, dirata-rata)

        # Cache jendela Roblox untuk hook. Callback hook WAJIB cepat (<~300ms) atau Windows
        # melepas hook diam-diam, jadi hook hanya membaca cache yang diisi thread latar.
        self._cached_hwnds: List[int] = []
        self._cached_hwnds_ts = 0.0
        self._hwnd_refresher_thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------
    # NOTIFIKASI (UI app + indikator melayang)
    # ------------------------------------------------------------------
    def _notify_ui(self):
        self._refresh_notice()
        if self.on_state_change:
            try:
                self.on_state_change()
            except Exception:
                pass

    def _emit_event(self, kind: str, **data):
        if self.on_event:
            try:
                self.on_event(kind, data)
            except Exception:
                pass

    def _refresh_notice(self):
        if not self.notice:
            return
        items = []
        if self.recording_active:
            items.append((f"Sedang merekam macro  ·  {len(self.recorded_events)} aksi  ·  F9 = berhenti", RED))
        if self.playback_active:
            items.append(("Memutar macro  ·  F10 / F12 = berhenti", GREEN))
        if self.clicker_active:
            items.append(("Auto Klik jalan  ·  F6 = berhenti", AMBER))
        if self.mirror_active:
            items.append(("Gerak Barengan aktif  ·  F8 = matikan", BLUE))
        try:
            self.notice.set_sticky(items)
        except Exception:
            pass

    def _flash(self, text: str, color=GRAY, secs: float = 3.0):
        if self.notice:
            try:
                self.notice.flash(text, color, secs)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # HELPER JENDELA ROBLOX & KOORDINAT RELATIF
    # ------------------------------------------------------------------
    def _any_feature_active(self) -> bool:
        return self.recording_active or self.mirror_active or self.playback_active or self.clicker_active

    def _hook_hwnds(self) -> List[int]:
        """Versi cepat untuk callback hook: hanya baca cache, tanpa enumerasi proses."""
        return list(self._cached_hwnds)

    def _hwnd_refresher_loop(self):
        while self._hook_running:
            if self._any_feature_active():
                try:
                    self._get_roblox_hwnds(force=True)
                except Exception:
                    pass
                time.sleep(0.5)
            else:
                time.sleep(0.3)

    def _get_roblox_hwnds(self, force: bool = False) -> List[int]:
        now = time.monotonic()
        if not force and (now - self._cached_hwnds_ts) < 0.5:
            return [h for h in self._cached_hwnds if win32gui.IsWindow(h)]

        found: List[int] = []
        try:
            wins = self.win_mgr.get_roblox_windows()
            found = [w["hwnd"] for w in wins if win32gui.IsWindow(w["hwnd"])]
        except Exception:
            pass

        if not found:
            def enum_cb(hwnd, _):
                if win32gui.IsWindowVisible(hwnd):
                    title = win32gui.GetWindowText(hwnd)
                    if "Roblox" in title and "RbxDeck" not in title:
                        found.append(hwnd)
                return True
            win32gui.EnumWindows(enum_cb, None)

        self._cached_hwnds = found
        self._cached_hwnds_ts = now
        return found

    def _resolve_target_hwnds(self) -> List[int]:
        hwnds = self._get_roblox_hwnds()
        if self.play_target_mode == "active":
            fg = win32gui.GetForegroundWindow()
            return [fg] if fg in hwnds else (hwnds[:1] if hwnds else [])
        if self.play_target_mode == "selected":
            return [h for h in self.macro_target_hwnds if h in hwnds]
        return hwnds

    @staticmethod
    def _client_box(hwnd: int) -> Tuple[int, int, int, int]:
        tl = win32gui.ClientToScreen(hwnd, (0, 0))
        _, _, cw, ch = win32gui.GetClientRect(hwnd)
        return tl[0], tl[1], max(1, cw), max(1, ch)

    def _screen_to_rel(self, hwnd: int, sx: int, sy: int) -> Tuple[float, float]:
        try:
            x0, y0, cw, ch = self._client_box(hwnd)
            rx = (sx - x0) / cw
            ry = (sy - y0) / ch
            return round(max(0.0, min(1.0, rx)), 5), round(max(0.0, min(1.0, ry)), 5)
        except Exception:
            return 0.5, 0.5

    def _rel_to_screen(self, hwnd: int, rx: float, ry: float) -> Tuple[int, int]:
        try:
            x0, y0, cw, ch = self._client_box(hwnd)
            tx = x0 + min(cw - 1, int(max(0.0, min(1.0, rx)) * cw))
            ty = y0 + min(ch - 1, int(max(0.0, min(1.0, ry)) * ch))
            return tx, ty
        except Exception:
            return 0, 0

    def _cursor_inside(self, hwnd: int) -> bool:
        try:
            x, y = win32api.GetCursorPos()
            x0, y0, cw, ch = self._client_box(hwnd)
            return x0 <= x < x0 + cw and y0 <= y < y0 + ch
        except Exception:
            return False

    # ------------------------------------------------------------------
    # PINDAH JENDELA KILAT
    # ------------------------------------------------------------------
    def _focus_hwnd_fast(self, hwnd: int) -> bool:
        """Cara cadangan (lebih lambat): pinjam antrean input jendela aktif lalu naikkan target."""
        if not win32gui.IsWindow(hwnd):
            return False
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            fg = win32gui.GetForegroundWindow()
            if fg == hwnd:
                return True
            cur_tid = win32api.GetCurrentThreadId()
            fg_tid, _ = win32process.GetWindowThreadProcessId(fg) if fg else (0, 0)
            tgt_tid, _ = win32process.GetWindowThreadProcessId(hwnd)
            if fg_tid and fg_tid != cur_tid:
                self.user32.AttachThreadInput(cur_tid, fg_tid, True)
            if tgt_tid and tgt_tid != cur_tid:
                self.user32.AttachThreadInput(cur_tid, tgt_tid, True)
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
            if fg_tid and fg_tid != cur_tid:
                self.user32.AttachThreadInput(cur_tid, fg_tid, False)
            if tgt_tid and tgt_tid != cur_tid:
                self.user32.AttachThreadInput(cur_tid, tgt_tid, False)
            return True
        except Exception:
            return False

    def _wait_foreground(self, hwnd: int, deadline: float) -> bool:
        while True:
            if win32gui.GetForegroundWindow() == hwnd:
                return True
            if time.perf_counter() >= deadline:
                return False
            time.sleep(0.002)

    def _sync(self, hwnd: int, timeout_ms: int = 600):
        """Tunggu sampai jendela selesai memproses pesan yang sudah masuk (mis. aktivasi)."""
        res = ctypes.c_size_t()
        try:
            self.user32.SendMessageTimeoutW(hwnd, 0, 0, 0, SMTO_ABORTIFHUNG, timeout_ms, ctypes.byref(res))
        except Exception:
            pass

    def _activate(self, hwnd: int, timeout: float = 1.2) -> Optional[float]:
        """
        Jadikan jendela aktif secepat mungkin. Hasil: lama jendela ini biasa bereaksi (detik),
        atau None kalau gagal (jangan kirim input apa pun).
        """
        if not hwnd or not win32gui.IsWindow(hwnd):
            return None
        if win32gui.GetForegroundWindow() == hwnd:
            return self._lag.get(hwnd, 0.0)
        t0 = time.perf_counter()
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            # Gerak mouse 0 piksel: Windows mengizinkan proses yang baru mengirim input memindah jendela aktif.
            self._mouse_input(MOUSEEVENTF_MOVE)
            self.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        ok = self._wait_foreground(hwnd, t0 + timeout * 0.5)
        if not ok:
            self._focus_hwnd_fast(hwnd)
            ok = self._wait_foreground(hwnd, t0 + timeout)
        if not ok:
            return None
        self._sync(hwnd)
        lag = time.perf_counter() - t0
        old = self._lag.get(hwnd)
        self._lag[hwnd] = lag if old is None else (old + lag) / 2
        return self._lag[hwnd]

    def _switch_to(self, hwnd: int) -> bool:
        return self._activate(hwnd) is not None

    @staticmethod
    def _timing(lag: float) -> Dict[str, float]:
        """Jeda yang dibutuhkan Roblox, menyesuaikan seberapa lambat jendela itu (Irit = lebih lambat)."""
        lag = max(0.0, min(1.0, lag))
        return {
            "gap": 0.02 + 0.15 * lag,              # gerakan pendahuluan -> gerak ke titik
            "hover": 0.04 + 0.2 * lag,             # kursor diam di titik sebelum ditekan
            "hold": max(0.05, 0.1 * lag),          # lama klik ditekan
            "dwell": min(0.45, 0.05 + 0.8 * lag),  # tetap di jendela sampai klik diproses
            "key_hold": max(KEY_HOLD_SEC, 0.15 * lag),
            "key_dwell": min(0.3, 0.02 + 0.5 * lag),
        }

    def _frame_sig(self, hwnd: int) -> Optional[int]:
        """Sidik gambar jendela saat ini (berubah tiap Roblox menggambar frame baru). None = tidak bisa."""
        hdc = mem = dc = bmp = None
        try:
            _, _, cw, ch = win32gui.GetClientRect(hwnd)
            if cw <= 0 or ch <= 0:
                return None
            hdc = win32gui.GetWindowDC(hwnd)
            dc = win32ui.CreateDCFromHandle(hdc)
            mem = dc.CreateCompatibleDC()
            bmp = win32ui.CreateBitmap()
            bmp.CreateCompatibleBitmap(dc, cw, ch)
            mem.SelectObject(bmp)
            if not self.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 3):  # klien saja + isi DirectX
                return None
            return zlib.crc32(bmp.GetBitmapBits(True))
        except Exception:
            return None
        finally:
            try:
                if bmp:
                    win32gui.DeleteObject(bmp.GetHandle())
                if mem:
                    mem.DeleteDC()
                if dc:
                    dc.DeleteDC()
                if hdc:
                    win32gui.ReleaseDC(hwnd, hdc)
            except Exception:
                pass

    def _wait_frames(self, hwnd: int, n: int = 2, timeout: float = 1.0) -> int:
        """
        Tunggu sampai Roblox menggambar n frame baru (atau batas waktu habis). Hasil: jumlah frame terlihat,
        -1 kalau jendela tidak bisa dipotret (pemanggil cukup memakai jeda biasa).
        """
        start = time.perf_counter()
        last = self._frame_sig(hwnd)
        if last is None:
            return -1
        seen = 0
        while time.perf_counter() - start < timeout:
            time.sleep(0.004)
            cur = self._frame_sig(hwnd)
            if cur is None:
                return seen
            if cur != last:
                seen += 1
                last = cur
                if seen >= n:
                    break
        return seen

    # ------------------------------------------------------------------
    # PENGIRIM INPUT (SENDINPUT)
    # ------------------------------------------------------------------
    def _send_hw_key(self, vk: int, is_up: bool):
        scan = self.user32.MapVirtualKeyW(vk, 0)
        flags = KEYEVENTF_KEYUP if is_up else 0
        if vk in EXTENDED_VKS:
            flags |= KEYEVENTF_EXTENDEDKEY
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.union.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
        self.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def _mouse_input(self, flags: int, ax: int = 0, ay: int = 0, data: int = 0):
        inp = INPUT(type=INPUT_MOUSE)
        inp.union.mi = MOUSEINPUT(dx=ax, dy=ay, mouseData=data & 0xFFFFFFFF, dwFlags=flags, time=0, dwExtraInfo=None)
        self.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def _move_to(self, sx: int, sy: int):
        vx = self.user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
        vy = self.user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
        vw = max(1, self.user32.GetSystemMetrics(78))  # SM_CXVIRTUALSCREEN
        vh = max(1, self.user32.GetSystemMetrics(79))  # SM_CYVIRTUALSCREEN
        # dibulatkan ke atas: tanpa ini kursor mendarat 1 piksel kiri-atas dari titik tujuan
        ax = max(0, min(65535, ((sx - vx) * 65536 + vw - 1) // vw))
        ay = max(0, min(65535, ((sy - vy) * 65536 + vh - 1) // vh))
        self._mouse_input(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, ax, ay)

    def _button(self, button: str, down: bool):
        """Tekan/lepas tombol mouse DI POSISI KURSOR SEKARANG (kursor tidak dipindah)."""
        self._mouse_input(BUTTON_FLAGS.get((button, down), MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP))

    def _send_hw_mouse(self, sx: int, sy: int, action: str, wheel_delta: int = 0):
        """Kompatibel versi lama: pindah ke titik lalu lakukan aksi."""
        self._move_to(sx, sy)
        if action == "move":
            return
        if action == "wheel":
            self._mouse_input(MOUSEEVENTF_WHEEL, data=wheel_delta)
            return
        btn, _, phase = action.partition("_")
        if (btn, phase == "down") in BUTTON_FLAGS:
            self._button(btn, phase == "down")

    def _hover_to(self, hwnd: int, rx: float, ry: float, t: Dict[str, float]):
        """Roblox baru mengenali kursor di atas tombol UI kalau kursor bergerak bertahap ke sana."""
        x0, y0, cw, ch = self._client_box(hwnd)
        tx, ty = self._rel_to_screen(hwnd, rx, ry)
        px = tx + 3 if tx + 3 < x0 + cw else tx - 3
        py = ty + 3 if ty + 3 < y0 + ch else ty - 3
        self._move_to(px, py)
        if self._wait_frames(hwnd, 1, 0.6) < 0:
            time.sleep(t["gap"])
        self._move_to(tx, ty)

    def _do_click(self, hwnd: int, rx: float, ry: float, button: str, t: Dict[str, float], dwell: bool = True):
        self._hover_to(hwnd, rx, ry, t)
        # Roblox harus menggambar frame dengan kursor di titik itu dulu, baru klik dikenali tombol UI
        if self._wait_frames(hwnd, 2, 1.0) < 0:
            time.sleep(t["hover"])
        self._button(button, True)
        time.sleep(t["hold"])
        self._button(button, False)
        if dwell and self._wait_frames(hwnd, 2, 0.8) < 0:
            time.sleep(t["dwell"])

    def _do_key_tap(self, vk: int, t: Dict[str, float], hold: Optional[float] = None, dwell: bool = True,
                    hwnd: int = 0):
        self._send_hw_key(vk, False)
        time.sleep(max(t["key_hold"], hold or 0.0))
        self._send_hw_key(vk, True)
        if dwell:
            if not hwnd or self._wait_frames(hwnd, 2, 0.8) < 0:
                time.sleep(t["key_dwell"])

    def _do_wheel(self, hwnd: int, rx: float, ry: float, delta: int, t: Dict[str, float]):
        self._move_to(*self._rel_to_screen(hwnd, rx, ry))
        if self._wait_frames(hwnd, 1, 0.6) < 0:
            time.sleep(t["hover"])
        self._mouse_input(MOUSEEVENTF_WHEEL, data=int(delta))
        if self._wait_frames(hwnd, 2, 0.8) < 0:
            time.sleep(t["key_dwell"])

    # ------------------------------------------------------------------
    # KUNJUNGAN KILAT KE JENDELA LAIN
    # ------------------------------------------------------------------
    def _visit(self, hwnd: int, taps: List[dict], keep_running: Callable[[], bool] = lambda: True) -> bool:
        """Naikkan 1 jendela, kirim semua tap (tekan+lepas lengkap), biarkan Roblox memprosesnya."""
        if not win32gui.IsWindow(hwnd):
            return False
        was_minimized = win32gui.IsIconic(hwnd)
        lag = self._activate(hwnd)
        if lag is None:
            return False
        t = self._timing(lag)
        self._wait_frames(hwnd, 1, 0.8)  # jendela yang "tertidur" baru membaca input setelah frame pertamanya
        for ev in taps:
            if not keep_running():
                break
            kind = ev["type"]
            if kind in ("key_down", "tap_key"):
                self._do_key_tap(ev["vk"], t, ev.get("hold"), hwnd=hwnd)
            elif kind in ("mouse_down", "click"):
                self._do_click(hwnd, ev.get("rx", 0.5), ev.get("ry", 0.5), ev.get("button", "left"), t)
            elif kind in ("mouse_wheel", "wheel"):
                self._do_wheel(hwnd, ev.get("rx", 0.5), ev.get("ry", 0.5), ev.get("delta", 0), t)
        if was_minimized:
            time.sleep(0.05)
            win32gui.ShowWindow(hwnd, win32con.SW_SHOWMINNOACTIVE)
        return True

    def _sweep(self, hwnds: List[int], taps: List[dict], restore_hwnd: Optional[int] = None,
               keep_running: Callable[[], bool] = lambda: True) -> int:
        """Kunjungi tiap jendela secepat mungkin, lalu kembali ke jendela & posisi kursor semula."""
        if not hwnds or not taps:
            return 0
        done = 0
        with self._io_lock:
            started = time.monotonic()
            self._sweeping = True
            try:
                try:
                    cursor = win32api.GetCursorPos()
                except Exception:
                    cursor = None
                for h in hwnds:
                    if not keep_running():
                        break
                    if self._visit(h, taps, keep_running):
                        done += 1
                if restore_hwnd and win32gui.IsWindow(restore_hwnd) and win32gui.GetForegroundWindow() != restore_hwnd:
                    self._activate(restore_hwnd)
                # kursor dikembalikan, KECUALI kamu sempat menggeser mouse sendiri selama kunjungan
                user_moved = self._last_user_input > started
                if cursor and not user_moved and any(ev["type"] not in ("key_down", "tap_key") for ev in taps):
                    try:
                        win32api.SetCursorPos(cursor)
                    except Exception:
                        pass
            finally:
                self._sweeping = False
        return done

    def _tap_targets(self, hwnds: List[int], down: dict, restore_hwnd: Optional[int] = None,
                     keep_running: Callable[[], bool] = lambda: True):
        """Satu kunjungan per jendela: tekan lalu lepas sekaligus, lalu kembali ke jendela semula."""
        self._sweep(hwnds, [down], restore_hwnd, keep_running)

    def _perform_raw(self, hwnd: int, ev: dict):
        """Kirim 1 aksi rekaman apa adanya ke jendela aktif (dipakai pemutar macro)."""
        kind = ev["type"]
        if kind in ("key_down", "key_up"):
            self._send_hw_key(ev["vk"], kind == "key_up")
        elif kind == "mouse_move":
            self._move_to(*self._rel_to_screen(hwnd, ev["rx"], ev["ry"]))
        elif kind in ("mouse_down", "mouse_up"):
            self._move_to(*self._rel_to_screen(hwnd, ev.get("rx", 0.5), ev.get("ry", 0.5)))
            self._button(ev.get("button", "left"), kind == "mouse_down")
        elif kind == "mouse_wheel":
            self._move_to(*self._rel_to_screen(hwnd, ev.get("rx", 0.5), ev.get("ry", 0.5)))
            self._mouse_input(MOUSEEVENTF_WHEEL, data=int(ev.get("delta", 0)))

    def _dispatch_to_targets(self, target_hwnds: List[int], event: dict, restore_hwnd: Optional[int] = None,
                             restore_pos: Optional[Tuple[int, int]] = None):
        """Kompatibel versi lama: kirim 1 aksi mentah ke tiap jendela (pindah kilat)."""
        if not target_hwnds:
            return
        with self._io_lock:
            for h in target_hwnds:
                if win32gui.IsWindow(h) and self._activate(h) is not None:
                    self._perform_raw(h, event)
                    time.sleep(0.01)
            if restore_hwnd and win32gui.IsWindow(restore_hwnd):
                self._activate(restore_hwnd)
            if restore_pos:
                try:
                    win32api.SetCursorPos(restore_pos)
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # GLOBAL WINDOWS HOOKS (HOTKEYS + RECORDER + MIRROR)
    # ------------------------------------------------------------------
    def start_hotkeys(self):
        if self._hook_running:
            return
        self._hook_running = True

        self._mirror_worker_thread = threading.Thread(target=self._mirror_consumer_loop, daemon=True)
        self._mirror_worker_thread.start()

        self._hwnd_refresher_thread = threading.Thread(target=self._hwnd_refresher_loop, daemon=True)
        self._hwnd_refresher_thread.start()

        self._hook_thread = threading.Thread(target=self._hook_message_loop, daemon=True)
        self._hook_thread.start()

    def stop_hotkeys(self):
        self.stop_all()
        self._hook_running = False
        if self._hook_tid:
            self.user32.PostThreadMessageW(self._hook_tid, WM_QUIT, 0, 0)
        if self._hook_thread and self._hook_thread.is_alive():
            self._hook_thread.join(timeout=1.0)
        self._hook_tid = 0
        if self.notice:
            self.notice.close()

    def _hook_message_loop(self):
        self._hook_tid = self.kernel32.GetCurrentThreadId()
        self._kb_proc = HOOKPROC(self._low_level_kb_callback)
        self._ms_proc = HOOKPROC(self._low_level_ms_callback)

        h_mod = self.kernel32.GetModuleHandleW(None)
        self._kb_hook = self.user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc, h_mod, 0)
        self._ms_hook = self.user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_proc, h_mod, 0)

        if not self._kb_hook or not self._ms_hook:
            self.playback_status_text = (
                f"Hotkey & perekam gagal dipasang (kode {ctypes.get_last_error()}). Tutup lalu buka ulang RbxDeck."
            )
            print("[input]", self.playback_status_text)
            self._notify_ui()

        msg = wintypes.MSG()
        while self._hook_running:
            ret = self.user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
                break
            self.user32.TranslateMessage(ctypes.byref(msg))
            self.user32.DispatchMessageW(ctypes.byref(msg))

        if self._kb_hook:
            self.user32.UnhookWindowsHookEx(self._kb_hook)
            self._kb_hook = None
        if self._ms_hook:
            self.user32.UnhookWindowsHookEx(self._ms_hook)
            self._ms_hook = None

    @staticmethod
    def _fg_is_roblox() -> bool:
        try:
            return win32gui.GetClassName(win32gui.GetForegroundWindow()) == "WINDOWSCLIENT"
        except Exception:
            return False

    def _low_level_kb_callback(self, nCode: int, wParam: int, lParam: int) -> int:
        if nCode >= 0:
            kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            is_injected = bool(kb.flags & LLKHF_INJECTED)
            if not is_injected:
                self._last_user_input = time.monotonic()
                vk = int(kb.vkCode)
                is_down = wParam in (win32con.WM_KEYDOWN, win32con.WM_SYSKEYDOWN)
                is_up = wParam in (win32con.WM_KEYUP, win32con.WM_SYSKEYUP)

                # Hotkeys Global
                action = {
                    win32con.VK_F6: self.toggle_auto_clicker,
                    win32con.VK_F8: self.toggle_mirror_mode,
                    win32con.VK_F9: self.toggle_recording,
                    win32con.VK_F10: self.toggle_playback,
                    win32con.VK_F12: self.stop_all,
                }.get(vk)
                if action is not None:
                    if is_down and vk not in self._hotkeys_down:
                        self._hotkeys_down.add(vk)
                        threading.Thread(target=action, daemon=True).start()
                    elif is_up:
                        self._hotkeys_down.discard(vk)
                    if self.swallow_hotkeys and self._fg_is_roblox():
                        return 1  # Roblox tidak menerima tombol ini

                if (
                    vk not in RESERVED_HOTKEYS
                    and (is_down or is_up)
                    and (self.recording_active or (self.mirror_active and not self._sweeping))
                ):
                    fg = win32gui.GetForegroundWindow()
                    rbx_hwnds = self._hook_hwnds()
                    if fg in rbx_hwnds:
                        # 1. Rekam Macro Keyboard
                        if self.recording_active and self.rec_opt_keyboard:
                            if is_down and vk in self._rec_held_vks:
                                pass  # Abaikan auto-repeat keyboard Windows saat ditahan
                            else:
                                if is_down:
                                    self._rec_held_vks.add(vk)
                                else:
                                    self._rec_held_vks.discard(vk)
                                self._append_recorded_event(
                                    {
                                        "type": "key_down" if is_down else "key_up",
                                        "vk": vk,
                                        "key_name": VK_TO_NAME.get(vk, chr(vk) if 32 <= vk <= 126 else f"VK_{vk}"),
                                    }
                                )

                        # 2. Gerak Barengan (Synchronizer) Keyboard
                        if self.mirror_active and not self._sweeping and self.mirror_keyboard and vk not in MOVE_VKS:
                            if is_down and vk in self._mirror_held_vks:
                                pass
                            else:
                                if is_down:
                                    self._mirror_held_vks.add(vk)
                                else:
                                    self._mirror_held_vks.discard(vk)
                                slaves = [h for h in rbx_hwnds if h != fg]
                                if slaves and is_down:
                                    self._mirror_queue.put((slaves, {"type": "key_down", "vk": vk}, fg, None))

        return self.user32.CallNextHookEx(self._kb_hook, nCode, wParam, lParam)

    def _low_level_ms_callback(self, nCode: int, wParam: int, lParam: int) -> int:
        if nCode >= 0:
            ms = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            is_injected = bool(ms.flags & LLMHF_INJECTED)
            if not is_injected:
                self._last_user_input = time.monotonic()
            capturing = self.recording_active or (self.mirror_active and not self._sweeping)
            if not is_injected and capturing:
                if wParam == win32con.WM_MOUSEMOVE and not (self.recording_active and self.rec_opt_mouse_move):
                    return self.user32.CallNextHookEx(self._ms_hook, nCode, wParam, lParam)
                sx, sy = int(ms.pt.x), int(ms.pt.y)
                fg = win32gui.GetForegroundWindow()
                rbx_hwnds = self._hook_hwnds()

                if fg in rbx_hwnds:
                    ev_type = None
                    btn = "left"
                    wheel_delta = 0

                    if wParam == win32con.WM_LBUTTONDOWN:
                        ev_type, btn = "mouse_down", "left"
                    elif wParam == win32con.WM_LBUTTONUP:
                        ev_type, btn = "mouse_up", "left"
                    elif wParam == win32con.WM_RBUTTONDOWN:
                        ev_type, btn = "mouse_down", "right"
                    elif wParam == win32con.WM_RBUTTONUP:
                        ev_type, btn = "mouse_up", "right"
                    elif wParam == win32con.WM_MOUSEWHEEL:
                        ev_type = "mouse_wheel"
                        wheel_delta = ctypes.c_short(ms.mouseData >> 16).value
                    elif wParam == win32con.WM_MOUSEMOVE:
                        ev_type = "mouse_move"

                    if ev_type:
                        rx, ry = self._screen_to_rel(fg, sx, sy)

                        # 1. Rekam Macro Mouse
                        if self.recording_active:
                            self._rec_last_rel = (rx, ry)
                            if ev_type in ("mouse_down", "mouse_up", "mouse_wheel") and self.rec_opt_mouse_click:
                                if ev_type == "mouse_down":
                                    self._rec_held_buttons.add(btn)
                                elif ev_type == "mouse_up":
                                    self._rec_held_buttons.discard(btn)
                                self._append_recorded_event(
                                    {"type": ev_type, "button": btn, "rx": rx, "ry": ry, "delta": wheel_delta}
                                )
                            elif ev_type == "mouse_move" and self.rec_opt_mouse_move:
                                now = time.perf_counter()
                                if now - self._last_move_ts >= 0.04:  # Sampling 25 FPS agar ringan
                                    self._last_move_ts = now
                                    self._append_recorded_event({"type": "mouse_move", "rx": rx, "ry": ry})

                        # 2. Gerak Barengan (Synchronizer) Mouse: tiap tekan = 1 klik di akun lain
                        if self.mirror_active and not self._sweeping and self.mirror_mouse:
                            if ev_type in ("mouse_down", "mouse_wheel"):
                                slaves = [h for h in rbx_hwnds if h != fg]
                                if slaves:
                                    self._mirror_queue.put(
                                        (
                                            slaves,
                                            {"type": ev_type, "button": btn, "rx": rx, "ry": ry, "delta": wheel_delta},
                                            fg,
                                            (sx, sy),
                                        )
                                    )

        return self.user32.CallNextHookEx(self._ms_hook, nCode, wParam, lParam)

    def _mirror_consumer_loop(self):
        while self._hook_running:
            try:
                first = self._mirror_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                # Kumpulkan tekanan beruntun (combo skill) supaya terkirim semua dalam 1 kunjungan per akun
                batch = [first]
                time.sleep(0.03)
                while True:
                    try:
                        batch.append(self._mirror_queue.get_nowait())
                    except queue.Empty:
                        break
                if not self.mirror_active:
                    continue
                home = batch[-1][2]
                taps = [ev for (_s, ev, _h, _p) in batch if ev["type"] in ("key_down", "mouse_down", "mouse_wheel")][:12]
                slaves = [h for h in self._get_roblox_hwnds() if h != home and win32gui.IsWindow(h)]
                if taps and slaves:
                    self._sweep(slaves, taps, home, lambda: self.mirror_active)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # FITUR 1: MACRO RECORDER & PLAYBACK
    # ------------------------------------------------------------------
    def _append_recorded_event(self, payload: dict):
        now = time.perf_counter()
        dt = round(max(0.0, now - self._last_event_ts), 4)
        self._last_event_ts = now
        entry = {"dt": dt, **payload}
        self.recorded_events.append(entry)
        self.playback_status_text = f"Merekam... {len(self.recorded_events)} aksi ({round(now - self._record_start_ts, 1)}s)"
        if now - self._rec_notice_ts >= 0.3:  # jumlah aksi di indikator, cukup 3x per detik
            self._rec_notice_ts = now
            self._refresh_notice()

    def toggle_recording(self):
        if self.recording_active:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self):
        if self.playback_active:
            self.stop_playback()
        self.recorded_events.clear()
        self._rec_held_vks.clear()
        self._rec_held_buttons.clear()
        now = time.perf_counter()
        self._record_start_ts = now
        self._last_event_ts = now
        self._last_move_ts = now
        self._get_roblox_hwnds(force=True)  # isi cache sebelum hook mulai membacanya
        self.recording_active = True
        self.playback_status_text = "Merekam... Klik/tekan tombol di jendela Roblox."
        self._emit_event("rec_start")
        self._notify_ui()

    def stop_recording(self):
        if not self.recording_active:
            return
        self.recording_active = False
        # Lepas otomatis tombol/klik yang masih tertahan saat rekaman dihentikan
        rx, ry = self._rec_last_rel
        for vk in list(self._rec_held_vks):
            self._append_recorded_event({"type": "key_up", "vk": vk, "key_name": VK_TO_NAME.get(vk, f"VK_{vk}")})
        for btn in list(self._rec_held_buttons):
            self._append_recorded_event({"type": "mouse_up", "button": btn, "rx": rx, "ry": ry})
        self._rec_held_vks.clear()
        self._rec_held_buttons.clear()
        n = len(self.recorded_events)
        if n:
            # Jeda sebelum aksi pertama = waktu kamu pindah ke Roblox setelah menekan Rekam: tidak perlu diulang
            self.recorded_events[0]["dt"] = min(self.recorded_events[0].get("dt", 0.0), 0.3)
        saved = ""
        if n and self.autosave_recordings:
            name = time.strftime("Rekaman %d-%m %H-%M-%S")
            ok, _msg = self.save_macro_preset(name)
            if ok:
                saved = name
                self.last_saved_macro = name
        if saved:
            self.playback_status_text = f"Rekaman selesai: {n} aksi, tersimpan sebagai '{saved}'."
            self._flash(f"Perekaman berhenti  ·  {n} aksi  ·  tersimpan: {saved}", GREEN, 4.0)
        elif n:
            self.playback_status_text = f"Rekaman selesai: {n} aksi siap diputar."
            self._flash(f"Perekaman berhenti  ·  {n} aksi", GREEN, 3.5)
        else:
            self.playback_status_text = "Perekaman berhenti: belum ada aksi terekam (klik/tekan di jendela Roblox)."
            self._flash("Perekaman berhenti  ·  belum ada aksi terekam", GRAY, 3.5)
        self._emit_event("rec_stop", count=n, saved=saved)
        self._notify_ui()

    def toggle_playback(self):
        if self.playback_active:
            self.stop_playback()
        else:
            self.start_playback()

    def start_playback(self):
        if self.recording_active:
            self.stop_recording()
        if not self.recorded_events:
            self.playback_status_text = "Belum ada rekaman macro untuk diputar."
            self._flash("Belum ada rekaman macro untuk diputar", GRAY, 2.5)
            self._notify_ui()
            return
        if self.playback_active:
            return

        self.playback_active = True
        self._play_gen += 1
        self._playback_thread = threading.Thread(target=self._playback_worker, args=(self._play_gen,), daemon=True)
        self._playback_thread.start()
        self._notify_ui()

    def stop_playback(self):
        was = self.playback_active
        self.playback_active = False
        self._play_gen += 1
        self.playback_status_text = f"Pemutaran dihentikan ({len(self.recorded_events)} aksi)."
        if was:
            self._flash("Macro berhenti", GRAY, 2.0)
        self._notify_ui()

    @staticmethod
    def _macro_has_long_holds(events: List[dict]) -> bool:
        """Ada tombol/klik yang ditahan lama (jalan, tahan serang, geser kamera)?"""
        t = 0.0
        down_at: Dict[tuple, float] = {}
        for ev in events:
            t += float(ev.get("dt", 0.0))
            kind = ev.get("type")
            key = ("k", ev.get("vk")) if kind in ("key_down", "key_up") else ("m", ev.get("button", "left"))
            if kind in ("key_down", "mouse_down"):
                down_at.setdefault(key, t)
            elif kind in ("key_up", "mouse_up") and key in down_at:
                if t - down_at.pop(key) > LONG_HOLD_SEC:
                    return True
            elif kind == "mouse_move" and any(k[0] == "m" for k in down_at):
                return True  # tarik/geser sambil menekan
        return bool(down_at)  # ada yang tidak pernah dilepas

    def _multi_mode_for(self, events: List[dict], targets: List[int]) -> str:
        if len(targets) <= 1:
            return "single"
        if self.play_multi_mode in ("serentak", "giliran"):
            return self.play_multi_mode
        return "giliran" if self._macro_has_long_holds(events) else "serentak"

    @staticmethod
    def _to_taps(events: List[dict]) -> List[Tuple[float, dict]]:
        """Ubah rekaman jadi daftar tap (tekan+lepas lengkap) berwaktu, untuk diputar serentak."""
        out: List[Tuple[float, dict]] = []
        t = 0.0
        open_key: Dict[int, Tuple[int, float]] = {}
        for ev in events:
            t += float(ev.get("dt", 0.0))
            kind = ev.get("type")
            if kind == "key_down":
                out.append((t, {"type": "tap_key", "vk": ev["vk"], "hold": KEY_HOLD_SEC}))
                open_key[ev["vk"]] = (len(out) - 1, t)
            elif kind == "key_up" and ev.get("vk") in open_key:
                idx, t0 = open_key.pop(ev["vk"])
                out[idx][1]["hold"] = max(KEY_HOLD_SEC, min(LONG_HOLD_SEC, t - t0))
            elif kind == "mouse_down":
                out.append((t, {"type": "click", "button": ev.get("button", "left"),
                                "rx": ev.get("rx", 0.5), "ry": ev.get("ry", 0.5)}))
            elif kind == "mouse_wheel":
                out.append((t, {"type": "wheel", "rx": ev.get("rx", 0.5), "ry": ev.get("ry", 0.5),
                                "delta": ev.get("delta", 0)}))
        return out

    def _wait_until(self, deadline: float, alive: Callable[[], bool]) -> bool:
        """Tunggu presisi (perf_counter) sampai waktu tujuan. False = dihentikan."""
        while alive():
            rem = deadline - time.perf_counter()
            if rem <= 0:
                return True
            if rem > 0.003:
                time.sleep(min(0.05, rem - 0.0015))
        return False

    def _play_on(self, hwnd: int, events: List[dict], speed: float, alive: Callable[[], bool], label: str) -> bool:
        """Putar rekaman persis (termasuk tombol tahan) di 1 jendela, dengan jadwal waktu absolut."""
        lag = self._activate(hwnd)
        if lag is None:
            return False
        t = self._timing(lag)
        self._wait_frames(hwnd, 3, 1.5)  # bangunkan jendela yang "tertidur" sebelum jadwal dimulai
        lead = t["gap"] + t["hover"]
        held_keys: set = set()
        held_btns: set = set()
        total = len(events)
        state = {"t0": time.perf_counter()}

        def ensure_front() -> bool:
            if win32gui.GetForegroundWindow() == hwnd:
                return True
            started = time.perf_counter()
            if self._activate(hwnd) is None:
                return False
            for vk in held_keys:  # Roblox melepas tombol tahan saat jendelanya sempat ditinggal
                self._send_hw_key(vk, False)
            state["t0"] += time.perf_counter() - started  # geser jadwal: jeda antar-aksi tetap sama
            return True

        t_rel = 0.0
        try:
            for i, ev in enumerate(events, start=1):
                if not alive() or not win32gui.IsWindow(hwnd):
                    return False
                t_rel += float(ev.get("dt", 0.0)) / speed
                kind = ev["type"]
                if kind == "mouse_down":
                    if not self._wait_until(state["t0"] + t_rel - lead, alive):
                        return False
                    if not ensure_front():
                        return False
                    self._hover_to(hwnd, ev.get("rx", 0.5), ev.get("ry", 0.5), t)
                    if not self._wait_until(state["t0"] + t_rel, alive):
                        return False
                    self._button(ev.get("button", "left"), True)
                    held_btns.add(ev.get("button", "left"))
                else:
                    if not self._wait_until(state["t0"] + t_rel, alive):
                        return False
                    if not ensure_front():
                        return False
                    self._perform_raw(hwnd, ev)
                    if kind == "key_down":
                        held_keys.add(ev["vk"])
                    elif kind == "key_up":
                        held_keys.discard(ev["vk"])
                    elif kind == "mouse_up":
                        held_btns.discard(ev.get("button", "left"))
                if i == total or i % 3 == 0:
                    self.playback_status_text = f"Memutar {label} · Aksi {i}/{total}"
            time.sleep(t["dwell"])  # beri Roblox 1 frame untuk aksi terakhir sebelum jendela berganti
            return True
        finally:
            if win32gui.GetForegroundWindow() == hwnd:
                for vk in held_keys:
                    self._send_hw_key(vk, True)
                for b in held_btns:
                    self._button(b, False)

    def _play_serentak(self, targets: List[int], events: List[dict], speed: float,
                       alive: Callable[[], bool], label: str) -> bool:
        """Tiap aksi langsung dikirim ke semua akun (pindah kilat), mengikuti jadwal rekaman."""
        taps = self._to_taps(events)
        if not taps:
            return True
        t0 = time.perf_counter()
        total = len(taps)
        with self._io_lock:
            for i, (t_rel, tap) in enumerate(taps, start=1):
                if not self._wait_until(t0 + t_rel / speed, alive):
                    return False
                fg = win32gui.GetForegroundWindow()
                # mulai dari jendela yang sedang aktif: hemat 1 kali pindah
                order = ([fg] if fg in targets else []) + [h for h in targets if h != fg]
                for h in order:
                    if not alive():
                        return False
                    self._visit(h, [tap], alive)
                self.playback_status_text = f"Memutar serentak {label} · {len(targets)} akun · Aksi {i}/{total}"
        return True

    def _playback_worker(self, gen: int):
        alive = lambda: self.playback_active and gen == self._play_gen
        events = [dict(e) for e in self.recorded_events]
        loop_idx = 0
        speed = max(0.1, float(self.play_speed))
        max_loops = 0 if self.play_loop_infinite else max(1, int(self.play_loop_count))
        home = win32gui.GetForegroundWindow()
        multi = False
        no_target = False

        try:
            while alive():
                loop_idx += 1
                if max_loops > 0 and loop_idx > max_loops:
                    break

                targets = self._resolve_target_hwnds()
                if not targets:
                    no_target = True
                    break
                mode = self._multi_mode_for(events, targets)
                multi = multi or len(targets) > 1
                loop_lbl = f"loop {loop_idx}/∞" if max_loops == 0 else f"loop {loop_idx}/{max_loops}"
                if mode == "serentak":
                    self._play_serentak(targets, events, speed, alive, loop_lbl)
                else:
                    for acc_i, hwnd in enumerate(targets, start=1):
                        if not alive():
                            break
                        lbl = loop_lbl if mode == "single" else f"{loop_lbl} · Akun {acc_i}/{len(targets)} (bergiliran)"
                        with self._io_lock:
                            self._play_on(hwnd, events, speed, alive, lbl)

                if alive() and (max_loops == 0 or loop_idx < max_loops):
                    pause_end = time.perf_counter() + max(0.05, float(self.play_loop_delay_sec))
                    while alive() and time.perf_counter() < pause_end:
                        time.sleep(0.05)
        except Exception as e:
            self.playback_status_text = f"Macro berhenti karena galat: {e}"
        finally:
            if gen == self._play_gen:
                if multi and home and win32gui.IsWindow(home) and win32gui.GetForegroundWindow() != home:
                    self._activate(home)
                finished = self.playback_active
                self.playback_active = False
                if no_target:
                    self.playback_status_text = "Tidak ada akun target macro yang aktif."
                    self._flash("Macro: tidak ada jendela Roblox target", GRAY, 3.0)
                elif finished:
                    done_loops = loop_idx - (1 if max_loops > 0 and loop_idx > max_loops else 0)
                    self.playback_status_text = f"Selesai memutar ({max(0, done_loops)} loop)."
                    self._flash(f"Macro selesai  ·  {max(0, done_loops)} loop", GREEN, 2.5)
                self._notify_ui()

    # --- Simpan / Muat / Hapus Preset Macro (.json) ---
    @staticmethod
    def _clean_name(name: str) -> str:
        return "".join(c for c in (name or "").strip() if c.isalnum() or c in (" ", "_", "-")).strip()

    def list_saved_macros(self) -> List[str]:
        files = sorted(self.macros_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [p.stem for p in files]

    def save_macro_preset(self, name: str) -> Tuple[bool, str]:
        clean = self._clean_name(name)
        if not clean:
            return False, "Nama macro tidak valid."
        if not self.recorded_events:
            return False, "Belum ada rekaman aksi untuk disimpan."
        payload = {
            "name": clean,
            "options": {
                "keyboard": self.rec_opt_keyboard,
                "mouse_click": self.rec_opt_mouse_click,
                "mouse_move": self.rec_opt_mouse_move,
            },
            "events": self.recorded_events,
        }
        path = self.macros_dir / f"{clean}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        return True, f"Macro '{clean}' tersimpan ({len(self.recorded_events)} aksi)."

    def load_macro_preset(self, name: str) -> Tuple[bool, str]:
        path = self.macros_dir / f"{name}.json"
        if not path.exists():
            return False, "File macro tidak ditemukan."
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.recorded_events = data.get("events", [])
            self.playback_status_text = f"Macro '{name}' dimuat ({len(self.recorded_events)} aksi)."
            self._notify_ui()
            return True, self.playback_status_text
        except Exception as e:
            return False, f"Gagal memuat macro: {e}"

    def delete_macro_preset(self, name: str) -> bool:
        path = self.macros_dir / f"{self._clean_name(name)}.json"
        if path.exists():
            path.unlink()
            if self.last_saved_macro == name:
                self.last_saved_macro = ""
            return True
        return False

    def rename_macro_preset(self, old: str, new: str) -> Tuple[bool, str]:
        src = self.macros_dir / f"{self._clean_name(old)}.json"
        clean = self._clean_name(new)
        if not src.exists():
            return False, "File macro tidak ditemukan."
        if not clean:
            return False, "Nama macro tidak valid."
        dst = self.macros_dir / f"{clean}.json"
        if dst.exists() and dst != src:
            return False, f"Sudah ada macro bernama '{clean}'."
        try:
            data = json.loads(src.read_text(encoding="utf-8"))
            data["name"] = clean
            dst.write_text(json.dumps(data, indent=2), encoding="utf-8")
            if dst != src:
                src.unlink()
        except Exception as e:
            return False, f"Gagal mengganti nama: {e}"
        if self.last_saved_macro == old:
            self.last_saved_macro = clean
        return True, f"Nama macro diganti jadi '{clean}'."

    # ------------------------------------------------------------------
    # FITUR 2: GERAK BARENGAN / SYNCHRONIZER [F8]
    # ------------------------------------------------------------------
    def toggle_mirror_mode(self):
        if not self.mirror_active:
            self._get_roblox_hwnds(force=True)  # isi cache sebelum hook mulai membacanya
        self.mirror_active = not self.mirror_active
        if not self.mirror_active:
            self._release_mirror_held_inputs()
            self._flash("Gerak Barengan mati", GRAY, 2.0)
        self._notify_ui()

    def _release_mirror_held_inputs(self):
        # Gerak Barengan selalu tekan+lepas sekaligus, jadi tidak ada tombol tertinggal di akun lain
        self._mirror_held_vks.clear()
        self._mirror_held_buttons.clear()

    # ------------------------------------------------------------------
    # FITUR 2B: SENTIL BERKALA
    # ------------------------------------------------------------------
    def toggle_nudge(self):
        self.nudge_active = not self.nudge_active
        self._nudge_gen += 1
        if self.nudge_active:
            threading.Thread(target=self._nudge_loop, args=(self._nudge_gen,), daemon=True).start()
        else:
            self.nudge_status = "Sentil mati."
        self._notify_ui()

    def _nudge_loop(self, gen: int):
        alive = lambda: self.nudge_active and gen == self._nudge_gen
        note = ""
        while alive():
            end_t = time.monotonic() + self.nudge_interval_s
            while alive() and time.monotonic() < end_t:
                self.nudge_status = f"{note}Sentil berikutnya {int(end_t - time.monotonic()) + 1} dtk"
                time.sleep(0.2)
            if not alive():
                break
            if self.recording_active or self.playback_active:
                note = "Ditunda (macro jalan) · "
                continue
            try:
                fg = win32gui.GetForegroundWindow()
                hwnds = [h for h in (self.nudge_targets_provider() if self.nudge_targets_provider else []) if h != fg]
                if not hwnds:
                    note = "Tidak ada akun lain · "
                    continue
                if self.nudge_key == "left_click":
                    down = {"type": "mouse_down", "button": "left", "rx": 0.5, "ry": 0.5}
                else:
                    down = {"type": "key_down", "vk": KEY_MAP[self.nudge_key]}
                self.nudge_status = f"Menyentil {len(hwnds)} akun..."
                self._tap_targets(hwnds, down, fg, alive)
                note = ""
            except Exception as e:
                note = f"Gagal: {e} · "

    # ------------------------------------------------------------------
    # FITUR 3: QUICK AUTO CLICKER [F6]
    # ------------------------------------------------------------------
    def toggle_auto_clicker(self):
        self.clicker_active = not self.clicker_active
        self._clicker_gen += 1
        if self.clicker_active:
            self._clicker_thread = threading.Thread(target=self._quick_clicker_loop, args=(self._clicker_gen,), daemon=True)
            self._clicker_thread.start()
        else:
            self._flash("Auto Klik berhenti", GRAY, 2.0)
        self._notify_ui()

    def _clicker_tap(self, act: str) -> dict:
        if act in ("left_click", "right_click", "hold_left"):
            return {"type": "click", "button": "right" if act == "right_click" else "left", "rx": 0.5, "ry": 0.5}
        return {"type": "tap_key", "vk": KEY_MAP.get(act, 0x45)}

    def _quick_clicker_loop(self, gen: int = 0):
        """
        Jendela Roblox yang sedang kamu buka: diklik DI POSISI KURSOR tanpa memindah kursor (kursor bebas).
        Akun lain di belakang: dikunjungi kilat paling cepat tiap BG_CLICK_MIN_SEC, ditunda sebentar
        selama kamu sedang menggerakkan mouse/mengetik supaya kursor tidak direbut.
        """
        alive = lambda: self.clicker_active and gen == self._clicker_gen
        next_main = 0.0
        next_bg = 0.0
        defer_since: Optional[float] = None
        held_on = 0  # jendela tempat klik kiri sedang ditahan (mode hold_left)
        try:
            while alive():
                act = self.clicker_action
                interval = max(0.05, self.clicker_interval_ms / 1000.0)
                now = time.perf_counter()
                fg = win32gui.GetForegroundWindow()
                if self.play_target_mode == "active" and fg not in self._get_roblox_hwnds():
                    targets = []  # target "Akun Aktif" tapi kamu sedang di aplikasi lain: diam dulu
                else:
                    targets = self._resolve_target_hwnds()

                if held_on and (held_on != fg or act != "hold_left"):
                    if held_on == fg:
                        self._button("left", False)
                    held_on = 0

                # 1) Jendela aktif: di tempat, tanpa pindah jendela & tanpa memindah kursor
                if fg in targets and now >= next_main:
                    next_main = now + interval
                    is_mouse = act in ("left_click", "right_click", "hold_left")
                    if (not is_mouse or self._cursor_inside(fg)) and self._io_lock.acquire(blocking=False):
                        try:
                            if win32gui.GetForegroundWindow() == fg:
                                if act == "hold_left":
                                    if not held_on:
                                        self._button("left", True)
                                        held_on = fg
                                elif is_mouse:
                                    btn = "right" if act == "right_click" else "left"
                                    self._button(btn, True)
                                    time.sleep(0.03)
                                    self._button(btn, False)
                                else:
                                    vk = KEY_MAP.get(act, 0x45)
                                    self._send_hw_key(vk, False)
                                    time.sleep(0.04)
                                    self._send_hw_key(vk, True)
                        finally:
                            self._io_lock.release()

                # 2) Akun lain: kunjungan kilat, lalu kembali
                others = [h for h in targets if h != fg]
                if others and now >= next_bg:
                    busy = (time.monotonic() - self._last_user_input) < USER_BUSY_SEC
                    if busy and (defer_since is None or now - defer_since < USER_BUSY_MAX_DEFER):
                        if defer_since is None:
                            defer_since = now
                    else:
                        defer_since = None
                        if held_on:  # jangan sampai klik kiri tertahan terbawa ke jendela lain
                            self._button("left", False)
                            held_on = 0
                        home = fg if fg and win32gui.IsWindow(fg) else None
                        t_sweep = time.perf_counter()
                        self._sweep(others, [self._clicker_tap(act)], home, alive)
                        took = time.perf_counter() - t_sweep
                        # Jendela yang lambat diaktifkan membuat kunjungan lama: beri jendelamu minimal 2x waktu itu
                        next_bg = time.perf_counter() + max(interval, BG_CLICK_MIN_SEC, 2.0 * took)

                if not targets:
                    time.sleep(0.25)
                    continue
                due = next_main if fg in targets else now + 0.05
                if others:
                    due = min(due, max(next_bg, now + 0.02))
                time.sleep(max(0.004, min(0.05, due - time.perf_counter())))
        finally:
            if held_on and win32gui.GetForegroundWindow() == held_on:
                self._button("left", False)

    def stop_all(self):
        was_any = self._any_feature_active() or self.nudge_active
        was_recording = self.recording_active
        if self.nudge_active:
            self.toggle_nudge()
        if self.clicker_active:
            self.clicker_active = False
            self._clicker_gen += 1
        if self.recording_active:
            self.stop_recording()
        if self.playback_active:
            self.stop_playback()
        if self.mirror_active:
            self.mirror_active = False
            self._release_mirror_held_inputs()
        if was_any and not was_recording:  # notifikasi "rekaman tersimpan" jangan tertimpa
            self._flash("Semua fitur input dihentikan", GRAY, 2.5)
        self._notify_ui()
