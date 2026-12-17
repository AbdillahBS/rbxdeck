// RbxDeck — halaman Mode Hemat: profil FPS, Mode Ultimate, Batas CPU, Mode Dingin, VGA, gelombang & RAM.
"use strict";

(() => {
  const H = { timer: 0, profiles: [], active: false };
  const BTN = { standar: "white", ringan: "white", hemat: "amber", kentang: "green" };
  const NUM = { standar: 1, ringan: 2, hemat: 3, kentang: 4 };
  const GPU_NAME = { auto: "Otomatis", igpu: "Hemat Daya (iGPU)", dgpu: "Performa Tinggi (dGPU)" };

  const profileOf = key => H.profiles.find(p => p.key === key);
  const shortName = key => ({ standar: "Biasa", ringan: "Ringan", hemat: "Hemat", kentang: "Super Kentang", ultimate: "Ultimate" }[key] || key);
  const descOf = p => [
    `${p.fps} FPS`,
    p.fps >= 60 ? "Grafik Asli" : "Grafik Rendah",
    p.cpu_cap ? "Batas CPU 35%" : "",
    p.mute ? "Bisu" : "",
  ].filter(Boolean).join(" · ");

  function renderPresets(active) {
    $("#presets").innerHTML = H.profiles.filter(p => p.key !== "ultimate").map(p => `
      <div class="preset${p.key === active ? " on" : ""}">
        ${p.key === active ? '<span class="tag green now">AKTIF</span>' : ""}
        <b>${NUM[p.key]}. ${esc(shortName(p.key))}</b>
        <span>${esc(descOf(p))}</span>
        <button class="btn ${BTN[p.key]}" data-preset="${p.key}">Pakai</button>
      </div>`).join("");
    $("#ultBanner").classList.toggle("on", active === "ultimate");
  }

  const chip = (cls, text) => `<span class="lchip ${cls}">${esc(text)}</span>`;

  function renderLive(d) {
    $("#hmRamPc").textContent = `${d.ram_used_gb} / ${d.ram_total_gb} GB`;
    $("#hmRamPcSub").textContent = `Terpakai ${d.ram_percent}%`;
    const bar = $("#hmRamBar");
    bar.style.width = `${d.ram_percent}%`;
    bar.style.background = d.ram_percent >= 90 ? "var(--red)" : d.ram_percent >= 80 ? "var(--amber)" : "var(--accent)";
    $("#hmRamRbx").textContent = `${fmtInt(d.roblox_mb)} MB`;
    $("#hmRamRbxSub").textContent = `${d.roblox_count} akun jalan · bersih terakhir ${d.last_trim}`;
    const cpu = $("#hmCpu");
    cpu.textContent = d.cpu_metric.text;
    cpu.className = d.cpu_metric.cls;
    $("#hmCpuSub").textContent = d.cpu_metric.sub;
    $("#hmFps").textContent = d.fps_cap == null ? "?" : d.fps_cap <= 0 ? "Tanpa batas" : `${d.fps_cap} FPS`;
    $("#btnCpuCap").classList.toggle("on-amber", d.cpu_cap);
    $("#btnCpuCap").textContent = d.cpu_cap ? `Batas CPU ${d.cpu_cap_pct}% · ON` : "Batas CPU 35%";

    // saklar selalu mengikuti keadaan asli mesin
    $("#swTrim").checked = d.autotrim;
    $("#swJunk").checked = d.autojunk;
    $("#swCool").checked = d.cooling;
    if (d.cooling) $("#coolPct").value = String(d.cool_pct);
    $("#swCores").checked = d.cores;

    // yang benar-benar berlaku
    if (!H.profiles.length) return;   // daftar profil belum termuat
    const p = profileOf(d.profile) || profileOf("standar");
    const chips = [chip("ok", d.ultimate ? "Berlaku: Mode Ultimate" : `Berlaku: ${shortName(p.key)} (${p.fps} FPS)`)];
    const remembered = p.key !== "standar" && !d.ultimate && !d.session_profile;
    if (remembered) {
      chips.push(chip("warn", "Diingat dari sesi lalu: Irit, Batas CPU & Bisukan belum aktif (klik Pakai lagi)"));
    }
    if (d.fps_cap == null) chips.push(chip("warn", "Batas FPS tidak terbaca"));
    else if (d.fps_cap === p.fps) chips.push(chip("ok", `Batas FPS ${d.fps_cap} ✓`));
    else chips.push(chip("warn", `Batas FPS ${d.fps_cap} (profil minta ${p.fps})`));

    if (!d.roblox_count) {
      chips.push(chip("off", "Belum ada Roblox jalan"));
    } else {
      const target = d.roblox_count - d.main_count;     // Akun Utama sengaja tetap Normal & bersuara
      const mainNote = d.main_count ? ` (+${d.main_count} Akun Utama tetap Normal)` : "";
      if ((p.key === "standar" && !d.ultimate) || remembered) chips.push(chip("off", `Irit ${d.irit_count}/${d.roblox_count} akun`));
      else if (d.irit_count >= target) chips.push(chip("ok", `Irit ${d.irit_count}/${target} akun${mainNote}`));
      else chips.push(chip("warn", `Irit ${d.irit_count}/${target} akun — akun baru diatur ±15 detik setelah terbuka`));
      if (d.audio_active) chips.push(chip("ok", `Bisu ${d.muted} akun${d.main_count ? " (Akun Utama bersuara)" : ""}`));
    }
    if (d.cpu_cap) chips.push(chip("ok", `Batas CPU ${d.cpu_cap_pct}% di ${d.capped} akun`));
    if (d.cores) chips.push(chip("ok", "4 core disisakan"));
    if (d.cooling_real) chips.push(chip("ok", `Mode Dingin maks ${d.cooling_real}%`));
    else chips.push(chip("off", "Mode Dingin mati"));
    if (d.autotrim) chips.push(chip("ok", `Bersih RAM otomatis (RAM ≥ ${d.trim_threshold}%)`));
    else chips.push(chip("off", "Bersih RAM otomatis mati"));
    if (d.autojunk) chips.push(chip("ok", "Hapus sampah otomatis"));
    $("#hmLive").innerHTML = chips.join("");
    renderPresets(d.ultimate ? "ultimate" : p.key);
  }

  const junkText = j => `Sampah Roblox saat ini: ${fmtInt(j.mb)} MB (${fmtInt(j.files)} file` +
    (j.old_versions ? ` + ${j.old_versions} folder versi lama)` : ")");

  function renderStatic(d) {
    H.profiles = d.profiles;
    $("#hmHw").textContent = d.hardware;
    $("#hmJunk").textContent = junkText(d.junk);
    const pf = d.pagefile;
    const lega = pf.status === "LEGA";
    $("#pfBadge").textContent = pf.status;
    $("#pfBadge").className = `tag ${lega ? "green" : "amber"}`;
    $(".pf-box").classList.toggle("tight", !lega);
    $("#pfDrives").textContent = pf.drives.map(x => `${x.letter} ${x.free_gb} GB kosong`).join(" · ");
    $("#pfDesc").textContent = `Ruang cadangan saat ini ${pf.pagefile_gb} GB. Bisa diperluas 1 klik ke Drive ${pf.best_drive} (16–32 GB) biar lancar 20+ akun.`;
    $("#pfBtn").textContent = `Perluas ke Drive ${pf.best_drive} (16–32 GB) — 1 Klik`;
    showGpu(d.gpu_pref);
    const w = d.wave;
    $("#swWave").checked = w.on;
    $("#waveSize").value = String(w.size);
    $("#wavePause").value = String(Math.round(w.pause));
    $("#waveAction").value = w.action;
  }

  function showGpu(pref) {
    $("#gpuSel").value = pref;
    $("#gpuNow").textContent = `Sekarang: ${GPU_NAME[pref]}.`;
  }

  async function reload() {
    try {
      const d = await api().get_hemat();
      if (!H.active) return;
      renderStatic(d);
      renderLive(d);
    } catch (e) { /* jendela sedang ditutup */ }
  }

  async function tick() {
    if (!H.active || document.hidden) return;
    try { renderLive(await api().get_hemat_live()); } catch (e) { /* jendela sedang ditutup */ }
  }

  // Setelah profil diterapkan: tawarkan buka ulang akun (FPS & grafik hanya dibaca Roblox saat jendela baru dibuka)
  async function afterProfile(r, title) {
    if (!r) return;
    if (!r.ok) { ui.alert({ title: "Mode Hemat", msg: r.msg }); return; }
    tick();
    if (!r.restartable.length) {
      await ui.alert({ title, msg: `${r.msg}\n\n${r.applied}` });
      return;
    }
    const names = r.restartable.map(x => `@${x.username}`).join(", ");
    const yes = await ui.confirm({
      title: "Terapkan FPS Sekarang?",
      msg: `${r.msg}\n\n${r.applied}\n\nBatas FPS & kualitas grafik hanya dibaca Roblox saat jendela baru dibuka. ` +
        `Buka ulang ${r.restartable.length} akun yang sedang jalan sekarang? (${names}; bergiliran, otomatis masuk ke game yang sama)`,
      ok: "Buka ulang sekarang", cancel: "Nanti saja",
    });
    if (yes) {
      await call("restart_for_profile", r.restartable.map(x => x.uid), r.mode);
      toast("Mode Hemat", `Membuka ulang ${r.restartable.length} akun bergiliran...`, "info");
    }
  }

  pageHooks.hemat = {
    boot(b) {
      $("#badge-hemat").textContent = b.hemat_badge;
      $("#presets").addEventListener("click", async e => {
        const btn = e.target.closest("[data-preset]");
        if (!btn) return;
        btn.disabled = true;
        const r = await call("apply_preset", btn.dataset.preset);
        btn.disabled = false;
        afterProfile(r, "Mode Hemat Diterapkan");
      });
      $("#btnUltimate").onclick = async e => {
        const b = e.currentTarget;
        b.disabled = true; b.textContent = "Mengaktifkan...";
        const r = await call("activate_ultimate");
        b.disabled = false; b.textContent = "⚡ Aktifkan Mode Ultimate";
        await reload();
        afterProfile(r, "Mode Ultimate Aktif");
      };
      $("#btnCpuCap").onclick = async () => {
        const r = await call("toggle_cpu_cap");
        if (r) toast("Batas CPU Roblox", r.msg, r.ok ? "ok" : "warn", 5000);
        tick();
      };
      $("#pfBtn").onclick = async () => {
        const r = await call("expand_pagefile");
        if (r) toast("Ruang Cadangan RAM", r.msg, r.ok ? "ok" : "warn", 7000);
        setTimeout(reload, 2000);
      };
      $("#btnJunk").onclick = async () => {
        const r = await call("clean_junk");
        if (!r) return;
        $("#hmJunk").textContent = junkText(r.junk);
        ui.alert({ title: "Hapus Sampah Game", msg: r.files
          ? `Berhasil membersihkan ${fmtInt(r.files)} sampah (${fmtInt(r.mb)} MB).`
          : "Tidak ada sampah yang bisa dihapus sekarang. File yang sedang dipakai Roblox sengaja dilewati." });
      };
      $("#btnGpu").onclick = async () => {
        const r = await call("set_gpu", $("#gpuSel").value);
        if (!r) return;
        toast("Kartu Grafis", r.msg, r.ok ? "ok" : "warn", 5000);
        showGpu(r.gpu_pref);
      };
      $("#swTrim").onchange = async e => { e.target.checked = await call("set_autotrim", e.target.checked); tick(); };
      $("#swJunk").onchange = async e => { e.target.checked = await call("set_autojunk", e.target.checked); tick(); };
      const cooling = async () => {
        const r = await call("set_cooling", $("#swCool").checked, +$("#coolPct").value);
        if (!r) return;
        $("#swCool").checked = r.active;   // saklar mengikuti status asli power plan
        toast("Mode Dingin", r.msg, r.ok ? "ok" : "error", 5000);
        tick();
      };
      $("#swCool").onchange = cooling;
      $("#coolPct").onchange = () => { if ($("#swCool").checked) cooling(); };
      $("#swCores").onchange = async e => {
        const r = await call("set_core_reserve", e.target.checked);
        if (!r) return;
        e.target.checked = r.active;
        toast("Sisakan Tenaga", r.msg, e.target.checked ? "ok" : "info", 5000);
      };
      const wave = () => call("set_wave", {
        on: $("#swWave").checked, size: $("#waveSize").value, pause: $("#wavePause").value, action: $("#waveAction").value,
      });
      ["#swWave", "#waveSize", "#wavePause", "#waveAction"].forEach(s => $(s).addEventListener("change", wave));
    },
    enter() {
      H.active = true;
      reload();
      clearInterval(H.timer);
      H.timer = setInterval(tick, 3000);
    },
    leave() {
      H.active = false;
      clearInterval(H.timer);
    },
  };
})();
