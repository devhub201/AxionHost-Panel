"use strict";
/* Overview card: VPS performance level (medium / boosted), the Boost button and the node ping. */
window.AXB = (() => {
  let sid = 0, srv = null, data = null, timer = null;
  const left = t => { const s = Math.max(0, t - Date.now() / 1000); return s >= 3600 ? Math.floor(s / 3600) + "h " + Math.round(s % 3600 / 60) + "m" : Math.max(1, Math.round(s / 60)) + " min"; };
  const num = v => Math.round(v * 100) / 100;
  function spark(pts) {
    const v = pts.filter(p => p.ms != null); if (v.length < 2) return '<div class="sub" style="font-size:12px">Collecting ping history…</div>';
    const W = 220, H = 36, mx = Math.max(10, ...v.map(p => p.ms)), t0 = v[0].t, t1 = v[v.length - 1].t || t0 + 1;
    const d = v.map((p, i) => (i ? "L" : "M") + (((p.t - t0) / Math.max(1, t1 - t0)) * W).toFixed(1) + " " + (H - 3 - (p.ms / mx) * (H - 8)).toFixed(1)).join(" ");
    return `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" preserveAspectRatio="none" aria-label="Ping, last hour"><path d="${d}" fill="none" stroke="var(--acc2)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>`;
  }
  function draw() {
    const box = document.getElementById("bslot"); if (!box || !data || !srv) return;
    const b = data.boost, p = data.ping; let h = "";
    if (b && b.available) {
      const cpuTxt = num(b.cpu) + " vCPU" + (b.cpu_pct < 100 ? ` (${b.cpu_pct}% of ${b.plan_cpu})` : ""), mode = b.active ? (b.source === "discord" ? "Booster perk" : "Boosted") : "Medium";
      h += `<div><div class="row sp"><h3>Performance</h3><span class="pill ${b.active ? "running" : ""}"><i></i>${mode}</span></div>
        <div class="d">${b.active ? (b.expires ? "Boost ends in " + left(b.expires) + "." : "Full speed while you boost our Discord server.") : "Free VPS run at medium speed. Boost for full CPU power and extra RAM."}</div>
        <dl class="kv"><dt>CPU</dt><dd>${esc(cpuTxt)}</dd><dt>RAM</dt><dd>${b.ram} GB${b.active && b.ram > b.plan_ram ? " (+" + (b.ram - b.plan_ram) + " GB)" : ""}</dd></dl>
        ${b.active ? "" : `<button class="btn sm" id="bst" style="margin-top:12px" ${srv.suspended || !["running", "stopped"].includes(srv.status) ? "disabled" : ""}>Boost for ${b.hours}h • ${b.cost} BOLTs</button>`}
        ${b.perk && !b.active ? '<div class="sub" style="font-size:12px;margin-top:10px">Discord server boosters get full speed on every VPS for free.</div>' : ""}</div>`;
    }
    if (p) h += `<div><div class="row sp"><h3>Ping</h3><span class="pill ${p.up ? "running" : ""}"><i></i>${p.up ? (p.ms == null ? "online" : p.ms < 100 ? Math.round(p.ms) + " ms" : Math.round(p.ms) + " ms (slow)") : "node offline"}</span></div>
      <div class="d">Response time of this server's node, last hour.</div>${spark(p.points || [])}</div>`;
    const N = { ok: ["running", "Nested virtualization ready: /dev/kvm is inside your VPS."], fixed: ["running", "Nested virtualization enabled just now: /dev/kvm is inside your VPS."], restart: ["", "/dev/kvm could not be attached to the running VPS. Restart it from the panel (Docker engine: redeploy) to get it."], host: ["", "This node has no hardware KVM, so KVM inside the VPS is not possible here. Pick another location."], off: ["", "Nested virtualization is turned off by the host."] }[data.nested];
    if (data.nested && N) h += `<div style="grid-column:1/-1"><div class="row sp"><h3>Nested virtualization</h3><span class="pill ${N[0]}"><i></i>${data.nested === "ok" || data.nested === "fixed" ? "KVM ready" : data.nested === "restart" ? "restart needed" : "not available"}</span></div><div class="d">${N[1]}</div></div>`;
    box.innerHTML = h ? `<div class="card" style="margin-bottom:16px"><div class="grid g2">${h}</div></div>` : "";
    const bt = document.getElementById("bst");
    if (bt) bt.onclick = () => modal(`<h3>Boost this VPS?</h3><p class="sub">Costs <b>${data.boost.cost} BOLTs</b>. For ${data.boost.hours} hours your VPS runs at full CPU speed with +${data.boost.cpu_add} vCPU and +${data.boost.ram_add} GB RAM, then returns to medium.</p><div class="row" style="margin-top:18px;justify-content:flex-end;gap:10px"><button class="btn ghost" id="bn">Cancel</button><button class="btn" id="by">Boost now</button></div><div class="msg" id="bm"></div>`, m => {
      $("#bn", m).onclick = closeModal;
      $("#by", m).onclick = async () => { const r = await api("POST", `/api/servers/${sid}/boost`); if (r.ok) { closeModal(); toast("Boost started"); load(); } else { $("#bm", m).textContent = r.error; $("#bm", m).className = "msg err"; } };
    });
  }
  async function load() {
    clearTimeout(timer); const r = await api("GET", `/api/servers/${sid}/extras`); if (r.ok) { data = r; draw(); }
    timer = setTimeout(load, 30000);
  }
  return { mount(id, s) { srv = s; if (id !== sid) { sid = id; data = null; load(); } else draw(); } };
})();
