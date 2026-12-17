// RbxDeck — halaman Favorit: simpan game / Private Server, gambar & nama diambil otomatis dari Roblox.
"use strict";

(() => {
  let sig = "";

  function render(force = false) {
    const list = state.favorites;
    const s = list.map(f => [f.id, f.name, f.icon_url, f.place_id].join(":")).join("|");
    if (s === sig && !force) return;
    sig = s;
    $("#favGrid").innerHTML = list.length
      ? list.map((f, i) => {
          const name = f.name || `Game ${f.place_id}`;
          const icon = f.icon_url
            ? `<img src="${esc(f.icon_url)}" alt="" loading="lazy">`
            : `<span>${esc(name.slice(0, 2).toUpperCase())}</span>`;
          return `<div class="fav" data-fid="${esc(f.id)}" style="animation-delay:${Math.min(i, 12) * 25}ms">
            <div class="fav-icon">${icon}</div>
            <div class="fav-name" title="${esc(name)}">${esc(name)}</div>
            <div class="fav-sub">${esc(f.place_id || "Private Server")}</div>
            <div class="fav-act">
              <button class="btn green" data-fav-pick="${i}"><i class="ic">&#xE768;</i>Pilih</button>
              <button class="btn sq del" data-fav-del="${esc(f.id)}" title="Hapus dari Favorit"><i class="ic">&#xE74D;</i></button>
            </div>
          </div>`;
        }).join("")
      : `<div class="empty">Belum ada game favorit tersimpan.</div>`;
  }

  async function save() {
    const link = $("#favLink").value.trim();
    if (!link) { toast("Link Kosong", "Tempel link game atau Place ID terlebih dahulu.", "warn"); return; }
    const r = await call("add_favorite", link, $("#favName").value.trim());
    if (!r) return;
    if (!r.ok) { toast("Favorit", r.msg, "warn"); return; }
    $("#favLink").value = "";
    $("#favName").value = "";
    toast("Favorit tersimpan", "Nama & gambar game diambil dari Roblox di latar.", "ok");
  }

  pageHooks.favorit = {
    boot() {
      $("#btnFavSave").onclick = save;
      $("#favLink").addEventListener("keydown", e => { if (e.key === "Enter") save(); });
      $("#favName").addEventListener("keydown", e => { if (e.key === "Enter") save(); });
      $("#btnFavSync").onclick = async () => {
        await call("sync_favorites", true);
        toast("Sync Semua", "Nama & gambar semua favorit diambil ulang dari Roblox...", "info");
      };
      $("#favGrid").addEventListener("click", e => {
        const pick = e.target.closest("[data-fav-pick]");
        if (pick) {
          const f = state.favorites[+pick.dataset.favPick];
          if (!f) return;
          $("#gameLink").value = f.link;
          switchPage("beranda");
          checkGame();
          return;
        }
        const del = e.target.closest("[data-fav-del]");
        if (del) call("remove_favorite", del.dataset.favDel);
      });
    },
    enter() {
      render(true);
      // favorit lama tanpa gambar / nama: lengkapi dari Roblox (sama seperti versi lama saat halaman dibuka)
      if (state.favorites.some(f => !f.icon_url || !f.name || f.name.startsWith("Game "))) call("sync_favorites", false);
    },
    data() { if (state.page === "favorit") render(); },
  };
})();
