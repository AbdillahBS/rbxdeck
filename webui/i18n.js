// RbxDeck — tampilan bahasa Inggris.
// Teks asli (Indonesia) tetap ditulis di HTML/JS seperti biasa. Kalau bahasa = "en", lapisan ini mengganti
// teks yang tampil di layar: kamus untuk teks tetap + pola untuk teks berisi angka / nama.
// Nilai <option> dikunci ke teks aslinya dulu, karena beberapa pilihan dibaca Python lewat teksnya.
"use strict";

const I18N = (() => {
  // ---------- Kamus: teks persis (spasi dirapikan) -> English ----------
  const D = {
    // Sidebar, bar atas & layar pembuka
    "Menyalakan mesin…": "Starting engine…",
    "Menyiapkan tampilan…": "Preparing interface…",
    "Menyiapkan hotkey & Jaga AFK…": "Setting up hotkeys & AFK Guard…",
    "Memuat akun & pengaturan…": "Loading accounts & settings…",
    "Lihat isi pembaruan": "See what's new",
    "Update tersedia": "Update available",
    "Beranda": "Home",
    "Layar Aktif": "Windows",
    "Mode Hemat": "Saver Mode",
    "Jaga AFK": "AFK Guard",
    "MATI": "OFF",
    "AKTIF": "ON",
    "Favorit": "Favorites",
    "Riwayat Log": "Log History",
    "Panduan 1-2-3": "Guide 1-2-3",
    "Sedang jalan": "Running",
    "RAM laptop": "Laptop RAM",
    "Bersihkan RAM": "Free up RAM",
    "Tutup ke Pojok": "Minimize to Tray",
    "Keluar": "Quit",
    "S I S T E M": "S Y S T E M",
    "M E N U": "M E N U",
    "Link game / cari akun...": "Game link / search accounts...",
    "Tempel link game atau cari akun": "Paste a game link or search accounts",
    "Gerak Off": "Sync Off",
    "Gerak On": "Sync On",
    "Auto Klik Off": "Auto Click Off",
    "Auto Klik On": "Auto Click On",
    "AFK Off": "AFK Off",
    "AFK Aktif": "AFK On",
    "Tidur": "Sleep",
    "Bersihkan RAM Roblox": "Free up Roblox RAM",
    "Akun": "Accounts",
    "Tutup & Aktifkan": "Close & Enable",
    "Bahasa: English": "Language: English",
    "Ganti bahasa": "Change language",

    // Beranda
    "RBXDECK · MULTI ROBLOX": "RBXDECK · MULTI ROBLOX",
    "Jalankan banyak akun sekaligus, pantau semuanya, dan biarkan AFK 24 jam dengan tenang.":
      "Run many accounts at once, keep an eye on all of them, and leave them AFK 24/7 with peace of mind.",
    "AKUN": "ACCOUNTS",
    "JALAN": "RUNNING",
    "Mau Main Game Apa?": "What Do You Want to Play?",
    "Main": "Play",
    "Pilih Server": "Pick Server",
    "Menu Roblox": "Roblox Menu",
    "Ikut Teman": "Join Friend",
    "Tempel link game Roblox atau link Private Server di sini...": "Paste a Roblox game link or Private Server link here...",
    "Cek": "Check",
    "Simpan ke Favorit": "Save to Favorites",
    "Client Roblox: Otomatis (Default Windows)": "Roblox client: Automatic (Windows default)",
    "Pilih Client": "Choose Client",
    "Tim Akun (Buka 1 Klik)": "Account Teams (1-Click Launch)",
    "ULT · GRUP CEPAT": "ULT · QUICK GROUPS",
    "+ Buat Tim": "+ New Team",
    "Akun Roblox Kamu": "Your Roblox Accounts",
    "Pilih Semua": "Select All",
    "Batal Pilih": "Clear Selection",
    "Segarkan": "Refresh",
    "Simpan / pulihkan akun untuk pindah laptop": "Back up / restore accounts to move to another laptop",
    "Cadangan": "Backup",
    "Tempel Cookie": "Paste Cookie",
    "+ Tambah Akun": "+ Add Account",
    "Siap meluncurkan akun.": "Ready to launch accounts.",
    "Jeda (dtk):": "Delay (s):",
    "Mulai Tercentang": "Launch Selected",
    "Kode server (atau klik Cari Server)": "Server code (or click Find Server)",
    "Paling Sepi": "Least Players",
    "Paling Ramai": "Most Players",
    "Acak": "Random",
    "Cari Server": "Find Server",
    "Tempel link Private Server, atau klik Private Server Saya": "Paste a Private Server link, or click My Private Servers",
    "Private Server Saya": "My Private Servers",
    "Bisa langsung tempel link Private Server model baru, lama, maupun link dari HP/WA.":
      "Works with new and old Private Server links, including links shared from your phone / WhatsApp.",
    "Buka halaman depan Roblox tanpa langsung masuk game.": "Open the Roblox home screen without joining a game.",
    "ID akun teman yang mau diikuti": "User ID of the friend to follow",
    "Pilih dari akunku...": "Pick from my accounts...",
    "Mengambil informasi game dari Roblox...": "Fetching game info from Roblox...",
    "Gagal cek game.": "Couldn't check the game.",
    "Link Game Kosong": "No Game Link",
    "Tempel link game atau Place ID di kotak atas dulu.": "Paste a game link or Place ID in the box above first.",
    "Server tidak ditemukan.": "No server found.",
    "Mengecek daftar Private Server milik akun...": "Checking this account's Private Servers...",
    "Tidak ditemukan Private Server aktif milik akun di game ini. Silakan tempel link PS langsung.":
      "This account has no active Private Server in this game. Paste the Private Server link directly.",
    "Simpan Favorit": "Save Favorite",
    "otomatis dari Roblox": "taken from Roblox",
    "Favorit tersimpan": "Favorite saved",
    "Hapus tim": "Delete team",
    "Belum ada Tim Akun. Klik + Buat Tim supaya besok bisa buka banyak akun sekaligus dalam 1 klik.":
      "No account teams yet. Click + New Team to launch many accounts at once with 1 click.",
    "Pilih Akun": "Select Accounts",
    "Centang minimal 1 akun untuk dijadikan Tim.": "Tick at least 1 account to make a team.",
    "Buat Tim Akun": "Create Account Team",
    "misal: Tim Farming Malam": "e.g. Night Farming Team",
    "Tim Kosong": "Empty Team",
    "Akun Utama: selalu lancar walau Mode Hemat aktif": "Main Account: always smooth, even with Saver Mode on",
    "Cookie akun ini ditolak Roblox. Login ulang lewat + Akun (Login Resmi Roblox), datanya otomatis diperbarui.":
      "Roblox rejected this account's cookie. Log in again via + Accounts (Official Roblox Login); the account is updated automatically.",
    "Perlu login ulang": "Needs re-login",
    "Salin catatan / password": "Copy note / password",
    "Ubah label & catatan": "Edit label & note",
    "Hapus akun": "Delete account",
    "Belum ada akun yang cocok. Klik '+ Tambah Akun' di atas.": "No matching accounts. Click '+ Add Account' above.",
    "Centang minimal 1 akun terlebih dahulu.": "Tick at least 1 account first.",
    "Jendela Roblox-nya tetap terbuka, tapi tidak dipantau lagi.": "Its Roblox window stays open but is no longer monitored.",
    "Hapus Akun": "Delete Account",
    "Label Akun": "Account Label",
    "Contoh: main / alt 4 / tumbal": "e.g. main / alt 4 / farm",
    "Catatan / Password (Terenkripsi DPAPI)": "Note / Password (DPAPI encrypted)",
    "Isi password atau catatan akun...": "Password or account note...",
    "Tampilkan / sembunyikan": "Show / hide",
    "Salin": "Copy",
    "Simpan": "Save",
    "Batal": "Cancel",
    "Tutup": "Close",
    "Ya": "Yes",
    "Mengerti": "Got it",
    "Tambah Akun Roblox": "Add Roblox Account",
    "Login Resmi Roblox": "Official Roblox Login",
    "Pakai Cookie": "Use Cookie",
    "Bulk Cookies": "Bulk Cookies",
    "Login langsung di halaman resmi roblox.com. Data akun aman tersimpan di laptopmu sendiri.":
      "Log in on the official roblox.com page. Account data stays safely on your own laptop.",
    "Buka Halaman Login": "Open Login Page",
    "Menunggu Login...": "Waiting for login...",
    "Jendela login Roblox sedang dibuka, silakan login akunmu...": "Opening the Roblox login window, please log in...",
    "Tempel kode .ROBLOSECURITY di sini": "Paste the .ROBLOSECURITY code here",
    "Label (Utama / Tumbal)": "Label (Main / Alt)",
    "Catatan (bebas)": "Note (optional)",
    "Tempel kode .ROBLOSECURITY terlebih dahulu.": "Paste the .ROBLOSECURITY code first.",
    "Menyimpan...": "Saving...",
    "Memverifikasi cookie ke server Roblox...": "Verifying the cookie with Roblox...",
    "1 cookie per baris — dukung cookie polos, username:pass:cookie, atau .ROBLOSECURITY=. Disimpan terenkripsi lokal di PC ini.":
      "1 cookie per line — plain cookies, username:pass:cookie, or .ROBLOSECURITY= are supported. Stored encrypted on this PC.",
    "Pilih File .txt": "Choose .txt File",
    "Label semua akun (misal: Tim AFK)": "Label for all accounts (e.g. AFK Team)",
    "Bersihkan": "Clear",
    "Impor Semua": "Import All",
    "Mengimpor...": "Importing...",
    "Isi minimal 1 baris cookie terlebih dahulu.": "Enter at least 1 cookie line first.",
    "Impor Cookie": "Import Cookie",
    "Tempel cookie .ROBLOSECURITY:": "Paste the .ROBLOSECURITY cookie:",
    "Tambahkan": "Add",
    "Catatan / password akun disalin ke clipboard.": "Account note / password copied to the clipboard.",
    "✓ Tersalin": "✓ Copied",
    "Segarkan Profil": "Refresh Profiles",
    "Memperbarui Robux & foto profil semua akun di latar...": "Updating Robux & profile pictures of all accounts in the background...",
    "Belum ada Roblox yang berjalan.": "No Roblox is running yet.",
    "Tutup & Aktifkan Multi-Akun": "Close & Enable Multi-Account",
    "Semua jendela Roblox yang sedang terbuka akan DITUTUP supaya kunci multi-akun bisa dipegang RbxDeck. Lanjutkan?":
      "All open Roblox windows will be CLOSED so RbxDeck can hold the multi-account lock. Continue?",
    "Tutup semua & aktifkan": "Close all & enable",
    "Gagal Mengaktifkan Multi-Akun": "Couldn't Enable Multi-Account",
    "Keluar dari RbxDeck": "Quit RbxDeck",
    "Jaga AFK, hotkey F6–F12 dan Mode Hemat ikut berhenti. Jendela Roblox yang sedang jalan tetap terbuka.":
      "AFK Guard, the F6–F12 hotkeys and Saver Mode stop too. Running Roblox windows stay open.",
    "Masuk lagi otomatis & Anti-Kick dinyalakan.": "Auto-rejoin & Anti-Kick turned on.",
    "Masuk lagi otomatis & Anti-Kick dimatikan.": "Auto-rejoin & Anti-Kick turned off.",
    "Layar monitor akan dimatikan dalam 1 detik (jangan gerakkan mouse)...": "The monitor turns off in 1 second (don't move the mouse)...",
    "Terjadi kesalahan": "Something went wrong",
    "Selamat pagi, siap gas?": "Good morning, ready to go?",
    "Selamat siang, siap gas?": "Good afternoon, ready to go?",
    "Selamat sore, siap gas?": "Good afternoon, ready to go?",
    "Selamat malam, siap gas?": "Good evening, ready to go?",
    "Halo, siap gas?": "Hi, ready to go?",
    "RbxDeck lama masih jalan": "The old RbxDeck is still running",
    "Tutup dulu RbxDeck versi lama (main.py), lalu klik Coba Lagi. Keduanya tidak boleh jalan bersamaan karena memakai kunci multi-akun, hotkey F6–F12 dan Jaga AFK yang sama.":
      "Close the old RbxDeck (main.py) first, then click Try Again. They can't run together because they share the multi-account lock, F6–F12 hotkeys and AFK Guard.",
    "Coba Lagi": "Try Again",

    // Cadangan akun
    "Cadangan Akun": "Account Backup",
    "Untuk pindah laptop atau install ulang Windows. Cookie di accounts.json terkunci ke Windows ini, jadi pindahkan akun lewat file cadangan berkata sandi.":
      "For moving to another laptop or reinstalling Windows. Cookies in accounts.json are locked to this Windows, so move accounts with a password-protected backup file.",
    "Simpan cadangan": "Save backup",
    "Semua akun, catatan, favorit & tim jadi 1 file.": "All accounts, notes, favorites & teams in 1 file.",
    "Pulihkan dari file": "Restore from file",
    "Akun yang sudah ada di sini tidak dihapus.": "Accounts already here are not removed.",
    "Simpan Cadangan Akun": "Save Account Backup",
    "Siapa pun yang punya file ini DAN tahu kata sandinya bisa memakai akunmu. Kata sandi yang lupa tidak bisa dipulihkan.":
      "Anyone who has this file AND knows the password can use your accounts. A forgotten password cannot be recovered.",
    "Kata sandi (minimal 6 karakter)": "Password (at least 6 characters)",
    "Ulangi kata sandi": "Repeat password",
    "Pilih tempat simpan...": "Choose where to save...",
    "Kata sandi minimal 6 karakter.": "The password needs at least 6 characters.",
    "Kedua kata sandi tidak sama.": "The passwords don't match.",
    "Menunggu tempat simpan dipilih...": "Waiting for a save location...",
    "Cadangan tersimpan": "Backup saved",
    "Pulihkan Cadangan Akun": "Restore Account Backup",
    "Kata sandi file cadangan": "Backup file password",
    "Pulihkan": "Restore",
    "Membuka file cadangan...": "Opening backup file...",
    "Cadangan dipulihkan": "Backup restored",
    "Kata sandi salah, atau file cadangan rusak.": "Wrong password, or the backup file is damaged.",
    "Ini bukan file cadangan RbxDeck.": "This is not an RbxDeck backup file.",
    "File cadangan rusak atau bukan file cadangan RbxDeck.": "The backup file is damaged or not an RbxDeck backup.",
    "Pilih file cadangan dulu.": "Choose a backup file first.",
    "Belum ada akun untuk dicadangkan.": "There are no accounts to back up yet.",
    "Tidak ada akun yang bisa dicadangkan.": "No accounts could be backed up.",
    "Tidak ada yang baru.": "Nothing new.",

    // Layar Aktif
    "Atur Ukuran Layar": "Window Sizes",
    "Tutup Semua": "Close All",
    "Arahkan mouse ke layar Roblox lalu tekan F7 untuk bolak-balik cepat besar ↔ kecil.":
      "Point the mouse at a Roblox window and press F7 to quickly toggle big ↔ small.",
    "Rapi (Grid)": "Tidy (Grid)",
    "Mini": "Mini",
    "Kecil": "Small",
    "Super Kecil": "Extra Small",
    "Mode Tidur ULT": "ULT Sleep Mode",
    "Normal (Bisa Klik)": "Normal (Clickable)",
    "Kiri-Kanan": "Left-Right",
    "Atas-Bawah": "Top-Bottom",
    "Kecilkan": "Minimize",
    "Munculkan": "Restore",
    "Akun Sedang Jalan": "Running Accounts",
    "Macro Recorder & Auto Click": "Macro Recorder & Auto Click",
    "⏺ Rekam Macro": "⏺ Record Macro",
    "⚡ Auto Klik [F6]": "⚡ Auto Click [F6]",
    "Rekam:": "Record:",
    "Klik & Tahan Mouse": "Mouse Clicks & Holds",
    "Gerak Kursor": "Cursor Movement",
    "Semua Akun": "All Accounts",
    "Pilih Akun...": "Choose Accounts...",
    "Akun Aktif": "Active Account",
    "🎯 Akun": "🎯 Accounts",
    "Cara memutar di banyak akun": "How to play back on many accounts",
    "Banyak akun: Otomatis": "Many accounts: Automatic",
    "Serentak (klik/skill)": "Simultaneous (clicks/skills)",
    "Bergiliran (persis, ada jalan)": "One by one (exact, with walking)",
    "Simpan / ganti nama rekaman": "Save / rename recording",
    "Hapus macro yang dipilih": "Delete the selected macro",
    "Rekaman otomatis tersimpan saat kamu berhenti (F9).": "Recordings are saved automatically when you stop (F9).",
    "Serentak": "Simultaneous",
    ": tiap klik/skill dikirim kilat ke semua akun.": ": every click/skill is sent instantly to all accounts.",
    "Bergiliran": "One by one",
    ": diputar persis satu akun demi satu (untuk macro jalan / tahan tombol).": ": played exactly, one account at a time (for walking / key-hold macros).",
    "⏺ Rekam [F9]": "⏺ Record [F9]",
    "⏹ Stop Rekam [F9]": "⏹ Stop Recording [F9]",
    "▶ Putar [F10]": "▶ Play [F10]",
    "⏹ Stop Putar [F10]": "⏹ Stop Playback [F10]",
    "⏹ Stop [F12]": "⏹ Stop [F12]",
    "Siap merekam.": "Ready to record.",
    "Toggle Auto Klik [F6]": "Toggle Auto Click [F6]",
    "⏹ Stop Auto Klik [F6]": "⏹ Stop Auto Click [F6]",
    "Akun yang sedang kamu buka diklik di posisi kursor, jadi kursor tetap bebas kamu gerakkan. Akun lain diklik bergantian secara kilat, paling cepat tiap 1 detik, dan menunggu sebentar saat kamu sedang memakai mouse.":
      "The account you're on is clicked at the cursor position, so you can still move the cursor freely. Other accounts are clicked in quick turns, at most once per second, pausing briefly while you're using the mouse.",
    "Gerak Barengan (Synchronizer) [F8]": "Move Together (Synchronizer) [F8]",
    "F8: tiap klik/skill di akun yang kamu mainkan dikirim kilat ke akun lain (±0,3–1 detik per akun: jendelanya muncul sekejap lalu kembali ke jendelamu). Jalan (WASD) tidak ikut, karena Roblox melepas tombol yang ditahan begitu jendelanya berganti.":
      "F8: every click/skill on the account you play is sent quickly to the other accounts (±0.3–1 s per account: its window pops up briefly, then focus returns to yours). Walking (WASD) isn't copied, because Roblox releases held keys as soon as the window changes.",
    "Keyboard (Skill/Spasi)": "Keyboard (Skills/Space)",
    "Aktifkan [F8]": "Enable [F8]",
    "● Aktif [F8]": "● On [F8]",
    "Sentil Berkala: akun selain ★ Akun Utama digilir, pencet 1 tombol, lalu kembali ke jendelamu.":
      "Periodic Nudge: accounts other than ★ Main Account take turns pressing 1 key, then focus returns to your window.",
    "tiap": "every",
    "detik": "seconds",
    "Mulai Sentil": "Start Nudge",
    "Stop Sentil": "Stop Nudge",
    "Sentil mati.": "Nudge is off.",
    "Layar Pantau CCTV": "CCTV Monitor",
    "Segarkan CCTV": "Refresh CCTV",
    "Fokus": "Focus",
    "Memuat gambar...": "Loading image...",
    "Belum ada jendela Roblox aktif untuk dipantau.": "No active Roblox window to monitor yet.",
    "Belum ada akun Roblox yang sedang berjalan.": "No Roblox account is running yet.",
    "★ Akun Utama": "★ Main Account",
    "Irit": "Saver",
    "Ganti Nama Jendela": "Rename Window",
    "Label / Nama Jendela Baru:": "New window label / name:",
    "Belum ada jendela Roblox yang berjalan.": "No Roblox window is running yet.",
    "Tutup Semua Akun": "Close All Accounts",
    "Tutup semua": "Close all",
    "(Preset Kosong)": "(No Presets)",
    "Pilih Akun Macro": "Choose Macro Accounts",
    "Belum ada jendela Roblox aktif.": "No active Roblox window yet.",
    "Pilih Akun yang Dijalankan Macro": "Choose Accounts to Run the Macro",
    "Akun yang tidak dicentang tetap bebas kamu mainkan manual.": "Unticked accounts stay free for you to play manually.",
    "Terapkan Target": "Apply Targets",
    "Hapus Macro": "Delete Macro",
    "Belum ada macro yang dipilih.": "No macro selected.",
    "Hapus": "Delete",
    "Ganti Nama Macro": "Rename Macro",
    "Nama baru": "New name",
    "misal: Auto Serang Boss": "e.g. Auto Boss Attack",
    "💾 Rekaman tersimpan": "💾 Recording saved",
    "Ganti nama": "Rename",
    "Rekaman Kosong": "Empty Recording",
    "Rekam aksi dulu dengan tombol Rekam [F9] sebelum menyimpan.": "Record some actions with Record [F9] before saving.",
    "Simpan Macro": "Save Macro",
    "Nama Preset Macro": "Macro Preset Name",
    "misal: Auto Mancing": "e.g. Auto Fishing",
    "Preset Macro": "Macro Preset",
    "Jendela tidak ditemukan": "Window not found",
    "Jendela Roblox ini sudah tertutup.": "This Roblox window is already closed.",
    "Perekaman berhenti": "Recording stopped",

    // Mode Hemat
    "Kondisi Laptop": "Laptop Status",
    "Batas CPU 35%": "CPU Limit 35%",
    "RAM LAPTOP": "LAPTOP RAM",
    "Memantau...": "Monitoring...",
    "BATAS PROSESOR": "CPU LIMIT",
    "BATAS FPS ROBLOX": "ROBLOX FPS LIMIT",
    "dibaca dari setelan Roblox": "read from Roblox settings",
    "Ruang Cadangan RAM (Anti-Penuh)": "Extra RAM Space (Anti-Full)",
    "Memindai drive...": "Scanning drives...",
    "Perluas — 1 Klik": "Expand — 1 Click",
    "Pilih Mode Hemat": "Choose a Saver Mode",
    "Cukup klik 1 kartu di bawah — semua pengaturan otomatis dijalankan.": "Just click 1 card below — all settings are applied automatically.",
    "5. Mode Ultimate": "5. Ultimate Mode",
    "ULTIMATE · PALING ADEM": "ULTIMATE · COOLEST",
    "10 FPS · Grafik Level 1 · Laptop Adem · Buka Gelombang Anti-Crash · Rem Anti-Crash · Bisukan Total":
      "10 FPS · Graphics Level 1 · Cool Laptop · Anti-Crash Waves · Anti-Crash Brake · Fully Muted",
    "⚡ Aktifkan Mode Ultimate": "⚡ Enable Ultimate Mode",
    "Yang benar-benar berlaku sekarang": "What's actually applied right now",
    "· diperbarui tiap 3 detik": "· updated every 3 seconds",
    "Pusat Penghemat Ultimate": "Ultimate Saver Center",
    "Tidurkan Layar": "Turn Off Screen",
    "Hapus Sampah Game": "Delete Game Junk",
    "1. Bersihkan RAM Otomatis": "1. Auto Free-up RAM",
    "Saat RAM laptop terpakai 80% ke atas, RAM akun Roblox dirapikan otomatis (Akun Utama tidak disentuh). Saat RAM masih lega, tidak ada yang diganggu.":
      "When laptop RAM use reaches 80% or more, Roblox accounts' RAM is tidied automatically (the Main Account is left alone). While RAM is fine, nothing is touched.",
    "2. Hapus Sampah Otomatis": "2. Auto Delete Junk",
    "Tiap 30 menit: log lama, cache sementara, crash dump & folder versi Roblox lama dihapus. File yang sedang dipakai Roblox tidak disentuh.":
      "Every 30 minutes: old logs, temporary cache, crash dumps & old Roblox version folders are deleted. Files Roblox is using are left alone.",
    "3. Mode Dingin Laptop": "3. Laptop Cooling Mode",
    "Tahan panas laptop supaya suhu turun 15–30°C saat AFK.": "Keep the laptop from overheating, 15–30°C cooler while AFK.",
    "4. Sisakan Tenaga Buat Kerja & Nonton": "4. Keep Power for Work & Videos",
    "Sisakan 4 core depan agar laptop tetap mulus dipakai.": "Reserve the first 4 cores so the laptop stays smooth to use.",
    "5. Buka Akun Bergelombang (Anti-Crash)": "5. Launch Accounts in Waves (Anti-Crash)",
    "Buka per gelombang, tunggu siap, lalu kecilkan & trim RAM.": "Launch in waves, wait until ready, then shrink windows & trim RAM.",
    "Kecilkan AFK": "Shrink for AFK",
    "Susun Grid": "Arrange Grid",
    "Biarkan": "Leave As Is",
    "6. Pilih Kartu Grafis (Laptop 2 VGA)": "6. Choose Graphics Card (Dual-GPU Laptops)",
    "Pindahkan Roblox ke VGA hemat daya (iGPU) agar dGPU tidak penuh.": "Move Roblox to the power-saving GPU (iGPU) so the dGPU isn't overloaded.",
    "Otomatis": "Automatic",
    "Hemat Daya (iGPU)": "Power Saving (iGPU)",
    "Performa Tinggi (dGPU)": "High Performance (dGPU)",
    "Pakai": "Apply",
    "Biasa": "Normal",
    "Ringan": "Light",
    "Hemat": "Saver",
    "Super Kentang": "Potato",
    "Ultimate": "Ultimate",
    "Grafik Asli": "Original Graphics",
    "Grafik Rendah": "Low Graphics",
    "Bisu": "Muted",
    "Tanpa batas": "No limit",
    "Berlaku: Mode Ultimate": "Applied: Ultimate Mode",
    "Diingat dari sesi lalu: Irit, Batas CPU & Bisukan belum aktif (klik Pakai lagi)":
      "Remembered from last session: Saver, CPU Limit & Mute aren't active yet (click Apply again)",
    "Batas FPS tidak terbaca": "FPS limit couldn't be read",
    "Belum ada Roblox jalan": "No Roblox running yet",
    "4 core disisakan": "4 cores reserved",
    "Mode Dingin mati": "Cooling Mode off",
    "Bersih RAM otomatis mati": "Auto RAM cleanup off",
    "Hapus sampah otomatis": "Auto junk cleanup",
    "Terapkan FPS Sekarang?": "Apply FPS Now?",
    "Buka ulang sekarang": "Relaunch now",
    "Nanti saja": "Later",
    "Mode Hemat Diterapkan": "Saver Mode Applied",
    "Mode Ultimate Aktif": "Ultimate Mode On",
    "Batas CPU Roblox": "Roblox CPU Limit",
    "Ruang Cadangan RAM": "Extra RAM Space",
    "Tidak ada sampah yang bisa dihapus sekarang. File yang sedang dipakai Roblox sengaja dilewati.":
      "Nothing to delete right now. Files Roblox is using are skipped on purpose.",
    "Kartu Grafis": "Graphics Card",
    "Mode Dingin": "Cooling Mode",
    "Sisakan Tenaga": "Reserve Power",

    // Jaga AFK
    "Jaga AFK 24 Jam": "24/7 AFK Guard",
    "Tes Anti-Kick": "Test Anti-Kick",
    "Simpan & Nyalakan": "Save & Turn On",
    "Membaca status...": "Reading status...",
    "MASUK LAGI OTOMATIS": "AUTO-REJOIN",
    "GANGGUAN TERPANTAU": "ISSUES DETECTED",
    "ANTI-KICK DIAM": "IDLE ANTI-KICK",
    "JADWAL BERHENTI": "STOP SCHEDULE",
    "Siap": "Ready",
    "1. Masuk Lagi Otomatis Kalau Terputus": "1. Auto-Rejoin When Disconnected",
    "Otomatis masuk lagi kalau keluar / DC": "Automatically rejoin after leaving / DC",
    "Kenali semua gangguan koneksi Roblox, termasuk Roblox yang macet (Not Responding) lebih dari 2 menit.":
      "Detects every Roblox connection issue, including Roblox frozen (Not Responding) for over 2 minutes.",
    "Pindah ke server baru kalau server mati / penuh": "Move to a new server if the server dies / is full",
    "Otomatis cari server aktif lain tanpa perlu atur manual.": "Automatically finds another active server, nothing to set up.",
    "Masuk lagi kalau di-kick game (Kode 267)": "Rejoin when kicked by the game (Code 267)",
    "Sebaiknya matikan kalau takut kena peringatan dari game.": "Better leave it off if you're worried about warnings from the game.",
    "Coba lagi kalau gangguan klien (Kode 268)": "Retry on client errors (Code 268)",
    "Tunggu 90 detik dulu sebelum masuk ulang.": "Waits 90 seconds before rejoining.",
    "Jeda sebelum masuk lagi": "Delay before rejoining",
    "2. Cegah Keluar Karena Diam (Anti-Kick 20 Menit)": "2. Prevent Idle Kicks (20-Minute Anti-Kick)",
    "Gerakkan karakter otomatis + PC Anti-Sleep": "Move the character automatically + keep the PC awake",
    "Setiap berapa menit": "How often (minutes)",
    "Gerakan yang dipakai": "Movement used",
    "Klik Kanan Aman (Disarankan)": "Safe Right Click (Recommended)",
    "Jalan Maju-Mundur (W+S)": "Walk Forward-Back (W+S)",
    "3. Restart Berkala & Berhenti Sesuai Jam": "3. Periodic Restart & Scheduled Stop",
    "Restart bergilir (biar tetap ringan)": "Rolling restart (keeps things light)",
    "Berhenti otomatis sesuai jadwal": "Stop automatically on schedule",
    "Terapkan": "Apply",
    "4. Kabari ke HP Lewat Discord": "4. Phone Alerts via Discord",
    "Link webhook Discord": "Discord webhook link",
    "Di Discord: buat server sendiri, klik kanan channel > Edit Channel > Integrations > Webhooks > New Webhook > Copy Webhook URL, lalu tempel di sini.":
      "In Discord: create your own server, right-click a channel > Edit Channel > Integrations > Webhooks > New Webhook > Copy Webhook URL, then paste it here.",
    "Tampilkan / sembunyikan link": "Show / hide link",
    "Lihat": "Show",
    "Sembunyikan": "Hide",
    "Kirim Tes": "Send Test",
    "Mengirim...": "Sending...",
    "Kirim kabar ke HP": "Send alerts to my phone",
    "Akun gagal masuk lagi, dipakai login di tempat lain, internet lama putus, atau RbxDeck tertutup.":
      "An account fails to rejoin, is logged in elsewhere, the internet is down for a while, or RbxDeck closes.",
    "Kabari juga setiap akun putus & masuk lagi": "Also notify every disconnect & rejoin",
    "Lebih ramai. Kejadian yang berdekatan tetap digabung jadi satu pesan.": "Noisier. Events close together are still merged into one message.",
    "Ringkasan rutin": "Regular summary",
    "Berapa akun yang jalan, berapa kali putus & masuk lagi.": "How many accounts are running, how often they disconnected & rejoined.",
    "Belum diatur.": "Not set up.",
    "Kabar ke HP": "Phone Alerts",
    "Tes notifikasi": "Test notification",
    "5. Lanjut Setelah Laptop Restart": "5. Resume After Laptop Restart",
    "Buka RbxDeck saat Windows menyala & lanjutkan Jaga AFK": "Open RbxDeck when Windows starts & resume AFK Guard",
    "Kalau laptop restart sendiri (Windows Update, listrik padam) saat Jaga AFK jalan, akun-akun tadi dimasukkan lagi satu per satu setelah masuk Windows. Kalau RbxDeck kamu tutup sendiri, tidak dilanjutkan.":
      "If the laptop restarts on its own (Windows Update, power cut) while AFK Guard is running, those accounts rejoin one by one after you're back in Windows. If you closed RbxDeck yourself, nothing is resumed.",
    "Supaya jalan tanpa kamu: Pengaturan Windows > Akun > Opsi masuk > nyalakan":
      "To make it work without you: Windows Settings > Accounts > Sign-in options > turn on",
    "\"Gunakan info masuk saya untuk otomatis menyelesaikan penyiapan perangkat setelah pembaruan\"":
      "\"Use my sign-in info to automatically finish setting up my device after an update\"",
    ". Listrik padam tetap perlu kamu masuk Windows dulu.": ". After a power cut you still need to sign in to Windows yourself.",
    "Lanjut setelah restart": "Resume after restart",
    "Nyala. RbxDeck ikut terbuka saat Windows menyala, hanya kalau ada Jaga AFK yang terputus.":
      "On. RbxDeck opens when Windows starts, only if an AFK Guard session was interrupted.",
    "Mati. RbxDeck tidak dibuka otomatis saat Windows menyala.": "Off. RbxDeck won't open automatically when Windows starts.",
    "Lanjutkan Jaga AFK?": "Resume AFK Guard?",
    "Lanjutkan": "Resume",
    "Tidak": "No",
    "Jaga AFK dilanjutkan": "AFK Guard resumed",
    "Sesi lama tidak bisa dilanjutkan.": "The previous session can't be resumed.",
    "Sudah ada Roblox yang jalan, sesi lama tidak dilanjutkan.": "Roblox is already running, so the previous session isn't resumed.",
    "Statistik per Akun": "Per-Account Statistics",
    "Hari ini": "Today",
    "7 Hari": "7 Days",
    "Kosongkan statistik": "Clear statistics",
    "Kosongkan": "Clear",
    "Kosongkan Statistik": "Clear Statistics",
    "Catatan online, putus & masuk lagi semua akun selama 7 hari terakhir dihapus.":
      "Online time, disconnects & rejoins of all accounts for the last 7 days will be deleted.",
    "Online": "Online",
    "Putus": "Disconnects",
    "Masuk lagi": "Rejoins",
    "Gagal": "Failed",
    "Macet": "Frozen",
    "Log Watchdog": "Watchdog Log",
    "Semua": "All",
    "Error": "Errors",
    "Rejoin": "Rejoins",
    "Log Watchdog siap memantau...": "Watchdog log is ready...",
    "Tidak ada catatan jenis ini di sesi ini.": "No entries of this type in this session.",
    "Jadwal Berhenti": "Stop Schedule",
    "Jadwal berhenti dimatikan.": "Stop schedule turned off.",
    "Belum ada jendela Roblox yang bisa digerakkan.": "No Roblox window to move yet.",
    "Error 277 / 268 / DC": "Error 277 / 268 / DC",
    "Mati. Nyalakan saklar \"Kirim kabar ke HP\" di atas.": "Off. Turn on the \"Send alerts to my phone\" switch above.",

    // Favorit, Log, Panduan
    "Game & Private Server Favorit": "Favorite Games & Private Servers",
    "Sync Semua": "Sync All",
    "Simpan game yang sering kamu mainkan — gambar & nama game otomatis diambil dari Roblox.":
      "Save the games you play often — the game picture & name are fetched from Roblox automatically.",
    "Tempel link game atau link Private Server...": "Paste a game link or Private Server link...",
    "Nama game (kosong = otomatis)": "Game name (empty = automatic)",
    "Pilih": "Select",
    "Belum ada game favorit tersimpan.": "No favorite games saved yet.",
    "Link Kosong": "No Link",
    "Tempel link game atau Place ID terlebih dahulu.": "Paste a game link or Place ID first.",
    "Nama & gambar game diambil dari Roblox di latar.": "The game name & picture are fetched from Roblox in the background.",
    "Nama & gambar semua favorit diambil ulang dari Roblox...": "Re-fetching names & pictures of all favorites from Roblox...",
    "Riwayat Log & Diagnosa Error": "Log History & Error Diagnostics",
    "Salin Log": "Copy Log",
    "Simpan .txt": "Save .txt",
    "Semua aktivitas peluncuran akun, penyebab gagal (cookie expired / 429 / crash), dan status Jaga AFK tercatat di sini.":
      "All account launches, failure causes (expired cookie / 429 / crash) and AFK Guard status are recorded here.",
    "Error Saja": "Errors Only",
    "Peluncuran": "Launches",
    "Belum ada catatan log untuk filter ini.": "No log entries for this filter yet.",
    "Log tersalin ke clipboard!": "Log copied to the clipboard!",
    "Simpan Log": "Save Log",
    "Panduan Cepat & Tombol Pintas": "Quick Guide & Shortcuts",
    "Tombol pintas aktif di mana saja, termasuk saat kamu sedang di dalam game Roblox.": "Shortcuts work anywhere, including while you're inside a Roblox game.",
    "Mode Ultimate & Tidurkan Layar": "Ultimate Mode & Screen Off",
    "Aktifkan di menu Mode Hemat untuk 10 FPS + Grafik Level 1 + Batas CPU 35% + Bisukan Total.":
      "Enable it in the Saver Mode page for 10 FPS + Graphics Level 1 + CPU Limit 35% + Fully Muted.",
    "Tambah akun": "Add accounts",
    "Klik": "Click",
    "+ Akun": "+ Accounts",
    "di kanan atas: login di halaman resmi Roblox, tempel cookie, atau impor banyak cookie sekaligus. Data akun disimpan terenkripsi di laptop ini.":
      "at the top right: log in on the official Roblox page, paste a cookie, or import many cookies at once. Account data is stored encrypted on this laptop.",
    "Pilih game & luncurkan": "Pick a game & launch",
    "Tempel link game di Beranda, centang akun yang mau dibuka, lalu klik": "Paste a game link on Home, tick the accounts to open, then click",
    ". Simpan akun yang sering dibuka bareng sebagai Tim.": ". Save accounts you often open together as a Team.",
    "Tinggal AFK": "Go AFK",
    "Nyalakan Jaga AFK (masuk lagi otomatis + Anti-Kick), pilih Mode Hemat yang pas, lalu klik":
      "Turn on AFK Guard (auto-rejoin + Anti-Kick), choose a suitable Saver Mode, then click",
    "supaya RbxDeck jalan di latar.": "so RbxDeck keeps running in the background.",
    "Auto Klik Multi-Akun": "Multi-Account Auto Click",
    "Nyalakan / matikan klik otomatis bergilir atau turbo tanpa menyentuh mouse.": "Turn rotating or turbo auto-clicking on / off without touching the mouse.",
    "Smart Peek (Zoom Cepat)": "Smart Peek (Quick Zoom)",
    "Arahkan kursor ke kotak Tiny AFK lalu tekan F7 untuk membesarkan ke tengah layar, tekan F7 lagi untuk mengecilkan.":
      "Point the cursor at a Tiny AFK window and press F7 to enlarge it to the center of the screen, press F7 again to shrink it.",
    "Gerak Barengan & Tahan Presisi": "Move Together & Precise Holds",
    "Mainkan 1 akun utama dan semua akun lain meniru tombol & klik koordinat relatif secara presisi.":
      "Play 1 main account and all the others copy its keys & clicks at precise relative positions.",
    "Rekam Macro": "Record Macro",
    "Mulai / hentikan rekaman aksi keyboard & mouse di jendela Roblox untuk diputar ulang. Tidak membuka Developer Console Roblox: F6, F8, F9, F10 dan F12 dipegang RbxDeck selama jendela Roblox aktif.":
      "Start / stop recording keyboard & mouse actions in a Roblox window for playback. It won't open the Roblox Developer Console: RbxDeck holds F6, F8, F9, F10 and F12 while a Roblox window is active.",
    "Putar Macro": "Play Macro",
    "Putar / hentikan rekaman macro ke akun tujuan yang dipilih di panel Macro.": "Play / stop the macro recording on the target accounts chosen in the Macro panel.",
    "Stop Darurat": "Emergency Stop",
    "Langsung menghentikan Auto Klik, Gerak Barengan, rekam & putar macro, termasuk tombol yang sedang ditahan.":
      "Instantly stops Auto Click, Move Together, macro recording & playback, including keys being held.",

    // Update
    "Ada versi baru dengan perbaikan & fitur baru.": "A new version with fixes & new features is available.",
    "Lihat pembaruan": "See update",
    "Update sekarang": "Update now",
    "Memperbarui...": "Updating...",
    "Buka halaman download": "Open download page",
    "Nanti": "Later",
    "Tutup semua Roblox dulu?": "Close all Roblox first?",
    "Tutup Roblox & Update": "Close Roblox & Update",
    "Menutup Roblox...": "Closing Roblox...",
    "Update belum bisa dimulai.": "The update couldn't start yet.",
    "Menyiapkan update...": "Preparing update...",
    "Update gagal": "Update failed",
    "Update selesai": "Update complete",

    // Pesan dari mesin (Python)
    "RbxDeck siap digunakan.": "RbxDeck is ready.",
    "Watchdog AFK aktif di latar belakang.": "AFK watchdog is running in the background.",
    "Jadwal berhenti otomatis dimatikan.": "Automatic stop schedule turned off.",
    "Layar sedang mati: setelah Anti-Kick layar dimatikan lagi.": "The screen was off: it's turned off again after Anti-Kick.",
    "Internet / Roblox belum bisa dihubungi. Masuk ulang ditunda sampai koneksi kembali...": "Can't reach the internet / Roblox. Rejoins are on hold until the connection is back...",
    "Koneksi kembali, melanjutkan masuk ulang.": "Connection is back, continuing rejoins.",
    "Waktu jadwal berhenti tercapai. Menutup semua jendela Roblox...": "Scheduled stop time reached. Closing all Roblox windows...",
    "Multi-Instance aktif (dipegang penjaga kunci RbxDeck).": "Multi-instance is on (held by the RbxDeck lock keeper).",
    "Multi-Instance sudah aktif.": "Multi-instance is already on.",
    "Format cookie tidak valid (harus diawali _|WARNING:).": "Invalid cookie format (must start with _|WARNING:).",
    "Cookie expired / tidak valid": "Cookie expired / invalid",
    "Rate limit Roblox (429), coba naikkan jeda detik": "Roblox rate limit (429), try a longer delay",
    "File RobloxPlayerBeta.exe tidak ditemukan di PC.": "RobloxPlayerBeta.exe was not found on this PC.",
    "Antrean dibatalkan.": "Queue cancelled.",
    "Pilih Akun Dulu": "Select Accounts First",
    "Centang minimal 1 akun terlebih dahulu.": "Tick at least 1 account first.",
    "Target Tidak Valid": "Invalid Target",
    "Masukkan Place ID atau Link Private Server terlebih dahulu.": "Enter a Place ID or Private Server link first.",
    "Roblox sedang update": "Roblox is updating",
    "Akun belum masuk game": "Account hasn't joined a game",
    "Sesi Jaga AFK sebelumnya tidak dilanjutkan.": "The previous AFK Guard session was not resumed.",
    "RbxDeck belum siap.": "RbxDeck isn't ready yet.",

    // Tambahan dari pengecekan tampilan
    "BIASA": "NORMAL", "RINGAN": "LIGHT", "HEMAT": "SAVER", "KENTANG": "POTATO",
    "Baru": "just started",
    "Prioritas rendah + hemat daya": "Low priority + power saving",
    "Kecepatan penuh; akun ini jadi ★ Akun Utama": "Full speed; this account becomes ★ Main Account",
    "Besarkan": "Enlarge",
    "Kecil AFK": "Small AFK",
    "Ganti Nama": "Rename",
    "Hapus dari Favorit": "Remove from Favorites",
    "T O M B O L P I N T A S": "S H O R T C U T S",
    "tanpa batas": "no limit",
    "Mode Dingin aktif": "Cooling Mode on",
    "belum ada akun Irit": "no Saver accounts yet",
  };

  // ---------- Pola: teks berisi angka / nama ----------
  const P = [
    [/^\[(\d+)\/(\d+)\] (.+)$/, (m, a, b, r) => `[${a}/${b}] ${T(r)}`],
    [/^\[(\d\d:\d\d:\d\d)\] (.+)$/, (m, t, r) => `[${t}] ${T(r)}`],
    [/^\[REJOIN OK\] (.+)$/, (m, r) => `[REJOIN OK] ${T(r)}`],
    [/^\[REJOIN GAGAL\] (.+)$/, (m, r) => `[REJOIN FAILED] ${T(r)}`],
    [/^(\d+) terdeteksi$/, "$1 detected"],
    [/^(\d+) baris$/, "$1 lines"],
    [/^(\d+) akun$/, "$1 accounts"],
    [/^Total (\d+) akun$/, "Total $1 accounts"],
    [/^(\d+) kejadian$/, "$1 events"],
    [/^(\d+) masuk ulang$/, "$1 rejoins"],
    [/^(\d+) masuk ulang · (\d+) gagal$/, "$1 rejoins · $2 failed"],
    [/^(\d+) gerakan$/, "$1 moves"],
    [/^(\d+) gerakan · terakhir (.+)$/, "$1 moves · last $2"],
    [/^(\d+) restart berkala$/, "$1 periodic restarts"],
    [/^DC \/ error · (\d+)x Roblox macet$/, "DC / error · $1x Roblox frozen"],
    [/^· (\d+) catatan terakhir sesi ini$/, "· last $1 entries this session"],
    [/^(\d+) catatan · (\d+) error$/, "$1 entries · $2 errors"],
    [/^Semua akun berhenti dijaga pukul (.+)\.$/, "All accounts stop being guarded at $1."],
    [/^Jaga AFK berhenti otomatis pukul (.+)\.$/, "AFK Guard stops automatically at $1."],
    [/^Jaga AFK (aktif|mati)$/, (m, s) => `AFK Guard ${s === "aktif" ? "on" : "off"}`],
    [/^([\d.,]+)% per akun Irit$/, "$1% per Saver account"],
    [/^· nyalakan dengan tombol Simpan & Nyalakan, atau saklar di bawah$/, "· turn it on with Save & Turn On, or the switches below"],
    [/^· (.+)$/, (m, r) => { const x = afkParts(r); return x === null ? null : "· " + x; }],
    [/^Aktif(?: · pesan terakhir terkirim (.+?))?(?: · (\d+) kabar menunggu dikirim)?$/, (m, t, n) =>
      "On" + (t ? ` · last message sent ${t}` : "") + (n ? ` · ${n} alerts waiting to send` : "")],
    [/^Gerakan Anti-Kick dikirim ke (\d+) akun\.$/, "Anti-Kick move sent to $1 accounts."],
    [/^(.+) Kabar ke HP sekarang menyala\.$/, (m, r) => `${T(r)} Phone alerts are now on.`],
    [/^Tiap (\d+) Jam$/, "Every $1 Hours"],
    [/^(\d+) Jam$/, "$1 Hours"],
    [/^(\d+) min$/, "$1 min"],
    [/^(\d+) \/ wave$/, "$1 / wave"],
    [/^Max (\d+)%$/, "Max $1%"],
    [/^(.+?): online (.+) · (\d+)x putus · (\d+)x masuk lagi$/, "$1: online $2 · $3x disconnects · $4x rejoins"],
    [/^Belum ada catatan( hari ini)?\. Statistik terisi sendiri selama akun dibuka lewat RbxDeck\.$/, (m, t) =>
      `No entries${t ? " today" : ""} yet. Statistics fill in by themselves while accounts are opened through RbxDeck.`],
    [/^(\d+)j (\d+)m$/, "$1h $2m"],
    [/^(\d+)j$/, "$1h"],
    // beranda & akun
    [/^Selamat (pagi|siang|sore|malam), siap gas\?$/, (m, w) => ({ pagi: "Good morning", siang: "Good afternoon", sore: "Good afternoon", malam: "Good evening" }[w]) + ", ready to go?"],
    [/^Client Roblox: (.+)$/, "Roblox client: $1"],
    [/^Game terdeteksi: (.+)$/, "Game detected: $1"],
    [/^(.+) · Max (\d+)$/, "$1 · Max $2"],
    [/^([\d.,]+) main$/, "$1 playing"],
    [/^Mencari server \((.+)\)\.\.\.$/, (m, p) => `Searching for a server (${T(p)})...`],
    [/^Server ditemukan: (\d+)\/(\d+) pemain \(Ping (\d+) ms\)$/, "Server found: $1/$2 players (Ping $3 ms)"],
    [/^Private Server dipilih: (.+) \(Owner: (.+)\)$/, "Private Server selected: $1 (Owner: $2)"],
    [/^Nama game favorit \(kosongkan = (.+)\)$/, (m, d) => `Favorite game name (leave empty = ${d === "otomatis" ? "automatic" : d})`],
    [/^(.+) ditambahkan ke Favorit\.$/, "$1 added to Favorites."],
    [/^▶ (.+) \((\d+) akun\)$/, "▶ $1 ($2 accounts)"],
    [/^Nama Tim untuk (\d+) akun tercentang$/, "Team name for $1 ticked accounts"],
    [/^Tim '(.+)' tidak punya akun lagi \(akunnya sudah dihapus\)\. Hapus tim ini atau buat ulang\.$/, "Team '$1' has no accounts left (they were deleted). Delete this team or create it again."],
    [/^Alt (\d+)$/, "Alt $1"],
    [/^Menyiapkan antrean (\d+) akun\.\.\.$/, "Preparing a queue of $1 accounts..."],
    [/^Hapus @(.+) dari RbxDeck\? Cookie login yang tersimpan ikut terhapus, jadi untuk memakainya lagi akun harus ditambahkan ulang\.$/,
      "Remove @$1 from RbxDeck? Its saved login cookie is deleted too, so the account must be added again to use it."],
    [/^Memverifikasi akun (\d+)\/(\d+)\.\.\.$/, "Verifying account $1/$2..."],
    [/^Selesai: (\d+) berhasil ditambahkan, (\d+) gagal\.$/, "Done: $1 added, $2 failed."],
    [/^Berhasil menyimpan @(.+) \(ID: (\d+)\)\.$/, "Saved @$1 (ID: $2)."],
    [/^Cookie kedaluwarsa atau ditolak Roblox \(HTTP (\d+)\)\.$/, "Cookie expired or rejected by Roblox (HTTP $1)."],
    [/^(\d+) proses Roblox dirapikan, hemat sekitar ([\d.,]+) MB\.$/, "$1 Roblox processes tidied, saving about $2 MB."],
    [/^Edit @(.+)$/, "Edit @$1"],
    [/^File: (.+)$/, "File: $1"],
    [/^(.+) Simpan file-nya di flashdisk \/ Google Drive\.$/, (m, r) => `${T(r)} Keep the file on a USB drive / Google Drive.`],
    [/^(\d+) akun, (\d+) favorit & (\d+) tim dicadangkan\.(.*)$/, (m, a, f, t, rest) =>
      `${a} accounts, ${f} favorites & ${t} teams backed up.` + (rest ? rest.replace(/ Dilewati \(cookie tidak bisa dibuka\): (.+)\./, " Skipped (cookie can't be opened): $1.") : "")],
    [/^((?:\d+ akun (?:baru|diperbarui|sudah ada)|\d+ favorit|\d+ tim)(?:, (?:\d+ akun (?:baru|diperbarui|sudah ada)|\d+ favorit|\d+ tim))*)\.$/, (m, r) =>
      r.replace(/(\d+) akun baru/, "$1 new accounts").replace(/(\d+) akun diperbarui/, "$1 accounts updated")
        .replace(/(\d+) akun sudah ada/, "$1 accounts already here").replace(/(\d+) favorit/, "$1 favorites").replace(/(\d+) tim/, "$1 teams") + "."],
    [/^Cookie (.+) sudah kedaluwarsa\. Tambahkan lagi akun itu lewat login\.$/, "The cookie of $1 has expired. Add that account again by logging in."],
    // update
    [/^Update (.+) tersedia$/, "Update $1 available"],
    [/^RbxDeck (.+) sudah ada$/, "RbxDeck $1 is out"],
    [/^Kamu memakai versi (.+)\. Yang baru:$/, (m, v) => `You're on version ${v === "lama" ? "old" : v}. What's new:`],
    [/^Ada (\d+) Roblox yang masih jalan\. Supaya update bisa dipasang, semua Roblox ditutup dan Jaga AFK dimatikan\. Setelah RbxDeck terbuka lagi, akun bisa langsung dibuka kembali\.$/,
      "$1 Roblox windows are still running. To install the update, all Roblox is closed and AFK Guard is turned off. Once RbxDeck reopens, you can launch the accounts again right away."],
    [/^(.+) Kamu juga bisa update lewat halaman download\.$/, (m, r) => `${T(r)} You can also update from the download page.`],
    // lanjut setelah restart
    [/^RbxDeck tertutup tanpa tombol Keluar \((.+)\) saat sedang menjaga (\d+) akun: (.+)\. Masukkan lagi akun-akun itu ke game yang sama, satu per satu\?$/,
      (m, ago, n, names) => `RbxDeck closed without the Quit button (${agoEn(ago)}) while guarding ${n} accounts: ${names.replace(/ dan (\d+) lainnya$/, " and $1 more")}. Rejoin those accounts to the same game, one by one?`],
    [/^(\d+) akun dimasukkan lagi satu per satu\.$/, "$1 accounts are rejoining one by one."],
    [/^(Laptop sempat mati \/ restart|RbxDeck sempat tertutup)(?: \((\d+) menit lalu\))?\. (\d+) akun dimasukkan lagi satu per satu\.$/,
      (m, why, mins, n) => `${why.startsWith("Laptop") ? "The laptop shut down / restarted" : "RbxDeck was closed"}${mins ? ` (${mins} minutes ago)` : ""}. ${n} accounts are rejoining one by one.`],
    // layar aktif & macro
    [/^RAM ([\d.,]+) MB · Aktif (.+?) · PID (\d+)( · diperkecil)?$/, (m, r, up, pid, min) => `RAM ${r} MB · Up ${T(up)} · PID ${pid}${min ? " · minimized" : ""}`],
    [/^RAM (.+) dirapikan\.$/, "RAM of $1 tidied."],
    [/^Tutup semua (\d+) jendela Roblox yang sedang berjalan\?$/, "Close all $1 running Roblox windows?"],
    [/^Hapus rekaman "(.+)"\? File-nya dihapus permanen\.$/, "Delete recording \"$1\"? The file is deleted permanently."],
    [/^(\d+) aksi · "(.+)"\. Salah rekam\? Hapus saja\.$/, "$1 actions · \"$2\". Recorded by mistake? Just delete it."],
    [/^Jendela diperkecil ke taskbar\.$/, "Window minimized to the taskbar."],
    [/^Klik untuk munculkan\.$/, "Click to restore."],
    // mode hemat
    [/^Terpakai (\d+)%$/, "$1% used"],
    [/^(\d+) akun jalan · bersih terakhir (.+)$/, (m, n, t) => `${n} accounts running · last cleanup ${t === "Siap" ? "—" : t}`],
    [/^Batas CPU (\d+)% · ON$/, "CPU Limit $1% · ON"],
    [/^Berlaku: (.+) \((\d+) FPS\)$/, (m, n, f) => `Applied: ${T(n)} (${f} FPS)`],
    [/^Batas FPS (\d+) ✓$/, "FPS limit $1 ✓"],
    [/^Batas FPS (\d+) \(profil minta (\d+)\)$/, "FPS limit $1 (profile wants $2)"],
    [/^Irit (\d+)\/(\d+) akun(.*)$/, (m, a, b, rest) => `Saver ${a}/${b} accounts` + rest
      .replace(" — akun baru diatur ±15 detik setelah terbuka", " — new accounts are set ±15 s after opening")
      .replace(/ \(\+(\d+) Akun Utama tetap Normal\)/, " (+$1 Main Account kept Normal)")],
    [/^Bisu (\d+) akun( \(Akun Utama bersuara\))?$/, (m, n, s) => `Muted ${n} accounts${s ? " (Main Account has sound)" : ""}`],
    [/^Batas CPU (\d+)% di (\d+) akun$/, "CPU limit $1% on $2 accounts"],
    [/^Mode Dingin maks (\d+)%$/, "Cooling Mode max $1%"],
    [/^Bersih RAM otomatis \(RAM ≥ (\d+)%\)$/, "Auto RAM cleanup (RAM ≥ $1%)"],
    [/^Sampah Roblox saat ini: (.+) MB \((.+) file(?: \+ (\d+) folder versi lama)?\)$/, (m, mb, f, v) => `Roblox junk right now: ${mb} MB (${f} files${v ? ` + ${v} old version folders` : ""})`],
    [/^(\S+) ([\d.,]+) GB kosong$/, "$1 $2 GB free"],
    [/^Ruang cadangan saat ini ([\d.,]+) GB\. Bisa diperluas 1 klik ke Drive (\S+) \(16–32 GB\) biar lancar 20\+ akun\.$/,
      "Current extra space is $1 GB. Expand it with 1 click to drive $2 (16–32 GB) to run 20+ accounts smoothly."],
    [/^Perluas ke Drive (\S+) \(16–32 GB\) — 1 Klik$/, "Expand to drive $1 (16–32 GB) — 1 Click"],
    [/^Sekarang: (.+)\.$/, (m, g) => `Now: ${T(g)}.`],
    [/^Buka ulang (\d+) akun yang sedang jalan sekarang\? \((.+); bergiliran, otomatis masuk ke game yang sama\)$/,
      "Relaunch the $1 running accounts now? ($2; one by one, automatically rejoining the same game)"],
    [/^Membuka ulang (\d+) akun bergiliran\.\.\.$/, "Relaunching $1 accounts one by one..."],
    [/^Berhasil membersihkan ([\d.,]+) sampah \(([\d.,]+) MB\)\.$/, "Cleaned $1 junk files ($2 MB)."],
    [/^(\d+) FPS · (Grafik Asli|Grafik Rendah)(.*)$/, (m, f, g, rest) => `${f} FPS · ${T(g)}` + rest.replace("Batas CPU 35%", "CPU Limit 35%").replace("Bisu", "Muted")],
    [/^(\d)\. (Biasa|Ringan|Hemat|Super Kentang)$/, (m, n, k) => `${n}. ${T(k)}`],
    [/^([\d.,]+) \/ ([\d.,]+) GB$/, "$1 / $2 GB"],
    // log
    [/^Riwayat log berhasil disimpan ke:\n?(.+)$/, "Log history saved to:\n$1"],
    [/^@(\S+) putus \((.+)\)\. Masuk ulang dalam (\d+) detik\.\.\.$/, (m, u, r, s) => `@${u} disconnected (${reasonEn(r)}). Rejoining in ${s} seconds...`],
    [/^@(\S+) diluncurkan \(PID: (\d+)\)\.$/, "@$1 launched (PID: $2)."],
    [/^@(\S+) dimasukkan lagi ke game\.$/, "@$1 rejoined the game."],
    [/^@(\S+) langsung tertutup setelah dibuka \(Exit code: (.+)\)\.$/, "@$1 closed right after opening (Exit code: $2)."],
    [/^@(\S+) sudah berjalan \((?:PID (\d+)|sedang dalam proses dibuka)\)\.$/, (m, u, pid) => `@${u} is already running (${pid ? "PID " + pid : "currently opening"}).`],
    [/^@(\S+): Cookie expired \/ tidak valid$/, "@$1: Cookie expired / invalid"],
    [/^@(\S+) perlu login ulang \(cookie kedaluwarsa\)\. (.+)$/, (m, u, r) => `@${u} needs to log in again (cookie expired). ` +
      (r.startsWith("Berhenti") ? "No longer guarded." : "It keeps running while still in the game.")],
    [/^@(\S+) dipakai login di perangkat lain \(Kode 273\) — tidak dimasukkan ulang\.$/, "@$1 was logged in on another device (Code 273) — not rejoined."],
    [/^@(\S+) kena Kick \(Kode 267\) — dilewati\.$/, "@$1 was kicked (Code 267) — skipped."],
    [/^@(\S+) kena Kode 268 — dilewati\.$/, "@$1 got Code 268 — skipped."],
    [/^@(\S+) server penuh\/tutup, dialihkan ke server publik\.$/, "@$1 server full/closed, moved to a public server."],
    [/^@(\S+) diarahkan ke (server lain|server publik baru) \(server lama bermasalah\)\.$/, (m, u, w) => `@${u} sent to ${w === "server lain" ? "another server" : "a new public server"} (the old server had problems).`],
    [/^@(\S+) melewati batas (\d+)x rejoin\/jam\. Auto-Rejoin untuk akun ini dihentikan \(buka manual jika perlu\)\.$/, "@$1 passed the limit of $2 rejoins/hour. Auto-rejoin stopped for this account (open it manually if needed)."],
    [/^Anti-Kick dijalankan pada (\d+) akun \((.+)\)\.$/, "Anti-Kick ran on $1 accounts ($2)."],
    [/^Anti-Kick melewati (\d+) jendela yang di-minimize \(pakai 'Kecil AFK', jangan minimize\)\.$/, "Anti-Kick skipped $1 minimized windows (use 'Small AFK', don't minimize)."],
    [/^Jadwal berhenti diatur pada (.+)\.$/, "Stop schedule set for $1."],
    [/^Auto-bersih (\d+) sampah Roblox \((.+) MB\)\.$/, "Auto-cleaned $1 Roblox junk files ($2 MB)."],
    [/^Melanjutkan sesi sebelumnya: (\d+) akun dimasukkan lagi satu per satu \((.+)\)\.$/, "Resuming the previous session: $1 accounts rejoining one by one ($2)."],
    [/^Memulai antrean (\d+) akun \(mode: (.+), jeda: (.+)s, client: (.+)\)\.\.\.$/, "Starting a queue of $1 accounts (mode: $2, delay: $3s, client: $4)..."],
    [/^Gelombang selesai, mengoptimalkan RAM & layar \((\d+)s\)\.\.\.$/, "Wave done, optimizing RAM & windows ($1s)..."],
    [/^Gagal mendapatkan Auth Ticket \(HTTP (\d+)\)$/, "Couldn't get an auth ticket (HTTP $1)"],
    [/^Cadangan akun: (.+)$/, (m, r) => `Account backup: ${T(r)}`],
    [/^Pulihkan cadangan akun: (.+)$/, (m, r) => `Account backup restored: ${T(r)}`],
  ];

  const REASONS = {
    "koneksi ke server terputus": "lost connection to the server", "macet saat masuk server": "stuck while joining",
    "dikeluarkan karena diam terlalu lama": "kicked for being idle too long", "kode 279, server tidak merespons": "code 279, server not responding",
    "kode 277, koneksi terputus": "code 277, connection lost", "kode 769, gagal menyambung ulang": "code 769, reconnect failed",
    "server ditutup": "server shut down", "server penuh": "server full", "Roblox macet (Not Responding)": "Roblox frozen (Not Responding)",
    "Proses Tertutup": "process closed", "Restart Bergilir": "rolling restart",
  };
  const reasonEn = r => REASONS[r] || r.replace(/^kode (\d+)$/, "code $1");
  const agoEn = a => a === "barusan" ? "just now" : a.replace(/^(\d+) jam lalu$/, "$1 hours ago").replace(/^(\d+) menit lalu$/, "$1 minutes ago");
  function afkParts(r) {
    // "· masuk lagi otomatis + Anti-Kick tiap 8 menit · berhenti otomatis 23:00"
    let ok = false;
    const out = r.replace(/masuk lagi otomatis/g, () => { ok = true; return "auto-rejoin"; })
      .replace(/Anti-Kick tiap (\d+) menit/g, (m, n) => { ok = true; return `Anti-Kick every ${n} min`; })
      .replace(/berhenti otomatis (\S+)/g, (m, t) => { ok = true; return `stops automatically at ${t}`; });
    return ok ? out : null;
  }

  // ---------- Mesin ----------
  let lang = "id";
  const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "CODE"]);
  const ATTRS = ["placeholder", "title", "aria-label"];

  function T(s) {
    const r = lookup(s);
    return r == null ? s : r;
  }
  function lookup(s) {
    const k = s.replace(/\s+/g, " ").trim();
    if (!k || !/[A-Za-z]/.test(k)) return null;
    if (Object.prototype.hasOwnProperty.call(D, k)) return D[k];
    for (const [re, rep] of P) {
      const m = k.match(re);
      if (!m) continue;
      const out = typeof rep === "function" ? rep(...m) : k.replace(re, rep);
      if (out != null) return out;
    }
    return null;
  }
  function trText(node) {
    const p = node.parentNode;
    if (!p || SKIP.has(p.nodeName) || p.closest?.("[data-noi18n]")) return;
    const cur = node.data;
    const r = lookup(cur);
    if (r == null) return;
    const lead = cur.match(/^\s*/)[0], trail = cur.match(/\s*$/)[0];
    const next = lead + r + trail;
    if (next !== cur) node.data = next;
  }
  function trEl(el) {
    if (el.closest?.("[data-noi18n]")) return;
    for (const a of ATTRS) {
      const v = el.getAttribute?.(a);
      if (v) { const r = lookup(v); if (r != null && r !== v) el.setAttribute(a, r); }
    }
    if (el.nodeName === "OPTION" && !el.hasAttribute("value")) el.setAttribute("value", el.textContent);
  }
  function walk(root) {
    if (root.nodeType === 3) { trText(root); return; }
    if (root.nodeType !== 1 || SKIP.has(root.nodeName)) return;
    trEl(root);
    root.querySelectorAll("option:not([value])").forEach(o => o.setAttribute("value", o.textContent));
    root.querySelectorAll("[placeholder],[title],[aria-label]").forEach(trEl);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) trText(n);
  }
  let obs = null;
  function start() {
    walk(document.body);
    document.title = T(document.title);
    obs = new MutationObserver(list => {
      for (const m of list) {
        if (m.type === "characterData") trText(m.target);
        else if (m.type === "attributes") trEl(m.target);
        else m.addedNodes.forEach(walk);
      }
    });
    obs.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  }

  async function init() {
    try { lang = (await window.pywebview.api.get_lang()) || "id"; } catch (e) { lang = "id"; }
    document.documentElement.lang = lang;
    document.documentElement.dataset.lang = lang;
    if (lang === "en") start();
    const btn = document.getElementById("langBtn");
    if (btn) {
      btn.textContent = lang === "en" ? "ID" : "EN";
      btn.title = lang === "en" ? "Bahasa Indonesia" : "Switch to English";
      btn.onclick = async () => {
        const next = lang === "en" ? "id" : "en";
        try { await window.pywebview.api.set_lang(next); } catch (e) { return; }
        location.reload();
      };
    }
  }
  window.addEventListener("pywebviewready", init);

  return { T: s => (lang === "en" ? T(s) : s), get lang() { return lang; }, lookup };
})();
