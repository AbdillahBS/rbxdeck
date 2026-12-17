// RbxDeck — halaman Riwayat Log & Diagnosa Error (catatan sesi ini; juga ditulis ke romanager.log).
"use strict";

(() => {
  const G = { filter: "ALL", logs: [], sig: "", active: false, lastCount: -1 };

  const filtered = () => G.filter === "ALL" ? G.logs
    : G.filter === "ERROR" ? G.logs.filter(e => e.level === "ERROR")
    : G.logs.filter(e => e.source === G.filter);

  function render() {
    const list = filtered();
    const errs = G.logs.filter(e => e.level === "ERROR").length;
    const sum = $("#logSummary");
    sum.textContent = `${G.logs.length} catatan · ${errs} error`;
    sum.style.color = errs ? "#f87171" : "";
    const last = list[list.length - 1];
    const sig = `${G.filter}|${list.length}|${last ? last.time + last.msg : ""}`;
    if (sig === G.sig) return;
    G.sig = sig;
    const box = $("#logBox");
    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 24;
    box.innerHTML = list.length
      ? list.map(e => `<div class="ln ${["ERROR", "OK", "WARN"].includes(e.level) ? e.level : "INFO"}"><span class="t">${esc(e.time)}</span><span class="lv">${esc(e.level)}</span><span class="src">${esc(e.source)}</span><span>${esc(e.msg)}</span></div>`).join("")
      : `<div class="empty">Belum ada catatan log untuk filter ini.</div>`;
    if (atBottom || !box.dataset.seen) { box.scrollTop = box.scrollHeight; box.dataset.seen = "1"; }
  }

  async function load() {
    const logs = await call("get_logs");
    if (!logs) return;
    G.logs = logs;
    render();
  }

  pageHooks.log = {
    boot() {
      $("#logFilter").addEventListener("click", e => {
        const b = e.target.closest("button");
        if (!b) return;
        G.filter = b.dataset.f;
        $$("#logFilter button").forEach(x => x.classList.toggle("on", x === b));
        $("#logBox").dataset.seen = "";
        render();
      });
      $("#btnLogCopy").onclick = async () => {
        if (await call("copy_logs", G.filter)) {
          const sum = $("#logSummary");
          sum.textContent = "Log tersalin ke clipboard!";
          sum.style.color = "var(--accent-hi)";
          setTimeout(render, 1600);
        }
      };
      $("#btnLogExport").onclick = async () => {
        const path = await call("export_logs");
        if (path) ui.alert({ title: "Simpan Log", msg: `Riwayat log berhasil disimpan ke:\n${path}` });
      };
      $("#btnLogClear").onclick = async () => {
        await call("clear_logs");
        G.sig = "";
        load();
        tickNow();
      };
    },
    enter() { G.active = true; G.lastCount = -1; load(); },
    leave() { G.active = false; },
    tick(t) {
      // muat ulang hanya kalau ada catatan baru (atau log dibersihkan)
      const s = `${t.log_seq}|${t.log_count}`;
      if (s !== G.lastCount) { G.lastCount = s; load(); }
    },
  };
})();
