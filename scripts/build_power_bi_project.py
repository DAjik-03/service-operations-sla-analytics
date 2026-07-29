"""Build a portable two-page Power BI Project (PBIP/PBIR + TMDL).

The Power BI semantic model imports the persisted, SQL-shaped reporting
snapshots as embedded Base64 CSV content. This keeps the portfolio artifact
portable while the SQL Server scripts remain the governed source-of-truth path.
"""

from __future__ import annotations

import base64
import csv
import io
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
POWER_BI = ROOT / "power-bi"
NAME = "ServiceOperationsSLA"
MODEL_DIR = POWER_BI / f"{NAME}.SemanticModel"
REPORT_DIR = POWER_BI / f"{NAME}.Report"
MODEL_DEFINITION = MODEL_DIR / "definition"
REPORT_DEFINITION = REPORT_DIR / "definition"
PAGES_DIR = REPORT_DEFINITION / "pages"
THEME_FILE = "ServiceOpsTheme-20260730.json"

VISUAL_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/"
    "definition/visualContainer/2.9.0/schema.json"
)
PAGE_SCHEMA = (
    "https://developer.microsoft.com/json-schemas/fabric/item/report/"
    "definition/page/2.1.0/schema.json"
)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def write_json(path: Path, content: dict[str, Any]) -> None:
    write_text(path, json.dumps(content, indent=2, ensure_ascii=False) + "\n")


def quote_tmdl(name: str) -> str:
    if any(character in name for character in " .=:'-%"):
        return "'" + name.replace("'", "''") + "'"
    return name


def embedded_csv(csv_text: str) -> str:
    return base64.b64encode(csv_text.encode("utf-8")).decode("ascii")


def filtered_csv(path: Path, predicate: Any) -> str:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = [row for row in reader if predicate(row)]
        fieldnames = reader.fieldnames
    if fieldnames is None:
        raise ValueError(f"No header found in {path}")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def table_tmdl(
    table_name: str,
    csv_text: str,
    columns: list[dict[str, str]],
    measures: list[dict[str, str]],
) -> str:
    table_ref = quote_tmdl(table_name)
    lines = [f"table {table_ref}", ""]

    for measure in measures:
        lines.extend(
            [
                f"\t/// {measure['description']}",
                (
                    f"\tmeasure {quote_tmdl(measure['name'])} = "
                    f"{measure['expression']}"
                ),
                f"\t\tformatString: {measure['format']}",
                "",
            ]
        )

    for column in columns:
        lines.extend(
            [
                f"\tcolumn {quote_tmdl(column['name'])}",
                f"\t\tdataType: {column['data_type']}",
                "\t\tsummarizeBy: none",
                f"\t\tsourceColumn: {column['source']}",
                "",
            ]
        )

    type_steps = []
    for column in columns:
        type_steps.append(
            '{"'
            + column["source"]
            + '", '
            + column["m_type"]
            + "}"
        )

    payload = embedded_csv(csv_text)
    lines.extend(
        [
            f"\tpartition {table_ref} = m",
            "\t\tmode: import",
            "\t\tsource =",
            "\t\t\tlet",
            (
                "\t\t\t\tEmbeddedCsv = Binary.FromText("
                f'"{payload}", BinaryEncoding.Base64),'
            ),
            (
                "\t\t\t\tParsedCsv = Csv.Document("
                f"EmbeddedCsv, [Delimiter=\",\", Columns={len(columns)}, "
                "Encoding=65001, QuoteStyle=QuoteStyle.Csv]),"
            ),
            (
                "\t\t\t\tPromotedHeaders = Table.PromoteHeaders("
                "ParsedCsv, [PromoteAllScalars=true]),"
            ),
            (
                "\t\t\t\tTypedColumns = Table.TransformColumnTypes("
                f"PromotedHeaders, {{{','.join(type_steps)}}}, \"en-NZ\")"
            ),
            "\t\t\tin",
            "\t\t\t\tTypedColumns",
            "",
        ]
    )
    return "\n".join(lines)


def literal_string(value: str) -> dict[str, Any]:
    escaped = value.replace("'", "''")
    return {"expr": {"Literal": {"Value": f"'{escaped}'"}}}


def literal_bool(value: bool) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": "true" if value else "false"}}}


def literal_number(value: int | float) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": f"{value}D"}}}


def solid_color(value: str) -> dict[str, Any]:
    return {"solid": {"color": literal_string(value)}}


def column_field(table: str, property_name: str) -> dict[str, Any]:
    return {
        "Column": {
            "Expression": {"SourceRef": {"Entity": table}},
            "Property": property_name,
        }
    }


