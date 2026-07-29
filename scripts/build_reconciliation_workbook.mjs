import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(scriptDir, "..");
const outputDir = path.join(root, "outputs", "excel");
const previewDir = path.join(outputDir, "previews");

const COLORS = {
  navy: "#0B1F33",
  blue: "#1E5AA8",
  teal: "#0F766E",
  lightBlue: "#EAF2FB",
  lightTeal: "#E7F4F1",
  amber: "#F59E0B",
  lightAmber: "#FFF4D6",
  red: "#C2413B",
  lightRed: "#FCE8E6",
  green: "#217346",
  lightGreen: "#E8F3EC",
  ink: "#243447",
  muted: "#5F6B7A",
  line: "#D8E0E8",
  paper: "#FFFFFF",
  soft: "#F5F7FA",
};

function parseCsv(text) {
  const rows = [];
  let row = [];
  let value = "";
  let quoted = false;

  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    const next = text[i + 1];
    if (char === '"' && quoted && next === '"') {
      value += '"';
      i += 1;
    } else if (char === '"') {
      quoted = !quoted;
    } else if (char === "," && !quoted) {
      row.push(value);
      value = "";
    } else if ((char === "\n" || char === "\r") && !quoted) {
      if (char === "\r" && next === "\n") i += 1;
      row.push(value);
      if (row.some((cell) => cell !== "")) rows.push(row);
      row = [];
      value = "";
    } else {
      value += char;
    }
  }
  if (value !== "" || row.length) {
    row.push(value);
    rows.push(row);
  }
  return rows;
}

async function readCsv(filePath) {
  return parseCsv(await fs.readFile(filePath, "utf8"));
}

function asNumber(value) {
  if (value === "" || value === null || value === undefined) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : value;
}

function titleBand(sheet, range, title, subtitle) {
  sheet.mergeCells(range);
  const start = range.split(":")[0];
  sheet.getRange(start).values = [[title]];
  sheet.getRange(range).format = {
    fill: COLORS.navy,
    font: { bold: true, color: COLORS.paper, size: 18 },
    verticalAlignment: "center",
  };
  sheet.getRange(range).format.rowHeight = 34;
  const subtitleRange = `${start[0]}2:${range.split(":")[1][0]}2`;
  sheet.mergeCells(subtitleRange);
  sheet.getRange(`${start[0]}2`).values = [[subtitle]];
  sheet.getRange(subtitleRange).format = {
    fill: COLORS.lightBlue,
    font: { color: COLORS.muted, italic: true, size: 10 },
    verticalAlignment: "center",
  };
  sheet.getRange(subtitleRange).format.rowHeight = 25;
}

function styleSectionHeader(range) {
  range.format = {
    fill: COLORS.blue,
    font: { bold: true, color: COLORS.paper },
    verticalAlignment: "center",
    borders: { preset: "outside", style: "thin", color: COLORS.blue },
  };
  range.format.rowHeight = 22;
}

function styleTableHeader(range) {
  range.format = {
    fill: COLORS.navy,
    font: { bold: true, color: COLORS.paper },
    horizontalAlignment: "center",
    verticalAlignment: "center",
    wrapText: true,
    borders: {
      bottom: { style: "medium", color: COLORS.blue },
    },
  };
  range.format.rowHeight = 32;
}

function applyStatusFormatting(range) {
  range.conditionalFormats.add("containsText", {
    text: "PASS",
    format: {
      fill: COLORS.lightGreen,
      font: { color: COLORS.green, bold: true },
    },
  });
  range.conditionalFormats.add("containsText", {
    text: "FAIL",
    format: {
      fill: COLORS.lightRed,
      font: { color: COLORS.red, bold: true },
    },
  });
}

const monthlyRows = await readCsv(
  path.join(root, "outputs", "controls", "backlog_reconciliation.csv"),
);
const teamRows = await readCsv(
  path.join(root, "outputs", "power_bi", "team_performance.csv"),
);
const generationValidation = await readCsv(
  path.join(root, "outputs", "controls", "validation_results.csv"),
);
const independentValidation = await readCsv(
  path.join(
    root,
    "outputs",
    "controls",
    "independent_validation_results.csv",
  ),
);

