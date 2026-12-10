// Trips: the list of trips, one trip's costs and expenses, and the dialogs to set them up.

const $ = id => document.getElementById(id);
let trips = [];
let current = null;          // the trip being shown (detail)
let picks = [];              // candidates in the Add expenses dialog

// ---------- formatting ----------

const num = (n, d = 0) => new Intl.NumberFormat(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }).format(Number(n) || 0);
const money = (n, ccy, d = 0) => `${ccy} ${num(n, d)}`;

function day(iso, opts = { day: "numeric", month: "short", year: "numeric" }) {
  const [y, m, d] = String(iso).slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, opts);
}

function dateRange(t) {
  const sameYear = t.start_date.slice(0, 4) === t.end_date.slice(0, 4);
  return `${day(t.start_date, sameYear ? { day: "numeric", month: "short" } : undefined)} – ${day(t.end_date)}`;
}

const STATUS = { upcoming: "Upcoming", now: "On the trip", past: "Done" };
const statusPill = s => `<span class="trip-status ${s}">${STATUS[s]}</span>`;

function addDays(iso, n) {
  const [y, m, d] = iso.split("-").map(Number);
  const t = new Date(y, m - 1, d + n);
  return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
}

async function apiError(res) {
  const body = await res.json().catch(() => ({}));
  if (Array.isArray(body.detail)) return body.detail.map(d => `${d.loc[d.loc.length - 1]}: ${d.msg}`).join("; ");
  return body.detail || `Request failed (${res.status})`;
}

// ---------- list ----------

function budgetBar(used) {
  if (used == null) return "";
  const over = used > 100;
  return `<div class="budget-bar ${over ? "over" : ""}"><span style="width:${Math.min(used, 100)}%"></span></div>`;
}

function renderList() {
  $("tripGrid").innerHTML = trips.map(t => `
    <a class="trip-card" href="#${t.id}">
      <div class="trip-card-top">
        <h2>${esc(t.name)}</h2>
        ${statusPill(t.status)}
      </div>
      <p class="trip-card-dates">${esc(dateRange(t))} · ${t.days} day${t.days === 1 ? "" : "s"}</p>
      <div class="trip-card-spent">${money(t.spent, t.currency)}</div>
      <p class="trip-card-sub">${t.count ? `${t.count} expense${t.count === 1 ? "" : "s"} · ${money(t.per_day, t.currency)} a day` : "No expenses yet"}</p>
      ${t.budget != null ? `${budgetBar(t.budget_used_pct)}
        <p class="trip-card-sub">${t.budget_left >= 0 ? `${money(t.budget_left, t.currency)} left of ${money(t.budget, t.currency)}` : `${money(-t.budget_left, t.currency)} over the ${money(t.budget, t.currency)} budget`}</p>` : ""}
    </a>`).join("") || `
    <div class="card trip-empty">
      <i class="fa-solid fa-plane-departure"></i>
      <p>No trips yet. Create one, then add its expenses: flights, hotels, food, everything you paid for it.</p>
      <button class="primary" onclick="openTripDialog()"><i class="fa-solid fa-plus"></i>New trip</button>
    </div>`;
}

async function loadList() {
  const res = await fetch("/api/trips");
  trips = res.ok ? await res.json() : [];
  renderList();
}

// ---------- one trip ----------

function tile(label, value, sub = "", cls = "") {
  return `<div class="summary-card ${cls}"><div class="label">${label}</div><div class="value">${value}</div><div class="sub-value">${sub}</div></div>`;
}

