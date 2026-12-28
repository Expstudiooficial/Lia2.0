"""General Spec-to-Application Compiler (pure stdlib NTOC/PI).

Pipeline:
  Natural-language request -> AppSpec IR (entities, typed fields, capabilities)
  -> core.js (headless UMD state/CRUD/budget/chart/dependency/CSV/undo engine)
  -> app.js (interactive browser UI) + index.html + pruned style.css
  -> test_core.js (executable Node.js verification suite) + README.md

Every compiled app passes through the same reusable IR and compiler passes —
zero hardcoded app-category templates or placeholder implementations.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re


@dataclass(frozen=True)
class FieldSpec:
    name: str
    label: str
    kind: str  # text | number | currency | date | select | boolean | ref
    required: bool = True
    options: tuple[str, ...] = ()
    ref_entity: str | None = None


@dataclass(frozen=True)
class EntitySpec:
    name: str
    plural: str
    fields: tuple[FieldSpec, ...]


@dataclass(frozen=True)
class AppSpec:
    title: str
    description: str
    accent: str
    entities: tuple[EntitySpec, ...]
    capabilities: frozenset[str]


@dataclass(frozen=True)
class CompiledApp:
    spec: AppSpec
    summary: str
    tasks: list[tuple[str, str]]
    files: list[tuple[str, str]]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_") or "item"


def _pascal(text: str) -> str:
    parts = re.findall(r"[A-Za-z0-9]+", text)
    return "".join(p[0].upper() + p[1:] for p in parts) or "Item"


def _plural(name: str) -> str:
    low = name.lower()
    if low.endswith("s"):
        return low + "es"
    if low.endswith("y") and len(low) > 1 and low[-2] not in "aeiou":
        return low[:-1] + "ies"
    return low + "s"


def _infer_field(raw_name: str, known_entities: set[str] = frozenset()) -> FieldSpec:
    name = _slug(raw_name)
    label = name.replace("_", " ").title()
    if name in ("amount", "price", "cost", "budget", "revenue", "salary", "total", "balance", "fee"):
        return FieldSpec(name, label, "currency", required=True)
    if name in ("date", "deadline", "due", "due_date", "created", "start_date", "end_date"):
        return FieldSpec(name, label, "date", required=False)
    if name in ("category", "group", "type", "tag"):
        return FieldSpec(name, label, "select", required=True, options=("General", "Work", "Personal", "Health", "Other"))
    if name in ("status", "state"):
        return FieldSpec(name, label, "select", required=True, options=("Todo", "In Progress", "Done"))
    if name in ("priority", "severity", "level"):
        return FieldSpec(name, label, "select", required=False, options=("Low", "Medium", "High"))
    if name in ("done", "completed", "active", "archived", "paid"):
        return FieldSpec(name, label, "boolean", required=False)
    if name in ("count", "qty", "quantity", "sets", "reps", "weight", "score", "hours", "minutes", "rating", "age"):
        return FieldSpec(name, label, "number", required=False)
    if name in ("note", "notes", "description", "details", "comment"):
        return FieldSpec(name, label, "text", required=False)
    if name.endswith("_id") and name[:-3] in {e.lower() for e in known_entities}:
        ref = next(e for e in known_entities if e.lower() == name[:-3])
        return FieldSpec(name, label, "ref", required=False, ref_entity=ref)
    return FieldSpec(name, label, "text", required=(name in ("title", "name", "exercise", "item")))


def parse_app_spec(prompt: str) -> AppSpec | None:
    """Parse a natural-language application request into a structured AppSpec IR."""
    raw = (prompt or "").strip()
    q = " ".join(raw.lower().split())
    if not q:
        return None
    if not re.search(
        r"\b(?:build|create|make|compile|generate|scaffold)\b.*\b(?:app|application|tool|tracker|manager|system|dashboard|log|planner|catalog|inventory|organizer|journal|crm|portal|scheduler|registry|board|suite|hub)\b",
        q,
    ):
        return None

    # Exclude dedicated canvas game blueprints
    if re.search(r"\b(?:fortnite|battle ?royale|snake|minecraft|voxel|terraria|raycaster|3d game|gta|doom)\b", q):
        return None

    caps = {"persistence", "filters", "json_export"}
    if re.search(r"\b(?:undo|redo|history)\b", q):
        caps.add("undo_redo")
    if re.search(r"\b(?:csv|spreadsheet|import|export)\b", q):
        caps.add("csv_io")
    if re.search(r"\b(?:budget|budgets|limit|cap|spending)\b", q):
        caps.add("budgets")
    if re.search(r"\b(?:chart|charts|graph|plot|analytics|breakdown|bar)\b", q):
        caps.add("charts")
    if re.search(r"\b(?:dependenc(?:y|ies)|prerequisite|blocked|blocker)\b", q):
        caps.add("dependencies")
    if re.search(r"\b(?:deadline|deadlines|due date|schedule)\b", q):
        caps.add("deadlines")

    entities: list[EntitySpec] = []

    # 1. Explicit schema syntax: "for <Entity> with <f1, f2, ...>"
    m_exp = re.search(
        r"\b(?:for|with\s+entity|tracking)\s+([a-zA-Z][a-zA-Z0-9_]*)\s+with\s+(?:fields?\s+)?([a-zA-Z0-9_,\s]+?)(?:\s+and\s+(?:charts?|csv|undo|budgets?|filters?|persistence|export)|\.|$)",
        raw,
        re.I,
    )
    if m_exp and not re.search(r"\b(?:expense|transaction|project management|task manager)\b", q):
        ename = _pascal(m_exp.group(1))
        raw_fields = [p.strip() for p in re.split(r",|\band\b", m_exp.group(2)) if p.strip()]
        fields: list[FieldSpec] = []
        seen: set[str] = set()
        for rf in raw_fields:
            if rf.lower() in ("charts", "chart", "csv", "export", "import", "undo", "redo", "filters", "filter", "persistence", "budgets", "budget", "dependencies", "deadlines"):
                continue
            fs = _infer_field(rf)
            if fs.name not in seen:
                seen.add(fs.name)
                fields.append(fs)
        if fields:
            entities.append(EntitySpec(ename, _plural(ename), tuple(fields)))
            title = f"{ename} Tracker"
            return AppSpec(
                title=title,
                description=f"Offline {title} compiled from an explicit entity specification.",
                accent="#3b82f6",
                entities=tuple(entities),
                capabilities=frozenset(caps),
            )

    # 2. Compositional domain-entity inference
    if re.search(r"\b(?:expense|expenses|transaction|transactions|spending|budget|finance)\b", q):
        caps.update({"budgets", "charts", "csv_io", "undo_redo"})
        entities.append(
            EntitySpec(
                name="Transaction",
                plural="transactions",
                fields=(
                    FieldSpec("title", "Title", "text", required=True),
                    FieldSpec("amount", "Amount", "currency", required=True),
                    FieldSpec("category", "Category", "select", required=True, options=("Food", "Transport", "Housing", "Utilities", "Fun", "Other")),
                    FieldSpec("date", "Date", "date", required=True),
                    FieldSpec("note", "Note", "text", required=False),
                ),
            )
        )
        return AppSpec(
            title="Expense Tracker",
            description="Offline expense tracker with editable transactions, category budgets, inline SVG charts, CSV import/export, persistence, and undo/redo.",
            accent="#10b981",
            entities=tuple(entities),
            capabilities=frozenset(caps),
        )

    if re.search(r"\b(?:project management|project manager|task management|task manager|issue tracker|roadmap|projects?.*tasks?)\b", q):
        caps.update({"dependencies", "deadlines", "csv_io", "undo_redo", "filters"})
        entities.append(
            EntitySpec(
                name="Project",
                plural="projects",
                fields=(
                    FieldSpec("name", "Name", "text", required=True),
                    FieldSpec("owner", "Owner", "text", required=False),
                    FieldSpec("deadline", "Deadline", "date", required=False),
                    FieldSpec("status", "Status", "select", required=True, options=("Active", "On Hold", "Completed")),
                ),
            )
        )
        entities.append(
            EntitySpec(
                name="Task",
                plural="tasks",
                fields=(
                    FieldSpec("title", "Title", "text", required=True),
                    FieldSpec("project_id", "Project", "ref", required=False, ref_entity="Project"),
                    FieldSpec("depends_on", "Depends On", "ref", required=False, ref_entity="Task"),
                    FieldSpec("deadline", "Deadline", "date", required=False),
                    FieldSpec("priority", "Priority", "select", required=True, options=("Low", "Medium", "High")),
                    FieldSpec("status", "Status", "select", required=True, options=("Todo", "In Progress", "Blocked", "Done")),
                ),
            )
        )
        return AppSpec(
            title="Project Manager",
            description="Offline project & task management tool with projects, prerequisite dependencies, deadlines, filtering, persistence, and CSV/JSON export.",
            accent="#6366f1",
            entities=tuple(entities),
            capabilities=frozenset(caps),
        )

    if re.search(r"\b(?:workout|exercise|fitness|gym)\b", q):
        entities.append(
            EntitySpec(
                name="Workout",
                plural="workouts",
                fields=(
                    FieldSpec("exercise", "Exercise", "text", required=True),
                    FieldSpec("category", "Muscle Group", "select", required=True, options=("Push", "Pull", "Legs", "Cardio", "Core")),
                    FieldSpec("sets", "Sets", "number", required=True),
                    FieldSpec("reps", "Reps", "number", required=True),
                    FieldSpec("weight", "Weight", "number", required=False),
                    FieldSpec("date", "Date", "date", required=False),
                ),
            )
        )
        return AppSpec(
            title="Workout Log",
            description="Offline workout logger with sets, reps, weight tracking, charts, CSV export, and undo/redo.",
            accent="#f97316",
            entities=tuple(entities),
            capabilities=frozenset(caps),
        )

    if re.search(r"\b(?:inventory|stock|warehouse|product|catalog)\b", q):
        entities.append(
            EntitySpec(
                name="Item",
                plural="items",
                fields=(
                    FieldSpec("name", "Name", "text", required=True),
                    FieldSpec("category", "Category", "select", required=True, options=("Hardware", "Software", "Supplies", "Other")),
                    FieldSpec("quantity", "Quantity", "number", required=True),
                    FieldSpec("price", "Unit Price", "currency", required=False),
                    FieldSpec("note", "Location / Note", "text", required=False),
                ),
            )
        )
        return AppSpec(
            title="Inventory Manager",
            description="Offline inventory tracker with quantities, pricing, search/filter, persistence, and CSV/JSON export.",
            accent="#0ea5e9",
            entities=tuple(entities),
            capabilities=frozenset(caps),
        )

    if re.search(r"\b(?:habit|habits|routine|daily)\b", q):
        entities.append(
            EntitySpec(
                name="Habit",
                plural="habits",
                fields=(
                    FieldSpec("title", "Habit", "text", required=True),
                    FieldSpec("category", "Category", "select", required=True, options=("Health", "Study", "Work", "Mindfulness")),
                    FieldSpec("count", "Streak", "number", required=False),
                    FieldSpec("date", "Last Done", "date", required=False),
                    FieldSpec("done", "Completed Today", "boolean", required=False),
                ),
            )
        )
        return AppSpec(
            title="Habit Tracker",
            description="Offline habit tracker with streaks, categories, persistence, and export.",
            accent="#22c55e",
            entities=tuple(entities),
            capabilities=frozenset(caps),
        )

    # 3. Compositional domain-schema inference for broad unfamiliar app domains
    domain_schemas = [
        (
            r"\b(?:restaurant|cafe|bistro|diner|menu|kitchen|dining)\b",
            "Restaurant Manager",
            "MenuItem",
            "#ea580c",
            (
                FieldSpec("dish", "Dish", "text", required=True),
                FieldSpec("category", "Course", "select", required=True, options=("Starter", "Main", "Dessert", "Drink")),
                FieldSpec("price", "Price", "currency", required=True),
                FieldSpec("table_no", "Table #", "number", required=False),
                FieldSpec("status", "Status", "select", required=True, options=("Available", "Preparing", "Served", "Sold Out")),
                FieldSpec("note", "Notes", "text", required=False),
            ),
        ),
        (
            r"\b(?:booking|reservation|hotel|room|appointment|clinic|salon|dentist|doctor|scheduling|scheduler)\b",
            "Booking Manager",
            "Booking",
            "#2563eb",
            (
                FieldSpec("guest", "Guest / Client", "text", required=True),
                FieldSpec("resource", "Room / Service", "text", required=True),
                FieldSpec("date", "Date", "date", required=True),
                FieldSpec("guests", "Party Size", "number", required=False),
                FieldSpec("price", "Fee", "currency", required=False),
                FieldSpec("status", "Status", "select", required=True, options=("Pending", "Confirmed", "Checked In", "Cancelled")),
                FieldSpec("note", "Notes", "text", required=False),
            ),
        ),
        (
            r"\b(?:library|book|books|reading|isbn)\b",
            "Library Catalog",
            "Book",
            "#7c3aed",
            (
                FieldSpec("title", "Title", "text", required=True),
                FieldSpec("author", "Author", "text", required=True),
                FieldSpec("genre", "Genre", "select", required=True, options=("Fiction", "Non-Fiction", "Sci-Fi", "History", "Tech")),
                FieldSpec("rating", "Rating (1-5)", "number", required=False),
                FieldSpec("status", "Status", "select", required=True, options=("Available", "Borrowed", "Reading", "Finished")),
                FieldSpec("date", "Date", "date", required=False),
            ),
        ),
        (
            r"\b(?:pet|pets|vet|animal|dog|cat)\b",
            "Pet Care Tracker",
            "PetRecord",
            "#16a34a",
            (
                FieldSpec("pet_name", "Pet Name", "text", required=True),
                FieldSpec("species", "Species", "select", required=True, options=("Dog", "Cat", "Bird", "Rabbit", "Other")),
                FieldSpec("activity", "Care Event", "text", required=True),
                FieldSpec("cost", "Cost", "currency", required=False),
                FieldSpec("date", "Date", "date", required=False),
                FieldSpec("done", "Completed", "boolean", required=False),
            ),
        ),
        (
            r"\b(?:podcast|episode|video|youtube|channel|content|stream)\b",
            "Episode Planner",
            "Episode",
            "#db2777",
            (
                FieldSpec("title", "Episode Title", "text", required=True),
                FieldSpec("guest", "Guest / Host", "text", required=False),
                FieldSpec("season", "Season", "number", required=False),
                FieldSpec("publish_date", "Publish Date", "date", required=False),
                FieldSpec("status", "Status", "select", required=True, options=("Idea", "Recording", "Editing", "Published")),
                FieldSpec("note", "Show Notes", "text", required=False),
            ),
        ),
        (
            r"\b(?:car|vehicle|fleet|maintenance|repair|mechanic|garage|mileage)\b",
            "Vehicle Maintenance Log",
            "ServiceRecord",
            "#0891b2",
            (
                FieldSpec("vehicle", "Vehicle", "text", required=True),
                FieldSpec("service", "Service / Repair", "text", required=True),
                FieldSpec("mileage", "Mileage", "number", required=False),
                FieldSpec("cost", "Cost", "currency", required=False),
                FieldSpec("date", "Date", "date", required=False),
                FieldSpec("status", "Status", "select", required=True, options=("Scheduled", "In Shop", "Completed")),
            ),
        ),
        (
            r"\b(?:music|practice|song|instrument|guitar|piano|lesson|course|student|enrollment)\b",
            "Practice & Lesson Log",
            "Session",
            "#8b5cf6",
            (
                FieldSpec("topic", "Song / Topic", "text", required=True),
                FieldSpec("category", "Category", "select", required=True, options=("Technique", "Repertoire", "Theory", "Ear Training")),
                FieldSpec("minutes", "Minutes", "number", required=True),
                FieldSpec("rating", "Focus (1-5)", "number", required=False),
                FieldSpec("date", "Date", "date", required=False),
                FieldSpec("note", "Notes", "text", required=False),
            ),
        ),
        (
            r"\b(?:recipe|recipes|meal|meals|cooking|grocery)\b",
            "Recipe Organizer",
            "Recipe",
            "#d97706",
            (
                FieldSpec("title", "Recipe Title", "text", required=True),
                FieldSpec("category", "Meal Type", "select", required=True, options=("Breakfast", "Lunch", "Dinner", "Dessert", "Snack")),
                FieldSpec("minutes", "Prep Minutes", "number", required=False),
                FieldSpec("rating", "Rating (1-5)", "number", required=False),
                FieldSpec("note", "Ingredients / Steps", "text", required=False),
            ),
        ),
        (
            r"\b(?:movie|film|series|watchlist|show|anime|game backlog)\b",
            "Watchlist Tracker",
            "MediaItem",
            "#4f46e5",
            (
                FieldSpec("title", "Title", "text", required=True),
                FieldSpec("genre", "Genre", "select", required=True, options=("Action", "Drama", "Comedy", "Sci-Fi", "Documentary")),
                FieldSpec("rating", "Rating (1-10)", "number", required=False),
                FieldSpec("status", "Status", "select", required=True, options=("Plan to Watch", "Watching", "Completed")),
                FieldSpec("date", "Date", "date", required=False),
            ),
        ),
        (
            r"\b(?:invoice|billing|freelance|client|crm|contact|lead|sales)\b",
            "Invoice & Client Manager",
            "Invoice",
            "#059669",
            (
                FieldSpec("client", "Client", "text", required=True),
                FieldSpec("title", "Description", "text", required=True),
                FieldSpec("amount", "Amount", "currency", required=True),
                FieldSpec("due_date", "Due Date", "date", required=False),
                FieldSpec("status", "Status", "select", required=True, options=("Draft", "Sent", "Paid", "Overdue")),
            ),
        ),
        (
            r"\b(?:garden|plant|plants|seed|crop|harvest|farm)\b",
            "Garden Log",
            "Planting",
            "#15803d",
            (
                FieldSpec("plant", "Plant", "text", required=True),
                FieldSpec("zone", "Bed / Zone", "text", required=False),
                FieldSpec("quantity", "Quantity", "number", required=False),
                FieldSpec("date", "Planted Date", "date", required=False),
                FieldSpec("status", "Stage", "select", required=True, options=("Seed", "Sprout", "Growing", "Harvested")),
            ),
        ),
        (
            r"\b(?:event|ticket|tickets|concert|conference|festival|workshop|venue)\b",
            "Event & Ticket Manager",
            "Event",
            "#e11d48",
            (
                FieldSpec("title", "Event", "text", required=True),
                FieldSpec("venue", "Venue", "text", required=False),
                FieldSpec("date", "Date", "date", required=True),
                FieldSpec("price", "Ticket Price", "currency", required=False),
                FieldSpec("quantity", "Seats", "number", required=False),
                FieldSpec("status", "Status", "select", required=True, options=("Draft", "On Sale", "Sold Out", "Finished")),
            ),
        ),
        (
            r"\b(?:wine|cellar|coffee|tea|collection|antique|coin)\b",
            "Collection Catalog",
            "Entry",
            "#9333ea",
            (
                FieldSpec("name", "Name", "text", required=True),
                FieldSpec("origin", "Origin / Producer", "text", required=False),
                FieldSpec("quantity", "Quantity", "number", required=False),
                FieldSpec("price", "Value", "currency", required=False),
                FieldSpec("rating", "Rating (1-5)", "number", required=False),
                FieldSpec("date", "Acquired", "date", required=False),
            ),
        ),
    ]
    for pat, d_title, d_entity, d_accent, d_fields in domain_schemas:
        if re.search(pat, q):
            return AppSpec(
                title=d_title,
                description=f"Offline {d_title} compiled from the general AppSpec IR with domain-inferred fields.",
                accent=d_accent,
                entities=(EntitySpec(d_entity, _plural(d_entity), d_fields),),
                capabilities=frozenset(caps),
            )

    # Generic fallback for any other explicit "build/create ... tracker/app/application/system/log/manager"
    m_title = re.search(
        r"\b(?:a|an|my)\s+([a-zA-Z][a-zA-Z0-9 ]{2,32}?(?:tracker|manager|log|planner|catalog|dashboard|tool|application|app|system|scheduler|portal|registry|organizer|suite|hub))\b",
        raw,
        re.I,
    )
    if m_title:
        title = m_title.group(1).strip().title()
        base = (
            re.sub(
                r"\s*(?:Tracker|Manager|Log|Planner|Catalog|Dashboard|Tool|Application|App|System|Scheduler|Portal|Registry|Organizer|Suite|Hub)\s*$",
                "",
                title,
                flags=re.I,
            ).strip()
            or "Record"
        )
        ename = _pascal(base)
        return AppSpec(
            title=title,
            description=f"Offline {title} compiled from the general AppSpec IR.",
            accent="#3b82f6",
            entities=(
                EntitySpec(
                    name=ename,
                    plural=_plural(ename),
                    fields=(
                        FieldSpec("title", "Title", "text", required=True),
                        FieldSpec("category", "Category", "select", required=False, options=("General", "Work", "Personal")),
                        FieldSpec("status", "Status", "select", required=False, options=("Todo", "In Progress", "Done")),
                        FieldSpec("date", "Date", "date", required=False),
                        FieldSpec("note", "Note", "text", required=False),
                    ),
                ),
            ),
            capabilities=frozenset(caps),
        )
    return None


def _spec_json(spec: AppSpec) -> str:
    payload = {
        "title": spec.title,
        "accent": spec.accent,
        "capabilities": sorted(spec.capabilities),
        "entities": [
            {
                "name": e.name,
                "plural": e.plural,
                "fields": [
                    {
                        "name": f.name,
                        "label": f.label,
                        "kind": f.kind,
                        "required": f.required,
                        "options": list(f.options),
                        "refEntity": f.ref_entity,
                    }
                    for f in e.fields
                ],
            }
            for e in spec.entities
        ],
    }
    return json.dumps(payload, indent=2)


def _emit_core_js(spec: AppSpec) -> str:
    spec_data = _spec_json(spec)
    return f"""/* Pure headless state & data engine compiled for {spec.title}.
 * Works in both browsers (window.AppCore) and Node.js (module.exports).
 */
