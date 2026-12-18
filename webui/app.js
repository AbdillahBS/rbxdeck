// RbxDeck — tampilan HTML. Kerangka, Beranda, dialog & status langsung.
// Semua aksi dijalankan di Python lewat window.pywebview.api (lihat web_main.py, kelas WebApi).
"use strict";

const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const api = () => window.pywebview.api;

const state = {
  accounts: [],          // [{uid, username, display_name, tag, robux, avatar_url, is_main, has_note}]
  teams: {},
  favorites: [],
  selected: new Set(),
  known: new Set(),      // akun yang sudah pernah tampil: akun baru otomatis tercentang
  running: {},           // uid -> pid
  query: "",
  mode: "public",
  ramHistory: [],
  page: "beranda",
  gameMeta: null,
  gameLink: "",
  dataVer: 0,
  evSince: 0,
  tick: null,
  cardsShown: false,
};

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
const fmtInt = n => Math.round(n).toLocaleString("id-ID");
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---------------- Panggil Python ----------------
async function call(name, ...args) {
  try {
    return await api()[name](...args);
  } catch (e) {
    console.error(name, e);
    toast("Terjadi kesalahan", `${name}: ${e?.message || e}`, "error", 7000);
    return undefined;
  }
}

// ---------------- Notifikasi ----------------
function toast(title, msg, kind = "info", ms = 3600, actions = [], tag = "") {
  if (tag) dropToast(tag);
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  if (tag) el.dataset.tag = tag;
  el.innerHTML = `<b>${esc(title)}</b><span>${esc(msg)}</span>`;
  if (actions.length) {
    const row = document.createElement("div");
    row.className = "toast-acts";
    actions.forEach(a => {
      const b = document.createElement("button");
      b.className = `btn sm ${a.danger ? "red" : ""}`;
      b.textContent = a.label;
      b.onclick = ev => { ev.stopPropagation(); el.remove(); a.run(); };
      row.appendChild(b);
    });
    el.appendChild(row);
  }
  el.onclick = () => el.remove();
  $("#toasts").prepend(el);
  while ($("#toasts").children.length > 4) $("#toasts").lastChild.remove();
  setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 320); }, ms);
}

function dropToast(tag) {
  document.querySelectorAll(`#toasts .toast[data-tag="${tag}"]`).forEach(t => t.remove());
}

// ---------------- Dialog ----------------
const ui = {
  _close: null,
  open(html, { wide = false, locked = false, onClose } = {}) {
    if (this._close) this._close(false);
    const ov = $("#overlay"), dlg = $("#dialog");
    dlg.className = `dialog${wide ? " wide" : ""}`;
    dlg.innerHTML = html;
    ov.classList.remove("hidden");
    let done = false;
    const close = (...a) => {
      if (done) return;
      done = true;
      ov.classList.add("hidden");
      dlg.innerHTML = "";
      document.removeEventListener("keydown", onKey, true);
      if (this._close === close) this._close = null;
      onClose?.(...a);
    };
    const onKey = e => { if (e.key === "Escape" && !locked) { e.preventDefault(); close(false); } };
    document.addEventListener("keydown", onKey, true);
    $$("[data-close]", dlg).forEach(b => b.onclick = () => close(false));
    this._close = close;
    setTimeout(() => $("[autofocus]", dlg)?.focus(), 30);
    return { el: dlg, close };
  },
  confirm({ title, msg, ok = "Ya", cancel = "Batal", danger = false }) {
    return new Promise(resolve => {
      const m = this.open(`<h3>${esc(title)}</h3><p class="dlg-msg">${esc(msg)}</p>
        <div class="dlg-actions"><button class="btn text" data-close>${esc(cancel)}</button>
        <button class="btn ${danger ? "danger-solid" : "green"}" id="dlgOk" autofocus>${esc(ok)}</button></div>`,
        { onClose: v => resolve(!!v) });
      $("#dlgOk", m.el).onclick = () => m.close(true);
    });
  },
  alert({ title, msg, ok = "Mengerti" }) {
    return new Promise(resolve => {
      const m = this.open(`<h3>${esc(title)}</h3><p class="dlg-msg">${esc(msg)}</p>
        <div class="dlg-actions"><button class="btn white" data-close autofocus>${esc(ok)}</button></div>`,
        { onClose: () => resolve() });
    });
  },
  prompt({ title, label = "", value = "", placeholder = "", ok = "Simpan", area = false }) {
    return new Promise(resolve => {
      const field = area
        ? `<textarea class="input area" id="dlgIn" placeholder="${esc(placeholder)}" spellcheck="false" autofocus></textarea>`
        : `<input class="input" id="dlgIn" placeholder="${esc(placeholder)}" spellcheck="false" autofocus>`;
      const m = this.open(`<h3>${esc(title)}</h3>${label ? `<label class="fl">${esc(label)}</label>` : ""}${field}
        <div class="dlg-actions"><button class="btn text" data-close>Batal</button>
        <button class="btn green" id="dlgOk">${esc(ok)}</button></div>`,
        { onClose: v => resolve(typeof v === "string" ? v : null) });
      const inp = $("#dlgIn", m.el);
      inp.value = value;
      $("#dlgOk", m.el).onclick = () => m.close(inp.value);
      if (!area) inp.addEventListener("keydown", e => { if (e.key === "Enter") m.close(inp.value); });
    });
  },
};

// ---------------- Angka menghitung halus ----------------
// Teks hanya ditulis kalau berubah (menulis teks yang sama tetap membuat WebView menghitung ulang tata letak)
function setText(el, s) { if (el && el.textContent !== s) el.textContent = s; }

