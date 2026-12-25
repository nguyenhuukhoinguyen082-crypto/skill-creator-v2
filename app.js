/* skill-creator-v2 site: small progressive enhancements. No dependencies. */
(function () {
  "use strict";

  var doc = document;
  var root = doc.documentElement;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- mobile menu ---------- */
  var menu = doc.querySelector(".nav-menu");
  if (menu) {
    var summary = menu.querySelector("summary");
    menu.addEventListener("click", function (e) {
      if (e.target.closest("a")) menu.open = false;
    });
    doc.addEventListener("click", function (e) {
      if (menu.open && !menu.contains(e.target)) menu.open = false;
    });
    doc.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && menu.open) {
        menu.open = false;
        summary.focus();
      }
    });
    window.addEventListener("resize", function () {
      if (window.innerWidth > 920) menu.open = false;
    });
  }

  /* ---------- rubric tabs ---------- */
  var tablist = doc.querySelector('.tabs[role="tablist"]');
  if (tablist) {
    var tabs = Array.prototype.slice.call(tablist.querySelectorAll('[role="tab"]'));

    var select = function (tab, focus) {
      tabs.forEach(function (t) {
        var on = t === tab;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        var panel = doc.getElementById(t.getAttribute("aria-controls"));
        if (!panel) return;
        panel.hidden = !on;
        if (on) {
          panel.classList.remove("is-entering");
          void panel.offsetWidth;
          panel.classList.add("is-entering");
        }
      });
      if (focus) tab.focus();
    };

    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { select(tab, true); });
      tab.addEventListener("keydown", function (e) {
        var next = null;
        if (e.key === "ArrowDown" || e.key === "ArrowRight") next = tabs[(i + 1) % tabs.length];
        else if (e.key === "ArrowUp" || e.key === "ArrowLeft") next = tabs[(i - 1 + tabs.length) % tabs.length];
        else if (e.key === "Home") next = tabs[0];
        else if (e.key === "End") next = tabs[tabs.length - 1];
        if (next) {
          e.preventDefault();
          select(next, true);
        }
      });
    });
  }

  /* ---------- copy buttons ---------- */
  var live = doc.createElement("div");
  live.className = "sr-only";
  live.setAttribute("role", "status");
  live.setAttribute("aria-live", "polite");
  doc.body.appendChild(live);

  var copyText = function (text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var ta = doc.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      doc.body.appendChild(ta);
      ta.select();
      try {
        var ok = doc.execCommand("copy");
        doc.body.removeChild(ta);
        ok ? resolve() : reject(new Error("copy command rejected"));
      } catch (err) {
        doc.body.removeChild(ta);
        reject(err);
      }
    });
  };

  Array.prototype.forEach.call(doc.querySelectorAll(".copy-btn"), function (btn) {
    var code = btn.parentElement.querySelector("code");
    if (!code) return;
    var label = code.textContent.replace(/\s+/g, " ").trim();
    btn.hidden = false;
    btn.setAttribute("aria-label", "Copy command: " + label);
    var timer = 0;

    btn.addEventListener("click", function () {
      copyText(code.textContent.trim()).then(function () {
        btn.textContent = "Copied";
        btn.setAttribute("data-copied", "true");
        live.textContent = "Copied command to clipboard.";
      }).catch(function () {
        btn.textContent = "Press Ctrl+C";
        live.textContent = "Copy failed. Select the command and copy it manually.";
      }).finally(function () {
        window.clearTimeout(timer);
        timer = window.setTimeout(function () {
          btn.textContent = "Copy";
          btn.removeAttribute("data-copied");
          live.textContent = "";
        }, 1800);
      });
    });
  });

  /* ---------- scroll progress in header ---------- */
  var header = doc.querySelector(".site-header");
  var bar = doc.createElement("div");
  bar.className = "scroll-progress";
  bar.setAttribute("aria-hidden", "true");
  if (header) header.appendChild(bar);

  var ticking = false;
  var updateBar = function () {
    ticking = false;
    var max = root.scrollHeight - window.innerHeight;
    var ratio = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
    bar.style.transform = "scaleX(" + ratio.toFixed(4) + ")";
    if (header) header.classList.toggle("is-scrolled", window.scrollY > 8);
  };
  var onScroll = function () {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(updateBar);
    }
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  updateBar();

  /* ---------- scroll reveals (skipped under reduced motion) ---------- */
  if (!reduceMotion && "IntersectionObserver" in window) {
    var targets = doc.querySelectorAll(
      ".section-head, .figures, .pipeline-layout, .rubric-layout, .security-layout," +
      " .evidence-layout, .evals-layout, .inside-layout, .install-layout, .faq-list, .close .action"
    );
    if (targets.length) {
      root.classList.add("motion");
      var bySection = new Map();
      Array.prototype.forEach.call(targets, function (el) {
        el.classList.add("reveal");
        var section = el.closest("section") || doc.body;
        var idx = bySection.get(section) || 0;
        bySection.set(section, idx + 1);
        el.style.setProperty("--reveal-delay", Math.min(idx * 90, 180) + "ms");
      });
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-in");
            io.unobserve(entry.target);
          }
        });
      }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
      Array.prototype.forEach.call(targets, function (el) { io.observe(el); });
    }
  }
})();
