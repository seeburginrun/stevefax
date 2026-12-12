// stevefax music: original background music, made live with Web Audio over jazz progressions
// that change every 8 bars, with a key change every 32. Nothing is recorded: every note is
// generated. Styles: jazz (electric piano, walking bass, brushes, vibes), bossa, synth (pads,
// arpeggios, drum machine), ambient (slow pads, no drums) and chip (square-wave arpeggios).
"use strict";
window.SteveMusic = (function () {
  var BEAT = 60 / 86, STEP = BEAT / 2, SWING = STEP * 0.32, echo = null, style = "jazz";
  var QUAL = { maj9: [4, 7, 11, 14], m9: [3, 7, 10, 14], dom9: [4, 10, 14, 21], m7: [3, 7, 10], maj6: [4, 7, 9, 14] };
  var PROGS = [
    [[0, "maj9"], [9, "m9"], [2, "m9"], [7, "dom9"]],
    [[0, "maj9"], [4, "m7"], [5, "maj9"], [7, "dom9"]],
    [[5, "maj9"], [4, "m7"], [2, "m9"], [7, "dom9"]],
    [[2, "m9"], [7, "dom9"], [0, "maj9"], [9, "m9"]],
    [[0, "maj6"], [5, "maj9"], [2, "m9"], [7, "dom9"]]
  ];
  var SCALE = [0, 2, 4, 5, 7, 9, 11];
  var ctx = null, master = null, timer = null, noise = null;
  var on = false, next = 0, step = 0, bar = 0, prog = PROGS[0], key = 53, lead = 72, phrase = true;

  function hz(m) { return 440 * Math.pow(2, (m - 69) / 12); }
  function pick(a) { return a[Math.floor(Math.random() * a.length)]; }

  function setup() {
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    master = ctx.createGain(); master.gain.value = 0;
    var tone = ctx.createBiquadFilter(); tone.type = "lowpass"; tone.frequency.value = 5200;
    echo = ctx.createDelay(2); echo.delayTime.value = BEAT * 0.75;
    var fb = ctx.createGain(); fb.gain.value = 0.22;
    var wet = ctx.createGain(); wet.gain.value = 0.18;
    master.connect(tone); tone.connect(ctx.destination);
    master.connect(echo); echo.connect(fb); fb.connect(echo); echo.connect(wet); wet.connect(tone);
    noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
    var d = noise.getChannelData(0);
    for (var i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
  }

  function env(g, t, peak, attack, release) {
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(peak, t + attack);
    g.gain.exponentialRampToValueAtTime(0.0001, t + attack + release);
  }

  // electric piano: a sine carrier with a decaying FM "bark" and a faint bell partial
  function piano(t, m, len, vel) {
    var f = hz(m), car = ctx.createOscillator(), mod = ctx.createOscillator(), idx = ctx.createGain(), amp = ctx.createGain();
    car.frequency.value = f; mod.frequency.value = f;
    idx.gain.setValueAtTime(f * 2.2, t); idx.gain.exponentialRampToValueAtTime(f * 0.15, t + 0.5);
    mod.connect(idx); idx.connect(car.frequency); car.connect(amp); amp.connect(master);
    env(amp, t, 0.09 * vel, 0.006, len + 0.9);
    var bell = ctx.createOscillator(), bg = ctx.createGain();
    bell.frequency.value = f * 4.01; bell.connect(bg); bg.connect(master); env(bg, t, 0.008 * vel, 0.002, 0.35);
    [car, mod, bell].forEach(function (o) { o.start(t); o.stop(t + len + 1.2); });
  }

  function bass(t, m, len) {
    var o = ctx.createOscillator(), lp = ctx.createBiquadFilter(), g = ctx.createGain();
    o.type = "triangle"; o.frequency.value = hz(m); lp.type = "lowpass"; lp.frequency.value = 700;
    o.connect(lp); lp.connect(g); g.connect(master); env(g, t, 0.28, 0.012, len + 0.15);
    o.start(t); o.stop(t + len + 0.3);
  }

  // vibraphone: a pure tone with a slow shimmer, struck and left to ring
  function vibes(t, m, len) {
    var o = ctx.createOscillator(), o2 = ctx.createOscillator(), g = ctx.createGain(), trem = ctx.createOscillator(), tg = ctx.createGain(), out = ctx.createGain();
    o.frequency.value = hz(m); o2.frequency.value = hz(m) * 4; trem.frequency.value = 5.2; tg.gain.value = 0.35;
    var g2 = ctx.createGain(); g2.gain.value = 0.06;
    o.connect(g); o2.connect(g2); g2.connect(g); g.connect(out); trem.connect(tg); tg.connect(out.gain);
    out.gain.value = 0.75; out.connect(master); env(g, t, 0.075, 0.004, len + 1.1);
    [o, o2, trem].forEach(function (x) { x.start(t); x.stop(t + len + 1.4); });
  }

  function brush(t, vel) {
    var s = ctx.createBufferSource(), bp = ctx.createBiquadFilter(), g = ctx.createGain();
    s.buffer = noise; bp.type = "bandpass"; bp.frequency.value = 7000; bp.Q.value = 0.6;
    s.connect(bp); bp.connect(g); g.connect(master); env(g, t, 0.05 * vel, 0.004, 0.09);
    s.start(t, Math.random() * 0.5); s.stop(t + 0.15);
  }

  function kick(t) {
    var o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.setValueAtTime(95, t); o.frequency.exponentialRampToValueAtTime(42, t + 0.14);
    o.connect(g); g.connect(master); env(g, t, 0.22, 0.004, 0.2); o.start(t); o.stop(t + 0.3);
  }

  // a plain oscillator note through a low-pass filter: plucks, chip squares, synth bass
  function note(t, m, len, type, vol, cutoff) {
    var o = ctx.createOscillator(), lp = ctx.createBiquadFilter(), g = ctx.createGain();
    o.type = type; o.frequency.value = hz(m); lp.type = "lowpass"; lp.frequency.value = cutoff;
    o.connect(lp); lp.connect(g); g.connect(master); env(g, t, vol, 0.005, len);
    o.start(t); o.stop(t + len + 0.1);
  }

  // a slow synth pad: two detuned saws, swelling in and fading out
  function pad(t, m, len, vol) {
    var lp = ctx.createBiquadFilter(), g = ctx.createGain();
    lp.type = "lowpass"; lp.frequency.value = 1100; lp.connect(g); g.connect(master);
    g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(vol, t + len * 0.3);
    g.gain.linearRampToValueAtTime(vol * 0.7, t + len); g.gain.exponentialRampToValueAtTime(0.0001, t + len + 1.5);
    [-7, 7].forEach(function (c) {
      var o = ctx.createOscillator(); o.type = "sawtooth"; o.frequency.value = hz(m); o.detune.value = c;
      o.connect(lp); o.start(t); o.stop(t + len + 1.6);
    });
  }

  function snare(t, vel) {
    var s = ctx.createBufferSource(), bp = ctx.createBiquadFilter(), g = ctx.createGain();
    s.buffer = noise; bp.type = "bandpass"; bp.frequency.value = 1800; bp.Q.value = 0.7;
    s.connect(bp); bp.connect(g); g.connect(master); env(g, t, 0.12 * vel, 0.003, 0.14);
    s.start(t, Math.random() * 0.5); s.stop(t + 0.2);
  }

  function chordAt(n) { return prog[n % 4]; }

  function voicing(c) {
    var root = (key + c[0]) % 12;
    return QUAL[c[1]].map(function (iv) {
      var m = 48 + ((root + iv) % 12);
      while (m < 56) m += 12;
      while (m > 70) m -= 12;
      return m;
    }).sort(function (a, b) { return a - b; });
  }

  function bassNote(c, beat, nextC) {
    var root = 36 + ((key + c[0]) % 12), third = QUAL[c[1]][0];
    if (beat === 0) return root;
    if (beat === 1) return root + pick([third, 7]);
    if (beat === 2) return root + pick([7, 12, 10]);
    var target = 36 + ((key + nextC[0]) % 12);
    return target + pick([-1, 1, 2]);
  }

  function melody(t, c, voice) {
    var tones = QUAL[c[1]].map(function (iv) { return (key + c[0] + iv) % 12; });
    var scale = SCALE.map(function (s) { return (key + s) % 12; });
    var choices = [];
    for (var m = 67; m <= 86; m++) if (scale.indexOf(m % 12) >= 0) choices.push(m);
    choices = choices.filter(function (m) { return Math.abs(m - lead) <= 4; });
    var strong = choices.filter(function (m) { return tones.indexOf(m % 12) >= 0; });
    lead = (strong.length && Math.random() < 0.65) ? pick(strong) : pick(choices.length ? choices : [72]);
    (voice || vibes)(t, lead, STEP * pick([1, 2, 3]));
  }

  function root(c) { return 36 + ((key + c[0]) % 12); }
  function square(t, m, len) { note(t, m, len, "square", 0.035, 5000); }

  var STYLES = {
    jazz: { bpm: 86, swing: 0.32, play: jazz },
    bossa: { bpm: 132, swing: 0, play: function (t, s, c, nextC) {
      if (s === 0 || s === 3 || s === 6) voicing(c).forEach(function (m, i) { piano(t + i * 0.01, m, BEAT * 0.6, 0.7); });
      if (s === 0 || s === 7) bass(t, root(c), BEAT * 0.7);
      if (s === 3 || s === 4) bass(t, root(c) + 7, BEAT * 0.45);
      if (s === 0 || s === 3 || s === 6) brush(t, 0.55); else brush(t, 0.25);
      if (phrase && s % 2 === 0 && Math.random() < 0.35) melody(t, c);
    } },
    synth: { bpm: 108, swing: 0, play: function (t, s, c) {
      var v = voicing(c);
      if (s === 0 && bar % 2 === 0) v.forEach(function (m) { pad(t, m, BEAT * 8, 0.035); });
      note(t, v[step % v.length] + 12, STEP * 0.9, "sawtooth", 0.03, 2400);
      if (s % 2 === 0) note(t, root(c) + (s % 4 ? 12 : 0), STEP * 0.8, "sawtooth", 0.1, 500);
      if (s % 2 === 0) kick(t);
      if (s === 2 || s === 6) snare(t, 1);
      if (s % 2 === 1) brush(t, 0.5);
    } },
    ambient: { bpm: 60, swing: 0, play: function (t, s, c) {
      if (s === 0 && bar % 2 === 0) {
        voicing(c).forEach(function (m) { pad(t, m, BEAT * 8, 0.04); });
        bass(t, root(c), BEAT * 7);
      }
      if (s % 2 === 0 && Math.random() < 0.18) melody(t, c);
    } },
    chip: { bpm: 140, swing: 0, play: function (t, s, c) {
      var v = voicing(c);
      note(t, v[step % v.length] + 12, STEP * 0.6, "square", 0.025, 6000);
      if (s % 2 === 0) note(t, root(c) + (s % 4 ? 12 : 0), STEP * 0.9, "square", 0.06, 1800);
      if (s === 0 || s === 4) kick(t);
      if (s === 2 || s === 6) snare(t, 0.7);
      if (phrase && s % 2 === 0 && Math.random() < 0.5) melody(t, c, square);
    } }
  };

  function useStyle(name) {
    style = STYLES[name] ? name : "jazz";
    BEAT = 60 / STYLES[style].bpm; STEP = BEAT / 2; SWING = STEP * STYLES[style].swing;
    if (echo) echo.delayTime.value = BEAT * 0.75;
  }

  function play(t) {
    var s = step % 8, c = chordAt(bar), nextC = chordAt(bar + 1);
    STYLES[style].play(t, s, c, nextC);
  }

  function jazz(t, s, c, nextC) {
    if (s === 0 || s === 3 || (s === 6 && Math.random() < 0.3)) {
      var len = s === 0 ? BEAT * 1.4 : BEAT * 0.8, vel = s === 0 ? 1 : 0.75;
      voicing(c).forEach(function (m, i) { piano(t + i * 0.012, m, len, vel); });
    }
    if (s % 2 === 0) bass(t, bassNote(c, s / 2, nextC), BEAT * 0.85);
    if (s % 2 === 0) brush(t, s === 2 || s === 6 ? 1 : 0.6);
    if (s === 3 || s === 7) brush(t, 0.45);
    if (s === 0 && Math.random() < 0.8) kick(t);
    if (phrase && Math.random() < (s % 2 === 0 ? 0.55 : 0.3)) melody(t, c);
  }

  function advance() {
    step++;
    if (step % 8 === 0) {
      bar++;
      if (bar % 2 === 0) phrase = Math.random() < 0.7 ? !phrase : phrase;
      if (bar % 8 === 0) prog = pick(PROGS);
      if (bar % 32 === 0) key = 48 + ((key - 48 + 5) % 12);  // up a fourth
    }
    next += STEP + (step % 2 === 1 ? SWING : -SWING);
  }

  function schedule() {
    // a background tab runs this timer about once a second: drop the notes that are already
    // late rather than play them all at once
    if (next < ctx.currentTime) next = ctx.currentTime + 0.05;
    while (next < ctx.currentTime + 0.2) { play(next); advance(); }
  }

  function start() {
    if (!ctx) setup();
    ctx.resume();
    if (on) return;
    on = true; step = 0; bar = 0; prog = pick(PROGS); key = pick([53, 58, 51, 55, 56]);
    next = ctx.currentTime + 0.1;
    master.gain.cancelScheduledValues(ctx.currentTime);
    master.gain.setValueAtTime(master.gain.value, ctx.currentTime);
    master.gain.linearRampToValueAtTime(0.9, ctx.currentTime + 1.5);
    timer = setInterval(schedule, 25);
  }

  function stop() {
    if (!on) return;
    on = false; clearInterval(timer);
    master.gain.cancelScheduledValues(ctx.currentTime);
    master.gain.setValueAtTime(master.gain.value, ctx.currentTime);
    master.gain.linearRampToValueAtTime(0, ctx.currentTime + 0.5);
    setTimeout(function () { if (!on) ctx.suspend(); }, 700);
  }

  return {
    start: start, stop: stop,
    styles: function () { return Object.keys(STYLES); },
    style: function (name) { if (name) useStyle(name); return style; },
    toggle: function () { if (on) stop(); else start(); return on; },
    isOn: function () { return on; },
    blocked: function () { return !!ctx && ctx.state !== "running"; }
  };
})();
