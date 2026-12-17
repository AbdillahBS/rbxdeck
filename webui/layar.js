// RbxDeck — halaman Layar Aktif: atur jendela, Irit/Normal per akun, macro, Gerak Barengan, Sentil & CCTV.
"use strict";

(() => {
  const L = { timer: 0, wins: [], winSig: null, camSig: null, syncQueued: false, active: false };

  const fmtUptime = s => {
    if (s < 60) return "Baru";
    const m = Math.floor(s / 60);
    return m < 60 ? `${m}m` : `${Math.floor(m / 60)}j ${m % 60}m`;
  };
  const label = w => `@${w.username}${w.tag ? ` (${w.tag})` : ""}`;
  const avatarHtml = w => w.avatar_url
    ? `<img src="${esc(w.avatar_url)}" alt="" loading="lazy">`
    : esc((w.username || "RB").slice(0, 2).toUpperCase());
  const subText = w => `RAM ${fmtInt(w.ram_mb)} MB · Aktif ${fmtUptime(w.uptime_s)} · PID ${w.pid}${w.minimized ? " · diperkecil" : ""}`;

  // ---------- Akun Sedang Jalan ----------
  function winCard(w) {
    const badge = !w.irit && w.is_main
      ? `<span class="tag gold">★ Akun Utama</span>`
      : w.irit ? `<span class="tag green">Irit</span>` : `<span class="tag slate">Normal</span>`;
    return `<div class="win${w.is_main ? " main" : ""}" data-hwnd="${w.hwnd}" data-pid="${w.pid}" data-uid="${esc(w.uid)}">
      <div class="win-top">
        <div class="avatar">${avatarHtml(w)}</div>
        <div class="names">
          <div class="win-title">Roblox — ${esc(label(w))} ${badge}</div>
          <div class="win-sub" data-sub>${subText(w)}</div>
        </div>
      </div>
      <div class="win-act">
        <button class="btn" data-w="trim">Bersihkan</button>
        <button class="btn text${w.irit ? " on" : ""}" data-w="irit" title="Prioritas rendah + hemat daya">Irit</button>
        <button class="btn text${w.irit ? "" : " on"}" data-w="normal" title="Kecepatan penuh; akun ini jadi ★ Akun Utama">Normal</button>
        <span class="gap"></span>
        <button class="btn" data-w="big">Besarkan</button>
        <button class="btn text" data-w="mini">Mini</button>
        <button class="btn text" data-w="afk">Kecil AFK</button>
        <button class="btn" data-focus="${w.hwnd}">Lihat</button>
        <button class="btn text" data-w="rename">Ganti Nama</button>
        <span class="spacer"></span>
        <button class="btn danger" data-w="close">Tutup</button>
      </div>
    </div>`;
  }

  function renderWindows(list) {
    $("#winCount").textContent = list.length;
    const sig = list.map(w => [w.hwnd, w.username, w.tag, w.irit, w.is_main, w.minimized, !!w.avatar_url].join(":")).join("|");
    if (sig !== L.winSig) {
      L.winSig = sig;
      $("#winList").innerHTML = list.length
        ? list.map(winCard).join("")
        : `<div class="empty">Belum ada akun Roblox yang sedang berjalan.</div>`;
    } else {
      list.forEach(w => {
        const el = $(`.win[data-hwnd="${w.hwnd}"] [data-sub]`);
        if (el) el.textContent = subText(w);
      });
    }
  }

  async function winAction(btn) {
    const card = btn.closest(".win");
    const hwnd = +card.dataset.hwnd, pid = +card.dataset.pid, uid = card.dataset.uid;
    const w = L.wins.find(x => x.hwnd === hwnd);
    switch (btn.dataset.w) {
      case "trim": await call("trim_pid", pid); toast("Bersihkan", `RAM ${w ? label(w) : `PID ${pid}`} dirapikan.`, "ok"); break;
      case "irit": await call("set_power", pid, "irit"); break;
      case "normal": await call("set_power", pid, "normal"); break;
      case "big": await call("resize_window", hwnd, 800, 600, true); break;
      case "mini": await call("resize_window", hwnd, 480, 320, false); break;
      case "afk": await call("resize_window", hwnd, 255, 175, false); break;
      case "rename": {
        const name = await ui.prompt({ title: "Ganti Nama Jendela", label: "Label / Nama Jendela Baru:", value: w?.tag || "" });
        if (name && name.trim()) await call("rename_window", hwnd, uid, name.trim());
        break;
      }
      case "close": await call("close_pid", pid); break;
    }
    setTimeout(loadWindows, btn.dataset.w === "close" ? 400 : 60);
  }

  async function closeAll() {
    const n = L.wins.length || state.tick?.count || 0;
    if (!n) { toast("Tutup Semua", "Belum ada jendela Roblox yang berjalan.", "info"); return; }
    if (!await ui.confirm({ title: "Tutup Semua Akun", msg: `Tutup semua ${n} jendela Roblox yang sedang berjalan?`, ok: "Tutup semua", danger: true })) return;
    await call("close_all");
    setTimeout(loadWindows, 450);
  }

  // ---------- CCTV ----------
  function renderCctv(list) {
    const sig = list.map(w => [w.hwnd, w.username, w.tag, w.minimized].join(":")).join("|");
    if (sig === L.camSig) return;
    L.camSig = sig;
    $("#cctvGrid").innerHTML = list.length
      ? list.map(w => `<div class="cam">
          <div class="cam-head"><span>● ${esc(label(w))}</span><button class="btn" data-focus="${w.hwnd}">Fokus</button></div>
          <div class="cam-view" data-focus="${w.hwnd}" ${w.minimized ? "" : `data-cam="${w.hwnd}"`}>${
            w.minimized ? "Jendela diperkecil ke taskbar.<br>Klik untuk munculkan." : "Memuat gambar..."}</div>
        </div>`).join("")
      : `<div class="empty">Belum ada jendela Roblox aktif untuk dipantau.</div>`;
    queueSync();
  }

  // posisi tile dikirim ke Python (1x per frame) supaya gambar DWM menempel tepat di kotaknya
  function queueSync() {
    if (L.syncQueued || !L.active) return;
    L.syncQueued = true;
    requestAnimationFrame(() => {
      L.syncQueued = false;
      if (!L.active) return;
      const r = $("#layarScroll").getBoundingClientRect();
      const blocked = !$("#overlay").classList.contains("hidden");   // dialog terbuka: gambar DWM jangan menutupinya
      const tiles = blocked ? [] : $$("[data-cam]").map(el => {
        const b = el.getBoundingClientRect();
        return { hwnd: +el.dataset.cam, box: [b.left, b.top, b.right, b.bottom] };
      });
      api().cctv_sync({ dpr: window.devicePixelRatio || 1, clip: [r.left, r.top, r.right, r.bottom], tiles });
    });
  }

  async function loadWindows() {
    try {
      const list = await api().get_windows();
      if (!L.active) return;
      L.wins = list;
      renderWindows(list);
      renderCctv(list);
    } catch (e) { /* jendela sedang ditutup */ }
  }

  // ---------- Macro, Auto Klik, Gerak Barengan, Sentil ----------
  function setInput(key, value) { call("set_input", { [key]: value }); }

  function fillPresets(list, pick) {
    $("#macroPresets").innerHTML = (list.length ? list : ["(Preset Kosong)"]).map(v => `<option>${esc(v)}</option>`).join("");
    if (pick) $("#macroPresets").value = pick;
  }

  async function openTargetPicker() {
    const d = await call("get_macro_targets");
    if (!d) return;
    if (!d.wins.length) { toast("Pilih Akun Macro", "Belum ada jendela Roblox aktif.", "info"); return; }
    const m = ui.open(`<h3>Pilih Akun yang Dijalankan Macro</h3>
      <p class="dlg-msg small">Akun yang tidak dicentang tetap bebas kamu mainkan manual.</p>
      <div class="pick-list">${d.wins.map(w => `<label class="cb big"><input type="checkbox" value="${w.hwnd}" ${w.on ? "checked" : ""}><i></i>${esc(w.label)}</label>`).join("")}</div>
      <div class="dlg-actions"><button class="btn text" data-close>Batal</button><button class="btn green" id="dlgOk">Terapkan Target</button></div>`);
    $("#dlgOk", m.el).onclick = async () => {
      const chosen = $$("input:checked", m.el).map(i => +i.value);
      const n = await call("set_macro_targets", chosen);
      $("#macroTarget").value = "selected";
      $("#btnMacroPick").textContent = `🎯 (${n})`;
      m.close(true);
    };
  }

  async function deleteMacro(name) {
    if (!name || name === "(Preset Kosong)") { toast("Hapus Macro", "Belum ada macro yang dipilih.", "info"); return; }
    if (!await ui.confirm({ title: "Hapus Macro", msg: `Hapus rekaman "${name}"? File-nya dihapus permanen.`, ok: "Hapus", danger: true })) return;
    const r = await call("delete_macro", name);
    if (!r) return;
    fillPresets(r.presets);
    toast("Hapus Macro", r.msg, r.ok ? "ok" : "error");
  }

  async function renameMacro(name) {
    const nn = await ui.prompt({ title: "Ganti Nama Macro", label: "Nama baru", value: name, placeholder: "misal: Auto Serang Boss" });
    if (!nn || !nn.trim() || nn.trim() === name) return;
    const r = await call("rename_macro", name, nn.trim());
    if (!r) return;
    if (r.ok) fillPresets(r.presets, r.name);
    toast("Ganti Nama Macro", r.msg, r.ok ? "ok" : "error");
  }

  // Rekaman baru otomatis tersimpan: kabari + beri jalan pintas hapus / ganti nama
  function onMacro(e) {
    if (e.action !== "saved") return;
    fillPresets(e.presets, e.name);
    toast("💾 Rekaman tersimpan", `${e.count} aksi · "${e.name}". Salah rekam? Hapus saja.`, "ok", 15000, [
      { label: "Ganti nama", run: () => renameMacro(e.name) },
      { label: "Hapus", danger: true, run: () => deleteMacro(e.name) },
    ]);
  }

  function toggleClicker() {
    return call("toggle_clicker", { clicker_action: $("#acAction").value, clicker_ms: $("#acMs").value }).then(tickNow);
  }

  function applyInputState(t) {
    const rec = $("#btnRec"), play = $("#btnPlay"), mir = $("#btnMirror"), nud = $("#btnNudge"), clk = $("#btnClicker");
    rec.textContent = t.recording ? "⏹ Stop Rekam [F9]" : "⏺ Rekam [F9]";
    rec.classList.toggle("dark", t.recording);
    play.textContent = t.playback ? "⏹ Stop Putar [F10]" : "▶ Putar [F10]";
    play.className = `btn sm ${t.playback ? "amber" : "green"}`;
    mir.textContent = t.mirror ? "● Aktif [F8]" : "Aktifkan [F8]";
    mir.className = `btn sm ${t.mirror ? "green" : "blue"}`;
    nud.textContent = t.nudge ? "Stop Sentil" : "Mulai Sentil";
    nud.className = `btn sm ${t.nudge ? "amber" : "blue"}`;
    clk.textContent = t.clicker ? "⏹ Stop Auto Klik [F6]" : "Toggle Auto Klik [F6]";
    clk.className = `btn sm ${t.clicker ? "amber" : "green"}`;
    $("#macroStatus").textContent = t.macro_status;
    $("#nudgeStatus").textContent = t.nudge_status;
  }

  function startLoop() {
    clearInterval(L.timer);
    L.timer = setInterval(() => { if (!document.hidden) loadWindows(); }, 2000);
  }

  pageHooks.layar = {
    toggleClicker,
    onMacro,
    closeAll,
    boot(b) {
      const opts = arr => arr.map(v => `<option>${esc(v)}</option>`).join("");
      fillPresets(b.macro_presets);
      $("#acAction").innerHTML = opts(b.auto_click_actions);
      $("#nudgeKey").innerHTML = opts(b.nudge_keys);
      // isi kontrol sesuai pengaturan mesin (sama dengan bawaan versi lama)
      const inp = b.input;
      $$("[data-inp]").forEach(el => {
        const v = inp[el.dataset.inp];
        if (v === undefined) return;
        if (el.type === "checkbox") el.checked = !!v; else el.value = v;
      });
      $("#macroTarget").value = inp.target;
      if (inp.targets) $("#btnMacroPick").textContent = `🎯 (${inp.targets})`;

      $$("[data-inp]").forEach(el => el.addEventListener("change", () =>
        setInput(el.dataset.inp, el.type === "checkbox" ? el.checked : el.value)));
      $("#macroTarget").onchange = e => {
        if (e.target.value === "selected") openTargetPicker();
        else setInput("target", e.target.value);
      };
      $("#btnMacroPick").onclick = openTargetPicker;
      $("#btnMacroSave").onclick = async () => {
        if (!await call("has_recording")) {
          toast("Rekaman Kosong", "Rekam aksi dulu dengan tombol Rekam [F9] sebelum menyimpan.", "warn");
          return;
        }
        const name = await ui.prompt({ title: "Simpan Macro", label: "Nama Preset Macro", placeholder: "misal: Auto Mancing" });
        if (!name || !name.trim()) return;
        const r = await call("save_macro", name.trim());
        if (!r) return;
        toast("Simpan Macro", r.msg, r.ok ? "ok" : "error");
        if (r.ok) fillPresets(r.presets, name.trim());
      };
      $("#btnMacroDel").onclick = () => deleteMacro($("#macroPresets").value);
      $("#macroPresets").onchange = async e => {
        if (e.target.value === "(Preset Kosong)") return;
        const r = await call("load_macro", e.target.value);
        if (r) toast("Preset Macro", r.msg, r.ok ? "ok" : "error");
      };
      $("#btnRec").onclick = () => call("toggle_record").then(tickNow);
      $("#btnPlay").onclick = () => call("toggle_play").then(tickNow);
      $("#btnStopAll").onclick = () => call("stop_all").then(tickNow);
      $("#btnMirror").onclick = () => call("toggle_mirror").then(tickNow);
      $("#btnClicker").onclick = toggleClicker;
      $("#btnNudge").onclick = () => call("toggle_nudge", { nudge_key: $("#nudgeKey").value, nudge_s: $("#nudgeSec").value }).then(tickNow);

      $("#clickerSeg").addEventListener("click", e => {
        const btn = e.target.closest("button");
        if (!btn) return;
        $$("#clickerSeg button").forEach(x => x.classList.toggle("on", x === btn));
        $("#panelMacro").classList.toggle("hidden", btn.dataset.sub !== "macro");
        $("#panelQuick").classList.toggle("hidden", btn.dataset.sub !== "quick");
        queueSync();   // tinggi kartu berubah: tile CCTV di bawahnya ikut bergeser
      });

      $$("[data-layout]").forEach(b => b.onclick = async () => {
        await call("layout", b.dataset.layout);
        setTimeout(loadWindows, 300);
      });
      $("#winList").addEventListener("click", e => {
        const b = e.target.closest("[data-w]");
        if (b) winAction(b);
      });
      $("#btnWinRefresh").onclick = loadWindows;
      $("#btnCctvRefresh").onclick = () => { L.camSig = null; loadWindows(); };

      document.addEventListener("click", async e => {
        const f = e.target.closest("[data-focus]");
        if (!f || e.target.closest("#dialog")) return;
        const ok = await call("focus_window", +f.dataset.focus);
        if (ok === false) { toast("Jendela tidak ditemukan", "Jendela Roblox ini sudah tertutup.", "warn"); loadWindows(); }
      });

      $("#layarScroll").addEventListener("scroll", queueSync, { passive: true });
      $('.page[data-page="layar"]').addEventListener("animationend", queueSync);
      window.addEventListener("resize", queueSync);
      new ResizeObserver(queueSync).observe($("#layarScroll"));
      new ResizeObserver(queueSync).observe($("#cctvGrid"));
      new MutationObserver(queueSync).observe($("#overlay"), { attributes: true, attributeFilter: ["class"] });
      document.addEventListener("visibilitychange", () => {
        if (!L.active) return;
        if (document.hidden) api().cctv_clear(); else { L.camSig = null; loadWindows(); }
      });
    },
    enter() {
      L.active = true;
      L.camSig = null;
      if (state.tick) applyInputState(state.tick);
      loadWindows();
      startLoop();
    },
    leave() {
      L.active = false;
      clearInterval(L.timer);
      api().cctv_clear();   // gambar DWM digambar di atas halaman: wajib dilepas saat pindah halaman
    },
    tick(t) { applyInputState(t); },
  };
})();