def measure_field(table: str, property_name: str) -> dict[str, Any]:
    return {
        "Measure": {
            "Expression": {"SourceRef": {"Entity": table}},
            "Property": property_name,
        }
    }


def projection(
    table: str,
    property_name: str,
    field_kind: str,
    *,
    active: bool = False,
) -> dict[str, Any]:
    field = (
        column_field(table, property_name)
        if field_kind == "column"
        else measure_field(table, property_name)
    )
    result: dict[str, Any] = {
        "field": field,
        "queryRef": f"{table}.{property_name}",
        "nativeQueryRef": property_name,
    }
    if active:
        result["active"] = True
    return result


def visual_container_objects(
    title: str,
    *,
    background: str = "#FFFFFF",
    border: str = "#D8E0E8",
    show_title: bool = True,
) -> dict[str, Any]:
    return {
        "title": [
            {
                "properties": {
                    "show": literal_bool(show_title),
                    "text": literal_string(title),
                    "fontSize": literal_number(12),
                    "fontColor": solid_color("#0B1F33"),
                    "bold": literal_bool(True),
                }
            }
        ],
        "background": [
            {
                "properties": {
                    "show": literal_bool(True),
                    "color": solid_color(background),
                    "transparency": literal_number(0),
                }
            }
        ],
        "border": [
            {
                "properties": {
                    "show": literal_bool(True),
                    "color": solid_color(border),
                    "radius": literal_number(6),
                    "width": literal_number(1),
                }
            }
        ],
        "visualHeader": [{"properties": {"show": literal_bool(False)}}],
        "padding": [
            {
                "properties": {
                    "top": literal_number(6),
                    "bottom": literal_number(6),
                    "left": literal_number(6),
                    "right": literal_number(6),
                }
            }
        ],
    }


def visual_base(
    visual_id: str,
    position: dict[str, int],
    visual_type: str,
    *,
    query_state: dict[str, Any] | None = None,
    objects: dict[str, Any] | None = None,
    vco: dict[str, Any] | None = None,
) -> dict[str, Any]:
    visual: dict[str, Any] = {"visualType": visual_type}
    if query_state:
        visual["query"] = {"queryState": query_state}
    if objects:
        visual["objects"] = objects
    if vco:
        visual["visualContainerObjects"] = vco
    return {
        "$schema": VISUAL_SCHEMA,
        "name": visual_id,
        "position": position,
        "visual": visual,
    }


def textbox(
    visual_id: str,
    position: dict[str, int],
    text: str,
    *,
    font_size: str,
    color: str,
    bold: bool = False,
    background: str | None = None,
    border: str | None = None,
) -> dict[str, Any]:
    text_style: dict[str, Any] = {
        "fontFamily": "Segoe UI Semibold" if bold else "Segoe UI",
        "fontSize": font_size,
        "color": color,
    }
    if bold:
        text_style["fontWeight"] = "bold"
    visual = visual_base(
        visual_id,
        position,
        "textbox",
        objects={
            "general": [
                {
                    "properties": {
                        "paragraphs": [
                            {
                                "textRuns": [
                                    {"value": text, "textStyle": text_style}
                                ],
                                "horizontalTextAlignment": "left",
                            }
                        ]
                    }
                }
            ]
        },
    )
    if background or border:
        visual["visual"]["visualContainerObjects"] = {
            "background": [
                {
                    "properties": {
                        "show": literal_bool(background is not None),
                        "color": solid_color(background or "#FFFFFF"),
                        "transparency": literal_number(0),
                    }
                }
            ],
            "border": [
                {
                    "properties": {
                        "show": literal_bool(border is not None),
                        "color": solid_color(border or "#FFFFFF"),
                        "radius": literal_number(6),
                        "width": literal_number(1),
                    }
                }
            ],
            "padding": [
                {
                    "properties": {
                        "top": literal_number(10),
                        "bottom": literal_number(10),
                        "left": literal_number(12),
                        "right": literal_number(12),
                    }
                }
            ],
            "visualHeader": [{"properties": {"show": literal_bool(False)}}],
        }
    return visual


def card_visual(
    visual_id: str,
    position: dict[str, int],
    measures: list[tuple[str, str]],
) -> dict[str, Any]:
    projections = [
        projection(table, measure, "measure") for table, measure in measures
    ]
    return visual_base(
        visual_id,
        position,
        "cardVisual",
        query_state={"Data": {"projections": projections}},
        objects={
            "value": [
                {
                    "properties": {
                        "show": literal_bool(True),
                        "fontSize": literal_number(22),
                        "bold": literal_bool(True),
                        "fontColor": solid_color("#0B1F33"),
                        "labelDisplayUnits": literal_string("0"),
                    },
                    "selector": {"id": "default"},
                }
            ],
            "label": [
                {
                    "properties": {
                        "show": literal_bool(True),
                        "fontSize": literal_number(10),
                        "fontColor": solid_color("#5F6B7A"),
                    },
                    "selector": {"id": "default"},
                }
            ],
            "outline": [
                {
                    "properties": {"show": literal_bool(False)},
                    "selector": {"id": "default"},
                }
            ],
        },
        vco=visual_container_objects(
            "",
            background="#FFFFFF",
            border="#D8E0E8",
            show_title=False,
        ),
    )


