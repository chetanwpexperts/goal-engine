// The small-screen menu, on every page with a header.
// On narrow screens the site links (and, on the home page, the icon buttons) move into one "Menu" list with words,
// so a visitor never has to guess what an icon does. The menu only re-uses the page's own links and buttons:
// each item opens the same link or presses the same button, so no behaviour is duplicated here.
(function () {
  "use strict";
  var NARROW = "(max-width: 900px)";

  function start() {
    var btn = document.querySelector(".menu-btn");
    var head = document.querySelector("header.bar, header.snav");
    if (!btn || !head) return;

    var panel = document.createElement("div");
    panel.className = "menu-panel";
    panel.id = "menu-panel";
    panel.hidden = true;
    head.appendChild(panel);
    btn.setAttribute("aria-controls", panel.id);
    btn.hidden = false;

    function item(tag, text) {
      var n = document.createElement(tag);
      n.className = "menu-item";
      n.textContent = text;
      return n;
    }

    function fill() {
      panel.textContent = "";
      var links = document.querySelectorAll(".site-links a, .snav-links a");
      var tools = document.querySelectorAll(".tools .tool");
      var group = document.createElement("div");
      group.className = "menu-group";
      links.forEach(function (a) {
        var n = item("a", a.textContent.trim());
        n.href = a.getAttribute("href");
        if (a.getAttribute("aria-current")) n.setAttribute("aria-current", a.getAttribute("aria-current"));
        group.appendChild(n);
      });
      if (group.children.length) panel.appendChild(group);
      if (!tools.length) return;

      var mine = document.createElement("div");
      mine.className = "menu-group";
      tools.forEach(function (t) {
        var name = t.getAttribute("aria-label") || t.title || "";
        var count = t.querySelector(".count:not([hidden])");
        var n;
        if (t.tagName === "A") {
          n = item("a", name);
          n.href = t.getAttribute("href");
        } else {
          n = item("button", name);
          n.type = "button";
          n.addEventListener("click", function () { close(); t.click(); });
        }
        if (count && count.textContent.trim()) {
          var b = document.createElement("span");
          b.className = "menu-count";
          b.textContent = count.textContent.trim();
          n.appendChild(b);
        }
        mine.appendChild(n);
      });
      panel.appendChild(mine);
    }

    function open() {
      fill();
      panel.hidden = false;
      btn.setAttribute("aria-expanded", "true");
      var first = panel.querySelector(".menu-item");
      if (first) first.focus({ preventScroll: true });
    }
    function close() {
      if (panel.hidden) return;
      panel.hidden = true;
      btn.setAttribute("aria-expanded", "false");
    }

    btn.addEventListener("click", function (e) {
      e.stopPropagation();
      if (panel.hidden) open(); else close();
    });
    document.addEventListener("click", function (e) {
      if (!panel.hidden && !panel.contains(e.target) && e.target !== btn) close();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !panel.hidden) { close(); btn.focus(); }
    });
    var mq = window.matchMedia ? window.matchMedia(NARROW) : null;
    if (mq) {
      var onChange = function () { if (!mq.matches) close(); };
      if (mq.addEventListener) mq.addEventListener("change", onChange); else if (mq.addListener) mq.addListener(onChange);
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