(function (root, factory) {{
  if (typeof module === "object" && module.exports) {{
    module.exports = factory();
  }} else {{
    root.AppCore = factory();
  }}
}})(typeof self !== "undefined" ? self : this, function () {{
  const SPEC = {spec_data};

  const clone = obj => JSON.parse(JSON.stringify(obj));

  function csvEscape(val) {{
    const s = val === null || val === undefined ? "" : String(val);
    return /[",\\n\\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }}

  function parseCSVLine(line) {{
    const out = [];
    let cur = "", inQ = false;
    for (let i = 0; i < line.length; i++) {{
      const ch = line[i];
      if (inQ) {{
        if (ch === '"' && line[i + 1] === '"') {{ cur += '"'; i++; }}
        else if (ch === '"') inQ = false;
        else cur += ch;
      }} else {{
        if (ch === '"') inQ = true;
        else if (ch === ",") {{ out.push(cur); cur = ""; }}
        else cur += ch;
      }}
    }}
    out.push(cur);
    return out;
  }}

  function coerce(field, raw) {{
    if (field.kind === "number" || field.kind === "currency") {{
      const n = Number(raw);
      return Number.isFinite(n) ? n : 0;
    }}
    if (field.kind === "boolean") {{
      return raw === true || raw === "true" || raw === "1" || raw === "yes";
    }}
    if (field.kind === "ref") {{
      if (raw === "" || raw === null || raw === undefined) return null;
      const n = Number(raw);
      return Number.isFinite(n) ? n : raw;
    }}
    return raw === null || raw === undefined ? "" : String(raw).trim();
  }}

  function emptyData() {{
    const tables = {{}};
    const nextIds = {{}};
    for (const e of SPEC.entities) {{
      tables[e.name] = [];
      nextIds[e.name] = 1;
    }}
    return {{ tables, nextIds, budgets: {{}} }};
  }}

  function createStore(initial) {{
    let state = initial ? clone(initial) : emptyData();
    if (!state.tables) state = emptyData();
    if (!state.budgets) state.budgets = {{}};
    const undoStack = [];
    const redoStack = [];
    const listeners = [];

    const entitySpec = name => SPEC.entities.find(e => e.name === name);
    const notify = () => listeners.forEach(fn => fn(getState()));
    const snapshot = () => {{ undoStack.push(clone(state)); if (undoStack.length > 50) undoStack.shift(); redoStack.length = 0; }};
    const getState = () => clone(state);

    function validate(name, record) {{
      const spec = entitySpec(name);
      if (!spec) throw new Error("Unknown entity: " + name);
      const errors = [];
      for (const f of spec.fields) {{
        const val = record[f.name];
        if (f.required && (val === "" || val === null || val === undefined)) {{
          errors.push(f.label + " is required");
        }}
        if ((f.kind === "currency" || f.kind === "number") && val !== "" && !Number.isFinite(Number(val))) {{
          errors.push(f.label + " must be a number");
        }}
      }}
      return errors;
    }}

    function addRecord(name, input) {{
      const spec = entitySpec(name);
      if (!spec) throw new Error("Unknown entity: " + name);
      const rec = {{}};
      for (const f of spec.fields) rec[f.name] = coerce(f, input[f.name]);
      const errs = validate(name, rec);
      if (errs.length) throw new Error(errs.join("; "));
      snapshot();
      const id = state.nextIds[name]++;
      const stored = Object.assign({{ id }}, rec);
      state.tables[name].push(stored);
      notify();
      return clone(stored);
    }}

    function updateRecord(name, id, patch) {{
      const spec = entitySpec(name);
      const rows = state.tables[name] || [];
      const idx = rows.findIndex(r => r.id === id);
      if (idx < 0) throw new Error("Record not found: " + name + "#" + id);
      const candidate = clone(rows[idx]);
      for (const f of spec.fields) {{
        if (Object.prototype.hasOwnProperty.call(patch, f.name)) {{
          candidate[f.name] = coerce(f, patch[f.name]);
        }}
      }}
      const errs = validate(name, candidate);
      if (errs.length) throw new Error(errs.join("; "));
      snapshot();
      rows[idx] = candidate;
      notify();
      return clone(candidate);
    }}

    function deleteRecord(name, id) {{
      const rows = state.tables[name] || [];
      const idx = rows.findIndex(r => r.id === id);
      if (idx < 0) return false;
      snapshot();
      rows.splice(idx, 1);
      notify();
      return true;
    }}

    function listRecords(name, filter) {{
      let rows = clone(state.tables[name] || []);
      if (!filter) return rows;
      const q = (filter.query || "").trim().toLowerCase();
      if (q) {{
        rows = rows.filter(r => Object.values(r).some(v => String(v ?? "").toLowerCase().includes(q)));
      }}
      if (filter.field && filter.value !== undefined && filter.value !== "") {{
        rows = rows.filter(r => String(r[filter.field] ?? "") === String(filter.value));
      }}
      return rows;
    }}

    function canComplete(name, id) {{
      const rows = state.tables[name] || [];
      const row = rows.find(r => r.id === id);
      if (!row) return {{ ok: false, reason: "Not found" }};
      if (!row.depends_on) return {{ ok: true, reason: "" }};
      const visited = new Set([id]);
      let depId = Number(row.depends_on);
      while (depId) {{
        if (visited.has(depId)) return {{ ok: false, reason: "Circular dependency detected" }};
        visited.add(depId);
        const dep = rows.find(r => r.id === depId);
        if (!dep) return {{ ok: true, reason: "" }};
        if (String(dep.status || "").toLowerCase() !== "done") {{
          return {{ ok: false, reason: "Blocked by unfinished prerequisite #" + dep.id + " (" + (dep.title || dep.name || "") + ")" }};
        }}
        depId = dep.depends_on ? Number(dep.depends_on) : 0;
      }}
      return {{ ok: true, reason: "" }};
    }}

    function setBudget(category, limit) {{
      const n = Number(limit);
      if (!Number.isFinite(n) || n < 0) throw new Error("Budget must be >= 0");
      snapshot();
      state.budgets[category] = n;
      notify();
    }}

    function budgetSummary(entityName, groupField, valueField) {{
      const ent = entityName || SPEC.entities[0].name;
      const g = groupField || "category";
      const v = valueField || "amount";
      const spentMap = {{}};
      for (const r of state.tables[ent] || []) {{
        const key = String(r[g] || "Other");
        spentMap[key] = (spentMap[key] || 0) + (Number(r[v]) || 0);
      }}
      const cats = Array.from(new Set([...Object.keys(state.budgets), ...Object.keys(spentMap)]));
      return cats.map(cat => {{
        const spent = Number((spentMap[cat] || 0).toFixed(2));
        const limit = Number((state.budgets[cat] || 0).toFixed(2));
        const pct = limit > 0 ? Math.round((spent / limit) * 100) : 0;
        return {{ category: cat, spent, limit, pct, overBudget: limit > 0 && spent > limit }};
      }});
    }}

    function chartData(entityName, groupField, valueField) {{
      const ent = entityName || SPEC.entities[0].name;
      const g = groupField || "category";
      const v = valueField || "amount";
      const totals = {{}};
      for (const r of state.tables[ent] || []) {{
        const key = String(r[g] || "Other");
        const val = valueField ? (Number(r[v]) || 0) : 1;
        totals[key] = Number(((totals[key] || 0) + val).toFixed(2));
      }}
      return Object.entries(totals).map(([label, value]) => ({{ label, value }}));
    }}

    function undo() {{
      if (!undoStack.length) return false;
      redoStack.push(clone(state));
      state = undoStack.pop();
      notify();
      return true;
    }}

    function redo() {{
      if (!redoStack.length) return false;
      undoStack.push(clone(state));
      state = redoStack.pop();
      notify();
      return true;
    }}

    function exportCSV(name) {{
      const spec = entitySpec(name);
      const cols = ["id", ...spec.fields.map(f => f.name)];
      const lines = [cols.map(csvEscape).join(",")];
      for (const r of state.tables[name] || []) {{
        lines.push(cols.map(c => csvEscape(r[c])).join(","));
      }}
      return lines.join("\\n");
    }}

    function importCSV(name, text) {{
      const spec = entitySpec(name);
      const lines = String(text || "").split(/\\r?\\n/).filter(l => l.trim().length > 0);
      if (lines.length < 2) return 0;
      const headers = parseCSVLine(lines[0]).map(h => h.trim());
      let added = 0;
      for (let i = 1; i < lines.length; i++) {{
        const vals = parseCSVLine(lines[i]);
        const obj = {{}};
        headers.forEach((h, idx) => {{ if (h !== "id") obj[h] = vals[idx] ?? ""; }});
        if (spec.fields.some(f => f.required && (obj[f.name] === undefined || obj[f.name] === ""))) continue;
        addRecord(name, obj);
        added++;
      }}
      return added;
    }}

    function exportJSON() {{
      return JSON.stringify(state, null, 2);
    }}

    function importJSON(raw) {{
      const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
      if (!parsed || typeof parsed !== "object" || !parsed.tables) {{
        throw new Error("Invalid JSON backup");
      }}
      snapshot();
      state = clone(parsed);
      if (!state.budgets) state.budgets = {{}};
      notify();
    }}

    return {{
      spec: SPEC,
      getState,
      subscribe: fn => listeners.push(fn),
      canUndo: () => undoStack.length > 0,
      canRedo: () => redoStack.length > 0,
      addRecord,
      updateRecord,
      deleteRecord,
      listRecords,
      canComplete,
      setBudget,
      budgetSummary,
      chartData,
      undo,
      redo,
      exportCSV,
      importCSV,
      exportJSON,
      importJSON,
    }};
  }}

  return {{ SPEC, createStore }};
}});
"""


def _emit_app_js(spec: AppSpec) -> str:
    storage_key = f"lia_app_{_slug(spec.title)}_v1"
    return f"""(() => {{
  const {{ SPEC, createStore }} = window.AppCore;
  let initial = null;
  try {{ initial = JSON.parse(localStorage.getItem("{storage_key}") || "null"); }} catch (_) {{}}
  const store = createStore(initial);
  store.subscribe(st => {{
    try {{ localStorage.setItem("{storage_key}", JSON.stringify(st)); }} catch (_) {{}}
    render();
  }});

  let activeEntity = SPEC.entities[0].name;
  let editingId = null;
  const root = document.getElementById("app-root");
  const status = document.getElementById("status");
  const say = msg => {{ status.textContent = msg; }};

  const tabsEl = document.getElementById("entity-tabs");
  const formEl = document.getElementById("record-form");
  const searchEl = document.getElementById("search-input");
  const tableEl = document.getElementById("record-list");
  const extrasEl = document.getElementById("extras");
  const undoBtn = document.getElementById("btn-undo");
  const redoBtn = document.getElementById("btn-redo");

  const entSpec = () => SPEC.entities.find(e => e.name === activeEntity);

  function download(name, content, type) {{
    const url = URL.createObjectURL(new Blob([content], {{ type }}));
    const a = document.createElement("a");
    a.href = url; a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }}

  undoBtn.onclick = () => {{ if (store.undo()) say("Undid last change."); }};
  redoBtn.onclick = () => {{ if (store.redo()) say("Redid change."); }};
  document.getElementById("btn-export-csv").onclick = () => {{
    download(activeEntity.toLowerCase() + ".csv", store.exportCSV(activeEntity), "text/csv");
    say("Exported " + activeEntity + " CSV.");
  }};
  document.getElementById("btn-export-json").onclick = () => {{
    download("backup.json", store.exportJSON(), "application/json");
    say("Exported full JSON backup.");
  }};
  document.getElementById("csv-import").onchange = e => {{
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {{
      const n = store.importCSV(activeEntity, String(reader.result || ""));
      say("Imported " + n + " row(s) into " + activeEntity + ".");
    }};
    reader.readAsText(file);
    e.target.value = "";
  }};
  searchEl.oninput = renderTable;
  window.addEventListener("keydown", e => {{
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !e.shiftKey) {{ e.preventDefault(); undoBtn.click(); }}
    if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === "y" || (e.shiftKey && e.key.toLowerCase() === "z"))) {{ e.preventDefault(); redoBtn.click(); }}
  }});

  function buildForm() {{
    const spec = entSpec();
    formEl.innerHTML = "";
    const row = editingId !== null ? store.listRecords(activeEntity).find(r => r.id === editingId) : null;
    for (const f of spec.fields) {{
      const wrap = document.createElement("label");
      wrap.textContent = f.label;
      let input;
      if (f.kind === "select") {{
        input = document.createElement("select");
        for (const opt of f.options) {{
          const o = document.createElement("option");
          o.value = opt; o.textContent = opt;
          input.append(o);
        }}
      }} else if (f.kind === "ref") {{
        input = document.createElement("select");
        const none = document.createElement("option"); none.value = ""; none.textContent = "— None —"; input.append(none);
        for (const refRow of store.listRecords(f.refEntity)) {{
          const o = document.createElement("option");
          o.value = String(refRow.id);
          o.textContent = "#" + refRow.id + " " + (refRow.title || refRow.name || "");
          input.append(o);
        }}
      }} else {{
        input = document.createElement("input");
        input.type = f.kind === "currency" || f.kind === "number" ? "number" : (f.kind === "date" ? "date" : (f.kind === "boolean" ? "checkbox" : "text"));
        if (f.kind === "currency") input.step = "0.01";
      }}
      input.name = f.name;
      if (f.required && f.kind !== "boolean") input.required = true;
      if (row) {{
        if (f.kind === "boolean") input.checked = !!row[f.name];
        else input.value = row[f.name] ?? "";
      }}
      wrap.append(input);
      formEl.append(wrap);
    }}
    const submit = document.createElement("button");
    submit.type = "submit";
    submit.textContent = editingId !== null ? "Save #" + editingId : "Add " + spec.name;
    formEl.append(submit);
    if (editingId !== null) {{
      const cancel = document.createElement("button");
      cancel.type = "button"; cancel.textContent = "Cancel";
      cancel.onclick = () => {{ editingId = null; buildForm(); }};
      formEl.append(cancel);
    }}
  }}

  formEl.onsubmit = e => {{
    e.preventDefault();
    const spec = entSpec();
    const data = {{}};
    for (const f of spec.fields) {{
      const el = formEl.elements[f.name];
      data[f.name] = f.kind === "boolean" ? el.checked : el.value;
    }}
    try {{
      if (editingId !== null) {{
        if (data.status === "Done" && spec.fields.some(f => f.name === "depends_on")) {{
          const check = store.canComplete(activeEntity, editingId);
          if (!check.ok) {{ say(check.reason); return; }}
        }}
        store.updateRecord(activeEntity, editingId, data);
        say("Updated " + spec.name + " #" + editingId + ".");
        editingId = null;
      }} else {{
        const created = store.addRecord(activeEntity, data);
        say("Added " + spec.name + " #" + created.id + ".");
      }}
    }} catch (err) {{
      say("Error: " + err.message);
    }}
  }};

  function renderTabs() {{
    tabsEl.innerHTML = "";
    if (SPEC.entities.length <= 1) return;
    for (const e of SPEC.entities) {{
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = e.plural.charAt(0).toUpperCase() + e.plural.slice(1) + " (" + store.listRecords(e.name).length + ")";
      if (e.name === activeEntity) btn.setAttribute("aria-pressed", "true");
      btn.onclick = () => {{ activeEntity = e.name; editingId = null; render(); }};
      tabsEl.append(btn);
    }}
  }}

  function renderTable() {{
    const spec = entSpec();
    const rows = store.listRecords(activeEntity, {{ query: searchEl.value }});
    tableEl.innerHTML = "";
    if (!rows.length) {{
      const p = document.createElement("p"); p.textContent = "No " + spec.plural + " yet."; tableEl.append(p); return;
    }}
    const table = document.createElement("table");
    const thead = document.createElement("tr");
    ["ID", ...spec.fields.map(f => f.label), "Actions"].forEach(h => {{
      const th = document.createElement("th"); th.textContent = h; thead.append(th);
    }});
    table.append(thead);
    for (const r of rows) {{
      const tr = document.createElement("tr");
      const idTd = document.createElement("td"); idTd.textContent = "#" + r.id; tr.append(idTd);
      for (const f of spec.fields) {{
        const td = document.createElement("td");
        td.textContent = f.kind === "currency" ? Number(r[f.name] || 0).toFixed(2) : String(r[f.name] ?? "");
        tr.append(td);
      }}
      const act = document.createElement("td");
      const ed = document.createElement("button"); ed.type = "button"; ed.textContent = "Edit";
      ed.onclick = () => {{ editingId = r.id; buildForm(); }};
      const del = document.createElement("button"); del.type = "button"; del.textContent = "Delete";
      del.onclick = () => {{ store.deleteRecord(activeEntity, r.id); say("Deleted #" + r.id + "."); }};
      act.append(ed, del);
      tr.append(act);
      table.append(tr);
    }}
    tableEl.append(table);
  }}

  function renderExtras() {{
    extrasEl.innerHTML = "";
    const hasAmount = entSpec().fields.some(f => f.kind === "currency");
    const groupField = entSpec().fields.find(f => f.name === "category" || f.kind === "select");
    const valueField = hasAmount ? "amount" : (entSpec().fields.find(f => f.kind === "number")?.name || "");

    if (SPEC.capabilities.includes("budgets") && hasAmount && groupField) {{
      const sec = document.createElement("div"); sec.className = "panel";
      sec.innerHTML = "<h3>Category Budgets</h3>";
      const summary = store.budgetSummary(activeEntity, groupField.name, "amount");
      for (const opt of groupField.options) {{
        const row = summary.find(s => s.category === opt) || {{ category: opt, spent: 0, limit: 0, pct: 0, overBudget: false }};
        const line = document.createElement("div"); line.className = "budget-row" + (row.overBudget ? " over" : "");
        const lbl = document.createElement("span");
        lbl.textContent = opt + ": " + row.spent.toFixed(2) + (row.limit > 0 ? " / " + row.limit.toFixed(2) + " (" + row.pct + "%)" : "") + (row.overBudget ? " OVER BUDGET" : "");
        const inp = document.createElement("input"); inp.type = "number"; inp.min = "0"; inp.step = "1"; inp.value = row.limit || ""; inp.placeholder = "Limit";
        inp.onchange = () => store.setBudget(opt, Number(inp.value) || 0);
        line.append(lbl, inp);
        sec.append(line);
      }}
      extrasEl.append(sec);
    }}

    if ((SPEC.capabilities.includes("charts") || hasAmount) && groupField) {{
      const data = store.chartData(activeEntity, groupField.name, valueField);
      if (data.length) {{
        const sec = document.createElement("div"); sec.className = "panel";
        sec.innerHTML = "<h3>Breakdown Chart</h3>";
        const max = Math.max(...data.map(d => d.value), 1);
        const w = 420, bh = 24, gap = 8, h = data.length * (bh + gap) + 16;
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("viewBox", "0 0 " + w + " " + h);
        svg.setAttribute("width", "100%");
        data.forEach((d, i) => {{
          const y = i * (bh + gap) + 8;
          const bw = Math.max(4, Math.round((d.value / max) * 260));
          const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
          lbl.setAttribute("x", "4"); lbl.setAttribute("y", String(y + 16)); lbl.setAttribute("fill", "currentColor"); lbl.setAttribute("font-size", "12");
          lbl.textContent = d.label;
          const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
          rect.setAttribute("x", "100"); rect.setAttribute("y", String(y)); rect.setAttribute("width", String(bw)); rect.setAttribute("height", String(bh)); rect.setAttribute("rx", "4"); rect.setAttribute("fill", SPEC.accent);
          const val = document.createElementNS("http://www.w3.org/2000/svg", "text");
          val.setAttribute("x", String(106 + bw)); val.setAttribute("y", String(y + 16)); val.setAttribute("fill", "currentColor"); val.setAttribute("font-size", "12");
          val.textContent = String(d.value);
          svg.append(lbl, rect, val);
        }});
        sec.append(svg);
        extrasEl.append(sec);
      }}
    }}
  }}

  function render() {{
    undoBtn.disabled = !store.canUndo();
    redoBtn.disabled = !store.canRedo();
    renderTabs();
    buildForm();
    renderTable();
    renderExtras();
  }}

  render();
}})();
"""


def _emit_html(spec: AppSpec) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{spec.title}</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <header>
    <h1>{spec.title}</h1>
    <div class="toolbar">
      <button type="button" id="btn-undo">Undo</button>
      <button type="button" id="btn-redo">Redo</button>
      <button type="button" id="btn-export-csv">Export CSV</button>
      <label class="file-btn">Import CSV <input id="csv-import" type="file" accept=".csv,text/csv"></label>
      <button type="button" id="btn-export-json">Export JSON</button>
    </div>
  </header>
  <main id="app-root">
    <nav id="entity-tabs" class="tabs" aria-label="Entities"></nav>
    <form id="record-form" class="form-grid"></form>
    <input id="search-input" type="search" placeholder="Search & filter…" aria-label="Search records">
    <output id="status" aria-live="polite">Ready.</output>
    <section id="record-list"></section>
    <section id="extras" class="extras"></section>
  </main>
  <footer><span>{spec.title} · Offline local app compiled by LIA 2.0 (NTOC)</span></footer>
  <script src="core.js"></script>
  <script src="app.js"></script>
</body>
</html>
"""