const counters = new Map();
function countTo(el, target, fmt = fmtInt) {
  const from = counters.get(el) ?? 0;
  counters.set(el, target);
  // Perubahan kecil (RAM naik-turun sedikit tiap update) & jendela yang tidak dipakai: langsung, tanpa animasi.
  // Dulu tiap perubahan dianimasikan 0,6 dtk -> WebView menggambar ulang hampir terus-menerus.
  const small = Math.abs(target - from) <= Math.max(2, Math.abs(from) * 0.05);
  if (small || document.hidden || document.body.classList.contains("calm")) { setText(el, fmt(target)); return; }
  const t0 = performance.now(), dur = 600;
  const step = now => {
    if (counters.get(el) !== target) return;
    const p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3);
    setText(el, fmt(from + (target - from) * e));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// ---------------- Navigasi ----------------
const pageHooks = {};   // halaman lain mendaftar: pageHooks.layar = {boot(b), enter(), leave(), tick(t), data()}
function moveNavInd(btn) {
  if (btn) $("#navInd").style.transform = `translateY(${btn.offsetTop + 8}px)`;
}
function switchPage(key) {
  const prev = state.page;
  state.page = key;
  $$(".nav-btn").forEach(b => b.classList.toggle("on", b.dataset.page === key));
  moveNavInd($(`.nav-btn[data-page="${key}"]`));
  $$(".page").forEach(p => p.classList.toggle("on", p.dataset.page === key));
  if (prev !== key) {
    pageHooks[prev]?.leave?.();
    pageHooks[key]?.enter?.();
    const sw = $("#sweep");
    sw.classList.remove("go"); void sw.offsetWidth; sw.classList.add("go");
  }
}

// ---------------- Kartu game ----------------
function renderFavChips() {
  $("#favChips").innerHTML = state.favorites.slice(0, 6)
    .map((f, i) => `<button class="chip" data-fav="${i}">${esc(f.name || `Game ${f.place_id}`)}</button>`).join("");
}

function setMode(mode) {
  state.mode = mode;
  $$("#modeBar button").forEach(b => b.classList.toggle("on", b.dataset.mode === mode));
  const showLink = ["public", "job", "private"].includes(mode);
  $("#linkRow").classList.toggle("hidden", !showLink);
  $("#favChips").classList.toggle("hidden", !showLink);
  $("#gamePreview").classList.toggle("hidden", !showLink || !state.gameMeta);
  const sb = $("#subBar");
  if (mode === "job") {
    sb.innerHTML = `<div class="row">
      <input class="input grow" id="extraCode" placeholder="Kode server (atau klik Cari Server)" spellcheck="false">
      <select class="input" id="serverPref"><option>Paling Sepi</option><option>Paling Ramai</option><option>Acak</option></select>
      <button class="btn" id="btnFindServer">Cari Server</button></div>`;
    $("#btnFindServer").onclick = findServer;
  } else if (mode === "private") {
    sb.innerHTML = `<div class="row">
      <input class="input grow" id="extraCode" placeholder="Tempel link Private Server, atau klik Private Server Saya" spellcheck="false">
      <button class="btn" id="btnMyPs">Private Server Saya</button></div>
      <div class="hint">Bisa langsung tempel link Private Server model baru, lama, maupun link dari HP/WA.</div>`;
    $("#btnMyPs").onclick = myPrivateServer;
  } else if (mode === "menu") {
    sb.innerHTML = `<div class="note">Buka halaman depan Roblox tanpa langsung masuk game.</div>`;
  } else if (mode === "follow") {
    const opts = state.accounts.map(a => `<option value="${esc(a.uid)}">@${esc(a.username)} (${esc(a.uid)})</option>`).join("");
    sb.innerHTML = `<div class="row">
      <input class="input grow" id="extraCode" placeholder="ID akun teman yang mau diikuti" spellcheck="false">
      <select class="input" id="followPick"><option value="">Pilih dari akunku...</option>${opts}</select></div>`;
    $("#followPick").onchange = e => { if (e.target.value) $("#extraCode").value = e.target.value; };
  } else {
    sb.innerHTML = "";
  }
}

let checkSeq = 0;
async function checkGame() {
  const raw = $("#gameLink").value.trim();
  if (!raw) return;
  const seq = ++checkSeq;
  $("#launchStatus").textContent = "Mengambil informasi game dari Roblox...";
  const res = await call("check_game", raw);
  if (!res || seq !== checkSeq || $("#gameLink").value.trim() !== raw) return;   // link sudah diganti
  if (!res.ok) {
    state.gameMeta = null;
    $("#gamePreview").classList.add("hidden");
    $("#launchStatus").textContent = res.error || "Gagal cek game.";
    return;
  }
  const g = res.info;
  state.gameMeta = g;
  state.gameLink = raw;
  $("#gIcon").innerHTML = g.icon_url ? `<img src="${esc(g.icon_url)}" alt="">` : `<i class="ic">&#xE7FC;</i>`;
  $("#gTitle").textContent = g.name;
  $("#gSub").textContent = `${g.creator} · Max ${g.max_players}`;
  $("#gPlaying").textContent = `${fmtInt(g.playing)} main`;
  $("#gPlace").textContent = g.place_id;
  setMode(state.mode);
  $("#launchStatus").textContent = `Game terdeteksi: ${g.name}`;
}

function needLink() {
  const raw = $("#gameLink").value.trim();
  if (!raw) toast("Link Game Kosong", "Tempel link game atau Place ID di kotak atas dulu.", "warn");
  return raw;
}

async function findServer() {
  const raw = needLink();
  if (!raw) return;
  const pref = $("#serverPref").value;
  $("#launchStatus").textContent = `Mencari server (${pref})...`;
  const res = await call("find_server", raw, pref);
  if (!res) return;
  if (!res.ok) { toast("Cari Server", res.error || "Server tidak ditemukan.", "warn"); return; }
  const code = $("#extraCode");
  if (code) code.value = res.job_id;
  $("#launchStatus").textContent = `Server ditemukan: ${res.playing}/${res.max_players} pemain (Ping ${res.ping} ms)`;
}

async function myPrivateServer() {
  const raw = needLink();
  if (!raw) return;
  $("#launchStatus").textContent = "Mengecek daftar Private Server milik akun...";
  const res = await call("my_private_server", raw);
  if (!res) return;
  if (!res.ok) {
    toast("Private Server Saya", "Tidak ditemukan Private Server aktif milik akun di game ini. Silakan tempel link PS langsung.", "info", 6000);
    return;
  }
  const code = $("#extraCode");
  if (code) code.value = res.access_code;
  $("#launchStatus").textContent = `Private Server dipilih: ${res.name} (Owner: ${res.owner})`;
}

async function quickFav() {
  const link = needLink();
  if (!link) return;
  const def = state.gameLink === link && state.gameMeta ? state.gameMeta.name : "";
  const name = await ui.prompt({ title: "Simpan Favorit", label: `Nama game favorit (kosongkan = ${def || "otomatis"})`, placeholder: def || "otomatis dari Roblox" });
  if (name === null) return;
  const r = await call("add_favorite", link, name.trim() || def);
  if (r?.ok) toast("Favorit tersimpan", `${name.trim() || def || "Game"} ditambahkan ke Favorit.`, "ok");
}

async function browseExe() {
  const path = await call("browse_exe");
  if (path) $("#clientPath").textContent = `Client Roblox: ${path}`;
}

// ---------------- Tim ----------------
function renderTeams() {
  const names = Object.keys(state.teams);
  $("#teams").innerHTML = names.length
    ? names.map(n => `<div class="team"><button data-team="${esc(n)}">&#9654; ${esc(n)} (${state.teams[n].length} akun)</button><button class="x" data-team-del="${esc(n)}" title="Hapus tim">×</button></div>`).join("")
    : `<div class="empty">Belum ada Tim Akun. Klik + Buat Tim supaya besok bisa buka banyak akun sekaligus dalam 1 klik.</div>`;
}

async function newTeam() {
  const chosen = checkedUids();
  if (!chosen.length) { toast("Pilih Akun", "Centang minimal 1 akun untuk dijadikan Tim.", "warn"); return; }
  const name = await ui.prompt({ title: "Buat Tim Akun", label: `Nama Tim untuk ${chosen.length} akun tercentang`, placeholder: "misal: Tim Farming Malam" });
  if (name && name.trim()) await call("create_team", name.trim(), chosen);
}

function launchTeam(name) {
  const uids = (state.teams[name] || []).filter(u => state.accounts.some(a => a.uid === u));
  if (!uids.length) {
    ui.alert({ title: "Tim Kosong", msg: `Tim '${name}' tidak punya akun lagi (akunnya sudah dihapus). Hapus tim ini atau buat ulang.` });
    return;
  }
  state.selected = new Set(uids);
  $$(".acc").forEach(c => c.classList.toggle("sel", state.selected.has(c.dataset.uid)));
  launchUids(uids);   // termasuk akun yang sedang tersembunyi oleh kotak cari
}

// ---------------- Akun ----------------
const accOf = uid => state.accounts.find(a => a.uid === uid);
function visibleAccounts() {
  const q = state.query;
  if (!q) return state.accounts;
  return state.accounts.filter(a =>
    a.username.toLowerCase().includes(q) ||
    (a.display_name || "").toLowerCase().includes(q) ||
    (a.tag || "").toLowerCase().includes(q));
}
// akun yang dicentang DAN sedang tampil (filter cari ikut dihormati, sama dengan versi lama)
const checkedUids = () => visibleAccounts().filter(a => state.selected.has(a.uid)).map(a => a.uid);

function accCard(a, idx) {
  const pid = state.running[a.uid];
  const sel = state.selected.has(a.uid);
  const av = a.avatar_url ? `<img src="${esc(a.avatar_url)}" alt="" loading="lazy">` : esc(a.username.slice(0, 2).toUpperCase());
  return `<div class="acc${pid ? " running" : ""}${sel ? " sel" : ""}" data-uid="${esc(a.uid)}" style="animation-delay:${Math.min(idx, 12) * 25}ms">
    <div class="acc-top">
      <div class="check"></div>
      <div class="avatar" data-av="${esc(a.uid)}">${av}</div>
      <div class="names">
        <div class="dname">${esc(a.display_name || a.username)}${a.is_main ? '<span class="star" title="Akun Utama: selalu lancar walau Mode Hemat aktif">★</span>' : ""}</div>
        <div class="uname">@${esc(a.username)}</div>
      </div>
    </div>
    <div class="acc-meta">
      <span class="tag">${esc(a.tag || `Alt ${idx + 1}`)}</span>
      <span class="tag">R$ ${fmtInt(a.robux || 0)}</span>
      ${a.login_expired ? '<span class="tag warn" title="Cookie akun ini ditolak Roblox. Login ulang lewat + Akun (Login Resmi Roblox), datanya otomatis diperbarui.">Perlu login ulang</span>' : ""}
      ${a.has_note ? '<button class="tag key" data-acc="note" title="Salin catatan / password">🔑 ••••••</button>' : ""}
      ${pid ? `<span class="pid">● PID ${pid}</span>` : ""}
    </div>
    <div class="acc-act">
      <button class="btn green play" data-acc="play"><i class="ic">&#xE768;</i>Main</button>
      <button class="btn sq" data-acc="edit" title="Ubah label & catatan"><i class="ic">&#xE70F;</i></button>
      <button class="btn sq del" data-acc="del" title="Hapus akun"><i class="ic">&#xE74D;</i></button>
    </div>
  </div>`;
}

function renderAccounts() {
  const list = visibleAccounts();
  const grid = $("#accGrid");
  grid.classList.toggle("static", state.cardsShown);   // animasi masuk hanya sekali, bukan tiap data berubah
  grid.innerHTML = list.length
    ? list.map(a => accCard(a, state.accounts.indexOf(a))).join("")
    : `<div class="empty">Belum ada akun yang cocok. Klik '+ Tambah Akun' di atas.</div>`;
  state.cardsShown = true;
  $("#badge-beranda").textContent = state.accounts.length;
  countTo($("#statAkun"), state.accounts.length);
}

function updateRunningMarks() {
  $$(".acc").forEach(card => {
    const pid = state.running[card.dataset.uid];
    const meta = $(".acc-meta", card);
    const cur = $(".pid", meta);
    if (!!pid === card.classList.contains("running") && (!pid || cur?.textContent === `● PID ${pid}`)) return;
    card.classList.toggle("running", !!pid);
    cur?.remove();
    if (pid) meta.insertAdjacentHTML("beforeend", `<span class="pid">● PID ${pid}</span>`);
  });
}

let avatarBusy = false;
async function loadMissingAvatars() {
  if (avatarBusy) return;
  avatarBusy = true;
  try {
    for (const a of state.accounts.filter(x => !x.avatar_url)) {
      const url = await call("fetch_avatar", a.uid);
      if (!url) continue;
      a.avatar_url = url;
      const box = $(`[data-av="${CSS.escape(a.uid)}"]`);
      if (box) box.innerHTML = `<img src="${esc(url)}" alt="">`;
    }
  } finally { avatarBusy = false; }
}

async function launchUids(uids) {
  if (!uids.length) { toast("Pilih Akun", "Centang minimal 1 akun terlebih dahulu.", "warn"); return; }
  const opts = { mode: state.mode, link: $("#gameLink").value.trim(), extra: $("#extraCode")?.value.trim() || "", delay: $("#delay").value };
  $("#launchStatus").textContent = `Menyiapkan antrean ${uids.length} akun...`;
  const r = await call("launch", uids, opts);
  if (!r) return;
  if (!r.ok) { toast(r.title || "Gagal", r.error, "warn", 6000); $("#launchStatus").textContent = r.error; }
}

async function deleteAccount(uid) {
  const a = accOf(uid);
  if (!a) return;
  let msg = `Hapus @${a.username} dari RbxDeck? Cookie login yang tersimpan ikut terhapus, jadi untuk memakainya lagi akun harus ditambahkan ulang.`;
  if (state.running[uid]) msg += " Jendela Roblox-nya tetap terbuka, tapi tidak dipantau lagi.";
  if (!await ui.confirm({ title: "Hapus Akun", msg, ok: "Hapus akun", danger: true })) return;
  if (await call("delete_account", uid)) state.selected.delete(uid);
}

async function openEditAccount(uid) {
  const a = accOf(uid);
  if (!a) return;
  const note = (await call("get_account_note", uid)) ?? "";
  const m = ui.open(`<h3>Edit @${esc(a.username)}</h3>
    <label class="fl">Label Akun</label>
    <input class="input" id="eaTag" placeholder="Contoh: main / alt 4 / tumbal" spellcheck="false" autofocus>
    <label class="fl">Catatan / Password (Terenkripsi DPAPI)</label>
    <div class="row">
      <input class="input grow" id="eaNote" type="password" placeholder="Isi password atau catatan akun..." spellcheck="false">
      <button class="btn sq" id="eaEye" title="Tampilkan / sembunyikan">👁</button>
      <button class="btn" id="eaCopy">Salin</button>
    </div>
    <div class="dlg-actions"><button class="btn text" data-close>Batal</button><button class="btn green" id="eaSave">Simpan</button></div>`);
  const tag = $("#eaTag", m.el), noteIn = $("#eaNote", m.el);
  tag.value = a.tag || "";
  noteIn.value = note;
  $("#eaEye", m.el).onclick = () => { noteIn.type = noteIn.type === "password" ? "text" : "password"; };
  $("#eaCopy", m.el).onclick = async () => {
    if (!noteIn.value.trim()) return;
    if (await call("copy_text", noteIn.value.trim())) { $("#eaCopy", m.el).textContent = "✓"; setTimeout(() => { const b = $("#eaCopy"); if (b) b.textContent = "Salin"; }, 1200); }
  };
  $("#eaSave", m.el).onclick = async () => {
    await call("save_account_meta", uid, tag.value, noteIn.value);
    m.close(true);
  };
}

function openAddAccount() {
  const m = ui.open(`<h3>Tambah Akun Roblox</h3>
    <div class="tabs" id="aaTabs"><button data-t="login" class="on">Login Resmi Roblox</button><button data-t="cookie">Pakai Cookie</button><button data-t="bulk">Bulk Cookies</button></div>
    <div id="aaBody"></div>
    <div class="dlg-status" id="aaStatus"></div>`, { wide: true });
  const body = $("#aaBody", m.el);
  const status = (text, err = false) => { const s = $("#aaStatus"); if (s) { s.textContent = text; s.classList.toggle("err", err); } };

  const tabs = {
    login() {
      body.innerHTML = `<p class="dlg-msg">Login langsung di halaman resmi roblox.com. Data akun aman tersimpan di laptopmu sendiri.</p>
        <button class="btn green" id="aaLogin">Buka Halaman Login</button>`;
      $("#aaLogin", body).onclick = async e => {
        const b = e.currentTarget;
        b.disabled = true; b.textContent = "Menunggu Login...";
        status("Jendela login Roblox sedang dibuka, silakan login akunmu...");
        const r = await call("login_official");
        if (!$("#aaLogin")) return;   // dialog sudah ditutup
        b.disabled = false; b.textContent = "Buka Halaman Login";
        if (!r) return;
        status(r.msg, !r.ok);
        if (r.ok) setTimeout(() => m.close(true), 700);
      };
    },
    cookie() {
      body.innerHTML = `<textarea class="input area mono" id="aaCookie" placeholder="Tempel kode .ROBLOSECURITY di sini" spellcheck="false"></textarea>
        <input class="input" id="aaTag" placeholder="Label (Utama / Tumbal)" spellcheck="false">
        <input class="input" id="aaNote" placeholder="Catatan (bebas)" spellcheck="false">
        <div class="dlg-actions"><button class="btn text" data-close>Batal</button><button class="btn green" id="aaSave">Simpan</button></div>`;
      $("[data-close]", body).onclick = () => m.close(false);
      $("#aaSave", body).onclick = async e => {
        const raw = $("#aaCookie").value.trim();
        if (!raw) { status("Tempel kode .ROBLOSECURITY terlebih dahulu.", true); return; }
        const b = e.currentTarget;
        b.disabled = true; b.textContent = "Menyimpan...";
        status("Memverifikasi cookie ke server Roblox...");
        const r = await call("add_cookie", raw, $("#aaTag").value.trim(), $("#aaNote").value.trim());
        if (!$("#aaSave")) return;
        b.disabled = false; b.textContent = "Simpan";
        if (!r) return;
        status(r.msg, !r.ok);
        if (r.ok) setTimeout(() => m.close(true), 600);
      };
    },
    bulk() {
      body.innerHTML = `<p class="dlg-msg small">1 cookie per baris — dukung cookie polos, username:pass:cookie, atau .ROBLOSECURITY=. Disimpan terenkripsi lokal di PC ini.</p>
        <div class="row"><span class="tag" id="aaCount">0 baris</span><button class="btn sm" id="aaFile">Pilih File .txt</button></div>
        <textarea class="input area mono" id="aaBulk" placeholder="_|WARNING:-DO-NOT-SHARE-THIS.-- ...&#10;username:password:_|WARNING:-DO-NOT-SHARE-THIS.-- ..." spellcheck="false"></textarea>
        <input class="input" id="aaTag" placeholder="Label semua akun (misal: Tim AFK)" spellcheck="false">
        <input class="input" id="aaNote" placeholder="Catatan (bebas)" spellcheck="false">
        <div class="dlg-actions"><button class="btn text" data-close>Tutup</button><button class="btn" id="aaClear">Bersihkan</button><button class="btn green" id="aaImport">Impor Semua</button></div>`;
      const area = $("#aaBulk", body);
      const lines = () => area.value.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
      const count = () => { $("#aaCount").textContent = `${lines().length} baris`; };
      area.addEventListener("input", count);
      $("[data-close]", body).onclick = () => m.close(false);
      $("#aaClear", body).onclick = () => { area.value = ""; count(); status(""); };
      $("#aaFile", body).onclick = async () => {
        const text = await call("open_text_file");
        if (text) { area.value = text; count(); }
      };
      $("#aaImport", body).onclick = async e => {
        const list = lines();
        if (!list.length) { status("Isi minimal 1 baris cookie terlebih dahulu.", true); return; }
        const b = e.currentTarget, tag = $("#aaTag").value.trim(), note = $("#aaNote").value.trim();
        b.disabled = true; b.textContent = "Mengimpor...";
        let ok = 0, fail = 0;
        for (let i = 0; i < list.length; i++) {
          if (!$("#aaImport")) return;   // dialog ditutup: berhenti
          status(`Memverifikasi akun ${i + 1}/${list.length}...`);
          const r = await call("add_cookie", list[i], tag, note);
          r?.ok ? ok++ : fail++;
        }
        b.disabled = false; b.textContent = "Impor Semua";
        status(`Selesai: ${ok} berhasil ditambahkan, ${fail} gagal.`, ok === 0);
      };
    },
  };
  $("#aaTabs", m.el).addEventListener("click", e => {
    const t = e.target.closest("button");
    if (!t) return;
    $$("#aaTabs button").forEach(x => x.classList.toggle("on", x === t));
    status("");
    tabs[t.dataset.t]();
  });
  tabs.login();
}

// ---------------- Cadangan akun (pindah laptop / install ulang Windows) ----------------
function openBackup() {
  const m = ui.open(`<h3>Cadangan Akun</h3>
    <p class="dlg-msg">Untuk pindah laptop atau install ulang Windows. Cookie di accounts.json terkunci ke Windows ini, jadi pindahkan akun lewat file cadangan berkata sandi.</p>
    <div class="bk-choice">
      <button class="bk-opt" id="bkSave"><i class="ic">&#xE74E;</i><b>Simpan cadangan</b><span>Semua akun, catatan, favorit &amp; tim jadi 1 file.</span></button>
      <button class="bk-opt" id="bkLoad"><i class="ic">&#xE777;</i><b>Pulihkan dari file</b><span>Akun yang sudah ada di sini tidak dihapus.</span></button>
    </div>
    <div class="dlg-actions"><button class="btn text" data-close>Tutup</button></div>`);
  $("#bkSave", m.el).onclick = backupSave;
  $("#bkLoad", m.el).onclick = backupLoad;
}

function backupSave() {
  const m = ui.open(`<h3>Simpan Cadangan Akun</h3>
    <p class="dlg-msg small">Siapa pun yang punya file ini DAN tahu kata sandinya bisa memakai akunmu. Kata sandi yang lupa tidak bisa dipulihkan.</p>
    <label class="fl">Kata sandi (minimal 6 karakter)</label>
    <input class="input" id="bkPw" type="password" autocomplete="new-password" autofocus>
    <label class="fl">Ulangi kata sandi</label>
    <input class="input" id="bkPw2" type="password" autocomplete="new-password">
    <div class="dlg-status" id="bkStatus"></div>
    <div class="dlg-actions"><button class="btn text" data-close>Batal</button>
      <button class="btn green" id="bkGo">Pilih tempat simpan...</button></div>`);
  const st = $("#bkStatus", m.el), go = $("#bkGo", m.el);
  const run = async () => {
    const pw = $("#bkPw", m.el).value, pw2 = $("#bkPw2", m.el).value;
    st.className = "dlg-status err";
    if (pw.length < 6) { st.textContent = "Kata sandi minimal 6 karakter."; return; }
    if (pw !== pw2) { st.textContent = "Kedua kata sandi tidak sama."; return; }
    go.disabled = true; st.className = "dlg-status"; st.textContent = "Menunggu tempat simpan dipilih...";
    const r = await call("backup_accounts", pw);
    go.disabled = false;
    if (!r || r.cancel) { st.textContent = ""; return; }
    if (!r.ok) { st.className = "dlg-status err"; st.textContent = r.msg; return; }
    m.close(true);
    toast("Cadangan tersimpan", `${r.msg} Simpan file-nya di flashdisk / Google Drive.`, "ok", 8000);
  };
  go.onclick = run;
  $$("input", m.el).forEach(i => i.addEventListener("keydown", e => { if (e.key === "Enter") run(); }));
}

async function backupLoad() {
  ui._close?.(false);
  const path = await call("pick_backup_file");
  if (!path) return;
  const name = path.split(/[\\/]/).pop();
  const m = ui.open(`<h3>Pulihkan Cadangan Akun</h3>
    <p class="dlg-msg small">File: ${esc(name)}</p>
    <label class="fl">Kata sandi file cadangan</label>
    <input class="input" id="bkPw" type="password" autocomplete="off" autofocus>
    <div class="dlg-status" id="bkStatus"></div>
    <div class="dlg-actions"><button class="btn text" data-close>Batal</button>
      <button class="btn green" id="bkGo">Pulihkan</button></div>`);
  const st = $("#bkStatus", m.el), go = $("#bkGo", m.el);
  const run = async () => {
    const pw = $("#bkPw", m.el).value;
    if (!pw) return;
    go.disabled = true; st.className = "dlg-status"; st.textContent = "Membuka file cadangan...";
    const r = await call("restore_accounts", path, pw);
    go.disabled = false;
    if (!r) { st.textContent = ""; return; }
    if (!r.ok) { st.className = "dlg-status err"; st.textContent = r.msg; $("#bkPw", m.el).select(); return; }
    m.close(true);
    toast("Cadangan dipulihkan", r.msg, "ok", 7000);
    tickNow();
  };
  go.onclick = run;
  $("#bkPw", m.el).addEventListener("keydown", e => { if (e.key === "Enter") run(); });
}

async function pasteCookie() {
  const raw = await ui.prompt({ title: "Tempel Cookie", label: "Tempel cookie .ROBLOSECURITY:", area: true, ok: "Tambahkan" });
  if (!raw || !raw.trim()) return;
  $("#launchStatus").textContent = "Memverifikasi cookie ke server Roblox...";
  const r = await call("add_cookie", raw.trim(), "", "");
  if (!r) return;
  $("#launchStatus").textContent = r.msg;
  toast("Impor Cookie", r.msg, r.ok ? "ok" : "error", 5000);
}

// ---------------- Aksi umum (tombol bertanda data-act) ----------------
async function trimRam() {
  const r = await call("trim_ram");
  if (!r) return;
  if (r.count) toast("Bersihkan RAM", `${r.count} proses Roblox dirapikan, hemat sekitar ${r.saved} MB.`, "ok");
  else toast("Bersihkan RAM", "Belum ada Roblox yang berjalan.", "info");
}

async function fixMutex() {
  const ok = await ui.confirm({
    title: "Tutup & Aktifkan Multi-Akun",
    msg: "Semua jendela Roblox yang sedang terbuka akan DITUTUP supaya kunci multi-akun bisa dipegang RbxDeck. Lanjutkan?",
    ok: "Tutup semua & aktifkan", danger: true,
  });
  if (!ok) return;
  const btn = $('[data-act="fix-mutex"]');
  btn.disabled = true; btn.textContent = "Memproses...";
  const r = await call("fix_mutex");
  btn.disabled = false; btn.textContent = "Tutup & Aktifkan";
  if (!r) return;
  if (r.ok) toast("Berhasil", r.msg, "ok", 5000);
  else ui.alert({ title: "Gagal Mengaktifkan Multi-Akun", msg: r.msg });
  tickNow();
}

const ACTIONS = {
  trim: trimRam,
  update: openUpdate,
  tray: () => call("hide_to_tray"),
  quit: async () => {
    const ok = await ui.confirm({ title: "Keluar dari RbxDeck", msg: "Jaga AFK, hotkey F6–F12 dan Mode Hemat ikut berhenti. Jendela Roblox yang sedang jalan tetap terbuka.", ok: "Keluar", danger: true });
    if (ok) call("quit_app");
  },
  mirror: () => call("toggle_mirror").then(tickNow),
  clicker: () => pageHooks.layar.toggleClicker(),
  "afk-pill": async () => {
    const on = await call("toggle_afk");
    toast("Jaga AFK", on ? "Masuk lagi otomatis & Anti-Kick dinyalakan." : "Masuk lagi otomatis & Anti-Kick dimatikan.", on ? "ok" : "info");
    tickNow();
    if (state.page === "afk") pageHooks.afk.enter();
  },
  sleep: () => { $("#launchStatus").textContent = "Layar monitor akan dimatikan dalam 1 detik (jangan gerakkan mouse)..."; call("sleep_monitor"); },
  "add-account": openAddAccount,
  "fix-mutex": fixMutex,
  "quick-fav": quickFav,
  "browse-exe": browseExe,
  "new-team": newTeam,
  "refresh-profiles": async () => { await call("refresh_profiles"); toast("Segarkan Profil", "Memperbarui Robux & foto profil semua akun di latar...", "info"); },
  "paste-cookie": pasteCookie,
  backup: openBackup,
  "launch-selected": () => launchUids(checkedUids()),
  "close-all": () => pageHooks.layar.closeAll(),
};

// ---------------- Status langsung (tiap 1,5 detik) ----------------
function drawSpark() {
  const cv = $("#spark"), dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth, h = cv.clientHeight;
  if (!w || !h) return;   // disembunyikan di jendela pendek
  if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const pts = state.ramHistory;
  if (pts.length < 2) return;
  const last = pts[pts.length - 1];
  const color = last >= 90 ? "#f43f5e" : last >= 80 ? "#f59e0b" : "#10b981";
  const step = w / 39, y = v => h - 2 - (v / 100) * (h - 4);
  const x0 = w - (pts.length - 1) * step;
  ctx.beginPath();
  pts.forEach((v, i) => (i ? ctx.lineTo : ctx.moveTo).call(ctx, x0 + i * step, y(v)));
  ctx.strokeStyle = color; ctx.lineWidth = 1.6; ctx.lineJoin = "round"; ctx.stroke();
  ctx.lineTo(w, h); ctx.lineTo(x0, h); ctx.closePath();
  const g = ctx.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0, color + "55"); g.addColorStop(1, color + "00");
  ctx.fillStyle = g; ctx.fill();
}