const workbook = Workbook.create();
const summary = workbook.worksheets.add("Control Summary");
const monthly = workbook.worksheets.add("Monthly Reconciliation");
const team = workbook.worksheets.add("Team KPI Reconciliation");
const validation = workbook.worksheets.add("Validation Log");
const metrics = workbook.worksheets.add("Metric Dictionary");

for (const sheet of [summary, monthly, team, validation, metrics]) {
  sheet.showGridLines = false;
}

// Monthly reconciliation: live formula checks.
titleBand(
  monthly,
  "A1:I1",
  "Monthly Backlog Reconciliation",
  "Control identity: opening backlog + new cases − resolved cases = ending backlog",
);
monthly.getRange("A4:I4").values = [[
  "Month",
  "Team",
  "Opening backlog",
  "New cases",
  "Resolved cases",
  "Expected ending",
  "Reported ending",
  "Variance",
  "Control status",
]];
styleTableHeader(monthly.getRange("A4:I4"));

const monthlyData = monthlyRows.slice(1).map((row) => [
  row[0],
  row[2],
  asNumber(row[3]),
  asNumber(row[4]),
  asNumber(row[5]),
  null,
  asNumber(row[6]),
  null,
  null,
]);
const monthlyStartRow = 5;
const monthlyEndRow = monthlyStartRow + monthlyData.length - 1;
monthly
  .getRange(`A${monthlyStartRow}:I${monthlyEndRow}`)
  .values = monthlyData;
monthly.getRange(`F${monthlyStartRow}`).formulas = [[
  `=C${monthlyStartRow}+D${monthlyStartRow}-E${monthlyStartRow}`,
]];
monthly
  .getRange(`F${monthlyStartRow}:F${monthlyEndRow}`)
  .fillDown();
monthly.getRange(`H${monthlyStartRow}`).formulas = [[
  `=G${monthlyStartRow}-F${monthlyStartRow}`,
]];
monthly
  .getRange(`H${monthlyStartRow}:H${monthlyEndRow}`)
  .fillDown();
monthly.getRange(`I${monthlyStartRow}`).formulas = [[
  `=IF(H${monthlyStartRow}=0,"PASS","FAIL")`,
]];
monthly
  .getRange(`I${monthlyStartRow}:I${monthlyEndRow}`)
  .fillDown();
monthly.getRange(`A${monthlyStartRow}:A${monthlyEndRow}`).format.numberFormat =
  "@";
monthly.getRange(`C${monthlyStartRow}:H${monthlyEndRow}`).format.numberFormat =
  "#,##0;[Red]-#,##0";
monthly.getRange(`A${monthlyStartRow}:I${monthlyEndRow}`).format.borders = {
  insideHorizontal: { style: "thin", color: COLORS.line },
};
applyStatusFormatting(monthly.getRange(`I${monthlyStartRow}:I${monthlyEndRow}`));
monthly.tables.add(
  `A4:I${monthlyEndRow}`,
  true,
  "MonthlyBacklogControl",
).style = "TableStyleMedium2";
monthly.freezePanes.freezeRows(4);
monthly.getRange("A:A").format.columnWidth = 12;
monthly.getRange("B:B").format.columnWidth = 24;
monthly.getRange("C:H").format.columnWidth = 16;
monthly.getRange("I:I").format.columnWidth = 15;

// Team KPI reconciliation.
titleBand(
  team,
  "A1:S1",
  "Team KPI Reconciliation",
  "Apr–Jun 2026 performance with a formula-based commercial exposure control",
);
const teamHeaders = [
  "Team ID",
  "Team",
  "New cases",
  "Resolved",
  "Response SLA",
  "Resolution SLA",
  "Median hours",
  "P90 hours",
  "Reopen rate",
  "Handoff rate",
  "Open backlog",
  "Overdue",
  "Resolved exposure",
  "Potential exposure",
  "Average CSAT",
  "Reported total exposure",
  "Expected exposure",
  "Variance",
  "Control status",
];
team.getRange("A4:S4").values = [teamHeaders];
styleTableHeader(team.getRange("A4:S4"));

