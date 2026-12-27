const HISTORY_URL = "../data/history/boxoffice_history.json";
let chartInstance = null;
let allRecords = [];

function fmtMoney(val, currency = "EUR") {
  if (val === null || val === undefined) return "—";
  return new Intl.NumberFormat("it-IT", {
    style: "currency",
    currency,
    maximumFractionDigits: 0
  }).format(val);
}

function renderTable(records, market) {
  const tbody = document.getElementById("tableBody");
  const filtered = records
    .filter(r => market === "ALL" || r.market === market)
    .sort((a, b) => (b.date.localeCompare(a.date)) || (a.rank - b.rank))
    .slice(0, 50);

  tbody.innerHTML = filtered.map(r => `
    <tr>
      <td>${r.rank}</td>
      <td>${r.title}</td>
      <td>${r.date}</td>
      <td>${r.market}</td>
      <td class="num">${fmtMoney(r.daily_gross, r.currency)}</td>
      <td class="num">${fmtMoney(r.cum_gross, r.currency)}</td>
      <td class="num">${r.theaters ?? "—"}</td>
    </tr>
  `).join("");
}

function seriesForFilm(records, market, title, metric) {
  const rows = records
    .filter(r => r.title === title && (market === "ALL" || r.market === market))
    .sort((a, b) => (a.day_since_release ?? 9999) - (b.day_since_release ?? 9999) || a.date.localeCompare(b.date));

  return rows.map((r, idx) => ({
    x: r.day_since_release ?? idx,
    y: r[metric] ?? 0
  }));
}

function renderChart(records, market, filmA, filmB, metric) {
  const ctx = document.getElementById("compareChart").getContext("2d");
  const sA = seriesForFilm(records, market, filmA, metric);
  const sB = seriesForFilm(records, market, filmB, metric);

const days = Array.from(new Set([
  ...sA.map(p => Number(p.x)),
  ...sB.map(p => Number(p.x))
])).sort((a, b) => a - b);

const labels = days.map(d => `Giorno ${d}`);
const mapA = new Map(sA.map(p => [Number(p.x), p.y]));
const mapB = new Map(sB.map(p => [Number(p.x), p.y]));

  if (chartInstance) chartInstance.destroy();

  chartInstance = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: filmA || "Film A",
          data: days.map(d => mapA.get(d) ?? null),
          borderColor: "#38bdf8",
          tension: 0.25
        },
        {
          label: filmB || "Film B",
          data: days.map(d => mapB.get(d) ?? null),
          borderColor: "#f472b6",
          tension: 0.25
        }
      ]
    },
    options: {
      responsive: true,
      spanGaps: true,
      plugins: { legend: { labels: { color: "#e6edf7" } } },
      scales: {
        x: { ticks: { color: "#93a4bd" }, grid: { color: "#243452" } },
        y: { ticks: { color: "#93a4bd" }, grid: { color: "#243452" } }
      }
    }
  });
}

function updateUI() {
  const market = document.getElementById("marketSelect").value;
  const filmA = document.getElementById("filmA").value;
  const filmB = document.getElementById("filmB").value;
  const metric = document.getElementById("metricSelect").value;

  renderTable(allRecords, market);
  renderChart(allRecords, market, filmA, filmB, metric);
}

async function init() {
  const res = await fetch(HISTORY_URL);
  const payload = await res.json();
  allRecords = payload.records || [];

  document.getElementById("meta").textContent =
    `Ultimo aggiornamento: ${payload.updated_at || "n/d"} · Record in archivio: ${allRecords.length}`;

  const markets = ["ALL", ...Array.from(new Set(allRecords.map(r => r.market)))];
  const marketSelect = document.getElementById("marketSelect");
  marketSelect.innerHTML = markets.map(m => `<option value="${m}">${m === "ALL" ? "Tutti i mercati" : m}</option>`).join("");

  const titles = Array.from(new Set(allRecords.map(r => r.title))).sort();
  const filmA = document.getElementById("filmA");
  const filmB = document.getElementById("filmB");
  filmA.innerHTML = titles.map(t => `<option value="${t}">${t}</option>`).join("");
  filmB.innerHTML = titles.map((t, i) => `<option value="${t}" ${i === 1 ? "selected" : ""}>${t}</option>`).join("");

  ["marketSelect", "filmA", "filmB", "metricSelect"].forEach(id => {
    document.getElementById(id).addEventListener("change", updateUI);
  });

  updateUI();
}

init().catch(err => {
  document.getElementById("meta").textContent = `Errore caricamento JSON: ${err.message}`;
});