function setPill(id, on, textOn, textOff) {
  const p = $(id);
  p.classList.toggle("on", !!on);
  setText($("span", p), on ? textOn : textOff);
}

let sparkTick = 0;
function applyTick(t) {
  state.tick = t;
  state.running = t.running;
  countTo($("#sideRunning"), t.count);
  countTo($("#sideRamRbx"), t.roblox_mb, v => `${fmtInt(v)} MB`);
  countTo($("#sideRamPc"), t.ram_percent, v => `${Math.round(v)}%`);
  countTo($("#pillRam"), t.roblox_mb, v => `${t.count} · ${fmtInt(v)} MB`);
  countTo($("#statJalan"), t.count);
  countTo($("#statRam"), t.roblox_mb);
  setText($("#badge-layar"), String(t.count));
  if (++sparkTick % 2 === 1) {   // grafik RAM: 1 titik tiap ~3 detik
    state.ramHistory.push(t.ram_percent);
    if (state.ramHistory.length > 40) state.ramHistory.shift();
    drawSpark();
  }
  setPill("#pillMirror", t.mirror, "Gerak On", "Gerak Off");
  setPill("#pillClick", t.clicker, "Auto Klik On", "Auto Klik Off");
  setPill("#pillAfk", t.afk, "AFK Aktif", "AFK Off");
  const afkB = $("#badge-afk");
  setText(afkB, t.afk ? "AKTIF" : "MATI");
  afkB.classList.toggle("ok", t.afk);
  const logB = $("#badge-log");
  setText(logB, t.log_errors ? `${t.log_errors} err` : String(t.log_count));
  logB.classList.toggle("err", !!t.log_errors);
  setText($("#badge-hemat"), t.hemat_badge);
  $("#mutexBanner").classList.toggle("hidden", !t.mutex_warn);
  setText($("#mutexText"), t.mutex_warn);

  for (const e of t.events) {
    state.evSince = Math.max(state.evSince, e.id);
    if (e.kind === "toast") toast(e.title, e.msg, e.type, e.ms, [], e.tag || "");
    else if (e.kind === "toast_drop") dropToast(e.tag);
    else if (e.kind === "macro") pageHooks.layar?.onMacro?.(e);
    else if (e.kind === "status") $("#launchStatus").textContent = e.text;
    else if (e.kind === "update") showUpdate(e, true);
    else if (e.kind === "update_progress") onUpdateProgress(e);
  }
  if (t.data_ver !== state.dataVer) refreshData();
  updateRunningMarks();
  pageHooks[state.page]?.tick?.(t);
}

