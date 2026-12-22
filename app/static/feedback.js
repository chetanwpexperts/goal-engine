// The small feedback form: a tab at the side of every page that opens a short dialog.
(function () {
  "use strict";
  function el(tag, attrs, text) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text) n.textContent = text;
    return n;
  }
  var box = el("dialog", { "class": "fb-box", "aria-labelledby": "fb-title" });
  if (!box.showModal) return;
  var form = el("form", { novalidate: "" });
  var rating = "";
  form.append(el("h2", { id: "fb-title" }, "Did Qerycel help you?"));
  var rate = el("div", { "class": "fb-rate", role: "group", "aria-label": "Did it help?" });
  [["yes", "Yes"], ["partly", "Partly"], ["no", "No"]].forEach(function (r) {
    var b = el("button", { type: "button", "aria-pressed": "false" }, r[1]);
    b.addEventListener("click", function () {
      rating = r[0];
      Array.prototype.forEach.call(rate.children, function (x) { x.setAttribute("aria-pressed", String(x === b)); });
    });
    rate.append(b);
  });
  var what = el("textarea", { id: "fb-text", maxlength: "2000" });
  var mail = el("input", { id: "fb-mail", type: "email", maxlength: "190", autocomplete: "email" });
  var trap = el("input", { "class": "fb-hp", name: "website", tabindex: "-1", autocomplete: "off", "aria-hidden": "true" });
  var msg = el("p", { "class": "fb-msg", role: "alert" });
  var acts = el("div", { "class": "fb-acts" });
  var cancel = el("button", { type: "button" }, "Close");
  var send = el("button", { type: "submit", "class": "fb-send" }, "Send");
  acts.append(cancel, send);
  form.append(rate, el("label", { "for": "fb-text" }, "What worked, or what went wrong?"), what,
              el("label", { "for": "fb-mail" }, "Email, only if you want a reply"), mail, trap,
              el("p", { "class": "fb-note" }, "Don't paste passwords or private data."), msg, acts);
  box.append(form);
  var open = el("button", { type: "button", "class": "fb-open", "aria-haspopup": "dialog" }, "Feedback");
  open.addEventListener("click", function () { msg.textContent = ""; box.showModal(); });
  cancel.addEventListener("click", function () { box.close(); });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    msg.textContent = "";
    send.disabled = true;
    fetch("/api/feedback", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rating: rating, message: what.value, email: mail.value, page: location.pathname, website: trap.value }) })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || ""); }); })
      .then(function () {
        var done = el("div");
        var ok = el("button", { type: "button" }, "Close");
        ok.addEventListener("click", function () { box.close(); done.remove(); form.reset(); rating = "";
          Array.prototype.forEach.call(rate.children, function (x) { x.setAttribute("aria-pressed", "false"); });
          form.hidden = false; });
        var row = el("div", { "class": "fb-acts" }); row.append(ok);
        done.append(el("h2", {}, "Thank you, we got it."), row);
        form.hidden = true; box.append(done); ok.focus();
      })
      .catch(function (x) { msg.textContent = x.message || "That didn't go through. Please try again."; })
      .then(function () { send.disabled = false; });
  });
  document.body.append(open, box);
})();
