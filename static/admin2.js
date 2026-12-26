"use strict";
/* Admin extras: custom SSH nodes, node health on Overview, give-BOLTs-to-all, admin console into any VPS. */
(() => {
const A = window.AXADM; if (!A) return;
const { S, pane, hdr, tbl, yn, canW, isOwner } = A;
const gb = b => b ? (b / 1073741824).toFixed(b < 1e10 ? 1 : 0) + " GB" : "-";
const bar = (p, t) => `<div style="height:6px;border-radius:4px;background:rgba(255,255,255,.08);overflow:hidden;margin-top:4px"><i style="display:block;height:100%;width:${Math.max(2, Math.min(100, p))}%;background:${p > 90 ? "#ff5d5d" : p > 70 ? "#f5b942" : "#4ade80"}"></i></div>`;
const hp = h => `<span class="pill ${h === "online" ? "running" : ""}"><i></i>${esc(h || "unknown")}</span>`;

/* ---------- Overview: wrap the original and add node health + give-all ---------- */
const ov = S.overview;
S.overview = async () => {
  await ov(); const r = await api("GET", "/api/admin/stats"); if (!r.ok || A.pane.querySelector("#nh")) return;
  const nodes = r.nodes || [];
  const box = document.createElement("div"); box.id = "nh"; box.style.marginTop = "16px";
  box.innerHTML = `<div class="card"><div class="row sp"><div><h3>Nodes</h3><div class="d">Health and capacity</div></div><div class="row" style="gap:8px">${canW ? '<button class="btn sm" id="sl">🏷 Run a sale</button>' : ""}${isOwner ? '<button class="btn w sm" id="ga">🎁 Give BOLTs to everyone</button>' : ""}</div></div>
   <div class="grid g2" style="margin-top:12px">${nodes.map(n => { const used = n.disk ? (n.disk - (n.free || 0)) / n.disk * 100 : 0, sp = n.cap ? n.servers / n.cap * 100 : 0;
     return `<div class="card" style="background:rgba(255,255,255,.03)"><div class="row sp"><b>${esc(n.flag || "")} ${esc(n.name)}</b>${hp(n.health)}</div><div class="sub">${n.transport === "ssh" ? "SSH node" : "This machine"} • ${n.cpu || "?"} vCPU • ${gb(n.ram)} RAM${n.load != null ? " • load " + n.load : ""}</div>
     <div class="sub" style="margin-top:8px">Servers ${n.servers}/${n.cap}</div>${bar(sp)}<div class="sub" style="margin-top:8px">Disk ${gb(n.disk - (n.free || 0))} / ${gb(n.disk)}</div>${bar(used)}</div>`; }).join("") || '<div class="sub">No nodes</div>'}</div></div>`;
  A.pane.appendChild(box);
  const sl = $("#sl"); if (sl) sl.onclick = () => modal(`<h3>Run a sale</h3><p class="sub">Discounts the first month of new deploys. Set 0% to end a sale.</p><label class="f">Discount %</label><input class="i" id="slp" type="number" min="0" max="90" value="20"><label class="f">Lasts (hours)</label><input class="i" id="slh" type="number" min="1" value="48"><div class="msg" id="slm"></div><div class="row" style="margin-top:14px;justify-content:flex-end"><button class="btn" data-close>Cancel</button><button class="btn w" id="slok">Apply to all plans</button></div>`, m => $("#slok", m).onclick = async () => { const x = await api("POST", "/api/admin/sale", { pct: +$("#slp", m).value, hours: +$("#slh", m).value, plan: "all" }); if (x.ok) { closeModal(); toast("Sale updated on " + x.plans + " plans"); } else { $("#slm", m).textContent = x.error; $("#slm", m).className = "msg"; } });
  const g = $("#ga"); if (g) g.onclick = () => modal(`<h3>Give BOLTs to everyone</h3><p class="sub">Credits every non-banned account. Recorded in the ledger and audit log. Max 1,000,000 each.</p>
    <label class="f">Amount each</label><input class="i" id="gam" type="number" min="1" placeholder="e.g. 50"><label class="f">Reason (shown in ledger)</label><input class="i" id="grs" placeholder="Diwali gift">
    <label class="f row sp" style="margin-top:14px">Only users with Discord linked<span class="sw"><input type="checkbox" id="gdo"><i></i></span></label><div class="msg" id="gm"></div>
    <div class="row" style="margin-top:14px;justify-content:flex-end"><button class="btn" data-close>Cancel</button><button class="btn w" id="gok">Send</button></div>`, m => {
      $("#gok", m).onclick = async () => { const amt = parseInt($("#gam", m).value, 10); if (!(amt > 0)) { $("#gm", m).textContent = "Enter an amount"; $("#gm", m).className = "msg"; return; }
        if (!confirm("Give " + amt + " BOLTs to every user?")) return;
        const x = await api("POST", "/api/admin/giveall", { amount: amt, reason: $("#grs", m).value, discord_only: $("#gdo", m).checked });
        $("#gm", m).className = "msg" + (x.ok ? " ok" : ""); $("#gm", m).textContent = x.ok ? "Sent to " + x.users + " users" : x.error; };
    });
};

/* ---------- Nodes (custom: local + any SSH / Pinggy host with password) ---------- */
function nodeForm(old, reload) {
  const o = old || { transport: "ssh", max_servers: 20, enabled: 1, direct_ssh: 1, listen: "0.0.0.0", ssh_port: 22, ssh_user: "root" };
  const tgt = old && old.ssh_host ? `${old.ssh_host}:${old.ssh_port}` : "";
  modal(`<h3>${old ? "Edit node" : "Add node"}</h3>
  <label class="f">Name</label><input class="i" id="nn" value="${esc(o.name || "")}" placeholder="Mumbai-1">
  <div class="grid g2"><div><label class="f">Location</label><input class="i" id="nl" value="${esc(o.location || "")}" placeholder="India"></div><div><label class="f">Flag code</label><input class="i" id="nf" value="${esc(o.flag || "")}" placeholder="IN"></div></div>
  <label class="f">Connection</label><select class="i" id="nt"><option value="ssh" ${o.transport === "ssh" ? "selected" : ""}>SSH (remote machine / Pinggy)</option><option value="local" ${o.transport !== "ssh" ? "selected" : ""}>This machine</option></select>
  <div id="sshf">
    <label class="f">SSH address</label><input class="i" id="ntg" value="${esc(tgt)}" placeholder="host:port  •  tcp://abc.a.pinggy.link:12345  •  ssh root@1.2.3.4 -p 2222" autocapitalize="off" autocomplete="off">
    <div class="sub" style="margin-top:4px">Paste a Pinggy address (run <code>ssh -p 443 -R0:localhost:22 tcp@free.pinggy.io</code> on the node) or any SSH host. sshx links cannot be used here.</div>
    <div class="grid g2"><div><label class="f">SSH user</label><input class="i" id="nu" value="${esc(o.ssh_user || "root")}" autocapitalize="off"></div><div><label class="f">SSH password ${old && old.ssh_pass_set ? "(saved – leave blank to keep)" : ""}</label><input class="i" id="np" type="password" autocomplete="new-password"></div></div>
    <label class="f row sp" style="margin-top:12px">Users can SSH straight into VPS here<span class="sw"><input type="checkbox" id="nd" ${o.direct_ssh ? "checked" : ""}><i></i></span></label>
    <div class="sub">Turn off for Pinggy nodes – their VPS SSH ports are not reachable from outside.</div></div>
  <div class="grid g2"><div><label class="f">Public host / IP</label><input class="i" id="nh2" value="${esc(o.host || "")}" placeholder="shown to users"></div><div><label class="f">Max servers</label><input class="i" id="nm" type="number" value="${o.max_servers || 20}"></div></div>
  <label class="f row sp" style="margin-top:12px">Enabled<span class="sw"><input type="checkbox" id="ne" ${o.enabled ? "checked" : ""}><i></i></span></label>
  <div class="msg" id="nmsg"></div>
  <div class="row" style="margin-top:14px;justify-content:flex-end"><button class="btn" data-close>Cancel</button><button class="btn w" id="nsv">Save & test</button></div>`, m => {
    const msg = (t, ok) => { $("#nmsg", m).textContent = t; $("#nmsg", m).className = "msg" + (ok ? " ok" : ""); };
    const sync = () => $("#sshf", m).hidden = $("#nt", m).value !== "ssh"; $("#nt", m).onchange = sync; sync();
    $("#nsv", m).onclick = async () => {
      const ssh = $("#nt", m).value === "ssh", d = { id: old ? old.id : undefined, name: $("#nn", m).value, location: $("#nl", m).value, flag: $("#nf", m).value, host: $("#nh2", m).value,
        max_servers: +$("#nm", m).value || 20, enabled: $("#ne", m).checked ? 1 : 0, transport: ssh ? "ssh" : "local", direct_ssh: ssh && !$("#nd", m).checked ? 0 : 1 };
      if (ssh) { d.target = $("#ntg", m).value; d.ssh_user = $("#nu", m).value; if ($("#np", m).value) d.ssh_pass = $("#np", m).value; }
      msg("Saving…", true); const r = await api("POST", "/api/admin/nodes", d); if (!r.ok) return msg(r.error);
      msg("Saved. Testing connection…", true); const t = await api("POST", `/api/admin/nodes/${r.id}/test`);
      if (!t.ok) return msg("Saved, but the test failed: " + t.error);
      const p = t.report; msg(`Connected ✔  ${p.cpu} vCPU • ${gb(p.ram)} RAM • ${gb(p.free)} free • ${p.engine} ${p.engine_ok ? "ready" : "NOT installed"}`, p.engine_ok);
      setTimeout(() => { if (p.engine_ok) { closeModal(); } reload(); }, 1400);
    };
  });
}

// "Connect a node": the panel makes the token, secret and URL; the installer on the node (option B) uses them to join.
function connectNode(reload) {
  modal(`<h3>Connect a node</h3><p class="sub">Run the AxionHost installer on the server that will host VPS and choose <b>B · Node</b>. The panel generates everything it needs here.</p>
    <label class="f">Node name</label><input class="i" id="cn" maxlength="40" placeholder="Mumbai 1"><div class="grid g2"><div><label class="f">Location</label><input class="i" id="cl" maxlength="40" placeholder="India"></div><div><label class="f">Flag code</label><input class="i" id="cf" maxlength="4" placeholder="IN"></div></div>
    <div class="msg" id="cm"></div><div class="row" style="margin-top:16px;justify-content:flex-end"><button class="btn" data-close>Cancel</button><button class="btn w" id="cg">Generate</button></div>`, m => {
    $("#cg", m).onclick = async e => {
      e.target.disabled = true; const x = await api("POST", "/api/admin/nodes/enroll", { name: $("#cn", m).value, location: $("#cl", m).value, flag: $("#cf", m).value });
      if (!x.ok) { e.target.disabled = false; $("#cm", m).textContent = x.error; return; }
      const row = (l, v) => `<label class="f">${l}</label><div style="display:flex;gap:8px;align-items:center"><input class="i" readonly value="${esc(v)}" style="font-family:monospace;flex:1;min-width:0"><button class="btn sm" data-c="${esc(v)}">Copy</button></div>`;
      m.innerHTML = `<h3>Node created</h3><p class="sub">The secret is shown only now. The token works once and expires in 24 hours.</p>
        ${row("Panel URL", x.url)}${row("Node token", x.token)}${row("Node secret", x.secret)}${row("Or run this on the node (one line)", x.command)}
        <div class="sub" id="cs" style="margin-top:14px">Waiting for the node to connect…</div><div class="row" style="margin-top:14px;justify-content:flex-end"><button class="btn" data-close>Close</button></div>`;
      $$("[data-close]", m).forEach(b => b.onclick = closeModal);
      $$("[data-c]", m).forEach(b => b.onclick = () => navigator.clipboard && navigator.clipboard.writeText(b.dataset.c).then(() => toast("Copied")));
      const L = { waiting: "Waiting for the node to connect…", "key-sent": "Node found. Checking the SSH connection…", unreachable: "The node answered, but the panel cannot reach its SSH port. Open that port to the panel and run the installer again.", connected: "Connected ✔ The node is online." };
      const t = setInterval(async () => { if ($("#ov").hidden) return clearInterval(t); const s = await api("GET", `/api/admin/nodes/${x.id}/enroll_state`); if (!s.ok) return;
        const el = $("#cs", m); el.textContent = L[s.state] || s.state; el.className = s.state === "connected" ? "msg ok" : s.state === "unreachable" ? "msg" : "sub"; if (s.state === "connected") { clearInterval(t); toast("Node connected"); setTimeout(reload, 1200); } }, 3000);
    };
  });
}
// Public IP pool of one node: add IPs / ranges / blocks, give one to a VPS, take it back.
async function ipPool(n) {
  const r = await api("GET", "/api/admin/ips?node=" + n.id); if (!r.ok) return toast(r.error, true);
  modal(`<h3>IPs on ${esc(n.name)}</h3><p class="sub">The IP must already be routed to this machine by your provider. The panel binds it and sends port 22 to the VPS.</p>
    <div class="row" style="margin:12px 0"><input class="i grow" id="ps" placeholder="IP, range 10.0.0.1-20 or block /28"><button class="btn w sm" id="pa">Add</button></div><div class="msg" id="pm"></div>
    <div style="max-height:320px;overflow:auto"><table style="width:100%;min-width:0"><thead><tr><th>IP</th><th>VPS</th></tr></thead><tbody>${r.rows.map(x => `<tr><td><code>${esc(x.ip)}</code></td>
      <td><div class="row sp" style="gap:10px;flex-wrap:wrap"><span>${x.server_id ? `#${x.server_id} ${esc(x.server || "")}<span class="sub"> · ${esc(x.owner || "")}</span>` : '<span class="sub">free</span>'}</span>
      <span style="white-space:nowrap">${x.server_id ? `<button class="btn sm" data-un="${x.id}">Unassign</button>` : `<button class="btn sm" data-as="${x.id}">Assign</button> <button class="btn sm red" data-rm="${x.id}">Remove</button>`}</span></div></td></tr>`).join("") || '<tr><td colspan="2" class="sub">No IPs yet.</td></tr>'}</tbody></table></div>
    <div class="row" style="margin-top:14px;justify-content:flex-end"><button class="btn" data-close>Close</button></div>`, m => {
    const msg = (t, good) => { const e = $("#pm", m); e.className = "msg" + (good ? " ok" : ""); e.textContent = t; }, again = () => { closeModal(); ipPool(n); };
    $("#pa", m).onclick = async () => { const x = await api("POST", "/api/admin/ips", { node: n.id, spec: $("#ps", m).value }); if (!x.ok) return msg(x.error); toast("Added " + x.added + " IP" + (x.added > 1 ? "s" : "")); again(); };
    $$("[data-rm]", m).forEach(b => b.onclick = async () => { const x = await api("POST", "/api/admin/ips/delete", { id: +b.dataset.rm }); if (!x.ok) return msg(x.error); again(); });
    $$("[data-un]", m).forEach(b => b.onclick = async () => { const x = await api("POST", "/api/admin/ips/unassign", { id: +b.dataset.un }); if (!x.ok) return msg(x.error); toast("IP is free again"); again(); });
    $$("[data-as]", m).forEach(b => b.onclick = async () => { const id = prompt("VPS ID to give this IP to (see Admin > VPS):"); if (!id) return; const x = await api("POST", "/api/admin/ips/assign", { id: +b.dataset.as, server: +id }); if (!x.ok) return msg(x.error); toast("Assigned " + x.ip); again(); });
  });
}
// Serververse: a token gives this node a public IPv4; the panel puts it in the pool and hands one to every VPS on the node.
async function svIp(n) {
  modal(`<h3>Serververse IPv4 for ${esc(n.name)}</h3>
    <p class="sub">Paste your Serververse token. The panel installs the tunnel on this node, adds the public IPv4 to the pool and gives one to each VPS on the node (all ports open). With fewer IPs than VPS, one IP stays as the node's shared address for port forwards. Run this on the real node, never inside a VPS.</p>
    <label class="f">Token</label><input class="i" id="svt" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Serververse token (not saved after use)">
    <label class="f row sp" style="margin-top:14px">Give every VPS on this node its own IP<span class="sw"><input type="checkbox" id="sva" checked><i></i></span></label>
    <div id="svs" style="margin-top:14px"></div><div class="msg" id="svm"></div>
    <div class="row" style="margin-top:14px;justify-content:flex-end;gap:8px"><button class="btn sm" id="svp">IP pool</button><button class="btn" data-close>Close</button><button class="btn w" id="svg">Set up</button></div>`, m => {
    const msg = (t, good) => { const e = $("#svm", m); e.className = "msg" + (good ? " ok" : ""); e.textContent = t; };
    let busy = false;
    const draw = st => {
      const t = st.task, box = $("#svs", m); busy = !!t && (t.status === "queued" || t.status === "running");
      $("#svg", m).disabled = busy; $("#svg", m).textContent = t && t.status === "failed" ? "Try again" : "Set up";
      if (!t) { box.innerHTML = '<div class="sub">Not set up on this node yet.</div>'; return; }
      if (busy) { box.innerHTML = `<progress max="100" value="${t.progress}" style="width:100%"></progress><div class="sub" style="margin-top:6px">${esc(t.step || "Working")} · ${t.progress}%</div>`; return; }
      if (t.status === "failed") { box.innerHTML = `<div class="msg">${esc(t.error)}</div>${t.log ? `<pre class="sub" style="white-space:pre-wrap;max-height:140px;overflow:auto">${esc(t.log)}</pre>` : ""}<div class="sub">Leave the token empty to re-check an already installed tunnel.</div>`; return; }
      const r = t.result || {};
      box.innerHTML = `<div class="msg ok">Done. ${esc((r.ips || []).join(", "))}</div><div class="sub" style="margin-top:6px">${r.assigned || 0} of ${r.vps || 0} VPS got their own IP${r.without_ip ? ` · ${r.without_ip} VPS share <b>${esc(r.shared || "the node IP")}</b> with port forwards` : ""}${r.shared && !r.without_ip ? ` · free IP <b>${esc(r.shared)}</b>` : ""}</div>${(r.subnet || []).length ? `<div class="sub">Routed subnet reported: ${esc(r.subnet.join(" | "))} (not used automatically)</div>` : ""}`;
    };
    const poll = async () => { if ($("#ov").hidden) return; const st = await api("GET", `/api/admin/nodes/${n.id}/serververse`); if (st.ok) draw(st); setTimeout(poll, busy ? 2000 : 6000); };
    $("#svg", m).onclick = async () => { const x = await api("POST", `/api/admin/nodes/${n.id}/serververse`, { token: $("#svt", m).value.trim(), assign: $("#sva", m).checked }); if (!x.ok) return msg(x.error); $("#svt", m).value = ""; msg(""); busy = true; poll(); };
    $("#svp", m).onclick = () => { closeModal(); ipPool(n); };
    poll();
  });
}
// "IPv4 link": one code connects the machine that has the public IPv4 with this node (which has none) over WireGuard.
async function ipLink(n) {
  const x = await api("POST", `/api/admin/nodes/${n.id}/link`); if (!x.ok) { toast(x.error, true); return; }
  const box = (t, c) => `<label class="f">${t}</label><div class="crow"><code style="word-break:break-all;white-space:normal">${esc(c)}</code><button data-copy="${esc(c)}">Copy</button></div>`;
  modal(`<h3>IPv4 link for ${esc(n.name)}</h3><p class="sub">Run the first command on the machine that <b>has the public IPv4</b>, and the second on <b>${esc(n.name)}</b> (the node). Order does not matter. Both wait for each other. The code works for 24 hours.</p>
    ${box("1 · On the machine with the public IPv4", x.relay_cmd)}${box("2 · On the node", x.host_cmd)}
    <div id="lks" class="sub" style="margin-top:14px">Waiting for both machines…</div><div class="row" style="margin-top:14px;justify-content:flex-end"><button class="btn" data-close>Close</button></div>`, m => {
    $$("[data-copy]", m).forEach(b => b.onclick = () => navigator.clipboard && navigator.clipboard.writeText(b.dataset.copy).then(() => toast("Copied")));
    const t = setInterval(async () => { if ($("#ov").hidden) return clearInterval(t); const s = await api("GET", `/api/admin/nodes/${n.id}/link_state`); if (!s.ok) return;
      $("#lks", m).innerHTML = `${s.relay ? "✔" : "…"} IPv4 machine ${s.relay ? "connected (" + esc(s.ip || "") + ")" : "waiting"}<br>${s.host ? "✔" : "…"} Node ${s.host ? "connected" : "waiting"}${s.relay && s.host ? '<br><b>Done.</b> VPS on this node now use ' + esc(s.ip) + " for their public ports." : ""}`; }, 4000);
  });
}
S.nodes = async () => {
  A.cur("nodes"); const r = await api("GET", "/api/admin/nodes"); if (!r.ok) { pane.innerHTML = '<div class="card">' + esc(r.error) + "</div>"; return; }
  pane.innerHTML = hdr("Nodes", "Where VPS run. Add any SSH machine (or a Pinggy tunnel) with a password.", canW ? '<button class="btn w sm" id="conn">Connect a node</button> <button class="btn sm" id="new">+ Add by password</button>' : "") +
    tbl(["ID", "Node", "Connection", "Resources", "Servers", "Status", ""], r.rows.map(n => `<tr><td>${n.id}</td><td><b>${esc((n.flag || "") + " " + n.name)}</b><div class="sub">${esc(n.location || "")}</div></td>
      <td>${n.transport === "ssh" ? `<code>${esc(n.ssh_user)}@${esc(n.ssh_host)}:${n.ssh_port}</code>` : "this machine"}</td><td class="sub">${n.cpu_total || "?"} vCPU<br>${gb(n.ram_total)} RAM<br>${gb(n.disk_free)} free</td>
      <td>${n.servers}/${n.max_servers}</td><td>${hp(n.health)}${n.health_note ? `<div class="sub" title="${esc(n.health_note)}">${esc(n.health_note.slice(0, 40))}</div>` : ""}${n.enabled ? "" : '<div class="sub">disabled</div>'}</td>
      <td style="white-space:nowrap;text-align:right">${canW ? `<button class="btn sm" data-t="${n.id}">Test</button> <button class="btn sm" data-ip="${n.id}">IPs</button> <button class="btn sm" data-sv="${n.id}" title="Give this node a public IPv4 with a Serververse token">Serververse</button> <button class="btn sm" data-lk="${n.id}" title="Give this node a public IPv4 through another machine">IPv4 link</button> <button class="btn sm" data-e="${n.id}">Edit</button>${n.transport === "ssh" ? ` <button class="btn sm" data-r="${n.id}" title="Forget the saved host key">Reset trust</button>` : ""} <button class="btn sm red" data-d="${n.id}">✕</button>` : ""}</td></tr>`));
  if (!canW) return;
  $("#new").onclick = () => nodeForm(null, S.nodes);
  $("#conn").onclick = () => connectNode(S.nodes);
  $$("[data-sv]", pane).forEach(b => b.onclick = () => svIp(r.rows.find(x => x.id == b.dataset.sv)));
  $$("[data-lk]", pane).forEach(b => b.onclick = () => ipLink(r.rows.find(x => x.id == b.dataset.lk)));
  $$("[data-ip]", pane).forEach(b => b.onclick = () => ipPool(r.rows.find(x => x.id == b.dataset.ip)));
  $$("[data-e]", pane).forEach(b => b.onclick = () => nodeForm(r.rows.find(x => x.id == b.dataset.e), S.nodes));
  $$("[data-t]", pane).forEach(b => b.onclick = async () => { b.disabled = true; b.textContent = "…"; const x = await api("POST", `/api/admin/nodes/${b.dataset.t}/test`); toast(x.ok ? (x.report.engine_ok ? "Node online" : "Connected, but " + x.report.engine + " is missing") : x.error, !x.ok || !x.report.engine_ok); S.nodes(); });
  $$("[data-r]", pane).forEach(b => b.onclick = async () => { if (!confirm("Forget the saved SSH host key? Only do this if the server was reinstalled or the Pinggy address changed.")) return; const x = await api("POST", `/api/admin/nodes/${b.dataset.r}/reset_trust`); toast(x.ok ? "Trust reset – test the node again" : x.error, !x.ok); });
  $$("[data-d]", pane).forEach(b => b.onclick = () => modal(`<h3>Delete node?</h3><p class="sub">Only possible when it has no servers.</p><div class="row" style="margin-top:16px;justify-content:flex-end"><button class="btn" data-close>Cancel</button><button class="btn red" id="y">Delete</button></div>`, m => $("#y", m).onclick = async () => { const x = await api("POST", "/api/admin/nodes/delete", { id: +b.dataset.d }); if (x.ok) { closeModal(); S.nodes(); } else toast(x.error, true); }));
};


/* ---------- Tickets ---------- */
const when = t => new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
S.tickets = async (filter) => {
  A.cur("tickets"); filter = filter || "open"; const r = await api("GET", "/api/admin/tickets?status=" + filter); if (!r.ok) { pane.innerHTML = '<div class="card">' + esc(r.error) + "</div>"; return; }
  pane.innerHTML = hdr("Tickets", "User support requests. Replies are sent to the user by Discord DM.", `<select class="i" id="tf" style="width:auto"><option value="open" ${filter === "open" ? "selected" : ""}>Open</option><option value="all" ${filter === "all" ? "selected" : ""}>All</option><option value="closed" ${filter === "closed" ? "selected" : ""}>Closed</option></select>`) +
    tbl(["#", "Subject", "User", "Status", "Updated", ""], r.tickets.map(t => `<tr><td>${t.id}</td><td>${esc(t.subject)}</td><td>${esc(t.user || "")}</td><td>${hp(t.status === "answered" ? "online" : t.status === "closed" ? "offline" : "unknown").replace(/online|offline|unknown/, t.status)}</td><td class="sub">${when(t.updated)}</td><td style="text-align:right"><button class="btn sm" data-o="${t.id}">Open</button></td></tr>`));
  $("#tf").onchange = e => S.tickets(e.target.value);
  $$("[data-o]", pane).forEach(b => b.onclick = async () => {
    const id = +b.dataset.o, x = await api("GET", "/api/admin/tickets/" + id); if (!x.ok) return toast(x.error, true);
    const closed = x.ticket.status === "closed";
    modal(`<h3>#${id} ${esc(x.ticket.subject)} <span class="sub">${esc(x.ticket.user || "")}</span></h3><div id="amsgs" style="display:flex;flex-direction:column;gap:8px;margin:12px 0;max-height:50vh;overflow:auto">${x.messages.map(m => `<div style="align-self:${m.staff ? "flex-end" : "flex-start"};max-width:88%;background:${m.staff ? "rgba(232,184,74,.14)" : "rgba(255,255,255,.07)"};border:1px solid var(--line);border-radius:12px;padding:9px 12px"><div class="sub" style="font-size:11.5px">${esc(m.who)}${m.staff ? " (staff)" : ""} • ${when(m.at)}</div><div style="white-space:pre-wrap;word-break:break-word">${esc(m.body)}</div></div>`).join("")}</div>
      ${closed ? '<div class="sub">Closed.</div>' : '<textarea class="i" id="ar" rows="3" maxlength="4000" style="width:100%" placeholder="Reply to the user…"></textarea><div class="msg" id="am"></div><div class="row" style="margin-top:12px;justify-content:flex-end"><button class="btn" data-close>Cancel</button><button class="btn red" id="acl">Close</button><button class="btn w" id="asd">Reply</button></div>'}`, m => {
      const box = $("#amsgs", m); box.scrollTop = box.scrollHeight; if (closed) return;
      $("#asd", m).onclick = async () => { const y = await api("POST", `/api/admin/tickets/${id}/reply`, { body: $("#ar", m).value }); if (y.ok) { closeModal(); toast("Reply sent"); S.tickets(filter); } else { $("#am", m).textContent = y.error; $("#am", m).className = "msg"; } };
      $("#acl", m).onclick = async () => { const y = await api("POST", `/api/admin/tickets/${id}/close`); if (y.ok) { closeModal(); S.tickets(filter); } else toast(y.error, true); };
    });
  });
};

/* ---------- Admin console into any VPS (adds a button to the server modal) ---------- */
function console_(sid, name) {
  const u8 = b => Uint8Array.from(atob(b), c => c.charCodeAt(0));
  const m = modal(`<h3>Console · ${esc(name)} <span class="sub">#${sid}</span></h3><div class="sub">Admin access – logged in the audit log.</div><div id="ac" style="height:380px;margin-top:10px;background:#050507;border-radius:10px;padding:6px"></div>
    <div class="row" style="margin-top:10px;justify-content:flex-end"><button class="btn" data-close>Close</button></div>`);
  const T = new XTermBundle.Terminal({ cursorBlink: true, fontSize: 13, theme: { background: "#050507" } }), F = new XTermBundle.FitAddon(); T.loadAddon(F); T.open($("#ac", m));
  let tid = null, pos = 0, q = "", sending = false, live = true;
  const stop = () => { live = false; if (tid) api("POST", `/api/term/${tid}/close`); tid = null; };
  $("#ov").addEventListener("click", () => { if ($("#ov").hidden) stop(); });
  $$("[data-close]", m).forEach(b => b.addEventListener("click", stop));
  setTimeout(async () => {
    try { F.fit(); } catch (e) {}
    const r = await api("POST", `/api/admin/servers/${sid}/term`, { cols: T.cols, rows: T.rows }); if (!r.ok) { T.write("\r\n" + r.error + "\r\n"); return; }
    tid = r.tid; T.focus();
    T.onData(async d => { q += d; if (sending) return; sending = true; while (q && tid) { const c = q.slice(0, 8000); q = q.slice(8000); await api("POST", `/api/term/${tid}/in`, { d: c }); } sending = false; });
    while (live && tid) { const x = await api("GET", `/api/term/${tid}/out?pos=${pos}&wait=1`); if (!x.ok) { T.write("\r\n[session ended]\r\n"); break; } if (x.d) T.write(u8(x.d)); pos = x.pos; if (x.closed) { T.write("\r\n[session closed]\r\n"); break; } }
  }, 60);
}
if (canW) new MutationObserver(() => {
  const mod = document.getElementById("mod"); if (!mod || mod.querySelector("#acb")) return;
  const h = mod.querySelector("h3"), st = mod.querySelector("[data-a=start]"); if (!h || !st) return;
  const id = +(h.textContent.match(/#(\d+)/) || [])[1]; if (!id) return;
  const b = document.createElement("button"); b.className = "btn sm w"; b.id = "acb"; b.textContent = "Console"; b.onclick = () => console_(id, h.firstChild.textContent.trim()); st.parentNode.insertBefore(b, st);
}).observe(document.body, { childList: true, subtree: true });
})();