let tickTimer = 0;
async function tickNow() {
  clearTimeout(tickTimer);
  try {
    const t = await api().tick(state.evSince);
    applyTick(t);
  } catch (e) { /* jendela sedang ditutup */ }
  tickTimer = setTimeout(tickNow, document.hidden ? 4000 : document.body.classList.contains("calm") ? 3000 : 1500);
}

let refreshing = false;
async function refreshData() {
  if (refreshing) return;
  refreshing = true;
  try {
    const d = await call("get_data");
    if (d) applyData(d);
  } finally { refreshing = false; }
}

function applyData(d) {
  state.dataVer = d.data_ver;
  state.accounts = d.accounts;
  const uids = new Set(d.accounts.map(a => a.uid));
  for (const u of uids) if (!state.known.has(u)) { state.known.add(u); state.selected.add(u); }   // akun baru: tercentang
  for (const u of [...state.selected]) if (!uids.has(u)) state.selected.delete(u);
  state.teams = d.teams;
  state.favorites = d.favorites;
  $("#badge-favorit").textContent = d.favorites.length;
  renderFavChips();
  renderTeams();
  renderAccounts();
  if (state.mode === "follow") setMode("follow");
  Object.values(pageHooks).forEach(h => h.data?.());
  if (d.accounts.some(a => !a.avatar_url)) loadMissingAvatars();
}

