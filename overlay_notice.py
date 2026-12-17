"""
Indikator kecil yang melayang di atas layar (selalu paling atas, tembus klik, tidak merebut fokus).

Dipakai untuk status yang harus terlihat walau kamu sedang di jendela Roblox (hotkey F6/F8/F9/F10):
- teks tetap  : "Sedang merekam macro", "Memutar macro", "Auto Klik jalan", ...
- teks sekilas: "Perekaman berhenti · tersimpan", "Auto Klik berhenti", ...

Jendelanya punya thread & antrean pesan sendiri; pemanggil dari thread mana pun cukup memanggil
set_sticky() / flash() (aman dan cepat, boleh dari callback hook keyboard).
"""
import ctypes
import threading
import time
from ctypes import wintypes
from typing import List, Optional, Tuple

import win32api
import win32con
import win32gui

CLASS_NAME = "RbxDeckIndikator"
WM_APP_REFRESH = win32con.WM_APP + 41
TIMER_ID = 1

RED = (239, 68, 68)
GREEN = (34, 197, 94)
AMBER = (245, 158, 11)
BLUE = (96, 165, 250)
GRAY = (148, 163, 184)

_BG = 0x201814          # BGR: #141820
_TEXT = 0xF5F0EB        # BGR: #EBF0F5


def _rgb(c: Tuple[int, int, int]) -> int:
    return win32api.RGB(*c)


