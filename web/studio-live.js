/*
 * The Studio's LIVE tab: how she is right now, what she sees, and a few things to make her do.
 *
 * LESSON: the page never talks to the Pi. It reads the newest status note the Pi handed the brain
 * (GET /live/status) and leaves commands for the Pi to collect (POST /live/command). See
 * robot_friend/live.py. The camera view is the same one the chat page's 📷 panel uses, and her
 * own screen shows 📷 the whole time anyone's watching.
 */
(() => {
  const $ = (id) => document.getElementById(id);
  let active = false, statusTimer = null;

  // ------------------------------------------------------------ status strip
  const fmt = {
    online: (s) => s.online ? "online" : (s.seconds_ago == null ? "no word yet" : "offline"),
    state: (s) => s.state || "–",
    mood: (s) => s.mood || "–",
    wifi: (s) => s.wifi == null ? "–" : `${s.wifi} dBm`,
    temperature: (s) => s.temperature == null ? "–" : `${s.temperature} °C`,
    power: (s) => s.power == null ? "–" : (s.power_dips ? `${s.power} · ${s.power_dips} dips` : s.power),
    sitting: (s) => s.sitting == null ? "–" : `${s.sitting} min`,      // the move reminder (pi/bolt_body/move.py)
    head: (s) => s.head === "on" && s.pan != null ? `${Math.round(s.pan)}° / ${Math.round(s.tilt)}°` : (s.head || "–"),
  };
  function showStatus(s) {
    for (const [key, f] of Object.entries(fmt)) {
      const el = $("live-" + key);
      if (el) el.textContent = f(s);
    }
    $("live-online").closest(".stat").dataset.ok = s.online ? "yes" : "no";
    const powerCell = $("live-power").closest(".stat");
    powerCell.dataset.ok = s.power && /under|throttl/i.test(s.power) ? "no" : "yes";
    if (!dragging && s.pan != null) { $("live-pan").value = s.pan; $("live-tilt").value = s.tilt; showAngles(); }
    drawMeter(s.levels || [], s.talking_level, s.online);
    const focusing = s.focus_left != null;
    $("live-focus-state").textContent = focusing
      ? `${Math.floor(s.focus_left / 60)}:${String(s.focus_left % 60).padStart(2, "0")} left · ${s.focus_nudges} nudge${s.focus_nudges === 1 ? "" : "s"}`
      : "off";
    $("live-focus-start").hidden = focusing; $("live-focus-stop").hidden = !focusing;
  }

  // ------------------------------------------------------------ the sound meter (the last 8 seconds)
  const METER_COLOURS = { voice: "#f5a623", sound: "#6b6f78", her: "#ff7a6b" };
  function drawMeter(levels, talking, online) {
    const c = $("live-meter"), g = c.getContext("2d");
    const W = c.width, H = c.height, slots = 100, gap = 2, bw = W / slots - gap;
    g.clearRect(0, 0, W, H);
    // loudness spans a huge range, so the height follows its logarithm (like a real meter)
    const top = Math.log10(Math.max(4000, (talking || 300) * 6));
    const floor = Math.log10(40);                     // a silent room sits near the bottom
    const height = (v) => Math.max(2, (Math.log10(Math.max(v, 40)) - floor) / (top - floor) * (H - 8));
    const shown = levels.slice(-slots);
    shown.forEach(([v, kind], i) => {
      const x = (slots - shown.length + i) * (bw + gap), h = Math.min(H - 4, height(v));
      g.fillStyle = METER_COLOURS[kind] || "#888"; g.fillRect(x, H - h, bw, h);
    });
    if (talking) {
      const y = H - height(talking);
      g.strokeStyle = "#ece7dc88"; g.setLineDash([5, 5]); g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); g.setLineDash([]);
    }
    if (!shown.length) {
      g.fillStyle = "#8e8a80"; g.font = "13px ui-monospace, monospace";
      g.fillText(online ? "Waiting for sound…" : "She's offline.", 12, H / 2);
    }
  }
  async function pollStatus() {
    try {
      const r = await fetch("/live/status", { cache: "no-store" });
      if (r.ok) showStatus(await r.json());
    } catch (e) { /* the next try will do */ }
    if (active) statusTimer = setTimeout(pollStatus, 600);    // often enough for the sound meter
  }

  // ------------------------------------------------------------ commands
  async function command(body, quiet) {
    try {
      const r = await fetch("/live/command", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "She couldn't do that.");
      if (!quiet) note("Sent: she'll do it within a second.");
    } catch (e) { note(e.message, true); }
  }
  function note(text, bad) { const n = $("live-note"); n.textContent = text; n.className = bad ? "bad" : ""; }

  // ------------------------------------------------------------ faces (each drawn by the real face code)
  async function buildFaces() {
    const box = $("live-faces");
    if (box.childElementCount) return;
    const config = await (await fetch("/static/expressions.json", { cache: "no-store" })).json();
    for (const name of Object.keys(config.expressions)) {
      if (name === "speaking") continue;
      const b = document.createElement("button");
      b.type = "button"; b.className = "face-tile"; b.title = `Show her ${name} face for 5 seconds`;
      const c = document.createElement("canvas"); c.width = 160; c.height = 120;
      const p = { left: BoltFace.paramsFor(config, name, "left"), right: BoltFace.paramsFor(config, name, "right") };
      try { BoltFace.draw(c.getContext("2d"), 160, 120, p, config, { left: 0, right: 0 }, 0, 0, 1.2); } catch (e) {}
      const label = document.createElement("span"); label.textContent = name;
      b.append(c, label);
      b.addEventListener("click", () => command({ kind: "face", name, seconds: 5 }));
      box.appendChild(b);
    }
  }

  // ------------------------------------------------------------ talk
  $("live-say").addEventListener("click", () => {
    const text = $("live-words").value.trim();
    if (text) command({ kind: "say", text });
  });
  $("live-ask").addEventListener("click", async () => {
    const text = $("live-words").value.trim();
    if (!text) return;
    note("Asking her brain…");
    try {
      const r = await fetch("/live/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "No answer.");
      $("live-reply").textContent = data.reply;
      note("She's saying it out loud now.");
    } catch (e) { note(e.message, true); }
  });

  // ------------------------------------------------------------ rest and focus
  $("live-wake").addEventListener("click", () => command({ kind: "wake" }));
  $("live-sleep").addEventListener("click", () => command({ kind: "sleep" }));
  $("live-focus-start").addEventListener("click", () => command({ kind: "focus", minutes: Number($("live-focus-minutes").value) }));
  $("live-focus-stop").addEventListener("click", () => command({ kind: "focus_stop" }));
  let phoneTimer = null;
  $("live-phone").addEventListener("input", () => {
    const level = Number($("live-phone").value);
    $("live-phone-out").textContent = level;
    clearTimeout(phoneTimer);
    phoneTimer = setTimeout(async () => {
      command({ kind: "phone", sensitivity: level }, true);          // straight away...
      try {                                                            // ...and kept
        const now = (await (await fetch("/body-settings", { cache: "no-store" })).json()).current;
        const r = await fetch("/body-settings", { method: "PUT", headers: { "Content-Type": "application/json" },
                                                  body: JSON.stringify({ ...now, phone_sensitivity: level }) });
        note(r.ok ? `Phone sensitivity ${level}, saved.` : "Changed, but couldn't save it.", !r.ok);
      } catch (e) { note("Changed, but couldn't save it.", true); }
    }, 350);
  });

  // ------------------------------------------------------------ head
  let dragging = false, sendTimer = null;
  function showAngles() {
    $("live-pan-out").textContent = `${Math.round($("live-pan").value)}°`;
    $("live-tilt-out").textContent = `${Math.round($("live-tilt").value)}°`;
  }
  for (const id of ["live-pan", "live-tilt"]) {
    const el = $(id);
    el.addEventListener("pointerdown", () => { dragging = true; });
    el.addEventListener("pointerup", () => { setTimeout(() => { dragging = false; }, 2500); });
    el.addEventListener("input", () => {
      dragging = true; showAngles();
      clearTimeout(sendTimer);                       // only send every 120 ms while dragging
      sendTimer = setTimeout(() => command({ kind: "head", pan: Number($("live-pan").value), tilt: Number($("live-tilt").value) }, true), 120);
    });
  }
  $("live-centre").addEventListener("click", () => { $("live-pan").value = 0; $("live-tilt").value = 0; showAngles(); command({ kind: "centre" }); });
  $("live-follow").addEventListener("click", () => command({ kind: "follow" }));
  $("live-dance").addEventListener("click", () => command({ kind: "dance" }));

  // ------------------------------------------------------------ what she sees
  const canvas = $("live-camera"), camNote = $("live-camera-note");
  const COLOURS = { face: "#3fbf8f", thing: "#f5a623" };
  let watching = false, round = 0;
  function drawBoxes(img, boxes) {
    const g = canvas.getContext("2d");
    canvas.width = img.naturalWidth; canvas.height = img.naturalHeight;
    g.drawImage(img, 0, 0);
    g.font = "600 16px ui-monospace, monospace"; g.textBaseline = "top";
    for (const b of boxes) {
      const [x, y, w, h] = b.box, colour = COLOURS[b.kind] || "#fff";
      g.lineWidth = 3; g.strokeStyle = colour; g.strokeRect(x, y, w, h);
      const label = b.label, tw = g.measureText(label).width + 10, ty = y >= 22 ? y - 22 : y;
      g.fillStyle = colour; g.fillRect(x - 1.5, ty, tw, 22); g.fillStyle = "#111"; g.fillText(label, x + 4, ty + 3);
    }
  }
  async function watch() {
    const mine = ++round;
    while (watching && active && mine === round) {
      let wait = 600;
      try {
        const r = await fetch("/camera/view", { cache: "no-store" });
        const data = await r.json();
        if (!r.ok) throw new Error(data.error || "no picture");
        const img = new Image();
        await new Promise((ok, fail) => { img.onload = ok; img.onerror = fail; img.src = data.image; });
        if (!watching || mine !== round) break;
        drawBoxes(img, data.boxes);
        const names = data.boxes.map((b) => b.label);
        camNote.textContent = data.paused ? "Boxes paused while she's talking." : (names.length ? "Sees: " + names.join(", ") : "Nothing she recognises right now.");
      } catch (e) { camNote.textContent = "Can't see right now: " + e.message; wait = 3000; }
      await new Promise((r) => setTimeout(r, wait));
    }
  }
  $("live-camera-button").addEventListener("click", () => {
    watching = !watching;
    $("live-camera-button").textContent = watching ? "Stop watching" : "Start watching";
    $("live-camera-button").setAttribute("aria-pressed", watching);
    camNote.textContent = watching ? "Looking… (her screen shows 📷 while you watch)" : "Not watching. Her camera's view only comes here while you ask.";
    if (watching) watch();
  });

  // ------------------------------------------------------------ camera: zoom, light, focus
  // LESSON: two jobs in one move. A "camera" command changes her camera straight away, so you see it
  // in the view, AND the Body tab's settings are saved, so it stays like that after a restart.
  let camTimer = null;
  const camValues = () => ({ camera_zoom: Number($("live-zoom").value), camera_brightness: Number($("live-bright").value),
                             camera_focus: $("live-focus").value });
  function showCam() {
    $("live-zoom-out").textContent = `${Number($("live-zoom").value)}×`;
    const b = Number($("live-bright").value);
    $("live-bright-out").textContent = b === 0 ? "auto" : (b > 0 ? `+${b}` : `${b}`);
  }
  function camChanged() {
    showCam();
    clearTimeout(camTimer);
    camTimer = setTimeout(async () => {
      const v = camValues();
      command({ kind: "camera", zoom: v.camera_zoom, brightness: v.camera_brightness, focus: v.camera_focus }, true);
      try {                                            // and keep it: the Body tab's settings, saved
        const now = (await (await fetch("/body-settings", { cache: "no-store" })).json()).current;
        const r = await fetch("/body-settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...now, ...v }) });
        note(r.ok ? "Camera changed, and saved." : "Changed, but couldn't save it.", !r.ok);
      } catch (e) { note("Changed, but couldn't save it.", true); }
    }, 350);
  }
  for (const id of ["live-zoom", "live-bright"]) $(id).addEventListener("input", camChanged);
  $("live-focus").addEventListener("change", camChanged);
  async function loadCam() {
    try {
      const s = (await (await fetch("/body-settings", { cache: "no-store" })).json()).current;
      $("live-phone").value = s.phone_sensitivity ?? 7; $("live-phone-out").textContent = $("live-phone").value;
      $("live-zoom").value = s.camera_zoom ?? 1; $("live-bright").value = s.camera_brightness ?? 0; $("live-focus").value = s.camera_focus || "auto";
      showCam();
    } catch (e) { /* keep the defaults showing */ }
  }

  // ------------------------------------------------------------ only busy while the tab is open
  document.addEventListener("studio:tab", (e) => {
    active = e.detail === "live";
    clearTimeout(statusTimer);
    if (active) { buildFaces().catch(() => {}); loadCam(); pollStatus(); if (watching) watch(); }
    else round++;                                   // stops the camera loop
  });
  // the tab may already be showing (the page opened on #live) before this file loaded
  if ((location.hash.slice(1) || "live") === "live") document.dispatchEvent(new CustomEvent("studio:tab", { detail: "live" }));
  document.addEventListener("visibilitychange", () => { if (document.hidden) round++; else if (active && watching) watch(); });
})();
