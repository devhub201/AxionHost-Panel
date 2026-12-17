"use strict";
/* Command palette (Ctrl/Cmd+K): jump to a page or to one of your VPS. Uses the same /api/servers the dashboard uses. */
(() => {
  const D = document, p = D.getElementById("pal"); if (!p) return;
  const inp = D.getElementById("pq"), list = D.getElementById("pl"), staff = (D.querySelector(".shell") || {}).dataset && D.querySelector(".shell").dataset.staff === "1";
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pages = (window.PAID ? [["Home", "/dashboard"]] : [["My VPS", "/dashboard"], ["Deploy a VPS", "/deploy"], ["Earn BOLTs", "/earn"], ["Billing and history", "/billing"]]).concat([["Support tickets", "/support"], ["Account settings", "/settings"]]).concat(staff ? [["Admin", "/admin"]] : []);
  let servers = null, sel = 0, items = [];
  const ico = '<svg class="ico" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';
  async function load() {
    if (servers) return; servers = [];
    try { const r = await fetch("/api/servers", { credentials: "same-origin" }), j = await r.json(); if (j && j.ok) servers = j.servers || []; } catch (e) {}
    draw();
  }
  function draw() {
    const q = inp.value.trim().toLowerCase();
    const s = (servers || []).filter(x => !q || (x.name + " " + (x.container || "")).toLowerCase().includes(q)).map(x => ({ t: "Open " + x.name, h: "/servers/" + x.id, g: "My VPS", m: x.status }));
    const pg = pages.filter(x => !q || x[0].toLowerCase().includes(q)).map(x => ({ t: x[0], h: x[1], g: "Go to" }));
    items = s.concat(pg); sel = Math.min(sel, Math.max(0, items.length - 1));
    let last = "", h = "";
    items.forEach((x, i) => { if (x.g !== last) { h += "<h6>" + esc(x.g) + "</h6>"; last = x.g; } h += '<div class="pr' + (i === sel ? " on" : "") + '" data-i="' + i + '">' + ico + "<span>" + esc(x.t) + "</span>" + (x.m ? "<small>" + esc(x.m) + "</small>" : "") + "</div>"; });
    list.innerHTML = h || '<h6>Nothing matches. Try a page or VPS name.</h6>';
  }
  function open() { p.hidden = false; inp.value = ""; sel = 0; draw(); load(); setTimeout(() => inp.focus(), 20); }
  function close() { p.hidden = true; }
  function go(i) { const x = items[i]; if (x) location.href = x.h; }
  D.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); p.hidden ? open() : close(); return; }
    if (p.hidden) return;
    if (e.key === "Escape") close();
    else if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(items.length - 1, sel + 1); draw(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(0, sel - 1); draw(); }
    else if (e.key === "Enter") { e.preventDefault(); go(sel); }
  });
  inp.addEventListener("input", () => { sel = 0; draw(); });
  list.addEventListener("click", e => { const r = e.target.closest(".pr"); if (r) go(+r.dataset.i); });
  p.addEventListener("mousedown", e => { if (e.target === p) close(); });
  const kb = D.getElementById("kbtn"); if (kb) kb.addEventListener("click", open);
})();
