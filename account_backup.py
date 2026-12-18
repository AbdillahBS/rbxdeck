"""
Cadangan akun untuk pindah laptop / install ulang Windows.

accounts.json menyimpan cookie terkunci DPAPI Windows: hanya bisa dibuka di akun Windows yang sama,
jadi menyalin file itu ke laptop lain tidak berguna. Cadangan ini membuka kunci DPAPI lalu menguncinya
lagi dengan kata sandi pilihan pengguna (scrypt + AES-256-GCM), supaya bisa dibuka di laptop mana pun.
Saat dipulihkan, cookie dikunci lagi dengan DPAPI laptop tujuan.

Isi file: daftar akun (cookie, catatan, label, Akun Utama), game favorit, dan tim akun.
"""
import base64
import json
import os
import secrets
import time
from typing import Optional, Tuple

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from core_launcher import dpapi_decrypt, dpapi_encrypt

FORMAT = "rbxdeck-backup"
VERSION = 1
EXT = ".rbxdeck"
MIN_PASSWORD = 6
MAX_FILE_BYTES = 20 * 1024 * 1024
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 15, 8, 1
_AAD = b"rbxdeck-backup-v1"
ACCOUNT_FIELDS = ("username", "display_name", "tag", "avatar_url", "robux", "is_main", "added_at")