// ---------------- Interaksi ----------------
function bindEvents() {
  $("#nav").addEventListener("click", e => {
    const b = e.target.closest(".nav-btn");
    if (b) switchPage(b.dataset.page);
  });

  document.addEventListener("click", e => {
    if (e.target.closest("#dialog")) return;
    const act = e.target.closest("[data-act]");
    if (act) { ACTIONS[act.dataset.act]?.(); return; }
    const link = e.target.closest("[data-page-link]");
    if (link) { switchPage(link.dataset.pageLink); return; }
    const fav = e.target.closest("[data-fav]");
    if (fav) {
      const f = state.favorites[+fav.dataset.fav];
      if (f) { $("#gameLink").value = f.link; checkGame(); }
      return;
    }
    const tdel = e.target.closest("[data-team-del]");
    if (tdel) { call("delete_team", tdel.dataset.teamDel); return; }
    const team = e.target.closest("[data-team]");
    if (team) { launchTeam(team.dataset.team); return; }
    const card = e.target.closest(".acc");
    if (!card) return;
    const uid = card.dataset.uid;
    const btn = e.target.closest("[data-acc]");
    if (btn) {
      const a = btn.dataset.acc;
      if (a === "play") launchUids([uid]);
      else if (a === "edit") openEditAccount(uid);
      else if (a === "del") deleteAccount(uid);
      else if (a === "note") call("copy_note", uid).then(ok => {
        if (!ok) return;
        $("#launchStatus").textContent = "Catatan / password akun disalin ke clipboard.";
        btn.textContent = "✓ Tersalin";
        setTimeout(() => { btn.textContent = "🔑 ••••••"; }, 1400);
      });
      return;
    }
    state.selected.has(uid) ? state.selected.delete(uid) : state.selected.add(uid);
    card.classList.toggle("sel", state.selected.has(uid));
  });

  $("#modeBar").addEventListener("click", e => {
    const b = e.target.closest("button");
    if (b) setMode(b.dataset.mode);
  });
  $("#btnCheck").onclick = checkGame;
  $("#gameLink").addEventListener("keydown", e => { if (e.key === "Enter") checkGame(); });
  $("#gameLink").addEventListener("input", () => {
    if (state.gameMeta && $("#gameLink").value.trim() !== state.gameLink) {
      state.gameMeta = null;
      $("#gamePreview").classList.add("hidden");
    }
  });

  const pick = on => {
    visibleAccounts().forEach(a => on ? state.selected.add(a.uid) : state.selected.delete(a.uid));
    $$(".acc").forEach(c => c.classList.toggle("sel", state.selected.has(c.dataset.uid)));
  };
  $("#btnAll").onclick = () => pick(true);
  $("#btnNone").onclick = () => pick(false);

  let searchTimer = 0;
  $("#topSearch").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      const txt = $("#topSearch").value.trim();
      if (txt.includes("roblox.com") || /^\d+$/.test(txt)) {
        if (state.query) { state.query = ""; renderAccounts(); }
        if ($("#gameLink").value.trim() !== txt) { $("#gameLink").value = txt; checkGame(); }
        switchPage("beranda");
      } else if (txt.toLowerCase() !== state.query) {
        state.query = txt.toLowerCase();
        renderAccounts();
      }
    }, 300);
  });

  const hero = $("#hero");
  let pending = null;
  hero.addEventListener("mousemove", e => {
    if (!pending) requestAnimationFrame(() => {
      const r = hero.getBoundingClientRect();
      hero.style.setProperty("--mx", `${pending.clientX - r.left}px`);
      hero.style.setProperty("--my", `${pending.clientY - r.top}px`);
      pending = null;
    });
    pending = e;
  });

  window.addEventListener("resize", () => { moveNavInd($(".nav-btn.on")); drawSpark(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) tickNow(); });
  // Saat fokus di Roblox / app lain, animasi berdenyut berhenti supaya laptop tidak ikut terbebani
  const calm = on => document.body.classList.toggle("calm", on);
  window.addEventListener("blur", () => calm(true));
  window.addEventListener("focus", () => calm(false));
  calm(!document.hasFocus());
}