function renderDetail(t) {
  const c = t.currency;
  $("tripName").textContent = t.name;
  $("tripDates").innerHTML = `${esc(dateRange(t))} · ${t.days} day${t.days === 1 ? "" : "s"} ${statusPill(t.status)}`;
  $("tripNotes").hidden = !t.notes;
  $("tripNotes").textContent = t.notes || "";
  $("openInTransactions").href = `/transactions?trip=${t.id}`;
  $("convertedHead").textContent = `In ${c}`;

  $("tripTiles").innerHTML =
    tile("Spent", money(t.spent, c), `${t.count} expense${t.count === 1 ? "" : "s"}`, "total") +
    tile("Per day", money(t.per_day, c), `over ${t.days} day${t.days === 1 ? "" : "s"}`) +
    (t.budget != null
      ? tile("Budget", t.budget_left >= 0 ? `${money(t.budget_left, c)} <span class="tile-unit">left</span>` : `<span class="over">${money(-t.budget_left, c)} over</span>`,
             `${num(t.budget_used_pct)}% of ${money(t.budget, c)}` + budgetBar(t.budget_used_pct), "budget")
      : tile("Budget", '<span class="muted">none</span>', "Set one with Edit")) +
    tile("Paid before the trip", money(t.paid_before, c), "booked ahead: flights, hotels…");

  $("tripCategories").innerHTML = t.by_category.length
    ? t.by_category.map(r => `
        <div class="cat-row">
          <div class="cat-row-top"><span><i class="cat-dot" style="background:${categoryColor(r.category)}"></i>${esc(r.category)}</span>
            <span><strong>${money(r.spent, c)}</strong> <span class="muted">${num(r.share_pct)}%</span></span></div>
          <div class="cat-bar"><span style="width:${Math.max(r.share_pct, 0)}%; background:${categoryColor(r.category)}"></span></div>
        </div>`).join("")
    : '<p class="empty-state">Add expenses to see where the money went.</p>';

  $("tripExpenses").innerHTML = t.transactions.map(x => `
      <tr class="${x.counted ? "" : "not-counted"}" title="${x.counted ? "" : "Not counted: income, investment or an ignored category"}">
        <td class="nowrap">${esc(day(x.date))}</td>
        <td><div class="trip-desc">${esc(x.description)}</div><span class="muted small">${esc(x.account)}</span></td>
        <td>${categoryBadge(x.category)}</td>
        <td class="num nowrap">${num(x.amount, 2)} <span class="muted">${esc(x.currency)}</span></td>
        <td class="num nowrap"><strong>${num(-x.value, 2)}</strong></td>
        <td class="col-remove"><button class="icon-btn small" data-remove="${esc(x.transaction_id)}" title="Remove from this trip"><i class="fa-solid fa-xmark"></i></button></td>
      </tr>`).join("")
    || `<tr><td colspan="6" class="empty-state">No expenses yet. Use <strong>Add expenses</strong>, or tag transactions on the Transactions page.</td></tr>`;
}

async function loadDetail(id) {
  const res = await fetch(`/api/trips/${id}`);
  if (!res.ok) { location.hash = ""; return; }
  current = await res.json();
  renderDetail(current);
}

$("tripExpenses").addEventListener("click", async e => {
  const btn = e.target.closest("button[data-remove]");
  if (!btn) return;
  await tag([btn.dataset.remove], null);
  loadDetail(current.id);
});

async function tag(ids, tripId) {
  const res = await fetch("/api/trips/tag", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ transaction_ids: ids, trip_id: tripId }),
  });
  if (!res.ok) alert(await apiError(res));
  return res.ok;
}

// ---------- routing: #<id> shows a trip, nothing shows the list ----------

function route() {
  const id = Number(location.hash.slice(1));
  $("listView").hidden = !!id;
  $("detailView").hidden = !id;
  if (id) loadDetail(id); else { current = null; loadList(); }
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);
$("backLink").onclick = e => { e.preventDefault(); location.hash = ""; };

// ---------- dialogs ----------

function openModal(id) { $(id).style.display = "flex"; }
function closeModal(id) { $(id).style.display = "none"; }
document.querySelectorAll(".modal-overlay").forEach(o => {
  o.addEventListener("mousedown", e => { if (e.target === o) closeModal(o.id); });
  o.querySelectorAll("[data-close]").forEach(b => b.onclick = () => closeModal(o.id));
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape") document.querySelectorAll(".modal-overlay").forEach(o => { if (o.style.display === "flex") closeModal(o.id); });
});

let editingTrip = null;

function openTripDialog(trip = null) {
  editingTrip = trip;
  $("tripModalTitle").textContent = trip ? "Edit trip" : "New trip";
  $("tripNameInput").value = trip ? trip.name : "";
  $("tripStart").value = trip ? trip.start_date : "";
  $("tripEnd").value = trip ? trip.end_date : "";
  $("tripCurrency").value = trip ? trip.currency : "CHF";
  $("tripBudget").value = trip && trip.budget != null ? trip.budget : "";
  $("tripNotesInput").value = trip ? (trip.notes || "") : "";
  $("tripError").textContent = "";
  openModal("tripModal");
  $("tripNameInput").focus();
}

