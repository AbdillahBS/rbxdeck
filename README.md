# RbxDeck — Multi-Roblox Controller & AFK Suite

Aplikasi desktop Windows untuk menjalankan **beberapa akun Roblox sekaligus** di satu PC,
mengatur semua jendelanya, menghemat beban laptop, dan menjaganya tetap di dalam game saat AFK.

**Download:** https://rbxdeck.vercel.app · Windows 10/11

![Beranda](docs/beranda.png)

> [!WARNING]
> Proyek ini **tidak berafiliasi dengan Roblox Corporation**. Menjalankan banyak akun sekaligus,
> auto klik, macro, dan anti-kick bisa dianggap melanggar Ketentuan Layanan Roblox atau aturan
> game tertentu, dan akun bisa terkena sanksi. Gunakan dengan risiko sendiri.

## Daftar isi

- [Fitur](#fitur)
- [Download dan pasang (pengguna)](#download-dan-pasang-pengguna)
- [Cara pakai singkat](#cara-pakai-singkat)
- [Jaga AFK](#jaga-afk)
- [Cadangan akun (pindah laptop)](#cadangan-akun-pindah-laptop)
- [Tombol pintas, auto klik dan macro](#tombol-pintas)
- [Pembaruan aplikasi](#pembaruan-aplikasi)
- [Menjalankan dari kode sumber](#menjalankan-dari-kode-sumber)
- [Membuat exe](#membuat-exe)
- [Struktur file](#struktur-file)
- [Keamanan data](#keamanan-data)
- [Keterbatasan](#keterbatasan)
- [Kontak](#kontak)

## Fitur

- **Multi akun**: login lewat halaman resmi Roblox atau tempel cookie, buat Tim Akun, buka banyak akun
  dengan 1 klik langsung ke game, private server, server pilihan, atau mengikuti teman.
- **Layar Aktif**: ubah ukuran dan susun jendela (grid, kiri-kanan, atas-bawah), pratinjau seperti CCTV,
  ganti judul jendela, Smart Peek.
- **Mode Hemat**: batas FPS, grafik rendah, batas CPU per akun, bersihkan RAM, bisukan suara
  (Akun Utama tetap bersuara), mode dingin.
- **Jaga AFK**: anti-kick idle, masuk ulang otomatis saat terputus, gagal masuk server atau Roblox macet,
  restart berkala.
- **Kabar ke HP**: pesan ke Discord kalau ada akun yang perlu dicek, plus ringkasan rutin.
- **Lanjut setelah restart**: laptop restart sendiri saat AFK? RbxDeck terbuka lagi dan memasukkan akun-akun tadi.
- **Statistik per akun**: lama online, putus, masuk lagi dan macet per hari (7 hari).
- **Cadangan akun**: pindahkan akun, catatan, favorit dan tim ke laptop lain lewat 1 file berkata sandi.
- **Bahasa Indonesia / English**: tombol EN / ID di pojok kiri bawah.
- **Otomasi**: auto klik, gerak barengan, sentil berkala (akun lain digilir tiap sekian detik),
  rekam dan putar macro.
- **Update sekali klik**: aplikasi memberi tahu kalau ada versi baru, lalu bisa memasangnya sendiri.

![Mode Hemat](docs/mode-hemat.png)

## Download dan pasang (pengguna)

1. Download `RbxDeck-Windows.zip` dari https://rbxdeck.vercel.app.
2. Ekstrak ke folder mana saja (misalnya `D:\RbxDeck`), lalu buka `RbxDeck.exe`.
3. Kalau muncul peringatan Windows SmartScreen, klik **More info → Run anyway**
   (exe belum ditandatangani sertifikat berbayar).

Kebutuhan: Windows 10 atau 11, Roblox Player sudah terpasang, dan Microsoft Edge WebView2 Runtime
(biasanya sudah ada di Windows).

Simpan **seluruh folder**, bukan exe-nya saja: akun, setelan, log dan macro disimpan di samping exe.

## Cara pakai singkat

1. Tambah akun lewat **+ Akun** (login resmi atau tempel cookie).
2. Tempel link game atau private server di Beranda.
3. Centang akun lalu klik **Mulai Tercentang**.
4. Atur jendela di **Layar Aktif**, hemat beban di **Mode Hemat**, nyalakan **Jaga AFK**.

Panduan lengkap bergambar ada di [docs/RbxDeck-Panduan.pdf](docs/RbxDeck-Panduan.pdf) dan di menu
**Panduan 1-2-3** di dalam aplikasi.

## Jaga AFK

Saat Jaga AFK menyala, RbxDeck membaca log Roblox setiap akun (`%LOCALAPPDATA%\Roblox\logs`) dan bertindak sendiri:

| Kejadian | Yang dilakukan RbxDeck |
|---|---|
| Diam terlalu lama (kick idle 20 menit) | Mengirim gerakan kecil berkala supaya tidak dikeluarkan |
| Terputus dari server (layar "Disconnected", kode 277, 769, dan lainnya) | Menutup Roblox yang macet lalu memasukkan akun lagi |
| Gagal masuk server (layar "Connection Failed", kode 279) atau macet saat masuk | Sama, dan server yang bermasalah dicatat |
| Server game mati | Akun diarahkan ke server publik lain yang masih muat. Akun yang putus bersamaan dikirim ke server yang sama |
| Internet putus | Menunggu sampai koneksi kembali tanpa menghabiskan jatah percobaan |
| Gagal berulang | Jeda makin panjang: 35 → 70 → 140 → 280 detik (paling lama 5 menit) |
| Akun dibuka di perangkat lain (kode 273) | Tidak dimasukkan ulang, supaya tidak saling tendang |
| Cookie akun kedaluwarsa | Akun ditandai **Perlu login ulang**, tidak dicoba masuk terus-terusan, dan dikabarkan ke HP. Cookie akun yang dijaga dicek tiap 6 jam |
| Jendela Roblox tertutup | Dibuka lagi ke game yang sama |
| Roblox macet ("Not Responding") lebih dari 2 menit | Ditutup lalu dimasukkan lagi |
| Layar laptop sudah mati | Anti-Kick tetap jalan; layar hanya menyala sekejap lalu dimatikan lagi |

Akun yang masuk lewat private server tetap dikembalikan ke private server yang sama. Semua kejadian tercatat
di menu **Riwayat Log**.

### Kabar ke HP lewat Discord

1. Di Discord, buat server sendiri (atau pakai server pribadi), klik kanan sebuah channel, lalu
   **Edit Channel → Integrations → Webhooks → New Webhook → Copy Webhook URL**.
2. Di RbxDeck buka **Jaga AFK → 4. Kabari ke HP Lewat Discord**, tempel link-nya, lalu klik **Kirim Tes**.
   Kalau pesan tes masuk, kabar ke HP langsung menyala.
3. Pasang aplikasi Discord di HP dan nyalakan notifikasi channel tersebut.

Yang dikirim: akun gagal dimasukkan ulang, akun berhenti dijaga (batas masuk ulang, kode 273/267/268),
internet putus lebih dari 2 menit, jadwal berhenti tercapai, dan RbxDeck ditutup saat masih menjaga akun.
Opsional: setiap akun putus & masuk lagi, dan ringkasan tiap 1/3/6 jam. Kejadian yang berdekatan digabung
jadi satu pesan, dan pesan yang tertunda karena internet putus dikirim setelah koneksi kembali.

Link webhook disimpan di `rbxdeck_notif.json` di samping aplikasi. Siapa pun yang punya link itu bisa
mengirim pesan ke channel kamu, jadi jangan dibagikan. Kalau bocor, hapus webhook-nya di Discord dan buat baru.

### Lanjut setelah laptop restart

Nyalakan **Jaga AFK → 5. Lanjut Setelah Laptop Restart**. RbxDeck lalu didaftarkan ke startup Windows
(`HKCU\...\Run`, tanpa hak admin) dan mencatat akun yang sedang dijaga ke `rbxdeck_session.json` tiap menit.

- Laptop restart / mati sendiri saat Jaga AFK jalan: setelah masuk Windows, RbxDeck terbuka sendiri, menunggu
  internet, lalu memasukkan akun-akun tadi ke game yang sama satu per satu (jarak 20 detik), menyalakan Jaga AFK
  dengan setelan yang sama, dan mengabari ke HP.
- RbxDeck ditutup lewat tombol Keluar / X / tray: dianggap selesai, tidak dilanjutkan.
- Tidak ada yang perlu dilanjutkan: RbxDeck yang dibuka Windows langsung menutup diri tanpa tampil.
- Sesi yang lebih tua dari 12 jam, atau kalau Roblox sudah jalan, tidak dilanjutkan.
- Dibuka manual setelah tertutup paksa: RbxDeck bertanya dulu mau melanjutkan atau tidak.

Supaya jalan tanpa kamu setelah Windows Update, nyalakan *Pengaturan → Akun → Opsi masuk → Gunakan info masuk saya
untuk otomatis menyelesaikan penyiapan perangkat setelah pembaruan*. Setelah listrik padam, kamu tetap perlu masuk
Windows sendiri.

### Statistik per akun

Kartu **Statistik per Akun** di halaman Jaga AFK menghitung lama online, berapa kali putus, berhasil masuk lagi,
gagal masuk lagi dan Roblox macet, untuk hari ini atau 7 hari terakhir (disimpan di `rbxdeck_stats.json`).

## Cadangan akun (pindah laptop)

Cookie di `accounts.json` terkunci ke akun Windows yang sekarang, jadi menyalin file itu ke laptop lain tidak
berguna. Pakai tombol **Cadangan** di daftar akun:

1. **Simpan cadangan**: isi kata sandi (minimal 6 karakter), pilih tempat simpan. Hasilnya satu file `.rbxdeck`
   berisi semua akun, catatan, label, Akun Utama, favorit dan tim, dikunci dengan kata sandi itu
   (scrypt + AES-256-GCM).
2. Di laptop baru: buka RbxDeck → **Cadangan → Pulihkan dari file**, pilih file-nya, masukkan kata sandi.

Akun yang sudah ada dan masih bisa dipakai tidak ditimpa; akun yang cookie-nya rusak atau perlu login ulang
diganti dari cadangan. Cookie dari cadangan langsung dicek ke Roblox, dan yang sudah kedaluwarsa ditandai
**Perlu login ulang**. Siapa pun yang punya file ini **dan** tahu kata sandinya bisa memakai akunmu: simpan baik-baik.

<a id="tombol-pintas"></a>
## Tombol pintas, auto klik dan macro

| Tombol | Fungsi |
|---|---|
| F6 | Auto klik |
| F7 | Smart Peek (perbesar/kecilkan jendela di bawah kursor) |
| F8 | Gerak barengan |
| F9 | Rekam macro |
| F10 | Putar macro |
| F12 | Stop darurat |

Selama jendela Roblox aktif, F6, F8, F9, F10 dan F12 dipegang RbxDeck dan tidak diteruskan ke game, jadi F9 tidak
membuka Developer Console Roblox dan F10 tidak mengubah grafik. Tombol tambahan seperti Ctrl atau Shift sengaja tidak
dipakai karena di banyak game itu tombol aksi (misalnya LCtrl = Lock, LShift = Dash). Console Roblox
masih bisa dibuka lewat chat dengan `/console`. Menahan tombol F hanya memicu satu kali.

Roblox hanya menerima klik dan tombol di jendela yang sedang aktif. Input yang dikirim ke jendela di belakang
(PostMessage) diabaikan; cara lain butuh menyuntik kode ke Roblox dan berisiko kena ban. Jadi untuk akun lain
RbxDeck **mampir sekilas**: jendelanya diaktifkan beberapa milidetik, aksinya dikirim, lalu kembali ke jendela kamu.

- **Auto klik (F6)**: akun yang sedang kamu pakai diklik di posisi kursor tanpa memindahkan mouse. Akun lain
  dikunjungi paling cepat tiap 1 detik, dan kunjungan ditunda selama kamu sedang menggerakkan mouse.
- **Gerak barengan (F8)**: tombol dan klik di satu akun ditiru ke akun lain, jeda sekitar 0,3–1 detik per akun.
  Menahan tombol jalan (WASD) tidak ikut, karena Roblox melepas tombol yang ditahan saat jendelanya berpindah.
- **Rekam macro (F9)**: selama merekam ada tulisan merah kecil di atas layar (tidak bisa diklik, tidak mengganggu
  game). Saat berhenti, rekaman langsung tersimpan sebagai `Rekaman tanggal jam`, dan muncul notifikasi dengan
  tombol **Hapus** dan **Ganti nama**.
- **Putar macro (F10)** dengan pilihan untuk banyak akun:
  - **Serentak**: tiap klik/skill dikirim ke semua akun berurutan cepat, cocok untuk klik dan skill.
  - **Bergiliran**: macro diputar persis (termasuk jalan) di akun pertama sampai selesai, lalu akun berikutnya.
  - **Otomatis**: memilih Bergiliran kalau macro berisi tombol yang ditahan lama, selain itu Serentak.

## Pembaruan aplikasi

RbxDeck memeriksa `https://rbxdeck.vercel.app/download/info.json` 8 detik setelah dibuka, lalu tiap 6 jam.
Kalau ada versi lebih baru, muncul tulisan hijau **Update tersedia** di bawah logo, notifikasi, dan catatan
perubahannya. Tidak ada data akun yang dikirim; yang diambil hanya file info versi.

**Update sekali klik (versi 1.3 ke atas):** klik **Update sekarang**. RbxDeck mengunduh zip baru, mencocokkan
SHA-256-nya dengan website, menutup diri sebentar, mengganti `RbxDeck.exe` dan `_internal`, lalu terbuka lagi.
Roblox yang masih jalan perlu ditutup dulu (RbxDeck menawarkan untuk menutupnya). Kalau pemasangan gagal,
versi lama dikembalikan otomatis.

**Update manual:** download zip terbaru, tutup RbxDeck, lalu ekstrak ke folder yang sama dan timpa semua file.
Akun, setelan dan macro tidak ikut tertimpa karena tidak ada di dalam zip.

Daftar perubahan setiap versi ada di [app_version.py](app_version.py).

## Menjalankan dari kode sumber

Butuh Python 3.11 atau lebih baru.

```bash
git clone https://github.com/AbdillahBS/rbxdeck.git
cd rbxdeck
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python web_main.py
```

Atau dobel klik `Jalankan RbxDeck.bat` (tanpa jendela terminal).
Jalankan dari dalam folder proyek: `accounts.json` dan file data lain dibuat di folder tempat perintah dijalankan.

### Tes

```bash
python -m unittest discover -s tests -t . -v
```

Tes memakai akun, log Roblox, server dan jendela tiruan: tidak ada Roblox yang dibuka, `accounts.json` asli tidak
disentuh, dan tidak ada yang dikirim ke internet. Tes yang sama dijalankan GitHub Actions setiap push
(lihat `.github/workflows/tests.yml`). Tes tampilan bahasa Inggris butuh Node.js.

## Membuat exe

1. Pasang PyInstaller sekali: `python -m pip install pyinstaller`
2. Tutup RbxDeck dan semua Roblox, lalu dobel klik `Buat RbxDeck.exe.bat`. Hasilnya `dist\RbxDeck\RbxDeck.exe`.
3. Pindahkan **seluruh folder** `dist\RbxDeck`, bukan exe-nya saja.

Build ulang aman: akun, setelan, log dan `macros\` yang sudah ada di samping exe lama diamankan dulu lalu
dikembalikan, juga kalau build gagal. Kalau build terputus di tengah jalan, datanya ada di folder
`_rbxdeck_data_backup` dan dipakai otomatis di build berikutnya.

Di versi exe, penjaga kunci multi-akun (`RbxDeck.exe --mutex-keeper`) dan jendela Login Resmi Roblox
(`RbxDeck.exe --web-login`) dijalankan oleh exe yang sama. Setelah RbxDeck ditutup, proses kecil `RbxDeck.exe`
tetap jalan selama masih ada Roblox. Itu memang penjaganya, jangan dimatikan.

## Struktur file

```
rbxdeck/
├─ web_main.py            aplikasi utama (jalankan ini)
├─ app_version.py         nomor versi + catatan perubahan
├─ webui/                 tampilan aplikasi (HTML, CSS, JavaScript) + layar pembuka
│  └─ img/                logo (logo.svg, rbxdeck.ico untuk exe, tray & jendela)
├─ *.py                   mesin aplikasi (lihat tabel di bawah)
├─ docs/                  screenshot & panduan PDF
├─ Jalankan RbxDeck.bat   buka aplikasi tanpa jendela terminal
└─ Buat RbxDeck.exe.bat   buat exe
```

| File | Fungsi |
|---|---|
| `web_main.py` | File utama: jendela aplikasi (HTML lewat pywebview), semua tombolnya, pemeriksa update |
| `app_version.py` | Nomor versi, daftar perubahan, alamat info update |
| `webui/` | Tampilan halaman (HTML, CSS, JavaScript), termasuk layar pembuka |
| `core_launcher.py` | Penyimpanan akun, enkripsi cookie, multi instance, peluncuran game |
| `mutex_keeper.py` | Penjaga kunci multi-akun: proses kecil yang tetap hidup setelah RbxDeck ditutup supaya jendela Roblox tidak saling menutup. Berhenti sendiri setelah semua Roblox ditutup |
| `window_manager.py` | Judul, ukuran, susunan jendela, Smart Peek |
| `input_automation.py` | Auto klik, gerak barengan, macro |
| `overlay_notice.py` | Tulisan kecil di atas layar saat merekam / memutar macro (tidak mencuri fokus game) |
| `afk_watchdog.py` | Jaga AFK: anti-kick, deteksi putus dari log Roblox & Roblox macet, masuk ulang, pindah server, restart berkala |
| `notifier.py` | Kabar ke HP lewat webhook Discord (digabung, disimpan saat offline, ringkasan rutin) |
| `updater.py` | Update sekali klik: download, cek SHA-256, pasang, kembalikan versi lama kalau gagal |
| `session_resume.py` | Lanjut setelah laptop restart: catatan sesi Jaga AFK & daftar startup Windows |
| `account_backup.py` | Cadangan akun berkata sandi untuk pindah laptop |
| `afk_stats.py` | Statistik per akun: online, putus, masuk lagi, macet (7 hari) |
| `optimizer.py` | Mode Hemat: FPS, CPU, RAM, pendingin, VGA |
| `audio_sessions.py` | Bisukan Roblox lewat Volume Mixer Windows |
| `web_login.py` | Jendela login resmi Roblox |
| `webui/i18n.js` | Tampilan bahasa Inggris (kamus + pola untuk teks yang berisi angka / nama) |
| `tests/` | Tes otomatis (`unittest`) |

Data pribadi yang dibuat saat aplikasi dipakai (`accounts.json`, `macros/`, `rbxdeck_hemat.json`,
`rbxdeck_notif.json`, `rbxdeck_session.json`, `rbxdeck_stats.json`, `rbxdeck_ui.json`, `romanager.log`, file
cadangan `*.rbxdeck`) tidak ada di repo ini dan sudah masuk `.gitignore`.

## Keamanan data

- Cookie disimpan di `accounts.json`, dienkripsi dengan Windows DPAPI: hanya bisa dibuka oleh akun
  Windows yang sama. **Jangan pernah membagikan atau meng-commit file ini.**
- Cookie `.ROBLOSECURITY` setara dengan password. Kalau bocor, segera keluar dari semua sesi akun tersebut.
- RbxDeck hanya berhubungan dengan server Roblox, file info versi di rbxdeck.vercel.app, dan webhook
  Discord milikmu sendiri kalau Kabar ke HP dinyalakan. Cookie dan password tidak pernah dikirim ke mana pun.
- Admin RbxDeck tidak pernah meminta cookie atau password. Jangan berikan ke siapa pun.

### Yang diubah aplikasi di PC kamu

- Setelan Roblox (`GlobalBasicSettings_13.xml` dan `ClientAppSettings.json`) untuk Mode Hemat.
- Power plan Windows (maksimum prosesor) saat Mode Dingin, dikembalikan saat aplikasi ditutup.
- Pilihan kartu grafis Roblox di registry.
- Pagefile Windows, hanya jika tombol perluas ditekan (perlu izin admin dan restart).
- Daftar startup Windows (`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, nilai `RbxDeck`), hanya jika
  "Lanjut Setelah Laptop Restart" dinyalakan. Dimatikan lagi lewat saklar yang sama.

## Keterbatasan

- Batas FPS di bawah 60 belum dipastikan diterima semua versi Roblox.
- Windows hanya mengirim keyboard ke satu jendela aktif, jadi menahan tombol (misalnya WASD)
  untuk banyak akun sekaligus tidak bisa. Pakai macro mode Bergiliran untuk gerakan jalan.
- Batas CPU 35% dibagi rata ke akun Irit, tapi tiap akun tetap dapat minimal sekitar 2,5 core (paling
  sedikit 15%). Jatah lebih kecil (sekitar 10% ke bawah) terbukti membuat Roblox berhenti merender
  (layar putih, "Not Responding") sampai crash. Karena itu, dengan banyak akun Irit total pemakaian CPU
  bisa lebih dari 35%.
- Pindah ke server lain saat server mati memakai daftar server publik Roblox, yang dibatasi sekitar
  3 permintaan per menit. Kalau sedang dibatasi, akun dimasukkan ke server publik biasa.
- Kalau Roblox meminta verifikasi keamanan, selesaikan sendiri; aplikasi hanya memberi tahu.
- Tampilan bahasa Inggris menerjemahkan semua menu & tombol, tapi sebagian pesan log yang jarang muncul masih
  berbahasa Indonesia, begitu juga pesan Kabar ke HP (Discord).

## Kontak

Bug, saran atau pertanyaan: DM Instagram [@abdillah_b.s](https://www.instagram.com/abdillah_b.s/)
atau buka [Issue](../../issues) di repo ini.