const teamInput = teamRows.slice(1).map((row) => [
  asNumber(row[0]),
  row[1],
  asNumber(row[2]),
  asNumber(row[3]),
  asNumber(row[4]),
  asNumber(row[5]),
  asNumber(row[6]),
  asNumber(row[7]),
  asNumber(row[8]),
  asNumber(row[9]),
  asNumber(row[10]),
  asNumber(row[11]),
  asNumber(row[12]),
  asNumber(row[13]),
  asNumber(row[14]),
  asNumber(row[15]),
  null,
  null,
  null,
]);
const teamStartRow = 5;
const teamEndRow = teamStartRow + teamInput.length - 1;
team.getRange(`A${teamStartRow}:S${teamEndRow}`).values = teamInput;
team.getRange(`Q${teamStartRow}`).formulas = [[
  `=M${teamStartRow}+N${teamStartRow}`,
]];
team.getRange(`Q${teamStartRow}:Q${teamEndRow}`).fillDown();
team.getRange(`R${teamStartRow}`).formulas = [[
  `=P${teamStartRow}-Q${teamStartRow}`,
]];
team.getRange(`R${teamStartRow}:R${teamEndRow}`).fillDown();
team.getRange(`S${teamStartRow}`).formulas = [[
  `=IF(R${teamStartRow}=0,"PASS","FAIL")`,
]];
team.getRange(`S${teamStartRow}:S${teamEndRow}`).fillDown();
team.getRange(`E${teamStartRow}:F${teamEndRow}`).format.numberFormat = "0.0%";
team.getRange(`I${teamStartRow}:J${teamEndRow}`).format.numberFormat = "0.0%";
team.getRange(`G${teamStartRow}:H${teamEndRow}`).format.numberFormat = "0.0";
team.getRange(`M${teamStartRow}:N${teamEndRow}`).format.numberFormat =
  "$#,##0;[Red]-$#,##0";
team.getRange(`P${teamStartRow}:R${teamEndRow}`).format.numberFormat =
  "$#,##0;[Red]-$#,##0";
team.getRange(`O${teamStartRow}:O${teamEndRow}`).format.numberFormat = "0.00";
team.getRange(`A${teamStartRow}:S${teamEndRow}`).format.borders = {
  insideHorizontal: { style: "thin", color: COLORS.line },
};
applyStatusFormatting(team.getRange(`S${teamStartRow}:S${teamEndRow}`));
team.getRange(`F${teamStartRow}:F${teamEndRow}`).conditionalFormats.add(
  "colorScale",
  {
    colors: [COLORS.lightRed, COLORS.lightAmber, COLORS.lightGreen],
    thresholds: ["min", "50%", "max"],
  },
);
team.tables.add(
  `A4:S${teamEndRow}`,
  true,
  "TeamKPIControl",
).style = "TableStyleMedium2";
team.freezePanes.freezeRows(4);
team.freezePanes.freezeColumns(2);
team.getRange("A:A").format.columnWidth = 9;
team.getRange("B:B").format.columnWidth = 24;
team.getRange("C:L").format.columnWidth = 14;
team.getRange("M:R").format.columnWidth = 17;
team.getRange("S:S").format.columnWidth = 15;

// Validation log combines generator and independent checks.
titleBand(
  validation,
  "A1:D1",
  "Validation Log",
  "Two layers: generator integrity checks and independent persisted-output recalculation",
);
validation.getRange("A4:D4").values = [[
  "Validation layer",
  "Check",
  "Status",
  "Observed value",
]];
styleTableHeader(validation.getRange("A4:D4"));
const validationData = [
  ...generationValidation.slice(1).map((row) => [
    "Generator",
    row[0],
    row[1],
    row[2],
  ]),
  ...independentValidation.slice(1).map((row) => [
    "Independent",
    row[0],
    row[1],
    row[2],
  ]),
];
const validationStartRow = 5;
const validationEndRow = validationStartRow + validationData.length - 1;
validation
  .getRange(`A${validationStartRow}:D${validationEndRow}`)
  .values = validationData;