function greeting() {
  const h = new Date().getHours();
  const g = h >= 4 && h < 11 ? "Selamat pagi" : h >= 11 && h < 15 ? "Selamat siang" : h >= 15 && h < 18 ? "Selamat sore" : "Selamat malam";
  return `${g}, siap gas?`;
}

const GUIDE = [
  ["F6", "Auto Klik Multi-Akun", "Nyalakan / matikan klik otomatis bergilir atau turbo tanpa menyentuh mouse."],
  ["F7", "Smart Peek (Zoom Cepat)", "Arahkan kursor ke kotak Tiny AFK lalu tekan F7 untuk membesarkan ke tengah layar, tekan F7 lagi untuk mengecilkan."],
  ["F8", "Gerak Barengan & Tahan Presisi", "Mainkan 1 akun utama dan semua akun lain meniru tombol & klik koordinat relatif secara presisi."],
  ["F9", "Rekam Macro", "Mulai / hentikan rekaman aksi keyboard & mouse di jendela Roblox untuk diputar ulang. Tidak membuka Developer Console Roblox: F6, F8, F9, F10 dan F12 dipegang RbxDeck selama jendela Roblox aktif."],
  ["F10", "Putar Macro", "Putar / hentikan rekaman macro ke akun tujuan yang dipilih di panel Macro."],
  ["F12", "Stop Darurat", "Langsung menghentikan Auto Klik, Gerak Barengan, rekam & putar macro, termasuk tombol yang sedang ditahan."],
];