def line_chart(
    visual_id: str,
    position: dict[str, int],
    *,
    table: str,
    category: str,
    measure_table: str,
    measure: str,
    title: str,
    series: str | None = None,
) -> dict[str, Any]:
    query_state: dict[str, Any] = {
        "Category": {
            "projections": [projection(table, category, "column", active=True)]
        },
        "Y": {
            "projections": [
                projection(measure_table, measure, "measure")
            ]
        },
    }
    if series:
        query_state["Series"] = {
            "projections": [projection(table, series, "column")]
        }
    objects: dict[str, Any] = {
        "categoryAxis": [
            {
                "properties": {
                    "show": literal_bool(True),
                    "axisType": literal_string("Categorical"),
                    "fontSize": literal_number(9),
                }
            }
        ],
        "valueAxis": [
            {
                "properties": {
                    "show": literal_bool(True),
                    "fontSize": literal_number(9),
                    "gridlineShow": literal_bool(True),
                    "gridlineStyle": literal_string("dotted"),
                    "gridlineColor": solid_color("#D8E0E8"),
                }
            }
        ],
        "legend": [
            {
                "properties": {
                    "show": literal_bool(series is not None),
                    "position": literal_string("BottomCenter"),
                    "fontSize": literal_number(9),
                }
            }
        ],
    }
    return visual_base(
        visual_id,
        position,
        "lineChart",
        query_state=query_state,
        objects=objects,
        vco=visual_container_objects(title),
    )


def bar_chart(
    visual_id: str,
    position: dict[str, int],
    *,
    table: str,
    category: str,
    measures: list[tuple[str, str]],
    title: str,
) -> dict[str, Any]:
    return visual_base(
        visual_id,
        position,
        "clusteredBarChart",
        query_state={
            "Category": {
                "projections": [
                    projection(table, category, "column", active=True)
                ]
            },
            "Y": {
                "projections": [
                    projection(measure_table, measure, "measure")
                    for measure_table, measure in measures
                ]
            },
        },
        objects={
            "categoryAxis": [
                {
                    "properties": {
                        "show": literal_bool(True),
                        "fontSize": literal_number(9),
                    }
                }
            ],
            "valueAxis": [
                {
                    "properties": {
                        "show": literal_bool(True),
                        "fontSize": literal_number(9),
                        "gridlineShow": literal_bool(True),
                        "gridlineStyle": literal_string("dotted"),
                        "gridlineColor": solid_color("#D8E0E8"),
                    }
                }
            ],
            "legend": [
                {
                    "properties": {
                        "show": literal_bool(len(measures) > 1),
                        "position": literal_string("BottomCenter"),
                        "fontSize": literal_number(9),
                    }
                }
            ],
            "labels": [
                {
                    "properties": {
                        "show": literal_bool(True),
                        "fontSize": literal_number(9),
                    }
                }
            ],
        },
        vco=visual_container_objects(title),
    )


def table_visual(
    visual_id: str,
    position: dict[str, int],
    *,
    fields: list[tuple[str, str, str]],
    title: str,
) -> dict[str, Any]:
    return visual_base(
        visual_id,
        position,
        "tableEx",
        query_state={
            "Values": {
                "projections": [
                    projection(table, property_name, kind)
                    for table, property_name, kind in fields
                ]
            }
        },
        objects={
            "columnHeaders": [
                {
                    "properties": {
                        "columnAdjustment": literal_string("growToFit"),
                        "autoSizeColumnWidth": literal_bool(True),
                        "wordWrap": literal_bool(True),
                    }
                }
            ]
        },
        vco=visual_container_objects(title),
    )


def position(
    x: int,
    y: int,
    width: int,
    height: int,
    z: int,
) -> dict[str, int]:
    return {
        "x": x,
        "y": y,
        "z": z,
        "width": width,
        "height": height,
        "tabOrder": z,
    }


