/* Diwali and New Year scenes. Loaded by festival.js with html[data-festival] set.
   Shared: night sky + fireworks you can launch by tapping. Diwali: diyas, lanterns, marigold, rangoli.
   New Year: confetti cannons, fairy lights, sunburst, big year numerals, odometer intro. */
(function () {
  "use strict";
  var root = document.documentElement, id = root.getAttribute("data-festival"), DW = id === "diwali";
  root.setAttribute("data-scene", id);
  var r = Math.random, TAU = 6.2832, NS = "http://www.w3.org/2000/svg", uid = 0;
  var PAL = DW ? ["#ffd76a", "#ffb300", "#ff6a1a", "#ff2d55", "#ffffff", "#3dff8a", "#c77dff"] : ["#ffe08a", "#ffc94a", "#ffffff", "#6aa8ff", "#ff4d8d", "#3dffd0", "#c77dff"];
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches, mobile = innerWidth < 700, dpr = Math.min(devicePixelRatio || 1, 2);
  var qs = new URLSearchParams(location.search);
  function S(tag, a, p) { var e = document.createElementNS(NS, tag); for (var k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; }
  function D(cls, idn, p) { var e = document.createElement("div"); if (cls) e.className = cls; if (idn) e.id = idn; (p || document.body).appendChild(e); return e; }

  /* ---------- scene (behind UI) ---------- */
  var scene = D("", "s2-scene");
  ["a", "b", "c", "d"].forEach(function (k) { D("s2-blob " + k, "", scene); });
  var stars = document.createElement("canvas"); stars.id = "s2-stars"; scene.appendChild(stars);
  if (!DW) { D("s2-rays", "", scene); var y = D("s2-year", "", scene); var yr = new Date().getFullYear(); y.textContent = (new Date().getMonth() === 11 ? yr + 1 : yr); }
  if (DW) {
    var PR = ["#ffd76a", "#ffb300", "#ff6a1a", "#ff2d55", "#ffffff", "#c77dff"];
    var petal = function (R0, h, w) { return "M0," + -R0 + " C" + w + "," + (-R0 - h * .3) + " " + w + "," + (-R0 - h * .8) + " 0," + -(R0 + h) + " C" + -w + "," + (-R0 - h * .8) + " " + -w + "," + (-R0 - h * .3) + " 0," + -R0 + "Z"; };
    var rangoli = function () {
      var gid = "dg" + (++uid), s = S("svg", { viewBox: "-100 -100 200 200" }), df = S("defs", {}, s), g = S("linearGradient", { id: gid, x1: 0, y1: 0, x2: 1, y2: 1 }, df);
      S("stop", { offset: 0, "stop-color": "#ffe9a0" }, g); S("stop", { offset: 1, "stop-color": "#ff8a2a" }, g); var st = "url(#" + gid + ")";
      function ring(n, R0, h, w, off, fo, sw, rot) { for (var i = 0; i < n; i++) S("path", { d: petal(R0, h, w), fill: PR[(i + off) % 6], "fill-opacity": fo, stroke: st, "stroke-width": sw, transform: "rotate(" + (360 / n * i + (rot || 0)) + ")" }, s); }
      function dots(n, R, rad) { for (var i = 0; i < n; i++) { var a = i / n * TAU; S("circle", { cx: (Math.sin(a) * R).toFixed(2), cy: (-Math.cos(a) * R).toFixed(2), r: rad, fill: "#ffe9a0" }, s); } }
      S("circle", { r: 98, fill: "none", stroke: st, "stroke-width": .5 }, s); S("circle", { r: 95, fill: "none", stroke: st, "stroke-width": .35, "stroke-dasharray": "1.2 2.4" }, s);
      ring(24, 70, 22, 9, 0, .16, .55); ring(24, 70, 13, 5, 3, .3, .45, 7.5); dots(48, 64, .9); ring(16, 34, 26, 12, 1, .22, .6); ring(16, 34, 15, 6, 4, .35, .5);
      dots(32, 30, .8); S("circle", { r: 16, fill: "#ff6a1a", "fill-opacity": .35, stroke: st, "stroke-width": .6 }, s); ring(8, 3, 11, 4, 0, .5, .4); S("circle", { r: 3, fill: "#ffe9a0" }, s); return s;
    };
    var ra = D("s2-rg a", "", scene); ra.appendChild(rangoli()); var rb = D("s2-rg b", "", scene); rb.appendChild(rangoli());
  }
  D("s2-grain", "", scene);

  /* ---------- diya ---------- */
  function diya(lit) {
    var k = "d" + (++uid), w = D("dy"); w.style.setProperty("--d", "0s");
    w.innerHTML = '<svg viewBox="0 0 120 86"><defs><radialGradient id="' + k + 'g" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#ffd76a" stop-opacity=".95"/><stop offset=".4" stop-color="#ff9a1f" stop-opacity=".45"/><stop offset="1" stop-color="#ff6a1a" stop-opacity="0"/></radialGradient>' +
      '<linearGradient id="' + k + 'b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e0742c"/><stop offset=".5" stop-color="#b24a16"/><stop offset="1" stop-color="#5e2008"/></linearGradient>' +
      '<linearGradient id="' + k + 'f" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#ff5a1a"/><stop offset=".5" stop-color="#ffb300"/><stop offset="1" stop-color="#fff6c8"/></linearGradient></defs>' +
      '<circle class="gl" cx="60" cy="32" r="46" fill="url(#' + k + 'g)"/>' +
      '<path d="M8 44 Q60 36 112 44 Q108 78 60 84 Q12 78 8 44Z" fill="url(#' + k + 'b)"/><path d="M14 48 Q60 42 106 48" fill="none" stroke="#ffc98a" stroke-opacity=".55" stroke-width="2"/>' +
      '<ellipse cx="60" cy="44" rx="50" ry="8" fill="#3a1205"/><ellipse cx="60" cy="43" rx="44" ry="5.5" fill="#ffae2e" fill-opacity=".85"/>' +
      '<path d="M22 60 Q60 70 98 60" fill="none" stroke="#ffd9a8" stroke-opacity=".25" stroke-width="2"/><circle cx="34" cy="62" r="2" fill="#ffd9a8" fill-opacity=".4"/><circle cx="60" cy="68" r="2" fill="#ffd9a8" fill-opacity=".4"/><circle cx="86" cy="62" r="2" fill="#ffd9a8" fill-opacity=".4"/>' +
      '<rect x="58" y="34" width="4" height="9" rx="2" fill="#2a1205"/><path class="fl" d="M60 6 C71 20 72 30 60 37 C48 30 49 20 60 6Z" fill="url(#' + k + 'f)"/><path class="fl" d="M60 20 C65 27 65 32 60 35 C55 32 55 27 60 20Z" fill="#fffbe8"/></svg>';
    return w;
  }
  if (DW) { var row = D("dy-row"); for (var i = 0; i < 7; i++) { var d = diya(); d.style.width = ""; row.appendChild(d); d.style.transform = "translateY(" + (i % 2 ? 0 : -6) + "px)"; } }

  /* ---------- top decorations (desktop) ---------- */
  function topDeco() {
    var x0 = 270, len = innerWidth - 430 - x0; if (len < 260) return;
    var sv = S("svg", { class: "s2-top", width: len, height: 150, viewBox: "0 0 " + len + " 150" }, document.body); sv.style.left = x0 + "px";
    var sag = 16; S("path", { d: "M0,3 Q" + len / 2 + "," + (3 + sag * 2) + " " + len + ",3", fill: "none", stroke: DW ? "#3a7a2a" : "#8a7a4a", "stroke-width": DW ? 2.2 : 1.2 }, sv);
    var n = Math.floor(len / (DW ? 20 : 34)), i;
    for (i = 0; i < n; i++) {
      var t = (i + .5) / n, x = t * len, yy = 3 + sag * 2 * 2 * t * (1 - t);
      if (DW) { var g = S("g", {}, sv); S("circle", { cx: x, cy: yy + 7, r: 8, fill: i % 2 ? "#ff8a00" : "#ffc21a" }, g); S("circle", { cx: x, cy: yy + 7, r: 4.5, fill: i % 2 ? "#ffb300" : "#ff6a1a" }, g); S("circle", { cx: x - 2, cy: yy + 5, r: 1.6, fill: "#fff", "fill-opacity": .5 }, g); }
      else { var c = PAL[i % PAL.length]; var b = S("g", { class: "tw", style: "animation-delay:" + (-r() * 1.6).toFixed(2) + "s" }, sv); S("circle", { cx: x, cy: yy + 6, r: 9, fill: c, "fill-opacity": .22 }, b); S("circle", { cx: x, cy: yy + 6, r: 3.6, fill: c }, b); S("path", { d: "M" + x + "," + (yy + 2) + "v-3", stroke: "#8a7a4a" }, b); }
    }
    if (DW) {
      [[.8, 38, "#ff8a00"], [.955, 62, "#ff3d5a"], [.66, 24, "#ffb300"]].forEach(function (L, j) {
        var x = L[0] * len, h = L[1], sz = 26 - j * 2, yy = 3 + sag * 2 * 2 * L[0] * (1 - L[0]), k = "ln" + (++uid);
        var g = S("g", { class: "sw", style: "animation-delay:" + (-j * 1.3) + "s" }, sv);
        var df = S("defs", {}, g), rg = S("radialGradient", { id: k, cx: .5, cy: .5, r: .6 }, df); S("stop", { offset: 0, "stop-color": "#fff3b0" }, rg); S("stop", { offset: .55, "stop-color": L[2] }, rg); S("stop", { offset: 1, "stop-color": "#7a1a00" }, rg);
        S("path", { d: "M" + x + "," + yy + "V" + (yy + h), stroke: "#caa24a", "stroke-width": 1 }, g);
        var cy = yy + h + sz * 1.3;
        S("ellipse", { cx: x, cy: cy, rx: sz * 1.5, ry: sz * 1.9, fill: L[2], "fill-opacity": .18 }, g);
        S("rect", { x: x - sz * .55, y: cy - sz * 1.3, width: sz * 1.1, height: 5, rx: 2, fill: "#d4a437" }, g);
        S("ellipse", { cx: x, cy: cy, rx: sz * .95, ry: sz * 1.25, fill: "url(#" + k + ")" }, g);
        for (var q = -2; q <= 2; q++) S("path", { d: "M" + x + "," + (cy - sz * 1.25) + " Q" + (x + q * sz * .62) + "," + cy + " " + x + "," + (cy + sz * 1.25), fill: "none", stroke: "#7a2a00", "stroke-opacity": .5, "stroke-width": .9 }, g);
        S("rect", { x: x - sz * .5, y: cy + sz * 1.22, width: sz, height: 5, rx: 2, fill: "#d4a437" }, g);
        S("path", { d: "M" + x + "," + (cy + sz * 1.3 + 5) + "v" + sz * .8 + "M" + (x - 4) + "," + (cy + sz * 1.3 + 5) + "v" + sz * .6 + "M" + (x + 4) + "," + (cy + sz * 1.3 + 5) + "v" + sz * .6, stroke: "#ffc21a", "stroke-width": 1.4 }, g);
      });
    }
  }
  if (!mobile) topDeco();
  if (reduce) return;

  /* ---------- canvases ---------- */
  var cv = document.createElement("canvas"); cv.id = "s2-fx"; document.body.appendChild(cv); var ctx = cv.getContext("2d");
  var cf = document.createElement("canvas"); cf.id = "s2-cf"; document.body.appendChild(cf); var cx = cf.getContext("2d");
  var sx = stars.getContext("2d"), W, H, SD = [];
  function size() {
    W = innerWidth; H = innerHeight;
    [cv, cf, stars].forEach(function (c) { c.width = W * dpr; c.height = H * dpr; }); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); cx.setTransform(dpr, 0, 0, dpr, 0, 0); sx.setTransform(dpr, 0, 0, dpr, 0, 0);
    SD = []; for (var i = 0, n = mobile ? 55 : 110; i < n; i++) SD.push([r() * W, r() * H * (DW ? .85 : .95), .4 + r() * 1.2, r() * TAU, .6 + r() * 1.6]);
  }
  size(); var rt; addEventListener("resize", function () { clearTimeout(rt); rt = setTimeout(size, 150); });
  var flash = document.createElement("canvas"); flash.width = flash.height = 96; (function () { var x = flash.getContext("2d"), g = x.createRadialGradient(48, 48, 0, 48, 48, 48); g.addColorStop(0, "#fff"); g.addColorStop(.25, "rgba(255,230,160,.6)"); g.addColorStop(1, "rgba(255,180,60,0)"); x.fillStyle = g; x.fillRect(0, 0, 96, 96); })();

  /* ---------- fireworks ---------- */
  var rockets = [], sparks = [], flashes = [], pieces = [], GR = .055;
  function launch(tx, ty) {
    var x = tx != null ? tx : W * (.12 + r() * .76), y = ty != null ? ty : H * (.14 + r() * .32);
    rockets.push({ x: tx != null ? tx + (r() - .5) * 60 : x, y: H + 6, tx: x, ty: y, f: 0, n: 46 + (r() * 14 | 0), c: PAL[(r() * PAL.length) | 0] });
    rockets[rockets.length - 1].vx = (x - rockets[rockets.length - 1].x) / rockets[rockets.length - 1].n; rockets[rockets.length - 1].vy = (y - H - 6) / rockets[rockets.length - 1].n;
  }
  function burst(x, y, c1) {
    var type = r() * 4 | 0, c2 = PAL[(r() * PAL.length) | 0], n = mobile ? 46 : 72, i, a, v;
    flashes.push({ x: x, y: y, s: 30, l: 1 });
    if (type === 0) for (i = 0; i < n; i++) { a = r() * TAU; v = 1 + r() * 3.6; sp(x, y, Math.cos(a) * v, Math.sin(a) * v, i % 3 ? c1 : c2, 1, .011, 1); }          // peony
    else if (type === 1) for (i = 0; i < n; i++) { a = i / n * TAU; v = 3.4; sp(x, y, Math.cos(a) * v, Math.sin(a) * v, i % 2 ? c1 : c2, 1, .012, 1); }   // ring
    else if (type === 2) for (i = 0; i < n; i++) { a = r() * TAU; v = .8 + r() * 3; sp(x, y, Math.cos(a) * v, Math.sin(a) * v, DW ? "#ffcf5a" : "#ffe9a0", 1, .006, 1.7); }  // willow: long and drooping
    else { for (i = 0; i < n * .6; i++) { a = r() * TAU; v = 1 + r() * 3.2; sp(x, y, Math.cos(a) * v, Math.sin(a) * v, c1, 1, .012, 1); } for (i = 0; i < 26; i++) { a = i / 26 * TAU; v = 1.5; sp(x, y, Math.cos(a) * v, Math.sin(a) * v, c2, 1, .014, 1); } }   // double
  }
  function sp(x, y, vx, vy, c, l, dl, g) { if (sparks.length < (mobile ? 700 : 1300)) sparks.push({ x: x, y: y, vx: vx, vy: vy, c: c, l: l, dl: dl, g: g }); }

  /* ---------- confetti (New Year) ---------- */
  var CC = ["#ffe08a", "#ffc94a", "#ffffff", "#6aa8ff", "#ff4d8d", "#3dffd0", "#c77dff", "#ff7a1a"];
  function pop(x, y, ang, spread, n, spd) {
    n = mobile ? Math.round(n * .65) : n;
    for (var i = 0; i < n; i++) { var a = ang + (r() - .5) * spread, v = spd * (.35 + r() * .65); pieces.push({ x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, w: 6 + r() * 7, h: 3 + r() * 5, rot: r() * TAU, vr: (r() - .5) * .35, fp: r() * TAU, fs: .1 + r() * .2, c: CC[(r() * CC.length) | 0], st: r() < .2 }); }
  }

  /* ---------- loop ---------- */
  var last = 0, frameN = 0, nextL = 600, run = true, t0 = 0, nextPop = 2500;
  function loop(ts) {
    if (!run) return; if (!t0) t0 = last = ts;
    var dt = Math.min(2.5, (ts - last) / 16.67), t = ts - t0, i, k; last = ts; frameN++;
    // stars
    sx.clearRect(0, 0, W, H); for (i = 0; i < SD.length; i++) { k = SD[i]; sx.globalAlpha = .25 + .75 * Math.abs(Math.sin(k[3] + t * .001 * k[4])); sx.fillStyle = "#fff"; sx.beginPath(); sx.arc(k[0], k[1], k[2], 0, TAU); sx.fill(); } sx.globalAlpha = 1;
    // auto launch
    if (t > nextL) { launch(); if (r() < .35) setTimeout(launch, 220); nextL = t + 1300 + r() * 1300; }
    // fireworks with trails
    ctx.globalCompositeOperation = "destination-out"; ctx.fillStyle = "rgba(0,0,0," + Math.min(.5, .2 * dt) + ")"; ctx.fillRect(0, 0, W, H);
    ctx.globalCompositeOperation = "lighter"; ctx.lineCap = "round";
    for (i = rockets.length - 1; i >= 0; i--) {
      var ro = rockets[i]; ro.x += ro.vx * dt + (r() - .5) * .6; ro.y += ro.vy * dt; ro.f += dt;
      sp(ro.x, ro.y, (r() - .5) * .5, .6 + r() * .8, "#ffd98a", .7, .05, .5);
      ctx.globalAlpha = 1; ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(ro.x, ro.y, 2, 0, TAU); ctx.fill();
      if (ro.f >= ro.n) { burst(ro.tx, ro.ty, ro.c); rockets.splice(i, 1); }
    }
    for (i = sparks.length - 1; i >= 0; i--) {
      var s = sparks[i], px = s.x, py = s.y; s.x += s.vx * dt; s.y += s.vy * dt; s.vx *= Math.pow(.984, dt); s.vy = s.vy * Math.pow(.984, dt) + GR * s.g * dt; s.l -= s.dl * dt;
      if (s.l <= 0) { sparks.splice(i, 1); continue; }
      ctx.globalAlpha = Math.min(1, s.l * 1.6); ctx.strokeStyle = s.c; ctx.lineWidth = 1.8; ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(s.x, s.y); ctx.stroke();
    }
    for (i = flashes.length - 1; i >= 0; i--) { var f = flashes[i]; f.s += 9 * dt; f.l -= .08 * dt; if (f.l <= 0) { flashes.splice(i, 1); continue; } ctx.globalAlpha = f.l * .7; ctx.drawImage(flash, f.x - f.s, f.y - f.s, f.s * 2, f.s * 2); }
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
    // confetti
    cx.clearRect(0, 0, W, H);
    if (!DW) {
      if (t > nextPop) { nextPop = t + 7000 + r() * 3000; var side = r() < .5; pop(side ? 0 : W, H, side ? -1.05 : -2.09, .5, 90, 17); }
      for (i = pieces.length - 1; i >= 0; i--) {
        var p = pieces[i]; p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= Math.pow(.975, dt); p.vy = p.vy * Math.pow(.975, dt) + .085 * dt; p.rot += p.vr * dt; p.fp += p.fs * dt; p.x += Math.sin(p.fp * .7) * .5;
        if (p.y > H + 20) { pieces.splice(i, 1); continue; }
        cx.save(); cx.translate(p.x, p.y); cx.rotate(p.rot); cx.scale(1, Math.cos(p.fp)); cx.fillStyle = p.c; cx.globalAlpha = .95;
        if (p.st) { cx.fillRect(-1.2, -p.w, 2.4, p.w * 2); } else cx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h); cx.restore();
      }
    }
    requestAnimationFrame(loop);
  }
  document.addEventListener("visibilitychange", function () { run = !document.hidden; if (run) { last = performance.now(); requestAnimationFrame(loop); } });
  var lt = 0;
  addEventListener("pointerdown", function (e) {
    if (e.target.closest && e.target.closest("#s2-intro")) return; var now = performance.now(); if (now - lt < 160) return; lt = now;
    launch(e.clientX, e.clientY); if (!DW) pop(e.clientX, e.clientY, -1.57, 6.28, 36, 7);
  }, { passive: true });
  requestAnimationFrame(loop);

  /* ---------- intro ---------- */
  var today = new Date().toDateString(), key = "ax" + id + "_intro", seen = null; try { seen = localStorage.getItem(key); } catch (e) { }
  if (seen !== today || qs.get("intro")) {
    try { localStorage.setItem(key, today); } catch (e) { }
    var ov = D("", "s2-intro"), hi = D("hi", "", ov), brand = document.querySelector(".brand span"), nm = brand ? brand.textContent : "AxionHost";
    if (DW) {
      var h1 = document.createElement("h1"); h1.textContent = "शुभ दीपावली"; hi.appendChild(h1);
      var dr = D("dr", "", hi); for (var q = 0; q < 5; q++) { var dd = diya(); dd.style.setProperty("--d", (.5 + q * .28) + "s"); dr.appendChild(dd); }
      var pp = document.createElement("p"); pp.textContent = "Happy Diwali from " + nm; hi.appendChild(pp);
    } else {
      var now = new Date(), tgt = String(now.getMonth() === 11 ? now.getFullYear() + 1 : now.getFullYear()), prv = String(+tgt - 1), yw = D("ny-year", "", hi);
      for (var z = 0; z < tgt.length; z++) {
        if (tgt[z] === prv[z]) { var sd = document.createElement("span"); sd.className = "dg"; sd.textContent = tgt[z]; yw.appendChild(sd); }
        else { var rl = document.createElement("span"); rl.className = "rl"; rl.innerHTML = "<b><i>" + prv[z] + "</i><i>" + tgt[z] + "</i></b>"; yw.appendChild(rl); }
      }
      var p2 = document.createElement("p"); p2.textContent = "Happy New Year from " + nm; hi.appendChild(p2);
    }
    var sm = document.createElement("small"); sm.textContent = "Tap anywhere to continue"; hi.appendChild(sm);
    var done = false, close = function () { if (done) return; done = true; ov.classList.add("out"); setTimeout(function () { ov.remove(); }, 900); };
    ov.addEventListener("click", function () { launch(W / 2, H * .3); if (!DW) pop(W / 2, H * .7, -1.57, 1.6, 60, 16); close(); });
    [.3, .8, 1.3, 1.8, 2.3, 2.8].forEach(function (s, j) { setTimeout(function () { launch(W * (.15 + (j % 3) * .35 + r() * .1), H * (.15 + r() * .3)); }, s * 1000); });
    if (!DW) { setTimeout(function () { pop(0, H, -1.05, .55, 110, 20); pop(W, H, -2.09, .55, 110, 20); }, 1900); }
    setTimeout(close, qs.get("intro") === "hold" ? 1e9 : 3600);
  }
})();