validation.getRange(`A${validationStartRow}:D${validationEndRow}`).format = {
  borders: {
    insideHorizontal: { style: "thin", color: COLORS.line },
  },
  wrapText: true,
  verticalAlignment: "center",
};
applyStatusFormatting(
  validation.getRange(`C${validationStartRow}:C${validationEndRow}`),
);
validation.tables.add(
  `A4:D${validationEndRow}`,
  true,
  "ValidationLog",
).style = "TableStyleMedium2";
validation.freezePanes.freezeRows(4);
validation.getRange("A:A").format.columnWidth = 16;
validation.getRange("B:B").format.columnWidth = 34;
validation.getRange("C:C").format.columnWidth = 12;
validation.getRange("D:D").format.columnWidth = 66;

// Metric dictionary.
titleBand(
  metrics,
  "A1:F1",
  "Metric Dictionary",
  "Definitions, denominators, windows, and decision-use caveats",
);
metrics.getRange("A4:F4").values = [[
  "Metric",
  "Definition",
  "Calculation",
  "Denominator / grain",
  "Reporting window",
  "Caveat",
]];
styleTableHeader(metrics.getRange("A4:F4"));
const metricRows = [
  [
    "Response SLA compliance",
    "Cases receiving a human agent response within the effective SLA target.",
    "Met response cases ÷ cases opened",
    "One case; automated acknowledgements excluded",
    "Opened in selected period",
    "Target is effective-dated by segment and priority.",
  ],
  [
    "Resolution SLA compliance",
    "Closed cases resolved within active service time allowed.",
    "Met resolution cases ÷ closed cases",
    "One closed case",
    "Closed in selected period",
    "Waiting on customer pauses the SLA clock.",
  ],
  [
    "Open backlog",
    "Cases open at the end of the snapshot day.",
    "Distinct open case IDs",
    "Case × day snapshot",
    "Latest day or daily trend",
    "Stock measure; do not sum across days.",
  ],
  [
    "Overdue backlog",
    "Open cases whose accumulated active time exceeds their resolution target.",
    "Sum of overdue flags",
    "Open case at snapshot",
    "Latest day",
    "Uses active, not elapsed, time.",
  ],
  [
    "Reopen rate",
    "Share of opened cases that returned to active work after resolution.",
    "Reopened cases ÷ cases opened",
    "One case",
    "Opened in selected period",
    "Late reopens may make recent cohorts look better.",
  ],
  [
    "Handoff rate",
    "Share of cases touched by more than one team.",
    "Cases with ≥1 handoff ÷ cases opened",
    "One case",
    "Opened in selected period",
    "A handoff can be appropriate; interpret with delay.",
  ],
  [
    "P90 active resolution time",
    "Time below which 90% of closed-case active resolution durations fall.",
    "90th percentile of active minutes ÷ 60",
    "One closed case",
    "Closed in selected period",
    "Sensitive to long-tail process stalls.",
  ],
  [
    "Commercial SLA exposure",
    "Service credits already triggered plus current potential overdue credits.",
    "Resolved exposure + potential open exposure",
    "Case-level service-credit amount",
    "Selected close period + latest backlog",
    "Exposure is not recognised accounting liability.",
  ],
  [
    "Backlog reconciliation",
    "Stock-flow control proving monthly backlog movement.",
    "Opening + new − resolved − ending",
    "Team-month",
    "Each calendar month",
    "Must equal zero before release.",
  ],
  [
    "Stalled process rate",
    "Share of cases with active duration at least twice the resolution target after the process change.",
    "Stalled cases ÷ cases opened",
    "One case",
    "Opened from 2026-02-01",
    "Diagnostic signal, not a contractual SLA measure.",
  ],
];
const metricStartRow = 5;
const metricEndRow = metricStartRow + metricRows.length - 1;
metrics.getRange(`A${metricStartRow}:F${metricEndRow}`).values = metricRows;
metrics.getRange(`A${metricStartRow}:F${metricEndRow}`).format = {
  wrapText: true,
  verticalAlignment: "top",
  borders: {
    insideHorizontal: { style: "thin", color: COLORS.line },
  },
};
metrics.getRange(`A${metricStartRow}:A${metricEndRow}`).format.font = {
  bold: true,
  color: COLORS.ink,
};
metrics.tables.add(
  `A4:F${metricEndRow}`,
  true,
  "MetricDictionary",
).style = "TableStyleMedium2";
metrics.freezePanes.freezeRows(4);
metrics.getRange("A:A").format.columnWidth = 25;
metrics.getRange("B:B").format.columnWidth = 48;
metrics.getRange("C:C").format.columnWidth = 37;
metrics.getRange("D:D").format.columnWidth = 34;
metrics.getRange("E:E").format.columnWidth = 25;
metrics.getRange("F:F").format.columnWidth = 44;
metrics
  .getRange(`${metricStartRow}:${metricEndRow}`)
  .format.rowHeight = 48;