def build_semantic_model() -> None:
    source_dir = ROOT / "outputs" / "power_bi"
    team_csv = (source_dir / "team_performance.csv").read_text(encoding="utf-8")
    monthly_csv = (source_dir / "monthly_operations.csv").read_text(
        encoding="utf-8"
    )
    billing_monthly_csv = filtered_csv(
        source_dir / "monthly_operations.csv",
        lambda row: row["team_name"] == "Billing Operations",
    )
    billing_driver_csv = filtered_csv(
        source_dir / "driver_breakdown.csv",
        lambda row: row["team_name"] == "Billing Operations",
    )

    write_json(
        MODEL_DIR / "definition.pbism",
        {
            "$schema": (
                "https://developer.microsoft.com/json-schemas/fabric/item/"
                "semanticModel/definitionProperties/1.0.0/schema.json"
            ),
            "version": "4.2",
            "settings": {"qnaEnabled": True},
        },
    )
    write_json(
        MODEL_DIR / ".platform",
        {
            "version": "2.0",
            "$schema": (
                "https://developer.microsoft.com/json-schemas/fabric/"
                "gitIntegration/platformProperties/2.0.0/schema.json"
            ),
            "config": {
                "version": "2.0",
                "logicalId": "8a0e1ef1-8c5c-4505-b77e-8cd2f5d9ebd6"
            },
            "metadata": {
                "type": "SemanticModel",
                "displayName": "Service Operations SLA Analytics",
                "description": (
                    "Portable semantic model backed by validated synthetic "
                    "service-operations reporting snapshots."
                ),
            },
        },
    )
    write_text(
        MODEL_DEFINITION / "database.tmdl",
        "\n".join(
            [
                "database ServiceOperationsSLA",
                "\tcompatibilityLevel: 1702",
                "\tcompatibilityMode: powerBI",
                "\tlanguage: 1033",
                "",
            ]
        ),
    )
    write_text(
        MODEL_DEFINITION / "model.tmdl",
        "\n".join(
            [
                "model Model",
                "\tculture: en-NZ",
                "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
                "\tsourceQueryCulture: en-NZ",
                "",
                "ref table 'Team Performance'",
                "ref table 'Monthly Operations'",
                "ref table 'Billing Monthly'",
                "ref table 'Billing Drivers'",
                "",
            ]
        ),
    )

    team_columns = [
        {"name": "Team ID", "source": "team_id", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Team", "source": "team_name", "data_type": "string", "m_type": "type text"},
        {"name": "New Cases", "source": "new_cases", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Resolved Cases", "source": "resolved_cases", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Response SLA Rate", "source": "response_sla_compliance", "data_type": "double", "m_type": "type number"},
        {"name": "Resolution SLA Rate", "source": "resolution_sla_compliance", "data_type": "double", "m_type": "type number"},
        {"name": "Median Resolution Hours", "source": "median_resolution_hours", "data_type": "double", "m_type": "type number"},
        {"name": "P90 Resolution Hours", "source": "p90_resolution_hours", "data_type": "double", "m_type": "type number"},
        {"name": "Reopen Rate", "source": "reopen_rate", "data_type": "double", "m_type": "type number"},
        {"name": "Handoff Rate", "source": "handoff_rate", "data_type": "double", "m_type": "type number"},
        {"name": "Open Backlog", "source": "open_backlog", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Overdue Backlog", "source": "overdue_backlog", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Resolved Exposure NZD", "source": "resolved_credit_exposure_nzd", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Potential Exposure NZD", "source": "potential_credit_exposure_nzd", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Average CSAT", "source": "average_csat", "data_type": "double", "m_type": "type number"},
        {"name": "Commercial Exposure NZD", "source": "commercial_exposure_nzd", "data_type": "int64", "m_type": "Int64.Type"},
    ]
    team_measures = [
        {"name": "Open Backlog", "description": "Open cases at the latest daily snapshot.", "expression": "SUM('Team Performance'[Open Backlog])", "format": "#,##0"},
        {"name": "Overdue Backlog", "description": "Open cases beyond their active resolution target.", "expression": "SUM('Team Performance'[Overdue Backlog])", "format": "#,##0"},
        {"name": "Commercial Exposure", "description": "Resolved and potential SLA service-credit exposure.", "expression": "SUM('Team Performance'[Commercial Exposure NZD])", "format": "NZ$ #,##0"},
        {"name": "Response SLA %", "description": "Case-weighted first human response SLA compliance.", "expression": "DIVIDE(SUMX('Team Performance', 'Team Performance'[Response SLA Rate] * 'Team Performance'[New Cases]), SUM('Team Performance'[New Cases]))", "format": "0.0%"},
        {"name": "Resolution SLA %", "description": "Case-weighted resolution SLA compliance.", "expression": "DIVIDE(SUMX('Team Performance', 'Team Performance'[Resolution SLA Rate] * 'Team Performance'[Resolved Cases]), SUM('Team Performance'[Resolved Cases]))", "format": "0.0%"},
        {"name": "Reopen Rate %", "description": "Case-weighted share of opened cases that reopened.", "expression": "DIVIDE(SUMX('Team Performance', 'Team Performance'[Reopen Rate] * 'Team Performance'[New Cases]), SUM('Team Performance'[New Cases]))", "format": "0.0%"},
        {"name": "Open Backlog by Team", "description": "Open backlog measure used for team comparisons.", "expression": "SUM('Team Performance'[Open Backlog])", "format": "#,##0"},
        {"name": "Overdue Backlog by Team", "description": "Overdue backlog measure used for team comparisons.", "expression": "SUM('Team Performance'[Overdue Backlog])", "format": "#,##0"},
        {"name": "Billing Open Backlog", "description": "Current open backlog for Billing Operations.", "expression": "CALCULATE([Open Backlog], 'Team Performance'[Team] = \"Billing Operations\")", "format": "#,##0"},
        {"name": "Billing Overdue Backlog", "description": "Current overdue backlog for Billing Operations.", "expression": "CALCULATE([Overdue Backlog], 'Team Performance'[Team] = \"Billing Operations\")", "format": "#,##0"},
        {"name": "Billing Resolution SLA %", "description": "Current resolution SLA compliance for Billing Operations.", "expression": "CALCULATE([Resolution SLA %], 'Team Performance'[Team] = \"Billing Operations\")", "format": "0.0%"},
    ]
    write_text(
        MODEL_DEFINITION / "tables" / "Team Performance.tmdl",
        table_tmdl("Team Performance", team_csv, team_columns, team_measures),
    )

    monthly_columns = [
        {"name": "Month", "source": "month", "data_type": "string", "m_type": "type text"},
        {"name": "Team ID", "source": "team_id", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Team", "source": "team_name", "data_type": "string", "m_type": "type text"},
        {"name": "Opening Backlog", "source": "opening_backlog", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "New Cases", "source": "new_cases", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Resolved Cases", "source": "resolved_cases", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Ending Backlog", "source": "ending_backlog", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Backlog Change", "source": "backlog_change", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Response SLA Rate", "source": "response_sla_compliance", "data_type": "double", "m_type": "type number"},
        {"name": "Resolution SLA Rate", "source": "resolution_sla_compliance", "data_type": "double", "m_type": "type number"},
        {"name": "Reopen Rate", "source": "reopen_rate", "data_type": "double", "m_type": "type number"},
        {"name": "Handoff Rate", "source": "handoff_rate", "data_type": "double", "m_type": "type number"},
        {"name": "Resolved Exposure NZD", "source": "resolved_credit_exposure_nzd", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Median Active Resolution Hours", "source": "median_active_resolution_hours", "data_type": "double", "m_type": "type number"},
        {"name": "P90 Active Resolution Hours", "source": "p90_active_resolution_hours", "data_type": "double", "m_type": "type number"},
    ]
    monthly_measures = [
        {"name": "Ending Backlog", "description": "Month-end open case backlog.", "expression": "SUM('Monthly Operations'[Ending Backlog])", "format": "#,##0"},
    ]
    write_text(
        MODEL_DEFINITION / "tables" / "Monthly Operations.tmdl",
        table_tmdl(
            "Monthly Operations",
            monthly_csv,
            monthly_columns,
            monthly_measures,
        ),
    )

    billing_monthly_measures = [
        {"name": "Billing Ending Backlog", "description": "Billing Operations month-end open backlog.", "expression": "SUM('Billing Monthly'[Ending Backlog])", "format": "#,##0"},
    ]
    write_text(
        MODEL_DEFINITION / "tables" / "Billing Monthly.tmdl",
        table_tmdl(
            "Billing Monthly",
            billing_monthly_csv,
            monthly_columns,
            billing_monthly_measures,
        ),
    )

    driver_columns = [
        {"name": "Team ID", "source": "team_id", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Team", "source": "team_name", "data_type": "string", "m_type": "type text"},
        {"name": "Case Type", "source": "case_type", "data_type": "string", "m_type": "type text"},
        {"name": "Cases", "source": "cases", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Open Cases", "source": "open_cases", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Overdue Open Cases", "source": "overdue_open_cases", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Response SLA Rate", "source": "response_sla_compliance", "data_type": "double", "m_type": "type number"},
        {"name": "Resolution SLA Rate", "source": "resolution_sla_compliance", "data_type": "double", "m_type": "type number"},
        {"name": "Reopen Rate", "source": "reopen_rate", "data_type": "double", "m_type": "type number"},
        {"name": "Handoff Rate", "source": "handoff_rate", "data_type": "double", "m_type": "type number"},
        {"name": "Stalled Process Rate", "source": "stalled_process_rate", "data_type": "double", "m_type": "type number"},
        {"name": "Median Resolution Hours", "source": "median_resolution_hours", "data_type": "double", "m_type": "type number"},
        {"name": "P90 Resolution Hours", "source": "p90_resolution_hours", "data_type": "double", "m_type": "type number"},
        {"name": "Resolved Exposure NZD", "source": "resolved_credit_exposure_nzd", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Potential Exposure NZD", "source": "potential_credit_exposure_nzd", "data_type": "int64", "m_type": "Int64.Type"},
        {"name": "Commercial Exposure NZD", "source": "commercial_exposure_nzd", "data_type": "int64", "m_type": "Int64.Type"},
    ]
    driver_measures = [
        {"name": "Driver Cases", "description": "Opened cases for the selected Billing case type.", "expression": "SUM('Billing Drivers'[Cases])", "format": "#,##0"},
        {"name": "Driver Open Cases", "description": "Open cases for the selected Billing case type.", "expression": "SUM('Billing Drivers'[Open Cases])", "format": "#,##0"},
        {"name": "Driver Overdue Cases", "description": "Overdue open cases for the selected Billing case type.", "expression": "SUM('Billing Drivers'[Overdue Open Cases])", "format": "#,##0"},
        {"name": "Driver Resolution SLA %", "description": "Case-weighted Billing driver resolution SLA compliance.", "expression": "DIVIDE(SUMX('Billing Drivers', 'Billing Drivers'[Resolution SLA Rate] * 'Billing Drivers'[Cases]), SUM('Billing Drivers'[Cases]))", "format": "0.0%"},
        {"name": "Driver Reopen Rate %", "description": "Case-weighted Billing driver reopen rate.", "expression": "DIVIDE(SUMX('Billing Drivers', 'Billing Drivers'[Reopen Rate] * 'Billing Drivers'[Cases]), SUM('Billing Drivers'[Cases]))", "format": "0.0%"},
        {"name": "Driver P90 Hours", "description": "Selected Billing driver p90 active resolution hours.", "expression": "MAX('Billing Drivers'[P90 Resolution Hours])", "format": "#,##0.0"},
        {"name": "Driver Commercial Exposure", "description": "Commercial SLA exposure for selected Billing case types.", "expression": "SUM('Billing Drivers'[Commercial Exposure NZD])", "format": "NZ$ #,##0"},
        {"name": "Payment Verification Overdue", "description": "Overdue Payment Verification cases in Billing Operations.", "expression": "CALCULATE([Driver Overdue Cases], 'Billing Drivers'[Case Type] = \"Payment Verification\")", "format": "#,##0"},
        {"name": "Payment Verification Resolution SLA %", "description": "Resolution SLA compliance for Payment Verification.", "expression": "CALCULATE([Driver Resolution SLA %], 'Billing Drivers'[Case Type] = \"Payment Verification\")", "format": "0.0%"},
        {"name": "Payment Verification Reopen Rate %", "description": "Reopen rate for Payment Verification.", "expression": "CALCULATE([Driver Reopen Rate %], 'Billing Drivers'[Case Type] = \"Payment Verification\")", "format": "0.0%"},
        {"name": "Payment Verification Exposure", "description": "Commercial SLA exposure for Payment Verification.", "expression": "CALCULATE([Driver Commercial Exposure], 'Billing Drivers'[Case Type] = \"Payment Verification\")", "format": "NZ$ #,##0"},
    ]
    write_text(
        MODEL_DEFINITION / "tables" / "Billing Drivers.tmdl",
        table_tmdl(
            "Billing Drivers",
            billing_driver_csv,
            driver_columns,
            driver_measures,
        ),
    )


def build_report() -> None:
    page_overview = "ReportSection0a1b2c3d4e5f60718293a4b5"
    page_root_cause = "ReportSection1b2c3d4e5f60718293a4b5c6"

    write_json(
        POWER_BI / f"{NAME}.pbip",
        {
            "$schema": (
                "https://developer.microsoft.com/json-schemas/fabric/pbip/"
                "pbipProperties/1.0.0/schema.json"
            ),
            "version": "1.0",
            "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
            "settings": {"enableAutoRecovery": True},
        },
    )
    write_json(
        REPORT_DIR / "definition.pbir",
        {
            "$schema": (
                "https://developer.microsoft.com/json-schemas/fabric/item/"
                "report/definitionProperties/2.0.0/schema.json"
            ),
            "version": "4.0",
            "datasetReference": {
                "byPath": {"path": f"../{NAME}.SemanticModel"}
            },
        },
    )
    write_json(
        REPORT_DIR / ".platform",
        {
            "version": "2.0",
            "$schema": (
                "https://developer.microsoft.com/json-schemas/fabric/"
                "gitIntegration/platformProperties/2.0.0/schema.json"
            ),
            "config": {
                "version": "2.0",
                "logicalId": "4a1f9b0e-4bd1-4bb5-95f8-9fdbaebfc782"
            },
            "metadata": {
                "type": "Report",
                "displayName": "Service Operations SLA Analytics",
                "description": (
                    "Two-page portfolio report for service operations, "
                    "backlog and SLA decision support."
                ),
            },
        },
    )
    write_json(
        REPORT_DEFINITION / "version.json",
        {
            "$schema": (
                "https://developer.microsoft.com/json-schemas/fabric/item/"
                "report/definition/versionMetadata/1.0.0/schema.json"
            ),
            "version": "2.0.0",
        },
    )
    write_json(
        REPORT_DEFINITION / "report.json",
        {
            "$schema": (
                "https://developer.microsoft.com/json-schemas/fabric/item/"
                "report/definition/report/3.3.0/schema.json"
            ),
            "themeCollection": {
                "customTheme": {
                    "name": THEME_FILE,
                    "reportVersionAtImport": {
                        "visual": "2.9.0",
                        "report": "3.3.0",
                        "page": "2.1.0",
                    },
                    "type": "RegisteredResources",
                }
            },
            "resourcePackages": [
                {
                    "name": "RegisteredResources",
                    "type": "RegisteredResources",
                    "items": [
                        {
                            "name": THEME_FILE,
                            "path": THEME_FILE,
                            "type": "CustomTheme",
                        }
                    ],
                }
            ],
            "settings": {
                "useStylableVisualContainerHeader": True,
                "useDefaultAggregateDisplayName": True,
            },
        },
    )
    write_json(
        PAGES_DIR / "pages.json",
        {
            "$schema": (
                "https://developer.microsoft.com/json-schemas/fabric/item/"
                "report/definition/pagesMetadata/1.0.0/schema.json"
            ),
            "pageOrder": [page_overview, page_root_cause],
            "activePageName": page_overview,
        },
    )

    page_one_visuals = [
        textbox(
            "01a1b2c3d4e5f6071829",
            position(20, 10, 1240, 56, 1000),
            "Service Operations & SLA Performance",
            font_size="25pt",
            color="#0B1F33",
            bold=True,
        ),
        textbox(
            "02a1b2c3d4e5f6071829",
            position(20, 70, 1240, 34, 2000),
            "Where is backlog accumulating, and what should operations improve first? | Apr–Jun 2026",
            font_size="11pt",
            color="#5F6B7A",
        ),
        card_visual(
            "03a1b2c3d4e5f6071829",
            position(20, 112, 1240, 138, 3000),
            [
                ("Team Performance", "Open Backlog"),
                ("Team Performance", "Overdue Backlog"),
                ("Team Performance", "Response SLA %"),
                ("Team Performance", "Resolution SLA %"),
                ("Team Performance", "Commercial Exposure"),
            ],
        ),
        line_chart(
            "04a1b2c3d4e5f6071829",
            position(20, 264, 760, 284, 4000),
            table="Monthly Operations",
            category="Month",
            series="Team",
            measure_table="Monthly Operations",
            measure="Ending Backlog",
            title="Month-end backlog by team",
        ),
        bar_chart(
            "05a1b2c3d4e5f6071829",
            position(796, 264, 464, 284, 5000),
            table="Team Performance",
            category="Team",
            measures=[
                ("Team Performance", "Open Backlog by Team"),
                ("Team Performance", "Overdue Backlog by Team"),
            ],
            title="Current open and overdue backlog",
        ),
        table_visual(
            "06a1b2c3d4e5f6071829",
            position(20, 562, 1240, 142, 6000),
            fields=[
                ("Team Performance", "Team", "column"),
                ("Team Performance", "New Cases", "column"),
                ("Team Performance", "Open Backlog by Team", "measure"),
                ("Team Performance", "Overdue Backlog by Team", "measure"),
                ("Team Performance", "Response SLA %", "measure"),
                ("Team Performance", "Resolution SLA %", "measure"),
                ("Team Performance", "Reopen Rate %", "measure"),
                ("Team Performance", "Commercial Exposure", "measure"),
            ],
            title="Team performance evidence",
        ),
    ]
    page_two_visuals = [
        textbox(
            "11b2c3d4e5f60718293a",
            position(20, 10, 1240, 56, 1000),
            "Billing Operations | Root Cause",
            font_size="25pt",
            color="#0B1F33",
            bold=True,
        ),
        textbox(
            "12b2c3d4e5f60718293a",
            position(20, 70, 1240, 34, 2000),
            "The February 2026 verification change created a concentrated, long-tail process failure.",
            font_size="11pt",
            color="#5F6B7A",
        ),
        card_visual(
            "13b2c3d4e5f60718293a",
            position(20, 112, 620, 138, 3000),
            [
                ("Team Performance", "Billing Overdue Backlog"),
                ("Billing Drivers", "Payment Verification Overdue"),
                ("Billing Drivers", "Payment Verification Resolution SLA %"),
                ("Billing Drivers", "Payment Verification Reopen Rate %"),
                ("Billing Drivers", "Payment Verification Exposure"),
            ],
        ),
        textbox(
            "14b2c3d4e5f60718293a",
            position(660, 112, 600, 138, 4000),
            "Decision: fix verification exception rules and ownership first. Add an aged-case triage queue, monitor resolution SLA / rework / 15+ day backlog weekly, then reassess staffing after four weeks.",
            font_size="12pt",
            color="#0B1F33",
            bold=True,
            background="#FFF4D6",
            border="#F59E0B",
        ),
        line_chart(
            "15b2c3d4e5f60718293a",
            position(20, 264, 610, 254, 5000),
            table="Billing Monthly",
            category="Month",
            measure_table="Billing Monthly",
            measure="Billing Ending Backlog",
            title="Billing backlog rose sharply after Feb 2026",
        ),
        bar_chart(
            "16b2c3d4e5f60718293a",
            position(650, 264, 610, 254, 6000),
            table="Billing Drivers",
            category="Case Type",
            measures=[("Billing Drivers", "Driver Overdue Cases")],
            title="Overdue Billing backlog by case type",
        ),
        table_visual(
            "17b2c3d4e5f60718293a",
            position(20, 532, 1240, 172, 7000),
            fields=[
                ("Billing Drivers", "Case Type", "column"),
                ("Billing Drivers", "Driver Cases", "measure"),
                ("Billing Drivers", "Driver Open Cases", "measure"),
                ("Billing Drivers", "Driver Overdue Cases", "measure"),
                ("Billing Drivers", "Driver Resolution SLA %", "measure"),
                ("Billing Drivers", "Driver Reopen Rate %", "measure"),
                ("Billing Drivers", "Driver P90 Hours", "measure"),
                ("Billing Drivers", "Driver Commercial Exposure", "measure"),
            ],
            title="Billing case-type driver evidence",
        ),
    ]

    for page_name, display_name, visuals in [
        (page_overview, "Executive Overview", page_one_visuals),
        (page_root_cause, "Billing Root Cause", page_two_visuals),
    ]:
        page_dir = PAGES_DIR / page_name
        write_json(
            page_dir / "page.json",
            {
                "$schema": PAGE_SCHEMA,
                "name": page_name,
                "displayName": display_name,
                "displayOption": "FitToPage",
                "height": 720,
                "width": 1280,
            },
        )
        for visual in visuals:
            write_json(
                page_dir
                / "visuals"
                / visual["name"]
                / "visual.json",
                visual,
            )

    theme = {
        "name": THEME_FILE,
        "dataColors": [
            "#1E5AA8",
            "#F28E2B",
            "#0F766E",
            "#C2413B",
            "#7C5CFC",
            "#59A14F",
            "#EDC948",
            "#4E79A7",
        ],
        "good": "#217346",
        "neutral": "#F59E0B",
        "bad": "#C2413B",
        "maximum": "#1E5AA8",
        "center": "#F59E0B",
        "minimum": "#EAF2FB",
        "null": "#B8C2CC",
        "foreground": "#0B1F33",
        "background": "#FFFFFF",
        "tableAccent": "#1E5AA8",
        "textClasses": {
            "callout": {
                "fontSize": 22,
                "fontFace": "Segoe UI Semibold",
                "color": "#0B1F33",
            },
            "title": {
                "fontSize": 12,
                "fontFace": "Segoe UI Semibold",
                "color": "#0B1F33",
            },
            "header": {
                "fontSize": 11,
                "fontFace": "Segoe UI Semibold",
                "color": "#0B1F33",
            },
            "label": {
                "fontSize": 10,
                "fontFace": "Segoe UI",
                "color": "#243447",
            },
        },
    }
    write_json(
        REPORT_DIR
        / "StaticResources"
        / "RegisteredResources"
        / THEME_FILE,
        theme,
    )


def main() -> None:
    build_semantic_model()
    build_report()
    print(
        json.dumps(
            {
                "pbip": str(POWER_BI / f"{NAME}.pbip"),
                "report": str(REPORT_DIR),
                "semantic_model": str(MODEL_DIR),
                "pages": 2,
                "visuals": 13,
                "portable_import": "Embedded Base64 CSV snapshots",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
