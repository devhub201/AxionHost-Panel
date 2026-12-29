"use strict";
/* AxionHost UX layer: automatic loading state on buttons. When a button is clicked and the page then calls the server,
   that button shows a spinner until the answer arrives, so every action has feedback without touching each handler. */
(() => {
  const D = document;
  let last = null, at = 0;
  D.addEventListener("click", e => {
    const b = e.target.closest && e.target.closest("button.btn,a.btn");
    last = b && !b.hasAttribute("data-close") && !b.disabled && !b.classList.contains("busy") ? b : null; at = performance.now();
  }, true);
  const of = window.fetch;
  window.fetch = function (u, o) {
    const b = last, mine = b && performance.now() - at < 150 && typeof u === "string" && u.indexOf("/api/") === 0;
    if (mine) { last = null; b.classList.add("busy"); b.setAttribute("aria-busy", "true"); }
    const p = of.apply(this, arguments);
    if (mine) { const off = () => { b.classList.remove("busy"); b.removeAttribute("aria-busy"); }; p.then(off, off); setTimeout(off, 25000); }
    return p;
  };
})();
