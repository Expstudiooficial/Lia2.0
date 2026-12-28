"""Small independent components for the offline site compiler.

Data from the conversation never enters a script. Each closure owns only
the DOM under its section, so widgets can be added and removed independently.
"""

from __future__ import annotations

WIDGETS = {
    "counter": (
        "Counter",
        """<div class="bar">
        <button type="button" data-dec aria-label="Decrease">−</button>
        <output aria-live="polite">0</output>
        <button type="button" data-inc aria-label="Increase">+</button>
        <button type="button" data-reset>Reset</button>
      </div>""",
        """let value = 0;
  const show = n => { value = n; find("output").value = n; };
  find("[data-inc]").onclick = () => show(value + 1);
  find("[data-dec]").onclick = () => show(value - 1);
  find("[data-reset]").onclick = () => show(0);""",
    ),
    "todo": (
        "To-do list",
        """<form class="bar">
        <label>New task <input maxlength="180" required autocomplete="off"></label>
        <button>Add task</button>
      </form>
      <ul aria-live="polite"></ul>""",
        """const input = find("input");
  find("form").onsubmit = event => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    const li = document.createElement("li");
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.onchange = () => { label.style.textDecoration = box.checked ? "line-through" : ""; };
    label.append(box, " " + text);
    const remove = document.createElement("button");
    remove.textContent = "Remove";
    remove.onclick = () => li.remove();
    li.append(label, remove);
    find("ul").append(li);
    input.value = "";
    input.focus();
  };""",
    ),
    "timer": (
        "Focus timer",
        """<div class="bar">
        <label>Minutes <input type="number" min="1" max="180" value="25"></label>
        <output role="timer">25:00</output>
        <button data-start>Start</button><button data-reset>Reset</button>
      </div>""",
        """const start = find("[data-start]"), input = find("input");
  let remaining = 1500, loop = null;
  const display = () => {
    const clock = [Math.floor(remaining / 60), remaining % 60];
    find("output").value = clock.map(n => String(n).padStart(2, "0")).join(":");
  };
  function pause() {
    clearInterval(loop);
    loop = null;
    start.textContent = "Start";
  }
  input.onchange = find("[data-reset]").onclick = () => {
    pause();
    remaining = Math.max(1, Math.min(180, Math.round(Number(input.value) || 25))) * 60;
    input.value = remaining / 60;
    display();
  };
  start.onclick = () => {
    if (loop !== null) return pause();
    if (!remaining) input.onchange();
    const end = Date.now() + remaining * 1000;
    start.textContent = "Pause";
    loop = setInterval(() => {
      remaining = Math.max(0, Math.ceil((end - Date.now()) / 1000));
      display();
      if (!remaining) pause();
    }, 250);
  };""",
    ),
    "tip": (
        "Split a bill",
        """<div class="bar">
        <label>Bill <input type="number" min="0" step="0.01" value="50" data-bill></label>
        <label>Tip % <input type="number" min="0" value="15" data-tip></label>
        <label>People <input type="number" min="1" value="2" data-people></label>
      </div>
      <output aria-live="polite"></output>""",
        """function total() {
    const bill = +find("[data-bill]").value;
    const percent = +find("[data-tip]").value;
    const count = +find("[data-people]").value;
    const tip = bill * percent / 100;
    find("output").value = bill >= 0 && percent >= 0 && Number.isInteger(count) && count > 0
      ? "Tip " + tip.toFixed(2) + " · Each " + ((tip + bill) / count).toFixed(2)
      : "Enter a valid bill, percentage and number of people.";
  }
  root.oninput = total;
  total();""",
    ),
    "calculator": (
        "Calculator",
        """<form class="bar">
        <label>First value <input type="number" step="any" required></label>
        <label>Operation <select><option>+</option><option>−</option><option>×</option><option>÷</option></select></label>
        <label>Second value <input type="number" step="any" required></label>
        <button>Calculate</button>
      </form>
      <output aria-live="polite"></output>""",
        """find("form").onsubmit = event => {
    event.preventDefault();
    const [a, b] = Array.from(root.querySelectorAll("input"), el => Number(el.value));
    const op = find("select").value;
    const result = {"+": a+b, "−": a-b, "×": a*b, "÷": a/b}[op];
    find("output").value = Number.isFinite(result) ? Number(result.toPrecision(14)) : "No finite result";
  };""",
    ),
    "notes": (
        "Notes",
        """<label>Write a note <textarea rows="6" placeholder="Type here..."></textarea></label>
      <button>Download note</button>""",
        """find("button").onclick = () => {
    const url = URL.createObjectURL(new Blob([find("textarea").value], {type:"text/plain"}));
    const link = document.createElement("a");
    link.download = "note.txt";
    link.href = url;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };""",
    ),
    "temperature": (
        "Temperature",
        """<div class="bar">
        <label>Celsius <input type="number" step="any" value="0" data-c></label>
        <label>Fahrenheit <input type="number" step="any" value="32" data-f></label>
      </div>""",
        """const c = find("[data-c]"), f = find("[data-f]");
  c.oninput = () => { f.value = c.value === "" ? "" : +(+c.value * 1.8 + 32).toFixed(6); };
  f.oninput = () => { c.value = f.value === "" ? "" : +((+f.value - 32) / 1.8).toFixed(6); };""",
    ),
    "clock": (
        "Local time",
        """<output role="timer"></output>""",
        """const update = () => { find("output").value = new Date().toLocaleTimeString(); };
  update();
  setInterval(update, 1000);""",
    ),
    "wordcount": (
        "Word counter",
        """<label>Your text <textarea rows="5"></textarea></label>
      <output aria-live="polite">0 words</output>""",
        """const input = find("textarea");
  input.oninput = () => {
    const text = input.value.trim();
    const words = text ? text.split(/\\s+/).length : 0;
    find("output").value = words + (words === 1 ? " word" : " words") +
        " · " + Array.from(input.value).length + " characters";
  };""",
    ),
    "guess": (
        "Guess a number",
        """<form class="bar"><label>Number from 1 to 100 <input type="number" min="1" max="100" required></label>
      <button>Guess</button></form>
      <output aria-live="polite"></output>""",
        """let secret = 1 + Math.floor(Math.random() * 100), turns = 0;
  find("form").onsubmit = event => {
    event.preventDefault();
    const value = Number(find("input").value);
    turns++;
    const out = find("output");
    if (value !== secret) out.value = value > secret ? "Lower" : "Higher";
    else {
      out.value = "Correct in " + turns + "! A new round has started.";
      turns = 0;
      secret = 1 + Math.floor(Math.random() * 100);
    }
    find("input").select();
  };""",
    ),
    "arena": (
        "Storm Arena 2D",
        """<p>Local 2D HTML5 Canvas battle royale prototype with AI bots, shrinking storm, and loot crates. Move with WASD/arrows, aim with mouse, click or Space to shoot, Shift to dash.</p>
      <div class="arena">
        <div class="hud" aria-live="polite">
          <span data-hp>HP 100</span>
          <span data-shield>Shield 50</span>
          <span data-elims>Elims 0</span>
          <span data-alive>Alive 9</span>
          <span data-storm>Storm 100%</span>
          <button type="button" data-restart>Restart</button>
        </div>
        <canvas width="760" height="460" aria-label="2D Battle Royale Arena"></canvas>
        <output class="status" aria-live="polite">Survive the storm and outlast 8 bots.</output>
      </div>""",
        """const canvas = find("canvas"), ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  const hpEl = find("[data-hp]"), shEl = find("[data-shield]"), elEl = find("[data-elims]");
  const alEl = find("[data-alive]"), stEl = find("[data-storm]"), out = find(".status");
  const keys = new Set();
  let mouse = { x: W / 2, y: H / 2 }, firing = false, raf = null;
  let player, bots, bullets, loot, storm, elims, over, lastTime, fireCd;

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

  function spawnLoot(n) {
    for (let i = 0; i < n; i++) {
      const ang = Math.random() * Math.PI * 2, rad = Math.random() * (storm.r * 0.8);
      loot.push({
        x: clamp(storm.x + Math.cos(ang) * rad, 28, W - 28),
        y: clamp(storm.y + Math.sin(ang) * rad, 28, H - 28),
        kind: Math.random() < 0.55 ? "shield" : "med"
      });
    }
  }

  function reset() {
    player = { x: W / 2, y: H / 2, r: 12, hp: 100, sh: 50, dashCd: 0 };
    bots = [];
    for (let i = 0; i < 8; i++) {
      const ang = (i / 8) * Math.PI * 2;
      bots.push({
        x: clamp(W / 2 + Math.cos(ang) * 195 + (Math.random() - 0.5) * 40, 32, W - 32),
        y: clamp(H / 2 + Math.sin(ang) * 145 + (Math.random() - 0.5) * 40, 32, H - 32),
        r: 12, hp: 70, sh: 25, cd: 0.9 + Math.random() * 1.1, dir: Math.random() * Math.PI * 2
      });
    }
    bullets = [];
    loot = [];
    storm = { x: W / 2, y: H / 2, r: 390, maxR: 390, minR: 55 };
    spawnLoot(7);
    elims = 0;
    over = false;
    fireCd = 0;
    lastTime = performance.now();
    out.value = "Survive the storm and outlast 8 bots.";
    syncHud();
    if (!raf) raf = requestAnimationFrame(loop);
  }

  function syncHud() {
    hpEl.textContent = "HP " + Math.max(0, Math.ceil(player.hp));
    shEl.textContent = "Shield " + Math.max(0, Math.ceil(player.sh));
    elEl.textContent = "Elims " + elims;
    alEl.textContent = "Alive " + (bots.length + (player.hp > 0 ? 1 : 0));
    stEl.textContent = "Storm " + Math.round((storm.r / storm.maxR) * 100) + "%";
  }

  function damage(target, amount) {
    let rem = amount;
    if (target.sh > 0) {
      const used = Math.min(target.sh, rem);
      target.sh -= used;
      rem -= used;
    }
    target.hp -= rem;
  }

  function shoot(from, tx, ty, team) {
    const a = Math.atan2(ty - from.y, tx - from.x);
    bullets.push({
      x: from.x + Math.cos(a) * (from.r + 4),
      y: from.y + Math.sin(a) * (from.r + 4),
      vx: Math.cos(a) * 390,
      vy: Math.sin(a) * 390,
      team,
      life: 1.5
    });
  }

  function update(dt) {
    if (over) return;
    storm.r = Math.max(storm.minR, storm.r - 10 * dt);
    const speed = keys.has("Shift") && player.dashCd <= 0 ? 290 : 165;
    let dx = (keys.has("d") || keys.has("ArrowRight") ? 1 : 0) - (keys.has("a") || keys.has("ArrowLeft") ? 1 : 0);
    let dy = (keys.has("s") || keys.has("ArrowDown") ? 1 : 0) - (keys.has("w") || keys.has("ArrowUp") ? 1 : 0);
    if (dx || dy) {
      const m = Math.hypot(dx, dy);
      player.x = clamp(player.x + (dx / m) * speed * dt, player.r, W - player.r);
      player.y = clamp(player.y + (dy / m) * speed * dt, player.r, H - player.r);
      if (keys.has("Shift") && player.dashCd <= 0) player.dashCd = 1.4;
    }
    player.dashCd = Math.max(0, player.dashCd - dt);
    fireCd = Math.max(0, fireCd - dt);
    if ((firing || keys.has(" ")) && fireCd <= 0) {
      shoot(player, mouse.x, mouse.y, "player");
      fireCd = 0.2;
    }
    if (dist(player, storm) > storm.r) damage(player, 9 * dt);
    for (let i = loot.length - 1; i >= 0; i--) {
      if (dist(player, loot[i]) < player.r + 12) {
        if (loot[i].kind === "med") player.hp = Math.min(100, player.hp + 30);
        else player.sh = Math.min(100, player.sh + 35);
        loot.splice(i, 1);
      }
    }
    for (let i = bots.length - 1; i >= 0; i--) {
      const b = bots[i];
      const toStorm = dist(b, storm);
      if (toStorm > storm.r - 18) {
        const a = Math.atan2(storm.y - b.y, storm.x - b.x);
        b.x = clamp(b.x + Math.cos(a) * 95 * dt, b.r, W - b.r);
        b.y = clamp(b.y + Math.sin(a) * 95 * dt, b.r, H - b.r);
        if (toStorm > storm.r) damage(b, 8 * dt);
      } else {
        b.dir += (Math.random() - 0.5) * 1.4 * dt;
        b.x = clamp(b.x + Math.cos(b.dir) * 58 * dt, b.r, W - b.r);
        b.y = clamp(b.y + Math.sin(b.dir) * 58 * dt, b.r, H - b.r);
      }
      b.cd -= dt;
      if (b.cd <= 0 && dist(b, player) < 320) {
        const spread = (Math.random() - 0.5) * 28;
        shoot(b, player.x + spread, player.y + spread, "bot");
        b.cd = 1.0 + Math.random() * 0.9;
      }
      if (b.hp <= 0) {
        loot.push({ x: b.x, y: b.y, kind: Math.random() < 0.5 ? "med" : "shield" });
        bots.splice(i, 1);
        elims++;
      }
    }
    for (let i = bullets.length - 1; i >= 0; i--) {
      const bl = bullets[i];
      bl.x += bl.vx * dt;
      bl.y += bl.vy * dt;
      bl.life -= dt;
      let hit = bl.life <= 0 || bl.x < 0 || bl.x > W || bl.y < 0 || bl.y > H;
      if (!hit && bl.team === "player") {
        for (const b of bots) {
          if (dist(bl, b) < b.r + 4) { damage(b, 26); hit = true; break; }
        }
      } else if (!hit && dist(bl, player) < player.r + 4) {
        damage(player, 11);
        hit = true;
      }
      if (hit) bullets.splice(i, 1);
    }
    if (player.hp <= 0) {
      over = true;
      out.value = "Eliminated with " + elims + " elims. Click Restart to drop again.";
    } else if (bots.length === 0) {
      over = true;
      out.value = "Victory Royale! " + elims + " elims. Click Restart to play again.";
    }
    syncHud();
  }

  function draw() {
    ctx.fillStyle = "#2b4a36";
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = "rgba(255,255,255,0.06)";
    ctx.lineWidth = 1;
    for (let x = 0; x < W; x += 40) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = 0; y < H; y += 40) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
    for (const item of loot) {
      ctx.fillStyle = item.kind === "med" ? "#4ade80" : "#38bdf8";
      ctx.fillRect(item.x - 8, item.y - 8, 16, 16);
      ctx.fillStyle = "#0f172a";
      ctx.font = "bold 11px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(item.kind === "med" ? "+" : "S", item.x, item.y + 4);
    }
    for (const b of bots) {
      ctx.fillStyle = "#f97316";
      ctx.beginPath(); ctx.arc(b.x, b.y, b.r, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#111827"; ctx.fillRect(b.x - 14, b.y - 20, 28, 4);
      ctx.fillStyle = "#fb923c"; ctx.fillRect(b.x - 14, b.y - 20, 28 * Math.max(0, b.hp) / 70, 4);
    }
    if (player.hp > 0) {
      const a = Math.atan2(mouse.y - player.y, mouse.x - player.x);
      ctx.save(); ctx.translate(player.x, player.y); ctx.rotate(a);
      ctx.fillStyle = "#e2e8f0"; ctx.fillRect(6, -3, 14, 6);
      ctx.fillStyle = "#38bdf8"; ctx.beginPath(); ctx.arc(0, 0, player.r, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    }
    for (const bl of bullets) {
      ctx.fillStyle = bl.team === "player" ? "#fde047" : "#fca5a5";
      ctx.beginPath(); ctx.arc(bl.x, bl.y, 4, 0, Math.PI * 2); ctx.fill();
    }
    ctx.save();
    ctx.beginPath(); ctx.rect(0, 0, W, H);
    ctx.arc(storm.x, storm.y, storm.r, 0, Math.PI * 2, true);
    ctx.fillStyle = "rgba(139,92,246,0.38)"; ctx.fill("evenodd");
    ctx.strokeStyle = "#c4b5fd"; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(storm.x, storm.y, storm.r, 0, Math.PI * 2); ctx.stroke();
    ctx.restore();
    if (over) {
      ctx.fillStyle = "rgba(15,23,42,0.72)";
      ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = "#f8fafc";
      ctx.font = "bold 36px system-ui,sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(player.hp > 0 ? "VICTORY ROYALE" : "ELIMINATED", W / 2, H / 2 - 10);
      ctx.font = "18px system-ui,sans-serif";
      ctx.fillText("Elims: " + elims + " · Click Restart", W / 2, H / 2 + 24);
    }
  }

  function loop(now) {
    const dt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
    lastTime = now;
    update(dt);
    draw();
    raf = requestAnimationFrame(loop);
  }

  window.addEventListener("keydown", e => {
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", " "].includes(e.key)) e.preventDefault();
    keys.add(k);
  });
  window.addEventListener("keyup", e => {
    keys.delete(e.key.length === 1 ? e.key.toLowerCase() : e.key);
  });
  canvas.addEventListener("mousemove", e => {
    const rect = canvas.getBoundingClientRect();
    mouse.x = (e.clientX - rect.left) * (W / rect.width);
    mouse.y = (e.clientY - rect.top) * (H / rect.height);
  });
  canvas.addEventListener("mousedown", () => { firing = true; });
  window.addEventListener("mouseup", () => { firing = false; });
  find("[data-restart]").onclick = reset;
  reset();""",
    ),
    "snake": (
        "Neon Snake 2D",
        """<p>Classic playable 2D HTML5 Canvas Snake. Use WASD or Arrow keys to steer, collect energy orbs, and beat your best score.</p>
      <div class="arena">
        <div class="hud" aria-live="polite">
          <span data-score>Score 0</span>
          <span data-best>Best 0</span>
          <button type="button" data-restart>Restart</button>
        </div>
        <canvas width="480" height="360" aria-label="Neon Snake 2D"></canvas>
        <output class="status" aria-live="polite">Press an arrow key or WASD to move.</output>
      </div>""",
        """const canvas = find("canvas"), ctx = canvas.getContext("2d");
  const SIZE = 20, COLS = canvas.width / SIZE, ROWS = canvas.height / SIZE;
  const scoreEl = find("[data-score]"), bestEl = find("[data-best]"), out = find(".status");
  let snake, dir, nextDir, food, score, best = 0, alive, timer = null;

  function placeFood() {
    while (true) {
      const f = { x: Math.floor(Math.random() * COLS), y: Math.floor(Math.random() * ROWS) };
      if (!snake.some(s => s.x === f.x && s.y === f.y)) return f;
    }
  }

  function draw() {
    ctx.fillStyle = "#0f172a";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#38bdf8";
    ctx.fillRect(food.x * SIZE + 2, food.y * SIZE + 2, SIZE - 4, SIZE - 4);
    snake.forEach((seg, i) => {
      ctx.fillStyle = i === 0 ? "#4ade80" : "#22c55e";
      ctx.fillRect(seg.x * SIZE + 1, seg.y * SIZE + 1, SIZE - 2, SIZE - 2);
    });
  }

  function step() {
    if (!alive) return;
    dir = nextDir;
    const head = { x: snake[0].x + dir.x, y: snake[0].y + dir.y };
    if (head.x < 0 || head.y < 0 || head.x >= COLS || head.y >= ROWS || snake.some(s => s.x === head.x && s.y === head.y)) {
      alive = false;
      clearInterval(timer);
      timer = null;
      out.value = "Game over! Score " + score + ". Click Restart.";
      return;
    }
    snake.unshift(head);
    if (head.x === food.x && head.y === food.y) {
      score += 1;
      best = Math.max(best, score);
      scoreEl.textContent = "Score " + score;
      bestEl.textContent = "Best " + best;
      food = placeFood();
    } else {
      snake.pop();
    }
    draw();
  }

  function reset() {
    if (timer) clearInterval(timer);
    snake = [{ x: 10, y: 9 }, { x: 9, y: 9 }, { x: 8, y: 9 }];
    dir = { x: 1, y: 0 };
    nextDir = { x: 1, y: 0 };
    food = placeFood();
    score = 0;
    alive = true;
    scoreEl.textContent = "Score 0";
    bestEl.textContent = "Best " + best;
    out.value = "Press an arrow key or WASD to move.";
    draw();
    timer = setInterval(step, 120);
  }

  window.addEventListener("keydown", e => {
    const k = e.key.toLowerCase();
    const map = { arrowup: [0, -1], w: [0, -1], arrowdown: [0, 1], s: [0, 1], arrowleft: [-1, 0], a: [-1, 0], arrowright: [1, 0], d: [1, 0] };
    if (!map[k]) return;
    if (k.startsWith("arrow")) e.preventDefault();
    const [dx, dy] = map[k];
    if (dx !== -dir.x || dy !== -dir.y) nextDir = { x: dx, y: dy };
  });
  find("[data-restart]").onclick = reset;
  reset();""",
    ),
    "raycaster": (
        "Raycaster 3D",
        """<p>Offline retro 3D HTML5 Canvas DDA raycaster prototype (pure local JS math — not an AAA Unreal/GTA 3D engine). Use WASD or Arrow keys to move and turn, collect cyan beacons.</p>
      <div class="arena">
        <div class="hud" aria-live="polite">
          <span data-pos>Pos 1.5, 1.5</span>
          <span data-orbs>Orbs 0/3</span>
          <button type="button" data-restart>Restart</button>
        </div>
        <canvas width="640" height="360" aria-label="Raycaster 3D"></canvas>
        <output class="status" aria-live="polite">Explore the 3D corridor and collect all 3 beacons.</output>
      </div>""",
        """const canvas = find("canvas"), ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height;
  const posEl = find("[data-pos]"), orbEl = find("[data-orbs]"), out = find(".status");
  const MAP = [
    "11111111",
    "10000001",
    "10110101",
    "10000101",
    "10100001",
    "10101101",
    "10000001",
    "11111111",
  ];
  const keys = new Set();
  let px, py, ang, orbs, found, last, raf = null;

  function isWall(x, y) {
    const mx = Math.floor(x), my = Math.floor(y);
    return my < 0 || my >= MAP.length || mx < 0 || mx >= MAP[0].length || MAP[my][mx] === "1";
  }

  function reset() {
    px = 1.5; py = 1.5; ang = 0.25;
    orbs = [{ x: 6.5, y: 1.5, got: false }, { x: 4.5, y: 4.5, got: false }, { x: 6.5, y: 6.5, got: false }];
    found = 0; last = performance.now();
    out.value = "Explore the 3D corridor and collect all 3 beacons.";
    syncHud();
    if (!raf) raf = requestAnimationFrame(loop);
  }

  function syncHud() {
    posEl.textContent = "Pos " + px.toFixed(1) + ", " + py.toFixed(1);
    orbEl.textContent = "Orbs " + found + "/" + orbs.length;
  }

  function update(dt) {
    if (keys.has("arrowleft") || keys.has("a")) ang -= 2.2 * dt;
    if (keys.has("arrowright") || keys.has("d")) ang += 2.2 * dt;
    const step = ((keys.has("arrowup") || keys.has("w") ? 1 : 0) - (keys.has("arrowdown") || keys.has("s") ? 1 : 0)) * 2.6 * dt;
    if (step) {
      const nx = px + Math.cos(ang) * step, ny = py + Math.sin(ang) * step;
      if (!isWall(nx, py)) px = nx;
      if (!isWall(px, ny)) py = ny;
    }
    for (const o of orbs) {
      if (!o.got && Math.hypot(px - o.x, py - o.y) < 0.55) {
        o.got = true; found++;
        out.value = found === orbs.length ? "All 3 beacons collected! Click Restart to replay." : "Beacon collected (" + found + "/3)!";
      }
    }
    syncHud();
  }

  function draw() {
    const ceil = ctx.createLinearGradient(0, 0, 0, H / 2);
    ceil.addColorStop(0, "#0f172a"); ceil.addColorStop(1, "#1e293b");
    ctx.fillStyle = ceil; ctx.fillRect(0, 0, W, H / 2);
    const flr = ctx.createLinearGradient(0, H / 2, 0, H);
    flr.addColorStop(0, "#1f2937"); flr.addColorStop(1, "#090d16");
    ctx.fillStyle = flr; ctx.fillRect(0, H / 2, W, H / 2);

    const FOV = Math.PI / 3, COLS = 160, slice = W / COLS;
    for (let i = 0; i < COLS; i++) {
      const ray = ang - FOV / 2 + (i / COLS) * FOV;
      const dx = Math.cos(ray), dy = Math.sin(ray);
      let d = 0.05;
      while (d < 12 && !isWall(px + dx * d, py + dy * d)) d += 0.04;
      const perp = Math.max(0.1, d * Math.cos(ray - ang));
      const h = Math.min(H, H / perp);
      const shade = Math.max(35, Math.min(230, Math.round(235 - perp * 28)));
      ctx.fillStyle = "rgb(" + Math.round(shade * 0.35) + "," + Math.round(shade * 0.65) + "," + shade + ")";
      ctx.fillRect(i * slice, (H - h) / 2, slice + 1, h);
    }

    const mm = 12;
    ctx.fillStyle = "rgba(15,23,42,0.78)";
    ctx.fillRect(8, 8, MAP[0].length * mm, MAP.length * mm);
    for (let y = 0; y < MAP.length; y++) {
      for (let x = 0; x < MAP[y].length; x++) {
        if (MAP[y][x] === "1") { ctx.fillStyle = "#64748b"; ctx.fillRect(8 + x * mm, 8 + y * mm, mm - 1, mm - 1); }
      }
    }
    for (const o of orbs) {
      if (!o.got) { ctx.fillStyle = "#38bdf8"; ctx.fillRect(8 + o.x * mm - 3, 8 + o.y * mm - 3, 6, 6); }
    }
    ctx.fillStyle = "#4ade80";
    ctx.beginPath(); ctx.arc(8 + px * mm, 8 + py * mm, 3, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "#fde047"; ctx.beginPath();
    ctx.moveTo(8 + px * mm, 8 + py * mm);
    ctx.lineTo(8 + (px + Math.cos(ang) * 0.9) * mm, 8 + (py + Math.sin(ang) * 0.9) * mm);
    ctx.stroke();
  }

  function loop(now) {
    const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
    last = now; update(dt); draw();
    raf = requestAnimationFrame(loop);
  }

  window.addEventListener("keydown", e => {
    const k = e.key.toLowerCase();
    if (["arrowup", "arrowdown", "arrowleft", "arrowright"].includes(k)) e.preventDefault();
    keys.add(k);
  });
  window.addEventListener("keyup", e => { keys.delete(e.key.toLowerCase()); });
  find("[data-restart]").onclick = reset;
  reset();""",
    ),
    "kanban": (
        "Kanban Board",
        """<form class="bar" data-kform>
        <label>New task <input maxlength="120" required autocomplete="off" placeholder="Ship feature…"></label>
        <button type="submit">Add</button>
      </form>
      <div class="kanban">
        <div class="col" data-col="todo"><h3>To Do <span data-count>0</span></h3><div class="cards"></div></div>
        <div class="col" data-col="doing"><h3>In Progress <span data-count>0</span></h3><div class="cards"></div></div>
        <div class="col" data-col="done"><h3>Done <span data-count>0</span></h3><div class="cards"></div></div>
      </div>""",
        """const cols = ["todo", "doing", "done"];
  const lists = Object.fromEntries(cols.map(c => [c, find("[data-col='" + c + "'] .cards")]));
  const counts = Object.fromEntries(cols.map(c => [c, find("[data-col='" + c + "'] [data-count]")]));
  const form = find("[data-kform]"), input = find("input");

  function sync() {
    for (const c of cols) counts[c].textContent = String(lists[c].children.length);
  }

  function addCard(title, colKey) {
    const card = document.createElement("article");
    const h = document.createElement("h3"); h.textContent = title;
    const bar = document.createElement("div"); bar.className = "bar";
    const move = (label, dir) => {
      const btn = document.createElement("button"); btn.type = "button"; btn.textContent = label;
      btn.onclick = () => {
        const cur = cols.findIndex(c => lists[c].contains(card));
        const nxt = cur + dir;
        if (nxt >= 0 && nxt < cols.length) { lists[cols[nxt]].append(card); sync(); }
      };
      return btn;
    };
    const del = document.createElement("button"); del.type = "button"; del.textContent = "Remove";
    del.onclick = () => { card.remove(); sync(); };
    bar.append(move("←", -1), move("→", 1), del);
    card.append(h, bar);
    lists[colKey].append(card);
    sync();
  }

  form.onsubmit = e => {
    e.preventDefault();
    const val = input.value.trim();
    if (!val) return;
    addCard(val, "todo");
    input.value = "";
    input.focus();
  };
  addCard("Plan scope", "done");
  addCard("Build UI", "doing");
  addCard("Test app", "todo");""",
    ),
    "voxel": (
        "Voxel Craft 2D",
        """<p>Offline 2D HTML5 Canvas voxel/block sandbox prototype (not a 3D Java/Bedrock Minecraft engine). WASD/Arrows move & jump, Left-click mines, Right-click or E places, 1-5 picks block, auto-saves to localStorage.</p>
      <div class="arena">
        <div class="hud" aria-live="polite">
          <span data-block>1:Dirt</span>
          <span data-inv>Inv 12</span>
          <span data-day>Day</span>
          <button type="button" data-save>Save</button>
          <button type="button" data-restart>New World</button>
        </div>
        <canvas width="768" height="432" aria-label="Voxel Craft 2D Sandbox"></canvas>
        <output class="status" aria-live="polite">Click to mine, Right-click or E to place blocks, 1-5 to switch.</output>
      </div>""",
        """const canvas = find("canvas"), ctx = canvas.getContext("2d");
  const T = 24, COLS = canvas.width / T, ROWS = canvas.height / T;
  const BLOCKS = [
    { id: 1, name: "Dirt", color: "#8b5a2b", top: "#a16a38" },
    { id: 2, name: "Grass", color: "#7c5329", top: "#22c55e" },
    { id: 3, name: "Stone", color: "#64748b", top: "#94a3b8" },
    { id: 4, name: "Wood", color: "#92400e", top: "#b45309" },
    { id: 5, name: "Glow", color: "#eab308", top: "#fde047" }
  ];
  const STORE_KEY = "lia_voxel_2d_v1";
  const blkEl = find("[data-block]"), invEl = find("[data-inv]"), dayEl = find("[data-day]"), out = find(".status");
  const keys = new Set();
  let world = [], inv = { 1: 12, 2: 6, 3: 6, 4: 4, 5: 2 }, sel = 1;
  let player = { x: 100, y: 120, w: 16, h: 30, vx: 0, vy: 0, ground: false };
  let clock = 0, last = performance.now(), raf = null;

  function genWorld() {
    world = Array.from({ length: ROWS }, () => Array(COLS).fill(0));
    let h = 9;
    for (let x = 0; x < COLS; x++) {
      h = Math.max(6, Math.min(12, h + (Math.random() < 0.35 ? (Math.random() < 0.5 ? -1 : 1) : 0)));
      for (let y = h; y < ROWS; y++) {
        if (y === h) world[y][x] = 2;
        else if (y < h + 3) world[y][x] = 1;
        else world[y][x] = (Math.random() < 0.08 && y > h + 4) ? 5 : 3;
      }
      if (x > 2 && x < COLS - 3 && Math.random() < 0.14 && world[h - 1][x] === 0) {
        const th = 3;
        for (let ty = 1; ty <= th; ty++) if (h - ty >= 0) world[h - ty][x] = 4;
        for (let lx = -1; lx <= 1; lx++) for (let ly = th; ly <= th + 1; ly++) {
          if (h - ly >= 0 && x + lx >= 0 && x + lx < COLS && world[h - ly][x + lx] === 0) world[h - ly][x + lx] = 2;
        }
      }
    }
    player = { x: 6 * T, y: 2 * T, w: 16, h: 30, vx: 0, vy: 0, ground: false };
    inv = { 1: 12, 2: 6, 3: 6, 4: 4, 5: 2 };
    syncHud();
  }

  function loadWorld() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
      if (saved && Array.isArray(saved.world) && saved.world.length === ROWS) {
        world = saved.world;
        inv = saved.inv || inv;
        syncHud();
        return true;
      }
    } catch (_) {}
    return false;
  }

  function saveWorld() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify({ world, inv }));
      out.value = "World saved locally to browser storage.";
    } catch (_) {
      out.value = "Could not save world (storage unavailable).";
    }
  }

  function syncHud() {
    const b = BLOCKS[sel - 1];
    blkEl.textContent = sel + ":" + b.name;
    invEl.textContent = "Inv " + (inv[sel] || 0);
  }

  function solid(tx, ty) {
    if (tx < 0 || tx >= COLS || ty >= ROWS) return true;
    if (ty < 0) return false;
    return world[ty][tx] > 0;
  }

  function mineOrPlace(tx, ty, place) {
    if (tx < 0 || tx >= COLS || ty < 0 || ty >= ROWS) return;
    if (!place) {
      const id = world[ty][tx];
      if (id > 0) {
        world[ty][tx] = 0;
        inv[id] = (inv[id] || 0) + 1;
        out.value = "Mined " + BLOCKS[id - 1].name + ".";
        syncHud();
      }
    } else if (world[ty][tx] === 0 && (inv[sel] || 0) > 0) {
      world[ty][tx] = sel;
      inv[sel] -= 1;
      out.value = "Placed " + BLOCKS[sel - 1].name + ".";
      syncHud();
    }
  }

  function update(dt) {
    clock += dt;
    const isDay = Math.sin(clock * 0.08) >= -0.15;
    dayEl.textContent = isDay ? "Day" : "Night";
    const move = (keys.has("d") || keys.has("ArrowRight") ? 1 : 0) - (keys.has("a") || keys.has("ArrowLeft") ? 1 : 0);
    player.vx = move * 145;
    const nx = Math.max(0, Math.min(canvas.width - player.w, player.x + player.vx * dt));
    const txL = Math.floor(nx / T), txR = Math.floor((nx + player.w - 1) / T);
    const tyT = Math.floor(player.y / T), tyB = Math.floor((player.y + player.h - 1) / T);
    if (!solid(txL, tyT) && !solid(txR, tyT) && !solid(txL, tyB) && !solid(txR, tyB)) player.x = nx;

    if ((keys.has("w") || keys.has("ArrowUp") || keys.has(" ")) && player.ground) {
      player.vy = -310; player.ground = false;
    }
    player.vy = Math.min(520, player.vy + 780 * dt);
    const ny = player.y + player.vy * dt;
    const bxL = Math.floor(player.x / T), bxR = Math.floor((player.x + player.w - 1) / T);
    const byT = Math.floor(ny / T), byB = Math.floor((ny + player.h - 1) / T);
    if (player.vy >= 0 && (solid(bxL, byB) || solid(bxR, byB))) {
      player.y = byB * T - player.h; player.vy = 0; player.ground = true;
    } else if (player.vy < 0 && (solid(bxL, byT) || solid(bxR, byT))) {
      player.y = (byT + 1) * T; player.vy = 0;
    } else {
      player.y = Math.max(0, ny); player.ground = false;
    }
  }

  function draw() {
    const sky = Math.max(0, Math.min(1, Math.sin(clock * 0.08) * 0.5 + 0.5));
    const r = Math.round(15 + sky * 85), g = Math.round(23 + sky * 145), bl = Math.round(42 + sky * 195);
    ctx.fillStyle = "rgb(" + r + "," + g + "," + bl + ")";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    for (let y = 0; y < ROWS; y++) {
      for (let x = 0; x < COLS; x++) {
        const id = world[y][x];
        if (!id) continue;
        const b = BLOCKS[id - 1];
        ctx.fillStyle = b.color;
        ctx.fillRect(x * T, y * T, T, T);
        ctx.fillStyle = b.top;
        ctx.fillRect(x * T, y * T, T, 5);
        ctx.strokeStyle = "rgba(0,0,0,0.16)";
        ctx.strokeRect(x * T, y * T, T, T);
      }
    }
    ctx.fillStyle = "#38bdf8";
    ctx.fillRect(player.x, player.y + 8, player.w, player.h - 8);
    ctx.fillStyle = "#fde68a";
    ctx.fillRect(player.x + 2, player.y, player.w - 4, 10);
  }

  function loop(now) {
    const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
    last = now; update(dt); draw();
    raf = requestAnimationFrame(loop);
  }

  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("mousedown", e => {
    const rect = canvas.getBoundingClientRect();
    const tx = Math.floor(((e.clientX - rect.left) * (canvas.width / rect.width)) / T);
    const ty = Math.floor(((e.clientY - rect.top) * (canvas.height / rect.height)) / T);
    mineOrPlace(tx, ty, e.button === 2);
  });
  window.addEventListener("keydown", e => {
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", " "].includes(e.key)) e.preventDefault();
    if (["1", "2", "3", "4", "5"].includes(k)) { sel = Number(k); syncHud(); }
    if (k === "e") {
      const tx = Math.floor((player.x + player.w / 2) / T) + 1;
      const ty = Math.floor((player.y + player.h / 2) / T);
      mineOrPlace(tx, ty, true);
    }
    keys.add(k);
  });
  window.addEventListener("keyup", e => { keys.delete(e.key.length === 1 ? e.key.toLowerCase() : e.key); });
  find("[data-save]").onclick = saveWorld;
  find("[data-restart]").onclick = () => { genWorld(); out.value = "Generated a new world."; };
  if (!loadWorld()) genWorld();
  raf = requestAnimationFrame(loop);""",
    ),
}


def render_widget(name):
    label, markup, behavior = WIDGETS[name]
    html = f"""    <section id="{name}" class="widget">
      <h2>{label}</h2>
      {markup}
    </section>"""
    script = f"""(() => {{
  const root = document.getElementById("{name}");
  const find = selector => root.querySelector(selector);
  {behavior}
}})();"""
    return html, script
