// RbxDeck — halaman Jaga AFK: masuk lagi otomatis, Anti-Kick, restart bergilir, jadwal berhenti & log Watchdog.
"use strict";

(() => {
  const A = { timer: 0, active: false, filter: "all", data: null, logSig: "" };

  function renderLog() {
    const d = A.data;
    if (!d) return;
    const list = A.filter === "all" ? d.log : d.log.filter(e => e.level === A.filter);
    const last = list[list.length - 1];
    const sig = `${A.filter}|${list.length}|${last ? last.time + last.msg : ""}`;
    if (sig === A.logSig) return;          // tidak ada baris baru: jangan ganggu posisi scroll / pilihan teks
    A.logSig = sig;
    const box = $("#afkLog");
    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 24;
    box.innerHTML = list.length
      ? list.map(e => `<div class="ln ${e.level}"><span class="t">${esc(e.time)}</span><span>${esc(e.msg)}</span></div>`).join("")
      : `<div class="empty">${A.filter === "all" ? "Log Watchdog siap memantau..." : "Tidak ada catatan jenis ini di sesi ini."}</div>`;
    if (atBottom || !box.dataset.seen) { box.scrollTop = box.scrollHeight; box.dataset.seen = "1"; }
  }

  function render(d) {
    A.data = d;
    const on = d.auto_rejoin || d.anti_kick;
    const st = $("#afkStatus");
    st.classList.toggle("on", on);
    const parts = [d.auto_rejoin ? "masuk lagi otomatis" : "", d.anti_kick ? `Anti-Kick tiap ${d.ak_min} menit` : ""].filter(Boolean);
    st.innerHTML = on
      ? `<i class="dot"></i>Jaga AFK aktif <span>· ${esc(parts.join(" + "))}${d.stop_at ? ` · berhenti otomatis ${esc(d.stop_at)}` : ""}</span>`
      : `<i class="dot"></i>Jaga AFK mati <span>· nyalakan dengan tombol Simpan &amp; Nyalakan, atau saklar di bawah</span>`;

    $("#afRejoin").textContent = d.auto_rejoin ? "AKTIF" : "MATI";
    $("#afRejoin").className = d.auto_rejoin ? "green" : "";
    $("#afRejoinSub").textContent = `${d.rejoin_count} masuk ulang${d.rejoin_fail ? ` · ${d.rejoin_fail} gagal` : ""}`;
    $("#afRejoinSub").style.color = d.rejoin_fail ? "#fb7185" : "";
    $("#afDc").textContent = `${d.disconnects} kejadian`;
    $("#afDcSub").textContent = "Error 277 / 268 / DC";
    $("#afKick").textContent = d.anti_kick ? "AKTIF" : "MATI";
    $("#afKick").className = d.anti_kick ? "green" : "";
    $("#afKickSub").textContent = `${d.antikick_count} gerakan${d.antikick_last ? ` · terakhir ${d.antikick_last}` : ""}`;
    $("#afSched").textContent = d.stop_at || "Siap";
    $("#afSchedSub").textContent = `${d.rolling_count} restart berkala`;
    $("#stopNote").textContent = d.stop_at ? `Semua akun berhenti dijaga pukul ${d.stop_at}.` : "";
    $("#afkLogNote").textContent = `· ${d.log.length} catatan terakhir sesi ini`;

    // kontrol mengikuti keadaan asli Watchdog (jangan ganggu kalau sedang dipilih)
    $$("[data-afk]").forEach(el => {
      if (el === document.activeElement && el.tagName === "SELECT") return;
      const v = d[el.dataset.afk];
      if (el.type === "checkbox") el.checked = !!v;
      else el.value = String(el.dataset.afk === "rolling" ? Math.round(v) : v);
    });
    renderLog();
  }

  async function load() {
    if (!A.active || document.hidden) return;
    try { render(await api().get_afk()); } catch (e) { /* jendela sedang ditutup */ }
  }

  pageHooks.afk = {
    boot() {
      $("#afkFilter").addEventListener("click", e => {
        const b = e.target.closest("button");
        if (!b) return;
        A.filter = b.dataset.f;
        $$("#afkFilter button").forEach(x => x.classList.toggle("on", x === b));
        $("#afkLog").dataset.seen = "";
        renderLog();
      });
      $$("[data-afk]").forEach(el => el.addEventListener("change", async () => {
        const key = el.dataset.afk;
        const val = el.type === "checkbox" ? el.checked : key === "ak_mode" ? el.value : +el.value;
        const d = await call("set_afk", { [key]: val });
        if (d) render(d);
        tickNow();
      }));
      $("#btnAfkAll").onclick = async () => {
        const d = await call("enable_all_afk");
        if (!d) return;
        render(d);
        toast("Jaga AFK", "Masuk lagi otomatis & Anti-Kick dinyalakan.", "ok");
        tickNow();
      };
      $("#btnTestKick").onclick = async () => {
        const n = await call("test_antikick");
        toast("Tes Anti-Kick", n ? `Gerakan Anti-Kick dikirim ke ${n} akun.` : "Belum ada jendela Roblox yang bisa digerakkan.", n ? "ok" : "info");
        load();
      };
      $("#btnStopApply").onclick = async () => {
        const d = await call("set_stop_hours", +$("#stopHours").value);
        if (!d) return;
        render(d);
        toast("Jadwal Berhenti", d.stop_at ? `Jaga AFK berhenti otomatis pukul ${d.stop_at}.` : "Jadwal berhenti dimatikan.", "ok");
      };
    },
    enter() {
      A.active = true;
      load();
      clearInterval(A.timer);
      A.timer = setInterval(load, 3000);
    },
    leave() {
      A.active = false;
      clearInterval(A.timer);
    },
  };
})();