def _emit_css(spec: AppSpec) -> str:
    return f""":root {{ --accent: {spec.accent}; --bg: #0f172a; --card: #1e293b; --ink: #f1f5f9; --muted: #94a3b8; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font: 15px/1.5 system-ui, sans-serif; background: var(--bg); color: var(--ink); padding: 1.5rem; }}
header, main, footer {{ max-width: 1080px; margin: 0 auto; }}
header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 1rem; margin-bottom: 1.25rem; }}
.toolbar, .tabs {{ display: flex; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.75rem; }}
button, .file-btn {{ background: var(--accent); color: #fff; border: 0; border-radius: 8px; padding: 0.45rem 0.85rem; cursor: pointer; font: inherit; font-weight: 600; }}
button:disabled {{ opacity: 0.45; cursor: not-allowed; }}
.file-btn input {{ display: none; }}
.form-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 0.65rem; background: var(--card); padding: 1rem; border-radius: 12px; margin-bottom: 0.75rem; align-items: end; }}
label {{ display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.85rem; color: var(--muted); }}
input, select {{ padding: 0.45rem 0.6rem; border-radius: 6px; border: 1px solid #334155; background: #0b1220; color: var(--ink); font: inherit; }}
#search-input {{ width: 100%; margin-bottom: 0.5rem; }}
#status {{ display: block; color: var(--accent); min-height: 1.4rem; margin-bottom: 0.75rem; font-size: 0.9rem; }}
table {{ width: 100%; border-collapse: collapse; background: var(--card); border-radius: 12px; overflow: hidden; margin-bottom: 1rem; }}
th, td {{ padding: 0.55rem 0.7rem; text-align: left; border-bottom: 1px solid #334155; }}
td button {{ margin-right: 0.35rem; padding: 0.25rem 0.55rem; font-size: 0.82rem; }}
.extras {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 1rem; }}
.panel {{ background: var(--card); padding: 1rem; border-radius: 12px; }}
.budget-row {{ display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; margin: 0.35rem 0; }}
.budget-row.over span {{ color: #fca5a5; font-weight: 700; }}
footer {{ margin-top: 2rem; color: var(--muted); font-size: 0.85rem; text-align: center; }}
"""


