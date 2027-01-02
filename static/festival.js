/* Festival themes for the panel. Picks today's festival (or the admin's forced one),
   recolours the accent, draws a light particle effect, shows a small greeting. */
(function () {
  "use strict";
  // f = [accent1, accent2, accent3]; fx = effect; mo/d = fixed date each year; win = days shown before/after
  var F = {
    newyear:   { n: "New Year", e: "🎆", g: "Happy New Year", s: "Wishing you a fast, stable and happy year ahead.", f: ["#ffe9a8", "#ffc93c", "#ff5d8f"], fx: "fireworks" },
    lohri:     { n: "Lohri", e: "🔥", g: "Happy Lohri", s: "Warm wishes around the bonfire.", f: ["#ffd79a", "#ff9a2e", "#e2531f"], fx: "sparks" },
    sankranti: { n: "Makar Sankranti / Pongal", e: "🪁", g: "Happy Makar Sankranti and Pongal", s: "May the year rise high like a kite.", f: ["#ffe58a", "#ffb02e", "#ff6b3d"], fx: "kites" },
    republic:  { n: "Republic Day", e: "🇮🇳", g: "Happy Republic Day", s: "Jai Hind.", f: ["#ffb066", "#f4f4f4", "#3fbf6f"], fx: "tricolor" },
    shivratri: { n: "Maha Shivratri", e: "🔱", g: "Har Har Mahadev", s: "Happy Maha Shivratri.", f: ["#d9d4ff", "#9b8cff", "#5b6cff"], fx: "stars" },
    eidfitr:   { n: "Eid al-Fitr", e: "🌙", g: "Eid Mubarak", s: "Wishing you joy and peace this Eid.", f: ["#d9fff0", "#5fe3b0", "#e8c66a"], fx: "lanterns" },
    holi:      { n: "Holi", e: "🎨", g: "Happy Holi", s: "May your days be full of colour.", f: ["#ff6fb5", "#ffd23f", "#3fd0ff"], fx: "gulal" },
    goodfriday:{ n: "Good Friday", e: "✝️", g: "Good Friday", s: "A day of reflection and peace.", f: ["#e9e3f5", "#b7a7e0", "#7d6bb3"], fx: "none" },
    easter:    { n: "Easter", e: "🐣", g: "Happy Easter", s: "Wishing you a bright and hopeful day.", f: ["#ffe6f2", "#ffd166", "#8fdcb0"], fx: "petals" },
    baisakhi:  { n: "Baisakhi", e: "🌾", g: "Happy Baisakhi", s: "Vaisakhi di lakh lakh vadhaiyan.", f: ["#fff0a8", "#ffc21a", "#ff8a1f"], fx: "petals" },
    eidadha:   { n: "Eid al-Adha", e: "🕌", g: "Eid al-Adha Mubarak", s: "Wishing you a blessed Eid.", f: ["#d9fff0", "#5fe3b0", "#e8c66a"], fx: "lanterns" },
    independence:{ n: "Independence Day", e: "🇮🇳", g: "Happy Independence Day", s: "Jai Hind.", f: ["#ffb066", "#f4f4f4", "#3fbf6f"], fx: "tricolor" },
    rakhi:     { n: "Raksha Bandhan", e: "🧵", g: "Happy Raksha Bandhan", s: "For the bond that never breaks.", f: ["#ffc2d4", "#ff7a9c", "#ffd166"], fx: "petals" },
    janmashtami:{ n: "Janmashtami", e: "🦚", g: "Happy Janmashtami", s: "Jai Shri Krishna.", f: ["#bfe9ff", "#4fb6ff", "#3fd0a0"], fx: "stars" },
    ganesh:    { n: "Ganesh Chaturthi", e: "🐘", g: "Ganpati Bappa Morya", s: "Happy Ganesh Chaturthi.", f: ["#ffd9a0", "#ff8f2e", "#e0382f"], fx: "petals" },
    onam:      { n: "Onam", e: "🌼", g: "Happy Onam", s: "Onashamsakal.", f: ["#fff3a8", "#ffc21a", "#3fb56f"], fx: "petals" },
    navratri:  { n: "Navratri & Dussehra", e: "🪔", g: "Happy Navratri", s: "Nine nights of devotion, joy and dance.", f: ["#ffb3c6", "#ff5a8a", "#ffc94a"], fx: "petals" },
    diwali:    { n: "Diwali", e: "🪔", g: "Happy Diwali", s: "May light and prosperity fill your year.", f: ["#ffe9a0", "#ffb72e", "#ff6a1a"], fx: "diya" },
    gurpurab:  { n: "Guru Nanak Jayanti", e: "☬", g: "Happy Gurpurab", s: "Waheguru Ji Ka Khalsa, Waheguru Ji Ki Fateh.", f: ["#fff1b0", "#ffc21a", "#3b7cff"], fx: "stars" },
    christmas: { n: "Christmas", e: "🎄", g: "Merry Christmas", s: "Wishing you warmth and joy.", f: ["#ffd6d6", "#ff4d5e", "#3fbf7a"], fx: "snow" }
  };
  // Fixed dates every year: [month, day, daysBefore, daysAfter]
  var FIXED = { newyear: [1, 1, 2, 1], lohri: [1, 13, 0, 0], republic: [1, 26, 1, 0], independence: [8, 15, 1, 0], christmas: [12, 25, 5, 1] };
  // Lunar festivals: year -> id -> [month, day, daysBefore, daysAfter]. Verified for 2027 only.
  var LUNAR = {
    2027: {
      sankranti: [1, 14, 1, 1], shivratri: [3, 6, 1, 0], eidfitr: [3, 10, 1, 1], holi: [3, 22, 1, 1],
      goodfriday: [3, 26, 0, 0], easter: [3, 28, 0, 0], baisakhi: [4, 14, 1, 0], eidadha: [5, 17, 1, 1],
      rakhi: [8, 17, 1, 0], janmashtami: [8, 25, 1, 0], ganesh: [9, 4, 1, 2], onam: [9, 12, 1, 0],
      navratri: [9, 30, 0, 9], diwali: [10, 29, 2, 2], gurpurab: [11, 14, 1, 0]
    }
  };
  var ORDER = ["newyear", "lohri", "sankranti", "republic", "shivratri", "eidfitr", "holi", "goodfriday", "easter", "baisakhi", "eidadha", "independence", "rakhi", "janmashtami", "ganesh", "onam", "navratri", "diwali", "gurpurab", "christmas"];

  function dayNum(y, m, d) { return Math.floor(Date.UTC(y, m - 1, d) / 864e5); }
  function pick(now) {
    var y = now.getFullYear(), t = dayNum(y, now.getMonth() + 1, now.getDate()), best = null, bestDist = 99;
    ORDER.forEach(function (id) {
      var cand = [];
      if (FIXED[id]) { cand.push([y - 1].concat(FIXED[id])); cand.push([y].concat(FIXED[id])); cand.push([y + 1].concat(FIXED[id])); }
      var L = LUNAR[y] && LUNAR[y][id]; if (L) cand.push([y].concat(L));
      cand.forEach(function (c) {
        var ev = dayNum(c[0], c[1], c[2]), dist = Math.abs(t - ev);
        if (t >= ev - c[3] && t <= ev + c[4] && dist < bestDist) { best = id; bestDist = dist; }
      });
    });
    return best;
  }
  function get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function set(k, v) { try { localStorage.setItem(k, v); } catch (e) { } }

  var q = new URLSearchParams(location.search).get("fest");
  var mode = (document.body.getAttribute("data-fest") || "auto").toLowerCase();
  var id = null;
  if (q && F[q]) id = q;                                  // preview link: ?fest=diwali
  else if (get("axfest") === "off" || mode === "off") id = null;
  else if (F[mode]) id = mode;
  else id = pick(new Date());
  if (!id) return;

  var f = F[id], root = document.documentElement;
  root.setAttribute("data-festival", id);
  root.style.setProperty("--f1", f.f[0]); root.style.setProperty("--f2", f.f[1]); root.style.setProperty("--f3", f.f[2]);

  // ---- full-panel scenes (Holi) ----
  if (id === "holi") {
    var l = document.createElement("link"); l.rel = "stylesheet"; l.href = "/static/holi.css?v=5"; document.head.appendChild(l);
    var sc = document.createElement("script"); sc.src = "/static/holi.js?v=6"; document.body.appendChild(sc);
    return;
  }

  if (id === "diwali" || id === "newyear") {
    var l2 = document.createElement("link"); l2.rel = "stylesheet"; l2.href = "/static/scene2.css?v=2"; document.head.appendChild(l2);
    var s2 = document.createElement("script"); s2.src = "/static/scene2.js?v=1"; document.body.appendChild(s2);
    return;
  }

  // ---- greeting ----
  var key = "axfest_seen_" + id + "_" + new Date().getFullYear();
  if (!q && get(key)) { /* already greeted */ } else {
    var bar = document.createElement("div"); bar.className = "fest-bar"; bar.setAttribute("role", "status");
    bar.innerHTML = '<div class="fi"></div><div><b></b><span></span></div><button type="button">Hide</button><button type="button" title="Turn festival themes off for me">Turn off</button>';
    bar.firstChild.textContent = f.e; bar.querySelector("b").textContent = f.g + " from " + (document.querySelector(".brand span") ? document.querySelector(".brand span").textContent : "us");
    bar.querySelector("span").textContent = f.s;
    var bs = bar.querySelectorAll("button");
    bs[0].onclick = function () { set(key, "1"); bar.remove(); };
    bs[1].onclick = function () { set("axfest", "off"); bar.remove(); root.removeAttribute("data-festival"); var c = document.getElementById("fest-fx"); if (c) c.remove(); };
    document.body.appendChild(bar);
    if (!q) setTimeout(function () { if (bar.parentNode) { set(key, "1"); bar.style.transition = "opacity .5s"; bar.style.opacity = 0; setTimeout(function () { bar.remove(); }, 600); } }, 12000);
  }

  // ---- particles ----
  if (f.fx === "none" || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  var cv = document.createElement("canvas"); cv.id = "fest-fx"; document.body.appendChild(cv);
  var ctx = cv.getContext("2d"), W = 0, H = 0, dpr = Math.min(window.devicePixelRatio || 1, 2), P = [], running = true;
  function size() { W = innerWidth; H = innerHeight; cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); }
  size(); addEventListener("resize", size);
  var r = Math.random, N = W < 700 ? 26 : 50, fx = f.fx, C = f.f;
  var GULAL = ["#ff2d95", "#ffd23f", "#2ee6a6", "#3fa9ff", "#a855f7", "#ff6a1a"], TRI = ["#ff9933", "#ffffff", "#138808", "#1a3c9c"];
  function mk(first) {
    var p = { x: r() * W, y: first ? r() * H : -20, vx: (r() - .5) * .6, vy: .5 + r() * 1.1, s: 2 + r() * 4, a: r() * 6.28, va: (r() - .5) * .06, c: C[(r() * C.length) | 0], life: 1, t: 0 };
    if (fx === "snow") { p.s = 1.5 + r() * 3; p.c = "#fff"; p.vy = .4 + r() * .9; }
    else if (fx === "gulal") { p.c = GULAL[(r() * GULAL.length) | 0]; p.s = 3 + r() * 6; p.vy = .4 + r() * 1; }
    else if (fx === "tricolor") { p.c = TRI[(r() * TRI.length) | 0]; p.s = 3 + r() * 3; p.vy = .8 + r() * 1.2; }
    else if (fx === "sparks" || fx === "diya") { p.y = first ? r() * H : H + 10; p.vy = -(.5 + r() * 1.2); p.s = 1 + r() * 2.5; p.vx = (r() - .5) * .8; p.c = r() < .5 ? C[0] : C[1]; }
    else if (fx === "stars") { p.y = r() * H; p.vy = 0; p.vx = 0; p.s = .8 + r() * 1.8; p.a = r() * 6.28; p.va = .02 + r() * .03; p.c = "#fff"; }
    else if (fx === "lanterns") { p.y = first ? r() * H : H + 20; p.vy = -(.25 + r() * .5); p.s = 6 + r() * 8; p.vx = Math.sin(r() * 6) * .2; p.c = r() < .5 ? C[1] : C[2]; }
    else if (fx === "kites") { p.y = first ? r() * H : H + 20; p.vy = -(.3 + r() * .6); p.vx = .3 + r() * .6; p.s = 10 + r() * 8; p.c = [C[0], C[1], C[2], "#4fb6ff"][(r() * 4) | 0]; }
    else if (fx === "petals") { p.s = 4 + r() * 5; p.vy = .5 + r() * .8; }
    else if (fx === "fireworks") { return null; }
    return p;
  }
  for (var i = 0; i < N && fx !== "fireworks"; i++) P.push(mk(true));
  var shells = [], last = 0;
  function burst() {
    var x = W * (.15 + r() * .7), y = H * (.12 + r() * .35), n = 34 + (r() * 20 | 0), col = C[(r() * C.length) | 0], arr = [];
    for (var i = 0; i < n; i++) { var a = i / n * 6.28, v = 1.4 + r() * 2; arr.push({ x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, l: 1 }); }
    shells.push({ p: arr, c: col });
  }
  function draw(ts) {
    if (!running) return;
    ctx.clearRect(0, 0, W, H);
    if (fx === "fireworks") {
      if (ts - last > 1700) { burst(); last = ts; }
      shells = shells.filter(function (s) { return s.p.some(function (q) { return q.l > 0; }); });
      shells.forEach(function (s) { s.p.forEach(function (q) { if (q.l <= 0) return; q.x += q.vx; q.y += q.vy; q.vy += .035; q.vx *= .985; q.l -= .014; ctx.globalAlpha = Math.max(q.l, 0); ctx.fillStyle = s.c; ctx.beginPath(); ctx.arc(q.x, q.y, 2, 0, 6.28); ctx.fill(); }); });
      ctx.globalAlpha = 1;
    } else {
      P.forEach(function (p, i) {
        p.x += p.vx + Math.sin(p.a) * .3; p.y += p.vy; p.a += p.va;
        if (fx === "stars") { ctx.globalAlpha = .25 + .75 * Math.abs(Math.sin(p.a)); ctx.fillStyle = p.c; ctx.beginPath(); ctx.arc(p.x, p.y, p.s, 0, 6.28); ctx.fill(); ctx.globalAlpha = 1; return; }
        ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.a); ctx.fillStyle = p.c;
        if (fx === "snow") { ctx.globalAlpha = .8; ctx.beginPath(); ctx.arc(0, 0, p.s, 0, 6.28); ctx.fill(); }
        else if (fx === "gulal") { ctx.globalAlpha = .55; ctx.beginPath(); ctx.arc(0, 0, p.s, 0, 6.28); ctx.fill(); }
        else if (fx === "sparks" || fx === "diya") { ctx.globalAlpha = .85; ctx.shadowColor = p.c; ctx.shadowBlur = 8; ctx.beginPath(); ctx.arc(0, 0, p.s, 0, 6.28); ctx.fill(); }
        else if (fx === "lanterns") { ctx.globalAlpha = .75; ctx.shadowColor = p.c; ctx.shadowBlur = 14; ctx.beginPath(); ctx.ellipse(0, 0, p.s * .7, p.s, 0, 0, 6.28); ctx.fill(); }
        else if (fx === "kites") { ctx.globalAlpha = .85; ctx.rotate(-.5 - p.a); ctx.beginPath(); ctx.moveTo(0, -p.s); ctx.lineTo(p.s * .7, 0); ctx.lineTo(0, p.s * 1.2); ctx.lineTo(-p.s * .7, 0); ctx.closePath(); ctx.fill(); }
        else if (fx === "petals") { ctx.globalAlpha = .8; ctx.beginPath(); ctx.ellipse(0, 0, p.s, p.s * .5, 0, 0, 6.28); ctx.fill(); }
        else { ctx.globalAlpha = .9; ctx.fillRect(-p.s / 2, -p.s / 3, p.s, p.s * .6); }
        ctx.restore();
        if (p.y > H + 30 || p.y < -40 || p.x > W + 40 || p.x < -40) P[i] = mk(false) || p;
      });
    }
    requestAnimationFrame(draw);
  }
  document.addEventListener("visibilitychange", function () { running = !document.hidden; if (running) requestAnimationFrame(draw); });
  requestAnimationFrame(draw);
})();
