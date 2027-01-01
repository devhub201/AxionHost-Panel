/* Holi scene: rangoli, gulal splashes, pichkaris spraying colour, bunting. Loaded by festival.js. */
(function () {
  "use strict";
  var COL = ["#ff3d9a", "#ffd600", "#00d0ff", "#7cff6b", "#a855f7", "#ff7a1a"], r = Math.random;
  var NS = "http://www.w3.org/2000/svg";
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function el(tag, attrs, parent) { var e = document.createElementNS(NS, tag); for (var k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }

  function rangoli() {
    var s = el("svg", { viewBox: "-100 -100 200 200" });
    function ring(n, R, rx, ry, off) { for (var i = 0; i < n; i++) { var a = 360 / n * i; el("ellipse", { cx: 0, cy: -R, rx: rx, ry: ry, fill: COL[(i + off) % COL.length], transform: "rotate(" + a + ")" }, s); } }
    function dots(n, R, rad, fill) { for (var i = 0; i < n; i++) { var a = i / n * 6.2832; el("circle", { cx: Math.sin(a) * R, cy: -Math.cos(a) * R, r: rad, fill: fill }, s); } }
    el("circle", { r: 96, fill: "none", stroke: "#ffd600", "stroke-width": 1.2 }, s);
    ring(28, 86, 4.5, 11, 0); dots(56, 72, 1.6, "#fff");
    ring(20, 58, 7, 15, 2);
    for (var i = 0; i < 20; i++) el("path", { d: "M0,-40 L5,-33 L0,-26 L-5,-33Z", fill: COL[(i + 4) % 6], transform: "rotate(" + (i * 18) + ")" }, s);
    dots(20, 46, 2, "#fff"); ring(10, 26, 7, 13, 1);
    el("circle", { r: 15, fill: "#ffd600" }, s); el("circle", { r: 10, fill: "#ff3d9a" }, s); el("circle", { r: 5, fill: "#fff" }, s);
    return s;
  }

  var scene = document.createElement("div"); scene.id = "holi-scene";
  var cvs = document.createElement("canvas"); cvs.id = "holi-splat"; scene.appendChild(cvs);
  ["a", "b", "c"].forEach(function (k) { var d = document.createElement("div"); d.className = "holi-rg " + k; d.appendChild(rangoli()); scene.appendChild(d); });
  document.body.appendChild(scene);

  // static paint splats
  function splats() {
    var W = innerWidth, H = innerHeight, dpr = Math.min(devicePixelRatio || 1, 2); cvs.width = W * dpr; cvs.height = H * dpr;
    var c = cvs.getContext("2d"); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, H);
    var n = W < 700 ? 6 : 10;
    for (var i = 0; i < n; i++) {
      var x = r() * W, y = r() * H, R = (W < 700 ? 34 : 50) + r() * 60, col = COL[i % COL.length];
      c.globalAlpha = .2 + r() * .1; c.fillStyle = col; c.beginPath(); c.arc(x, y, R, 0, 6.2832); c.fill();
      for (var j = 0; j < 12; j++) { var a = r() * 6.2832, d = R * (.9 + r() * .7), rr = R * (.08 + r() * .2); c.beginPath(); c.arc(x + Math.cos(a) * d, y + Math.sin(a) * d, rr, 0, 6.2832); c.fill(); if (r() < .5) { c.beginPath(); c.moveTo(x + Math.cos(a) * R * .8, y + Math.sin(a) * R * .8); c.lineTo(x + Math.cos(a) * d, y + Math.sin(a) * d); c.lineWidth = rr * .9; c.lineCap = "round"; c.strokeStyle = col; c.stroke(); } }
    }
  }
  splats(); var rz; addEventListener("resize", function () { clearTimeout(rz); rz = setTimeout(splats, 200); });

  // bunting (desktop)
  var bw = innerWidth, bs = el("svg", { class: "holi-bunting", viewBox: "0 0 " + bw + " 46", preserveAspectRatio: "none" });
  el("path", { d: "M0,4 Q" + bw / 2 + ",30 " + bw + ",4", fill: "none", stroke: "#ffd600", "stroke-width": 1.6 }, bs);
  var cnt = Math.max(10, Math.round(bw / 58));
  for (var i = 0; i < cnt; i++) {
    var t = (i + .5) / cnt, x = t * bw, y = 4 + 2 * 26 * t * (1 - t) * 1.0;
    el("path", { d: "M" + (x - 13) + "," + (y + 1) + " L" + (x + 13) + "," + (y + 1) + " L" + x + "," + (y + 26) + "Z", fill: COL[i % COL.length], opacity: .92 }, bs);
  }
  document.body.appendChild(bs);

  // pichkaris
  function gun(side) {
    var w = document.createElement("div"); w.className = "holi-gun " + side;
    w.innerHTML = '<svg viewBox="0 0 240 120"><defs><linearGradient id="hg' + side + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff7ab8"/><stop offset="1" stop-color="#c2107a"/></linearGradient><linearGradient id="ht' + side + '" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#00d0ff"/><stop offset="1" stop-color="#7cff6b"/></linearGradient></defs>' +
      '<rect x="0" y="22" width="9" height="44" rx="4" fill="#ffd600"/><rect x="8" y="42" width="30" height="5" fill="#d9d9e0"/>' +
      '<rect x="36" y="30" width="150" height="34" rx="17" fill="url(#hg' + side + ')"/><rect x="44" y="35" width="134" height="8" rx="4" fill="#fff" opacity=".3"/>' +
      '<rect x="84" y="60" width="62" height="50" rx="12" fill="#2b1040" stroke="#ffd600" stroke-width="3"/><rect x="90" y="78" width="50" height="26" rx="8" fill="url(#ht' + side + ')"/>' +
      '<path d="M186,36 L222,42 L222,52 L186,58Z" fill="#ffd600"/><rect x="218" y="40" width="10" height="14" rx="3" fill="#ff7a1a"/><circle class="nz" cx="230" cy="47" r="2" fill="none"/></svg>';
    document.body.appendChild(w); return w;
  }
  var gl = gun("l"), gr = gun("r");

  if (reduce) return;
  var cv = document.createElement("canvas"); cv.id = "holi-fx"; document.body.appendChild(cv);
  var ctx = cv.getContext("2d"), W, H, dpr = Math.min(devicePixelRatio || 1, 2);
  function size() { W = innerWidth; H = innerHeight; cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); }
  size(); addEventListener("resize", size);
  var drops = [], puffs = [], run = true, T0 = performance.now();
  function nozzle(g) { var b = g.querySelector(".nz").getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }
  function spray(g, side) {
    var o = nozzle(g), ang = -(24 + 14 + r() * 14) * Math.PI / 180, sp = (W < 700 ? 7 : 10) + r() * 4, dir = side === "l" ? 1 : -1;
    drops.push({ x: o[0], y: o[1], vx: Math.cos(ang) * sp * dir + (r() - .5) * .8, vy: Math.sin(ang) * sp + (r() - .5) * .8, c: COL[(r() * 6) | 0], s: 2 + r() * 3, l: 1 });
  }
  function puff() {
    var side = r() < .5 ? 0 : 1, x = side ? W - 20 - r() * 80 : 20 + r() * 80, y = H * (.08 + r() * .2), base = COL[(r() * 6) | 0];
    for (var i = 0; i < 26; i++) { var a = r() * 6.2832, v = .4 + r() * 2.2; puffs.push({ x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - .2, s: 10 + r() * 16, l: 1, c: r() < .7 ? base : COL[(r() * 6) | 0] }); }
  }
  var lastPuff = 0;
  function frame(ts) {
    if (!run) return; ctx.clearRect(0, 0, W, H);
    var ph = ((ts - T0) / 1000) % 6;                      // left gun 0-2.4s, right gun 3-5.4s
    if (ph < 2.4) { for (var k = 0; k < 4; k++) spray(gl, "l"); } else if (ph > 3 && ph < 5.4) { for (var k2 = 0; k2 < 4; k2++) spray(gr, "r"); }
    if (ts - lastPuff > 2200) { puff(); lastPuff = ts; }
    ctx.globalCompositeOperation = "source-over";
    drops = drops.filter(function (d) { return d.l > 0 && d.y < H + 20; });
    drops.forEach(function (d) { var px = d.x, py = d.y; d.x += d.vx; d.y += d.vy; d.vy += .2; d.l -= .006; ctx.globalAlpha = Math.min(1, d.l * 1.5); ctx.strokeStyle = d.c; ctx.lineWidth = d.s; ctx.lineCap = "round"; ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(d.x, d.y); ctx.stroke(); });
    puffs = puffs.filter(function (p) { return p.l > 0; });
    puffs.forEach(function (p) { p.x += p.vx; p.y += p.vy; p.vx *= .985; p.vy = p.vy * .985 + .01; p.s += .5; p.l -= .011; var g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.s); g.addColorStop(0, p.c); g.addColorStop(1, "rgba(0,0,0,0)"); ctx.globalAlpha = Math.max(p.l, 0) * .5; ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, p.s, 0, 6.2832); ctx.fill(); });
    ctx.globalAlpha = 1; requestAnimationFrame(frame);
  }
  document.addEventListener("visibilitychange", function () { run = !document.hidden; if (run) requestAnimationFrame(frame); });
  puff(); requestAnimationFrame(frame);
})();
