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
