/* SEM 3 Study Hub — client logic.
   - renders KaTeX math from data-math spans
   - global search over manifest (subjects + units)
   - revision-checklist persistence via localStorage
   - per-subject progress readout */

(function () {
  "use strict";

  // ---------- math rendering ----------
  function renderMath(root) {
    if (!window.katex) return;
    var nodes = (root || document).querySelectorAll("[data-math]");
    nodes.forEach(function (el) {
      if (el.dataset.rendered) return;
      var tex = el.getAttribute("data-math");
      var display = el.classList.contains("math-block");
      try {
        window.katex.render(tex, el, {
          displayMode: display,
          throwOnError: false,
          output: "html",
        });
        el.dataset.rendered = "1";
      } catch (e) {
        el.textContent = tex;
      }
    });
  }

  // ---------- manifest load ----------
  var manifestCache = null;
  function loadManifest(cb) {
    if (manifestCache) return cb(manifestCache);
    fetch("content/manifest.json")
      .then(function (r) { return r.json(); })
      .then(function (m) { manifestCache = m; cb(m); })
      .catch(function () { cb(null); });
  }

  // ---------- search ----------
  function buildSearchIndex(manifest) {
    var idx = [];
    manifest.subjects.forEach(function (s) {
      idx.push({
        type: "subject",
        subject: s.name,
        title: s.name,
        href: s.slug + ".html",
        text: (s.name + " " + s.code + " " + (s.objectives || []).join(" ")).toLowerCase(),
      });
      (s.units || []).forEach(function (u) {
        idx.push({
          type: "unit",
          subject: s.name,
          title: "Unit " + u.num + " — " + u.title,
          href: u.file,
          text: (u.title + " " + (u.topics_html || "").replace(/<[^>]+>/g, " ")).toLowerCase(),
        });
      });
    });
    return idx;
  }

  function snippet(text, q) {
    var i = text.indexOf(q);
    if (i < 0) return text.slice(0, 90);
    var start = Math.max(0, i - 30);
    var seg = text.slice(start, start + 100);
    return (start > 0 ? "…" : "") + seg + "…";
  }

  function highlight(text, q) {
    if (!q) return text;
    var re = new RegExp("(" + q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig");
    return text.replace(re, "<mark>$1</mark>");
  }

  function initSearch() {
    var input = document.getElementById("q");
    var results = document.getElementById("search-results");
    if (!input || !results) return;
    var index = null;

    loadManifest(function (m) {
      if (!m) return;
      index = buildSearchIndex(m);
    });

    function run() {
      var q = input.value.trim().toLowerCase();
      results.innerHTML = "";
      if (!index || q.length < 2) return;
      var hits = index.filter(function (h) { return h.text.indexOf(q) !== -1; }).slice(0, 12);
      if (!hits.length) {
        results.innerHTML = '<p class="check-progress">No matches for “' + escapeHtml(input.value.trim()) + '”.</p>';
        return;
      }
      hits.forEach(function (h) {
        var a = document.createElement("a");
        a.className = "search-hit";
        a.href = h.href;
        a.innerHTML =
          '<span class="hit-subject">' + escapeHtml(h.subject) + "</span>" +
          '<span class="hit-title">' + highlight(escapeHtml(h.title), input.value.trim()) + "</span>" +
          '<span class="hit-snippet">' + escapeHtml(snippet(h.text, q)) + "</span>";
        results.appendChild(a);
      });
    }

    var t;
    input.addEventListener("input", function () {
      clearTimeout(t);
      t = setTimeout(run, 120);
    });
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // ---------- checklist persistence ----------
  var CHECK_KEY = "sem3-checklist-v1";
  function loadChecks() {
    try { return JSON.parse(localStorage.getItem(CHECK_KEY)) || {}; }
    catch (e) { return {}; }
  }
  function saveChecks(state) {
    try { localStorage.setItem(CHECK_KEY, JSON.stringify(state)); }
    catch (e) { /* storage full or unavailable */ }
  }

  function initChecklist() {
    var boxes = document.querySelectorAll("[data-check]");
    if (!boxes.length) return;
    var state = loadChecks();
    var readout = document.getElementById("check-progress");
    var bar = document.getElementById("check-bar-fill");

    function refreshProgress() {
      var total = boxes.length, done = 0;
      boxes.forEach(function (b) { if (b.checked) done++; });
      if (readout) readout.textContent = done + " / " + total + " done";
      if (bar) bar.style.transform = "scaleX(" + (total ? done / total : 0) + ")";
    }

    boxes.forEach(function (b) {
      var key = b.getAttribute("data-check");
      if (state[key]) { b.checked = true; b.closest(".check-item").classList.add("checked"); }
      b.addEventListener("change", function () {
        state[key] = b.checked;
        if (b.checked) b.closest(".check-item").classList.add("checked");
        else b.closest(".check-item").classList.remove("checked");
        saveChecks(state);
        refreshProgress();
      });
    });
    refreshProgress();
  }

  // ---------- boot ----------
  document.addEventListener("DOMContentLoaded", function () {
    renderMath(document);
    initSearch();
    initChecklist();
  });

  window.SEM3 = { renderMath: renderMath, loadManifest: loadManifest };
})();