class OverlayNotice:
    def __init__(self):
        self.enabled = True
        self._lock = threading.Lock()
        self._sticky: List[Tuple[str, tuple]] = []
        self._flash: Optional[Tuple[str, tuple, float]] = None
        self._hwnd = 0
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._shown: Optional[Tuple[str, tuple]] = None
        self._font = None
        self._scale = 1.0

    # ---------------- API (thread mana pun) ----------------
    def set_sticky(self, items: List[Tuple[str, tuple]]):
        """Daftar (teks, warna) yang tampil terus sampai diganti. Kosong = sembunyikan."""
        with self._lock:
            if items == self._sticky:
                return
            self._sticky = list(items)
        self._poke()

    def flash(self, text: str, color: tuple = GRAY, secs: float = 3.0):
        with self._lock:
            self._flash = (text, color, time.monotonic() + secs)
        self._poke()

    def close(self):
        if self._hwnd:
            try:
                win32gui.PostMessage(self._hwnd, win32con.WM_CLOSE, 0, 0)
            except Exception:
                pass

    # ---------------- internal ----------------
    def _poke(self):
        if not self.enabled:
            return
        if not self._thread or not self._thread.is_alive():
            self._ready.clear()
            self._thread = threading.Thread(target=self._run, name="RbxDeckIndikator", daemon=True)
            self._thread.start()
            self._ready.wait(2.0)
        if self._hwnd:
            try:
                win32gui.PostMessage(self._hwnd, WM_APP_REFRESH, 0, 0)
            except Exception:
                pass

    def _content(self) -> Optional[Tuple[str, tuple]]:
        with self._lock:
            if self._flash and time.monotonic() >= self._flash[2]:
                self._flash = None
            parts = [(t, c) for t, c in self._sticky]
            if self._flash:
                return self._flash[0], self._flash[1]
        if not parts:
            return None
        return "   |   ".join(t for t, _ in parts), parts[0][1]

    def _run(self):
        try:
            hinst = win32api.GetModuleHandle(None)
            wc = win32gui.WNDCLASS()
            wc.hInstance = hinst
            wc.lpszClassName = CLASS_NAME
            wc.lpfnWndProc = self._wndproc
            wc.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
            try:
                win32gui.RegisterClass(wc)
            except win32gui.error:
                pass  # kelas sudah terdaftar (thread sebelumnya)
            ex = (win32con.WS_EX_TOPMOST | win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
                  | win32con.WS_EX_TOOLWINDOW | 0x08000000)  # WS_EX_NOACTIVATE
            self._hwnd = win32gui.CreateWindowEx(ex, CLASS_NAME, "RbxDeck Indikator", win32con.WS_POPUP,
                                                 0, 0, 10, 10, 0, 0, hinst, None)
            win32gui.SetLayeredWindowAttributes(self._hwnd, 0, 238, win32con.LWA_ALPHA)
            try:
                hdc = win32gui.GetDC(0)
                self._scale = max(1.0, win32ui_dpi(hdc) / 96.0)
                win32gui.ReleaseDC(0, hdc)
            except Exception:
                self._scale = 1.0
            lf = win32gui.LOGFONT()
            lf.lfFaceName = "Segoe UI Semibold"
            lf.lfHeight = -int(15 * self._scale)
            lf.lfQuality = win32con.CLEARTYPE_QUALITY if hasattr(win32con, "CLEARTYPE_QUALITY") else 5
            self._font = win32gui.CreateFontIndirect(lf)
            ctypes.windll.user32.SetTimer(wintypes.HWND(self._hwnd), TIMER_ID, 250, None)
        except Exception as e:
            print("[indikator] gagal dibuat:", e)
            self._hwnd = 0
            self._ready.set()
            return
        self._ready.set()
        self._refresh()
        win32gui.PumpMessages()
        self._hwnd = 0

    def _wndproc(self, hwnd, msg, wp, lp):
        if msg == win32con.WM_PAINT:
            self._paint(hwnd)
            return 0
        if msg in (WM_APP_REFRESH, win32con.WM_TIMER):
            self._refresh()
            return 0
        if msg == win32con.WM_NCHITTEST:
            return -1  # HTTRANSPARENT: klik tembus ke jendela di bawahnya
        if msg == win32con.WM_MOUSEACTIVATE:
            return 3   # MA_NOACTIVATE
        if msg == win32con.WM_CLOSE:
            win32gui.DestroyWindow(hwnd)
            return 0
        if msg == win32con.WM_DESTROY:
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wp, lp)

    def _refresh(self):
        h = self._hwnd
        if not h:
            return
        content = self._content() if self.enabled else None
        if content is None:
            if self._shown is not None:
                win32gui.ShowWindow(h, win32con.SW_HIDE)
                self._shown = None
            return
        if content == self._shown and win32gui.IsWindowVisible(h):
            return
        self._shown = content
        text = content[0]
        s = self._scale
        hdc = win32gui.GetDC(h)
        old = win32gui.SelectObject(hdc, self._font)
        tw, th = win32gui.GetTextExtentPoint32(hdc, text)
        win32gui.SelectObject(hdc, old)
        win32gui.ReleaseDC(h, hdc)
        pad_x, dot = int(14 * s), int(10 * s)
        w = pad_x + dot + int(9 * s) + tw + pad_x
        ht = max(th, dot) + int(14 * s)
        # Tengah atas layar tempat jendela aktif berada (bukan selalu layar utama)
        try:
            mon = win32api.MonitorFromWindow(win32gui.GetForegroundWindow(), 2)
            wl, wt, wr, _wb = win32api.GetMonitorInfo(mon)["Work"]
        except Exception:
            wl, wt, wr = 0, 0, win32api.GetSystemMetrics(0)
        x = wl + (wr - wl - w) // 2
        y = wt + int(10 * s)
        rgn = win32gui.CreateRoundRectRgn(0, 0, w + 1, ht + 1, ht, ht)
        win32gui.SetWindowRgn(h, rgn, True)
        win32gui.SetWindowPos(h, win32con.HWND_TOPMOST, x, y, w, ht,
                              win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW)
        win32gui.InvalidateRect(h, None, True)

    def _paint(self, hwnd):
        hdc, ps = win32gui.BeginPaint(hwnd)
        try:
            content = self._shown
            l, t, r, b = win32gui.GetClientRect(hwnd)
            bg = win32gui.CreateSolidBrush(_BG)
            win32gui.FillRect(hdc, (l, t, r, b), bg)
            win32gui.DeleteObject(bg)
            if content:
                text, color = content
                s = self._scale
                dot = int(10 * s)
                pad_x = int(14 * s)
                cy = (b - t) // 2
                brush = win32gui.CreateSolidBrush(_rgb(color))
                pen = win32gui.CreatePen(win32con.PS_SOLID, 1, _rgb(color))
                ob, op = win32gui.SelectObject(hdc, brush), win32gui.SelectObject(hdc, pen)
                win32gui.Ellipse(hdc, pad_x, cy - dot // 2, pad_x + dot, cy + dot // 2 + 1)
                win32gui.SelectObject(hdc, ob)
                win32gui.SelectObject(hdc, op)
                win32gui.DeleteObject(brush)
                win32gui.DeleteObject(pen)
                old = win32gui.SelectObject(hdc, self._font)
                win32gui.SetBkMode(hdc, win32con.TRANSPARENT)
                win32gui.SetTextColor(hdc, _TEXT)
                tx = pad_x + dot + int(9 * s)
                win32gui.DrawText(hdc, text, -1, (tx, t, r, b),
                                  win32con.DT_SINGLELINE | win32con.DT_VCENTER | win32con.DT_NOPREFIX)
                win32gui.SelectObject(hdc, old)
        finally:
            win32gui.EndPaint(hwnd, ps)


def win32ui_dpi(hdc) -> int:
    return ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
