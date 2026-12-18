"use strict";
/* Admin tweaks for the paid panel: no BOLTs tools, a "Give VPS" form, a quick VPS list with expiry. Loaded after admin.js / admin2.js. */
(() => {
  if (!window.PAID || !window.AXADM) return;
  const { S, pane, hdr, tbl, canW, show } = window.AXADM, side = $("#side");
  const DROP = ["promos", "quests", "ledger"];
  const ORDER = [["overview", "Overview"], ["users", "Users"], ["servers", "VPS"], ["give", "Give VPS"], ["plans", "Plans"], ["nodes", "Nodes"], ["images", "OS images"], ["tickets", "Tickets"], ["jobs", "Jobs"], ["settings", "Site settings"], ["audit", "Audit log"]];
  side.innerHTML = ORDER.filter(([k]) => canW || k !== "give").map(([k, l]) => `<button data-s="${k}">${l}</button>`).join("");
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

  // Give VPS
  S.give = async () => {
    const [pl, nd, im] = await Promise.all(["plans", "nodes", "images"].map(k => api("GET", "/api/admin/" + k)));
    if (!pl.ok || !nd.ok || !im.ok) { pane.innerHTML = '<div class="card">' + esc(pl.error || nd.error || im.error || "Could not load") + "</div>"; return; }
    const opt = (rows, v, t, ok = x => x.enabled) => rows.filter(ok).map(x => `<option value="${esc(x[v])}">${esc(t(x))}</option>`).join("");
    pane.innerHTML = hdr("Give a VPS", "Create a VPS for a customer. Nothing is charged. You decide how long it runs; extend it later from VPS.") + `<div class="card" style="max-width:640px">
      <label class="f">Customer (user ID, email or username)</label><input class="i" id="gu" autocomplete="off" placeholder="peter@example.com">
      <div class="grid g2"><div><label class="f">Plan</label><select class="i" id="gp">${opt(pl.rows, "key", x => `${x.name} · ${x.cpu} vCPU · ${x.ram} GB · ${x.disk} GB`)}</select></div>
        <div><label class="f">Node</label><select class="i" id="gn">${opt(nd.rows, "id", x => `${x.flag || ""} ${x.name}`)}</select></div></div>
      <div class="grid g2"><div><label class="f">Operating system</label><select class="i" id="gi">${opt(im.rows, "key", x => x.label)}</select></div>
        <div><label class="f">Runs for (days)</label><input class="i" id="gd" type="number" min="1" max="3650" value="30"></div></div>
      <label class="f">Public IP</label><select class="i" id="gip"><option value="">None (SSH on node IP + port)</option></select>
      <label class="f">VPS name (optional)</label><input class="i" id="gname" maxlength="32" placeholder="mc-eu-1">
      <div class="msg" id="gmsg"></div><div class="row" style="margin-top:16px"><button class="btn w" id="gok">Create VPS</button></div></div>`;
    const loadIps = async () => { const x = await api("GET", "/api/admin/ips?node=" + $("#gn").value), free = x.ok ? x.rows.filter(i => !i.server_id) : [];
      $("#gip").innerHTML = '<option value="">None (SSH on node IP + port)</option>' + (free.length ? '<option value="auto">Auto: next free IP</option>' : "") + free.map(i => `<option value="${i.id}">${esc(i.ip)}</option>`).join(""); };
    $("#gn").onchange = loadIps; loadIps();
    $("#gok").onclick = async e => {
      const b = e.target, m = $("#gmsg"); b.disabled = true; m.className = "msg"; m.textContent = "";
      const x = await api("POST", "/api/admin/vps", { user: $("#gu").value, plan: $("#gp").value, node: +$("#gn").value, image: $("#gi").value, name: $("#gname").value, days: +$("#gd").value, public_ip: $("#gip").value });
      b.disabled = false; if (!x.ok) { m.textContent = x.error || "Failed"; return; }
      m.className = "msg ok"; m.textContent = "VPS #" + x.id + " is being set up. It appears on the customer's Home in a minute or two."; toast("VPS created");
    };
  };
})();
