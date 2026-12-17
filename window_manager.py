import ctypes
from ctypes import wintypes
import math
import threading
from typing import Dict, List, Optional, Tuple

import keyboard
import psutil
import win32con
import win32gui
import win32process

# Aktifkan Per-Monitor DPI Awareness agar koordinat & ukuran jendela akurat
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

SWP_NOSENDCHANGING = 0x0400


class RobloxWindowManager:
    """Mengelola judul, posisi, ukuran paksa (Tiny AFK ber-titlebar), borderless, dan Smart Peek F7."""

    PRESETS = {
        "normal": (800, 600),
        "mini": (480, 320),
        "kecil": (360, 250),
        "tiny": (255, 175),
    }

    def __init__(self, store, launcher):
        self.store = store
        self.launcher = launcher
        self._original_styles: Dict[int, int] = {}
        self._peeked_hwnd: Optional[int] = None
        self._peek_saved_rect: Optional[Tuple[int, int, int, int]] = None
        self._hotkey_registered = False
        # Kunci input bersama: Anti-Kick (watchdog), Macro, Gerak Barengan & Auto Klik
        # semuanya memindah fokus + kursor. Tanpa kunci ini input bisa nyasar ke jendela lain.
        self.input_lock = threading.RLock()

    def get_roblox_windows(self) -> List[dict]:
        """Mengembalikan daftar jendela utama Roblox yang sedang aktif beserta info akunnya."""
        pid_to_uid = {pid: uid for uid, pid in list(self.launcher.active_pids.items())}
        roblox_pids = set(pid_to_uid.keys())

        for proc in psutil.process_iter(["pid", "name"]):
            if proc.info["name"] and "RobloxPlayerBeta.exe" in proc.info["name"]:
                roblox_pids.add(proc.info["pid"])

        windows = []

        def enum_cb(hwnd, _):
            if not win32gui.IsWindowVisible(hwnd):
                return
            ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            if ex_style & win32con.WS_EX_TOOLWINDOW:
                return

            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid in roblox_pids:
                rect = win32gui.GetWindowRect(hwnd)
                w, h = rect[2] - rect[0], rect[3] - rect[1]
                if w > 0 or h > 0 or win32gui.IsIconic(hwnd):
                    uid = pid_to_uid.get(pid)
                    acc = self.store.accounts.get(uid) if uid else None
                    windows.append(
                        {
                            "hwnd": hwnd,
                            "pid": pid,
                            "user_id": uid,
                            "username": acc["username"] if acc else f"PID-{pid}",
                            "tag": acc.get("tag", "") if acc else "",
                        }
                    )

        win32gui.EnumWindows(enum_cb, None)
        windows.sort(key=lambda item: item["pid"])
        return windows

    def rename_all_windows(self) -> int:
        """Mengubah judul tiap jendela Roblox menjadi 'Roblox — @username (Tag)'."""
        windows = self.get_roblox_windows()
        renamed = 0
        for win in windows:
            tag_part = f" ({win['tag']})" if win["tag"] else ""
            new_title = f"Roblox — @{win['username']}{tag_part}"
            try:
                win32gui.SetWindowText(win["hwnd"], new_title)
                renamed += 1
            except Exception:
                pass
        return renamed

    @staticmethod
    def get_work_area() -> Tuple[int, int, int, int]:
        """Mengambil area layar yang tersedia (tidak tertutup taskbar Windows)."""
        rect = wintypes.RECT()
        ok = ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
        if ok:
            return (rect.left, rect.top, rect.right, rect.bottom)
        w = ctypes.windll.user32.GetSystemMetrics(0)
        h = ctypes.windll.user32.GetSystemMetrics(1)
        return (0, 0, w, h)

    def _force_resize_window(self, hwnd: int, x: int, y: int, w: int, h: int, compact_mode: bool = True):
        """
        Mengecilkan jendela di bawah 800x600 sambil mempertahankan Title Bar (WS_CAPTION)
        agar tetap bisa di-drag dan otomatis melebar ke ukuran normal windowed saat ditarik.
        """
        current_style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
        if hwnd not in self._original_styles:
            self._original_styles[hwnd] = current_style

        if compact_mode and (w < 800 or h < 600):
            # Pertahankan WS_CAPTION, WS_SYSMENU, WS_MINIMIZEBOX; lepas hanya thickframe & maximizebox
            base_style = current_style | win32con.WS_CAPTION | win32con.WS_SYSMENU | win32con.WS_MINIMIZEBOX
            new_style = base_style & ~(win32con.WS_THICKFRAME | win32con.WS_MAXIMIZEBOX)
        else:
            new_style = self._original_styles.get(hwnd, current_style | win32con.WS_OVERLAPPEDWINDOW)

        win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, new_style)
        win32gui.SetWindowPos(
            hwnd,
            0,
            x,
            y,
            w,
            h,
            win32con.SWP_NOZORDER
            | win32con.SWP_NOACTIVATE
            | win32con.SWP_FRAMECHANGED
            | SWP_NOSENDCHANGING,
        )

    def arrange_grid(self) -> int:
        """Menyusun semua jendela Roblox aktif dalam grid rapi tanpa tumpang tindih."""
        windows = self.get_roblox_windows()
        count = len(windows)
        if count == 0:
            return 0

        self._reset_peek_state()
        left, top, right, bottom = self.get_work_area()
        area_w = right - left
        area_h = bottom - top

        cols = math.ceil(math.sqrt(count))
        rows = math.ceil(count / cols)
        cell_w = area_w // cols
        cell_h = area_h // rows

        for idx, win in enumerate(windows):
            hwnd = win["hwnd"]
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)

            r = idx // cols
            c = idx % cols
            x = left + (c * cell_w)
            y = top + (r * cell_h)
            self._force_resize_window(hwnd, x, y, cell_w, cell_h, compact_mode=(cell_w < 800 or cell_h < 600))

        self.rename_all_windows()
        return count

    def apply_preset_layout(self, preset_name: str) -> int:
        """Menyusun semua jendela Roblox dengan ukuran preset ('normal', 'mini', 'kecil', 'tiny')."""
        if preset_name not in self.PRESETS:
            return 0

        windows = self.get_roblox_windows()
        if preset_name != "normal":
            # Akun Utama tidak ikut dikecilkan agar tetap enak dimainkan
            windows = [w for w in windows if not self.store.is_main(w.get("user_id"))]
        if not windows:
            return 0

        self._reset_peek_state()
        target_w, target_h = self.PRESETS[preset_name]
        left, top, right, bottom = self.get_work_area()
        area_w = right - left
        area_h = bottom - top

        cols = max(1, area_w // target_w)
        is_small = preset_name != "normal"

        for idx, win in enumerate(windows):
            hwnd = win["hwnd"]
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)

            r = idx // cols
            c = idx % cols
            x = left + (c * target_w)
            y = top + (r * target_h)

            if y + target_h > bottom:
                y = top + ((idx * 35) % max(1, area_h - target_h))

            self._force_resize_window(hwnd, x, y, target_w, target_h, compact_mode=is_small)

        self.rename_all_windows()
        return len(windows)

    def minimize_all(self) -> int:
        windows = self.get_roblox_windows()
        for win in windows:
            win32gui.ShowWindow(win["hwnd"], win32con.SW_MINIMIZE)
        return len(windows)

    def restore_all(self) -> int:
        windows = self.get_roblox_windows()
        for win in windows:
            win32gui.ShowWindow(win["hwnd"], win32con.SW_RESTORE)
        return len(windows)

    def set_borderless(self, enable: bool = True) -> int:
        """Menghilangkan atau mengembalikan bingkai/title bar jendela Roblox sepenuhnya."""
        windows = self.get_roblox_windows()
        flags_to_strip = (
            win32con.WS_CAPTION
            | win32con.WS_THICKFRAME
            | win32con.WS_MINIMIZEBOX
            | win32con.WS_MAXIMIZEBOX
            | win32con.WS_SYSMENU
        )

        for win in windows:
            hwnd = win["hwnd"]
            current_style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)

            if enable:
                if hwnd not in self._original_styles:
                    self._original_styles[hwnd] = current_style
                new_style = current_style & ~flags_to_strip
            else:
                new_style = self._original_styles.pop(hwnd, current_style | win32con.WS_OVERLAPPEDWINDOW)

            win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, new_style)
            win32gui.SetWindowPos(
                hwnd,
                0,
                0,
                0,
                0,
                0,
                win32con.SWP_FRAMECHANGED
                | win32con.SWP_NOMOVE
                | win32con.SWP_NOSIZE
                | win32con.SWP_NOZORDER,
            )
        return len(windows)

    def _force_foreground(self, hwnd: int):
        try:
            fg_hwnd = win32gui.GetForegroundWindow()
            fg_tid, _ = win32process.GetWindowThreadProcessId(fg_hwnd)
            cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
            if fg_tid != cur_tid:
                win32process.AttachThreadInput(fg_tid, cur_tid, True)
                win32gui.SetForegroundWindow(hwnd)
                win32process.AttachThreadInput(fg_tid, cur_tid, False)
            else:
                win32gui.SetForegroundWindow(hwnd)
        except Exception:
            try:
                win32gui.BringWindowToTop(hwnd)
            except Exception:
                pass

    def _reset_peek_state(self):
        self._peeked_hwnd = None
        self._peek_saved_rect = None

    def toggle_smart_peek(self):
        """
        Hotkey F7: Membesarkan jendela Roblox di bawah kursor ke 850x620 di tengah layar,
        atau mengembalikannya ke ukuran/posisi kecil semula.
        """
        roblox_hwnds = {w["hwnd"] for w in self.get_roblox_windows()}
        if not roblox_hwnds:
            return

        if self._peeked_hwnd and win32gui.IsWindow(self._peeked_hwnd):
            if self._peek_saved_rect:
                x1, y1, x2, y2 = self._peek_saved_rect
                w, h = x2 - x1, y2 - y1
                self._force_resize_window(self._peeked_hwnd, x1, y1, w, h, compact_mode=(w < 800 or h < 600))
            self._reset_peek_state()
            return

        cursor_pos = win32gui.GetCursorPos()
        raw_hwnd = win32gui.WindowFromPoint(cursor_pos)
        root_hwnd = win32gui.GetAncestor(raw_hwnd, win32con.GA_ROOT)

        if root_hwnd not in roblox_hwnds:
            return

        if win32gui.IsIconic(root_hwnd):
            win32gui.ShowWindow(root_hwnd, win32con.SW_RESTORE)

        self._peeked_hwnd = root_hwnd
        self._peek_saved_rect = win32gui.GetWindowRect(root_hwnd)

        left, top, right, bottom = self.get_work_area()
        peek_w, peek_h = 850, 620
        center_x = left + ((right - left - peek_w) // 2)
        center_y = top + ((bottom - top - peek_h) // 2)

        self._force_resize_window(root_hwnd, center_x, center_y, peek_w, peek_h, compact_mode=False)
        self._force_foreground(root_hwnd)

    def start_hotkey_listener(self):
        if not self._hotkey_registered:
            keyboard.add_hotkey("f7", self.toggle_smart_peek)
            self._hotkey_registered = True

    def stop_hotkey_listener(self):
        if self._hotkey_registered:
            try:
                keyboard.remove_hotkey("f7")
            except Exception:
                pass
            self._hotkey_registered = False