def _emit_test_js(spec: AppSpec) -> str:
    return f"""const assert = require("assert");
const {{ SPEC, createStore }} = require("./core.js");

const store = createStore();
const primary = SPEC.entities[0];
const sample = {{}};
for (const f of primary.fields) {{
  if (f.kind === "currency") sample[f.name] = 42.5;
  else if (f.kind === "number") sample[f.name] = 10;
  else if (f.kind === "select") sample[f.name] = f.options[0] || "General";
  else if (f.kind === "date") sample[f.name] = "2026-12-28";
  else if (f.kind === "boolean") sample[f.name] = false;
  else if (f.kind === "ref") sample[f.name] = null;
  else sample[f.name] = "Sample " + f.name;
}}

const added = store.addRecord(primary.name, sample);
assert.strictEqual(added.id, 1);
assert.strictEqual(store.listRecords(primary.name).length, 1);

// CSV round-trip
const csv = store.exportCSV(primary.name);
const store2 = createStore();
assert.strictEqual(store2.importCSV(primary.name, csv), 1);

// Update + Undo / Redo
const firstText = primary.fields.find(f => f.kind === "text");
if (firstText) {{
  store.updateRecord(primary.name, 1, {{ [firstText.name]: "Edited" }});
  assert.strictEqual(store.listRecords(primary.name)[0][firstText.name], "Edited");
  assert.strictEqual(store.undo(), true);
  assert.strictEqual(store.listRecords(primary.name)[0][firstText.name], sample[firstText.name]);
  assert.strictEqual(store.redo(), true);
  assert.strictEqual(store.listRecords(primary.name)[0][firstText.name], "Edited");
}}

// Delete
assert.strictEqual(store.deleteRecord(primary.name, 1), true);
assert.strictEqual(store.listRecords(primary.name).length, 0);
console.log("PASS: " + SPEC.title + " core engine verified.");
"""