// Control summary: all headline values are formulas linked to the control tabs.
titleBand(
  summary,
  "A1:I1",
  "Service Operations & SLA Control Summary",
  "Synthetic B2B case-management data | as at 30 Jun 2026 | all controls must pass before dashboard release",
);
summary.getRange("A4:B4").merge();
summary.getRange("C4:D4").merge();
summary.getRange("E4:F4").merge();
summary.getRange("G4:I4").merge();
summary.getRange("A4").values = [["Open backlog"]];
summary.getRange("C4").values = [["Overdue backlog"]];
summary.getRange("E4").values = [["Commercial exposure"]];
summary.getRange("G4").values = [["Control failures"]];
for (const range of ["A4:B4", "C4:D4", "E4:F4", "G4:I4"]) {
  styleSectionHeader(summary.getRange(range));
}

summary.getRange("A5:B7").merge();
summary.getRange("C5:D7").merge();
summary.getRange("E5:F7").merge();
summary.getRange("G5:I7").merge();
summary.getRange("A5").formulas = [[
  `=SUM('Team KPI Reconciliation'!K${teamStartRow}:K${teamEndRow})`,
]];
summary.getRange("C5").formulas = [[
  `=SUM('Team KPI Reconciliation'!L${teamStartRow}:L${teamEndRow})`,
]];
summary.getRange("E5").formulas = [[
  `=SUM('Team KPI Reconciliation'!P${teamStartRow}:P${teamEndRow})`,
]];
summary.getRange("G5").formulas = [[
  `=COUNTIF('Monthly Reconciliation'!I${monthlyStartRow}:I${monthlyEndRow},"FAIL")+COUNTIF('Team KPI Reconciliation'!S${teamStartRow}:S${teamEndRow},"FAIL")+COUNTIF('Validation Log'!C${validationStartRow}:C${validationEndRow},"FAIL")`,
]];
for (const range of ["A5:B7", "C5:D7", "E5:F7", "G5:I7"]) {
  summary.getRange(range).format = {
    fill: COLORS.soft,
    font: { bold: true, color: COLORS.ink, size: 24 },
    horizontalAlignment: "center",
    verticalAlignment: "center",
    borders: { preset: "outside", style: "thin", color: COLORS.line },
  };
}
summary.getRange("A5:B7").format.numberFormat = "#,##0";
summary.getRange("C5:D7").format.numberFormat = "#,##0";
summary.getRange("E5:F7").format.numberFormat = "$#,##0";
summary.getRange("G5:I7").format.numberFormat = "0";
summary.getRange("G5:I7").conditionalFormats.add("cellIs", {
  operator: "equal",
  formula: 0,
  format: { fill: COLORS.lightGreen, font: { color: COLORS.green } },
});
summary.getRange("G5:I7").conditionalFormats.add("cellIs", {
  operator: "greaterThan",
  formula: 0,
  format: { fill: COLORS.lightRed, font: { color: COLORS.red } },
});

summary.getRange("A10:I10").merge();
summary.getRange("A10").values = [["Decision readout"]];
styleSectionHeader(summary.getRange("A10:I10"));
summary.getRange("A11:I13").merge();
summary.getRange("A11").values = [[
  "Billing Operations carries 173 of 195 overdue cases. Payment Verification alone contributes 172 overdue cases and shows a 51.1% resolution SLA rate with 22.2% rework. Prioritise the verification workflow and exception routing before adding broad capacity.",
]];
summary.getRange("A11:I13").format = {
  fill: COLORS.lightAmber,
  font: { color: COLORS.ink, size: 12 },
  wrapText: true,
  verticalAlignment: "center",
  borders: { preset: "outside", style: "thin", color: COLORS.amber },
};