// The end date follows the start date until you pick one yourself.
$("tripStart").addEventListener("change", () => {
  if ($("tripStart").value && (!$("tripEnd").value || $("tripEnd").value < $("tripStart").value)) $("tripEnd").value = $("tripStart").value;
});

$("tripForm").onsubmit = async e => {
  e.preventDefault();
  const payload = {
    name: $("tripNameInput").value.trim(),
    start_date: $("tripStart").value,
    end_date: $("tripEnd").value,
    currency: $("tripCurrency").value,
    budget: $("tripBudget").value === "" ? null : Number($("tripBudget").value),
    notes: $("tripNotesInput").value.trim() || null,
  };
  if (!payload.name || !payload.start_date || !payload.end_date) {
    $("tripError").textContent = "Give the trip a name and its dates.";
    return;
  }
  const res = await fetch(editingTrip ? `/api/trips/${editingTrip.id}` : "/api/trips", {
    method: editingTrip ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  if (!res.ok) { $("tripError").textContent = await apiError(res); return; }
  closeModal("tripModal");
  if (editingTrip) return loadDetail(editingTrip.id);
  location.hash = String((await res.json()).id);      // straight into the new trip
};

$("newTripBtn").onclick = () => openTripDialog();
$("editTripBtn").onclick = () => openTripDialog(current);
$("deleteTripBtn").onclick = async () => {
  if (!confirm(`Delete the trip "${current.name}"? Its ${current.count} expense${current.count === 1 ? "" : "s"} stay in Transactions, just without the trip tag.`)) return;
  const res = await fetch(`/api/trips/${current.id}`, { method: "DELETE" });
  if (!res.ok) return alert(await apiError(res));
  location.hash = "";
};

// Add expenses
async function loadPicks() {
  const params = new URLSearchParams({ date_from: $("pickFrom").value, date_to: $("pickTo").value });
  if ($("pickSearch").value.trim()) params.set("search", $("pickSearch").value.trim());
  const res = await fetch(`/api/trips/${current.id}/candidates?${params}`);
  if (!res.ok) { $("pickError").textContent = await apiError(res); return; }
  picks = await res.json();
  $("pickAll").checked = false;
  $("pickBody").innerHTML = picks.map((p, i) => `
    <tr>
      <td><input type="checkbox" data-i="${i}" aria-label="Add this expense"></td>
      <td class="nowrap">${esc(day(p.date))}</td>
      <td><div class="trip-desc">${esc(p.description)}</div><span class="muted small">${esc(p.account)}</span></td>
      <td>${categoryBadge(p.category)}</td>
      <td class="num nowrap">${num(p.amount, 2)} <span class="muted">${esc(p.currency)}</span></td>
    </tr>`).join("") || `<tr><td colspan="5" class="empty-state">Nothing in these dates that isn't on a trip already.</td></tr>`;
  summarizePicks();
}

function picked() {
  return [...$("pickBody").querySelectorAll("input:checked")].map(b => picks[Number(b.dataset.i)]);
}

function summarizePicks() {
  const chosen = picked();
  const byCcy = {};
  chosen.forEach(p => { byCcy[p.currency] = (byCcy[p.currency] || 0) - p.amount; });
  $("pickSummary").textContent = chosen.length
    ? `${chosen.length} selected: ${Object.entries(byCcy).map(([c, v]) => `${c} ${num(v, 2)}`).join(", ")}`
    : `${picks.length} to choose from`;
  $("pickAddBtn").disabled = !chosen.length;
}

$("addExpensesBtn").onclick = () => {
  $("pickFrom").value = current.start_date;
  $("pickTo").value = addDays(current.end_date, 7);
  $("pickSearch").value = "";
  $("pickError").textContent = "";
  openModal("pickModal");
  loadPicks();
};
["pickFrom", "pickTo"].forEach(id => $(id).addEventListener("change", loadPicks));
$("pickSearch").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); loadPicks(); } });
$("pickSearch").addEventListener("search", loadPicks);
$("pickBody").addEventListener("change", summarizePicks);
$("pickAll").onchange = () => {
  $("pickBody").querySelectorAll("input[type=checkbox]").forEach(b => b.checked = $("pickAll").checked);
  summarizePicks();
};
$("pickAddBtn").onclick = async () => {
  const ids = picked().map(p => p.transaction_id);
  if (!ids.length) return;
  if (!await tag(ids, current.id)) return;
  closeModal("pickModal");
  loadDetail(current.id);
};

route();
