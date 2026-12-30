"use strict";
/* Admin tweaks for the paid panel: no BOLTs tools, a "Give VPS" form, a quick VPS list with expiry. Loaded after admin.js / admin2.js. */
(() => {
  if (!window.PAID || !window.AXADM) return;
  const { S, pane, hdr, tbl, canW, show } = window.AXADM, side = $("#side");
  const DROP = ["promos", "quests", "ledger"];
  const ORDER = [["overview", "Overview"], ["users", "Users"], ["servers", "VPS"], ["give", "Give VPS"], ["ipv4", "Dedicated IPv4"], ["plans", "Plans"], ["nodes", "Nodes"], ["images", "OS images"], ["tickets", "Tickets"], ["jobs", "Jobs"], ["settings", "Site settings"], ["audit", "Audit log"]];
  const navList = ORDER.filter(([k]) => canW || k !== "give"); side.innerHTML = window.AXADM.navHtml ? window.AXADM.navHtml(navList) : navList.map(([k, l]) => `<button data-s="${k}">${l}</button>`).join("");
  DROP.forEach(k => delete S[k]);

  // strip BOLTs wording from user modal
  const _modal = window.modal;
  window.modal = (html, cb) => _modal(html, m => {
    $$("dt", m).forEach(dt => { if (dt.textContent.trim() === "BOLTs") { dt.nextElementSibling && dt.nextElementSibling.remove(); dt.remove(); } });
    $$("label.f", m).forEach(l => { if (/BOLTs/.test(l.textContent) && !l.querySelector("input")) { const nx = l.nextElementSibling; if (nx && nx.classList.contains("row")) nx.remove(); l.remove(); } });
    cb && cb(m);
  });

  // overview: swap BOLTs tile for something real, drop BOLTs buttons
  const ov = S.overview;
  S.overview = async () => {
    await ov();
    const r = await api("GET", "/api/admin/stats"); if (!r.ok) return;
    $$(".card.stat", pane).forEach(c => { const l = c.querySelector(".l"); if (l && /BOLTs/.test(l.textContent)) { l.textContent = "Failed jobs"; c.querySelector("b").textContent = num(r.failed_jobs); c.querySelector(".s").textContent = r.failed_jobs ? "Open Jobs to retry" : "All clear"; } });
    ["sl", "ga"].forEach(id => { const b = document.getElementById(id); if (b) b.remove(); });
  };

  // site settings: hide the BOLTs / referral economy keys
  const HIDE = ["bolts_per_invite", "referral_new", "referral_reward", "referral_max", "daily_bolts", "booster_bonus", "signup_bonus", "invite_min_age_days", "refund_on_fail"], _set = S.settings;
  S.settings = async () => { await _set(); HIDE.forEach(k => { const el = pane.querySelector(`[data-k="${k}"]`); if (el) (el.closest("label.row") || el.closest("div")).remove(); }); };

  // Give VPS: pick a template plan or type your own vCPU / RAM / disk
  S.give = async () => {
    const [pl, nd, im] = await Promise.all(["plans", "nodes", "images"].map(k => api("GET", "/api/admin/" + k)));
    if (!pl.ok || !nd.ok || !im.ok) { pane.innerHTML = '<div class="card">' + esc(pl.error || nd.error || im.error || "Could not load") + "</div>"; return; }
    const plans = pl.rows.filter(x => x.enabled), nodes = nd.rows.filter(x => x.enabled), imgs = im.rows.filter(x => x.enabled);
    const opt = (rows, v, t) => rows.map(x => `<option value="${esc(x[v])}">${esc(t(x))}</option>`).join("");
    const quick = (id, vals) => `<div class="gv-q" data-q="${id}">${vals.map(v => `<button type="button" data-v="${v}">${v}</button>`).join("")}</div>`;
    const st = { mode: plans.length ? "tpl" : "custom", plan: plans[0] ? plans[0].key : "" };
    pane.innerHTML = hdr("Give a VPS", "Create a VPS for a customer. Nothing is charged. You decide how long it runs; extend it later from VPS.") + `<div class="gv-wrap"><div class="gv"><div class="card">
      <div class="sec"><h4>Customer</h4><input class="i" id="gu" autocomplete="off" placeholder="User ID, email or username"><div class="gv-who" id="gwho"></div></div>
      <div class="sec"><h4>Resources</h4>
        <div class="gv-seg" id="gseg"><button type="button" data-m="tpl">Template plan</button><button type="button" data-m="custom">Custom</button></div>
        <div id="gtpl" style="margin-top:14px"><div class="gv-plans">${plans.map(x => `<button type="button" class="gv-plan" data-k="${esc(x.key)}"><b>${esc(x.name)}</b><span>${x.cpu} vCPU · ${x.ram} GB RAM<br>${x.disk} GB disk</span></button>`).join("") || '<div class="sub">No plans yet. Use Custom, or add plans in Plans.</div>'}</div></div>
        <div id="gcus" style="margin-top:14px"><div class="gv-spec">
          <div><label class="f" style="margin-top:0">vCPU</label><div class="u"><input class="i" id="gc" type="number" min="1" max="64" value="2"><em>cores</em></div>${quick("gc", [1, 2, 4, 8])}</div>
          <div><label class="f" style="margin-top:0">RAM</label><div class="u"><input class="i" id="gr" type="number" min="1" max="256" value="4"><em>GB</em></div>${quick("gr", [1, 2, 4, 8, 16])}</div>
          <div><label class="f" style="margin-top:0">Disk</label><div class="u"><input class="i" id="gk" type="number" min="1" max="4000" value="50"><em>GB</em></div>${quick("gk", [10, 25, 50, 100, 200])}</div></div></div></div>
      <div class="sec"><h4>Where and how long</h4>
        <div class="grid g2"><div><label class="f" style="margin-top:0">Node</label><select class="i" id="gn">${opt(nodes, "id", x => `${x.flag || ""} ${x.name}`.trim())}</select></div>
          <div><label class="f" style="margin-top:0">Operating system</label><select class="i" id="gi">${opt(imgs, "key", x => x.label)}</select></div></div>
        <div class="grid g2"><div><label class="f">Runs for (days)</label><input class="i" id="gd" type="number" min="1" max="3650" value="30">${quick("gd", [7, 30, 90, 365])}</div>
          <div><label class="f">Public IP</label><select class="i" id="gip"><option value="">None (SSH on node IP + port)</option></select></div></div>
        <div class="grid g2"><div><label class="f">VPS name (optional)</label><input class="i" id="gname" maxlength="32" placeholder="mc-eu-1"></div>
          <div><label class="f">Public port forwards</label><input class="i" id="gpl" type="number" min="0" max="500" placeholder="Site default"></div></div></div>
      <div class="msg" id="gmsg"></div><div class="row" style="margin-top:14px"><button class="btn w" id="gok">Create VPS</button></div></div>
      <div class="card gv-sum"><h4>Summary</h4><div class="big" id="gsn"></div><dl>
        <dt>vCPU</dt><dd id="s1"></dd><dt>RAM</dt><dd id="s2"></dd><dt>Disk</dt><dd id="s3"></dd><dt>Node</dt><dd id="s4"></dd><dt>OS</dt><dd id="s5"></dd><dt>Runs for</dt><dd id="s6"></dd><dt>Port forwards</dt><dd id="s7"></dd></dl><span class="free">Free for the customer</span></div></div></div>`;
    const el = id => document.getElementById(id), num = id => parseInt(el(id).value, 10) || 0;
    const pick = () => plans.find(x => x.key === st.plan);
    const set = (id, v) => { const e = el(id); if (e.textContent !== v) { e.textContent = v; e.classList.remove("pop"); void e.offsetWidth; e.classList.add("pop"); } };
    const sum = () => {
      const c = st.mode === "custom", p = pick(), cpu = c ? num("gc") : p ? p.cpu : 0, ram = c ? num("gr") : p ? p.ram : 0, dk = c ? num("gk") : p ? p.disk : 0;
      el("gsn").textContent = c ? "Custom" : p ? p.name : "No plan"; set("s1", cpu + " cores"); set("s2", ram + " GB"); set("s3", dk + " GB");
      set("s4", el("gn").selectedOptions[0] ? el("gn").selectedOptions[0].textContent : "-"); set("s5", el("gi").selectedOptions[0] ? el("gi").selectedOptions[0].textContent : "-"); set("s6", num("gd") + " days"); set("s7", el("gpl").value === "" ? "Site default" : String(num("gpl")));
      $$("[data-q]", pane).forEach(g => { const v = num(g.dataset.q); $$("button", g).forEach(b => b.classList.toggle("on", +b.dataset.v === v)); });
    };
    const view = () => {
      $$("#gseg button").forEach(b => b.classList.toggle("on", b.dataset.m === st.mode));
      el("gtpl").hidden = st.mode !== "tpl"; el("gcus").hidden = st.mode !== "custom";
      $$(".gv-plan").forEach(b => b.classList.toggle("on", b.dataset.k === st.plan)); sum();
    };
    el("gseg").onclick = e => { const b = e.target.closest("button"); if (b) { st.mode = b.dataset.m; view(); } };
    $$(".gv-plan").forEach(b => b.onclick = () => { st.plan = b.dataset.k; view(); });
    $$("[data-q]", pane).forEach(g => g.onclick = e => { const b = e.target.closest("button"); if (b) { el(g.dataset.q).value = b.dataset.v; sum(); } });
    ["gc", "gr", "gk", "gd", "gn", "gi", "gpl"].forEach(id => el(id).addEventListener("input", sum));
    const loadIps = async () => { const x = await api("GET", "/api/admin/ips?node=" + el("gn").value), free = x.ok ? x.rows.filter(i => !i.server_id) : [];
      el("gip").innerHTML = '<option value="">None (SSH on node IP + port)</option>' + (free.length ? '<option value="auto">Auto: next free IP</option>' : "") + free.map(i => `<option value="${i.id}">${esc(i.ip)}</option>`).join(""); };
    el("gn").addEventListener("change", loadIps); loadIps(); view();
    let wt, wseq = 0;
    el("gu").addEventListener("input", () => {
      clearTimeout(wt); const q = el("gu").value.trim(), w = el("gwho"); w.className = "gv-who"; w.textContent = "";
      if (!q) return; wt = setTimeout(async () => { const n = ++wseq, r = await api("GET", "/api/admin/users?q=" + encodeURIComponent(q)); if (n !== wseq || !r.ok) return;
        const u = r.users.find(x => String(x.id) === q || (x.email || "").toLowerCase() === q.toLowerCase() || (x.username || "").toLowerCase() === q.toLowerCase());
        if (u) { w.className = "gv-who ok"; w.textContent = "✓ " + u.username + (u.email ? " · " + u.email : "") + " · #" + u.id + " · " + u.servers + " VPS"; } else { w.className = "gv-who bad"; w.textContent = "No exact match yet. Use the user ID, full email or exact username."; } }, 350);
    });
    el("gok").onclick = async e => {
      const b = e.currentTarget, m = el("gmsg"); m.className = "msg"; m.textContent = "";
      const d = { user: el("gu").value, node: +el("gn").value, image: el("gi").value, name: el("gname").value, days: num("gd"), public_ip: el("gip").value, ports: el("gpl").value };
      if (st.mode === "custom") { d.plan = "custom"; d.custom = { cpu: num("gc"), ram: num("gr"), disk: num("gk") }; } else d.plan = st.plan;
      const x = await api("POST", "/api/admin/vps", d);
      if (!x.ok) { m.textContent = x.error || "Failed"; return; }
      m.className = "msg ok"; m.textContent = "VPS #" + x.id + " is being set up. It appears on the customer's Home in a minute or two."; toast("VPS created");
    };
  };
})();
