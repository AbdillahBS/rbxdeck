"""Versi RbxDeck & catatan perubahan: satu-satunya sumber.

Dipakai oleh:
- web_main.py              menampilkan versi & membandingkan dengan versi di website (cek pembaruan)
- tools/buat_zip_rilis.py  menulis website/download/info.json (dibaca aplikasi & halaman "Apa yang baru")

Cara merilis versi baru:
1. Naikkan VERSION dan tambahkan entri baru PALING ATAS di CHANGELOG.
2. Jalankan "Buat RbxDeck.exe.bat".
3. Upload ulang folder website ke Vercel. Semua pengguna versi lama akan mendapat pemberitahuan.
"""

VERSION = "1.4"

UPDATE_INFO_URL = "https://rbxdeck.vercel.app/download/info.json"
DOWNLOAD_PAGE_URL = "https://rbxdeck.vercel.app/#download"

# Terbaru di atas. Tulis dengan bahasa pengguna, bukan bahasa programmer.
CHANGELOG = [
    {
        "version": "1.4",
        "date": "2026-12-18",
        "notes": [
            "Lanjut setelah laptop restart: nyalakan di Jaga AFK > 5. Kalau laptop restart sendiri (Windows Update, "
            "listrik padam) saat Jaga AFK jalan, RbxDeck terbuka sendiri lalu memasukkan lagi akun-akun tadi ke game "
            "yang sama, satu per satu. Kalau RbxDeck dibuka manual, RbxDeck menawarkan untuk melanjutkan.",
            "Cadangan akun untuk pindah laptop atau install ulang Windows: tombol Cadangan di daftar akun menyimpan "
            "semua akun, catatan, favorit dan tim ke 1 file berkata sandi, lalu bisa dipulihkan di laptop lain.",
            "Statistik per akun di halaman Jaga AFK: lama online, berapa kali putus, masuk lagi, gagal dan macet, "
            "untuk hari ini atau 7 hari terakhir.",
            "Tampilan bahasa Inggris: klik tombol EN di pojok kiri bawah (klik ID untuk kembali ke bahasa Indonesia).",
        ],
    },
    {
        "version": "1.3",
        "date": "2026-12-18",
        "notes": [
            "Update sekali klik: mulai versi ini, tombol Update sekarang mengunduh versi baru, memeriksa keasliannya, "
            "memasangnya, lalu membuka RbxDeck lagi. Akun, setelan dan macro tetap aman, dan kalau gagal versi lama dipakai lagi.",
            "Akun yang cookie-nya kedaluwarsa ditandai \"Perlu login ulang\" dan tidak dicoba masuk terus-terusan. "
            "Jaga AFK juga memeriksa cookie akun yang dijaga tiap 6 jam dan mengabari ke HP.",
            "Daftar akun disimpan dengan cara yang lebih aman, tidak bisa rusak kalau laptop mati saat menyimpan.",
            "Menu samping tidak terpotong lagi saat jendela RbxDeck dikecilkan.",
        ],
    },
    {
        "version": "1.2",
        "date": "2026-12-18",
        "notes": [
            "Kabar ke HP lewat Discord: tempel link webhook di halaman Jaga AFK, lalu RbxDeck mengirim pesan kalau akun "
            "gagal masuk lagi, dipakai login di tempat lain, internet lama putus, atau RbxDeck tertutup. Bisa juga "
            "ringkasan rutin tiap 1, 3 atau 6 jam.",
            "Jaga AFK kini mengenali Roblox yang macet (Not Responding) lebih dari 2 menit, lalu menutup dan "
            "memasukkannya lagi otomatis.",
        ],
    },
    {
        "version": "1.1.1",
        "date": "2026-12-18",
        "notes": [
            "Perbaikan: layar laptop yang sudah mati tidak lagi tiba-tiba menyala terus saat Jaga AFK. "
            "Anti-Kick tetap jalan, layar hanya menyala sekejap lalu dimatikan lagi.",
        ],
    },
    {
        "version": "1.1",
        "date": "2026-12-18",
        "notes": [
            "Jaga AFK kini mengenali akun yang putus atau gagal masuk server (kode 279, 277, 769, dan lainnya), "
            "termasuk yang tertahan di layar \"Disconnected\" atau \"Connection Failed\", lalu memasukkannya ulang otomatis.",
            "Kalau server game mati, akun dimasukkan ke server lain yang masih muat, tidak lagi kembali ke server yang mati. "
            "Akun yang putus bersamaan tetap diarahkan ke server yang sama.",
            "Saat internet putus, masuk ulang menunggu sampai koneksi kembali, dan jedanya makin panjang kalau gagal berulang.",
            "Pemberitahuan pembaruan: RbxDeck memberi tahu kalau ada versi baru beserta daftar perubahannya.",
        ],
    },
    {
        "version": "1.0",
        "date": "2026-12-17",
        "notes": [
            "Rilis pertama: banyak akun sekaligus, Tim Farm, Mode Hemat, Jaga AFK, auto klik, gerak barengan dan macro.",
        ],
    },
]


def parse_version(text: str) -> tuple:
    """'1.10' -> (1, 10). Bagian yang bukan angka dianggap 0, jadi tidak pernah error."""
    parts = []
    for piece in str(text or "").strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts) or (0,)


def is_newer(remote: str, local: str = VERSION) -> bool:
    return parse_version(remote) > parse_version(local)