summary.getRange("A15:C15").values = [[
  "Team",
  "Open backlog",
  "Overdue",
]];
styleTableHeader(summary.getRange("A15:C15"));
for (let index = 0; index < 4; index += 1) {
  const summaryRow = 16 + index;
  const sourceRow = teamStartRow + index;
  summary.getRange(`A${summaryRow}:C${summaryRow}`).formulas = [[
    `='Team KPI Reconciliation'!B${sourceRow}`,
    `='Team KPI Reconciliation'!K${sourceRow}`,
    `='Team KPI Reconciliation'!L${sourceRow}`,
  ]];
}
summary.getRange("B16:C19").format.numberFormat = "#,##0";
summary.getRange("A15:C19").format.borders = {
  insideHorizontal: { style: "thin", color: COLORS.line },
  outside: { style: "thin", color: COLORS.line },
};

const backlogChart = summary.charts.add("bar", summary.getRange("A15:C19"));
backlogChart.title = "Open and overdue backlog by team";
backlogChart.hasLegend = true;
backlogChart.xAxis = { axisType: "textAxis", textStyle: { fontSize: 9 } };
backlogChart.yAxis = { numberFormatCode: "#,##0", min: 0 };
backlogChart.setPosition("E15", "I28");

summary.getRange("A22:D22").merge();
summary.getRange("A22").values = [["Recommended first intervention"]];
styleSectionHeader(summary.getRange("A22:D22"));
summary.getRange("A23:D28").merge();
summary.getRange("A23").values = [[
  "1. Fix verification exception rules and ownership.\n2. Add an aged-case triage queue for Payment Verification.\n3. Track resolution SLA, reopen rate and 15+ day backlog weekly.\n4. Reassess staffing only after four weeks of process-control data.",
]];
summary.getRange("A23:D28").format = {
  fill: COLORS.lightTeal,
  font: { color: COLORS.ink, size: 11 },
  wrapText: true,
  verticalAlignment: "top",
  borders: { preset: "outside", style: "thin", color: COLORS.teal },
};
summary.getRange("A:I").format.columnWidth = 15;
summary.getRange("A:A").format.columnWidth = 22;
summary.getRange("E:I").format.columnWidth = 16;
summary.freezePanes.freezeRows(2);

await fs.mkdir(previewDir, { recursive: true });
for (const sheetName of [
  "Control Summary",
  "Monthly Reconciliation",
  "Team KPI Reconciliation",
  "Validation Log",
  "Metric Dictionary",
]) {
  const preview = await workbook.render({
    sheetName,
    autoCrop: "all",
    scale: 1,
    format: "png",
  });
  const safeName = sheetName.toLowerCase().replaceAll(" ", "-");
  await fs.writeFile(
    path.join(previewDir, `${safeName}.png`),
    new Uint8Array(await preview.arrayBuffer()),
  );
}

const inspection = await workbook.inspect({
  kind: "workbook,sheet,table",
  maxChars: 8000,
  tableMaxRows: 8,
  tableMaxCols: 8,
  tableMaxCellChars: 120,
});
await fs.writeFile(
  path.join(outputDir, "workbook-inspection.txt"),
  inspection.ndjson,
  "utf8",
);

const formulas = await workbook.inspect({
  kind: "formula",
  maxChars: 10000,
  options: { maxResults: 500 },
});
await fs.writeFile(
  path.join(outputDir, "formula-inspection.txt"),
  formulas.ndjson,
  "utf8",
);

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(
  path.join(outputDir, "service_operations_sla_reconciliation.xlsx"),
);

console.log(
  JSON.stringify(
    {
      workbook: path.join(
        outputDir,
        "service_operations_sla_reconciliation.xlsx",
      ),
      previews: previewDir,
      sheets: 5,
      monthly_control_rows: monthlyData.length,
      validation_checks: validationData.length,
    },
    null,
    2,
  ),
);
