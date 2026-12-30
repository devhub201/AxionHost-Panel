"use strict";
/* Admin: Dedicated IPv4. Paste a vendor install command (never shown to customers), get our own one-line command to give the customer. */
(() => {
const A = window.AXADM; if (!A) return;
const { S, pane, hdr, tbl, canW } = A;
const when = t => t ? new Date(t * 1000).toLocaleString() : "-";
const pill = c => c.status === "done" ? '<span class="pill running"><i></i>ready</span>' : c.status === "failed" ? '<span class="pill failed"><i></i>failed</span>' : c.status === "running" ? '<span class="pill"><i></i>installing</span>' : c.status === "revoked" ? '<span class="pill failed"><i></i>revoked</span>' : '<span class="pill"><i></i>waiting</span>';
S.ipv4 = async () => {
  const r = await api("GET", "/api/admin/ipv4"); if (!r.ok) return;
  const form = canW ? `<div class="card" style="margin-bottom:16px"><h3 style="margin:0 0 6px">New customer command</h3><p class="sub">Paste the install command you got from the IP provider. The customer never sees it: they get a short command of ours that works for 24 hours.</p>
    <label class="f">Provider install command</label><textarea class="i" id="vc" rows="3" placeholder="curl -fsSL ... --token ...   (or type: test)" style="width:100%;font-family:monospace;font-size:12px"></textarea>
    <label class="f">VPS id (optional, shows the IP on that VPS page)</label><input class="i" id="vs" type="number" min="1" placeholder="e.g. 45" style="max-width:200px">
    <div class="row" style="margin-top:12px"><button class="btn" id="vg">Generate customer command</button><span class="grow"></span></div><div class="msg" id="vm"></div>
    <div id="vo" style="display:none;margin-top:12px"><label class="f">Send this to the customer</label><div class="row"><input class="i grow" id="vcmd" readonly style="font-family:monospace;font-size:12px"><button class="btn sm" id="vcp">Copy</button></div><p class="sub">They run it as root on their VPS. It shows live progress and the new IP at the end.</p></div></div>` : "";
  pane.innerHTML = hdr("Dedicated IPv4", "Give a VPS its own public IPv4 with one command.") + form + tbl(["#", "VPS", "Status", "Progress", "IP", "Created", ""], r.codes.map(c => `<tr><td>${c.id}</td><td>${c.server_id ? "#" + c.server_id + " " + esc(c.server || "") : "-"}</td><td>${pill(c)}${c.error ? '<div class="sub">' + esc(c.error) + "</div>" : ""}</td><td>${c.status === "done" ? "100%" : c.progress + "% " + esc(c.step || "")}</td><td><b>${esc(c.ip || "-")}</b></td><td class="sub">${when(c.created)}</td><td>${canW && c.status !== "done" && c.status !== "revoked" ? `<button class="btn sm red" data-rv="${c.id}">Revoke</button>` : ""}</td></tr>`));
  $$("[data-rv]", pane).forEach(b => b.onclick = async () => { const x = await api("POST", "/api/admin/ipv4/revoke", { id: +b.dataset.rv }); toast(x.ok ? "Revoked" : x.error, !x.ok); S.ipv4(); });
  if (!canW) return;
  $("#vg").onclick = async () => {
    const x = await api("POST", "/api/admin/ipv4", { cmd: $("#vc").value, server: $("#vs").value }); const m = $("#vm");
    m.className = "msg" + (x.ok ? " ok" : ""); m.textContent = x.ok ? "Ready. Valid for 24 hours." : x.error; if (!x.ok) return;
    $("#vc").value = ""; $("#vo").style.display = ""; $("#vcmd").value = x.command;
    $("#vcp").onclick = () => { $("#vcmd").select(); try { navigator.clipboard.writeText(x.command); } catch (e) { document.execCommand("copy"); } toast("Copied"); };
  };
};
})();
