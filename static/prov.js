"use strict";
/* Creation progress card. Steps come from the worker (servers.prov_step), nothing here is simulated. */
(() => {
  const STEPS = [["Initialize Container", "Allocating resources on node"], ["Apply Configuration", "CPU, RAM, disk limits"], ["Boot Container", "Starting OS and services"],
    ["Configure Network", "Assigning IP & routing"], ["Setup SSH Access", "Installing & configuring SSH"], ["Finalize Machine", "Saving to database"]];
  const E = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let card = null, sid = null, t0 = 0, tick = null, closed = new Set();
  try { JSON.parse(localStorage.getItem("axprov") || "[]").forEach(x => closed.add(x)); } catch (e) {}
  const saveClosed = () => { try { localStorage.setItem("axprov", JSON.stringify([...closed])); } catch (e) {} };

  function paint(s) {
    const failed = s.status === "failed", done = s.status === "running" || s.status === "stopped";
    const cur = done ? 7 : Math.max(1, s.prov_step || 1);
    const pct = failed ? Math.round((cur - 1) / 6 * 100) : Math.min(100, Math.round((cur - 1) / 6 * 100 + (done ? 100 / 6 : 6)));
    const el = Math.max(0, Math.round(Date.now() / 1000 - t0));
    card.innerHTML = `<div class="pv-box" role="dialog" aria-label="Creating VPS">
      <div class="pv-top"><div><h2>${failed ? "Setup failed" : done ? "Your VPS is ready" : "Creating " + E(s.name)}</h2><p>${failed ? E(s.note || "Something went wrong. AxionHost has been notified.") : done ? "Everything is up. You can connect now." : "This usually takes under a minute."}</p></div>
        <button class="pv-x" aria-label="Hide">×</button></div>
      <div class="pv-bar"><i style="width:${pct}%"></i></div>
      <ul class="pv-list">${STEPS.map(([t, d], i) => { const n = i + 1, st = failed && n === cur ? "failed" : n < cur ? "done" : n === cur ? "run" : "wait";
        return `<li class="${st}"><span class="pv-dot">${st === "done" ? "✓" : st === "failed" ? "!" : ""}</span><div><b>${t}</b><small>${d}</small></div><em>${st === "done" ? "DONE" : st === "run" ? "RUNNING" : st === "failed" ? "FAILED" : "PENDING"}</em></li>`; }).join("")}</ul>
      <div class="pv-ft"><span>${done || failed ? "" : "Elapsed " + el + "s"}</span>${done ? `<a class="hm-b p" href="/servers/${s.id}">Open VPS</a>` : failed ? `<a class="hm-b p" href="/support">Contact support</a>` : ""}</div></div>`;
    $(".pv-x", card).onclick = () => close(true);
  }
  function close(remember) { if (remember && sid != null) { closed.add(sid); saveClosed(); } if (card) card.remove(); card = null; clearInterval(tick); sid = null; }
  function open(s) {
    if (card) return; sid = s.id; t0 = Date.now() / 1000 - Math.max(0, Date.now() / 1000 - (s.created_at || Date.now() / 1000));
    card = document.createElement("div"); card.className = "pv-wrap"; document.body.appendChild(card); paint(s);
    tick = setInterval(poll, 2000);
  }
  async function poll() {
    if (sid == null) return; const r = await api("GET", "/api/servers/" + sid); if (!r.ok) return close(false);
    const s = r.server; if (!card) return; paint(s);
    if (s.status !== "provisioning") { clearInterval(tick); closed.add(sid); saveClosed(); if (s.status !== "failed") setTimeout(() => { if (location.pathname === "/dashboard" && typeof P !== "undefined") location.reload(); }, 3500); }
  }
  async function watch() {
    const r = await api("GET", "/api/servers"); if (r.status === 401 || r.status === 403) return;
    if (r.ok && !card) { const s = r.servers.find(x => x.status === "provisioning" && !closed.has(x.id) && Date.now() / 1000 - (x.created_at || 0) < 900); if (s) { const d = await api("GET", "/api/servers/" + s.id); open(d.ok ? d.server : s); } }
    setTimeout(watch, card ? 8000 : 5000);
  }
  window.provCard = id => { closed.delete(id); api("GET", "/api/servers/" + id).then(d => d.ok && open(d.server)); };
  if (document.body.dataset.paid === "1" || document.querySelector(".rail")) setTimeout(watch, 800);
})();