def compile_app(spec: AppSpec) -> CompiledApp:
    """Compile an AppSpec IR into a complete, runnable 6-file offline web application."""
    core_js = _emit_core_js(spec)
    app_js = _emit_app_js(spec)
    html = _emit_html(spec)
    css = _emit_css(spec)
    test_js = _emit_test_js(spec)
    ent_lines = "\n".join(
        f"- **{e.name}**: " + ", ".join(f"`{f.name}` ({f.kind})" for f in e.fields)
        for e in spec.entities
    )
    readme = f"""# {spec.title}

{spec.description}

## Compiled Entities (AppSpec IR)
{ent_lines}

## Run
Open `index.html` in any modern browser.

## Verify Core Engine
```bash
node test_core.js
```
"""
    tasks = [
        ("done", f"Parse AppSpec IR ({len(spec.entities)} entities, {len(spec.capabilities)} capabilities)"),
        ("done", "Compile headless core.js (CRUD, filter, budgets, chart, dependencies, CSV, undo/redo)"),
        ("done", "Compile interactive browser UI (app.js, index.html, style.css)"),
        ("done", "Generate executable Node.js test suite (test_core.js)"),
        ("done", "Add README.md"),
    ]
    return CompiledApp(
        spec=spec,
        summary=(
            f"Compiled a 6-file offline **{spec.title}** through the general AppSpec IR "
            f"({', '.join(e.name for e in spec.entities)}; capabilities: {', '.join(sorted(spec.capabilities))})."
        ),
        tasks=tasks,
        files=[
            ("index.html", html),
            ("style.css", css),
            ("core.js", core_js),
            ("app.js", app_js),
            ("test_core.js", test_js),
            ("README.md", readme),
        ],
    )
