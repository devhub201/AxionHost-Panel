"use strict";
/* Apps tab: one-click installers that run inside the VPS, with live progress. */
window.AXA = (() => {
  let sid = 0, srv = null, data = null, host = "", timer = null, busy = false;
  const ICO = c => `<span class="aico">${esc(c || "?")}</span>`;
  const url = (p) => `${p.scheme === "tcp" ? "" : p.scheme + "://"}${host.includes(":") ? "[" + host + "]" : host}:${p.public}`;
  const byId = id => (data.catalog.find(a => a.id === id) || { name: id, icon: "?" });
  const active = () => data && data.tasks.some(t => t.status === "queued" || t.status === "running");
  function taskCard(t) {
    const a = byId(t.app), run = t.status === "queued" || t.status === "running";
    const pill = { queued: "queued", running: "installing", done: "installed", failed: "failed" }[t.status];
    let h = `<div class="card atask"><div class="row sp"><div class="row" style="gap:10px">${ICO(a.icon)}<h3>${esc(a.name)}</h3></div><span class="pill ${t.status === "done" ? "running" : t.status === "failed" ? "err" : ""}"><i></i>${pill}</span></div>`;
    if (run) h += `<div class="bar" role="progressbar" aria-valuenow="${t.progress}" style="margin:12px 0 6px"><i style="width:${t.progress}%"></i></div><div class="sub" style="font-size:12px">${t.progress}% ${esc(t.step || "Waiting for the worker")}</div>`;
    if (t.status === "failed") h += `<div class="msg err">${esc(t.error || "Install failed")}</div>`;
    if (t.status === "done") {
      const r = t.result || {}, rows = Object.entries(r).filter(([k]) => k !== "note");
      h += `<dl class="kv">${t.ports.filter(p => p.label === "panel" || p.label === "web" || t.ports.length === 1).map(p => `<dt>Open</dt><dd><a href="${esc(url(p))}" target="_blank" rel="noopener">${esc(url(p))}</a></dd>`).join("")}`
        + t.ports.filter(p => !(p.label === "panel" || p.label === "web" || t.ports.length === 1)).map(p => `<dt>Port ${esc(p.label || "")}</dt><dd>${esc(host)}:${p.public}</dd>`).join("")
        + rows.map(([k, v]) => `<dt>${esc(k.replace(/_/g, " "))}</dt><dd class="mono">${esc(v)}</dd>`).join("") + `</dl>`;
      if (r.note) h += `<div class="sub" style="font-size:12px">${esc(r.note)}</div>`;
    }
    if (t.log) h += `<details><summary class="sub">Installer log</summary><pre class="alog">${esc(t.log)}</pre></details>`;
    if (t.status === "done" && t.app === "minecraft") h += `<a class="btn sm" style="margin-top:12px;display:inline-block" href="/servers/${sid}/minecraft">Open Minecraft panel</a>`;
    if (!run) h += `<div class="row" style="gap:10px;margin-top:12px">${t.status === "failed" ? `<button class="btn sm" data-retry="${t.id}">Try again</button>` : ""}<button class="btn ghost sm" data-dismiss="${t.id}">Dismiss</button></div>`;
    return h + `</div>`;
  }
  function fieldHtml(f, vals) {
    const v = vals[f.key] != null ? vals[f.key] : f.default, id = "af_" + f.key;
    const hint = f.help ? `<div class="sub" style="font-size:12px">${esc(f.help)}</div>` : "";
    if (f.type === "checkbox") return `<label class="afld" data-k="${f.key}"><input type="checkbox" id="${id}" ${v === true || v === "1" || v === 1 ? "checked" : ""}> ${esc(f.label)}${hint}</label>`;
    if (f.type === "select") return `<label class="afld" data-k="${f.key}">${esc(f.label)}<select id="${id}">${(f.options || []).map(o => { const [val, lab] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(val)}" ${String(v) === String(val) ? "selected" : ""}>${esc(lab)}</option>`; }).join("")}</select>${hint}</label>`;
    return `<label class="afld" data-k="${f.key}">${esc(f.label)}${f.required ? " *" : ""}<input id="${id}" type="${f.type === "password" ? "password" : "text"}" value="${esc(f.secret ? "" : v || "")}" maxlength="${f.maxlen || 200}" autocomplete="off" ${f.gen ? 'placeholder="Leave empty to generate one"' : ""}>${hint}</label>`;
  }
  function openInstall(a, vals) {
    vals = vals || {};
    const ramBad = a.ram > (data.vps.ram || 0), extra = a.ports.length ? `<div class="sub" style="font-size:12px">Uses ${a.ports.length} public port${a.ports.length > 1 ? "s" : ""} from your port limit (${data.ports.used}/${data.ports.limit} used).</div>` : "";
    modal(`<h3>Install ${esc(a.name)}</h3><p class="sub">${esc(a.desc)}</p><div class="sub" style="font-size:12px">Needs ${a.ram} GB RAM, ${a.disk} GB disk. Takes about ${esc(a.time)}.</div>${a.note ? `<div class="sub" style="font-size:12px;margin-top:6px">${esc(a.note)}</div>` : ""}${extra}${ramBad ? `<div class="msg err">This VPS has less RAM than ${a.ram} GB. The install may fail.</div>` : ""}
      <div class="afields">${a.fields.map(f => fieldHtml(f, vals)).join("")}</div>
      <div class="row" style="margin-top:18px;justify-content:flex-end;gap:10px"><button class="btn ghost" id="an">Cancel</button><button class="btn" id="ay">Install</button></div><div class="msg" id="am"></div>`, m => {
      const val = f => { const el = $("#af_" + f.key, m); return f.type === "checkbox" ? el.checked : el.value.trim(); };
      const sync = () => a.fields.forEach(f => { if (!f.when) return; const dep = a.fields.find(x => x.key === f.when[0]), show = dep && String(val(dep)) === String(f.when[1]); $(`[data-k="${f.key}"]`, m).style.display = show ? "" : "none"; });
      m.addEventListener("change", sync); sync();
      $("#an", m).onclick = closeModal;
      $("#ay", m).onclick = async () => {
        const p = {}; a.fields.forEach(f => { const el = $(`[data-k="${f.key}"]`, m); if (el.style.display !== "none") p[f.key] = val(f); });
        $("#ay", m).disabled = true; const r = await api("POST", `/api/servers/${sid}/apps`, { app: a.id, params: p });
        if (r.ok) { closeModal(); toast("Install started"); load(); } else { $("#ay", m).disabled = false; $("#am", m).textContent = r.error; $("#am", m).className = "msg err"; }
      };
    });
  }
  function draw() {
    const box = document.getElementById("aslot"); if (!box || !data) return;
    if (!data.enabled) { box.innerHTML = `<div class="card"><h3>Apps</h3><div class="d">Apps are turned off by the admin.</div></div>`; return; }
    const off = srv && srv.status !== "running", cats = [...new Set(data.catalog.map(a => a.cat))];
    box.innerHTML = (off ? `<div class="card"><div class="msg err">Start the VPS first. Apps install inside a running VPS.</div></div>` : "")
      + (data.tasks.length ? `<h3 style="margin:8px 0">Your installs</h3><div class="grid g2">${data.tasks.map(taskCard).join("")}</div>` : "")
      + cats.map(c => `<h3 style="margin:22px 0 8px">${esc(c)}</h3><div class="grid g3">${data.catalog.filter(a => a.cat === c).map(a => `<div class="card aapp"><div class="row" style="gap:10px">${ICO(a.icon)}<h3>${esc(a.name)}</h3></div><div class="d">${esc(a.desc)}</div><div class="sub" style="font-size:12px;margin:8px 0">${a.ram} GB RAM, ${a.disk} GB disk, ${esc(a.time)}</div><button class="btn sm" data-inst="${a.id}" ${off || active() ? "disabled" : ""}>Install</button></div>`).join("")}</div>`).join("");
    box.querySelectorAll("[data-inst]").forEach(b => b.onclick = () => openInstall(byId(b.dataset.inst)));
    box.querySelectorAll("[data-retry]").forEach(b => b.onclick = () => { const t = data.tasks.find(x => x.id == b.dataset.retry); openInstall(byId(t.app), t.params); });
    box.querySelectorAll("[data-dismiss]").forEach(b => b.onclick = async () => { await api("POST", `/api/servers/${sid}/apps/${b.dataset.dismiss}/dismiss`); load(); });
  }
  async function load() {
    clearTimeout(timer); if (busy) return; busy = true;
    const r = await api("GET", `/api/servers/${sid}/apps`); busy = false;
    if (r.ok) {
      const prev = window.__axa_prev || {}; window.__axa_prev = {}; r.apps.tasks.forEach(t => { window.__axa_prev[t.id] = t.status; });
      const fin = r.apps.tasks.find(t => t.app === "minecraft" && t.status === "done" && (prev[t.id] === "running" || prev[t.id] === "queued"));
      if (fin) { location.href = `/servers/${sid}/minecraft`; return; }
      data = r.apps; host = r.host; if (!document.querySelector("#aslot details[open], #ov:not([hidden])")) draw(); }
    timer = setTimeout(load, active() ? 4000 : 20000);
  }
  return { mount(id, s) { srv = s; if (id !== sid) { sid = id; data = null; load(); } else if (data) draw(); } };
})();