def _key(password: str, salt: bytes, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> bytes:
    return Scrypt(salt=salt, length=32, n=n, r=r, p=p).derive(password.encode("utf-8"))


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def build_payload(store, uids=None, app_version: str = "") -> Tuple[dict, list]:
    """Isi cadangan (belum dikunci) + daftar username yang cookie-nya tidak bisa dibuka di Windows ini."""
    accounts, unreadable = [], []
    for uid, acc in store.accounts.items():
        if uids is not None and uid not in uids:
            continue
        cookie = store.get_cookie(uid)
        if not cookie:
            unreadable.append(acc.get("username", uid))
            continue
        item = {"user_id": uid, "cookie": cookie, "note": store.get_note(uid)}
        item.update({k: acc[k] for k in ACCOUNT_FIELDS if k in acc})
        accounts.append(item)
    keep = {a["user_id"] for a in accounts}
    teams = {name: [u for u in members if u in keep] for name, members in (store.teams or {}).items()}
    payload = {
        "created_at": int(time.time()),
        "app_version": app_version,
        "accounts": accounts,
        "favorites": list(store.favorites or []),
        "teams": {k: v for k, v in teams.items() if v},
    }
    return payload, unreadable


def encrypt_payload(payload: dict, password: str) -> bytes:
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    data = AESGCM(_key(password, salt)).encrypt(nonce, json.dumps(payload, ensure_ascii=False).encode("utf-8"), _AAD)
    box = {"format": FORMAT, "v": VERSION, "kdf": "scrypt", "n": SCRYPT_N, "r": SCRYPT_R, "p": SCRYPT_P,
           "salt": _b64(salt), "nonce": _b64(nonce), "data": _b64(data)}
    return json.dumps(box, indent=1).encode("utf-8")


def decrypt_file_bytes(raw: bytes, password: str) -> Tuple[bool, object]:
    try:
        box = json.loads(raw.decode("utf-8"))
        if not isinstance(box, dict) or box.get("format") != FORMAT:
            return False, "Ini bukan file cadangan RbxDeck."
        if int(box.get("v", 0)) > VERSION:
            return False, "File cadangan ini dibuat RbxDeck versi lebih baru. Update RbxDeck dulu."
        n, r, p = int(box["n"]), int(box["r"]), int(box["p"])
        if not (2 ** 10 <= n <= 2 ** 20 and 1 <= r <= 16 and 1 <= p <= 4):
            return False, "File cadangan rusak."
        salt, nonce, data = (base64.b64decode(box[k]) for k in ("salt", "nonce", "data"))
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return False, "File cadangan rusak atau bukan file cadangan RbxDeck."
    try:
        plain = AESGCM(_key(password, salt, n, r, p)).decrypt(nonce, data, _AAD)
    except InvalidTag:
        return False, "Kata sandi salah, atau file cadangan rusak."
    try:
        payload = json.loads(plain.decode("utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("accounts"), list):
            raise ValueError
    except (ValueError, UnicodeDecodeError):
        return False, "Isi file cadangan rusak."
    return True, payload


def export_backup(store, path: str, password: str, app_version: str = "", uids=None) -> Tuple[bool, str, int]:
    if len(password or "") < MIN_PASSWORD:
        return False, f"Kata sandi minimal {MIN_PASSWORD} karakter.", 0
    payload, unreadable = build_payload(store, uids, app_version)
    if not payload["accounts"]:
        return False, "Tidak ada akun yang bisa dicadangkan.", 0
    raw = encrypt_payload(payload, password)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, path)
    n = len(payload["accounts"])
    msg = f"{n} akun, {len(payload['favorites'])} favorit & {len(payload['teams'])} tim dicadangkan."
    if unreadable:
        msg += f" Dilewati (cookie tidak bisa dibuka): {', '.join('@' + u for u in unreadable[:5])}."
    return True, msg, n


def read_backup(path: str, password: str) -> Tuple[bool, object]:
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            return False, "File terlalu besar untuk file cadangan RbxDeck."
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        return False, f"File tidak bisa dibuka: {e}"
    return decrypt_file_bytes(raw, password)


def _local_cookie_ok(store, uid: str) -> bool:
    acc = store.accounts.get(uid) or {}
    return bool(store.get_cookie(uid)) and not acc.get("login_expired")


def import_payload(store, payload: dict) -> dict:
    """
    Gabungkan isi cadangan ke daftar akun. Akun yang sudah ada & cookie-nya masih bisa dipakai tidak diubah
    (cookie di laptop ini bisa lebih baru); yang cookie-nya rusak / perlu login ulang diganti dari cadangan.
    """
    added, updated, kept, restored = 0, 0, 0, []
    for item in payload.get("accounts") or []:
        if not isinstance(item, dict):
            continue
        uid = str(item.get("user_id") or "")
        cookie = str(item.get("cookie") or "")
        if not uid.isdigit() or not cookie.startswith("_|WARNING:"):
            continue
        existing = store.accounts.get(uid)
        if existing and _local_cookie_ok(store, uid):
            kept += 1
            if not store.get_note(uid) and item.get("note"):
                existing["note"] = ""
                existing["note_enc"] = dpapi_encrypt(str(item["note"]))
            if not existing.get("tag") and item.get("tag"):
                existing["tag"] = str(item["tag"])
            continue
        acc = dict(existing or {})
        acc.update({k: item[k] for k in ACCOUNT_FIELDS if k in item})
        if existing:
            acc["is_main"] = bool(existing.get("is_main", False))   # pilihan di laptop ini yang dipakai
        note = str(item.get("note") or "")
        acc.update({"user_id": uid, "cookie_enc": dpapi_encrypt(cookie), "note": "",
                    "note_enc": dpapi_encrypt(note) if note else acc.get("note_enc", "")})
        acc.setdefault("username", uid)
        acc.pop("login_expired", None)
        store.accounts[uid] = acc
        restored.append(uid)
        if existing:
            updated += 1
        else:
            added += 1

    favs = 0
    have = {(f.get("link") or "").strip().lower() for f in store.favorites}
    for f in payload.get("favorites") or []:
        if not isinstance(f, dict):
            continue
        link = (f.get("link") or "").strip()
        if not link or link.lower() in have:
            continue
        have.add(link.lower())
        store.favorites.append({"id": str(f.get("id") or int(time.time() * 1000) + favs),
                                "name": str(f.get("name") or link), "link": link,
                                "place_id": str(f.get("place_id") or ""), "icon_url": str(f.get("icon_url") or "")})
        favs += 1

    teams = 0
    for name, members in (payload.get("teams") or {}).items():
        if not isinstance(members, list):
            continue
        members = [str(u) for u in members if str(u) in store.accounts]
        if not members:
            continue
        cur = store.teams.get(name)
        if cur is None:
            store.teams[name] = members
            teams += 1
        else:
            for u in members:
                if u not in cur:
                    cur.append(u)
    store.save()
    return {"added": added, "updated": updated, "kept": kept, "favorites": favs, "teams": teams,
            "restored": restored}


def summary_text(r: dict) -> str:
    parts = []
    if r["added"]:
        parts.append(f"{r['added']} akun baru")
    if r["updated"]:
        parts.append(f"{r['updated']} akun diperbarui")
    if r["kept"]:
        parts.append(f"{r['kept']} akun sudah ada")
    if r["favorites"]:
        parts.append(f"{r['favorites']} favorit")
    if r["teams"]:
        parts.append(f"{r['teams']} tim")
    return (", ".join(parts) or "Tidak ada yang baru") + "."


def default_filename(now: Optional[float] = None) -> str:
    return time.strftime("RbxDeck-cadangan-%Y%m%d", time.localtime(now)) + EXT
