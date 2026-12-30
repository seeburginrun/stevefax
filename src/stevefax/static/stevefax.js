// stevefax: draws a teletext page from /api/page/<n> on a 40 x 24 character screen.
"use strict";
(function () {
  var W = 40, ROWS = 24, LINE = 20, ROTATE_MS = 12000, RELOAD_MS = 30000, FLASH_MS = 5000, TV_PAGE_MS = 10000, TV_SUB_MS = 8000;
  var screen = document.getElementById("screen"), frame = document.getElementById("frame");
  var storyLink = document.getElementById("story");
  var state = { page: 100, shown: 100, typed: "", data: null, sub: 0, rolling: false };
  var rotateTimer = null, cellW = 12;
  var tv = { on: false, timer: null, list: [], at: 0 };
  var tvButton = document.getElementById("tv"), musicButton = document.getElementById("music");
  var aspectButton = document.getElementById("aspect"), crtButton = document.getElementById("crt");
  var styleButton = document.getElementById("style");
  var holdButton = document.getElementById("hold"), revealButton = document.getElementById("reveal"), sleepButton = document.getElementById("sleep");
  var view = { fill: false, crt: false };
  var COLOURS = ["r", "g", "y", "c"], NAMES = ["RED", "GREEN", "YELLOW", "CYAN"];

  // ---------------------------------------------------------------- Fastext Quiz (page 700)
  function wrap(s, width) {
    var lines = [], line = "";
    String(s).split(/\s+/).forEach(function (w) {
      if (!w) return;
      if ((line + " " + w).trim().length > width) { if (line) lines.push(line); line = w.slice(0, width); }
      else line = (line + " " + w).trim();
    });
    if (line) lines.push(line);
    return lines;
  }
  function trow(s, fg, bg, extra) {
    var r = { cells: [{ t: pad(s, W), fg: fg || "w", bg: bg || "k" }] };
    for (var k in extra || {}) r[k] = extra[k];
    return r;
  }
  function band(title) {
    var q = state.quiz, right = q && q.qs ? " " + Math.min(q.i + 1, q.qs.length) + "/" + q.qs.length + " " : " ";
    return { dh: true, cells: [{ t: pad(" " + title.toUpperCase(), W - right.length), fg: "y", bg: "b" }, { t: right, fg: "w", bg: "b" }] };
  }

  // ---------------------------------------------------------------- newsflash (POST /api/flash)
  var flashGone = "";  // the id of the flash closed on this screen
  function flashRows() {
    var f = state.flash, rows = [{ dh: true, blink: true, cells: [{ t: pad(" " + f.title.toUpperCase(), W), fg: "y", bg: "r" }] }, trow("")];
    wrap(f.text, W - 2).slice(0, 7).forEach(function (l) {
      rows.push({ dh: true, cells: [{ t: pad(" " + l, W), fg: "w", bg: "k" }] });
    });
    return rows.concat([trow(""), trow(" Tap or press any key to close", "c")]);
  }
  function checkFlash() {
    fetch("/api/flash").then(function (r) { return r.json(); }).then(function (f) {
      var want = f.id && f.id !== flashGone ? f : null;
      if ((want && want.id) !== (state.flash && state.flash.id)) { state.flash = want; draw(); }
    }).catch(function () {});
  }
  function closeFlash() {
    if (!state.flash) return false;
    flashGone = state.flash.id; state.flash = null; draw(); return true;
  }

  function quizRows() {
    var q = state.quiz, rows = [band("Fastext Quiz"), trow("")];
    if (q.phase === "loading") return rows.concat([trow(" Shuffling the questions...", "c")]);
    if (q.phase === "end") {
      var n = q.qs.length, s = q.score;
      var verdict = s === n ? "A perfect score!" : s >= n * 0.7 ? "Brilliant!" : s >= n * 0.4 ? "Not bad at all." : "Better luck next time.";
      return rows.concat([trow(" FINAL SCORE", "y"), trow(""),
        { dh: true, cells: [{ t: pad("   " + s + " out of " + n, W), fg: "w", bg: "k" }] }, trow(""),
        trow(" " + verdict, "g"), trow(""), trow(" RED to play again", "r", "k", { fast: 0 }), trow(" CYAN for the index", "c", "k", { fast: 3 })]);
    }
    var item = q.qs[q.i];
    rows.push(trow(" " + (item.category || "General knowledge"), "c"));
    wrap(item.q, W - 2).slice(0, 4).forEach(function (l) { rows.push(trow(" " + l, "w")); });
    rows.push(trow(""));
    item.answers.forEach(function (a, i) {
      var lines = wrap(a, W - 10).slice(0, 2);
      var fg = COLOURS[i], bg = "k";
      if (q.phase === "shown" && i === item.right) { fg = "k"; bg = "g"; }
      else if (q.phase === "shown" && i === q.picked) { fg = "k"; bg = "r"; }
      rows.push({ fast: i, cells: [{ t: pad(" " + NAMES[i], 8), fg: fg, bg: bg }, { t: pad(" " + lines[0], W - 8), fg: fg, bg: bg }] });
      if (lines[1]) rows.push({ fast: i, cells: [{ t: pad("", 8), fg: fg, bg: bg }, { t: pad(" " + lines[1], W - 8), fg: fg, bg: bg }] });
    });
    rows.push(trow(""));
    if (q.phase === "shown") {
      var ok = q.picked === item.right;
      rows.push(trow(ok ? " CORRECT!" : " WRONG! It was " + NAMES[item.right].toLowerCase() + ".", ok ? "g" : "r"));
    }
    rows.push(trow(" Score: " + q.score + "   Press any colour to go on", "y"));
    return rows;
  }

  function quizStart() {
    state.quiz = { phase: "loading" }; draw();
    fetch("/api/quiz").then(function (r) { return r.json(); }).then(function (j) {
      state.quiz = { phase: "ask", qs: j.questions, i: 0, score: 0, picked: -1 }; draw();
    }).catch(function () { state.quiz = null; state.error = "The quiz couldn't load. Try again in a moment."; draw(); });
  }

  // a coloured key while page 700 is up: start, answer, go on, or (at the end) again / index
  function quizKey(i) {
    var q = state.quiz;
    if (!q || q.phase === "intro") { if (i === 0) quizStart(); else fastext(i); return; }
    if (q.phase === "loading") return;
    if (q.phase === "ask") {
      q.picked = i; if (i === q.qs[q.i].right) q.score++;
      q.phase = "shown"; draw(); return;
    }
    if (q.phase === "shown") {
      q.i++; q.phase = q.i >= q.qs.length ? "end" : "ask"; q.picked = -1; draw(); return;
    }
    if (q.phase === "end") { if (i === 0) quizStart(); else if (i === 3) load(100); }
  }

  // Hold: the page stays as it is, with no new subpage and no fresh copy, until Hold again or another page
  function setHold(on) {
    state.hold = on; holdButton.setAttribute("aria-pressed", String(on));
    tick(); rotate();
  }
  // Reveal: shows the rows a page keeps hidden (r.hide), such as the answers on the jokes page
  function setReveal(on) {
    state.reveal = on; revealButton.setAttribute("aria-pressed", String(on)); draw();
  }

  // Sleep: powers the screen off after a while. Each press asks for longer, then turns it off again
  var SLEEPS = [0, 15, 30, 60, 90], sleep = { at: 0, minutes: 0 };
  function setSleep(minutes) {
    sleep.minutes = minutes; sleep.at = minutes ? Date.now() + minutes * 60000 : 0;
    sleepButton.setAttribute("aria-pressed", String(!!minutes)); showSleep();
  }
  function showSleep() {
    var left = Math.max(1, Math.ceil((sleep.at - Date.now()) / 60000)), label = sleep.at ? "Sleep " + left + "m" : "Sleep off";
    if (sleepButton.textContent !== label) sleepButton.textContent = label;
  }
  // The alarm clock, set for this screen on /settings: powers it on and starts the music. It has 5 minutes
  // to go off in, because browsers slow the timers of a tab nobody can see
  var alarm = { at: "", days: "", rung: "" };
  function minuteOf(d) { return d.getHours() * 60 + d.getMinutes(); }
  function setAlarm(at, days) {
    if (at === alarm.at && days === alarm.days) return;
    alarm.at = at; alarm.days = days; alarm.rung = "";
    var now = new Date(), p = at.split(":");
    if (at && minuteOf(now) >= +p[0] * 60 + +p[1]) alarm.rung = now.toDateString();  // it's past that time today
  }
  function checkAlarm(now) {
    if (!alarm.at || alarm.rung === now.toDateString()) return;
    var p = alarm.at.split(":"), late = minuteOf(now) - (+p[0] * 60 + +p[1]), weekend = now.getDay() % 6 === 0;
    if (late < 0 || late >= 5 || (alarm.days === "weekdays" && weekend) || (alarm.days === "weekends" && !weekend)) return;
    alarm.rung = now.toDateString();
    setPower(true); setMusic(true);
  }
  function clocks() {
    tick();
    if (sleep.at) { showSleep(); if (Date.now() >= sleep.at) { setSleep(0); setPower(false); } }
    checkAlarm(new Date());
  }

  function remember(name, value) { try { localStorage.setItem("stevefax-" + name, value); } catch (e) { /* private mode */ } }
  function recall(name) { try { return localStorage.getItem("stevefax-" + name); } catch (e) { return null; } }

  // 4:3 is the screen as broadcast; Fill stretches it over the whole window, as a widescreen set does
  function setAspect(fill) {
    view.fill = fill;
    aspectButton.setAttribute("aria-pressed", String(fill));
    aspectButton.textContent = fill ? "Fill" : "4:3";
    remember("aspect", fill ? "fill" : "4:3");
    fit();
  }

  function setCrt(on) {
    view.crt = on;
    document.body.classList.toggle("crt", on);
    crtButton.setAttribute("aria-pressed", String(on));
    crtButton.textContent = on ? "CRT on" : "CRT off";
    remember("crt", on ? "on" : "off");
  }

  function pad(s, n) { s = String(s); return s.length >= n ? s.slice(0, n) : s + " ".repeat(n - s.length); }

  function span(text, fg, bg, go) {
    var el = document.createElement(go ? "a" : "span");
    el.className = "f" + (fg || "w") + " b" + (bg || "k");
    if (go) { el.dataset.go = go; el.tabIndex = 0; el.setAttribute("role", "link"); }
    el.textContent = text;
    return el;
  }

  var brand = document.title;  // the name set on /settings: the server puts it in the title
  function header() {
    var d = new Date(), days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var two = function (n) { return String(n).padStart(2, "0"); };
    var target = state.typed ? pad(state.typed, 3).replace(/ /g, "-") : String(state.page);
    var date = days[d.getDay()] + " " + two(d.getDate()) + " " + months[d.getMonth()];
    var row = document.createElement("div");
    row.className = "row";
    row.append(state.hold && !state.typed ? span(" HOLD  ", "g") : span(" P" + target + "  ", "w"), span(pad(brand, 8) + " " + state.shown + " ", "y"),
               span(pad(date + " ", 11), "w"), span(pad(two(d.getHours()) + ":" + two(d.getMinutes()) + "/" + two(d.getSeconds()), 9), "y"));
    return row;
  }

  function contentRow(r) {
    var row = document.createElement("div");
    row.className = "row" + (r.dh ? " dh" : "") + (r.blink ? " blink" : "");
    var go = r.go || 0;
    var hidden = r.hide && !state.reveal;
    if (hidden) row.dataset.reveal = "1";  // tap it to reveal, for screens with no remote
    r.cells.forEach(function (c) {
      var el = span("", c.fg, c.bg, go);
      if (hidden) { el.textContent = pad("", c.t.length); row.append(el); return; }
      if (r.fast !== undefined) { el.dataset.fast = r.fast; el.style.cursor = "pointer"; }
      if (r.dh) { var i = document.createElement("i"); i.textContent = c.t; el.append(i); } else { el.textContent = c.t; }
      row.append(el);
    });
    return row;
  }

  function fastRow() {
    var row = document.createElement("div");
    row.className = "row";
    var fast = (state.data && state.data.fastext) || [];
    var q = state.quiz && state.quiz.phase !== "intro" ? state.quiz : null;
    ["r", "g", "y", "c"].forEach(function (col, i) {
      var f = fast[i];
      if (q) {
        var label = q.phase === "ask" ? NAMES[i] : q.phase === "end" ? ["Again", "", "", "Index"][i] : "Next";
        var el = span(pad(" " + label, 10), col, "k");
        el.dataset.fast = i; el.style.cursor = "pointer"; row.append(el);
      } else row.append(f ? span(pad(" " + f[0], 10), col, "k", f[1]) : span(pad("", 10)));
    });
    return row;
  }

  function draw() {
    var rows = [header()], used = 1;
    if (state.data && !state.rolling) {
      var subs = state.data.subpages;
      var content = state.flash ? flashRows() : state.quiz && state.quiz.phase !== "intro" ? quizRows() : subs[state.sub % subs.length] || [];
      content.forEach(function (r) {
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
    if (state.data && state.data.subpages.length > 1 && !state.hold) {
      rotateTimer = setInterval(function () { state.sub++; setReveal(false); }, tv.on ? TV_SUB_MS : ROTATE_MS);
    }
    if (tv.on) {
      clearTimeout(tv.timer);
      var subs = state.data ? state.data.subpages.length : 1;
      tv.timer = setTimeout(tvNext, Math.max(TV_PAGE_MS, subs * TV_SUB_MS));
    }
  }

  // TV mode: every page in turn, as the services ran overnight; any key or click leaves it
  function tvNext() {
    if (!tv.on) return;
    if (!tv.list.length || tv.at >= tv.list.length) {
      fetch("/api/tour").then(function (r) { return r.json(); }).then(function (list) {
        tv.list = list; tv.at = 0; if (tv.on && list.length) load(tv.list[tv.at++]);
      }).catch(function () { tv.timer = setTimeout(tvNext, TV_PAGE_MS); });
      return;
    }
    load(tv.list[tv.at++]);
  }

  function setTv(want) {
    tv.on = want;
    document.body.classList.toggle("tv", want);
    tvButton.setAttribute("aria-pressed", String(want));
    clearTimeout(tv.timer);
    if (want) {
      tv.list = []; tv.at = 0;
      if (document.documentElement.requestFullscreen && !document.fullscreenElement) {
        document.documentElement.requestFullscreen().catch(function () {});
      }
      tvNext();
    } else {
      if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen().catch(function () {});
      rotate();
    }
    setTimeout(fit, 300);
  }

  function setMusic(want) {
    if (!window.SteveMusic) return;
    if (want) window.SteveMusic.start(); else window.SteveMusic.stop();
    var playing = window.SteveMusic.isOn();
    musicButton.setAttribute("aria-pressed", String(playing));
    musicButton.textContent = playing ? "Music on" : "Music off";
    remember("music", playing ? "on" : "off");
  }

  // the music's style: jazz, bossa, synth, ambient or chip; s (or the button) moves to the next
  function setStyle(name) {
    if (!window.SteveMusic) return;
    name = window.SteveMusic.style(name);
    styleButton.textContent = name.charAt(0).toUpperCase() + name.slice(1);
    remember("style", name);
  }

  // ask for a page; the header's page number rolls while it "searches", as on a real set
  function load(n, step, keepSub) {
    state.page = n; state.typed = ""; state.rolling = !keepSub;
    if (!keepSub) { if (state.hold) setHold(false); state.reveal = false; }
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
        if (res.ok) {
          if (!keepSub || !res.j.quiz) state.quiz = res.j.quiz ? { phase: "intro" } : null;
          state.data = res.j; state.error = ""; if (!keepSub) state.sub = 0;
        }
        else { state.data = null; state.error = "Page " + res.j.page + " isn't on " + brand + ". Try 100."; }
        if (history.replaceState) history.replaceState(null, "", "#" + state.page);
        storyLink.hidden = !(state.data && state.data.link);
        if (state.data && state.data.link) storyLink.href = state.data.link;
        revealButton.disabled = !(state.data && state.data.reveal);
        revealButton.setAttribute("aria-pressed", String(!!state.reveal));
        draw(); rotate();
      }, keepSub ? 0 : Math.max(0, 500 - (Date.now() - started)));
    }).catch(function () {
      clearInterval(roll); state.rolling = false; state.error = "No signal. Is " + brand + " running?"; state.data = null; draw();
    });
  }

  function fastext(i) {
    var f = state.data && state.data.fastext && state.data.fastext[i];
    if (f) load(f[1]);
  }

  // power: off collapses the picture as an old set did (see stevefax.css) and stops the music
  // and TV mode; Power or a number key turns it back on, as from standby
  var powered = true, musicWasOn = false, powerButton = document.getElementById("power");
  function setPower(on) {
    if (on === powered) return;
    powered = on;
    powerButton.setAttribute("aria-pressed", String(on));
    document.body.classList.remove("powering-on");
    document.body.classList.toggle("off", !on);
    if (!on) {
      if (tv.on) setTv(false);
      musicWasOn = !!window.SteveMusic && window.SteveMusic.isOn();
      if (musicWasOn) { window.SteveMusic.stop(); musicButton.textContent = "Music off"; musicButton.setAttribute("aria-pressed", "false"); }
      return;
    }
    void frame.offsetWidth;  // restart the animation
    document.body.classList.add("powering-on");
    setTimeout(function () { document.body.classList.remove("powering-on"); }, 750);
    if (musicWasOn) setMusic(true);
    load(state.page, 0, true);
  }

  function key(k) {
    if (k === "o") { setPower(!powered); return true; }
    if (!powered) {
      if (/^[0-9]$/.test(k)) { setPower(true); return true; }
      return false;
    }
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
    if (k in map) { if (state.data && state.data.quiz) quizKey(map[k]); else fastext(map[k]); return true; }
    if (k === "ArrowRight" || k === "PageDown" || k === "+") { load(state.page, 1); return true; }
    if (k === "ArrowLeft" || k === "PageUp" || k === "-") { load(state.page, -1); return true; }
    if ((k === "ArrowDown" || k === "ArrowUp") && state.data && state.data.subpages.length > 1) {
      state.sub += k === "ArrowDown" ? 1 : state.data.subpages.length - 1; setReveal(false); rotate(); return true;
    }
    if (k === "Escape" && state.typed) { state.typed = ""; tick(); return true; }
    if (k === "h") { setHold(!state.hold); return true; }
    if (k === "v") { if (state.data && state.data.reveal) setReveal(!state.reveal); return true; }
    if (k === "z") { setSleep(SLEEPS[(SLEEPS.indexOf(sleep.minutes) + 1) % SLEEPS.length]); return true; }
    if (k === "t") { setTv(!tv.on); return true; }
    if (k === "a") { setAspect(!view.fill); return true; }
    if (k === "x") { setCrt(!view.crt); return true; }
    if (k === "m") { setMusic(!window.SteveMusic.isOn()); return true; }
    if (k === "p") { setPopout(!popWin); return true; }
    if (k === "s" && window.SteveMusic) {
      var all = window.SteveMusic.styles();
      setStyle(all[(all.indexOf(window.SteveMusic.style()) + 1) % all.length]); return true;
    }
    return false;
  }

  function onKey(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (closeFlash()) { e.preventDefault(); return; }
    if (tv.on && e.key !== "m") { setTv(false); e.preventDefault(); return; }
    if (e.key === "Enter" && e.target.dataset && e.target.dataset.go) { load(+e.target.dataset.go); e.preventDefault(); return; }
    if (key(e.key)) e.preventDefault();
  }
  document.addEventListener("keydown", onKey);

  // pop the remote out into its own small window. The remote itself moves there, so its buttons
  // keep working; closing the window brings it back under the screen.
  var popButton = document.getElementById("popout"), popWin = null;
  function openRemoteWindow() {
    // floating above everything: Document Picture-in-Picture, Edge and Chrome on HTTPS only
    if (window.documentPictureInPicture) return window.documentPictureInPicture.requestWindow({ width: 360, height: 560 });
    // otherwise a normal pop-up window (one left over from before a reload is reused and emptied)
    var w = window.open("", "stevefax-remote", "popup,width=360,height=560");
    if (!w) return Promise.reject(new Error("the browser blocked the pop-up window"));
    w.document.head.replaceChildren(); w.document.body.replaceChildren();
    return Promise.resolve(w);
  }
  function setPopout(want) {
    if (!want) { if (popWin) popWin.close(); return; }
    if (popWin) return;
    var pad = document.querySelector(".pad"), home = pad.parentNode;
    openRemoteWindow().then(function (w) {
      popWin = w;
      document.querySelectorAll('link[rel="stylesheet"]').forEach(function (l) {
        var c = w.document.createElement("link"); c.rel = "stylesheet"; c.href = l.href; w.document.head.append(c);
      });
      w.document.title = brand + " remote";
      w.document.body.className = "popped-remote";
      w.document.body.append(pad);
      w.document.addEventListener("keydown", onKey);
      popButton.setAttribute("aria-pressed", "true"); popButton.textContent = "Pop in";
      fit();
      w.addEventListener("pagehide", function () {
        home.append(pad); popWin = null;
        popButton.setAttribute("aria-pressed", "false"); popButton.textContent = "Pop out";
        fit();
      });
    }).catch(function (e) {
      // the browser refused: no click or key press just before, or pop-ups blocked
      console.warn("stevefax: pop-out refused:", e && e.message);
    });
  }
  // a normal window would outlive this page and hold a dead remote: close it with the page
  window.addEventListener("pagehide", function () { if (popWin) popWin.close(); });
  document.addEventListener("click", function (e) {
    if (closeFlash()) { e.stopPropagation(); e.preventDefault(); return; }
    if (tv.on) { setTv(false); e.stopPropagation(); }
  }, true);
  screen.addEventListener("click", function (e) {
    var f = e.target.closest("[data-fast]");
    if (f && state.data && state.data.quiz) { quizKey(+f.dataset.fast); return; }
    var a = e.target.closest("[data-go]");
    if (a) load(+a.dataset.go);
    else if (e.target.closest("[data-reveal]")) setReveal(true);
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
    var kiosk = document.body.classList.contains("kiosk");
    var padEl = document.querySelector("main .pad");  // gone while popped out
    // the remote stands beside the screen on wide windows, under it otherwise
    var beside = !!padEl && getComputedStyle(padEl.parentNode).flexDirection === "row";
    var padBox = padEl ? padEl.getBoundingClientRect() : null;
    var padH = kiosk ? 0 : !padEl || beside ? 16 : padBox.height + 28;
    var edge = kiosk ? 0 : 16 + (beside ? padBox.width + 32 : 0);
    var fw, fh;
    if (view.fill) {
      fw = Math.max(window.innerWidth - edge, 280);
      fh = Math.max(window.innerHeight - padH, 210);
    } else {
      fw = Math.max(Math.min(window.innerWidth - edge, (window.innerHeight - padH) * 4 / 3), 280);
      fh = fw * 3 / 4;
    }
    frame.style.setProperty("--fw", fw + "px");
    frame.style.setProperty("--fh", fh + "px");
    screen.style.width = cellW * W + "px";
    screen.style.transform = "scale(" + fw / (cellW * W) + "," + fh / (LINE * ROWS) + ")";
  }

  // which buttons this screen shows, as set for it on /settings (?screen=name; ?kiosk=1 starts
  // a new screen with none); with none it fills the display (kiosk mode)
  var here = new URLSearchParams(location.search), kioskWanted = here.get("kiosk") === "1";
  var screenName = here.get("screen") || "default", shows = "", fixed = {};
  // settings fixed on /settings: applied when they first arrive or change, so the screen's own
  // buttons still work in between
  var FIX = {
    crt: function (v) { setCrt(v === "on"); }, shape: function (v) { setAspect(v === "fill"); },
    tv: function (v) { setTv(v === "on"); }, music: function (v) { setMusic(v === "on"); },
    style: function (v) { setStyle(v); }
  };
  function applyScreen(s) {
    if (s.brand && s.brand !== brand) { brand = s.brand; document.title = brand; draw(); }
    Object.keys(FIX).forEach(function (k) {
      if (s[k] && s[k] !== fixed[k]) FIX[k](s[k]);
      fixed[k] = s[k];
    });
    setAlarm(s.alarm || "", s.alarm_days || "");
    var key = s.remote + "/" + s.controls;
    if (key === shows) return;
    shows = key;
    document.body.classList.toggle("no-remote", !s.remote);
    document.body.classList.toggle("no-controls", !s.controls);
    document.body.classList.toggle("kiosk", !s.remote && !s.controls);
    fit();
  }
  function checkScreen() {
    fetch("/api/screen?name=" + encodeURIComponent(screenName) + "&kiosk=" + (kioskWanted ? 1 : 0))
      .then(function (r) { return r.json(); }).then(applyScreen).catch(function () {});
  }
  if (kioskWanted) applyScreen({ remote: false, controls: false });
  window.addEventListener("resize", fit);
  // measure only once the teletext font is in: the fallback font is narrower
  (document.fonts ? document.fonts.load('20px "Bedstead"') : Promise.resolve()).then(fit, fit);
  fit();
  var start = parseInt(location.hash.slice(1), 10);
  load(start >= 100 && start <= 899 ? start : 100);
  // ?tv=1 starts in TV mode (for a display that boots into it); music needs a click or a key
  // first, because browsers don't play sound by themselves (kiosk browsers can be told to)
  var params = new URLSearchParams(location.search);
  // ?aspect=fill and ?crt=1 (or the last choice in this browser)
  setAspect((params.get("aspect") || recall("aspect")) === "fill");
  setCrt(params.get("crt") === "1" || (params.get("crt") !== "0" && recall("crt") === "on"));
  if (params.get("tv") === "1") setTimeout(function () { setTv(true); }, 1500);
  setStyle(params.get("style") || recall("style") || "jazz");
  var musicWanted = params.get("music") === "1";
  try { musicWanted = musicWanted || localStorage.getItem("stevefax-music") === "on"; } catch (e) { /* private mode */ }
  if (musicWanted) {
    setMusic(true);
    if (window.SteveMusic.blocked()) {
      window.SteveMusic.stop();
      musicButton.textContent = "Music off";
      var resume = function () { setMusic(true); document.removeEventListener("keydown", resume, true); document.removeEventListener("pointerdown", resume, true); };
      document.addEventListener("keydown", resume, true);
      document.addEventListener("pointerdown", resume, true);
    }
  }
  setInterval(clocks, 1000);
  checkFlash(); setInterval(checkFlash, FLASH_MS);
  checkScreen(); setInterval(checkScreen, FLASH_MS);
  setInterval(function () { if (!state.typed && !state.quiz && !state.hold) load(state.page, 0, true); }, RELOAD_MS);
})();
