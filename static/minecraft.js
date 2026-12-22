"use strict";
/* Minecraft panel: overview, console, file manager + editor, plugins (Modrinth), address / playit.gg, settings. */
(() => {
  const root = document.getElementById("mc"), sid = +root.dataset.sid, W = { tab: (location.hash || "#overview").slice(1), st: null, info: null, path: "", timer: null };
  const TABS = [["overview", "Overview"], ["console", "Console"], ["files", "Files"], ["plugins", "Plugins"], ["address", "Address"], ["settings", "Settings"]];
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const b64e = s => { const u = new TextEncoder().encode(s); let b = ""; u.forEach(c => b += String.fromCharCode(c)); return btoa(b); };
  const b64d = s => new TextDecoder().decode(Uint8Array.from(atob(s), c => c.charCodeAt(0)));
  const size = n => n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : n > 1024 ? Math.round(n / 1024) + " KB" : n + " B";
  async function mc(op, args) {                                   // queue an operation, wait for the worker to finish it
    const r = await api("POST", `/api/servers/${sid}/mc`, { op, args: args || {} }); if (!r.ok) return { ok: false, error: r.error };
    for (let i = 0; i < 90; i++) {
      await sleep(i < 4 ? 700 : 1500); const x = await api("GET", `/api/servers/${sid}/mc/${r.id}`);
      if (!x.ok) return { ok: false, error: x.error }; if (x.status === "done") return { ok: true, text: x.result }; if (x.status === "failed") return { ok: false, error: x.error || "Failed" };
    }
    return { ok: false, error: "The VPS is taking too long to answer. Try again." };
  }
  function parseStatus(t) {
    const o = {}, i = t.indexOf("AXMC_LOG"); const head = i < 0 ? t : t.slice(0, i); o.log = i < 0 ? "" : t.slice(i + 9);
    head.split("\n").forEach(l => { const m = l.match(/^([A-Z_]+) ?(.*)$/); if (m) o[m[1]] = m[2]; }); return o;
  }
  async function refresh() { const r = await mc("status"); if (r.ok) { W.st = parseStatus(r.text); if (document.querySelector("#ov:not([hidden])")) return r;
    if (W.tab === "console") { const lg = document.getElementById("lg"); if (lg) { const atEnd = lg.scrollTop + lg.clientHeight >= lg.scrollHeight - 20; lg.textContent = W.st.log || "No log yet."; if (atEnd) lg.scrollTop = lg.scrollHeight; } }
    else if (W.tab === "overview" || (W.tab === "address" && !(document.activeElement && document.activeElement.tagName === "INPUT"))) draw(); } return r; }
  const pill = s => `<span class="pill ${s === "active" ? "running" : ""}"><i></i>${s === "active" ? "Online" : s === "activating" ? "Starting" : s ? "Offline" : "Unknown"}</span>`;
  const joinAddr = () => { const st = W.st || {}, i = W.info || {}; if (st.ADDR) return st.ADDR; if (st.TUNNEL) return st.TUNNEL; const p = (i.ports || [])[0]; return p && i.host ? `${i.host.includes(":") ? "[" + i.host + "]" : i.host}:${p.public}` : ""; };
  function shell(body) {
    root.innerHTML = `<div class="mcw"><a class="sub" href="/servers/${sid}#apps">← Back to ${esc((W.info || {}).name || "VPS")}</a><h1>Minecraft server</h1>
      <div class="mct">${TABS.map(([k, l]) => `<a data-t="${k}" class="${W.tab === k ? "on" : ""}">${l}</a>`).join("")}</div><div id="mcb">${body}</div></div>`;
    root.querySelectorAll("[data-t]").forEach(a => a.onclick = () => { W.tab = a.dataset.t; location.hash = W.tab; draw(); });
  }
  function draw() {
    const i = W.info; if (!i) return;
    if (!i.installed) { shell(`<div class="card"><h3>${i.task && ["queued", "running"].includes(i.task.status) ? "Installing… " + i.task.progress + "%" : "Minecraft is not installed yet"}</h3><div class="d">${esc(i.task && i.task.step || "Install it from the Apps tab of your VPS.")}</div><a class="btn sm" href="/servers/${sid}#apps">Open Apps</a></div>`); return; }
    if (i.vps_status !== "running") { shell(`<div class="card"><h3>Your VPS is not running</h3><div class="d">Start it from the VPS page, then come back.</div><a class="btn sm" href="/servers/${sid}">Open VPS</a></div>`); return; }
    shell(""); const b = document.getElementById("mcb"); ({ overview, console: consoleTab, files, plugins, address, settings }[W.tab] || overview)(b);
  }
  function overview(b) {
    const st = W.st; if (!st) { b.innerHTML = '<div class="card"><div class="sub">Asking your VPS…</div></div>'; return; }
    const a = joinAddr();
    b.innerHTML = `<div class="mcg"><div class="card"><div class="row sp"><h3>Server</h3>${pill(st.STATE)}</div><dl class="kv"><dt>Version</dt><dd>${esc(st.VER || "-")}</dd><dt>Memory in use</dt><dd>${esc(st.RAM || 0)} MB</dd><dt>Port</dt><dd>${esc(st.PORT || "25565")}</dd></dl>
      <div class="row" style="gap:8px;margin-top:12px;flex-wrap:wrap"><button class="btn sm" data-p="start" ${st.STATE === "active" ? "disabled" : ""}>Start</button><button class="btn sm" data-p="restart">Restart</button><button class="btn sm red" data-p="stop" ${st.STATE !== "active" ? "disabled" : ""}>Stop</button></div><div class="msg" id="pm"></div></div>
      <div class="card"><h3>Join address</h3>${a ? `<div class="mcbig">${esc(a)}</div><button class="btn sm" id="cp" style="margin-top:10px">Copy</button>` : '<div class="d">No address yet. Open the Address tab to get one with playit.gg.</div>'}</div></div>
      ${st.STATE !== "active" && st.log ? `<div class="card" style="margin-top:14px"><h3>Last log lines</h3><pre class="mcl">${esc(st.log.split("\n").slice(-25).join("\n"))}</pre></div>` : ""}`;
    b.querySelectorAll("[data-p]").forEach(x => x.onclick = async () => { b.querySelectorAll("[data-p]").forEach(y => y.disabled = true); $("#pm", b).textContent = "Please wait…"; const r = await mc(x.dataset.p); if (r.ok) W.st = parseStatus(r.text); else toast(r.error, true); draw(); });
    const cp = $("#cp", b); if (cp) cp.onclick = () => { navigator.clipboard && navigator.clipboard.writeText(a).then(() => toast("Copied")); };
  }
  function consoleTab(b) {
    const st = W.st || {};
    b.innerHTML = `<div class="card"><div class="row sp"><h3>Console</h3>${pill(st.STATE)}</div><pre class="mcl" id="lg">${esc(st.log || "No log yet.")}</pre>
      <form class="mcf" id="cf"><input class="i" id="cmd" placeholder="Type a command, e.g. say hello or op YourName" maxlength="200" autocomplete="off" autocapitalize="off"><button class="btn sm">Send</button></form><div class="msg" id="cm"></div></div>`;
    const lg = $("#lg", b); lg.scrollTop = lg.scrollHeight;
    $("#cf", b).onsubmit = async e => { e.preventDefault(); const v = $("#cmd", b).value.trim(); if (!v) return; $("#cmd", b).value = ""; const r = await mc("cmd", { cmd: v }); $("#cm", b).textContent = r.ok ? "Sent" : r.error; $("#cm", b).className = "msg" + (r.ok ? "" : " err"); await sleep(1200); await refresh(); };
  }
  async function files(b) {
    const parts = W.path ? W.path.split("/") : [];
    b.innerHTML = `<div class="card"><div class="row sp"><div class="sub">/ ${parts.map((p, i) => `<a data-c="${i}" style="cursor:pointer">${esc(p)}</a>`).join(" / ")}</div><div class="row" style="gap:8px"><button class="btn sm ghost" id="nf">New file</button><button class="btn sm ghost" id="nd">New folder</button></div></div><ul class="mcfl" id="fl"><li class="sub">Loading…</li></ul></div>`;
    $("a[data-c]", b) && b.querySelectorAll("[data-c]").forEach(a => a.onclick = () => { W.path = parts.slice(0, +a.dataset.c + 1).join("/"); files(b); });
    const r = await mc("ls", { path: W.path }); const fl = $("#fl", b); if (!fl) return;
    if (!r.ok) { fl.innerHTML = `<li class="msg err">${esc(r.error)}</li>`; return; }
    const rows = r.text.split("\n").filter(Boolean).map(l => { const [t, s, , n] = l.split("\t"); return { dir: t === "d", size: +s, name: n }; }).sort((x, y) => (y.dir - x.dir) || x.name.localeCompare(y.name));
    fl.innerHTML = (W.path ? '<li><a data-up="1">⬆ ..</a></li>' : "") + (rows.map((f, i) => `<li><a data-i="${i}">${f.dir ? "📁" : "📄"} ${esc(f.name)}</a><span class="sz">${f.dir ? "" : size(f.size)}</span><button class="btn ghost sm" data-r="${i}">Rename</button><button class="btn ghost sm red" data-d="${i}">Delete</button></li>`).join("") || '<li class="sub">Empty folder</li>');
    const full = n => (W.path ? W.path + "/" : "") + n;
    const up = $("[data-up]", fl); if (up) up.onclick = () => { W.path = parts.slice(0, -1).join("/"); files(b); };
    fl.querySelectorAll("[data-i]").forEach(a => a.onclick = () => { const f = rows[+a.dataset.i]; if (f.dir) { W.path = full(f.name); files(b); } else edit(full(f.name), () => files(b)); });
    fl.querySelectorAll("[data-r]").forEach(a => a.onclick = () => { const f = rows[+a.dataset.r]; ask("Rename", "New name", f.name, async v => { const x = await mc("rename", { path: full(f.name), to: full(v) }); toast(x.ok ? "Renamed" : x.error, !x.ok); files(b); }); });
    fl.querySelectorAll("[data-d]").forEach(a => a.onclick = () => { const f = rows[+a.dataset.d]; modal(`<h3>Delete ${esc(f.name)}?</h3><p class="sub">${f.dir ? "The whole folder and everything in it will be deleted." : "This file will be deleted."} This cannot be undone.</p><div class="row" style="justify-content:flex-end;gap:10px;margin-top:16px"><button class="btn ghost" data-close>Cancel</button><button class="btn red" id="dy">Delete</button></div>`, m => $("#dy", m).onclick = async () => { closeModal(); const x = await mc("rm", { path: full(f.name) }); toast(x.ok ? "Deleted" : x.error, !x.ok); files(b); }); });
    $("#nf", b).onclick = () => ask("New file", "File name", "", v => edit(full(v), () => files(b), true));
    $("#nd", b).onclick = () => ask("New folder", "Folder name", "", async v => { const x = await mc("mkdir", { path: full(v) }); toast(x.ok ? "Created" : x.error, !x.ok); files(b); });
  }
  function ask(title, label, val, cb) {
    modal(`<h3>${esc(title)}</h3><label class="afld">${esc(label)}<input id="av" type="text" maxlength="120" value="${esc(val)}" autocomplete="off"></label><div class="row" style="justify-content:flex-end;gap:10px;margin-top:16px"><button class="btn ghost" data-close>Cancel</button><button class="btn" id="ao">OK</button></div>`, m => $("#ao", m).onclick = () => { const v = $("#av", m).value.trim(); if (v) { closeModal(); cb(v); } });
  }
  async function edit(path, done, isNew) {
    let txt = ""; if (!isNew) { const r = await mc("read", { path }); if (!r.ok) { toast(r.error, true); return; } txt = r.text.trim() ? b64d(r.text.trim()) : ""; }
    modal(`<h3>${esc(path)}</h3><textarea class="mced" id="ed" spellcheck="false" autocapitalize="off" autocomplete="off"></textarea><div class="row" style="justify-content:flex-end;gap:10px;margin-top:12px"><button class="btn ghost" data-close>Close</button><button class="btn" id="sv">Save</button></div><div class="msg" id="em"></div><div class="sub" style="font-size:12px">Restart the server for config changes to take effect.</div>`, m => {
      $("#ed", m).value = txt; $("#sv", m).onclick = async () => { $("#sv", m).disabled = true; const x = await mc("write", { path, data_b64: b64e($("#ed", m).value) }); $("#sv", m).disabled = false; if (x.ok) { toast("Saved"); closeModal(); done && done(); } else { $("#em", m).textContent = x.error; $("#em", m).className = "msg err"; } };
    });
  }
  async function plugins(b) {
    b.innerHTML = `<div class="card"><h3>Installed plugins</h3><div id="pl" class="sub">Loading…</div></div><div class="card" style="margin-top:14px"><h3>Add plugins</h3><div class="d">Search Modrinth. Only plugins that work with Minecraft ${esc((W.st || {}).VER || "your version")} on Paper are listed.</div>
      <form class="mcf" id="ps"><input class="i" id="pq" placeholder="Search, e.g. EssentialsX, LuckPerms" maxlength="60"><button class="btn sm">Search</button></form><div class="mcg" id="pr" style="margin-top:14px"></div><div class="msg" id="pm"></div></div>`;
    const loadList = async () => { const r = await mc("plugins"); const el = $("#pl", b); if (!el) return; if (!r.ok) { el.textContent = r.error; return; }
      const rows = r.text.split("\n").filter(Boolean).map(l => { const [s, n] = l.split("\t"); return { s: +s, n }; });
      el.innerHTML = rows.length ? `<ul class="mcfl">${rows.map((p, i) => `<li><span style="flex:1;word-break:break-all">${esc(p.n)}</span><span class="sz">${size(p.s)}</span><button class="btn ghost sm red" data-rm="${i}">Remove</button></li>`).join("")}</ul>` : "No plugins yet.";
      el.querySelectorAll("[data-rm]").forEach(x => x.onclick = async () => { const r2 = await mc("plugin_remove", { name: rows[+x.dataset.rm].n }); toast(r2.ok ? "Removed. Restart to apply." : r2.error, !r2.ok); loadList(); }); };
    const search = async q => { const pr = $("#pr", b); pr.innerHTML = '<div class="sub">Searching…</div>'; const r = await api("GET", `/api/servers/${sid}/mc/plugin_search?q=${encodeURIComponent(q)}&gv=${encodeURIComponent((W.st || {}).VER || "")}`);
      if (!r.ok) { pr.innerHTML = `<div class="msg err">${esc(r.error)}</div>`; return; }
      pr.innerHTML = r.hits.map((h, i) => `<div class="card mcp">${h.icon ? `<img src="${esc(h.icon)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : '<div class="ph"></div>'}<div style="min-width:0"><b>${esc(h.title)}</b><div class="sub" style="font-size:12px">${esc(h.desc)}</div><button class="btn sm" data-in="${i}" style="margin-top:8px">Install</button></div></div>`).join("") || '<div class="sub">Nothing found.</div>';
      pr.querySelectorAll("[data-in]").forEach(x => x.onclick = async () => { x.disabled = true; x.textContent = "Installing…"; const h = r.hits[+x.dataset.in];
        const f = await api("GET", `/api/servers/${sid}/mc/plugin_file?id=${encodeURIComponent(h.id)}&gv=${encodeURIComponent((W.st || {}).VER || "")}`); if (!f.ok) { toast(f.error, true); x.disabled = false; x.textContent = "Install"; return; }
        const r2 = await mc("plugin_install", { url: f.url, name: f.name }); toast(r2.ok ? h.title + " installed. Restart to load it." : r2.error, !r2.ok); x.textContent = r2.ok ? "Installed" : "Install"; x.disabled = r2.ok; loadList(); }); };
    $("#ps", b).onsubmit = e => { e.preventDefault(); search($("#pq", b).value.trim()); };
    loadList(); search("");
  }
  function address(b) {
    const st = W.st || {}, i = W.info || {}, p = (i.ports || [])[0], direct = p && i.host ? `${i.host.includes(":") ? "[" + i.host + "]" : i.host}:${p.public}` : "";
    const pt = st.PLAYIT_BIN === "1";
    b.innerHTML = `<div class="mcg"><div class="card"><h3>Node address</h3><div class="d">Works when this node has a public IPv4 address.</div>${direct ? `<div class="mcbig">${esc(direct)}</div>` : '<div class="sub">No forwarded port yet. Add 25565 on the Network tab of your VPS.</div>'}</div>
      <div class="card"><div class="row sp"><h3>playit.gg</h3><span class="pill ${st.PLAYIT === "active" ? "running" : ""}"><i></i>${!pt ? "not installed" : st.PLAYIT === "active" ? "running" : "stopped"}</span></div>
      <div class="d">No public IPv4 on the node? playit.gg gives your server a free address that players can join.</div>
      ${!pt ? '<button class="btn sm" id="pi">Install playit</button>' : `${st.CLAIM ? `<div class="d" style="margin-top:10px"><b>Step 1.</b> Open this link, log in to playit.gg and approve the agent:</div><a class="btn sm" href="${esc(st.CLAIM)}" target="_blank" rel="noopener">Connect to playit.gg</a>` : ""}
        ${st.TUNNEL ? `<div class="d" style="margin-top:10px">Your playit address:</div><div class="mcbig">${esc(st.TUNNEL)}</div>` : '<div class="d" style="margin-top:10px"><b>Step 2.</b> In playit.gg, add a tunnel: Minecraft Java, local port 25565. Then paste the address it shows below.</div>'}
        <button class="btn ghost sm red" id="pr" style="margin-top:12px">Remove playit</button>`}<div class="msg" id="am"></div></div>
      <div class="card"><h3>Address to show players</h3><div class="d">If you use your own domain or a playit address, save it here. It will show on the Overview.</div><form class="mcf" id="af"><input class="i" id="av" value="${esc(st.ADDR || "")}" placeholder="name.joinmc.link or name.ply.gg:12345" maxlength="120"><button class="btn sm">Save</button></form></div></div>`;
    const pi = $("#pi", b); if (pi) pi.onclick = async () => { pi.disabled = true; $("#am", b).textContent = "Installing playit, this takes about 20 seconds…"; const r = await mc("playit_install"); if (r.ok) W.st = parseStatus(r.text); else toast(r.error, true); draw(); };
    const pr = $("#pr", b); if (pr) pr.onclick = async () => { const r = await mc("playit_remove"); if (r.ok) W.st = parseStatus(r.text); draw(); };
    $("#af", b).onsubmit = async e => { e.preventDefault(); const r = await mc("addr_set", { addr: $("#av", b).value.trim() }); toast(r.ok ? "Saved" : r.error, !r.ok); if (r.ok) refresh(); };
  }
  async function settings(b) {
    b.innerHTML = '<div class="card"><div class="sub">Loading server.properties…</div></div>';
    const r = await mc("read", { path: "server.properties" }); if (!r.ok) { b.innerHTML = `<div class="card"><div class="msg err">${esc(r.error)}</div><div class="sub">server.properties is created the first time the server starts.</div></div>`; return; }
    const text = r.text.trim() ? b64d(r.text.trim()) : "", get = k => { const m = text.match(new RegExp("^" + k + "=(.*)$", "m")); return m ? m[1].trim() : ""; };
    const F = [["motd", "Server message (MOTD)", "text"], ["max-players", "Max players", "text"], ["difficulty", "Difficulty", ["peaceful", "easy", "normal", "hard"]], ["gamemode", "Default game mode", ["survival", "creative", "adventure", "spectator"]], ["pvp", "PvP", ["true", "false"]], ["online-mode", "Only paid Minecraft accounts (online mode)", ["true", "false"]], ["white-list", "Whitelist", ["false", "true"]], ["view-distance", "View distance", "text"]];
    b.innerHTML = `<div class="card mcset"><h3>Server settings</h3>${F.map(([k, l, t]) => `<label>${esc(l)}${Array.isArray(t) ? `<select data-k="${k}">${t.map(o => `<option ${get(k) === o ? "selected" : ""}>${o}</option>`).join("")}</select>` : `<input type="text" data-k="${k}" value="${esc(get(k))}" maxlength="120">`}</label>`).join("")}
      <div class="row" style="margin-top:16px;gap:10px"><button class="btn" id="ss">Save</button></div><div class="msg" id="sm"></div><div class="sub" style="font-size:12px;margin-top:8px">Restart the server after saving. For everything else, use the Files tab.</div></div>`;
    $("#ss", b).onclick = async () => { let t = text; b.querySelectorAll("[data-k]").forEach(el => { const k = el.dataset.k, v = el.value.replace(/[\r\n]/g, " "); t = new RegExp("^" + k + "=.*$", "m").test(t) ? t.replace(new RegExp("^" + k + "=.*$", "m"), () => k + "=" + v) : t.replace(/\n?$/, "\n" + k + "=" + v + "\n"); });
      const x = await mc("write", { path: "server.properties", data_b64: b64e(t) }); $("#sm", b).textContent = x.ok ? "Saved. Restart the server to apply." : x.error; $("#sm", b).className = "msg" + (x.ok ? "" : " err"); };
  }
  async function boot() {
    const i = await api("GET", `/api/servers/${sid}/mc/info`); if (!i.ok) { root.innerHTML = `<div class="card"><div class="msg err">${esc(i.error)}</div></div>`; return; }
    W.info = i; draw(); if (i.installed && i.vps_status === "running") { await refresh(); draw(); }
    clearInterval(W.timer); W.timer = setInterval(async () => { if (document.hidden) return; if (W.info.installed) refresh(); else { const j = await api("GET", `/api/servers/${sid}/mc/info`); if (j.ok) { const was = W.info.installed; W.info = j; if (j.installed && !was) boot(); else draw(); } } }, 6000);
  }
  boot();
})();
