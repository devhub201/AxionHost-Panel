"use strict";
/* Minecraft panel: overview, console, files + editor, plugins, backups, network (playit.gg), settings.
   Every action is a small fixed script that the worker runs inside the VPS (see mc_ops.py). */
(() => {
  const root = document.getElementById("mc"), sid = +root.dataset.sid;
  const W = { tab: (location.hash || "#overview").slice(1), st: null, info: null, path: "", poll: null, flight: false, pwr: "", hist: [], hi: 0, echo: [], logKey: "", err: "", plug: false };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const b64e = s => { const u = new TextEncoder().encode(s); let b = ""; u.forEach(c => b += String.fromCharCode(c)); return btoa(b); };
  const b64d = s => new TextDecoder().decode(Uint8Array.from(atob(s), c => c.charCodeAt(0)));
  const size = n => n >= 1073741824 ? (n / 1073741824).toFixed(1) + " GB" : n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : n >= 1024 ? Math.round(n / 1024) + " KB" : n + " B";
  const mb = n => n >= 1024 ? (n / 1024).toFixed(1) + " GB" : n + " MB";
  const kfmt = n => n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? Math.round(n / 1e3) + "K" : String(n);
  const ago = t => { const d = Math.max(0, Date.now() / 1000 - t); return d < 90 ? "just now" : d < 3600 ? Math.round(d / 60) + " min ago" : d < 86400 ? Math.round(d / 3600) + " h ago" : Math.round(d / 86400) + " d ago"; };
  const upt = s => { s = +s || 0; const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return d ? d + "d " + h + "h" : h ? h + "h " + m + "m" : m + "m"; };
  const IC = { ov: "M3 12l9-8 9 8M5 10v10h14V10", co: "M4 17l6-6-6-6M12 19h8", fi: "M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z", pl: "M12 2v4M8 2v4M16 2v4M5 8h14v4a7 7 0 01-14 0zM12 19v3", bk: "M21 8v13H3V8M1 3h22v5H1zM10 12h4", nw: "M12 21a9 9 0 100-18 9 9 0 000 18zM3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18", se: "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4",
    play: "M6 4l14 8-14 8z", stop: "M6 6h12v12H6z", rs: "M20 11a8 8 0 10-2.3 5.7M20 4v7h-7", edit: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4", ren: "M9 4h6M12 4v16M9 20h6", del: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3", dl: "M12 3v12M7 10l5 5 5-5M4 21h16", dir: "M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z", file: "M6 2h8l5 5v15H6zM14 2v5h5", up: "M12 19V5M5 12l7-7 7 7", plus: "M12 5v14M5 12h14", copy: "M8 8h12v12H8zM4 16V4h12" };
  const ico = (k, cls) => `<svg class="${cls || ""}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${IC[k]}"/></svg>`;
  const CUBE = '<svg width="58" height="58" viewBox="0 0 54 54" aria-hidden="true"><path d="M27 3l21 12v24L27 51 6 39V15z" fill="#a97c1e"/><path d="M27 3l21 12-21 12L6 15z" fill="#f7e2a4"/><path d="M27 27l21-12v24L27 51z" fill="#e8b84a"/><path d="M27 15l10.5 6M16.5 21L27 27M27 27v24M37.5 21v24M16.5 21v24" stroke="rgba(0,0,0,.22)" stroke-width="1" fill="none"/></svg>';
  const TABS = [["overview", "Overview", "ov"], ["console", "Console", "co"], ["files", "Files", "fi"], ["plugins", "Plugins", "pl"], ["backups", "Backups", "bk"], ["network", "Network", "nw"], ["settings", "Settings", "se"]];
  const M = (html, cb, wide) => { const m = modal(html, cb); m.classList.toggle("wide", !!wide); return m; };

  /* ---- talking to the VPS: queue an operation, wait for the worker lane to finish it ---- */
  async function mc(op, args, ms) {
    const r = await api("POST", `/api/servers/${sid}/mc`, { op, args: args || {} }); if (!r.ok) return { ok: false, error: r.error };
    const end = Date.now() + (ms || 60000);
    for (let i = 0; Date.now() < end; i++) {
      await sleep(i < 6 ? 350 : i < 20 ? 700 : 1500); const x = await api("GET", `/api/servers/${sid}/mc/${r.id}`);
      if (!x.ok) return { ok: false, error: x.error }; if (x.status === "done") return { ok: true, text: x.result }; if (x.status === "failed") return { ok: false, error: x.error || "Failed" };
    }
    return { ok: false, error: "The VPS is taking too long to answer.", slow: true };
  }
  function parseStatus(t) {
    const o = {}, i = t.indexOf("AXMC_LOG"), head = i < 0 ? t : t.slice(0, i); o.log = i < 0 ? "" : t.slice(i + 9);
    head.split("\n").forEach(l => { const m = l.match(/^([A-Z_]+) ?(.*)$/); if (m) o[m[1]] = m[2].trim(); }); return o;
  }
  const S = () => W.st || {}, running = () => ["active", "activating"].includes(S().STATE);
  const stLabel = () => ({ active: "Online", activating: "Starting", failed: "Crashed", deactivating: "Stopping" }[S().STATE] || (S().STATE ? "Offline" : "Unknown"));
  const stDot = () => S().STATE === "active" ? "on" : ["activating", "deactivating"].includes(S().STATE) ? "wait" : "off";
  const joinAddr = () => { const st = S(), i = W.info || {}; if (st.ADDR) return st.ADDR; if (st.TUNNEL) return st.TUNNEL; const p = (i.ports || [])[0]; return p && i.host ? `${i.host.includes(":") ? "[" + i.host + "]" : i.host}:${p.public}` : ""; };
  const copy = t => { if (navigator.clipboard) navigator.clipboard.writeText(t).then(() => toast("Copied"), () => toast("Copy failed", true)); };

  /* ---- frame: hero, live numbers and tabs are drawn once and then updated in place ---- */
  function msgCard(h, d, btn) { root.innerHTML = `<div class="mcw"><a class="back" href="/servers/${sid}#apps">${ico("up").replace("<svg", '<svg style="transform:rotate(-90deg);width:14px;height:14px"')} Back to ${esc((W.info || {}).name || "VPS")}</a><div class="msgbox"><h3>${h}</h3><div class="sub">${d}</div>${btn || ""}</div></div>`; }
  function frame() {
    const i = W.info; if (!i) return;
    if (!i.installed) { const t = i.task, going = t && ["queued", "running"].includes(t.status);
      msgCard(going ? "Installing Minecraft… " + (t.progress || 0) + "%" : "Minecraft is not installed yet", esc(going ? (t.step || "Working") : t && t.status === "failed" ? "Last install failed: " + (t.error || "unknown error") : "Install it from the Apps tab of your VPS."), (going ? `<div class="pbar"><i style="width:${t.progress || 0}%"></i></div>` : "") + `<a class="btn sm" href="/servers/${sid}#apps">Open Apps</a>`); W.framed = false; return; }
    if (i.vps_status !== "running") { msgCard("Your VPS is not running", "Start it from the VPS page, then come back.", `<a class="btn sm" href="/servers/${sid}">Open VPS</a>`); W.framed = false; return; }
    root.innerHTML = `<div class="mcw"><a class="back" href="/servers/${sid}#apps">${ico("up").replace("<svg", '<svg style="transform:rotate(-90deg);width:14px;height:14px"')} Back to ${esc(i.name)}</a>
      <div class="mch"><div class="mcid">${CUBE}<div><h1>Minecraft server</h1><div class="ln"><span class="chip"><i class="dot" id="hd"></i><span id="hs">Checking…</span></span><span class="chip" id="hv" hidden></span><span class="chip go" id="ha" hidden title="Copy join address"></span></div></div></div>
        <div class="pw" id="pw"><button class="st" data-p="start">${ico("play").replace("<svg", '<svg width="14" height="14"')} Start</button><button class="rs" data-p="restart">${ico("rs").replace("<svg", '<svg width="15" height="15"')} Restart</button><button class="sp" data-p="stop">${ico("stop").replace("<svg", '<svg width="13" height="13"')} Stop</button></div></div>
      <div class="mcs" id="mcs"></div>
      <nav class="mct">${TABS.map(([k, l, ic]) => `<a data-t="${k}">${ico(ic)}${l}</a>`).join("")}</nav><div id="mcb"></div></div>`;
    root.querySelectorAll("[data-t]").forEach(a => a.onclick = () => { W.tab = a.dataset.t; location.hash = W.tab; paintTabs(); tab(); });
    root.querySelectorAll("[data-p]").forEach(b => b.onclick = () => power(b.dataset.p));
    $("#ha", root).onclick = () => copy(joinAddr()); W.framed = true; paintHead(); paintTabs(); tab();
  }
  function paintTabs() { root.querySelectorAll("[data-t]").forEach(a => a.classList.toggle("on", a.dataset.t === W.tab)); }
  function meter(p) { return `<div class="mtr"><i class="${p > 85 ? "hot" : ""}" style="width:${Math.max(0, Math.min(100, p))}%"></i></div>`; }
  function paintHead() {
    if (!W.framed) return; const st = S(), has = !!W.st, ram = +st.RAM || 0, xmx = +st.XMX || 0, cpu = +st.CPU || 0, pl = (st.PLAYERS || "").split(",").filter(Boolean), a = joinAddr();
    $("#hd", root).className = "dot " + (W.pwr ? "wait" : stDot()); $("#hs", root).textContent = W.pwr ? { start: "Starting…", stop: "Stopping…", restart: "Restarting…" }[W.pwr] : has ? stLabel() : "Checking…";
    const hv = $("#hv", root); hv.hidden = !st.VER; hv.textContent = "Paper " + (st.VER || ""); const ha = $("#ha", root); ha.hidden = !a; ha.innerHTML = esc(a) + " " + ico("copy").replace("<svg", '<svg width="13" height="13"');
    root.querySelectorAll("[data-p]").forEach(b => { const k = b.dataset.p, on = st.STATE === "active" || st.STATE === "activating"; b.disabled = !!W.pwr || !has || (k === "start" && on) || (k === "stop" && !on) || (k === "restart" && !on && false); });
    const on = st.STATE === "active";
    $("#mcs", root).innerHTML = `<div><div class="k">Status</div><div class="v">${W.pwr ? "…" : has ? stLabel() : "…"}</div><div class="sb">${on ? "Up " + upt(st.UPT) : has ? "Not running" : "Asking your VPS"}</div></div>
      <div><div class="k">Players</div><div class="v">${pl.length}<small>online</small></div><div class="sb">${pl.length ? esc(pl.slice(0, 3).join(", ")) + (pl.length > 3 ? " +" + (pl.length - 3) : "") : "Nobody right now"}</div></div>
      <div><div class="k">Memory</div><div class="v">${on ? mb(ram) : "0 MB"}<small>${xmx ? "/ " + mb(xmx) : ""}</small></div>${meter(xmx ? ram * 100 / xmx : 0)}</div>
      <div><div class="k">CPU</div><div class="v">${on ? cpu : 0}<small>%</small></div>${meter(on ? Math.min(100, cpu) : 0)}</div>
      <div><div class="k">Disk used</div><div class="v">${st.DISK ? mb(+st.DISK) : "…"}</div><div class="sb">server folder</div></div>`;
  }

  /* ---- polling: one request at a time, quicker on the live tabs ---- */
  async function refresh() {
    if (W.flight) return; W.flight = true;
    try { const r = await mc("status", {}, 40000); if (r.ok) { W.st = parseStatus(r.text); W.err = ""; } else W.err = r.error; } finally { W.flight = false; }
    if (!W.framed) return; paintHead(); live();
  }
  function schedule() { clearTimeout(W.poll); W.poll = setTimeout(async () => { if (!document.hidden && W.info && W.info.installed && W.framed) await refresh(); else if (W.info && !W.info.installed) await reloadInfo(); schedule(); }, ["overview", "console"].includes(W.tab) ? 3000 : 9000); }
  async function reloadInfo() { const j = await api("GET", `/api/servers/${sid}/mc/info`); if (!j.ok) return; const was = W.info && W.info.installed && W.info.vps_status; W.info = j; if (!W.framed || (j.installed && j.vps_status) !== was) { frame(); if (j.installed && j.vps_status === "running") refresh(); } }
  async function power(act) {
    if (W.pwr) return; if (act === "stop" || act === "restart") { if (!confirm(act === "stop" ? "Stop the Minecraft server? Players will be kicked." : "Restart the Minecraft server? Players will be kicked.")) return; }
    W.pwr = act; paintHead(); const r = await mc(act, {}, 120000);
    if (r.ok) { W.st = parseStatus(r.text); toast(act === "stop" ? "Server stopped" : act === "start" ? "Server is starting" : "Server is restarting"); } else toast(r.error, true);
    W.pwr = ""; paintHead(); live();
    if (r.ok && act !== "stop") for (let i = 0; i < 25 && S().STATE === "activating"; i++) { await sleep(2500); await refresh(); }
  }

  async function repairWorld() {
    if (W.pwr) return; if (!confirm("Repair the world? The damaged world is moved to a backup folder and the server creates a new one.")) return;
    W.pwr = "repair"; paintHead(); const r = await mc("world_repair", {}, 120000);
    if (r.ok) { W.st = parseStatus(r.text); toast("World repaired. The server is starting a new world."); } else toast(r.error, true);
    W.pwr = ""; paintHead(); live();
    if (r.ok) for (let i = 0; i < 25 && S().STATE === "activating"; i++) { await sleep(2500); await refresh(); }
  }

  /* ---- log helpers ---- */
  const ANSI = /\x1b\[[0-9;]*[A-Za-z]/g;
  function logHtml(raw, echo) {
    const lines = raw.replace(ANSI, "").split("\n").filter(l => l.trim()).concat(echo || []);
    return lines.map(l => { const m = l.match(/^(\[\d\d:\d\d:\d\d[^\]]*\]:?)\s?(.*)$/), ts = m ? m[1] : "", tx = m ? m[2] : l; let c = "";
      if (l.startsWith("> ")) c = "c"; else if (/ERROR|Exception|FATAL|Caused by|^\s+at /.test(l)) c = "e"; else if (/WARN/.test(l)) c = "w"; else if (/joined the game|left the game|Done \(/.test(l)) c = "j";
      return `<div class="${c}">${ts ? `<span class="t">${esc(ts)}</span> ` : ""}${esc(tx)}</div>`; }).join("") || '<div class="none">No log yet. Start the server to see its output here.</div>';
  }
  function fillLog(el, big) { if (!el) return; const raw = S().log || "", lines = raw.split("\n"), use = big ? raw : lines.slice(-14).join("\n"), key = use + "|" + W.echo.join("|"); if (key === W.logKey + (big ? "B" : "S") && el.dataset.k === key) return; el.dataset.k = key;
    const atEnd = el.scrollTop + el.clientHeight >= el.scrollHeight - 30; el.innerHTML = logHtml(use, W.echo); if (atEnd || !el.dataset.once) { el.scrollTop = el.scrollHeight; el.dataset.once = "1"; } }

  /* ---- tabs ---- */
  function tab() { const b = $("#mcb", root); if (!b) return; schedule(); ({ overview, console: consoleTab, files, plugins, backups, network, settings }[W.tab] || overview)(b); }
  function live() { const b = $("#mcb", root); if (!b) return; if (W.tab === "overview") { fillLog($("#lg", b), false); playersBox(); joinBox(); const off = $("#off", b); if (off) off.hidden = running() || !W.st; const wf = $("#wfix", b); if (wf) wf.hidden = S().CRASH !== "world"; } else if (W.tab === "console") { fillLog($("#lg", b), true); const ci = $("#cmd", b); if (ci) { ci.disabled = S().STATE !== "active"; ci.placeholder = S().STATE === "active" ? "Type a command, for example: say hello" : "Start the server to use the console"; } }
    else if (W.tab === "network") { if (!(document.activeElement && document.activeElement.tagName === "INPUT")) network(b); } }
  function playersBox() { const el = $("#plb"); if (!el) return; const pl = (S().PLAYERS || "").split(",").filter(Boolean), cols = ["#f7e2a4", "#86efac", "#93c5fd", "#fca5a5", "#c4b5fd", "#fdba74"];
    el.innerHTML = pl.length ? pl.map(n => `<div class="p"><div class="av" style="background:${cols[(n.charCodeAt(0) + n.length) % cols.length]}">${esc(n[0].toUpperCase())}</div><b>${esc(n)}</b></div>`).join("") : `<div class="emp">${running() ? "Nobody is online" : "Server is offline"}</div>`; }
  function joinBox() { const el = $("#jn"); if (!el) return; const a = joinAddr(); el.innerHTML = a ? `<div class="join">${esc(a)}</div><div class="row2" style="margin-top:12px"><button class="btn sm w" id="cpj">Copy address</button></div>` : '<div class="emp">No public address yet.<br>Open the Network tab to get one with playit.gg.</div>';
    const c = $("#cpj"); if (c) c.onclick = () => copy(a); }

  function overview(b) {
    b.innerHTML = `<div id="off" class="msgbox" style="margin-bottom:16px" hidden><h3>Server is offline</h3><div class="sub">Start it to let players join.${S().STATE === "failed" ? " It crashed last time. Check the log below." : ""}</div><button class="btn w sm" id="so">Start server</button></div>
      <div id="wfix" class="msgbox" style="margin-bottom:16px" hidden><h3>The world files are damaged</h3><div class="sub">The server cannot start because its world data is broken. This often happens when the disk was full. Repair moves the damaged world into a backup folder (nothing is deleted) and the server creates a fresh world.</div><button class="btn w sm" id="wfx">Repair world</button></div>
      <div class="g2"><div class="stack"><div class="term"><div class="bar"><b>Latest activity</b><span class="sp"></span><button id="oc">Open console</button></div><div class="log sm" id="lg"></div></div></div>
      <div class="stack"><div class="pn"><div class="hd"><h3>Join address</h3></div><div id="jn"></div></div><div class="pn"><div class="hd"><h3>Players online</h3></div><div class="pl" id="plb"></div></div>
      <div class="pn"><div class="hd"><h3>Quick actions</h3></div><div class="row2"><button class="btn sm" id="qs">Save world</button><button class="btn sm" id="qb">Back up now</button><button class="btn sm" id="qf">Open files</button></div></div></div></div>`;
    $("#oc", b).onclick = () => { W.tab = "console"; location.hash = "console"; paintTabs(); tab(); }; $("#so", b).onclick = () => power("start"); $("#wfx", b).onclick = repairWorld;
    $("#qs", b).onclick = async () => { const r = await mc("cmd", { cmd: "save-all flush" }); toast(r.ok ? "World saved" : r.error, !r.ok); };
    $("#qb", b).onclick = () => { W.tab = "backups"; location.hash = "backups"; paintTabs(); tab(); setTimeout(() => { const x = $("#mk"); x && x.click(); }, 50); };
    $("#qf", b).onclick = () => { W.tab = "files"; location.hash = "files"; paintTabs(); tab(); }; live();
  }
  function consoleTab(b) {
    b.innerHTML = `<div class="term"><div class="bar"><span class="dot ${stDot()}"></span><b>Console</b><span>live</span><span class="sp"></span><button id="cc">Copy</button><button id="cx">Clear view</button></div><div class="log" id="lg"></div>
      <form class="cin" id="cf"><span>›</span><input id="cmd" maxlength="200" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="Console command" disabled><button id="cs" disabled>Send</button></form></div>
      <div class="qc">${["list", "tps", "save-all flush", "whitelist list", "difficulty", "weather clear"].map(c => `<button data-c="${c}">${c}</button>`).join("")}<button data-c="" data-op="1">op player…</button><button data-c="" data-say="1">say…</button></div>`;
    const ci = $("#cmd", b), send = async v => { v = v.trim().replace(/^\//, ""); if (!v) return; W.hist.push(v); W.hi = W.hist.length; ci.value = ""; W.echo.push("> " + v); fillLog($("#lg", b), true); const r = await mc("cmd", { cmd: v }); if (!r.ok) toast(r.error, true); await sleep(900); await refresh(); W.echo = []; live(); };
    $("#cf", b).onsubmit = e => { e.preventDefault(); send(ci.value); }; ci.oninput = () => $("#cs", b).disabled = !ci.value.trim() || ci.disabled;
    ci.onkeydown = e => { if (e.key === "ArrowUp" && W.hist.length) { e.preventDefault(); W.hi = Math.max(0, W.hi - 1); ci.value = W.hist[W.hi] || ""; } else if (e.key === "ArrowDown") { e.preventDefault(); W.hi = Math.min(W.hist.length, W.hi + 1); ci.value = W.hist[W.hi] || ""; } };
    b.querySelectorAll("[data-c]").forEach(x => x.onclick = () => { if (x.dataset.op) { ci.value = "op "; ci.focus(); } else if (x.dataset.say) { ci.value = "say "; ci.focus(); } else if (!ci.disabled) send(x.dataset.c); });
    $("#cx", b).onclick = () => { W.st.log = ""; fillLog($("#lg", b), true); }; $("#cc", b).onclick = () => copy((S().log || "").replace(ANSI, "")); live();
  }

  /* ---- files ---- */
  const HOT = [["server.properties", "server.properties"], ["bukkit.yml", "bukkit.yml"], ["spigot.yml", "spigot.yml"], ["paper-global.yml", "config/paper-global.yml"], ["ops.json", "ops.json"], ["whitelist.json", "whitelist.json"]];
  async function files(b) {
    const parts = W.path ? W.path.split("/") : [], full = n => (W.path ? W.path + "/" : "") + n;
    b.innerHTML = `<div class="pn"><div class="fb"><div class="crumb"><a data-c="-1">server</a>${parts.map((p, i) => `<i>/</i><a data-c="${i}">${esc(p)}</a>`).join("")}</div><input class="i" id="fq" placeholder="Filter" aria-label="Filter files"><button class="btn sm" id="nf">${ico("plus").replace("<svg", '<svg width="14" height="14"')} File</button><button class="btn sm" id="nd">${ico("dir").replace("<svg", '<svg width="14" height="14"')} Folder</button><button class="btn sm" id="up">${ico("up").replace("<svg", '<svg width="14" height="14"')} Upload</button><input type="file" id="uf" multiple hidden></div>
      <div id="hot" class="hot"></div><div id="fl"><div class="ldg"><span class="spin"></span>Loading files…</div></div></div>`;
    b.querySelectorAll("[data-c]").forEach(a => a.onclick = () => { W.path = parts.slice(0, +a.dataset.c + 1).join("/"); files(b); });
    const r = await mc("ls", { path: W.path }); const fl = $("#fl", b); if (!fl) return;
    if (!r.ok) { fl.innerHTML = `<div class="msgbox"><h3>Could not open this folder</h3><div class="sub">${esc(r.error)}</div><button class="btn sm" id="rt">Try again</button></div>`; $("#rt", b).onclick = () => files(b); return; }
    const rows = r.text.split("\n").filter(Boolean).map(l => { const [t, s, m, n] = l.split("\t"); return { dir: t === "d", size: +s, mod: +m, name: n }; }).sort((x, y) => (y.dir - x.dir) || x.name.localeCompare(y.name));
    if (!W.path) { const has = n => rows.some(x => x.name === n && !x.dir), cfg = rows.some(x => x.name === "config" && x.dir); $("#hot", b).innerHTML = HOT.filter(([l, p]) => p.includes("/") ? cfg : has(p)).map(([l, p]) => `<button class="chip go" data-h="${esc(p)}">${esc(l)}</button>`).join(""); $("#hot", b).querySelectorAll("[data-h]").forEach(x => x.onclick = () => edit(x.dataset.h, () => { })); }
    const draw = q => { const list = rows.filter(f => f.name.toLowerCase().includes(q.toLowerCase()));
      fl.innerHTML = `<div class="ftw"><table class="ft"><thead><tr><th>Name</th><th class="sz">Size</th><th class="md">Modified</th><th class="ac"></th></tr></thead><tbody>${W.path ? `<tr class="r"><td colspan="4"><div class="nm" data-up="1">${ico("up", "fi")}<span>..</span></div></td></tr>` : ""}${list.map(f => { const i = rows.indexOf(f); return `<tr class="r"><td><div class="nm" data-o="${i}">${ico(f.dir ? "dir" : "file", "fi" + (f.dir ? " d" : ""))}<span>${esc(f.name)}</span></div></td><td class="sz">${f.dir ? "" : size(f.size)}</td><td class="md">${f.mod ? ago(f.mod) : ""}</td>
        <td class="ac">${f.dir ? "" : `<button class="ib" data-e="${i}" title="Edit" aria-label="Edit">${ico("edit")}</button><button class="ib" data-g="${i}" title="Download" aria-label="Download">${ico("dl")}</button>`}<button class="ib" data-r="${i}" title="Rename" aria-label="Rename">${ico("ren")}</button><button class="ib x" data-d="${i}" title="Delete" aria-label="Delete">${ico("del")}</button></td></tr>`; }).join("") || '<tr><td colspan="4"><div class="emp" style="margin:14px 0">Nothing here</div></td></tr>'}</tbody></table></div>`;
      const up = $("[data-up]", fl); if (up) up.onclick = () => { W.path = parts.slice(0, -1).join("/"); files(b); };
      fl.querySelectorAll("[data-o]").forEach(a => a.onclick = () => { const f = rows[+a.dataset.o]; if (f.dir) { W.path = full(f.name); files(b); } else edit(full(f.name), () => files(b)); });
      fl.querySelectorAll("[data-e]").forEach(a => a.onclick = () => edit(full(rows[+a.dataset.e].name), () => files(b)));
      fl.querySelectorAll("[data-g]").forEach(a => a.onclick = async () => { const f = rows[+a.dataset.g], x = await mc("read", { path: full(f.name) }); if (!x.ok) { toast(x.error, true); return; } const u = URL.createObjectURL(new Blob([x.text.trim() ? Uint8Array.from(atob(x.text.trim()), c => c.charCodeAt(0)) : new Uint8Array()])), l = document.createElement("a"); l.href = u; l.download = f.name; l.click(); setTimeout(() => URL.revokeObjectURL(u), 4000); });
      fl.querySelectorAll("[data-r]").forEach(a => a.onclick = () => { const f = rows[+a.dataset.r]; ask("Rename", "New name", f.name, async v => { const x = await mc("rename", { path: full(f.name), to: full(v) }); toast(x.ok ? "Renamed" : x.error, !x.ok); files(b); }); });
      fl.querySelectorAll("[data-d]").forEach(a => a.onclick = () => { const f = rows[+a.dataset.d]; M(`<h3>Delete ${esc(f.name)}?</h3><p class="sub">${f.dir ? "The whole folder and everything in it will be deleted." : "This file will be deleted."} This cannot be undone.</p><div class="row2" style="justify-content:flex-end;margin-top:18px"><button class="btn" data-close>Cancel</button><button class="btn red" id="dy">Delete</button></div>`, m => $("#dy", m).onclick = async () => { closeModal(); const x = await mc("rm", { path: full(f.name) }); toast(x.ok ? "Deleted" : x.error, !x.ok); files(b); }); }); };
    draw(""); $("#fq", b).oninput = e => draw(e.target.value);
    $("#nf", b).onclick = () => ask("New file", "File name", "", v => edit(full(v), () => files(b), true));
    $("#nd", b).onclick = () => ask("New folder", "Folder name", "", async v => { const x = await mc("mkdir", { path: full(v) }); toast(x.ok ? "Created" : x.error, !x.ok); files(b); });
    $("#up", b).onclick = () => $("#uf", b).click();
    $("#uf", b).onchange = async e => { for (const f of e.target.files) { if (f.size > 400 * 1024) { toast(f.name + " is bigger than 400 KB. Use Plugins for jar files.", true); continue; } const u = new Uint8Array(await f.arrayBuffer()); let s = ""; u.forEach(c => s += String.fromCharCode(c)); const x = await mc("write", { path: full(f.name), data_b64: btoa(s) }); toast(x.ok ? f.name + " uploaded" : x.error, !x.ok); } files(b); };
  }
  function ask(title, label, val, cb) {
    M(`<h3>${esc(title)}</h3><label class="f" style="display:block;margin-top:12px;font-size:13px;color:var(--mut)">${esc(label)}<input class="i" id="av" type="text" maxlength="120" value="${esc(val)}" autocomplete="off" style="margin-top:6px"></label><div class="row2" style="justify-content:flex-end;margin-top:18px"><button class="btn" data-close>Cancel</button><button class="btn w" id="ao">OK</button></div>`, m => { const i = $("#av", m); i.focus(); i.select(); const go = () => { const v = i.value.trim(); if (v) { closeModal(); cb(v); } }; $("#ao", m).onclick = go; i.onkeydown = e => { if (e.key === "Enter") go(); }; });
  }
  async function edit(path, done, isNew) {
    let txt = ""; if (!isNew) { const r = await mc("read", { path }); if (!r.ok) { toast(r.error, true); return; } txt = r.text.trim() ? b64d(r.text.trim()) : ""; }
    let dirty = false;
    const m = M(`<div class="ed"><div class="eh">${ico("file", "fi")}<b>${esc(path)}</b><span class="un" id="un" hidden>Unsaved changes</span><button class="btn sm" data-close id="ec">Close</button></div><textarea id="ed" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="File contents"></textarea>
      <div class="ef"><span class="sp" id="em">Ctrl+S saves. Restart the server for config changes to take effect.</span>${running() ? '<button class="btn sm" id="sr">Save and restart</button>' : ""}<button class="btn sm w" id="sv">Save</button></div></div>`, m => {
      const t = $("#ed", m); t.value = txt; t.focus();
      const save = async restart => { $("#sv", m).disabled = true; const x = await mc("write", { path, data_b64: b64e(t.value) }); $("#sv", m).disabled = false; if (!x.ok) { $("#em", m).textContent = x.error; $("#em", m).style.color = "var(--bad)"; return; } dirty = false; $("#un", m).hidden = true; toast("Saved"); closeModal(); done && done(); if (restart) power("restart"); };
      t.oninput = () => { dirty = true; $("#un", m).hidden = false; }; $("#sv", m).onclick = () => save(false); const sr = $("#sr", m); if (sr) sr.onclick = () => save(true);
      t.onkeydown = e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(false); } else if (e.key === "Tab") { e.preventDefault(); const s = t.selectionStart; t.value = t.value.slice(0, s) + "  " + t.value.slice(t.selectionEnd); t.selectionStart = t.selectionEnd = s + 2; dirty = true; $("#un", m).hidden = false; } };
    }, true);
    const ov = $("#ov"); ov.onclick = e => { if (e.target === ov && (!dirty || confirm("Close without saving?"))) ov.hidden = true; }; $("#ec", m).onclick = e => { if (dirty && !confirm("Close without saving?")) e.stopImmediatePropagation(); };
  }

  /* ---- plugins ---- */
  async function plugins(b) {
    b.innerHTML = `<div class="g2"><div class="stack"><div class="pn"><div class="hd"><div><h3>Installed plugins</h3><div class="d">Switch a plugin off to keep it without loading it.</div></div></div><div id="pb" class="msgbox" style="display:none"></div><div id="pl" class="lst"><div class="ldg"><span class="spin"></span>Loading…</div></div></div></div>
      <div class="stack"><div class="pn"><div class="hd"><div><h3>Add plugins</h3><div class="d">From Modrinth, for Paper ${esc(S().VER || "")}.</div></div></div><form class="row2" id="ps" style="flex-wrap:nowrap"><input class="i" id="pq" placeholder="Search, for example EssentialsX" maxlength="60"><button class="btn sm w">Search</button></form><div class="ph" id="pr" style="margin-top:14px"></div></div></div></div>`;
    const bar = () => { const e = $("#pb", b); if (!e) return; e.style.display = W.plug ? "grid" : "none"; e.innerHTML = W.plug ? '<h3>Restart to apply</h3><div class="sub">Plugin changes load when the server restarts.</div><button class="btn sm w" id="prs">Restart now</button>' : ""; const x = $("#prs", b); if (x) x.onclick = () => { W.plug = false; bar(); power("restart"); }; };
    const loadList = async () => { const r = await mc("plugins"); const el = $("#pl", b); if (!el) return; if (!r.ok) { el.innerHTML = `<div class="emp">${esc(r.error)}</div>`; return; }
      const rows = r.text.split("\n").filter(Boolean).map(l => { const [s, n] = l.split("\t"); return { s: +s, n, on: !n.endsWith(".disabled") }; });
      el.innerHTML = rows.length ? rows.map((p, i) => `<div class="it ${p.on ? "" : "off"}"><label class="sw"><input type="checkbox" data-t="${i}" ${p.on ? "checked" : ""} aria-label="Enable ${esc(p.n)}"><i></i></label><div class="nm">${esc(p.n.replace(/\.disabled$/, ""))}<small>${size(p.s)}${p.on ? "" : " · off"}</small></div><button class="ib x" data-rm="${i}" title="Remove" aria-label="Remove">${ico("del")}</button></div>`).join("") : '<div class="emp">No plugins yet. Add one from the right.</div>';
      el.querySelectorAll("[data-t]").forEach(x => x.onchange = async () => { const p = rows[+x.dataset.t], to = x.checked ? p.n.replace(/\.disabled$/, "") : p.n + ".disabled"; x.disabled = true; const r2 = await mc("rename", { path: "plugins/" + p.n, to: "plugins/" + to }); toast(r2.ok ? (x.checked ? "Plugin on" : "Plugin off") : r2.error, !r2.ok); if (r2.ok) { W.plug = true; bar(); } loadList(); });
      el.querySelectorAll("[data-rm]").forEach(x => x.onclick = () => { const p = rows[+x.dataset.rm]; M(`<h3>Remove ${esc(p.n.replace(/\.disabled$/, ""))}?</h3><p class="sub">The plugin file is deleted. Its settings folder stays.</p><div class="row2" style="justify-content:flex-end;margin-top:18px"><button class="btn" data-close>Cancel</button><button class="btn red" id="ry">Remove</button></div>`, m => $("#ry", m).onclick = async () => { closeModal(); const r2 = await mc("plugin_remove", { name: p.n }); toast(r2.ok ? "Removed" : r2.error, !r2.ok); if (r2.ok) { W.plug = true; bar(); } loadList(); }); }); };
    const search = async q => { const pr = $("#pr", b); pr.innerHTML = '<div class="ldg"><span class="spin"></span>Searching…</div>'; const r = await api("GET", `/api/servers/${sid}/mc/plugin_search?q=${encodeURIComponent(q)}&gv=${encodeURIComponent(S().VER || "")}`);
      if (!r.ok) { pr.innerHTML = `<div class="emp">${esc(r.error)}</div>`; return; }
      pr.innerHTML = r.hits.map((h, i) => `<div class="pcard">${h.icon ? `<img src="${esc(h.icon)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : `<div class="pi">${esc((h.title || "?")[0])}</div>`}<div style="min-width:0"><b>${esc(h.title)}</b><p>${esc(h.desc)}</p><div class="row2"><button class="btn sm" data-in="${i}">Install</button><span class="dl">${kfmt(h.downloads || 0)} downloads</span></div></div></div>`).join("") || '<div class="emp">Nothing found.</div>';
      pr.querySelectorAll("[data-in]").forEach(x => x.onclick = async () => { x.disabled = true; x.textContent = "Installing…"; const h = r.hits[+x.dataset.in];
        const f = await api("GET", `/api/servers/${sid}/mc/plugin_file?id=${encodeURIComponent(h.id)}&gv=${encodeURIComponent(S().VER || "")}`); if (!f.ok) { toast(f.error, true); x.disabled = false; x.textContent = "Install"; return; }
        const r2 = await mc("plugin_install", { url: f.url, name: f.name }, 150000); toast(r2.ok ? h.title + " installed" : r2.error, !r2.ok); x.textContent = r2.ok ? "Installed" : "Install"; x.disabled = r2.ok; if (r2.ok) { W.plug = true; bar(); } loadList(); }); };
    $("#ps", b).onsubmit = e => { e.preventDefault(); search($("#pq", b).value.trim()); }; bar(); loadList(); search("");
  }

  /* ---- backups ---- */
  async function backups(b) {
    b.innerHTML = `<div class="pn"><div class="hd"><div><h3>Backups</h3><div class="d">Worlds, plugins and settings. The newest 5 are kept. Logs are not included.</div></div><button class="btn w sm" id="mk">${ico("plus").replace("<svg", '<svg width="14" height="14"')} Create backup</button></div><div id="bl" class="lst"><div class="ldg"><span class="spin"></span>Loading…</div></div></div>`;
    const load = async () => { const r = await mc("backups"), el = $("#bl", b); if (!el) return; if (!r.ok) { el.innerHTML = `<div class="emp">${esc(r.error)}</div>`; return; }
      const rows = r.text.split("\n").filter(Boolean).map(l => { const [s, t, n] = l.split("\t"); return { s: +s, t: +t, n }; });
      el.innerHTML = rows.length ? rows.map((x, i) => `<div class="it"><div class="nm">${new Date(x.t * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}<small>${size(x.s)} · ${esc(x.n)}</small></div><button class="btn sm" data-rs="${i}">Restore</button><button class="ib x" data-bd="${i}" title="Delete" aria-label="Delete">${ico("del")}</button></div>`).join("") : '<div class="emp">No backups yet. Create one before you change worlds or plugins.</div>';
      el.querySelectorAll("[data-rs]").forEach(x => x.onclick = () => { const k = rows[+x.dataset.rs]; M(`<h3>Restore this backup?</h3><p class="sub">The server stops, files from the backup replace the current ones, then it starts again. Changes made after ${new Date(k.t * 1000).toLocaleString()} are lost. Tip: create a new backup first.</p><div class="row2" style="justify-content:flex-end;margin-top:18px"><button class="btn" data-close>Cancel</button><button class="btn red" id="yr">Restore</button></div>`, m => $("#yr", m).onclick = async () => { closeModal(); toast("Restoring… this can take a minute"); const r2 = await mc("backup_restore", { name: k.n }, 600000); toast(r2.ok ? "Backup restored" : r2.error, !r2.ok); refresh(); load(); }); });
      el.querySelectorAll("[data-bd]").forEach(x => x.onclick = async () => { const k = rows[+x.dataset.bd]; if (!confirm("Delete this backup?")) return; const r2 = await mc("backup_delete", { name: k.n }); toast(r2.ok ? "Deleted" : r2.error, !r2.ok); load(); }); };
    $("#mk", b).onclick = async () => { const x = $("#mk", b); x.disabled = true; x.innerHTML = '<span class="spin" style="width:14px;height:14px"></span> Creating…'; const r = await mc("backup_create", {}, 900000); toast(r.ok ? "Backup created" : r.error, !r.ok); const y = $("#mk", b); if (y) { y.disabled = false; y.innerHTML = "Create backup"; } load(); };
    load();
  }

  /* ---- network ---- */
  function network(b) {
    const st = S(), i = W.info || {}, p = (i.ports || [])[0], direct = p && i.host ? `${i.host.includes(":") ? "[" + i.host + "]" : i.host}:${p.public}` : "", has = st.PLAYIT_BIN === "1", act = st.PLAYIT === "active", s2 = has && st.CLAIM && !st.TUNNEL, cur = !has ? 1 : s2 ? 2 : !st.TUNNEL ? 3 : 4;
    const step = (n, h, d, extra) => `<div class="s ${cur === n ? "cur" : cur > n ? "ok" : ""}"><div class="n">${cur > n ? "✓" : n}</div><div style="min-width:0"><b>${h}</b><div class="sub" style="margin:2px 0 ${extra ? 10 : 0}px">${d}</div>${extra || ""}</div></div>`;
    b.innerHTML = `<div class="g2"><div class="stack"><div class="pn"><div class="hd"><div><h3>playit.gg</h3><div class="d">A free public address when your node has no IPv4 of its own.</div></div><span class="chip"><i class="dot ${act ? "on" : "off"}"></i>${!has ? "not installed" : act ? "running" : "stopped"}</span></div>
      <div class="stp">${step(1, "Install the agent", "Adds the playit agent to your VPS as a service.", !has ? '<button class="btn sm w" id="pi">Install playit</button>' : "")}
        ${step(2, "Connect your account", "Open the link, log in to playit.gg and approve this agent.", st.CLAIM ? `<a class="btn sm w" href="${esc(st.CLAIM)}" target="_blank" rel="noopener">Connect to playit.gg</a>` : "")}
        ${step(3, "Create a tunnel", "On playit.gg add a tunnel: Minecraft Java, local port 25565. Paste the address it gives you below.")}
        ${step(4, "Share the address", st.TUNNEL ? "Players can join with: <b>" + esc(st.TUNNEL) + "</b>" : "Shown here once the tunnel is up.")}</div>
      ${has ? '<button class="btn sm red" id="pr" style="margin-top:14px">Remove playit</button>' : ""}</div></div>
      <div class="stack"><div class="pn"><div class="hd"><h3>Node address</h3></div><div class="d">Works when this node has a public IPv4.</div>${direct ? `<div class="join">${esc(direct)}</div><div class="row2" style="margin-top:12px"><button class="btn sm" id="cd">Copy</button></div>` : '<div class="emp">No forwarded port yet. Add 25565 on the Network tab of your VPS.</div>'}</div>
      <div class="pn"><div class="hd"><h3>Address shown to players</h3></div><div class="d">Using your own domain or a playit address? Save it, it appears on the Overview.</div><form class="row2" id="af" style="flex-wrap:nowrap"><input class="i" id="av" value="${esc(st.ADDR || "")}" placeholder="play.example.com or name.ply.gg:12345" maxlength="120"><button class="btn sm w">Save</button></form></div></div></div>`;
    const pi = $("#pi", b); if (pi) pi.onclick = async () => { pi.disabled = true; pi.textContent = "Installing…"; const r = await mc("playit_install", {}, 120000); if (r.ok) W.st = parseStatus(r.text); else toast(r.error, true); network(b); };
    const pr = $("#pr", b); if (pr) pr.onclick = async () => { if (!confirm("Remove the playit agent from this VPS?")) return; const r = await mc("playit_remove"); if (r.ok) W.st = parseStatus(r.text); network(b); };
    const cd = $("#cd", b); if (cd) cd.onclick = () => copy(direct);
    $("#af", b).onsubmit = async e => { e.preventDefault(); const r = await mc("addr_set", { addr: $("#av", b).value.trim() }); toast(r.ok ? "Saved" : r.error, !r.ok); if (r.ok) refresh(); };
  }

  /* ---- settings (server.properties) ---- */
  const FIELDS = [["General", [["motd", "Server message", "text", "A Minecraft Server"], ["max-players", "Max players", "number", "20"], ["gamemode", "Default game mode", ["survival", "creative", "adventure", "spectator"], "survival"], ["difficulty", "Difficulty", ["peaceful", "easy", "normal", "hard"], "easy"], ["hardcore", "Hardcore", "bool", "false", "Players are banned on death"]]],
    ["World", [["view-distance", "View distance (chunks)", "number", "10"], ["simulation-distance", "Simulation distance", "number", "10"], ["spawn-protection", "Spawn protection (blocks)", "number", "16"], ["allow-nether", "Nether", "bool", "true", "Allow travel to the Nether"], ["generate-structures", "Structures", "bool", "true", "Villages, temples and more"]]],
    ["Players and access", [["online-mode", "Online mode", "bool", "true", "Only paid Minecraft accounts"], ["white-list", "Whitelist", "bool", "false", "Only listed players can join"], ["enforce-whitelist", "Enforce whitelist", "bool", "false", "Kick unlisted players when it turns on"], ["pvp", "PvP", "bool", "true", "Players can hurt each other"], ["allow-flight", "Allow flight", "bool", "false", "Needed by some plugins and mods"], ["enable-command-block", "Command blocks", "bool", "false", "Allow command blocks to run"]]]];
  async function settings(b) {
    b.innerHTML = '<div class="ldg"><span class="spin"></span>Loading server.properties…</div>';
    const r = await mc("read", { path: "server.properties" }); if (!$("#mcb", root) || W.tab !== "settings") return;
    if (!r.ok) { b.innerHTML = `<div class="msgbox"><h3>Settings are not ready yet</h3><div class="sub">${esc(r.error)}. server.properties is created the first time the server starts.</div><button class="btn sm w" id="ss0">Start server</button></div>`; $("#ss0", b).onclick = () => power("start"); return; }
    const text = r.text.trim() ? b64d(r.text.trim()) : "", get = (k, d) => { const m = text.match(new RegExp("^" + k + "=(.*)$", "m")); return m ? m[1].trim() : d; };
    b.innerHTML = `<div class="pn">${FIELDS.map(([g, fs]) => `<div class="sec">${g}</div><div class="fg">${fs.map(([k, l, t, d, h]) => t === "bool" ? `<div class="tg"><span>${esc(l)}<small>${esc(h || "")}</small></span><label class="sw"><input type="checkbox" data-k="${k}" ${get(k, d) === "true" ? "checked" : ""} aria-label="${esc(l)}"><i></i></label></div>`
        : `<label>${esc(l)}${Array.isArray(t) ? `<select class="i" data-k="${k}">${t.map(o => `<option ${get(k, d) === o ? "selected" : ""}>${o}</option>`).join("")}</select>` : `<input class="i" type="${t}" data-k="${k}" value="${esc(get(k, d))}" maxlength="120" ${t === "number" ? 'inputmode="numeric" min="0"' : ""}>`}</label>`).join("")}</div>`).join("")}
      <div class="row2" style="margin-top:22px"><button class="btn w" id="ss">Save settings</button>${running() ? '<button class="btn" id="sr2">Save and restart</button>' : ""}<button class="btn ghost" id="so2" style="margin-left:auto">Edit raw file</button></div><div class="msg" id="sm"></div></div>`;
    const save = async restart => { let t = text; b.querySelectorAll("[data-k]").forEach(el => { const k = el.dataset.k, v = (el.type === "checkbox" ? String(el.checked) : el.value).replace(/[\r\n]/g, " "); const re = new RegExp("^" + k + "=.*$", "m"); t = re.test(t) ? t.replace(re, () => k + "=" + v) : t.replace(/\n?$/, "\n" + k + "=" + v + "\n"); });
      const x = await mc("write", { path: "server.properties", data_b64: b64e(t) }); $("#sm", b).textContent = x.ok ? "" : x.error; toast(x.ok ? "Settings saved" : x.error, !x.ok); if (x.ok && restart) power("restart"); else if (x.ok) toast("Restart the server to apply"); };
    $("#ss", b).onclick = () => save(false); const s2 = $("#sr2", b); if (s2) s2.onclick = () => save(true); $("#so2", b).onclick = () => edit("server.properties", () => settings(b));
  }

  async function boot() {
    root.innerHTML = '<div class="mcw"><div class="ldg"><span class="spin"></span>Opening your Minecraft panel…</div></div>';
    const i = await api("GET", `/api/servers/${sid}/mc/info`); if (!i.ok) { root.innerHTML = `<div class="mcw"><div class="msgbox"><h3>Could not open the panel</h3><div class="sub">${esc(i.error)}</div><button class="btn sm" onclick="location.reload()">Try again</button></div></div>`; return; }
    W.info = i; frame(); if (i.installed && i.vps_status === "running") refresh(); schedule();
  }
  window.addEventListener("hashchange", () => { const t = (location.hash || "#overview").slice(1); if (TABS.some(x => x[0] === t) && t !== W.tab && W.framed) { W.tab = t; paintTabs(); tab(); } });
  boot();
})();
