"use strict";
/* Paid-panel Home: greeting, live usage graph, VPS rows, activity, expiry. All numbers come from the panel API. */
(() => {
  if (!window.PAID) return;
  const W = 900, H = 210, PAD = 16;
  const ago = t => { const s = Math.max(0, Date.now() / 1000 - t); return s < 90 ? "just now" : s < 5400 ? Math.round(s / 60) + " min ago" : s < 129600 ? Math.round(s / 3600) + " h ago" : Math.round(s / 86400) + " d ago"; };
  const dleft = t => { const d = t - Date.now() / 1000; return d <= 0 ? "expired" : d >= 86400 ? Math.floor(d / 86400) + " days left" : Math.max(1, Math.floor(d / 3600)) + " h left"; };
  const pts = (arr, w, h, top, pad) => { const n = arr.length; return arr.map((v, i) => [n < 2 ? w : i / (n - 1) * w, h - pad - Math.min(v, top) / top * (h - pad * 2)]); };
  const smooth = p => p.map((q, i) => { if (!i) return `M${q[0].toFixed(1)} ${q[1].toFixed(1)}`; const a = p[i - 1], cx = ((a[0] + q[0]) / 2).toFixed(1); return `C${cx} ${a[1].toFixed(1)} ${cx} ${q[1].toFixed(1)} ${q[0].toFixed(1)} ${q[1].toFixed(1)}`; }).join(" ");
  const spark = (arr, id) => {
    if (arr.length < 2) return '<span class="hm-dim">gathering…</span>';
    const top = Math.max(20, Math.max(...arr) * 1.3), p = pts(arr, 130, 34, top, 3);
    return `<svg viewBox="0 0 130 34" preserveAspectRatio="none"><defs><linearGradient id="sg${id}" x1="0" x2="1"><stop offset="0" stop-color="#a97c1e"/><stop offset="1" stop-color="#f7e2a4"/></linearGradient></defs><path d="${smooth(p)}" fill="none" stroke="url(#sg${id})" stroke-width="1.6" stroke-linecap="round"/></svg>`;
  };
  const area = arr => {
    const top = Math.max(25, Math.ceil(Math.max(...arr) * 1.35 / 5) * 5), p = pts(arr, W, H, top, PAD), l = smooth(p), e = p[p.length - 1];
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><defs><linearGradient id="ga" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e8b84a" stop-opacity=".42"/><stop offset="1" stop-color="#e8b84a" stop-opacity="0"/></linearGradient><linearGradient id="gl" x1="0" x2="1"><stop offset="0" stop-color="#a97c1e"/><stop offset=".6" stop-color="#e8b84a"/><stop offset="1" stop-color="#f7e2a4"/></linearGradient><filter id="gf"><feGaussianBlur stdDeviation="5"/></filter></defs>
      ${[.25, .5, .75].map(y => `<line x1="0" x2="${W}" y1="${H * y}" y2="${H * y}" stroke="rgba(232,184,74,.08)"/>`).join("")}
      <path d="${l} L${W} ${H} L0 ${H}Z" fill="url(#ga)"/><path d="${l}" fill="none" stroke="#e8b84a" stroke-width="5" opacity=".35" filter="url(#gf)"/><path d="${l}" fill="none" stroke="url(#gl)" stroke-width="2.2" stroke-linecap="round"/>
      <circle cx="${e[0]}" cy="${e[1]}" r="5" fill="#f7e2a4"/><circle cx="${e[0]}" cy="${e[1]}" r="12" fill="#e8b84a" opacity=".25"/></svg><span class="hm-axis l">${top}% max</span><span class="hm-axis r">now</span>`;
  };

  P.dashboard = () => {
    let all = [], timer, tot = [], per = {}, seeded = false;
    const g = $("#hm-greet"), h = new Date().getHours();
    g.innerHTML = `${h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening"}, <i>${esc(g.dataset.name)}</i>`;
    const run = x => x.status === "running" && !x.suspended;
    const cpuOf = x => x.usage && x.usage.cpu_pct != null ? x.usage.cpu_pct : null;
    const ramPct = x => x.usage && x.usage.mem_used != null ? Math.min(100, x.usage.mem_used / (x.ram * 1073741824) * 100) : null;

    function paintGraph() {
      const box = $("#hm-pulse");
      if (tot.length < 2) { box.innerHTML = `<div class="hm-note">${all.some(run) ? "Collecting live usage… the graph fills in as data arrives." : "Nothing is running right now."}</div>`; return; }
      box.innerHTML = area(tot.map(x => x.v));
    }
    function paintRows() {
      $("#hm-cnt").textContent = all.length ? all.length + (all.length === 1 ? " VPS" : " VPS in total") : "";
      $("#hm-list").innerHTML = all.length ? all.map(x => {
        const c = cpuOf(x), r = ramPct(x), on = run(x), busy = ["provisioning", "deleting"].includes(x.status);
        const st = x.suspended ? "off" : busy ? "busy" : on ? "" : "off";
        const bar = (l, v) => `<div>${l}<i><s style="width:${v == null ? 0 : Math.max(2, v)}%"></s></i><u>${v == null ? "–" : v.toFixed(0) + "%"}</u></div>`;
        const sub = [x.image_key, x.cpu + " vCPU", x.ram + " GB RAM", x.disk + " GB disk"].filter(Boolean).join(" · ");
        return `<div class="hm-row" data-href="/servers/${x.id}"><i class="hm-st ${st}"></i>
          <div class="hm-nm"><b>${esc(x.name)}</b><span>${esc(sub)}</span></div>
          <div class="hm-mt">${on ? bar("CPU", c) + bar("RAM", r) : `<span class="hm-dim">${x.suspended ? "Suspended" : busy ? esc(x.status) + "…" : "Stopped"}</span>`}</div>
          <div class="hm-spk">${on ? spark(per[x.id] || [], x.id) : ""}</div>
          <div class="hm-ad">${x.ssh ? `<code>${esc(x.ssh)}</code><span data-copy="${esc(x.ssh)}">Copy</span>` : `<span class="hm-dim">${busy ? "Setting up…" : "Use the web console"}</span>`}</div>
          <div class="hm-acts"><a class="hm-b p" href="/servers/${x.id}#console">Console</a>${on ? `<button class="hm-b" data-act="restart" data-id="${x.id}">Restart</button>` : !busy && !x.suspended ? `<button class="hm-b" data-act="start" data-id="${x.id}">Start</button>` : ""}</div></div>`;
      }).join("") : '<div class="hm-empty"><b>No VPS yet</b>AxionHost sets up your server for you. Open a ticket and tell us what you need.<div style="margin-top:16px"><a class="hm-b p" href="/support">Open a ticket</a></div></div>';
      $$("#hm-list .hm-row").forEach(r => r.onclick = e => { if (!e.target.closest("a,button,[data-copy]")) location.href = r.dataset.href; });
      $$("#hm-list [data-copy]").forEach(b => b.onclick = () => navigator.clipboard && navigator.clipboard.writeText(b.dataset.copy).then(() => toast("Copied")));
      $$("#hm-list [data-act]").forEach(b => b.onclick = async () => { b.disabled = true; const r = await api("POST", `/api/servers/${b.dataset.id}/action`, { action: b.dataset.act }); toast(r.ok ? "Queued: " + b.dataset.act : r.error, !r.ok); setTimeout(load, 900); });
    }
    function paintTop() {
      const n = all.length, up = all.filter(run), live = up.filter(x => cpuOf(x) != null);
      const bad = all.filter(x => x.suspended || x.status === "failed").length, next = all.filter(x => x.expires_at > Date.now() / 1000).sort((a, b) => a.expires_at - b.expires_at)[0];
      $("#hm-sub").innerHTML = `<span class="live ${bad ? "bad" : ""}">${!n ? "No VPS yet" : bad ? bad + " need attention" : "All systems normal"}</span> &nbsp; ${n} VPS · ${up.length} running${next ? " · next expiry in " + dleft(next.expires_at).replace(" left", "") : ""}`;
      const c = live.length ? live.reduce((a, x) => a + cpuOf(x), 0) / live.length : null, rs = up.map(ramPct).filter(v => v != null), r = rs.length ? rs.reduce((a, v) => a + v, 0) / rs.length : null;
      $("#hm-cpu").innerHTML = c == null ? "–" : `${c.toFixed(0)}<em>%</em>`; $("#hm-ram").innerHTML = r == null ? "–" : `${r.toFixed(0)}<em>%</em>`;
      $("#hm-exp").innerHTML = n ? all.map(x => { const d = (x.expires_at - Date.now() / 1000) / 86400; return `<div class="hm-ex"><div class="grow"><b>${esc(x.name)}</b><span>Expires on ${dday(x.expires_at)}</span></div><em class="${d < 3 ? "low" : ""}">${dleft(x.expires_at)}</em></div>`; }).join("") : '<div class="hm-dim">Nothing to show yet.</div>';
    }
    async function seed() {
      seeded = true; const up = all.filter(run).slice(0, 8), by = {};
      await Promise.all(up.map(async x => { const r = await api("GET", `/api/servers/${x.id}/stats?m=60`); if (!r.ok) return; per[x.id] = r.points.filter(p => p.cpu != null).map(p => p.cpu).slice(-30);
        r.points.forEach(p => { if (p.cpu == null) return; const k = Math.floor(p.t / 60) * 60; (by[k] = by[k] || []).push(p.cpu); }); }));
      tot = Object.keys(by).map(Number).sort((a, b) => a - b).map(t => ({ t, v: by[t].reduce((a, v) => a + v, 0) / by[t].length })).slice(-60);
    }
    async function activity() {
      const jobs = []; await Promise.all(all.slice(0, 6).map(async x => { const r = await api("GET", "/api/servers/" + x.id); if (r.ok) (r.jobs || []).forEach(j => jobs.push(Object.assign({ server: x.name }, j))); }));
      jobs.sort((a, b) => b.created - a.created);
      $("#hm-act").innerHTML = jobs.length ? jobs.slice(0, 6).map(j => `<div class="hm-ev"><b>${esc(j.server)}</b> ${esc(j.action)}${j.status === "failed" ? " failed" : j.status === "done" ? "" : " (" + esc(j.status) + ")"}<small>${ago(j.created)}</small></div>`).join("") : '<div class="hm-dim">Nothing yet. Actions on your VPS show up here.</div>';
    }
    async function load() {
      const r = await api("GET", "/api/servers"); if (!r.ok) return; all = r.servers;
      all.sort((a, b) => a.id - b.id); if (!seeded) { await seed(); activity(); }
      const live = all.filter(run).map(cpuOf).filter(v => v != null);
      if (live.length) tot.push({ t: Date.now() / 1000, v: live.reduce((a, v) => a + v, 0) / live.length });
      tot = tot.slice(-60); all.forEach(x => { const c = cpuOf(x); if (run(x) && c != null) per[x.id] = (per[x.id] || []).concat(c).slice(-30); });
      paintTop(); paintRows(); paintGraph();
      clearTimeout(timer); timer = setTimeout(load, all.some(x => ["provisioning", "deleting"].includes(x.status)) ? 4000 : 10000);
    }
    load();
  };
})();
