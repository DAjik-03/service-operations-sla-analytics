import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(scriptDir, "..");
const outputDir = path.join(root, "power-bi", "previews");

function parseCsv(text) {
  const rows = [];
  let row = [];
  let cell = "";
  let quoted = false;

  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    const next = text[i + 1];
    if (char === '"' && quoted && next === '"') {
      cell += '"';
      i += 1;
    } else if (char === '"') {
      quoted = !quoted;
    } else if (char === "," && !quoted) {
      row.push(cell);
      cell = "";
    } else if ((char === "\n" || char === "\r") && !quoted) {
      if (char === "\r" && next === "\n") i += 1;
      row.push(cell);
      if (row.some((value) => value.length > 0)) rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += char;
    }
  }
  if (cell.length || row.length) {
    row.push(cell);
    rows.push(row);
  }

  const [headers, ...body] = rows;
  return body.map((values) =>
    Object.fromEntries(headers.map((header, index) => [header, values[index] ?? ""])),
  );
}

function readCsv(relativePath) {
  return parseCsv(fs.readFileSync(path.join(root, relativePath), "utf8"));
}

const kpis = Object.fromEntries(
  readCsv("outputs/power_bi/kpi_summary.csv").map((row) => [
    row.metric,
    Number(row.value),
  ]),
);
const teams = readCsv("outputs/power_bi/team_performance.csv").map((row) => ({
  ...row,
  open_backlog: Number(row.open_backlog),
  overdue_backlog: Number(row.overdue_backlog),
  response_sla_compliance: Number(row.response_sla_compliance),
  resolution_sla_compliance: Number(row.resolution_sla_compliance),
  reopen_rate: Number(row.reopen_rate),
  p90_resolution_hours: Number(row.p90_resolution_hours),
  commercial_exposure_nzd: Number(row.commercial_exposure_nzd),
}));
const monthly = readCsv("outputs/power_bi/monthly_operations.csv").map((row) => ({
  ...row,
  ending_backlog: Number(row.ending_backlog),
  resolution_sla_compliance: Number(row.resolution_sla_compliance),
}));
const drivers = readCsv("outputs/power_bi/driver_breakdown.csv").map((row) => ({
  ...row,
  cases: Number(row.cases),
  open_cases: Number(row.open_cases),
  overdue_open_cases: Number(row.overdue_open_cases),
  response_sla_compliance: Number(row.response_sla_compliance),
  resolution_sla_compliance: Number(row.resolution_sla_compliance),
  reopen_rate: Number(row.reopen_rate),
  stalled_process_rate: Number(row.stalled_process_rate),
  p90_resolution_hours: Number(row.p90_resolution_hours),
  commercial_exposure_nzd: Number(row.commercial_exposure_nzd),
}));

const teamColours = {
  "Customer Care": "#1E5AA8",
  "Billing Operations": "#C2413B",
  "Technical Resolution": "#0F766E",
  "Customer Onboarding": "#F59E0B",
};

const fmtInt = (value) => Math.round(value).toLocaleString("en-NZ");
const fmtPct = (value) => `${(value * 100).toFixed(1)}%`;
const fmtMoney = (value) =>
  new Intl.NumberFormat("en-NZ", {
    style: "currency",
    currency: "NZD",
    maximumFractionDigits: 0,
  }).format(value);