// ---------------- Pemberitahuan pembaruan ----------------
function showUpdate(u, notify) {
  state.update = u;
  $("#updateCard").classList.remove("hidden");
  $(".sidebar .brand").classList.add("has-update");
  $("#updateVer").textContent = `Update ${u.version} tersedia`;
  if (notify) {
    toast(`RbxDeck ${u.version} sudah ada`, u.notes?.[0] || "Ada versi baru dengan perbaikan & fitur baru.", "ok", 15000,
      [{ label: "Lihat pembaruan", run: openUpdate }], "update");
  }
}

function openUpdate(progress = null) {
  const u = state.update;
  if (!u) return;
  const notes = (u.notes || []).map(n => `<li>${esc(n)}</li>`).join("");
  const busy = !!progress;
  const m = ui.open(`<h3>RbxDeck ${esc(u.version)} sudah ada</h3>
    <p class="dlg-msg">Kamu memakai versi ${esc(state.appVersion || "lama")}. Yang baru:</p>
    ${notes ? `<ul class="upd-notes">${notes}</ul>` : ""}
    <p class="dlg-msg small">Klik <b>Update sekarang</b>: RbxDeck mengunduh versi baru, menutup diri sebentar, lalu terbuka lagi sendiri. Akun, setelan dan macro tidak ikut tertimpa.</p>
    <div class="upd-prog${busy ? "" : " hidden"}" id="updProg"><div class="upd-bar"><i id="updBar"></i></div><span id="updText">${esc(progress?.text || "")}</span></div>
    <div class="dlg-actions"><button class="btn text" id="updWeb">Buka halaman download</button>
    <button class="btn text" data-close>Nanti</button>
    <button class="btn green" id="updGo" autofocus>Update sekarang</button></div>`, { locked: busy });
  $("#updWeb", m.el).onclick = () => { call("open_download"); m.close(); };
  $("#updGo", m.el).onclick = () => startUpdate(false);
  if (busy) { setUpdateBusy(true); onUpdateProgress(progress); }
  return m;
}

function setUpdateBusy(on) {
  ["#updGo", "#updWeb"].forEach(id => { const b = $(id); if (b) b.disabled = on; });
  const go = $("#updGo");
  if (go) go.textContent = on ? "Memperbarui..." : "Update sekarang";
  const close = $("#dialog [data-close]");
  if (close) close.disabled = on;
}

async function startUpdate(closeRoblox) {
  const r = await call("install_update", closeRoblox);
  if (!r) return;
  if (r.browser) { ui._close?.(false); toast("Update", r.msg, "info", 6000); return; }
  if (r.need_close) {
    const ok = await ui.confirm({
      title: "Tutup semua Roblox dulu?",
      msg: `Ada ${r.count} Roblox yang masih jalan. Supaya update bisa dipasang, semua Roblox ditutup dan Jaga AFK dimatikan. Setelah RbxDeck terbuka lagi, akun bisa langsung dibuka kembali.`,
      ok: "Tutup Roblox & Update",
    });
    if (ok) { openUpdate({ stage: "download", pct: 0, text: "Menutup Roblox..." }); startUpdate(true); }
    return;
  }
  if (!r.ok) { toast("Update", r.msg || "Update belum bisa dimulai.", "error", 7000); return; }
  if (!$("#updProg")) openUpdate({ stage: "download", pct: 0, text: "Menyiapkan update..." });
  else { $("#updProg").classList.remove("hidden"); setUpdateBusy(true); }
}

