/* Holi scene for the panel. Loaded by festival.js. Layers: aurora + line-art rangoli + paint stains (behind the UI),
   brass pichkaris, jets of colour, gulal powder (above). Tap or click anywhere to throw gulal. */
(function () {
  "use strict";
  var PAL = ["#ff2d95", "#ffb300", "#3dff8a", "#00c2ff", "#a855f7", "#ff5a1f"], r = Math.random, TAU = 6.2832;
  var NS = "http://www.w3.org/2000/svg", uid = 0;
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var qs = new URLSearchParams(location.search);
  var mobile = innerWidth < 700, dpr = Math.min(devicePixelRatio || 1, 2);
  function S(tag, a, p) { var e = document.createElementNS(NS, tag); for (var k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; }
  function D(cls, id, p) { var e = document.createElement("div"); if (cls) e.className = cls; if (id) e.id = id; (p || document.body).appendChild(e); return e; }

  /* ---------- line-art rangoli ---------- */
  function petal(R0, h, w) { return "M0," + -R0 + " C" + w + "," + (-R0 - h * .3) + " " + w + "," + (-R0 - h * .8) + " 0," + -(R0 + h) + " C" + -w + "," + (-R0 - h * .8) + " " + -w + "," + (-R0 - h * .3) + " 0," + -R0 + "Z"; }
  function rangoli() {
    var id = "rg" + (++uid), s = S("svg", { viewBox: "-100 -100 200 200" }), df = S("defs", {}, s);
    var g = S("linearGradient", { id: id, x1: 0, y1: 0, x2: 1, y2: 1 }, df);
    S("stop", { offset: 0, "stop-color": "#ffd76a" }, g); S("stop", { offset: 1, "stop-color": "#ff7ac0" }, g);
    var st = "url(#" + id + ")";
    function ring(n, R0, h, w, off, fo, sw) { for (var i = 0; i < n; i++) S("path", { d: petal(R0, h, w), fill: PAL[(i + off) % 6], "fill-opacity": fo, stroke: st, "stroke-width": sw, transform: "rotate(" + (360 / n * i) + ")" }, s); }
    function dots(n, R, rad, f) { for (var i = 0; i < n; i++) { var a = i / n * TAU; S("circle", { cx: (Math.sin(a) * R).toFixed(2), cy: (-Math.cos(a) * R).toFixed(2), r: rad, fill: f }, s); } }
    S("circle", { r: 98, fill: "none", stroke: st, "stroke-width": .5 }, s); S("circle", { r: 95, fill: "none", stroke: st, "stroke-width": .35, "stroke-dasharray": "1.2 2.4" }, s);
    ring(24, 70, 22, 9, 0, .16, .55);
    for (var i = 0; i < 24; i++) S("path", { d: petal(70, 13, 5), fill: PAL[(i + 3) % 6], "fill-opacity": .3, stroke: st, "stroke-width": .45, transform: "rotate(" + (i * 15 + 7.5) + ")" }, s);
    dots(48, 64, .9, "#ffd76a"); S("circle", { r: 60, fill: "none", stroke: st, "stroke-width": .4 }, s);
    ring(16, 34, 26, 12, 1, .22, .6); ring(16, 34, 15, 6, 4, .35, .5);
    for (i = 0; i < 16; i++) S("path", { d: "M0,-27 L4,-22 L0,-17 L-4,-22Z", fill: "none", stroke: st, "stroke-width": .5, transform: "rotate(" + (i * 22.5 + 11.25) + ")" }, s);
    dots(32, 30, .8, "#fff"); S("circle", { r: 16, fill: "#ff2d95", "fill-opacity": .35, stroke: st, "stroke-width": .6 }, s);
    for (i = 0; i < 8; i++) S("path", { d: petal(3, 11, 4), fill: PAL[i % 6], "fill-opacity": .5, stroke: st, "stroke-width": .4, transform: "rotate(" + (i * 45) + ")" }, s);
    S("circle", { r: 3, fill: "#ffd76a" }, s); return s;
  }

  /* ---------- scene ---------- */
  var scene = D("", "holi-scene");
  ["p", "y", "c", "v", "g"].forEach(function (k) { D("h-blob " + k, "", scene); });
  var a = D("h-rg a", "", scene); a.appendChild(rangoli()); var b = D("h-rg b", "", scene); b.appendChild(rangoli());
  var stain = document.createElement("canvas"); stain.id = "holi-stain"; scene.appendChild(stain); D("h-grain", "", scene);
  var sctx = stain.getContext("2d"), W = 0, H = 0;

  /* ---------- pichkaris (brass) ---------- */
  function gun(side) {
    var w = D("holi-gun " + side), k = side; w.innerHTML =
      '<svg viewBox="0 0 300 130"><defs>' +
      '<linearGradient id="br' + k + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6b3d0c"/><stop offset=".2" stop-color="#d99a2b"/><stop offset=".38" stop-color="#fff1b5"/><stop offset=".55" stop-color="#e3a833"/><stop offset=".85" stop-color="#8a5514"/><stop offset="1" stop-color="#4b2a07"/></linearGradient>' +
      '<linearGradient id="bd' + k + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b1f05"/><stop offset=".4" stop-color="#b87a1d"/><stop offset=".6" stop-color="#ffdf8a"/><stop offset="1" stop-color="#3b1f05"/></linearGradient>' +
      '<linearGradient id="wd' + k + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a1a08"/><stop offset=".45" stop-color="#b56a2c"/><stop offset="1" stop-color="#3a1a08"/></linearGradient>' +
      '<linearGradient id="st' + k + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#777"/><stop offset=".5" stop-color="#f0f0f4"/><stop offset="1" stop-color="#666"/></linearGradient>' +
      '<linearGradient id="lq' + k + '" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ff2d95"/><stop offset=".5" stop-color="#ffb300"/><stop offset="1" stop-color="#00c2ff"/></linearGradient></defs>' +
      '<rect x="14" y="58" width="44" height="7" fill="url(#st' + k + ')"/><rect x="0" y="36" width="16" height="52" rx="7" fill="url(#wd' + k + ')"/><rect x="5" y="41" width="3" height="42" rx="1.5" fill="#fff" opacity=".22"/>' +
      '<rect x="52" y="38" width="176" height="44" rx="8" fill="url(#br' + k + ')"/><rect x="56" y="43" width="168" height="5" rx="2.5" fill="#fff" opacity=".45"/>' +
      '<rect x="92" y="38" width="58" height="44" fill="#5a1820"/><rect x="92" y="38" width="58" height="44" fill="url(#br' + k + ')" opacity=".28"/>' +
      '<g stroke="#4b2a07" stroke-opacity=".5" stroke-width="1.2"><path d="M98 38v44M106 38v44M114 38v44M122 38v44M130 38v44M138 38v44M146 38v44"/></g>' +
      '<rect x="44" y="34" width="14" height="52" rx="4" fill="url(#bd' + k + ')"/><rect x="156" y="34" width="12" height="52" rx="4" fill="url(#bd' + k + ')"/><rect x="216" y="34" width="14" height="52" rx="4" fill="url(#bd' + k + ')"/>' +
      '<path d="M230 44 L270 52 Q276 60 270 68 L230 76Z" fill="url(#br' + k + ')"/><path d="M234 49 L266 55" stroke="#fff" stroke-opacity=".5" stroke-width="2"/>' +
      '<rect x="268" y="50" width="10" height="20" rx="4" fill="url(#bd' + k + ')"/><ellipse cx="278" cy="60" rx="3" ry="7" fill="#2a1503"/>' +
      '<circle class="nz" cx="279" cy="60" r="2" fill="none"/>' +
      '<rect x="176" y="82" width="40" height="30" rx="7" fill="#1d0a26" stroke="url(#bd' + k + ')" stroke-width="3"/><rect x="182" y="95" width="28" height="12" rx="4" fill="url(#lq' + k + ')"/></svg>';
    return w;
  }
  var gl = gun("l"), gr = gun("r");

  /* ---------- bunting (desktop) ---------- */
  function bunting() {
    var x0 = 270, x1 = innerWidth - 430, len = x1 - x0;
    if (len < 200) return;
    var sv = S("svg", { class: "h-bunting", width: len, height: 64, viewBox: "0 0 " + len + " 64" }, document.body); sv.style.left = x0 + "px";
    var sag = 20; S("path", { d: "M0,2 Q" + len / 2 + "," + (2 + sag * 2) + " " + len + ",2", fill: "none", stroke: "#ffd76a", "stroke-width": 1.4, "stroke-opacity": .9 }, sv);
    var n = Math.floor(len / 40);
    for (var i = 0; i < n; i++) {
      var t = (i + .5) / n, x = t * len, y = 2 + 4 * sag * t * (1 - t) * 1 - 0 + 0; y = 2 + (2 * sag) * 2 * t * (1 - t);
      var g = S("g", { class: "fl", style: "animation-delay:" + (-r() * 3.6).toFixed(2) + "s" }, sv), c = PAL[i % 6];
      S("path", { d: "M" + (x - 12) + "," + y + " L" + (x + 12) + "," + y + " L" + x + "," + (y + 30) + "Z", fill: c }, g);
      S("path", { d: "M" + x + "," + y + " L" + (x + 12) + "," + y + " L" + x + "," + (y + 30) + "Z", fill: "#000", "fill-opacity": .18 }, g);
      S("path", { d: "M" + (x - 12) + "," + y + " L" + (x + 12) + "," + y, stroke: "#fff", "stroke-opacity": .5, "stroke-width": 1.2 }, g);
    }
  }
  if (!mobile) bunting();

  if (reduce) return;

  /* ---------- canvases, sprites ---------- */
  var cv = document.createElement("canvas"); cv.id = "holi-fx"; document.body.appendChild(cv); var ctx = cv.getContext("2d");
  var sprites = PAL.map(function (c) { var o = document.createElement("canvas"); o.width = o.height = 96; var x = o.getContext("2d"), g = x.createRadialGradient(48, 48, 0, 48, 48, 48); g.addColorStop(0, c); g.addColorStop(.45, c + "aa"); g.addColorStop(1, c + "00"); x.fillStyle = g; x.fillRect(0, 0, 96, 96); return o; });
  function size() {
    W = innerWidth; H = innerHeight; cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    stain.width = W * dpr; stain.height = H * dpr; sctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  size(); var rt; addEventListener("resize", function () { clearTimeout(rt); rt = setTimeout(size, 150); });

  /* ---------- paint splat on the stain layer ---------- */
  function splat(x, y, R, ci) {
    var col = PAL[ci], n = 16, pts = [], i;
    for (i = 0; i < n; i++) { var an = i / n * TAU, rr = R * (.72 + r() * .5); pts.push([x + Math.cos(an) * rr, y + Math.sin(an) * rr]); }
    var g = sctx.createRadialGradient(x, y, 0, x, y, R * 1.2); g.addColorStop(0, col + "ee"); g.addColorStop(.7, col + "99"); g.addColorStop(1, col + "22");
    sctx.fillStyle = g; sctx.beginPath(); sctx.moveTo((pts[0][0] + pts[n - 1][0]) / 2, (pts[0][1] + pts[n - 1][1]) / 2);
    for (i = 0; i < n; i++) { var p = pts[i], q = pts[(i + 1) % n]; sctx.quadraticCurveTo(p[0], p[1], (p[0] + q[0]) / 2, (p[1] + q[1]) / 2); }
    sctx.fill();
    var drops = 6 + (r() * 5 | 0);
    for (i = 0; i < drops; i++) {
      var a2 = r() * TAU, d = R * (1.1 + r() * 1.0), rad = R * (.04 + r() * .14) * (1.6 - d / (R * 2.6)), ex = x + Math.cos(a2) * d, ey = y + Math.sin(a2) * d;
      sctx.fillStyle = col + "cc"; sctx.beginPath(); sctx.arc(ex, ey, Math.max(rad, 1), 0, TAU); sctx.fill();
      if (r() < .3) { var sx = x + Math.cos(a2) * R * .85, sy = y + Math.sin(a2) * R * .85, nx = -Math.sin(a2) * rad, ny = Math.cos(a2) * rad; sctx.beginPath(); sctx.moveTo(sx + nx * 1.4, sy + ny * 1.4); sctx.lineTo(ex, ey); sctx.lineTo(sx - nx * 1.4, sy - ny * 1.4); sctx.closePath(); sctx.fill(); }
    }
  }

  /* ---------- particles ---------- */
  var puffs = [], jets = [], mist = [], t0 = 0, last = 0, frameN = 0, lastPuff = 0, run = true;
  function burst(x, y, n, main) {
    n = mobile ? Math.round(n * .7) : n;
    for (var i = 0; i < n; i++) { var an = r() * TAU, v = .6 + r() * (mobile ? 4.4 : 6); puffs.push({ x: x, y: y, vx: Math.cos(an) * v, vy: Math.sin(an) * v - .4, s: 14 + r() * 22, gr: .55 + r() * .5, l: 1, dl: .009 + r() * .008, ci: r() < .62 ? main : (r() * 6 | 0) }); }
  }
  function nozzle(g) { var b = g.querySelector(".nz").getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }
  var ANG = 38 * Math.PI / 180, GRAV = .2;
  function emit(g, side, t, dt) {
    var o = nozzle(g), D = (mobile ? .72 : .5) * W, v = Math.sqrt(D * GRAV / Math.sin(2 * ANG)), ci = (Math.floor(t * 2.4) + (side < 0 ? 3 : 0)) % 6, n = Math.ceil(5 * dt);
    for (var i = 0; i < n; i++) { var sp = v * (.96 + r() * .08), an = ANG + (r() - .5) * .05; jets.push({ x: o[0], y: o[1], vx: Math.cos(an) * sp * side, vy: -Math.sin(an) * sp, ci: ci, rad: 2.6 + r() * 1.8, ty: H * (.32 + r() * .42), l: 1 }); }
  }
  function frame(ts) {
    if (!run) return; if (!t0) t0 = last = ts;
    var dt = Math.min(2.5, (ts - last) / 16.67), t = (ts - t0) / 1000; last = ts; frameN++;
    ctx.clearRect(0, 0, W, H);
    var ph = t % 7; if (ph < 3.2) emit(gl, 1, t, dt); else if (ph > 3.5 && ph < 6.7) emit(gr, -1, t, dt);
    if (ts - lastPuff > 3200) { lastPuff = ts; burst(r() < .5 ? W * .08 : W * .92, H * (.12 + r() * .22), 20, r() * 6 | 0); }
    ctx.globalCompositeOperation = "lighter"; ctx.lineCap = "round";
    for (var i = jets.length - 1; i >= 0; i--) {
      var d = jets[i], px = d.x, py = d.y; d.x += d.vx * dt; d.y += d.vy * dt; d.vy += GRAV * dt;
      if ((d.vy > 0 && d.y >= d.ty) || d.y > H + 10 || d.x < -20 || d.x > W + 20) {
        if (d.y < H && r() < (mobile ? .05 : .08)) { splat(d.x, d.y, 10 + r() * 16, d.ci); for (var k = 0; k < 3; k++) mist.push({ x: d.x, y: d.y, vx: (r() - .5) * 3, vy: -r() * 3, ci: d.ci, l: 1 }); }
        jets.splice(i, 1); continue;
      }
      ctx.globalAlpha = .85; ctx.strokeStyle = PAL[d.ci]; ctx.lineWidth = d.rad * 2; ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(d.x, d.y); ctx.stroke();
      ctx.globalAlpha = .22; ctx.drawImage(sprites[d.ci], d.x - d.rad * 4, d.y - d.rad * 4, d.rad * 8, d.rad * 8);
    }
    for (i = mist.length - 1; i >= 0; i--) { var m = mist[i]; m.x += m.vx * dt; m.y += m.vy * dt; m.vy += .14 * dt; m.l -= .03 * dt; if (m.l <= 0) { mist.splice(i, 1); continue; } ctx.globalAlpha = m.l * .8; ctx.fillStyle = PAL[m.ci]; ctx.beginPath(); ctx.arc(m.x, m.y, 2.2, 0, TAU); ctx.fill(); }
    for (i = puffs.length - 1; i >= 0; i--) {
      var p = puffs[i]; p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= Math.pow(.955, dt); p.vy = p.vy * Math.pow(.955, dt) + .012 * dt; p.s += p.gr * dt; p.l -= p.dl * dt;
      if (p.l <= 0) { puffs.splice(i, 1); continue; }
      ctx.globalAlpha = p.l * p.l * .5; ctx.drawImage(sprites[p.ci], p.x - p.s, p.y - p.s, p.s * 2, p.s * 2);
    }
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
    // stains fade slowly; a stronger pass now and then clears 8-bit residue
    sctx.globalCompositeOperation = "destination-out"; sctx.fillStyle = "rgba(0,0,0," + (frameN % 24 ? .0012 : .03) + ")"; sctx.fillRect(0, 0, W, H); sctx.globalCompositeOperation = "source-over";
    requestAnimationFrame(frame);
  }
  document.addEventListener("visibilitychange", function () { run = !document.hidden; if (run) { last = performance.now(); requestAnimationFrame(frame); } });

  /* ---------- throw gulal ---------- */
  var lastTap = 0;
  addEventListener("pointerdown", function (e) {
    if (e.target.closest && e.target.closest("#holi-intro")) return;
    var now = performance.now(); if (now - lastTap < 140) return; lastTap = now;
    var ci = r() * 6 | 0; burst(e.clientX, e.clientY, 34, ci); splat(e.clientX, e.clientY, 16 + r() * 18, ci);
  }, { passive: true });
  var lm = 0; addEventListener("pointermove", function (e) { if (e.pointerType !== "mouse") return; var now = performance.now(); if (now - lm < 55) return; lm = now; puffs.push({ x: e.clientX, y: e.clientY, vx: (r() - .5) * .8, vy: (r() - .5) * .8, s: 10 + r() * 8, gr: .5, l: .8, dl: .02, ci: r() * 6 | 0 }); }, { passive: true });

  requestAnimationFrame(frame);

  /* ---------- intro (once a day, or ?fest=holi&intro=1) ---------- */
  var today = new Date().toDateString(), seen = null; try { seen = localStorage.getItem("axholi_intro"); } catch (e) { }
  if (seen !== today || qs.get("intro")) {
    try { localStorage.setItem("axholi_intro", today); } catch (e) { }
    var ov = D("", "holi-intro"), rg = D("hr", "", ov); rg.appendChild(rangoli());
    var inner = D("hi", "", ov), brand = document.querySelector(".brand span"), nm = brand ? brand.textContent : "AxionHost";
    var h1 = document.createElement("h1"); h1.textContent = "होली है!"; inner.appendChild(h1);
    var pp = document.createElement("p"); pp.textContent = "Happy Holi from " + nm; inner.appendChild(pp);
    var sm = document.createElement("small"); sm.textContent = "Tap anywhere to continue"; inner.appendChild(sm);
    var done = false; function close() { if (done) return; done = true; ov.classList.add("out"); setTimeout(function () { ov.remove(); }, 900); }
    ov.addEventListener("click", function () { burst(innerWidth / 2, innerHeight / 2, 40, r() * 6 | 0); close(); });
    [[.15, .1, .62, 0], [.2, .9, .62, 3], [.55, .5, .35, 1], [.9, .2, .8, 4], [1.1, .8, .25, 2], [1.4, .5, .55, 5], [1.9, .15, .4, 0], [2.0, .85, .6, 3]].forEach(function (b2) {
      setTimeout(function () { burst(b2[1] * innerWidth, b2[2] * innerHeight, 44, b2[3]); }, b2[0] * 1000);
    });
    setTimeout(close, qs.get("intro") === "hold" ? 1e9 : 3400);
  }
})();