function lineChartSvg() {
  const recentMonths = [...new Set(monthly.map((row) => row.month))]
    .sort()
    .slice(-6);
  const selected = monthly.filter((row) => recentMonths.includes(row.month));
  const width = 650;
  const height = 238;
  const margin = { left: 44, right: 18, top: 14, bottom: 38 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const max = Math.ceil(Math.max(...selected.map((row) => row.ending_backlog)) / 50) * 50;
  const x = (index) => margin.left + (index * plotWidth) / (recentMonths.length - 1);
  const y = (value) => margin.top + plotHeight - (value / max) * plotHeight;
  const grid = [0, 0.25, 0.5, 0.75, 1]
    .map((ratio) => {
      const value = max * ratio;
      return `<line x1="${margin.left}" y1="${y(value)}" x2="${width - margin.right}" y2="${y(value)}" class="grid"/><text x="${margin.left - 8}" y="${y(value) + 4}" text-anchor="end" class="axis">${fmtInt(value)}</text>`;
    })
    .join("");
  const labels = recentMonths
    .map(
      (month, index) =>
        `<text x="${x(index)}" y="${height - 12}" text-anchor="middle" class="axis">${month.slice(5)}</text>`,
    )
    .join("");
  const lines = Object.keys(teamColours)
    .map((team) => {
      const values = recentMonths.map((month) =>
        selected.find((row) => row.month === month && row.team_name === team),
      );
      const points = values
        .map((row, index) => `${x(index)},${y(row?.ending_backlog ?? 0)}`)
        .join(" ");
      const dots = values
        .map(
          (row, index) =>
            `<circle cx="${x(index)}" cy="${y(row?.ending_backlog ?? 0)}" r="3" fill="${teamColours[team]}"/>`,
        )
        .join("");
      return `<polyline points="${points}" fill="none" stroke="${teamColours[team]}" stroke-width="${team === "Billing Operations" ? 4 : 2.5}" stroke-linecap="round" stroke-linejoin="round"/>${dots}`;
    })
    .join("");
  return `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Six-month ending backlog by team">${grid}${labels}${lines}</svg>`;
}

function teamBacklogBars() {
  const max = Math.max(...teams.map((row) => row.open_backlog));
  return teams
    .map((team) => {
      const totalWidth = (team.open_backlog / max) * 100;
      const overdueWidth = (team.overdue_backlog / max) * 100;
      return `
        <div class="bar-row">
          <div class="bar-label"><span>${team.team_name}</span><strong>${fmtInt(team.open_backlog)}</strong></div>
          <div class="bar-track">
            <span class="bar-total" style="width:${totalWidth}%"></span>
            <span class="bar-overdue" style="width:${overdueWidth}%"></span>
          </div>
          <div class="bar-note">${fmtInt(team.overdue_backlog)} overdue</div>
        </div>`;
    })
    .join("");
}

function driverBars(billingDrivers) {
  const max = Math.max(...billingDrivers.map((row) => row.overdue_open_cases));
  return billingDrivers
    .sort((a, b) => b.overdue_open_cases - a.overdue_open_cases)
    .map(
      (row) => `
      <div class="driver-bar-row">
        <div class="driver-name">${row.case_type}</div>
        <div class="driver-track"><span style="width:${max ? (row.overdue_open_cases / max) * 100 : 0}%"></span></div>
        <strong>${fmtInt(row.overdue_open_cases)}</strong>
      </div>`,
    )
    .join("");
}

const billing = teams.find((row) => row.team_name === "Billing Operations");
const billingDrivers = drivers.filter((row) => row.team_name === "Billing Operations");
const payment = billingDrivers.find((row) => row.case_type === "Payment Verification");
const overdueShare = payment.overdue_open_cases / billing.overdue_backlog;

const html = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Service Operations & SLA Performance Analytics — Preview</title>
  <style>
    :root {
      --bg:#edf2f7; --surface:#ffffff; --ink:#0b1f33; --muted:#617184;
      --blue:#1e5aa8; --teal:#0f766e; --amber:#f59e0b; --red:#c2413b;
      --border:#dbe3ec; --shadow:0 8px 24px rgba(11,31,51,.08);
    }
    * { box-sizing:border-box; }
    body { margin:0; background:#dce4ed; font-family:"Segoe UI", Arial, sans-serif; color:var(--ink); }
    .page {
      width:1280px; height:720px; margin:24px auto; padding:28px 32px 24px;
      background:linear-gradient(135deg,#f8fafc 0%,var(--bg) 100%); overflow:hidden;
      position:relative;
    }
    header { height:58px; display:flex; align-items:flex-start; justify-content:space-between; }
    h1 { font-size:25px; line-height:1.05; margin:0 0 7px; letter-spacing:-.4px; }
    .subtitle { color:var(--muted); font-size:12px; }
    .badge { background:#e7f0fb; color:var(--blue); border:1px solid #c9dbf1; padding:7px 11px; border-radius:999px; font-size:11px; font-weight:700; }
    .kpis { display:grid; grid-template-columns:repeat(5,1fr); gap:12px; margin:10px 0 14px; }
    .kpi { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:12px 14px; box-shadow:var(--shadow); min-height:92px; }
    .kpi .label { color:var(--muted); font-size:11px; font-weight:650; text-transform:uppercase; letter-spacing:.35px; }
    .kpi .value { font-size:28px; font-weight:750; margin-top:6px; letter-spacing:-.8px; }
    .kpi .context { color:var(--muted); font-size:10px; margin-top:2px; }
    .kpi.bad .value { color:var(--red); } .kpi.warn .value { color:#a85f00; }
    .layout { display:grid; grid-template-columns:1.38fr 1fr; gap:14px; height:472px; }
    .stack { display:grid; grid-template-rows:246px 212px; gap:14px; }
    .card { background:var(--surface); border:1px solid var(--border); border-radius:13px; padding:15px 17px; box-shadow:var(--shadow); overflow:hidden; }
    .card h2 { font-size:14px; margin:0 0 2px; }
    .card .caption { color:var(--muted); font-size:10.5px; margin-bottom:8px; }
    svg { width:100%; height:210px; }
    .grid { stroke:#e5ebf2; stroke-width:1; }
    .axis { fill:#77889a; font-size:10px; }
    .legend { display:flex; flex-wrap:wrap; gap:12px; margin-top:-5px; font-size:10px; color:#536476; }
    .dot { width:8px; height:8px; border-radius:50%; display:inline-block; margin-right:4px; }
    .bar-row { margin:11px 0; }
    .bar-label { display:flex; justify-content:space-between; font-size:10.5px; margin-bottom:4px; }
    .bar-track { height:12px; background:#edf1f5; border-radius:6px; position:relative; overflow:hidden; }
    .bar-total,.bar-overdue { position:absolute; left:0; top:0; height:100%; border-radius:6px; }
    .bar-total { background:#b8cee8; } .bar-overdue { background:var(--red); }
    .bar-note { color:var(--muted); font-size:9px; margin-top:2px; }
    table { width:100%; border-collapse:collapse; font-size:10px; }
    th { color:var(--muted); text-align:right; font-weight:650; padding:7px 5px; border-bottom:1px solid var(--border); }
    th:first-child,td:first-child { text-align:left; }
    td { text-align:right; padding:8px 5px; border-bottom:1px solid #edf1f5; }
    tr.alert td { background:#fff5f3; } tr:last-child td { border-bottom:0; }
    .decision { border-left:5px solid var(--red); padding-left:14px; }
    .decision strong { display:block; font-size:16px; line-height:1.25; margin:5px 0 8px; }
    .decision p { margin:0; color:#45576a; font-size:11px; line-height:1.5; }
    .decision .action { margin-top:10px; padding:9px 11px; background:#f1f6fb; border-radius:8px; color:var(--ink); font-weight:650; }
    .page-two-grid { display:grid; grid-template-columns:.92fr 1.18fr; gap:14px; height:472px; }
    .left-two { display:grid; grid-template-rows:214px 244px; gap:14px; }
    .right-two { display:grid; grid-template-rows:194px 264px; gap:14px; }
    .driver-bar-row { display:grid; grid-template-columns:150px 1fr 34px; gap:8px; align-items:center; margin:14px 0; font-size:11px; }
    .driver-track { height:18px; background:#edf1f5; border-radius:5px; overflow:hidden; }
    .driver-track span { display:block; height:100%; background:linear-gradient(90deg,#f59e0b,#c2413b); border-radius:5px; }
    .rank { display:flex; align-items:center; justify-content:space-between; border-bottom:1px solid #edf1f5; padding:8px 0; font-size:11px; }
    .rank:last-child { border-bottom:0; }
    .rank .big { font-size:19px; font-weight:750; color:var(--red); }
    footer { position:absolute; bottom:7px; left:32px; right:32px; display:flex; justify-content:space-between; color:#78899a; font-size:9px; }
  </style>
</head>
<body>
  <section class="page" id="executive">
    <header>
      <div>
        <h1>Service Operations & SLA Performance</h1>
        <div class="subtitle">Executive overview · Apr–Jun 2026 · As at 30 Jun 2026</div>
      </div>
      <div class="badge">Power BI PBIR design preview · Synthetic data</div>
    </header>
    <div class="kpis">
      <div class="kpi"><div class="label">Open backlog</div><div class="value">${fmtInt(kpis["Open backlog"])}</div><div class="context">current cases</div></div>
      <div class="kpi bad"><div class="label">Overdue backlog</div><div class="value">${fmtInt(kpis["Overdue backlog"])}</div><div class="context">${fmtPct(kpis["Overdue backlog"] / kpis["Open backlog"])} of open</div></div>
      <div class="kpi"><div class="label">Response SLA</div><div class="value">${fmtPct(kpis["Response SLA compliance"])}</div><div class="context">opened cases</div></div>
      <div class="kpi warn"><div class="label">Resolution SLA</div><div class="value">${fmtPct(kpis["Resolution SLA compliance"])}</div><div class="context">closed cases</div></div>
      <div class="kpi bad"><div class="label">Commercial exposure</div><div class="value">${fmtMoney(kpis["Commercial SLA exposure"]).replace("NZ", "NZ")}</div><div class="context">missed + overdue SLA</div></div>
    </div>
    <div class="layout">
      <div class="card">
        <h2>Ending backlog by team</h2>
        <div class="caption">Billing backlog separates sharply from other teams in May–June.</div>
        ${lineChartSvg()}
        <div class="legend">${Object.entries(teamColours).map(([name, colour]) => `<span><i class="dot" style="background:${colour}"></i>${name}</span>`).join("")}</div>
      </div>
      <div class="stack">
        <div class="card">
          <h2>Current backlog concentration</h2>
          <div class="caption">Open cases with overdue portion highlighted.</div>
          ${teamBacklogBars()}
        </div>
        <div class="card">
          <h2>Team performance · latest 3 months</h2>
          <table>
            <thead><tr><th>Team</th><th>Resp.</th><th>Resol.</th><th>Reopen</th><th>Exposure</th></tr></thead>
            <tbody>
              ${teams.map((row) => `<tr class="${row.team_name === "Billing Operations" ? "alert" : ""}"><td>${row.team_name}</td><td>${fmtPct(row.response_sla_compliance)}</td><td>${fmtPct(row.resolution_sla_compliance)}</td><td>${fmtPct(row.reopen_rate)}</td><td>${fmtMoney(row.commercial_exposure_nzd).replace("NZ", "")}</td></tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>
    <footer><span>Source: SQL Server reporting model outputs</span><span>Portfolio preview · PBIR report validated separately</span></footer>
  </section>

  <section class="page" id="billing">
    <header>
      <div>
        <h1>Billing Operations · Root Cause</h1>
        <div class="subtitle">Where is the backlog accumulating, and what should improve first?</div>
      </div>
      <div class="badge">Power BI PBIR design preview · Synthetic data</div>
    </header>
    <div class="kpis">
      <div class="kpi bad"><div class="label">Billing overdue</div><div class="value">${fmtInt(billing.overdue_backlog)}</div><div class="context">${fmtPct(billing.overdue_backlog / billing.open_backlog)} of Billing backlog</div></div>
      <div class="kpi bad"><div class="label">Resolution SLA</div><div class="value">${fmtPct(billing.resolution_sla_compliance)}</div><div class="context">Billing closed cases</div></div>
      <div class="kpi warn"><div class="label">Reopen rate</div><div class="value">${fmtPct(billing.reopen_rate)}</div><div class="context">Billing opened cases</div></div>
      <div class="kpi bad"><div class="label">P90 resolution</div><div class="value">${billing.p90_resolution_hours.toFixed(1)}h</div><div class="context">active time</div></div>
      <div class="kpi"><div class="label">Exposure</div><div class="value">${fmtMoney(billing.commercial_exposure_nzd)}</div><div class="context">Billing SLA exposure</div></div>
    </div>
    <div class="page-two-grid">
      <div class="left-two">
        <div class="card decision">
          <h2>Decision</h2>
          <strong>Fix Payment Verification controls before adding broad capacity.</strong>
          <p>${fmtInt(payment.overdue_open_cases)} of ${fmtInt(billing.overdue_backlog)} Billing overdue cases (${fmtPct(overdueShare)}) sit in one case type. High reopen and stalled-process rates point to workflow failure, not a uniform demand spike.</p>
          <div class="action">First 4 weeks: aged-case triage, verification exception rules and single-owner routing. Reassess staffing only after control metrics move.</div>
        </div>
        <div class="card">
          <h2>Billing overdue cases by case type</h2>
          <div class="caption">Current snapshot · 30 Jun 2026</div>
          ${driverBars(billingDrivers)}
        </div>
      </div>
      <div class="right-two">
        <div class="card">
          <h2>Why Payment Verification is the priority</h2>
          <div class="rank"><span>Share of Billing overdue backlog</span><span class="big">${fmtPct(overdueShare)}</span></div>
          <div class="rank"><span>Resolution SLA compliance</span><strong>${fmtPct(payment.resolution_sla_compliance)}</strong></div>
          <div class="rank"><span>Reopen rate</span><strong>${fmtPct(payment.reopen_rate)}</strong></div>
          <div class="rank"><span>Stalled-process signal</span><strong>${fmtPct(payment.stalled_process_rate)}</strong></div>
        </div>
        <div class="card">
          <h2>Billing driver evidence</h2>
          <div class="caption">Latest 3 months; red row is the dominant intervention target.</div>
          <table>
            <thead><tr><th>Case type</th><th>Cases</th><th>Open</th><th>Overdue</th><th>Resol.</th><th>Reopen</th><th>P90 hrs</th><th>Exposure</th></tr></thead>
            <tbody>
              ${billingDrivers.map((row) => `<tr class="${row.case_type === "Payment Verification" ? "alert" : ""}"><td>${row.case_type}</td><td>${fmtInt(row.cases)}</td><td>${fmtInt(row.open_cases)}</td><td>${fmtInt(row.overdue_open_cases)}</td><td>${fmtPct(row.resolution_sla_compliance)}</td><td>${fmtPct(row.reopen_rate)}</td><td>${row.p90_resolution_hours.toFixed(1)}</td><td>${fmtMoney(row.commercial_exposure_nzd).replace("NZ", "")}</td></tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>
    <footer><span>Source: SQL Server reporting model outputs</span><span>Recommendation is scenario-specific · synthetic portfolio data</span></footer>
  </section>
</body>
</html>`;

fs.mkdirSync(outputDir, { recursive: true });
const htmlPath = path.join(outputDir, "service-operations-dashboard-preview.html");
fs.writeFileSync(htmlPath, html, "utf8");

const edgePath = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const browser = await chromium.launch({ headless: true, executablePath: edgePath });
const page = await browser.newPage({ viewport: { width: 1328, height: 768 }, deviceScaleFactor: 1 });
await page.goto(`file:///${htmlPath.replaceAll("\\", "/")}`, { waitUntil: "networkidle" });
await page.locator("#executive").screenshot({ path: path.join(outputDir, "executive-overview.png") });
await page.locator("#billing").screenshot({ path: path.join(outputDir, "billing-root-cause.png") });
await browser.close();

console.log(
  JSON.stringify(
    {
      html: path.relative(root, htmlPath),
      screenshots: [
        "power-bi/previews/executive-overview.png",
        "power-bi/previews/billing-root-cause.png",
      ],
      note: "Design previews generated from the same persisted outputs as the PBIR report.",
    },
    null,
    2,
  ),
);
