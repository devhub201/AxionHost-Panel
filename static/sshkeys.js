"use strict";
/* Settings → SSH keys: add a public key once, every VPS accepts it (no root password needed). */
(() => {
  const box = $("#sshk"); if (!box) return;
  const draw = keys => {
    box.innerHTML = `<div class="d">Log in to every VPS with a key instead of the root password. In Termius: <b>Keychain → + → Generate key</b> (ED25519), open the key, <b>Copy public key</b>, paste it here. Then edit your host in Termius, set <b>Username: root</b> and choose that key under <b>Key</b>. Never paste a private key.</div>
      ${keys.length ? `<div class="stack" style="margin:10px 0">${keys.map(k => `<div class="row sp" style="gap:10px"><div style="min-width:0"><b>${esc(k.name)}</b><div class="sub" style="overflow-wrap:anywhere"><code>${esc(k.type)}</code> · ${esc(k.fp)}</div></div><button class="btn sm red" data-kd="${k.id}">Remove</button></div>`).join("")}</div>` : '<div class="sub" style="margin:10px 0">No keys yet.</div>'}
      <label class="f" for="kn">Name</label><input class="i" id="kn" maxlength="40" placeholder="My phone">
      <label class="f" for="kk">Public key</label><textarea class="i" id="kk" rows="3" spellcheck="false" autocapitalize="off" autocomplete="off" placeholder="ssh-ed25519 AAAA… name" style="font-family:ui-monospace,monospace;font-size:12px"></textarea>
      <div class="msg" id="km"></div><button class="btn w" id="ka">Add key</button>`;
    $("#ka", box).onclick = async e => {
      const b = e.currentTarget, m = $("#km", box); b.disabled = true; m.className = "msg"; m.textContent = "";
      const r = await api("POST", "/api/ssh-keys", { name: $("#kn", box).value, key: $("#kk", box).value }); b.disabled = false;
      if (!r.ok) { m.textContent = r.error; return; }
      toast("Key added. Your running VPS will accept it in a few seconds."); load();
    };
    $$("[data-kd]", box).forEach(b => b.onclick = async () => { if (!confirm("Remove this key from all your VPS?")) return; const r = await api("POST", `/api/ssh-keys/${b.dataset.kd}/delete`); toast(r.ok ? "Key removed" : r.error, !r.ok); load(); });
  };
  async function load() { const r = await api("GET", "/api/ssh-keys"); if (r.ok) draw(r.keys); else box.innerHTML = `<div class="msg">${esc(r.error)}</div>`; }
  load();
})();