function onUpdateProgress(e) {
  const box = $("#updProg");
  if (e.stage === "error") {
    if (box) { setUpdateBusy(false); $("#updText").textContent = e.text; box.classList.add("err"); }
    toast("Update gagal", `${e.text} Kamu juga bisa update lewat halaman download.`, "error", 9000);
    return;
  }
  if (!box) return;
  box.classList.remove("hidden", "err");
  $("#updBar").style.width = `${Math.max(2, Math.min(100, e.pct || 0))}%`;
  $("#updText").textContent = e.text || "";
}

// Sesi Jaga AFK sebelumnya terputus (laptop restart / RbxDeck tertutup paksa): lanjutkan?
async function offerResume(o) {
  const ago = o.age_min >= 60 ? `${Math.floor(o.age_min / 60)} jam lalu` : o.age_min >= 2 ? `${o.age_min} menit lalu` : "barusan";
  const names = o.names.join(", ") + (o.count > o.names.length ? ` dan ${o.count - o.names.length} lainnya` : "");
  const yes = await ui.confirm({
    title: "Lanjutkan Jaga AFK?",
    msg: `RbxDeck tertutup tanpa tombol Keluar (${ago}) saat sedang menjaga ${o.count} akun: ${names}. Masukkan lagi akun-akun itu ke game yang sama, satu per satu?`,
    ok: "Lanjutkan", cancel: "Tidak",
  });
  const r = await call("resume_answer", !!yes);
  if (!r) return;
  if (yes && r.ok && r.count) toast("Jaga AFK dilanjutkan", `${r.count} akun dimasukkan lagi satu per satu.`, "ok", 6000);
  else if (yes && !r.ok) toast("Jaga AFK", r.msg || "Sesi lama tidak bisa dilanjutkan.", "warn", 6000);
  tickNow();
}

// ---------------- Mulai ----------------
async function boot() {
  const b = await call("get_boot");
  if (!b) return;
  state.evSince = b.log_events_since;
  applyData(b);
  $("#clientCount").textContent = `${b.client_count} terdeteksi`;
  if (b.client_path) $("#clientPath").textContent = `Client Roblox: ${b.client_path}`;
  $("#badge-hemat").textContent = b.hemat_badge;
  setMode("public");
  state.appVersion = b.app_version || "";
  $("#appVer").textContent = state.appVersion ? `v${state.appVersion}` : "";
  if (b.update) showUpdate(b.update, false);
  if (b.notice) setTimeout(() => toast(b.notice.title, b.notice.msg, b.notice.type, 8000), 1200);
  if (b.resume_offer) setTimeout(() => offerResume(b.resume_offer), 1400);
  Object.values(pageHooks).forEach(h => h.boot?.(b));
  switchPage("beranda");
}

// ---------------- Layar pembuka ----------------
// Tampil saat aplikasi dibuka. Garis loading mengikuti tahap nyata (mesin -> akun -> siap).
// Intro logo baru diputar setelah aplikasi siap DAN frame sudah mulus: di detik-detik awal
// WebView2 masih sibuk, animasi yang dimulai saat itu pasti patah-patah.
const Boot = {
  introMs: 1900,        // panjang intro logo sampai tulisan lengkap
  ready: false,
  init() {
    const word = document.getElementById("bootWord");
    if (!word) return;
    word.innerHTML = [...word.textContent].map((c, i) => `<span style="--i:${i}">${c}</span>`).join("");
    const box = document.getElementById("bootParticles");
    let html = "";
    for (let i = 0; i < 14; i++) {
      const r = Math.random;
      html += `<i style="left:${(4 + r() * 92).toFixed(1)}%;--s:${(4 + r() * 5).toFixed(1)}px;` +
        `--d:${(7 + r() * 6).toFixed(1)}s;--delay:${(-r() * 8).toFixed(1)}s;` +
        `--dx:${((r() - 0.5) * 70).toFixed(0)}px;--a:${(0.3 + r() * 0.5).toFixed(2)}"></i>`;
    }
    box.innerHTML = html;
    document.getElementById("boot").addEventListener("click", () => { if (this.ready) this.hide(true); });
    this.step(14, "Menyalakan mesin…");
    setTimeout(() => this.hide(true), 12000);   // pengaman: jangan pernah menutupi aplikasi selamanya
  },
  step(pct, text) {
    const bar = document.getElementById("bootBar");
    if (bar) bar.style.transform = `scaleX(${Math.max(0.02, pct / 100)})`;
    if (text) { const st = document.getElementById("bootStatus"); if (st) st.textContent = text; }
  },
  // Tunggu sampai beberapa frame berturut-turut mulus (maks. maxMs)
  smooth(need = 6, maxMs = 1500) {
    return new Promise(resolve => {
      const t0 = performance.now();
      let last = t0, ok = 0;
      const tick = now => {
        ok = now - last < 24 ? ok + 1 : 0;
        last = now;
        if (ok >= need || now - t0 > maxMs) resolve();
        else requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
  },
  async finish() {
    const el = document.getElementById("boot");
    if (!el || el.classList.contains("out")) return;
    this.step(90, "Menyiapkan tampilan…");
    await this.smooth();          // tampilan aplikasi di belakang sudah tergambar, frame sudah tenang
    el.classList.add("go");
    this.step(100, "Siap");
    this.ready = true;
    await sleep(matchMedia("(prefers-reduced-motion: reduce)").matches ? 300 : this.introMs + 300);
    this.hide();
    await sleep(900);             // tunggu fade selesai baru update status rutin mulai
  },
  hide(now = false) {
    const el = document.getElementById("boot");
    if (!el || el.classList.contains("out")) return;
    el.classList.add("out");
    setTimeout(() => el.remove(), now ? 450 : 800);
  },
};
Boot.init();

async function start() {
  Boot.step(38, "Menyiapkan hotkey & Jaga AFK…");
  bindEvents();
  $("#greeting").textContent = greeting();
  $("#guideRows").innerHTML = GUIDE.map(([k, t, d]) =>
    `<div class="guide-row"><div class="keycap">${k}</div><div><b>${esc(t)}</b><span>${esc(d)}</span></div></div>`).join("");
  for (;;) {
    const r = await call("start");
    if (!r) return;
    if (r.ok) break;
    Boot.hide(true);
    // RbxDeck lama masih jalan: dua-duanya memakai kunci multi-akun, hotkey & Watchdog yang sama
    await new Promise(resolve => {
      const m = ui.open(`<h3>RbxDeck lama masih jalan</h3>
        <p class="dlg-msg">Tutup dulu RbxDeck versi lama (main.py), lalu klik Coba Lagi. Keduanya tidak boleh jalan bersamaan karena memakai kunci multi-akun, hotkey F6–F12 dan Jaga AFK yang sama.</p>
        <div class="dlg-actions"><button class="btn green" id="dlgRetry" autofocus>Coba Lagi</button></div>`, { locked: true });
      $("#dlgRetry", m.el).onclick = () => { m.close(); resolve(); };
    });
    await sleep(300);
  }
  Boot.step(72, "Memuat akun & pengaturan…");
  await boot();
  await Boot.finish();
  tickNow();   // update status rutin baru dimulai setelah layar pembuka selesai (biar intro mulus)
}

window.addEventListener("pywebviewready", start);
