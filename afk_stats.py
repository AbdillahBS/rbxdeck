"""
Statistik Jaga AFK per akun, per hari (disimpan 7 hari): lama online, berapa kali putus, masuk lagi,
gagal masuk lagi, dan Roblox macet. Disimpan di rbxdeck_stats.json (data pribadi, tidak ikut rilis).
"""
import json
import os
import threading
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, Iterable, Optional

STATS_FILE = "rbxdeck_stats.json"
KEEP_DAYS = 7
SAVE_EVERY_SEC = 60
MAX_TICK_GAP_SEC = 15      # jeda lebih lama (laptop tidur, aplikasi macet) tidak dihitung online
KINDS = ("dc", "rejoin", "fail", "hang")


def _day(ts: Optional[float] = None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts))


class AfkStats:
    def __init__(self, path: str = STATS_FILE):
        self.path = Path(path)
        self._lock = threading.Lock()
        self.days: Dict[str, Dict[str, dict]] = {}
        self._last_tick: Optional[float] = None
        self._dirty = False
        self._last_save = 0.0
        self.load()

    # ---------- simpan / muat ----------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            days = data.get("days") if isinstance(data, dict) else None
            self.days = {d: v for d, v in (days or {}).items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            self.days = {}
        self._prune()

    def _prune(self, today: Optional[str] = None):
        today = today or _day()
        cutoff = (date.fromisoformat(today) - timedelta(days=KEEP_DAYS - 1)).isoformat()
        for d in [d for d in self.days if d < cutoff]:
            del self.days[d]

    def save(self, force: bool = False) -> bool:
        with self._lock:
            if not self._dirty and not force:
                return False
            body = {"v": 1, "days": self.days}
            tmp = self.path.with_name(self.path.name + ".tmp")
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(body, f, separators=(",", ":"))
                os.replace(tmp, self.path)
            except OSError:
                return False
            self._dirty = False
            self._last_save = time.time()
            return True

    def reset(self):
        with self._lock:
            self.days = {}
            self._dirty = True
        self.save()

    def maybe_save(self):
        if self._dirty and time.time() - self._last_save >= SAVE_EVERY_SEC:
            self.save()

    # ---------- mencatat ----------
    def _rec(self, uid: str, ts: Optional[float] = None) -> dict:
        d = _day(ts)
        day = self.days.get(d)
        if day is None:
            day = self.days[d] = {}
            self._prune(d)
        rec = day.get(uid)
        if rec is None:
            rec = day[uid] = {"online": 0, **{k: 0 for k in KINDS}}
        return rec

    def tick(self, running: Iterable[str], now: Optional[float] = None):
        """Dipanggil berkala: akun yang Roblox-nya jalan ditambah lama online-nya."""
        now = time.time() if now is None else now
        with self._lock:
            last, self._last_tick = self._last_tick, now
            if last is None:
                return
            gap = now - last
            if gap <= 0 or gap > MAX_TICK_GAP_SEC:
                return
            for uid in running:
                rec = self._rec(str(uid), now)
                rec["online"] = round(rec.get("online", 0) + gap, 1)
                self._dirty = True

    def add(self, uid: str, kind: str, now: Optional[float] = None):
        if kind not in KINDS:
            return
        with self._lock:
            rec = self._rec(str(uid), now)
            rec[kind] = rec.get(kind, 0) + 1
            self._dirty = True

    # ---------- laporan ----------
    def report(self, names: Dict[str, str], days: int = KEEP_DAYS, today: Optional[str] = None) -> dict:
        """
        Ringkasan untuk halaman: per akun (dijumlah `days` hari terakhir) + total per hari (untuk grafik).
        names: uid -> username (akun yang sudah dihapus tetap ditampilkan dengan ID-nya).
        """
        today = today or _day()
        t = date.fromisoformat(today)
        span = [(t - timedelta(days=i)).isoformat() for i in range(max(1, min(days, KEEP_DAYS)) - 1, -1, -1)]
        per_acc: Dict[str, dict] = {}
        per_day = []
        with self._lock:
            for d in span:
                day = self.days.get(d) or {}
                tot = {"day": d, "online": 0.0, **{k: 0 for k in KINDS}}
                for uid, rec in day.items():
                    a = per_acc.setdefault(uid, {"uid": uid, "online": 0.0, **{k: 0 for k in KINDS}})
                    for k in ("online",) + KINDS:
                        v = rec.get(k, 0) or 0
                        a[k] += v
                        tot[k] += v
                per_day.append(tot)
        rows = []
        for uid, a in per_acc.items():
            a["name"] = names.get(uid) or uid
            a["online"] = int(a["online"])
            rows.append(a)
        rows.sort(key=lambda r: (-r["online"], r["name"].lower()))
        for d in per_day:
            d["online"] = int(d["online"])
        total = {k: sum(r[k] for r in rows) for k in ("online",) + KINDS}
        return {"days": len(span), "rows": rows, "per_day": per_day, "total": total}


def fmt_duration(sec: float) -> str:
    sec = int(sec)
    h, m = divmod(sec // 60, 60)
    if h:
        return f"{h} jam {m} mnt" if m else f"{h} jam"
    return f"{m} mnt"
