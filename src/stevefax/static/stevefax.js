// stevefax: draws a teletext page from /api/page/<n> on a 40 x 24 character screen.
"use strict";
(function () {
  var W = 40, ROWS = 24, LINE = 20, ROTATE_MS = 12000, RELOAD_MS = 60000;
  var screen = document.getElementById("screen"), frame = document.getElementById("frame");
  var storyLink = document.getElementById("story");
  var state = { page: 100, shown: 100, typed: "", data: null, sub: 0, rolling: false };
  var rotateTimer = null, cellW = 12;

  function pad(s, n) { s = String(s); return s.length >= n ? s.slice(0, n) : s + " ".repeat(n - s.length); }

  function span(text, fg, bg, go) {
    var el = document.createElement(go ? "a" : "span");
    el.className = "f" + (fg || "w") + " b" + (bg || "k");
    if (go) { el.dataset.go = go; el.tabIndex = 0; el.setAttribute("role", "link"); }
    el.textContent = text;
    return el;
  }

  function header() {
    var d = new Date(), days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var two = function (n) { return String(n).padStart(2, "0"); };
    var target = state.typed ? pad(state.typed, 3).replace(/ /g, "-") : String(state.page);
    var date = days[d.getDay()] + " " + two(d.getDate()) + " " + months[d.getMonth()];
    var row = document.createElement("div");
    row.className = "row";
    row.append(span(" P" + target + "  ", "w"), span("stevefax " + state.shown + " ", "y"),
               span(pad(date + " ", 11), "w"), span(pad(two(d.getHours()) + ":" + two(d.getMinutes()) + "/" + two(d.getSeconds()), 9), "y"));
    return row;
  }

  function contentRow(r) {
    var row = document.createElement("div");
    row.className = "row" + (r.dh ? " dh" : "");
    var go = r.go || 0;
    r.cells.forEach(function (c) {
      var el = span("", c.fg, c.bg, go);
      if (r.dh) { var i = document.createElement("i"); i.textContent = c.t; el.append(i); } else { el.textContent = c.t; }
      row.append(el);
    });
    return row;
  }

  function fastRow() {
    var row = document.createElement("div");
    row.className = "row";
    var fast = (state.data && state.data.fastext) || [];
    ["r", "g", "y", "c"].forEach(function (col, i) {
      var f = fast[i];
      row.append(f ? span(pad(" " + f[0], 10), col, "k", f[1]) : span(pad("", 10)));
    });
    return row;
  }

  function draw() {
    var rows = [header()], used = 1;
    if (state.data && !state.rolling) {
      var subs = state.data.subpages;
      (subs[state.sub % subs.length] || []).forEach(function (r) {
        if (used + (r.dh ? 2 : 1) <= ROWS - 1) { rows.push(contentRow(r)); used += r.dh ? 2 : 1; }
      });
    } else if (state.error && !state.rolling) {
      rows.push(contentRow({ cells: [{ t: pad(" " + state.error, W), fg: "w", bg: "k" }] })); used++;
    }
    while (used < ROWS - 1) { rows.push(contentRow({ cells: [{ t: pad("", W) }] })); used++; }
    rows.push(fastRow());
    screen.replaceChildren.apply(screen, rows);
  }

  function tick() { screen.firstChild && screen.replaceChild(header(), screen.firstChild); }

  function rotate() {
    clearInterval(rotateTimer);
    if (state.data && state.data.subpages.length > 1) {
      rotateTimer = setInterval(function () { state.sub++; draw(); }, ROTATE_MS);
    }
  }

  // ask for a page; the header's page number rolls while it "searches", as on a real set
  function load(n, step, keepSub) {
    state.page = n; state.typed = ""; state.rolling = !keepSub;
    var started = Date.now(), roll = keepSub ? null : setInterval(function () {
      state.shown = state.shown >= 899 ? 100 : state.shown + 1; tick();
    }, 45);
    fetch("/api/page/" + n + (step ? "?step=" + step : "")).then(function (r) {
      return r.json().then(function (j) { return { ok: r.ok, j: j }; });
    }).then(function (res) {
      setTimeout(function () {
        clearInterval(roll);
        state.rolling = false;
        state.page = state.shown = res.j.page;
        if (res.ok) { state.data = res.j; state.error = ""; if (!keepSub) state.sub = 0; }
        else { state.data = null; state.error = "Page " + res.j.page + " isn't on stevefax. Try 100."; }
        if (history.replaceState) history.replaceState(null, "", "#" + state.page);
        storyLink.hidden = !(state.data && state.data.link);
        if (state.data && state.data.link) storyLink.href = state.data.link;
        draw(); rotate();
      }, keepSub ? 0 : Math.max(0, 500 - (Date.now() - started)));
    }).catch(function () {
      clearInterval(roll); state.rolling = false; state.error = "No signal. Is stevefax running?"; state.data = null; draw();
    });
  }

  function fastext(i) {
    var f = state.data && state.data.fastext && state.data.fastext[i];
    if (f) load(f[1]);
  }

  function key(k) {
    if (/^[0-9]$/.test(k)) {
      if (!state.typed && k === "0") return;
      state.typed += k; tick();
      if (state.typed.length === 3) {
        var n = parseInt(state.typed, 10);
        if (n >= 100 && n <= 899) load(n); else { state.typed = ""; tick(); }
      }
      return true;
    }
    var map = { r: 0, g: 1, y: 2, c: 3, F1: 0, F2: 1, F3: 2, F4: 3 };
    if (k in map) { fastext(map[k]); return true; }
    if (k === "ArrowRight" || k === "PageDown" || k === "+") { load(state.page, 1); return true; }
    if (k === "ArrowLeft" || k === "PageUp" || k === "-") { load(state.page, -1); return true; }
    if ((k === "ArrowDown" || k === "ArrowUp") && state.data && state.data.subpages.length > 1) {
      state.sub += k === "ArrowDown" ? 1 : state.data.subpages.length - 1; draw(); rotate(); return true;
    }
    if (k === "Escape" && state.typed) { state.typed = ""; tick(); return true; }
    return false;
  }

  document.addEventListener("keydown", function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Enter" && e.target.dataset && e.target.dataset.go) { load(+e.target.dataset.go); e.preventDefault(); return; }
    if (key(e.key)) e.preventDefault();
  });
  screen.addEventListener("click", function (e) {
    var a = e.target.closest("[data-go]");
    if (a) load(+a.dataset.go);
  });
  document.querySelectorAll(".pad button[data-key]").forEach(function (b) {
    b.addEventListener("click", function () { key(b.dataset.key); });
  });

  // lay the screen out at its natural size, then scale it into the biggest 4:3 box that fits
  function fit() {
    var probe = document.createElement("span");
    probe.textContent = "M".repeat(W);
    probe.style.cssText = "position:absolute;visibility:hidden;font-size:20px;white-space:pre";
    document.body.append(probe);
    cellW = probe.getBoundingClientRect().width / W || 12;
    probe.remove();
    var padH = document.querySelector(".pad").getBoundingClientRect().height + 28;
    var fw = Math.min(window.innerWidth - 16, (window.innerHeight - padH) * 4 / 3, 1280);
    fw = Math.max(fw, 280);
    var fh = fw * 3 / 4;
    frame.style.setProperty("--fw", fw + "px");
    frame.style.setProperty("--fh", fh + "px");
    screen.style.width = cellW * W + "px";
    screen.style.transform = "scale(" + fw / (cellW * W) + "," + fh / (LINE * ROWS) + ")";
  }

  window.addEventListener("resize", fit);
  // measure only once the teletext font is in: the fallback font is narrower
  (document.fonts ? document.fonts.load('20px "Bedstead"') : Promise.resolve()).then(fit, fit);
  fit();
  var start = parseInt(location.hash.slice(1), 10);
  load(start >= 100 && start <= 899 ? start : 100);
  setInterval(tick, 1000);
  setInterval(function () { if (!state.typed) load(state.page, 0, true); }, RELOAD_MS);
})();
